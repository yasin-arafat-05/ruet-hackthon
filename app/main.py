"""Night Watch — skeleton service.

This is a deliberately simple placeholder so the CI/CD pipeline has something
real to build, test, ship and smoke-test. The real rule engine (Rule Language
compiler, features, holds, out-of-order buffer...) replaces `decide_event`.

Implemented now:
  * GET  /health  -> {"status":"ok"}  (grader readiness, no dependencies)
  * GET  /ready   -> checks Redis + Postgres (for ops / docker healthcheck)
  * GET  /version -> deployed git SHA (to verify a deploy)
  * POST /decide  -> basic validation, idempotency, plain ACK / balance-only
                     money handling. NO rules yet.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from .config import settings
from .storage import audit, cache

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("nightwatch")

EVENT_TYPES = {
    "ANALYST_VERDICT", "BENEFICIARY_ADD", "BILL_PAY", "CARD_TXN", "DEVICE_CHANGE",
    "LOGIN", "MFS_CASHOUT", "PASSWORD_RESET", "REMITTANCE_IN", "RULES_UPDATE",
    "SALARY_CREDIT", "SESSION_END", "SESSION_START", "SIM_SWAP", "TRANSFER",
}
MONEY_IN = {"SALARY_CREDIT", "REMITTANCE_IN"}
MONEY_OUT = {"TRANSFER", "MFS_CASHOUT", "CARD_TXN", "BILL_PAY"}
ACK = {"decision": "ACK", "reason_codes": ["NONE"], "matched_rules": [], "actions": []}

# Per-night state. In-memory on purpose: run ONE uvicorn worker (see Dockerfile).
SESSIONS: dict[str, dict] = {}
LOCKS: dict[str, asyncio.Lock] = {}


@asynccontextmanager
async def lifespan(_: FastAPI):
    await cache.connect()
    await audit.connect()
    yield
    await cache.close()
    await audit.close()


app = FastAPI(title="Night Watch", version=settings.app_version, lifespan=lifespan)


def err(status: int, code: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": code})


def payload_hash(event: dict) -> str:
    # received_at is network-dependent, so a re-delivery may differ there only.
    body = {k: v for k, v in event.items() if k != "received_at"}
    return hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()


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


def decide_event(event: dict) -> tuple[int, dict]:
    """Placeholder decision logic. TODO: replace with the real engine."""
    sid, etype = event["session_id"], event["type"]

    if etype == "SESSION_START":
        cfg = event.get("config") or {}
        SESSIONS[sid] = {
            "balances": {a["account_id"]: a["balance"] for a in cfg.get("accounts", [])},
            "frozen": set(),
        }
        return 200, ACK

    night = SESSIONS[sid]
    if etype not in MONEY_IN | MONEY_OUT:
        return 200, ACK

    acct, amount = event.get("account_id"), event.get("amount")
    if acct not in night["balances"]:
        return 400, {"error": "UNKNOWN_ACCOUNT"}
    if not isinstance(amount, int) or isinstance(amount, bool) or amount <= 0:
        return 400, {"error": "INVALID_FIELD"}

    bal = night["balances"]
    if etype in MONEY_IN:
        bal[acct] += amount
        return 200, _money("APPROVE", ["NONE"], bal[acct], "Money coming in is always credited.")
    if acct in night["frozen"]:
        return 200, _money("DECLINE", ["ACCOUNT_FROZEN"], bal[acct], "Source account is frozen.")
    if bal[acct] < amount:
        return 200, _money("DECLINE", ["INSUFFICIENT_FUNDS"], bal[acct], "Available balance is lower than the amount.")
    bal[acct] -= amount
    return 200, _money("APPROVE", ["NONE"], bal[acct], "No rule engine yet; default APPROVE.")


def _money(decision: str, reasons: list[str], balance: int, why: str) -> dict:
    return {"decision": decision, "reason_codes": reasons, "matched_rules": [], "actions": [],
            "balance_after": balance, "facts": {}, "explanation": why}


@app.post("/decide")
async def decide(request: Request):
    try:
        event = json.loads(await request.body())
    except (ValueError, UnicodeDecodeError):
        return err(400, "MALFORMED_JSON")
    if not isinstance(event, dict):
        return err(400, "MALFORMED_JSON")

    for field in ("session_id", "seq", "type", "ts"):
        if event.get(field) is None:
            return err(400, "MISSING_FIELD")
    if not isinstance(event["seq"], int) or isinstance(event["seq"], bool) or event["seq"] < 1:
        return err(400, "INVALID_FIELD")
    if event["type"] not in EVENT_TYPES:
        return err(400, "UNKNOWN_TYPE")

    sid, seq = str(event["session_id"]), event["seq"]
    if event["type"] != "SESSION_START" and sid not in SESSIONS:
        return err(400, "UNKNOWN_SESSION")

    lock = LOCKS.setdefault(sid, asyncio.Lock())
    async with lock:
        h = payload_hash(event)
        prev = await cache.get(sid, seq)
        if prev is not None:
            if prev["hash"] != h:
                return err(409, "PAYLOAD_MISMATCH")
            return JSONResponse(status_code=prev["status"], content=prev["body"])

        status, body = decide_event(event)
        if status != 400:  # invalid events are never stored (Problem Statement §8.4)
            await cache.put(sid, seq, {"hash": h, "status": status, "body": body})
            await audit.write(sid, seq, event["type"], status, event, body)
        return JSONResponse(status_code=status, content=body)
