# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
import unittest
from datetime import datetime, timezone
from decimal import Decimal

from ktr_dashboard.contracts import Candidate, CandidateStage, Horizon, RiskPlan, SignalEvent
from ktr_dashboard.source_policy import AccessRoute, SourcePolicy


class RiskPlanTests(unittest.TestCase):
    def test_one_percent_risk_sizes_position_without_order_side_effect(self):
        plan = RiskPlan(
            equity=Decimal("100000"),
            entry=Decimal("100"),
            invalidation=Decimal("95"),
            target=Decimal("115"),
        )
        self.assertEqual(plan.quantity(), 200)
        self.assertEqual(plan.reward_risk, Decimal("3"))

    def test_rejects_widened_or_invalid_stop(self):
        plan = RiskPlan(
            equity=Decimal("100000"),
            entry=Decimal("100"),
            invalidation=Decimal("101"),
            target=Decimal("115"),
        )
        with self.assertRaises(ValueError):
            plan.validate()


class ContractTests(unittest.TestCase):
    def setUp(self):
        stamp = datetime(2026, 8, 14, 10, 0, tzinfo=timezone.utc)
        self.candidate = Candidate(
            symbol="TEST",
            exchange="NSE",
            segment="cash",
            horizon=Horizon.SWING,
            setup="bullish_flag",
            stage=CandidateStage.TRIGGERED,
            rule_version="flag-v1",
            data_timestamp=stamp,
            captured_at=stamp,
            entry=Decimal("100"),
            invalidation=Decimal("95"),
            target=Decimal("115"),
            score=Decimal("82"),
            evidence={"pivot": "99.5", "volume_ratio": "1.8"},
        )

    def test_candidate_requires_explainable_evidence(self):
        self.candidate.validate()
        self.assertEqual(self.candidate.risk_reward, Decimal("3"))

    def test_signal_event_key_is_stable(self):
        event = SignalEvent(
            symbol="TEST",
            setup="bullish_flag",
            rule_version="flag-v1",
            horizon=Horizon.SWING,
            stage=CandidateStage.TRIGGERED,
            trigger_timestamp=self.candidate.data_timestamp,
            source="chartink",
        )
        self.assertEqual(event.event_key, event.event_key)
        self.assertEqual(len(event.event_key), 64)

    def test_source_policy_rejects_private_routes(self):
        policy = SourcePolicy()
        policy.assert_allowed(AccessRoute.VISIBLE_UI)
        with self.assertRaises(PermissionError):
            policy.assert_allowed(AccessRoute.PRIVATE_ENDPOINT)


if __name__ == "__main__":
    unittest.main()
