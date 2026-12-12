#!/usr/bin/env python3
# free signals: https://194-242-56-10.sslip.io/m/gh
"""
========================================================================================
   OFFICIAL PUBLIC NSE EOD DATA REFRESH & DATABASE SYNCHRONIZER
   Strategy: Gamma_Blast_Options_strategy
   Author: Principal Quantitative Researcher & Lead Algorithmic Strategist
   Classification: Standalone Exchange Ingestion Tool (Zero Broker Login Required)
========================================================================================

Purpose:
Enables any trader or quantitative auditor to automatically fetch official, authoritative
EOD Bhavcopy archives directly from the National Stock Exchange of India (NSE) archive CDN
(nsearchives.nseindia.com) and update local SQLite databases:
- data/fno_daily_candles.sqlite3

Zero Broker Accounts, Zero API Tokens, Zero Paid Data Subscriptions Required.
100% Free, Public, Verifiable, Institutional Provenance.
========================================================================================
"""

import sys
import os
import io
import json
import sqlite3
import argparse
import zipfile
import urllib.request
from datetime import datetime, date, timedelta, timezone
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

DATA_DIR = ROOT / "data"
DB_PATH = DATA_DIR / "fno_daily_candles.sqlite3"
UNIVERSE_FILE = DATA_DIR / "official_nse_fno_universe.json"

NSE_ARCHIVE_HOSTS = ["nsearchives.nseindia.com", "archives.nseindia.com"]
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36",
    "Accept": "*/*",
    "Connection": "keep-alive"
}

def load_universe() -> set:
    if UNIVERSE_FILE.exists():
        try:
            with open(UNIVERSE_FILE, "r", encoding="utf-8") as f:
                d = json.load(f)
                return set(d.get("all_symbols", []))
        except Exception:
            pass
    return set()

def build_bhavcopy_url(target_date: date, host: str = "nsearchives.nseindia.com") -> str:
    """Generates official NSE UDiFF Cash Market Bhavcopy URL."""
    # Post July 8, 2024 UDiFF standard
    d_str = target_date.strftime("%Y%m%d")
    return f"https://{host}/content/cm/BhavCopy_NSE_CM_0_0_0_{d_str}_F_0000.csv.zip"

def download_bhavcopy(target_date: date) -> tuple[bool, str, bytes]:
    """Downloads official zipped Bhavcopy from NSE CDN."""
    for host in NSE_ARCHIVE_HOSTS:
        url = build_bhavcopy_url(target_date, host=host)
        req = urllib.request.Request(url, headers=HEADERS)
        try:
            with urllib.request.urlopen(req, timeout=12) as resp:
                if resp.status == 200:
                    return True, url, resp.read()
        except urllib.error.HTTPError as e:
            if e.code == 404:
                # Weekend or exchange holiday
                continue
        except Exception:
            pass
    return False, "", b""

def parse_bhavcopy_csv(zip_bytes: bytes, target_symbols: set) -> list[dict]:
    """Extracts and parses CSV records for target F&O symbols."""
    candles = []
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as z:
        csv_names = [n for n in z.namelist() if n.endswith(".csv")]
        if not csv_names:
            return candles
        with z.open(csv_names[0]) as f:
            lines = f.read().decode("utf-8", errors="replace").splitlines()

    if not lines:
        return candles

    headers = [h.strip() for h in lines[0].split(",")]
    header_map = {h: idx for idx, h in enumerate(headers)}

    sym_idx = header_map.get("TckrSymb")
    open_idx = header_map.get("OpnPric")
    high_idx = header_map.get("HghPric")
    low_idx = header_map.get("LwPric")
    close_idx = header_map.get("ClsPric")
    vol_idx = header_map.get("TtlTradgVol")
    dt_idx = header_map.get("TradDt")
    series_idx = header_map.get("SctySrs")

    if sym_idx is None or close_idx is None:
        return candles

    for line in lines[1:]:
        parts = [p.strip() for p in line.split(",")]
        if len(parts) <= max(sym_idx, close_idx, open_idx, high_idx, low_idx):
            continue

        sym = parts[sym_idx]
        series = parts[series_idx] if series_idx is not None and series_idx < len(parts) else "EQ"
        
        # Only process EQ series for our target universe
        if series not in ("EQ", ""):
            continue

        if target_symbols and sym not in target_symbols:
            continue

        try:
            o_val = float(parts[open_idx])
            h_val = float(parts[high_idx])
            l_val = float(parts[low_idx])
            c_val = float(parts[close_idx])
            v_val = float(parts[vol_idx]) if vol_idx is not None and vol_idx < len(parts) else 0.0
            dt_str = parts[dt_idx] if dt_idx is not None and dt_idx < len(parts) else ""
            
            candles.append({
                "symbol": sym,
                "date": dt_str,
                "open": o_val,
                "high": h_val,
                "low": l_val,
                "close": c_val,
                "volume": v_val
            })
        except (ValueError, TypeError):
            continue

    return candles

