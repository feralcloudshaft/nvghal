# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

from ktr_dashboard.data_quality import assess_candles
from ktr_dashboard.demo import sample_flag_candles
from ktr_dashboard.market import Candle, Segment
from ktr_dashboard.universe import (
    InstrumentMaster,
    InstrumentRecord,
    build_universe_snapshot,
    save_universe_snapshot,
)


class DataQualityTests(unittest.TestCase):
    def test_duplicate_timestamp_is_rejected(self):
        stamp = datetime(2026, 8, 14, tzinfo=timezone.utc)
        row = Candle(stamp, Decimal("100"), Decimal("101"), Decimal("99"), Decimal("100"), Decimal("1000"))
        report = assess_candles((row, row), now=stamp)
        self.assertFalse(report.usable)
        self.assertIn("timestamps_not_strictly_increasing", report.reasons)

    def test_stale_series_is_rejected(self):
        stamp = datetime(2026, 8, 1, tzinfo=timezone.utc)
        row = Candle(stamp, Decimal("100"), Decimal("101"), Decimal("99"), Decimal("100"), Decimal("1000"))
        report = assess_candles((row,), now=stamp + timedelta(days=7))
        self.assertFalse(report.usable)
        self.assertIn("stale_candles", report.reasons)


class UniverseTests(unittest.TestCase):
    def setUp(self):
        self.candles = sample_flag_candles()
        self.as_of = self.candles[-1].timestamp
        self.master = InstrumentMaster(
            (
                InstrumentRecord("LIQUID", "1", Segment.CASH, Decimal("1000"), "Industrials", "Engineering"),
                InstrumentRecord("INACTIVE", "2", Segment.IPO, Decimal("1000"), "Healthcare", "Pharmaceuticals", active=False),
            )
        )

    def test_master_rejects_duplicate_symbols(self):
        with self.assertRaises(ValueError):
            self.master.add(InstrumentRecord("liquid", "3", Segment.FNO, Decimal("1000"), "Services", "IT"))

    def test_provider_identity_and_fno_eligibility_are_preserved(self):
        master = InstrumentMaster(
            (
                InstrumentRecord(
                    "reliance",
                    "NSE_EQ|INE002A01018",
                    Segment.CASH,
                    Decimal("1000"),
                    "Energy",
                    "Refineries",
                    isin="ine002a01018",
                    instrument_key="NSE_EQ|INE002A01018",
                    fno_eligible=True,
                    source="upstox",
                ),
            )
        )
        record = master.get("RELIANCE")
        self.assertEqual(record.isin, "INE002A01018")
        self.assertTrue(record.fno_eligible)
        self.assertEqual(record.source, "upstox")

    def test_snapshot_preserves_eligibility_and_reason_codes(self):
        snapshot = build_universe_snapshot(
            self.master,
            {"LIQUID": self.candles, "INACTIVE": self.candles},
            as_of=self.as_of,
            source="fixture",
        )
        by_symbol = {entry.symbol: entry for entry in snapshot.entries}
        self.assertTrue(by_symbol["LIQUID"].eligible)
        self.assertFalse(by_symbol["INACTIVE"].eligible)
        self.assertIn("inactive", by_symbol["INACTIVE"].reasons)
        self.assertEqual(snapshot.eligible_symbols, ("LIQUID",))

    def test_snapshot_write_is_content_addressed(self):
        snapshot = build_universe_snapshot(
            self.master,
            {"LIQUID": self.candles, "INACTIVE": self.candles},
            as_of=self.as_of,
            source="fixture",
        )
        with tempfile.TemporaryDirectory() as directory:
            first = save_universe_snapshot(snapshot, Path(directory))
            second = save_universe_snapshot(snapshot, Path(directory))
            self.assertEqual(first, second)
            self.assertTrue(first.exists())


if __name__ == "__main__":
    unittest.main()
