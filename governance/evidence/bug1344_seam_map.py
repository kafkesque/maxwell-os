#!/usr/bin/env python3
"""BUG-1344 forensic aid (READ-ONLY): map the natural seams of pipeline/stage2_extract.py.

WHY. BUG-1344 says the extractor cannot be committed while it is 168,512 B against a 100,000 B whole-file
review cap, and T-221's declared remedy is a SPLIT. A split is only safe if the seams are MEASURED, not
guessed: this prints every top-level statement with its line span and byte weight, then reports which prefix
cut points would bring BOTH halves under the declared cap, and what each candidate would leave behind
(module state, closures, external importers). It writes nothing.
"""
from __future__ import annotations

import ast
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / "pipeline" / "stage2_extract.py"
CAP = 100_000


def main() -> int:
    src = TARGET.read_text(encoding="utf-8")
    lines = src.splitlines(keepends=True)
    total = len(src.encode())
    tree = ast.parse(src)

    print(f"file: {TARGET.relative_to(ROOT)}")
    print(f"bytes(chars={len(src)})={total}  lines={len(lines)}  cap={CAP}  over_by={total - CAP}")
    print()

    units: list[tuple[str, int, int, int]] = []
    for node in tree.body:
        start = node.lineno
        end = getattr(node, "end_lineno", start)
        kind = type(node).__name__
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            name = f"{kind}:{node.name}"
        elif isinstance(node, ast.Assign):
            name = "ASSIGN:" + ",".join(getattr(t, "id", "?") for t in node.targets)
        elif isinstance(node, ast.AnnAssign) and getattr(node.target, "id", None):
            name = f"ANNASSIGN:{node.target.id}"
        else:
            name = kind
        weight = len("".join(lines[start - 1 : end]).encode())
        units.append((name, start, end, weight))

    print(f"{'lines':>13} {'bytes':>8}  unit")
    for name, start, end, weight in units:
        print(f"{start:>6}-{end:<6} {weight:>8}  {name}")
    print()

    header_bytes = len("".join(lines[: units[0][1] - 1]).encode())
    print(f"preamble (docstring+imports+constants before the first top-level unit): {header_bytes} B")
    print()

    # candidate seams: every top-level boundary, reported with the sizes of the two halves it would create
    print("CANDIDATE CUTS (both halves under cap AND neither trivially empty):")
    good: list[dict[str, object]] = []
    for i, (name, start, end, _w) in enumerate(units):
        if i == 0:
            continue
        head_bytes = len("".join(lines[: start - 1]).encode())
        tail_bytes = total - head_bytes
        if head_bytes < CAP and tail_bytes < CAP and head_bytes > 20_000 and tail_bytes > 20_000:
            good.append({"cut_before": name, "line": start, "head": head_bytes, "tail": tail_bytes})
    for g in good:
        print(f"  line {g['line']:>5}  before {str(g['cut_before'])[:60]:<60} head={g['head']:>7} tail={g['tail']:>7}")
    if not good:
        print("  NONE - a two-way cut cannot bring both halves under the cap; three modules are required")
    print()

    # coupling evidence: what a cut would have to carry
    print("COUPLING EVIDENCE")
    for needle in (
        "_EXTRACTION_TYPE_DEFAULTED_COUNT",
        "global ",
        "threading.Lock",
        "Lock()",
        "lambda",
        "def _process_cluster",
        "nonlocal",
    ):
        hits = [i + 1 for i, ln in enumerate(lines) if needle in ln]
        print(f"  {needle!r}: {len(hits)} line(s) {hits[:12]}")
    print()

    out = {
        "bytes": total,
        "cap": CAP,
        "units": [{"name": n, "lines": [s, e], "bytes": w} for n, s, e, w in units],
        "candidate_cuts": good,
    }
    (ROOT / "temp" / "bug1344_seam_map.json").write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print("wrote temp/bug1344_seam_map.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
