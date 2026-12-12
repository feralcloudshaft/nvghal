# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
from datetime import datetime, timezone
import os
import unittest
from unittest.mock import patch

from ktr_dashboard.openalgo import (
    OpenAlgoConfig,
    OpenAlgoHistoryClient,
    OpenAlgoMode,
    OpenAlgoPolicyError,
    normalize_history_response,
    validate_read_request,
)


class _FakeHistoryTransport:
    def __init__(self, response):
        self.response = response
        self.calls = []

    def post(self, url, *, payload, headers):
        self.calls.append((url, payload, headers))
        return self.response


class OpenAlgoPolicyTests(unittest.TestCase):
    def test_disabled_by_default(self):
        with self.assertRaises(OpenAlgoPolicyError):
            validate_read_request(
                OpenAlgoConfig("http://127.0.0.1:5000"),
                method="GET",
                path="/health",
            )

    def test_observer_allows_only_explicit_read_path(self):
        config = OpenAlgoConfig(
            "http://127.0.0.1:5000/",
            mode=OpenAlgoMode.OBSERVER,
        )
        self.assertEqual(
            validate_read_request(config, method="GET", path="/health"),
            "http://127.0.0.1:5000/health",
        )
        self.assertEqual(
            validate_read_request(config, method="get", path="/api/v1/quotes"),
            "http://127.0.0.1:5000/api/v1/quotes",
        )
        self.assertEqual(
            validate_read_request(config, method="POST", path="/api/v1/history"),
            "http://127.0.0.1:5000/api/v1/history",
        )

    def test_rejects_mutating_and_account_surfaces(self):
        config = OpenAlgoConfig("https://openalgo.example", OpenAlgoMode.OBSERVER)
        for method, path in (
            ("POST", "/api/v1/placeorder"),
            ("GET", "/api/v1/positions"),
            ("GET", "/chartink/webhook/abc"),
            ("POST", "/api/v1/analyzer/toggle"),
        ):
            with self.subTest(method=method, path=path):
                with self.assertRaises(OpenAlgoPolicyError):
                    validate_read_request(config, method=method, path=path)

    def test_rejects_unknown_paths_and_query_injection(self):
        config = OpenAlgoConfig("https://openalgo.example", OpenAlgoMode.OBSERVER)
        for path in ("/api/v1/unknown", "/health?apikey=secret", "health"):
            with self.subTest(path=path):
                with self.assertRaises(OpenAlgoPolicyError):
                    validate_read_request(config, method="GET", path=path)

    def test_rejects_credential_bearing_and_insecure_remote_base_urls(self):
        for base_url in (
            "https://user:pass@openalgo.example",
            "http://openalgo.example",
            "https://openalgo.example?apikey=secret",
        ):
            with self.subTest(base_url=base_url):
                with self.assertRaises(OpenAlgoPolicyError):
                    validate_read_request(
                        OpenAlgoConfig(base_url, OpenAlgoMode.OBSERVER),
                        method="GET",
                        path="/health",
                    )

    def test_history_normalization_converts_epoch_to_ist_and_sorts(self):
        first = int(datetime(2024, 8, 20, 5, 0, tzinfo=timezone.utc).timestamp())
        response = {
            "status": "success",
            "data": [
                {"timestamp": first + 86400, "open": 11, "high": 12, "low": 10, "close": 11.5, "volume": 200},
                {"timestamp": first, "open": 10, "high": 11, "low": 9, "close": 10.5, "volume": 100},
            ],
        }
        rows = normalize_history_response(response)
        self.assertEqual(len(rows), 2)
        self.assertIsNotNone(rows[0].timestamp.tzinfo)
        self.assertEqual(rows[0].timestamp.astimezone(timezone.utc).timestamp(), first)
        self.assertEqual(rows[0].volume, 100)

    def test_history_client_reads_key_at_request_time_and_posts_only_history(self):
        stamp = int(datetime(2024, 8, 20, 5, 0, tzinfo=timezone.utc).timestamp())
        transport = _FakeHistoryTransport(
            {"status": "success", "data": [
                {"timestamp": stamp, "open": 10, "high": 11, "low": 9, "close": 10.5, "volume": 100}
            ]}
        )
        config = OpenAlgoConfig("http://127.0.0.1:5050", OpenAlgoMode.OBSERVER)
        with patch.dict(os.environ, {"OPENALGO_API_KEY": "test-secret"}, clear=False):
            rows = OpenAlgoHistoryClient(config, transport=transport).get_daily_candles(
                "idea", "2024-08-20", "2024-08-20"
            )
        self.assertEqual(len(rows), 1)
        self.assertEqual(transport.calls[0][0], "http://127.0.0.1:5050/api/v1/history")
        self.assertEqual(transport.calls[0][1]["symbol"], "IDEA")
        self.assertEqual(transport.calls[0][1]["interval"], "D")
        self.assertEqual(transport.calls[0][1]["apikey"], "test-secret")


if __name__ == "__main__":
    unittest.main()
