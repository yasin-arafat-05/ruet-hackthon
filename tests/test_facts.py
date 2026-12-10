"""Facts & features (18 marks): built-in facts and f.* features (Rule Language §1.5-§1.6, §2)."""

from app.facts import MISSING, FactContext
from app.validation import parse_ts

from .conftest import (bill, beneficiary_add, card, cashout, ev, customer, login, play, rule, sim_swap, start,
                       transfer, ts)

S = "S-F"


def ctx(current, *history, available=1000, fraud=()):
    hist = [(parse_ts(e["ts"]), e) for e in history]
    return FactContext(current, parse_ts(current["ts"]), hist, available, set(fraud))


def f(name, current, *history, **kw):
    v = ctx(current, *history, **kw).get(name)
    return None if v is MISSING else v


# ---------------------------------------------------------------- windows
def test_window_includes_both_ends():
    cur = transfer(S, 9, 20, 10)
    at_edge = transfer(S, 2, 10, 10)          # exactly 10 minutes before
    just_out = transfer(S, 3, 10, 10)
    just_out["ts"] = "2026-12-10T22:09:59+06:00"  # 10 min 1 s before
    assert f("f.out_count_10m", cur, at_edge) == 1
    assert f("f.out_count_10m", cur, just_out) == 0


def test_current_event_counts_only_for_inc_features():
    cur = transfer(S, 9, 20, 100)
    past = cashout(S, 2, 10, 50)
    assert f("f.out_sum_30m", cur, past) == 50
    assert f("f.out_sum_30m_inc", cur, past) == 150
    assert f("f.out_sum_30m", cur) == 0


def test_out_count_covers_the_four_outgoing_kinds_of_same_account():
    cur = transfer(S, 9, 20, 1)
    hist = [transfer(S, 2, 11, 1), cashout(S, 3, 12, 1), card(S, 4, 13, 1), bill(S, 5, 14, 1),
            transfer(S, 6, 15, 1, acct="A-2", cust="C-2"), login(S, 7, 16)]
    assert f("f.out_count_10m", cur, *hist) == 4
    assert f("f.mins_since_out", cur, *hist) == 6   # account A-1's latest is the bill at 14


def test_max_is_missing_when_none_and_zero_counts_otherwise():
    cur = transfer(S, 9, 20, 1)
    assert f("f.tr_max_60m", cur) is None
    assert f("f.bills_20m", cur) == 0
    assert f("f.tr_max_60m", cur, transfer(S, 2, 1, 70), transfer(S, 3, 2, 30)) == 70


def test_key_missing_on_current_event_makes_feature_missing():
    cur = transfer(S, 9, 20, 1)            # a transfer has no card_id
    assert f("f.card_30m", cur, card(S, 2, 10, 5)) is None
    cur_card = card(S, 9, 20, 1)           # a card payment has no device_id
    assert f("f.dev_big_60m", cur_card) is None


def test_card_features_by_card():
    cur = card(S, 9, 20, 500)
    hist = [card(S, 2, 12, 50), card(S, 3, 15, 90), card(S, 4, 18, 101), card(S, 5, 19, 10, card_id="CARD-2")]
    assert f("f.card_count_10m", cur, *hist) == 3
    assert f("f.small_card_10m", cur, *hist) == 2          # amount at most 100
    assert f("f.card_cnt_5m", cur, *hist) == 2
    assert f("f.card_max_30m", cur, *hist) == 101
    assert f("f.card_max_120m", cur, *hist) == 500         # current counts


def test_failed_logins_by_customer_and_device():
    cur = transfer(S, 9, 50, 1, device="D-1")
    hist = [login(S, 2, 10, success=False, device="D-1"), login(S, 3, 30, success=False, device="D-2"),
            login(S, 4, 40, success=True), login(S, 5, 45, success=False, cust="C-2", device="D-1")]
    assert f("f.failed_logins_45m", cur, *hist) == 2
    assert f("f.failed_logins_20m", cur, *hist) == 1
    assert f("f.dev_fail_30m", cur, *hist) == 1            # device D-1 within 30 min: C-2's login
    assert f("f.mins_since_fail", cur, *hist) == 20
    assert f("f.mins_since_login", cur, *hist) == 10
    assert f("f.devices_60m", cur, *hist) == 2
    assert f("f.dev_people_60m", cur, *hist) == 2


def test_mins_since_is_floored():
    cur = transfer(S, 9, 0, 1)
    cur["ts"] = "2026-12-10T22:10:59+06:00"
    swap = sim_swap(S, 2, 0)
    swap["ts"] = "2026-12-10T22:09:00+06:00"
    assert f("f.mins_since_sim_swap", cur, swap) == 1


def test_last_memo_uses_latest_event_even_without_memo():
    cur = transfer(S, 9, 20, 1)
    assert f("f.last_memo", cur, transfer(S, 2, 1, 1, memo="gift"), transfer(S, 3, 2, 1)) is None
    assert f("f.last_memo", cur, transfer(S, 2, 1, 1, memo="gift")) == "gift"
    assert f("f.last_out_memo", cur, transfer(S, 2, 1, 1), cashout(S, 3, 2, 1, memo="cash")) == "cash"


