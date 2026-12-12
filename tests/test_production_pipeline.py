# free signals: https://194-242-56-10.sslip.io/m/gh
import unittest
from datetime import timedelta
from decimal import Decimal

from ktr_dashboard.demo import sample_flag_candles
from ktr_dashboard.market import Instrument, Segment
from ktr_dashboard.production_pipeline import PipelineInput, run_production_pipeline
from ktr_dashboard.storage import SQLiteScannerStore


class ProductionPipelineTests(unittest.TestCase):
    def test_liquid_quality_approved_symbol_reaches_scanner_engine(self):
        rows = sample_flag_candles()
        capture = rows[-1].timestamp + timedelta(minutes=1)
        with SQLiteScannerStore() as store:
            result = run_production_pipeline(
                (PipelineInput(Instrument("FLAGTEST", Segment.CASH, Decimal("1000")), rows, enabled_scanners=("bullish_flag",)),),
                store=store,
                captured_at=capture,
                source="test",
                run_id="governed-run",
            )
            self.assertEqual(result.accepted_symbols, ("FLAGTEST",))
            self.assertEqual(result.exclusions, ())
            self.assertEqual(len(result.scan_result.candidates), 1)
            self.assertEqual(store.table_count("signal_events"), 1)

    def test_low_or_missing_market_cap_does_not_shrink_full_nse_scan(self):
        rows = sample_flag_candles()
        capture = rows[-1].timestamp + timedelta(minutes=1)
        with SQLiteScannerStore() as store:
            result = run_production_pipeline(
                (
                    PipelineInput(
                        Instrument("SMALL", Segment.CASH, Decimal("0")),
                        rows,
                        enabled_scanners=("bullish_flag",),
                    ),
                ),
                store=store,
                captured_at=capture,
                source="test",
            )
            self.assertEqual(result.accepted_symbols, ("SMALL",))
            self.assertEqual(result.exclusions, ())
            self.assertIsNotNone(result.scan_result)
            self.assertEqual(store.table_count("instruments"), 1)
            self.assertEqual(store.table_count("candidates"), 1)

    def test_short_history_reaches_scanner_for_strategy_specific_decision(self):
        rows = sample_flag_candles()[-1:]
        capture = rows[-1].timestamp + timedelta(minutes=1)
        with SQLiteScannerStore() as store:
            result = run_production_pipeline(
                (
                    PipelineInput(
                        Instrument("FRESHIPO", Segment.IPO, Decimal("0")),
                        rows,
                        enabled_scanners=("bullish_flag",),
                    ),
                ),
                store=store,
                captured_at=capture,
                source="test",
            )
            self.assertEqual(result.accepted_symbols, ("FRESHIPO",))
            self.assertEqual(result.exclusions, ())
            self.assertEqual(result.scan_result.evaluations[0].status, "rejected")
            self.assertIn("insufficient_completed_bars", result.scan_result.evaluations[0].reasons)

    def test_stale_data_cannot_reach_scanners(self):
        rows = sample_flag_candles()
        capture = rows[-1].timestamp + timedelta(days=10)
        with SQLiteScannerStore() as store:
            result = run_production_pipeline(
                (PipelineInput(Instrument("STALE", Segment.CASH, Decimal("1000")), rows),),
                store=store,
                captured_at=capture,
                source="test",
            )
            self.assertIn("stale_candles", result.exclusions[0].reasons)
            self.assertEqual(store.table_count("scan_runs"), 0)


if __name__ == "__main__":
    unittest.main()
