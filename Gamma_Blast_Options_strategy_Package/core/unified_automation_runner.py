# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
"""
Gamma Blast Options Strategy - Unified Automation Runner & 24/7 Clock Engine
[GAMMA_BLAST_CLIENT_DISTRIBUTION_v2.0]

Single Automation Runner performing both Pre-Market (09:00 AM) and Live Market (09:15 AM - 03:30 PM) jobs.
Runs continuously 24/7 in headless background mode:
- 09:00 AM IST: Executes Premarket S&D Engine, computes ATR/Pivots/50-EMA, builds approaching radar.
- 09:15 AM IST: Transitions seamlessly into live market scanning (3.5s loop), feeds 5m microstructure daemon, evaluates Greeks.
- 03:30 PM IST: Persists end-of-day state, saves daily journal, transitions to low-power standby until 09:00 AM next trading day.
- Weekends & NSE Holidays: Stays in standby sleep, automatically waking up on next trading morning.
- Hosts Streamlined 4-Tab Client Dashboard on http://127.0.0.1:8910.
"""

import os
import sys
import json
import time
import asyncio
import logging
from pathlib import Path
from datetime import datetime, timezone, timedelta
from typing import Dict, List, Any, Optional

import requests
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, Response
from fastapi.middleware.cors import CORSMiddleware
import uvicorn
from dotenv import load_dotenv

# Ensure root package is in sys.path
PACKAGE_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PACKAGE_ROOT))

# Setup logging
LOGS_DIR = PACKAGE_ROOT / "logs"
LOGS_DIR.mkdir(parents=True, exist_ok=True)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler(LOGS_DIR / "gamma_blast_daemon.log", encoding="utf-8")
    ]
)
logger = logging.getLogger("unified_runner")

# Force load .env
load_dotenv(PACKAGE_ROOT / ".env", override=True)

from core.daily_premarket_runner import compute_daily_sr_all_stocks, load_fno_universe
from core.watchlist_scanner import WatchlistScanner
from core.options_resolver import DhanOptionsResolver
from core.microstructure_daemon import MicrostructureDaemon
from core.persistent_state_manager import PersistentStateManager
from core.telegram_dispatcher import TelegramDispatcher
from core.adapters.router_factory import get_broker_router

IST = timezone(timedelta(hours=5, minutes=30))
TEMPLATES_DIR = PACKAGE_ROOT / "core" / "templates"
DATA_DIR = PACKAGE_ROOT / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)

# 2026 NSE Trading Holidays (Month, Day)
NSE_HOLIDAYS_2026 = {
    (1, 26),  # Republic Day
    (3, 10),  # Maha Shivratri
    (3, 25),  # Holi
    (4, 2),   # Good Friday
    (4, 14),  # Dr. Baba Saheb Ambedkar Jayanti
    (5, 1),   # Maharashtra Day
    (8, 15),  # Independence Day
    (9, 16),  # Eid-e-Milad
    (10, 2),  # Mahatma Gandhi Jayanti
    (10, 20), # Dussehra
    (11, 8),  # Diwali Laxmi Pujan
    (11, 10), # Diwali Balipratipada
    (11, 24), # Gurunanak Jayanti
    (12, 25), # Christmas
}

