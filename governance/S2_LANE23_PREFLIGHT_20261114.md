# S2 LANES 2 & 3 — PRE-FLIGHT: the fastest reliable way to extract single-source and singletons, measured before a single call

**WHY THIS EXISTS.** The owner asked that every possibility be exhausted *before* S2 is run on single-source
(13,368 clusters) and singletons (41,889 records), rather than discovering the right setting 100 hours into it. This file
is the exhaustive pass. It contains one **rejection with numbers** (the obvious lever is a recall cut, not a noise cut),
one **hard bound** that kills the fantasy of a 10x fix, a **lever census** with a probe and a decision rule per knob, and
the exact commands to run at the lane-1 boundary. All of it was measured on 2026-11-14 while lane 1 held the engine: no
model was called, nothing was loaded, and the live run was not touched.

---

## 1. THE OBVIOUS LEVER, MEASURED — AND REJECTED

`scripts/prefilter_clusters.py` is a deterministic, config-driven, pre-LLM gate that already exists, works on BOTH
cluster shapes, and is declared `singleton_prefilter_enabled: true` (config/pipeline_config.yaml:721). Its promise is
large: skip the clusters that cannot yield an FB before paying for a call. Run over the live pass's own target lists
today, it would remove most of the work:

| population | records | EXTRACT | SKIP | calls saved at today's batching |
|---|---|---|---|---|
| singletons | 41,889 | 6,686 | **35,203 (84.0%)** | ~8,800 calls ≈ **38 h** |
| clusters (all shapes) | 17,905 | 5,464 | 12,441 (69.5%) | — |
| **single-source only** | **13,368** | **4,229** | **9,139 (68.4%)** | ≈ **43 h** |

Two commands, 8 s and 36 s, no model. **Then the corpus was used as the ground truth, and the lever collapsed.**

**(a) The single-source/convergent corpus says the gate would have deleted two thirds of it.** Join every committed FB
(row I of `BATCH_LEDGER_20261114.md`) to the cluster it came from in `rechunk-v4-20260929`, then apply today's rule to
that cluster:

```
joined 6,489 of 7,649 committed FBs (1,160 are t11-era ids with no rechunk-v4 cluster)
  has_EXTRACT   2,294   (35.4%)
  SKIP_all      4,195   (64.6%)     <-- would never have been extracted
  of which convergent: 491 SKIP_all vs 314 has_EXTRACT (61% of joined convergent FBs sit in SKIP clusters)
```

**(b) The singleton corpus looks clean only because it is circular.** All 5,202 `t11/singleton_fbs.jsonl` records join to
an **EXTRACT** verdict and **zero** to SKIP — but `stage1_5_embed_cluster/t11/singletons.prefiltered.jsonl` exists and the
singleton pass gates on it, so that run was *already gated*. A 5,202/5,202 result from a gated run measures the gate's own
keep-list, not its precision. (D-3273: an instrument may claim only what it measured.)

**RULING: the keyword prefilter is REJECTED as a scope cut for lanes 2 and 3.** It saves ~81 h and would cost ~65% of the
material that historically became the corpus. The rule's signals (≥1 imperative verb AND ≥1 procedural phrase, ≥80 chars)
discriminate *procedural prose*, not *FB-bearing prose* — and the corpus is 86% `principle`, which is often declarative.
It stays declared and OFF, and the measurement is written beside its key so no future session switches it on believing it
is free.

**What would be legitimate instead** is in §3(d): a gate trained on the labels we already own, with a recall floor that
must be met before it may drop anything.

---

## 2. THE HARD BOUND THAT SHAPES EVERY LEVER: DECODE IS THE PAYLOAD

MEASURED on this lane (hour 11 of the live run): **2,576 s generating, 643 s prefilling — 80% decode, 20% prefill**;
median completion 463.5 tokens at 27.5 tok/s sustained; median request 14.9 s.

Batching, at any batch size, amortizes **only the prefill**. Therefore:

