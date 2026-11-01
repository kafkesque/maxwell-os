# FREE-TIER FINAL RECOMMENDATION + QUOTA MATRIX — 2026-11-01

**Owner question, verbatim:** *"are there any free tier weekly, daily, monthly quota, how much I can use? only use
free models from here. after you evaluated those as well finalize your final model recommendations, also factor in
if there are daily, weekly, monthly free quota so we can strategically assign roles, tasks with secondary,
tertiary cloud fallback and local llm fallback."*

**Status:** five accounts measured on this machine today. One new instrument defect found and fixed (BUG-1175).
Every number below carries the reading that produced it; anything claimed from a vendor page and not measured
here is labelled `named`. Authority: D-3109 (recommendation cites its reading), D-3273 (a verdict may not claim
more than its instrument measures), D-3034 (a declaration must resolve), D-3038 (what we reject we register),
C3 (sovereignty outranks cost).

---

## 1. THE ONE-LINE ANSWER

**Yes — you now have three independent $0 tool-calling routes, all live at the same moment, and Groq is the
fastest tool-calling route measured anywhere on this machine at 0.16 s.** The paid route is **not needed** for
anything that is allowed to leave the machine, and after the owner's $9.75 top-up it holds **10.05 USD** for the
things that are not. Quotas are **daily-and-resetting on Groq**, **credit-limited on NVIDIA**, **contention-
limited on Z.AI**, **50-requests-a-day on OpenRouter**, and **a one-time 90-day trial bucket on Alibaba** (which is
still locked behind one console step). **No free tier offers a weekly or monthly allowance** — that absence is
declared, not assumed.

Two facts that must not be softened:

1. **A free tier is not sovereign.** None of them publishes a no-training guarantee for free traffic. Free tiers
   may carry ONLY non-proprietary material. Repo content, owner data, secrets and working-context dumps stay
   LOCAL (cost 0) or PAID (contract terms). **C3 outranks C1: sovereignty is not tradeable for a $0 invoice.**
2. **"Free beats local" is measured ONLY on tool-loop latency and success rate.** Quality on *our own* work is
   **unmeasurable on a free tier by construction** — sending our fixtures there is exactly what C3 forbids. The
   claim is bounded: *faster and larger, on material that is allowed to leave; unmeasured on our own work.*

---

## 2. THE QUOTA MATRIX — the direct answer

`measured` = read on this machine today. `named` = the provider publishes it; **not** verified here.

| provider | per-minute | **per-day** | per-week | per-month | binding constraint | basis |
|---|---|---|---|---|---|---|
| **Groq** | 30 req, **8,000 tok** | **1,000 req + 200,000 tok PER MODEL** | **none** | **none** | **8,000 TPM** — a 30 K-token context cannot be sent | `measured` (headers **and** vendor table agree) |
| **NVIDIA NIM** | not published | not published | none | none | **free developer credits**, finite and undated | `measured` entitlement (85 ids / 11 tool-OK) |
| **Z.AI** | none published | none published | none | none | **contention** (2/6 answered; 4 × 429 code 1305) | `measured` |
| **OpenRouter** | 20 req | **50 req** (while lifetime credits < $10) | none | none | upstream contention + a small request cap | `named` |
| **Alibaba** | — | — | — | **1,000,000 tok per MODEL, 90 days, ONE-TIME** | **account not activated** → 403 on all 16 ids | `measured` blocker / `named` quota |

