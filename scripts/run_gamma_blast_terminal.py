#!/usr/bin/env python3
# free signals: https://194-242-56-10.sslip.io/m/gh
"""
Dedicated Launcher: Gamma Blast Options Terminal [GAMMA_BLAST_v1]
Serves standalone FastAPI + WebSocket dashboard on Port 8910.
"""

import os
import sys
import argparse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import uvicorn
from src.gamma_blast.dashboard_server import app

def main():
    parser = argparse.ArgumentParser(description="Gamma Blast Options Terminal Launcher")
    parser.add_argument("--host", type=str, default="127.0.0.1", help="Host address (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8910, help="Port to listen on (default: 8910)")
    args = parser.parse_args()

    print("=" * 75)
    print("  GAMMA BLAST OPTIONS TERMINAL [GAMMA_BLAST_v1]")
    print("  Dedicated Algorithmic System for Intraday & Swing Options")
    print("=" * 75)
    print(f"  |-- Web UI:      http://{args.host}:{args.port}")
    print(f"  |-- Status API:  http://{args.host}:{args.port}/api/status")
    print(f"  |-- Watchlists:  http://{args.host}:{args.port}/api/watchlists")
    print(f"  |-- Options:     http://{args.host}:{args.port}/api/options-watchlist")
    print(f"  |-- Alerts:      http://{args.host}:{args.port}/api/alerts")
    print(f"  +-- WebSocket:   ws://{args.host}:{args.port}/ws/stream")
    print("=" * 75)

    uvicorn.run(app, host=args.host, port=args.port, log_level="info")

if __name__ == "__main__":
    main()
