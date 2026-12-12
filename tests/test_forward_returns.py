from __future__ import annotations

from datetime import date
import sys
import unittest


ROOT = __import__("pathlib").Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from compute_chartink_forward_returns import compute_forward_returns  # noqa: E402


class ForwardReturnTests(unittest.TestCase):
    def test_uses_strict_next_session_open_and_reports_mae(self):
        bars = {
            "ALPHA": [
                {"date": date(2026, 1, 1), "open": 100.0, "high": 101.0, "low": 99.0, "close": 100.0, "volume": 1.0},
                {"date": date(2026, 1, 2), "open": 110.0, "high": 120.0, "low": 90.0, "close": 115.0, "volume": 1.0},
                {"date": date(2026, 1, 5), "open": 116.0, "high": 121.0, "low": 112.0, "close": 118.0, "volume": 1.0},
                {"date": date(2026, 1, 6), "open": 119.0, "high": 122.0, "low": 117.0, "close": 120.0, "volume": 1.0},
                {"date": date(2026, 1, 7), "open": 121.0, "high": 123.0, "low": 119.0, "close": 122.0, "volume": 1.0},
                {"date": date(2026, 1, 8), "open": 123.0, "high": 124.0, "low": 120.0, "close": 123.0, "volume": 1.0},
                {"date": date(2026, 1, 9), "open": 124.0, "high": 125.0, "low": 121.0, "close": 124.0, "volume": 1.0},
            ]
        }
        events = [{"scanner_id": "scanner", "timeframe": "Daily", "symbol": "ALPHA", "date": "2026-01-01"}]
        result = compute_forward_returns(events, bars)
        row = next(item for item in result["event_outcomes"] if item["horizon_sessions"] == 5)
        self.assertEqual(row["entry_date"], "2026-01-02")
        self.assertEqual(row["entry_open"], 110.0)
        self.assertAlmostEqual(row["forward_return"], 13 / 110)
        self.assertAlmostEqual(row["mae"], -20 / 110)
        self.assertFalse(result["method"]["same_day_close_entry"])


if __name__ == "__main__":
    unittest.main()
