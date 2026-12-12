# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
"""
Quant Alpha Scanner - Institutional Standalone High-Speed Engine
Strategy: Gamma_Blast_Options_strategy [PRIVATE_HEDGE_FUND_CLI]
Built exclusively for personal workstation monitoring.

Features:
- Scans live DhanHQ Option Chains across F&O universe.
- Computes Net GEX (in Crores), Zero-Gamma Flip levels, and Volatility Regimes.
- Detects Trapped Writer Capitulation (Short-Covering squeezes with VOI > 15%).
- Standardizes sub-millisecond analytical Black-Scholes Greeks via OptionsMathSensor.
"""

import os
import sys
import json
import time
import argparse
from pathlib import Path
from datetime import datetime, timezone, timedelta
from typing import Dict, List, Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv
load_dotenv(ROOT / ".env", override=True)

from src.gamma_blast.dhan_options_resolver import DhanOptionsResolver
from src.gamma_blast.options_math_sensor import OptionsMathSensor
from src.gamma_blast.quant_advanced_engine import QuantAdvancedEngine

IST = timezone(timedelta(hours=5, minutes=30))

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

class Color:
    RESET = "\033[0m"
    BOLD = "\033[1m"
    GREEN = "\033[32m"
    RED = "\033[31m"
    YELLOW = "\033[33m"
    CYAN = "\033[36m"
    PURPLE = "\033[35m"
    BLUE = "\033[34m"
    WHITE = "\033[37m"

def print_banner():
    print(f"\n{Color.BOLD}{Color.CYAN}" + "=" * 85 + f"{Color.RESET}")
    print(f"{Color.BOLD}{Color.YELLOW}   [+] QUANT ALPHA SCANNER | INSTITUTIONAL GEX & TRAPPED WRITER SQUEEZE ENGINE{Color.RESET}")
    print(f"{Color.WHITE}   DhanHQ Live Feed | Analytical Black-Scholes Greeks | Net Gamma Exposure (GEX){Color.RESET}")
    print(f"{Color.CYAN}" + "=" * 85 + f"{Color.RESET}\n")

