# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
"""Unit tests for the EOD Excel performance reporter and Telegram dispatch."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import sys
import openpyxl

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "src"))

from ktr_dashboard.eod_excel_reporter import EodExcelReporter
from ktr_dashboard.telegram_ideas import TelegramOptionIdeaScanner


class TestEodExcelReporter(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.output_dir = Path(self.temp_dir.name)
        self.reporter = EodExcelReporter(db_path=":memory:", output_dir=self.output_dir)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_generate_report_creates_valid_workbook(self):
        date_str = "2026-09-16"
        report_path = self.reporter.generate_report(target_date=date_str)

        self.assertTrue(report_path.exists())
        self.assertTrue(report_path.stat().st_size > 5000)
        self.assertEqual(report_path.name, f"EOD_Intraday_SD_Report_{date_str}.xlsx")

        wb = openpyxl.load_workbook(report_path)
        expected_sheets = ["Executive Dashboard", "_Calc_Engine", "Trade Journal & Audit", "Power BI Optimization"]
        self.assertEqual(wb.sheetnames, expected_sheets)

        # 1. Executive Dashboard verification
        ws_dash = wb["Executive Dashboard"]
        self.assertIn("INSTITUTIONAL PERFORMANCE AUDIT", ws_dash["B2"].value)
        self.assertIn(date_str, ws_dash["B3"].value)
        # KPI card checks
        self.assertEqual(ws_dash["B5"].value, "NET REALIZED P&L (₹)")
        self.assertEqual(ws_dash["D5"].value, "CLOSED WIN RATE (GIPS)")
        self.assertEqual(ws_dash["F5"].value, "REALIZED RISK:REWARD")
        self.assertEqual(ws_dash["L5"].value, "TOTAL SETUPS EXECUTED")
        # Native charts check (Equity Curve + Outcome Distribution)
        self.assertEqual(len(ws_dash._charts), 2)
        # Hidden Calculation Engine check
        ws_calc = wb["_Calc_Engine"]
        self.assertEqual(ws_calc.sheet_state, "hidden")


        # 2. Trade Journal sheet verification
        ws_journal = wb["Trade Journal & Audit"]
        self.assertIn("Table_Intraday_SD_Journal", [t.name for t in ws_journal.tables.values()])
        self.assertGreater(ws_journal.max_row, 5)
        # Header verification
        headers = [ws_journal.cell(row=1, column=c).value for c in range(1, ws_journal.max_column + 1)]
        self.assertIn("Trade ID", headers)
        self.assertIn("Symbol", headers)
        self.assertIn("Outcome Status", headers)

        # 3. Power BI sheet verification
        ws_pbi = wb["Power BI Optimization"]
        self.assertIn("POWER BI DESKTOP", ws_pbi["B2"].value)
        self.assertIn("Win Rate %", ws_pbi["B6"].value)

    @patch("requests.post")
    def test_send_telegram_document(self, mock_post):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {"ok": True, "result": {"message_id": 99999}}
        mock_post.return_value = mock_resp

        scanner = TelegramOptionIdeaScanner(":memory:")
        scanner.bot_token = "mock_token"
        scanner.chat_id = "-100123456"

        dummy_file = self.output_dir / "test_report.xlsx"
        dummy_file.write_bytes(b"PK\x03\x04test_data")

        res = scanner._send_telegram_document(dummy_file, caption="Test Caption", topic_key="intraday")
        self.assertEqual(res.get("status"), "success")
        self.assertEqual(res.get("message_id"), 99999)
        mock_post.assert_called_once()
        args, kwargs = mock_post.call_args
        self.assertIn("sendDocument", args[0])
        self.assertIn("document", kwargs.get("files", {}))


if __name__ == "__main__":
    unittest.main()
