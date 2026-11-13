#!/usr/bin/env python3
"""scripts/check_run_pointer.py — the run-identity pointer has a READER (BUG-1445/BUG-1447).

THE HOLE THIS CLOSES, MEASURED. `config/pipeline_config.yaml#run.default_id` names the run every stage and
every tool uses when `MAXWELL_RUN_ID` is not set. Nothing in the repository compared it to the corpus. On
2026-11-13 it named `rechunk-v4-20260929` (295,079 segments, 12,514 S1.5 clusters, S2 checkpoint last written
2026-10-02) while the generation was `corpus-pass-20261112` (442,840 segments, 17,905 extraction targets) —
so `python3 pipeline/stage2_extract.py`, the documented command, would have spent ~124 h resuming an October
checkpoint and reported success. A pointer with no reader is BUG-1185's shape at the level of the pipeline.

IT CHECKS TWO POINTERS, NOT ONE. `run.default_id` decides what stages WRITE; `store_bridge.canonical_run`
(config/anchor_family.yaml, D-2881) decides what the serving layer READS. A flip that moves one and not the
other produces two live corpora, one of them answering questions — so divergence of either is a failure.

WHAT "NEWEST COMPLETE" MEANS HERE, DECLARED RATHER THAN ASSUMED. `stage1_5_embed_cluster.py` writes its
`checkpoint.jsonl` once, after clustering finishes (no incremental resume), so a run directory that HOLDS a
`checkpoint.jsonl` is a run that completed clustering. Non-generation ids (probe*/e2e/t11/diagnostic/canary/
idem*/doortest/retention/final_diag/corpus-eq/corpus-test) are excluded by name: they are experiments, and a
marker generator that pokes a probe id must not make the pointer look correct.

Exit: 0 both pointers name the newest complete run | 1 divergence (or no candidate at all, which is also a
fact the repository should say out loud) | 2 the pointer files themselves cannot be read.

    python3 scripts/check_run_pointer.py            # human-readable verdict
    python3 scripts/check_run_pointer.py --json     # the same, as a receipt
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

CONFIG = ROOT / "config" / "pipeline_config.yaml"
ANCHOR = ROOT / "config" / "anchor_family.yaml"

# Not generations: experiments whose checkpoint must never be allowed to define "newest".
EXPERIMENT_PREFIXES: tuple[str, ...] = (
    "probe", "e2e", "t11", "diagnostic", "canary", "idem_", "doortest", "retention", "final_diag",
    "corpus-eq", "corpus-test", "bug198", "domain_", "ab_", "smoke",
)


def _load_yaml(path: Path) -> dict:
    import yaml  # noqa: PLC0415

    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def _s15_dir() -> Path:
    """The S1.5 stage directory, resolved from the ONE config that declares it (C12)."""
    cfg = _load_yaml(CONFIG)
    raw = (cfg.get("paths") or {}).get("s1_5_embed_cluster") or "knowledge pipeline/stage1_5_embed_cluster"
    p = Path(raw)
    return p if p.is_absolute() else ROOT / p


def candidates(base: Path) -> list[dict]:
    """Every non-experiment run directory holding a checkpoint.jsonl, with its cluster count and mtime."""
    out: list[dict] = []
    if not base.is_dir():
        return out
    for d in sorted(base.iterdir()):
        if not d.is_dir() or d.name.startswith("."):
            continue
        if any(d.name.startswith(pfx) for pfx in EXPERIMENT_PREFIXES):
            continue
        ck = d / "checkpoint.jsonl"
        if not ck.is_file() or ck.stat().st_size == 0:
            continue
        n = 0
        try:
            with open(ck, encoding="utf-8") as f:
                for line in f:
                    if line.strip():
                        n += 1
        except OSError:
            continue
        out.append({"run_id": d.name, "clusters": n, "mtime": ck.stat().st_mtime,
                    "checkpoint": str(ck)})
    return out


def verdict() -> tuple[int, dict]:
    """Resolve both pointers against the newest complete run. Pure reading: writes nothing."""
    try:
        cfg = _load_yaml(CONFIG)
        anchor = _load_yaml(ANCHOR)
    except Exception as e:  # noqa: BLE001 - the caller needs the reason, not a traceback
        return 2, {"error": f"{type(e).__name__}: {e}"}

    stage_pointer = str((cfg.get("run") or {}).get("default_id") or "")
    serving_pointer = str(((anchor.get("store_bridge") or {}).get("canonical_run")) or "")
    cands = candidates(_s15_dir())
    newest = max(cands, key=lambda c: c["mtime"]) if cands else None
    result: dict = {
        "run_default_id": stage_pointer,
        "store_bridge_canonical_run": serving_pointer,
        "newest_complete_s15": newest,
        "candidates": [{k: c[k] for k in ("run_id", "clusters")} for c in cands],
        "problems": [],
    }
    if newest is None:
        result["problems"].append("no non-experiment S1.5 run with a checkpoint was found - "
                                  "the repository cannot say which corpus is current")
        return 1, result
    if stage_pointer != newest["run_id"]:
        result["problems"].append(
            f"run.default_id={stage_pointer!r} is NOT the newest complete run {newest['run_id']!r}: every "
            f"stage or tool run without MAXWELL_RUN_ID acts on the SUPERSEDED corpus")
    if serving_pointer != newest["run_id"]:
        result["problems"].append(
            f"store_bridge.canonical_run={serving_pointer!r} is NOT the newest complete run "
            f"{newest['run_id']!r}: the serving layer answers from a corpus the stages no longer write")
    return (0 if not result["problems"] else 1), result


def main() -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--json", action="store_true", help="print the verdict as JSON")
    args = ap.parse_args()

    rc, result = verdict()
    if args.json:
        print(json.dumps(result, indent=2))
        return rc

    if "error" in result:
        print(f"❌ check-run-pointer: {result['error']}", file=sys.stderr)
        return rc
    newest = result["newest_complete_s15"]
    print(f"run.default_id              = {result['run_default_id'] or '<absent>'}")
    print(f"store_bridge.canonical_run  = {result['store_bridge_canonical_run'] or '<absent>'}")
    print(f"newest complete S1.5 run    = {newest['run_id']} ({newest['clusters']} clusters)")
    if rc == 0:
        print("✅ check-run-pointer: both pointers name the newest complete run")
        return 0
    for p in result["problems"]:
        print(f"⚠️  {p}")
    print("check-run-pointer: DIVERGENT (BUG-1445/BUG-1447) - a pointer flip is one act over FOUR sites; "
          "until it lands, pass MAXWELL_RUN_ID explicitly")
    return 1


if __name__ == "__main__":
    sys.exit(main())
