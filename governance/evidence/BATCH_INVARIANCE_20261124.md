# Batch-invariance measurement — evidence at the current boundary, NOT the formal S2 control (2026-11-24)

**Run:** `python3 tools/engine_batch_invariance.py --n 20 --width 2 --max-tokens 384` (selftest 9/9 green first).
Engine healthy (3 models loaded, default `Qwen3.6-35B-A3B-oQ4e-mtp`); generator model used by the provider.

## Result — NOT ADMISSIBLE

| arm | divergence rate |
|---|---|
| baseline (width 1 vs width 1) | **0.400** |
| treatment (width 1 vs width 2) | **0.700** |

`judge_arms` verdict: **treatment 0.700 > baseline 0.400 → the wider width IS worse than serial**, so the
difference is attributable to scheduling. `exit=1` (the instrument's own fail state).

## Two findings, each with a consequence

1. **Batch width 2 makes extraction MORE unreproducible than serial width 1** (0.700 vs 0.400 byte-level divergence
   over 20 distinct prompts). Consequence for FT-1 (order 9): **S2 must run at serial width 1**, not batched — a
   batched S2 pass would add scheduling-dependent variance on top of a pass that is already unreproducible at
   width 1. The scheduler's `max_concurrent_requests` must be 1 for the S2 lane, or the width explicitly pinned.
2. **The serial arm is itself unstable** (0.400 divergence between two width-1 runs of the same 20 prompts). This is
   the same shape RESEARCH_SWEEP §8.3 already measured (width-1 jaccard 0.001 over 521 clusters) and is WHY the
   byte-identity bar was withdrawn in favour of the relative bar. It means S2 is NOT byte-reproducible even serially,
   so any "re-run and diff" verification of S2 must compare PARSED principles, never raw bytes.

## What this run is NOT (the tool's own declared limits, quoted not paraphrased)

- It measures the CALL SHAPE the tool SENDS (a short "list the principles" prompt, 384-token ceiling), **not S2's
  actual 2,017-char prompt body with ~463-token ontology-bearing JSON**. It may close a question about the ENGINE;
  it may not close D-3459's control, which is scoped to S2.
- §8.3 declares the timing **"at the lane-1 boundary, on a SCRATCH run id"**. This run used the default
  `corpus-pass-20261112` passage source and ran while S1.5 for `corpus-pass-20261124` is still an EMPTY directory —
  so it is **evidence, not the control**.

## Disposition

Order 7's FORMAL control (the S2-shaped §8.3 run at the lane-1 boundary) is still owed and is re-stated as a
pre-FT-1 gate. Until then, the operational constraint is already actionable: **do not batch S2** (width 1 only).
The relative bar's precondition (a stable-enough serial baseline) is itself not met at 0.400, which is a separate,
pre-existing finding the formal control will re-confirm or refine with S2's own prompt shape.
