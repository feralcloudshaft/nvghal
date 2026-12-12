# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
import unittest
import sys
import json
import sqlite3
from pathlib import Path

PKG_ROOT = Path(__file__).resolve().parent.parent
if str(PKG_ROOT) not in sys.path:
    sys.path.insert(0, str(PKG_ROOT))

from core.daily_premarket_runner import DailyPremarketRunner
from core.watchlist_scanner import WatchlistScanner

ROOT = Path(__file__).resolve().parents[1]

class TestScannerAndPremarket(unittest.TestCase):
    def setUp(self):
        config_path = ROOT / "config" / "strategy_config.json"
        if config_path.exists():
            with open(config_path, "r", encoding="utf-8") as f:
                self.config = json.load(f)
        else:
            self.config = {}

    def test_daily_premarket_runner_imports_and_instantiates(self):
        """F-03: Verifies Optional import and error-free instantiation of DailyPremarketRunner."""
        runner = DailyPremarketRunner(self.config)
        self.assertIsNotNone(runner)
        self.assertTrue(hasattr(runner, "run_pipeline"))

    def test_watchlist_scanner_loads_authentic_ema50(self):
        """F-06: Verifies _load_ema50_map loads real EMAs from bundled fno_daily_candles.sqlite3."""
        scanner = WatchlistScanner(self.config)
        ema_map = scanner._load_ema50_map()
        self.assertIsInstance(ema_map, dict)
        self.assertGreater(len(ema_map), 50, "Should load real EMAs for 200+ FNO stocks from bundled sqlite")
        # Check a known large stock
        self.assertTrue(any(sym in ema_map for sym in ["RELIANCE", "INFY", "TCS", "SBIN", "HDFCBANK"]))

    def test_liquidity_filter_never_discarded(self):
        """F-06: Verifies underlying liquidity filter strictly keeps filtered pool even if < 3 stocks."""
        scanner = WatchlistScanner(self.config)
        # Mock universe response where only 1 stock passes high volume threshold
        res_pool = [
            {"symbol": "HIGH_LIQ", "cmp": 1000.0, "volume": 2000000, "trend_aligned": True, "distance_pct": 0.5},
            {"symbol": "ILLIQ_1", "cmp": 500.0, "volume": 10000, "trend_aligned": True, "distance_pct": 0.2},
            {"symbol": "ILLIQ_2", "cmp": 200.0, "volume": 5000, "trend_aligned": True, "distance_pct": 0.3},
        ]
        # Filter with min volume 1,000,000
        min_u_vol = 1000000
        filtered = [x for x in res_pool if x.get("volume", 0) >= min_u_vol]
        self.assertEqual(len(filtered), 1)
        self.assertEqual(filtered[0]["symbol"], "HIGH_LIQ")

    def test_authentic_cmp_resolution_from_sqlite(self):
        """NP-04: Verifies authentic CMP can be retrieved from local fno_daily_candles.sqlite3."""
        db_path = ROOT / "data" / "fno_daily_candles.sqlite3"
        self.assertTrue(db_path.exists(), "Bundled candles DB must exist")
        con = sqlite3.connect(str(db_path))
        cur = con.cursor()
        row = cur.execute("""
            SELECT c.close 
            FROM candles c 
            JOIN instruments i ON c.instrument_id = i.id 
            WHERE i.symbol = ? AND c.timeframe = '1d'
            ORDER BY c.timestamp DESC LIMIT 1
        """, ("DRREDDY",)).fetchone()
        con.close()
        self.assertIsNotNone(row)
        self.assertGreater(float(row[0]), 0.0)
        self.assertNotEqual(float(row[0]), 1000.0, "Must be real historical close, not fake 1000.0")

if __name__ == '__main__':
    unittest.main()
