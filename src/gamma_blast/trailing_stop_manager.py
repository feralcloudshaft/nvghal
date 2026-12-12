"""
Dynamic Trailing Stop-Loss & Breakeven Ratchet Engine
[GAMMA_BLAST_v1.4_EXTENSIONS]

Manages option trade lifecycles with institutional profit protection:
1. Breakeven Ratchet: Moves SL to Cost + Friction buffer immediately upon Target 1 (+40% / 1.6R) fill.
2. Dynamic Runner Trailing: Locks in 85% of peak high-water mark once profit exceeds +50%.
3. EOD Expiry Defense: Triggers square-off at 15:15 IST on expiry days to eliminate overnight theta crush.
"""

from typing import Dict, List, Any, Optional
from datetime import datetime, timezone, timedelta

IST = timezone(timedelta(hours=5, minutes=30))

class TrailingStopManager:
    def __init__(
        self,
        enable_breakeven_ratchet: bool = True,
        breakeven_buffer_pct: float = 0.15,
        trailing_activation_roi_pct: float = 50.0,
        trailing_giveback_pct: float = 15.0,
        eod_cutoff_time_ist: str = "15:15"
    ):
        self.enable_breakeven_ratchet = enable_breakeven_ratchet
        self.breakeven_buffer_pct = breakeven_buffer_pct
        self.trailing_activation_roi_pct = trailing_activation_roi_pct
        self.trailing_giveback_pct = trailing_giveback_pct
        self.eod_cutoff_time_ist = eod_cutoff_time_ist
        self.positions: Dict[str, Dict[str, Any]] = {}

    def register_position(
        self,
        position_id: str,
        symbol: str,
        option_type: str,
        strike: float,
        entry_price: float,
        initial_sl_pct: float = 25.0,
        target_1_pct: float = 40.0,
        target_2_pct: float = 70.0,
        lots: int = 1,
        is_expiry_day: bool = False
    ) -> Dict[str, Any]:
        """Registers a new active trade for lifecycle tracking."""
        initial_sl = round(entry_price * (1.0 - (initial_sl_pct / 100.0)), 2)
        target_1 = round(entry_price * (1.0 + (target_1_pct / 100.0)), 2)
        target_2 = round(entry_price * (1.0 + (target_2_pct / 100.0)), 2)
        
        pos = {
            "position_id": position_id,
            "symbol": symbol,
            "option_type": option_type,
            "strike": strike,
            "entry_price": entry_price,
            "current_sl": initial_sl,
            "initial_sl": initial_sl,
            "target_1": target_1,
            "target_2": target_2,
            "high_water_mark": entry_price,
            "lots": lots,
            "target_1_hit": False,
            "breakeven_locked": False,
            "status": "OPEN",
            "is_expiry_day": is_expiry_day,
            "registered_at": datetime.now(IST).isoformat(),
            "last_action": "POSITION_OPENED"
        }
        self.positions[position_id] = pos
        return pos

    def update_price(
        self,
        position_id: str,
        current_price: float,
        current_time_ist: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Evaluates current price tick against stop-loss, targets,
        and dynamic ratchets.
        """
        if position_id not in self.positions:
            return {"status": "NOT_FOUND"}
            
        pos = self.positions[position_id]
        if pos["status"] != "OPEN":
            return {"status": pos["status"], "position": pos}

        entry = pos["entry_price"]
        current_sl = pos["current_sl"]
        initial_sl = pos["initial_sl"]
        target_1 = pos["target_1"]
        target_2 = pos["target_2"]
        
        # Update high-water mark
        if current_price > pos["high_water_mark"]:
            pos["high_water_mark"] = current_price
            
        hwm = pos["high_water_mark"]
        current_roi_pct = ((current_price - entry) / entry) * 100.0
        risk_amount = entry - initial_sl
        current_r = round((current_price - entry) / max(risk_amount, 0.01), 2)
        
        # 1. Stop-Loss Trigger Check
        if current_price <= current_sl:
            pos["status"] = "CLOSED_STOP_LOSS"
            realized_r = -1.0 if not pos["breakeven_locked"] else round((current_sl - entry) / max(risk_amount, 0.01), 2)
            pos["last_action"] = "STOP_LOSS_HIT"
            return {
                "action": "EXIT_ALL",
                "reason": "STOP_LOSS_HIT",
                "exit_price": current_price,
                "realized_r": realized_r,
                "breakeven_protected": pos["breakeven_locked"],
                "position": pos
            }

        # 2. Target 2 Exit Check (Full Runner Target)
        if current_price >= target_2:
            pos["status"] = "CLOSED_TARGET_2"
            pos["last_action"] = "TARGET_2_HIT"
            return {
                "action": "EXIT_ALL",
                "reason": "TARGET_2_HIT",
                "exit_price": current_price,
                "realized_r": 2.80,
                "position": pos
            }

        # 3. Target 1 Partial Fill & Breakeven Ratchet
        action_payload = {"action": "HOLD", "current_r": current_r, "position": pos}
        
        if current_price >= target_1 and not pos["target_1_hit"]:
            pos["target_1_hit"] = True
            pos["last_action"] = "TARGET_1_HIT"
            action_payload = {
                "action": "PARTIAL_EXIT_T1",
                "exit_portion": 0.50,
                "exit_price": current_price,
                "realized_r": 1.60,
                "position": pos
            }
            
            if self.enable_breakeven_ratchet and not pos["breakeven_locked"]:
                # Ratchet SL to cost + friction buffer (e.g. +0.15%)
                be_sl = round(entry * (1.0 + (self.breakeven_buffer_pct / 100.0)), 2)
                pos["current_sl"] = be_sl
                pos["breakeven_locked"] = True
                action_payload["ratchet_action"] = "RATCHET_BREAKEVEN"
                action_payload["new_stop_loss"] = be_sl
                action_payload["reason"] = f"Target 1 achieved. Stop loss locked to Breakeven (Rs {be_sl})."

        # 4. Dynamic Runner Trailing (Past +50% ROI)
        if pos["breakeven_locked"] and current_roi_pct >= self.trailing_activation_roi_pct:
            trailed_sl = round(hwm * (1.0 - (self.trailing_giveback_pct / 100.0)), 2)
            if trailed_sl > pos["current_sl"]:
                pos["current_sl"] = trailed_sl
                action_payload["trail_action"] = "TRAIL_STOP_LOSS"
                action_payload["new_stop_loss"] = trailed_sl
                action_payload["reason"] = f"Runner trailing SL ratcheted to Rs {trailed_sl} (85% of peak Rs {hwm})."

        # 5. EOD Time-Decay Defense on Expiry Days
        if pos["is_expiry_day"]:
            now_str = current_time_ist or datetime.now(IST).strftime("%H:%M")
            if now_str >= self.eod_cutoff_time_ist:
                pos["status"] = "CLOSED_EOD_DEFENSE"
                pos["last_action"] = "EOD_EXPIRY_SQUARE_OFF"
                return {
                    "action": "EXIT_ALL",
                    "reason": "EOD_EXPIRY_SQUARE_OFF",
                    "exit_price": current_price,
                    "realized_r": current_r,
                    "position": pos
                }

        return action_payload

    def get_active_positions(self) -> List[Dict[str, Any]]:
        """Returns all open positions."""
        return [p for p in self.positions.values() if p["status"] == "OPEN"]
