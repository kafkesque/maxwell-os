#!/usr/bin/env python3
"""pipeline/migrate_supersede_columns.py — T-392/D-3473: put the supersede columns on a LIVE store, idempotently.

WHY. `pipeline/stage6_commit.py#ensure_schema` adds the columns to any store it opens (from
`config/supersede_merge.yaml#supersede.columns`, so the DDL has ONE home), but a store that is never re-opened by a
commit — the live one, last written 2026-10-24 — would carry no state at all, and the merge layer would then be a
declaration with no bytes behind it (D-3034). This is the same shape as `pipeline/migrate_concept_key.py`
(D-3118 Phase A) and it is deliberately the same instrument: add if absent, backfill only NULLs, never rewrite an
existing value.

WHAT IT WRITES, and what it may not.
  * `supersede_state` — `served` for every existing row, which is the arithmetically true statement: nothing has
    been re-extracted since the merge layer existed, so nothing IS superseded.
  * `generation` — `1`, the first generation this store holds.
  * `provenance_anchor` — computed by `pipeline.supersede_merge.provenance_anchor` from the row's own fields, so
    the anchor is derived by the ONE implementation, never re-implemented here (C21).
  * `superseded_by` / `superseded_at` — left NULL: an absence is not a blank (D-2957), and this migration has
    nothing to supersede.

REFUSALS. It refuses to migrate a store whose schema it cannot read, and `--check` exits 2 while any row carries a
NULL state or anchor, so the debt is visible rather than assumed. A row whose anchor cannot be computed (no book and
no excerpt) is COUNTED and reported by class, never silently stamped with a placeholder.

C13 precedes a live-store write: run `bash pipeline/backup_guardian.sh` first. `--apply` prints that instruction and
refuses unless `--backup-taken` is passed, so a migration cannot be honest by accident.

`--apply` PROVES ITS OWN WRITE, it does not merely narrate it. After the commit it RE-READS the store through the
same `_state` reading and exits 3 unless every declared column is present and no row is left with a NULL state or
anchor — a migrate that reported `ok` over a half-applied store would be the exact silent failure C16 forbids
(R5 finding, 2026-11-19). Exit 0 proves the write; exit 2 (from `--check`) reports debt; exit 3 refuses a write
that did not land.

USAGE
  python3 pipeline/migrate_supersede_columns.py --check
  bash pipeline/backup_guardian.sh
  python3 pipeline/migrate_supersede_columns.py --apply --backup-taken
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # repo root for `pipeline.*` (BUG-875)

from pipeline.pipeline_paths import DB_PATH  # noqa: E402
from pipeline.supersede_merge import declared_columns, provenance_anchor  # noqa: E402

WRITER = "pipeline/migrate_supersede_columns.py"
INITIAL_STATE = "served"
INITIAL_GENERATION = 1


def _connect(db_path: Path) -> sqlite3.Connection:
    """Open the store read-write, refusing to migrate a store that does not exist (C16)."""
    if not db_path.exists():
        raise SystemExit(f"FAIL-CLOSED ({WRITER}): store absent at {db_path} — refusing to migrate nothing")
    conn = sqlite3.connect(str(db_path))
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def _columns(conn: sqlite3.Connection) -> set[str]:
    """Return the store's column names for `fbs` (the authority on what exists, never a config claim)."""
    return {r[1] for r in conn.execute("PRAGMA table_info(fbs)")}


def _ensure_columns(conn: sqlite3.Connection) -> list[str]:
    """Add every declared column that is absent; return the names this call ADDED (the 'absent -> present' leg)."""
    have = _columns(conn)
    added: list[str] = []
    for name, sql_type in declared_columns().items():
        if name in have:
            continue
        conn.execute(f"ALTER TABLE fbs ADD COLUMN {name} {sql_type}")
        added.append(name)
    return added


def _rows_missing(conn: sqlite3.Connection) -> list[tuple]:
    """Return (rowid, name, source_books, primary_source, evidence_passages, source_text) for rows lacking a state."""
    return list(conn.execute(
        "SELECT rowid, name, source_books, primary_source, evidence_passages, source_text FROM fbs "
        "WHERE supersede_state IS NULL OR provenance_anchor IS NULL"))


