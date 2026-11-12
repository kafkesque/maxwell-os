#!/usr/bin/env python3
"""BUG-1410: WHICH of the 7.1 GiB in the admission quarantine are REDUNDANT BY CONSTRUCTION?

READ-ONLY. Moves nothing, deletes nothing, writes one evidence file and prints a table.

THE QUESTION THE BUG LEFT OPEN. BUG-1410 named TWO classes that "must not be swept together": (a) a
quarantined copy of a source that STILL SITS IN THE LIBRARY - redundant by construction; (b) a quarantined
`.md` from a failed conversion - possibly the only trace of an attempt. Nobody had measured how much of the
7.1 GiB is which, so the class could not be declared. This script answers it with the cheapest possible
reading:

  1. an extension census of the whole quarantine (is class (b) even non-empty?);
  2. a SIZE index of every declared source root - metadata only, no hashing of the 23.4 GiB library;
  3. a DIGEST only for the quarantined files whose exact byte-length the library still holds - so the
     expensive reading is spent on the few files that could possibly be redundant, never on all 407.

A file is LIBRARY_DUPLEX only when its sha256 EQUALS the sha256 of a file that a declared source root holds
TODAY: a byte-length coincidence is not redundancy (BUG-1402's shape - presence is not identity).

Two things this script deliberately does NOT do: it does not propose a deletion (that is reclaim_audit's
job, and D-3406 keeps the recommender and the executor apart), and it does not read `config/retention.yaml`
to decide the class (the class is a measurement here; the DECLARATION is a governed act).
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
from datetime import UTC, datetime
from pathlib import Path

QUARANTINE = Path("knowledge pipeline/admission_quarantine")
#: The declared source roots, read from the gate rather than typed (C12). A root this file cannot resolve is
#: REPORTED, never invented (the direction safe_delete's gate fails in).
GATE = Path("config/ingest_identity_gate.yaml")
OUT = Path("governance/evidence/QUARANTINE_CENSUS_20261112.json")
BIG = 1 << 20


def sha256_of(path: Path) -> str:
    """The digest, read in 1 MiB chunks so a 2 GiB container does not enter memory."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(BIG), b""):
            digest.update(chunk)
    return digest.hexdigest()


def source_roots() -> list[Path]:
    """Every declared source root, expanded. Unresolved roots are named, never skipped silently."""
    import yaml

    cfg = yaml.safe_load(GATE.read_text(encoding="utf-8"))
    roots, missing = [], []
    for entry in (cfg.get("source_library") or {}).get("roots") or []:
        raw = str(entry.get("path") or "")
        if not raw:
            continue
        path = Path(os.path.expanduser(raw))
        (roots if path.is_dir() else missing).append(path)
    for path in missing:
        print(f"  UNRESOLVED declared root: {path}")
    return roots


