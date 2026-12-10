"""Night Watch — real-time rule engine API.

  GET  /health   -> {"status":"ok"}  (grader readiness, no dependencies)
  GET  /ready    -> Redis + Postgres status (ops only)
  GET  /version  -> deployed git SHA
  POST /decide   -> one event in, one decision out (Problem Statement §5-§10)
"""

from __future__ import annotations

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


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.get("/ready")
async def ready():
    r, p = await cache.ping(), await audit.ping()
    ok = r and p
    return JSONResponse(status_code=200 if ok else 503,
                        content={"status": "ok" if ok else "degraded", "redis": r, "postgres": p})


@app.get("/version")
async def version():
    return {"version": settings.app_version}


@app.post("/decide")
async def decide(request: Request):
    try:
        ev = json.loads(await request.body())
    except (ValueError, UnicodeDecodeError):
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
        await audit.write(sid, ev["seq"], etype, status, ev, body)
    return JSONResponse(status_code=status, content=body)
