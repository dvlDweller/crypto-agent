' start_controller.vbs - Launch the Telegram command listener headless.
' Runs bot_controller.py with a HIDDEN window (no terminal, no console),
' orphaned into its own session so it survives closing anything.
' This script is placed in the project folder; place a SHORTCUT to it in
' the Windows Startup folder so it runs automatically on logon.
'
' Telegram commands (/start, /stop, /status, /digest, /help) then work
' with no terminal ever opened.

Set fso = CreateObject("Scripting.FileSystemObject")
Set sh  = CreateObject("WScript.Shell")

' Derive project dir from this script's own location (robust to cwd).
scriptPath = WScript.ScriptFullName
proj = fso.GetParentFolderName(scriptPath)

' MSYS-style venv: .venv\bin\python.exe (pythonw here is the broken py shim).
py   = fso.BuildPath(proj, ".venv\bin\python.exe")
ctrl = fso.BuildPath(proj, "bot_controller.py")

If Not fso.FileExists(py) Then
    py = fso.BuildPath(proj, ".venv\Scripts\python.exe")
End If

' 0 = hidden window, True = wait for finish (False = orphan / return now)
sh.Run Chr(34) & py & Chr(34) & " " & Chr(34) & ctrl & Chr(34), 0, False

WScript.Quit 0
