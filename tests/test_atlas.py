from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ktr_dashboard.atlas import AtlasSeries, atlas_widget_registry, build_atlas_snapshot
from ktr_dashboard.market import Candle


def candles(symbol_direction: int, *, days: int = 260, stale: bool = False) -> tuple[Candle, ...]:
    start = datetime(2025, 1, 1, tzinfo=timezone.utc)
    rows: list[Candle] = []
    for index in range(days):
        close = Decimal("100") + Decimal(symbol_direction * index) / Decimal("10")
        volume = Decimal("1000")
        if index == days - 1 and symbol_direction > 0:
            volume = Decimal("2000")
        timestamp = start + timedelta(days=index - int(stale))
        rows.append(
            Candle(
                timestamp=timestamp,
                open=close,
                high=close + Decimal("1"),
                low=close - Decimal("1"),
                close=close,
                volume=volume,
            )
        )
    return tuple(rows)


class AtlasDailyCoreTests(unittest.TestCase):
    def test_full_snapshot_has_explicit_denominators_and_exclusions(self):
        snapshot = build_atlas_snapshot(
            (
                AtlasSeries("UP", candles(1), "Industrials", "Engineering"),
                AtlasSeries("DOWN", candles(-1), "Financials", "Banks"),
                AtlasSeries("ETF", candles(1), instrument_type="etf"),
                AtlasSeries("STALE", candles(1, stale=True), "Industrials", "Engineering"),
            ),
            source_mode="persistent",
            generated_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
        )
        self.assertEqual(snapshot["status"], "ready")
        self.assertEqual(snapshot["universe"]["included"], 2)
        self.assertEqual(snapshot["universe"]["exclusion_counts"]["non_equity_instrument"], 1)
        self.assertEqual(snapshot["universe"]["exclusion_counts"]["stale_before_anchor_date"], 1)
        breadth = snapshot["market_pulse"]["breadth"]
        self.assertEqual(breadth["advancing"], 1)
        self.assertEqual(breadth["declining"], 1)
        self.assertEqual(breadth["denominator"], 2)
        self.assertEqual(breadth["advancing_pct"], 50.0)

        sma20 = next(row for row in snapshot["market_pulse"]["moving_average_breadth"] if row["period"] == 20)
        self.assertEqual(sma20["above"], 1)
        self.assertEqual(sma20["denominator"], 2)
        self.assertEqual(sma20["above_pct"], 50.0)
        high_low = snapshot["market_pulse"]["new_high_low"]
        self.assertEqual(high_low["new_highs"], 1)
        self.assertEqual(high_low["new_lows"], 1)
        self.assertEqual(high_low["net_high_low"], 0)

    def test_partial_newer_refresh_is_truncated_to_latest_modal_session(self):
        snapshot = build_atlas_snapshot(
            (
                AtlasSeries("BASE1", candles(1), "Industrials", "Engineering"),
                AtlasSeries("BASE2", candles(-1), "Financials", "Banks"),
                AtlasSeries("FUTURE", candles(1, stale=-1), "Industrials", "Engineering"),
            ),
            source_mode="persistent",
        )
        self.assertEqual(snapshot["universe"]["included"], 3)
        self.assertEqual(snapshot["universe"]["anchor_coverage"], 2)
        self.assertEqual(
            snapshot["universe"]["alignment_counts"]["after_anchor_partial_refresh_truncated"],
            1,
        )
        self.assertIn("mixed_refresh_vintages_aligned_to_modal_session", snapshot["warnings"])

    def test_zero_historical_volume_does_not_remove_current_breadth(self):
        rows = list(candles(1))
        prior = rows[10]
        rows[10] = Candle(
            timestamp=prior.timestamp,
            open=prior.open,
            high=prior.high,
            low=prior.low,
            close=prior.close,
            volume=Decimal("0"),
        )
        snapshot = build_atlas_snapshot(
            (AtlasSeries("ZEROHIST", tuple(rows), "Industrials", "Engineering"),),
            source_mode="persistent",
        )
        self.assertEqual(snapshot["universe"]["included"], 1)
        self.assertEqual(snapshot["market_pulse"]["breadth"]["denominator"], 1)

    def test_volume_baseline_excludes_current_session(self):
        snapshot = build_atlas_snapshot(
            (AtlasSeries("UP", candles(1), "Industrials", "Engineering"),),
            source_mode="persistent",
        )
        leader = snapshot["market_pulse"]["volume"]["leaders"][0]
        self.assertEqual(leader["symbol"], "UP")
        self.assertEqual(leader["volume_expansion_pct"], 100.0)

    def test_rotation_is_equal_weighted_and_coverage_is_visible(self):
        snapshot = build_atlas_snapshot(
            (
                AtlasSeries("UP", candles(1), "Industrials", "Engineering"),
                AtlasSeries("DOWN", candles(-1), "Industrials", "Engineering"),
            ),
            source_mode="persistent",
        )
        sector = snapshot["rotation"]["sectors"][0]
        self.assertEqual(sector["name"], "Industrials")
        self.assertEqual(sector["constituents"], 2)
        self.assertEqual(sector["breadth_pct"], 50.0)
        self.assertEqual(sector["coverage_1m"], 2)

    def test_insufficient_history_is_unavailable_not_estimated(self):
        snapshot = build_atlas_snapshot(
            (AtlasSeries("SHORT", candles(1, days=10)),),
            source_mode="fixture",
        )
        sma50 = next(row for row in snapshot["market_pulse"]["moving_average_breadth"] if row["period"] == 50)
        self.assertEqual(sma50["denominator"], 0)
        self.assertIsNone(sma50["above_pct"])
        high_low = snapshot["market_pulse"]["new_high_low"]
        self.assertEqual(high_low["denominator"], 0)

    def test_widget_registry_freezes_all_49_without_creating_scanners(self):
        registry = atlas_widget_registry()
        self.assertEqual(len(registry), 49)
        self.assertTrue(all(row["scanner_membership_effect"] == "none" for row in registry))
        self.assertEqual(registry[41]["name"], "RVol Check NIFTYMIDSML400")
        self.assertEqual(registry[41]["status"], "intraday_gate_full_nse_rewire")


if __name__ == "__main__":
    unittest.main()
