"""
Test Harness for 5-Domain Institutional Extensions
[GAMMA_BLAST_v1.4_EXTENSIONS]

Clean-Room Audit Covering:
1. Domain 1: 5-Year Historical Session Replayer (Parquet Archive)
2. Domain 2: Second-Order Greeks (Vanna, Charm), Max Pain & OI Walls
3. Domain 3: Dynamic Trailing Stop-Loss & Breakeven Ratchet Engine
4. Domain 4: Two-Way Telegram Interactive Bot (/status & /watchlist)
5. Domain 5: Multi-Broker Gateway Plugin Architecture (Dhan, Zerodha, Angel, Upstox, FYERS)
"""

import unittest
from pathlib import Path
import math

from src.gamma_blast.second_order_greeks import (
    calculate_vanna,
    calculate_charm,
    calculate_max_pain,
    calculate_oi_walls,
    _norm_pdf,
    _norm_cdf,
    calculate_d1_d2
)
from src.gamma_blast.trailing_stop_manager import TrailingStopManager
from src.gamma_blast.historical_replayer import HistoricalSessionReplayer, HISTORICAL_BOOKMARKS
from src.gamma_blast.telegram_bot_listener import TelegramBotListener
from src.gamma_blast.adapters import (
    AbstractBrokerRouter,
    DhanAdapter,
    ZerodhaKiteAdapter,
    AngelSmartAdapter,
    UpstoxAdapter,
    FyersAdapter,
    get_broker_router
)

ROOT = Path(__file__).resolve().parents[1]


class TestSecondOrderGreeks(unittest.TestCase):
    """Domain 2: Second-Order Greeks & Market Microstructure Verification."""

    def test_norm_pdf_and_cdf(self):
        # N(0) pdf = 1 / sqrt(2*pi) ~= 0.39894
        self.assertAlmostEqual(_norm_pdf(0.0), 0.39894228, places=4)
        # N(0) cdf = 0.5
        self.assertAlmostEqual(_norm_cdf(0.0), 0.5, places=4)
        self.assertAlmostEqual(_norm_cdf(1.96), 0.975, places=2)

    def test_d1_d2_computations(self):
        spot = 2500.0
        strike = 2500.0
        dte = 30.0
        iv = 20.0
        d1, d2, t_years = calculate_d1_d2(spot, strike, dte, iv, rate=0.07)
        self.assertGreater(t_years, 0.0)
        self.assertGreater(d1, d2)
        # Check boundary condition (zero spot / strike)
        d1_z, d2_z, t_z = calculate_d1_d2(0, strike, dte, iv)
        self.assertEqual(d1_z, 0.0)

    def test_vanna_calculation(self):
        spot = 2500.0
        strike = 2550.0  # OTM Call
        dte = 15.0
        iv = 22.0
        vanna = calculate_vanna(spot, strike, dte, iv)
        self.assertIsInstance(vanna, float)
        # OTM call should yield non-zero vanna
        self.assertNotEqual(vanna, 0.0)

    def test_charm_calculation(self):
        spot = 2500.0
        strike = 2550.0
        dte = 15.0
        iv = 22.0
        charm_ce = calculate_charm(spot, strike, dte, iv, option_type="CE")
        charm_pe = calculate_charm(spot, strike, dte, iv, option_type="PE")
        self.assertIsInstance(charm_ce, float)
        self.assertIsInstance(charm_pe, float)
        # Signs should invert between CE and PE
        self.assertEqual(charm_ce, -charm_pe)

    def test_max_pain_calculation(self):
        sample_chain = [
            {"strike": 2400, "ce_oi": 100000, "pe_oi": 10000},
            {"strike": 2450, "ce_oi": 80000, "pe_oi": 40000},
            {"strike": 2500, "ce_oi": 50000, "pe_oi": 60000},
            {"strike": 2550, "ce_oi": 20000, "pe_oi": 90000},
            {"strike": 2600, "ce_oi": 5000, "pe_oi": 150000},
        ]
        res = calculate_max_pain(sample_chain)
        self.assertIn("max_pain_strike", res)
        self.assertIn("total_pain_value", res)
        # Max pain must be one of the strikes in the chain
        self.assertIn(res["max_pain_strike"], [2400, 2450, 2500, 2550, 2600])

    def test_oi_walls_and_pcr(self):
        sample_chain = [
            {"strike": 2400, "ce_oi": 10000, "pe_oi": 90000, "ce_vol": 5000, "pe_vol": 12000},
            {"strike": 2450, "ce_oi": 30000, "pe_oi": 40000, "ce_vol": 8000, "pe_vol": 9000},
            {"strike": 2500, "ce_oi": 120000, "pe_oi": 20000, "ce_vol": 25000, "pe_vol": 6000},
            {"strike": 2550, "ce_oi": 80000, "pe_oi": 5000, "ce_vol": 14000, "pe_vol": 2000},
        ]
        walls = calculate_oi_walls(sample_chain, spot=2460.0)
        self.assertEqual(walls["call_resistance_wall"], 2500)  # Max CE OI
        self.assertEqual(walls["put_support_floor"], 2400)      # Max PE OI
        self.assertGreater(walls["pcr_oi"], 0.0)
        self.assertGreater(walls["pcr_volume"], 0.0)


