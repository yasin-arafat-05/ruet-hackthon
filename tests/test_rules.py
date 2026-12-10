"""Rule engine (14 marks): operators, missing-fact semantics, priority, stop, enabled, default."""

import pytest

from app.facts import MISSING
from app.rules import eval_leaf, validate_compiled

from .conftest import play, rule, rules_update, start, transfer

S = "S-R"


@pytest.mark.parametrize("fact,op,value,expected", [
    # eq / neq: same JSON type only, exact strings
    (5, "eq", 5, True), ("Dhaka", "eq", "dhaka", False), ("a ", "eq", "a", False),
    (True, "eq", 1, False), (1, "eq", True, False), ("7000", "eq", 7000, False),
    (5, "neq", 6, True), (5, "neq", "5", False), (MISSING, "neq", 5, False), (None, "neq", 5, False),
    # numeric comparisons: numbers only, booleans are not numbers
    (10, "gte", 10, True), (10, "gt", 10, False), (9, "lt", 10, True), (10, "lte", 10, True),
    (True, "gt", 0, False), ("10", "gte", 5, False), (MISSING, "lt", 5, False),
    (2 ** 40, "gt", 2 ** 33, True),
    # in / not_in
    ("RTGS", "in", ["NPSB", "RTGS"], True), ("RTGS", "in", [], False), ("RTGS", "not_in", [], True),
    (1, "in", ["1", True], False), (1, "not_in", ["1", True], True), (True, "in", [1], False),
    (MISSING, "not_in", ["x"], False), (None, "in", [None], False),
    # contains_any: NFC + lower-case on both sides
    ("Send via BKASH now", "contains_any", ["bkash"], True), ("invest bonus", "contains_any", ["LOTTERY"], False),
    ("anything", "contains_any", [""], True), ("anything", "contains_any", [], False),
    (123, "contains_any", ["1"], False), ("café", "contains_any", ["CAFÉ"], True),
    ("টাকা পাঠান", "contains_any", ["টাকা"], True), (MISSING, "contains_any", ["x"], False),
    # is_missing
    (MISSING, "is_missing", None, True), (None, "is_missing", None, True), ("", "is_missing", None, False),
    (0, "is_missing", None, False), (False, "is_missing", None, False),
])
def test_operator(fact, op, value, expected):
    assert eval_leaf(fact, op, value) is expected


def test_validate_compiled_shapes():
    good = {"when": {"not": {"any": []}}, "decision": "HOLD", "reason": "NONE", "freeze": False, "stop": True}
    assert validate_compiled(good)
    assert not validate_compiled({**good, "decision": "BLOCK"})
    assert not validate_compiled({**good, "when": {"fact": "x", "op": "like", "value": 1}})
    assert not validate_compiled({**good, "stop": "yes"})


AMT = lambda op, v: {"fact": "event.amount", "op": op, "value": v}  # noqa: E731


_n = iter(range(10**6))


def decide(rules, amount=1000, default=("APPROVE", "NONE"), **kw):
    sid = f"{S}-{next(_n)}"  # a fresh night per call
    return play(start(sid, rules=rules, default=default), transfer(sid, 2, 1, amount, **kw))[1][1]


def test_default_when_nothing_matches():
    b = decide([rule("R", AMT("gt", 5000), "DECLINE", "MULE_ACTIVITY")], default=("HOLD", "CARD_TESTING"))
    assert (b["decision"], b["reason_codes"], b["matched_rules"]) == ("HOLD", ["CARD_TESTING"], [])


def test_priority_then_id_order_and_all_matches_listed():
    rules = [rule("R-B", AMT("gte", 1), "HOLD", "MULE_ACTIVITY", priority=5),
             rule("R-A", AMT("gte", 1), "HOLD", "CARD_TESTING", priority=5),
             rule("R-0", AMT("gte", 1), "APPROVE", "NONE", priority=1)]
    b = decide(rules)
    assert b["matched_rules"] == ["R-0", "R-A", "R-B"]
    assert b["decision"] == "HOLD"
    assert b["reason_codes"] == ["CARD_TESTING", "MULE_ACTIVITY"]


