"""Bootstrap resume respects dated sessions and verifies the full minute grid."""
from datetime import datetime, timedelta
import importlib.util
import json
from pathlib import Path
import sqlite3
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

ROOT=Path(__file__).resolve().parents[1]
SPEC=importlib.util.spec_from_file_location('fno_alerts_bootstrap_cli',ROOT/'scripts/fno_alerts.py')
CLI=importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(CLI)
from ktr_dashboard.fno_core import IST
from ktr_dashboard.fno_zones import Bar


class SundayClock(datetime):
    @classmethod
    def now(cls,tz=None):
        value=datetime(2026,9,13,12,tzinfo=IST)
        return value.astimezone(tz) if tz else value.replace(tzinfo=None)


def bar(at):return Bar(at,100,102,99,101,1000)


def histories():
    frames={'1d':[],'15m':[],'60m':[]}
    for day in (10,11):
        frames['1d'].append(bar(datetime(2026,9,day,15,35,tzinfo=IST)))
        # Independent expected CAS stock grid: 09:15 through 15:15.
        frames['15m'].extend(bar(datetime(2026,9,day,9,15,tzinfo=IST)+timedelta(minutes=15*n)) for n in range(1,25))
        frames['60m'].extend(bar(datetime(2026,9,day,hour,15,tzinfo=IST)) for hour in range(10,16))
    return frames


class FakeService:
    def __init__(self,frames):
        self.frames={key:SimpleNamespace(bars=list(rows)) for key,rows in frames.items()}
        self.closed=False
    def engine(self,symbol,frame):
        return self.frames.setdefault(frame,SimpleNamespace(bars=[]))
    def bar(self,symbol,frame,value,**kwargs):
        self.engine(symbol,frame).bars.append(value)
        return []
    def close(self):self.closed=True


class BootstrapResumeTests(unittest.TestCase):
    def run_bootstrap(self,frames=None,calendar=None,excluded=None,fetch=None,source_rows=None):
        config={'provider':'dhan','intraday_timeframe_minutes':15,
                'session_calendar':calendar if calendar is not None else ['2026-09-10','2026-09-11','2026-09-15'],
                'excluded_sessions':excluded or []}
        service=FakeService(frames if frames is not None else histories())
        client=SimpleNamespace(history=Mock(side_effect=fetch) if fetch else Mock(return_value=[]))
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            (root/'universe.json').write_text(json.dumps({'contracts':[{'symbol':'X','kind':'stock','underlying_security_id':'123','underlying_segment':'NSE_EQ'}]}))
            source=None
            if source_rows:
                source=root/'source.sqlite3'
                db=sqlite3.connect(source)
                db.executescript("CREATE TABLE instruments(id,symbol);CREATE TABLE candles(instrument_id,timeframe,timestamp,open,high,low,close,volume);INSERT INTO instruments VALUES(1,'X');")
                db.executemany('INSERT INTO candles VALUES(?,?,?,?,?,?,?,?)',[(1,'1d',day+'T00:00:00+05:30',100,102,99,101,1000) for day in source_rows])
                db.commit();db.close()
            with patch.object(CLI,'FnoService',return_value=service),patch.object(CLI,'datetime',SundayClock),patch('ktr_dashboard.fno_data.DhanFnoClient',return_value=client),patch('ktr_dashboard.fno_runtime.completed_weekly',return_value=[]):
                result=CLI.bootstrap(root,config,source)
        self.assertTrue(service.closed)
        return result,client,service

    def test_weekend_and_holiday_resume_uses_existing_counts_without_requests(self):
        result,client,_=self.run_bootstrap()
        self.assertEqual(result['status'],'complete')
        self.assertEqual(result['counts']['X'],{'1d':2,'15m':48,'60m':12})
        self.assertEqual({r['timeframe'] for r in result['skipped_broker_requests']},{'1d','15m','60m'})
        client.history.assert_not_called()

    def test_interior_gap_is_not_hidden_by_last_session_close(self):
        frames=histories()
        frames['15m'].pop(7)
        result,client,_=self.run_bootstrap(frames)
        self.assertEqual(client.history.call_count,1)
        self.assertEqual(client.history.call_args.kwargs['interval'],15)
        self.assertEqual(client.history.call_args.args[-1],'2026-09-11')
        gaps=[r for r in result['failures'] if r['reason']=='expected_completed_bars_missing']
        self.assertEqual(len(gaps),1)
        self.assertEqual(gaps[0]['missing_count'],1)
        self.assertEqual(result['status'],'incomplete')

    def test_missing_tail_bar_is_fetched_and_appended(self):
        frames=histories()
        frames['15m'].pop()
        def fetch(*args,**kwargs):
            return [{'timestamp':'2026-09-11T15:00:00+05:30','open':100,'high':102,'low':99,'close':101,'volume':1000}]
        result,client,_=self.run_bootstrap(frames,fetch=fetch)
        self.assertEqual(result['status'],'complete')
        self.assertEqual(result['counts']['X']['15m'],48)
        self.assertEqual(client.history.call_count,1)

    def test_interior_daily_gap_is_reported_without_out_of_order_splicing(self):
        frames=histories()
        for frame,rows in frames.items():
            previous=[bar(value.timestamp.replace(day=9)) for value in rows if value.timestamp.day==10]
            frames[frame]=previous+rows
        frames['1d'].pop(1)
        result,client,_=self.run_bootstrap(frames,calendar=['2026-09-09','2026-09-10','2026-09-11','2026-09-15'])
        self.assertEqual(result['status'],'incomplete')
        gaps=[r for r in result['failures'] if r['reason']=='historical_daily_gap_requires_replay']
        self.assertEqual(len(gaps),1)
        self.assertEqual(gaps[0]['missing_count'],1)
        client.history.assert_not_called()

    def test_daily_gap_requests_only_actual_missing_session(self):
        frames=histories();frames['1d'].pop()
        def fetch(*args,**kwargs):
            return [{'timestamp':'2026-09-11T00:00:00+05:30','open':100,'high':102,'low':99,'close':101,'volume':1000}]
        result,client,_=self.run_bootstrap(frames,fetch=fetch)
        self.assertEqual(client.history.call_count,1)
        self.assertEqual(client.history.call_args.args[-2:],('2026-09-11','2026-09-11'))
        self.assertIsNone(client.history.call_args.kwargs['interval'])
        self.assertEqual(result['status'],'complete')
        self.assertEqual(result['counts']['X']['1d'],2)

    def test_excluded_source_session_does_not_reappear_or_generate_a_request(self):
        result,client,service=self.run_bootstrap(excluded=['2026-09-12'],source_rows=['2026-09-10','2026-09-11','2026-09-12'])
        self.assertEqual(result['status'],'complete')
        self.assertEqual(len(service.engine('X','1d').bars),2)
        client.history.assert_not_called()

    def test_unverified_special_session_remains_a_failure(self):
        result,client,_=self.run_bootstrap(calendar=['2026-09-10','2026-09-11','2026-09-12','2026-09-15'])
        self.assertEqual(result['status'],'incomplete')
        self.assertTrue(any(r.get('session')=='2026-09-12' and r['reason']=='session_timing_unverified' for r in result['failures']))
        self.assertEqual(client.history.call_count,3)

    def test_absent_calendar_cannot_certify_a_complete_resume(self):
        result,client,_=self.run_bootstrap(calendar=[])
        self.assertEqual(result['status'],'incomplete')
        self.assertTrue(any(r['reason']=='warmup_session_calendar_unavailable' for r in result['failures']))
        self.assertEqual(client.history.call_count,3)


if __name__=='__main__':unittest.main()
