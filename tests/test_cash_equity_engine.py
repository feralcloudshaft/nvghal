# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
import os
import unittest
from pathlib import Path
import sys

# Ensure src is in sys.path
root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "src"))

from ktr_dashboard.cash_equity_engine import CashEquityEngine, cash_equity_engine


class TestCashEquityEngine(unittest.TestCase):
    def setUp(self):
        self.engine = cash_equity_engine

    def test_universe_loaded(self):
        universe = self.engine.get_universe(min_mcap_cr=200.0, limit=50)
        self.assertGreater(len(universe), 0)
        first = universe[0]
        self.assertIn("symbol", first)
        self.assertIn("market_cap_cr", first)
        self.assertIn("sector", first)
        self.assertGreaterEqual(first["market_cap_cr"], 200.0)

    def test_orb_breakouts(self):
        # Run on a sample of liquid symbols
        sample_syms = [i["symbol"] for i in self.engine.get_universe(min_mcap_cr=5000.0, limit=20)]
        orb_res = self.engine.scan_orb_breakouts(symbols=sample_syms)
        self.assertIsInstance(orb_res, list)
        for item in orb_res:
            self.assertIn("symbol", item)
            self.assertIn("rvol", item)
            self.assertIn("breakout_level", item)
            self.assertIn("target1", item)
            self.assertIn("stop_loss", item)

    def test_minervini_vcp(self):
        sample_syms = [i["symbol"] for i in self.engine.get_universe(min_mcap_cr=5000.0, limit=30)]
        vcp_res = self.engine.scan_minervini_vcp(symbols=sample_syms)
        self.assertIsInstance(vcp_res, list)
        for item in vcp_res:
            self.assertIn("symbol", item)
            self.assertIn("dist_52wh", item)
            self.assertIn("contraction_depth", item)
            self.assertIn("pivot_level", item)

    def test_gap_radar(self):
        sample_syms = [i["symbol"] for i in self.engine.get_universe(min_mcap_cr=5000.0, limit=20)]
        gap_res = self.engine.scan_gap_radar(symbols=sample_syms)
        self.assertIsInstance(gap_res, list)
        for item in gap_res:
            self.assertIn("symbol", item)
            self.assertIn("gap_pct", item)
            self.assertIn("gap_type", item)

    def test_delivery_accumulation(self):
        sample_syms = [i["symbol"] for i in self.engine.get_universe(min_mcap_cr=5000.0, limit=20)]
        deliv_res = self.engine.scan_delivery_accumulation(symbols=sample_syms)
        self.assertIsInstance(deliv_res, list)
        for item in deliv_res:
            self.assertIn("symbol", item)
            self.assertIn("pct_3d", item)
            self.assertIn("rvol", item)

    def test_cash_ideas_generation(self):
        ideas_payload = self.engine.generate_cash_ideas()
        self.assertEqual(ideas_payload["status"], "success")
        self.assertIn("items", ideas_payload)
        self.assertGreater(ideas_payload["count"], 0)
        first_idea = ideas_payload["items"][0]
        self.assertIn("symbol", first_idea)
        self.assertIn("bias", first_idea)
        self.assertIn("setup_type", first_idea)
        self.assertIn("cmp", first_idea)
        self.assertIn("target1", first_idea)
        self.assertIn("target2", first_idea)
        self.assertIn("stop_loss", first_idea)
        self.assertIn("risk_reward", first_idea)


if __name__ == "__main__":
    unittest.main()
