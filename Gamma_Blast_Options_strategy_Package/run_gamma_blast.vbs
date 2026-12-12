' =====================================================================
' GAMMA BLAST - HEADLESS RUNNER (WINDOWS)
' Runs Python in completely hidden background mode (No CMD, No Taskbar)
' =====================================================================

Set WshShell = CreateObject("WScript.Shell")
Set FSO = CreateObject("Scripting.FileSystemObject")

' Get directory where this script is located
ScriptDir = FSO.GetParentFolderName(WScript.ScriptFullName)

' Find Python / Pythonw executable
Dim PythonExe
PythonExe = ""

' Check common python paths or use pythonw from PATH
On Error Resume Next
WshShell.Run "pythonw.exe --version", 0, True
If Err.Number = 0 Then
    PythonExe = "pythonw.exe"
Else
    Err.Clear
    WshShell.Run "python.exe --version", 0, True
    If Err.Number = 0 Then
        PythonExe = "python.exe"
    End If
End If
On Error GoTo 0

If PythonExe = "" Then
    ' Fallback to Windows Apps / Local AppData Python path
    Dim UserProfile
    UserProfile = WshShell.ExpandEnvironmentStrings("%USERPROFILE%")
    Dim Candidate
    Candidate = UserProfile & "\AppData\Local\Programs\Python\Python314\pythonw.exe"
    If FSO.FileExists(Candidate) Then
        PythonExe = """" & Candidate & """"
    Else
        Candidate = UserProfile & "\AppData\Local\Programs\Python\Python312\pythonw.exe"
        If FSO.FileExists(Candidate) Then
            PythonExe = """" & Candidate & """"
        Else
            PythonExe = "pythonw.exe"
        End If
    End If
End If

' Launch run_gamma_blast.py with window style 0 (Invisible)
Dim Command
Command = PythonExe & " """ & ScriptDir & "\run_gamma_blast.py"""

WshShell.CurrentDirectory = ScriptDir
WshShell.Run Command, 0, False

WScript.Sleep 1500
WshShell.Popup "Gamma Blast Options Terminal is running in the background!" & vbCrLf & _
              "Dashboard: http://127.0.0.1:8910" & vbCrLf & _
              "To open dashboard: Double-click 'open_dashboard.bat'" & vbCrLf & _
              "To stop runner: Double-click 'stop_gamma_blast.bat'", 5, "Gamma Blast Started", 64
