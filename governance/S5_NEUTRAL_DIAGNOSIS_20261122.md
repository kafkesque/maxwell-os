# S5 NEUTRAL DIAGNOSIS — corpus-pass-20261112 (2026-11-22)

**Status:** MEASUREMENT (evidence artifact). Not a ruling. The one ruling it asks for is named in §Verdict and is an
owner gate. Cited by BUG-705's 2026-11-22 STATUS event.

**Why this file exists.** 1,190 of 3,411 rows in the convergent corpus are quarantined at S5 and 1,048 of those
(88%) are `neutral` — the NLI found no passage that ENTAILS the extracted principle. Two very different repairs
fit that symptom, and choosing between them by intuition is how this repository lost three instruments in one
night (D-3613). So the question was MEASURED before any code was proposed:

| repair | if the neutral bucket is… | the fix lives in |
|---|---|---|
| recall / paraphrase gap (BUG-705's original framing) | the source says it, the verifier misses the wording | S5's entailment threshold or a paraphrased-entailment path |
| producer over-reach | the extractor named a concept the source never states | S2 extraction prompt / S4 merge |
| **relation defect** | the source grounds it as an INSTANCE, the FB claims a UNIVERSAL, and entailment cannot project one onto the other | the DECLARATION of what "verified" means |

## Method (deterministic; no generation, no new model)

Read `knowledge pipeline/stage5_verify/corpus-pass-20261112/checkpoint.jsonl` (3,411 rows). For every row:

1. **Entailment** — the maximum entailment score S5 already recorded for the row, parsed from its own
   `verification_results[].detail` (`max=` field). No model was re-run.
2. **Grounding** — the fraction of the row's own NAME content-tokens (the `pipeline/dedup_identity.content_tokens`
   space, i.e. the same token space `concept_key` mints from — one home, C21) that occur in the row's own
   `source_text`, folded. The same measure over the row's own `evidence_passages`.

Thresholds: none were invented. The verdict below rests on a RANKING between populations, not on a cut.

## Measurement 1 — why each row is quarantined

| bucket | rows | share of quarantines |
|---|---|---|
| `neutral` (no entailing passage) | 1,048 | 88.1% |
| `contra` (AND-no-contra VETO: ≥1 passage contradicts) | 124 | 10.4% |
| `no_evidence` (every passage is a non-evidence fragment) | 11 | 0.9% |
| `mech_fail` (tautological mechanism: "because it enables …") | 7 | 0.6% |
| **total quarantined** | **1,190** | 100% |

The dominant reason is NOT contradiction. It is that no single passage entails the claim.

## Measurement 2 — the entailment distribution is bimodal, and the bar sits in an EMPTY gap

| population | n | min | p10 | median | p90 | max | ≥0.50 | ≥0.45 |
|---|---|---|---|---|---|---|---|---|
| PASS | 2,221 | 0.550 | 0.650 | **0.950** | 0.990 | 1.000 | 2,221 | 2,221 |
| QUARANTINE `neutral` | 1,048 | 0.000 | 0.050 | **0.410** | 0.510 | 0.550 | 164 | 330 |

A PASS row is one the book states almost verbatim (median 0.95). A `neutral` row peaks at 0.41 and its 90th
percentile (0.51) does not reach the D-3607 bar (0.55). Only 164 rows (15.7% of neutrals) sit within 0.05 of the
bar. **So the 0.55 threshold is not the loss mechanism**: lowering it to 0.50 recovers at most 164 rows and buys
them at the cost of the precision floor D-3607 was minted to hold (0.859 at 0.55 vs 0.843 at 0.50). The gap is
structural, not a calibration miss.

## Measurement 3 — the decisive one: neutrals are MORE grounded than PASSes

| population | n | name-token coverage in own `source_text` (median / mean) | coverage in own `evidence_passages` (median) | rows under 25% source coverage |
|---|---|---|---|---|
| PASS | 2,221 | 0.67 / 0.65 | 0.43 | 82 (3.7%) |
| `neutral` | 1,048 | **0.75 / 0.71** | **0.50** | 32 (3.1%) |
| `contra` | 124 | 0.75 / 0.69 | 0.50 | 7 (5.6%) |

Quarantined neutrals are more grounded in their own source than the rows that PASS, by every measure. The
"producer over-reach" hypothesis is therefore FALSIFIED for this corpus: only ~3% of neutrals name a concept the
source does not carry. Nor is the evidence mis-attached — the evidence passages carry the name BETTER for neutrals
(0.50) than for PASSes (0.43).

