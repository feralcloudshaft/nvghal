"""
Unit and Integration Test Suite: Autonomous Market Time Analysis & Premarket Auto-Catchup Engine
Audits:
1. Market session classification (Early morning, Premarket 09:00-09:15, Live market 09:15-15:30, Post-market, Holidays).
2. WatchlistManager S&R freshness detection and dynamic reload.
3. Autonomous Premarket Catchup execution when launched mid-session.
4. FastAPI /api/status payload verification (marketSession, premarket metadata).
5. FastAPI POST /api/premarket/run-now manual force-trigger endpoint.
"""

import sys
import unittest
from pathlib import Path
from datetime import datetime, timezone, timedelta
from unittest.mock import patch, MagicMock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.gamma_blast.dashboard_server import (
    app,
    is_trading_day,
    get_market_session,
    ensure_premarket_zones_fresh,
    state,
    watchlist_manager,
    IST,
)
from fastapi.testclient import TestClient

client = TestClient(app)

class TestAutonomousMarketClock(unittest.TestCase):

    def test_market_session_classification_hours(self):
        """Audits clock classification across all standard intraday market regimes."""
        # 1. Early morning 08:30 IST on a Wednesday (2026-09-23)
        dt_early = datetime(2026, 9, 23, 8, 30, 0, tzinfo=IST)
        self.assertEqual(get_market_session(dt_early), "EARLY_MORNING_STANDBY")

        # 2. Premarket call auction 09:05 IST on a Wednesday
        dt_pre = datetime(2026, 9, 23, 9, 5, 0, tzinfo=IST)
        self.assertEqual(get_market_session(dt_pre), "PRE_MARKET")

        # 3. Live market hours 10:15 IST on a Wednesday
        dt_live = datetime(2026, 9, 23, 10, 15, 0, tzinfo=IST)
        self.assertEqual(get_market_session(dt_live), "LIVE_MARKET")

        # 4. Live market close boundary 15:29 IST on a Wednesday
        dt_live_end = datetime(2026, 9, 23, 15, 29, 0, tzinfo=IST)
        self.assertEqual(get_market_session(dt_live_end), "LIVE_MARKET")

        # 5. Post market 15:35 IST on a Wednesday
        dt_post = datetime(2026, 9, 23, 15, 35, 0, tzinfo=IST)
        self.assertEqual(get_market_session(dt_post), "POST_MARKET_STANDBY")

        # 6. Weekend Saturday 11:00 IST (2026-09-26)
        dt_sat = datetime(2026, 9, 26, 11, 0, 0, tzinfo=IST)
        self.assertFalse(is_trading_day(dt_sat))
        self.assertEqual(get_market_session(dt_sat), "WEEKEND_OR_HOLIDAY_STANDBY")

        # 7. NSE 2026 Holiday (Republic Day: 2026-01-26)
        dt_hol = datetime(2026, 1, 26, 10, 0, 0, tzinfo=IST)
        self.assertFalse(is_trading_day(dt_hol))
        self.assertEqual(get_market_session(dt_hol), "WEEKEND_OR_HOLIDAY_STANDBY")

    def test_watchlist_manager_sr_methods(self):
        """Audits WatchlistManager reload, metadata, and freshness methods."""
        meta = watchlist_manager.get_sr_metadata()
        self.assertIsInstance(meta, dict)
        self.assertIn("total_universe", meta)

        # is_sr_data_today check
        today_str = datetime.now(IST).strftime("%Y-%m-%d")
        # Should be a boolean
        res = watchlist_manager.is_sr_data_today(today_str)
        self.assertIsInstance(res, bool)

        # Force reload
        reloaded = watchlist_manager.reload_sr_data_from_disk(force=True)
        self.assertTrue(reloaded)
        self.assertGreater(len(watchlist_manager.lot_map), 100)

    @patch("src.gamma_blast.dashboard_server.compute_daily_sr_all_stocks")
    def test_ensure_premarket_zones_fresh_auto_catchup(self, mock_compute):
        """Audits that missing/stale S&R zones trigger automatic background calculation."""
        mock_compute.return_value = {
            "metadata": {"processed_stocks": 216},
            "elapsed_seconds": 5.4,
            "resistance_directory": {},
            "support_directory": {}
        }

        # Simulate state being uninitialized or stale
        state["is_premarket_fresh"] = False
        state["premarket_date"] = "2020-01-01"

        import asyncio
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            success = loop.run_until_complete(ensure_premarket_zones_fresh(force=True))
            self.assertTrue(success)
            self.assertTrue(state["is_premarket_fresh"])
            self.assertEqual(state["premarket_source"], "AUTO_CATCHUP")
            self.assertEqual(state["premarket_status"], "READY")
            mock_compute.assert_called_once()
        finally:
            loop.close()

    def test_api_status_contains_market_session_and_premarket(self):
        """Audits that /api/status returns market session and premarket metadata."""
        resp = client.get("/api/status")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()

        self.assertIn("marketSession", data)
        self.assertIn("premarket", data)
        self.assertIn("status", data["premarket"])
        self.assertIn("isFresh", data["premarket"])
        self.assertIn("source", data["premarket"])

    @patch("src.gamma_blast.dashboard_server.ensure_premarket_zones_fresh")
    def test_api_premarket_run_now_endpoint(self, mock_ensure):
        """Audits POST /api/premarket/run-now on-demand trigger."""
        import asyncio
        async def mock_coro(force=False):
            state["premarket_status"] = "READY"
            state["premarket_date"] = "2026-09-24"
            state["premarket_source"] = "MANUAL_UI_TRIGGER"
            return True

        mock_ensure.side_effect = mock_coro

        resp = client.post("/api/premarket/run-now")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data.get("status"), "SUCCESS")
        self.assertEqual(data.get("premarketStatus"), "READY")
        self.assertIn("timestamp", data)

if __name__ == "__main__":
    unittest.main()
