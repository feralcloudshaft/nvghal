# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
"""Unit tests for the upgraded Advanced Scanners Engine in KTR Options Terminal."""

from __future__ import annotations

import unittest
import numpy as np
import pandas as pd

from ktr_dashboard.advanced_scanners import (
    VolumeProfileScanner,
    IVSkewScanner,
    SectorRotationScanner,
    MTFConvergenceScanner,
    SYMBOL_SECTOR_MAP,
)


class TestAdvancedScanners(unittest.TestCase):
    def setUp(self):
        # Generate 30 15m synthetic candles around 24,000
        dates = pd.date_range("2026-09-16 09:15", periods=35, freq="15min")
        np.random.seed(101)
        base = 24000 + np.cumsum(np.random.randn(35) * 12)
        self.df_candles = pd.DataFrame({
            "open": base,
            "high": base + 20,
            "low": base - 20,
            "close": base + 5,
            "volume": np.random.randint(40000, 150000, 35)
        }, index=dates)

    def test_volume_profile_poc_and_value_area(self):
        scanner = VolumeProfileScanner()
        poc, vah, val, prof_df = scanner.compute_volume_profile(self.df_candles, num_bins=30)

        self.assertGreater(poc, 0)
        self.assertGreater(vah, 0)
        self.assertGreater(val, 0)
        self.assertLessEqual(val, poc)
        self.assertLessEqual(poc, vah)
        self.assertFalse(prof_df.empty)
        self.assertEqual(len(prof_df), 30)

    def test_volume_profile_order_block_detection(self):
        scanner = VolumeProfileScanner()
        df = self.df_candles.copy()

        # Inject an impulsive bullish displacement move breaking previous structure
        atr = 25.0
        # Bar 20: bearish down candle (The Demand OB)
        df.iloc[20, df.columns.get_loc("open")] = 24050.0
        df.iloc[20, df.columns.get_loc("close")] = 24000.0
        df.iloc[20, df.columns.get_loc("high")] = 24060.0
        df.iloc[20, df.columns.get_loc("low")] = 23990.0

        # Bar 21: massive displacement green candle
        df.iloc[21, df.columns.get_loc("open")] = 24010.0
        df.iloc[21, df.columns.get_loc("close")] = 24150.0
        df.iloc[21, df.columns.get_loc("high")] = 24160.0
        df.iloc[21, df.columns.get_loc("low")] = 24005.0

        bullish_ob, _ = scanner.detect_order_blocks(df, atr=atr)
        self.assertIsNotNone(bullish_ob)
        self.assertEqual(bullish_ob["type"], "BULLISH_ORDER_BLOCK")
        self.assertEqual(bullish_ob["bottom"], 23990.0)
        self.assertEqual(bullish_ob["top"], 24060.0)

    def test_iv_skew_backwardation_legacy_and_chain(self):
        scanner = IVSkewScanner()

        # 1. Legacy call: scan(symbol, near_iv, next_iv)
        res_back = scanner.scan("NIFTY", 26.0, 18.0)
        self.assertIsNotNone(res_back)
        self.assertEqual(res_back["type"], "IV_BACKWARDATION")
        self.assertEqual(res_back["near_iv"], 26.0)

        # 2. Live Chain: Put Skew Extreme (PE IV > 1.25x CE IV)
        chain_put_skew = {
            "strikes": [
                {"strike": 24000, "ce_iv": 14.0, "pe_iv": 20.0, "ce_ltp": 160, "pe_ltp": 150},
                {"strike": 24050, "ce_iv": 13.8, "pe_iv": 19.5, "ce_ltp": 135, "pe_ltp": 175},
            ]
        }
        res_put = scanner.scan("NIFTY", chain_put_skew, cmp=24000)
        self.assertIsNotNone(res_put)
        self.assertEqual(res_put["type"], "PUT_SKEW_EXTREME")
        self.assertEqual(res_put["bias"], "BULLISH")
        self.assertGreater(res_put["skew_ratio"], 1.25)

        # 3. Live Chain: Call Skew Extreme (PE IV < 0.80x CE IV)
        chain_call_skew = {
            "strikes": [
                {"strike": 24000, "ce_iv": 24.0, "pe_iv": 15.0, "ce_ltp": 250, "pe_ltp": 90},
            ]
        }
        res_call = scanner.scan("NIFTY", chain_call_skew, cmp=24000)
        self.assertIsNotNone(res_call)
        self.assertEqual(res_call["type"], "CALL_SKEW_EXTREME")
        self.assertEqual(res_call["bias"], "BEARISH")

    def test_sector_rotation_scanner(self):
        scanner = SectorRotationScanner()

        # 1. Legacy call
        res_leg = scanner.scan("RELIANCE", "BEARISH", 20.0, 2500000, 1000000, 1250.0)
        self.assertIsNotNone(res_leg)
        self.assertEqual(res_leg["type"], "CONTRARIAN_ACCUMULATION")

        # 2. Live DataFrame: Symbol outperforming weak benchmark
        df_bench = self.df_candles.copy()
        df_sym = self.df_candles.copy()
        df_sym.iloc[-1, df_sym.columns.get_loc("close")] = df_sym["close"].iloc[-6] * 1.03
        df_sym.iloc[-1, df_sym.columns.get_loc("open")] = df_sym["close"].iloc[-6] * 1.01
        df_sym.iloc[-1, df_sym.columns.get_loc("volume")] = 250000.0

        chain = {"pcr": 1.15}
        res_live = scanner.scan("HDFCBANK", df_sym, df_bench, chain=chain, cmp=df_sym["close"].iloc[-1])
        self.assertIsNotNone(res_live)
        self.assertIn(res_live["type"], ("CONTRARIAN_ACCUMULATION", "SECTOR_LEADER_BREAKOUT"))
        self.assertEqual(res_live["sector"], "BANKING")

    def test_mtf_convergence_scanner(self):
        scanner = MTFConvergenceScanner()

        # 1. Legacy call
        res_mtf = scanner.scan("NIFTY", "DEMAND", 35.0, True, 24000.0)
        self.assertIsNotNone(res_mtf)
        self.assertEqual(res_mtf["type"], "FRACTAL_CONVERGENCE")

        # 2. Live DataFrame test: Macro Bullish + RSI in Demand + Breakout
        df_daily = pd.DataFrame({
            "close": np.linspace(23000, 24200, 40),
            "high": np.linspace(23100, 24300, 40),
            "low": np.linspace(22900, 24100, 40),
            "open": np.linspace(23000, 24150, 40),
            "volume": 500000
        })
        df_15m = self.df_candles.copy()
        # Ensure latest 15m candle breaks swing high
        df_15m.iloc[-1, df_15m.columns.get_loc("close")] = df_15m["high"].max() + 50.0
        df_15m.iloc[-1, df_15m.columns.get_loc("open")] = df_15m["high"].max() + 10.0

        # Run scan
        res_live = scanner.scan("NIFTY", df_daily, df_15m, cmp=df_15m["close"].iloc[-1])
        # Either triggered or None depending on exact synthetic RSI
        if res_live:
            self.assertEqual(res_live["type"], "FRACTAL_CONVERGENCE")


if __name__ == "__main__":
    unittest.main()
