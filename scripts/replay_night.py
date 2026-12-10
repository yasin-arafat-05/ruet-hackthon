#!/usr/bin/env python3
"""Replay a Night file (e.g. Night_Watch_Night_0.json) against a running service,
the way the organisers' grader does, and print a per-check score.

Stdlib only, so it runs in a bare python image / CI step.

    TARGET_URL=http://localhost:8000 python scripts/replay_night.py problem_set/Night_Watch_Night_0.json
    python scripts/replay_night.py night.json --url https://your.domain --strict   # exit 1 on any failed check

Each run rewrites session_id with a random suffix so repeated runs never hit
the idempotency cache of a previous run.
"""

from __future__ import annotations

import argparse
import json
import os
import random
import sys
import threading
import time
import urllib.error
import urllib.request
import uuid

GRADED = ("decision", "reason_codes", "matched_rules", "actions", "balance_after")
TIMEOUT_S = 8


def wait_health(base: str, limit_s: int = 90) -> None:
    deadline = time.time() + limit_s
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(f"{base}/health", timeout=3) as r:
                if r.status == 200 and json.load(r) == {"status": "ok"}:
                    return
        except Exception:
            pass
        time.sleep(1)
    sys.exit(f"FAIL: {base}/health not ready within {limit_s}s")


def post(base: str, event: dict) -> tuple[int, object, float]:
    data = json.dumps(event).encode()
    req = urllib.request.Request(f"{base}/decide", data=data, method="POST",
                                 headers={"Content-Type": "application/json"})
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_S) as r:
            status, raw = r.status, r.read()
    except urllib.error.HTTPError as e:
        status, raw = e.code, e.read()
    except Exception as e:  # timeout / connection error
        return 0, f"{type(e).__name__}: {e}", time.perf_counter() - t0
    dt = time.perf_counter() - t0
    try:
        return status, json.loads(raw), dt
    except ValueError:
        return status, raw.decode(errors="replace"), dt


def compare(expected_status: int, expected: dict, status: int, got: object) -> list[tuple[str, bool, str]]:
    """Return (check name, passed, detail) for every graded field."""
    checks = [("status", status == expected_status, f"want {expected_status} got {status}")]
    if not isinstance(got, dict):
        got = {}
    if "error" in expected:
        checks.append(("error", got.get("error") == expected["error"],
                       f"want {expected['error']} got {got.get('error')}"))
        return checks
    for f in GRADED:
        if f in expected:
            checks.append((f, got.get(f) == expected[f], f"want {expected[f]!r} got {got.get(f)!r}"))
    got_facts = got.get("facts") or {}
    for name, val in (expected.get("facts") or {}).items():
        checks.append((f"facts.{name}", got_facts.get(name) == val, f"want {val!r} got {got_facts.get(name)!r}"))
    return checks


def group_waves(deliveries: list[dict]) -> list[list[dict]]:
    """Consecutive deliveries with the same non-'seq' wave are sent concurrently."""
    groups: list[list[dict]] = []
    for d in deliveries:
        if groups and d["wave"] != "seq" and groups[-1][0]["wave"] == d["wave"]:
            groups[-1].append(d)
        else:
            groups.append([d])
    return groups


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("night_file")
    ap.add_argument("--url", default=os.getenv("TARGET_URL", "http://localhost:8000"))
    ap.add_argument("--strict", action="store_true", help="exit 1 if any check fails")
    args = ap.parse_args()

    base = args.url.rstrip("/")
    night = json.load(open(args.night_file, encoding="utf-8"))
    suffix = uuid.uuid4().hex[:8]
    wait_health(base)

    results: dict[int, tuple] = {}
    lock = threading.Lock()

    def send(idx: int, d: dict, delay: float = 0.0) -> None:
        time.sleep(delay)
        ev = dict(d["event"])
        ev["session_id"] = f"{ev['session_id']}-{suffix}"
        status, body, dt = post(base, ev)
        with lock:
            results[idx] = (d, status, body, dt)

    idx = 0
    for group in group_waves(night["deliveries"]):
        if len(group) == 1:
            send(idx, group[0])
            idx += 1
            continue
        threads = []
        for d in group:  # out-of-order wave: concurrent, stagger <= 100 ms
            t = threading.Thread(target=send, args=(idx, d, random.uniform(0, 0.1)))
            t.start()
            threads.append(t)
            idx += 1
        for t in threads:
            t.join()

    total = passed = 0
    slowest = 0.0
    print(f"Night {night.get('night')} -> {base}  (session suffix {suffix})\n")
    for i in sorted(results):
        d, status, body, dt = results[i]
        slowest = max(slowest, dt)
        ev = d["event"]
        checks = compare(d["status"], d["body"], status, body)
        ok = sum(c[1] for c in checks)
        total += len(checks)
        passed += ok
        mark = "PASS" if ok == len(checks) else "FAIL"
        print(f"[{mark}] seq={ev['seq']:<3} {ev['type']:<15} wave={d['wave']:<4} {ok}/{len(checks)}  {dt*1000:.0f} ms")
        for name, good, detail in checks:
            if not good:
                print(f"        x {name}: {detail}")

    pct = 100.0 * passed / total if total else 0.0
    print(f"\nChecks passed: {passed}/{total} ({pct:.1f}%)   slowest request: {slowest*1000:.0f} ms")
    if slowest > TIMEOUT_S:
        print("WARNING: a request exceeded the 8 s grader timeout")
    return 1 if args.strict and passed != total else 0


if __name__ == "__main__":
    sys.exit(main())