What remains is the third hypothesis, and it is the one the numbers point at: **passage entailment answers a
question about QUOTABILITY, not about truth.** A PASS row is a principle the book states as a rule ("always X when
Y", median entailment 0.95). A neutral row is a principle the book EXHIBITS — as an example, a case, a worked
sequence — and a universal claim is not entailed by one instance of itself. DeBERTa is not failing on those rows;
it is answering correctly, and the answer it is permitted to give (entailed / not) has no cell for "supported but
not stated".

That is a RELATION defect, and it has a measured consequence for what gets served: the store's PASS population is
biased toward the principles that were extracted closest to the source's own wording. It is not evidence that the
neutral population is wrong — it is evidence that the two populations are DIFFERENT KINDS of claim.

## Verdict — the one ruling this file asks for (owner gate)

**PROPOSED (not minted; needs the owner's word — the meaning of "verified" is an owner act, like D-2967).**

Declare the verification relation for a principle as THREE separately-reportable limbs instead of one:

1. **GROUNDED** — every content token of the principle's name and mechanism occurs in the source it cites, and at
   least one passage from EACH contributing work carries the mechanism. Deterministic; no model; already measured
   above at zero cost.
2. **CAUSAL MECHANISM** — the mechanism is not a tautology (`mech_fail` already catches the 7 that are).
3. **GENERALITY LICENSED** — either the source states the claim normatively (the current PASS path, entailment
   ≥ D-3607's bar), OR ≥2 independent WORKS exhibit the same mechanism (the convergence the cluster already
   proves), OR the row is declared single-source and carries its own license. **This limb is deliberately the only
   one that needs a model, and it needs a gold-calibrated one.**

Passage entailment does not disappear: it becomes the HIGHEST-confidence limb (3a), not the only door. A row that
fails 3a but passes 1+2+3b is a different KIND of record, and the store can say which — which is exactly the
distinction the `status` axis (D-274a/D-2330) already exists to carry, and the reason `quarantine` must not be
silently conflated with "wrong".

**Cost, measured not assumed:** re-verification of the 1,048 neutrals under limbs 1+2 is deterministic (seconds).
The generality limb needs a gold sample before it may gate anything — N≥100, stratified by discipline_macro, with
the 3 free-tier API LLMs admissible for the FIRST pass only (D-2658: a model opinion is never a certification),
and a local verifier for the gate (R5: generator ≠ verifier).

## What this file does NOT measure (`does_not_measure`, D-3614 clause 5)

- **Whether the neutral rows are ONTOLOGICALLY GOOD principles.** Grounding proves the source carries the words;
  it does not prove the principle is true, well-formed, or non-trivial. That is the N≥100 gold sample's job.
- **Whether the PASS population is better or worse.** The bias finding is about KIND, not quality. No overlap,
  novelty or utility measurement was run here, so no claim is made that neutrals are "more valuable".
- **Anything about the single-source or singleton lanes.** Every row in this corpus is convergent. A single-source
  principle has no second work to exhibit its mechanism, so limb 3b cannot apply to it by construction — that
  lane's verification relation is a SEPARATE, unratified question (and a precondition of running it).
- **`contra` (124).** These are not a calibration question: an explicit contradiction is a different signal and
  the AND-no-contra veto is right to be strict. They were counted, not diagnosed.

## Re-take (no model, ~40 s)

```bash
PY=$(sh scripts/resolve_python.sh) && "$PY" - <<'EOF'
import json, re, sys
from pathlib import Path
from statistics import median
sys.path.insert(0, ".")
from pipeline.dedup_identity import content_tokens
rows = [json.loads(l) for l in Path("knowledge pipeline/stage5_verify/corpus-pass-20261112/checkpoint.jsonl").read_text().splitlines() if l.strip()]
fold = lambda t: re.sub(r"[^a-z0-9]+", " ", (t or "").lower())
def cov(name, text):
    toks, f = content_tokens(name), fold(text)
    return sum(1 for t in toks if t in f) / len(toks) if toks else None
for k in ("PASS", "neutral"):
    sub = [r for r in rows if (k == "PASS" and r.get("status") == "PASS") or r.get("s5_reason") == k]
    v = [x for x in (cov(r.get("name"), r.get("source_text") or "") for r in sub) if x is not None]
    print(k, len(sub), "median name-coverage in own source:", round(median(v), 2))
EOF
```

Expected: `PASS 2221 median name-coverage in own source: 0.67` then `neutral 1048 … 0.75` — the rank order is the
whole finding (the quarantined population is the MORE grounded one).
