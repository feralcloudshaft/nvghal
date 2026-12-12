#!/usr/bin/env bash
# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
# =====================================================================
# GAMMA BLAST - HEADLESS RUNNER (MACOS & LINUX)
# Starts the unified background scanner detached from terminal
# =====================================================================

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR" || exit 1

mkdir -p logs

# Detect Python 3
if command -v python3 >/dev/null 2>&1; then
    PY="python3"
elif command -v python >/dev/null 2>&1; then
    PY="python"
else
    echo "Error: Python 3 not found in PATH."
    exit 1
fi

# Run background detached
nohup $PY run_gamma_blast.py > logs/gamma_blast.log 2>&1 &
RUNNER_PID=$!
echo "$RUNNER_PID" > logs/runner.pid

echo "=========================================================="
echo "  GAMMA BLAST TERMINAL STARTED IN BACKGROUND"
echo "  Process PID: $RUNNER_PID"
echo "  Live Dashboard: http://127.0.0.1:8910"
echo "  Logs: logs/gamma_blast.log"
echo "=========================================================="
echo "To open dashboard: Run ./open_dashboard.sh"
echo "To stop runner:    Run ./stop_gamma_blast.sh"
