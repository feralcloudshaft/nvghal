# free signals: https://194-242-56-10.sslip.io/m/gh
import gzip
import json
import os
import unittest
from datetime import date
from decimal import Decimal
from unittest.mock import patch

from ktr_dashboard.upstox import (
    NSE_BOD_GZIP_URL,
    SUSPENDED_GZIP_URL,
    UPSTOX_DAILY_MAX_WINDOW_DAYS,
    UPSTOX_ANALYTICS_TOKEN_ENV,
    UpstoxClient,
    UpstoxDataAccessError,
    build_historical_candle_v3_url,
    normalize_company_profile,
    normalize_historical_candles,
    normalize_ipo_details,
    normalize_ipo_list,
    normalize_nse_instruments,
    normalize_suspended_records,
    token_configured,
    validate_upstox_url,
)


class FakeGetTransport:
    def __init__(self, payload=None, error=None):
        self.payload = payload
        self.error = error
        self.calls = []

    def get(self, url, *, headers):
        self.calls.append((url, dict(headers)))
        if self.error is not None:
            raise self.error
        return self.payload


class UpstoxInstrumentTests(unittest.TestCase):
    def test_normalizes_nse_equities_and_infers_futures_eligibility(self):
        rows = [
            {
                "segment": "NSE_EQ",
                "name": "Reliance Industries Limited",
                "isin": "INE002A01018",
                "instrument_type": "EQ",
                "instrument_key": "NSE_EQ|INE002A01018",
                "trading_symbol": "RELIANCE",
                "security_type": "NORMAL",
            },
            {
                "segment": "NSE_EQ",
                "name": "No Futures Limited",
                "isin": "INE000000002",
                "instrument_type": "EQ",
                "instrument_key": "NSE_EQ|INE000000002",
                "trading_symbol": "NOFUT",
                "security_type": "NORMAL",
            },
            {
                "segment": "NSE_FO",
                "instrument_type": "FUT",
                "underlying_type": "EQUITY",
                "underlying_symbol": "RELIANCE",
                "underlying_key": "NSE_EQ|INE002A01018",
            },
            {"segment": "BSE_EQ", "instrument_type": "EQ", "trading_symbol": "IGNORE"},
        ]

        instruments = normalize_nse_instruments(rows)

        self.assertEqual([row.symbol for row in instruments], ["NOFUT", "RELIANCE"])
        self.assertFalse(instruments[0].fno_eligible)
        self.assertTrue(instruments[1].fno_eligible)
        self.assertEqual(instruments[1].isin, "INE002A01018")
        self.assertEqual(instruments[1].security_type, "NORMAL")

    def test_prefers_eq_series_for_duplicate_instrument_key(self):
        shared = {
            "segment": "NSE_EQ",
            "name": "Jocil Limited",
            "isin": "INE839G01010",
            "instrument_key": "NSE_EQ|INE839G01010",
            "trading_symbol": "JOCIL",
        }
        instruments = normalize_nse_instruments(
            [
                {**shared, "instrument_type": "BE", "security_type": ""},
                {**shared, "instrument_type": "EQ", "security_type": "NORMAL"},
            ]
        )
        self.assertEqual(len(instruments), 1)
        self.assertEqual(instruments[0].instrument_type, "EQ")

    def test_normalizes_and_rejects_duplicate_suspended_records(self):
        row = {
            "segment": "NSE_EQ",
            "name": "Suspended Limited",
            "isin": "INE000000003",
            "instrument_type": "BE",
            "instrument_key": "NSE_EQ|INE000000003",
            "trading_symbol": "SUSP",
        }
        records = normalize_suspended_records([row])
        self.assertEqual(records[0].trading_symbol, "SUSP")
        with self.assertRaises(UpstoxDataAccessError):
            normalize_suspended_records([row, row])


