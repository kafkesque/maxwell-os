# RESEARCH SWEEP 2026-11-14 — e-means AT S1.5, THE RAG LANDSCAPE BY STAGE, AND THE TWO DECISIONS IT INFORMS

**What this file is.** The owner asked for an exhaustive sweep of RAG / graph-RAG / knowledge-pipeline developments
"retrospectively over the last 3 months" and a per-stage (S0→S6) adopt/reject ruling, plus a recommendation on the two
open decisions (T1 concurrency, T5 lane-2/3 scope). This is that analysis, written with an explicit **evidence grade**
on every row so nothing here can be mistaken for a measurement it is not.

**Grade vocabulary (used in every table below):**
- **VERIFIED-TODAY** — fetched and read in this session; the source text is quoted.
- **KNOWN** — established literature/tooling from training knowledge, NOT re-verified today. A candidate, never a finding.
- **MEASURED-HERE** — a number read off this repository's own artifacts (logs, checkpoints, DB).

---

## 1. THE OWNER'S THREE LINKS ARE ONE SOURCE, AND IT IS DIRECTLY RELEVANT TO S1.5

All three resolve to **e-means** (Mazaré, Szilvasy, Touvron, Picard, Douze, Jégou — FAIR at Meta, École Nationale des
Ponts et Chaussées), *"e-means: outperforming k-means (in one-tenth the epochs)"*, **arXiv:2611.09501v1, submitted
Fri 6 Nov 2026**. The YouTube short the owner sent is titled *"Meta Just Made K-Means 40x Faster (And It's Better Too)"*
and its own description points at the same code path. **VERIFIED-TODAY** for all of the following, quoted:

> *"we introduce an exponential moving average optimization procedure for k-means with mini-batch updates… We also
> establish scaling laws on how decay rate and batch size impact final performance. This gives us a formulaic rule to
> fix them for multiple problem sizes and embedding datasets, without the need for any hyperparameter sweep."*
>
> *"it beats the loss of Lloyd k-means at 25 epochs in 1.4 to 2.6 epochs, which translates to 10-45× GPU wall-clock
> speedups compared to state-of-the-art k-means implementations."*
>
> Code: `github.com/facebookresearch/faiss/tree/main/contrib/e_means` — i.e. **it ships inside FAISS**, which this
> repository already depends on. No new dependency, no new vendor, no C1/C3 exposure (runs local, GPU or CPU).

### 1a. What it would touch, and the one reason it is NOT a free win

Maxwell OS's S1.5 is `stage1_5_embed_cluster`: FAISS cosine similarity, source-diversity-aware, "cluster-before-extract"
(D2120/D2198). The k-means-shaped step inside it is the obvious target. But two facts in this repository govern whether
adopting it is lawful, and both must be answered BEFORE any code changes:

1. **Cluster identity is already fragile and already filed.** BUG-1432/BUG-1433 (MED, open): `cluster_id` is an
   ORDINAL and the partition is not insertion-stable — *"adding 5% re-cuts 98.9% of memberships."* e-means optimises a
   *different objective path* (EMA + mini-batch), so it will produce a **different partition** at the same k. Under the
   current identity scheme that is not a speed-up, it is a corpus-wide identity change with no way to name the delta.
2. **The S1.5 wall clock has never been measured on this corpus at this scale.** VERIFIED-TODAY: the S1.5 checkpoint for
   `corpus-pass-20261112` exists (41.3 MB, 17,905 clusters) but no timing receipt for it is cited anywhere in the
   handoff or the evidence file. Optimising an unmeasured stage is the BUG-1033 class exactly (a claim with no
   reference class).

**RULING: ADOPT, but as a DECLARED ARM of the NEXT corpus generation, gated on two measurements that cost no engine
time.** (i) Time S1.5's k-means step on a 2,000-embedding sample (read-only replay of the cached embeddings in
`embeddings_cache/` — 6,924 files already on disk). (ii) Score e-means' partition against Lloyd's on the SAME sample
with an external, identity-free metric (adjusted mutual information + the source-diversity count per cluster), because
`cluster_id` cannot be the metric — it is an ordinal. If S1.5 is <5 % of the pass's wall clock, adopt it anyway for
the NEXT pass (it is free speed and better loss) but do not spend a sitting on it now; if it is >20 %, it outranks
everything in this file. **Never mid-pass:** it changes which clusters exist, so it invalidates pass^k comparability
(D-3463) and every S2 checkpoint's meaning.

---

## 2. THE LANDSCAPE BY STAGE — WHAT TO ADOPT, WHAT TO REJECT, WHAT TO MEASURE FIRST

