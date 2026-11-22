# MARKET RESEARCH 2026-11-22 — the extraction-variance root cause and the identity/merge layer it forces

**What this file is.** A focused re-sweep answering ONE live question with external evidence, not a
re-statement of the 30 prior research files: *given that stage2_extract is the sole divergent stage
(`RERUN_REPRODUCIBILITY_AUDIT_20261122.md` §2b — S0–S1.5 bit-identical, S2 reproduces 1 of 521 bodies),
what does the literature actually offer to (a) reduce that variance at the source, and (b) make the
identity/merge layer — not the sampler — carry reproducibility?* Every external source is fetched and
read in this session (VERIFIED-TODAY) or marked KNOWN (training knowledge, a candidate not a finding).
Verdict vocabulary is D-3038 (`ADOPT`/`ADAPT`/`REFERENCE`/`REJECT`).

---

## 1. The two problems this sweep must not collapse

| problem | where it lives | what it is | what it is NOT |
|---|---|---|---|
| **variance** | S2 decode | greedy decode at temp 0.0 is not bit-reproducible on a continuously-batching server: batch composition changes the FP reduction order and flips argmax tokens (audit §2b) | semantic drift — inspected bodies are paraphrase-identical |
| **identity** | S6 write | `fb_id = sha256(name\|definition)` is generation-sensitive, so a reworded body is a *new row*, not an *amend* (audit §2) | a chunking/taxonomy/NLI defect — those stages reproduce |

Any technique that claims to "fix the rerun problem" must say which of the two it touches. A technique
that only reduces variance but leaves `fb_id` generation-sensitive still re-inserts 41.5% on the next
rerun; a technique that only dedups but leaves S2 free to paraphrase never converges on a single body.

---

## 2. The literature, verified this session

| source | what it is | relevance to Maxwell | verdict |
|---|---|---|---|
| **Self-Consistency** (Wang et al., arXiv:2203.11171, v4 2023) | sample N diverse reasoning paths, marginalise to the most consistent answer, instead of one greedy path | the correct *recall-raising* shape: N decodes → vote/merge. But it is a **sampler** remedy — it raises recall and averages paraphrase, it does not make the body deterministic | **ADAPT** — as an *optional* recall tier, never as the reproducibility guarantee |
| **SemDeDup** (Abbas et al., arXiv:2303.09540) | embeddings from a pre-trained model identify and remove *semantic* duplicates (not exact) — removes ~50% of LAION at minimal loss | the canonical proof that embedding cosine is a *dedup primitive*, and that it works at web scale | **ADAPT** — it is exactly the Phase B.2 primitive, with the same caveat (relatedness ≠ paraphrase) |
| **Self-RAG** (Asai et al., arXiv:2310.11511) | reflection tokens decide *whether* to retrieve and *whether* a passage supports a claim; attribution to retrieved spans | the span-cited grounding discipline Maxwell already half-owns (verbatim evidence passages measured 2026-11-14); the "does this passage support the claim" reflex is S5's job | **REFERENCE** — reinforces that grounding is a *verifier* responsibility, not a generator one |
| **CRAG** (Corrective RAG, Yan et al., arXiv:2401.15884) | a lightweight retrieval evaluator scores retrieved docs; bad retrieval triggers corrective re-retrieval | the pattern for the future-batch intake: score a new passage for *information value* before it is allowed to amend a principle | **ADAPT** — the "add value or filter as duplicate" gate the owner asked for is a retrieval-evaluator in miniature |
| **Guided/grammar-constrained decoding** (Outlines, Willard & Louf, arXiv:2307.09702) | generation as FSM transitions; enforce a regex/CFG/JSON schema by masking the vocabulary | **reduces** free-form paraphrase by constraining the *surface form* of the S2 output to a fixed JSON schema — but it does **not** remove the decode-level batch non-determinism that still flips the *values* inside the schema | **ADAPT** — as a schema-stability lever, not as the reproducibility guarantee |

**KNOWN (not re-fetched, candidates only):** JSONformer and OpenAI structured outputs (schema-constrained
decoding in production); `temperature=0` + `do_sample=False` "determinism" is widely documented as
*not* portable across batch sizes/hardware — which is precisely the audit's continuous-batching finding.

---

## 3. What the sweep changes (and what it does not)

1. **No external technique removes S2 non-determinism on this hardware.** Continuous batching is a
   throughput choice (audit: decode is 80% of wall clock, `CONTEXT_INDEX.md` 0b). Turning it off for
   batch=1/serial decoding would make greedy decode closer to reproducible but at a large wall-clock cost,
   and still not a *guarantee* (FP non-associativity survives batch=1). **The sampler cannot be made the
   reproducibility layer; stop trying** (audit §6.5).
