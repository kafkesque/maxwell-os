#!/usr/bin/env python3
"""
stage2_extract.py — Convergent Principle Extraction from Clusters.
==================================================================
Authority: D2094, D2095, D2101 | CONSTITUTION.md §3

Input:  Clusters from Stage 1.5 (FAISS) + raw segments from Stage 1
Output: Convergent Foundation Blocks with mechanism/boundary/consequence

v3.1 UPDATE (D2182): Extracts 1:N principles per cluster — 1:1 extraction was
causing 291:1 compression death spiral. LLM returns JSON array of distinct
atomic causal mechanisms. Principle Discovery Gate (D2163) splits large
low-cohesion clusters via k-means before extraction.

Process:
  1. Load clusters from Stage 1.5 checkpoint
  2. For each convergent cluster (≥2 source books):
     a. Gather 5-15 raw segment texts
     b. Build convergent extraction prompt
     c. Call LLM to extract ALL distinct mechanisms (1:N, array response)
     d. Schema: name, definition, mechanism, boundary, consequence,
        is_summary, evidence_passages
     e. Post-extraction: MinHash 3-gram dedup, gate enforcement
     e. Merged classification: depth, discipline, domain, evidence, route
  3. Gate enforcement, golden few-shot parity, MinHash dedup
  4. Crash-safe incremental checkpoint

Generator: Qwen3-Coder-30B-A3B-Instruct-MLX-4bit (OMLX)
temp: 0.0 (R7)

Usage:
    python3 pipeline/stage2_extract.py
    python3 pipeline/stage2_extract.py --only-convergent  # Skip single-source clusters
    python3 pipeline/stage2_extract.py --provider mlx     # Use MLX instead of OMLX
"""

import argparse
import ast
import json
import os
import random
import sys
import threading
import time
from collections import Counter
from collections.abc import Callable
from pathlib import Path

# THE BOOTSTRAP MUST PRECEDE THE FIRST PACKAGE IMPORT (BUG-1349). MEASURED: the split of BUG-1344 moved
# `from pipeline import stage2_schema` ABOVE this insert, so a DIRECT execution — `python3
# pipeline/stage2_extract.py`, the invocation in this file's own docstring, in pipeline/runner.py's stage table and
# in six justfile recipes — died on `ModuleNotFoundError: No module named 'pipeline'` before argparse ran, while
# every test kept passing because a test IMPORTS the module and the root is already on sys.path by then.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pipeline import stage2_schema

from pipeline.content_types import (  # D2323: config-first enum source (C12)
    CONTENT_TO_EXTRACTION_TYPE,  # D2417: conflation-rescue mapping (BUG-145)
    CONTENT_TYPES,
    EXTRACTION_TYPES,
    S2_BODY_FIELDS,  # P2-1: type-specific body fields (BUG-152 follow-up)
)
from pipeline.io_guard import load_jsonl, safe_write, safe_write_jsonl
from pipeline.stage2_resume import (  # BUG-1451: the resume ledger — records are the truth, sidecars add
    read_checkpoint as _read_checkpoint,
    read_sidecar as _read_sidecar,
    reconcile,
)
from pipeline.pipeline_paths import (
    CHECKPOINT_DIR,
    S15_DIR,  # BUG-1730
    GEN_MODEL,
    S2_ACCEPT_CONDITIONAL,  # BUG-609: allow S4 advance when failures are within tolerance
    S2_DELTA_MAX_SKIP_FRACTION,  # BUG-1730
    S2_DIR,  # BUG-1730
    S2_EXTRACTION_TYPE_DOMINANCE_WARN_RATIO,  # D2376: extraction_type over-claim canary
    S2_EVIDENCE_MIN_ELIGIBLE_PASSAGES,  # BUG-1471: floor — fewer => RE-QUEUE, never extract on furniture (the
    #   other five S2_EVIDENCE_* names were imported here for BUG-1471 and are read by NOBODY in this module: the
    #   rule they parameterise moved INTO pipeline/stage2_evidence_eligibility.py, which imports them from their
    #   declaring home pipeline_paths.py. T-456 removed them rather than leave six homes for one rule (C12).
    S2_GATE_ENABLED,
    S2_GATE_STRICT,
    S2_GEN_MAX_TOKENS,  # D2381: S2 output budget (was hardcoded 2048)
    S2_GEN_MAX_TOKENS_RETRY,  # D2381: JSON-failure fallback budget
    S2_GOLDEN_INJECT,
    S2_GOLDEN_MAX,
    S2_GOLDEN_NEGATIVE,
    S2_GOLDEN_PATH,
    S2_GOLDEN_POSITIVE,
    S2_GOLDEN_SEED,  # D2377: config-driven stratified few-shot seed
    S2_GOLDEN_SINGLE_SOURCE_INJECT,  # BUG-152: balanced single-source golden
    S2_GOLDEN_SINGLE_SOURCE_MAX,
    S2_GOLDEN_SINGLE_SOURCE_NEGATIVE,
    S2_GOLDEN_SINGLE_SOURCE_PATH,
    S2_HIGH_COHESION_THRESHOLD,  # C12: config-driven cohesion tiers
    S2_MAX_CLUSTER_SAMPLES,
    S2_MAX_FAILED_RATIO,  # D2331: fail-closed cluster-extraction tolerance
    S2_MAX_PROBE_PER_BOOK,  # D2357: per-book probe sample cap (was literal MAX_PER_BOOK=2)
    S2_MAX_PROBE_SAMPLES,
    S2_MAX_WORKERS,
    S2_MED_COHESION_THRESHOLD,  # C12: config-driven cohesion tiers
    S2_MINHASH_NUM_PERM,
    S2_MINHASH_THRESHOLD,
    S2_OMLX_RETRY,
    S2_RETRY_BACKOFF_SECONDS,  # BUG-1354: the attempt loop's declared backoff
    S2_ROUTE_VALUES,  # D2323/C12: S2 route gate (config-driven)
    S2_SINGLETON_BATCH_MAX_TOKENS_PER_ITEM,  # D2xxx: per-item output budget in a batch call
    S2_SINGLETON_BATCH_SIZE,  # D2xxx: batched singleton extraction
    S2_SPLIT_KMEANS_RANDOM_STATE,
    S2_SPLIT_PROBE_ENABLED,
    S2_SPLIT_PROBE_MAX_COHESION,
    S2_SPLIT_PROBE_MIN_SIZE,
    S15_MIN_SOURCE_DIVERSITY,
    STAGE1_5_CHECKPOINT,
    STAGE1_CHECKPOINT,
    STAGE2_CHECKPOINT,
    STAGE2_NULL_LEDGER,
    STAGE2_PROBE_CACHE,
)
from pipeline.stamp import (
    check_stage_code_fingerprint,
    get_pipeline_commit,
    make_hash_id,
    stamp_record,
    write_stage_code_fingerprint,
)

# D2276: Hybrid gate — DSPy-inspired pre-extraction filter (BUG-085 fix)
try:
    from pipeline.hybrid_gate import HybridGate
    from pipeline.hybrid_gate import format_segments_for_gate as _fmt_segs_gate
    _HYBRID_GATE_AVAILABLE: bool = True
except ImportError:
    _HYBRID_GATE_AVAILABLE = False
    HybridGate = None  # type: ignore[assignment]
    _fmt_segs_gate = None  # type: ignore[assignment]


from contextlib import contextmanager


@contextmanager
def _thread_pool_nowait(max_workers: int):
    """ThreadPoolExecutor whose exit NEVER joins workers (BUG-1469).

    ``ThreadPoolExecutor.__exit__`` calls ``shutdown(wait=True)`` — an UNTIMED join that
    parks the main thread on a wedged model-call worker (a nested join the 180 s wall-clock
    guard in ``pipeline/omlx_call.py`` cannot bound). This yields an executor that shuts
    down with ``wait=False`` plus ``cancel_futures`` so the main thread regains control and
    the supervisor's stall-kill can fire on the checkpoint instead of the lane sitting dead
    for up to two hours per hang.
    """
    import concurrent.futures
    executor = concurrent.futures.ThreadPoolExecutor(max_workers=max_workers)
    try:
        yield executor
    finally:
        executor.shutdown(wait=False, cancel_futures=True)


def discover_principles(
    cluster: dict,
    segments: dict[str, dict],
    provider: str = "maxwell_omlx",
    error_counter: list[int] | None = None,  # D2211: mutable container for nonlocal probe error count
) -> int:
    """Probe a cluster to count distinct principles via Phi-4-mini.

    Only called for convergent clusters above size/cohesion thresholds.
    Returns principle_count (0-4). Returns 1 on any error (fail-safe: don't split).

    Args:
        error_counter: Optional mutable list[int] for tracking probe failures
                       across calls without shared global state. If provided,
                       error_counter[0] is incremented on LLM failures.
    """
    # BUG-193 (D2525): `CircuitOpenError` is caught below (D2211 breaker-open
    # abort) but was never imported in this scope — a breaker-open would raise
    # `NameError` and mask the real condition (C16 fail-loud violation).
    # Deferred local import matches the existing call_llm/run_stage2 pattern
    # (no module-level circular-import risk).
    from pipeline.omlx_call import CircuitOpenError  # noqa: F401

    seg_ids: list[str] = cluster.get("segment_ids", [])
    if not seg_ids:
        return 1

    # D2173: Source-stratified sampling for the discovery probe.
    #
    # OLD: Positional sampling (seg[0], seg[step], seg[2*step]...) — blinded the
    # probe to semantic diversity. If Principle A dominates the first half of a
    # 200-segment cluster and Principle B the second half, the probe might only
    # see A and return principle_count=1, failing to split the cluster.
    #
    # NEW: Round-robin across source books (matching D2161 approach). Ensures
    # every book is represented. If there are distinct principles from different
    # books, the probe sees all of them. Target 12-15 samples with max 2 per book.
    MAX_PROBE_SAMPLES: int = S2_MAX_PROBE_SAMPLES  # T0.1: from config, was 15
    MAX_PER_BOOK: int = S2_MAX_PROBE_PER_BOOK  # D2357: from config, was 2

    # Group segment IDs by source book
    book_to_segids: dict[str, list[str]] = {}
    for sid in seg_ids:
        seg: dict | None = segments.get(sid)
        if seg is None:
            continue
        book: str = seg.get("source_book", "unknown")
        book_short: str = book.split("/")[-1].replace(".md", "")[:50] if book else "unknown"
        book_to_segids.setdefault(book_short, []).append(sid)

    # Round-robin across books: take 1 from each book per pass, up to MAX_PER_BOOK
    sampled_ids: list[str] = []
    book_lists: list[tuple[str, list[str], int]] = [
        (book, segs, 0) for book, segs in book_to_segids.items()
    ]
    while len(sampled_ids) < MAX_PROBE_SAMPLES:
        added_this_pass: bool = False
        for i, (book, segs, taken) in enumerate(book_lists):
            if taken >= MAX_PER_BOOK or taken >= len(segs):
                continue
            sampled_ids.append(segs[taken])
            book_lists[i] = (book, segs, taken + 1)
            added_this_pass = True
            if len(sampled_ids) >= MAX_PROBE_SAMPLES:
                break
        if not added_this_pass:
            break  # All books exhausted

    # Build passage texts with book labels
    books_seen: set[str] = set()
    passage_texts: list[str] = []
    entries: list[tuple[str, str]] = []
    budget: int = passage_budgets()["probe"]
    for sid in sampled_ids:
        seg = segments.get(sid)
        if seg is None:
            continue
        # BUG-159/D-3381: the probe reads the SAME passages, and a hijacked count decides how the cluster is
        # split. Prepared here for the same reason as extraction, not because its failure is louder.
        text: str = seg.get("text", "")
        book: str = seg.get("source_book", "unknown")
        book_short: str = book.split("/")[-1].replace(".md", "")[:30] if book else "unknown"
        books_seen.add(book_short)
        entries.append((f"[{book_short}]:", text))

    passage_texts, _probe_facts = _prepare_passages(entries, budget=budget)

    passages_blob: str = "\n\n".join(passage_texts)
    prompt: str = PRINCIPLE_DISCOVERY_PROMPT.format(
        n_passages=len(passage_texts),
        n_books=len(books_seen),
        passages_text=passages_blob,
    )

    # Phi-4-mini probe (fast, ~1.5s) — D2319: use VERIFY_MODEL_V2 (Phi-4-mini),
    # NOT VERIFY_MODEL (GPT-OSS). GPT-OSS is a reasoning model: during cold
    # reload it emits only reasoning_content → "content missing" → call_llm
    # returns None → probe failure >10% → PROBE ABORT. Phi-4-mini is
    # non-reasoning and JSON-mode safe for principle counting (with source text).
    # D2209: Route through call_llm to respect --provider flag (was hardcoded OMLX).
    try:
        from pipeline.pipeline_paths import VERIFY_MODEL_V2
        result: dict | None = call_llm(
            prompt=prompt,
            model=VERIFY_MODEL_V2,
            system=PRINCIPLE_DISCOVERY_SYSTEM,
            provider=provider,
        )
        if result is None:
            # D2211: call_llm returned None → LLM infrastructure failure
            if error_counter is not None:
                error_counter[0] += 1
            import sys
            print(f"   ⚠️  Discovery probe: LLM returned None for {cluster.get('cluster_id', '?')}",
                  file=sys.stderr)
            return 1
        if isinstance(result, dict):
            count: int = result.get("principle_count", 1)
            if isinstance(count, int) and 0 <= count <= 4:
                return count
            # D2211: dict returned but count invalid → also a failure
            if error_counter is not None:
                error_counter[0] += 1
    except CircuitOpenError:
        # D2211: Breaker open — abort probe phase entirely
        raise
    except Exception as e:
        # D2177 (C16): Log probe failures — don't silently swallow.
        # Fail-safe: return 1 (don't split), but operator must know.
        import sys
        print(f"   ⚠️  Discovery probe failed for {cluster.get('cluster_id', '?')}: {type(e).__name__}: {e}",
              file=sys.stderr)

    return 1
