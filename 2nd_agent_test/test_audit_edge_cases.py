"""2nd-agent audit: edge cases that Night 0 does not cover.

Run from the repo root:
    PYTHONPATH=. pytest -q -p no:cacheprovider 2nd_agent_test/test_audit_edge_cases.py

Every assertion states what the SPEC requires. A failing test = a bug (see insights.md).
The LLM is replaced by `fake_compile` (rule text = compiled JSON), like tests/conftest.py.
"""
from __future__ import annotations

import asyncio
import json

import httpx
import pytest

from app import compiler
from app.engine import engine
from app.main import app
from tests.conftest import (bill, card, cashout, customer, end, ev, fake_compile, login, rule,
                            rules_update, salary, sim_swap, start, transfer, verdict)

ALLOWED = {200, 400, 409, 422}
TRUE = {"all": []}  # always-true condition


@pytest.fixture(autouse=True)
def _iso():
    engine.sessions.clear()
    compiler.COMPILE_OVERRIDE = fake_compile
    yield
    engine.sessions.clear()
    compiler.COMPILE_OVERRIDE = fake_compile


class C:
    def __init__(self):
        self.h = httpx.AsyncClient(transport=httpx.ASGITransport(app=app, raise_app_exceptions=False),
                                   base_url="http://t", timeout=30)

    async def post(self, e):
        body = e if isinstance(e, (bytes, str)) else json.dumps(e)
        r = await self.h.post("/decide", content=body, headers={"content-type": "application/json"})
        try:
            return r.status_code, r.json()
        except ValueError:
            return r.status_code, r.text


def arun(fn):
    async def go():
        c = C()
        try:
            return await fn(c)
        finally:
            await c.h.aclose()
    return asyncio.run(go())


def slow_compiler(delay):
    async def slow(text):
        await asyncio.sleep(delay)
        return json.loads(text)
    return slow


# =====================================================================================
# 1. CRITICAL: a duplicate that arrives while its original is IN FLIGHT (awaiting compile)
#    PS §6: "Answer a duplicate with exactly the response you gave that seq the first time"
# =====================================================================================
def test_duplicate_while_original_in_flight(monkeypatch):
    compiler.COMPILE_OVERRIDE = None
    monkeypatch.setattr(compiler, "compile_text", slow_compiler(1.0))
    r_hold = rule("R-H", TRUE, "HOLD", "ACCOUNT_TAKEOVER")

    async def f(c):
        assert (await c.post(start("S-DUP", rules=[r_hold], gap_ms=1500)))[0] == 200
        t = transfer("S-DUP", 2, 1, 1000)
        a = asyncio.create_task(c.post(t))
        await asyncio.sleep(0.2)            # original is now in flight, waiting for compile
        b = asyncio.create_task(c.post(t))  # grader's duplicate
        ra, rb = await a, await b
        # next event of the night, sent after both answers (2 s after the original's answer)
        rc = await c.post(login("S-DUP", 3, 2))
        return ra, rb, rc

    ra, rb, rc = arun(f)
    assert ra[0] == 200 and ra[1]["decision"] == "HOLD"
    assert rb == ra, f"duplicate must repeat the first answer, got {rb}"
    assert rc[0] == 200, f"seq 3 must be processed, got {rc}"


# =====================================================================================
# 2. CRITICAL: slow rule compilation -> 503 (status not allowed by PS §5.1)
# =====================================================================================
def test_slow_compile_never_returns_503(monkeypatch):
    compiler.COMPILE_OVERRIDE = None
    monkeypatch.setattr(compiler, "compile_text", slow_compiler(9.0))

    async def f(c):
        await c.post(start("S-SLOW", rules=[rule("R-1", TRUE, "DECLINE", "MULE_ACTIVITY")]))
        return await c.post(transfer("S-SLOW", 2, 1, 1000))

    st, body = arun(f)
    assert st in ALLOWED, f"got {st} {body}"


# =====================================================================================
# 3. Long run of lost seqs: each gap waited sequentially (6 x 1.5 s = 9 s > 8 s budget)
# =====================================================================================
def test_many_consecutive_lost_seqs_no_503():
    async def f(c):
        await c.post(start("S-GAP", gap_ms=1500))
        return await c.post(login("S-GAP", 8, 10))   # seqs 2..7 lost

    st, body = arun(f)
    assert st in ALLOWED, f"got {st} {body}"


