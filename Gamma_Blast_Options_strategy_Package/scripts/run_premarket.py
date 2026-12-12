"""
Gamma_Blast_Options_strategy - Premarket S&R Zone Discovery
Executes premarket technical zone analysis for the NSE F&O universe.
Identifies Supply & Demand Staircase zones, Wilder ATR(50), and 50 EMA Macro Trend alignment.
Output saved to data/daily_sr_zones.json for live scanning.
"""

import os
import sys
import json
import logging
from pathlib import Path
from datetime import datetime, timezone, timedelta

# Add parent directory to python path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.daily_premarket_runner import PremarketRunner

IST = timezone(timedelta(hours=5, minutes=30))

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S"
)
logger = logging.getLogger("PremarketRunner")

def main():
    print("=" * 70)
    print("  Gamma_Blast_Options_strategy - Daily Premarket S&R Runner")
    print(f"  Time: {datetime.now(IST).strftime('%Y-%m-%d %H:%M:%S IST')}")
    print("=" * 70)

    config_path = ROOT / "config" / "strategy_config.json"
    if not config_path.exists():
        logger.error(f"Config file not found at {config_path}")
        sys.exit(1)

    with open(config_path, "r", encoding="utf-8") as f:
        config = json.load(f)

    logger.info("Initializing Premarket S&R Engine...")
    runner = PremarketRunner(config)

    logger.info("Executing S&R Zone computation across NSE F&O Universe...")
    summary = runner.run_premarket_analysis()

    logger.info(f"Analysis Complete! Processed: {summary.get('processed_symbols', 0)} symbols.")
    logger.info(f"Active Resistance Zones: {summary.get('resistance_zones_count', 0)}")
    logger.info(f"Active Support Zones: {summary.get('support_zones_count', 0)}")
    logger.info(f"Zones saved to: {ROOT / 'data' / 'daily_sr_zones.json'}")
    print("=" * 70)
    print("  Premarket routine complete. Ready for live scanning at 09:15 AM IST.")
    print("=" * 70)

if __name__ == "__main__":
    main()