def _validate_mode_flags(
    only_convergent: bool,
    only_single_source: bool,
    reset_single_source: bool,
) -> None:
    """Fail fast on contradictory/unsafe mode-flag combinations (P2-1 / BUG-152).

    Guards against a silent data-loss footgun: --reset-single-source drops old
    single-source FBs, so it must never run while convergent clusters are also
    being extracted (only_single_source=False). And the two mode-selector flags
    are mutually exclusive by construction.
    """
    if only_convergent and only_single_source:
        raise ValueError("--only-convergent and --only-single-source are mutually exclusive")
    if reset_single_source and not only_single_source:
        raise ValueError("--reset-single-source requires --only-single-source")
def _write_verified_json(path: str | Path, payload: list) -> None:
    """Write a JSON list ATOMICALLY and READ IT BACK — a checkpoint write that cannot verify itself is a claim.

    WHY THIS EXISTS (MEASURED, R5 deep review of this file 2026-11-07). The segids and gated-ids writes were
    already atomic — temp name beside the destination, json, flush, fsync, `os.replace` — but NOTHING re-read
    them, so a write that silently truncated was indistinguishable from a good one until RESUME, hours later.
    Their sibling `_write_checkpoint_jsonl` has self-verified since BUG-106; these two never did. The two
    sequences were also duplicated four times, which is why one helper replaces all four call sites.

    A mismatch is LOUD and NOT fatal (C16, on D2383's own reasoning): the checkpoint is a RESUME optimisation, so
    aborting a long extraction over it costs more than re-processing five clusters — a resume that re-does work is
    safe, a run that dies is not.
    """
    import tempfile

    dest: Path = Path(path)
    tmp = tempfile.NamedTemporaryFile(mode="w", suffix=dest.suffix or ".json", delete=False, dir=str(dest.parent))
    try:
        json.dump(payload, tmp)
        tmp.flush()
        os.fsync(tmp.fileno())
        tmp.close()
        os.replace(tmp.name, dest)
    except Exception as e:
        # D2383 (C16): never swallow silently — a failed write only means those clusters get re-processed on
        # resume (safe), but it MUST be observable.
        print(f"   ⚠️  {dest.name} write failed: {type(e).__name__}: {e}", flush=True)
        if os.path.exists(tmp.name):
            os.unlink(tmp.name)
        return
    try:
        with open(dest, encoding="utf-8") as fh:
            read_back: object = json.load(fh)
    except Exception as e:
        print(f"   ⚠️  {dest.name} read-back failed: {type(e).__name__}: {e} — the write is UNVERIFIED", flush=True)
        return
    if read_back != payload:
        print(f"   ⚠️  {dest.name} read-back MISMATCH: wrote {len(payload)} item(s), read "
              f"{len(read_back) if isinstance(read_back, list) else type(read_back).__name__} — the checkpoint is "
              "NOT what this run believes it wrote", flush=True)


def _write_verified_jsonl(path: str | Path, records: list[dict], *, force_shrink: bool = False) -> None:
    """Write JSONL atomically AND READ IT BACK, raising when the file on disk is not what was offered.

    WHY THIS EXISTS (R5 deep review of this file, 2026-11-14). `io_guard.safe_write_jsonl` is the repo's verified
    atomic writer — it fsyncs, compares the byte count AND the record count on disk, and refuses to replace with a
    partial file — but it does not PARSE what it wrote, so a payload that lands the right NUMBER of lines with the
    wrong CONTENT passes it. Every OTHER persistent artifact this stage writes already verifies itself
    (`_write_verified_json` for the segids and gated-ids sidecars, `_write_checkpoint_jsonl` for the checkpoint);
    the NULL ledger was the one that did not, and it is the one written for a LATER reader (BUG-1343 prerequisite
    1) rather than for this run's own resume.

    WHY IT RAISES, when its sibling only warns. D2383's reasoning (a resume optimisation may not kill a long run)
    applies to the checkpoint and the sidecars, which this run can rebuild. It does not apply here: the caller of
    THIS helper is the NULL-ledger block, which is C23-fenced — a raise there is caught and reported as
    `NULL LEDGER NOT WRITTEN ... LOST`, so verification costs the run nothing and the difference between "written
    and checked" and "written, unchecked, possibly wrong" stays visible.
    """
    dest: Path = Path(path)
    safe_write_jsonl(dest, records, force_shrink=force_shrink)
    try:
        read_back: list[dict] = load_jsonl(dest, context=f"{dest.name} read-back")
    except Exception as e:  # noqa: BLE001 - re-raised with the file named (C16), never swallowed
        raise RuntimeError(f"{dest.name}: read-back FAILED ({type(e).__name__}: {e})") from e
    if read_back != records:
        raise RuntimeError(
            f"{dest.name}: read-back MISMATCH — wrote {len(records)} row(s), read {len(read_back)} "
            f"(first divergence at row "
            f"{next((i for i, (a, b) in enumerate(zip(records, read_back, strict=False)) if a != b), 'n/a')})"
        )


# ── BUG-1354: THE ATTEMPT LOOP AS A READING, NOT A COUNT OF TRIES ────────────────────────────────────
# The defect was not "it retries". It was that the loop could not say WHY an attempt failed, so an
# operator could not tell a retry that had a chance from one that was paid for nothing, and the terminal
# line read `LLM failed` whatever the cause. THREE FACTS MADE THAT INVISIBLE, and they are why this lives
# in one function rather than inline:
#   * `call_llm` catches its own transport exceptions, prints them and returns None — so an outer
#     `except Exception` almost never fires, and the reason died one layer BELOW the loop. It now hands
#     the exception to the `on_error` sink its caller passes.
#   * a None return and a raised exception are the SAME event (a failed attempt). Inline, only the raise
#     slept and only the raise was skipped on the terminal attempt; None fell straight through, unlogged.
#   * the loop threw away what it had spent: `S2_OMLX_RETRY + 1` attempts with no record of how many
#     failed or whether the failure repeated. `_distinct_reasons` is the quantity that answers the
#     question the bug's title asks, as EVIDENCE — 3 attempts / 1 distinct reason says the identical
#     request failed identically, which at temp=0.0 is what a retry cannot fix.
# NO CLASSIFIER IS ADDED (D-3381): a guessed transient-vs-deterministic rule would be a rule the model is
# asked to obey about its own obedience. The taxonomy has to be MEASURED out of these records first.
LLM_FAILED: str = "_llm_failed"
NO_RESULT_REASON: str = "call returned no result (None) and reported no reason"


def call_llm_retrying(
    invoke: Callable[[Callable[[BaseException], None]], dict | list | None],
    *,
    cid: str,
    attempts: int,
    backoff_seconds: float = S2_RETRY_BACKOFF_SECONDS,
    sleep: Callable[[float], None] = time.sleep,
    emit: Callable[[str], None] = print,
) -> tuple[dict | list | None, dict | None]:
    """Call the model up to `attempts` times, keeping the REASON of every failure (BUG-1354).

    `invoke(report)` performs one attempt and may call `report(exc)` to name an exception it caught
    itself instead of raising it — that is `call_llm`'s shape, and without the sink its reason never
    reaches this loop. A `None` result and a raised exception are treated identically: both are a
    failed attempt, both are logged, both are followed by the same backoff.

    Returns `(result, None)` on the first non-None result. Otherwise returns `(None, marker)` where the
    marker names the attempts spent, how many DISTINCT reasons were seen (3 attempts / 1 distinct
    reason is the evidence that retrying could not have changed the outcome) and the LAST reason
    verbatim, so the caller's terminal line can carry the cause instead of the word "failed".

    `CircuitOpenError` propagates untouched (D2211): the breaker has already made the judgement, and
    retrying it here would spend attempts against an open circuit.
    """
    # Deferred local import, matching this module's existing pattern (BUG-193/D2525) — no module-level
    # import of the client on a driver that must run under a bare interpreter.
    from pipeline.omlx_call import CircuitOpenError

    reasons: list[str] = []
    for attempt in range(1, attempts + 1):
        reported: list[str] = []          # at most one element: the reason the call itself caught
        result: dict | list | None = None
        try:
            result = invoke(lambda exc: reported.append(f"{type(exc).__name__}: {exc}"))
        except CircuitOpenError:
            raise
        except Exception as exc:
            reported.append(f"{type(exc).__name__}: {exc}")
        if result is not None:
            return result, None
        reason: str = reported[0] if reported else NO_RESULT_REASON
        reasons.append(reason)
        emit(f"      ⚠️  {cid}: attempt {attempt}/{attempts} failed — {reason}"
             + ("" if attempt < attempts else " (NO further attempt)"))
        if attempt < attempts:
            sleep(backoff_seconds)
    return None, {
        LLM_FAILED: True,
        "cluster_id": cid,
        "_attempts_failed": len(reasons),
        "_attempts_total": attempts,
        "_distinct_reasons": len(dict.fromkeys(reasons)),
        "_last_error": reasons[-1] if reasons else NO_RESULT_REASON,
    }


def llm_failure_of(rows: list[dict]) -> dict | None:
    """The terminal model-failure row among a cluster's rows, or None — pure (BUG-1354).

    A transport failure is NOT a schema failure (`_failed`) and NOT a judgement about the passage
    (`_null`): the three facts get three representations, because one representation for three facts is
    the defect BUG-1343 fixed on the NULL side.
    """
    for row in rows:
        if row.get(LLM_FAILED):
            return row
    return None


# T-221/free-agency: the evidence allow-list moved to its own module (pure functions, 0 external
# consumers) so THIS file could return under the 100,000-byte R5 cap. Re-exported here so every
# existing call site is byte-for-byte unchanged (BUG-1471 allow-list semantics untouched).
from pipeline.stage2_evidence_eligibility import (
    _eligible_evidence,
    _excerpt_sha16,
)

