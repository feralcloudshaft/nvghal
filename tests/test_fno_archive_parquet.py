# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
"""Bulk history keeps actual provenance, all identities, and verifies resumable output."""
import json
import hashlib
import os
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
import zipfile

try:
    import pyarrow.parquet as pq
    HAS_PYARROW = True
except (ImportError, ModuleNotFoundError):
    HAS_PYARROW = False
    pq = None

from ktr_dashboard.fno_archive_parquet import convert_archives, sha256_file, _exclusive_output
from ktr_dashboard.fno_archive_parquet import (compatible_fingerprints, converter_fingerprint,
    PROVIDER_ONLY_COMPATIBILITY_TARGET, PROVIDER_ONLY_PREDECESSORS)


def add_archive(root, session, text, rows):
    root.mkdir(exist_ok=True)
    path = root / (session + ".zip")
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("fo.csv", text)
    digest = sha256_file(path)
    with closing(sqlite3.connect(root / "archive-manifest.sqlite3")) as db:
        db.execute("CREATE TABLE IF NOT EXISTS nse_archives(session TEXT,sha256 TEXT,url TEXT,path TEXT,acquired_at TEXT,option_rows INTEGER,schema TEXT,PRIMARY KEY(session,sha256))")
        db.execute("INSERT INTO nse_archives VALUES(?,?,?,?,?,?,?)", (session, digest,
                   "https://nsearchives.nseindia.com/fixture.zip", path.name,
                   "2026-09-12T18:00:00+00:00", rows, "fixture"))
        db.commit()
    return path


