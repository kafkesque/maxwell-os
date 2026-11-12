#!/usr/bin/env python3
"""segment_embedding_store.py — the CONTENT-ADDRESSED store for segment embeddings.

THE FACT THIS EXPLOITS. `segment_id` is `sha256(chunk_body)` (pipeline/stamp.py::make_hash_id), so an
embedding is a PURE FUNCTION of the text. Two generations that share a segment's text therefore share
its vector, and paying the model twice for it buys nothing. MEASURED on tonight's corpus pass
(2026-11-12): 442,840 segments at ~7.9 batches/minute is ~12 h of accelerator time, and 193,399 of them
(43.7%) are byte-identical to the previous generation's text after the BUG-1424 cleaner — those were
recomputed for no reason, because the previous run persisted NO vectors (its directory holds only
checkpoint.jsonl and singletons.jsonl; the matrix lived in a tempfile and was deleted).

WHAT MAKES A ROW. A vector is meaningless without the two facts that produced it, so the row key is
`sha256(model NUL dim NUL segment_id)` rather than the segment id alone. A model swap or a dimension
change is then a MISS by construction instead of a stale vector served under a fresh name — the same
"identity includes its provenance" rule the corpus applies to every persistent object (R14).

WHAT IT REFUSES. A get for a different (model, dim) pair misses rather than guesses; a put whose
vectors carry NaN/inf refuses (one poisoned component corrupts every cosine it touches); a put whose
batch length disagrees with its ids refuses; and every put READS ITS OWN WRITE BACK and fails closed
if the row count does not match, because a cache that silently drops rows pays the model again and
reports success (BUG-1402's shape, in compute).

REBUILDABLE BY DESIGN. Every row can be recomputed from the corpus text, so the store is a cache with
a proof, never a source of record (C23). It is written WAL + synchronous=FULL because it is written
during a 12-hour act: a crash must cost the batch in flight, never the file (C6).
"""
from __future__ import annotations

import hashlib
import sqlite3
import sys
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Any

