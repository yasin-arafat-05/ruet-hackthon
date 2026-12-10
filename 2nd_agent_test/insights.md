# Night Watch: 2nd Agent অডিট রিপোর্ট

**তারিখ:** ১০ ডিসেম্বর ২০২৬, রাত ~৮:৪৫ (সাবমিশন লক রাত ১০টায়)
**লাইভ URL:** https://yasin.eastasia.cloudapp.azure.com, ডিপ্লয়ড কমিট `84ce909` (লোকাল `app/` এর সাথে হুবহু এক, `git diff 84ce909 -- app/` খালি)
**যা চালানো হয়েছে:**
- `2nd_agent_test/replay_night0.py`: Night_0 লাইভ ও লোকালে রিপ্লে, টাইপ সহ কঠোর তুলনা (`True` ≠ `1`)
- `2nd_agent_test/test_audit_edge_cases.py`: ৪৮টা এজ-কেস টেস্ট (LLM এর বদলে fake compiler)। ফল: **৬টা fail, ৪২টা pass**
- `2nd_agent_test/live_probe.py`: লাইভে rush hour, isolation, gap, stale, 400 আর status code যাচাই
- বিদ্যমান `tests/`: ১২৫/১২৫ pass

চালানোর কমান্ড (রিপো রুট থেকে):
```
python3 2nd_agent_test/replay_night0.py https://yasin.eastasia.cloudapp.azure.com
PYTHONPATH=. pytest -q -p no:cacheprovider 2nd_agent_test/test_audit_edge_cases.py
python3 2nd_agent_test/live_probe.py
```

---

## ১. Night_0 রিপ্লের ফল

### লাইভ সার্ভিস (২ বার চালানো হয়েছে, দুবারই একই ফল)

| seq | type | expected | actual | কোন ফিল্ড আলাদা |
|---|---|---|---|---|
| 1 | SESSION_START | 200 | 200 | – |
| 2 | LOGIN | 200 | 200 | – |
| 3 | LOGIN (ooo) | 200 | 200 | – |
| 4 | SIM_SWAP (ooo) | 200 | 200 | – |
| 5 | RULES_UPDATE | 200 | 200 | – |
| **6** | **TRANSFER** | 200 | 200 | `decision`: HOLD হওয়ার কথা, এসেছে APPROVE · `reason_codes`: `["ACCOUNT_TAKEOVER"]` হওয়ার কথা, এসেছে `["NONE"]` · `matched_rules`: `["R-ATO-03"]` হওয়ার কথা, এসেছে `[]` · `balance_after`: 65000 হওয়ার কথা, এসেছে 65000 ✓ (APPROVE এও একই সংখ্যা) · `facts`: চারটা fact এর একটাও নেই (`f.mins_since_sim_swap`, `counterparty.is_new`, `f.out_count_10m`, `f.failed_logins_45m`) |
| 7 | SESSION_END | 200 | 200 | – |

**পাস রেট: ৬/৭ delivery।** একমাত্র মানি ইভেন্টটাই ভুল, অর্থাৎ যে ইভেন্টে আসল নম্বর আছে সেটাই গেছে। প্রতিটা রিকোয়েস্ট ~৩৫০ms এ এসেছে।

### লোকাল সার্ভার (LLM key ছাড়া)
লাইভের হুবহু একই ফল (৬/৭)। লগে দেখা যাচ্ছে `could not compile rule R-ATO-02`। ফলে প্রমাণিত যে লাইভে **LLM কম্পাইলার কাজ করছে না** (নিচে F-01)।

### লোকাল (`tests/test_night0.py`, ঠিকঠাক compiled rule দিয়ে)
৭/৭ পাস। মানে ইঞ্জিন, লেজার আর ফিচারের লজিক Night_0 এর জন্য ঠিক আছে। সমস্যা শুধু কম্পাইলেশনে।

---

## ২. Findings (গুরুত্ব অনুযায়ী সাজানো)

### [F-01] [CRITICAL] [Rule engine 14 + Facts 18 + Consequences 12 + Ledger আংশিক]
**শিরোনাম:** লাইভ সার্ভারে LLM rule compiler কাজ করছে না। সব রুল চুপচাপ বাদ পড়ছে, প্রতিটা মানি ইভেন্ট ডিফল্ট সিদ্ধান্ত পাচ্ছে।

