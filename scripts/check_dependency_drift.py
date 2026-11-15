#!/usr/bin/env python3
"""check_dependency_drift.py — read every external dependency's LIVE version and, on drift, print the
re-derivation checklist its consumers owe (BUG-1513; the systemic cure for the one-by-one upgrade fix).

THE PROBLEM IT SOLVES. An external dependency (engine, harness) can change OUTSIDE the repo — the app
updates itself and the repo is never told. When it changes, every artifact DERIVED from it goes stale,
and nothing named that set. MEASURED 2026-11-15: oMLX 0.7.3 -> 0.8.0rc1 left six seats dead (BUG-1511),
and Goose.app 1.59.0 sat beside a 1.57.0 PATH binary (BUG-1513) — each found by accident. This reader
turns "which dependents are stale" from a recall into a lookup: it compares each dependency's LIVE version
to its last RECORDED version and, on a difference, PRINTS the checklist from config/dependencies.yaml.

THE THREE FACES (mirrors hardware_calibrate.py's tri-state, D-3036/BUG-1148):
    --record   snapshot each live version into governance/dependency_versions.jsonl (append-only)
    --check    compare live vs last recorded; rc 0 equal, 1 DRIFT (checklist printed), 2 CANNOT MEASURE
    --selftest offline known-answer controls (a change fires, an equal is quiet, an unreadable is rc 2)

C12: every dependency, path, command and consumer lives in config/dependencies.yaml, never here. This file
names no host, path, threshold or version. A version that cannot be READ is CANNOT MEASURE (rc 2, loud),
never guessed — a wrong baseline is worse than no baseline (D-3273).

Usage:
    python3 scripts/check_dependency_drift.py --record     # take the baseline (after an intended update)
    python3 scripts/check_dependency_drift.py --check      # the rail: drift -> rc 1 + the checklist
    python3 scripts/check_dependency_drift.py --selftest   # known-answer controls
"""
from __future__ import annotations

import argparse
import json
import plistlib
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:  # the repo idiom: runnable AND importable (C21)
    sys.path.insert(0, str(ROOT))
from lib.calib_reading import _append_jsonl  # noqa: E402  (C6: the ONE sanctioned JSONL writer)

MANIFEST = ROOT / "config" / "dependencies.yaml"
RECEIPT = ROOT / "governance" / "dependency_versions.jsonl"

RC_OK, RC_DRIFT, RC_CANNOT = 0, 1, 2


def _manifest() -> dict[str, Any]:
    """Load the ONE home of the dependency set (C12). A missing/empty manifest is a fault, never a pass."""
    data = yaml.safe_load(MANIFEST.read_text(encoding="utf-8")) or {}
    deps = data.get("dependencies")
    if not isinstance(deps, list) or not deps:
        raise SystemExit(f"FAIL-CLOSED (dependency-drift): {MANIFEST} declares no dependencies (C16)")
    return data


def _resolve_pointer(pointer: str, *, base: Path) -> Any:
    """Walk a dotted `a.b.c` pointer into a YAML file, so a path is referenced once (C12). Raises if absent."""
    node: Any = yaml.safe_load(base.read_text(encoding="utf-8")) or {}
    for key in pointer.split("."):
        if not isinstance(node, dict) or key not in node:
            raise KeyError(f"pointer {pointer!r} does not resolve in {base}")
        node = node[key]
    return node


def read_version(dep: dict[str, Any]) -> str | None:
    """Read one dependency's LIVE version. Returns None when it cannot be read (CANNOT MEASURE, never a guess)."""
    spec = dep.get("version") or {}
    kind = spec.get("kind")
    try:
        if kind == "command":
            argv = spec.get("argv")
            if not isinstance(argv, list) or not argv:
                return None
            out = subprocess.run([str(a) for a in argv], capture_output=True, text=True, timeout=30)
            if out.returncode != 0:
                return None
            text = (out.stdout or out.stderr or "").strip()
            return text.splitlines()[-1].strip() if text else None
        if kind == "plist":
            pref = spec.get("path_ref") or {}
            raw_path = _resolve_pointer(str(pref.get("pointer", "")), base=ROOT / str(pref.get("file", "")))
            kref = spec.get("key_ref")
            if kref:
                key = str(_resolve_pointer(str(kref.get("pointer", "")), base=ROOT / str(kref.get("file", ""))))
            else:
                key = str(spec.get("key", ""))
            with open(Path(str(raw_path)).expanduser(), "rb") as fh:
                value = plistlib.load(fh).get(key)
            return str(value) if value is not None else None
        return None
    except (OSError, ValueError, KeyError, plistlib.InvalidFileException, subprocess.TimeoutExpired):
        return None


def load_baseline() -> dict[str, str]:
    """The LAST recorded version per dependency id (None-safe). An absent file is an EMPTY baseline."""
    out: dict[str, str] = {}
    if not RECEIPT.is_file():
        return out
    for line in RECEIPT.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        if row.get("id") and row.get("version"):
            out[str(row["id"])] = str(row["version"])
    return out


