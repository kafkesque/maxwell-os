#!/usr/bin/env python3
"""bug1352_graph_metadata_measure.py — is D2205 P1's METADATA value a measured fact or a claim?

WHY THIS EXISTS (BUG-1352 limb 2, D-3391). The owner took option (a): graph expansion's served value
is METADATA, not rows. That leaves a claim standing with no reader — "the metadata is valuable" — and
this tree does not accept a claim without an instrument (D-3273). So the metadata is counted: for
every one of the owner-signed 29 ruler queries, the served graph-aware answer is driven and every row
is asked whether it carries ANY adjacency at all (related / contradicts / prerequisites).

WHAT IT MEASURES, and what it refuses to measure
  rows_with_metadata   rows in a 10-row answer carrying >= 1 edge
  edges_published      edges a caller could follow out of that answer (counting each named id once)
  contradiction_rows   rows carrying a `contradicts` edge — the one relation with no other route to the
                       caller (a textual answer cannot contradict itself; only the graph says so)
  anchor_carries       whether the OWNER-SIGNED anchor row is among them and carries an edge
It does NOT measure whether the metadata is CORRECT or useful — that needs a judgement no instrument
here has, and saying so is the point of the receipt (`limits`).

INSTRUMENT (D-3273 clause 1: a verdict names its instrument). The ledger records the interpreter, the
leg that actually ran, and the store's canonical run, because BUG-1332 measured what happens when a
leg executes the lexical path while printing a vector label.

COST: 29 local vector searches + rerank over the declared 100-wide pool. Zero model generation calls.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT: Path = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from pipeline.pipeline_paths import CANONICAL_RUN, RERANK_POOL_WIDTH  # noqa: E402
from pipeline.retrieval_benchmark import GOLDEN_PATH, _load_golden  # noqa: E402
from pipeline.retrieve import get_conn, graph_aware_search  # noqa: E402

LIMIT: int = 10
RECEIPT: Path = ROOT / "governance" / "evidence" / "bug1352_graph_metadata_measure.json"


def _edges(row: dict) -> int:
    """How many DISTINCT ids this row's published neighbourhood names."""
    graph: dict = row.get("_graph") or {}
    ids: set[str] = set()
    for rel in graph.get("related") or []:
        ids.add(str(rel.get("fb_id") if isinstance(rel, dict) else rel))
    for key in ("contradicts", "prerequisites"):
        ids.update(str(x) for x in (graph.get(key) or []))
    ids.discard("")
    return len(ids)


def _inventory(conn) -> dict:
    """WHAT THE STORE HOLDS, by edge class — the denominator without which the reading above is unreadable.

    MEASURED 2026-11-08: of the three adjacency columns `graph_expand` traverses, TWO carry a value on
    ZERO of 7,649 canonical rows (`contradicts_fbs`, `prerequisite_fbs`), and every one of the 131,163
    `related_fbs` edges is one of the four declared SYMMETRIC types — i.e. co-location and nearness.
    So the served neighbourhood says "another object sits near this one"; it never says "this object
    CONTRADICTS / depends on that one". A receipt that counted met data without this line would be
    reporting a graph where the store holds a similarity mesh (D-3273).
    """
    from pipeline.pipeline_paths import SYMMETRIC_RELATIONSHIP_TYPES  # noqa: PLC0415

    n_rows: int = conn.execute("SELECT COUNT(*) FROM fbs WHERE pipeline_run_id = ?",
                               (CANONICAL_RUN,)).fetchone()[0]
    carried: dict[str, int] = {}
    for col in ("related_fbs", "contradicts_fbs", "prerequisite_fbs"):
        carried[col] = conn.execute(
            f"SELECT COUNT(*) FROM fbs WHERE pipeline_run_id = ? AND {col} IS NOT NULL "
            f"AND {col} NOT IN ('', '[]', 'null')", (CANONICAL_RUN,)).fetchone()[0]
    types: dict[str, int] = {}
    edges: int = 0
    for (raw,) in conn.execute(
            "SELECT related_fbs FROM fbs WHERE pipeline_run_id = ? AND related_fbs IS NOT NULL "
            "AND related_fbs NOT IN ('', '[]', 'null')", (CANONICAL_RUN,)):
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            continue
        for entry in parsed if isinstance(parsed, list) else []:
            if not isinstance(entry, dict):
                continue
            edges += 1
            rels = entry.get("relationships") or []
            for rel in (rels if isinstance(rels, (list, tuple)) else [rels]):
                types[str(rel)] = types.get(str(rel), 0) + 1
    return {
        "canonical_rows": n_rows,
        "rows_carrying": carried,
        "related_edges": edges,
        "relationship_types": dict(sorted(types.items(), key=lambda kv: -kv[1])),
        "declared_symmetric_types": list(SYMMETRIC_RELATIONSHIP_TYPES),
        "edge_classes_EMPTY": [c for c, n in carried.items() if n == 0],
    }