- **স্পেক যা বলে:** RL §1, "link each phrase… rebuild the exact rule… run it exactly"। PS §8.2 অনুযায়ী facts এ থাকবে "every feature and every built-in fact that an enabled rule of the live ruleset reads"।
- **কোড যা করে:** `app/compiler.py` প্রতিটা rule text Claude API (`claude-opus-5-5`) দিয়ে কম্পাইল করে। key না থাকলে বা কল ফেইল করলে `compile_ruleset` সেই রুলটা বাদ দেয় (`return None`)। তারপর `engine._process` তবুও ACK দেয় (422 দেয় না)। ফলে রুলসেট খালি থাকে, সব ইভেন্ট ডিফল্ট `APPROVE/NONE` পায়, আর `facts = {}`। লোকাল `.env` এ `ANTHROPIC_API_KEY` খালি। লাইভের আচরণও হুবহু key ছাড়া লোকাল সার্ভারের মতো, আর উত্তর ৩৫০ms এ আসছে, অর্থাৎ কোনো LLM কল সফল হচ্ছে না।
- **Repro:** `python3 2nd_agent_test/replay_night0.py`
- **Expected (seq 6):** `200 {"decision":"HOLD","reason_codes":["ACCOUNT_TAKEOVER"],"matched_rules":["R-ATO-03"],"actions":[],"balance_after":65000,"facts":{"f.mins_since_sim_swap":15,"counterparty.is_new":true,"f.out_count_10m":0,"f.failed_logins_45m":2}}`
- **Actual:** `200 {"decision":"APPROVE","reason_codes":["NONE"],"matched_rules":[],"actions":[],"balance_after":65000,"facts":{}}`
- **প্রভাব:** হিডেন নাইটের প্রতিটা মানি-আউট ইভেন্টে decision, reason, matched_rules আর সব facts ভুল হবে। Facts এর ১৮ মার্ক প্রায় পুরোটাই যাবে, Rule engine এর ১৪ এর বেশিরভাগ যাবে, আর Consequences (Taka saved = ০) এর ১২ যাবে। HOLD/DECLINE না হওয়ায় balance_after ও freeze এর চেক ভুল হবে, তাই Ledger এরও কিছু অংশ যাবে। **আনুমানিক ৪০+ মার্ক ঝুঁকিতে।**
- **Fix (এখনই, ৫ মিনিটের কাজ):**
  1. VM এর `~/nightwatch/.env` এ `ANTHROPIC_API_KEY=...` বসান, তারপর `docker compose up -d app` চালান (compose ফাইলে env আগেই পাস করা আছে)।
  2. তারপর `python3 2nd_agent_test/replay_night0.py` চালিয়ে seq 6 এ `HOLD` + ৪টা facts আসছে কিনা দেখুন।
  3. `scripts/check_compiler.py` চালিয়ে কম্পাইল করা JSON যে RL §1.7 এর সাথে মেলে সেটা নিশ্চিত করুন।
  4. **সতর্কতা:** রাত ১০টার পর কোনো redeploy করা যাবে না (RB §3.1, "changing the deployment after the deadline sets the score to zero")। তাই key বসানো আর যাচাই, দুটোই ১০টার আগে শেষ করতে হবে।

### [F-02] [CRITICAL] [Idempotency 9 + Out-of-order 12]
**শিরোনাম:** কোনো seq প্রসেস হওয়ার মাঝখানে তার ডুপ্লিকেট এলে সেটা ৫০৩ পায়, তারপর পুরো রাত `STALE_SEQ` এ ভেঙে পড়ে।

- **স্পেক যা বলে:** PS §6, "Answer a duplicate with exactly the response you gave that seq the first time"। PS §5.1 অনুযায়ী 503 কোনো অনুমোদিত status নয়।
- **কোড যা করে:** `app/engine.py:109` এ `p = self.pending.pop(self.next_seq)` ইভেন্টটাকে `pending` থেকে সরিয়ে দেয়, তারপর `await self._process(...)` চলে। money-out ইভেন্ট `await self._rules()` এ LLM কম্পাইল শেষ হওয়ার অপেক্ষা করে। এই সময়ে seq টা `responses` এ নেই, `pending` এ নেই, আর `next_seq` ও বাড়েনি। তাই `submit` (`engine.py:86-90`) ডুপ্লিকেটটাকে **নতুন pending** হিসেবে রেখে দেয়।
  - ডুপ্লিকেটের future কখনো resolve হয় না, তাই ৭.৫ সেকেন্ড পরে `503 {"error":"TIMEOUT"}` আসে।
  - stale entry টা `pending` এ চিরকাল থেকে যায়। পাম্প মনে করে "পরের কোনো seq অপেক্ষা করছে", তাই প্রতি ১.৫ সেকেন্ডে পরের seq give up করে: 3, 4, 5, 6… (পরীক্ষায় `given_up: [3,4,5,6]`)। পরের যে ইভেন্ট আগেরটার ১.৫ সেকেন্ডের বেশি পরে আসে, সেটা `409 STALE_SEQ` পায়।
  - ভিন্ন payload এর ডুপ্লিকেট এই সময়ে এলে সেটাও 409 PAYLOAD_MISMATCH না পেয়ে আটকে যায়।
