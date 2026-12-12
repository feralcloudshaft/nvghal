# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
import unittest
import sys
from pathlib import Path
PKG_ROOT = Path(__file__).resolve().parent.parent
if str(PKG_ROOT) not in sys.path:
    sys.path.insert(0, str(PKG_ROOT))

from core.dhan_order_router import DhanOrderRouter

class TestDhanOrderRouter(unittest.TestCase):
    def setUp(self):
        self.config = {
            "risk_management": {
                "default_risk_budget_per_trade_inr": 5000.0,
                "initial_stop_loss_pct": 25.0,
                "target_1_pct": 40.0,
                "target_2_pct": 70.0
            }
        }
        self.router = DhanOrderRouter(config=self.config, dry_run=True)

    def test_risk_budget_exceeded_rejection(self):
        """NP-02: Verifies order is REJECTED when risk per lot exceeds configured budget (no forced 1 lot)."""
        # LTP = 200, Lot Size = 250 -> Max loss per lot = 200 * 0.25 * 250 = Rs 12,500
        # Configured budget is Rs 5,000 -> 5000 // 12500 = 0 lots!
        signal = {
            "symbol": "EXPENSIVE_STOCK",
            "security_id": 88001,
            "option_type": "CE",
            "strike": 3000.0,
            "entry_price": 200.0,
            "lot_size": 250
        }
        receipt = self.router.route_signal(signal, dry_run=True)
        self.assertEqual(receipt["status"], "REJECTED_RISK_BUDGET_EXCEEDED")
        self.assertEqual(receipt["lots"], 0)
        self.assertIn("exceeds max risk budget", receipt["reason"])

    def test_simulated_buy_limit_fill_never_exceeds_limit_price(self):
        """NP-03: Verifies simulated buy limit execution is capped at limit_price."""
        signal = {
            "symbol": "NIFTY",
            "security_id": 88002,
            "option_type": "CE",
            "strike": 25000.0,
            "entry_price": 100.0,
            "lot_size": 50
        }
        # Risk = 100 * 0.25 * 50 = Rs 1,250 -> 5000 // 1250 = 4 lots
        receipt = self.router.route_signal(signal, dry_run=True)
        self.assertEqual(receipt["status"], "SIMULATED_FILLED")
        self.assertEqual(receipt["lots"], 4)
        self.assertLessEqual(receipt["fill_price"], receipt["limit_price"], "Buy limit fill cannot exceed limit ceiling")

    def test_bracket_legs_attached(self):
        """NP-01: Verifies bracket legs (stop loss and target orders) are present on order spec."""
        signal = {
            "symbol": "SBIN",
            "security_id": 88003,
            "option_type": "CE",
            "strike": 850.0,
            "entry_price": 20.0,
            "lot_size": 750
        }
        # Risk = 20 * 0.25 * 750 = Rs 3,750 <= 5,000 -> 1 lot
        receipt = self.router.route_signal(signal, dry_run=True)
        self.assertEqual(receipt["status"], "SIMULATED_FILLED")
        self.assertIn("bracket_legs", receipt)
        legs = receipt["bracket_legs"]
        self.assertIn("stop_loss_leg", legs)
        self.assertIn("target1_leg", legs)
        self.assertIn("target2_leg", legs)
        self.assertEqual(legs["stop_loss_leg"]["trigger_price"], receipt["stop_loss_price"])
        self.assertEqual(legs["target1_leg"]["price"], receipt["target1_price"])
        self.assertEqual(legs["target2_leg"]["price"], receipt["target2_price"])

if __name__ == '__main__':
    unittest.main()
