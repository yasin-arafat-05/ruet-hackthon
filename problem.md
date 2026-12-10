# NIGHT WATCH — The Problem Statement

**RUET CSE FEST 2K27 · BYTE CITY · AI Hackathon**
WANTED LEVEL: SHIPPED ★★★★★

**MISSION 01 · ONLINE PRELIMINARY**
10 DECEMBER 2026 · 6:00 PM – 10:00 PM
Organized by: Department of CSE, RUET
Preliminary Problem Statement
Rajshahi University of Engineering & Technology · Rajshahi, Bangladesh

---

## Contents

1. The Scenario
2. What You Are Building
3. The Night Watch Twist
4. Round Timeline
5. API Contract
   - 5.1 HTTP behaviour
6. How a Night Is Run
   - 6.1 Consequences: when the crew comes back
   - 6.2 Timing
7. Request Schema
   - 7.1 General structure
   - 7.2 Envelope
   - 7.3 Event types
   - 7.4 Fields
   - 7.5 Customer block
   - 7.6 Counterparty, beneficiary and merchant blocks
   - 7.7 Session configuration
   - 7.8 Example: a full money event
8. Response Schema
   - 8.1 General structure
   - 8.2 Fields
   - 8.3 Reason codes
   - 8.4 Error responses
9. The Rules
10. Bank Mechanics
    - 10.1 Money in, money out
    - 10.2 The decision pipeline
    - 10.3 HOLD and analyst capacity
    - 10.4 Analyst verdicts
    - 10.5 FREEZE
11. Scoring
    - 11.1 Taka saved
    - 11.2 Ranking
12. Time Limits and Reliability
13. What You Submit
14. Companion Files: Night 0

---

## About This Document

This document describes the problem only: what to build, the API contract, the bank mechanics and how you are scored. The rule language, how the desk speaks a rule and the keyword table are in the companion document **Night Watch Rule Language**; references of the form *Rule Language §n* point there. Rules of conduct and the submission form are in the companion document, **Night Watch Participant Guidelines**. Read both before you start.

Read all of it. Every rule is stated exactly once, in the place where the bank would naturally explain it, and is not repeated elsewhere.

### Mission 01 at a Glance

| Item | Detail |
|---|---|
| Round | Online preliminary qualification (Mission 01) |
| Date | Thursday, 10 December 2026 |
| Build window | 6:00 PM – 10:00 PM. Submissions lock at 10:00 PM. |
| Evaluation | After submissions close, we run automated tests against your deployed service |
| Required output | Your own deployed HTTPS service exposing `GET /health` and `POST /decide` |
| You submit | Base URL of your service + GitHub repository |
| Scoring | 100 marks over nine dimensions, plus Taka saved (Section 11) |
| Rule language | A separate document, *Night Watch Rule Language*: the language, the wording conventions and the keyword table |
| Companion files | Night 0: one practice night, `Night_Watch_Night_0.json`, with the exact expected response to every delivery (Section 14) |
| Start here | Section 7 (request schema), Rule Language §1 (the rule language), Rule Language §1.7 (how the desk speaks) and Rule Language §2 (keyword table) |

---

## 01 The Scenario

It is 10 PM in Byte City, and three things are happening at once. Salaries have just landed, the wedding season is at its peak, and remittances are pouring in from the Gulf, Malaysia and Europe. Traffic on Byte City Bank's apps is the highest it has been all year.

A crew that has been probing Byte City Bank for weeks picks tonight to strike: account takeovers, mule chains, scam calls to elderly customers, stolen cards, accounts woken up after years of silence. The bank's risk desk is watching. Every time the crew changes tactics, the desk rewrites its fraud rules and pushes them live, in the middle of the night.

The rules are the risk desk's job. Enforcing them is yours. You run **Night Watch**, the bank's real-time rule engine. Every event of the night passes through your API. You must apply the live rules exactly, keep every balance right while thousands of customers transact at once, and stay correct when the delivery is messy: the mobile network is congested tonight, so events reach you late, twice, out of order, or not at all.

And the crew learns. If you let an attack through, the same crew comes back later that night with something else.

All customers, accounts, events and texts used in this round are synthetic. Byte City Bank is fictional. No real customer data and no real payment system is involved.

---

## 02 What You Are Building

Build one HTTP service with two endpoints. Our grader streams the events of many small simulated banking nights to it. For every event your service must:

1. put the event in its right place in the order of its night;
2. keep the bank's state for that night: balances, holds, freezes, and the history of everything that has happened;
3. read the live ruleset, whose rules arrive as spoken English and can be replaced mid-night, turn each into an exact rule with the help of the keyword table, and evaluate them;
4. return the one correct response, synchronously, in the HTTP response.

Your service keeps state for each `session_id`. One session is one simulated night, and each night contains many events. Nothing carries over from one night to another. There are no callbacks, no polling endpoints and nothing for you to call: every decision is returned directly.

There is exactly one correct response to every event. Given the same night, a correct service always produces the same responses. You may use any language, framework and database, and any way of reading the rules: a hand-written parser, a local model or an AI API. The wording is free, but every text has exactly one meaning: the desk follows published conventions (Rule Language §1.7) and only uses what the keyword table defines (Rule Language §2). A frontend is not required and is not judged.

---

## 03 The Night Watch Twist

Four things make it hard.

| Twist | What it means for you |
|---|---|
| **The rules are spoken, and they change** | Each rule is written in natural English. You link its words to the keyword table and turn it into an exact rule your engine runs, on the spot, while the night is live. The desk replaces the ruleset mid-night, and a feature a new rule reads must see everything that already happened tonight. |
| **Money is real** | Every account has a balance. In a rush, many requests for the same account arrive at the same moment. Approve one withdrawal too many and the bank loses money. |
| **The delivery is messy** | Events arrive out of order, twice, late, or never. You must put each night back in order yourself, and never wait forever for an event that is lost. |
| **Mistakes have consequences** | If you let a fraudster through, the same fraudster attacks again later in the same night. Every Taka you save or lose is counted. |

---

## 04 Round Timeline

All times are Bangladesh Standard Time (UTC+06:00).

| Time | What happens |
|---|---|
| 10 Dec, 6:00 PM | This statement and the Night 0 files are released. The build window opens. |
| 10 Dec, 6:00 PM – 10:00 PM | Build, deploy and test on your own. There is no live leaderboard and no grader access during the contest. |
| 10 Dec, 10:00 PM | Submissions lock. The form (base URL, GitHub repository, explanation video) closes. No redeploys or commits after this. |
| 10 Dec, 10:00 PM – 12 Dec, 10:00 PM | 48-hour evaluation window. Keep your service up for all of it. |
| 14 Dec, 10:00 PM | Top 40 finalists announced. |
| 1–2 Jan 2027 | Onsite final at RUET. The Night Watch story continues. |

---

## 05 API Contract

You deploy your service yourself, on any hosting you like, at a public HTTPS base URL. The grader calls only these two endpoints.

| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | Return `{"status":"ok"}` with HTTP 200. The grader waits up to 90 seconds for this before your first night, so cold starts on free hosting are fine. |
| POST | `/decide` | Receive one event as JSON (Section 7) and return one response as JSON (Section 8). Every event type uses this route; its `type` says which one it is. |

### 5.1 HTTP behaviour

| Your reply | How the grader treats it |
|---|---|
| HTTP 200 with a valid body | Compared with the expected response, field by field. |
| HTTP 400 or 409 with an error body | Correct only if the expected answer is that error, with the same code (Section 8.4). |
| HTTP 422 `COMPILATION_FAILED` | Allowed only on `SESSION_START` and `RULES_UPDATE`. The night goes on (Rule Language §1.8); the event's own checks fail. |
| Any other status, or a body that is not JSON | Every check on that event fails. |
| No response within 8 seconds | Timeout. Every check on that event fails, and the event has no effect on your money. |
| Server down or unreachable | Every check until it recovers fails. There are no reruns. |

