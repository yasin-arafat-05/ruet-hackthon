"""Out-of-order handling (12 marks): reorder by seq, gap timeout, STALE_SEQ."""

import asyncio
import time

from .conftest import Client, login, rule, run, start, transfer, with_client

S = "S-O"
FAILS = {"fact": "f.failed_logins_30m", "op": "gte", "value": 1}
R = [rule("R-F", FAILS, "HOLD", "ACCOUNT_TAKEOVER")]


def test_reversed_wave_is_processed_in_seq_order():
    """Seq 3 (transfer) arrives before seq 2 (failed login); the transfer must still see the login."""
    async def go(c: Client):
        await c.post(start(S, rules=R, gap_ms=1500))
        t3 = asyncio.create_task(c.post(transfer(S, 3, 5, 100)))
        await asyncio.sleep(0.05)
        r2 = await c.post(login(S, 2, 1, success=False))
        return r2, await t3
    r2, r3 = run(with_client(go))
    assert r2[1]["decision"] == "ACK"
    assert r3[1]["decision"] == "HOLD"
    assert r3[1]["facts"] == {"f.failed_logins_30m": 1}


def test_lost_event_is_given_up_after_gap_timeout():
    async def go(c: Client):
        await c.post(start(S, rules=R, gap_ms=300))
        t0 = time.monotonic()
        r3 = await c.post(transfer(S, 3, 5, 100))          # seq 2 never arrives
        waited = time.monotonic() - t0
        late = await c.post(login(S, 2, 1, success=False))  # late copy
        late_again = await c.post(login(S, 2, 1, success=False))
        r4 = await c.post(transfer(S, 4, 6, 100))
        return r3, waited, late, late_again, r4
    r3, waited, late, late_again, r4 = run(with_client(go))
    assert 0.25 <= waited < 2.0
    assert r3[1]["decision"] == "APPROVE" and r3[1]["facts"] == {"f.failed_logins_30m": 0}
    assert late == late_again == (409, {"error": "STALE_SEQ"})
    assert r4[1]["facts"] == {"f.failed_logins_30m": 0}   # the late login never entered history


def test_missing_event_arriving_within_gap_is_used():
    async def go(c: Client):
        await c.post(start(S, rules=R, gap_ms=1500))
        t3 = asyncio.create_task(c.post(transfer(S, 3, 5, 100)))
        await asyncio.sleep(0.5)
        await c.post(login(S, 2, 1, success=False))
        return await t3
    r3 = run(with_client(go))
    assert r3[1]["decision"] == "HOLD"


def test_full_shuffled_wave():
    """Seqs 2..6 arrive in reverse within 100 ms; balances follow seq order."""
    async def go(c: Client):
        await c.post(start(S, accounts={"A-1": 250}, gap_ms=1500))
        tasks = []
        for seq in (6, 5, 4, 3, 2):
            tasks.append(asyncio.create_task(c.post(transfer(S, seq, seq, 100))))
            await asyncio.sleep(0.02)
        return {seq: await t for seq, t in zip((6, 5, 4, 3, 2), tasks)}
    r = run(with_client(go))
    assert [r[s][1]["decision"] for s in (2, 3, 4, 5, 6)] == ["APPROVE", "APPROVE", "DECLINE", "DECLINE", "DECLINE"]
    assert [r[s][1]["balance_after"] for s in (2, 3, 4, 5, 6)] == [150, 50, 50, 50, 50]
    assert r[4][1]["reason_codes"] == ["INSUFFICIENT_FUNDS"]


def test_two_consecutive_lost_events():
    async def go(c: Client):
        await c.post(start(S, gap_ms=200))
        t0 = time.monotonic()
        r = await c.post(transfer(S, 4, 5, 100))   # seq 2 and 3 lost
        return r, time.monotonic() - t0
    r, waited = run(with_client(go))
    assert r[0] == 200 and r[1]["balance_after"] == 99900
    assert waited < 1.5
