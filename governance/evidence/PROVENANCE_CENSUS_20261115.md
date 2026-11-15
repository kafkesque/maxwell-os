# Provenance census + L1 calibration — 2026-11-15

**Scope.** Read-only measurement. No library file opened for writing, no `.md` touched, no pipeline
stage run, no model called. Every number below is reproducible from a script named in §8.

**Why this document exists.** T-391's answer sheet, the L1 layout probe and the "609 re-acquire"
plan all rested on one unmeasured assumption: that we know *which source container* a derived `.md`
came from, and *what kind of text layer* that container holds. We did not. This document measures
it and corrects three prior claims that the measurement contradicts.

---

## 1. The instrument that matters is provenance, not plausibility

The 11 human-reviewed clusters in `annotator_csv/BUNDLE_REVIEW.csv` are the only human ground truth
in this engagement. Two facts about them, stated plainly:

- The `YOUR_VERDICT (which principles are really in the text?)` column is **fully answered**: 10 `NONE`,
  1 `ONLY GLM`. It answers *"is there a principle in this text?"* — a different question from the one §1
  asks. **CORRECTION 2026-11-15:** an earlier version of this document said the column was empty; that
  was an agent error (a truncated key lookup, BUG-1480), not a property of the sheet. The principle
  verdict is scored in `OWNER_VERDICT_SCORE_20261115.json` and D-3491.
- For **damage** the only human signal is free text in `note`.
- Of the 11 notes: **5 carry a damage judgement**, 1 calls the text a complex-but-readable method,
  **5 are blank**. A blank note is *unlabelled*, not "fine". Any earlier confusion matrix that
  treated blank as "other" was computing on an assumed label, not a human one.

Applying an explicit, printed damage vocabulary to the notes (`unusable, corrupt, corrput, bad ocr,
bad ocer, messy, just noise, doesn't make sense, garbage, scrambl`) gives the label set below.

### 1.1 What the damaged books actually are — measured

`cluster_37890` (human: *"unusable especially the 2nd passage it either corrupt"*) is a PDF whose
whole body text layer is:

| property | value |
|---|---|
| text spans on sampled body pages | 5,249 |
| spans in PDF render mode 3 (invisible) | **100 %** |
| font | **`GlyphLessFont`**, Type0 / Identity-H |
| `pipe_I` — standalone `|` tokens per 1,000 tokens | **28.65** |
| every other calibration book, same statistic | **0.00** |

A 100 %-invisible text layer set in `GlyphLessFont` is the signature of OCR software (OCRmyPDF,
ABBYY, Ghostscript-family) laying an invisible transcription over scanned page images. Its literal
text reads `| understand you were in love with the theater` and `| put up makelovenotporn.tv`:
**capital `I` was mapped to the pipe glyph.** The census scored this book `DIRTY / CLEAN_MINOR` —
it saw one page-glue line and nothing else, because a glyph substitution is not in its rule set.

`cluster_51600` (human: *"again bad ocr formatting conversion"*) is the same story: 100 % invisible
text layer, in `Courier`.

**Both** human-"damaged" clusters that are OCR-derived were called damaged by the reader
independently. **Neither** of the 7 native-text-layer books was. On this 9-book set the provenance
flag has precision 1.0 and recall 0.4 for "damaged".

### 1.2 What does not work — measured negatives

These are recorded because a negative result is the reason to stop building the wrong instrument.

| instrument | separation on the label set | verdict |
|---|---|---|
| L1 layout, **front** sample (pages 0..k) | tp 3 / fn 2 | incidental — front matter of designed/scanned books has no text layer at all (Millman pages 3–5: 0 chars), so it flags *"is this a designed book"*, not damage |
| L1 layout, **body** sample (stratified 15–85 %) | tp 1 / fn 4 | signal disappears once real pages are sampled |
| G1 lexical `oov_lower` (dictionary OOV, lowercase tokens ≥4) | damaged 0.13–0.21 vs unlabelled 0.18–0.25 | **no separation**; the one book humans called clean scored highest (0.249). Wordlist coverage of design/fiction vocabulary is too coarse |
| G1 `vowelless`, `short_line`, `nonword_ratio` | overlapping ranges | no separation |
| G1 `pipe_I` | 28.65 vs 0.00 | **perfect but single-cause**: a targeted artefact detector, not a plausibility statistic |