- **কখন ঘটে:** প্রতিটা SESSION_START/RULES_UPDATE এর পরের প্রথম money-out ইভেন্ট LLM কম্পাইলের (কয়েক সেকেন্ড) অপেক্ষা করে। হিডেন নাইটে রুলের টেক্সট নতুন, তাই প্রতিবারই কম্পাইল হবে। গ্রেডার ডুপ্লিকেট পাঠায় (PS §6)। দুটো মিললেই বাগটা ঘটবে। **F-01 ঠিক করার পরেই এটা আসলে ঘটতে শুরু করবে।**
- **Repro:** `pytest 2nd_agent_test/test_audit_edge_cases.py::test_duplicate_while_original_in_flight` (কম্পাইল ১ সেকেন্ড, ০.২ সেকেন্ড পরে ডুপ্লিকেট পাঠানো হয়)
- **Expected:** ডুপ্লিকেট = `200` এবং প্রথম উত্তরের হুবহু কপি। seq 3 = `200 ACK`।
- **Actual:** ডুপ্লিকেট = `503 {"error":"TIMEOUT"}`। seq 3 = `409 {"error":"STALE_SEQ"}`।
- **Fix:** `_pump` এ pop না করে রেখে দিন:
  ```python
  p = self.pending[self.next_seq]          # pop নয়
  ... status, body = await self._process(p.event) ...
  self.responses[self.next_seq] = (p.hash, status, body)
  del self.pending[self.next_seq]
  self.next_seq += 1
  ```
  এতে in-flight ডুপ্লিকেট `seq in self.pending` শাখায় গিয়ে একই future শেয়ার করবে, আর payload আলাদা হলে 409 পাবে।

### [F-03] [CRITICAL] [সব dimension: timeout = ঐ ইভেন্টের সব চেক fail]
**শিরোনাম:** কম্পাইল ধীর হলে `503 TIMEOUT` আসে, আর পুরো সেশনের পাম্প আটকে থাকে।

- **স্পেক যা বলে:** PS §5.1, "Any other status… Every check on that event fails"। PS §12, "Each /decide call is answered within 8 s"। RL §1.8, "Compiling counts towards the 8-second limit"।
- **কোড যা করে:** `engine.py:98-101` ৭.৫ সেকেন্ড পরে `503` দেয়। কম্পাইলার এভাবে কনফিগার করা: `CALL_TIMEOUT=20s`, Anthropic `max_retries=1`, আর `compile_text` এ ২টা attempt। ফলে একটা রুল সবচেয়ে খারাপ ক্ষেত্রে ~৮০ সেকেন্ড নিতে পারে। এর মধ্যে money-out ইভেন্ট `await self._rules()` এ আটকে থাকে, আর ঐ সেশনের পরের সব ইভেন্টও 503 পায়। মডেল Opus (সবচেয়ে ধীর), যদিও effort=low।
- **Repro:** `pytest …::test_slow_compile_never_returns_503` (কম্পাইল ৯ সেকেন্ড)
- **Expected:** ৮ সেকেন্ডের মধ্যে 200।
- **Actual:** `503 {"error":"TIMEOUT"}`
- **Fix:**
  - (ক) `_rules()` এ `asyncio.wait_for(self.ruleset_task, timeout=max(0.5, 6.5 - elapsed))` ব্যবহার করুন। timeout হলে আগের ruleset বা default দিয়ে চালিয়ে যান, আর task টা ব্যাকগ্রাউন্ডে শেষ হতে দিন যাতে পরের ইভেন্ট সেটা পায়।
  - (খ) `LLM_TIMEOUT_S=5`, `max_retries=0`, attempt ১টা।
  - (গ) কম লেটেন্সির মডেল বিবেচনা করুন (Sonnet/Haiku)।
  - (ঘ) কখনোই 503 দেবেন না। শেষ ভরসা হিসেবে 200 + default body দিন।

