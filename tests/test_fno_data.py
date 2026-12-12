# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
"""Read-only provider invariants, real binary formats, and no-truncation coverage."""
import asyncio
from datetime import date
import gzip
import json
import os
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch

from ktr_dashboard.fno_data import (
    CoverageError, DhanFnoClient, FnoDataError, ReadOnlyHTTP, UpstoxFnoClient,
    StreamChainBook, UpstoxStreamChainBook, chain_with_fallback, contract_id,
    normalize_dhan_chain, normalize_dhan_master, normalize_units, normalize_upstox_chain,
    normalize_upstox_master, parse_dhan_packets, parse_nse_eod,
    parse_upstox_v3, select_contract_universe, stream_upstox,
    subscription_batches, upstox_feed_message_type, validate_data_url,
)

NOW = "2026-09-11T09:00:00+00:00"
UNITS = {"oi": "underlying_quantity", "volume": "underlying_quantity", "prev_oi": "underlying_quantity"}


def master_row(right="CE", expiry="2026-09-29", kind="EQUITY", token="123"):
    return {"segment": "NSE_FO", "instrument_type": right, "underlying_symbol": "ACME" if kind == "EQUITY" else "INDEX",
            "underlying_key": "NSE_EQ|ACME" if kind == "EQUITY" else "NSE_INDEX|Index", "underlying_type": kind,
            "weekly": False, "expiry": expiry, "strike_price": 100, "lot_size": 50, "tick_size": 5,
            "instrument_key": "NSE_FO|" + token, "exchange_token": token}


def contracts():
    return normalize_upstox_master([master_row(), master_row("PE", token="124")])


def upstox_chain():
    return {"status": "success", "data": [{"expiry": "2026-09-29", "strike_price": 100,
            "underlying_key": "NSE_EQ|ACME", "underlying_spot_price": 100,
            "call_options": {"instrument_key": "NSE_FO|123", "market_data": {"oi": 1000, "volume": 500, "prev_oi": 900, "ltp": 10, "bid_price": 9, "ask_price": 11}, "option_greeks": {"iv": 20, "delta": .5}},
            "put_options": {"instrument_key": "NSE_FO|124", "market_data": {"oi": 2000, "volume": 600, "prev_oi": 1800, "ltp": 8}}}]}


class FakeHTTP:
    def __init__(self, data=None, error=None):
        self.data, self.error, self.calls = data, error, []

    def request(self, method, url, *, headers, payload=None):
        self.calls.append((method, url, payload))
        if self.error:
            raise self.error
        return self.data


