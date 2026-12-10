"""Night 0 (P-03) end to end, with the rule texts compiled as Rule Language §1.7 shows."""

import asyncio
import json
from pathlib import Path

import pytest

from . import conftest
from .conftest import Client, run, with_client

NIGHT_FILE = Path(__file__).parent.parent / "problem_set" / "Night_Watch_Night_0.json"
NIGHT = json.loads(NIGHT_FILE.read_text()) if NIGHT_FILE.exists() else {"deliveries": []}
GRADED = ("decision", "reason_codes", "matched_rules", "actions", "balance_after", "facts")


def _register_texts():
    for d in NIGHT["deliveries"]:
        e = d["event"]
        rs = e.get("rules") or (e.get("config") or {}).get("rules")
        for r in (rs or {}).get("rules", []):
            conftest.ENGLISH[r["text"]] = conftest.NIGHT0_COMPILED[r["id"]]


@pytest.mark.skipif(not NIGHT_FILE.exists(), reason="problem_set/ not committed")
def test_night0_matches_expected_answers():
    _register_texts()

    async def go(c: Client):
        out = []
        groups, cur = [], []
        for d in NIGHT["deliveries"]:          # consecutive non-"seq" deliveries form a concurrent wave
            if cur and (d["wave"] == "seq" or cur[0]["wave"] != d["wave"]):
                groups.append(cur)
                cur = []
            cur.append(d)
        groups.append(cur)
        for g in groups:
            if len(g) == 1:
                out.append((g[0], await c.post(g[0]["event"])))
                continue
            tasks = []
            for d in g:
                tasks.append((d, asyncio.create_task(c.post(d["event"]))))
                await asyncio.sleep(0.05)
            out += [(d, await t) for d, t in tasks]
        return out

    for d, (status, body) in run(with_client(go)):
        assert status == d["status"], d["event"]["seq"]
        for k in GRADED:
            if k in d["body"]:
                assert body.get(k) == d["body"][k], (d["event"]["seq"], k)
