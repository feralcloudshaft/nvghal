# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from ktr_dashboard.contracts import CandidateStage, Horizon
from ktr_dashboard.ma_undercut import build_ema20_undercut_candidate, evaluate_ema20_undercut
from ktr_dashboard.market import Candle


START = datetime(2026, 1, 1, tzinfo=timezone.utc)


def _candle(day: int, close: str, volume: str = "1000000", spread: str = "1") -> Candle:
    price = Decimal(close)
    size = Decimal(spread)
    return Candle(START + timedelta(days=day), price - min(Decimal("0.25"), size), price + size, price - size, price, Decimal(volume))


def undercut_candles(*, trigger: bool = True, include_undercut: bool = True) -> list[Candle]:
    rows = [_candle(day, str(Decimal("100") + Decimal(day) * Decimal("0.45"))) for day in range(55)]
    rows.extend(
        [
            _candle(55, "128.5", "1100000"),
            _candle(56, "120.5" if include_undercut else "127", "900000", "1.8"),
            _candle(57, "119.5" if include_undercut else "127.2", "850000", "1.8"),
            _candle(58, "126.4", "700000", "0.8"),
            _candle(59, "126.8", "600000", "0.6"),
            _candle(60, "127.0", "500000", "0.45"),
            _candle(61, "127.2", "400000", "0.35"),
            _candle(62, "128.2" if trigger else "127.1", "1400000" if trigger else "700000", "0.5"),
        ]
    )
    return rows


class MaUndercutTests(unittest.TestCase):
    def test_ema20_undercut_reclaim_breakout_creates_candidate(self):
        rows = undercut_candles()
        assessment = evaluate_ema20_undercut(rows)
        self.assertEqual(assessment.stage, CandidateStage.TRIGGERED, assessment.reasons)
        candidate = build_ema20_undercut_candidate(
            symbol="UNDERCUT",
            segment="cash",
            horizon=Horizon.SWING,
            data_timestamp=rows[-1].timestamp,
            captured_at=rows[-1].timestamp,
            assessment=assessment,
        )
        self.assertEqual(candidate.setup, "ema20_undercut_reclaim_tight_range")
        self.assertEqual(candidate.entry, Decimal(assessment.evidence["pivot"]))
        self.assertGreater(candidate.risk_reward, Decimal("2"))

    def test_valid_structure_can_be_forming(self):
        assessment = evaluate_ema20_undercut(undercut_candles(trigger=False))
        self.assertEqual(assessment.stage, CandidateStage.FORMING, assessment.reasons)

    def test_rejects_chart_without_actual_ema20_undercut(self):
        assessment = evaluate_ema20_undercut(undercut_candles(include_undercut=False))
        self.assertIsNone(assessment.stage)
        self.assertIn("no_recent_ema20_undercut", assessment.reasons)


if __name__ == "__main__":
    unittest.main()
