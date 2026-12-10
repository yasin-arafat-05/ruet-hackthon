"""Keyword table (Rule Language §2): built-in facts and features."""

from __future__ import annotations

from dataclasses import dataclass
from dataclasses import field as dc_field
from typing import Callable

MONEY_IN = frozenset({"SALARY_CREDIT", "REMITTANCE_IN"})
MONEY_OUT = frozenset({"TRANSFER", "MFS_CASHOUT", "CARD_TXN", "BILL_PAY"})
OUT_TYPES = MONEY_OUT

EVENT_TYPES = frozenset({
    "ANALYST_VERDICT", "BENEFICIARY_ADD", "BILL_PAY", "CARD_TXN", "DEVICE_CHANGE",
    "LOGIN", "MFS_CASHOUT", "PASSWORD_RESET", "REMITTANCE_IN", "RULES_UPDATE",
    "SALARY_CREDIT", "SESSION_END", "SESSION_START", "SIM_SWAP", "TRANSFER",
})

DECISIONS = ("APPROVE", "HOLD", "DECLINE")
SEVERITY = {"APPROVE": 0, "HOLD": 1, "DECLINE": 2}
REASONS = frozenset({
    "ACCOUNT_TAKEOVER", "MULE_ACTIVITY", "SOCIAL_ENGINEERING_SCAM",
    "CARD_TESTING", "DORMANT_REACTIVATION", "NONE",
})
OPERATORS = frozenset({
    "eq", "neq", "gt", "gte", "lt", "lte", "in", "not_in", "contains_any", "is_missing",
})

BUILTIN_FACTS = frozenset({
    "account.balance", "txn.hour", "txn.geo_is_home", "txn.amount_pct_of_monthly_avg",
    "counterparty.is_new", "counterparty.first_seen_days", "counterparty.confirmed_fraud",
    "counterparty.mins_since_beneficiary_add",
})


@dataclass(frozen=True)
class Feature:
    types: frozenset          # event types that count
    key: str                  # dotted path shared with the current event
    agg: str                  # count | distinct | sum | max | last | mins_since
    window: int | None = None  # minutes; None = whole night (last / mins_since)
    include_current: bool = False
    field: str | None = None  # distinct: value path; last: value path
    filt: Callable[[dict], bool] | None = dc_field(default=None, compare=False)


def _failed(e: dict) -> bool:
    return e.get("success") is False


def _succeeded(e: dict) -> bool:
    return e.get("success") is True


def _big(e: dict) -> bool:
    a = e.get("amount")
    return isinstance(a, int) and not isinstance(a, bool) and a >= 10000


def _small(e: dict) -> bool:
    a = e.get("amount")
    return isinstance(a, int) and not isinstance(a, bool) and a <= 100


def _new_payee(e: dict) -> bool:
    cp = e.get("counterparty")
    return not isinstance(cp, dict) or cp.get("first_seen") is None


T = frozenset
ACC, CUST, CARD, DEV, CP = "account_id", "customer.id", "card_id", "device_id", "counterparty.account_id"

