# HANDOFF F — ALLOCATION, NOT DEVOTION: what the local lane is actually for, and the hybrid that replaces "local brain"

**Written 2026-11-01 22:35 by the sitting that audited session `20261101_3` (the first LOCAL-brain session).**
Supersedes HANDOFF E where they disagree; every claim below names the reading that produced it (D-3109) and every
number that is a projection says so (D-3273). Read §12 first if you only have two minutes.

---

## 0. THE QUESTION THIS ANSWERS

> *"Is using the local brain / maxwell_omlx more counterproductive than useful? Is it not reliable by itself? What
> kind of hybrid do you propose — cut DeepSeek cost, use free cloud services, and delegate to local LLMs in a way
> that lets us parallelise the remaining workload?"*

Short answer: **the local lane is not counterproductive, it was MIS-ASSIGNED.** It failed as a HOST and it is
excellent as an INSTRUMENT. The hybrid is not "less local" — it is **local where the cost is zero and the question
is small, paid where the context is long, free where the capacity must be independent, and a script wherever a
script will do.** The evidence, the allocation table, and the one change that is actually worth money are below.

---

## 1. THE COST ARGUMENT IS UPSIDE DOWN — measured, from the harness's own ledger

`sqlite3 .../sessions.db "select ... from usage_ledger"`, taken 2026-11-01:

| day | cost | input tokens | of which cache-read | output tokens |
|---|---|---|---|---|
| **2026-11-01** | **$1.48** | 103,077,050 | 99,369,575 (**96.4 %**) | 1,286,277 |
| 2026-10-31 | $5.12 | 241,760,311 | 236,253,854 | 2,418,379 |
| 2026-10-30 | $5.79 | 92,396,427 | 88,436,096 | 1,965,411 |
| 2026-10-29 | $12.07 | 133,393,859 | 126,813,205 | 2,892,164 |

Twelve days (2026-10-21 … 11-01) sum to about **$70 — about $5.9/day**, and **96.4 % of all input is cache-read**, so
the bill is **output tokens and context churn**, not input volume.

Against that, the one sitting hosted on the local model:

| | value | reading |
|---|---|---|
| engine wall clock | **3.81 h** (245 completions, mean 56.0 s, 21 over 180 s, max 607.69 s) | `~/.omlx/logs/server.log` |
| commits produced | **0** | scan of 296 shell calls for `git ` → 0 hits |
| money | **$0** | `usage_ledger`, `cost` blank for local models |

**So the local lane is not free; it is priced in wall clock — the one currency that does not appear on a bill and
is the scarcest one.** At ~$6/day, every one of those 245 local completions could have been bought for less than a
coffee. That is the whole reframing: **allocate by reliability per wall-minute, and watch the bill with an
instrument (BUG-1171), never by refusing the ticket.**

---

## 2. WHY THE LOCAL SITTING ACTUALLY FAILED — three mechanisms, none of them IQ

| # | mechanism | the reading | what it is NOT |
|---|---|---|---|
| 1 | **GEOMETRY** — one mandatory input was 34,282 tokens = **52.3 %** of the declared 65,536 window, on top of a **13,961**-token fixed overhead (AGENTS.md = 10,376 = 74.3 % of it), so one read filled **73.6 %** before reasoning, while goose re-sends everything each turn | `recompute_decision_summary.py` = 125,578 chars; 19 compactions, 12 in a 92-min loop that advanced nothing (BUG-1179) | not a model-quality verdict |
| 2 | **ROLE** — it was made the HOST of a long multi-turn refactor, the seat whose cost is context churn | same | not a capability verdict |
| 3 | **LIFECYCLE** — even as a WORKER it can be killed by another model's idle unload | tonight: §3 | not its own timeout |

And the capability readings were **positive**: 3/3 dependent tool loops, a correct 40+ constant extraction,
byte-equal `STATES` parity, and it found a real defect (the skill-injection vector).

---

## 3. WHAT THIS SITTING MEASURED (new receipts, all from tonight)

### 3.1 A local delegate was killed by ANOTHER model's idle timeout → **BUG-1181**

`DJ-20261101T210827Z-250e`, declared budget **300 s**, measured wall **953.8 s**, state `failed`:

```
22:08:41  Reserved prefill capacity for 10676 tokens          <- the child's first prefill
22:22:00  TTL expired for model 'Qwen3.6-35B-A3B-oQ4e-mtp' (idle 3601s > ttl 3600s)
22:22:00  Unloading model ... (immediate abort) / Engine stopped / Scheduler shutdown initiated
22:23:31  Request 92b0d339-... cancelled, aborting            <- 36,172 tokens prompt+output
goose:    Failed to read response body: error decoding response body
```

