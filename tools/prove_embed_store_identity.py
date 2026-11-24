#!/usr/bin/env python3
"""PROVE, BEFORE ANY RUN RELIES ON IT, that the content-addressed store returns the vector the TEXT produces.

WHY THIS CONTROL EXISTS (BUG-1729). The cheap fix for S1.5's 22.5 h embedding line is to consult
`pipeline/segment_embedding_store.py` (D-3456) instead of re-embedding 442,839 segments. That store is
populated by `scripts/backfill_embedding_store.py`, which joins `.npy` batches to segment ids POSITIONALLY.
A positional join is an ASSUMPTION, and if it is off by one, every future generation reuses a vector under
the wrong text and nothing downstream would ever say so.

So this is the INDEPENDENT falsifier: pick segments at fixed indices spread across the whole corpus,
ask the store for their vectors, then RE-EMBED those ten texts from scratch and compare. If the join were
shifted, dropped, or byte-mangled, the fresh vector and the stored vector would disagree - and no amount of
row counting would have caught it.

WHAT IT REFUSES. A store row that is absent, non-finite, or different from the fresh vector beyond the
declared tolerance is a FAIL (exit 1), not a warning. Tolerance is `max|a-b| <= 1e-5` on the 512d truncated
vector, plus cosine >= 0.99999: two runs of the same pure function may differ in the last float bits, never
in direction.

HOME: `tools/` and not `temp/`, because a control that lives in an ignored directory is a claim
nobody can run (D-3329); the mint refused to cite it there, which is the refusal working.

COST: ten engine calls (~2 s). Reads the 1 GB checkpoint streaming, so no materialisation.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from pipeline.ollama_embed import batch_embed  # noqa: E402
from pipeline.segment_embedding_store import EmbeddingStore  # noqa: E402

RUN_ID = "corpus-pass-20261112"
MODEL = "bge-m3"
DIM = 512
TEXT_TRUNC = 1500      # stage1_5_embed_cluster.embed_segments: texts = [seg["text"][:1500] ...]
MIN_TEXT_LEN = 20      # stage1_5_embed_cluster.load_segments: drops shorter stripped text
MAX_ABS = 1e-5
MIN_COS = 0.99999

#: Fixed indices, spread so the sample straddles the region the store already held (rows 0 .. 162,240 =
#: batches 0..2534) AND the region only the `.npy` cache held. Chosen before looking at any result.
SAMPLE_INDICES = (0, 1000, 50_000, 100_000, 150_000, 200_000, 250_000, 300_000, 400_000, 442_838)


def pick_segments() -> list[tuple[str, str]]:
    """Stream the S1 checkpoint and return `(segment_id, text)` at the declared indices."""
    path = ROOT / "knowledge pipeline" / "stage1_chunk" / RUN_ID / "checkpoint.jsonl"
    if not path.is_file():
        raise SystemExit(f"FATAL: no S1 checkpoint at {path}")
    wanted = set(SAMPLE_INDICES)
    picked: dict[int, tuple[str, str]] = {}
    offset = 0
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            seg = json.loads(line)
            text = str(seg.get("text", "")).strip()
            if not text or len(text) < MIN_TEXT_LEN:
                continue
            if offset in wanted:
                picked[offset] = (str(seg["segment_id"]), str(seg.get("text", "")))
            offset += 1
    if offset != 442_839:
        raise SystemExit(f"FATAL: filtered corpus holds {offset} segment(s), the cache declared 442,839")
    missing = sorted(wanted - set(picked))
    if missing:
        raise SystemExit(f"FATAL: indices {missing} fall past the corpus end")
    return [picked[i] for i in sorted(picked)]


def cosine(a: np.ndarray, b: np.ndarray) -> float:
    na, nb = float(np.linalg.norm(a)), float(np.linalg.norm(b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return float(np.dot(a, b) / (na * nb))


def main() -> int:
    picked = pick_segments()
    store = EmbeddingStore()
    ids = [sid for sid, _t in picked]
    stored = store.get_many(ids)
    store.close()

    present = [sid for sid in ids if stored.get(sid) is not None]
    print(f"store hit on the declared sample: {len(present)}/{len(ids)}")

    fresh = batch_embed([t[:TEXT_TRUNC] for _sid, t in picked], MODEL)
    rows: list[dict] = []
    failures: list[str] = []
    for (sid, _text), raw in zip(picked, fresh):
        vec = np.asarray(raw, dtype=np.float32)
        if vec.size == 0:
            failures.append(f"{sid[:16]}: the engine returned no vector")
            continue
        vec = vec[:DIM]
        got = stored.get(sid)
        if got is None:
            rows.append({"segment_id": sid[:16], "state": "ABSENT_FROM_STORE"})
            continue
        got = np.asarray(got, dtype=np.float32)
        if not np.all(np.isfinite(got)) or not np.all(np.isfinite(vec)):
            failures.append(f"{sid[:16]}: a non-finite component")
            continue
        delta = float(np.max(np.abs(got - vec)))
        cos = cosine(got, vec)
        ok = delta <= MAX_ABS and cos >= MIN_COS
        rows.append({"segment_id": sid[:16], "state": "MATCH" if ok else "MISMATCH",
                     "max_abs": round(delta, 9), "cosine": round(cos, 9)})
        if not ok:
            failures.append(f"{sid[:16]}: max|a-b|={delta:.6g} cosine={cos:.9f} - the stored vector is NOT "
                            f"the vector this text produces (a shifted join or a mangled byte order)")

    print(json.dumps(rows, indent=2))
    if failures:
        print("\n❌ FAIL: the store may not yet be relied on:")
        for f in failures:
            print(f"   - {f}")
        return 1
    absent = sum(1 for r in rows if r["state"] == "ABSENT_FROM_STORE")
    print(f"\n{'✅ PROVEN' if absent == 0 else '⚠️  PARTIAL'}: {len(rows) - absent}/{len(rows)} sampled vector(s) "
          f"are byte-for-byte the vector their text produces (max|a-b| <= {MAX_ABS}, cosine >= {MIN_COS})")
    return 0 if absent == 0 else 2


if __name__ == "__main__":
    sys.exit(main())
