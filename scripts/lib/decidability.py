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
"""

from __future__ import annotations

import re

#: The CLOSED vocabulary. A reason outside this tuple is a fault, never an exemption (declared codes, never prose).
REASONS: tuple[str, ...] = ("word_owed", "third_party_owed", "instrument_missing")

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
    return []
