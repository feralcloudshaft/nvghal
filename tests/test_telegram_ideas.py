# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
import unittest
import pandas as pd
import numpy as np
from pathlib import Path
import tempfile
import json
import sqlite3

from ktr_dashboard.telegram_ideas import (
    TelegramOptionIdeaScanner,
    format_box_table_alert,
    format_style_1_vibrant_card,
    format_smart_money_trap_alert,
    get_strike_step,
    get_lot_size,
    FORUM_TOPICS,
    TOP_FNO_UNIVERSE
)
from ktr_dashboard.volatility_zones import VolatilitySndEngine
from ktr_dashboard.smart_money_trap import SmartMoneyTrapScanner


class TelegramIdeasTestCase(unittest.TestCase):
    def test_strike_step_calculation(self):
        self.assertEqual(get_strike_step("NIFTY", 23150), 50)
        self.assertEqual(get_strike_step("BANKNIFTY", 55800), 100)
        self.assertEqual(get_strike_step("FINNIFTY", 24000), 50)
        self.assertEqual(get_strike_step("MIDCPNIFTY", 12500), 25)
        self.assertEqual(get_strike_step("RELIANCE", 1250), 20)
        self.assertEqual(get_strike_step("TCS", 3500), 100)
        self.assertEqual(get_strike_step("ITC", 450), 10)

    def test_format_box_table_ce_and_pe(self):
        ce_idea = {
            "symbol": "NIFTY",
            "bias": "BULLISH",
            "option_type": "CE",
            "strike": 23200,
            "cmp": 23118.60,
            "level": 23070.15,
            "touch_count": 2,
            "confluence": "Daily Demand (2x) + 15m Bounce",
            "ce_ltp": 165.0,
            "opt_target1": 215.0,
            "opt_target2": 260.0,
            "opt_sl": 130.0,
            "pcr": 1.15,
            "max_pain": 23200,
            "risk_reward": "1 : 2.5",
            "type": "DEMAND BOUNCE"
        }
        ce_msg = format_box_table_alert(ce_idea, mode="INTRADAY")
        self.assertIn("<pre>", ce_msg)
        self.assertIn("</pre>", ce_msg)
        self.assertIn("NIFTY 23200 CE", ce_msg)
        self.assertIn("[BULLISH] (Demand Bounce)", ce_msg)
        self.assertIn("2x Touched", ce_msg)

        pe_idea = {
            "symbol": "BANKNIFTY",
            "bias": "BEARISH",
            "option_type": "PE",
            "strike": 55800,
            "cmp": 55750.0,
            "level": 55900.0,
            "touch_count": 3,
            "confluence": "Daily Supply (3x) + Red Rejection",
            "pe_ltp": 380.0,
            "opt_target1": 490.0,
            "opt_target2": 600.0,
            "opt_sl": 290.0,
            "pcr": 0.82,
            "max_pain": 55500,
            "risk_reward": "1 : 2.5",
            "type": "SUPPLY REJECTION"
        }
        pe_msg = format_box_table_alert(pe_idea, mode="INTRADAY")
        self.assertIn("<pre>", pe_msg)
        self.assertIn("BANKNIFTY 55800 PE", pe_msg)
        self.assertIn("[BEARISH] (Supply Rejection)", pe_msg)
        self.assertIn("3x Touched", pe_msg)

    def test_forum_topics_definitions(self):
        self.assertIn("intraday", FORUM_TOPICS)
        self.assertIn("swing", FORUM_TOPICS)
        self.assertIn("volume", FORUM_TOPICS)
        self.assertIn("skew", FORUM_TOPICS)
        self.assertIn("sector", FORUM_TOPICS)
        self.assertGreaterEqual(len(TOP_FNO_UNIVERSE), 75)

    def test_volatility_zones_multi_touch_confluence(self):
        engine = VolatilitySndEngine(pivot_len=5, zone_depth=2.5, zone_memory=20)
        
        # Create a synthetic series with a recurring bounce off support at 100.0
        n = 60
        prices = []
        for i in range(n):
            if i % 15 == 0:
                # Dip to support
                prices.append({"timestamp": i, "open": 102.0, "high": 103.0, "low": 100.0, "close": 101.5, "volume": 1000})
            elif i % 15 in (1, 2):
                # Bounce
                prices.append({"timestamp": i, "open": 101.5, "high": 106.0, "low": 101.0, "close": 105.0, "volume": 1500})
            else:
                # Rally up
                prices.append({"timestamp": i, "open": 105.0, "high": 110.0, "low": 104.0, "close": 108.0, "volume": 2000})
                
        df = pd.DataFrame(prices)
        zones = engine.process_data(df)
        self.assertIn("active_supply", zones)
        self.assertIn("active_demand", zones)
        for d in zones["active_demand"]:
            self.assertIn("touch_count", d)
            self.assertIn("is_confluence", d)

    def test_lot_size_lookup(self):
        self.assertEqual(get_lot_size("NIFTY"), 75)
        self.assertEqual(get_lot_size("BANKNIFTY"), 30)
        self.assertEqual(get_lot_size("ICICIBANK"), 700)
        self.assertEqual(get_lot_size("RELIANCE"), 250)
        self.assertEqual(get_lot_size("TCS"), 175)
        # Heuristic fallback for unlisted stock
        self.assertGreater(get_lot_size("XYZUNKNOWN", 1000.0), 0)

    def test_format_style_1_vibrant_card(self):
        idea = {
            "symbol": "ICICIBANK",
            "bias": "BEARISH",
            "option_type": "PE",
            "strike": 1380,
            "cmp": 1385.50,
            "level": 1390.0,
            "touch_count": 3,
            "pe_ltp": 20.25,
            "opt_target1": 26.5,
            "opt_target2": 32.4,
            "opt_sl": 15.0,
            "pcr": 0.78,
            "max_pain": 1380,
            "risk_reward": "1 : 2.5",
            "sector_info": "Private Banking Weakness"
        }
        card = format_style_1_vibrant_card(idea, mode="INTRADAY")
        self.assertIn("<blockquote>", card)
        self.assertIn("</blockquote>", card)
        self.assertIn("ICICIBANK 1380 PE", card)
        self.assertIn("MONEY MANAGEMENT (1 LOT)", card)
        self.assertIn("<code>BUY ICICIBANK 1380 PE", card)
        self.assertIn("TradingView", card)
        self.assertIn("Open Terminal Chart", card)

    def test_format_smart_money_trap_alert(self):
        trap_data = {
            "symbol": "SBIN",
            "type": "PUT_WRITER_SQUEEZE",
            "action": "Aggressive Momentum: BUY 840 PE",
            "strike": 840,
            "spot": 838.2,
            "level": 842.0,
            "oi_drop_pct": 22.5,
            "volume": 65000,
            "pcr": 0.68,
            "reason": "Put Writers Liquidation"
        }
        card = format_smart_money_trap_alert(trap_data)
        self.assertIn("SMART MONEY TRAP RADAR", card)
        self.assertIn("PUT WRITER SQUEEZE", card)
        self.assertIn("<blockquote>", card)
        self.assertIn("#SBIN", card)
        self.assertIn("<code>BUY SBIN 840 PE", card)

    def test_smart_money_trap_scanner(self):
        scanner = SmartMoneyTrapScanner()
        # Synthetic breakdown dataframe
        dates = pd.date_range("2026-03-01", periods=20, freq="15min")
        df = pd.DataFrame({
            "timestamp": dates,
            "open": [105.0] * 19 + [99.0],
            "high": [106.0] * 19 + [99.5],
            "low": [104.0] * 19 + [97.0],
            "close": [105.0] * 19 + [97.2],
            "volume": [5000] * 19 + [25000]
        })
        chain = {
            "pcr": 0.70,
            "strikes": [
                {"strike": 95, "pe_vol": 15000, "pe_oi": 50000},
                {"strike": 100, "pe_vol": 35000, "pe_oi": 80000}
            ]
        }
        res = scanner.scan("TESTSYM", df, chain)
        self.assertIsNotNone(res)
        self.assertEqual(res["type"], "PUT_WRITER_SQUEEZE")
        self.assertEqual(res["symbol"], "TESTSYM")

    def test_trade_alert_tracker_lifecycle(self):
        with tempfile.NamedTemporaryFile(suffix=".sqlite3", delete=False) as tf:
            temp_db = tf.name
        
        try:
            scanner = TelegramOptionIdeaScanner(temp_db)
            test_idea = {
                "symbol": "TCS",
                "option_type": "CE",
                "strike": 3500,
                "opt_ltp": 60.0,
                "opt_target1": 78.0,
                "opt_target2": 96.0,
                "opt_sl": 45.0,
                "cmp": 3495.0
            }
            tg_res = {"status": "success", "message_id": 9999, "thread_id": 112}
            scanner.track_new_alert(test_idea, tg_res)

            tracked = scanner.get_active_tracked_trades()
            self.assertEqual(len(tracked), 1)
            self.assertEqual(tracked[0]["symbol"], "TCS")
            self.assertEqual(tracked[0]["strike"], 3500)
            self.assertEqual(tracked[0]["telegram_msg_id"], 9999)
            self.assertEqual(tracked[0]["status"], "ACTIVE")
        finally:
            try:
                scanner.store.db.close()
            except Exception:
                pass
            Path(temp_db).unlink(missing_ok=True)


if __name__ == "__main__":
    unittest.main()