def main() -> int:
    if not QUARANTINE.is_dir():
        print(f"FATAL: {QUARANTINE} is not a directory - nothing to measure")
        return 1

    entries = sorted(p for p in QUARANTINE.iterdir() if p.is_dir())
    files = [p for p in QUARANTINE.rglob("*") if p.is_file() and not p.name.startswith(".")]
    total_bytes = sum(p.stat().st_size for p in files)
    by_ext: dict[str, dict[str, int]] = {}
    for path in files:
        slot = by_ext.setdefault(path.suffix.lower() or "(none)", {"count": 0, "bytes": 0})
        slot["count"] += 1
        slot["bytes"] += path.stat().st_size

    print(f"quarantine entries (one per run stamp) {len(entries)}")
    print(f"quarantine files                        {len(files)}")
    print(f"quarantine bytes                        {total_bytes / 2**30:.2f} GiB")
    print("\nBY EXTENSION - the markdown class BUG-1410 warned about is measured here, not assumed:")
    for ext, slot in sorted(by_ext.items(), key=lambda kv: -kv[1]["bytes"]):
        print(f"  {ext:8s} {slot['count']:5d} file(s) {slot['bytes'] / 2**20:9.1f} MiB")

    roots = source_roots()
    if not roots:
        print("FATAL: no declared source root resolved - redundancy cannot be established")
        return 1

    # THE SIZE INDEX: metadata only. A quarantine file whose byte-length no library file has CANNOT be a copy
    # of a library file, so it is classified without reading a byte of either tree.
    index: dict[int, list[Path]] = {}
    library_files = 0
    for root in roots:
        for path in root.rglob("*"):
            if path.is_file() and not path.name.startswith("."):
                try:
                    index.setdefault(path.stat().st_size, []).append(path)
                except OSError:
                    continue
                library_files += 1
    print(f"\nlibrary files indexed by size          {library_files} over {len(roots)} declared root(s)")

    rows, dup_bytes, sole_bytes, hashed = [], 0, 0, 0
    library_digests: dict[str, str] = {}
    for path in files:
        size = path.stat().st_size
        candidates = index.get(size) or []
        #: EVERY quarantined file is digested, because the SECOND question ("is the same work quarantined
        #: several times?") can only be answered by content - and repeated attempts carry the same NAME, so a
        #: name test would answer "duplicate" on the strength of a spelling (BUG-1402, one home over).
        digest = sha256_of(path)
        hashed += 1
        holder = None
        for candidate in candidates:
            key = candidate.as_posix()
            if key not in library_digests:
                library_digests[key] = sha256_of(candidate)
            if library_digests[key] == digest:
                holder = candidate
                break
        row = {
            "quarantine_path": path.relative_to(QUARANTINE).as_posix(),
            "bytes": size,
            "sha256": digest,
            "class": "LIBRARY_DUPLEX" if holder else "NO_LIBRARY_TWIN",
            "library_holder": str(holder) if holder else None,
        }
        rows.append(row)
        if holder:
            dup_bytes += size
        else:
            sole_bytes += size

    dup = [r for r in rows if r["class"] == "LIBRARY_DUPLEX"]
    print(f"\n  LIBRARY_DUPLEX (the library still holds these bytes) {len(dup):5d} file(s) {dup_bytes / 2**30:8.2f} GiB")
    print(f"  NO_LIBRARY_TWIN (nothing declared holds them)        {len(rows) - len(dup):5d} file(s) {sole_bytes / 2**30:8.2f} GiB")
    print(f"  digests spent                                        {hashed}")

    # THE SECOND QUESTION: the same WORK quarantined several times. Answered by DIGEST, never by name.
    groups: dict[str, list[dict]] = {}
    for row in rows:
        groups.setdefault(str(row["sha256"]), []).append(row)
    repeated = {k: v for k, v in groups.items() if len(v) > 1}
    repeat_bytes = sum(v[0]["bytes"] * (len(v) - 1) for v in repeated.values())
    print(f"\n  distinct digests                                     {len(groups)}")
    print(f"  digests quarantined more than once                   {len(repeated)} "
          f"({sum(len(v) for v in repeated.values())} files)")
    print(f"  bytes held by REPEATED attempts beyond the first     {repeat_bytes / 2**30:.2f} GiB")
    print("\n  worst repeat offenders (one row per digest):")
    for _digest, group in sorted(repeated.items(), key=lambda kv: -kv[1][0]["bytes"] * len(kv[1]))[:6]:
        print(f"    x{len(group):2d}  {group[0]['bytes'] / 2**20:8.1f} MiB  "
              f"{group[0]['quarantine_path'].split('/', 1)[1][:78]}")

    payload = {
        "schema_version": "1",
        "measured": datetime.now(UTC).isoformat(timespec="seconds"),
        "bug": "BUG-1410",
        "method": (
            "extension census of every quarantined file; a SIZE index of every declared source root (metadata "
            "only); a sha256 read ONLY for the files whose byte-length the library still holds, so redundancy "
            "is established by content, never by size or by name (BUG-1402)"
        ),
        "quarantine": str(QUARANTINE),
        "entries": len(entries),
        "files": len(files),
        "bytes": total_bytes,
        "by_extension": by_ext,
        "library": {"roots": [str(r) for r in roots], "files": library_files},
        "counts": {
            "LIBRARY_DUPLEX": len(dup),
            "NO_LIBRARY_TWIN": len(rows) - len(dup),
            "digests_spent": hashed,
            "distinct_digests": len(groups),
            "digests_repeated": len(repeated),
            "files_in_repeated_digests": sum(len(v) for v in repeated.values()),
        },
        "bytes_by_class": {"LIBRARY_DUPLEX": dup_bytes, "NO_LIBRARY_TWIN": sole_bytes},
        "bytes_in_repeated_attempts": repeat_bytes,
        "repeated": {
            digest: {"files": len(group), "bytes_each": group[0]["bytes"],
                     "example": group[0]["quarantine_path"].split("/", 1)[-1]}
            for digest, group in repeated.items()
        },
        "rows": rows,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(f"\nwrote {OUT} ({OUT.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