> **Every batching lever in this stage has a ceiling of ~1.25x, and T1's width lever is 1.21x. There is no 10x lever
> available, and any proposal that implies one has mis-attributed an output cost to a fixed cost.**

This is why the lane arithmetic is stubborn: lane 1 ≈ 19 h, lane 2 ≈ 57 h, lane 3 ≈ 45 h at 15.4 s/cluster, and the
settings below can move those numbers by tens of percent — not by factors.

`stage2.batch_size: 10` (config/pipeline_config.yaml:610) **looks** like a 10x batching lever and is **dead**: it is bound
as `S2_BATCH_SIZE` at pipeline/pipeline_paths.py:530 and `grep -rn S2_BATCH_SIZE pipeline/ scripts/` finds no reader in
any extract path (only that binding and the config-audit declaration). Single-source extraction is one call per cluster
today. Even wired up, §2 bounds its value at ~1.25x.

### 2.1 CORRECTION, 2026-11-14 15:10 — THE 1.25x CEILING BOUNDS BATCHING **INSIDE ONE REQUEST**, NOT CONCURRENCY

The bound above is sound and its arithmetic is unchanged, but it was silently answering a narrower question than the one
the plan needs answered. It measures what happens when ONE request carries several clusters. It says nothing about
several requests in flight at once, and **the engine is built for the second case**:

- `~/.omlx/settings.json` declares **`scheduler.max_concurrent_requests: 6`** and `concurrent_priority: balanced`.
- every model is discovered with **`engine: batched`**, and the loader prints `omlx.engine.batched — BatchedEngine
  loaded`. It is not a single-sequence server.
- the live lane runs at **`stage2.max_workers: 1`** (D-3459), i.e. **1 of 6 advertised slots**, so the pipeline is
  currently leaving the engine's own concurrency capacity untouched.

**AND THIS WAS ALREADY ANSWERED, ONE DAY EARLIER, IN THE DECLARED HOME — the paragraph that stood here for an hour was
wrong and is replaced by its own refutation.** `config/engine.yaml#engine.batching.stage_concurrency` declares
`home: stage2.max_workers`, `value: 1`, `basis: determinism`, and its `because` field carries the measurement:

> RE-MEASURED ON S2 ITSELF 2026-11-13 (BUG-1448, D-3465): **three workers took 807 s and 793 s for the same 24 clusters
> that one worker does in 358/337 s, i.e. width 3 is ~13% SLOWER on S2 (decode is bandwidth-bound, so a wider wave
> divides it), AND it returns pass_k_text 0.05 against 1.00.**

`scripts/check_engine_batching.py#stage_concurrency_faults` is the mechanical reader that reds on any drift in either
direction, and it passes today. So **the 1.25x ceiling stands, the concurrency question is closed, and there is no ~50 h
saving to collect.**

WHY THE WRONG PARAGRAPH WAS PLAUSIBLE, WRITTEN DOWN SO IT IS NOT REPEATED: three true observations — an advertised
`scheduler.max_concurrent_requests: 6`, an `engine: batched` load path, and a lane log reading "1 parallel workers" —
plus a true regime argument (a 30B MoE with ~3B active has bandwidth-bound decode, so sharing a weight read across
sequences *ought* to pay). All four premises hold and the conclusion is still false, because **the engine's own
fan-out benchmark does not transfer to S2**: on a small fixture with 192-token requests a 6-wide wave returns 2.20x,
while S2's long prompts make decode bandwidth-bound and a wider wave simply DIVIDES the same bandwidth. `engine.yaml`
says this in its own `engine_label_note`: the word "batched" describes the BUILD, and **a label may not decide a cap**
(D-3273). The trade is therefore not "1.21x for some drift" — it is **negative throughput for total determinism loss**.

