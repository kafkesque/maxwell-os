#!/usr/bin/env python3
"""pipeline/edition_merge.py — classify what a re-run WOULD do to a stored claim, before anything is written.

WHY THIS MODULE EXISTS (BUG-1622, D-3604). `fb_id` is `sha256(name|definition)` and the primary key of `fbs` is
GLOBAL, so a re-run does not add a second edition beside the first: every claim that survives a re-cut lands on the
SAME row, and the S6 write (`INSERT OR REPLACE`) carries the new record over the old one without asking whether it is
stronger. A served PASS row can therefore be replaced by a QUARANTINE row, silently, with no receipt.

So the merge is classified BEFORE it happens, one of five ways, and the action for each is DECLARED in
`config/serving_gate.yaml#edition_merge` rather than invented here:
    new                -> insert   (the only class that is growth)
    unchanged          -> skip
    strengthened       -> write
    weakened           -> HOLD     (owner word 2026-11-19: "weakened: always hold")
    provenance_changed -> write, naming the witness delta

WHAT THIS MODULE IS NOT. It is not the writer, and it does not open a write connection: it answers "what would the
five classes be" for a candidate S5 checkpoint against the live store. The enforcement of the decision belongs to the
S6 path, which is a separate act (BUG-1622's cap note: stage6_commit.py is 144 bytes under the 100,000-char rail cap,
so the policy cannot be added there in place).

THE LADDERS ARE NEVER RESTATED HERE (C21/D-3604): label and rating strength come from `pipeline.serving_gate`, which
reads them from the one declared block. A second ordering would let the two disagree about what "stronger" means.
"""
from __future__ import annotations

import json
import sqlite3
from typing import Any

from pipeline.serving_gate import factual_check, label_rank, load_label_config, rating_rank

#: The five classes. Named here as constants because they are compared in code; the ACTIONS are declared in config.
NEW = "new"
UNCHANGED = "unchanged"
STRENGTHENED = "strengthened"
WEAKENED = "weakened"
PROVENANCE_CHANGED = "provenance_changed"

CLASSES: tuple[str, ...] = (NEW, UNCHANGED, STRENGTHENED, WEAKENED, PROVENANCE_CHANGED)

#: The cells that make up a record's PROVENANCE. A change in any of them moves the witness set without changing the
#: claim, which is why it is its own class and not a form of "strengthened".
PROVENANCE_CELLS: tuple[str, ...] = ("source_ids", "source_books", "domains")

# ── D-3118 Phase B (deterministic half) — dispositions for a REWORDED body ──────────────────────
# A reworded body is the SAME concept under a DIFFERENT fb_id (fb_id is definition-sensitive,
# D-2949/D-3106). The five classes above are keyed on `fb_id`, so a reworded body falls through
# `classify` as `new`. These three dispositions are what a reworded body becomes INSTEAD of `new`,
# and NONE of them inserts a row (D-3621 #4: the reworded body must route to unchanged/provenance,
# never fall through to new; D-2933 rule V: a commit never rewrites an existing row's body).
CONCEPT_SKIP = "concept_skip"
CONCEPT_HOLD = "concept_hold"
CONCEPT_SUPERSEDE_REVIEW = "concept_supersede_review"

REWORDED_DISPOSITIONS: tuple[str, ...] = (CONCEPT_SKIP, CONCEPT_HOLD, CONCEPT_SUPERSEDE_REVIEW)