Every row names the stage's actual job in THIS pipeline, so a technique is only "relevant" if it changes a quantity
that stage already pays for.

| stage | its job here | candidate | grade | ruling |
|---|---|---|---|---|
| **S0** convert | EPUB/PDF → MD | layout-aware document models (Docling/MinerU/Marker class) | KNOWN | **HOLD.** Conversion is done and frozen for this corpus; re-converting to gain parse fidelity would re-cut every downstream id. Revisit only for a NEW admission batch, as a declared arm. |
| **S0.5** metadata | author/title per work | deterministic filename + embedded-metadata parsing BEFORE any LLM | MEASURED-HERE (BUG-604: the parser splits one book into two source_ids and is still live) | **ADOPT — this is the cheapest real accuracy win in the pipeline.** A trailing-author boundary rule + strip of the `liber3.md` class is a pure function, testable offline, and it repairs an identity error that propagates to every citation. |
| **S1** chunk + dedup | segments + SHA-256 dedup | MinHash/LSH near-dup (already present as `minhash_signature`); "semantic dedup" (SemDeDup/D4 lineage) | KNOWN + MEASURED-HERE | **REJECT semantic dedup for now.** MEASURED-HERE: the live advisor reports `near_duplicate = 0.0 %` across the run. The population that would be saved does not exist. Keep the signature; it is already the cheap version. |
| **S1.3** prefilter | regex screen before S2 | replace regex with a tiny classifier | KNOWN | **REJECT.** S2 already returns `NULL/skip` on 26.4 % of clusters at 15 s each; a classifier that only *skips more* would be trading recall for time on a corpus whose recall is already unpriced (§3). |
| **S1.5** cluster | partition by embedding | **e-means** | VERIFIED-TODAY | **ADOPT for the next generation** — see §1a for the two gates and the identity constraint. |
| **S2** extract | cluster → convergent FBs | (a) schema-guided / constrained decoding; (b) claim-decomposition prompting; (c) speculative decode | KNOWN | **(a) MEASURE-FIRST.** If the engine supports grammar-constrained JSON, it removes invalid-output retries and can shorten the completion. It is the one S2-side lever that does not touch the model. **(c) already refused by measurement** (D-3459: MTP ≈14.6 s vs 14.9 s, pass^k 0.9524 vs 1.0000). **(b) REJECT**: it multiplies token spend on the machine that is the bottleneck (80 % decode, §2 of the evidence file). |
| **S4** merge/classify | FB → taxonomy + type | κ-calibrated cross-family relabel (already the R5 shape); embedding-merge of near-identical concepts | KNOWN + MEASURED-HERE (BUG-303: `causal_mechanism` over-claimed, `normative_heuristic` ~50 % mislabelled) | **ADOPT the relabel, not a new model.** BUG-303 is a calibration defect on a field S2 writes; the instrument exists (κ on a depth anchor) and the fix is a label decision, not an architecture. |
| **S5** verify | NLI entailment, fail-closed | claim decomposition → per-claim entailment (FActScore/RAGAS lineage) | KNOWN | **REJECT for now.** It buys precision at 3–5× the token cost on a stage that is not the bottleneck; D2298 already chose fail-closed DeBERTa for good reason. Revisit only if S5's false-accept rate is measured as the binding defect. |
| **S6** commit | SQLite + sqlite-vec + Parquet | hybrid retrieval (BM25 + vector + reciprocal-rank fusion) | KNOWN + MEASURED-HERE (the repo carries an FTS leg — see `HANDOFF_20261107B_THE_LEG_THAT_SUBSTITUTED_FTS`) | **ADOPT — highest product value per unit of work in this table.** The two legs already exist; the missing piece is a *fusion* rule and a reranker. This is what makes the corpus answerable, which is the mission's payoff. |
| **graph layer** (absent) | — | GraphRAG-class entity/relation graph, multi-hop | KNOWN | **ADOPT THE DERIVED VERSION, NOT A NEW PIPELINE.** A graph can be built from fields the FBs already carry (`source_ids`, `source_books`, taxonomy, `content_type`) — zero marginal extraction cost, zero new compute. A *standalone* GraphRAG pipeline (entity extraction + community summaries) would cost another S2-sized pass on the same bottleneck machine. **This is the strategic point: Maxwell OS's graph should be a VIEW over the corpus, not a second corpus.** |

---

## 3. THE MODERN RAG LITERATURE'S ONE TRANSFERABLE LESSON, AND IT IS UNCOMFORTABLE

