"""
Comprehensive Unit & Integration Test Suite for Quant Advanced Engine & Private Dashboard Features.
Verifies:
1. OptionsMathSensor: Black-Scholes formulas, analytical Greeks, IV solver, convexity guard.
2. QuantAdvancedEngine: GEX (Gamma Exposure) computation, Zero-Gamma Flip solver, Trapped Writer Capitulation Engine, and VOI velocity.
3. Dashboard Endpoints: /api/gex-profile/{symbol} and /api/trapped-writers.
"""

import unittest
import math
from fastapi.testclient import TestClient

from src.gamma_blast.options_math_sensor import OptionsMathSensor
from src.gamma_blast.quant_advanced_engine import QuantAdvancedEngine
from src.gamma_blast.dashboard_server import app


class TestOptionsMathSensor(unittest.TestCase):
    def setUp(self):
        self.sensor = OptionsMathSensor(risk_free_rate=0.0685)

    def test_black_scholes_call_put_parity_and_greeks(self):
        spot = 2500.0
        strike = 2500.0  # ATM
        t_years = 15.0 / 365.0  # 15 days
        iv = 22.0  # 22%
        r = 0.0685
        sigma = iv / 100.0

        # Call calculations
        call_price = OptionsMathSensor.black_scholes_price(spot, strike, t_years, r, sigma, "CE")
        put_price = OptionsMathSensor.black_scholes_price(spot, strike, t_years, r, sigma, "PE")
        call_greeks = OptionsMathSensor.calculate_greeks(spot, strike, t_years, r, sigma, "CE")
        put_greeks = OptionsMathSensor.calculate_greeks(spot, strike, t_years, r, sigma, "PE")

        self.assertGreater(call_price, 0.0)
        self.assertAlmostEqual(call_greeks["delta"], 0.52, delta=0.08)
        self.assertGreater(call_greeks["gamma"], 0.0)
        self.assertLess(call_greeks["theta"], 0.0)
        self.assertGreater(call_greeks["vega"], 0.0)

        self.assertGreater(put_price, 0.0)
        self.assertAlmostEqual(put_greeks["delta"], -0.48, delta=0.08)

        # Put-Call Parity: C - P = S - K * exp(-r*T)
        lhs = call_price - put_price
        rhs = spot - strike * math.exp(-r * t_years)
        self.assertAlmostEqual(lhs, rhs, delta=0.50)

    def test_implied_volatility_solver(self):
        spot = 500.0
        strike = 510.0
        t_years = 10.0 / 365.0
        target_iv = 28.0

        # Calculate theoretical price at 28% IV
        market_price = OptionsMathSensor.black_scholes_price(spot, strike, t_years, 0.0685, target_iv / 100.0, "CE")

        solved_iv = OptionsMathSensor.calculate_implied_volatility(
            market_price=market_price, spot=spot, strike=strike, t_years=t_years, r=0.0685, option_type="CE"
        )
        self.assertAlmostEqual(solved_iv, target_iv, delta=0.5)

    def test_convexity_and_spread_guard(self):
        ltp = 10.0
        gamma = 0.02
        convexity = OptionsMathSensor.calculate_dynamic_gamma_convexity(gamma, ltp)
        # (0.02 / 10.0) * 100 = 0.20%
        self.assertAlmostEqual(convexity, 0.20, delta=0.001)

        # Tight spread: 10.0 bid, 10.2 ask -> spread = (0.2 / 10.1) * 100 = 1.98% <= 3.0%
        tight_spread = OptionsMathSensor.calculate_bid_ask_spread(10.0, 10.2, 10.1)
        self.assertLessEqual(tight_spread, 3.0)

        # Wide spread: 10.0 bid, 11.0 ask -> spread = (1.0 / 10.5) * 100 = 9.52% > 3.0%
        wide_spread = OptionsMathSensor.calculate_bid_ask_spread(10.0, 11.0, 10.5)
        self.assertGreater(wide_spread, 3.0)


