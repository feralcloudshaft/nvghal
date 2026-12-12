import unittest
from datetime import datetime, timezone
from decimal import Decimal

from ktr_dashboard.candidate_service import CandidateRecord, CandidateService
from ktr_dashboard.contracts import Candidate, CandidateStage, Horizon
from ktr_dashboard.ranking import RankingResult


STAMP = datetime(2026, 8, 14, tzinfo=timezone.utc)


def record(symbol: str, score: str, setup: str = "bullish_flag") -> CandidateRecord:
    candidate = Candidate(
        symbol=symbol,
        exchange="NSE",
        segment="cash",
        horizon=Horizon.SWING,
        setup=setup,
        stage=CandidateStage.TRIGGERED,
        rule_version="v1",
        data_timestamp=STAMP,
        captured_at=STAMP,
        entry=Decimal("100"),
        invalidation=Decimal("95"),
        target=Decimal("115"),
        score=Decimal(score),
        evidence={"pivot": "99"},
    )
    ranking = RankingResult(True, Decimal(score), {}, {}, {}, (), ())
    return CandidateRecord(candidate, ranking, "Industrials", "Engineering", "Capital Goods")


class CandidateServiceTests(unittest.TestCase):
    def test_query_filters_and_sorts_ranked_candidates(self):
        service = CandidateService((record("LOW", "60"), record("HIGH", "90"), record("OTHER", "95", "ema10_pullback")))
        rows = service.query(setup="bullish_flag", minimum_score=Decimal("70"))
        self.assertEqual(tuple(row.candidate.symbol for row in rows), ("HIGH",))

    def test_payload_exposes_risk_reward_and_score(self):
        payload = record("TEST", "90").to_dict()
        self.assertEqual(payload["candidate"]["risk_reward"], "3.00")
        self.assertEqual(payload["ranking"]["total_score"], "90")


if __name__ == "__main__":
    unittest.main()
