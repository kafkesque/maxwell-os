# BATCH LEDGER 2026-11-14 — every extraction batch on disk, what each one already knows, and what it decides

**WHY THIS FILE EXISTS.** The owner asked for "more educated decisions" from the batches we already hold. Reading them
produced something more uncomfortable than a decision aid: **three of the facts below were measured months ago, written
into the register, and then not consulted by the session that needed them** (T-111's module sizes, the Phase-0 idempotency
verdict, and the 5,202-record singleton corpus). A pipeline that re-derives its own measurements is slow for a reason
that has nothing to do with its GPU. This is the index that was missing; it cites its homes rather than restating them.

Everything below was measured on 2026-11-14, read-only, while the S2 lane held the engine. No model was called.

---

## 1. THE CENSUS

| # | batch / run id | stage(s) | measured | what it is |
|---|---|---|---|---|
| A | `rechunk-v4-20260929` | S1 -> S2 | **8,217 FBs**, taxonomy **v5.6**, `49c17e4`, manifest `b3d0fdab1160`, 2026-09-30..10-02 | **PASS A: the last complete extraction pass.** 933 books, 295,079 segments |
| B | `corpus-pass-20261112` — S1 | S1 chunk | **442,840 segments**, **1,519 books**, **697.7M chars**, 2026-11-12 | **PASS B, freshly re-chunked**: +50% segments, +63% books over Pass A |
| C | `corpus-pass-20261112` — S1.5 | S1.5 cluster | **17,905 clusters** (4,537 convergent / 13,368 single-source) **+ 41,889 singleton records**, 1,486 books, `bge-m3`, manifest `76e5ff624c92af45`, `67e8c995`, v5.7, 2026-11-13 | Pass B's target list — the whole library, clustered |
| D | `corpus-pass-20261112` — S2 | S2 extract | **550 FBs** at measurement, v5.7, `64c77fda`, manifest `56f3b6f4b3fb`, live | Pass B lane 1, **in progress** (4,432 remaining of 4,537) |
| E | `idem_a` + `idem_b` | S0 -> S5, two arms | **521 S2 records each**, v5.7, `4b09fca`, manifest `bda30643ffde`, 2026-10-20 20:01 / 10-21 00:47 | **THE DETERMINISM PAIR.** Receipt: `governance/PHASE0_IDEMPOTENCY_REPORT.md` |
| F | `probe-s2det-20261113` | S2 | 93 FBs, v5.7, `ca4ebe0f`, manifest `5d6450238d13` | a later determinism probe |
| G | `t11` | S2 + singletons | **8,402 checkpoint lines (8,401 parseable)** + **`singleton_fbs.jsonl` 5,202 records** | the historic working corpus; **the only singleton extraction on disk** |
| H | `e2e` | S0 -> S5 | 163 FBs, taxonomy v5.5, 2026-09-03 | the end-to-end smoke corpus |
| I | `maxwell.db` (S6) | committed | **7,649 FBs**: 6,751 single-source / 898 convergent; **PASS 4,514 / QUARANTINE 3,135**; taxonomy **v9 6,600 / v5.6 1,049**; commits `32321c9` / `12f04c9` — ⚠️ **A 21-DAY-OLD SNAPSHOT: `min(created_at)=2026-09-30T20:37Z`, `max(created_at)=2026-10-24T17:04Z`, nothing written since (measured 2026-11-14)** | the corpus as retrieval sees it — every "share of the corpus" statement in this ledger is a statement about 2026-10-24 |
| J | `T380_STEP0_CORPUS_LEDGER_20261112.json` | S0 inventory | 1,524 markdown works on disk; 933 chunked at the 2026-09-30 freeze; 583 never chunked then | the coverage ledger — **cite it, do not restate it** |

---

## 2. WHAT THESE BATCHES ALREADY KNOW

### 2a. The pipeline is deterministic up to S1.5, and NOT after it
`governance/PHASE0_IDEMPOTENCY_REPORT.md` (two arms, same manifest, `corpus_confound: false`):

| stage | arm A | arm B | identical? | jaccard |
|---|---|---|---|---|
| stage0_convert | 16 | 16 | **YES** | 1.0 |
| stage1_chunk | 6,746 | 6,746 | **YES** | 1.0 |
| stage1_3_prefilter | 1 | 1 | **YES** | 1.0 |
| stage1_5_embed_cluster | 699 | 699 | **YES** | 1.0 |
| **stage2_extract** | **521** | **521** | **NO** | **0.001** |
| stage4_merge | 463 | 466 | NO | 0.0 |
| stage5_verify | — | — | NO (name survival 72%, `fb_id` survival 27%) | 0.2726 |

