#!/usr/bin/env python3
"""BUG-1730 controls — a skip must be PROVEN by content, and every refusal must fire.

WHY THESE EXIST. `pipeline/s2_delta.py` decides which clusters S2 may skip. Every way it can be wrong is SILENT:
a set-based key skips a reordered cluster (wrong reuse), a missing baseline skips everything, a mismatched run id
skips against the wrong file. So the controls assert IDENTITIES and REFUSALS, never counts alone.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from pipeline.s2_delta import DeltaRefused, build_delta, ordered_key  # noqa: E402


def _write(path: Path, rows: list[dict]) -> Path:
    path.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    return path


def _cluster(cid: str, members: list[str]) -> dict:
    return {"cluster_id": cid, "segment_ids": members, "size": len(members), "is_convergent": True}


def _pin_fingerprint(checkpoint: Path, fingerprint_id: str | None = None) -> None:
    """Give the fixture baseline the fingerprint of the RUNNING code, so these controls exercise the skip logic.

    2026-11-25: the drift guard (see tests/test_s2_delta_code_drift.py) refuses a baseline with no fingerprint, which
    would make every control here fail for a reason it is not testing. A fixture that opts INTO the current code is
    the honest default for a delta-logic control; the refusal has its own file.
    """
    from pipeline.stamp import stage_code_fingerprint

    value = fingerprint_id or stage_code_fingerprint("stage2")
    Path(str(checkpoint) + ".code_fingerprint").write_text(
        json.dumps({"fingerprint_id": value, "stage_key": "stage2"}), encoding="utf-8")


@pytest.fixture()
def baseline(tmp_path: Path) -> tuple[Path, Path]:
    """A baseline of three clusters, of which TWO produced FBs."""
    clusters = _write(tmp_path / "prior_s15.jsonl", [
        _cluster("cluster_1", ["a", "b", "c"]),
        _cluster("cluster_2", ["d", "e"]),
        _cluster("cluster_3", ["f", "g", "h"]),
    ])
    checkpoint = _write(tmp_path / "prior_s2.jsonl", [
        {"fb_id": "fb1", "source_cluster": "cluster_1", "pipeline_run_id": "base-run"},
        {"fb_id": "fb2", "source_cluster": "cluster_3", "pipeline_run_id": "base-run"},
    ])
    _pin_fingerprint(checkpoint)
    return clusters, checkpoint


def test_an_identical_member_list_in_the_same_order_is_skipped(baseline):
    clusters, checkpoint = baseline
    targets = [_cluster("cluster_10", ["a", "b", "c"]), _cluster("cluster_11", ["d", "e"])]

    delta = build_delta(targets, clusters, checkpoint, "base-run", ceiling=0.99)

    assert delta.wants(targets[0]) is False, "identical members in identical order is already done"
    assert delta.wants(targets[1]) is True, "cluster_2 produced NO record, so it is still owed"
    assert delta.stats["targets_skipped"] == 1 and delta.stats["targets_remaining"] == 1


def test_the_same_members_in_a_different_order_are_NOT_skipped(baseline):
    clusters, checkpoint = baseline
    reordered = [_cluster("cluster_10", ["c", "a", "b"])]

    delta = build_delta(reordered, clusters, checkpoint, "base-run", ceiling=0.99)

    assert delta.wants(reordered[0]) is True, (
        "sampling walks the member list, so a reordered cluster can feed different passages - a set-based key "
        "would have skipped it and served a sample it never made")
    assert ordered_key(["a", "b", "c"]) != ordered_key(["c", "a", "b"])


def test_a_cluster_that_never_produced_a_record_is_never_skipped(baseline):
    clusters, checkpoint = baseline
    targets = [_cluster("cluster_12", ["d", "e"])]
    assert build_delta(targets, clusters, checkpoint, "base-run", 0.99).wants(targets[0]) is True


def test_a_new_cluster_is_extracted(baseline):
    clusters, checkpoint = baseline
    targets = [_cluster("cluster_13", ["x", "y", "z"])]
    assert build_delta(targets, clusters, checkpoint, "base-run", 0.99).wants(targets[0]) is True


def test_an_over_broad_skip_set_is_REFUSED_not_applied(baseline):
    clusters, checkpoint = baseline
    targets = [_cluster(f"c{i}", ["a", "b", "c"]) for i in range(4)]
    with pytest.raises(DeltaRefused, match="ceiling"):
        build_delta(targets, clusters, checkpoint, "base-run", ceiling=0.10)


def test_a_baseline_that_names_another_run_is_REFUSED(baseline):
    clusters, checkpoint = baseline
    with pytest.raises(DeltaRefused, match="not the declared"):
        build_delta([_cluster("c", ["a", "b", "c"])], clusters, checkpoint, prior_run_id="some-other-run",
                    ceiling=0.99)


def test_an_empty_baseline_checkpoint_is_REFUSED(baseline, tmp_path):
    clusters, _checkpoint = baseline
    empty = _write(tmp_path / "empty_s2.jsonl", [])
    with pytest.raises(DeltaRefused, match="holds no record"):
        build_delta([_cluster("c", ["a", "b", "c"])], clusters, empty, "base-run", ceiling=0.99)


def test_a_missing_baseline_checkpoint_is_REFUSED(baseline, tmp_path):
    clusters, _checkpoint = baseline
    with pytest.raises(DeltaRefused, match="absent"):
        build_delta([_cluster("c", ["a"])], clusters, tmp_path / "nope.jsonl", "base-run", ceiling=0.99)


def test_a_baseline_cluster_that_disagrees_with_its_own_size_is_REFUSED(baseline, tmp_path):
    _clusters, checkpoint = baseline
    bad = _write(tmp_path / "bad_s15.jsonl", [
        {"cluster_id": "cluster_1", "segment_ids": ["a", "b", "c"], "size": 99},
    ])
    with pytest.raises(DeltaRefused, match="own size"):
        build_delta([_cluster("c", ["a", "b", "c"])], bad, checkpoint, "base-run", ceiling=0.99)


def test_no_declared_baseline_is_REFUSED(baseline):
    clusters, checkpoint = baseline
    with pytest.raises(DeltaRefused, match="no baseline run id"):
        build_delta([_cluster("c", ["a"])], clusters, checkpoint, prior_run_id="", ceiling=0.99)


# ── THE REPRODUCIBLE RED: a SET-based key would have skipped the reordered cluster ────────────────────
def test_a_set_based_key_would_have_been_wrong(baseline):
    """The premise of control 2, kept red so `ordered_key` can never be 'simplified' back into a set."""
    _clusters, _checkpoint = baseline
    members = ["a", "b", "c"]
    set_key = hashlib_sha("\x00".join(sorted(members)))
    assert set_key == hashlib_sha("\x00".join(sorted(["c", "a", "b"]))), "a set-based key cannot tell them apart"
    assert ordered_key(members) != ordered_key(["c", "a", "b"]), "a set-based key WOULD HAVE SKIPPED a reorder"


def hashlib_sha(payload: str) -> str:
    import hashlib

    return hashlib.sha256(payload.encode()).hexdigest()
