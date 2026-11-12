"""The content-addressed embedding store — the reuse this pays for, and the drift it must refuse.

The store exists because an embedding is a PURE FUNCTION of the segment text (`segment_id = sha256(text)`),
so a second generation that shares a segment's text must not pay the model again. Each control below is
one way that reuse could go WRONG: a vector served under a model it was not made with, a batch whose ids
and vectors disagree, a NaN that poisons every cosine it touches, a write that silently did not land, and
a "hit" that is really a different dimension.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pipeline.segment_embedding_store import (  # noqa: E402
    EmbeddingStore,
    EmbeddingStoreError,
    content_key,
)

DIM = 512
MODEL = "bge-m3"


@pytest.fixture()
def store(tmp_path: Path) -> EmbeddingStore:
    s = EmbeddingStore(path=tmp_path / "embeddings.sqlite")
    yield s
    s.close()


def _vectors(n: int, dim: int = DIM) -> np.ndarray:
    rng = np.random.default_rng(0)
    return rng.random((n, dim), dtype="float32")


class TestTheReuseIsExact:
    def test_a_written_vector_comes_back_bit_for_bit(self, store):
        """A cache that returns a DIFFERENT vector than it stored would silently skew every cluster."""
        v = _vectors(2)
        store.put_many(["s1", "s2"], v)
        got = store.get_many(["s1", "s2"])
        assert np.array_equal(got["s1"], v[0]) and np.array_equal(got["s2"], v[1])

    def test_what_is_missing_is_exactly_what_must_be_embedded(self, store):
        """The fast-track number: `missing()` is the work the model still has to do, not a guess."""
        store.put_many(["s1", "s2"], _vectors(2))
        assert store.missing(["s1", "s2", "s3"]) == ["s3"]

    def test_a_second_run_of_the_same_text_is_a_hit_not_a_second_row(self, store):
        v = _vectors(1)
        store.put_many(["s1"], v)
        store.put_many(["s1"], v)
        assert store.stats()["rows"] == 1, "one text is one vector; a re-put must not double the store"


class TestTheDriftItMustRefuse:
    def test_a_vector_is_never_served_under_a_different_model(self, store):
        """The row key includes (model, dim): a model swap is a MISS by construction, never a stale hit."""
        store.put_many(["s1"], _vectors(1))
        assert store.get_many(["s1"], model="another-model") == {}

    def test_a_vector_is_never_served_under_a_different_dimension(self, store):
        store.put_many(["s1"], _vectors(1))
        assert store.get_many(["s1"], dim=DIM * 2) == {}

    def test_the_key_covers_the_provenance_and_not_only_the_text(self):
        assert content_key("s1", MODEL, DIM) != content_key("s1", MODEL, DIM * 2)
        assert content_key("s1", MODEL, DIM) != content_key("s1", "other", DIM)
        assert content_key("s1", MODEL, DIM) == content_key("s1", MODEL, DIM)

    def test_a_model_name_that_contains_the_separator_cannot_forge_another_key(self):
        """NUL separates the three facts, so no concatenation of two of them can spell a third."""
        assert content_key("s1", "a\x00b", DIM) != content_key("s1", "a", DIM)


class TestEveryWayABatchCanBeWrongIsLoud:
    def test_ids_and_vectors_must_agree_in_number(self, store):
        with pytest.raises(EmbeddingStoreError) as exc:
            store.put_many(["s1"], _vectors(2))
        assert "disagree" in str(exc.value)

    def test_a_dimension_lie_is_refused(self, store):
        with pytest.raises(EmbeddingStoreError) as exc:
            store.put_many(["s1"], _vectors(1, dim=DIM // 2))
        assert "dimensional" in str(exc.value)

    def test_a_non_finite_component_refuses_the_whole_batch(self, store):
        v = _vectors(2)
        v[1, 7] = np.nan
        with pytest.raises(EmbeddingStoreError) as exc:
            store.put_many(["s1", "s2"], v)
        assert "NaN" in str(exc.value)
        assert store.stats()["rows"] == 0, "a refused batch must write NOTHING, not the good half"

    def test_a_one_dimensional_array_is_refused(self, store):
        with pytest.raises(EmbeddingStoreError):
            store.put_many(["s1"], np.zeros(DIM, dtype="float32"))


class TestItSurvivesBeingUsedDuringATwelveHourAct:
    def test_the_store_reopens_with_its_rows_intact(self, tmp_path):
        """WAL + synchronous=FULL: a crash costs the batch in flight, never the file (C6)."""
        path = tmp_path / "store.sqlite"
        first = EmbeddingStore(path=path)
        first.put_many(["s1"], _vectors(1))
        first.close()
        second = EmbeddingStore(path=path)
        assert list(second.get_many(["s1"])) == ["s1"]
        second.close()

    def test_stats_names_the_model_and_dimension_it_holds(self, store):
        store.put_many(["s1", "s2"], _vectors(2))
        stats = store.stats()
        assert stats["rows"] == 2
        assert stats["by_model"] == [{"model": MODEL, "dim": DIM, "rows": 2}]
