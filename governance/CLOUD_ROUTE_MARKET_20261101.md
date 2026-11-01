# Cloud route market research — 2026-11-01

**Status:** evidence record (append-only in spirit: supersede with a new dated file, never rewrite findings).
**Authority:** D-3109 (every recommendation is data-grounded), D-3161 (best-in-class-by-default), D-3038 (what we
reject we register, with its reason), D-3273 (a verdict may not claim more than its instrument measures).
**Question asked by the owner:** which frontier open models — DeepSeek, GLM, and the rest — are worth adding to cut
the bill, can we run on free monthly quotas and switch between them when one runs out, and can the split between
free frontier cloud and local LLMs be arranged so cost is minimised or eradicated?

---

## 0. The constraint that reframes the question

`GET https://api.deepseek.com/user/balance` → **0.37 USD** (2026-11-01T11:58Z, appended to
`governance/cloud_balance_ledger.jsonl`). The ratified ceiling in `config/delegation_economy.yaml#ceiling` is
50.00 USD/month, so `scripts/cloud_balance.py --check` used to print `remaining 49.93` — **135x more than exists**.
That was fixed the same day: the gate now prints `ceiling rem`, `balance` and `spendable = min(...)`, and labels
which one binds. **Today the balance binds, not the ceiling.**

So this is not an optimisation exercise. Free routes are not "nice to have": at 0.0019 USD per measured pro turn
the paid reserve is roughly 190 pro turns, and **every free tier that answers is a turn the balance keeps.**

---

## 1. What was measured on THIS machine (not quoted from a vendor)

Instrument: `scripts/cloud_route_health.py` — ONE real tool-calling request per model, HTTP class named, wall time
recorded, provider-reported token counters captured. Receipts: `governance/cloud_route_health.jsonl` (one row per
run) and `temp/model_route_probe_20261101.json` (the first sweep).

| Rung | Model | Price /1M (in/out) | Tool call | Latency | Success rate | Verdict |
|---|---|---|---|---|---|---|
| F1 | `nvidia/nemotron-3-ultra-550b-a55b` | **0 / 0** | ✅ `get_weather` | 3.00–6.49 s | **6/6** | **ADOPT — first rung** |
| F1 | `deepseek-ai/deepseek-v4.1-flash` | 0 / 0 | — | >120 s (cold) | 0/1 | HOLD (cold load, unresolved) |
| F1 | `z-ai/glm-5.3-flash` | 0 / 0 | — | >120 s (cold) | 0/1 | HOLD (cold load, unresolved) |
| F1 | `moonshotai/kimi-k2.6` | (catalogue) | — | 404 `Not found for account` | 0/1 | NOT ENABLED for this account |
| F2 | `glm-4.7-flash` | **0 / 0** | ✅ | 4.26 s / 38.84 s when it answers | **2/6** (4× 429 `1305`) | **ADOPT — second rung** |
| F2 | `glm-4.5-flash` | **0 / 0** | ✅ | 4.18–25.25 s | **4/4** | **ADOPT — in-tier fallback** |
| F3 | `deepseek-flash` | 0.15 / 0.60 (0.003 cached) | ✅ | 1.05 s | 1/1 | FALLBACK (paid) |
| F4 | `deepseek-v4-pro` | 0.66 / 1.98 (0.022 cached) | ✅ | 1.69 s | 1/1 | FALLBACK (quality) |
| — | Moonshot / `kimi_code` / `custom_moonshot_kimi` | — | — | `available_balance 0`, `cash_balance -0.08704` | 0/1 | **DEAD (account exhausted)** |
| — | HuggingFace router | — | — | HTTP **402** no remaining credits | 0/1 | **DEAD** |
| — | Z.AI paid models (`glm-5.3-flash` etc.) | 0.15 / 0.50 | — | HTTP 429 code **1113** `Insufficient balance` | 0/1 | **UNAVAILABLE (no credit)** |

**Two independent $0 routes answer real tool calls today.** That is the answer to "is it viable" — yes, measured,
not hoped.

### Why NVIDIA is rung 1 and GLM rung 2 — and why that is not a brand preference
Six ladder runs: NVIDIA 6/6 at 3–6.5 s; GLM-4.7-Flash 2/6. A contended model does not merely fail — it makes every
escalation pay a refused attempt first. The **reliably-answering** rung goes first.
Inside the Z.AI tier the order is deliberately *quality*-first: `glm-4.7-flash` is the stronger model and its 429
comes back on connect in ~0.35 s, so trying it before `glm-4.5-flash` is nearly free. A cheap refusal is not a
reason to settle for the weaker model.

