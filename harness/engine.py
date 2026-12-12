# free signals: https://194-242-56-10.sslip.io/m/gh
import numpy as np
from typing import Dict, Any
from .schema import StrategyContract

class DeterministicPayoffSensor:
    """
    Independent math validator: Computes exact payoff curves,
    risk parameters, and breakevens across a 1,000-point array.
    """

    @staticmethod
    def evaluate_strategy(contract: StrategyContract) -> Dict[str, Any]:
        spot = contract.spot_price
        underlying_range = np.linspace(spot * 0.5, spot * 1.5, 1000)
        net_payoff = np.zeros_like(underlying_range)
        net_premium_flow = 0.0

        for leg in contract.legs:
            total_shares = leg.contracts * leg.lot_size
            cost = leg.premium * total_shares

            if leg.option_type == "CE":
                intrinsic = np.maximum(underlying_range - leg.strike, 0)
            else:
                intrinsic = np.maximum(leg.strike - underlying_range, 0)

            if leg.action == "BUY":
                leg_payoff = (intrinsic - leg.premium) * total_shares
                net_premium_flow -= cost
            else:
                leg_payoff = (leg.premium - intrinsic) * total_shares
                net_premium_flow += cost

            net_payoff += leg_payoff

        max_profit = float(np.max(net_payoff))
        max_loss = float(np.min(net_payoff))

        # Risk-defined verification
        undefined_downside = (net_payoff[0] <= -1e8) or (net_payoff[0] < net_payoff[1] and net_payoff[0] < 0)
        undefined_upside = (net_payoff[-1] <= -1e8) or (net_payoff[-1] < net_payoff[-2] and net_payoff[-1] < 0)
        is_risk_defined = not (undefined_downside or undefined_upside)

        # Breakeven point detection
        sign_changes = np.where(np.diff(np.sign(net_payoff)))[0]
        breakevens = [round(float(underlying_range[idx]), 2) for idx in sign_changes]

        # NSE SPAN + Exposure margin estimate
        margin_required = DeterministicPayoffSensor._estimate_margin(contract, abs(max_loss), is_risk_defined)

        rr_ratio = round(max_profit / abs(max_loss), 2) if (is_risk_defined and max_loss != 0) else 0.0

        return {
            "max_profit": round(max_profit, 2),
            "max_loss": round(abs(max_loss), 2) if is_risk_defined else float("inf"),
            "is_risk_defined": is_risk_defined,
            "net_premium_flow": round(net_premium_flow, 2),
            "breakevens": breakevens,
            "margin_required": round(margin_required, 2),
            "risk_reward_ratio": rr_ratio
        }

    @staticmethod
    def _estimate_margin(contract: StrategyContract, max_loss: float, is_risk_defined: bool) -> float:
        if is_risk_defined:
            return max_loss * 1.15
        total_notional = sum(leg.strike * leg.contracts * leg.lot_size for leg in contract.legs if leg.action == "SELL")
        return total_notional * 0.18
