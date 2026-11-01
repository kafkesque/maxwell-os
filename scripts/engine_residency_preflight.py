#!/usr/bin/env python3
"""engine_residency_preflight.py — will a local run DIE of someone else's idle timeout? Ask before it starts.

WHY THIS EXISTS (BUG-1181, measured 2026-11-01 22:08:41 -> 22:23:31).
A delegate was started on a LOCAL seat: `gpt-oss-20b-MXFP4-Q8`, `extensions: []`, `working_dir` a directory with
no `AGENTS.md`, declared wall budget **300 s**. It was born (the birth record honours the empty extension list),
its first local prefill reserved **10,676** tokens — and then it never completed: the engine's own log reads

    22:22:00  TTL expired for model 'Qwen3.6-35B-A3B-oQ4e-mtp' (idle 3601s > ttl 3600s)
    22:22:00  Unloading model ... (immediate abort) / Engine stopped / Scheduler shutdown initiated
    22:23:31  Request 92b0d339-... cancelled, aborting   (36,172 tokens prompt+output, 69 snapshots)
             "storing ... after scheduler-side stop"

and goose printed `Failed to read response body: error decoding response body`. The run had been asked for by a
DIFFERENT model: the abort was not gpt-oss's own timeout, it was an UNLOAD of the resident Qwen tearing down the
**shared scheduler** and taking an in-flight request with it. The journal measured 953.8 s against a declared 300 s.

THE CLASS, NAMED (D-3274). This is not "the TTL is too short". `config/engine.yaml` already raised it 300 -> 3600
on 2026-10-31 for BUG-1158, and the failure returned 24 h later at the new value. The class is:

    AN UNLOAD OF ANY RESIDENT MODEL TEARS DOWN THE SCHEDULER THAT EVERY OTHER RESIDENT MODEL IS USING.

A longer TTL moves the trigger, it does not remove it. The only honest prevention available to a caller is to know,
BEFORE it starts, that no resident unpinned model's idle budget expires inside the run's declared wall budget.

WHAT THIS INSTRUMENT MEASURES (D-3273 — a verdict may not claim more than its instrument):
  * MEASURED: which models the engine reports `loaded`; their `pinned` flag; their `last_access` epoch; and, from
    `config/engine.yaml`, the `idle_timeout_seconds` the engine is DECLARED to apply. From those it derives, per
    model, the wall seconds left before its TTL unload fires.
  * NOT MEASURED, and not claimed: whether the engine will actually unload at that instant (pressure, a manual
    act or a restart can change it), whether the declared timeout is the applied one (the declared writer is the
    engine's own settings API), and whether the model's `last_access` reflects activity this file cannot see.
    A derivation from a reported meter is a PROJECTION, and every line it prints is labelled as one.
  * UNKNOWN is an answer. A loaded model with no `last_access`, an unreachable engine or a status payload with no
    `models` key is rc 2 — never a green that was never measured.

EXIT (BUG-457 tri-state, the ladder's own contract):
  0  SAFE     every resident unpinned model outlives the declared wall budget
  1  REFUSED  at least one resident unpinned model's TTL lands INSIDE the declared budget: this run would be
              aborted by another model's unload, exactly as the 22:23 request was
  2  UNKNOWN  the instrument could not read its authorities — loud, never green

USAGE
    python3 scripts/engine_residency_preflight.py --budget-s 900 [--model gpt-oss-20b-MXFP4-Q8] [--json]
    python3 scripts/engine_residency_preflight.py --selftest
"""
from __future__ import annotations

import argparse
import importlib
import json
import sys
import time
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
ENGINE_YAML = ROOT / "config" / "engine.yaml"
WRITER = "engine_residency_preflight.py"

SAFE = "SAFE"
REFUSED = "REFUSED"
UNKNOWN = "UNKNOWN"
RC = {SAFE: 0, REFUSED: 1, UNKNOWN: 2}


def load_yaml(path: Path) -> dict[str, Any]:
    """Load a YAML mapping, refusing loudly (rc 2) rather than returning an empty dict (route_seat.py idiom)."""
    import yaml

    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001 - C16: log AND raise
        print(f"FATAL ({WRITER}): cannot read {path}: {type(exc).__name__}: {exc}")
        raise SystemExit(RC[UNKNOWN]) from exc
    if not isinstance(data, dict):
        print(f"FATAL ({WRITER}): {path} is not a mapping")
        raise SystemExit(RC[UNKNOWN])
    return data