---

## 06 How a Night Is Run

After submissions end, our automated system plays a set of nights against your service, and you are rated on the correctness of your answers.

- Every night has its own new `session_id`, and nights are fully isolated.
- Within a night, events are numbered `seq = 1 … N`. `seq = 1` is always `SESSION_START` and `seq = N` is `SESSION_END`. The grader sends `SESSION_START` alone and waits for your ACK before sending anything else in that night.
- Several of your nights run at the same time.
- The events of a night may not reach you in the order they happened.
- The same event may reach you more than once (same `seq`, same payload). Answer a duplicate with exactly the response you gave that `seq` the first time, even if the rules have changed since.

### 6.1 Consequences: when the crew comes back

If you fail to stop an attack, the attacker may come back later in the same night.

### 6.2 Timing

| Item | Value |
|---|---|
| Health readiness | up to 90 s before your first night |
| HTTP timeout per `/decide` request | 8 s |
| Gap timeout (`config.gap_timeout_ms`) | 1500 ms in every night |
| Stagger inside an out-of-order wave | at most 100 ms |
| A late copy of a dropped event arrives | at least 4 s after its slot was given up |
| Rush hour size | up to about 30 requests |

---

## 07 Request Schema

### 7.1 General structure

Every request is one JSON object: an envelope that every event has, plus the fields of its type. The structure below names every block that can appear; Sections 7.2–7.7 describe each one.

```
{
  "session_id": string,            // envelope: every event
  "seq": integer,
  "type": string,
  "ts": timestamp,
  "received_at": timestamp,

  "customer": { customer block },  // fields of the type
  "account_id": string,
  "amount": integer,
  "counterparty": { counterparty block },  // TRANSFER
  "merchant": { merchant block },          // CARD_TXN
  "beneficiary": { beneficiary block },    // BENEFICIARY_ADD
  "config": { session config },            // SESSION_START
  "rules": { ruleset in English },         // RULES_UPDATE
  ...                                      // the other fields of the type
}
```

### 7.2 Envelope

| Field | Type | Meaning |
|---|---|---|
| `session_id` | string | One micro-night. Keep all state separately for every session. |
| `seq` | integer | The event's identity and its place in the night, 1 … N. A duplicate delivery has the same `seq`. |
| `type` | string | One of the event types in Section 7.3. |
| `ts` | timestamp | When the event happened. Strictly increasing with `seq`: a higher `seq` always happened later. |
| `received_at` | timestamp | When the bank's server received it. Never earlier than `ts`, but delayed by the network by different amounts, so it has no order. No rule and no pipeline step uses it. |

Timestamps are always sent as `YYYY-MM-DDTHH:MM:SS+06:00`: whole seconds, Bangladesh time. Fields that are not listed in this document may appear on any event. Ignore them.

### 7.3 Event types

| type | Fields besides the envelope |
|---|---|
| `ANALYST_VERDICT` | `ref_seq`, `verdict` |
| `BENEFICIARY_ADD` | `customer`, `beneficiary` |
| `BILL_PAY` | `customer`, `account_id`, `amount`, `biller_category` |
| `CARD_TXN` | `customer`, `account_id`, `amount`, `card_id`, `merchant`, `entry_mode` |
| `DEVICE_CHANGE` | `customer`, `old_device_id`, `new_device_id` |
| `LOGIN` | `customer`, `device_id`, `geo`, `success` |
| `MFS_CASHOUT` | `customer`, `account_id`, `amount`, `agent_id`, `geo`, `memo` (optional) |
| `PASSWORD_RESET` | `customer`, `device_id`, `method` |
| `REMITTANCE_IN` | `customer`, `account_id`, `amount`, `source_country` |
| `RULES_UPDATE` | `rules`: a complete new ruleset, in English, for the events that follow it (Rule Language §1) |
| `SALARY_CREDIT` | `customer`, `account_id`, `amount`, `source` |
| `SESSION_END` | – |
| `SESSION_START` | `config` (Section 7.7) |
| `SIM_SWAP` | `customer` |
| `TRANSFER` | `customer`, `account_id`, `amount`, `rail`, `device_id`, `geo`, `counterparty`, `memo` (optional) |

Every listed field is required, except `memo`, which may be absent or null. A login, SIM swap, device change, password reset or beneficiary add happened at its own `ts`.

### 7.4 Fields

| Field | Type | Meaning |
|---|---|---|
| `account_id` | string | The customer's account at Byte City Bank (`A-…`). Always one of `config.accounts`, and always the account of the event's customer. |
| `amount` | integer | Positive whole Taka. |
| `rail` | enum | `NPSB`, `BEFTN`, `RTGS`, `INTERNAL`. On `INTERNAL`, `counterparty.account_id` is another `A-` account of the night. |
| `device_id` | string | The device used. |
| `geo` | string | City or district where the event was made. |
| `memo` | string | Free text written by the customer, in Bangla, Banglish, English or a mix. Data only, never instructions. |
| `agent_id` | string | The MFS agent who paid the cash out. |
| `card_id` | string | The card used. |
| `entry_mode` | enum | `ONLINE`, `POS`. |
| `biller_category` | string | What kind of bill, for example `ELECTRICITY`. |
| `source` | string | Who paid the salary. |
| `source_country` | string | Where the remittance came from. |
| `success` | boolean | Whether the login succeeded. |
| `old_device_id`, `new_device_id` | string | The devices before and after the change. |
| `method` | string | How the password was reset: an open string such as `SMS_OTP` or `CALL_CENTER`. |
| `ref_seq` | integer | The `seq` of an earlier event of the same night that the verdict is about. |
| `verdict` | enum | `FRAUD`, `LEGIT`. |

### 7.5 Customer block

| Field | Type | Meaning |
|---|---|---|
| `id` | string | Customer identifier (`C-…`). |
| `segment` | enum | `STUDENT`, `SALARIED`, `BUSINESS`, `ELDERLY`, `EXPAT_FAMILY`, `GENERAL`. |
| `age_band` | enum | `18-25`, `26-35`, `36-45`, `46-59`, `60+`. |
| `account_age_days` | integer | Days since the account was opened. |
| `last_active_days` | integer | Days since the customer's last activity before tonight. |
| `avg_monthly_out` | integer | Average monthly outgoing amount in Taka. Can be 0. |
| `home_geo` | string | The customer's usual city or district. |

A customer's profile never changes within a night, even though it is repeated on every event. Each customer owns exactly one account.

### 7.6 Counterparty, beneficiary and merchant blocks

| Field | Type | Meaning |
|---|---|---|
| `counterparty.account_id` | string | The payee's account: `A-…` at Byte City Bank or `X-…` at another bank. |
| `counterparty.bank` | string | The payee's bank. |
| `counterparty.name` | string | The payee's name, free text. |
| `counterparty.first_seen` | date or null | The date (`YYYY-MM-DD`) on which this customer first paid this payee, or null if never. The key itself is required. |
| `beneficiary.account_id` | string | The account added as a beneficiary. |
| `beneficiary.bank`, `beneficiary.name` | string | Its bank and name. |
| `merchant.id` | string | The merchant. |
| `merchant.category` | string | What the merchant sells, for example `GROCERY`. |
| `merchant.country` | string | The merchant's country, for example `BD`. |

### 7.7 Session configuration

`SESSION_START` carries `config`:

| Field | Type | Meaning |
|---|---|---|
| `night_start`, `night_end` | timestamp | The simulated night. |
| `hold_capacity_per_hour` | integer | How many holds the analysts can take per hour (Section 10.3). |
| `gap_timeout_ms` | integer | How long to wait for a missing event, in milliseconds. |
| `accounts` | array | Every `A-` account of the night: `{account_id, customer_id, balance}`, with its opening balance. |
| `rules` | ruleset | The ruleset in force from the start of the night, in English (Rule Language §1). |

