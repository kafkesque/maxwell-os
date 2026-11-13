#!/usr/bin/env python3
"""scripts/pre_commit_gate.py — C11 + C12 pre-commit gate (D2552/GOV-CI).

Runs the two cheap, DB-free integrity checks that matter for every commit:
  - check_import_dependencies (C11: every import ∈ requirements ∪ stdlib ∪ local)
  - check_hardcoded_paths    (C12: no /Users/ /home/ C:\\Users absolute paths)

Exit 0 = pass, 1 = fail. Wired via .pre-commit-config.yaml local hook.
Reuses pipeline/integrity_check.py (single source of truth — no duplicated logic).
"""
from __future__ import annotations

import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT))

from pipeline.integrity_check import (  # noqa: E402
    check_entry_point_order,
    check_hardcoded_paths,
    check_import_dependencies,
)
from scripts import check_run_pointer  # noqa: E402


def _run_pointer_ok() -> tuple[bool, str]:
    """Adapt check_run_pointer's (rc, verdict) into this gate's (ok, msg) contract.

    `main()` is NOT called: it parses argv, and argv here belongs to the gate.
    """
    rc, res = check_run_pointer.verdict()
    if rc == 0:
        return True, "stage pointer names the newest corpus; the door serves the newest populated run"
    return False, " | ".join(res.get("problems") or [str(res.get("error", ""))])


def main() -> int:
    failures: list[str] = []
    for name, fn in (
        ("C11 import⊂requirements", check_import_dependencies),
        ("C12 no hardcoded paths", check_hardcoded_paths),
        # BUG-1443: cheap, AST-only, 0.2 s over 662 entry points. It exists because `python3
        # pipeline/stage2_extract.py` died on its first line for six days while ruff reported the cause
        # as five cosmetic E402 findings - a style rule cannot say "this program cannot start".
        ("entry point order (BUG-1443)", check_entry_point_order),
        # D-3464: the run-identity invariants. Cheap (two YAML reads + one read-only sqlite query) and they
        # are the only thing that compares a POINTER to the corpus it claims to name. It is wired now, not
        # before, because a rail that cannot be passed is a rail everybody skips (BUG-1144) - the STAGE
        # pointer flipped in this same commit, so the rail starts green and can only fire on a regression.
        ("run identity pointers (D-3464)", _run_pointer_ok),
    ):
        ok, msg = fn()
        first_line = msg.splitlines()[0] if msg else ""
        print(f"{'✅' if ok else '❌'} {name}: {first_line}")
        if not ok:
            failures.append(f"{name}:\n{msg}")
    if failures:
        print("\n" + "\n\n".join(failures))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
