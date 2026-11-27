#!/usr/bin/env python3
"""pipeline/stage6_concept_gate.py — the D-3118 Phase B deterministic identity READER at commit.

WHY THIS MODULE EXISTS (BUG-1689, D-3621). `concept_key` (D-3118 Phase A) is the generation-invariant
identity key, computed at write (stage6_commit.py:871) and read by EXACTLY ONE consumer
(pipeline/evidence_accumulator.py). No reader ever asked "does this concept already exist?" before
INSERT, so an identical-input rerun RE-INSERTS 41.5% of its own principles under a NEW fb_id: the
reworded body falls through `edition_merge.classify` (which is keyed on fb_id) as `new`, and
`INSERT OR REPLACE` turns a different fb_id into a second row, not a replace. This module is the
missing reader.

WHAT IT DOES, IN ONE SENTENCE. For an incoming candidate it looks the store up by `concept_key`
(NOT fb_id); when the concept already exists under a different fb_id it returns a DISPOSITION that
never inserts a row — `concept_skip` (decode noise), `concept_hold` (weakened), or
`concept_supersede_review` (stronger / provenance-moved: an owner call under D-2933 rule V).

WHAT IT IS NOT. It never writes (holds no INSERT/UPDATE/DELETE — a control enforces this by reading
this file). The deterministic path never embeds; the name-paraphrase tier (a reworded NAME that
changes concept_key) is the SEPARATE, gated embedding-recall path `decide_embedding_recall`
(D-3118 Phase B.2, default OFF) — also read-only, and because its primitive (bge-m3 cosine) measures
semantic RELATEDNESS with a measured related-concept tail (D-3622), a recall hit routes to
`concept_supersede_review` (owner review), NEVER to a merge. It never
restates a ladder or a class: the five classes and the strength order come from `pipeline.edition_merge`
and `pipeline.serving_gate` (C21); every threshold/config loads from `pipeline_config.yaml` (C12).

WHY CONCEPT_KEY AND NOT normalize_name. The D-2951 dedup gate already groups by normalize_name + source
and merges on LEXICAL body divergence (token Jaccard + SequenceMatcher). A reworded body is a PARAPHRASE:
low lexical overlap, so the D-2951 gate reads it as `divergent` → keep-both → still re-inserted. The name
is what survives a rerun (concept_key recall 84.4% vs body 0%), so the identity reader keys on the name's
concept_key — the generation-invariant signal — and lets `edition_merge` decide strength, not word overlap.
"""
from __future__ import annotations

import ast
import json
import sqlite3
import struct
from collections.abc import Callable
from typing import Any

import numpy as np

from pipeline import edition_merge as em
from pipeline.pipeline_paths import CANONICAL_RUN
from pipeline.serving_gate import load_config as _sg_load_config

#: The recall incumbent must be a SERVED row — the serving gate's declared PASS status (config, C12),
#: never a literal re-declared here. A non-PASS (QUARANTINE) row, a duplicate tombstone, a non-canonical
#: run's row, or a different content_type must never be named as "the same concept".
_RECALL_SG_CONFIG: dict[str, Any] = _sg_load_config()
_RECALL_PASS_STATUS: str = str(_RECALL_SG_CONFIG["pass_status"])
#: The QUARANTINE status (config) — the status the vec0 selftest plants to PROVE the filter rejects a
#: non-PASS row even when it is the global nearest neighbour. The gate's read path itself only ever
#: compares against PASS; this is the value the fixture must NOT equal PASS by construction.
_RECALL_QUARANTINE_STATUS: str = str(_RECALL_SG_CONFIG["quarantine_status"])

#: The three dispositions this gate can emit. All are NON-WRITES by construction; the caller maps them
#: to a receipt status and never to `insert_fb`. Declared here (not re-derived from config) because the
#: caller branches on them — the same reason `stage6_merge_gate` declares its action vocabulary.
DISPOSITIONS: tuple[str, ...] = em.REWORDED_DISPOSITIONS


