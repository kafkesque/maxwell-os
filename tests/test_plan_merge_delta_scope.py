"""tests/test_plan_merge_delta_scope.py — BUG-1732: a DELTA run and the retirement rule must not destroy each other.

THE DEFECT THIS FILE GUARDS (MEASURED 2026-11-24). `plan_merge` retires a previous row as `stale_source` when its
book is in scope and its identity did not come back. Under a FULL re-extraction that is sound. Under a DELTA it is
not: `incoming` omits every cluster the delta skipped ON PURPOSE, so "absent from incoming" stops meaning "did not
survive" and starts meaning "was not attempted". The store serves 3,401 rows and the delta targets 1,316, so at
least 2,085 rows (61.3%) would have been retired by a run that never re-read them — and `conservation()` satisfies
its identity exactly while they leave, which is why no arithmetic check could have caught it.

THE RULE (declared in config/supersede_merge.yaml#supersede.merge_scope): the retirement scope of a generation is
its TARGET SET, not a book anchor. The kind of run is DECLARED by the caller and refused if absent, because a
delta's `incoming` is a perfectly well-formed full re-extraction of the targets it did cover.
"""
from __future__ import annotations

import pytest

from pipeline.supersede_merge import MergePlanRefused, plan_merge


def _row(fb_id: str, name: str, book: str, clusters: list[str]) -> dict:
    """Return a stored-row shape: identity is (name, source_ids) and the unit is `source_clusters`."""
    return {"fb_id": fb_id, "name": name, "definition": f"{name} definition.",
            "source_ids": [f"sid-{fb_id}"], "source_books": [book], "source_clusters": clusters,
            "evidence_passages": [f"{name} evidence."]}


def _previous() -> list[dict]:
    """Four rows: two in the delta's target set, two whose extraction units the delta SKIPPED."""
    return [
        _row("f1", "Framing Effect", "BookA", ["cluster_1"]),   # targeted, comes back reworded -> superseded
        _row("f2", "Loss Aversion", "BookA", ["cluster_1"]),    # targeted, does not come back -> stale_source
        _row("f3", "Anchoring", "BookA", ["cluster_9"]),        # SAME BOOK, cluster skipped -> must NOT be retired
        _row("f4", "Scarcity", "BookB", ["cluster_2"]),         # other book, cluster skipped -> skipped
    ]


def _delta_incoming() -> list[dict]:
    """The delta's 1-record `incoming`: cluster_1 was re-extracted, everything else was not attempted."""
    return [{"name": "Framing Effect", "definition": "Choices shift with the frame, not only with the wording.",
             "source_ids": ["sid-f1"], "source_books": ["BookA"], "source_clusters": ["cluster_1"],
             "evidence_passages": ["Framing Effect evidence."]}]


# ── 1. the declaration is mandatory, in BOTH directions ────────────────────────────────────────────────────────
def test_the_run_kind_must_be_declared() -> None:
    with pytest.raises(MergePlanRefused, match="not one of the DECLARED kinds"):
        plan_merge(_previous(), _delta_incoming(), ["BookA"])


def test_an_invented_run_kind_is_refused() -> None:
    with pytest.raises(MergePlanRefused, match="not one of the DECLARED kinds"):
        plan_merge(_previous(), _delta_incoming(), ["BookA"], run_kind="partial")


def test_a_delta_plan_without_its_target_set_is_refused() -> None:
    """The whole defect in one call: without the target set the plan CANNOT tell skipped from not-surviving."""
    with pytest.raises(MergePlanRefused, match="MUST name the extraction units"):
        plan_merge(_previous(), _delta_incoming(), ["BookA"], run_kind="delta")


def test_a_delta_plan_with_an_empty_target_set_is_refused() -> None:
    with pytest.raises(MergePlanRefused, match="EMPTY"):
        plan_merge(_previous(), _delta_incoming(), ["BookA"], run_kind="delta", re_attempted=[])


def test_a_full_plan_that_names_a_target_set_is_refused_as_a_contradiction() -> None:
    with pytest.raises(MergePlanRefused, match="contradict"):
        plan_merge(_previous(), _delta_incoming(), ["BookA"], run_kind="full", re_attempted={"cluster_1"})


# ── 2. the property that matters: a skipped unit is NOT a lost concept ─────────────────────────────────────────
def test_the_skipped_population_is_never_retired() -> None:
    plan = plan_merge(_previous(), _delta_incoming(), ["BookA"], run_kind="delta",
                      re_attempted={"cluster_1"})
    retired = {r["fb_id"] for r in plan.superseded + plan.stale_source}
    assert "f3" not in retired, "a row whose cluster the delta SKIPPED was retired as stale_source (BUG-1732)"
    assert {r["fb_id"] for r in plan.skipped} == {"f3", "f4"}, "a unit outside the target set is `skipped`, not `untouched`"
    assert plan.untouched == [], "under a DELTA the target set — not the book anchor — decides scope"
    assert "f3" not in {r["fb_id"] for r in plan.stale_source}


def test_a_re_attempted_concept_that_does_not_come_back_is_still_retired() -> None:
    """The honest retirement must survive the fix: a re-read cluster whose concept vanished IS stale_source."""
    plan = plan_merge(_previous(), _delta_incoming(), ["BookA"], run_kind="delta", re_attempted={"cluster_1"})
    assert {r["fb_id"] for r in plan.stale_source} == {"f2"}
    assert {r["fb_id"] for r in plan.superseded} == {"f1"}


def test_a_row_that_visibly_came_back_is_never_downgraded_to_skipped() -> None:
    """Defence in depth: the incoming record is PROOF of a re-read, so a mis-declared target set cannot skip it."""
    plan = plan_merge(_previous(), _delta_incoming(), ["BookA"], run_kind="delta", re_attempted={"cluster_9"})
    assert "f1" in {r["fb_id"] for r in plan.superseded}
    assert "f1" not in {r["fb_id"] for r in plan.skipped}


# ── 3. the plan states what rule produced it, so a receipt cannot be read out of context ──────────────────────
def test_the_summary_names_the_rule_and_the_bucket() -> None:
    plan = plan_merge(_previous(), _delta_incoming(), ["BookA"], run_kind="delta", re_attempted={"cluster_1"})
    summary = plan.summary()
    assert summary["run_kind"] == "delta"
    assert summary["re_attempted"] == 1
    assert summary["skipped"] == 2
    assert summary["stale_source"] == 1


def test_a_skipped_row_stays_served_so_conservation_is_unaffected() -> None:
    """4 previous rows, 1 new, 1 superseded, 1 stale_source -> 4 + 1 - 2 = 3 served; the 2 skipped stay served."""
    plan = plan_merge(_previous(), _delta_incoming(), ["BookA"], run_kind="delta", re_attempted={"cluster_1"})
    plan.new = [{"name": "Scarcity", "definition": "Scarcity sharpens preference.", "source_ids": ["sid-new"],
                 "source_books": ["BookC"]}]
    check = plan.conservation(served_before=4)
    assert check["served_after_expected"] == 3
    assert check["unexplained_delta"] == 0