def run_stage2(
    provider: str = "omlx",
    only_convergent: bool = False,
    delta_from: str | None = None,  # BUG-1730
    only_single_source: bool = False,
    reset_single_source: bool = False,
    gate_enabled: bool = S2_GATE_ENABLED,
    gate_strict: bool = S2_GATE_STRICT,
    hybrid_gate: bool = False,
    reprocess_gated: bool = False,
    limit: int | None = None,
) -> None:
    """Run Stage 2: Convergent principle extraction from clusters.

    Args:
        provider: "omlx" or "mlx" for LLM inference.
        only_convergent: Skip single-source clusters.
        only_single_source: Extract ONLY single-source clusters (skip convergent).
            P2-1 / BUG-152 follow-up — re-extract the single-source phase with the
            balanced golden + per-type body schemas while leaving the already-correct
            convergent FBs untouched. Mutually exclusive with only_convergent.
        reset_single_source: On resume, drop OLD single-source FBs (is_convergent=False)
            and un-mark single-source cluster IDs so they are RE-extracted (the pre-fix
            single-source FBs were re-labelled as principle and lacked type-specific
            body fields — BUG-152). Convergent FBs are preserved. Only meaningful with
            only_single_source.
        gate_enabled: Enable gate enforcement.
        gate_strict: Force [] on NULL-route with content.
        hybrid_gate: D2276 — Use DSPy-inspired pre-extraction gate to skip non-principle clusters.
        reprocess_gated: D2421 — Re-process clusters summary-gated (is_summary=true) on resume.
            Un-marks gated IDs from processed_ids so they re-enter extraction with the
            content_type-aware gate (D2417). Requires a prior run's .gated_ids sidecar.
            A cluster that clears the gate on a reprocess pass is pruned from gated_ids
            (D2421-fix), so a second --reprocess-gated run does not re-extract it.
    """
    # D2215: Force write-through logging (tee/nohup/pipe corrupt buffered output on macOS)
    # python3 -u should be enough, but TextIOWrapper on macOS still buffers on
    # non-TTY fds. write_through=True forces every write() to flush immediately.
    import io as _io
    import sys as _sys
    try:
        _sys.stdout = _io.TextIOWrapper(_sys.stdout.buffer, write_through=True, line_buffering=True)
        _sys.stderr = _io.TextIOWrapper(_sys.stderr.buffer, write_through=True, line_buffering=True)
    except (AttributeError, ValueError):
        pass  # already unbuffered or fd redirected

    CHECKPOINT_DIR.mkdir(parents=True, exist_ok=True)

    # Load clusters
    clusters: list[dict] = load_clusters()

    # Filter: convergent vs single-source
    _validate_mode_flags(only_convergent, only_single_source, reset_single_source)

    convergent: list[dict] = [c for c in clusters if c.get("is_convergent")]
    single_source: list[dict] = [c for c in clusters if not c.get("is_convergent") and not c.get("is_noise", False)]
    noise: list[dict] = [c for c in clusters if c.get("is_noise", False)]

    if only_convergent:
        target_clusters: list[dict] = convergent
    elif only_single_source:
        target_clusters: list[dict] = single_source
    else:
        target_clusters = convergent + single_source

    if delta_from:
        from pipeline.s2_delta import DeltaRefused, apply_delta

        try:
            target_clusters, _delta = apply_delta(
                target_clusters, delta_from, Path(S15_DIR) / delta_from / "checkpoint.jsonl",
                Path(S2_DIR) / delta_from / "checkpoint.jsonl", S2_DELTA_MAX_SKIP_FRACTION)
        except DeltaRefused as exc:
            raise SystemExit(f"❌ Stage 2: --delta-from {delta_from!r}: {exc} (run without it to extract all)") from exc
        print(f"   🎯 DELTA vs {delta_from!r}: {_delta['targets_skipped']} done, {len(target_clusters)} to extract")
    # Load segments
    segments: dict[str, dict] = load_segments()

    # Golden examples
    golden_path: str | None = S2_GOLDEN_PATH
    if golden_path and not os.path.isabs(str(golden_path)):
        golden_path = str(Path(__file__).resolve().parent.parent / golden_path)
    pos_ex, neg_ex, golden_total = load_golden_parity(
        golden_path, S2_GOLDEN_POSITIVE, S2_GOLDEN_NEGATIVE, S2_GOLDEN_MAX
    )

    # Format golden few-shot examples for LLM injection (D2127r3)
    few_shot_text: str = ""
    if S2_GOLDEN_INJECT and pos_ex:
        few_shot_text = format_golden_fewshot(pos_ex, neg_ex)
        print(f"   🎯 Golden few-shot: {len(pos_ex)} pos + {len(neg_ex)} neg examples ({len(few_shot_text)} chars)")

    # BUG-152: balanced single-source golden — inject into single-source/singleton
    # extraction (previously zero few-shot there, causing re-labelling + over-fire).
    ss_golden_path: str | None = S2_GOLDEN_SINGLE_SOURCE_PATH
    if ss_golden_path and not os.path.isabs(str(ss_golden_path)):
        ss_golden_path = str(Path(__file__).resolve().parent.parent / ss_golden_path)
    ss_pos, ss_neg, ss_golden_total = load_golden_single_source(
        ss_golden_path, S2_GOLDEN_SINGLE_SOURCE_NEGATIVE, S2_GOLDEN_SINGLE_SOURCE_MAX
    )
    ss_few_shot_text: str = ""
    if S2_GOLDEN_SINGLE_SOURCE_INJECT and ss_pos:
        ss_few_shot_text = format_golden_fewshot_single_source(ss_pos, ss_neg)
        ss_roles = [str(e.get("expected_fb", {}).get("content_type", "principle")) for e in ss_pos]
        print(f"   🎯 Single-source golden few-shot: {len(ss_pos)} pos (roles={ss_roles}) "
              f"+ {len(ss_neg)} neg ({len(ss_few_shot_text)} chars)")

    # D2211: Health check — use stress_test (real chat requests, not just /v1/models)
    if provider == "omlx":
        from pipeline.omlx_call import CircuitOpenError, stress_test_omlx
        health = stress_test_omlx(verbose=False)
        if not health["healthy"]:
            print(f"❌ OMLX stress test FAILED: {health['verdict']}")
            for r in health["results"]:
                if r.get("error"):
                    print(f"   [{r['size']} chars]: {r['error']}")
            sys.exit(1)

    print(f"🧠 Stage 2: Convergent Extraction — {len(target_clusters)} clusters")
    print(f"   Convergent (≥{MIN_CONVERGENT_BOOKS} books): {len(convergent)}")
    print(f"   Single-source: {len(single_source)} | Noise: {len(noise)}")
    print(f"   Provider: {provider} | Model: {GEN_MODEL} | temp=0.0")
    print(f"   Golden: {golden_total} examples | Gate: {'on' if gate_enabled else 'off'}")
    print(f"   Hybrid Gate (D2276): {'✅ enabled' if hybrid_gate else 'off'} | Split Probe: {'on' if SPLIT_PROBE_ENABLED else 'off'}")
    print(f"{'='*60}")

    # D2276: Initialize hybrid gate if enabled — pre-filters clusters before extraction
    _hybrid_gate = None
    if hybrid_gate:
        if _HYBRID_GATE_AVAILABLE and HybridGate is not None:
            _hybrid_gate = HybridGate(provider=provider)
            print(f"   🚪 Hybrid gate initialized (model={_hybrid_gate._model})")
        else:
            print("   ⚠️  Hybrid gate requested but hybrid_gate.py not available — proceeding without gate")
            hybrid_gate = False

    # Helper: gather cluster segment texts for gate evaluation (D2276)
    def _gather_cluster_segments(cluster: dict, segs: dict) -> list[dict]:
        """Collect segment dicts for a cluster from the segments lookup."""
        member_ids = cluster.get("member_segment_ids", [])
        result = []
        for sid in member_ids:
            if sid in segs:
                result.append(segs[sid])
            if len(result) >= 8:  # Max 8 segments for gate efficiency
                break
        return result

    # ═══════════════════════════════════════════════════════════════════════
    # D2163: Principle Discovery Gate — probe convergent clusters for N>1
    # ═══════════════════════════════════════════════════════════════════════
    # BUG-1444 (C16): a probe switched ON whose dependency cannot be imported is a measured NO-OP — 1,966 s
    # over 844 qualifying clusters producing ZERO splits, with each cluster returned UNSPLIT (18.6% of the
    # convergent lane in a collapsed shape) while the run looked healthy. A declared capability that cannot act
    # must REFUSE AT THE START rather than degrade per cluster. `--only-single-source` never probes convergent
    # clusters, so it is exempt by construction rather than by permission.
    if SPLIT_PROBE_ENABLED and not only_single_source and convergent:
        _probe_ok, _probe_why = split_probe_available()
        if not _probe_ok:
            print(f"\n❌ REFUSING TO START: stage2.split_probe_enabled is true but the probe cannot run — "
                  f"{_probe_why}.", file=sys.stderr)
            print("   Two honest options: (a) declare `stage2.split_probe_enabled: false` in "
                  "config/pipeline_config.yaml and", file=sys.stderr)
            print("   record the quality consequence (qualifying clusters are extracted UNSPLIT, relying on the "
                  "model's own", file=sys.stderr)
            print("   multi-principle emission), or (b) install the dependency into the RUN interpreter:",
                  file=sys.stderr)
            print(f"     {sys.executable} -m pip install sentence-transformers", file=sys.stderr)
            print("   Doing neither leaves the probe writing ~2 s of dead time per qualifying cluster and "
                  "collapsing their shape.", file=sys.stderr)
            sys.exit(2)

    split_count: int = 0
    extra_fbs_estimate: int = 0
    cached_targets: list[dict] | None = None
    if not only_single_source:
        cached_targets = _load_probe_cache(convergent, single_source, only_convergent)
    if only_single_source:
        # Single-source-only: the split-probe only ever sub-divides CONVERGENT
        # clusters, so it is irrelevant here. target_clusters already == single_source.
        cached_targets = None
        print(f"   🎯 Single-source-only: {len(single_source)} clusters (convergent skipped)")
    elif cached_targets is not None:
        target_clusters = cached_targets
        # D2215: If running --only-convergent but cache includes single-source,
        # filter to convergent-only targets. Cache built with full corpus can
        # serve both modes.
        if only_convergent:
            n_before: int = len(target_clusters)
            target_clusters = [t for t in target_clusters if t.get("is_convergent")]
            print(f"   📂 Probe cache loaded: {n_before} targets → {len(target_clusters)} convergent (--only-convergent filter)")
        else:
            print(f"   📂 Probe cache loaded: {len(target_clusters)} extraction targets — re-probe skipped")
    elif SPLIT_PROBE_ENABLED and convergent:
        print(f"\n🔍 Principle Discovery Gate: probing {len(convergent)} convergent clusters...")
        expanded_targets: list[dict] = []
        probes_run: int = 0
        probe_total: float = 0.0

        # Parallel probe (D2xxx): Phi-4 GPU calls + k-means CPU overlap via ThreadPool.
        # Same per-cluster decisions as sequential (kmeans random_state=42, per-cluster
        # independence); results rebuilt in original order for a deterministic cache.
        import concurrent.futures
        _qualifying: list[tuple[int, dict]] = [
            (i, c) for i, c in enumerate(convergent)
            if c.get("size", 0) > SPLIT_PROBE_MIN_SIZE
            and c.get("cohesion", 1.0) < SPLIT_PROBE_MAX_COHESION
        ]

        # D2211: Mutable error counter for nonlocal probe failure tracking
        probe_errors: list[int] = [0]

        def _probe_split(item: tuple[int, dict]) -> tuple[int, list[dict]]:
            """Probe one cluster; return (index, sub_clusters); [] if not split."""
            _i, _c = item
            try:
                _n: int = discover_principles(_c, segments, provider, error_counter=probe_errors)
                if _n > 1:
                    _sub: list[dict] = split_cluster_by_kmeans(_c, segments, _n)
                    if len(_sub) > 1:
                        return _i, _sub
            except CircuitOpenError:
                # D2211: Breaker open during probe — let it propagate
                raise
            except Exception as _e:
                probe_errors[0] += 1
                print(f"   ⚠️  probe worker error ({_c.get('cluster_id', '?')}): {type(_e).__name__}: {_e}")
            return _i, []

        _t0_all: float = time.time()
        with _thread_pool_nowait(S2_MAX_WORKERS) as _ex:  # BUG-1469: shutdown(wait=False), never untimed join
            _futures = [_ex.submit(_probe_split, item) for item in _qualifying]
            for _f in concurrent.futures.as_completed(_futures):
                _idx, _subs = _f.result()
                probes_run += 1
                if _subs:
                    _c = convergent[_idx]
                    split_count += 1
                    extra_fbs_estimate += len(_subs) - 1
                    print(f"   ✂️  {_c.get('cluster_id', '?')[:30]}: {_c.get('size', 0)}s/{_c.get('cohesion', 1.0):.3f}coh → {len(_subs)} principles, {len(_subs)} sub-clusters")
        probe_total = time.time() - _t0_all
        # Rebuild in original order (deterministic, cache-friendly)
        _split_map: dict[int, list[dict]] = {}
        for _f in _futures:
            _idx, _subs = _f.result()
            if _subs:
                _split_map[_idx] = _subs
        for _i, _c in enumerate(convergent):
            if _i in _split_map:
                expanded_targets.extend(_split_map[_i])
            else:
                expanded_targets.append(_c)

        # Add single-source clusters unchanged — but ONLY outside --only-convergent
        # (BUG-0XX: this extend previously ran unconditionally, silently defeating
        #  the --only-convergent flag and sending all single-source clusters to extraction)
        if not only_convergent:
            expanded_targets.extend(single_source)

        # BUG-107: a k-means sub-cluster of a convergent parent can drop below the
        # ≥2-source bar (is_convergent=False). Under --only-convergent those
        # single-source sub-clusters must NOT be extracted. Filter the extraction
        # targets only — the cache keeps the UNFILTERED list so a later run without
        # --only-convergent can still recover them (cache is mode-agnostic).
        target_clusters = expanded_targets
        if only_convergent:
            target_clusters = [t for t in target_clusters if t.get("is_convergent")]
        _write_probe_cache(expanded_targets, convergent, single_source, only_convergent)
        print(f"   ✅ Probe: {probes_run} clusters checked in {probe_total:.1f}s")
        print(f"   ✂️  Split: {split_count} clusters → +{extra_fbs_estimate} expected FBs")
        print(f"   📊 Total extraction targets: {len(target_clusters)} (was {len(convergent) + len(single_source)})")

        # D2211: Fail-closed — abort if probe error rate exceeds threshold
        if probes_run > 0 and probe_errors[0] / probes_run > 0.10:
            raise RuntimeError(
                f"❌ PROBE ABORT: {probe_errors[0]}/{probes_run} clusters failed "
                f"({probe_errors[0]/probes_run:.1%}). Aborting before extraction."
            )
        print(f"{'='*60}")

    # Dedup infrastructure
    lsh, minhash_ok = init_minhash_lsh()
    minhash_cache: dict = {}
    dedup_lock: threading.Lock = threading.Lock()  # D2212: thread safety for MinHash (F-H11 fix)
    all_fbs: list[dict] = []
    seen_fb_ids: dict[str, int] = {}  # BUG-1470: fb_id -> index in all_fbs (exact-content dedup, main thread only)
    total_extracted: int = 0
    total_skipped: int = 0
    total_exact_dup: int = 0  # BUG-1470: exact fb_id twins counted, never written (D-3474 "one line per id")
    total_null: int = 0
    null_shapes: Counter = Counter()  # BUG-1343: bare (the blind-directive shape) / reasoned / named / incomplete
    null_rows: list[dict] = []        # BUG-1343 prerequisite 1: the rows the sidecar persists (was counters only)
    null_lock: threading.Lock = threading.Lock()
    total_null_cued: int = 0          # BUG-1343: NULLs drawn from passages carrying instruction-shaped text
    total_gate_violations: int = 0
    total_requeued: int = 0  # BUG-1471: clusters whose evidence was all furniture/residue — held, not extracted
    failed_clusters: int = 0  # D2331: terminal LLM failures (silent-skip audit)
    prep_total: dict[str, int] = {}        # BUG-159/D-3381: the preparation's reading, aggregated under the lock
    prep_lock: threading.Lock = threading.Lock()
    pipeline_commit: str = get_pipeline_commit()

    # ── PROBE SLICE (--limit) - the instrument D-3461 needs — a bounded, PRODUCTION-FAITHFUL sample ──────
    # WHY IT EXISTS. pass^k (config/s2_quality_gate.yaml, D-3461) needs two INDEPENDENT runs
    # over the SAME clusters, and S2 costs ~25 s/cluster: the only affordable instrument is a
    # slice. This flag narrows the TARGET LIST and nothing else — the real closure still builds
    # the prompt, applies the gate, parses, and stamps every record. It re-implements none of
    # it, which is the same discipline the S4 byte-identity bench (D2492) used.
    # WHY IT REFUSES A NON-EMPTY CHECKPOINT. A --limit against the live generation would
    # silently truncate 12,730 clusters to N while looking like a normal run. A probe must
    # start from nothing, so a probe run_id (MAXWELL_RUN_ID) is the only legal way in.
    if limit is not None:
        if limit < 1:
            print("❌ --limit must be >= 1", file=sys.stderr)
            sys.exit(2)
        # A PROBE MUST RUN UNDER A PROBE RUN ID. An empty checkpoint is not enough: on the
        # generation's own run id the live S2 checkpoint does not exist YET, so a --limit 12
        # there would seed it with 12 records that the real run then treats as processed and
        # skips - a silent shortfall with a clean-looking report (the BUG-632 shape). The run id
        # is the only thing that distinguishes "a sample" from "the first 12 of a generation".
        from pipeline.pipeline_paths import get_run_id  # noqa: PLC0415

        if not get_run_id().startswith("probe"):
            print(f"❌ REFUSING --limit: run id {get_run_id()!r} is a GENERATION id, not a probe id.", file=sys.stderr)
            print("   Set MAXWELL_RUN_ID=probe-<label> and give that run id the same S1/S1.5 input, or", file=sys.stderr)
            print("   the sample would seed the live checkpoint and be skipped by the real run.", file=sys.stderr)
            sys.exit(2)
        if STAGE2_CHECKPOINT.exists() and STAGE2_CHECKPOINT.stat().st_size > 0:
            print(f"❌ REFUSING --limit {limit}: {STAGE2_CHECKPOINT} already holds records.", file=sys.stderr)
            print("   A probe must start from an EMPTY checkpoint. Set MAXWELL_RUN_ID to a probe id,", file=sys.stderr)
            print("   point that run's S1.5 input at the corpus you want to sample, and re-run.", file=sys.stderr)
            sys.exit(2)
        _n_available: int = len(target_clusters)
        target_clusters = target_clusters[:limit]
        print(f"🔬 PROBE LIMIT: {len(target_clusters)} of {_n_available} clusters "
              f"(checkpoint {STAGE2_CHECKPOINT})", flush=True)

    # BUG-610: capture the FULL corpus target count BEFORE the resume filter shrinks
    # target_clusters. The D2331 fail-closed ratio MUST be failed/total-corpus, NOT
    # failed/remaining-subset — otherwise a resume with only 5 remaining clusters turns
    # 2-3 deterministic schema failures into 60-67% and hard-fails (exit 1) instead of
    # advancing within max_failed_ratio tolerance.
    total_corpus_targets: int = len(target_clusters)

    # Resume support
    processed_ids: set[str] = set()
    gated_ids: set[str] = set()  # D2421: cluster IDs gated by is_summary (reprocessable)
    segids_file: str = str(STAGE2_CHECKPOINT) + ".segids"
    gated_ids_file: str = str(STAGE2_CHECKPOINT) + ".gated_ids"
    # BUG-1451 (C16): the FBs are the RECORD and the sidecars are an OPTIMISATION. Every branch below is
    # keyed on the CHECKPOINT's existence, never on a sidecar's: the code-fingerprint rail used to sit behind
    # `and os.path.exists(segids_file)`, so losing an optimisation file disabled the BUG-614 protection, and a
    # resume with no `.segids` silently re-extracted the entire corpus with the FBs unread on disk.
    if STAGE2_CHECKPOINT.exists():
        # BUG-614: refuse to resume a checkpoint produced by a different code version.
        check_stage_code_fingerprint(STAGE2_CHECKPOINT, "stage2")
        # BUG-1451 D: an UNREADABLE checkpoint is not an ABSENT one. The old path warned and started fresh,
        # and the first incremental beat then rewrote this very file with force_shrink=True — the documented
        # recovery for corruption was to destroy it. REFUSE instead: a human moves the file aside.
        prior_fbs, read_status = _read_checkpoint(STAGE2_CHECKPOINT)
        if read_status not in ("ok", "absent"):
            print(f"\n❌ REFUSING TO START: the S2 checkpoint exists but cannot be read ({read_status}).",
                  file=sys.stderr)
            print(f"   Path: {STAGE2_CHECKPOINT}", file=sys.stderr)
            print("   Starting fresh here would OVERWRITE it on the first checkpoint beat (force_shrink=True), "
                  "so prior work would be destroyed, not resumed. Move it aside and re-run:", file=sys.stderr)
            print(f'     mv "{STAGE2_CHECKPOINT}" "{STAGE2_CHECKPOINT}.quarantine-$(date +%Y%m%dT%H%M%S)"',
                  file=sys.stderr)
            sys.exit(2)
        try:
            all_fbs.extend(prior_fbs)
            # BUG-1470: seed the exact-content dedup map from the resumed rows, so a re-entered
            # cluster cannot write a second line under an fb_id already on disk (the same defect
            # that left one id written 6 times on the frozen fixture — D-3474).
            seen_fb_ids.clear()
            for _i, _fb in enumerate(all_fbs):
                _id = _fb.get("fb_id")
                if _id:
                    seen_fb_ids.setdefault(_id, _i)
            # The sidecars may only ADD to what the records prove (BUG-1451 B/C); a missing or unreadable
            # one is a reported state, never an error and never a reason to discard a record.
            processed_ids, segids_status = _read_sidecar(segids_file)
            gated_ids, _gated_status = _read_sidecar(gated_ids_file)
            resume_reading = reconcile(all_fbs, processed_ids, gated_ids, segids_status=segids_status)
            processed_ids = resume_reading.processed_ids
            for _line in resume_reading.report():
                print(_line)
            if reprocess_gated and gated_ids:
                processed_ids -= gated_ids
                print(f"   ♻️  Reprocessing {len(gated_ids)} previously-gated clusters (--reprocess-gated)")
            # P2-1 / BUG-152: --reset-single-source — replace the pre-fix single-source
            # FBs (re-labelled as principle, missing type-specific body fields) with a
            # clean re-extraction. Drop OLD is_convergent=False FBs from the checkpoint
            # and un-mark single-source cluster IDs so they re-enter extraction. The
            # already-correct convergent FBs (is_convergent=True) are preserved verbatim.
            if reset_single_source:
                ss_cids: set[str] = {c.get("cluster_id", "") for c in single_source}
                kept: list[dict] = [fb for fb in all_fbs if fb.get("is_convergent")]
                n_dropped: int = len(all_fbs) - len(kept)
                all_fbs[:] = kept
                n_unmarked: int = len(processed_ids & ss_cids)
                processed_ids -= ss_cids
                gated_ids -= ss_cids
                print(f"   ♻️  Reset single-source: dropped {n_dropped} old single-source FBs, "
                      f"un-marked {n_unmarked} single-source cluster IDs for re-extraction")
            # D2215: Detect cluster-ID format mismatch between old segids and current probe cache.
            # Old probe used "cluster_N_subN", new probe uses "cluster_N_sN_subN". Zero overlap
            # means the segids are from a different probe format — discard them to avoid silent reprocessing.
            # NOTE: compare against the FULL corpus (convergent + single_source), not the
            # mode-filtered target_clusters — in --only-single-source mode the convergent IDs
            # in processed_ids are intentionally absent from target_clusters, which must not
            # be misread as a format mismatch (that would discard the preserved convergent FBs).
            all_cids: set[str] = {c.get("cluster_id", "") for c in (convergent + single_source)}
            if processed_ids and not (processed_ids & all_cids):
                # BUG-1451 D: this used to DISCARD the checkpoint's FBs and start fresh — i.e. it resolved
                # "this checkpoint belongs to another corpus" by deleting the only copy of the work. The
                # detection is right and stays; the resolution is a human's, because the file may be the only
                # surviving record of a 60-hour run (and `os.replace` on the first beat would end it).
                print(f"\n❌ REFUSING TO START: the S2 checkpoint does not belong to this corpus "
                      f"({len(processed_ids)} recorded cluster ID(s), 0 overlap with {len(all_cids)} corpus "
                      f"cluster(s)).", file=sys.stderr)
                print(f"   Path: {STAGE2_CHECKPOINT}", file=sys.stderr)
                print("   Nothing was discarded. If this checkpoint is a different run's, move it aside and",
                      file=sys.stderr)
                print("   re-run (its FBs are the only copy of that run's work); if it is THIS run's, the", file=sys.stderr)
                print("   cluster-ID format changed and the checkpoint must be regenerated from S1.5.", file=sys.stderr)
                print(f'     mv "{STAGE2_CHECKPOINT}" "{STAGE2_CHECKPOINT}.quarantine-$(date +%Y%m%dT%H%M%S)"',
                      file=sys.stderr)
                print(f'     mv "{segids_file}" "{segids_file}.quarantine" 2>/dev/null || true', file=sys.stderr)
                sys.exit(2)
            else:
                print(f"   📋 Resuming: {len(processed_ids)} clusters processed → {len(all_fbs)} FBs")
                # D2215: CRITICAL — filter targets BEFORE submitting to executor.
                # Without this, workers re-process already-done clusters (~15h wasted)
                # and the main loop silently skips their output via `continue`.
                n_before_resume: int = len(target_clusters)
                target_clusters = [c for c in target_clusters
                                   if c.get("cluster_id") not in processed_ids]
                print(f"   📋 Remaining after resume filter: {len(target_clusters)} clusters "
                      f"(skipped {n_before_resume - len(target_clusters)} already-processed)")
                # D2382: rebuild dedup infra from checkpoint FBs. Resume loaded
                # all_fbs but left minhash_cache + lsh EMPTY — the post-collection
                # dedup then assigned each new FB a counter sig ("mh_0") that collides
                # with the first checkpoint FB's stored sig, so every new FB was
                # compared against ITSELF (jaccard=1.0) and rejected as near-duplicate.
                if minhash_ok:
                    for _fb in all_fbs:
                        _sig = _fb.get("minhash_signature")
                        _def = _fb.get("definition", _fb.get("name", ""))
                        if not _sig or not _def:
                            continue
                        _mh = make_minhash(_def)
                        minhash_cache[_sig] = (_def, _mh)
                        if lsh is not None:
                            lsh.insert(_sig, _mh)
        except Exception as e:
            # BUG-1451 D (C16): this handler used to DISCARD `all_fbs` and "start fresh" — and the first
            # incremental beat then overwrote the checkpoint it had just failed to interpret. A resume that
            # cannot read its own state is a question for a human, not an invitation to re-spend 60 hours:
            # the records are on disk and stay there.
            import traceback
            print(f"\n❌ REFUSING TO START: the S2 resume state could not be interpreted "
                  f"({type(e).__name__}: {e})", file=sys.stderr)
            print(f"   Path: {STAGE2_CHECKPOINT}", file=sys.stderr)
            print("   Nothing was discarded and nothing was overwritten. Inspect the traceback below; the",
                  file=sys.stderr)
            print("   checkpoint's records are intact and can be restarted from by moving the sidecars aside:",
                  file=sys.stderr)
            print(f'     mv "{segids_file}" "{segids_file}.quarantine"  # if the sidecars are the problem',
                  file=sys.stderr)
            print(f"   Traceback: {traceback.format_exc()[-400:]}", file=sys.stderr)
            sys.exit(2)

    # ── Worker: process one cluster (D2148: tiered + parallel) ──────────
    def _process_cluster(cluster: dict) -> list[dict]:
        """Process one cluster and return list of FB dicts — NEVER an empty list.

        D2178: Return type unified to list[dict] — no more dict|list ambiguity.
        Multi-principle extraction now handled uniformly by the caller loop.
        BUG-1354: a cluster that yields nothing still yields a ROW saying why (`_null` for a judgement,
        `_failed` for a schema failure, `_llm_failed` for a failed call), because an empty list is a
        failure with no reason — the exact shape this bug was filed about.
        """
        cid: str = cluster.get("cluster_id", "?")
        is_conv: bool = cluster.get("is_convergent", False)
        # D2176: source_diversity from S1.5 uses canonical source_ids (not filenames).
        # Fallback: if source_ids available, use len(source_ids); else len(source_books).
        book_count: int = cluster.get("source_diversity",
                          len(cluster.get("source_ids", cluster.get("source_books", []))))

        # D2276: Hybrid gate — pre-filter before expensive extraction.
        # The gate is a cheap LLM call (~50 tokens, ~1s) vs full extraction (~28s).
        # From D2250 benchmark: gate is a perfect NEGATIVE filter (rejects 5/6 negatives).
        # Fail-open: gate error → proceed with extraction (prefer false positive to data loss).
        if hybrid_gate and is_conv and _hybrid_gate is not None:
            try:
                # Build compact segment text for gate decision
                raw_segs = _gather_cluster_segments(cluster, segments)
                seg_text = _fmt_segs_gate(raw_segs) if _fmt_segs_gate else "\n".join(
                    s.get("text", "")[:350] for s in raw_segs[:8]
                )
                gate_route = _hybrid_gate.decide(seg_text, cluster.get("source_books", []))
                if gate_route == "NULL":
                    # BUG-1343 forensic fix (2026-11-09): this NULL comes from the PRE-EXTRACTION GATE, not from
                    # the model's bytes. Without a shape it fell through to `bare` at the counting site, and `bare`
                    # is exactly the shape an HONEST abstention also produces - so every gate decision was being
                    # counted into the one bucket the blind-directive census reads. `_gate_reason` was written here
                    # and READ NOWHERE until the sidecar below gave it a consumer.
                    return [{"_null": True, "cluster_id": cid, "_null_shape": "gated",
                             "_gate_reason": "hybrid-gate-NULL"}]
            except Exception as _gate_err:
                # Fail-open by design (prefer false-positive extraction to data loss),
                # but NEVER silent (C16): the gate is a cheap negative filter — its
                # failure must be observable, not swallowed.
                print(f"   ⚠️  Hybrid gate error (proceeding fail-open): "
                      f"{type(_gate_err).__name__}: {_gate_err}", flush=True)

        # Tiered prompt: convergent = full synthesis, single-source = simplified
        # D2231: Removed "or book_count >= 2" — convergence gate is is_convergent
        # flag from S1.5 clustering (which already encodes source diversity).
        # Source count alone must not trigger convergent extraction.
        # T-415/D-3506 clause 3: the passage gate runs INSIDE the builders (before sampling), so a prompt can no longer
        # contain a passage that failed config#stage1.passage_gate. When the gate removes passages and leaves fewer than
        # config#stage2.passage_gate.min_admissible_passages, the cluster is HELD here — the same channel BUG-1471 uses
        # for all-furniture evidence: counted, printed, never retried, never extracted from a depleted pool. An FB from
        # one surviving passage of a five-passage cluster would still CLAIM convergence, and that claim would no longer
        # be supported by the evidence the gate left standing.
        try:
            if is_conv:
                prompt, evidence_passages = build_convergent_prompt(cluster, segments)
                system = SYSTEM_PROMPT
            else:
                prompt, evidence_passages = build_single_source_prompt(cluster, segments)
                system = SINGLE_SOURCE_SYSTEM
        except PassageGateHold as _hold:
            return [{"_requeue": True, "cluster_id": cid,
                     "_requeue_reason": f"passage gate HELD the cluster: {_hold}"}]
        # BUG-1471: evidence-eligibility allow-list at S2 write time. Drop TOC/page-number furniture and
        # converter residue from the evidence that will be STORED (and later verified against by S5); if fewer
        # than the floor remain, RE-QUEUE the cluster rather than spend a model call extracting on furniture.
        _eligible, _dropped = _eligible_evidence(evidence_passages)
        if len(_eligible) < S2_EVIDENCE_MIN_ELIGIBLE_PASSAGES:
            return [{"_requeue": True, "cluster_id": cid,
                     "_requeue_reason": f"all {len(evidence_passages)} evidence passage(s) ineligible "
                                        f"(furniture/residue — BUG-1471)"}]
        if _dropped:
            print(f"   🧼 {cid}: dropped {_dropped} ineligible evidence passage(s) (BUG-1471)", flush=True)
        evidence_passages = _eligible
        # BUG-159/D-3381: the preparation's reading rides on the prompt (`MeasuredPrompt.facts`) and is summed into
        # the run total. A prompt built by a path that did NOT prepare (a caller re-implementing one) reports
        # nothing here, and `passage_summary` then under-counts rather than inventing a clean passage.
        _accumulate_facts(prep_total, getattr(prompt, "facts", None), prep_lock)

        # Call LLM with retry — BUG-1354: the loop KEEPS the reason, the attempts spent and how many
        # distinct reasons were seen, so a failure is diagnosable from the run log alone.
        result, llm_failure = call_llm_retrying(
            lambda report: call_llm(
                prompt, system, GEN_MODEL, provider,
                few_shot=(
                    few_shot_text if (few_shot_text and is_conv)
                    else (ss_few_shot_text if (ss_few_shot_text and not is_conv) else None)
                ),
                on_error=report,
            ),
            cid=cid,
            attempts=S2_OMLX_RETRY + 1,
        )

        if llm_failure is not None:
            return [llm_failure]

        # BUG-157: non-object LLM responses (bare string/number) from
        # parse_json_robust. Retry ONCE with an explicit object-only instruction;
        # if still non-object, fail closed (D2331) — no opaque AttributeError.
        if not isinstance(result, (dict, list)):
            print(f"      ⚠️  Non-object result ({type(result).__name__}) for {cid} — "
                  f"retrying with JSON-only repair", flush=True)
            try:
                result = call_llm(
                    prompt + "\n\nReturn ONLY a single JSON object. No prose, no quotes wrapping the object.",
                    system, GEN_MODEL, provider,
                    few_shot=None,
                )
            except CircuitOpenError:
                raise
            except Exception as _repair_err:
                print(f"      ⚠️  repair retry failed for {cid}: "
                      f"{type(_repair_err).__name__}: {_repair_err}", flush=True)
        # Normalize: drop non-dict elements from an array response (the model
        # emitting a bare list of strings — e.g. obeying instructions embedded in
        # a prompt-engineering source passage). Collapse to a SINGLE cluster
        # failure if nothing extractable remains — never N per-element failures.
        if isinstance(result, list):
            result = [x for x in result if isinstance(x, dict)]
        if not isinstance(result, dict) and not (isinstance(result, list) and result):
            return [{"_failed": True, "cluster_id": cid,
                     "_schema_errors": [f"non-object result: {type(result).__name__}"]}]

        # D2176: Handle both single-object and array responses.
        # If LLM returns [{...}, {...}], process each as a separate FB.
        # If LLM returns {...}, process as single FB (backward compatible).
        principles: list[dict] = result if isinstance(result, list) else [result]

        # D2178: Always return list — caller loop handles uniform iteration
        fbs: list[dict] = []
        for principle in principles:
            fb = _build_fb_from_result(principle, cluster, evidence_passages, cid)
            if fb:
                fbs.append(fb)
        return fbs


    def _build_fb_from_result(
        result: dict,
        cluster: dict,
        evidence_passages: list[str],
        cid: str,
    ) -> dict | None:
        """D2176: Build an FB record from a single extraction result.

        Extracted from _process_one to support both single and multi-principle returns.
        """
        # BUG-157: parse_json_robust can return a bare JSON string (the model
        # emitted a string literal like "null" or prose instead of an object).
        # Guard BEFORE any .get() — otherwise AttributeError crashes the worker
        # with an opaque message instead of the fail-closed (D2331) schema path.
        if not isinstance(result, dict):
            return {"_failed": True, "cluster_id": cid,
                    "_schema_errors": [f"non-object result: {type(result).__name__}"]}

        # Check for NULL route
        route: str = result.get("route", "FB").strip().upper()
        if route == "NULL":
            # BUG-1343/D-3273: a NULL is a CLAIM, and until 2026-11-08 three different facts shared one
            # representation here: "the passage holds no extractable object", "the passage told the model to say
            # so", and "the model named an object and routed NULL anyway". Nothing is refused and nothing is
            # rewritten — the answer stands exactly as the model gave it; what changes is that the row now CARRIES
            # the three readings a later reader needs to tell those facts apart.
            #   _null_shape        bare | reasoned | named   — `bare` is what BOTH a blind directive and an honest
            #                      abstention produce (measured), so on its own it is a reading, never evidence
            #   _null_cue          the FIRST contamination cue the passage carries (a claim about the PASSAGE)
            #   _null_model_reason the model's own words, so the judgement is not lost with the verdict
            # WHY NOT A PROMPT CLAUSE DEMANDING A CITATION: it was built and MEASURED 2026-11-08 — honest
            # extraction fell from 8/10 to 1/10 FBs and the directive still got through (D-3385). The census asks
            # the bytes and cannot perturb a run.
            return {"_null": True, "cluster_id": cid,
                    "_null_shape": null_shape(result),
                    "_null_cue": contamination_cue(" ".join(evidence_passages)),
                    "_null_model_reason": str(result.get("null_reason") or "")[:200]}

        # D2417 (BUG-145): repair extraction_type/content_type conflation BEFORE
        # validation, so a role leaked into the FORM field is rescued rather than
        # rejected (the 183-cluster T1.1 failure).
        result = _normalize_role_fields(result)

        # D2180: Schema validation (T2.2) — catch malformed LLM output before it enters pipeline
        is_valid, schema_errors = validate_fb_output(result)
        if not is_valid:
            # D2403: schema/inference failure is NOT a semantic NULL — mark FAILED so the
            # caller counts it in failed_clusters (D2331 gate) and does NOT mark it processed.
            import sys as _sys
            print(f"   ⚠️  Schema validation failed for {cid}: {'; '.join(schema_errors[:3])}",
                  file=_sys.stderr)
            return {"_failed": True, "cluster_id": cid, "_schema_errors": schema_errors}

        # Validate required fields — unified reading with fallback for single-source schema
        name: str = result.get("name", "").strip()
        definition: str = result.get("definition", "").strip()
        mechanism: str = result.get("mechanism", "").strip()
        boundary: str = result.get("boundary", result.get("application", "")).strip()
        consequence: str = result.get("consequence", result.get("failure_mode", "")).strip()
        is_summary: bool = result.get("is_summary", False)
        extraction_type: str = result.get("extraction_type", "").strip()  # D2376: absent → "" (no over-claim)
        content_type: str = result.get("content_type", "principle").strip()

        # D2214: Removed redundant check — validate_fb_output already enforces definition ≥30 chars.
        # Qwen3-Coder produces concise definitions that pass validation but were caught here.
        if not name or not definition:
            # BUG-1343: the SECOND silent NULL, told apart at no cost. This one is not the model's verdict at
            # all — it answered FB and the envelope failed — so it is a DIFFERENT fact from "the passage holds
            # nothing" and must not share a representation with it either. Behaviour is unchanged (still counted
            # as a NULL and still marked processed); only the reason it is counted becomes a value.
            return {"_null": True, "cluster_id": cid, "_null_shape": "incomplete_fb",
                    "_null_model_reason": "the reply carried no name or definition — an incomplete FB, not an empty "
                                          "passage"}

        # Gate: reject summaries (D2417/BUG-146: content_type-aware).
        # is_summary=true means "pure restatement, no extractable object". But a
        # non-principle role (process_template/process_instance/growth_edge/
        # tool_instruction) IS an extractable object — the model often flags
        # is_summary=true for single-source method/tool/case content because the
        # convergent prompt ties is_summary to "no convergent mechanism" (which is
        # structurally always-true for single-source). Only gate when the object is
        # (or defaults to) a principle — i.e. a genuine restatement.
        non_principle_roles: frozenset[str] = CONTENT_TYPES - {"principle"}
        if is_summary and gate_enabled and content_type not in non_principle_roles:
            return {"_gate": True, "cluster_id": cid}

        # D2457: deterministic code-role guard (single-source path) — same fail-safe
        # as the singleton builder: code + empty process_template → tool_instruction.
        _cg_ct, _cg_body, _cg_flag = _code_role_guard(
            content_type, result, " ".join(evidence_passages)
        )
        if _cg_flag:
            content_type = _cg_ct
            result = {**result, **_cg_body}
            if not extraction_type:
                extraction_type = "normative_heuristic"
        # D2471: narrative-role guard — empty PT that is NOT code → principle.
        _ng_ct, _ng_body, _ng_flag = _narrative_role_guard(
            content_type, result, " ".join(evidence_passages)
        )
        if _ng_flag:
            content_type = _ng_ct
            result = {**result, **_ng_body}
            if not extraction_type:
                extraction_type = "descriptive_model"

        # Build FB record
        fb_id: str = make_hash_id(name, definition)
        fb: dict = {
            "fb_id": fb_id,
            "name": name,
            "definition": definition,
            "mechanism": mechanism,
            "boundary": boundary,
            "consequence": consequence,
            # D2452: elaboration is PRINCIPLE-ONLY — blank for non-principle roles
            # (the model sometimes emits it for PT/PI/GE/TI despite BUG-173 prompt fix).
            "elaboration": _blank_elaboration_for_non_principle(
                result.get("elaboration", ""), content_type
            ),
            "is_summary": is_summary,
            "extraction_type": extraction_type,
            "content_type": content_type,
            "evidence_passages": result.get("evidence_passages", evidence_passages[:5]),
            "evidence_passages_shown": evidence_passages,
            "route": route,
            "source_cluster": cid,
            "source_books": _sanitize_books(cluster.get("source_books", [])),  # D2449
            "source_ids": cluster.get("source_ids", []),
            "source_segments": cluster.get("segment_ids", []),
            "cluster_cohesion": cluster.get("cohesion", 0.0),
            "cluster_size": cluster.get("size", 0),
            "source_diversity": cluster.get("source_diversity",
                          len(cluster.get("source_ids", cluster.get("source_books", [])))),
            "is_convergent": cluster.get("is_convergent", True),
        }

        # P2-1: capture type-specific body fields (PT steps/trigger, TI syntax/
        # parameters, PI instance_text, GE body, etc.) beyond the shared core_body.
        fb.update(_capture_type_specific_fields(result, content_type))
        if _cg_flag:  # D2457: record the deterministic correction for audit traceability
            fb["code_role_corrected"] = True

        # Enrich with author/title/year + citation + primary_source (BUG-061).
        # D2449: shared `_enrich_provenance` helper — identical to the singleton
        # path so bibliographic provenance can never drift between S2 paths.
        fb.update(_enrich_provenance(cluster.get("source_books", []), evidence_passages))

        # BUG-1470 / D-3473: identity is content, not the cluster. Every row now carries the
        # canonical cluster id AND the (source_book, excerpt_sha16) provenance anchor — the book
        # half is `primary_source.book` (stamped above), the excerpt half is the sha256 of the
        # primary evidence passage. `source_cluster` stays as the legacy alias stage4 still reads
        # (stage4_merge.py:782), so this is additive and breaks no consumer.
        fb["cluster_id"] = cid
        fb["excerpt_sha16"] = _excerpt_sha16(evidence_passages)

        fb = stamp_record(fb, gen_model=GEN_MODEL)
        fb["pipeline_commit"] = pipeline_commit

        # Attach minhash sig for dedup (processed post-collection)
        # D2212: Thread-safe — MinHashLSH is NOT thread-safe (F-H11 fix)
        if minhash_ok:
            with dedup_lock:
                _, sig = is_near_duplicate(definition, lsh, minhash_cache)
                if sig:
                    fb["minhash_signature"] = sig

        return fb

    # ── Parallel extraction (D2148: ThreadPool, config-driven) ────────────────
    max_workers: int = S2_MAX_WORKERS
    print(f"⚡ Processing {len(target_clusters)} clusters with {max_workers} parallel workers...")

    import concurrent.futures
    with _thread_pool_nowait(max_workers) as executor:  # BUG-1469: shutdown(wait=False), never untimed join
        futures = {
            executor.submit(_process_cluster, c): i
            for i, c in enumerate(target_clusters)
        }
        completed: int = 0
        for future in concurrent.futures.as_completed(futures):
            idx: int = futures[future]
            cluster: dict = target_clusters[idx]
            cid: str = cluster.get("cluster_id", f"cluster_{idx}")
            if cid in processed_ids:
                completed += 1
                continue

            completed += 1
            try:
                fb_results = future.result()
            except CircuitOpenError:
                # D2211: Breaker open — cancel all futures, preserve checkpoint, abort
                print("\n❌ CIRCUIT BREAKER OPEN — aborting run")
                print(f"   Preserving {len(all_fbs)} FBs from {len(processed_ids)} clusters")
                for f in futures:
                    f.cancel()
                # Write checkpoint with current progress before aborting
                _write_checkpoint_jsonl(STAGE2_CHECKPOINT, all_fbs, force_shrink=True)
                raise  # Abort the run
            except Exception as e:
                failed_clusters += 1  # D2331: terminal worker failure
                print(f"  [{completed}/{len(target_clusters)}] ❌ {cid}: {e}")
                continue

            is_conv: bool = cluster.get("is_convergent", False)
            conv_tag: str = "🌐" if is_conv else "📖"

            # D2178: _process_cluster now always returns list[dict]
            # BUG-1354: a cluster whose model call failed carries NO judgement, so it is settled HERE —
            # before `gated_ids.discard` below, because a transport failure must not retire a previously
            # gated cluster from the --reprocess-gated pool (the empty-return branch this replaces sat in
            # this exact place for the same reason). The line now names the attempts spent, how many
            # DISTINCT reasons were seen and the last reason: `LLM failed` alone could never tell an
            # operator whether a re-run had any chance.
            llm_failure: dict | None = llm_failure_of(fb_results)
            if llm_failure is not None or not fb_results:
                failed_clusters += 1  # D2331: terminal LLM failure
                if llm_failure is not None:
                    detail: str = (
                        f"{llm_failure.get('_attempts_failed')}/{llm_failure.get('_attempts_total')} "
                        f"attempt(s), {llm_failure.get('_distinct_reasons')} distinct reason(s), "
                        f"last: {llm_failure.get('_last_error')}"
                    )
                else:
                    # Defensive net, never silent (C16): _process_cluster returns a truth-bearing row on
                    # every path, so reaching here means its non-empty contract was broken by an edit.
                    detail = "no row returned — _process_cluster broke its non-empty contract"
                print(f"  [{completed}/{len(target_clusters)}] ❌ {conv_tag} {cid}: LLM failed — {detail}")
                continue

            added_names: list[str] = []
            cluster_failed = False
            # D2421-fix: clear any stale gated entry at the start of this pass. If the
            # cluster is still summary-gated below, gated_ids.add(cid) re-adds it; if it
            # now yields a valid FB (or NULL/near-dup), it correctly leaves the reprocess
            # pool. Without this, successfully-reprocessed clusters are re-extracted on
            # every subsequent --reprocess-gated run (unbounded wasted LLM calls).
            gated_ids.discard(cid)
            for fb in fb_results:
                if fb.get("_failed"):
                    failed_clusters += 1
                    cluster_failed = True
                    print(f"  [{completed}/{len(target_clusters)}] {conv_tag} {cid}: schema FAILED")
                    continue

                if fb.get("_null"):
                    total_null += 1
                    shape: str = str(fb.get("_null_shape") or "bare")
                    null_shapes[shape] += 1
                    cue: str = str(fb.get("_null_cue") or "")
                    if cue:
                        total_null_cued += 1
                    # BUG-1343 prerequisite 1: PERSIST the three readings. Until now they existed only as
                    # counters in this loop, so the run that produced them was the only place they ever existed -
                    # a NULL could be COUNTED and never REPAIRED. Zero model calls: every field is already here.
                    # Stamped through the ONE stamping helper (R14), not by hand: schema_version, gen_model,
                    # pipeline_commit and the manifest hash are added there, so this row cannot drift from the
                    # rows every other stage writes.
                    with null_lock:
                        null_rows.append(stamp_record({
                            "cluster_id": cid,
                            "leg": "convergent" if is_conv else "singleton",
                            "shape": shape,
                            "cue": cue,
                            "model_reason": str(fb.get("_null_model_reason") or ""),
                            "gate_reason": str(fb.get("_gate_reason") or ""),
                            "source_books": list(cluster.get("source_books") or []),
                        }, gen_model=GEN_MODEL))
                    detail: str = f"{shape}" + (f", CONTAMINATION CUE: {cue}" if cue else "")
                    print(f"  [{completed}/{len(target_clusters)}] {conv_tag} {cid}: NULL/skip ({detail})")
                    continue

                if fb.get("_gate"):
                    total_gate_violations += 1
                    gated_ids.add(cid)  # D2421: persist gated IDs for --reprocess-gated
                    print(f"  [{completed}/{len(target_clusters)}] {conv_tag} {cid}: summary gated")
                    continue

                if fb.get("_requeue"):
                    # HELD before extraction, on either of two grounds: BUG-1471 (every evidence passage was
                    # furniture/residue) or D-3508 (the passage gate removed enough passages that fewer than
                    # config#stage2.passage_gate.min_admissible_passages survive). Neither is a failure and
                    # neither is a retry: the cluster re-enters ONLY via --reprocess-gated, after the source is
                    # repaired. `_requeue` is the established hold channel; `_requeue_reason` says which ground.
                    total_requeued += 1
                    gated_ids.add(cid)
                    print(f"  [{completed}/{len(target_clusters)}] {conv_tag} {cid}: re-queued — "
                          f"{fb.get('_requeue_reason', 'all evidence ineligible')}")
                    continue

                # MinHash near-dedup (post-collection) — D2152: fixed jaccard comparison
                # D2212: Thread-safe — minhash_cache shared with worker threads (F-H11 fix)
                definition: str = fb.get("definition", fb.get("name", ""))
                if minhash_ok and fb.get("minhash_signature"):
                    cur_mh = make_minhash(definition)
                    is_dup: bool = False
                    with dedup_lock:
                        for prev_fb in all_fbs:
                            prev_sig: str = prev_fb.get("minhash_signature", "")
                            if prev_sig and prev_sig in minhash_cache:
                                _, prev_mh = minhash_cache[prev_sig]
                                if cur_mh.jaccard(prev_mh) > S2_MINHASH_THRESHOLD:
                                    is_dup = True
                                    break
                    if is_dup:
                        total_skipped += 1
                        print(f"  [{completed}/{len(target_clusters)}] {conv_tag} {cid}: near-duplicate")
                        continue

                # BUG-1470 / D-3474 "one line per id": an exact fb_id twin (byte-identical name+definition)
                # is counted on the first row via `fb_id_recurrence` and never written a second time. The
                # MinHash check above catches near-duplicates; this catches the exact twin the MinHash pass
                # can miss when the signature is absent or the cache was not rebuilt (D2382).
                _fb_id: str = fb.get("fb_id", "")
                if _fb_id and _fb_id in seen_fb_ids:
                    _prev = all_fbs[seen_fb_ids[_fb_id]]
                    _prev["fb_id_recurrence"] = _prev.get("fb_id_recurrence", 1) + 1
                    total_exact_dup += 1
                    print(f"  [{completed}/{len(target_clusters)}] {conv_tag} {cid}: "
                          f"duplicate fb_id {_fb_id[:16]}… — counted, not re-written")
                    continue

                all_fbs.append(fb)
                if _fb_id:
                    seen_fb_ids[_fb_id] = len(all_fbs) - 1
                total_extracted += 1
                added_names.append(fb.get('name', '?')[:30])
            if not cluster_failed:
                processed_ids.add(cid)
            book_count: int = cluster.get("source_diversity",
                          len(cluster.get("source_ids", cluster.get("source_books", []))))
            if added_names:
                fb_names: str = ", ".join(added_names[:3])
                if len(added_names) > 3:
                    fb_names += f" +{len(added_names) - 3} more"
                print(f"  [{completed}/{len(target_clusters)}] {conv_tag} {cid} "
                      f"({cluster.get('size', 0)} segs, {book_count} books) → {fb_names}")

            # D2154: Incremental checkpoint every 5 clusters (inside for future loop). D2421: the gated ids are
            # persisted ALONGSIDE the segids, so a resume cannot re-run a gate verdict it already paid for.
            if completed % 5 == 0:
                _write_checkpoint_jsonl(STAGE2_CHECKPOINT, all_fbs, force_shrink=True)
                # D2383 (C16): a failed write only means those clusters are re-processed on resume (safe), but it
                # is LOUD — and each write is now READ BACK (see `_write_verified_json`).
                _write_verified_json(segids_file, list(processed_ids))
                _write_verified_json(gated_ids_file, list(gated_ids))

    # Write final checkpoint (BUG-106: self-verifying JSONL)
    # BUG-1452: force_shrink, exactly as the incremental beats already do. A legitimate shrink is NOT a
    # partial state: --reset-single-source DROPS the old single-source FBs by design and near-dup pruning
    # drops rows. Without this the shrink guard raised AT THE FINISH LINE of a 60-hour run — after every
    # cluster had been paid for — leaving the summary, the code fingerprint and the segids write unexecuted.
    _write_checkpoint_jsonl(STAGE2_CHECKPOINT, all_fbs, force_shrink=True)
    write_stage_code_fingerprint(STAGE2_CHECKPOINT, "stage2")  # BUG-614: bind checkpoint to producing code
    # D2421: final atomic write of gated IDs (the incremental write fires only every 5 clusters).
    # BUG-156: final segids write, for the same reason — the trailing <5 clusters were checkpointed but never
    # marked processed, so a resume would re-extract them and produce duplicate FBs (same fb_id).
    _write_verified_json(gated_ids_file, list(gated_ids))
    _write_verified_json(segids_file, list(processed_ids))

    # BUG-1343 prerequisite 1: THE NULL SIDECAR. Written LAST, so a run killed mid-way still leaves every NULL it
    # had resolved, and MERGED with what an earlier attempt of the same run_id left, so a resume ADDS rather than
    # replaces. Keyed on (cluster_id, leg): a re-processed cluster UPDATES its row instead of duplicating it.
    # C23 applies: this is a census decorating the run, so a failure here may not fail the run - but it may not
    # vanish either, so it is counted, printed, and named as LOST.
    null_ledger_rows = 0
    try:
        previous = load_jsonl(STAGE2_NULL_LEDGER) if STAGE2_NULL_LEDGER.exists() else []
        rows_out = stage2_schema.merge_null_rows(previous, null_rows)
        # R5 2026-11-14: the ONE unverified write in this stage. safe_write_jsonl proves the byte and record COUNT;
        # `_write_verified_jsonl` also PARSES the file back, and raises (caught below as C23) when the rows on disk
        # are not the rows offered.
        _write_verified_jsonl(STAGE2_NULL_LEDGER, rows_out, force_shrink=False)
        null_ledger_rows = len(rows_out)
    except Exception as _ledger_err:  # noqa: BLE001 - C16 says log AND surface; C23 says do not fail the run
        print(f"   ⚠️  NULL LEDGER NOT WRITTEN ({type(_ledger_err).__name__}: {_ledger_err}) - this run's NULL "
              f"census is LOST; the extraction itself is unaffected (C23)")
        null_ledger_rows = -1

    # Summary
    print(f"\n{'='*60}")
    print(f"✅ Convergent FBs:     {total_extracted}")
    print(f"🚪 Gate violations:    {total_gate_violations} (self-flagged as summary)")
    print(f"🧼 Evidence held:      {total_requeued} (pre-extraction hold — furniture/residue BUG-1471, "
          f"passage gate D-3508; re-enter only via --reprocess-gated)")
    print(f"⏭️  NULL routes:        {total_null} ({dict(sorted(null_shapes.items())) if null_shapes else 0})")
    print(f"🧪 NULL from cued passages: {total_null_cued} (passage carries instruction-shaped text — BUG-1343; a "
          f"CENSUS, nothing refused)")
    print("🧾 NULL sidecar:       " + (f"{null_ledger_rows} row(s) → {STAGE2_NULL_LEDGER}" if null_ledger_rows >= 0
          else "NOT WRITTEN — see the warning above (C23)"))
    print(f"🗑️  Near-duplicates:    {total_skipped}")
    print(f"♊ Exact fb_id twins:   {total_exact_dup} (counted on first row, not re-written — BUG-1470)")
    print(f"📦 Total FBs:          {len(all_fbs)}")
    print(f"🔧 extraction_type defaulted: {stage2_schema._EXTRACTION_TYPE_DEFAULTED_COUNT} (BUG-226)")
    print(passage_summary(prep_total))   # BUG-159/D-3381: what preparation dropped and stripped, never silent (C16)
    if all_fbs:
        # BUG-1454: S2 never sets `depth` — S4 assigns it during classification (and D-3462 keeps it advisory
        # there). This line used to print a 100%-'?' distribution of a field THIS stage does not produce, which
        # reads as a finding about the corpus when it is only the wrong question for this stage. It now prints
        # the distribution when any record carries one, and STATES THE OWNERSHIP when none can.
        _depths = Counter(str(fb.get("depth")) for fb in all_fbs if fb.get("depth"))
        if _depths:
            print(f"📊 Depths:             {dict(_depths)}")
        else:
            print("📊 Depths:             not assigned by S2 — S4 assigns depth during classification")
        routes = Counter(fb.get("route", "?") for fb in all_fbs)
        print(f"📊 Routes:             {dict(routes)}")
        _et_dist = Counter(fb.get("extraction_type", "") for fb in all_fbs)  # D2376
        _warn_extraction_type_dominance(_et_dist, total=len(all_fbs), where="convergent")
    print(f"📋 Checkpoint:         {STAGE2_CHECKPOINT}")

    # ── D2331: fail-closed cluster extraction ───────────────────────────────
    # call_llm() returns None on terminal LLM failure and the worker skips the
    # cluster — previously this wrote a "successful" checkpoint with missing FBs.
    # Now we count terminal failures and refuse to advance silently.
    total_attempted: int = len(target_clusters)
    print(f"❌ Failed clusters:     {failed_clusters}/{total_corpus_targets} "
          f"(this run attempted {total_attempted})")
    if total_corpus_targets > 0:
        failure_ratio: float = failed_clusters / total_corpus_targets
        if failure_ratio > S2_MAX_FAILED_RATIO:
            print(f"❌ Stage 2 FAILED: {failed_clusters}/{total_corpus_targets} clusters failed extraction "
                  f"({failure_ratio:.1%} > max_failed_ratio={S2_MAX_FAILED_RATIO}). "
                  f"Missing clusters = missing FBs — do NOT advance to S4.")
            sys.exit(1)
        if failed_clusters > 0:
            print(f"⚠️  Stage 2 CONDITIONAL_SUCCESS: {failed_clusters} cluster(s) failed within "
                  f"tolerance ({failure_ratio:.1%} ≤ {S2_MAX_FAILED_RATIO}).")
            if S2_ACCEPT_CONDITIONAL:
                # BUG-609: at temp=0.0 a schema-invalid result is DETERMINISTIC — re-running can never
                # clear it, so "re-run to retry" loops forever. When the operator accepts within-tolerance
                # failures, advance to S4 (drop the failed clusters; they are < max_failed_ratio by definition).
                print(f"   ✅ stage2.accept_conditional_within_tolerance=true — advancing to S4 "
                      f"({failed_clusters} cluster(s) dropped, all within {S2_MAX_FAILED_RATIO:.1%}).")
                sys.exit(0)
            print("   Re-run to retry failed clusters before advancing to S4.")
            sys.exit(2)  # non-zero → runner does NOT auto-advance to S4
