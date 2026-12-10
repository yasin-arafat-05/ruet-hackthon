# Test Rubric

Every judging dimension (Problem Statement §11) mapped to the tests that cover it.
Run with `pytest -q`. The LLM compiler is replaced by a fake in tests (a rule's text is its compiled JSON),
so the suite is deterministic and needs no API key.

| Dimension | Marks | Test file | Edge cases covered |
|---|---|---|---|
| Facts & features | 18 | `tests/test_facts.py` | Window includes both ends (exactly W min in, W min 1 s out); "current event counts" only for `_inc`, `agents`, `senders`, `cp_senders`, `card_max_120m`; key missing on current event → null; `0 if none` vs missing for `max`/`last`/`mins_since`; `last_memo` uses the latest event even without a memo; minutes floored; distinct counts; amount filters (≥10000, ≤100, new payee); built-ins `txn.hour`, `txn.geo_is_home` (missing on card), `amount_pct` with `avg_monthly_out = 0`, `first_seen_days`, `mins_since_beneficiary_add`, `confirmed_fraud`; history includes declined events; features see events from before a `RULES_UPDATE` |
| Rule engine | 14 | `tests/test_rules.py` | Every operator; missing / null → false (also `neq`, `not_in`); `not` over missing → true; booleans are not numbers; mixed types in `in`; `contains_any` NFC + case + Bangla + empty string / empty list; `is_missing`; empty `all` / `any`; priority then id order; `stop` only when matched; disabled rules skipped and their facts not echoed; default when nothing matches; matched rule overrides default; undefined facts read missing and are not echoed; `event.*` readable but not echoed; `RULES_UPDATE` replaces the whole ruleset |
| Concurrency | 12 | `tests/test_isolation_concurrency.py` | 30 simultaneous, shuffled withdrawals on one account → exactly the affordable ones approved, never negative; 10 nights in parallel |
| Out-of-order | 12 | `tests/test_ordering.py` | Reversed wave processed in seq order; full shuffled wave; lost event given up after `gap_timeout_ms`; two lost in a row; missing event arriving within the gap is used; late copy → `409 STALE_SEQ` and never enters history |
| Consequences (Taka) | 12 | all of the above | Comes from applying the rules exactly: no rules of our own |
| Ledger | 10 | `tests/test_ledger.py` | Debit / credit for all 6 money types; insufficient funds (and exact balance allowed); funds checked before rules; freeze: later money-out declined, money-in still credited; decline without `freeze` has no action; HOLD reserves; FRAUD releases; LEGIT captures; a second verdict changes nothing; INTERNAL credits the receiver immediately, or only on LEGIT if held; verdict on non-HOLD / future seq has no money effect; FRAUD marks the payee even when the transfer was declined; hold capacity per Dhaka hour (also for a default HOLD), capacity not returned by a verdict; `account.balance` after a reservation |
| Idempotency | 9 | `tests/test_idempotency.py` | Duplicate → identical answer; duplicate after rules changed → old answer; money applied once; changed payload → `409 PAYLOAD_MISMATCH` and no state change; `received_at`-only difference is a duplicate; duplicate `SESSION_START`; duplicate arriving while still buffered |
| Validation | 7 | `tests/test_validation.py` | `MALFORMED_JSON` (bad JSON, array, string, empty); `MISSING_FIELD` (absent or null); `INVALID_FIELD` (amount 0 / negative / float / string / bool, bad rail / enum / timestamp / memo type); `UNKNOWN_TYPE`; `UNKNOWN_SESSION`; `UNKNOWN_ACCOUNT` (own account, INTERNAL payee); `first_seen` key required but may be null; unknown extra fields ignored; an invalid event does not take its seq's turn |
| Isolation | 6 | `tests/test_isolation_concurrency.py` | Same account ids and seqs in two nights never mix |
| End to end | – | `tests/test_night0.py` | Night 0 (P-03) with every expected status, decision, reason, matched rule, balance and fact |

## Assumptions (the spec is silent)

- **Several matched rules:** the most severe decision wins (DECLINE > HOLD > APPROVE); `reason_codes` are the matched rules' reasons in evaluation order, de-duplicated, with `NONE` dropped when another reason is present. One function: `app/rules.py → evaluate`.
- **Duplicates:** compared without `received_at` (network-dependent).
- **Compilation:** the `SESSION_START` / `RULES_UPDATE` is ACKed at once (the expected answer is always the ACK); the compile runs in the background and the next money event waits for it. A rule that cannot be compiled never matches; if a whole `RULES_UPDATE` fails, the previous ruleset stays in force.