class TestQuantAdvancedEngine(unittest.TestCase):
    def setUp(self):
        self.engine = QuantAdvancedEngine()

    def test_strike_gex_calculation(self):
        spot = 2500.0
        strike = 2500.0
        call_oi = 100000
        put_oi = 80000
        lot_size = 250
        expiry = "2026-10-29"

        strike_gex = self.engine.calculate_strike_gex(
            spot=spot,
            strike=strike,
            call_oi=call_oi,
            put_oi=put_oi,
            lot_size=lot_size,
            expiry=expiry,
            call_ltp=45.0,
            put_ltp=40.0
        )

        self.assertIsInstance(strike_gex, dict)
        self.assertEqual(strike_gex["strike"], strike)
        self.assertGreater(strike_gex["call_gex_cr"], 0.0)
        self.assertLess(strike_gex["put_gex_cr"], 0.0)
        # Net GEX is positive since call_oi > put_oi
        self.assertGreater(strike_gex["net_gex_cr"], 0.0)

    def test_gex_profile_and_zero_gamma_flip(self):
        spot = 1000.0
        lot_size = 500
        expiry = "2026-10-29"

        # Construct strike chain around spot
        option_chain = {
            "960": {"ce": {"oi": 10000, "last_price": 50.0}, "pe": {"oi": 90000, "last_price": 5.0}},
            "980": {"ce": {"oi": 20000, "last_price": 35.0}, "pe": {"oi": 80000, "last_price": 10.0}},
            "1000": {"ce": {"oi": 50000, "last_price": 20.0}, "pe": {"oi": 50000, "last_price": 20.0}},
            "1020": {"ce": {"oi": 85000, "last_price": 10.0}, "pe": {"oi": 20000, "last_price": 35.0}},
            "1040": {"ce": {"oi": 110000, "last_price": 5.0}, "pe": {"oi": 10000, "last_price": 50.0}},
        }

        profile = self.engine.generate_gex_profile(
            symbol="TESTSYM",
            spot=spot,
            expiry=expiry,
            lot_size=lot_size,
            option_chain=option_chain
        )

        self.assertEqual(profile["symbol"], "TESTSYM")
        self.assertEqual(profile["spot_price"], spot)
        self.assertEqual(profile["call_wall"], 1040.0)
        self.assertEqual(profile["put_wall"], 980.0)
        self.assertIn(profile["gamma_regime"], ["POSITIVE_GAMMA", "NEGATIVE_GAMMA"])
        self.assertGreater(profile["zero_gamma_flip"], 900.0)
        self.assertLess(profile["zero_gamma_flip"], 1100.0)

    def test_trapped_writer_capitulation_detection(self):
        # Build mock option chain with unwinding at resistance
        option_chain = {
            "2550": {
                "ce": {
                    "oi": 100000,
                    "previous_oi": 120000,  # Delta OI = -16.67% (Unwinding <= -8%)
                    "volume": 25000,
                    "previous_volume": 10000,  # 2.5x volume expansion
                    "last_price": 45.0,
                    "top_bid_price": 44.8,
                    "top_ask_price": 45.2,
                    "security_id": "99901"
                },
                "pe": {
                    "oi": 30000,
                    "previous_oi": 30000,
                    "volume": 3000,
                    "last_price": 15.0
                }
            },
            "2600": {
                "ce": {
                    "oi": 80000,
                    "previous_oi": 75000,  # Fresh buildup (+6.67%)
                    "volume": 5000,
                    "previous_volume": 5000,
                    "last_price": 20.0
                }
            }
        }

        trapped_signals = self.engine.detect_trapped_writer_capitulation(
            symbol="RELIANCE",
            spot=2548.0,
            resistance=2545.0,  # Breakout / test of resistance
            support=2500.0,
            option_chain=option_chain,
            lot_size=250,
            min_oi=25000
        )

        self.assertEqual(len(trapped_signals), 1)
        rel = trapped_signals[0]
        self.assertEqual(rel["symbol"], "RELIANCE")
        self.assertEqual(rel["strike"], 2550.0)
        self.assertLessEqual(rel["delta_oi_pct"], -8.0)
        self.assertGreaterEqual(rel["volume_surge_ratio"], 2.0)
        self.assertGreater(rel["squeeze_score"], 65.0)


class TestDashboardQuantEndpoints(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def test_root_dashboard_html_and_tab9(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        html = response.text
        self.assertIn("GAMMA BLAST OPTIONS TERMINAL", html)
        self.assertIn("Tab 9: Institutional GEX &amp; Trapped Writers", html)
        self.assertIn("tab-quant", html)
        self.assertIn("loadQuantData", html)
        self.assertIn("q-gex-tbody", html)
        self.assertIn("q-trapped-tbody", html)

    def test_endpoint_status(self):
        response = self.client.get("/api/status")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data.get("port"), 8910)
        self.assertIn("broker", data)
        self.assertEqual(data["broker"].get("name"), "DhanHQ")

    def test_endpoint_watchlists_and_approaching(self):
        r1 = self.client.get("/api/watchlists")
        self.assertEqual(r1.status_code, 200)
        d1 = r1.json()
        self.assertIn("resistance_watchlist", d1)
        self.assertIn("support_watchlist", d1)

        r2 = self.client.get("/api/approaching")
        self.assertEqual(r2.status_code, 200)
        d2 = r2.json()
        self.assertIn("step2_approaching_resistance", d2)
        self.assertIn("step3_approaching_support", d2)

    def test_endpoint_options_watchlist_and_alerts(self):
        r_opt = self.client.get("/api/options-watchlist")
        self.assertEqual(r_opt.status_code, 200)
        self.assertIn("options", r_opt.json())

        r_alt = self.client.get("/api/alerts")
        self.assertEqual(r_alt.status_code, 200)
        self.assertIn("alerts", r_alt.json())

    def test_endpoint_backtest_analytics_and_replay(self):
        r_bt = self.client.get("/api/backtest-analytics")
        self.assertEqual(r_bt.status_code, 200)
        self.assertIn("metrics", r_bt.json())

        r_rp = self.client.get("/api/replay/sessions")
        self.assertEqual(r_rp.status_code, 200)

        r_pos = self.client.get("/api/trade_manager/positions")
        self.assertEqual(r_pos.status_code, 200)

        r_brk = self.client.get("/api/broker/status")
        self.assertEqual(r_brk.status_code, 200)

    def test_endpoint_gex_profile(self):
        response = self.client.get("/api/gex-profile/RELIANCE")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["symbol"], "RELIANCE")
        self.assertIn("spot", data)
        self.assertIn("regime", data)
        self.assertIn("strike_details", data)
        self.assertIsInstance(data["strike_details"], list)

    def test_endpoint_trapped_writers(self):
        response = self.client.get("/api/trapped-writers")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertIn("status", data)
        self.assertEqual(data["status"].upper(), "SUCCESS")
        self.assertIn("trapped_writers", data)
        self.assertIn("scan_count", data)
        self.assertIsInstance(data["trapped_writers"], list)


if __name__ == "__main__":
    unittest.main()

