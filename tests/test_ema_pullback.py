# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from ktr_dashboard.contracts import CandidateStage, Horizon
from ktr_dashboard.ema_pullback import build_ema_pullback_candidate, evaluate_ema_pullback
from ktr_dashboard.market import Candle


START = datetime(2026, 1, 1, tzinfo=timezone.utc)


def _candle(day: int, close: str, volume: str = "1000000", spread: str = "1") -> Candle:
    price = Decimal(close)
    range_size = Decimal(spread)
    return Candle(
        timestamp=START + timedelta(days=day),
        open=price - min(Decimal("0.25"), range_size),
        high=price + range_size,
        low=price - range_size,
        close=price,
        volume=Decimal(volume),
    )


def ema_pullback_candles(*, trigger: bool = True) -> list[Candle]:
    rows = [_candle(day, str(Decimal("100") + Decimal(day) * Decimal("0.35"))) for day in range(45)]
    impulse = (
        ("116", "1100000"),
        ("118", "1200000"),
        ("120", "1400000"),
        ("123", "1700000"),
        ("126", "2000000"),
        ("129", "1800000"),
        ("132", "1600000"),
        ("134", "1500000"),
    )
    rows.extend(_candle(day, close, volume, "1.5") for day, (close, volume) in enumerate(impulse, 45))
    pullback = (
        ("133", "1200000", "1.5"),
        ("132", "950000", "1.2"),
        ("131", "750000", "1.0"),
        ("130.5", "600000", "0.8"),
        ("130.8", "450000", "0.6"),
        ("131", "300000", "0.2"),
    )
    rows.extend(_candle(day, close, volume, spread) for day, (close, volume, spread) in enumerate(pullback, 53))
    rows.append(_candle(59, "132" if trigger else "131.1", "1500000" if trigger else "800000", "0.5"))
    return rows


class EmaPullbackTests(unittest.TestCase):
    def test_ema10_reclaim_creates_triggered_candidate(self):
        rows = ema_pullback_candles(trigger=True)
        assessment = evaluate_ema_pullback(rows, support_period=10)
        self.assertEqual(assessment.stage, CandidateStage.TRIGGERED)
        candidate = build_ema_pullback_candidate(
            symbol="EMATEST",
            segment="cash",
            horizon=Horizon.SWING,
            data_timestamp=rows[-1].timestamp,
            captured_at=rows[-1].timestamp,
            assessment=assessment,
        )
        self.assertEqual(candidate.setup, "ema10_pullback_tight_candle")
        self.assertEqual(candidate.entry, Decimal(assessment.evidence["pivot"]))
        self.assertEqual(assessment.evidence["tight_candle_volume"], "300000")
        self.assertGreater(candidate.risk_reward, Decimal("2"))

    def test_valid_pullback_waits_when_reclaim_is_not_confirmed(self):
        assessment = evaluate_ema_pullback(ema_pullback_candles(trigger=False), support_period=10)
        self.assertEqual(assessment.stage, CandidateStage.FORMING)
        self.assertIn("pullback_valid_waiting_for_tight_candle_breakout", assessment.reasons)

    def test_rejects_pullback_without_declining_volume(self):
        rows = ema_pullback_candles()
        for index in range(53, 59):
            candle = rows[index]
            rows[index] = Candle(candle.timestamp, candle.open, candle.high, candle.low, candle.close, Decimal("1000000"))
        assessment = evaluate_ema_pullback(rows, support_period=10)
        self.assertIsNone(assessment.stage)
        self.assertIn("pullback_volume_not_declining", assessment.reasons)

    def test_rejects_unknown_support_period(self):
        with self.assertRaises(ValueError):
            evaluate_ema_pullback(ema_pullback_candles(), support_period=50)


if __name__ == "__main__":
    unittest.main()
