# HANDOFF — 2026-10-29 (session 2 of 3) — GOVERNANCE AUDIT + D-3262 GENERALIZATION + RESEARCH REGISTER

> Continue from here in the next session. This is the single source of truth for what was done, what is grounded,
> and what is next. Read the foot of AGENTS.md (D-3260 + D-3262 blocks) before resuming.

## 0. What landed this session (commit c82bbe6)

1. **D-3262 minted** (config/decisions.yaml, ACTIVE, GOVERNANCE/APPROVAL DISCIPLINE): re-examination is a GENERAL
   trigger over EVERY un-implemented recommendation, NOT only the five owner-word approvals. It does NOT supersede
   D-3260 (which remains the parent). Representative bug: BUG-306 (first in consequential order, not a fix).
2. **AGENTS.md working-rule block appended** (append-only, D-824) — the D-3262 generalisation, mirroring D-3260.
3. **Research register updated**: `governance/NOT-YET-EVALUATED-RESEARCH.md` — "last synced" 2026-10-17 → 2026-10-29,
   and a new dated section "2026-10-29 — GROUNDED LOCAL-LLM INVENTORY (17 → 11 unique + 6 HF-cache shadows)".
4. **Faces re-cut** via `gov_sync.py --apply`; `--check` GREEN: 1358 decisions / 951 bugs / 68 open tasks, 4 faces equal.
5. **Uncommitted (session-plan rail, do NOT commit)**: `governance/pipe_stage_probe_checkpoint.jsonl` (outside may_touch).

## 1. Answers to this session's questions (grounded, not assumed)

### Q1 — Is governance correctly updating the bugs fixed in the last 2 sessions?
**YES at the mechanical level.** Verified: `gov_sync --check` = 4 faces equal (0 divergence); `bug_status.py` =
OPEN 265 / CLOSED 686 / DIVERGENT 0. Recently closed bugs are correctly closed in BOTH register (buglog.md) and
faces: BUG-263 (FIXED), BUG-949 (CLOSED), BUG-481 (RESOLVED), BUG-873 (CLOSED), BUG-872 (CLOSED), BUG-1084 (RESOLVED).
No task blocks on a now-closed bug (MASTER-TASK-REGISTER.md and config/task_register.yaml reference closed bugs only
historically). BUG-890 correctly stays OPEN ("ADDRESSED" is not a closure word; the AGENTS.md superseding block exists
but the stale head-line is append-only protected and still there).

### Q1b — Conflicts / gaps / blindspots / misalignments found (with root cause)
**Blindspot 1 (root cause = polymorphic field + mint-only validation):** the `supersedes` field carries TWO meanings
— a decision-ID (list or scalar) AND prose strings (7 decisions: D-2104, D-3005, D-3006, D-3009, D-3010, D-3011,
D-3075). `scripts/recompute_decision_summary.py#_supersedes_list` accepts "a scalar or a list", and `lineage_problems`
normalizes each entry as a decision-ID — so prose entries are invisible/unresolvable. Crucially **`gov_sync.py` has
ZERO `supersedes`/lineage handling**, and lineage validation runs **only at mint time**, never as a whole-register
check. So 270 supersede edges (≈250 of them prose-string chars being misread) are never audited. Severity: LOW — no
decision is actually wrong, but the field is unguarded.
**Blindspot 2 (same root cause):** D-3261 (RESOLVED) `supersedes: [D-3146]` while D-3146 remains ACTIVE. Under the
register's "one bug, one in-force owner" model this is CORRECT (D-3261 retires only D-3146's *ownership of BUG-263*;
D-3146 still owns 9 other bugs), but the field cannot express "partial supersede" vs "full supersede", and nothing
checks "superseded target still ACTIVE". Pre-existing instance: D-3087 (ACTIVE) `supersedes` D-3048 (still ACTIVE).
**Blindspot 3 (minor drift):** the research register's "last synced" stamp had gone stale (2026-10-17 while 10-25 and
10-27 sections existed) — fixed this session.

**Proposed minimal fix (a NEXT step, not done):** add a whole-register lineage sanity check to `gov_sync.py` (walk
`supersedes` edges: (a) flag non-ID entries, (b) report "superseded-but-still-ACTIVE" pairs). Document the field as
"ID-list for lineage; prose goes in `decision` text, never `supersedes`." Do NOT retrofit the 7 prose entries (they
are grandfathered append-only history).

### Q2 — Re-examination is GENERAL, not just the 5.
**Codified this session (D-3262 + AGENTS.md block).** The rule now reads: any advice given but not yet
ratified/implemented ("sitting on it") is re-examined against CURRENT state at implementation time; a stale grounding
fact or a better solution is reported to the owner BEFORE implementing.

### Q3 — Is there a designated doc for market research? Did I add the prior findings?
**Designated doc = `governance/NOT-YET-EVALUATED-RESEARCH.md`** (opened 2026-08-09, self-described "A LIVE register";
P1–P3 rows + "Already Evaluated & Rejected" + "Implementation Log" + dated evaluation sections). There is NO single
line naming it "THE designated doc" — the authority is implicit (it is the only register that holds the ADOPT/ADAPT/
REFERENCE/WATCH/SKIP verdicts). The ~20 `governance/MARKET_RESEARCH_*.md` files are one-off passes; the register is the
home that survives. **The 2026-10-29 LLM inventory was NOT yet in the register — added this session** (see §0).

