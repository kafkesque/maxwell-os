"""Controls for the BUG-1740 guard — a delta may not skip on a baseline produced by DIFFERENT code.

WHY THIS FILE EXISTS (MEASURED 2026-11-25, found by the pre-FT-1 forensic sweep). The FT-1 command the plan calls for
is `stage2_extract --delta-from corpus-pass-20261112`. That baseline recorded code fingerprint `93f19e294a0c9057`,
while the tree now computes `633a15a6e7afe9f1`, because `pipeline/stage2_extract.py` itself changed after the baseline
ran (BUG-1730's own target-set rework, among others). `s2_delta` refused a wrong run id and an empty baseline but had
NO refusal for a baseline produced by a different extractor, so it would have skipped ~3.7k records of work "already
done" by code that is not the code running — producing a corpus built by two extractors at once. That is the one
state the stale_source/retirement analysis cannot reason about (the BUG-1732 lesson), and it would have been
discovered only after six hours of extraction.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from pipeline import s2_delta  # noqa: E402
from pipeline.s2_delta import DeltaRefused, build_delta  # noqa: E402


def _write(path: Path, rows: list[dict]) -> Path:
    path.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    return path


def _baseline(tmp_path: Path, fingerprint: str | None) -> tuple[Path, Path]:
    """A one-cluster baseline; `fingerprint=None` writes NO sidecar (the unverifiable case)."""
    clusters = _write(tmp_path / "prior_s15.jsonl", [
        {"cluster_id": "cluster_1", "segment_ids": ["a", "b"], "size": 2, "is_convergent": True},
    ])
    checkpoint = _write(tmp_path / "prior_s2.jsonl", [
        {"fb_id": "fb1", "source_cluster": "cluster_1", "pipeline_run_id": "base-run"},
    ])
    if fingerprint is not None:
        Path(str(checkpoint) + ".code_fingerprint").write_text(
            json.dumps({"fingerprint_id": fingerprint, "stage_key": "stage2"}), encoding="utf-8")
    return clusters, checkpoint


TARGET = [{"cluster_id": "cluster_2", "segment_ids": ["x", "y"], "size": 2, "is_convergent": True}]


def test_a_matching_fingerprint_is_accepted(tmp_path: Path) -> None:
    """The ordinary case must stay ordinary: same code, same baseline, a skip is justified."""
    from pipeline.stamp import stage_code_fingerprint

    clusters, checkpoint = _baseline(tmp_path, stage_code_fingerprint("stage2"))
    delta = build_delta(TARGET, clusters, checkpoint, "base-run", 0.95)
    assert delta.stats.get("code_drift_waived") in (None, False)


def test_a_different_fingerprint_is_REFUSED(tmp_path: Path) -> None:
    """THE control: a baseline from another extractor cannot justify a skip, and the message must say what to do."""
    clusters, checkpoint = _baseline(tmp_path, "93f19e294a0c9057")
    with pytest.raises(DeltaRefused, match="two extractors at once"):
        build_delta(TARGET, clusters, checkpoint, "base-run", 0.95)


def test_a_baseline_with_NO_fingerprint_is_REFUSED(tmp_path: Path) -> None:
    """Unverifiable is not verified: an absent sidecar must not read as agreement."""
    clusters, checkpoint = _baseline(tmp_path, None)
    with pytest.raises(DeltaRefused, match="recorded no fingerprint"):
        build_delta(TARGET, clusters, checkpoint, "base-run", 0.95)


def test_the_declared_waiver_lets_it_through_AND_records_that_it_did(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A waived delta is a DECISION; it must carry its own provenance instead of looking like a clean one."""
    clusters, checkpoint = _baseline(tmp_path, "93f19e294a0c9057")
    monkeypatch.setattr(s2_delta, "_waiver_declared", lambda: True)
    delta = build_delta(TARGET, clusters, checkpoint, "base-run", 0.95)
    assert delta.stats.get("code_drift_waived") is True
    assert delta.stats.get("baseline_fingerprint") == "93f19e294a0c9057"
    assert delta.stats.get("current_fingerprint")


def test_the_refusal_message_names_the_fix(tmp_path: Path) -> None:
    """A refusal a reader cannot act on is a dead end, not a guard."""
    clusters, checkpoint = _baseline(tmp_path, "deadbeefdeadbeef")
    with pytest.raises(DeltaRefused) as caught:
        build_delta(TARGET, clusters, checkpoint, "base-run", 0.95)
    message = str(caught.value)
    assert "delta_allow_fingerprint_mismatch" in message
    assert "--delta-from" in message


def test_the_real_tree_reports_the_real_mismatch() -> None:
    """The contract over the REAL baseline the plan names: the drift is real, and it is THIS pair of ids.

    This control is the reason the guard exists, and it will FAIL the day someone silently re-baselines — which is
    exactly when a human should be reading it.
    """
    baseline = ROOT / "knowledge pipeline" / "stage2_extract" / "corpus-pass-20261112" / "checkpoint.jsonl"
    if not baseline.exists():
        pytest.skip("the declared FT-1 baseline is not present in this checkout")
    stored = s2_delta.baseline_fingerprint(baseline)
    from pipeline.stamp import stage_code_fingerprint

    current = stage_code_fingerprint("stage2")
    assert stored, "the baseline recorded no fingerprint"
    assert stored != current, (
        "the baseline now MATCHES the running code — the mismatch this guard was written for has been resolved; "
        "update COMMITTED_PLAN and this control deliberately rather than deleting it")
