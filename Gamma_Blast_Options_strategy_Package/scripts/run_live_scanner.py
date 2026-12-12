# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
"""
Gamma_Blast_Options_strategy - Headless Live Scanner & Execution Daemon [v1.4.0 AUDITED_INSTITUTIONAL_EDITION]
Executes real-time market scanning, options strike resolution, microstructure trigger
evaluation, and Telegram signal dispatching.
Completely standalone and decoupled from any web dashboard server.

CLI Options:
  --dry-run                 Execute a single scanning cycle and print status table
  --broadcast-watchlist     Scan, resolve 12-contract OTM options radar, broadcast to Telegram, and exit
  --force-entry SYMBOL      Force an immediate entry setup alert for specified symbol (e.g. --force-entry DRREDDY)
  --interval SECONDS        Continuous loop polling interval (default from config: 3.5s)
  --max-iterations N        Exit after N cycles
"""

import os
import sys
import time
import json
import argparse
import logging
from pathlib import Path
from datetime import datetime, timezone, timedelta
from typing import Dict, List, Any, Optional

# Add parent directory to python path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

try:
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    if hasattr(sys.stderr, 'reconfigure'):
        sys.stderr.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    pass

from core.watchlist_scanner import WatchlistScanner
from core.options_resolver import OptionsResolver
from core.microstructure_daemon import MicrostructureDaemon
from core.telegram_dispatcher import TelegramDispatcher
from core.persistent_state_manager import PersistentStateManager

IST = timezone(timedelta(hours=5, minutes=30))

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S"
)
logger = logging.getLogger("GammaBlastScanner")

