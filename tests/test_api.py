"""Contract tests for the skeleton. They run without Redis/Postgres (in-memory fallback)."""

import json
import uuid

import pytest
from fastapi.testclient import TestClient

from app.main import app

ACK = {"decision": "ACK", "reason_codes": ["NONE"], "matched_rules": [], "actions": []}


@pytest.fixture()
def client():
    with TestClient(app) as c:
        yield c


def start(client, balance=1000):
    sid = f"S-{uuid.uuid4().hex[:6]}"
    ev = {"session_id": sid, "seq": 1, "type": "SESSION_START", "ts": "2026-12-10T22:30:00+06:00",
          "received_at": "2026-12-10T22:30:00+06:00",
          "config": {"accounts": [{"account_id": "A-1", "customer_id": "C-1", "balance": balance}],
                     "rules": {"version": "R", "default": {"decision": "APPROVE", "reason": "NONE"}, "rules": []}}}
    r = client.post("/decide", json=ev)
    assert r.status_code == 200 and r.json() == ACK
    return sid


def money(sid, seq, type_, amount):
    return {"session_id": sid, "seq": seq, "type": type_, "ts": "2026-12-10T22:40:00+06:00",
            "received_at": "2026-12-10T22:40:00+06:00", "account_id": "A-1", "amount": amount,
            "customer": {"id": "C-1"}}


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200 and r.json() == {"status": "ok"}


def test_malformed_json(client):
    r = client.post("/decide", content=b"{not json", headers={"content-type": "application/json"})
    assert r.status_code == 400 and r.json() == {"error": "MALFORMED_JSON"}
    r = client.post("/decide", content=json.dumps([1, 2]))
    assert r.json() == {"error": "MALFORMED_JSON"}


def test_unknown_type_and_session(client):
    r = client.post("/decide", json={"session_id": "x", "seq": 2, "type": "NOPE", "ts": "t"})
    assert r.status_code == 400 and r.json() == {"error": "UNKNOWN_TYPE"}
    r = client.post("/decide", json={"session_id": "never", "seq": 2, "type": "LOGIN", "ts": "t"})
    assert r.status_code == 400 and r.json() == {"error": "UNKNOWN_SESSION"}


def test_missing_field(client):
    r = client.post("/decide", json={"session_id": "x", "type": "LOGIN", "ts": "t"})
    assert r.status_code == 400 and r.json() == {"error": "MISSING_FIELD"}


def test_money_and_idempotency(client):
    sid = start(client, balance=1000)
    r = client.post("/decide", json=money(sid, 2, "SALARY_CREDIT", 500))
    assert r.json()["decision"] == "APPROVE" and r.json()["balance_after"] == 1500

    ev = money(sid, 3, "TRANSFER", 2000)
    first = client.post("/decide", json=ev).json()
    assert first["reason_codes"] == ["INSUFFICIENT_FUNDS"]
    # duplicate -> same answer
    assert client.post("/decide", json=ev).json() == first
    # same seq, different payload -> 409
    r = client.post("/decide", json=money(sid, 3, "TRANSFER", 10))
    assert r.status_code == 409 and r.json() == {"error": "PAYLOAD_MISMATCH"}
