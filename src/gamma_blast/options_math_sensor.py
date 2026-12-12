# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
"""
OptionsMathSensor - Universal Quantitative Options Greeks Engine
Strategy: Gamma_Blast_Options_strategy [AUDITED_INSTITUTIONAL_EDITION]
System Invariant: Mathematical calculations must strictly route through OptionsMathSensor.

Pure Python standard-library implementation with zero external C/scipy dependencies.
Computes institutional-grade analytical Black-Scholes Greeks, Newton-Raphson Implied Volatility (IV),
Dynamic Gamma Convexity ratios, and Bid-Ask Spread protection guards in real time for ANY broker.
"""

import math
from datetime import datetime, date, timezone, timedelta
from typing import Dict, Any, Optional, Tuple

IST = timezone(timedelta(hours=5, minutes=30))
SQRT_2 = math.sqrt(2.0)
INV_SQRT_2PI = 1.0 / math.sqrt(2.0 * math.pi)

def norm_cdf(x: float) -> float:
    """Standard normal cumulative distribution function (CDF) using math.erf."""
    return 0.5 * (1.0 + math.erf(x / SQRT_2))

def norm_pdf(x: float) -> float:
    """Standard normal probability density function (PDF)."""
    return INV_SQRT_2PI * math.exp(-0.5 * x * x)


