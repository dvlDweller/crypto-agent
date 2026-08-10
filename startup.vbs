' startup.vbs - Zero-cost auto-start for the crypto-agent.
' Launches the Telegram controller AND all monitors headless at logon.
' Place a shortcut to this file in the Startup folder (Shell:startup).
'
' Both steps are idempotent: the controller refuses a second instance
' (controller.lock) and launcher.py start no-ops if monitors already run.

Set fso = CreateObject("Scripting.FileSystemObject")
Set sh  = CreateObject("WScript.Shell")

scriptPath = WScript.ScriptFullName
proj = fso.GetParentFolderName(scriptPath)

' Prefer the MSYS-style venv layout, fall back to Windows layout.
py = fso.BuildPath(proj, ".venv\bin\python.exe")
If Not fso.FileExists(py) Then
    py = fso.BuildPath(proj, ".venv\Scripts\python.exe")
End If

ctrl = fso.BuildPath(proj, "bot_controller.py")
lchr = fso.BuildPath(proj, "launcher.py")

' 0 = hidden window, False = don't wait, return immediately.
sh.Run Chr(34) & py & Chr(34) & " " & Chr(34) & ctrl & Chr(34), 0, False
sh.Run Chr(34) & py & Chr(34) & " " & Chr(34) & lchr & Chr(34) & " start", 0, False

WScript.Quit 0