### [F-04] [MEDIUM] [Out-of-order]
**শিরোনাম:** পরপর অনেকগুলো seq হারালে প্রতিটার জন্য আলাদা করে ১.৫ সেকেন্ড অপেক্ষা হয়। ৫টা বা তার বেশি হলে 503।

- **স্পেক যা বলে:** PS §6.2, gap timeout 1500 ms। PS §12, প্রতি রিকোয়েস্ট 8 s।
- **কোড যা করে:** `engine.py:135-140` একটা seq give up করার পর `gap_since=None` করে দেয়। ফলে পরের missing seq এর জন্য আবার নতুন করে পুরো ১.৫ সেকেন্ড অপেক্ষা শুরু হয়।
- **Repro:** `…::test_many_consecutive_lost_seqs_no_503` (seq 2..7 হারানো, seq 8 পাঠানো হয়েছে)
- **Actual:** `503 {"error":"TIMEOUT"}`। **Expected:** 200।
- **Fix:** timeout হলে সবচেয়ে ছোট pending seq এর আগের **সব** missing seq একসাথে give up করুন:
  `self.given_up.update(range(self.next_seq, min(self.pending))); self.next_seq = min(self.pending)`। এটা AMBIGUOUS অংশের (§৪) একটা ব্যাখ্যা, তবে ৮ সেকেন্ডের নিয়মের কারণে এটাই নিরাপদ পথ।

### [F-05] [MEDIUM] [Rule engine / Facts]
**শিরোনাম:** পরপর দুটো RULES_UPDATE কম্পাইলে ফেইল করলে শেষ ভালো ruleset হারিয়ে যায়।

- **স্পেক যা বলে:** RL §1.8, "After a failed RULES_UPDATE the previous ruleset stays in force"।
- **কোড যা করে:** `engine.py:153` এ `prev_ruleset_task = self.ruleset_task` শুধু এক ধাপ পেছনের task মনে রাখে। R1 ঠিক থাকলে, R2 ফেইল করলে prev = R1 ঠিক থাকে। কিন্তু তারপর R3 ফেইল করলে prev = R2 (যেটা নিজেই ফেইল করা, খালি), তাই default চলে আসে।
- **Repro:** `…::test_two_failed_rules_updates_keep_last_good_ruleset`
- **Expected:** seq 5 এ `matched_rules:["R-GOOD"]`। **Actual:** `[]`, APPROVE।
- **Fix:** task না রেখে `self.last_good_ruleset: Ruleset` রাখুন। ফেইল হলে সেটাই ব্যবহার করুন। শুধু LLM ডাউন থাকলে এটা ঘটবে, তাই F-01 ঠিক হলে ঝুঁকি কম।

### [F-06] [MEDIUM] [Reliability / সব dimension]
**শিরোনাম:** hot path এ Postgres audit write টাইমআউট ছাড়াই `await` হয়।

- **কোড যা করে:** `main.py:98` এ `await audit.write(...)`। asyncpg pool এর `max_size=5`, আর acquire এ কোনো timeout নেই। ৩০টা রিকোয়েস্টের burst এ সবাই লাইনে দাঁড়ায়। Postgres আটকে গেলে (ডিস্ক ভরে গেলে, lock হলে) সব `/decide` আটকে যায় আর ৮ সেকেন্ডের timeout হয়। exception ধরা হয়, কিন্তু hang ধরা হয় না।
- **Fix:** `asyncio.create_task(audit.write(...))` (fire-and-forget) অথবা `asyncio.wait_for(..., 0.3)`। ১০টার আগে কোডে হাত দেওয়ার সময় না থাকলে অন্তত Postgres এর ডিস্ক আর মেমরি মনিটর করুন।

### [F-07] [MEDIUM] [Reliability]
**শিরোনাম:** সব state শুধু প্রসেসের মেমরিতে থাকে। রিস্টার্ট হলে চলমান সব নাইট হারিয়ে যায়।