WHAT THIS LEAVES: S2's only remaining single-request axes are passage width and prompt size (T1's control, already
queued), and the arithmetic below is unchanged. The remaining ~120 h across lanes 1-3 is physics at width 1. **The
fast-track that exists is not speed, it is SCOPE** — stop paying for work that produces nothing, which is what the
gold set (T-383) and the S5 census (T-385) are for. Any proposal to raise `stage2.max_workers` must first move the
declaration's `basis` off `determinism` AND beat width 1 on S2; T-388 is closed as refuted, kept for this lesson.

## 3. THE LEVER CENSUS — every knob that can move lanes 2/3, its ceiling, its probe, its decision rule

| # | knob | today | reader? | ceiling | the probe | decision rule |
|---|---|---|---|---|---|---|
| a | `stage2.singleton_batch_size` | **4** | yes (stage2_singletons.py) | ~1.25x **call count** amortised on prefill only | 40 singleton targets at **4 / 8 / 12**, scratch run id, same engine warmth; record wall-clock, records, JSON validity, truncations | adopt the largest batch that keeps **records and validity unchanged**; if wall-clock does not improve ≥10%, keep 4 and close the question |
| b | `singleton_batch_max_tokens_per_item` | 1000 | yes | output is the payload: a cap that truncates COSTS (dropped records), a cap that binds SAVES | same probe, 1000 vs 1500, count `finish_reason=length` and dropped items | never lower it to save time; raise only if truncation is observed; a truncation rate >0 is a defect, not a speedup |
| c | `stage2.max_workers` (width) | 1 | yes | **NEGATIVE on S2**: width 3 is 13% SLOWER with pass_k 0.05 vs 1.00 (engine.yaml#engine.batching.stage_concurrency, BUG-1448/D-3465); the 1.21x was an S4 number, corrected 2026-11-14 | the T1 control — 20 clusters, width 1 x2 vs width 2 x2, **divergence rate** (NOT byte-identity: S2 diverges 0.001 against itself) | adopt width 2 if its divergence is not worse than width 1's beyond the binomial interval at that n |
| d | **a LEARNED value gate** | does not exist | — | **5.7% headroom, MEASURED - the 50 h premise is REFUTED** (T-382: AUC 0.5875 at a 95% recall floor skips 5.7%); the row survives for its probe design only | see §4d: train offline on the 12,514 labelled rechunk-v4 clusters (8,217 produced FBs, the rest did not), evaluate recall at fixed precision | may gate ONLY if it retains **≥95%** of FB-producing clusters on a held-out split, AND beats the keyword rule (which retains 35.4%) by a measured margin |
| e | `stage2.batch_size` | 10 | **NO READER** | dead key; wiring it = batching single-source, ceiling 1.25x per §2 | — | declare it as unread beside the key (C12d) or wire it under (a)'s probe; do not count it as a lever until one of those happens |
| f | `passage_chars` (convergent 400 / single-source 300 / singleton **2000**) | as declared | yes | input-side; the singleton budget is 6.7x the single-source one — a prefill cost, not a decode one | already anchored by BUG-1343's measured census; do not touch without a new census | no change |
| g | golden block: single-source **25,865 chars / 21 examples** vs convergent 9,936 / 5 | as declared | yes | prefill only; with the prefix cache warm this is nearly free, cold it is ~6.5k tokens/call | measure prefix-cache hit on the first 40 lane-2 calls (engine log) | if hit rate ≥80%, leave it; if it is low, trim negatives first (7 → 3) |
| h | `gen_max_tokens` (3072 / retry 4096) | as declared | yes | output cap; truncation is a quality defect, not a speed setting | count `finish_reason=length` in the first 40 calls | no change unless truncation appears |
| i | prefilter (keyword) | enabled-but-unfed, so OFF | yes | 81 h "saving" | **measured and rejected** (§1) | stays OFF; see §1 |

**Combined realistic ceiling: (c) 1.21x x (a) ~1.1-1.25x, and they may not compose** (both buy the same prefill, and width
buys engine-side batching). **Plan on ~1.25x once, not 1.5x.** That is the honest number, and it is why §1's temptation
existed in the first place: the only big lever is *scope*, and scope must be earned by recall evidence.

---

## 4. THE PROGRAMME, IN ORDER, WITH THE EXACT COMMANDS

Run at the lane-1 boundary window, on a **scratch run id** (never `corpus-pass-20261112` — a mid-pass target change
destroys pass^k comparability, D-3463). Each step is minutes, and each one can only change the setting it probes.

**(a) singleton batching (the owner's ask, logged as T-381)**
```bash
# 40 singleton targets, 3 arms, same engine warmth, scratch run id
for B in 4 8 12; do
  MAXWELL_RUN_ID=probe-lane3-b$B /Users/barn/miniforge3/bin/python3 pipeline/stage2_extract.py \
      --process-singletons --limit 40
  # capture: wall clock, records written, JSON-invalid count, finish_reason=length count
done
```
Note: `singleton_batch_size` is a config value, so each arm needs the key set for that run — do it by editing
`config/pipeline_config.yaml#stage2.singleton_batch_size` between arms and RESTORING it after, or by adding a CLI override;
whichever is chosen, the arm must be stamped (manifest hash) or the comparison is unattributable.

**(b) T1 width control** — 20 real clusters, width 1 twice and width 2 twice, scratch run id, compare **divergence rate**
and content-type mix per arm. Prerequisite: declare `max_workers`' config home (D-3459 ruling 2).

**(c) lane-3 sample BEFORE the lane** — 2,000 stratified singleton records (~500 calls ≈ 2 h) to measure FB-per-target on
the same instrument as lane 1. `45 h` is the largest unmeasured block in the plan; this is the only cheap way to price it.

**(d) the learned gate, offline, zero engine cost**
```bash
# labels: rechunk-v4's 12,514 clusters, positive = a committed FB cites it, negative = no FB cites it
# features: cluster size, cohesion, source_diversity, text_len, imperative/procedural/anti counts (the SAME
#           deterministic signals as the rejected rule) plus hashed TF-IDF of the cluster's first passage
# evaluation: held-out recall at fixed precision, REPORTED AGAINST the keyword rule's 35.4%
```
This is the one candidate with headroom above 1.25x, and it is the research-consistent answer (quality/value filtering
trained on in-domain labels). It must clear §3(d)'s floor before it may gate a single cluster.

---

## 5. WHAT IS *NOT* A LEVER (stated so it is not re-proposed)

- **A faster model.** C3 bars book text from any cloud seat; the free-tier arithmetic is ~87 days (evidence file §3).
- **A bigger batch on the convergent lane.** Decode-bound (§2); convergent is already running.
- **Trimming the prompt.** ≤5% of wall clock (evidence file §5 T3).
- **The split probe.** Off by its own measurement (D-3468), and its last full run OOM'd the MPS allocator
  (rechunk-v4 log: `k-means split failed … MPS backend out of memory`).
- **Re-raising `max_source_chars`.** The dissolution test returns HTTP 400; the remedy is the diff scope (BUG-1264).

---

## 6. CONFLICTS AND FUTURE TAX ON THIS PATH

1. **Whatever lane 2/3 runs at must be stamped, or the corpus becomes two arms under one name.** A config edit between
   arms changes the manifest hash only if the key is inside the digest; `singleton_batch_size` must be confirmed to be
   inside `settings_digest` (D-3467) or the arm must be separated by run id. **Check this before the probe, not after.**
2. **A learned gate would change the target list** — the same comparability break as the split probe (D-3463). It may only
   be introduced at a run-id boundary, and its keep-list must be a written artifact (like the prefilter's), never a runtime
   decision.
3. **Lane 3's output has no committed precedent**: `origin='singleton'` appears **0 times** in `maxwell.db`. `stage4_merge`
   reads `singleton_fbs.jsonl` (D2176), so the path exists — but it has never been exercised end-to-end into the corpus.
   **Until one singleton batch is carried the whole way to `fbs`, lane 3's 45 h is unvalidated plumbing, not just
   unvalidated yield.**
4. **`stage2.batch_size: 10` is a declared key with no reader** — the exact shape D-3034 names. It is not a bug (nothing
   fails), but a future session reading the config will believe batching is on.
5. **The keyword prefilter remains one flag away from being switched on** (`singleton_prefilter_enabled: true`). The only
   thing stopping it is the absence of a verdict file — which a well-meaning session could generate in 8 seconds.

---

## 7. WHAT THIS FILE MAY NOT CLAIM

That the rejected prefilter is *wrong* — it does what it says, and it may be right for a corpus of procedures; it is wrong
as a **scope cut on this corpus**, and only because its recall was measured. That the learned gate will work — it has not
been trained, and its floor is declared before any result exists, which is the point. That lanes 2/3 cost what §2 says —
their per-target rates remain unmeasured, and measuring them is step (c). And that batching composes with width: it
probably does not (§3, both buy prefill).

---

## 5. WHAT EACH CANDIDATE ACTUALLY COSTS TO ADOPT (measured 2026-11-14) — the answer to "must we re-run after lane 1?"

The framing "if we adopt the advancements, must we re-run S0.3→S2?" assumes every change costs the same. It does not.
The cost of adopting a change is set by **the first artifact it invalidates**, and the four rungs are far apart:

| The change lives in | What must be redone | Measured cost | Examples from the sweeps |
|---|---|---|---|
| **S4 / S5 / S6** (classification, verify, commit, retrieval, fusion) | re-run that stage on the existing FBs | **1–2 h** per lane | diff-scoped review (D-3469), T-198 status writer, hybrid retrieval, RAPTOR tree above committed FBs |
| **S2** (prompt, golden block, grammar decoding, batch size, worker width) | re-extract the affected clusters only | **~16 h** per convergent pass at 15.4 s/cluster | grammar A/B, golden-block ablation, T1 width, singleton batch size |
| **S1.5** (thresholds, min/max cluster size, diversity rule, Louvain resolution, e-means) | **re-partition on CACHED embeddings** — no re-embed | **minutes of compute** (+ re-extract whatever changes) | BUG-1464 cap enforcement, e-means, size-aware sampling |
| **S1 / S0** (chunker reset, Docling, metadata repair) | re-chunk → **re-embed (22.5 h)** → re-cluster → re-extract | **~85 h** | 200–400-token zero-overlap reset, Docling, BUG-604 |

**The two consequences that matter.**

1. **Only an S0/S1 change forces the 85 h re-run.** S1.5 is *minutes* because `embeddings_cache/` holds 892 MB of bge-m3
   vectors (6,924 batches, 2026-11-12T20:40 → 2026-11-13T19:13): the partition can be recomputed without touching the
   GPU at all. Every S1.5 candidate in the sweeps — including BUG-1464's cap enforcement and e-means — is therefore a
   *re-partition*, not a re-run, and it must still be scored before adoption, because a new partition is a new population.
2. **The two defects found today are both POST-EXTRACTION in effect.** The convergence label (BUG-289) is recomputable
   from segment ids that survive; the granularity cap (BUG-1464) affects *how much of a cluster was read*, not whether
   the FB is true. Neither is repaired by re-extracting, and neither is worsened by continuing to lanes 2 and 3, whose
   populations (single-source max cluster 398; singletons) carry **no convergence claim and breach no cap**.

**RULING (extends §6.4 of the sweep, unchanged in direction):** after lane 1, **apply the post-hoc label work and
continue with lanes 2 and 3. Do not re-run S0.3→S2.** The re-run trigger stays: a ≥300-cluster comparison showing +15%
FB yield at no loss of type-accuracy — and with the S1.5 cost now known to be minutes, the *cluster-population*
experiment (finer granularity, dedup-suppressed) is affordable to TEST at the boundary window, which is a different and
much cheaper thing than rebuilding the corpus.
