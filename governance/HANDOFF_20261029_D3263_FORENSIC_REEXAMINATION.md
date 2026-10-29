# HANDOFF — 2026-10-29 — D-3263 FORENSIC RE-EXAMINATION (the proposed lane-split path, audited before implementation)

> Continue from here. Single source of truth for WHAT WAS FOUND and WHAT IS NEXT on the D-3263
> health-ladder lane split. Read the foot of AGENTS.md first (D-3260 / D-3262 / DELEGATE-002 blocks).
> This handoff SUPERSEDES the "next step 2" of `HANDOFF_20261029_D3263_LANE_SPLIT_MINTED_AND_NEXT.md`,
> which said "implement D-3263 lane split (code)" without the corrections below.

## SESSION UPDATE 2026-10-29 (~19:50) — D-3263 IMPLEMENTED

The corrected minimal plan is now LANDED and receipt-verified. Commits (all rails green):

- `9846654` — commit the R5 APPROVE traces for `61f27e4` (run_ladder scan_payload timings optional +
  test_ladder_receipt_spec round-trip) that had been left uncommitted by the prior exchange.
- `e065eb7` — **add the `health-quick` front-door lane to justfile + amend the D-3263 record.**

**What landed.** `health-quick` is an ADDITIVE inline recipe (NOT a rail_registry ladder): a curated
positive list of 10 gated rails — the banner-adjacent integrity/commit-frontier prefix
(`check_repo_integrity` ×2, `check_commit_frontier`, justfile self-parse, `guard_stacks_single_source`,
`check_commit_scope_guard`) + the `commit_boundary.must_contain` rails (`verify_recalibration_pins`,
`check_declaration_consumers`, and `check_r5_verdicts`/`check_session_plan` as `--selftest`, their only
non-commit variant). **Receipt: `just health-quick` → exit 0 in 8.74 s** (predicted ~8-10 s).

**Forensic corrections applied before commit (F-A..F-E):**
- **F-A — classification CONFIRMED.** The clean re-run receipt is 180 quick (≤5 s, 92.9 s) + 21 slow
  (>5 s, 544.8 s) = 201. The earlier "171/6/24" three-way split was stale; the D-3263 "180+21" text is correct.
- **F-B — no-receipt by design.** `health-quick` is NOT collected by run_ladder (`recipes:` stays
  `[health, health-deep]`), so it writes no `ladder_receipt` and never trips BUG-1021. Documented in the
  recipe comment.
- **F-C — duplication future-tax.** The whitelist copies rails from `health`; mitigated by a declared
  criterion (bounded + warm-stable + ≤5 s gated) in the comment. A future `check_rail_registry`-style
  subset/fastness check is the remedy if drift appears (deferred, not over-engineered).
- **F-D — `--staged` subtlety.** `must_contain` lists `--staged` rails; the two with a LIVE ladder variant
  run live, the two `--staged`-only (`check_r5_verdicts`, `check_session_plan`) run `--selftest`.
- **F-E — `files` overstatement fixed.** D-3263 `files` was `[run_ladder.py, justfile, rail_registry.yaml,
  rail_mutations.yaml]`; R3 touches **only `justfile`** (whitelist lives in the recipe body), so the record
  is now `files: [justfile]`, and the count was corrected "~15-20" → "~10", "~10-20 s" → "~8-10 s".

**Gov sync verified.** `gov_sync.py --check` → `ok ... 4 face(s) equal (1359 decisions / 952 bugs /
68 open tasks)` after the edits. §10e's "PARTIAL (D-3263 justfile/rail_registry/rail_mutations
restructure)" is now DONE — justfile landed, rail_registry/rail_mutations confirmed NO change needed.

**State transition + env verification (commit `9261bed`).** D-3263 `state` moved PLANNED→ACTIVE and an
implementation note appended to `rationale`; the first append had an unquoted `: ` in `(commits ...):` that
broke the YAML (`ScannerError` at line 36937), fixed by using ` - ` — `yaml.safe_load` now parses 1359
decisions. `gov_sync --apply` re-cut the three derived faces (open-row census 83→82 as D-3263 left the open
set) and journaled the writes. **Env question answered (receipts):** the owner's bare-shell
`which python3` → `/usr/bin/python3` (3.9.6, NO `yaml`) is EXPECTED and does NOT affect `just` — justfile
line 15 prepends `sh scripts/resolve_python.sh --dir` = `/Users/barn/miniforge3/bin` (rc=0, fail-closed
import proof) to PATH before any recipe runs, so `just health`/`health-quick` uses the canonical full-surface
interpreter. `just health-quick` → exit 0 in 8.94 s re-verified post-commit.