- **কোড যা করে:** `engine.sessions` একটা dict। Redis `IdempotencyCache` লেখা আছে কিন্তু `submit` এ কোথাও ব্যবহার হয় না (`storage.cache.get/put` কেউ ডাকে না)। কনটেইনার রিস্টার্ট হলে (OOM, docker restart, VM reboot) সব চলমান নাইটের প্রতিটা ইভেন্ট `400 UNKNOWN_SESSION` পায়। সেশন কখনো মুছে ফেলা হয় না, তাই ৪৮ ঘণ্টায় মেমরি ধীরে ধীরে বাড়বে (প্রতি নাইট ছোট, তাই সম্ভবত সমস্যা হবে না)।
- **Fix (সময় না থাকলে):** রিস্টার্ট এড়িয়ে চলুন। VM এ swap চালু রাখুন। `docker stats` দেখুন।

### [F-08] [LOW] [Validation]
**শিরোনাম:** অনেক গভীর nested JSON পাঠালে লাইভে **HTTP 500** আসে।

- **স্পেক যা বলে:** PS §5.1 অনুযায়ী 500 মানে "every check fails"। নিয়ম হলো কখনো 500 নয়।
- **কোড যা করে:** `main.py:68-70` শুধু `ValueError, UnicodeDecodeError` ধরে। Python 3.12 এ `RecursionError` ধরা পড়ে না।
- **Repro (লাইভে নিশ্চিত করা):** `curl -X POST …/decide --data-binary "$(python3 -c 'print("["*50000+"]"*50000)')"` চালালে `500 Internal Server Error` আসে।
- **Expected:** `400 {"error":"MALFORMED_JSON"}`।
- **Fix:** `except Exception: return err(400,"MALFORMED_JSON")`। সাথে একটা গ্লোবাল `@app.exception_handler(Exception)` যোগ করুন যেটা 500 এর বদলে 400 দেয়।

### [F-09] [LOW] [Validation]
**শিরোনাম:** `NaN` / `Infinity` কে বৈধ JSON হিসেবে নেওয়া হয়।

- **স্পেক যা বলে:** PS §8.4, "The body is not valid JSON" হলে MALFORMED_JSON। `NaN` JSON নয় (RFC 8259)।
- **কোড যা করে:** Python এর `json.loads` এগুলো গ্রহণ করে। তাই `{"…","amount":NaN}` পাঠালে `INVALID_FIELD`/`MISSING_FIELD` আসে।
- **Repro:** `…::test_malformed_json[...NaN...]`, ফল `400 MISSING_FIELD`।
- **Fix:** `json.loads(body, parse_constant=_reject)`, যেখানে `_reject` একটা `ValueError` তোলে।

### [F-10] [LOW] [Submission]
**শিরোনাম:** README তে কিছু ছোটখাটো ঘাটতি।
- README তে `problem.md` এর লিংক আছে, কিন্তু ফাইলটা মুছে ফেলা হয়েছে (git status এ `D problem.md`)।
- Credits এ Postgres, Redis, nginx, certbot/Let's Encrypt নেই (RB §4.1: "all must be credited")।
- RB §3.1 অনুযায়ী ফর্মে **ডিপ্লয় করা কমিট হ্যাশ** (`84ce909…`) দিতে হবে। লোকালে অনেক uncommitted ফাইল আছে। push করলে নতুন কমিট ডিপ্লয় হবে, তাই ফর্মে শেষ ডিপ্লয় করা কমিটই দিন।
- Secrets: `.env` gitignored, git history তে কখনো ছিল না। ✓

### [F-11] [LOW] [Reliability: LLM নির্ভরতা]
৪৮ ঘণ্টার মূল্যায়নে অনেক নাইট একসাথে চলবে, আর প্রতিটা নতুন rule text একটা Opus কল। পেইড API কোটা বা rate limit (429) শেষ হলে F-01 এর মতো রুল চুপচাপ বাদ পড়বে। text-ভিত্তিক cache (মেমরি + Redis) আছে ✓। key বসানোর পর Anthropic কনসোলে spend limit আর rate limit দেখে নিন।

