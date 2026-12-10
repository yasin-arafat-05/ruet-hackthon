#!/usr/bin/env python3
"""Strict Night-0 replay (2nd agent audit). Stdlib only.

    python 2nd_agent_test/replay_night0.py [URL] [night.json]

- rewrites session_id with a random suffix (fresh night every run)
- "seq" deliveries are sent one by one, waiting for the answer
- consecutive "ooo" deliveries of the same block are sent concurrently in file order,
  staggered by 50 ms (spec: at most 100 ms)
- compares status, error, decision, reason_codes, matched_rules, actions, balance_after and
  every expected fact with STRICT JSON type equality (True != 1), and measures latency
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
NIGHT = sys.argv[2] if len(sys.argv) > 2 else "problem_set/Night_Watch_Night_0.json"
GRADED = ("decision", "reason_codes", "matched_rules", "actions", "balance_after")


def post(ev):
    req = urllib.request.Request(URL + "/decide", data=json.dumps(ev).encode(), method="POST",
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
        return st, raw.decode(errors="replace"), time.perf_counter() - t0


def same(a, b):
    """Strict JSON equality: bool is not int, order of arrays matters."""
    if type(a) is not type(b):
        return False
    if isinstance(a, dict):
        return a.keys() == b.keys() and all(same(a[k], b[k]) for k in a)
    if isinstance(a, list):
        return len(a) == len(b) and all(same(x, y) for x, y in zip(a, b))
    return a == b


def diff(exp_st, exp, st, got):
    out = []
    if st != exp_st:
        out.append(f"status {exp_st}!={st}")
    if not isinstance(got, dict):
        return out + [f"body not JSON object: {got!r}"]
    if "error" in exp:
        if got.get("error") != exp["error"]:
            out.append(f"error {exp['error']}!={got.get('error')}")
        return out
    for f in GRADED:
        if f in exp and not same(exp[f], got.get(f)):
            out.append(f"{f}: want {exp[f]!r} got {got.get(f)!r}")
    if "balance_after" not in exp and got.get("balance_after") is not None:
        out.append(f"balance_after should be absent/null, got {got.get('balance_after')!r}")
    gf = got.get("facts") or {}
    for k, v in (exp.get("facts") or {}).items():
        if k not in gf or not same(v, gf[k]):
            out.append(f"facts.{k}: want {v!r} got {gf.get(k, '<absent>')!r}")
    if exp.get("facts") is not None:
        extra = set(gf) - set(exp["facts"])
        if extra:
            out.append(f"extra facts echoed: {sorted(extra)}")
    if "explanation" in exp and not isinstance(got.get("explanation"), str):
        out.append("explanation missing")
    return out


def main():
    night = json.load(open(NIGHT, encoding="utf-8"))
    sid = f"AUDIT-{uuid.uuid4().hex[:8]}"
    dels = night["deliveries"]
    results = {}
    i = 0
    while i < len(dels):
        d = dels[i]
        if d["wave"] == "ooo":
            block = [d]
            j = i + 1
            while j < len(dels) and dels[j]["wave"] == "ooo" and dels[j].get("block") == d.get("block"):
                block.append(dels[j])
                j += 1
            # the file lists deliveries by seq; the wave says the send order
            order = next((w["order"] for w in night.get("waves", []) if w.get("kind") == "ooo"), None)
            if order:
                block.sort(key=lambda x: order.index(x["event"]["seq"]) if x["event"]["seq"] in order else 99)
            threads = []
            for k, b in enumerate(block):
                ev = dict(b["event"], session_id=sid)
                t = threading.Thread(target=lambda ev=ev, idx=i + dels[i:].index(b): results.__setitem__(idx, post(ev)))
                t.start()
                threads.append(t)
                time.sleep(0.05)
            for t in threads:
                t.join()
            i = j
        else:
            results[i] = post(dict(d["event"], session_id=sid))
            i += 1
    total = ok = 0
    print(f"{'seq':>3} {'type':16} {'exp':>4} {'got':>4} {'ms':>6}  diffs")
    for idx, d in enumerate(dels):
        st, got, dt = results[idx]
        ds = diff(d["status"], d["body"], st, got)
        total += 1
        ok += not ds
        print(f"{d['event']['seq']:>3} {d['event']['type']:16} {d['status']:>4} {st:>4} {dt*1000:6.0f}  "
              + ("OK" if not ds else "; ".join(ds)))
    print(f"\nsession {sid}: {ok}/{total} deliveries fully correct")
    return 0 if ok == total else 1


if __name__ == "__main__":
    sys.exit(main())
