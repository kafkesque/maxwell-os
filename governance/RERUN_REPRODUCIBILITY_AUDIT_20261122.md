# RERUN REPRODUCIBILITY AUDIT (2026-11-22) — a rerun re-inserts 41.5% of its own principles as NEW rows

> **The owner's question, restated:** if we rerun s0–s6 on the same books, the pipeline must produce the same
> principles. If a rerun instead yields "96.7% new", either the generator drifts or the duplicate test is wrong.
> **The owner is right that something is broken, and the two numbers everyone was arguing about cannot answer the
> question at all.** This audit measures it on the tree's own idempotence harness, and the answer is:
> **identity survives 84.4% of a rerun, the body survives 0%, and 41.5% of every rerun lands in the store as a
> new row for a principle it already has.**

---

## 1. FIRST: the 3.3% / 96.7% comparison is not a rerun measurement. It compares two different experiments.

Each S5 run carries a declared `checkpoint.jsonl.input_fingerprint.json`. Read side by side, `corpus-pass-20261112`
and `rechunk-v4-20260929` do not differ in one input — **they differ in six**:

| declared input | corpus-pass-20261112 | rechunk-v4-20260929 |
|---|---|---|
| `manifest_hash` (the S4 manifest fed in) | `f92cf2dbfa71d053` | `f87744c4b31160bc` |
| `taxonomy_version` | **v9** | **v5.7** |
| `nli_aggregation` | `or_entail_and_no_contra` | *(absent — pre-D-2822 semantics)* |
| `nli_pass_threshold` | `0.55` | *(absent — pre-D-3607)* |
| `pipeline_commit` | `5b43f65c` | `421bd35` |
| `s4_checkpoint_sha256` | `26728dcd1ab5b569…` | `ef77e346c812ccf7…` |