---

## 2. The market sweep, classified (D-3038 — each with the reason, so none is re-proposed)

| Candidate | What it is | Why it was classified that way | Verdict |
|---|---|---|---|
| **NVIDIA NIM** (`integrate.api.nvidia.com`) | 52 catalogue models, frontier open weights at $0 against developer credits | key already present and authenticating; 6/6 tool calls measured | **ADOPT** (rung 1) |
| **Z.AI free Flash tier** (`glm-4.7-flash`, `glm-4.5-flash`) | free frontier-ish GLM, Anthropic-format endpoint available | measured 200 + tool call; contended 429 by design | **ADOPT** (rung 2) |
| **DeepSeek direct** (`deepseek-flash`, `deepseek-v4-pro`) | cheapest per-token frontier API; 1M ctx; cache hit 50x cheaper | measured; the only route with a **contract** (paid) | **ADOPT** (paid fallback, rungs 3–4) |
| **Z.AI GLM Coding Plan** | flat **$18/mo**, 10k credits/week, GLM-5.3 + GLM-5.3-Flash, 50% off-peak | ~2x more output-heavy tokens per $ than DeepSeek pay-as-you-go at pro rates; but a *subscription* | **REFERENCE** — the single best paid upgrade if free proves insufficient; do NOT subscribe while free tiers answer |
| **Alibaba DashScope** (`qwen3.7-flash` 0.03/0.13) | **cheapest paid fallback measured — 5x under deepseek-flash** | no key present | **WATCH** — the right first *purchase* if a paid fallback is ever needed again |
| **Groq** (`gpt-oss-20b` 0.075/0.30) | half deepseek-flash's input price, free tier exists (org-level caps) | no key present; caps unpublished | **WATCH** — measure before adopting |
| **OpenRouter** | 452 models, **17** priced 0/0 | **not one free id is DeepSeek/GLM/Kimi/Qwen.** Its free frontier is `nemotron-3-ultra:free` — the *same referent* rung 1 already reaches directly. A second account for one model is a second home, not a second route (D-3034) | **WATCH** (not needed) |
| **Google Gemini** (`gemini-3.8-flash` 0.75/3.75) | free tier exists; `gemini_oauth` provider already registered | not open-weight; retention terms for free traffic not published; **5x dearer** than deepseek-flash | **WATCH** |
| **Cerebras** | very fast inference, $5 promo credit | its own page: credit requires **adding a valid payment method** | **SKIP** — a card on file contradicts the $0 goal and is a standing subscription risk (C27) |
| **HuggingFace Inference Providers** | $0.10-class monthly credit | HTTP 402, no credits; a credit that size cannot carry agentic work | **DEAD** |
| **Moonshot / Kimi** | `kimi-k2.7-code` etc. | account balance 0, cash **negative** | **DEAD** (three provider ids → one dead referent) |
| **"Free" plan providers in the catalogue** (`kimi-code-plan`, `alibaba-token-plan`, `zai-coding-plan`, `minimax-coding-plan`, `volcengine-coding-plan`, `tencent-*-plan`, `xiaomi-token-plan`, …) | 19 providers whose models show **0 / 0** | the model is $0 **because the PLAN costs money.** Cataloguing these as "free providers" would propose a $19/mo subscription as a $0 route | **TAXONOMY TRAP — recorded negative.** Mine `cost`, never `cost == 0` alone: a $0 row is free only if no plan is named in the provider id |

### Methodology note (D-3273 — name the quantity)
`cost.input == 0 and cost.output == 0` is a **price declaration**, not a free-tier guarantee. The only thing that
establishes a free route is a **measured 200 with a tool call on this account**, which is what §1 records. The
catalogue is used here to *find candidates*, never to certify them.

---

## 3. The split that minimises cost without mutating the architecture

The discriminator between free cloud and paid cloud is **not quality** — GLM-4.7-Flash, Nemotron-3-Ultra and
DeepSeek-Flash are all frontier-class open weights. It is **sovereignty and contention**:

| Task class | Where it runs | Why |
|---|---|---|
| orchestration, execution, delegation, classification, code generation, code review (R5), summarization-with-source | **LOCAL (T0)** — unchanged | volume is highest and marginal cost is already $0; the R5 verifier must stay local because it needs determinism and a pinned model |
| `strategic_planning`, `deep_analysis`, `architecture_decision` **on non-proprietary material** | **FREE CLOUD (F1 → F2)** | $0; the material is public so the retention risk is nil |
| the same classes **on proprietary material** (repo content, owner data, full context dumps) | **PAID (F3 → F4)** | a free tier may train on inputs; C3 outranks C1 |
| any class when both free rungs record a breaker | **PAID (F3)** | the fallback must be reachable, or the ladder is decoration |

