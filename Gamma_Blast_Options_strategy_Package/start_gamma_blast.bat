@echo off
REM =====================================================================
REM GAMMA BLAST - ONE-CLICK LAUNCHER (WINDOWS)
REM Starts the unified background scanner without keeping a console open
REM =====================================================================

cd /d "%~dp0"
start wscript.exe "%~dp0run_gamma_blast.vbs"
exit /b 0
