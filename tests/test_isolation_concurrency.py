"""Isolation (6 marks) and Concurrency (12 marks)."""

import asyncio
import random

from .conftest import Client, login, rule, run, start, transfer, with_client


def test_sessions_are_isolated():
    """Same account ids and seqs in two nights: balances, rules and history never mix."""
    hold_all = [rule("R", {"all": []}, "HOLD", "MULE_ACTIVITY")]

    async def go(c: Client):
        await c.post(start("S-A", accounts={"A-1": 1000}, rules=hold_all))
        await c.post(start("S-B", accounts={"A-1": 50}))
        await c.post(login("S-A", 2, 1, success=False))
        a = await c.post(transfer("S-A", 3, 2, 100))
        b = await c.post(transfer("S-B", 2, 2, 100))
        b2 = await c.post(transfer("S-B", 3, 3, 10))
        return a, b, b2
    a, b, b2 = run(with_client(go))
    assert a[1]["decision"] == "HOLD" and a[1]["balance_after"] == 900
    assert b[1]["reason_codes"] == ["INSUFFICIENT_FUNDS"] and b[1]["balance_after"] == 50
    assert b2[1]["decision"] == "APPROVE" and b2[1]["balance_after"] == 40


def test_rush_hour_never_overspends():
    """30 withdrawals of 100 from 1000 arrive at once (shuffled): exactly 10 approved, never negative."""
    async def go(c: Client):
        await c.post(start("S-RUSH", accounts={"A-1": 1000}, gap_ms=1500))
        events = [transfer("S-RUSH", seq, 1 + seq / 60, 100) for seq in range(2, 32)]
        random.Random(7).shuffle(events)
        return await asyncio.gather(*(c.post(e) for e in events)), events
    results, events = run(with_client(go))
    by_seq = {e["seq"]: r[1] for e, r in zip(events, results)}
    decisions = [by_seq[s]["decision"] for s in range(2, 32)]
    assert decisions == ["APPROVE"] * 10 + ["DECLINE"] * 20
    assert [by_seq[s]["balance_after"] for s in range(2, 12)] == list(range(900, -1, -100))
    assert all(by_seq[s]["balance_after"] == 0 for s in range(12, 32))


def test_many_nights_at_once():
    async def go(c: Client):
        async def night(i):
            sid = f"S-N{i}"
            await c.post(start(sid, accounts={"A-1": 500}))
            return await asyncio.gather(*(c.post(transfer(sid, s, s, 100)) for s in range(2, 8)))
        return await asyncio.gather(*(night(i) for i in range(10)))
    for night in run(with_client(go)):
        assert [r[1]["decision"] for r in night] == ["APPROVE"] * 5 + ["DECLINE"]
