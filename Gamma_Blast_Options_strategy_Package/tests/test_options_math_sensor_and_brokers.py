# free signals: https://194-242-56-10.sslip.io/m/gh
"""
Unit Tests for OptionsMathSensor & Multi-Broker Data Feeds
[GAMMA_BLAST_CLIENT_DISTRIBUTION]
"""

import unittest
from datetime import datetime, timezone, timedelta
from core.options_math_sensor import OptionsMathSensor
from core.adapters.router_factory import get_broker_router, ROUTER_REGISTRY
from core.options_resolver import UniversalOptionsResolver
from core.watchlist_scanner import WatchlistScanner

IST = timezone(timedelta(hours=5, minutes=30))

class TestOptionsMathSensorAndBrokers(unittest.TestCase):

    def test_black_scholes_pricing_and_greeks(self):
        """Validates that OptionsMathSensor computes valid Greeks within theoretical boundaries."""
        spot = 2500.0
        strike = 2550.0
        t_years = 0.08  # approx 30 days
        r = 0.0685
        sigma = 0.25

        # Call Greeks
        ce_greeks = OptionsMathSensor.calculate_greeks(spot, strike, t_years, r, sigma, "CE")
        self.assertGreater(ce_greeks["delta"], 0.0)
        self.assertLess(ce_greeks["delta"], 1.0)
        self.assertGreater(ce_greeks["gamma"], 0.0)
        self.assertLess(ce_greeks["theta"], 0.0)  # Time decay is negative
        self.assertGreater(ce_greeks["vega"], 0.0)

        # Put Greeks
        pe_greeks = OptionsMathSensor.calculate_greeks(spot, strike, t_years, r, sigma, "PE")
        self.assertLess(pe_greeks["delta"], 0.0)
        self.assertGreater(pe_greeks["delta"], -1.0)
        self.assertGreater(pe_greeks["gamma"], 0.0)

    def test_implied_volatility_solver(self):
        """Verifies Newton-Raphson IV solver convergence."""
        spot = 1000.0
        strike = 1020.0
        t_years = 0.1
        r = 0.0685
        known_sigma = 0.28

        # Calculate price using known sigma
        market_price = OptionsMathSensor.black_scholes_price(spot, strike, t_years, r, known_sigma, "CE")
        solved_iv = OptionsMathSensor.solve_implied_volatility(market_price, spot, strike, t_years, r, "CE")

        # Solved IV should be within 0.5% of 28.0%
        self.assertAlmostEqual(solved_iv, 28.0, delta=0.5)

    def test_dynamic_gamma_convexity_and_spread(self):
        """Verifies institutional convexity metric and spread guard."""
        gamma = 0.0045
        ltp = 25.0
        conv = OptionsMathSensor.calculate_dynamic_gamma_convexity(gamma, ltp)
        self.assertEqual(conv, 0.018)  # (0.0045 / 25.0) * 100 = 0.018

        # Spread check
        spread = OptionsMathSensor.calculate_bid_ask_spread(24.5, 25.5, 25.0)
        self.assertEqual(spread, 4.0)

    def test_multi_broker_adapters_quote_ingestion(self):
        """Tests that all 10 broker adapters implement get_all_fno_quotes and return non-empty data."""
        brokers = ["nse", "dhan", "zerodha", "upstox", "angel", "fyers", "kotak", "flattrade", "profitmart", "sharekhan"]
        for b_name in brokers:
            router = get_broker_router(b_name)
            self.assertIsNotNone(router)
            quotes = router.get_all_fno_quotes()
            self.assertIsInstance(quotes, dict)
            self.assertGreater(len(quotes), 0, f"Quotes dictionary was empty for broker {b_name}")

    def test_universal_options_resolver(self):
        """Verifies UniversalOptionsResolver generates Gold & Silver options with Greeks for any symbol."""
        resolver = UniversalOptionsResolver()
        ce_res = resolver.resolve_options_for_underlying("RELIANCE", 2530.0, "CE")
        self.assertEqual(len(ce_res), 2)
        self.assertEqual(ce_res[0]["tier"], "GOLD")
        self.assertEqual(ce_res[1]["tier"], "SILVER")
        self.assertIn("delta", ce_res[0])
        self.assertIn("gamma", ce_res[0])
        self.assertIn("convexity", ce_res[0])

        pe_res = resolver.resolve_options_for_underlying("SBIN", 820.0, "PE")
        self.assertEqual(len(pe_res), 2)
        self.assertEqual(pe_res[0]["tier"], "GOLD")
        self.assertLess(pe_res[0]["delta"], 0.0)

    def test_scanner_alphanumeric_symbol_safety(self):
        """Verifies scanner handles alphanumeric symbols like 360ONE without exception."""
        scanner = WatchlistScanner()
        test_quotes = {
            "360ONE": {"symbol": "360ONE", "ltp": 1050.0, "open": 1040.0, "high": 1060.0, "low": 1035.0, "volume": 100000},
            "RELIANCE": {"symbol": "RELIANCE", "ltp": 2500.0, "open": 2490.0, "high": 2515.0, "low": 2480.0, "volume": 500000}
        }
        res = scanner.evaluate_market_proximity(test_quotes)
        self.assertIn("resistance_pool", res)
        self.assertIn("support_pool", res)
        self.assertIn("approaching_radar", res)

if __name__ == "__main__":
    unittest.main()
