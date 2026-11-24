"""pipeline/stage1_5_embed_cluster.py — `max_cluster_size` is a CONTROL, not a request (BUG-1464 limb 1).

MEASURED 2026-11-14 on `corpus-pass-20261112` (17,905 clusters, bge-m3): the declared `stage1_5.max_cluster_size: 500`
was breached by 284 clusters, worst 1,111 (2.22x, `cluster_1873_s5`), holding 183,548 of the 359,277 convergent
segments. The cause was structural, not statistical: `n_sub = ceil(len/max_size)` parts were cut by
`faiss.Kmeans(niter=20)` and NOTHING re-checked the parts, and k-means does not balance - so one dense sub-centre
absorbed most members. The deterministic sequential cut existed ONLY on the exception branch, i.e. the cap was
enforced on failure and unenforced on success.

These controls pin the two properties that make the cap a control:
  ENFORCEMENT  every emitted multi-member cluster is at or under `max_size`, and the deterministic re-cut runs on the
               RESULT rather than only on an exception;
  COVERAGE     every input member lands in exactly one output cluster - the pre-fix splitter silently dropped any
               k-means part smaller than `min_size` from BOTH outputs (measured 2026-11-24: zero members dropped on
               the last pass, so the hole was latent, not live - it is closed because a drop is invisible downstream).

The end-to-end control is the one that matters: it builds a population whose k-means cut CANNOT balance (identical
vectors), so the pre-fix code emits an over-cap part and this file goes red.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))

import pipeline.stage1_5_embed_cluster as s15
from pipeline.stage1_5_embed_cluster import (
    balanced_cut,
    enforce_max_size,
    faiss_cluster,
    recut_deterministic,
    verify_cluster_output,
)

DIM = 32
MAX_SIZE = 10


def _unit(rows: np.ndarray) -> np.ndarray:
    """Normalize rows to unit length, as `embed_segments` does before clustering."""
    return (rows / np.linalg.norm(rows, axis=1, keepdims=True)).astype(np.float32)


#: Neighbour count wide enough to make each dense blob a reciprocal CLIQUE (40 members), so a community over the
#: cap is produced by construction rather than by luck: every blob member is a neighbour of every other blob member.
NEIGHBOR_K = 39


def _population() -> np.ndarray:
    """Two dense blobs (40 near-identical + 12 near-identical) plus 8 spread-out singletons.

    Near-identical members make k-means unable to balance - which is exactly the condition the pre-fix splitter
    turned into an over-cap part. The blobs are orthogonal to each other and to the 8 singletons, so Louvain keeps
    them as distinct communities whose size (40 and 12) is over the cap of 10 used here.
    """
    rng = np.random.default_rng(1618)
    e0 = np.array([1.0] + [0.0] * (DIM - 1), dtype=np.float32)
    e1 = np.array([0.0, 1.0] + [0.0] * (DIM - 2), dtype=np.float32)
    blob_a = np.tile(e0, (40, 1)) + 0.01 * rng.standard_normal((40, DIM)).astype(np.float32)
    blob_b = np.tile(e1, (12, 1)) + 0.01 * rng.standard_normal((12, DIM)).astype(np.float32)
    spread = np.eye(8, DIM, dtype=np.float32) * -1.0
    return _unit(np.vstack([blob_a, blob_b, spread]))


# ── CONTROL 1: the balanced cut is total by construction ────────────────────────────────────────────────────────────
@pytest.mark.parametrize("n", [1, 2, 9, 10, 11, 501, 1001, 1111, 5000])
def test_balanced_cut_sums_to_n_and_respects_the_cap(n: int) -> None:
    """Every run length is <= max_size, the lengths sum to n, and no two runs differ by more than one."""
    lengths = balanced_cut(n, 500)
    assert sum(lengths) == n
    assert max(lengths) <= 500
    assert len(lengths) == -(-n // 500)
    assert max(lengths) - min(lengths) <= 1


def test_balanced_cut_refuses_a_nonpositive_ceiling() -> None:
    """A ceiling of zero would otherwise divide by zero and be read as 'split everything' (C16, fail closed)."""
    with pytest.raises(ValueError):
        balanced_cut(10, 0)


# ── CONTROL 2: the deterministic re-cut covers exactly once, under distinct keys ────────────────────────────────────
def test_recut_covers_every_member_once_under_unique_keys() -> None:
    """The 2026-11-14 worst case (1,111 members against 500) becomes three parts, nothing lost, nothing repeated."""
    members = list(range(1111))
    parts = recut_deterministic("1873_s5", members, 500)
    flat = [i for _, chunk in parts for i in chunk]
    assert flat == members, "the re-cut must preserve membership AND order"
    assert all(len(chunk) <= 500 for _, chunk in parts)
    assert len({key for key, _ in parts}) == len(parts)


# ── CONTROL 3: enforcement runs on the RESULT, not only on an exception ────────────────────────────────────────────
def test_enforce_max_size_recuts_an_over_cap_part_in_place() -> None:
    """A dict that arrives over cap leaves under cap, with every member still present and no key clobbered."""
    multi: dict[str, list[int]] = {
        "fine": list(range(10)),
        "over": list(range(10, 10 + 30)),
        "also_over": list(range(40, 40 + 23)),
    }
    before = sorted(i for chunk in multi.values() for i in chunk)
    recut = enforce_max_size(multi, MAX_SIZE)
    after = sorted(i for chunk in multi.values() for i in chunk)
    assert recut == 2
    assert after == before
    assert max(len(chunk) for chunk in multi.values()) <= MAX_SIZE
    assert "over" not in multi and "also_over" not in multi


def test_enforce_max_size_leaves_a_compliant_dict_untouched() -> None:
    """No re-cut may fire on a dict that already respects the ceiling - the pass must not be a re-shuffle."""
    multi: dict[str, list[int]] = {"a": list(range(10)), "b": list(range(10, 19))}
    snapshot = {k: list(v) for k, v in multi.items()}
    assert enforce_max_size(multi, MAX_SIZE) == 0
    assert multi == snapshot


# ── CONTROL 4 (end-to-end): the splitter cannot emit an over-cap cluster, and cannot lose a member ─────────────────
def test_faiss_cluster_never_emits_over_cap_and_never_drops_a_member() -> None:
    """The control that fails on the pre-fix code: identical vectors make k-means unbalanced by construction."""
    embeddings = _population()
    n = embeddings.shape[0]
    multi, single, _cohesion = faiss_cluster(embeddings, threshold=0.75, min_size=2, max_size=MAX_SIZE, neighbor_k=NEIGHBOR_K)

    sizes = [len(chunk) for chunk in multi.values()]
    assert sizes, "the two dense blobs must survive as multi-member clusters"
    assert max(sizes) <= MAX_SIZE, f"BUG-1464: cluster of {max(sizes)} survived a declared max of {MAX_SIZE}"

    covered = sorted([i for chunk in multi.values() for i in chunk] + [i for chunk in single.values() for i in chunk])
    assert covered == list(range(n)), "every input member must land in exactly one output cluster"
    assert len(sizes) == len(multi), "cluster keys must be unique"


def test_a_large_cluster_is_cut_into_balanced_parts_not_half_empties() -> None:
    """The re-cut must respect BOTH ends of the declared band: no part over the cap and no part under min_size.

    Measured on this population: Louvain hands the splitter communities larger than the cap, the k-means cut leaves
    parts over the cap (that is the bug), and the deterministic re-cut brings every part into `[min_size, max_size]`
    with no tail invented and no member moved twice.
    """
    embeddings = _population()
    multi, single, _cohesion = faiss_cluster(embeddings, threshold=0.75, min_size=2, max_size=MAX_SIZE, neighbor_k=NEIGHBOR_K)
    blob_a_ids = set(range(40))
    blob_a_parts = [len(chunk) for chunk in multi.values() if set(chunk) <= blob_a_ids]
    assert sum(blob_a_parts) == 40, f"the 40-member blob must be fully covered, got {sum(blob_a_parts)}"
    assert len(blob_a_parts) > 1, "a community over the cap must have been cut, not emitted whole"
    assert all(2 <= size <= MAX_SIZE for size in blob_a_parts), f"part outside the declared band: {blob_a_parts}"
    assert not any(set(chunk) <= blob_a_ids for chunk in single.values()), "no blob member may fall out as a singleton"


# ── CONTROL 5: the control itself was SEEN RED - this test keeps that red reproducible ─────────────────────────────
def test_the_population_really_does_breach_the_cap_without_the_enforcement_pass(monkeypatch: pytest.MonkeyPatch) -> None:
    """With the enforcement replaced by a no-op, the SAME population emits an over-cap cluster.

    A control nobody has watched fire is not a control (BUG-1464's own shape: the old splitter was never seen to
    breach because nothing measured the result). This keeps the red available to every future reader, in the suite
    rather than in an untracked scratch script: measured 2026-11-24 on this population, the largest emitted cluster
    was 16 against a declared max of 10, with 2 clusters over cap.
    """
    embeddings = _population()
    monkeypatch.setattr(s15, "enforce_max_size", lambda multi, max_size: 0)
    multi, _single, _cohesion = s15.faiss_cluster(
        embeddings, threshold=0.75, min_size=2, max_size=MAX_SIZE, neighbor_k=NEIGHBOR_K
    )
    sizes = [len(chunk) for chunk in multi.values()]
    assert sizes and max(sizes) > MAX_SIZE, (
        "the test population no longer reproduces the BUG-1464 breach - the other controls would be vacuous"
    )
    assert sum(1 for size in sizes if size > MAX_SIZE) >= 2


# ── CONTROL 6: the artifact verifier refuses each way an output can lie ────────────────────────────────────────────
#: The verifier controls use their own declared band: the fixture below needs clusters of 20 and 10 members, which are
#: legal here and illegal under CONTROL 4's deliberately tiny cap of 10.
V_MIN, V_MAX = 2, 25
def _segments(n: int) -> list[dict]:
    """Minimal loaded-segment population, enough for the verifier's id multiset."""
    return [{"segment_id": f"s{i}", "text": f"t{i}", "source_book": f"b{i % 3}"} for i in range(n)]