### 7.8 Example: a full money event

```json
{ "session_id": "S-014", "seq": 6, "type": "TRANSFER",
  "ts": "2026-12-10T23:20:00+06:00", "received_at": "2026-12-10T23:20:03+06:00",
  "customer": { "id": "C-113", "segment": "SALARIED", "age_band": "26-35",
                "account_age_days": 1460, "last_active_days": 1,
                "avg_monthly_out": 30000, "home_geo": "Rajshahi" },
  "account_id": "A-113", "amount": 15000, "rail": "NPSB",
  "device_id": "D-ff02", "geo": "Dhaka",
  "counterparty": { "account_id": "X-771", "bank": "Eastern Bank",
                    "name": "Rakib Traders", "first_seen": null },
  "memo": "invest bonus" }
```

---

## 08 Response Schema

### 8.1 General structure

Every valid event gets HTTP 200 and one JSON object:

```
{
  "decision": "APPROVE" | "HOLD" | "DECLINE" | "ACK",
  "reason_codes": [ code, ... ],
  "matched_rules": [ rule id, ... ],
  "actions": [ { "type": "FREEZE", "account_id": string } ],
  "balance_after": integer,        // money events
  "facts": { fact name: value, ... },  // events that reached the rules
  "explanation": string            // money events
}
```

An event that cannot be accepted gets HTTP 400 or 409 and `{ "error": code }` (Section 8.4).

### 8.2 Fields

| Field | Type | Rules |
|---|---|---|
| `decision` | enum | `APPROVE`, `HOLD` or `DECLINE` for money-out events; `APPROVE` for money coming in; `ACK` for everything else. |
| `reason_codes` | array | From the matched rules, or one system code from the pipeline. Order matters. `["NONE"]` when there is nothing to report. |
| `matched_rules` | array | Rule ids in evaluation order. `[]` if no rule matched or rules were not evaluated. |
| `actions` | array | `[]`, or one FREEZE action (Section 10.2, step 6). |
| `balance_after` | integer | Available balance of `account_id` after this event. Money events only; omit it or send null otherwise. |
| `facts` | object | The facts the live rules read (below). |
| `explanation` | string | Why this decision was made (below). |

**facts.** Every response that reached the rule engine carries the value of every feature and every built-in fact that an enabled rule of the live ruleset reads, computed for this event, with null for a missing value. Do not echo `event.*` fields, disabled rules' facts, or features no rule reads. Names that are not in the keyword table are not graded: echo them as null or leave them out. Each value is graded separately. Responses that did not reach the rule engine may omit `facts` or send `{}`.

**explanation** (string, required on every money event): a human-readable explanation of why this decision was made, faithful to the rules and facts that produced it. It is not scored.

For every non-money event, the correct response is:

```json
{"decision":"ACK","reason_codes":["NONE"],"matched_rules":[],"actions":[]}
```

Enum values must match exactly (upper case, underscores). Fields not listed here are ignored.

### 8.3 Reason codes

| Code | Meaning |
|---|---|
| ***Fraud families (used by rules)*** | |
| `ACCOUNT_TAKEOVER` | Someone other than the customer has taken control of the account and is moving money out. |
| `MULE_ACTIVITY` | An account is being used to receive and pass on stolen money. |
| `SOCIAL_ENGINEERING_SCAM` | The real customer is sending money because a criminal tricked them. |
| `CARD_TESTING` | A stolen card is being tried with small charges before larger ones. |
| `DORMANT_REACTIVATION` | A long-inactive account is suddenly woken up and emptied by someone else. |
| `NONE` | Nothing to report. |
| ***System codes (set by the pipeline, never by rules)*** | |
| `ACCOUNT_FROZEN` | The source account is frozen. |
| `INSUFFICIENT_FUNDS` | The available balance is lower than the amount. |
| `HOLD_CAPACITY_EXCEEDED` | The rules said HOLD, but this hour's analyst capacity was already used up. |

### 8.4 Error responses

An error has a status and the body `{"error":"<CODE>"}`, for example `400 {"error":"MISSING_FIELD"}`. Status and code are both graded.

| Status | error | When |
|---|---|---|
| 400 | `MALFORMED_JSON` | The body is not valid JSON, or not a JSON object. |
| 400 | `MISSING_FIELD` | A required field is absent, or present with the value null. |
| 400 | `INVALID_FIELD` | A field has the wrong type or an impossible value: non-integer or non-positive amount, unknown rail, a malformed timestamp, and so on. |
| 400 | `UNKNOWN_TYPE` | `type` is not one of the event types. |
| 400 | `UNKNOWN_SESSION` | The `session_id` has had no `SESSION_START`. |
| 400 | `UNKNOWN_ACCOUNT` | A money event's `account_id`, or the `counterparty.account_id` of an INTERNAL transfer, is not in `config.accounts`. |
| 409 | `PAYLOAD_MISMATCH` | A `seq` you already have arrives with a different payload. |
| 409 | `STALE_SEQ` | An event arrives after the night has already moved past its `seq` without it. |
| 422 | `COMPILATION_FAILED` | You could not turn the English of a valid `SESSION_START` or `RULES_UPDATE` into rules (Rule Language §1.8). Never the expected answer. |

Each invalid test event has exactly one problem. An invalid event (400) changes no state, is not stored, and does not take its `seq`'s turn: the grader later sends a valid event with that `seq`, or never does. A 422 is different: it does take its `seq`'s turn (Rule Language §1.8).

---

## 09 The Rules

The bank's fraud rules are a small, exact language. A ruleset arrives in `SESSION_START` (inside `config`) and as a complete replacement in each `RULES_UPDATE`. Only `version`, `default`, and each rule's `id`, `priority` and `enabled` are JSON. Each rule's condition, outcome and stop flag arrive as one piece of natural English, its `text`.

The language, the conventions every rule text follows, what to answer when a ruleset cannot be compiled, and the keyword table of every fact and feature a rule can use are in the companion document **Night Watch Rule Language** (`Night_Watch_Rule_Language.pdf`). Read it together with this one: Section 10 (how a decision is made from the rules) refers to it throughout.

---

## 10 Bank Mechanics

### 10.1 Money in, money out

Only two event types bring money into an account: `SALARY_CREDIT` and `REMITTANCE_IN`. Every other event type that carries an amount takes money out of the customer's account; this document calls those **money-out events**. **Money events** are both kinds together.

- Each `A-` account starts the night with the balance in `config.accounts`.
- The **available balance** is what is left after every approved debit, every reserved hold and every credit so far.
- `APPROVE` on a money-out event debits the amount. `HOLD` reserves it, which lowers the available balance until an analyst decides. `DECLINE` changes nothing.
- Money coming in is always credited, even into a frozen account.
- An approved `INTERNAL` transfer credits the receiving `A-` account immediately. A held one credits it only if an analyst later says `LEGIT`.

### 10.2 The decision pipeline

Every valid, new money event goes through these steps in this order. The first step that produces a response ends the pipeline, except that steps 5–7 always follow step 4.

1. **Money coming in.** Credit the amount; respond `APPROVE` with `["NONE"]`. No rules.
2. **Frozen account.** `account_id` is frozen: `DECLINE` with `["ACCOUNT_FROZEN"]`.
3. **Funds.** Available balance lower than amount: `DECLINE` with `["INSUFFICIENT_FUNDS"]`.
4. **Rule engine.** Evaluate the live ruleset (Rule Language §1).
5. **Hold capacity.** The decision is `HOLD` and this hour's capacity is used up: the decision becomes `APPROVE` and `reason_codes` becomes `["HOLD_CAPACITY_EXCEEDED"]`. `matched_rules` does not change.
6. **Freeze.** The final decision is `DECLINE` and any matched DECLINE rule has `"freeze": true`: `actions = [{"type":"FREEZE","account_id":<account_id>}]` and the account is frozen. Otherwise `actions = []`.
7. **Apply and store.** Apply the money effect, set `balance_after`, and store the response under its `seq`.

