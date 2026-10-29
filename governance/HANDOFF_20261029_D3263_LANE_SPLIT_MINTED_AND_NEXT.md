# HANDOFF — 2026-10-29 (session 3 of 3) — D-3263 LANE-SPLIT MINTED + BUG-240 HEADING REGISTERED

> Continue from here in the next session. Single source of truth for what landed, what is grounded, and what is next.
> Read the foot of AGENTS.md first: the D-3260 (re-examine before implement) and D-3262 (re-examination is GENERAL)
> blocks, plus the DELEGATE-002 superseded block (Qwen3-Coder drives loops, just slow).

## 0. What landed this session — commit `7b505ed`

`governance: mint D-3263 (health-ladder smoke/full/deep lane split) + register BUG-240 heading (fix D-3261 dangling BUG citation); sync faces`

1. **D-3263 minted** (`config/decisions.yaml`, `PLANNED`, `governance`). SPLITS the health ladder into smoke / full /
   deep lanes. `bugs: [BUG-545]`; `files: [scripts/run_ladder.py, justfile, config/rail_mutations.yaml]`.
   **Does NOT supersede D-2680** (D-2680 is the ladder/whole-set owner and is KEPT; D-3263 adds lane structure on top).
   The `just health` ~620 s whole-set run is a BUDGET MISMATCH against the 300 s timeout, not a fault.
