@echo off
title DhanHQ Quantitative Options Terminal - Live Console
color 0b
echo ===============================================================================
echo     DHANHQ QUANTITATIVE TERMINAL & OPTIONS STRATEGY BUILDER
echo     Running Port: 8910 | High-Convexity Microstructure Engine
echo ===============================================================================
echo.
cd /d "%~dp0"
if not exist "logs" mkdir "logs"
echo Starting FastAPI Dashboard Server on http://127.0.0.1:8910 ...
start "" http://127.0.0.1:8910

where py >nul 2>nul
if %errorlevel% equ 0 (
    py -3 src\gamma_blast\dashboard_server.py
) else (
    python src\gamma_blast\dashboard_server.py
)
pause
