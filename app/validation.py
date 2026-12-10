"""Request validation (Problem Statement §7, §8.4). Returns an error code or None."""

from __future__ import annotations

import re
from datetime import date, datetime

from .keywords import EVENT_TYPES, MONEY_IN, MONEY_OUT

TS_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\+06:00$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

SEGMENTS = {"STUDENT", "SALARIED", "BUSINESS", "ELDERLY", "EXPAT_FAMILY", "GENERAL"}
AGE_BANDS = {"18-25", "26-35", "36-45", "46-59", "60+"}
RAILS = {"NPSB", "BEFTN", "RTGS", "INTERNAL"}
ENTRY_MODES = {"ONLINE", "POS"}
VERDICTS = {"FRAUD", "LEGIT"}

MISSING_FIELD, INVALID_FIELD = "MISSING_FIELD", "INVALID_FIELD"


class Invalid(Exception):
    def __init__(self, code: str):
        self.code = code


def is_int(v) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def parse_ts(v) -> int | None:
    """Epoch seconds, or None if malformed."""
    if not isinstance(v, str) or not TS_RE.match(v):
        return None
    try:
        return int(datetime.fromisoformat(v).timestamp())
    except ValueError:
        return None


def _req(obj: dict, key: str):
    if key not in obj or obj[key] is None:
        raise Invalid(MISSING_FIELD)
    return obj[key]


def _str(obj, key):
    v = _req(obj, key)
    if not isinstance(v, str):
        raise Invalid(INVALID_FIELD)
    return v


def _enum(obj, key, allowed):
    v = _req(obj, key)
    if not isinstance(v, str) or v not in allowed:
        raise Invalid(INVALID_FIELD)
    return v


def _int(obj, key, minimum=None):
    v = _req(obj, key)
    if not is_int(v) or (minimum is not None and v < minimum):
        raise Invalid(INVALID_FIELD)
    return v


def _obj(obj, key):
    v = _req(obj, key)
    if not isinstance(v, dict):
        raise Invalid(INVALID_FIELD)
    return v


def _ts(obj, key):
    if parse_ts(_req(obj, key)) is None:
        raise Invalid(INVALID_FIELD)


def _customer(ev):
    c = _obj(ev, "customer")
    _str(c, "id")
    _enum(c, "segment", SEGMENTS)
    _enum(c, "age_band", AGE_BANDS)
    _int(c, "account_age_days", 0)
    _int(c, "last_active_days", 0)
    _int(c, "avg_monthly_out", 0)
    _str(c, "home_geo")


def _memo(ev):
    if ev.get("memo") is not None and not isinstance(ev["memo"], str):
        raise Invalid(INVALID_FIELD)


def validate_envelope(ev: dict) -> None:
    for k in ("session_id", "seq", "type", "ts", "received_at"):
        _req(ev, k)
    if not isinstance(ev["session_id"], str):
        raise Invalid(INVALID_FIELD)
    if not isinstance(ev["type"], str):
        raise Invalid(INVALID_FIELD)
    if ev["type"] not in EVENT_TYPES:
        raise Invalid("UNKNOWN_TYPE")
    if not is_int(ev["seq"]) or ev["seq"] < 1:
        raise Invalid(INVALID_FIELD)
    _ts(ev, "ts")
    _ts(ev, "received_at")


def validate_fields(ev: dict) -> None:
    """Type-specific fields. Account existence is checked by the engine (UNKNOWN_ACCOUNT)."""
    t = ev["type"]
    if t in MONEY_IN or t in MONEY_OUT:
        _customer(ev)
        _str(ev, "account_id")
        _int(ev, "amount", 1)
    if t == "TRANSFER":
        _enum(ev, "rail", RAILS)
        _str(ev, "device_id")
        _str(ev, "geo")
        cp = _obj(ev, "counterparty")
        _str(cp, "account_id")
        _str(cp, "bank")
        _str(cp, "name")
        if "first_seen" not in cp:
            raise Invalid(MISSING_FIELD)
        fs = cp["first_seen"]
        if fs is not None:
            if not isinstance(fs, str) or not DATE_RE.match(fs):
                raise Invalid(INVALID_FIELD)
            try:
                date.fromisoformat(fs)
            except ValueError:
                raise Invalid(INVALID_FIELD) from None
        _memo(ev)
    elif t == "MFS_CASHOUT":
        _str(ev, "agent_id")
        _str(ev, "geo")
        _memo(ev)
    elif t == "CARD_TXN":
        _str(ev, "card_id")
        m = _obj(ev, "merchant")
        _str(m, "id")
        _str(m, "category")
        _str(m, "country")
        _enum(ev, "entry_mode", ENTRY_MODES)
    elif t == "BILL_PAY":
        _str(ev, "biller_category")
    elif t == "SALARY_CREDIT":
        _str(ev, "source")
    elif t == "REMITTANCE_IN":
        _str(ev, "source_country")
    elif t == "LOGIN":
        _customer(ev)
        _str(ev, "device_id")
        _str(ev, "geo")
        if not isinstance(_req(ev, "success"), bool):
            raise Invalid(INVALID_FIELD)
    elif t == "DEVICE_CHANGE":
        _customer(ev)
        _str(ev, "old_device_id")
        _str(ev, "new_device_id")
    elif t == "PASSWORD_RESET":
        _customer(ev)
        _str(ev, "device_id")
        _str(ev, "method")
    elif t == "SIM_SWAP":
        _customer(ev)
    elif t == "BENEFICIARY_ADD":
        _customer(ev)
        b = _obj(ev, "beneficiary")
        _str(b, "account_id")
        _str(b, "bank")
        _str(b, "name")
    elif t == "ANALYST_VERDICT":
        _int(ev, "ref_seq", 1)
        _enum(ev, "verdict", VERDICTS)
    elif t == "RULES_UPDATE":
        _ruleset(_obj(ev, "rules"))
    elif t == "SESSION_START":
        cfg = _obj(ev, "config")
        _ts(cfg, "night_start")
        _ts(cfg, "night_end")
        _int(cfg, "hold_capacity_per_hour", 0)
        _int(cfg, "gap_timeout_ms", 0)
        accounts = _req(cfg, "accounts")
        if not isinstance(accounts, list):
            raise Invalid(INVALID_FIELD)
        for a in accounts:
            if not isinstance(a, dict):
                raise Invalid(INVALID_FIELD)
            _str(a, "account_id")
            _str(a, "customer_id")
            _int(a, "balance")
        _ruleset(_obj(cfg, "rules"))


def _ruleset(rs: dict) -> None:
    d = _obj(rs, "default")
    _req(d, "decision")
    _req(d, "reason")
    rules = _req(rs, "rules")
    if not isinstance(rules, list):
        raise Invalid(INVALID_FIELD)
    for r in rules:
        if not isinstance(r, dict):
            raise Invalid(INVALID_FIELD)
        _str(r, "id")
        _int(r, "priority")
        if not isinstance(_req(r, "enabled"), bool):
            raise Invalid(INVALID_FIELD)
        _str(r, "text")
