#!/usr/bin/env python3
"""scripts/task_register.py - THE GOVERNED WRITE ROUTE for config/task_register.yaml (T-321, D-401).

THE HOLE THIS CLOSES (MEASURED 2026-11-02, not asserted). The register that moves every other row had no
declaration and no writer: config/artifact_ownership.yaml#artifacts carried 26 entries and this file was none of
them, and `grep -rn task_register scripts/` returned READERS only (gov_sync renders the faces FROM it;
check_decision_membership and resolve_route join against it) with zero writers. So every task closure in this
repo was written by a BESPOKE temp/ script that proved its own diff and left no rule behind - the register was
append-only in SPIRIT and unprotected in FACT, which is exactly the shape in which BUG-478 blanked 148 owner
cells.

WHAT THE DECLARATION ENFORCES, NOT THIS FILE. config/task_register.yaml is declared `mutability: append_only`
with `writer_of_record: scripts/task_register.py`. An append_only document may only be EXTENDED, so a row whose
`state` moves is a REWRITTEN RECORD and scripts/lib/write_guard.py#write_document REFUSES it for any other
writer (BUG-1149). This file is the one identity the declaration names, and the guard prints that exemption on
every write (D-2693/BUG-583). The remedy for "I need to write the register" is therefore this script, never a
scratch file in temp/.

WHAT *THIS* FILE ENFORCES (the guard cannot - it has no notion of a lifecycle):
  1. IDENTITY CELLS are FROZEN once a row exists (id, priority, mover, title, source). A closure that edits its
     own title is a different row wearing the same id.
  2. `state` moves ONLY along LIFECYCLE - open -> done. `rule` rows are standing rules and never close. A done
     row never reopens: reopening is a NEW task, because a row that can go back cannot be counted.
  3. A row that reaches `done` carries at least one closure RECEIPT (closed | done_at | closure_evidence |
     closed_by). MEASURED in the pre-image: 6 of 67 done rows carry none. They are REPORTED by --check and
     NEVER repaired here - a writer that invents a closure date for a row nobody dated fabricates history.
  4. No non-empty cell is BLANKED (the BUG-478 shape).
  5. `id` is unique and shaped T-<n>; every row carries the required cells.

WHAT IT REFUSES TO DO (stated, because an unstated scope reads as coverage): it does not choose a priority, a
mover, a gate or a date; it does not reopen a closed row; it does not delete a row (R-D410); it does not
re-render the document except through write_guard.canonical_text, whose width is DECLARED in
config/artifact_ownership.yaml#document_style (C12).

MODES
  --check              structural faults + the pre-existing closure-receipt debt + whether the file is still its
                       own canonical rendering. rc 0 clean / 1 fault (FAIL-CLOSED C16).
  --close T-n --evidence <text> [--by T-n] [--date YYYY-MM-DD] [--apply]
                       move ONE row open -> done, carrying its receipt. Without --apply it only plans and prints.
  --add <record.yaml> [--apply]
                       append ONE new row. Refuses a duplicate id, a state other than open, a missing cell.
  --reclass T-n --set CELL=VALUE --because <reason> [--apply]
                       re-assign ONE attribute (priority | mover) with a stated reason. The STATEMENT (id, title,
                       source) is never touched: a row may not rewrite what makes it that row. Added 2026-11-02
                       after the register's own audit caught T-323 filed mover: pipeline while its gate described an
                       OWNER judgement - a mis-classification that was PERMANENT while `mover` was classed as
                       identity, in a register whose whole purpose is accurate classification.
  --amend T-n --set CELL=VALUE [--set CELL=VALUE ...] --because <reason> [--apply]
                       NARROW a SET of cells as ONE ACT (gate | title | no_command_reason) so the row leaves the
                       birth gate's oracles with a STRICT SUBSET of its fault codes - the cell-mutability act
                       (T-353/D-3521), atomic since D-3546. `--set` may be repeated and the act is evaluated as a
                       WHOLE, so it is ORDER-FREE: this is what makes the one transition D-3544 mandates - a prose
                       gate becomes a gate NAMING an instrument, AND `no_command_reason` becomes
                       `instrument_missing` - expressible at all (BUG-1579 refused it in both single-cell orders).
                       The pre-image is journalled under `narrowed`, ONE entry per cell. A clean row, a blanking,
                       a fault that stays put, a fault introduced, or an act naming a non-narrowing cell is
                       REFUSED. This is the one lawful repair for the rows the birth gate froze (T-351 title,
                       T-353/T-354 gate) and for every row D-3544 obliges to name an instrument.
  --reclass T-n --set CELL=VALUE --because <reason> [--apply]
                       re-assign exactly ONE attribute; a repeated --set is REFUSED here, because two
                       classifications in one act would have to answer which of them the reason justifies.
  --selftest           known-answer controls over the pure parts: no disk write, no network, no LLM (BUG-492).
"""

from __future__ import annotations

import argparse
import datetime as _dt
import re
import subprocess
import sys
from collections.abc import Callable, Mapping
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from lib.write_guard import (  # noqa: E402 - D-401/I1 (C6: crash-safe write)
    OWNED_ANY,
    write_document,
)

WRITER = "scripts/task_register.py"
REGISTER = ROOT / "config" / "task_register.yaml"
ROWS_KEY = "tasks"
ID_KEY = "id"
STATE_KEY = "state"
UPDATED_KEY = "updated"
CLOSED_KEY = "closed"
EVIDENCE_KEY = "evidence"
DATE_FORMAT = "%Y-%m-%d"

#: The ONE home of the lifecycle. A state not named here does not exist; a move not named here does not happen.
LIFECYCLE: dict[str, tuple[str, ...]] = {"open": ("done",), "done": (), "rule": ()}
STATES: tuple[str, ...] = tuple(sorted(LIFECYCLE))
OPEN_STATE = "open"
DONE_STATE = "done"

#: MEASURED 2026-11-02: the register carries TWO id namespaces, not one - `T-<n>` for a task and `R-<n>` for a
#: STANDING RULE (`R-1`, state 'rule': "the user-facing faces are DERIVED, never hand-appended"). A single T-only
#: pattern would have failed the register's own rule row, so the pattern is the measured union, not the intent.
#: Cells that make a row the SAME row. They may never differ between the pre-image and the post-image.
#: CORRECTED 2026-11-02, hours after the first version, by the register's own audit (gov_sync face check): the first
#: set was (id, priority, mover, title, source) and it was WRONG on principle - `mover` names WHO CAN ADVANCE a task
#: and `priority` is its RANK, both of which legitimately change when a task is re-scoped (T-323 was filed mover:
#: pipeline and its own gate described an OWNER judgement). Freezing them made a mis-classification permanent in a
#: register whose whole purpose is accurate classification. The STATEMENT (id, title, source) is what makes a row
#: that row; the ATTRIBUTES may move - but only WITH a stated reason, so a re-label is never silent.
IDENTITY_CELLS: tuple[str, ...] = ("id", "title", "source")
ATTRIBUTE_CELLS: tuple[str, ...] = ("priority", "mover")
RECLASS_KEY = "reclassified"
#: THIRD CELL CLASS — NARROWING-ONLY (T-353/BUG-1318, the cell-mutability act). `gate` was neither identity
#: (frozen) nor attribute (reclassable), so no writer could amend the exact cell that carries the owner-gate
#: fault the birth gate now refuses; `title` is identity-frozen, but a title that restates a measured count is
#: the T-351 fault, and "frozen" must not mean "permanently illegal on a face". ONE mechanism serves both — a
#: NARROWING amendment: the new value must leave the row with a STRICT SUBSET of its mint-hygiene fault CODES
#: (measured by gov_sync.task_faults_coded, the ONE oracle), the pre-image is journalled under `narrowed`, and
#: nothing is blanked. A narrowing that removes no fault, adds one, or touches a clean cell is refused. `id` and
#: `source` stay frozen: no fault code is narrowable on them (see amend_row).
#: THIRD MEMBER, AND IT CLOSES A DEAD END MEASURED 2026-11-15 (D-3521). `no_command_reason` is neither identity
#: nor attribute and belonged to NO class, so the ONE repair the decidability birth gate demands - "name a command,
#: or declare one of the three reasons" - had no governed route: the declaration could be made only by editing the
#: YAML by hand. MEASURED consequence: 32 of the 94 undecidable live rows were born AFTER the birth gate landed
#: (2026-11-09), i.e. written AROUND a gate nobody could satisfy; the debt went 61 -> 94 against a SHRINK-ONLY
#: ceiling of 61, so the ceiling became unsatisfiable by any lawful act. A gate whose only repair route is the
#: editor teaches the editor. The cell joins the SAME narrowing mechanism, with the same three refusals: the new
#: value must leave a STRICT SUBSET of the row's fault codes, the pre-image is journalled under `narrowed`, and
#: nothing is blanked.
NARROW_CELLS: tuple[str, ...] = ("gate", "title", "no_command_reason")
NARROW_KEY = "narrowed"
#: THE DECIDABILITY FAULT CODE, and it is a CODE rather than a message because narrowing compares SETS (D-3359).
#: The RULE is not restated here: `lib.decidability.reason_faults` is the one home (C12/T-425), and this module
#: only asks it a yes/no question and attaches the label the rail already prints. Namespaced like the rail's own
#: codes so the two readings join without a translation table.
UNDECIDABLE_CODE = "undecidable.no_command"
#: The rail's SECOND undecidable arm, reachable by the REPAIR route only (D-3545/BUG-1578): a gate that names a
#: command the tree does not HOLD. It cannot live in the birth oracle (D-3410 forbids I/O there), so before this it
#: existed only at the rail - and a row whose ONLY fault was a dead target therefore carried no code the amend route
#: could see, which made every row D-3544 requires to name a not-yet-written instrument UNREPAIRABLE.
INSTRUMENT_ABSENT_CODE = "undecidable.instrument_absent"


def _decidability_codes(record: dict, exists: Callable[[str], bool] | None = None) -> set[str]:
    """The decidability FAULT CODES for one record, from the ONE pure predicate (C12; no I/O, D-3410).

    Asked through `lib.decidability.reason_faults` so the narrowing route and the birth gate can never disagree
    about what "undecidable" means - which is exactly how this cell class became a dead end: the birth gate asked
    a question that no repair route ever asked, so a row could be refused forever and amended never.
    """
    from lib.decidability import (  # noqa: PLC0415 - one home for the rule
        absent_targets,
        reason_faults,
    )

    codes = {UNDECIDABLE_CODE} if reason_faults(record) else set()
    #: THE ARM THE AMEND ROUTE COULD NOT SEE (D-3545). `reason_faults` is SYNTAX ONLY by design (D-3410), so a gate
    #: naming a DEAD command is fault-free there and the rail's own `undecidable.instrument_absent` had no pure
    #: counterpart - the row was undecidable at the rail and clean at the writer, and "a clean cell is a rewrite"
    #: closed the only route that could repair it. The oracle is INJECTED so this file stays testable without a tree
    #: and so the birth gate still cannot look.
    if exists is not None and absent_targets(record.get("gate"), exists) and not _declares_its_instrument(record):
        codes.add(INSTRUMENT_ABSENT_CODE)
    return codes


