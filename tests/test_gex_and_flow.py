# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
import unittest
from ktr_dashboard.gex_engine import (
    calculate_bs_greeks,
    GexEngine,
    get_default_lot_size,
)
from ktr_dashboard.flow_tape import FlowTapeEngine
from ktr_dashboard.max_pain_engine import calculate_max_pain, MaxPainTracker


class TestGexAndFlowEngines(unittest.TestCase):

    def test_bs_greeks_accuracy(self):
        spot = 23000.0
        strike = 23000.0  # ATM
        tte = 7.0 / 365.0
        iv = 0.15

        greeks = calculate_bs_greeks(spot, strike, tte, iv)
        # Call delta near 0.5 ATM
        self.assertAlmostEqual(greeks["delta_ce"], 0.5, delta=0.1)
        # Put delta near -0.5 ATM
        self.assertAlmostEqual(greeks["delta_pe"], -0.5, delta=0.1)
        # Put-Call delta parity: delta_ce - delta_pe = 1
        self.assertAlmostEqual(greeks["delta_ce"] - greeks["delta_pe"], 1.0, places=3)
        # Gamma must be strictly positive
        self.assertGreater(greeks["gamma"], 0.0)

    def test_gex_profile_generation(self):
        engine = GexEngine(symbol="NIFTY", lot_size=25)
        profile = engine.calculate_gex_profile(spot_price=23118.6, days_to_expiry=1.5)

        self.assertEqual(profile["symbol"], "NIFTY")
        self.assertIn(profile["regime"], ["POSITIVE_GAMMA", "NEGATIVE_GAMMA"])
        self.assertGreater(len(profile["strikes"]), 10)
        self.assertIn("gamma_flip_point", profile)
        self.assertGreater(profile["gamma_flip_point"], 20000)

        # Verify strike properties
        st = profile["strikes"][0]
        self.assertIn("call_gex", st)
        self.assertIn("put_gex", st)
        self.assertIn("net_gex", st)
        self.assertEqual(round(st["call_gex"] - st["put_gex"], 2), st["net_gex"])

        # 0DTE radar
        self.assertIsInstance(profile["zero_dte_radar"], list)

    def test_flow_tape_aggression_and_filter(self):
        tape = FlowTapeEngine(max_tape_size=50)
        
        # Test Buyer Aggression (Hit Ask)
        buy_trade = tape.add_trade(
            symbol="NIFTY",
            strike=23100.0,
            right="CE",
            quantity=50000,
            price=120.0,
            bid=119.5,
            ask=120.0,
            lot_size=25,
        )
        self.assertIsNotNone(buy_trade)
        self.assertEqual(buy_trade["aggression"], "BUYER_AGGRESSIVE")
        self.assertEqual(buy_trade["sentiment"], "BULLISH")

        # Test Seller Aggression (Hit Bid)
        sell_trade = tape.add_trade(
            symbol="NIFTY",
            strike=23100.0,
            right="CE",
            quantity=30000,
            price=118.0,
            bid=118.0,
            ask=118.5,
            lot_size=25,
        )
        self.assertIsNotNone(sell_trade)
        self.assertEqual(sell_trade["aggression"], "SELLER_AGGRESSIVE")
        self.assertEqual(sell_trade["sentiment"], "BEARISH")

        # Test filtering
        res = tape.get_tape(symbol="NIFTY", sentiment="BULLISH")
        self.assertGreater(len(res["tape"]), 0)
        for t in res["tape"]:
            self.assertEqual(t["sentiment"], "BULLISH")
        self.assertIn("net_flow_cr", res)

    def test_max_pain_and_migration(self):
        # Synthetic quotes: Max pain should be strike with minimum total loss
        quotes = [
            {"strike": 23000, "right": "CE", "oi": 50000},
            {"strike": 23000, "right": "PE", "oi": 10000},
            {"strike": 23100, "right": "CE", "oi": 30000},
            {"strike": 23100, "right": "PE", "oi": 30000},
            {"strike": 23200, "right": "CE", "oi": 10000},
            {"strike": 23200, "right": "PE", "oi": 50000},
        ]
        mp_res = calculate_max_pain(quotes)
        self.assertEqual(mp_res["max_pain"], 23100.0)
        self.assertGreater(mp_res["pcr"], 0.0)

        tracker = MaxPainTracker()
        history = tracker.get_history(symbol="NIFTY")
        self.assertGreater(len(history["timeline"]), 0)
        self.assertIn(history["migration_trend"], ["BULLISH_MIGRATION", "BEARISH_MIGRATION", "CONSOLIDATION_PIN"])


if __name__ == "__main__":
    unittest.main()
