# free signals: https://194-242-56-10.sslip.io/m/gh
import tempfile
import unittest
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path

from ktr_dashboard.contracts import Candidate, CandidateStage, Horizon, SignalEvent
from ktr_dashboard.research_workspace import ResearchWorkspaceStore
from ktr_dashboard.scheduled_alerts import deliver_scan_alerts
from ktr_dashboard.storage import SQLiteScannerStore


STAMP = datetime(2026, 8, 26, 15, 31, tzinfo=timezone.utc)


class FakeTransport:
    def __init__(self) -> None:
        self.calls: list[str] = []

    def send(self, message: str) -> str:
        self.calls.append(message)
        return "telegram-message-1"


def candidate(*, timestamp: datetime = STAMP) -> Candidate:
    return Candidate(
        symbol="SAFE",
        exchange="NSE",
        segment="cash",
        horizon=Horizon.SWING,
        setup="bullish_flag",
        stage=CandidateStage.TRIGGERED,
        rule_version="v1",
        data_timestamp=timestamp,
        captured_at=timestamp,
        entry=Decimal("100"),
        invalidation=Decimal("95"),
        target=Decimal("115"),
        score=Decimal("85"),
        evidence={"pivot": "99"},
    )


class ScheduledAlertTests(unittest.TestCase):
    def _persist_event(self, database: Path, run_id: str, item: Candidate) -> SignalEvent:
        event = SignalEvent(
            symbol=item.symbol,
            setup=item.setup,
            rule_version=item.rule_version,
            horizon=item.horizon,
            stage=item.stage,
            trigger_timestamp=item.data_timestamp,
            source="unit",
        )
        with SQLiteScannerStore(database) as store:
            store.begin_scan_run(
                run_id,
                horizon=item.horizon,
                timeframe="1d",
                requested_at=item.data_timestamp,
                registry_version="unit-v1",
                source="unit",
            )
            candidate_key = store.upsert_candidate(run_id, item)
            self.assertTrue(store.record_signal_event(event, candidate_key=candidate_key))
        return event

    def test_live_delivery_is_run_scoped_deduplicated_and_audited(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            scanner_database = root / "scanner.sqlite3"
            workspace_database = root / "workspace.sqlite3"
            event = self._persist_event(scanner_database, "published-run", candidate())
            self._persist_event(
                scanner_database,
                "other-run",
                candidate(timestamp=datetime(2026, 8, 25, 15, 31, tzinfo=timezone.utc)),
            )
            transport = FakeTransport()

            first = deliver_scan_alerts(
                database=str(scanner_database),
                workspace_database=str(workspace_database),
                scan_run_id="published-run",
                target_date=date(2026, 8, 26),
                transport=transport,
                dashboard_url="http://127.0.0.1:8877",
            )
            second = deliver_scan_alerts(
                database=str(scanner_database),
                workspace_database=str(workspace_database),
                scan_run_id="published-run",
                target_date=date(2026, 8, 26),
                transport=transport,
                dashboard_url="http://127.0.0.1:8877",
            )

            self.assertEqual(first.sent, 1)
            self.assertEqual(first.considered_events, 1)
            self.assertEqual(second.deduplicated, 1)
            self.assertEqual(transport.calls.__len__(), 1)
            self.assertIn("SAFE", transport.calls[0])
            with ResearchWorkspaceStore(workspace_database) as workspace:
                audit = workspace.recent_audit_events()
            self.assertEqual(audit[0]["event_type"], "operation.scheduled_telegram_delivery")
            self.assertEqual(audit[0]["payload"]["scan_run_id"], "published-run")
            self.assertNotIn(event.event_key, str(audit[0]["payload"]))

    def test_preview_does_not_send_or_create_a_workspace_database(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            scanner_database = root / "scanner.sqlite3"
            workspace_database = root / "workspace.sqlite3"
            self._persist_event(scanner_database, "published-run", candidate())

            result = deliver_scan_alerts(
                database=str(scanner_database),
                workspace_database=str(workspace_database),
                scan_run_id="published-run",
                target_date=date(2026, 8, 26),
                transport=None,
                dashboard_url="http://127.0.0.1:8877",
            )

            self.assertEqual(result.status, "preview")
            self.assertEqual(result.eligible_events, 1)
            self.assertFalse(workspace_database.exists())


if __name__ == "__main__":
    unittest.main()