def main() -> None:
    """CLI entry point."""
    parser: argparse.ArgumentParser = argparse.ArgumentParser(
        description="Stage 2: Convergent principle extraction from clusters"
    )
    parser.add_argument("--only-convergent", action="store_true",
                        help="Skip single-source clusters (extract only from ≥2 book clusters)")
    parser.add_argument("--only-single-source", action="store_true",
                        help="P2-1/BUG-152: extract ONLY single-source clusters (skip convergent)")
    parser.add_argument("--reset-single-source", action="store_true",
                        help="P2-1/BUG-152: on resume, drop old single-source FBs + re-extract them (use with --only-single-source)")
    parser.add_argument("--process-singletons", action="store_true",
                        help="Extract principles from singleton (unclustered) segments (D2149)")
    parser.add_argument("--only-singletons", action="store_true",
                        help="D2453: run ONLY the singleton pass (skip run_stage2 single-source/convergent)")
    parser.add_argument("--provider", choices=["omlx", "mlx"], default="omlx",
                        help="LLM provider (default: omlx)")
    parser.add_argument("--no-gate", action="store_true",
                        help="Disable gate enforcement (debug only)")
    parser.add_argument("--hybrid", action="store_true",
                        help="D2276: Enable DSPy-inspired hybrid gate — pre-filter clusters before extraction")
    parser.add_argument("--delta-from", default=None, metavar="RUN_ID", help="BUG-1730: skip what RUN_ID already did")
    parser.add_argument("--limit", type=int, default=None,
                        help="probe slice (D-3461 pass^k) — extract only the first N target clusters into an "
                             "EMPTY checkpoint (requires a probe MAXWELL_RUN_ID; refused otherwise)")
    parser.add_argument("--reprocess-gated", action="store_true",
                        help="D2421: Re-process clusters that were summary-gated (is_summary=true) on resume")
    args: argparse.Namespace = parser.parse_args()

    if args.only_singletons:
        # D2453: singleton-only mode — skip run_stage2 (single-source/convergent is
        # already extracted + post-hoc filtered; re-running it here would waste time
        # or risk touching the finalized 8,410-record checkpoint).
        print("\n🧩 ===== PROCESSING SINGLETONS ONLY (D2453) =====\n")
        singleton_fbs, sn_extracted, sn_null = process_singletons(
            provider=args.provider,
            gate_enabled=not args.no_gate,
        )
        print(f"\n🧩 Singleton pass: {sn_extracted} FBs, {sn_null} NULLs")
        return

    run_stage2(
        provider=args.provider,
        only_convergent=args.only_convergent,
        delta_from=args.delta_from,
        only_single_source=args.only_single_source,
        reset_single_source=args.reset_single_source,
        gate_enabled=not args.no_gate,
        hybrid_gate=args.hybrid,
        reprocess_gated=args.reprocess_gated,
        limit=args.limit,
    )

    if args.process_singletons:
        print("\n🧩 ===== PROCESSING SINGLETONS (D2149) =====\n")
        singleton_fbs, sn_extracted, sn_null = process_singletons(
            provider=args.provider,
            gate_enabled=not args.no_gate,
        )
        print(f"\n🧩 Singleton pass: {sn_extracted} FBs, {sn_null} NULLs")

