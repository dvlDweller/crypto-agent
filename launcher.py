"""
launcher.py - Start/stop run_all.py as a DETACHED background process.

The monitors must survive terminal close, so we launch run_all.py with
pythonw (no console) and CREATE_NEW_PROCESS_GROUP / DETACHED, then
record the child PID in .state/run.pid and a running flag in bot_state.json.

Usage (normally driven by bot_controller, but callable directly):
    python3 launcher.py start
    python3 launcher.py stop
    python3 launcher.py status
"""

import json
import os
import subprocess
import sys
import time

import config

PID_FILE = os.path.join(config.STATE_DIR, "run.pid")
STATE_FILE = os.path.join(config.STATE_DIR, "bot_state.json")
RUN_ALL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "run_all.py")

# Resolve the venv's pythonw.exe. The venv may be reported as an MSYS
# path in VIRTUAL_ENV; resolve via this file's real Windows location to
# avoid mixed-separator path bugs.
import os as _os
_HERE = _os.path.dirname(_os.path.abspath(__file__))
_VENV = _os.environ.get("VIRTUAL_ENV")
if _VENV and _os.path.exists(_VENV):
    _VENV = _os.path.normpath(_VENV)
else:
    _VENV = _HERE  # venv lives at _HERE/.venv
def _find_exe(name: str) -> str:
    for base in (_VENV, _os.path.join(_HERE, ".venv")):
        for sub in ("Scripts", "bin"):
            cand = _os.path.join(base, sub, name)
            if _os.path.exists(cand):
                return cand
    if name.endswith("w.exe"):
        return _find_exe(name.replace("w.exe", ".exe"))
    raise FileNotFoundError(name)

# Use python.exe, NOT pythonw.exe: on this MSYS venv pythonw.exe is a shim
# that can die when re-exec'd as a DETACHED child. python.exe detached
# (DETACHED_PROCESS) runs headless just fine.
PYTHONW = _find_exe("python.exe")


def _read_pid() -> int | None:
    try:
        with open(PID_FILE, "r", encoding="utf-8") as fh:
            return int(fh.read().strip())
    except (FileNotFoundError, ValueError):
        return None


def _pid_alive(pid: int) -> bool:
    if not pid:
        return False
    # Windows: use tasklist to test liveness without killing.
    out = subprocess.run(
        ["tasklist", "/FI", f"PID eq {pid}"],
        capture_output=True, text=True,
    ).stdout
    return str(pid) in out


def is_running() -> bool:
    return _pid_alive(_read_pid() or -1)


def _discover_run_all_pid() -> int | None:
    """Find the python process actually running run_all.py.

    tasklist cannot show command lines, so query Win32_Process instead.
    Both the MSYS shim and the real interpreter carry run_all.py in their
    command line; return the highest (the real interpreter).
    """
    try:
        out = subprocess.run(
            ["powershell", "-NoProfile", "-Command",
             "Get-CimInstance Win32_Process | Where-Object "
             "{ $_.CommandLine -like '*run_all.py*' } | "
             "Select-Object -ExpandProperty ProcessId"],
            capture_output=True, text=True, timeout=30,
        ).stdout
        pids = [int(p) for p in out.split() if p.strip().isdigit()]
        return max(pids) if pids else None
    except Exception:  # noqa: BLE001
        return None


def start() -> str:
    if is_running():
        return "⚠️ Already running."
    log = os.path.join(os.path.dirname(os.path.abspath(__file__)), "run_all.log")
    # Detached child of the (persistent) controller. python.exe, not pythonw
    # (pythonw here is the broken "py" launcher shim). The controller is
    # the long-lived parent, so this child stays up until /stop.
    proc = subprocess.Popen(
        [PYTHONW, RUN_ALL],
        cwd=os.path.dirname(os.path.abspath(__file__)),
        creationflags=subprocess.CREATE_NEW_PROCESS_GROUP | 0x00000008,  # DETACHED
        close_fds=True,
        stdout=open(log, "a"),
        stderr=subprocess.STDOUT,
    )
    with open(PID_FILE, "w", encoding="utf-8") as fh:
        fh.write(str(proc.pid))
    _write_state(True)
    return f"✅ Started (pid {proc.pid}). Monitors are live."


def stop() -> str:
    pid = _read_pid()
    # If the saved pid is stale, rediscover the live run_all.py process.
    if not pid or not _pid_alive(pid):
        pid = _discover_run_all_pid()
    if not pid or not _pid_alive(pid):
        _write_state(False)
        return "ℹ️ Not running (or already stopped)."
    subprocess.run(
        ["taskkill", "/PID", str(pid), "/T", "/F"],
        capture_output=True, text=True,
    )
    try:
        os.remove(PID_FILE)
    except FileNotFoundError:
        pass
    _write_state(False)
    return f"⛔ Stopped (pid {pid})."


def status() -> str:
    running = is_running()
    return (
        f"🟢 RUNNING (pid {_read_pid()})" if running
        else "🔴 STOPPED"
    )


def _write_state(running: bool) -> None:
    with open(STATE_FILE, "w", encoding="utf-8") as fh:
        json.dump({"running": running}, fh)


if __name__ == "__main__":
    cmd = (sys.argv[1] if len(sys.argv) > 1 else "status").lower()
    out = {"start": start, "stop": stop, "status": status}.get(cmd, status)()
    print(out)
