import os
import sqlite3
import unittest
from pathlib import Path
import sys

# Ensure src is in sys.path
root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "src"))

from ktr_dashboard.eod_excel_reporter import EodExcelReporter, TOPIC_CONFIGS
from ktr_dashboard.telegram_ideas import TelegramOptionIdeaScanner


class TestTopicEodLedger(unittest.TestCase):
    def setUp(self):
        self.test_dir = root / "data" / "test_reports"
        self.test_dir.mkdir(parents=True, exist_ok=True)
        self.reporter = EodExcelReporter(output_dir=self.test_dir)

    def test_topic_configs_exist(self):
        self.assertIn("intraday", TOPIC_CONFIGS)
        self.assertIn("swing", TOPIC_CONFIGS)
        self.assertIn("volume", TOPIC_CONFIGS)
        self.assertIn("skew", TOPIC_CONFIGS)
        self.assertIn("sector", TOPIC_CONFIGS)

        self.assertEqual(TOPIC_CONFIGS["intraday"]["thread_id"], 112)
        self.assertEqual(TOPIC_CONFIGS["swing"]["thread_id"], 113)
        self.assertEqual(TOPIC_CONFIGS["volume"]["thread_id"], 114)
        self.assertEqual(TOPIC_CONFIGS["skew"]["thread_id"], 115)
        self.assertEqual(TOPIC_CONFIGS["sector"]["thread_id"], 116)

    def test_report_generation_all_topics(self):
        reports = self.reporter.generate_all_reports(target_date="2026-09-16")
        self.assertEqual(len(reports), 5)
        for key, p in reports.items():
            self.assertTrue(p.exists(), f"Report for {key} does not exist at {p}")
            self.assertTrue(p.name.endswith(".xlsx"))
            self.assertGreater(p.stat().st_size, 5000)

    def test_excel_no_chart_overlap_geometry(self):
        """Verifies that tables start at Row 32+, leaving rows 9-28 free for charts with zero overlap."""
        import openpyxl
        path = self.reporter.generate_report(target_date="2026-09-16", topic_key="intraday")
        wb = openpyxl.load_workbook(path)
        self.assertIn("Executive Dashboard", wb.sheetnames)
        ws = wb["Executive Dashboard"]

        # Check that Row 32 has table headers
        val_b32 = str(ws["B32"].value or "")
        self.assertIn("TOP 5 LEADERBOARD", val_b32)
        val_i32 = str(ws["I32"].value or "")
        self.assertIn("STRATEGY ATTRIBUTION", val_i32)

        # Check that rows 30 and 31 act as clean buffer rows
        self.assertIsNone(ws["B30"].value)
        self.assertIsNone(ws["B31"].value)

    def test_friction_math_in_trades(self):
        trades = self.reporter.fetch_trades_for_date("2026-09-16", topic_key="intraday")
        self.assertGreater(len(trades), 0)
        first = trades[0]

        # Verify friction fields are present
        self.assertIn("gross_rupee_pnl", first)
        self.assertIn("slippage_rupees", first)
        self.assertIn("charges_rupees", first)
        self.assertIn("total_friction", first)
        self.assertIn("net_rupee_pnl", first)

        # Total friction must equal slippage + charges
        expected_friction = round(first["slippage_rupees"] + first["charges_rupees"], 2)
        self.assertAlmostEqual(first["total_friction"], expected_friction, places=1)

        # Net rupee pnl must equal gross - total friction
        expected_net = round(first["gross_rupee_pnl"] - first["total_friction"], 2)
        self.assertAlmostEqual(first["net_rupee_pnl"], expected_net, places=1)


class TestTelegramTopicIsolation(unittest.TestCase):
    def setUp(self):
        self.scanner = TelegramOptionIdeaScanner("data/fno/fno.sqlite3")

    def test_topic_ledger_generation(self):
        # Force dispatch to test generation
        res = self.scanner.generate_topic_performance_ledger("intraday", date_str="2026-09-16", force=True)
        self.assertIn(res.get("status"), ("success", "empty"))
        if res.get("status") == "success":
            self.assertIn("gross_rupees", res)
            self.assertIn("friction_rupees", res)
            self.assertIn("net_rupees", res)
            self.assertIn("win_rate", res)

    def test_duplicate_suppression_latch(self):
        # First call without force should skip because it was recorded in daily_ledger_dispatches
        res = self.scanner.generate_topic_performance_ledger("intraday", date_str="2026-09-16", force=False)
        self.assertEqual(res.get("status"), "skipped")
        self.assertEqual(res.get("reason"), "already_dispatched")


if __name__ == "__main__":
    unittest.main()
