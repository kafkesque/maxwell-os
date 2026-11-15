#!/usr/bin/env python3
"""repair_source_projections.py — THE REMEDY FOR A RED THAT HAD NONE (BUG-1435 / BUG-1517).

WHY THIS EXISTS (D-3273: a remedy must be REACHABLE from the red). `scripts/check_source_projections.py` is a
READER and it declares itself one: it has `--selftest` and nothing else, so on 2026-11-15 it reported 4,739 rows
whose stored `source_books` / `source_authors` / `citation` / `primary_source` disagree with their own
re-derivation — and there was no declared way to fix them. A rail that can only shout is a rail whose red is
permanent debt by construction, which is the same class as BUG-537 (a rail whose remedy nobody controls) one
layer up.

WHAT IT DOES, AND WHAT IT REFUSES. It re-derives the four projections from each row's OWN `source_ids` through the
ONE home (`pipeline.book_metadata.materialize_source_projections`, imported through the reader's own
`rederive_source_projections` so the repairer and the rail can never drift apart in opposite directions) and, in
`--apply`, writes them back for rows that DISAGREE. It refuses — loudly, and counting them — three populations:
  * a row whose `source_ids` cannot be read (an unreadable evidence set is not an empty one, C16);
  * a row whose evidence set has unresolvable source ids (the metadata cache has no entry: NEVER invented);
  * a row whose stored cell is unparseable only because the RE-DERIVATION is more trustworthy than a guess.
It never invents a source, never drops one, and never touches a row that already agrees (an idempotent repair is
the precondition of being able to re-run it).

SAFETY. Dry-run is the DEFAULT: `--check` writes nothing. `--apply` takes a C13 backup of the store FIRST, then
performs every update in ONE transaction, then re-reads the rows it wrote and refuses to claim success unless they
now AGREE (D-3036: a write that cannot see itself afterwards is a failed write).

Usage:
    python3 scripts/repair_source_projections.py --check          # the measurement, no writes (default)
    python3 scripts/repair_source_projections.py --apply          # backup, repair, verify, receipt
    python3 scripts/repair_source_projections.py --selftest       # the known-answer controls only
"""
from __future__ import annotations

import argparse
import json
import shutil
import sqlite3
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

REPO: Path = Path(__file__).resolve().parent.parent
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from pipeline.io_guard import load_jsonl, safe_write_jsonl  # noqa: E402
from pipeline.pipeline_paths import CANONICAL_RUN, DB_PATH  # noqa: E402
from scripts.check_source_projections import (  # noqa: E402
    author_fingerprint,
    live_rows,
    parse_json_array,
    parse_json_object,
    rederive_source_projections,
)

PREFIX: str = "repair-source-projections"
EXIT_OK, EXIT_REFUSED, EXIT_CANNOT = 0, 1, 2
COLUMNS: tuple[str, ...] = ("source_books", "source_authors", "citation", "primary_source")
BACKUP_DIR: Path = REPO / "governance" / "backups"
RECEIPT: Path = REPO / "governance" / "source_projection_repairs.jsonl"