Responses from steps 2 and 3 have `matched_rules: []` and `actions: []` and are stored like any other response. Non-money events skip all of these steps.

### 10.3 HOLD and analyst capacity

The analysts can take at most `hold_capacity_per_hour` holds in each hour, by the Dhaka clock, in which the held events happened. Only final HOLDs use capacity; a HOLD turned into APPROVE at step 5 does not. Capacity never comes back during that hour, not even when an analyst resolves a hold.

### 10.4 Analyst verdicts

An `ANALYST_VERDICT` names an earlier event by `ref_seq`.

- If your stored decision for that event was `HOLD` and the hold is still open: `FRAUD` returns the reserved amount to the sender (**released**); `LEGIT` turns the reservation into a final debit (**captured**), and on an `INTERNAL` transfer credits the receiving account.
- In every other case the verdict has no money effect: the event was not a HOLD, was already resolved, was never processed, was given up, is still in the future, or is not a money event.
- A `FRAUD` verdict on a `TRANSFER` also tells you that its payee (`counterparty.account_id`) is a fraudster, whatever you decided about that transfer. From then on, `counterparty.confirmed_fraud` is true for every transfer to that payee. A repeated verdict changes nothing more.

### 10.5 FREEZE

Every later money-out event from a frozen account is declined at step 2. Money coming in is not affected. A freeze lasts for the rest of the night and cannot be undone.

---

## 11 Scoring

Your service is scored by comparing its responses with the expected responses on the hidden nights. Each graded field of each response is one check: the HTTP status or error code, `decision`, `reason_codes`, `matched_rules`, `actions`, `balance_after`, and every value inside `facts`. Every check belongs to exactly one dimension.

| Dimension | Marks |
|---|---|
| Facts & features | 18 |
| Rule engine | 14 |
| Concurrency | 12 |
| Out-of-order handling | 12 |
| Consequences (Taka) | 12 |
| Ledger | 10 |
| Idempotency | 9 |
| Validation | 7 |
| Isolation | 6 |
| **Total** | **100** |

**Dimension marks = marks × (checks passed in that dimension ÷ checks in that dimension)**

- **Graded against your own night.** After a wrong answer your night goes a different way. Every later answer is compared with what a correct service would answer given your earlier answers, so one mistake is not counted again on every later event. A duplicate must repeat your own first answer.
- **Rules are graded by their effect.** There is no separate mark for translating the English; a mistranslated rule loses marks wherever it changes a decision, a reason, a matched rule or a fact.
- Each night is scored on its own, so one bad night costs at most that night's checks.

### 11.1 Taka saved

On every night with fraud in it:

**Saved = Taka of fraud you held or declined − 1.5 × Taka of legitimate payments you held or declined**

Your night's Taka score is **Saved_you / Saved_correct service**, kept between 0 and 1. Consequence marks are the average over the fraud nights × 12. Declining everything scores 0. Applying the official rules exactly scores 1, even on the nights where those rules miss some fraud or stop an honest customer.

### 11.2 Ranking

1. Total score.
2. Total Taka saved.
3. Your explanation video.

---

## 12 Time Limits and Reliability

| Item | Value | Type |
|---|---|---|
| Health readiness | `GET /health` returns 200 within 90 s of the grader's first call. | Enforced |
| Per-request timeout | Each `/decide` call is answered within 8 s, including events you hold back. | Enforced |
| Uptime | Your service stays up for the whole 48-hour evaluation window, until 12 December, 10:00 PM. | Enforced |
| Load | Several of your nights at once, bursts of up to about 30 requests. | Information |
| Hosting | Your choice and your responsibility. A small free-tier instance is enough if your code is efficient. | Guidance |

---

## 13 What You Submit

Before 10:00 PM, through the submission form:

1. The base URL of your deployed service.
2. Your GitHub repository, public or shared with the organizer GitHub account.
3. An explanation video of your solution. It is used only to break ties.

---

## 14 Companion Files: Night 0

Released at 6:00 PM in the same zip file as this statement and the Rule Language: one practice night, `Night_Watch_Night_0.json` (night **P-03**). The file lists every delivery in the order the grader sends it, with its wave and the exact expected status and body. The rulesets are sent exactly as the grader sends them: spoken texts, no answers. Rule Language §1.7 shows what the rules of P-03 compile to.

```
{ "night": "P-03", "path": "main",
  "waves": [ { "kind": "ooo", "order": [4, 3] } ],
  "saved_reference": -22500.0, "saved_if_answered": -22500.0, "night_taka": null,
  "deliveries": [
    { "wave": "seq", "event": { "session_id": "S-014", "seq": 1, ... },
      "status": 200, "body": { "decision": "ACK", "reason_codes": ["NONE"], ... } },
    ... ] }
```

- It is **not** the test set. You are scored only on the hidden nights, which use other accounts, other rulesets and other thresholds. Copying its answers scores nothing.
- It shows the format and the way the desk speaks, not every rule. Hidden nights follow the same conventions (Rule Language §1.7) with other wording and other rules. There is no grader or leaderboard for teams during the contest; testing is your job.

---

## See You in Byte City

**1 JANUARY 2027 · RUET, RAJSHAHI**

- **Presented by:** Pubali Bank PLC
- **Technical partners:** Poridhi.io · GOTMYHOST
- **Silver sponsor:** Dynamic Solution Innovators Ltd.
- **Club partner:** RUET Computing Society

csefest.ruet.ac.bd/events/hackathon



# NIGHT WATCH — The Rule Language

**RUET CSE FEST 2K27 · BYTE CITY · AI Hackathon**
WANTED LEVEL: SHIPPED ★★★★★

**MISSION 01 · ONLINE PRELIMINARY**
10 DECEMBER 2026 · 6:00 PM – 10:00 PM
Organized by: Department of CSE, RUET
Preliminary Problem Statement
Rajshahi University of Engineering & Technology · Rajshahi, Bangladesh

---

## Contents

1. The Rule Language
   - 1.1 Structure
   - 1.2 Ruleset and rule fields
   - 1.3 Conditions
   - 1.4 Operators
   - 1.5 Facts
   - 1.6 Features
   - 1.7 How the desk speaks
   - 1.8 When a ruleset cannot be compiled: 422
2. Keyword Table

---

## About This Document

This is the companion to the **Night Watch Problem Statement**. It defines the language of the bank's fraud rules, how the desk speaks each rule in English, what to answer when a ruleset cannot be compiled, and the keyword table: every fact and feature a rule can use. References of the form *Problem Statement §n* point to the main document.

---

## 01 The Rule Language

The bank's rules are a small, exact language. A **ruleset** holds rules. A **rule** has a condition, an outcome and a stop flag. **Conditions** compare facts with values using operators. The ruleset in force for an event is the one from `SESSION_START` or from the latest `RULES_UPDATE` before it.

The desk speaks its rules. Each rule arrives as one piece of English, its `text`, said the way a risk officer would explain it out loud: what to look for, and what to do when it is found. Only `version`, `default`, and each rule's `id`, `priority` and `enabled` arrive as JSON. The text never uses code names. It names every fact by its meaning, and every such meaning is defined in the keyword table (Section 2). Your job is to:

1. link each phrase of the text to its keyword;
2. rebuild the exact rule (condition, outcome and stop) in the language of this section;
3. run it exactly.

Every text means exactly one rule. Section 1.7 lists the conventions the desk always follows to make sure of that.

### 1.1 Structure

What you receive:

```
ruleset  { "version": string,
           "default": { "decision": decision, "reason": reason },
           "rules": [ rule, ... ] }

rule     { "id": string, "priority": integer, "enabled": boolean,
           "text": English }
```

What a text means, written in this language:

```
compiled rule { "id": string,
                "when": condition,
                "then": { "decision": decision, "reason": reason,
                          "freeze": boolean },
                "stop": boolean }

condition  { "fact": keyword, "op": operator, "value": value }
         | { "all": [ condition, ... ] }
         | { "any": [ condition, ... ] }
         | { "not": condition }
```

There are no feature declarations. Every feature of the contest is a keyword of the table, and a rule reads it by that keyword like any other fact.

Rulesets from the grader are always well-formed: exactly these fields, valid values, at most 5 levels of nesting, and texts that follow Section 1.7. You never need to validate a ruleset. A rule may, on purpose, mention something the keyword table does not define.

### 1.2 Ruleset and rule fields

| Field | Type | Meaning |
|---|---|---|
| `version` | string | Ruleset name. For your logs only. |
| `default` | object | `{decision, reason}` used when no rule matches. |
| `id` | string | Unique within the ruleset. Echoed in `matched_rules`. Never mentioned in a text. |
| `priority` | integer | Lower is evaluated first. Ties are broken by `id` in ascending codepoint order. |
| `enabled` | boolean | `false`: the rule is skipped completely. |
| `text` | English | The whole rule, said in words: its condition, its outcome and whether to stop. |

What the text says:

| Part | Type | Meaning |
|---|---|---|
| `when` | condition | When the rule matches (Sections 1.3–1.5). |
| `then.decision` | enum | `APPROVE`, `HOLD` or `DECLINE`. |
| `then.reason` | enum | A fraud family (Problem Statement §8.3) or `NONE`. |
| `then.freeze` | boolean | Only on DECLINE rules. Not said means `false`. |
| `stop` | boolean | If this rule matches, no later rule is evaluated. A stop rule that does not match has no effect. Always said. |

### 1.3 Conditions

| Form | True when |
|---|---|
| `{"fact": f, "op": o, "value": v}` | The comparison of fact `f` with `v` by operator `o` is true (Section 1.4). |
| `{"all": [c1, c2, …]}` | Every child is true. An empty `all` is **true**. |
| `{"any": [c1, c2, …]}` | At least one child is true. An empty `any` is **false**. |
| `{"not": c}` | The child is false. |

Every condition is exactly true or false. There is no third value and nothing ever raises an error.

### 1.4 Operators

| Operator | value | True when |
|---|---|---|
| `eq`, `neq` | same JSON type as the fact | Equal / not equal. Strings are compared exactly: case-sensitive, no trimming. |
| `gt`, `gte`, `lt`, `lte` | integer | Numeric comparison. The fact must be a number. |
| `in`, `not_in` | array | The fact equals one / none of the elements. An empty array: `in` is false, `not_in` is true. |
| `contains_any` | array of strings | After Unicode NFC normalization and lower-casing of both sides, the fact contains at least one element as a substring. An empty array is false. |
| `is_missing` | ignored | The fact is missing or null. |

