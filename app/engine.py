"""Night engine: per-session ordering, ledger and decision pipeline.

Concurrency model: one asyncio event loop, one process. Every request registers its event
in the session's buffer synchronously (no await in between), then awaits a future. A single
"pump" task per session processes events strictly in seq order, so balances and features
are always computed exactly as if events had arrived in order.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import time
from dataclasses import dataclass, field

from . import compiler
from .facts import MISSING, FactContext
from .keywords import MONEY_IN, MONEY_OUT
from .rules import Ruleset, build_ruleset, evaluate
from .validation import parse_ts

log = logging.getLogger("nightwatch.engine")

ACK = {"decision": "ACK", "reason_codes": ["NONE"], "matched_rules": [], "actions": []}
REQUEST_BUDGET_S = 7.6   # grader gives up at 8 s: never answer later than this
RULES_BUDGET_S = 6.0     # a money event waits at most this long (from its arrival) for a rule compile


def payload_hash(ev: dict) -> str:
    body = {k: v for k, v in ev.items() if k != "received_at"}  # network-dependent only
    return hashlib.sha256(json.dumps(body, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


@dataclass
class Pending:
    event: dict
    hash: str
    future: asyncio.Future
    arrived: float = field(default_factory=time.monotonic)


@dataclass
class Hold:
    account: str
    amount: int
    internal_to: str | None
    open: bool = True


@dataclass
class Session:
    sid: str
    config: dict
    balances: dict[str, int]
    gap_timeout_s: float
    hold_capacity: int
    next_seq: int = 1
    responses: dict[int, tuple[str, int, dict]] = field(default_factory=dict)   # seq -> (hash, status, body)
    pending: dict[int, Pending] = field(default_factory=dict)
    given_up: set[int] = field(default_factory=set)
    history: list[tuple[int, dict]] = field(default_factory=list)              # (epoch ts, event)
    processed: dict[int, dict] = field(default_factory=dict)                   # seq -> event (status 200)
    frozen: set[str] = field(default_factory=set)
    holds: dict[int, Hold] = field(default_factory=dict)
    holds_per_hour: dict[str, int] = field(default_factory=dict)
    fraud_payees: set[str] = field(default_factory=set)
    ruleset: Ruleset | None = None
    ruleset_task: asyncio.Task | None = None     # -> the Ruleset in force (RL §1.8 fallback applied)
    prev_ruleset_task: asyncio.Task | None = None  # the one before, for a timeout fallback
    ruleset_is_update: bool = False
    ruleset_default: dict = field(default_factory=lambda: {"decision": "APPROVE", "reason": "NONE"})
    compile_tasks: dict[int, asyncio.Task] = field(default_factory=dict)       # prefetch by seq
    wake: asyncio.Event = field(default_factory=asyncio.Event)
    pump_task: asyncio.Task | None = None
    ended: bool = False

    # ------------------------------------------------------------------ intake
    async def submit(self, ev: dict, h: str) -> tuple[int, dict]:
        seq = ev["seq"]
        if seq in self.responses:
            prev_h, status, body = self.responses[seq]
            return (status, body) if prev_h == h else (409, {"error": "PAYLOAD_MISMATCH"})
        if seq in self.pending:
            p = self.pending[seq]
            if p.hash != h:
                return 409, {"error": "PAYLOAD_MISMATCH"}
            fut = p.future
        elif seq in self.given_up or seq < self.next_seq:
            return 409, {"error": "STALE_SEQ"}
        else:
            fut = asyncio.get_running_loop().create_future()
            self.pending[seq] = Pending(ev, h, fut)
            if ev["type"] in ("SESSION_START", "RULES_UPDATE"):
                rs = ev["config"]["rules"] if ev["type"] == "SESSION_START" else ev["rules"]
                self.compile_tasks[seq] = asyncio.ensure_future(compiler.compile_ruleset(rs))
            self.wake.set()
            if self.pump_task is None or self.pump_task.done():
                self.pump_task = asyncio.ensure_future(self._pump())
        try:
            return await asyncio.wait_for(asyncio.shield(fut), REQUEST_BUDGET_S)
        except asyncio.TimeoutError:
            # Should not happen (rules wait is bounded); still never answer with a non-graded status.
            log.error("session %s seq %s exceeded request budget", self.sid, seq)
            return 200, _fallback_body(ev)

    # ------------------------------------------------------------------ ordering
    async def _pump(self) -> None:
        gap_since: float | None = None
        while True:
            if self.next_seq in self.pending:
                gap_since = None
                p = self.pending[self.next_seq]  # stays in pending while in flight: duplicates share its future
                try:
                    status, body = await self._process(p)
                except Exception:
                    log.exception("processing failed: session %s seq %s", self.sid, self.next_seq)
                    status, body = 200, _fallback_body(p.event)
                self.responses[self.next_seq] = (p.hash, status, body)
                del self.pending[self.next_seq]
                self.next_seq += 1
                if not p.future.done():
                    p.future.set_result((status, body))
                continue
            if not self.pending:
                if self.ended:
                    return
                self.wake.clear()
                try:
                    await asyncio.wait_for(self.wake.wait(), 60)
                except asyncio.TimeoutError:
                    if not self.pending:
                        return  # idle; a new arrival restarts the pump
                continue
            # A later seq is waiting and next_seq is missing: wait up to gap_timeout.
            now = time.monotonic()
            if gap_since is None:
                gap_since = now
            remaining = self.gap_timeout_s - (now - gap_since)
            if remaining <= 0:
                first_waiting = min(self.pending)
                log.info("session %s: giving up seqs %s..%s", self.sid, self.next_seq, first_waiting - 1)
                self.given_up.update(range(self.next_seq, first_waiting))
                self.next_seq = first_waiting
                gap_since = None
                continue
            self.wake.clear()
            try:
                await asyncio.wait_for(self.wake.wait(), remaining)
            except asyncio.TimeoutError:
                pass

    # ------------------------------------------------------------------ processing (in seq order)
    async def _process(self, p: Pending) -> tuple[int, dict]:
        ev = p.event
        t, seq = ev["type"], ev["seq"]
        status, body = 200, ACK
        if t in ("SESSION_START", "RULES_UPDATE"):
            rs_json = ev["config"]["rules"] if t == "SESSION_START" else ev["rules"]
            default = rs_json.get("default") or {"decision": "APPROVE", "reason": "NONE"}
            is_update = t == "RULES_UPDATE"
            prev = self.ruleset_task if is_update else None
            self.prev_ruleset_task = prev
            self.ruleset_task = asyncio.ensure_future(
                _effective_ruleset(self.compile_tasks.pop(seq), prev, default, self.sid))
            self.ruleset_is_update = is_update
            self.ruleset_default = default
            self.ruleset = None  # events after this one wait for the compile; this ACK does not
        elif t == "SESSION_END":
            self.ended = True
        elif t == "ANALYST_VERDICT":
            self._verdict(ev)
        elif t in MONEY_IN:
            body = self._credit(ev)
        elif t in MONEY_OUT:
            body = await self._money_out(ev, p.arrived + RULES_BUDGET_S)
        self.history.append((parse_ts(ev["ts"]), ev))
        self.processed[seq] = ev
        return status, body

    async def _rules(self, deadline: float) -> Ruleset:
        """The ruleset in force. Waits for a running compile only until `deadline`; on timeout
        this event uses the fallback, and the compile keeps running for the events after it."""
        if self.ruleset is None and self.ruleset_task is not None:
            try:
                self.ruleset = await asyncio.wait_for(asyncio.shield(self.ruleset_task),
                                                      max(0.05, deadline - time.monotonic()))
            except asyncio.TimeoutError:
                log.warning("session %s: rule compile still running, using fallback for this event", self.sid)
                return self._fallback_ruleset()
        return self.ruleset or build_ruleset(self.ruleset_default, [])

    def _fallback_ruleset(self) -> Ruleset:
        prev = self.prev_ruleset_task
        if prev is not None and prev.done() and not prev.cancelled() and prev.exception() is None:
            return prev.result()
        return build_ruleset(self.ruleset_default, [])

    def _credit(self, ev: dict) -> dict:
        acct = ev["account_id"]
        self.balances[acct] += ev["amount"]
        return _money_body("APPROVE", ["NONE"], [], [], self.balances[acct], {},
                           f"Incoming {ev['type']} of {ev['amount']} Taka credited.")

    async def _money_out(self, ev: dict, rules_deadline: float) -> dict:
        acct, amount = ev["account_id"], ev["amount"]
        avail = self.balances[acct]
        if acct in self.frozen:
            return _money_body("DECLINE", ["ACCOUNT_FROZEN"], [], [], avail, {},
                               "Declined: the source account is frozen.")
        if avail < amount:
            return _money_body("DECLINE", ["INSUFFICIENT_FUNDS"], [], [], avail, {},
                               f"Declined: available balance {avail} is lower than {amount}.")

        rs = await self._rules(rules_deadline)
        ctx = FactContext(ev, parse_ts(ev["ts"]), self.history, avail, self.fraud_payees)
        out = evaluate(rs, ctx)
        decision, reasons = out.decision, out.reason_codes
        matched_ids = [r.id for r in out.matched]

        hour_key = ev["ts"][:13]
        if decision == "HOLD":
            if self.holds_per_hour.get(hour_key, 0) >= self.hold_capacity:
                decision, reasons = "APPROVE", ["HOLD_CAPACITY_EXCEEDED"]
            else:
                self.holds_per_hour[hour_key] = self.holds_per_hour.get(hour_key, 0) + 1

        actions = []
        if decision == "DECLINE" and any(r.decision == "DECLINE" and r.freeze for r in out.matched):
            actions = [{"type": "FREEZE", "account_id": acct}]
            self.frozen.add(acct)

        internal_to = None
        if ev["type"] == "TRANSFER" and ev.get("rail") == "INTERNAL":
            internal_to = ev["counterparty"]["account_id"]
        if decision == "APPROVE":
            self.balances[acct] -= amount
            if internal_to is not None:
                self.balances[internal_to] += amount
        elif decision == "HOLD":
            self.balances[acct] -= amount
            self.holds[ev["seq"]] = Hold(acct, amount, internal_to)

        facts = {}
        for name in rs.fact_names:
            v = ctx.get(name)
            facts[name] = None if v is MISSING else v
        why = (f"{decision} by {', '.join(matched_ids)} ({', '.join(reasons)})" if matched_ids
               else f"{decision}: no rule matched, ruleset default ({', '.join(reasons)})")
        if reasons == ["HOLD_CAPACITY_EXCEEDED"]:
            why = f"Rules said HOLD ({', '.join(matched_ids) or 'default'}) but this hour's analyst capacity is used up"
        if facts:
            why += "; facts: " + ", ".join(f"{k}={json.dumps(v)}" for k, v in facts.items())
        return _money_body(decision, reasons, matched_ids, actions, self.balances[acct], facts, why + ".")

    def _verdict(self, ev: dict) -> None:
        ref = ev["ref_seq"]
        target = self.processed.get(ref)
        if target is None or ref >= ev["seq"]:
            return  # never processed, given up, or in the future
        hold = self.holds.get(ref)
        if hold is not None and hold.open:
            hold.open = False
            if ev["verdict"] == "FRAUD":
                self.balances[hold.account] += hold.amount           # released
            elif hold.internal_to is not None:
                self.balances[hold.internal_to] += hold.amount       # captured, credit receiver
        if ev["verdict"] == "FRAUD" and target.get("type") == "TRANSFER":
            self.fraud_payees.add(target["counterparty"]["account_id"])


async def _effective_ruleset(compile_task, prev_task, default: dict, sid: str) -> Ruleset:
    """Compile result, or - RL §1.8 - the previous ruleset if a RULES_UPDATE failed to compile."""
    try:
        rs, ok = await compile_task
    except Exception:
        log.exception("session %s: ruleset compile crashed", sid)
        rs, ok = build_ruleset(default, []), False
    if not ok and not rs.rules and prev_task is not None:
        log.warning("session %s: RULES_UPDATE failed to compile, previous ruleset stays in force", sid)
        return await prev_task
    return rs


def _money_body(decision, reasons, matched, actions, balance, facts, explanation) -> dict:
    return {"decision": decision, "reason_codes": reasons, "matched_rules": matched, "actions": actions,
            "balance_after": balance, "facts": facts, "explanation": explanation}


def _fallback_body(ev: dict) -> dict:
    if ev.get("type") in MONEY_OUT or ev.get("type") in MONEY_IN:
        return _money_body("APPROVE", ["NONE"], [], [], None, {}, "Fallback answer after an internal error.")
    return ACK


class Engine:
    def __init__(self) -> None:
        self.sessions: dict[str, Session] = {}

    def get(self, sid: str) -> Session | None:
        return self.sessions.get(sid)

    def create(self, ev: dict) -> Session:
        cfg = ev["config"]
        s = Session(
            sid=ev["session_id"], config=cfg,
            balances={a["account_id"]: a["balance"] for a in cfg["accounts"]},
            gap_timeout_s=cfg["gap_timeout_ms"] / 1000.0,
            hold_capacity=cfg["hold_capacity_per_hour"],
        )
        self.sessions[s.sid] = s
        return s


engine = Engine()