**Groq's aggregate, which is the number a schedule is actually built on.** Limits are **per model, per
organisation**, so the three usable chat ids give, before the tier is exhausted:
**3,000 requests/day and 600,000 tokens/day**, resetting daily. That is the deepest free budget on offer, and
it is the only one whose ceiling was confirmed **twice, independently** (live headers: `x-ratelimit-limit-requests:
1000`, `x-ratelimit-limit-tokens: 8000`, remaining `997/1000`, `7919/8000`; and the vendor's own table).

**Alibaba is a TRIAL, not a free tier — and the distinction is worth money.** 1,000,000 tokens **per model**,
**independent per model**, valid **90 days from activation**, **one-time**, and **unused quota is VOIDED at
expiry**. It does not renew weekly or monthly. Up to 16 chat models × 1 M = ~16 M tokens over 90 days — the
largest single free bucket available here — **but only after activation, and only with "Free Quota Only" enabled
first**, or exhaustion silently becomes pay-as-you-go billing.

---

## 3. WHAT WAS MEASURED TODAY (every account, with its reading)

| provider | catalogue | what answered | fastest | cost | verdict |
|---|---|---|---|---|---|
| **Groq** (new key) | 200, **11 ids** | **3 chat ids, 3/3 each** | **0.16 s** (`gpt-oss-20b`) | $0 | **ADOPT — ladder rung F0** |
| **NVIDIA NIM** | 200, **85 entitled** | **12 tool-OK** of 61 probed (11 → 12 across three passes; the ids that move are the flappy ones) | 0.70 s (0.80 s reliable) | $0 | **ADOPT — ladder rung F1** |
| **Z.AI** (GLM) | 200, 11 named | 1 (`glm-4.5-flash`) | 4.57 s | $0 | **ADOPT — ladder rung F2** |
| **OpenRouter** (new key) | 200, **416 ids / 14 `:free`** | **7 of 14** | 0.63 s | **$0 — `cost:0`, `upstream_inference_cost:0`** | **WATCH — no unique capability** |
| **Alibaba** (new key) | 200, **114 ids** | **0 — 403 on all 16 probed** | — | n/a | **OWNER-OWED — account not activated** |

**The three Groq ids, three samples each (a rate, not a sample):**
`openai/gpt-oss-20b` **0.16 s** · `qwen/qwen3.8-27b` **0.24 s** · `openai/gpt-oss-120b` **0.53 s** — all 3/3 with a
valid `get_weather` tool call. For scale, against the local baselines already in the record:

| what | time | note |
|---|---|---|
| **Groq `gpt-oss-20b`** | **0.16 s** | free, cloud, 3/3 |
| Groq `gpt-oss-120b` | 0.53 s | free, cloud, 3/3 — 120 B weights at $0 |
| NVIDIA `lightning-30b` | 0.80 s | free, cloud, 3/3 |
| **MiniCPM5-2B** | **2.1 s** | **the fastest LOCAL loop in the repo** |
| NVIDIA `nemotron-3-ultra-550b` | 7.57 s | free, cloud, 1 M ctx |
| Ornith-1.5-9B | 11.5 s | local |
| Qwen3-Coder-30B (3-call loop) | 79.9 s | local, generator |

**So: the free cloud tier is 13× faster than the fastest local loop, and 47× faster than the local generator.**
That is what is measured. What is **not** measured — and cannot be — is whether it is *better* on our work.

---

## 4. THE SOVEREIGNTY WALL (this does not move)

| material | allowed route | why |
|---|---|---|
| repo content, code, config, registers | **LOCAL only** | proprietary; a free tier may train on it |
| owner data, secrets, keychain material | **LOCAL only** | never leaves the machine, at any price |
| a full working-context dump | **LOCAL only** | a dump *is* the repo |
| public docs, market research, technique comparison, a generic second opinion | **FREE is correct** | no proprietary content; cost 0 |
| the three cloud-eligible classes, proprietary material | **PAID (10.05 USD available)** | contract terms in force |

**A free-tier delegate must run with `extensions: []`** and reason only over what the parent pastes
(BUG-1172: a delegate's capability and its data boundary are the same knob, so a repo-reading extension on a $0
provider is an unbounded export — already proven once, accidentally, by reading `config/escalation_policy.yaml`
and sending it to NVIDIA).

---

## 5. THE FINAL ROLE ASSIGNMENT — primary → secondary → tertiary → local → paid

Sovereignty decides the **route**; capability decides the **model inside an allowed route**. This is declared
machine-readably in `config/escalation_policy.yaml#role_assignment` so it is not re-litigated in prose.

### Route A — PROPRIETARY material: no cloud hop at all

| role | primary | fallback | paid? |
|---|---|---|---|
| **session host** (orchestration, routing, file edits, codegen, planning) | **LOCAL `Qwen3.6-35B-A3B-oQ4e-mtp`** | LOCAL (there is no cloud hop: the context *is* the repo) | only for the 3 cloud-eligible classes |
| **R5 review** (generator ≠ verifier, over repo code) | **LOCAL `gpt-oss-20b-MXFP4-Q8`** — the ONLY measured gate passer (acc 0.9167, false-approve 0.0000) | **NONE.** gemma-4-E4B was measured and REFUSED (false-approve 0.1250). A cloud reviewer cannot see the repo without exporting it — a breach, not a swap. | no |
| **S4 discipline / domain classification** | **LOCAL `gpt-oss-20b-MXFP4-Q8`** | — | no |
| **single-shot code generation** | **LOCAL `Qwen3-Coder-30B-A3B`** (34.5 tok/s decode) | — | deepseek only for a cloud-eligible class |
| **probes, censuses, ladders, gate verdicts** | **LOCAL ONLY** | — | no |

*(The last row is a rule, not a preference: an instrument that is itself delegated cannot be trusted to report on
the route it used, and every rail must cost $0 to run or the rails would ration themselves. BUG-1173 and
BUG-1175 are both that rule violated.)*

### Route B — PUBLIC material: the free ladder, four hops deep

| role | primary | secondary | tertiary | local fallback | paid |
|---|---|---|---|---|---|
| **fast agentic sub-step** (one bounded hop: draft, extract, normalise, re-rank) | **Groq `gpt-oss-20b` 0.16 s** | Groq `qwen3.8-27b` 0.24 s → Groq `gpt-oss-120b` 0.53 s (**a separate daily bucket each — 3× the headroom before the tier is exhausted**) | NVIDIA `lightning-30b` 0.80 s (262 K ctx, no measured daily cap) | `MiniCPM5-2B` 2.1 s | not needed |
| **deep analysis** (strategic reasoning over public material) | **NVIDIA `nemotron-3-ultra-550b-a55b` 7.57 s, 1 M ctx** | Groq `gpt-oss-120b` 0.53 s **when the material fits 8 K TPM** | Z.AI `glm-4.5-flash` 4.57 s | LOCAL `Qwen3.6-35B` (cost 0) | for proprietary material: PAID |
| **long context > 132 K** (one analysis over a big public corpus) | **NVIDIA `ultra-550b` 1 M ctx** | `stepfun step-5-preview` 1 M ctx (41–110 s — only where context *is* the point) | OpenRouter `nemotron-3-ultra:free` — **the same referent (D-3034)** and only 1 of 2 asks carried a tool call | **NONE — no local model here carries 1 M context**, which is exactly why this seat may only carry public material | — |
| **summarisation WITH source** (text already in the prompt) | **Groq `gpt-oss-20b` 0.16 s** | NVIDIA `lightning-30b` 0.80 s | OpenRouter `north-mini-code:free` 1.11 s | LOCAL `gemma-4-E4B-it-MLX-4bit` — its ONE valid seat (D-3176): with source, never open-ended | — |

### The escalation rule (unchanged, and it is what makes the chain safe)

Try down the free ladder in order; step **over** a rung only when it records a **named breaker** in the same run;
reach PAID only when every free rung has recorded one. A free tier that answers is used; a free tier that refuses
is stepped past **and recorded**, so the next reader inherits the measurement instead of the brand.

---

## 6. THE INSTRUMENT DEFECT THIS SITTING FOUND (BUG-1175) — why "Groq is dead" was false

The first probe reported `AUTH 403` for **all four** Groq ids in 0.09 s. Read at face value: the key is wrong.
**It was not.** The same request with ONLY a `User-Agent` added returned 200 and the full catalogue; with one,
three ids answered a valid tool call in 0.16 s.

Groq's edge answers **403 `error code: 1010`** to a request with no User-Agent. Our probe sent none, so it
measured its own request and reported the result as a verdict about the **route**. This is the **third**
instance of D-3273 in three subsystems in three days (a `/v1/models` catalogue read as a load bit; a tensor-NAME
bijection read as a conversion failure; a record COUNT read as data loss). The signature is identical: the proxy
was measured correctly and the verdict claimed more than the proxy can carry.

**It was the expensive kind of wrong.** `AUTH` is a *verdict class*: never retried, always stepped over. Every
future run would have confirmed it, and the census built specifically to answer *"did we exhaust the free
tiers?"* would have answered **"yes"** with a confident, reproducible, entirely false reading.

**Fixed at the cause, config-first:** `probe.user_agent` declared in `config/escalation_policy.yaml` for both
instruments; `headers_for()` extracted as a **pure** function so "we send the declared UA" is provable offline;
`user_agent` is a **required** parameter with no default (D-2644); a blank UA is refused **before any network
call**. Controls **20/20 → 23/23** and **16/16**; R5 **APPROVE** `b92582099b0b4780` and `46ed49fa2a044abb`.

**The general rule it adds:** *a probe is a request, and a request has an identity.* **A uniform refusal across
every id, in under 100 ms, is the signature of a rejection of US rather than of the route** — check our own
headers before believing a provider is dead.

**And the fix was INCOMPLETE the first time — the census caught it.** The first patch threaded the UA into the
**probe** request only. The census has a **second** request site, `fetch_catalogue()`, which sent only
`Authorization`; the very next run printed `groq catalogue http=403 ids=0` — **and still exited 0 with a correct
verdict**, because the ladder's declared ids were unioned in and all three answered. Nothing looked wrong, while
the instrument's *central question* ("is there an id we never declared") was silently disabled. **A green exit
code actively hid the degradation.** `fetch_catalogue()` now builds its headers with the same `headers_for()`, so
there is ONE header home; verified `groq catalogue http=200 ids=11`. R5 re-APPROVE `6a1d87949be18c2a`.

> **The rule that would have caught it:** after fixing a request-shaping defect, **grep every request site**. A
> fix that makes the observed failure pass has not fixed the class — it has moved the failure to the site that is
> not being watched.

**Same run, one more confirmation that a reading is a sample:** `nemotron-3.5-bolt-e4b` (404 → TOOL_OK → **0.55 s**
across three passes) and `stepfun step-5-preview` (41.23 s / 109.87 s earlier → **1.34 s**).

---

## 7. WHAT IS **NOT** USABLE, AND WHY (so none is re-proposed from memory, D-3038)

| provider | reading | verdict | reason it is not in the ladder |
|---|---|---|---|
| **Alibaba Model Studio** | 403 `Model.AccessDenied` / `AccessDenied.Unpurchased` on **all 16 ids**, with and without UA, Singapore endpoint; Beijing returns 401 `invalid_api_key` (key is validly international) | **OWNER-OWED** | the key is real and the catalogue reads, but the account **has not activated Model Studio**. One console step — and it is the **largest** free bucket here (16 M tokens/90 days) |
| **OpenRouter** | 14 `:free` ids: **7 answered**, **4 upstream-429/503 on the first ask**, 2 × 403 "only available on agentic harnesses", 1 × 404 no tool endpoint. `cost: 0` confirmed | **WATCH** | **no unique capability**: every frontier id it serves free is a second account for a model F0/F1 already reach, its free pool is upstream-contended **by construction**, and 50 requests/day is spent in tens of asks. A tertiary hop, never a rung, never a session host |
| Gemini / `gemini_oauth` | 403 `PERMISSION_DENIED` "not a valid license (#3501)" | **NOT_ENABLED** | measured, no fix available |
| Moonshot / Kimi | `available_balance 0`, `cash_balance −0.08704`; three provider ids → one account | **DEAD** | exhausted and negative (D-3034) |
| HuggingFace router | HTTP 402, no credits | **DEAD** | — |
| Cerebras | promo credit **requires a card on file** | **SKIP** | contradicts $0 and is a standing subscription risk (C27) |
| GitHub Models, Cloudflare Workers AI, Mistral, SambaNova | no token / models small | **WATCH** | unkeyed; none beats a route already held |
| OpenCode / Kilo / AIHubMix / GitLab Duo | `cost == 0` because **the plan costs money** | **SKIP** | the taxonomy trap: a price declaration is never a route |

---

## 8. HIDDEN CONFLICTS / FUTURE TAX (named, not silenced)

1. **BUG-1172 (HIGH, OPEN) — a free-tier delegate leaks sovereignty by construction.** `extensions: []` is a
   **hand rule** until `scripts/check_free_tier_delegate.py` exists. Every free delegation today is an
   unrecorded export surface.
2. **BUG-1174 (HIGH, OPEN) — the routing contract governs ESCALATION, never SESSION BIRTH.** *This sitting is the
   live receipt:* a session born 2026-10-29 on `custom_deepseek` has billed **5,613 calls / 472.7 M input tokens /
   $21.39** across four days, and still bills now (`deepseek-flash`, 98 calls, $0.114 in the last 90 minutes).
   No model swap fixes it. Only the birth-time provider can.
3. **Groq's 8 K TPM is a CAPABILITY wall, not a quota wall.** A prompt over it must go to NVIDIA — **never be
   trimmed to fit**, because a silently truncated prompt is a wrong answer presented as a right one.
4. **NVIDIA's credits are finite and undated.** The tier must be **RUN**, never assumed; its exhaustion will
   appear as a breaker, not a warning.
5. **OpenRouter free ids are upstream-contended by construction** — 4 of 14 refused on the *first* ask. A route
   reading is a sample, not a property.
6. **A traffic light cannot distinguish "no allowance" from "contended".** Both are 429 on some providers; only
   the body code (Z.AI 1113 = wallet vs 1305 = busy) or the header tells them apart.
7. **Alibaba expiry is a silent loss.** Unused quota is **voided** at 90 days and the countdown does not pause.
8. **Mid-session switching is impossible.** goose keeps the provider a session was BORN with; `enabled: false` in
   config does **not** block `--provider`. Reliable switching = choose the tier, start a **NEW** session, let the
   instrument prove it answers.
9. **Delegation overhead means three 0.95 s calls are not a 0.95 s task.** A free delegate is a bounded
   sub-step, never a conversation (measured: 16,091 tokens for one 60-word answer).
10. **`GOOSE_THINKING_EFFORT` is harness-global** (BUG-1165): a "cheap" free escalation still runs at whatever
    effort the config sets.
11. **The free tier buys CAPABILITY, never COST, inside the repo.** It is a 550 B / 1 T model for $0 — not a way
    to make repo work free. Where it buys cost is exactly the three cloud-eligible classes.

---

## 9. DECISION TRIGGERS — when this ranking must be re-examined (D-3260/D-3262)

| trigger | action |
|---|---|
| Groq returns 429 on all three ids | step to NVIDIA; do **not** demote the tier — the cap resets daily |
| NVIDIA returns `NO_CREDIT` / `AUTH` | promote Groq to sole rung 1; record the exhaustion date |
| a free tier publishes a **no-training guarantee** | that tier becomes eligible for proprietary material — **the split changes shape for the first time** |
| Alibaba is activated | run `free_tier_census` unchanged over its 114 ids; it may become the **largest** public-material rung |
| the balance is topped up above ~20 USD | re-price Route A against real invoices |
| any provider refuses every id in <100 ms | **suspect our own request first** (BUG-1175) |

---

## 10. OWNER ACTIONS — numbered, copy-pasteable (D-3100)

### ① Stop the bleed — start the next sitting on a $0 or sovereign route
**Why:** this conversation is the old session `20261029_1` on `deepseek-flash` and keeps billing. A new session
`20261101_17` was created at 15:26:55 but has **0 turns**, so the switch never took effect here.

```bash
cd "/Users/barn/Library/CloudStorage/Dropbox/claude projects/maxwell os 2.0"
python3 scripts/cloud_route_health.py --probe          # expect: VERDICT free tier LIVE (F0_groq_free)
goose session --provider maxwell_omlx --model Qwen3.6-35B-A3B-oQ4e-mtp
```
- **Expected banner:** `● new session · maxwell_omlx …`
- **If it names `custom_deepseek`,** the flag did not take — exit and re-run; that session bills.
- **Do not** resume an old session id: a resumed session keeps its birth provider (BUG-1174).
- A **free** session host is **not** available: Groq's 8 K TPM cannot hold a working context, and a free tier may
  not see the repo. Free tiers are **delegates**, not hosts.

### ② Unlock the largest free bucket — activate Alibaba Model Studio (free, ~2 minutes)
**Why:** the key you supplied is valid but the account is not activated, so all 114 models return 403.
1. Open <https://account.alibabacloud.com/intl/supply_userinfo/index.htm#/basic/security/mobile> and complete
   your account information.
2. Open <https://modelstudio.console.alibabacloud.com/ap-southeast-1>, accept the service agreement.
3. **Before first use:** enable **"Free Quota Only"** in the console (this is what guarantees $0 — without it,
   exhaustion silently becomes pay-as-you-go billing).
4. Wait **up to 2 hours** for the quota to take effect.
5. Verify: `python3 scripts/free_tier_census.py --probe --record`
   - **Expected:** `alibaba ... ids=114` with a non-zero `tool_ok`.
   - **If all 403 again:** the activation did not land — the quota has not been granted yet; wait and re-run.
   - **If `401 invalid_api_key`:** the key was replaced — ask me to re-store it.

### ③ Optional — nothing else is required
No purchase, no card, no new signup. The three free routes are already keyed and proven.

---

## 11. THE NEXT STEP THE RECORD IMPLIES

**BUG-1174 — the session-birth preflight** (provider + `cost_usd_per_m` + binding spendable + the class the
sitting expects). It is the highest-leverage item left, because it is the only thing that stops a paid-born
session from silently becoming the default: $21.39 over four days is not a model choice, it is a **birth**
choice. Then BUG-1172's `check_free_tier_delegate.py` (the sovereignty preflight) and BUG-1171's burn-rate
preflight.