# =====================================================================================
# 4. RL §1.8: after a failed RULES_UPDATE the previous ruleset stays in force (twice in a row)
# =====================================================================================
def test_two_failed_rules_updates_keep_last_good_ruleset():
    def comp(text):
        if "FAIL" in text:
            raise ValueError("cannot compile")
        return json.loads(text)
    compiler.COMPILE_OVERRIDE = comp
    good = rule("R-GOOD", TRUE, "DECLINE", "MULE_ACTIVITY", stop=True)
    bad = {"id": "R-BAD", "priority": 1, "enabled": True, "text": "FAIL"}

    async def f(c):
        out = [await c.post(start("S-CF", rules=[good]))]
        out.append(await c.post(rules_update("S-CF", 2, 1, rules=[bad])))
        out.append(await c.post(transfer("S-CF", 3, 2, 100)))
        out.append(await c.post(rules_update("S-CF", 4, 3, rules=[bad])))
        out.append(await c.post(transfer("S-CF", 5, 4, 100)))
        return out

    r = arun(f)
    assert r[2][1]["matched_rules"] == ["R-GOOD"], r[2]
    assert r[4][1]["matched_rules"] == ["R-GOOD"], f"2nd failed update lost the good ruleset: {r[4]}"


# =====================================================================================
# 5. Malformed-JSON variants (PS §8.4: body is not valid JSON -> 400 MALFORMED_JSON)
# =====================================================================================
@pytest.mark.parametrize("raw", [
    b'{"session_id":"S","seq":NaN}',            # NaN is not JSON (Python accepts it)
    b'{"a":Infinity}',
    b"[" * 50000 + b"]" * 50000,                 # deep nesting -> RecursionError?
    b"\xff\xfe{}",                               # invalid UTF-8
    b'"just a string"', b"42", b"null", b"[]", b"true",
])
def test_malformed_json(raw):
    st, body = arun(lambda c: c.post(raw))
    assert (st, body) == (400, {"error": "MALFORMED_JSON"}), (st, str(body)[:80])


# =====================================================================================
# 6. Validation matrix (PS §7, §8.4)
# =====================================================================================
def _base():
    return transfer("S-V", 2, 1, 100)


def _mut(path, value, delete=False):
    e = _base()
    cur = e
    for p in path[:-1]:
        cur = cur[p]
    if delete:
        del cur[path[-1]]
    else:
        cur[path[-1]] = value
    return e


VALIDATION = [
    ("amount bool", _mut(["amount"], True), "INVALID_FIELD"),
    ("amount float", _mut(["amount"], 100.0), "INVALID_FIELD"),
    ("amount str", _mut(["amount"], "100"), "INVALID_FIELD"),
    ("amount 0", _mut(["amount"], 0), "INVALID_FIELD"),
    ("amount neg", _mut(["amount"], -5), "INVALID_FIELD"),
    ("amount null", _mut(["amount"], None), "MISSING_FIELD"),
    ("amount absent", _mut(["amount"], None, True), "MISSING_FIELD"),
    ("rail lower", _mut(["rail"], "npsb"), "INVALID_FIELD"),
    ("ts Z", _mut(["ts"], "2026-12-10T22:01:00Z"), "INVALID_FIELD"),
    ("ts millis", _mut(["ts"], "2026-12-10T22:01:00.000+06:00"), "INVALID_FIELD"),
    ("ts +05:00", _mut(["ts"], "2026-12-10T22:01:00+05:00"), "INVALID_FIELD"),
    ("received_at bad", _mut(["received_at"], "yesterday"), "INVALID_FIELD"),
    ("seq bool", _mut(["seq"], True), "INVALID_FIELD"),
    ("seq str", _mut(["seq"], "2"), "INVALID_FIELD"),
    ("first_seen absent", _mut(["counterparty", "first_seen"], None, True), "MISSING_FIELD"),
    ("first_seen bad date", _mut(["counterparty", "first_seen"], "2026-02-30"), "INVALID_FIELD"),
    ("cp bank null", _mut(["counterparty", "bank"], None), "MISSING_FIELD"),
    ("segment bad", _mut(["customer", "segment"], "VIP"), "INVALID_FIELD"),
    ("age_band bad", _mut(["customer", "age_band"], "60"), "INVALID_FIELD"),
    ("customer absent", _mut(["customer"], None, True), "MISSING_FIELD"),
    ("type unknown", _mut(["type"], "REFUND"), "UNKNOWN_TYPE"),
    ("unknown account", _mut(["account_id"], "A-404"), "UNKNOWN_ACCOUNT"),
    ("internal cp unknown", dict(_mut(["counterparty", "account_id"], "A-404"), rail="INTERNAL"), "UNKNOWN_ACCOUNT"),
    ("unknown session", _mut(["session_id"], "S-NOPE"), "UNKNOWN_SESSION"),
    ("memo int", _mut(["memo"], 5), "INVALID_FIELD"),
]


