from __future__ import annotations

import json
from pathlib import Path
import tempfile
import threading
import time
from contextlib import closing
import unittest
from unittest.mock import patch

from ktr_dashboard.fno_reporting import (
    DeliveryError, DryRunTransport, FnoOutbox, TelegramTransport,
    format_signal_messages, write_event_workbook, write_eod_reports,
)


def example_signal(count=2, **overrides):
    chain = [dict(contract_id=f"NSE_OPT|{i:06d}", symbol="NIFTY", kind="index",
                  expiry="2026-09-15", expiry_type="weekly", strike=24000 + i * 50,
                  right="CE" if i % 2 else "PE", lot_size=65, oi=1200 + i,
                  delta_oi=100, delta_oi_pct=9.1, interval_volume=200, volume=600,
                  ltp=120.5, bid=120, ask=121, iv=18.5, greeks={"delta": .4},
                  source_units="contracts", expiry_sessions=1, horizon_fits=False,
                  quality=["expiry does not cover horizon"], evidence="inconclusive",
                  source="fixture", observed_at="2026-09-14T10:05:00+05:30") for i in range(count)]
    signal = dict(event_id="event-123", parent_event_id="zone-7", symbol="NIFTY", kind="index",
                  horizon="intraday", state="EARLY", event="near", observed_at="2026-09-14T10:05:00+05:30",
                  received_at="2026-09-14T10:05:01+05:30", rule_version="test-v1",
                  zone=dict(zone_id="zone-7", side="support", bottom=23900, top=23940,
                            event="near", atr=160, direction="bullish"),
                  matches=chain, captured_chain=chain)
    signal.update(overrides)
    return signal


