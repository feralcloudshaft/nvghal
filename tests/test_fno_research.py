# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
from datetime import date, datetime, timedelta, timezone
import csv
import json
import hashlib
from pathlib import Path
import sqlite3
import tempfile
import unittest

from ktr_dashboard.fno_core import FnoStore, identity, IST, session_schedule
from ktr_dashboard.fno_research import (
    add_months, fixed_contract_outcomes, freeze_forward_cohort,
    run_price_study, walk_forward_windows,
)
from ktr_dashboard.fno_zones import ZoneConfig


class ResearchTests(unittest.TestCase):
    def test_calendar_months_and_purged_windows(self):
        self.assertEqual(add_months(date(2024, 1, 31), 1), date(2024, 2, 29))
        days = [date(2020, 1, 1) + timedelta(days=i) for i in range(6*365)]
        sessions = [d for d in days if d.weekday() < 5]
        result = walk_forward_windows(sessions)
        self.assertTrue(result["windows"])
        holdout = set(result["holdout"])
        for window in result["windows"]:
            train, val, test = [set(window[k]) for k in ("train", "validation", "test")]
            self.assertFalse(train & val or train & test or val & test)
            self.assertFalse((train | val | test) & holdout)
            for before, after in ((train, val), (val, test)):
                a, b = date.fromisoformat(max(before)), date.fromisoformat(min(after))
                self.assertGreaterEqual(sum(a < s < b for s in sessions), 15)

    def test_cohort_requires_actual_commissioning_evidence(self):
        dates=[f"2026-09-{d:02}" for d in (7,8,9,10,11,14)]
        cfg={"pivot_length":10,"session_calendar":dates}
        rows=[]
        with tempfile.TemporaryDirectory() as temp:
            store=FnoStore(Path(temp)/'commission.sqlite3')
            try:
                for day in dates[:5]:
                    schedule=session_schedule(day)
                    stamp=schedule.final_close_at.isoformat()
                    slots=[schedule.open_at+timedelta(minutes=5*n) for n in range(77)]
                    snapshot_ids=[]
                    for slot in slots:
                        snap_at=(slot+timedelta(seconds=1)).isoformat()
                        snapshot_ids.append(store.ingest({'source':'upstox','observed_at':snap_at,'received_at':snap_at,
                                                         'quotes':[{'contract_id':'C','oi':100,'volume':20}]}))
                    payload={'session':day,'data_mode':'live','source':'upstox','config_hash':identity(cfg),
                             'expected_cycles':77,'completed_cycles':77,'full_session_observed':True,
                             'completed_cycle_slots':[slot.isoformat() for slot in slots],
                             'cycle_receipts':[{'started_at':slot.isoformat(),'completed_at':(slot+timedelta(seconds=1)).isoformat(),'complete':True,'snapshot_ids':[sid]} for slot,sid in zip(slots,snapshot_ids)],
                             'metrics_complete':True,'qualifying_session':True,'coverage_failures':[],
                             'stale_required_signals':0,'max_feed_lag_seconds':1,'max_first_dispatch_latency_seconds':2,
                             'latency_samples':1,'collected_from':schedule.open_at.isoformat(),
                             'collected_to':stamp,'snapshot_ids':snapshot_ids}
                    rid=identity(payload)
                    store.append('commissioning_session',rid,payload,stamp)
                    rows.append({'session':day,'receipt_id':rid})
                self.assertFalse(freeze_forward_cohort(cfg,rows,'2026-09-14')['commissioning_passed'])
                result=freeze_forward_cohort(cfg,rows,'2026-09-14',evidence_store=store)
                self.assertTrue(result['commissioning_passed'],result['commissioning_failures'])
                self.assertEqual(result['end_date_exclusive'],'2026-12-14')
                self.assertFalse(result['completed_three_months'])
                # Future audit clocks cannot make future/unavailable receipts valid.
                limited=freeze_forward_cohort(cfg,rows,'2026-09-14',evidence_store=store,
                                              as_of=datetime(2026,9,10,tzinfo=timezone.utc))
                self.assertFalse(limited['commissioning_passed'])
                missing=[*rows[:-1],{'session':dates[4],'receipt_id':'not-a-real-receipt'}]
                self.assertFalse(freeze_forward_cohort(cfg,missing,'2026-09-14',evidence_store=store)['commissioning_passed'])
                cfg['pivot_length']=4
                self.assertEqual(result['configuration']['pivot_length'],10)
                self.assertFalse(freeze_forward_cohort(cfg,rows,'2026-09-14',evidence_store=store)['commissioning_passed'])
            finally:
                store.close()

    def test_fixed_contract_quotes_respect_receipt_and_identity(self):
        with tempfile.TemporaryDirectory() as temp:
            store = FnoStore(Path(temp) / "quotes.sqlite3")
            t0 = datetime(2026, 9, 1, 4, tzinfo=timezone.utc)
            def add(minutes, premium, received=None, contract="A"):
                observed = t0 + timedelta(minutes=minutes)
                store.ingest(dict(source="test", observed_at=observed.isoformat(),
                                  received_at=(t0+timedelta(minutes=received if received is not None else minutes)).isoformat(),
                                  quotes=[dict(contract_id=contract, oi=1, volume=2, ltp=premium)]))
            add(0, 1)  # Same-time quote cannot become an entry.
            add(1, 100)
            add(5, 900, contract="B")
            add(5, 110, received=20)
            add(6, 105)
            result = fixed_contract_outcomes(store, "A", "test", t0.isoformat(), [5, 15], (t0+timedelta(minutes=10)).isoformat())
            self.assertAlmostEqual(result[0]["premium_change_pct"], 5)
            self.assertEqual(result[0]["exit_target_lag_seconds"], 60)
            self.assertEqual(result[1]["status"], "insufficient_history")
            store.close()

    def test_price_study_next_open_causality_and_complete_outputs(self):
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / "prices.sqlite3"
            conn = sqlite3.connect(source)
            conn.executescript("CREATE TABLE instruments(id INTEGER PRIMARY KEY,symbol TEXT,segment TEXT,metadata_json TEXT);"
                               "CREATE TABLE candles(instrument_id INTEGER,timeframe TEXT,timestamp TEXT,open TEXT,high TEXT,low TEXT,close TEXT,volume TEXT);")
            conn.executemany("INSERT INTO instruments VALUES(?,?,?,?)", [(1,"ABC","cash",'{"fno_eligible":true}'), (2,"DEF","cash",'{"fno_eligible":true}'), (3,"NO","cash",'{}')])
            prices = [10, 11, 15, 12, 11, 17, 18, 16, 14, 20, 18, 17, 16, 15, 14, 13, 12, 11, 10, 11, 12, 13, 14, 15, 16]
            for instrument in (1, 2, 3):
                for i, p in enumerate(prices):
                    day = date(2026, 1, 1) + timedelta(days=i)
                    high = 15.9 if i == 4 else p+1
                    conn.execute("INSERT INTO candles VALUES(?,?,?,?,?,?,?,?)", (instrument, "1d", day.isoformat(),p,high,p-1,p,100))
            conn.commit(); conn.close()
            before = source.read_bytes()
            result = run_price_study(source, Path(temp)/"study", "2026-01-01", "2026-01-25",
                                     config=ZoneConfig(pivot_length=2,atr_length=3,use_guard=False))
            self.assertEqual(source.read_bytes(), before)
            self.assertEqual(result['start_fingerprint']['source_sqlite_sha256'],hashlib.sha256(before).hexdigest())
            self.assertTrue(Path(result['paths']['start_receipt']).exists())
            self.assertEqual(set(result['start_fingerprint']['code_files']),{'fno_zones.py','fno_research.py','fno_core.py'})
            self.assertEqual(result["symbols"], 2)
            with open(result["paths"]["events"], newline="") as f:
                events = list(csv.DictReader(f))
            with open(result["paths"]["outcomes"], newline="") as f:
                outcomes = list(csv.DictReader(f))
            self.assertEqual(len(events), result["events"])
            self.assertEqual(len(outcomes), len(events)*7)
            self.assertEqual({e["symbol"] for e in events}, {"ABC", "DEF"})
            for event in events:
                self.assertGreaterEqual(event["decision_at"], event["zone_confirmed_at"])
                if event["decision_at"] == event["zone_confirmed_at"]:
                    self.assertNotEqual(event["event"], "rejection")
                if event["entry_session"]:
                    self.assertGreater(event["entry_session"], event["decision_at"][:10])
            first = events[0]
            one = next(x for x in outcomes if x["event_id"] == first["event_id"] and x["horizon_sessions"] == "1")
            # Fixture next open == next close: one-session return must be zero,
            # even where signal close to next open contains a large gap.
            self.assertAlmostEqual(float(one["directional_close_change_pct"]), 0)
            self.assertIn("survivorship", result["gates"]["historical_membership"])
            self.assertTrue(any(x["status"] == "right_censored" for x in outcomes))
            self.assertTrue(result['coverage'][0]['unknown_session_times'])
            eligible_day=events[0]['decision_at'][:10]
            historical=run_price_study(source,Path(temp)/'historical-presence','2026-01-01','2026-01-25',
                config=ZoneConfig(pivot_length=2,atr_length=3,use_guard=False),
                membership={'calendar_source':'synthetic dated option archive','sessions':{eligible_day:{'stock_symbols':['NO']}}})
            with open(historical['paths']['events'],newline='') as stream:
                historic_events=list(csv.DictReader(stream))
            self.assertTrue(historic_events)
            self.assertEqual({r['symbol'] for r in historic_events},{'NO'})
            self.assertEqual({r['decision_at'][:10] for r in historic_events},{eligible_day})
            with sqlite3.connect(source) as connection:
                connection.execute("UPDATE candles SET timestamp=date(timestamp,'+208 days')")
            connection.close()
            dated=run_price_study(source,Path(temp)/'dated','2026-07-28','2026-08-21',
                                   config=ZoneConfig(pivot_length=2,atr_length=3,use_guard=False))
            with open(dated['paths']['events'],newline='') as stream:
                dated_events=list(csv.DictReader(stream))
            regular_after=[r for r in dated_events if r['decision_at'][:10]>='2026-08-03' and datetime.fromisoformat(r['decision_at']).weekday()<5]
            self.assertTrue(regular_after)
            self.assertTrue(all('T15:35:00' in r['decision_at'] for r in regular_after))
            special=[r for r in dated_events if datetime.fromisoformat(r['decision_at']).weekday()>=5]
            self.assertTrue(all('T23:59:59.999999' in r['decision_at'] for r in special))


if __name__ == "__main__":
    unittest.main()
