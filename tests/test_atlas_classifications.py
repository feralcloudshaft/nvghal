# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ktr_dashboard.atlas_classifications import (
    AtlasClassificationCsvError,
    classification_observations,
    load_atlas_classification_csv,
)


def write_csv(path: Path, *, captured_at: str = "2026-08-21T08:00:00+05:30", sector: str = "Energy") -> None:
    provenance = json.dumps({"record_id": "row-1"}).replace('"', '""')
    path.write_text(
        "symbol,effective_at,captured_at,sector,industry,source,provenance_json\n"
        f'RELIANCE,2026-08-21T00:00:00+05:30,{captured_at},{sector},Oil Gas & Consumable Fuels,unit,"{provenance}"\n',
        encoding="utf-8",
    )


class AtlasClassificationCsvTests(unittest.TestCase):
    def test_loads_one_reviewed_mapping_as_two_typed_observations(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "classifications.csv"
            write_csv(path)
            rows = load_atlas_classification_csv(path)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0].symbol, "RELIANCE")
        self.assertEqual(rows[0].sector, "Energy")
        observations = classification_observations(rows)
        self.assertEqual({row.feature_name for row in observations}, {"sector", "industry"})
        self.assertTrue(all(row.value for row in observations))

    def test_rejects_placeholder_labels(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "classifications.csv"
            write_csv(path, sector="Unknown")
            with self.assertRaisesRegex(AtlasClassificationCsvError, "non-placeholder"):
                load_atlas_classification_csv(path)

    def test_rejects_naive_timestamps(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "classifications.csv"
            write_csv(path, captured_at="2026-08-21T08:00:00")
            with self.assertRaisesRegex(AtlasClassificationCsvError, "explicit timezone"):
                load_atlas_classification_csv(path)

    def test_normalizes_timestamp_offsets_without_losing_dual_clocks(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "classifications.csv"
            write_csv(path)
            row = load_atlas_classification_csv(path)[0]
        self.assertEqual(row.effective_at.tzinfo.utcoffset(row.effective_at).total_seconds(), 19800)
        self.assertEqual(row.captured_at.tzinfo.utcoffset(row.captured_at).total_seconds(), 19800)
        self.assertLess(row.effective_at, row.captured_at)


if __name__ == "__main__":
    unittest.main()