Different S4 output, a different taxonomy generation, different NLI aggregation **and** threshold, different
pipeline code. **These are two runs of two different instruments over overlapping corpora.** Counting
"concept twins at cosine ≥ 0.90" between them (D-3619's 112 / 3.3%) is a legitimate statement *about those two
corpora*, and it is **not** a rerun-duplication rate. Comparing them and reading 96.7% as "the generator invented
new principles" is a category error — and so is reading 3.3% as "reruns only add 3.3% redundancy".

**What IS declared-and-equal, and therefore IS the right experiment:** `idem_a` and `idem_b`, produced by
`scripts/phase0_idempotency.py` on a fixed 16-book corpus with a fixed chunker. Their S5 fingerprints carry the
**identical** `manifest_hash` (`bda30643ffde96ee`), gen/classify/NLI models, `s5_code_sha256`
(`2c9c9838f6759d3a`), `s5_config_sha256` (`304b5f7b02ab5a80`) and taxonomy (`v5.7`). Same input, same code, same
config. That is a rerun.

## 2. THE RERUN, MEASURED TODAY

| quantity | reading | class |
|---|---|---|
| rows produced | 463 (A) vs **466** (B) | **not even the row count reproduces** — +0.65% |
| `concept_key` recall (generation-invariant identity, D-3118 Phase A) | **391/463 = 84.4%** | the identity model holds for 84.4% |
| `fb_id` recall (storage key = `sha256(name\|definition)`) | **199/463 = 43.0%** | the body is rewritten every run |
| of the 391 surviving concepts: definition bytes identical | 199 (51.2%) | |
| of the 391 surviving concepts: definition **reworded** → new `fb_id` | **190 (48.9%)** | |
| intra-run duplicate `concept_key` | **0 in A, 0 in B** | the run is internally clean |

**The damage number.** 463 rows were produced; 391 of their concepts already existed in the other arm, and 199
kept their `fb_id`. So **192 rows — 41.5% of the run — are a principle the store already holds, arriving under a
new `fb_id`.** Because `fb_id` is the primary key and the write is `INSERT OR REPLACE`, a different `fb_id` is not
a replace: **it is an insert.** A rerun therefore does not converge on a corpus, it *accumulates beside* it.

Verbatim examples from the two arms — same concept, same name, one reworded clause, new identity:

| name | A definition (tail) | B definition (tail) |
|---|---|---|
| Permission to Write About Yourself | "…permission from editors or teachers." | "…permission from editors, teachers, or **societal expectations**." |
| Luck and Preparation in Creative Success | "…likelihood of taking meaningful actions…" | "…likelihood **that people will take** meaningful actions…" |
| Aesop's Bird in the Hand Principle | "…preferring certain, immediate gains over uncertain, potential larger gains…" | "…the value of certainty over potential gain…" |

None of these is a new principle. All three are a new row.

## 2b. WHERE THE DRIFT ENTERS — ONE STAGE, NAMED

`scripts/phase0_idempotency.py --diff` already computes a per-stage digest comparison. Its own output, today:

| stage | rows A | rows B | identical | jaccard | verdict |
|---|---:|---:|---:|---:|---|
| `stage0_convert.py` | 16 | 16 | 16 | **1.0000** | bit-identical |
| `stage1_chunk.py` | 6,746 | 6,746 | 6,746 | **1.0000** | bit-identical |
| `stage1_3_prefilter.py` | 1 | 1 | 1 | **1.0000** | bit-identical |
| `stage1_5_embed_cluster.py` | 699 | 699 | 699 | **1.0000** | bit-identical |
| **`stage2_extract.py`** | 521 | 521 | **1** | **0.0010** | **the divergence is here, entirely** |
| `stage4_merge.py` | 463 | 466 | 0 | 0.0000 | inherits S2 |
| `stage5_verify.py` | 463 | 466 | 0 | 0.0000 | inherits S2 |

`corpus_confound: false` — the harness itself certifies the two arms were fed the same bytes. Chunking,
pre-filling, embedding and clustering are **reproducible to the byte**. 521 clusters went in both times and
**520 of 521 came out different.**

**So the answer to "is it the generator?" is: yes, and only the generator.** Not the chunker (the D-2703 hypothesis
that motivated the harness), not the taxonomy, not the embedder, not the clusterer.

**And it is not a declaration failure.** `pipeline/omlx_call.py` sets `temperature: TEMPERATURE` from
`config/pipeline_config.yaml#models.generator.temperature` and **fails closed on any value other than 0.0**
("R7 VIOLATION" at import). R7 is not merely declared here — it is enforced at the call site, and it is 0.0.
`stage2_engine.py` passes no seed, no `top_p`, no `top_k`. **Greedy decoding at temperature 0.0 is still not
bit-reproducible on a continuously-batching server**, because the batch composition differs between runs and
changes the floating-point reduction order — and S2 fans out concurrently
(`concurrent.futures.as_completed`), so the batch schedule necessarily differs run to run.

**THE ARCHITECTURAL CONSEQUENCE, and it is the real finding: reproducibility was placed in the wrong layer.**
We asked the sampler to be reproducible. The sampler cannot be. A pipeline whose only guarantee against
re-generating a principle it already has is "the model will say the same thing twice" has no guarantee at all.
The invariant has to be enforced **downstream, at identity and merge time** — which is exactly what D-3118's
`concept_key` plus an unbuilt Phase B were designed to do.

## 3. THE TREE ALREADY KNEW THIS — AND BUILT HALF THE FIX

**D-3118 (RATIFIED, owner 2026-10-21)** states it exactly: *"`fb_id` = `sha256(name|definition)` is
generation-sensitive (D-2949/D-3106). Decouple two identities: `fb_id` = immutable storage key; `concept_key` =
generation-invariant match key used **only** for cross-run matching and accumulation."* It also carries the Phase 0
receipt's own reading — **name floor 72%, body survival 0%, 28% paraphrase gap** — and concludes: *"Phase B
(embedding recall, gated): name+definition cosine + threshold, default OFF … **Phase B is MEASURED-NECESSARY**, only
the cosine threshold remains to be calibrated."*

So today's readings are not a new discovery: **name-key survival is 84.4% against the recorded 72% floor** (the
pipeline improved since October), and **body survival is still 0%**. What has *not* changed is the gap:

