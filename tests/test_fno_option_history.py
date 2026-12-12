import json
from pathlib import Path
import tempfile
import unittest
from datetime import datetime, timedelta, timezone

from ktr_dashboard.fno_option_history import OptionHistoryAcquirer, acquisition_plan, date_chunks, select_history_contracts


NOW=datetime(2026,9,13,12,tzinfo=timezone.utc)


def contract(number=1,*,right='CE',kind='stock'):
    return dict(contract_id=f'X|2026-09-29|{100+number}|{right}',symbol='X',kind=kind,exchange='NSE',
                expiry='2026-09-29',strike=100+number,right=right,lot_size=100,
                security_id=str(number),dhan_security_id=str(number),master_as_of='2026-09-13')


class Client:
    def __init__(self):self.calls=[];self.empty=False;self.failure=False;self.oi=None;self.mutate=None
    def history(self,sid,segment,instrument,start,end,*,interval):
        self.calls.append((sid,segment,instrument,start,end,interval))
        if self.failure:raise RuntimeError('a provider error might contain SECRET; never persist it')
        if self.empty:return []
        rows=[dict(timestamp=start+'T09:15:00+05:30',source='dhan',instrument_key=f'NSE_FNO|{sid}',
                   unit='minutes',interval=interval,open=1.1,high=2,low=1,close=1.5,volume=5,oi=self.oi)]
        return self.mutate(rows) if self.mutate else rows