FEATURES: dict[str, Feature] = {
    "f.agents_90m": Feature(T({"MFS_CASHOUT"}), ACC, "distinct", 90, True, "agent_id"),
    "f.bills_20m": Feature(T({"BILL_PAY"}), ACC, "count", 20),
    "f.card_30m": Feature(T({"CARD_TXN"}), CARD, "count", 30),
    "f.card_cnt_5m": Feature(T({"CARD_TXN"}), CARD, "count", 5),
    "f.card_count_10m": Feature(T({"CARD_TXN"}), CARD, "count", 10),
    "f.card_max_120m": Feature(T({"CARD_TXN"}), CARD, "max", 120, True),
    "f.card_max_30m": Feature(T({"CARD_TXN"}), CARD, "max", 30),
    "f.card_txn_15m": Feature(T({"CARD_TXN"}), CARD, "count", 15),
    "f.cash_count_60m": Feature(T({"MFS_CASHOUT"}), CUST, "count", 60),
    "f.cash_max_45m": Feature(T({"MFS_CASHOUT"}), ACC, "max", 45),
    "f.cashouts_10m": Feature(T({"MFS_CASHOUT"}), ACC, "count", 10),
    "f.cp_senders_30m": Feature(T({"TRANSFER"}), CP, "distinct", 30, True, "account_id"),
    "f.cust_amt_60m": Feature(T({"TRANSFER", "LOGIN"}), CUST, "sum", 60),
    "f.dev_big_60m": Feature(T({"TRANSFER", "MFS_CASHOUT"}), DEV, "count", 60, filt=_big),
    "f.dev_fail_30m": Feature(T({"LOGIN"}), DEV, "count", 30, filt=_failed),
    "f.dev_people_60m": Feature(T({"LOGIN", "TRANSFER"}), DEV, "distinct", 60, False, "customer.id"),
    "f.devices_60m": Feature(T({"LOGIN"}), CUST, "distinct", 60, False, "device_id"),
    "f.failed_25m": Feature(T({"LOGIN"}), CUST, "count", 25, filt=_failed),
    "f.last_memo": Feature(T({"TRANSFER"}), ACC, "last", field="memo"),
    "f.last_out_memo": Feature(T({"TRANSFER", "MFS_CASHOUT"}), ACC, "last", field="memo"),
    "f.last_reset_method": Feature(T({"PASSWORD_RESET"}), CUST, "last", field="method"),
    "f.mins_since_device_change": Feature(T({"DEVICE_CHANGE"}), CUST, "mins_since"),
    "f.mins_since_fail": Feature(T({"LOGIN"}), CUST, "mins_since", filt=_failed),
    "f.mins_since_login": Feature(T({"LOGIN"}), CUST, "mins_since", filt=_succeeded),
    "f.mins_since_out": Feature(OUT_TYPES, ACC, "mins_since"),
    "f.mins_since_reset": Feature(T({"PASSWORD_RESET"}), CUST, "mins_since"),
    "f.mins_since_sim_swap": Feature(T({"SIM_SWAP"}), CUST, "mins_since"),
    "f.new_device": Feature(T({"DEVICE_CHANGE"}), CUST, "last", field="new_device_id"),
    "f.out_cnt_60m": Feature(OUT_TYPES, ACC, "count", 60),
    "f.out_new_sum_90m": Feature(T({"TRANSFER"}), ACC, "sum", 90, filt=_new_payee),
    "f.out_sum_30m_inc": Feature(OUT_TYPES, ACC, "sum", 30, True),
    "f.payers_60m": Feature(T({"TRANSFER"}), CP, "distinct", 60, False, "account_id"),
    "f.senders_15m": Feature(T({"TRANSFER"}), CP, "distinct", 15, True, "account_id"),
    "f.senders_to_cp_60m": Feature(T({"TRANSFER"}), CP, "distinct", 60, True, "account_id"),
    "f.small_card_10m": Feature(T({"CARD_TXN"}), CARD, "count", 10, filt=_small),
    "f.tr_max_60m": Feature(T({"TRANSFER"}), ACC, "max", 60),
}
for _n in (20, 30, 45, 60):
    FEATURES[f"f.failed_logins_{_n}m"] = Feature(T({"LOGIN"}), CUST, "count", _n, filt=_failed)
for _n in (10, 15, 20, 25, 30):
    FEATURES[f"f.out_count_{_n}m"] = Feature(OUT_TYPES, ACC, "count", _n)
for _n in (15, 30, 60, 90):
    FEATURES[f"f.out_sum_{_n}m"] = Feature(OUT_TYPES, ACC, "sum", _n)


def is_known_fact(name: str) -> bool:
    """Fact names graded in `facts` (event.* is read but never echoed)."""
    return name in BUILTIN_FACTS or name in FEATURES
