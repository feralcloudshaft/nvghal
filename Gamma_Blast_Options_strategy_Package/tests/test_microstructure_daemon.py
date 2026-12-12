import unittest
import sys
from pathlib import Path
PKG_ROOT = Path(__file__).resolve().parent.parent
if str(PKG_ROOT) not in sys.path:
    sys.path.insert(0, str(PKG_ROOT))

import time
from core.microstructure_daemon import MicrostructureDaemon, OptionTick, Candle5M

class TestMicrostructureDaemon(unittest.TestCase):
    def setUp(self):
        self.config = {
            "operational_parameters": {
                "tick_buffer_len": 25,
                "cooldown_seconds": 1800.0,
                "enforce_5m_boundary": True
            }
        }
        self.daemon = MicrostructureDaemon(self.config)

    def test_candle_aggregation_and_confirmation(self):
        """F-07: Verifies ticks are aggregated into 5m candles and confirmed on boundary."""
        contract = {
            "security_id": 99001,
            "symbol": "RELIANCE",
            "option_type": "CE",
            "strike": 1400.0,
            "expiry": "2026-10-29",
            "lot_size": 250
        }
        self.daemon.register_contract(contract)
        entry = self.daemon.history[99001]

        # Base timestamp: 09:15:00 IST -> 2026-09-22 03:45:00 UTC
        base_ts = 1790048700.0  # arbitrary epoch

        # Feed 3 ticks in bucket 1
        self.daemon.record_tick(99001, ltp=20.0, oi=100000, volume=5000, bid=19.8, ask=20.2, tick_time=base_ts)
        self.daemon.record_tick(99001, ltp=21.0, oi=99000, volume=10000, bid=20.8, ask=21.2, tick_time=base_ts + 60)
        self.daemon.record_tick(99001, ltp=20.5, oi=98000, volume=15000, bid=20.3, ask=20.7, tick_time=base_ts + 120)

        # Still forming bucket 1
        self.assertIsNotNone(entry.current_forming_5m)
        self.assertEqual(len(entry.candles_5m), 0, "No 5m candle confirmed before boundary rollover")
        self.assertEqual(entry.current_forming_5m.high, 21.0)
        self.assertEqual(entry.current_forming_5m.low, 20.0)

        # Tick in bucket 2 (5 minutes later: +305 seconds)
        self.daemon.record_tick(99001, ltp=22.0, oi=102000, volume=35000, bid=21.8, ask=22.2, tick_time=base_ts + 305)

        # Now previous candle must be confirmed and pushed to candles_5m
        self.assertEqual(len(entry.candles_5m), 1, "Bucket 1 must be confirmed after boundary rollover")
        self.assertTrue(entry.candles_5m[0].is_confirmed)
        self.assertEqual(entry.candles_5m[0].high, 21.0)

    def test_dynamic_realized_r_accounting(self):
        """F-08: Verifies dynamic realized_r calculation (1.6R for T1, 2.8R for T2, not hardcoded)."""
        entry_price = 100.0
        stop_loss = 75.0   # 25% SL -> Risk = 25.0
        target_1 = 140.0   # +40% -> Risk multiple = (140 - 100) / 25 = 1.6R
        target_2 = 170.0   # +70% -> Risk multiple = (170 - 100) / 25 = 2.8R

        alert = {
            "alert_id": "ALT_TEST",
            "security_id": 99002,
            "entry_price": entry_price,
            "stop_loss": stop_loss,
            "trailing_sl": stop_loss,
            "target_1": target_1,
            "target_2": target_2,
            "status": "ACTIVE",
            "highest_ltp": entry_price,
            "lowest_ltp": entry_price,
            "realized_r": 0.0,
            "exit_price": None,
            "exit_time_ist": None
        }
        self.daemon.alerts_emitted.append(alert)

        # Simulate Target 1 hit
        self.daemon._update_alert_lifecycles(99002, 140.0)
        self.assertEqual(alert["status"], "TARGET_1_HIT")
        self.assertEqual(alert["realized_r"], 1.6, "Target 1 must realize exactly 1.6R on 25% stop")
        self.assertEqual(alert["trailing_sl"], 100.0, "SL must trail to breakeven upon T1 hit")

        # Simulate Target 2 hit from T1 hit (blended 50% T1 + 50% T2)
        # 0.50 * 1.6 + 0.50 * 2.8 = 0.8 + 1.4 = 2.2R
        self.daemon._update_alert_lifecycles(99002, 170.0)
        self.assertEqual(alert["status"], "TARGET_2_HIT")
        self.assertEqual(alert["realized_r"], 2.2, "Blended T1+T2 exit must realize 2.2R")

    def test_stopped_out_realized_r(self):
        """F-08: Verifies -1.0R realization on stop loss."""
        alert = {
            "alert_id": "ALT_TEST_SL",
            "security_id": 99003,
            "entry_price": 50.0,
            "stop_loss": 37.5, # 25% SL -> Risk = 12.5
            "trailing_sl": 37.5,
            "target_1": 70.0,
            "target_2": 85.0,
            "status": "ACTIVE",
            "highest_ltp": 50.0,
            "lowest_ltp": 50.0,
            "realized_r": 0.0,
            "exit_price": None,
            "exit_time_ist": None
        }
        self.daemon.alerts_emitted.append(alert)
        self.daemon._update_alert_lifecycles(99003, 37.0)
        self.assertEqual(alert["status"], "STOPPED_OUT")
        self.assertAlmostEqual(alert["realized_r"], -1.0, places=1)

if __name__ == '__main__':
    unittest.main()
