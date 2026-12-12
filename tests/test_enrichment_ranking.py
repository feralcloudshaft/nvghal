# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from ktr_dashboard.contracts import Candidate, CandidateStage, Horizon
from ktr_dashboard.enrichment import EvidenceItem, EvidenceRegistry, EvidenceSource
from ktr_dashboard.ranking import RankingInputs, rank_candidate
from ktr_dashboard.regime import MarketRegime


STAMP = datetime(2026, 8, 14, 10, 0, tzinfo=timezone.utc)


def candidate(target: str = "115") -> Candidate:
    return Candidate(
        symbol="TEST",
        exchange="NSE",
        segment="cash",
        horizon=Horizon.SWING,
        setup="bullish_flag",
        stage=CandidateStage.TRIGGERED,
        rule_version="flag-v1",
        data_timestamp=STAMP,
        captured_at=STAMP,
        entry=Decimal("100"),
        invalidation=Decimal("95"),
        target=Decimal(target),
        score=Decimal("80"),
        evidence={"pivot": "99"},
    )


def inputs(regime: MarketRegime = MarketRegime.RISK_ON) -> RankingInputs:
    return RankingInputs(
        trend_quality=Decimal("80"),
        relative_strength=Decimal("90"),
        setup_quality=Decimal("85"),
        volume_confirmation=Decimal("80"),
        sector_regime=Decimal("75"),
        market_regime=regime,
    )


class EnrichmentTests(unittest.TestCase):
    def test_registry_deduplicates_and_filters_stale_items(self):
        registry = EvidenceRegistry()
        item = EvidenceItem(
            symbol="TEST",
            source=EvidenceSource.KENSHO,
            evidence_type="momentum_mbo_confluence",
            data_timestamp=STAMP,
            captured_at=STAMP,
            expires_after=timedelta(days=2),
            confidence=90,
        )
        self.assertTrue(registry.record(item))
        self.assertFalse(registry.record(item))
        self.assertEqual(len(registry.for_symbol("TEST", at=STAMP + timedelta(days=1))), 1)
        self.assertEqual(len(registry.for_symbol("TEST", at=STAMP + timedelta(days=3))), 0)


class RankingTests(unittest.TestCase):
    def test_score_exposes_components_bonus_and_penalty(self):
        fresh = EvidenceItem(
            symbol="TEST",
            source=EvidenceSource.KENSHO,
            evidence_type="sector_rotation",
            data_timestamp=STAMP,
            captured_at=STAMP,
            expires_after=timedelta(days=2),
            confidence=80,
        )
        stale = EvidenceItem(
            symbol="TEST",
            source=EvidenceSource.BANANA_PATTERNS,
            evidence_type="vcp_stage",
            data_timestamp=STAMP - timedelta(days=10),
            captured_at=STAMP - timedelta(days=10),
            expires_after=timedelta(days=2),
            confidence=90,
        )
        result = rank_candidate(candidate(), inputs(MarketRegime.NEUTRAL), (fresh, stale), at=STAMP)
        self.assertTrue(result.eligible)
        self.assertIn("kensho:sector_rotation", result.bonuses)
        self.assertIn("neutral_regime", result.penalties)
        self.assertTrue(any(value.endswith(":stale") for value in result.ignored_evidence))

    def test_reward_risk_is_a_hard_gate(self):
        result = rank_candidate(candidate(target="107"), inputs(), (), at=STAMP)
        self.assertFalse(result.eligible)
        self.assertEqual(result.total_score, Decimal("0"))
        self.assertIn("reward_risk_below_2", result.hard_gate_failures)


if __name__ == "__main__":
    unittest.main()
