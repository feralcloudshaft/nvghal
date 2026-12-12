# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
import json
import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

from ktr_dashboard.feature_csv import FeatureCsvError, load_feature_csv
from ktr_dashboard.features import FeatureObservation
from ktr_dashboard.storage import SQLiteScannerStore


AT = datetime(2026, 8, 21, 9, 20, tzinfo=timezone.utc)


def observation(
    name: str,
    value=Decimal("15.2"),
    *,
    symbol: str = "*",
    effective_at: datetime = AT,
    captured_at: datetime | None = None,
) -> FeatureObservation:
    return FeatureObservation(
        symbol=symbol,
        feature_name=name,
        effective_at=effective_at,
        captured_at=captured_at or effective_at,
        value=value,
        source="unit",
        provenance={"record_id": f"{symbol}-{name}-{effective_at.isoformat()}"},
    )


class FeatureObservationTests(unittest.TestCase):
    def test_feature_key_normalizes_equivalent_timezones(self):
        utc = observation("vix")
        ist = FeatureObservation(
            symbol="*",
            feature_name="vix",
            effective_at=AT.astimezone(timezone(timedelta(hours=5, minutes=30))),
            captured_at=AT.astimezone(timezone(timedelta(hours=5, minutes=30))),
            value=Decimal("15.2"),
            source="unit",
            provenance=utc.provenance,
        )
        self.assertEqual(utc.feature_key, ist.feature_key)

    def test_rejects_float_and_naive_timestamps(self):
        with self.assertRaisesRegex(ValueError, "timezone-aware"):
            observation("vix", effective_at=datetime(2026, 8, 21, 9, 20)).validate()
        with self.assertRaisesRegex(ValueError, "Decimal"):
            observation("vix", value=15.2).validate()

    def test_csv_requires_explicit_timezone_and_nonempty_provenance(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "features.csv"
            path.write_text(
                "symbol,feature_name,effective_at,captured_at,value,value_type,source,provenance_json\n"
                "*,vix,2026-08-21T09:20:00,2026-08-21T09:20:01+00:00,15.2,decimal,unit,{}\n",
                encoding="utf-8",
            )
            with self.assertRaisesRegex(FeatureCsvError, "explicit timezone"):
                load_feature_csv(path)

    def test_csv_loads_typed_values(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "features.csv"
            provenance = json.dumps({"record_id": "one"}).replace('"', '""')
            path.write_text(
                "symbol,feature_name,effective_at,captured_at,value,value_type,source,provenance_json\n"
                f'RELIANCE,surveillance_eligible,2026-08-21T09:20:00+05:30,2026-08-21T09:20:01+05:30,true,bool,unit,"{provenance}"\n',
                encoding="utf-8",
            )
            rows = load_feature_csv(path)
        self.assertEqual(len(rows), 1)
        self.assertIs(rows[0].value, True)


class FeatureStorageTests(unittest.TestCase):
    def test_append_only_idempotency_and_as_of_resolution(self):
        store = SQLiteScannerStore()
        try:
            old = observation("vix", Decimal("16"), effective_at=AT - timedelta(hours=1))
            future_known = observation(
                "vix",
                Decimal("14"),
                effective_at=AT,
                captured_at=AT + timedelta(minutes=10),
            )
            exact = observation("relative_strength", Decimal("82"), symbol="RELIANCE")
            self.assertEqual(store.record_feature_observations((old, future_known, exact)), 3)
            self.assertEqual(store.record_feature_observations((old,)), 0)
            resolved = store.resolve_feature_observations(
                symbol="RELIANCE",
                feature_names=("vix", "relative_strength"),
                effective_at=AT,
                known_at=AT,
                max_age_seconds={"vix": 7200, "relative_strength": 86400},
            )
            self.assertEqual(resolved["vix"].value, Decimal("16"))
            self.assertEqual(resolved["relative_strength"].value, Decimal("82"))
            with self.assertRaisesRegex(sqlite3.IntegrityError, "immutable"):
                store.connection.execute("UPDATE feature_observations SET source='changed'")
            with self.assertRaisesRegex(sqlite3.IntegrityError, "immutable"):
                store.connection.execute("DELETE FROM feature_observations")
        finally:
            store.close()

    def test_stale_observation_is_not_resolved(self):
        store = SQLiteScannerStore()
        try:
            store.record_feature_observation(observation("vix", effective_at=AT - timedelta(days=2)))
            resolved = store.resolve_feature_observations(
                symbol="TCS",
                feature_names=("vix",),
                effective_at=AT,
                known_at=AT,
                max_age_seconds={"vix": 3600},
            )
            self.assertEqual(resolved, {})
        finally:
            store.close()

    def test_conflicting_logical_identity_is_rejected(self):
        store = SQLiteScannerStore()
        try:
            first = observation("vix", Decimal("15"))
            conflict = observation("vix", Decimal("16"))
            self.assertTrue(store.record_feature_observation(first))
            with self.assertRaisesRegex(ValueError, "conflicting feature observation identity"):
                store.record_feature_observation(conflict)
            self.assertEqual(store.table_count("feature_observations"), 1)
        finally:
            store.close()


if __name__ == "__main__":
    unittest.main()
