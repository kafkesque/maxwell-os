# DEEP-RESEARCH OPTIMIZATION CROSS-EXAMINATION — 2026-11-27

> Verify-not-recall. Register facts re-read THIS turn from config/task_register.yaml,
> config/decisions.yaml, governance/bug_status.json, config/corpus_landing.yaml,
> config/ingest_identity_gate.yaml, config/source_quality_census.yaml, config/model_roles.yaml.
> External claims carry the URL of the delegate that found them; anything I could not independently
> ground is flagged UNVERIFIED. This file is the SECOND wave — the six-axis optimization lens
> (token / time / accuracy / effectiveness / reliability / futureproofness) over each stage,
> layered on the first wave (`MARKET_RESEARCH_CROSS_EXAMINATION_20261127.md`, C1–C7).

---

## 0. WHAT THIS WAVE IS AND WHERE ITS VERDICTS COME FROM

The owner asked for "extensive research in each field that could optimize and improve" on six axes,
and for each to say what is REASONABLE / VIABLE / FEASIBLE vs what to RE-EXAMINE. Six parallel
research delegates ran (free-tier DuckDuckGo + curl page-extraction), one per problem family:

| Delegate | Family | Ground-truth anchors it returned |
|---|---|---|
| governance-deep | rails + ADR + gov-sync | Nygard *Release It!*, AWS ADR immutability, MADR, NeMo Curator, LangChain rule-based rails |
| verifier-seat | R5 generator≠verifier | arXiv 2410.21819 / 2603.17111 (self-preference), Lost-in-the-Middle 2307.03172, LLM×MapReduce 2410.09342, MiniCheck |
| accumulation | growth-by-addition / memory | CRDT semilattice (G-Counter, OR-Set, LWW), MemGPT/Letta, HNSW, bitemporal tuples |
| S0/S0.5 | conversion + metadata | PyMuPDF column_boxes/rawdict, GROBID, three-tier metadata ladder, sidecar manifest.json |
| S1/S1.3/S1.5 | chunk + prefilter + cluster | FAISS IndexHNSW, MinHash-LSH, hdbscan.approximate_predict, bge-small-en-v1.5, Matryoshka |
| S2/S4/S5/S6 | extract + merge + verify + commit | XGrammar, iText2KG / 2210.15248, MiniCheck-FT5, Splink/Fellegi-Sunter, sqlite WAL bulk-insert |

The delegate outputs were reviewed for drift/slop (standing instruction): all six are URL-grounded,
flag UNVERIFIED where they extrapolate, and make no fabricated repo-internal claim. The specific
`RE-EXAMINE` items (not rejections, re-checks) are collected in §3.

---

## 1. SIX-AXIS SCORECARD (what changes, by axis, with a per-stage map)

Legend: **↑** = the research gives a concrete win; **–** = no change / already correct; **↺** = RE-EXAMINE.

| Axis | pre-S0 | S0 | S0.5 | S1 | S1.3 | S1.5 | S2 | S4 | S5 | S6 |
|---|---|---|---|---|---|---|---|---|---|---|
| token cost | ↑ inbox→probe-before-admit | ↑ PyMuPDF (no LLM) | ↑ regex ladder first | – heading-aware | ↑ rule-based keep | ↑ bge-small | ↑ XGrammar single-pass | ↑ content-hash O(1) | ↑ MiniCheck pre-pass | – bulk path |
| time | ↑ deterministic probe | ↑ per-page progressive probe | ↑ ladder skips LLM tail | – | ↑ MinHash pre-cluster | ↑ HNSW no-train insert | ↑ 2–5× constrained decode | ↑ blocking key | ↑ dirty-flag re-verify | ↑ WAL+deferred idx |
| accuracy | – | ↑ column_boxes gutter | ↑ XMP > heuristics | – | ↑ labelled holdout | – | ↑ schema <30 fields | ↑ Fellegi-Sunter near-miss | ↺ MiniCheck vs DeBERTa | – |
| effectiveness | ↑ identity by probe not suffix | ↑ refuse garbage at convert | ↑ versioned JSON | – | ↑ recall-cut measured | ↑ membership_vector | ↑ guaranteed-valid JSON | ↑ Arrow unified schema | ↑ independent evidence | ↑ single txn |
| reliability | ↑ container-probe = identity | ↑ manifest provenance | ↑ canonical record | – | – | ↑ model-version stamp | ↑ dirty-flag no rescan | ↑ append-only columns | ↺ fail-closed pre-pass | ↑ ParquetWriter held open |
| futureproofness | ↑ admit_to indirection | ↑ text_layer stamp | ↑ JSON canonical + MD projection | – | – | ↑ HNSW growth-by-add | ↑ sub-schemas | ↑ never-delete-columns | ↑ two-tier gate | ↺ sqlite-vec pre-v1 |

