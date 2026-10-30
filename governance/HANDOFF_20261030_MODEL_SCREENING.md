# HANDOFF — 2026-10-30 (evening pass) — ROUTE AUDIT: the role table is a FACE, and the ratified `plan → Qwen3.6` has NO ROUTE

> Supersedes the 2026-10-30 (afternoon) version of this file. Read this, then `governance/CONTEXT_INDEX.md`, then
> `governance/NOT-YET-EVALUATED-RESEARCH.md` **§9m** (the route audit) before §9h–§9l (the model screening).

## 1. WHERE WE ARE (one paragraph)

The coding benchmark drained (**Qwen3-Coder wins** humaneval 0.80 vs Qwen3.6 0.52 vs Ornith-REAP 0.60; mbpp 0.68 /
0.68 / 0.56; hardcode 1.00 saturated) and the owner ratified the tiered two-brain policy plus **plan/strategize →
Qwen3.6**. The next queued actions were *mint D-3265* then *`hardware_calibrate.py --write`*. **Both were stopped, and
`governance/buglog.md#BUG-1117` is the reason:** `config/model_roles.yaml` — the "stale config" the whole sequence was
built to correct — **has zero readers in the tree**, and `config/hardware_profile.yaml#roles` is read only by the
resolver itself. Re-running `--write` would have rewritten a document nothing consumes while every runtime route
stayed exactly as it was. The real routes are three other namespaces (§2), and **Qwen3.6 appears in none of them** —
it is not the agent brain, not the generator, not the verifier, and **not delegate-eligible**
(`mcp.delegate_local.allowed_models` omits it; `maxwell_mcp_server.py:293` refuses anything absent). So the ratified
decision is currently **unexecutable**, which is a different and more serious defect than a stale file. Nothing was
minted and no config was written this pass, except one governance-hygiene declaration that has no runtime effect (§9).

## 2. THE ROUTE TABLE — resolved, with the reader that proves each row routes

| function | the value that RESOLVES | model | reader |
|---|---|---|---|
| interactive agent brain | `model_assignments.yaml#harness_roles.AGENT_LOOP_SHORT.model` | **gpt-oss-20b-MXFP4-Q8** (D-3104) | `pipeline/subagent_recipe.py:100`, `scripts/harmony_red_loop.py:279`, `pipeline/harness_env.py` |
| long-ctx agent edit | `…AGENT_EDIT_LONG_CONTEXT` | gpt-oss, one-shot `class: agent_probe` | same; class enforced by `role_model()` (`class` + `mode` + `not_a_loop:` are ONE declaration, T-219) |
| pipeline generator | `pipeline_config.yaml#models.generator.model` | Qwen3-Coder-30B-A3B | every stage script |
| pipeline verifier | `pipeline_config.yaml#models.verifier.model` | gpt-oss (cross-family to the Qwen generator) | S5 |
| MCP delegate allowlist | `pipeline_config.yaml#mcp.delegate_local.allowed_models` | 5 models — **Qwen3.6 ABSENT** | `maxwell_mcp_server.py:293` |
| role ONTOLOGY | `hardware_profile.yaml#roles` → `model_roles.yaml` | Qwen3.6 / Coder / gpt-oss / MiniCPM | **no runtime reader** (declared `consumers: []` in `config/declaration_consumers.yaml`, BUG-1117) |

## 3. MEASURED AND LOCKED THIS PASS (do not re-litigate without a new receipt)

1. **Code seat = Qwen3-Coder-30B-A3B-Instruct-MLX-4bit**, now with a REAL device receipt (humaneval 0.80 / mbpp 0.68 /
   hardcode 1.00, n=25/25/4). It stays the generator. It is never the brain (lc_reasoning 1/6).
2. **Ornith-1.5-35B-A3B-REAP-19B coding claim REFUTED on-device** (humaneval 0.60, mbpp 0.56) against a parent card
   advertising SWE-bench 79 / Terminal-Bench 67.8. Named negative (D-3038) — do not re-propose from the card.
