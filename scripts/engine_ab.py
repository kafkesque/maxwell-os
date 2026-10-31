#!/usr/bin/env python3
"""engine_ab.py — THE ENGINE A/B HARNESS (T-317, R-22/R-30, D-3277).

WHY THIS EXISTS. The serving layer is the last speed lever that costs NOTHING in quality: the same weights, the
same prompt, another runtime. Priced 2026-10-31 against the market (governance/LOCAL_BRAIN_CAPABILITY_LADDER §8.5),
the claim was ~1.7x attributable to the serving layer - CLAIMED, and uncontrolled on four axes (machine, prompt,
tokenizer, artifact). On THIS machine a vendor figure is a HYPOTHESIS until a device-matched receipt exists
(D-3161), so the only thing that settles it is one artifact measured on both runtimes, under one fixture, at two
context sizes, with the runtime stamped on every row.

WHAT IT MEASURES, AND WHY IT IS TWO NUMBERS PER ARM. Two engines do not publish the same quantity: oMLX
publishes prefill and decode RATES itself, while a different engine may publish only TIMING and force the rate to
be derived. Comparing a published rate against a derived one compares DEFINITIONS and calls it a speedup. So every
row carries both:
  - the engine's OWN counters (`counters`, provenance named), and
  - `counters_common`: prefill = prompt_tokens / engine TTFT, decode = (completion-1) / (client wall - TTFT),
    computed identically on BOTH arms from quantities both engines publish.
A verdict quotes `counters_common`. The native numbers travel beside it so a reader can see them agree or not.

WHAT IT REFUSES (D-3273 clause 2 — refuse rather than infer):
  - an arm that is not a DECLARED profile in config/engine.yaml (an ad-hoc endpoint could not stamp its rows);
  - an arm that does not answer a preflight (a FATAL naming the declared start form, never a blank reading);
  - a row with no engine identity, no sample (generated < the declared floor), or a cached prompt (BUG-1044);
  - and it never writes into governance/calibration_receipts.jsonl: that journal's contract is a 2048-token
    reading, and pooling an 8k/26k row there would re-create the mixed-population defect BUG-1123 records.

Usage:
    python3 scripts/engine_ab.py --arms omlx rapid_mlx          # the full declared matrix
    python3 scripts/engine_ab.py --arms rapid_mlx --sizes 8k    # one arm, one size
    python3 scripts/engine_ab.py --selftest                     # offline known-answer controls
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

from lib.calib_reading import _append_jsonl  # noqa: E402
from measure_prefill import (  # noqa: E402  (C21: ONE instrument, composed, never re-implemented)
    ProbeFault,
    auth_header,
    engine_profile,
    engine_version,
)

ENGINE_CFG = ROOT / "config" / "engine.yaml"
HW_CFG = ROOT / "config" / "hardware_profile.yaml"
INSTRUMENT = ROOT / "scripts" / "measure_prefill.py"


def _yaml(path: Path) -> dict[str, Any]:
    import yaml  # noqa: PLC0415

    if not path.is_file():
        raise ProbeFault(f"FATAL: {path} is absent — it is the one home of these facts (C12)")
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def ab_config() -> dict[str, Any]:
    """The A/B contract: artifact, arms, sizes, receipt path (config/engine.yaml#ab)."""
    ab = _yaml(ENGINE_CFG).get("ab") or {}
    missing = [k for k in ("model", "arms", "sizes", "receipts", "max_tokens") if k not in ab]
    if missing:
        raise ProbeFault(f"FATAL: config/engine.yaml#ab is missing {missing} — an undeclared A/B would measure "
                         "something nobody can name afterwards (C12)")
    return ab


def preflight(profile: dict[str, Any]) -> str:
    """Prove the arm ANSWERS before measuring it, and say how to start it if it does not."""
    url = f"http://{profile['host']}:{profile['port']}/v1/models"
    try:
        request = urllib.request.Request(url, headers=auth_header(profile))
        with urllib.request.urlopen(request, timeout=10) as response:  # noqa: S310 - declared home
            doc = json.loads(response.read().decode())
    except Exception as exc:  # noqa: BLE001 - every failure mode here is the same fault: the arm is not up
        start = profile.get("cli") or "the declared launch command"
        raise ProbeFault(
            f"FATAL: engine arm {profile['name']!r} does not answer at {url} ({type(exc).__name__}; {exc}). "
            f"Start it with the declared form ({start}: see config/engine.yaml#alternates."
            f"{profile['name']}) — an arm that is not up is UNMEASURED, never zero."
        ) from exc
    ids = [str(m.get("id")) for m in (doc.get("data") or [])]
    return ids[0] if len(ids) == 1 else (", ".join(ids[:3]) + ("…" if len(ids) > 3 else ""))


def one_reading(arm: str, model: str, tokens: int, max_tokens: int, timeout_s: int) -> dict[str, Any]:
    """Run the ONE instrument against one arm and return its JSON, or raise with the instrument's own words."""
    cmd = [sys.executable, str(INSTRUMENT), "--engine", arm, "--model", model, "--tokens", str(tokens),
           "--max-tokens", str(max_tokens), "--timeout", str(timeout_s), "--json"]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout_s + 300, check=False)
    if proc.returncode != 0:
        raise ProbeFault(f"UNMEASURED: instrument exit {proc.returncode} for {arm} at {tokens} tokens — "
                         f"{proc.stderr.strip()[:400]}")
    return json.loads(proc.stdout)


