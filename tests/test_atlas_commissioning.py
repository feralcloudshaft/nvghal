import csv
import json
import tempfile
import unittest
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ktr_dashboard.atlas_commissioning import commission_atlas_classifications
from ktr_dashboard.market import Candle, Instrument, Segment
from ktr_dashboard.storage import SQLiteScannerStore


class AtlasCommissioningTests(unittest.TestCase):
    def test_copies_source_and_commissions_without_mutating_source(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source.sqlite3"
            target = root / "commission.sqlite3"
            classifications = root / "classifications.csv"
            timestamp = datetime(2026, 8, 19, tzinfo=timezone.utc)
            with SQLiteScannerStore(source) as store:
                instrument_id = store.upsert_instrument(
                    Instrument(
                        symbol="RELIANCE",
                        segment=Segment.CASH,
                        market_cap_cr=Decimal("0"),
                    ),
                )
                store.upsert_candles(
                    instrument_id,
                    "1d",
                    (
                        Candle(
                            timestamp,
                            Decimal("100"),
                            Decimal("101"),
                            Decimal("99"),
                            Decimal("100"),
                            Decimal("1000"),
                        ),
                    ),
                    source="test",
                )
            with classifications.open("w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(
                    handle,
                    fieldnames=(
                        "symbol", "effective_at", "captured_at", "sector",
                        "industry", "source", "provenance_json",
                    ),
                )
                writer.writeheader()
                writer.writerow(
                    {
                        "symbol": "RELIANCE",
                        "effective_at": "2026-08-21T00:00:00+00:00",
                        "captured_at": "2026-08-21T01:00:00+00:00",
                        "sector": "Energy",
                        "industry": "Oil Gas & Consumable Fuels",
                        "source": "test",
                        "provenance_json": json.dumps({"record_id": "test-1"}),
                    }
                )

            result = commission_atlas_classifications(
                source_database=source,
                commission_database=target,
                classifications=classifications,
            )

            self.assertTrue(target.exists())
            self.assertEqual(result.source_feature_observations_before, 0)
            self.assertEqual(result.source_feature_observations_after, 0)
            self.assertEqual(result.inserted_count, 2)
            self.assertEqual(result.commission_feature_observations_after, 2)
            self.assertEqual(result.resolved_at_latest_daily_anchor, 0)
            self.assertEqual(result.resolved_at_activation, 1)
            self.assertEqual(result.sqlite_integrity_check.lower(), "ok")
            with SQLiteScannerStore(source) as store:
                self.assertEqual(store.table_count("feature_observations"), 0)

    def test_refuses_to_replace_existing_commission_snapshot(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source.sqlite3"
            target = root / "commission.sqlite3"
            with SQLiteScannerStore(source):
                pass
            target.touch()
            classifications = root / "classifications.csv"
            classifications.write_text(
                "symbol,effective_at,captured_at,sector,industry,source,provenance_json\n"
                'RELIANCE,2026-08-21T00:00:00+00:00,2026-08-21T01:00:00+00:00,Energy,Oil Gas & Consumable Fuels,test,"{""record_id"":""test-1""}"\n',
                encoding="utf-8",
            )
            with self.assertRaisesRegex(FileExistsError, "already exists"):
                commission_atlas_classifications(
                    source_database=source,
                    commission_database=target,
                    classifications=classifications,
                )


if __name__ == "__main__":
    unittest.main()
