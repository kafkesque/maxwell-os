#!/usr/bin/env python3
"""check_graph_edge_classes.py - DOES THE DECLARATION STILL MATCH THE STORE AND THE DOOR?

WHY THIS EXISTS (BUG-1356 / D-3393, 2026-11-08)
----------------------------------------------
The remedy for BUG-1356 is a DECLARATION: config retrieval.graph.edge_classes says which edge classes
exist, which are populated, and why the others are not, and every served row carries that declaration as
_graph_status. A declaration with no reader is a comment (BUG-492: a control nothing runs is a comment).
This is the reader, and it can fail in BOTH directions, which is the only reason it is worth running:

  * a class declared POPULATED that the store leaves empty  -> the declaration is optimistic, and the door
    is telling every caller "this data is here" while serving nothing;
  * a class declared ABSENT that the store has begun to populate -> the declaration has gone STALE, and
    the door is telling every caller "never populated" about a column a producer has since written. That
    is the same lie as BUG-1356 with the sign flipped, and it is the failure mode a one-way check misses.

It also checks the DOOR rather than the source: it runs one real graph-aware answer and compares the keys
the payload actually publishes against the keys the declaration names. Adding a fourth class in code
without declaring it - or declaring one that the payload never publishes - REDS here. Grepping
retrieve.py for string literals would have been a control on formatting, not on behaviour.

USAGE
    python3 scripts/check_graph_edge_classes.py            # check the configured store
    python3 scripts/check_graph_edge_classes.py --json      # machine-readable

EXIT
    0 every declared class agrees with the store AND with the served payload
    1 a disagreement in either direction, or a class the door publishes that nothing declares
    2 the check could not be run (no store, no readable config) - never a silent pass (C16)
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from pipeline.pipeline_paths import (  # noqa: E402
    CANONICAL_RUN,
    DB_PATH,
    GRAPH_EDGE_CLASSES,
    GRAPH_EDGE_CLASS_STATUSES,
)

#: One real query, used only to make the door answer so its payload can be read. It is not a measurement
#: of retrieval quality and its result is not asserted - any query that returns at least one row will do.
PROBE_QUERY = "why do feedback loops stabilize a system"


def _store_counts(conn) -> tuple[dict, dict]:
    """Per-declared-column non-empty row count, plus the set of columns that actually exist."""
    cols = {r[1] for r in conn.execute("PRAGMA table_info(fbs)")}
    counts: dict = {}
    for name, spec in GRAPH_EDGE_CLASSES.items():
        col = str(spec["column"])
        if col not in cols:
            counts[name] = None
            continue
        counts[name] = conn.execute(
            "SELECT COUNT(*) FROM fbs WHERE pipeline_run_id = ? "
            "AND " + col + " IS NOT NULL AND " + col + " NOT IN ('', '[]', 'null')",
            (CANONICAL_RUN,),
        ).fetchone()[0]
    return counts, cols


def main() -> int:
    ap = argparse.ArgumentParser(description="declaration vs store vs served payload")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    try:
        from pipeline.retrieve import get_conn, graph_aware_search
    except Exception as exc:  # noqa: BLE001 - any import failure here is a refusal, not a pass
        print("CANNOT MEASURE (C16): pipeline.retrieve did not import: %s" % exc)
        return 2
    try:
        conn = get_conn()
    except Exception as exc:  # noqa: BLE001
        print("CANNOT MEASURE (C16): no readable store at %s: %s" % (DB_PATH, exc))
        return 2

    counts, cols = _store_counts(conn)
    faults: list = []
    rows: list = []
    total = conn.execute("SELECT COUNT(*) FROM fbs WHERE pipeline_run_id = ?", (CANONICAL_RUN,)).fetchone()[0]

    for name, spec in GRAPH_EDGE_CLASSES.items():
        status = str(spec["status"])
        col = str(spec["column"])
        n = counts.get(name)
        if n is None:
            faults.append("%s: declared column %s does not exist on fbs - a declared class with no column "
                          "cannot ever be populated and the declaration is fiction (C16)" % (name, col))
            rows.append((name, col, status, "NO COLUMN"))
            continue
        populated = n > 0
        if status == "populated" and not populated:
            faults.append("%s: declared POPULATED but %s is empty on all %d canonical rows - the door tells "
                          "every caller this data is here while serving none of it (BUG-1356/BUG-492)"
                          % (name, col, total))
        elif status.startswith("absent") and populated:
            faults.append("%s: declared %s but %s now carries a value on %d row(s) - the declaration has gone "
                          "STALE and the door is reporting a produced class as never populated, which is "
                          "BUG-1356 with the sign flipped (D-3034: a reason may not outlive the defect)"
                          % (name, status, col, n))
        elif status not in GRAPH_EDGE_CLASS_STATUSES:
            faults.append("%s: status %r is not one of the declared tokens %s"
                          % (name, status, list(GRAPH_EDGE_CLASS_STATUSES)))
        rows.append((name, col, status, "%d / %d" % (n, total)))

    # ── the DOOR, not the source: what does the payload actually publish? ──────────────────────
    published: set = set()
    status_keys: set = set()
    try:
        served = graph_aware_search(conn, PROBE_QUERY, limit=5)
    except Exception as exc:  # noqa: BLE001
        print("CANNOT MEASURE (C16): graph_aware_search failed: %s" % exc)
        return 2
    for fb in served:
        published |= set((fb.get("_graph") or {}).keys())
        status_keys |= set((fb.get("_graph_status") or {}).keys())

    declared_keys = {str(s["payload_key"]) for s in GRAPH_EDGE_CLASSES.values()}
    if served and not status_keys:
        faults.append("the served payload carries NO _graph_status at all - the declaration exists in config "
                      "and does not reach the door (BUG-492: a declaration without a control is a comment)")
    for key in sorted(status_keys - declared_keys):
        faults.append("the door publishes _graph_status[%r] but config retrieval.graph.edge_classes declares "
                      "no such payload_key - a class the payload has and the register does not" % key)
    for key in sorted(declared_keys - status_keys):
        if served:
            faults.append("config declares payload_key %r but no served row carries _graph_status[%r]"
                          % (key, key))
    for key in sorted(published - declared_keys):
        faults.append("the door publishes _graph[%r] that nothing declares - add it to "
                      "config retrieval.graph.edge_classes with a status and a reason (C12/D-2987)" % key)

    if args.json:
        print(json.dumps({"total_canonical_fbs": total, "classes": rows, "published_graph_keys":
                          sorted(published), "published_status_keys": sorted(status_keys),
                          "faults": faults, "verdict": "OK" if not faults else "RED"}, indent=2))
    else:
        print("graph edge classes - declaration vs store vs door (%d canonical FBs, run %s)"
              % (total, CANONICAL_RUN))
        for name, col, status, count in rows:
            print("  %-14s %-18s %-24s %s" % (name, col, status, count))
        print("  payload _graph keys   : %s" % sorted(published))
        print("  payload _graph_status : %s" % sorted(status_keys))
        if faults:
            print("\nRED (%d):" % len(faults))
            for f in faults:
                print("  !! " + f)
        else:
            print("\nVERDICT OK: every declared class agrees with the store and with the served payload.")
    return 0 if not faults else 1


if __name__ == "__main__":
    raise SystemExit(main())
