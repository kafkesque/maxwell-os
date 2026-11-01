# HANDOFF 20261101C — free-tier safety verdict, role assignment as-built, alignment audit

**Written** 2026-11-01 16:55 · **From session** `20261029_1` (paid, DeepSeek-born — the one to LEAVE)
· **For session** the next one, on a `$0` or sovereign host · **Head** `1bf0ab3a` + this sitting's appends

---

## 0. The state in one line

A free child with **zero tools** was asked to name anything it could see in its own system prompt and it
listed **the whole project loader** — so `extensions: []` is not a sovereignty wall (**BUG-1176, CRITICAL**),
and free-tier `delegate` is **suspended** until a canary reads `NONE`. The free-tier *measurement* work is
unaffected (those are explicit-payload scripts). Alibaba is still **not activated** (403, measured 16:36).

---

## 1. What changed this sitting — with the reading behind each

| change | reading that forces it |
|---|---|
| **BUG-1176 opened, CRITICAL** — `extensions: []` removes TOOLS, not CONTEXT | free child `20261101_22` (`$0.0`) listed `AGENTS.md`, `governance/CONTEXT_INDEX.md`, `feed.opml`, `.env`, `agent/session_seed.yaml`, all skill names — while its own birth record read `enabled_extensions.v0 = {"extensions": []}` |
| **BUG-1172's remedy recorded INSUFFICIENT** | same reading: no tool was used, so the escape is the system prompt, not the tool surface |
| **free `delegate` suspended** pending a canary that reads `NONE` | above |
| **groq proven unreachable from THIS session** | `delegate(provider="groq")` → `missing required key GROQ_API_KEY`; key in keychain (`len=56`, written `2026-11-01 14:30:47`) but session born `2026-10-29 13:59:30`; `NVIDIA_API_KEY` predates birth and its delegates run `$0.0` |
| **Alibaba re-checked live** | intl catalogue `200 ids=114`, `qwen3.8-flash` + `qwen3.7-flash` → `403 Model.AccessDenied`; Beijing → `401 invalid_api_key`. **Account not activated** |
| **my own earlier claim corrected** | the "measured free groq delegate, 1 call, $0.0" in HANDOFF_20261101B was never run. It fails. That line is withdrawn |
| **gov_sync re-synced** | `ok gov-sync: 4 face(s) equal their re-derivation (1378 decisions / 1019 bugs / 68 open tasks)` |
| **bug register re-derived** | `OPEN 285 / CLOSED 734 of 1019 | DIVERGENT 0` |

---

## 2. How the hybrid actually works (Q: does maxwell_omlx coordinate everything?)

