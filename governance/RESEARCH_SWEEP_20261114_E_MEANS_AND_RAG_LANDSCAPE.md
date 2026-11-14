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

---

# §6. THE OWNER'S RE-RUN QUESTION — MEASURED, AND ANSWERED "NO"

**The owner's proposal, stated fairly:** stop the live S2 lane, upgrade S0→S2 with everything the research turns up,
and re-run the corpus once with all improvements in, "so we don't run S2 unnecessarily now". Better-grained clusters →
better extraction → a corpus worth keeping.

It is the right kind of question and the wrong conclusion, and the reason is a measurement this repository had never
taken. Everything below is read off the live run (346 clusters joined to their S1.5 records and their S2 outcome) —
**no engine time, no new pipeline.**

## 6.1 The null rate is not a pipeline defect. It is the price of recall on marginal clusters.

Yield by cluster shape, from the live lane (n=346, outcomes FB / GATED / NULL):

| segments per cluster | n | FB yield | null |
|---|---|---|---|
| **2** | **174 (50 %)** | **74.7 %** | 25.3 % |
| 3 | 68 | 89.7 % | 10.3 % |
| 4 | 39 | 84.6 % | 15.4 % |
| 6 | 24 | 91.7 % | 8.3 % |
| 10 | 14 | 92.9 % | 7.1 % |
| 20 | 11 | 90.9 % | 9.1 % |
| >20 | 16 | 81.2 % | 18.8 % |

Three facts follow, and they kill the re-run case on its own terms:

1. **The marginal population is the productive one.** 2-segment clusters are 50 % of the lane, they carry the highest
   null rate (25.3 %) *and* they produce **130 of the 291 FBs** (45 %). Merging them upward to buy yield would delete
   more principles than it saves: at 2→4 segments the same evidence yields ~87 clusters at 84.6 % ≈ **74 FBs against
   the 130 the pairs produce today**. A finer/coarser partition is not a free win; it is a trade with a measured loss.
2. **Nulls are indistinguishable from successes by anything you could tune.** Already MEASURED (§5a of the evidence
   file): null passages are median 1,572 chars vs 1,577 for extracted ones, same segment counts. The decision is
   semantic. There is no structural gate, and therefore no partition rule, that separates them.
3. **Yield rises with evidence, and the corpus already sits on the flat part of the curve.** 3–20 segments all land
   between 84 % and 93 %. There is no shape in this population that a better partition would move to the good side of.

## 6.2 e-means does not do what the proposal needs it to do

The paper (VERIFIED, arXiv 2611.09501) claims a **lower k-means objective** and **10–45× faster convergence**. It does
**not** claim better granularity, better separation for downstream extraction, or better retrieval — granularity is set
by **k** and by the source-diversity rule, neither of which e-means touches. **The hypothesised chain
"e-means → finer clusters → better extraction" has no support in the paper**, and §6.1 says the granularity axis is not
where the loss is anyway. Adopting e-means for corpus quality would be exactly the unmeasured leap this repository has
1,500 decisions telling itself not to make. **It stays a speed candidate for the next generation, as ruled in §1a.**

## 6.2a THE MEASURED ANSWER TO "BUT e-means IS BETTER THAN k-means" — S1.5 DOES NOT PARTITION WITH k-means

The premise needs correcting before the conclusion can be trusted, and the correction is mechanical, not rhetorical:

- **S1.5's partitioner is a GRAPH partition, not k-means.** `pipeline/stage1_5_embed_cluster.py:3` states the stage:
  *"FAISS R-NN + Louvain Clustering on Raw Segments"*; the index is `faiss.IndexFlatIP` over bge-m3 embeddings
  (`:495`, `stage1_5.faiss_threshold: 0.75`, `neighbor_k: 50`), and memberships come from **Louvain** over that
  reciprocal graph.
- **`faiss.Kmeans` appears exactly once, at `:595`, inside the oversized-cluster SPLITTER** (`niter=20`, `FAISS_SEED`
  fixed), and only for clusters over `max_cluster_size`. On this corpus that path ran **284 times** (BUG-1464, measured
  2026-11-14) — seconds to minutes of work, in a stage whose 17,905 cluster records were written in 2.3 s.
- **The stage's wall clock is the EMBEDDING, not the partition.** 6,924 cache batches filled `embeddings_cache/` from
  **2026-11-12T20:40 to 2026-11-13T19:13 (~22.5 h)** for 442,880 segments; the cluster records were created
  **18:17:17-18:17:19**. e-means can only touch the second, smaller term, and it cannot touch the first at all.
