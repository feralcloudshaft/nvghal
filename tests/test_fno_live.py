"""Live orchestration acceptance without network, credentials, or Telegram sends."""
import asyncio
from contextlib import closing
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
import tempfile
import threading
import unittest
from unittest.mock import AsyncMock, patch

from ktr_dashboard.fno_data import CoverageError
from ktr_dashboard.fno_live import DeliveryWorker, InstanceLock, cadence_capacity, cadence_slot, required_stream_keys, run_live, snapshot_for_symbol, _bar_from_history, _stop_delivery_workers
from ktr_dashboard.fno_runtime import load_config


def contract(symbol="ACME", right="CE", strike=100, token="123"):
    return dict(contract_id=f"{symbol}|2026-09-29|{strike}|{right}", symbol=symbol, kind="stock",
                expiry="2026-09-29", expiry_type="monthly", strike=strike, right=right, lot_size=50, tick_size=.05,
                instrument_key=f"NSE_FO|{token}", security_id=token, underlying_key=f"NSE_EQ|{symbol}", source="upstox")


class FakeClock(datetime):
    @classmethod
    def now(cls, tz=None):
        value = datetime(2026, 9, 14, 5, 0, tzinfo=timezone.utc)
        return value.astimezone(tz) if tz else value.replace(tzinfo=None)


class FakeUpstox:
    def __init__(self, *args, **kwargs):
        pass

    def chain(self, key, expiry, rows):
        at = "2026-09-14T05:00:00+00:00"
        return dict(source="upstox", observed_at=at, received_at=at, complete=True, coverage_failures=[],
                    quotes=[dict(row, oi=100, volume=50, ltp=5, bid=4.9, ask=5.1, iv=20,
                                 greeks={}, source_units={"oi": "contracts", "volume": "contracts"}, observed_at=at,
                                 received_at=at, field_observed_at={"oi": at, "volume": at, "ltp": at}) for row in rows])

    def history(self, *args, **kwargs):
        return []

    def instrument_master(self):
        return [dict(segment="NSE_FO", instrument_type=right, underlying_symbol="ACME", underlying_key="NSE_EQ|ACME",
                     underlying_type="EQUITY", weekly=False, expiry="2026-09-29", strike_price=100,
                     lot_size=50, tick_size=5, instrument_key=f"NSE_FO|{token}", exchange_token=token)
                for right, token in (("CE", "123"), ("PE", "124"))]


async def fake_stream(keys, **kwargs):
    yield {"status": "connected", "source": "upstox"}
    yield {"instrument_key": "NSE_EQ|ACME", "fields": {"ltp": 100, "volume": 10},
           "observed_at": "2026-09-14T05:00:00+00:00", "received_at": "2026-09-14T05:00:00+00:00"}
    await asyncio.sleep(30)