class UpstoxHistoricalTests(unittest.TestCase):
    def test_builds_documented_daily_v3_url_with_safe_quoting(self):
        url = build_historical_candle_v3_url(
            "NSE_EQ|INE002A01018", date(2024, 1, 1), "2024-01-31"
        )
        self.assertEqual(
            url,
            "https://api.upstox.com/v3/historical-candle/"
            "NSE_EQ%7CINE002A01018/days/1/2024-01-31/2024-01-01",
        )
        with self.assertRaises(ValueError):
            build_historical_candle_v3_url("NSE_EQ|X", "2024-02-01", "2024-01-01")

    def test_rejects_daily_request_beyond_documented_window(self):
        with self.assertRaises(ValueError):
            build_historical_candle_v3_url(
                "NSE_EQ|X",
                date(2000, 1, 1),
                date(2000, 1, 1).fromordinal(
                    date(2000, 1, 1).toordinal() + UPSTOX_DAILY_MAX_WINDOW_DAYS + 1
                ),
            )

    def test_normalizes_sorts_and_validates_timezone_aware_candles(self):
        response = {
            "status": "success",
            "data": {
                "candles": [
                    ["2024-01-02T00:00:00+05:30", 101, 103, 100, 102, 2000, 0],
                    ["2024-01-01T00:00:00+05:30", 100, 102, 99, 101, 1000, 0],
                ]
            },
        }
        candles = normalize_historical_candles(response)
        self.assertEqual(candles[0].timestamp.day, 1)
        self.assertEqual(candles[0].timestamp.utcoffset().total_seconds(), 19800)
        self.assertEqual(candles[1].close, Decimal("102"))

    def test_rejects_duplicate_or_naive_candle_timestamps(self):
        duplicate = ["2024-01-01T00:00:00+05:30", 100, 102, 99, 101, 1000, 0]
        with self.assertRaises(UpstoxDataAccessError):
            normalize_historical_candles(
                {"status": "success", "data": {"candles": [duplicate, duplicate]}}
            )
        with self.assertRaises(UpstoxDataAccessError):
            normalize_historical_candles(
                {
                    "status": "success",
                    "data": {"candles": [["2024-01-01T00:00:00", 100, 102, 99, 101, 1000, 0]]},
                }
            )

    def test_rejects_error_and_malformed_candle_responses(self):
        with self.assertRaises(UpstoxDataAccessError):
            normalize_historical_candles({"status": "error", "data": {}})
        with self.assertRaises(UpstoxDataAccessError):
            normalize_historical_candles(
                {"status": "success", "data": {"candles": [["2024-01-01T00:00:00+05:30", 1]]}}
            )


class UpstoxEnrichmentTests(unittest.TestCase):
    def test_normalizes_ipo_list_and_details(self):
        basic = {
            "id": "example-ipo",
            "symbol": "EXAMPLE",
            "name": "Example IPO",
            "status": "listed",
            "isin": "INE000000004",
            "issue_type": "regular",
            "industry": "Industrials",
        }
        listed = normalize_ipo_list({"status": "success", "data": [basic]})
        self.assertIsNone(listed[0].listing_date)
        detailed = normalize_ipo_details(
            {
                "status": "success",
                "data": {**basic, "timeline": {"listing_date": "2024-06-14"}},
            }
        )
        self.assertEqual(detailed.listing_date, date(2024, 6, 14))
        self.assertEqual(detailed.issue_type, "regular")
        self.assertEqual(detailed.industry, "Industrials")

    def test_company_profile_preserves_market_cap_field_provenance(self):
        profile = normalize_company_profile(
            {
                "status": "success",
                "data": {
                    "company_profile": "Example description",
                    "sector": "Refineries",
                    "sector_market_cap_inr": {
                        "value": 1942866.05,
                        "unit": "crore",
                        "formatted": "1,942,866.05 Cr",
                    },
                },
            }
        )
        self.assertEqual(profile.sector, "Refineries")
        self.assertEqual(profile.market_cap_value, Decimal("1942866.05"))
        self.assertEqual(profile.sector_market_cap_value, Decimal("1942866.05"))
        self.assertEqual(profile.market_cap_provider_field, "sector_market_cap_inr.value")