class HistoryTests(unittest.TestCase):
    def setUp(self):
        self.temporary=tempfile.TemporaryDirectory();self.root=Path(self.temporary.name)
        self.client=Client();self.collector=OptionHistoryAcquirer(self.root,client=self.client,clock=lambda:NOW)
    def tearDown(self):self.collector.close();self.temporary.cleanup()

    def test_inclusive_date_pagination_has_no_gaps_or_duplicates(self):
        chunks=list(date_chunks('2024-01-01','2024-07-01'))
        self.assertEqual(chunks,[('2024-01-01','2024-03-30'),('2024-03-31','2024-06-28'),('2024-06-29','2024-07-01')])
        self.assertTrue(all((datetime.fromisoformat(b)-datetime.fromisoformat(a)).days<=89 for a,b in chunks))
        with self.assertRaises(ValueError):list(date_chunks('2024-01-02','2024-01-01'))

    def test_all_contracts_and_both_rights_no_hidden_cap_and_explicit_filter(self):
        universe={'contracts':[contract(i,right='CE' if i%2 else 'PE') for i in range(1,201)]}
        selected=select_history_contracts(universe)
        self.assertEqual(len(selected),200)
        self.assertEqual({row['right'] for row in selected},{'CE','PE'})
        plan=acquisition_plan(selected,'2024-01-01','2024-07-01',(1,5,15,60))
        self.assertEqual(plan['requests'],200*3*4)
        with self.assertRaises(ValueError):select_history_contracts(universe,symbols=['NOPE'])
        with self.assertRaises(ValueError):select_history_contracts(universe,expiry='2026-10-27')

    def test_chunk_interval_routing_and_missing_oi_preserved_not_zero(self):
        rows=[contract(1),contract(2,right='PE',kind='index')]
        result=self.collector.acquire(rows,'2026-06-01','2026-09-11',intervals=(5,60))
        self.assertEqual(len(self.client.calls),8)
        self.assertEqual({r[2] for r in self.client.calls},{'OPTSTK','OPTIDX'})
        self.assertTrue(all(r[1]=='NSE_FNO' for r in self.client.calls))
        self.assertEqual(result['counts']['partial_history_unqualified'],8)
        self.assertEqual(result['counts']['missing_oi_rows'],8)
        import pyarrow.parquet as pq
        files=list(self.root.glob('candles/*/*.parquet'));self.assertEqual(len(files),8)
        with pq.ParquetFile(files[0]) as parquet:table=parquet.read()
        self.assertEqual(table.column('oi').to_pylist(),[None])
        self.assertEqual(table.column('historical_identity_qualified').to_pylist(),[False])
        self.assertEqual(table.column('oi_unit').to_pylist(),['unknown'])
        receipts=[json.loads(p.read_text()) for p in self.root.glob('receipts/*/*.json')]
        self.assertTrue(all(r['acquired_at']==NOW.isoformat() and r['missing_candle_count'] is None for r in receipts))

    def test_resume_checks_hashes_and_metadata_and_makes_no_repeat_calls(self):
        self.client.oi=0
        first=self.collector.acquire([contract()],'2026-09-01','2026-09-11',intervals=(5,))
        second=self.collector.acquire([contract()],'2026-09-01','2026-09-11',intervals=(5,))
        self.assertEqual(len(self.client.calls),1);self.assertEqual(second['counts']['cached'],1)
        changed=contract();changed['expiry']='2026-10-27'
        with self.assertRaisesRegex(ValueError,'metadata changed'):
            self.collector.acquire([changed],'2026-09-01','2026-09-11',intervals=(5,))
        path=next(self.root.glob('candles/*/*.parquet'));path.write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError,'integrity'):
            self.collector.acquire([contract()],'2026-09-01','2026-09-11',intervals=(5,))

    def test_empty_history_is_counted_and_can_be_explicitly_refreshed(self):
        self.client.empty=True
        first=self.collector.acquire([contract()],'2026-09-01','2026-09-11')
        self.assertEqual(first['counts']['empty_history'],1)
        self.assertFalse(list(self.root.glob('candles/*/*.parquet')))
        self.client.empty=False
        cached=self.collector.acquire([contract()],'2026-09-01','2026-09-11')
        self.assertEqual(cached['counts']['cached'],1)
        refreshed=self.collector.acquire([contract()],'2026-09-01','2026-09-11',refresh_empty=True)
        self.assertEqual(refreshed['counts']['candle_rows'],1)
        self.assertEqual(len(list(self.root.glob('receipts/*/*.json'))),2)

    def test_failed_requests_resume_and_systemic_failure_pauses_without_omission(self):
        self.client.failure=True
        contracts=[contract(i) for i in range(1,6)]
        result=self.collector.acquire(contracts,'2026-09-01','2026-09-11')
        self.assertEqual(result['counts']['failed'],3)
        self.assertEqual(result['remaining_requests'],2)
        self.assertTrue(result['paused_after_consecutive_failures'])
        self.assertNotIn('SECRET',''.join(p.read_text() for p in self.root.glob('receipts/*/*.json')))
        self.client.failure=False
        result=self.collector.acquire(contracts,'2026-09-01','2026-09-11')
        self.assertEqual(result['processed_requests'],5);self.assertEqual(result['remaining_requests'],0)

    def test_wrong_clock_duplicate_or_wrong_instrument_cannot_enter_history(self):
        for mutate in (lambda rows:[{**rows[0],'timestamp':'2026-08-31T09:15:00+05:30'}],
                       lambda rows:rows+rows,
                       lambda rows:[{**rows[0],'instrument_key':'NSE_FNO|different'}]):
            self.client.mutate=mutate
            result=self.collector.acquire([contract()],'2026-09-01','2026-09-11')
            self.assertEqual(result['counts']['failed'],1)
        self.assertFalse(list(self.root.glob('candles/*/*.parquet')))
        with self.assertRaises(ValueError):self.collector.acquire([contract()],'2026-09-01','2026-09-14')

    def test_daily_budget_pauses_explicitly_without_silent_contract_truncation(self):
        self.collector.daily_request_budget=2
        rows=[contract(i) for i in range(1,6)]
        result=self.collector.acquire(rows,'2026-09-01','2026-09-11')
        self.assertEqual(result['processed_requests'],2)
        self.assertEqual(result['remaining_requests'],3)
        self.assertEqual(result['stop_reason'],'local_daily_data_api_budget_reached')
        self.assertEqual(len(self.client.calls),2)
        self.collector.clock=lambda:NOW+timedelta(days=1)
        result=self.collector.acquire(rows,'2026-09-01','2026-09-11')
        self.assertEqual(result['counts']['cached'],2)
        self.assertEqual(result['processed_requests'],4)
        self.assertEqual(result['remaining_requests'],1)


if __name__=='__main__':unittest.main()