def concept_incumbent(
    conn: sqlite3.Connection,
    key: str,
    exclude_fb_id: str,
    run_id: str,
    pass_status: str = _RECALL_PASS_STATUS,
) -> dict[str, Any] | None:
    """The stored fbs row already holding `key` (concept_key) under a DIFFERENT fb_id in the SAME
    run, or None.

    The store's `concept_key` column is the D-3118 Phase A identity field; this is the reader it was
    built for and never got (D-3621 #4). BUG-1750 (a)+(b): the incumbent must be a SERVED row in the
    INCOMING row's OWN run — exactly the guard the OFF tier `_vec0_nearest` (D-3624 (a)) already
    applies. A non-PASS (QUARANTINE) row, a duplicate tombstone, or a different run's row must never
    be named "the same concept" (the module's own contract at the top of this file). Cross-run repeats
    belong to the batch-close accumulation pass (pipeline/evidence_accumulator.py, T-120), not here.
    Read-only by contract — the caller holds the connection and its row_factory. Absent concept_key (a
    pre-Phase-A row, or a NULL) simply means "no match" (D-2957: absent is not zero — never guessed).
    """
    if not key:
        return None
    cur = conn.execute(
        "SELECT * FROM fbs WHERE concept_key = ? AND fb_id != ? "
        "AND status = ? AND duplicate_of IS NULL AND pipeline_run_id = ? "
        "ORDER BY rowid LIMIT 1",
        (key, exclude_fb_id, pass_status, run_id),
    )
    row = cur.fetchone()
    if row is None:
        return None
    cols = [d[0] for d in cur.description]
    return {str(c): v for c, v in zip(cols, row, strict=True)}


def decide(
    conn: sqlite3.Connection,
    fb: dict[str, Any],
    lab_cfg: dict[str, Any] | None = None,
    provenance_cells: tuple[str, ...] = em.PROVENANCE_CELLS,
) -> tuple[str | None, str, dict[str, Any] | None]:
    """Decide what a reworded body of an ALREADY-STORED concept must do — never insert.

    Args:
        conn: the open connection (read-only by this module's contract).
        fb: the candidate row (an S5 checkpoint record), carrying a `concept_key` and a
            `pipeline_run_id` value (BUG-1750: the incumbent is scoped to this run).
        lab_cfg: the declared label ontology (loaded once by the caller when deciding many rows).
        provenance_cells: the provenance cells the caller's WRITE SET actually carries (D-3605).

    Returns:
        (disposition, detail, incumbent) where disposition is one of `DISPOSITIONS` when the concept
        already exists under a different fb_id in the SAME run as a SERVED row, or (None, "", None)
        when it does not (so the caller falls through to its ordinary merge/insert path). A
        cross-run repeat is deliberately NOT named here (BUG-1750 (b)); it belongs to the batch-close
        accumulation pass (T-120).
    """
    key = str(fb.get("concept_key") or "")
    run_id = str(fb.get("pipeline_run_id") or "")
    incumbent = concept_incumbent(conn, key, str(fb.get("fb_id") or ""), run_id)
    if incumbent is None:
        return None, "", None
    disposition, detail = em.classify_reworded(fb, incumbent, lab_cfg, provenance_cells)
    return disposition, detail, incumbent


# ── D-3118 Phase B.2 — the gated embedding-recall tier ─────────────────────────────────────────
# A reworded NAME changes concept_key (measured 15.6% of a rerun), so the deterministic reader above
# cannot see it. This tier recalls it by DEFINITION cosine (the vec_fbs definition_embedding already
# stores the bge-m3 definition vector at commit). It is default OFF (config) and HAZARDOUS by design:
# bge-m3 cosine measures semantic RELATEDNESS, not paraphrase, with a measured related-concept tail
# (D-3622). A recall hit therefore routes to `concept_supersede_review` — an owner call — NEVER to a
# merge, and the whole tier is read-only like the rest of the module.

#: Reasons this tier has already degraded by, for the once-per-run warning (C28: no log bloat).
_RECALL_WARNED: set[str] = set()

#: D-3624 (d): per-reason degradation census for the run, surfaced in `concept_gate_receipt.json` by
#: `recall_degradations()`. A key present means the tier degraded for that reason at least once this run —
#: i.e. it returned no match where a live embed+vec0 path would have ranked. NOT the same as a legit miss
#: (below threshold / no incumbent / same fb_id), which is correct behaviour and never counted here.
_RECALL_DEGRADATIONS: dict[str, int] = {}


def _warn_once(reason: str) -> None:
    """Print a recall-tier degradation warning at most once per reason (C16, C28)."""
    if reason not in _RECALL_WARNED:
        _RECALL_WARNED.add(reason)
        print(f"  ⚠️  embedding_recall degraded: {reason} (recall tier returns no match — fail-closed)")


def _note_degradation(reason: str) -> None:
    """Count one recall-tier degradation for the receipt AND warn once on stdout (C16, C28).

    The once-per-run print alone is invisible to a quiet batch that only reads the checkpoint receipt;
    the census is what makes a vec0-down or embed-fault run auditable from the artifact (D-3624 (d)).
    """
    _RECALL_DEGRADATIONS[reason] = _RECALL_DEGRADATIONS.get(reason, 0) + 1
    _warn_once(reason)


def recall_degradations() -> dict[str, int]:
    """D-3624 (d): the recall tier's per-reason degradation census for this run (read-only copy).

    Exposed so the stage6 commit receipt can write it verbatim; the tier keeps its own state private
    and never mutates it outside `_note_degradation`.
    """
    return dict(_RECALL_DEGRADATIONS)


