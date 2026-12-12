import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from ktr_dashboard.contracts import CandidateStage, Horizon, SignalEvent
from ktr_dashboard.event_store import InMemoryEventStore
from ktr_dashboard.flag import build_flag_candidate, evaluate_bullish_flag
from ktr_dashboard.market import Candle, Instrument, LiquidityPolicy, Segment, evaluate_liquidity
from ktr_dashboard.regime import BreadthSnapshot, MarketRegime, classify_regime


START = datetime(2026, 1, 1, tzinfo=timezone.utc)


def candle(day: int, close: Decimal, volume: Decimal, spread: Decimal = Decimal("1")) -> Candle:
    return Candle(
        timestamp=START + timedelta(days=day),
        open=close - Decimal("0.25"),
        high=close + spread,
        low=close - spread,
        close=close,
        volume=volume,
    )


def valid_flag_candles(*, trigger: bool = True) -> list[Candle]:
    rows: list[Candle] = []
    for day in range(44):
        rows.append(candle(day, Decimal("100") + Decimal(day) * Decimal("0.30"), Decimal("1000000"), Decimal("2")))
    for day, close in enumerate(("115", "117", "119", "121", "123", "125", "127", "129", "131", "133"), start=44):
        rows.append(candle(day, Decimal(close), Decimal("1000000"), Decimal("2")))
    for day, close in enumerate(("132", "131.5", "132.5", "131.8", "132"), start=54):
        rows.append(candle(day, Decimal(close), Decimal("500000"), Decimal("0.40")))
    if trigger:
        rows.append(candle(59, Decimal("134.5"), Decimal("1600000"), Decimal("1")))
    else:
        rows.append(candle(59, Decimal("132.2"), Decimal("600000"), Decimal("0.40")))
    return rows


class LiquidityTests(unittest.TestCase):
    def test_liquid_instrument_is_eligible(self):
        instrument = Instrument("LIQUID", Segment.CASH, Decimal("1000"))
        decision = evaluate_liquidity(instrument, valid_flag_candles())
        self.assertTrue(decision.eligible)
        self.assertGreaterEqual(decision.average_traded_value_cr, Decimal("5"))

    def test_illiquid_stock_is_rejected_by_traded_value_not_size_or_price(self):
        rows = [candle(day, Decimal("10"), Decimal("100")) for day in range(60)]
        instrument = Instrument("SMALL", Segment.CASH, Decimal("100"))
        decision = evaluate_liquidity(instrument, rows)
        self.assertFalse(decision.eligible)
        self.assertNotIn("market_cap_below_floor", decision.reasons)
        self.assertNotIn("price_below_floor", decision.reasons)
        self.assertIn("traded_value_below_floor", decision.reasons)

    def test_small_low_priced_or_missing_cap_stock_is_eligible_when_liquid(self):
        rows = [candle(day, Decimal("10"), Decimal("10000000")) for day in range(20)]
        instrument = Instrument("BROADNSE", Segment.CASH, Decimal("0"))
        decision = evaluate_liquidity(instrument, rows)
        self.assertTrue(decision.eligible)
        self.assertEqual(decision.reasons, ())

    def test_liquidity_uses_latest_twenty_completed_sessions(self):
        old_illiquid = [candle(day, Decimal("100"), Decimal("100")) for day in range(40)]
        recent_liquid = [
            candle(day, Decimal("100"), Decimal("1000000")) for day in range(40, 60)
        ]
        decision = evaluate_liquidity(
            Instrument("RECENTLYLIQUID", Segment.CASH, Decimal("0")),
            old_illiquid + recent_liquid,
        )
        self.assertTrue(decision.eligible)
        self.assertEqual(decision.average_traded_value_cr, Decimal("10"))

    def test_market_cap_and_price_gates_remain_explicit_opt_in_controls(self):
        rows = [candle(day, Decimal("10"), Decimal("10000000")) for day in range(20)]
        policy = LiquidityPolicy(
            min_price=Decimal("20"),
            min_market_cap_cr=Decimal("500"),
        )
        decision = evaluate_liquidity(
            Instrument("SPECIALPOLICY", Segment.CASH, Decimal("100")), rows, policy
        )
        self.assertIn("market_cap_below_floor", decision.reasons)
        self.assertIn("price_below_floor", decision.reasons)


class RegimeTests(unittest.TestCase):
    def test_uptrend_with_broad_participation_is_risk_on(self):
        closes = [Decimal("100") + Decimal(day) for day in range(60)]
        snapshot = classify_regime(closes, BreadthSnapshot(75, 20, 5))
        self.assertEqual(snapshot.state, MarketRegime.RISK_ON)

    def test_downtrend_with_weak_breadth_is_risk_off(self):
        closes = [Decimal("200") - Decimal(day) for day in range(60)]
        snapshot = classify_regime(closes, BreadthSnapshot(20, 75, 5))
        self.assertEqual(snapshot.state, MarketRegime.RISK_OFF)


class FlagPipelineTests(unittest.TestCase):
    def test_triggered_flag_generates_explainable_candidate(self):
        rows = valid_flag_candles(trigger=True)
        assessment = evaluate_bullish_flag(rows)
        self.assertEqual(assessment.stage, CandidateStage.TRIGGERED)
        candidate = build_flag_candidate(
            symbol="FLAGTEST",
            segment="cash",
            horizon=Horizon.SWING,
            data_timestamp=rows[-1].timestamp,
            captured_at=rows[-1].timestamp,
            assessment=assessment,
        )
        self.assertEqual(candidate.stage, CandidateStage.TRIGGERED)
        self.assertGreater(candidate.risk_reward, Decimal("2"))
        self.assertIn("pivot", candidate.evidence)

    def test_forming_flag_waits_for_trigger(self):
        assessment = evaluate_bullish_flag(valid_flag_candles(trigger=False))
        self.assertEqual(assessment.stage, CandidateStage.FORMING)
        self.assertIn("structure_complete_waiting_for_trigger", assessment.reasons)

    def test_forming_structure_does_not_use_confirmation_bar_for_ema_alignment(self):
        rows = valid_flag_candles(trigger=False)
        first = evaluate_bullish_flag(rows)
        confirmation = rows[-1]
        changed_confirmation = type(confirmation)(
            timestamp=confirmation.timestamp,
            open=Decimal("59.75"),
            high=Decimal("61"),
            low=Decimal("59"),
            close=Decimal("60"),
            volume=confirmation.volume,
        )
        second = evaluate_bullish_flag(rows[:-1] + [changed_confirmation])
        self.assertEqual(first.stage, CandidateStage.FORMING)
        self.assertEqual(second.stage, CandidateStage.FORMING)
        self.assertEqual(first.evidence["ema20"], second.evidence["ema20"])
        self.assertEqual(
            first.evidence["forming_through_timestamp"],
            rows[-2].timestamp.isoformat(),
        )

    def test_event_ledger_is_idempotent(self):
        rows = valid_flag_candles()
        event = SignalEvent(
            symbol="FLAGTEST",
            setup="bullish_flag",
            rule_version="bullish-flag-v1",
            horizon=Horizon.SWING,
            stage=CandidateStage.TRIGGERED,
            trigger_timestamp=rows[-1].timestamp,
            source="chartink",
        )
        ledger = InMemoryEventStore()
        self.assertTrue(ledger.record(event))
        self.assertFalse(ledger.record(event))
        self.assertEqual(ledger.count, 1)


if __name__ == "__main__":
    unittest.main()