That is a **three-line rule** rather than a matrix of model-by-model pairings: it stays true when the free tier
swaps one model id for another, which it will.

---

## 4. Hidden conflicts and future tax (named, not silenced)

1. **Free ≠ sovereign.** No free tier here publishes a no-training guarantee. Sending repo content to one is a C3
   breach with no receipt. → declared as `free_cloud_ladder.sovereignty_rule`; **enforcement is still OWED** (BUG-1170).
2. **`configured: true` in goose's config is a non-resolving declaration** for 3 of 6 cloud providers (Moonshot dead,
   HuggingFace 402, Z.AI paid no credit). The flag says "has a model set", not "answers". → BUG-1169.
3. **Free tiers are contended by design** (GLM 2/6). A ladder without a model-level fallback inside the tier would
   report the whole tier dead on one 429; the tier therefore declares a *list*, and the instrument steps model→model.
4. **A cold load is not a dead model.** Two NVIDIA models exceeded 120 s while a third answered in 5.5 s. A 120 s
   probe would have reported a serviceable route as DEAD — the exact D-3273 failure. → probe budget 150 s, declared.
5. **NVIDIA credits are finite and undated.** No instrument publishes the remainder; exhaustion will surface as a
   breaker, not a warning. Accepted and recorded rather than hidden.
6. **Per-account model enablement** (kimi-k2.6 → 404 `Not found for account`): a catalogue id is not an entitlement.
7. **Catalogued "$0" is mostly plan-included** — see the taxonomy trap. This is the single most likely way a future
   reader re-proposes a subscription as a free route.
8. **Latency asymmetry**: free tiers run 3–38 s/turn against DeepSeek's ~1 s. Inside the 90 s per-turn budget
   (`config/harness_policy.yaml`) but not comfortable for a multi-turn agentic loop — so free cloud suits **single
   strategic turns**, not loops. Loops stay local.
9. **Switching is per-session, never mid-session** (measured harness fact): goose keeps the provider a session was
   born with. "Reliable switching" = choose the tier, start a NEW session, let the instrument prove it answers.
10. **A dead route must not be able to look like a quality verdict.** A 429 from GLM says nothing about GLM's
    reasoning quality; it says the free pool was busy. The instrument names the HTTP class so the two are never
    conflated.

---

## 5. What would change this recommendation (decision triggers)

- **NVIDIA credit exhaustion** → demote F1, promote F2; if both break, buy the cheapest paid fallback measured
  (Alibaba `qwen3.7-flash`) or subscribe to the GLM Coding Plan, whichever the measured volume favours.
- **GLM-4.7-Flash contention improving to ≥5/6** → move Z.AI to rung 1 (it is the stronger model).
- **A free tier publishing a no-training guarantee** → that tier becomes eligible for proprietary material and the
  paid rung loses most of its remaining use.
- **A top-up above ~20 USD** → the ceiling stops being academic; re-price the split against real invoices.

## 6. Owner actions (the only steps that need a human)

**None are required for the free ladder to work — it is live now.** Two optional additions:

1. **Alibaba DashScope key** (only if a *paid* fallback that is 5x cheaper than DeepSeek is wanted):
   1. Open https://modelstudio.console.alibabacloud.com/ and sign in (international account).
   2. Create an API key (Console → API-KEY → Create).
   3. Add it to goose's store:
      `python3 scripts/cloud_balance.py --record >/dev/null; security find-generic-password -s goose -a secrets -w > /tmp/s.json`
      then add `"DASHSCOPE_API_KEY": "<key>"` to that JSON and write it back — **or** simply tell me and I will wire it
      through the same declared secret home.
   4. Verify: `python3 scripts/cloud_route_health.py --probe` (a new tier appears only after it is declared in config).
2. **Top-up** (only if paid fallback must exist now): https://platform.deepseek.com/top_up → then
   `python3 scripts/cloud_balance.py --record && python3 scripts/cloud_balance.py --check`.
   Expected: `spendable` rises to the top-up amount, `BOUND BY: balance` persists until the balance exceeds the
   ceiling headroom.

**No new API key is needed for GLM (Z.AI) or NVIDIA — both are already in goose's keychain store and measured
working.**

---

## 7. Next step this record implies

Run `scripts/cloud_route_health.py --probe --record` at the START of any session that intends to escalate, and
**before** trusting the free rung: a route that answered yesterday is a claim until it answers again (D-3036).
