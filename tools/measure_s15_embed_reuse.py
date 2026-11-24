#!/usr/bin/env python3
"""MEASURE the real S1.5 embedding cost for corpus-pass-20261112 through the store-first path.

This is the number FT-1's gate document has been quoting as "22.5 h". It is measured here, not estimated, and the
engine is BOOBY-TRAPPED: if any segment reaches `batch_embed`, the run fails - so the elapsed time below is
provably the cost of reuse alone (store reads + normalisation + join), with zero tokens spent.

Run:  python3 tools/measure_s15_embed_reuse.py
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "pipeline"))

from pipeline import pipeline_paths  # noqa: E402
from pipeline import stage1_5_embed_cluster as s15  # noqa: E402

RUN_ID = "corpus-pass-20261112"


def main() -> int:
    t0 = time.time()
    segments = s15.load_segments()
    t_load = time.time() - t0
    print(f"segments loaded: {len(segments)} in {t_load:.1f}s")

    def boom(texts, model=None):
        raise SystemExit(f"FAIL-CLOSED: {len(texts)} segment(s) reached the engine - reuse did NOT cover the "
                         f"corpus, so this run would have re-paid it")

    s15.batch_embed = boom  # type: ignore[assignment]

    t1 = time.time()
    kept, embeddings = s15.embed_segments(segments)
    t_embed = time.time() - t1

    report = {
        "run_id": RUN_ID,
        "segments_in": len(segments),
        "segments_out": len(kept),
        "matrix_shape": list(embeddings.shape),
        "engine_calls": 0,
        "seconds_load": round(t_load, 1),
        "seconds_embed_store_first": round(t_embed, 1),
        "declared_previous_hours": 22.5,
        "norm_check": round(float(np.linalg.norm(embeddings[0])), 6),
        "aligned": len(kept) == embeddings.shape[0],
    }
    print(json.dumps(report, indent=2))
    if len(kept) != len(segments) or not np.allclose(np.linalg.norm(embeddings, axis=1), 1.0, atol=1e-4):
        print("❌ FAIL: the reuse path did not return the whole corpus as unit rows")
        return 1
    print(f"\n✅ {len(segments)} segment(s) answered from the store in {t_embed:.1f}s "
          f"(declared cost of the same set before BUG-1729: 22.5 h)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
