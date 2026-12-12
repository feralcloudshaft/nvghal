@echo off
REM =====================================================================
REM GAMMA BLAST - TERMINATE RUNNER (WINDOWS)
REM Frees port 8910 and stops background python/pythonw processes
REM =====================================================================

echo Stopping Gamma Blast background processes...

REM Find process listening on port 8910 and kill it
for /f "tokens=5" %%a in ('netstat -aon ^| findstr ":8910" ^| findstr "LISTENING"') do (
    echo Terminating PID: %%a
    taskkill /F /PID %%a >nul 2>&1
)

REM Also kill pythonw instances running run_gamma_blast if any
taskkill /F /IM pythonw.exe /FI "WINDOWTITLE eq Gamma*" >nul 2>&1

echo.
echo Gamma Blast background runner has been stopped.
timeout /t 3 >nul
exit /b 0