### যেগুলো যাচাই করে **ঠিক** পেয়েছি (লাইভ + লোকাল)
- Rush hour: ৩০টা একসাথে (উল্টো seq ক্রমে) ১০০০০ করে, ব্যালান্স ১,০০,০০০। **ঠিক ১০টা APPROVE**, সর্বনিম্ন balance 0, সর্বোচ্চ latency ০.৪৯ সেকেন্ড (লাইভ)।
- দুটো সেশন একসাথে চলেছে, একটার state অন্যটায় লিক করেনি (লাইভ)।
- ডুপ্লিকেট (প্রসেস হয়ে যাওয়ার পরে) → একই উত্তর। ভিন্ন payload → `409 PAYLOAD_MISMATCH`। gap: seq 3 ~১.৮৬ সেকেন্ডে প্রসেস হয়েছে। দেরিতে আসা seq 2 → `409 STALE_SEQ`। invalid seq 2 এর পরে valid seq 2 → 200 (লাইভ)।
- MALFORMED_JSON (array, string, null, number, ভাঙা JSON, invalid UTF-8) ঠিক আছে। FastAPI এর ডিফল্ট 422 কোথাও আসে না।
- ২৫টা validation কেস (bool/float/str amount, 0, negative, null, ts Z/millis/+05:00, seq bool/str, first_seen absent, ভুল তারিখ, enum, UNKNOWN_ACCOUNT, INTERNAL UNKNOWN_ACCOUNT, UNKNOWN_SESSION, memo int) সব ঠিক। 400 seq এর পালা নেয় না ✓।
- লেজার: hold capacity (একই ঘণ্টা, পরের ঘণ্টা, matched_rules অপরিবর্তিত, ডেবিট), INTERNAL HOLD এর পর LEGIT এলে রিসিভারে ক্রেডিট, পুনরাবৃত্ত verdict এর কোনো প্রভাব নেই, freeze, frozen এর মধ্যে salary ক্রেডিট, frozen funds এর আগে চেক হয়, step 2/3 এ `matched_rules: []` আর `facts` খালি ✓।
- FRAUD verdict ঐ payee কে confirmed_fraud করে, এমনকি আমরা নিজেরা DECLINE করে থাকলেও ✓।
- টাইপ-ফাঁদ: `is_new eq 1` মেলে না, `in [true]` মেলে না, missing এর উপর `neq` false, empty `any` false, `contains_any [""]` মেলে, অনির্ধারিত `f.out_count_45m` missing থাকে আর echo হয় না, বাংলা contains_any কাজ করে ✓।
- ফিচার: `f.last_memo` (সর্বশেষটায় memo না থাকলে missing, পুরোনোটায় ফিরে যায় না), `f.agents_90m`, `f.cash_max_45m`, `f.out_sum_30m_inc` (বর্তমান ইভেন্ট গোনা হয়), `f.cp_senders_30m`, `f.cash_count_60m` (customer অনুযায়ী), `f.out_new_sum_90m`, `mins_since_beneficiary_add`, `first_seen_days`, `amount_pct`, `geo_is_home` ✓।
- keyword table এর ৪৯টা ফিচারের প্রতিটা (`app/keywords.py`) টেবিলের সাথে লাইন ধরে মিলিয়েছি: event types, key, window, include_current, empty value সব মেলে ✓।

---

## ৩. Checklist status