class FnoMasterTests(unittest.TestCase):
    def test_distinct_dhan_chains_share_floor_without_slowing_history(self):
        clock = [100.0]
        sent = []
        def sleep(seconds):
            clock[0] += seconds
        class Response:
            def __init__(self, url): self.url = url
            def __enter__(self): return self
            def __exit__(self, *args): pass
            def geturl(self): return self.url
            def read(self): return b'{}'
        class Opener:
            def open(self, request, **kwargs):
                sent.append(clock[0])
                return Response(request.full_url)
        client = ReadOnlyHTTP(sleep=sleep, retries=0)
        client._opener = Opener()
        with patch('ktr_dashboard.fno_data.time.monotonic', side_effect=lambda: clock[0]):
            for route, payload in [('optionchain', {'UnderlyingScrip': 13}),
                                   ('optionchain', {'UnderlyingScrip': 25}),
                                   ('charts/historical', {'securityId': '1'}),
                                   ('charts/historical', {'securityId': '2'}),
                                   ('optionchain/expirylist', {'UnderlyingScrip': 27})]:
                client.request('POST', 'https://api.dhan.co/v2/' + route, headers={}, payload=payload)
        self.assertAlmostEqual(sent[1] - sent[0], 3.1)
        self.assertAlmostEqual(sent[2] - sent[1], .21)
        self.assertAlmostEqual(sent[3] - sent[2], .21)
        self.assertAlmostEqual(sent[4] - sent[1], 3.1)

    def test_dhan_detailed_master_uses_explicit_expiry_and_underlying_ids(self):
        row = {"EXCH_ID": "NSE", "SEGMENT": "D", "INSTRUMENT": "OPTIDX", "OPTION_TYPE": "CE",
               "SECURITY_ID": "123", "UNDERLYING_SECURITY_ID": "26000", "UNDERLYING_SYMBOL": "NIFTY",
               "SM_EXPIRY_DATE": "2026-09-29", "STRIKE_PRICE": "25000", "LOT_SIZE": "65", "TICK_SIZE": "0.05", "EXPIRY_FLAG": "M"}
        index = {"EXCH_ID": "NSE", "SEGMENT": "I", "INSTRUMENT": "INDEX",
                 "SYMBOL_NAME": "NIFTY", "UNDERLYING_SYMBOL": "NIFTY", "SECURITY_ID": "13"}
        meta = normalize_dhan_master([row, index], as_of=date(2026, 9, 11))[0]
        self.assertEqual(meta["expiry_type"], "monthly")
        self.assertEqual(meta["underlying_security_id"], "13")
        self.assertEqual(meta["underlying_segment"], "IDX_I")
        self.assertEqual(meta["contract_id"], "NIFTY|2026-09-29|25000|CE")
        self.assertEqual(meta["underlying_exchange_security_id"], "26000")
        self.assertTrue(meta["underlying_id_resolved"])
        unresolved = normalize_dhan_master([row], as_of=date(2026, 9, 11))[0]
        self.assertFalse(unresolved["underlying_id_resolved"])
        coverage = select_contract_universe([unresolved], date(2026, 9, 11))
        self.assertTrue(any("IDX_I" in str(x) for x in coverage["coverage_failures"]))
        with self.assertRaises(CoverageError):
            normalize_dhan_master([row, index, dict(index, SECURITY_ID="99")])

    def test_identity_retains_expiry_and_right_without_float_format_drift(self):
        self.assertEqual(contract_id("acme", "2026-09-29", "100.000", "CE"), "ACME|2026-09-29|100|CE")
        self.assertNotEqual(contract_id("ACME", "2026-10-27", 100, "CE"), contract_id("ACME", "2026-09-29", 100, "CE"))

    def test_master_does_not_infer_index_expiry_weekday(self):
        raw = master_row(kind="INDEX")
        result = normalize_upstox_master([raw])[0]
        self.assertEqual(result["expiry_type"], "unknown")
        self.assertEqual(result["tick_size_unit"], "provider_native_unqualified")
        self.assertIsNone(result["valid_from"])
        result = normalize_upstox_master([raw], expiry_calendar={"INDEX|2026-09-29": "monthly"}, tick_size_divisor=100)[0]
        self.assertEqual(result["expiry_type"], "monthly")
        self.assertEqual(result["tick_size"], .05)

    def test_dated_index_futures_classify_coincident_monthly_options(self):
        raw = master_row(kind="INDEX")
        future = dict(raw, instrument_type="FUT", strike_price=0)
        result = normalize_upstox_master([raw, future])[0]
        self.assertEqual(result["expiry_type"], "monthly")
        self.assertEqual(result["expiry_type_evidence"], "dated_monthly_future_contract")

    def test_duplicate_master_identity_fails_instead_of_last_write_wins(self):
        with self.assertRaises(CoverageError):
            normalize_upstox_master([master_row(), master_row(token="999")])

    def test_universe_retains_all_strikes_sides_and_unknown_index_expiries(self):
        rows = []
        for month in (9, 10, 11, 12):
            for right in ("CE", "PE"):
                for strike in range(80, 121):
                    rows.append(dict(master_row(right, f"2026-{month:02}-25", token=str(len(rows))), strike_price=strike))
        rows.append(master_row(kind="INDEX", token="7777"))
        selected = select_contract_universe(normalize_upstox_master(rows), date(2026, 9, 11))
        self.assertEqual(selected["contract_count"], 3 * 2 * 41 + 1)
        self.assertIn("INDEX", selected["symbols"])
        self.assertEqual(selected["coverage_failures"][0]["reason"], "unclassified_expiry_retained")

    def test_lot_metadata_required_and_nonnumeric_rejected(self):
        with self.assertRaises(CoverageError):
            normalize_upstox_master([dict(master_row(), lot_size=0)])
        with self.assertRaises(FnoDataError):
            normalize_upstox_master([dict(master_row(), strike_price=float("nan"))])


