# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
import csv
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

from ktr_dashboard.nse_eod_reconciliation import (
    build_eod_reconciliation_plan,
    reconcile_eod_plan,
    write_eod_reconciliation_plan,
)


STAMP = "2026-08-21T00:00:00+05:30"


class NseEodReconciliationTests(unittest.TestCase):
    def _database(self, root: Path) -> Path:
        database = root / "provider.sqlite3"
        connection = sqlite3.connect(database)
        connection.executescript(
            """
            CREATE TABLE instruments (
                id INTEGER PRIMARY KEY, symbol TEXT NOT NULL, exchange TEXT NOT NULL,
                segment TEXT NOT NULL, market_cap_cr TEXT NOT NULL, listing_date TEXT,
                suspended INTEGER NOT NULL, metadata_json TEXT NOT NULL
            );
            CREATE TABLE candles (
                instrument_id INTEGER NOT NULL, timeframe TEXT NOT NULL, timestamp TEXT NOT NULL,
                open TEXT NOT NULL, high TEXT NOT NULL, low TEXT NOT NULL, close TEXT NOT NULL,
                volume TEXT NOT NULL, source TEXT NOT NULL
            );
            """
        )
        records = (
            ("LARGE", "cash", "100000", "2000-01-01", 1000),
            ("FNO", "fno", "50000", "2001-01-01", 800),
            ("SME", "cash", "500", "2002-01-01", 700),
            ("FRESH", "cash", "200", "2026-08-01", 600),
            ("LOW", "cash", "100", "2003-01-01", 1),
        )
        for identifier, (symbol, segment, market_cap, listing_date, volume) in enumerate(records, start=1):
            metadata = json.dumps({"fno_eligible": symbol == "FNO"})
            connection.execute(
                "INSERT INTO instruments VALUES (?, ?, 'NSE', ?, ?, ?, 0, ?)",
                (identifier, symbol, segment, market_cap, listing_date, metadata),
            )
            connection.execute(
                "INSERT INTO candles VALUES (?, '1d', ?, '100', '102', '99', '101', ?, 'provider')",
                (identifier, STAMP, str(volume)),
            )
        connection.commit()
        connection.close()
        return database

    def _official_csv(self, path: Path, symbols: list[str], *, mismatched_symbol: str | None = None) -> None:
        with path.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=["TckrSymb", "OpnPric", "HghPric", "LwPric", "ClsPric", "TtlTradgVol"])
            writer.writeheader()
            for symbol in symbols:
                writer.writerow(
                    {
                        "TckrSymb": symbol,
                        "OpnPric": "100",
                        "HghPric": "102",
                        "LwPric": "99",
                        "ClsPric": "102" if symbol == mismatched_symbol else "101",
                        "TtlTradgVol": {"LARGE": "1000", "FNO": "800", "SME": "700", "FRESH": "600", "LOW": "1"}[symbol],
                    }
                )

    def _official_csv_rows(self, path: Path, rows: list[dict[str, str]]) -> None:
        with path.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=["TckrSymb", "OpnPric", "HghPric", "LwPric", "ClsPric", "TtlTradgVol"])
            writer.writeheader()
            writer.writerows(rows)

    def test_plan_is_representative_and_report_preserves_mismatch(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            database = self._database(root)
            sme = root / "nse-sme.csv"
            sme.write_text("SYMBOL\nSME\n", encoding="utf-8")
            quarantine = root / "quarantine.txt"
            quarantine.write_text("# retained\nEXCEPTION\n", encoding="utf-8")
            plan = build_eod_reconciliation_plan(
                database,
                official_sme_reference=sme,
                samples_per_stratum=1,
                quarantine_file=quarantine,
            )
            self.assertEqual(plan["sample_count"], 5)
            self.assertEqual({item["stratum"] for item in plan["samples"]}, {"large_cap", "fno", "official_sme", "fresh_listing", "low_liquidity"})
            self.assertEqual(plan["provider_quarantine_symbols"], ["EXCEPTION"])
            plan_path = root / "plan.json"
            manifest_path = root / "manifest.csv"
            write_eod_reconciliation_plan(plan, json_output=plan_path, csv_output=manifest_path)
            self.assertTrue(manifest_path.exists())
            official = root / "official.csv"
            self._official_csv(official, [item["symbol"] for item in plan["samples"]], mismatched_symbol="FRESH")
            report = reconcile_eod_plan(
                plan_path,
                official_files=(official,),
                source_urls=("https://www.nseindia.com/all-reports",),
                trading_date="2026-08-21",
            )
        self.assertEqual(report["status"], "reconciliation_review_required")
        self.assertEqual(report["counts"]["material_mismatch"], 1)
        mismatch = next(item for item in report["comparisons"] if item["symbol"] == "FRESH")
        self.assertEqual(mismatch["material_difference_fields"], ["close"])
        self.assertEqual(report["provider_quarantine_symbols"], ["EXCEPTION"])

    def test_rejects_official_file_for_a_different_trading_date(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            database = self._database(root)
            sme = root / "nse-sme.csv"
            sme.write_text("SYMBOL\nSME\n", encoding="utf-8")
            plan = build_eod_reconciliation_plan(database, official_sme_reference=sme, samples_per_stratum=1)
            plan_path = root / "plan.json"
            manifest_path = root / "manifest.csv"
            write_eod_reconciliation_plan(plan, json_output=plan_path, csv_output=manifest_path)
            official = root / "official.csv"
            self._official_csv(official, [item["symbol"] for item in plan["samples"]])
            with self.assertRaisesRegex(ValueError, "trading date"):
                reconcile_eod_plan(
                    plan_path,
                    official_files=(official,),
                    source_urls=("https://www.nseindia.com/all-reports",),
                    trading_date="2026-08-20",
                )

    def test_ignores_unrelated_multi_series_rows_but_accepts_identical_cross_file_confirmation(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            database = self._database(root)
            sme = root / "nse-sme.csv"
            sme.write_text("SYMBOL\nSME\n", encoding="utf-8")
            plan = build_eod_reconciliation_plan(database, official_sme_reference=sme, samples_per_stratum=1)
            plan_path = root / "plan.json"
            manifest_path = root / "manifest.csv"
            write_eod_reconciliation_plan(plan, json_output=plan_path, csv_output=manifest_path)
            primary = root / "primary.csv"
            symbols = [item["symbol"] for item in plan["samples"]]
            self._official_csv(primary, symbols)
            with primary.open("a", encoding="utf-8") as handle:
                handle.write("UNRELATED,100,102,99,101,1000\nUNRELATED,100,102,99,101,1000\n")
            confirmation = root / "confirmation.csv"
            self._official_csv(confirmation, ["SME"])
            report = reconcile_eod_plan(
                plan_path,
                official_files=(primary, confirmation),
                source_urls=("https://www.nseindia.com/all-reports", "https://www.nseindia.com/all-reports"),
                trading_date="2026-08-21",
            )
        self.assertEqual(report["status"], "reconciliation_complete_no_material_discrepancies")
        self.assertEqual(report["official_sources"][0]["frozen_sample_row_count"], 5)
        self.assertEqual(report["official_sources"][0]["row_count"], 7)
        self.assertEqual(report["official_identical_overlap_confirmations"][0]["symbol"], "SME")

    def test_rejects_conflicting_cross_file_confirmation(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            database = self._database(root)
            sme = root / "nse-sme.csv"
            sme.write_text("SYMBOL\nSME\n", encoding="utf-8")
            plan = build_eod_reconciliation_plan(database, official_sme_reference=sme, samples_per_stratum=1)
            plan_path = root / "plan.json"
            manifest_path = root / "manifest.csv"
            write_eod_reconciliation_plan(plan, json_output=plan_path, csv_output=manifest_path)
            primary = root / "primary.csv"
            self._official_csv(primary, [item["symbol"] for item in plan["samples"]])
            conflict = root / "conflict.csv"
            self._official_csv_rows(conflict, [{"TckrSymb": "SME", "OpnPric": "100", "HghPric": "102", "LwPric": "99", "ClsPric": "102", "TtlTradgVol": "700"}])
            with self.assertRaisesRegex(ValueError, "conflict"):
                reconcile_eod_plan(
                    plan_path,
                    official_files=(primary, conflict),
                    source_urls=("https://www.nseindia.com/all-reports", "https://www.nseindia.com/all-reports"),
                    trading_date="2026-08-21",
                )

    def test_accepts_nse_sme_net_traded_quantity_header(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            database = self._database(root)
            sme = root / "nse-sme.csv"
            sme.write_text("SYMBOL\nSME\n", encoding="utf-8")
            plan = build_eod_reconciliation_plan(database, official_sme_reference=sme, samples_per_stratum=1)
            plan_path = root / "plan.json"
            manifest_path = root / "manifest.csv"
            write_eod_reconciliation_plan(plan, json_output=plan_path, csv_output=manifest_path)
            official = root / "official.csv"
            with official.open("w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=["SYMBOL", "OPEN_PRICE", "HIGH_PRICE", "LOW_PRICE", "CLOSE_PRICE", "NET_TRDQTY"])
                writer.writeheader()
                for symbol in [item["symbol"] for item in plan["samples"]]:
                    writer.writerow({"SYMBOL": symbol, "OPEN_PRICE": "100", "HIGH_PRICE": "102", "LOW_PRICE": "99", "CLOSE_PRICE": "101", "NET_TRDQTY": {"LARGE": "1000", "FNO": "800", "SME": "700", "FRESH": "600", "LOW": "1"}[symbol]})
            report = reconcile_eod_plan(
                plan_path,
                official_files=(official,),
                source_urls=("https://www.nseindia.com/all-reports",),
                trading_date="2026-08-21",
            )
        self.assertEqual(report["status"], "reconciliation_complete_no_material_discrepancies")


if __name__ == "__main__":
    unittest.main()