class TestTrailingStopManager(unittest.TestCase):
    """Domain 3: Trailing Stop-Loss & Breakeven Ratchet Engine Verification."""

    def setUp(self):
        self.tsm = TrailingStopManager(
            enable_breakeven_ratchet=True,
            breakeven_buffer_pct=0.15,
            trailing_activation_roi_pct=50.0,
            trailing_giveback_pct=15.0,
            eod_cutoff_time_ist="15:15"
        )

    def test_registration_and_initial_sl(self):
        pos = self.tsm.register_position(
            position_id="RELIANCE_CE_1",
            symbol="RELIANCE",
            option_type="CE",
            strike=2900.0,
            entry_price=100.0,
            initial_sl_pct=25.0,
            target_1_pct=40.0,
            target_2_pct=70.0
        )
        self.assertEqual(pos["current_sl"], 75.0)
        self.assertEqual(pos["target_1"], 140.0)
        self.assertEqual(pos["target_2"], 170.0)
        self.assertEqual(pos["status"], "OPEN")
        self.assertFalse(pos["breakeven_locked"])

    def test_stop_loss_trigger(self):
        self.tsm.register_position("POS_1", "TCS", "CE", 4000, 100.0, initial_sl_pct=25.0)
        # Price drops to 74 (below initial SL 75)
        res = self.tsm.update_price("POS_1", 74.0)
        self.assertEqual(res["action"], "EXIT_ALL")
        self.assertEqual(res["reason"], "STOP_LOSS_HIT")
        self.assertEqual(res["realized_r"], -1.0)
        self.assertEqual(res["position"]["status"], "CLOSED_STOP_LOSS")

    def test_target1_fill_and_breakeven_ratchet(self):
        self.tsm.register_position("POS_2", "INFY", "CE", 1800, 100.0, initial_sl_pct=25.0, target_1_pct=40.0)
        # Price rises to 142 (Target 1 hit)
        res1 = self.tsm.update_price("POS_2", 142.0)
        self.assertEqual(res1["action"], "PARTIAL_EXIT_T1")
        self.assertEqual(res1["exit_portion"], 0.50)
        self.assertEqual(res1["ratchet_action"], "RATCHET_BREAKEVEN")
        # Breakeven SL should be locked to 100 * (1 + 0.15/100) = 100.15
        self.assertEqual(res1["new_stop_loss"], 100.15)
        self.assertTrue(res1["position"]["breakeven_locked"])

        # Price now retreats to 98 (hits new ratcheted SL)
        res2 = self.tsm.update_price("POS_2", 98.0)
        self.assertEqual(res2["action"], "EXIT_ALL")
        self.assertEqual(res2["reason"], "STOP_LOSS_HIT")
        self.assertTrue(res2["breakeven_protected"])
        self.assertGreater(res2["realized_r"], 0.0)  # Locked in positive/breakeven

    def test_runner_trailing_high_water_mark(self):
        self.tsm.register_position("POS_3", "HDFCBANK", "CE", 1600, 100.0, initial_sl_pct=25.0)
        # First hit T1 to lock breakeven
        self.tsm.update_price("POS_3", 145.0)
        # Now surge to 160 (+60% ROI > 50% activation)
        res = self.tsm.update_price("POS_3", 160.0)
        self.assertEqual(res["trail_action"], "TRAIL_STOP_LOSS")
        # 85% of peak 160 = 136.0
        self.assertEqual(res["new_stop_loss"], 136.0)

    def test_target2_full_runner_exit(self):
        self.tsm.register_position("POS_4", "ICICIBANK", "CE", 1200, 100.0, target_2_pct=70.0)
        res = self.tsm.update_price("POS_4", 172.0)
        self.assertEqual(res["action"], "EXIT_ALL")
        self.assertEqual(res["reason"], "TARGET_2_HIT")
        self.assertEqual(res["realized_r"], 2.80)

    def test_eod_expiry_defense(self):
        self.tsm.register_position("POS_5", "SBIN", "CE", 800, 50.0, is_expiry_day=True)
        # Normal time: 14:30 -> hold
        res1 = self.tsm.update_price("POS_5", 52.0, current_time_ist="14:30")
        self.assertEqual(res1["action"], "HOLD")
        # Cutoff time: 15:15 -> mandatory square-off
        res2 = self.tsm.update_price("POS_5", 52.0, current_time_ist="15:15")
        self.assertEqual(res2["action"], "EXIT_ALL")
        self.assertEqual(res2["reason"], "EOD_EXPIRY_SQUARE_OFF")


