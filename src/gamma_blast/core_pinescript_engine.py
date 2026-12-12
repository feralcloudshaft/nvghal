# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
"""
Core Pine Script S&D Engine: Volatility Supply & Demand Zones
Exact mathematical replication of TradingView Pine Script v6:
'Volatility Supply and Demand Zones'
"""

import numpy as np
import pandas as pd
from typing import List, Dict, Tuple, Optional
from dataclasses import dataclass, asdict

@dataclass
class Zone:
    side: str          # 'SELL' (Resistance) or 'BUY' (Support)
    top: float
    bottom: float
    mid: float
    buffer: float
    anchor_bar: int    # Bar index where pivot occurred
    confirm_bar: int   # Bar index where pivot was confirmed
    date: str          # Date of pivot
    is_live: bool = True

class VolatilitySupplyDemandEngine:
    """
    Direct Python implementation of TradingView Pine Script v6:
    'Volatility Supply and Demand Zones'

    Parameters:
        pivot_len (int): Bars required on each side of swing (default: 10)
        zone_depth (float): Zone thickness as tenth of ATR(50) (default: 2.5 -> 0.25 * ATR)
        guard_mult (float): Separation band multiplier x ATR(50) (default: 2.0)
        zone_memory (int): Maximum active live zones per side (default: 20)
        use_wick (bool): Break on wicks if True, closes if False (default: False)
    """
    def __init__(
        self,
        pivot_len: int = 10,
        zone_depth: float = 2.5,
        guard_mult: float = 2.0,
        zone_memory: int = 20,
        use_wick: bool = False,
        struct_span: int = 5,
        strict_run: bool = True,
        show_struct: bool = True,
        struct_keep: int = 20
    ):
        self.pivot_len = pivot_len
        self.zone_depth = zone_depth
        self.guard_mult = guard_mult
        self.zone_memory = zone_memory
        self.use_wick = use_wick
        self.struct_span = struct_span
        self.strict_run = strict_run
        self.show_struct = show_struct
        self.struct_keep = struct_keep

    @staticmethod
    def calculate_atr_wilder(high: np.ndarray, low: np.ndarray, close: np.ndarray, length: int = 50) -> np.ndarray:
        """Calculates Wilder's RMA ATR(50) exactly as Pine Script ta.atr(50)."""
        n = len(close)
        atr = np.full(n, np.nan)
        if n < 2:
            return atr

        tr = np.zeros(n)
        tr[0] = high[0] - low[0]
        for i in range(1, n):
            hl = high[i] - low[i]
            hc = abs(high[i] - close[i - 1])
            lc = abs(low[i] - close[i - 1])
            tr[i] = max(hl, hc, lc)

        if n >= length:
            # Initial ATR is simple moving average of first `length` TRs
            atr[length - 1] = np.mean(tr[:length])
            # Subsequent values use Wilder's exponential smoothing: atr[i] = (atr[i-1] * (length - 1) + tr[i]) / length
            for i in range(length, n):
                atr[i] = (atr[i - 1] * (length - 1) + tr[i]) / length

        return atr

    def compute_zones(
        self,
        df: pd.DataFrame,
        return_structure: bool = False
    ) -> Any:
        """
        Executes sequential bar-by-bar zone creation, retirement, and market structure tracking.
        Input DataFrame must contain: ['open', 'high', 'low', 'close'] and optional ['timestamp' or 'date'].
        Returns:
            If return_structure is False: (live_resistance_zones, live_support_zones)
            If return_structure is True:  (live_resistance_zones, live_support_zones, structure_info)
        """
        if len(df) < (self.pivot_len * 2 + 1):
            if return_structure:
                return [], [], {"phase": 0, "phase_label": "NEUTRAL", "top_level": None, "bot_level": None, "recent_breaks": []}
            return [], []

        highs = df['high'].to_numpy(dtype=float)
        lows = df['low'].to_numpy(dtype=float)
        closes = df['close'].to_numpy(dtype=float)
        dates = df['timestamp'].to_numpy() if 'timestamp' in df.columns else (
            df['date'].to_numpy() if 'date' in df.columns else np.array([str(i) for i in range(len(df))])
        )

        n = len(df)
        atr = self.calculate_atr_wilder(highs, lows, closes, length=50)

        # Fallback ATR if history < 50 bars
        default_atr = np.nanmedian(highs - lows) if len(highs) > 0 else 1.0

        sell_zones: List[Zone] = []  # Resistance
        buy_zones: List[Zone] = []   # Support

        # Market structure state
        wing = max(1, int(self.struct_span / 2))
        span = 2 * wing + 1

        top_level = None
        top_bar = None
        top_live = False
        bot_level = None
        bot_bar = None
        bot_live = False
        phase = 0  # -1 down, +1 up, 0 before first break
        structure_breaks: List[Dict[str, Any]] = []

        diff_h = np.zeros(n)
        diff_l = np.zeros(n)
        diff_h[1:] = highs[1:] - highs[:-1]
        diff_l[1:] = lows[1:] - lows[:-1]
        sign_h = np.sign(diff_h)
        sign_l = np.sign(diff_l)
        up_h = (diff_h > 0).astype(int)
        dn_h = (diff_h < 0).astype(int)
        up_l = (diff_l > 0).astype(int)
        dn_l = (diff_l < 0).astype(int)

        # Sequential bar execution
        for i in range(n):
            curr_close = closes[i]
            curr_high = highs[i]
            curr_low = lows[i]
            curr_atr = atr[i] if not np.isnan(atr[i]) else default_atr
            buffer = curr_atr * self.zone_depth / 10.0
            band = curr_atr * self.guard_mult

            # 1. Zone Retirement: price clears through zone
            # Sell zone broken when probe > top
            # Buy zone broken when probe < bottom
            sell_probe = curr_high if self.use_wick else curr_close
            buy_probe = curr_low if self.use_wick else curr_close

            # Retire broken sell zones (filter out)
            sell_zones = [z for z in sell_zones if sell_probe <= z.top]
            # Retire broken buy zones (filter out)
            buy_zones = [z for z in buy_zones if buy_probe >= z.bottom]

            # 2. Pivot Detection at bar (i - pivot_len)
            piv_idx = i - self.pivot_len
            if piv_idx >= self.pivot_len:
                # Check Pivot High
                target_h = highs[piv_idx]
                is_piv_high = True
                for k in range(piv_idx - self.pivot_len, piv_idx + self.pivot_len + 1):
                    if k != piv_idx and highs[k] >= target_h:
                        is_piv_high = False
                        break

                if is_piv_high:
                    top = target_h
                    bot = top - buffer
                    mid = (top + bot) / 2.0

                    # Check guard filter
                    is_clear = True
                    for z in sell_zones:
                        if abs(mid - z.mid) <= band:
                            is_clear = False
                            break

                    if is_clear:
                        new_zone = Zone(
                            side='SELL',
                            top=float(top),
                            bottom=float(bot),
                            mid=float(mid),
                            buffer=float(buffer),
                            anchor_bar=piv_idx,
                            confirm_bar=i,
                            date=str(dates[piv_idx]),
                            is_live=True
                        )
                        sell_zones.insert(0, new_zone)
                        if len(sell_zones) > self.zone_memory:
                            sell_zones.pop()

                # Check Pivot Low
                target_l = lows[piv_idx]
                is_piv_low = True
                for k in range(piv_idx - self.pivot_len, piv_idx + self.pivot_len + 1):
                    if k != piv_idx and lows[k] <= target_l:
                        is_piv_low = False
                        break

                if is_piv_low:
                    bot = target_l
                    top = bot + buffer
                    mid = (top + bot) / 2.0

                    # Check guard filter
                    is_clear = True
                    for z in buy_zones:
                        if abs(mid - z.mid) <= band:
                            is_clear = False
                            break

                    if is_clear:
                        new_zone = Zone(
                            side='BUY',
                            top=float(top),
                            bottom=float(bot),
                            mid=float(mid),
                            buffer=float(buffer),
                            anchor_bar=piv_idx,
                            confirm_bar=i,
                            date=str(dates[piv_idx]),
                            is_live=True
                        )
                        buy_zones.insert(0, new_zone)
                        if len(buy_zones) > self.zone_memory:
                            buy_zones.pop()

            # 3. Market Structure: Staircase Swings & Breaks
            if i >= span - 1:
                # Step counts across wing bars
                hi_step_wing = np.sum(sign_h[i - 2 * wing + 1 : i - wing + 1])
                hi_step_curr = np.sum(sign_h[i - wing + 1 : i + 1])
                lo_step_wing = np.sum(sign_l[i - 2 * wing + 1 : i - wing + 1])
                lo_step_curr = np.sum(sign_l[i - wing + 1 : i + 1])

                hi_dn_wing = np.sum(dn_h[i - 2 * wing + 1 : i - wing + 1])
                hi_up_curr = np.sum(up_h[i - wing + 1 : i + 1])
                lo_up_wing = np.sum(up_l[i - 2 * wing + 1 : i - wing + 1])
                lo_dn_curr = np.sum(dn_l[i - wing + 1 : i + 1])

                rises_in = (hi_step_wing == wing) if self.strict_run else (hi_dn_wing == 0)
                falls_out = (hi_step_curr == -wing) if self.strict_run else (hi_up_curr == 0)
                falls_in = (lo_step_wing == -wing) if self.strict_run else (lo_up_wing == 0)
                rises_out = (lo_step_curr == wing) if self.strict_run else (lo_dn_curr == 0)

                win_high = np.max(highs[i - span + 1 : i + 1])
                win_low = np.min(lows[i - span + 1 : i + 1])

                top_found = rises_in and falls_out and (highs[i - wing] == win_high)
                bot_found = falls_in and rises_out and (lows[i - wing] == win_low)

                if top_found:
                    top_level = highs[i - wing]
                    top_bar = i - wing
                    top_live = True

                if bot_found:
                    bot_level = lows[i - wing]
                    bot_bar = i - wing
                    bot_live = True

            break_up = self.show_struct and top_live and (top_level is not None) and (curr_close > top_level)
            break_dn = self.show_struct and bot_live and (bot_level is not None) and (curr_close < bot_level)

            shift_up = break_up and (phase != 1)
            shift_dn = break_dn and (phase != -1)

            if break_up:
                tag = 'shift' if shift_up else 'cont'
                structure_breaks.insert(0, {
                    'type': tag,
                    'direction': 'UP',
                    'level': float(top_level),
                    'from_bar': int(top_bar),
                    'from_date': str(dates[top_bar]),
                    'break_bar': int(i),
                    'break_date': str(dates[i])
                })
                if len(structure_breaks) > self.struct_keep:
                    structure_breaks.pop()
                top_live = False
                phase = 1

            if break_dn:
                tag = 'shift' if shift_dn else 'cont'
                structure_breaks.insert(0, {
                    'type': tag,
                    'direction': 'DOWN',
                    'level': float(bot_level),
                    'from_bar': int(bot_bar),
                    'from_date': str(dates[bot_bar]),
                    'break_bar': int(i),
                    'break_date': str(dates[i])
                })
                if len(structure_breaks) > self.struct_keep:
                    structure_breaks.pop()
                bot_live = False
                phase = -1

        phase_label = "BULLISH" if phase == 1 else ("BEARISH" if phase == -1 else "NEUTRAL")
        structure_info = {
            "phase": phase,
            "phase_label": phase_label,
            "top_level": float(top_level) if (top_live and top_level is not None) else None,
            "top_bar": int(top_bar) if (top_live and top_bar is not None) else None,
            "top_date": str(dates[top_bar]) if (top_live and top_bar is not None) else None,
            "bot_level": float(bot_level) if (bot_live and bot_level is not None) else None,
            "bot_bar": int(bot_bar) if (bot_live and bot_bar is not None) else None,
            "bot_date": str(dates[bot_bar]) if (bot_live and bot_bar is not None) else None,
            "recent_breaks": structure_breaks[:self.struct_keep]
        }

        res_zones = [asdict(z) for z in sell_zones]
        sup_zones = [asdict(z) for z in buy_zones]
        if return_structure:
            return res_zones, sup_zones, structure_info
        return res_zones, sup_zones

    def compute_zones_and_structure(self, df: pd.DataFrame) -> Tuple[List[Dict], List[Dict], Dict[str, Any]]:
        """Convenience method returning both zones and market structure."""
        return self.compute_zones(df, return_structure=True)
