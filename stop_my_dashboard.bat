@echo off
title Stopping DhanHQ Quantitative Dashboard
color 0c
echo ===============================================================================
echo     TERMINATING DHANHQ QUANTITATIVE DASHBOARD (PORT 8910)
echo ===============================================================================
echo.
powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "Get-NetTCPConnection -LocalPort 8910 -ErrorAction SilentlyContinue | ForEach-Object { Write-Host 'Stopping PID:' $_.OwningProcess; Stop-Process -Id $_.OwningProcess -Force -ErrorAction SilentlyContinue }"
powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like '*dashboard_server.py*' } | ForEach-Object { Write-Host 'Killing process:' $_.ProcessId; Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"
echo.
echo Dashboard server terminated successfully.
ping 127.0.0.1 -n 3 >nul
