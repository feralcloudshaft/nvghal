# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
import sqlite3
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

from ktr_dashboard.contracts import Candidate, CandidateStage, Horizon, SignalEvent
from ktr_dashboard.features import FeatureObservation
from ktr_dashboard.market import Candle, Instrument, Segment
from ktr_dashboard.scanner_engine import (
    ScanInput,
    ScanPrerequisites,
    ScannerDefinition,
    ScannerEngine,
    ScannerRegistry,
)
from ktr_dashboard.storage import SCHEMA_VERSION, SQLiteScannerStore


START = datetime(2026, 1, 1, tzinfo=timezone.utc)


def candle(
    day: int,
    close: str | Decimal,
    volume: str | Decimal = "1000000",
    spread: str | Decimal = "1",
) -> Candle:
    price = Decimal(str(close))
    size = Decimal(str(spread))
    return Candle(
        timestamp=START + timedelta(days=day),
        open=price - min(Decimal("0.25"), size),
        high=price + size,
        low=price - size,
        close=price,
        volume=Decimal(str(volume)),
    )


def flag_rows(*, trigger: bool = True) -> list[Candle]:
    rows = [
        candle(day, Decimal("100") + Decimal(day) * Decimal("0.30"), "1000000", "2")
        for day in range(44)
    ]
    rows.extend(
        candle(day, close, "1000000", "2")
        for day, close in enumerate(
            ("115", "117", "119", "121", "123", "125", "127", "129", "131", "133"),
            44,
        )
    )
    rows.extend(
        candle(day, close, "500000", "0.40")
        for day, close in enumerate(("132", "131.5", "132.5", "131.8", "132"), 54)
    )
    rows.append(
        candle(
            59,
            "134.5" if trigger else "132.2",
            "1600000" if trigger else "600000",
            "1" if trigger else "0.40",
        )
    )
    return rows


def candidate_for(timestamp: datetime) -> Candidate:
    result = Candidate(
        symbol="PERSIST",
        exchange="NSE",
        segment="cash",
        horizon=Horizon.SWING,
        setup="test_setup",
        stage=CandidateStage.TRIGGERED,
        rule_version="test-v1",
        data_timestamp=timestamp,
        captured_at=timestamp + timedelta(minutes=5),
        entry=Decimal("105.25"),
        invalidation=Decimal("100.10"),
        target=Decimal("120.70"),
        score=Decimal("88.50"),
        evidence={"pivot": "105.25", "ratio": Decimal("1.75")},
        warnings=("review",),
    )
    result.validate()
    return result


