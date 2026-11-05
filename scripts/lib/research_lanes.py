"""research_lanes.py - ONE reader for the declared lane taxonomy (D-3335), and no writer at all.

WHY THIS MODULE EXISTS. A LANE is the unit a canary judges and a research brief round-robins: one KIND of answer,
never one tool. Until D-3335 the set lived as a tuple inside `scripts/research_ref.py` -
`LANES = ("papers", "code", "registry", "web")` - which meant adding a lane was an edit to a transport and the
register could not see its own taxonomy (C12: a vocabulary in code is a vocabulary no reviewer can re-judge).

WHY A LANE CARRIES A `state`. A lane the owner has decided AGAINST must remain VISIBLE as parked. Deleting it is
the one option that is forbidden, because an absent lane and a lane nobody ever declared read identically: the next
reader cannot tell "we measured this and stopped" from "we forgot", and the only artifact that would justify
re-entry (the reading) is gone with it. So `live` means asked-and-walked, `parked` means decided-against-and-
printed-on-every-run, and this module is what makes the distinction mechanical instead of a comment.

WHAT THIS MODULE REFUSES. A lane object with no `state` is refused rather than defaulted: a default here would
mean the loudest possible state (live) is what a typo produces. A lane with a blank `answers`, and a PARKED lane
with no `parked_on` decision, are refused for the same reason - a lane that cannot say what KIND of answer it is has
not been declared, it has been named, and a park nobody signed is indistinguishable from a lane that stopped working.
(An earlier draft of this docstring also claimed a check comparing a lane's key against a `from:` pointer. No such
field exists on a lane and the check was never written; named here because a docstring that describes an absent
guard is the same defect class as a register that cites a bug it does not carry.)
"""

from __future__ import annotations

from typing import Any

WRITER = "scripts/lib/research_lanes.py"

#: The declared states. `live` is asked and walked; `parked` is neither, and is printed by name on every canary
#: run so the absence is a decision on the record rather than an amnesia.
LANE_STATES = ("live", "parked")


def lane_register(document: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """The `lanes:` block of the register, refused unless every lane object is answerable.

    Raises SystemExit - not ValueError - because every caller is a command-line verb whose only correct response to
    an unreadable taxonomy is to stop: a run that continued would be querying a lane set it invented.
    """
    block = document.get("lanes")
    if not isinstance(block, dict) or not block:
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): config/research_sources.yaml#lanes is absent - the lane set "
                         "is DECLARED, never typed; a tool that invents one cannot report on it (D-3335)")
    for name, lane in block.items():
        if not isinstance(lane, dict):
            raise SystemExit("FAIL-CLOSED (" + WRITER + "): lane " + repr(name) + " is not an object - every lane "
                             "carries a state and an `answers` line, and a bare name is a heading, not a lane")
        state = str(lane.get("state") or "")
        if state not in LANE_STATES:
            raise SystemExit("FAIL-CLOSED (" + WRITER + "): lane " + repr(name) + " declares state " + repr(state)
                             + " and the declared states are " + str(list(LANE_STATES)) + " - refusing to DEFAULT to "
                             "`live`, because the loudest state may not be what a typo produces")
        if not str(lane.get("answers") or "").strip():
            raise SystemExit("FAIL-CLOSED (" + WRITER + "): lane " + repr(name) + " declares no `answers` - a lane "
                             "that cannot say what KIND of answer it is has been named, not declared")
        if state == "parked" and not str(lane.get("parked_on") or "").strip():
            raise SystemExit("FAIL-CLOSED (" + WRITER + "): lane " + repr(name) + " is PARKED with no `parked_on` "
                             "decision - a park nobody signed is indistinguishable from a lane that stopped working, "
                             "which is the whole reason a park is written down")
    return {str(name): dict(lane) for name, lane in block.items()}


def lanes(document: dict[str, Any]) -> tuple[str, ...]:
    """Every declared lane, in register order."""
    return tuple(lane_register(document))


def lane_state(document: dict[str, Any], lane: str) -> str:
    """The declared state of one lane, in register order and without a default."""
    block = lane_register(document).get(lane)
    if block is None:
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): lane " + repr(lane) + " is not declared in "
                         "config/research_sources.yaml#lanes (" + ", ".join(lanes(document)) + ") - a lane nobody "
                         "declared has no doors and would read as an empty result, which is the shape of a lie")
    return str(block.get("state") or "")


def live_lanes(document: dict[str, Any]) -> tuple[str, ...]:
    """The lanes the schedule may ask and the brief may walk."""
    return tuple(name for name, block in lane_register(document).items() if str(block.get("state")) == "live")


def never_evidence_hosts(document: dict[str, Any]) -> dict[str, list[str]]:
    """The declared never-evidence host denylist, refused unless every class is a non-empty list of host suffixes.

    D-3340 (carried from T-329/T-330): a login wall, an account portal or a consent interstitial is structurally
    not a source, and the brief refuses such a candidate BEFORE it becomes a row. The classes are DECLARED here in
    the register and never typed in code (C12): an absent block, a non-list class or an empty class fails closed,
    because a denylist that silently read as "refuse nothing" would be the exact slop this exists to prevent (C16).
    """
    block = document.get("never_evidence_hosts")
    if not isinstance(block, dict) or not block:
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): config/research_sources.yaml#never_evidence_hosts is absent "
                         "- the denylist is DECLARED, never typed; a brief that refuses nothing would carry a login "
                         "wall as evidence (D-3340)")
    out: dict[str, list[str]] = {}
    for cls, entries in block.items():
        if not isinstance(entries, list) or not entries:
            raise SystemExit("FAIL-CLOSED (" + WRITER + "): never-evidence class " + repr(cls) + " is not a "
                             "non-empty list of host suffixes - an empty class is a declared nothing (D-3340)")
        out[str(cls)] = [str(entry).strip().lower() for entry in entries if str(entry).strip()]
    return out
