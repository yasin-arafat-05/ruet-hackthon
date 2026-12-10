"""English rule text -> compiled rule, using the Claude API (allowed by Problem Statement §2).

Each enabled rule is compiled in parallel; results are cached by text (memory + Redis),
so a text seen once is never sent to the model again.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import os
import re
from pathlib import Path

import anthropic  # imported at startup: a lazy import blocks the event loop for ~2 s
import httpx

from .rules import CompiledRule, Ruleset, build_ruleset, validate_compiled

log = logging.getLogger("nightwatch.compiler")

# LLM_PROVIDER: "anthropic" (default, final) or "deepseek" (cheap, for testing)
PROVIDER = os.getenv("LLM_PROVIDER", "anthropic").lower()
MODEL = os.getenv("LLM_MODEL", "claude-opus-5-5")
DEEPSEEK_MODEL = os.getenv("DEEPSEEK_MODEL", "deepseek-flash")  # the cheap model
DEEPSEEK_BASE_URL = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com")
EFFORT = os.getenv("LLM_EFFORT", "low")          # latency matters: compile counts toward 8 s
CALL_TIMEOUT = float(os.getenv("LLM_TIMEOUT_S", "15"))  # the engine never waits more than 6 s anyway

SPEC = (Path(__file__).parent / "rule_language.md").read_text(encoding="utf-8")

SYSTEM = f"""You compile one fraud rule, spoken in English by a bank's risk desk, into an exact JSON rule.
The complete, authoritative specification of the rule language, the desk's wording conventions and the keyword
table follows. Use ONLY keywords from it.

<spec>
{SPEC}
</spec>

Output ONLY one JSON object, no prose, no code fence:
{{"when": <condition>, "decision": "APPROVE"|"HOLD"|"DECLINE",
 "reason": "ACCOUNT_TAKEOVER"|"MULE_ACTIVITY"|"SOCIAL_ENGINEERING_SCAM"|"CARD_TESTING"|"DORMANT_REACTIVATION"|"NONE",
 "freeze": true|false, "stop": true|false}}
where <condition> is {{"fact": <keyword>, "op": <operator>, "value": <value>}} | {{"all": [...]}} | {{"any": [...]}} | {{"not": <condition>}}.

Compilation rules:
- Translate exactly what is said, nothing more, nothing less. Follow the worked example in the spec (§1.7)
  closely: e.g. "a transfer to a payee they have never paid before" is just counterparty.is_new eq true.
- Map every phrase to exactly one keyword: event.<path>, a built-in fact, or an f.* feature. Pay attention to the
  key (same account / customer / card / device / payee), the event types counted, the window in minutes, filters,
  and whether the current event counts.
- If the text names something the keyword table does not define (a score, a window that is not listed, an unknown
  feature), still emit the leaf, with fact "undefined.<short_snake_name>". Never substitute a near match.
- Boundaries: "X or more"/"at least X" -> gte; "X or less"/"no more than X" -> lte; "more than X" -> gt;
  "less than X" -> lt; "is not equal to"/"is something other than" -> neq; "is one of" -> in; "is none of" -> not_in;
  "contains any of these, ignoring case" -> contains_any; "is missing or null" -> is_missing with value null;
  "it is not the case that ..." -> {{"not": ...}} over exactly the group it covers.
- Values keep their JSON type exactly as said: numbers as integers; booleans true/false; null; quoted text as the exact
  string (case, spacing, Bangla kept). When the type is named ("the number 1", "the string \\"7000\\""), use that type
  even if it does not match the fact. Plain-word enum values become the exact enum string ("sent by RTGS" -> "RTGS",
  "elderly customers" -> "ELDERLY", "aged 60 or more" -> "60+"). Lists keep every element in order; an empty list
  is [] and an empty group is {{"all": []}} or {{"any": []}}.
- Outcome: "approve"/"hold"/"decline" -> decision; "as an account takeover" etc. -> reason; "with no fraud reason"
  -> NONE; "freeze the account" -> freeze true (else false); "don't check any further rules" -> stop true,
  "keep checking the rest" -> stop false.