def compare(recorded: dict[str, str], live: dict[str, str | None]) -> tuple[list[str], list[str]]:
    """PURE: (drifted_ids, cannot_measure_ids). Equal -> neither list; changed -> drifted; None/unrecorded -> cannot."""
    drift: list[str] = []
    cannot: list[str] = []
    for dep_id, version in live.items():
        if version is None:
            cannot.append(dep_id)
        elif dep_id not in recorded:
            cannot.append(dep_id)  # no baseline yet: a comparison against nothing is not a pass
        elif recorded[dep_id] != version:
            drift.append(dep_id)
    return drift, cannot


def _print_checklist(dep: dict[str, Any], recorded: str, live: str) -> None:
    print(f"  DRIFT {dep['id']}: recorded {recorded!r} -> live {live!r}")
    consumers = dep.get("consumers") or []
    if not consumers:
        print("        (no declared consumers — nothing to re-derive)")
    for c in consumers:
        print(f"        - {c.get('artifact')}  via {c.get('rail')}")
        print(f"          re-derive: {c.get('re_derive')}")


def record() -> int:
    manifest = _manifest()
    rows = []
    at = datetime.now(UTC).isoformat(timespec="seconds")
    for dep in manifest["dependencies"]:
        version = read_version(dep)
        rows.append({"id": dep["id"], "version": version, "at": at, "by": "scripts/check_dependency_drift.py"})
        print(f"  RECORDED {dep['id']}: {version if version is not None else 'NOT RECORDED (cannot measure)'}")
    _append_jsonl(RECEIPT, rows)  # C6 via safe_write_jsonl: a receipt that is not durable did not happen
    print(f"baseline written to {RECEIPT.relative_to(ROOT)} ({len(rows)} row(s))")
    return RC_OK


def check() -> int:
    manifest = _manifest()
    deps = {d["id"]: d for d in manifest["dependencies"]}
    recorded = load_baseline()
    live = {dep_id: read_version(dep) for dep_id, dep in deps.items()}
    drift, cannot = compare(recorded, live)
    for dep_id in cannot:
        why = "unreadable" if live[dep_id] is None else "no recorded baseline"
        print(f"  CANNOT MEASURE {dep_id}: {why}")
    for dep_id in drift:
        _print_checklist(deps[dep_id], recorded[dep_id], str(live[dep_id]))
    if drift:
        print(f"\nFAIL: {len(drift)} dependenc(ies) drifted from their recorded version — re-derive the "
              f"checked-list above BEFORE relying on any artifact cut from them. Re-baseline with --record "
              f"once the dependent artifacts have been re-cut.")
        return RC_DRIFT
    if cannot:
        print(f"\nCANNOT MEASURE {len(cannot)} dependenc(ies) — loud, NOT a pass (BUG-457): take a baseline "
              f"with --record when the dependency is present.")
        return RC_CANNOT
    print(f"\nok: all {len(live)} dependenc(ies) match their recorded version.")
    return RC_OK


def selftest() -> int:
    """Known-answer controls: a control never seen to fire is a comment (BUG-492)."""
    cases = []
    cases.append(("equal versions do not drift", compare({"a": "1.0"}, {"a": "1.0"}) == ([], []), None))
    cases.append(("a changed version drifts", compare({"a": "1.0"}, {"a": "1.1"}) == (["a"], []), None))
    cases.append(("an unreadable version cannot measure", compare({"a": "1.0"}, {"a": None}) == ([], ["a"]), None))
    cases.append(("an unrecorded dependency cannot measure", compare({}, {"a": "1.0"}) == ([], ["a"]), None))
    bad = sum(0 if ok else 1 for _, ok, _ in cases)
    for name, ok, detail in cases:
        print(f"  {'ok  ' if ok else 'FAIL'} {name}{'' if ok else ' :: ' + str(detail)}")
    print(f"selftest: {'ok - every control fired' if not bad else f'FAIL - {bad} control(s) did not fire'} "
          f"({len(cases)} controls)")
    return RC_OK if not bad else RC_CANNOT


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Detect drift between external dependencies and their recorded versions.")
    ap.add_argument("--record", action="store_true", help="snapshot each live version as the baseline")
    ap.add_argument("--check", action="store_true", help="the rail: drift -> rc 1 + the checklist")
    ap.add_argument("--selftest", action="store_true", help="offline known-answer controls")
    args = ap.parse_args(argv)
    given = [bool(args.record), bool(args.check), bool(args.selftest)]
    if sum(given) != 1:
        print("FAIL-CLOSED (dependency-drift): exactly one of --record | --check | --selftest is required (C16)",
              file=sys.stderr)
        return RC_CANNOT
    if args.selftest:
        return selftest()
    if args.record:
        return record()
    return check()


if __name__ == "__main__":
    sys.exit(main())
