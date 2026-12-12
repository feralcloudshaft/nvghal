# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
"""
Watchlist Proximity Scanner & Macro 50 EMA Gate
Strategy: Gamma_Blast_Options_strategy

Evaluates real-time spot CMP against Daily Support & Resistance levels dynamically across all 215 NSE F&O underlyings.
Integrates Macro 50-day EMA Trend Gate to ensure bullish CE breakout alignment (Spot >= EMA50) and bearish PE breakdown alignment (Spot <= EMA50).
"""

import os
import sys
import json
import time
import urllib.request
import urllib.error
from pathlib import Path
from datetime import datetime, timezone, timedelta
from typing import Dict, List, Any, Optional

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
SR_FILE = DATA_DIR / "daily_sr_zones.json"
TOKEN_CACHE_FILE = DATA_DIR / "dhan_token_map_cache.json"

IST = timezone(timedelta(hours=5, minutes=30))

class WatchlistScanner:
    """
    Scans live prices against S&R zones, applies Macro 50 EMA Trend Gate,
    and categorizes universe into approaching radar and confirmed watchlists.
    """
    def __init__(self, config: Optional[Dict[str, Any]] = None, proximity_pct: Optional[float] = None, approach_pct: Optional[float] = None):
        cfg = config if isinstance(config, dict) else {}
        prox_val = proximity_pct if proximity_pct is not None else (config if isinstance(config, (int, float)) else cfg.get("filters", {}).get("proximity_pct", 0.75))
        appr_val = approach_pct if approach_pct is not None else cfg.get("filters", {}).get("approach_pct", 2.0)
        self.config = cfg
        self.proximity_pct = float(prox_val)
        self.approach_pct = float(appr_val)
        self.sr_data = self._load_sr_data()
        self.token_map = self._load_token_map()
        self.ema50_map = self._load_ema50_map()
        self.quotes_cache: Dict[str, Any] = {}
        self.last_cache_time: float = 0.0

    def _load_sr_data(self) -> Dict[str, Any]:
        if not SR_FILE.exists():
            return {}
        try:
            with open(SR_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}

    def _load_token_map(self) -> Dict[str, int]:
        if not TOKEN_CACHE_FILE.exists():
            return {}
        try:
            with open(TOKEN_CACHE_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}

    def _load_ema50_map(self) -> Dict[str, float]:
        """Precomputes 50 EMA for underlyings from sqlite history if available, or approximates from reference data."""
        db_path = ROOT / "data" / "fno_daily_candles.sqlite3"
        if not db_path.exists():
            db_path = ROOT.parent / "data" / "fno" / "derived-underlying-history.sqlite3"
        if not db_path.exists():
            # Fallback approximation from reference_close in sr_data
            fallback_map = {}
            for sym, info in self.sr_data.get("resistance_directory", {}).items():
                fallback_map[sym] = float(info.get("reference_close", 0.0))
            return fallback_map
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
        Fetches live real-time marketfeed quotes from DhanHQ for NSE_EQ underlyings.
        Handles chunking (75 per batch) and respects Dhan API rate limits with pacing.
        """
        now = time.time()
        if not force_refresh and (now - self.last_cache_time < 3.0) and self.quotes_cache:
            return self.quotes_cache

        if scrip_ids is None:
            scrip_ids = list(self.token_map.values())

        if not client_id or not access_token or not scrip_ids:
            return self.quotes_cache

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
                if he.code == 429:
                    time.sleep(2.0)
                    try:
                        with urllib.request.urlopen(req, timeout=8) as resp2:
                            res2 = json.loads(resp2.read().decode())
                            if res2.get("status") == "success":
                                all_quotes.update(res2.get("data", {}).get("NSE_EQ", {}))
                    except Exception:
                        if self.quotes_cache:
                            return self.quotes_cache
                        break
            except Exception:
                pass

            if len(scrip_ids) > chunk_size:
                time.sleep(1.0)

        if all_quotes:
            self.quotes_cache.update(all_quotes)
            self.last_cache_time = now

        return self.quotes_cache

    def fetch_live_fno_quotes(
        self,
        client_id: str,
        access_token: str,
        security_ids: List[int]
    ) -> Dict[str, Any]:
        """Fetches live real-time marketfeed quotes from DhanHQ for NSE_FNO option contracts."""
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
        Evaluates proximity against S&R zones and filters by 50 EMA Macro Trend Gate.
        """
        if not self.sr_data:
            self.sr_data = self._load_sr_data()

        proximity_limit = custom_proximity_pct if custom_proximity_pct is not None else self.proximity_pct
        res_dir = self.sr_data.get("resistance_directory", {})
        sup_dir = self.sr_data.get("support_directory", {})
        id_to_sym = {str(v): k for k, v in self.token_map.items()}

        approaching_resistance: List[Dict] = []
        approaching_support: List[Dict] = []
        resistance_watchlist: List[Dict] = []
        support_watchlist: List[Dict] = []

        for scrip_str, quote in live_quotes.items():
            sym = quote.get("symbol") or id_to_sym.get(str(scrip_str)) or (str(scrip_str) if (str(scrip_str) in res_dir or str(scrip_str) in sup_dir) else None)
            if not sym:
                continue

            cmp = float(quote.get("last_price") or quote.get("ltp") or 0.0)
            if cmp <= 0:
                continue

            ohlc = quote.get("ohlc", {})
            open_p = float(ohlc.get("open", cmp))
            day_high = float(ohlc.get("high", cmp))
            day_low = float(ohlc.get("low", cmp))
            day_vol = int(quote.get("volume", 0))

            res_info = res_dir.get(sym, {})
            sup_info = sup_dir.get(sym, {})
            lot_size = int(res_info.get("lot_size", sup_info.get("lot_size", 1)))

            nearest_res = res_info.get("nearest_resistance")
            nearest_sup = sup_info.get("nearest_support")
            atr = float(res_info.get("atr50", cmp * 0.02))

            # Resistance Evaluation
            if nearest_res:
                res_top = float(nearest_res["top"])
                res_bot = float(nearest_res["bottom"])
                dist_res_pct = round(((res_bot - cmp) / cmp) * 100.0, 2)
                ema_val = self.ema50_map.get(sym, cmp)
                ce_trend_aligned = (cmp >= ema_val)

                breakout_buffer_res = max(0.5 * atr, cmp * 0.015)
                is_approaching_res = (cmp <= res_top + breakout_buffer_res) and (cmp >= res_bot - max(atr, cmp * (self.approach_pct / 100.0)))
                if is_approaching_res:
                    status_res = "RESISTANCE_BREAKOUT_ACTIVE" if cmp > res_top else "APPROACHING_RESISTANCE"
                    ce_momentum = bool((cmp >= open_p) or (day_high > day_low and cmp >= day_low + 0.50 * (day_high - day_low)))
                    item_res = {
                        "symbol": sym,
                        "scrip_id": int(scrip_str) if str(scrip_str).isdigit() else self.token_map.get(sym, 0),
                        "cmp": cmp,
                        "open": open_p,
                        "day_high": day_high,
                        "day_low": day_low,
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

                    is_in_res_wl = (
                        (dist_res_pct <= proximity_limit and cmp >= res_bot - 0.35 * atr) or
                        (res_bot <= cmp <= res_top + breakout_buffer_res)
                    )
                    if is_in_res_wl:
                        wl_res_copy = dict(item_res)
                        wl_res_copy["status"] = "RESISTANCE_BREAKOUT_ACTIVE" if cmp > res_top else "RESISTANCE_WATCHLIST_ACTIVE"
                        resistance_watchlist.append(wl_res_copy)

            # Support Evaluation
            if nearest_sup:
                sup_top = float(nearest_sup["top"])
                sup_bot = float(nearest_sup["bottom"])
                dist_sup_pct = round(((cmp - sup_top) / cmp) * 100.0, 2)
                ema_val = self.ema50_map.get(sym, cmp)
                pe_trend_aligned = (cmp <= ema_val)

                breakdown_buffer_sup = max(0.5 * atr, cmp * 0.015)
                is_approaching_sup = (cmp >= sup_bot - breakdown_buffer_sup) and (cmp <= sup_top + max(atr, cmp * (self.approach_pct / 100.0)))
                if is_approaching_sup:
                    status_sup = "SUPPORT_BREAKDOWN_ACTIVE" if cmp < sup_bot else "APPROACHING_SUPPORT"
                    pe_momentum = bool((cmp <= open_p) or (day_high > day_low and cmp <= day_low + 0.50 * (day_high - day_low)))
                    item_sup = {
                        "symbol": sym,
                        "scrip_id": int(scrip_str) if str(scrip_str).isdigit() else self.token_map.get(sym, 0),
                        "cmp": cmp,
                        "open": open_p,
                        "day_high": day_high,
                        "day_low": day_low,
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

                    is_in_sup_wl = (
                        (dist_sup_pct <= proximity_limit and cmp <= sup_top + 0.35 * atr) or
                        (sup_bot - breakdown_buffer_sup <= cmp <= sup_top)
                    )
                    if is_in_sup_wl:
                        wl_sup_copy = dict(item_sup)
                        wl_sup_copy["status"] = "SUPPORT_BREAKDOWN_ACTIVE" if cmp < sup_bot else "SUPPORT_WATCHLIST_ACTIVE"
                        support_watchlist.append(wl_sup_copy)

        approaching_resistance.sort(key=lambda x: x["distance_pct"])
        approaching_support.sort(key=lambda x: x["distance_pct"])
        resistance_watchlist.sort(key=lambda x: (not x.get("trend_aligned", False), not x.get("intraday_momentum", False), x["distance_pct"]))
        support_watchlist.sort(key=lambda x: (not x.get("trend_aligned", False), not x.get("intraday_momentum", False), x["distance_pct"]))

        return {
            "step2_approaching_resistance": approaching_resistance,
            "step3_approaching_support": approaching_support,
            "step4_resistance_watchlist": resistance_watchlist,
            "step5_support_watchlist": support_watchlist,
            "resistance_pool": resistance_watchlist,
            "support_pool": support_watchlist,
            "approaching_radar": approaching_resistance + approaching_support
        }

    def _load_offline_eod_quotes(self) -> Dict[str, Any]:
        """
        Loads authentic official EOD session quotes directly from data/fno_daily_candles.sqlite3.
        Provides genuine real OHLCV data without requiring broker API credentials.
        """
        quotes = {}
        candles_db = DATA_DIR / "fno_daily_candles.sqlite3"
        if candles_db.exists():
            try:
                conn = sqlite3.connect(str(candles_db))
                cur = conn.cursor()
                cur.execute("SELECT MAX(timestamp) FROM candles")
                row = cur.fetchone()
                latest_ts = row[0] if row else None
                if latest_ts:
                    cur.execute("""
                        SELECT i.symbol, c.open, c.high, c.low, c.close, c.volume
                        FROM candles c
                        JOIN instruments i ON c.instrument_id = i.id
                        WHERE c.timestamp = ?
                    """, (latest_ts,))
                    sym_to_scrip = self.token_map
                    for r in cur.fetchall():
                        sym, o_p, h_p, l_p, c_p, vol = r[0], float(r[1]), float(r[2]), float(r[3]), float(r[4]), int(r[5])
                        scrip_id = sym_to_scrip.get(sym)
                        if scrip_id:
                            quotes[str(scrip_id)] = {
                                "last_price": c_p,
                                "volume": vol,
                                "ohlc": {"open": o_p, "high": h_p, "low": l_p, "close": c_p}
                            }
                conn.close()
                if quotes:
                    return quotes
            except Exception:
                pass

        # Fallback to daily_sr_zones.json reference_close
        if self.sr_data:
            for sym, scrip_id in self.token_map.items():
                res_info = self.sr_data.get("resistance_directory", {}).get(sym, {})
                sup_info = self.sr_data.get("support_directory", {}).get(sym, {})
                ref_close = float(res_info.get("reference_close", sup_info.get("reference_close", 0.0)))
                ref_vol = int(res_info.get("volume", sup_info.get("volume", 500000)))
                if ref_close > 0:
                    quotes[str(scrip_id)] = {
                        "last_price": ref_close,
                        "volume": ref_vol,
                        "ohlc": {"open": ref_close, "high": ref_close, "low": ref_close, "close": ref_close}
                    }
        return quotes

    def scan_universe(self, client_id: str = "", access_token: str = "") -> Dict[str, Any]:
        """
        Executes complete scanning cycle across the 216 F&O instruments.
        Selects Top 3 Resistance stocks and Top 3 Support stocks.
        """
        cid = client_id or os.environ.get("DHAN_CLIENT_ID", self.config.get("broker", {}).get("dhan_client_id", ""))
        tok = access_token or os.environ.get("DHAN_ACCESS_TOKEN", self.config.get("broker", {}).get("dhan_access_token", ""))

        quotes = {}
        if cid and tok:
            quotes = self.fetch_live_quotes(cid, tok)

        if not quotes:
            quotes = self._load_offline_eod_quotes()

        proximity_res = self.evaluate_market_proximity(quotes)
        res_pool = proximity_res.get("step4_resistance_watchlist", []) or proximity_res.get("step2_approaching_resistance", [])
        sup_pool = proximity_res.get("step5_support_watchlist", []) or proximity_res.get("step3_approaching_support", [])

        # Underlying Equity Liquidity Gate (Volume & Turnover filter)
        m_scanner = self.config.get("market_scanner", {})
        min_u_vol = m_scanner.get("min_underlying_volume", 0)
        min_u_to_cr = m_scanner.get("min_underlying_turnover_cr", 0.0)

        if min_u_vol > 0 or min_u_to_cr > 0:
            res_pool = [
                x for x in res_pool 
                if (min_u_vol == 0 or x.get("volume", 0) >= min_u_vol) and 
                   (min_u_to_cr == 0 or (x.get("volume", 0) * x.get("cmp", 0.0) / 1e7) >= min_u_to_cr)
            ]
            sup_pool = [
                x for x in sup_pool 
                if (min_u_vol == 0 or x.get("volume", 0) >= min_u_vol) and 
                   (min_u_to_cr == 0 or (x.get("volume", 0) * x.get("cmp", 0.0) / 1e7) >= min_u_to_cr)
            ]

        res_pool.sort(key=lambda x: (not x.get("trend_aligned", False), x.get("distance_pct", 99.0)))
        sup_pool.sort(key=lambda x: (not x.get("trend_aligned", False), x.get("distance_pct", 99.0)))

        return {
            "resistance_watchlist": res_pool[:3],
            "support_watchlist": sup_pool[:3],
            "raw_proximity": proximity_res,
            "quotes": quotes
        }

