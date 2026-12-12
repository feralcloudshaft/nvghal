' ==============================================================================
' RUN_MY_DASHBOARD.VBS - Silent Background Launcher for DhanHQ Quantitative Dashboard
' Runs completely headless with zero console window or taskbar presence.
' Binds to http://127.0.0.1:8910, logs to logs\dashboard_server.log, and auto-opens browser.
' ==============================================================================

Option Explicit

Dim objFSO, objShell, strScriptPath, strCurrentDir, strCommand, iRet, intTimeout, blnConnected
Dim objHTTP, strUrl, strLogsDir

Set objFSO = CreateObject("Scripting.FileSystemObject")
strScriptPath = WScript.ScriptFullName
strCurrentDir = objFSO.GetParentFolderName(strScriptPath)

Set objShell = CreateObject("WScript.Shell")
objShell.CurrentDirectory = strCurrentDir

' Ensure logs directory exists for reliable output capture
strLogsDir = strCurrentDir & "\logs"
If Not objFSO.FolderExists(strLogsDir) Then
    objFSO.CreateFolder(strLogsDir)
End If

strUrl = "http://127.0.0.1:8910"

' Launch Dashboard Server headlessly with full stdout/stderr capture
' WindowStyle: 0 = Hidden, bWaitOnReturn: False
strCommand = "cmd.exe /c ""pythonw.exe src\gamma_blast\dashboard_server.py > logs\dashboard_server.log 2>&1"""
objShell.Run strCommand, 0, False

' Wait up to 8 seconds for server to start listening (16 x 500ms)
blnConnected = False
For intTimeout = 1 To 16
    WScript.Sleep 500
    On Error Resume Next
    Set objHTTP = CreateObject("MSXML2.ServerXMLHTTP.6.0")
    objHTTP.Open "GET", strUrl & "/api/status", False
    objHTTP.setTimeouts 500, 500, 500, 500
    objHTTP.Send
    If Err.Number = 0 Then
        If objHTTP.Status = 200 Then
            blnConnected = True
            Set objHTTP = Nothing
            Exit For
        End If
    End If
    Err.Clear
    On Error GoTo 0
    Set objHTTP = Nothing
Next

' Check health probe result before launching browser
If blnConnected Then
    ' Launch Default Browser
    objShell.Run strUrl

    ' Informational success popup
    objShell.Popup "DhanHQ Quantitative Dashboard is running live!" & vbCrLf & _
                   "URL: " & strUrl & vbCrLf & _
                   "Advanced Features Active: GEX Profiler & Trapped Writer Radar" & vbCrLf & vbCrLf & _
                   "To stop the dashboard anytime, run stop_my_dashboard.vbs", 5, "DhanHQ Quantitative Terminal", 64
Else
    ' Informative failure popup directing to log file
    objShell.Popup "WARNING: Dashboard server did not respond within 8 seconds on " & strUrl & vbCrLf & vbCrLf & _
                   "Please check logs\dashboard_server.log for startup error details," & vbCrLf & _
                   "or run start_my_dashboard.bat to inspect live in a console window.", 8, "Startup Warning - DhanHQ Terminal", 48
End If
