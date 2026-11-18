# SPEC — Retrieval Serving Surface (P0)

spec_version: 2
governed: pipeline/retrieve.py · pipeline/retrieval_benchmark.py (the gate) · config/serving_call_sites.yaml (the call-site matrix)
authority: D-2881 (canonical-run pin) · D-2939 (name anchoring) · D-2979 (quality ranking; the record's own title spells it "D-2537", an id no record carries) · D-2724 (vector+rerank adopted) · D-2978 (spec-first) · D-2980 (one dispatcher, measured) · BUG-710
stamp: 2026-10-13 · deterministic authoring (no LLM gen)
status: owner-ratified spec-first direction; each invariant is live-verified by tests/test_retrieval_serving_spec.py

## Purpose

Definition of correct for the production retrieval serving path, written BEFORE a fix lands and
kept as the definition — not as a report. Every invariant maps 1:1 to an executable test.
The machine runner (pytest) is the grader — a local LLM may DRAFT a spec/test but never
"eyeball" correctness (R5: generator != verifier; R7: temp=0 on the runner).

Lifecycle (owner-approved, D-2978): this file is OVERWRITTEN IN PLACE when the contract changes
— never appended, never a new file per change. One spec per governed surface, paired 1:1 with
its test module; history lives in git plus the D-number that changed it.

## Invariants

### INV-1 — Golden set is pinned to the served run (BUG-710)
- **Correct:** every query in config/golden/retrieval_queries.yaml has verified_run == CANONICAL_RUN
  and a non-empty expected_names anchor. D-2939: the NAME is the anchor; the id is resolved per
  run by pipeline/golden.py.
- **Failure it prevents:** recall pinned to 0.000 because the goldens live in a superseded run —
  the S1/S2/S3 adoption gate goes blind (a regression and an improvement are equally invisible).
- **Status:** ✅ SATISFIED (version 4, 29/29 rechunk-v4-20260929, all named).

### INV-2 — Every pool leg pins to CANONICAL_RUN (D-2881)
- **Correct:** keyword / fts / vector each filter pipeline_run_id and bind it to CANONICAL_RUN, so a
  superseded run can never be served. (BUG-713: the superseded runs t11/e2e/bug198_reinject were
  purged from the store and the KNN index on 2026-10-12 — the pin is now a SECOND, independent guard,
  not the only one.)
- **Failure it prevents:** stale FBs competing at rank 1-2; dead KNN candidate slots.
- **Status:** ✅ SATISFIED.

### INV-3 — Ranking signal must not degenerate to a constant (D-2979; the record's title spells it "D-2537")
- **Correct:** the ORDER BY is the D-2979 fused quality score
  (COALESCE(confidence_score, `<config/feedback.yaml#serving.neutral_prior>`) * weight + convergent boost +
  diversity boost), gated by
  ranking.quality_score_enabled: true, and it has ONE home (_rank_sql()).
  The neutral prior is NOT a literal in the SQL: it is read from its declared home (D-2989), so the ORDER BY and
  the served SELECT cannot disagree about what an absent quality means — until 2026-10-14 this line carried a
  literal `0.5` while the same file's SELECT used NEUTRAL_PRIOR, i.e. TWO homes for ONE policy value on the
  SERVED path (the BUG-499/BUG-502 class). The repair is provably inert: the literal equalled the declared value.
- **There IS no fallback (D-2995, closes BUG-776):** with the flag false, _rank_sql() and
  _quality_field() BOTH refuse (RuntimeError) instead of returning `"borp_score DESC"`. The legacy arm
  ordered by a scalar that is constant 0.0 on every canonical row, i.e. it served rowid order while
  presenting itself as a quality ranking — a reader branching on a value nothing writes (the BUG-511
  class). "No ordering is declared" is now a refusal, never a guess (C16).
- **Status:** ✅ SATISFIED (D-2979 flipped the gate 2026-10-13; the signal is verified non-constant
  at the DATA level, not merely at the code level). The CLI fallback in pipeline/query.py carried a
  SECOND dead copy of this clause and was repointed to the ONE home by D-2980. **D-2995: the arm is
  GONE, not merely unreachable** — `ranking.quality_field` is the measure's ONE home (fail-closed read),
  and the retirement is enforced by `scripts/check_retired_names.py`; the change carried a ranked-identity
  receipt over the 29 goldens (pre == post, fingerprint 00deeb030657f314).

### INV-4 — The benchmark gate fails loud, never a false 0.000 (C16)
- **Correct:** retrieval_benchmark aborts exit 2 on any unresolvable golden (run/status/scope),
  listing each unreturnable golden instead of scoring it 0.
- **Status:** ✅ SATISFIED (fixed 2026-10-11 21:40).

### INV-5 — ONE production entry point, and every serving call site is DECLARED (D-2724 / D-2980)
- **Correct:** every declared production call site (MCP query_knowledge, graph_aware_search,
  agentic_search, the CLI default query path) calls the dispatcher search(); the dispatcher is the
  ONLY place retrieval.method is resolved. Every direct call to a retrieval LEG from any file in
  scope_globs is declared in config/serving_call_sites.yaml with a reason, and every declaration
  matches a LIVE call (both directions).
- **Why it is not bookkeeping:** D-2724 adopted vector+rerank and repointed THREE call sites; the
  MCP non-graph branch and the CLI default query path were missed and stayed on the superseded RRF
  path for two weeks with every rail green, because the fact "this module serves" had no home. An
  agent asking the MCP server saw a different retrieval method than the config declared.
- **Status:** ✅ SATISFIED (D-2980: both surfaces repointed; the matrix + its reader land together).

### INV-6 — The harness measures the SERVED path, not only A/B controls (D-2980)
- **Correct:** retrieval_benchmark reports a "production" leg that IS the dispatcher (same method,
  same pool policy, same rerank gate), and the label-free self-retrieval rail measures it too.
  The A/B legs are constructed at the SERVED pool width (serving.pool), not at a literal.
- **Failure it prevents:** the adoption gate measuring a function no user calls — the harness used
  candidate_pool 30 while production used 50-100, so "the benchmark" and "the product" were
  different functions; the ranking and rerank changes could not be validated against the served path.
- **Status:** ✅ SATISFIED (D-2980).

### INV-7 — The candidate-pool policy has ONE home (C12/C20), and the served width is a CONSTANT
- **Correct:** serving.pool.width in config/pipeline_config.yaml; read fail-closed through `required()`
  (no code default, since a default moves the value out of config — D-2644/BUG-504 class); applied by
  `_rerank_pool_size()`, which BOTH the dispatcher and the harness call. `limit` **TRUNCATES** the served
  answer; it never **sizes** the candidate pool. A caller asking for more rows than the width is REFUSED
  (fail-loud), never clamped.
- **`_rrf_leg_pool_size()` is the exception, and deliberately so:** it keeps the D2176 limit-dependent
  shape (`min(limit * rrf_leg_multiplier, rrf_leg_cap)`) because it is the raw-RRF **control leg**, not the
  served path. A "consistency" edit that makes it constant silently deletes the control and leaves an A/B
  comparing two instruments. D-2980 preserved this shape on purpose.
- **Failure it prevents:** BUG-1335. A pool sized from `limit` made a wider ask search a SUPERSET, so a
  10-row answer was not the first 10 rows of a 20-row answer — measured on the 29 goldens, top(k) was the
  prefix of a larger answer for **5 of 29** queries before this change and **29 of 29** after it, and one
  query's recall@10 read 1.000 or 0.750 decided only by the `-k` the caller passed. The benchmark's
  headline was therefore a property of the harness's `-k`, not of the served path.
- **Status:** ✅ SATISFIED (D-2980 retired the two inline literals; D-3386/BUG-1335 made the width a constant).

### INV-8 — Every serving surface DECLARES what it records, and the declaration is LIVE (D-3557)
- **Correct:** `config/serving_call_sites.yaml#telemetry` is the ONE home of the deployment-telemetry
  inventory. Each entry names a surface with a closed-vocabulary disposition — `journal` (appends to
  `telemetry.ledger` through `pipeline/serving_events.record_served`), `cli_counter` (writes the store's
  two runtime columns directly, the pre-existing T4 path), or `none` (**only** with a reason of at least
  20 characters). Every entry in `production_call_sites` must appear in the inventory, so a surface
  cannot serve unmeasured. `pipeline/serving_events.py` records `fb_id`s and never joins the store: it
  must not open a database at all, and it never names a store column in code — a store-column mention
  census counts the files that NAME a column as the files that DEPEND on it, and this module
  deliberately depends on none.
- **Failure it prevents:** the measured defect this invariant was cut for. FOUR production call sites
  were declared and exactly ONE recorded anything. `pipeline.feedback.mark_fb_retrieved` — the only
  writer of the store's deployment columns — has ONE caller, the human CLI. The MCP door, the surface
  agents actually use, opens the store `mode=ro` on purpose (the correct property for a serving door)
  and therefore could not count itself at all. MEASURED 2026-11-18: 90 retrievals in the store in
  total, 88 of them before 2026-10-12 and 2 in the month since, and no way to tell "the content was
  never used" from "the instrument was never attached" — the unfalsifiable shape already paid for once
  in T-445/BUG-1582.
- **What it does NOT claim.** A ledger row says an FB was SERVED, never that it WORKED. The outcome limb
  has no surface anywhere in this tree; treating a retrieval count as a usefulness count is the
  BUG-1353/D-3273 defect (a fabricated measure standing where a measured one is absent).
- **Status:** ✅ SATISFIED — `test_every_serving_surface_declares_what_it_records` (both directions, six
  known-answer controls), `test_the_telemetry_ledger_is_not_the_store`, plus the end-to-end wiring probe
  at `governance/evidence/serving_ledger_wiring_probe_20261118.json`.

## Non-goals (out of scope for this spec)
- BUG-712 content_type routing collapse — a separate surface.
- The 4-factor WEIGHTS themselves live in config/pipeline_config.yaml (C12), not here.
- The MCP payload still EXPOSES borp_score / feedback_score (retired/derived fields). Changing an
  MCP output schema is a contract change and needs its own decision; it is named here so it is a
  declared residual rather than a blindspot.
  **D-2989 (2026-10-13): the residual now has a HOME and a RAIL.** The disposition of every advertised store field
  is declared in `config/served_fields.yaml` (the owner word, the enforced vocabulary, the shrink-only ceiling) and
  re-measured on every ladder run by `scripts/check_served_fields.py` (rc 2 = the owner word is owed, rc 1 = an
  UNDECLARED advert or a stale declaration). The payload's promise is now: a published field is TRUE or DECLARED —
  `specs/served_fields.spec.md` is the paired contract.

## Open items recorded by this spec (so they are not blindspots)
1. ~~The MCP query_knowledge payload advertises borp_score (retired constant)~~ — **CLOSED 2026-10-14**:
   D-2994 retired it from all three serving surfaces (owner word `retire`, T-107) and D-2995 removed every
   internal reader plus the INSERT default that fabricated the 0.0. The disposition of every advertised
   store field lives in `config/served_fields.yaml`; the retired name is now governed by
   `config/retired_names.yaml` + `scripts/check_retired_names.py`.
2. config serving.superseded_runs still lists the purged runs: it is the purge/restore-path
   declaration read by scripts/purge_superseded_runs.py, and it is now inert for serving (nothing
   un-purged exists). Retiring it requires the archive-restore path to be re-declared.
