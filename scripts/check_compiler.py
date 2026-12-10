#!/usr/bin/env python3
"""Cross-check the LLM rule compiler: compile every rule text of a Night file with the
configured provider and compare with the known answers (Rule Language §1.7 for Night 0).

    LLM_PROVIDER=deepseek DEEPSEEK_API_KEY=... python scripts/check_compiler.py problem_set/Night_Watch_Night_0.json
    ANTHROPIC_API_KEY=... python scripts/check_compiler.py problem_set/Night_Watch_Night_0.json

Each distinct rule text costs one model call (3 for Night 0).
"""

from __future__ import annotations

import asyncio
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import compiler  # noqa: E402

# Rule Language §1.7: what the rules of Night 0 (P-03) compile to.
EXPECTED = {
    "R-ATO-02": {"when": {"all": [
        {"fact": "f.mins_since_sim_swap", "op": "lte", "value": 60},
        {"fact": "counterparty.is_new", "op": "eq", "value": True},
        {"any": [{"fact": "event.amount", "op": "gte", "value": 50000},
                 {"fact": "f.out_count_10m", "op": "gte", "value": 1}]}]},
        "decision": "DECLINE", "reason": "ACCOUNT_TAKEOVER", "freeze": True, "stop": True},
    "R-ATO-03": {"when": {"all": [
        {"fact": "f.failed_logins_45m", "op": "gte", "value": 2},
        {"fact": "f.mins_since_sim_swap", "op": "lte", "value": 60}]},
        "decision": "HOLD", "reason": "ACCOUNT_TAKEOVER", "freeze": False, "stop": False},
}


def rule_texts(night: dict):
    seen = set()
    for d in night["deliveries"]:
        e = d["event"]
        rs = e.get("rules") or (e.get("config") or {}).get("rules") or {}
        for r in rs.get("rules", []):
            if r["text"] not in seen:
                seen.add(r["text"])
                yield r["id"], r["text"]


async def main() -> int:
    night = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    compiler.warm_up()
    bad = 0
    for rid, text in rule_texts(night):
        t0 = time.perf_counter()
        try:
            got = await compiler.compile_text(text)
        except Exception as e:
            print(f"[ERROR] {rid}: {type(e).__name__}: {e}")
            bad += 1
            continue
        dt = time.perf_counter() - t0
        want = EXPECTED.get(rid)
        status = "  ?  " if want is None else ("PASS " if got == want else "FAIL ")
        bad += status == "FAIL "
        print(f"[{status}] {rid}  {dt:.1f}s\n  text: {text}\n  got:  {json.dumps(got)}")
        if want is not None and got != want:
            print(f"  want: {json.dumps(want)}")
    print(f"\nprovider={compiler.PROVIDER} failures={bad}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