| # | আইটেম | স্ট্যাটাস | নোট |
|---|---|---|---|
| A1 | `/health` 200 `{"status":"ok"}` | PASS | লাইভ ০.৩৬ সেকেন্ড |
| A2 | `/decide` সব টাইপের জন্য | PASS | |
| A3 | শুধু 200/400/409/422 | **FAIL** | 503 TIMEOUT (F-02, F-03, F-04), 500 গভীর JSON এ (F-08) |
| A4 | error body `{"error":code}` | PASS | 503 বাদে |
| A5 | non-JSON বা non-object → MALFORMED_JSON | PASS* | NaN/Infinity (F-09), গভীর nesting (F-08) |
| A6 | <8 সেকেন্ড, LLM timeout/fallback/cache | **FAIL** | timeout ২০s×retry, কোনো budget নেই (F-03)। cache আছে ✓ |
| B1 | UNKNOWN_TYPE | PASS | |
| B2 | UNKNOWN_SESSION | PASS | |
| B3 | MISSING_FIELD (null সহ, nested, first_seen key) | PASS | |
| B4 | INVALID_FIELD (bool/float/enum/ts/seq/success/first_seen) | PASS | |
| B5 | UNKNOWN_ACCOUNT (+INTERNAL) | PASS | |
| B6 | অজানা extra ফিল্ড উপেক্ষা | PASS | |
| B7 | 400 কোনো state বদলায় না / পালা নেয় না | PASS | লাইভেও যাচাই করা |
| B8 | চেকের ক্রম / crash নেই | PASS* | F-08 বাদে |
| C1 | seq 1 SESSION_START | PASS | |
| C2 | seq ক্রমে প্রসেসিং, buffer | PASS | |
| C3 | gap = `config.gap_timeout_ms` | PASS* | config থেকে পড়ে ✓, পরপর অনেক gap হলে সমস্যা (F-04) |
| C4 | STALE_SEQ | PASS | লাইভ |
| C5 | ডুপ্লিকেট = প্রথম উত্তরের কপি | PASS* | in-flight অবস্থায় FAIL (F-02) |
| C6 | PAYLOAD_MISMATCH | PASS* | in-flight অবস্থায় FAIL (F-02) |
| C7 | buffered বা in-flight ডুপ্লিকেট দুবার প্রসেস হয় না | **FAIL** | in-flight (F-02)। buffered অবস্থায় ঠিক |
| C8 | received_at ব্যবহার হয় না | PASS | hash থেকেও বাদ (AMBIGUOUS, §৪) |
| D1 | প্রতি সেশনে সিরিয়াল, double-spend নেই | PASS | লাইভে ৩০ burst → ১০টা approve |
| D2 | সেশনগুলো সমান্তরালে চলে | PASS | গ্লোবাল lock নেই |
| D3 | সেশনের মধ্যে state লিক নেই | PASS | |
| D4 | worker সংখ্যা | PASS | `--workers 1` |
| E1 | money-in → APPROVE, frozen এও ক্রেডিট | PASS | |
| E2 | money-out এর ৪টা টাইপ | PASS | |
| E3 | pipeline এর ক্রম ১→৭ | PASS | |
| E4 | step 2/3 এ `[]`, rules এ যায় না | PASS | |
| E5 | available balance | PASS | |
| E6 | APPROVE/HOLD/DECLINE এর টাকার প্রভাব | PASS | |
| E7 | INTERNAL ক্রেডিট নিয়ম | PASS | |
| E8 | hold capacity | PASS | |
| E9 | freeze | PASS | |
| E10 | balance_after | PASS | |
| E11 | non-money ACK body | PASS | |
| E12 | explanation string | PASS | |
| E13 | ANALYST_VERDICT | PASS | |
| F1 | ruleset বদল = পুরো প্রতিস্থাপন | PASS | |
| F2-F7 | phrase → keyword, boundary, টাইপ, outcome | **যাচাই করা যায়নি** | লাইভে LLM নেই (F-01)। প্রম্পট ঠিক দেখাচ্ছে, কিন্তু আউটপুট পরীক্ষা করা সম্ভব হয়নি |
| F8 | অনির্ধারিত fact → missing, 422 নয় | PASS | `undefined.*` → MISSING, echo হয় না |
| F9 | 422 / failed ruleset এর নিয়ম | FAIL/AMBIG | কখনো 422 দেয় না (সবসময় ACK, স্কোরের জন্য ঠিক)। পরপর দুবার ফেইল হলে (F-05) |
| F10 | P-03 কম্পাইল = RL §1.7 | **FAIL (লাইভ)** | কম্পাইলই হয় না (F-01) |
| F11 | LLM temp 0, validate, budget, cache | আংশিক | Anthropic পাথে temperature সেট করা নেই, keyword validate হয় না (অজানা → missing, যা ঠিক), কোনো budget নেই |
| G1 | priority, তারপর id codepoint | PASS | |
| G2 | disabled skip | PASS | |
| G3 | stop শুধু মিললে | PASS | |
| G4 | matched_rules এর ক্রম, default | PASS | |
| G5 | একাধিক non-stop match মিললে সিদ্ধান্ত | AMBIGUOUS | §৪ দেখুন |
| G6 | operators / টাইপ-ফাঁদ | PASS | |
| H1 | facts = enabled রুলের known fact, event.* নয় | PASS | |
| H2 | facts শুধু step 4 এ | PASS | |
| H3 | built-ins | PASS | |
| H4 | history নিয়ম | PASS | |
| H5 | RULES_UPDATE এর আগের history | PASS | |
| H6 | window [t−W,t] | PASS | |
| H7 | key মেলা, missing key | PASS | |
| H8 | প্রতিটা ফিচার টেবিলের সাথে | PASS | ৪৯টাই মিলিয়েছি |
| I1 | পাবলিক HTTPS, health | PASS | |
| I2 | README | PASS* | F-10 |
| I3 | secrets নেই | PASS | |
| I4 | ১৪ ডিসেম্বর পর্যন্ত টিকে থাকা | ঝুঁকি | F-06, F-07, F-11 |

---