class UpstoxTransportTests(unittest.TestCase):
    def test_constants_use_only_official_assets_host(self):
        self.assertEqual(
            NSE_BOD_GZIP_URL,
            "https://assets.upstox.com/market-quote/instruments/exchange/NSE.json.gz",
        )
        self.assertEqual(
            SUSPENDED_GZIP_URL,
            "https://assets.upstox.com/market-quote/instruments/exchange/suspended-instrument.json.gz",
        )

    def test_host_allowlist_rejects_spoofing_and_non_https(self):
        validate_upstox_url("https://api.upstox.com/v2/ipos")
        validate_upstox_url(NSE_BOD_GZIP_URL)
        for url in (
            "http://api.upstox.com/v2/ipos",
            "https://api.upstox.com.evil.example/v2/ipos",
            "https://api.upstox.com@evil.example/v2/ipos",
            "https://api.upstox.com:8443/v2/ipos",
        ):
            with self.subTest(url=url), self.assertRaises(UpstoxDataAccessError):
                validate_upstox_url(url)

    def test_assets_fetch_is_get_only_gzip_and_has_no_authorization_header(self):
        rows = [
            {
                "segment": "NSE_EQ",
                "name": "Example Limited",
                "isin": "INE000000005",
                "instrument_type": "EQ",
                "instrument_key": "NSE_EQ|INE000000005",
                "trading_symbol": "EXAMPLE",
                "security_type": "NORMAL",
            }
        ]
        transport = FakeGetTransport(gzip.compress(json.dumps(rows).encode("utf-8")))
        instruments = UpstoxClient(transport).get_nse_instruments()
        self.assertEqual(instruments[0].symbol, "EXAMPLE")
        self.assertEqual(transport.calls[0][0], NSE_BOD_GZIP_URL)
        self.assertNotIn("Authorization", transport.calls[0][1])
        self.assertFalse(hasattr(transport, "post"))

    def test_api_fetch_reads_token_from_environment_without_storing_or_returning_it(self):
        payload = {
            "status": "success",
            "data": {"candles": [["2024-01-01T00:00:00+05:30", 100, 102, 99, 101, 1000, 0]]},
        }
        transport = FakeGetTransport(payload)
        with patch.dict(os.environ, {UPSTOX_ANALYTICS_TOKEN_ENV: "local-secret"}, clear=False):
            self.assertTrue(token_configured())
            client = UpstoxClient(transport)
            candles = client.get_daily_candles("NSE_EQ|INE002A01018", "2024-01-01", "2024-01-01")
        self.assertEqual(len(candles), 1)
        self.assertEqual(transport.calls[0][1]["Authorization"], "Bearer local-secret")
        self.assertEqual(transport.calls[0][1]["Content-Type"], "application/json")
        self.assertEqual(transport.calls[0][1]["User-Agent"], "ktr-dashboard-research/1.0")
        self.assertNotIn("local-secret", repr(client))

    def test_missing_token_and_transport_errors_do_not_expose_secrets(self):
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(UpstoxDataAccessError):
                UpstoxClient(FakeGetTransport({})).get_company_profile("INE002A01018")

        transport = FakeGetTransport(error=RuntimeError("Bearer local-secret"))
        with patch.dict(os.environ, {UPSTOX_ANALYTICS_TOKEN_ENV: "local-secret"}, clear=False):
            with self.assertRaises(UpstoxDataAccessError) as raised:
                UpstoxClient(transport).get_company_profile("INE002A01018")
        self.assertNotIn("local-secret", str(raised.exception))

    def test_client_has_no_mutating_or_order_methods(self):
        public_names = {name.lower() for name in dir(UpstoxClient) if not name.startswith("_")}
        self.assertFalse(public_names & {"post", "put", "patch", "delete", "place_order", "modify_order"})


if __name__ == "__main__":
    unittest.main()
