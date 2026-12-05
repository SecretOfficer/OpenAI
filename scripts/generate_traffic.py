"""
Flood the backend with normal traffic so logs/app.jsonl gets BIG and noisy.
This is how real production logs look: thousands of boring INFO lines and
one or two tracebacks buried somewhere. Used for the log reader tool.

    uv run scripts/generate_traffic.py            # 2000 requests
    uv run scripts/generate_traffic.py 10000      # more
"""
import os
import random
import sys

import httpx

PORT = int(os.environ.get("BACKEND_PORT", "8000"))
N = int(sys.argv[1]) if len(sys.argv) > 1 else 2000

with httpx.Client(base_url=f"http://127.0.0.1:{PORT}", timeout=5) as client:
    for i in range(N):
        # ~1 in 200 requests is a checkout that crashes
        path = "/orders/checkout" if random.random() < 0.005 else "/products"
        client.get(path)
print(f"Sent {N} requests. Check the size of logs/app.jsonl now.")
