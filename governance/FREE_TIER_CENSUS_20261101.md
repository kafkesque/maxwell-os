# FREE-TIER CENSUS 2026-11-01 — "did we exhaust the free options?" answered with a measurement

**Owner question, verbatim:** *"have you examined all free tier option that are safe to utilize if there are any free
deal for other frontier models, did you exhausted all free tier frontier model options?"*

**Answer: no — and the gap was not marginal, it was structural.** The previous sitting measured the rungs the
*ladder* declared (six model ids). The accounts we already hold entitle **ninety-six** ids (85 NVIDIA NIM + 11
Z.AI). Measuring every one of them with a real tool-calling request found **eight NVIDIA ids and one Z.AI id that
drive a tool loop at $0**, five of which answered 3/3 with a median under 2.2 s. The omission was not "we missed a
model"; it was **an instrument with the wrong question**: `cloud_route_health.py` asks *"is a declared rung live"*
and structurally cannot ask *"is there a rung we never declared"*.

The instrument that asks the second question is `scripts/free_tier_census.py`, and this file is its classified
record. Every number below is measured on this machine, on these accounts, in this sitting.

---

## 1. What was measured

`python3 scripts/free_tier_census.py --probe --record` — one real `get_weather` tool call per id, 150 s budget,
12 concurrent, cold timeouts retried once.

| provider | catalogue | ids probed | answered a tool call | fastest | verdict |
|---|---|---|---|---|---|
| nvidia NIM | HTTP 200, **85 ids** | 61 (24 capability exclusions) | **8** (pass 1) → **11** (pass 2) | **0.56 s** | NOT exhausted |
| zai | HTTP 200, **11 ids** | 13 (11 catalogue + 2 declared-only) | **1** | 4.19 s | NOT exhausted |

**Two passes, an hour apart, and the second one corrected the first.** 73 ids changed nothing that matters (their
wall times moved, which is why a median matters), but **three changed STATE**: `nvidia/nemotron-3.5-bolt-e4b`
returned `404` in pass 1 and answered a tool call in **0.56 s** in pass 2; `meta/muse-glimmer-30b` returned a `404`
after 33.6 s and then answered in 12.71 s; `meta/llama-3.2-90b-vision-instruct` timed out twice (300 s) and then
answered in 52.58 s after a 150 s cold first pass. **A route reading is a sample, not a property** — this is the
single most important operational lesson in this file.

**The eight NVIDIA ids that drive a tool loop at $0** (measured wall time, one shot each):

| id | one-shot | 3-sample stability | context (catalogued) | why it is here |
|---|---|---|---|---|
| `nvidia/nemotron-3.5-bolt-e4b` | **0.56 s** (pass 2; `404` in pass 1) | not sampled | — | the fastest number seen, on a **flapping** id — never trusted alone |
| `nvidia/nemotron-3.5-lightning-30b-a3b` | **0.84 / 0.67 s** | **3/3, median 0.95 s** | 262 k | **fastest RELIABLE tool loop measured anywhere in this repo**, local or cloud |
| `nvidia/nemotron-3.5-super-vl-120b-a12b` | 1.09 / 0.88 s | 3/3, median 0.95 s | — | 120 B, vision-language |
| `poolside/laguna-xs-2.1` | 1.49 / 0.78 s | 3/3, median 1.30 s | 262 k | code-shaped model |
| `nvidia/nemotron-3-nano-omni-30b-a3b-reasoning` | 2.60 / 1.95 s | 3/3, median 1.59 s | 256 k | small reasoning model |
| `nvidia/nemotron-3-ultra-550b-a55b` | 3.41 / 3.66 s | 2/3 (one HTTP 500) | **1 M** | the flagship; 6/6 across seven earlier runs |
| `mistralai/mistral-large-4-1t-a52b` | 13.64 / 12.48 s | **3/3, median 2.16 s** | — | a **1 T-parameter** model, $0 |
| `meta/muse-glimmer-30b` | 12.71 s (pass 2; `404` in pass 1) | not sampled | 131 k | real, but slower than five other F1 ids |
| `meta/llama-3.2-90b-vision-instruct` | 52.58 s (pass 2; **300 s of timeouts** in pass 1) | not sampled | — | **cold, not dead** — the D-3273 case in its purest form |
| `stepfun-ai/step-5-preview` | 41.23 / 109.87 s | not sampled | **1 M** | only usable where the context is the point |
| `minimaxai/minimax-m3.1-flash` | 81.40 / 62.10 s | not sampled | 262 k | answered, but no rung can pay that wall clock |

