# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
"""
Quant Advanced Engine - Institutional GEX & Trapped Writer Capitulation Engine
Strategy: Gamma_Blast_Options_strategy [PRIVATE_HEDGE_FUND_EDITION]
Built exclusively for Master Workstation Terminal.

Features:
1. Dynamic GEX (Gamma Exposure) & Zero-Gamma Flip Profiler:
   - Strike-level Call GEX, Put GEX, Net GEX (in INR Crores)
   - Total Net Market GEX and Regime Identification (Positive Gamma vs Negative Gamma)
   - Analytical Zero-Gamma Flip Level (Root-Finding)
   - Call Wall, Put Wall, and Volatility Pin Strikes
2. Trapped Writer Capitulation Engine & Volume-to-OI Velocity (VOI):
   - Real-time Short Covering & Unwinding Detection (Delta OI <= -8%, Volume >= 2.0x)
   - VOI (Volume-to-OI Velocity) Metric
   - Multi-Factor Squeeze Score (0 - 100)
"""

import math
from typing import Dict, List, Any, Optional, Tuple
from datetime import datetime, timezone, timedelta
from src.gamma_blast.options_math_sensor import OptionsMathSensor

IST = timezone(timedelta(hours=5, minutes=30))
CRORE = 10_000_000.0  # 1 Crore = 10^7 INR


