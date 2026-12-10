"""Condition evaluation and ruleset evaluation (Rule Language §1.1-§1.4)."""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass

from .facts import MISSING, FactContext
from .keywords import DECISIONS, OPERATORS, REASONS, SEVERITY, is_known_fact


@dataclass
class CompiledRule:
    id: str
    priority: int
    when: dict
    decision: str
    reason: str
    freeze: bool
    stop: bool


@dataclass
class Ruleset:
    default_decision: str
    default_reason: str
    rules: list[CompiledRule]          # enabled + successfully compiled, in evaluation order
    fact_names: list[str]              # facts every enabled rule reads (graded in `facts`)


# ---------------------------------------------------------------------------- validation
def validate_condition(c, depth: int = 0) -> bool:
    if not isinstance(c, dict) or depth > 12:
        return False
    if "all" in c or "any" in c:
        k = "all" if "all" in c else "any"
        return len(c) == 1 and isinstance(c[k], list) and all(validate_condition(x, depth + 1) for x in c[k])
    if "not" in c:
        return len(c) == 1 and validate_condition(c["not"], depth + 1)
    return (isinstance(c.get("fact"), str) and c.get("op") in OPERATORS
            and ("value" in c or c.get("op") == "is_missing"))


def validate_compiled(obj) -> bool:
    return (isinstance(obj, dict) and validate_condition(obj.get("when"))
            and obj.get("decision") in DECISIONS and obj.get("reason") in REASONS
            and isinstance(obj.get("stop"), bool) and isinstance(obj.get("freeze", False), bool))


def facts_read(c: dict, out: list[str]) -> None:
    if "all" in c or "any" in c:
        for x in c.get("all", c.get("any", [])):
            facts_read(x, out)
    elif "not" in c:
        facts_read(c["not"], out)
    elif c["fact"] not in out:
        out.append(c["fact"])


def build_ruleset(default: dict, compiled: list[CompiledRule]) -> Ruleset:
    rules = sorted(compiled, key=lambda r: (r.priority, r.id))
    names: list[str] = []
    for r in rules:
        facts_read(r.when, names)
    return Ruleset(default.get("decision", "APPROVE"), default.get("reason", "NONE"), rules,
                   [n for n in names if is_known_fact(n)])


# ---------------------------------------------------------------------------- operators
def _kind(v) -> str:
    if v is None or v is MISSING:
        return "null"
    if isinstance(v, bool):
        return "bool"
    if isinstance(v, (int, float)):
        return "num"
    if isinstance(v, str):
        return "str"
    if isinstance(v, list):
        return "arr"
    return "obj"


def _norm(s: str) -> str:
    return unicodedata.normalize("NFC", s).lower()


def eval_leaf(fact, op: str, value) -> bool:
    if op == "is_missing":
        return fact is MISSING or fact is None
    if fact is MISSING or fact is None:
        return False  # every other operator, including neq / not_in
    fk = _kind(fact)
    if op in ("eq", "neq"):
        if fk != _kind(value) or fk in ("arr", "obj"):
            return False
        return (fact == value) if op == "eq" else (fact != value)
    if op in ("gt", "gte", "lt", "lte"):
        if fk != "num" or _kind(value) != "num":
            return False
        return {"gt": fact > value, "gte": fact >= value, "lt": fact < value, "lte": fact <= value}[op]
    if op in ("in", "not_in"):
        if not isinstance(value, list) or fk in ("arr", "obj"):
            return False
        hit = any(_kind(v) == fk and v == fact for v in value)
        return hit if op == "in" else not hit
    if op == "contains_any":
        if fk != "str" or not isinstance(value, list):
            return False
        f = _norm(fact)
        return any(isinstance(v, str) and _norm(v) in f for v in value)
    return False


def eval_condition(c: dict, ctx: FactContext) -> bool:
    if "all" in c:
        return all(eval_condition(x, ctx) for x in c["all"])
    if "any" in c:
        return any(eval_condition(x, ctx) for x in c["any"])
    if "not" in c:
        return not eval_condition(c["not"], ctx)
    return eval_leaf(ctx.get(c["fact"]), c["op"], c.get("value"))


# ---------------------------------------------------------------------------- ruleset
@dataclass
class Outcome:
    decision: str
    reason_codes: list[str]
    matched: list[CompiledRule]


def evaluate(rs: Ruleset, ctx: FactContext) -> Outcome:
    matched: list[CompiledRule] = []
    for r in rs.rules:
        if eval_condition(r.when, ctx):
            matched.append(r)
            if r.stop:
                break
    if not matched:
        return Outcome(rs.default_decision, [rs.default_reason], [])
    # ASSUMPTION (the spec does not say): the most severe matched decision wins
    # (DECLINE > HOLD > APPROVE); reasons are the matched rules' reasons in evaluation
    # order, de-duplicated, NONE dropped when a real reason is present.
    decision = max((r.decision for r in matched), key=SEVERITY.__getitem__)
    reasons: list[str] = []
    for r in matched:
        if r.reason not in reasons:
            reasons.append(r.reason)
    if len(reasons) > 1 and "NONE" in reasons:
        reasons.remove("NONE")
    return Outcome(decision, reasons, matched)
