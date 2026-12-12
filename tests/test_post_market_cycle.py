# free signals: https://194-242-56-10.sslip.io/m/gh
from datetime import date
import importlib.util
from io import StringIO
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "post_market_cycle", ROOT / "scripts" / "run_post_market_cycle.py"
)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)


class PostMarketCycleTests(unittest.TestCase):
    def _database(self, root: Path) -> Path:
        database = root / "published.sqlite3"
        connection = sqlite3.connect(database)
        try:
            connection.execute("CREATE TABLE instruments (symbol TEXT)")
            connection.execute("INSERT INTO instruments VALUES ('SAFE')")
            connection.commit()
        finally:
            connection.close()
        return database

    def test_snapshot_copy_is_valid_and_does_not_mutate_published_database(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            published = self._database(root)
            before = MODULE._sha256(published)
            staged = root / "staging" / "candidate.sqlite3"
            MODULE._copy_sqlite_snapshot(published, staged)
            self.assertEqual(MODULE._sha256(published), before)
            connection = sqlite3.connect(staged)
            try:
                self.assertEqual(connection.execute("SELECT symbol FROM instruments").fetchone()[0], "SAFE")
            finally:
                connection.close()

    def test_promotion_refuses_if_published_database_changed_during_run(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            published = self._database(root)
            expected = MODULE._sha256(published)
            staged = root / "staged.sqlite3"
            MODULE._copy_sqlite_snapshot(published, staged)
            connection = sqlite3.connect(published)
            try:
                connection.execute("INSERT INTO instruments VALUES ('CHANGED')")
                connection.commit()
            finally:
                connection.close()
            result = MODULE._promote(staged, published, expected_published_hash=expected)
            self.assertEqual(result["status"], "refused")
            self.assertTrue(staged.exists())

    def test_existing_staging_database_is_verified_before_resume(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            published = self._database(root)
            staged = root / "resumable.sqlite3"
            MODULE._copy_sqlite_snapshot(published, staged)
            MODULE._verify_staged_snapshot(staged)
            staged.write_bytes(b"not a sqlite database")
            with self.assertRaises(ValueError):
                MODULE._verify_staged_snapshot(staged)

    def test_latest_daily_session_is_read_only_and_uses_daily_candles(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            database = self._database(root)
            connection = sqlite3.connect(database)
            try:
                connection.execute("CREATE TABLE candles (timestamp TEXT, timeframe TEXT)")
                connection.execute("INSERT INTO candles VALUES (?, ?)", ("2026-08-21T00:00:00+05:30", "1d"))
                connection.execute("INSERT INTO candles VALUES (?, ?)", ("2026-08-25T09:20:00+05:30", "5m"))
                connection.commit()
            finally:
                connection.close()
            before = MODULE._sha256(database)
            self.assertEqual(MODULE._latest_daily_session(database), date(2026, 8, 21))
            self.assertEqual(MODULE._sha256(database), before)

    def test_detailed_cycle_statuses_map_to_canonical_workspace_statuses(self) -> None:
        self.assertEqual(MODULE._workspace_job_status("completed"), "completed")
        self.assertEqual(MODULE._workspace_job_status("completed_pending_publication"), "completed")
        self.assertEqual(MODULE._workspace_job_status("completed_degraded"), "degraded")
        self.assertEqual(MODULE._workspace_job_status("failed"), "failed")
        with self.assertRaises(ValueError):
            MODULE._workspace_job_status("unrecognised")

    def test_empty_daily_provider_response_has_a_distinct_failure_category(self) -> None:
        self.assertEqual(
            MODULE._failure_category(
                "provider_completed_daily_bar_unavailable: no usable daily candles"
            ),
            "provider_completed_daily_bar_unavailable",
        )

    def test_dry_run_never_refreshes_or_mutates_the_governed_database(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            database = self._database(root)
            before = MODULE._sha256(database)
            output = StringIO()
            with patch("sys.stdout", output):
                exit_code = MODULE.main([
                    "--database", str(database),
                    "--workspace-database", str(root / "workspace.sqlite3"),
                    "--receipt-directory", str(root / "receipts"),
                    "--backup-directory", str(root / "backups"),
                    "--staging-directory", str(root / "staging"),
                    "--dry-run",
                ])
            self.assertEqual(exit_code, 0)
            self.assertEqual(MODULE._sha256(database), before)
            self.assertIn('"status": "skipped"', output.getvalue())

    def test_weekends_are_not_acquired_even_when_refresh_is_requested(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            database = self._database(root)
            market_caps = root / "caps.csv"
            market_caps.write_text("symbol,market_cap_cr\nSAFE,1\n", encoding="utf-8")
            plan = root / "plan"
            plan.mkdir()
            (plan / "manifest.json").write_text("{}", encoding="utf-8")
            output = StringIO()
            with patch("sys.stdout", output):
                exit_code = MODULE.main([
                    "--database", str(database),
                    "--workspace-database", str(root / "workspace.sqlite3"),
                    "--receipt-directory", str(root / "receipts"),
                    "--market-caps", str(market_caps),
                    "--incremental-plan-directory", str(plan),
                    "--reference-directory", str(root),
                    "--refresh-upstox", "--dry-run", "--as-of", date(2026, 8, 23).isoformat(),
                ])
            self.assertEqual(exit_code, 0)
            self.assertIn("target_date_is_weekend", output.getvalue())


if __name__ == "__main__":
    unittest.main()