class TestMultiBrokerGateway(unittest.TestCase):
    """Domain 5: Multi-Broker Gateway Plugin Architecture Verification."""

    def test_router_factory_instantiation(self):
        dhan = get_broker_router("dhan", {"client_id": "test_id", "access_token": "test_tok"})
        self.assertIsInstance(dhan, DhanAdapter)
        self.assertEqual(dhan.broker_name, "DhanHQ")

        kite = get_broker_router("zerodha", {"api_key": "k_key", "access_token": "k_tok"})
        self.assertIsInstance(kite, ZerodhaKiteAdapter)
        self.assertEqual(kite.broker_name, "Zerodha Kite")

        angel = get_broker_router("angel", {"api_key": "a_key", "jwt_token": "a_tok"})
        self.assertIsInstance(angel, AngelSmartAdapter)
        self.assertEqual(angel.broker_name, "Angel One SmartAPI")

        upstox = get_broker_router("upstox", {"access_token": "u_tok"})
        self.assertIsInstance(upstox, UpstoxAdapter)
        self.assertEqual(upstox.broker_name, "Upstox API v2")

        fyers = get_broker_router("fyers", {"access_token": "f_tok"})
        self.assertIsInstance(fyers, FyersAdapter)
        self.assertEqual(fyers.broker_name, "FYERS API v3")

    def test_abstract_bracket_order_placement(self):
        brokers = ["dhan", "zerodha", "angel", "upstox", "fyers"]
        for b_name in brokers:
            router = get_broker_router(b_name, {"access_token": "dummy"})
            self.assertTrue(router.authenticate())
            entry_res = router.place_entry_order(
                symbol="RELIANCE",
                security_id="12345",
                transaction_type="BUY",
                quantity=250,
                limit_price=100.0
            )
            self.assertIn("order_id", entry_res)
            order_res = router.place_bracket_orders(
                symbol="RELIANCE",
                security_id="12345",
                option_type="CE",
                strike=2900,
                entry_price=100.0,
                stop_loss=75.0,
                target_1=140.0,
                target_2=170.0,
                quantity=250
            )
            self.assertTrue(order_res.get("success"))
            self.assertIn("stop_loss_order_id", order_res)
            self.assertIn("target_1_order_id", order_res)