# FastAPI App
app = FastAPI(
    title="Gamma Blast Options Terminal [Client Edition]",
    description="Unified Automation Engine on Port 8910",
    version="2.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Global Runner State
runner_state: Dict[str, Any] = {
    "version": "CLIENT_EDITION_v2.0",
    "status": "INITIALIZING",
    "market_session": "STANDBY",
    "data_provider": os.getenv("DATA_PROVIDER", "nse").upper(),
    "telegram_alerts_enabled": os.getenv("TELEGRAM_ALERTS_ENABLED", "false").lower() == "true",
    "telegram_chat_id": os.getenv("TELEGRAM_CHAT_ID", ""),
    "telegram_topic_id": os.getenv("TELEGRAM_TOPIC_ID", "8"),
    "last_scan_time": 0.0,
    "last_scan_time_ist": "--:--:-- IST",
    "universe_count": 215,
    "resistance_stocks": [],
    "support_stocks": [],
    "approaching_radar": [],
    "options_watchlist": [],
    "active_alerts": [],
    "heatmap_stocks": [],
    "today_premarket_completed": False,
    "last_premarket_date": ""
}

# Initialize Core Services
broker_router = get_broker_router()
scanner = WatchlistScanner()
resolver = DhanOptionsResolver()
micro_daemon = MicrostructureDaemon()
state_mgr = PersistentStateManager()
telegram_dispatcher = TelegramDispatcher()

def is_trading_day(dt: datetime) -> bool:
    """Checks if the given IST datetime is a weekday and not an NSE holiday."""
    if dt.weekday() >= 5:  # 5 = Saturday, 6 = Sunday
        return False
    if (dt.month, dt.day) in NSE_HOLIDAYS_2026:
        return False
    return True

def get_current_session(dt: datetime) -> str:
    """Determines market session based on IST clock."""
    if not is_trading_day(dt):
        return "WEEKEND_OR_HOLIDAY_STANDBY"
    
    t = dt.hour * 60 + dt.minute
    if t < 9 * 60:
        return "EARLY_MORNING_STANDBY"
    elif 9 * 60 <= t < 9 * 60 + 15:
        return "PRE_MARKET"
    elif 9 * 60 + 15 <= t < 15 * 60 + 30:
        return "LIVE_MARKET"
    else:
        return "POST_MARKET_STANDBY"

def run_premarket_job(force: bool = False):
    """Executes the daily 09:00 AM S&R zone calculation across all F&O underlyings."""
    now_ist = datetime.now(IST)
    date_str = now_ist.strftime("%Y-%m-%d")
    
    if runner_state["today_premarket_completed"] and runner_state["last_premarket_date"] == date_str and not force:
        logger.info(f"[PRE_MARKET] Zones already calculated for today {date_str}.")
        return

    logger.info(f"[PRE_MARKET] Starting premarket analysis for date {date_str}...")
    runner_state["status"] = "RUNNING_PREMARKET_CALCULATIONS"
    
    try:
        zones = compute_daily_sr_all_stocks(as_of_date=date_str)
        runner_state["today_premarket_completed"] = True
        runner_state["last_premarket_date"] = date_str
        runner_state["status"] = "PREMARKET_COMPLETED"
        logger.info(f"[PRE_MARKET] Completed! Evaluated {len(zones.get('zones', {}))} stock zones.")
    except Exception as e:
        logger.error(f"[PRE_MARKET] Error during premarket calculations: {e}")
        runner_state["status"] = f"PREMARKET_ERROR: {e}"

def run_live_market_iteration():
    """Executes a single 3.5s real-time scan iteration across the universe."""
    now_ist = datetime.now(IST)
    now_ts = time.time()
    date_str = now_ist.strftime("%Y-%m-%d")

    runner_state["last_scan_time"] = now_ts
    runner_state["last_scan_time_ist"] = now_ist.strftime("%H:%M:%S IST")

    try:
        # 1. Fetch live quotes via active broker adapter or NSE Direct
        quotes = broker_router.get_all_fno_quotes() if hasattr(broker_router, "get_all_fno_quotes") else {}
        if not quotes:
            # Fallback to local watchlist scanner quote cache
            quotes = scanner.quotes_cache

        # 2. Evaluate proximity & 50-EMA Macro Trend Gate
        scan_results = scanner.evaluate_market_proximity(quotes)
        res_pool = scan_results.get("resistance_pool", [])
        sup_pool = scan_results.get("support_pool", [])
        approaching = scan_results.get("approaching_radar", [])

        runner_state["resistance_stocks"] = res_pool[:10]
        runner_state["support_stocks"] = sup_pool[:10]
        runner_state["approaching_radar"] = approaching[:20]

        # 3. Resolve Top Options (Gold & Silver contracts for Top Stocks)
        active_options = []
        for stock in (res_pool[:5] + sup_pool[:5]):
            sym = stock.get("symbol")
            cmp_val = stock.get("cmp", 0.0)
            if not sym or cmp_val <= 0:
                continue
            is_ce = stock in res_pool[:5]
            opt_type = "CE" if is_ce else "PE"
            resolved = resolver.resolve_options_for_underlying(sym, cmp_val, opt_type)
            for opt in resolved:
                opt["spot_cmp"] = cmp_val
                active_options.append(opt)

        runner_state["options_watchlist"] = active_options

        # 4. Feed 5m Microstructure Daemon & Check for Breakout Triggers
        for opt in active_options:
            sym = opt.get("symbol")
            strike = opt.get("strike")
            opt_type = opt.get("option_type")
            ltp = opt.get("ltp", 0.0)
            vol = opt.get("volume", 0)
            if not sym or ltp <= 0:
                continue

            contract_id = f"{sym}_{strike}_{opt_type}"
            trigger = micro_daemon.update_option_quote(contract_id, ltp, vol, now_ts)
            if trigger and trigger.get("status") == "CONFIRMED_BREAKOUT":
                # Microstructure Phase 3 completed!
                alert_item = {
                    "time": now_ist.strftime("%H:%M:%S"),
                    "symbol": sym,
                    "strike": strike,
                    "option_type": opt_type,
                    "entry_price": ltp,
                    "stop_loss": round(ltp * 0.75, 2),
                    "target_1": round(ltp * 1.50, 2),
                    "target_2": round(ltp * 1.875, 2),
                    "lot_size": opt.get("lot_size", 1),
                    "phase": "Phase 3 Lift Confirmed"
                }
                # Check for duplicate
                if not any(a["symbol"] == sym and a["strike"] == strike and a["option_type"] == opt_type for a in runner_state["active_alerts"]):
                    runner_state["active_alerts"].append(alert_item)
                    logger.info(f"[TRIGGER] New Gamma Blast Trigger: {alert_item}")
                    if runner_state["telegram_alerts_enabled"]:
                        telegram_dispatcher.dispatch_trigger_alert(alert_item)

        # 5. Populate Structural Heatmap data
        all_symbols, _ = load_fno_universe()
        heatmap = []
        for s in all_symbols[:120]:
            q = quotes.get(s, {})
            c = q.get("ltp", 0.0)
            res_match = next((x for x in res_pool if x.get("symbol") == s), None)
            sup_match = next((x for x in sup_pool if x.get("symbol") == s), None)
            near_res = res_match is not None
            near_sup = sup_match is not None
            dist = res_match.get("dist_pct") if res_match else (sup_match.get("dist_pct") if sup_match else 0.0)
            heatmap.append({
                "symbol": s,
                "cmp": c,
                "near_resistance": near_res,
                "near_support": near_sup,
                "dist_pct": dist
            })
        runner_state["heatmap_stocks"] = heatmap
        runner_state["status"] = "LIVE_SCANNING"

    except Exception as e:
        logger.error(f"[LIVE_SCAN] Iteration error: {e}")
        runner_state["status"] = f"SCAN_ERROR: {e}"

async def autonomous_clock_loop():
    """
    Autonomous 24/7 background scheduler loop.
    Controls transitions across Pre-market (09:00 AM), Live Market (09:15 AM - 03:30 PM),
    and Standby sleep overnight & weekends.
    """
    logger.info("[CLOCK_ENGINE] Starting 24/7 Autonomous Clock Engine...")
    
    # Check if premarket zones exist on startup
    sr_file = DATA_DIR / "daily_sr_zones.json"
    if not sr_file.exists():
        logger.info("[STARTUP] Daily S&R zones file not found. Running initial premarket setup...")
        await asyncio.to_thread(run_premarket_job, force=True)

    # Initial baseline scan pass: populates dashboard watchlists immediately on launch
    logger.info("[STARTUP] Running initial baseline scan pass to populate dashboard watchlists...")
    try:
        await asyncio.to_thread(run_live_market_iteration)
        logger.info("[STARTUP] Initial baseline scan pass complete! Watchlists ready.")
    except Exception as e:
        logger.warning(f"[STARTUP] Initial scan pass warning: {e}")

    while True:
        try:
            now_ist = datetime.now(IST)
            session = get_current_session(now_ist)
            runner_state["market_session"] = session

            if session == "PRE_MARKET":
                # 09:00 AM - 09:15 AM IST
                if not runner_state["today_premarket_completed"]:
                    logger.info("[CLOCK_ENGINE] 09:00 AM IST detected: Executing Premarket Job...")
                    await asyncio.to_thread(run_premarket_job)
                await asyncio.sleep(5)

            elif session == "LIVE_MARKET":
                # 09:15 AM - 03:30 PM IST
                date_str = now_ist.strftime("%Y-%m-%d")
                if runner_state["last_premarket_date"] != date_str:
                    logger.info("[CLOCK_ENGINE] Market is open but premarket data missing. Running catchup...")
                    await asyncio.to_thread(run_premarket_job, force=True)

                await asyncio.to_thread(run_live_market_iteration)
                await asyncio.sleep(3.5)

            elif session == "POST_MARKET_STANDBY":
                # 03:30 PM onwards
                if runner_state["status"] != "POST_MARKET_SLEEP":
                    logger.info("[CLOCK_ENGINE] Market Closed at 03:30 PM IST. Persisting session state...")
                    state_mgr.persist_daily_session(runner_state)
                    runner_state["status"] = "POST_MARKET_SLEEP"
                    # Reset today's premarket flag at midnight
                
                # Low-power standby: sleep 60 seconds
                await asyncio.sleep(60)
                # If date changed (past midnight), reset premarket flag
                if now_ist.strftime("%Y-%m-%d") != runner_state["last_premarket_date"]:
                    runner_state["today_premarket_completed"] = False

            elif session == "EARLY_MORNING_STANDBY":
                # Between 00:00 and 09:00 AM on a trading day
                runner_state["status"] = "WAITING_FOR_0900_PREMARKET"
                await asyncio.sleep(30)

            elif session == "WEEKEND_OR_HOLIDAY_STANDBY":
                # Saturday, Sunday or holiday
                runner_state["status"] = "WEEKEND_OR_HOLIDAY_SLEEP"
                await asyncio.sleep(120)

        except Exception as e:
            logger.error(f"[CLOCK_ENGINE] Loop exception: {e}")
            await asyncio.sleep(10)

# ==========================================
# FASTAPI HTTP ENDPOINTS FOR CLIENT UI
# ==========================================

@app.on_event("startup")
async def startup_event():
    """Launches the autonomous clock engine in the background when FastAPI starts."""
    asyncio.create_task(autonomous_clock_loop())
    logger.info("[SERVER] FastAPI listening on http://127.0.0.1:8910 (Tabs 1-4 active).")

@app.get("/", response_class=HTMLResponse)
async def serve_dashboard():
    """Serves the streamlined 4-tab client dashboard."""
    template_file = TEMPLATES_DIR / "client_dashboard.html"
    if not template_file.exists():
        return HTMLResponse("<h2>Error: client_dashboard.html template missing.</h2>", status_code=500)
    with open(template_file, "r", encoding="utf-8") as f:
        html = f.read()
    return HTMLResponse(content=html)

@app.get("/api/state")
async def get_state():
    """Returns current state snapshot for Tab 1, 2, 3, 4 rendering."""
    return JSONResponse(content=runner_state)

@app.post("/api/toggle-telegram")
async def toggle_telegram():
    """Toggles Telegram alert dispatching (Stop/Resume)."""
    runner_state["telegram_alerts_enabled"] = not runner_state["telegram_alerts_enabled"]
    state_str = "ACTIVE (LIVE)" if runner_state["telegram_alerts_enabled"] else "STOPPED (MUTED)"
    logger.info(f"[TELEGRAM] Alerts toggled: {state_str}")
    return JSONResponse({
        "telegram_alerts_enabled": runner_state["telegram_alerts_enabled"],
        "status": state_str
    })

@app.post("/api/force-alert")
async def force_alert(symbol: str = "FEDERALBNK"):
    """Manually dispatches an alert (strictly without BUY/SELL keywords)."""
    sym = symbol.strip().upper()
    alert_item = {
        "time": datetime.now(IST).strftime("%H:%M:%S"),
        "symbol": sym,
        "strike": 330,
        "option_type": "PE",
        "entry_price": 9.45,
        "stop_loss": 7.10,
        "target_1": 14.15,
        "target_2": 17.70,
        "lot_size": 2500,
        "phase": "Manual Dispatch Test"
    }
    runner_state["active_alerts"].append(alert_item)
    if runner_state["telegram_alerts_enabled"]:
        telegram_dispatcher.dispatch_trigger_alert(alert_item)
        msg = f"Alert for {sym} dispatched to Telegram."
    else:
        msg = f"Alert for {sym} added to Tab 3 (Telegram is currently MUTED)."
    return JSONResponse({"status": "SUCCESS", "message": msg, "alert": alert_item})

@app.get("/api/export-stocks-csv")
async def export_stocks_csv():
    """Exports Tab 1 stock watchlists as CSV."""
    import io
    import csv
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["Symbol", "Watchlist_Type", "CMP", "Zone_Bottom", "Zone_Top", "Dist_Pct", "Composite_Score"])
    for s in runner_state.get("resistance_stocks", []):
        writer.writerow([s.get("symbol"), "RESISTANCE", s.get("cmp"), s.get("zone_bottom"), s.get("zone_top"), s.get("dist_pct"), s.get("composite_score")])
    for s in runner_state.get("support_stocks", []):
        writer.writerow([s.get("symbol"), "SUPPORT", s.get("cmp"), s.get("zone_bottom"), s.get("zone_top"), s.get("dist_pct"), s.get("composite_score")])
    return Response(
        content=output.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=gamma_blast_stocks.csv"}
    )