The 2024–2026 retrieval literature converged on a finding this repository has already discovered independently and
has not yet acted on: **retrieval quality is dominated by corpus authorship decisions (what is a chunk, what is a unit,
what is a duplicate), not by the retriever.** MEASURED-HERE support: S2's own 26.4 % `NULL/skip` rate on passages that
are byte-indistinguishable in length from the ones that yield principles (median 1,572 vs 1,577 chars). No retriever,
graph, or reranker can recover knowledge that was never extracted — and this corpus cannot currently say whether those
26.4 % were empty or lost. **That question outranks every technique in §2**, because every downstream stage multiplies
whatever S2 gets wrong.

---

## 4. WHAT THIS SWEEP DID *NOT* DO — STATED SO IT CANNOT BE READ AS EXHAUSTED

The honest grading, per the owner's standing obligation (D-3161 "best-in-class by default"; BUG-1033 "market research
has no reference-class obligation"):

- **VERIFIED-TODAY:** the e-means paper (abstract, authors, date, code location, method), the owner's YouTube short
  (title, uploader, date, and that it describes the same paper).
- **BLOCKED:** `arxiv.org` refuses autonomous fetching of its **search and listing** pages (`robots.txt`), and its
  export API likewise, so a systematic "last 3 months of cs.IR/cs.CL" sweep could not be run from here by this method.
  OpenAlex answered but its full-text relevance for these queries returned low-precision results (a Slovenian HPC
  booklet ranked first for "graph retrieval augmented generation"), so using it as evidence would have been slop.
- **NOT DONE:** a relevance-ranked, citation-counted sweep across venue-classified sources; a check of whether any
  published result contradicts the e-means claims; a scan of the FAISS `contrib/e_means` implementation for its actual
  API surface.

**Therefore this file is a CANDIDATE LIST WITH RULINGS, not a completed reference-class sweep** — and the obligation
stays attached to BUG-1033 (amended today, not duplicated). The instrument that would discharge it is already declared
in `escalation_policy.yaml` (`instrument: scripts/cloud_route_health.py` is for *liveness*; research needs its own):
a sweep that records, per query, the venue, the date, the citation count and the reading, so a claim of "exhaustive"
is checkable and can FAIL.

---

## 5. THE TWO DECISIONS — SENIOR RAG-SYSTEMS RECOMMENDATION

### T1 — concurrency width 2: **DO NOT DECIDE IT ON THE 18 HOURS. DECIDE IT ON A 10-MINUTE CONTROL.**

The measured gain is **1.21×** (≈18 h of an 85 h remainder). The measured risk is that a temp=0 corpus under batching
may not be byte-identical (batched kernels can reorder floating-point reductions, which moves argmax at near-ties).
The corpus has **no quality gate at S2**, so a silent change would be undetectable *after* the fact — which is precisely
why the answer is not "take the 18 hours" or "protect determinism", but:

> **Run a determinism control at the first lane boundary: 20 real clusters, width 1 twice and width 2 twice, compare
> the extracted records byte-for-byte.** ≈10 minutes of engine time. If identical → adopt width 2 for lanes 2 and 3
> (+18 h). If ANY field differs → width 1 is permanent for this corpus generation and the reason is recorded, which
> also closes D-3459's queued control obligation.

This is "measure where a gate exists" applied to a stage that HAS no gate: we build the one gate that matters for this
question. **Future-proof because it is the same test for any future engine version.**

### T5 — lanes 2/3 scope (63 h): **DO NOT SKIP THEM; DO NOT FRONT-LOAD THEM EITHER.**

MEASURED-HERE: 88 % of the existing 7,649 FBs are single-source (6,751 vs 898 convergent). Cutting lane 2 would not
"trim" the corpus, it would delete its bulk and change what Maxwell OS *is*. But spending 63 h before reading a single
lane-1 FB's quality is the opposite error.

> **Sequence it: finish lane 1 → S4/S5 on lane 1 only → read the review sample (`65e808a5`, the artifact that shows
> every declared field with its census and source text) → then launch lane 2 while S4/S5 continue.** The 3-hour
> end-to-end read of lane 1 is the cheapest possible insurance on the 63 hours that follow, and it is also the only
> route by which a defect found in S4 can still change S2's prompt before 13,368 more clusters are extracted.

**What would change this:** if lane 1's review shows FB quality below the acceptance bar, lane 2 must not run at all —
and that decision is worth far more than 18 hours of batching.

### What neither decision should be based on

Not the free tier (87 days, §3 of the evidence file), not a bigger model (D-3459 measured the alternatives), and not a
decode knob (the declared 49.5 tok/s was a `max_tokens=32` burst). The machine is at its sustained rate; the only two
levers left are **width** and **scope**, and both are now decisions with an experiment attached.