**Conclusion.** Statistical plausibility (dictionary OOV) is the wrong tool. Targeted artefact
detection is the right tool, and the highest-value missing artefact class is **glyph substitution**,
which is only possible when the text layer is a machine transcription — i.e. when provenance is OCR.
Provenance is the gate for which risks apply; artefacts then confirm.

### 1.3 L1 status

**L1 is not gate-ready, and no threshold on 11 rows (5 positives, 1 negative, 5 unlabelled) could be
justified.** Two defects were found and one was fixed during this pass:

1. *Fixed*: the probe sampled pages `0..k` (front matter). Added stratified body sampling.
   A 376-page book was being judged on its cover and imprint.
2. *Open (BUG-1476)*: the `.md` carries no recorded source container, so the probe measures an
   arbitrary same-name sibling.

Its remaining honest use is as a **diagnostic for native-text books only** (a native layer cannot
suffer OCR confusion, so layout is the only thing left to be wrong), and never as a gate.

---

## 2. Corpus-wide text-layer provenance

`provenance_census.py` over all 1,531 census rows (R1 probe, 10 stratified body pages each,
6 workers, ~105 s):

| text layer | rows |
|---|---|
| NATIVE (visible, real embedded fonts) | **662** |
| OCR (≥50 % invisible spans) | **67** |
| NO_TEXT_LAYER (0 chars in sampled body) | 3 |
| NO_SOURCE_PDF (container is EPUB/MOBI/HTML or absent) | 799 |

### 2.1 Severity × provenance

| severity | NATIVE | OCR | NO_TEXT_LAYER | NO_SOURCE |
|---|---|---|---|---|
| CLEAN | 266 | **9** | 2 | 100 |
| CLEAN_MINOR | 76 | **10** | 0 | 48 |
| DIRTY | 22 | 9 | 0 | 380 |
| DIRTY_LOSSY | 20 | **0** | 0 | 4 |
| SCRAMBLED | 278 | 39 | 1 | 262 |
| STUB | 0 | 0 | 0 | 5 |

**19 books are currently served as-is (`CLEAN` / `CLEAN_MINOR`) while their text is an unverified
machine transcription.** Includes *Decisive* (Heath), *Systems Thinking, Systems Practice*
(Checkland), Saussure's *Course in General Linguistics*, Dondis' *A Primer of Visual Literacy*.
This is a trust violation, not a cosmetic one: S4 marks these `SERVABLE` and S2 extracts from them
with no OCR-quality caveat anywhere in the chain. → **BUG-1477**.

### 2.2 DIRTY_LOSSY is mostly a converter bug, not lost information

The prior position ("U+FFFD is information-theoretically unrecoverable, therefore re-acquire") is
true of the *byte* and false of the *book*. Measured per book — does the **source** text layer
contain U+FFFD?

| finding | rows |
|---|---|
| source text layer contains **zero** U+FFFD → re-extraction recovers the text | **19 / 24** |
| source itself contains U+FFFD → genuinely lost, re-acquire or quarantine | **1 / 24** (*Generative Deep Learning*, 3 marks) |
| no source PDF (EPUB/MOBI path) → check the container before concluding | **4 / 24** |

So the replacement characters were *manufactured by the converter* in 19 of 24 cases. Those are
**losslessly repairable by re-extraction**: `tokens(out) == tokens(source layer)`, because the source
layer still holds the author's characters. → **BUG-1478**; corrects the scope of D-3481.

### 2.3 The "312 downloads" figure was wrong by two orders of magnitude

The 609-row remediation population, re-classified by container presence and metadata identity:

| class | rows | action |
|---|---|---|
| container on disk (`.pdf` or `.epub`) | **422** | **re-convert. Zero download.** |
| no container **and** no author+title metadata | **180** | **identity unresolved** — notes, web clippings, dissertations, a DOI article; metadata extraction has only ever run on 970 of 1,531 rows, so absence of a record is *not* proof of not-a-book. Resolve identity first (S0.5 pass + provenance), do not download. |
| no container, real author+title book | **7** | **download** (after identity confirmation; one is a DOI article, obtainable by DOI not by book acquisition) |

Severity mix of the 422 reconvertable: SCRAMBLED 394, DIRTY_LOSSY 23, STUB 5. → **BUG-1479**.

---

## 3. What this changes in the plan