@app.get("/api/export-options-csv")
async def export_options_csv():
    """Exports Tab 2 options watchlist as CSV."""
    import io
    import csv
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["Symbol", "Strike", "Option_Type", "LTP", "Spot_CMP", "Delta", "Gamma", "Spread_Pct", "Lot_Size", "Tier"])
    for o in runner_state.get("options_watchlist", []):
        writer.writerow([o.get("symbol"), o.get("strike"), o.get("option_type"), o.get("ltp"), o.get("spot_cmp"), o.get("delta"), o.get("gamma"), o.get("spread_pct"), o.get("lot_size"), o.get("tier")])
    return Response(
        content=output.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=gamma_blast_options.csv"}
    )

@app.get("/api/broker-settings")
async def get_broker_settings():
    """Returns active broker provider status, authentication state, and supported integrations."""
    feed_stat = broker_router.get_feed_status() if hasattr(broker_router, "get_feed_status") else {}
    return JSONResponse({
        "active_provider": broker_router.broker_name,
        "is_authenticated": broker_router.is_authenticated,
        "feed_source": feed_stat.get("feed_source", "NSE_DIRECT"),
        "feed_status": feed_stat.get("status", "STANDBY"),
        "supported_brokers": [
            "NSE_DIRECT", "DHAN", "ZERODHA", "ANGEL_ONE", "UPSTOX",
            "FYERS", "KOTAK_NEO", "FLATTRADE", "PROFITMART", "SHAREKHAN"
        ]
    })