@pytest.mark.parametrize("name,event,code", VALIDATION, ids=[v[0] for v in VALIDATION])
def test_validation(name, event, code):
    async def f(c):
        await c.post(start("S-V"))
        r = await c.post(event)
        ok = await c.post(_base())          # 400 must not take seq 2's turn
        return r, ok
    (st, body), ok = arun(f)
    assert (st, body) == (400, {"error": code})
    assert ok[0] == 200 and ok[1]["decision"] == "APPROVE"


def test_extra_fields_and_memo_null_ok():
    e = _base()
    e["memo"] = None
    e["weird_extra"] = {"x": [1, 2]}
    e["customer"]["extra"] = 1

    async def f(c):
        await c.post(start("S-V"))
        return await c.post(e)
    assert arun(f)[0] == 200


def test_other_types_validation():
    async def f(c):
        await c.post(start("S-T"))
        out = {}
        e = login("S-T", 2, 1)
        e["success"] = "false"
        out["login success str"] = await c.post(e)
        e = verdict("S-T", 2, 1, 1, "fraud")
        out["verdict lower"] = await c.post(e)
        e = card("S-T", 2, 1, 50)
        e["entry_mode"] = "CHIP"
        out["entry_mode"] = await c.post(e)
        e = card("S-T", 2, 1, 50)
        e["merchant"] = None
        out["merchant null"] = await c.post(e)
        e = verdict("S-T", 2, 1, "1")
        out["ref_seq str"] = await c.post(e)
        return out
    out = arun(f)
    assert out["login success str"] == (400, {"error": "INVALID_FIELD"})
    assert out["verdict lower"] == (400, {"error": "INVALID_FIELD"})
    assert out["entry_mode"] == (400, {"error": "INVALID_FIELD"})
    assert out["merchant null"] == (400, {"error": "MISSING_FIELD"})
    assert out["ref_seq str"] == (400, {"error": "INVALID_FIELD"})


# =====================================================================================
# 7. Ordering / idempotency
# =====================================================================================
def test_given_up_then_late_copy_is_stale_and_payload_mismatch():
    async def f(c):
        await c.post(start("S-O", gap_ms=300))
        r3 = await c.post(login("S-O", 3, 2))           # seq 2 lost -> given up after 300 ms
        r2 = await c.post(login("S-O", 2, 1))           # late copy
        mm = await c.post(login("S-O", 3, 2, success=True))
        dup = await c.post(login("S-O", 3, 2))
        return r3, r2, mm, dup
    r3, r2, mm, dup = arun(f)
    assert r3[0] == 200
    assert r2 == (409, {"error": "STALE_SEQ"})
    assert mm == (409, {"error": "PAYLOAD_MISMATCH"})
    assert dup == r3


def test_duplicate_repeats_first_answer_after_rules_change():
    r1 = rule("R-1", TRUE, "HOLD", "MULE_ACTIVITY")

    async def f(c):
        await c.post(start("S-I", rules=[r1]))
        a = await c.post(transfer("S-I", 2, 1, 100))
        await c.post(rules_update("S-I", 3, 2, rules=[]))
        b = await c.post(transfer("S-I", 2, 1, 100))
        return a, b
    a, b = arun(f)
    assert a == b and a[1]["decision"] == "HOLD"


