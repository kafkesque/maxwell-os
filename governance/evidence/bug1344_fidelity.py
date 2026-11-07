#!/usr/bin/env python3
"""bug1344_fidelity.py - the SPLIT's own witness: is every moved unit BYTE-IDENTICAL to the code it replaced?

WHY THIS EXISTS. The split's whole claim is "not a rewrite: a move". That claim is worth nothing as prose. A
model retyping 3,305 lines silently reflows a comment, drops a docstring line or renames a local, and the only
thing that catches it is a test that happens to cover that branch. This compares the AST span of every
top-level unit before and after, so the claim is a measurement.

THE TWO EXPECTED DIFFERENCES are named here rather than tolerated: `_EXTRACTION_TYPE_DEFAULTED_COUNT` is module
STATE (an int incremented from worker threads), so a foreign module must read it as an ATTRIBUTE on the module
that owns it - `from ... import COUNTER` would bind a frozen copy. Exactly two read sites are rewritten and this
script names them; a THIRD difference is a failure, not a variation.

Usage: python3 temp/bug1344_fidelity.py [--orig <path>] [--audit <dir>]
Exit: 0 every unit accounted for | 1 a unit changed, moved twice, or vanished

RE-RUN AFTER THE PREPARATION LANDED (BUG-159, 2026-11-07), and the reading is kept here so a later reader does
not mistake a known delta for drift. The default baseline is the PRE-SPLIT driver (temp/split_preview/pipeline/)
and the six modules as the split left them, so any change committed afterwards reports as a fault. MEASURED after
the D-3380 preparation was re-derived into the split layout: 5 units in the driver, 2 BYTE-IDENTICAL, 1 declared
rewrite (run_stage2's mutable-state read), and exactly TWO changed units, both the patch's own: `__all__` (three
names added - MeasuredPrompt, passage_budgets, passage_summary) and `discover_principles` (the probe path now reads
its passages through the same preparation as extraction). So the expected fault set from 2026-11-07 onward is
EXACTLY those two in stage2_extract.py; a THIRD is real drift and this instrument is still the thing that says so.
A reader who wants the split's original claim re-verified must point --audit at the split commit instead:
`git show 5b9b3f6a:pipeline/stage2_extract.py`.
"""
from __future__ import annotations

import argparse
import ast
import sys
from pathlib import Path

def _repo_root() -> Path:
    """The repository root, found by CONTENT: the nearest ancestor holding both `justfile` and `pipeline/`.

    MEASURED: these scripts were first written in temp/ (one level below the root) and then preserved in
    governance/evidence/ (two levels below), so `parents[1]` silently became governance/ and every path they
    handled pointed at a directory that does not exist. A root derived from the file's DEPTH is a fact about
    where the file happens to sit; a root derived from the tree's own shape survives being moved.
    """
    for parent in Path(__file__).resolve().parents:
        if (parent / "justfile").exists() and (parent / "pipeline").is_dir():
            return parent
    raise SystemExit("cannot locate the repository root from " + str(Path(__file__).resolve()))


ROOT = _repo_root()
sys.path.insert(0, str(Path(__file__).resolve().parent))  # the partition module sits BESIDE this file

from bug1344_deps import partition, unit_name  # noqa: E402
from split_stage2 import LAYERS, node_start  # noqa: E402

#: Keyed by the UNIT that carries the read, not by the name read: the rewrite happens inside run_stage2's
#: summary print and process_singletons' summary print (measured: exactly these two, in exactly these files).
EXPECTED_REWRITES = {("stage2_extract.py", "run_stage2"),
                     ("stage2_singletons.py", "process_singletons")}


def unit_texts(path: Path) -> dict[str, str]:
    """name -> source text of that unit, for every top-level unit in the file."""
    src = path.read_text(encoding="utf-8")
    lines = src.splitlines(keepends=True)
    out: dict[str, str] = {}
    for node in ast.parse(src).body:
        name = unit_name(node)
        if name.startswith("<"):
            continue
        for part in name.split(","):
            out[part] = "".join(lines[node_start(node) - 1 : node.end_lineno])
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--orig", default=str(ROOT / "pipeline" / "stage2_extract.py"))
    ap.add_argument("--audit", default=str(ROOT / "temp" / "split_preview" / "pipeline"))
    args = ap.parse_args()

    orig_path, audit_dir = Path(args.orig), Path(args.audit)
    before = unit_texts(orig_path)
    owner = {n: n for n in before}
    assign = partition(owner)

    after: dict[str, tuple[str, str]] = {}
    files = {name: audit_dir / Path(p).name for name, p, _d in LAYERS}
    files["driver"] = audit_dir / "stage2_extract.py"
    for group, path in files.items():
        if not path.exists():
            print(f"MISSING {path}")
            return 1
        for name, text in unit_texts(path).items():
            if name in after:
                print(f"FAIL {name} is defined TWICE: {after[name][0]} and {path.name}")
                return 1
            after[name] = (path.name, text)

    identical = rewritten = 0
    faults: list[str] = []
    for name, text in sorted(before.items()):
        if name not in after:
            faults.append(f"VANISHED {name} (was in {orig_path.name})")
            continue
        where, now = after[name]
        if now == text:
            identical += 1
            continue
        if (where, name) in EXPECTED_REWRITES:
            rewritten += 1
            print(f"  expected rewrite: {name} in {where} (mutable module state read as an attribute)")
            continue
        faults.append(f"CHANGED {name} in {where}")
        for i, (a, b) in enumerate(zip(text.splitlines(), now.splitlines())):
            if a != b:
                faults.append(f"    first difference at line {i + 1}:\n      was: {a[:120]}\n      now: {b[:120]}")
                break

    print(f"\nunits before: {len(before)} | accounted for: {identical + rewritten} | byte-identical: {identical}"
          f" | declared rewrites: {rewritten}")
    if faults:
        print(f"\nFAIL fidelity: {len(faults)} fault(s)")
        for f in faults:
            print("  " + f)
        return 1
    print("ok fidelity: every unit is byte-identical to the code it replaced, "
          "apart from the read sites this script names")
    return 0


if __name__ == "__main__":
    sys.exit(main())
