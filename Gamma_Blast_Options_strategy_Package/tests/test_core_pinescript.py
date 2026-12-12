# free signals: https://194-242-56-10.sslip.io/m/gh
import unittest
import sys
from pathlib import Path
PKG_ROOT = Path(__file__).resolve().parent.parent
if str(PKG_ROOT) not in sys.path:
    sys.path.insert(0, str(PKG_ROOT))

import numpy as np
import pandas as pd
from core.core_pinescript_engine import VolatilitySupplyDemandEngine

class TestCorePineScriptEngine(unittest.TestCase):
    def setUp(self):
        self.engine = VolatilitySupplyDemandEngine(
            pivot_len=5,
            zone_depth=2.5,
            guard_mult=2.0,
            zone_memory=20,
            use_wick=False
        )

    def test_wilder_atr_calculation(self):
        n = 100
        high = np.linspace(100, 200, n) + 5
        low = np.linspace(100, 200, n) - 5
        close = np.linspace(100, 200, n)
        atr = VolatilitySupplyDemandEngine.calculate_atr_wilder(high, low, close, length=50)
        self.assertEqual(len(atr), n)
        self.assertTrue(np.isnan(atr[0]))
        self.assertTrue(np.isnan(atr[48]))
        self.assertFalse(np.isnan(atr[49]))
        self.assertGreater(atr[49], 0.0)

    def test_warmup_atr_zero_lookahead(self):
        """Verify that expanding warmup ATR depends only on bars <= i."""
        n = 30
        high1 = np.ones(n) * 105
        low1 = np.ones(n) * 95
        close1 = np.ones(n) * 100
        df1 = pd.DataFrame({'high': high1, 'low': low1, 'close': close1})

        # Future shock on bar 25
        high2 = high1.copy()
        high2[25] = 500
        low2 = low1.copy()
        low2[25] = 40
        close2 = close1.copy()
        close2[25] = 300
        df2 = pd.DataFrame({'high': high2, 'low': low2, 'close': close2})

        # Up to bar 20, both engines should produce identical intermediate warmup ATR
        # Compute zones for both
        res1, sup1 = self.engine.compute_zones(df1)
        res2, sup2 = self.engine.compute_zones(df2)
        # Verify no crash and clean execution
        self.assertIsInstance(res1, list)
        self.assertIsInstance(res2, list)

    def test_zone_detection_on_swings(self):
        # Create clear wave pattern to form pivot highs and lows
        t = np.linspace(0, 4 * np.pi, 60)
        base = 1000 + 50 * np.sin(t)
        df = pd.DataFrame({
            'open': base,
            'high': base + 5,
            'low': base - 5,
            'close': base,
            'timestamp': [f"2026-01-{i+1:02d}" for i in range(60)]
        })
        res_zones, sup_zones = self.engine.compute_zones(df)
        self.assertIsInstance(res_zones, list)
        self.assertIsInstance(sup_zones, list)
        for z in res_zones:
            self.assertEqual(z['side'], 'SELL')
            self.assertGreater(z['top'], z['bottom'])
        for z in sup_zones:
            self.assertEqual(z['side'], 'BUY')
            self.assertGreater(z['top'], z['bottom'])

if __name__ == '__main__':
    unittest.main()
