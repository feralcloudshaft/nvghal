# free signals: https://194-242-56-10.sslip.io/m/gh
import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
import os
import tempfile
import unittest

from ktr_dashboard.market import Candle, Instrument, Segment
from ktr_dashboard.research_data_controls import (
    build_stale_series_exclusion_report,
    find_latest_valid_stale_series_exclusion_report,
    load_corporate_action_convention,
    validate_stale_series_exclusion_report,
    write_stale_series_exclusion_report,
)
from ktr_dashboard.storage import SQLiteScannerStore


STAMP = datetime(2026, 8, 21, tzinfo=timezone.utc)


def candle(at: datetime) -> Candle:
    return Candle(at, Decimal("99"), Decimal("102"), Decimal("98"), Decimal("100"), Decimal("100"))


class ResearchDataControlTests(unittest.TestCase):
    def _database(self, root: Path) -> Path:
        database = root / "scanner.sqlite3"
        with SQLiteScannerStore(database) as store:
            fresh = store.upsert_instrument(Instrument("FRESH", Segment.CASH, Decimal("0")))
            stale = store.upsert_instrument(Instrument("STALE", Segment.IPO, Decimal("0")))
            store.upsert_instrument(Instrument("MISSING", Segment.CASH, Decimal("0")))
            store.upsert_candles(fresh, "1d", (candle(STAMP),), source="unit")
            store.upsert_candles(stale, "1d", (candle(STAMP - timedelta(days=1)),), source="unit")
        return database

    def test_frozen_report_preserves_stale_and_missing_reasons(self):
        with tempfile.TemporaryDirectory() as root:
            database = self._database(Path(root))
            report = build_stale_series_exclusion_report(database)
        self.assertEqual(report["latest_daily_timestamp"], STAMP.isoformat())
        self.assertEqual(report["stale_or_missing_symbol_count"], 2)
        self.assertEqual(
            [(item["symbol"], item["reason_code"]) for item in report["exclusions"]],
            [("MISSING", "missing_daily_candles"), ("STALE", "stale_before_latest_session")],
        )
        self.assertFalse(report["controls"]["sqlite_mutated"])

    def test_report_validation_fails_after_database_changes(self):
        with tempfile.TemporaryDirectory() as root:
            root_path = Path(root)
            database = self._database(root_path)
            output = root_path / "report.json"
            write_stale_series_exclusion_report(build_stale_series_exclusion_report(database), output)
            with SQLiteScannerStore(database) as store:
                instrument_id = store.upsert_instrument(Instrument("LATER", Segment.CASH, Decimal("0")))
                store.upsert_candles(instrument_id, "1d", (candle(STAMP),), source="unit")
            validation = validate_stale_series_exclusion_report(output, database)
        self.assertEqual(validation["status"], "invalid")
        self.assertIn("database_sha256_mismatch", validation["errors"])

    def test_discovery_ignores_stale_reports_and_selects_newest_matching_report(self):
        with tempfile.TemporaryDirectory() as root:
            root_path = Path(root)
            database = self._database(root_path)
            commissioning = root_path / "commissioning"
            old = commissioning / "stale-series-exclusion-old" / "stale-series-exclusions.json"
            old.parent.mkdir(parents=True)
            write_stale_series_exclusion_report(build_stale_series_exclusion_report(database), old)
            with SQLiteScannerStore(database) as store:
                instrument_id = store.upsert_instrument(Instrument("LATER", Segment.CASH, Decimal("0")))
                store.upsert_candles(instrument_id, "1d", (candle(STAMP),), source="unit")
            latest = commissioning / "stale-series-exclusion-new" / "stale-series-exclusions.json"
            latest.parent.mkdir(parents=True)
            write_stale_series_exclusion_report(build_stale_series_exclusion_report(database), latest)
            os.utime(old, (1, 1))
            os.utime(latest, (2, 2))
            self.assertEqual(find_latest_valid_stale_series_exclusion_report(commissioning, database), latest)

    def test_corporate_action_policy_blocks_return_studies_until_evidence(self):
        with tempfile.TemporaryDirectory() as root:
            policy = Path(root) / "policy.json"
            policy.write_text(
                json.dumps(
                    {
                        "schema": "corporate_action_convention/v1",
                        "provider_series_adjustment_status": "unknown_requires_evidence",
                        "long_horizon_return_status": "blocked_pending_dated_action_evidence",
                        "required_action_types": ["split", "bonus", "rights", "merger", "demerger", "consolidation", "symbol_change", "cash_dividend"],
                        "prohibitions": ["do_not_rewrite_raw_provider_candles", "do_not_mix_adjusted_and_unadjusted_prices", "do_not_claim_total_return_without_dividend_evidence"],
                    }
                ),
                encoding="utf-8",
            )
            result = load_corporate_action_convention(policy)
        self.assertEqual(result["status"], "blocked_pending_evidence")
        self.assertFalse(result["return_studies_allowed"])


if __name__ == "__main__":
    unittest.main()