2. **BUG-240 canonical heading minted** (`governance/buglog.md`, `## BUG-240 (FIXED, 2026-09-11, D2612)`). Resolves the
   pre-existing dangling citation `D3261 cites BUG-240` that made `check_decision_membership.py` exit rc=1. BUG-240 was
   real + already closed via D2612 but existed only as a hand-index bullet, never a `##`/`###` heading, so the resolver
   and `bug_status.py` could not see it. Minted a heading (not an edit of D-3261's append-only prose, not a token drop).
3. **Three handoffs re-pointed** `D-3035 → D-3263` (7 citations total) — D-3035 is a model-store sweep, NOT the ladder
   owner:
   - `HANDOFF_20261029_BUG263_VERIFIED_AND_NEXT.md` (2 spots: impl table row + list item)
   - `HANDOFF_20261029_BUG_RECALL_AND_CHRONIC_DEBT.md` (4 spots: lines ~209/213/276/356)
   - `HANDOFF_20261029_GOV_AUDIT_AND_D3262.md` (1 spot: next-critical-steps list)
4. **Faces re-cut** via `gov_sync.py --apply` and `bug_status.py`: register truth is now **1359 decisions / 952 bugs
   (263 open / 689 closed; highest OPEN = BUG-1108) / 68 open tasks**.

All pre-commit rails passed: session-plan (12 staged paths, all in may_touch), R5 (0 deep-tier files), repo-integrity,
recalibration pins, declaration-consumers. Working tree clean after commit.

## 1. Ground truth carried forward (do not re-litigate)

- **D-3035 is a STORE / INTEGRITY model-store sweep, NOT a ladder owner.** The ladder/whole-set owner is **D-2680**
  (kept, not superseded). Any handoff still citing D-3035 for "ladder budget / lane split" is STALE → D-3263.
- **Citation grammar: one heading grammar, one home (BUG-428).** `scripts/bug_status.py` `HEADER_RE =
  ^#{2,3}\s+(BUG-\d+)\b[\s:—‑-]*(.*)$`; status slot = leading parenthetical first, then first segment, then first word
  after colon, then trailing parenthetical. A BUG- token cited in a decision record must resolve to a `##`/`###` buglog
  heading, else it is a dangling declaration (D-3034).
- **BUG-240** was closed 2026-09-11 via D2612 (joint-vote DeepSeek empty-content retry). It was invisible because it
  had no heading. Now headed + in the closed register (closed_n 688 → 689, total 951 → 952).

## 2. Current verified state (fresh runs this session, 2026-10-29 ~17:52)

- `check_decision_membership.py` → **RC=0**, `0 fault(s)` across 424 log-named / 1359 top-level / 4 pinned orphans.
- `gov_sync.py --check` → **RC=0**, `4 face(s) equal (1359 decisions / 952 bugs / 68 open tasks)`.
- `config/decisions_policy.yaml#citation`: `report_only: false` **and** `bug_task_report_only: false` — **all three
  citation families (D- / BUG- / T-) are now FATAL** and currently clean (0 dangling). The citation-grammar closure
  (BUG-1108) is machine-complete.
- Report-only supersession lineage notes remain and are NOT conflicts (declared partial supersessions): D-3005/3006/
  3009/3010/3011 prose supersessions; D-3075→D-3074, D-3087→D-3048, D-3261→D-3146 still-ACTIVE partial supersessions.

## 3. NEXT CRITICAL STEPS (consequential order — re-examine each per D-3262 before implementing)

1. **Reconcile BUG-1108 heading (OPEN → FIXED/CLOSED).** The machine resolution is complete (`bug_task_report_only:
   false` + 0 dangling after this session's BUG-240 mint), but the heading still reads `OPEN 2026-10-28` and its last
   paragraph says the BUG-/T- flip is "the NEXT owner-gated act". Verify the owner sign-off for the BUG-/T- flip is on
   record, then append a final paragraph and flip the heading (moves the highest-OPEN bug to closed; open_n 263 → 262).
   **This is the top lever** because it closes the citation-grammar class end-to-end and lets the census stop reporting
   a completed bug as the highest-open one.
2. **Implement D-3263 lane split (code).** `scripts/run_ladder.py` + `justfile` + `config/rail_mutations.yaml` —
   `health` (smoke, ≤60 s core) / `health-full` (whole-set, per-line budget = measured p99 + headroom, not flat 300 s) /
   `health-deep` (nightly pytest + strict ceiling). Also finishes BUG-545 (17/60 rails untracked by git).
3. **Remaining 4 re-examined recommendations (D-3260/D-3262)** — re-check CURRENT state of each before implementing:
   BUG-306 (terminal pivot close, currently BLOCKED on a second human) → BUG-432 (pin rev-2 sha+mtime, OPEN HIGH) →
   BUG-487 (ratify stage4_merge+stage5_verify owner-gated exemptions, OPEN owner-gate) → BUG-832 (DeepSeek-brain
   shrink-only per-role retirement gate, OPEN MED).
4. **`gov_sync.py` supersedes blindspot** (from §Q1b of the prior handoff): add a whole-register lineage check — flag
   non-ID `supersedes` entries and "superseded-but-still-ACTIVE" pairs; document the field as ID-list-only. Do NOT
   retrofit the 7 grandfathered prose entries.
5. **200-record cross-family relabel pass SOLO** (no other oMLX consumer, BUG-255 eviction) — remaining BUG-263
   full-close evidence; then lower `chronic_open` ceiling 11 → 10.
6. **C19 liveness audit** of the ~35 deepseek-referencing scripts (grep found ~35, not the 9 the old handoff claimed);
   lance dead ones via `pipeline/safe_delete.py`, never mass-delete.
7. **Dedup the 6 HF-cache shadow model paths** — `du -sh` confirm first; remove via engine path, never hand-edit
   `config/engine.yaml`.
8. **Benchmark the 5 UNVERIFIED models** (T-187 fixture) before any download/delete decision.

## 4. Manual / noob-proof commands (copy-paste, run in repo root)

- Verify governance green (expected `RC=0`, "4 face(s) equal"):
  `.venv_laya/bin/python scripts/gov_sync.py --check`
- Verify citation rail clean (expected `RC=0`, "0 fault(s)"):
  `.venv_laya/bin/python scripts/check_decision_membership.py`
- Re-run the 200-record relabel solo (use `.venv_pplx` for `requests`, no other oMLX consumer active):
  `.venv_pplx/bin/python scripts/pipe_stage_probe.py --stages s2_relabel --limit 200`
- Mint a decision: write `temp/mint_DXXXX.json` → `.venv_laya/bin/python scripts/recompute_decision_summary.py --mint
  temp/mint_DXXXX.json` (preview) → `--apply`.
- Verify LLM residency: `curl -s -H "Authorization: Bearer sk-maxwell-local"
  http://localhost:11435/v1/models/status` (HTTP 200 with header; 401 without).

## 5. Virtualenv split (do not conflate)

- `.venv_laya` → has `yaml`, NOT `requests` (gov_sync, bug_status, recompute_decision_summary, check_decision_membership).
- `.venv_pplx` → has `requests` + `yaml` (pipe_stage_probe and any OMLX HTTP call).

## 6. Ground truth corrections (still in force)

- 11435 is NOT broken; gpt-oss IS resident (12.23 GB). The old "not resident / 401" note was stale.
- DELEGATE-002 collapse is superseded (BUG-890): Qwen3-Coder-30B drives loops correctly, just slow (79.9 s / 3 calls).
  Fastest loop drivers: MiniCPM5-2B (2.1 s), Ornith-1.5-9B (11.5 s). Phi-4-mini NEVER for tool loops.
- Port split: 11434 = Ollama embeddings only; 11435 = OMLX LLM.
