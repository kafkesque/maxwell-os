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
  5. A SET IS NOT A SCALAR (BUG-1735, MEASURED 284/284). An over-cap cluster re-cuts into 2-3 successor parts, so
     `superseded_by` holds the DECISIVE successor and the FULL set must be named by the caller and recorded in the
     receipt. A receipt that carries only the decisive pointer certifies a truth the row does not have. Refused when
     the target names no set, when the decisive pointer is not a member of it, or when a member is not a served
     committed row (a dead pointer inside the set is still dead).
  6. A POINTER MUST POINT AT THE CONCEPT, NOT MERELY AT A ROW (BUG-1735). The decisive successor must carry a
     POSITIVE evidence overlap with the retired row, as measured by the declared instrument
     (`config/supersede_merge.yaml#supersede.successor.instrument`). A zero-overlap pointer is a dangling pointer of
     the subtler kind that a referential-integrity check cannot see. The requirement itself is DERIVED from the
     declaration (`refuse_zero_overlap` / `full_set_recorded_in`), never restated here — and the receipt records
     which instrument produced the numbers, so a hand-typed set is not indistinguishable from a measured one.
"""
from __future__ import annotations

import json
import sqlite3
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from pipeline.io_guard import safe_write
from pipeline.supersede_merge import (
    STATE_SERVED,
    STATE_SUPERSEDED,
    declared_states,
    successor_contract,
)

ROOT = Path(__file__).resolve().parent.parent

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
    successor_sets: Mapping[str, Sequence[str]] | None = None,
    overlap: Mapping[str, Mapping[str, float]] | None = None,
    evidence_source: str | None = None,
) -> dict[str, Any]:
    """Move every target row to `state`, then prove by READ-BACK that each row carries what was written.

    ALL-OR-NOTHING. Every refusal is evaluated against the store BEFORE the first UPDATE, and the writes then run in
    one transaction that is rolled back on any error. A partial retirement is worse than none: it is a corpus whose
    served population depends on where a loop crashed.

    `at` is REQUIRED and supplied by the caller, not read from the clock here — a receipt whose timestamp this module
    invented would differ between a dry run and the real one, and the receipt is the artifact a later audit reads.

    `successor_sets` / `overlap` / `evidence_source` carry the BUG-1735 cardinality: the row keeps ONE decisive
    pointer, the receipt keeps the FULL set with per-successor overlap, and `evidence_source` names the instrument
    that measured those numbers. All three are read from the declaration in `config/supersede_merge.yaml#supersede
    .successor`, so the refusals below cannot drift from the contract that defines them (C21).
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

    #: ── BUG-1735: a SET is not a SCALAR — the decisive pointer AND the full set AND a measured overlap ────────
    contract = successor_contract()
    carry_full_set = str(contract.get("full_set_recorded_in") or "") == "receipt"
    refuse_zero = bool(contract.get("refuse_zero_overlap"))
    instrument = str(contract.get("instrument") or "")
    sets: dict[str, list[str]] = {str(k): [str(m) for m in (v or [])] for k, v in (successor_sets or {}).items()}
    overlaps: dict[str, dict[str, float]] = {
        str(k): {str(s): float(o) for s, o in (v or {}).items()} for k, v in (overlap or {}).items()}

    if state == STATE_SUPERSEDED and carry_full_set:
        no_set = sorted(k for k in wanted if not sets.get(k))
        if no_set:
            raise RetireRefused(
                f"retire_rows: {len(no_set)} row(s) name no FULL successor set: {no_set[:5]} — an over-cap cluster "
                f"re-cuts into 2-3 parts (MEASURED 284/284, BUG-1735), so a decisive pointer alone certifies a truth "
                f"the row does not have; pass successor_sets from {instrument or 'the declared instrument'}")
        off = sorted(k for k, v in wanted.items() if v is not None and v not in sets[k])
        if off:
            raise RetireRefused(
                f"retire_rows: the decisive successor is not a MEMBER of the set it is supposed to be decisive "
                f"within: {[(k, wanted[k]) for k in off[:5]]} — a pointer outside its own successor set is a claim "
                f"about a set that does not exist")
        for fb_id_value in sorted(sets):
            if fb_id_value not in wanted:
                raise RetireRefused(
                    f"retire_rows: successor_sets names {fb_id_value!r}, which is not a target of this retirement — "
                    f"a set with no row to certify is a set nothing can audit")
            for member in sets[fb_id_value]:
                member_row = _read(conn, member)
                if member_row is None:
                    raise RetireRefused(
                        f"retire_rows: fb_id {fb_id_value!r} names successor-set member {member!r}, which is not in "
                        f"the store — a set member that no row answers to is a provenance claim with no referent")
                if str(member_row["supersede_state"] or STATE_SERVED) != STATE_SERVED:
                    raise RetireRefused(
                        f"retire_rows: fb_id {fb_id_value!r} names successor-set member {member!r}, which is itself "
                        f"{member_row['supersede_state']!r} — a dead pointer is dead inside a set too")

    if state == STATE_SUPERSEDED and refuse_zero:
        unnamed = sorted(k for k in wanted if not overlaps.get(k))
        if unnamed:
            raise RetireRefused(
                f"retire_rows: {len(unnamed)} row(s) carry no evidence overlap: {unnamed[:5]} — `superseded` with an "
                f"unmeasured overlap is a pointer that points at a row, not at the concept (D-3640 cl.3, BUG-1735); "
                f"measure it with {instrument or 'the declared instrument'}")
        zero = sorted(k for k, pointer in wanted.items()
                      if pointer is not None and float(overlaps[k].get(str(pointer), 0.0)) <= 0.0)
        if zero:
            raise RetireRefused(
                f"retire_rows: the DECISIVE successor shares ZERO evidence with the retired row for {len(zero)} "
                f"row(s): {zero[:5]} — the concept did not survive in that successor, so the pointer is dangling in "
                f"the only way a foreign key cannot detect (BUG-1735)")
        stray = sorted(f"{k}->{s}" for k, per in overlaps.items() for s in per if k in sets and s not in sets[k])
        if stray:
            raise RetireRefused(
                f"retire_rows: an overlap names a row OUTSIDE the successor set it belongs to: {stray[:5]} — the "
                f"receipt would describe an overlap the set does not contain")

    if state == STATE_SUPERSEDED and instrument:
        source = str(evidence_source or "").strip()
        if not source:
            raise RetireRefused(
                f"retire_rows: `evidence_source` is required for a `superseded` retirement — the receipt must name "
                f"the instrument that measured the overlap ({instrument}), otherwise a hand-typed set and a measured "
                f"one are indistinguishable to the audit that reads the receipt")
        if not (ROOT / source).exists():
            raise RetireRefused(
                f"retire_rows: evidence_source {source!r} is not a file in this repository — the declared instrument "
                f"is {instrument!r}, and a receipt that names a producer nothing can run is a receipt with no author")

    #: ── THE WRITE: one SAVEPOINT, then a read-back of every row ────────────────────────────────────────────
    #: WHY A SAVEPOINT AND NOT `BEGIN` (MEASURED 2026-11-24 on the real writer). `insert_fb` leaves an implicit
    #: transaction open under Python's default isolation, so a bare `BEGIN IMMEDIATE` raises "cannot start a
    #: transaction within a transaction". The obvious repair — `conn.rollback()` on error — is WORSE, because it
    #: would also discard statements the CALLER had not yet committed. A savepoint undoes exactly this act.
    #: OWNERSHIP: this act commits only when it opened the transaction; a caller inside its own transaction keeps
    #: the boundary, because committing someone else's pending work is not a favour.
    receipt: dict[str, Any] = {"state": state, "reason": reason, "at": at, "retired": len(wanted),
                               "evidence_source": evidence_source,
                               "rows": [{"fb_id": k, "superseded_by": v,
                                         "was": rows[k]["supersede_state"] or STATE_SERVED,
                                         "successor_set": sets.get(k, []),
                                         "overlap": overlaps.get(k, {})}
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