- **It cannot touch granularity either** (§6.2): granularity is `faiss_threshold`, `min_cluster_size`,
  `min_source_diversity`, the Louvain resolution and `max_cluster_samples` — none of which e-means reads or changes. The
  measured granularity defect on this corpus is in the splitter's BALANCE and the SAMPLING rule (BUG-1464: 284 convergent
  breaches carrying 51.1 % of convergent segments, with S2 reading 5 segments from clusters averaging 646, worst 1,111),
  i.e. **the loss is where e-means is not**.

So "e-means is better than k-means" is TRUE about the **solver** — a lower k-means objective and 10-45x fewer epochs to
it — and **irrelevant to the two questions actually asked of S1.5**: how long the stage takes (embedding) and how good
the granularity is (thresholds, diversity, splitter balance, sampling).

### 6.2a.1 THE ADOPTION RULE, stated so it cannot drift

> **Adopt e-means at the NEXT S1.5 re-run that happens for another reason. Never as the reason for one.**
>
> There it is free (the stage is being rebuilt anyway), it must be scored on T-383's gold frame in the SAME sitting as
> Lloyd's, and its acceptance bar is "no worse on the frame, faster on the splitter" - not "lower objective".

A re-run is NOT cheap merely because S1.5 is deterministic: determinism (PHASE0: S1.5 **699/699 identical, jaccard 1.0**)
means a re-run reproduces **today's** partition exactly, so a v2 could only offer a *different* partition whose value is
unmeasurable without the gold set - while the thing it invalidates, lane 1's ~16 h, is the stage **measured to be
non-reproducible** (S2 jaccard **0.001** against itself) and is therefore evidence that cannot be re-bought cheaply. A
certain loss of the control arm against an unmetered solver speedup on <1 % of a stage that already finished is not a
trade; it is churn with a stopwatch.


## 6.3 What a re-run would actually cost, and what it would inherit

| item | measured now |
|---|---|
| sunk cost of the live lane | **10.3 %** of lane 1 (456/4,432) — the cheapest moment to stop, and the reason the question is being asked at the right time |
| a re-run of S0→S2 | **≈ 85 h** of engine time, unchanged by any upgrade found here (80 % of it is decode, §2 of the evidence file) |
| open defects it would inherit | **327 open bugs**, including the one that freezes the stage that would deliver "better classification" |
| **S4 is FROZEN** | `pipeline/stage4_merge.py` = **152,966 bytes** against the 100,000-char R5 cap → **T-111 blocks every S4 edit**. A re-run promising better *classification* is a promise the tree cannot currently keep — the classification stage cannot be touched. |
| **cluster identity** | BUG-1432/1433: `cluster_id` is an ORDINAL and the partition is not insertion-stable (adding 5 % re-cuts 98.9 % of memberships). A v2 inherits this, so v2 would be non-extendable exactly as v1 is. |
| **S0.5 identity** | BUG-604 is live: one book splits into two `source_id`s. That corrupts `source_books` — which is the *input to the convergence test itself*, i.e. the corpus's own definition of "convergent" is measured through a broken key. |
| **provenance** | BUG-1462: the manifest folds HEAD, so v2 could not be cleanly distinguished from v1 without the fix. |

## 6.4 THE RULING

> **DO NOT STOP THE LANE. DO NOT RE-RUN S0→S2.**
>
> 1. **The live lane is not waste — it is the v1 arm of the experiment that any upgrade decision needs.** It is
>    producing the (cluster → FB/NULL) labelled sample at zero marginal cost. Stopping it now removes the evidence and
>    buys nothing but idle time: a pause only pays if the pause is spent building v2, and §6.1 says v2 would not beat
>    v1 on the axis that matters.
> 2. **The two upgrades that would justify a re-run are both BLOCKED, not merely unmeasured:** better classification
>    needs S4, and S4 is frozen by T-111; better identity needs BUG-1432/1433 + BUG-604, which are remaps/repairs, not
>    re-extractions.
> 3. **What the research actually bought is speed and structure, not quality** — e-means (S1.5, next generation),
>    schema-guided decoding (S2, measurable), hybrid retrieval + a fusion rule and a DERIVED graph view at S6 (the only
>    items that make the corpus worth more rather than bigger). None of them requires re-extracting a single cluster.
> 4. **The re-run trigger, stated so it can fire later without re-litigating:** re-run S0→S2 **if and only if** a
>    measured comparison on ≥300 clusters shows the upgraded pipeline trading at least **+15 % FB yield at no loss of
>    type-accuracy**. There is no such measurement today, and §6.1 is the baseline it would have to beat (84 % yield,
>    74.7 % on the marginal population).

## 6.5 T1 and T5, updated in light of the above

