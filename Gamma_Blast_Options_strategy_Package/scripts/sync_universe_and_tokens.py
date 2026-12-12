# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
"""
Gamma_Blast_Options_strategy - Scrip Master & Universe Auto-Synchronizer
Strategy: Gamma_Blast_Options_strategy

Pulls the official, live NSE & DhanHQ Scrip Master directly from DhanHQ's public CDN:
URL: https://images.dhan.co/api-data/api-scrip-master.csv (NO API KEY OR LOGIN REQUIRED)

Functions:
1. Discovers the active NSE F&O underlying universe and official lot sizes.
2. Updates data/official_nse_fno_universe.json.
3. Updates data/dhan_token_map_cache.json (Symbol -> Security ID mapping).
4. Detects and reports any newly added/removed F&O symbols or lot size revisions.
"""

import os
import sys
import csv
import json
import urllib.request
import io
from pathlib import Path
from datetime import datetime, timezone, timedelta

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

DATA_DIR = ROOT / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)

UNIVERSE_PATH = DATA_DIR / "official_nse_fno_universe.json"
TOKEN_MAP_PATH = DATA_DIR / "dhan_token_map_cache.json"

DHAN_SCRIP_MASTER_URL = "https://images.dhan.co/api-data/api-scrip-master.csv"
IST = timezone(timedelta(hours=5, minutes=30))

def sync_universe_and_tokens() -> dict:
    print("=" * 75)
    print("  Gamma_Blast_Options_strategy - Universe & Token Auto-Synchronizer")
    print(f"  Time: {datetime.now(IST).strftime('%Y-%m-%d %H:%M:%S IST')}")
    print(f"  Fetching Live Scrip Master from: {DHAN_SCRIP_MASTER_URL}")
    print("=" * 75)

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
    }
    req = urllib.request.Request(DHAN_SCRIP_MASTER_URL, headers=headers)

    try:
        with urllib.request.urlopen(req, timeout=35) as resp:
            content = resp.read().decode("utf-8", errors="ignore")
    except Exception as e:
        print(f"[ERROR] Failed to download scrip master from Dhan CDN: {e}")
        print("[FALLBACK] Existing universe and token map remain intact.")
        return {"status": "FAILED", "error": str(e)}

    reader = csv.DictReader(io.StringIO(content))

    equity_tokens = {}
    fno_symbols = set()
    fno_lots = {}

    for row in reader:
        exch = row.get("SEM_EXM_EXCH_ID", "").strip()
        inst = row.get("SEM_INSTRUMENT_NAME", "").strip()
        sym = row.get("SEM_TRADING_SYMBOL", "").strip()
        custom = row.get("SEM_CUSTOM_SYMBOL", "").strip()
        sec_id = row.get("SEM_SMST_SECURITY_ID", "").strip()
        lot = row.get("SEM_LOT_UNITS", "").strip()

        if exch == "NSE":
            if inst == "EQUITY":
                if sym and sec_id:
                    try:
                        equity_tokens[sym] = int(sec_id)
                    except ValueError:
                        pass
            elif inst in ("OPTSTK", "FUTSTK"):
                # Use custom symbol first word to preserve tickers like BAJAJ-AUTO, NAM-INDIA, M&M
                root_sym = custom.split()[0].strip() if custom else sym.split("-")[0].strip()
                # Exclude mock test tickers
                if root_sym and not root_sym.endswith("TEST") and not root_sym.startswith("0") and not root_sym.startswith("1"):
                    fno_symbols.add(root_sym)
                    if lot and root_sym not in fno_lots:
                        try:
                            fno_lots[root_sym] = int(float(lot))
                        except Exception:
                            pass

    # Cross reference: F&O underlyings that exist in equity tokens
    valid_fno_symbols = sorted(list(fno_symbols.intersection(set(equity_tokens.keys()))))

    if not valid_fno_symbols:
        print("[ERROR] No overlapping NSE equity and F&O symbols discovered in scrip master.")
        return {"status": "FAILED", "error": "Zero matching symbols"}

    # Load previous universe to check for deltas
    old_symbols = set()
    if UNIVERSE_PATH.exists():
        try:
            with open(UNIVERSE_PATH, "r", encoding="utf-8") as f:
                old_symbols = set(json.load(f).get("all_symbols", []))
        except Exception:
            pass

    added = sorted(list(set(valid_fno_symbols) - old_symbols))
    removed = sorted(list(old_symbols - set(valid_fno_symbols)))

    # 1. Update official_nse_fno_universe.json
    universe_data = {
        "metadata": {
            "strategy": "Gamma_Blast_Options_strategy",
            "source": "DhanHQ / NSE Scrip Master CDN",
            "last_synced_ist": datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S IST"),
            "total_universe": len(valid_fno_symbols)
        },
        "all_symbols": valid_fno_symbols,
        "lot_sizes": {s: fno_lots.get(s, 1) for s in valid_fno_symbols}
    }
    with open(UNIVERSE_PATH, "w", encoding="utf-8") as f:
        json.dump(universe_data, f, indent=2)

    # 2. Update dhan_token_map_cache.json
    token_map = {s: equity_tokens[s] for s in valid_fno_symbols if s in equity_tokens}
    with open(TOKEN_MAP_PATH, "w", encoding="utf-8") as f:
        json.dump(token_map, f, indent=2)

    print(f"[SUCCESS] Scrip Master Synchronized Successfully!")
    print(f"  |-- Total Active F&O Underlyings: {len(valid_fno_symbols)}")
    print(f"  |-- Token Map Cached:             {len(token_map)} instruments")
    if added:
        print(f"  |-- Newly Added Symbols:          {added}")
    if removed:
        print(f"  |-- Removed Symbols:              {removed}")
    print("=" * 75)

    return {
        "status": "SUCCESS",
        "total_symbols": len(valid_fno_symbols),
        "added": added,
        "removed": removed
    }

if __name__ == "__main__":
    sync_universe_and_tokens()