def engine_block() -> dict[str, Any]:
    """The `engine:` mapping from config/engine.yaml, fail-closed on a missing key the arithmetic needs."""
    engine = load_yaml(ENGINE_YAML).get("engine")
    if not isinstance(engine, dict):
        print(f"FATAL ({WRITER}): {ENGINE_YAML}#engine is absent or not a mapping")
        raise SystemExit(RC[UNKNOWN])
    for key in ("host", "port", "idle_timeout_seconds", "auth_token_home", "status_endpoint"):
        if engine.get(key) in (None, ""):
            print(f"FATAL ({WRITER}): {ENGINE_YAML}#engine.{key} is absent — the preflight cannot be derived")
            raise SystemExit(RC[UNKNOWN])
    return engine


def resolve_pointer(dotted: str) -> str:
    """Resolve `module.attr` to its value — the auth token is READ from its one home, never restated (C12)."""
    module_name, _, attr = dotted.rpartition(".")
    if not module_name:
        print(f"FATAL ({WRITER}): auth_token_home '{dotted}' is not a module.attr pointer")
        raise SystemExit(RC[UNKNOWN])
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    try:
        value = getattr(importlib.import_module(module_name), attr)
    except Exception as exc:  # noqa: BLE001 - C16
        print(f"FATAL ({WRITER}): cannot resolve {dotted}: {type(exc).__name__}: {exc}")
        raise SystemExit(RC[UNKNOWN]) from exc
    if not value:
        print(f"FATAL ({WRITER}): {dotted} resolved to an empty value")
        raise SystemExit(RC[UNKNOWN])
    return str(value)


def fetch_status(engine: dict[str, Any]) -> dict[str, Any]:
    """GET the engine's own residency report. THE AUTHORITY on what is loaded; never inferred from a catalog."""
    url = f"http://{engine['host']}:{engine['port']}{engine['status_endpoint']}"
    request = urllib.request.Request(
        url, headers={"Authorization": f"Bearer {resolve_pointer(str(engine['auth_token_home']))}"}
    )
    try:
        with urllib.request.urlopen(request, timeout=10) as response:  # noqa: S310 - declared localhost endpoint
            payload = json.loads(response.read().decode("utf-8"))
    except Exception as exc:  # noqa: BLE001 - C16
        print(f"FATAL ({WRITER}): cannot read {url}: {type(exc).__name__}: {exc}")
        raise SystemExit(RC[UNKNOWN]) from exc
    if not isinstance(payload, dict) or not isinstance(payload.get("models"), list):
        print(f"FATAL ({WRITER}): {url} answered without a `models` list — the residency is UNKNOWN")
        raise SystemExit(RC[UNKNOWN])
    return payload


def evaluate(
    status: dict[str, Any],
    budget_s: float,
    idle_timeout_s: float,
    now: float,
    target: str | None,
) -> tuple[str, list[str], list[str]]:
    """Derive the verdict from a residency payload alone (pure: the selftest drives this with synthetic payloads).

    Returns (verdict, faults, notes). A fault is a reason to REFUSE; a note is measured context that does not
    change the verdict.
    """
    faults: list[str] = []
    notes: list[str] = []
    models = [m for m in status.get("models") or [] if isinstance(m, dict)]

    for model in models:
        model_id = str(model.get("id") or "<unnamed>")
        if not model.get("loaded"):
            continue
        if model.get("pinned"):
            notes.append(f"{model_id}: RESIDENT and PINNED — no idle unload applies, its residency cannot abort this run")
            continue
        last_access = model.get("last_access")
        if last_access is None:
            return (
                UNKNOWN,
                [
                    f"{model_id}: reported LOADED with no `last_access` — the instrument cannot decide its idle "
                    f"age, and a guess here would be the plausible-and-wrong cause D-3273 forbids"
                ],
                notes,
            )
        remaining = idle_timeout_s - (now - float(last_access))
        if remaining <= 0:
            faults.append(
                f"{model_id}: idleness ALREADY past the declared {idle_timeout_s:.0f}s TTL — its unload is "
                f"imminent, and an unload tears down the scheduler every resident model shares (BUG-1181)"
            )
        elif remaining < budget_s:
            faults.append(
                f"{model_id}: {remaining:.0f}s of idle budget left, run declares {budget_s:.0f}s — the TTL unload "
                f"lands {remaining:.0f}s into the run and aborts it, exactly as the 2026-11-01 22:23 request was"
            )
        else:
            notes.append(f"{model_id}: {remaining:.0f}s of idle budget left, beyond the declared {budget_s:.0f}s run")

    if target:
        found = next((m for m in models if str(m.get("id")) == target), None)
        if found is None:
            faults.append(f"target '{target}' is not a registered model on this engine — the run would not start")
        elif not found.get("loaded"):
            per_gb = status.get("load_seconds_per_gb_estimate")
            estimate = ""
            if isinstance(per_gb, (int, float)) and isinstance(found.get("estimated_size"), (int, float)):
                estimate = f" (~{(float(found['estimated_size']) / 1e9) * float(per_gb):.0f}s to load, projected)"
            notes.append(
                f"{target}: NOT resident, so it pays a COLD load{estimate} — a cost, not a fault; but note a "
                f"cold load is the shape BUG-1158 was about and it lands INSIDE the run's wall budget"
            )

    return (REFUSED if faults else SAFE), faults, notes


