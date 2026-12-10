# Night Watch — Judging Criteria

Summary of how Mission 01 is evaluated (from Problem Statement §5, §6, §11, §12, §13).
Evaluation is **fully automated**: after 10:00 PM on 10 Dec the grader replays hidden
nights against our deployed HTTPS service for **48 hours** (until 12 Dec, 10:00 PM).

## 1. Hard requirements (if any of these fails, marks are lost)

| Requirement | Detail | How we cover it |
|---|---|---|
| Public HTTPS base URL | Grader calls only `GET /health` and `POST /decide` | nginx + Let's Encrypt (`nginx.conf`, `certbot` service) |
| `GET /health` | Must return HTTP 200 `{"status":"ok"}` within 90 s of the first call | Endpoint has no dependencies; checked in CI and after every deploy |
| Per-request timeout | Each `/decide` answered within **8 s**, including events held back for ordering | nginx `proxy_read_timeout 10s`; replay script reports the slowest request |
| Uptime | Up for the full 48 h window. When the server is down, every check fails, and there are no reruns | `restart: unless-stopped` on every container; Docker healthchecks |
| Load | Several nights at once, bursts of about 30 requests | No rate limiting in nginx; async app |
| Freeze | No redeploys or commits after 10:00 PM on 10 Dec | CI deploys only on push to `main`, so stop pushing at 10 PM |

## 2. Scoring: 100 marks over nine dimensions

Every graded field of every response is one *check*: HTTP status / error code, `decision`,
`reason_codes`, `matched_rules`, `actions`, `balance_after`, and each value inside `facts`
(`explanation` is **not** scored).

**Dimension marks = marks × (checks passed in that dimension ÷ checks in that dimension)**

| # | Dimension | Marks | What it tests |
|---|---|---|---|
| 1 | Facts & features | **18** | Correct values of built-in facts (`account.balance`, `txn.hour`, `counterparty.is_new`, …) and `f.*` features computed from the night's history |
| 2 | Rule engine | **14** | English rule text compiled correctly; priority / id order, `stop`, `enabled`, default, operators, missing-fact semantics |
| 3 | Concurrency | **12** | Rush hour: many simultaneous requests on the same account. Never approve more than the balance allows |
| 4 | Out-of-order handling | **12** | Reorder events by `seq`; `gap_timeout_ms` (1500 ms) for lost events; `STALE_SEQ` for late copies |
| 5 | Consequences (Taka) | **12** | Taka saved compared with the reference service (see §3) |
| 6 | Ledger | **10** | Balances, holds, captures and releases, internal transfer credits, freezes |
| 7 | Idempotency | **9** | A duplicate `seq` gets exactly the first answer; a changed payload gets `409 PAYLOAD_MISMATCH` |
| 8 | Validation | **7** | `400` errors: `MALFORMED_JSON`, `MISSING_FIELD`, `INVALID_FIELD`, `UNKNOWN_TYPE`, `UNKNOWN_SESSION`, `UNKNOWN_ACCOUNT` |
| 9 | Isolation | **6** | Every `session_id` is a separate night; no state leaks between nights |
| | **Total** | **100** | |

Grading notes:
- **Graded against your own night.** After a wrong answer the night goes a different way, and later answers are compared with what a correct service would answer from that point. One mistake is not counted again on every later event.
- **Rules are graded by their effect.** A mistranslated rule loses marks wherever it changes a decision, reason, matched rule or fact.
- A `422 COMPILATION_FAILED` is never the expected answer.
- Each night is scored on its own.

## 3. Taka saved (Consequences dimension + tie-break)

```
Saved = Taka of fraud held or declined − 1.5 × Taka of legitimate payments held or declined
Night score = clamp(Saved_you / Saved_correct_service, 0, 1)
Consequence marks = average over fraud nights × 12
```

Declining everything scores 0. Applying the official rules **exactly** scores 1, even where
those rules miss fraud. Do not add fraud checks of your own.

## 4. Ranking

1. Total score (out of 100)
2. Total Taka saved
3. Explanation video (tie-break only)

## 5. Submission (before 10:00 PM, 10 Dec)

1. Base URL of the deployed service
2. GitHub repository (public, or shared with the organiser account)
3. Explanation video

## 6. Checking ourselves the way the grader does

```bash
# local stack
docker compose up -d --build --wait app postgres redis
python3 scripts/replay_night.py problem_set/Night_Watch_Night_0.json            # local
python3 scripts/replay_night.py problem_set/Night_Watch_Night_0.json \
        --url https://yasin.eastasia.cloudapp.azure.com                          # production
docker compose --profile grader run --rm grader                                   # same, inside docker
```

The replay script sends deliveries in grader order, sends out-of-order waves concurrently
with ≤100 ms stagger, compares every graded field, and prints the score and the slowest request.
Night 0 is **only a format sample**. The hidden nights use other rules and thresholds.