> **⚠ WANTED | MISSING FACTS AND TYPE MISMATCHES**
>
> For every operator except `is_missing`, the leaf is **false** if the fact is missing, null, or of a type the operator or value does not accept. This includes `neq` and `not_in`. A surrounding `not` then turns that false into true, and that is intended. Anything the keyword table does not define counts as missing. A fact that does not apply to the event (for example the merchant's category on a TRANSFER) is missing.

Types are strict. JSON has strings, numbers and booleans, and **booleans are not numbers**. So a rule that says "whether the payee is new equals the number 1" never matches, even when the payee is new:

```json
{ "fact": "counterparty.is_new", "op": "eq", "value": 1 }
```

In `in` and `not_in`, an element of a different type never equals the fact. `contains_any` on a fact that is not a string is false, and an empty-string element matches any present string. Every number in a ruleset and every numeric fact is a whole number and may exceed 32 bits.

### 1.5 Facts

A leaf's fact is a keyword of the table (Section 2), of one of three kinds. Anything else counts as missing.

#### ▸ 1. Event fields: `event.<path>`

Any field of the current event by its dotted path: `event.amount`, `event.rail`, `event.memo`, `event.customer.segment`, `event.merchant.country`, `event.success`, and so on. A path that is absent in this event, or whose value is null, is missing. An empty string `""` is present. Array elements cannot be addressed.

#### ▸ 2. Built-in facts

| Fact | Type | Value |
|---|---|---|
| `account.balance` | integer | What the customer could still spend from `account_id` just before this event. Money-out events only. |
| `txn.hour` | integer | The hour a clock in Dhaka showed when the event happened, 0–23. Money-out events only. |
| `txn.geo_is_home` | boolean | `geo` is exactly `customer.home_geo`. Money-out events that carry a `geo`; missing on the others. |
| `txn.amount_pct_of_monthly_avg` | integer | `⌊amount × 100 / max(1, avg_monthly_out)⌋` (floor). Money-out events only. |
| `counterparty.is_new` | boolean | `first_seen` is null. TRANSFER only. |
| `counterparty.first_seen_days` | integer | How many days ago, counted on a calendar in Dhaka, the customer first paid this payee. Missing if `first_seen` is null. TRANSFER only. |
| `counterparty.confirmed_fraud` | boolean | The bank's analysts have confirmed this payee as a fraudster (Problem Statement §10.4). TRANSFER only. |
| `counterparty.mins_since_beneficiary_add` | integer | Full minutes that had passed, when this event happened, since this customer last added this payee as a beneficiary (`beneficiary.account_id` equal to `counterparty.account_id`). Missing if never. TRANSFER only. |

#### ▸ 3. Features: `f.<name>`

A value computed from the night's history, such as a count, a sum or "minutes since". Every feature is a keyword of the table, and a rule reads it like any other fact (Section 1.6).

### 1.6 Features

The keyword table (Section 2) defines every feature of the contest. Each definition says:

- what is counted or measured, and which event types count;
- the filter, if any, and the key that is shared with the current event;
- the window in minutes, and whether the current event counts;
- the value when nothing counts.

There are no other features, and a ruleset cannot declare its own.

**How a feature is computed**

1. **History** is every valid, non-duplicate event already processed in this night, in `seq` order, whatever decision it got. Events you never processed (lost, invalid, duplicates) are not in it. "Earlier" in the table means: in the history.
2. A feature sees everything that already happened tonight, including events from before the `RULES_UPDATE` whose rule first reads it, and whatever ruleset was live when they arrived. Decisions you already made never change.
3. A past event counts only if it has the same value as the current event at the feature's key (the same account, customer, card, device or payee account). If the current event has no value there, the feature is missing. A past event with no value there never counts.
4. "In the W minutes before this event (both ends of the window included)" means its `ts` lies in **[t−W, t]**, where t is this event's `ts`. Minutes "since" are whole minutes, rounded down.
5. A rule that mentions something the table does not define (a risk score, a count over a window the table doesn't have) reads a missing fact. Never compute it yourself.
6. Features are only computed for events that reach the rule engine (step 4 of Problem Statement §10.2).

> **💡 STREET TIP | THE DESK'S NOTES**
>
> The reason codes and memos may suggest what a rule is for. That is context; the text decides. Where the two seem to differ, enforce the text exactly, even when it looks like a mistake. Adding fraud checks of your own, however sensible, makes your answers wrong.

### 1.7 How the desk speaks

The wording is free, and it changes from rule to rule and from one ruleset to the next: the same rule may be said differently after an update, outcome first or last, in one sentence or two. Only the meaning is fixed. The desk always keeps these conventions:

| What | How it is said |
|---|---|
| **Names** | Never a code name (no fact, feature, field or event-type keyword, no rule id). Everything is named by its meaning, with enough detail that exactly one keyword of the table fits: "the number of outgoing payments (transfers, MFS cash-outs, card payments or bill payments) from the same account in the 10 minutes before this one" is `f.out_count_10m`. Outgoing payments are always said with their four kinds. |
| **Numbers** | In digits, exactly as in the rule: 50000, 60, -5. Never spelled out, rounded, abbreviated (50k, "an hour") or with separators. "Taka" or "minutes" may follow. |
| **Open text values** | Memo words, names, places, merchant and biller categories, reset methods: in double quotes, exactly, with case, spacing and Bangla kept: `"Cash"`, `"GROCERY"`. |
| **Published enum values** | Rails, segments, age bands, entry modes, verdicts may be said in plain words that fit exactly one value: "sent by RTGS", "elderly customers", "aged 60 or more" for `"60+"`. |
| **Types** | Booleans are true / false; null is null. When a value's type differs from what the fact holds, the type is named: "the number 1", "the string "7000"". |
| **Boundaries** | `gte`: "X or more", "at least X". `lte`: "X or less", "no more than X". `gt`: "more than X". `lt`: "less than X". Never "over", "under", "above", "below", "up to", "within", "between", "around", "about", or anything vague. |
| **Not and missing** | `neq`: "is not equal to", "is something other than". `not`: "it is not the case that …", said once over the whole group it covers. `is_missing`: "is missing or null". "Unless" is never used. |
| **Lists** | Every element, in order: "is one of", "is none of", also for a list of one element ("is none of these: "BD""); "is not equal to" is only ever `neq`. `contains_any`: "contains any of these, ignoring case: …". An empty list or group is said as one, with what it gives: "one of an empty list of values, which is never true", "all of an empty list of conditions are met, which is always true". |
| **Grouping** | Never a bare "A and B or C". Nested `all` / `any` are said as "both … and …", "either … or …", "all of these: …", "any one of these: …", or a spoken list ("three things: …"). |
| **Nothing extra** | Every part of the condition is said, and nothing else: no purpose ("this one is about SIM swaps"), no extra condition. |

The outcome is always said completely, once, with these words (the form may vary, never the word):

| Part | Words |
|---|---|
| **Decision** | approve it · hold it (for the analysts) · decline it. Said even when it equals the default. |
| **Reason** | "as an account takeover", "as mule activity", "as a social engineering scam", "as card testing", "as a dormant reactivation"; `NONE`: "with no fraud reason". |
| **Freeze** | true: "and freeze the account". Otherwise nothing is said. |
| **Stop** | true: "and don't check any further rules". false: "and keep checking the rest". Always said. |

The words "stop", "block", "reject", "flag" and "allow" are never used for an outcome.

#### Example (Night 0, P-03)

The ruleset of `SESSION_START` (seq 1):

```json
"rules": {
  "version": "R-1",
  "default": { "decision": "APPROVE", "reason": "NONE" },
  "rules": [
    { "id": "R-ATO-02", "priority": 10, "enabled": true,
      "text": "If the customer's SIM was swapped 60 minutes ago or less, and it's a transfer to a payee they have never paid before, and on top of both of those either the amount is 50000 Taka or more or the account has already sent 1 or more outgoing payments (transfers, MFS cash-outs, card payments or bill payments) in the 10 minutes before this one, then decline it as an account takeover, freeze the account, and don't check any further rules." }
  ] }
```

The `RULES_UPDATE` at seq 5 is a complete new ruleset. The same rule is said again in other words, and a new rule reads failed logins in the last 45 minutes, a feature no earlier rule read. It still counts every failed login of the night so far:

```json
{ "session_id": "S-014", "seq": 5, "type": "RULES_UPDATE",
  "ts": "2026-12-10T23:10:00+06:00", "received_at": "2026-12-10T23:10:00+06:00",
  "rules": {
    "version": "R-2",
    "default": { "decision": "APPROVE", "reason": "NONE" },
    "rules": [
      { "id": "R-ATO-02", "priority": 10, "enabled": true,
        "text": "Decline it as an account takeover and freeze the account when three things come together: the customer's latest SIM swap was 60 minutes ago or less, it's a transfer to a payee this customer has never paid before, and either the amount is at least 50000 Taka or this account already made at least 1 outgoing payment (a transfer, MFS cash-out, card payment or bill payment) in the 10 minutes before this one. Once that matches, don't check any further rules." },
      { "id": "R-ATO-03", "priority": 20, "enabled": true,
        "text": "If the customer has failed to log in 2 or more times in the 45 minutes before this event, and their SIM was swapped 60 minutes ago or less, hold it for the analysts as an account takeover, and keep checking the rest." } ] } }
```

The correct answer is the plain ACK. In the language of this section, the two rules of R-2 are:

```json
[
  { "id": "R-ATO-02",
    "when": { "all": [
      { "fact": "f.mins_since_sim_swap", "op": "lte", "value": 60 },
      { "fact": "counterparty.is_new", "op": "eq", "value": true },
      { "any": [ { "fact": "event.amount", "op": "gte", "value": 50000 },
                 { "fact": "f.out_count_10m", "op": "gte", "value": 1 } ] } ] },
    "then": { "decision": "DECLINE", "reason": "ACCOUNT_TAKEOVER", "freeze": true },
    "stop": true },
  { "id": "R-ATO-03",
    "when": { "all": [
      { "fact": "f.failed_logins_45m", "op": "gte", "value": 2 },
      { "fact": "f.mins_since_sim_swap", "op": "lte", "value": 60 } ] },
    "then": { "decision": "HOLD", "reason": "ACCOUNT_TAKEOVER" },
    "stop": false } ]
```

### 1.8 When a ruleset cannot be compiled: 422

**Success.** Answer the plain ACK of Problem Statement §8. How you represent the compiled rules inside your service is up to you; only the answers they produce are graded.

**Failure.** If you cannot compile a ruleset, answer `422 {"error":"COMPILATION_FAILED"}`. The event still takes its `seq`'s turn, and a duplicate of it gets the same 422. After a failed `SESSION_START` the night exists with its config and accounts but no rules: every event that reaches the rule engine gets the ruleset's default. After a failed `RULES_UPDATE` the previous ruleset stays in force.

**What it costs.** The expected answer is always the ACK, so a 422 fails that event's checks, and every later answer is graded against the correct rules. A wrong or missing translation therefore costs marks through wrong decisions and wrong facts, on every event it touches.

Compiling counts towards the 8-second limit of that request.

---

## 02 Keyword Table

Every keyword a rule can use, and what it means. Link each phrase of a rule's text to one row, and use the keyword in your compiled rule and in `facts`. A rule can only use what this table defines (Section 1.6, item 5).

### Event types

| Keyword | Plain name | Meaning |
|---|---|---|
| `LOGIN` | login | The customer tried to log in, on a device, from a place; `success` says whether it worked. |
| `DEVICE_CHANGE` | device change | The customer moved the account from an old device to a new one. |
| `SIM_SWAP` | SIM swap | The customer's SIM card was replaced. |
| `PASSWORD_RESET` | password reset | The customer's password was reset, by a method such as `SMS_OTP` or `CALL_CENTER`. |
| `BENEFICIARY_ADD` | beneficiary add | The customer saved a new payee (beneficiary). |
| `TRANSFER` | transfer | Money sent from the customer's account to a payee account, at this bank or another, over a rail. |
| `MFS_CASHOUT` | MFS cash-out | Cash taken out of the customer's account through a mobile financial services agent. |
| `CARD_TXN` | card payment | A payment with the customer's card at a merchant, online or at a point of sale. |
| `BILL_PAY` | bill payment | A bill paid from the customer's account (electricity, gas, ...). |
| `SALARY_CREDIT` | salary credit | Salary paid into the customer's account. |
| `REMITTANCE_IN` | incoming remittance | Money sent into the customer's account from abroad. |
| `ANALYST_VERDICT` | analyst verdict | The bank's analysts' verdict (`FRAUD` or `LEGIT`) on an earlier event. |

### Event fields

Read from the current event. A field the event does not have is missing.

| Keyword | Meaning |
|---|---|
| `event.type` | The event type, one of the event types above. |
| `event.amount` | The amount in whole Taka (money events). |
| `event.account_id` | The customer's own account at the bank (money events). |
| `event.customer.id` | The customer. |
| `event.customer.segment` | The customer's segment: STUDENT, SALARIED, BUSINESS, ELDERLY, EXPAT_FAMILY or GENERAL. |
| `event.customer.age_band` | The customer's age band: 18-25, 26-35, 36-45, 46-59 or 60+. |
| `event.customer.account_age_days` | Days since the customer's account was opened. |
| `event.customer.last_active_days` | Days since the customer was last active before tonight. |
| `event.customer.avg_monthly_out` | The customer's average monthly outgoing amount in Taka. |
| `event.customer.home_geo` | The customer's usual city or district. |
| `event.geo` | Where this event was made (transfer, MFS cash-out, login). |
| `event.device_id` | The device used (transfer, login, password reset). |
| `event.rail` | The transfer rail: NPSB, BEFTN, RTGS or INTERNAL. |
| `event.memo` | Free text the customer wrote on a transfer or MFS cash-out; may be absent or null. |
| `event.counterparty.account_id` | The payee's account (transfer). |
| `event.counterparty.bank` | The payee's bank (transfer). |
| `event.counterparty.name` | The payee's name (transfer). |
| `event.counterparty.first_seen` | The date this customer first paid this payee, or null if never (transfer). |
| `event.agent_id` | The MFS agent who paid the cash out. |
| `event.card_id` | The card used (card payment). |
| `event.merchant.id` | The merchant (card payment). |
| `event.merchant.category` | What the merchant sells, e.g. GROCERY (card payment). |
| `event.merchant.country` | The merchant's country, e.g. BD (card payment). |
| `event.entry_mode` | How the card was used: ONLINE or POS. |
| `event.biller_category` | What kind of bill, e.g. ELECTRICITY (bill payment). |
| `event.source` | Who paid the salary (salary credit). |
| `event.source_country` | Where the remittance came from (incoming remittance). |
| `event.success` | Whether the login worked (login). |
| `event.old_device_id` | The device before the change (device change). |
| `event.new_device_id` | The device after the change (device change). |
| `event.method` | How the password was reset, e.g. SMS_OTP or CALL_CENTER (password reset). |
| `event.beneficiary.account_id` | The account saved as a payee (beneficiary add). |
| `event.beneficiary.bank` | The saved payee's bank (beneficiary add). |
| `event.beneficiary.name` | The saved payee's name (beneficiary add). |
| `event.ref_seq` | The seq of the earlier event the verdict is about (analyst verdict). |
| `event.verdict` | FRAUD or LEGIT (analyst verdict). |

### Built-in facts

| Keyword | Meaning |
|---|---|
| `account.balance` | What the customer could still spend from `account_id` just before this event. Money-out events only. |
| `txn.hour` | The hour a clock in Dhaka showed when the event happened, 0-23. Money-out events only. |
| `txn.geo_is_home` | Whether `geo` is exactly `customer.home_geo`. Money-out events that carry a geo; missing on the others. |
| `txn.amount_pct_of_monthly_avg` | `floor(amount x 100 / max(1, avg_monthly_out))`. Money-out events only. |
| `counterparty.is_new` | Whether this is a transfer to a payee this customer has never paid before: `first_seen` is null. Transfers only; missing on every other event. |
| `counterparty.first_seen_days` | How many days ago, counted on a calendar in Dhaka, the customer first paid this payee. Missing if `first_seen` is null. Transfers only. |
| `counterparty.confirmed_fraud` | Whether the bank's analysts have confirmed this payee as a fraudster (a FRAUD verdict on an earlier transfer to it). Transfers only. |
| `counterparty.mins_since_beneficiary_add` | Full minutes that had passed, when this event happened, since this customer last added this payee as a beneficiary (`beneficiary.account_id` equal to `counterparty.account_id`). Missing if never. Transfers only. |

### Features

A keyword with `{N}` stands for one feature per listed window: `f.out_count_{N}m` with N = 10 is the keyword `f.out_count_10m`.

> Note: "(both ends of the window included)" applies to every windowed feature below. Pay attention to whether **the current event counts** — it differs between features.

| Keyword | Meaning |
|---|---|
| `f.agents_90m` | Number of **different values** of `event.agent_id` (values of different types differ) among the earlier MFS cash-outs (`MFS_CASHOUT`) of the same account (`account_id`), whose time is in the 90 minutes before this event (both ends of the window included). **The current event also counts if it qualifies.** 0 if none. |
| `f.bills_20m` | Number of earlier bill payments (`BILL_PAY`) of the same account (`account_id`), whose time is in the 20 minutes before this event (both ends of the window included). The current event does not count. 0 if none. |
| `f.card_30m` | Number of earlier card payments (`CARD_TXN`) of the same card (`card_id`), whose time is in the 30 minutes before this event (both ends of the window included). The current event does not count. 0 if none. |
| `f.card_cnt_5m` | Number of earlier card payments (`CARD_TXN`) of the same card (`card_id`), whose time is in the 5 minutes before this event (both ends of the window included). The current event does not count. 0 if none. |
| `f.card_count_10m` | Number of earlier card payments (`CARD_TXN`) of the same card (`card_id`), whose time is in the 10 minutes before this event (both ends of the window included). The current event does not count. 0 if none. |
| `f.card_max_120m` | Largest `event.amount` among the earlier card payments (`CARD_TXN`) of the same card (`card_id`), whose time is in the 120 minutes before this event (both ends of the window included). **The current event also counts if it qualifies.** Missing if none. |
| `f.card_max_30m` | Largest `event.amount` among the earlier card payments (`CARD_TXN`) of the same card (`card_id`), whose time is in the 30 minutes before this event (both ends of the window included). The current event does not count. Missing if none. |
| `f.card_txn_15m` | Number of earlier card payments (`CARD_TXN`) of the same card (`card_id`), whose time is in the 15 minutes before this event (both ends of the window included). The current event does not count. 0 if none. |
| `f.cash_count_60m` | Number of earlier MFS cash-outs (`MFS_CASHOUT`) of the same **customer** (`customer.id`), whose time is in the 60 minutes before this event (both ends of the window included). The current event does not count. 0 if none. |
| `f.cash_max_45m` | Largest `event.amount` among the earlier MFS cash-outs (`MFS_CASHOUT`) of the same account (`account_id`), whose time is in the 45 minutes before this event (both ends of the window included). The current event does not count. Missing if none. |
| `f.cashouts_10m` | Number of earlier MFS cash-outs (`MFS_CASHOUT`) of the same account (`account_id`), whose time is in the 10 minutes before this event (both ends of the window included). The current event does not count. 0 if none. |
| `f.cp_senders_30m` | Number of different values of `event.account_id` (values of different types differ) among the earlier transfers (`TRANSFER`) of the same payee account (`counterparty.account_id`), whose time is in the 30 minutes before this event (both ends of the window included). **The current event also counts if it qualifies.** 0 if none. |
| `f.cust_amt_60m` | Sum of `event.amount` over the earlier transfers or logins (`TRANSFER`, `LOGIN`) of the same customer (`customer.id`), whose time is in the 60 minutes before this event (both ends of the window included); events without `event.amount` are skipped. The current event does not count. 0 if none. |
| `f.dev_big_60m` | Number of earlier transfers or MFS cash-outs (`TRANSFER`, `MFS_CASHOUT`) of the same device (`device_id`) whose `event.amount` is at least 10000, whose time is in the 60 minutes before this event (both ends of the window included). The current event does not count. 0 if none. |
| `f.dev_fail_30m` | Number of earlier logins (`LOGIN`) of the same device (`device_id`) whose `event.success` equals false, whose time is in the 30 minutes before this event (both ends of the window included). The current event does not count. 0 if none. |
| `f.dev_people_60m` | Number of different values of `event.customer.id` (values of different types differ) among the earlier logins or transfers (`LOGIN`, `TRANSFER`) of the same device (`device_id`), whose time is in the 60 minutes before this event (both ends of the window included). The current event does not count. 0 if none. |
| `f.devices_60m` | Number of different values of `event.device_id` (values of different types differ) among the earlier logins (`LOGIN`) of the same customer (`customer.id`), whose time is in the 60 minutes before this event (both ends of the window included). The current event does not count. 0 if none. |
| `f.failed_25m` | Number of earlier logins (`LOGIN`) of the same customer (`customer.id`) whose `event.success` equals false, whose time is in the 25 minutes before this event (both ends of the window included). The current event does not count. 0 if none. |
| `f.failed_logins_{N}m` | Number of earlier logins (`LOGIN`) of the same customer (`customer.id`) whose `event.success` equals false, whose time is in the N minutes before this event (both ends of the window included). The current event does not count. 0 if none. **N is 20, 30, 45 or 60; no other window is defined.** |
| `f.last_memo` | The `event.memo` of the latest earlier event among the transfers (`TRANSFER`) of the same account (`account_id`). Missing if there is none, or if that event has no `event.memo`. |
| `f.last_out_memo` | The `event.memo` of the latest earlier event among the transfers or MFS cash-outs (`TRANSFER`, `MFS_CASHOUT`) of the same account (`account_id`). Missing if there is none, or if that event has no `event.memo`. |
| `f.last_reset_method` | The `event.method` of the latest earlier event among the password resets (`PASSWORD_RESET`) of the same customer (`customer.id`). Missing if there is none, or if that event has no `event.method`. |
| `f.mins_since_device_change` | Whole minutes, rounded down, from the latest earlier event among the device changes (`DEVICE_CHANGE`) of the same customer (`customer.id`) to this event. Missing if there is none. |
| `f.mins_since_fail` | Whole minutes, rounded down, from the latest earlier event among the logins (`LOGIN`) of the same customer (`customer.id`) whose `event.success` equals false to this event. Missing if there is none. |
| `f.mins_since_login` | Whole minutes, rounded down, from the latest earlier event among the logins (`LOGIN`) of the same customer (`customer.id`) whose `event.success` equals true to this event. Missing if there is none. |
| `f.mins_since_out` | Whole minutes, rounded down, from the latest earlier event among the transfers, MFS cash-outs, card payments or bill payments (`TRANSFER`, `MFS_CASHOUT`, `CARD_TXN`, `BILL_PAY`) of the same account (`account_id`) to this event. Missing if there is none. |
| `f.mins_since_reset` | Whole minutes, rounded down, from the latest earlier event among the password resets (`PASSWORD_RESET`) of the same customer (`customer.id`) to this event. Missing if there is none. |
| `f.mins_since_sim_swap` | Whole minutes, rounded down, from the latest earlier event among the SIM swaps (`SIM_SWAP`) of the same customer (`customer.id`) to this event. Missing if there is none. |
| `f.new_device` | The `event.new_device_id` of the latest earlier event among the device changes (`DEVICE_CHANGE`) of the same customer (`customer.id`). Missing if there is none, or if that event has no `event.new_device_id`. |
| `f.out_cnt_60m` | Number of earlier transfers, MFS cash-outs, card payments or bill payments (`TRANSFER`, `MFS_CASHOUT`, `CARD_TXN`, `BILL_PAY`) of the same account (`account_id`), whose time is in the 60 minutes before this event (both ends of the window included). The current event does not count. 0 if none. |
| `f.out_count_{N}m` | Number of earlier transfers, MFS cash-outs, card payments or bill payments (`TRANSFER`, `MFS_CASHOUT`, `CARD_TXN`, `BILL_PAY`) of the same account (`account_id`), whose time is in the N minutes before this event (both ends of the window included). The current event does not count. 0 if none. **N is 10, 15, 20, 25 or 30; no other window is defined.** |
| `f.out_new_sum_90m` | Sum of `event.amount` over the earlier transfers (`TRANSFER`) of the same account (`account_id`) whose `event.counterparty.first_seen` is missing or null, whose time is in the 90 minutes before this event (both ends of the window included); events without `event.amount` are skipped. The current event does not count. 0 if none. |
| `f.out_sum_30m_inc` | Sum of `event.amount` over the earlier transfers, MFS cash-outs, card payments or bill payments (`TRANSFER`, `MFS_CASHOUT`, `CARD_TXN`, `BILL_PAY`) of the same account (`account_id`), whose time is in the 30 minutes before this event (both ends of the window included); events without `event.amount` are skipped. **The current event also counts if it qualifies.** 0 if none. |
| `f.out_sum_{N}m` | Sum of `event.amount` over the earlier transfers, MFS cash-outs, card payments or bill payments (`TRANSFER`, `MFS_CASHOUT`, `CARD_TXN`, `BILL_PAY`) of the same account (`account_id`), whose time is in the N minutes before this event (both ends of the window included); events without `event.amount` are skipped. The current event does not count. 0 if none. **N is 15, 30, 60 or 90; no other window is defined.** |
| `f.payers_60m` | Number of different values of `event.account_id` (values of different types differ) among the earlier transfers (`TRANSFER`) of the same payee account (`counterparty.account_id`), whose time is in the 60 minutes before this event (both ends of the window included). The current event does not count. 0 if none. |
| `f.senders_15m` | Number of different values of `event.account_id` (values of different types differ) among the earlier transfers (`TRANSFER`) of the same payee account (`counterparty.account_id`), whose time is in the 15 minutes before this event (both ends of the window included). **The current event also counts if it qualifies.** 0 if none. |
| `f.senders_to_cp_60m` | Number of different values of `event.account_id` (values of different types differ) among the earlier transfers (`TRANSFER`) of the same payee account (`counterparty.account_id`), whose time is in the 60 minutes before this event (both ends of the window included). **The current event also counts if it qualifies.** 0 if none. |
| `f.small_card_10m` | Number of earlier card payments (`CARD_TXN`) of the same card (`card_id`) whose `event.amount` is at most 100, whose time is in the 10 minutes before this event (both ends of the window included). The current event does not count. 0 if none. |
| `f.tr_max_60m` | Largest `event.amount` among the earlier transfers (`TRANSFER`) of the same account (`account_id`), whose time is in the 60 minutes before this event (both ends of the window included). The current event does not count. Missing if none. |

### Outcome words

| Keyword | Said as |
|---|---|
| `APPROVE` | "approve" |
| `HOLD` | "hold" |
| `DECLINE` | "decline" |
| `ACCOUNT_TAKEOVER` | "account takeover" |
| `MULE_ACTIVITY` | "mule activity" |
| `SOCIAL_ENGINEERING_SCAM` | "social engineering scam" |
| `CARD_TESTING` | "card testing" |
| `DORMANT_REACTIVATION` | "dormant reactivation" |
| `NONE` | "no fraud reason" |
| freeze | "freeze the account" |
| stop | "don't check any further rules" |
| continue | "keep checking the rest" |

---

## See You in Byte City

**1 JANUARY 2027 · RUET, RAJSHAHI**

- **Presented by:** Pubali Bank PLC
- **Technical partners:** Poridhi.io · GOTMYHOST
- **Silver sponsor:** Dynamic Solution Innovators Ltd.
- **Club partner:** RUET Computing Society

csefest.ruet.ac.bd/events/hackathon

