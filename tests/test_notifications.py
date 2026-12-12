# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
import unittest
from datetime import datetime, timezone
from decimal import Decimal
import sqlite3
import tempfile
from pathlib import Path

from ktr_dashboard.candidate_service import CandidateRecord
from ktr_dashboard.contracts import Candidate, CandidateStage, Horizon
from ktr_dashboard.notifications import (
    DeliveryLedger,
    DeliveryStatus,
    NotificationService,
    format_candidate_alert,
)
from ktr_dashboard.ranking import RankingResult


class FakeTransport:
    def __init__(self, fail: bool = False):
        self.fail = fail
        self.calls = 0

    def send(self, message: str) -> str:
        self.calls += 1
        if self.fail:
            raise TimeoutError("provider timeout")
        return "message-123"


def candidate_record() -> CandidateRecord:
    stamp = datetime(2026, 8, 14, tzinfo=timezone.utc)
    candidate = Candidate(
        symbol="TEST",
        exchange="NSE",
        segment="cash",
        horizon=Horizon.SWING,
        setup="bullish_flag",
        stage=CandidateStage.TRIGGERED,
        rule_version="v1",
        data_timestamp=stamp,
        captured_at=stamp,
        entry=Decimal("100"),
        invalidation=Decimal("95"),
        target=Decimal("115"),
        score=Decimal("85"),
        evidence={"pivot": "99"},
    )
    return CandidateRecord(candidate, RankingResult(True, Decimal("88"), {}, {}, {}, (), ()), "Industrials", "Engineering")


class NotificationTests(unittest.TestCase):
    def test_sent_event_is_not_delivered_twice(self):
        transport = FakeTransport()
        service = NotificationService("telegram", transport, DeliveryLedger())
        first = service.deliver("event-1", "hello")
        second = service.deliver("event-1", "hello")
        self.assertEqual(first.status, DeliveryStatus.SENT)
        self.assertEqual(second.status, DeliveryStatus.SENT)
        self.assertEqual(transport.calls, 1)

    def test_failures_reach_dead_letter_after_max_attempts(self):
        ledger = DeliveryLedger()
        service = NotificationService("telegram", FakeTransport(fail=True), ledger, max_attempts=3)
        self.assertEqual(service.deliver("event-2", "hello").status, DeliveryStatus.FAILED)
        self.assertEqual(service.deliver("event-2", "hello").status, DeliveryStatus.FAILED)
        final = service.deliver("event-2", "hello")
        self.assertEqual(final.status, DeliveryStatus.DEAD_LETTER)
        self.assertEqual(len(ledger.dead_letters()), 1)

    def test_failed_delivery_survives_ledger_reconstruction(self):
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "notifications.sqlite3"
            first_connection = sqlite3.connect(database)
            first_ledger = DeliveryLedger(first_connection)
            first_service = NotificationService(
                "telegram",
                FakeTransport(fail=True),
                first_ledger,
                max_attempts=3,
            )
            first = first_service.deliver("event-persisted", "hello")
            self.assertEqual(first.status, DeliveryStatus.FAILED)
            first_connection.close()

            second_connection = sqlite3.connect(database)
            second_ledger = DeliveryLedger(second_connection)
            restored = second_ledger.get("telegram", "event-persisted")
            self.assertIsNotNone(restored)
            self.assertEqual(restored.status, DeliveryStatus.FAILED)
            self.assertEqual(restored.attempts, 1)
            self.assertEqual(restored.last_error, "provider timeout")
            second_connection.close()

    def test_alert_contains_risk_and_manual_review_disclaimer(self):
        message = format_candidate_alert(candidate_record(), "http://127.0.0.1:8765")
        self.assertIn("R:R: 3.00", message)
        self.assertIn("Manual verification required", message)


if __name__ == "__main__":
    unittest.main()
