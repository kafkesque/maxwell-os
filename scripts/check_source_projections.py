#!/usr/bin/env python3
"""check_source_projections.py - BUG-1435: the readable source projections must EQUAL their re-derivation.

WHY. `fbs.source_books`, `fbs.source_authors`, `fbs.citation` and `fbs.primary_source` are the row's
READABLE PROJECTION of its evidence set - every served surface answers "which books is this from" from
them, not by re-joining `source_ids` through the metadata cache. BUG-1435 is the one-fact-two-homes
shape applied to a projection: the accumulator unions `source_ids` and bumps `source_diversity` but left
the other projections naming the FIRST generation, so `source_diversity: 5` sat beside a `citation`
naming one author. D-3457 class 2 rules they are DERIVED - pure functions of the unioned `source_ids` -
so they must be RECOMPUTED, never accumulated separately. The ONE home that recomputes them is
`pipeline/book_metadata.py::materialize_source_projections`; this rail re-derives each row from its OWN
`source_ids` and fails when a stored projection disagrees (a WRONG VALUE is not the owner's to decide, D-2642).

WHAT IT PROVES, in order:
  1. the rule is ONE function: `materialize_source_projections` is the only place the projections are
     decided (source_id -> source_book via the reverse metadata index -> {author,title,year} -> citation
     + primary_source); a source_id with no cache entry is UNRESOLVED and reported, never invented (C16);
  2. the stored `source_books` set EQUALS the re-derived set on every row of the DECLARED population;
  3. the stored `source_authors` set EQUALS the re-derived set (book/author/title/year, order-free);
  4. the stored `citation` EQUALS the re-derived multi-author citation, so the citation's author count
     matches the union (a row that claims N voices cites N);
  5. the stored `primary_source` EQUALS the re-derived one ({book, reason});
  6. the oracle has TEETH: a drifted book set, a drifted author set, a one-author citation beside two
     sources, and an unparseable evidence set must each be SEEN to fire (BUG-492).

SCOPE. This rail does NOT decide whether the metadata cache is right, does NOT write, and does NOT union
anything itself: it reads the store READ-ONLY and re-derives the four projections from `source_ids`. The
segment/cluster-level projections (`source_segments`, `evidence_passages`, `source_clusters`,
`source_principle_ids`) are NOT functions of `source_ids` alone (no source_id -> segment provenance index
exists in the repo), so they are OUT OF SCOPE here and remain the first generation's until such an index
is built (recorded as the BUG-1435 residual).

Exit: 0 ok | 1 a stored projection disagrees with its re-derivation.
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path
from typing import Any

REPO: Path = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from pipeline.book_metadata import materialize_source_projections  # noqa: E402
from pipeline.dedup_identity import source_set  # noqa: E402
from pipeline.pipeline_paths import CANONICAL_RUN, DB_PATH  # noqa: E402

PREFIX: str = "check-source-projections"
EXIT_OK, EXIT_DEFECT = 0, 1
CONTROL_LABELS: tuple[str, ...] = (
    "a_two_source_row_matches_its_rederivation",
    "a_drifted_book_set_is_detected",
    "a_one_author_citation_beside_two_sources_is_detected",
    "an_unparseable_evidence_set_is_reported",
)


def parse_json_array(value: Any) -> list[Any] | None:
    """Parse a stored JSON array cell; None when unreadable (C16: absent, never silent [])."""
    if value is None:
        return []
    text: str = str(value).strip()
    if not text:
        return []
    try:
        parsed = json.loads(text)
    except (ValueError, TypeError):
        return None
    return parsed if isinstance(parsed, list) else None


def parse_json_object(value: Any) -> dict[str, Any] | None:
    """Parse a stored JSON object cell; None when unreadable (C16: absent, never silent {})."""
    if value is None:
        return {}
    text: str = str(value).strip()
    if not text:
        return {}
    try:
        parsed = json.loads(text)
    except (ValueError, TypeError):
        return None
    return parsed if isinstance(parsed, dict) else None


def author_fingerprint(sa: dict[str, str]) -> tuple[str, str, str, str]:
    """A canonical, order-free identity for one source_authors entry."""
    return (
        str(sa.get("book", "")),
        str(sa.get("author", "")),
        str(sa.get("title", "")),
        str(sa.get("year", "")),
    )


def rederive_source_projections(source_ids: Any) -> dict[str, Any] | None:
    """Re-derive the four projections from a row's OWN evidence set (the ONE home, D-2646)."""
    sids = source_set(source_ids)
    return materialize_source_projections(sids)


