# Night Watch: 2nd Agent অডিট, রাউন্ড ২

**সময়:** ১০ ডিসেম্বর ২০২৬, রাত ৯:০৫ (সাবমিশন লক রাত ১০:০০, হাতে ~৫৫ মিনিট)
**লাইভ:** https://yasin.eastasia.cloudapp.azure.com, `/version` = `7068266` (লোকাল HEAD এর সাথে মেলে)
**আগের অডিটের পর কোডে যা বদলেছে:** `app/engine.py`, `app/main.py`, `app/compiler.py`, `docker-compose.yml`, `README.md`

## সারাংশ

| | রাউন্ড ১ (`84ce909`) | রাউন্ড ২ (`7068266`) |
|---|---|---|
| Night_0 লাইভ রিপ্লে | ৬/৭ | **৬/৭ (কোনো পরিবর্তন নেই)** |
| আমার এজ-কেস টেস্ট | ৪২/৪৮ | **৫০/৫০** (২টা নতুন টেস্ট সহ) |
| বিদ্যমান `tests/` | ১২৫/১২৫ | ১২৫/১২৫ |
| লাইভে 500 বা 503 | ছিল | **নেই** |
| LLM কম্পাইলার লাইভে | কাজ করে না | **এখনো কাজ করে না** |

ইঞ্জিনের রোবাস্টনেস বাগগুলো (F-02 থেকে F-09) সব ঠিক হয়েছে আর যাচাইও হয়েছে। কিন্তু **সবচেয়ে বড় বাগ F-01 এখনো লাইভে রয়ে গেছে।** তাই আসল স্কোর প্রায় একই জায়গায় আছে।

---

## ১. Night_0 রিপ্লে (লাইভ, ২ বার চালানো)

| seq | type | expected | actual | কোন ফিল্ড আলাদা |
|---|---|---|---|---|
| 1 | SESSION_START | 200 | 200 | – |
| 2 | LOGIN | 200 | 200 | – |
| 3 | LOGIN (ooo) | 200 | 200 | – |
| 4 | SIM_SWAP (ooo) | 200 | 200 | – |
| 5 | RULES_UPDATE | 200 | 200 | – |
| **6** | **TRANSFER** | 200 | 200 | `decision`: HOLD হওয়ার কথা, এসেছে APPROVE · `reason_codes`: `["ACCOUNT_TAKEOVER"]` হওয়ার কথা, এসেছে `["NONE"]` · `matched_rules`: `["R-ATO-03"]` হওয়ার কথা, এসেছে `[]` · ৪টা fact এর একটাও নেই |
| 7 | SESSION_END | 200 | 200 | – |

**পাস রেট: ৬/৭।** seq 6 এর উত্তর ৩৫০ms এ আসে, মানে কম্পাইলের কোনো কল সফল হচ্ছে না, সঙ্গে সঙ্গে ফেইল করছে।

---

## ২. Findings

### [R2-01] [CRITICAL] [Facts 18 + Rule engine 14 + Consequences 12 + Ledger আংশিক]: আগের F-01, এখনো ঠিক হয়নি
**শিরোনাম:** লাইভে LLM rule compiler এখনো কাজ করছে না। সব রুল বাদ পড়ছে।

- **স্পেক যা বলে:** RL §1 আর PS §8.2 (facts)।
- **যা দেখা যাচ্ছে:** নতুন কমিট `7068266` ("fix: model") এ DeepSeek এর ডিফল্ট মডেল `deepseek-chat` থেকে বদলে `deepseek-flash` করা হয়েছে, আর Anthropic এর retry ০ করা হয়েছে। কিন্তু লাইভের আচরণ হুবহু "key নেই" অবস্থার মতো: ~৩৫০ms এ default APPROVE আর `facts: {}`। লোকাল `.env` এ `ANTHROPIC_API_KEY`, `DEEPSEEK_API_KEY`, `LLM_PROVIDER` সব খালি। VM এর `.env` আমি দেখতে পারি না। সম্ভাব্য কারণ, যেকোনো একটা:
  1. VM এর `.env` এ key নেই বা ভুল।
  2. `LLM_PROVIDER=deepseek` সেট করা হয়নি, ফলে ডিফল্ট `anthropic` চলছে কিন্তু তার key নেই।
  3. **`deepseek-flash` নামে কোনো মডেল DeepSeek API তে নাও থাকতে পারে।** তখন HTTP 400 আসবে, আর সেটা নিচে চুপচাপ ডিফল্টে পরিণত হবে। আমি এটা যাচাই করতে পারিনি, VM এর লগে দেখুন।
