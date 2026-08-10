' go_live.vbs - Launch the crypto-agent headless + persistent.
' Orphans bot_controller.py into its own session so it survives
' closing this window / terminal. No console window appears.
' Control it from Telegram: /start /stop /status /digest /help

Set fso = CreateObject("Scripting.FileSystemObject")
Set sh  = CreateObject("WScript.Shell")

proj = fso.GetAbsolutePathName(".")
py   = fso.BuildPath(proj, ".venv\bin\python.exe")
ctrl = fso.BuildPath(proj, "bot_controller.py")

If Not fso.FileExists(py) Then
    py = fso.BuildPath(proj, ".venv\Scripts\python.exe")
End If

' 0 = hidden window, True = wait for finish (False = orphan / return now)
sh.Run Chr(34) & py & Chr(34) & " " & Chr(34) & ctrl & Chr(34), 0, False

WScript.Echo "Crypto-Agent launched (hidden). Close this dialog any time."