def _declares_its_instrument(record: dict) -> bool:
    """True when the row LAWFULLY declares a missing instrument: a subject-bearing `instrument_missing`.

    This is the amend route's mirror of the rail's `declared.instrument_missing` arm, and the mirroring is the whole
    point (C12): the rail reads that shape as a TERMINAL, accepted state, so the writer must not call it a fault -
    otherwise declaring an instrument nobody has written yet would be refused as "narrows nothing", which is exactly
    what D-3544's mandated form would then be unable to reach. Absence is a fault only when it is UNDECLARED.
    """
    from lib.decidability import (  # noqa: PLC0415 - one home for the rule
        NEEDS_SUBJECT,
        names_command,
    )

    return str(record.get("no_command_reason") or "") in NEEDS_SUBJECT and names_command(record.get("gate"))
#: REQUIRED is not FROZEN: a row must CARRY these from birth, while only IDENTITY_CELLS may never move.
REQUIRED_CELLS: tuple[str, ...] = IDENTITY_CELLS + ATTRIBUTE_CELLS + (STATE_KEY,)

#: Any ONE of these makes a closure attributable. An empty tuple here would let "done" mean "nobody knows".
CLOSURE_RECEIPTS: tuple[str, ...] = (CLOSED_KEY, "done_at", "closure_evidence", "closed_by")

ID_PATTERN = re.compile(r"^(T|R)-\d+$")
TASK_ID_PATTERN = re.compile(r"^T-\d+$")


def load(path: Path = REGISTER) -> dict:
    """Read the register. A register that does not parse is a register no rule can be stated about (C16)."""
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get(ROWS_KEY), list):
        raise SystemExit("FAIL-CLOSED (C16): " + path.name + " has no '" + ROWS_KEY + "' list")
    return data


def rows(doc: dict) -> list[dict]:
    """The rows, and only the rows. A non-mapping row is reported by faults() rather than guessed at."""
    return [r for r in doc.get(ROWS_KEY) or [] if isinstance(r, dict)]


def faults(doc: dict) -> list[str]:
    """Structural legality of the whole document. Pure: no disk, no clock - so --check and --selftest agree."""
    out: list[str] = []
    raw = doc.get(ROWS_KEY)
    if not isinstance(raw, list):
        return ["'" + ROWS_KEY + "' is not a list"]
    seen: dict[str, int] = {}
    for i, row in enumerate(raw, start=1):
        if not isinstance(row, dict):
            out.append("row #" + str(i) + ": not a mapping, so no cell can be read")
            continue
        tid = str(row.get(ID_KEY) or "")
        where = tid or ("row #" + str(i))
        if not ID_PATTERN.match(tid):
            out.append(where + ": id is not shaped T-<n>")
        elif tid in seen:
            out.append(
                where
                + ": DUPLICATE id (first seen at row #"
                + str(seen[tid])
                + ") - one task, one row"
            )
        else:
            seen[tid] = i
        for cell in REQUIRED_CELLS:
            if not row.get(cell):
                out.append(where + ": required cell '" + cell + "' is missing or empty")
        state = str(row.get(STATE_KEY) or "")
        if state and state not in STATES:
            out.append(where + ": state '" + state + "' is not one of " + ", ".join(STATES))
    return out


def closure_debt(doc: dict) -> list[str]:
    """Done rows that carry NO receipt. REPORTED, never repaired: the pre-image is history, not a draft."""
    return [
        str(r.get(ID_KEY))
        for r in rows(doc)
        if str(r.get(STATE_KEY) or "") == DONE_STATE
        and not any(r.get(cell) for cell in CLOSURE_RECEIPTS)
    ]


def blanked_cells(before: dict, after: dict) -> list[str]:
    """The BUG-478 shape: a cell that had a value and no longer does. Compared cell by cell, both directions."""
    out: list[str] = []
    for cell, old in before.items():
        if old in (None, "", [], {}):
            continue
        if not after.get(cell):
            out.append(cell)
    return out


def transition_faults(before: dict, after: dict) -> list[str]:
    """The lifecycle rule for ONE row, as a pure function. Both directions are checked, always."""
    out: list[str] = []
    tid = str(before.get(ID_KEY) or "<no id>")
    moved = [c for c in IDENTITY_CELLS if before.get(c) != after.get(c)]
    if moved:
        out.append(
            tid
            + ": IDENTITY cell(s) changed "
            + ", ".join(moved)
            + " - a row may not rewrite what makes "
            "it that row; close it and open a new task instead"
        )
    reclassed = [c for c in ATTRIBUTE_CELLS if before.get(c) != after.get(c)]
    if reclassed and not after.get(RECLASS_KEY):
        out.append(
            tid
            + ": attribute(s) "
            + ", ".join(reclassed)
            + " moved with NO '"
            + RECLASS_KEY
            + "' note - a re-label without a reason is a silent rewrite of what the task IS"
        )
    blanked = blanked_cells(before, after)
    if blanked:
        out.append(
            tid
            + ": cell(s) BLANKED "
            + ", ".join(blanked)
            + " - the BUG-478 shape; an existing value is "
            "never emptied by a writer"
        )
    src = str(before.get(STATE_KEY) or "")
    dst = str(after.get(STATE_KEY) or "")
    if src != dst:
        if src not in LIFECYCLE:
            out.append(tid + ": unknown source state '" + src + "'")
        elif dst not in LIFECYCLE[src]:
            out.append(
                tid
                + ": state '"
                + src
                + "' -> '"
                + dst
                + "' is NOT a legal move (legal: "
                + (
                    ", ".join("'" + s + "' -> '" + d + "'" for s in LIFECYCLE for d in LIFECYCLE[s])
                    or "none"
                )
                + "); a closed row does not reopen - that is a NEW task"
            )
    if dst == DONE_STATE and not any(after.get(cell) for cell in CLOSURE_RECEIPTS):
        out.append(
            tid
            + ": reaches '"
            + DONE_STATE
            + "' with NO closure receipt; at least one of "
            + ", ".join(CLOSURE_RECEIPTS)
            + " must carry WHY it closed"
        )
    return out


def close_row(
    doc: dict, tid: str, evidence: str, by: str | None, date: str
) -> tuple[dict, list[str]]:
    """Move ONE row open -> done, carrying its receipt. Returns the new document and the faults, never a guess."""
    out: list[str] = []
    targets = [r for r in rows(doc) if str(r.get(ID_KEY)) == tid]
    if not targets:
        return doc, [tid + ": no such task - a closure that names no row closes nothing"]
    if len(targets) > 1:
        return doc, [
            tid + ": " + str(len(targets)) + " rows carry this id; fix the duplicate before closing"
        ]
    pre = dict(targets[0])
    post = dict(pre)
    post[STATE_KEY] = DONE_STATE
    post[CLOSED_KEY] = date
    post["closure_evidence"] = evidence
    if by:
        post["closed_by"] = by
    faults_here = transition_faults(pre, post)
    if faults_here:
        return doc, faults_here
    new_rows = [post if str(r.get(ID_KEY)) == tid else r for r in doc[ROWS_KEY]]
    new_doc = dict(doc)
    new_doc[ROWS_KEY] = new_rows
    new_doc[UPDATED_KEY] = date
    return new_doc, out


def reclass_row(
    doc: dict, tid: str, cell: str, value: str, because: str, date: str
) -> tuple[dict, list[str]]:
    """Re-assign ONE attribute (priority | mover) with a stated reason. The STATEMENT is never touched."""
    if cell not in ATTRIBUTE_CELLS:
        return doc, [
            cell
            + " is not an attribute cell - only "
            + ", ".join(ATTRIBUTE_CELLS)
            + " may be re-assigned; a row's id, title and source are what make it that row"
        ]
    targets = [r for r in rows(doc) if str(r.get(ID_KEY)) == tid]
    if len(targets) != 1:
        return doc, [
            tid
            + ": "
            + str(len(targets))
            + " row(s) carry this id; a re-classification names exactly one"
        ]
    pre = dict(targets[0])
    if str(pre.get(cell)) == value:
        return doc, [tid + ": " + cell + " is already " + value + " - nothing to re-classify"]
    note = date + ": " + cell + " " + str(pre.get(cell)) + " -> " + value + " - " + because
    post = dict(pre, **{cell: value, RECLASS_KEY: note})
    faults_here = transition_faults(pre, post)
    if faults_here:
        return doc, faults_here
    new_doc = dict(doc)
    new_doc[ROWS_KEY] = [post if str(r.get(ID_KEY)) == tid else r for r in doc[ROWS_KEY]]
    new_doc[UPDATED_KEY] = date
    return new_doc, []


def _hygiene_codes(record: dict, declared: dict) -> set[str]:
    """The mint-hygiene fault CODES for one record, from the ONE oracle (gov_sync.task_faults_coded, C21/T-353).

    A code is joinable where a message is not, so "narrowing" below is a SET comparison on codes, never a
    substring match on prose (D-3359). The lazy import matches declared_hygiene's one-way direction.
    """
    from gov_sync import task_faults_coded  # noqa: PLC0415

    return {code for _, code, _ in task_faults_coded([record], declared)}


def tree_exists() -> Callable[[str], bool]:
    """Is this named target IN the tree - a TRACKED path, or a justfile recipe? Built once per invocation.

    Deliberately HERE and not in `lib.decidability`: that module is I/O-free by declaration (D-3410), and the one
    place allowed to look is the REPAIR route, which is a writer. A gate names one or the other, never both, and a
    recipe that exists only as an alias still answers YES, because `just <name>` is what the gate would run.
    """
    tracked = set(
        subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=False).stdout.split()
    )
    justfile = ROOT / "justfile"
    recipes = {
        m.group(1)
        for m in (re.match(r"^([a-z][a-z0-9-]*):", line) for line in justfile.read_text(encoding="utf-8").splitlines())
        if m
    } if justfile.is_file() else set()
    return lambda name: name in tracked or name in recipes