**REMAINING (unchanged from §10e).** gov_sync fail-closed lineage enforcement; BUG-432 (2 items);
BUG-832 monitor; 200-record cross-family relabel SOLO; C19 liveness audit; HF-cache dedup (~17 dirs / 86 GB);
benchmark 5 models (T-187 fixture).

## 0. Why this handoff exists

Per D-3260 ("an approval is a RE-EXAMINATION trigger, not an order") and D-3262 ("re-examination is
GENERAL — every un-implemented recommendation"), the D-3263 lane split was re-read against CURRENT state
before any implementation. The re-examination found **four defects** in the minted D-3263 record that would
have created future tax if implemented as written. Nothing was implemented. This handoff records the four
findings, the corrected minimal plan, and the exact prerequisite that unblocks it.

## 1. Ground truth verified this session (fresh readings, 2026-10-29 ~18:05)

- **Governance is GREEN and in sync.** `gov_sync.py --check` → `ok ... 4 face(s) equal (1359 decisions /
  952 bugs / 68 open tasks)`. `check_decision_membership.py` → `0 fault(s)`. `check_register_divergence.py`
  → `ok ... 0 declared divergence(s)`. `bug_status.json` → 952 ids, 262 open / 690 closed.
- **BUG-306 is CLOSED** and **BUG-487 is CLOSED** (the 2026-10-29 "RESOLVED" headings parse as closed —
  `CLOSE_WORDS` includes RESOLVED). **BUG-432 OPEN** (2 items remain: INSTANCE 2 owner question + unbuilt
  drop-in watcher). **BUG-832 OPEN** (switch-back gate re-grounded to D-3205 G1-G7; no mint — D-3038
  rejection recorded). **BUG-545 OPEN** (17 untracked rails). No misalignment: register matches prose.
- **The "~620 s / 201 rail" grounding is CONFIRMED** from the live receipt `temp/ladder_receipt.json`:
  `elapsed_seconds: 620.5`, `line_count: 201`, `state: finished`, `worst_rc: 0`, `recipe: health`,
  `measured_at: 2026-10-29T11:57:57+00:00`.
- **The "17 of 60 rails untracked" BUG-545 grounding is CONFIRMED and RECONCILED**: the `health` recipe has
  ~202 *declaring lines* (201 in the receipt), but only ~60 *distinct scripts* (`grep -oE 'scripts/[a-z0-9_/]*[.]py'
  justfile | sort -u`), of which 17 are untracked. The "60 rails" and "201 rails" are DIFFERENT units, not a
  contradiction.

## 2. THE FOUR DEFECTS (why D-3263 must NOT be implemented as written)

### F1 — STALE GROUNDING FACT: "the 300 s timeout" is not a declared Maxwell value
The D-3263 title/decision says "the 300 s timeout is a BUDGET MISMATCH". Grep across `config/*.yaml` finds
**no 300 s health-ladder timeout**. The DECLARED time budgets are:
- `config/agent_context.yaml#ratified.knobs.per_turn_budget_s: 90`
- `config/engine.yaml#…oneshot.default_timeout_s: 120`
- `config/engine.yaml#…oneshot.agent_timeout_s: 600`  (the only knob that earns minutes)
The "300 s" is most plausibly the AGENT HARNESS's shell-command budget (the goose `shell` tool default
timeout), NOT a Maxwell-declared setting. The CORE claim (620 s whole-set exceeds a budgeted check) is TRUE,
but the record should cite the correct budget, not a phantom "300 s". (D-3260/D-3262: a stale grounding fact
is a finding to report, never a reason to silently proceed.)

