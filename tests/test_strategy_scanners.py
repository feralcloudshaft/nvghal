import unittest
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from ktr_dashboard.contracts import CandidateStage
from ktr_dashboard.market import Candle
from ktr_dashboard.strategy_scanners import (
    evaluate_ktr_intraday_relative_volume,
    evaluate_opening_range_momentum,
    evaluate_overnight_momentum,
    evaluate_ktr_overnight_momentum_pro,
    evaluate_ktr_oversold_reversal,
)


START = datetime(2026, 1, 1, tzinfo=timezone.utc)


def candle(day: int, close: str = "100", volume: str = "1000000") -> Candle:
    price = Decimal(close)
    return Candle(
        START + timedelta(days=day),
        price - Decimal("0.25"),
        price + Decimal("1"),
        price - Decimal("1"),
        price,
        Decimal(volume),
    )


class ReplacementScannerTests(unittest.TestCase):
    def test_opening_range_momentum_requires_explicit_model_gate_and_composite_score(self):
        rows = tuple(candle(index, "100") for index in range(6))
        metrics = {
            "vix": "15", "nifty_open_change_pct": "0", "avg_traded_value_cr": "100",
            "gap_pct": "1", "day_move_pct": "3", "rsi14": "60", "adx14": "35",
            "prior_day_volume_ratio": "2", "intraday_rvol": "3", "ema20_above_ema50": True,
            "macd_bullish": True, "relative_strength_nifty_positive": True,
            "relative_strength_sector_positive": True, "model_selection_passed": True,
            "orb_quality_score": "20", "volume_surge_score": "18", "vwap_strength_score": "15",
            "dual_rs_score": "10", "daily_trend_score": "5", "fo_oi_score": "2",
            "candle_structure_score": "3", "entry": "101", "invalidation": "99",
            "scan_minute_ist": "570", "opening_range_breakout": True,
        }
        result = evaluate_opening_range_momentum(rows, metrics)
        self.assertEqual(result.stage, CandidateStage.TRIGGERED)
        rejected = evaluate_opening_range_momentum(rows, {**metrics, "model_selection_passed": False})
        self.assertIn("model_selection_passed_failed", rejected.reasons)

    def test_gainer_is_explicit_when_model_artifact_is_unavailable(self):
        rows = tuple(candle(index, "100") for index in range(6))
        metrics = {
            "avg_traded_value_cr": "100", "gap_pct": "5", "rsi14": "60", "adx14": "30",
            "intraday_rvol": "3", "ema20_above_ema50": True, "macd_bullish": True,
            "relative_strength_nifty_positive": True, "nifty_above_ema20": True,
            "circuit_guard_passed": True, "surveillance_eligible": True,
            "scan_minute_ist": "560", "top20_gainer_member": True,
            "entry": "101", "invalidation": "99",
        }
        result = evaluate_ktr_intraday_relative_volume(rows, metrics)
        self.assertEqual(result.stage, CandidateStage.TRIGGERED)
        self.assertEqual(result.evidence["ranking_mode"], "transparent_fallback_no_model_artifact")

    def test_btst_uses_completed_bar_gates(self):
        rows = tuple(candle(index, "100") for index in range(60))
        metrics = {
            "avg_traded_value_cr": "100", "rsi14": "60", "relative_strength": "5",
            "delivery_pct": "55", "proximity_52week_high_pct": "95",
            "close_in_day_range_pct": "75", "volume_ratio": "2.2",
            "close_above_prior_20day_high": True, "ema20_above_ema50": True,
            "macd_bullish": True, "surveillance_eligible": True, "earnings_clear": True,
            "broad_market_above_ema20": True, "vix": "15", "scan_minute_ist": "850",
            "entry": "101", "invalidation": "98",
        }
        result = evaluate_overnight_momentum(rows, metrics)
        self.assertEqual(result.stage, CandidateStage.TRIGGERED)
        self.assertEqual(result.evidence["execution_mode"], "research_only_no_orders")
        regime_rejected = evaluate_overnight_momentum(rows, {**metrics, "broad_market_above_ema20": False})
        self.assertIn("broad_market_above_ema20_failed", regime_rejected.reasons)

    def test_btst_pro_falling_benchmark_ema_reduces_size_without_rejection(self):
        rows = tuple(candle(index, "100") for index in range(60))
        metrics = {
            "avg_traded_value_cr": "100", "rsi14": "60", "relative_strength": "5",
            "delivery_pct": "55", "proximity_52week_high_pct": "85",
            "close_in_day_range_pct": "60", "volume_ratio": "1.8",
            "close_above_prior_20day_high": True, "ema20_above_ema50": True,
            "macd_bullish": True, "surveillance_eligible": True, "earnings_clear": True,
            "broad_market_above_ema20": True, "broad_market_ema20_rising": False,
            "close_above_prior_20day_high_pct": "0.5", "volume_to_20day_max": "1",
            "atr_pct": "2", "scan_minute_ist": "850", "entry": "101", "invalidation": "98",
        }
        result = evaluate_ktr_overnight_momentum_pro(rows, metrics)
        self.assertEqual(result.stage, CandidateStage.TRIGGERED, result.reasons)
        self.assertEqual(result.evidence["regime_position_size"], "half")

    def test_oversold_reversal_matches_exact_rsi2_sma200_and_stop_rules(self):
        rows = tuple(candle(index, str(100 + index * Decimal("0.5"))) for index in range(220))
        result = evaluate_ktr_oversold_reversal(
            rows,
            {"rsi2": "3", "sma5": "210", "atr14": "1", "avg_traded_value_cr": "100", "surveillance_eligible": True, "earnings_clear": True},
        )
        self.assertEqual(result.stage, CandidateStage.TRIGGERED)
        self.assertEqual(result.evidence["target"], "210")
        self.assertLessEqual((Decimal(result.evidence["entry"]) - Decimal(result.evidence["invalidation"])) / Decimal(result.evidence["entry"]), Decimal("0.10"))


if __name__ == "__main__":
    unittest.main()