class FnoMessageTests(unittest.TestCase):
    def test_all_contracts_paginate_below_telegram_limit(self):
        messages = format_signal_messages(example_signal(160))
        self.assertGreater(len(messages), 10)
        self.assertTrue(all(len(text.encode("utf-16-le")) // 2 <= 3900 for text in messages))
        body = "".join(part.split("\n", 1)[1] for part in messages[1:])
        for index in range(160):
            self.assertIn(f"NSE_OPT|{index:06d}", body)
        self.assertIn("captured CE: 80, PE: 80", messages[0])
        self.assertIn("EXPIRY DOES NOT COVER HOLDING HORIZON", body)

    def test_unicode_and_long_quality_not_lost(self):
        signal = example_signal(1)
        signal["matches"][0]["quality"] = ["⚠" + "😀" * 6000]
        messages = format_signal_messages(signal, 1000)
        self.assertTrue(all(len(s.encode("utf-16-le")) // 2 <= 1000 for s in messages))
        self.assertEqual("".join(messages).count("😀"), 6000)

    def test_missing_values_are_not_invented_zero(self):
        signal = example_signal(1)
        signal["matches"][0]["delta_oi"] = None
        self.assertIn("OI change: unavailable", "".join(format_signal_messages(signal)))

    def test_descriptive_strength_and_versioned_material_update_are_displayed(self):
        signal=example_signal(1,state='UPDATED',material_update_thresholds={'version':'material-evidence-v1'},
                              material_evidence_changes=[{'field':'iv','previous':10,'current':20}])
        signal['matches'][0].update(volume_acceleration=2.5,volume_acceleration_status='observed',
                                    oi_concentration_pct=12.5,oi_concentration_scope='captured_symbol_expiry_right',
                                    oi_concentration_status='observed_captured_chain')
        text=''.join(format_signal_messages(signal))
        self.assertIn('Volume acceleration (rate ratio): 2.5',text)
        self.assertIn('Captured expiry/right OI share %: 12.5',text)
        self.assertIn('material-evidence-v1',text)

    def test_zero_match_and_invalid_length(self):
        self.assertIn("Matches: 0", format_signal_messages(example_signal(0))[0])
        with self.assertRaises(ValueError):
            format_signal_messages(example_signal(), 4096)


class FnoWorkbookTests(unittest.TestCase):
    def test_complete_chain_includes_nonmatching_both_sides_and_extra_fields(self):
        from openpyxl import load_workbook
        with tempfile.TemporaryDirectory() as directory:
            signal = example_signal(80)
            signal["matches"] = signal["captured_chain"][:30]
            signal["captured_chain"][0]["provider_note"] = "=HYPERLINK(\"https://bad.example\")"
            signal["captured_chain"][1]["quality"] = ["x" * 35000]
            path = write_event_workbook(signal, Path(directory) / "event.xlsx")
            workbook = load_workbook(path, read_only=True, data_only=False)
            self.assertEqual(len(list(workbook["Matching contracts"].values)), 33)
            rows = list(workbook["Complete chains"].values)
            self.assertEqual(len(rows), 83)
            headers = rows[2]
            self.assertEqual(sum(row[headers.index("Matched")] for row in rows[3:]), 30)
            self.assertTrue(any(row[headers.index("Right")] == "CE" for row in rows[3:]))
            self.assertTrue(any(row[headers.index("Right")] == "PE" for row in rows[3:]))
            self.assertEqual(rows[3][headers.index("Provider Note")], '=HYPERLINK("https://bad.example")')
            cells = list(workbook["Complete chains"].rows)
            self.assertEqual(cells[3][headers.index("Provider Note")].data_type, "s")
            self.assertIn("Overflow", workbook.sheetnames)
            workbook.close()

    def test_eod_categories_and_zero_matches_have_complete_pdf(self):
        from pypdf import PdfReader
        from openpyxl import load_workbook
        with tempfile.TemporaryDirectory() as directory:
            signals = [example_signal(18, horizon="swing"), example_signal(2, symbol="SBIN", horizon="positional")]
            paths = write_eod_reports(signals, "swing", directory, "2026-09-14")
            pdf = PdfReader(paths["pdf"])
            text = "\n".join(page.extract_text() for page in pdf.pages)
            for index in range(18):
                self.assertIn(f"NSE_OPT|{index:06d}", text)
            self.assertNotIn("SBIN", text)
            self.assertGreater(len(pdf.pages), 1)
            empty = write_eod_reports([], "positional", directory, "2026-09-14")
            self.assertIn("No qualifying setups", PdfReader(empty["pdf"]).pages[0].extract_text())
            book = load_workbook(empty["xlsx"], read_only=True)
            self.assertEqual(len(list(book["Matching contracts"].values)), 3)
            book.close()


class FnoOutboxTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.directory = Path(self.temp.name)
        self.now = [1000.0]
        self.box = FnoOutbox(self.directory / "outbox.db", clock=lambda: self.now[0], min_send_interval=0)

    def tearDown(self):
        self.box.close()
        self.temp.cleanup()

    def writer(self, signal, path):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"fixture workbook")
        return path

    def test_blocked_build_does_not_block_new_immediate_delivery(self):
        transport=DryRunTransport()
        self.box.queue_signal(example_signal(),self.directory)
        self.box.drain_delivery(transport,max_jobs=1)
        entered=threading.Event();release=threading.Event();errors=[]
        def slow_writer(signal,path):
            entered.set()
            if not release.wait(5):raise RuntimeError('test builder wait timeout')
            return self.writer(signal,path)
        def build():
            try:
                with closing(FnoOutbox(self.directory/'outbox.db',clock=lambda:self.now[0],min_send_interval=0)) as worker:
                    worker.drain_builds(max_jobs=1,workbook_writer=slow_writer)
            except Exception as error:errors.append(error)
        thread=threading.Thread(target=build)
        thread.start()
        try:
            self.assertTrue(entered.wait(3))
            self.assertEqual(sum(r['kind']=='artifact' and r['status']=='sending' for r in self.box.status()),1)
            self.box.queue_signal(example_signal(event_id='second-event',symbol='NEW-FIRST-TEXT'),self.directory)
            started=time.perf_counter()
            self.box.drain_delivery(transport,max_jobs=1)
            self.assertLess(time.perf_counter()-started,1)
            self.assertIn('NEW-FIRST-TEXT',transport.deliveries[-1]['text'])
            self.assertFalse(release.is_set())
            self.assertEqual(sum(r['kind']=='artifact' and r['status']=='sending' for r in self.box.status()),1)
        finally:
            release.set();thread.join(5)
        self.assertFalse(thread.is_alive())
        self.assertEqual(errors,[])
        self.box.drain_delivery(transport,max_jobs=100)
        self.box.drain_builds(max_jobs=100,workbook_writer=self.writer)
        self.box.drain_delivery(transport,max_jobs=100)
        self.assertTrue(all(r['status']=='sent' for r in self.box.status()))

    def test_claim_filter_and_owner_scoped_recovery_preserve_other_worker(self):
        self.box.queue_signal(example_signal(),self.directory)
        self.box.drain_delivery(DryRunTransport(),max_jobs=1)
        with closing(FnoOutbox(self.directory/'outbox.db',clock=lambda:self.now[0],min_send_interval=0)) as builder:
            claimed=builder._claim(('artifact','eod','prepare_document'))
            self.assertEqual(claimed['kind'],'artifact')
            self.assertIsNone(self.box._claim(('artifact',)))
            sending=self.box._claim(('text','document'))
            self.assertEqual(sending['kind'],'text')
            self.assertEqual(self.box.recover_interrupted(kinds=('artifact',),owner_id=self.box.worker_id),0)
            self.assertEqual(self.box.recover_interrupted(kinds=('artifact',),owner_id=builder.worker_id),1)
            self.assertEqual(next(r for r in self.box.status() if r['job_id']==sending['job_id'])['status'],'sending')
            self.assertEqual(self.box.recover_interrupted(owner_id=self.box.worker_id),1)
            self.assertEqual(next(r for r in self.box.status() if r['job_id']==sending['job_id'])['status'],'unknown')

    def test_oversized_document_preparation_never_runs_in_network_lane(self):
        path=self.directory/'large.xlsx'
        with path.open('wb') as stream:stream.truncate(49_000_001)
        self.box.queue_document(path,'large-event')
        transport=DryRunTransport()
        with patch.object(self.box,'_split_document',side_effect=AssertionError('network lane must not split')):
            self.box.drain_delivery(transport,max_jobs=10)
        self.assertEqual(transport.deliveries,[])
        self.assertEqual(self.box.status()[0]['kind'],'prepare_document')
        self.box.drain_builds(max_jobs=1)
        self.assertEqual(self.box.counts().get('sent'),1)
        self.assertTrue(any(r['kind']=='document' for r in self.box.status()))

    def test_duplicate_enqueue_and_all_symbols_have_accounted_jobs(self):
        transport = DryRunTransport()
        for index in range(22):
            signal = example_signal(3, event_id=f"event-{index}", symbol=f"STOCK-{index}")
            first = self.box.queue_signal(signal, self.directory)
            self.assertEqual(self.box.queue_signal(signal, self.directory), first)
        counts = self.box.drain(transport, max_jobs=1000, workbook_writer=self.writer)
        self.assertEqual(counts, {"sent": len(self.box.status())})
        self.assertEqual(sum(d["kind"] == "document" for d in transport.deliveries), 22)
        self.assertEqual(len({j["event_id"] for j in self.box.status()}), 22)

    def test_summary_delivers_before_slow_or_failing_workbook(self):
        transport = DryRunTransport()
        self.box.queue_signal(example_signal(), self.directory)
        def failing_writer(signal, path):
            self.assertGreater(len(transport.deliveries), 0)
            raise RuntimeError("secret-token-should-not-appear")
        counts = self.box.drain(transport, workbook_writer=failing_writer)
        self.assertEqual(counts["pending"], 1)
        self.assertNotIn("secret-token", json.dumps(self.box.status()))
        self.box.close()
        self.now[0] += 30
        self.box = FnoOutbox(self.directory / "outbox.db", clock=lambda: self.now[0], min_send_interval=0)
        self.box.drain(transport, workbook_writer=self.writer)
        self.assertTrue(all(row["status"] == "sent" for row in self.box.status()))
        self.assertEqual(sum(d["kind"] == "document" for d in transport.deliveries), 1)

    def test_429_global_backoff_and_then_recovery(self):
        class Limited(DryRunTransport):
            def send_text(self, text):
                raise DeliveryError("rate_limited", retry_after=25)
        self.box.queue_signal(example_signal(), self.directory)
        self.box.drain(Limited(), workbook_writer=self.writer)
        jobs = self.box.status()
        self.assertEqual(sum(row["attempts"] for row in jobs), 1)
        self.assertEqual(max(row["next_attempt_at"] for row in jobs), 1025)
        transport = DryRunTransport()
        self.box.drain(transport, workbook_writer=self.writer)
        self.assertEqual(transport.deliveries, [])
        self.now[0] = 1025
        self.box.drain(transport, workbook_writer=self.writer)
        self.assertTrue(all(row["status"] == "sent" for row in self.box.status()))

    def test_uncertain_send_is_held_without_automatic_retry(self):
        class Uncertain(DryRunTransport):
            def send_text(self, text):
                raise TimeoutError("token-containing-url")
        group = self.box.queue_signal(example_signal(), self.directory)
        self.box.drain(Uncertain())
        self.assertEqual(self.box.counts().get("unknown"), 1)
        transport = DryRunTransport()
        self.now[0] += 10000
        self.box.drain(transport, workbook_writer=self.writer)
        self.assertEqual(transport.deliveries, [])
        self.box.resolve_unknown(group + ":text:0", delivered=True)
        self.box.drain(transport, workbook_writer=self.writer)
        self.assertTrue(all(row["status"] == "sent" for row in self.box.status()))

    def test_restart_does_not_repeat_inflight_send(self):
        self.box.queue_signal(example_signal(), self.directory)
        first = self.box._claim()
        self.assertEqual(first["kind"], "text")
        self.assertEqual(self.box.recover_interrupted(), 1)
        self.assertEqual(self.box.counts().get("unknown"), 1)

    def test_attempt_limit_exposes_failed_artifacts(self):
        self.box.queue_signal(example_signal(), self.directory)
        def bad(signal, path):
            raise RuntimeError("broken")
        for _ in range(8):
            self.box.drain(DryRunTransport(), workbook_writer=bad)
            self.now[0] += 1000
        row = next(r for r in self.box.status() if r["kind"] == "artifact")
        self.assertEqual(row["status"], "failed")
        self.assertEqual(row["attempts"], 5)

    def test_pacing_does_not_block_artifact_build(self):
        self.box.min_send_interval = 1.1
        self.box.queue_signal(example_signal(), self.directory)
        transport = DryRunTransport()
        self.box.drain(transport, workbook_writer=self.writer)
        self.assertEqual(len(transport.deliveries), 1)
        self.assertEqual(next(r for r in self.box.status() if r["kind"] == "artifact")["status"], "sent")
        self.now[0] += 2
        self.box.drain(transport, workbook_writer=self.writer)
        self.assertEqual(len(transport.deliveries), 2)

    def test_supergroup_twenty_per_minute_pacing_survives_restart(self):
        transport=TelegramTransport('fixture-token','-100123456789')
        self.assertEqual(transport.minimum_send_interval,3.05)
        self.assertEqual(TelegramTransport('fixture-token','123').minimum_send_interval,1.05)
        self.assertEqual(TelegramTransport('fixture-token','@unresolved').minimum_send_interval,3.05)
        calls=[]
        for index in range(21):
            self.box.queue_signal(example_signal(0,event_id=f'group-event-{index}'),self.directory)
        with patch.object(transport,'_request',side_effect=lambda *args: calls.append(self.now[0]) or str(len(calls))):
            self.box.drain_delivery(transport)
            self.assertEqual(calls,[1000.0])  # An idle group gets the first message immediately.
            for index in range(1,20):
                self.now[0]=1000+index*3.051
                self.box.drain_delivery(transport)
            self.assertEqual(len(calls),20)
            self.box.close()
            self.box=FnoOutbox(self.directory/'outbox.db',clock=lambda:self.now[0],min_send_interval=0)
            self.now[0]=1060
            self.box.drain_delivery(transport)
            self.assertEqual(len(calls),20)
            self.now[0]=1061.02
            self.box.drain_delivery(transport)
            self.assertEqual(len(calls),21)
        self.assertTrue(all(sum(start<=at<start+60 for at in calls)<=20 for start in calls))

    def test_network_claim_reserves_persisted_slot_even_without_success(self):
        self.box.queue_signal(example_signal(0,event_id='first'),self.directory)
        self.box.queue_signal(example_signal(0,event_id='second'),self.directory)
        self.box._configure_transport_pacing(TelegramTransport('fixture','-100123'))
        first=self.box._claim(('text','document'))
        self.assertIsNotNone(first)
        with closing(FnoOutbox(self.directory/'outbox.db',clock=lambda:self.now[0],min_send_interval=0)) as other:
            self.assertIsNone(other._claim(('text','document')))
            other.recover_interrupted(kinds=('text','document'),owner_id=self.box.worker_id)
            self.assertEqual(next(row for row in other.status() if row['job_id']==first['job_id'])['status'],'unknown')
            self.now[0]+=3.06
            self.assertIsNotNone(other._claim(('text','document')))

    def test_stricter_group_policy_respects_previous_private_pacing_slot(self):
        self.box.queue_signal(example_signal(0,event_id='first'),self.directory)
        self.box.queue_signal(example_signal(0,event_id='second'),self.directory)
        private=TelegramTransport('fixture','123')
        group=TelegramTransport('fixture','-100123')
        with patch.object(private,'send_text',return_value='private-first'):
            self.box.drain_delivery(private,max_jobs=1)
        self.now[0]+=1.1
        with patch.object(group,'send_text',return_value='group-second') as send:
            self.box.drain_delivery(group,max_jobs=1)
            send.assert_not_called()
            self.now[0]+=2
            self.box.drain_delivery(group,max_jobs=1)
            send.assert_called_once()

    def test_fresh_first_message_beats_continuations_within_group_interval(self):
        transport=TelegramTransport('fixture','-100123')
        self.box.queue_signal(example_signal(2,event_id='existing'),self.directory)
        texts=[]
        with patch.object(transport,'send_text',side_effect=lambda text:texts.append(text) or str(len(texts))):
            self.box.drain_delivery(transport)
            self.now[0]+=0.1
            self.box.queue_signal(example_signal(0,event_id='new',symbol='NEW-IMMEDIATE'),self.directory)
            self.now[0]+=3.0
            self.box.drain_delivery(transport)
        self.assertEqual(len(texts),2)
        self.assertIn('NEW-IMMEDIATE',texts[1])

    def test_queue_eod_empty_report_is_accounted(self):
        transport = DryRunTransport()
        self.box.queue_eod([], "swing", self.directory, "2026-09-14")
        self.box.drain(transport)
        self.assertEqual(sum(d["kind"] == "document" for d in transport.deliveries), 2)
        self.assertEqual(self.box.counts(), {"sent": 4})

    def test_eod_coverage_failures_and_revisions_are_not_hidden(self):
        transport = DryRunTransport()
        failures = [{"symbol": f"MISSING-{index}", "reason": "no daily bar"} for index in range(70)]
        first = self.box.queue_eod([], "swing", self.directory, "2026-09-14", coverage_failures=failures, revision=1)
        self.box.drain(transport, max_jobs=1000)
        all_text = "\n".join(d.get("text", "") for d in transport.deliveries)
        self.assertIn("INCOMPLETE COVERAGE", all_text)
        for index in range(70): self.assertIn(f"MISSING-{index}", all_text)
        second = self.box.queue_eod([], "swing", self.directory, "2026-09-14", coverage_failures=[], revision=2)
        self.assertNotEqual(first, second)
        from openpyxl import load_workbook
        workbook_path = next(Path(d["path"]) for d in transport.deliveries if d["kind"] == "document" and str(d["path"]).endswith(".xlsx"))
        workbook = load_workbook(workbook_path, read_only=True)
        self.assertEqual(len(list(workbook["Coverage"].values)), 73)
        workbook.close()

    def test_outbound_errors_and_repr_never_leak_token(self):
        from urllib.error import URLError
        token = "SECRET_DO_NOT_LOG"
        transport = TelegramTransport(token, "123")
        self.assertNotIn(token, repr(transport))
        with patch("ktr_dashboard.fno_reporting.urlopen", side_effect=URLError("https://" + token)):
            with self.assertRaises(DeliveryError) as caught:
                transport.send_text("test")
        self.assertNotIn(token, str(caught.exception))
        self.assertTrue(caught.exception.ambiguous)


if __name__ == "__main__":
    unittest.main()
