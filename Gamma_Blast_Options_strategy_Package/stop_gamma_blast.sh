#!/usr/bin/env bash
# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
# =====================================================================
# GAMMA BLAST - TERMINATE RUNNER (MACOS & LINUX)
# =====================================================================

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PID_FILE="$SCRIPT_DIR/logs/runner.pid"

if [ -f "$PID_FILE" ]; then
    PID=$(cat "$PID_FILE")
    if ps -p "$PID" > /dev/null 2>&1; then
        echo "Stopping process $PID..."
        kill "$PID" 2>/dev/null
        sleep 1
        kill -9 "$PID" 2>/dev/null
        rm -f "$PID_FILE"
        echo "Gamma Blast runner stopped."
        exit 0
    fi
fi

# Fallback: kill by port 8910 or process pattern
echo "Scanning for processes on port 8910..."
PORT_PID=$(lsof -ti:8910 2>/dev/null)
if [ -n "$PORT_PID" ]; then
    echo "Terminating PID on port 8910: $PORT_PID"
    kill -9 "$PORT_PID" 2>/dev/null
fi

pkill -f "run_gamma_blast.py" 2>/dev/null
pkill -f "core.unified_automation_runner" 2>/dev/null

echo "Gamma Blast background runner has been stopped."