def amend_row(
    doc: dict,
    tid: str,
    cells: Mapping[str, str],
    because: str,
    date: str,
    declared: dict,
    *,
    exists: Callable[[str], bool] | None = None,
) -> tuple[dict, list[str]]:
    """Narrow a SET of cells as ONE ACT (gate | title | no_command_reason) — the ONLY route such cells may move.

    THE UNIT IS THE ACT, NOT THE CELL (D-3546/BUG-1579). A repair that is inherently two cells - the one D-3544
    mandates, where a prose gate must become a gate NAMING an instrument and `no_command_reason` must be set to
    `instrument_missing` - is INEXPRESSIBLE on a one-cell route, and MEASURED 2026-11-17 it was refused in both
    orders (gate first: "introduces fault(s) undecidable.instrument_absent"; reason first: "the row still carries
    the same fault(s) undecidable.no_command"). 67 verified rows were blocked behind that. Evaluating the strict
    subset over the WHOLE SET is also the only ORDER-FREE test: an act has no first cell, so "which order" stops
    being a question a reader has to answer before the repair can be made.

    A cell that already carries no fault may not be amended (that would be a rewrite, not a repair), and
    an amendment must leave the row with a STRICT SUBSET of its pre-image fault codes (mint hygiene AND
    decidability, the two oracles the birth gate asks), with the pre-image journalled under `narrowed`. This is the
    cell-mutability act that repairs the rows the birth gate froze (T-351 title, T-353/T-354 gate, and - since
    D-3521 - the undecidable gate the decidability rule refuses) WITHOUT deleting history (the pre-image is
    journalled) and WITHOUT weakening a rule (the fault is measured away; the measurement is the gate). It also
    closes the laundering direction for free: a command gate turned into prose ADDS `undecidable.no_command`, so the
    strict-subset rule refuses that amendment with no extra code. `state`, `priority`, `mover`, `id` and `source`
    are never touched here.
    """
    if not cells:
        return doc, [tid + ": the amendment moves NO cell - an act with no cells repairs nothing"]
    illegal = sorted(c for c in cells if c not in NARROW_CELLS)
    if illegal:
        return doc, [
            ", ".join(illegal)
            + " is not a narrowing cell - only "
            + ", ".join(NARROW_CELLS)
            + " may be amended (a measured fault there is repaired by narrowing); id and source are "
            "frozen, priority and mover reclass, and state moves only along the lifecycle"
        ]
    targets = [r for r in rows(doc) if str(r.get(ID_KEY)) == tid]
    if len(targets) != 1:
        return doc, [
            tid + ": " + str(len(targets)) + " row(s) carry this id; an amendment names exactly one"
        ]
    pre = dict(targets[0])
    blank = sorted(c for c, v in cells.items() if not v)
    if blank:
        return doc, [
            tid
            + ": "
            + ", ".join(blank)
            + " may not be blanked (the BUG-478 shape: an existing value is never "
            "emptied by a writer)"
        ]
    #: A cell already holding its target value moves nothing, so it is not part of the act - it is DROPPED, not
    #: refused. A partially-repaired row is a real state (a later act may lawfully restate one cell while moving
    #: another), and an act of ONLY no-ops is refused below, so nothing is smuggled through as a silent no-change.
    moved = {c: v for c, v in cells.items() if str(pre.get(c)) != v}
    if not moved:
        return doc, [
            tid
            + ": every cell in the act already carries its value ("
            + ", ".join(sorted(cells))
            + ") - nothing to narrow"
        ]
    #: TWO ORACLES, ONE COMPARISON (D-3521). Mint hygiene is the writer's own fault set; DECIDABILITY is the birth
    #: gate's, and until 2026-11-15 it was absent here - so the exact fault a row is REFUSED for at birth was the
    #: one fault this route could not see, and an undecidable row was unamendable by construction.
    pre_codes = _hygiene_codes(pre, declared) | _decidability_codes(pre, exists)
    if not pre_codes:
        return doc, [
            tid
            + ": "
            + ", ".join(sorted(moved))
            + " carries no fault (hygiene or decidability) - an amendment of a clean cell is a rewrite, "
            "not a repair; there is nothing to narrow"
        ]
    post = dict(pre, **moved)
    post_codes = _hygiene_codes(post, declared) | _decidability_codes(post, exists)
    if post_codes - pre_codes:
        return doc, [
            tid
            + ": the amendment does NOT narrow - "
            + ", ".join(sorted(moved))
            + " introduces fault(s) "
            + ", ".join(sorted(post_codes - pre_codes))
            + "; a repair may only REMOVE a declared fault"
        ]
    if post_codes == pre_codes:
        return doc, [
            tid
            + ": the act changes "
            + ", ".join(sorted(moved))
            + " but the row still carries the same fault(s) "
            + ", ".join(sorted(pre_codes))
            + " - it narrows nothing"
        ]
    #: ONE ENTRY PER CELL, in the shape the journalled pre-images already use: a journal is a history of CELL moves,
    #: and an act that moved three cells IS three moves. One entry per act would make "when did this cell last
    #: change" a question about a set instead of a question about a cell.
    journal = list(pre.get(NARROW_KEY) or [])
    for moved_cell in sorted(moved):
        journal.append(
            {
                moved_cell: {
                    "before": pre.get(moved_cell),
                    "after": moved[moved_cell],
                    "date": date,
                    "because": because,
                }
            }
        )
    post[NARROW_KEY] = journal
    new_doc = dict(doc)
    new_doc[ROWS_KEY] = [post if str(r.get(ID_KEY)) == tid else r for r in doc[ROWS_KEY]]
    new_doc[UPDATED_KEY] = date
    return new_doc, []


def declared_hygiene() -> dict:
    """The mint-hygiene DECLARATIONS, read through the face rail's OWN loader so there is one home for them (C12).

    Raises SystemExit when config/gov_sync.yaml is missing a key (`gov_sync.cfg` is fail-closed by construction),
    which is the correct answer here too: a birth gate that cannot read its vocabulary must not invent one.
    """
    #: lazy, and on purpose: gov_sync imports lib.write_guard + check_bug_status and never this module, so the
    #: direction is one-way; importing it at module level would make a cycle the moment that changes.
    from gov_sync import cfg  # noqa: PLC0415

    return cfg()


def expire_declaration(
    doc: dict,
    tid: str,
    because: str,
    date: str,
    *,
    exists: Callable[[str], bool] | None = None,
) -> tuple[dict, list[str]]:
    """RETIRE a declaration whose instrument was BUILT - the one move `amend_row` can never make (D-3547 gap).

    THE GAP THIS CLOSES, MEASURED 2026-11-23. A row declared `instrument_missing` and named the script it waits for.
    The day that script lands, the RAIL stops reading the row as owed and reads it as `decidable.command` - D-3547's
    population "expires by itself, with no edit". The LABEL does not expire with it: the row still says an instrument
    is missing, which is now FALSE, and `amend_row` refuses to touch it for the right reason on the wrong row - a
    cell with no fault code is "a rewrite, not a repair". MEASURED: 5 such rows (T-376, T-390, T-396, T-398, T-418),
    every one naming a script the tree holds, and no sanctioned route could clear any of them. The class GROWS by one
    with every instrument built for a declared row, so the register accumulates statements that are the opposite of
    the truth while every count stays correct.

    THE PREDICATE IS THE GUARD, and it is deliberately NOT "the row is decidable". It is: the row declares this
    reason, AND it names a command, AND every command it names EXISTS. If any named target is absent the declaration
    is TRUE and retiring it would be laundering - it would move the row from `declared.instrument_missing` to
    `undecidable.instrument_absent`, which the ceilings CANNOT see because the outstanding SUM is unchanged (that is
    the mute door `outstanding_counts` exists to close, walked backwards). So absence is refused here, by name.
    """
    from lib.decidability import (  # noqa: PLC0415 - one home for the vocabulary and the target reader
        NEEDS_SUBJECT,
        absent_targets,
        names_command,
    )

    if exists is None:
        return doc, [tid + ": retiring a declaration needs a TREE to ask (exists is None) - refusing to guess"]
    targets = [r for r in rows(doc) if str(r.get(ID_KEY)) == tid]
    if len(targets) != 1:
        return doc, [tid + ": " + str(len(targets)) + " row(s) carry this id; an act names exactly one"]
    pre = dict(targets[0])
    reason = str(pre.get("no_command_reason") or "")
    if reason not in NEEDS_SUBJECT:
        return doc, [
            tid + ": carries no '" + "/".join(NEEDS_SUBJECT) + "' declaration to retire (found "
            + repr(reason) + ") - the other two reasons name a person and a third party and never expire"
        ]
    if not names_command(pre.get("gate")):
        return doc, [tid + ": the gate names NO command, so nothing could have been built for it"]
    absent = absent_targets(pre.get("gate"), exists)
    if absent:
        return doc, [
            tid + ": the instrument it names is NOT in the tree (" + ", ".join(absent) + ") - the declaration is "
            "TRUE and retiring it would turn a counted debt into an uncounted `undecidable.instrument_absent`, "
            "which the outstanding SUM cannot see (D-3547's mute door, walked backwards)"
        ]
    post = dict(pre)
    post["no_command_reason"] = None
    journal = list(pre.get(NARROW_KEY) or [])
    journal.append(
        {
            "no_command_reason": {
                "before": reason,
                "after": None,
                "date": date,
                "because": because,
            }
        }
    )
    post[NARROW_KEY] = journal
    new_doc = dict(doc)
    new_doc[ROWS_KEY] = [post if str(r.get(ID_KEY)) == tid else r for r in doc[ROWS_KEY]]
    new_doc[UPDATED_KEY] = date
    return new_doc, []


def hygiene_faults(record: dict, declared: dict) -> list[str]:
    """The MINT-HYGIENE oracle, asked at BIRTH. `gov_sync.task_faults` is the ONE home (C21/T-353).

    WHY THIS EXISTS (BUG-1318/T-353). Two writers judged the same row by two different rules: this module checked
    STRUCTURE (`faults`, `add_row`) while `gov_sync.task_faults` checked MINT HYGIENE, and only the second one
    runs on the face. So a row could pass the writer and be permanently illegal where it is read — MEASURED
    2026-11-06: three rows (T-351, T-353, T-354) were each born legal here and each now prints `!!` on a face
    whose identity cells (id, title, source) can never be amended. A gate that is approached only AFTER the
    defect is permanent is not a gate (D-3034).

    NOT A SECOND RULE. This is a one-line delegation to the oracle the face already uses, so the two readings
    cannot drift: a rule added to the oracle is enforced at birth the same day, with no edit here. The control
    'the birth oracle IS the face oracle' keeps that true by identity, not by comment.

    A record is judged ALONE (a one-row list). Whole-register limbs (duplicate ids) are `faults`'/`add_row`'s
    own question and are already answered there; asking them twice would be a second answer to one question.
    """
    from gov_sync import task_faults  # noqa: PLC0415 (same one-way direction as declared_hygiene)

    return task_faults([record], declared)


DECISIONS_YAML = ROOT / "config" / "decisions.yaml"