3. **lc_reasoning final**: gpt-oss 6/6, Qwen3.6 6/6, Qwen3.8 6/6 (attempts=2, slowest), Qwen3-Coder 1/6, Ornith 0/6.
4. **Six external models REJECTED** with reasons — §9i.2 (gpt-oss-OptiQ strawman, Qwen3.6-OptiQ-REAP (MMLU −21.4),
   Clover-35B (Kapitsa/M5), Qwen3.8-Turbo-50X-MTP and Qwen3.8-oQ4e-mtp (MTP net loss on M1 Max)).
5. **Long-context-reasoning 1st candidate = Qwen3.6-35B-A3B-6bit** (fastest measured prefill 417.75 t/s, 6/6,
   262144 declared ctx). **Caveat: 131k is UNMETERED for every model**; the 16k suite is saturated, so accuracy cannot
   rank candidates at long context — only speed can.
6. **Two brains = sequential cross-family verify** (gpt-oss reviewing a Qwen generation), never a co-resident
   ensemble: gpt-oss 11.25 + Qwen3.6 27.07 = 38.3 GiB, +16 GiB generator = 54 GiB against a 31.0 GiB usable shape.

## 4. THE ONE OPEN DECISION — Route A or Route B (owner word needed; the face is not the decision)

**Route A (RECOMMENDED) — phase-aligned residency.** `AGENT_LOOP_SHORT` stays gpt-oss; add a NEW named harness role
`PLANNER_STRATEGY` (Qwen3.6, `class: agent_probe`, `mode: oneshot`, `not_a_loop:` naming the 131k prefill bill) and add
`Qwen3.6-35B-A3B-6bit` to `delegate_local.allowed_models`. Hot loop = gpt-oss 11.2 + Coder 16.0 + MiniCPM 1.3 =
**28.5 of 31.0 GiB: FITS**, zero evictions across brain→code→review; Qwen3.6 loads only for a planning/analysis phase,
where one cold load is amortised over a batch. Cross-family holds **by construction** inside the loop — which IS the
two-brain policy the owner approved. Cost: planning is a named role, not the always-on default.

**Route B — literal flip** (`AGENT_LOOP_SHORT` → Qwen3.6). Gain: the stronger planner on every turn (plan_quality
0.9167 vs 0.7083) and the best prefill (417.75 t/s). Loss: a 27.1 GiB brain cannot co-reside with the 16.0 GiB
generator, so **every brain→code→brain cycle pays two evictions** (6.24 s of weights each, plus an uncached prefix —
the 42–134 s TTFT class), and the generate path becomes **mono-lineage Qwen**, leaving gpt-oss as the single
cross-family point at the review gate. Choose B only if a session's value is dominated by thinking, not by building.

## 5. MANUAL (OWNER) INSTRUCTIONS — one decision, two lines each, no other step owed

**STEP 1 — say which route.** Reply with exactly one of:
- `Route A` → I add `PLANNER_STRATEGY` + the allowlist entry, mint the decision, then regenerate the face.
- `Route B` → I flip `AGENT_LOOP_SHORT` to Qwen3.6 instead, mint, then regenerate; you accept the eviction tax.

**If you choose A, nothing else is needed from you.** The three writes that follow are mine, in this order
(mint first so the policy is recorded before the config moves):
1. `python3 scripts/recompute_decision_summary.py --mint governance/mint_record_20261030.yaml` → preview; then `--apply`.
   The record must carry `id: D-3265` (next-free), `state: ACTIVE`, a `bugs:` list naming **BUG-1117**, and a `files:`
   list naming existing files (`governance/NOT-YET-EVALUATED-RESEARCH.md`, `config/hardware_profile.yaml`,
   `config/pipeline_config.yaml`, `config/model_assignments.yaml`). Fail-closed (D-2660): it refuses a skipped id, a
   missing bug, or a cited file that does not exist. **If the preview refuses, fix the cited bug/file — never bypass.**