class TestHistoricalReplayer(unittest.TestCase):
    """Domain 1: 5-Year Historical Session Replayer Engine Verification."""

    @classmethod
    def setUpClass(cls):
        cls.replayer = HistoricalSessionReplayer(parquet_dir=ROOT / "data" / "fno" / "history-parquet")

    def test_session_indexing(self):
        sessions = self.replayer.get_available_sessions()
        self.assertGreaterEqual(len(sessions), 1000, "Historical parquet archive must index over 1,000 sessions.")
        
    def test_historical_bookmarks_presence(self):
        sessions = self.replayer.get_available_sessions()
        session_dates = {s["date"] for s in sessions}
        # Check major key bookmarks
        self.assertIn("2024-06-04", session_dates, "Election Day 2024 must be indexed.")
        self.assertIn("2025-02-01", session_dates, "Union Budget 2025 must be indexed.")
        self.assertIn("2021-09-13", session_dates, "Inception date must be indexed.")

    def test_load_sample_session(self):
        # Load 2024-06-04 (Election Day 2024)
        res = self.replayer.load_session("2024-06-04")
        self.assertEqual(res.get("status"), "SUCCESS")
        self.assertEqual(res["session_date"], "2024-06-04")
        self.assertGreater(res["total_contracts_in_session"], 0)
        self.assertGreater(len(res["replayed_candidates"]), 0)
        
        cand = res["replayed_candidates"][0]
        self.assertIn("symbol", cand)
        self.assertIn("strike", cand)
        self.assertIn("option_type", cand)
        self.assertIn("entry_price", cand)
        self.assertIn("intraday_high", cand)
        self.assertIn("max_runup_pct", cand)
        self.assertIn("t1_hit", cand)
        self.assertIn("t2_hit", cand)
        self.assertIn("gamma_convexity", cand)
        self.assertIn("vanna", cand)
        self.assertIn("charm", cand)


class TestTelegramBotListener(unittest.TestCase):
    """Domain 4: Two-Way Telegram Interactive Bot Verification."""

    def setUp(self):
        self.dummy_state = {
            "version": "GAMMA_BLAST_v1.4_INSTITUTIONAL",
            "status": "ACTIVE_ONLINE",
            "broker_status": "DhanHQ Connected",
            "gamma_convexity_index": 0.245,
            "spread_guard_pass_pct": 100.0,
            "step4_resistance_watchlist": [{"symbol": "INFY"}, {"symbol": "TCS"}, {"symbol": "WIPRO"}],
            "step5_support_watchlist": [{"symbol": "SBIN"}, {"symbol": "HDFCBANK"}, {"symbol": "ICICIBANK"}],
            "options_watchlist": [
                {"symbol": "INFY", "strike": 1800, "option_type": "CE", "ltp": 25.5, "oi": 500000, "tier": "GOLD", "gamma_convexity": 0.28},
                {"symbol": "SBIN", "strike": 800, "option_type": "PE", "ltp": 12.0, "oi": 450000, "tier": "GOLD", "gamma_convexity": 0.22},
            ]
        }
        self.listener = TelegramBotListener(
            bot_token="dummy_token",
            state_ref=self.dummy_state,
            authorized_chat_ids={"-1001234567890"}
        )

    def test_status_message_formatting(self):
        msg = self.listener.format_status_message()
        self.assertIn("GAMMA BLAST TERMINAL STATUS REPORT", msg)
        self.assertIn("DhanHQ Connected", msg)
        self.assertIn("0.245", msg)
        self.assertIn("100.0%", msg)
        self.assertIn("Resistance Stocks: <b>3</b>", msg)
        self.assertIn("Support Stocks: <b>3</b>", msg)

    def test_watchlist_message_formatting(self):
        msg = self.listener.format_watchlist_message()
        self.assertIn("ACTIVE 12-CONTRACT OPTIONS WATCHLIST", msg)
        self.assertIn("INFY 1800 CE", msg)
        self.assertIn("SBIN 800 PE", msg)
        self.assertIn("GOLD", msg)

    def test_strict_scope_enforcement_no_kill_or_pnl(self):
        # Per operator directive, only /status and /watchlist are permitted.
        # Ensure that unsupported or restricted commands do not trigger actions.
        self.assertFalse(hasattr(self.listener, "handle_pnl_command"))
        self.assertFalse(hasattr(self.listener, "handle_kill_command"))


if __name__ == "__main__":
    unittest.main()
