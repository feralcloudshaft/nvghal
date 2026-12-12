"""Causal synthetic reference cases; these are not TradingView golden exports."""
from dataclasses import FrozenInstanceError, replace
from datetime import datetime, timedelta, timezone
import unittest

from ktr_dashboard.fno_zones import Bar, ZoneConfig, ZoneEngine


START = datetime(2026, 1, 1, tzinfo=timezone.utc)


def bar(i, close, high=None, low=None):
    return Bar(START + timedelta(minutes=15*i), close,
               close + 1 if high is None else high,
               close - 1 if low is None else low, close)


def engine(**kwargs):
    defaults = dict(pivot_length=2, atr_length=3, use_guard=False)
    defaults.update(kwargs)
    return ZoneEngine("ABC", "15m", ZoneConfig(**defaults))


class ZoneTests(unittest.TestCase):
    def test_zone_identity_is_independent_of_timestamp_timezone(self):
        utc_engine,local_engine=engine(),engine()
        local=timezone(timedelta(hours=5,minutes=30))
        for i,price in enumerate([10,11,15,12,11]):
            candle=bar(i,price)
            utc_engine.update(candle)
            local_engine.update(replace(candle,timestamp=candle.timestamp.astimezone(local)))
        self.assertEqual(utc_engine.zones,local_engine.zones)

    def test_delayed_pivot_and_confirmation_atr(self):
        e = engine()
        values = [10, 11, 15, 12, 11]
        for i, close in enumerate(values[:-1]):
            e.update(bar(i, close))
        self.assertFalse(e.zones)
        e.update(bar(4, values[-1]))
        z = next(z for z in e.zones if z.side == "resistance")
        self.assertEqual(z.pivot_at, bar(2, 15).timestamp)
        self.assertEqual(z.confirmed_at, bar(4, 11).timestamp)
        self.assertEqual(z.top, 16)
        self.assertAlmostEqual(z.bottom, 16 - e.atr * .25)
        self.assertEqual(z.created_index, 4)

    def test_wilder_seed_and_gap_true_range(self):
        e = engine()
        e.update(bar(0, 10))  # TR 2
        e.update(bar(1, 13))  # TR 4
        self.assertIsNone(e.atr)
        e.update(bar(2, 12))  # TR 2
        self.assertAlmostEqual(e.atr, 8/3)
        e.update(bar(3, 12))
        self.assertAlmostEqual(e.atr, ((8/3)*2+2)/3)

    def test_prefix_events_do_not_change_with_future_data(self):
        values = [10, 11, 15, 12, 11, 12, 17, 13, 10, 11, 12, 8, 9, 10]
        full = engine()
        outputs = []
        for i, close in enumerate(values):
            outputs.extend(full.update(bar(i, close)))
            prefix = engine()
            for j in range(i+1):
                prefix.update(bar(j, values[j]))
            self.assertEqual(tuple(outputs), prefix.events)
            self.assertEqual(full.zones, prefix.zones)
        with self.assertRaises(FrozenInstanceError):
            outputs[0].event = "changed"

    def test_rightmost_tie_policy(self):
        e = engine()
        for i, close in enumerate([10, 12, 15, 15, 12, 11]):
            e.update(bar(i, close))
        resistances = [z for z in e.zones if z.side == "resistance"]
        self.assertEqual(len(resistances), 1)
        self.assertEqual(resistances[0].pivot_index, 3)

    def test_close_break_strict_boundary_and_wick_option(self):
        close_engine, wick_engine = engine(), engine(use_wick=True)
        for e in (close_engine, wick_engine):
            for i, close in enumerate([10, 11, 15, 12, 11]):
                e.update(bar(i, close))
            e.update(bar(5, 16, high=17, low=15))
        self.assertTrue(close_engine.zones[0].active)
        self.assertFalse(wick_engine.zones[0].active)
        close_engine.update(bar(6, 17))
        self.assertFalse(close_engine.zones[0].active)
        self.assertEqual(close_engine.zones[0].broken_index, 6)

    def test_leave_running_retains_broken_zone_and_overlap_guard(self):
        e = engine(broken_mode="leave_running", use_guard=True, separation_atr=100)
        for i, close in enumerate([10, 11, 15, 12, 11, 17, 12, 11]):
            e.update(bar(i, close))
        self.assertTrue(e.zones[0].active)
        self.assertIsNone(e.zones[0].broken_at)
        self.assertTrue(any(x.event == "rejected" for x in e.events))

    def test_retire_before_create_and_fifo_history(self):
        e = engine(memory_per_side=1)
        for i, close in enumerate([10, 11, 15, 12, 11, 13, 11, 10]):
            e.update(bar(i, close))
        highs = [z for z in e.zones if z.side == "resistance"]
        self.assertEqual(len(highs), 2)
        self.assertFalse(highs[0].active)
        self.assertEqual(highs[0].retired_reason, "fifo")
        self.assertTrue(highs[1].active)
        # Retiring first lets a confirmation replace a zone that would block
        # the new midpoint under the deliberately huge separation guard.
        e = engine(pivot_length=1, atr_length=1, use_guard=True, separation_atr=100)
        for b in [bar(0, 10), bar(1, 12, high=16), bar(2, 10), bar(3, 12, high=18)]:
            e.update(b)
        events = e.update(bar(4, 17, high=17.5))
        resistance_events = [x.event for x in events if x.side == "resistance"]
        self.assertEqual(resistance_events, ["broken", "created"])

    def test_observe_nonmutating_and_reclaim_window(self):
        e = engine()
        for i, close in enumerate([10, 11, 15, 12, 11]):
            e.update(bar(i, close))
        before = e.events, e.zones, e.bars
        z = e.zones[0]
        self.assertEqual(e.observe(z.midpoint)[0]["event"], "at")
        self.assertEqual(e.observe(z.top + 1)[0]["event"], "break")
        self.assertEqual(e.observe(z.bottom - .1, high=z.midpoint)[0]["event"], "rejection")
        self.assertEqual(before, (e.events, e.zones, e.bars))
        e.update(bar(5, 17))
        self.assertEqual(next(x for x in e.observe(17) if x["zone_id"] == z.id)["event"], "break")
        for i in range(6, 9):
            e.update(bar(i, 17))
        self.assertEqual(next(x for x in e.observe(z.bottom-1) if x["zone_id"] == z.id)["event"], "reclaim")
        e.update(bar(9, 17))
        self.assertFalse(any(x["zone_id"] == z.id for x in e.observe(z.bottom-1)))

    def test_structure_first_shift_then_continuation_and_even_span(self):
        e = engine(structure_span=4)
        for i, close in enumerate([10, 11, 15, 12, 11, 17, 18, 16, 14, 20]):
            e.update(bar(i, close))
        events = [x for x in e.events if x.event.startswith("structure_") and x.direction == "bullish"]
        self.assertEqual([x.event for x in events], ["structure_shift", "structure_continuation"])
        self.assertEqual(events[0].pivot_at, bar(2, 15).timestamp)

    def test_validation(self):
        with self.assertRaises(ValueError):
            Bar(datetime(2026, 1, 1), 1, 2, 0, 1)
        with self.assertRaises(ValueError):
            bar(0, 10, high=9)
        e = engine()
        e.update(bar(0, 10))
        with self.assertRaises(ValueError):
            e.update(bar(0, 11))
        with self.assertRaises(ValueError):
            ZoneConfig(atr_length=0)


if __name__ == "__main__":
    unittest.main()