def known_decision_ids(path: Path = DECISIONS_YAML) -> list[str]:
    """Every id `config/decisions.yaml` has minted - the allow-list the citation join resolves against (BUG-1504).

    Read ONCE per invocation and PASSED IN, for the reason `declared_hygiene()` is passed in: `add_row` stays a pure
    function of its arguments (D-3410), so a fixture never depends on the live registry and the control "the join is
    asked of the INCOMING row" can be seen green while the live register carries 6 rows of declared debt.

    FAIL-CLOSED on a registry that will not read, holds no list, or yields no ids: a join against an empty allow-list
    would refuse every row that cites anything, and one against a half-read file would refuse half the alphabet - the
    wrong answer stated confidently is worse than no answer (C16).
    """
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise SystemExit(
            "FAIL-CLOSED (C16/BUG-1504): cannot read " + path.name + " for the citation join: " + str(exc)
        ) from exc
    records = data.get("decisions") if isinstance(data, dict) else None
    if not isinstance(records, list) or not records:
        raise SystemExit(
            "FAIL-CLOSED (C16/BUG-1504): " + path.name + " holds no 'decisions' list, so a citation could not be"
            " resolved against it and every cited id would read as fabricated"
        )
    ids = [str(r.get(ID_KEY)) for r in records if isinstance(r, dict) and r.get(ID_KEY)]
    if not ids:
        raise SystemExit(
            "FAIL-CLOSED (C16/BUG-1504): " + path.name + " yielded zero ids - an empty allow-list is not a clean"
            " join, it is every citation refused"
        )
    return ids


def citation_faults(record: dict, known: list[str]) -> list[str]:
    """The BIRTH gate's citation join: the D-tokens THIS ROW cites, resolved against the minted ids (BUG-1504/D-3518).

    WHY IT IS ASKED OF THE INCOMING ROW AND NEVER OF THE REGISTER. MEASURED 2026-11-15 THROUGH THIS READER (the
    only number quoted anywhere): 6 of 249 rows already cite an id that names no record - T-107 (D2537), T-313
    (D3239), T-323 (D2537), T-327 (D3330S, a typo), T-431 and T-432 (D3518, a draft the mint REFUSED) - and `source`
    is an IDENTITY cell no route may amend, so that debt can never be repaired in place. A first, hand-rolled scan
    said 24 rows / 33 occurrences / 23 distinct tokens, and it was WRONG by 4x because it compared raw strings while
    this reader compares `normalized_id` (so `D-2120` and `D2120` are ONE id, minted): the number a rail states must
    come from the reader that enforces it (D-2646/D-3509), and that correction is in the buglog. A rail red on it is a rail nobody can satisfy (BUG-540, the
    exact shape T-431 was closed for the same hour), and the pre-image is REPORTED by `citation_debt` instead. The
    question asked HERE is the one `scripts/lib/decisions/route_mint.py` (CLAUSE 6) already asks of a decision
    record - "does THIS payload cite an id that resolves?" - so the asymmetry that let fabricated authority into this
    register (it does not accept it) is closed on the inflow while the corpus's history stays history.

    WHAT IT CANNOT SEE, DECLARED. The reader's grammar is `D-?\\d{3,4}` (config/decisions_policy.yaml#citation), so a
    one- or two-digit token (`D-9`, `D-42`) is INVISIBLE to this join - it passes because it is not read, not because
    it resolves. That is the grammar's declared shape and not a hole this gate may widen on its own: widening it
    here would be a second reader, and the policy's grammar is the one the FATAL rail applies to records (C12).

    THE GRAMMAR IS NOT RESTATED. The pattern, the sentinel allow-ids and the verdict all come from the ONE reader
    (`check_decision_membership.citation_problems` over `config/decisions_policy.yaml#citation`), reached through
    `unresolved_decision_citations`: a second regex here would be a second opinion about what a citation is (C12).

    Args:
        record: the row about to be written.
        known: the minted decision ids (`known_decision_ids()` at the CLI, a fixture list under `--selftest`).

    Returns:
        One line per unresolved citation, each naming the token and why the defect is permanent; empty when clean.
    """
    from lib.decisions.route_mint import (
        unresolved_decision_citations,  # noqa: PLC0415 - the ONE reader (C12)
    )

    return [
        p
        + " - a task row may not be BORN citing a decision that names no record (BUG-1504/D-3518): `source` is an"
        " IDENTITY cell that no route may amend, so the citation is permanent from the first byte. Correct the token,"
        " or mint the record it names"
        for p in unresolved_decision_citations(record, known)
    ]


def citation_debt(doc: dict, known: list[str]) -> list[str]:
    """Rows ALREADY in the register that cite a decision naming no record. REPORTED, never repaired (BUG-1504).

    `closure_debt()`'s shape, for `closure_debt()`'s reason: the pre-image is HISTORY, not a draft, and an identity
    cell cannot be amended by any route this writer offers - so a repair in place is not available even in principle.
    The repair question belongs to T-426 (a REPAIR route for a cell no narrowing can reach); until it exists this
    line is the register's own statement of its debt, and it is why the birth gate judges the inflow instead
    (D-3518 clause 3). Reported as ids, because a count without its population is a number nobody can check.
    """
    from lib.decisions.route_mint import (
        unresolved_decision_citations,  # noqa: PLC0415 - the ONE reader (C12)
    )

    return [str(r.get(ID_KEY)) for r in rows(doc) if unresolved_decision_citations(r, known)]


def add_row(
    doc: dict, record: dict, date: str, declared: dict, known: list[str]
) -> tuple[dict, list[str]]:
    """Append ONE new row. A new row starts OPEN: a task cannot be born closed (that is a report, not a task).

    `declared` and `known` are REQUIRED and have no default (T-353/BUG-1504): an optional birth gate is one every
    caller can skip, and a gate nobody approaches is green forever (D-3034). `declared` carries the mint-hygiene
    vocabulary; `known` carries the minted decision ids the citation join resolves against. The structural checks
    below run FIRST so their messages stay the ones a reader of this module already knows; mint hygiene is then asked
    of the single record, decidability after it, and the citation join last because it is the only one that needs
    the allow-list.
    """
    out: list[str] = []
    #: RENAMED 2026-11-06 (T-353): this local was called `declared` and SHADOWED the new hygiene-declarations
    #: parameter, so the oracle received the string 'open' and raised. The control 'add_row appends exactly one
    #: legal row' caught it on the first run - which is the argument for a birth gate having controls at all.
    declared_state = str(record.get(STATE_KEY) or OPEN_STATE)
    if declared_state != OPEN_STATE:
        out.append(
            "a NEW row must be state '"
            + OPEN_STATE
            + "'; '"
            + declared_state
            + "' is a claim about work nobody has seen"
        )
    #: BIRTH STATE IS NOT A CALLER DECISION: normalised BEFORE validation, so a record that simply omits `state`
    #: is legal (it is open by definition) while one that ASSERTS a different state is refused above.
    record = dict(record, **{STATE_KEY: OPEN_STATE})
    for cell in REQUIRED_CELLS:
        if not record.get(cell):
            out.append(
                "required cell '"
                + cell
                + "' is missing - a row without it cannot be routed or counted"
            )
    tid = str(record.get(ID_KEY) or "")
    if tid and not TASK_ID_PATTERN.match(tid):
        out.append(
            tid
            + ": a NEW row must be a TASK id (T-<n>); 'R-<n>' is a standing rule, not a unit of work"
        )
    if any(str(r.get(ID_KEY)) == tid for r in rows(doc)):
        out.append(
            tid + ": id already exists - one task, one row; append a SUPERSEDING row instead"
        )
    if out:
        return doc, out
    #: MINT HYGIENE AT BIRTH (T-353/BUG-1318). Asked AFTER the structural faults so a caller sees the cheaper
    #: answer first, and asked at all because the face grades the row it will print and this writer did not.
    out.extend(hygiene_faults(record, declared))
    if out:
        return doc, out
    #: DECIDABILITY AT BIRTH (T-359): a row whose gate names no runnable command cannot be read closed by any
    #: instrument - only re-derived by a person - and MEASURED 2026-11-09 that was true of 65 of 77 live rows.
    #: The rule refuses the NEW undecidable row and stays quiet on one that DECLARES why it cannot be (BUG-492
    #: both directions). It is asked through the PURE predicate in scripts/lib/decidability.py, never with an
    #: existence test: the face oracle is declared pure (D-3410) and an I/O question here would false-fault every
    #: fixture. Whether the named command EXISTS is the rail's question (scripts/check_task_decidability.py).
    from lib.decidability import reason_faults  # noqa: PLC0415 - one home for the vocabulary

    out.extend(reason_faults(record))
    if out:
        return doc, out
    #: CITATIONS AT BIRTH (BUG-1504/D-3518): the D-tokens the row carries must resolve, because `source` is frozen
    #: and the register's own doctrine states an identity cell never changes - so a fabricated citation is
    #: permanent from the first byte, and the only seat where it can still be refused is THIS one.
    out.extend(citation_faults(record, known))
    if out:
        return doc, out
    new_doc = dict(doc)
    new_doc[ROWS_KEY] = list(doc[ROWS_KEY]) + [record]
    new_doc[UPDATED_KEY] = date
    return new_doc, out


def describe_docs(pre: dict, post: dict) -> list[str]:
    """WHAT a planned write would move, cell by cell - the preview a row COUNT cannot give (T-428).

    A plan that says "N rows would be written" answers a question nobody asked: the operator already knows they
    invoked the writer, and what they cannot see is WHICH CELLS the route decided to move. The route's own fault
    checks are previewable without --apply (measured 2026-11-15: `--close`, `--amend` and `--reclass` all refuse and
    print the reason before any write), so what was missing was the CONTENT of the change - and a preview that shows
    only a count invites exactly the failure the register exists to prevent: an operator reading "plan" as "as I
    intended".

    Reads the two documents and nothing else, so it can never describe a change the route did not plan.

    Args:
        pre: the register as loaded, before the route ran.
        post: the document the route returned.

    Returns:
        One line per changed cell and one per appended row; empty when the route planned no change at all.
    """
    wanted: list[str] = []
    pre_rows = {str(r.get(ID_KEY)): r for r in rows(pre)}
    post_rows = {str(r.get(ID_KEY)): r for r in rows(post)}
    for tid, post_row in post_rows.items():
        pre_row = pre_rows.get(tid)
        if pre_row is None:
            wanted.append(tid + ": NEW row (" + ", ".join(
                str(post_row.get(cell)) for cell in ("priority", "mover", STATE_KEY) if post_row.get(cell)
            ) + ")")
            continue
        moved = [cell for cell in sorted(post_row) if pre_row.get(cell) != post_row.get(cell)]
        if moved:
            wanted.append(tid + ": " + "; ".join(
                cell + " " + repr(pre_row.get(cell)) + " -> " + repr(post_row.get(cell)) for cell in moved
            ))
    for tid in pre_rows:
        if tid not in post_rows:
            wanted.append(tid + ": WOULD BE REMOVED - no route in this writer removes a row, so this is a FAULT")
    return wanted


def bytes_stable(path: Path, before: bytes) -> bool:
    """Whether `path`'s bytes are still exactly `before` - the proof a PREVIEW never wrote (D-3510/T-428).

    A validator or planner that writes is a SILENT WRITER, and it is the worst kind: it runs at the moment the author
    believes they are only asking a question. `--validate` carries this proof for a birth record; the three mutating
    routes carry it here, because "nothing changed without --apply" is a claim about the code path and a byte
    comparison is EVIDENCE about the file.
    """
    try:
        return path.read_bytes() == before
    except OSError:
        return False