# =====================================================================================
# 8. Ledger: hold capacity, internal transfers, verdicts, freeze, steps 2/3
# =====================================================================================
def test_hold_capacity_and_verdicts_internal():
    r1 = rule("R-H", TRUE, "HOLD", "MULE_ACTIVITY")

    async def f(c):
        o = [await c.post(start("S-L", accounts={"A-1": 1000, "A-2": 0}, rules=[r1], cap=1))]
        o.append(await c.post(transfer("S-L", 2, 1, 100, cp="A-2", rail="INTERNAL")))   # HOLD
        o.append(await c.post(transfer("S-L", 3, 2, 100, cp="A-2", rail="INTERNAL")))   # cap -> APPROVE
        o.append(await c.post(verdict("S-L", 4, 3, 2, "LEGIT")))                         # capture -> credit A-2
        o.append(await c.post(verdict("S-L", 5, 4, 2, "FRAUD")))                         # already resolved
        o.append(await c.post(ev("S-L", 6, "SALARY_CREDIT", 5, customer=customer("C-2"), account_id="A-2",
                                 amount=1, source="X")))
        o.append(await c.post(transfer("S-L", 7, 61, 100, cp="A-2", rail="INTERNAL")))  # new hour -> HOLD
        return o
    o = arun(f)
    assert o[1][1]["decision"] == "HOLD" and o[1][1]["balance_after"] == 900
    assert o[2][1]["decision"] == "APPROVE" and o[2][1]["reason_codes"] == ["HOLD_CAPACITY_EXCEEDED"]
    assert o[2][1]["matched_rules"] == ["R-H"] and o[2][1]["balance_after"] == 800
    assert o[3][1] == {"decision": "ACK", "reason_codes": ["NONE"], "matched_rules": [], "actions": []}
    assert o[5][1]["balance_after"] == 100 + 100 + 1    # approved internal + captured hold + salary
    assert o[6][1]["decision"] == "HOLD"


def test_freeze_frozen_and_funds_steps():
    r1 = rule("R-F", {"fact": "event.amount", "op": "gte", "value": 500}, "DECLINE", "ACCOUNT_TAKEOVER",
              freeze=True, stop=True)

    async def f(c):
        o = [await c.post(start("S-Z", accounts={"A-1": 1000}, rules=[r1]))]
        o.append(await c.post(transfer("S-Z", 2, 1, 5000)))     # insufficient (step 3 before rules)
        o.append(await c.post(transfer("S-Z", 3, 2, 600)))      # decline + freeze
        o.append(await c.post(transfer("S-Z", 4, 3, 10)))       # frozen
        o.append(await c.post(salary("S-Z", 5, 4, 50)))         # credit into frozen
        o.append(await c.post(transfer("S-Z", 6, 5, 1000)))     # frozen beats funds
        return o
    o = arun(f)
    assert o[1][1]["reason_codes"] == ["INSUFFICIENT_FUNDS"] and o[1][1]["matched_rules"] == []
    assert o[1][1]["balance_after"] == 1000 and not o[1][1].get("facts")
    assert o[2][1]["actions"] == [{"type": "FREEZE", "account_id": "A-1"}]
    assert o[3][1]["reason_codes"] == ["ACCOUNT_FROZEN"] and o[3][1]["balance_after"] == 1000
    assert o[4][1]["decision"] == "APPROVE" and o[4][1]["balance_after"] == 1050
    assert o[5][1]["reason_codes"] == ["ACCOUNT_FROZEN"]


def test_fraud_verdict_marks_payee_even_if_declined():
    rd = rule("R-D", {"fact": "event.amount", "op": "gte", "value": 900}, "DECLINE", "MULE_ACTIVITY")
    rc = rule("R-C", {"fact": "counterparty.confirmed_fraud", "op": "eq", "value": True}, "HOLD",
              "MULE_ACTIVITY", priority=5)

    async def f(c):
        await c.post(start("S-FP", rules=[rd, rc]))
        a = await c.post(transfer("S-FP", 2, 1, 950, cp="X-BAD"))
        await c.post(verdict("S-FP", 3, 2, 2, "FRAUD"))
        b = await c.post(transfer("S-FP", 4, 3, 10, cp="X-BAD"))
        return a, b
    a, b = arun(f)
    assert a[1]["decision"] == "DECLINE"
    assert b[1]["facts"]["counterparty.confirmed_fraud"] is True and b[1]["matched_rules"] == ["R-C"]


