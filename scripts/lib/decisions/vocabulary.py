"""What a decisions record's WORDS mean: the canonical state vocabulary, its join to
config/decisions_policy.yaml, and the spelling debt that join exposes.

WHY THIS IS ITS OWN MODULE. BUG-483 was a state in use and undeclared; D-2645 added the revocation states;
`--canonicalise-states` exists to pay the spelling debt down by an in-place splice (BUG-583). All three are
one question asked of one fact - "is this record's `state:` cell a word the policy declares, spelled the way
the policy spells it?" - and one home is what stops the rail, the route and the census holding three opinions
about it (C12/D-2642). Reads the policy file; writes nothing.
"""

from __future__ import annotations

import re

import yaml

from .constants import POLICY_YAML, ROOT, STATES


def normalized_id(record: dict) -> str:
    """Return the record's id with the dash spelling collapsed: `D-331` and `D331` are ONE token (C21)."""
    return str(record.get("id") or "").strip().replace("D-", "D").upper()


def canonical_state(record: dict) -> str:
    """Return the record's canonical state, or FAIL CLOSED (BUG-483).

    The previous `or "ACTIVE"` default silently re-labelled 62 of 766 records - 59 carried their state
    under a legacy `status:` key and 3 carried none - so the census block was wrong while the rail
    reported "in sync". A defaulted ruler is not a ruler (D-404); an uncounted record is not a record.
    """
    raw = record.get("state")
    if raw is None or not str(raw).strip():
        legacy = sorted(set(record) & {"status", "decision_state"})
        raise SystemExit(
            f"FAIL-CLOSED (BUG-483): decision {record.get('id')!r} carries no canonical 'state:' key "
            f"(legacy keys present: {legacy or 'none'}) - it would be silently counted as ACTIVE. "
            f"Normalise the record; do not re-introduce a default."
        )
    state = str(raw).strip().upper()
    if state not in STATES:
        raise SystemExit(
            f"FAIL-CLOSED (BUG-483): decision {record.get('id')!r} state {raw!r} is not canonical; "
            f"one of {STATES}"
        )
    return state


def vocabulary_problems() -> list[str]:
    """Join the canonical STATE vocabulary to the revocation ontology's DECLARED states (D-2646).

    A rule about which whole-record states exist has exactly ONE implementation. If the policy declares a state
    this vocabulary cannot count, a record carrying it would be counted as nothing while the rail printed
    "in sync" - the BUG-483 shape (a defaulted ruler is not a ruler). So the join fails LOUDLY in both
    directions, and an ABSENT rules file is the error rather than a default (D-2644).
    """
    if not POLICY_YAML.exists():
        return [POLICY_YAML.relative_to(ROOT).as_posix() + ": absent - the revocation ontology's RULES file is "
                "missing, so the state vocabulary cannot be joined to anything (D-2645)"]
    policy = yaml.safe_load(POLICY_YAML.read_text(encoding="utf-8")) or {}
    revocation = policy.get("revocation") or {}
    if "whole_record_states" not in revocation:
        return [POLICY_YAML.relative_to(ROOT).as_posix() + "#revocation.whole_record_states: not declared - the "
                "set of whole-record states must be declared where a reader can FAIL on it (D-2644)"]
    problems: list[str] = []
    for state in [str(v).strip().upper() for v in (revocation.get("whole_record_states") or [])]:
        if state not in STATES:
            problems.append(
                POLICY_YAML.relative_to(ROOT).as_posix() + " declares whole-record state " + repr(state)
                + " that the canonical vocabulary does not carry - add it to STATES or drop the rule "
                "(two declarations of one fact is the defect, D-2646)"
            )
    return problems


def control_slug(name: str) -> str:
    """The control's name as a marker a mutation can be SEEN to red through (D-2676 iv)."""
    return re.sub(r"[^a-z0-9]+", "_", name.strip().lower()).strip("_")


def legacy_spelling_ids() -> list[str] | None:
    """The identity-pinned legacy state spellings, read from the RULES file; None when the block is absent."""
    if not POLICY_YAML.exists():
        return None
    policy = yaml.safe_load(POLICY_YAML.read_text(encoding="utf-8")) or {}
    ids = (policy.get("state_vocabulary") or {}).get("legacy_non_canonical_ids")
    return None if ids is None else [normalized_id({"id": v}) for v in ids]


def spelling_problems(decisions: list, pinned: list[str] | None = None) -> list[str]:
    """BUG-583: a state is ONE value with ONE spelling, and a second spelling is a fault a reader can FAIL on.

    canonical_state() upper-cases, so the census was right while the BYTES carried two forms of one state - the
    BUG-572 family one level down. Rules live in config/decisions_policy.yaml#state_vocabulary (ONE home, C12);
    the spellings already on disk are pinned BY IDENTITY and the pin is SHRINK-ONLY: a pinned id that is
    canonical now is a STALE declaration (D-405), which is the other direction of the same join.
    """
    if pinned is None:
        pinned = legacy_spelling_ids()
        if pinned is None:
            return [POLICY_YAML.relative_to(ROOT).as_posix() + "#state_vocabulary.legacy_non_canonical_ids: not "
                    "declared - the rule that a state has ONE spelling must live where a reader can FAIL on it "
                    "(D-2644/BUG-583)"]
    pin = set(pinned)
    problems: list[str] = []
    for record in decisions:
        raw = str(record.get("state") or "").strip()
        if not raw:
            continue  # canonical_state() refuses a record with no state at all (BUG-483)
        if raw == canonical_state(record):
            if normalized_id(record) in pin:
                problems.append(normalized_id(record) + ": pinned as a legacy non-canonical spelling, but the "
                                "record is canonical now - a pin that describes nothing is a STALE declaration "
                                "(D-405/BUG-583)")
            continue
        if normalized_id(record) not in pin:
            problems.append(normalized_id(record) + ": state " + repr(raw) + " is a SECOND spelling of "
                            + repr(canonical_state(record)) + " - canonicalise it, or pin the id BY IDENTITY in "
                            "config/decisions_policy.yaml#state_vocabulary.legacy_non_canonical_ids (BUG-583)")
    return problems


def legacy_spelling_route() -> str | None:
    """The DECLARED home of the in-place route, read from the RULES file; None when it is not declared (C12).

    An in-place edit of an append_only artifact is a RULE, not a capability: it lives where a reader can FAIL on
    it, so a writer cannot grant itself the exception by being willing to take it (D-2655/BUG-583).
    """
    if not POLICY_YAML.exists():
        return None
    policy = yaml.safe_load(POLICY_YAML.read_text(encoding="utf-8")) or {}
    route = (policy.get("state_vocabulary") or {}).get("canonicalisation_route")
    return None if route is None else str(route)


def policy_states(kind: str) -> list:
    """The states config/decisions_policy.yaml DECLARES - read from its ONE home, never re-typed here (C12).

    kind='graph' answers what a reader may REST on (in_force_states + not_in_force_states, D-2682); anything else
    answers what the revocation ontology recognises as a whole-record withdrawal (D-2645). One home, one reader.
    """
    doc = yaml.safe_load(POLICY_YAML.read_text(encoding="utf-8")) or {}
    if kind == "graph":
        graph = doc.get("graph") or {}
        return list(graph.get("in_force_states") or []) + list(graph.get("not_in_force_states") or [])
    return list((doc.get("revocation") or {}).get("whole_record_states") or [])