def _leg() -> str:
    """The leg a serve actually executes — measured, never assumed (BUG-1332)."""
    try:
        import sqlite_vec  # noqa: F401
    except ModuleNotFoundError:
        return "vec-loader ABSENT: search_vector degrades to the lexical leg (BUG-1332)"
    return "vec-loader present"


def main() -> int:
    """Drive the served graph-aware path over the ruler and count the metadata it actually publishes."""
    queries: list[dict] = _load_golden(GOLDEN_PATH)
    if not queries:
        print("REFUSED: the ruler could not be read — a metadata reading over no queries is a zero, not a fact")
        return 2
    conn = get_conn()
    rows: list[dict] = []
    for q in queries:
        answer: list[dict] = graph_aware_search(conn, str(q["query"]), limit=LIMIT)
        anchors: set[str] = {str(a) for a in (q.get("expected") or [])}
        per_row: list[dict] = [
            {"fb_id": str(r.get("fb_id") or ""), "is_seed": bool(r.get("_is_seed")),
             "edges": _edges(r),
             "contradicts": len((r.get("_graph") or {}).get("contradicts") or []),
             "prerequisites": len((r.get("_graph") or {}).get("prerequisites") or [])}
            for r in answer
        ]
        rows.append({
            "query": str(q["query"])[:90],
            "rows": len(per_row),
            "seeds": sum(1 for r in per_row if r["is_seed"]),
            "expanded": sum(1 for r in per_row if not r["is_seed"]),
            "rows_with_metadata": sum(1 for r in per_row if r["edges"]),
            "edges_published": sum(r["edges"] for r in per_row),
            "contradiction_rows": sum(1 for r in per_row if r["contradicts"]),
            "anchor_present": any(r["fb_id"] in anchors for r in per_row),
            "anchor_carries": any(r["fb_id"] in anchors and r["edges"] for r in per_row),
            "per_row": per_row,
        })

    total_rows: int = sum(r["rows"] for r in rows)
    with_meta: int = sum(r["rows_with_metadata"] for r in rows)
    receipt: dict = {
        "bug": "BUG-1352",
        "decision": "D-3391",
        "what": "D2205 P1 served value = METADATA: how much metadata a served answer actually carries",
        "instrument": {
            "interpreter": sys.executable,
            "leg": _leg(),
            "canonical_run": CANONICAL_RUN,
            "pool_width": RERANK_POOL_WIDTH,
            "limit": LIMIT,
            "path": "pipeline.retrieve.graph_aware_search (the door's default: graph_aware=true)",
            "ruler": str(GOLDEN_PATH.relative_to(ROOT)),
            "queries": len(rows),
            "commit": subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT,
                                     capture_output=True, text=True).stdout.strip(),
        },
        "reading": {
            "answers": len(rows),
            "answers_with_any_metadata": sum(1 for r in rows if r["rows_with_metadata"]),
            "rows": total_rows,
            "rows_with_metadata": with_meta,
            "rows_with_metadata_pct": round(100.0 * with_meta / max(total_rows, 1), 1),
            "expanded_rows_served": sum(r["expanded"] for r in rows),
            "edges_published": sum(r["edges_published"] for r in rows),
            "answers_carrying_a_contradiction": sum(1 for r in rows if r["contradiction_rows"]),
            "anchors_carrying_metadata": sum(1 for r in rows if r["anchor_carries"]),
        },
        "inventory": _inventory(conn),
        "limits": [
            "counts adjacency the store holds; says NOTHING about whether an edge is useful, correct or "
            "non-obvious to the reader (no instrument here judges that)",
            "an edge count is not a value count: one relation may be the only one worth having, and one "
            "row may carry ten that say nothing",
            "`expanded_rows_served` is EXPECTED to be 0 when the seed leg fills `limit` — that is the "
            "D-3391 contract, not a defect (see tests/test_served_order_contract_bug1352.py)",
        ],
        "per_query": rows,
    }
    RECEIPT.write_text(json.dumps(receipt, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    rd: dict = receipt["reading"]
    print(f"leg            {receipt['instrument']['leg']}")
    print(f"answers        {rd['answers']}  ({rd['answers_with_any_metadata']} carry >=1 edge)")
    print(f"rows           {rd['rows']}  ({rd['rows_with_metadata']} carry metadata = {rd['rows_with_metadata_pct']}%)")
    print(f"edges          {rd['edges_published']} published to a caller")
    print(f"contradictions {rd['answers_carrying_a_contradiction']} of {rd['answers']} answers name one")
    print(f"anchors        {rd['anchors_carrying_metadata']} of {rd['answers']} answers carry metadata ON the "
          f"owner-signed anchor")
    print(f"expanded rows  {rd['expanded_rows_served']}  (0 when seeds fill limit = the D-3391 contract)")
    inv: dict = receipt["inventory"]
    print(f"store          {inv['canonical_rows']} canonical rows; carried per edge column: "
          f"{inv['rows_carrying']}")
    print(f"edge types     {inv['relationship_types']}  (all declared SYMMETRIC = co-location/nearness)")
    print(f"EMPTY classes  {inv['edge_classes_EMPTY']}  <- graph_expand traverses these and finds nothing")
    print(f"→ {RECEIPT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
