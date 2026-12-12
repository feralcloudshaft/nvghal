import unittest
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ktr_dashboard.chartink_engine import build_chartink_snapshot, _format_date_label


class TestChartinkParity(unittest.TestCase):
    def setUp(self):
        self.snapshot = build_chartink_snapshot(force_recompute=False)

    def test_snapshot_status_and_keys(self):
        self.assertEqual(self.snapshot.get("status"), "ready")
        self.assertIn("sectors", self.snapshot)
        self.assertIn("industries", self.snapshot)
        self.assertIn("sec_rotation_money_flow", self.snapshot)
        self.assertIn("rs_stocks", self.snapshot)
        self.assertIn("flow_summary", self.snapshot)
        self.assertIn("breakouts", self.snapshot)
        self.assertIn("market_breadth_matrix", self.snapshot)
        self.assertIn("mbm_velocity_matrix", self.snapshot)

    def test_sectors_count_and_structure(self):
        sectors = self.snapshot.get("sectors", [])
        self.assertGreaterEqual(len(sectors), 15)
        sec0 = sectors[0]
        self.assertIn("sector", sec0)
        self.assertIn("ret_21d_pct", sec0)
        self.assertIn("day_chg_pct", sec0)
        self.assertIn("rsi", sec0)
        self.assertIn("rsi_ema", sec0)
        self.assertIn("pct_close_from_52w", sec0)

    def test_industries_count_and_structure(self):
        industries = self.snapshot.get("industries", [])
        self.assertGreaterEqual(len(industries), 50)
        ind0 = industries[0]
        self.assertIn("industry", ind0)
        self.assertIn("sector", ind0)
        self.assertIn("pct_close_from_52w", ind0)
        self.assertIn("symbols", ind0)

    def test_market_breadth_matrix_fidelity(self):
        breadth = self.snapshot.get("market_breadth_matrix", [])
        self.assertGreaterEqual(len(breadth), 5)
        row0 = breadth[0]
        self.assertIn("date", row0)
        self.assertIn("up_4_5_pct", row0)
        self.assertIn("down_4_5_pct", row0)
        self.assertIn("up_20_5d", row0)
        self.assertIn("down_20_5d", row0)
        self.assertIn("above_20dma", row0)
        self.assertIn("below_20dma", row0)
        self.assertIn("above_50dma", row0)
        self.assertIn("below_50dma", row0)
        self.assertIn("above_200dma", row0)
        self.assertIn("below_200dma", row0)

    def test_mbm_velocity_matrix_fidelity(self):
        mbm = self.snapshot.get("mbm_velocity_matrix", [])
        self.assertGreaterEqual(len(mbm), 5)
        row0 = mbm[0]
        self.assertIn("date", row0)
        self.assertIn("breakouts", row0)
        self.assertIn("breakdowns", row0)
        self.assertIn("up_close_pct", row0)
        self.assertIn("down_close_pct", row0)
        self.assertIn("new_52wh", row0)
        self.assertIn("new_52wl", row0)
        self.assertIn("net_nh_nl", row0)
        self.assertIn("near_15_52wh", row0)
        self.assertIn("near_15_52wl", row0)
        self.assertIn("net_15_hl", row0)
        self.assertIn("near_30_52wh", row0)
        self.assertIn("near_30_52wl", row0)
        self.assertIn("net_30_hl", row0)
        # Math verification
        self.assertAlmostEqual(row0["net_nh_nl"], row0["new_52wh"] - row0["new_52wl"], places=1)
        self.assertAlmostEqual(row0["net_15_hl"], row0["near_15_52wh"] - row0["near_15_52wl"], places=1)
        self.assertAlmostEqual(row0["net_30_hl"], row0["near_30_52wh"] - row0["near_30_52wl"], places=1)

    def test_flow_summary_structure(self):
        flow = self.snapshot.get("flow_summary", {})
        self.assertIn("positive_flow_cr", flow)
        self.assertIn("negative_flow_cr", flow)
        self.assertIn("positive_flow_sectors", flow)
        self.assertIn("top_profitable_sectors", flow)
        self.assertIn("fii_holdings", flow)
        self.assertIn("dii_holdings", flow)
        self.assertIn("promoter_increase", flow)

    def test_format_date_label(self):
        label = _format_date_label("2026-08-21T00:00:00+05:30")
        self.assertEqual(label, "21st Aug'26")


    def test_api_server_routes(self):
        # Verify JSON serialization of endpoint payloads
        from scripts.api_server import ROOT
        snap_path = ROOT / "data" / "chartink_480715_snapshot.json"
        self.assertTrue(snap_path.exists())
        import json
        snap = json.loads(snap_path.read_text(encoding="utf-8"))
        self.assertEqual(snap["status"], "ready")
        self.assertGreaterEqual(len(snap["sectors"]), 20)
        self.assertGreaterEqual(len(snap["industries"]), 50)
        self.assertGreaterEqual(len(snap["market_breadth_matrix"]), 5)


if __name__ == "__main__":
    unittest.main()