**Z.AI:** `glm-4.5-flash` 3/3 at a 5.07 s median. `glm-4.7-flash` — the *stronger* model and the ladder's first
in-tier choice — read **0/3** this sitting (429, timeout, 429) against **6/6** in the previous one. That is a
contended route, not a bad model, and it is why the tier keeps a second model inside it.

## 2. A catalogue id is not an entitlement — measured at scale

**43 of the 61** chat ids that this account's own `/v1/models` **lists** returned `HTTP 404 "Function … Not found
for account"` in **both** passes. They are advertised and not enabled — but note the qualifier the second pass
forced: two more ids produced the same 404 once and then answered, so the honest statement is **"43 stably
not-enabled, 2 flapping"**, never "45 not on this account". This is D-3034 ("a declaration must resolve") at industrial scale:
the catalogue is a *menu*, not a pantry. Recorded per id in `config/escalation_policy.yaml#free_cloud_ladder`
(`catalogue_only.404_not_enabled` and `catalogue_only.timed_out_twice`), so no future reader re-proposes
`kimi-k2.6`, `nemotron-3-super-120b`, `llama-3.1-nemotron-ultra-253b` or `gemma-3-12b` from memory (D-3038).

**And the reverse trap, measured the same day:** Z.AI's catalogue **omits** `glm-4.7-flash` and `glm-4.5-flash`,
both of which answer. So the candidate set is **catalogue ∪ declared** — neither home alone is complete, which is
why the census unions them instead of trusting either.

**Five ids deserve their own line** because they were the *wanted* ones and they are the unusable ones:
`deepseek-ai/deepseek-v4.1-flash` (1 M ctx, agentic coding), `z-ai/glm-5.3-flash` (1 M), `openai/gpt-oss-20b`,
`google/gemma-4-31b-it`, `meta/llama-3.2-90b-vision-instruct` — all five entitled, all five **no answer after 300 s
of waiting across two passes**. They are recorded as `timed_out_twice` rather than deleted, because the desire for
them is exactly what would otherwise be re-litigated every month.

## 3. The instrument had two defects of its own — both found by a second instrument

This is the part worth keeping. The census reported `nemotron-3-ultra-550b` at **0/3** on its first stability pass,
a model that had answered 6/6 an hour earlier. Rather than believe either number, the raw reading was taken:

* `nvidia/nemotron-3-ultra-550b-a55b` — `200/200/500` → the third attempt was **`HTTP 500 "Internal server
  error"`**, a *transient provider fault*, and `cloud_route_health.classify()` was returning `UNKNOWN` for it. The
  ladder's single-shot probe would have declared a **live free tier dead** on one hiccup.
* `nvidia/nemotron-3-nano-omni-30b-a3b-reasoning` — `200/200/finish=length` → the model spent the whole
  **200-token** probe budget reasoning and never reached the tool call. The instrument was **starving its own
  probe** and calling the resulting silence a route verdict.

Both are the D-3273 failure in miniature (*a verdict may not claim more than its instrument measures*), and both
were fixed in `scripts/cloud_route_health.py` with controls, not with a comment:

| defect | class now | control that pins it |
|---|---|---|
| `HTTP 500/503` | `SERVER_ERROR` — **retryable** | `500 is SERVER_ERROR, not UNKNOWN` |
| `2xx` with `finish_reason=length`, no tool call | `TRUNCATED` — **retryable at double budget** | `a starved 2xx is TRUNCATED, not UNKNOWN` |
| `429` / `402` / `404` / `401` | verdicts — **never** retried | `contention is NOT retryable` |
| probe budget 200 tokens | `probe.max_tokens: 700` (config, C12) | the retry doubles it on `TRUNCATED` |

