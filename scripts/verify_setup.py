"""
Pre-workshop checklist. Run:  uv run scripts/verify_setup.py
Everything should say OK before you arrive.
"""
import shutil
import socket
import subprocess
import sys

ok = True


def check(label: str, passed: bool, hint: str = "") -> None:
    global ok
    ok &= passed
    print(f"[{'OK ' if passed else 'XX '}] {label}" + ("" if passed else f"  ->  {hint}"))


def version(cmd: list[str]) -> str:
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=20).stdout.strip()
    except Exception:
        return ""


check(f"Python {sys.version.split()[0]} (need 3.11+)", sys.version_info >= (3, 11),
      "uv will install one for you: uv python install 3.12")
check("uv installed", shutil.which("uv") is not None, "https://docs.astral.sh/uv/")
node = version(["node", "--version"])
check(f"Node.js {node or '(missing)'} (needed for MCP Inspector)", bool(node),
      "Install Node 20+ from nodejs.org")
check("npx available", shutil.which("npx") is not None, "Comes with Node.js")
codex = version(["codex", "--version"])
check(f"Codex CLI {codex or '(missing)'}", bool(codex),
      "npm install -g @openai/codex   then run `codex` once and sign in (needed to build the server)")

for mod in ("fastapi", "uvicorn", "httpx", "psutil", "fastmcp", "pytest"):
    try:
        __import__(mod)
        check(f"python package: {mod}", True)
    except ImportError:
        check(f"python package: {mod}", False, "run: uv sync")

with socket.socket() as s:
    free = s.connect_ex(("127.0.0.1", 8000)) != 0
check("port 8000 free", free, "something else uses 8000 (or the backend is already running)")
with socket.socket() as s:
    free = s.connect_ex(("127.0.0.1", 6274)) != 0
check("port 6274 free (Inspector UI)", free, "close the other app using 6274")

print("\nALL GOOD - see you at the workshop!" if ok else "\nFix the XX items above.")
sys.exit(0 if ok else 1)
