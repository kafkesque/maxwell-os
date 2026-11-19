#!/usr/bin/env python3
"""pipeline/stage6_supersede.py — T-392/D-3473 layer 2: THE SUPERSEDE STAMP, one home, outside the orchestrator.

WHY THIS IS A SEPARATE MODULE (T-221/BUG-1492 method, not a preference). `pipeline/stage6_commit.py` carried
97,571 bytes against the R5 deep tier's 100,000-byte cap. Adding the supersede stamp to it inline took it to
101,856 — past the cap — and `scripts/check_review_class.py` refused the commit, because a module over the cap
must be DECLARED `whole_file_infeasible` with a cause that is true, and stage6_commit's declared cause is
`draw_measured`, not `cap`. The file already records this exact repair for the type_body pair ("moved to its own
module so THIS file could return under the 100,000-byte R5 cap (BUG-1492)"), so the same method applies here
rather than a 1,856-byte comment amputation that would delete the WHY this repo treats as load-bearing.

WHAT LIVES HERE. Two functions and nothing else, because they are ONE act in two halves: read the stored stamp
before an `INSERT OR REPLACE`, then write the stamp back after it. `INSERT OR REPLACE` DELETES the row and inserts
a new one, so every column not named in the INSERT returns to its default — without the read-back a re-commit
would silently launder a RETIRED row back into the served population (the BUG-195 class, one column over).

WHAT DOES NOT LIVE HERE. The state vocabulary, the column list and the anchor recipe are NOT re-implemented: they
come from `config/supersede_merge.yaml` through `pipeline.supersede_merge` (C12/C21). `identity_key` is
deliberately NOT imported anywhere in this path — S6 writes by `fb_id`, the key is minted by the merge layer, and
importing it here would be a second, unused spelling of the same rule (C19).

WHY THE CALLER PASSES A STRING, NOT A RECORD. `prior_stamp`/`stamp` take the row's ALREADY-NORMALISED `fb_id`
(`_safe_str(fb_id(fb))` at the call site) so this module imports nothing from `stage6_commit` — a module that
imports its own caller is a cycle, and the pair would then have been unmovable.
"""
from __future__ import annotations

import json
import sqlite3

from pipeline.supersede_merge import provenance_anchor

#: The five columns this module reads and writes, in ONE place so the SELECT, the UPDATE and any reader agree.
STAMP_COLUMNS: tuple[str, ...] = ("supersede_state", "generation", "superseded_by", "superseded_at",
                                  "provenance_anchor")


class SupersedeStampError(RuntimeError):
    """The stamp UPDATE did not affect exactly one row, so the row it claims to describe is not the row it hit."""


def prior_stamp(conn: sqlite3.Connection, fb_id_value: str) -> dict | None:
    """Return the stored supersede stamp for `fb_id_value`, or None when no such row exists.

    WHY THIS READS BEFORE THE REPLACE (T-392/D-3473 layer 2). `INSERT OR REPLACE` DELETES the row and inserts a
    new one, so every column not named in the INSERT returns to its default. Without this read a re-commit would
    silently launder a RETIRED row back into the served population — the same class as BUG-195, one column over.

    A store whose columns are absent is a FAIL-CLOSED error, not a `None`: returning None would mean "no prior
    row", which is indistinguishable from "this store cannot answer", and the caller would then write a served
    stamp over a retired one (C16).
    """
    try:
        row = conn.execute(
            f"SELECT {', '.join(STAMP_COLUMNS)} FROM fbs WHERE fb_id = ?", (fb_id_value,)).fetchone()
    except sqlite3.Error as exc:  # the whole family (DatabaseError, IntegrityError, ...), not one member
        raise RuntimeError(
            f"stage6_supersede: the supersede columns are absent from this store ({exc}) - ensure_schema() must run "
            f"before the first commit so config/supersede_merge.yaml's columns exist (C16, fail closed)") from exc
    if not row:
        return None
    return dict(zip(STAMP_COLUMNS, row, strict=True))


