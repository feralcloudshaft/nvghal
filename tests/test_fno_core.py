# free signals: https://194-242-56-10.sslip.io/m/gh
import tempfile
import unittest
from datetime import datetime, timedelta, timezone, date
from pathlib import Path
from unittest.mock import patch

from ktr_dashboard.fno_core import FnoStore, ObservationEngine, SessionCalendar, build_evidence, session_schedule, session_close_at, closing_observation, IST


class CoreTests(unittest.TestCase):
    def test_dated_closes_and_unknown_special_sessions(self):
        before=date(2026,7,31)
        after=date(2026,8,3)
        self.assertEqual(session_close_at(before).strftime('%H:%M'),'15:30')
        self.assertEqual(session_close_at(after).strftime('%H:%M'),'15:40')
        cash=session_schedule(after,'cash_fno')
        self.assertEqual(cash.continuous_close_at.strftime('%H:%M'),'15:15')
        self.assertEqual(cash.final_close_at.strftime('%H:%M'),'15:35')
        self.assertFalse(closing_observation({},after,datetime(2026,8,3,15,30,tzinfo=IST)))
        self.assertTrue(closing_observation({},after,datetime(2026,8,3,15,40,tzinfo=IST)))
        self.assertIsNone(session_schedule(after,'index'))
        special=date(2026,11,8)
        self.assertIsNone(session_schedule(special))
        override={special.isoformat():{'derivatives':{'open':'18:00','continuous_close':'19:00','final_close':'19:00','source':'test-only-verified-fixture'}}}
        self.assertEqual(session_close_at(special,overrides=override).strftime('%H:%M'),'19:00')
        self.assertFalse(closing_observation({'eod_status':'final','trade_date':special.isoformat()},special,datetime(2026,11,8,20,tzinfo=IST)))

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = FnoStore(Path(self.tmp.name) / 'fno.sqlite3')
        self.now = datetime(2026, 9, 14, 5, 0, tzinfo=timezone.utc)
        self.calendar = SessionCalendar([date(2026, 9, 1) + timedelta(days=n) for n in range(60) if (date(2026, 9, 1) + timedelta(days=n)).weekday() < 5])
        self.zone = {'zone_id': 'S1', 'side': 'support', 'bottom': 99, 'top': 100, 'atr': 2, 'event': 'at', 'direction': 'bullish'}

    def tearDown(self):
        self.store.close(); self.tmp.cleanup()

    def snap(self, now, oi=110, volume=50, count=1, **changes):
        quotes = []
        for n in range(count):
            q = dict(contract_id=f'X|2026-09-29|{100+n}|CE', symbol='X', kind='stock', expiry='2026-09-29', expiry_type='monthly', strike=100+n, right='CE', lot_size=100, oi=oi, volume=volume, bid=2, ask=2.2, ltp=2.1, source_units='contracts')
            q.update(changes); quotes.append(q)
        return dict(source='fixture', observed_at=now.isoformat(), received_at=now.isoformat(), quotes=quotes)

    def baseline(self, count=1):
        self.store.ingest(self.snap(self.now-timedelta(minutes=5), oi=100, volume=20, count=count))

    def test_all_contracts_no_shortlist(self):
        self.baseline(130)
        matches, chain = build_evidence(self.store, self.snap(self.now, count=130), 'intraday', self.calendar, self.now)
        self.assertEqual((len(matches),len(chain)), (130,130))
        self.assertEqual(matches[0]['interval_volume'],30)

    def test_null_and_unqualified_units_not_zero(self):
        self.baseline()
        for changes in ({'oi': None}, {'source_units': 'unknown'}, {'lot_size': 0}):
            matches, chain = build_evidence(self.store,self.snap(self.now,**changes),'intraday',self.calendar,self.now)
            self.assertFalse(matches)

    def test_recycled_provider_token_cannot_compare_different_actual_contract(self):
        self.baseline()
        for changes in ({'expiry':'2026-10-27'},{'right':'PE'},{'strike':101},{'symbol':'OTHER'}):
            matches,rows=build_evidence(self.store,self.snap(self.now,**changes),'intraday',self.calendar,self.now)
            self.assertFalse(matches)
            self.assertIsNone(rows[0]['delta_oi'])
            self.assertIn('insufficient_history',rows[0]['quality'])

    def test_strength_is_descriptive_and_volume_acceleration_uses_actual_windows(self):
        self.store.ingest(self.snap(self.now-timedelta(minutes=10),oi=99,volume=10))
        self.store.ingest(self.snap(self.now-timedelta(minutes=5,seconds=30),oi=100,volume=20))
        matches, _ = build_evidence(self.store,self.snap(self.now,oi=101,volume=40),'intraday',self.calendar,self.now)
        self.assertEqual(len(matches),1)  # A small OI increase qualifies.
        row=matches[0]
        self.assertAlmostEqual(row['volume_acceleration'],(20/330)/(10/270))
        self.assertEqual(row['volume_acceleration_status'],'observed')
        self.assertEqual(row['evidence'],'inconclusive')
        self.assertIn('buyer or writer',row['evidence_reason'])

    def test_unknown_or_zero_previous_volume_does_not_filter_broad_matches(self):
        self.baseline()
        row=build_evidence(self.store,self.snap(self.now),'intraday',self.calendar,self.now)[0][0]
        self.assertIsNone(row['volume_acceleration'])
        self.assertEqual(row['volume_acceleration_status'],'insufficient_history')
        self.store.ingest(self.snap(self.now-timedelta(minutes=10),oi=95,volume=20))
        row=build_evidence(self.store,self.snap(self.now),'intraday',self.calendar,self.now)[0][0]
        self.assertIsNone(row['volume_acceleration'])
        self.assertEqual(row['volume_acceleration_status'],'zero_previous_volume')

    def test_concentration_is_per_captured_symbol_expiry_right_and_requires_units(self):
        self.baseline(2)
        snapshot=self.snap(self.now,count=2)
        snapshot['quotes'][1]['oi']=330
        snapshot['quotes'].append({**snapshot['quotes'][0],'contract_id':'PE','right':'PE','oi':900})
        snapshot['quotes'].append({**snapshot['quotes'][0],'contract_id':'NEXT','expiry':'2026-10-27','oi':1000})
        matches,rows=build_evidence(self.store,snapshot,'intraday',self.calendar,self.now)
        self.assertEqual(len(matches),2)
        self.assertEqual([q['oi_concentration_pct'] for q in rows],[25,75,100,100])
        self.assertEqual(rows[0]['oi_concentration_scope'],'captured_symbol_expiry_right')
        snapshot['quotes'][1]['source_units']='unknown'
        matches,rows=build_evidence(self.store,snapshot,'intraday',self.calendar,self.now)
        self.assertEqual(len(matches),1)
        self.assertIsNone(rows[0]['oi_concentration_pct'])
        self.assertEqual(rows[0]['oi_concentration_status'],'incomparable_or_missing_group_quantity')

    def test_material_updates_accumulate_from_last_emission_and_survive_restart(self):
        self.baseline()
        engine=ObservationEngine(self.store,self.calendar)
        first=engine.evaluate('X','intraday',[self.zone],self.snap(self.now),decision_at=self.now)[0]
        for second,oi in ((1,112),(2,114)):
            at=self.now+timedelta(seconds=second)
            self.assertFalse(engine.evaluate('X','intraday',[self.zone],self.snap(at,oi=oi),decision_at=at))
        at=self.now+timedelta(seconds=3)
        engine=ObservationEngine(self.store,self.calendar)
        updated=engine.evaluate('X','intraday',[self.zone],self.snap(at,oi=115),decision_at=at)[0]
        self.assertEqual(updated['state'],'UPDATED')
        self.assertEqual(updated['parent_event_id'],first['parent_event_id'])
        self.assertEqual(updated['material_update_thresholds']['version'],'material-evidence-v1')
        self.assertEqual(updated['material_evidence_changes'],[{'contract_id':first['matches'][0]['contract_id'],'field':'delta_oi','previous':10,'current':15}])
        self.assertFalse(engine.evaluate('X','intraday',[self.zone],self.snap(at,oi=115),decision_at=at))
        at+=timedelta(seconds=1)
        invalid=engine.evaluate('X','intraday',[self.zone],self.snap(at,oi=99),decision_at=at)[0]
        self.assertEqual(invalid['state'],'INVALIDATED')
        self.assertEqual(invalid['material_evidence_changes'],[])

    def test_material_metric_availability_spread_and_threshold_validation(self):
        self.baseline()
        engine=ObservationEngine(self.store,self.calendar)
        engine.evaluate('X','intraday',[self.zone],self.snap(self.now,iv=None),decision_at=self.now)
        at=self.now+timedelta(seconds=1)
        updated=engine.evaluate('X','intraday',[self.zone],self.snap(at,iv=20,ask=2.4),decision_at=at)[0]
        self.assertEqual({x['field'] for x in updated['material_evidence_changes']},{'iv','spread'})
        at+=timedelta(seconds=1)
        changed=engine.evaluate('X','intraday',[self.zone],self.snap(at,iv=20,ask=None),decision_at=at)[0]
        self.assertEqual(changed['state'],'UPDATED')
        self.assertTrue(changed['matches'])  # Missing optional quote depth is not a filter.
        for invalid in ({'iv_relative_change':0},{'iv_relative_change':float('nan')},{'version':''},{'top_n':5}):
            with self.assertRaises(ValueError):
                ObservationEngine(self.store,self.calendar,material_update_thresholds=invalid)

    def test_dual_clock_blocks_late_baseline(self):
        baseline=self.snap(self.now-timedelta(minutes=5),oi=100,volume=20)
        baseline['received_at']=(self.now+timedelta(seconds=1)).isoformat()
        self.store.ingest(baseline)
        matches,_=build_evidence(self.store,self.snap(self.now),'intraday',self.calendar,self.now)
        self.assertFalse(matches)

    def test_volume_reset_and_different_source(self):
        self.baseline()
        matches, rows=build_evidence(self.store,self.snap(self.now,volume=1),'intraday',self.calendar,self.now)
        self.assertFalse(matches); self.assertIn('volume_reset_or_correction',rows[0]['quality'])
        snapshot=self.snap(self.now); snapshot['source']='other'
        self.assertFalse(build_evidence(self.store,snapshot,'intraday',self.calendar,self.now)[0])

    def test_shared_lifecycle_restart_and_rearm(self):
        self.baseline()
        engine=ObservationEngine(self.store,self.calendar)
        early=engine.evaluate('X','intraday',[self.zone],self.snap(self.now),decision_at=self.now)
        self.assertEqual(early[0]['state'],'EARLY')
        self.assertFalse(engine.evaluate('X','intraday',[self.zone],self.snap(self.now),decision_at=self.now))
        close=self.now+timedelta(seconds=1)
        engine=ObservationEngine(self.store,self.calendar)
        confirmed=engine.evaluate('X','intraday',[self.zone],self.snap(close),decision_at=close,confirmed=True)
        self.assertEqual(confirmed[0]['state'],'CONFIRMED')
        self.assertEqual(confirmed[0]['parent_event_id'],early[0]['parent_event_id'])
        later=close+timedelta(seconds=1)
        invalid=engine.evaluate('X','intraday',[],self.snap(later),decision_at=later,confirmed=True)
        self.assertEqual(invalid[0]['state'],'INVALIDATED')
        later+=timedelta(seconds=1)
        rearmed=engine.evaluate('X','intraday',[self.zone],self.snap(later),decision_at=later)
        self.assertNotEqual(rearmed[0]['parent_event_id'],early[0]['parent_event_id'])

    def test_eod_uses_session_volume_not_difference(self):
        self.now=self.now.replace(hour=10,minute=45)
        yesterday=self.now-timedelta(days=3)
        self.store.ingest(self.snap(yesterday,oi=100,volume=10000))
        matches,_=build_evidence(self.store,self.snap(self.now,oi=110,volume=10),'swing',self.calendar,self.now)
        self.assertEqual(matches[0]['interval_volume'],10)

    def test_future_snapshot_rejected_and_expiry_retained(self):
        self.baseline()
        with self.assertRaises(ValueError):
            build_evidence(self.store,self.snap(self.now+timedelta(seconds=1)),'intraday',self.calendar,self.now)
        matches,_=build_evidence(self.store,self.snap(self.now),'intraday',SessionCalendar([]),self.now)
        self.assertEqual(len(matches),1)
        self.assertIsNone(matches[0]['horizon_fits'])

    def test_immutable_record_collision(self):
        self.store.append('example','id',{'value':1},self.now.isoformat())
        with self.assertRaises(ValueError):
            self.store.append('example','id',{'value':2},self.now.isoformat())
        with self.assertRaises(ValueError):
            self.store.append('example','id',{'value':1},(self.now+timedelta(seconds=1)).isoformat())

    def test_per_field_units_and_positional_lot_consistency(self):
        units = {'oi': 'underlying_quantity', 'volume': 'contracts'}
        self.store.ingest(self.snap(self.now-timedelta(minutes=5),oi=100,volume=20,source_units=units))
        matches, _ = build_evidence(self.store,self.snap(self.now,source_units=units),'intraday',self.calendar,self.now)
        self.assertAlmostEqual(matches[0]['delta_oi_contracts'],.1)
        self.assertEqual(matches[0]['interval_volume'],30)
        self.now=self.now.replace(hour=10,minute=45)
        for offset in range(1,6):
            day=self.calendar.previous(self.now.date(),offset)
            at=self.now.replace(year=day.year,month=day.month,day=day.day)
            self.store.ingest(self.snap(at,oi=100,volume=20,source_units=units,lot_size=50 if offset==3 else 100))
        matches, rows=build_evidence(self.store,self.snap(self.now,source_units=units),'positional',self.calendar,self.now)
        self.assertFalse(matches)
        self.assertIn('insufficient_volume_history',rows[0]['quality'])

    def test_missing_evidence_is_unknown_then_resumes_same_event(self):
        self.baseline()
        e=ObservationEngine(self.store,self.calendar)
        first=e.evaluate('X','intraday',[self.zone],self.snap(self.now),decision_at=self.now)[0]
        later=self.now+timedelta(seconds=1)
        unknown=e.evaluate('X','intraday',[self.zone],self.snap(later,oi=None),decision_at=later,confirmed=True)[0]
        self.assertEqual(unknown['state'],'DATA_UNAVAILABLE')
        later+=timedelta(seconds=1)
        recovered=e.evaluate('X','intraday',[self.zone],self.snap(later),decision_at=later,confirmed=True)[0]
        self.assertEqual(recovered['state'],'CONFIRMED')
        self.assertEqual(recovered['parent_event_id'],first['parent_event_id'])
        later+=timedelta(seconds=1)
        failed=e.evaluate('X','intraday',[self.zone],self.snap(later,oi=99),decision_at=later)[0]
        self.assertEqual(failed['state'],'INVALIDATED')

    def test_signal_preserves_source_clocks_and_context(self):
        self.baseline()
        snapshot=self.snap(self.now)
        snapshot['received_at']=(self.now+timedelta(seconds=2)).isoformat()
        decision=self.now+timedelta(seconds=4)
        output=ObservationEngine(self.store,self.calendar).evaluate('X','intraday',[self.zone],snapshot,
                  decision_at=decision,context={'daily':{'zone_count':3}})[0]
        self.assertEqual(output['source_observed_at'],self.now.isoformat())
        self.assertEqual(output['source_received_at'],snapshot['received_at'])
        self.assertEqual(output['available_at'],decision.isoformat())
        self.assertEqual(self.store.records('signal')[0]['context'],output['context'])

    def test_eod_metric_correction_is_idempotent(self):
        self.now=self.now.replace(hour=10,minute=45)
        self.store.ingest(self.snap(self.now-timedelta(days=3),oi=100,volume=20))
        e=ObservationEngine(self.store,self.calendar)
        first=e.evaluate('X','swing',[self.zone],self.snap(self.now),decision_at=self.now)[0]
        later=self.now+timedelta(seconds=1)
        corrected=self.snap(later,oi=120)
        changed=e.evaluate('X','swing',[self.zone],corrected,decision_at=later)[0]
        self.assertEqual(changed['state'],'CHANGED')
        self.assertNotEqual(first['event_id'],changed['event_id'])
        self.assertFalse(e.evaluate('X','swing',[self.zone],corrected,decision_at=later))

    def test_stale_required_fields_only_and_source_age(self):
        self.baseline()
        matches,_=build_evidence(self.store,self.snap(self.now,stale_fields=['ltp']),'intraday',self.calendar,self.now)
        self.assertTrue(matches)  # LTP freshness is not an OI/volume qualification filter.
        self.assertFalse(build_evidence(self.store,self.snap(self.now,stale_fields=['oi']),'intraday',self.calendar,self.now)[0])
        snapshot=self.snap(self.now)
        snapshot['received_at']=(self.now+timedelta(seconds=90)).isoformat()
        self.assertFalse(build_evidence(self.store,snapshot,'intraday',self.calendar,self.now+timedelta(seconds=90))[0])

    def test_future_quote_rejected_before_parquet_and_future_zone(self):
        snapshot=self.snap(self.now,observed_at=(self.now+timedelta(seconds=1)).isoformat())
        with patch.object(self.store,'_write_parquet') as write:
            self.store.parquet_root=Path(self.tmp.name)/'parquet'
            with self.assertRaises(ValueError):
                self.store.ingest(snapshot)
            write.assert_not_called()
        self.store.parquet_root=None
        self.baseline()
        zone={**self.zone,'confirmed_at':(self.now+timedelta(seconds=1)).isoformat()}
        with self.assertRaises(ValueError):
            ObservationEngine(self.store,self.calendar).evaluate('X','intraday',[zone],self.snap(self.now),decision_at=self.now)

    def test_missing_closing_snapshot_and_explicit_provisional_close(self):
        previous=self.now-timedelta(days=3)
        self.store.ingest(self.snap(previous,oi=100,volume=20))
        current=self.now.replace(hour=10,minute=45)
        matches,rows=build_evidence(self.store,self.snap(current),'swing',self.calendar,current)
        self.assertFalse(matches)
        self.assertIn('missing_close_1d',rows[0]['quality'])
        corrected=self.snap(previous,oi=100,volume=20)
        corrected.update(eod_status='provisional_close',trade_date=previous.date().isoformat(),received_at=(previous+timedelta(seconds=1)).isoformat())
        self.store.ingest(corrected)
        self.assertTrue(build_evidence(self.store,self.snap(current),'swing',self.calendar,current)[0])
        matches,rows=build_evidence(self.store,self.snap(self.now),'swing',self.calendar,self.now)
        self.assertFalse(matches)
        self.assertIn('missing_current_close',rows[0]['quality'])
        matches,rows=build_evidence(self.store,self.snap(current),'swing',self.calendar,current+timedelta(days=1))
        self.assertFalse(matches)
        self.assertIn('stale_eod_session',rows[0]['quality'])


if __name__ == '__main__':
    unittest.main()