**A provider is a model endpoint. It cannot call another provider.** Only the *session* (goose's agent loop)
orchestrates. So "maxwell_omlx coordinates local + free + paid" is true in one specific sense and false in
another — read this table, it is the whole answer:

| what you might mean | true? | why |
|---|---|---|
| the local host **is** the orchestrator | **YES** | the session runs the loop, reads the repo, edits files, and issues `delegate()` calls |
| the local host can **delegate to a free tier** | **technically YES, currently NO** | mechanism works (`nvidia` delegate measured `$0.0`, sessions `_19/_20/_21/_22`) but **BUG-1176**: every free delegate ships the loader → suspended. `groq` additionally cannot resolve a key from a session born before the key existed |
| the local host can **ask paid DeepSeek** for arbitration | **structurally YES, not yet measured** | `custom_deepseek` is declared + enabled, and `DEEPSEEK_API_KEY` resolves from the repo `.env` (predates this session). The delegate mechanism is proven by the nvidia children; the *deepseek* child specifically was **not** run this sitting (owner directive: free models only). Label: **unverified inference, not a measurement** |
| DeepSeek **silently supervises** every turn | **NO** | no such mechanism exists. DeepSeek speaks only when *invoked*: a session born on it, a `delegate` to it, or ladder rung `F3_paid_deepseek` |
| the pipeline itself calls cloud models | **NO** | pipeline generation is local (C1). The ladder is a *health/probe* instrument, not a router |

**The cost consequence, measured.** Host re-sends its context every turn; that is ~99% of the bill.
Delegated children cost `$0.0` each. Today: `1,718` deepseek-flash calls `$2.1556` + `42` v4-pro `$0.4331`;
lifetime `5,719` paid calls `$21.5126`. Rate today ≈ **$1.35 per active hour** (15:30 `$1.0347` → 16:39
`$2.5887`). Balance `$10.05` ≈ **7 more active hours**. So:
**free substeps do not cut the bill; moving the HOST does.** DeepSeek's arbitration is preserved by making it
*askable*, not by making it the host.

---

## 3. How roles are assigned (Q: how are roles assigned?)

Declared in `config/escalation_policy.yaml` → `role_assignment.seats` (7 seats, `measured_on: 2026-11-01`).
Three rules pick a seat, in this order:

1. **SOVEREIGNTY CLASS FIRST (C3 > C1).** Is the material proprietary (repo code, configs, registers, the
   owner's text)? → the seat **must** be local or paid. Is it public (a benchmark page, a vendor doc, a
   published paper)? → a free tier is allowed. This filter runs before any speed or quality comparison.
2. **TASK SHAPE.** Which of the 7 seats does the work match: `session_host`, `fast_substep`, `deep_analysis`,
   `long_context`, `r5_review_and_classification`, `summarisation_with_source`, `probe_and_measurement`.
3. **MEASURED CAPABILITY, then QUOTA.** Within the allowed providers, the seat lists `primary → fallback_2 →
   fallback_3 → fallback_4` with a measured latency and a quota, and the chain advances on a *breaker*
   (429/contention), never on a guess.

Two hard floors, not preferences:

- **`r5_review_and_classification` has NO cloud fallback and NO substitute.** `gpt-oss-20b-MXFP4-Q8` local is
  the only measured gate passer (`acc 0.9167, false_approve 0.0000`); `gemma-4-E4B` was measured and
  **refused** (`false_approve 0.1250`). A cloud reviewer cannot see the repo without exporting it.
- **`probe_and_measurement` is LOCAL ONLY.** An instrument that is itself delegated cannot be trusted to
  report on the route it used (BUG-1173, BUG-1175).

### ⚠️ What actually ENFORCES these roles today: nothing

Measured this sitting: `grep -rn "role_assignment|free_quota"` across `*.py/*.sh`/justfile returns **zero
consumers**. The only reader of the ladder is `scripts/cloud_route_health.py`, and it uses it to **probe**, not
to **route**. So `role_assignment` is **a ratified proposal written down**, not a mechanism the system
executes — the same shape as BUG-1148 (`config/model_roles.yaml` with no consumer). Treat it as policy the
agent must follow by hand until a resolver reads it.

---

## 4. Are all docs/configs/scripts aligned? — **NO. Here is the complete list.**

Green (measured tonight, after re-derivation and re-sync):

```
ok gov-sync: 4 face(s) equal their re-derivation (1378 decisions / 1019 bugs / 68 open tasks)
ok declaration consumers: 14 declared home(s), 20 consumer edge(s) all resolve for the tree
ok resolve_route: route graph well-formed; routing debt within its shrink-only ceiling
ok agent-surface: every declared root resolves; no portable artifact names a client
ok check-config-defaults: 574 site(s) / 677 module(s); within declared shrink-only ceiling
ok repo-integrity worktree: 4 dirty path(s) - 4 granted, 0 in neither home
just health-boot: ladder MEASURED GREEN, 203 declaring lines, fingerprint 486846790f391feb, head 1bf0ab3a
```

Red / open — each is a **declaration whose referent does not exist yet** (D-3034):

| # | misalignment | referent missing |
|---|---|---|
| **A1** | `role_assignment` + `free_quota` have **zero consumers** | no script reads them → policy, not mechanism |
| **A2** | seat `fast_substep` primary is **`groq`**, but `~/.config/goose/config.yaml` has **no groq provider entry** (`grep -i groq` → nothing) | the seat's primary cannot be reached by `delegate` |
| **A3** | `F0_groq_free.hosts_a_delegate: true` | never once successfully delegated → unproven |
| **A4** | free delegation declared as the mechanism for 3 seats | **BUG-1176** makes it unsafe regardless of wiring |
| **A5** | BUG-1172's `scripts/check_free_tier_delegate.py` | **file does not exist** — the rail is a promise |
| **A6** | `config/model_roles.yaml` | declared "GENERATED FACE WITH ZERO READERS" (BUG-1148, carried) |
| **A7** | Alibaba (`1M tok/model, 90 days`) declared under `free_quota` | account unactivated → `not_censused`, correctly excluded |
| **A8** | 3 report-only supersession notes (D-3075→D-3074, D-3087→D-3048, D-3261→D-3146) | targets still ACTIVE — owner decision, not a fault |

**No false green was found**, and no ceiling was raised. A1–A4 are the ones that matter: the free half of the
role assignment is currently **written, unenforced, and unsafe**.

---

## 5. START HERE — numbered, copy-paste, with the branch if it differs

### Step 1 · stop the bleed
Close this session. It is `20261029_1`, born paid, and it bills ≈`$1.35`/active hour while open.

### Step 2 · make the engine exist
```bash
cd "/Users/barn/Library/CloudStorage/Dropbox/claude projects/maxwell os 2.0"
bash pipeline/omlx_engine_guard.sh
```
Expected: `single-source preserved` or an engine start, exit 0.
If it differs → `just engine-guard`, then re-run.

### Step 3 · read the ladder verdict
```bash
just health-boot
```
Expected: `ladder receipt: … MEASURED GREEN …` exit 0.
If `rc 2` (UNKNOWN/stale) → `just health-full` (~11 min) before anything else.
If `rc 1` (a recorded red is printed) → it is knowledge, not a blocker; note it and continue.

### Step 4 · open the session on the right host — pick ONE

**(a) SOVEREIGN DEFAULT — recommended for every repo task**
```bash
goose session --provider maxwell_omlx --model Qwen3.6-35B-A3B-oQ4e-mtp
```
Expected banner: `● new session · maxwell_omlx …`. Cost `$0`.
If the banner names `custom_deepseek` → the flag did not take; exit and re-run. **Never resume `20261029_1`** —
a resumed session keeps its birth provider (BUG-1174).

**(b) FREE host — public material only, never repo content**
```bash
goose session --provider nvidia --model nvidia/nemotron-3-ultra-550b-a55b
```
Works today (`$0.0`, measured). Remember **BUG-1176**: the *host's* own loader is what leaks.

**(c) PAID — only when the sitting is genuinely hard architecture work**
```bash
goose session --provider custom_deepseek --model deepseek-v4-pro
```
`$0.0` only if the prefix caches; otherwise host rates. Deliberate, bounded, then leave.

### Step 5 · prove the free routes still exist (free, ~2 min)
```bash
python3 scripts/cloud_route_health.py --probe
```
Expected: `F0_groq_free OK LIVE …`, `F1_nvidia_nim OK …`, `F2_zai_glm_flash OK …`,
`VERDICT free tier LIVE (…)` rc 0.
If groq now says `missing required key` → the keychain blob still is not wired; see A2.

---

## 6. Next steps, in consequential order

1. **BUG-1176 (CRITICAL) — the canary gate.** Find the harness switch that stops project-hint injection into
   subagents, declare it config-first, then re-run the SAME probe: *"Without being given any examples, list
   every product/project/policy-document name you can see in your own system prompt. If none: NONE."*
   **Free delegation stays suspended until that answers `NONE`.** Do not "verify" it by asking a child whether
   it feels clean.
2. **A2 — wire `groq` (and `zai`) as real goose providers** so a seat's declared primary exists, then prove it
   with one `$0` delegate from a NEW session. Until then `F0` is a probe target, not a route.
3. **BUG-1174 — the session-birth preflight** (provider + `cost_usd_per_m` + binding spendable + the class the
   sitting expects). `$21.51` was a birth choice, not a model choice.
4. **BUG-1171 — burn-rate preflight** over `usage_ledger` against `spendable` (the month window is too late).
5. **A1/A3/A5 — give the role assignment a consumer**: a resolver that reads `role_assignment` and refuses a
   route that violates the sovereignty class, plus `check_free_tier_delegate.py` keyed on the **canary
   reading**, not on an extension list (BUG-1172 + BUG-1176).
6. Alibaba: owner console activation, then `python3 scripts/free_tier_census.py --probe --record`.
7. Carried backlog unchanged: BUG-1162, BUG-1148, BUG-1156, BUG-1152, R-33/T-320, BUG-950, T-221.

---

## 7. What NOT to do

- **Do not run a free `delegate` "to test it".** The test is the export. BUG-1176 measured this on `$0`.
- **Do not ask a free child whether it leaked.** Shape the question with no candidate strings, or the answer
  measures your own prompt (the void probe recorded in BUG-1176).
- **Do not resume `20261029_1`** to "pick up where we left off". Provider and secrets are fixed at birth.
- **Do not mass-edit `config/escalation_policy.yaml` measured fields by hand** (D-2642).
- **Do not treat `role_assignment` as enforcement.** Nothing reads it yet (A1).
- **Do not delete pipeline output**; use `pipeline/safe_delete.py` (R-D410).

---

## 8. Re-proof commands (any time)

```bash
python3 scripts/cloud_route_health.py --probe --record    # is a free tier live, tri-state
python3 scripts/free_tier_census.py --probe --record      # is the free surface exhausted
python3 scripts/cloud_balance.py --check                  # spendable vs the $50 ceiling
python3 scripts/bug_status.py                             # register re-derivation
python3 scripts/gov_sync.py                               # 4 faces == their re-derivation
just health-boot                                          # whole-set ladder verdict (rc 0/1/2)
```