import numpy as np
import yaml

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
_CONFIG = _PROJECT_ROOT / "config" / "embedding_store.yaml"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS segment_embeddings (
    content_key TEXT PRIMARY KEY,
    segment_id  TEXT NOT NULL,
    model       TEXT NOT NULL,
    dim         INTEGER NOT NULL,
    vector      BLOB NOT NULL,
    written_at  TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now'))
);
CREATE INDEX IF NOT EXISTS segment_embeddings_by_id ON segment_embeddings (segment_id);
CREATE INDEX IF NOT EXISTS segment_embeddings_by_model ON segment_embeddings (model, dim);
"""


class EmbeddingStoreError(Exception):
    """A refusal from the store: a malformed write, a dimension lie, or a write that did not land."""


def load_config(path: Path | None = None) -> dict[str, Any]:
    """Read the declared store facts (C12: the module spells no path, model or dimension)."""
    cfg_path = Path(path) if path else _CONFIG
    doc = yaml.safe_load(cfg_path.read_text(encoding="utf-8")) or {}
    store = doc.get("store") or {}
    embedding = doc.get("embedding") or {}
    if not store.get("path"):
        raise EmbeddingStoreError(f"FATAL: {cfg_path.name}#store.path is not declared")
    if not embedding.get("model") or not embedding.get("dim"):
        raise EmbeddingStoreError(f"FATAL: {cfg_path.name}#embedding.model/dim are not declared")
    return {"store": store, "embedding": embedding}


def content_key(segment_id: str, model: str, dim: int) -> str:
    """The row key: the identity of the VECTOR, not merely of the text it came from.

    A NUL separator is used because it cannot occur in a model name or a hex digest, so no pair of
    (model, dim, segment_id) values can be concatenated into another pair's key.
    """
    if not segment_id or not model:
        raise EmbeddingStoreError(f"a content key needs a segment id and a model (got {segment_id!r}, {model!r})")
    if int(dim) <= 0:
        raise EmbeddingStoreError(f"a content key needs a POSITIVE dimension (got {dim!r})")
    payload = f"{model}\x00{int(dim)}\x00{segment_id}".encode()
    return hashlib.sha256(payload).hexdigest()


class EmbeddingStore:
    """SQLite-backed, content-addressed store of segment embeddings."""

    def __init__(self, path: str | Path | None = None, config: dict[str, Any] | None = None) -> None:
        self.config = config or load_config()
        declared = Path(self.config["store"]["path"])
        self.path = Path(path) if path else (_PROJECT_ROOT / declared)
        self.model = str(self.config["embedding"]["model"])
        self.dim = int(self.config["embedding"]["dim"])
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(self.path))
        journal = str(self.config["store"].get("journal_mode", "WAL"))
        sync = str(self.config["store"].get("synchronous", "FULL"))
        #: journal mode is a persistent property of the file; synchronous is per connection. Both are
        #: declared, because a 12-hour writer that loses its tail to a crash pays the model again.
        self._conn.execute(f"PRAGMA journal_mode={journal}")
        self._conn.execute(f"PRAGMA synchronous={sync}")
        self._conn.executescript(_SCHEMA)
        self._conn.commit()

    # -- writes -------------------------------------------------------------------------------------
    def put_many(self, segment_ids: Sequence[str], vectors: np.ndarray | Sequence[Sequence[float]],
                 model: str | None = None, dim: int | None = None) -> int:
        """Write one batch. Returns the number of rows ACTUALLY present after the write (read back).

        Fail-closed on every way a batch can be wrong: mismatched lengths, a non-2-D array, a dimension
        that disagrees with the declared one, or a component that is not finite. Rows are written in ONE
        transaction, so a partial batch cannot be half-visible to a reader.
        """
        model = model or self.model
        dim = int(dim or self.dim)
        arr = np.asarray(vectors, dtype="float32")
        if arr.ndim != 2:
            raise EmbeddingStoreError(f"vectors must be 2-D (n, dim); got shape {arr.shape}")
        if arr.shape[0] != len(segment_ids):
            raise EmbeddingStoreError(
                f"{len(segment_ids)} segment id(s) against {arr.shape[0]} vector(s) - a batch whose ids and "
                f"vectors disagree would write vectors under the wrong texts")
        if arr.shape[1] != dim:
            raise EmbeddingStoreError(f"vectors are {arr.shape[1]}-dimensional, the store declares {dim}")
        if not np.isfinite(arr).all():
            bad = int((~np.isfinite(arr)).any(axis=1).sum())
            raise EmbeddingStoreError(f"{bad} vector(s) carry NaN/inf - one poisoned component corrupts every "
                                      f"cosine it touches, so the batch is refused rather than stored")
        rows = [(content_key(sid, model, dim), sid, model, dim, arr[i].astype("<f4").tobytes())
                for i, sid in enumerate(segment_ids)]
        if not rows:
            return 0
        with self._conn:  # one transaction: commit or nothing
            self._conn.executemany(
                "INSERT OR REPLACE INTO segment_embeddings (content_key, segment_id, model, dim, vector) "
                "VALUES (?, ?, ?, ?, ?)", rows)
        #: READ ITS OWN WRITE BACK. A cache that silently drops rows pays the model again and calls it
        #: a success; the count is the only receipt a caller can check.
        present = self._count_keys([r[0] for r in rows])
        if present != len(rows):
            raise EmbeddingStoreError(f"FAIL-CLOSED: wrote {len(rows)} row(s) but only {present} are readable")
        return present

    def _count_keys(self, keys: Sequence[str]) -> int:
        if not keys:
            return 0
        found = 0
        for start in range(0, len(keys), 500):
            chunk = keys[start:start + 500]
            marks = ",".join("?" * len(chunk))
            found += int(self._conn.execute(
                f"SELECT COUNT(*) FROM segment_embeddings WHERE content_key IN ({marks})", chunk).fetchone()[0])
        return found

    # -- reads --------------------------------------------------------------------------------------
    def get_many(self, segment_ids: Iterable[str], model: str | None = None,
                 dim: int | None = None) -> dict[str, np.ndarray]:
        """Map segment id -> vector for the ids PRESENT. Absent ids are simply not in the result.

        A model or dimension the store was not written with is a MISS by construction: the key includes
        both, so a swapped model cannot be served a stale vector (`strict_model_match`).
        """
        model = model or self.model
        dim = int(dim or self.dim)
        ids = list(segment_ids)
        out: dict[str, np.ndarray] = {}
        if not ids:
            return out
        for start in range(0, len(ids), 500):
            chunk = ids[start:start + 500]
            keyed = {content_key(sid, model, dim): sid for sid in chunk}
            marks = ",".join("?" * len(keyed))
            for blob, sid in self._conn.execute(
                    f"SELECT vector, segment_id FROM segment_embeddings WHERE content_key IN ({marks})",
                    list(keyed)):
                out[sid] = np.frombuffer(blob, dtype="<f4").astype("float32")
        return out

    def missing(self, segment_ids: Iterable[str], model: str | None = None,
                dim: int | None = None) -> list[str]:
        """The ids this store CANNOT answer - i.e. exactly what the embedder still has to pay for."""
        ids = list(segment_ids)
        have = self.get_many(ids, model=model, dim=dim)
        return [sid for sid in ids if sid not in have]

    def stats(self) -> dict[str, Any]:
        """Row counts by (model, dim) plus the file's own size - the receipt a caller reports."""
        rows = self._conn.execute(
            "SELECT model, dim, COUNT(*) FROM segment_embeddings GROUP BY model, dim ORDER BY model, dim"
        ).fetchall()
        return {
            "path": str(self.path),
            "rows": sum(int(r[2]) for r in rows),
            "by_model": [{"model": r[0], "dim": int(r[1]), "rows": int(r[2])} for r in rows],
            "bytes": self.path.stat().st_size if self.path.exists() else 0,
        }

    def close(self) -> None:
        self._conn.close()

    def __enter__(self) -> EmbeddingStore:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()


def _main(argv: list[str]) -> int:
    """`--stats` prints what the declared store holds - the receipt a caller reports after a batch."""
    import argparse
    import json

    parser = argparse.ArgumentParser(description="Content-addressed segment embedding store.")
    parser.add_argument("--stats", action="store_true", help="print rows by (model, dim) for the declared store")
    parser.add_argument("--path", help="read a store other than the declared one")
    args = parser.parse_args(argv)
    if not args.stats:
        parser.print_help()
        return 1
    with EmbeddingStore(path=args.path) as store:
        print(json.dumps(store.stats(), indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(_main(sys.argv[1:]))
