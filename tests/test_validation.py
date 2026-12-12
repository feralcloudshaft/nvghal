# free signals: https://194-242-56-10.sslip.io/m/gh
import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from ktr_dashboard.contracts import Candidate, CandidateStage, Horizon
from ktr_dashboard.market import Candle
from ktr_dashboard.validation import (
    ExitReason,
    TradeOutcome,
    make_walk_forward_windows,
    replay_long_trade,
    summarize_outcomes,
)


STAMP = datetime(2026, 8, 14, tzinfo=timezone.utc)


def candidate() -> Candidate:
    return Candidate(
        symbol="TEST",
        exchange="NSE",
        segment="cash",
        horizon=Horizon.SWING,
        setup="bullish_flag",
        stage=CandidateStage.TRIGGERED,
        rule_version="v1",
        data_timestamp=STAMP,
        captured_at=STAMP,
        entry=Decimal("100"),
        invalidation=Decimal("95"),
        target=Decimal("115"),
        score=Decimal("85"),
        evidence={"pivot": "100"},
    )


def candle(day: int, open_: str, high: str, low: str, close: str) -> Candle:
    return Candle(STAMP + timedelta(days=day), Decimal(open_), Decimal(high), Decimal(low), Decimal(close), Decimal("1000000"))


class ReplayTests(unittest.TestCase):
    def test_target_replay_uses_next_bar_and_costs(self):
        outcome = replay_long_trade(candidate(), (candle(1, "101", "116", "100", "115"),))
        self.assertEqual(outcome.exit_reason, ExitReason.TARGET)
        self.assertGreater(outcome.gross_r, outcome.net_r)
        self.assertEqual(outcome.holding_bars, 1)

    def test_same_bar_stop_and_target_resolves_to_stop(self):
        outcome = replay_long_trade(candidate(), (candle(1, "101", "116", "94", "110"),))
        self.assertEqual(outcome.exit_reason, ExitReason.STOP)

    def test_rejects_signal_bar_as_future_data(self):
        with self.assertRaises(ValueError):
            replay_long_trade(candidate(), (candle(0, "101", "102", "100", "101"),))


class ValidationReportTests(unittest.TestCase):
    def test_event_study_reports_expectancy_and_drawdown(self):
        base = dict(
            symbol="TEST",
            setup="flag",
            rule_version="v1",
            entry_timestamp=STAMP,
            exit_timestamp=STAMP + timedelta(days=1),
            entry_price=Decimal("100"),
            exit_price=Decimal("100"),
            exit_reason=ExitReason.TIME,
            gross_r=Decimal("0"),
            mfe_r=Decimal("2"),
            mae_r=Decimal("-0.5"),
            holding_bars=1,
        )
        report = summarize_outcomes(
            (
                TradeOutcome(net_r=Decimal("2"), **base),
                TradeOutcome(net_r=Decimal("-1"), **base),
                TradeOutcome(net_r=Decimal("1"), **base),
            )
        )
        self.assertEqual(report.trades, 3)
        self.assertEqual(report.profit_factor, Decimal("3.0000"))
        self.assertEqual(report.maximum_drawdown_r, Decimal("1.0000"))

    def test_walk_forward_produces_four_non_lookahead_windows(self):
        windows = make_walk_forward_windows(100, 40, 15, step=15)
        self.assertEqual(len(windows), 4)
        self.assertTrue(all(window.train_end == window.test_start for window in windows))
        self.assertTrue(all(window.test_end <= 100 for window in windows))


if __name__ == "__main__":
    unittest.main()
