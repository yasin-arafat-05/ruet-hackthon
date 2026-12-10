"""Ledger (10 marks) + bank mechanics: debits, holds, verdicts, internal transfers, freeze, capacity."""

from .conftest import (bill, cashout, card, play, rule, rules_update, salary, start, transfer, verdict)

S = "S-L"
ALWAYS = {"all": []}                      # always true
BIG = {"fact": "event.amount", "op": "gte", "value": 500}
TWO = {"A-1": 1000, "A-2": 50}


def body(r):
    return r[1]


def test_approve_debits_and_money_in_credits():
    r = play(start(S, accounts={"A-1": 1000}), transfer(S, 2, 1, 300), salary(S, 3, 2, 50),
             cashout(S, 4, 3, 100), card(S, 5, 4, 10), bill(S, 6, 5, 40))
    assert [body(x)["balance_after"] for x in r[1:]] == [700, 750, 650, 640, 600]
    assert body(r[2]) == {"decision": "APPROVE", "reason_codes": ["NONE"], "matched_rules": [], "actions": [],
                          "balance_after": 750, "facts": {}, "explanation": body(r[2])["explanation"]}


def test_insufficient_funds_and_exact_balance():
    r = play(start(S, accounts={"A-1": 100}), transfer(S, 2, 1, 101), transfer(S, 3, 2, 100))
    assert body(r[1])["decision"] == "DECLINE" and body(r[1])["reason_codes"] == ["INSUFFICIENT_FUNDS"]
    assert body(r[1])["matched_rules"] == [] and body(r[1])["actions"] == [] and body(r[1])["balance_after"] == 100
    assert body(r[2])["decision"] == "APPROVE" and body(r[2])["balance_after"] == 0


def test_insufficient_funds_is_checked_before_rules():
    r = play(start(S, accounts={"A-1": 100}, rules=[rule("R", ALWAYS, "HOLD", "MULE_ACTIVITY")]),
             transfer(S, 2, 1, 500))
    assert body(r[1])["reason_codes"] == ["INSUFFICIENT_FUNDS"]


def test_freeze_declines_later_money_out_but_not_money_in():
    rules = [rule("R-FZ", BIG, "DECLINE", "ACCOUNT_TAKEOVER", stop=True, freeze=True)]
    r = play(start(S, accounts={"A-1": 1000}, rules=rules), transfer(S, 2, 1, 600),
             transfer(S, 3, 2, 10), salary(S, 4, 3, 100), cashout(S, 5, 4, 10))
    assert body(r[1])["actions"] == [{"type": "FREEZE", "account_id": "A-1"}]
    assert body(r[1])["balance_after"] == 1000
    assert body(r[2])["reason_codes"] == ["ACCOUNT_FROZEN"] and body(r[2])["matched_rules"] == []
    assert body(r[3])["decision"] == "APPROVE" and body(r[3])["balance_after"] == 1100
    assert body(r[4])["reason_codes"] == ["ACCOUNT_FROZEN"]


def test_decline_without_freeze_flag_has_no_action():
    r = play(start(S, rules=[rule("R", BIG, "DECLINE", "MULE_ACTIVITY")]), transfer(S, 2, 1, 600),
             transfer(S, 3, 2, 600))
    assert body(r[1])["actions"] == [] and body(r[2])["decision"] == "DECLINE"


def test_hold_reserves_then_fraud_releases():
    r = play(start(S, accounts={"A-1": 1000}, rules=[rule("R", BIG, "HOLD", "MULE_ACTIVITY")]),
             transfer(S, 2, 1, 600), verdict(S, 3, 2, 2, "FRAUD"), transfer(S, 4, 3, 1))
    assert body(r[1])["decision"] == "HOLD" and body(r[1])["balance_after"] == 400
    assert body(r[2])["decision"] == "ACK"
    assert body(r[3])["balance_after"] == 999


def test_hold_then_legit_captures():
    r = play(start(S, accounts={"A-1": 1000}, rules=[rule("R", BIG, "HOLD", "MULE_ACTIVITY")]),
             transfer(S, 2, 1, 600), verdict(S, 3, 2, 2, "LEGIT"), verdict(S, 4, 3, 2, "FRAUD"),
             transfer(S, 5, 4, 1))
    assert body(r[4])["balance_after"] == 399   # captured; the second verdict changes nothing


def test_reserved_amount_lowers_available_for_funds_check():
    r = play(start(S, accounts={"A-1": 1000}, rules=[rule("R", BIG, "HOLD", "MULE_ACTIVITY")]),
             transfer(S, 2, 1, 600), transfer(S, 3, 2, 450))
    assert body(r[2])["reason_codes"] == ["INSUFFICIENT_FUNDS"]