class SQLiteStorageTests(unittest.TestCase):
    def test_migrations_are_repeatable_and_persist_across_reopen(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "scanner.sqlite3"
            first = SQLiteScannerStore(path)
            self.assertEqual(first.schema_version, SCHEMA_VERSION)
            self.assertEqual(
                first.connection.execute("SELECT COUNT(*) FROM schema_migrations").fetchone()[0],
                SCHEMA_VERSION,
            )
            first.close()

            second = SQLiteScannerStore(path)
            self.assertEqual(second.schema_version, SCHEMA_VERSION)
            self.assertEqual(
                second.connection.execute("SELECT COUNT(*) FROM schema_migrations").fetchone()[0],
                SCHEMA_VERSION,
            )
            second.close()

    def test_instrument_and_candle_upserts_are_idempotent_and_exact(self):
        store = SQLiteScannerStore()
        try:
            instrument = Instrument("persist", Segment.CASH, Decimal("900"))
            first_id = store.upsert_instrument(
                instrument,
                metadata={"index": "NIFTY500"},
                updated_at=START,
            )
            second_id = store.upsert_instrument(
                Instrument("PERSIST", Segment.CASH, Decimal("950"), suspended=True),
                metadata={"index": "NIFTY500", "reviewed": True},
                updated_at=START + timedelta(hours=1),
            )
            self.assertEqual(first_id, second_id)
            self.assertEqual(store.table_count("instruments"), 1)
            stored_instrument = store.get_instrument(first_id)
            self.assertEqual(stored_instrument["market_cap_cr"], "950")
            self.assertTrue(stored_instrument["suspended"])
            self.assertTrue(stored_instrument["metadata"]["reviewed"])

            original = candle(0, "100.125", "123456")
            corrected = Candle(
                original.timestamp,
                original.open,
                original.high,
                original.low,
                Decimal("100.250"),
                original.volume,
            )
            store.upsert_candles(first_id, "1d", [original], source="unit", observed_at=START)
            store.upsert_candles(
                first_id,
                "1d",
                [corrected],
                source="correction",
                observed_at=START + timedelta(hours=1),
            )
            self.assertEqual(store.table_count("candles"), 1)
            loaded = store.load_candles(first_id, "1d")
            self.assertEqual(loaded[0].close, Decimal("100.250"))
            self.assertEqual(loaded[0].volume, Decimal("123456"))
        finally:
            store.close()

    def test_candidate_round_trip_preserves_decimals_evidence_and_timestamps(self):
        store = SQLiteScannerStore()
        try:
            store.begin_scan_run(
                "round-trip",
                horizon=Horizon.SWING,
                timeframe="1d",
                requested_at=START,
                registry_version="registry-v1",
                source="unit",
            )
            candidate = candidate_for(START)
            first_key = store.upsert_candidate("round-trip", candidate)
            second_key = store.upsert_candidate("round-trip", candidate)
            self.assertEqual(first_key, second_key)
            self.assertEqual(store.table_count("candidates"), 1)
            restored = store.list_candidates(run_id="round-trip")[0]
            self.assertEqual(restored, candidate)
            self.assertEqual(restored.evidence["ratio"], Decimal("1.75"))
            self.assertEqual(restored.data_timestamp, START)
        finally:
            store.close()

    def test_signal_events_dedupe_and_database_rejects_mutation(self):
        store = SQLiteScannerStore()
        try:
            event = SignalEvent(
                symbol="PERSIST",
                setup="test_setup",
                rule_version="test-v1",
                horizon=Horizon.SWING,
                stage=CandidateStage.TRIGGERED,
                trigger_timestamp=START,
                source="unit",
                payload={"evidence": {"pivot": Decimal("105.25")}},
            )
            self.assertTrue(store.record_signal_event(event))
            self.assertFalse(store.record_signal_event(event))
            self.assertEqual(store.table_count("signal_events"), 1)
            self.assertEqual(
                store.list_signal_events()[0].payload["evidence"]["pivot"],
                Decimal("105.25"),
            )
            with self.assertRaisesRegex(sqlite3.IntegrityError, "immutable"):
                store.connection.execute(
                    "UPDATE signal_events SET source = 'changed' WHERE event_key = ?",
                    (event.event_key,),
                )
            with self.assertRaisesRegex(sqlite3.IntegrityError, "immutable"):
                store.connection.execute(
                    "DELETE FROM signal_events WHERE event_key = ?", (event.event_key,)
                )
            self.assertEqual(store.table_count("signal_events"), 1)
        finally:
            store.close()

    def test_signal_event_candidate_links_are_scoped_to_the_requested_run(self):
        """Alert delivery may only read immutable events linked to its scan run."""
        store = SQLiteScannerStore()
        try:
            store.begin_scan_run(
                "first-run",
                horizon=Horizon.SWING,
                timeframe="1d",
                requested_at=START,
                registry_version="registry-v1",
                source="unit",
            )
            first = candidate_for(START)
            first_key = store.upsert_candidate("first-run", first)
            first_event = SignalEvent(
                symbol=first.symbol,
                setup=first.setup,
                rule_version=first.rule_version,
                horizon=first.horizon,
                stage=first.stage,
                trigger_timestamp=first.data_timestamp,
                source="unit",
            )
            self.assertTrue(store.record_signal_event(first_event, candidate_key=first_key))

            second_stamp = START + timedelta(days=1)
            store.begin_scan_run(
                "second-run",
                horizon=Horizon.SWING,
                timeframe="1d",
                requested_at=second_stamp,
                registry_version="registry-v1",
                source="unit",
            )
            second = candidate_for(second_stamp)
            second_key = store.upsert_candidate("second-run", second)
            second_event = SignalEvent(
                symbol=second.symbol,
                setup=second.setup,
                rule_version=second.rule_version,
                horizon=second.horizon,
                stage=second.stage,
                trigger_timestamp=second.data_timestamp,
                source="unit",
            )
            self.assertTrue(store.record_signal_event(second_event, candidate_key=second_key))

            self.assertEqual(store.list_signal_event_candidates(run_id="first-run"), ((first_event, first),))
            self.assertEqual(store.list_signal_event_candidates(run_id="second-run"), ((second_event, second),))
        finally:
            store.close()

    def test_transaction_rolls_back_all_writes(self):
        store = SQLiteScannerStore()
        try:
            with self.assertRaises(RuntimeError):
                with store.transaction():
                    store.upsert_instrument(
                        Instrument("ROLLBACK", Segment.CASH, Decimal("1000")),
                        updated_at=START,
                    )
                    raise RuntimeError("force rollback")
            self.assertEqual(store.table_count("instruments"), 0)
        finally:
            store.close()

    def test_rejects_unknown_dynamic_table_name(self):
        store = SQLiteScannerStore()
        try:
            with self.assertRaises(ValueError):
                store.table_count("signal_events; DROP TABLE instruments")
        finally:
            store.close()


class ScannerEngineTests(unittest.TestCase):
    def setUp(self):
        self.store = SQLiteScannerStore()
        self.engine = ScannerEngine(self.store)

    def tearDown(self):
        self.store.close()

    def test_default_registry_contains_every_required_setup_family(self):
        self.assertEqual(
            self.engine.registry.scanner_ids,
            (
                "bullish_flag",
                "high_tight_flag",
                "ema10_pullback",
                "ema20_pullback",
                "ema20_undercut",
                "volatility_contraction",
                "big_base",
                "relative_strength_breakout",
                "multi_year_breakout",
                "new_listing_base",
                "opening_range_momentum",
                "ktr_intraday_relative_volume",
                "overnight_momentum",
                "ktr_overnight_momentum_pro",
                "ktr_oversold_reversal",
            ),
        )
        self.assertEqual(len(self.engine.registry.version), 16)

    def test_flag_run_persists_inputs_candidate_evidence_and_event(self):
        rows = flag_rows()
        result = self.engine.run(
            [
                ScanInput(
                    Instrument("FLAGTEST", Segment.CASH, Decimal("1500")),
                    rows,
                    enabled_scanners=("bullish_flag",),
                )
            ],
            run_id="flag-run",
            captured_at=rows[-1].timestamp,
            source="unit",
        )
        self.assertEqual(result.status, "completed")
        self.assertEqual(len(result.candidates), 1)
        self.assertEqual(result.candidates[0].stage, CandidateStage.TRIGGERED)
        self.assertEqual(result.new_signal_events, 1)
        self.assertEqual(self.store.table_count("instruments"), 1)
        self.assertEqual(self.store.table_count("candles"), 60)
        self.assertEqual(self.store.table_count("candidates"), 1)
        self.assertEqual(self.store.table_count("signal_events"), 1)
        evaluation = result.evaluations[0]
        self.assertEqual(evaluation.status, "passed")
        self.assertEqual(evaluation.evidence["pivot"], result.candidates[0].evidence["pivot"])
        self.assertEqual(evaluation.evidence["data_timestamp"], rows[-1].timestamp.isoformat())
        self.assertEqual(evaluation.evidence["captured_at"], rows[-1].timestamp.isoformat())
        persisted = self.store.list_candidates(run_id="flag-run")[0]
        self.assertEqual(persisted.evidence, result.candidates[0].evidence)
        run = self.store.get_scan_run("flag-run")
        self.assertEqual(run["metadata"]["candidate_count"], 1)
        self.assertEqual(persisted.evidence["timeframe"], "1d")
        self.assertEqual(persisted.evidence["completed_bar"], True)
        self.assertEqual(persisted.evidence["risk_reward"], "3.00")
        self.assertEqual(
            persisted.evidence["forming_through_timestamp"],
            rows[-2].timestamp.isoformat(),
        )

    def test_rerunning_same_identity_is_idempotent(self):
        rows = flag_rows()
        job = ScanInput(
            Instrument("FLAGTEST", Segment.CASH, Decimal("1500")),
            rows,
            enabled_scanners=("bullish_flag",),
        )
        first = self.engine.run(
            [job], run_id="same-run", captured_at=rows[-1].timestamp, source="unit"
        )
        second = self.engine.run(
            [job], run_id="same-run", captured_at=rows[-1].timestamp, source="unit"
        )
        self.assertEqual(first.new_signal_events, 1)
        self.assertEqual(second.new_signal_events, 0)
        self.assertEqual(self.store.table_count("scan_runs"), 1)
        self.assertEqual(self.store.table_count("instruments"), 1)
        self.assertEqual(self.store.table_count("candles"), 60)
        self.assertEqual(self.store.table_count("candidates"), 1)
        self.assertEqual(self.store.table_count("signal_events"), 1)

    def test_persisted_snapshot_mode_creates_results_without_rewriting_inputs(self):
        rows = flag_rows()
        instrument = Instrument("SNAPSHOT", Segment.CASH, Decimal("1500"))
        instrument_id = self.store.upsert_instrument(instrument, updated_at=rows[-1].timestamp)
        self.store.upsert_candles(instrument_id, "1d", rows, source="authoritative", observed_at=rows[-1].timestamp)
        before = self.store.connection.execute(
            "SELECT source, observed_at FROM candles WHERE instrument_id = ? ORDER BY timestamp LIMIT 1",
            (instrument_id,),
        ).fetchone()
        result = self.engine.run(
            [ScanInput(instrument, rows, enabled_scanners=("bullish_flag",))],
            run_id="persisted-snapshot",
            captured_at=rows[-1].timestamp,
            source="persisted_snapshot_evaluation",
            persist_inputs=False,
        )
        after = self.store.connection.execute(
            "SELECT source, observed_at FROM candles WHERE instrument_id = ? ORDER BY timestamp LIMIT 1",
            (instrument_id,),
        ).fetchone()
        self.assertEqual(result.status, "completed")
        self.assertEqual((after["source"], after["observed_at"]), (before["source"], before["observed_at"]))
        self.assertEqual(self.store.table_count("candidates"), 1)

    def test_all_default_evaluators_run_when_prerequisites_are_available(self):
        rows = flag_rows()
        job = ScanInput(
            Instrument(
                "ALLSETUPS",
                Segment.CASH,
                Decimal("2500"),
                listing_date=date(2025, 12, 1),
            ),
            rows,
            prerequisites=ScanPrerequisites(
                as_of=rows[-1].timestamp.date(),
                support=Decimal("131"),
                resistance=Decimal("150"),
                big_base_window=60,
            ),
        )
        result = self.engine.run(
            [job], run_id="all-setups", captured_at=rows[-1].timestamp, source="unit"
        )
        self.assertEqual(
            {item.scanner_id for item in result.evaluations},
            set(self.engine.registry.scanner_ids),
        )
        self.assertNotIn("error", {item.status for item in result.evaluations})
        self.assertIn("skipped", {item.status for item in result.evaluations})

    def test_missing_setup_prerequisites_are_explicit_skips(self):
        rows = flag_rows()
        result = self.engine.run(
            [
                ScanInput(
                    Instrument("SKIPS", Segment.CASH, Decimal("1000")),
                    rows,
                    prerequisites=ScanPrerequisites(big_base_window=None),
                    enabled_scanners=("new_listing_base", "big_base"),
                )
            ],
            run_id="skip-run",
            captured_at=rows[-1].timestamp,
        )
        self.assertEqual(result.status, "completed")
        self.assertEqual({item.status for item in result.evaluations}, {"skipped"})
        reasons = {reason for item in result.evaluations for reason in item.reasons}
        self.assertIn("missing_prerequisite:listing_date", reasons)
        self.assertIn("missing_prerequisite:big_base_window", reasons)
        self.assertEqual(self.store.table_count("candidates"), 0)

    def test_point_in_time_features_are_resolved_with_provenance(self):
        rows = flag_rows()
        values = {
            "avg_traded_value_cr": Decimal("100"),
            "rsi14": Decimal("60"),
            "relative_strength": Decimal("5"),
            "delivery_pct": Decimal("55"),
            "proximity_52week_high_pct": Decimal("95"),
            "close_in_day_range_pct": Decimal("75"),
            "volume_ratio": Decimal("2.2"),
            "close_above_prior_20day_high": True,
            "ema20_above_ema50": True,
            "surveillance_eligible": True,
            "earnings_clear": True,
            "broad_market_above_ema20": True,
            "vix": Decimal("15"),
            "scan_minute_ist": 850,
        }
        observations = tuple(
            FeatureObservation(
                symbol="*" if name in {"vix", "broad_market_above_ema20"} else "FEATURED",
                feature_name=name,
                effective_at=rows[-1].timestamp,
                captured_at=rows[-1].timestamp,
                value=value,
                source="unit_feature_feed",
                provenance={"record_id": f"featured-{name}"},
            )
            for name, value in values.items()
        )
        self.assertEqual(self.store.record_feature_observations(observations), len(values))
        result = self.engine.run(
            [
                ScanInput(
                    Instrument("FEATURED", Segment.CASH, Decimal("2500")),
                    rows,
                    enabled_scanners=("overnight_momentum",),
                )
            ],
            run_id="feature-resolved",
            captured_at=rows[-1].timestamp,
            source="unit",
        )
        self.assertEqual(result.evaluations[0].status, "passed", result.evaluations[0].reasons)
        self.assertEqual(len(result.evaluations[0].evidence["feature_provenance"]), len(values))
        self.assertEqual(
            result.candidates[0].rule_version,
            "overnight-momentum-v3-full-nse-universe",
        )

    def test_scanner_exception_is_isolated_and_marks_run_with_errors(self):
        def explode(rows, values):
            raise RuntimeError("broken evaluator")

        definition = ScannerDefinition(
            scanner_id="broken",
            rule_version="broken-v1",
            evaluator=explode,
            candidate_builder=lambda *args: None,
        )
        engine = ScannerEngine(self.store, ScannerRegistry((definition,)))
        rows = flag_rows()
        result = engine.run(
            [
                ScanInput(
                    Instrument("BROKEN", Segment.CASH, Decimal("1000")),
                    rows,
                )
            ],
            run_id="broken-run",
            captured_at=rows[-1].timestamp,
        )
        self.assertEqual(result.status, "completed_with_errors")
        self.assertEqual(result.evaluations[0].status, "error")
        self.assertIn("RuntimeError: broken evaluator", result.evaluations[0].error)
        self.assertIn("data_timestamp", result.evaluations[0].evidence)
        self.assertEqual(self.store.get_scan_run("broken-run")["metadata"]["error_count"], 1)
        self.assertEqual(result.new_signal_events, 1)
        failed_events = self.store.list_signal_events()
        self.assertEqual(len(failed_events), 1)
        self.assertEqual(failed_events[0].stage, CandidateStage.FAILED)
        self.assertEqual(
            failed_events[0].payload["event_type"],
            "scanner_evaluation_failure",
        )

        replay = engine.run(
            [ScanInput(Instrument("BROKEN", Segment.CASH, Decimal("1000")), rows)],
            run_id="broken-replay",
            captured_at=rows[-1].timestamp,
        )
        self.assertEqual(replay.new_signal_events, 0)
        self.assertEqual(self.store.table_count("signal_events"), 1)

    def test_invalid_candle_order_fails_run_and_records_failure(self):
        rows = flag_rows()
        rows[-1], rows[-2] = rows[-2], rows[-1]
        with self.assertRaisesRegex(ValueError, "strictly increasing"):
            self.engine.run(
                [ScanInput(Instrument("BAD", Segment.CASH, Decimal("1000")), rows)],
                run_id="failed-run",
                captured_at=START + timedelta(days=70),
            )
        run = self.store.get_scan_run("failed-run")
        self.assertEqual(run["status"], "failed")
        self.assertIn("strictly increasing", run["error"])
        self.assertEqual(self.store.table_count("candidates"), 0)

    def test_unknown_scanner_and_duplicate_registry_ids_are_rejected(self):
        rows = flag_rows()
        with self.assertRaisesRegex(ValueError, "unknown scanners"):
            self.engine.run(
                [
                    ScanInput(
                        Instrument("UNKNOWN", Segment.CASH, Decimal("1000")),
                        rows,
                        enabled_scanners=("not_registered",),
                    )
                ],
                run_id="unknown-run",
                captured_at=rows[-1].timestamp,
            )
        definition = ScannerDefinition("one", "v1", lambda rows, values: None, lambda *args: None)
        with self.assertRaisesRegex(ValueError, "duplicate scanner_id"):
            ScannerRegistry((definition, definition))

    def test_engine_has_no_broker_order_surface(self):
        public_callables = {
            name
            for name in dir(self.engine)
            if not name.startswith("_") and callable(getattr(self.engine, name))
        }
        self.assertFalse(any("order" in name.lower() for name in public_callables))


if __name__ == "__main__":
    unittest.main()
