# FORK D — MEASURED REPAIR SCOPE OF THE COMPLETE BASELINE (2026-11-15)

Task: D-3503. Instrument: `pipeline/passage_gate.py` (gate semantics: `config/pipeline_config.yaml#stage1.passage_gate`,
`fffd_max_absolute: 0`, `fffd_max_per_1000: 0.0`). Subject: `rechunk-v4-20260929` — the only S0→S6-complete pass.
Interpreter: `/Users/barn/miniforge3/bin/python3`. Raw output: `FORK_REPAIR_SCOPE_20261115.json`, `FORK_REPAIR_CLUSTERS_20261115.json`.

## 1. The contamination, counted at three levels (all re-derived by an independent read-only delegate)

| Level | Number | Denominator | Share |
|---|---|---|---|
| Segment carrying ≥1 U+FFFD | 259 | 295,079 | 0.088 % |
| Cluster holding ≥1 gated segment | 79 | 12,514 | 0.63 % |
| S2 row whose `source_cluster` is in that set | 57 | 8,217 | 0.69 % |
| Books contributing at least one gated segment | 25 | 929 | 2.69 % |

Of the 259 gated segments, **220 sit inside a cluster and 39 are singleton-only**. `rechunk-v4-20260929` has **no
`singleton_fbs.jsonl`** — singleton extraction never ran on that pass — so those 39 produced no FB and there is
nothing to repair on the singleton side. **The repair unit is 57 convergent FBs.**

## 2. The output side is contained — measured, not assumed

- **0 of 8,217** FBs carry U+FFFD in generated prose (`name`, `definition`, `mechanism`, `application`, `boundary`,
  `failure_mode`, `context`, `consequence`, `applicability`).
- **5 of the 57** carry it in verbatim pass-through fields only: `evidence_passages_shown` (5) and
  `evidence_passages` (4). The generator never reproduced a destroyed character; it copied a damaged passage as warrant.

Conclusion: this is a **provenance repair**, not a text repair. The warrant text on 5 records is inadmissible; the
derived knowledge is not corrupted.

## 3. Cost of repair vs cost of growth — two budgets, never one

| Act | Measured basis | Cost |
|---|---|---|
| Re-extract the 57 clusters under the gate | 14.9 s median request (EVIDENCE_20261114) | **~15 min** |
| S4 classify the ≤57 returned FBs | S4 LLM, one row per cluster | ~30–45 min |
| S5 verify (DeBERTa NLI) + S6 upsert | 57 rows, fixed cost | <15 min |
| **Total repair of a CLEAN, servable baseline** | | **< 2 h** |
| Finish `corpus-pass-20261112` S2 (15,841 clusters outstanding) | ≈52 M tokens, 26.6 tok/s | **~85 h** (local) |

`corpus-pass` S2 is **2,064 rows = 11.5 % of 17,905 clusters**. The 85 h is owed for **growth** regardless of any
corruption decision. Making the repair wait on it is the mechanical cause of the slow progress.

## 4. What Fork D leaves untouched

- The chunk space: **no chunk is rewritten, no segment is re-keyed** (D-3500 rule 4 holds).
- The 12,514 clusters and the S1.5 checkpoint: **still valid**, so no global re-cluster.
- The T-391 oracle join: **24/24 preserved** (it is anchored to `corpus-pass`’s S1.5 and does not depend on this act).

## 5. What Fork D does not claim

1. It does not recover lost characters — gated segments are excluded, their text is still gone. Recovery is an S0
   re-convert of the 24 `DIRTY_LOSSY` books, additive and non-blocking.
2. It does not catch SCRAMBLED garble that carries no U+FFFD (BUG-1487 limb 2). The structural detector is the
   remaining detector gap, and it is a *different* signal from character loss.
3. It does not create per-passage provenance (T-407). Until T-407, the audit is row-level (`len(source_segments) !=
   len(evidence_passages)` on 67.2 % of rows, D-3496).