def next_free_task_id(doc: dict) -> str:
    """The NEXT FREE task id: one past the highest live T-<n>. The id space is EXTENDED, never sampled.

    A skipped id is a hole a reader cannot tell from a deleted task (D-2660 clause 1, borrowed from the decision
    mint). Reading it off the register is the ONLY way to know it: MEASURED 2026-11-15, three consecutive rows were
    numbered by eye (T-425, T-426, T-427) because nothing could answer the question, and the fourth would have been
    a collision the writer then refused.
    """
    highest = 0
    for r in rows(doc):
        match = TASK_ID_PATTERN.match(str(r.get(ID_KEY) or ""))
        if match:
            highest = max(highest, int(str(match.group(0)).split("-")[1]))
    return "T-" + str(highest + 1)


def _read_record(path: str) -> dict | None:
    """Parse a record file for --add and --validate. ONE parser: two would be two birth gates (C12/T-353)."""
    record = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if isinstance(record, list) and len(record) == 1:
        record = record[0]
    if not isinstance(record, dict):
        print("FAIL-CLOSED (C16): " + path + " is not a single mapping")
        return None
    return record


def validate_row(path: str) -> int:
    """`--validate <record.yaml>`: run the BIRTH GATE against the live register and WRITE NOTHING (D-3510/T-428).

    WHY THIS EXISTS. Every refusal this writer can make is computable BEFORE the write - from the record and the
    register alone - and none of it was reachable without ATTEMPTING the write. MEASURED 2026-11-15: six correct
    refusals in three turns, each paid in a full authoring cycle: `mover: 'governance'` is not one of
    ['owner','pipeline']; required cell 'id' is missing; a `why` that restates a measured count (BUG-588/D-2692); an
    amendment of a cell that carries no fault. A criterion that can only be learned by being violated is a criterion
    delivered at the boundary (D-3510), and the cheapest fix is to hand the author the SAME gate one command earlier
    rather than to invent a gentler second rule: this calls `add_row`, it does not re-implement it (C12).

    WHAT IT PRINTS, and why each part earns its line: the register's POPULATION and the NEXT FREE id (an id counted
    by eye is how a collision is born); the vocabularies read from config/gov_sync.yaml through the FACE'S OWN loader
    (an enum restated here would drift from the oracle that enforces it); which cells are frozen, narrowing-only and
    reclassable (the writer's own admission rules, so an author learns them before designing a repair); and the whole
    fault list, unshortened.

    IT CANNOT WRITE. It discards `add_row`'s returned document AND re-reads the register's bytes afterwards to PROVE
    none moved - a preview that mutates is worse than no preview, and "we do not write" is exactly the kind of claim
    this repository makes a control instead of a sentence (BUG-492).
    """
    record = _read_record(path)
    if record is None:
        return 1
    doc = load()
    declared = declared_hygiene()
    before = REGISTER.read_bytes()
    _would_be, bad = add_row(doc, record, today(), declared, known_decision_ids())
    mutated = REGISTER.read_bytes() != before
    live_ids = {str(r.get(ID_KEY)) for r in rows(doc)}
    stated = str(record.get(ID_KEY) or "(none)")
    print("row validation: " + path + "   (NOTHING is written)")
    print(
        "  register: "
        + str(len(rows(doc)))
        + " row(s)   next free id: "
        + next_free_task_id(doc)
        + "   the record's id: "
        + stated
        + (" (free)" if stated not in live_ids else " (TAKEN)")
    )
    print("  vocabularies, read from config/gov_sync.yaml through the face's own loader:")
    for key, label in (
        ("task_priorities", "priority"),
        ("task_movers", "mover"),
        ("task_states", "state"),
    ):
        print("    " + label + " in " + " | ".join(str(x) for x in (declared.get(key) or [])))
    print(
        "  citations at birth: every D-token this record carries is resolved against "
        + str(len(known_decision_ids()))
        + " minted decision id(s) in config/decisions.yaml (BUG-1504/D-3518) - what the register ACCEPTS, never"
        " whether the register is clean"
    )
    print("  required at birth: " + ", ".join(REQUIRED_CELLS))
    print(
        "  frozen forever (identity): "
        + ", ".join(IDENTITY_CELLS)
        + "   | narrowing-only: "
        + ", ".join(NARROW_CELLS)
        + "   | reclassable with a reason: "
        + ", ".join(ATTRIBUTE_CELLS)
    )
    if bad:
        for fault in bad:
            print("  !! " + fault)
        print("REFUSED (preview): " + str(len(bad)) + " fault(s) - --add --apply would write nothing")
        return 1
    if mutated:
        print("FAIL-CLOSED (C16): a PREVIEW moved the register's bytes - a validator that writes is a silent "
              "writer, and this one is refused exactly like a refused --add")
        return 1
    print("ok  the record would be ADMITTED - --add --apply would append 1 row and read back "
          + str(len(rows(doc)) + 1) + " row(s)")
    return 0


def write(doc: dict) -> None:
    """The ONE write: canonical rendering (width declared, never passed) through the guard, crash-safe (C6)."""
    from lib.write_guard import (
        canonical_text,  # noqa: E402 - the ONE reader of the declared emitter settings
    )

    write_document(REGISTER, canonical_text(doc), writer=WRITER, owned_keys={OWNED_ANY})


def today() -> str:
    return _dt.date.today().isoformat()


def check() -> int:
    """The reading: structure, the pre-existing closure debt, and whether the file is its own canonical text."""
    doc = load()
    found = faults(doc)
    debt = closure_debt(doc)
    #: BUG-1504: the register's OWN fabricated citations, reported in `closure_debt()`'s shape. It is not FATAL
    #: here for the reason it is not fatal anywhere in this repository: the 6 rows that carry it are pre-existing,
    #: their `source` cells are frozen, and no route can repair them in place - the inflow gate (`citation_faults`)
    #: is what stops the twenty-fifth (BUG-540/D-3518).
    known = known_decision_ids()
    cited_debt = citation_debt(doc, known)
    print(
        "task register: "
        + str(len(rows(doc)))
        + " row(s), "
        + str(len([r for r in rows(doc) if str(r.get(STATE_KEY)) == DONE_STATE]))
        + " done"
    )
    for fault in found:
        print("  !! " + fault)
    if debt:
        print(
            "  NOTE pre-existing (NOT introduced here, NOT repaired here): "
            + str(len(debt))
            + " done row(s) carry no closure receipt - "
            + ", ".join(debt)
        )
    if cited_debt:
        print(
            "  NOTE pre-existing (NOT introduced here, NOT repaired here - `source` is frozen, so no route can): "
            + str(len(cited_debt))
            + " of "
            + str(len(rows(doc)))
            + " row(s) cite a decision that names no record, resolved against "
            + str(len(known))
            + " minted id(s) (BUG-1504; the repair route is T-426): "
            + ", ".join(cited_debt)
        )
    from lib.write_guard import (  # noqa: E402 - the declared emitter settings
        style_faults,
    )

    style = style_faults(REGISTER)
    for fault in style:
        print("  !! style: " + fault)
    if found or style:
        print(
            "FAIL task-register: "
            + str(len(found))
            + " structural fault(s), "
            + str(len(style))
            + " style fault(s) - nothing was written (C16)"
        )
        return 1
    print(
        "ok task-register: "
        + str(len(rows(doc)))
        + " row(s) structurally legal; the file is equal to "
        "canonical_text() at the DECLARED width; "
        + str(len(debt))
        + " pre-existing closure-receipt gap(s), "
        + str(len(cited_debt))
        + " pre-existing fabricated citation(s)"
    )
    return 0


