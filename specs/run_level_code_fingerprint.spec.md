# run_level_code_fingerprint.spec.md — DRAFT design spec (R5: model-drafted, runner unbuilt)

**Status:** DRAFT — a SPEC PLAN, NOT yet paired with a `tests/test_run_level_code_fingerprint_spec.py`
contract. Per `specs/README.md` rule 1, the contract is minted in the SAME change that wires the
first detector. Until then this file is a DESIGN, not a rail.

**Authority:** owner ask IV-GOVERNANCE 2.2 CODE FINGERPRINT together with BUG-614 (2026-11-27) +
cross-examination of the fingerprint mechanism. The per-stage mechanism was explained noobproof in
`governance/evidence/NOOBPROOF_ANSWERS_20261127.md`; this spec covers the **gap** the cross-exam found.

**Grounded in:** `pipeline/stamp.py` (`check_stage_code_fingerprint` / `write_stage_code_fingerprint`;
AST hash with docstrings/encoding dropped; sidecars `<ckpt>.code_fingerprint` and
`<ckpt>.input_fingerprint.json`), `config/pipeline_config.yaml` (`<stage>.fingerprint_files` per stage),
`pipeline/stage2_resume.py` (prior rail-gating bug fix), CONSTITUTION.md R14 (every persistent object
stamped).

---

## 1. THE PROBLEM (verified — the gap)

Per-stage code fingerprinting exists and works: every stage saves a hash of the exact code that
produced its checkpoint, and resuming a batch refuses if the code changed (preventing silent mixing of
code versions). The `fingerprint_files` lists per stage are config-owned in `pipeline_config.yaml`.

**But there is NO run-level fingerprint tying all S0–S6 stages together.** The concrete failure this
allowed: `corpus-pass-20261112` re-chunked the corpus and orphaned a whole S0–S6 pass, while the
serving face stayed on `rechunk-v4-20260929` (929 works) — a run-id discontinuity that a run-level
fingerprint would have caught (T-413).

## 2. THE DECISION

A **run-level fingerprint** = a single hash over the tuple:
`(run_id, [stage_0 fingerprint, stage_0_5, stage_1, stage_1_3, stage_1_5, stage_2, stage_4, stage_5,
stage_6], pipeline_commit, config_hash)`.

It is written once at run start (or derived from the per-stage sidecars at merge) and checked whenever
a run is resumed or its output is merged. It is the guard that a multi-stage run is **one coherent
whole**, not a mix of stages from different code/config versions.

## 3. INVARIANTS (falsifiable)

### INV-RF1 — a run's fingerprint covers ALL stages in the run
The run-level fingerprint hashes every stage that participates, not a subset. *Failure prevented:* a
stage silently swapped to different code mid-run without the run noticing.

### INV-RF2 — resuming a run refuses on ANY stage-code drift
If any stage's code fingerprint changes between run start and resume, the run refuses (same fail-closed
behaviour as the existing per-stage `check_stage_code_fingerprint`). *Failure prevented:* silently
mixing two code versions in one run's output.

### INV-RF3 — run-id discontinuity is caught, not silently merged
Two run ids (e.g. `rechunk-v4` vs `corpus-pass`) must not merge their outputs without a measured,
declared dedup gate at S6 and a recorded collision count. *Failure prevented:* the T-413 orphan
(re-chunking the corpus instead of adding by addition).

### INV-RF4 — the fingerprint keys on CHECKPOINT EXISTENCE, not a sidecar's presence
Per `pipeline/stage2_resume.py`, the code-fingerprint rail must gate on checkpoint existence alone —
NOT on the existence of a `.segids` or other sidecar. A lost sidecar must not silently disable the
rail (the prior BUG-614 gap). *Failure prevented:* dropping a sidecar turning the protection off.

### INV-RF5 — the run fingerprint is stamped, not asserted
The run fingerprint must be written to a persistent object (`<run_id>.run_fingerprint.json`) with
`schema_version`, `gen_model`, `pipeline_commit` (R14), not printed as a log line that can be lost.
*Failure prevented:* a fingerprint that exists only in memory/scrollback and cannot be audited later.

## 4. ACCEPTANCE GATE (draft)

`python3 scripts/check_run_level_fingerprint.py`:
1. A two-stage fixture run writes `<run_id>.run_fingerprint.json` hashing both stage fingerprints.
2. Changing one stage's code invalidates the run fingerprint and resume refuses.
3. Attempting to merge two run ids without a declared dedup gate is refused with the remedy named.

**MTR reference:** this spec is the guard for the additive-pass path (step 5 of the consequential
order) — it prevents re-creating the corpus-pass orphan. Backs the run-level-fingerprint gap named in
`governance/evidence/RESEARCH_DECISIONS_20261127.md` §6.3.