class FnoLiveTests(unittest.TestCase):
    def test_shutdown_deadline_records_stalled_worker_without_releasing_ownership(self):
        finish, stop = threading.Event(), threading.Event()
        worker = threading.Thread(target=finish.wait, name="blocked-artifact", daemon=True)
        worker.start()
        owner = InstanceLock(Path("unused"))
        try:
            with patch("ktr_dashboard.fno_live._failure") as failure:
                asyncio.run(_stop_delivery_workers([worker], stop, owner, object(), {"worker_shutdown_timeout_seconds": 0}))
                self.assertEqual(failure.call_args.args[1], "delivery_worker_shutdown_pending")
                self.assertEqual(owner.pending_workers, [worker])
                self.assertTrue(stop.is_set())
        finally:
            finish.set()
            worker.join(1)

    def test_slow_artifact_builder_does_not_block_network_lane(self):
        started, finish, sent, stop = (threading.Event() for _ in range(4))
        class Queue:
            def __init__(self, path): pass
            def drain_builds(self, **kwargs):
                started.set()
                finish.wait(2)
            def drain_delivery(self, transport, **kwargs): sent.set()
            def close(self): pass
        with patch("ktr_dashboard.fno_live.FnoOutbox", Queue), patch("ktr_dashboard.fno_live.TelegramTransport.from_env", return_value=object()):
            builder = DeliveryWorker(Path("unused"), stop, builds=True)
            sender = DeliveryWorker(Path("unused"), stop, builds=False)
            builder.start()
            try:
                self.assertTrue(started.wait(1))
                sender.start()
                self.assertTrue(sent.wait(1), "new first text must dispatch while report build remains blocked")
                self.assertFalse(finish.is_set())
            finally:
                stop.set()
                finish.set()
                builder.join(2)
                if sender.ident is not None: sender.join(2)
            self.assertIsNone(builder.error_category)
            self.assertIsNone(sender.error_category)

    def test_bounded_shutdown_retains_lock_for_in_progress_worker(self):
        finish, released = threading.Event(), threading.Event()
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "collector.lock"
            worker = threading.Thread(target=finish.wait, daemon=True)
            worker.start()
            owner = InstanceLock(path)
            original_release = owner._release
            def release():
                original_release()
                released.set()
            owner._release = release
            with owner:
                owner.pending_workers = [worker]
            try:
                with self.assertRaises(CoverageError):
                    with InstanceLock(path): pass
            finally:
                finish.set()
                worker.join(1)
            self.assertTrue(released.wait(1))
            with InstanceLock(path): pass

    def test_periodic_slots_stay_anchored_through_event_refreshes(self):
        opened = datetime.fromisoformat("2026-09-15T09:15:00+05:30")
        for clock, expected in (("09:14:59", None), ("09:15:00", 0), ("09:19:59", 0),
                                ("09:20:00", 1), ("09:24:00", 1), ("09:25:00", 2)):
            self.assertEqual(cadence_slot(datetime.fromisoformat(f"2026-09-15T{clock}+05:30"), opened, 300), expected)

    def test_dated_cash_candle_end_and_unknown_index_are_not_guessed(self):
        row = dict(timestamp="2026-09-11T09:45:00+00:00", open=100, high=102, low=99, close=101, volume=50)
        # 15:15 IST is outside continuous cash F&O trading after CAS rollout.
        with self.assertRaises(CoverageError):
            _bar_from_history(row, daily=False, minutes=15)
        daily = _bar_from_history(row, daily=True)
        self.assertEqual(daily.timestamp.strftime("%H:%M"), "15:35")
        with self.assertRaises(CoverageError):
            _bar_from_history(row, daily=True, segment="index")

    def test_coverage_is_scoped_to_the_symbol_being_evaluated(self):
        current, other = contract(), contract(symbol="OTHER")
        snapshot = {"quotes": [current], "missing_contract_ids": [other["contract_id"]],
                    "coverage_failures": [{"contract_id": other["contract_id"], "reason": "missing"}]}
        subset = snapshot_for_symbol(snapshot, "ACME", [current, other])
        self.assertTrue(subset["complete"])
        self.assertEqual(len(subset["quotes"]), 1)

    def test_capacity_reports_full_universe_rate_gap(self):
        rows = [contract(symbol=f"S{i}") for i in range(650)]
        upstox = cadence_capacity(rows, "upstox", 300)
        dhan = cadence_capacity(rows, "dhan", 300)
        self.assertEqual(upstox["requests_per_sweep"], 650)
        self.assertEqual(upstox["requests_per_30_minutes"], 3900)
        self.assertFalse(upstox["complete_capacity"])
        self.assertFalse(dhan["complete_capacity"])
        self.assertEqual(dhan["minimum_sweep_seconds"], 2015)
        self.assertIn("complete_rest_sweep_exceeds_requested_cadence", dhan["failures"])

    def test_required_subscriptions_include_all_contracts_of_each_matching_symbol(self):
        class Engine:
            def __init__(self, symbol): self.symbol = symbol
            def observe(self, price): return ["near"] if self.symbol == "ACME" else []
        class Service:
            prices = {"ACME": (100, None), "OTHER": (100, None)}
            timeframe = "15m"
            def engine(self, symbol, frame): return Engine(symbol)
        rows = [contract(right=side, strike=strike, token=f"{strike}{side}") for strike in range(10, 70) for side in ("CE", "PE")]
        rows += [contract(symbol="OTHER", token="9999")]
        keys, active = required_stream_keys(Service(), rows)
        self.assertEqual(active, ["ACME"])
        self.assertEqual(len(keys), 122)  # 120 option contracts plus both underlyings.

    def test_process_lock_prevents_concurrent_workers_and_recovers_after_release(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "collector.lock"
            with InstanceLock(path):
                with self.assertRaises(CoverageError):
                    with InstanceLock(path): pass
            with InstanceLock(path): pass

    def test_readiness_blocks_before_network_or_databases(self):
        with tempfile.TemporaryDirectory() as folder, patch("ktr_dashboard.fno_live.readiness", return_value={"failures": ["broker_credentials_missing"]}):
            result = asyncio.run(run_live(folder, load_config(), seconds=.1))
            self.assertEqual(result["status"], "blocked")
            self.assertFalse((Path(folder) / "fno.sqlite3").exists())

    def test_no_network_pipeline_collects_full_rest_chain_and_ticks_without_sending(self):
        config = load_config()
        config.update(parquet_enabled=False, session_calendar=["2026-09-14", "2026-09-29"],
                      source_units={"upstox": {"oi": "contracts", "volume": "contracts"}})
        rows = [contract(), contract(right="PE", token="124")]
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)
            # Previous-day master must be refreshed automatically by daily startup.
            (path / "universe.json").write_text(json.dumps({"as_of": "2026-09-11", "contracts": rows, "coverage_failures": []}))
            with patch("ktr_dashboard.fno_live.readiness", return_value={"failures": []}), patch("ktr_dashboard.fno_live.datetime", FakeClock), \
                 patch("ktr_dashboard.fno_live.UpstoxFnoClient", FakeUpstox), patch("ktr_dashboard.fno_live.stream_upstox", fake_stream), \
                 patch("ktr_dashboard.fno_live.refresh_underlying_warmup", new=AsyncMock(return_value=[])), \
                 patch("ktr_dashboard.fno_live.TelegramTransport.from_env") as telegram:
                result = asyncio.run(run_live(path, config, seconds=.25))
                telegram.assert_not_called()
            self.assertEqual(result["status"], "stopped")
            self.assertEqual(result["contracts"], 2)
            self.assertFalse(result["telegram_send"])
            self.assertEqual(json.loads((path / "universe.json").read_text())["as_of"], "2026-09-14")
            receipt = json.loads(Path(result["commissioning_receipt"]).read_text())
            self.assertFalse(receipt["full_session_observed"])
            self.assertFalse(receipt["metrics_complete"])
            self.assertFalse(receipt["qualifying_session"])
            self.assertEqual(receipt["expected_cycles"], 77)
            self.assertIsNone(receipt["max_first_dispatch_latency_seconds"])
            self.assertTrue(receipt["snapshot_ids"])
            with closing(sqlite3.connect(path / "fno.sqlite3")) as db:
                count = db.execute("SELECT count(*) FROM fno_quotes").fetchone()[0]
                self.assertEqual(count, 2)
                self.assertEqual(db.execute("SELECT count(*) FROM fno_records WHERE kind='underlying_tick'").fetchone()[0], 1)
                stored = db.execute("SELECT payload FROM fno_records WHERE kind='commissioning_session' AND id=?", (receipt["receipt_id"],)).fetchone()
                self.assertEqual(json.loads(stored[0]), receipt)


if __name__ == "__main__":
    unittest.main()
