@echo off
REM =====================================================================
REM GAMMA BLAST - SYSTEM DIAGNOSTIC & AUTO-RESOLVER (WINDOWS)
REM =====================================================================

cd /d "%~dp0"
python diagnose_and_fix.py
echo.
pause