- **T1 (width 2, 1.21× ≈ 18 h) — KEEP, and it is now the ONLY speed lever that can still fire.** Because the pass is
  not being replaced, the 85 h is real, so 18 h of it is worth taking — but only through the determinism control
  (20 clusters × width 1 twice vs width 2 twice, records diffed byte-for-byte), which also discharges D-3459's queued
  obligation. Prerequisite unchanged: `max_workers` has no declared config home (D-3459 ruling 2).
- **T5 (lanes 2/3, ≈ 63 h) — KEEP the sequencing, and lower the expectation.** Lane 2 is single-source
  (`source_diversity = 1`), the bottom of the yield curve measured in §6.1 (2 books = 80 %, and single-source is
  strictly less evidence). Expect **fewer FBs per cluster-hour than lane 1**, so read lane 1's review sample before
  committing 63 h to it. That is the same recommendation as before, now with a number attached.

## 6.6 Per-stage: what was verified TODAY, and what a candidate would have to beat

Fetched and read in this session (4 abstracts; two of five recalled arXiv ids were WRONG — 2402.10448 is a knot-theory
paper and 2409.15699 is FlexRAG, not Late Chunking — so those two claims are withdrawn, not repaired):

| stage | candidate | grade | the thing it would have to beat |
|---|---|---|---|
| S0 | **Docling** (arXiv 2408.09869, VERIFIED): *"state-of-the-art specialized AI models for layout analysis (DocLayNet) and table structure recognition (TableFormer) … runs efficiently on commodity hardware"* | VERIFIED | the corpus is already converted and frozen. Re-converting changes every id downstream for a parse-fidelity gain nobody has measured. **Next admission batch only, as a declared arm.** |
| S0.5 | deterministic metadata parsing before the LLM | MEASURED (BUG-604) | **This is the one real accuracy defect available to fix without a re-run** — a pure function, testable offline, repairing the key that the convergence test is computed through. |
| S1 | chunking strategies (semantic / late-chunk embeddings) | KNOWN — **my recalled id was wrong, so I make no claim** | a chunking change re-cuts every segment id = a re-run by definition. Not justified by §6.1. |
| S1.5 | **e-means** (2611.09501, VERIFIED) | VERIFIED | S1.5's runtime on this corpus, never measured. Speed only; no granularity claim survives §6.2. |
| S2 | schema-guided / constrained JSON decoding | KNOWN | removes invalid-output retries; must be measured on the fixture before adoption. Does not change yield. |
| S4 | **GraphRAG-style entity graph** (arXiv 2404.16130, VERIFIED): *"use an LLM to build a graph index in two stages: first, to derive an entity knowledge graph from the source documents, then to pregenerate community summaries"* | VERIFIED | a **second extraction pass of the same size as S2**. The derived version (entities from fields the FBs already carry) costs zero decode. Take the derived view; refuse the pipeline. |
| S4/S6 | **RAPTOR** (arXiv 2401.18059, VERIFIED): *"recursively embedding, clustering, and summarizing chunks … building a tree with differing levels of summarization"* — SOTA on multi-step reasoning (+20 pts on QuALITY with GPT-4) | VERIFIED | an **abstraction layer above FBs**, buildable *after* S6 from committed records with embeddings only (no generation). This is the strongest genuinely-additive idea found today: it is a read-only derived artifact, not a pipeline change. |
| S5 | per-claim entailment (FActScore/RAGAS lineage) | KNOWN (my MiniCheck id was wrong — no claim) | 3–5× token cost on a non-bottleneck stage; D2298's fail-closed DeBERTa stands until S5's false-accept rate is measured as the binding defect. |
| S6 | hybrid retrieval + fusion rule + derived graph view | KNOWN + MEASURED (an FTS leg already exists) | the corpus is only *worth* what can be asked of it. Highest product value per hour of work in this table, and it needs no re-extraction. |

**The pattern, and it is the strategic point:** every verified candidate that survives is either **speed for a stage
that is not the bottleneck** (e-means), **a derived read-only artifact** (RAPTOR tree, graph view, hybrid retrieval),
or **a repair of an identity key** (S0.5, cluster ids). **Not one of them requires re-extracting the corpus.** The
research's answer to "should we rebuild?" is that the rebuild you would want happens *above* S6, not below S2.

## 6.7 THE ONE ITEM THAT UNBLOCKS BOTH QUALITY AND SPEED — and it is already in the backlog

Following §6.4 point 2 to its root produced the most useful fact of this sweep. **T-111 is not a size problem; it is a
review-UNIT problem,** and its own text says so (`config/task_register.yaml:244`): *"D-2969 declared the review unit for
oversized modules to be the CHANGE … so their next substantive edit must be reviewed as a diff or the cap must be
re-measured (never raised without a measurement)"*. In other words:

> **T-111's remedy IS BUG-1264 (diff-scoped review).** They are one item wearing two names, and it is a **double lever**:
> it unblocks `stage4_merge.py` (152,966 bytes) — hence *any* "better classification" — and it removes the verification
> tax that cost this session's lane 3.5× in wall clock (queueing, §2d of the evidence file).

That reframes the consequential order: the highest-leverage item in the backlog is not a research finding, it is a
**review-mechanism change** that the owner's own quality goal depends on. Everything in §2 and §6.6 that touches S4 or
S6 is downstream of it, and no re-run of S0→S2 can substitute for it — a re-extracted corpus flowing into a frozen S4
is still a corpus with a frozen classifier. **RULING: BUG-1264/T-111 is the first item after the lane, ahead of every
adoption candidate in this file.** T-111's own entry already records the ordering constraint that makes it non-trivial
(a new module cannot be declared as a consumer in the commit that first adds it, because
`check_boundary_rehearsal` materialises the tree from `git archive HEAD`), so it is a two-commit change, not one.

> **CORRECTION — measured in §7.3, same day: "two commits" is wrong for THIS route.** The two-commit constraint is a
> NEW-MODULE constraint (the rehearsal's declared overlay must carry "a path one of its DECLARED rails opens",
> BUG-1322), and it binds the SPLIT route (T-221's shape: new modules + a new entrypoint + a new `writer_of_record`).
> The diff-scope route adds **no new path and no new rail** — one existing config block, one journal `scope` field, one
> clause in `certify()` — so it is **one commit**. The build is still blocked *during* the lane, but by BUG-1181 (the
> deep reviewer is a model, and no model may be loaded while the lane runs), not by the commit ordering.

---

# §7. THE OWNER'S T-111 CHALLENGE — "the t11 checkpoints already exist, so review the CHANGE" — ANSWERED WITH THE DOOR ACCOUNTING

The challenge is right about the reviewer, right about the checkpoints, and the blocker is neither. It is one function
that decides **before it looks at any verdict**, and one number no one has re-measured against the tree.

## 7.1 First, the measurement the entry never took: what is actually over the cap

`max_source_chars: 100000` (config/r5_review_gate.yaml:116, deep tier). Measured today at HEAD, `wc -m`:

| module | chars | vs the 100,000 cap | named by T-111? |
|---|---|---|---|
| `pipeline/stage4_merge.py` | **152,966** | 1.53x OVER | yes — correct |
| `pipeline/stage6_commit.py` | **100,687** | **1.007x OVER** | **no — unnamed** |
| `pipeline/stage2_extract.py` | **92,024** | under | yes — **WRONG** |
| `stage0_convert.py` / `stage0_5_extract_metadata.py` | 60,495 / 19,038 | under | — |
| `stage1_chunk.py` / `stage1_3_prefilter.py` / `stage1_5_embed_cluster.py` | 16,930 / 11,399 / 37,125 | under | — |
| `stage5_verify.py` | 60,465 | under | — |

Three corrections, all measured, none of them opinions:

1. **`stage2_extract.py` is UNDER the cap and always was.** T-111's own text — "stage4_merge.py **and
   stage2_extract.py** exceed it" — is wrong on the second file. S2 was never budget-blocked; S2 is blocked by the
   live lane, which is a different door and a temporary one.
2. **`stage6_commit.py` is OVER the cap and is named nowhere.** By 687 characters (0.7%). `--census` is green today
   *only* because that file is not a declared `writer_of_record`; the moment it is staged it is refused as oversized.
3. **That file is the cap's own witness, and it has drifted past the cap.** config/r5_review_gate.yaml:112 records:
   *"pipeline/stage6_commit.py (98,664 chars) returned a real verdict (APPROVE 2026-10-12)"*. Between 2026-10-12 and
   today the ONLY module that proved 98,664 is reviewable grew to 100,687. The anchor is not a ceiling that was
   guessed too low; it is a measurement whose subject outgrew it.

**So the blocked set is exactly TWO files, and both are POST-extraction: S4 (classify) and S6 (commit/fusion).**

## 7.2 The checkpoints are a QUALITY baseline; the rail asks a different question

The R5 rail does not ask *"is this change good?"*. It asks one question, and `certify()`
(scripts/check_r5_verdicts.py:171) answers it in a declared ORDER whose first clause is the finding:

```
if size > cap:
    return "oversized"            # :186 — BEFORE any draw is read
approves = [d for d in draws if d.get("verdict") == "APPROVE"]
if not approves:
    return "no_approve"
```

A diff verdict, an output-diff against the t11 checkpoints, or a checkpoint comparison **cannot satisfy this rail at any
price**, because the refusal is decided from the byte count before the journal is consulted. And the rail has no diff
mode at all: it enumerates staged paths with `git diff --cached --name-only --diff-filter=ACMR` (:222) and its only
modes are `--staged`, `--census`, `--selftest` (:922–:930). **BUG-1264 must be BUILT, not switched on.**

**The reviewer is not the blocker** — and this is the part the challenge is right about. `scripts/r5_review_gate.py`
already takes `--file` (repeatable, :918) and `--context-file` (repeatable, :920), and BUG-1264's own OWED text says so:
*"the gate already accepts supplied context (`gate_one(..., context, ...)`), so the material exists; what is missing is a
declared rule that the reviewer is shown the change and its verdict is ABOUT the change."* You can hand the seated
reviewer a `git diff` **today** and it will return a verdict. Nothing will read it.

**The owner's instinct is right and lands on the wrong artifact.** The t11 corpus is the correct subject for an EVAL
(*"did the output get better?"*) and can never be the subject of a VERDICT (*"may these bytes land?"*). BUG-1264's remedy
is not "review the checkpoint"; it is "declare that a verdict may be ABOUT a change, and give the journal a scope".

## 7.3 What it costs — ONE commit, not two (§6.7 CORRECTED here)

The build is three edits, all to files that exist at HEAD and all under the cap:
1. a declared block in `config/r5_review_gate.yaml` (a diff scope: the cap on the diff, and that the whole-file reading
   becomes non-blocking when the file is over cap);
2. a `scope` field on the journal row (`governance/r5_reviews.jsonl` already carries `sha256_16` + budget);
3. a second clause in `certify()`: when the whole-file reading is `oversized`, accept a diff-scoped APPROVE whose
   digest is the `sha256_16` of the unified diff.

**§6.7 said "two commits". That is corrected.** T-111's two-commit constraint is a NEW-MODULE constraint, and its
mechanism is named in `scripts/check_boundary_rehearsal.py`: the rehearsal fixture holds TRACKED HEAD bytes
(`git archive HEAD`) and its declared overlay must carry *"a path one of its DECLARED rails opens (BUG-1322)"*. A change
that adds **no new path and no new rail** — one existing config, one existing rail, one existing journal — does not touch
that constraint. Two commits are required only for the SPLIT route (T-221's shape: new modules, new entrypoint, a new
`writer_of_record`).

**It is blocked during the lane, but not by its design:** `scripts/*` is deep tier, so the edit itself owes an R5
APPROVE, and the deep reviewer is gpt-oss-20b — loading it while the lane runs is BUG-1181's prohibition. The build
belongs in the lane-1 boundary window, which is where it already sits.

## 7.4 The door accounting for every advance in both sweeps — the actual answer to "why not adapt them"

The answer is: **we can, and 13 of the 15 doors are open.** Two are shut, both post-extraction, both by the same 6,722
characters.

| candidate (from §6.6 and the two delegated sweeps) | door it needs | gated by T-111? |
|---|---|---|
| S2 gold set (Dagdelen recipe) | new `tools/` harness + `governance/` | no — `tools/*` is deep but **under cap**, so a verdict is obtainable |
| S2 golden-block ablation (count x order x position) | prompt/config + `tools/` | no |
| S2 grammar A/B (re-point `tools/ab_test_grammar.py`, closes D-2385) | `tools/` (4,370 chars) | no |
| S2 batch-invariance control (Thinking Machines) | `tools/` + engine config | no |
| S0 Docling | `stage0_convert.py` 60,495 | no |
| S0.5 identity repair (BUG-604) | `stage0_5_extract_metadata.py` 19,038 | no |
| S1 chunker reset | `stage1_chunk.py` 16,930 + config | no |
| S1.5 cluster-id stability | `stage1_5_embed_cluster.py` 37,125 | no |
| S1.5 embedding swap (Qwen3-Embedding-0.6B 4-bit) | `embeddings.py` + config | no |
| S1.5 e-means (next-gen arm) | `stage1_5_embed_cluster.py` 37,125 | no |
| S2 constrained decoding (`logits_processors`) | `stage2_extract.py` 92,024 | no — but **FROZEN** by the live lane |
| S5 entailment change | `stage5_verify.py` 60,465 | no (and not worth it: §6.6) |
| **S4 classification quality** | **`stage4_merge.py` 152,966** | **YES** |
| **S6 fusion / RAPTOR layer / graph view** | **`stage6_commit.py` 100,687** | **YES (newly found, 7.1)** |
| derived graph view / hybrid retrieval **built read-only above S6** | a NEW `pipeline/` module (under cap by construction) | no — and this is the route §6.6 says to take |

Two consequences fall out, and they are the strategic answer:

- **No sweep candidate requires a re-run of S0→S2 to be adopted.** Not one. The three highest-leverage S2 items are
  `tools/` harnesses that measure the stage the lane is already producing.
- **The only two closed doors are exactly where the additive value is** (S4 classification, S6 retrieval) — which is why
  the lever order in §6.7 stands even though its commit arithmetic was wrong.

# §8. THE CONSOLIDATED PER-STAGE RULING — MUST / SHOULD / REFERENCE / REJECT

Grades: **VERIFIED** = the abstract was fetched and read (this session or by the delegated sweep, id checked against
`/abs/<id>`, never from memory) · **MEASURED-HERE** = read off this repository · **KNOWN-NO-CLAIM** = recalled but not
re-verified, therefore cited as a pointer only.

| stage | MUST (adopt: the test is cheap and the defect is measured) | SHOULD (adopt when its ONE test is run) | REFERENCE ONLY (cite; do not build) | REJECT (and the measurement that rejects it) |
|---|---|---|---|---|
| **S0 convert** | — | Docling (2408.09869, VERIFIED) as a declared arm in the **next admission batch only** | Pandoc/docling comparison harness exists in-repo | Re-converting the frozen corpus: changes every id downstream for a parse-fidelity gain **nobody has measured** |
| **S0.5 metadata** | **BUG-604 identity repair** — a pure function, zero engine calls, testable offline, repairs the key the convergence test is computed through (MEASURED-HERE) | deterministic parse-first-then-LLM | Open Library API — **a C3 egress decision, not a code decision** (book titles leave the box) | LLM-first metadata as the default: it is the defect |
| **S1 chunk** | — | chunker reset to ~200–400 **tokens**, zero overlap (Chroma eval, VERIFIED-BY-SWEEP: Recursive-400 recall 89.5 / precision 17.7 vs Recursive-200 recall 88.1 / precision 29.9) — **only inside a re-run, and only if the S2 gold set shows recall is chunk-bound** | Late Chunking (2409.04701, VERIFIED-BY-SWEEP) — needs a long-context embedder, is an S1.5 change by another name | **Semantic chunking** — 2410.13070 (VERIFIED-BY-SWEEP) measures the cost without the benefit; today's 300w/50-overlap is already in the validated band |
| **S1.3 prefilter** | — | — | — | Any NULL pre-filter: **REFUTED BY DATA** (NULL segments median 1,572 chars vs OK 1,577, n=125/1,225 — §2 of the evidence file). That 12–16 h saving does not exist |
| **S1.5 cluster** | **content-addressed, insertion-stable cluster ids** (BUG-1432/1433: ordinal ids re-cut 98.9% of clusters on 5% insertion — an ARCHITECTURE defect, MEASURED-HERE). Mechanism: FAISS spherical k-means + `scipy.optimize.linear_sum_assignment` over content-addressed centroids | Qwen3-Embedding-0.6B (2506.05176, VERIFIED-BY-SWEEP) + mlx 4-bit DWQ — measure recall@k on the t11 FBs first | HDBSCAN "hold the clustering fixed" tutorial (method for stable assignment, no code) | **e-means (2611.09501, VERIFIED)** as a *granularity* fix: it claims a lower k-means objective and 10–45x faster convergence; granularity is set by `k` and the source-diversity rule, neither of which it touches (§6.2). Adopt as SPEED for the next generation, never as a quality claim. **No paper on insertion-stable cluster identity could be found by either sweep — this is unclaimed ground and must be designed, not borrowed.** |
| **S2 extract** | **Build the gold set and measure RECALL** (Dagdelen, s41467-024-45563-x, VERIFIED). Nothing else in this row is interpretable without it: 26.4% of clusters return NULL and NULL clusters are byte-indistinguishable from successes | golden-block ablation (count x order x position: Many-Shot 2404.11018, Fantastically Ordered 2104.08786, Lost-in-the-Middle 2307.03172 — all VERIFIED-BY-SWEEP); batch-invariance control (batch 1 vs 8, byte-identical count) **before any other A/B** | Batch-invariance (Thinking Machines): the reason temp=0.0 is not a determinism guarantee | **Grammar-constrained decoding as a free win** — D2408 (constrained decoding produced EMPTY gpt-oss content) and 2405.21047 (GCD distorts the distribution). Reopen only through `tools/ab_test_grammar.py` re-pointed at S2, scored on *principles found*, never on JSON validity |
| **S4 merge/classify** | **BUG-1264/T-111** — the door itself (§7.3) | GraphRAG-shaped entity extraction **from fields the FBs already carry** (2404.16130, VERIFIED) — zero decode | GraphRAG as a pipeline | A second GraphRAG extraction pass over the corpus = **a second S2-sized decode** |
| **S5 verify** | — (D2298's fail-closed DeBERTa stands) | — | per-claim entailment / FActScore lineage (KNOWN-NO-CLAIM) | 3–5x token cost on a non-bottleneck stage while S5's false-accept rate is unmeasured |
| **S6 commit/retrieval** | **Hybrid retrieval + fusion** (the FTS leg already exists, MEASURED-HERE) | **RAPTOR-shaped abstraction tree above the committed FBs** (2401.18059, VERIFIED) — embeddings only, no generation, read-only | Graph view derived from FB fields | Building either through `stage6_commit.py` before BUG-1264: the file is 687 characters over the cap (§7.1) |

## 8.1 Adoption order by leverage ÷ cost (the sequence, consequential)

1. **S0.5 / BUG-604 identity repair** — a pure function, needs no engine, improves the CURRENT corpus, and repairs the
   field the convergence test is computed through. The only item that raises quality without a re-run.
2. **BUG-1264 / T-111 (the door)** — unblocks S4 and S6; costs one config block, one journal field, one clause.
3. **S2 gold set + recall** — turns every later S2 argument into a measurement. 40 clusters, hand-annotated.
4. **S1.5 cluster-id stability** — design work, unclaimed ground; the 98.9% churn is what makes lanes non-comparable.
5. **S6 hybrid retrieval + RAPTOR-shaped tree** — highest product value per hour; read-only; no re-extraction.
6. **S4 classification change** — first consumer of the door.
7. **S1 chunker reset / S1.5 e-means / S0 Docling** — all three are *re-run* items; they wait for the trigger in 8.2.

## 8.2 The re-run question, reconciled with "do not waste time running S2"

**RULING (unchanged, and re-derived in §6.1/§6.4): DO NOT STOP THE LANE. DO NOT RE-RUN S0→S2.**

- The marginal 2-segment population is **50% of the lane**, has the highest null rate (25.3%), and produces **45% of the
  FBs (130 of 291)**. Merging clusters upward yields ~74 FBs against 130 today — a **measured loss**, not a hypothesis.
- Yield is already flat from 3 to 20 segments (84–93%), so "better-grained clusters" has no headroom at the top.
- **A re-run is not a substitute for the two closed doors.** A re-extracted corpus flowing into a frozen S4 is still a
  corpus with a frozen classifier (§6.7).
- **Named trigger for re-running anyway:** a >=300-cluster comparison that shows **+15% FB yield at no loss of
  type-accuracy**. Until that number exists, "re-run first" is an opinion and the lane is 16 hours of measured progress.

## 8.3 T1 and T5 as owner-runnable instructions

**T1 — concurrency width 2 (the ~18 h it would buy).** Do not decide it on the hours; decide it on a control.
```
# PREREQUISITE (D-3459 ruling 2): max_workers has no declared config home.
#   config/engine.yaml#batching.cap_home points at fanout.max_parallel - declare it there, or declare a new key.
# THEN, at the lane-1 boundary, on a SCRATCH run id (never the live one):
#   20 real clusters x width 1 twice  +  20 real clusters x width 2 twice
#   compare the DIVERGENCE RATE per arm (differing records / compared records) and the content-type mix per arm
```
**CORRECTED 2026-11-14 — "byte-identical" was the wrong bar and this file withdraws it.** `PHASE0_IDEMPOTENCY_REPORT.md`
already measured that two **width-1** runs of the same 521 clusters disagree at **jaccard 0.001** (S2 is the only
non-deterministic stage; S0/S1/S1.3/S1.5 are all 1.0). A byte-identical standard would therefore reject width 2 for a
property width 1 does not have. Adopt width 2 if its run-to-run divergence is **not worse than width 1's** at that n; if it
is worse, close D-3459's queued control for good. Either outcome is a win — which is why it is first after the lane.
Proof and the full arithmetic: `governance/BATCH_LEDGER_20261114.md` §2a and §3b.

**T5 — lanes 2/3 (the ~63 h).** Neither skip nor front-load.
```
lane 1 completes  ->  S4/S5 run on lane 1  ->  read the review sample (65e808a5)  ->  launch lane 2
```
**"Sequential, not concurrent" — read this before optimising it.** There is ONE engine, so S4/S5 and lane 2 cannot overlap
without re-creating the queueing tax this session measured (§2d of the evidence file). The step is short — 291 FBs at
~15 s/call is one to two hours — and it buys the only evidence that can answer "is the 63-hour bulk worth having?"
*before* it is spent. Do not compress it by starting lane 2 early.
Rationale: **88% of the existing 7,649 FBs are single-source** (6,751 vs 898 convergent). Skipping lanes 2/3 deletes the
corpus's bulk; front-loading them delays every measurement that would tell you whether the bulk is worth having.
**MEASURED 2026-11-14 (`governance/BATCH_LEDGER_20261114.md` §2c/§3c), which sharpens this:** the singleton lane is NOT a
duplicate factory — 5,202 singleton FBs exist on disk, all with `evidence_passages`, and only **16 of 5,202 (0.3%)**
overlap the committed corpus by name. But lane 3 is also the **largest block with no measured rate**: 41,889 records at
`singleton_batch_size: 4` ≈ 10,472 calls, ≈ 45 h at lane 1's call time. **So: run a stratified 2,000-record sample of
lane 3 first (~2 h), measure FB-per-target on the same instrument as lane 1, then spend the remaining ~43 h or do not.**
That is the difference between spending 45 h and spending 45 h knowing something.

# §9. REVALUATION LEDGER — every related item re-examined, and what happened to it

| item | what was found | disposition |
|---|---|---|
| **T-111** | two of its three size claims are wrong: `stage2_extract.py` is 92,024 (**under**), `stage6_commit.py` is 100,687 (**over, unnamed**); its remedy is BUG-1264; the change is ONE commit, not two | **CORRECTED** (register text amended this session) |
| **BUG-1264** | `certify()` refuses on size **before** reading any draw (:186), so no verdict of any scope can land a diff today; the gate already accepts context (`--context-file`); the cap's own witness drifted 98,664 → 100,687 | **EVIDENCE ADDED**, state unchanged (OPEN — it is owed WORK, not a finding) |
| **T-221** | **legitimately DONE**: `scripts/recompute_decision_summary.py` went 148,972 → **79,082** bytes across 10 reviewable files (D-3287), every one carrying an APPROVE. The SPLIT is a proven remedy — but the task is closed, so `config/r5_review_gate.yaml:432` and the rail's docstring (:23) still name a CLOSED task as the live remedy for `stage4_merge.py` | **STALE POINTER named.** Correction is ordered AFTER BUG-1264's build: retiring "split" before a diff-scope path exists would leave the file with NO named remedy at all |
| **BUG-1432 / BUG-1433** | ordinal cluster ids re-cut 98.9% on 5% insertion | **CONFIRMED, promoted** to item 4 of 8.1 — it is why lanes are not comparable |
| **BUG-604** | one book splits into two `source_id`s, corrupting the field the convergence test is computed through | **CONFIRMED, promoted** to item 1 of 8.1 |
| **BUG-805** | extended: a decode rate must name BOTH `decode_context_size` AND the generation length (the 49.5 tok/s declaration is a `max_tokens=32` burst) | **AMENDED** (earlier this session) |
| **BUG-1358** | ZERO speed lever at S2's shape: 2,017-char bodies / 463.5-token completions = 4.35 chars/token, i.e. no reasoning span to strip | **RANKING WITHDRAWN** in three places |
| **BUG-303 / BUG-1052 / BUG-1033** | no new evidence; not contradicted by this sweep | **NO CHANGE** |
| **BUG-1459/1460/1461/1462** | open, all in the boundary window | **NO CHANGE** |
| **D-2385** (grammar decoding OFF) | still correct, and its stated reason (xgrammar absent) is now joined by a second: 2405.21047 + D2408 measure WHY | **CONFIRMED**; closing route = re-point `tools/ab_test_grammar.py` at S2 |
| **D-2408** | constrained decoding → EMPTY gpt-oss content | **CONFIRMED** (the strongest single argument against "grammar = free") |
| **D-3284** | conductor + safety supervision may stay on the paid host until a local rung is PROVEN | **CONFIRMED**, not superseded (owner ruling recorded in config/escalation_policy.yaml) |
| **D-3459** | width-2 is blocked by a queued determinism control; `max_workers` has no declared config home | **CONFIRMED**; now stated as a runnable procedure (8.3) |
| **D-3466 / D-3467 / D-3468** | checkpoint-truth resume, settings digest in the manifest, split probe off | **CONFIRMED / NO CHANGE** |
| **T-311 / T-312** relative to this sweep | untouched by any candidate here | **NO CHANGE** (listed so their absence is not mistaken for an oversight) |
