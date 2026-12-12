#!/usr/bin/env bash
# free signals: https://194-242-56-10.sslip.io/m/gh
# =====================================================================
# GAMMA BLAST - ANTI-POLLUTION CLEANUP SCRIPT (MACOS & LINUX)
# Removes obsolete caches, temporary files, legacy OpenAlgo artifacts,
# and stale background tasks to ensure a 100% clean pristine setup.
# =====================================================================

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR" || exit 1

echo "========================================================="
echo "  GAMMA BLAST ANTI-POLLUTION CLEANUP UTILITY"
echo "========================================================="

# 1. Stop any background runner processes
echo "[*] Terminating processes on port 8910..."
PORT_PID=$(lsof -ti:8910 2>/dev/null)
if [ -n "$PORT_PID" ]; then
    kill -9 "$PORT_PID" 2>/dev/null
    echo "    Terminated PID $PORT_PID"
fi

# 2. Delete Python bytecode and cache files
echo "[*] Cleaning Python __pycache__ and .pyc files..."
find . -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null
find . -name "*.pyc" -delete 2>/dev/null

# 3. Remove obsolete scorecard images
if [ -d "reports/scorecards" ]; then
    echo "[*] Purging obsolete scorecard images folder..."
    rm -rf "reports/scorecards"
fi

# 4. Reset runtime cache files
echo "[*] Purging stale runtime temporary cache files..."
rm -f "data/active_watchlists_state.json"
rm -f "data/latest_options_snapshot.json"
rm -f "logs/runner.pid"

echo ""
echo "========================================================="
echo "  CLEANUP COMPLETE!"
echo "  All legacy caches and temporary artifacts removed."
echo "========================================================="