class FnoRestTests(unittest.TestCase):
    def test_chain_preserves_both_sides_normalized_units_and_receipt_proxy(self):
        result = normalize_upstox_chain(upstox_chain(), contracts(), received_at=NOW, source_units=UNITS)
        self.assertTrue(result["complete"])
        self.assertEqual([r["right"] for r in result["quotes"]], ["CE", "PE"])
        self.assertEqual(result["quotes"][0]["oi_contracts"], 20)
        self.assertEqual(result["quotes"][0]["timestamp_basis"], "receipt_proxy")
        self.assertIsNone(result["quotes"][1]["bid"])

    def test_unknown_units_never_assume_contracts(self):
        quote = normalize_upstox_chain(upstox_chain(), contracts(), received_at=NOW)["quotes"][0]
        self.assertEqual(quote["source_units"]["oi"], "unknown")
        self.assertIsNone(quote["oi_contracts"])
        mixed = normalize_units({"oi": 500, "volume": 12, "lot_size": 50}, {"oi": "underlying_quantity", "volume": "contracts"})
        self.assertEqual((mixed["oi_contracts"], mixed["volume_contracts"]), (10, 12))

    def test_missing_contracts_are_accounted_for(self):
        raw = upstox_chain()
        del raw["data"][0]["put_options"]
        snapshot = normalize_upstox_chain(raw, contracts(), received_at=NOW)
        self.assertFalse(snapshot["complete"])
        self.assertEqual(snapshot["missing_contract_ids"], ["ACME|2026-09-29|100|PE"])

    def test_identity_mismatch_and_duplicate_are_errors(self):
        raw = upstox_chain()
        raw["data"][0]["expiry"] = "2026-10-27"
        with self.assertRaises(CoverageError):
            normalize_upstox_chain(raw, contracts())
        raw = upstox_chain()
        raw["data"] *= 2
        with self.assertRaises(CoverageError):
            normalize_upstox_chain(raw, contracts())

    def test_dhan_chain_preserves_missing_fields_and_source(self):
        raw = {"status": "success", "data": {"last_price": 100, "oc": {"100.000000": {
            "ce": {"security_id": 123, "oi": 500, "volume": 120, "last_price": 8, "previous_oi": 300},
            "pe": {"security_id": 124, "oi": 0, "volume": 0}}}}}
        snapshot = normalize_dhan_chain(raw, contracts(), received_at=NOW, source_units=UNITS)
        self.assertEqual(len(snapshot["quotes"]), 2)
        self.assertIsNone(snapshot["quotes"][0]["iv"])
        self.assertEqual(snapshot["source"], "dhan")

    def test_transport_is_allowlisted_and_exception_secrets_are_suppressed(self):
        for method, url in [("POST", "https://api.upstox.com/v2/order/place"), ("GET", "http://api.dhan.co/v2/profile"),
                            ("GET", "https://api.dhan.co.evil/v2/profile"), ("GET", "https://api.dhan.co/v2/profile?token=secret")]:
            with self.assertRaises(FnoDataError):
                validate_data_url(method, url)
        with patch.dict(os.environ, {"UPSTOX_ANALYTICS_TOKEN": "secret-value"}):
            client = UpstoxFnoClient(FakeHTTP(error=RuntimeError("url?token=secret-value")))
            with self.assertRaises(FnoDataError) as captured:
                client.chain("NSE_EQ|ACME", "2026-09-29", contracts())
            self.assertNotIn("secret", str(captured.exception))

    def test_client_reads_gzip_master_and_does_not_need_credentials(self):
        transport = FakeHTTP(gzip.compress(json.dumps([master_row()]).encode()))
        self.assertEqual(len(UpstoxFnoClient(transport).instrument_master()), 1)
        self.assertEqual(transport.calls[0][0], "GET")

    def test_fallback_requires_new_baseline_and_retains_coverage(self):
        result = chain_with_fallback(lambda: {"complete": False}, lambda: {"source": "dhan", "complete": True})
        self.assertTrue(result["source_switch_requires_new_baseline"])
        self.assertEqual(result["fallback_reason"], "primary_incomplete")

    def test_history_is_bounded_and_utc_normalized(self):
        client = UpstoxFnoClient(FakeHTTP({"status": "success", "data": {"candles": [["2026-09-11T09:15:00+05:30", 100, 102, 99, 101, 50, 1000]]}}))
        with patch.dict(os.environ, {"UPSTOX_ANALYTICS_TOKEN": "test-token"}):
            rows = client.history("NSE_EQ|ACME", "2026-09-01", "2026-09-11", unit="minutes", interval=15)
        self.assertEqual(rows[0]["timestamp"], "2026-09-11T03:45:00+00:00")
        with self.assertRaises(FnoDataError):
            client.history("NSE_EQ|ACME", "2025-09-01", "2026-09-11", unit="minutes", interval=15)

    def test_dhan_history_preserves_arrays_and_inclusive_date_contract(self):
        raw = {"timestamp": [1789096500], "open": [100], "high": [102], "low": [99], "close": [101], "volume": [500]}
        transport = FakeHTTP(raw)
        client = DhanFnoClient(transport)
        with patch.dict(os.environ, {"DHAN_ACCESS_TOKEN": "test", "DHAN_CLIENT_ID": "1"}):
            values = client.history("13", "IDX_I", "INDEX", "2026-09-11", "2026-09-11")
        self.assertEqual(values[0]["close"], 101)
        self.assertEqual(transport.calls[0][2]["toDate"], "2026-09-12")
        raw["high"] = []
        with patch.dict(os.environ, {"DHAN_ACCESS_TOKEN": "test", "DHAN_CLIENT_ID": "1"}), self.assertRaises(FnoDataError):
            client.history("13", "IDX_I", "INDEX", "2026-09-11", "2026-09-11")

    def test_authorization_rejects_foreign_websocket_hosts(self):
        client = UpstoxFnoClient(FakeHTTP({"status": "success", "data": {"authorized_redirect_uri": "wss://upstox.com.evil/steal"}}))
        with patch.dict(os.environ, {"UPSTOX_ANALYTICS_TOKEN": "test-token"}), self.assertRaises(FnoDataError):
            client.authorize_stream()