def _verify(conn: sqlite3.Connection, fb_id_value: str, expected: dict, which: str) -> None:
    """RE-READ the row and prove it carries what this call just wrote (the record class, C16).

    WHY A READ-BACK AND NOT JUST `rowcount` (R5 2026-11-19, and the commit rail's own declared rule): a stamp is
    a record that is READ LATER — `prior_stamp` refuses a re-write because of it — so "the UPDATE reported one
    row" is a claim about the STATEMENT, not about the ROW. rowcount proves a row was touched; only the read proves
    which values it now holds. The gap is not academic: any trigger, ON CONFLICT clause or later refactor that
    coerces the cell leaves rowcount at 1 and the record wrong, and the writer would go on trusting it.
    """
    row = conn.execute(f"SELECT {', '.join(STAMP_COLUMNS)} FROM fbs WHERE fb_id = ?", (fb_id_value,)).fetchone()
    if row is None:
        raise SupersedeStampError(
            f"stage6_supersede.stamp({which}): fb_id {fb_id_value!r} is GONE after the stamp — the write and the "
            f"read disagree about whether this row exists (C16)")
    got = dict(zip(STAMP_COLUMNS, row, strict=True))
    wrong = {c: {"wrote": expected[c], "read": got[c]} for c in STAMP_COLUMNS if got[c] != expected[c]}
    if wrong:
        raise SupersedeStampError(
            f"stage6_supersede.stamp({which}): the row did not keep what was written for fb_id {fb_id_value!r}: "
            f"{wrong} — a stamp that silently differs from the intent is a corrupt retirement record (C16)")


def stamp(conn: sqlite3.Connection, fb_id_value: str, fb: dict, prior: dict | None) -> None:
    """Write the row's generation, state and provenance anchor AFTER the insert (T-392).

    A re-commit carries the PRIOR state forward — a retired row cannot be un-retired by re-writing its own bytes.
    A first commit takes the declared initial state and generation 1. The anchor is (book, excerpt digest), so a
    re-converted book's rows are retireable BY ANCHOR with nothing matched on wording (D-3476 tier 3).

    `prior['provenance_anchor'] or anchor_json`: a row that carries no anchor yet is GIVEN one, but a row that
    already has one keeps it. Re-anchoring a served row on every re-commit would move the thing retirement is
    keyed on, which is the one mutation retirement cannot survive.
    """
    anchor_json = json.dumps(provenance_anchor(fb), sort_keys=True)
    if prior is None:
        cur = conn.execute(
            "UPDATE fbs SET generation = COALESCE(generation, 1), "
            "supersede_state = COALESCE(supersede_state, 'served'), provenance_anchor = ? WHERE fb_id = ?",
            (anchor_json, fb_id_value))
        if cur.rowcount != 1:
            raise SupersedeStampError(
                f"stage6_supersede.stamp: the first-commit stamp touched {cur.rowcount} row(s) for fb_id "
                f"{fb_id_value!r}, not 1 — the row this stamp describes is not the row it hit (C16)")
        _verify(conn, fb_id_value, {"supersede_state": "served", "generation": 1, "superseded_by": None,
                                   "superseded_at": None, "provenance_anchor": anchor_json}, "first-commit")
        return
    #: THE SET LIST AND THE PARAMETERS COME FROM ONE ORDER (STAMP_COLUMNS), never two. MEASURED 2026-11-19: the
    #: first cut emitted `SET supersede_state = ?, generation = ?` while passing (generation, state), so a re-commit
    #: wrote state=1 and generation='served' — a silent swap that no layer parse would catch and that a smoke test
    #: caught instantly. Deriving both sides from the tuple is the whole point of declaring it.
    values = {"supersede_state": prior.get("supersede_state"),
              "generation": prior.get("generation"),
              "superseded_by": prior.get("superseded_by"),
              "superseded_at": prior.get("superseded_at"),
              "provenance_anchor": prior.get("provenance_anchor") or anchor_json}
    cur = conn.execute(
        f"UPDATE fbs SET {', '.join(c + ' = ?' for c in STAMP_COLUMNS)} WHERE fb_id = ?",
        (*[values[c] for c in STAMP_COLUMNS], fb_id_value))
    if cur.rowcount != 1:
        raise SupersedeStampError(
            f"stage6_supersede.stamp: the carry-forward stamp touched {cur.rowcount} row(s) for fb_id "
            f"{fb_id_value!r}, not 1 — a stamp that hits no row is a silent non-write, and a stamp that hits two "
            f"is worse (C16)")
    _verify(conn, fb_id_value, values, "carry-forward")