# =====================================================================================
# 9. Operator / type traps (RL §1.4)
# =====================================================================================
def test_type_traps():
    rules = [
        rule("A-eq1", {"fact": "counterparty.is_new", "op": "eq", "value": 1}, "DECLINE", "NONE"),
        rule("B-inTrue", {"fact": "txn.hour", "op": "in", "value": [True, "22"]}, "DECLINE", "NONE"),
        rule("C-neqMissing", {"fact": "f.card_max_30m", "op": "neq", "value": 5}, "DECLINE", "NONE"),
        rule("D-notNotIn", {"not": {"fact": "event.memo", "op": "not_in", "value": ["x"]}}, "HOLD", "NONE"),
        rule("E-emptyAny", {"any": []}, "DECLINE", "NONE"),
        rule("F-ca-empty-str", {"fact": "event.geo", "op": "contains_any", "value": [""]}, "HOLD", "NONE"),
        rule("G-gt-bool", {"fact": "counterparty.is_new", "op": "gte", "value": 0}, "DECLINE", "NONE"),
        rule("H-undefined", {"fact": "f.out_count_45m", "op": "is_missing"}, "HOLD", "NONE"),
        rule("I-bangla", {"fact": "event.memo", "op": "contains_any", "value": ["বোনাস"]}, "HOLD", "NONE"),
    ]

    async def f(c):
        await c.post(start("S-TT", rules=rules))
        e = transfer("S-TT", 2, 1, 100, memo="ফ্রি বোনাস")
        return await c.post(e)
    st, b = arun(f)
    # D: memo present and not in ["x"] -> not_in true -> not -> false (correct)
    assert b["matched_rules"] == ["F-ca-empty-str", "H-undefined", "I-bangla"], b
    assert "f.out_count_45m" not in b["facts"] or b["facts"]["f.out_count_45m"] is None
    assert b["facts"]["f.card_max_30m"] is None


# =====================================================================================
# 10. Features: last_memo does not skip back; include-current features
# =====================================================================================
def test_features_edge():
    rules = [rule("R-x", {"any": [
        {"fact": "f.last_memo", "op": "is_missing"}, {"fact": "f.last_out_memo", "op": "is_missing"},
        {"fact": "f.agents_90m", "op": "gte", "value": 99}, {"fact": "f.cash_max_45m", "op": "gte", "value": 0},
        {"fact": "f.out_sum_30m_inc", "op": "gte", "value": 0}, {"fact": "f.cp_senders_30m", "op": "gte", "value": 0},
        {"fact": "f.cash_count_60m", "op": "gte", "value": 0}, {"fact": "f.out_new_sum_90m", "op": "gte", "value": 0},
        {"fact": "counterparty.mins_since_beneficiary_add", "op": "gte", "value": 0},
        {"fact": "counterparty.first_seen_days", "op": "gte", "value": 0},
        {"fact": "txn.amount_pct_of_monthly_avg", "op": "gte", "value": 0},
        {"fact": "txn.geo_is_home", "op": "eq", "value": True}]}, "APPROVE", "NONE")]

    async def f(c):
        await c.post(start("S-FE", accounts={"A-1": 10**6}, rules=rules))
        await c.post(transfer("S-FE", 2, 0, 100, memo="old memo", first_seen=None))
        await c.post(cashout("S-FE", 3, 1, 300, agent="AG-1", memo="cash memo"))
        await c.post(transfer("S-FE", 4, 2, 200, first_seen="2026-01-01"))            # no memo
        await c.post(ev("S-FE", 5, "BENEFICIARY_ADD", 3, customer=customer(),
                        beneficiary={"account_id": "X-9", "bank": "b", "name": "n"}))
        return await c.post(transfer("S-FE", 6, 10, 400, first_seen="2026-12-09", geo="Dhaka"))
    st, b = arun(f)
    fx = b["facts"]
    assert fx["f.last_memo"] is None            # latest transfer has no memo -> missing
    assert fx["f.last_out_memo"] is None
    assert fx["f.agents_90m"] == 1              # earlier cash-out of the same account counts
    assert fx["f.cash_max_45m"] == 300
    assert fx["f.out_sum_30m_inc"] == 100 + 300 + 200 + 400
    assert fx["f.cp_senders_30m"] == 1
    assert fx["f.cash_count_60m"] == 1
    assert fx["f.out_new_sum_90m"] == 100
    assert fx["counterparty.mins_since_beneficiary_add"] == 7
    assert fx["counterparty.first_seen_days"] == 1
    assert fx["txn.amount_pct_of_monthly_avg"] == 1     # floor(400*100/30000)
    assert fx["txn.geo_is_home"] is True