Re-measured today from the two arms' own checkpoints, independent of that report: **229 `fb_id`s in common, 0 of them
byte-identical**, and the content-type counts differ between the arms (`principle` 478 vs 480, `process_template` 29 vs
30, `process_instance` 9 vs 7, `growth_edge` 1 vs 0). **Same model, same manifest, same 521 clusters, temp=0.0 — different
corpus.** This is the batch-invariance effect (Thinking Machines, cited in the sweep) happening on this box, and it is the
single most consequential fact in this file.

### 2b. Pass B is already the re-run the owner is asking for
The owner's question — *"shouldn't we re-run S0.3–S2 rather than finish S2 retrospectively?"* — is answered by row B/C:
**S0.5 -> S1 -> S1.5 were re-run on 2026-11-12/13 over the whole library** (1,519 books, 442,840 segments, 697.7M chars
chunked, 442,840 embeddings, 17,905 clusters, 41,889 singletons). The expensive, deterministic half of the pipeline is
**fresh, complete, and one day old**. The only thing outstanding is the non-deterministic half: S2 extraction.

### 2c. Singleton FBs are additive, not redundant — measured, not assumed
`t11/singleton_fbs.jsonl`: **5,202 records**, all with `evidence_passages`, content types `principle` 3,949 /
`process_template` 908 / `tool_instruction` 270 / `process_instance` 66 / `growth_edge` 9. Overlap with the committed
corpus by normalised name: **16 of 5,202 (0.3%)**. Internal exact-duplicate bodies: 6 groups, 7 redundant rows.
**So the singleton lane is not a duplicate factory** — cutting it would delete genuinely new material (this is why T5
does not cut it), and equally, "88% single-source" is not the same claim as "88% of the corpus is near-identical".

### 2d. There is a second, older corpus that no current decision accounts for
Row I carries **two taxonomy stamps** (v9 6,600 / v5.6 1,049) and **two pipeline commits**, and **41% of it is
QUARANTINE** (3,135 of 7,649). Meanwhile Pass B is v5.7. Any claim that "the corpus is v5.7" is false until Pass B lands
and replaces it; any S4/S5 quality comparison across rows A and D is a comparison across taxonomy versions *and* across
the non-reproducibility in 2a. **State this in the S4 plan or the first S4 measurement will be uninterpretable.**

---

## 3. WHAT THIS DECIDES — four answers, each with its number

### 3a. The re-run question: **the re-run already happened; a third pass must be earned**
Pass A (Sept, 933 books, v5.6) -> Pass B (Nov, 1,519 books, v5.7) **is** the "update the pipeline, then re-run the corpus
once" the owner asked for. What would force a *third* pass is exactly three candidates — Docling re-convert, chunker
reset, embedding swap — and all three are gated on an instrument that does not exist yet (S2 recall on a gold set).
**Finishing lane 1 does not waste the third pass; it is the baseline the third pass would be judged against, and it is
the only corpus from which a gold set can be drawn without guessing.**

### 3b. T1 must be re-stated: byte-identical is unattainable, and it always was
My earlier T1 instruction ("adopt width 2 only if the records are byte-identical") is **wrong**, and §2a is why: two
width-1 runs of the same 521 clusters already disagree at jaccard 0.001. A byte-identical bar would reject width 2 for a
property width 1 does not have. **Corrected control:** run 20 real clusters at width 1 twice and at width 2 twice on a
scratch run id, and compare the **divergence RATE** — (differing records / compared records) per arm — plus the
**content-type distribution** per arm. Adopt width 2 if its divergence rate is **not worse** than width 1's beyond the
binomial interval at that n. The owner approved T1 on the condition that it is unaffected by the research findings: it is
mechanically unaffected (no candidate touches engine concurrency), and this correction makes it *cheaper* to decide, not
more expensive.

### 3c. T5 (approved): keep lanes 2 and 3, and **sample lane 3 before committing to it**
Measured lane arithmetic at lane 1's own rate (15.4 s/cluster, MEASURED; lanes 2/3 rates are **not** measured — that is a
gap this ledger names rather than fills):

| lane | targets | @15.4 s each | note |
|---|---|---|---|
| 1 convergent | 4,432 remaining | **≈ 19 h** | running |
| 2 single-source | 13,368 | **≈ 57 h** | smaller prompts, rate unmeasured |
| 3 singletons (batch 4) | 41,889 records -> ≈ 10,472 calls | **≈ 45 h at the same call time** | rate unmeasured; **45 h is the largest unmeasured block in the plan** |

**RULING: lane 2 keeps its place (88% of the corpus is single-source, and §2c shows its material is not redundant).
Lane 3 is 45 h committed against a rate nobody has measured — so run a stratified 2,000-record sample first (~2 h),
measure FB-per-target and quality on the same instrument as lane 1, then decide the remaining 43 h.** That is not a
delay; it is the difference between spending 45 h and spending 45 h *knowing something*.

