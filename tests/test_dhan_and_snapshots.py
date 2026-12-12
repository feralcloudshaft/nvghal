import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from ktr_dashboard.dhan import (
    DhanDataAccessError,
    DhanInstrument,
    assert_profile_has_data_plan,
    fetch_daily_candles,
    fetch_intraday_candles,
    normalize_security_master_rows,
    normalize_historical_response,
)
from ktr_dashboard.snapshots import SnapshotStore


SUCCESS_RESPONSE = {
    "status": "success",
    "data": {
        "timestamp": [1704067200, 1704153600],
        "open": [100, 101],
        "high": [102, 103],
        "low": [99, 100],
        "close": [101, 102],
        "volume": [1000, 2000],
    },
}


class FakeDhanClient:
    def __init__(self):
        self.called_with = None

    def historical_daily_data(self, **kwargs):
        self.called_with = kwargs
        return SUCCESS_RESPONSE


class DhanAdapterTests(unittest.TestCase):
    def test_security_master_normalizes_nse_cash_and_fno_only(self):
        records = normalize_security_master_rows(
            [
                {"SEM_SMST_SECURITY_ID": "2885", "SEM_EXM_EXCH_ID": "NSE", "SEM_INSTRUMENT_NAME": "EQUITY", "SEM_TRADING_SYMBOL": "RELIANCE", "SEM_LOT_UNITS": "1", "SEM_TICK_SIZE": "0.05", "SEM_EXPIRY_DATE": ""},
                {"SEM_SMST_SECURITY_ID": "9001", "SEM_EXM_EXCH_ID": "NSE", "SEM_INSTRUMENT_NAME": "FUTSTK", "SEM_TRADING_SYMBOL": "RELIANCE-AUG", "SEM_LOT_UNITS": "250", "SEM_TICK_SIZE": "0.05", "SEM_EXPIRY_DATE": "2026-08-27"},
                {"SEM_SMST_SECURITY_ID": "1", "SEM_EXM_EXCH_ID": "BSE", "SEM_INSTRUMENT_NAME": "EQUITY", "SEM_TRADING_SYMBOL": "IGNORE", "SEM_LOT_UNITS": "1", "SEM_TICK_SIZE": "0.05"},
            ]
        )
        self.assertEqual(len(records), 2)
        self.assertEqual(records[0].exchange_segment, "NSE_EQ")
        self.assertEqual(records[1].exchange_segment, "NSE_FNO")

    def test_intraday_uses_documented_minute_method_and_intervals(self):
        response = {
            "status": "success",
            "data": {"timestamp": [1700000000], "open": [100], "high": [102], "low": [99], "close": [101], "volume": [1000]},
        }

        class Client:
            def intraday_minute_data(self, **kwargs):
                self.kwargs = kwargs
                return response

        client = Client()
        instrument = DhanInstrument("TEST", "1", "NSE_EQ", "EQUITY")
        candles = fetch_intraday_candles(client, instrument, "2026-08-01 09:15:00", "2026-08-01 15:30:00", interval=15)
        self.assertEqual(len(candles), 1)
        self.assertEqual(client.kwargs["interval"], 15)
        with self.assertRaises(ValueError):
            fetch_intraday_candles(client, instrument, "a", "b", interval=10)
    def test_profile_requires_active_data_plan(self):
        assert_profile_has_data_plan({"data": {"tokenValidity": True, "dataPlan": True}})
        with self.assertRaises(DhanDataAccessError):
            assert_profile_has_data_plan({"data": {"tokenValidity": True, "dataPlan": False}})

    def test_normalizes_epoch_arrays_to_ist_candles(self):
        candles = normalize_historical_response(SUCCESS_RESPONSE)
        self.assertEqual(len(candles), 2)
        self.assertEqual(candles[0].timestamp.utcoffset().total_seconds(), 19800)
        self.assertEqual(str(candles[1].close), "102")

    def test_fetches_only_historical_daily_data(self):
        client = FakeDhanClient()
        instrument = DhanInstrument("TEST", "123", "NSE_EQ", "EQUITY")
        candles = fetch_daily_candles(client, instrument, "2024-01-01", "2024-01-02")
        self.assertEqual(len(candles), 2)
        self.assertEqual(client.called_with["security_id"], "123")
        self.assertEqual(client.called_with["oi"], False)


class SnapshotStoreTests(unittest.TestCase):
    def test_snapshot_is_content_addressed_and_reused(self):
        candles = normalize_historical_response(SUCCESS_RESPONSE)
        captured = datetime(2026, 8, 14, 10, 0, tzinfo=timezone.utc)
        with tempfile.TemporaryDirectory() as directory:
            store = SnapshotStore(Path(directory))
            first = store.save_candles(source="dhan", symbol="TEST", captured_at=captured, candles=candles)
            second = store.save_candles(source="dhan", symbol="TEST", captured_at=captured, candles=candles)
            self.assertEqual(first, second)
            self.assertTrue(first.exists())
            self.assertIn('"source":"dhan"', first.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
