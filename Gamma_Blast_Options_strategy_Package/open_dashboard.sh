#!/usr/bin/env bash
# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
# =====================================================================
# GAMMA BLAST - OPEN DASHBOARD (MACOS & LINUX)
# =====================================================================

URL="http://127.0.0.1:8910"

if command -v xdg-open >/dev/null 2>&1; then
    xdg-open "$URL"
elif command -v open >/dev/null 2>&1; then
    open "$URL"
else
    echo "Please open in your browser: $URL"
fi
