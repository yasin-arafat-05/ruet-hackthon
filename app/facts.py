"""Fact computation (Rule Language §1.5, §1.6).

`MISSING` is a sentinel: a fact that is absent, null, or not applicable.
Facts are computed lazily and cached per event.
"""

from __future__ import annotations

from datetime import date

from .keywords import BUILTIN_FACTS, FEATURES, MONEY_OUT, Feature

MISSING = object()


def get_path(ev: dict, path: str):
    """Dotted path into an event. Absent, null or through a non-object -> MISSING."""
    cur = ev
    for part in path.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return MISSING
        cur = cur[part]
    return MISSING if cur is None else cur


def _typed(v):
    """Identity for 'distinct values': values of different JSON types differ."""
    if isinstance(v, bool):
        return ("bool", v)
    if isinstance(v, (int, float)):
        return ("num", v)
    if isinstance(v, str):
        return ("str", v)
    return ("other", repr(v))


class FactContext:
    """Everything a rule may read for one event that reached the rule engine."""

    def __init__(self, ev: dict, t: int, history: list[tuple[int, dict]], available_before: int | None,
                 fraud_payees: set):
        self.ev = ev
        self.t = t                       # epoch seconds of ev.ts
        self.history = history           # [(epoch_ts, event)] earlier processed events in seq order
        self.available_before = available_before
        self.fraud_payees = fraud_payees
        self._cache: dict[str, object] = {}

    def get(self, name: str):
        if name not in self._cache:
            self._cache[name] = self._compute(name)
        return self._cache[name]

    # ------------------------------------------------------------------ dispatch
    def _compute(self, name: str):
        if name.startswith("event."):
            return get_path(self.ev, name[len("event."):])
        if name in BUILTIN_FACTS:
            return self._builtin(name)
        spec = FEATURES.get(name)
        if spec is not None:
            return self._feature(spec)
        return MISSING  # not in the keyword table

    # ------------------------------------------------------------------ built-ins
    def _builtin(self, name: str):
        ev, etype = self.ev, self.ev.get("type")
        if name.startswith("txn.") or name == "account.balance":
            if etype not in MONEY_OUT:
                return MISSING
            if name == "account.balance":
                return MISSING if self.available_before is None else self.available_before
            if name == "txn.hour":
                return int(ev["ts"][11:13])  # ts is always local Dhaka time (+06:00)
            if name == "txn.geo_is_home":
                geo = get_path(ev, "geo")
                if geo is MISSING:
                    return MISSING
                home = get_path(ev, "customer.home_geo")
                return home is not MISSING and geo == home
            if name == "txn.amount_pct_of_monthly_avg":
                avg = get_path(ev, "customer.avg_monthly_out")
                avg = avg if isinstance(avg, int) and not isinstance(avg, bool) else 0
                return (ev["amount"] * 100) // max(1, avg)
        if etype != "TRANSFER":
            return MISSING
        cp = ev.get("counterparty") or {}
        if name == "counterparty.is_new":
            return cp.get("first_seen") is None
        if name == "counterparty.first_seen_days":
            fs = cp.get("first_seen")
            if fs is None:
                return MISSING
            return (date.fromisoformat(ev["ts"][:10]) - date.fromisoformat(fs)).days
        if name == "counterparty.confirmed_fraud":
            return cp.get("account_id") in self.fraud_payees
        if name == "counterparty.mins_since_beneficiary_add":
            cust, payee = get_path(ev, "customer.id"), cp.get("account_id")
            if cust is MISSING or payee is None:
                return MISSING
            for ts, past in reversed(self.history):
                if (past.get("type") == "BENEFICIARY_ADD" and get_path(past, "customer.id") == cust
                        and get_path(past, "beneficiary.account_id") == payee):
                    return (self.t - ts) // 60
            return MISSING
        return MISSING

    # ------------------------------------------------------------------ features
    def _feature(self, f: Feature):
        key = get_path(self.ev, f.key)
        if key is MISSING:
            return MISSING

        def qualifies(e: dict) -> bool:
            return (e.get("type") in f.types and get_path(e, f.key) == key
                    and _typed(get_path(e, f.key)) == _typed(key)
                    and (f.filt is None or f.filt(e)))

        if f.agg in ("last", "mins_since"):
            for ts, past in reversed(self.history):
                if qualifies(past):
                    if f.agg == "mins_since":
                        return (self.t - ts) // 60
                    return get_path(past, f.field)
            return MISSING

        lo = self.t - f.window * 60
        events = [past for ts, past in self.history if lo <= ts <= self.t and qualifies(past)]
        if f.include_current and qualifies(self.ev):
            events.append(self.ev)

        if f.agg == "count":
            return len(events)
        if f.agg == "distinct":
            vals = {_typed(v) for v in (get_path(e, f.field) for e in events) if v is not MISSING}
            return len(vals)
        amounts = [e["amount"] for e in events
                   if isinstance(e.get("amount"), int) and not isinstance(e.get("amount"), bool)]
        if f.agg == "sum":
            return sum(amounts)
        if f.agg == "max":
            return max(amounts) if amounts else MISSING
        return MISSING
