# CROSS-RUN DUPLICATE VERDICT — measured with the dense index (2026-11-22)

**Method (the one D-3616 clause 4 mandates).** `knowledge pipeline/maxwell.db` → `vec_fbs` opened through
`pipeline/sqlite_vec_loader.py` (`vec0` extension, `SqliteVecLoad(loaded=True, method='extension')`):
**11,050** `definition_embedding float[512]` vectors — 3,401 `corpus-pass-20261112` + 7,649 `rechunk-v4-20260929`.
Cosine over L2-normalised vectors. No token proxy, no name matching.

## 1. Each run is internally clean

| run | rows | directed pairs at cos ≥ 0.95 |
|---|---|---|
| corpus-pass-20261112 | 3,401 | **0** |
| rechunk-v4-20260929 | 7,649 | **0** |

The cluster-level dedup works. There is **no intra-run redundancy** in either run.

## 2. Cross-run: the duplicate band is narrow and real

Per corpus-pass row, best cosine against ANY rechunk row:

| threshold | rows | share |
|---|---|---|
| ≥ 0.99 | 8 | 0.2% |
| ≥ 0.95 | 32 | 0.9% |
| **≥ 0.90** | **112** | **3.3%** |
| ≥ 0.85 | 259 | 7.6% |
| ≥ 0.80 | 668 | 19.6% |
| ≥ 0.70 | 2,853 | 83.9% |

median best cosine **0.749** — i.e. same *domain*, different *claim*, for the overwhelming majority.

Of the 112 pairs at ≥ 0.90: **69 share the name, 43 do NOT**. Sheet:
`governance/DUPLICATE_CANDIDATES_COSINE090_20261122.csv`.

Same concept, different label, at ≥ 0.95 — these are duplicates, not neighbours:

| cos | corpus-pass | rechunk |
|---|---|---|
| 0.975 | Relevance Theory Best Stimulus Selection | Relevance Theory Stimulus Optimization |
| 0.966 | Human Educability As Collective Advantage | Human Educability As Species Strength |
| 0.964 | Abductive Inference Diversity | Abductive Reasoning Spectrum |
| 0.957 | Prototypical Category Membership | Prototype-based Category Membership |
| 0.957 | Sociobiological Basis of Human Behavior | Sociobiological Basis of Human Psychology |
| 0.953 | Retrieval-augmented Generation | Retrieval-augmented Generation Process |
| 0.952 | Speculative Design As Critical Reflection | Speculative Design As Critical Mirror |

## 3. Why bodies differ even when the concept is the same

Source-span test (≥ 2 distinctive 20-token spans shared verbatim): **380** cross-run pairs, involving
**292 of 2,215** corpus-pass rows (**13.2%**). Of those 380, **81.6%** carry a DIFFERENT principle name.

So the mechanism is **convergent re-extraction, not paraphrase**: each run synthesises its body from *different
sentences* of the same books, and where the two happen to land on the same idea they word it independently. That is
why lexical body comparison (token Jaccard) reports ~0 duplicates while the concept-level instrument finds 112 —
and why D-3616 clause 1's "duplicates are BODIES" holds only when the body comparison is **semantic**, never lexical.

## 4. What this costs and what it does not

- **Union-commit is not a pollution event**: it would add ~3.3% redundancy (112 pairs), not a second corpus of
  restatements. D-3615's refusal of the flip stands on *serving semantics*, not on duplication.
- **Name is not a key in either direction**: 131 exact-name overlaps, but only 69 of the 112 twins share a name —
  and a shared name is mostly a different principle. Joining or de-duplicating on names is wrong both ways.
- **The multi-run scope contract needs exactly one rule**: an adjudicated cross-run twin table (112 rows), not a
  fuzzy threshold at query time.

## 5. Withdrawn

D-3615's verdict clause — *"of 342 fuzzy name near-matches (name Jaccard ≥ 0.55), ZERO are body-duplicates
(content-token Jaccard ≥ 0.5)"* — is **withdrawn**: it was produced with the token-Jaccard proxy that D-3616
clause 4 forbids, and the certified instrument contradicts it. D-3615's serving decision (dated lag, flip refused,
no union-commit) is untouched.