The recurring structural lesson: **the cheapest win on every stage is "do the deterministic thing first,
spend tokens only on the ambiguous tail."** That is exactly what the pipeline's own doctrine already
declares (lane_1 extract-now, lane_2/lane_3 deferred-while-open), and the research confirms it is the
right shape — the open register rows (T-393, T-396, T-399, T-390) are the tail the deterministic gate
has not yet closed.

---

## 2. PER-STAGE FINDINGS AND VERDICTS

### pre-S0 (ingress + identity) — REASONABLE, adopt the probe-first rule (already D-3450/D-3453)
- The move lane's declared rule is already the SOTA pattern: **identity key = the container probe, never the
  suffix** (D-3453). The research adds one missing instrument: the inbox → kind-folder placement must be
  gated on a **byte-level container probe** (PyMuPDF `open()` succeeds + text layer present), which the lane's
  own dry-run already measured (1 REFUSED BY BYTES of 207 candidates). **Verdict: REASONABLE — codify the
  probe, it is already measured and costs no tokens.**
- Identity instability is a REAL hidden risk already flagged (→T-399): `compute_source_id = SHA-256(author|title)`
  means a metadata fix RENAMES the source. The deep-research fix is to key the door on the **probe digest +
  container path** (generation-invariant) and treat author|title as a LABEL, not an identity. This is a
  pre-S0 prerequisite for T-413 grow-by-addition to be non-clobbering.

### S0 (convert) — VIABLE, adopt PyMuPDF column_boxes + progressive probe + manifest
- **PyMuPDF `column_boxes` + `rawdict` char-stat scan** is the cheapest deterministic corruption gate: it
  catches the two-column interleaving class that no character taxonomy can see (T-393 already names this).
  **License check before wiring (AGPL) — RE-EXAMINE.** It is the "costs no GPU" first half of T-393.
- **Per-page progressive text-layer probing beats the 2-then-12-pages heuristic** — OCR is the dominant time
  cost, so probe per page and stop at first clean native layer. Feasible, no new dependency beyond PyMuPDF.
- **Sidecar `manifest.json` provenance (SHA-256 of raw input container)** is the exact T-396 stamp; it must
  record `source_container_path + source_container_sha256 + text_layer` and be written in the SAME commit as
  the three readers consume it (T-396 evidence already specifies this).

### S0.5 (metadata) — VIABLE, replace full-LLM author|title with a three-tier ladder
- **Tier 1** DOI/arXiv/ISBN regex → **Tier 2** XMP/PDF metadata → **Tier 3** rule-based font/position heuristics
  → **only the low-confidence tail goes to** GROBID/MeXtract (or the local LLM). Full-LLM author|title over
  the whole census is overkill (T-399's whole point is that metadata has NEVER run over the census — the
  ladder makes that run cheap enough to actually do). **Verdict: VIABLE, adopt the ladder; keep LLM as tail-only.**
- **Canonical versioned JSON + Markdown as a regenerable projection** is the correct CQRS pattern (matches
  the governance-deep verdict): JSON is the source of truth, .md is disposable.

### S1 (chunk) — NO CHANGE (REASONABLE as-is)
- **Keep heading/structure-aware chunking** over pure semantic chunking — the research found semantic
  chunking does not pay its token cost at this scale. The 300-word/50-overlap + SHA-256 exact dedup is fine.