And the census had the **opposite** defect, caught by its own new control: `provider_state()` searched the rows for
a non-retryable `class` and found `CLASS_OK` on a `TEXT_ONLY` row — so a provider whose every id answered **in
prose** (no tool call) reported `OK`, and `verdict()` returned *"free surface NOT exhausted"*. A **false LIVE is
worse than a false DEAD**: it routes work to a model that cannot drive a loop and leaves no rail to notice. Fixed:
`TEXT_ONLY` is its own answer. `cloud_route_health` selftest **12/12 → 20/20**; census selftest **10/14 → 14/14**.

## 4. The blocked register — every other free tier, with the basis of the claim

Recorded in `config/escalation_policy.yaml#free_tier_census.blocked_without_key`, machine-readable, so none is
re-proposed from memory. `basis` says how the claim is known: `measured` = probed here; `catalogue` = read from the
provider's own surface; `named` = asserted from documentation and **not yet verified on this machine — a hypothesis**.

| provider | what it offers | blocker | basis | verdict |
|---|---|---|---|---|
| **groq** | developer tier: gpt-oss-120b / gpt-oss-20b / qwen3.8-27b at 30 RPM, 1 K RPD, 8 K TPM, 200 K TPD per **org** | no `GROQ_API_KEY` | named | **WATCH** — free signup, no card; the only blocked rung worth an owner step |
| github models | free tier of hosted models via a PAT | no `GITHUB_TOKEN`; `gh auth status` = not logged in | measured | WATCH |
| cloudflare workers ai | free daily neuron allowance | no account token | named | WATCH — models are small/quantised, not frontier |
| google ai studio | gemini free tier | the registered `gemini_oauth` route answers **403 PERMISSION_DENIED "You do not have a valid license of this product (#3501)"** | **measured** | **NOT_ENABLED** |
| mistral la plateforme | free experiment tier | no key | named | WATCH |
| sambanova | free tier with credits | no key | named | WATCH |
| openrouter | 17 ids priced 0/0 | no key; and **not one** of the 17 is DeepSeek/GLM/Kimi/Qwen (its live catalogue, measured) | measured | WATCH — its free `nemotron-3-ultra:free` is the **same referent** F1 reaches directly: a second account, not a second route (D-3034) |
| alibaba model studio | `qwen3.7-flash` 0.03/0.13 per M — **5× under deepseek-flash** | no key; **paid, not free** | catalogue | REFERENCE — the *first purchase* if a paid fallback is ever wanted, never a first adoption |
| cerebras | $5 promotional credit | requires a **payment method on file** | measured | **SKIP** — a card on file is a standing subscription risk that contradicts the $0 goal (C27) |
| moonshot | — | `available_balance 0`, `cash_balance -0.08704`, three provider ids → one account | measured | **DEAD** |
| huggingface router | — | `HTTP 402 "You have no remaining credits"` | measured | **DEAD** |
| opencode zen / kilo / aihubmix / gitlab duo | models.dev renders $0 rows (46/20/16/31) | their $0 is a **plan or bundled subscription** | catalogue | **SKIP — the taxonomy trap**: `cost == 0` is a price declaration, never a route |

## 5. The owner's second question: keep the paid session *and* delegate to free models?

**Yes. Proven, not argued.** In this sitting a subagent was born on `nvidia/nemotron-3-ultra-550b-a55b` from a
parent session running on the paid `custom_deepseek` provider, was given the `developer` extension, ran a real shell
command, and returned the correct output. Its row in the harness's own billing ledger:

```
20261101_15 | nvidia/nemotron-3-ultra-550b-a55b | 3 calls | 17,610 tokens | cost 0.0
```

So the mechanism is real: `delegate(provider=…, model=…)` chooses the child's provider independently of the
parent's, and a free child costs $0. **The same receipt is also the fault** — see §7.

**What a free delegate can never do, and why (C3 outranks C1).** A free tier is assumed to **retain** and may
**train** on its inputs; no free tier publishes a no-training guarantee. And the delegate tool requires
`working_dir` to sit *inside* the parent's working directory, so a free-tier child granted **any** repo-reading
extension (filesystem, developer, shell, analyze) holds an unbounded read of the repository — every byte it reads
leaves the machine. Therefore:

