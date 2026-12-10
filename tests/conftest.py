"""Shared helpers. The LLM compiler is replaced: a rule's `text` is its compiled JSON
(or a known Night 0 English text), so tests are deterministic and need no API key."""

from __future__ import annotations

import asyncio
import json
from datetime import datetime, timedelta

import httpx
import pytest

from app import compiler
from app.engine import engine
from app.main import app

NIGHT0_COMPILED = {
    "R-ATO-02": {"when": {"all": [
        {"fact": "f.mins_since_sim_swap", "op": "lte", "value": 60},
        {"fact": "counterparty.is_new", "op": "eq", "value": True},
        {"any": [{"fact": "event.amount", "op": "gte", "value": 50000},
                 {"fact": "f.out_count_10m", "op": "gte", "value": 1}]}]},
        "decision": "DECLINE", "reason": "ACCOUNT_TAKEOVER", "freeze": True, "stop": True},
    "R-ATO-03": {"when": {"all": [
        {"fact": "f.failed_logins_45m", "op": "gte", "value": 2},
        {"fact": "f.mins_since_sim_swap", "op": "lte", "value": 60}]},
        "decision": "HOLD", "reason": "ACCOUNT_TAKEOVER", "freeze": False, "stop": False},
}
ENGLISH: dict[str, dict] = {}  # filled by test_night0 with the real texts


def fake_compile(text: str) -> dict:
    if text in ENGLISH:
        return ENGLISH[text]
    return json.loads(text)


@pytest.fixture(autouse=True)
def _isolate():
    engine.sessions.clear()
    compiler.COMPILE_OVERRIDE = fake_compile
    yield
    engine.sessions.clear()


def run(coro):
    return asyncio.run(coro)


# ---------------------------------------------------------------------------- builders
BASE = datetime.fromisoformat("2026-12-10T22:00:00+06:00")


def ts(minutes: float = 0) -> str:
    return (BASE + timedelta(seconds=round(minutes * 60))).isoformat()


def customer(cid="C-1", **kw) -> dict:
    c = {"id": cid, "segment": "SALARIED", "age_band": "26-35", "account_age_days": 1000,
         "last_active_days": 1, "avg_monthly_out": 30000, "home_geo": "Dhaka"}
    c.update(kw)
    return c


def rule(rid, when, decision="APPROVE", reason="NONE", stop=False, freeze=False, priority=10, enabled=True):
    compiled = {"when": when, "decision": decision, "reason": reason, "freeze": freeze, "stop": stop}
    return {"id": rid, "priority": priority, "enabled": enabled, "text": json.dumps(compiled)}


def ruleset(rules=(), default=("APPROVE", "NONE"), version="R-1"):
    return {"version": version, "default": {"decision": default[0], "reason": default[1]}, "rules": list(rules)}


def ev(sid, seq, type_, minute, **fields):
    e = {"session_id": sid, "seq": seq, "type": type_, "ts": ts(minute), "received_at": ts(minute)}
    e.update(fields)
    return e


def start(sid="S-1", accounts=None, rules=(), default=("APPROVE", "NONE"), cap=5, gap_ms=300):
    accounts = accounts or {"A-1": 100000}
    return ev(sid, 1, "SESSION_START", 0, config={
        "night_start": ts(0), "night_end": ts(300), "hold_capacity_per_hour": cap, "gap_timeout_ms": gap_ms,
        "accounts": [{"account_id": a, "customer_id": "C-" + a[2:], "balance": b} for a, b in accounts.items()],
        "rules": ruleset(rules, default)})


def transfer(sid, seq, minute, amount, cp="X-9", first_seen=None, rail="NPSB", acct="A-1", cust="C-1",
             device="D-1", geo="Dhaka", memo=None, **cust_kw):
    e = ev(sid, seq, "TRANSFER", minute, customer=customer(cust, **cust_kw), account_id=acct, amount=amount,
           rail=rail, device_id=device, geo=geo,
           counterparty={"account_id": cp, "bank": "Other Bank", "name": "Payee", "first_seen": first_seen})
    if memo is not None:
        e["memo"] = memo
    return e


def cashout(sid, seq, minute, amount, acct="A-1", cust="C-1", agent="AG-1", geo="Dhaka", memo=None):
    e = ev(sid, seq, "MFS_CASHOUT", minute, customer=customer(cust), account_id=acct, amount=amount,
           agent_id=agent, geo=geo)
    if memo is not None:
        e["memo"] = memo
    return e


def card(sid, seq, minute, amount, card_id="CARD-1", acct="A-1", cust="C-1"):
    return ev(sid, seq, "CARD_TXN", minute, customer=customer(cust), account_id=acct, amount=amount,
              card_id=card_id, merchant={"id": "M-1", "category": "GROCERY", "country": "BD"}, entry_mode="POS")


def bill(sid, seq, minute, amount, acct="A-1", cust="C-1"):
    return ev(sid, seq, "BILL_PAY", minute, customer=customer(cust), account_id=acct, amount=amount,
              biller_category="ELECTRICITY")


def salary(sid, seq, minute, amount, acct="A-1", cust="C-1"):
    return ev(sid, seq, "SALARY_CREDIT", minute, customer=customer(cust), account_id=acct, amount=amount,
              source="ACME")


def login(sid, seq, minute, success=False, cust="C-1", device="D-1", geo="Dhaka"):
    return ev(sid, seq, "LOGIN", minute, customer=customer(cust), device_id=device, geo=geo, success=success)


def sim_swap(sid, seq, minute, cust="C-1"):
    return ev(sid, seq, "SIM_SWAP", minute, customer=customer(cust))


def beneficiary_add(sid, seq, minute, account="X-9", cust="C-1"):
    return ev(sid, seq, "BENEFICIARY_ADD", minute, customer=customer(cust),
              beneficiary={"account_id": account, "bank": "Other Bank", "name": "Payee"})


def verdict(sid, seq, minute, ref_seq, v="FRAUD"):
    return ev(sid, seq, "ANALYST_VERDICT", minute, ref_seq=ref_seq, verdict=v)


def rules_update(sid, seq, minute, rules=(), default=("APPROVE", "NONE"), version="R-2"):
    return ev(sid, seq, "RULES_UPDATE", minute, rules=ruleset(rules, default, version))


def end(sid, seq, minute):
    return ev(sid, seq, "SESSION_END", minute)


# ---------------------------------------------------------------------------- client
class Client:
    def __init__(self):
        self.http = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")

    async def post(self, event) -> tuple[int, dict]:
        body = event if isinstance(event, (bytes, str)) else json.dumps(event)
        r = await self.http.post("/decide", content=body, headers={"content-type": "application/json"})
        return r.status_code, r.json()

    async def seq(self, *events) -> list[tuple[int, dict]]:
        return [await self.post(e) for e in events]

    async def close(self):
        await self.http.aclose()


async def with_client(fn):
    c = Client()
    try:
        return await fn(c)
    finally:
        await c.close()


def play(*events):
    """Send events one by one; return list of (status, body)."""
    return run(with_client(lambda c: c.seq(*events)))
