# Depth classification — logic, mechanism, and the 3-stage compute (research integrated)

Owner question "address depth classification logic/mechanism in detail + do extensive market research"
answered with the pipeline as it exists on 2026-11-27. Market-research verdicts from subagent
20261127_30 (every arXiv ID verified against the export API; see that report for the full table).

## 1. What depth measures (the ontology, not the prose)

`config/depth_classes.yaml` is already the single source of truth. Depth is **epistemic SCOPE,
never subject matter**:

- **scope test** — "does the claim survive substitution into a DIFFERENT field with no
  domain-specific change?" The answer is the depth, not the content.
- The four levels form an **ordinal abstraction ladder**, not a category tree:

  | id | label | definition (config) |
  |----|-------|---------------------|
  | 1 | universal | holds in every field tried; domain context is irrelevant to its truth |
  | 2 | cross-domain | holds in >= 2 fields but not all; at least one field resists it |
  | 3 | domain | holds inside one field; carrying it elsewhere needs re-derivation |
  | 4 | specialized | holds only inside a narrow sub-specialty, an instrument, a technique or a named corpus |

- **soft_band (D2130)** — universal >= 3 domains, cross-domain >= 2, domain 1..N adjacent,
  specialized 1. It is a *band that informs*, never a mechanical rule; a coder may deviate with
  a note. This is why a scalar (continuous ordinal) fits the axis and a hard category boundary
  does not.
- The menu is **CLOSED** (a value outside 1–4 is a defect, never a new class). A future 5th
  level is a taxonomy promotion + owner review, not a code edit.

## 2. Current grounded state (measured, not recalled)

- Depth is LLM-classified in a focused short prompt at **62.5%** accuracy (GPT-OSS short → 38%
  long; cross-domain 0/3 for every model — `stage4_merged_call.py`).
- A structural domain-count derivation was already abandoned at 55% error (D2220).
- The "default-to-domain" bias was A/B-stripped (D2483/BUG-185); a `_likely_universal` heuristic
  flags the over-assignment of "universal" (D2364, config-driven substrings).
- A frugal cascade exists (D2354, cheap Gemma first).
- **BUG-237: depth is the only S4 semantic field with no independent verification.** S5 NLI
  covers the mechanism/definition but never the depth label; production depth agrees with the
  3-model vote only **46.0%**. A field the verifier never checks is a field that drifts silently.

## 3. The market-research gap (the decisive finding)