- **Phase A shipped** — `concept_key` exists, is populated at write (`stage6_commit.py:871`), and **is read by
  exactly one consumer**, `pipeline/evidence_accumulator.py` (for accumulation grouping). **It is not a
  commit-time dedup gate.** No reader asks "does this concept already exist?" before inserting.
- **Phase B never shipped** — the definition-cosine recall that would catch a reworded body, `default OFF`, its
  threshold still uncalibrated four weeks after being declared MEASURED-NECESSARY.

**This is D-3411 §2's class for the fourth time today: a key that exists, is written, and is read by nothing that
could act on it.** The `concept_key` column is the identity of the corpus, and the one door that writes the corpus
does not consult it.

## 4. IS THE 15.6% LOSS RENAMING, OR FAILURE TO RE-EXTRACT?

Of the 72 concepts present in A and absent from B, best name-token Jaccard against all of B:

| reading | count | meaning |
|---|---:|---|
| ≥0.75 | 14 | renamed, same words — pure identity churn |
| 0.50–0.75 | 15 | reworded — mostly the same idea (`Feng Shui Correlation with Color Psychology` vs `Color Energy Levels in Feng Shui`, J=0.43) |
| <0.50 | 43 | no close name — the second run framed it wholly differently, or did not mint it |

So **the honest bound on per-rerun concept loss is 9.3% (43/463, harsh) to 15.6% (72/463, name-key)**. D-3118's own
warning applies: `concept_key` is a **floor, not a ceiling**, and the example above shows a name-token Jaccard also
under-counts. Neither number may be quoted as the other.

## 5. WHAT IS NOT CLAIMED

- **Not claimed:** that the generator is drifting *semantically*. The bodies that changed are paraphrase-identical
  in every case inspected; this is decode-level non-determinism under `temperature=0.0`, which on batched MLX is
  not bit-reproducible in practice. R7 is satisfied as *declared*; it is not sufficient as *achieved*.
- **Not claimed:** that `corpus-pass` is 96.7% new material. That number compared two different instruments (§1).
- **Not claimed:** that the 41.5% figure generalises to `corpus-pass` vs `rechunk-v4`. It is measured on a
  16-book, 463-row, identical-input rerun. It establishes the *mechanism* and its *order of magnitude*.

## 6. WHAT THIS CHANGES — and the fix order

1. **A rerun's duplication rate must be measured on identity, not on embedding proximity.** `concept_key` is the
   instrument; `vec_fbs` cosine is a *relatedness* measure and `pipeline_config.yaml:1325` already warns that
   bge-m3 STS measures *"semantic relatedness, NOT paraphrase/entailment."* Any future duplicate count that uses
   cosine alone must be labelled as a proximity count.
2. **Phase B is the highest-leverage unbuilt item in the pipeline** — it is one calibrated threshold plus a gate,
   it is already ratified, and it converts a per-rerun 41.5% accumulation into an amend/merge.
3. **The gate belongs at the writer, with a declared disposition** — `pipeline/edition_merge.py` (D-3604) already
   owns the five-class merge vocabulary, and it is `stage6_commit.py`'s declared enforcement point. Its premise
   *"every claim that survives a re-cut lands on the SAME row"* holds only for identical bodies; the concept-level
   match must route a reworded body to `provenance_changed`/`unchanged` rather than falling through to `new`.
4. **The idempotence harness must become a RAIL, not a receipt — and today it CERTIFIES the failure.**
   `python3 scripts/phase0_idempotency.py --diff` reports `body_hash_8field` intersection **0** and exits **0**.
   The instrument measures a total reproducibility loss and returns CLEAN, so nothing downstream can be red.
   A one-number rail — *"rerun identity recall ≥ declared floor, body survival reported"* — is what turns D-3118's
   agreement into an invariant. Without it, the same question returns every few months, which is exactly what
   happened here.

5. **Stop asking the sampler for reproducibility; make the identity layer carry it.** The generator's job is to
   produce a plausible statement of a concept; the pipeline's job is to recognise that it already has one. Those
   are different responsibilities and they were collapsed into one.
