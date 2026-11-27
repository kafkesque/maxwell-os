# T-390 — Where each corruption surface must be caught (and whether current prevention is best)

Owner question, answered with the pipeline as it exists on 2026-11-27. Every "built /
designed / owed" below was read this turn, not recalled.

> **CORRECTION (2026-11-27, commit `9e1abab3`):** the "wire `detect_scrambled` at S1" claim in
> Surface 5 below is **superseded**. A read-only corpus-scale audit of the detector over the live
> S1 checkpoint (`stage1_chunk/corpus-pass-20261124/checkpoint.jsonl`) found it would HOLD
> **45,420 of 451,393 passages (10.06%)** at its published threshold `0.01` — a mass deletion,
> not a gate. All three component signals are confounded at corpus scale (chunk-boundary
> severance, justified-hyphen leakage, index-page references). The corrected path is in Surface 5
> below and in `governance/evidence/detect_scrambled_corpus_forensic_20261127.md`. Net effect:
> the two-column-interleave verdict changes from "wire detector at S1" to "route U+00AD to S0/S1
> repair + keep S4/S5/S6 backstop + re-scope T-412 to a coherence discriminator with a
> representative panel". No other surface's verdict changes.

## The irreversibility ladder (the one idea that decides every placement)

Corruption is cheap to stop until it crosses an irreversible transformation; after that it is
a re-acquisition problem, not a detection problem. The ladder, earliest to latest:

| # | Stage | What it bakes in irreversibly |
|---|-------|-------------------------------|
| 0 | S0 convert | the `.md` — decoder loss (U+FFFD) and truncation (STUB) are written to disk here; after this the character / content is gone and only re-acquisition recovers it |
| 1 | S1 chunk | segment boundaries are locked (text is still recoverable — a re-chunk is possible, which is exactly what T-413 forbids as a full rerun) |
| 2 | S1.5 embed | corrupted text enters the vector index — **the point of no return for knowledge**, because S2 clusters on embeddings and extracts FBs from whatever was embedded |
| 3 | S2 extract | FBs are extracted from (possibly corrupted) clusters |
| 4 | S4 merge/classify | FBs stamped + classified; a late stamp is a label, not a stop |
| 5 | S5 verify | NLI self-certifies — and a self-referential verifier cannot see a passage that agrees with its own destroyed source |
| 6 | S6 commit | corrupted rows become retrievable trusted knowledge |

The rule that follows: **a surface must be gated at the earliest stage where (a) it is reliably
detectable and (b) catching it there stops it before its irreversible rung.** A gate one rung
late is a backstop, not a prevention.

---

## Surface 1 — decoder loss (U+FFFD / mojibake)

*What it is.* U+FFFD is emitted when a byte cannot be decoded; the original character is gone
forever. `passage_gate.py` (built) documents it: "the one signal that a source passage has
IRRECOVERABLY lost characters."

*Where it becomes irreversible.* S0 convert — the replacement char is written into the `.md`.

*Current prevention.* Only `pipeline/passage_gate.py` at S1 (per-segment, before embed). It
stops the loss reaching S2 (correct backstop) but catches it a full stage *after* the loss
became irreversible, and cannot distinguish "re-convert this EPUB" from "re-acquire this book".

*Is it best?* **No.** The correct primary location is **S0 convert output**, before the `.md` is
written: the encoding axis of the five-axis `stage0_qa.py` design (U+FFFD count +
charset-normalizer + ftfy.badness). That is the one point where the gate can say "re-convert"
instead of "hold and re-acquire". Keep the S1 passage_gate as the fail-closed backstop for
anything that slips S0.

## Surface 2 — truncation (STUB)

*What it is.* A conversion produced a near-empty `.md` (≤1000 bytes) while its sibling container
is real (≥1 MB). 5 of 1,531 books.

*Where it becomes irreversible.* S0 convert — a stub is a conversion failure, trivially
detectable the moment the output is written.

*Current prevention.* `stage0_5_extract_metadata.py` counts stub/unreadable coverage (built),
and `source_quality.py` labels STUB at S4 (built). Neither is a fail-closed gate at S0.

*Is it best?* **No.** The correct location is **S0 convert output** — `max_text_bytes` check that
holds near-empty output immediately, before a stub ever reaches chunk/embed. The S4 STUB stamp
is the right *backstop* (it catches stubs whose sibling has since vanished), but spending an
entire S0–S3 run on a known-empty book is pure waste, and the S0.5 coverage count is a metric,
not a gate.

