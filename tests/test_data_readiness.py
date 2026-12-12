# free signals: https://194-242-56-10.sslip.io/m/gh
import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
import tempfile
import unittest

from ktr_dashboard.data_readiness import build_data_readiness_snapshot
from ktr_dashboard.market import Candle, Instrument, Segment
from ktr_dashboard.research_data_controls import build_stale_series_exclusion_report, write_stale_series_exclusion_report
from ktr_dashboard.storage import SQLiteScannerStore


STAMP = datetime(2026, 8, 21, tzinfo=timezone.utc)


def candle(at: datetime, volume: str = "100") -> Candle:
    return Candle(at, Decimal("99"), Decimal("102"), Decimal("98"), Decimal("100"), Decimal(volume))


class DataReadinessTests(unittest.TestCase):
    def test_readiness_preserves_stale_zero_volume_and_quarantine_warnings(self):
        with tempfile.TemporaryDirectory() as root:
            database = Path(root) / "scanner.sqlite3"
            with SQLiteScannerStore(database) as store:
                fresh = store.upsert_instrument(Instrument("FRESH", Segment.CASH, Decimal("0")))
                stale = store.upsert_instrument(Instrument("STALE", Segment.CASH, Decimal("0")))
                store.upsert_candles(fresh, "1d", (candle(STAMP, "0"),), source="unit")
                store.upsert_candles(stale, "1d", (candle(STAMP - timedelta(days=1)),), source="unit")
            report = Path(root) / "acceptance.json"
            report.write_text(json.dumps({"database": str(database), "accepted": True, "status": "accepted_for_current_universe_research"}), encoding="utf-8")
            quarantines = Path(root) / "quarantine.txt"
            quarantines.write_text("# controlled exception\nTEST\n", encoding="utf-8")
            snapshot = build_data_readiness_snapshot(database, acceptance_report=report, quarantine_file=quarantines)
        self.assertEqual(snapshot["status"], "research_ready_with_gates")
        self.assertEqual(snapshot["acceptance"]["status"], "accepted_for_current_universe_research")
        self.assertEqual(snapshot["coverage"]["latest_session_covered_symbol_count"], 1)
        self.assertEqual(snapshot["coverage"]["stale_before_latest_session_count"], 1)
        self.assertEqual(snapshot["coverage"]["raw_zero_volume_observation_count"], 1)
        self.assertEqual(snapshot["provider_quarantines"], ["TEST"])

    def test_readiness_exposes_bound_stale_report_and_blocked_corporate_action_policy(self):
        with tempfile.TemporaryDirectory() as root:
            root_path = Path(root)
            database = root_path / "scanner.sqlite3"
            with SQLiteScannerStore(database) as store:
                fresh = store.upsert_instrument(Instrument("FRESH", Segment.CASH, Decimal("0")))
                stale = store.upsert_instrument(Instrument("STALE", Segment.CASH, Decimal("0")))
                store.upsert_candles(fresh, "1d", (candle(STAMP),), source="unit")
                store.upsert_candles(stale, "1d", (candle(STAMP - timedelta(days=1)),), source="unit")
            report = root_path / "stale.json"
            write_stale_series_exclusion_report(build_stale_series_exclusion_report(database), report)
            policy = root_path / "corporate-actions.json"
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
            snapshot = build_data_readiness_snapshot(
                database,
                stale_exclusion_report=report,
                corporate_action_policy=policy,
            )
        self.assertEqual(snapshot["stale_series_exclusion_control"]["status"], "valid")
        self.assertEqual(snapshot["corporate_action_control"]["status"], "blocked_pending_evidence")
        self.assertIn(
            "long_horizon_returns_blocked_pending_corporate_action_evidence",
            [warning["code"] for warning in snapshot["warnings"]],
        )


if __name__ == "__main__":
    unittest.main()
