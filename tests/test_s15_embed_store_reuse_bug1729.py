#!/usr/bin/env python3
"""BUG-1729 controls — S1.5 must serve a vector from the content-addressed store, and pay the engine only for a miss.

WHY THESE EXIST. The change they guard is small and its failure modes are all SILENT: a positional join serves
the wrong vector, a normalisation on write mixes two kinds of row in one store, a drop leaves the segment list
and the vector matrix disagreeing (D2172), and a miss set judged at its own denominator borrows leniency from
being small. None of those raise. Every control here is engine-free and asserts a COUNT or an IDENTITY, never a
shape alone — a shape passes for a shifted join.

The 10-segment live control that proves the real store's vectors ARE the vectors their text produces is
`temp/prove_store_vectors_are_the_text.py`, run ONCE against the live corpus (it needs the engine and 1 GB of
segments, so it is not a unit test). These controls prove the WIRING; that one proves the STORE.
"""
from __future__ import annotations

import importlib
import json
import sys
from pathlib import Path

import numpy as np
import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pipeline.segment_embedding_store as ses  # noqa: E402
from pipeline.stage1_5_embed_cluster import (  # noqa: E402
    _assemble_embeddings,
    embed_segments,
)

DIM = 8


# ── fakes ──────────────────────────────────────────────────────────────────────────────────────────────
class FakeStore:
    """An in-memory stand-in that records every write and answers only what it was given."""

    rows: dict[str, np.ndarray]
    puts: list[tuple[list[str], np.ndarray]]
    instances: list[FakeStore] = []

    def __init__(self, seed: dict[str, np.ndarray] | None = None) -> None:
        self.rows = dict(seed or {})
        self.puts = []
        FakeStore.instances.append(self)

    def get_many(self, ids, model=None, dim=None):
        return {sid: self.rows[sid] for sid in ids if sid in self.rows}

    def put_many(self, ids, vectors, model=None, dim=None):
        arr = np.asarray(vectors, dtype=np.float32)
        assert arr.ndim == 2 and arr.shape[0] == len(ids), "the control's own precondition"
        for i, sid in enumerate(ids):
            self.rows[sid] = arr[i].copy()
        self.puts.append((list(ids), arr))
        return len(ids)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def _vec(seed: int) -> np.ndarray:
    """A distinct, non-unit, non-zero vector - so a normalisation or a transpose is visible."""
    rng = np.random.default_rng(seed)
    return (rng.standard_normal(DIM) * 3.0 + 5.0).astype(np.float32)


def _seg(i: int, sid: str | None = None) -> dict:
    return {"segment_id": sid or f"id{i:02d}", "text": f"body text {i} " + "x" * 40}


@pytest.fixture(autouse=True)
def _isolate(monkeypatch):
    """No run-scoped `.npy` cache, a declared dimension the fake vectors can satisfy, and a fresh fake store."""
    import pipeline.stage1_5_embed_cluster as s15

    monkeypatch.setattr(s15, "S15_EMBED_CHECKPOINT_ENABLED", False)
    monkeypatch.setattr(s15, "S15_EMBED_DIM", DIM)
    monkeypatch.setattr(s15, "S15_EMBED_BACKEND", "ollama")
    monkeypatch.setattr(s15, "S15_EMBED_STORE_ENABLED", True)
    FakeStore.instances = []
    return s15


def _install_store(monkeypatch, store: FakeStore) -> None:
    monkeypatch.setattr(ses, "EmbeddingStore", lambda *a, **k: store)


def _install_engine(monkeypatch, s15, calls: list[list[str]], drop: set[str] | None = None):
    """Replace the engine: every text gets its own deterministic vector; `drop` texts vanish (a failed batch)."""
    seen: dict[str, np.ndarray] = {}

    def fake_batch_embed(texts, model=None):
        calls.append(list(texts))
        out = []
        for t in texts:
            key = t.split()[2]
            if drop and key in drop:
                continue
            seen.setdefault(t, _vec(abs(hash(t)) % 10_000))
            out.append(seen[t].tolist())
        if drop and len(out) != len(texts):
            raise RuntimeError("simulated quarantine: the batch is dropped whole (D2196)")
        return out

    monkeypatch.setattr(s15, "batch_embed", fake_batch_embed)
    return seen