### F2 — OVER-ENGINEERED CLAUSE: "per-line budget of measured p99 + headroom"
There is **no per-line timing store**. `scripts/run_ladder.py` persists `faults[].seconds` ONLY for failing
lines; green-line timings are printed (`ok   <dt>s <line>`) and discarded. Building a per-line p99 store is
NEW machinery that does NOT address the actual constraint (the WHOLE run, 620 s, exceeds a budgeted turn —
a per-line budget cannot make a 620 s whole-set fit in 60 s). The corrected design DROPS the per-line p99
clause in favour of a **declared slow-rail exclusion list** (the few rails >5 s) plus a single whole-run
elapsed acknowledgement. (This is the "don't over-engineer" instruction applied.)

### F3 — LOOSE BUG-545 COUPLING: lane split ≠ git-tracking
D-3263's decision text says "Restructuring the rail set into lanes is the natural place to finish BUG-545".
BUG-545's remedy is **OWNER-HELD (D-381)**: bring the 17 untracked rails + 3 libraries + declarations into
COMMIT A. The lane split is about TIME (fast vs slow rails); BUG-545 is about GIT-TRACKING (tracked vs
untracked). They are ORTHOGONAL. The lane split can *require* the smoke lane's rails to be tracked (a rail
that reports untracked rails), but it does not itself git-add them. Keep them as two separate acts or the
next session will think the lane split closes BUG-545 when it does not.

