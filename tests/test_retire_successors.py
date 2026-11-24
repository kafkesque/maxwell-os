"""tests/test_retire_successors.py — BUG-1735: the successor-join's refusal + decisive + full-set contract."""
from __future__ import annotations

import pytest

from pipeline.retire_successors import (
    SuccessorRefused,
    evidence_overlap,
    part_membership,
    retire_successors,
)


def _fb(fb_id: str, name: str, evidence: list[str], source_ids: object = ("s1",)) -> dict:
    return {"fb_id": fb_id, "name": name, "source_ids": list(source_ids), "evidence_passages": evidence}


def _row(fb_id: str, name: str, evidence: list[str], segs: list[str] | None = None) -> dict:
    r = _fb(fb_id, name, evidence)
    r["source_segments"] = segs or []
    return r


def test_refuse_zero_overlap_is_the_control():
    """The ONE case that means the concept did not survive: evidence matches NO successor -> refuse, never default."""
    retired = [_row("r1", "Old Principle", ["Evidence A", "Evidence B"])]
    successors = [
        _fb("s1", "Unrelated One", ["Totally different passage"]),
        _fb("s2", "Unrelated Two", ["Another unrelated passage"]),
    ]
    with pytest.raises(SuccessorRefused, match="matches NO successor"):
        retire_successors(retired, successors)


def test_decisive_picked_by_max_overlap():
    """The decisive successor is the one with the GREATEST shared evidence, not the first seen."""
    retired = [_row("r1", "Old Principle", ["Evidence A", "Evidence B", "Evidence C"])]
    successors = [
        _fb("s1", "Partial", ["Evidence A"]),
        _fb("s2", "Full", ["Evidence A", "Evidence B", "Evidence C"]),
        _fb("s3", "AlsoPartial", ["Evidence A", "Evidence B"]),
    ]
    (plan,) = retire_successors(retired, successors)
    assert plan["superseded_by"] != "s1"
    assert plan["overlaps"][plan["superseded_by"]] == 3


def test_tie_break_by_identity_key_is_deterministic():
    """Equal overlap is broken by ascending identity_key, so the same input is byte-identical every run."""
    retired = [_row("r1", "Old Principle", ["Evidence A"])]
    successors = [
        _fb("s1", "Tie B", ["Evidence A"]),
        _fb("s2", "Tie A", ["Evidence A"]),
    ]
    first = retire_successors(retired, successors)
    second = retire_successors(retired, successors)
    assert first == second
    keys = list(first[0]["overlaps"])
    # the decisive key must be the SMALLEST identity_key among the tied successors
    assert first[0]["superseded_by"] == min(keys)


def test_full_successor_set_is_recorded_for_the_receipt():
    """The scalar pointer keeps the DECISIVE successor; the receipt keeps the FULL set (the others)."""
    retired = [_row("r1", "Old Principle", ["Evidence A", "Evidence B"])]
    successors = [
        _fb("s1", "Carrier One", ["Evidence A"]),
        _fb("s2", "Carrier Two", ["Evidence B"]),
    ]
    (plan,) = retire_successors(retired, successors)
    assert len(plan["successor_set"]) == 2
    assert set(plan["successor_set"]) == set(plan["overlaps"])


def test_empty_retired_list_is_refused():
    with pytest.raises(SuccessorRefused, match="empty retired-row list"):
        retire_successors([], [_fb("s1", "X", ["e"])])


def test_empty_successor_list_is_refused():
    with pytest.raises(SuccessorRefused, match="empty successor list"):
        retire_successors([_row("r1", "X", ["e"])], [])


def test_evidence_overlap_is_normalized_and_set_shaped():
    """Case and whitespace differences are the SAME passage; duplicates do not inflate the count."""
    a = _fb("a", "A", ["  Evidence   One ", "EVIDENCE ONE"])
    b = _fb("b", "B", ["evidence one", "evidence two"])
    assert evidence_overlap(a, b) == 1


def test_part_membership_maps_evidence_segments_to_successor_parts():
    rows = [_row("r1", "P", ["e"], segs=["seg1", "seg2", "seg_gone"])]
    part_map = {"seg1": "part_a", "seg2": "part_a", "seg3": "part_b"}
    assert part_membership(rows, part_map) == {"r1": ["part_a"]}
