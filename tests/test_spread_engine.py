import unittest
from ktr_dashboard.spread_engine import SpreadEngine, OptionSpread


class TestSpreadEngine(unittest.TestCase):

    def setUp(self):
        self.engine = SpreadEngine()

    def test_bull_call_spread_math(self):
        spread = self.engine.build_bull_call_spread(
            symbol="NIFTY",
            spot_price=23118.0,
            atm_strike=23100.0,
            otm_strike=23200.0,
            atm_call_ltp=100.0,
            otm_call_ltp=40.0,
            lot_size=25,
        )

        self.assertEqual(spread.spread_type, "BULL_CALL_SPREAD")
        self.assertEqual(spread.bias, "BULLISH")
        self.assertEqual(spread.net_debit, 60.0)  # 100 - 40
        self.assertEqual(spread.max_loss_per_share, 60.0)
        self.assertEqual(spread.max_profit_per_share, 40.0)  # Width(100) - Debit(60)
        self.assertEqual(spread.max_loss_total, 1500.0)      # 60 * 25
        self.assertEqual(spread.max_profit_total, 1000.0)    # 40 * 25
        self.assertEqual(spread.breakeven, 23160.0)          # 23100 + 60
        self.assertAlmostEqual(spread.risk_reward_ratio, 1000.0 / 1500.0, places=2)

    def test_bear_put_spread_math(self):
        spread = self.engine.build_bear_put_spread(
            symbol="BANKNIFTY",
            spot_price=55750.0,
            atm_strike=55700.0,
            otm_strike=55300.0,
            atm_put_ltp=200.0,
            otm_put_ltp=80.0,
            lot_size=15,
        )

        self.assertEqual(spread.spread_type, "BEAR_PUT_SPREAD")
        self.assertEqual(spread.bias, "BEARISH")
        self.assertEqual(spread.net_debit, 120.0)  # 200 - 80
        self.assertEqual(spread.max_loss_per_share, 120.0)
        self.assertEqual(spread.max_profit_per_share, 280.0)  # Width(400) - Debit(120)
        self.assertEqual(spread.max_loss_total, 1800.0)       # 120 * 15
        self.assertEqual(spread.max_profit_total, 4200.0)     # 280 * 15
        self.assertEqual(spread.breakeven, 55580.0)           # 55700 - 120
        self.assertAlmostEqual(spread.risk_reward_ratio, 4200.0 / 1800.0, places=2)

    def test_generate_spread_setups(self):
        setups = self.engine.generate_spread_setups()
        self.assertGreater(len(setups), 0)
        for s in setups:
            self.assertIn("capital_required", s)
            self.assertIn("max_profit_total", s)
            self.assertIn("max_loss_total", s)
            self.assertIn("breakeven", s)
            self.assertIn("legs", s)
            self.assertEqual(len(s["legs"]), 2)


if __name__ == "__main__":
    unittest.main()