### 3d. T-111: the batches are an S4 **evaluation baseline**, never a review subject
Row A (8,217 FBs, one taxonomy, one commit) is a clean comparison set for an S4 classification change: run the changed
classifier over row A's FBs and diff against the stored labels — no live lane, no re-extraction. That is a genuine,
cheap instrument and it should be built when S4 is touched. It does **not** satisfy the R5 rail: the rail asks for an
APPROVE over bytes, `certify()` refuses an over-cap file before it reads any verdict, and a batch comparison is an
evaluation, not a verdict. **T-111 stays a mechanism item (D-3469, ready in `governance/BUG1264_READY_TO_LAND_20261114.md`);
the batches make S4's quality measurable, which is a different and complementary gain.**

---

## 4. HIDDEN CONFLICTS ON THE PROPOSED PATH — each with the tax it would have cost

1. **`fb_id` is not a content id, and everything downstream is keyed on it.** Two runs of the same inputs share only 229
   of 521 ids and **0** identical bodies (§2a). So a re-run renumbers the corpus. Any artifact keyed on `fb_id` — a gold
   set, a RAPTOR tree, a derived graph view, feedback scores, `usage_count`, an S4 label set — **breaks on the next pass**
   unless it is keyed on content (segment-id set + body hash) and rebuildable. **TAX AVOIDED: design every new derived
   layer to rebuild from content, never to store `fb_id` as identity.** This single rule is the difference between a
   derived layer that survives Pass C and one that must be hand-migrated.
2. **A gold set drawn on cluster ids dies at the next S1.5.** Cluster ids are ordinal and re-cut 98.9% on a 5% insertion
   (BUG-1432/1433). **A gold set must be drawn and stored as a set of SEGMENT ids + the expected principles, never as a
   cluster id.** Same rule as 1, different key.
3. **Disposing of `t11` before the harvest destroys the only singleton baseline.** Row G carries the 5,202 singleton FBs;
   the 3.1 GB disposal is blocked by BUG-1436's fixture harvest. **Do not lift that block until the singleton sample
   measurement in §3c is taken** — otherwise lane 3's 45 h would be spent against nothing but an opinion.
4. **Width-2 mid-pass would create a two-arm corpus under one run id.** T1 must be run on a SCRATCH run id at the
   lane-1 boundary, never injected into `corpus-pass-20261112`; otherwise the manifest stamp per record becomes a lie
   about the arm (D-3467's own concern).
5. **A grammar-decoding A/B at S2 cannot be evaluated against the existing corpus.** With S2's run-to-run divergence at
   jaccard 0.001 (§2a), an on/off comparison must be *paired within one sitting* (same clusters, both arms, same warm
   engine) or the effect is indistinguishable from sampling noise. **This is the strongest argument for the gold set, and
   it is why the gold set is the next step rather than a later nicety.**
6. **S5 is quarantining 41% of the committed corpus** (3,135 of 7,649). Before adding ~100 h of new extraction, the
   verification side is the cheaper quality lever — a corpus that loses 41% at S5 pays for extraction twice. Nothing in
   this ledger says S5 is wrong; it says the rate is unexamined and it is bigger than any of the speed levers.
   **DATED 2026-11-14:** that rate is measured on a store nothing has written to since **2026-10-24** (row I), so it
   describes the S4/S5/S6 code as it stood three weeks and one T-221 split ago — it is a REASON TO MEASURE S5 NOW, not
   a current property of the pipeline. Quoting it as "S5 quarantines 41%" without that date is a D-3273 breach.
7. **One corrupt line in `t11/checkpoint.jsonl`** (line 1, unparseable at char 1582, `Expecting ':' delimiter`; 8,401 of
   8,402 parseable). Any reader that streams that file loses a record silently or crashes loudly, depending on the
   reader. Recorded here as an observation with its location; it is **not** filed as a new bug (debt rule: a finding is
   not automatically a bug, and this one has no consumer failing today).

---

## 5. WHAT THIS LEDGER MAY NOT CLAIM

That lanes 2 and 3 cost what the table says — their per-target rates are **unmeasured**, and the 15.4 s/cluster figure
was taken on lane 1's convergent shape with the prefix cache warm at 88.9%. That any enhancement would or would not
improve the corpus — no instrument exists that could say so yet, which is §3b/§3d's whole point. That Pass A and Pass B
are comparable — they differ in taxonomy (v5.6 vs v5.7), corpus (933 vs 1,519 books) and time; row A is a baseline for
*classification*, not for *extraction*. And that `v9` in row I means what it looks like: it is a stamp this ledger read
and did not interpret, and interpreting it is owed before any taxonomy claim is made.
