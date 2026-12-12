#!/usr/bin/env bash
# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
# =====================================================================
# GAMMA BLAST - SYSTEM DIAGNOSTIC & AUTO-RESOLVER (MACOS & LINUX)
# =====================================================================

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR" || exit 1

if command -v python3 >/dev/null 2>&1; then
    python3 diagnose_and_fix.py
elif command -v python >/dev/null 2>&1; then
    python diagnose_and_fix.py
else
    echo "Error: Python 3 not found in PATH."
    exit 1
fi
