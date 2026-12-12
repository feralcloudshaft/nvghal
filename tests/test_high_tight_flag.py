# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from ktr_dashboard.contracts import CandidateStage, Horizon
from ktr_dashboard.flag import build_flag_candidate, evaluate_high_tight_flag
from ktr_dashboard.market import Candle
from ktr_dashboard.scanner_engine import ScannerRegistry


START = datetime(2025, 1, 1, tzinfo=timezone.utc)


def candle(day: int, close: Decimal, volume: str = "1000000", spread: Decimal = Decimal("1")) -> Candle:
    return Candle(
        START + timedelta(days=day),
        close - Decimal("0.25"),
        close + spread,
        close - spread,
        close,
        Decimal(volume),
    )


def high_tight_rows(*, trigger: bool = True, advance_start: Decimal = Decimal("100")) -> list[Candle]:
    rows = [candle(day, Decimal("80") + Decimal(day) * Decimal("0.08")) for day in range(192)]
    rows.extend(candle(192 + day, advance_start + Decimal(day) * Decimal("2.5"), "1800000", Decimal("1.5")) for day in range(40))
    rows.extend(candle(232 + day, Decimal("192") + Decimal(day % 3) * Decimal("1.2"), "700000", Decimal("0.6")) for day in range(20))
    rows.append(candle(252, Decimal("198") if trigger else Decimal("194"), "1900000" if trigger else "700000", Decimal("0.8")))
    return rows


class HighTightFlagTests(unittest.TestCase):
    def test_triggered_high_tight_flag_builds_a_distinct_candidate(self):
        rows = high_tight_rows()
        assessment = evaluate_high_tight_flag(rows)
        self.assertEqual(assessment.stage, CandidateStage.TRIGGERED, assessment.reasons)
        candidate = build_flag_candidate(
            symbol="HTFTEST",
            segment="cash",
            horizon=Horizon.SWING,
            data_timestamp=rows[-1].timestamp,
            captured_at=rows[-1].timestamp,
            assessment=assessment,
        )
        self.assertEqual(candidate.setup, "high_tight_flag")
        self.assertEqual(candidate.rule_version, "high-tight-flag-v1")
        self.assertEqual(candidate.evidence["rule_version"], "high-tight-flag-v1")

    def test_insufficient_history_is_explicit(self):
        assessment = evaluate_high_tight_flag(high_tight_rows()[-100:])
        self.assertIsNone(assessment.stage)
        self.assertIn("insufficient_completed_bars_for_52week_high", assessment.reasons)

    def test_registry_exposes_high_tight_flag(self):
        self.assertIn("high_tight_flag", ScannerRegistry.default().scanner_ids)


if __name__ == "__main__":
    unittest.main()