### Q4 — Are we using a "decision model" (like laya) for everyday governance / self-learning? Should we?
**We are NOT using any LLM decision model in everyday governance.** The governance rails are DETERMINISTIC scripts
(gov_sync.py, bug_status.py, recompute_decision_summary.py, r5_review_gate.py, check_bug_recall.py) — this is correct
for a temp=0.0, generator≠verifier, drift-proof system. The only LLM in the governance loop is **gpt-oss-20b as the R5
deep-tier verifier** (advisory APPROVE, never auto-applied) — that IS the "decision model", and it is already wired.
**`laya`** (`convaiinnovations/laya`, ~421M typed-decision/RL bundle, `config/bakeoff_laya.yaml`) is `enabled:false`,
`adoption:false`, benchmark-only-advisory, and its adoption bar (D-300: ≥5.0pp error-rate gain on the frozen ruler at
equal-or-lower abstention, blocked on F-11 second coder) is **UNMET**. **Do NOT wire laya (or any LLM) into the
governance rail loop** — injecting an LLM into the layer that must be drift-proof would create exactly the slop/drift
the owner wants prevented. **The higher-leverage path to "more proactive + self-learning" is NOT a new model — it is
closing three measured gaps:** (1) the ad-hoc inbox→triage→register intake script (handoff §13.4); (2) the
DECISION→CONFIG→RAIL→RECEIPT loop template; (3) the `just ask` retrieve-cite-refuse gap (already logged in
NOT-YET-EVALUATED-RESEARCH as "GAP MEASURED, NOT YET CLOSED").

### Q5 — Is there a non-utilisable LLM worth downloading to parallelise subagent work?
**No.** The grounded inventory (17 → 11 unique) already found no download warranted this cycle. Community
benchmarks/notes are HYPOTHESES (D-3036), not evidence. The two most-touted external candidates were already REFUSED
with measured reasons: Flint (R-14, temp-1.0/grammar/engine-M4+ conflicts) and Saluki (R-15, 2-bit costs the exposed
axis). The correct next move is to benchmark the **5 local UNVERIFIED models** (Qwen3.8-MTP4, Qwen3.8-MLX-4bit,
Ornith-1.5-35B-A3B-REAP-19B, gemma-4-12B-it-MLX-4bit, clef-flash-4bit) with a T-187 device-matched fixture BEFORE any
download/delete decision.

## 2. NEXT CRITICAL STEPS (consequential order)

1. **Implement the 5 re-examined recommendations** — each re-examined per D-3262 before implementing, in order:
   BUG-306 (terminal pivot close) → BUG-432 (pin rev-2 sha+mtime) → BUG-487 (ratify stage4_merge+stage5_verify
   owner-gated exemptions) → BUG-832 (DeepSeek-brain shrink-only per-role retirement-gate decision) → D-3035 (split
   health ladder smoke/full/deep).
2. **Run the 200-record cross-family relabel pass SOLO** (no other oMLX consumer, BUG-255 eviction) — remaining
   BUG-263 full-close evidence; then lower `chronic_open` ceiling 11→10.
3. **C19 liveness audit** of the ~35 deepseek-referencing scripts (grep found ~35, not the 9 handoff §13.7 claimed);
   lance dead ones via `pipeline/safe_delete.py`, never mass-delete.
4. **Dedup the 6 HF-cache shadow model paths** — `du -sh` confirm first, remove via engine path, never hand-edit
   `config/engine.yaml`.
5. **Benchmark the 5 UNVERIFIED models** (T-187 fixture) before any download/delete.
6. **NEW — fix the `supersedes` blindspot** (§Q1b): add a whole-register lineage check to `gov_sync.py`; document the
   field as ID-list-only.
7. Minor: `pipe_stage_probe._db_rows()` lacks ORDER BY → "first 12" is non-deterministic, `done_keys()` resume unreliable.

## 3. Manual / noob-proof commands (copy-paste)

- Re-verify governance green: `.venv_laya/bin/python scripts/gov_sync.py --check`
- Re-run the 200-record relabel solo: `.venv_pplx/bin/python scripts/pipe_stage_probe.py --stages s2_relabel --limit 200`
  (use `.venv_pplx`, NOT `.venv_laya`, for `requests`; run with NO other oMLX consumer active).
- Mint a decision: write `temp/mint_DXXXX.json` → `.venv_laya/bin/python scripts/recompute_decision_summary.py --mint temp/mint_DXXXX.json` (preview) → `--apply`.
- Verify the LLM residency: `curl -s -H "Authorization: Bearer sk-maxwell-local" http://localhost:11435/v1/models/status` (HTTP 200 with header; 401 without).

## 4. Virtualenv split (do not conflate)
- `.venv_laya` → has `yaml`, NOT `requests` (use for gov_sync, bug_status, recompute_decision_summary, check_config_defaults).
- `.venv_pplx` → has `requests` + `yaml` (use for pipe_stage_probe and any OMLX HTTP call).

## 5. Ground truth corrections carried forward
- 11435 is NOT broken; gpt-oss IS resident (12.23 GB). The old handoff §13.7 ("not resident / 401") was stale.
- DELEGATE-002 collapse is superseded (BUG-890): Qwen3-Coder-30B drives loops correctly, just slow (79.9 s/3 calls).
  Fastest loop drivers: MiniCPM5-2B (2.1 s), Ornith-1.5-9B (11.5 s). Phi-4-mini NEVER for tool loops.
- Port split: 11434 = Ollama embeddings only; 11435 = OMLX LLM.
