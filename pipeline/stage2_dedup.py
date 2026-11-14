#!/usr/bin/env python3
"""stage2_dedup.py - Cluster splitting, near-duplicate identity and the embedding-model cache.

SPLIT OUT OF pipeline/stage2_extract.py (BUG-1344 / T-221, 2026-11-07). Not a rewrite: every function
here is BYTE-IDENTICAL to the code that stood in the driver, moved because a 168,512-byte module
cannot carry a whole-file review against the declared 100,000-byte cap (`config/r5_review_gate.yaml#
tiers.deep.max_source_chars`), so NOTHING in it could be committed at all - the remedy T-221 names is
SPLIT, never a cap raise. The partition is declared once, in temp/bug1344_deps.py#partition, and the
module graph it forms was proved ACYCLIC before this move ran; this module may import only from the
layers ABOVE it in temp/split_stage2.py#LAYERS.

The driver (pipeline/stage2_extract.py) re-exports this module's public names, so every external
importer keeps the surface it unpacks and there is ONE definition of each name.
"""
from __future__ import annotations

import json
import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pipeline.io_guard import safe_write
from pipeline.pipeline_paths import (
    S2_MINHASH_NUM_PERM,
    S2_MINHASH_THRESHOLD,
    S2_SPLIT_KMEANS_RANDOM_STATE,
    S2_SPLIT_PROBE_ENABLED,
    S2_SPLIT_PROBE_MAX_COHESION,
    S2_SPLIT_PROBE_MIN_SIZE,
    STAGE2_PROBE_CACHE,
)

# D2163: Principle Discovery Gate — probe thresholds (T0.1: now from config)
# D2176: Lowered MIN_SIZE from 50→20. A 40-segment cluster with 2 distinct
# principles would previously escape the gate and get compressed into ONE FB.
# The 291:1 compression death spiral was partly due to the gate being too conservative.
SPLIT_PROBE_ENABLED: bool = S2_SPLIT_PROBE_ENABLED        # Master switch for the probe (from config)

SPLIT_PROBE_MIN_SIZE: int = S2_SPLIT_PROBE_MIN_SIZE       # Only probe clusters with >N segments (from config)

SPLIT_PROBE_MAX_COHESION: float = S2_SPLIT_PROBE_MAX_COHESION  # Only probe clusters with cohesion below this (from config)

SPLIT_KMEANS_RANDOM_STATE: int = S2_SPLIT_KMEANS_RANDOM_STATE  # Deterministic k-means seed (from config)

def init_minhash_lsh() -> tuple:
    """Initialize MinHash LSH index for near-dedup."""
    try:
        from datasketch import MinHashLSH
        lsh = MinHashLSH(threshold=S2_MINHASH_THRESHOLD, num_perm=S2_MINHASH_NUM_PERM)
        return lsh, True
    except ImportError as e:
        raise ImportError("datasketch required for MinHash near-dedup. pip install datasketch") from e

def make_minhash(text: str, num_perm: int = S2_MINHASH_NUM_PERM):
    """Create a MinHash signature using 3-gram character shingles.

    D2178: Changed from word-level to 3-gram character shingles.
    Word-level MinHash fails on semantically identical principles with different
    wording (e.g., "Value-First Demonstration" vs "Demonstrate Value Before Asking").
    3-gram character shingles capture sub-word structure and are more robust to
    paraphrasing while still being fast.
    """
    from datasketch import MinHash
    mh = MinHash(num_perm=num_perm)
    text_lower: str = text.lower()
    for i in range(len(text_lower) - 2):
        mh.update(text_lower[i:i + 3].encode("utf-8"))
    return mh

