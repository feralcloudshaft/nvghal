"""
Second-Order Greeks & Institutional Market Microstructure Engine
[GAMMA_BLAST_v1.4_EXTENSIONS]

Calculates:
1. Vanna: dDelta/dVol (Cross-sensitivity of Delta to Implied Volatility shifts).
2. Charm: -dDelta/dt (Delta decay per day of holding).
3. Max Pain Strike: Minimizes total option buyer payoff at expiration.
4. Institutional OI Walls: Identifies key Call Resistance and Put Support pinning levels.
5. Dynamic PCR: Put-Call Ratio across Open Interest and Traded Volume.
"""

import math
from typing import Dict, List, Tuple, Any, Optional

SQRT_2PI = math.sqrt(2.0 * math.pi)

def _norm_pdf(x: float) -> float:
    """Standard Normal Probability Density Function."""
    return math.exp(-0.5 * x * x) / SQRT_2PI

def _norm_cdf(x: float) -> float:
    """Standard Normal Cumulative Distribution Function (Hastings approximation)."""
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))

def calculate_d1_d2(spot: float, strike: float, dte: float, iv_pct: float, rate: float = 0.07) -> Tuple[float, float, float]:
    """
    Computes d1, d2, and time to maturity T in years.
    Guards against zero/negative DTE and zero IV.
    """
    if spot <= 0 or strike <= 0:
        return 0.0, 0.0, 0.0
    
    t_years = max(dte, 0.5) / 365.0
    sigma = max(iv_pct, 1.0) / 100.0
    
    sqrt_t = math.sqrt(t_years)
    d1 = (math.log(spot / strike) + (rate + 0.5 * sigma * sigma) * t_years) / (sigma * sqrt_t)
    d2 = d1 - sigma * sqrt_t
    return d1, d2, t_years

def calculate_vanna(spot: float, strike: float, dte: float, iv_pct: float, rate: float = 0.07) -> float:
    """
    Computes Vanna: dDelta / dVol.
    Expressed as shift in Delta per 1% change in Implied Volatility.
    A positive Vanna on OTM Calls signals aggressive mechanical gamma squeeze potential.
    """
    d1, d2, t_years = calculate_d1_d2(spot, strike, dte, iv_pct, rate)
    if t_years <= 0:
        return 0.0
    
    sigma = max(iv_pct, 1.0) / 100.0
    pdf_d1 = _norm_pdf(d1)
    
    # Vanna = -phi(d1) * d2 / sigma
    # Scaled per 1% IV shift
    raw_vanna = -pdf_d1 * d2 / sigma
    vanna_per_1pct_iv = raw_vanna / 100.0
    return round(vanna_per_1pct_iv, 5)

def calculate_charm(spot: float, strike: float, dte: float, iv_pct: float, option_type: str = "CE", rate: float = 0.07) -> float:
    """
    Computes Charm: -dDelta / dt (Delta decay per calendar day).
    Crucial for assessing rollover timing and theta drag.
    """
    d1, d2, t_years = calculate_d1_d2(spot, strike, dte, iv_pct, rate)
    if t_years <= 0:
        return 0.0
    
    sigma = max(iv_pct, 1.0) / 100.0
    sqrt_t = math.sqrt(t_years)
    pdf_d1 = _norm_pdf(d1)
    
    # Standard Black-Scholes charm formulation
    term1 = rate / (sigma * sqrt_t)
    term2 = d2 / (2.0 * t_years)
    annual_charm = pdf_d1 * (term1 - term2)
    
    if option_type.upper() == "PE":
        annual_charm = -annual_charm
        
    charm_per_day = annual_charm / 365.0
    return round(charm_per_day, 5)

def calculate_max_pain(strikes_data: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Computes Max Pain strike across an option chain distribution.
    strikes_data: list of dicts with keys: 'strike', 'ce_oi', 'pe_oi'
    """
    if not strikes_data:
        return {"max_pain_strike": 0.0, "total_pain_value": 0.0}
    
    strikes = [float(item["strike"]) for item in strikes_data if float(item.get("strike", 0)) > 0]
    if not strikes:
        return {"max_pain_strike": 0.0, "total_pain_value": 0.0}
    
    min_pain = float("inf")
    best_strike = strikes[0]
    
    for test_strike in strikes:
        total_loss = 0.0
        for item in strikes_data:
            k = float(item["strike"])
            ce_oi = float(item.get("ce_oi", 0) or 0)
            pe_oi = float(item.get("pe_oi", 0) or 0)
            
            # CE buyer payoff if underlying expires at test_strike
            if test_strike > k:
                total_loss += (test_strike - k) * ce_oi
            # PE buyer payoff if underlying expires at test_strike
            if test_strike < k:
                total_loss += (k - test_strike) * pe_oi
                
        if total_loss < min_pain:
            min_pain = total_loss
            best_strike = test_strike
            
    return {
        "max_pain_strike": best_strike,
        "total_pain_value": round(min_pain, 2)
    }

def calculate_oi_walls(strikes_data: List[Dict[str, Any]], spot: Optional[float] = None) -> Dict[str, Any]:
    """
    Identifies institutional Call Resistance Wall (highest CE OI)
    and Put Support Floor (highest PE OI), plus Put-Call Ratio (PCR).
    """
    if not strikes_data:
        return {
            "ce_resistance_wall": 0.0,
            "call_resistance_wall": 0.0,
            "ce_wall_oi": 0,
            "pe_support_floor": 0.0,
            "put_support_floor": 0.0,
            "pe_floor_oi": 0,
            "pcr_oi": 1.0,
            "pcr_volume": 1.0,
            "spot": spot
        }
        
    max_ce_oi = -1
    ce_wall_strike = 0.0
    total_ce_oi = 0
    total_ce_vol = 0
    
    max_pe_oi = -1
    pe_floor_strike = 0.0
    total_pe_oi = 0
    total_pe_vol = 0
    
    for item in strikes_data:
        k = float(item.get("strike", 0))
        ce_oi = int(item.get("ce_oi", 0) or 0)
        pe_oi = int(item.get("pe_oi", 0) or 0)
        ce_vol = int(item.get("ce_volume") or item.get("ce_vol") or 0)
        pe_vol = int(item.get("pe_volume") or item.get("pe_vol") or 0)

        
        total_ce_oi += ce_oi
        total_pe_oi += pe_oi
        total_ce_vol += ce_vol
        total_pe_vol += pe_vol
        
        if ce_oi > max_ce_oi:
            max_ce_oi = ce_oi
            ce_wall_strike = k
            
        if pe_oi > max_pe_oi:
            max_pe_oi = pe_oi
            pe_floor_strike = k
            
    pcr_oi = round(total_pe_oi / max(total_ce_oi, 1), 3)
    pcr_vol = round(total_pe_vol / max(total_ce_vol, 1), 3)
    
    return {
        "ce_resistance_wall": ce_wall_strike,
        "call_resistance_wall": ce_wall_strike,
        "ce_wall_oi": max(max_ce_oi, 0),
        "pe_support_floor": pe_floor_strike,
        "put_support_floor": pe_floor_strike,
        "pe_floor_oi": max(max_pe_oi, 0),
        "total_ce_oi": total_ce_oi,
        "total_pe_oi": total_pe_oi,
        "pcr_oi": pcr_oi,
        "pcr_volume": pcr_vol,
        "spot": spot
    }

