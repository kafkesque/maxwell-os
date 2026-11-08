#!/usr/bin/env python3
"""
pipeline/retrieval_benchmark.py — Golden-set retrieval recall/precision harness.
===============================================================================
D2511. This is the measurement harness that UN-GATES S1 (contextual/late-chunk),
S2 (cross-encoder rerank), and S3 (HyDE): a candidate retrieval change is only
adoptable if it IMPROVES recall@k / MRR / precision@k on the golden query set
WITHOUT regressing the others.

Measures, for each golden query, the SERVED path and its A/B controls:
  * PRODUCTION   (the dispatcher, D-2724/D-2980 - what serving actually returns) [reference]
  * FTS only     (lexical baseline — good at vocabulary overlap)
  * VECTOR only  (semantic — the leg D2509 repaired)
  * HYBRID (RRF) (the superseded fusion path, kept as a control)

And, when enabled, the re-rank pass over the hybrid candidate pool:
  * HYBRID + RERANK  (S2 — cross-encoder bge-reranker-v2-m3, config-gated)

Metrics (k = config/golden retrieval_queries top-k, default 10):
  * recall@k      : fraction of expected fb_ids found in top-k (primary)
  * MRR           : mean reciprocal rank of the first expected hit
  * precision@k   : expected hits / k

C12: all thresholds/limits from config (retrieval_benchmark block) with
documented fallbacks. C16: no silent errors — a query with a missing expected
FB aborts loudly instead of quietly reporting 0.

Usage:
    /opt/homebrew/bin/python3 pipeline/retrieval_benchmark.py
    /opt/homebrew/bin/python3 pipeline/retrieval_benchmark.py --rerank   # S2 A/B
    /opt/homebrew/bin/python3 pipeline/retrieval_benchmark.py --json
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import sqlite3
import sys
from functools import lru_cache
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# D-2939: owner-approved NAMES -> current fb_ids (the pointer is mechanical).
from pipeline.golden import resolve_golden_anchors, sample_self_retrieval  # noqa: E402

# C6: crash-safe write (tempfile -> fsync -> os.replace). The ONE existing home; never a second one.
from pipeline.io_guard import safe_write  # noqa: E402
from pipeline.pipeline_paths import (  # noqa: E402
    CANONICAL_RUN,
    DB_PATH,
    HYDE_MAX_TOKENS,
    HYDE_MODEL,
    RERANK_POOL_WIDTH,  # D-3386/BUG-1335: the served pool is a constant width
    required,
    required_mapping,
    required_sequence,
)
from pipeline.retrieve import (  # noqa: E402  D-2980: search() = the SERVED path; the rest are A/B controls
    _rerank_pool_size,
    _rrf_leg_pool_size,  # D-3386/BUG-1335: the CONTROL leg's shape, asserted still limit-dependent
    get_conn,
    search,
    search_fts,
    search_hybrid,
    search_vector,
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
GOLDEN_PATH = PROJECT_ROOT / "config" / "golden" / "retrieval_queries.yaml"

# ══ THE LEG MUST BE THE LEG THAT RAN (D-3273 / BUG-1332) ═══════════════════════════════════════════════
# MEASURED 2026-11-07 on this machine, two-sided on ONE query against ONE store:
#   * under the DECLARED interpreter (config/pipeline_config.yaml#run.python_bin = miniforge3 3.13.12)
#     `import sqlite_vec` raises, so `pipeline.retrieve.search_vector` catches the failure and RETURNS
#     `search_fts(...)` (pipeline/retrieve.py: `except Exception: pass` then `⚠️ vec_fbs unavailable`)
#     -> ['Institutional Response to Crisis', 'Community Care Enlarges Life', ...]   (2 of 4 anchors)
#   * under /opt/homebrew/bin/python3.14 (sqlite_vec importable) the vector leg is LIVE
#     -> ['Institutional Response to Crisis', 'Resilience in Adversity', ...]        (4 of 4 anchors)
# So `vector`, `vector+rerank`, `hybrid` and `production` executed the LEXICAL leg while the table printed a
# vector label. The fact was already DECLARED (config/curation_withdrawal.yaml#vec_loader, 2026-10-23) and the
# module docstring even names the right interpreter in its Usage line - but a usage line is a preference and a
# declaration with no reader is read as a capability (BUG-1241). THIS is the reader.
#
# THE SHAPE IS FAIL-CLOSED AND FORWARD-COMPATIBLE: `LEXICAL_ONLY_LEGS` is a WHITELIST of legs PROVEN lexical
# (`fts` only). Every other leg name - including one added years from now - is treated as vector-dependent, so a
# new leg can never inherit a silent FTS substitution. `fts` is exempt LOUDLY, because a lexical-only run is a
# legitimate measurement and refusing it would be a false red that spends this guard's authority (D-3273).
LEXICAL_ONLY_LEGS: frozenset[str] = frozenset({"fts"})

# ══ THE POOL IS THE UNION OF THE LEGS, NOT ONE LEG'S TOP-N (T-116 limb 2 / BUG-1333) ═════════════════
# A golden set is only a MEASUREMENT if a candidate can be in it because SOME leg found it. When the pool is
# the served leg's own top-5 and the score is recall@10, the expected set is a subset of the list it is scored
# against and the number is set inclusion (see config/measurement_baselines.yaml#rails[retrieval].ceiling).
# `served_rank` is the number that decides whether a query is worth keeping: EMPTY means the served leg does
# not return that candidate at ANY rank inside the pool — which is the only kind of row that can measure a
# retrieval improvement, and the only kind T-116 limb 2 may hand a human to sign.
_POOLABLE_LEGS: tuple[str, ...] = ("production", "fts", "vector", "hybrid")
SERVED_LEG: str = "production"

_CFG_PATH = PROJECT_ROOT / "config" / "pipeline_config.yaml"
_CFG_HOME = str(_CFG_PATH.relative_to(_CFG_PATH.parent.parent))  # D-2982: derived, not a second copy
with open(_CFG_PATH, encoding='utf-8') as _f:
    _CFG = yaml.safe_load(_f) or {}
# D-2982 (C16/D-2644): both blocks are DECLARED. `candidate_pool: 0` means "derive the pool from
# serving.pool", so an absent block silently changed the harness's own pool policy, and an absent
# serving block silently emptied the anchors the harness exists to measure - both FAIL OPEN.
_BENCH: dict = required_mapping(_CFG, "retrieval_benchmark", where=_CFG_HOME)
_SERVING: dict = required_mapping(_CFG, "serving", where=_CFG_HOME)
DEFAULT_K: int = int(required(_BENCH, "top_k", where=_CFG_HOME))
DEFAULT_POOL: int = int(required(_BENCH, "candidate_pool", where=_CFG_HOME))
# D-2980: the measured method set. "production" is the dispatcher (what serving returns);
# the rest are A/B controls. Order = reference first.
DEFAULT_METHODS: list[str] = ["production", "fts", "vector", "hybrid"]
# D-2936: the scope a golden id must live in to be measurable at all.
DEFAULT_SERVING_SCOPE: str = str(required(_SERVING, "index_scope", where=_CFG_HOME))
# C16/BUG-710: never report a recall number for a golden the harness cannot resolve.
_REQUIRE_RESOLVABLE: bool = bool(required(_SERVING, "require_resolvable_goldens", where=_CFG_HOME))

# T-116 limb (2): the pool sheet's declared shape. Config-first (C12) - depth and leg order are policy.
_POOL_SHEET_CFG: dict = required_mapping(_BENCH, "pool_sheet", where=_CFG_HOME)
POOL_SHEET_DEPTH: int = int(required(_POOL_SHEET_CFG, "depth", where=_CFG_HOME))
POOL_SHEET_LEGS: list[str] = [str(x) for x in required(_POOL_SHEET_CFG, "legs", where=_CFG_HOME)]
# The definition snippet the owner reads while signing: SAME key the reanchor generator reads
# (`retrieval_benchmark.reanchor.snippet_chars`) — one home, two readers, never a second copy (C12).
_REANCHOR_CFG: dict = required_mapping(_BENCH, "reanchor", where=_CFG_HOME)
POOL_SNIPPET_CHARS: int = int(required(_REANCHOR_CFG, "snippet_chars", where=_CFG_HOME))


def vec_leg_state(conn: sqlite3.Connection) -> tuple[bool, str]:
    """Can THIS connection SERVE the vector leg, or would ``search_vector`` silently answer with FTS?

    ASK THE AUTHORITY, NEVER RE-IMPLEMENT ITS RULE (D-3034). The answer is composed of three MEASURED facts,
    each read from the thing that owns it:

      1. the ONE loader (`pipeline.sqlite_vec_loader.load_sqlite_vec`) reports the extension registered — the
         same call `get_conn` makes, so this can never disagree with the connection it is judging;
      2. `vec_version()` executes ON THIS CONNECTION — a capability probe, not a package-lookup: an extension
         that imports but failed to register `vec0` answers `no such function`, and a `find_spec` would miss it;
      3. the store actually carries a vec table — a live extension over a store with no `vec_fbs` still
         degrades every KNN query.

    Args:
        conn: a read-only connection from ``pipeline.retrieve.get_conn``.

    Returns:
        ``(True, "live")`` when all three hold; otherwise ``(False, why)`` where ``why`` names the FIRST failing
        fact — a verdict may not claim more than its instrument measured (D-3273 clause 1).
    """
    from pipeline.sqlite_vec_loader import load_sqlite_vec  # the ONE loader (no second rule)

    loaded = load_sqlite_vec(conn)
    if not loaded.loaded:
        return False, ("sqlite-vec is not loadable in " + sys.executable + " (" + str(loaded.error) + ")")
    try:
        conn.execute("select vec_version()").fetchone()
    except sqlite3.Error as e:  # C16: the reason travels with the verdict, never swallowed
        return False, "vec0 is not registered on this connection (" + str(e) + ")"
    try:
        tables = {
            str(r[0])
            for r in conn.execute(
                "select name from sqlite_master where type='table' and name like 'vec_%'"
            )
        }
    except sqlite3.Error as e:
        return False, "the store's table list is unreadable (" + str(e) + ")"
    if not tables:
        return False, "the store carries no vec_* table"
    return True, "live"


def degraded_legs(legs: list[str], vec_ok: bool) -> list[str]:
    """Which of the requested legs would execute a DIFFERENT function than the one it is labelled with.

    PURE and store-free, so the ladder can control it without an index (BUG-492). Fail-closed by construction:
    the exemption is a whitelist of legs PROVEN lexical, so a leg nobody has classified is treated as
    vector-dependent rather than silently inheriting the FTS substitution.

    Args:
        legs: the leg names this run intends to measure, in the harness's own vocabulary.
        vec_ok: the reading from :func:`vec_leg_state`.

    Returns:
        ``[]`` when the reading is live OR every requested leg is lexical-only; otherwise the offending legs,
        in the caller's order. A live vector leg NEVER blocks a run — that would be the false red.
    """
    if vec_ok:
        return []
    return [leg for leg in legs if leg not in LEXICAL_ONLY_LEGS]


def _leg_refusal(blocked: list[str], why: str) -> None:
    """Print a refusal whose REMEDY IS REACHABLE in the very state it reports (D-3273 clause 3)."""
    print("\n  ❌ CANNOT MEASURE — " + str(len(blocked)) + " requested leg(s) would execute FTS, not the leg "
          "they are labelled with: " + ", ".join(blocked))
    print("     reading: " + why)
    print("     reason : pipeline.retrieve.search_vector catches the failure and RETURNS search_fts(...), so a")
    print("              recall filed under 'vector' would be a LEXICAL recall wearing a vector label (D-3273).")
    print("     remedy : config/curation_withdrawal.yaml#vec_loader.interpreter declares the interpreter that")
    print("              CAN load sqlite-vec on this machine. Re-run under it, e.g.:")
    print("                /opt/homebrew/bin/python3 pipeline/retrieval_benchmark.py")
    print("              A deliberately lexical measurement needs no override: it asks for --methods fts only.")


def _selftest() -> int:
    """Known-answer controls for the LEG GUARD — pure: no store, no model, no network (BUG-492).

    A guard that has never been seen to FIRE is a comment, and a guard that has never been seen to STAY QUIET
    is a false alarm waiting to spend the rail's authority (D-3273). Five controls, both directions:

      1. live vector leg, the full declared set            -> quiet (the guard must not block the normal run)
      2. degraded vector leg, the full declared set        -> all four non-lexical legs, in caller order
      3. degraded vector leg, `fts` only                   -> quiet (a lexical-only run is a REAL measurement)
      4. degraded vector leg, a leg nobody classified      -> refused (fail-closed: a future leg cannot inherit
                                                              the FTS substitution silently)
      5. live vector leg, a leg nobody classified          -> quiet (readiness, never the leg's name, decides)

    Returns:
        0 when every control answers as declared; 1 otherwise. C16: a failing control prints its own name.
    """
    full = ["production", "fts", "vector", "hybrid"]
    unknown = ["a-leg-nobody-classified"]
    checks: list[tuple[str, bool, object, object]] = [
        ("a LIVE vector leg lets the declared set through", degraded_legs(full, True), []),
        ("a DEGRADED vector leg names every non-lexical leg", degraded_legs(full, False),
         ["production", "vector", "hybrid"]),
        ("a deliberately LEXICAL run is NOT refused", degraded_legs(["fts"], False), []),
        ("a leg nobody classified is refused, never inherited", degraded_legs(unknown, False), unknown),
        ("a LIVE vector leg does not block an unknown leg", degraded_legs(unknown, True), []),
    ]
    bad = 0
    for label, got, want in checks:
        ok = got == want
        bad += 0 if ok else 1
        print(f"  {'ok  ' if ok else 'FAIL'} {label}" + ("" if ok else f" (got {got!r}, wanted {want!r})"))

    # ── THE TABLE'S CEILING READER (BUG-1333, corrected 2026-11-07) — both directions, still pure ────────
    # The table used to print `production 1.000` with nothing beside it while the registry had carried the
    # `by_construction` ceiling since 2026-10-13 (D-2991). These controls prove the reader REFUSES a metric
    # with no declared ceiling AND that it does not claim "ruler" evidence for a ceiling that is not
    # by-construction (a false claim in the other direction would be worse than the omission it replaced).
    def _refused(rail: dict | None) -> str:
        """Return the refusal text, or '' when the rail was accepted. Never lets SystemExit escape."""
        try:
            _rail_or_refuse(rail, "selftest")
        except SystemExit as e:
            return str(e)
        return ""

    def _pool_refused(legs: list[str]) -> bool:
        """True when the pool REFUSES a leg nobody classified (never inherit, never guess)."""
        try:
            fuse_pool({}, legs)
        except ValueError:
            return True
        return False

    # ── THE SERVED POOL WIDTH (D-3386/BUG-1335) — the top-k contract, both directions ────────────────
    # A guard that has never been seen to fire is a comment. The width control below was RED before this
    # change (the pool read {25, 50, 100} for k in {5, 10, 20}), which is the demonstration that it fires.

    def _served_prefix(cands: list[tuple[str, float]], k: int) -> list[str]:
        """Mirror the served path: ONE pool width, a STABLE sort over it, then TRUNCATE to k.

        These are the same three operations `search()` performs (size the pool -> stable re-rank ->
        `top_k`), so an edit that re-couples the width to `limit` reds the identity control below.
        """
        pool = cands[:_rerank_pool_size(k)]
        ranked = sorted(pool, key=lambda t: t[1], reverse=True)  # stable, as pipeline/rerank.py sorts
        return [c[0] for c in ranked[:k]]

    def _over_refused(n: int) -> bool:
        """True when the served pool REFUSES an over-ask instead of clamping it (C16)."""
        try:
            _rerank_pool_size(n)
        except ValueError:
            return True
        return False

    # A fixture with DELIBERATE TIES (i % 7): the prefix property must survive equal scores, because
    # the re-rank tie-break is input position and the input is the pool.
    fixture: list[tuple[str, float]] = [(f"fb{i:03d}", 1.0 - (i % 7) * 0.05) for i in range(RERANK_POOL_WIDTH)]

    extra: list[tuple[str, bool]] = [
        ("a metric with NO registry row is REFUSED, not printed blank",
         "no row in" in _refused(None)),
        ("a DECLARED rail is accepted",
         _refused({"ceiling": {"kind": "measured", "value": 0.9}}) == ""),
        ("a by_construction ceiling names the RULER, not the retrieval",
         "evidence about the RULER" in _ceiling_sentence(
             {"ceiling": {"kind": "by_construction", "value": 1.0, "source": "D-2991"}})),
        ("a MEASURED ceiling makes no such claim",
         "evidence about the RULER" not in _ceiling_sentence(
             {"ceiling": {"kind": "measured", "value": 0.92, "source": "D-X"}})),
        ("the ceiling sentence always carries the value",
         "0.92" in _ceiling_sentence({"ceiling": {"kind": "measured", "value": 0.92}})),
        # ── THE POOLED CANDIDATE POOL (T-116 limb 2 / BUG-1333) — the pure fuse, both directions ────────
        ("a candidate only a CONTROL leg returns carries NO served rank",
         [r["served_rank"] for r in fuse_pool({"production": ["a"], "fts": ["b"]},
                                              ["production", "fts"]) if r["fb_id"] == "b"] == [None]),
        ("a candidate the SERVED leg returns carries its served rank",
         [r["served_rank"] for r in fuse_pool({"production": ["a", "b"], "fts": ["b"]},
                                              ["production", "fts"]) if r["fb_id"] == "b"] == [2]),
        ("the pool DEDUPLICATES a candidate two legs both returned",
         len(fuse_pool({"production": ["a"], "vector": ["a", "c"]}, ["production", "vector"])) == 2),
        ("the FIRST declared leg names the candidate (why served must be first)",
         [r["leg"] for r in fuse_pool({"production": ["b"], "vector": ["b"]},
                                      ["vector", "production"]) if r["fb_id"] == "b"] == ["vector"]),
        ("a leg nobody classified is REFUSED, never pooled",
         _pool_refused(["a-leg-nobody-classified"])),
        ("pool_stats counts the served MISSES, not the hits",
         pool_stats(fuse_pool({"production": ["a"], "fts": ["b", "c"]},
                              ["production", "fts"]))["served_misses"] == 2),
        # ── D-3386/BUG-1335: the served pool is ONE WIDTH and `limit` only TRUNCATES ────────────────────
        ("the served pool is ONE width for every k, including the declared width",
         {_rerank_pool_size(k) for k in (1, 5, 10, 20, 50, RERANK_POOL_WIDTH)} == {RERANK_POOL_WIDTH}),
        ("the first k rows ARE the first k of a larger answer (k in 5,10,20; n in 10,40)",
         all(_served_prefix(fixture, k) == _served_prefix(fixture, k + n)[:k]
             for k in (5, 10, 20) for n in (10, 40))),
        ("that identity survives EQUAL scores (the fixture carries ties by construction)",
         len({s for _, s in fixture}) < len(fixture)),
        ("an over-ask is REFUSED, never silently clamped at the cap",
         _over_refused(RERANK_POOL_WIDTH + 1)),
        ("the raw-RRF CONTROL leg still VARIES with limit (D-2980 shape preserved)",
         _rrf_leg_pool_size(10) != _rrf_leg_pool_size(20)),
    ]
    for label, ok in extra:
        bad += 0 if ok else 1
        print(f"  {'ok  ' if ok else 'FAIL'} {label}")
    print(f"  {'ok' if not bad else 'FAIL'} leg-guard selftest: "
          f"{len(checks) + len(extra) - bad}/{len(checks) + len(extra)} control(s) fire")
    return 0 if not bad else 1




def _load_golden(path: Path) -> list[dict]:
    with open(path, encoding='utf-8') as f:
        data = yaml.safe_load(f)
    return data.get("queries", [])


def _resolvability(conn, queries: list[dict], serving_scope: str) -> dict:
    """C16 precondition: can each golden id be returned by the SERVING path at all?

    BUG-710: this harness reported recall@k = 0.000 for 30/30 goldens and it was
    read as a retrieval-quality regression. It was not: every golden fb_id belonged
    to the superseded t11 run, while serving is pinned to CANONICAL_RUN (D-2881), so
    the expected ids were STRUCTURALLY unreturnable. A benchmark that cannot fail
    loud about that is worse than no benchmark — it inverts the signal.

    For every expected id this reports:
      * found          : the id exists in the store at all
      * run            : the pipeline_run_id it belongs to
      * in_scope       : run == CANONICAL_RUN when serving_scope == "canonical_run"
      * status         : PASS / QUARANTINE (QUARANTINE is filtered out of serving
                         unless include_quarantine is set, so it is also unreturnable)
      * measurable     : in_scope AND status == 'PASS'
    """
    rows: list[dict] = []
    for q in queries:
        for expected in q.get("expected", []):
            hit = conn.execute(
                "SELECT fb_id, pipeline_run_id, status, name FROM fbs WHERE fb_id LIKE ? LIMIT 1",
                (expected + "%",),
            ).fetchone()
            if hit is None:
                rows.append({"query": q.get("query", ""), "expected": expected, "found": False,
                             "run": None, "in_scope": False, "status": None, "name": None, "measurable": False})
                continue
            in_scope = serving_scope != "canonical_run" or hit["pipeline_run_id"] == CANONICAL_RUN
            rows.append({
                "query": q.get("query", ""), "expected": expected, "found": True,
                "run": hit["pipeline_run_id"], "in_scope": in_scope, "status": hit["status"],
                "name": hit["name"], "measurable": bool(in_scope and hit["status"] == "PASS"),
            })
    meas = sum(1 for r in rows if r["measurable"])
    return {
        "serving_scope": serving_scope,
        "canonical_run": CANONICAL_RUN,
        "total": len(rows),
        "measurable": meas,
        "unreturnable": len(rows) - meas,
        "rows": rows,
    }


def _ids(results: list[dict]) -> list[str]:
    return [r["fb_id"] for r in results]


def _recall_at_k(expected: list[str], got: list[str], k: int) -> float:
    got = got[:k]
    hits = sum(1 for e in expected if any(g.startswith(e) for g in got))
    return hits / len(expected) if expected else 0.0


def _mrr(expected: list[str], got: list[str], k: int) -> float:
    got = got[:k]
    for rank, g in enumerate(got, 1):
        if any(g.startswith(e) for e in expected):
            return 1.0 / rank
    return 0.0


def _precision_at_k(expected: list[str], got: list[str], k: int) -> float:
    got = got[:k]
    hits = sum(1 for e in expected if any(g.startswith(e) for g in got))
    return hits / k if k else 0.0


def fuse_pool(per_leg: dict[str, list[list[str]]], legs: list[str]) -> list[dict]:
    """UNION the legs' ranked lists into ONE candidate pool, keeping each candidate's BEST (first-leg) rank.

    Pure: takes ``{leg: [fb_id, ...]}`` so every control below runs without a store, a model or a network
    (BUG-492: a guard that needs the FAISS index is a guard that never runs).

    The two numbers that decide whether a pooled row is worth a human's attention:
      ``rank``        the candidate's rank in the FIRST declared leg that returned it (``legs[0]`` is the
                      served leg, so this is the served rank whenever the served leg found it at all)
      ``served_rank`` the candidate's rank in the SERVED leg, or ``None`` when the served leg MISSES it

    ``None`` is the load-bearing value: a candidate the served leg does not return inside the pool is the only
    kind of row that can measure a retrieval improvement, because the ruler can finally be failed. A pool whose
    rows all carry a served rank is the BUG-1333 ruler one level out.

    Args:
        per_leg: ranked fb_id lists, one per leg name. A leg that was not run may be absent.
        legs: the POOL ORDER. The first leg to return a candidate names it, so this order is a declaration,
            not a preference — putting a control leg first would relabel every row.

    Returns:
        One dict per distinct fb_id, in first-seen order: ``{fb_id, leg, rank, served_rank}``. An unknown leg
        name in ``legs`` is a ValueError: a leg nobody classified may not silently pool.
    """
    for leg in legs:
        if leg not in _POOLABLE_LEGS:
            raise ValueError("leg " + leg + " is not poolable (see _leg_results)")
    seen: dict[str, dict] = {}
    order: list[str] = []
    for leg in legs:
        for rank, fb_id in enumerate(per_leg.get(leg) or [], 1):
            if fb_id not in seen:
                seen[fb_id] = {"fb_id": fb_id, "leg": leg, "rank": rank, "served_rank": None}
                order.append(fb_id)
    served_ids = per_leg.get(SERVED_LEG) or []
    served_rank = {fb_id: i for i, fb_id in enumerate(served_ids, 1)}
    for fb_id in order:
        seen[fb_id]["served_rank"] = served_rank.get(fb_id)
    return [seen[fb_id] for fb_id in order]


def pool_stats(pooled: list[dict]) -> dict:
    """The MEASUREMENT BUG-1333 asked for: how many candidates, and how many the served leg MISSES.

    Pure, so the sheet's headline can be controlled without a store.
    """
    total = len(pooled)
    missed = sum(1 for r in pooled if r["served_rank"] is None)
    return {
        "candidates": total,
        "served_hits": total - missed,
        "served_misses": missed,
        "deepest_served_rank": max((r["served_rank"] for r in pooled if r["served_rank"]), default=0),
        "by_leg": {leg: sum(1 for r in pooled if r["leg"] == leg) for leg in _POOLABLE_LEGS},
    }


def _rrf_fuse(legs: list[list[dict]], k: int = 60) -> list[dict]:
    """Fuse ranked legs via Reciprocal Rank Fusion (D2176, mirror of search_hybrid).

    Pure helper so the S1 A/B can fuse FTS + a *contextual* vector leg without
    re-implementing RRF inline. Order-preserving; returns a single ranked list.
    """
    scores: dict[str, float] = {}
    order: list[str] = []
    for leg in legs:
        for rank, r in enumerate(leg, 1):
            fid = r["fb_id"]
            if fid not in scores:
                order.append(fid)
            scores[fid] = scores.get(fid, 0.0) + 1.0 / (k + rank)
    ranked = sorted(order, key=lambda fid: scores[fid], reverse=True)
    return [{"fb_id": fid} for fid in ranked]


def _rerank(conn, query: str, candidates: list[dict], top_k: int) -> list[dict]:
    """S2: cross-encoder rerank of a candidate pool (config-gated).

    Lazy-imports so the benchmark runs without transformers/torch installed.
    bge-reranker-v2-m3 (already cached + verified) scores (query, definition)
    pairs; higher = more relevant. C16: a rerank failure raises rather than
    silently returning the unfused list.
    """
    from pipeline.rerank import rerank_candidates
    return rerank_candidates(query, candidates, top_k=top_k)


@lru_cache(maxsize=None)
def _generate_hypothetical(query: str) -> str:
    """S3 HyDE (D2521): generate a hypothetical FB definition for `query`.

    HyDE (Hypothetical Document Embeddings) embeds a GENERATED passage instead
    of the raw query, so the vector leg matches on the definition surface the
    corpus was embedded on — recovering the "abstract query → concrete answer"
    gap. Uses the generator LLM (config `hyde.model`, temp 0.0 per R7).

    lru_cache avoids re-generating the same query when both `hyde` and
    `hybrid+hyde` legs run in one invocation. C16: generation failure raises.
    """
    from pipeline.omlx_call import call_omlx

    system = (
        "You are a retrieval-hypothesis generator. Write ONE short paragraph "
        "(3-5 sentences) that a knowledge card answering the query would "
        "plausibly use as its core definition. Output only the paragraph — no "
        "preamble, no labels, no quotes."
    )
    prompt = f"Query: {query}\n\nHypothetical definition paragraph:"
    return call_omlx(
        prompt=prompt,
        model=HYDE_MODEL,
        system=system,
        max_tokens=HYDE_MAX_TOKENS,
    ).strip()


def _leg_results(conn, leg: str, query: str, limit: int) -> list[dict]:
    """The ONE vocabulary for the four POOLABLE legs — read by the benchmark AND by the pool sheet.

    C12/D-3034: "what does leg X mean" has one home. The A/B labels `hybrid-ctx`, `vector+rerank`,
    `hybrid+rerank`, `hyde` and `hybrid+hyde` are NOT here, deliberately: a pooled candidate sheet may only
    contain candidates a leg actually returned at a rank, and a rerank/fusion leg's output is a TRANSFORM of
    another leg's pool, so pooling it would count one candidate three times under three labels (the
    single-leg 150-of-150 defect of BUG-1333, one level up).
    """
    if leg == "production":
        # D-2980: EXACTLY what serving does - the dispatcher with its config-selected method, its own
        # pool policy (_rerank_pool_size) and its rerank gate. The REFERENCE leg (BUG-710).
        return search(conn, query, limit=limit)
    if leg == "fts":
        return search_fts(conn, query, limit=limit)
    if leg == "vector":
        return search_vector(conn, query, limit=limit)
    if leg == "hybrid":
        # rerank=False keeps this the raw-RRF baseline even when config rerank.enabled.
        return search_hybrid(conn, query, limit=limit, rerank=False)
    raise ValueError("leg " + leg + " is not poolable (see _leg_results)")


def _run_method(conn, name: str, query: str, expected: list[str],
                k: int, pool: int, rerank: bool) -> dict:
    if name in _POOLABLE_LEGS:
        got = _ids(_leg_results(conn, name, query, k if name == "production" else pool))
    elif name == "hybrid-ctx":
        # S1 A/B: fuse FTS + CONTEXTUAL vector leg (vec_fbs_ctx) instead of vec_fbs.
        fts = search_fts(conn, query, limit=pool)
        vec = search_vector(conn, query, limit=pool, vec_table="vec_fbs_ctx")
        got = _ids(_rrf_fuse([fts, vec]))
    elif name == "vector+rerank":
        # D-2723: rerank over the PURE VECTOR pool (no RRF fusion). Forensic gap:
        # hybrid-RRF recall (0.833) < vector (0.900) — RRF fusion is recall-negative.
        # This leg isolates whether rerank on the un-fused vector pool recovers the
        # best of both: vector recall + cross-encoder MRR.
        candidates = search_vector(conn, query, limit=pool)
        got = _ids(_rerank(conn, query, candidates, top_k=k))
    elif name == "hybrid+rerank":
        # rerank=False → raw pool; explicit _rerank pass (S2 A/B control).
        candidates = search_hybrid(conn, query, limit=pool, rerank=False)
        got = _ids(_rerank(conn, query, candidates, top_k=k))
    elif name == "hyde":
        # S3: embed the GENERATED hypothetical doc, not the raw query.
        hyde_doc = _generate_hypothetical(query)
        got = _ids(search_vector(conn, hyde_doc, limit=pool))
    elif name == "hybrid+hyde":
        # S3 A/B: fuse FTS with the HyDE vector leg (replaces raw-query vector).
        fts = search_fts(conn, query, limit=pool)
        hyde_doc = _generate_hypothetical(query)
        vec = search_vector(conn, hyde_doc, limit=pool)
        got = _ids(_rrf_fuse([fts, vec]))
    else:
        raise ValueError(f"unknown method {name}")

    return {
        "recall": round(_recall_at_k(expected, got, k), 4),
        "mrr": round(_mrr(expected, got, k), 4),
        "precision": round(_precision_at_k(expected, got, k), 4),
        "top_hits": [g[:16] for g in got[:k]],
    }


_METRIC = "retrieval_recall_at_k"


def _declared_rail_or_refuse(where: str) -> dict:
    """The ONE reader of the metric registry (C12/D-3034) — a published number must have a declared ceiling.

    MEASURED 2026-11-07 (BUG-1333 correction). D-2991 declared this ruler's ceiling `by_construction` and
    `config/measurement_baselines.yaml` has carried it beside the number since 2026-10-13; `scripts/
    check_measurement_baselines.py` even prints `REACHES its by_construction ceiling - the ruler is saturated`
    on every run. So the fact was NOT undeclared. What was missing is a READER AT THE TABLE: `--emit` read the
    registry and the human-facing table did not, so the one place a number is actually looked at printed
    `production 1.000` with nothing beside it. A declaration with a reader in one path and none in the other is
    the BUG-1241 class, one path over.

    FAIL-CLOSED ON BOTH PATHS NOW: a metric with no registry row may not be printed by the TABLE either, which
    is what makes this a reader rather than a decoration.
    """
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
    from lib.measure import declared_rail  # noqa: E402

    rail = declared_rail(_METRIC)
    return _rail_or_refuse(rail, where)


def _rail_or_refuse(rail: dict | None, where: str) -> dict:
    """PURE half of the reader, so the refusal can be SEEN to fire without a registry (BUG-492).

    A guard that can only be exercised against live state is a guard that is never exercised.
    """
    if not rail:
        raise SystemExit("FAIL-CLOSED (T-127 / BUG-1333): " + _METRIC + " has no row in "
                         "config/measurement_baselines.yaml - an instrument may not publish an accuracy "
                         "the registry does not declare (" + where + ")")
    return rail


def _ceiling_sentence(rail: dict) -> str:
    """One line a human can act on: the ceiling, its kind, and whether reaching it is evidence about the ruler."""
    ceiling = dict(rail.get("ceiling") or {})
    kind = str(ceiling.get("kind") or "undeclared")
    value = ceiling.get("value")
    if kind == "by_construction":
        return ("ceiling " + str(value) + " (by_construction, " + str(ceiling.get("source")) + "): reaching it "
                "is evidence about the RULER, not about retrieval - the anchors were drawn from this leg's own "
                "pool, so a degradation that stays inside the top k is INVISIBLE to this number")
    return ("ceiling " + str(value) + " (" + kind + (", " + str(ceiling.get("source")) if ceiling.get("source") else "") + ")")


def run_pool_sheet(conn, queries: list[dict], legs: list[str], depth: int, k: int,
                   out_path: Path) -> int:
    """T-116 limb (2): write the POOLED candidate sheet and MEASURE the ruler's remaining blindness.

    WHAT IT DOES NOT DO, ON PURPOSE. It mints no label and writes no golden file (D-2898/D-2939: the query may
    be proposed, the label is the owner's). It produces a CSV a human reads, beside the existing reviewed sheet,
    so the same applier stays the only writer.

    WHY THE ANCHOR RANKS ARE PRINTED BESIDE THE POOL. `invisible_ranks = k - deepest anchor rank` is the number
    that says how far the served leg may DEGRADE before `recall@k` moves at all. When it is 0 the ruler can see;
    when it is 5 the leg can lose five rank positions on its worst anchor and still print the same number. That
    is BUG-1333's ceiling, measured per query instead of asserted once.

    FAIL-CLOSED CHOICES: a depth below k is REFUSED (the sheet could not express a miss inside the scored
    window); a leg that raises is NOT skipped (a silently narrowed pool is the defect this exists to remove);
    a leg name nobody classified is refused by ``fuse_pool``.

    Returns:
        0 on a written sheet, 2 when the declared shape cannot answer the question.
    """
    if depth < k:
        print("  ❌ CANNOT MEASURE — pool depth " + str(depth) + " < top_k " + str(k) +
              ": a miss at rank > k is invisible to recall@k, so a sheet built at this depth cannot say "
              "whether the served leg missed anything. Raise retrieval_benchmark.pool_sheet.depth.")
        return 2
    if not legs or legs[0] != SERVED_LEG:
        print("  ❌ CANNOT MEASURE — the pool order must start with the served leg (" + SERVED_LEG +
              "); otherwise every row is labelled with a control leg. Declared: " + str(legs))
        return 2
    rows: list[dict] = []
    per_query: list[dict] = []
    for q in queries:
        query = str(q.get("query") or "")
        by_leg = {leg: _leg_results(conn, leg, query, depth) for leg in legs}
        by_id: dict[str, dict] = {}
        for leg in legs:
            for r in by_leg[leg]:
                by_id.setdefault(r["fb_id"], r)
        pooled = fuse_pool({leg: [r["fb_id"] for r in by_leg[leg]] for leg in legs}, legs)
        stats = pool_stats(pooled)
        anchors = set(q.get("expected") or [])
        anchor_ranks = sorted(rank for rank in
                              ({fb_id: i for i, fb_id in enumerate(([r["fb_id"] for r in by_leg[SERVED_LEG]]), 1)}
                               .get(a) for a in anchors) if rank)
        deepest = max(anchor_ranks) if anchor_ranks else 0
        per_query.append({
            "query": query,
            "query_type": q.get("query_type", "?"),
            "anchors": len(anchors),
            "anchor_ranks": anchor_ranks,
            "deepest_anchor_rank": deepest,
            "invisible_ranks": (k - deepest) if deepest else None,
            "candidates": stats["candidates"],
            "served_misses": stats["served_misses"],
        })
        for p in pooled:
            src = by_id.get(p["fb_id"]) or {}
            rows.append({
                "query": query,
                "query_type": q.get("query_type", "?"),
                "cand_fb_id": p["fb_id"],
                "cand_name": src.get("name"),
                "cand_definition": str(src.get("definition") or "")[:POOL_SNIPPET_CHARS].replace("\n", " "),
                "cand_status": src.get("status"),
                "cand_discipline": src.get("discipline"),
                "cand_source_diversity": src.get("source_diversity"),
                "leg": p["leg"],
                "rank": p["rank"],
                "served_rank": p["served_rank"],
                "is_owner_anchor": "yes" if p["fb_id"] in anchors else "",
            })
    fields = ["query", "query_type", "cand_fb_id", "cand_name", "cand_definition", "cand_status", "cand_discipline",
              "cand_source_diversity", "leg", "rank", "served_rank", "is_owner_anchor"]
    out_path.parent.mkdir(parents=True, exist_ok=True)
    # C6 (crash-safe write: tempfile -> fsync -> os.replace): the ONE existing home is pipeline/io_guard.py,
    # so the sheet is rendered in memory and handed to it rather than opened here. R5 review 2026-11-07
    # (gpt-oss-20b-MXFP4-Q8, verdict INSUFFICIENT) is what caught the direct `open(..., "w")`: a crash mid-write
    # would leave a half-sheet that looks like a complete one, and a candidate sheet is the artifact a HUMAN signs.
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=fields, lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
    safe_write(out_path, buf.getvalue())

    n_q = len(per_query)
    miss_rows = sum(1 for r in rows if r["served_rank"] is None)
    q_with_miss = sum(1 for p in per_query if p["served_misses"])
    failing = [p for p in per_query if p["invisible_ranks"] is not None and p["invisible_ranks"] < 0]
    headroom = [p["invisible_ranks"] for p in per_query
                if p["invisible_ranks"] is not None and p["invisible_ranks"] >= 0]
    print("\n═══ T-116 limb (2) — POOLED CANDIDATE SHEET (depth " + str(depth) + ", legs "
          + ",".join(legs) + ", k " + str(k) + ") ═══")
    print("  wrote " + str(len(rows)) + " row(s) over " + str(n_q) + " query(ies) -> " + str(out_path))
    print("  candidates the SERVED leg MISSES: " + str(miss_rows) + " row(s) across " + str(q_with_miss)
          + " of " + str(n_q) + " query(ies)")
    # D-3273: name the quantity exactly. `invisible_ranks` NEGATIVE means the query already reads BELOW 1.000 at
    # this pool width — the anchor sits beyond rank k — and that is a different fact from "how much slack".
    # The pool width is named in the line because BUG-1335 proved the same leg ranks differently at another width.
    print("  at pool width " + str(depth) + " (limit " + str(depth) + " -> pool " + str(_rerank_pool_size(depth))
          + ", BUG-1335):")
    print("    · " + str(len(failing)) + " of " + str(n_q) + " query(ies) ALREADY read below 1.000 — an anchor "
          "sits beyond rank " + str(k) + " at this width")
    if headroom:
        print("    · the other " + str(len(headroom)) + " can lose " + str(min(headroom)) + "-"
              + str(max(headroom)) + " rank position(s) on their deepest anchor before recall@" + str(k)
              + " moves at all")
    print("  per-query (served-leg anchor ranks | missed candidates):")
    for p in per_query:
        print("    [{:<18}] {:<44} anchors {} at ranks {} | missed {}".format(
            p["query_type"], str(p["query"])[:44], p["anchors"], p["anchor_ranks"],
            p["served_misses"]))
    return 0


def _emit_served_recall(queries: list[dict], agg: dict[str, dict[str, float]], k: int,
                        leg_state: str = "live", *, pool_width: int) -> None:
    """Emit the SERVED recall@k as a TRIPLE: constant-answer baseline | value | declared ceiling (T-127).

    WHY THE BASELINE IS COMPUTED HERE. D274c records the class: an accuracy compared to a number that
    is not a baseline over the SAME population (a provenance share) reads as a floor and is void. The
    constant policy for a retrieval ruler is "return the k fb_ids that appear in the most queries'
    expected sets, for every query", so it is computable from THIS golden with no model, no store and
    no run — and the pool is scored with this harness's own `_recall_at_k`, so the baseline is measured
    by exactly the arithmetic it is compared against.

    The ceiling is READ from config/measurement_baselines.yaml rather than restated here: a ceiling is
    a declaration (D-2956) and a copy of it in code would be a second home (D-2646).
    """
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
    from lib.measure import constant_answer_pool, emit_metric  # noqa: E402

    metric = _METRIC
    rail = _declared_rail_or_refuse("--emit")          # ONE home for the refusal (D-3034)
    pool_ids = constant_answer_pool([q.get("expected") or [] for q in queries], k)
    per_query = [_recall_at_k(list(q.get("expected") or []), pool_ids, k) for q in queries]
    baseline = {"kind": "constant_answer",
                "label": "the " + str(k) + " fb_ids expected by the most queries",
                "n": len(pool_ids), "population_n": len(queries),
                "rate": round(sum(per_query) / len(per_query), 6) if per_query else None,
                "pool_sha16": _sha16(pool_ids)}
    ceiling = dict(rail.get("ceiling") or {})
    # D-3273 clause 1: THE RECEIPT NAMES ITS INSTRUMENT. MEASURED 2026-11-07 (BUG-1332): the same 29-query
    # golden reads production recall 1.000 under a vector-capable interpreter and 0.408-equivalent lexical
    # behaviour under one without sqlite-vec, and nothing in the emitted row said which one produced it. The
    # interpreter and the leg state are now part of the note, so two receipts can never be silently compared
    # across two interpreters again.
    emit_metric(metric, float(agg["production"]["recall"]),
                population=str(rail.get("population")),
                denominator=len(queries), ruler=str(rail.get("ruler")),
                note="k=" + str(k) + "; pool_width=" + str(pool_width) + "; legs " + ",".join(sorted(agg))
                     + "; ceiling "
                     + str(ceiling.get("kind")) + " per " + str(ceiling.get("source"))
                     + "; vector_leg=" + leg_state + "; interpreter=" + sys.executable,
                baseline=baseline, ceiling=ceiling)
    print("\nT-127 triple emitted for " + metric + ": baseline " + str(baseline["rate"]) + " | served "
          + str(agg["production"]["recall"]) + " | ceiling " + str(ceiling.get("value"))
          + " (" + str(ceiling.get("kind")) + ")   [vector_leg=" + leg_state + "]")


def _sha16(items: list[str]) -> str:
    """sha256[:16] of the constant pool, so a later reader can tell whether the policy moved."""
    import hashlib
    return hashlib.sha256("\n".join(items).encode("utf-8")).hexdigest()[:16]


def _run_self_retrieval(conn, args, pool: int, vec_ok: bool = True, vec_why: str = "live") -> int:
    """D-2940 — the LABEL-FREE slice: query every sampled FB by its own NAME.

    Why this exists: every recall number in this harness needs an owner-signed
    golden, and goldens rot on each reprocess (BUG-710/D-2939), so for months the
    only true statement available was "no baseline exists". This slice mints NO
    label (D-2898 governs LABELS, and there are none here), so it is not
    owner-gated and it is always runnable.

    What it measures: "can the stack find an object it already holds" — index
    health and leg ordering, isolated from question-answering ability.

    What it does NOT measure (guard against slope): a FB name is a LEXICAL query,
    so FTS flatters itself here and this number must never be quoted as retrieval
    quality for abstract questions. It is a REGRESSION rail for the semantic slice.
    """
    sc: dict = required_mapping(_BENCH, "self_retrieval", where=_CFG_HOME)
    n: int = args.self_retrieval or int(required(sc, "sample", where=_CFG_HOME))
    legs: list[str] = [str(x) for x in required_sequence(sc, "legs", where=_CFG_HOME)]
    blocked = degraded_legs(legs, vec_ok)  # BUG-1332: the label-free slice is a leg measurement too
    if blocked:
        _leg_refusal(blocked, vec_why)
        return 2
    rows = sample_self_retrieval(conn, n, order=str(sc.get("order", "fb_id")))
    if not rows:
        print("  ❌ self-retrieval sample is empty (C16)")
        return 2

    agg: dict[str, dict[str, float]] = {lg: {"recall": 0.0, "mrr": 0.0} for lg in legs}
    for r in rows:
        for lg in legs:
            res = _run_method(conn, lg, r["name"], [r["fb_id"]], args.top_k, pool, True)
            agg[lg]["recall"] += res["recall"]
            agg[lg]["mrr"] += res["mrr"]
    m: int = len(rows)
    for lg in legs:
        agg[lg]["recall"] = round(agg[lg]["recall"] / m, 4)
        agg[lg]["mrr"] = round(agg[lg]["mrr"] / m, 4)

    payload = {
        "slice": "self-retrieval (label-free)", "sample": m, "k": args.top_k,
        "canonical_run": CANONICAL_RUN, "aggregate": agg,
        "caveat": "name queries are lexical; FTS is flattered. Regression rail only.",
    }
    if args.json:
        print(json.dumps(payload, indent=2))
        return 0

    print(f"\n═══ D-2940 LABEL-FREE SLICE — self-retrieval (k={args.top_k}, n={m}) ═══")
    print(f"  run={CANONICAL_RUN}  query = the FB's own NAME, correct = itself")
    print(f"{'leg':<16} {'recall@k':>10} {'MRR':>8}")
    print("-" * 36)
    for lg in legs:
        print(f"{lg:<16} {agg[lg]['recall']:>10.3f} {agg[lg]['mrr']:>8.3f}")
    print("\n  ⚠  lexical proxy: it must never be quoted as retrieval quality for")
    print("     abstract questions. It is the always-available regression rail.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Golden-set retrieval benchmark (D2511)")
    parser.add_argument("--db", type=Path, default=DB_PATH)
    parser.add_argument("--golden", type=Path, default=GOLDEN_PATH)
    parser.add_argument("-k", "--top-k", type=int, default=DEFAULT_K)
    parser.add_argument("--pool", type=int, default=DEFAULT_POOL,
                        help="candidate pool per leg; 0 (default) = DERIVE from serving.pool, "
                             "which is the SERVED path's own policy (D-2980)")
    parser.add_argument("--rerank", action="store_true", help="A/B cross-encoder rerank (S2)")
    parser.add_argument("--contextual", action="store_true", help="A/B contextual embedding (S1)")
    parser.add_argument("--hyde", action="store_true", help="A/B HyDE hypothetical-document embedding (S3)")
    parser.add_argument("--json", action="store_true", help="JSON output")
    parser.add_argument("--emit", action="store_true",
                        help="emit the SERVED recall@k as a triple (baseline|value|ceiling) into "
                             "governance/METRICS.jsonl — T-127/D-3361")
    parser.add_argument("--serving-scope", default=DEFAULT_SERVING_SCOPE,
                        choices=["canonical_run", "all_runs"],
                        help="scope a golden id must live in to be measurable (config serving.index_scope)")
    parser.add_argument("--allow-unresolvable", action="store_true",
                        help="C16 override: report metrics even when goldens are outside the serving scope (diagnostic only)")
    parser.add_argument("--self-retrieval", nargs="?", const=0, type=int, default=None,
                        help="D-2940 label-free slice: query each sampled FB by its own NAME. "
                             "Mints no gold label, so it needs no owner gate; it is a REGRESSION rail, "
                             "not a substitute for the semantic golden slice (a name query is lexical).")
    parser.add_argument("--methods", default=None,
                        help="comma-separated leg subset, e.g. 'fts' for a deliberately LEXICAL measurement "
                             "(default: the declared set production,fts,vector,hybrid)")
    parser.add_argument("--pool-sheet", type=Path, default=None,
                        help="T-116 limb (2): write the POOLED candidate sheet (union of the declared legs) to "
                             "this CSV, with each candidate's served rank (blank = the SERVED leg MISSES it) and "
                             "each query's remaining blindness. Mints no label: the owner signs.")
    parser.add_argument("--pool-depth", type=int, default=POOL_SHEET_DEPTH,
                        help="per-leg pool depth for --pool-sheet (must be >= top-k; config default "
                             "retrieval_benchmark.pool_sheet.depth)")
    parser.add_argument("--selftest", action="store_true",
                        help="known-answer controls for the LEG-MUST-BE-THE-LEG-THAT-RAN guard; no store, no "
                             "model, no network (BUG-492: a guard never seen to fire is a comment)")
    args = parser.parse_args()

    if args.selftest:
        return _selftest()

    # D-2980: the A/B legs must be built at the SERVED pool width, not a literal, or they
    # measure a different function than the one production calls.
    pool: int = args.pool if args.pool else _rerank_pool_size(args.top_k)

    queries = _load_golden(args.golden)
    if not queries:
        print("  ❌ golden query set is empty")
        return 1

    # D-3273/BUG-1332: the leg list is computed BEFORE the store is opened, because the guard below judges it.
    # One home for the list — the loop further down reads THIS variable, never a second derivation.
    methods: list[str] = (
        [m.strip() for m in str(args.methods).split(",") if m.strip()]
        if args.methods
        else list(DEFAULT_METHODS)
    )
    if args.contextual:
        methods.append("hybrid-ctx")
    if args.rerank:
        methods.append("hybrid+rerank")
        methods.append("vector+rerank")
    if args.hyde:
        methods.append("hyde")
        methods.append("hybrid+hyde")

    conn = get_conn()

    # THE LEG MUST BE THE LEG THAT RAN (BUG-1332). A recall filed under a leg that answered with FTS is a
    # verdict claiming more than its instrument measured, so it is REFUSED before a single query runs - the
    # only cost of a false refusal is a re-run under the declared interpreter, and the cost of a silent one
    # is every number in the receipt.
    vec_ok, vec_why = vec_leg_state(conn)
    print(f"  ·   vector leg: {'LIVE' if vec_ok else 'DEGRADED'} — {vec_why}   [interpreter {sys.executable}]")
    blocked = degraded_legs(methods, vec_ok)
    if blocked:
        _leg_refusal(blocked, vec_why)
        return 2

    if args.self_retrieval is not None:
        return _run_self_retrieval(conn, args, pool, vec_ok, vec_why)
    # D-2939 (label vs pointer): an owner approves a NAME, not a content hash.
    # Resolve expected_names -> ids in the serving scope so the anchor survives a
    # corpus reprocess. An unresolvable name is EXCLUDED from the denominator and
    # reported — never scored 0 (BUG-710: a 0.000 recall on a structurally
    # unreturnable anchor measures the GOLDEN SET, not retrieval).
    queries, anchor_report = resolve_golden_anchors(conn, queries, args.serving_scope)
    for _u in anchor_report["unresolved"]:
        print(f"  ⚠️  golden anchor UNRESOLVED {_u['name']!r} ({_u['why']}) <- {_u['query'][:40]}")
    for _a in anchor_report["ambiguous"]:
        print(f"  ⚠️  golden anchor AMBIGUOUS  {_a['name']!r} ({_a['n']} rows) <- {_a['query'][:40]}")
    for _m in anchor_report["multiplicity"]:
        print(f"  ⚠️  golden label {_m['name']!r} matched {_m['n']} PASS rows — ALL kept in the "
              f"expected set (BUG-970: a set-valued ruler may not go LOOSER) <- {_m['query'][:40]}")
    if anchor_report["snapshot_ignored"]:
        print(f"  ·   {len(anchor_report['snapshot_ignored'])} golden query(ies) carry a stored id "
              f"snapshot that is EVIDENCE only — the names are the ruler (BUG-969)")
    if anchor_report["excluded_queries"]:
        print(f"  ⚠️  {len(anchor_report['excluded_queries'])} golden query(ies) EXCLUDED from the "
              f"denominator (no resolvable anchor — BUG-710)")
    if not queries:
        print("  ❌ every golden query was excluded — nothing measurable (C16)")
        return 2

    # D-2936 / BUG-710: refuse to emit a recall number for unreturnable goldens.
    resolution = _resolvability(conn, queries, args.serving_scope)
    if resolution["unreturnable"]:
        print("\n  ❌ GOLDEN RESOLVABILITY FAILED (C16, BUG-710)")
        print(f"     serving scope: {resolution['serving_scope']} (canonical run = {resolution['canonical_run']})")
        print(f"     measurable goldens: {resolution['measurable']}/{resolution['total']}")
        for r in resolution["rows"]:
            if not r["measurable"]:
                where = f"run={r['run']} status={r['status']}" if r["found"] else "NOT IN STORE"
                print(f"       ✗ {r['expected']}  {where}  ({(r['name'] or '')[:40]})  <- {r['query'][:44]}")
        print("     A 0.000 recall on these ids measures the GOLDEN SET, not retrieval.")
        print("     Fix: re-anchor the goldens to the served run (scripts/reanchor_retrieval_goldens.py),")
        print("     or pass --allow-unresolvable for a diagnostic run, or --serving-scope all_runs.")
        if _REQUIRE_RESOLVABLE and not args.allow_unresolvable:
            return 2

    # T-116 limb (2): the pooled sheet runs AFTER resolvability, because its per-query blindness is computed
    # against the RESOLVED anchor ids — a sheet built on unresolvable anchors would name a miss that is really
    # an out-of-scope id (the BUG-710 inversion, one level out).
    if args.pool_sheet:
        return run_pool_sheet(conn, queries, POOL_SHEET_LEGS, args.pool_depth, args.top_k, args.pool_sheet)

    agg: dict[str, dict[str, float]] = {m: {"recall": 0.0, "mrr": 0.0, "precision": 0.0} for m in methods}
    per_query: list[dict] = []

    for q in queries:
        query: str = q["query"]
        expected: list[str] = q.get("expected", [])
        row = {"query": query, "type": q.get("query_type", "?"), "methods": {}}
        for m in methods:
            res = _run_method(conn, m, query, expected, args.top_k, pool, args.rerank)
            row["methods"][m] = res
            for metric in ("recall", "mrr", "precision"):
                agg[m][metric] += res[metric]
        per_query.append(row)

    n = len(queries)
    for m in methods:
        for metric in agg[m]:
            agg[m][metric] = round(agg[m][metric] / n, 4)

    if args.json and not args.emit:
        print(json.dumps({"aggregate": agg, "per_query": per_query}, indent=2))
        return 0

    if args.emit:
        _emit_served_recall(queries, agg, args.top_k,
                            ("live" if vec_ok else "DEGRADED:" + vec_why),
                            pool_width=pool)
    if args.json:
        print(json.dumps({"aggregate": agg, "per_query": per_query}, indent=2))
        return 0

    print("\n═══ D2511 RETRIEVAL BENCHMARK (golden queries, k=%d, pool=%d) ═══" % (args.top_k, pool))
    header = f"{'method':<16} {'recall@k':>10} {'MRR':>8} {'P@k':>8}"
    print(header)
    print("-" * len(header))
    for m in methods:
        a = agg[m]
        print(f"{m:<16} {a['recall']:>10.3f} {a['mrr']:>8.3f} {a['precision']:>8.3f}")

    # BUG-1333 (corrected): THE NUMBER PRINTS WITH ITS DECLARED CEILING, IN THE TABLE A HUMAN READS.
    # The registry row is read HERE, and a missing row is a REFUSAL, not a blank line (see the helper).
    print("\n  ·   " + _ceiling_sentence(_declared_rail_or_refuse("table")))

    print("\nper-query recall:")
    for row in per_query:
        cells = "  ".join(f"{m}={row['methods'][m]['recall']:.2f}" for m in methods)
        print(f"  [{row['type']:<18}] {row['query'][:45]:<47} {cells}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
