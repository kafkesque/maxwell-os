#!/usr/bin/env python3
"""D2330 — Quarantine retrieval contract test.

Proves the tier semantics as an EXECUTABLE contract (not just schema doc):
  - PASS       → retrievable by default
  - QUARANTINE → retrievable ONLY with include_quarantine=True; never by default

Uses an in-memory SQLite DB so no external corpus / FTS5 / sqlite-vec infra is
required. search_fts is exercised via its LIKE fallback (the status filter is
applied identically in both the FTS5 and LIKE paths).

REPAIRED 2026-11-19 (BUG-1620). This guard had been DEAD for months and read as green in every review:
its fixture created eight columns while `_rank_sql()` orders by `confidence_score` (plus `is_convergent`
and `source_diversity`), so the FIRST query raised `no such column: confidence_score` before a single
assertion ran. It also could not have caught the defect it exists to prevent, because the quarantined
row it inserted carried no `classification_status`: the retired second filter keyed on that column, so a
fixture without it passes against the bug. Both faults are fixed here — the quarantined row now carries
`classification_status='FAILED'` (the exact value the filter excluded) and the fixture carries the
columns the read path actually reads. Checks 6-7 are the BUG-1620 controls, and they FAIL against the
code as it stood before that repair.
"""
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pipeline.retrieve import _status_predicate, search_keyword, search_fts


def _make_db() -> sqlite3.Connection:
    """Build an in-memory fbs table with one PASS and two QUARANTINE FBs.

    The columns are exactly those `search_keyword`/`search_fts` read or ORDER BY (BUG-1620: a fixture
    narrower than the query is a guard that cannot start).
    """
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute("""
        CREATE TABLE fbs (
            fb_id TEXT, name TEXT, definition TEXT, keywords TEXT,
            status TEXT, s5_reason TEXT, domains TEXT, discipline TEXT, depth TEXT,
            is_summary INTEGER, classification_status TEXT, content_type TEXT,
            source_clusters TEXT, source_books TEXT,
            verification_results TEXT, classification_errors TEXT,
            confidence_score REAL, is_convergent INTEGER, source_diversity INTEGER
        )
    """)
    conn.execute("""
        INSERT INTO fbs (fb_id, name, definition, keywords, status, s5_reason, domains, discipline, depth,
                         classification_status, content_type, confidence_score)
        VALUES ('pass_1', 'Habit Loop', 'A cue-routine-reward cycle that drives repeated behavior',
                'habit', 'PASS', 'entail', 'psychology', 'behavior', 'domain', 'CLEAN', 'principle', 0.8)
    """)
    # BUG-1620: classification_status='FAILED' is deliberate - the retired classification filter excluded
    # exactly this value, so this row is the population the defect made unreachable.
    conn.execute("""
        INSERT INTO fbs (fb_id, name, definition, keywords, status, s5_reason, domains, discipline, depth,
                         classification_status, content_type, confidence_score)
        VALUES ('quar_1', 'Habit Quarantine', 'An unverified habit claim pending human review',
                'habit', 'QUARANTINE', 'neutral', 'psychology', 'behavior', 'domain', 'FAILED', 'principle', 0.1)
    """)
    # D-2942's disposition: a role that carries NO factual claim, held as QUARANTINE + s5_not_applicable.
    conn.execute("""
        INSERT INTO fbs (fb_id, name, definition, keywords, status, s5_reason, domains, discipline, depth,
                         classification_status, content_type, confidence_score)
        VALUES ('na_1', 'Publish Habit Checklist', 'Steps for publishing a habit guide',
                'habit', 'QUARANTINE', 's5_not_applicable', NULL, 'publishing', 'domain', 'FAILED',
                'process_template', 0.1)
    """)
    return conn


def _ids(results: list[dict]) -> set[str]:
    return {r["fb_id"] for r in results}


def main() -> int:
    conn = _make_db()
    failures: list[str] = []

    def check(desc: str, cond: bool):
        if cond:
            print(f"  ✅ {desc}")
        else:
            failures.append(desc)
            print(f"  ❌ {desc}")

    # 1. Status predicate — the contract's single source of truth
    check(
        "_status_predicate(False) == 'status = \\'PASS\\''",
        _status_predicate(False) == "status = 'PASS'",
    )
    check(
        "_status_predicate(True) == 'status IN (\\'PASS\\', \\'QUARANTINE\\')'",
        _status_predicate(True) == "status IN ('PASS', 'QUARANTINE')",
    )

    # 2. search_keyword — default excludes QUARANTINE
    ids = _ids(search_keyword(conn, discipline="behavior"))
    check("search_keyword default returns PASS", "pass_1" in ids)
    check("search_keyword default excludes QUARANTINE", "quar_1" not in ids)

    # 3. search_keyword — include_quarantine=True returns both
    ids = _ids(search_keyword(conn, discipline="behavior", include_quarantine=True))
    check("search_keyword include_quarantine returns both", ids == {"pass_1", "quar_1"})

    # 4. search_fts — default excludes QUARANTINE
    ids = _ids(search_fts(conn, "habit"))
    check("search_fts default returns PASS", "pass_1" in ids)
    check("search_fts default excludes QUARANTINE", "quar_1" not in ids)

    # 5. search_fts — include_quarantine=True returns both (the third row also matches "habit", so this is a
    #    superset check: what matters is that the quarantined row is no longer unreachable).
    ids = _ids(search_fts(conn, "habit", include_quarantine=True))
    check("search_fts include_quarantine returns both", {"pass_1", "quar_1"} <= ids)

    # 6. BUG-1620: a row whose classification_status is FAILED is STILL reachable through the opt-in.
    #    `status` is the ONE serving axis (D274a); a second gate over a column derived FROM status
    #    subtracted precisely the population the flag exists for (measured: 4,514 of 7,649 rows).
    ids = _ids(search_keyword(conn, discipline="behavior", include_quarantine=True))
    check(
        "a QUARANTINE row carrying classification_status='FAILED' is reachable by the opt-in (BUG-1620)",
        "quar_1" in ids,
    )

    # 7. BUG-1620 / D-2942: the not-applicable role is reachable through the opt-in + content_type facet,
    #    which is the retrieval contract stage6_commit declares for the procedural roles.
    ids = _ids(search_keyword(conn, content_type="process_template", include_quarantine=True))
    check(
        "the not-applicable role (QUARANTINE + s5_not_applicable) is reachable by opt-in + content_type",
        ids == {"na_1"},
    )
    ids = _ids(search_keyword(conn, content_type="process_template"))
    check("that role is NOT reachable by default (never served as verified truth)", ids == set())

    print()
    if failures:
        print(f"❌ FAILED {len(failures)} contract check(s):")
        for f in failures:
            print(f"   - {f}")
        return 1
    print("✅ Quarantine retrieval contract verified (D2330)")
    print("   PASS retrievable by default; QUARANTINE only via include_quarantine=True")
    return 0


if __name__ == "__main__":
    sys.exit(main())