**The victim was not the model that timed out.** Qwen timed out; gpt-oss's request died; the mechanism is that an
unload is a **process-wide** `Scheduler shutdown`, not a per-model event. `config/engine.yaml` had already raised
`idle_timeout_seconds` 300 → 3600 on 2026-10-31 for **BUG-1158** — whose entry records the *identical* client
message. **The class returned 24 h later at the new value: BUG-1158's fix was a symptom fix (D-3274).**

Prevalence, with its n: **3** `TTL expired` lines ever, all today at 3600 s; **one victim**; the pinned model
(`Phi-4-mini-instruct-8bit`) has **zero**. TTL is currently the *only* unload lever — the engine logs
`MemoryMonitor initialized (estimator-only, eviction disabled)`, so the adaptive eviction of BUG-803 is off.

### 3.2 The instrument this bug owed, built tonight → `scripts/engine_residency_preflight.py`

Reads `/v1/models/status` (the engine's own `loaded` / `pinned` / `last_access` meters) and
`config/engine.yaml#engine.idle_timeout_seconds`, and **REFUSES** a run whose declared wall budget is longer than
the idle budget left on any resident **unpinned** model.

* Replayed against the 22:08 state it **refuses**: Qwen had been idle 2,790 s of 3,600 s (**810 s** left) while the
  run declared **900 s** — the unload landed 810 s in, and the run died at 953.8 s. The preflight would have been
  right, and it costs one HTTP GET.
* `--selftest`: **7/7** known-answer controls, including *"a loaded model with no `last_access` is UNKNOWN, never a
  guess"* (D-3273) and *"a pinned resident cannot abort a run"*.
* Declared on the ladder by `--selftest` and added to rail family **F9** (D-3283: a rail is on the ladder or it is
  not a rail). The **live** reading is deliberately *not* a ladder line — it changes when the machine changes.

### 3.3 BUG-1176's first suppression experiment RAN and was INVALIDATED — but it measured three things

Child `20261101_27`, `working_dir = temp/void` (no `AGENTS.md`), `extensions: []`:

1. **The extension surface is honoured exactly** — birth record `{"extensions": []}`. That is now a receipt.
2. **A hints-free cwd did NOT demonstrably suppress injection**: the child's first prefill reserved **10,676 tokens**
   for a conversation of two short messages. Composition **UNRESOLVED** — the abort destroyed the completion record,
   and a 10.7 K reservation is not a measurement of *which* tokens.
3. So hypothesis (a) is **NOT CONFIRMED and must not be declared a fix**. **Free delegation stays REFUSED.** The next
   experiment is unchanged: `project_id` / `system_prompt_override`, now run **under the preflight**.

### 3.4 The fan-out lane already exists — and it is already carrying traffic

`usage_ledger`, 2026-11-01: `nvidia/nemotron-3-ultra-550b-a55b` (4 calls), `nvidia/nemotron-3.5-lightning-30b-a3b`
(8), `glm-4.7-flash` (1) — **all at cost $0.0**. So "use free cloud services" is not a future capability; it is a
present one with **no routing rule and no enforced gate**.

---

## 4. THE HYBRID — allocation by task shape, one row per instrument

| tier | instrument | MEASURED basis | use it for | never use it for |
|---|---|---|---|---|
| **CONDUCTOR** | DeepSeek flash / v4-pro (paid) | $1.48/day measured; 96.4 % cache-read; holds long context across turns | hosting the session, planning, code edits, judgment, anything that needs >1/3 of a window | bulk transforms it will re-send 20 times |
| **FAN-OUT** | free cloud: nvidia nemotron, glm-4.7-flash, groq (blocked, BUG-1174) | independent quotas ⇒ **true** parallelism; 12 calls at $0.0 measured today | N independent, stateless items — classify, extract, summarise-with-source, cross-check | anything whose answer must not leave the machine; open-ended research (BUG-053) |
| **VERIFIER** | local `gpt-oss-20b-MXFP4-Q8` | r5 gate **pass**, acc 0.9167, margin +0.4167, false_approve **0.0000**, 0.343 s/item | R5 review, classification sanity, the second opinion on every deterministic change | tool loops (0 tool calls measured — the BUG-053 shape) |
| **PRIVATE** | local, any model | nothing leaves the box (C3) | work that must stay local; bounded single-shot transforms | hosting a long refactor |
| **DETERMINISTIC** | a script | no variance, no timeout, no bill, re-runnable | everything a script can do — and that is most of the remaining queue | — |

**THE PARALLELISM LAW (the correction the owner asked for).** The oMLX engine **serialises prefill** — measured
**14.1 → 0.1 tok/s** under contention. Therefore **"run several local delegates in parallel" is a false premise, not
a slow one.** Parallelism in this stack comes from **independent capacity**: separate providers and quotas (free
cloud), plus scripts that run concurrently. Local is the *serial* lane by construction.

**THE INVOCATION CONTRACT (five clauses; each has a receipt behind it; enforced by a script, not discipline).**
1. **INPUT ≤ 1/3 of the declared window** (BUG-1179) — slice by symbol, hand over the slice + its call surface.
2. **ONE SHOT / bounded turns, called BY A SCRIPT**, result written through `pipeline/io_guard.safe_write` (C6).
3. **The run DECLARES its wall budget**, and `engine_residency_preflight.py` is asked **first** (BUG-1181).
4. **The output must be checkable** — a deterministic check or the measured R5 seat. Unverifiable ⇒ a guess.
5. **ONE LOCAL SESSION AT A TIME.**

**The local model is an INSTRUMENT, not a CONDUCTOR** (minted as **D-3284, state PROPOSED**).

---

## 5. THE C1 CONFLICT — named, not reinterpreted, and NOT re-bound before the owner word

C1 reads *"$0 marginal cost — all generation on local hardware"*. A literal reading covers **hosting** a
conversation. This sitting does **not** adopt that reading and does **not** repeal C1. What it records:

* C1's subject is the **pipeline's** generative workload — that stays local, untouched, and this handoff changes no
  pipeline stage.
* An agent **HOST** is a different instrument with a different cost curve (context churn, not tokens).
* The 2026-11-01 sitting is the measurement showing those two are not the same question.

**D-3284 is therefore PROPOSED, not RESOLVED.** Nothing is re-bound until the owner ratifies (§9, decision 1).

---

## 6. IMPLEMENTED TONIGHT (each with its reading)

| # | change | reading |
|---|---|---|
| 1 | **BUG-1181 registered (HIGH)** — the unload-tears-down-the-shared-scheduler class, with its 3-eviction / 1-victim receipt and the BUG-1158 symptom-fix history | `governance/buglog.md` +68 lines; census **288 OPEN / 736 CLOSED of 1024** |
| 2 | **BUG-1176 addendum** — the first experiment RAN, was INVALIDATED, and measured three things; free delegation stays REFUSED | same append |
| 3 | **`scripts/engine_residency_preflight.py`** (308 lines) — the residency instrument, 7/7 controls, live `SAFE` (`Phi-4` pinned note, `gpt-oss` 3,452 s of idle budget left) | script output; `ruff` clean; encoding rail 0/0/0 |
| 4 | **Declared on the ladder** (`just health`, 205 → **206** lines) and in rail family **F9** | `justfile`, `config/rail_registry.yaml` |
| 5 | **D-3284 minted, state PROPOSED** — the allocation law + the five-clause contract + the C1 conflict named | `config/decisions.yaml` |
| 6 | **The leftover second local session is CLOSED** (PID 80447, session `20261101_17`, **0 messages**) — the one-local-session rule is now true on this machine, not aspirational | `ps` shows no `goose session/run`; the session row keeps its 0 messages |
| 7 | **gov_sync rc 0** — 4 faces equal their re-derivation (1379 decisions / 1024 bugs / 68 open tasks), after `bug_status.py` refreshed the stale register (BUG-945 guard fired and was obeyed) | `gov_sync --apply` |

---

## 7. FORENSIC AUDIT — what was checked before writing, and what was WITHDRAWN

Run **before** the commit, per the standing rule.

**Withdrawn (D-3038 — a rejected idea is recorded WITH its reason):**
* **BUG-1182 "the role table names the unfit model for both host seats, on a speed reading" — WITHDRAWN
  before filing.** I read `config/hardware_profile.yaml` and found `plan`/`analyze` carry
  `require_gate: plan_quality`, and `config/plan_quality_gate.yaml` exists (BUG-1055 / D-3189 / D-3191) with a
  balanced fixture, a constant-answer baseline and thresholds. **The speed-only-assignment defect was already found
  and fixed**; filing it again would have been a re-report from memory. The residual, honest gap is narrower and is
  stated in D-3284 §2: `plan_quality` gates **planning quality**, not **hosting stamina**, and the sitting is the
  first measurement of the latter — which is not yet a gate.
* **"Pin a hints-free `working_dir` as the BUG-1176 fix" — NOT CONFIRMED** (§3.3). Not declared, not shipped.
* **"Parallel local delegates" — REFUTED as a premise** (§4), not merely deprioritised.

**Checked, and the result is why nothing else was touched:**
* The new ladder line runs `--selftest` only (no network); the **live** reading is off the ladder because it would
  redden a health scan for a state that is not a fault (D-3273).
* `check_undeclared_encoding`: **0 files / 0 sites / 0 writes** — the new script's one file read is explicit UTF-8
  and its one network read decodes explicitly.
* `write_guard.append_lines` **refused** my first append because a line carried its own `\n` — the guard was right,
  the script was fixed, and it then reported `added=68` with pre/post sha.
* The mint gate **refused twice** and both refusals were obeyed rather than argued: BUG-1181 was not yet in the
  register (so `bug_status.py` + `gov_sync.py` ran first), and the handoff file a decision cites must **exist at the
  moment of mint** (so this file was written first). A mint that names a file which does not exist is a citation
  that resolves to nothing (D-2660).
* `gov_sync` refused to cut faces from a **stale** register (BUG-945) — obeyed, not bypassed.

**Known-and-open, not hidden:** BUG-1176 (CRITICAL, free delegation refused), BUG-1179 (geometry; enforced by the
contract, not yet by a script), BUG-1178 (an owner-global file outside every rail), BUG-1171/BUG-1174 (preflights),
BUG-1103/T-221, A2 groq key, Alibaba activation.

---

## 8. NEXT CRITICAL STEPS — consequential order

1. **Owner ratifies or refuses D-3284** (§9 decision 1). Everything below is compatible with either answer, which is
   why it is first: an unratified allocation law is the one thing that could silently mutate the OS.
2. **BUG-1176's second experiment** — `project_id` / `system_prompt_override`, run **under** the preflight with a
   budget inside every resident model's remaining idle time, answer recorded by the canary. This is the gate on the
   whole free-fan-out lane, i.e. on the only *true* parallelism this stack has.
3. **The loader tax** (§9 decision 2) — 10,376 tokens = **15.8 %** of every local turn *and* **88.7 %** of the leak.
   Owner edit to a protected file; procedure in §10 M2.
4. **A routing rule for the fan-out lane** — today the free lane is used by ad-hoc choice; the seat table
   (`config/escalation_policy.yaml` + `route_seat.py`) is the declared home, and the FAN-OUT row of §4 is what it
   should encode. Note the gap first: **the free-delegate gate is a policy script, not an interlock** — "REFUSED"
   means *the agent must not*, not *the agent cannot*, and today 13 free calls went out anyway. That gap is a
   future tax and should be named in the decision that closes it.
5. **T-221 dissolution test** — one local `r5_review_gate --tier deep --max-tokens 16000` run decides whether the
   34 K-token file is a blocker or optional maintenance. Now must run under the preflight.
6. **BUG-1171 / BUG-1174** — the burn-rate and session-birth preflights. Cheap, and they are what let a $0 route be
   trusted at all.

---

## 9. OWNER DECISIONS (each with the cost of the wrong choice)

| # | decision | options | recommend |
|---|---|---|---|
| 1 | **D-3284, the allocation law** (local = instrument, not conductor; parallelism from independent capacity) | **(a)** ratify → the contract and the tier table become binding; **(b)** refuse → the OS keeps a local-first reading of C1 and the sitting's cost repeats | **(a)**, with (b) explicitly recorded if refused — a refusal is a legitimate answer and it must be written down, not left as silence |
| 2 | **the always-on loader** (AGENTS.md, 10,376 tokens) | **(a)** shrink to pointer + iron rules, move the rest to an on-demand skill; **(b)** keep it | **(a)** — measured on both bills (15.8 % of the local window, 88.7 % of the leak); procedure in §10 M2 |
| 3 | **`scripts/lib/constants.py`** (4,366 B, untracked, 0 importers, duplicates literals still inline) | **(a)** delete; **(b)** finish T-221 and make it the first module | **(a)** — it is a second home, not an extraction |
| 4 | **RAIL 0's `fnmatch` grant** (`scripts/*.py` silently grants `scripts/lib/*`) | **(a)** path-aware match; **(b)** record the weakness formally | **(a)** — 3 lines, and it is why an unrecorded orphan passed a rail reading "granted" |
| 5 | **may the local lane ever HOST?** | **(a)** never; **(b)** only for bounded tasks with a script-enforced input budget | **(b)**, because the contract now exists — but only with clause (iii) of §4 in force, never by discipline |

---

## 10. MANUAL TASKS — noob-proof (D-3100)

**M1 — DONE TONIGHT (no action).** The leftover second local session (PID 80447, session `20261101_17`, 0 messages)
was closed; `ps -Ao pid,command | grep "goose session"` now returns nothing. The one-local-session rule holds.

**M2 — the loader shrink (owner edit to a protected file).** `AGENTS.md` is `append_only` by policy (D824), so an
agent may not rewrite it. To do it:
1. `cp AGENTS.md temp/AGENTS.md.bak-$(date +%Y%m%d%H%M)` — always a backup first (BUG-1178's lesson).
2. Create `~/.agents/skills/maxwell-os-rules/reference/WORKING_RULES.md` and paste into it: the `<working_rules>`
   block, the `DELEGATE RULES` block, the `MODELS` block and the appended `HARNESS FACTS` — i.e. everything that is
   *reference*, not *identity*.
3. Replace those blocks in `AGENTS.md` with **one line**: `Working rules, delegate routing and measured harness
   facts: load the maxwell-os-rules skill's reference/WORKING_RULES.md when a decision needs them.`
4. **Keep** in `AGENTS.md`: the iron rules, the boot sequence, the pipeline stages, the protected-files list.
5. Verify: `python3 scripts/agent_context_probe.py --json` before and after; expect the injected surface to drop by
   roughly the difference. Record both numbers in `governance/buglog.md` on BUG-1176.
6. If a session then behaves as if a rule vanished: `cp temp/AGENTS.md.bak-<stamp> AGENTS.md` and stop — the skill
   did not load, and the rules belong back on the always-on surface until that is fixed.

**M3 — Alibaba Model Studio (20 min, largest unclaimed $0 bucket, the only 1M-token route).**
1. Complete account info at `account.alibabacloud.com/intl/supply_userinfo`.
2. Accept the agreement at `modelstudio.console.alibabacloud.com/ap-southeast-1`.
3. Switch the workspace to **"Free Quota Only"** *before* the first call (otherwise the trial is consumed as paid).
4. Wait up to 2 h, then `python3 scripts/free_tier_census.py --probe --record`.
5. If it still answers `403 Model.AccessDenied`: wait and re-run — **do not re-register the key.**

**M4 — groq key (5 min, unblocks a second independent quota).** Put `GROQ_API_KEY` into the shell profile used for
sessions (BUG-1174: a session's secrets are snapshotted at birth, so a *new* session is required afterwards), then
`just free-delegate-gate groq`.

---

## 11. WHAT NOT TO DO

* **Do not run two local sessions.** The engine serialises prefill: 14.1 → 0.1 tok/s.
* **Do not start a local run without the preflight** — tonight's run died 953.8 s into a 300 s budget because another
  model idled out. `python3 scripts/engine_residency_preflight.py --budget-s <n> --model <id>`.
* **Do not read a 125 KB file into a 65,536-token window** (34,282 tokens = 52.3 %). That is the loop, not the task.
* **Do not declare the `working_dir` pin a BUG-1176 fix** — it was measured and it did not demonstrably suppress.
* **Do not "fix" the TTL again.** Raising 300 → 3600 moved the trigger and the class returned in 24 h. The defect is
  that an unload stops a *shared* scheduler.
* **Do not weaken a rail to get green** (D-3273). Two refusals from the previous sitting stand as precedent.
* **Do not treat a vendor number as evidence** (D-3161). Every rate in this file that matters is device-matched.

---

## 12. FIRST FIVE ACTIONS IN THE NEXT SESSION

1. `just health-boot` — rc 0 expected; if rc 2, the receipt is stale: run `just health-full` (~11 min) before work.
2. `python3 scripts/engine_residency_preflight.py --selftest` → 7/7, then a live `--budget-s 900` read.
3. Read D-3284 in `config/decisions.yaml` (state **PROPOSED**) and get the owner's word — this is the only step that
   can mutate the OS.
4. If the word is **yes**: run BUG-1176's second experiment (§8 step 2) under the preflight.
5. If the word is **no**: record the refusal in D-3284's state and route the remaining queue through the paid host,
   which is what §1's arithmetic says the bill can afford.