def _cosine_from_vec0_distance(distance: float) -> float:
    """Convert a vec0 `distance` (Euclidean L2) over unit-normalised vectors to cosine: 1 − d²/2.

    The identity holds exactly because `insert_embedding` stores L2-normalised 512d vectors and vec0's
    default metric is L2. Verified 2026-11-22 against the live store: a numpy pairwise cosine equals
    1 − L2²/2 to float precision. Read-only: no store access, pure arithmetic.
    """
    return 1.0 - (distance * distance) / 2.0


def _vec0_nearest(
    conn: sqlite3.Connection,
    query_blob: bytes,
    *,
    content_type: str = "",
    canonical_run: str = CANONICAL_RUN,
    pass_status: str = _RECALL_PASS_STATUS,
) -> tuple[int | None, float | None]:
    """The rowid and vec0 distance of the nearest DEFINITION vector that is a legitimate recall
    incumbent, or (None, None).

    D-3624 (a): the raw ``k = 1`` KNN names the single nearest vector regardless of whether its row is
    quarantined, a duplicate tombstone, a non-canonical run's row, or a different content_type. The
    ``rowid IN (…)`` restriction is the pre-filter that keeps this tier from ever naming such a row:
    sqlite-vec 0.1.9 applies the rowid restriction BEFORE ranking (proved in the selftest against a
    live vec0 table), so ``k = 1`` returns the nearest VALID row, not the nearest row then filtered.
    When no valid row exists the query returns no row — ``(None, None)``, a fail-closed miss.
    """
    row = conn.execute(
        "SELECT rowid, distance FROM vec_fbs "
        "WHERE definition_embedding MATCH ? AND k = 1 "
        "AND rowid IN (SELECT rowid FROM fbs WHERE pipeline_run_id = ? AND status = ? "
        "AND duplicate_of IS NULL AND (? = '' OR content_type = ?))",
        (query_blob, canonical_run, pass_status, content_type, content_type),
    ).fetchone()
    if row is None:
        return None, None
    return int(row[0]), float(row[1])


def _fbs_row_by_rowid(conn: sqlite3.Connection, rowid: int) -> dict[str, Any] | None:
    """The stored fbs row at `rowid` as a dict, or None (read-only)."""
    cur = conn.execute("SELECT * FROM fbs WHERE rowid = ?", (int(rowid),))
    row = cur.fetchone()
    if row is None:
        return None
    cols = [d[0] for d in cur.description]
    return {str(c): v for c, v in zip(cols, row, strict=True)}


def decide_embedding_recall(
    conn: sqlite3.Connection,
    fb: dict[str, Any],
    threshold: float,
    *,
    embed_fn: Any = None,
    nearest_fn: Any = None,
) -> tuple[str | None, str, dict[str, Any] | None]:
    """D-3118 Phase B.2: recall a reworded NAME by DEFINITION cosine, review-only, never merge.

    Runs only when the deterministic `decide` returned (None, "", None) — i.e. no concept_key
    incumbent — and the tier is enabled. Embeds the incoming definition, asks vec_fbs for the single
    nearest stored definition vector, and when the cosine reaches `threshold` returns
    `concept_supersede_review` with the incumbent named for the receipt. NEVER a write, NEVER a merge.

    Args:
        conn: open connection (read-only by contract).
        fb: the candidate row, carrying a `definition`.
        threshold: the calibrated cosine cut (config S6_EMBEDDING_RECALL_THRESHOLD, D-3622).
        embed_fn: injectable embedder for tests; defaults to pipeline.embeddings.embed_texts_bge_m3.
        nearest_fn: injectable vec0 KNN for tests; defaults to `_vec0_nearest`. Its contract is
            `_vec0_nearest`'s signature — it must accept the keyword-only `content_type` (the incoming
            row's own content_type) so the recall is scoped to same-type matches (D-3624 (a)).

    Returns:
        (concept_supersede_review, detail, incumbent) on a recall hit, else (None, "", None) —
        fail-closed: an embedding or vec0 fault recalls nothing rather than risking a false merge.
    """
    definition = str(fb.get("definition") or "").strip()
    if not definition:
        return None, "", None
    # D-3624 (a): the recall is scoped to the incoming row's OWN content_type, so a reworded
    # principle only ever recalls a stored principle (never a process_template that happens to share
    # definition wording). An absent content_type passes '' — `_vec0_nearest` reads that as "any
    # type", the same no-scoping the deterministic reader applies (concept_key is name-only).
    content_type = str(fb.get("content_type") or "")
    if embed_fn is None:
        from pipeline.embeddings import embed_texts_bge_m3
        embed_fn = embed_texts_bge_m3
    try:
        vec = embed_fn([definition])
        q = np.asarray(vec[0], dtype=np.float32)
    except Exception as exc:
        _note_degradation(f"embed failed: {exc}")
        return None, "", None
    norm = float(np.linalg.norm(q))
    if norm == 0.0:
        _note_degradation("zero-norm embedding")
        return None, "", None
    q = q / norm
    try:
        query_blob = struct.pack(f"{q.size}f", *q)
    except Exception as exc:
        _note_degradation(f"pack failed: {exc}")
        return None, "", None
    # D-3624 (c): the packed vector IS the definition_embedding the commit writer will store for this
    # row, so stash it on the candidate to avoid a second embed at `insert_embedding` (double-embed
    # cost). The stash is a private key — `insert_fb` reads explicit columns only, never `**fb`, so it
    # can neither leak into the fbs row nor collide with a real column. Reusing the EXACT vector the
    # recall compared against also guarantees the stored vector is the one that was ranked (consistency).
    fb["_definition_embedding_blob"] = query_blob
    if nearest_fn is None:
        nearest_fn = _vec0_nearest
    try:
        rowid, distance = nearest_fn(conn, query_blob, content_type=content_type)
    except Exception as exc:
        _note_degradation(f"vec0 KNN failed: {exc}")
        return None, "", None
    if rowid is None or distance is None:
        return None, "", None
    cosine = _cosine_from_vec0_distance(float(distance))
    if cosine < threshold:
        return None, "", None
    incumbent = _fbs_row_by_rowid(conn, rowid)
    if incumbent is None:
        return None, "", None
    # The SAME fb_id is not a reword: an identical-input rerun lands on the row the fb_id-keyed
    # merge gate already owns, so the recall tier must not double-decide it (D-3621 #4's guard).
    if str(incumbent.get("fb_id") or "") == str(fb.get("fb_id") or ""):
        return None, "", None
    detail = f"embedding_recall definition cosine {cosine:.4f} >= {threshold} (rowid {rowid})"
    return em.CONCEPT_SUPERSEDE_REVIEW, detail, incumbent


