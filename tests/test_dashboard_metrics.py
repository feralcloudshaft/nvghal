# free signals: https://194-242-56-10.sslip.io/m/gh
import unittest
from datetime import datetime, timezone
from decimal import Decimal

from ktr_dashboard.candidate_service import CandidateRecord
from ktr_dashboard.contracts import Candidate, CandidateStage, Horizon
from ktr_dashboard.dashboard_metrics import setup_catalog, summarize_candidates
from ktr_dashboard.ranking import RankingResult


NOW = datetime(2026, 8, 14, tzinfo=timezone.utc)


def _record(symbol: str, setup: str, stage: CandidateStage, score: str, sector: str) -> CandidateRecord:
    candidate = Candidate(
        symbol=symbol,
        exchange="NSE",
        segment="cash",
        horizon=Horizon.SWING,
        setup=setup,
        stage=stage,
        rule_version="test-v1",
        data_timestamp=NOW,
        captured_at=NOW,
        entry=Decimal("100"),
        invalidation=Decimal("95"),
        target=Decimal("115"),
        score=Decimal(score),
        evidence={"fixture": "true"},
    )
    ranking = RankingResult(True, Decimal(score), {}, {}, {}, (), ())
    return CandidateRecord(candidate, ranking, sector, "Industry", "Theme")


class DashboardMetricsTests(unittest.TestCase):
    def test_summary_reconciles_stages_and_averages(self):
        rows = (
            _record("AAA", "bullish_flag", CandidateStage.TRIGGERED, "90", "Banks"),
            _record("BBB", "bullish_flag", CandidateStage.FORMING, "70", "Banks"),
            _record("CCC", "ema20_pullback", CandidateStage.TRIGGERED, "80", "IT"),
        )
        summary = summarize_candidates(rows, generated_at=NOW, data_mode="fixture")
        self.assertEqual(summary["records"], 3)
        self.assertEqual(summary["triggered"], 2)
        self.assertEqual(summary["forming"], 1)
        self.assertEqual(summary["average_score"], "80.00")
        self.assertEqual(sum(summary["by_setup"].values()), summary["eligible"])

    def test_setup_catalog_exposes_versions_and_stage_counts(self):
        rows = (
            _record("AAA", "bullish_flag", CandidateStage.TRIGGERED, "90", "Banks"),
            _record("BBB", "bullish_flag", CandidateStage.FORMING, "70", "Banks"),
        )
        catalog = setup_catalog(rows)
        self.assertEqual(catalog[0]["count"], 2)
        self.assertEqual(catalog[0]["triggered"], 1)
        self.assertEqual(catalog[0]["rule_versions"], ["test-v1"])

    def test_legacy_scanner_names_are_resolved_at_the_presentation_boundary(self):
        rows = (_record("AAA", "banana_ipo_base", CandidateStage.TRIGGERED, "90", "Banks"),)
        summary = summarize_candidates(rows, generated_at=NOW, data_mode="fixture")
        catalog = setup_catalog(rows)
        self.assertEqual(summary["by_setup"], {"new_listing_base": 1})
        self.assertEqual(catalog[0]["setup"], "new_listing_base")
        self.assertEqual(catalog[0]["rule_versions"], ["governed_historic_cohort"])


if __name__ == "__main__":
    unittest.main()
