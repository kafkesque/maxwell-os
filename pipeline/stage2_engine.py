#!/usr/bin/env python3
"""stage2_engine.py - The boundary with the outside world: read inputs, write checkpoints, call the generator.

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
from collections.abc import Callable
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pipeline.io_guard import load_jsonl, safe_write
from pipeline.pipeline_paths import (
    CHECKPOINT_DIR,
    S2_GEN_MAX_TOKENS,  # D2381: S2 output budget (was hardcoded 2048)
    S2_GEN_MAX_TOKENS_RETRY,  # D2381: JSON-failure fallback budget
    STAGE1_5_CHECKPOINT,
    STAGE1_CHECKPOINT,
)


def _write_checkpoint_jsonl(path, records: list[dict], *, force_shrink: bool = False) -> None:
    """Write a compact JSONL checkpoint and self-verify (BUG-106).

    The S2 checkpoint MUST be one-JSON-object-per-line. A pretty-printed /
    multi-line fragment silently corrupts resume (load_jsonl fail-closed raises
    at resume time, discarding hours of prior work). Self-verify immediately
    after write so corruption is loud at write time, not resume time.
    """
    content = "\n".join(json.dumps(r, ensure_ascii=False) for r in records) + "\n"
    safe_write(path, content, force_shrink=force_shrink)
    load_jsonl(path, context="S2 checkpoint self-check")  # raises if corrupt

def enforce_gate(extractions: list[dict], strict: bool = True) -> tuple[list[dict], int]:
    """Post-extraction gate enforcement. Forces [] on gate=NO with content."""
    cleaned: list[dict] = []
    violations: int = 0
    for item in extractions:
        if not isinstance(item, dict):
            continue
        gate: str = item.get("gate", "").strip().upper() if "gate" in item else ""
        route: str = item.get("route", "").strip().upper()
        if gate == "NO" or route == "NULL":
            has_content: bool = bool(item.get("text") or item.get("definition") or item.get("name"))
            if has_content:
                violations += 1
            cleaned.append({"route": "NULL"})
        else:
            cleaned.append(item)
    return cleaned, violations

def load_clusters() -> list[dict]:
    """Load clusters from Stage 1.5 checkpoint, REFUSING an artifact that does not satisfy the seam contract.

    WHY THE CHECK IS HERE AND NOT IN THE STAGE (D-3640 clause 7, BUG-1733). MEASURED 2026-11-24: a measurement
    instrument emitted a file shaped like an S1.5 checkpoint with 6 of the stage's 17 keys and an INT `cluster_id`.
    Every consumer that parsed it would have stamped empty provenance and disabled two lanes while reporting success,
    and no check INSIDE the consumer could see it — the fact had already been dropped by the producer. The seam is the
    only place the question "does this artifact carry what I am about to read?" can be asked.
    """
    if not STAGE1_5_CHECKPOINT.exists():
        # Fallback: try old Stage 3 clusters
        old_path = CHECKPOINT_DIR / "stage3_cluster.jsonl"
        if old_path.exists():
            raise SystemExit(
                f"❌ Stage 1.5 checkpoint is absent and only the LEGACY Stage 3 file exists ({old_path}). Stage 3 was "
                f"removed (D2120/D2198) and its records do not carry the seam contract (source_ids, cohesion, "
                f"schema_version, ...), so extracting from them would stamp empty provenance on every record. "
                f"Re-run stage1_5_embed_cluster.py instead.")
        raise SystemExit("❌ No clusters found. Run stage1_5_embed_cluster.py first.")
    checkpoint = STAGE1_5_CHECKPOINT

    clusters: list[dict] = []
    with open(checkpoint, encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if line:
                clusters.append(json.loads(line))
    from pipeline.stage_input_contract import (  # noqa: PLC0415 - lazy: avoids a cycle
        ContractRefused,
        check_records,
    )
    try:
        check_records(clusters, "stage1_5_to_stage2")
    except ContractRefused as exc:
        raise SystemExit(f"❌ {checkpoint}\n{exc}") from exc
    return clusters

def load_segments() -> dict[str, dict]:
    """Load segments from Stage 1, indexed by segment_id."""
    if not STAGE1_CHECKPOINT.exists():
        print("❌ Stage 1 checkpoint not found. Run stage1_chunk.py first.")
        sys.exit(1)

    segments: dict[str, dict] = {}
    with open(STAGE1_CHECKPOINT, encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            seg: dict = json.loads(line)
            seg_id: str = seg.get("segment_id", "")
            if seg_id:
                segments[seg_id] = seg
    return segments

def call_llm(prompt: str, system: str, model: str, provider: str = "omlx",
             few_shot: str | None = None,
             on_error: Callable[[BaseException], None] | None = None) -> dict | None:
    """Call LLM for convergent extraction. Returns parsed JSON dict or None.

    Args:
        prompt: The cluster-specific extraction prompt.
        system: The system prompt with schema instructions.
        model: Model name to use.
        provider: 'omlx' or 'mlx'.
        few_shot: Optional formatted few-shot examples to inject into system prompt.
        on_error: BUG-1354 — the sink this call hands a caught exception to BEFORE returning None.
            `None` (the default) keeps every existing caller's contract byte-for-byte. A caller that
            must NAME the failure declares the interest here, because a printed reason is not a
            carried reason: the stage2 retry loop could only ever see the `None`, so its terminal line
            read "LLM failed" whatever had actually happened.
    """
    # Inject golden few-shot examples into system prompt
    if few_shot:
        system = system + "\n\n" + few_shot

    max_tokens: int = S2_GEN_MAX_TOKENS  # D2381: config-driven (was hardcoded 2048)

    if provider == "mlx":
        try:
            from pipeline.providers.mlx_provider import get_mlx_provider
            prov = get_mlx_provider(role="generator")
            result = prov.generate_json(prompt=prompt, system=system, max_tokens=max_tokens)
            return json.loads(result.text)
        except Exception as e:
            print(f"      ⚠️  MLX error: {e}, falling back to OMLX")
            # Fall through to OMLX

    # OMLX path
    try:
        from pipeline.omlx_call import CircuitOpenError, DecodePolicyError, call_omlx_json
        result = call_omlx_json(prompt=prompt, model=model, system=system, max_tokens=max_tokens)
        # D2381: parse_json_robust() returns [] on JSON failure — call_omlx_json does
        # NOT raise for this case (its ValueError branch is unreachable: isinstance([],
        # list) is True). Detect the empty list and retry ONCE with a higher budget
        # (truncation at max_tokens → invalid JSON) so persistent clusters recover.
        if isinstance(result, list) and not result and max_tokens < S2_GEN_MAX_TOKENS_RETRY:
            print(f"      🔁 Empty JSON result — retrying max_tokens={S2_GEN_MAX_TOKENS_RETRY}")
            result = call_omlx_json(prompt=prompt, model=model, system=system, max_tokens=S2_GEN_MAX_TOKENS_RETRY)
        return result
    except CircuitOpenError:
        # D2211: Circuit breaker open — abort, don't return None
        raise
    except DecodePolicyError:
        # BUG-1448/D-3465: the engine's decode settings are not the declared ones. TERMINAL, not retryable:
        # the condition is a configuration fact, so the retry loop below would spend the whole run learning
        # the same thing. Re-raised so the process dies with the reason instead of reporting an LLM failure.
        raise
    except Exception as e:
        # BUG-1354: the reason is HANDED to the caller's sink as well as printed. Printing alone left
        # the retry loop above with nothing but a `None`, so three attempts spent on a cold-reload
        # failure and three attempts spent on a malformed prompt read identically at the terminal line.
        # The MLX fallback's own exception above is deliberately NOT reported: a fallback that then
        # succeeds is not a failed attempt, and reporting it would double-count the attempt.
        if on_error is not None:
            on_error(e)
        print(f"      ❌ LLM error: {e}")
        return None