def _row(**over: Any) -> dict[str, Any]:
    """A minimal S5-shaped record for the controls, with every axis `classify` reads.

    The evidence cells are LISTS (the shape a checkpoint record carries after `json.loads`), not JSON
    text — the same reason `stage6_merge_gate._row` keeps them lists, so a stringified id list cannot
    silently collapse the derived composite.
    """
    base: dict[str, Any] = {
        "fb_id": "incoming-1",
        "concept_key": "KEY1",
        "name": "control claim",
        "epistemic_status": "source-supported",
        "isor": {"rating": "weak", "score": 0.083, "author_score": 0.0, "domain_score": 0.0,
                 "count_score": 0.333, "n_sources": 1, "n_authors": 1, "n_domains": 1},
        "verification_results": [{"check_name": "factual", "passed": True, "score": 0.9}],
        "source_ids": ["a"],
        "source_books": ["Book A (Author One) (source).md"],
        "domains": ["systems"],
        "pipeline_run_id": "run-a",
        "status": _RECALL_PASS_STATUS,
        "duplicate_of": None,
    }
    base.update(over)
    return base


def _vec0_selftest(check: Callable[[str, object, object], None]) -> int:
    """D-3624 (a): live-vec0 controls — the rowid-IN pre-filter is PROVEN against a real vec0 table.

    These are the only controls that need the sqlite-vec extension, so they run on their OWN in-memory
    connection and are SKIPPED (never failed) when the extension cannot load (C23: degrade, not a false
    fail). Each control plants a row that is the GLOBAL nearest neighbour but is NOT a legitimate recall
    incumbent (quarantined / non-canonical run / duplicate tombstone / wrong content_type), plus a second
    row that IS, then proves `_vec0_nearest` returns the legitimate row — while the unfiltered ``k = 1``
    returns the illegitimate one (the exact hazard D-3624 (a) closes).

    `check` is the selftest's ``check(label, got, want)`` closure. Returns the number of controls run
    (0 when the extension is unavailable and the controls were skipped).
    """
    from pipeline.pipeline_paths import S15_EMBED_DIM
    from pipeline.sqlite_vec_loader import load_sqlite_vec

    dim = int(S15_EMBED_DIM)

    probe = sqlite3.connect(":memory:")
    vload = load_sqlite_vec(probe)
    probe.close()
    if not vload.loaded:
        print(f"     (skipping live-vec0 controls: {vload.error})")
        return 0

    def _new_conn() -> sqlite3.Connection:
        c = sqlite3.connect(":memory:")
        load_sqlite_vec(c)
        c.execute(f"CREATE VIRTUAL TABLE vec_fbs USING vec0(definition_embedding float[{dim}])")
        c.execute(
            "CREATE TABLE fbs (fb_id TEXT PRIMARY KEY, status TEXT, content_type TEXT, "
            "pipeline_run_id TEXT, duplicate_of TEXT)"
        )
        return c

    def _uv(theta: float) -> np.ndarray:
        """A unit vector at angle `theta` in the (e0, e1) plane — distance from e0 ~ theta."""
        v = np.zeros(dim, dtype=np.float32)
        v[0] = np.float32(np.cos(theta))
        v[1] = np.float32(np.sin(theta))
        return v

    def _pack(v: np.ndarray) -> bytes:
        return struct.pack(f"{v.size}f", *v)

    def _plant(
        conn: sqlite3.Connection, rows: list[tuple[str, str, str, str, str | None, float]]
    ) -> dict[str, int]:
        """Insert fbs rows then their vec_fbs vectors (rowid-aligned, as stage6_commit does).

        Returns {fb_id: rowid}. rowid order = insert order, so the FIRST row is rowid 1.
        """
        ids: dict[str, int] = {}
        for fb_id, status, ctype, run, dup, theta in rows:
            cur = conn.execute(
                "INSERT INTO fbs (fb_id, status, content_type, pipeline_run_id, duplicate_of) "
                "VALUES (?,?,?,?,?)",
                (fb_id, status, ctype, run, dup),
            )
            rid = int(cur.lastrowid)
            conn.execute(
                "INSERT INTO vec_fbs (rowid, definition_embedding) VALUES (?, ?)",
                (rid, _pack(_uv(theta))),
            )
            ids[fb_id] = rid
        return ids

    q = _pack(_uv(0.0))
    ran = 0

    def chk(label: str, got: object, want: object) -> None:
        nonlocal ran
        check(label, got, want)
        ran += 1

    # (V1) THE HAZARD, proven live: the unfiltered k=1 names the GLOBAL nearest — here the
    #      QUARANTINED row planted closer to the query than the valid row.
    conn = _new_conn()
    ids = _plant(conn, [
        ("quarantined", _RECALL_QUARANTINE_STATUS, "principle", CANONICAL_RUN, None, 0.05),
        ("valid", _RECALL_PASS_STATUS, "principle", CANONICAL_RUN, None, 0.10),
    ])
    raw = conn.execute(
        "SELECT rowid, distance FROM vec_fbs WHERE definition_embedding MATCH ? AND k = 1", (q,)
    ).fetchone()
    chk("vec0: raw k=1 names the global-nearest (the hazard D-3624(a) closes)",
        int(raw[0]), ids["quarantined"])

    # (V2) filtered k=1 returns the nearest VALID row, skipping the nearer quarantined row.
    rowid, _dist = _vec0_nearest(conn, q, content_type="principle")
    chk("vec0: a QUARANTINED global-nearest is rejected — nearest VALID row wins",
        rowid, ids["valid"])

    # (V3) a NON-CANONICAL run's row, however near, is never named.
    conn = _new_conn()
    ids = _plant(conn, [
        ("noncanonical", _RECALL_PASS_STATUS, "principle", "other-run", None, 0.05),
        ("valid", _RECALL_PASS_STATUS, "principle", CANONICAL_RUN, None, 0.10),
    ])
    rowid, _dist = _vec0_nearest(conn, q, content_type="principle")
    chk("vec0: a NON-CANONICAL run's nearest row is rejected", rowid, ids["valid"])

    # (V4) a DUPLICATE tombstone, however near, is never named.
    conn = _new_conn()
    ids = _plant(conn, [
        ("duplicate", _RECALL_PASS_STATUS, "principle", CANONICAL_RUN, "canonical-fb", 0.05),
        ("valid", _RECALL_PASS_STATUS, "principle", CANONICAL_RUN, None, 0.10),
    ])
    rowid, _dist = _vec0_nearest(conn, q, content_type="principle")
    chk("vec0: a DUPLICATE-tombstone nearest row is rejected", rowid, ids["valid"])

    # (V5) a WRONG content_type row, however near, is never named (the content_type filter).
    conn = _new_conn()
    ids = _plant(conn, [
        ("wrong-ct", _RECALL_PASS_STATUS, "process_template", CANONICAL_RUN, None, 0.05),
        ("valid", _RECALL_PASS_STATUS, "principle", CANONICAL_RUN, None, 0.10),
    ])
    rowid, _dist = _vec0_nearest(conn, q, content_type="principle")
    chk("vec0: a WRONG content_type nearest row is rejected", rowid, ids["valid"])

    # (V6) content_type='' is the wildcard the deterministic reader's no-scoping mirrors: ANY served
    #      type may be named, so the NEAREST valid row wins regardless of its content_type.
    conn = _new_conn()
    ids = _plant(conn, [
        ("template", _RECALL_PASS_STATUS, "process_template", CANONICAL_RUN, None, 0.05),
        ("principle", _RECALL_PASS_STATUS, "principle", CANONICAL_RUN, None, 0.10),
    ])
    rowid, _dist = _vec0_nearest(conn, q, content_type="")
    chk("vec0: content_type='' names the nearest valid row of ANY type", rowid, ids["template"])

    # (V7) no valid row at all → (None, None), a fail-closed miss (never an invented incumbent).
    conn = _new_conn()
    _plant(conn, [
        ("quarantined", _RECALL_QUARANTINE_STATUS, "principle", CANONICAL_RUN, None, 0.05),
    ])
    got = _vec0_nearest(conn, q, content_type="principle")
    chk("vec0: no valid row → (None, None) fail-closed", got, (None, None))

    return ran


