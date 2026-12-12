# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
import unittest
import csv
from contextlib import closing
from datetime import date, timedelta
import hashlib
import json
from pathlib import Path
import sqlite3
import tempfile
from unittest.mock import patch
from ktr_dashboard.fno_eod_study import compare_contract, run_eod_study


class MatchedCohortTests(unittest.TestCase):
    def test_bulk_backend_parity_integrity_and_parser_provenance(self):
        try:
            import pyarrow as pa
            import pyarrow.parquet as pq
        except (ImportError, ModuleNotFoundError):
            self.skipTest("pyarrow is not installed in the environment")
        from ktr_dashboard import fno_data
        from ktr_dashboard.fno_archive_parquet import converter_fingerprint, _schema, _record
        from ktr_dashboard.fno_eod_study import STUDY_PARQUET_COLUMNS
        with tempfile.TemporaryDirectory() as directory:
            archive,events,outcomes,dest,q=self.fixture(directory)
            expected=run_eod_study(archive,events,outcomes,dest,qualification=q)
            bulk=Path(directory)/'parquet';bulk.mkdir();selected=[]
            fingerprint=converter_fingerprint()
            for source in archive.glob('*.csv'):
                target=bulk/(source.stem+'.parquet')
                rows=fno_data.parse_nse_eod(source)
                # Deliberately reverse parser order to exercise deterministic output.
                metadata={b'conversion_fingerprint':fingerprint['sha256'].encode(),
                          b'archive_sha256':hashlib.sha256(source.read_bytes()).hexdigest().encode(),
                          b'session':source.stem.encode(),b'option_rows':str(len(rows)).encode()}
                archive_row={'sha256':metadata[b'archive_sha256'].decode(),'acquired_at':'fixture','url':'fixture'}
                typed=[_record(row,archive_row) for row in reversed(rows)]
                for row in typed:row['payload']='NOT JSON: must never be decoded by this projected study'
                pq.write_table(pa.Table.from_pylist(typed,schema=_schema(pa).with_metadata(metadata)),target)
                selected.append(dict(session=source.stem,path=target.name,rows=len(rows),
                                     artifact_fingerprint=fingerprint['sha256'],
                                     archive_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
                                     parquet_sha256=hashlib.sha256(target.read_bytes()).hexdigest()))
            manifest={'selected_files':selected,'fingerprint':fingerprint}
            receipt=bulk/'latest-conversion.json';receipt.write_text(json.dumps(manifest))
            read_calls=[]
            actual_read=pq.ParquetFile.read
            def projected_read(parquet,*args,**kwargs):
                self.assertEqual(kwargs.get('columns'),list(STUDY_PARQUET_COLUMNS))
                self.assertNotIn('payload',kwargs['columns'])
                read_calls.append(kwargs['columns'])
                return actual_read(parquet,*args,**kwargs)
            with patch.object(pq.ParquetFile,'read',new=projected_read):
                actual=run_eod_study(archive,events,outcomes,Path(directory)/'bulk-result',qualification=q,parquet_root=bulk)
            self.assertTrue(read_calls)
            self.assertEqual(actual['counts'],expected['counts'])
            self.assertEqual(actual['comparison_statistics'],expected['comparison_statistics'])
            for filename in ('matched_contracts.csv','fixed_contract_outcomes.csv'):
                self.assertEqual((dest/filename).read_bytes(),(Path(directory)/'bulk-result'/filename).read_bytes())
            item=next(row for row in selected if row['session']==q['session_calendar'][5])
            item['artifact_fingerprint']='unreviewed-converter'
            receipt.write_text(json.dumps(manifest))
            with self.assertRaisesRegex(ValueError,'metadata fingerprint'):
                run_eod_study(archive,events,outcomes,dest,qualification=q,parquet_root=bulk)
            item['artifact_fingerprint']=fingerprint['sha256']
            receipt.write_text(json.dumps(manifest))
            target=bulk/(q['session_calendar'][5]+'.parquet')
            with pq.ParquetFile(target) as parquet:table=parquet.read()
            table=table.set_column(table.schema.get_field_index('session'),'session',pa.array([date(2000,1,1)]*table.num_rows,type=pa.date32()))
            pq.write_table(table,target)
            item['parquet_sha256']=hashlib.sha256(target.read_bytes()).hexdigest()
            receipt.write_text(json.dumps(manifest))
            with self.assertRaisesRegex(ValueError,'session mismatch'):
                run_eod_study(archive,events,outcomes,dest,qualification=q,parquet_root=bulk)
            target.write_bytes(b'changed')
            with self.assertRaisesRegex(ValueError,'integrity'):
                run_eod_study(archive,events,outcomes,dest,qualification=q,parquet_root=bulk)
            manifest['fingerprint']['code_files']['fno_data.py']='different'
            receipt.write_text(json.dumps(manifest))
            with self.assertRaisesRegex(ValueError,'fingerprint'):
                run_eod_study(archive,events,outcomes,dest,qualification=q,parquet_root=bulk)

    def test_empirical_units_only_apply_within_declared_scope(self):
        with tempfile.TemporaryDirectory() as directory:
            archive,events,outcomes,dest,q=self.fixture(directory)
            q['source_unit_scope']={'nse_udiff_eod':{'kinds':['index']}}
            report=run_eod_study(archive,events,outcomes,dest,qualification=q)
            self.assertEqual(report['counts'].get('eligible_contract_observations',0),0)
            self.assertGreater(report['exclusions']['quantity_units_unverified'],0)
            q['source_unit_scope']['nse_udiff_eod']={'kinds':['stock'],'start':q['session_calendar'][7]}
            report=run_eod_study(archive,events,outcomes,dest,qualification=q)
            self.assertEqual(report['counts'].get('eligible_contract_observations',0),0)
            for scope in ({'kind':['stock']},{'kinds':[]},{'kinds':'stock'},
                          {'start':'2024-02-01','end':'2024-01-01'}):
                q['source_unit_scope']['nse_udiff_eod']=scope
                with self.assertRaises(ValueError):
                    run_eod_study(archive,events,outcomes,dest,qualification=q)

    def row(self, **kw):
        return dict(contract_id='same_actual_contract',oi=110,volume=2,lot_size=50,
                    source_units={'oi':'underlying_quantity','volume':'contracts'},**kw)

    def test_broad_variants_share_eligible_observations(self):
        current=self.row();prior=self.row();prior['oi']=100
        result=compare_contract(current,prior,[current],'swing')
        self.assertTrue(result['eligible'])
        self.assertEqual(result['delta_oi'],10)
        self.assertTrue(result['price_only'] and result['price_oi'] and result['price_oi_volume'])
        current['volume']=0
        result=compare_contract(current,prior,[current],'swing')
        self.assertTrue(result['eligible'] and result['price_oi'])
        self.assertFalse(result['price_oi_volume'])

    def test_missing_lots_units_or_contract_never_fabricated(self):
        row=self.row();prior=self.row();prior['lot_size']=100
        self.assertIn('lot_adjustment_boundary',compare_contract(row,prior,[row],'swing')['reasons'])
        prior['lot_size']=None
        self.assertFalse(compare_contract(row,prior,[row],'swing')['eligible'])
        prior=self.row();prior['source_units']={}
        self.assertIn('quantity_units_unverified',compare_contract(row,prior,[row],'swing')['reasons'])
        self.assertFalse(compare_contract(row,None,[row],'swing')['eligible'])
        row['contract_id']=''
        self.assertIn('invalid_contract_identity',compare_contract(row,row,[row],'swing')['reasons'])

    def test_same_provider_id_with_changed_contract_metadata_cannot_compare(self):
        row=self.row(expiry='2024-02-27',right='CE',strike=100)
        prior={**row,'expiry':'2024-03-26'}
        self.assertIn('contract_identity_changed',compare_contract(row,prior,[row],'swing')['reasons'])

    def test_five_session_volume_sums_reset_counters(self):
        row=self.row();prior=self.row();prior['oi']=100
        volume_rows=[dict(row,volume=x) for x in (1,3,2,4,2)]
        result=compare_contract(row,prior,volume_rows,'positional')
        self.assertEqual(result['volume'],12)
        self.assertTrue(result['price_oi_volume'])

    def fixture(self, directory):
        root=Path(directory); archive=root/'archive';archive.mkdir()
        sessions=[];day=date(2024,1,1)
        while len(sessions)<60:
            if day.weekday()<5:sessions.append(day.isoformat())
            day+=timedelta(days=1)
        fields=['FinInstrmTp','TckrSymb','XpryDt','StrkPric','OptnTp','TradDt','OpnIntrst','TtlTradgVol','NewBrdLotQty','OpnPric','ClsPric']
        with closing(sqlite3.connect(archive/'archive-manifest.sqlite3')) as db, db:
            db.execute('CREATE TABLE nse_archives(session,path,sha256,acquired_at)')
            for i,session in enumerate(sessions):
                path=archive/(session+'.csv')
                with path.open('w',newline='') as stream:
                    writer=csv.writer(stream);writer.writerow(fields)
                    for right in ('CE','PE'):
                        for strike in range(100,112):
                            writer.writerow(['STO','TEST',sessions[50],strike,right,session,1000+100*i,
                                             0 if (right,strike)==('PE',111) else 10,50,100+i,101+i])
                db.execute('INSERT INTO nse_archives VALUES(?,?,?,?)',(session,path.name,hashlib.sha256(path.read_bytes()).hexdigest(),session))
        events=root/'events.csv'; outcomes=root/'outcomes.csv'
        with events.open('w',newline='') as stream:
            writer=csv.DictWriter(stream,fieldnames=['event_id','symbol','decision_at'])
            writer.writeheader()
            for name,i in [('eligible',5),('embargo',30),('holdout',45)]:
                writer.writerow(dict(event_id=name,symbol='TEST',decision_at=sessions[i]+'T15:30:00+05:30'))
        with outcomes.open('w',newline='') as stream:
            writer=csv.DictWriter(stream,fieldnames=['event_id','symbol','horizon_sessions','status','entry_session','exit_session','directional_close_change_pct'])
            writer.writeheader()
            for h in (1,2,3,4,5,10,15):
                writer.writerow(dict(event_id='eligible',symbol='TEST',horizon_sessions=h,status='observed',entry_session=sessions[6],exit_session=sessions[5+h],directional_close_change_pct=2))
        qualification={'session_calendar':sessions,'calendar_source':'explicit synthetic test exchange calendar',
                       'holdout_start':sessions[40], 'source_units':{'nse_udiff_eod':{'oi':'underlying_quantity','volume':'contracts'}},
                       'unit_evidence':{'nse_udiff_eod':'synthetic fixture declaration'}}
        return archive,events,outcomes,root/'results',qualification

    def test_end_to_end_archive_cohorts_exact_contracts_and_holdout(self):
        with tempfile.TemporaryDirectory() as directory:
            archive,events,outcomes,dest,q=self.fixture(directory)
            report=run_eod_study(archive,events,outcomes,dest,qualification=q)
            self.assertEqual(report['counts']['eligible_contract_observations'],48)
            self.assertEqual(report['counts']['broad_matches'],46)
            self.assertEqual(report['counts']['purged_boundary_embargo_events'],1)
            self.assertEqual(report['counts']['withheld_holdout_events'],1)
            with (dest/'matched_contracts.csv').open(newline='') as stream: matches=list(csv.DictReader(stream))
            self.assertEqual(len(matches),48)
            self.assertEqual({r['right'] for r in matches},{'CE','PE'})
            self.assertEqual({r['remaining_life_bucket'] for r in matches},{'16+'})
            with (dest/'fixed_contract_outcomes.csv').open(newline='') as stream: measured=list(csv.DictReader(stream))
            self.assertEqual(len(measured),24*7)
            self.assertTrue(all(r['status']=='observed' for r in measured))
            self.assertAlmostEqual(float(measured[0]['premium_change_pct']),(107/106-1)*100)
            self.assertTrue(all(s['events']==1 for s in report['comparison_statistics']))
            self.assertEqual(report['status'],'conditional_observation_study_complete')
            receipt=json.loads(Path(report['paths']['study_start_receipt']).read_text())
            self.assertEqual(receipt['event_file_sha256'],hashlib.sha256(events.read_bytes()).hexdigest())
            self.assertEqual(receipt['outcome_file_sha256'],hashlib.sha256(outcomes.read_bytes()).hexdigest())
            self.assertEqual(receipt['archive_inventory_sessions'],60)
            self.assertEqual(len(receipt['loaded_study_bytecode_sha256']),64)
            self.assertIn('fno_data.py',receipt['code_files_sha256'])
            # A manifest is evidence only while its bytes still match.
            (archive/(q['session_calendar'][5]+'.csv')).write_text('corrupted')
            with self.assertRaisesRegex(ValueError,'integrity'):
                run_eod_study(archive,events,outcomes,dest,qualification=q)

    def test_calendar_gate_and_late_publication_prevent_causal_entry(self):
        with tempfile.TemporaryDirectory() as directory:
            archive,events,outcomes,dest,q=self.fixture(directory)
            with self.assertRaisesRegex(ValueError,'session_calendar'):
                run_eod_study(archive,events,outcomes,dest)
            with self.assertRaisesRegex(ValueError,'frozen'):
                run_eod_study(archive,events,outcomes,dest,qualification=q,include_holdout=True)
            q['archive_available_at']={q['session_calendar'][5]:q['session_calendar'][6]+'T12:00:00+05:30'}
            q['availability_evidence']='synthetic late archive publication'
            report=run_eod_study(archive,events,outcomes,dest,qualification=q)
            self.assertEqual(report['comparison_statistics'],[])
            with (dest/'fixed_contract_outcomes.csv').open(newline='') as stream: measured=list(csv.DictReader(stream))
            self.assertTrue(all(r['premium_change_pct']=='' and r['status']!='observed' for r in measured))
            # Current archive on time does not cure a delayed required baseline.
            q['archive_available_at']={q['session_calendar'][4]:q['session_calendar'][6]+'T12:00:00+05:30'}
            report=run_eod_study(archive,events,outcomes,dest,qualification=q)
            self.assertEqual(report['comparison_statistics'],[])

    def test_missing_scheduled_archive_does_not_compress_session_lag(self):
        with tempfile.TemporaryDirectory() as directory:
            archive,events,outcomes,dest,q=self.fixture(directory)
            with closing(sqlite3.connect(archive/'archive-manifest.sqlite3')) as db, db:
                db.execute('DELETE FROM nse_archives WHERE session=?',(q['session_calendar'][4],))
            report=run_eod_study(archive,events,outcomes,dest,qualification=q)
            self.assertEqual(report['counts'].get('eligible_contract_observations',0),0)
            self.assertEqual(report['exclusions']['insufficient_history'],48)

    def test_misaligned_price_outcomes_cannot_enter_comparison(self):
        with tempfile.TemporaryDirectory() as directory:
            archive,events,outcomes,dest,q=self.fixture(directory)
            with outcomes.open(newline='') as stream:
                rows=list(csv.DictReader(stream))
            for row in rows:row['entry_session']=q['session_calendar'][7]
            with outcomes.open('w',newline='') as stream:
                writer=csv.DictWriter(stream,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
            report=run_eod_study(archive,events,outcomes,dest,qualification=q)
            self.assertEqual(report['comparison_statistics'],[])
            self.assertEqual(report['exclusions']['price_outcome_calendar_or_identity_mismatch'],168)


if __name__=='__main__':unittest.main()