- **Repro:** `python3 2nd_agent_test/replay_night0.py`
- **কীভাবে নির্ণয় করবেন (২ মিনিট):** VM এ গিয়ে `docker compose logs app --tail 50 | grep -iE "compile|DeepSeek HTTP|api_key|provider"` চালান। নতুন কোড এখন DeepSeek এর HTTP status আর body লগ করে (৪০১ মানে ভুল key, ৪০২ মানে ব্যালান্স নেই, ৪০০ বা ৪০৪ মানে মডেলের নাম ভুল)।
- **Fix:** `.env` এ প্রোভাইডার আর key ঠিক করুন, তারপর `docker compose up -d app` চালান (শুধু env বদলালে image rebuild লাগে না)। এরপর `replay_night0.py` চালিয়ে ৭/৭ নিশ্চিত করুন। **রাত ১০টার আগে।**
- **প্রভাব:** ~৪০+ মার্ক। এটা ঠিক না হলে বাকি সব ফিক্সের মূল্য খুব কম।

### [R2-02] [MEDIUM] [Rule engine / Facts]: নতুন কোডের অন্তর্নিহিত সীমাবদ্ধতা
**শিরোনাম:** কম্পাইল ৬ সেকেন্ডের বেশি নিলে ঐ ইভেন্ট আগের বা ডিফল্ট ruleset দিয়ে চলে।

- `engine.py` এ `RULES_BUDGET_S = 6.0`, আর timeout হলে `_fallback_ruleset()` চলে। এটা সঠিক সিদ্ধান্ত: ৮ সেকেন্ডের সীমা রক্ষা পায়, আর আমার টেস্ট `test_rush_right_after_slow_rules_update` এ ৩০টা ইভেন্ট ৮ সেকেন্ডের মধ্যে এসেছে, double-spend হয়নি, আর কম্পাইল শেষ হওয়ার পর নতুন রুল কাজ করেছে।
- কিন্তু ধীর মডেল হলে প্রতিটা RULES_UPDATE এর পরের প্রথম কয়েকটা ইভেন্টের decision আর facts ভুল হবে। **লাইভে LLM কাজ করলে প্রতি রুলে কত সেকেন্ড লাগে, সেটা একবার মেপে নিন।** ৩ সেকেন্ডের বেশি হলে দ্রুত মডেল (Haiku বা DeepSeek non-thinking) ব্যবহার করুন।

### [R2-03] [LOW] [Idempotency]: প্রায় অসম্ভব একটা পাথ
`submit` এর ৭.৬ সেকেন্ডের timeout হলে money ইভেন্টের জন্য fallback আসে (`balance_after: null`, APPROVE)। কিন্তু পাম্প পরে আসল উত্তরটাই `responses` এ রাখে, তাই পরের ডুপ্লিকেট প্রথম উত্তরের সাথে মিলবে না। কম্পাইলের অপেক্ষা এখন ৬ সেকেন্ডে সীমাবদ্ধ, তাই এই পাথে পৌঁছানো প্রায় অসম্ভব। কোনো পদক্ষেপ লাগবে না।

### [R2-04] [LOW] [Validation]: গ্লোবাল exception handler
`main.py` এর `@app.exception_handler(Exception)` যেকোনো অপ্রত্যাশিত crash কে `400 INVALID_FIELD` বানিয়ে দেয়। কোনো বৈধ ইভেন্টে crash হলে উত্তর ভুল হবে, তবে 500 এর চেয়ে ভালো। ঠিক আছে।

### [R2-05] [MEDIUM] [Reliability]: আগের F-07, এখনো আছে
সব state শুধু মেমরিতে থাকে। রিস্টার্ট হলে চলমান সব নাইট হারিয়ে যায় (`UNKNOWN_SESSION`)। ৪৮ ঘণ্টা কোনো রিস্টার্ট করবেন না, আর `restart: unless-stopped` OOM থেকে রক্ষা করবে না। VM এ swap আর মেমরি একবার দেখে নিন।