- The one addition worth folding into T-380: stamp segments with **embed_model_version + content_hash** so a
  re-embed is provably needed only on model change, not on every re-run.

### S1.3 (prefilter) — VIABLE, validate the recall-cut with a labelled holdout
- The declared recall-cut (BUG-1747) is **kept unfed**. The research says this is the right posture (a
  token-cutting prefilter must be opt-in and measured), and the missing instrument is a **labelled 50–100
  query→gold-chunk holdout** proving pass-through recall ≥ 0.95 AND a real token-cut ratio before the cut is
  enabled. **Verdict: VIABLE — build the holdout, don't flip the cut on faith.**

### S1.5 (embed + cluster) — VIABLE, HNSW increment + MinHash pre-cluster + membership_vector
- **FAISS IndexHNSW no-train online insert** is the correct engine for T-413 grow-by-addition (no full
  rebuild on new books).
- **Louvain has NO maintained incremental implementation** — for new segments use
  `hdbscan.approximate_predict` / `membership_vector`. **RE-EXAMINE** whether this changes cluster identity
  enough to matter before adopting.
- **MinHash-LSH** as a cheap near-dup pre-cluster (text-dedup style) upstream of embedding.
- **bge-small-en-v1.5 + Matryoshka fallback** is the accuracy-per-token sweet spot; re-embed is only justified
  on an embedding-model change, not on corpus growth (see S1 stamp note).

### S2 (extract) — VIABLE, XGrammar constrained decoding + sub-schemas
- **XGrammar** (MLSys 2025; compressed FSM, ~1µs/token, 2–5× faster than Outlines, 1.5–3× faster than
  llguidance) gives **single-pass guaranteed-valid JSON** — the biggest token win available: it eliminates the
  re-parse/retry loop. Adopt on local inference (llama.cpp/vLLM backend). **Verdict: VIABLE now.**
- **Keep FB schema < 30 fields** (quality degrades past 30–50, UNVERIFIED threshold) and split into sub-schemas.
- **R5 (generator≠verifier) is satisfied here**: XGrammar constrains Qwen3-Coder (generator) while DeBERTa/MiniCheck
  (different family) verify. The two axes stay orthogonal (content_type vs extraction_type).

