#!/usr/bin/env python3
"""adopt_artifact.py — start a run id MID-pipeline by ADOPTING a predecessor's checkpoint (T-380).

WHY THIS EXISTS. Every stage's artifact lives at `{stage_dir}/{run_id}/checkpoint.jsonl`, and the run id is
a process-global (D-2881). So the only way to start Stage 1 under a NEW run id was to copy an earlier run's
Stage-0 checkpoint into the new run's directory — a convention nothing declared, nothing checked and nothing
recorded. Measured 2026-11-12 (T-380 step 0): `MAXWELL_RUN_ID=<new> python3 pipeline/stage1_chunk.py` exits
`❌ Stage 0 checkpoint not found. Run stage0_convert.py first.` — an accusation against the operator, when in
truth Stage 0 ran under a different id. The two informal alternatives were both bad: re-run Stage 0 over the
whole corpus (hours, and two S0 writers clobber each other's checkpoint), or run in place under the live run
id, which OVERWRITES the very artifact the served pipeline is keyed to.

WHAT IT DOES, AND WHAT IT REFUSES.
  * copies ONE stage's checkpoint from a named run id into the current run id, crash-safely;
  * refuses when the two run ids are the same (nothing to adopt);
  * refuses when the source is absent or empty (an adoption of nothing is not an adoption);
  * refuses when the destination already holds DIFFERENT bytes (a produced artifact is never overwritten);
  * is idempotent when the destination already holds the SAME bytes;
  * copies the producing-code fingerprint sidecar with it, because those bytes were produced by THAT code;
  * writes `adopted_from.json` beside the copy: source path, both run ids, size, sha256 of checkpoint and
    sidecar, and the adopting pipeline commit — so a run id that started mid-pipeline can never pretend it
    ran Stage 0 itself.

Usage:
    MAXWELL_RUN_ID=corpus-pass-20261112 python3 pipeline/adopt_artifact.py \\
        --from-run rechunk-v4-20260929 --stage stage0_convert
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pipeline.io_guard import safe_write
from pipeline.pipeline_paths import get_run_id, stage_checkpoint_path
from pipeline.stamp import get_pipeline_commit, stage_code_fingerprint_path


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def adopt(source: Path, destination: Path, *, from_run: str, stage_key: str) -> dict:
    """Copy one checkpoint (and its fingerprint sidecar) from `source` to `destination`.

    Returns a receipt dict. Raises RuntimeError on every refusal - an adoption that cannot be proven is
    not performed at all (C16: the exception is the refusal, never a silent half-copy).
    """
    if not source.exists():
        raise RuntimeError(f"REFUSED: no checkpoint at {source} - run {from_run!r} has no {stage_key} output")
    data = source.read_bytes()
    if not data.strip():
        raise RuntimeError(f"REFUSED: {source} is empty - adopting nothing is not an adoption")
    digest = _sha256(data)

    if destination.exists():
        existing = destination.read_bytes()
        if _sha256(existing) != digest:
            raise RuntimeError(
                f"REFUSED: {destination} already holds DIFFERENT bytes ({_sha256(existing)[:16]} vs "
                f"{digest[:16]}) - a produced artifact is never overwritten; adopt into a fresh run id"
            )
        adopted = False
    else:
        destination.parent.mkdir(parents=True, exist_ok=True)
        safe_write(destination, data.decode("utf-8"))
        if _sha256(destination.read_bytes()) != digest:
            raise RuntimeError(f"FAIL-CLOSED: {destination} does not round-trip to the source digest (C6)")
        adopted = True

    sidecar_source = stage_code_fingerprint_path(source)
    sidecar_destination = stage_code_fingerprint_path(destination)
    sidecar_sha = None
    if sidecar_source.exists():
        sidecar_bytes = sidecar_source.read_bytes()
        sidecar_sha = _sha256(sidecar_bytes)
        if not sidecar_destination.exists():
            safe_write(sidecar_destination, sidecar_bytes.decode("utf-8"))

    receipt = {
        "stage_key": stage_key,
        "from_run": from_run,
        "to_run": get_run_id(),
        "source": str(source),
        "destination": str(destination),
        "bytes": len(data),
        "sha256": digest,
        "fingerprint_sidecar_sha256": sidecar_sha,
        "adopted_now": adopted,
        "adopting_pipeline_commit": get_pipeline_commit(),
    }
    safe_write(destination.parent / "adopted_from.json", json.dumps(receipt, indent=2, sort_keys=True) + "\n")
    return receipt


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Adopt a predecessor stage's checkpoint into the CURRENT run id")
    parser.add_argument("--from-run", required=True, help="the run id whose artifact is adopted")
    parser.add_argument("--stage", required=True, help="stage key as declared in config#stages, e.g. stage0_convert")
    args = parser.parse_args(argv)

    current = get_run_id()
    if args.from_run == current:
        print(f"REFUSED: --from-run {args.from_run!r} IS the current run id - there is nothing to adopt")
        return 2

    source = stage_checkpoint_path(args.stage, args.from_run)
    destination = stage_checkpoint_path(args.stage, current)
    try:
        receipt = adopt(source, destination, from_run=args.from_run, stage_key=args.stage)
    except RuntimeError as exc:
        print(f"{exc}")
        return 2

    verb = "adopted" if receipt["adopted_now"] else "already present, identical"
    print(f"ok {verb}: {args.stage} {args.from_run} -> {current}")
    print(f"   source      {receipt['source']} ({receipt['bytes']:,} bytes, sha256 {receipt['sha256'][:16]})")
    print(f"   destination {receipt['destination']}")
    print(f"   receipt     {destination.parent / 'adopted_from.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
