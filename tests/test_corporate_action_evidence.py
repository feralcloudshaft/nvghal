# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
from __future__ import annotations

import csv
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ktr_dashboard.corporate_action_evidence import stage_and_prepare_corporate_actions


class CorporateActionEvidenceTests(TestCase):
    def _database(self, path: Path) -> None:
        connection = sqlite3.connect(path)
        connection.execute("CREATE TABLE instruments (symbol TEXT NOT NULL, exchange TEXT NOT NULL)")
        connection.executemany("INSERT INTO instruments VALUES (?, 'NSE')", [("EQONE",), ("SMEONE",)])
        connection.commit()
        connection.close()

    def _write_export(self, path: Path, rows: list[dict[str, str]]) -> None:
        with path.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=["SYMBOL", "COMPANY NAME", "SERIES", "PURPOSE", "FACE VALUE", "EX-DATE", "RECORD DATE", "BOOK CLOSURE START DATE", "BOOK CLOSURE END DATE"])
            writer.writeheader()
            writer.writerows(rows)

    def test_stages_raw_exports_and_emits_unreviewed_current_universe_candidates(self) -> None:
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            database = root / "database.sqlite3"
            self._database(database)
            equity = root / "equity.csv"
            sme = root / "sme.csv"
            self._write_export(equity, [
                {"SYMBOL": "EQONE", "PURPOSE": "Bonus 1:1", "EX-DATE": "21-Aug-2026"},
                {"SYMBOL": "OUTSIDE", "PURPOSE": "Dividend - Rs 1", "EX-DATE": "21-Aug-2026"},
            ])
            self._write_export(sme, [
                {"SYMBOL": "SMEONE", "PURPOSE": "Face Value Split (Sub-Division)", "EX-DATE": "20-Aug-2026"},
                {"SYMBOL": "SMEONE", "PURPOSE": "Annual General Meeting", "EX-DATE": "20-Aug-2026"},
            ])
            destination = root / "raw"
            candidate = root / "candidate.csv"
            report = root / "report.json"
            dry_run = stage_and_prepare_corporate_actions(
                exports=(("equity", equity), ("sme", sme)), database_path=database,
                destination_directory=destination, candidate_output=candidate, report_output=report, apply=False,
            )
            self.assertFalse(dry_run["applied"])
            self.assertFalse(destination.exists())
            applied = stage_and_prepare_corporate_actions(
                exports=(("equity", equity), ("sme", sme)), database_path=database,
                destination_directory=destination, candidate_output=candidate, report_output=report, apply=True,
            )
            rows = list(csv.DictReader(candidate.open("r", encoding="utf-8", newline="")))
        self.assertTrue(applied["applied"])
        self.assertEqual(applied["status"], "candidate_manifest_requires_owner_review")
        self.assertEqual([(row["symbol"], row["action_type"]) for row in rows], [("SMEONE", "split"), ("EQONE", "bonus")])
        self.assertTrue(all("review_status=pending" in row["notes"] for row in rows))