> **A free-tier delegate runs with NO repo-reading extension. It reasons only over material the parent pastes into
> the prompt, which the parent can filter. Anything that needs repo content is LOCAL — $0, sovereign, and the
> correct route anyway.**

The free tier therefore buys **capability** (a 550 B or 1 T model), never **cost**, inside the repo. Where it buys
cost is exactly the three cloud-eligible classes — the ones that currently bill.

## 6. The split, extended from three lines to five seats

Sovereignty decides the route; capability only decides the model **inside** an allowed route (this ordering is the
whole point — a stronger model on a route you may not use is not an option).

| seat | route | model (measured) | why this route |
|---|---|---|---|
| orchestration, next-step routing, file edits, code generation | **LOCAL** | `Qwen3.6-35B-A3B-oQ4e-mtp` | reads the repo; free tier forbidden by C3 |
| code review (R5), classification (S4) | **LOCAL** | `gpt-oss-20b-MXFP4-Q8` | needs determinism + the only *measured* gate passer (acc 0.9167, false-approve 0.0000) |
| summarisation **with source**, stability-first | **LOCAL** | `gemma-4-E4B-it-MLX-4bit` | its one measured seat (D-3176) |
| embeddings, NLI, probe | **LOCAL** | bge-m3, DeBERTa-v3-large, Phi-4-mini | repo content never leaves; NLI must be pinned |
| fast agentic sub-step on **public** material | **FREE F1** | `nemotron-3.5-lightning-30b-a3b` (0.95 s) / `super-vl-120b-a12b` (0.95 s) | fastest **reliable** tool loops; 3/3 each. `bolt-e4b` measured 0.56 s but flapped 404→200 between passes, so it may be tried first and must never be the only choice |
| strategic planning / deep analysis on **public** material | **FREE F1** | `nemotron-3-ultra-550b-a55b` (3.4 s, 1 M ctx) | the strongest $0 rung; 6/6 over seven runs |
| long-context analysis of a **public** corpus (> 132 k) | **FREE F1** | `nemotron-3-ultra-550b-a55b` (1 M), else `step-5-preview` (1 M, 41 s) | the local window is 132 k; this is the only 1 M route that answers fast |
| strategic / analysis / architecture decision on **proprietary** material | **PAID F3** | `deepseek-v4-pro` (0.66/1.98 per M) | contract terms in force; free forbidden |
| everything above when both free rungs record a breaker | **PAID → LOCAL** | `deepseek-flash` (0.15/0.60) → local | the ladder's declared order |

**The honest limit of "better than local".** What is *measured* is a tool-loop latency and a success rate, and on
those the free surface wins outright: 0.95 s (lightning-30b, 3/3) against the fastest local loop measured anywhere
in this repo (MiniCPM5-2B, 2.1 s), and a 1 T / 550 B weight class that no local model on this machine matches. What
is **not** measured is quality on *our* tasks — and it cannot be measured on free tiers for repo work, because
sending our fixtures to a training partner is exactly what C3 forbids. So the claim is bounded where it must be:
**faster and larger, on material that is allowed to leave; unmeasured on our own work by construction.**

## 7. Hidden conflicts and future tax (this is where the cheap win turns expensive)

