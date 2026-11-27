# Forensic audit — the proposed implementation path (2026-11-27)

Scope: before writing any of the next code, audit the path for hidden conflicts, future tax, and
cascading inconveniences. Every claim below was read this turn (file sizes, scheduler state, plan
order), not recalled.

Read this against: `governance/COMMITTED_PLAN.yaml` (execution order), `governance/DEPTH_CLASSIFICATION_PLAN_20261127.md`,
`governance/T390_PREVENTION_LOCATION_20261127.md`, `DECISION-LOG.md` D-3644.

## 0. The one fact that reorders everything

The single-source S2 leg (`pipeline/stage2_extract.py --only-single-source`, pid 20533,
`run_id corpus-pass-20261124`) is **still running and holds the oMLX engine** (BUG-1181: an unload
of any resident model stops the scheduler every resident shares). Until it finishes:

- **No R5 review is possible** (gpt-oss-20b sits on the held oMLX scheduler; loading it risks an
  unload that kills the lane). Therefore **no deep-tier `.py` can be committed.**
- The next code act in the stored plan is **order 10 = BUG-1750** (pre-S6 concept-gate incumbent
  scoping), which is **engine-blocked by its own plan note** ("first act after the lane frees it").

Consequence: depth work (S4/S5) and T-390 work (S0/S1) are **not the immediate next step** — they
apply to future passes or scoped re-verification, and BUG-1750 outranks them for landing the
already-running corpus. The correct engine-free work this turn is the audit, the governance sweep,
and pre-writing code that does not need the engine.

## 1. Depth path (BUG-237) — no scheduler conflict, one sequencing hard-rule, two tax items

**Finding A (good): the depth NLI verifier does NOT collide with BUG-1181.** `stage5_verify.py`
loads DeBERTa-v3-large via `transformers` on MPS (line ~89 `_load_dual_encoders`), a *separate*
runtime from oMLX. Adding depth hypotheses to the existing NLI loop reuses the already-loaded
encoder — it adds compute, not a resident oMLX model. The plan's "no model load per BUG-1181"
note on `depth_signal.py` is about the SIGNAL stage, and it is correct there (a lexical Ko et al.
re-impl is model-free; a Granuscore variant would need bge-m3 on the *Ollama* scheduler, which is
separate from oMLX and already resident for S1.5 — acceptable but an added dependency).

**Finding B (sequencing hard-rule, already in the plan, reaffirmed): the config-first depth rubric
(D-3647 / T-475) must land first.**
The depth prompt rubric in `stage4_merged_call.py` (lines ~51–67, "physicist-chef-poet test") and
the future NLI hypotheses are two renderings of one fact. If the NLI hypotheses are built from
`config/depth_classes.yaml` *before* the prompt is, the prompt and the verifier can disagree on the
same level's meaning (a self-consistent blindness of the BUG-1465 shape). The plan already orders
the config-first rubric first; do not invert it.

**Finding C (no cap risk):** `stage5_verify.py` is 65,790 chars against the 100,000 whole-file cap
(~34k headroom). The depth NLI addition does not cross RAIL 11's cap. No review-class change.

**Finding D (future tax — calibration gate):** the depth plan's own §7 requires the "skip the LLM
call when decisive" band to be calibrated on a hand-checked subset before it ships — the same rule
that caught the detector (T-412 clause 1). This is a *second* human gate: if the specificity scalar
ships without a measured confusion matrix, it reproduces the exact detector failure (a threshold
adopted from a hunch). Do not build the skip-gate before the band is measured.

## 2. T-390 / S0-S1 repair path — one shared-file conflict, one digest hazard, one dependency bloat

**Finding E (shared-file conflict, real):** T-390's S6 `source_quality` column and BUG-1750's
concept-gate scoping **both edit `pipeline/stage6_commit.py`** (109,437 chars, already over the
100k cap → diff-scope review class). Two different acts touching one over-cap file is a merge/rail
hazard. Sequence them: BUG-1750 first (it gates the running corpus), then the S6 column as a
separate diff-scoped act — never both in one commit, never interleaved.

**Finding F (digest hazard, reaffirm the no-rerun posture):** S0/S1 repair strips U+00AD and
de-joins, which *changes segment text*, which *changes the SHA-256 segment digest*, which would
orphan the running `corpus-pass-20261124` checkpoint if repair were applied to the same corpus.
Repair is therefore **delta-only (T-413)**, never a re-chunk of the baseline. This is already the
stated posture; the audit flags it as a hard constraint, not a preference.

**Finding G (dependency bloat, C28):** `stage0_qa.py`'s five-axis design calls for KenLM, DeBERTa
(coherence), Surya/RT-DocLayout, docTR/PaddleOCR, pdfplumber/PyMuPDF — several of which are NEW
model families not in the current stack. That is a large, bloat-is-opt-in surface (C28). Staging
rule: run the cheap deterministic axes (encoding U+FFFD + charset-normalizer + ftfy; lexical OOV +
gibberish) *first* and only escalate to the expensive neural axes (coherence, layout, OCR
confidence) when the cheap axes are ambiguous. Do not build all five axes as one always-on gate.

## 3. Detector archaeology vs C19

`pipeline/detect_scrambled.py` stays in tree as the recorded rejected attempt (D-3644). That is a
deliberate exception to C19 (no dead code). The audit records the tension so it is resolved
*deliberately*, not by drift: the file should carry a header comment naming D-3644 and its
"rejected, do not wire" status, so a future reader does not re-wire it by accident.

## 4. The engine is the serialization point (the real bottleneck)

Every heavy act — R5 review, BUG-1750, S5/S6 re-verification, any model gate — serializes on ONE
oMLX scheduler (BUG-1181). This is the root cause of "terribly slow" progress (see the fast-track
analysis in the session report). The lane runs ~30 h; nothing that needs the engine can land during
it. This is a *structural* fact to plan around, not an accident to fix mid-lane.

## Verdict

No blocker prevents *pre-writing* the engine-free code (the config-first depth rubric D-3647/T-475,
`depth_signal.py` lexical scalar, the depth NLI loop extension, `stage0_qa.py` cheap axes). But the
**commit boundary is the engine**, and the **first post-lane act is BUG-1750, not depth**. Depth and
T-390 land after BUG-1750, each as a separate diff-scoped act, with the config-first rubric first and
the S6 column last (after BUG-1750 releases `stage6_commit.py`).
