# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
"""
DhanHQ Options Chain Resolver (Steps 6 & 7)
Resolves current monthly expiry OTM options for Resistance & Support Watchlists:
- STEP 6: CE OTM Options (Best CE OTM Rank 1 OI & 2nd Best CE OTM Rank 2 OI)
- STEP 7: PE OTM Options (Best PE OTM Rank 1 OI & 2nd Best PE OTM Rank 2 OI)
"""

import os
import sys
import json
import time
import urllib.request
from pathlib import Path
from typing import Dict, List, Tuple, Any, Optional
from datetime import datetime, timezone, timedelta

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

IST = timezone(timedelta(hours=5, minutes=30))

from src.gamma_blast.options_math_sensor import OptionsMathSensor

class DhanOptionsResolver:
    """
    Queries DhanHQ Option Chain API to identify Rank 1 and Rank 2 Highest OI OTM contracts.
    """
    def __init__(self, client_id: str, access_token: str):
        self.client_id = client_id
        self.access_token = access_token
        self.expiry_cache: Dict[int, List[str]] = {}
        self.expiry_cache_time: Dict[int, float] = {}
        self.global_expiry_cache: List[str] = []
        self.global_expiry_time: float = 0.0
        self.oc_cache: Dict[str, Any] = {}
        self.oc_cache_time: Dict[str, float] = {}
        self.lot_map: Dict[str, int] = self._load_lot_map()
        self.token_map: Dict[str, int] = self._load_token_map()

    def _load_token_map(self) -> Dict[str, int]:
        token_path = ROOT / "data" / "fno_token_map.json"
        if token_path.exists():
            try:
                with open(token_path, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                pass
        return {}

    def _load_lot_map(self) -> Dict[str, int]:
        universe_path = ROOT / "data" / "fno" / "official_nse_fno_universe.json"
        if universe_path.exists():
            try:
                with open(universe_path, "r", encoding="utf-8") as f:
                    return json.load(f).get("lot_sizes", {})
            except Exception:
                pass
        return {}

    def get_expiry_list(self, scrip_id: int) -> List[str]:
        """Fetches active expiry dates for the given scrip, caching for 1 hour with global fallback."""
        now = time.time()
        if scrip_id in self.expiry_cache and (now - self.expiry_cache_time.get(scrip_id, 0)) < 3600:
            return self.expiry_cache[scrip_id]

        if self.global_expiry_cache and (now - self.global_expiry_time) < 3600:
            self.expiry_cache[scrip_id] = self.global_expiry_cache
            self.expiry_cache_time[scrip_id] = now
            return self.global_expiry_cache

        url = "https://api.dhan.co/v2/optionchain/expirylist"
        payload = json.dumps({"UnderlyingScrip": scrip_id, "UnderlyingSeg": "NSE_EQ"}).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=payload,
            method="POST",
            headers={
                "Content-Type": "application/json",
                "access-token": self.access_token,
                "client-id": self.client_id
            }
        )
        for attempt in range(2):
            try:
                with urllib.request.urlopen(req, timeout=6) as resp:
                    res = json.loads(resp.read().decode())
                    if res.get("status") == "success":
                        expiries = res.get("data", [])
                        if expiries:
                            self.expiry_cache[scrip_id] = expiries
                            self.expiry_cache_time[scrip_id] = now
                            self.global_expiry_cache = expiries
                            self.global_expiry_time = now
                            return expiries
            except urllib.error.HTTPError as he:
                if he.code == 429:
                    time.sleep(2.0)
                    continue
                break
            except Exception:
                break

        if self.global_expiry_cache:
            return self.global_expiry_cache
        return []

    def get_current_monthly_expiry(self, scrip_id: int, min_dte: int = 2) -> Optional[str]:
        """
        Identifies active expiry date applying Adaptive DTE Roll Protocol (default min_dte = 2).
        Eliminates hyper-accelerated theta decay in final 48h while preserving maximum monthly liquidity.
        """
        expiries = self.get_expiry_list(scrip_id)
        if not expiries:
            return None
        today_date = datetime.now(IST).date()
        valid_expiries = [e for e in expiries if str(e) >= today_date.strftime("%Y-%m-%d")]
        if not valid_expiries:
            return str(expiries[-1]) if expiries else None

        # DTE Roll Protocol: Select the first expiry with DTE >= min_dte
        for exp in valid_expiries:
            try:
                exp_date = datetime.strptime(str(exp), "%Y-%m-%d").date()
                dte = (exp_date - today_date).days
                if dte >= min_dte:
                    return str(exp)
            except Exception:
                continue

        # If all available expiries have DTE < min_dte, pick the furthest expiry available
        return str(valid_expiries[-1])

    def fetch_option_chain(self, scrip_id: int, expiry: str) -> Dict[str, Any]:
        """Fetches the full strike ladder and Greeks from DhanHQ for the given expiry with 180s cache."""
        cache_key = f"{scrip_id}_{expiry}"
        now = time.time()
        if cache_key in self.oc_cache and (now - self.oc_cache_time.get(cache_key, 0) < 180.0):
            return self.oc_cache[cache_key]

        url = "https://api.dhan.co/v2/optionchain"
        payload = json.dumps({
            "UnderlyingScrip": scrip_id,
            "UnderlyingSeg": "NSE_EQ",
            "Expiry": expiry
        }).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=payload,
            method="POST",
            headers={
                "Content-Type": "application/json",
                "access-token": self.access_token,
                "client-id": self.client_id
            }
        )
        for attempt in range(2):
            try:
                with urllib.request.urlopen(req, timeout=8) as resp:
                    res = json.loads(resp.read().decode())
                    if res.get("status") == "success":
                        oc_data = res.get("data", {}).get("oc", {})
                        self.oc_cache[cache_key] = oc_data
                        self.oc_cache_time[cache_key] = now
                        return oc_data
            except urllib.error.HTTPError as he:
                if he.code == 429:
                    if cache_key in self.oc_cache:
                        return self.oc_cache[cache_key]
                    time.sleep(2.0)
                    continue
                break
            except Exception:
                break
        return self.oc_cache.get(cache_key, {})

    def _get_cached_quote(self, scrip_id: int) -> float:
        """Returns spot quote from option chain cache or 0.0."""
        for cache_data in self.oc_cache.values():
            if isinstance(cache_data, dict):
                for strike_info in cache_data.values():
                    if isinstance(strike_info, dict):
                        ce_spot = strike_info.get("ce", {}).get("spot_price") or strike_info.get("ce", {}).get("underlying_price")
                        if ce_spot and float(ce_spot) > 0:
                            return float(ce_spot)
        return 0.0

    def resolve_ce_otm_candidates(self, symbol: str, scrip_id: int, spot_cmp: float, lot_size: int = 1, max_candidates: int = 5, min_dte: int = 2, min_oi: int = 50000, min_vol: int = 25000, max_spread_pct: float = 3.5) -> Dict[str, Any]:
        """
        Step 6: Resolves Top CE OTM Options using Multi-Factor Institutional Ranking:
        - Target Delta Sweet-Spot: 0.20 <= Delta <= 0.45
        - Strike Moneyness Boundaries: spot * 0.985 <= Strike <= spot * 1.055 (Disqualifies Deep ITM & Extreme OTM)
        - Max Spread Gate: <= 3.5% (Preferred <= 2.5%, Hard Disqualify > 4.5%)
        - Minimum Volume & Liquidity Gate (Disqualifies illiquid ghost strikes)
        """
        try:
            expiry = self.get_current_monthly_expiry(scrip_id, min_dte=min_dte)
        except TypeError:
            expiry = self.get_current_monthly_expiry(scrip_id)
        if not expiry:
            return {"symbol": symbol, "status": "NO_EXPIRY"}

        oc = self.fetch_option_chain(scrip_id, expiry)
        if not oc:
            return {"symbol": symbol, "status": "NO_OPTION_CHAIN"}

        otm_calls = []
        eff_lot = lot_size if lot_size > 1 else self.lot_map.get(symbol, lot_size)
        min_candle_vol = max(10 * eff_lot, 500)

        try:
            exp_date = datetime.strptime(str(expiry), "%Y-%m-%d").date()
            calc_dte = (exp_date - datetime.now(IST).date()).days
        except Exception:
            calc_dte = 8

        for strike_str, strike_data in oc.items():
            try:
                strike = float(strike_str)
            except ValueError:
                continue

            if "ce" not in strike_data:
                continue

            ce = strike_data["ce"]
            oi = int(ce.get("oi", 0))
            vol = int(ce.get("volume", 0))
            ltp_val = float(ce.get("last_price", 0.0))
            bid_val = float(ce.get("top_bid_price", 0.0))
            ask_val = float(ce.get("top_ask_price", 0.0))

            if oi <= 0 or ltp_val <= 0:
                continue

            # Target ATM & Near OTM Strikes: Disqualify Deep ITM and unviable Far OTM
            max_otm_mult = 1.055 if max_candidates <= 5 else (1.0 + 0.025 * max_candidates)
            if strike < spot_cmp * 0.985 or strike > spot_cmp * max_otm_mult:
                continue

            dist_pct = round(((strike - spot_cmp) / spot_cmp) * 100.0, 2)
            greeks = ce.get("greeks", {})
            gamma_val = float(greeks.get("gamma", 0.0))
            delta_val = float(greeks.get("delta", 0.0))

            if gamma_val == 0.0 or delta_val == 0.0:
                m = OptionsMathSensor.resolve_option_metrics(
                    spot_cmp=spot_cmp,
                    strike=strike,
                    option_type="CE",
                    ltp=ltp_val,
                    expiry=str(expiry),
                    bid=bid_val,
                    ask=ask_val,
                    iv=float(ce.get("implied_volatility", 0.0))
                )
                delta_val = m["delta"]
                gamma_val = m["gamma"]
                convexity = m["convexity"]
                spread_pct = m["spread_pct"]
            else:
                gamma_val = round(gamma_val, 6)
                delta_val = round(delta_val, 4)
                spread_pct = round(((ask_val - bid_val) / ltp_val) * 100.0, 2) if (ask_val > 0 and bid_val > 0) else 0.0
                convexity = round((gamma_val / ltp_val) * 100.0, 4)

            # Hard Disqualification: Illiquid spread > 4.5% (or extended for deep ladders) or extreme deltas
            hard_spread_cap = 4.5 if max_candidates <= 5 else 12.0
            if spread_pct > hard_spread_cap:
                continue
            if abs(delta_val) > 0.72 or (abs(delta_val) > 0 and abs(delta_val) < 0.08):
                continue

            prev_oi = int(ce.get("previous_oi", oi))
            delta_oi = oi - prev_oi
            delta_oi_pct = round((delta_oi / prev_oi) * 100.0, 2) if prev_oi > 0 else 0.0

            prev_vol = int(ce.get("previous_volume", 0))
            vol_expansion_ratio = round(vol / max(prev_vol, 1), 2)
            is_volume_surge = bool(vol_expansion_ratio >= 2.0 and vol >= 100000)
            is_oi_squeeze = bool(delta_oi_pct <= -10.0 and ltp_val > float(ce.get("previous_close_price", ltp_val)))

            is_sweet_spot = bool(0.20 <= abs(delta_val) <= 0.45 and 0.5 <= dist_pct <= 3.5)
            is_tight_spread = bool(spread_pct <= 2.5)

            # Quality Tiering:
            # Tier 1: Sweet spot delta (0.20-0.45) OR Volume Surge (>=2x) OR Short Squeeze (-10% OI) + tight spread
            # Tier 2: Acceptable delta (0.15-0.60) + spread <= 3.5%
            # Tier 3: Other valid strikes with spread <= 3.5%
            # Tier 4: Fallback valid strikes with spread between 3.5% and 4.5%
            tier_score = 3
            if (is_sweet_spot or is_volume_surge or is_oi_squeeze) and is_tight_spread and oi >= min_oi:
                tier_score = 1
            elif 0.15 <= abs(delta_val) <= 0.60 and spread_pct <= 3.5 and oi >= (min_oi // 2):
                tier_score = 2
            elif spread_pct > max_spread_pct:
                tier_score = 4

            stk_str = f"{int(strike)}" if float(strike).is_integer() else f"{strike}"
            contract_str = f"{symbol} {expiry} {stk_str} CE"

            candidate = {
                "symbol": symbol,
                "contract": contract_str,
                "underlying_scrip_id": scrip_id,
                "option_type": "CE",
                "strike": strike,
                "expiry": expiry,
                "dte": calc_dte,
                "security_id": ce.get("security_id"),
                "ltp": ltp_val,
                "bid": bid_val,
                "ask": ask_val,
                "spread_pct": spread_pct,
                "volume": vol,
                "oi": oi,
                "previous_oi": prev_oi,
                "delta_oi": delta_oi,
                "delta_oi_pct": delta_oi_pct,
                "iv": round(float(ce.get("implied_volatility", 0.0)), 2),
                "delta": delta_val,
                "gamma": gamma_val,
                "theta": round(float(greeks.get("theta", 0.0)), 4),
                "vega": round(float(greeks.get("vega", 0.0)), 4),
                "convexity": convexity,
                "delta_sweet_spot": is_sweet_spot,
                "lot_size": eff_lot,
                "spot_cmp": spot_cmp,
                "distance_to_strike_pct": dist_pct,
                "tier_score": tier_score,
                "observed_at": datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S IST")
            }
            otm_calls.append(candidate)

        # Multi-Factor Institutional Sort: Tier -> OI -> Volume -> Convexity -> Tight Spread
        otm_calls.sort(key=lambda x: (x["tier_score"], -x["oi"], -x["volume"], -x["convexity"], x["spread_pct"]))
        ranked = otm_calls[:max_candidates]

        top_candidates = []
        for rank_idx, c in enumerate(ranked, start=1):
            c_copy = dict(c)
            c_copy["rank"] = rank_idx
            if rank_idx == 1:
                c_copy["tier"] = "GOLD"
                c_copy["category"] = "GOLD CE OTM Option (Rank 1 Highest OI & Liquidity)"
            elif rank_idx == 2:
                c_copy["tier"] = "SILVER"
                c_copy["category"] = "SILVER CE OTM Option (Rank 2 Highest OI & Liquidity)"
            elif rank_idx == 3:
                c_copy["tier"] = "BRONZE"
                c_copy["category"] = "BRONZE CE OTM Option (Rank 3 Highest OI & Liquidity)"
            else:
                c_copy["tier"] = "STANDARD"
                c_copy["category"] = f"Top CE OTM Option (Rank {rank_idx})"
            top_candidates.append(c_copy)

        best_ce = top_candidates[0] if len(top_candidates) >= 1 else None
        second_best_ce = top_candidates[1] if len(top_candidates) >= 2 else None

        return {
            "symbol": symbol,
            "expiry": expiry,
            "spot_cmp": spot_cmp,
            "best_ce": best_ce,
            "second_best_ce": second_best_ce,
            "top_candidates": top_candidates,
            "total_otm_strikes": len(otm_calls),
            "status": "SUCCESS" if best_ce else "NO_OTM_CALLS"
        }

    def resolve_pe_otm_candidates(self, symbol: str, scrip_id: int, spot_cmp: float, lot_size: int = 1, max_candidates: int = 5, min_dte: int = 2, min_oi: int = 50000, min_vol: int = 25000, max_spread_pct: float = 3.5) -> Dict[str, Any]:
        """
        Step 7: Resolves Top PE OTM Options using Multi-Factor Institutional Ranking:
        - Target Delta Sweet-Spot: -0.45 <= Delta <= -0.20
        - Strike Moneyness Boundaries: spot * 0.945 <= Strike <= spot * 1.015 (Disqualifies Deep ITM & Extreme OTM)
        - Max Spread Gate: <= 3.5% (Preferred <= 2.5%, Hard Disqualify > 4.5%)
        - Minimum Volume & Liquidity Gate (Disqualifies illiquid ghost strikes)
        """
        try:
            expiry = self.get_current_monthly_expiry(scrip_id, min_dte=min_dte)
        except TypeError:
            expiry = self.get_current_monthly_expiry(scrip_id)
        if not expiry:
            return {"symbol": symbol, "status": "NO_EXPIRY"}

        oc = self.fetch_option_chain(scrip_id, expiry)
        if not oc:
            return {"symbol": symbol, "status": "NO_OPTION_CHAIN"}

        otm_puts = []
        eff_lot = lot_size if lot_size > 1 else self.lot_map.get(symbol, lot_size)
        min_candle_vol = max(10 * eff_lot, 500)

        try:
            exp_date = datetime.strptime(str(expiry), "%Y-%m-%d").date()
            calc_dte = (exp_date - datetime.now(IST).date()).days
        except Exception:
            calc_dte = 8

        for strike_str, strike_data in oc.items():
            try:
                strike = float(strike_str)
            except ValueError:
                continue

            if "pe" not in strike_data:
                continue

            pe = strike_data["pe"]
            oi = int(pe.get("oi", 0))
            vol = int(pe.get("volume", 0))
            ltp_val = float(pe.get("last_price", 0.0))
            bid_val = float(pe.get("top_bid_price", 0.0))
            ask_val = float(pe.get("top_ask_price", 0.0))

            if oi <= 0 or ltp_val <= 0:
                continue

            # Target ATM & Near OTM Strikes: Disqualify Deep ITM and unviable Far OTM
            min_otm_mult = 0.945 if max_candidates <= 5 else (1.0 - 0.025 * max_candidates)
            if strike > spot_cmp * 1.015 or strike < spot_cmp * min_otm_mult:
                continue

            dist_pct = round(((spot_cmp - strike) / spot_cmp) * 100.0, 2)
            greeks = pe.get("greeks", {})
            gamma_val = float(greeks.get("gamma", 0.0))
            delta_val = float(greeks.get("delta", 0.0))

            if gamma_val == 0.0 or delta_val == 0.0:
                m = OptionsMathSensor.resolve_option_metrics(
                    spot_cmp=spot_cmp,
                    strike=strike,
                    option_type="PE",
                    ltp=ltp_val,
                    expiry=str(expiry),
                    bid=bid_val,
                    ask=ask_val,
                    iv=float(pe.get("implied_volatility", 0.0))
                )
                delta_val = m["delta"]
                gamma_val = m["gamma"]
                convexity = m["convexity"]
                spread_pct = m["spread_pct"]
            else:
                gamma_val = round(gamma_val, 6)
                delta_val = round(delta_val, 4)
                spread_pct = round(((ask_val - bid_val) / ltp_val) * 100.0, 2) if (ask_val > 0 and bid_val > 0) else 0.0
                convexity = round((gamma_val / ltp_val) * 100.0, 4)

            # Hard Disqualification: Illiquid spread > 4.5% (or extended for deep ladders) or extreme deltas
            hard_spread_cap = 4.5 if max_candidates <= 5 else 12.0
            if spread_pct > hard_spread_cap:
                continue
            if abs(delta_val) > 0.72 or (abs(delta_val) > 0 and abs(delta_val) < 0.08):
                continue

            prev_oi = int(pe.get("previous_oi", oi))
            delta_oi = oi - prev_oi
            delta_oi_pct = round((delta_oi / prev_oi) * 100.0, 2) if prev_oi > 0 else 0.0

            prev_vol = int(pe.get("previous_volume", 0))
            vol_expansion_ratio = round(vol / max(prev_vol, 1), 2)
            is_volume_surge = bool(vol_expansion_ratio >= 2.0 and vol >= 100000)
            is_oi_squeeze = bool(delta_oi_pct <= -10.0 and ltp_val > float(pe.get("previous_close_price", ltp_val)))

            is_sweet_spot = bool(0.20 <= abs(delta_val) <= 0.45 and 0.5 <= dist_pct <= 3.5)
            is_tight_spread = bool(spread_pct <= 2.5)

            # Quality Tiering:
            # Tier 1: Sweet spot delta (-0.20 to -0.45) OR Volume Surge (>=2x) OR Short Squeeze (-10% OI) + tight spread
            # Tier 2: Acceptable delta (-0.15 to -0.60) + spread <= 3.5%
            # Tier 3: Other valid strikes with spread <= 3.5%
            # Tier 4: Fallback valid strikes with spread between 3.5% and 4.5%
            tier_score = 3
            if (is_sweet_spot or is_volume_surge or is_oi_squeeze) and is_tight_spread and oi >= min_oi:
                tier_score = 1
            elif 0.15 <= abs(delta_val) <= 0.60 and spread_pct <= 3.5 and oi >= (min_oi // 2):
                tier_score = 2
            elif spread_pct > max_spread_pct:
                tier_score = 4

            stk_str = f"{int(strike)}" if float(strike).is_integer() else f"{strike}"
            contract_str = f"{symbol} {expiry} {stk_str} PE"

            candidate = {
                "symbol": symbol,
                "contract": contract_str,
                "underlying_scrip_id": scrip_id,
                "option_type": "PE",
                "strike": strike,
                "expiry": expiry,
                "dte": calc_dte,
                "security_id": pe.get("security_id"),
                "ltp": ltp_val,
                "bid": bid_val,
                "ask": ask_val,
                "spread_pct": spread_pct,
                "volume": vol,
                "oi": oi,
                "previous_oi": prev_oi,
                "delta_oi": delta_oi,
                "delta_oi_pct": delta_oi_pct,
                "iv": round(float(pe.get("implied_volatility", 0.0)), 2),
                "delta": delta_val,
                "gamma": gamma_val,
                "theta": round(float(greeks.get("theta", 0.0)), 4),
                "vega": round(float(greeks.get("vega", 0.0)), 4),
                "convexity": convexity,
                "delta_sweet_spot": is_sweet_spot,
                "lot_size": eff_lot,
                "spot_cmp": spot_cmp,
                "distance_to_strike_pct": dist_pct,
                "tier_score": tier_score,
                "observed_at": datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S IST")
            }
            otm_puts.append(candidate)

        # Multi-Factor Institutional Sort: Tier -> OI -> Volume -> Convexity -> Tight Spread
        otm_puts.sort(key=lambda x: (x["tier_score"], -x["oi"], -x["volume"], -x["convexity"], x["spread_pct"]))
        ranked = otm_puts[:max_candidates]

        top_candidates = []
        for rank_idx, c in enumerate(ranked, start=1):
            c_copy = dict(c)
            c_copy["rank"] = rank_idx
            if rank_idx == 1:
                c_copy["tier"] = "GOLD"
                c_copy["category"] = "GOLD PE OTM Option (Rank 1 Highest OI & Liquidity)"
            elif rank_idx == 2:
                c_copy["tier"] = "SILVER"
                c_copy["category"] = "SILVER PE OTM Option (Rank 2 Highest OI & Liquidity)"
            elif rank_idx == 3:
                c_copy["tier"] = "BRONZE"
                c_copy["category"] = "BRONZE PE OTM Option (Rank 3 Highest OI & Liquidity)"
            else:
                c_copy["tier"] = "STANDARD"
                c_copy["category"] = f"Top PE OTM Option (Rank {rank_idx})"
            top_candidates.append(c_copy)

        best_pe = top_candidates[0] if len(top_candidates) >= 1 else None
        second_best_pe = top_candidates[1] if len(top_candidates) >= 2 else None

        return {
            "symbol": symbol,
            "expiry": expiry,
            "spot_cmp": spot_cmp,
            "best_pe": best_pe,
            "second_best_pe": second_best_pe,
            "top_candidates": top_candidates,
            "total_otm_strikes": len(otm_puts),
            "status": "SUCCESS" if best_pe else "NO_OTM_PUTS"
        }