def classify_reworded(
    incoming: dict[str, Any],
    incumbent: dict[str, Any],
    lab_cfg: dict[str, Any] | None = None,
    provenance_cells: tuple[str, ...] = PROVENANCE_CELLS,
) -> tuple[str, str]:
    """Classify a REWORDED body (same concept_key, different fb_id) against its stored incumbent.

    This is the deterministic half of D-3118 Phase B: no embeddings, no threshold, no LLM. The
    five-class `classify` still decides WHAT the reworded body is relative to the incumbent, but the
    ACTION differs because the write is keyed on fb_id and a reworded body has a NEW fb_id — writing
    it would INSERT a second row for a concept the store already holds (BUG-1689). The mapping:

        weakened            -> CONCEPT_HOLD            (owner word: "weakened: always hold")
        unchanged           -> CONCEPT_SKIP            (decode noise; the incumbent already says this)
        strengthened        -> CONCEPT_SUPERSEDE_REVIEW (the rerun knows MORE: a supersession, which a
                              commit may not act on — D-2933 rule V — so it is an owner call)
        provenance_changed  -> CONCEPT_SUPERSEDE_REVIEW (the witness moved on a reworded body: same
                              owner-call class, because provenance cannot be rewritten at commit)

    `new` is unreachable here (an incumbent is supplied). Returns (disposition, detail) where detail
    names the axis that decided it, so a receipt can say WHY (C16).
    """
    cls, detail = classify(incoming, incumbent, lab_cfg, provenance_cells)
    if cls == WEAKENED:
        return CONCEPT_HOLD, detail
    if cls == UNCHANGED:
        return CONCEPT_SKIP, detail
    # strengthened or provenance_changed: both are "the same concept, but the rerun says MORE or
    # DIFFERENTLY" — a supersession the commit may not carry out on its own (D-2933 rule V).
    return CONCEPT_SUPERSEDE_REVIEW, detail


def _as_list(value: object) -> list[str]:
    """A stored JSON list cell as a list of strings; anything unreadable is EMPTY, never guessed."""
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except json.JSONDecodeError:
            return []
    if not isinstance(value, list):
        return []
    return [str(v) for v in value]


def _factual_passed(row: dict[str, Any]) -> bool:
    """Did the factual check pass? Absent record = False (fail-closed, C16)."""
    check = factual_check(row.get("verification_results"))
    return bool(isinstance(check, dict) and check.get("passed"))


def strength(row: dict[str, Any], lab_cfg: dict[str, Any] | None = None) -> tuple[int, int, int]:
    """A record's strength as (label rank, rating rank, factual pass) - all three, LOWEST is strongest.

    WHY THREE AND NOT ONE. The three axes are not interchangeable: a row can gain a stronger label while losing its
    factual check, and calling that "strengthened" would be the same class of error as comparing a composite to a
    count. The tuple is compared lexicographically, label FIRST, because the label is the published claim about the
    record (D274a's axis), with the rating and the boolean as its inputs.
    """
    cfg = lab_cfg if lab_cfg is not None else load_label_config()
    rating = "weak"
    raw = row.get("isor")
    if isinstance(raw, dict):
        rating = str(raw.get("rating") or "weak")
    elif isinstance(raw, str):
        try:
            rating = str((json.loads(raw) or {}).get("rating") or "weak")
        except json.JSONDecodeError:
            rating = "weak"
    return (label_rank(row.get("epistemic_status"), cfg), rating_rank(rating), 0 if _factual_passed(row) else 1)


def provenance(
    row: dict[str, Any],
    cells: tuple[str, ...] = PROVENANCE_CELLS,
) -> tuple[frozenset[str], ...]:
    """The witness set as one SET per cell - order in a JSON list is not a fact about the evidence.

    `cells` exists because a witness can only be said to have MOVED in a write that carries the witness (D-3605).
    MEASURED 2026-11-19 on the run that built the store: 1,235 rows differ in source_ids/source_books/domains while
    the verification-scoped writer carries NONE of those columns, so a receipt saying "witness moved: source_ids"
    would describe a write the writer never makes - the instrument claiming more than it can see (D-3273). The
    caller therefore passes only the provenance cells inside its declared WRITE SET; an empty tuple makes the
    question unanswerable, and `classify` then reports UNCHANGED rather than inventing a move.
    """
    return tuple(frozenset(_as_list(row.get(cell))) for cell in cells)


