#!/usr/bin/env python3
"""One-command check that the live rule compiler (LLM) works.

    python3 scripts/llm_smoke.py https://yasin.eastasia.cloudapp.azure.com

Sends a fresh night: SESSION_START with one English rule, a SIM swap, then a transfer
10 minutes later. If the LLM compiled the rule, the transfer is HELD. Costs 1 LLM call
the first time (the rule text is cached afterwards).
"""
import json
import sys
import time
import urllib.error
import urllib.request
import uuid

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8000").rstrip("/")
SID = "S-SMOKE-" + uuid.uuid4().hex[:8]
T = "2026-12-10T22:{:02d}:00+06:00"
CUST = {"id": "C-1", "segment": "SALARIED", "age_band": "26-35", "account_age_days": 1460,
        "last_active_days": 1, "avg_monthly_out": 30000, "home_geo": "Dhaka"}
RULE = ("If the customer's SIM was swapped 60 minutes ago or less, hold it for the analysts "
        "as an account takeover, and keep checking the rest.")


def post(ev):
    req = urllib.request.Request(BASE + "/decide", data=json.dumps(ev).encode(), method="POST",
                                 headers={"Content-Type": "application/json"})
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            status, body = r.status, json.load(r)
    except urllib.error.HTTPError as e:
        status, body = e.code, json.load(e)
    return status, body, time.perf_counter() - t0


def ev(seq, type_, minute, **kw):
    return {"session_id": SID, "seq": seq, "type": type_, "ts": T.format(minute),
            "received_at": T.format(minute), **kw}


steps = [
    ev(1, "SESSION_START", 0, config={
        "night_start": T.format(0), "night_end": "2026-12-11T04:00:00+06:00",
        "hold_capacity_per_hour": 5, "gap_timeout_ms": 1500,
        "accounts": [{"account_id": "A-1", "customer_id": "C-1", "balance": 80000}],
        "rules": {"version": "R-1", "default": {"decision": "APPROVE", "reason": "NONE"},
                  "rules": [{"id": "R-1", "priority": 10, "enabled": True, "text": RULE}]}}),
    ev(2, "SIM_SWAP", 10, customer=CUST),
    ev(3, "TRANSFER", 20, customer=CUST, account_id="A-1", amount=1000, rail="NPSB", device_id="D-1",
       geo="Dhaka", counterparty={"account_id": "X-9", "bank": "Other Bank", "name": "Payee", "first_seen": None}),
]
print(f"{BASE}  session {SID}\nrule: {RULE}\n")
for e in steps:
    status, body, dt = post(e)
    print(f"seq {e['seq']} {e['type']:<14} {status}  {dt*1000:.0f} ms  {json.dumps(body)}")

want = {"decision": "HOLD", "reason_codes": ["ACCOUNT_TAKEOVER"], "matched_rules": ["R-1"],
        "balance_after": 79000, "facts": {"f.mins_since_sim_swap": 10}}
ok = status == 200 and all(body.get(k) == v for k, v in want.items())
print("\nLLM compiler WORKS" if ok else f"\nLLM compiler NOT working. Expected {json.dumps(want)}")
try:
    with urllib.request.urlopen(BASE + "/ready", timeout=10) as r:
        print("ready.llm:", json.dumps(json.load(r).get("llm")))
except urllib.error.HTTPError as e:
    print("ready.llm:", json.dumps(json.load(e).get("llm")))
sys.exit(0 if ok else 1)