## ৪. AMBIGUOUS (এগুলো ব্যাখ্যা, প্রমাণিত তথ্য নয়)

1. **একাধিক non-stop রুল মিললে decision আর reason_codes কী হবে।** PS §8.2 শুধু বলে: "reason_codes … From the matched rules… Order matters."। কোড সবচেয়ে কঠোর সিদ্ধান্তটা নেয় (DECLINE > HOLD > APPROVE)। reason এর ডুপ্লিকেট বাদ দেয়, আর আসল reason থাকলে NONE বাদ দেয় (`rules.py:142-152`)। **Night_0 এ মাত্র একটা রুল মেলে, তাই এটা নিষ্পত্তি হয় না।** কোডের ব্যাখ্যা যুক্তিসঙ্গত, কিন্তু অনুমান। সবচেয়ে সন্দেহজনক অংশ হলো ডুপ্লিকেট reason বাদ দেওয়া আর NONE বাদ দেওয়া।
2. **"same payload" এ `received_at` গোনা হবে কিনা।** PS §6 বলে "same seq, same payload", আর PS §7.2 বলে received_at "has no order. No rule and no pipeline step uses it"। কোড hash থেকে received_at বাদ দেয়। Night_0 তে কোনো ডুপ্লিকেট নেই। নিরাপদ ব্যাখ্যা হলো বাদ দেওয়া, কারণ নেটওয়ার্ক ডুপ্লিকেটে received_at আলাদা হতে পারে।
3. **পরপর একাধিক gap।** PS §6.2 শুধু বলে "Gap timeout 1500 ms"। প্রতিটা seq এর জন্য আলাদা ১.৫ সেকেন্ড, নাকি সব একসাথে, তা বলা নেই। ৮ সেকেন্ডের নিয়মের কারণে "একসাথে" নিরাপদ (F-04)।
4. **আংশিক কম্পাইল ফেইল।** RL §1.8 শুধু পুরো ruleset এর সফল বা ব্যর্থ হওয়ার কথা বলে। কোড ACK দেয় আর আংশিক ruleset চালায়। expected উত্তর সবসময় ACK, তাই ACK দেওয়া স্কোরের জন্য ভালো।
5. **অজানা সেশনের জন্য seq ≠ 1 নিয়ে SESSION_START।** কোড `INVALID_FIELD` দেয়। স্পেকে এই কেস নেই, আর গ্রেডার সম্ভবত এটা পাঠায় না।
6. **hold capacity এর ঘণ্টা।** কোড `ts[:13]` ব্যবহার করে, যা Dhaka ঘড়ির ঘণ্টা (সবসময় +06:00)। স্পেকের "hour by the Dhaka clock" এর সাথে মেলে।

---

## ৫. সবার আগে যে ৫টা ঠিক করবেন (প্রতি মিনিটে কত মার্ক, সেই হিসেবে)

1. **F-01: VM এ `ANTHROPIC_API_KEY` বসান, `docker compose up -d app` চালান, `replay_night0.py` দিয়ে ৭/৭ যাচাই করুন।** সময় ~৫ মিনিট, ঝুঁকিতে থাকা ৪০+ মার্ক। কোড বদলানো লাগবে না। **এটা ১০টার আগে করতেই হবে।**
2. **F-02: `_pump` এ `pending.pop` এর বদলে processing শেষে `del` করুন** (৩ লাইন)। Idempotency আর Out-of-order এর পুরো রাত বাঁচায়। F-01 ঠিক করলে এই বাগটা সক্রিয় হয়ে যায়, তাই দুটো একসাথে করুন।
3. **F-03: `_rules()` এ `wait_for` দিয়ে ~৬ সেকেন্ডের budget দিন, `LLM_TIMEOUT_S=5`, retry ০ করুন, আর কোথাও 503 নয়।** (~১০ লাইন)
4. **F-04: gap এ সব missing seq একসাথে give up করুন** (২ লাইন)।
5. **F-08 + F-06: `main.py` তে `except Exception` → MALFORMED_JSON, আর `audit.write` কে `create_task` করুন** (২ লাইন)।

> কোড বদলালে commit → push → CI deploy করতে হবে, আর সব **রাত ১০টার আগে**। ডিপ্লয়ের পরে অবশ্যই `replay_night0.py` আর `test_audit_edge_cases.py` চালাবেন, আর ফর্মে শেষ ডিপ্লয় করা কমিট হ্যাশ দেবেন।
