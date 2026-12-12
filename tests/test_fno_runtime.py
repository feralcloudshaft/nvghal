# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
"""Service-level coverage, including causal clocks and durable reconciliation."""
from datetime import datetime, timedelta, timezone
from contextlib import closing, ExitStack
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from ktr_dashboard.fno_runtime import CandleAssembler, FnoService, completed_weekly, load_config, read_status, calculation_fingerprint, migrate_prelaunch
from ktr_dashboard.fno_zones import Bar, ZoneConfig, ZoneEngine
from ktr_dashboard.fno_core import IST, SessionCalendar, FnoStore, canonical, identity
from dataclasses import asdict
import json


class FnoRuntimeTests(unittest.TestCase):
    def test_prelaunch_migration_preserves_raw_records_and_aliases_zones(self):
        with tempfile.TemporaryDirectory() as directory:
            config=load_config()
            config['parquet_enabled']=False
            config['zone'].update(pivot_length=2,atr_length=3,use_guard=False)
            old={**config,'rule_version':'fno-zones-broad-v1'}
            engine=ZoneEngine('X','1d',ZoneConfig(**config['zone']))
            with closing(FnoStore(Path(directory)/'fno.sqlite3')) as store:
                store.put_meta('config_hash',identity(old))
                for day,price in zip((7,8,9,10,11),(10,11,15,12,11)):
                    bar=Bar(datetime(2026,9,day,15,35,tzinfo=IST),price,price+1,price-1,price)
                    payload={**asdict(bar),'timestamp':bar.timestamp.isoformat(),'symbol':'X','timeframe':'1d'}
                    store.append('bar',identity(['X','1d',bar.timestamp.isoformat()]),payload,bar.timestamp.isoformat())
                    for event in engine.update(bar):
                        payload=json.loads(canonical(event)); payload['version']='pine-confirmed-v1'
                        if event.zone_id:
                            payload['zone_id']=f'X:1d:{event.side}:{event.pivot_at.isoformat()}'
                        store.append('zone',identity(['v1',event.id]),payload,bar.timestamp.isoformat())
                originals=store.records('bar'),store.records('zone')
            with self.assertRaisesRegex(ValueError,'unversioned'):
                FnoService(directory,config)
            receipt=migrate_prelaunch(directory,config)
            self.assertEqual(receipt['status'],'completed')
            self.assertEqual(receipt['legacy_zone_versions'],['pine-confirmed-v1'])
            self.assertTrue(any(r['legacy_zone_id']!=r['canonical_zone_id'] for r in receipt['zone_aliases']))
            with closing(FnoService(directory,config)) as service:
                self.assertEqual((service.store.records('bar'),service.store.records('zone')),originals)
                self.assertEqual(service.engine('X','1d').zones,engine.zones)
                self.assertEqual(service.store.meta('calculation_fingerprint'),calculation_fingerprint())
                self.assertFalse(service.store.records('signal'))
            self.assertEqual(migrate_prelaunch(directory,config)['migration_id'],receipt['migration_id'])

    def test_calculation_guard_and_used_cohort_migration_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            config=load_config(); config['parquet_enabled']=False
            with closing(FnoService(directory,config)) as service:
                service.store.put_meta('calculation_fingerprint',{'sha256':'other-code'})
                service.store.save_state('observed',{'state':'EARLY'})
            with self.assertRaisesRegex(ValueError,'Calculation code changed'):
                FnoService(directory,config)
            with self.assertRaisesRegex(ValueError,'no signals'):
                migrate_prelaunch(directory,config)

    def test_dated_cash_cutoff_excludes_cas_indications(self):
        post=datetime(2026,8,3,15,tzinfo=IST)
        assembler=CandleAssembler(15)
        for minute in range(15):
            assembler.tick('SBIN',100,post+timedelta(minutes=minute))
        assembler.tick('SBIN',999,post+timedelta(minutes=16))
        flushed=assembler.flush(post+timedelta(minutes=16))
        self.assertEqual(len(flushed),1)
        self.assertEqual(flushed[0][1].timestamp,post+timedelta(minutes=15))
        self.assertEqual(flushed[0][1].high,100)
        old=CandleAssembler(15)
        old.tick('SBIN',100,datetime(2026,7,31,15,16,tzinfo=IST))
        self.assertEqual(old.active['SBIN']['end'].strftime('%H:%M'),'15:30')
        derivatives=CandleAssembler(15,segment='derivatives')
        derivatives.tick('OPT',100,post+timedelta(minutes=36))
        self.assertEqual(derivatives.active['OPT']['end'].strftime('%H:%M'),'15:40')
        unknown=CandleAssembler(15,segment='index')
        unknown.tick('NIFTY',100,post)
        self.assertFalse(unknown.active)
        self.assertEqual(unknown.diagnostics[-1]['reason'],'session_timing_unverified')

    def test_config_defaults_are_independent(self):
        first = load_config()
        original = first["zone"]["pivot_length"]
        first["zone"]["pivot_length"] = original + 1
        self.assertEqual(load_config()["zone"]["pivot_length"], original)

    def test_candles_align_to_exchange_open_and_discard_gaps(self):
        assembler = CandleAssembler(15)
        start = datetime(2026, 9, 14, 9, 15, tzinfo=IST)
        self.assertIsNone(assembler.tick("SBIN", 100, start))
        for minute in range(1,15):
            self.assertIsNone(assembler.tick("SBIN", 103, start + timedelta(minutes=minute)))
        bar=assembler.tick("SBIN",102,start+timedelta(minutes=15))
        self.assertEqual(bar.timestamp,start+timedelta(minutes=15))
        self.assertEqual((bar.open,bar.high,bar.low,bar.close),(100,103,100,103))
        bar = assembler.tick("SBIN", 102, start + timedelta(minutes=48))
        self.assertIsNone(bar)
        flushed = assembler.flush(start + timedelta(hours=1))
        self.assertFalse(flushed)
        self.assertTrue(any(d['reason']=='partial_bar_discarded' for d in assembler.diagnostics))

    def test_reconnect_and_midinterval_start_are_partial(self):
        assembler=CandleAssembler(15)
        start=datetime(2026,9,14,9,15,tzinfo=IST)
        for minute in range(2,15):
            assembler.tick('X',100,start+timedelta(minutes=minute))
        self.assertIsNone(assembler.tick('X',100,start+timedelta(minutes=15)))
        for minute in range(16,30):
            assembler.tick('X',100,start+timedelta(minutes=minute))
        assembler.mark_gap(reason='reconnect')
        self.assertIsNone(assembler.tick('X',100,start+timedelta(minutes=30)))

    def test_flush_retains_continuity_without_boundary_trade(self):
        assembler=CandleAssembler(15)
        start=datetime(2026,9,14,9,15,tzinfo=IST)
        assembler.tick('X',100,start)
        for minute in range(15):
            assembler.tick('X',100,start+timedelta(minutes=minute,seconds=30))
        self.assertEqual(len(assembler.flush(start+timedelta(minutes=15))),1)
        for minute in range(15,30):
            assembler.tick('X',100,start+timedelta(minutes=minute,seconds=10))
        self.assertEqual(len(assembler.flush(start+timedelta(minutes=30))),1)
        assembler.mark_gap(reason='disconnected')
        for minute in range(30,45):
            assembler.tick('X',100,start+timedelta(minutes=minute,seconds=10))
        self.assertFalse(assembler.flush(start+timedelta(minutes=45)))

    def test_weekly_never_exposes_current_incomplete_week(self):
        bars = [Bar(datetime(2026, 9, day, 15, 30, tzinfo=IST), 100, 110, 90, 101, 10)
                for day in (7, 8, 9, 10, 11, 14, 15)]
        weekly = completed_weekly(bars, datetime(2026, 9, 15, 16, tzinfo=IST))
        self.assertEqual(len(weekly), 1)
        self.assertEqual(weekly[0].timestamp.day, 11)
        self.assertEqual(weekly[0].volume, 50)

    def test_read_status_missing_project_does_not_create_files(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "not-created"
            with patch.dict("os.environ", {}, clear=True):
                result = read_status(root)
            self.assertFalse(result["live_ready"])
            self.assertIn("broker_credentials_missing", result["failures"])
            self.assertFalse(root.exists())

    def service(self, directory):
        config = load_config()
        config["parquet_enabled"] = False
        return FnoService(directory, config)

    def test_chain_cannot_use_underlying_price_from_future(self):
        with tempfile.TemporaryDirectory() as directory, closing(self.service(directory)) as service:
            now = datetime(2026, 9, 14, 5, tzinfo=timezone.utc)
            service.prices["SBIN"] = (100, now + timedelta(seconds=30))
            snapshot = dict(source="fixture", observed_at=now.isoformat(), received_at=now.isoformat(),
                            quotes=[dict(contract_id="c", symbol="SBIN", oi=100, volume=10)])
            with patch.object(service, "evaluate", return_value=[]) as evaluate:
                service.chain(snapshot)
                self.assertEqual(evaluate.call_count, 0)

    def test_old_tick_cannot_be_retimestamped_to_fresh_chain(self):
        with tempfile.TemporaryDirectory() as directory, closing(self.service(directory)) as service:
            now = datetime(2026, 9, 14, 5, tzinfo=timezone.utc)
            service.latest["SBIN"] = dict(source="fixture", observed_at=now.isoformat(), received_at=now.isoformat(), quotes=[])
            with patch.object(service, "evaluate", return_value=[]) as evaluate:
                service.tick("SBIN", 100, now - timedelta(minutes=10))
                for call in evaluate.call_args_list:
                    self.assertLessEqual(call.args[3], now - timedelta(minutes=10))

    def test_completed_bars_survive_restart_without_duplicate_zones(self):
        with tempfile.TemporaryDirectory() as directory:
            service = self.service(directory)
            bar = Bar(datetime(2026, 9, 14, 10, tzinfo=IST), 100, 101, 99, 100)
            service.bar("SBIN", "15m", bar, evaluate=False)
            service.bar("SBIN", "15m", bar, evaluate=False)
            service.close()
            with closing(self.service(directory)) as restored:
                self.assertEqual(len(restored.engine("SBIN", "15m").bars), 1)
                self.assertEqual(len(restored.store.records("bar")), 1)

    def test_bar_availability_and_restart_order(self):
        with tempfile.TemporaryDirectory() as directory:
            first=Bar(datetime(2026,9,14,10,tzinfo=IST),100,101,99,100)
            second=Bar(first.timestamp+timedelta(minutes=15),100,102,99,101)
            with closing(self.service(directory)) as service:
                with self.assertRaises(ValueError):
                    service.bar('X','15m',first,evaluate=False,available_at=first.timestamp-timedelta(seconds=1))
                # Acquisition may run out of order across retries; restored
                # completed candles are ordered by market time, not fetch time.
                service.bar('X','15m',first,evaluate=False,available_at=first.timestamp+timedelta(hours=2))
                service.bar('X','15m',second,evaluate=False,available_at=second.timestamp+timedelta(minutes=1))
                rows=service.store.db.execute("SELECT available_at FROM fno_records WHERE kind='bar' ORDER BY available_at").fetchall()
                self.assertEqual(rows[-1][0],(first.timestamp+timedelta(hours=2)).astimezone(timezone.utc).isoformat())
            with closing(self.service(directory)) as restored:
                self.assertEqual([b.timestamp for b in restored.engine('X','15m').bars],[first.timestamp,second.timestamp])

    def test_tick_separates_source_and_receipt(self):
        with tempfile.TemporaryDirectory() as directory, closing(self.service(directory)) as service:
            source=datetime(2026,9,14,5,tzinfo=timezone.utc)
            receipt=source+timedelta(seconds=2)
            with patch.object(service,'evaluate',return_value=[]) as evaluate:
                service.tick('X',100,source,received_at=receipt)
                self.assertEqual(evaluate.call_args.args[3],receipt)
                self.assertEqual(service.prices['X'][1],source)
                evaluate.reset_mock()
                service.tick('X',100,source,received_at=source+timedelta(minutes=2))
                evaluate.assert_not_called()

    def test_daily_corrections_rebuild_zones_weekly_and_restore(self):
        with tempfile.TemporaryDirectory() as directory:
            config=load_config()
            config['parquet_enabled']=False
            config['zone'].update(pivot_length=2,atr_length=3,use_guard=False)
            values=[]
            for day,price in zip((7,8,9,10,11,14),(10,11,15,12,11,11)):
                values.append(Bar(datetime(2026,9,day,15,35,tzinfo=IST),price,price+1,price-1,price,100))
            now=datetime(2026,9,14,16,20,tzinfo=IST)
            with closing(FnoService(directory,config)) as service:
                for bar in values:
                    service.bar('X','1d',bar,evaluate=False)
                for week in completed_weekly(values,now):
                    service.bar('X','1w',week,evaluate=False,available_at=now)
                original_bars=service.store.records('bar')
                original_zones=service.store.records('zone')
                changed=Bar(values[2].timestamp,15,20,14,15,100)
                rid=service.correct_bar('X','1d',changed,available_at=now)
                values[2]=changed
                changed=Bar(values[4].timestamp,11,13,10,12,100)
                service.correct_bar('X','1d',changed,available_at=now)
                changed=Bar(values[4].timestamp,11,13,10,11.5,100)
                service.correct_bar('X','1d',changed,available_at=now)
                values[4]=changed
                self.assertIsNone(service.correct_bar('X','1d',changed,available_at=now+timedelta(seconds=1)))
                self.assertEqual(service.store.records('bar'),original_bars)
                self.assertEqual(service.store.records('zone'),original_zones)
                self.assertTrue(service.store.records('zone_revision'))
                self.assertTrue(all(r['revision_available_at']==now.astimezone(timezone.utc).isoformat() for r in service.store.records('zone_revision')))
                reference=ZoneEngine('X','1d',ZoneConfig(**config['zone']))
                for bar in values:
                    reference.update(bar)
                self.assertEqual(service.engine('X','1d').zones,reference.zones)
                self.assertEqual(service.engine('X','1w').bars[-1].high,20)
                self.assertEqual(service.engine('X','1w').bars[-1].close,11.5)
                version=dict(service._engine_revision)
                with self.assertRaises(ValueError):
                    service.correct_bar('X','1d',values[4],available_at=values[4].timestamp-timedelta(seconds=1))
            with closing(FnoService(directory,config)) as restored:
                self.assertEqual(restored.engine('X','1d').zones,reference.zones)
                self.assertEqual(restored.engine('X','1w').bars[-1].close,11.5)
                self.assertEqual(restored._engine_revision,version)

    def test_reconcile_does_not_duplicate_queued_signal_with_context(self):
        try:
            from test_fno_reporting import example_signal
        except ImportError:
            from tests.test_fno_reporting import example_signal
        with tempfile.TemporaryDirectory() as directory, closing(self.service(directory)) as service:
            signal = example_signal()
            now = datetime.fromisoformat(signal["observed_at"])
            service.config['session_times']={now.date().isoformat():{'index':{'open':'09:15','continuous_close':'15:30','final_close':'15:35','source':'test-fixture-not-production-timing'}}}
            before_time = (now - timedelta(minutes=5)).isoformat()
            service.store.ingest(dict(source="fixture", observed_at=before_time, received_at=before_time,
                quotes=[dict(q, oi=q["oi"]-100, volume=q["volume"]-200, observed_at=before_time)
                        for q in signal["captured_chain"]]))
            service.latest["NIFTY"] = dict(source="fixture", observed_at=now.isoformat(), received_at=now.isoformat(), quotes=signal["captured_chain"])
            with patch.object(service.engine("NIFTY", "15m"), "observe", return_value=[signal["zone"]]):
                generated = service.evaluate("NIFTY", "intraday", 23950, now)
            self.assertEqual(len(generated), 1)
            self.assertIn("context", service.store.records("signal")[0])
            self.assertEqual(generated[0]['context']['underlying_price'],23950)
            self.assertEqual(generated[0]['context']['evaluated_at'],now.astimezone(timezone.utc).isoformat())
            before = len(service.outbox.status())
            service.reconcile_delivery()
            self.assertEqual(len(service.outbox.status()), before)

    def test_eod_corrections_include_unchanged_rows_and_missing_coverage(self):
        try:
            from test_fno_reporting import example_signal
        except ImportError:
            from tests.test_fno_reporting import example_signal
        with tempfile.TemporaryDirectory() as directory, closing(self.service(directory)) as service, ExitStack() as stack:
            now=datetime(2026,9,14,16,15,tzinfo=IST)
            service.config['session_times']={now.date().isoformat():{'index':{'open':'09:15','continuous_close':'15:30','final_close':'15:35','source':'test-fixture-not-production-timing'}}}
            sessions=[(now-timedelta(days=n)).date() for n in range(30) if (now-timedelta(days=n)).weekday()<5]
            service.calendar=SessionCalendar(sessions)
            service.observer.calendar=service.calendar
            zone=example_signal()['zone']
            current=[]
            for symbol in ('A','B','MISSING'):
                q=dict(example_signal()['captured_chain'][0],symbol=symbol,contract_id=symbol,observed_at=now.isoformat())
                current.append(q)
                if symbol=='MISSING': continue
                for count in range(1,6):
                    day=service.calendar.previous(now.date(),count)
                    clock=datetime.combine(day,datetime.min.time(),IST).replace(hour=15,minute=40)
                    service.store.ingest(dict(source='fixture',observed_at=clock.isoformat(),received_at=clock.isoformat(),
                        quotes=[dict(q,oi=1000,volume=100,observed_at=clock.isoformat())]))
                service.bar(symbol,'1d',Bar(now.replace(hour=15,minute=30),23950,23960,23940,23950),evaluate=False,available_at=now)
                stack.enter_context(patch.object(service.engine(symbol,'1d'),'observe',return_value=[dict(zone,zone_id=symbol)]))
            service.chain(dict(source='fixture',observed_at=now.isoformat(),received_at=now.isoformat(),quotes=current),evaluate=False)
            with patch.object(service.outbox,'queue_eod',side_effect=RuntimeError('simulated append-before-queue crash')):
                with self.assertRaises(RuntimeError):
                    service.eod(now)
            self.assertEqual(len(service.store.records('eod_report')),1)
            service.reconcile_delivery()
            self.assertEqual(service.eod(now+timedelta(seconds=1)),{'swing':2,'positional':2})
            original_count=len(service.outbox.status())
            self.assertEqual(service.eod(now+timedelta(seconds=2)),{})
            self.assertEqual(len(service.outbox.status()),original_count)
            newer=now+timedelta(minutes=1)
            updated=dict(current[0],oi=1300,observed_at=newer.isoformat())
            service.chain(dict(source='fixture',observed_at=newer.isoformat(),received_at=newer.isoformat(),quotes=[updated]),evaluate=False)
            self.assertEqual(service.eod(newer),{'swing':2,'positional':2})
            reports=service.store.records('eod_report')
            changed=[r for r in reports if r['revision']==2]
            self.assertEqual(len(changed),2)
            for report in changed:
                self.assertEqual({s['symbol'] for s in report['signals']},{'A','B'})
                self.assertEqual(report['coverage_failures'],[{'symbol':'MISSING','reason':'missing_completed_daily_bar'}])
            before=len(service.outbox.status())
            service.reconcile_delivery()
            self.assertEqual(len(service.outbox.status()),before)

    def test_demo_labels_fixtures_and_covers_all_three_horizons(self):
        from ktr_dashboard.fno_core import FnoStore
        from ktr_dashboard.fno_runtime import demo
        with tempfile.TemporaryDirectory() as directory:
            with patch("ktr_dashboard.fno_runtime.FnoStore", side_effect=lambda path, parquet=None: FnoStore(path)), \
                 patch("ktr_dashboard.fno_reporting.write_event_workbook", return_value=Path(directory)/"sample.xlsx"), \
                 patch("ktr_dashboard.fno_reporting.write_eod_reports", return_value={}):
                result = demo(directory)
            self.assertIn("SYNTHETIC_FIXTURE", result["mode"])
            self.assertFalse(result["real_telegram_sent"])
            self.assertEqual(result["symbols"], 9)
            self.assertEqual(result["signals"], 27)
            self.assertEqual(result["matching_contract_rows"], 9*3*26)


if __name__ == "__main__":
    unittest.main()