def test_payee_features_count_distinct_senders():
    cur = transfer(S, 9, 20, 1, cp="X-M", acct="A-1")
    hist = [transfer(S, 2, 2, 1, cp="X-M", acct="A-2", cust="C-2"),
            transfer(S, 3, 4, 1, cp="X-M", acct="A-2", cust="C-2"),
            transfer(S, 4, 14, 1, cp="X-M", acct="A-3", cust="C-3"),
            transfer(S, 5, 15, 1, cp="X-OTHER", acct="A-4", cust="C-4")]
    assert f("f.payers_60m", cur, *hist) == 2
    assert f("f.senders_to_cp_60m", cur, *hist) == 3      # current counts
    assert f("f.senders_15m", cur, *hist) == 2            # A-3 (min 14 is in [5,20]) + current


def test_sum_and_filters():
    cur = transfer(S, 9, 60, 1)
    hist = [transfer(S, 2, 10, 300, first_seen=None), transfer(S, 3, 20, 200, first_seen="2025-01-01"),
            cashout(S, 4, 30, 10000), login(S, 5, 40)]
    assert f("f.out_new_sum_90m", cur, *hist) == 300
    assert f("f.cust_amt_60m", cur, *hist) == 500         # transfers only; logins have no amount
    assert f("f.cash_max_45m", cur, *hist) == 10000
    assert f("f.cash_count_60m", cur, *hist) == 1
    cur_dev = transfer(S, 9, 60, 1, device="D-1")
    assert f("f.dev_big_60m", cur_dev, transfer(S, 2, 10, 10000), transfer(S, 3, 11, 9999)) == 1


def test_agents_counts_distinct_agents_including_current():
    cur = cashout(S, 9, 60, 1, agent="AG-3")
    assert f("f.agents_90m", cur, cashout(S, 2, 10, 1, agent="AG-1"), cashout(S, 3, 20, 1, agent="AG-1")) == 2


def test_device_change_and_reset_features():
    dc = ev(S, 2, "DEVICE_CHANGE", 10, customer=customer(), old_device_id="D-1", new_device_id="D-9")
    pr = ev(S, 3, "PASSWORD_RESET", 15, customer=customer(), device_id="D-9", method="CALL_CENTER")
    cur = transfer(S, 9, 20, 1)
    assert f("f.new_device", cur, dc, pr) == "D-9"
    assert f("f.mins_since_device_change", cur, dc, pr) == 10
    assert f("f.last_reset_method", cur, dc, pr) == "CALL_CENTER"
    assert f("f.mins_since_reset", cur, dc, pr) == 5


# ---------------------------------------------------------------- built-ins
def test_builtin_txn_facts():
    cur = transfer(S, 9, 75, 45001, geo="Rajshahi", avg_monthly_out=30000)   # 23:15
    assert f("txn.hour", cur) == 23
    assert f("txn.geo_is_home", cur) is False
    assert f("txn.amount_pct_of_monthly_avg", cur) == 150   # floor(4500100/30000)
    zero = transfer(S, 9, 1, 7, avg_monthly_out=0)
    assert f("txn.amount_pct_of_monthly_avg", zero) == 700
    assert f("txn.geo_is_home", card(S, 9, 1, 5)) is None   # card payment carries no geo
    assert f("account.balance", cur, available=777) == 777


def test_counterparty_facts():
    cur = transfer(S, 9, 20, 1, cp="X-9", first_seen="2026-12-01")
    assert f("counterparty.is_new", cur) is False
    assert f("counterparty.first_seen_days", cur) == 9
    assert f("counterparty.first_seen_days", transfer(S, 9, 20, 1)) is None
    assert f("counterparty.confirmed_fraud", cur, fraud={"X-9"}) is True
    assert f("counterparty.mins_since_beneficiary_add", cur, beneficiary_add(S, 2, 5, account="X-9"),
             beneficiary_add(S, 3, 7, account="X-1")) == 15
    assert f("counterparty.mins_since_beneficiary_add", cur) is None
    assert f("counterparty.is_new", card(S, 9, 1, 5)) is None


def test_history_contains_declined_events():
    rules = [rule("R", {"fact": "f.out_count_10m", "op": "gte", "value": 1}, "HOLD", "MULE_ACTIVITY")]
    r = play(start(S, accounts={"A-1": 100}, rules=rules), transfer(S, 2, 1, 500), transfer(S, 3, 2, 10))
    assert r[1][1]["reason_codes"] == ["INSUFFICIENT_FUNDS"]
    assert r[2][1]["decision"] == "HOLD" and r[2][1]["facts"] == {"f.out_count_10m": 1}


def test_feature_sees_events_before_the_rules_update():
    from .conftest import rules_update
    rules = [rule("R", {"fact": "f.failed_logins_45m", "op": "gte", "value": 2}, "HOLD", "ACCOUNT_TAKEOVER")]
    r = play(start(S), login(S, 2, 1), login(S, 3, 2), rules_update(S, 4, 3, rules), transfer(S, 5, 4, 10))
    assert r[4][1]["decision"] == "HOLD" and r[4][1]["facts"] == {"f.failed_logins_45m": 2}


def test_ts_helper():
    assert ts(75) == "2026-12-10T23:15:00+06:00"