def build_row(measured: dict[str, Any], size: dict[str, Any], ab: dict[str, Any],
              hardware: dict[str, Any], artifact_bytes: int | None) -> dict[str, Any]:
    """One receipt row: the population keys travel ON the row, never in a neighbouring prose note."""
    common = measured.get("counters_common") or {}
    return {
        "schema_version": 1,
        "measured_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "instrument": str(Path(ab["instrument"]).name),
        "hardware": {"chip": hardware.get("chip"), "ram_gb": hardware.get("ram_gb"),
                     "bf16_native": hardware.get("bf16_native")},
        "engine": measured["engine"],
        "model": str(ab["model"]),
        "artifact_bytes": artifact_bytes,
        "prompt_tokens": measured.get("prompt_tokens"),
        "prompt_tokens_target": int(size["tokens"]),
        "prompt_size_label": str(size["label"]),
        "prefill_tps": (measured.get("counters") or {}).get("prompt_tokens_per_second"),
        "decode_tps": (measured.get("counters") or {}).get("generation_tokens_per_second"),
        "ttft_seconds": common.get("ttft_seconds"),
        "generation_tokens": measured.get("completion_tokens"),
        "generation_tokens_requested": int(ab["max_tokens"]),
        "finish_reason": measured.get("finish_reason"),
        "fixture_id": measured.get("fixture_id"),
        "counters": measured.get("counters"),
        "counters_common": common,
        "conditions": {
            "single_flight": measured.get("single_flight"),
            "concurrency": "single" if measured.get("single_flight") == "acquired" else "unverified",
            "cached_tokens": measured.get("cached_tokens"),
        },
        "cached_tokens": measured.get("cached_tokens"),
        "task": "T-317",
    }


def artifact_size(models_root: Path, model: str) -> int | None:
    """Bytes of the checkpoint both arms read, so a reader can prove the artifact axis was controlled."""
    directory = models_root / model
    if not directory.is_dir():
        return None
    total = 0
    for path in list(directory.glob("*.safetensors")) + list(directory.glob("*.bin")):
        total += path.stat().st_size
    return total or None


def run(arms: list[str], labels: list[str] | None, dry_run: bool) -> int:
    ab = ab_config()
    handle, state = single_flight()
    if state == "held":
        raise ProbeFault("UNMEASURED: another engine_ab run holds the A/B lock — two overlapping harnesses would "
                         "append the same reading twice and each would pay a neighbour's work (BUG-1143 limb a)")
    try:
        return _run_locked(ab, arms, labels, dry_run)
    finally:
        if handle is not None:
            handle.close()


def single_flight() -> tuple[Any, str]:
    """Hold an exclusive lock for the whole matrix, so a duplicate harness run cannot double-append rows.

    The instrument locks each CALL; this locks the MATRIX, because the row set is the artifact. Measured
    2026-10-31: this agent shell can execute one command twice, so a harness without a matrix lock is a harness
    that can write every reading twice.
    """
    try:
        import fcntl  # noqa: PLC0415 - POSIX only
    except ImportError:
        return None, "unavailable"
    path = Path(tempfile.gettempdir()) / "maxwell_engine_ab.lock"
    try:
        handle = path.open("w", encoding="utf-8")
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return None, "held"
    return handle, "acquired"