class FnoStreamTests(unittest.TestCase):
    def test_real_dhan_full_header_alias_retains_provenance_and_strict_bounds(self):
        raw = (Path(__file__).parent/'fixtures/fno/dhan-full-declared70-actual162.bin').read_bytes()
        packet = parse_dhan_packets(raw, received_at=NOW)[0]
        self.assertEqual(packet['security_id'], '44184')
        self.assertEqual(packet['declared_packet_length'], 70)
        self.assertEqual(packet['packet_length'], 162)
        self.assertEqual(packet['fields'], {'ltp':0.0, 'volume':0, 'oi':0, 'bid':0.0, 'ask':0.0})
        self.assertEqual(packet['quality_flags'], ['dhan_full_declared70_actual162'])
        oi = struct.pack('<BHBII',5,12,2,44184,0)
        combined = parse_dhan_packets(oi + raw + oi + raw, received_at=NOW)
        self.assertEqual([p['packet_type'] for p in combined], [5,8,5,8])
        for malformed in (raw[:70], raw[:-1], raw+b'abc'):
            with self.subTest(length=len(malformed)), self.assertRaises(FnoDataError):
                parse_dhan_packets(malformed)
        for segment, length in ((1,70),(2,71),(0,70)):
            malformed = bytearray(raw)
            struct.pack_into('<BHBI',malformed,0,8,length,segment,44184)
            with self.subTest(segment=segment,length=length), self.assertRaises(FnoDataError):
                parse_dhan_packets(bytes(malformed))

    def test_full_dhan_packet_offsets_and_concatenated_oi(self):
        raw = bytearray(162)
        struct.pack_into("<BHBI", raw, 0, 8, 162, 2, 123)
        struct.pack_into("<fHI", raw, 8, 12.5, 50, 1789117200)
        struct.pack_into("<I", raw, 22, 1000)
        struct.pack_into("<I", raw, 34, 1500)
        struct.pack_into("<ff", raw, 74, 12.4, 12.6)
        oi = struct.pack("<BHBII", 5, 12, 2, 123, 1600)
        packets = parse_dhan_packets(bytes(raw) + oi, received_at=NOW)
        self.assertEqual(packets[0]["fields"], {"ltp": 12.5, "volume": 1000, "oi": 1500, "bid": packets[0]["fields"]["bid"], "ask": packets[0]["fields"]["ask"]})
        self.assertAlmostEqual(packets[0]["fields"]["bid"], 12.4, places=4)
        self.assertEqual(packets[1]["fields"], {"oi": 1600})
        self.assertEqual(packets[0]["timestamp_basis"], "receipt_proxy")

    def test_malformed_binary_fails_closed(self):
        with self.assertRaises(FnoDataError):
            parse_dhan_packets(b"abc")
        with self.assertRaises(FnoDataError):
            parse_dhan_packets(struct.pack("<BHBI", 8, 8, 2, 123))

    def test_subscription_capacity_and_batching_never_truncate(self):
        rows = [{"ExchangeSegment": "NSE_FNO", "SecurityId": str(i)} for i in range(5001)]
        groups = subscription_batches(rows)
        self.assertEqual(len(groups), 2)
        self.assertEqual(sum(batch["InstrumentCount"] for group in groups for batch in group), 5001)
        self.assertTrue(all(batch["InstrumentCount"] <= 100 for group in groups for batch in group))
        with self.assertRaises(CoverageError):
            subscription_batches(rows, max_connections=1)

    def test_indices_use_ticker_without_changing_complete_connection_accounting(self):
        rows = [{'ExchangeSegment':segment,'SecurityId':str(number)}
                for segment in ('IDX_I','NSE_EQ','NSE_FNO') for number in range(101)]
        groups = subscription_batches(rows,per_connection=250)
        self.assertEqual(len(groups),2)
        self.assertEqual(sum(b['InstrumentCount'] for group in groups for b in group),303)
        captured = []
        for group in groups:
            self.assertLessEqual(sum(b['InstrumentCount'] for b in group),250)
            for batch in group:
                self.assertLessEqual(batch['InstrumentCount'],100)
                for instrument in batch['InstrumentList']:
                    expected = 15 if instrument['ExchangeSegment']=='IDX_I' else 21
                    self.assertEqual(batch['RequestCode'],expected)
                    captured.append((instrument['ExchangeSegment'],instrument['SecurityId']))
        self.assertEqual(len(set(captured)),303)

    def test_stream_updates_do_not_refresh_unrelated_fields(self):
        raw = {"status": "success", "data": {"oc": {"100": {"ce": {"security_id": 123, "oi": 1000, "volume": 500, "last_price": 10}}}}}
        book = StreamChainBook(contracts(), source_units=UNITS)
        book.seed(normalize_dhan_chain(raw, contracts(), received_at=NOW, source_units=UNITS))
        book.update({"security_id": "123", "exchange_segment": 2, "received_at": "2026-09-11T09:02:00+00:00", "fields": {"ltp": 11},
                     "declared_packet_length":70,"packet_length":162,"quality_flags":["dhan_full_declared70_actual162"]})
        snapshot = book.snapshot(at="2026-09-11T09:02:00+00:00")
        self.assertIn("oi", snapshot["quotes"][0]["stale_fields"])
        self.assertNotIn("ltp", snapshot["quotes"][0]["stale_fields"])
        self.assertFalse(snapshot["complete"])
        self.assertEqual(snapshot['quotes'][0]['feed_packet_metadata']['declared_packet_length'],70)
        self.assertIn('dhan_full_declared70_actual162',snapshot['quotes'][0]['quality_flags'])

    def test_upstox_protobuf_schema_and_values(self):
        message_type = upstox_feed_message_type()
        payload = message_type(type=1, currentTs=1789117200000)
        entry = payload.feeds.add(key="NSE_FO|123")
        market = entry.value.fullFeed.marketFF
        market.ltpc.ltp = 12.5
        market.ltpc.ltt = 1789117199000
        market.oi, market.vtt, market.iv = 1500, 500, 20
        market.optionGreeks.delta = .5
        depth = market.marketLevel.bidAskQuote.add(bidP=12.4, askP=12.6)
        packets = parse_upstox_v3(payload.SerializeToString(), received_at=NOW)
        self.assertEqual(packets[0]["fields"]["oi"], 1500)
        self.assertEqual(packets[0]["fields"]["volume"], 500)
        self.assertEqual(packets[0]["fields"]["greeks"]["delta"], .5)
        self.assertEqual(packets[0]["timestamp_basis"], "provider_message_time")

    def test_upstox_independent_wire_fixture_ticker(self):
        # Independent wire encoding: Response.feeds2 -> map key1/value2 -> Feed.ltpc1 -> LTPC.ltp1.
        key = b"NSE_EQ|ACME"
        ltpc = b"\x09" + struct.pack("<d", 100.5)
        feed = b"\x0a" + bytes([len(ltpc)]) + ltpc
        entry = b"\x0a" + bytes([len(key)]) + key + b"\x12" + bytes([len(feed)]) + feed
        wire = b"\x08\x01\x12" + bytes([len(entry)]) + entry
        parsed = parse_upstox_v3(wire, received_at=NOW)[0]
        self.assertEqual(parsed["instrument_key"], "NSE_EQ|ACME")
        self.assertEqual(parsed["fields"]["ltp"], 100.5)
        self.assertNotIn("oi", parsed["fields"])

    def test_upstox_stream_book_preserves_contract_and_freshness(self):
        book = UpstoxStreamChainBook(contracts(), source_units=UNITS)
        book.seed(normalize_upstox_chain(upstox_chain(), contracts(), received_at=NOW, source_units=UNITS))
        book.update({"instrument_key": "NSE_FO|123", "fields": {"ltp": 11}, "observed_at": "2026-09-11T09:02:00+00:00", "received_at": "2026-09-11T09:02:00+00:00"})
        self.assertEqual(book.snapshot(at="2026-09-11T09:02:00+00:00")["quotes"][0]["stale_fields"], ["oi", "volume"])
        with self.assertRaises(FnoDataError):
            book.seed({"source": "dhan", "quotes": []})

    def test_upstox_stream_rejects_capacity_before_connecting(self):
        async def run():
            async for _ in stream_upstox([f"NSE_FO|{n}" for n in range(2001)]):
                pass
        with self.assertRaises(CoverageError):
            asyncio.run(run())


