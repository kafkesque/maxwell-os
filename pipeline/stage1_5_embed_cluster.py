#!/usr/bin/env python3
"""
stage1_5_embed_cluster.py — FAISS R-NN + Louvain Clustering on Raw Segments.
=============================================================================
Authority: D2094, D2101, D2168, D2170, D2172, D2176 | CONSTITUTION.md §3

Input:  Prefiltered segments from Stage 1.3 checkpoint (or Stage 1 fallback)
Output: Semantic clusters with canonical source diversity scoring

Process (v3.0 actual):
  1. Load segments from Stage 1.3 or Stage 1
  2. Embed raw segment text via bge-m3 (MPS/sentence-transformers, 1024-dim native)
     Matryoshka truncation to 512d (E7) — 2× faster FAISS, 92% neighbor overlap.
     Ollama fallback available — fail-fast on dimension mismatch (D2170).
  3. FAISS IndexFlatIP cosine similarity → KNN graph
  4. Build R-NN edges (reciprocal only: A↔B requires A∈topK(B) AND B∈topK(A))
  5. Louvain community detection on R-NN graph (networkx, D2168) — no transitive chaining
  6. Source diversity: count canonical source_ids (SHA-256 author|title, D2176)
     → is_convergent: ≥2 distinct canonical sources
     → is_singleton: exactly 1 segment, is_noise=False, is_singleton=True (D2171)
  7. Write clusters + singletons to checkpoint JSONL

Why this stage is critical (D2094):
  - Clustering RAW segments preserves verbatim text for convergent extraction
  - Source diversity filtering prevents echo-chamber clusters (same book, same idea)
  - Only convergent clusters (≥2 books) produce full extraction in Stage 2
  - Ported from proven old project architecture (19,438 verified FBs)

Usage:
    python3 pipeline/stage1_5_embed_cluster.py
    python3 pipeline/stage1_5_embed_cluster.py --threshold 0.80
    python3 pipeline/stage1_5_embed_cluster.py --min-diversity 3
"""

import argparse
import hashlib
import json
import os
import sys
import tempfile
import time
from collections import Counter, defaultdict
from pathlib import Path

import faiss
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pipeline.io_guard import safe_write
from pipeline.ollama_embed import batch_embed
from pipeline.pipeline_paths import (
    CHECKPOINT_DIR,
    S13_DIR,
    S15_DIR,  # D2409: run-scoped embedding cache dir
    S15_EMBED_BACKEND,
    S15_EMBED_BATCH_SIZE,  # D2190: MPS forward batch size
    S15_EMBED_CHECKPOINT_ENABLED,  # D2409: crash-safe incremental embedding cache
    S15_EMBED_CHUNK_SIZE,  # D2189: chunked embedding
    S15_EMBED_DIM,
    S15_EMBED_MODEL,
    S15_EMBED_MODEL_HF,
    S15_EMBED_NATIVE_MRL,  # BUG-1729: part of the vector's identity, so it is part of the STORE KEY
    S15_EMBED_STORE_ENABLED,  # BUG-1729/D-3456: consult the content-addressed store before the engine
    S15_EMBED_TEXT_TRUNCATION,  # BUG-1729: the truncation that is part of a vector's identity
    S15_FAISS_THRESHOLD,
    S15_MAX_CLUSTER_SIZE,
    S15_MAX_EMBED_DROP_RATE,  # D2275: embedding quality gate threshold
    S15_MIN_CLUSTER_SIZE,
    S15_MIN_SOURCE_DIVERSITY,
    S15_NEIGHBOR_K,
    STAGE1_5_CHECKPOINT,
    STAGE1_5_SINGLETONS,
    STAGE1_CHECKPOINT,
    get_run_id,
)
from pipeline.stamp import (
    check_stage_code_fingerprint,
    get_pipeline_commit,
    stamp_record,
    write_stage_code_fingerprint,
)

# ── Constants ──────────────────────────────────────────────────────────────
FAISS_SEED: int = 42
BATCH_SIZE: int = 64  # Segments per embedding batch


# ── D2409: incremental embedding checkpoint (crash-safe resume) ────────────

def _embed_cache_dir() -> Path:
    """Run-scoped directory holding the incremental Ollama embedding cache."""
    return S15_DIR / get_run_id() / "embeddings_cache"


def _embed_state_path() -> Path:
    """Path to the embedding cache manifest (fingerprint + completed batch indices)."""
    return _embed_cache_dir() / "state.json"


def _segments_fingerprint(segments: list[dict]) -> str:
    """Stable fingerprint of the segment set (count + segment_id + text length).

    Detects upstream corpus drift: if S1/S1.3 re-runs and produces different
    segments, the cached embeddings for the OLD segments must NOT be reused.
    """
    h = hashlib.sha256()
    h.update(str(len(segments)).encode("ascii"))
    for seg in segments:
        h.update((seg.get("segment_id", "") or "").encode("utf-8", "ignore"))
        h.update(str(len(seg.get("text", ""))).encode("ascii"))
    return h.hexdigest()


def _atomic_npy_write(path: Path, arr: np.ndarray) -> None:
    """Crash-safe binary write of a .npy array (C6: tempfile → fsync → os.replace).

    Embedding cache files are regenerable intermediates, so os.replace atomicity
    is the correctness guarantee (a reader never sees a half-written batch);
    fsync provides power-loss durability per C6.
    """
    fd, tmp_path = tempfile.mkstemp(dir=str(path.parent), suffix=".npy")
    try:
        os.close(fd)
        np.save(tmp_path, arr)
        with open(tmp_path, "rb") as _f:
            os.fsync(_f.fileno())
        os.replace(tmp_path, str(path))
    except Exception:
        try:
            if os.path.exists(tmp_path):
                os.unlink(tmp_path)
        except OSError:
            pass
        raise


def _write_embed_state(fp: str, total: int, dim: int, done_batches: set[int]) -> None:
    """Persist the embedding cache manifest (atomic, crash-safe)."""
    state_path = _embed_state_path()
    state_path.parent.mkdir(parents=True, exist_ok=True)
    safe_write(
        state_path,
        json.dumps({
            "fingerprint": fp,
            "total": total,
            "dim": dim,
            "done_batches": sorted(done_batches),
        }),
    )
    write_stage_code_fingerprint(state_path, "stage1_5")  # BUG-614: bind embed cache to producing code


