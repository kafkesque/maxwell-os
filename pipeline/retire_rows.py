#!/usr/bin/env python3
"""pipeline/retire_rows.py — BUG-1731 / D-3473: the ACT a declared retirement vocabulary was missing.

WHY THIS MODULE EXISTS (the defect it closes, MEASURED 2026-11-24). `config/supersede_merge.yaml#supersede`
declares a CLOSED vocabulary (`served`, `superseded`, `stale_source`), the columns exist on all 11,050 rows, a rail
(`scripts/check_supersede_merge.py`) is green, and `pipeline/stage6_commit.py:833` refuses to re-write a row out of a
retired state. Nothing in the tree could ever PUT a row into one:

    grep -rn "STATE_SUPERSEDED\\|STATE_STALE_SOURCE" --include=*.py .   ->  the two DEFINITIONS and no use
    grep -rn "plan_merge" --include=*.py .                              ->  supersede_merge.py and a READ-ONLY script

So the refusal guarded a state nothing could enter, and the rail's summary line ("every declaration wired") was a
claim wider than its instrument (D-3273). This module is the writer: ONE act, one home, declared columns only.

WHAT A RETIREMENT IS, AND IS NOT.
  * It is a STATE CHANGE on a row that stays in the store. Nothing is deleted — `pipeline/safe_delete.py` is the
    route for pipeline OUTPUT, and an FB row is knowledge, not output.
  * It is ONE-WAY by design. `stage6_commit.insert_fb` refuses to re-write a retired row, so an un-retire must be a
    separate, owner-worded act; offering one here would make the state machine reversible by whoever holds the key.
  * It is not a similarity judgement. WHICH row supersedes which is an INPUT to this module (`targets`), decided by
    the caller from measurement (identity key, anchor, or an explicit human ruling). This module never guesses a
    successor, because a guessed pointer is a false claim of provenance with a receipt attached.

THE FOUR REFUSALS THAT CARRY THE WEIGHT (each makes the act SMALLER, never larger):
  1. AN EMPTY LIST IS REFUSED. A retirement pass that retires nothing is indistinguishable from a pass whose filter
     matched nothing, and both look like success.
  2. A STATE OUTSIDE THE RETIRING SET IS REFUSED. `served` is not a retirement; a state the vocabulary does not
     declare is not a state. The set is DERIVED from `supersede_merge.declared_states()`, never restated (C21).
  3. A ROW THAT IS NOT CURRENTLY `served` IS REFUSED — including an absent one. This is what makes the act
     NON-IDEMPOTENT on purpose: a second run of the same list is a bug in the caller, and silently succeeding would
     hide it while moving `superseded_at` on rows that were already closed.
  4. THE POINTER MUST MATCH THE STATE. `superseded` means a later generation CARRIES the concept, so it requires a
     successor that exists and is itself served (a pointer to a retired row is a dead pointer). `stale_source` means
     nothing replaced it, so a successor is a contradiction.
"""
from __future__ import annotations

import json
import sqlite3
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from pipeline.io_guard import safe_write
from pipeline.supersede_merge import STATE_SERVED, declared_states

#: The columns this act writes, taken from the ONE declaration (config/supersede_merge.yaml#supersede.columns).
WRITE_COLUMNS: tuple[str, ...] = ("supersede_state", "superseded_by", "superseded_at")


class RetireRefused(RuntimeError):
    """The retirement was refused before any row moved, and the message names the reason and the row."""


def retiring_states() -> frozenset[str]:
    """Return the declared states that mean "this row has left the served population".

    DERIVED, not restated: `declared_states()` minus the declared initial state. A second spelling of the vocabulary
    here would be the C21 defect — two homes for one word, drifting one commit at a time.
    """
    return frozenset(declared_states() - {STATE_SERVED})