### S4 (merge/classify) — VIABLE, content-hash blocking key + Fellegi-Sunter near-miss only
- **SHA-256 content-hash as the blocking key** gives O(1) exact dedup (the hash is generation-invariant);
  **Splink Fellegi-Sunter match-probability runs only on hash-adjacent candidates**, not the whole 8k-row face.
  This is the block-scoped linkage C5 demanded (fixes BUG-1750's unscoped lookup).
- **Arrow unified schema + Parquet append-only column evolution (never delete columns)** future-proofs the
  merge face. Move the match threshold to config/*.yaml (C12).
- **Union, don't drop** (C3) is the merge doctrine: keep losers/witnesses as provenance, never delete
  (validates BUG-1752, BUG-1751).

### S5 (verify) — RE-EXAMINE the gate architecture; the rest VIABLE
- **Incremental re-verification by dirty-flag propagation** (iText2KG; Continuous KG Refinement with
  Confidence Propagation, arXiv 2210.15248) — stamp every FB with (claim, source_span, entities, confidence);
  on a batch landing, re-verify only claims sharing entities/relations with incoming facts. **Verdict:
  REASONABLE — directly kills T-418-style whole-corpus rescans.**
- **MiniCheck-FT5 (770M) as a cheap fail-closed factual pre-pass**, full DeBERTa-v3-large NLI only on the
  ambiguous band. **RE-EXAMINE: MiniCheck is NOT obviously smaller than DeBERTa-v3-large (770M vs ~304M —
  the delegate itself flagged the size claim as wrong); benchmark head-to-head before swapping.** This is a
  genuine catch, not a rejection.
- **Drop semantic entropy for the gate** (needs multi-sample generation = high token cost); use it only as a
  generator-side sanity pre-filter.
- **The ROOT defect remains C2**: S5 is self-referential (verifies against the extraction passage, not
  independent evidence) and S5/S6 never read source_quality (T-390). The gate additions above are
  necessary-not-sufficient until T-390 wires the stamp AND the verifier checks against independent evidence
  (SelfCheckGPT-NLI re-sampled generations / FActScore independent corpus / RARR).

### S6 (commit) — VIABLE, bulk-insert + WAL + deferred index + persistent ParquetWriter
- **SQLite: WAL + one transaction/batch + prepared statements → 72k inserts/s** (vs 85/s naive); **defer the
  vec-index rebuild to a scheduled batch boundary**, not per-insert. **Verdict: VIABLE, mature pattern.**
- **Parquet append: pyarrow cannot append after writer close** — hold the ParquetWriter open across batches and
  stream row groups (or rewrite). **Verdict: VIABLE, known constraint.**
- **RE-EXAMINE** sqlite-vec's exact incremental index cost and pre-v1 API stability (the extension declares
  pre-v1 breaking changes expected; UNVERIFIED).

---

## 3. RE-EXAMINE ITEMS (the honest uncertainty list)

1. **MiniCheck vs DeBERTa-v3-large head-to-head** before replacing the S5 gate — the "770M is smaller" claim
   is FALSE (DeBERTa-large is ~304M); MiniCheck wins on accuracy-per-param on LLM-AggreFact, not on size.
2. **sqlite-vec incremental index semantics + pre-v1 API stability** before relying on online vec updates.
3. **The "30-field FB schema quality cliff"** is UNVERIFIED — validate empirically on the live schema before
   splitting into sub-schemas.
4. **PyMuPDF AGPL license** before wiring column_boxes into the conversion gate (a licensing C2/C4 question,
   not a technical one).
5. **Louvain → hdbscan.approximate_predict membership change** — whether swapping cluster assignment for new
   segments moves enough cluster identity to matter (affects T-413 merge semantics).
6. **Whether the review seat (R5) needs gpt-oss-20b at all** — see the verifier-seat answer: chunked
   hierarchical review into 28K-token hunks can run on the qualified Qwen3.6-35B, which removes the BUG-1573
   served_ctx gate without buying context (Lost-in-the-Middle 2307.03172; LLM×MapReduce 2410.09342).

---

## 4. RE-DERIVED NEXT STEPS (register-grounded, net-zero-debt)

Each row below is an OPEN MUST/SHOULD row already in config/task_register.yaml — **no new debt minted**; the
deep research only sharpens the instrument each row names.

1. **T-393 + T-390 + T-412** — S0 refuse garbage at conversion (PyMuPDF column_boxes = the no-GPU half) AND
   wire S5/S6 to consume source_quality (the C2 self-reference close) AND the structural scrambled detector.
   *This is the 60h front-load the owner has been waiting on; the research says the deterministic half is cheap.*
2. **T-396** — provenance stamp `source_container_path + sha256 + text_layer` (+ sidecar manifest.json), with
   the three readers in the same commit.
3. **T-375 + T-380** — the corpus pass sized in bytes (1,096 distinct library bytes) over the 555 never-chunked
   works, as a separate additive run (T-413 grow-by-addition), not a re-chunk.
4. **T-399** — S0.5 metadata over the census rows with no record, via the three-tier ladder (regex → XMP →
   heuristics → LLM tail only).
5. **T-468 + C1** — determinism harness (TARr@N/TARa@N, llm-stability) to replace the R7 temp=0.0 overclaim.
6. **T-418 + T-424** — account for the 1,616 absent fb_ids + diagnose the 4 IDs absent everywhere (provenance
   lineage, C4).
7. **T-398** — re-extract the 19 DIRTY_LOSSY books whose source is clean (zero downloads).
8. **T-207 + C6** — governance consolidation Phase-1 + deterministic rails + ADR-Consequences → mechanical
   next-step derivation (this is the IV GOVERNANCE answer, separate file).
