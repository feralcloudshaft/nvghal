# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
"""
Daily Premarket S&D Engine (09:00 AM Runner)
Executes Step 1 of the Gamma Blast Options Strategy:
Identifies and marks separate lists for SUPPORT and RESISTANCE of ALL F&O stocks
at 09:00 AM using completed Daily Candles up to t-1.
"""

import os
import sys
import json
import time
import sqlite3
import numpy as np
import pandas as pd
from pathlib import Path
from datetime import datetime, timezone, timedelta
from typing import Dict, List, Tuple, Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
DATA_DIR = ROOT / "data" / "gamma_blast"
DATA_DIR.mkdir(parents=True, exist_ok=True)

UNIVERSE_PATH = ROOT / "data" / "fno" / "official_nse_fno_universe.json"
CANDLES_DB = ROOT / "data" / "fno" / "derived-underlying-history.sqlite3"
OUTPUT_PATH = DATA_DIR / "daily_sr_zones.json"

from src.gamma_blast.core_pinescript_engine import VolatilitySupplyDemandEngine

IST = timezone(timedelta(hours=5, minutes=30))

def load_fno_universe() -> Tuple[List[str], Dict[str, int]]:
    """Loads official 216 F&O underlying symbols and lot sizes."""
    if not UNIVERSE_PATH.exists():
        raise FileNotFoundError(f"Universe file missing: {UNIVERSE_PATH}")
    with open(UNIVERSE_PATH, "r", encoding="utf-8") as f:
        meta = json.load(f)
    symbols = meta.get("all_symbols", [])
    lots = meta.get("lot_sizes", {})
    return symbols, lots

