#!/usr/bin/env python3
"""PRICE THE RE-CLUSTER on the real corpus — the one FT-1 line nobody has measured.

WHY THIS INSTRUMENT EXISTS. After BUG-1729/D-3638 the embedding line is 5.2 s, so the only remaining question
about S1.5 is CLUSTERING: is re-running it over 442,839 vectors a real cost, or is it minutes of CPU? The gate
document never measured it; it asserted "minutes". An asserted cost is how a 22.5 h line survived for days.

WHAT IT DOES, and what it deliberately does NOT do:
  - loads the segments and takes each vector from the CONTENT-ADDRESSED STORE (0 engine calls, by construction);
  - times the three phases separately: load, store read, cluster;
  - calls the REAL `faiss_cluster` with the DECLARED config params, so the reading includes BUG-1464 limb 1's
    enforcement pass rather than describing it;
  - writes NO artifact and touches NO production run id. It is a measurement, not FT-1.

READINGS IT REPORTS. cluster/singleton counts, the widest emitted cluster (must be <= max_cluster_size, or the
control is worthless), segments covered exactly once, and seconds per phase.

Run:  python3 tools/measure_s15_recluster_cost.py
      python3 tools/measure_s15_recluster_cost.py --emit /tmp/recluster.jsonl   # also write the records

`--emit` writes the CLUSTER RECORDS to a path the caller names (never a production run directory) so the exact
convergent population of the NEW output can be read off rather than estimated. An estimate is what put a 105-cluster
gap between a gate document and its artifact.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pipeline.stage1_5_embed_cluster as s15  # noqa: E402
from pipeline.io_guard import safe_write  # noqa: E402  (C6: an emitted receipt is a world-write)
from pipeline.segment_embedding_store import EmbeddingStore  # noqa: E402

RUN_ID = "corpus-pass-20261112"


def main(argv: list[str]) -> int:
    emit = Path(argv[argv.index("--emit") + 1]) if "--emit" in argv else None
    t0 = time.time()
    segments = s15.load_segments()
    t_load = time.time() - t0

    ids = [str(seg.get("segment_id") or "") for seg in segments]
    t1 = time.time()
    with EmbeddingStore() as store:
        vectors: dict[str, np.ndarray] = store.get_many(ids)
    t_store = time.time() - t1

    missing = [sid for sid in ids if sid not in vectors]
    if missing:
        raise SystemExit(f"FAIL-CLOSED: {len(missing)} segment(s) are not in the store, so this is not the "
                         f"re-cluster cost - it is a re-embed cost wearing its name ({missing[:3]})")
    embeddings = np.array([vectors[sid] for sid in ids], dtype=np.float32)
    #: the stage normalises at the boundary; do the SAME thing here or the reading describes a different input
    norms = np.linalg.norm(embeddings, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    embeddings = embeddings / norms

    t2 = time.time()
    multi, singletons, _cohesion = s15.faiss_cluster(
        embeddings,
        threshold=s15.S15_FAISS_THRESHOLD,
        min_size=s15.S15_MIN_CLUSTER_SIZE,
        max_size=s15.S15_MAX_CLUSTER_SIZE,
        neighbor_k=s15.S15_NEIGHBOR_K,
    )
    t_cluster = time.time() - t2

    sizes = [len(chunk) for chunk in multi.values()]
    covered = sum(sizes) + len(singletons)
    widest = max(sizes) if sizes else 0
    over = sum(1 for size in sizes if size > s15.S15_MAX_CLUSTER_SIZE)
    report = {
        "run_id": RUN_ID,
        "segments": len(segments),
        "clusters": len(sizes),
        "singletons": len(singletons),
        "segments_covered": covered,
        "segments_covered_exactly_once": covered == len(segments),
        "widest_emitted_cluster": widest,
        "declared_max_cluster_size": s15.S15_MAX_CLUSTER_SIZE,
        "clusters_over_declared_cap": over,
        "seconds_load_segments": round(t_load, 1),
        "seconds_store_read": round(t_store, 1),
        "seconds_cluster": round(t_cluster, 1),
        "minutes_cluster": round(t_cluster / 60.0, 2),
        "engine_calls": 0,
    }
    print(json.dumps(report, indent=2))

    if emit:
        import json as _json

        records = []
        for cid, chunk in multi.items():
            members = [ids[i] for i in chunk]
            books = {str(segments[i].get("source_book") or "") for i in chunk}
            records.append({"cluster_id": cid, "segment_ids": members, "size": len(chunk),
                            "source_diversity": len(books), "is_convergent": len(books) >= s15.S15_MIN_SOURCE_DIVERSITY,
                            "book_of": {ids[i]: str(segments[i].get("source_book") or "") for i in chunk}})
        body = "\n".join(_json.dumps(r) for r in records) + "\n"
        safe_write(emit, body)  # atomic (temp -> fsync -> replace), never a bare write_text
        #: READ IT BACK. An emitted measurement is the input to another instrument's reading, so a short or
        #: half-written file would silently change that reading - which is the defect the reviewer named.
        back = emit.read_text(encoding="utf-8").splitlines()
        written = [line for line in back if line.strip()]
        if len(written) != len(records):
            raise SystemExit(f"FAIL-CLOSED: wrote {len(records)} record(s) but read back {len(written)} from {emit}")
        n_conv = sum(1 for r in records if r["is_convergent"])
        print(f"   emitted {len(records)} cluster record(s) to {emit} ({n_conv} convergent), read back equal")

    ok = covered == len(segments) and over == 0
    print()
    print(f"{'✅' if ok else '❌'} re-cluster of {len(segments)} segments: {len(sizes)} cluster(s), "
          f"{len(singletons)} singleton(s), widest {widest}/{s15.S15_MAX_CLUSTER_SIZE}, "
          f"covered exactly once = {covered == len(segments)}, in {t_cluster / 60.0:.2f} min")
    if over:
        print(f"   {over} cluster(s) still exceed the declared cap - BUG-1464's enforcement did not hold")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