### [R2-06] [LOW] [Submission]
- `.gitignore` এ `./2nd_agent_test` প্যাটার্নটা কাজ করে না (gitignore `./` বোঝে না)। `git check-ignore` বলছে ignored নয়, আর ফোল্ডারটা কমিটে চলে গেছে (`git ls-files` এ আছে)। লুকাতে চাইলে প্যাটার্নটা হবে `2nd_agent_test/`। তবে ফাইলগুলো এখন রিপোতে রাখলেও ক্ষতি নেই।
- README তে লেখা আছে "Claude API (`claude-opus-5-5`) compiles the English rules"। যদি প্রোডাকশনে DeepSeek চালান, README তে সেটা সঠিকভাবে লিখুন (RB §4.1: AI মডেল আর টুলের ঘোষণা দিতে হবে)।
- ফর্মে কমিট হ্যাশ দিন: `/version` যেটা দেখায়, সেটাই।

### রাউন্ড ১ এর findings: যাচাইয়ের ফল

| ID | বিষয় | স্ট্যাটাস | কীভাবে যাচাই করেছি |
|---|---|---|---|
| F-01 | LLM কম্পাইলার | **এখনো FAIL** | লাইভ রিপ্লে (R2-01) |
| F-02 | in-flight ডুপ্লিকেট → 503, তারপর STALE এর ঝড় | **FIXED** | টেস্ট পাস। `pending` থেকে এখন processing শেষে `del` করা হয় |
| F-03 | ধীর কম্পাইলে 503 | **FIXED** | টেস্ট পাস। ৬ সেকেন্ডের budget আর fallback। rush টেস্টে ৩০টা ইভেন্ট <৮ সেকেন্ড |
| F-04 | পরপর অনেক gap → 503 | **FIXED** | লাইভে ৬টা seq হারানো অবস্থায় ১.৮৩ সেকেন্ডে উত্তর, দেরিতে আসা কপি `STALE_SEQ` |
| F-05 | পরপর দুটো RULES_UPDATE ফেইল | **FIXED** | টেস্ট পাস (`_effective_ruleset` চেইন হয়) |
| F-06 | audit write hot path এ | **FIXED** | `create_task` এ সরানো হয়েছে |
| F-07 | শুধু মেমরিতে state | খোলা (R2-05) | – |
| F-08 | গভীর JSON → 500 | **FIXED** | লাইভে `400 MALFORMED_JSON` |
| F-09 | NaN / Infinity | **FIXED** | লাইভে `400 MALFORMED_JSON` |
| F-10 | README credits | **FIXED** | Postgres, Redis, nginx, certbot যোগ হয়েছে |
| F-11 | LLM কোটা নির্ভরতা | খোলা | – |

### লাইভে আবার যাচাই করা (সব PASS)
- **Rush hour:** ৩০টা একসাথে (উল্টো ক্রমে), ঠিক ১০টা APPROVE, সর্বনিম্ন balance 0, সর্বোচ্চ ০.৭৮ সেকেন্ড।
- **Isolation:** দুটো সেশন একসাথে, লিক নেই।
- **Idempotency:** ডুপ্লিকেট → একই উত্তর। ভিন্ন payload → `409 PAYLOAD_MISMATCH`।
- **Ordering:** gap এর পর ~১.৮ সেকেন্ডে উত্তর। দেরিতে আসা কপি → `409 STALE_SEQ`। 400 পাওয়া ইভেন্ট seq এর পালা নেয় না।
- **MALFORMED_JSON:** array, string, ভাঙা JSON, deep nesting, NaN, Infinity সবই ঠিক। UNKNOWN_SESSION ঠিক।

---

## ৩. Checklist (শুধু যেগুলোর স্ট্যাটাস বদলেছে, বাকিগুলো রাউন্ড ১ এর মতো PASS)

| আইটেম | রাউন্ড ১ | রাউন্ড ২ |
|---|---|---|
| A3 শুধু 200/400/409/422 | FAIL | **PASS** |
| A5 MALFORMED_JSON | PASS* | **PASS** |
| A6 <৮ সেকেন্ড, LLM budget | FAIL | **PASS** (৬ সেকেন্ডের budget + fallback) |
| C3 gap timeout | PASS* | **PASS** |
| C5/C6/C7 in-flight ডুপ্লিকেট | FAIL | **PASS** |
| F9 failed ruleset এর নিয়ম | FAIL | **PASS** (422 এর বদলে ACK, ইচ্ছাকৃত) |
| F10 P-03 কম্পাইল (লাইভ) | FAIL | **এখনো FAIL** |
| F2–F7 phrase → keyword | যাচাই করা যায়নি | **এখনো যাচাই করা যায়নি** (লাইভে LLM নেই) |
| I2 README | PASS* | PASS* (R2-06) |
| I4 টিকে থাকা | ঝুঁকি | ঝুঁকি (R2-05) |