**No mature off-the-shelf "4-level abstraction-depth classifier" exists.** The nearest building
blocks are (a) sentence *specificity* (Speciteller line), (b) *granularity* (Granuscore), and
(c) hierarchical text classification (HTC) label-semantics methods. Critically, Maxwell's 4 levels
are an **ordinal ladder**, not a category tree — so HTC methods transfer as *patterns* (match the
passage against each level's definition), not as drop-in models.

Verdicts that bind the design (from the verified table):
- **ADAPT** Ko et al. 1811.05085 — real-valued specificity + reference-distribution calibration.
  The cheap, taxonomy-independent ordinal anchor; calibration is the future-proofing mechanism.
- **UTILIZE** Granuscore (2605.26620) — hierarchical-embedding geometry as the depth-order signal.
- **ADAPT** HiMatch (ACL 2021) — "match the passage against each level's *definition*" is the
  backbone of a definition-grounded depth classifier.
- **ADAPT (caution)** 2610.01046 — specificity is a **weak anchor** on technical docs (rank
  agreement −0.066 to 0.510). Use as a prior + abstention band, **never a hard rule**.
- **ADAPT** conformal/calibrated confidence — abstention near level boundaries = reliability +
  skip-costly-call when decisive.
- **ADAPT** CoVe (2309.11495) — the draft→plan→independent-answer verification pattern for the
  depth NLI re-check.
- **ADAPT/REFERENCE** TELEClass (2403.00165) + ReLTEx (2608.10970) — taxonomy growth from label
  definitions only, no new labeled data (the promotion-side guard for v10+).

## 4. The 3-stage compute (generator ≠ verifier ≠ signal — three model families, all temp=0)

1. **SIGNAL (deterministic, non-LLM, ~free).** Compute a real-valued specificity/granularity
   scalar `s ∈ [0,1]` over `source_text` (re-implement Ko et al. locally, or use Granuscore's
   hierarchical-embedding granularity). Output = an **ordinal prior** plus a **decisiveness band**
   (distance to the `s → depth` mapping boundaries). Per 2610.01046, `s` is a weak anchor, never
   a hard rule.

2. **SELECT (LLM, ordinal, taxonomy-path-constrained).** Feed `s` + the four level *definitions*
   (pulled from `depth_classes.yaml`) into the focused depth prompt, reframed as an **ordinal
   ladder** rather than four independent labels. Keep D2454 golden few-shot, the D2483 bias-strip,
   and D2351 fail-closed enum parsing. The scalar anchors the LLM against both over-assigned
   "universal" and the default-to-domain bias.

3. **VERIFY (NLI, a different family).** Extend `stage5_verify.py` to cover depth. For the chosen
   level, build the hypothesis **from that level's definition** (premise = `source_text`) and
   apply the existing OR-entail / AND-no-contra aggregation. If the chosen level fails, test the
   adjacent more-conservative level; if none entail, **fail-closed to the most conservative level
   or emit a low-confidence flag** (conformal abstention) instead of writing unverified silver.
   This closes BUG-237.

**Why this is future-proof:** the scalar is taxonomy-independent (continuous ordinal), so a
4 → 5 level promotion does not touch it; the level definitions live only in `depth_classes.yaml`
and *both* the ordinal prompt *and* the NLI hypotheses are generated from them (fixing the
config-first depth rubric — D-3647, task T-475); a promotion is a YAML edit, not a code
change.

## 5. Top-3 highest-leverage actions (accuracy → speed → cost)

1. **ACCURACY — the depth NLI verifier.** Extend `stage5_verify.py` with level-definition
   hypotheses so every depth label gets a fail-closed entailment check. Closes BUG-237 (the *only*
   unverified semantic field, currently 46% agreement) and lifts the depth floor. Highest
   accuracy-per-effort because the verifier, premise/hypothesis pairing, and OR-entail/AND-no-contra
   logic already exist.
2. **SPEED — the specificity scalar as cascade stage 0 with a skip-when-decisive gate.** Replaces/
   augments the cheap Gemma depth call (D2354) with a near-free deterministic regressor; when the
   scalar is decisive *and* NLI confirms, the LLM depth call is skipped entirely.
3. **COST — depth definitions config-first.** Make `depth_classes.yaml` the single source driving
   both the ordinal prompt and the NLI hypotheses; removes the hardcoded inline physicist-chef-poet
   rubric in `stage4_merged_call.py` (lines 51–67) and auto-future-proofs taxonomy promotion.

## 6. Implementation steps (files, in order)

1. **Fix the config-first depth rubric first (D-3647 / T-475)** — derive the depth prompt rubric
   *and* the NLI hypotheses from `config/depth_classes.yaml`; delete the hardcoded
   physicist-chef-poet prose from `stage4_merged_call.py`. One source, two consumers.
2. **`pipeline/depth_signal.py`** (new) — the specificity/granularity scalar (Ko et al. re-impl,
   no model load per BUG-1181), config-driven, with the decisiveness band.
3. **`stage5_verify.py`** — add the depth NLI check (hypothesis from the chosen level's definition).
4. **`scripts/check_depth_verification.py`** (new) — the T-390-shaped gate: feed a held/mislabeled
   depth fixture through S5 and prove the depth label is entailment-checked, not inspected.

## 7. Human gates (where the sequence stops for the owner)

- Depth **promotion** (any change to the closed 1–4 menu, e.g. splitting "domain") is a
  `depth_classes.yaml` edit gated by owner review (C8-G1/G2/G3), never a silent script edit.
- The **decisiveness band** threshold for "skip the LLM call" must be calibrated on a hand-checked
  depth subset before it ships — same rule as `detect_scrambled` (T-412 clause 1): a threshold is
  adopted from a measured confusion matrix, never a hunch.

## 8. Scope note (no rerun)

Depth work is S4/S5 only. It touches nothing in S0–S2; the verifier and signal apply to the
**next S4/S5 pass** (or a scoped re-verification of existing S4 outputs), consistent with the
no-rerun posture in `governance/T390_PREVENTION_LOCATION_20261127.md`.