def is_near_duplicate(text: str, lsh, minhash_cache: dict) -> tuple[bool, str | None]:
    """Check if a principle is a near-duplicate of any existing principle."""
    if lsh is None:
        return False, None
    mh = make_minhash(text)
    results = lsh.query(mh)
    if results:
        return True, None
    # BUG-154 (2026-08-21): the old counter scheme `f"mh_{len(minhash_cache)}"`
    # collides on resume — the D2382 rebuild inserts stored signatures ("mh_0"…
    # "mh_2642") with a GAP (a near-duplicate/other FB consumed a slot without
    # persisting), so `len(minhash_cache)` lands on an already-occupied index and
    # `lsh.insert` raises "The given key already exists" for every FB-producing
    # cluster (run-killer). Find the next FREE index instead.
    idx: int = len(minhash_cache)
    while f"mh_{idx}" in minhash_cache:
        idx += 1
    sig: str = f"mh_{idx}"
    lsh.insert(sig, mh)
    # D2208: LRU eviction — prevent unbounded cache growth
    if len(minhash_cache) >= 10000:
        oldest_key = next(iter(minhash_cache))
        del minhash_cache[oldest_key]
    minhash_cache[sig] = (text, mh)  # D2152: store MinHash object for jaccard comparison
    return False, sig

# D2212: Module-level SentenceTransformer cache (F-H5 fix).
# split_cluster_by_kmeans loads the model on every call (~611 times in probe phase,
# 500MB model × 2-3s per load = ~25 min wasted). Caching eliminates this.
_st_model_cache: dict[str, object] = {}

_st_model_lock: threading.Lock = threading.Lock()  # D2212: atomic first-load (threads can race)

_st_encode_lock: threading.Lock = threading.Lock()  # D2213: MPS not thread-safe — serialize encode()

def _get_st_model(model_name: str, device: str = "mps") -> object:
    """Return cached SentenceTransformer, loading on first call (thread-safe)."""
    if model_name not in _st_model_cache:
        with _st_model_lock:
            # Double-checked: another thread may have loaded it while we waited
            if model_name not in _st_model_cache:
                from sentence_transformers import SentenceTransformer
                _st_model_cache[model_name] = SentenceTransformer(model_name, device=device)
    return _st_model_cache[model_name]

def split_probe_available() -> tuple[bool, str]:
    """Can the split probe ACTUALLY run? (BUG-1444: an absent dependency made it a measured NO-OP.)

    MEASURED 2026-11-13: with `sentence_transformers` missing from the run interpreter, the probe spent
    1,966.1 s over 844 qualifying clusters and produced ZERO splits — it printed one "k-means split failed"
    line per cluster and returned the unsplit cluster, so 18.6% of the convergent lane was extracted in a
    collapsed shape while the run looked healthy. A capability that is switched ON and cannot act must refuse
    at the START, not degrade per cluster: the failure is cheap to see here and expensive to see at S4.

    Returns (available, reason). `find_spec` is used rather than an import so the check costs nothing on the
    path that does not need the model.
    """
    import importlib.util  # noqa: PLC0415 - only this check needs it

    try:
        if importlib.util.find_spec("sentence_transformers") is None:
            return False, "sentence_transformers is not importable by the interpreter running the stage"
    except (ImportError, ValueError) as exc:  # ValueError: a malformed spec, e.g. a broken install
        return False, f"sentence_transformers cannot be resolved ({type(exc).__name__}: {exc})"
    return True, ""