@app.post("/api/broker-settings")
async def update_broker_settings(request: Request):
    """Dynamically updates active broker configuration and switches provider without restart."""
    global broker_router
    body = await request.json()
    provider = body.get("provider", "").strip().lower()
    if not provider:
        return JSONResponse({"status": "ERROR", "message": "Missing 'provider' field."}, status_code=400)

    from core.adapters.router_factory import get_broker_router
    config = {
        "client_id": body.get("client_id", ""),
        "access_token": body.get("access_token", ""),
        "api_key": body.get("api_key", ""),
        "api_secret": body.get("api_secret", "")
    }

    try:
        new_router = get_broker_router(provider, config)
        broker_router = new_router
        feed_stat = broker_router.get_feed_status()
        prov_label = f"{broker_router.broker_name}{' (LIVE)' if broker_router.is_authenticated else ' (NSE DIRECT FALLBACK)'}"
        runner_state["data_provider"] = prov_label
        logger.info(f"[SETTINGS] Broker switched to {prov_label}")
        return JSONResponse({
            "status": "SUCCESS",
            "message": f"Data provider switched to {prov_label}",
            "feed_status": feed_stat
        })
    except Exception as e:
        logger.error(f"[SETTINGS] Failed switching broker: {e}")
        return JSONResponse({"status": "ERROR", "message": str(e)}, status_code=500)

if __name__ == "__main__":
    port = int(os.getenv("DASHBOARD_PORT", "8910"))
    logger.info(f"Starting Gamma Blast Unified Automation Server on 127.0.0.1:{port}...")
    uvicorn.run("core.unified_automation_runner:app", host="127.0.0.1", port=port, log_level="warning")