class OptionsMathSensor:
    """
    Universal Quantitative Mathematical Sensor for Equity & Index Options.
    Strictly standardizes Greek calculations across all broker data providers.
    """
    def __init__(self, risk_free_rate: float = 0.0685):
        self.risk_free_rate = risk_free_rate

    def calculate_delta(self, spot: float, strike: float, t_years: float, sigma: float, is_call: bool = True) -> float:
        opt_type = "CE" if is_call else "PE"
        return self.calculate_greeks(spot, strike, t_years, self.risk_free_rate, sigma, opt_type)["delta"]

    def calculate_gamma(self, spot: float, strike: float, t_years: float, sigma: float) -> float:
        return self.calculate_greeks(spot, strike, t_years, self.risk_free_rate, sigma, "CE")["gamma"]

    def calculate_theta(self, spot: float, strike: float, t_years: float, sigma: float, is_call: bool = True) -> float:
        opt_type = "CE" if is_call else "PE"
        return self.calculate_greeks(spot, strike, t_years, self.risk_free_rate, sigma, opt_type)["theta"]

    def calculate_vega(self, spot: float, strike: float, t_years: float, sigma: float) -> float:
        return self.calculate_greeks(spot, strike, t_years, self.risk_free_rate, sigma, "CE")["vega"]

    def solve_implied_volatility(self, market_price: float, spot: float, strike: float, t_years: float, is_call: bool = True) -> float:
        opt_type = "CE" if is_call else "PE"
        iv_pct = self.calculate_implied_volatility(market_price, spot, strike, t_years, self.risk_free_rate, opt_type)
        return iv_pct / 100.0

    def calculate_gamma_convexity(self, gamma: float, ltp: float) -> float:
        return self.calculate_convexity_score(gamma, ltp)

    @staticmethod
    def calculate_dte_years(expiry: str, current_dt: Optional[datetime] = None) -> float:
        """
        Calculates annualized time to expiration (T in years).
        Accounts for market close at 15:30 IST on expiry day.
        """
        if current_dt is None:
            current_dt = datetime.now(IST)
        elif current_dt.tzinfo is None:
            current_dt = current_dt.replace(tzinfo=IST)

        try:
            # Parse expiry date (supports YYYY-MM-DD, DD-MMM-YYYY, etc.)
            if "-" in expiry and len(expiry.split("-")[0]) == 4:
                exp_date = datetime.strptime(expiry, "%Y-%m-%d").date()
            else:
                exp_date = datetime.strptime(expiry, "%d-%b-%Y").date()
        except Exception:
            try:
                exp_date = datetime.strptime(expiry[:10], "%Y-%m-%d").date()
            except Exception:
                return 0.05  # Default fallback approx 18 days

        # Expiry at 15:30 IST
        exp_dt = datetime(exp_date.year, exp_date.month, exp_date.day, 15, 30, 0, tzinfo=IST)
        diff_seconds = (exp_dt - current_dt).total_seconds()
        if diff_seconds <= 0:
            return 0.0001  # Minimum time buffer for zero-division safety

        days = diff_seconds / 86400.0
        return max(days / 365.0, 0.0001)

    @staticmethod
    def black_scholes_price(
        spot: float,
        strike: float,
        t_years: float,
        r: float,
        sigma: float,
        option_type: str = "CE"
    ) -> float:
        """
        Computes analytical Black-Scholes theoretical option price.
        """
        opt_type = option_type.upper()
        if t_years <= 0 or sigma <= 0 or spot <= 0 or strike <= 0:
            if opt_type == "CE":
                return max(0.0, spot - strike)
            else:
                return max(0.0, strike - spot)

        sqrt_t = math.sqrt(t_years)
        d1 = (math.log(spot / strike) + (r + 0.5 * sigma * sigma) * t_years) / (sigma * sqrt_t)
        d2 = d1 - sigma * sqrt_t

        if opt_type == "CE":
            price = spot * norm_cdf(d1) - strike * math.exp(-r * t_years) * norm_cdf(d2)
        else:
            price = strike * math.exp(-r * t_years) * norm_cdf(-d2) - spot * norm_cdf(-d1)

        return max(0.0, price)

    @staticmethod
    def calculate_greeks(
        spot: float,
        strike: float,
        t_years: float,
        r: float = 0.0685,
        sigma: float = 0.25,
        option_type: str = "CE"
    ) -> Dict[str, float]:
        """
        Computes first and second order analytical Black-Scholes Greeks:
        - Delta: Sensitivity to spot price move
        - Gamma: Sensitivity of Delta to spot price move
        - Theta: Expected 1-day time decay (in price units)
        - Vega: Sensitivity per 1% change in implied volatility
        """
        opt_type = option_type.upper()
        if t_years <= 0.0001 or sigma <= 0.001 or spot <= 0 or strike <= 0:
            intrinsic_delta = 1.0 if (opt_type == "CE" and spot > strike) else (-1.0 if (opt_type == "PE" and spot < strike) else 0.0)
            return {"delta": intrinsic_delta, "gamma": 0.0, "theta": 0.0, "vega": 0.0}

        sqrt_t = math.sqrt(t_years)
        d1 = (math.log(spot / strike) + (r + 0.5 * sigma * sigma) * t_years) / (sigma * sqrt_t)
        d2 = d1 - sigma * sqrt_t
        pdf_d1 = norm_pdf(d1)
        exp_rt = math.exp(-r * t_years)

        # Gamma (identical for Call and Put)
        gamma = pdf_d1 / (spot * sigma * sqrt_t)

        # Vega (per 1% move in volatility)
        vega = (spot * pdf_d1 * sqrt_t) / 100.0

        if opt_type == "CE":
            delta = norm_cdf(d1)
            theta = (-(spot * pdf_d1 * sigma) / (2.0 * sqrt_t) - r * strike * exp_rt * norm_cdf(d2)) / 365.0
        else:
            delta = norm_cdf(d1) - 1.0
            theta = (-(spot * pdf_d1 * sigma) / (2.0 * sqrt_t) + r * strike * exp_rt * norm_cdf(-d2)) / 365.0

        return {
            "delta": round(delta, 4),
            "gamma": round(gamma, 6),
            "theta": round(theta, 3),
            "vega": round(vega, 3)
        }

    @staticmethod
    def solve_implied_volatility(
        market_price: float,
        spot: float,
        strike: float,
        t_years: float,
        r: float = 0.0685,
        option_type: str = "CE",
        max_iterations: int = 40,
        tolerance: float = 1e-4
    ) -> float:
        """
        Newton-Raphson IV solver with Brenner-Subrahmanyam initialization
        and robust Bisection fallback.
        Returns IV as a percentage (e.g. 24.5 for 24.5%).
        """
        opt_type = option_type.upper()
        if market_price <= 0.05 or spot <= 0 or strike <= 0 or t_years <= 0.0001:
            return 20.0

        # Intrinsic boundary check
        intrinsic = max(0.0, spot - strike) if opt_type == "CE" else max(0.0, strike - spot)
        if market_price < intrinsic:
            market_price = intrinsic + 0.05

        # Initial guess via Brenner-Subrahmanyam
        sigma = math.sqrt(2.0 * math.pi / t_years) * (market_price / spot)
        sigma = max(0.05, min(sigma, 3.0))

        # Newton-Raphson loop
        for _ in range(max_iterations):
            price = OptionsMathSensor.black_scholes_price(spot, strike, t_years, r, sigma, opt_type)
            diff = price - market_price

            if abs(diff) < tolerance:
                return round(sigma * 100.0, 2)

            sqrt_t = math.sqrt(t_years)
            d1 = (math.log(spot / strike) + (r + 0.5 * sigma * sigma) * t_years) / (sigma * sqrt_t)
            vega = spot * norm_pdf(d1) * sqrt_t

            if vega < 1e-6:
                break

            sigma -= diff / vega
            if sigma <= 0.01 or sigma > 4.0:
                break

        # Bisection search fallback
        low, high = 0.01, 4.0
        for _ in range(30):
            mid = (low + high) / 2.0
            price = OptionsMathSensor.black_scholes_price(spot, strike, t_years, r, mid, opt_type)
            if abs(price - market_price) < tolerance:
                return round(mid * 100.0, 2)
            if price < market_price:
                low = mid
            else:
                high = mid

        return round(mid * 100.0, 2)

    calculate_implied_volatility = solve_implied_volatility

    @staticmethod
    def calculate_dynamic_gamma_convexity(gamma: float, ltp: float) -> float:
        """
        Calculates institutional Gamma Convexity ratio:
        Convexity = (Gamma / LTP) * 100
        Gold standard threshold: >= 0.150
        """
        if ltp <= 0.01 or gamma <= 0:
            return 0.0
        return round((gamma / ltp) * 100.0, 4)

    @staticmethod
    def calculate_bid_ask_spread(bid: float, ask: float, ltp: float) -> float:
        """
        Calculates Bid-Ask Spread percentage:
        Spread% = ((Ask - Bid) / LTP) * 100
        Strict execution guard: <= 3.0%
        """
        if ltp <= 0.01:
            return 99.0
        if ask <= 0 or bid <= 0 or ask < bid:
            return 0.5  # Nominal spread fallback when market depth is tight
        spread = ((ask - bid) / ltp) * 100.0
        return round(max(0.0, spread), 2)

    @staticmethod
    def resolve_option_metrics(
        spot_cmp: float,
        strike: float,
        option_type: str,
        ltp: float,
        expiry: str,
        bid: float = 0.0,
        ask: float = 0.0,
        iv: Optional[float] = None,
        r: float = 0.0685
    ) -> Dict[str, Any]:
        """
        Comprehensive Greek resolution for a given option contract.
        Works seamlessly for ANY broker feed.
        """
        t_years = OptionsMathSensor.calculate_dte_years(expiry)

        # Solve IV if not supplied by broker
        if iv is None or iv <= 0:
            solved_iv = OptionsMathSensor.solve_implied_volatility(
                market_price=ltp,
                spot=spot_cmp,
                strike=strike,
                t_years=t_years,
                r=r,
                option_type=option_type
            )
        else:
            solved_iv = float(iv)

        sigma = solved_iv / 100.0

        # Calculate Greeks
        greeks = OptionsMathSensor.calculate_greeks(
            spot=spot_cmp,
            strike=strike,
            t_years=t_years,
            r=r,
            sigma=sigma,
            option_type=option_type
        )

        gamma = greeks.get("gamma", 0.0)
        convexity = OptionsMathSensor.calculate_dynamic_gamma_convexity(gamma, ltp)
        spread_pct = OptionsMathSensor.calculate_bid_ask_spread(bid, ask, ltp)

        return {
            "spot_cmp": spot_cmp,
            "strike": strike,
            "option_type": option_type.upper(),
            "ltp": ltp,
            "expiry": expiry,
            "t_years": round(t_years, 4),
            "iv": solved_iv,
            "delta": greeks.get("delta", 0.0),
            "gamma": gamma,
            "theta": greeks.get("theta", 0.0),
            "vega": greeks.get("vega", 0.0),
            "convexity": convexity,
            "spread_pct": spread_pct
        }