### F4 — INCOMPLETE `files` LIST: `config/rail_registry.yaml` is omitted
D-3263 `files:` lists `[scripts/run_ladder.py, justfile, config/rail_mutations.yaml]`. The implementation
must ALSO touch `config/rail_registry.yaml`:
- `recipes: [health, health-deep]` — if `health` becomes smoke and `health-full` becomes the whole-set
  recipe that `--collect` targets, then `health-full` must be ADDED to `recipes` (today `health-full` is
  NOT a declared recipe — it is just `--collect health`, collecting the `health` recipe's own 201 lines).
- `ladder_receipt.recipe: health` — the receipt is a verdict ABOUT `health`; if `health` becomes smoke,
  the whole-set subject re-points to `health-full`. The `--banner health --full health-full`,
  `whole_set_entry()` derivation, and `cross_recipe_refusal()` (BUG-1021) machinery must all stay coherent.

## 3. THE CORRECTED MINIMAL PLAN (future-proof, not over-engineered)

Staged, additive-first:

1. **Extend the receipt to persist per-line timings for ALL lines** (green + fault), not only faults.
   `run_lines()` already measures `dt` per line; `scan_payload()` drops the green ones. Add a
   `line_timings` array (line → seconds) to the receipt, bump `RECEIPT_SCHEMA`, add a selftest control.
   This turns F2's "measured p99" from an unbuilt prerequisite into a built capability, and gives the
   fast/slow classification a DATA source instead of a guess.
2. **Run the measurement once** (the exact command in §5) to populate `line_timings` for all 201 rails.
   Classify: slow rails = the few >5 s (receipt already names candidates: check_store_columns ~24.7 s,
   reconcile ~16.5 s, gov_sync ~5.5 s). Everything else is smoke-eligible.
3. **Restructure the recipes** (only AFTER 1+2, and only with the owner confirming the corrected scope):
   - `health` → smoke: fast rails only (≤60 s core), still `--banner health --full health-full`.
   - `health-full` → whole-set: the 201 rails move inline HERE (not in `health`); `--collect health-full`.
   - `health-deep` → nightly: `health-full` + `check_tests.py --check --strict` (unchanged semantics).
   - Update `config/rail_registry.yaml#recipes` (add `health-full`) and `#ladder_receipt.recipe`
     (`health` → `health-full`); verify the BUG-1021 cross-recipe refusal and `whole_set_entry` still hold.
4. **Correct the D-3263 record grounding** (F1/F2/F4) — an owner-approved amendment to the PLANNED record's
   `decision` text + `files` list — before flipping it to IMPLEMENTED.

## 4. Remaining NEXT-CRITICAL STEPS (consequential order — re-examine each per D-3262)

1. **D-3263 corrected implementation** (the plan in §3). Top lever: fast `just health` terminates a budgeted
   owner check; today the whole-set is 620 s.
2. **`gov_sync.py` supersedes lineage check** — the notes are already emitted report-only
   (`D-3005/3006/3009/3010/3011` non-ID prose supersessions; `D-3075→D-3074`, `D-3087→D-3048`,
   `D-3261→D-3146` superseded-but-ACTIVE pairs). Task: add a fail-closed check for NEW non-ID supersedes /
   NEW non-declared still-ACTIVE pairs, with a grandfathered allowlist in config; DO NOT retrofit the 7
   grandfathered prose entries.
3. **BUG-432 remaining 2 items** (INSTANCE 2 owner question; unbuilt drop-in watcher rail 5(b)).
4. **BUG-832 switch-back** — no new mint; monitor D-3205 G1-G7 + the local-candidate gates.
5. **200-record cross-family relabel pass SOLO** (BUG-263 full-close evidence) → then lower `chronic_open`
   ceiling 11 → 10.
6. **C19 liveness audit** of ~35 deepseek-referencing scripts; lance dead ones via
   `pipeline/safe_delete.py`, never mass-delete.
7. **Dedup 6 HF-cache shadow model paths** after `du -sh`; remove via engine path, never hand-edit
   `config/engine.yaml`.
8. **Benchmark the 5 UNVERIFIED models** (T-187 device-matched fixture) before any download/delete.

## 5. Manual / noob-proof commands (copy-paste, run in repo root)

- **The measurement that unblocks D-3263** (620 s wall-clock; run detached, capture timings):
  `.venv_laya/bin/python scripts/run_ladder.py --collect health > temp/health_timings.txt 2>&1`
  then read per-line timings with: `grep -E '^\s+ok\s+[0-9]' temp/health_timings.txt | sort -t's' -k2 -rn | head -20`
  (the slow rails sort to the top). Expected: ~201 `ok` lines; the top few are the slow-rail candidates.
- **Verify governance green** (expected `ok`, RC=0):
  `.venv_laya/bin/python scripts/gov_sync.py --check`
- **Verify citation rail** (expected `0 fault(s)`, RC=0):
  `.venv_laya/bin/python scripts/check_decision_membership.py`
- **Read the live whole-set receipt**:
  `.venv_laya/bin/python -c "import json;d=json.load(open('temp/ladder_receipt.json'));print(d['elapsed_seconds'],d['line_count'],d['state'],d['worst_rc'])"`

## 6. Virtualenv split (do not conflate)

- `.venv_laya` → `yaml`, NOT `requests` (gov_sync, bug_status, run_ladder, check_decision_membership).
- `.venv_pplx` → `requests` + `yaml` (pipe_stage_probe and any OMLX HTTP call).

## 7. Ground-truth corrections still in force (from prior handoff, still true)

- 11435 is NOT broken; gpt-oss IS resident (12.23 GB). Auth: `Authorization: Bearer sk-maxwell-local`.
- DELEGATE-002 superseded (BUG-890): Qwen3-Coder drives loops, just slow. Fastest: MiniCPM5-2B (2.1 s),
  Ornith-1.5-9B (11.5 s). Phi-4-mini NEVER for tool loops.
- Port split: 11434 = Ollama embeddings only; 11435 = OMLX LLM.
- D-3035 is a model-store sweep, NOT a ladder owner (D-2680 is). Any "ladder budget" cite of D-3035 is stale.

## 8. SESSION UPDATE 2026-10-29 ~19:05 (this session's resolutions)

### 8a. DELEGATE FAILURE — ROOT CAUSE DIAGNOSED (was the blocker; now resolved)

The R5 review delegation failed NOT because the task is impossible, but because the delegate was routed to
**gemma-4-E4B-it-MLX-4bit**. Live server.log evidence (lines ~3918-4119, 2026-10-29 18:50-18:52):
- gemma-4-E4B is a 4B "E4B" model with `max_tokens=3266` (output cap) and `thinking_default=false`.
- The log shows it FLAILING in a loop: prompt ballooning 18,512 → 21,742 tokens while emitting alternating
  98-token (thinking) / 16-token (answer) completions, `finish_reason=stop`, never producing a review.
- BUG-265 (config/bench_preflight.yaml:67): "gemma-4-E4B answers with NATIVE tool calls
  (finish_reason=tool_calls, content='')" — the delegate loop gets empty content.
- The routing was ALREADY documented as REFUTED (agent_context.yaml:623-629: "gemma-4-E4B was routed
  [as agent_loop] ... REFUTED 2026-10-27"). It was a ROUTING ERROR, not a model-capability gap.

### 8b. DOWNLOAD VERDICT — NO, do NOT download Qwen3.6-35B / Gemma 4 26B / LFM2.5-24B

The deep-tier verifier was ALREADY RESIDENT: `gpt-oss-20b-MXFP4-Q8` (loaded=true, 12.23 GB in RAM,
131072 ctx / 32768 output). Bigger models are ALREADY ON DISK:
- Qwen3.5-35B-A3B-6bit (downloaded, not yet OMLX-registered)
- Qwen2.5-Coder-32B-4bit (downloaded), LFM2-8B-A1B-4bit (downloaded)
- Qwen3-Coder-30B-A3B-Instruct-MLX-4bit (registered, 18 GB, 30B MoE)
- Ornith-1.5-35B-A3B-REAP-19B (registered, 13 GB), Qwen3.8-27B-MLX-4bit (registered, 16.8 GB)

The three candidates are all marginal-vs-what-you-have (3.6≈3.5 you already downloaded; 26B dense is a
RAM hit with no gain over gpt-oss-20b; LFM2.5-24B is lateral). The bottleneck was ROUTING, not capability.

### 8c. R5 REVIEW — DONE, APPROVE, COMMITTED

The corrected run_ladder.py change (corrected plan §3 step 1) is DONE and committed **c312edc**:
`run_ladder: persist per-line timing for every declaring line (D-3263 F2, RECEIPT_SCHEMA 3; gpt-oss-20b R5 APPROVE)`.
R5 cross-family verdict from gpt-oss-20b-MXFP4-Q8 recorded in governance/r5_reviews.jsonl
(sha256_16=4558586a35999559, APPROVE, confidence 1.0). All commit-boundary rails green (repo-integrity,
recalibration pins, declaration consumers, R5 commit rail, session plan). Selftest 46/46.

### 8d. TWO MORE DEFECTS (F5, F6) — found while implementing, NOT in the minted record

- **F5 (BUG-1021 specific)**: re-pointing `ladder_receipt.recipe` health→health-full will make the FIRST
  health-full `--collect` write trip `cross_recipe_refusal()` (run_ladder.py:523) because the existing
  receipt records `recipe: health`. The receipt has ONE home and ONE recipe subject; a cross-recipe
  replace is REFUSED at write time. Migration must delete/age the existing receipt first (or the owner
  must confirm the cross-recipe intent), not silently re-point.
- **F6 (smoke-lane math)**: the whole set is 620.5 s / 201 lines = 3.09 s/line AVERAGE. Only 3 known slow
  rails sum 46.7 s; excluding them leaves 573.8 s / 198 lines — still ~10× a ≤60 s smoke lane. A smoke lane
  CANNOT be built by excluding "a few >5 s rails"; it needs a WHITELIST of fast rails (the corrected plan's
  "fast rails only" must be read as an explicit membership list, not a slow-rail exclusion).

### 8e. ENV NOTE — requests installed into .venv_laya (diverges from §6 split)

The R5 gate's reviewer (scripts/r5_code_review.py → tools/model_eval_suite.py) imports `requests`, which
§6 said lives in `.venv_pplx` only. To unblock the gate this session, `requests==2.34.2` was pip-installed
into `.venv_laya`. It is a declared dependency (requirements.txt:17) and harmless, but §6's "yaml NOT
requests" note is now stale. Next session: either run the gate under `.venv_pplx`, or update §6.

### 8f. REMAINING (updated consequential order)

1. Run the measurement ONCE to populate line_seconds (now that RECEIPT_SCHEMA 3 is committed):
   `.venv_laya/bin/python scripts/run_ladder.py --collect health` (~620 s, detached) — then the fast/slow
   classification has DATA, not a guess (§5).
2. Design the smoke WHITELIST (F6), then restructure recipes + rail_registry with the BUG-1021 migration
   handled (F5) — owner-confirm scope first (D-3260/D-3262).
3. Owner-approved amendment to D-3263 record grounding (F1/F2/F4/F5/F6) before flipping to IMPLEMENTED.
4. Then resume §4 steps 2-8 unchanged.

## 9. SESSION UPDATE 2026-10-29 ~19:15 (model-inventory correction + measurement launched)

### 9a. MODEL-INVENTORY CORRECTION — §8b's inventory was WRONG (D-3034 resolution)

`ls ~/.omlx/models` = **9 models only**. `du -sh ~/.cache/huggingface/hub` = **86 GB (~17 dirs)**.
**NOT on this machine:** `Qwen3.6-35B-A3B`, `LFM2-8B-A1B`, `Qwen3.5-35B-A3B-6bit`, `Qwen2.5-Coder-32B-4bit`.
§8b's claim "Qwen3.5-35B-A3B-6bit (downloaded)" is FALSE — never downloaded. The no-download verdict may
still hold (gpt-oss-20b is resident and sufficient), but its cited reason is stale (D-3260: report, don't proceed).
**Actually on disk:**
- `~/.omlx/models` (9 registered): MiniCPM5-2B-MLX, Ornith-1.5-35B-A3B-REAP-19B, Ornith-1.5-9B-MLX-8bit,
  Phi-4-mini-instruct-8bit, Qwen3-Coder-30B-A3B-Instruct-MLX-4bit, Qwen3.8-27B-MLX-4bit,
  Qwen3.8-27B-MTP4, gemma-4-E4B-it-MLX-4bit, gpt-oss-20b-MXFP4-Q8.
- HF cache (86 GB, UNREGISTERED): Qwen3.6-27B-MLX-4bit/8bit, Qwen3.8-27B (4/5/6/8bit),
  Qwen3.8-23B-Mini-Me-4bit, Qwen3.8-9B variants, Qwen3.5-9B (4/8bit), + the 6 shadow dupes.
Resident trio (3 loaded, 24.1 GB of 46 GB ceiling): Phi-4-mini, gemma-4-E4B, gpt-oss-20b.
Registered-but-unloaded-and-UNVERIFIED (the real "rest" the owner asks about):
  Qwen3.8-MTP4, Qwen3.8-MLX-4bit, Ornith-1.5-35B-A3B-REAP-19B, gemma-4-12B (shadow), clef-flash (shadow).

### 9b. WHY NOT "UTILIZE THE REST" FOR PARALLEL TASKS — three binding constraints

1. RAM ceiling 46 GB vs 24.1 GB used. Loading Qwen3.8-27B (16.8 GB) + Ornith-1.5-35B (13 GB) evicts the
   R5 verifier gpt-oss-20b (12.23 GB). Parallel loading ≠ free parallelism.
2. D-3161/D-3036: unverified = hypothesis, never a routing role. No role without a T-187 receipt.
3. The measured loop drivers are ALREADY fast: MiniCPM5-2B (2.1 s), Ornith-1.5-9B (11.5 s). A 27B/35B MoE
   is not faster, only bigger. Parallel fan-out uses the FAST models; the big unmeasured ones must earn a
   role via the benchmark (item 8) — that is the D-3161 "best-in-class-by-default" obligation.

### 9c. MEASUREMENT ENV DEFECT — §5/§8f.1 manual command was missing the PATH prefix

run_ladder.py invokes rails via `subprocess.run(line, shell=True)` (line 254) → inherits PATH. Bare `python3`
in the rails resolves to `/usr/bin/python3` (3.9, NO yaml) in a bare shell → every yaml rail faults
(`ModuleNotFoundError: No module named 'yaml'`) in 0.1 s. §5/§8f.1 omitted the PATH prefix, so a naive
copy-paste yields false FAULTs, not timings. CORRECT command (PATH first):

```
PATH="$PWD/.venv_laya/bin:$PATH" nohup .venv_laya/bin/python scripts/run_ladder.py --collect health > temp/health_timings.txt 2>&1 &
```

Re-launched with this prefix (PID 51817): 0 yaml faults, real timings (check_commit_frontier 5.5 s,
check_repo_integrity 0.9 s). ETA ~620 s. Read results when done:
`grep -E '^\s+ok\s+[0-9]' temp/health_timings.txt | sort -t's' -k2 -rn | head -20` (slow rails sort to top).

### 9d. PRIOR-QUERY STATUS (correcting the stale "pending" list)

DONE — BUG-1108 flip (48826a7); BUG-263 close 12/12 (dea50e5); BUG-306/BUG-487 close (b46b258);
gov_sync lineage check report-only (d557bf7); D-3263 mint (7b505ed); run_ladder per-line timing F2 (c312edc).
PENDING — D-3263 justfile/rail_registry/rail_mutations restructure (owner-gated + measurement-blocked);
gov_sync fail-closed lineage enforcement; BUG-432 (2 items); BUG-832 (monitor); 200-record relabel SOLO;
C19 liveness audit; HF-cache dedup (now known ~17 dirs / 86 GB, NOT "6 shadows"); benchmark 5 models (T-187).

## 10. SESSION UPDATE 2026-10-29 ~19:35 (measurement in progress; dominant-rail finding + prior-query verification)

### 10a. MEASUREMENT STATUS — NOT finished; it surfaced the single dominant rail
The §9c run (PID 51819) is STILL running, currently inside `python3 scripts/lib/yaml_guard.py --check` at
~99 % CPU for 10+ min. Root cause (read, not guessed): `source_digest()` moved, so the BUG-954 memo
(`temp/yaml_guard_memo.json`, 682 entries from 6 prior digest generations) MISSES for the current digest
(verified: config/decisions.yaml, task_register.yaml, rail_registry.yaml all MISS under the current
`1609799f…` digest). The cold re-scan is the KNOWN BUG-954 baseline (~491 s of a 1048 s whole-set). NOT a
hang — it completes. §9c's "ETA ~620 s" is WRONG for a cold run: real wall-clock ≈ 1100 s (18 min). The
620.5 s receipt (11:57) was a WARM-memo run.

### 10b. F7 — yaml_guard --check is THE dominant rail; smoke must exclude it (not merely "slow")
Measured cold cost ~490 s (the single largest line in the ladder); warm cost 0.823 s (BUG-954 receipt,
commit a14f7b8). Slow rails >5 s captured SO FAR (before yaml_guard even reports): model_store_census
35.8 s, model_store_sweep --plan 31.3 s, census --selftest 22.1 s, normalise_corpus_names --census 20.1 s,
check_agent_surface 18.1/16.8 s, check_bug_recall 14.6 s, gov_sync 9.0 s. F6's "exclude a few >5 s" is
confirmed insufficient: the slow set is LARGE and yaml_guard alone is ~490 s cold.

### 10c. F8 — the memo digest is fragile (future tax)
`source_digest() = sha256(yaml_guard.py bytes + PyYAML version)`. ANY edit to yaml_guard.py (even a
comment) OR running under a venv with a different PyYAML invalidates all 113 verdicts → full ~490 s
re-scan. Consequence for the lane split: yaml_guard belongs in health-full/health-deep (nightly), NOT
smoke, precisely because its cold cost is unbounded-by-warmth. The write-time guard `assert_yaml` still
catches every NEW dup-key on every write, so excluding the scan from smoke is SAFE — the scan is a sweep,
not the primary defense (D-2646 one-rule-one-home is preserved).

### 10d. F9 — RECEIPT_SCHEMA 3 line_seconds is memo-warmth-DEPENDENT
The per-line timings being captured now record yaml_guard at ~490 s (cold), but the SAME line reads 0.823 s
warm. A fast/slow classification built on one cold run would misclassify yaml_guard. The smoke-whitelist
criterion must be "bounded AND warm-stable AND fast" — NOT "seconds in this run". yaml_guard fails
warm-stability (490 ↔ 0.8 s), so it is full-lane regardless of the measurement number.

### 10e. PRIOR-QUERY VERIFICATION — definitive
DONE: BUG-1108 flip (48826a7); **"4 re-examined recommendations" = BUG-306 / BUG-487 / BUG-832 / BUG-263,
re-examined in b46b258** (close 306/487, re-ground 832 gate, widen 263 plan); run_ladder F2 per-line timing
(c312edc); gov_sync lineage report-only (d557bf7); D-3263 mint (7b505ed).
PARTIAL (owner-gated + measurement-blocked): D-3263 justfile/rail_registry/rail_mutations restructure.
PENDING (unchanged): gov_sync fail-closed lineage enforcement; BUG-432 (2 items); BUG-832 monitor;
200-record cross-family relabel SOLO; C19 liveness audit; HF-cache dedup (~17 dirs / 86 GB); benchmark 5
models (T-187 fixture).
