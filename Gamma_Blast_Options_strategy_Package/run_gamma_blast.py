"""
Gamma Blast Options Strategy - Main Entrypoint
[GAMMA_BLAST_CLIENT_DISTRIBUTION]

Double-click or run: python run_gamma_blast.py
"""

import sys
import os
from pathlib import Path

# Add current folder to sys.path
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

import uvicorn
from core.unified_automation_runner import app

if __name__ == "__main__":
    port = int(os.getenv("DASHBOARD_PORT", "8910"))
    print("=" * 65)
    print("  GAMMA BLAST OPTIONS TERMINAL [CLIENT EDITION v2.0]")
    print(f"  Live Dashboard: http://127.0.0.1:{port}")
    print("  Press Ctrl+C to terminate.")
    print("=" * 65)
    uvicorn.run("core.unified_automation_runner:app", host="127.0.0.1", port=port, log_level="warning")
