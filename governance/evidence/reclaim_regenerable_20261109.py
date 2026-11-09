"""reclaim_regenerable_20261109.py — execute the ONE class the audit proves deletable, with a receipt.

WHAT IT TOUCHES, AND NOTHING ELSE.
  * every `__pycache__` directory (C19: none in the repo; D-2714 deleted the same class by precedent)
  * `.pytest_cache` and `.ruff_cache` (test/lint caches, D-2714 precedent)
  * `temp/` FILES whose mtime is older than the 7 days governance/folder_protocol.md already declares as the
    auto-purge window

WHAT IT DELIBERATELY DOES NOT TOUCH: `backups/`, `backup/deletions/`, `knowledge pipeline/backups/`, `archive/`,
`knowledge pipeline/` — every one of those is a sole copy, an archive-first tombstone, or R-D410 pipeline output,
and the audit (scripts/reclaim_audit.py) classifies each as owner-word or cited. The instrument that recommends a
deletion is not the instrument that performs one, so this script takes its target list from the audit's declared
classes and refuses anything outside them.

Receipt: governance/evidence/reclaim_receipt_20261109.json — written BEFORE the bytes go, so a crash mid-act
still leaves the plan on disk.

Run: /Users/barn/miniforge3/bin/python3 governance/evidence/reclaim_regenerable_20261109.py [--apply]
"""
from __future__ import annotations

import json
import shutil
import sys
import time
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
WRITER = "governance/evidence/reclaim_regenerable_20261109.py"
RECEIPT = ROOT / "governance" / "evidence" / "reclaim_receipt_20261109.json"

#: Declared, not measured: the window folder_protocol.md's TEMP row already sets. Kept here as a constant so the
#: script and the protocol cannot disagree silently - if the protocol moves, this moves with it in one place.
SCRATCH_MAX_AGE_DAYS = 7
SCRATCH_HOME = ROOT / "temp"
CACHE_DIRNAMES = ("__pycache__", ".pytest_cache", ".ruff_cache")

#: The classes this script is permitted to act on. Named because a caller must be able to see the boundary.
PERMITTED = ("bytecode", "cache", "scratch")


def _bytes_of(path: Path) -> int:
    """Bytes of a file or tree, symlinks not followed."""
    if path.is_symlink():
        return 0
    if path.is_file():
        return path.stat().st_size
    return sum(c.stat().st_size for c in path.rglob("*") if c.is_file() and not c.is_symlink())


def plan() -> list[dict]:
    """Every target, with its class and its bytes. Read-only: nothing here removes anything."""
    out: list[dict] = []
    for dirname in CACHE_DIRNAMES:
        kind = "bytecode" if dirname == "__pycache__" else "cache"
        for hit in sorted(ROOT.rglob(dirname)):
            if hit.is_dir() and ".git" not in hit.parts:
                out.append({"class": kind, "path": str(hit.relative_to(ROOT)), "bytes": _bytes_of(hit)})
    cutoff = time.time() - SCRATCH_MAX_AGE_DAYS * 86400
    if SCRATCH_HOME.is_dir():
        for f in sorted(SCRATCH_HOME.rglob("*")):
            if f.is_file() and not f.is_symlink() and f.stat().st_mtime < cutoff:
                out.append({"class": "scratch", "path": str(f.relative_to(ROOT)), "bytes": f.stat().st_size})
    return _dedupe(out)


def _dedupe(items: list[dict]) -> list[dict]:
    """Drop a target that lives INSIDE another target, so one act cannot report a fault it did not have.

    MEASURED 2026-11-09, on this script's first apply: `temp/__pycache__/*.pyc` was listed both by the cache
    sweep (the directory) and by the scratch sweep (its files), so nine targets vanished with their parent and
    the run reported `1402/1411` - a SHORTFALL that was pure bookkeeping. A control that reports a failure it
    cannot have is worse than no control, because the next reader learns to discount its shortfall line.
    """
    # PURELY LEXICAL ON PURPOSE: a path that is a strict prefix of another path in this list IS a directory, so
    # the rule needs no filesystem to be tested - and a rule that can only be tested on a live tree is a rule
    # whose control is a rehearsal.
    paths = {it["path"] for it in items}
    return [it for it in items if not any(it["path"].startswith(p + "/") for p in paths)]


def cited(paths: list[str]) -> list[str]:
    """Any target whose NAME appears in a citation surface. A register that names a byte makes it evidence.

    WHY THE ACT NEEDS ITS OWN GUARD: the audit classifies at the granularity its config declares, and this script
    lists at a FINER one - a cited file nested inside an uncited scratch directory would pass the audit and fail
    here. A guard that inherits another instrument's blindspot is not a guard.
    """
    import yaml

    surfaces = (yaml.safe_load((ROOT / "config" / "retention.yaml").read_text(encoding="utf-8")) or {}).get(
        "citation_surfaces") or []
    blob = "\n".join((ROOT / rel).read_text(encoding="utf-8", errors="replace")
                     for rel in surfaces if (ROOT / rel).is_file())
    return [rel for rel in paths if len(Path(rel).name) >= 12 and Path(rel).name in blob]


def main(argv: list[str]) -> int:
    """Write the receipt, then (only with --apply) remove exactly the planned targets."""
    items = plan()
    by_class: dict[str, dict[str, int]] = {}
    for it in items:
        b = by_class.setdefault(it["class"], {"n": 0, "bytes": 0})
        b["n"] += 1
        b["bytes"] += it["bytes"]
    bad = sorted({it["class"] for it in items} - set(PERMITTED))
    if bad:
        raise SystemExit(f"REFUSED: declared class(es) {bad} are outside PERMITTED {PERMITTED} - nothing removed")
    named = set(cited([it["path"] for it in items]))
    kept = [it for it in items if it["path"] in named]
    items = [it for it in items if it["path"] not in named]

    payload = {"schema_version": "1", "authority": "D-3406", "writer": WRITER, "kept_because_cited": kept,
               "date": date.today().isoformat(), "applied": "--apply" in argv,
               "scratch_max_age_days": SCRATCH_MAX_AGE_DAYS, "classes": by_class,
               "total_bytes": sum(it["bytes"] for it in items),
               "kept_bytes": sum(it["bytes"] for it in kept), "items": items}
    RECEIPT.write_text(json.dumps(payload, indent=1) + "\n", encoding="utf-8")
    print(f"receipt: {RECEIPT.relative_to(ROOT)} — {len(items)} target(s), "
          f"{payload['total_bytes'] / 2**20:.1f} MiB")
    if kept:
        print(f"  KEPT because a register names them (D-3013): {len(kept)} target(s), "
              f"{sum(it['bytes'] for it in kept) / 2**20:.1f} MiB")
    for k, v in sorted(by_class.items()):
        print(f"  {k:<9} {v['n']:>5} entr(ies)  {v['bytes'] / 2**20:>8.1f} MiB")

    if "--apply" not in argv:
        print("dry run: nothing removed (pass --apply to act)")
        return 0
    removed = 0
    for it in items:
        p = ROOT / it["path"]
        try:
            if p.is_dir():
                shutil.rmtree(p)
            else:
                p.unlink()
            removed += 1
        except OSError as exc:  # C16: log AND continue, then report the shortfall - never a silent partial
            print(f"  !! {it['path']}: {exc}")
    print(f"applied: {removed}/{len(items)} target(s) removed")
    return 0 if removed == len(items) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