def _status(models: list[dict[str, Any]], **extra: Any) -> dict[str, Any]:
    """Build a synthetic residency payload for the known-answer controls."""
    payload: dict[str, Any] = {"models": models, "loaded_count": len(models)}
    payload.update(extra)
    return payload


def selftest() -> int:
    """Known-answer controls (D-3036): each case is a payload plus the verdict a reader can check by hand."""
    now = 1_000_000.0
    ttl = 3600.0
    cases: list[tuple[str, dict[str, Any], float, str | None, str]] = [
        (
            "the 2026-11-01 shape: a co-resident unpinned model has 810s left, the run declares 900s",
            _status([{"id": "Qwen", "loaded": True, "pinned": False, "last_access": now - 2790.0}]),
            900.0,
            None,
            REFUSED,
        ),
        (
            "the same engine, a run that fits inside the remaining idle budget",
            _status([{"id": "Qwen", "loaded": True, "pinned": False, "last_access": now - 2790.0}]),
            600.0,
            None,
            SAFE,
        ),
        (
            "a pinned resident model cannot be TTL-evicted, so it cannot abort the run",
            _status([{"id": "Phi-4", "loaded": True, "pinned": True, "last_access": now - 999_999.0}]),
            900.0,
            None,
            SAFE,
        ),
        (
            "an unloaded catalog entry is not a resident, and an unloaded model cannot unload",
            _status([{"id": "Qwen", "loaded": False, "pinned": False, "last_access": None}]),
            900.0,
            None,
            SAFE,
        ),
        (
            "a loaded model with no last_access is UNKNOWN, never a guess",
            _status([{"id": "Qwen", "loaded": True, "pinned": False, "last_access": None}]),
            900.0,
            None,
            UNKNOWN,
        ),
        (
            "a target that is registered but cold is a cost note, not a refusal",
            _status([{"id": "gpt-oss", "loaded": False, "pinned": False, "last_access": None}],
                    load_seconds_per_gb_estimate=1.2),
            900.0,
            "gpt-oss",
            SAFE,
        ),
        (
            "a target that is not registered at all is refused — the run could not start",
            _status([{"id": "gpt-oss", "loaded": True, "pinned": False, "last_access": now}]),
            900.0,
            "no-such-model",
            REFUSED,
        ),
    ]
    failures = 0
    for label, status, budget, target, expected in cases:
        verdict, _faults, _notes = evaluate(status, budget, ttl, now, target)
        ok = verdict == expected
        failures += 0 if ok else 1
        print(f"{'PASS' if ok else 'FAIL'}  {label}  -> {verdict} (expected {expected})")
    print(f"{len(cases) - failures}/{len(cases)} control(s) passed")
    return 0 if failures == 0 else RC[REFUSED]


def main() -> int:
    """Parse args, take the reading, print the verdict. Live mode always names what it did NOT measure."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--budget-s", type=float, help="the run's DECLARED wall budget in seconds")
    parser.add_argument("--model", default=None, help="the served model id the run will use (optional)")
    parser.add_argument("--json", action="store_true", help="emit the verdict as JSON")
    parser.add_argument("--selftest", action="store_true", help="run the known-answer controls (no network)")
    args = parser.parse_args()

    if args.selftest:
        return selftest()
    if args.budget_s is None:
        print(f"FATAL ({WRITER}): --budget-s is required for a live run (C16: an undeclared budget is not a probe)")
        return RC[UNKNOWN]

    engine = engine_block()
    status = fetch_status(engine)
    verdict, faults, notes = evaluate(
        status,
        budget_s=float(args.budget_s),
        idle_timeout_s=float(engine["idle_timeout_seconds"]),
        now=time.time(),
        target=args.model,
    )
    if args.json:
        print(json.dumps({"verdict": verdict, "faults": faults, "notes": notes}, indent=2))
    else:
        print(f"engine residency: {verdict} (declared budget {args.budget_s:.0f}s, TTL {engine['idle_timeout_seconds']}s)")
        for fault in faults:
            print(f"  REFUSE  {fault}")
        for note in notes:
            print(f"  note    {note}")
        print("  NOT MEASURED: whether the engine will actually unload at that instant; the projection is derived from"
              " the engine's own reported last_access and the TTL config/engine.yaml DECLARES")
    return RC[verdict]


if __name__ == "__main__":
    raise SystemExit(main())