# ── 1. a fully known corpus never touches the engine ──────────────────────────────────────────────────
def test_a_fully_known_corpus_never_touches_the_engine(monkeypatch, _isolate):
    s15 = _isolate
    segments = [_seg(i) for i in range(5)]
    store = FakeStore({s["segment_id"]: _vec(i) for i, s in enumerate(segments)})
    _install_store(monkeypatch, store)
    calls: list[list[str]] = []
    _install_engine(monkeypatch, s15, calls)

    kept, emb = embed_segments(segments)

    assert calls == [], "the engine must not be called when every segment is already known"
    assert [s["segment_id"] for s in kept] == [s["segment_id"] for s in segments]
    for i in range(len(segments)):
        expected = _vec(i)
        assert np.allclose(emb[i], expected / np.linalg.norm(expected), atol=1e-6)


# ── 2. only the misses are paid for, and the caller's order is preserved ──────────────────────────────
def test_only_the_misses_are_paid_for_in_the_callers_order(monkeypatch, _isolate):
    s15 = _isolate
    segments = [_seg(i) for i in range(6)]
    known = {segments[1]["segment_id"]: _vec(11), segments[4]["segment_id"]: _vec(14)}
    store = FakeStore(known)
    _install_store(monkeypatch, store)
    calls: list[list[str]] = []
    _install_engine(monkeypatch, s15, calls)

    kept, emb = embed_segments(segments)

    sent = [t for batch in calls for t in batch]
    assert sorted(sent) == sorted([segments[i]["text"] for i in (0, 2, 3, 5)]), (
        f"the engine saw {sent} - it must see exactly the four misses")
    assert [s["segment_id"] for s in kept] == [s["segment_id"] for s in segments]
    assert emb.shape == (6, DIM)


# ── 3. the join is by IDENTITY, not by position ───────────────────────────────────────────────────────
def test_the_join_is_by_segment_id_not_by_position(monkeypatch, _isolate):
    s15 = _isolate
    segments = [_seg(i) for i in range(4)]
    #: the store answers in a SCRAMBLED order, as a dict whose key order is irrelevant must not matter
    store = FakeStore({segments[3]["segment_id"]: _vec(30), segments[0]["segment_id"]: _vec(31)})
    _install_store(monkeypatch, store)
    calls: list[list[str]] = []
    engine = _install_engine(monkeypatch, s15, calls)

    kept, emb = embed_segments(segments)

    assert [s["segment_id"] for s in kept] == [segments[i]["segment_id"] for i in range(4)]
    p = lambda v: v / np.linalg.norm(v)  # noqa: E731
    assert np.allclose(emb[0], p(_vec(31)), atol=1e-6), "segment 0 must get the vector stored under ITS id"
    assert np.allclose(emb[3], p(_vec(30)), atol=1e-6), "segment 3 must get the vector stored under ITS id"
    assert np.allclose(emb[1], p(engine[segments[1]["text"]]), atol=1e-6)


# ── 4. a paid-for vector is persisted before the call returns ─────────────────────────────────────────
def test_a_paid_for_vector_is_persisted_before_the_call_returns(monkeypatch, _isolate):
    s15 = _isolate
    segments = [_seg(i) for i in range(3)]
    store = FakeStore()
    _install_store(monkeypatch, store)
    _install_engine(monkeypatch, s15, [])

    embed_segments(segments)

    assert len(store.puts) == 1, "exactly one batch write for one batch of misses"
    written_ids, written = store.puts[0]
    assert written_ids == [s["segment_id"] for s in segments]
    assert set(store.rows) == {s["segment_id"] for s in segments}


# ── 5. the store holds the MODEL'S WORD, not this stage's normalisation ───────────────────────────────
def test_the_store_keeps_the_raw_model_output_not_the_normalised_row(monkeypatch, _isolate):
    s15 = _isolate
    segments = [_seg(0)]
    store = FakeStore()
    _install_store(monkeypatch, store)
    engine = _install_engine(monkeypatch, s15, [])

    kept, emb = embed_segments(segments)

    raw = engine[segments[0]["text"]]
    stored = store.rows[segments[0]["segment_id"]]
    assert np.allclose(stored, raw, atol=1e-6), "the store must hold the model's raw vector"
    assert not np.isclose(float(np.linalg.norm(stored)), 1.0), "the control needs a NON-unit raw vector"
    assert np.isclose(float(np.linalg.norm(emb[0])), 1.0, atol=1e-6), "what the caller gets IS normalised"


