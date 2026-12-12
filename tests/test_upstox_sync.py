# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal
import gzip
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ktr_dashboard.market import Candle, Segment  # noqa: E402
from ktr_dashboard.universe import InstrumentRecord  # noqa: E402
from ktr_dashboard.upstox_sync import (  # noqa: E402
    DAILY_CANDLE_CHUNK_DAYS,
    JsonCache,
    MarketCapValue,
    ReferencePaths,
    UpstoxDataAccessError,
    UpstoxSyncError,
    calendar_years_before,
    commissioning_cohort_manifest,
    iter_daily_date_chunks,
    load_reference_bundle,
    load_verified_market_caps,
    reference_summary,
    select_commissioning_cohort,
    sync_daily_candles,
)


class FakeClient:
    def __init__(self, candles: list[Candle] | None = None, fail: bool = False) -> None:
        self.candles = candles or []
        self.fail = fail
        self.calls = 0
        self.requests = []

    def get_daily_candles(self, instrument_key, start, end):
        self.calls += 1
        self.requests.append((instrument_key, start, end))
        if self.fail:
            raise RuntimeError("Authorization: Bearer must-not-leak")
        return self.candles


def _provider_rows():
    return [
        {
            "segment": "NSE_EQ",
            "instrument_key": "NSE_EQ|INE000A01001",
            "trading_symbol": "ALPHA",
            "isin": "INE000A01001",
            "name": "Alpha Ltd",
            "instrument_type": "EQ",
            "security_type": "NORMAL",
        },
        {
            "segment": "NSE_EQ",
            "instrument_key": "NSE_EQ|INE000B01002",
            "trading_symbol": "OLDNAME",
            "isin": "INE000B01002",
            "name": "Beta Ltd",
            "instrument_type": "EQ",
            "security_type": "NORMAL",
        },
        {
            "segment": "NSE_FO",
            "instrument_key": "NSE_FO|1",
            "trading_symbol": "ALPHA26AUGFUT",
            "instrument_type": "FUT",
            "underlying_type": "EQUITY",
            "underlying_key": "NSE_EQ|INE000A01001",
            "underlying_symbol": "ALPHA",
        },
        {
            "segment": "NSE_EQ",
            "instrument_key": "NSE_EQ|INE999Z01009",
            "trading_symbol": "BONDLIKE",
            "isin": "INE999Z01009",
            "name": "Not in official equity lists",
            "instrument_type": "EQ",
            "security_type": "NORMAL",
        },
    ]


def _nse_csv(symbol: str, name: str, listing: str, isin: str) -> str:
    return (
        "SYMBOL,NAME OF COMPANY,SERIES,DATE OF LISTING,MARKET LOT,ISIN NUMBER,FACE VALUE\n"
        f"{symbol},{name},EQ,{listing},1,{isin},10\n"
    )


class UpstoxReferenceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        with gzip.open(self.root / "upstox-nse.json.gz", "wt", encoding="utf-8") as handle:
            json.dump(_provider_rows(), handle)
        suspended = [
            {
                "segment": "NSE_EQ",
                "instrument_key": "NSE_EQ|INE000B01002",
                "name": "Beta Ltd",
                "isin": "INE000B01002",
                "instrument_type": "EQ",
                "trading_symbol": "OLDNAME",
            }
        ]
        with gzip.open(
            self.root / "upstox-suspended.json.gz", "wt", encoding="utf-8"
        ) as handle:
            json.dump(suspended, handle)
        (self.root / "nse-equity.csv").write_text(
            _nse_csv("ALPHA", "Alpha Ltd", "01-Jan-2020", "INE000A01001"),
            encoding="utf-8",
        )
        (self.root / "nse-sme.csv").write_text(
            _nse_csv("BETA", "Beta Ltd", "01-Jan-2026", "INE000B01002"),
            encoding="utf-8",
        )
        self.paths = ReferencePaths.from_directory(self.root)

    def tearDown(self):
        self.temp.cleanup()

    def test_isin_reconciliation_preserves_alias_and_suspension(self):
        caps = {
            "INE000A01001": MarketCapValue(Decimal("1200"), "reviewed"),
            "BETA": MarketCapValue(Decimal("800"), "reviewed"),
        }
        bundle = load_reference_bundle(self.paths, as_of=date(2026, 8, 14), market_caps=caps)
        records = {record.symbol: record for record in bundle.records}
        self.assertEqual(set(records), {"ALPHA", "BETA"})
        self.assertEqual(records["ALPHA"].segment, Segment.FNO)
        self.assertTrue(records["ALPHA"].fno_eligible)
        self.assertEqual(records["BETA"].segment, Segment.IPO)
        self.assertTrue(records["BETA"].suspended)
        self.assertEqual(bundle.issue_counts["provider_symbol_alias"], 1)
        self.assertEqual(bundle.issue_counts["provider_not_in_official_universe"], 1)

    def test_missing_market_cap_is_visible_and_zero(self):
        bundle = load_reference_bundle(self.paths, as_of=date(2026, 8, 14))
        self.assertEqual(bundle.issue_counts["market_cap_missing"], 2)
        self.assertTrue(all(record.market_cap_cr == 0 for record in bundle.records))
        self.assertEqual(reference_summary(bundle)["controls"]["network_used"], False)

    def test_rights_entitlement_is_excluded_from_stock_universe(self):
        provider = _provider_rows()
        provider.append(
            {
                "segment": "NSE_EQ",
                "instrument_key": "NSE_EQ|INE000C01003",
                "trading_symbol": "ALPHA-RE",
                "isin": "INE000C01003",
                "name": "Alpha Ltd-RE",
                "instrument_type": "EQ",
                "security_type": "NORMAL",
            }
        )
        with gzip.open(self.root / "upstox-nse.json.gz", "wt", encoding="utf-8") as handle:
            json.dump(provider, handle)
        (self.root / "nse-equity.csv").write_text(
            _nse_csv("ALPHA", "Alpha Ltd", "01-Jan-2020", "INE000A01001")
            + "ALPHA-RE,Alpha Ltd-RE,BE,01-Jan-2026,1,INE000C01003,10\n",
            encoding="utf-8",
        )
        bundle = load_reference_bundle(self.paths, as_of=date(2026, 8, 14))
        self.assertNotIn("ALPHA-RE", {record.symbol for record in bundle.records})
        self.assertEqual(bundle.issue_counts["non_stock_rights_entitlement"], 1)

    def test_market_cap_csv_rejects_conflicts(self):
        path = self.root / "caps.csv"
        path.write_text(
            "symbol,isin,market_cap_cr,source\n"
            "ALPHA,INE000A01001,1000,source-a\n"
            "ALPHA,INE000A01001,1100,source-b\n",
            encoding="utf-8",
        )
        with self.assertRaises(UpstoxSyncError):
            load_verified_market_caps(path)

    def test_commissioning_cohort_is_deterministic_and_category_covered(self):
        records = []
        for index in range(3):
            records.append(
                InstrumentRecord(
                    f"SUSP{index}", f"KEY-S{index}", Segment.CASH, Decimal("100"),
                    "Unknown", "Unknown", listing_date=date(2020, 1, 1), suspended=True,
                )
            )
        for index in range(2):
            records.append(
                InstrumentRecord(
                    f"MISS{index}", f"KEY-M{index}", Segment.CASH, Decimal("0"),
                    "Unknown", "Unknown", listing_date=date(2020, 1, 1),
                )
            )
        for index in range(5):
            records.append(
                InstrumentRecord(
                    f"IPO{index}", f"KEY-I{index}", Segment.IPO, Decimal("100"),
                    "Unknown", "Unknown", listing_date=date(2026, 1, 1),
                )
            )
        for index in range(10):
            records.append(
                InstrumentRecord(
                    f"FNO{index}", f"KEY-F{index}", Segment.FNO, Decimal("100"),
                    "Unknown", "Unknown", listing_date=date(2020, 1, 1),
                )
            )
        for index in range(30):
            records.append(
                InstrumentRecord(
                    f"CASH{index}", f"KEY-C{index}", Segment.CASH, Decimal("100"),
                    "Unknown", "Unknown", listing_date=date(2020, 1, 1),
                )
            )
        first = select_commissioning_cohort(records, 50, include_symbols=("CASH0",))
        second = select_commissioning_cohort(tuple(reversed(records)), 50, include_symbols=("CASH0",))
        self.assertEqual(
            [member.record.symbol for member in first],
            [member.record.symbol for member in second],
        )
        manifest = commissioning_cohort_manifest(first, requested_size=50, as_of=date(2026, 8, 20))
        self.assertEqual(manifest["cohort_size"], 50)
        self.assertEqual(
            manifest["category_counts"],
            {"cash": 30, "fno": 10, "ipo": 5, "missing_market_cap": 2, "suspended": 3},
        )
        self.assertEqual(len({member.record.symbol for member in first}), 50)


class UpstoxCacheTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.cache = JsonCache(Path(self.temp.name))
        self.start = date(2026, 1, 1)
        self.end = date(2026, 1, 2)
        self.candle = Candle(
            datetime(2026, 1, 2, 15, 30, tzinfo=timezone.utc),
            Decimal("100"),
            Decimal("105"),
            Decimal("99"),
            Decimal("104"),
            Decimal("10000"),
        )
        self.record = InstrumentRecord(
            "ALPHA",
            "NSE_EQ|INE000A01001",
            Segment.CASH,
            Decimal("1000"),
            "Unknown",
            "Unknown",
            isin="INE000A01001",
            instrument_key="NSE_EQ|INE000A01001",
            source="test",
        )

    def tearDown(self):
        self.temp.cleanup()

    def test_network_is_disabled_by_default(self):
        client = FakeClient([self.candle])
        result = sync_daily_candles(
            [self.record],
            start=self.start,
            end=self.end,
            cache=self.cache,
            client=client,
        )
        self.assertEqual(client.calls, 0)
        self.assertEqual(result.failures[0].code, "cache_miss_network_disabled")

    def test_calendar_year_and_chunk_boundaries_are_deterministic(self):
        self.assertEqual(calendar_years_before(date(2024, 2, 29), 6), date(2018, 2, 28))
        self.assertEqual(
            iter_daily_date_chunks(date(2020, 1, 1), date(2020, 1, 3), chunk_days=2),
            ((date(2020, 1, 1), date(2020, 1, 2)), (date(2020, 1, 3), date(2020, 1, 3))),
        )
        self.assertEqual(DAILY_CANDLE_CHUNK_DAYS, 365)

    def test_chunked_fetch_is_resumable_and_cache_metadata_is_verified(self):
        class ChunkClient:
            def __init__(self, fail_on_call=None):
                self.calls = []
                self.fail_on_call = fail_on_call

            def get_daily_candles(self, instrument_key, start, end):
                self.calls.append((instrument_key, start, end))
                if self.fail_on_call == len(self.calls):
                    raise RuntimeError("network failure")
                return [
                    Candle(
                        datetime(start.year, start.month, start.day, 15, 30, tzinfo=timezone.utc),
                        Decimal("100"),
                        Decimal("105"),
                        Decimal("99"),
                        Decimal("104"),
                        Decimal("10000"),
                    )
                ]

        start = date(2020, 1, 1)
        end = date(2020, 1, 3)
        first_client = ChunkClient(fail_on_call=2)
        partial = sync_daily_candles(
            [self.record],
            start=start,
            end=end,
            cache=self.cache,
            client=first_client,
            fetch_network=True,
            captured_at=datetime(2026, 1, 3, tzinfo=timezone.utc),
            chunk_days=1,
        )
        self.assertEqual(partial.network_fetches, 1)
        self.assertEqual(partial.candles_by_symbol, {})
        self.assertEqual(len(first_client.calls), 2)

        second_client = ChunkClient()
        resumed = sync_daily_candles(
            [self.record],
            start=start,
            end=end,
            cache=self.cache,
            client=second_client,
            fetch_network=True,
            captured_at=datetime(2026, 1, 4, tzinfo=timezone.utc),
            chunk_days=1,
        )
        self.assertEqual(resumed.cache_hits, 1)
        self.assertEqual(resumed.network_fetches, 2)
        self.assertEqual(resumed.network_attempts, 2)
        self.assertEqual(len(resumed.candles_by_symbol["ALPHA"]), 3)
        self.assertEqual(second_client.calls[0][1:], (date(2020, 1, 2), date(2020, 1, 2)))
        self.assertEqual(resumed.verified_chunks, 3)

        for chunk_start, chunk_end in iter_daily_date_chunks(start, end, chunk_days=1):
            path = self.cache.candle_path(self.record.instrument_key, chunk_start, chunk_end)
            envelope = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(envelope["schema_version"], 2)
            self.assertEqual(envelope["verification"]["row_count"], 1)
            self.assertTrue(envelope["verification"]["canonical_candles_sha256"])
            self.assertIn("request_url", envelope["verification"])

    def test_invalid_verification_metadata_is_not_reused(self):
        self.cache.write_candles(
            self.record.instrument_key,
            self.start,
            self.end,
            [self.candle],
            captured_at=datetime(2026, 1, 3, tzinfo=timezone.utc),
        )
        path = self.cache.candle_path(self.record.instrument_key, self.start, self.end)
        envelope = json.loads(path.read_text(encoding="utf-8"))
        envelope["verification"]["canonical_candles_sha256"] = "tampered"
        path.write_text(json.dumps(envelope), encoding="utf-8")
        with self.assertRaises(UpstoxSyncError):
            self.cache.read_candles(self.record.instrument_key, self.start, self.end)

    def test_daily_sync_rejects_an_unbounded_date_range(self):
        client = FakeClient([self.candle])
        with self.assertRaises(ValueError):
            sync_daily_candles(
                [self.record],
                start=date(2000, 1, 1),
                end=date(2000, 1, 1).fromordinal(
                    date(2000, 1, 1).toordinal() + 3654
                ),
                cache=self.cache,
                client=client,
            )
        self.assertEqual(client.calls, 0)

    def test_explicit_fetch_writes_reusable_secret_free_cache(self):
        client = FakeClient([self.candle])
        with patch.dict(
            "os.environ", {"UPSTOX_ANALYTICS_TOKEN": "must-not-appear-in-cache"}
        ):
            fetched = sync_daily_candles(
                [self.record],
                start=self.start,
                end=self.end,
                cache=self.cache,
                client=client,
                fetch_network=True,
                captured_at=datetime(2026, 1, 3, tzinfo=timezone.utc),
            )
        self.assertEqual(fetched.network_fetches, 1)
        path = self.cache.candle_path(self.record.instrument_key, self.start, self.end)
        self.assertNotIn("must-not-appear-in-cache", path.read_text(encoding="utf-8"))
        reused = sync_daily_candles(
            [self.record],
            start=self.start,
            end=self.end,
            cache=self.cache,
            client=FakeClient(fail=True),
        )
        self.assertEqual(reused.cache_hits, 1)
        self.assertEqual(reused.candles_by_symbol["ALPHA"], (self.candle,))

    def test_explicit_fetch_revalidates_an_empty_candle_cache(self):
        self.cache.write_candles(
            self.record.instrument_key,
            self.start,
            self.end,
            [],
            captured_at=datetime(2026, 1, 3, tzinfo=timezone.utc),
        )
        client = FakeClient([self.candle])
        result = sync_daily_candles(
            [self.record],
            start=self.start,
            end=self.end,
            cache=self.cache,
            client=client,
            fetch_network=True,
            captured_at=datetime(2026, 1, 4, tzinfo=timezone.utc),
        )
        self.assertEqual(client.calls, 1)
        self.assertEqual(result.network_fetches, 1)
        self.assertEqual(result.empty_cache_revalidation_count, 1)
        self.assertEqual(result.empty_candle_symbol_count, 0)
        self.assertEqual(result.candles_by_symbol["ALPHA"], (self.candle,))

    def test_empty_provider_response_is_reported_without_failing_sync(self):
        result = sync_daily_candles(
            [self.record],
            start=self.start,
            end=self.end,
            cache=self.cache,
            client=FakeClient([]),
            fetch_network=True,
            captured_at=datetime(2026, 1, 4, tzinfo=timezone.utc),
        )
        self.assertEqual(result.failures, ())
        self.assertEqual(result.network_fetches, 1)
        self.assertEqual(result.candles_by_symbol, {"ALPHA": ()})
        self.assertEqual(result.empty_candle_symbol_count, 1)
        self.assertEqual(result.empty_candle_chunk_count, 1)

    def test_fetch_error_does_not_leak_exception_text(self):
        result = sync_daily_candles(
            [self.record],
            start=self.start,
            end=self.end,
            cache=self.cache,
            client=FakeClient(fail=True),
            fetch_network=True,
        )
        self.assertEqual(result.failures[0].code, "upstox_fetch_failed")
        self.assertNotIn("Bearer", repr(result.failures))

    def test_network_attempts_are_reported_when_all_fetches_fail(self):
        result = sync_daily_candles(
            [self.record],
            start=self.start,
            end=self.end,
            cache=self.cache,
            client=FakeClient(fail=True),
            fetch_network=True,
        )
        self.assertEqual(result.network_attempts, 1)
        self.assertEqual(result.network_fetches, 0)

    def test_http_429_retries_with_backoff_then_caches_success(self):
        test_candle = self.candle

        class RateLimitedClient:
            def __init__(self):
                self.calls = 0

            def get_daily_candles(self, instrument_key, start, end):
                self.calls += 1
                if self.calls < 3:
                    raise UpstoxDataAccessError("Upstox GET failed with HTTP 429")
                return [test_candle]

        client = RateLimitedClient()
        result = sync_daily_candles(
            [self.record],
            start=self.start,
            end=self.end,
            cache=self.cache,
            client=client,
            fetch_network=True,
            retry_429=3,
            retry_delay_seconds=0,
            captured_at=datetime(2026, 1, 3, tzinfo=timezone.utc),
        )
        self.assertEqual(client.calls, 3)
        self.assertEqual(result.network_attempts, 3)
        self.assertEqual(result.network_fetches, 1)
        self.assertEqual(result.failures, ())


if __name__ == "__main__":
    unittest.main()