"""

_mem_cache: dict[str, dict] = {}
STATUS = {"compiled": 0, "failed": 0, "last_error": None, "last_ms": None}


def status() -> dict:
    """For /ready: is the compiler configured, and why did it last fail (never shows the key)."""
    key_env = "DEEPSEEK_API_KEY" if PROVIDER == "deepseek" else "ANTHROPIC_API_KEY"
    return {"provider": PROVIDER, "model": DEEPSEEK_MODEL if PROVIDER == "deepseek" else MODEL,
            "key_set": bool(os.getenv(key_env)), **STATUS}
_client = None
_http = None
_redis = None


def set_redis(r) -> None:
    global _redis
    _redis = r


def _get_client():
    global _client
    if _client is None:
        _client = anthropic.AsyncAnthropic(timeout=CALL_TIMEOUT, max_retries=0)
    return _client


def _get_http():
    global _http
    if _http is None:
        _http = httpx.AsyncClient(base_url=DEEPSEEK_BASE_URL, timeout=CALL_TIMEOUT)
    return _http


def warm_up() -> None:
    """Create the client at startup so the first night does not pay for it."""
    log.info("rule compiler: provider=%s model=%s", PROVIDER,
             DEEPSEEK_MODEL if PROVIDER == "deepseek" else MODEL)
    try:
        _get_http() if PROVIDER == "deepseek" else _get_client()
    except Exception:
        log.warning("LLM client not configured (API key missing?): rules will not compile")


async def _call_deepseek(text: str) -> dict:
    key = os.getenv("DEEPSEEK_API_KEY", "")
    if not key:
        raise ValueError("DEEPSEEK_API_KEY is not set")
    r = await _get_http().post("/chat/completions", headers={"Authorization": f"Bearer {key}"}, json={
        "model": DEEPSEEK_MODEL,
        "thinking": {"type": "disabled"},  # thinking is on by default: slower and dearer
        "temperature": 0,
        "max_tokens": 2000,
        "response_format": {"type": "json_object"},
        "messages": [{"role": "system", "content": SYSTEM},
                     {"role": "user", "content": f"Rule text:\n{text}"}],
    })
    if r.status_code != 200:
        raise ValueError(f"DeepSeek HTTP {r.status_code}: {r.text[:300]}")  # 401 bad key, 402 no balance
    return _extract_json(r.json()["choices"][0]["message"]["content"])


def _extract_json(text: str):
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < 0:
        raise ValueError("no JSON object in model output")
    return json.loads(text[start:end + 1])


async def _call_model(text: str) -> dict:
    if PROVIDER == "deepseek":
        return await _call_deepseek(text)
    client = _get_client()
    resp = await client.beta.messages.create(
        model=MODEL,
        max_tokens=16000,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        output_config={"effort": EFFORT},
        system=[{"type": "text", "text": SYSTEM, "cache_control": {"type": "ephemeral"}}],
        messages=[{"role": "user", "content": f"Rule text:\n{text}"}],
    )
    if resp.stop_reason == "refusal":
        raise ValueError("model refused")
    out = "".join(b.text for b in resp.content if b.type == "text")
    return _extract_json(out)


async def compile_text(text: str) -> dict:
    """Compile one rule text. Raises on failure."""
    model = DEEPSEEK_MODEL if PROVIDER == "deepseek" else MODEL
    # provider/model in the key: switching to Claude later never reuses DeepSeek's answers
    key = f"nw:rule:{PROVIDER}:{model}:" + hashlib.sha256(text.encode()).hexdigest()
    if key in _mem_cache:
        return _mem_cache[key]
    if _redis is not None:
        try:
            raw = await _redis.get(key)
            if raw:
                _mem_cache[key] = json.loads(raw)
                return _mem_cache[key]
        except Exception:
            log.warning("redis get failed for rule cache")
    last_err: Exception | None = None
    for _attempt in range(2):
        try:
            obj = await _call_model(text)
            if validate_compiled(obj):
                obj.setdefault("freeze", False)
                if obj["decision"] != "DECLINE":
                    obj["freeze"] = False
                _mem_cache[key] = obj
                if _redis is not None:
                    try:
                        await _redis.set(key, json.dumps(obj))
                    except Exception:
                        log.warning("redis set failed for rule cache")
                return obj
            last_err = ValueError(f"invalid compiled rule: {obj}")
        except Exception as e:  # network, timeout, bad JSON
            last_err = e
    raise last_err or ValueError("compile failed")


# Hook for tests: replace with a function text -> compiled dict.
COMPILE_OVERRIDE = None


async def compile_ruleset(rs: dict) -> tuple[Ruleset, bool]:
    """Returns (ruleset, ok). Rules that fail to compile are left out (they never match)."""
    enabled = [r for r in rs.get("rules", []) if r.get("enabled")]

    async def one(r):
        try:
            if COMPILE_OVERRIDE is not None:
                obj = COMPILE_OVERRIDE(r["text"])
            else:
                t0 = asyncio.get_running_loop().time()
                obj = await compile_text(r["text"])
                STATUS["last_ms"] = round((asyncio.get_running_loop().time() - t0) * 1000)
            STATUS["compiled"] += 1
            return CompiledRule(r["id"], r["priority"], obj["when"], obj["decision"], obj["reason"],
                                bool(obj.get("freeze", False)) and obj["decision"] == "DECLINE", obj["stop"])
        except Exception as e:
            log.exception("could not compile rule %s", r.get("id"))
            STATUS["failed"] += 1
            STATUS["last_error"] = f"{type(e).__name__}: {e}"[:300]
            return None

    results = await asyncio.gather(*(one(r) for r in enabled))
    compiled = [c for c in results if c is not None]
    ok = len(compiled) == len(enabled)
    log.info("compiled ruleset %s: %d/%d rules", rs.get("version"), len(compiled), len(enabled))
    return build_ruleset(rs.get("default", {}), compiled), ok
