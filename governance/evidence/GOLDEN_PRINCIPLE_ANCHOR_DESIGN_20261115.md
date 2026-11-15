# Golden anchor for the principle axis — design (2026-11-15)

**Status: design only.** No file is written by this document except its own receipt. The one thing it asks
of the owner is a 20-minute sheet repair (§7).

---

## 1. Your two sheets are not in conflict — they answer two different questions

| instrument | question actually asked | answer | verifiable? |
|---|---|---|---|
| `t391_blind/T391_ANSWER_SHEET.csv` (24 bundles) | *"is there a principle in this text?"* | **19 / 24 tick `Q3`** | **no** — 19 of 19 ticks carry an empty `principle_quote_10_40_words`, and `START_HERE.txt` says a `Q3` tick **MUST** paste 10–40 words. A tick without its quote cannot be told apart from over-ticking |
| `annotator_csv/BUNDLE_REVIEW.csv` (11 clusters) | *"which principles are really in the text?"* — the word **which** presupposes the models' proposals | **10 `NONE`, 1 `ONLY GLM`** | yes — per cluster, with `review_decision` recorded |

So the two numbers are **79 %** and **9 %** of different things, on different samples:

- T-391 drew bundles from corpus clusters selected by the census strata (CLEAN/SCRAMBLED controls).
- BUNDLE_REVIEW drew the **contested** clusters — the ones where the six readers disagreed. A sample
  selected *for* disagreement is biased towards "no proposal is right" by construction.
- The BUNDLE_REVIEW column asks the reader to adjudicate **the models' proposals**; T-391 asks about
  **the text**.

Read together with that correction, they agree on the thing that matters:

> **The text often carries a principle; the generator's proposals are mostly wrong.**
> Measured on the 11 contested clusters: **23 proposals, 1 confirmed → claim precision 4.35 %**, and
> **23 of 23 quotes are literally present in the source** (`FOUND_EXACT` 22 / `FOUND_NORMALISED` 1).

That last line is the finding. There is no quotation fabrication to catch. The defect is **semantic
inflation**: a definition of a formalism, a description, an example or a background sentence is restated
as a "principle". A quote-verification gate is blind to it, because the quote is real, the words are
real, and only the **claim about them** is wrong. The owner's own adjudication already names the
discriminant — from `note` on cluster_39196:

> *"a definition of a formalism, not a transferable principle; four readers paraphrased it, so it is a
> generator false-positive on a CLEAN source"*

## 2. What this does to the priority stack (it re-orders it)

The engagement has been prioritising **source corruption**. Measured size of that problem: 19 books are
OCR transcriptions served as clean (BUG-1477), 202 clusters carry destroyed characters (BUG-1473) out of
17,905 — i.e. **~1.2 % of clusters**, and 511 of 1,531 books are already servable as-is.

Measured size of the **proposal** problem on the only human-adjudicated sample: **95.65 % of proposals
rejected**. Even discounting hard for the contested selection, a defect that fires on the majority of a
sample outweighs one that fires on 1.2 % of the population.

**Conclusion: the mission-critical defect is proposal precision, not conversion fidelity.** Source work
is still required (a corrupted source cannot yield a correct proposal) but it is *containment at the
margin*, not the main lever. This document is the main lever.

## 3. Do we need golden examples? Yes — and we need two kinds, because we are asking two questions

| label | question | what it constrains | what we have today |
|---|---|---|---|
| `principle_present` | does this TEXT contain a transferable principle? | **recall** — can the pipeline find what is there? | 19 unverifiable ticks + 1 confirmed = **not usable** |
| `proposal_correct` | is this PROPOSAL a correct, transferable statement of what the text says? | **precision** — is the knowledge base trustworthy? | 23 labelled proposals (1 yes, 22 no), on contested cases only |

Without `principle_present` positives you cannot measure recall, so you cannot tell "the pipeline is
conservative" from "the pipeline is missing most of the corpus". Without `proposal_correct` you cannot
measure precision, so you cannot tell "4 % is a bad day" from "4 % is the real rate". A single sheet
that mixes them produces exactly the 79 %-vs-9 % confusion in §1.

## 4. Reuse the declared machinery — do not build a parallel system

