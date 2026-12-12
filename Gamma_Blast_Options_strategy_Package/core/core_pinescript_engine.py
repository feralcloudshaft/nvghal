"""
Core Pine Script S&D Engine: Volatility Supply & Demand Zones
Strategy: Gamma_Blast_Options_strategy

Exact mathematical replication of TradingView Pine Script v6:
'Volatility Supply and Demand Zones' (Pivot Length: 10, Zone Depth: 2.5/ATR, Guard Band: 2.0x ATR)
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
        use_wick: bool = False
    ):
        self.pivot_len = pivot_len
        self.zone_depth = zone_depth
        self.guard_mult = guard_mult
        self.zone_memory = zone_memory
        self.use_wick = use_wick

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
            atr[length - 1] = np.mean(tr[:length])
            for i in range(length, n):
                atr[i] = (atr[i - 1] * (length - 1) + tr[i]) / length

        return atr

    def compute_zones(self, df: pd.DataFrame) -> Tuple[List[Dict], List[Dict]]:
        """
        Executes sequential bar-by-bar zone creation and retirement.
        Input DataFrame must contain: ['open', 'high', 'low', 'close'] and optional ['timestamp' or 'date'].
        Returns:
            (live_resistance_zones, live_support_zones)
        """
        if len(df) < (self.pivot_len * 2 + 1):
            return [], []

        highs = df['high'].to_numpy(dtype=float)
        lows = df['low'].to_numpy(dtype=float)
        closes = df['close'].to_numpy(dtype=float)
        dates = df['timestamp'].to_numpy() if 'timestamp' in df.columns else (
            df['date'].to_numpy() if 'date' in df.columns else np.array([str(i) for i in range(len(df))])
        )

        n = len(df)
        atr = self.calculate_atr_wilder(highs, lows, closes, length=50)
        
        # Calculate true range sequentially for look-ahead-free expanding warmup
        tr = np.zeros(n)
        tr[0] = highs[0] - lows[0]
        for k in range(1, n):
            tr[k] = max(highs[k] - lows[k], abs(highs[k] - closes[k - 1]), abs(lows[k] - closes[k - 1]))

        sell_zones: List[Zone] = []  # Resistance
        buy_zones: List[Zone] = []   # Support

        # Sequential bar execution
        for i in range(n):
            curr_close = closes[i]
            curr_high = highs[i]
            curr_low = lows[i]
            curr_atr = atr[i] if not np.isnan(atr[i]) else (float(np.mean(tr[:i + 1])) if i >= 0 else 1.0)
            buffer = curr_atr * self.zone_depth / 10.0
            band = curr_atr * self.guard_mult

            sell_probe = curr_high if self.use_wick else curr_close
            buy_probe = curr_low if self.use_wick else curr_close

            sell_zones = [z for z in sell_zones if sell_probe <= z.top]
            buy_zones = [z for z in buy_zones if buy_probe >= z.bottom]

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

        return [asdict(z) for z in sell_zones], [asdict(z) for z in buy_zones]