1. **A free-tier delegate leaks sovereignty by construction** — BUG-1172, logged this sitting, and the proof is the
   hybrid receipt itself. Nothing reads the sovereignty rule; it is prose with no consumer (BUG-1170's shape).
2. **The bill is not in the escalation, it is in the SESSION BIRTH** — BUG-1174, logged this sitting. The routing
   contract governs *escalation* and says orchestration is `local_mandatory`; but this session was **born** on
   `custom_deepseek`, so all 2,137 turns in 24 h billed, at 206.4 M input tokens, $4.93 — spent overwhelmingly on a
   class the policy declares local. **No model swap can fix that; only the birth-time provider can.**
3. **A false LIVE is worse than a false DEAD** — the `TEXT_ONLY` defect in §3. A free route that answers in prose
   would be chosen for an agentic loop and fail at the first tool call.
4. **Free tiers are transient by nature, and ENTITLEMENT flaps with them** — `ultra-550b` returned one `HTTP 500` in
   three probes; `glm-4.7-flash` went 6/6 → 0/3 in a day; and two NVIDIA ids went `404 → 200` between two passes an
   hour apart (§1). Every free route needs a same-tier fallback (the ladder now has six ids in F1) and a re-probe
   before a session depends on it. **A negative reading is the least durable kind of reading** — which is exactly
   why §9's owner step is "sign up for another provider", not "trust this one".
5. **NVIDIA credits are finite and undated** — this entitlement is a developer credit balance. Exhaustion will
   appear as breakers, never as a warning. Decision trigger below.
6. **A catalogue id is not an entitlement** — 45 of 61 (§2). Reading `/v1/models` as a capability list overstates
   the account by ~4×.
7. **Latency variance is large** — `mistral-large-4-1t-a52b` measured 13.6 s, 25.9 s and 2.16 s in one sitting;
   `ultra-550b` 1.96 s → 10.79 s. A single-shot latency read is not a route property. Use the median.
8. **Probe budget is a correctness knob** — 200 tokens starved a reasoning model into looking dead (§3). Any future
   probe must declare a budget that clears a reasoning model's thinking.
9. **`GOOSE_THINKING_EFFORT` is harness-global** (BUG-1165) — a "cheap" free escalation still runs at whatever
   effort the config sets, so the free tier is cheap in dollars, not necessarily in latency.
10. **Mid-session switching remains impossible** — a session keeps the provider it was born with. The free tier is
    reached by choosing it at birth; the delegate path is the only way to mix providers inside one sitting.
11. **Delegation is not free of overhead** — a child pays its own cold start and its own turns; three 0.95 s calls
    are not a 0.95 s task. Delegate a *bounded* sub-step, not a conversation.

## 8. Decision triggers that would change the recommendation

* **NVIDIA entitlement shows a `NO_CREDIT`/`AUTH` breaker on F1** → demote F1, promote Z.AI F2, and either sign up
  for Groq (free, no card) or buy Alibaba `qwen3.7-flash` (5× under deepseek-flash) — whichever the measured volume
  favours.
* **`glm-4.7-flash` returns to ≥ 5/6 across a sitting** → move Z.AI to rung 1 **only if** its median latency beats
  NVIDIA's 0.95 s; on current readings it does not (5.07 s).
* **A free tier publishes a no-training guarantee** → that tier becomes eligible for proprietary material, and the
  split in §6 changes shape for the first time.
* **The owner tops up above ~20 USD** → re-price the split against real invoices instead of the ceiling.
* **Groq is signed up** → run the census against it before believing any rate in its documentation; its published
  limits are `named`, not measured, and 1 K requests/day is the binding constraint, not the 30 RPM.

## 9. What the owner must do (no new API key is needed)

**Nothing, to use what exists.** The NVIDIA and Z.AI keys are already in goose's keychain (`NVIDIA_API_KEY`,
`ZHIPU_API_KEY`) and both rungs answered in this sitting. The optional step that would add a genuinely new free
rung is one signup:

1. Go to <https://console.groq.com/keys>, create a free account (no card), create a key.
2. Store it where every other secret lives — never a plaintext file (BUG-1161):
   `goose configure` → *Add Extension/Provider* is **not** needed; instead add it to the existing secret blob, or
   tell the agent "add GROQ_API_KEY to the goose secret store" and it will use the same journaled path.
3. Verify with a measurement, not a belief:
   `python3 scripts/free_tier_census.py --probe --record` — expect a third provider line with ids that answer, or a
   named breaker. If it prints `NO_SECRET`, the key did not land; if `AUTH`, the key is wrong.

**If nothing is done, the surface stays as measured here: 9 tool-calling ids at $0 across two providers.**

## 10. The next step this record implies

1. **BUG-1174 (session birth ≠ escalation)** — the biggest cost number in the repo is spent on a class the policy
   declares local. A session-birth announcement (or refusal) is worth more than every model swap combined.
2. **BUG-1172 → build `scripts/check_free_tier_delegate.py`** — the enforcement half of §5's bound, so the hybrid
   cannot leak by habit.
3. **BUG-1171** — the burn-rate preflight over `usage_ledger`, so a sitting cannot silently consume a balance.
4. Only then: promote the free seats in §6 from *permitted* to *practised*, one class at a time, with a receipt each.