class FnoArchiveTests(unittest.TestCase):
    def test_accelerated_actual_expiry_preserves_distinct_original_contracts(self):
        text = "FinInstrmTp,TckrSymb,XpryDt,FininstrmActlXpryDt,FinInstrmId,StrkPric,OptnTp,TradDt,OpnIntrst,TtlTradgVol\nSTO,IDFC,2024-10-31,2024-10-09,109762,121,CE,2024-10-07,1000,20\nSTO,IDFC,2024-11-28,2024-10-09,114424,121,CE,2024-10-07,2000,30\n"
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "fo.csv"
            path.write_text(text)
            records = parse_nse_eod(path)
            self.assertEqual([q["contract_id"] for q in records], ["IDFC|2024-10-31|121|CE", "IDFC|2024-11-28|121|CE"])
            self.assertEqual([q["expiry"] for q in records], ["2024-10-09", "2024-10-09"])
            self.assertEqual([q["exchange_instrument_id"] for q in records], ["109762", "114424"])
            self.assertEqual([q["oi"] for q in records], [1000, 2000])
            self.assertTrue(all(q["expiry_adjusted_from_nominal"] for q in records))
            # The same contract remains identifiable before the announcement.
            path.write_text(text.replace(",2024-10-09,109762,", ",2024-10-31,109762,").replace(",2024-10-09,114424,", ",2024-11-28,114424,"))
            before = parse_nse_eod(path)
            self.assertEqual([q["contract_id"] for q in before], [q["contract_id"] for q in records])

    def test_udiff_actual_expiry_dated_lot_and_futures_monthly_evidence(self):
        text = "FinInstrmTp,TckrSymb,XpryDt,FininstrmActlXpryDt,StrkPric,OptnTp,TradDt,OpnIntrst,TtlTradgVol,ClsPric,NewBrdLotQty\nIDO,INDEX,2026-09-29,2026-09-28,100,PE,2026-09-11,1000,20,8,65\nIDF,INDEX,2026-09-29,2026-09-28,0,XX,2026-09-11,1000,20,100,65\n"
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "fo.csv"
            path.write_text(text)
            record = parse_nse_eod(path)[0]
        self.assertEqual(record["expiry"], "2026-09-28")
        self.assertEqual(record["nominal_expiry"], "2026-09-29")
        self.assertEqual(record["lot_size"], 65)
        self.assertEqual(record["expiry_type"], "monthly")
        self.assertEqual(record["expiry_type_evidence"], "dated_monthly_future_contract")
        self.assertEqual(record["source_units"]["oi"], "unknown")

    def test_legacy_eod_contract_units_differ_from_oi_and_future_is_ignored(self):
        text = "INSTRUMENT,SYMBOL,EXPIRY_DT,STRIKE_PR,OPTION_TYP,TIMESTAMP,OPEN_INT,CONTRACTS,CLOSE,CHG_IN_OI\nOPTSTK,ACME,29-Sep-2026,100,CE,11-Sep-2026,1500,12,10,500\nFUTSTK,ACME,29-Sep-2026,0,XX,11-Sep-2026,1500,12,100,500\n"
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "fo.csv"
            path.write_text(text)
            records = parse_nse_eod(path)
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["source_units"], {"oi": "underlying_quantity", "volume": "contracts", "prev_oi": "unknown"})
        self.assertIsNone(records[0]["observed_at"])
        self.assertIsNone(records[0]["lot_size"])

    def test_udiff_unknown_units_and_duplicate_sessions_fail(self):
        text = "FinInstrmTp,TckrSymb,XpryDt,StrkPric,OptnTp,TradDt,OpnIntrst,TtlTradgVol,ClsPric\nIDO,INDEX,2026-09-29,100,PE,2026-09-11,1000,20,8\n"
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "fo.csv"
            path.write_text(text)
            records = parse_nse_eod(path)
            self.assertEqual(records[0]["kind"], "index")
            self.assertEqual(records[0]["source_units"]["oi"], "unknown")
            path.write_text(text + text.splitlines()[1] + "\n")
            with self.assertRaises(CoverageError):
                parse_nse_eod(path)


if __name__ == "__main__":
    unittest.main()