2. `python3 scripts/hardware_calibrate.py --write` — expected: `brain/plan/analyze → Qwen3.6-35B-A3B-6bit`,
   `review → gpt-oss`, `code → Qwen3-Coder`, `classify → MiniCPM5-2B`, and `RESIDENCY 55.6 GiB of 31.0 usable`.
   **If the RESIDENCY line changes to a fit, the ontology gained a co-residency constraint — re-read §9m.4 item 3.**
3. `python3 pipeline/subagent_recipe.py --selftest` (8/8 — note the path: `pipeline/`, NOT `scripts/`) and
   `python3 scripts/hardware_calibrate.py --selftest` (15/15) → both green, then ONE delegate call naming
   `PLANNER_STRATEGY` to prove the route RESOLVES (a declared role with no exercised call is still a hypothesis,
   D-3036). If the recipe refuses the role, the role is not in `harness_roles` — do not "fix" it by letting the recipe
   name a model of its own (`role_model()` exists to make that impossible).

**STEP 2 (optional, cosmetic, owner-only):** the stale `DELEGATION STATUS` block at the top of `AGENTS.md` is still an
owner edit (append_only, D824); the correction is already in the appended block below it. No agent action needed.

## 6. NEXT CRITICAL STEPS (consequential order — each one unblocks the next)

1. **Owner picks Route A or B** (§5). Everything else is ordered behind it. *Highest leverage: it is the only step that
   converts a ratified capability into a resolvable route.*
2. **Land the route writes** (mint → allowlist/harness role → `--write` → exercise the call).
3. **Put co-residency into the resolver's objective** (BUG-1117 limb 3): declare `co_resident_with:` on hot-loop roles
   and render an EXCLUSION with its arithmetic, so the report can no longer recommend a portfolio it simultaneously
   reports as evicting. Without this, every future run re-emits "brain → Qwen3.6" and a human must veto it again.
4. **Commit the receipts** — 21 modified files carry today's evidence (162 eval rows, §9h–§9m, BUG-1114/1115/1116
   fixes) and are **uncommitted**. D-3036: an act that leaves no trace did not happen. Do this before the next
   measurement pass appends to `governance/model_eval_checkpoint.jsonl`.
5. **Un-saturate the planning fixture** (longer horizons, multi-step dependency, distractor) so plan-role accuracy can
   rank candidates at all — today Qwen3.6 / Qwen3.8 / Ornith are indistinguishable (0.9167 / 0.9167 / 0.8333–0.9167).
6. **Measure 131k context** — the `plan`/`analyze` `min_ctx: 131072` is declared for every candidate and metered for
   none (BUG-1033 applied to the context axis, not just to speed).
7. **Build a decision/strategy fixture** so "decision → gpt-oss" stops being a default and becomes a measured split
   (D-3036: a default is not a receipt).
8. **Reconcile the allowlist with the ontology** (§9m.4 item 6): the allowlist omits Qwen3.6 and includes
   Qwen3.8-27B-MLX-4bit, which the ontology gives `roles: []`. Two homes for one fact.
9. **T-187-style fixture for Qwen3-4B** (agentic/loop/toolcalling) — still unmeasured.

## 7. HIDDEN CONFLICTS FOUND THIS PASS (detail in §9m.4)

1. A face promoted to policy (governance illusion) — **now declared**, so the emptiness is machine-visible.
2. A ratified decision with no route — the one open item above.
3. A resolver objective that omits the deciding constraint (co-residency) — a drift generator until fixed.
4. Two quantities under one name "brain" (`roles.brain` vs `AGENT_LOOP_SHORT`) — always namespace it.
5. Two cold-load numbers: **6.24 s** = weight load (`agent_context.yaml#model_load_s`); **42–134 s** = TTFT on a cold
   model with an uncached prompt. Never quote one as the other.
6. Allowlist ↔ ontology disagree in both directions.
7. Uncommitted receipts (step 6.4).

