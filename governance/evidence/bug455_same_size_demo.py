#!/usr/bin/env python3
"""BUG-455's acceptance demonstration: a SAME-SIZE byte change must turn `--check` RED and NAME the entry.

WHY THIS EXISTS AND WHY IT DOES NOT TOUCH THE ARCHIVE. The bug's claim is that the rail cannot see the one
failure it exists for. Proving that on the live archive would mean corrupting archive bytes - absolutely not.
So this drives the REAL `main()` of scripts/build_archive_index.py against a throwaway tree by repointing the
two module paths it resolves its config and root from (`_ROOT`, `_CFG_PATH`), which is the same code path the
ladder runs: build -> check (green) -> same-size corruption -> check (RED, entry named).

The pre-fix code returns 0 on the last step and prints "in sync", because identity was name-and-size and
nothing about the bytes changed the record. That comparison is the whole acceptance criterion.
"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

REPO: Path = Path(__file__).resolve().parents[2]   # governance/evidence/<this file> -> repo root
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "scripts"))

import yaml  # noqa: E402

import build_archive_index as bai  # noqa: E402

CFG: dict = {
    "schema_version": "2.0",
    "decision": "D-365",
    "local_archive": "archive",
    "output": "archive/index.yaml",
    "external_archive_root": {"path": "/nonexistent/by/construction", "operated_on_by_this_repo": False},
    "ignore": {"names": [".DS_Store"], "globs": [], "category": "os_metadata",
               "disposition": "purge_candidate", "authority": "hygiene",
               "reason": "demo: machine-generated metadata, never archive content"},
    "rules": [{"match": r"^session_", "category": "session_scratch",
               "disposition": "external_move_candidate", "authority": "BUG-401",
               "reason": "demo: per-session scratch"}],
    "default": {"category": "unclassified", "disposition": "keep", "authority": None,
                "reason": "demo: no rule matched"},
    "dispositions": {"keep": "bytes stay", "keep_append_only": "evidence, never removed",
                     "external_move_candidate": "may leave once a volume exists",
                     "purge_candidate": "regenerable or metadata"},
    "protected_paths": [],
}


def run(argv: list[str]) -> int:
    """Run the real main() with this process's argv, then restore it."""
    saved = sys.argv
    sys.argv = ["build_archive_index.py", *argv]
    try:
        return int(bai.main())
    finally:
        sys.argv = saved


def main() -> int:
    """Build, verify, corrupt by ONE byte at the same size, and verify the rail SEES it."""
    with tempfile.TemporaryDirectory(prefix="bug455_demo_") as box:
        root = Path(box)
        (root / "archive" / "session_demo" / "nested").mkdir(parents=True)
        leaf = root / "archive" / "session_demo" / "nested" / "checkpoint.jsonl"
        leaf.write_bytes(b"A" * 4096)
        cfg_path = root / "archive_index.yaml"
        cfg_path.write_text(yaml.safe_dump(CFG, sort_keys=False), encoding="utf-8")
        bai._ROOT = root
        bai._CFG_PATH = cfg_path

        rc_build = run([])
        rc_green = run(["--check"])

        before = leaf.read_bytes()
        leaf.write_bytes(b"B" + before[1:])          # SAME SIZE (4096), ONE BYTE DIFFERENT
        assert leaf.stat().st_size == len(before), "the corruption must preserve the size"
        print("\n--- one byte changed, size UNCHANGED (4096 bytes either side) ---\n")
        rc_red = run(["--check"])

        print("\nACCEPTANCE:")
        print(f"  build                                    rc={rc_build} (expect 0)")
        print(f"  check on unchanged bytes                 rc={rc_green} (expect 0)")
        print(f"  check after a SAME-SIZE byte change      rc={rc_red} (expect 1, entry named)")
        ok = rc_build == 0 and rc_green == 0 and rc_red == 1
        print("  RESULT:", "PASS - the rail sees a same-size content change (BUG-455 closed)" if ok
              else "FAIL - the same-size change is still invisible")
        return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