def _record(cid: str, ids: list[str], *, singleton: bool = False) -> dict:
    """Build one written record in the shape `build_clusters` emits."""
    return {
        "cluster_id": cid,
        "segment_ids": ids,
        "size": len(ids),
        "is_singleton": singleton,
        "is_convergent": False,
    }


def _write_jsonl(path: Path, records: list[dict]) -> Path:
    """Write records as JSONL, exactly as the stage does (one object per line, trailing newline)."""
    path.write_text("".join(json.dumps(r) + "\n" for r in records), encoding="utf-8")
    return path


def test_verify_cluster_output_accepts_a_truthful_artifact(tmp_path: Path) -> None:
    """The happy path must NOT refuse - a verifier that refuses everything measures nothing."""
    segments = _segments(30)
    clusters = [_record("c0", [f"s{i}" for i in range(20)]), _record("c1", [f"s{i}" for i in range(20, 29)])]
    singletons = [_record("sg0", ["s29"], singleton=True)]
    receipt = verify_cluster_output(
        _write_jsonl(tmp_path / "c.jsonl", clusters),
        _write_jsonl(tmp_path / "s.jsonl", singletons),
        segments,
        min_size=V_MIN,
        max_size=V_MAX,
    )
    assert receipt["clusters"] == 2 and receipt["singletons"] == 1
    assert receipt["segments_covered"] == 30
    assert receipt["max_cluster_size"] == 20


