# Figures, tables and excerpt scope — measured, and what to do (2026-11-15)

**Status: analysis + three-tier plan. Nothing implemented.** Read-only measurements only.

---

## 0. Your point, restated so we can agree on what is being claimed

You are saying three separate things. They have different sizes and different fixes, and collapsing them is
what makes the question feel unanswerable:

| # | your point | what it would break | how it can be detected |
|---|---|---|---|
| **P1** | prose references a figure/table/diagram that is not in the text, so the reader cannot see what is being explained | a claim that is only true of the picture gets asserted as if the words said it | count figure refs with no referent |
| **P2** | figures carry meaning the caption does not capture, so even a caption is not the picture | the principle is in the drawing, not in any sentence | captions absent next to the figure |
| **P3** | passages refer to *other* passages/sections, so an isolated chunk is read as if it were the whole argument | the model asserts a scope the excerpt does not support | pointer phrases + cross-references |

**Yes, I understand the point, and it is a real grounding risk — not a philosophical one.** But its size is
measurable, and the measurement changes the strategy. What follows is not a reassurance; it is counts.

---

## 1. P1, measured: the corpus does not omit its figures — it *points at files that were never written*

| measurement | value |
|---|---|
| `.md` files in the corpus | 1,531 |
| files carrying at least one image reference | **564 (37 %)** |
| image references (`![](…)`) | **57,709** |
| of those, resolvable to an existing file | **0** |
| **dangling** | **57,709 (100 %)** |
| embedded base64 images (`data:image`) | 69 |
| pipe-table lines preserved as text | **51,554** in 419 files |
| grid-table rule lines | 18,456 |

**Tables survive** as text (pandoc pipe tables) — the table concern is much smaller than the figure concern,
and it is a *chunk-boundary* concern (a table split across two chunks loses its header row), not a
disappearance concern.

**Figures do not survive, and worse, the text still says they are there.** This is a historical consequence,
now verified in code: BUG-918 (2026-10-18) found S0 producing "image dumps" (one book 895 MB, 95 `data:image`
blobs) and the fix was to stop embedding images. The images were therefore never written beside the `.md`,
while pandoc kept emitting `![](image_rsrc3E9.jpg)`. `pipeline/stage0_convert.py` names the KindleUnpack case
explicitly: *"the markdown carries `![](images/00003.jpg)` with no image bytes beside it."*

**And S1 already erases the evidence of the loss.** `pipeline/stage1_chunk.py:55` lists the image line in
`SKIP_PATTERNS`, so `clean_line()` returns `None` and the line is dropped with **no record on the segment**.
Measured consequence: only **1 of 2,064** S2 evidence rows contains an image marker.

So the pipeline neither shows the figure nor records that it was there. The model sees "as shown in Figure 3"
and a paragraph that follows the picture's logic.

## 2. P2, measured: the caption is *not* usually next to the figure

This is the measurement that decides the architecture:

| | value |
|---|---|
| image lines in the corpus | 13,665 (in 463 files) |
| with a caption-like line within ±3 lines | **1,142 (8.4 %)** |
| without | **12,523 (91.6 %)** |

