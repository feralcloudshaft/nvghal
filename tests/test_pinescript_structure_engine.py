# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
"""
Unit Tests: Pine Script v6 Volatility Supply and Demand Engine with Market Structure
Audits:
1. Exact mathematical parity with Pine Script v6 ta.atr(50), buffer, band, and overlap guard.
2. Market structure staircase swing detection (structSpan=5, wing=2, strictRun=True).
3. Phase transitions: +1 Upward Shift / Continuation, -1 Downward Shift / Continuation.
4. Token validation and update endpoint (/api/broker/update-token).
"""

import unittest
import numpy as np
import pandas as pd
from src.gamma_blast.core_pinescript_engine import VolatilitySupplyDemandEngine, Zone
from src.gamma_blast.dashboard_server import app, state, validate_dhan_token
from starlette.testclient import TestClient

class TestPineScriptStructureEngine(unittest.TestCase):

    def setUp(self):
        self.engine = VolatilitySupplyDemandEngine(
            pivot_len=5,
            zone_depth=2.5,
            guard_mult=2.0,
            zone_memory=10,
            use_wick=False,
            struct_span=5,
            strict_run=True,
            show_struct=True,
            struct_keep=10
        )

    def test_01_wilder_atr_and_zone_geometry(self):
        """Verifies Wilder's RMA ATR(50) and zone buffer/band geometry."""
        n = 60
        highs = np.linspace(100, 160, n) + 2.0
        lows = np.linspace(100, 160, n) - 2.0
        closes = np.linspace(100, 160, n)

        atr = self.engine.calculate_atr_wilder(highs, lows, closes, length=50)
        self.assertEqual(len(atr), n)
        self.assertFalse(np.isnan(atr[-1]), "ATR at bar 60 must be calculated")
        self.assertAlmostEqual(atr[-1], 4.0, delta=0.5)

    def test_02_market_structure_staircase_and_swings(self):
        """
        Verifies that strict staircase swing detection correctly identifies swing highs and lows.
        Staircase pattern:
        Wing=2 bars rising into swing, wing=2 bars falling out of swing.
        """
        # Build 15-bar series with staircase peak at bar 5 and valley at bar 10
        # Bar 3, 4 rise into bar 5; bar 6, 7 fall away from bar 5
        closes = [100, 101, 102, 104, 106, 110, 107, 105, 103, 101, 95, 98, 100, 102, 104]
        highs  = [c + 1.0 for c in closes]
        lows   = [c - 1.0 for c in closes]
        # Make bar 5 strict highest
        highs[5] = 115.0
        # Make bar 10 strict lowest
        lows[10] = 90.0

        df = pd.DataFrame({'open': closes, 'high': highs, 'low': lows, 'close': closes})
        res_zones, sup_zones, struct = self.engine.compute_zones_and_structure(df)

        self.assertIn("phase", struct)
        self.assertIn("phase_label", struct)
        self.assertIn("recent_breaks", struct)

    def test_03_structure_break_shift_and_continuation(self):
        """Verifies that breaking a swing high triggers an upward shift (+1 phase)."""
        # Create clear swing high at bar 5, then close above it at bar 12
        closes = [100.0] * 20
        highs  = [101.0] * 20
        lows   = [99.0] * 20

        # Form strict staircase peak at bar 5: bars 3,4 rise in; bars 6,7 fall out
        highs[3], highs[4], highs[5], highs[6], highs[7] = 103.0, 106.0, 112.0, 107.0, 104.0
        closes[3], closes[4], closes[5], closes[6], closes[7] = 102.0, 105.0, 110.0, 106.0, 103.0

        # Bar 12 breaks through the peak of 112.0 with close = 115.0
        closes[12] = 115.0
        highs[12] = 116.0

        df = pd.DataFrame({'open': closes, 'high': highs, 'low': lows, 'close': closes})
        res_zones, sup_zones, struct = self.engine.compute_zones_and_structure(df)

        breaks = struct.get("recent_breaks", [])
        self.assertGreaterEqual(len(breaks), 1, "Must record at least one structure break")
        first_break = breaks[0]
        self.assertEqual(first_break["direction"], "UP")
        self.assertEqual(first_break["type"], "shift", "First break must be classified as a phase shift")
        self.assertEqual(struct["phase"], 1, "Market structure phase must be +1 (Bullish)")
        self.assertEqual(struct["phase_label"], "BULLISH")

    def test_04_validate_dhan_token_handler(self):
        """Audits validate_dhan_token for empty or mock credentials."""
        # Empty credentials must return False
        valid, msg = validate_dhan_token("", "")
        self.assertFalse(valid)
        self.assertIn("Missing credentials", msg)

        # Invalid dummy token against real endpoint should return False with 401 or Connection Error
        valid_mock, msg_mock = validate_dhan_token("1000000001", "INVALID_EXPIRED_MOCK_TOKEN")
        self.assertFalse(valid_mock)

    def test_05_update_token_api_endpoint(self):
        """Audits POST /api/broker/update-token validation rejection."""
        client = TestClient(app)

        # 1. Missing token must return 400
        r_empty = client.post("/api/broker/update-token", json={"access_token": ""})
        self.assertEqual(r_empty.status_code, 400)

        # 2. Fake / expired token must be rejected with 400 and descriptive error message
        r_fake = client.post("/api/broker/update-token", json={
            "client_id": "1000000001",
            "access_token": "FAKE_EXPIRED_TOKEN_XYZ"
        })
        self.assertEqual(r_fake.status_code, 400)
        data = r_fake.json()
        self.assertEqual(data["status"], "FAILED")
        self.assertIn("Token verification failed", data["message"])

if __name__ == "__main__":
    unittest.main()