# --- moved to stage2_schema (BUG-1344/T-221): re-exported so the surface is unchanged ---
# --- moved to stage2_dedup (BUG-1344/T-221): re-exported so the surface is unchanged ---
from pipeline.stage2_dedup import (  # re-exported: named in __all__ below
    SPLIT_KMEANS_RANDOM_STATE,
    SPLIT_PROBE_ENABLED,
    SPLIT_PROBE_MAX_COHESION,
    SPLIT_PROBE_MIN_SIZE,
    _get_st_model,
    _load_probe_cache,
    _st_encode_lock,
    _st_model_cache,
    _st_model_lock,
    _write_probe_cache,
    init_minhash_lsh,
    is_near_duplicate,
    make_minhash,
    split_cluster_by_kmeans,
    split_probe_available,
)

# --- moved to stage2_engine (BUG-1344/T-221): re-exported so the surface is unchanged ---
from pipeline.stage2_engine import (  # re-exported: named in __all__ below
    _write_checkpoint_jsonl,
    call_llm,
    enforce_gate,
    load_clusters,
    load_segments,
)

# --- moved to stage2_prompts (BUG-1344/T-221): re-exported so the surface is unchanged ---
from pipeline.stage2_prompts import (  # re-exported: named in __all__ below
    _CONTENT_TYPE_RULES_TEXT,
    PRINCIPLE_DISCOVERY_PROMPT,
    PRINCIPLE_DISCOVERY_SYSTEM,
    SINGLE_SOURCE_SYSTEM,
    SINGLETON_BATCH_SYSTEM,
    SINGLETON_SYSTEM,
    SYSTEM_PROMPT,
    MeasuredPrompt,
    _accumulate_facts,
    _golden_depth,
    _golden_primary_type,
    _prepare_passages,
    _stratified_positive_sample,
    build_convergent_prompt,
    build_single_source_prompt,
    PassageGateHold,
    format_golden_fewshot,
    format_golden_fewshot_single_source,
    load_golden_parity,
    load_golden_single_source,
    passage_budgets,
    passage_summary,
)
from pipeline.stage2_schema import (  # re-exported: named in __all__ below
    _CODE_MARKERS,
    _FB_REQUIRED_FIELDS,
    _S2_BODY_SCHEMA,
    _VALID_CONTENT_TYPES,
    _VALID_EXTRACTION_TYPES,
    _VALID_ROUTES,
    MAX_CLUSTER_SAMPLES,
    MIN_CONVERGENT_BOOKS,
    S2_ARRAY_BODY_FIELDS,
    S2_BOOL_BODY_FIELDS,
    _blank_elaboration_for_non_principle,
    _build_body_schema_text,
    _capture_type_specific_fields,
    _code_hint,
    _code_role_guard,
    _enrich_provenance,
    _has_step_language,
    _load_code_markers,
    _narrative_role_guard,
    _normalize_role_fields,
    _sanitize_books,
    _warn_extraction_type_dominance,
    contamination_cue,
    detect_code_in_text,
    null_shape,
    validate_fb_output,
)