def run_alpha_scan(limit: int = 10, override_symbols: Any = None):
    client_id = os.getenv("DHAN_CLIENT_ID", "")
    access_token = os.getenv("DHAN_ACCESS_TOKEN", "")

    resolver = DhanOptionsResolver(client_id, access_token)

    if override_symbols:
        symbols = override_symbols[:limit]
    else:
        # Load active watchlists or universe
        state_file = ROOT / "data" / "gamma_blast" / "active_watchlists_state.json"
        if not state_file.exists():
            state_file = ROOT / "Gamma_Blast_Options_strategy_Package" / "data" / "active_watchlists_state.json"

        symbols = ["RELIANCE", "HDFCBANK", "ICICIBANK", "INFY", "TCS", "SBIN", "BHARTIARTL", "MARICO", "BHEL"]
        if state_file.exists():
            try:
                with open(state_file, "r", encoding="utf-8") as f:
                    d = json.load(f)
                    res_stocks = [s["symbol"] for s in d.get("step4_resistance_watchlist", [])]
                    sup_stocks = [s["symbol"] for s in d.get("step5_support_watchlist", [])]
                    found = list(dict.fromkeys(res_stocks + sup_stocks))
                    if found:
                        symbols = found[:limit]
            except Exception:
                pass
        symbols = symbols[:limit]

    # Pre-Market Freshness & Auto-Catchup Gate
    sr_file = ROOT / "data" / "gamma_blast" / "daily_sr_zones.json"
    today_str = datetime.now(IST).strftime("%Y-%m-%d")
    is_fresh = False
    if sr_file.exists():
        try:
            with open(sr_file, "r", encoding="utf-8") as f:
                d = json.load(f)
                if d.get("metadata", {}).get("as_of_session") == today_str:
                    is_fresh = True
        except Exception:
            pass

    if not is_fresh and datetime.now(IST).hour >= 9:
        print(f"{Color.YELLOW}[*] Today's ({today_str}) Step 1 Premarket zones missing or stale. Running auto-catchup...{Color.RESET}")
        from src.gamma_blast.daily_premarket_runner import compute_daily_sr_all_stocks
        compute_daily_sr_all_stocks(as_of_date=today_str)
        print(f"{Color.GREEN}[+] Step 1 S&D zones computed successfully! Proceeding to live scan...{Color.RESET}\n")

    print(f"[*] Scanning {len(symbols)} high-priority F&O underlyings at {datetime.now(IST).strftime('%H:%M:%S IST')}...")
    
    gex_summaries = []
    capitulation_triggers = []

    for sym in symbols:
        scrip_id = resolver.token_map.get(sym, 0)
        lot_size = resolver.lot_map.get(sym, 500)
        spot = resolver._get_cached_quote(scrip_id)
        if spot <= 0:
            spot = 1000.0  # nominal fallback for off-hours

        expiry = resolver.get_current_monthly_expiry(scrip_id)
        if not expiry:
            continue

        oc = resolver.fetch_option_chain(scrip_id, expiry)
        if not oc:
            continue

        # 1. GEX Profile
        gex_prof = QuantAdvancedEngine.generate_gex_profile(sym, spot, expiry, lot_size, oc)
        gex_summaries.append(gex_prof)

        # 2. Trapped Writers
        trapped = QuantAdvancedEngine.detect_trapped_writer_capitulation(sym, spot, spot * 1.01, spot * 0.99, oc, lot_size)
        if trapped:
            capitulation_triggers.extend(trapped)

    # Display GEX Regimes
    print(f"\n{Color.BOLD}{Color.PURPLE}--- [1. DEALER GAMMA EXPOSURE (GEX) & REGIME PROFILES] ---{Color.RESET}")
    header_gex = f"{'SYMBOL':<12} | {'CMP':<8} | {'NET GEX (CR)':<14} | {'REGIME':<18} | {'FLIP LEVEL':<10} | {'DIST FLIP %':<11} | {'CALL WALL':<10}"
    print(header_gex)
    print("-" * len(header_gex))

    for g in gex_summaries:
        net_cr = g["total_net_gex_cr"]
        reg = g["regime"]
        reg_col = Color.GREEN if reg == "POSITIVE_GAMMA" else Color.RED
        net_str = f"{net_cr:+.2f} Cr"
        print(f"{g['symbol']:<12} | {g['spot']:<8.2f} | {net_str:<14} | {reg_col}{reg:<18}{Color.RESET} | {g['zero_gamma_flip_price']:<10.2f} | {g['distance_to_flip_pct']:<+10.2f}% | {g['call_wall_strike']:<10.1f}")

    # Display Trapped Writer Capitulation
    print(f"\n{Color.BOLD}{Color.YELLOW}--- [2. TRAPPED WRITER CAPITULATION & VOI VELOCITY SIGNALS] ---{Color.RESET}")
    if not capitulation_triggers:
        print("  [INFO] No acute trapped writer squeezes detected on current tick iteration.")
    else:
        header_cap = f"{'CONTRACT':<18} | {'LTP':<8} | {'OI':<9} | {'Δ OI %':<9} | {'VOL MULT':<9} | {'VOI %':<8} | {'SQUEEZE SCORE':<14} | {'STATUS'}"
        print(header_cap)
        print("-" * 105)
        for t in capitulation_triggers[:8]:
            score_col = Color.RED if t["squeeze_score"] >= 65 else Color.YELLOW
            print(f"{t['contract']:<18} | {t['ltp']:<8.2f} | {t['oi']:<9} | {t['delta_oi_pct']:<+8.1f}% | {t['vol_expansion']:<8.2f}x | {t['voi_pct']:<7.1f}% | {score_col}{t['squeeze_score']:<14.1f}{Color.RESET} | {t['direction']}")

    print(f"\n{Color.CYAN}====================================================================================={Color.RESET}\n")

def main():
    parser = argparse.ArgumentParser(description="Quant Alpha Scanner - Institutional GEX & Squeeze Engine")
    parser.add_argument("--loop", action="store_true", help="Run in continuous real-time loop")
    parser.add_argument("--interval", type=int, default=5, help="Scan interval in seconds (default: 5)")
    parser.add_argument("--limit", type=int, default=10, help="Maximum symbols to scan (default: 10)")
    parser.add_argument("--symbols", type=str, default="", help="Comma-separated list of symbols to scan (e.g. RELIANCE,HDFCBANK)")
    args = parser.parse_args()

    print_banner()

    sym_list = [s.strip().upper() for s in args.symbols.split(",") if s.strip()] if args.symbols else None

    if args.loop:
        print(f"[*] Starting continuous scanning loop every {args.interval}s. Press Ctrl+C to stop.\n")
        try:
            while True:
                run_alpha_scan(limit=args.limit, override_symbols=sym_list)
                time.sleep(args.interval)
        except KeyboardInterrupt:
            print("\n[!] Scanner halted by user.")
    else:
        run_alpha_scan(limit=args.limit, override_symbols=sym_list)

if __name__ == "__main__":
    main()