## Surface 3 — dirty / lossy (artifacts)

*What it is.* Two orthogonal things that must not be merged (C12, and it is the whole of
D-3469's anti-collapse rule):
- **DIRTY (non-lossy)** — markup leakage (56.9%), whitespace-loss word-joins (23.2%),
  page-number glue (12.5%), soft-hyphen splits (3.2%). Characters are intact → **repairable**.
- **DIRTY_LOSSY** — U+FFFD present (24 of 569 DIRTY books, 4.2%). Characters destroyed → this is
  Surface 1, not a repair.

*Where it becomes irreversible.* S1.5 embed — if the markup/joins/glue are not cleaned before
embed, they are baked into the vectors and every downstream FB is extracted from artifacted text.

*Current prevention.* `source_quality.py` labels DIRTY as "served, NOT certifying" at S4. There
is **no repair stage anywhere** — the artifacts ride into the embed unchanged.

*Is it best?* **No.** The correct location is **S0/S1 repair, before embed**: strip the
`markup_line_patterns`, de-join `join_patterns`, strip `page_number_glue` and `soft_hyphen`
during S0 convert or S1 prefilter (S1.3). DIRTY is a *repair* class (D-3478), and a repair that
happens at S4 is a label on a corpse. Keep the S4 stamp as "what remains after repair", never as
the repair itself.

## Surface 4 — scrambled rows (downstream contamination)

*What it is.* Rows that were extracted from scrambled sources and then **re-certified by S5's
self-consistency blindness** — the verifier checked the FB against the same scrambled passage it
came from. Measured: 286/286 SCRAMBLED-source FBs passed S5 untouched; 1,359 of 7,649 committed
rows are ALL-source corrupt, 758 live-retrievable as trusted knowledge.

*Where it becomes irreversible.* S6 commit — once committed with no reason column, the corrupt
row is retrievable trusted knowledge.

*Current prevention.* This is T-390 itself. `source_quality.py` stamps at S4 (built); **S5 now
reads the stamp and quarantines on `source_uncertifiable` before the verifier runs** (verified
this turn via `scripts/check_source_quality_consumption.py`: "S5 reads it: YES"); the S6 store
column (limb b) is **OWED, deferred to the delta pass by owner word 2026-11-18**.

*Is it best?* **S5 is now correct.** The remaining gap is S6: the store must carry a
`source_quality` column so a held row can never reach the served corpus by any route, and the
column must stay distinct from `classification_status` (they answer different questions:
source-certifiability vs classification-trust). That limb lands with the delta, not now.

## Surface 5 — two-column interleave (the source mechanism)

*What it is.* Clean ASCII in the wrong order — the left and right columns are each intact, woven
line-by-line. It emits no U+FFFD, no mojibake, no garbage run, so artifact-character gates
(BUG-181#1) score it 0.0 and pass it. This is the *source* defect that produces Surface 4's rows.

*Where it becomes irreversible.* S1.5 embed — the woven text enters the index; after that S2
extracts from it and no verifier can see the weave.

*Current prevention.* `source_quality.py` labels SCRAMBLED at S4 (book-level, `fragment_share >=
0.35`, two_column_suspect layer). S4 is **after** S2 extraction — too late to prevent embed
contamination. This turn landed `pipeline/detect_scrambled.py` (commit `19150ba7`): a
passage-level `fragment_severance = max(soft_hyphen_share, mid_clause_share, page_glue_share)`
detector, calibrated on a 24-row hand-checked subset at threshold 0.01 → precision 1.0, recall
0.8333, F1 0.9091. **A read-only corpus-scale audit (commit `9e1abab3`) then REJECTED wiring it:**
at threshold 0.01 it holds 45,420 of 451,393 passages (10.06%), because all three component
signals are confounded at corpus scale (see `governance/evidence/detect_scrambled_corpus_forensic_20261127.md`).

*Is it best?* **No — and the path below corrects the earlier "wire it at S1" claim.** The
corrected locations are:
1. **S0/S1 repair of the U+00AD leakage (primary for the repairable class)** — the soft-hyphen
   signal the detector leaned on is mostly *justified-text hyphenation leakage* ("knowl·edge of
   the human mind"), which is coherent, correctly-ordered, and **repairable** DIRTY (D-3478
   "DIRTY is a repair class"). Strip U+00AD + de-join in the S0/S1 repair step (Surface 3),
   *before embed*. This removes the largest confound and fixes the repairable share outright.
2. **S4 source_quality SCRAMBLED stamp + S5 consume + S6 column (backstop for genuine interleave)**
   — the book-level `fragment_share >= 0.35` stamp already catches the genuine two-column weave
   (it fired on 286/286 SCRAMBLED-source FBs), S5 already quarantines on it, and the S6
   `source_quality` column (owed to the delta) closes the retrieval route. This backstop remains
   correct even after repair destroys the soft-hyphen signal.
3. **Re-scoped T-412 passage detector (future, gated)** — a passage-level interleave detector must
   discriminate coherence/topic-jump, not hyphen presence, and must be calibrated on a
   REPRESENTATIVE panel (index pages, front-matter hyphenation, chunk-boundary severance). That
   signal is neural, which would introduce a resident model into the currently model-free,
   deterministic S1 admission path and collide with the BUG-1181 residency/scheduler class
   (AGENT_RULES §5: an unload of ANY resident model stops the scheduler every resident shares) —
   so T-412 stays OPEN until either (a) a deterministic coherence proxy passes a representative
   panel, or (b) the residency cost of one bounded detector is explicitly accepted against
   AGENT_RULES §5 / BUG-1181. The S0 layout reading-order axis of `stage0_qa.py`
   (Surya/RT-DocLayout) remains the cheap deterministic book-level pre-screen for the weave,
   independent of the hyphen confound.

---

## Net verdict on "is current prevention the best?"

| Surface | Best location | Current | Verdict |
|---------|--------------|---------|---------|
| decoder loss | S0 convert output | S1 passage_gate only | **not best** — add S0 encoding axis; keep S1 backstop |
| truncation | S0 convert output | S0.5 count + S4 label | **not best** — add S0 `max_text_bytes` gate |
| dirty/lossy | S0/S1 repair (pre-embed) | S4 label only, no repair | **not best** — add S0/S1 repair; keep S4 stamp |
| scrambled rows | S4 stamp + S5 consume + S6 column | S4 + S5 done; S6 owed | **S5 best; S6 owed to delta** |
| two-column interleave | S0/S1 repair (U+00AD) + S4/S5/S6 backstop + re-scoped T-412 | S4 stamp only; detector built but REJECTED at corpus scale | **not best** — route U+00AD to repair; keep S4/S5/S6 backstop; re-scope T-412 |

The missing pieces are now specified and either built or corrected: `detect_scrambled` was
built then REJECTED at corpus scale (forensic `9e1abab3` — re-scope, not wire);
`stage0_qa.py` five-axis gate is designed. What remains is **repair** (S0/S1 dirty cleanup incl.
U+00AD strip + de-join), **S0 convert-time gating** (encoding + stub + layout), **S6 column**
(source_quality, owed to the delta), and **T-412 re-scoping** (coherence discriminator +
representative panel). None of these is a rerun — see below.

---

# S0–S2 rerun posture (the "should anything be rerun?" question)

Given every development to date, **no full S0–S2 rerun is warranted.** The no-rerun principle
holds (T-413 grow-by-addition; BUG-1433 insertion instability; BUG-1689 a rerun re-inserts its
own principles; BUG-1632 a corpus cut orphans half the S2 quota). But three *additive, scoped*
corrections are in scope, and none of them is a re-chunk:

1. **Additive S0/S1 repair of the U+00AD / dirty artifacts** — stripping soft hyphens and
   de-joining runs in the S0/S1 repair step against the **next delta pass (T-413)**, never a
   re-chunk of the baseline; it can also run as a *scoped scan* over the existing S1 checkpoint
   to name which already-chunked segments carry repairable U+00AD, without re-keying any baseline
   segment. (The earlier "wire `detect_scrambled` at S1" plan is REJECTED by the corpus audit.)

2. **Scoped re-extract of corrupt sources only** (the already-approved post-hoc remediation) —
   let the running S2 corpus-pass finish; retroactive hold via the S5 source_quality gate (now
   built and consumed); re-extract only the corrupt sources, never the corpus.

3. **Additive S0 backfill for T-396 provenance stamp** — the provenance stamp is a backfill of
   existing S0 checkpoints, not a re-convert.

What must **not** happen: re-running S0/S1/S1.5/S2 to "apply the new detectors". Every one of
the new gates is additive and forward-looking; retrofitting them is a scan + hold, not a rerun.
The depth work (S4/S5) and the visual/governance work touch nothing in S0–S2.