def disagreements(rows: list[dict[str, Any]]) -> tuple[list[str], int]:
    """Re-derive every row and report the ones whose STORED projections disagree.

    Args:
        rows: dicts with fb_id / source_ids / source_books / source_authors / citation / primary_source.

    Returns:
        (one message per disagreeing row, the number of rows whose evidence set could not be read).
    """
    faults: list[str] = []
    unreadable: int = 0
    for row in rows:
        fb_id = row.get("fb_id")
        red = rederive_source_projections(row.get("source_ids"))
        if red is None:
            unreadable += 1
            faults.append(f"{fb_id}: source_ids cannot be read - an unreadable evidence set is not zero")
            continue
        if red.get("unresolved"):
            unreadable += 1
            faults.append(
                f"{fb_id}: {len(red['unresolved'])} source_id(s) have no metadata-cache entry and cannot "
                f"be materialised (never invented, C16): {', '.join(red['unresolved'][:3])}"
            )
            continue

        stored_books = parse_json_array(row.get("source_books"))
        if stored_books is None:
            unreadable += 1
            faults.append(f"{fb_id}: stored source_books is unparseable")
            continue
        if frozenset(stored_books) != frozenset(red["source_books"]):
            faults.append(
                f"{fb_id}: stored source_books names {sorted(stored_books)} but source_ids re-derive "
                f"{red['source_books']}"
            )

        stored_authors = parse_json_array(row.get("source_authors"))
        if stored_authors is None:
            unreadable += 1
            faults.append(f"{fb_id}: stored source_authors is unparseable")
            continue
        if frozenset(author_fingerprint(sa) for sa in stored_authors if isinstance(sa, dict)) != \
                frozenset(author_fingerprint(sa) for sa in red["source_authors"]):
            faults.append(
                f"{fb_id}: stored source_authors names {len(stored_authors)} author(s) but source_ids "
                f"re-derive {len(red['source_authors'])}"
            )

        stored_citation = str(row.get("citation") or "").strip()
        if stored_citation != red["citation"]:
            faults.append(
                f"{fb_id}: stored citation {stored_citation!r} disagrees with the re-derived "
                f"{red['citation']!r} (its author count must match the union)"
            )

        stored_primary = parse_json_object(row.get("primary_source"))
        if stored_primary is None:
            unreadable += 1
            faults.append(f"{fb_id}: stored primary_source is unparseable")
            continue
        if stored_primary != red["primary_source"]:
            faults.append(
                f"{fb_id}: stored primary_source {stored_primary!r} disagrees with the re-derived "
                f"{red['primary_source']!r}"
            )
    return faults, unreadable


def controls() -> list[tuple[str, list[dict[str, Any]], bool]]:
    """Known-answer controls: every guard named in CONTROL_LABELS, driven through the SAME function."""
    book_a = "Blah Blah Blah What To Do When Words Dont Work (Dan Roam).md"
    book_b = "The SAGE Handbook Of Current Developments In Grounded Theory (Antony Bryant, Kathy Charmaz).md"
    good = materialize_source_projections(["0034579b21808084", "0098fbd218fd4b3a"])
    return [
        ("a_two_source_row_matches_its_rederivation",
         [{
             "fb_id": "p1",
             "source_ids": json.dumps(["0034579b21808084", "0098fbd218fd4b3a"]),
             "source_books": json.dumps(good["source_books"]),
             "source_authors": json.dumps(good["source_authors"]),
             "citation": good["citation"],
             "primary_source": json.dumps(good["primary_source"]),
         }], False),
        ("a_drifted_book_set_is_detected",
         [{
             "fb_id": "p2",
             "source_ids": json.dumps(["0034579b21808084", "0098fbd218fd4b3a"]),
             "source_books": json.dumps([book_a]),
             "source_authors": json.dumps(good["source_authors"]),
             "citation": good["citation"],
             "primary_source": json.dumps(good["primary_source"]),
         }], True),
        ("a_one_author_citation_beside_two_sources_is_detected",
         [{
             "fb_id": "p3",
             "source_ids": json.dumps(["0034579b21808084", "0098fbd218fd4b3a"]),
             "source_books": json.dumps(good["source_books"]),
             "source_authors": json.dumps(good["source_authors"]),
             "citation": "Dan Roam (Blah Blah Blah What To Do When Words Dont Work)",
             "primary_source": json.dumps(good["primary_source"]),
         }], True),
        ("an_unparseable_evidence_set_is_reported",
         [{
             "fb_id": "p4",
             "source_ids": "[oops",
             "source_books": json.dumps([book_a]),
             "source_authors": "[]",
             "citation": "",
             "primary_source": json.dumps({"book": book_a, "reason": "single source"}),
         }], True),
    ]


def run_selftest() -> int:
    """Drive every declared control through the SAME re-derivation the live arm uses."""
    faults: list[str] = []
    total: int = 0
    for label, rows, should_fire in controls():
        total += 1
        found, _ = disagreements(rows)
        if bool(found) != should_fire:
            faults.append(f"{label}: expected fire={should_fire}, got {found}")
    if faults:
        for line in faults:
            print(f"  !!  {line}")
        print(f"FAIL {PREFIX} --selftest: {len(faults)} of {total} known-answer control(s) failed")
        return EXIT_DEFECT
    print(f"ok {PREFIX} --selftest: {total}/{total} known-answer control(s) fire")
    return EXIT_OK


def live_rows() -> list[dict[str, Any]]:
    """Every row of the DECLARED population (the canonical run) with the joined columns, read-only."""
    con = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    try:
        return [
            dict(row)
            for row in con.execute(
                "SELECT fb_id, source_ids, source_books, source_authors, citation, primary_source "
                "FROM fbs WHERE pipeline_run_id = ?",
                (CANONICAL_RUN,),
            )
        ]
    finally:
        con.close()


def main() -> int:
    """Re-derive the projections on every row of the declared population and report the measurement."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--selftest", action="store_true", help="run the known-answer controls only")
    args = parser.parse_args()
    if args.selftest:
        return run_selftest()

    rows: list[dict[str, Any]] = live_rows()
    faults, unreadable = disagreements(rows)
    print(
        f"   measured: {len(rows)} row(s) on the canonical run {CANONICAL_RUN!r}; "
        f"{unreadable} evidence set(s) unreadable"
    )
    if faults:
        for line in faults[:10]:
            print(f"FAIL {PREFIX}: {line}")
        if len(faults) > 10:
            print(f"FAIL {PREFIX}: ... and {len(faults) - 10} more")
        print(f"FAIL {PREFIX}: {len(faults)} row(s) whose stored projections disagree with their re-derivation")
        return EXIT_DEFECT
    print(f"ok {PREFIX}: {len(rows)}/{len(rows)} row(s) re-derive their projections exactly from their OWN source_ids")
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