def _backfill(conn: sqlite3.Connection) -> dict:
    """Stamp state/generation/anchor on every row that lacks them; return counts, including the unanchored class."""
    filled = unanchored = 0
    for rowid, name, books, primary, passages, source_text in _rows_missing(conn):
        anchor = provenance_anchor({"name": name, "source_books": books, "primary_source": primary,
                                    "evidence_passages": passages, "source_text": source_text})
        if not anchor["source_book"]:
            unanchored += 1  # counted, never given a placeholder: an anchor over no book is not an anchor
        conn.execute(
            "UPDATE fbs SET supersede_state = COALESCE(supersede_state, ?), "
            "generation = COALESCE(generation, ?), provenance_anchor = COALESCE(provenance_anchor, ?) "
            "WHERE rowid = ?",
            (INITIAL_STATE, INITIAL_GENERATION, json.dumps(anchor, sort_keys=True), rowid))
        filled += 1
    return {"filled": filled, "unanchored": unanchored}


def _state(conn: sqlite3.Connection) -> dict:
    """Return the three readings `--check` needs: column presence, NULL counts, and the state distribution."""
    have = _columns(conn)
    declared = declared_columns()
    total = conn.execute("SELECT COUNT(*) FROM fbs").fetchone()[0]
    out: dict = {"columns_present": sorted(c for c in declared if c in have),
                 "columns_absent": sorted(c for c in declared if c not in have), "rows": total}
    if not out["columns_absent"]:
        out["state_null"] = conn.execute("SELECT COUNT(*) FROM fbs WHERE supersede_state IS NULL").fetchone()[0]
        out["anchor_null"] = conn.execute(
            "SELECT COUNT(*) FROM fbs WHERE provenance_anchor IS NULL").fetchone()[0]
        out["by_state"] = dict(conn.execute(
            "SELECT supersede_state, COUNT(*) FROM fbs GROUP BY supersede_state").fetchall())
    return out


def main(argv: list[str]) -> int:
    """Parse the two modes; exactly one is required so a run cannot both write and report (C16)."""
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check", action="store_true", help="report presence + NULL counts; exit 2 while incomplete")
    ap.add_argument("--apply", action="store_true", help="add absent columns and backfill NULL state/anchor")
    ap.add_argument("--backup-taken", action="store_true", help="assert C13's backup_guardian.sh has run")
    args = ap.parse_args(argv[1:])
    if args.check == args.apply:
        raise SystemExit(f"FAIL-CLOSED ({WRITER}): exactly ONE of --check | --apply is required")
    if args.apply and not args.backup_taken:
        raise SystemExit(f"FAIL-CLOSED ({WRITER}): a live-store write owes C13 first — run "
                         f"`bash pipeline/backup_guardian.sh`, then pass --backup-taken")

    conn = _connect(DB_PATH)
    try:
        if args.check:
            state = _state(conn)
            print(json.dumps(state, indent=1, sort_keys=True))
            if state["columns_absent"] or state.get("state_null") or state.get("anchor_null"):
                print(f"OWED ({WRITER}): {len(state['columns_absent'])} column(s) absent, "
                      f"{state.get('state_null', '?')} NULL state(s), {state.get('anchor_null', '?')} NULL anchor(s) "
                      f"— the merge layer has no bytes behind it until --apply runs")
                return 2
            print(f"ok ({WRITER}): all {len(declared_columns())} supersede column(s) present, 0 NULL state/anchor")
            return 0
        added = _ensure_columns(conn)
        counts = _backfill(conn)
        conn.commit()
        # THE PROOF, not the narration (C16 / R5 2026-11-19): re-read through the SAME reading `--check` uses and
        # refuse if the bytes on disk do not say what this run claims to have written. A migration that printed
        # `ok` over a half-applied store would leave the merge layer with no bytes behind it (D-3034) while the
        # operator believed otherwise — the one failure this instrument exists to make impossible.
        state = _state(conn)
        faults: list[str] = []
        if state["columns_absent"]:
            faults.append(f"{len(state['columns_absent'])} declared column(s) still absent "
                          f"{state['columns_absent']} after ALTER TABLE")
        if state.get("state_null"):
            faults.append(f"{state['state_null']} row(s) still carry a NULL supersede_state")
        if state.get("anchor_null"):
            faults.append(f"{state['anchor_null']} row(s) still carry a NULL provenance_anchor")
        if faults:
            print(f"FAIL-CLOSED ({WRITER}): the write did NOT land, though it was attempted — "
                  + "; ".join(faults), file=sys.stderr)
            print(json.dumps(state, indent=1, sort_keys=True), file=sys.stderr)
            return 3
        print(f"ok ({WRITER}): added {added or 'nothing'} | backfilled {counts['filled']} row(s) "
              f"({counts['unanchored']} without a resolvable book) | PROVED by re-read")
        print(json.dumps(state, indent=1, sort_keys=True))
        return 0
    finally:
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