def load_segments(books: list[str] | None = None) -> list[dict]:
    """Load segments from Stage 1.3 prefilter or Stage 1 fallback.

    Args:
        books: when given, keep ONLY segments whose `source_book` is in this list (T-392). A book-scoped run is
            safe BECAUSE identity no longer depends on the cluster id (D-3473): the cluster is a LOCATOR for one
            generation, so a subset re-cluster moves locators without moving a single row's identity. A name in
            this list that matches NOTHING is reported and the run REFUSES, because a filter that silently keeps
            everything is a filter nobody can audit (C16).

    Returns:
        List of segment dicts with at minimum: segment_id, text, source_book.
    """
    # Stage 1.3 prefilter writes in-place to STAGE1_CHECKPOINT, but also
    # writes a flag at S13_DIR/{run_id}/checkpoint.jsonl. If the flag exists,
    # we know STAGE1_CHECKPOINT has been filtered — use it directly.
    prefilter_flag = S13_DIR / get_run_id() / "checkpoint.jsonl"
    if prefilter_flag.exists():
        # Verify it's a flag, not segments (flag has "completed" key)
        try:
            flag_data = json.loads(prefilter_flag.read_text(encoding='utf-8').strip())
            if flag_data.get("completed"):
                print(f"   ✅ Stage 1.3 prefilter completed ({flag_data.get('kept', '?')}/{flag_data.get('total', '?')} kept)")
        except (json.JSONDecodeError, KeyError) as e:
            print(f"   ⚠️  Stage 1.3 prefilter flag unreadable ({type(e).__name__}: {e}) — falling through to STAGE1_CHECKPOINT (C16)", file=sys.stderr)
        # Fall through to load from STAGE1_CHECKPOINT (which IS the filtered output)

    if STAGE1_CHECKPOINT.exists():
        print(f"   📂 Loading from Stage 1: {STAGE1_CHECKPOINT}")
        checkpoint = STAGE1_CHECKPOINT
    else:
        print("❌ No segments found. Run stage1_chunk.py (and stage1_3_prefilter.py) first.")
        sys.exit(1)

    segments: list[dict] = []
    with open(checkpoint, encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            seg = json.loads(line)
            text = seg.get("text", "").strip()
            if not text or len(text) < 20:
                continue
            segments.append(seg)

    if books:
        wanted = {b.strip() for b in books if str(b).strip()}
        selected = [seg for seg in segments if str(seg.get("source_book") or "").strip() in wanted]
        seen = {str(seg.get("source_book") or "").strip() for seg in selected}
        missing = sorted(wanted - seen)
        print(f"   📚 Book scope: {len(wanted)} requested | {len(selected)} of {len(segments)} segment(s) kept")
        if missing:
            raise SystemExit(
                f"❌ Stage 1.5: book scope names {len(missing)} book(s) that carry NO segment in this checkpoint "
                f"({missing[:5]}) — refusing rather than clustering a scope that does not exist (C16)")
        if not selected:
            raise SystemExit("❌ Stage 1.5: the book scope selected 0 segments — nothing to cluster (C16)")
        return selected

    return segments


def _assemble_embeddings(
    segments: list[dict],
    ids: list[str],
    stored: dict[str, np.ndarray],
    fresh: dict[str, np.ndarray],
) -> tuple[list[dict], np.ndarray]:
    """Join reused and freshly-embedded vectors back into the caller's ORIGINAL segment order.

    BUG-1729. The two sources are a dict keyed by `segment_id` (the content identity), so the join cannot be
    positional and cannot drift: a segment keeps its own vector whichever side answered it. A segment that
    neither side can answer was DROPPED by the embedder, and it leaves here in lockstep with its vector
    (D2172) — a vectors-without-segments (or the reverse) list is what turns cluster membership into noise.

    The result is L2-normalised exactly once, at the boundary: the store deliberately holds the model's RAW
    vectors (norms ~0.73 on bge-m3/512d, MEASURED), because normalisation is this stage's transformation and
    not a fact about the model. Normalising on write would put two different kinds of row in one store.

    Args:
        segments: The segment dicts, in the caller's order.
        ids: The `segment_id` of each segment, positionally aligned with `segments`.
        stored: Vectors the content-addressed store answered, keyed by segment id.
        fresh: Vectors this run paid the engine for, keyed by segment id.

    Returns:
        `(kept_segments, embeddings)` aligned 1:1, normalised (unit rows, zero rows left as zero).
    """
    kept: list[dict] = []
    rows: list[np.ndarray] = []
    for seg, sid in zip(segments, ids, strict=True):
        vec = stored.get(sid)
        if vec is None:
            vec = fresh.get(sid)
        if vec is None:
            continue  # dropped by the embedder: D2172 lockstep filter, never a silent zero row
        kept.append(seg)
        rows.append(np.asarray(vec, dtype=np.float32))
    if not rows:
        return kept, np.zeros((0, S15_EMBED_DIM), dtype=np.float32)
    embeddings = np.array(rows, dtype=np.float32)
    norms: np.ndarray = np.linalg.norm(embeddings, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    return kept, embeddings / norms


def _embed_segments_store_first(
    segments: list[dict],
    texts: list[str],
    model: str,
    drop_rate_denominator: int | None,
) -> tuple[list[dict], np.ndarray]:
    """Answer from the content-addressed store, and pay the engine ONLY for the ids it cannot answer.

    BUG-1729, the whole point. `embed_segments` used to persist nothing durable: its `.npy` cache is scoped to
    ONE run id and keyed by a fingerprint of the WHOLE segment set, so a new run — or one new book — discarded
    442,839 vectors (908 MB, ~219 M tokens, ~22.5 h). But an embedding is a PURE FUNCTION of the text
    (`segment_id = sha256(text)`, pipeline/stamp.py), so the durable asset is a content-addressed store keyed by
    `(model, dim, segment_id)`. MEASURED 2026-11-24: the store answers 442,839/442,839 segments of
    corpus-pass-20261112, and a 10-segment re-embed control proves each vector is the vector its text produces
    (`max|a-b| = 0.0`). FT-1's S1.5 line therefore falls from ~22.5 h to the price of the NEW works only.

    WHAT IS *NOT* REUSED. A vector is reused only for the same (model, dim); a model swap or dimension change
    is a MISS by construction, because both are in the key. The text truncation is part of the vector's identity
    too and is NOT in the key, so it is pinned to the store's declared value by a control (C12 is also served:
    it was a literal 1500 in this module).

    Args:
        segments: Segment dicts (each carrying `segment_id` and `text`).
        texts: The text actually sent to the embedder, positionally aligned with `segments`.
        model: Embedder model id, as it appears in the store key.
        drop_rate_denominator: Population the D2275 drop-rate gate divides by (the FULL corpus, so a small
            miss set cannot borrow a big denominator's leniency — and cannot suffer a small denominator's
            severity either).

    Returns:
        `(segments, embeddings)` aligned 1:1 and normalised.
    """
    from pipeline.segment_embedding_store import (
        EmbeddingStore,  # local: S1.5 must import without sqlite work
    )

    #: THE KEY MUST CARRY EVERY FACT THAT CHANGES THE VECTOR. `(model, dim)` does not: D2551's native-MRL head
    #: (ollama `dimensions=512`) returns a DIFFERENT vector for the same text under the same (model, dim), so
    #: serving a manual-truncation row to a native-MRL run would be silent corruption that no count would catch.
    #: The suffix makes a native-MRL swap a MISS by construction instead of a decision someone has to remember.
    key_model: str = f"{model}#mrl" if S15_EMBED_NATIVE_MRL else model

    ids: list[str] = [str(seg.get("segment_id") or "") for seg in segments]
    if any(not sid for sid in ids):
        raise SystemExit(
            "❌ Stage 1.5: a segment carries no segment_id, so the content-addressed store cannot key it — "
            "refusing rather than silently re-embedding the whole corpus (C16)")
    with EmbeddingStore() as store:
        stored: dict[str, np.ndarray] = store.get_many(ids, model=key_model)
        missing_idx: list[int] = [i for i, sid in enumerate(ids) if sid not in stored]
        reused = len(ids) - len(missing_idx)
        print(f"   ♻️  embedding store: {reused}/{len(ids)} segment(s) already known "
              f"({100.0 * reused / max(len(ids), 1):.1f}%) — {len(missing_idx)} to embed")
        if not missing_idx:
            return _assemble_embeddings(segments, ids, stored, {})

        sub_segments, sub_embeddings = embed_segments(
            [segments[i] for i in missing_idx],
            model,
            reuse=False,
            normalize=False,  # the store holds RAW model output; _assemble_embeddings normalises once
            drop_rate_denominator=drop_rate_denominator,
            use_run_cache=False,  # ONE persistence mechanism on this path: the store (see the arg's docstring)
        )
        # Persist BEFORE returning: a vector the engine was paid for is an asset from the instant it exists, which
        # is why a crashed run now resumes on the store instead of on a run-scoped fingerprint.
        written: int = 0
        if np.asarray(sub_embeddings).size:
            written = store.put_many(
                [str(seg.get("segment_id") or "") for seg in sub_segments], sub_embeddings, model=key_model)
        print(f"      💾 store: {written} new vector(s) persisted for the next generation")
        fresh: dict[str, np.ndarray] = {
            str(seg.get("segment_id") or ""): sub_embeddings[j] for j, seg in enumerate(sub_segments)
        }
    return _assemble_embeddings(segments, ids, stored, fresh)


def embed_segments(
    segments: list[dict],
    model: str = S15_EMBED_MODEL,
    *,
    reuse: bool = True,
    normalize: bool = True,
    drop_rate_denominator: int | None = None,
    use_run_cache: bool = True,
) -> tuple[list[dict], np.ndarray]:
    """Embed segment text via configured backend (MPS sentence-transformers, Ollama fallback).

    D2181: Unified to bge-m3 (T1.2 Option A) — same model as S4 relationship edges.
    Native 1024d → Matryoshka truncation to S15_EMBED_DIM (512d, E7).
    Ollama backend (D2190): ~15-18 seg/s via HTTP (4 workers, 5051 batches).
    MPS backend (unstable): ~4-6 seg/s, reproducibly deadlocks on bge-m3 + large corpus.

    D2189: Chunked processing — instead of tokenizing all 323K texts in one encode() call
    (which creates massive PyTorch tensors + MPS allocations ≈ 7-10GB), process in
    configurable chunks of ~20K segments at a time, writing embeddings to a memory-mapped
    numpy file on disk. GC + MPS cache flush between chunks prevents memory bloat.

    Args:
        segments: List of segment dicts with 'text' field.
        model: Ollama embedding model name (ignored when backend=mps).
        reuse: Consult the content-addressed store first (BUG-1729). False only by the one internal caller
            that embeds the miss set — never from a normal run, or the corpus is paid for twice.
        normalize: L2-normalise the returned rows. False only for the internal miss-set call, whose vectors are
            written to the store as the model's RAW output.
        drop_rate_denominator: Population the D2275 drop-rate gate divides by. None means this call's own
            segment count; the store-first caller passes the FULL corpus so a small miss set is judged at the
            same severity as the corpus it belongs to.
        use_run_cache: Write/read the RUN-SCOPED `.npy` cache (D2409). The store-first caller turns it off: two
            live persistence mechanisms on one path is a decision nobody can audit, and the run-scoped
            fingerprint BELONGS TO DIFFERENT CODE the moment the stage changes — so on a re-run it raises
            BUG-614's "producing code changed" for a subset that the store is already the authority on.
            MEASURED 2026-11-24: an all-miss call on an old run id failed exactly that way before this was
            scoped. With it off, crash safety for the miss set comes from the store write, which happens
            before the call returns.

    Returns:
        Tuple of (segments, embeddings): `segments` is the list of segment dicts
        aligned 1:1 with `embeddings` (filtered in lockstep if any batch dropped —
        D2346). `embeddings` is a float32 array of shape (n_segments, S15_EMBED_DIM),
        normalized to unit vectors.
    """
    texts: list[str] = [seg["text"][:S15_EMBED_TEXT_TRUNCATION] for seg in segments]
    total: int = len(texts)

    # ── BUG-1729 / D-3456: CONTENT-ADDRESSED REUSE, before any backend is chosen ──
    # An embedding is a pure function of the text, so a vector already paid for is served, never recomputed.
    # This is backend-agnostic on purpose: the store is keyed by (model, dim, segment_id), so whichever backend
    # produced a row, the row is that model's answer for that exact text.
    if reuse and S15_EMBED_STORE_ENABLED:
        return _embed_segments_store_first(segments, texts, model, drop_rate_denominator)

    # ── D2127r5/D2189: MPS chunked processing ───────────────────────────
    if S15_EMBED_BACKEND == "mps":
        import atexit
        import gc
        import tempfile

        try:
            import torch
            _has_torch = True
        except ImportError:
            torch = None  # type: ignore
            _has_torch = False

        chunk_size: int = S15_EMBED_CHUNK_SIZE
        n_chunks: int = (total + chunk_size - 1) // chunk_size

        print(f"   🧠 Embedding {total} segments via {S15_EMBED_MODEL_HF} "
              f"(MPS, {S15_EMBED_DIM}d, {n_chunks} chunks × ~{chunk_size})...")
        start_total: float = time.time()

        # Memory-mapped output file — avoids holding 660MB numpy array in RAM.
        # np.memmap lets us write directly to disk, OS pages only what we touch.
        tmp_fd, tmp_path = tempfile.mkstemp(suffix=".npy", prefix="s15_embeds_")
        os.close(tmp_fd)
        atexit.register(lambda p=tmp_path: os.unlink(p) if os.path.exists(p) else None)

        embeddings_mmap: np.ndarray = np.memmap(
            tmp_path, dtype=np.float32, mode="w+",
            shape=(total, S15_EMBED_DIM),
        )

        from sentence_transformers import SentenceTransformer
        st_model = SentenceTransformer(S15_EMBED_MODEL_HF, device="mps")

        for chunk_idx in range(n_chunks):
            start_idx: int = chunk_idx * chunk_size
            end_idx: int = min(start_idx + chunk_size, total)
            chunk_texts: list[str] = texts[start_idx:end_idx]
            chunk_n: int = len(chunk_texts)

            # D2190: Manual micro-batch loop — lets us flush MPS allocator periodically.
            # encode() on the whole chunk lets the MPS caching allocator retain
            # workspace across 157 batches → ~5GB/min invisible RAM growth.
            micro_batches: list[np.ndarray] = []
            for mb_start in range(0, chunk_n, S15_EMBED_BATCH_SIZE):
                mb_texts: list[str] = chunk_texts[mb_start:mb_start + S15_EMBED_BATCH_SIZE]
                mb_raw = st_model.encode(
                    mb_texts,
                    batch_size=S15_EMBED_BATCH_SIZE,
                    show_progress_bar=True,
                    device="mps",
                    normalize_embeddings=True,
                )
                micro_batches.append(np.array(mb_raw, dtype=np.float32))

                # D2190: periodic MPS allocator flush — every 20 micro-batches (~1280 segs)
                if (mb_start // S15_EMBED_BATCH_SIZE) % 20 == 19:
                    if _has_torch and torch is not None:
                        try:
                            torch.mps.empty_cache()
                        except Exception:
                            pass

            chunk_embeddings: np.ndarray = np.concatenate(micro_batches, axis=0)
            del micro_batches
            # D2189: Matryoshka truncation — bge-m3 outputs 1024d natively, truncate to 512d
            # per config. MRL training guarantees cosine ranking preserved (92% overlap per D2118).
            chunk_embeddings = chunk_embeddings[:, :S15_EMBED_DIM]
            embeddings_mmap[start_idx:end_idx, :] = chunk_embeddings

            # Free chunk tensors, flush MPS cache (prevents 2,526-batch leak)
            del mb_raw, chunk_embeddings, chunk_texts
            if _has_torch and torch is not None:
                try:
                    torch.mps.empty_cache()
                except Exception:
                    pass
            gc.collect()

            chunk_elapsed = time.time() - start_total
            overall_rate = (end_idx) / chunk_elapsed if chunk_elapsed > 0 else 0
            print(f"      chunk {chunk_idx+1}/{n_chunks} | {end_idx}/{total} ({100*end_idx/total:.1f}%) "
                  f"| {chunk_elapsed:.0f}s | {overall_rate:.0f} seg/s")

        # Verify dimension
        if embeddings_mmap.shape[1] != S15_EMBED_DIM:
            raise ValueError(
                f"Embedding dimension mismatch: model output {embeddings_mmap.shape[1]}d "
                f"≠ config S15_EMBED_DIM={S15_EMBED_DIM}d. "
                f"Check pipeline_config.yaml → stage1_5.embed_model_hf ({S15_EMBED_MODEL_HF}) "
                f"and ensure it matches the actual model output dimension."
            )

        elapsed_total: float = time.time() - start_total
        print(f"      → {total} embeddings ({S15_EMBED_DIM}d) in {elapsed_total:.1f}s "
              f"({total/elapsed_total:.0f} seg/s, {n_chunks} chunks)")

        # Flush and return the memmap (caller can read or copy)
        embeddings_mmap.flush()
        # D2346: MPS path never drops, so segments are returned unchanged (1:1
        # with embeddings). The tuple signature keeps both backends aligned.
        return segments, np.array(embeddings_mmap)  # Materialize once (FAISS needs contiguous)

    # ── Ollama HTTP fallback ────────────────────────────────────────────
    print(f"   🧠 Embedding {total} segments via {model} (Ollama, truncating to {S15_EMBED_DIM}d)...")
    start: float = time.time()

    from concurrent.futures import ThreadPoolExecutor, as_completed

    batches: dict[int, list[str]] = {}
    for i in range(0, total, BATCH_SIZE):
        batches[i] = texts[i : i + BATCH_SIZE]

    results: dict[int, list[list[float]]] = {}
    done_batches: set[int] = set()

    # ── D2409: incremental embedding checkpoint (crash-safe resume) ───────
    # S1.5's Ollama embedding is the serial long pole (~5h on the full corpus).
    # Previously a mid-embedding crash discarded every embedding and re-embedded
    # from scratch. Now completed batches are persisted per-batch + a manifest
    # so a resume skips already-embedded batches instead of re-doing hours.
    if S15_EMBED_CHECKPOINT_ENABLED and use_run_cache:
        cache_dir = _embed_cache_dir()
        state_path = _embed_state_path()
        fp = _segments_fingerprint(segments)
        # BUG-614: refuse to resume embeddings produced by a different code version.
        check_stage_code_fingerprint(state_path, "stage1_5")

        if state_path.exists():
            try:
                state = json.loads(state_path.read_text(encoding='utf-8'))
            except Exception:
                state = {}
            if (state.get("fingerprint") == fp and state.get("total") == total
                    and state.get("dim") == S15_EMBED_DIM):
                done_batches = set(state.get("done_batches", []))
                loaded_batches: set[int] = set()
                for idx in sorted(done_batches):
                    bf = cache_dir / f"batch_{idx}.npy"
                    if bf.exists():
                        try:
                            arr = np.load(bf)
                            results[idx] = [row.tolist() for row in arr]
                            loaded_batches.add(idx)
                        except Exception:
                            pass
                # D2409: drop "done" batches whose cache file is missing/corrupt so
                # they are re-embedded rather than silently dropped from the corpus.
                done_batches = loaded_batches
                if done_batches:
                    print(f"      ♻️  Resuming embeddings: {len(done_batches)}/{len(batches)} "
                          f"batches cached (~{len(done_batches) * BATCH_SIZE}/{total} segments)")
            else:
                # Fingerprint/size mismatch → discard stale cache (corpus changed).
                import shutil
                shutil.rmtree(cache_dir, ignore_errors=True)
                done_batches = set()
                results = {}

    if S15_EMBED_CHECKPOINT_ENABLED and use_run_cache:
        cache_dir.mkdir(parents=True, exist_ok=True)

    pending = {idx: batch_texts for idx, batch_texts in batches.items() if idx not in done_batches}
    print(f"      Sending {len(pending)} batches to {model} "
          f"(parallel workers=4, {len(done_batches)} cached)...")
    completed_count: int = len(done_batches)

    with ThreadPoolExecutor(max_workers=4) as executor:
        future_to_idx = {
            executor.submit(batch_embed, batch_texts, model): idx
            for idx, batch_texts in pending.items()
        }
        for future in as_completed(future_to_idx):
            idx = future_to_idx[future]
            try:
                raw = future.result()
                results[idx] = raw
                if S15_EMBED_CHECKPOINT_ENABLED and use_run_cache and raw:
                    # D2409: persist completed batch BEFORE advancing the counter
                    # (write order guarantees a "done" batch is always fully on disk).
                    _batch_arr = np.asarray(raw, dtype=np.float32)
                    if _batch_arr.ndim == 2 and S15_EMBED_DIM < _batch_arr.shape[1]:
                        _batch_arr = _batch_arr[:, :S15_EMBED_DIM]  # Matryoshka truncation at rest
                    _atomic_npy_write(cache_dir / f"batch_{idx}.npy", _batch_arr)
                    done_batches.add(idx)
                    _write_embed_state(fp, total, S15_EMBED_DIM, done_batches)
                completed_count += 1
                if completed_count % 10 == 0 or completed_count == len(batches):
                    segments_done = min(completed_count * BATCH_SIZE, total)
                    print(f"      ... {segments_done}/{total}")
            except Exception as e:
                print(f"      ⚠️  Batch at idx={idx} failed: {e}")
                results[idx] = []

    # D2172: Track successful segment indices to prevent index misalignment.
    # When a batch fails and we drop its embeddings, the segments list must be
    # filtered in lockstep. Otherwise embedding[i] no longer corresponds to
    # segments[i] — cluster membership becomes random (silent data corruption).
    all_embeddings: list[np.ndarray] = []
    successful_indices: list[int] = []
    for batch_idx in sorted(results.keys()):
        batch_start: int = batch_idx
        for seg_offset, emb in enumerate(results[batch_idx]):
            if len(emb) > 0:
                arr: np.ndarray = np.array(emb, dtype=np.float32)
                if S15_EMBED_DIM < len(arr):
                    arr = arr[:S15_EMBED_DIM]
                all_embeddings.append(arr)
                successful_indices.append(batch_start + seg_offset)

    elapsed: float = time.time() - start
    n_dropped: int = len(segments) - len(all_embeddings)

    # D2274: Ollama embedding dimension assertion — MPS path has this, Ollama path didn't.
    # Catches silent dimension mismatch (e.g., model changed from 768d to 1024d).
    if all_embeddings and len(all_embeddings[0]) != S15_EMBED_DIM:
        raise ValueError(
            f"FATAL: Ollama embedding dimension mismatch: model output {len(all_embeddings[0])}d "
            f"≠ config S15_EMBED_DIM={S15_EMBED_DIM}d. "
            f"Fix: update config/pipeline_config.yaml stage1_5.embed_dim to match the model, "
            f"or change the embedding model."
        )

    # D2275: Embedding drop-rate quality gate — fail if >0.5% of segments dropped.
    # Dropped embeddings cause silent epistemic gaps (convergences involving those
    # segments are never discovered). Config-driven threshold (C12).
    _drop_rate = n_dropped / max((drop_rate_denominator or len(segments)), 1)
    _max_drop_rate = S15_MAX_EMBED_DROP_RATE  # D2275: from config (C12), default 0.005
    if _drop_rate > _max_drop_rate:
        raise RuntimeError(
            f"FATAL: Embedding drop rate {_drop_rate:.1%} exceeds max {_max_drop_rate:.1%}. "
            f"{n_dropped}/{len(segments)} segments dropped. "
            f"Fix: check embedding model health, reduce batch_size, or increase max_embed_drop_rate in config."
        )

    print(f"      → {len(all_embeddings)} embeddings ({S15_EMBED_DIM}d) in {elapsed:.1f}s "
          f"(dropped: {n_dropped}, rate: {_drop_rate:.2%})")

    if n_dropped > 0:
        segments = [segments[i] for i in successful_indices]

    embeddings = np.array(all_embeddings, dtype=np.float32)
    if normalize:
        norms: np.ndarray = np.linalg.norm(embeddings, axis=1, keepdims=True)
        norms[norms == 0] = 1.0
        embeddings = embeddings / norms

    # D2346: return the (possibly filtered) segments alongside embeddings so the
    # caller can assert 1:1 alignment before FAISS clustering. `segments` here is
    # the original list when n_dropped == 0, or the lockstep-filtered list otherwise.
    return segments, embeddings


def balanced_cut(n: int, max_size: int) -> list[int]:
    """Return the run lengths that cut ``n`` members into `ceil(n/max_size)` nearly equal runs.

    BUG-1464 limb 1. The declared ceiling `stage1_5.max_cluster_size` is a CONTROL, so the re-cut that enforces it
    must be *provably* total rather than merely applied. The historical walk (`idxs[i:i+max_size]`) satisfies the
    ceiling but can leave a TAIL shorter than `min_cluster_size`, which trades one declared contract for another;
    cutting into `k = ceil(n/max_size)` balanced runs satisfies both ends, because every run is between
    `floor(n/k)` and `ceil(n/k)` and `ceil(n/k) <= max_size` by definition of `k`.

    Args:
        n: Number of members to cut (must be positive).
        max_size: The declared per-cluster ceiling (must be positive).

    Returns:
        One length per run; the lengths sum to `n` and each is `<= max_size`.
    """
    if max_size < 1:
        raise ValueError(f"max_size must be positive, got {max_size}")
    if n < 1:
        raise ValueError(f"n must be positive, got {n}")
    k: int = max(1, -(-n // max_size))  # ceil(n / max_size) without float rounding
    base, extra = divmod(n, k)
    return [base + (1 if i < extra else 0) for i in range(k)]


def recut_deterministic(cid: str, idxs: list[int], max_size: int, *, tag: str = "rc") -> list[tuple[str, list[int]]]:
    """Cut one over-cap cluster into deterministic sequential runs, each at or under ``max_size``.

    This is the path BUG-1464 names as the remedy: no new algorithm, no new knob. The k-means cut above preserves
    semantic boundaries but does not balance, so a dense sub-centre can absorb most members of an already-over-cap
    cluster (measured 2026-11-14: max 1,111 against a declared 500). Every part returned here carries a distinct
    key, so the caller may insert them into the same dict the source key was popped from without collision.

    Args:
        cid: The source cluster key, used to derive the child keys.
        idxs: Members of the source cluster, in their existing order (order is what makes the cut deterministic).
        max_size: The declared ceiling each part must respect.
        tag: Suffix namespace for child keys; `split` is the historical exception-path label.

    Returns:
        ``(child_key, members)`` pairs, in order, covering `idxs` exactly once.
    """
    parts: list[tuple[str, list[int]]] = []
    start: int = 0
    for i, length in enumerate(balanced_cut(len(idxs), max_size)):
        parts.append((f"{cid}_{tag}{i}", idxs[start : start + length]))
        start += length
    return parts


def split_large_cluster(
    cid: str,
    idxs: list[int],
    embeddings: np.ndarray,
    dim: int,
    min_size: int,
    max_size: int,
) -> list[tuple[str, list[int]]]:
    """Cut one over-cap cluster into semantically-cut (k-means) parts; deterministic re-cut on failure.

    Args:
        cid: The source cluster key.
        idxs: Members of the source cluster.
        embeddings: Normalized float32 array (n, dim) covering the whole corpus.
        dim: Embedding dimension.
        min_size: Minimum members per cluster (parts under this go to singles, never dropped).
        max_size: Maximum members per cluster.

    Returns:
        ``(child_key, members)`` pairs covering `idxs` exactly once.
    """
    try:
        n_sub: int = max(2, -(-len(idxs) // max_size))
        sub_emb: np.ndarray = embeddings[idxs]
        kmeans = faiss.Kmeans(d=dim, k=n_sub, niter=20, seed=FAISS_SEED)
        kmeans.train(sub_emb)
        _, labels = kmeans.index.search(sub_emb, 1)
        labels = labels.flatten()
        parts: list[tuple[str, list[int]]] = []
        for sub_idx in range(n_sub):
            member_mask: np.ndarray = labels == sub_idx
            member_idxs: list[int] = [idxs[i] for i in range(len(idxs)) if member_mask[i]]
            if member_idxs:  # empty buckets carry nobody; a NON-empty part is NEVER dropped (BUG-1464 limb 1)
                parts.append((f"{cid}_s{sub_idx}", member_idxs))
        return parts
    except Exception as e:
        print(f"   ⚠️  K-means split failed for cluster {cid}: {e}")
        return recut_deterministic(cid, idxs, max_size, tag="split")


def enforce_max_size(multi: dict[str, list[int]], max_size: int) -> int:
    """Re-cut every cluster still over ``max_size`` in place; return how many were re-cut.

    BUG-1464 limb 1, and the ONE home of the ceiling: it runs after the semantic cut, so a future splitter cannot
    silently reintroduce an over-cap cluster by forgetting to re-check. Each source key is popped before its parts
    are inserted, so no child key can collide with a live sibling.

    Args:
        multi: Multi-member clusters, keyed by cluster id (mutated in place).
        max_size: The declared ceiling every entry must respect.

    Returns:
        Number of clusters that had to be re-cut (0 == the semantic cut already respected the ceiling).
    """
    over_cap: list[str] = [cid for cid, members in multi.items() if len(members) > max_size]
    for cid in over_cap:
        members: list[int] = multi.pop(cid)
        for child_cid, chunk in recut_deterministic(cid, members, max_size):
            multi[child_cid] = chunk
    return len(over_cap)


def faiss_cluster(
    embeddings: np.ndarray,
    threshold: float,
    min_size: int,
    max_size: int,
    neighbor_k: int,
) -> tuple[dict, dict, dict]:
    """FAISS cosine clustering with reciprocal nearest-neighbor (R-NN) edges.

    R-NN eliminates the transitive ''bridge effect'' that union-find suffers from.
    Two points are connected ONLY if they are MUTUALLY in each other's top-k
    neighbors above the similarity threshold. This prevents a single weak
    bridge from merging two otherwise distinct clusters (BUG-049 root cause).

    Args:
        embeddings: Normalized float32 array (n, dim).
        threshold: Cosine similarity threshold for R-NN edge.
        min_size: Minimum members per cluster (smaller → singletons).
        max_size: Maximum before k-means split.
        neighbor_k: FAISS nearest neighbors to search.

    Returns:
        Tuple of (multi_member: dict, singletons: dict, cohesion: dict).
    """
    n: int = embeddings.shape[0]
    dim: int = embeddings.shape[1]

    # Build FAISS index
    print(f"   📐 Building FAISS IndexFlatIP ({n} vectors, {dim}d)...")
    index: faiss.IndexFlatIP = faiss.IndexFlatIP(dim)
    index.add(embeddings)

    # Search nearest neighbors
    k: int = min(neighbor_k, n)
    print(f"   🔍 Searching {k} nearest neighbors...")
    sims, neigh = index.search(embeddings, k)

    # ── Reciprocal Nearest-Neighbor + Louvain Community Detection ─────
    # D2168: Replaces Union-Find with Louvain community detection.
    #
    # WHY: Union-Find computes connected components on R-NN edges.
    # If A↔B and B↔C are both reciprocal, Union-Find merges A,B,C into one
    # component even if A and C are semantically unrelated. This is the
    # "transitive bridge effect" — R-NN constrains edge CREATION but
    # Union-Find still chains components transitively. BUG-049 was only
    # partially fixed; the documentation claim "R-NN eliminates the
    # transitive bridge effect" was mathematically false.
    #
    # Louvain community detection optimizes modularity (dense intra-community
    # edges, sparse inter-community edges). It naturally splits long chains
    # at semantic boundaries where connectivity thins out. Runs in ~100ms
    # on a graph with 300K+ nodes and reciprocal edges.
    #
    # Reference: Blondel et al. 2008, "Fast unfolding of communities in
    # large networks" (J. Stat. Mech.). Louvain is the predecessor to Leiden
    # (Traag et al. 2019) — both avoid transitive chaining. Leiden would be
    # preferred but requires igraph/leidenalg (C dependency). Louvain via
    # networkx is pure Python and already in requirements.
    print(f"   🔗 R-NN + Louvain clustering (reciprocal cos ≥ {threshold})...")

    # Build neighbor sets for O(1) reciprocity check
    neighbor_sets: list[set[int]] = []
    for i in range(n):
        nbrs: set[int] = set()
        for j, s in zip(neigh[i], sims[i], strict=False):
            if j != i and s >= threshold:
                nbrs.add(int(j))
        neighbor_sets.append(nbrs)

    # Build undirected R-NN graph (only reciprocal edges)
    import networkx as nx
    from networkx.algorithms.community import louvain_communities

    G: nx.Graph = nx.Graph()
    G.add_nodes_from(range(n))
    reciprocal_edges: int = 0
    total_edges: int = 0
    for i in range(n):
        for j in neighbor_sets[i]:
            total_edges += 1
            if i in neighbor_sets[j] and i < j:  # add each edge once
                G.add_edge(i, j)
                reciprocal_edges += 1

    # D2178: total_edges counts directed edges; reciprocal_edges counts each pair once.
    # True reciprocity = (2 * reciprocal_edges) / total_edges (each reciprocal pair = 2 directed edges)
    reciprocity: float = ((2 * reciprocal_edges) / total_edges * 100) if total_edges > 0 else 0.0
    print(f"      {reciprocal_edges}/{total_edges} edges reciprocal ({reciprocity:.0f}%) "
          f"→ Louvain on {G.number_of_nodes()} nodes, {G.number_of_edges()} edges")

    # Louvain community detection
    louvain_start: float = time.time()
    communities: list[set[int]] = louvain_communities(G, seed=FAISS_SEED)
    louvain_elapsed: float = time.time() - louvain_start
    print(f"      Louvain: {len(communities)} communities in {louvain_elapsed*1000:.0f}ms")

    # Collect clusters (plus isolated nodes as singletons)
    clusters: dict[int, list[int]] = defaultdict(list)
    assigned_nodes: set[int] = set()
    for comm_idx, comm in enumerate(communities):
        for node in comm:
            clusters[comm_idx].append(node)
            assigned_nodes.add(node)

    # Any nodes with zero edges (isolated) become individual singletons
    n_isolated: int = 0
    for i in range(n):
        if i not in assigned_nodes:
            clusters[n + n_isolated] = [i]
            n_isolated += 1

    if n_isolated > 0:
        print(f"      + {n_isolated} isolated nodes (zero reciprocal edges) → individual singletons")

    # Split by size
    multi: dict[str, list[int]] = {}
    single: dict[str, list[int]] = {}
    large_split_count: int = 0

    for cid, idxs in clusters.items():
        if len(idxs) < min_size:
            single[str(cid)] = idxs
        elif len(idxs) <= max_size:
            multi[str(cid)] = idxs
        else:
            # Semantic cut first (k-means preserves boundaries), then the ceiling is ENFORCED below.
            for sub_cid, members in split_large_cluster(cid, idxs, embeddings, dim, min_size, max_size):
                if len(members) >= min_size:
                    multi[sub_cid] = members
                else:
                    # BUG-1464 limb 1: an under-min_size part follows the SAME rule the top of this loop already
                    # applies to an under-min_size cluster (it becomes a single), rather than vanishing from both
                    # outputs as it did before. Measured 2026-11-24 on corpus-pass-20261112: 0 members dropped by
                    # this branch (442,839 loaded == 400,950 clustered + 41,889 singletons), so the hole was
                    # latent, not live - it is closed here because a silent drop cannot be detected downstream.
                    single[sub_cid] = members
                large_split_count += 1

    # BUG-1464 limb 1: `max_cluster_size` is a CONTROL, not a request. k-means does not balance, so a part of a
    # split cluster can still exceed the declared ceiling (measured 2026-11-14: 284 of 17,905 clusters over cap,
    # worst 1,111 = 2.22x). The deterministic re-cut runs on the RESULT, every time - not only on an exception.
    recut_count: int = enforce_max_size(multi, max_size)
    if recut_count:
        print(f"   📏 max_cluster_size enforced: {recut_count} split part(s) were still over {max_size} "
              f"→ re-cut deterministically (BUG-1464)")

    # Compute cohesion per cluster
    cohesion: dict[str, float] = {}
    for cid, idxs in multi.items():
        member_embs: np.ndarray = embeddings[idxs]
        centroid: np.ndarray = member_embs.mean(axis=0)
        c_norm: np.ndarray = centroid / (np.linalg.norm(centroid) + 1e-10)
        e_norm: np.ndarray = member_embs / (np.linalg.norm(member_embs, axis=1, keepdims=True) + 1e-10)
        sims_arr: np.ndarray = e_norm @ c_norm
        cohesion[cid] = float(sims_arr.mean())

    if large_split_count > 0:
        print(f"   📦 {large_split_count} sub-clusters created from large cluster splits")

    return multi, single, cohesion


def build_clusters(
    segments: list[dict],
    multi: dict[str, list[int]],
    singles: dict[str, list[int]],
    cohesion: dict[str, float],
    min_diversity: int,
) -> tuple[list[dict], list[dict]]:
    """Build cluster output records with source diversity scoring.

    Args:
        segments: Original segment dicts.
        multi: Multi-member cluster indices.
        singles: Singleton cluster indices.
        cohesion: Cluster cohesion scores.
        min_diversity: Minimum distinct books for convergent flag.

    Returns:
        Tuple of (cluster_records, singleton_records).
    """
    pipeline_commit: str = get_pipeline_commit()
    cluster_records: list[dict] = []
    singleton_records: list[dict] = []
    # D2413: progress logging — build_clusters previously ran silently over ~200K
    # records (27+ min with no output; BUG-144). Emit a line every 5000 records.
    total_records: int = len(multi) + len(singles)
    _built: int = 0

    # D2176: Canonical source identity for diversity counting.
    # OLD: source_diversity = len(distinct filenames). Same book with
    # different edition/filename would inflate diversity → false convergence.
    # NEW: source_ids = set of canonical SHA-256(author|title) hashes.
    # source_diversity = len(source_ids). source_books preserved for provenance.
    from pipeline.book_metadata import resolve_source_ids, resolve_works  # BUG-604: resolve_works = distinct WORKS

    for cid, idxs in multi.items():
        seg_ids: list[str] = [segments[i].get("segment_id", f"seg_{i}") for i in idxs]
        books_list: list[str] = sorted({segments[i].get("source_book", "unknown") for i in idxs})
        source_ids: set[str] = resolve_source_ids(books_list)   # TRUE identity (provenance; unchanged, D-3473)
        work_ids: set[str] = resolve_works(books_list)           # distinct WORKS (BUG-604 alias-collapsed)
        sid_count: int = len(work_ids)                           # diversity counts WORKS, not raw ids

        cluster: dict = {
            "cluster_id": f"cluster_{cid}",
            "segment_ids": seg_ids,
            "source_books": books_list,
            "source_ids": sorted(source_ids),
            "distinct_works": len(work_ids),
            "source_diversity": sid_count,
            "is_convergent": sid_count >= min_diversity,
            "is_noise": False,
            "cohesion": round(cohesion.get(cid, 0.0), 4),
            "size": len(idxs),
        }
        cluster = stamp_record(cluster, gen_model=S15_EMBED_MODEL)
        cluster["pipeline_commit"] = pipeline_commit
        cluster_records.append(cluster)
        _built += 1
        if total_records and _built % 5000 == 0:
            print(f"      build_clusters: {_built}/{total_records} records ({100 * _built / total_records:.1f}%)")

    for cid, idxs in singles.items():
        seg_ids = [segments[i].get("segment_id", f"seg_{i}") for i in idxs]
        books_list = sorted({segments[i].get("source_book", "unknown") for i in idxs})
        source_ids = resolve_source_ids(books_list)

        # D2171: Singletons are NOT noise — they carry unique book-specific insights.
        # "is_noise: True" was a legacy label that would cause downstream stages
        # and retrieval filters to silently drop 2,804 unique knowledge items.
        # "is_singleton: True" preserves the structural distinction without data loss.
        singleton: dict = {
            "cluster_id": f"singleton_{cid}",
            "segment_ids": seg_ids,
            "source_books": books_list,
            "source_ids": sorted(source_ids),
            "source_diversity": len(source_ids),
            "is_convergent": False,
            "is_noise": False,
            "is_singleton": True,
            "cohesion": 1.0,
            "size": len(idxs),
        }
        singleton = stamp_record(singleton, gen_model=S15_EMBED_MODEL)
        singleton["pipeline_commit"] = pipeline_commit
        singleton_records.append(singleton)
        _built += 1
        if total_records and _built % 5000 == 0:
            print(f"      build_clusters: {_built}/{total_records} records ({100 * _built / total_records:.1f}%)")

    return cluster_records, singleton_records


def verify_cluster_output(
    cluster_path: Path,
    singleton_path: Path | None,
    segments: list[dict],
    min_size: int,
    max_size: int,
) -> dict:
    """Re-read the WRITTEN cluster artifacts and refuse if they do not cover the input exactly once.

    BUG-1464 limb 1. `safe_write` guarantees atomicity, not COMPLETENESS: nothing downstream sums the population, so a
    segment that enters no cluster is invisible until someone notices a missing idea months later (the pre-fix splitter
    could do exactly that). This reads the artifact back and states three facts about the bytes on disk, refusing on the
    first that is false:

      1. every record's stated `size` equals the number of `segment_ids` it actually carries;
      2. every cluster record sits inside `[min_size, max_size]` and every singleton record strictly below `min_size`;
      3. the multiset of written segment ids equals the multiset of loaded ids - nothing lost, duplicated or invented.

    Args:
        cluster_path: The checkpoint just written.
        singleton_path: The singletons file just written, or None when this run wrote none.
        segments: The segments that were loaded and clustered.
        min_size: The declared floor (`stage1_5.min_cluster_size`).
        max_size: The declared ceiling (`stage1_5.max_cluster_size`).

    Returns:
        A receipt dict for the run log: record counts, the widest cluster, and the covered-segment total.

    Raises:
        SystemExit: on any of the four facts being false (C16 - loud, never a pass).
    """
    written: list[dict] = []
    for path in (cluster_path, singleton_path):
        if path is None or not Path(path).exists():
            continue
        with open(path, encoding="utf-8") as handle:
            written.extend(json.loads(line) for line in handle if line.strip())

    for rec in written:
        ids = rec.get("segment_ids") or []
        if int(rec.get("size", -1)) != len(ids):
            raise SystemExit(
                f"❌ Stage 1.5 output REFUSED: {rec.get('cluster_id')} claims size {rec.get('size')} but carries "
                f"{len(ids)} segment id(s) - the artifact disagrees with itself")

    clusters = [r for r in written if not r.get("is_singleton")]
    singletons = [r for r in written if r.get("is_singleton")]
    over = [r for r in clusters if int(r["size"]) > max_size]
    under = [r for r in clusters if int(r["size"]) < min_size]
    if over:
        raise SystemExit(
            f"❌ Stage 1.5 output REFUSED: {len(over)} cluster(s) exceed max_cluster_size={max_size} on disk "
            f"(worst {max(int(r['size']) for r in over)}, e.g. {over[0]['cluster_id']}) - BUG-1464")
    if under:
        raise SystemExit(
            f"❌ Stage 1.5 output REFUSED: {len(under)} cluster(s) fall below min_cluster_size={min_size} on disk "
            f"(e.g. {under[0]['cluster_id']}) - they belong in the singletons file")
    fat_singletons = [r for r in singletons if int(r["size"]) >= min_size]
    if fat_singletons:
        raise SystemExit(
            f"❌ Stage 1.5 output REFUSED: {len(fat_singletons)} singleton record(s) carry >= min_cluster_size="
            f"{min_size} segments (e.g. {fat_singletons[0]['cluster_id']}) - a cluster was mislabelled as a singleton")

    expected: Counter = Counter(str(seg.get("segment_id", f"seg_{i}")) for i, seg in enumerate(segments))
    got: Counter = Counter(str(sid) for rec in written for sid in (rec.get("segment_ids") or []))
    if got != expected:
        missing = list((expected - got).elements())[:5]
        extra = list((got - expected).elements())[:5]
        raise SystemExit(
            f"❌ Stage 1.5 output REFUSED: the written clusters do not cover the loaded segments exactly once - "
            f"{sum((expected - got).values())} segment(s) MISSING (e.g. {missing}), "
            f"{sum((got - expected).values())} unexpected/duplicated (e.g. {extra})")

    return {
        "clusters": len(clusters),
        "singletons": len(singletons),
        "segments_covered": sum(got.values()),
        "max_cluster_size": max((int(r["size"]) for r in clusters), default=0),
        "declared_max_cluster_size": max_size,
    }


def run_stage1_5(
    threshold: float = S15_FAISS_THRESHOLD,
    min_diversity: int = S15_MIN_SOURCE_DIVERSITY,
    books: list[str] | None = None,
) -> None:
    """Run Stage 1.5: Embed segments + FAISS cosine clustering.

    Args:
        threshold: Cosine similarity threshold for cluster membership.
        min_diversity: Minimum distinct books for convergent flag.
        books: T-392's BOOK-SCOPED entry point. When given, only those books' segments are embedded and clustered,
            so a repair run never re-cuts the whole corpus's locators. The choice and its cost are declared in
            config/supersede_merge.yaml#clustering (`scope: book`); an empty/None value is the historical
            whole-corpus run and is recorded as such in the same place.
    """
    CHECKPOINT_DIR.mkdir(parents=True, exist_ok=True)

    segments: list[dict] = load_segments(books)
    if not segments:
        print("❌ No segments loaded.")
        sys.exit(1)

    print(f"🔬 Stage 1.5: FAISS Cluster — {len(segments)} segments")
    print(f"   Threshold: {threshold} | Min cluster: {S15_MIN_CLUSTER_SIZE} | Max: {S15_MAX_CLUSTER_SIZE}")
    print(f"   Min source diversity: {min_diversity}")
    print(f"{'='*60}")

    # Embed
    start: float = time.time()
    segments, embeddings = embed_segments(segments)
    embed_time: float = time.time() - start

    # D2346: hard invariant — embedding[i] must correspond to segments[i].
    # A dropped batch (≤0.5% permitted by D2275) would otherwise silently
    # misalign cluster membership (embedding[i] → some later original segment).
    if len(segments) != len(embeddings):
        raise ValueError(
            f"FATAL: segment/embedding misalignment after embedding: "
            f"{len(segments)} segments vs {len(embeddings)} embeddings. "
            f"An embedding-drop path did not filter segments in lockstep."
        )

    # Cluster
    start = time.time()
    multi, singles, cohesion = faiss_cluster(
        embeddings, threshold, S15_MIN_CLUSTER_SIZE, S15_MAX_CLUSTER_SIZE, S15_NEIGHBOR_K
    )
    cluster_time: float = time.time() - start

    # Build output
    cluster_records, singleton_records = build_clusters(
        segments, multi, singles, cohesion, min_diversity
    )

    # Stats
    n_convergent: int = sum(1 for c in cluster_records if c["is_convergent"])
    n_single_source: int = len(cluster_records) - n_convergent
    sizes: list[int] = [c["size"] for c in cluster_records]

    print(f"\n{'='*60}")
    print("📊 CLUSTERING RESULTS")
    print(f"   Total clusters:         {len(cluster_records)}")
    print(f"   ├─ Convergent (≥{min_diversity} books): {n_convergent}")
    print(f"   ├─ Single-source:       {n_single_source}")
    print(f"   └─ Singletons (noise):  {len(singleton_records)}")
    if sizes:
        print(f"   Cluster size: mean={np.mean(sizes):.1f}, min={min(sizes)}, max={max(sizes)}")
    if cohesion:
        vals: list[float] = list(cohesion.values())
        print(f"   Cohesion: mean={np.mean(vals):.3f}, min={min(vals):.3f}, max={max(vals):.3f}")
    print(f"   Embed time:  {embed_time:.1f}s")
    print(f"   Cluster time: {cluster_time:.1f}s")

    # Write checkpoints
    safe_write(
        STAGE1_5_CHECKPOINT,
        "\n".join(json.dumps(c, ensure_ascii=False) for c in cluster_records) + "\n",
    )
    if singleton_records:
        safe_write(
            STAGE1_5_SINGLETONS,
            "\n".join(json.dumps(s, ensure_ascii=False) for s in singleton_records) + "\n",
        )
    # BUG-1464 limb 1: verify the BYTES, not the in-memory records - before the fingerprint binds them to this code,
    # so a bad artifact is never fingerprinted as this stage's output.
    receipt: dict = verify_cluster_output(
        STAGE1_5_CHECKPOINT, STAGE1_5_SINGLETONS, segments, S15_MIN_CLUSTER_SIZE, S15_MAX_CLUSTER_SIZE
    )
    print(f"   ✅ output verified on disk: {receipt['clusters']} cluster(s), {receipt['singletons']} singleton(s), "
          f"{receipt['segments_covered']} segment(s) covered exactly once, widest cluster "
          f"{receipt['max_cluster_size']}/{receipt['declared_max_cluster_size']}")

    write_stage_code_fingerprint(STAGE1_5_CHECKPOINT, "stage1_5")  # BUG-614: bind checkpoint to producing code

    # D2409: the embedding cache is a regenerable intermediate — drop it once the
    # cluster checkpoint is safely on disk (avoids ~640MB/run of stale-cache bloat).
    if S15_EMBED_CHECKPOINT_ENABLED:
        import shutil
        shutil.rmtree(_embed_cache_dir(), ignore_errors=True)

    print(f"\n📋 Clusters:     {STAGE1_5_CHECKPOINT}")
    if singleton_records:
        print(f"📋 Singletons:   {STAGE1_5_SINGLETONS}")

    # Gate check
    if n_convergent == 0:
        print(f"\n⚠️  WARNING: No convergent clusters (≥{min_diversity} books).")
        print(f"   Threshold {threshold} may be too strict or source diversity too low.")


def main() -> None:
    """CLI entry point."""
    parser: argparse.ArgumentParser = argparse.ArgumentParser(
        description="Stage 1.5: Embed segments + FAISS cosine clustering"
    )
    parser.add_argument(
        "--threshold", type=float, default=S15_FAISS_THRESHOLD,
        help=f"Cosine similarity threshold (default: {S15_FAISS_THRESHOLD})"
    )
    parser.add_argument(
        "--min-diversity", type=int, default=S15_MIN_SOURCE_DIVERSITY,
        help=f"Minimum distinct books for convergent flag (default: {S15_MIN_SOURCE_DIVERSITY})"
    )
    parser.add_argument(
        "--books", default="",
        help="T-392: comma-separated source books to embed+cluster (book-scoped repair run). "
             "Empty = the whole corpus, as before."
    )
    args: argparse.Namespace = parser.parse_args()

    scoped: list[str] = [b.strip() for b in str(args.books).split(",") if b.strip()]
    run_stage1_5(threshold=args.threshold, min_diversity=args.min_diversity, books=scoped or None)


if __name__ == "__main__":
    main()
