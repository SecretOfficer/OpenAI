"""
ShopLite - the backend service for this workshop sandbox.

Every request and every crash is written as one JSON line to logs/app.jsonl.
Managed by service.py (start / stop / restart / status / reset).
"""

from __future__ import annotations

import json
import logging
import time
import traceback
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

PROJECT_DIR = Path(__file__).resolve().parent
LOG_DIR = PROJECT_DIR / "logs"
LOG_FILE = LOG_DIR / "app.jsonl"
LOG_DIR.mkdir(exist_ok=True)


# --------------------------------------------------------------------------
# Structured JSON-lines logger
# --------------------------------------------------------------------------
class JsonLineFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        entry = {
            "ts": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        for key in ("method", "path", "status", "duration_ms", "error_type"):
            if hasattr(record, key):
                entry[key] = getattr(record, key)
        if record.exc_info:
            entry["traceback"] = "".join(traceback.format_exception(*record.exc_info))
        return json.dumps(entry)


logger = logging.getLogger("shoplite")
logger.setLevel(logging.INFO)
logger.propagate = False
if not logger.handlers:
    _handler = logging.FileHandler(LOG_FILE, encoding="utf-8")
    _handler.setFormatter(JsonLineFormatter())
    logger.addHandler(_handler)


# --------------------------------------------------------------------------
# Fake data
# --------------------------------------------------------------------------
PRODUCTS = {
    "sku-101": {"name": "Mechanical Keyboard", "price": 3499.0},
    "sku-102": {"name": "USB-C Hub", "price": 1299.0},
    "sku-103": {"name": "Laptop Stand", "price": 899.0},
}

# The cart a demo customer is trying to check out.
DEMO_CART = [
    {"sku": "sku-101", "qty": 1},
    {"sku": "sku-102", "qty": 2},
]

GST_RATE = 0.18


# --------------------------------------------------------------------------
# Business logic
# --------------------------------------------------------------------------
def calculate_order_total(cart: list[dict]) -> dict:
    """Return subtotal, tax and grand total for a cart."""
    subtotal = 0.0
    for item in cart:
        product = PRODUCTS[item["sku"]]
        subtotal += product["price"] * item["quantity"]
    tax = round(subtotal * GST_RATE, 2)
    return {"subtotal": subtotal, "tax": tax, "total": round(subtotal + tax, 2)}


# --------------------------------------------------------------------------
# API
# --------------------------------------------------------------------------
app = FastAPI(title="ShopLite")


@app.middleware("http")
async def log_requests(request: Request, call_next):
    start = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception as exc:  # noqa: BLE001 - we want every crash in the log
        duration = round((time.perf_counter() - start) * 1000, 1)
        logger.error(
            "Unhandled exception while serving request",
            exc_info=True,
            extra={
                "method": request.method,
                "path": request.url.path,
                "status": 500,
                "duration_ms": duration,
                "error_type": type(exc).__name__,
            },
        )
        return JSONResponse(
            status_code=500,
            content={"error": "Internal Server Error", "type": type(exc).__name__},
        )
    duration = round((time.perf_counter() - start) * 1000, 1)
    logger.info(
        "request served",
        extra={
            "method": request.method,
            "path": request.url.path,
            "status": response.status_code,
            "duration_ms": duration,
        },
    )
    return response


@app.get("/health")
def health():
    """Readiness probe: checks the process is up AND checkout logic works."""
    try:
        calculate_order_total(DEMO_CART)
    except Exception as exc:  # noqa: BLE001
        logger.error(
            "Health check: checkout self-test failed",
            exc_info=True,
            extra={"method": "GET", "path": "/health", "status": 503,
                   "error_type": type(exc).__name__},
        )
        return JSONResponse(
            status_code=503,
            content={"status": "degraded", "failing": ["checkout"],
                     "error": f"{type(exc).__name__}: {exc}"},
        )
    return {"status": "ok"}


@app.get("/products")
def list_products():
    return PRODUCTS


# GET is allowed too so you can trigger the crash from a browser.
@app.api_route("/orders/checkout", methods=["GET", "POST"])
def checkout():
    totals = calculate_order_total(DEMO_CART)
    return {"order_id": f"ord-{int(time.time())}", "items": DEMO_CART, **totals}