def selftest() -> int:
    """Known-answer controls for the concept_key identity reader (D-3118 Phase B deterministic half).

    Each control is the case that must produce the disposition AND its pair that must differ: the same
    concept under a DIFFERENT fb_id is skip / hold / supersede_review (never an insert), an absent
    concept is None (so the fb_id-keyed merge gate owns it), the module is proven to never write, and
    (BUG-1750) the incumbent is scoped to a same-run served row — a QUARANTINED or different-run row is
    never named.

    Returns:
        0 when every control held, 1 when any failed (fail-closed, never an approval).
    """
    failures: list[str] = []

    def check(label: str, got: object, want: object) -> None:
        if got != want:
            failures.append(f"{label}: got {got!r}, want {want!r}")

    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE fbs (fb_id TEXT PRIMARY KEY, concept_key TEXT, name TEXT, "
                 "epistemic_status TEXT, isor TEXT, verification_results TEXT, source_ids TEXT, "
                 "source_books TEXT, domains TEXT, status TEXT, duplicate_of TEXT, pipeline_run_id TEXT)")

    def _db_row(rec: dict[str, Any]) -> tuple[Any, ...]:
        return (rec["fb_id"], rec["concept_key"], rec["name"], rec["epistemic_status"],
                json.dumps(rec["isor"]), json.dumps(rec["verification_results"]),
                json.dumps(rec["source_ids"]), json.dumps(rec["source_books"]), json.dumps(rec["domains"]),
                rec["status"], rec["duplicate_of"], rec["pipeline_run_id"])

    # The store already holds KEY1 under fb_id "stored-1" — the incumbent the incoming rows reword.
    incumbent = _row(fb_id="stored-1", concept_key="KEY1")
    conn.execute("INSERT INTO fbs VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", _db_row(incumbent))

    # (1) ABSENT concept — no stored row under this key: the reader returns None and the fb_id-keyed
    #     merge gate owns the decision (the reader must never invent a match).
    d = decide(conn, _row(concept_key="KEY-ABSENT"), None, em.PROVENANCE_CELLS)
    check("(1) an absent concept is None (merge gate owns it)", d, (None, "", None))

    # (2) SAME fb_id is not a reword — the reader must not double-decide what the fb_id-keyed merge
    #     gate already owns. concept_key matches, but fb_id == exclude, so no incumbent is returned.
    d = decide(conn, _row(fb_id="stored-1", concept_key="KEY1"), None, em.PROVENANCE_CELLS)
    check("(2) the SAME fb_id is not a reword (fb_id-keyed merge owns it)", d, (None, "", None))

    # (3) UNCHANGED reworded body -> concept_skip (decode noise; the incumbent already says this).
    d = decide(conn, _row(concept_key="KEY1"), None, em.PROVENANCE_CELLS)
    check("(3) an unchanged reworded body is SKIPPED", (d[0], d[2]["fb_id"]), ("concept_skip", "stored-1"))

    # (4) WEAKENED reworded body -> concept_hold (a weaker label must never replace the incumbent).
    d = decide(conn, _row(concept_key="KEY1", epistemic_status="speculative"), None, em.PROVENANCE_CELLS)
    check("(4) a weakened reworded body is HELD", (d[0], d[2]["fb_id"]), ("concept_hold", "stored-1"))

    # (5) STRENGTHENED reworded body -> concept_supersede_review (the rerun knows MORE: an owner call).
    d = decide(conn, _row(concept_key="KEY1", epistemic_status="corroborated"), None, em.PROVENANCE_CELLS)
    check("(5) a strengthened reworded body is SUPERSEDE_REVIEW", (d[0], d[2]["fb_id"]),
          ("concept_supersede_review", "stored-1"))

    # (6) PROVENANCE_CHANGED reworded body -> concept_supersede_review (a witness move on a reword is an
    #     owner call, because provenance cannot be rewritten at commit).
    d = decide(conn, _row(concept_key="KEY1", source_ids=["x", "y"]), None, em.PROVENANCE_CELLS)
    check("(6) a re-witnessed reworded body is SUPERSEDE_REVIEW", (d[0], d[2]["fb_id"]),
          ("concept_supersede_review", "stored-1"))

    # (7) WEAKENED outranks PROVENANCE_CHANGED — a reword that is both weaker and re-witnessed is HELD.
    d = decide(conn, _row(concept_key="KEY1", epistemic_status="speculative", source_ids=["x", "y"]),
               None, em.PROVENANCE_CELLS)
    check("(7) a weaker AND re-witnessed reword is HELD (weakness asked first)", (d[0], d[2]["fb_id"]),
          ("concept_hold", "stored-1"))

    # (8) AN EMPTY concept_key means "no match" — absent is not zero (D-2957), never guessed.
    d = decide(conn, _row(concept_key=""), None, em.PROVENANCE_CELLS)
    check("(8) an empty concept_key is no match", d, (None, "", None))

    # (9) THIS MODULE CANNOT WRITE, asserted structurally (AST) and then PROVEN at runtime. Every literal
    #     handed to `.execute*` outside the control block must START with SELECT (the same control the
    #     merge gate enforces on itself).
    statements: list[str] = []
    module_tree = ast.parse(open(__file__, encoding="utf-8").read())
    for node in module_tree.body:
        if isinstance(node, ast.FunctionDef) and node.name in ("selftest", "_vec0_selftest"):
            continue  # each fixture writes to a store IT created; the gate is what is under test
        for call in ast.walk(node):
            if isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute) \
                    and call.func.attr in ("execute", "executemany", "executescript"):
                for arg in call.args[:1]:
                    if isinstance(arg, ast.Constant) and isinstance(arg.value, str) and arg.value.strip():
                        head = arg.value.strip().split()[0].upper()
                        if head not in ("SELECT", "PRAGMA"):
                            statements.append(arg.value.strip()[:40])
    check("(9) every statement the reader issues is a READ", statements, [])

    # (10) RUNTIME proof: after every disposition was decided, the incumbent row is byte-for-byte the row
    #      that was inserted. A structural control can be satisfied by a function that never runs; this
    #      one cannot.
    after = conn.execute("SELECT * FROM fbs").fetchall()
    check("(10) nothing the reader decided changed the control store", (len(after), after[0]),
          (1, _db_row(incumbent)))

    # ── BUG-1750 (a)+(b): the deterministic incumbent is scoped to a SAME-RUN SERVED row ──
    # A QUARANTINED row (already rejected by the serving gate) and a different run's row must never be
    # named "the same concept" — the fix that stops a tombstone vetoing fresh evidence and a retired
    # run refusing a new one. Cross-run repeats move to the batch-close accumulation pass (T-120).

    # (19) a QUARANTINED incumbent is NOT named — a rejected row must not veto fresh evidence.
    conn.execute("INSERT INTO fbs VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                 _db_row(_row(fb_id="quar-1", concept_key="KEY-Q",
                              status=_RECALL_QUARANTINE_STATUS, pipeline_run_id="run-a")))
    d = decide(conn, _row(concept_key="KEY-Q", pipeline_run_id="run-a"), None, em.PROVENANCE_CELLS)
    check("(19) a QUARANTINED incumbent is NOT named (BUG-1750 (a))", d, (None, "", None))

    # (20) a different-run PASS incumbent is NOT named — cross-run repeats belong to T-120.
    conn.execute("INSERT INTO fbs VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                 _db_row(_row(fb_id="other-1", concept_key="KEY-R", pipeline_run_id="run-b")))
    d = decide(conn, _row(concept_key="KEY-R", pipeline_run_id="run-a"), None, em.PROVENANCE_CELLS)
    check("(20) a different-run PASS incumbent is NOT named (BUG-1750 (b))", d, (None, "", None))

    # (21) a same-run PASS incumbent IS named — BUG-1689's rerun protection stays whole.
    d = decide(conn, _row(concept_key="KEY1", pipeline_run_id="run-a"), None, em.PROVENANCE_CELLS)
    check("(21) a same-run PASS incumbent IS named (BUG-1689 stays green)",
          (d[0], d[2]["fb_id"]), ("concept_skip", "stored-1"))

    # ── D-3118 Phase B.2 — the gated embedding-recall tier (read-only, review-only, fail-closed) ──
    def _fake_embed_unit(texts: list[str]) -> np.ndarray:
        """A 512d unit vector; its value is irrelevant because nearest_fn is faked in these controls."""
        v = np.zeros(512, dtype=np.float32)
        v[0] = 1.0
        return np.stack([v] * len(texts))

    def _fake_embed_raise(texts: list[str]) -> np.ndarray:
        raise RuntimeError("embed endpoint down")

    def _nearest_hit(conn: sqlite3.Connection, query_blob: bytes, **kwargs: Any) -> tuple[int, float]:
        return 1, 0.1  # cos = 1 - 0.01/2 = 0.995 >= threshold

    def _nearest_miss(conn: sqlite3.Connection, query_blob: bytes, **kwargs: Any) -> tuple[int, float]:
        return 1, 1.0  # cos = 0.5 < threshold

    # (11) the vec0 distance→cosine identity is exact for unit-normalised vectors.
    check("(11) vec0 distance→cosine (unit-norm identity)",
          (round(_cosine_from_vec0_distance(0.0), 6),
           round(_cosine_from_vec0_distance(1.0), 6),
           round(_cosine_from_vec0_distance(2.0 ** 0.5), 6)),
          (1.0, 0.5, 0.0))

    # (12) an EMPTY definition recalls nothing — the tier never embeds an empty string.
    d = decide_embedding_recall(conn, _row(definition=""), 0.85)
    check("(12) an empty definition is no embedding-recall match", d, (None, "", None))

    # (13) an embedding FAULT is fail-closed — no recall, never a false merge.
    d = decide_embedding_recall(conn, _row(definition="some definition"), 0.85,
                                embed_fn=_fake_embed_raise)
    check("(13) an embedding fault recalls nothing (fail-closed)", d, (None, "", None))

    # (14) a below-threshold neighbour is NOT the same concept — the tier stays silent.
    d = decide_embedding_recall(conn, _row(definition="some definition"), 0.85,
                                embed_fn=_fake_embed_unit, nearest_fn=_nearest_miss)
    check("(14) a below-threshold neighbour recalls nothing", d, (None, "", None))

    # (15) an at/above-threshold neighbour is a NAME-PARAPHRASE reword — route to owner review
    #      (concept_supersede_review), NEVER a merge; the incumbent is named for the receipt.
    d = decide_embedding_recall(conn, _row(definition="some definition"), 0.85,
                                embed_fn=_fake_embed_unit, nearest_fn=_nearest_hit)
    check("(15) an above-threshold neighbour routes to SUPERSEDE_REVIEW (never a merge)",
          (d[0], d[2]["fb_id"], d[1].startswith("embedding_recall")),
          (em.CONCEPT_SUPERSEDE_REVIEW, "stored-1", True))

    # (16) a recall hit on the SAME fb_id is not a reword — the fb_id-keyed merge gate owns it.
    d = decide_embedding_recall(conn, _row(fb_id="stored-1", definition="some definition"), 0.85,
                                embed_fn=_fake_embed_unit, nearest_fn=_nearest_hit)
    check("(16) a same-fb_id recall hit is owned by the merge gate (not double-decided)",
          d, (None, "", None))

    # (17) a degradation is CENSUSED for the receipt, not only printed once (D-3624 (d)): the embed
    #      fault in (13) must appear in `recall_degradations()` with a count >= 1.
    degradations = recall_degradations()
    check("(17) a recall degradation is censused for the receipt (D-3624 (d))",
          degradations.get("embed failed: embed endpoint down", 0) >= 1, True)

    # (18) the incoming row's content_type is FORWARDED to the nearest_fn (D-3624 (a) scoping): a
    #      principle candidate must query for 'principle', never '' or a hardcoded literal.
    forwarded: dict[str, str] = {}

    def _nearest_capture(conn: sqlite3.Connection, query_blob: bytes, **kwargs: Any) -> tuple[int, float]:
        forwarded["content_type"] = str(kwargs.get("content_type", "<missing>"))
        return 1, 0.1

    decide_embedding_recall(conn, _row(definition="some definition", content_type="principle"), 0.85,
                            embed_fn=_fake_embed_unit, nearest_fn=_nearest_capture)
    check("(18) content_type is forwarded to nearest_fn (D-3624 (a) scoping)",
          forwarded.get("content_type"), "principle")

    # ── D-3624 (a) live-vec0 controls (skipped, never failed, when sqlite-vec is unavailable) ──
    vec0_checks = _vec0_selftest(check)

    checks = 21 + vec0_checks
    print(f"stage6 concept gate (D-3118 Phase B deterministic + B.2 embedding recall / BUG-1689 / BUG-1750) selftest: {checks} controls")
    if failures:
        for f in failures:
            print(f"   ❌ {f}")
        print(f"   {len(failures)} FAILED - the reader is NOT trustworthy (fail-closed)")
        return 1
    print("   ✅ all controls held - absent/same-fb_id are None, unchanged->skip, weakened->hold, "
          "strengthened/provenance->supersede_review, weakness outranks provenance, the reader never "
          "writes, the deterministic incumbent is scoped to a same-run served row (BUG-1750), the gated "
          "recall tier recalls only at/above threshold as owner review (never merge), degradations are "
          "censused for the receipt, and the vec0 rowid-IN pre-filter names only a legitimate served "
          "incumbent")
    return 0


if __name__ == "__main__":
    raise SystemExit(selftest())
