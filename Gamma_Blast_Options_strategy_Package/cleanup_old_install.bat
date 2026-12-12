@echo off
REM =====================================================================
REM GAMMA BLAST - ANTI-POLLUTION CLEANUP SCRIPT (WINDOWS)
REM Removes obsolete caches, temporary files, legacy OpenAlgo artifacts,
REM and stale background tasks to ensure a 100% clean pristine setup.
REM =====================================================================

echo =========================================================
echo   GAMMA BLAST ANTI-POLLUTION CLEANUP UTILITY
echo =========================================================
echo.

REM 1. Stop any background runner processes
echo [*] Terminating any stale processes listening on port 8910...
for /f "tokens=5" %%a in ('netstat -aon ^| findstr ":8910" ^| findstr "LISTENING"') do (
    echo     Killing PID %%a...
    taskkill /F /PID %%a >nul 2>&1
)

REM 2. Delete Python bytecode and cache files
echo [*] Cleaning Python __pycache__ and .pyc files...
for /d /r . %%d in (__pycache__) do @if exist "%%d" rd /s /q "%%d" >nul 2>&1
del /s /q *.pyc >nul 2>&1

REM 3. Remove obsolete scorecard images
if exist "reports\scorecards" (
    echo [*] Purging obsolete scorecard images folder...
    rd /s /q "reports\scorecards" >nul 2>&1
)

REM 4. Reset runtime cache files to clean state
echo [*] Purging stale runtime temporary cache files...
if exist "data\active_watchlists_state.json" del /q "data\active_watchlists_state.json" >nul 2>&1
if exist "data\latest_options_snapshot.json" del /q "data\latest_options_snapshot.json" >nul 2>&1

REM 5. Remove legacy OpenAlgo files if found in workspace
if exist "config\openalgo-dhan-instance.env.template" del /q "config\openalgo-dhan-instance.env.template" >nul 2>&1

echo.
echo =========================================================
echo   CLEANUP COMPLETE!
echo   All legacy caches and temporary artifacts removed.
echo   Your package is now in pristine condition.
echo =========================================================
echo.
pause