The "we will just use the captions" plan recovers **8.4 %** of figures. It is not a solution; it is a partial
cleanup. Where captions *do* exist they are genuinely useful (*"Figure 1. A hologram is produced when a
single laser light is split into two separate beams…"*), which is exactly why it is worth keeping them — but
it cannot be sold as "the full picture".

## 3. P3, measured: explicit outward pointers are a minority of passages

| over the 2,064 S2 evidence rows | value |
|---|---|
| contains a figure/table mention | 56 (2.71 %) |
| contains a figure/table **pointer** ("as shown in", "see Figure 4") | 52 (**2.52 %**) |
| contains a section/chapter cross-reference | 142 (**6.88 %**) |

So on the evidence the model actually reads today, the *explicit* outward dependency is roughly **one row in
forty**. The *implicit* dependency (prose whose logic assumes a picture it never names) cannot be counted and
should not be guessed at — which is precisely why the fix has to be a **declared boundary**, not a bigger
context window.

## 4. The ontology that makes this tractable (and that Maxwell OS already holds)

Maxwell OS is not a general "understand the book" system. It is a store of **principles whose every claim is
warranted by quotable text** — that is what S5's NLI check, the `evidence_passages` field and the
`(source_book, excerpt_sha16)` anchor exist to enforce.

Under that ontology the question "how do we capture the figure?" has a precise answer:

> A figure can support a principle **only through a sentence**. If the meaning exists only in the drawing,
> there is no quotable warrant, therefore **no FB may be extracted from it** — not "we extract it badly",
> but "it is not admissible evidence". The honest state for such a passage is `NOT_TEXT_WARRANTED`, recorded,
> not invented.

This is not a limitation invented to avoid work. It is the same rule that already rejects a claim whose
quote does not appear in its source. It also means: **the moment we let a model describe a figure and treat
that description as evidence, we reintroduce exactly the failure we measured last week** — 4.35 % claim
precision, with every quote real and the claims still wrong (D-3491). A machine's description of a picture
is not the author's sentence, and it must never be silently promoted into one.

## 5. The three-tier plan

### Tier 0 — stop the pretence, keep what is real (deterministic, no model, no re-keying)

1. **A figure locator on the segment, not in the text.** S1 already detects image lines (`SKIP_PATTERNS`).
   Instead of dropping them silently, attach `figures: [{ordered_index, ref, caption_if_adjacent}]` as
   **additive metadata on the segment record** — not inside the chunk text. *Why this matters:* changing the
   chunk text re-keys the segment sha256, which invalidates the byte-identical re-extraction property
   (D-3480) for 463 books. Metadata does not re-key anything.
2. **Caption capture when adjacent** (the 8.4 %), carried as `caption` on the figure entry.
3. **A declared placeholder in the S2 prompt**, not in the store: "this evidence contained N figures; their
   captions, where present, are X; do not describe or infer a figure you were not given."
4. **A hard admissibility rule**: an FB's `evidence_passages` entry must be a sentence from the text. A
   figure locator may be *cited* on the FB (so a human can look), but never *quoted as the warrant*.

Cost: one pass over S1, no model, no re-run of S2. Reversible by deleting a field.

### Tier 1 — make the page reachable (after the principle anchor exists)

5. **Externalise images at S0 to a declared sidecar tree** — `knowledge pipeline/assets/<book>/<image>` —
   and keep `books/` md-only (D-3485 stays intact; assets are a *sibling* tree, not corpus content).
   Then a `![](assets/…)` reference resolves and the dead-link class disappears at the source.
6. **Retrieval-time adjacency, not extraction-time flattening**: when a served FB cites a figure locator, the
   serving layer can surface the image (to a human, or to a vision model *outside* the evidence path). The
   picture is never converted into a claim; it is *shown beside* one.

Cost: an S0 change (asset export) + a serving field. No change to the knowledge store's ontology.

### Tier 2 — deferred, with a written trigger

7. **Vision captioning of figures** (a local VLM producing captions as *derived* text, stamped
   `gen_model`, never `human`, never counted as a quote) — **only when both** hold:
   (a) the principle anchor exists so precision can be measured (T-400/D-3491), and
   (b) a measured residual of rejected proposals is attributable to figure-dependent passages.
   Until then it is complexity with no instrument to justify it — the L1 mistake, repeated.

## 6. Hidden conflicts and future tax (each one was checked against the registers)

1. **D-3480 byte-identical re-extraction vs any text change.** Replacing an image line with a placeholder
   changes chunk text and therefore segment hashes for 463 books. Tier 0 avoids this by keeping chunk text
   untouched. This is the single most important implementation constraint in this document.
2. **D-3485 corpus-is-md-only vs storing images.** Images must live in a *sibling* tree; putting them back
   inside `books/` re-creates BUG-918's bloat and violates the declared corpus shape.
3. **BUG-918's fix is what created the dead links.** Any "restore the images" proposal must state how it
   avoids the 19 MB `data:image` failure. The answer is files-on-disk + a manifest, never base64 in the `.md`.
4. **The census counts image markdown as a DIRTY artifact.** Measured share: median image-share-of-markup is
   only **0.007**, and 64 of 529 markup rows are ≥50 % image lines. So the bias is *small* — I expected it to
   be large and it is not. Recording that negative result so nobody re-opens it: **"DIRTY mostly means
   illustrated" is FALSE.**
5. **A scope declaration may lower recall.** Telling the model "do not assert beyond this excerpt" will make
   it refuse more. That is acceptable only if measured; it must be scored on the anchor, not assumed good.
6. **Table chunk-splitting is unmeasured.** 51,554 pipe lines exist and no check currently ensures a table's
   header row stays with its body. Flagged, not fixed — it is a smaller risk than figures and a different fix.

## 7. Is this safely tackleable, or is it complexity for its own sake?

**Tier 0 is safe.** It is metadata, it is reversible, it touches no hash, and it removes a real
hallucination vector (a model told "Figure 3" with no Figure 3). **Tier 1 is safe and cheap once the corpus
has an assets tree.** **Tier 2 is where the complexity lives**, and the honest answer is: do not build it yet —
you would be adding a model, a cost and a new failure surface to fix a defect whose measured share of
evidence rows is 2.7 %, while the dominant defect (95.65 % of adjudicated proposals rejected) is sitting
unmeasured-to-fixed in the text itself.

## 8. Receipts

| artefact | holds |
|---|---|
| `governance/evidence/FIGURE_REFERENCE_AUDIT_20261115.json` | all counts in §1–§3 |
| `governance/evidence/figure_reference_audit.py` | the instrument (READ-ONLY) |
| `pipeline/stage1_chunk.py:50-56` | `SKIP_PATTERNS` — where the image line is dropped |
| `pipeline/stage0_convert.py:400-402, 440-444, 533-565` | the KindleUnpack note, the `--image-export-mode` history, the embedded-image ceiling |
| `governance/buglog.md` BUG-918 | why images stopped being embedded |
