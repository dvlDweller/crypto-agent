@echo off
REM go_live.bat - Launch the crypto-agent live and its Telegram controller.
REM Run this (double-click) to start everything detached. It survives
REM closing this window and the terminal. Stop via /off in Telegram.
REM
REM Uses .venv\bin\python.exe directly (MSYS venv layout) - there is no
REM .venv\Scripts\activate.bat here, and pythonw.exe is an unreliable shim.

cd /d %~dp0

REM 1) Launch all monitors detached (writes pid to .state/run.pid)
".venv\bin\python.exe" launcher.py start

REM 2) Launch the Telegram command listener (also detached, no window)
start "" ".venv\bin\python.exe" bot_controller.py

echo.
echo Crypto-Agent is LIVE. Close this window any time.
echo Control it from Telegram: /on /off /status /drop /meme /help
echo.
pause
