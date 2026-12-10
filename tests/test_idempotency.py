"""Idempotency (9 marks): duplicates repeat the first answer; changed payload -> 409."""

import asyncio

from .conftest import Client, login, play, rule, rules_update, run, start, transfer, with_client

S = "S-I"
BIG = {"fact": "event.amount", "op": "gte", "value": 500}


def test_duplicate_gets_identical_answer():
    t = transfer(S, 2, 1, 1000)
    r = play(start(S, rules=[rule("R1", BIG, "HOLD", "MULE_ACTIVITY")]), t, t)
    assert r[1] == r[2]
    assert r[1][1]["decision"] == "HOLD"


def test_duplicate_after_rules_changed_repeats_old_answer():
    t = transfer(S, 2, 1, 1000)
    r = play(start(S, rules=[rule("R1", BIG, "HOLD", "MULE_ACTIVITY")]), t,
             rules_update(S, 3, 2, [rule("R2", BIG, "DECLINE", "ACCOUNT_TAKEOVER")]), t)
    assert r[3] == r[1]


def test_duplicate_does_not_apply_money_twice():
    t = transfer(S, 2, 1, 1000)
    r = play(start(S), t, t, transfer(S, 3, 2, 1))
    assert r[3][1]["balance_after"] == 100000 - 1000 - 1


def test_changed_payload_is_payload_mismatch_and_changes_nothing():
    r = play(start(S), transfer(S, 2, 1, 1000), transfer(S, 2, 1, 5000), transfer(S, 3, 2, 1))
    assert r[2] == (409, {"error": "PAYLOAD_MISMATCH"})
    assert r[3][1]["balance_after"] == 100000 - 1000 - 1


def test_received_at_alone_does_not_make_a_mismatch():
    t = transfer(S, 2, 1, 1000)
    t2 = dict(t, received_at="2026-12-10T22:05:00+06:00")
    r = play(start(S), t, t2)
    assert r[2] == r[1]


def test_duplicate_session_start():
    s = start(S)
    r = play(s, s)
    assert r[0] == r[1] == (200, {"decision": "ACK", "reason_codes": ["NONE"], "matched_rules": [], "actions": []})
    other = start(S, accounts={"A-1": 5})
    assert play(s, other)[1] == (409, {"error": "PAYLOAD_MISMATCH"})


def test_duplicate_while_still_buffered():
    """Seq 3 arrives twice while seq 2 is still missing: both copies get one answer, money moves once."""
    t3 = transfer(S, 3, 2, 1000)

    async def go(c: Client):
        await c.post(start(S, gap_ms=1000))
        a = asyncio.create_task(c.post(t3))
        b = asyncio.create_task(c.post(t3))
        await asyncio.sleep(0.05)
        await c.post(login(S, 2, 1))
        return await a, await b, await c.post(transfer(S, 4, 3, 1))
    a, b, after = run(with_client(go))
    assert a == b and a[1]["balance_after"] == 99000
    assert after[1]["balance_after"] == 98999
