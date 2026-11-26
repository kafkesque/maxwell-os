# DECISION DRAFT — THE THREE EVIDENTIARY TIERS, AND WHY "WAIT UNTIL IT IS CONVERGENT" IS THE WRONG LEVER

**2026-11-26 · status: DRAFT (awaiting an owner word and a D-number) · presented by the FT-1 audit**
Every number below was read this sitting from the code, the config, or the artefact named beside it. Nothing is
recalled. Where a number is an ESTIMATE it says so and names its anchor.

---

## 1. WHAT THE THREE TIERS ARE, IN THE CODE'S OWN TERMS

S1.5 builds a graph over segment embeddings and cuts it:

| what the code does | value | home |
|---|---|---|
| edge = **reciprocal** cosine ≥ threshold, top-`k` each way | `faiss_threshold: 0.75`, `neighbor_k: 50` | `config/pipeline_config.yaml#stage1_5` |
| community detection | Louvain over the R-NN graph | `pipeline/stage1_5_embed_cluster.py:816` |
| a cluster is kept only at ≥ min size | `min_cluster_size: 2`, `max_cluster_size: 500` | same |
| **convergent** = ≥ N distinct canonical sources | `min_source_diversity: 2` | `stage1_5_embed_cluster.py:968` |
| what it *sees* of a segment | first `embed_text_truncation: 1500` chars, **512-d** MRL head | `stage1_5` config / D2551 |

So the three tiers are not kinds of knowledge. They are **positions in a similarity graph built under a declared
metric**:

- **convergent** — a cluster of ≥2 segments drawn from ≥2 distinct works. 4,721 of them in `corpus-pass-20261124`.
- **single-source** — a cluster of ≥2 segments all from the same work. 13,857.
- **singleton** — either a node with **zero reciprocal edges** ("isolated"), or a part cut under `min_cluster_size`.
  42,772.

## 2. IS A SINGLETON A CLUSTER?

**Structurally, no — and the file says so.** A singleton is written to a *separate* file with
`cluster_id: "singleton_<n>"`, `is_singleton: true`, `size: 1`, `is_convergent: false`
(`stage1_5_embed_cluster.py:989-1003`). It exists as a record for one reason the stage itself states: the coverage
check must be able to prove **"451,643 segment(s) covered exactly once"**. A bare unmatched segment would vanish from
both outputs and no one could tell.

**Ontologically, it is a LOCATOR, not an identity** — the same status D-3473 gives cluster ids. The evidence:

- it is defined by a *relative* fact ("did not reciprocate at cos ≥ 0.75 among its top-50, in the first 1,500 chars,
  in 512 dimensions"), not by anything about its content;
- it is recomputed from scratch on every batch (S1 and S1.5 are full rebuilds, one atomic write — no incremental
  merge), so the id does not survive the next batch;
- therefore the *same sentence* can be a singleton in one run and a member of a convergent cluster in the next.

## 3. CAN A SINGLETON BECOME A CONVERGENT / SINGLE-SOURCE CLUSTER — OR A PRINCIPLE?

**Yes to both, and by three distinct routes:**

1. **Corpus growth.** A new book containing a reciprocal neighbour promotes it into a ≥2-member cluster — and if the
   neighbour is from a different work, the cluster is `is_convergent: true` at birth. This needs no new machinery.
2. **Metric change.** Its status is a function of threshold, `k`, embedding dimension and the 1,500-char truncation.
   Lower the threshold or restore full-dimension embeddings and some singletons pair up. This is a *measurement*
   fact, not a hypothesis: the bge-m3 512-d distribution measured this sitting is compressed into 0.64–0.75, so a
   0.75 edge threshold sits at the very top of that band.
3. **Extraction.** The singleton pass (`--only-singletons`) extracts principles from it today, stamping
   `is_convergent: false`. A singleton is therefore already a legitimate *source of a principle* — it is only a
   lower-confidence *source of corroboration*.

## 4. NEXT BATCH: WILL THE SAME PRINCIPLES BE EXTRACTED AGAIN? (the honest answer is "partly")

Four different mechanisms sit on that path, and they do not all do what one would assume:

| layer | what it prevents | measured limit |
|---|---|---|
| **S1 chunk** | the same bytes ever entering twice — global sha256 dedup | 116,255 duplicates dropped in this run; **paraphrases pass**, they are new bytes |
| **S1.5 cluster** | nothing; it is a full rebuild | cluster ids are locators and do not survive (D-3473) |
| **S2 `--delta-from`** | re-extracting a cluster the baseline already did | key is `ordered_key(segment_ids)` — the member list **IN ORDER** (`pipeline/s2_delta.py:60`). A cluster that gains **one** segment, or is re-ordered, is a different key and **is re-extracted** |
| **S6 concept gate** | inserting a duplicate concept under a new `fb_id` — it looks up by `concept_key` and returns `concept_skip` / `concept_hold` / `concept_supersede_review`, never an INSERT (`pipeline/stage6_concept_gate.py`, wired at `stage6_commit.py:112`) | **without it, an identical-input rerun re-inserts 41.5% of its own principles** (BUG-1689). With it, the residue is the **name-paraphrase gap: D-3118 measured name survival 72% / body 0%**, and the paraphrase tier (`decide_embedding_recall`, bge-m3 cosine) is **default OFF** and routes hits to *owner review*, never to a merge |

**So: "only new principles will be extracted" is NOT guaranteed today.** Identical text will not return. A *reworded*
statement of an already-extracted principle will be extracted again, and will be stopped from becoming a second row
only when its `concept_key` (normalised name tokens) matches — which is a ~72% net, leaving a measured ~28%
paraphrase hole that is **owner-review-only and switched off**.

## 5. IS EVERYTHING EXTRACTED? NO — AND THE RESIDUE HAS FOUR DIFFERENT CAUSES

For `corpus-pass-20261124` (measured this sitting):

| residue | size | cause | recoverable? |
|---|---|---|---|
| convergent leg NULL routes | 732 (15.5%, of which 702 "bare") | the passage asserts no extractable principle | no — a judgement, correctly recorded |
| evidence-held (furniture/residue) | 179 | BUG-1471 / D-3508 passage gate | yes, `--reprocess-gated` after a gate change |
| summary-gated | 50 | self-flagged as summary | yes, same |
| lost to a schema defect | 3 | BUG-1744 (`route` REQUIRED though the driver defaults it) | yes, next generation |
| caption-led segments dropped at S1.3 | 349 segments / 549,779 chars | BUG-1743 | held back by policy (D-3492) |
| **single-source tier** | 13,857 clusters | **RUNNING NOW** (108/13,857 at 09:15Z) | in flight |
| **singleton tier** | 42,772 records | **NOT STARTED** — this is the decision below | by decision |
| genuinely textless works | 45 works (D-3447) | image-only scans, skipped by policy | OCR project, not a stage |

## 6. THE ARCHITECT'S ANSWER TO "SHOULD WE EXTRACT ONLY ONCE IT IS CONVERGENT?"

**No — and the reason is that convergence is a property of the EVIDENCE, not of the principle.** Waiting makes the
knowledge base's *recall* a function of how redundant the corpus happens to be: a true principle stated once, well,
in one book — which is most of the long tail — never enters. It also converts a cheap, reversible choice into an
expensive, irreversible one, because the corpus keeps growing and "convergent enough" has no stopping rule.

**What makes the temptation legitimate is a real gap, and it is small.** The system was *designed* to separate
extraction from corroboration:

- `is_convergent` is a **pure re-derivation** of the row's own `source_ids` (`|source_ids| >= 2`), proven EXACT on
  7,640/7,640 rows (D-2993/D-3123) and guarded by `scripts/check_corroboration_bit.py`;
- `pipeline/evidence_accumulator.py` implements the monotonic accumulation D-3117 ratified — `source_ids` union,
  `source_diversity = len`, `is_convergent` re-derived, field-wise richer merge, idempotent and monotonic at that
  layer only.

**But it is a manual pass, not a batch-boundary step.** No stage invokes it; the only references in the live tree are
its own tests and two checker scripts. Its own decision record calls it "report mode default". **So today convergence
never accrues by itself** — which is precisely why "wait for convergence" *feels* like the only way to obtain
corroboration. It is not the only way; it is the only way *while the accumulator is unrun*.

### Recommendation (three parts, in this order)

1. **Extract the tail, do not wait.** Extraction is the expensive, non-idempotent step; corroboration is a cheap,
   monotonic, deterministic join. Pay for the expensive thing once.
2. **Make accumulation a batch-boundary step** (report mode first, then apply): run `evidence_accumulator.py
   --report` at every batch close, and let it apply `source_ids` union + `is_convergent` re-derivation, with
   `check_corroboration_bit.py` as the parity rail. Then a singleton principle extracted today is **promoted to
   convergent tomorrow, by a join, at $0 marginal cost and with no re-extraction** — the same argument that made
   figure handling post-hoc (D-3492) and that this pipeline is already built to make.
3. **Keep the paraphrase tier OFF but make its residue visible.** `decide_embedding_recall` should report how many
   incoming rows it *would* have matched (a count, not a merge). A ~28% known hole that is counted is a measured
   defect; the same hole uncounted is drift.

## 7. THE PRICE OF THE SINGLETON TIER (the number the decision needs)

Measured deterministically this sitting against the declared gates, no model:

```
42,772 singleton records
  < 50 chars (S2's own floor)                     :      1
  eligible — the passage gate removes nothing     : 35,172   (82.2%)
  INELIGIBLE — furniture/residue → held, re-queue :  7,599   (17.8%)
  segment chars: median 1,606 · p10 1,054 · p90 1,923   (the singleton passage budget is 2,000, so most of
                                                          each segment is actually shown to the model)
```

- **Extractable population: 35,172**, not 42,772.
- **Calls**: batches of 4 → **8,793 calls**.
- **Wall clock**: ESTIMATE 60–90 h. Anchor: the adjacent historical reading of ~100 singleton FBs/hour; the per-call
  cost is **not measured on this build**, which is why the first step of that leg should be a declared
  `--limit` probe (~1 h) that prices it rather than a commitment to 3–4 days.
- **Yield**: ESTIMATE 4,000–8,000 additional principles. Anchors: t11 produced 5,202 singleton FBs from ~41,889
  singletons (12.4% overall); *within* its viable subset that is ~79%, but that subset was prefilter-selected, so
  applying 79% to the whole population is the selection-effect error `config/filtering.yaml` warns about. The band is
  therefore stated wide on purpose.
- **CORRECTION 2026-11-26 09:24 — the band above was too narrow, and the same sitting's data says so.** The
  single-source leg is yielding **121 FBs from 153 clusters = 0.79 FB/cluster**, live. If the singleton tier yielded
  0.79 per *viable* unit, the tail would be **~27,800 FBs**, not 4–8k. It almost certainly will not: a single-source
  cluster offers 2–6 passages to converge across, while a singleton offers **one**, and the S2 prompt explicitly
  forbids "a summary of any single passage" and "a vague generalization" — so the per-unit yield must be *lower* than
  the cluster legs', by an amount nothing on record measures. The honest band is therefore **4,000–27,000, unmeasured**,
  and the first act of that leg must be a declared `--limit` probe that prices the yield AND the throughput, not a
  commitment on the strength of either anchor. A number this wide is not a plan; it is a reason to take the
  measurement.
- **Context for "is that even the right shape?"**: the committed store already holds **11,050 FBs of which 7,331
  (66%) are non-convergent**. A tail of ~4–8k further single-book principles is *consistent with existing practice*,
  not a new kind of object.

## 8. THE HUMAN GATE (this is the only thing I will not decide)

**Choose the singleton tier's scope:**

- **(a) All 35,172 eligible** — maximum coverage, ~60–90 h, and the tail's precision is unmeasured.
- **(b) A declared slice** — e.g. `source_richness >= 400 chars` or the top-N by segment length/cohesion, with the
  slice written into the plan and a receipt. **(Recommended.)** It keeps the tier's promise, prices itself, and leaves
  the remainder recoverable by a later pass because nothing is deleted.
- **(c) Defer the tier** — declare the corpus "convergent + single-source" and stop paying for the tail.

My recommendation is **(b) with part 2 of §6 landing first**, because (b) + accumulation gives the coverage of (a) at
a fraction of the cost and with a promotion path that (a) does not have.

## 9. STANDING OBSERVATIONS (recorded, not acted on)

- `pipeline/principle_index.py` advertises "Before Stage 2 extraction: check SHA-256 exact + MinHash near-duplicate",
  and **no module imports it** (grep over `pipeline/ scripts/ tests/`, imports and string references both). It answers
  a chunk-level question that `supersede_merge.py` says is a *different* question, so the advertisement is stale
  rather than the protection missing — but a docstring claiming a rail that nothing runs is the class
  `check_declaration_consumers.py` exists for.
- The singleton tier's identity is a function of `embed_dim: 512` (MRL) and `embed_text_truncation: 1500`. Any future
  "why are there so many singletons?" answer must start there, not at the extractor.