The repo already owns everything except the sheet itself:

- `config/eval_integrity.yaml` declares `min_human_share.extraction_type: 0.60` and the header states
  plainly: **"extraction_type (axis 5) = no anchor at all"**. So axis 5 is a declared gap with a declared
  floor, not a new invention.
- `provenance_tiers` already contains the negative vocabulary this needs: `"na": ["n/a-non-principle"]`,
  plus `human-blind` (counted strictly) vs `human-attested` (counted leniently) and
  `human_share.count_strict: [human-blind]`.
- `governance/ANCHOR2_BLIND_SHEET_V8_CTFIX_20261008.csv` is the pattern: one row per candidate, an
  explicit `*_verdict` column per axis, no model claim shown to the annotator.
- `scripts/audit_eval_integrity.py` already enforces the floors and the train/eval disjointness.
- `governance/evidence/t391_blind/START_HERE.txt` already contains a working rubric written in the
  owner's reading language, including the Q1/Q2/Q3 boundary and the "definition is Q2, not Q3" rule.

**Therefore: the golden principle anchor is a BLIND SHEET + a rubric + a floor, not a new subsystem.**
No new store, no new service, no embedding index. This is the whole design.

## 5. The sheet (spec)

One file, `governance/evidence/principle_anchor/PRINCIPLE_ANCHOR_SHEET.csv`, built by a deterministic
builder that is a thin variant of `scripts/build_t391_blind_sample.py` (same blindness and Excel-safety
self-test, same digest discipline):

```
passage_id, text, source_title, source_class, text_layer,
principle_present,            # Y / N      <- the TEXT question
evidence_quote_10_40_words,   # REQUIRED when principle_present=Y, copy-pasted
why_not,                      # REQUIRED when principle_present=N: definition | description | example | background | damaged | no_claim
confidence_1to3,
note
```

Rules, each of which exists because a measured failure demands it:

1. **A `Y` without a quote is invalid, and the builder refuses to score it** (the T-391 failure).
2. **A `N` without a `why_not` reason is invalid** — the reason is what makes the negative teachable;
   without it we only learn "no", not "no because it is a definition", which is the discriminator we
   actually need.
3. **The annotator never sees the model's proposal** (BUG-267: adjudication must be blind, or
   see-then-confirm inflates agreement).
4. **`damaged` is a `why_not` reason, not a separate axis**, so a corrupted passage cannot masquerade as
   a "no principle" data point — that conflates the two problems §1 warns about.
5. **Provenance is stamped as `human-blind`** and counted in `min_human_share.extraction_type` (0.60).
   No second independent coder exists here (D-337) — that is declared, not pretended.

## 6. The two measures, and the only two numbers that matter

```
recall    = (passages with principle_present=Y that the pipeline proposed) / (passages with Y)
precision = (proposals accepted under the rubric) / (proposals made)
```

Both computed on the same sheet, both reported with Wilson intervals, **never** pooled into one
"quality score" (a single scalar hides which of the two failed, which is the error §1 documents).
A proposal counts as accepted only when its quoted span **overlaps** the annotator's `evidence_quote`
and survives the rubric — overlap is the mechanism, so "the model said something true about a different
sentence" is a rejection, not a near-miss.

## 7. The one thing I need from you — 20 minutes, and it is the cheapest high-value work available

You do **not** need to annotate a new sample. The 19 `Q3` ticks you already made are 19 candidate
positives; each is missing only its quote, which is why the sheet cannot be scored today.

1. Open `governance/evidence/t391_blind/T391_ANSWER_SHEET.csv`.
2. For each row with `Q3_has_principle_YN = Y`, paste 10–40 words **copied exactly** from that bundle's
   `.txt` into `principle_quote_10_40_words`. Do not retype, do not paraphrase, do not merge sentences.
3. If, on re-reading, a tick was "interesting" rather than "transferable", change it to
   `Q3 = N` and `Q2 = Y`, and say why in `note` (e.g. "definition of a formalism").
4. Save. Nothing else.

That single pass converts an unverifiable sheet into **19 recall positives with evidence**, which is the
one thing standing between us and a measurable generator.

## 8. What this design deliberately does not do