def _run_locked(ab: dict[str, Any], arms: list[str], labels: list[str] | None, dry_run: bool) -> int:
    #: THE HARDWARE FACTS COME FROM THE ONE PLACE THAT RESOLVES THEM (C21), never re-derived here: a row that
    #: restates a chip name is a row that can disagree with the machine it was taken on (D-3034).
    from hardware_calibrate import (
        detect as detect_hardware,  # noqa: PLC0415 - composed, not re-implemented
    )

    cfg = _yaml(HW_CFG)
    hardware = detect_hardware(cfg)
    sizes = [s for s in ab["sizes"] if not labels or s["label"] in labels]
    if not sizes:
        raise ProbeFault(f"FATAL: no declared size matches {labels} — declared: {[s['label'] for s in ab['sizes']]}")
    declared_arms = {str(a) for a in ab["arms"]}
    unknown = [a for a in arms if a not in declared_arms]
    if unknown:
        raise ProbeFault(f"FATAL: {unknown} are not declared arms (config/engine.yaml#ab.arms = "
                         f"{sorted(declared_arms)}) — an undeclared arm cannot stamp its rows")
    models_root = Path(str((cfg.get("detect") or {}).get("paths", {}).get("models_root") or ""))
    nbytes = artifact_size(models_root, str(ab["model"])) if models_root.as_posix() else None
    rows: list[dict[str, Any]] = []
    for arm in arms:
        profile = engine_profile(arm)
        served = preflight(profile)
        print(f"arm {arm} ({profile['name']} {engine_version(profile)}) answers; serving: {served}", file=sys.stderr)
        for size in sizes:
            if dry_run:
                print(f"  [dry-run] would measure {ab['model']} at {size['tokens']} tokens "
                      f"(~{size['label']}) on {arm}", file=sys.stderr)
                continue
            print(f"  measuring {ab['model']} at {size['tokens']} tokens on {arm} …", file=sys.stderr)
            measured = one_reading(arm, str(ab["model"]), int(size["tokens"]), int(ab["max_tokens"]),
                                   int(ab.get("timeout_s") or 1200))
            if not measured.get("engine"):
                raise ProbeFault(f"REFUSED: {arm} returned no engine identity — a receipt must name the runtime "
                                 "that answered (T-317 gate)")
            if (measured.get("cached_tokens") or 0) > 0:
                raise ProbeFault(f"UNMEASURED: {arm} served this prompt from a prefix cache "
                                 f"({measured.get('cached_tokens')} tokens) — a cache rate is not a prefill (BUG-1044)")
            floor = int(_yaml(HW_CFG)["receipts_min_decode_tokens"])
            generated = int(measured.get("completion_tokens") or 0)
            if generated < floor:
                raise ProbeFault(f"UNMEASURED: {arm} generated {generated} tokens, floor is {floor} — a sample "
                                 "that small is not a decode rate (BUG-1143 limb b)")
            row = build_row(measured, size, ab, hardware, nbytes)
            rows.append(row)
            common = row["counters_common"]
            print(f"  {arm:<10} {size['label']:>3}: prefill_common {common.get('prefill_tps_common')} tok/s  "
                  f"decode_common {common.get('decode_tps_common')} tok/s  TTFT {common.get('ttft_seconds')} s  "
                  f"(native prefill {row['prefill_tps']} / decode {row['decode_tps']})", file=sys.stderr)
    if rows:
        _append_jsonl(ROOT / str(ab["receipts"]), rows)
        print(f"ok engine-ab: {len(rows)} row(s) appended to {ab['receipts']}", file=sys.stderr)
    return 0


def selftest() -> int:
    """Offline known-answer controls: the contract resolves, the arms are declared, and no value is restated."""
    ab = ab_config()
    declared = {str(a) for a in ab["arms"]}
    primary = engine_profile()
    for arm in declared:
        profile = engine_profile(arm)          # raises if an arm is not a declared profile
        assert profile.get("host") and profile.get("port"), f"arm {arm} declares no endpoint"
    assert str(primary["name"]) in declared, "the primary must be one of the declared arms"
    labels = [str(s["label"]) for s in ab["sizes"]]
    assert len(set(labels)) == len(labels), "two sizes share a label — their rows would be indistinguishable"
    tokens = [int(s["tokens"]) for s in ab["sizes"]]
    assert tokens == sorted(tokens) and len(set(tokens)) == len(tokens), \
        "the declared sizes must be distinct and ascending, so a reader can read a context trend"
    assert str(ab["receipts"]).endswith(".jsonl") and "calibration_receipts" not in str(ab["receipts"]), \
        "the A/B must not write into the seat population's journal (BUG-1123 mixed-population defect)"
    assert "population_rule" in ab, "the population rule must be DECLARED, not left to a reader to infer"
    src = Path(__file__).read_text(encoding="utf-8")
    leaked = [str(ab["model"])]
    leaked += [str(engine_profile(a).get("port")) for a in declared]
    found = [lit for lit in leaked if lit and lit in src.split("#: The tokens", 1)[0]]
    assert not found, f"a declared value leaked into this file's source: {found} (C12)"
    print(f"ok engine-ab --selftest: 6/6 controls green (contract resolves, every arm is a declared profile, "
          f"size labels distinct and ascending, receipts are their own artifact, population rule declared, no "
          f"declared value restated in source) — arms {sorted(declared)}, sizes {labels}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Engine A/B harness (T-317): one artifact, two arms, stamped rows")
    ap.add_argument("--arms", nargs="*", default=None, help="declared arms to measure (default: all declared)")
    ap.add_argument("--sizes", nargs="*", default=None, help="declared size labels to measure (default: all)")
    ap.add_argument("--dry-run", action="store_true", help="preflight the arms and print the plan, measure nothing")
    ap.add_argument("--selftest", action="store_true", help="offline known-answer controls")
    args = ap.parse_args(argv)
    if args.selftest:
        return selftest()
    ab = ab_config()
    arms = args.arms or [str(a) for a in ab["arms"]]
    try:
        return run(arms, args.sizes, args.dry_run)
    except ProbeFault as exc:
        print(str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