def test_stop_rule_ends_evaluation_only_when_it_matches():
    rules = [rule("R1", AMT("gt", 99999), "DECLINE", "MULE_ACTIVITY", stop=True, priority=1),
             rule("R2", AMT("gte", 1), "HOLD", "ACCOUNT_TAKEOVER", stop=True, priority=2),
             rule("R3", AMT("gte", 1), "DECLINE", "MULE_ACTIVITY", priority=3)]
    b = decide(rules)
    assert b["matched_rules"] == ["R2"] and b["decision"] == "HOLD"


def test_disabled_rule_is_skipped_and_its_facts_not_echoed():
    rules = [rule("R1", {"fact": "f.out_count_10m", "op": "gte", "value": 0}, "DECLINE", "MULE_ACTIVITY",
                  enabled=False),
             rule("R2", {"fact": "counterparty.is_new", "op": "eq", "value": True}, "HOLD", "ACCOUNT_TAKEOVER")]
    b = decide(rules)
    assert b["matched_rules"] == ["R2"]
    assert b["facts"] == {"counterparty.is_new": True}


def test_most_severe_decision_wins():
    rules = [rule("R1", AMT("gte", 1), "DECLINE", "ACCOUNT_TAKEOVER", priority=1),
             rule("R2", AMT("gte", 1), "HOLD", "MULE_ACTIVITY", priority=2)]
    b = decide(rules)
    assert b["decision"] == "DECLINE" and b["reason_codes"] == ["ACCOUNT_TAKEOVER", "MULE_ACTIVITY"]


def test_matched_rule_overrides_default():
    b = decide([rule("R", AMT("gte", 1), "APPROVE", "NONE")], default=("DECLINE", "MULE_ACTIVITY"))
    assert (b["decision"], b["reason_codes"], b["matched_rules"]) == ("APPROVE", ["NONE"], ["R"])


def test_not_over_missing_fact_is_true():
    # card feature on a transfer is missing -> leaf false -> not -> true
    rules = [rule("R", {"not": {"fact": "f.card_30m", "op": "gte", "value": 0}}, "HOLD", "CARD_TESTING")]
    b = decide(rules)
    assert b["decision"] == "HOLD" and b["facts"] == {"f.card_30m": None}


def test_undefined_fact_reads_missing_and_is_not_echoed():
    rules = [rule("R", {"fact": "undefined.risk_score", "op": "gte", "value": 0}, "DECLINE", "MULE_ACTIVITY"),
             rule("R2", {"fact": "f.out_count_45m", "op": "gte", "value": 0}, "DECLINE", "MULE_ACTIVITY")]
    b = decide(rules)
    assert b["decision"] == "APPROVE" and b["facts"] == {}


def test_empty_groups():
    assert decide([rule("R", {"all": []}, "HOLD", "NONE")])["decision"] == "HOLD"
    assert decide([rule("R", {"any": []}, "HOLD", "NONE")])["decision"] == "APPROVE"


def test_event_fields_are_readable_but_not_echoed():
    rules = [rule("R", {"all": [{"fact": "event.rail", "op": "eq", "value": "RTGS"},
                                {"fact": "event.memo", "op": "contains_any", "value": ["bonus"]},
                                {"fact": "event.customer.segment", "op": "eq", "value": "SALARIED"}]},
                  "HOLD", "SOCIAL_ENGINEERING_SCAM")]
    b = decide(rules, rail="RTGS", memo="Invest BONUS")
    assert b["decision"] == "HOLD" and b["facts"] == {}


def test_rules_update_replaces_whole_ruleset():
    r = play(start(S, rules=[rule("R1", AMT("gte", 1), "HOLD", "MULE_ACTIVITY")]),
             rules_update(S, 2, 1, [rule("R2", AMT("gte", 1), "DECLINE", "CARD_TESTING")]),
             transfer(S, 3, 2, 10))
    assert r[1][1]["decision"] == "ACK"
    assert r[2][1]["matched_rules"] == ["R2"] and r[2][1]["decision"] == "DECLINE"