def selftest() -> int:
    """Known-answer controls over the pure parts. A control that cannot be seen RED is not a control."""
    from gov_sync import (
        task_faults as face_oracle,  # noqa: PLC0415 (the face's oracle; one-home control)
    )

    base = {
        ROWS_KEY: [
            {
                "id": "T-1",
                "priority": "MUST",
                "state": "open",
                "mover": "pipeline",
                "title": "a",
                "source": ["D-1"],
            },
            {
                "id": "T-2",
                "priority": "SHOULD",
                "state": "done",
                "mover": "pipeline",
                "title": "b",
                "source": ["D-1"],
                "closed": "2026-01-01",
            },
            {
                "id": "T-3",
                "priority": "SHOULD",
                "state": "done",
                "mover": "pipeline",
                "title": "c",
                "source": ["D-1"],
            },
        ],
        UPDATED_KEY: "2026-01-01",
    }

    def row(doc: dict, tid: str) -> dict:
        return next(r for r in rows(doc) if r[ID_KEY] == tid)

    dup = {
        **base,
        ROWS_KEY: base[ROWS_KEY]
        + [
            {
                "id": "T-1",
                "priority": "MUST",
                "state": "open",
                "mover": "pipeline",
                "title": "z",
                "source": ["D-1"],
            }
        ],
    }
    bad_state = {
        **base,
        ROWS_KEY: [{**base[ROWS_KEY][0], STATE_KEY: "in-progress"}] + base[ROWS_KEY][1:],
    }
    missing = {**base, ROWS_KEY: [{k: v for k, v in base[ROWS_KEY][0].items() if k != "mover"}]}
    pre, post_ok = (
        row(base, "T-1"),
        dict(
            row(base, "T-1"),
            state="done",
            closed="2026-01-02",
            closure_evidence="a rail went green",
        ),
    )
    #: MINT-HYGIENE VOCABULARY, as a fixture. The live one is config/gov_sync.yaml, read at birth time by
    #: `declared_hygiene()`; the fixture keeps these controls PURE (no disk) so they can be seen red.
    declared = {
        "task_states": ["open", "rule", "done", "superseded"],
        "task_movers": ["owner", "pipeline"],
        "task_priorities": ["MUST", "SHOULD", "WORTH"],
        "owner_gate_token": "owner",
    }
    #: THE CITATION JOIN'S ALLOW-LIST, as a fixture (BUG-1504/D-3518). The live one is config/decisions.yaml, read
    #: once per invocation by `known_decision_ids()`; this keeps the birth controls PURE (no registry read), so the
    #: refusal can be SEEN on a row that cites `D-901` - and the clean fixture's `D-101` resolves, so the gate is
    #: shown to refuse the FABRICATION and not the act of citing. THE IDS ARE THREE DIGITS ON PURPOSE, and that is
    #: the reader's own grammar, not a style: `#citation.pattern` is D-?\d{3,4}, so a `D-9` token is INVISIBLE to
    #: the join (declared below, in `citation_faults`). A one-digit fixture would have made these two controls pass
    #: while testing nothing - which is exactly what the first version of them did for four minutes.
    FIXTURE_KNOWN = ["D-101", "D-102"]
    #: T-359: the birth gate now also asks DECIDABILITY, so the hygiene-clean fixture must name a command
    #: (or declare a reason) - a row that decides by prose cannot be read closed by any instrument.
    clean = {
        "id": "T-8",
        "priority": "MUST",
        "mover": "pipeline",
        "title": "x",
        "source": ["D-101"],
        "gate": "run `python3 scripts/check_repo_integrity.py`",
    }
    #: The three shapes that were born legal and are now permanent (BUG-1318): each is reconstructed here so the
    #: birth gate is SEEN to refuse the exact defect that produced them.
    gate_names_owner = dict(
        clean, gate="none - the pipeline can move this alone; it needs no owner word"
    )
    title_restates_count = dict(clean, title="closes 24 rows of the register")
    off_vocab_priority = dict(clean, priority="HIGH")
    #: AMEND (T-353) fixtures: a record that is VALID except for the ONE narrowable fault. `state` is explicit so
    #: the oracle sees a legal row; the fixture is PURE (no disk) so the narrow/refuse controls can be seen red.
    amend_gate_bad = {
        "id": "T-11",
        "state": "open",
        "priority": "MUST",
        "mover": "pipeline",
        "title": "g",
        "source": ["D-1"],
        "gate": "none - the pipeline moves this alone; no owner word",
    }
    amend_title_bad = {
        "id": "T-12",
        "state": "open",
        "priority": "MUST",
        "mover": "pipeline",
        "title": "closes 24 rows of the register",
        "source": ["D-1"],
    }
    amend_clean = {
        "id": "T-13",
        "state": "open",
        "priority": "MUST",
        "mover": "pipeline",
        "title": "h",
        "source": ["D-1"],
    }
    amend_base = {
        ROWS_KEY: [amend_gate_bad, amend_title_bad, amend_clean],
        UPDATED_KEY: "2026-01-01",
    }
    #: D-3546's fixture: the ROW SHAPE the mandated act repairs, taken from a real row (T-398) rather than invented -
    #: a load-bearing row whose gate is 90 characters of prose and which declares nothing. On a one-cell route this
    #: row was unrepairable in both directions; it is the shape 67 verified rows carry.
    amend_act_base = {
        ROWS_KEY: [
            {
                "id": "T-1",
                "state": "open",
                "priority": "MUST",
                "mover": "pipeline",
                "title": "g",
                "source": ["D-1"],
                "gate": "RECORD loss_origin ON THE CENSUS AND RE-EXTRACT THE 19 DIRTY_LOSSY BOOKS",
            }
        ],
        UPDATED_KEY: "2026-01-01",
    }
    #: D-3547's gap fixture: T-1 declares an instrument it NAMES (a script the injected tree HOLDS), T-2 declares a
    #: reason that names no instrument at all (the exempt arm). Both are the real shapes, not invented ones.
    expire_base = {
        ROWS_KEY: [
            {
                "id": "T-1",
                "state": "open",
                "priority": "MUST",
                "mover": "pipeline",
                "title": "g",
                "source": ["D-1"],
                "gate": "python3 scripts/check_exists.py - run it",
                "no_command_reason": "instrument_missing",
            },
            {
                "id": "T-2",
                "state": "open",
                "priority": "MUST",
                "mover": "pipeline",
                "title": "g",
                "source": ["D-1"],
                "gate": "python3 scripts/check_exists.py - run it",
            },
        ],
        UPDATED_KEY: "2026-01-01",
    }
    #: The shape that must stay REFUSED: repairing a hygiene cell while laundering the gate into prose. Atomicity is a
    #: licence to move two cells at once, never a licence to introduce a fault while removing a different one.
    amend_mixed_base = {
        ROWS_KEY: [
            {
                "id": "T-2",
                "state": "open",
                "priority": "MUST",
                "mover": "pipeline",
                "title": "closes 24 rows of the register",
                "source": ["D-1"],
                "gate": "run `python3 scripts/check_repo_integrity.py`",
            }
        ],
        UPDATED_KEY: "2026-01-01",
    }

    controls = [
        ("a legal register reports NO structural fault", faults(base), []),
        ("a DUPLICATE id is a fault (one task, one row)", bool(faults(dup)), True),
        ("an unknown state is a fault", bool(faults(bad_state)), True),
        ("a missing required cell is a fault", bool(faults(missing)), True),
        (
            "the pre-existing closure debt is REPORTED (T-3), not repaired",
            closure_debt(base),
            ["T-3"],
        ),
        ("open -> done WITH a receipt is legal", transition_faults(pre, post_ok), []),
        (
            "open -> done WITHOUT a receipt is REFUSED",
            bool(
                transition_faults(
                    pre,
                    {
                        k: v
                        for k, v in post_ok.items()
                        if k != "closure_evidence" and k != CLOSED_KEY
                    },
                )
            ),
            True,
        ),
        (
            "done -> open is REFUSED (a row that can go back cannot be counted)",
            bool(transition_faults(row(base, "T-2"), dict(row(base, "T-2"), state="open"))),
            True,
        ),
        (
            "a 'rule' row never closes",
            bool(
                transition_faults(
                    {
                        "id": "T-9",
                        "state": "rule",
                        "priority": "MUST",
                        "mover": "m",
                        "title": "t",
                        "source": ["D-1"],
                    },
                    {
                        "id": "T-9",
                        "state": "done",
                        "priority": "MUST",
                        "mover": "m",
                        "title": "t",
                        "source": ["D-1"],
                        CLOSED_KEY: "2026-01-02",
                    },
                )
            ),
            True,
        ),
        (
            "editing an IDENTITY cell is REFUSED",
            bool(transition_faults(pre, dict(pre, title="a renamed task"))),
            True,
        ),
        (
            "BLANKING a filled cell is REFUSED (the BUG-478 shape)",
            bool(transition_faults(pre, dict(pre, priority=""))),
            True,
        ),
        (
            "close_row moves the named row and re-dates `updated`",
            close_row(base, "T-1", "evidence", None, "2026-02-02")[0][UPDATED_KEY],
            "2026-02-02",
        ),
        (
            "close_row on an ABSENT id closes nothing",
            close_row(base, "T-404", "e", None, "2026-02-02")[1] != [],
            True,
        ),
        (
            "add_row refuses a duplicate id",
            add_row(base, dict(clean, id="T-1"), "2026-02-02", declared, FIXTURE_KNOWN)[1] != [],
            True,
        ),
        (
            "add_row refuses a row born CLOSED",
            add_row(base, dict(clean, state="done"), "2026-02-02", declared, FIXTURE_KNOWN)[1] != [],
            True,
        ),
        (
            "add_row appends exactly one legal row",
            len(add_row(base, clean, "2026-02-02", declared, FIXTURE_KNOWN)[0][ROWS_KEY]),
            len(base[ROWS_KEY]) + 1,
        ),
        # ── THE BIRTH GATE (T-353/BUG-1318): the rule the FACE grades by, asked BEFORE the row exists ────
        (
            "BIRTH: a gate naming the owner under mover: pipeline is REFUSED (the T-354 shape)",
            add_row(base, gate_names_owner, "2026-02-02", declared, FIXTURE_KNOWN)[1] != [],
            True,
        ),
        (
            "BIRTH: a title restating a measured count is REFUSED (the T-351 shape)",
            add_row(base, title_restates_count, "2026-02-02", declared, FIXTURE_KNOWN)[1] != [],
            True,
        ),
        (
            "BIRTH: an off-vocab priority is REFUSED (the T-197 shape)",
            add_row(base, off_vocab_priority, "2026-02-02", declared, FIXTURE_KNOWN)[1] != [],
            True,
        ),
        (
            "NEGATIVE: the birth gate PASSES a hygiene-clean row - it refuses the defect, not the writer",
            add_row(base, clean, "2026-02-02", declared, FIXTURE_KNOWN)[1],
            [],
        ),
        # ── DECIDABILITY AT BIRTH (T-359): a new row must be readable closed by SOMETHING ──────────────
        (
            "BIRTH: a row that names no command and declares no reason is REFUSED (the 65-row shape)",
            add_row(
                base,
                dict(clean, gate="none - it will be obvious when it is done"),
                "2026-02-02",
                declared,
                FIXTURE_KNOWN,
            )[1]
            != [],
            True,
        ),
        (
            "BIRTH: a row that DECLARES one of the three reasons is ALLOWED (refuse the undecidable, stay quiet on the declared one)",
            add_row(
                base,
                dict(clean, gate="none", no_command_reason="word_owed"),
                "2026-02-02",
                declared,
                FIXTURE_KNOWN,
            )[1],
            [],
        ),
        (
            "BIRTH: an OUT-OF-VOCABULARY reason is REFUSED - an excuse is not a declaration",
            add_row(
                base,
                dict(clean, gate="none", no_command_reason="because"),
                "2026-02-02",
                declared,
                FIXTURE_KNOWN,
            )[1]
            != [],
            True,
        ),
        # ── CITATIONS AT BIRTH (BUG-1504/D-3518): a row may not be born citing a decision that names no record ──
        (
            "BIRTH: a row citing a decision that names no record is REFUSED (the T-431/T-432 shape of 2026-11-15)",
            any("D901" in f for f in add_row(base, dict(clean, id="T-7", source=["D-901"]), "2026-02-02", declared,
                                               FIXTURE_KNOWN)[1]),
            True,
        ),
        (
            "NEGATIVE: a row citing a MINTED decision is ADMITTED - the gate refuses fabrication, not citation",
            add_row(base, dict(clean, id="T-6", source=["D-102"]), "2026-02-02", declared, FIXTURE_KNOWN)[1],
            [],
        ),
        (
            "SCOPE: the register's OWN debt never refuses a CLEAN new row (BUG-540: the split is inflow vs corpus)",
            add_row(
                {**base, ROWS_KEY: base[ROWS_KEY] + [dict(clean, id="T-7", source=["D-901"])]},
                dict(clean, id="T-5"),
                "2026-02-02",
                declared,
                FIXTURE_KNOWN,
            )[1],
            [],
        ),
        (
            "the debt census NAMES the rows already carrying a fabricated citation, and refuses nothing",
            citation_debt(
                {**base, ROWS_KEY: base[ROWS_KEY] + [dict(clean, id="T-7", source=["D-901"])]}, FIXTURE_KNOWN
            ),
            ["T-7"],
        ),
        (
            "the birth oracle IS the face oracle (one home, C21): same input, same faults, no second copy",
            hygiene_faults(off_vocab_priority, declared)
            == face_oracle([off_vocab_priority], declared),
            True,
        ),
        (
            "the writer identity is the one the declaration names",
            WRITER,
            "scripts/task_register.py",
        ),
        (
            "reclass moves an ATTRIBUTE with a note",
            reclass_row(base, "T-1", "mover", "owner", "why", "2026-03-03")[1],
            [],
        ),
        (
            "reclass REFUSES an identity cell",
            reclass_row(base, "T-1", "title", "x", "why", "2026-03-03")[1] != [],
            True,
        ),
        (
            "an attribute move with no note is REFUSED",
            bool(transition_faults(pre, dict(pre, mover="owner"))),
            True,
        ),
        (
            "reclass on an absent id changes nothing",
            reclass_row(base, "T-404", "mover", "owner", "w", "2026-03-03")[1] != [],
            True,
        ),
        # ── THE DECLARATION THAT OUTLIVED ITS INSTRUMENT (D-3547 gap, measured 2026-11-23) ────
        (
            "EXPIRE: a declaration whose named instrument EXISTS is retired, with its pre-image journalled",
            expire_declaration(
                expire_base,
                "T-1",
                "the instrument was built",
                "2026-11-23",
                exists=lambda p: p == "scripts/check_exists.py",
            )[1],
            [],
        ),
        (
            "EXPIRE: the journalled entry records before=instrument_missing and after=None",
            [e.get("no_command_reason") for e in expire_declaration(
                expire_base, "T-1", "why", "2026-11-23",
                exists=lambda p: p == "scripts/check_exists.py")[0][ROWS_KEY][0][NARROW_KEY]][-1],
            {"before": "instrument_missing", "after": None, "date": "2026-11-23", "because": "why"},
        ),
        (
            "EXPIRE refuses when the named instrument is ABSENT (retiring would launder debt into undecidable)",
            bool(expire_declaration(
                expire_base, "T-1", "why", "2026-11-23", exists=lambda p: False)[1]),
            True,
        ),
        (
            "EXPIRE refuses a row that declares NO instrument_missing",
            bool(expire_declaration(
                expire_base, "T-2", "why", "2026-11-23", exists=lambda p: True)[1]),
            True,
        ),
        (
            "EXPIRE refuses with no tree to ask (exists=None) rather than guessing",
            bool(expire_declaration(expire_base, "T-1", "why", "2026-11-23")[1]),
            True,
        ),
        # ── THE CELL-MUTABILITY ACT (T-353): the ONE route a frozen-or-unclassified cell may move ────
        (
            "AMEND: narrowing a gate that names the owner removes exactly that fault",
            amend_row(
                amend_base,
                "T-11",
                {"gate": "none - the pipeline moves this alone"},
                "no owner word needed",
                "2026-04-04",
                declared,
            )[1],
            [],
        ),
        (
            "AMEND: narrowing a title that restates a count removes exactly that fault",
            amend_row(
                amend_base,
                "T-12",
                {"title": "a title that restates nothing"},
                "counts live in evidence",
                "2026-04-04",
                declared,
            )[1],
            [],
        ),
        (
            "AMEND: the pre-image is journalled under `narrowed`",
            bool(
                amend_row(
                    amend_base,
                    "T-11",
                    {"gate": "none - the pipeline moves this alone"},
                    "why",
                    "2026-04-04",
                    declared,
                )[0][ROWS_KEY][0].get(NARROW_KEY)
            ),
            True,
        ),
        (
            "AMEND: a record with NO hygiene fault is REFUSED (a clean cell is a rewrite, not a repair)",
            amend_row(
                amend_base,
                "T-13",
                {"title": "y"},
                "why",
                "2026-04-04",
                declared,
            )[1] != [],
            True,
        ),
        #: D-3545/BUG-1578: THE ARM THE ROUTE COULD NOT SEE. `reason_faults` is SYNTAX ONLY (D-3410), so before this a
        #: gate naming a DEAD command carried NO code the amend route could act on - the row was undecidable at the
        #: rail and clean at the writer. That dead end is not academic: D-3544 REQUIRES a declared instrument to name a
        #: command that does not exist yet, so every row it governs was landing outside the only route that repairs.
        (
            "AMEND: a gate naming a DEAD command carries the rail's absence code, so the route can SEE it",
            _decidability_codes({"gate": "run `python3 scripts/never_written.py`"}, lambda _: False),
            {INSTRUMENT_ABSENT_CODE},
        ),
        (
            "AMEND: the SAME row is fault-free once the target EXISTS - the code is the tree's answer, not the prose's",
            _decidability_codes({"gate": "run `python3 scripts/never_written.py`"}, lambda _: True),
            set(),
        ),
        (
            "AMEND: declaring instrument_missing on that row is a NARROWING - the dead end is closed",
            amend_row(
                {ROWS_KEY: [{"id": "T-1", "title": "t", "source": "s", "priority": "SHOULD", "mover": "pipeline",
                             "state": "open", "gate": "run `python3 scripts/never_written.py`"}],
                 UPDATED_KEY: "2026-01-01"},
                "T-1",
                {"no_command_reason": "instrument_missing"},
                "names the instrument it owes",
                "2026-04-04",
                declared,
                exists=lambda _: False,
            )[1],
            [],
        ),
        (
            "AMEND: BLANKING a cell is REFUSED (the BUG-478 shape)",
            amend_row(
                amend_base,
                "T-11",
                {"gate": ""},
                "why",
                "2026-04-04",
                declared,
            )[1] != [],
            True,
        ),
        (
            "AMEND: a value that leaves the SAME fault is REFUSED (it narrows nothing)",
            amend_row(
                amend_base,
                "T-11",
                {"gate": "none - still needs the owner"},
                "why",
                "2026-04-04",
                declared,
            )[1]
            != [],
            True,
        ),
        (
            "AMEND: a non-narrowing cell is REFUSED (id/source frozen; priority/mover reclass; state lifecycle)",
            amend_row(
                amend_base,
                "T-11",
                {"priority": "MUST"},
                "why",
                "2026-04-04",
                declared,
            )[1]
            != [],
            True,
        ),
        (
            "AMEND: an absent id changes nothing",
            amend_row(
                amend_base,
                "T-404",
                {"gate": "none"},
                "why",
                "2026-04-04",
                declared,
            )[1] != [],
            True,
        ),
        #: D-3521's controls. The route that did not exist is controlled in BOTH directions: the repair must be
        #: POSSIBLE (an undecidable gate amended to a command, or a row declaring its reason) and the laundering
        #: must remain IMPOSSIBLE (a command gate turned into prose). Without the second pair, "give the gate a
        #: repair route" would be indistinguishable from "let a gate lose its command".
        (
            "AMEND (D-3521): an UNDECIDABLE gate may be repaired to a command - the decline the birth gate demands now has a route",
            amend_row(
                {"tasks": [{"id": "T-11", "gate": "it will be obvious", "state": "open"}]},
                "T-11",
                {"gate": "run `python3 scripts/check_repo_integrity.py`"},
                "why",
                "2026-04-04",
                declared,
            )[1]
            == [],
            True,
        ),
        (
            "AMEND (D-3521): an undecidable row may DECLARE its reason - the second half of the birth gate's own instruction",
            amend_row(
                {"tasks": [{"id": "T-11", "gate": "none", "state": "open"}]},
                "T-11",
                {"no_command_reason": "word_owed"},
                "why",
                "2026-04-04",
                declared,
            )[1]
            == [],
            True,
        ),
        (
            "AMEND (D-3521): a COMMAND gate may NOT be turned into prose - the strict-subset rule refuses the laundering direction",
            amend_row(
                {"tasks": [{"id": "T-11", "gate": "run `python3 scripts/check_repo_integrity.py`", "state": "open"}]},
                "T-11",
                {"gate": "it will be obvious"},
                "why",
                "2026-04-04",
                declared,
            )[1]
            != [],
            True,
        ),
        (
            "AMEND (D-3521): an out-of-vocabulary reason is refused by the SAME predicate the birth gate uses",
            amend_row(
                {"tasks": [{"id": "T-11", "gate": "none", "state": "open"}]},
                "T-11",
                {"no_command_reason": "because"},
                "why",
                "2026-04-04",
                declared,
            )[1]
            != [],
            True,
        ),
        #: ── THE UNIT IS THE ACT, NOT THE CELL (D-3546/BUG-1579) ────────────────────────────────────────────────
        #: D-3544 mandates ONE transition: a prose gate becomes a gate NAMING an instrument, AND `no_command_reason`
        #: becomes `instrument_missing`. It is inherently two cells, and naming an instrument that does not exist yet
        #: IS a fault until the declaration absorbs it - so in EITHER single-cell order the row is briefly illegal.
        #: MEASURED 2026-11-17 on real row T-1: gate-first was refused for "introduces fault(s)
        #: undecidable.instrument_absent", reason-first for "the row still carries the same fault(s)
        #: undecidable.no_command". 67 verified rows were waiting behind that; this is the control that says so.
        (
            "AMEND (D-3546): the MANDATED two-cell act is ADMITTED as ONE act - the repair 67 rows were waiting for",
            amend_row(
                amend_act_base,
                "T-1",
                {
                    "gate": "python3 scripts/check_loss_origin.py - RECORD loss_origin on the census",
                    "no_command_reason": "instrument_missing",
                },
                "D-3544 requires the instrument to be NAMED",
                "2026-04-04",
                declared,
                exists=lambda _: False,
            )[1],
            [],
        ),
        (
            "AMEND (D-3546): the act is ORDER-FREE - the same two cells in the opposite insertion order decide the same",
            amend_row(
                amend_act_base,
                "T-1",
                {
                    "no_command_reason": "instrument_missing",
                    "gate": "python3 scripts/check_loss_origin.py - RECORD loss_origin on the census",
                },
                "D-3544 requires the instrument to be NAMED",
                "2026-04-04",
                declared,
                exists=lambda _: False,
            )[1],
            [],
        ),
        (
            "AMEND (D-3546): the journal carries ONE entry PER CELL - a two-cell act is two moves, not one",
            sorted(
                cell
                for entry in (
                    amend_row(
                        amend_act_base,
                        "T-1",
                        {
                            "gate": "python3 scripts/check_loss_origin.py - RECORD loss_origin on the census",
                            "no_command_reason": "instrument_missing",
                        },
                        "why",
                        "2026-04-04",
                        declared,
                        exists=lambda _: False,
                    )[0][ROWS_KEY][0].get(NARROW_KEY)
                    #: .get, not []: a REFUSED act returns the document untouched, so an indexing control would
                    #: CRASH on the refusal instead of FAILING - and a crash is a red for an undeclared reason,
                    #: which the mutation gate reads as "not a control" (BUG-492's rule, applied to a control).
                    or []
                )
                for cell in entry
            ),
            ["gate", "no_command_reason"],
        ),
        (
            "AMEND (D-3546): an act that INTRODUCES a fault is still refused - atomicity is not leniency",
            amend_row(
                amend_mixed_base,
                "T-2",
                {"title": "a title that restates nothing", "gate": "it will be obvious"},
                "why",
                "2026-04-04",
                declared,
            )[1]
            != [],
            True,
        ),
        (
            "AMEND (D-3546): an act naming a NON-narrowing cell is refused, and the refusal NAMES that cell",
            any(
                "priority" in message
                for message in amend_row(
                    amend_act_base,
                    "T-1",
                    {"gate": "x", "priority": "MUST"},
                    "why",
                    "2026-04-04",
                    declared,
                )[1]
            ),
            True,
        ),
        (
            "AMEND (D-3546): an act of ONLY no-ops is refused (nothing can ride in as a silent no-change)",
            amend_row(
                amend_act_base,
                "T-1",
                {"gate": "RECORD loss_origin ON THE CENSUS AND RE-EXTRACT THE 19 DIRTY_LOSSY BOOKS"},
                "why",
                "2026-04-04",
                declared,
            )[1]
            != [],
            True,
        ),
        (
            "AMEND (D-3546): an EMPTY act is refused - a repair that moves no cell repairs nothing",
            amend_row(amend_act_base, "T-1", {}, "why", "2026-04-04", declared)[1] != [],
            True,
        ),
    ]
    #: T-428's controls, and their fixtures are the three refusals this writer actually made on 2026-11-15 - a
    #: known answer taken from a real failure outranks one invented for a test (D-3038's discipline, applied inward).
    _gate = lambda rec: add_row(base, rec, "2026-04-04", declared, FIXTURE_KNOWN)[1]  # noqa: E731 - a control's own table
    controls.extend(
        [
            ("VALIDATE: a legal record is ADMITTED by the same gate --add runs", _gate(clean), []),
            (
                "VALIDATE: `mover` outside the declared vocabulary is REFUSED (the T-426 refusal, reconstructed)",
                bool(_gate(dict(clean, id="T-9", mover="governance"))),
                True,
            ),
            (
                "VALIDATE: a missing required cell is REFUSED and the message NAMES it (the T-425 refusal)",
                any("'id'" in f for f in _gate({k: v for k, v in clean.items() if k != ID_KEY})),
                True,
            ),
            (
                "VALIDATE: a count restated in a cell is REFUSED by the face's own oracle (the T-427 refusal)",
                bool(_gate(dict(clean, id="T-10", why="closes 6,578 rows of the register"))),
                True,
            ),
            (
                "VALIDATE: the next free id is max+1, and the id space is EXTENDED (a gap is never reused)",
                next_free_task_id({ROWS_KEY: [{"id": "T-1"}, {"id": "T-7"}], UPDATED_KEY: "2026-01-01"}),
                "T-8",
            ),
            #: T-428: the three mutating routes PREVIEWED a row COUNT, which answers a question nobody asked. These
            #: controls assert what a preview must now say: the CELLS that would move, the row that would be added,
            #: nothing when nothing moves, and a loud line when a route would delete a row no route may delete.
            (
                "PREVIEW: a CLOSE is described by the cells it moves, not by a row count (T-428)",
                describe_docs(
                    {ROWS_KEY: [{"id": "T-1", "state": "open", "priority": "MUST"}]},
                    {ROWS_KEY: [{"id": "T-1", "state": "done", "priority": "MUST", "closed": "2026-11-15"}]},
                ),
                ["T-1: closed None -> '2026-11-15'; state 'open' -> 'done'"],
            ),
            (
                "PREVIEW: an ADD is described as the NEW row it would append",
                describe_docs({ROWS_KEY: []}, {ROWS_KEY: [{"id": "T-2", "priority": "SHOULD",
                                                            "mover": "pipeline", "state": "open"}]}),
                ["T-2: NEW row (SHOULD, pipeline, open)"],
            ),
            (
                "PREVIEW: two IDENTICAL documents describe NO change (a plan cannot invent one)",
                describe_docs({ROWS_KEY: [{"id": "T-1", "state": "open"}]},
                              {ROWS_KEY: [{"id": "T-1", "state": "open"}]}),
                [],
            ),
            (
                "PREVIEW: a row present before and ABSENT after is reported as a FAULT, never as a quiet removal",
                bool(describe_docs({ROWS_KEY: [{"id": "T-1", "state": "open"}]}, {ROWS_KEY: []})),
                True,
            ),
            (
                "PROOF: an untouched file is byte-stable, and a written one is NOT (both directions)",
                (
                    bytes_stable(REGISTER, REGISTER.read_bytes()),
                    bytes_stable(REGISTER, REGISTER.read_bytes() + b"x"),
                ),
                (True, False),
            ),
        ]
    )
    failed = [name for name, got, want in controls if got != want]
    for name in failed:
        print("  FAIL " + name)
    print(
        "task-register controls: "
        + str(len(controls) - len(failed))
        + "/"
        + str(len(controls))
        + " known-answer control(s) fire"
    )
    return 1 if failed else 0


