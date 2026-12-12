import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ktr_dashboard.acquisition_audit import audit_full_nse_acquisition


class AcquisitionAuditTests(unittest.TestCase):
    def _fixture(self, *, volume: str = "100") -> tuple[Path, Path]:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        plan = root / "plan"
        plan.mkdir()
        (plan / "batch-001.txt").write_text("ALPHA\n", encoding="utf-8")
        (plan / "manifest.json").write_text(
            json.dumps(
                {
                    "requested_count": 1,
                    "batches": [{"sequence": 1, "file": "batch-001.txt", "symbol_count": 1}],
                }
            ),
            encoding="utf-8",
        )
        summary = {
            "sync_failure_count": 0,
            "requested_record_count": 1,
            "requested_symbol_file_count": 1,
            "chunk_count": 7,
            "verified_chunks": 7,
        }
        (plan / "run-log.ndjson").write_text(
            json.dumps(
                {
                    "batch_sequence": 1,
                    "completed_at": "2026-08-22T00:00:00Z",
                    "exit_code": 0,
                    "output": json.dumps(summary),
                }
            )
            + "\n",
            encoding="utf-8",
        )
        database = root / "data.sqlite3"
        connection = sqlite3.connect(database)
        connection.executescript(
            """
            CREATE TABLE instruments (id INTEGER PRIMARY KEY, symbol TEXT, exchange TEXT);
            CREATE TABLE candles (
                instrument_id INTEGER, timeframe TEXT, timestamp TEXT,
                open TEXT, high TEXT, low TEXT, close TEXT, volume TEXT, source TEXT
            );
            INSERT INTO instruments VALUES (1, 'ALPHA', 'NSE');
            """
        )
        connection.execute(
            "INSERT INTO candles VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (1, "1d", "2026-08-21T00:00:00+05:30", "10", "11", "9", "10.5", volume, "fixture"),
        )
        connection.commit()
        connection.close()
        return plan, database

    def test_accepts_complete_receipts_and_zero_volume_warning(self):
        plan, database = self._fixture(volume="0")
        report = audit_full_nse_acquisition(plan, database)
        self.assertTrue(report["accepted"])
        self.assertEqual(report["receipt_checks"]["verified_chunk_count"], 7)
        self.assertEqual(report["database_checks"]["zero_volume_daily_observation_count"], 1)
        self.assertEqual(report["database_checks"]["structurally_invalid_daily_ohlcv_count"], 0)

    def test_rejects_negative_volume(self):
        plan, database = self._fixture(volume="-1")
        report = audit_full_nse_acquisition(plan, database)
        self.assertFalse(report["accepted"])
        self.assertEqual(report["database_checks"]["structurally_invalid_daily_ohlcv_count"], 1)

    def test_rejects_changed_frozen_reference_file(self):
        plan, database = self._fixture()
        market_caps = plan.parent / "market-caps.csv"
        market_caps.write_text("changed-after-plan-freeze\n", encoding="utf-8")
        manifest_path = plan / "manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["market_caps_file"] = str(market_caps)
        manifest["reference_sha256"] = {"market_caps": "0" * 64}
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
        report = audit_full_nse_acquisition(plan, database)
        self.assertFalse(report["accepted"])
        self.assertEqual(report["reference_hash_checks"]["mismatches"][0]["key"], "market_caps")


if __name__ == "__main__":
    unittest.main()