@unittest.skipUnless(HAS_PYARROW, "pyarrow is not installed in the environment")
class ArchiveParquetTests(unittest.TestCase):
    def test_reviewed_provider_edit_reuses_only_exact_predecessor_pair(self):
        current = converter_fingerprint()
        # Bind the test fixture to the explicit reviewed target, then verify a
        # subsequent parser change cannot reuse those historical partitions.
        current["code_files"]["fno_data.py"] = PROVIDER_ONLY_COMPATIBILITY_TARGET
        predecessor = hashlib.sha256(json.dumps(PROVIDER_ONLY_PREDECESSORS[0], sort_keys=True).encode()).hexdigest()
        self.assertIn(predecessor, compatible_fingerprints(current))
        changed = dict(current, code_files=dict(current["code_files"], **{"fno_data.py": "changed-parser"}))
        self.assertNotIn(predecessor, compatible_fingerprints(changed))
        with patch('ktr_dashboard.fno_archive_parquet.REVIEWED_WRITE_SEMANTICS_SHA256', 'changed-writer'):
            self.assertEqual(compatible_fingerprints(current), [current['sha256']])

    def test_two_processes_complete_with_visible_child_failure_and_exclusive_coordinator(self):
        template = "INSTRUMENT,SYMBOL,EXPIRY_DT,STRIKE_PR,OPTION_TYP,TIMESTAMP,OPEN_INT,CONTRACTS\nOPTSTK,ACME,26-Sep-2024,100,CE,{day}-Sep-2024,1500,12\n"
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source, output = root / "source", root / "output"
            for day in (17, 18, 19, 20):
                add_archive(source, f"2024-09-{day}", template.format(day=day), 2 if day == 20 else 1)
            with _exclusive_output(output), self.assertRaisesRegex(RuntimeError, "Another converter"):
                convert_archives(source, output, workers=2)
            result = convert_archives(source, output, workers=2)
            self.assertEqual(result["counts"], {"converted": 3, "failed": 1})
            self.assertTrue(all(pid != os.getpid() for pid in result["worker_pids"]))
            self.assertEqual(len(result["worker_pids"]), 2)
            self.assertEqual(result["max_inflight_archives"], 2)
            self.assertEqual(result["failures"][0]["session"], "2024-09-20")
            self.assertEqual(len(json.loads((output / "membership.json").read_text())["sessions"]), 3)
            repeat = convert_archives(source, output, workers=2)
            self.assertEqual(repeat["counts"], {"skipped_verified": 3, "failed": 1})

    def test_full_contracts_clocks_units_membership_and_verified_resume(self):
        legacy = "INSTRUMENT,SYMBOL,EXPIRY_DT,STRIKE_PR,OPTION_TYP,TIMESTAMP,OPEN_INT,CONTRACTS,CLOSE,CHG_IN_OI\nOPTSTK,ACME,26-Sep-2024,100,CE,19-Sep-2024,1500,12,10,500\nOPTIDX,NIFTY,26-Sep-2024,25000,PE,19-Sep-2024,6500,50,120,1000\n"
        merger = "FinInstrmTp,TckrSymb,XpryDt,FininstrmActlXpryDt,FinInstrmId,StrkPric,OptnTp,TradDt,OpnIntrst,TtlTradgVol,NewBrdLotQty\nSTO,IDFC,2024-10-31,2024-10-09,109762,121,CE,2024-10-07,1000,20,5000\nSTO,IDFC,2024-11-28,2024-10-09,114424,121,CE,2024-10-07,2000,30,5000\n"
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            archive_root, output = root / "source", root / "output"
            first_source = add_archive(archive_root, "2024-09-19", legacy, 2)
            first = convert_archives(archive_root, output)
            self.assertEqual(first["counts"], {"converted": 1})
            self.assertEqual(first["option_rows"], 2)
            file = output / first["selected_files"][0]["path"]
            quotes = pq.ParquetFile(file).read().to_pylist()
            self.assertEqual({q["right"] for q in quotes}, {"CE", "PE"})
            self.assertTrue(all(q["observed_at"] is None and q["received_at"] is None for q in quotes))
            self.assertTrue(all(q["archive_acquired_at"].startswith("2026-") for q in quotes))
            self.assertTrue(all(q["oi_unit"] == "underlying_quantity" and q["volume_unit"] == "contracts" for q in quotes))
            self.assertTrue(all(q["lot_size"] is None and q["oi_contracts"] is None for q in quotes))
            before = file.stat().st_mtime_ns
            second = convert_archives(archive_root, output)
            self.assertEqual(second["counts"], {"skipped_verified": 1})
            self.assertEqual(file.stat().st_mtime_ns, before)
            member = json.loads((output / "membership.json").read_text())["sessions"]["2024-09-19"]
            self.assertEqual(member["stock_symbols"], ["ACME"])
            self.assertEqual(member["index_symbols"], ["NIFTY"])
            add_archive(archive_root, "2024-10-07", merger, 2)
            delta = convert_archives(archive_root, output)
            self.assertEqual(delta["counts"], {"skipped_verified": 1, "converted": 1})
            newfile = output / delta["selected_files"][1]["path"]
            revised = pq.ParquetFile(newfile).read().to_pylist()
            self.assertEqual(len({q["contract_id"] for q in revised}), 2)
            self.assertEqual({str(q["expiry"]) for q in revised}, {"2024-10-09"})
            self.assertEqual({str(q["nominal_expiry"]) for q in revised}, {"2024-10-31", "2024-11-28"})
            self.assertEqual({q["source_instrument_id"] for q in revised}, {"109762", "114424"})
            self.assertTrue(all(q["oi_unit"] == "unknown" and q["lot_size"] == 5000 for q in revised))
            self.assertTrue(all(json.loads(q["payload"])["expiry_adjusted_from_nominal"] for q in revised))
            file.write_bytes(b"corrupt output")
            repaired = convert_archives(archive_root, output)
            self.assertEqual(repaired["counts"], {"converted": 1, "skipped_verified": 1})
            first_source.write_bytes(b"corrupt source")
            failed = convert_archives(archive_root, output)
            self.assertEqual(failed["counts"], {"failed": 1, "skipped_verified": 1})
            self.assertIn("SHA256 mismatch", failed["failures"][0]["error"])
            self.assertFalse((output / "fno.sqlite3").exists())

    def test_source_manifest_count_mismatch_is_recorded_without_partial_output(self):
        text = "INSTRUMENT,SYMBOL,EXPIRY_DT,STRIKE_PR,OPTION_TYP,TIMESTAMP,OPEN_INT,CONTRACTS\nOPTSTK,ACME,26-Sep-2024,100,CE,19-Sep-2024,1500,12\n"
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            add_archive(root / "source", "2024-09-19", text, 2)
            result = convert_archives(root / "source", root / "output")
            self.assertEqual(result["counts"], {"failed": 1})
            self.assertIn("row count differs", result["failures"][0]["error"])
            self.assertFalse(list((root / "output").rglob("*.parquet")))


if __name__ == "__main__":
    unittest.main()