def test_verify_cluster_output_refuses_a_missing_segment(tmp_path: Path) -> None:
    """A dropped member is the failure the whole change exists for: it must be LOUD and it must name the id."""
    segments = _segments(30)
    clusters = [_record("c0", [f"s{i}" for i in range(20)]), _record("c1", [f"s{i}" for i in range(20, 29)])]
    with pytest.raises(SystemExit) as exc:
        verify_cluster_output(
            _write_jsonl(tmp_path / "c.jsonl", clusters), None, segments, min_size=V_MIN, max_size=V_MAX
        )
    assert "MISSING" in str(exc.value) and "s29" in str(exc.value)


def test_verify_cluster_output_refuses_a_duplicated_segment(tmp_path: Path) -> None:
    """The same segment in two clusters inflates convergence: the multiset, not the set, is what is compared."""
    segments = _segments(30)
    repeated = [f"s{i}" for i in range(20)] + ["s0"]
    clusters = [_record("c0", repeated), _record("c1", [f"s{i}" for i in range(20, 30)])]
    with pytest.raises(SystemExit) as exc:
        verify_cluster_output(
            _write_jsonl(tmp_path / "c.jsonl", clusters), None, segments, min_size=V_MIN, max_size=V_MAX
        )
    assert "unexpected/duplicated" in str(exc.value)


def test_verify_cluster_output_refuses_an_over_cap_cluster_on_disk(tmp_path: Path) -> None:
    """The cap must be a fact about the ARTIFACT, so the verifier refuses even when the in-memory cut was bypassed."""
    segments = _segments(30)
    clusters = [_record("c0", [f"s{i}" for i in range(30)])]
    with pytest.raises(SystemExit) as exc:
        verify_cluster_output(
            _write_jsonl(tmp_path / "c.jsonl", clusters), None, segments, min_size=V_MIN, max_size=V_MAX
        )
    assert "max_cluster_size" in str(exc.value)


def test_verify_cluster_output_refuses_a_record_whose_size_disagrees_with_its_members(tmp_path: Path) -> None:
    """A stated size that its own segment_ids do not support is the artifact lying about itself."""
    segments = _segments(30)
    lie = _record("c0", [f"s{i}" for i in range(30)])
    lie["size"] = 29
    with pytest.raises(SystemExit) as exc:
        verify_cluster_output(
            _write_jsonl(tmp_path / "c.jsonl", [lie]), None, segments, min_size=V_MIN, max_size=V_MAX
        )
    assert "disagrees with itself" in str(exc.value)


def test_verify_cluster_output_refuses_a_cluster_mislabelled_as_a_singleton(tmp_path: Path) -> None:
    """The band is a partition: a record with >= min_size members may not sit in the singletons file."""
    segments = _segments(30)
    clusters = [_record("c0", [f"s{i}" for i in range(18)]), _record("c1", [f"s{i}" for i in range(18, 28)])]
    fat = [_record("sg0", ["s28", "s29"], singleton=True)]
    with pytest.raises(SystemExit) as exc:
        verify_cluster_output(
            _write_jsonl(tmp_path / "c.jsonl", clusters),
            _write_jsonl(tmp_path / "s.jsonl", fat),
            segments,
            min_size=V_MIN,
            max_size=V_MAX,
        )
    assert "mislabelled" in str(exc.value)
