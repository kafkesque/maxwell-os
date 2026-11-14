# LANE 3 — WHAT THE GO/NO-GO DECISION ACTUALLY IS (pre-declared 2026-11-14)

Written BEFORE the pricing run, so the bar cannot be moved to fit the result. That ordering is the whole point:
T-382's learned value gate was refuted by its own pre-declared 95% recall floor, and it would have been "adopted"
by any bar chosen after the numbers arrived.

## 1. WHAT LANE 3 IS

The pipeline has three extraction lanes, split by how many segments a cluster holds and how many books they come from:

| Lane | Population | Clusters | Status |
|---|---|---|---|
| **1** (running now) | convergent: ≥2 books | 4,432 remaining | ETA 2026-11-15 09:10 CET |
| **2** (queued) | single-source: one book, ≥2 segments | 13,368 | not started |
| **3** (this decision) | **singletons: one book, ONE segment** | 41,889 segments | never validated into the corpus |

Lane 3 is the long tail: individual passages that never found a partner. It is the least certain block in the plan and
the only remaining block with **no measured rate at all** — every hour estimate for it (~45 h) is arithmetic, not a
measurement.

## 2. WHY IT IS NOT SIMPLY "MORE WORK IS BETTER"

Three measured facts, each of which could make lane 3 a bad purchase:

1. **The plumbing has never been proven.** T-384: a prior pass wrote 5,202 singleton FBs into a scratch directory
   (`knowledge pipeline/stage1_5_embed_cluster/t11`), and `origin='singleton'` appears **0 times** in
   `knowledge pipeline/maxwell.db`. Nothing from that path has ever completed S2 → S4 → S5 → S6. Spending ~45 h before
   proving the pipe carries water is the exact failure mode T-384 exists to prevent.
2. **The ontology variety may not be there.** Measured: all 98 `tool_instruction`, all 25 `growth_edge` and 773 of 777
   `process_template` rows are SINGLE-SOURCE. That is **lane 2's** population, not lane 3's. So the argument "we need the
   singletons for non-principle content" does not hold — lane 2 already carries it, and lane 2 is the higher-value lane.
3. **A singleton cannot corroborate.** By construction it has one segment from one book, so it can never be
   `cross_work`. Every FB it yields is, at best, `source-supported` and never `corroborated`. If the corpus's value is
   the convergence signal, lane 3 adds volume without adding corroboration.

## 3. WHAT THE PRICING RUN WILL PRODUCE (the thing you decide on)

Before any go/no-go, a **2,000-singleton stratified sample** runs on a SCRATCH run id (never the live corpus), ~2 h,
producing four numbers that are currently unknown:

| Metric | Why it decides |
|---|---|
| `net_new_fbs_per_engine_hour` | the only fair comparison: lane 3 vs lane 2, both measured |
| `content_type_mix` | does lane 3 add `process_template` / `tool_instruction` / `growth_edge`, or more of the same? |
| `self_agreement_rate` | how many sampled singletons are fragments of a passage that another cluster already covers |
| `null_rate` | share of singletons that yield nothing (measured 7.1% on lane 1's recent quartile) |

## 4. THE PRE-DECLARED DECISION RULE

Applied to the measured sample, in this order. First rule that fires wins.

1. **PLUMBING GATE (must pass before any hour is spent).** 40 singleton records must travel S2 → S4 → S5 → S6 on a
   scratch run id and land in a store with a resolvable `fb_id`. If they cannot, lane 3 is **BLOCKED**, not priced.
2. **DROP IF WORSE THAN LANE 2.** If `net_new_fbs_per_engine_hour` < **70%** of lane 2's measured rate, lane 3 is
   **DROPPED** and the ~45 h is returned to the plan. Lane 2 is not yet measured either, so this comparison requires
   both samples; a lane-3 decision before lane 2 has a rate is a decision made on one number.
3. **RUN IF IT ADDS SOMETHING LANE 2 DOES NOT.** If the content-type mix shows ≥10 percentage points MORE
   non-principle content than lane 2, lane 3 is **RUN**, because it then buys ontology variety rather than duplication.
4. **DEFER IF IT IS ONLY VOLUME.** If it neither adds variety nor loses badly on rate, lane 3 is **DEFERRED** to after
   lane 2, and the corpus ships without it. There is no deadline that lane 3 serves.
5. **PARTIAL IS A REAL ANSWER.** If the sample shows yield concentrated in a subset (e.g. long singletons only), running
   that slice is lawful and is not the same decision as running all 41,889.

## 5. WHAT YOU ACTUALLY HAVE TO DECIDE

Not "is the pipeline good?" and not any technical detail. Exactly one thing:

> **After lane 2 finishes, do we spend roughly 45 more engine-hours on the singleton tail, or do we stop and ship?**

You will be shown the four metrics beside lane 2's own measured numbers, and the rule above will already say which option
the data points at. Your decision is whether to accept that ruling or override it — and an override is legitimate: the
rule prices *throughput and variety*, and it does not price *completeness of a knowledge base*, which is your call, not a
metric's.

**Default if you say nothing: DEFER.** Lane 3 never runs by inaction, and no work is lost by waiting — the singletons
stay in the corpus and the sample stays re-runnable.
