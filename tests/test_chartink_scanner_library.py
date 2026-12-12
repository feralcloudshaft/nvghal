# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
import csv
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / "chartink" / "scanner-library.csv"
GUIDE = ROOT / "chartink" / "scanner-library.md"
TEMPLATE = ROOT / "config" / "templates" / "chartink_scanners.csv"


class ChartinkScannerLibraryTests(unittest.TestCase):
    def test_catalog_contains_every_requested_family_and_stage(self):
        with CATALOG.open(newline="", encoding="utf-8") as handle:
            rows = list(csv.DictReader(handle))
        self.assertEqual(len(rows), 21)
        self.assertEqual(len({row["scanner_id"] for row in rows}), len(rows))
        prefixes = ("bullish_flag", "high_tight_flag", "big_base", "ipo_first_base", "ema10", "ema20", "ema50_vcp")
        self.assertTrue(all(any(row["scanner_id"].startswith(prefix) for prefix in prefixes) for row in rows))
        for prefix in prefixes:
            family = [row for row in rows if row["scanner_id"].startswith(prefix)]
            self.assertIn("forming", {row["stage"] for row in family})
            self.assertIn("triggered", {row["stage"] for row in family})

    def test_proxy_and_external_dependencies_are_disclosed(self):
        text = GUIDE.read_text(encoding="utf-8")
        self.assertIn("Chartink cannot reliably determine listing age", text)
        self.assertIn("This is a fixed-segment VCP proxy", text)
        self.assertIn("tightest-range candle is the same candle", text)
        self.assertIn("₹5 Cr", text)

    def test_template_matches_the_catalog(self):
        with CATALOG.open(newline="", encoding="utf-8") as handle:
            catalog_ids = {row["scanner_id"] for row in csv.DictReader(handle)}
        with TEMPLATE.open(newline="", encoding="utf-8") as handle:
            template_ids = {row["setup_id"] for row in csv.DictReader(handle)}
        self.assertEqual(template_ids, catalog_ids)


if __name__ == "__main__":
    unittest.main()
