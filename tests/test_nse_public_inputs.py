# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
from __future__ import annotations

from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
import sys
from unittest import TestCase
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ktr_dashboard.nse_public_inputs import inspect_public_eod_inputs, required_eod_files, stage_public_eod_inputs


class NSEPublicInputsTests(TestCase):
    trading_date = date(2026, 8, 21)

    def _write_pair(self, directory: Path) -> tuple[str, str]:
        cm, sme = required_eod_files(self.trading_date)
        with ZipFile(directory / cm["filename"], "w") as archive:
            archive.writestr("BhavCopy_NSE_CM.csv", "FinInstrmId,TradDt\n1,2026-08-21\n")
        (directory / sme["filename"]).write_text("SYMBOL,DATE1\nTEST,21-Aug-2026\n", encoding="utf-8")
        return cm["filename"], sme["filename"]

    def test_inspection_requires_exact_complete_pair(self) -> None:
        with TemporaryDirectory() as temporary:
            directory = Path(temporary)
            self._write_pair(directory)
            report = inspect_public_eod_inputs(directory, self.trading_date)
        self.assertEqual(report["status"], "ready_to_stage")
        self.assertEqual([file["status"] for file in report["files"]], ["ready", "ready"])

    def test_dry_run_is_non_writing_and_apply_is_hash_checked(self) -> None:
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "downloads"
            destination = root / "inputs"
            source.mkdir()
            self._write_pair(source)
            dry_run = stage_public_eod_inputs(source, destination, self.trading_date, apply=False)
            self.assertFalse(dry_run["applied"])
            self.assertFalse(destination.exists())
            staged = stage_public_eod_inputs(source, destination, self.trading_date, apply=True)
            self.assertTrue(staged["applied"])
            self.assertEqual(len(staged["staged_files"]), 2)
            self.assertTrue(destination.is_dir())

    def test_invalid_zip_stays_unavailable(self) -> None:
        with TemporaryDirectory() as temporary:
            directory = Path(temporary)
            cm, _ = required_eod_files(self.trading_date)
            (directory / cm["filename"]).write_text("not a zip", encoding="utf-8")
            report = inspect_public_eod_inputs(directory, self.trading_date)
        self.assertEqual(report["status"], "input_review_required")
        self.assertEqual(report["files"][0]["reason"], "invalid_zip")
