#!/usr/bin/env python3
"""decidability.py — THE ONE HOME OF "WHAT MAKES A CLOSE CONDITION READABLE".

T-359's finding was that 65 of 77 live task rows decide by prose: a `gate` that names no command cannot be
READ by an instrument, only re-derived by a person, so "is this done?" costs a re-reading of the repository. The
remedy has two halves and they must not become two vocabularies:

  * a PURE predicate any writer can ask before a row exists (`reason_faults`) — syntactic only, because
    `gov_sync.task_faults_coded` is declared pure and D-3410 already ruled that an existence test inside a pure
    oracle makes it impure AND false-faults every fixture;
  * an I/O rail that asks the tree whether the named command EXISTS (`scripts/check_task_decidability.py`).

So THIS module holds the vocabulary and the syntax, and nothing here touches the disk. The reasons are three and
there is no fourth: "no command" is otherwise indistinguishable from "nobody looked", which is the whole defect.

WHY THREE. `word_owed` — the close condition is a human's signature, so no instrument may invent one.
`third_party_owed` — the answer lives in a system this tree does not control (a provider, a vendor, a jurisdiction).
`instrument_missing` — an instrument SHOULD exist and does not yet, which is a task of its own rather than an
excuse. Each names WHO owes the missing command; a fourth reason would have to be vaguer than all three, and a
vocabulary that admits a vague member stops being a closure.

`instrument_missing` MUST NAME ITS INSTRUMENT (D-3544, BUG-1577). An instrument that is missing is a COMMAND, so it
has a PATH, and a declaration that names no path can be neither checked nor expired: the row says "something should
exist", forever, and the day it exists nobody can tell. The lawful form is therefore the SUBJECT-BEARING one - the
`gate` names the command that should exist and `no_command_reason: instrument_missing` declares it absent - and it
carries its own expiry, because the rail flips `declared.instrument_missing` to `decidable.command` by itself the
day the path appears. MEASURED 2026-11-17: T-378 was the only row in the tree declaring this reason with no subject,
and because a DECLARED row carries no fault code it could not be amended by any route - so the rule's first effect
was to make an unrepairable row repairable. The other two reasons are EXEMPT on purpose: a human signature and a
third party's release have no path to name, and demanding one would be decoration the rail could never check.
"""

from __future__ import annotations

import re
from collections.abc import Callable

#: The reason names, ONCE. Each has a home here so the vocabulary, the subject rule and every caller read the same
#: string; the rail's closed-vocabulary control deliberately keeps its own literals, because a control that reads
#: the constant it is controlling proves nothing.
WORD_OWED: str = "word_owed"
THIRD_PARTY_OWED: str = "third_party_owed"
INSTRUMENT_MISSING: str = "instrument_missing"

#: The CLOSED vocabulary. A reason outside this tuple is a fault, never an exemption (declared codes, never prose).
REASONS: tuple[str, ...] = (WORD_OWED, THIRD_PARTY_OWED, INSTRUMENT_MISSING)

#: The reasons whose subject is a COMMAND and must therefore be NAMED. The other two are exempt: their subject is a
#: person and a third party, and a path requirement there would be a rule no reader could ever check.
NEEDS_SUBJECT: tuple[str, ...] = (INSTRUMENT_MISSING,)

#: A command SHAPE, not a command: the existence question belongs to the rail that can ask the tree (D-3410).
#: Backticks are optional because a gate written without them is still a gate nobody can run.
CMD_RE = re.compile(
    r"(?:^|[\s`(])(?:python3|python|bash|sh)\s+(?!-)([A-Za-z0-9_.][A-Za-z0-9_./ -]*?\.(?:py|sh))"
)
JUST_RE = re.compile(r"(?:^|[\s`(])just\s+([a-z][a-z0-9-]+)")


def names_command(gate: object) -> bool:
    """True when the cell names a runnable target. SYNTAX ONLY - this says nothing about whether it exists."""
    text = str(gate or "")
    return bool(CMD_RE.search(text) or JUST_RE.search(text))