def split_cluster_by_kmeans(
    cluster: dict,
    segments: dict[str, dict],
    n_principles: int,
) -> list[dict]:
    """Split a cluster into N sub-clusters via k-means on segment embeddings.

    Uses bge-small-en-v1.5 on MPS (same model as S1.5) for consistency.
    Each sub-cluster inherits metadata from the parent cluster.
    """
    seg_ids: list[str] = cluster.get("segment_ids", [])
    if len(seg_ids) < n_principles * 2:
        # Too few segments to split meaningfully
        return [cluster]

    # Load segment texts
    texts: list[str] = []
    valid_ids: list[str] = []
    for sid in seg_ids:
        seg: dict | None = segments.get(sid)
        if seg is None:
            continue
        text: str = seg.get("text", "")
        if len(text) >= 30:
            texts.append(text[:1000])
            valid_ids.append(sid)

    if len(texts) < n_principles * 2:
        return [cluster]

    # Embed segments (same model as S1.5 for consistency)
    try:
        import numpy as np
        from sklearn.cluster import KMeans

        from pipeline.pipeline_paths import S15_EMBED_MODEL_HF

        # D2212: Cached model load (F-H5 fix — was loading 500MB model per call)
        model = _get_st_model(S15_EMBED_MODEL_HF)
        # D2213: MPS not thread-safe — serialize encode() across threads
        with _st_encode_lock:
            embeddings: np.ndarray = model.encode(texts, normalize_embeddings=True,
                                                    show_progress_bar=False)

        # K-means clustering
        kmeans = KMeans(n_clusters=n_principles, random_state=SPLIT_KMEANS_RANDOM_STATE,
                        n_init=10)
        labels: np.ndarray = kmeans.fit_predict(embeddings)

        # Build sub-clusters
        sub_clusters: list[dict] = []
        for label_idx in range(n_principles):
            sub_ids: list[str] = [
                valid_ids[i] for i in range(len(valid_ids))
                if labels[i] == label_idx
            ]
            if len(sub_ids) < 2:
                continue  # Skip degenerate sub-clusters

            # Compute source books for sub-cluster (D2176: canonical source_ids)
            from pipeline.book_metadata import resolve_source_ids
            sub_books: set[str] = set()
            for sid in sub_ids:
                seg = segments.get(sid)
                if seg:
                    sub_books.add(seg.get("source_book", "unknown"))
            sub_source_ids: set[str] = resolve_source_ids(list(sub_books))
            sub_sid_count: int = len(sub_source_ids)

            sub_cluster: dict = dict(cluster)
            sub_cluster["segment_ids"] = sub_ids
            sub_cluster["size"] = len(sub_ids)
            sub_cluster["source_books"] = list(sub_books)
            sub_cluster["source_ids"] = sorted(sub_source_ids)
            sub_cluster["source_diversity"] = sub_sid_count
            sub_cluster["is_convergent"] = sub_sid_count >= 2
            sub_cluster["parent_cluster_id"] = cluster.get("cluster_id", "?")
            sub_cluster["cluster_id"] = f"{cluster.get('cluster_id', '?')}_sub{label_idx}"
            sub_cluster["_is_sub_cluster"] = True
            sub_clusters.append(sub_cluster)

        if len(sub_clusters) >= 2:
            return sub_clusters
    except Exception as _split_err:
        # Fail-safe: return the original cluster if k-means fails (prefer a
        # coarser extraction to data loss) — but NEVER silent (C16).
        print(f"   ⚠️  k-means split failed for cluster "
              f"{cluster.get('cluster_id', '?')!r}: {type(_split_err).__name__}: {_split_err}",
              flush=True)

    return [cluster]

def _load_probe_cache(
    convergent: list[dict],
    single_source: list[dict],
    only_convergent: bool,
) -> list[dict] | None:
    """Load cached probe targets when valid; None if absent, stale, or corrupt.

    Crash-resume for the split-probe phase — the one pipeline phase with no
    checkpoint. A crash after 2+ hours of probing previously lost everything.
    Cache key = corpus shape (convergent/single-source counts + mode flag) so a
    stale cache from a different corpus or run mode is ignored.
    """
    if not STAGE2_PROBE_CACHE.exists():
        return None
    try:
        with open(STAGE2_PROBE_CACHE, encoding='utf-8') as f:
            pc: dict = json.load(f)
        # D2215: Always accept cache when corpus counts match, even if mode flag differs.
        # If cache was built without --only-convergent but we're now running with it,
        # load all targets — the caller filters to convergent-only after loading.
        if (
            pc.get("convergent_count") == len(convergent)
            and pc.get("single_source_count") == len(single_source)
        ):
            targets: list[dict] = pc.get("targets", [])
            return targets if targets else None
    except Exception as e:
        print(f"   ⚠️  Probe cache unreadable ({type(e).__name__}: {e}) — re-probing")
    return None

def _write_probe_cache(
    targets: list[dict],
    convergent: list[dict],
    single_source: list[dict],
    only_convergent: bool,
) -> None:
    """Persist probe-expanded targets for crash-resume. Crash-safe via safe_write."""
    try:
        payload: dict = {
            "convergent_count": len(convergent),
            "single_source_count": len(single_source),
            "only_convergent": only_convergent,
            "targets": targets,
        }
        safe_write(str(STAGE2_PROBE_CACHE), json.dumps(payload, ensure_ascii=False))
    except Exception as e:
        print(f"   ⚠️  Probe cache write failed ({type(e).__name__}: {e})")