def load_env(override: bool = True):
    """Loads environment variables from config/.env, root .env, or config/broker_credentials.json."""
    candidates = [
        ROOT / "config" / ".env",
        ROOT / ".env",
        ROOT.parent / ".env",
    ]
    for env_path in candidates:
        if env_path.exists():
            with open(env_path, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if line and not line.startswith("#") and "=" in line:
                        k, v = line.split("=", 1)
                        k = k.strip()
                        v = v.strip().strip('"').strip("'")
                        if override or (k not in os.environ):
                            os.environ[k] = v
            break

    cred_json = ROOT / "config" / "broker_credentials.json"
    if cred_json.exists():
        try:
            with open(cred_json, "r", encoding="utf-8") as f:
                d = json.load(f)
                if "client_id" in d and ("DHAN_CLIENT_ID" not in os.environ or override):
                    os.environ["DHAN_CLIENT_ID"] = d["client_id"]
                if "access_token" in d and ("DHAN_ACCESS_TOKEN" not in os.environ or override):
                    os.environ["DHAN_ACCESS_TOKEN"] = d["access_token"]
        except Exception:
            pass

def print_banner():
    print("\n" + "=" * 85)
    print("  GAMMA_BLAST_OPTIONS_STRATEGY - LIVE SCANNER & DISPATCHER [v1.4.0]")
    print(f"  System Time: {datetime.now(IST).strftime('%Y-%m-%d %H:%M:%S IST')}")
    print("  Decoupled Architecture | Direct Telegram Dispatch | DTE >= 8 Roll Protocol")
    print("  Bid-Ask Spread Guard <= 3.0% | Gamma Convexity (Gamma/LTP)*100 >= 0.150")
    print("=" * 85)

def print_status_table(stocks_data: Dict[str, List[Dict[str, Any]]], options_list: List[Dict[str, Any]], alerts: List[Dict[str, Any]]):
    print("\n" + "-" * 85)
    print("  [1] ACTIVE S&R WATCHLIST STOCKS (Target: 3 Resistance CE + 3 Support PE)")
    print("-" * 85)
    print(f"{'Type':<12} | {'Symbol':<12} | {'CMP (Rs)':<10} | {'Zone Bounds':<18} | {'Dist %':<8} | {'50 EMA Trend':<10}")
    print("-" * 85)

    res = stocks_data.get("resistance_watchlist", [])
    sup = stocks_data.get("support_watchlist", [])

    for s in res:
        z_str = f"{s.get('zone_bottom', 0):.1f} - {s.get('zone_top', 0):.1f}"
        trend = "BULLISH" if s.get("trend_aligned") else "MIXED"
        print(f"{'RESISTANCE':<12} | {s.get('symbol', ''):<12} | {s.get('cmp', 0.0):<10.2f} | {z_str:<18} | {s.get('distance_pct', 0.0):<8.2f}% | {trend:<10}")

    for s in sup:
        z_str = f"{s.get('zone_bottom', 0):.1f} - {s.get('zone_top', 0):.1f}"
        trend = "BEARISH" if s.get("trend_aligned") else "MIXED"
        print(f"{'SUPPORT':<12} | {s.get('symbol', ''):<12} | {s.get('cmp', 0.0):<10.2f} | {z_str:<18} | {s.get('distance_pct', 0.0):<8.2f}% | {trend:<10}")

    print("-" * 85)
    print("  [2] HIGH-CONVEXITY OPTIONS WATCHLIST (Target: 12 Contracts: 6 CE + 6 PE)")
    print("-" * 85)
    print(f"{'Type':<4} | {'Symbol':<12} | {'Strike':<8} | {'LTP':<8} | {'OI':<10} | {'Delta':<7} | {'Convexity':<10} | {'Spread %':<8}")
    print("-" * 85)

    for o in options_list:
        o_type = o.get("option_type", "CE")
        sym = o.get("symbol", "")
        strike = o.get("strike", 0.0)
        ltp = o.get("ltp", 0.0)
        oi = o.get("oi", 0)
        delta = o.get("delta", 0.0)
        conv = o.get("convexity", o.get("gamma_convexity", 0.0))
        sprd = o.get("spread_pct", o.get("bid_ask_spread_pct", 0.0))
        print(f"{o_type:<4} | {sym:<12} | {strike:<8.1f} | {ltp:<8.2f} | {oi:<10,d} | {delta:<7.2f} | {conv:<10.4f} | {sprd:<8.2f}%")

    if alerts:
        print("-" * 85)
        print("  [3] RECENT MICROSTRUCTURE ALERTS")
        print("-" * 85)
        for a in alerts[-5:]:
            print(f"  * [{a.get('time_str', '')}] {a.get('symbol')} {a.get('strike')} {a.get('option_type')} @ Rs {a.get('entry_ltp', a.get('entry_price'))} (Target 1: {a.get('target1', a.get('target_1'))}, SL: {a.get('stop_loss')})")
    print("-" * 85 + "\n")

def execute_broadcast_watchlist(scanner, options_resolver, state_mgr, telegram_dispatcher, cid, tok):
    """Executes single scan and broadcasts 12-contract OTM options radar to Telegram."""
    logger.info("Scanning universe for active watchlist stocks...")
    stocks_result = scanner.scan_universe()
    res_stocks = stocks_result.get("resistance_watchlist", [])
    sup_stocks = stocks_result.get("support_watchlist", [])

    state_mgr.sync_scanned_stocks(res_stocks, sup_stocks, prune_unlisted=True)
    active_stocks = state_mgr.get_combined_stocks_watchlist()

    logger.info("Resolving high-convexity OTM options (6 CE + 6 PE)...")
    resolved_options = options_resolver.resolve_options_for_stocks(active_stocks)
    state_mgr.sync_scanned_options(resolved_options, prune_unlisted=True)
    active_options = state_mgr.get_combined_options_watchlist()

    fno_ids = [int(o["security_id"]) for o in active_options if o.get("security_id")]
    if fno_ids and cid and tok:
        live_fno_quotes = scanner.fetch_live_fno_quotes(cid, tok, fno_ids)
        for opt in active_options:
            sec_id = opt.get("security_id")
            if str(sec_id) in live_fno_quotes:
                q = live_fno_quotes[str(sec_id)]
                if q.get("ltp") and q["ltp"] > 0:
                    opt["ltp"] = q["ltp"]

    print_status_table(active_stocks, active_options, [])

    digest_data = {
        "options": active_options,
        "resistance_stocks": res_stocks,
        "support_stocks": sup_stocks
    }
    logger.info("Broadcasting active OTM options watchlist to Telegram...")
    ok, msg = telegram_dispatcher.dispatch_watchlist(digest_data)
    if ok:
        logger.info(f"Broadcast successful! {msg}")
    else:
        logger.warning(f"Telegram dispatch failed: {msg}")
    return ok

def execute_force_entry(symbol: str, scanner, options_resolver, state_mgr, telegram_dispatcher, cid, tok):
    """Resolves top Gold candidate for specified symbol and dispatches immediate trade setup alert."""
    target_sym = symbol.strip().upper()
    logger.info(f"Executing force entry alert for #{target_sym}...")

    stocks_result = scanner.scan_universe()
    all_stocks = stocks_result.get("resistance_watchlist", []) + stocks_result.get("support_watchlist", [])
    target_stock = next((s for s in all_stocks if s.get("symbol", "").upper() == target_sym), None)

    if not target_stock:
        # Resolve scrip_id and lot_size from official universe
        universe_file = ROOT / "data" / "official_nse_fno_universe.json"
        scrip_id = 0
        lot_size = 1
        if universe_file.exists():
            try:
                with open(universe_file, "r", encoding="utf-8") as f:
                    u = json.load(f)
                    scrip_id = u.get("symbols", {}).get(target_sym, 0)
                    lot_size = u.get("lot_sizes", {}).get(target_sym, 1)
            except Exception:
                pass

        # Resolve authentic CMP from live feed or local SQLite daily candles database
        auth_cmp = None
        if cid and tok and scrip_id:
            try:
                lq = scanner.fetch_live_quotes(cid, tok, [scrip_id], force_refresh=True)
                if str(scrip_id) in lq:
                    auth_cmp = float(lq[str(scrip_id)].get("last_price", 0.0))
            except Exception:
                pass

        if not auth_cmp or auth_cmp <= 0:
            db_path = ROOT / "data" / "fno_daily_candles.sqlite3"
            if db_path.exists():
                try:
                    import sqlite3
                    con = sqlite3.connect(str(db_path))
                    cur = con.cursor()
                    row = cur.execute("""
                        SELECT c.close 
                        FROM candles c 
                        JOIN instruments i ON c.instrument_id = i.id 
                        WHERE (i.symbol = ? OR i.symbol = ?) AND c.timeframe = '1d'
                        ORDER BY c.timestamp DESC LIMIT 1
                    """, (target_sym, f"NSE:{target_sym}")).fetchone()
                    con.close()
                    if row and row[0] and float(row[0]) > 0:
                        auth_cmp = float(row[0])
                except Exception:
                    pass

        if not auth_cmp or auth_cmp <= 0:
            logger.error(f"Cannot resolve authentic CMP for #{target_sym} from live broker feed or local candles database. Aborting.")
            return False

        target_stock = {
            "symbol": target_sym,
            "scrip_id": scrip_id,
            "cmp": auth_cmp,
            "lot_size": lot_size
        }

    # Resolve options for this specific stock
    fake_watchlist = {
        "resistance_watchlist": [target_stock],
        "support_watchlist": []
    }
    resolved = options_resolver.resolve_options_for_stocks(fake_watchlist)
    candidate = resolved[0] if resolved else None

    if not candidate:
        logger.error(f"Could not resolve valid OTM option candidate for #{target_sym}.")
        return False

    entry_ltp = float(candidate.get("ltp", 50.0))
    payload = {
        "symbol": target_sym,
        "contract": candidate.get("contract", f"{target_sym} {candidate.get('strike')} {candidate.get('option_type')}"),
        "option_type": candidate.get("option_type", "CE"),
        "strike": candidate.get("strike", 0.0),
        "expiry": candidate.get("expiry", "MONTHLY"),
        "entry_price": entry_ltp,
        "stop_loss": round(entry_ltp * 0.75, 2),
        "target_1": round(entry_ltp * 1.40, 2),
        "target_2": round(entry_ltp * 1.70, 2),
        "chase_ceiling": round(entry_ltp * 1.07, 2),
        "lot_size": candidate.get("lot_size", target_stock.get("lot_size", 1)),
        "delta": float(candidate.get("delta", 0.35)),
        "gamma": float(candidate.get("gamma", 0.0025)),
        "dte": int(candidate.get("dte", 8)),
        "spot_price": float(target_stock.get("cmp", candidate.get("spot_cmp", 0.0))),
        "timestamp_ist": datetime.now(IST).strftime("%Y-%m-%d %I:%M:%S %p IST")
    }

    logger.info(f"Dispatching trade setup alert for {payload['contract']} to Telegram...")
    ok, msg = telegram_dispatcher.dispatch_alert(payload)
    if ok:
        logger.info(f"Force Entry successful! {msg}")
    else:
        logger.warning(f"Telegram dispatch failed: {msg}")
    return ok

def main():
    parser = argparse.ArgumentParser(description="Gamma_Blast_Options_strategy Headless Scanner")
    parser.add_argument("--dry-run", action="store_true", help="Execute single scanning cycle and exit")
    parser.add_argument("--broadcast-watchlist", action="store_true", help="Scan and broadcast 12-contract OTM options watchlist to Telegram")
    parser.add_argument("--force-entry", type=str, default=None, help="Force immediate entry alert for specified underlying symbol (e.g. --force-entry DRREDDY)")
    parser.add_argument("--interval", type=float, default=None, help="Polling interval in seconds")
    parser.add_argument("--max-iterations", type=int, default=None, help="Max iterations before exiting")
    args = parser.parse_args()

    load_env(override=True)
    print_banner()

    config_path = ROOT / "config" / "strategy_config.json"
    if not config_path.exists():
        logger.error(f"Configuration file not found: {config_path}")
        sys.exit(1)

    with open(config_path, "r", encoding="utf-8") as f:
        config = json.load(f)

    cid = os.environ.get("DHAN_CLIENT_ID", config.get("broker", {}).get("dhan_client_id", ""))
    tok = os.environ.get("DHAN_ACCESS_TOKEN", config.get("broker", {}).get("dhan_access_token", ""))

    # Initialize Modules
    state_mgr = PersistentStateManager()
    scanner = WatchlistScanner(config)
    options_resolver = OptionsResolver(config)
    microstructure_daemon = MicrostructureDaemon(config)
    telegram_dispatcher = TelegramDispatcher(config)

    # Handle Special CLI Actions
    if args.broadcast_watchlist:
        execute_broadcast_watchlist(scanner, options_resolver, state_mgr, telegram_dispatcher, cid, tok)
        sys.exit(0)

    if args.force_entry:
        execute_force_entry(args.force_entry, scanner, options_resolver, state_mgr, telegram_dispatcher, cid, tok)
        sys.exit(0)

    scan_interval = args.interval or config.get("market_scanner", {}).get("scan_interval_seconds", 3.5)
    iteration = 0

    logger.info("Strategy Modules Initialized Successfully.")
    logger.info(f"Scan Interval: {scan_interval}s | Dry Run: {args.dry_run}")

    try:
        while True:
            iteration += 1
            now_dt = datetime.now(IST)
            now_str = now_dt.strftime("%H:%M:%S")

            # 1. Execute Watchlist Proximity Scan (216 F&O instruments -> 3 Resistance CE + 3 Support PE)
            stocks_result = scanner.scan_universe()
            res_stocks = stocks_result.get("resistance_watchlist", [])
            sup_stocks = stocks_result.get("support_watchlist", [])

            # Persist and sync stocks
            if not args.dry_run:
                state_mgr.sync_scanned_stocks(res_stocks, sup_stocks, prune_unlisted=True)
                active_stocks = state_mgr.get_combined_stocks_watchlist()
            else:
                active_stocks = {"resistance_watchlist": res_stocks, "support_watchlist": sup_stocks}

            # 2. Resolve High-Convexity Options (3 Res * 2 CE = 6 CE, 3 Sup * 2 PE = 6 PE -> 12 Total)
            resolved_options = options_resolver.resolve_options_for_stocks(active_stocks)

            # Persist and sync options
            if not args.dry_run:
                state_mgr.sync_scanned_options(resolved_options, prune_unlisted=True)
                active_options = state_mgr.get_combined_options_watchlist()
            else:
                active_options = resolved_options

            # 3. Fetch Live FNO Quotes & Feed Ticks to Microstructure Daemon
            fno_ids = [int(o["security_id"]) for o in active_options if o.get("security_id")]
            live_fno_quotes = {}
            if fno_ids and cid and tok:
                live_fno_quotes = scanner.fetch_live_fno_quotes(cid, tok, fno_ids)

            new_alerts = []
            for opt in active_options:
                sec_id = opt.get("security_id")
                if not sec_id:
                    continue
                q = live_fno_quotes.get(str(sec_id), {})
                ltp = q.get("ltp") if (q.get("ltp") is not None and q.get("ltp") > 0) else float(opt.get("ltp", 0.0))
                oi = q.get("oi") if (q.get("oi") is not None and q.get("oi") > 0) else int(opt.get("oi", 0))
                volume = q.get("volume") if (q.get("volume") is not None and q.get("volume") > 0) else int(opt.get("volume", 0))
                bid = q.get("bid") if q.get("bid") is not None else float(opt.get("bid", 0.0))
                ask = q.get("ask") if q.get("ask") is not None else float(opt.get("ask", 0.0))

                opt["ltp"] = ltp
                opt["oi"] = oi
                opt["volume"] = volume
                opt["bid"] = bid
                opt["ask"] = ask

                microstructure_daemon.register_contract(opt)
                alert = microstructure_daemon.record_tick(
                    sec_id=sec_id,
                    ltp=ltp,
                    oi=oi,
                    volume=volume,
                    bid=bid,
                    ask=ask
                )
                if alert:
                    new_alerts.append(alert)
                    # Dispatch to Telegram if not dry run
                    if not args.dry_run:
                        telegram_dispatcher.dispatch_alert(alert)
                    else:
                        logger.info(f"[DRY-RUN] Microstructure alert triggered for {alert.get('contract')}, but Telegram dispatch is suppressed in dry-run mode.")

            # 4. Print ANSI console table
            print_status_table(active_stocks, active_options, microstructure_daemon.alerts_emitted)

            if args.dry_run or (args.max_iterations and iteration >= args.max_iterations):
                logger.info("Single-cycle / Dry-run completed successfully.")
                break

            time.sleep(scan_interval)

    except KeyboardInterrupt:
        if not args.dry_run:
            logger.info("Shutdown signal received. Saving final state...")
            state_mgr.save_state()
        print("\n[INFO] Gamma_Blast_Options_strategy Scanner halted cleanly.\n")

if __name__ == "__main__":
    main()
