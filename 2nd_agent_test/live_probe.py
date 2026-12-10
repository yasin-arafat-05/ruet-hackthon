#!/usr/bin/env python3
"""Live probes (no LLM needed: rulesets with zero rules). Stdlib only.

    python 2nd_agent_test/live_probe.py [URL]
"""
from __future__ import annotations

import json
import sys
import threading
import time
import urllib.error
import urllib.request
import uuid

URL = sys.argv[1] if len(sys.argv) > 1 else "https://yasin.eastasia.cloudapp.azure.com"


def post(ev):
    data = ev if isinstance(ev, bytes) else json.dumps(ev).encode()
    req = urllib.request.Request(URL + "/decide", data=data, method="POST",
                                 headers={"Content-Type": "application/json"})
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=8) as r:
            st, raw = r.status, r.read()
    except urllib.error.HTTPError as e:
        st, raw = e.code, e.read()
    except Exception as e:
        return 0, repr(e), time.perf_counter() - t0
    try:
        return st, json.loads(raw), time.perf_counter() - t0
    except ValueError:
        return st, raw[:80], time.perf_counter() - t0


def T(m):
    h, mm = divmod(22 * 60 + m, 60)
    return f"2026-12-10T{h:02d}:{mm:02d}:00+06:00"


CUST = {"id": "C-1", "segment": "SALARIED", "age_band": "26-35", "account_age_days": 100,
        "last_active_days": 1, "avg_monthly_out": 30000, "home_geo": "Dhaka"}


def start(sid, bal=100000, gap=1500):
    return {"session_id": sid, "seq": 1, "type": "SESSION_START", "ts": T(0), "received_at": T(0),
            "config": {"night_start": T(0), "night_end": "2026-12-11T04:00:00+06:00", "hold_capacity_per_hour": 5,
                       "gap_timeout_ms": gap, "accounts": [{"account_id": "A-1", "customer_id": "C-1", "balance": bal}],
                       "rules": {"version": "R", "default": {"decision": "APPROVE", "reason": "NONE"}, "rules": []}}}


def tr(sid, seq, amount):
    return {"session_id": sid, "seq": seq, "type": "TRANSFER", "ts": T(seq), "received_at": T(seq),
            "customer": CUST, "account_id": "A-1", "amount": amount, "rail": "NPSB", "device_id": "D",
            "geo": "Dhaka", "counterparty": {"account_id": "X-1", "bank": "B", "name": "N", "first_seen": None}}


def parallel(evs, stagger=0.0):
    out = [None] * len(evs)
    ths = []
    for i, e in enumerate(evs):
        t = threading.Thread(target=lambda i=i, e=e: out.__setitem__(i, post(e)))
        t.start()
        ths.append(t)
        if stagger:
            time.sleep(stagger)
    for t in ths:
        t.join()
    return out


def main():
    tag = uuid.uuid4().hex[:6]
    # 1) rush hour: 30 concurrent transfers of 10000 on 100000, seqs sent in reverse order
    s1, s2 = f"P1-{tag}", f"P2-{tag}"
    print("start", post(start(s1))[:2], post(start(s2, bal=50))[:2])
    t0 = time.time()
    res = parallel([tr(s1, s, 10000) for s in range(31, 1, -1)] + [tr(s2, s, 40) for s in (2, 3)])
    dt = time.time() - t0
    b1, b2 = res[:30], res[30:]
    appr = sum(1 for st, b, _ in b1 if st == 200 and b.get("decision") == "APPROVE")
    stats = sorted({st for st, _, _ in b1})
    print(f"rush: statuses={stats} approved={appr}/30 (want 10) "
          f"min_balance={min(b.get('balance_after', 1e9) for _, b, _ in b1 if isinstance(b, dict))} "
          f"max_latency={max(x[2] for x in b1):.2f}s total={dt:.2f}s")
    print("isolation S2:", [(st, b.get("decision"), b.get("balance_after")) for st, b, _ in b2],
          "(want APPROVE 10, DECLINE INSUFFICIENT_FUNDS 10)")
    # duplicate of a processed seq, and payload mismatch
    d = post(tr(s1, 5, 10000))
    m = post(tr(s1, 5, 9999))
    print("duplicate seq5:", d[0], d[1].get("decision") if isinstance(d[1], dict) else d[1],
          "| mismatch:", m[:2])

    # 2) gap: seq 2 lost, seq 3 arrives -> processed after ~1.5 s; late seq 2 after 4 s -> STALE_SEQ
    s3 = f"P3-{tag}"
    post(start(s3))
    st, b, lat = post(tr(s3, 3, 100))
    print(f"gap: seq3 {st} {b.get('decision')} after {lat:.2f}s (want ~1.5 s)")
    time.sleep(4)
    print("late seq2:", post(tr(s3, 2, 100))[:2], "(want 409 STALE_SEQ)")

    # 3) 400 does not take the turn
    s4 = f"P4-{tag}"
    post(start(s4))
    bad = tr(s4, 2, 100)
    bad["amount"] = True
    print("invalid seq2:", post(bad)[:2], "| valid seq2:", post(tr(s4, 2, 100))[:2])

    # 4) status-code hygiene
    for name, body in [("array", b"[]"), ("string", b'"x"'), ("garbage", b"{oops"),
                       ("unknown session", json.dumps(tr("NOPE-" + tag, 2, 1)).encode())]:
        print(f"{name}:", post(body)[:2])
    return 0


if __name__ == "__main__":
    sys.exit(main())
