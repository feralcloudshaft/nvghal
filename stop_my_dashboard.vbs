' ==============================================================================
' STOP_MY_DASHBOARD.VBS - Silent Shutdown Controller for DhanHQ Dashboard
' Gracefully terminates the background server on port 8910 and any dashboard workers.
' ==============================================================================

Option Explicit

Dim objShell, strCommand, iRet

Set objShell = CreateObject("WScript.Shell")

' Terminate any process listening on TCP port 8910 using PowerShell
strCommand = "powershell.exe -NoProfile -ExecutionPolicy Bypass -Command ""Get-NetTCPConnection -LocalPort 8910 -ErrorAction SilentlyContinue | ForEach-Object { Stop-Process -Id $_.OwningProcess -Force -ErrorAction SilentlyContinue }"""

iRet = objShell.Run(strCommand, 0, True)

' Also terminate any lingering pythonw running dashboard_server.py
strCommand = "powershell.exe -NoProfile -ExecutionPolicy Bypass -Command ""Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like '*dashboard_server.py*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"""
objShell.Run strCommand, 0, True

' Display confirmation popup
objShell.Popup "DhanHQ Quantitative Dashboard stopped successfully." & vbCrLf & _
               "Port 8910 released. Background workers terminated.", 4, "Dashboard Shutdown", 64