def compute_daily_sr_all_stocks(
    as_of_date: str = None,
    pivot_len: int = 10,
    zone_depth: float = 2.5,
    guard_mult: float = 2.0
) -> Dict[str, Any]:
    """
    Computes Pine Script v6 Volatility Supply and Demand zones for all F&O stocks.
    Strictly uses daily candles strictly prior to as_of_date (or all completed history).
    """
    start_t = time.time()
    symbols, lot_sizes = load_fno_universe()

    conn = sqlite3.connect(str(CANDLES_DB))
    # Map symbols to instrument_id
    cur = conn.cursor()
    cur.execute("SELECT id, symbol FROM instruments")
    symbol_to_id = {row[1].strip().upper(): row[0] for row in cur.fetchall()}

    engine = VolatilitySupplyDemandEngine(
        pivot_len=pivot_len,
        zone_depth=zone_depth,
        guard_mult=guard_mult,
        zone_memory=20,
        use_wick=False
    )

    resistance_directory: Dict[str, Any] = {}
    support_directory: Dict[str, Any] = {}
    summary_stats = {
        "total_universe": len(symbols),
        "processed_stocks": 0,
        "stocks_with_resistance": 0,
        "stocks_with_support": 0,
        "as_of_session": as_of_date or datetime.now(IST).strftime("%Y-%m-%d"),
        "generation_time_ist": datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S IST")
    }

    print(f"[{datetime.now(IST).strftime('%H:%M:%S')}] Step 1 S&D Engine started for {len(symbols)} F&O underlyings...")

    for sym in symbols:
        inst_id = symbol_to_id.get(sym)
        if not inst_id:
            continue

        query = "SELECT timestamp, open, high, low, close FROM candles WHERE instrument_id = ? AND timeframe = '1d'"
        params = [inst_id]
        if as_of_date:
            query += " AND timestamp < ?"
            params.append(as_of_date)
        query += " ORDER BY timestamp ASC"

        cur.execute(query, params)
        rows = cur.fetchall()
        if len(rows) < (pivot_len * 2 + 1):
            continue

        df = pd.DataFrame(rows, columns=['timestamp', 'open', 'high', 'low', 'close'])
        df['open'] = df['open'].astype(float)
        df['high'] = df['high'].astype(float)
        df['low'] = df['low'].astype(float)
        df['close'] = df['close'].astype(float)

        sell_zones, buy_zones, struct_info = engine.compute_zones_and_structure(df)
        last_close = float(df['close'].iloc[-1])
        last_date = str(df['timestamp'].iloc[-1])

        # ATR(50) calculation
        highs = df['high'].to_numpy(dtype=float)
        lows = df['low'].to_numpy(dtype=float)
        closes = df['close'].to_numpy(dtype=float)
        atr_arr = engine.calculate_atr_wilder(highs, lows, closes, 50)
        curr_atr = float(atr_arr[-1]) if not np.isnan(atr_arr[-1]) else float(np.median(highs[-10:] - lows[-10:]))
        zone_buffer = curr_atr * zone_depth / 10.0

        # Dual S&R: Detect tight 10-day consolidation ceilings & floors (captures consolidations like INDIGO 5000)
        lookback_bars = min(len(highs), 10)
        cons_high = float(np.max(highs[-lookback_bars:]))
        cons_low = float(np.min(lows[-lookback_bars:]))

        all_res_candidates = list(sell_zones)
        if cons_high >= last_close:
            if not any(abs(z['top'] - cons_high) <= (0.4 * curr_atr) for z in sell_zones):
                ceil_zone = {
                    'side': 'SELL',
                    'top': round(cons_high, 2),
                    'bottom': round(cons_high - zone_buffer, 2),
                    'mid': round(cons_high - zone_buffer / 2.0, 2),
                    'buffer': round(zone_buffer, 2),
                    'anchor_bar': len(highs) - 1,
                    'confirm_bar': len(highs) - 1,
                    'date': last_date,
                    'is_live': True,
                    'type': 'CONSOLIDATION_CEILING'
                }
                all_res_candidates.append(ceil_zone)

        all_sup_candidates = list(buy_zones)
        if cons_low <= last_close:
            if not any(abs(z['bottom'] - cons_low) <= (0.4 * curr_atr) for z in buy_zones):
                floor_zone = {
                    'side': 'BUY',
                    'top': round(cons_low + zone_buffer, 2),
                    'bottom': round(cons_low, 2),
                    'mid': round(cons_low + zone_buffer / 2.0, 2),
                    'buffer': round(zone_buffer, 2),
                    'anchor_bar': len(lows) - 1,
                    'confirm_bar': len(lows) - 1,
                    'date': last_date,
                    'is_live': True,
                    'type': 'CONSOLIDATION_FLOOR'
                }
                all_sup_candidates.append(floor_zone)

        overhead_resistance = [z for z in all_res_candidates if z['top'] >= last_close]
        overhead_resistance.sort(key=lambda z: z['bottom'])

        underlying_support = [z for z in all_sup_candidates if z['bottom'] <= last_close]
        underlying_support.sort(key=lambda z: z['top'], reverse=True)

        lot = lot_sizes.get(sym, 1)

        resistance_entry = {
            "symbol": sym,
            "lot_size": lot,
            "reference_close": last_close,
            "reference_date": last_date,
            "atr50": curr_atr,
            "market_structure_phase": struct_info.get("phase_label", "NEUTRAL"),
            "market_structure_info": struct_info,
            "nearest_resistance": overhead_resistance[0] if overhead_resistance else (all_res_candidates[0] if all_res_candidates else None),
            "all_resistance_zones": all_res_candidates
        }

        support_entry = {
            "symbol": sym,
            "lot_size": lot,
            "reference_close": last_close,
            "reference_date": last_date,
            "atr50": curr_atr,
            "market_structure_phase": struct_info.get("phase_label", "NEUTRAL"),
            "market_structure_info": struct_info,
            "nearest_support": underlying_support[0] if underlying_support else (all_sup_candidates[0] if all_sup_candidates else None),
            "all_support_zones": all_sup_candidates
        }

        resistance_directory[sym] = resistance_entry
        support_directory[sym] = support_entry

        summary_stats["processed_stocks"] += 1
        if sell_zones:
            summary_stats["stocks_with_resistance"] += 1
        if buy_zones:
            summary_stats["stocks_with_support"] += 1

    conn.close()

    result = {
        "metadata": summary_stats,
        "resistance_directory": resistance_directory,
        "support_directory": support_directory,
        "elapsed_seconds": round(time.time() - start_t, 2)
    }

    # Save to disk
    with open(OUTPUT_PATH, "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2)

    print(f"[{datetime.now(IST).strftime('%H:%M:%S')}] Step 1 Complete: S&D zones generated for {summary_stats['processed_stocks']} stocks in {result['elapsed_seconds']}s")
    print(f"  |-- Saved to: {OUTPUT_PATH}")
    print(f"  |-- Stocks with Resistance: {summary_stats['stocks_with_resistance']}")
    print(f"  +-- Stocks with Support:    {summary_stats['stocks_with_support']}")

    return result

if __name__ == "__main__":
    compute_daily_sr_all_stocks()
