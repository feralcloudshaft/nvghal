# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
from datetime import datetime,timedelta,timezone
from contextlib import closing
import csv
from pathlib import Path
import tempfile
import unittest
from ktr_dashboard.fno_outcomes import marked_outcome,evaluate_recorded_outcomes
from ktr_dashboard.fno_core import FnoStore,IST


class MarkedOutcomeTests(unittest.TestCase):
    def test_entry_is_after_decision_and_exit_receipts_are_available(self):
        t=datetime(2026,9,1,4,tzinfo=timezone.utc)
        points=[(t,t,1),(t+timedelta(seconds=1),t+timedelta(seconds=1),100),
                (t+timedelta(minutes=5),t+timedelta(minutes=20),900),
                (t+timedelta(minutes=5,seconds=1),t+timedelta(minutes=5,seconds=1),105)]
        r=marked_outcome(points,t,t+timedelta(minutes=5),available_at=t+timedelta(minutes=6))
        self.assertEqual(r['status'],'observed_mark')
        self.assertAlmostEqual(r['change_pct'],5)
        self.assertEqual(r['entry_lag_seconds'],1)

    def test_missing_horizon_is_not_replaced_hours_later(self):
        t=datetime(2026,9,1,4,tzinfo=timezone.utc)
        points=[(t+timedelta(seconds=1),t+timedelta(seconds=1),100),
                (t+timedelta(hours=1),t+timedelta(hours=1),110)]
        r=marked_outcome(points,t,t+timedelta(minutes=5),available_at=t+timedelta(hours=2))
        self.assertEqual(r['status'],'insufficient_history')
        self.assertIsNone(r['change_pct'])

    def test_same_receipt_time_preserves_ordered_revision(self):
        t=datetime(2026,9,1,4,tzinfo=timezone.utc)
        end=t+timedelta(minutes=5)
        points=[(t,t,100),(end,end,105),(end,end,110)]
        r=marked_outcome(points,t,end,available_at=end,inclusive_entry=True)
        self.assertAlmostEqual(r['change_pct'],10)

    def test_exact_open_and_latest_available_correction_with_zero_exit(self):
        t=datetime(2026,9,1,4,tzinfo=timezone.utc)
        end=t+timedelta(minutes=5)
        points=[(t,t,100),(end,end,10),(end,end+timedelta(minutes=2),0)]
        before=marked_outcome(points,t,end,available_at=end+timedelta(minutes=1),inclusive_entry=True)
        after=marked_outcome(points,t,end,available_at=end+timedelta(minutes=3),inclusive_entry=True)
        self.assertAlmostEqual(before['change_pct'],-90)
        self.assertEqual(after['change_pct'],-100)

    def signal(self,at,*,state='NEW',event_id='signal1',horizon='swing',matches=None):
        return dict(event_id=event_id,parent_event_id='parent',state=state,horizon=horizon,
                    symbol='TEST',kind='stock',source='fixture',decision_at=at.isoformat(),observed_at=at.isoformat(),
                    matches=matches or [dict(contract_id='TEST|2026-09-29|100|CE',right='CE',expiry='2026-09-29',expiry_type='monthly',lot_size=100)])

    def append_tick(self,store,at,price,received=None):
        received=received or at
        store.append('underlying_tick','tick'+at.isoformat()+str(price),dict(symbol='TEST',observed_at=at.isoformat(),received_at=received.isoformat(),price=price),received.isoformat())

    def append_quote(self,store,at,price,*,cid='TEST|2026-09-29|100|CE',lot=100,ltp_time=None):
        quote=dict(contract_id=cid,symbol='TEST',lot_size=lot,ltp=price,oi=1000,volume=100)
        if ltp_time:quote['field_observed_at']={'ltp':ltp_time.isoformat()}
        store.ingest(dict(source='fixture',observed_at=at.isoformat(),received_at=at.isoformat(),quotes=[quote]))

    def test_full_store_eod_actual_bar_shape_revision_and_distinct_option_close(self):
        with tempfile.TemporaryDirectory() as directory, closing(FnoStore(Path(directory)/'state.sqlite3')) as store:
            decision=datetime(2026,9,15,16,15,tzinfo=IST)
            signal=self.signal(decision)
            store.append('signal',signal['event_id'],signal,decision.isoformat())
            opening=datetime(2026,9,16,9,15,tzinfo=IST)
            cash_close=opening.replace(hour=15,minute=35)
            option_close=opening.replace(hour=15,minute=40)
            self.append_tick(store,opening,100)
            self.append_quote(store,opening,10)
            self.append_quote(store,option_close,12)
            bar=dict(symbol='TEST',timeframe='1d',timestamp=cash_close.isoformat(),open=100,high=120,low=95,close=110,volume=100)
            store.append('bar','original',bar,cash_close.isoformat())
            revision_time=datetime(2026,9,17,9,tzinfo=IST)
            store.append('bar_revision','revision',dict(bar,close=120,revision_id='revision',supersedes='original'),revision_time.isoformat())
            # Future receipt of a backdated signal must not leak into as-of results.
            future=self.signal(decision,event_id='future',state='CONTINUING')
            store.append('signal','future',future,revision_time.isoformat())
            config={'session_calendar':['2026-09-15','2026-09-16','2026-09-17'],'horizons':{'swing':[1,2]}}
            asof=opening.replace(hour=17)
            report=evaluate_recorded_outcomes(store,config,directory,as_of=asof)
            self.assertEqual(report['signals'],1)
            with (Path(directory)/'recorded-outcomes.csv').open(newline='') as stream:rows=list(csv.DictReader(stream))
            cash=next(r for r in rows if not r['contract_id'] and r['measurement_horizon']=='1s')
            option=next(r for r in rows if r['contract_id'] and r['measurement_horizon']=='1s')
            self.assertAlmostEqual(float(cash['change_pct']),10)
            self.assertAlmostEqual(float(option['change_pct']),20)
            self.assertEqual(cash['entry_lag_seconds'],'0.0')
            self.assertNotEqual(cash['target_at'],option['target_at'])
            self.assertEqual(report['counts']['right_censored'],2)
            evaluate_recorded_outcomes(store,config,directory,as_of=revision_time+timedelta(minutes=1))
            with (Path(directory)/'recorded-outcomes.csv').open(newline='') as stream:rows=list(csv.DictReader(stream))
            cash=next(r for r in rows if r['event_id']=='signal1' and not r['contract_id'] and r['measurement_horizon']=='1s')
            self.assertAlmostEqual(float(cash['change_pct']),20)

    def test_updated_only_new_contracts_and_stale_ltp_is_not_retimestamped(self):
        with tempfile.TemporaryDirectory() as directory, closing(FnoStore(Path(directory)/'state.sqlite3')) as store:
            t=datetime(2026,9,15,10,tzinfo=IST)
            signal=self.signal(t,state='EARLY',horizon='intraday')
            store.append('signal','signal1',signal,t.isoformat())
            self.append_tick(store,t+timedelta(seconds=1),100)
            self.append_tick(store,t+timedelta(minutes=15),110)
            self.append_quote(store,t+timedelta(seconds=1),10)
            self.append_quote(store,t+timedelta(minutes=15),99,ltp_time=t-timedelta(minutes=1))
            second=dict(signal['matches'][0],contract_id='TEST|2026-09-29|110|PE',right='PE')
            updated=self.signal(t+timedelta(seconds=2),state='UPDATED',event_id='updated',horizon='intraday',matches=[*signal['matches'],second])
            store.append('signal','updated',updated,updated['decision_at'])
            self.append_quote(store,t+timedelta(seconds=3),20,cid=second['contract_id'])
            self.append_quote(store,t+timedelta(minutes=15,seconds=2),22,cid=second['contract_id'])
            config={'session_calendar':['2026-09-15'],'horizons':{'intraday':[15]}}
            evaluate_recorded_outcomes(store,config,directory,as_of=t+timedelta(minutes=16))
            with (Path(directory)/'recorded-outcomes.csv').open(newline='') as stream:rows=list(csv.DictReader(stream))
            stale=next(r for r in rows if r['event_id']=='signal1' and r['contract_id'] and r['measurement_horizon']=='15m')
            self.assertEqual(stale['status'],'insufficient_history')
            updates=[r for r in rows if r['event_id']=='updated' and r['contract_id']]
            self.assertEqual({r['contract_id'] for r in updates},{second['contract_id']})
            self.assertEqual(next(r for r in updates if r['measurement_horizon']=='15m')['status'],'observed_mark')

    def test_intraday_auction_mark_excluded_and_lot_adjustment_censored(self):
        with tempfile.TemporaryDirectory() as directory, closing(FnoStore(Path(directory)/'state.sqlite3')) as store:
            t=datetime(2026,9,15,15,10,tzinfo=IST)
            signal=self.signal(t,state='CONFIRMED',horizon='intraday')
            store.append('signal','signal1',signal,t.isoformat())
            self.append_tick(store,t+timedelta(seconds=1),100)
            # One second after cash continuous close is auction evidence, not its closing mark.
            self.append_tick(store,t.replace(minute=15,second=1),110)
            self.append_quote(store,t+timedelta(seconds=1),10)
            self.append_quote(store,t.replace(minute=20),11,lot=200)
            self.append_quote(store,t.replace(minute=25),12,lot=200)
            config={'session_calendar':['2026-09-15'],'horizons':{'intraday':[15]}}
            evaluate_recorded_outcomes(store,config,directory,as_of=t.replace(hour=16))
            with (Path(directory)/'recorded-outcomes.csv').open(newline='') as stream:rows=list(csv.DictReader(stream))
            cash=next(r for r in rows if not r['contract_id'] and r['measurement_horizon']=='session_close')
            contract=next(r for r in rows if r['contract_id'] and r['measurement_horizon']=='15m')
            self.assertEqual(cash['status'],'insufficient_history')
            self.assertEqual(contract['status'],'contract_lot_adjustment_boundary')


if __name__=='__main__':unittest.main()
