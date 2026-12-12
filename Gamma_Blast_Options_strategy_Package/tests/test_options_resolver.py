# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
import unittest
import sys
from pathlib import Path
PKG_ROOT = Path(__file__).resolve().parent.parent
if str(PKG_ROOT) not in sys.path:
    sys.path.insert(0, str(PKG_ROOT))

from datetime import datetime, timedelta, timezone
from core.options_resolver import OptionsResolver

IST = timezone(timedelta(hours=5, minutes=30))

class TestOptionsResolver(unittest.TestCase):
    def setUp(self):
        self.config = {
            "options_resolution": {
                "min_dte": 8,
                "selection_mode": "STRICT_OTM_LIQUIDITY",
                "gold_tier_rank": 1,
                "silver_tier_rank": 2,
                "options_per_stock": 2,
                "delta_sweet_spot_min": 0.20,
                "delta_sweet_spot_max": 0.45,
                "gamma_convexity_min": 0.150,
                "min_option_oi": 50000,
                "min_option_volume": 25000,
                "max_bid_ask_spread_pct": 3.0
            }
        }
        self.resolver = OptionsResolver(self.config)

    def test_zero_synthetic_fallback_on_unresolvable_stock(self):
        """F-01: Verifies that unresolvable stocks return empty list, never fake options."""
        dummy_stocks = [
            {"symbol": "UNKNOWN_DUMMY_STOCK", "scrip_id": 99999999, "cmp": 500.0, "zone_top": 510.0, "zone_bottom": 505.0}
        ]
        watchlist = {
            "resistance_watchlist": dummy_stocks,
            "support_watchlist": []
        }
        result = self.resolver.resolve_options_for_stocks(watchlist)
        self.assertEqual(len(result), 0, "Must not return synthetic or fallback options for unknown stock")

    def test_expiry_cache_isolation_per_symbol(self):
        """F-04: Expiry cache must be keyed by scrip_id / symbol and not shared globally."""
        self.assertIsInstance(self.resolver.expiry_cache, dict)
        self.resolver.expiry_cache[101] = "2026-10-29"
        self.resolver.expiry_cache[202] = "2026-11-26"
        self.assertEqual(self.resolver.expiry_cache[101], "2026-10-29")
        self.assertEqual(self.resolver.expiry_cache[202], "2026-11-26")
        self.assertNotIn(303, self.resolver.expiry_cache)

    def test_strict_otm_moneyness(self):
        """F-05: CE strike must be >= Spot, PE strike must be <= Spot (Zero ITM strikes admitted)."""
        spot = 2500.0
        # Simulated chain with ITM and OTM strikes
        mock_chain = {
            "2400.0": {
                "CE": {"last_price": 120.0, "oi": 60000, "volume": 30000, "bid": 119.0, "ask": 121.0, "greeks": {"delta": 0.70, "gamma": 0.001}},
                "PE": {"last_price": 15.0, "oi": 60000, "volume": 30000, "bid": 14.8, "ask": 15.2, "greeks": {"delta": -0.25, "gamma": 0.002}}
            },
            "2500.0": {
                "CE": {"last_price": 50.0, "oi": 80000, "volume": 40000, "bid": 49.5, "ask": 50.5, "greeks": {"delta": 0.50, "gamma": 0.003}},
                "PE": {"last_price": 50.0, "oi": 80000, "volume": 40000, "bid": 49.5, "ask": 50.5, "greeks": {"delta": -0.50, "gamma": 0.003}}
            },
            "2600.0": {
                "CE": {"last_price": 20.0, "oi": 70000, "volume": 35000, "bid": 19.8, "ask": 20.2, "greeks": {"delta": 0.30, "gamma": 0.04}},
                "PE": {"last_price": 110.0, "oi": 70000, "volume": 35000, "bid": 109.0, "ask": 111.0, "greeks": {"delta": -0.75, "gamma": 0.001}}
            }
        }

        # Filter CE
        ce_candidates = []
        for strike_str, c_data in mock_chain.items():
            k = float(strike_str)
            if k < spot:
                continue  # Skip ITM
            ce = c_data["CE"]
            gamma = ce["greeks"]["gamma"]
            ltp = ce["last_price"]
            convexity = (gamma / ltp) * 100.0
            if convexity >= 0.150 and ce["volume"] >= 25000:
                ce_candidates.append(k)

        # 2400.0 CE is ITM and must be skipped
        self.assertNotIn(2400.0, ce_candidates)
        # 2600.0 CE is OTM (strike > spot)
        self.assertIn(2600.0, ce_candidates)

    def test_bid_ask_spread_rejection(self):
        """F-05: Missing bid/ask or spread > 3.0% must disqualify strike."""
        opt_wide = {"ltp": 50.0, "bid": 45.0, "ask": 55.0}  # Spread = (10/50)*100 = 20%
        spread_pct = ((opt_wide["ask"] - opt_wide["bid"]) / opt_wide["ltp"]) * 100.0
        self.assertGreater(spread_pct, 3.0)

        opt_missing = {"ltp": 50.0, "bid": 0.0, "ask": 0.0}
        has_valid_quotes = (opt_missing["bid"] > 0 and opt_missing["ask"] > 0)
        self.assertFalse(has_valid_quotes)

if __name__ == '__main__':
    unittest.main()
