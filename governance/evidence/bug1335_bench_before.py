"""BUG-1335 PAIRED measurement: the same harness, the same corpus, the same day, ONLY the pool
function differs.

Why this exists. Running the benchmark after the change produced readings that differ from the
2026-11-06 receipts for the CONTROL legs as well (fts 0.655 -> 0.408, vector 0.862 -> 0.694,
hybrid 0.931 -> 0.712). Those receipts are two days old, so the corpus may have moved underneath
them and the difference cannot be attributed to the pool width by inspection. This driver
re-installs the PRE-D-3386 pool body in the same process and runs the SAME harness, so the two
readings differ in exactly one thing.

Both bindings must be patched: `pipeline.retrieve` resolves `_rerank_pool_size` from its own
globals on every `search()` call, and `pipeline.retrieval_benchmark` holds its OWN imported copy
(`from pipeline.retrieve import _rerank_pool_size`) which it consults when it sizes the legs.
"""
from __future__ import annotations

import sys
from pathlib import Path

REPO: Path = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

import pipeline.retrieve as retrieve  # noqa: E402
import pipeline.retrieval_benchmark as bench  # noqa: E402

OLD = lambda limit: min(max(limit * 5, 20), 100)  # the pre-D-3386 body, verbatim

retrieve._rerank_pool_size = OLD  # type: ignore[assignment]  # the SERVED path
bench._rerank_pool_size = OLD  # type: ignore[assignment]  # the A/B leg construction

print("MODE: before — the limit-coupled pool is re-installed for this process only\n")
sys.argv = ["retrieval_benchmark.py", "-k", "10"] + sys.argv[1:]
sys.exit(bench.main())