def _as_targets(targets: Sequence[str] | Mapping[str, str | None]) -> dict[str, str | None]:
    """Normalise the caller's targets to `{fb_id: successor_or_None}` and refuse a malformed list.

    A MAPPING carries a successor per row (the `superseded` case, where each old principle has its OWN replacement).
    A SEQUENCE carries none (the `stale_source` case, where nothing replaced the row). The two are not interchangeable
    and the state/pointer refusal below keeps a caller from pairing them wrongly.
    """
    if isinstance(targets, Mapping):
        pairs = [(str(k).strip(), (None if v is None else str(v).strip())) for k, v in targets.items()]
    elif isinstance(targets, Sequence) and not isinstance(targets, (str, bytes)):
        pairs = [(str(t).strip(), None) for t in targets]
    else:
        raise RetireRefused(f"retire_rows: targets must be a sequence of fb_ids or a mapping "
                            f"fb_id->successor, not {type(targets).__name__}")
    if not pairs:
        raise RetireRefused("retire_rows: an EMPTY target list is refused — a pass that retires nothing looks "
                            "exactly like a pass whose filter matched nothing (C16)")
    seen: set[str] = set()
    out: dict[str, str | None] = {}
    for fb_id, successor in pairs:
        if not fb_id:
            raise RetireRefused("retire_rows: a target carries an empty fb_id")
        if fb_id in seen:
            raise RetireRefused(f"retire_rows: fb_id {fb_id!r} appears twice in one list — one row, one outcome")
        seen.add(fb_id)
        out[fb_id] = successor
    return out


def _require_columns(conn: sqlite3.Connection) -> None:
    """Fail closed when the store cannot answer the question this act asks (C16, and the BUG-195 class)."""
    present = {row[1] for row in conn.execute("PRAGMA table_info(fbs)")}
    missing = sorted(set(WRITE_COLUMNS) - present)
    if missing:
        raise RetireRefused(
            f"retire_rows: the store has no {missing} column(s) — the supersede migration must run before any "
            f"retirement, or this act would write into a schema that cannot hold its own record (C16)")


def _read(conn: sqlite3.Connection, fb_id_value: str) -> dict[str, Any] | None:
    """Return the row's current retirement-relevant cells, or None when the row does not exist."""
    row = conn.execute(
        f"SELECT {', '.join(WRITE_COLUMNS)} FROM fbs WHERE fb_id = ?", (fb_id_value,)).fetchone()
    if row is None:
        return None
    return dict(zip(WRITE_COLUMNS, row, strict=True))