def insert_candles_to_sqlite(db_path: Path, candles: list[dict], target_date: date) -> int:
    """Inserts or updates daily candles into SQLite database."""
    if not db_path.exists():
        return 0

    conn = sqlite3.connect(str(db_path))
    cur = conn.cursor()

    # Get instrument ID mapping
    cur.execute("SELECT id, symbol FROM instruments")
    sym_to_id = {r[1]: r[0] for r in cur.fetchall()}

    ts_iso = f"{target_date.isoformat()}T15:30:00+05:30"
    inserted = 0

    for c in candles:
        sym = c["symbol"]
        i_id = sym_to_id.get(sym)
        if i_id is None:
            cur.execute("INSERT INTO instruments (symbol, exchange) VALUES (?, 'NSE')", (sym,))
            i_id = cur.lastrowid
            sym_to_id[sym] = i_id

        # Delete existing candle for same session to prevent duplicates
        cur.execute("""
            DELETE FROM candles 
            WHERE instrument_id = ? AND timeframe = '1d' AND SUBSTR(timestamp, 1, 10) = ?
        """, (i_id, target_date.isoformat()))

        # Insert fresh authoritative candle
        cur.execute("""
            INSERT INTO candles (instrument_id, timeframe, timestamp, open, high, low, close, volume, source, observed_at)
            VALUES (?, '1d', ?, ?, ?, ?, ?, ?, 'NSE_UDIFF_ARCHIVE', datetime('now'))
        """, (i_id, ts_iso, float(c["open"]), float(c["high"]), float(c["low"]), float(c["close"]), int(c["volume"])))
        inserted += 1

    conn.commit()
    conn.close()
    return inserted

def refresh_data(days_back: int = 5, specific_date: str = None, verify_only: bool = False, auto_compute_zones: bool = True):
    print("=" * 85)
    print("  OFFICIAL PUBLIC NSE EOD DATA REFRESH & SYNCHRONIZER")
    print("  Host: nsearchives.nseindia.com | Format: UDiFF Cash Market Bhavcopy")
    print("  Target Database: data/fno_daily_candles.sqlite3 (Zero Broker Login Required)")
    print("=" * 85)

    fno_universe = load_universe()
    print(f">> Loaded {len(fno_universe)} target F&O symbols from {UNIVERSE_FILE.name}.")

    dates_to_check = []
    if specific_date:
        dates_to_check = [date.fromisoformat(specific_date)]
    else:
        today = date.today()
        for i in range(days_back, -1, -1):
            d = today - timedelta(days=i)
            if d.weekday() < 5:  # Monday to Friday
                dates_to_check.append(d)

    print(f">> Checking {len(dates_to_check)} candidate trading sessions...")

    success_count = 0
    total_candles = 0

    for d in dates_to_check:
        print(f"\n[SESSION: {d.isoformat()}] Fetching official Bhavcopy from NSE CDN...")
        success, url, content = download_bhavcopy(d)
        if not success:
            print(f"  ℹ️ Archive not found for {d.isoformat()} (Exchange holiday / weekend / session not closed yet).")
            continue

        sz_kb = len(content) / 1024.0
        print(f"  ✅ Acquired: {url.split('/')[-1]} ({sz_kb:.1f} KB)")

        parsed = parse_bhavcopy_csv(content, fno_universe)
        print(f"  📊 Parsed {len(parsed)} F&O underlyings from official archive.")

        if verify_only:
            print("  ℹ️ Verification mode: Zero database writes performed.")
            success_count += 1
            total_candles += len(parsed)
            continue

        if DB_PATH.exists():
            count = insert_candles_to_sqlite(DB_PATH, parsed, d)
            print(f"  💾 Synced {count} candles into: {DB_PATH.name}")

        success_count += 1
        total_candles += len(parsed)

    print("\n" + "=" * 85)
    print(f"🎉 REFRESH COMPLETE: Processed {success_count} closed market sessions ({total_candles:,} candles).")
    print("=" * 85)

    if auto_compute_zones and not verify_only and success_count > 0:
        print("\n>> Automatically triggering Daily Premarket S&R Zone computation...")
        try:
            from core.daily_premarket_runner import PremarketRunner
            config_path = ROOT / "config" / "strategy_config.json"
            cfg = {}
            if config_path.exists():
                with open(config_path, "r", encoding="utf-8") as f:
                    cfg = json.load(f)
            runner = PremarketRunner(cfg)
            summary = runner.run_premarket_analysis()
            print(f"✅ S&R Zones successfully recomputed for {summary.get('processed_symbols', 0)} symbols.")
            print(f"   Saved to: data/daily_sr_zones.json")
        except Exception as e:
            print(f"⚠️ S&R Zone recomputation failed: {e}")

def main():
    parser = argparse.ArgumentParser(description="Official Public NSE EOD Data Synchronizer")
    parser.add_argument("--days", type=int, default=5, help="Number of days to look back (default: 5)")
    parser.add_argument("--date", type=str, help="Specific session date to refresh (YYYY-MM-DD)")
    parser.add_argument("--verify-only", action="store_true", help="Verify network and parsing without writing to database")
    parser.add_argument("--no-zones", action="store_true", help="Skip automatic S&R zone recomputation")
    args = parser.parse_args()

    refresh_data(
        days_back=args.days,
        specific_date=args.date,
        verify_only=args.verify_only,
        auto_compute_zones=not args.no_zones
    )

if __name__ == "__main__":
    main()