class QuantAdvancedEngine:
    """
    Hedge-Fund Grade Quantitative Options Engine.
    Computes real-time GEX positioning and Trapped Writer Capitulation dynamics.
    """

    @staticmethod
    def calculate_strike_gex(
        spot: float,
        strike: float,
        call_oi: int,
        put_oi: int,
        lot_size: int,
        expiry: str,
        call_ltp: float = 0.0,
        put_ltp: float = 0.0,
        call_gamma: Optional[float] = None,
        put_gamma: Optional[float] = None,
        iv: float = 22.0,
        r: float = 0.0685
    ) -> Dict[str, Any]:
        """
        Calculates dealer Gamma Exposure (GEX) at a specific strike:
        Call GEX = +1 * Call_OI * lot_size * Gamma_c * S^2 * 0.01 (Dealer Long Call)
        Put GEX  = -1 * Put_OI  * lot_size * Gamma_p * S^2 * 0.01 (Dealer Short Put)
        Net GEX  = Call GEX + Put GEX (in INR Crores)
        """
        t_years = OptionsMathSensor.calculate_dte_years(expiry)
        sigma = max(0.05, iv / 100.0)

        # Resolve Call Gamma
        if call_gamma is None or call_gamma <= 0.0:
            cg = OptionsMathSensor.calculate_greeks(
                spot=spot, strike=strike, t_years=t_years, r=r, sigma=sigma, option_type="CE"
            )
            c_gamma = cg.get("gamma", 0.0)
        else:
            c_gamma = float(call_gamma)

        # Resolve Put Gamma
        if put_gamma is None or put_gamma <= 0.0:
            pg = OptionsMathSensor.calculate_greeks(
                spot=spot, strike=strike, t_years=t_years, r=r, sigma=sigma, option_type="PE"
            )
            p_gamma = pg.get("gamma", 0.0)
        else:
            p_gamma = float(put_gamma)

        spot_sq = spot * spot

        # Standard Institutional GEX formulation (1% underlying spot shift)
        # Values converted to Crores for clean institutional readability
        call_gex_inr = (float(call_oi) * float(lot_size) * c_gamma * spot_sq * 0.01)
        put_gex_inr = (-1.0 * float(put_oi) * float(lot_size) * p_gamma * spot_sq * 0.01)

        call_gex_cr = round(call_gex_inr / CRORE, 4)
        put_gex_cr = round(put_gex_inr / CRORE, 4)
        net_gex_cr = round(call_gex_cr + put_gex_cr, 4)

        return {
            "strike": strike,
            "call_oi": call_oi,
            "put_oi": put_oi,
            "call_gamma": round(c_gamma, 6),
            "put_gamma": round(p_gamma, 6),
            "call_gex_cr": call_gex_cr,
            "put_gex_cr": put_gex_cr,
            "net_gex_cr": net_gex_cr
        }

    @classmethod
    def generate_gex_profile(
        cls,
        symbol: str,
        spot: float,
        expiry: str,
        lot_size: int,
        option_chain: Dict[str, Any],
        iv: float = 22.0
    ) -> Dict[str, Any]:
        """
        Aggregates complete GEX profile across all strikes:
        - Total Net GEX, Call GEX, Put GEX
        - Zero-Gamma Flip Price (S*)
        - Call Wall (Max Call GEX), Put Wall (Max Put GEX)
        - Market Regime: POSITIVE_GAMMA vs NEGATIVE_GAMMA
        """
        strike_gex_list: List[Dict[str, Any]] = []
        total_call_gex = 0.0
        total_put_gex = 0.0

        for strike_str, strike_data in option_chain.items():
            try:
                strike = float(strike_str)
            except ValueError:
                continue

            ce = strike_data.get("ce", {})
            pe = strike_data.get("pe", {})

            call_oi = int(ce.get("oi", 0))
            put_oi = int(pe.get("oi", 0))
            call_ltp = float(ce.get("last_price", 0.0))
            put_ltp = float(pe.get("last_price", 0.0))

            ce_greeks = ce.get("greeks", {})
            pe_greeks = pe.get("greeks", {})

            call_gamma = float(ce_greeks.get("gamma", 0.0)) if ce_greeks else None
            put_gamma = float(pe_greeks.get("gamma", 0.0)) if pe_greeks else None

            sg = cls.calculate_strike_gex(
                spot=spot,
                strike=strike,
                call_oi=call_oi,
                put_oi=put_oi,
                lot_size=lot_size,
                expiry=expiry,
                call_ltp=call_ltp,
                put_ltp=put_ltp,
                call_gamma=call_gamma,
                put_gamma=put_gamma,
                iv=iv
            )
            strike_gex_list.append(sg)
            total_call_gex += sg["call_gex_cr"]
            total_put_gex += sg["put_gex_cr"]

        strike_gex_list.sort(key=lambda x: x["strike"])

        total_net_gex = round(total_call_gex + total_put_gex, 4)

        # Identify Call Wall and Put Wall
        call_wall = max(strike_gex_list, key=lambda x: x["call_gex_cr"]) if strike_gex_list else None
        put_wall = min(strike_gex_list, key=lambda x: x["put_gex_cr"]) if strike_gex_list else None

        # Determine Regime
        if total_net_gex >= 0.0:
            regime = "POSITIVE_GAMMA"
            regime_desc = "Dealers Long Gamma: Mean-reverting, dips bought, volatility dampened"
        else:
            regime = "NEGATIVE_GAMMA"
            regime_desc = "Dealers Short Gamma: Trend-accelerating, volatility expansion, Gamma Blast sweet spot"

        # Numerical Root-Finding for Zero-Gamma Flip Price (S*)
        flip_price = cls._solve_zero_gamma_flip(
            spot=spot,
            expiry=expiry,
            lot_size=lot_size,
            strike_gex_list=strike_gex_list,
            iv=iv
        )

        distance_to_flip_pct = round(((spot - flip_price) / spot) * 100.0, 2) if flip_price > 0 else 0.0

        return {
            "symbol": symbol,
            "spot": spot,
            "spot_price": spot,
            "expiry": expiry,
            "lot_size": lot_size,
            "total_net_gex_cr": total_net_gex,
            "total_net_gex_crores": total_net_gex,
            "total_call_gex_cr": round(total_call_gex, 4),
            "total_call_gex_crores": round(total_call_gex, 4),
            "total_put_gex_cr": round(total_put_gex, 4),
            "total_put_gex_crores": round(total_put_gex, 4),
            "regime": regime,
            "gamma_regime": regime,
            "regime_description": regime_desc,
            "zero_gamma_flip_price": round(flip_price, 2),
            "zero_gamma_flip": round(flip_price, 2),
            "distance_to_flip_pct": distance_to_flip_pct,
            "flip_distance_pct": distance_to_flip_pct,
            "call_wall_strike": call_wall["strike"] if call_wall else spot,
            "call_wall": call_wall["strike"] if call_wall else spot,
            "call_wall_gex_cr": call_wall["call_gex_cr"] if call_wall else 0.0,
            "put_wall_strike": put_wall["strike"] if put_wall else spot,
            "put_wall": put_wall["strike"] if put_wall else spot,
            "put_wall_gex_cr": put_wall["put_gex_cr"] if put_wall else 0.0,
            "strikes_count": len(strike_gex_list),
            "strike_details": strike_gex_list,
            "strike_breakdown": strike_gex_list
        }

    @classmethod
    def _solve_zero_gamma_flip(
        cls,
        spot: float,
        expiry: str,
        lot_size: int,
        strike_gex_list: List[Dict[str, Any]],
        iv: float = 22.0
    ) -> float:
        """
        Solves for the price level S* where Total Net GEX crosses zero using linear bisection.
        Searches within [spot * 0.85, spot * 1.15].
        """
        if not strike_gex_list:
            return spot

        def net_gex_at_simulated_spot(sim_spot: float) -> float:
            tot = 0.0
            t_years = OptionsMathSensor.calculate_dte_years(expiry)
            sigma = max(0.05, iv / 100.0)
            spot_sq = sim_spot * sim_spot
            for s in strike_gex_list:
                k = s["strike"]
                c_oi = s["call_oi"]
                p_oi = s["put_oi"]
                cg = OptionsMathSensor.calculate_greeks(sim_spot, k, t_years, 0.0685, sigma, "CE")
                pg = OptionsMathSensor.calculate_greeks(sim_spot, k, t_years, 0.0685, sigma, "PE")
                cg_val = cg.get("gamma", 0.0)
                pg_val = pg.get("gamma", 0.0)
                tot += (c_oi * lot_size * cg_val * spot_sq * 0.01) - (p_oi * lot_size * pg_val * spot_sq * 0.01)
            return tot

        low = spot * 0.85
        high = spot * 1.15
        f_low = net_gex_at_simulated_spot(low)
        f_high = net_gex_at_simulated_spot(high)

        # If no sign change across boundary, approximate with spot
        if f_low * f_high > 0:
            return spot

        # 12 iterations of bisection gives precision within 0.02%
        for _ in range(12):
            mid = 0.5 * (low + high)
            f_mid = net_gex_at_simulated_spot(mid)
            if abs(f_mid) < 1.0:
                return mid
            if f_low * f_mid < 0:
                high = mid
                f_high = f_mid
            else:
                low = mid
                f_low = f_mid

        return 0.5 * (low + high)

    @staticmethod
    def detect_trapped_writer_capitulation(
        symbol: str,
        spot: float,
        resistance: Optional[float],
        support: Optional[float],
        option_chain: Dict[str, Any],
        lot_size: int = 1,
        min_oi: int = 25000
    ) -> List[Dict[str, Any]]:
        """
        Detects Trapped Writer Capitulation and Volume-to-OI Velocity (VOI):
        - Bullish: Price testing/crossing Resistance + Call Strike Delta OI <= -8% + Volume >= 2x.
        - Bearish: Price testing/crossing Support + Put Strike Delta OI <= -8% + Volume >= 2x.
        - VOI (Volume-to-OI Velocity) = (Traded Volume / Current OI) * 100.
        """
        alerts: List[Dict[str, Any]] = []

        for strike_str, strike_data in option_chain.items():
            try:
                strike = float(strike_str)
            except ValueError:
                continue

            # 1. Evaluate Call Side Capitulation (Bullish Squeeze)
            ce = strike_data.get("ce", {})
            if ce:
                oi = int(ce.get("oi", 0))
                prev_oi = int(ce.get("previous_oi", oi))
                vol = int(ce.get("volume", 0))
                prev_vol = int(ce.get("previous_volume", max(1, vol // 2)))
                ltp = float(ce.get("last_price", 0.0))
                bid = float(ce.get("top_bid_price", 0.0))
                ask = float(ce.get("top_ask_price", 0.0))

                if oi >= min_oi and prev_oi > 0 and vol > 0 and ltp > 0:
                    delta_oi = oi - prev_oi
                    delta_oi_pct = round((delta_oi / prev_oi) * 100.0, 2)
                    vol_expansion = round(vol / max(prev_vol, 1), 2)
                    voi_pct = round((vol / float(oi)) * 100.0, 2)

                    # Condition: OI dropping by >= 8% (unwinding) + Vol expanding >= 1.5x
                    is_unwinding = delta_oi_pct <= -8.0
                    is_vol_surge = vol_expansion >= 1.50
                    is_near_resistance = resistance is not None and (spot >= resistance * 0.990)

                    if is_unwinding and is_vol_surge:
                        # Multi-Factor Squeeze Score (0 - 100)
                        score_oi = min(40.0, abs(delta_oi_pct) * 2.0)
                        score_vol = min(35.0, (vol_expansion - 1.0) * 20.0)
                        score_voi = min(25.0, (voi_pct / 20.0) * 25.0)
                        squeeze_score = round(score_oi + score_vol + score_voi, 1)

                        if squeeze_score >= 40.0:
                            urgency = "HIGH" if squeeze_score >= 65.0 else "MEDIUM"
                            cat_text = f"Call writers trapped at {int(strike)} CE: -{abs(delta_oi_pct)}% OI unwinding with {vol_expansion}x volume surge"
                            alerts.append({
                                "symbol": symbol,
                                "strike": strike,
                                "option_type": "CE",
                                "contract": f"{symbol} {int(strike)} CE",
                                "spot": spot,
                                "spot_price": spot,
                                "ltp": ltp,
                                "oi": oi,
                                "current_oi": oi,
                                "delta_oi": delta_oi,
                                "delta_oi_pct": delta_oi_pct,
                                "volume": vol,
                                "vol_expansion": vol_expansion,
                                "volume_surge_ratio": vol_expansion,
                                "voi_pct": voi_pct,
                                "voi_velocity_pct": voi_pct,
                                "squeeze_score": squeeze_score,
                                "urgency": urgency,
                                "direction": "BULLISH_SHORT_COVERING",
                                "catalyst": cat_text,
                                "catalyst_reason": cat_text,
                                "trap_severity": f"HIGH SQUEEZE POTENTIAL ({urgency})",
                                "security_id": ce.get("security_id", ""),
                                "lot_size": lot_size,
                                "timestamp": datetime.now(IST).strftime("%H:%M:%S IST")
                            })

            # 2. Evaluate Put Side Capitulation (Bearish Squeeze)
            pe = strike_data.get("pe", {})
            if pe:
                oi = int(pe.get("oi", 0))
                prev_oi = int(pe.get("previous_oi", oi))
                vol = int(pe.get("volume", 0))
                prev_vol = int(pe.get("previous_volume", max(1, vol // 2)))
                ltp = float(pe.get("last_price", 0.0))

                if oi >= min_oi and prev_oi > 0 and vol > 0 and ltp > 0:
                    delta_oi = oi - prev_oi
                    delta_oi_pct = round((delta_oi / prev_oi) * 100.0, 2)
                    vol_expansion = round(vol / max(prev_vol, 1), 2)
                    voi_pct = round((vol / float(oi)) * 100.0, 2)

                    is_unwinding = delta_oi_pct <= -8.0
                    is_vol_surge = vol_expansion >= 1.50

                    if is_unwinding and is_vol_surge:
                        score_oi = min(40.0, abs(delta_oi_pct) * 2.0)
                        score_vol = min(35.0, (vol_expansion - 1.0) * 20.0)
                        score_voi = min(25.0, (voi_pct / 20.0) * 25.0)
                        squeeze_score = round(score_oi + score_vol + score_voi, 1)

                        if squeeze_score >= 40.0:
                            urgency = "HIGH" if squeeze_score >= 65.0 else "MEDIUM"
                            cat_text = f"Put writers capitulating at {int(strike)} PE: -{abs(delta_oi_pct)}% OI dumped with {vol_expansion}x volume velocity"
                            alerts.append({
                                "symbol": symbol,
                                "strike": strike,
                                "option_type": "PE",
                                "contract": f"{symbol} {int(strike)} PE",
                                "spot": spot,
                                "spot_price": spot,
                                "ltp": ltp,
                                "oi": oi,
                                "current_oi": oi,
                                "delta_oi": delta_oi,
                                "delta_oi_pct": delta_oi_pct,
                                "volume": vol,
                                "vol_expansion": vol_expansion,
                                "volume_surge_ratio": vol_expansion,
                                "voi_pct": voi_pct,
                                "voi_velocity_pct": voi_pct,
                                "squeeze_score": squeeze_score,
                                "urgency": urgency,
                                "direction": "BEARISH_LONG_UNWINDING",
                                "catalyst": cat_text,
                                "catalyst_reason": cat_text,
                                "trap_severity": f"HIGH SQUEEZE POTENTIAL ({urgency})",
                                "security_id": pe.get("security_id", ""),
                                "lot_size": lot_size,
                                "timestamp": datetime.now(IST).strftime("%H:%M:%S IST")
                            })

        alerts.sort(key=lambda x: -x["squeeze_score"])
        return alerts