def _cell_pairs(raw: list[str] | None) -> tuple[dict[str, str], list[str]]:
    """Parse repeated `--set CELL=VALUE` flags into ONE act of cells (D-3546).

    A repeated flag is not a convenience, it is the SHAPE the repair has: `amend_row` takes a set, and a CLI that
    could only express one cell would make the mandated two-cell transition inexpressible at the ONLY place an
    operator can perform it - which is precisely how BUG-1579 survived a full day of one-cell refusals.

    A cell named twice in one act is REFUSED rather than last-wins: "which of the two values is the repair" is a
    question the writer must not answer on the operator's behalf.

    Args:
        raw: the `--set` strings as argparse collected them, in command-line order, or None.

    Returns:
        The act as `{cell: value}`, plus one message per malformed or repeated flag (empty when the act is readable).
    """
    cells: dict[str, str] = {}
    bad: list[str] = []
    for item in raw or []:
        cell, sep, value = item.partition("=")
        cell = cell.strip()
        if not sep or not cell:
            bad.append("--set " + repr(item) + " is not CELL=VALUE - a cell with no value names nothing")
            continue
        if cell in cells:
            bad.append(
                "--set names "
                + cell
                + " twice in ONE act - an act is a set, so a cell appears once and no writer picks a winner"
            )
            continue
        cells[cell] = value.strip()
    return cells, bad


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(add_help=True)
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--close", metavar="T-id")
    ap.add_argument("--add", metavar="RECORD.yaml")
    ap.add_argument("--validate", metavar="RECORD.yaml")
    ap.add_argument("--reclass", metavar="T-id")
    ap.add_argument("--amend", metavar="T-id")
    ap.add_argument(
        "--expire",
        metavar="T-id",
        help="retire an instrument_missing declaration whose named instrument the tree now HOLDS (D-3547 gap)",
    )
    ap.add_argument("--set", metavar="CELL=VALUE", action="append")
    ap.add_argument("--because")
    ap.add_argument("--evidence")
    ap.add_argument("--by")
    ap.add_argument("--date")
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args(argv)
    if args.selftest:
        return selftest()
    if args.validate:
        return validate_row(args.validate)
    if args.check or not (args.close or args.add or args.reclass or args.amend or args.expire):
        return check()
    date = args.date or today()
    #: T-428: the PRE-IMAGE is read once, before any route runs, and its BYTES are kept. The plan is described
    #: against this document and the file is compared against these bytes afterwards, so a preview cannot write and a
    #: plan cannot describe a change it did not make.
    pre_doc: dict = load()
    pre_bytes: bytes = REGISTER.read_bytes()
    if args.reclass:
        reclass_cells, reclass_bad = _cell_pairs(args.set)
        if reclass_bad:
            for msg in reclass_bad:
                print("  !! " + msg)
            print("REFUSED: nothing was written (C16)")
            return 1
        #: A reclass moves ONE attribute: `mover` and `priority` are two classifications, and an act that set both
        #: would have to answer which of them the reason justifies. The act form exists for the NARROWING route,
        #: whose mandated repairs are inherently multi-cell; it is not a licence to bundle reclassifications.
        if len(reclass_cells) != 1 or not args.because:
            print(
                "FAIL-CLOSED (C16): --reclass requires exactly one --set CELL=VALUE and --because <reason> - a "
                "re-label without a reason is a silent rewrite of what the task IS"
            )
            return 1
        (cell, value), = reclass_cells.items()
        doc, bad = reclass_row(pre_doc, args.reclass, cell, value, args.because, date)
    elif args.amend:
        amend_cells, amend_bad = _cell_pairs(args.set)
        if amend_bad:
            for msg in amend_bad:
                print("  !! " + msg)
            print("REFUSED: nothing was written (C16)")
            return 1
        if not (amend_cells and args.because):
            print(
                "FAIL-CLOSED (C16): --amend requires at least one --set CELL=VALUE and --because <reason> - a "
                "narrowing without a reason is a silent rewrite of what the row IS"
            )
            return 1
        doc, bad = amend_row(
            pre_doc,
            args.amend,
            amend_cells,
            args.because,
            date,
            declared_hygiene(),
            exists=tree_exists(),
        )
    elif args.expire:
        if not args.because:
            print(
                "FAIL-CLOSED (C16): --expire requires --because - a retired declaration with no reason is a"
                " statement deleted, not a statement corrected"
            )
            return 1
        doc, bad = expire_declaration(pre_doc, args.expire, args.because, date, exists=tree_exists())
    elif args.close:
        if not args.evidence:
            print(
                "FAIL-CLOSED (C16): --close requires --evidence - a closure with no why is a state with no cause"
            )
            return 1
        doc, bad = close_row(pre_doc, args.close, args.evidence, args.by, date)
    else:
        record = _read_record(args.add)
        if record is None:
            return 1
        doc, bad = add_row(pre_doc, record, date, declared_hygiene(), known_decision_ids())
    if bad:
        for fault in bad:
            print("  !! " + fault)
        print("REFUSED: nothing was written (C16)")
        return 1
    after = faults(doc)
    if after:
        for fault in after:
            print("  !! " + fault)
        print("REFUSED: the document would not be structurally legal (C16)")
        return 1
    if not args.apply:
        #: T-428: the plan names the CELLS, and the preview is PROVED not to have written. The count stays on the
        #: first line because it is the number the write will report, and the proof follows because "nothing changed
        #: without --apply" is a claim about the code path, not a reading of the file.
        change: list[str] = describe_docs(pre_doc, doc)
        print("plan: " + str(len(rows(doc))) + " row(s) would be written; nothing changed without --apply")
        for line in change or ["(the route planned NO change - it was admitted, and moved nothing)"]:
            print("  would move  " + line)
        if not bytes_stable(REGISTER, pre_bytes):
            print(
                "FAIL-CLOSED (C16/T-428): the register's BYTES MOVED during a PREVIEW - a planner that writes is a"
                " silent writer, and this preview is refused exactly like a refused --close"
            )
            return 1
        print("  proof       " + REGISTER.name + " is byte-identical to its pre-image (" + str(len(pre_bytes))
              + " bytes) - the preview wrote nothing")
        return 0
    write(doc)
    print(
        "wrote "
        + REGISTER.name
        + ": "
        + str(len(rows(doc)))
        + " row(s), updated="
        + date
        + ", writer="
        + WRITER
    )
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
