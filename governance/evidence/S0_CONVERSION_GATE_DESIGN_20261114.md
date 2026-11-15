# S0 CONVERSION ADMISSION GATE — DESIGN (2026-11-14)

**Status:** design, pre-implementation. Nothing here is applied to the frozen corpus (D-3463).
**Scope:** the boundary between `stage0_convert.py` and `stage0_5_extract_metadata.py`.
**Purpose:** a book either enters S0.5 with a *receipt* saying what the conversion preserved, or it does not enter.

---

## 1. The failure this closes, stated as a predicate

Today the pipeline has no definition of "the conversion worked". Consequently every downstream stage inherits
whatever the converter produced, and the first instrument that notices is a human reading a bundle.

> A conversion is **GARBAGE** when the text layer does not preserve the *reading order* and the *word boundaries*
> of the source, or when it preserves text that is not body prose.

Six signatures are measurable. Each has a detector and a published basis. **Nothing below is an assumption;
the tool and the paper are named and were opened on 2026-11-14.**

| # | Signature | Detector | Verified basis |
|---|---|---|---|
| G1 | OCR character corruption | per-word OCR confidence; out-of-dictionary token rate | Tesseract emits hOCR (`tesseract in.png - -l eng hocr`) — verified in tesseract's own Command-Line-Usage docs. hOCR carries per-word confidence; dictionary-word-rate is the classic post-OCR estimator. |
| G2 | Two-column interleaving | projection profile on x-coordinates → gutter detection; then reading-order violation score | O'Gorman, *The Document Spectrum for Page Layout Analysis*, IEEE TPAMI 15(11), 1993 — the projection-profile method is the canonical non-ML algorithm for this. |
| G3 | Page furniture interleaving | repeated-line detection across pages (headers/footers repeat, body does not) + TOC pattern (dot leaders, `digit . :` runs, >3 leading enumerators) | measured in this repo: 24 / 2,064 S2 rows carry TOC furniture inside `evidence_passages` (BUG-1471) |
| G4 | Whitespace loss / word joins | space-less token test: tokens over N chars with no valid dictionary segmentation | measurable with a local word list; no external dependency |
| G5 | Soft hyphen, U+FFFD, markup leak | direct codepoint census + HTML-entity census (`&gt;`, `&amp;`, `!image`) | Unicode UAX #14: U+00AD SOFT HYPHEN is a *format* character, invisible except at a line break — so its survival into text is always a conversion artefact. measured: 70 / 2,064 rows carry residue (BUG-1471) |
| G6 | Layout failure / page loss | block-coverage: extracted block area ÷ page area, per page | PyMuPDF `page.get_text("blocks")` returns block bounding boxes (docs page verified); pdfplumber returns word bboxes with `x0/x1` (README verified) |

### Why `fragment_share` is NOT the detector
The existing census proxy separates the 11 human verdicts with zero overlap, but the library median is 0.291 and
38.2% of books sit above the 0.35 cut. Fragment lines are 0.3%–44.9% structural, mostly ~11% — the rest is short
PROSE. High fragment share means "not running prose", which is equally true of a broken two-column scan, a caption-
built design monograph and a poetry collection. It is an **eligibility** signal (D-3471), never a corruption verdict.

---

## 2. The gate is an ADMISSION gate, not a repair pass

Repair is optional and must be non-lossy. Admission is mandatory. A book that fails never reaches S0.5.

### States (exactly one per book per conversion attempt)

| State | Meaning | Downstream |
|---|---|---|
| `ADMIT_CERTIFIED` | every page measured, all six signatures under threshold | served as trusted (D-3472 allow-list) |
| `ADMIT_LABELLED` | measured, one or more signatures over threshold but text is usable | served with the label visible, never as trusted |
| `REPAIR_THEN_READMIT` | non-lossy defect only (G5, and G3 for furniture that can be stripped by rule) | repaired → re-measured → re-admitted |
| `REJECT_RETRY_CONVERTER` | G1/G2/G4/G6 failure, a better rung exists | the ladder in §3 runs |
| `REJECT_SEEK_SOURCE` | ladder exhausted, the source itself is the defect | acquisition list |
| `REJECT_PERMANENT` | ladder exhausted, no clean source exists | quarantined with receipt, **never deleted** (D-2630) |

**Fail-closed:** no receipt → not admitted. Converter crash → not admitted (today a crash yields a near-empty stub that
flows into S0.5; five such books are measured). Unmeasurable → `UNVERIFIED`, retained, never presented as trusted.

---

## 3. The ladder — every rung writes a receipt

Each rung is cheap→expensive and refuses to run if the rung above it already decided. The rung *is* provenance.

