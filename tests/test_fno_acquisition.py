# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
from contextlib import closing
from datetime import date
import io
from pathlib import Path
import tempfile
import unittest
import zipfile
import importlib.util
import time

from ktr_dashboard.fno_acquisition import ArchiveResponse, NseEodAcquirer, archive_url, import_nse_archive
from ktr_dashboard.fno_core import FnoStore


def legacy(session="05-Jul-2024", oi=1000):
    return ("INSTRUMENT,SYMBOL,EXPIRY_DT,STRIKE_PR,OPTION_TYP,TIMESTAMP,OPEN_INT,CONTRACTS,CHG_IN_OI,OPEN,HIGH,LOW,CLOSE,SETTLE_PR\n"
            f"OPTIDX,NIFTY,25-Jul-2024,24000,CE,{session},{oi},25,10,100,110,90,105,105\n"
            f"OPTSTK,SBIN,25-Jul-2024,800,PE,{session},{oi},50,20,20,25,15,22,22\n")


def zipped(csv):
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("bhavcopy.csv", csv)
    return output.getvalue()


class AcquisitionTests(unittest.TestCase):
    def test_parallel_script_paces_resumes_and_stops_on_429(self):
        script = Path(__file__).resolve().parents[1] / 'scripts/acquire_fno_history.py'
        spec = importlib.util.spec_from_file_location('acquisition_script', script)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        starts = []
        def get(url, timeout):
            starts.append(time.monotonic())
            day = url.rsplit('/', 1)[1][2:4]
            return ArchiveResponse(200, zipped(legacy(f'{day}-Jul-2024')))
        with tempfile.TemporaryDirectory() as directory:
            days = ['2024-07-01', '2024-07-02', '2024-07-03', '2024-07-04']
            rows, counts, stopped = module.collect_sessions(days, directory, workers=4, transport=get)
            self.assertEqual(counts, {'downloaded': 4})
            self.assertFalse(stopped)
            self.assertTrue(all(b-a >= .98 for a,b in zip(starts, starts[1:])))
            rows, counts, stopped = module.collect_sessions(days, directory, workers=4, transport=get)
            self.assertEqual(counts, {'cached': 4})
            self.assertEqual(len(starts), 4)
        starts.clear()
        def limited(url, timeout):
            starts.append(url)
            return ArchiveResponse(429, headers={'Retry-After':'60'})
        with tempfile.TemporaryDirectory() as directory:
            rows, counts, stopped = module.collect_sessions(days, directory, workers=4, transport=limited)
            self.assertTrue(stopped)
            self.assertEqual(len(starts), 1)
            self.assertTrue(all(r['status'] in ('deferred','cancelled_before_request') for r in rows))

    def test_modern_udiff_archive_schema(self):
        csv = "FinInstrmTp,TckrSymb,XpryDt,StrkPric,OptnTp,TradDt,OpnIntrst,TtlTradgVol,ClsPric\nIDO,NIFTY,2024-07-25,24000,CE,2024-07-08,1000,20,100\n"
        with tempfile.TemporaryDirectory() as directory, closing(NseEodAcquirer(directory, transport=lambda u,t: ArchiveResponse(200,zipped(csv)), min_interval_seconds=0)) as acquisition:
            result = acquisition.download_session("2024-07-08")
            self.assertEqual(result["status"], "downloaded")
            self.assertEqual(result["schema"], "udiff")

    def test_dated_urls_and_restricted_hosts(self):
        self.assertEqual(archive_url("2024-07-05"), "https://nsearchives.nseindia.com/content/historical/DERIVATIVES/2024/JUL/fo05JUL2024bhav.csv.zip")
        self.assertEqual(archive_url("2024-07-08"), "https://nsearchives.nseindia.com/content/fo/BhavCopy_NSE_FO_0_0_0_20240708_F_0000.csv.zip")
        with self.assertRaises(ValueError): archive_url("2024-07-05", host="example.com")

    def test_resume_hash_verification_and_no_silent_redownload(self):
        calls = []
        def get(url, timeout):
            calls.append(url)
            return ArchiveResponse(200, zipped(legacy()))
        with tempfile.TemporaryDirectory() as directory:
            with closing(NseEodAcquirer(directory, transport=get, min_interval_seconds=0)) as acquisition:
                first = acquisition.download_session("2024-07-05")
                self.assertEqual(first["status"], "downloaded")
                self.assertEqual(first["option_rows"], 2)
            with closing(NseEodAcquirer(directory, transport=get, min_interval_seconds=0)) as acquisition:
                cached = acquisition.download_session("2024-07-05")
                self.assertEqual(cached["status"], "cached")
                self.assertEqual(cached["sha256"], first["sha256"])
                Path(cached["path"]).write_bytes(b"corrupt")
                self.assertEqual(acquisition.download_session("2024-07-05")["status"], "integrity_failure")
            self.assertEqual(len(calls), 1)

    def test_missing_session_remains_gap(self):
        calls = []
        def get(url, timeout):
            calls.append(url)
            return ArchiveResponse(404)
        with tempfile.TemporaryDirectory() as directory, closing(NseEodAcquirer(directory, transport=get, min_interval_seconds=0)) as acquisition:
            report = acquisition.acquire("2024-07-01", "2024-07-05", sessions=["2024-07-02", "2024-07-05"], calendar_source="reviewed exchange sessions")
            self.assertEqual(len(calls), 2)
            self.assertEqual(report["counts"], {"missing": 2})
            self.assertEqual(report["paths"], [])
            self.assertFalse(report["complete"])
            self.assertTrue(Path(report["coverage_path"]).is_file())

    def test_rate_limit_is_provider_wide_and_persists_restart(self):
        calls, now = [], [1000.]
        def get(url, timeout):
            calls.append(url)
            return ArchiveResponse(429, headers={"Retry-After": "120"})
        with tempfile.TemporaryDirectory() as directory:
            with closing(NseEodAcquirer(directory, transport=get, clock=lambda: now[0], min_interval_seconds=0)) as acquisition:
                result = acquisition.acquire("2024-07-01", "2024-07-05", sessions=["2024-07-01", "2024-07-02", "2024-07-05"], calendar_source="test")
                self.assertEqual(result["counts"], {"deferred": 3})
            with closing(NseEodAcquirer(directory, transport=get, clock=lambda: now[0], min_interval_seconds=0)) as acquisition:
                self.assertEqual(acquisition.download_session("2024-07-05")["status"], "deferred")
            self.assertEqual(len(calls), 1)

    def test_network_failure_retries_are_bounded(self):
        calls = []
        def get(url, timeout):
            calls.append(url)
            raise TimeoutError("unreachable")
        with tempfile.TemporaryDirectory() as directory, closing(NseEodAcquirer(directory, transport=get, sleep=lambda _: None, min_interval_seconds=0)) as acquisition:
            self.assertEqual(acquisition.download_session("2024-07-05")["status"], "network_failure")
            self.assertEqual(len(calls), 3)

    def test_schema_and_session_mismatch_are_not_accepted(self):
        for content in (b"<html>blocked</html>", zipped("wrong,columns\n1,2\n"), zipped(legacy("04-Jul-2024"))):
            with self.subTest(content=content[:10]), tempfile.TemporaryDirectory() as directory, closing(NseEodAcquirer(directory, transport=lambda u, t: ArchiveResponse(200, content), min_interval_seconds=0)) as acquisition:
                self.assertEqual(acquisition.download_session("2024-07-05")["status"], "invalid_archive")
                self.assertEqual(acquisition.db.execute("SELECT count(*) FROM nse_archives").fetchone()[0], 0)

    def test_corrections_add_new_hash_without_overwriting_original(self):
        contents = [zipped(legacy(oi=1000)), zipped(legacy(oi=1100))]
        with tempfile.TemporaryDirectory() as directory, closing(NseEodAcquirer(directory, transport=lambda u,t: ArchiveResponse(200, contents.pop(0)), min_interval_seconds=0)) as acquisition:
            old = acquisition.download_session("2024-07-05")
            corrected = acquisition.download_session("2024-07-05", refresh=True)
            self.assertNotEqual(old["sha256"], corrected["sha256"])
            self.assertTrue(Path(old["path"]).is_file())
            self.assertTrue(Path(corrected["path"]).is_file())
            self.assertEqual(acquisition.db.execute("SELECT count(*) FROM nse_archives").fetchone()[0], 2)

    def test_required_calendar_is_explicit(self):
        with tempfile.TemporaryDirectory() as directory, closing(NseEodAcquirer(directory)) as acquisition:
            with self.assertRaises(ValueError): acquisition.acquire("2024-07-01", "2024-07-05", sessions=[], calendar_source="test")
            with self.assertRaises(ValueError): acquisition.acquire("2024-07-01", "2024-07-05", sessions=["2024-07-05"], calendar_source="")

    def test_import_missing_lots_stays_pending_and_explicit_clock_required(self):
        with tempfile.TemporaryDirectory() as directory, closing(FnoStore(Path(directory) / "db.sqlite")) as store:
            path = Path(directory) / "archive.zip"
            path.write_bytes(zipped(legacy()))
            result = import_nse_archive(store, path, session="2024-07-05", observed_at="2024-07-05T15:30:00+05:30", available_at="2024-07-05T18:00:00+05:30")
            self.assertEqual(result["quotes"], 2)
            self.assertEqual(result["pending_qualification"], 2)
            saved = store.records("snapshot")[0]
            self.assertIsNone(saved["quotes"][0]["lot_size"])
            self.assertEqual(saved["quotes"][0]["source_units"]["oi"], "underlying_quantity")
            with self.assertRaises(ValueError):
                import_nse_archive(store, path, session="2024-07-05", observed_at="2024-07-06T15:30:00+05:30", available_at="2024-07-06T18:00:00+05:30")

    def test_import_rejects_today_lot_without_historical_validity(self):
        from ktr_dashboard.fno_data import parse_nse_eod
        with tempfile.TemporaryDirectory() as directory, closing(FnoStore(Path(directory) / "db.sqlite")) as store:
            path = Path(directory) / "archive.zip"
            path.write_bytes(zipped(legacy()))
            quote = parse_nse_eod(path)[0]
            with self.assertRaises(ValueError):
                import_nse_archive(store, path, session="2024-07-05", observed_at="2024-07-05T15:30:00+05:30", available_at="2024-07-05T18:00:00+05:30", contract_metadata={quote["contract_id"]: {"lot_size": 65}})


if __name__ == "__main__": unittest.main()