2. **The identity layer is where every cited technique converges.** Self-consistency (N samples → merge),
   SemDeDup (embedding dedup), and CRAG (value-gate a passage) are all *downstream* of generation. Maxwell
   has already built the deterministic half (concept_key reader, `stage6_concept_gate.py`) and has
   **already calibrated the embedding tier** (`phase_b_calibration_20261122.json`: threshold 0.85 →
   definition-cosine FNR 10.4% / FPR 0.019% on the full pair matrix; name-cosine AUC 1.0 on the
   name-stable set). The unbuilt item is the *wiring*, not the science.
3. **The owner's future-batch requirement is CRAG in miniature** — a passage-level "does this add
   information value to the principle's definition/boundary/consequence/mechanism/elaboration" gate,
   falling back to duplicate-suppression when it does not. No new science is needed; the pattern is
   established and the vocabulary already exists in `pipeline/edition_merge.py`.

**Recommendation, updated from all prior files:** the single highest-leverage external adoption is
**not** a new model or solver — it is finishing the two-gate identity layer that is already ratified
(D-3118) and already calibrated (Phase B.2 at 0.85, review-only) and then adding the CRAG-shaped
*information-value intake gate* for future batches. Everything else in the research corpus is either
adopted, adapted, or superseded by this.

---

## 4. ADDENDUM (owner clarification, 2026-11-22) — the requirement is THREE identity layers, not one

The owner's refined future-batch rule splits into two source cases — *same source, new edition/version*
(ingest only the genuinely-new, value-adding parts; drop if nothing new) and *never-seen source* (process
as new). That is not one problem, it is **three layers**, and the pipeline has only partially built each:

| layer | question it answers | technique | Maxwell's state |
|---|---|---|---|
| **A. source identity** | "is this a new *edition* of a book I already have, or a new book?" | document resemblance/containment (Broder 1997 MinHash), SimHash (Charikar 2002), Winnowing local fingerprinting (Schleimer et al. 2003), record-linkage (dedupe.io) | metadata exists (`book_metadata.py`, `acquisition/adapters.py`) but edition detection is **unreliable** — BUG-1682: first-ISBN harvest, 313/695 books carry multiple ISBNs; no content-based source fingerprint |
| **B. edit-stable chunking** | "which *parts* of the new edition are genuinely new?" | content-defined chunking / rolling-hash (FastCDC; a 2026-10-09 arXiv benchmark VERIFIED-TODAY shows CDC is modular: byte-level cut-point condition + size-normalisation/min-max layers) | **GAP.** `stage1_chunk.py` is fixed word-window (~300 words, ~50 overlap), content-**addressed** (`segment_id = make_hash_id(chunk_body)`) but **not edit-stable**: an insertion in chapter 2 shifts every downstream boundary, so unchanged text re-chunks into new ids. The SHA-256 dedup only catches *pure appends*, not edits. |
| **C. principle identity** | "is this a *reworded* principle I already hold?" | concept_key (deterministic) + embedding recall (SemDeDup-style, name+definition cosine) | deterministic half LANDED (`stage6_concept_gate.py`); embedding tier calibrated (0.85, FNR 2.1%) but **unwired** (BUG-1689) |

**What this means, noobproof:** your "new edition → only new parts" requirement is a *chunker* problem
(layer B), not a *dedup check*. Today's chunker cuts by word count, so when a book is edited, the cut
points move and everything after the edit looks "new" even when it isn't. The industry fix is
**content-defined chunking** (cut where the *content* says to cut, not where a word counter says), which
keeps cut points fixed across edits so only genuinely-changed regions produce new chunks. Layer A tells us
*that* a source is a new edition; layer B tells us *which parts* are new; layer C guarantees that even the
new parts, once extracted, don't re-phrase a principle we already hold.

**Updated recommendation, now covering the clarified rule:** land the layers in dependency order **C → B → A**.
C (Phase B.2, calibrated, review-only) is the foundation — every other layer assumes reworded principles
already converge instead of accumulating. B (edit-stable chunking) is what makes "same source, new edition"
cheap and correct. A (source fingerprint) is what makes "new source" trustworthy. A full S2–S6 rerun is
**not** warranted: unchanged sources are already extracted, and re-running before C lands would re-insert
~41.5% duplicates (audit §2).