- **R0 — fingerprint (no conversion, milliseconds).** container sha256 + page count + "does a text layer exist at all".
  Kills the STUB class before anything expensive happens.
- **R1 — text-layer probe (deterministic, no model, seconds).** PyMuPDF `get_text("blocks")` on a stratified 12-page
  sample (front matter, body, back matter, plus 9 uniform). G2/G3/G4/G5/G6 are all measurable here. **This single rung
  would have caught `cluster_37890`** — a multi-column design book flattened by a PDF text layer — because the gutter
  is visible in the block x-coordinates even when every character is clean ASCII.
- **R2 — layout-aware conversion.** Docling (Auer et al., *Docling Technical Report*, arXiv:2408.09869 — verified) with
  its layout model, which is trained on DocLayNet (Pfitzmann et al., KDD 2022, arXiv:2206.01062 — verified: 11 layout
  classes, human-annotated, explicitly built because PubLayNet/DocBank lack *layout variety*). Docling is **already a
  declared S0 dependency**, so this rung adds no new vendored code.
- **R3 — OCR with confidence.** Only where the text layer is absent or fails G1. Tesseract → hOCR; a page whose mean
  word confidence is below threshold is a *rejected page*, not a low-quality page.
- **R4 — cross-converter agreement (this is the detector for failures nobody has named yet).** Convert the same sample
  with two independent backends (e.g. Docling vs PyMuPDF blocks vs `pdftotext -layout`) and compute token-set agreement
  per page. **Two independent parsers that disagree are telling you the source is ambiguous** — no named detector has to
  know *why*. This is the honest answer to "potential hidden ones": disagreement is the universal detector.
  LayoutParser (Shen et al., ICDAR 2021, arXiv:2103.15348 — verified) is the fallback third opinion if two agree and the
  human still disputes.
- **R5 — source substitution.** All rungs failed → `REJECT_PERMANENT` or `REJECT_SEEK_SOURCE`. The book is *not*
  converted, *not* deleted, and *not* passed on.

### Non-negotiable: never average, never pick by length
Choosing the longest output rewards the converter that hallucinates most. The rung that wins is the highest rung that
returns `ADMIT_*`; ties are broken by measured signature count, never by output size.

---

## 4. "Self-learning" must be bounded or it learns noise

The gate may **calibrate**: fit thresholds on a labelled validator set (the 11 human verdicts, T-391's 30, and every
future verdict written back). It may **never mutate thresholds online**.

Measured reason: the same model asked twice agrees with itself 35%, while grounding on the same passages agrees 98%.
An unlabelled feedback loop therefore fits annotator noise, not conversion quality. Concretely:

- thresholds live in `config/conversion_gate.yaml`, versioned;
- every threshold change carries a validator-set receipt (which bundles, which verdicts, which confusion matrix);
- a threshold may not move without lowering the validator error rate *and* not raising false rejects on the control set.

That is supervised calibration — an honest, auditable loop. It is not "the converter learns"; it is "the *gate's
criteria* are re-fitted against human verdicts", which is the only version that can be defended.

---

## 5. What this prevents — one line each

| Observed failure | Caught at | rung |
|---|---|---|
| `cluster_37890` — two-column design book flattened, human called it corrupted | gutter in block x-coordinates | R1 |
| `cluster_51600` — "again bad ocr formatting conversion", rated ALL-SCRAM | reading-order violation | R1 |
| 5 STUB books (near-empty output) | no text layer / coverage ≈ 0 | R0 |
| TOC + page numbers used as evidence (24 rows) | G3 furniture detector | R1 |
| `!image` / `&gt;` in evidence (70 rows) | G5 residue census | R1 |
| A defect nobody has thought of yet | cross-converter disagreement | R4 |

---

## 6. Cost and ordering

R1 is deterministic, single-pass, no model, no GPU: 1,531 books × 12 pages of block coordinates. The source-quality
census already runs the whole library in **8.5 s**; R1 is the same order of magnitude if it samples rather than reads
whole books. **Measure it, do not estimate it** (D-3273).

Ordering constraint that must not be violated: the gate is worth nothing if the *census that S4 consumes* is still
BUG-1468-shaped. So BUG-1468's severity tiers land **before** D-3472's predicate is enforced at read time, and the gate
lands **before** the next admission batch — never applied to the frozen 1,531.

---

## 7. What is deliberately NOT in this design

- No image-deskew / binarisation work: that is upstream of the PDF, and no measured failure in this corpus needs it.
- No LLM in the gate. A model that judges conversion quality is a generator judging a generator, and it costs GPU time
  per page. Every detector above is deterministic and free. If a model is ever added it must be a *different family*
  and its output must be a fourth opinion, never the decision.
- No deletion of failed output. Quarantine + receipt, per D-2630.