def test_internal_transfer_credits_receiver_immediately_when_approved():
    r = play(start(S, accounts=TWO), transfer(S, 2, 1, 100, rail="INTERNAL", cp="A-2"),
             transfer(S, 3, 2, 150, acct="A-2", cust="C-2"))
    assert body(r[1])["balance_after"] == 900
    assert body(r[2])["decision"] == "APPROVE" and body(r[2])["balance_after"] == 0


def test_held_internal_transfer_credits_receiver_only_on_legit():
    rules = [rule("R", BIG, "HOLD", "MULE_ACTIVITY")]
    held = transfer(S, 2, 1, 600, rail="INTERNAL", cp="A-2")
    r = play(start(S, accounts=TWO, rules=rules), held, transfer(S, 3, 2, 60, acct="A-2", cust="C-2"),
             verdict(S, 4, 3, 2, "LEGIT"), transfer(S, 5, 4, 60, acct="A-2", cust="C-2"))
    assert body(r[2])["reason_codes"] == ["INSUFFICIENT_FUNDS"]      # not credited yet
    assert body(r[4])["decision"] == "APPROVE" and body(r[4])["balance_after"] == 590


def test_verdict_on_non_hold_or_future_has_no_money_effect():
    r = play(start(S, accounts={"A-1": 1000}), transfer(S, 2, 1, 100), verdict(S, 3, 2, 2, "FRAUD"),
             verdict(S, 4, 3, 9, "FRAUD"), verdict(S, 5, 4, 1, "LEGIT"), transfer(S, 6, 5, 1))
    assert body(r[5])["balance_after"] == 899


def test_fraud_verdict_marks_payee_confirmed_fraud_whatever_the_decision():
    cf = {"fact": "counterparty.confirmed_fraud", "op": "eq", "value": True}
    rules = [rule("R-CF", cf, "DECLINE", "MULE_ACTIVITY")]
    r = play(start(S, accounts={"A-1": 1000}, rules=rules),
             transfer(S, 2, 1, 5000, cp="X-BAD"),          # insufficient funds, but still a processed transfer
             verdict(S, 3, 2, 2, "FRAUD"),
             transfer(S, 4, 3, 10, cp="X-BAD"), transfer(S, 5, 4, 10, cp="X-OK"))
    assert body(r[3])["decision"] == "DECLINE" and body(r[3])["facts"] == {"counterparty.confirmed_fraud": True}
    assert body(r[4])["decision"] == "APPROVE" and body(r[4])["facts"] == {"counterparty.confirmed_fraud": False}


def test_hold_capacity_per_dhaka_hour():
    rules = [rule("R-H", BIG, "HOLD", "MULE_ACTIVITY")]
    # 22:01 and 22:30 share the hour 22; 23:00 is a new hour
    r = play(start(S, accounts={"A-1": 10000}, rules=rules, cap=1),
             transfer(S, 2, 1, 600), verdict(S, 3, 2, 2, "FRAUD"), transfer(S, 4, 30, 600),
             transfer(S, 5, 60, 600))
    assert body(r[1])["decision"] == "HOLD"
    assert body(r[3])["decision"] == "APPROVE"
    assert body(r[3])["reason_codes"] == ["HOLD_CAPACITY_EXCEEDED"]
    assert body(r[3])["matched_rules"] == ["R-H"]
    assert body(r[3])["balance_after"] == 10000 - 600
    assert body(r[4])["decision"] == "HOLD"


def test_default_hold_also_uses_capacity():
    r = play(start(S, default=("HOLD", "NONE"), cap=0), transfer(S, 2, 1, 10))
    assert body(r[1])["decision"] == "APPROVE" and body(r[1])["reason_codes"] == ["HOLD_CAPACITY_EXCEEDED"]


def test_account_balance_fact_is_available_before_event():
    bal = {"fact": "account.balance", "op": "lt", "value": 500}
    rules = [rule("R-H", BIG, "HOLD", "MULE_ACTIVITY"), rule("R-B", bal, "DECLINE", "MULE_ACTIVITY", priority=20)]
    r = play(start(S, accounts={"A-1": 1000}, rules=rules), transfer(S, 2, 1, 600), transfer(S, 3, 2, 10),
             rules_update(S, 4, 3, rules))
    assert body(r[2])["facts"]["account.balance"] == 400 and body(r[2])["decision"] == "DECLINE"