## 8. KEY FACTS TO NOT RE-DERIVE

- **oMLX server**: `127.0.0.1:11435`, header `Authorization: Bearer sk-maxwell-local`.
- **Memory**: budget `48.7 GiB` (engine final_ceiling, DYNAMIC — BUG-1060), usable after gates **31.0 GiB**
  (= 48.7 × 0.8 − 8.0 KV reserve); policy ceiling `effective_residency_cap_gb: 54.0`. Do not conflate the three.
- **Weights on disk**: Qwen3.6 27.1, Qwen3-Coder 16.0, gpt-oss 11.2, Ornith-REAP 11.5, Qwen3.8-MTP4 15.2, MiniCPM 1.3.
- **MTP on M1 Max = net loss 0.55–0.91×** (native MTP is M5-TensorOps-only; `scripts/mtp_ab.py`). Any "50X"/"+34–58%"
  MTP speed is an M4/M5 vendor number.
- **lineage ≠ family**: Ornith is brand `ornith`, lineage `qwen` (qwen3_5_moe) → barred from R5 review while the
  generator is Qwen (BUG-1116, bar keyed on lineage, selftest 15/15).
- **gpt-oss-OptiQ-4bit** is the same base/size as the resident MXFP4-Q8; its benchmark is vs a uniform-4 strawman.
- **Qwen4 does not exist** in inventory; **Qwen3.8-27B KEEP** (its shards are symlink targets for MTP4 —
  `scripts/check_delete_target.py` refuses the delete).

## 9. FILES TOUCHED THIS PASS

- `governance/buglog.md` — **BUG-1117 added** (HIGH, OPEN): the face-with-no-reader + no-route + objective-gap defect.
- `governance/NOT-YET-EVALUATED-RESEARCH.md` — appended **§9m** (retraction of §9l.2, the route audit, Route A/B, six
  hidden conflicts). §9l.2 is **SUPERSEDED** by §9m.1; §9l.1/§9l.3/§9l.4 stand.
- `config/declaration_consumers.yaml` — **two declarations added** (no runtime effect): `hardware_profile.yaml` →
  its two real readers; `model_roles.yaml` → `consumers: []` + `exempt_reason`. Rail green: **13 homes / 16 edges**,
  and it now PRINTS "declared home config/model_roles.yaml has no consumer" on every run; selftest **13/13**.
- `governance/bug_status.json` / `.md` — re-derived (`python3 scripts/bug_status.py`): **OPEN 265 / CLOSED 695 of 960**,
  DIVERGENT 0. C15 threshold is 5 and is exceeded, so the open set is part of this handoff by rule; the machine list
  (`governance/bug_status.json`) is the register and is NOT inlined here — a hand-copied count is the BUG-342 class.
  `python3 scripts/check_bug_status.py` → `ok bug_status: register equals`.
- `scripts/gov_sync.py --apply` re-cut the 3 stale census lines after the bug append (the register changed, so the
  faces had to); then `--check` → **`ok gov-sync: 4 face(s) equal their re-derivation (1360 decisions / 960 bugs /
  64 open tasks)`**. The report-only notes it prints each run (D-3005/3006/3009/3010/3011 supersession links that
  resolve to no record; D-3075↔D-3074, D-3087↔D-3048, D-3261↔D-3146 partial supersessions) are PRE-EXISTING and are
  NOT caused by this pass — they are listed so the next session does not "discover" them again.
- Selftests run after every edit above: `hardware_calibrate --selftest` **15/15**, `pipeline/subagent_recipe.py
  --selftest` **8/8**, `check_declaration_consumers.py --selftest` **13/13**, `check_bug_status.py` **equals**.
- **Not touched, deliberately**: `config/model_roles.yaml` (no `--write`), `config/model_assignments.yaml`,
  `config/pipeline_config.yaml`, `config/hardware_profile.yaml`, `config/decisions.yaml` (no mint).