1. **R1 provenance becomes the first admission rung — before any quality statistic.** It is a
   boolean fact about the file (invisible-span share, font name), needs no threshold, no OCR run,
   no LLM, and costs one pass. Content whose text layer is OCR is admitted as
   `ADMIT_LABELLED(OCR)` and can never be `ADMIT_CERTIFIED` without an OCR-quality check.
2. **R1 must run before chunking**, and the label must be persisted on the chunk, or downstream
   stages cannot know they are reading a transcription. → D-3487.
3. **DIRTY_LOSSY disposition splits on the source, not on the derived file.** Source clean →
   lossless re-extraction (19). Source lossy → quarantine / re-acquire (1). Unknown → resolve (4).
   → D-3488.
4. **No download list is issued until identity is resolved.** The download set is 7, not 312; the
   180 need identity, not acquisition. → D-3489.
5. **L1 is demoted to a native-only diagnostic**; the statistical plausibility family (G1 OOV) is
   withdrawn as a gate candidate on measured evidence. → D-3490.
6. The keystone is unchanged and now sharper: **stamp `source_container_path` +
   `source_container_sha256` + `text_layer` at the S0 write**, so the census, the gate and the
   downstream stages all read the same container the text actually came from. → BUG-1476 (R5 diff).

## 4. Hidden conflicts and future tax in this path

- **The census's sibling lookup keys on a filename stem.** With `.md`-only corpus (D-3485) the stem
  must resolve into `education/`; today 610 of 612 corpus containers are byte-identical duplicates
  of `education/` (BUG-1475), so the lookup silently works *for the wrong reason*. Remove the
  duplicates before trusting the lookup.
- **Deleting a duplicate container flips every dependent `sibling_max_bytes` to 0**, which makes
  every book a `STUB` by rule. The repoint to `education/` must land in the same change.
- **A provenance stamp on new conversions only** leaves 1,531 legacy rows unstamped. The gate must
  therefore treat "no stamp" as `UNKNOWN`, not as `NATIVE` — fail-closed.
- **OCR-derived books that are `CLEAN` cannot simply be held**: 19 books would leave S4 with no
  servable source for their clusters. `ADMIT_LABELLED` (serve, but never as certified corroboration)
  is the correct state, not `hold`.
- **Re-running S0 on the 422 will overwrite the derived `.md` in place** (pandoc `-o`,
  `write_text`, `safe_write(force_shrink=True)`), so the S0 checkpoint row must be dropped or a
  resume will skip the book and leave a hole no later stage can see. Backup first.

## 5. Manual steps the owner must do (nothing here is automated)

1. Nothing, for this document — it is read-only. No file was altered.

## 6. What is still unverified

- n = 9 books for the provenance-vs-human-verdict claim. Directional, not calibrated.
- The 180 unresolved-identity rows are unresolved; any statement about them is provisional.
- The 4 DIRTY_LOSSY rows with an EPUB/MOBI container: their containers were not opened for this
  measurement.
- OCR *quality* (as opposed to OCR *presence*) is not measured. `pipe_I` detects one substitution
  class; a general OCR-quality score would need a character-confusion model, which is not built.

## 7. Receipts

| artefact | what it holds |
|---|---|
| `governance/evidence/provenance_census.jsonl` | 1,531 rows: rel_path, census class+severity, source container, text_layer, invisible_frac, glyphless_frac, top_font |
| `governance/evidence/L1_CALIBRATION_20261115.json` | 11 labelled rows, both sample modes, confusion tables, printed label rule |
| `governance/evidence/r1_textlayer_probe.py` | the R1 instrument (READ-ONLY) |
| `governance/evidence/l1_layout_probe.py` | L1 with stratified body sampling (READ-ONLY) |
| `governance/evidence/g1_lexical_probe.py` | the G1 plausibility experiment, incl. the negative result (READ-ONLY) |
| `governance/evidence/provenance_census.py` | the corpus-wide driver (READ-ONLY) |
| `governance/evidence/l1_calibrate_20261115.py` | the calibration driver, label rule printed (READ-ONLY) |

## 8. Reproduce

```bash
export PATH="/opt/homebrew/bin:$PATH"                      # pymupdf/pandoc live here
/Users/barn/miniforge3/bin/python3 governance/evidence/l1_calibrate_20261115.py
/Users/barn/miniforge3/bin/python3 governance/evidence/provenance_census.py
```