def retire(
    conn: sqlite3.Connection,
    targets: Sequence[str] | Mapping[str, str | None],
    *,
    state: str,
    reason: str,
    at: str,
    receipt_path: Path | str | None = None,
) -> dict[str, Any]:
    """Move every target row to `state`, then prove by READ-BACK that each row carries what was written.

    ALL-OR-NOTHING. Every refusal is evaluated against the store BEFORE the first UPDATE, and the writes then run in
    one transaction that is rolled back on any error. A partial retirement is worse than none: it is a corpus whose
    served population depends on where a loop crashed.

    `at` is REQUIRED and supplied by the caller, not read from the clock here — a receipt whose timestamp this module
    invented would differ between a dry run and the real one, and the receipt is the artifact a later audit reads.
    """
    if state not in retiring_states():
        raise RetireRefused(
            f"retire_rows: state {state!r} is not a RETIRING state — the declared retiring states are "
            f"{sorted(retiring_states())} (from config/supersede_merge.yaml#supersede.states, D-3473)")
    if not str(reason or "").strip():
        raise RetireRefused("retire_rows: every retirement carries a REASON — an unexplained state change is not a "
                            "record, it is a mystery with a timestamp")
    if not str(at or "").strip():
        raise RetireRefused("retire_rows: `at` is required (an explicit ISO timestamp); this act does not invent one")

    wanted = _as_targets(targets)
    _require_columns(conn)

    #: ── PRE-FLIGHT: every refusal, against the store, before a single row moves ──────────────────────────────
    rows: dict[str, dict[str, Any]] = {}
    for fb_id_value, successor in wanted.items():
        current = _read(conn, fb_id_value)
        if current is None:
            raise RetireRefused(
                f"retire_rows: fb_id {fb_id_value!r} is not in the store — a retirement of a row that does not "
                f"exist records an act that never happened (C16)")
        if str(current["supersede_state"] or STATE_SERVED) != STATE_SERVED:
            raise RetireRefused(
                f"retire_rows: fb_id {fb_id_value!r} is already {current['supersede_state']!r} "
                f"(superseded_by={current['superseded_by']!r}, at={current['superseded_at']!r}) — this act is "
                f"deliberately NOT idempotent, because a second run of the same list is a caller bug that a silent "
                f"success would hide while moving `superseded_at` on closed rows")
        if successor is not None:
            if successor == fb_id_value:
                raise RetireRefused(f"retire_rows: fb_id {fb_id_value!r} cannot supersede ITSELF")
            successor_row = _read(conn, successor)
            if successor_row is None:
                raise RetireRefused(
                    f"retire_rows: fb_id {fb_id_value!r} names successor {successor!r}, which is not in the store — "
                    f"a pointer to nothing is a provenance claim with no referent")
            if str(successor_row["supersede_state"] or STATE_SERVED) != STATE_SERVED:
                raise RetireRefused(
                    f"retire_rows: fb_id {fb_id_value!r} names successor {successor!r}, which is itself "
                    f"{successor_row['supersede_state']!r} — a pointer to a retired row is a DEAD pointer")
        rows[fb_id_value] = current

    #: the state/pointer agreement, checked once the shape of the whole list is known
    if state == "superseded":
        bare = sorted(k for k, v in wanted.items() if v is None)
        if bare:
            raise RetireRefused(
                f"retire_rows: state {state!r} means a later generation CARRIES the concept, so every target needs a "
                f"successor; {len(bare)} row(s) carry none: {bare[:5]} — use 'stale_source' for rows nothing replaced")
    else:
        pointed = sorted(k for k, v in wanted.items() if v is not None)
        if pointed:
            raise RetireRefused(
                f"retire_rows: state {state!r} means nothing replaced the row, so a successor is a contradiction; "
                f"{len(pointed)} row(s) carry one: {pointed[:5]} — use 'superseded' when a replacement exists")

    #: ── THE WRITE: one SAVEPOINT, then a read-back of every row ────────────────────────────────────────────
    #: WHY A SAVEPOINT AND NOT `BEGIN` (MEASURED 2026-11-24 on the real writer). `insert_fb` leaves an implicit
    #: transaction open under Python's default isolation, so a bare `BEGIN IMMEDIATE` raises "cannot start a
    #: transaction within a transaction". The obvious repair — `conn.rollback()` on error — is WORSE, because it
    #: would also discard statements the CALLER had not yet committed. A savepoint undoes exactly this act.
    #: OWNERSHIP: this act commits only when it opened the transaction; a caller inside its own transaction keeps
    #: the boundary, because committing someone else's pending work is not a favour.
    receipt: dict[str, Any] = {"state": state, "reason": reason, "at": at, "retired": len(wanted),
                               "rows": [{"fb_id": k, "superseded_by": v,
                                         "was": rows[k]["supersede_state"] or STATE_SERVED}
                                        for k, v in wanted.items()]}
    own_transaction = not conn.in_transaction
    conn.execute("SAVEPOINT retire_rows")
    try:
        for fb_id_value, successor in wanted.items():
            cur = conn.execute(
                f"UPDATE fbs SET {', '.join(c + ' = ?' for c in WRITE_COLUMNS)} WHERE fb_id = ? "
                f"AND (supersede_state IS NULL OR supersede_state = ?)",
                (state, successor, at, fb_id_value, STATE_SERVED))
            if cur.rowcount != 1:
                raise RetireRefused(
                    f"retire_rows: the UPDATE touched {cur.rowcount} row(s) for fb_id {fb_id_value!r}, not 1 — the "
                    f"row this receipt describes is not the row the statement hit (C16)")
        #: READ-BACK INSIDE THE SAVEPOINT: `rowcount` is a claim about the STATEMENT, and a receipt is read later.
        for fb_id_value, successor in wanted.items():
            after = _read(conn, fb_id_value)
            expected = {"supersede_state": state, "superseded_by": successor, "superseded_at": at}
            wrong = {c: {"wrote": expected[c], "read": after[c]} for c in WRITE_COLUMNS if after[c] != expected[c]}
            if wrong:
                raise RetireRefused(
                    f"retire_rows: fb_id {fb_id_value!r} did not keep what was written: {wrong} — a retirement "
                    f"record that silently differs from the intent is a corrupt state machine (C16)")
        conn.execute("RELEASE retire_rows")
        if own_transaction:
            conn.commit()
    except Exception:
        conn.execute("ROLLBACK TO retire_rows")
        conn.execute("RELEASE retire_rows")
        raise

    if receipt_path is not None:
        target = Path(receipt_path)
        body = json.dumps(receipt, indent=2, sort_keys=True) + "\n"
        safe_write(target, body)
        if target.read_text(encoding="utf-8") != body:
            raise RetireRefused(f"retire_rows: the receipt at {target} does not read back as written (C16)")
    return receipt