## ৪. AMBIGUOUS (রাউন্ড ১ এর মতোই, এখনো খোলা)
1. একাধিক non-stop রুল মিললে কোড সবচেয়ে কঠোর decision নেয়, ডুপ্লিকেট reason বাদ দেয়, আর আসল reason থাকলে NONE বাদ দেয়। Night_0 এটা নিষ্পত্তি করে না।
2. ডুপ্লিকেট চেনার hash থেকে `received_at` বাদ। নিরাপদ ব্যাখ্যা।
3. পরপর gap এ সব missing seq একসাথে give up করা হয়। ৮ সেকেন্ডের নিয়মে এটাই নিরাপদ।
4. আংশিক কম্পাইল ফেইল হলে ACK দিয়ে আংশিক ruleset চলে।

---

## ৫. Honest score (১০০ এর মধ্যে)

আনুমানিক হিসাব। হিডেন নাইটে কোন ধরনের চেক কতগুলো থাকবে জানা নেই।

| Dimension | মোট | **এখন লাইভে** | LLM ঠিক হলে (আনুমানিক) |
|---|---|---|---|
| Facts & features | 18 | ~১ | ~১৪–১৬ |
| Rule engine | 14 | ~৫ | ~১১–১৩ |
| Concurrency | 12 | ~৮ | ~১১ |
| Out-of-order | 12 | ~১০.৫ | ~১১ |
| Consequences (Taka) | 12 | ~০ | ~৯–১১ |
| Ledger | 10 | ~৭ | ~৯ |
| Idempotency | 9 | ~৮.৫ | ~৮.৫ |
| Validation | 7 | ~৭ | ~৭ |
| Isolation | 6 | ~৫.৫ | ~৬ |
| **মোট** | **100** | **≈ ৫২** | **≈ ৮৫–৯২** |

**এই মুহূর্তের ডিপ্লয় থেকে আমার স্কোর: ~৫২/১০০।** রাউন্ড ১ এ ছিল ~৫০। ইঞ্জিন এখন খুব ভালো অবস্থায় আছে: সব রোবাস্টনেস বাগ ঠিক, কোনো 500 বা 503 নেই। কিন্তু রুল কম্পাইল না হওয়া পর্যন্ত Facts, Rule engine আর Consequences এর ~৪৪ মার্ক প্রায় পুরোটাই হারাচ্ছে। LLM চালু করা গেলে বাকি অনিশ্চয়তা শুধু অনুবাদ কতটা নিখুঁত হয় আর multi-match এর AMBIGUOUS অংশ। তখন ৮৫–৯২ পাওয়া বাস্তবসম্মত।

## ৬. পরের ৫৫ মিনিটে করণীয় (এই ক্রমে)
1. **(১০ মিনিট) R2-01:** VM এ `docker compose logs app | grep -iE "compile|DeepSeek HTTP"` দিয়ে কারণ বের করুন। তারপর `.env` এ সঠিক `LLM_PROVIDER`, key আর বৈধ মডেলের নাম দিন। DeepSeek এর জন্য `DEEPSEEK_MODEL=deepseek-chat` নিরাপদ। এরপর `docker compose up -d app` চালান।
2. **(২ মিনিট)** `python3 2nd_agent_test/replay_night0.py` চালান। ৭/৭ আর seq 6 এ ৪টা facts আসতে হবে। seq 6 এর ms টাও দেখুন, এটাই কম্পাইলের লেটেন্সি।
3. **(৫ মিনিট)** লোকালে key দিয়ে `python scripts/check_compiler.py problem_set/Night_Watch_Night_0.json` চালিয়ে দেখুন কম্পাইল করা JSON RL §1.7 এর সাথে মেলে কিনা।
4. শুধু env বদলালে কমিট লাগবে না। কোড বদলালে ১০টার আগে push আর deploy শেষ করুন। **১০টার পর কিছুই বদলাবেন না।**
5. ফর্মে `/version` এর কমিট হ্যাশ দিন, আর README তে কোন LLM আসলে ব্যবহার হচ্ছে সেটা লিখুন।
