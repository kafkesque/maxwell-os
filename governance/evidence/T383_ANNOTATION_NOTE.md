# T-383 Annotation Note — cross-family model draft (NOT human gold)

Generated 2026-11-22T18:23:06.462749+00:00 by `scripts/build_t383_review_page.py`.

## What this is
`T383_GOLD_FRAME_20261114_annotated.csv` holds a first-pass annotation of the 40-record T-383 gold frame,
drafted by the **verifier family** `gpt-oss-20b-MXFP4-Q8` (R5: a DIFFERENT family than the S2 generator
Qwen3-Coder). Each row is one principle; `anchor_segment` is the 1-based index into the record's
`segment_ids_in_cluster` list.

Coverage: 40/40 records drafted, 475 principle statements total.

## Why this is grounded and not circular
1. **Cross-family (R5).** The annotator is not the model whose recall it will measure.
2. **Grounded.** It reads the resolved chunk text (resolved 1194/1194 segment ids from the chunk store),
   not a summary or the pipeline's own extraction.
3. **Reproducible.** temp=0.0, fixed prompt, no sampling knobs.

## The ONE residual risk — and it is real
Any LLM annotator can share LLM-wide biases with the generator (e.g., both over-mint "principles" from
generic prose, both miss the same subtle non-principles). Cross-family removes model-specific bias, not
LLM-class bias. So a recall computed against THIS draft is **cross-family agreement**, not **true recall
against human ground truth**. Quote it with that label — never as unqualified precision/recall.

## Optional spot-check (upgrades the label to "human-adjudicated" — 5 minutes, not 40 records)
1. Open the CSV; pick the 3 records with the MOST drafted principles and the 2 with the FEWEST.
2. For each, read the cluster text — it resolves from `locator.segment_ids_in_cluster` in the gold frame
   against `knowledge pipeline/stage1_chunk/corpus-pass-20261112/checkpoint.jsonl` (segment_id -> text).
   If you want a rendered reading page for those 5, ask the agent to regenerate one.
3. Mark any statement that is NOT actually in the text as **REJECT**, any missing principle as **ADD**.
4. If ≥4 of the 5 records need no substantive change, the draft is sound; record your verdict in a new
   column `human_verdict` (confirm/reject/add) and the annotation may be quoted as human-adjudicated.

## Manual instruction (only if the LLM draft is judged insufficient)
If a spot-check shows the draft is NOT trustworthy, fall back to full manual annotation: for every one of
the 40 records, read the cluster text and list each principle as `<statement> — segment <N>`, writing the
result into `expected_principles` (a JSON list) in the gold frame and setting `annotated_by` to a human id.
