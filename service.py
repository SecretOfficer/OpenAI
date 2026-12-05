"""
Tiny process manager for the ShopLite backend (pre-built for you).

    uv run service.py start      # start backend in the background
    uv run service.py stop       # stop it
    uv run service.py restart    # stop + start (this is what redeploy uses)
    uv run service.py status     # is it running?
    uv run service.py reset      # put the original bug back into backend.py

The PID is stored in .run/backend.pid so ANY process (your terminal, the MCP
server, Codex) can find and restart the same backend.
"""

from __future__ import annotations

import os
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx
import psutil

PROJECT_DIR = Path(__file__).resolve().parent
RUN_DIR = PROJECT_DIR / ".run"
PID_FILE = RUN_DIR / "backend.pid"
LOG_DIR = PROJECT_DIR / "logs"
SERVER_OUT = LOG_DIR / "server.out"
ORIGINAL_BACKEND = PROJECT_DIR / ".workshop" / "backend_original.py"

HOST = "127.0.0.1"
PORT = int(os.environ.get("BACKEND_PORT", "8000"))
BASE_URL = f"http://{HOST}:{PORT}"


def _read_pid() -> int | None:
    try:
        pid = int(PID_FILE.read_text().strip())
    except (FileNotFoundError, ValueError):
        return None
    return pid if psutil.pid_exists(pid) else None


def _port_in_use() -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.5)
        return s.connect_ex((HOST, PORT)) == 0


def status() -> int:
    pid = _read_pid()
    if pid:
        print(f"RUNNING  pid={pid}  url={BASE_URL}")
        return 0
    if _port_in_use():
        print(f"PORT {PORT} IS BUSY but not by our backend. Free it or set BACKEND_PORT.")
        return 2
    print("STOPPED")
    return 1


def start() -> int:
    if _read_pid():
        print("Backend already running.")
        return status()
    if _port_in_use():
        print(f"ERROR: port {PORT} is already in use by another program.")
        return 2

    RUN_DIR.mkdir(exist_ok=True)
    LOG_DIR.mkdir(exist_ok=True)

    pid = _spawn_windows_detached() if os.name == "nt" else None
    if pid is None:
        pid = _spawn_popen()
    PID_FILE.write_text(str(pid))

    # Wait until the server answers (any HTTP status counts as "up").
    deadline = time.time() + 20
    while time.time() < deadline:
        if not psutil.pid_exists(pid):
            print(f"ERROR: backend exited immediately. "
                  f"See {SERVER_OUT.relative_to(PROJECT_DIR)}")
            PID_FILE.unlink(missing_ok=True)
            return 3
        try:
            httpx.get(f"{BASE_URL}/health", timeout=1.0)
            print(f"STARTED  pid={pid}  url={BASE_URL}")
            return 0
        except httpx.HTTPError:
            time.sleep(0.3)
    print("ERROR: backend did not become reachable within 20s.")
    return 4


def _serve_cmd(python: str) -> list[str]:
    return [python, str(PROJECT_DIR / "service.py"), "_serve"]


def _spawn_popen() -> int:
    """Normal launch: a detached child process (all OSes)."""
    out = open(SERVER_OUT, "ab")
    kwargs: dict = dict(cwd=PROJECT_DIR, stdin=subprocess.DEVNULL,
                        stdout=out, stderr=subprocess.STDOUT)
    if os.name == "nt":
        kwargs["creationflags"] = (subprocess.CREATE_NEW_PROCESS_GROUP
                                   | subprocess.CREATE_NO_WINDOW)
    else:
        kwargs["start_new_session"] = True  # survive the parent exiting
    return subprocess.Popen(_serve_cmd(sys.executable), **kwargs).pid  # list args, no shell


def _spawn_windows_detached() -> int | None:
    """Windows only: start the backend OUTSIDE the caller's Job Object.

    MCP clients on Windows put the server in a Job Object that kills every
    process in it when the client disconnects. A backend started by
    redeploy_service would die with it. Creating the process through WMI
    makes it a child of the WMI service instead, so it survives.
    Returns None on failure (caller falls back to a normal Popen).
    """
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    python = str(pythonw if pythonw.exists() else Path(sys.executable))
    cmdline = subprocess.list2cmdline(_serve_cmd(python))

    def ps_quote(s: str) -> str:  # PowerShell single-quoted literal
        return "'" + s.replace("'", "''") + "'"

    script = (
        "$si = New-CimInstance -ClassName Win32_ProcessStartup -ClientOnly "
        "-Property @{ShowWindow=[uint16]0}; "
        "$r = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments "
        f"@{{CommandLine={ps_quote(cmdline)}; CurrentDirectory={ps_quote(str(PROJECT_DIR))}; "
        "ProcessStartupInformation=$si}; "
        "if ($r.ReturnValue -eq 0) { $r.ProcessId } else { exit 1 }"
    )
    try:
        res = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
            capture_output=True, text=True, timeout=30,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    out = res.stdout.strip().splitlines()
    if res.returncode == 0 and out and out[-1].strip().isdigit():
        return int(out[-1].strip())
    print("(note: detached launch failed, using normal launch)", file=sys.stderr)
    return None


def _serve() -> int:
    """Runs IN the background process: redirect output, then serve forever."""
    LOG_DIR.mkdir(exist_ok=True)
    log = open(SERVER_OUT, "a", buffering=1, encoding="utf-8")
    sys.stdout = sys.stderr = log  # pythonw has no console; uvicorn logs go here
    sys.path.insert(0, str(PROJECT_DIR))
    import uvicorn
    # No reload on purpose: code changes only go live after a redeploy.
    uvicorn.run("backend:app", host=HOST, port=PORT)
    return 0


def stop() -> int:
    pid = _read_pid()
    if not pid:
        PID_FILE.unlink(missing_ok=True)
        print("Backend was not running.")
        return 0
    parent = psutil.Process(pid)
    procs = parent.children(recursive=True) + [parent]
    for p in procs:
        try:
            p.terminate()
        except psutil.NoSuchProcess:
            pass
    _, alive = psutil.wait_procs(procs, timeout=5)
    for p in alive:
        p.kill()
    PID_FILE.unlink(missing_ok=True)
    print(f"STOPPED  pid={pid}")
    return 0


def restart() -> int:
    stop()
    # Give the OS a moment to release the port.
    for _ in range(20):
        if not _port_in_use():
            break
        time.sleep(0.25)
    return start()


def reset() -> int:
    shutil.copyfile(ORIGINAL_BACKEND, PROJECT_DIR / "backend.py")
    print("backend.py restored to the original (buggy) version. Run: uv run service.py restart")
    return 0


COMMANDS = {"start": start, "stop": stop, "restart": restart,
            "status": status, "reset": reset, "_serve": _serve}

if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in COMMANDS:
        print(__doc__)
        sys.exit(64)
    sys.exit(COMMANDS[sys.argv[1]]())
