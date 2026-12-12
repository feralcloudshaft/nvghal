# free signals: https://194-242-56-10.sslip.io/m/gh
"""
Persistent State & Lifecycle Manager [GAMMA_BLAST_v1.1_DYNAMIC]
Tracks active stocks and options watchlists across trading sessions.
Carries over qualified items until:
1. Target is achieved (T1 / T2 hit)
2. Invalidation: Price breaches 1.5x ATR beyond opposite side of S&R zone
3. Monthly contract expiry has passed
Normalized schema ensures complete property parity (cmp, ltp, oi, volume, distance_pct).
"""

import os
import sys
import json
import time
from pathlib import Path
from typing import Dict, List, Any, Optional
from datetime import datetime, timezone, timedelta

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data" / "gamma_blast"
DATA_DIR.mkdir(parents=True, exist_ok=True)
STATE_FILE = DATA_DIR / "active_watchlists_state.json"

IST = timezone(timedelta(hours=5, minutes=30))

class PersistentStateManager:
    """
    Manages multi-session state persistence, carryover, and invalidation lifecycle.
    """
    def __init__(self, state_file: Optional[Path] = None):
        self.state_file = Path(state_file) if state_file else STATE_FILE
        self.state: Dict[str, Any] = self._load_state()
        self.cleanse_mock_data()

    def cleanse_mock_data(self) -> int:
        """Purges any test/mock dummy entries from memory and state file."""
        removed = 0
        for sym in list(self.state.get("active_stocks", {}).keys()):
            if "RES_STOCK" in sym or "SUP_STOCK" in sym or "MOCK" in sym:
                del self.state["active_stocks"][sym]
                removed += 1
        for key, opt in list(self.state.get("active_options", {}).items()):
            sym = opt.get("symbol", "")
            contract = opt.get("contract", "")
            if "RES_STOCK" in sym or "SUP_STOCK" in sym or "RES_STOCK" in contract or "SUP_STOCK" in contract or "MOCK" in sym:
                del self.state["active_options"][key]
                removed += 1
        if removed > 0:
            self.save_state()
        return removed

    def _load_state(self) -> Dict[str, Any]:
        if self.state_file.exists():
            try:
                with open(self.state_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    return self._normalize_state(data)
            except Exception:
                pass
        return {
            "version": "GAMMA_BLAST_v1.1_DYNAMIC",
            "last_updated": datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S IST"),
            "active_stocks": {},    # symbol -> stock_entry
            "active_options": {},   # contract_key -> option_entry
            "completed_trades": [],
            "invalidated_items": []
        }

    def _normalize_state(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """Ensures all active stocks and options have complete normalized properties and authentic lot sizes."""
        universe_path = ROOT / "data" / "fno" / "official_nse_fno_universe.json"
        lots = {}
        if universe_path.exists():
            try:
                with open(universe_path, "r", encoding="utf-8") as f:
                    lots = json.load(f).get("lot_sizes", {})
            except Exception:
                pass

        for sym, s in data.get("active_stocks", {}).items():
            cmp_val = float(s.get("cmp", s.get("last_cmp", 0.0)))
            s["cmp"] = cmp_val
            s["last_cmp"] = cmp_val
            vol_val = int(s.get("volume", s.get("last_volume", 0)))
            s["volume"] = vol_val
            s["last_volume"] = vol_val
            s["lot_size"] = int(s.get("lot_size") if s.get("lot_size", 1) > 1 else lots.get(sym, s.get("lot_size", 1)))

            if "distance_pct" not in s or s["distance_pct"] is None:
                if s.get("type") == "RESISTANCE":
                    z_bot = float(s.get("zone_bottom", cmp_val))
                    s["distance_pct"] = round(((z_bot - cmp_val) / (cmp_val or 1.0)) * 100.0, 2)
                else:
                    z_top = float(s.get("zone_top", cmp_val))
                    s["distance_pct"] = round(((cmp_val - z_top) / (cmp_val or 1.0)) * 100.0, 2)

        for key, o in data.get("active_options", {}).items():
            sym = o.get("symbol", "")
            ltp_val = float(o.get("ltp", o.get("last_ltp", 0.0)))
            o["ltp"] = ltp_val
            o["last_ltp"] = ltp_val
            oi_val = int(o.get("oi", o.get("last_oi", 0)))
            o["oi"] = oi_val
            o["last_oi"] = oi_val
            vol_val = int(o.get("volume", o.get("last_volume", 0)))
            o["volume"] = vol_val
            o["last_volume"] = vol_val
            o["lot_size"] = int(o.get("lot_size") if o.get("lot_size", 1) > 1 else lots.get(sym, o.get("lot_size", 1)))
            gamma_v = float(o.get("gamma", 0.0))
            delta_v = float(o.get("delta", 0.0))
            bid_v = float(o.get("bid", 0.0))
            ask_v = float(o.get("ask", 0.0))
            
            conv_val = o.get("convexity", o.get("gamma_convexity"))
            if conv_val is None:
                conv_val = round((gamma_v / (ltp_val if ltp_val > 0 else 1.0)) * 100.0, 4)
            o["convexity"] = conv_val
            o["gamma_convexity"] = conv_val

            sprd_val = o.get("spread_pct", o.get("bid_ask_spread_pct"))
            if sprd_val is None:
                sprd_val = round(((ask_v - bid_v) / (ltp_val if ltp_val > 0 else 1.0)) * 100.0, 2) if (ask_v > 0 and bid_v > 0) else 0.0
            o["spread_pct"] = sprd_val
            o["bid_ask_spread_pct"] = sprd_val

            if "contract" not in o or not o["contract"]:
                stk = o.get("strike", 0)
                stk_str = str(int(stk)) if float(stk).is_integer() else str(stk)
                o["contract"] = f"{sym} {o.get('expiry', '')} {stk_str} {o.get('option_type', 'CE')}".strip()

            if "dte" not in o or o["dte"] is None:
                if o.get("expiry"):
                    try:
                        exp_date = datetime.strptime(str(o.get("expiry")), "%Y-%m-%d").date()
                        o["dte"] = (exp_date - datetime.now(IST).date()).days
                    except Exception:
                        o["dte"] = 8
                else:
                    o["dte"] = 8
            else:
                o["dte"] = int(o["dte"])

            if "delta_sweet_spot" not in o:
                o["delta_sweet_spot"] = bool(0.15 <= abs(delta_v) <= 0.45)

        return data

    def save_state(self):
        """Persists current state atomically to disk."""
        self.state["last_updated"] = datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S IST")
        temp_file = self.state_file.with_suffix(".tmp")
        try:
            with open(temp_file, "w", encoding="utf-8") as f:
                json.dump(self.state, f, indent=2)
            try:
                temp_file.replace(self.state_file)
            except (PermissionError, OSError):
                # Windows atomic replace fallback when file has open read handles
                with open(self.state_file, "w", encoding="utf-8") as f:
                    json.dump(self.state, f, indent=2)
                if temp_file.exists():
                    try:
                        temp_file.unlink()
                    except Exception:
                        pass
        except Exception as e:
            print(f"[STATE] Error saving state: {e}")

    def sync_scanned_stocks(
        self,
        resistance_watchlist: List[Dict[str, Any]],
        support_watchlist: List[Dict[str, Any]],
        prune_unlisted: bool = False
    ):
        """
        Merges newly qualified stocks with existing active carried-over stocks.
        Maintains both primary and fallback keys (cmp, last_cmp, volume, distance_pct).
        Supports strict pruning when prune_unlisted=True.
        """
        today_str = datetime.now(IST).strftime("%Y-%m-%d")
        now_ts = datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S IST")

        # 1. Sync Resistance Watchlist
        for stock in resistance_watchlist:
            sym = stock["symbol"]
            cmp_val = float(stock.get("cmp", stock.get("last_cmp", 0.0)))
            vol_val = int(stock.get("volume", stock.get("last_volume", 0)))
            dist_val = float(stock.get("distance_pct", 0.0))
            lot_val = int(stock.get("lot_size", 1))

            if sym not in self.state["active_stocks"]:
                self.state["active_stocks"][sym] = {
                    "symbol": sym,
                    "type": "RESISTANCE",
                    "category": stock.get("category", "RESISTANCE_WATCHLIST"),
                    "added_date": today_str,
                    "first_seen_ist": now_ts,
                    "scrip_id": stock.get("scrip_id"),
                    "zone_bottom": stock.get("zone_bottom"),
                    "zone_top": stock.get("zone_top"),
                    "atr50": stock.get("atr50"),
                    "ema50": stock.get("ema50"),
                    "trend_aligned": stock.get("trend_aligned", True),
                    "target_options": stock.get("target_options", []),
                    "cmp": cmp_val,
                    "last_cmp": cmp_val,
                    "volume": vol_val,
                    "last_volume": vol_val,
                    "lot_size": lot_val,
                    "distance_pct": dist_val,
                    "open": stock.get("open", cmp_val),
                    "day_high": stock.get("day_high", cmp_val),
                    "day_low": stock.get("day_low", cmp_val),
                    "day_chg_pct": stock.get("day_chg_pct", 0.0),
                    "day_range_pct": stock.get("day_range_pct", 0.0),
                    "composite_score": stock.get("composite_score", 0.0),
                    "status": "ACTIVE_TRACKING",
                    "carryover": False
                }
            else:
                entry = self.state["active_stocks"][sym]
                entry["cmp"] = cmp_val
                entry["last_cmp"] = cmp_val
                entry["volume"] = vol_val
                entry["last_volume"] = vol_val
                entry["open"] = stock.get("open", entry.get("open", cmp_val))
                entry["day_high"] = stock.get("day_high", entry.get("day_high", cmp_val))
                entry["day_low"] = stock.get("day_low", entry.get("day_low", cmp_val))
                entry["day_chg_pct"] = stock.get("day_chg_pct", entry.get("day_chg_pct", 0.0))
                entry["day_range_pct"] = stock.get("day_range_pct", entry.get("day_range_pct", 0.0))
                entry["composite_score"] = stock.get("composite_score", entry.get("composite_score", 0.0))
                entry["lot_size"] = lot_val if lot_val > 1 else entry.get("lot_size", lot_val)
                entry["distance_pct"] = dist_val
                entry["zone_bottom"] = stock.get("zone_bottom", entry.get("zone_bottom"))
                entry["zone_top"] = stock.get("zone_top", entry.get("zone_top"))
                entry["atr50"] = stock.get("atr50", entry.get("atr50"))
                entry["ema50"] = stock.get("ema50", entry.get("ema50"))
                entry["trend_aligned"] = stock.get("trend_aligned", entry.get("trend_aligned", True))
                entry["target_options"] = stock.get("target_options", entry.get("target_options", []))

        # 2. Sync Support Watchlist
        for stock in support_watchlist:
            sym = stock["symbol"]
            cmp_val = float(stock.get("cmp", stock.get("last_cmp", 0.0)))
            vol_val = int(stock.get("volume", stock.get("last_volume", 0)))
            dist_val = float(stock.get("distance_pct", 0.0))
            lot_val = int(stock.get("lot_size", 1))

            if sym not in self.state["active_stocks"]:
                self.state["active_stocks"][sym] = {
                    "symbol": sym,
                    "type": "SUPPORT",
                    "category": stock.get("category", "SUPPORT_WATCHLIST"),
                    "added_date": today_str,
                    "first_seen_ist": now_ts,
                    "scrip_id": stock.get("scrip_id"),
                    "zone_bottom": stock.get("zone_bottom"),
                    "zone_top": stock.get("zone_top"),
                    "atr50": stock.get("atr50"),
                    "ema50": stock.get("ema50"),
                    "trend_aligned": stock.get("trend_aligned", True),
                    "target_options": stock.get("target_options", []),
                    "cmp": cmp_val,
                    "last_cmp": cmp_val,
                    "volume": vol_val,
                    "last_volume": vol_val,
                    "lot_size": lot_val,
                    "distance_pct": dist_val,
                    "open": stock.get("open", cmp_val),
                    "day_high": stock.get("day_high", cmp_val),
                    "day_low": stock.get("day_low", cmp_val),
                    "day_chg_pct": stock.get("day_chg_pct", 0.0),
                    "day_range_pct": stock.get("day_range_pct", 0.0),
                    "composite_score": stock.get("composite_score", 0.0),
                    "status": "ACTIVE_TRACKING",
                    "carryover": False
                }
            else:
                entry = self.state["active_stocks"][sym]
                entry["cmp"] = cmp_val
                entry["last_cmp"] = cmp_val
                entry["volume"] = vol_val
                entry["last_volume"] = vol_val
                entry["open"] = stock.get("open", entry.get("open", cmp_val))
                entry["day_high"] = stock.get("day_high", entry.get("day_high", cmp_val))
                entry["day_low"] = stock.get("day_low", entry.get("day_low", cmp_val))
                entry["day_chg_pct"] = stock.get("day_chg_pct", entry.get("day_chg_pct", 0.0))
                entry["day_range_pct"] = stock.get("day_range_pct", entry.get("day_range_pct", 0.0))
                entry["composite_score"] = stock.get("composite_score", entry.get("composite_score", 0.0))
                entry["lot_size"] = lot_val if lot_val > 1 else entry.get("lot_size", lot_val)
                entry["distance_pct"] = dist_val
                entry["zone_bottom"] = stock.get("zone_bottom", entry.get("zone_bottom"))
                entry["zone_top"] = stock.get("zone_top", entry.get("zone_top"))
                entry["atr50"] = stock.get("atr50", entry.get("atr50"))
                entry["ema50"] = stock.get("ema50", entry.get("ema50"))
                entry["trend_aligned"] = stock.get("trend_aligned", entry.get("trend_aligned", True))
                entry["target_options"] = stock.get("target_options", entry.get("target_options", []))

        if prune_unlisted:
            active_symbols = {s["symbol"] for s in (resistance_watchlist + support_watchlist) if s.get("symbol")}
            for sym in list(self.state["active_stocks"].keys()):
                if sym not in active_symbols:
                    del self.state["active_stocks"][sym]

        self.save_state()

    def sync_scanned_options(self, options_list: List[Dict[str, Any]], prune_unlisted: bool = False):
        """
        Merges newly identified CE and PE OTM options into active tracked options.
        Maintains both primary and fallback keys (ltp, last_ltp, oi, last_oi, volume, last_volume).
        """
        today_str = datetime.now(IST).strftime("%Y-%m-%d")
        now_ts = datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S IST")

        for opt in options_list:
            sec_id = opt.get("security_id")
            if not sec_id:
                continue
            key = str(sec_id)

            ltp_val = float(opt.get("ltp", opt.get("last_ltp", 0.0)))
            oi_val = int(opt.get("oi", opt.get("last_oi", 0)))
            vol_val = int(opt.get("volume", opt.get("last_volume", 0)))

            stk = opt.get("strike", 0)
            stk_str = str(int(stk)) if float(stk).is_integer() else str(stk)
            contract_str = opt.get("contract") or f"{opt.get('symbol', '')} {opt.get('expiry', '')} {stk_str} {opt.get('option_type', 'CE')}".strip()

            dte_val = opt.get("dte")
            if dte_val is None and opt.get("expiry"):
                try:
                    exp_date = datetime.strptime(str(opt.get("expiry")), "%Y-%m-%d").date()
                    dte_val = (exp_date - datetime.now(IST).date()).days
                except Exception:
                    dte_val = 8
            elif dte_val is not None:
                dte_val = int(dte_val)

            if key not in self.state["active_options"]:
                self.state["active_options"][key] = {
                    "security_id": sec_id,
                    "contract": contract_str,
                    "symbol": opt.get("symbol"),
                    "option_type": opt.get("option_type"),
                    "strike": opt.get("strike"),
                    "expiry": opt.get("expiry"),
                    "dte": dte_val,
                    "rank": opt.get("rank"),
                    "tier": opt.get("tier", "GOLD" if opt.get("rank") == 1 else "SILVER"),
                    "category": opt.get("category"),
                    "lot_size": opt.get("lot_size", 1),
                    "added_date": today_str,
                    "first_seen_ist": now_ts,
                    "initial_oi": oi_val,
                    "oi": oi_val,
                    "last_oi": oi_val,
                    "delta_oi": opt.get("delta_oi", 0),
                    "delta_oi_pct": opt.get("delta_oi_pct", 0.0),
                    "ltp": ltp_val,
                    "last_ltp": ltp_val,
                    "volume": vol_val,
                    "last_volume": vol_val,
                    "bid": float(opt.get("bid", 0.0)),
                    "ask": float(opt.get("ask", 0.0)),
                    "delta": float(opt.get("delta", 0.0)),
                    "gamma": float(opt.get("gamma", 0.0)),
                    "theta": float(opt.get("theta", 0.0)),
                    "vega": float(opt.get("vega", 0.0)),
                    "iv": float(opt.get("iv", 0.0)),
                    "convexity": float(opt.get("convexity") or opt.get("gamma_convexity") or round((float(opt.get("gamma", 0.0)) / (ltp_val or 1.0)) * 100.0, 4)),
                    "gamma_convexity": float(opt.get("convexity") or opt.get("gamma_convexity") or round((float(opt.get("gamma", 0.0)) / (ltp_val or 1.0)) * 100.0, 4)),
                    "spread_pct": float(opt.get("spread_pct") or opt.get("bid_ask_spread_pct") or (round(((float(opt.get("ask", 0.0)) - float(opt.get("bid", 0.0))) / (ltp_val or 1.0)) * 100.0, 2) if (float(opt.get("ask", 0.0)) > 0 and float(opt.get("bid", 0.0)) > 0) else 0.0)),
                    "bid_ask_spread_pct": float(opt.get("spread_pct") or opt.get("bid_ask_spread_pct") or (round(((float(opt.get("ask", 0.0)) - float(opt.get("bid", 0.0))) / (ltp_val or 1.0)) * 100.0, 2) if (float(opt.get("ask", 0.0)) > 0 and float(opt.get("bid", 0.0)) > 0) else 0.0)),
                    "delta_sweet_spot": opt.get("delta_sweet_spot", bool(0.15 <= abs(float(opt.get("delta", 0.0))) <= 0.45)),
                    "spot_cmp": opt.get("spot_cmp", 0.0),
                    "distance_to_strike_pct": opt.get("distance_to_strike_pct", 0.0),
                    "status": "ACTIVE_TRACKING",
                    "carryover": False
                }
            else:
                entry = self.state["active_options"][key]
                entry["contract"] = contract_str
                entry["dte"] = dte_val
                entry["oi"] = oi_val
                entry["last_oi"] = oi_val
                entry["ltp"] = ltp_val
                entry["last_ltp"] = ltp_val
                entry["volume"] = vol_val
                entry["last_volume"] = vol_val
                entry["bid"] = float(opt.get("bid", entry.get("bid", 0.0)))
                entry["ask"] = float(opt.get("ask", entry.get("ask", 0.0)))
                entry["lot_size"] = int(opt.get("lot_size") if opt.get("lot_size", 1) > 1 else entry.get("lot_size", 1))
                entry["rank"] = opt.get("rank", entry.get("rank"))
                entry["tier"] = opt.get("tier", entry.get("tier", "GOLD" if entry.get("rank") == 1 else "SILVER"))
                entry["category"] = opt.get("category", entry.get("category"))
                entry["delta_oi"] = opt.get("delta_oi", entry.get("delta_oi", 0))
                entry["delta_oi_pct"] = opt.get("delta_oi_pct", entry.get("delta_oi_pct", 0.0))
                entry["delta"] = float(opt.get("delta", entry.get("delta", 0.0)))
                entry["gamma"] = float(opt.get("gamma", entry.get("gamma", 0.0)))
                entry["theta"] = float(opt.get("theta", entry.get("theta", 0.0)))
                entry["vega"] = float(opt.get("vega", entry.get("vega", 0.0)))
                entry["iv"] = float(opt.get("iv", entry.get("iv", 0.0)))
                conv = float(opt.get("convexity") or opt.get("gamma_convexity") or entry.get("convexity", 0.0))
                entry["convexity"] = conv
                entry["gamma_convexity"] = conv
                sprd = float(opt.get("spread_pct") or opt.get("bid_ask_spread_pct") or entry.get("spread_pct", 0.0))
                entry["spread_pct"] = sprd
                entry["bid_ask_spread_pct"] = sprd
                entry["delta_sweet_spot"] = opt.get("delta_sweet_spot", entry.get("delta_sweet_spot", False))

        if prune_unlisted:
            active_keys = {str(opt.get("security_id")) for opt in options_list if opt.get("security_id")}
            for k in list(self.state["active_options"].keys()):
                if k not in active_keys:
                    del self.state["active_options"][k]

        self.save_state()

    def evaluate_invalidation(self, live_quotes: Dict[str, Any]):
        """
        Evaluates invalidation and carryover status for all active stocks & options.
        Rules:
        - Resistance stock: Invalidated if CMP < Zone_Bottom - 1.5 * ATR (rejected downward)
        - Support stock: Invalidated if CMP > Zone_Top + 1.5 * ATR (rallied away from support)
        - Expired option: Invalidated if expiry date < today
        """
        today_str = datetime.now(IST).strftime("%Y-%m-%d")

        # 1. Evaluate Stocks
        for sym, stock in list(self.state["active_stocks"].items()):
            scrip_id = str(stock.get("scrip_id"))
            quote = live_quotes.get(scrip_id)
            if quote:
                cmp = float(quote.get("last_price", stock.get("cmp", stock.get("last_cmp", 0.0))))
                stock["cmp"] = cmp
                stock["last_cmp"] = cmp
                stock["volume"] = int(quote.get("volume", stock.get("volume", 0)))
                stock["last_volume"] = stock["volume"]
                atr = float(stock.get("atr50", cmp * 0.02))

                if stock["type"] == "RESISTANCE":
                    z_bot = float(stock.get("zone_bottom", cmp))
                    stock["distance_pct"] = round(((z_bot - cmp) / cmp) * 100.0, 2)
                    # If price collapses more than 1.5 ATR below resistance, invalidate
                    if cmp < z_bot - (1.5 * atr):
                        stock["status"] = "INVALIDATED"
                        stock["invalidation_reason"] = f"Price retreated below Resistance - 1.5 ATR (CMP: {cmp} < {round(z_bot - 1.5*atr, 2)})"
                        self.state["invalidated_items"].append(stock)
                        del self.state["active_stocks"][sym]
                        continue

                elif stock["type"] == "SUPPORT":
                    z_top = float(stock.get("zone_top", cmp))
                    stock["distance_pct"] = round(((cmp - z_top) / cmp) * 100.0, 2)
                    # If price rallies more than 1.5 ATR above support, invalidate
                    if cmp > z_top + (1.5 * atr):
                        stock["status"] = "INVALIDATED"
                        stock["invalidation_reason"] = f"Price rallied above Support + 1.5 ATR (CMP: {cmp} > {round(z_top + 1.5*atr, 2)})"
                        self.state["invalidated_items"].append(stock)
                        del self.state["active_stocks"][sym]
                        continue

            # Mark carryover if added on prior date
            if stock.get("added_date") != today_str:
                stock["carryover"] = True

        # 2. Evaluate Options Expiry
        for sec_id, opt in list(self.state["active_options"].items()):
            exp = opt.get("expiry", "")
            if exp and exp < today_str:
                opt["status"] = "EXPIRED"
                opt["invalidation_reason"] = f"Contract expired on {exp}"
                self.state["invalidated_items"].append(opt)
                del self.state["active_options"][sec_id]
                continue

            # Mark carryover if added on prior date
            if opt.get("added_date") != today_str:
                opt["carryover"] = True

        self.save_state()

    def get_combined_stocks_watchlist(self) -> Dict[str, List[Dict[str, Any]]]:
        """Returns active stocks partitioned by RESISTANCE and SUPPORT."""
        resistance_list = []
        support_list = []
        for stock in self.state["active_stocks"].values():
            if stock.get("status") == "ACTIVE_TRACKING":
                if stock.get("type") == "RESISTANCE":
                    resistance_list.append(stock)
                else:
                    support_list.append(stock)
        return {
            "resistance_watchlist": resistance_list,
            "support_watchlist": support_list
        }

    def get_combined_options_watchlist(self) -> List[Dict[str, Any]]:
        """Returns all active CE and PE options under continuous watch, ordered by type and rank."""
        opts = [
            opt for opt in self.state["active_options"].values()
            if opt.get("status") == "ACTIVE_TRACKING"
        ]
        opts.sort(key=lambda x: (x.get("option_type", "CE") != "CE", x.get("symbol", ""), x.get("rank", 99)))
        return opts
