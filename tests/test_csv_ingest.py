# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
import tempfile
import unittest
from pathlib import Path

from ktr_dashboard.csv_ingest import CsvIngestError, load_candles_csv


class CsvIngestTests(unittest.TestCase):
    def _file(self, body: str) -> Path:
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        path = Path(root.name) / "candles.csv"
        path.write_text(body, encoding="utf-8")
        return path

    def test_loads_and_sorts_reviewed_rows_by_symbol(self):
        path = self._file(
            "symbol,timestamp,open,high,low,close,volume\n"
            "ABC,2026-08-13T15:30:00+05:30,100,103,99,102,1000000\n"
            "ABC,2026-08-12T15:30:00+05:30,98,101,97,100,900000\n"
            "XYZ,2026-08-13T15:30:00+05:30,200,205,198,204,500000\n"
        )
        rows = load_candles_csv(path)
        self.assertEqual(tuple(rows), ("ABC", "XYZ"))
        self.assertLess(rows["ABC"][0].timestamp, rows["ABC"][1].timestamp)

    def test_rejects_duplicate_timestamp_without_silent_repair(self):
        path = self._file(
            "symbol,timestamp,open,high,low,close,volume\n"
            "ABC,2026-08-13T15:30:00+05:30,100,103,99,102,1000000\n"
            "ABC,2026-08-13T15:30:00+05:30,100,103,99,102,1000000\n"
        )
        with self.assertRaisesRegex(CsvIngestError, "duplicate"):
            load_candles_csv(path)

    def test_rejects_missing_schema(self):
        path = self._file("symbol,timestamp,close\nABC,2026-08-13,100\n")
        with self.assertRaisesRegex(CsvIngestError, "missing required columns"):
            load_candles_csv(path)


if __name__ == "__main__":
    unittest.main()
