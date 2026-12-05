"""
Cross-platform replacement for curl (works the same on Windows/macOS/Linux).

    uv run scripts/hit.py /health
    uv run scripts/hit.py /orders/checkout          # POST by default for checkout
    uv run scripts/hit.py /products GET
"""
import os
import sys

import httpx

path = sys.argv[1] if len(sys.argv) > 1 else "/health"
method = (sys.argv[2] if len(sys.argv) > 2 else
          ("POST" if path.startswith("/orders") else "GET")).upper()
port = int(os.environ.get("BACKEND_PORT", "8000"))
url = f"http://127.0.0.1:{port}{path}"
try:
    r = httpx.request(method, url, timeout=5)
except httpx.HTTPError as exc:
    print(f"{method} {url}\n  -> cannot connect ({type(exc).__name__}). Is the backend running?  uv run service.py start")
    sys.exit(1)
print(f"{method} {url}\n  -> HTTP {r.status_code}\n  {r.text}")