def classify(
    incoming: dict[str, Any],
    stored: dict[str, Any] | None,
    lab_cfg: dict[str, Any] | None = None,
    provenance_cells: tuple[str, ...] = PROVENANCE_CELLS,
) -> tuple[str, str]:
    """Classify ONE incoming claim against what the store already holds.

    ORDER OF THE QUESTIONS MATTERS, and this is the order:
      1. no stored row                     -> NEW        (the only class that is growth)
      2. incoming is WEAKER on any axis    -> WEAKENED   (checked BEFORE "unchanged", so a row that is both weaker and
                                                         differently-sourced can never be waved through as provenance)
      3. incoming is STRONGER and not weaker -> STRENGTHENED
      4. strength identical, provenance differs -> PROVENANCE_CHANGED
      5. otherwise                         -> UNCHANGED

    WHY (2) OUTRANKS (4). A re-run that loses a source AND reports a weaker record is the exact shape the owner ruled
    on: the discovery may not be acted on by replacing the row. Ranking provenance first would have let it through.

    Args:
        incoming: the candidate row (from an S5 checkpoint).
        stored: the row the store holds under the same fb_id, or None.
        lab_cfg: the declared label ontology (loaded once by the caller when classifying many rows).
        provenance_cells: the provenance cells the CALLER'S WRITE SET actually carries (D-3605). Defaults to all
            three, which is what a full upsert writes; a verification-scoped writer passes the intersection with its
            own column list and may get an empty tuple, in which case a witness move is not observable and the row
            is UNCHANGED rather than falsely reported as PROVENANCE_CHANGED.

    Returns:
        (class, detail) where detail names the axis that decided it, so a receipt can say WHY.
    """
    if stored is None:
        return NEW, ""
    new_strength = strength(incoming, lab_cfg)
    old_strength = strength(stored, lab_cfg)
    if new_strength > old_strength:
        return WEAKENED, (f"strength {_fmt(old_strength)} -> {_fmt(new_strength)} "
                          f"(0 = strongest on each declared ladder)")
    if new_strength < old_strength:
        return STRENGTHENED, f"strength {_fmt(old_strength)} -> {_fmt(new_strength)}"
    if provenance_cells and provenance(incoming, provenance_cells) != provenance(stored, provenance_cells):
        moved = [cell for cell, a, b in zip(provenance_cells, provenance(incoming, provenance_cells),
                                            provenance(stored, provenance_cells), strict=True) if a != b]
        return PROVENANCE_CHANGED, "witness moved: " + ", ".join(moved)
    return UNCHANGED, ""


def _fmt(rank: tuple[int, int, int]) -> str:
    """Render a strength tuple readably for a receipt."""
    return f"(label={rank[0]}, rating={rank[1]}, pass_rank={rank[2]})"


def read_stored(conn: sqlite3.Connection, ids: list[str], table: str = "fbs") -> dict[str, dict[str, Any]]:
    """Fetch the stored rows for these fb_ids, keyed by id. Read-only by contract; the caller opens `mode=ro`.

    Chunked because SQLite's bound-parameter ceiling is 999 by default and a full re-cut exceeds it - a chunking bug
    here would silently compare only the first 999 claims and report the rest as NEW, which is the defect this module
    exists to prevent (a shrunken population that reads as growth).
    """
    out: dict[str, dict[str, Any]] = {}
    if not ids:
        return out
    conn.row_factory = sqlite3.Row
    for start in range(0, len(ids), 500):
        chunk = ids[start:start + 500]
        placeholders = ",".join("?" for _ in chunk)
        for row in conn.execute(f"SELECT * FROM {table} WHERE fb_id IN ({placeholders})", chunk):
            out[str(row["fb_id"])] = dict(row)
    return out


def tally(pairs: list[tuple[str, str]]) -> dict[str, int]:
    """Count classifications, keeping every class present (a class with zero rows is still a fact)."""
    counts = {cls: 0 for cls in CLASSES}
    for cls, _detail in pairs:
        counts[cls] = counts.get(cls, 0) + 1
    return counts
