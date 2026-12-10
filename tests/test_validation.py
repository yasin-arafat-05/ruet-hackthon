"""Validation (7 marks): 400 error codes, Problem Statement §8.4."""

import time

import pytest

from app.engine import engine

from .conftest import (Client, ev, login, play, run, start, transfer, verdict, with_client)

S = "S-V"


def err(code):
    return {"error": code}


def test_malformed_json():
    async def go(c: Client):
        return [await c.post(b"{not json"), await c.post(b"[1,2]"), await c.post(b'"text"'), await c.post(b"")]
    for status, body in run(with_client(go)):
        assert (status, body) == (400, err("MALFORMED_JSON"))


@pytest.mark.parametrize("field", ["session_id", "seq", "type", "ts", "received_at"])
def test_missing_envelope_field(field):
    e = start(S)
    del e[field]
    assert play(e)[0] == (400, err("MISSING_FIELD"))


def test_null_counts_as_missing():
    e = start(S)
    e["ts"] = None
    assert play(e)[0] == (400, err("MISSING_FIELD"))


def test_unknown_type():
    assert play(ev(S, 1, "WIRE", 0))[0] == (400, err("UNKNOWN_TYPE"))


def test_unknown_session():
    assert play(login("S-NOPE", 2, 1))[0] == (400, err("UNKNOWN_SESSION"))


@pytest.mark.parametrize("amount", [0, -5, 1.5, "100", True])
def test_invalid_amount(amount):
    r = play(start(S), transfer(S, 2, 1, amount))
    assert r[1] == (400, err("INVALID_FIELD"))


@pytest.mark.parametrize("bad_ts", ["2026-12-10 22:01:00", "2026-12-10T22:01:00Z", "2026-13-10T22:01:00+06:00",
                                    "2026-12-10T22:01+06:00", 1733846460])
def test_malformed_timestamp(bad_ts):
    e = login(S, 2, 1)
    e["ts"] = bad_ts
    assert play(start(S), e)[1] == (400, err("INVALID_FIELD"))


def fresh(*events):
    engine.sessions.clear()
    return play(*events)


def test_unknown_rail_and_enums():
    t = transfer(S, 2, 1, 10)
    t["rail"] = "SWIFT"
    lg = login(S, 2, 1)
    lg["success"] = "yes"
    v = verdict(S, 2, 1, 1, "MAYBE")
    for bad in (t, lg, v):
        assert fresh(start(S), bad)[1] == (400, err("INVALID_FIELD"))


def test_unknown_account():
    t1 = transfer(S, 2, 1, 10, acct="A-404")
    t2 = transfer(S, 2, 1, 10, rail="INTERNAL", cp="A-404")
    t3 = transfer(S, 2, 1, 10, rail="INTERNAL", cp="X-1")
    for bad in (t1, t2, t3):
        assert fresh(start(S), bad)[1] == (400, err("UNKNOWN_ACCOUNT"))


def test_counterparty_first_seen_key_required_but_may_be_null():
    t = transfer(S, 2, 1, 10)
    del t["counterparty"]["first_seen"]
    assert fresh(start(S), t)[1] == (400, err("MISSING_FIELD"))
    assert fresh(start(S), transfer(S, 2, 1, 10, first_seen=None))[1][0] == 200


def test_memo_optional_but_typed():
    ok = transfer(S, 2, 1, 10)            # memo absent
    null = transfer(S, 2, 1, 10)
    null["memo"] = None
    bad = transfer(S, 2, 1, 10)
    bad["memo"] = 5
    assert fresh(start(S), ok)[1][0] == 200
    assert fresh(start(S), null)[1][0] == 200
    assert fresh(start(S), bad)[1] == (400, err("INVALID_FIELD"))


def test_unknown_extra_fields_are_ignored():
    t = transfer(S, 2, 1, 10)
    t["something_new"] = {"x": 1}
    assert play(start(S), t)[1][0] == 200


def test_invalid_event_does_not_take_its_turn():
    """A 400 is not stored; the valid event with the same seq is processed normally, without a gap wait."""
    bad = transfer(S, 2, 1, 0)

    async def go(c: Client):
        await c.post(start(S, gap_ms=1500))
        r1 = await c.post(bad)
        t0 = time.monotonic()
        r2 = await c.post(transfer(S, 2, 1, 100))
        r3 = await c.post(login(S, 3, 2))
        return r1, r2, r3, time.monotonic() - t0
    r1, r2, r3, elapsed = run(with_client(go))
    assert r1 == (400, err("INVALID_FIELD"))
    assert r2[0] == 200 and r2[1]["decision"] == "APPROVE" and r2[1]["balance_after"] == 99900
    assert r3[0] == 200
    assert elapsed < 1.0
