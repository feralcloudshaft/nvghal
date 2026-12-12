# free signals: https://194-242-56-10.sslip.io/m/gh
import io
import json
from pathlib import Path
import tempfile
import unittest
import zipfile
import sqlite3
from contextlib import closing
from ktr_dashboard.fno_underlying_history import parse_underlying, collect_underlyings, PacedTransport, source_url, allowed, build_research_source, index_coverage

INDEX = b'Index Name,Index Date,Open Index Value,High Index Value,Low Index Value,Closing Index Value,Volume\nNifty 50,11-09-2026,100,110,90,105,\nNifty India FPI 150,11-09-2026,100,110,90,105,200\nUnrelated Index,11-09-2026,0,0,0,0,0\n'


class UnderlyingHistoryTests(unittest.TestCase):
    def test_derived_source_is_separate_and_exact_cash_identity_only(self):
        raw=b'TradDt,ISIN,TckrSymb,SctySrs,OpnPric,HghPric,LwPric,ClsPric,TtlTradgVol\n2026-09-11,ISIN1,OLD,EQ,100,110,90,105,1000\n2026-09-11,ISIN2,WRONG,EQ,100,110,90,105,1000\n'
        buf=io.BytesIO()
        with zipfile.ZipFile(buf,'w') as z:z.writestr('cash.csv',raw)
        def get(url,timeout):return (200,INDEX if 'indices' in url else buf.getvalue())
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);src=root/'original.sqlite3';supp=root/'supp';dst=root/'derived.sqlite3'
            with closing(sqlite3.connect(src)) as db:
                db.executescript('CREATE TABLE instruments(id,symbol,exchange,segment,metadata_json);CREATE TABLE candles(instrument_id,timeframe,timestamp,open,high,low,close,volume,source,observed_at);')
                db.executemany('INSERT INTO instruments VALUES(?,?,?,?,?)',[(1,'OLD','NSE','fno','{"isin":"ISIN1"}'),(2,'WRONG','NSE','fno','{"isin":"OTHER"}')])
                db.commit()
            before=src.read_bytes()
            collect_underlyings(supp,['2026-09-11'],['2026-09-11'],transport=get)
            receipt=build_research_source(src,supp,dst)
            self.assertEqual(receipt['counts']['cash_candles_added'],1)
            self.assertEqual(receipt['counts']['index_candles_added'],2)
            self.assertEqual(receipt['counts']['unmatched_or_ambiguous_cash_identity'],1)
            self.assertEqual(receipt['counts']['missing_volume_adapter_placeholders'],1)
            self.assertEqual(src.read_bytes(),before)
            with closing(sqlite3.connect(dst)) as db:
                self.assertEqual(db.execute('SELECT count(*) FROM candles WHERE observed_at IS NULL').fetchone()[0],3)
                self.assertEqual(db.execute('SELECT count(*) FROM supplemental_provenance').fetchone()[0],3)
            with self.assertRaisesRegex(ValueError,'must be new'):
                build_research_source(src,supp,dst)
    def test_index_missing_volume_and_absent_indices_are_not_fabricated(self):
        rows=parse_underlying(INDEX,'index','2026-09-11')
        self.assertEqual({r['symbol'] for r in rows},{'NIFTY','NIFTYFPI'})
        self.assertIsNone(rows[0]['volume'])
        self.assertIsNone(rows[0]['observed_at'])
        self.assertIsNone(rows[0]['received_at'])
        april=parse_underlying(INDEX.replace(b'11-09-2026',b'04-06-2023'),'index','2023-04-06')
        self.assertEqual(april[0]['source_date_format'],'MM-DD-YYYY')
        self.assertEqual(april[0]['raw']['Index Date'],'04-06-2023')
        with self.assertRaisesRegex(ValueError,'different session'):
            parse_underlying(INDEX,'index','2026-09-10')
        with self.assertRaisesRegex(ValueError,'Duplicate'):
            parse_underlying(INDEX+INDEX.splitlines()[1]+b'\n','index','2026-09-11')

    def test_cash_keeps_identity_series_and_invalid_prices(self):
        raw=b'TradDt,ISIN,TckrSymb,SctySrs,OpnPric,HghPric,LwPric,ClsPric,TtlTradgVol\n2026-09-11,ISIN1,OLD,EQ,100,110,90,105,1000\n2026-09-11,ISIN1,NEW,EQ,0,0,0,105,0\n'
        buf=io.BytesIO()
        with zipfile.ZipFile(buf,'w') as z:z.writestr('cash.csv',raw)
        rows=parse_underlying(buf.getvalue(),'cash','2026-09-11')
        self.assertEqual(len({r['identity'] for r in rows}),2)
        self.assertTrue(rows[0]['ohlc_eligible'])
        self.assertFalse(rows[1]['ohlc_eligible'])
        self.assertEqual(rows[0]['isin'],'ISIN1')
        self.assertEqual(rows[0]['volume_unit'],'unknown')

    def test_resume_hashes_missing_sources_and_shared_pacing(self):
        calls=[]
        def get(url,timeout):
            calls.append(url)
            return (200,INDEX) if '11092026' in url else (404,b'')
        with tempfile.TemporaryDirectory() as d:
            first=collect_underlyings(d,['2026-09-11'],[],transport=get)
            self.assertEqual(first['counts'],{'downloaded':1})
            second=collect_underlyings(d,['2026-09-11'],[],transport=get)
            self.assertEqual(second['counts'],{'cached':1})
            self.assertEqual(len(calls),1)
            path=Path(d)/second['rows'][0]['path']
            path.write_bytes(b'bad')
            third=collect_underlyings(d,['2026-09-11'],[],transport=get)
            self.assertEqual(third['counts'],{'downloaded':1})
            self.assertEqual(path.read_bytes(),INDEX)
            missing=collect_underlyings(d,['2026-09-10'],[],transport=get)
            self.assertEqual(missing['counts'],{'missing':1})
            coverage=index_coverage(d,{'2026-09-11':{'index_symbols':['NIFTY','BANKNIFTY']}})
            self.assertEqual(coverage['index_history']['NIFTY']['sessions'],1)
            self.assertEqual([r['symbol'] for r in coverage['missing_expected_index_sessions']],['BANKNIFTY'])
        clock=[0.0]; starts=[]
        gate=PacedTransport(lambda u,t:(starts.append(clock[0]) or (200,b'')),clock=lambda:clock[0],sleep=lambda t:clock.__setitem__(0,clock[0]+t))
        for _ in range(3):gate('ignored')
        self.assertEqual(starts,[0,1,2])
        denied_calls=[]
        denied=PacedTransport(lambda u,t:(denied_calls.append(u) or (429,b'')))
        self.assertEqual(denied('official')[0],429)
        with self.assertRaisesRegex(RuntimeError,'paused'):
            denied('must-not-start')
        self.assertEqual(denied_calls,['official'])
        self.assertTrue(allowed(source_url('index','2026-09-11')))
        self.assertFalse(allowed('https://evil.test/content/indices/ind_close_all_11092026.csv'))


if __name__=='__main__':unittest.main()