# ── 6. a drop leaves no misaligned row (D2172) ────────────────────────────────────────────────────────
def test_a_dropped_segment_never_leaves_a_misaligned_row(monkeypatch, _isolate):
    s15 = _isolate
    segments = [_seg(i) for i in range(3)]
    store = FakeStore()
    _install_store(monkeypatch, store)
    _install_engine(monkeypatch, s15, [], drop={"1"})

    with pytest.raises(RuntimeError):
        #: the whole batch is quarantined (D2196), which is > 0.5% of the corpus, so the D2275 gate fires -
        #: and it must fire rather than hand FAISS two vectors for three segments.
        embed_segments(segments)


def test_lockstep_filtering_keeps_ids_and_rows_together():
    segments = [_seg(i) for i in range(3)]
    ids = [s["segment_id"] for s in segments]
    stored = {ids[0]: _vec(1), ids[2]: _vec(3)}
    fresh = {ids[1]: _vec(2)}

    kept, emb = _assemble_embeddings(segments, ids, stored, fresh)
    assert [s["segment_id"] for s in kept] == ids
    assert emb.shape == (3, DIM)

    #: id 1 answered by neither side is DROPPED - and its row goes with it, never a zero row left behind
    kept2, emb2 = _assemble_embeddings(segments, ids, {ids[0]: _vec(1)}, {ids[2]: _vec(3)})
    assert [s["segment_id"] for s in kept2] == [ids[0], ids[2]]
    assert emb2.shape == (2, DIM)
    assert not np.any(emb2 == 0)


# ── 7. the drop-rate gate divides by the CORPUS, not by the small miss set ────────────────────────────
def test_the_drop_rate_gate_divides_by_the_declared_population(monkeypatch, _isolate):
    s15 = _isolate
    monkeypatch.setattr(s15, "S15_MAX_EMBED_DROP_RATE", 0.005)
    segments = [_seg(i) for i in range(3)]
    _install_store(monkeypatch, FakeStore())
    #: the engine quarantines every batch (D2196), so all three misses are lost
    monkeypatch.setattr(s15, "batch_embed",
                        lambda texts, model=None: (_ for _ in ()).throw(RuntimeError("quarantine")))

    #: 3 lost segments is 30% of a 10-segment population and must be FATAL...
    with pytest.raises(RuntimeError) as exc:
        embed_segments(segments, drop_rate_denominator=10)
    assert "drop rate" in str(exc.value).lower()

    #: ...and 0.3% of a 1,000-segment population, so the SAME loss is tolerated there. If the gate divided by
    #: the miss set instead, both calls would be 100% and the floor would stop meaning what D2275 says it means.
    kept, emb = embed_segments(segments, drop_rate_denominator=1000)
    assert kept == [] and emb.shape == (0, DIM)


# ── 8. a segment without an identity is refused, never silently re-embedded ───────────────────────────
def test_a_segment_without_an_id_is_refused(monkeypatch, _isolate):
    _install_store(monkeypatch, FakeStore())
    bad = [{"text": "no id here"}, _seg(1)]
    with pytest.raises(SystemExit) as exc:
        embed_segments(bad)
    assert "segment_id" in str(exc.value)


# ── 9. the truncation that is part of a vector's identity is pinned in BOTH homes ──────────────────────
def test_the_text_truncation_is_pinned_across_the_two_configs():
    pipeline_cfg = yaml.safe_load((ROOT / "config" / "pipeline_config.yaml").read_text(encoding="utf-8"))
    store_cfg = yaml.safe_load((ROOT / "config" / "embedding_store.yaml").read_text(encoding="utf-8"))
    declared = int(pipeline_cfg["stage1_5"]["embed_text_truncation"])
    pinned = int(store_cfg["embedding"]["text_truncation"])
    assert declared == pinned, (
        f"S1.5 embeds text[:{declared}] but the store pins {pinned} - the key cannot carry the truncation, so a "
        f"divergence would serve a vector made from a DIFFERENT prefix of the same text under the same key")
    #: the module must take the value from config, not from a literal (C12)
    s15 = importlib.import_module("pipeline.stage1_5_embed_cluster")
    assert s15.S15_EMBED_TEXT_TRUNCATION == declared