def command_targets(gate: object) -> tuple[list[str], list[str]]:
    """The script paths and just recipe names a gate names, in order. For the rail, never for the birth gate."""
    text = str(gate or "")
    return ([c.strip() for c in CMD_RE.findall(text)], JUST_RE.findall(text))


def first_target(gate: object) -> tuple[str, str] | None:
    """THE instrument the gate names FIRST - ("script"|"just", name) - or None when it names none (BUG-1581).

    MEASURED 2026-11-17, one act after 67 declarations were written: T-5's gate reads "python3
    scripts/check_boot_calibration.py - RUN the resolver at engine boot (or on `just health`) so a fresh install
    calibrates itself". The row's instrument is the script, which does not exist; the recipe is a SIDE MENTION, in
    brackets, describing where the answer would also be visible. `command_targets` returns both, the rail resolves
    ANY of them, and `just health` exists - so the row was read as DECIDABLE and the false green was invisible for
    exactly the reason every mute here is invisible: the number moved in the flattering direction and nothing
    contradicted it. A later mention cannot pay a row; the instrument is the one the gate names FIRST, which is the
    one an author wrote down to be run.

    The two shapes are the SAME regexes `command_targets` uses, because two spellings of "what counts as a command"
    is how a reader and a writer begin to disagree (C12). Ordering is by position in the text, across both kinds -
    a gate that names `just x` before `scripts/y.py` means `just x`.
    """
    text = str(gate or "")
    found: list[tuple[int, str, str]] = [
        (m.start(), "script", m.group(1).strip()) for m in CMD_RE.finditer(text)
    ]
    found.extend((m.start(), "just", m.group(1)) for m in JUST_RE.finditer(text))
    if not found:
        return None
    _, kind, name = min(found, key=lambda item: item[0])
    return kind, name


def absent_targets(gate: object, exists: Callable[[str], bool]) -> list[str]:
    """The command targets a gate NAMES that the tree does not hold - the rail's question, asked by a caller that can.

    INJECTED, not looked up (the pattern BUG-1575/D-3520 established for the index-presence question): the module
    stays I/O-free so a control can drive both answers without a repository, and the caller that HAS a tree passes
    one. D-3410 forbids an existence test inside the BIRTH oracle, and this keeps that promise while giving the
    REPAIR route - which is a writer, not an oracle, and may look - the same question.
    """
    scripts, justs = command_targets(gate)
    return [name for name in scripts + justs if not exists(name)]


def reason_faults(record: dict, reasons: tuple[str, ...] = REASONS) -> list[str]:
    """The PURE birth rule: a row must name a command or declare one of the three reasons. Never a guess.

    Returns an empty list for a decidable row AND for a row that DECLARES why it cannot be (BUG-492 both
    directions: refuse the undecidable row, stay quiet on the declared one). A reason outside the vocabulary is
    refused here, because an out-of-vocabulary reason is a free-text excuse wearing a declared code's clothes.
    """
    reason = record.get("no_command_reason")
    if reason in (None, ""):
        if names_command(record.get("gate")):
            return []
        return [
            "undecidable at birth: `gate` names no runnable command, so nothing can read this row closed - "
            "name one, or declare `no_command_reason` as one of " + " | ".join(reasons)
        ]
    if str(reason) not in reasons:
        return [
            "no_command_reason "
            + repr(reason)
            + " is not a declared reason ("
            + " | ".join(reasons)
            + ") - an out-of-vocabulary reason is an excuse, not a declaration"
        ]
    if str(reason) in NEEDS_SUBJECT and not names_command(record.get("gate")):
        return [
            "no_command_reason "
            + repr(reason)
            + " names no instrument: `gate` carries no command shape, so the row says an instrument is missing "
            "without saying WHICH - a declaration with no subject can be neither checked nor expired. Name the "
            "command that should exist (`python3 scripts/<name>.py` or `just <recipe>`); the rail then flips this "
            "row from declared to decidable by itself the day it does"
        ]
    return []