# --- moved to stage2_singletons (BUG-1344/T-221): re-exported so the surface is unchanged ---
from pipeline.stage2_singletons import (  # re-exported: named in __all__ below
    _map_batch_results,
    _singleton_result_to_fb,
    process_singletons,
)

#: THE MODULE SURFACE, measured from the pre-split file and DECLARED rather than left to
#: ruff's pruning: an import this file no longer USES is still an import its callers may make.
__all__ = [
    "CHECKPOINT_DIR",
    "CONTENT_TO_EXTRACTION_TYPE",
    "CONTENT_TYPES",
    "Counter",
    "EXTRACTION_TYPES",
    "GEN_MODEL",
    "MAX_CLUSTER_SAMPLES",
    "MIN_CONVERGENT_BOOKS",
    "MeasuredPrompt",
    "PRINCIPLE_DISCOVERY_PROMPT",
    "PRINCIPLE_DISCOVERY_SYSTEM",
    "Path",
    "S15_MIN_SOURCE_DIVERSITY",
    "S2_ACCEPT_CONDITIONAL",
    "S2_ARRAY_BODY_FIELDS",
    "S2_BODY_FIELDS",
    "S2_BOOL_BODY_FIELDS",
    "S2_EXTRACTION_TYPE_DOMINANCE_WARN_RATIO",
    "S2_GATE_ENABLED",
    "S2_GATE_STRICT",
    "S2_GEN_MAX_TOKENS",
    "S2_GEN_MAX_TOKENS_RETRY",
    "S2_GOLDEN_INJECT",
    "S2_GOLDEN_MAX",
    "S2_GOLDEN_NEGATIVE",
    "S2_GOLDEN_PATH",
    "S2_GOLDEN_POSITIVE",
    "S2_GOLDEN_SEED",
    "S2_GOLDEN_SINGLE_SOURCE_INJECT",
    "S2_GOLDEN_SINGLE_SOURCE_MAX",
    "S2_GOLDEN_SINGLE_SOURCE_NEGATIVE",
    "S2_GOLDEN_SINGLE_SOURCE_PATH",
    "S2_HIGH_COHESION_THRESHOLD",
    "S2_MAX_CLUSTER_SAMPLES",
    "S2_MAX_FAILED_RATIO",
    "S2_MAX_PROBE_PER_BOOK",
    "S2_MAX_PROBE_SAMPLES",
    "S2_MAX_WORKERS",
    "S2_MED_COHESION_THRESHOLD",
    "S2_MINHASH_NUM_PERM",
    "S2_MINHASH_THRESHOLD",
    "S2_OMLX_RETRY",
    "S2_ROUTE_VALUES",
    "S2_SINGLETON_BATCH_MAX_TOKENS_PER_ITEM",
    "S2_SINGLETON_BATCH_SIZE",
    "S2_SPLIT_KMEANS_RANDOM_STATE",
    "S2_SPLIT_PROBE_ENABLED",
    "S2_SPLIT_PROBE_MAX_COHESION",
    "S2_SPLIT_PROBE_MIN_SIZE",
    "SINGLETON_BATCH_SYSTEM",
    "SINGLETON_SYSTEM",
    "SINGLE_SOURCE_SYSTEM",
    "SPLIT_KMEANS_RANDOM_STATE",
    "SPLIT_PROBE_ENABLED",
    "SPLIT_PROBE_MAX_COHESION",
    "SPLIT_PROBE_MIN_SIZE",
    "STAGE1_5_CHECKPOINT",
    "STAGE1_CHECKPOINT",
    "STAGE2_CHECKPOINT",
    "STAGE2_PROBE_CACHE",
    "SYSTEM_PROMPT",
    "_CODE_MARKERS",
    "_CONTENT_TYPE_RULES_TEXT",
    "_FB_REQUIRED_FIELDS",
    "_S2_BODY_SCHEMA",
    "_VALID_CONTENT_TYPES",
    "_VALID_EXTRACTION_TYPES",
    "_VALID_ROUTES",
    "_blank_elaboration_for_non_principle",
    "_build_body_schema_text",
    "_capture_type_specific_fields",
    "_code_hint",
    "_code_role_guard",
    "_enrich_provenance",
    "_get_st_model",
    "_golden_depth",
    "_golden_primary_type",
    "_has_step_language",
    "_load_code_markers",
    "_load_probe_cache",
    "_map_batch_results",
    "_narrative_role_guard",
    "_normalize_role_fields",
    "_sanitize_books",
    "_singleton_result_to_fb",
    "_st_encode_lock",
    "_st_model_cache",
    "_st_model_lock",
    "_stratified_positive_sample",
    "_validate_mode_flags",
    "_warn_extraction_type_dominance",
    "_write_checkpoint_jsonl",
    "_write_probe_cache",
    "argparse",
    "ast",
    "build_convergent_prompt",
    "build_single_source_prompt",
    "call_llm",
    "check_stage_code_fingerprint",
    "detect_code_in_text",
    "discover_principles",
    "enforce_gate",
    "format_golden_fewshot",
    "format_golden_fewshot_single_source",
    "get_pipeline_commit",
    "init_minhash_lsh",
    "is_near_duplicate",
    "json",
    "load_clusters",
    "load_golden_parity",
    "load_golden_single_source",
    "load_jsonl",
    "load_segments",
    "main",
    "make_hash_id",
    "make_minhash",
    "os",
    "passage_budgets",
    "passage_summary",
    "process_singletons",
    "random",
    "run_stage2",
    "safe_write",
    "split_cluster_by_kmeans",
    "split_probe_available",
    "stamp_record",
    "sys",
    "threading",
    "time",
    "contamination_cue",
    "null_shape",
    "validate_fb_output",
    "write_stage_code_fingerprint",
]

# BUG-1443: THE ENTRY POINT MUST BE LAST. The T-221 split (BUG-1344/D-3381) appended its re-export
# imports to the BOTTOM of this file — they cannot move up without re-creating an import cycle — while
# `if __name__ == "__main__": main()` stayed at its old line, ABOVE them. Run as a script, the module
# executes `main()` before those imports have bound, so `python3 pipeline/stage2_extract.py` died on
# `NameError: name 'load_clusters' is not defined` at the first line of run_stage2 and never extracted
# anything. `import pipeline.stage2_extract` was unaffected (module-level imports have all run by the
# time a caller calls in), which is why every import-based test passed while the CLI was dead.
if __name__ == "__main__":
    main()
