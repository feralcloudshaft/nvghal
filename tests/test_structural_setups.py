# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
import unittest
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from ktr_dashboard.contracts import CandidateStage, Horizon
from ktr_dashboard.market import Candle
from ktr_dashboard.structural_setups import (
    SetupAssessment,
    build_structural_candidate,
    evaluate_big_base,
    evaluate_ipo_base,
    evaluate_mean_reversion,
    evaluate_support_bounce,
    evaluate_vcp,
)


START = datetime(2026, 1, 1, tzinfo=timezone.utc)


def c(day: int, close: str | Decimal, volume: str = "1000000", spread: str = "1") -> Candle:
    price, size = Decimal(str(close)), Decimal(spread)
    return Candle(START + timedelta(days=day), price - Decimal("0.25"), price + size, price - size, price, Decimal(volume))


def vcp_rows() -> list[Candle]:
    rows = [c(day, Decimal("100") + Decimal(day) * Decimal("0.50"), spread="1.5") for day in range(53)]
    rows.extend(c(day, close, "1000000", "1.5") for day, close in enumerate(("128", "124", "127", "125") * 3, 53))
    rows.extend(c(day, close, "700000", "0.7") for day, close in enumerate(("127", "125.5", "126.8", "125.8") * 3, 65))
    rows.extend(c(day, close, "400000", "0.4") for day, close in enumerate(("127.2", "126.2") * 6, 77))
    rows.append(c(89, "129", "1600000", "0.8"))
    return rows


def big_base_rows() -> list[Candle]:
    prices = ["130", "125", "118", "110", "100", "95", "100", "110", "120", "125"]
    rows = [c(day, close, "1000000") for day, close in enumerate(prices)]
    rows.extend(c(day, Decimal("120") + Decimal(day % 7), "800000") for day in range(10, 50))
    rows.extend(c(day, "128" if day % 2 else "127", "500000", "0.8") for day in range(50, 60))
    rows.append(c(60, "132", "2000000"))
    return rows


def ipo_rows() -> list[Candle]:
    first = ("100", "105", "110", "118", "125", "120", "115", "112", "114", "116")
    rows = [c(day, close, "1000000") for day, close in enumerate(first)]
    rows.extend(c(day, Decimal("116") + Decimal(day % 8), "700000", "0.8") for day in range(10, 25))
    rows.extend(c(day, close, "400000", "0.5") for day, close in enumerate(("121", "122", "123", "123", "124"), 25))
    rows.append(c(30, "127", "1500000", "0.8"))
    return rows


class StructuralSetupTests(unittest.TestCase):
    def test_setup_families_have_independent_rule_versions(self):
        versions = {
            build_structural_candidate(
                symbol=f"TEST{index}",
                segment="cash",
                horizon=Horizon.SWING,
                data_timestamp=START,
                captured_at=START,
                assessment=SetupAssessment(
                    setup=setup,
                    stage=CandidateStage.FORMING,
                    reasons=("fixture",),
                    evidence={"entry": "100", "invalidation": "95"},
                ),
            ).rule_version
            for index, setup in enumerate(("ema50_vcp", "big_base_60", "ipo_base", "support_bounce", "mean_reversion"))
        }
        self.assertEqual(len(versions), 5)

    def test_vcp_trigger_and_candidate(self):
        rows = vcp_rows()
        assessment = evaluate_vcp(rows)
        self.assertEqual(assessment.stage, CandidateStage.TRIGGERED, assessment.reasons)
        candidate = build_structural_candidate(
            symbol="VCPTEST",
            segment="cash",
            horizon=Horizon.SWING,
            data_timestamp=rows[-1].timestamp,
            captured_at=rows[-1].timestamp,
            assessment=assessment,
        )
        self.assertGreater(candidate.risk_reward, Decimal("2"))

    def test_big_base_breakout(self):
        assessment = evaluate_big_base(big_base_rows(), window=60)
        self.assertEqual(assessment.stage, CandidateStage.TRIGGERED, assessment.reasons)

    def test_ipo_base_checks_listing_age_and_breakout(self):
        rows = ipo_rows()
        assessment = evaluate_ipo_base(rows, listing_date=date(2026, 1, 1), as_of=date(2026, 3, 15))
        self.assertEqual(assessment.stage, CandidateStage.TRIGGERED, assessment.reasons)
        rejected = evaluate_ipo_base(rows, listing_date=date(2024, 1, 1), as_of=date(2026, 3, 15))
        self.assertIsNone(rejected.stage)
        self.assertIn("listing_age_outside_20_to_240_days", rejected.reasons)

    def test_support_bounce(self):
        rows = [c(day, Decimal("100") + Decimal(day) * Decimal("0.50")) for day in range(57)]
        rows.extend((c(57, "128"), c(58, "128.5"), c(59, "130", "1200000")))
        assessment = evaluate_support_bounce(rows, support=Decimal("127"), resistance=Decimal("136"))
        self.assertEqual(assessment.stage, CandidateStage.TRIGGERED, assessment.reasons)

    def test_mean_reversion_reversal(self):
        rows = [c(day, Decimal("100") + Decimal(day) * Decimal("0.50")) for day in range(45)]
        declines = ("121", "120", "119", "118", "117", "116", "115", "113", "111", "109", "108", "107", "106", "105")
        rows.extend(c(day, close) for day, close in enumerate(declines, 45))
        rows.append(c(59, "106", "1200000"))
        assessment = evaluate_mean_reversion(rows)
        self.assertEqual(assessment.stage, CandidateStage.TRIGGERED, assessment.reasons)


if __name__ == "__main__":
    unittest.main()