# ── 10. the live store, for real (sqlite, no engine) ──────────────────────────────────────────────────
def test_the_real_store_round_trip_is_what_the_stage_reads(monkeypatch, tmp_path, _isolate):
    store_cfg = yaml.safe_load((ROOT / "config" / "embedding_store.yaml").read_text(encoding="utf-8"))
    cfg = {
        "store": {**store_cfg["store"], "path": str(tmp_path / "store.sqlite")},
        "embedding": {**store_cfg["embedding"], "dim": DIM},
    }
    monkeypatch.setattr(ses, "load_config", lambda path=None: cfg)

    segments = [_seg(i) for i in range(3)]
    s15 = _isolate
    calls: list[list[str]] = []
    _install_engine(monkeypatch, s15, calls)

    embed_segments(segments)            # first pass: pays for everything, writes to the real store
    assert len(calls) == 1
    n_first = sum(len(b) for b in calls)

    calls.clear()
    embed_segments(segments)            # second pass: must be answered by the store alone
    assert calls == [], "the second pass re-paid the engine for vectors the store already held"
    assert n_first == 3


# ── 11. THE REPRODUCIBLE RED: with the store branch off, the SAME corpus re-pays the engine ───────────
def test_with_the_store_branch_off_the_engine_is_paid_for_everything(monkeypatch, _isolate):
    """The premise of control 1, kept RED so it can never quietly stop being the reason reuse matters.

    BUG-1729 in one assertion: the pre-fix path had no content-addressed lookup, so a corpus whose vectors were
    already on disk was embedded AGAIN - 442,839 segments, ~219 M tokens, ~22.5 h (MEASURED 2026-11-24:
    the same set now answered from the store in seconds). If this control ever goes green-by-accident (engine
    called zero times with reuse disabled), control 1 has stopped proving anything.
    """
    s15 = _isolate
    monkeypatch.setattr(s15, "S15_EMBED_STORE_ENABLED", False)
    segments = [_seg(i) for i in range(5)]
    store = FakeStore({s["segment_id"]: _vec(i) for i, s in enumerate(segments)})
    _install_store(monkeypatch, store)
    calls: list[list[str]] = []
    _install_engine(monkeypatch, s15, calls)

    embed_segments(segments)

    assert len(calls) == 1 and len(calls[0]) == 5, (
        "with reuse off the engine must be asked for ALL five segments - that is the cost the store removes")
    assert store.puts == [], "reuse off means the result is not persisted either: nothing was learned"


# ── 12. the store-first path must not touch a run-scoped cache that belongs to other code ─────────────
def test_the_miss_path_leaves_the_run_scoped_cache_alone(monkeypatch, _isolate, tmp_path):
    """Two live persistence mechanisms on one path is a decision nobody can audit — and the run-scoped
    fingerprint belongs to DIFFERENT CODE the moment the stage changes, so on a re-run it raises BUG-614's
    'producing code changed' for a subset the store is already the authority on. MEASURED 2026-11-24: an
    all-miss call on an old run id failed exactly that way before this was scoped.
    """
    s15 = _isolate
    cache_dir = tmp_path / "embeddings_cache"
    monkeypatch.setattr(s15, "S15_EMBED_CHECKPOINT_ENABLED", True)   # the cache is AVAILABLE ...
    monkeypatch.setattr(s15, "_embed_cache_dir", lambda: cache_dir)
    monkeypatch.setattr(s15, "S15_EMBED_NATIVE_MRL", False)
    # ... and carries a fingerprint from other code: reading it must NOT be attempted on the miss path
    cache_dir.mkdir(parents=True, exist_ok=True)
    (cache_dir / "state.json").write_text(json.dumps(
        {"fingerprint": "written-by-a-different-build", "total": 3, "dim": DIM, "done_batches": [0]}), "utf-8")

    segments = [_seg(i) for i in range(3)]
    _install_store(monkeypatch, FakeStore())
    _install_engine(monkeypatch, s15, [])

    kept, emb = embed_segments(segments)          # must NOT raise BUG-614
    assert emb.shape == (3, DIM)
    assert not any(cache_dir.glob("batch_*.npy")), "the store-first path must not write the run-scoped cache"
