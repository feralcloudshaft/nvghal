# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
"""
Watchlist Manager: Dynamic Full-Universe Monitoring & Watchlist Shortlisting
[GAMMA_BLAST_v1.1_DYNAMIC]
Implements:
- STEP 2: Continuous Resistance Approaching Monitor (Spot CMP vs Step 1 Daily Resistance)
- STEP 3: Continuous Support Approaching Monitor (Spot CMP vs Step 1 Daily Support)
- STEP 4: Resistance Watchlist (Stocks in close proximity to Resistance)
- STEP 5: Support Watchlist (Stocks in close proximity to Support)
Scans the full 215 NSE F&O universe with rate-limit pacing and cached fallback.
"""

import os
import sys
import json
import time
import logging
import urllib.request
from pathlib import Path
from typing import Dict, List, Tuple, Any, Optional
from datetime import datetime, timezone, timedelta

logger = logging.getLogger("watchlist_manager")

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

DATA_DIR = ROOT / "data" / "gamma_blast"
SR_FILE = DATA_DIR / "daily_sr_zones.json"
TOKEN_CACHE_FILE = ROOT / "data" / "dhan_token_map_cache.json"

IST = timezone(timedelta(hours=5, minutes=30))

class WatchlistManager:
    """
    Evaluates real-time spot CMP against Step 1's Daily Support & Resistance levels
    dynamically across all 215 NSE F&O underlyings.
    """
    def __init__(self, proximity_pct: float = 0.75, approach_pct: float = 2.0):
        self.proximity_pct = proximity_pct  # Max distance % for strict Watchlist (Step 4 & 5)
        self.approach_pct = approach_pct    # Max distance % for Approaching Monitor (Step 2 & 3)
        self.sr_mtime: float = 0.0
        self.sr_data = self._load_sr_data()
        self._build_lot_map()
        self.token_map = self._load_token_map()
        self.ema50_map = self._load_ema50_map()
        self.quotes_cache: Dict[str, Any] = {}
        self.last_cache_time: float = 0.0
        self.broker_connected: bool = False
        self.last_broker_error: Optional[str] = None
        self.last_successful_quote_time: float = 0.0

    def _build_lot_map(self):
        """Builds symbol -> lot_size map from S&R data directories."""
        self.lot_map: Dict[str, int] = {}
        if not isinstance(self.sr_data, dict):
            return
        # Support both nested directory structure and flat dictionary
        res_dir = self.sr_data.get("resistance_directory", {})
        sup_dir = self.sr_data.get("support_directory", {})
        for sym, v in res_dir.items():
            if isinstance(v, dict) and "lot_size" in v:
                self.lot_map[sym] = int(v["lot_size"])
        for sym, v in sup_dir.items():
            if isinstance(v, dict) and "lot_size" in v and sym not in self.lot_map:
                self.lot_map[sym] = int(v["lot_size"])
        for sym, v in self.sr_data.items():
            if isinstance(v, dict) and "lot_size" in v and sym not in self.lot_map:
                self.lot_map[sym] = int(v["lot_size"])

    def _load_sr_data(self) -> Dict[str, Any]:
        if not SR_FILE.exists():
            return {}
        try:
            self.sr_mtime = SR_FILE.stat().st_mtime
            with open(SR_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}

    def reload_sr_data_from_disk(self, force: bool = False) -> bool:
        """Forces or checks reload of daily_sr_zones.json from disk and rebuilds internal maps."""
        if not SR_FILE.exists():
            return False
        try:
            curr_mtime = SR_FILE.stat().st_mtime
            if force or curr_mtime > self.sr_mtime:
                self.sr_data = self._load_sr_data()
                self._build_lot_map()
                self.ema50_map = self._load_ema50_map()
                return True
        except Exception:
            pass
        return False

    def check_and_reload_sr_data(self) -> bool:
        """Checks if daily_sr_zones.json has been updated on disk and reloads dynamically."""
        return self.reload_sr_data_from_disk(force=False)

    def get_sr_metadata(self) -> Dict[str, Any]:
        """Returns metadata block from S&R data."""
        if isinstance(self.sr_data, dict):
            return self.sr_data.get("metadata", {})
        return {}

    def is_sr_data_today(self, target_date: Optional[str] = None) -> bool:
        """Checks if currently loaded S&R data was generated for the target date (default: today)."""
        if not target_date:
            target_date = datetime.now(IST).strftime("%Y-%m-%d")
        meta = self.get_sr_metadata()
        session_date = meta.get("as_of_session")
        return bool(session_date and session_date == target_date)

    def _load_token_map(self) -> Dict[str, int]:
        if not TOKEN_CACHE_FILE.exists():
            return {}
        with open(TOKEN_CACHE_FILE, "r", encoding="utf-8") as f:
            return json.load(f)

    def _load_ema50_map(self) -> Dict[str, float]:
        db_path = ROOT / "data" / "fno" / "derived-underlying-history.sqlite3"
        if not db_path.exists():
            return {}
        try:
            import sqlite3
            import pandas as pd
            con = sqlite3.connect(str(db_path))
            df_inst = pd.read_sql("SELECT id, symbol FROM instruments", con)
            inst_map = dict(zip(df_inst["symbol"], df_inst["id"]))
            fno_syms = set(self.token_map.keys())
            fno_ids = [str(inst_map[s]) for s in fno_syms if s in inst_map]
            if not fno_ids:
                con.close()
                return {}
            df_candles = pd.read_sql(
                f"SELECT instrument_id, timestamp, close FROM candles WHERE instrument_id IN ({','.join(fno_ids)}) AND timeframe = '1d' ORDER BY timestamp ASC",
                con
            )
            con.close()
            ema50_by_id = {}
            for i_id, group in df_candles.groupby("instrument_id"):
                ema50_by_id[i_id] = float(group["close"].ewm(span=50, adjust=False).mean().iloc[-1])
            return {s: round(ema50_by_id[inst_map[s]], 2) for s in fno_syms if s in inst_map and inst_map[s] in ema50_by_id}
        except Exception:
            return {}

    def fetch_live_quotes(
        self,
        client_id: str,
        access_token: str,
        scrip_ids: Optional[List[int]] = None,
        force_refresh: bool = False
    ) -> Dict[str, Any]:
        """
        Fetches live market quotes from DhanHQ for all scrip_ids with rate-limit protection.
        Batches in chunks of 75 with 0.30s throttle. Falls back gracefully to cache on HTTP 429.
        """
        now = time.time()
        # Reuse cache if within 10 seconds and not forced
        if not force_refresh and (now - self.last_cache_time < 10.0) and self.quotes_cache:
            return self.quotes_cache

        if not client_id or not access_token:
            return self.quotes_cache

        if scrip_ids is None:
            scrip_ids = list(self.token_map.values())

        url = "https://api.dhan.co/v2/marketfeed/quote"
        chunk_size = 300  # DhanHQ natively supports up to 1,000 instruments per batch
        all_quotes = {}

        for i in range(0, len(scrip_ids), chunk_size):
            chunk = scrip_ids[i:i + chunk_size]
            payload = json.dumps({"NSE_EQ": chunk}).encode("utf-8")
            req = urllib.request.Request(
                url,
                data=payload,
                method="POST",
                headers={
                    "Content-Type": "application/json",
                    "access-token": access_token,
                    "client-id": client_id
                }
            )
            try:
                with urllib.request.urlopen(req, timeout=8) as resp:
                    res = json.loads(resp.read().decode())
                    if res.get("status") == "success":
                        eq_data = res.get("data", {}).get("NSE_EQ", {})
                        all_quotes.update(eq_data)
            except urllib.error.HTTPError as he:
                if he.code == 401:
                    self.broker_connected = False
                    self.last_broker_error = "HTTP 401 Unauthorized: Invalid or Expired DhanHQ Token"
                    logger.error(f"[DHAN_FEED] {self.last_broker_error}")
                    return {}
                elif he.code == 429:
                    # Rate limit encountered - wait 2s and retry once
                    time.sleep(2.0)
                    try:
                        with urllib.request.urlopen(req, timeout=8) as resp2:
                            res2 = json.loads(resp2.read().decode())
                            if res2.get("status") == "success":
                                all_quotes.update(res2.get("data", {}).get("NSE_EQ", {}))
                    except Exception as e2:
                        self.last_broker_error = f"Retry failed: {e2}"
                        if self.quotes_cache:
                            return self.quotes_cache
                        break
                else:
                    self.last_broker_error = f"HTTP {he.code}: {he.reason}"
            except Exception as ex:
                self.last_broker_error = str(ex)

            if len(scrip_ids) > chunk_size:
                time.sleep(1.0)

        if all_quotes:
            self.quotes_cache.update(all_quotes)
            self.last_cache_time = now
            self.broker_connected = True
            self.last_broker_error = None
            self.last_successful_quote_time = now

        return self.quotes_cache

    def fetch_live_fno_quotes(
        self,
        client_id: str,
        access_token: str,
        security_ids: List[int]
    ) -> Dict[str, Any]:
        """
        Fetches live real-time marketfeed quotes from DhanHQ for NSE_FNO option contracts.
        Returns parsed dictionary mapping str(sec_id) -> quote_dict:
        {
            "ltp": float,
            "oi": int,
            "volume": int,
            "bid": float,
            "ask": float,
            "open": float,
            "high": float,
            "low": float,
            "close": float,
            "net_change": float
        }
        """
        if not client_id or not access_token or not security_ids:
            return {}

        url = "https://api.dhan.co/v2/marketfeed/quote"
        payload = json.dumps({"NSE_FNO": [int(s) for s in security_ids]}).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=payload,
            method="POST",
            headers={
                "Content-Type": "application/json",
                "access-token": access_token,
                "client-id": client_id
            }
        )
        parsed = {}
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                res = json.loads(resp.read().decode())
                if res.get("status") == "success":
                    fno_data = res.get("data", {}).get("NSE_FNO", {})
                    for sec_str, q in fno_data.items():
                        depth = q.get("depth", {})
                        buy_depth = depth.get("buy", [])
                        sell_depth = depth.get("sell", [])
                        top_bid = float(buy_depth[0].get("price", 0.0)) if buy_depth else 0.0
                        top_ask = float(sell_depth[0].get("price", 0.0)) if sell_depth else 0.0
                        ohlc = q.get("ohlc", {})
                        parsed[str(sec_str)] = {
                            "ltp": float(q.get("last_price", 0.0)),
                            "oi": int(q.get("oi", 0)),
                            "volume": int(q.get("volume", 0)),
                            "bid": top_bid,
                            "ask": top_ask,
                            "open": float(ohlc.get("open", 0.0)),
                            "high": float(ohlc.get("high", 0.0)),
                            "low": float(ohlc.get("low", 0.0)),
                            "close": float(ohlc.get("close", 0.0)),
                            "net_change": float(q.get("net_change", 0.0))
                        }
        except Exception:
            pass
        return parsed

    def evaluate_market_proximity(self, live_quotes: Dict[str, Any], custom_proximity_pct: Optional[float] = None) -> Dict[str, Any]:
        """
        Executes Steps 2, 3, 4, 5 against live quotes for all available instruments.
        """
        self.check_and_reload_sr_data()
        if not self.sr_data:
            self.sr_data = self._load_sr_data()

        proximity_limit = custom_proximity_pct if custom_proximity_pct is not None else self.proximity_pct

        res_dir = self.sr_data.get("resistance_directory", {})
        sup_dir = self.sr_data.get("support_directory", {})

        id_to_sym = {str(v): k for k, v in self.token_map.items()}

        approaching_resistance: List[Dict] = []  # Step 2
        approaching_support: List[Dict] = []     # Step 3
        resistance_watchlist: List[Dict] = []    # Step 4
        support_watchlist: List[Dict] = []       # Step 5
        all_heatmap_stocks: List[Dict] = []      # Step 4 Heatmap

        for scrip_str, quote in live_quotes.items():
            sym = id_to_sym.get(str(scrip_str))
            if not sym:
                continue

            cmp = float(quote.get("last_price", 0.0))
            if cmp <= 0:
                continue

            ohlc = quote.get("ohlc", {})
            open_p = float(ohlc.get("open", cmp))
            day_high = float(ohlc.get("high", cmp))
            day_low = float(ohlc.get("low", cmp))
            close_p = float(ohlc.get("close", cmp))
            day_vol = int(quote.get("volume", 0))

            day_chg_pct = round(((cmp - close_p) / close_p) * 100.0, 2) if close_p > 0 else 0.0
            day_range_pct = round(((day_high - day_low) / close_p) * 100.0, 2) if close_p > 0 else 0.0

            res_info = res_dir.get(sym, {})
            sup_info = sup_dir.get(sym, {})
            lot_size = int(res_info.get("lot_size", sup_info.get("lot_size", 1)))

            nearest_res = res_info.get("nearest_resistance")
            nearest_sup = sup_info.get("nearest_support")
            atr = float(res_info.get("atr50", cmp * 0.02))

            dist_res_pct = 999.0
            dist_sup_pct = 999.0

            # --- 1. Evaluate Resistance (Steps 2 & 4) ---
            if nearest_res:
                res_top = float(nearest_res["top"])
                res_bot = float(nearest_res["bottom"])
                dist_res_pct = round(((res_bot - cmp) / cmp) * 100.0, 2)
                ema_val = self.ema50_map.get(sym, cmp)
                ce_trend_aligned = (cmp >= ema_val)

                # Breakout expansion buffer: allow active momentum breakouts up to 0.5 ATR or 1.5% above zone_top
                breakout_buffer_res = max(0.5 * atr, cmp * 0.015)
                is_approaching_res = (cmp <= res_top + breakout_buffer_res) and (cmp >= res_bot - max(atr, cmp * (self.approach_pct / 100.0)))
                if is_approaching_res:
                    status_res = "RESISTANCE_BREAKOUT_ACTIVE" if cmp > res_top else "APPROACHING_RESISTANCE"
                    ce_momentum = bool((cmp >= open_p) or (day_high > day_low and cmp >= day_low + 0.50 * (day_high - day_low)))
                    
                    # Quantitative Multi-Factor Composite Score:
                    # 1. Proximity: High within 0.1% - 1.5%
                    prox_score = max(0.0, 1.0 - (abs(dist_res_pct) / 2.0))
                    # 2. Volume Expansion: scaled to turnover
                    vol_score = min(2.0, max(0.1, day_vol / 400000.0))
                    # 3. Velocity / Intraday Momentum: strong positive day gain and range
                    mom_score = min(2.0, max(0.0, day_chg_pct / 1.2))
                    comp_score_res = round((0.35 * prox_score * 2.0) + (0.35 * vol_score) + (0.30 * mom_score), 3)

                    item_res = {
                        "symbol": sym,
                        "scrip_id": int(scrip_str) if str(scrip_str).isdigit() else self.token_map.get(sym, 0),
                        "cmp": cmp,
                        "open": open_p,
                        "day_high": day_high,
                        "day_low": day_low,
                        "close": close_p,
                        "day_chg_pct": day_chg_pct,
                        "day_range_pct": day_range_pct,
                        "composite_score": comp_score_res,
                        "volume": day_vol,
                        "lot_size": lot_size,
                        "zone_bottom": round(res_bot, 2),
                        "zone_top": round(res_top, 2),
                        "distance_pct": dist_res_pct,
                        "atr50": round(atr, 2),
                        "ema50": ema_val,
                        "trend_aligned": ce_trend_aligned,
                        "intraday_momentum": ce_momentum,
                        "zone_date": nearest_res.get("date", ""),
                        "status": status_res
                    }
                    approaching_resistance.append(item_res)

                    # Step 4: Strict Resistance Watchlist (Must pass Trend Gate AND Composite Score >= 1.20 OR Active Breakout)
                    is_in_res_wl = (
                        ce_trend_aligned and (
                            (dist_res_pct <= proximity_limit and cmp >= res_bot - 0.35 * atr and comp_score_res >= 1.20) or
                            (cmp > res_top) or
                            (res_bot <= cmp <= res_top + breakout_buffer_res and comp_score_res >= 1.0)
                        )
                    )
                    if is_in_res_wl:
                        wl_res_copy = dict(item_res)
                        wl_res_copy["status"] = "RESISTANCE_BREAKOUT_ACTIVE" if cmp > res_top else "RESISTANCE_WATCHLIST_ACTIVE"
                        resistance_watchlist.append(wl_res_copy)

            # --- 2. Evaluate Support (Steps 3 & 5) ---
            if nearest_sup:
                sup_top = float(nearest_sup["top"])
                sup_bot = float(nearest_sup["bottom"])
                dist_sup_pct = round(((cmp - sup_top) / cmp) * 100.0, 2)
                ema_val = self.ema50_map.get(sym, cmp)
                pe_trend_aligned = (cmp <= ema_val)

                # Breakdown expansion buffer: allow active breakdown momentum up to 0.5 ATR or 1.5% below sup_bot
                breakdown_buffer_sup = max(0.5 * atr, cmp * 0.015)
                is_approaching_sup = (cmp >= sup_bot - breakdown_buffer_sup) and (cmp <= sup_top + max(atr, cmp * (self.approach_pct / 100.0)))
                if is_approaching_sup:
                    status_sup = "SUPPORT_BREAKDOWN_ACTIVE" if cmp < sup_bot else "APPROACHING_SUPPORT"
                    pe_momentum = bool((cmp <= open_p) or (day_high > day_low and cmp <= day_low + 0.50 * (day_high - day_low)))

                    prox_score_sup = max(0.0, 1.0 - (abs(dist_sup_pct) / 2.0))
                    vol_score_sup = min(2.0, max(0.1, day_vol / 400000.0))
                    mom_score_sup = min(2.0, max(0.0, -day_chg_pct / 1.2))
                    comp_score_sup = round((0.35 * prox_score_sup * 2.0) + (0.35 * vol_score_sup) + (0.30 * mom_score_sup), 3)

                    item_sup = {
                        "symbol": sym,
                        "scrip_id": int(scrip_str) if str(scrip_str).isdigit() else self.token_map.get(sym, 0),
                        "cmp": cmp,
                        "open": open_p,
                        "day_high": day_high,
                        "day_low": day_low,
                        "close": close_p,
                        "day_chg_pct": day_chg_pct,
                        "day_range_pct": day_range_pct,
                        "composite_score": comp_score_sup,
                        "volume": day_vol,
                        "lot_size": lot_size,
                        "zone_bottom": round(sup_bot, 2),
                        "zone_top": round(sup_top, 2),
                        "distance_pct": dist_sup_pct,
                        "atr50": round(atr, 2),
                        "ema50": ema_val,
                        "trend_aligned": pe_trend_aligned,
                        "intraday_momentum": pe_momentum,
                        "zone_date": nearest_sup.get("date", ""),
                        "status": status_sup
                    }
                    approaching_support.append(item_sup)

                    # Step 5: Strict Support Watchlist (Must pass Trend Gate AND Composite Score >= 1.20 OR Active Breakdown)
                    is_in_sup_wl = (
                        pe_trend_aligned and (
                            (dist_sup_pct <= proximity_limit and cmp <= sup_top + 0.35 * atr and comp_score_sup >= 1.20) or
                            (cmp < sup_bot) or
                            (sup_bot - breakdown_buffer_sup <= cmp <= sup_top and comp_score_sup >= 1.0)
                        )
                    )
                    if is_in_sup_wl:
                        wl_sup_copy = dict(item_sup)
                        wl_sup_copy["status"] = "SUPPORT_BREAKDOWN_ACTIVE" if cmp < sup_bot else "SUPPORT_WATCHLIST_ACTIVE"
                        support_watchlist.append(wl_sup_copy)

            # Summary entry for Market S&D Structural Heatmap
            all_heatmap_stocks.append({
                "symbol": sym,
                "scrip_id": int(scrip_str) if str(scrip_str).isdigit() else self.token_map.get(sym, 0),
                "cmp": cmp,
                "volume": day_vol,
                "day_chg_pct": day_chg_pct,
                "day_range_pct": day_range_pct,
                "lot_size": lot_size,
                "distance_to_res_pct": dist_res_pct if dist_res_pct != 999.0 else None,
                "distance_to_sup_pct": dist_sup_pct if dist_sup_pct != 999.0 else None,
                "res_level": nearest_res.get("bottom") if nearest_res else None,
                "sup_level": nearest_sup.get("top") if nearest_sup else None,
                "atr50": round(atr, 2)
            })

        # Multi-factor Sort: Trend alignment -> Composite score (Velocity + Volume + Proximity) -> Distance
        approaching_resistance.sort(key=lambda x: (not x.get("trend_aligned", False), -x.get("composite_score", 0.0), abs(x["distance_pct"])))
        approaching_support.sort(key=lambda x: (not x.get("trend_aligned", False), -x.get("composite_score", 0.0), abs(x["distance_pct"])))
        resistance_watchlist.sort(key=lambda x: (not x.get("trend_aligned", False), -x.get("composite_score", 0.0), abs(x["distance_pct"])))
        support_watchlist.sort(key=lambda x: (not x.get("trend_aligned", False), -x.get("composite_score", 0.0), abs(x["distance_pct"])))

        return {
            "version": "GAMMA_BLAST_v1.1_DYNAMIC",
            "timestamp": datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S IST"),
            "total_stocks_evaluated": len(all_heatmap_stocks),
            "step2_approaching_resistance": approaching_resistance,
            "step3_approaching_support": approaching_support,
            "step4_resistance_watchlist": resistance_watchlist,
            "step5_support_watchlist": support_watchlist,
            "resistance_pool": resistance_watchlist,
            "support_pool": support_watchlist,
            "approaching_radar": approaching_resistance + approaching_support,
            "heatmap_stocks": all_heatmap_stocks
        }