- It does not build an LLM judge. A judge calibrated against a 19-row sheet is a second opinion, not
  truth, and this repo's own `provenance_tiers` says a model tier may not be counted as human.
- It does not add a new database, service or index — the sheet plus `audit_eval_integrity.py` is the
  whole instrument.
- It does not gate extraction on it yet. First measure; a gate needs a calibrated instrument, which is
  the exact mistake L1 taught us in D-3490.
- It does not touch the 428 existing proposals beyond what is needed to score them.

## 9. Receipts

| artefact | content |
|---|---|
| `OWNER_VERDICT_SCORE_20261115.json` | 11 clusters, 23 proposals, 1 confirmed, precision 0.0435, 23/23 quotes present |
| `score_owner_verdicts.py` | the scorer; reads the header, resolves the column, no truncation |
| `t391_blind/T391_ANSWER_SHEET.csv` | 24 rows: 19 `Q3=Y` unquoted, 3 `Q2=Y`, 1 `Q1=Y`, 1 other |
| `config/eval_integrity.yaml` | `extraction_type: 0.60` declared, no anchor — the gap this closes |

---

## 10. POST-PASS STATE, 2026-11-15 10:49 — the owner did the work, and it bought more than recall

**Verified, not assumed.** `T391_ANSWER_SHEET.csv` carries **a quote on all 24 of its 24 rows**, including the
5 rows whose verdict is damage or no-principle — there the quote is the *evidence for the negative*, which is
exactly what `why_not` needs. (An earlier version of this section said "19 / 19 Q3 ticks with a quote": that
counted quote cells only on Q3 rows and never stated its denominator, so it implied 5 rows were unquoted.
They are not. BUG-1482.)

**One instrument defect found on read:** the file is saved as **cp1252, not UTF-8** — a plain
`utf-8-sig` read raises `UnicodeDecodeError` at byte 2744. This is the same class as the Excel round-trip
that retired `BUNDLE_REVIEW(old).csv`. Every reader of an `annotator_csv` / `t391_blind` sheet must try
`utf-8-sig` **then** `cp1252` and **declare which it used** in its output (added to BUG-1480's remedy).
**Manual step for the owner:** save the sheet as CSV UTF-8 on the next pass; nothing else changes.

### 10.1 The quotes are not all principles — and your notes already name the categories

Reading the 19 quotes with your own notes beside them, a three-way distinction appears that the current
rubric does not capture. This is the rubric, derived from your notes rather than invented:

| category | your note | example quote (abridged) |
|---|---|---|
| **PRINCIPLE** (transferable, reusable) | *"lot of theoratical domain specific principle"* (b13), *"higly valuable principles in all passage"* (b10, b11) | *"GloVe vectors allocate exactly the same representation to the word water regardless of the context, whereas BERT incorporates surrounding…"* |
| **PROCESS INSTANCE** (a described workflow, not a rule) | *"not principle maybe process instance"* (b06), *"not principles, maybe process instance, illus…"* (b08) | *"The move to the Internet has reduced the lead time needed to fill orders from three weeks to three days…"* |
| **TOOL INSTRUCTION** (a how-to for a specific library) | *"not sure if its tool instruction with process"* (b22), *"not sure if its tool instruction or principle"* (b23) | *"Define a Pydantic model with custom data validation on the password field…"* |
| **TIPS COLLECTION** (a list of advice) | *"collection of useful transferable tips, maybe"* (b03, b05, b07), *"lot valuable marketing tips"* (b15) | *"Here are six types of titles that you can adapt to your needs: 1. [Suspense…"* |

**Consequence for the sheet spec (§5):** `why_not` needs these four values plus `definition`,
`description`, `example`, `background`, `damaged`, `no_claim`. A binary Y/N would have made b22 and b13
both "Y", and they are not the same object. The distinction is exactly what the knowledge base needs to
be ontologically clean — a tool instruction is not a principle, and a tips list is not a principle, even
when both are true and useful.

**Confidence is recorded and usable:** b10/b11/b05/b09/b15 are `confidence 3`, b04/b06/b08/b18/b21/b22 are
`1`. The anchor should be scored at `confidence 3` alone first (the conservative core), then widened — the
same discipline `provenance_tiers` already uses to separate `human-blind` from `human-attested`.
