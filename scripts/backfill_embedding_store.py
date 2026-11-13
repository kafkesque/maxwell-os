#!/usr/bin/env python3
"""backfill_embedding_store.py — seed the content-addressed embedding store from a stage's own cache.

WHY THIS EXISTS. A generation pays the embedder for every segment it reads (MEASURED: 442,839 segments,
~8.1 batches/min of 64 = ~11 h). The per-batch `.npy` cache is the only record of that spend, and it is
DELETED-WITH-THE-RUN in practice: the previous generation's directory holds no vectors at all. So the
work of one generation is invisible to the next, even though an embedding is a PURE FUNCTION of the text
(`segment_id = sha256(text)`).

This act turns the cache into a permanent, content-addressed asset: every `batch_<offset>.npy` is joined to
the segment ids at the SAME offsets (the cache is written per batch in corpus order, so the join is
positional and exact, not a guess) and written to `pipeline/segment_embedding_store.py`.

THE GUARDS, because a backfill that mis-joins would poison every future generation silently:
  1. `state.json` total MUST equal the number of segments in the S1 checkpoint (a truncated corpus is not
     backfilled);
  2. every cache file MUST carry exactly the rows its offset implies (64, except the final partial batch) -
     a short array would shift every id after it;
  3. the store MUST end with as many rows as were ingested, read back from the store itself (never assumed);
  4. `--dry-run` is the default and computes everything except the write.

It is idempotent: the store's key is `sha256(model, dim, segment_id)`, so re-running after a resume ingests
only what is new and cannot duplicate a row.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Iterator
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np  # noqa: E402

from pipeline.io_guard import (
    safe_write,  # noqa: E402  (C6: the receipt is a world-write, never a bare write_text)
)
from pipeline.segment_embedding_store import EmbeddingStore  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
BATCH = 64  # the pipeline's own embedding batch size; asserted against each file, never assumed
#: `stage1_5_embed_cluster.load_segments()` drops a segment whose stripped text is empty or shorter than
#: this. Mirrored here (streaming, so the 1 GB checkpoint is never materialised) and PROVED by the caller: the
#: streamed count must equal the cache's own `total` or nothing is written.
MIN_TEXT_LEN = 20


def segment_ids(run_id: str) -> Iterator[str]:
    """Stream the S1 segment ids in corpus order (the cache's own order).

    THE FILTER IS PART OF THE JOIN. `stage1_5_embed_cluster.load_segments()` skips a segment whose stripped
    text is empty or shorter than MIN_TEXT_LEN, so the cache holds 442,839 vectors for a 442,840-line
    checkpoint (MEASURED on corpus-pass-20261112). A positional join that ignored this would shift every id
    after the dropped one by one place — silently pairing vectors with the wrong texts. The streamed count is
    therefore ASSERTED against the cache's own `total` by the caller: if this filter ever diverges from the
    pipeline's, the count disagrees and nothing is written.
    """
    path = ROOT / "knowledge pipeline" / "stage1_chunk" / run_id / "checkpoint.jsonl"
    if not path.exists():
        raise SystemExit(f"FATAL: no S1 checkpoint at {path} - there is nothing to join the cache to")
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            seg = json.loads(line)
            text = str(seg.get("text", "")).strip()
            if not text or len(text) < MIN_TEXT_LEN:
                continue
            yield seg["segment_id"]


def cache_dir(run_id: str) -> Path:
    return ROOT / "knowledge pipeline" / "stage1_5_embed_cluster" / run_id / "embeddings_cache"


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Seed the embedding store from a stage cache.")
    parser.add_argument("--run-id", default="corpus-pass-20261112")
    parser.add_argument("--apply", action="store_true", help="write to the store (default: dry run)")
    parser.add_argument("--limit", type=int, help="ingest only the first N cached batches (for controls)")
    parser.add_argument("--receipt", default=None, help="write a JSON receipt here")
    args = parser.parse_args(argv)

    cache = cache_dir(args.run_id)
    state_path = cache / "state.json"
    if not state_path.exists():
        raise SystemExit(f"FATAL: no cache state at {state_path} - nothing has been embedded yet")
    state = json.loads(state_path.read_text(encoding="utf-8"))
    offsets = sorted(int(p.stem.split("_")[1]) for p in cache.glob("batch_*.npy"))
    if args.limit:
        offsets = offsets[: args.limit]
    if not offsets:
        raise SystemExit("FATAL: the cache holds no batch files")

    ids_iter = segment_ids(args.run_id)
    wanted = set(offsets)
    #: stream the ids, keeping only the offsets we are about to ingest (the checkpoint is ~1 GB)
    ids_at: dict[int, list[str]] = {}
    max_offset = max(offsets)
    offset = 0
    total_segments = 0
    for sid in ids_iter:
        batch_start = (offset // BATCH) * BATCH
        if batch_start in wanted:
            ids_at.setdefault(batch_start, []).append(sid)
        offset += 1
        if args.limit and offset > max_offset + BATCH:
            break
    total_segments = offset
    if state.get("total") and int(state["total"]) != total_segments:
        if not args.limit:
            raise SystemExit(
                f"FATAL: the cache declares total={state['total']} but the S1 checkpoint holds "
                f"{total_segments} segments - the join would be positional over a different corpus")

    store = EmbeddingStore()
    ingested = 0
    #: A ROW COUNT IS NOT A CONTENT PROOF. Every 200th batch keeps one (id, vector) pair, and after the write
    #: the store is asked for it BY ID: a transposition, a dtype mistake or a byte-order slip would keep the
    #: count right and poison every future generation silently (R5 concern on this act, 2026-11-13).
    samples: list[tuple[str, np.ndarray]] = []
    for off in offsets:
        arr = np.load(cache / f"batch_{off}.npy")
        expected = min(BATCH, total_segments - off)
        if arr.shape[0] != expected:
            raise SystemExit(
                f"FATAL: batch_{off}.npy carries {arr.shape[0]} row(s), the offset implies {expected} - "
                f"every id after this batch would be shifted")
        ids = ids_at.get(off, [])
        if len(ids) != arr.shape[0]:
            raise SystemExit(f"FATAL: batch_{off} has {arr.shape[0]} vector(s) against {len(ids)} id(s)")
        if args.apply:
            ingested += store.put_many(ids, arr)
            if len(samples) < 20 and (off // BATCH) % 200 == 0:
                samples.append((ids[arr.shape[0] // 2], arr[arr.shape[0] // 2].copy()))
        else:
            ingested += arr.shape[0]

    verified = 0
    if args.apply and samples:
        back = store.get_many([sid for sid, _v in samples])
        for sid, vector in samples:
            got = back.get(sid)
            if got is None or not np.array_equal(got, vector):
                raise SystemExit(
                    f"FAIL-CLOSED: the vector stored for {sid[:16]}... is not the vector ingested - "
                    f"the join or the write is wrong, and every future generation would reuse it")
            verified += 1

    stats = store.stats()
    rows_after = stats["rows"]
    report = {
        "run_id": args.run_id,
        "mode": "apply" if args.apply else "dry-run",
        "batches_available": len(offsets),
        "segments_total": total_segments,
        "ingested_rows": ingested,
        "store_rows": rows_after,
        "vectors_verified_by_readback": verified,
        "coverage_pct": round(100 * ingested / total_segments, 2) if total_segments else 0.0,
    }
    if args.apply and rows_after < ingested:
        raise SystemExit(f"FAIL-CLOSED: ingested {ingested} row(s) but the store holds {rows_after}")
    store.close()
    print(json.dumps(report, indent=2, sort_keys=True))
    if args.receipt:
        out = Path(args.receipt)
        out.parent.mkdir(parents=True, exist_ok=True)
        safe_write(out, json.dumps(report, indent=2, sort_keys=True) + "\n")
        print(f"receipt: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