# =====================================================================================
# 11. Concurrency: burst of 30 on one account + two nights in parallel
# =====================================================================================
def test_burst_30_no_double_spend_and_isolation():
    async def f(c):
        await c.post(start("S-B1", accounts={"A-1": 100000}, gap_ms=1500))
        await c.post(start("S-B2", accounts={"A-1": 100000}, gap_ms=1500))
        tasks = [c.post(transfer("S-B1", s, s, 10000)) for s in range(31, 1, -1)]
        tasks += [c.post(transfer("S-B2", s, s, 50000)) for s in range(2, 5)]
        return await asyncio.gather(*tasks)
    res = arun(f)
    b1, b2 = res[:30], res[30:]
    assert sum(r[1]["decision"] == "APPROVE" for r in b1) == 10
    assert sorted(r[1]["balance_after"] for r in b1)[0] == 0
    assert [r[1]["decision"] for r in b2] == ["APPROVE", "APPROVE", "DECLINE"]


# =====================================================================================
# 12. Round 2: the new compile budget / fallback code
# =====================================================================================
def test_rush_right_after_slow_rules_update(monkeypatch):
    """30 concurrent money events while a RULES_UPDATE compiles for 9 s: every answer < 8 s,
    allowed status, no double spend, and later events use the new rules once compiled."""
    import time as _t
    compiler.COMPILE_OVERRIDE = None
    calls = {"n": 0}

    async def comp(text):
        calls["n"] += 1
        if "R-NEW" in text:
            await asyncio.sleep(9)
        return json.loads(text)
    monkeypatch.setattr(compiler, "compile_text", comp)
    old = rule("R-OLD", TRUE, "HOLD", "MULE_ACTIVITY")
    new = {"id": "R-NEW", "priority": 1, "enabled": True,
           "text": json.dumps({"when": TRUE, "decision": "DECLINE", "reason": "MULE_ACTIVITY", "freeze": False,
                               "stop": True, "_tag": "R-NEW"})}

    async def f(c):
        await c.post(start("S-RS", accounts={"A-1": 100000}, rules=[old], cap=100, gap_ms=1500))
        await c.post(transfer("S-RS", 2, 1, 1))                 # old ruleset compiled + cached
        await c.post(rules_update("S-RS", 3, 2, rules=[new]))
        t0 = _t.monotonic()
        res = await asyncio.gather(*[c.post(transfer("S-RS", s, s, 10000)) for s in range(33, 3, -1)])
        dt = _t.monotonic() - t0
        await asyncio.sleep(4)                                   # compile finishes
        later = await c.post(transfer("S-RS", 34, 40, 1))
        return res, dt, later
    res, dt, later = arun(f)
    assert dt < 8, dt
    assert {r[0] for r in res} <= ALLOWED
    held = sum(r[1]["decision"] in ("APPROVE", "HOLD") for r in res)
    assert held <= 10                                             # 99999 left -> at most 9-10 reservations
    assert later[1]["matched_rules"] == ["R-NEW"], later


def test_duplicate_of_fallback_answer_is_identical(monkeypatch):
    compiler.COMPILE_OVERRIDE = None

    async def comp(text):
        await asyncio.sleep(7)
        return json.loads(text)
    monkeypatch.setattr(compiler, "compile_text", comp)

    async def f(c):
        await c.post(start("S-FD", rules=[rule("R-1", TRUE, "HOLD", "MULE_ACTIVITY")]))
        a = await c.post(transfer("S-FD", 2, 1, 100))            # fallback (default) after 6 s
        await asyncio.sleep(2)                                    # compile done now
        b = await c.post(transfer("S-FD", 2, 1, 100))
        return a, b
    a, b = arun(f)
    assert a == b
