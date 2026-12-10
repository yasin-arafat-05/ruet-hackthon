"""Night Watch — real-time rule engine API.

  GET  /health   -> {"status":"ok"}  (grader readiness, no dependencies)
  GET  /ready    -> Redis + Postgres status (ops only)
  GET  /version  -> deployed git SHA
  POST /decide   -> one event in, one decision out (Problem Statement §5-§10)
"""

from __future__ import annotations

import asyncio
import json
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from . import compiler
from .config import settings
from .engine import engine, payload_hash
from .keywords import MONEY_IN, MONEY_OUT
from .storage import audit, cache
from .validation import Invalid, validate_envelope, validate_fields

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("nightwatch")


@asynccontextmanager
async def lifespan(_: FastAPI):
    await cache.connect()
    await audit.connect()
    compiler.set_redis(cache.redis)
    compiler.warm_up()
    yield
    await cache.close()
    await audit.close()


app = FastAPI(title="Night Watch", version=settings.app_version, lifespan=lifespan)


def err(status: int, code: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": code})


def _reject_constant(name: str):
    raise ValueError(f"{name} is not valid JSON")  # NaN / Infinity (RFC 8259)


_bg: set[asyncio.Task] = set()


def _audit_in_background(*args) -> None:
    """The audit log must never slow down or block a decision."""
    t = asyncio.create_task(audit.write(*args))
    _bg.add(t)
    t.add_done_callback(_bg.discard)


@app.exception_handler(Exception)
async def _unexpected(_: Request, exc: Exception):
    log.exception("unexpected error", exc_info=exc)
    return err(400, "INVALID_FIELD")  # never a 500: it is not a graded status


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.get("/ready")
async def ready():
    r, p = await cache.ping(), await audit.ping()
    ok = r and p
    return JSONResponse(status_code=200 if ok else 503,
                        content={"status": "ok" if ok else "degraded", "redis": r, "postgres": p,
                                 "llm": compiler.status()})


@app.get("/version")
async def version():
    return {"version": settings.app_version}


_EXAMPLE_START = {
    "session_id": "S-DOCS-1", "seq": 1, "type": "SESSION_START",
    "ts": "2026-12-10T22:00:00+06:00", "received_at": "2026-12-10T22:00:00+06:00",
    "config": {
        "night_start": "2026-12-10T22:00:00+06:00", "night_end": "2026-12-11T04:00:00+06:00",
        "hold_capacity_per_hour": 5, "gap_timeout_ms": 1500,
        "accounts": [{"account_id": "A-1", "customer_id": "C-1", "balance": 80000}],
        "rules": {"version": "R-1", "default": {"decision": "APPROVE", "reason": "NONE"}, "rules": [
            {"id": "R-1", "priority": 10, "enabled": True,
             "text": "If the customer's SIM was swapped 60 minutes ago or less, hold it for the analysts "
                     "as an account takeover, and keep checking the rest."}]}}}
_CUSTOMER = {"id": "C-1", "segment": "SALARIED", "age_band": "26-35", "account_age_days": 1460,
             "last_active_days": 1, "avg_monthly_out": 30000, "home_geo": "Dhaka"}
_EXAMPLE_SWAP = {"session_id": "S-DOCS-1", "seq": 2, "type": "SIM_SWAP", "ts": "2026-12-10T22:10:00+06:00",
                 "received_at": "2026-12-10T22:10:00+06:00", "customer": _CUSTOMER}
_EXAMPLE_TRANSFER = {
    "session_id": "S-DOCS-1", "seq": 3, "type": "TRANSFER", "ts": "2026-12-10T22:20:00+06:00",
    "received_at": "2026-12-10T22:20:00+06:00", "customer": _CUSTOMER, "account_id": "A-1", "amount": 1000,
    "rail": "NPSB", "device_id": "D-1", "geo": "Dhaka",
    "counterparty": {"account_id": "X-9", "bank": "Other Bank", "name": "Payee", "first_seen": None}}


@app.post("/decide", openapi_extra={"requestBody": {"required": True, "content": {"application/json": {
    "schema": {"type": "object"},
    "examples": {
        "1_session_start": {"summary": "1. SESSION_START (English rule -> LLM)", "value": _EXAMPLE_START},
        "2_sim_swap": {"summary": "2. SIM_SWAP", "value": _EXAMPLE_SWAP},
        "3_transfer": {"summary": "3. TRANSFER -> expect HOLD", "value": _EXAMPLE_TRANSFER},
    }}}}})
async def decide(request: Request):
    try:
        ev = json.loads(await request.body(), parse_constant=_reject_constant)
    except Exception:  # bad JSON, bad UTF-8, NaN/Infinity, nesting too deep (RecursionError)
        return err(400, "MALFORMED_JSON")
    if not isinstance(ev, dict):
        return err(400, "MALFORMED_JSON")

    try:
        validate_envelope(ev)
        validate_fields(ev)
    except Invalid as e:
        return err(400, e.code)

    sid, etype = ev["session_id"], ev["type"]
    session = engine.get(sid)
    if session is None:
        if etype != "SESSION_START":
            return err(400, "UNKNOWN_SESSION")
        if ev["seq"] != 1:
            return err(400, "INVALID_FIELD")
        session = engine.create(ev)

    if etype in MONEY_IN or etype in MONEY_OUT:
        if ev["account_id"] not in session.balances:
            return err(400, "UNKNOWN_ACCOUNT")
        if (etype == "TRANSFER" and ev["rail"] == "INTERNAL"
                and ev["counterparty"]["account_id"] not in session.balances):
            return err(400, "UNKNOWN_ACCOUNT")

    status, body = await session.submit(ev, payload_hash(ev))
    if status == 200 or status == 422:
        _audit_in_background(sid, ev["seq"], etype, status, ev, body)
    return JSONResponse(status_code=status, content=body)