def plan_repairs(rows: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """PURE: (the updates to write, the census). No connection, no writes, so the controls can drive it.

    A row is a CANDIDATE only when its re-derivation succeeded, resolved every source id, and its stored cells
    differ. Everything else is counted under its own reason and left exactly as it is.
    """
    updates: list[dict[str, Any]] = []
    census: dict[str, int] = {"compared": 0, "agree": 0, "disagree": 0, "unreadable": 0, "unresolved": 0}
    for row in rows:
        census["compared"] += 1
        #: AN UNPARSEABLE OR EMPTY EVIDENCE SET IS NEVER REPAIRED TO EMPTY (MEASURED by this script's own control,
        #: 2026-11-15): `rederive_source_projections("[oops")` does not return None - it returns the projection of
        #: an EMPTY set - so a planner that trusted it would BLANK a row's books rather than refuse the row. The
        #: evidence set is therefore read FIRST, by the reader's own parser, and a row whose cell will not parse
        #: (or parses to nothing while it stores a projection) is counted unreadable and left alone.
        stored_ids = parse_json_array(row.get("source_ids"))
        if stored_ids is None or (not stored_ids and str(row.get("source_books") or "").strip() not in ("", "[]")):
            census["unreadable"] += 1
            continue
        red = rederive_source_projections(row.get("source_ids"))
        if red is None:
            census["unreadable"] += 1
            continue
        if red.get("unresolved"):
            census["unresolved"] += 1
            continue
        stored_books = parse_json_array(row.get("source_books"))
        stored_authors = parse_json_array(row.get("source_authors"))
        stored_primary = parse_json_object(row.get("primary_source"))
        if stored_books is None or stored_authors is None or stored_primary is None:
            census["unreadable"] += 1
            continue
        disagrees = (
            frozenset(stored_books) != frozenset(red["source_books"])
            or frozenset(author_fingerprint(sa) for sa in stored_authors if isinstance(sa, dict))
            != frozenset(author_fingerprint(sa) for sa in red["source_authors"])
            or str(row.get("citation") or "").strip() != str(red["citation"])
            or stored_primary != red["primary_source"]
        )
        if not disagrees:
            census["agree"] += 1
            continue
        census["disagree"] += 1
        updates.append(
            {
                "fb_id": row.get("fb_id"),
                "source_books": json.dumps(red["source_books"], ensure_ascii=False),
                "source_authors": json.dumps(red["source_authors"], ensure_ascii=False),
                "citation": red["citation"],
                "primary_source": json.dumps(red["primary_source"], ensure_ascii=False),
            }
        )
    return updates, census


def backup(path: Path = DB_PATH) -> Path:
    """A C13 backup of the store BEFORE any write. Named by the second, so two runs cannot overwrite one."""
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    target = BACKUP_DIR / f"{path.stem}_{stamp}{path.suffix}"
    shutil.copy2(path, target)
    return target


def apply_repairs(updates: list[dict[str, Any]], db: Path = DB_PATH) -> int:
    """Write every update in ONE transaction, scoped to the canonical run. Returns the rowcount."""
    con = sqlite3.connect(str(db))
    try:
        with con:  # one transaction: either the whole repair lands or none of it does (C6)
            cur = con.executemany(
                "UPDATE fbs SET source_books = ?, source_authors = ?, citation = ?, primary_source = ? "
                "WHERE fb_id = ? AND pipeline_run_id = ?",
                [
                    (u["source_books"], u["source_authors"], u["citation"], u["primary_source"],
                     u["fb_id"], CANONICAL_RUN)
                    for u in updates
                ],
            )
            return int(cur.rowcount if cur.rowcount >= 0 else len(updates))
    finally:
        con.close()


def controls() -> list[tuple[str, bool]]:
    """Known-answer controls, driven through the SAME planner the live arm uses (BUG-492)."""
    good = {
        "fb_id": "p1",
        "source_ids": json.dumps(["0034579b21808084", "0098fbd218fd4b3a"]),
    }
    red = rederive_source_projections(good["source_ids"]) or {}
    agreed = dict(good)
    agreed.update(
        {
            "source_books": json.dumps(red.get("source_books")),
            "source_authors": json.dumps(red.get("source_authors")),
            "citation": red.get("citation"),
            "primary_source": json.dumps(red.get("primary_source")),
        }
    )
    out: list[tuple[str, bool]] = []
    updates, census = plan_repairs([agreed])
    out.append(("a row that AGREES is never rewritten (an idempotent repair can be re-run)",
                updates == [] and census["agree"] == 1))

    drifted = dict(agreed, source_books=json.dumps(["a book that is not in the evidence set.md"]))
    updates, census = plan_repairs([drifted])
    out.append(("a DRIFTED projection is planned for repair, and the plan carries all four cells",
                len(updates) == 1 and set(updates[0]) == set(COLUMNS) | {"fb_id"} and census["disagree"] == 1))

    broken = dict(agreed, source_ids="[oops")
    updates, census = plan_repairs([broken])
    out.append(("an unreadable evidence set is REFUSED and counted, never emptied (C16)",
                updates == [] and census["unreadable"] == 1))

    unknown = dict(agreed, source_ids=json.dumps(["0000000000000000"]))
    updates, census = plan_repairs([unknown])
    out.append(("a source id with no metadata-cache entry is REFUSED as unresolved, never invented",
                updates == [] and census["unresolved"] == 1))

    twice, first = plan_repairs([drifted])
    once, _second = plan_repairs([dict(agreed, **{k: v for k, v in twice[0].items() if k != "fb_id"})])
    out.append(("the repair is a FIXED POINT: applying the plan and planning again yields no further update",
                len(twice) == 1 and first["disagree"] == 1 and once == [] and _second["agree"] == 1))
    return out


def run_selftest() -> int:
    total = 0
    faults: list[str] = []
    for label, ok in controls():
        total += 1
        if not ok:
            faults.append(label)
    if faults:
        for line in faults:
            print(f"  !!  {line}")
        print(f"FAIL {PREFIX} --selftest: {len(faults)} of {total} known-answer control(s) failed")
        return EXIT_REFUSED
    print(f"ok {PREFIX} --selftest: {total}/{total} known-answer control(s) fire")
    return EXIT_OK


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="measure only (the default): no writes")
    parser.add_argument("--apply", action="store_true", help="backup, repair in ONE transaction, verify, receipt")
    parser.add_argument("--selftest", action="store_true", help="the known-answer controls only")
    args = parser.parse_args(argv)
    if args.selftest:
        return run_selftest()
    if args.apply and args.check:
        print(f"FAIL-CLOSED: {PREFIX} refuses --check with --apply: --check cannot promise a write it forbids")
        return EXIT_CANNOT
    rows = live_rows()
    if not rows:
        print(f"CANNOT MEASURE: {PREFIX} read 0 row(s) from the canonical run {CANONICAL_RUN!r} - an empty "
              "population is not a clean one")
        return EXIT_CANNOT
    updates, census = plan_repairs(rows)
    print(f"{PREFIX}: {census['compared']} row(s) compared - agree {census['agree']}, disagree "
          f"{census['disagree']}, unreadable {census['unreadable']}, unresolved {census['unresolved']}")
    for u in updates[:3]:
        print(f"  would repair {u['fb_id']}")
    if not args.apply:
        print(f"{PREFIX}: DRY RUN (the default). Re-run with --apply to write "
              f"{len(updates)} row(s) after a C13 backup.")
        return EXIT_OK if not updates else EXIT_REFUSED
    if updates:
        saved = backup()
        print(f"  backup  {saved}")
        written = apply_repairs(updates)
        after, after_census = plan_repairs(live_rows())
        row = {"at": datetime.now(UTC).isoformat(timespec="seconds"), "by": PREFIX,
               "run": CANONICAL_RUN, "backup": str(saved), "planned": len(updates), "written": written,
               "disagree_after": after_census["disagree"], "census_before": census}
        RECEIPT.parent.mkdir(parents=True, exist_ok=True)
        # C6/BUG-1513: one sanctioned writer for an append-only ledger - the receipt is APPENDED, never
        # rewritten, and it is crash-safe by construction (tempfile -> fsync -> os.replace).
        existing = load_jsonl(RECEIPT) if RECEIPT.is_file() else []
        safe_write_jsonl(RECEIPT, [*existing, row], shrink_guard=False)
        if after:
            print(f"FAIL {PREFIX}: {len(after)} row(s) STILL disagree after the write - the repair did not hold "
                  f"(D-3036: a write that cannot see itself is a failed write)")
            return EXIT_REFUSED
        print(f"ok {PREFIX}: {written} row(s) repaired, 0 disagree on re-derivation; receipt {RECEIPT}")
        return EXIT_OK
    print(f"ok {PREFIX}: nothing to repair - every compared row already equals its re-derivation")
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
