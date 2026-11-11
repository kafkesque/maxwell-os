#!/usr/bin/env python3
"""measure_corpus_identity.py — the conversion worklist in BYTES, not in names (D-3407/D-3443).

WHY THIS EXISTS. `pipeline/status.py::measure_funnel` reports the library in FILES and every join in NAMES,
because a name is the only identity two registers share today - and BUG-1397 measured what that costs: a stem join
counted 809 already-converted sources as unconverted because 940 of 1,365 stage-0 records re-emitted an .md this
pipeline had already written. Before spending the wall clock of a thousand conversions, ask the question in the
unit that cannot lie: does the LIBRARY hold a file whose BYTES are already a converted source, or another copy of
a file it already holds?

THE THREE REGISTERS, each read in its own unit:
  LIBRARY  every source file under the configured roots (config/pipeline_config.yaml#source_epub_dir/#source_pdf_dir,
           the funnel's own enumeration and format list - never a second copy of either).
  BESIDE   every source file kept in the corpus folder beside its .md artefact. This is the pre-door era's ONLY
           content trace: a conversion record's `sha256` describes its OUTPUT .md, and the ingest door (which does
           carry `source_sha256`) was built after those conversions ran.
  DOOR     governance/evidence/ADMISSION_APPLIED_*.jsonl, whose `applied` rows carry `source_sha256`.

WHAT IT REPORTS, and each number in its own unit:
  * distinct BYTES in the library, and how many FILES share one byte-set (the duplicate work-pairs);
  * how many library bytes are already converted, proven by content (beside / door), and how many are not.

MEASURED 2026-11-11 (first live run): 1,281 library files carrying 1,256 distinct digests - 25 digest(s) held by 50
files, i.e. 25 books the library holds TWICE under two names; 445 files kept beside their artefacts (445 distinct);
1,096 library bytes converted by nothing on this host. The corpus pass is therefore 1,256 conversions, not 1,281 -
and the difference is not cosmetic: a per-FILE pass converts 25 books twice, producing two artefacts for one text
and handing BUG-780's work-pair shape back to the store.

READ-ONLY, and nothing here is a declaration: the numbers are a READING of bytes that change whenever a book
arrives. It writes no register and keeps no receipt, because a re-take costs ~22 s and a STALE identity file would
be a new drift source - the one thing a census of identities must never become.

USAGE
    python3 scripts/measure_corpus_identity.py               # the table, and where the rows came from
    python3 scripts/measure_corpus_identity.py --selftest    # known-answer controls (no books, no network)

THE ROWS ARE AN API, NOT A FILE. `census(library, beside, door)` returns every row ({path, sha256, size}), so the
conversion pass imports it and a caller who wants a receipt writes one through `scripts/lib/write_guard.py` - the
tree's ONE crash-safe writer (C6/C21). A private `write_text` here would be a second home for that rule, which is
what R5 refused on 2026-11-11 (twice: once for the bare write, once for a local helper re-implementing it).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import sys
import tempfile
import time

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "pipeline"))

import status  # noqa: E402  (the funnel's OWN roots, format list and corpus folder - one home, no second copy)

#: 1 MiB blocks: a 300 MB pdf never enters memory, and the block size is a read detail rather than a policy.
BLOCK = 1 << 20


def sha256_of(path: pathlib.Path) -> str:
    """The content digest of ONE file, streamed."""
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(BLOCK), b""):
            h.update(block)
    return h.hexdigest()


def enumerate_sources(base: pathlib.Path) -> list[pathlib.Path]:
    """Every file under `base` whose suffix is a DECLARED source format (status.SOURCE_FORMATS, never a copy)."""
    if not base.exists():
        return []
    return sorted(p for p in base.rglob("*") if p.is_file() and p.suffix.lower() in status.SOURCE_FORMATS)


def door_digests(root: pathlib.Path) -> set[str]:
    """The `source_sha256` of every APPLIED admission row - the door's own content identity for a source."""
    out: set[str] = set()
    for f in sorted(root.glob("governance/evidence/ADMISSION_APPLIED_*.jsonl")):
        try:
            text = f.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        for line in text.splitlines():
            if not line.strip():
                continue
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(rec, dict) and rec.get("state") == "applied" and rec.get("source_sha256"):
                out.add(str(rec["source_sha256"]))
    return out


def census(library: list[pathlib.Path], beside: list[pathlib.Path], door: set[str]) -> dict:
    """The three joins, pure over the three populations so a control can drive it without a filesystem."""
    lib_rows = [{"path": str(p), "sha256": sha256_of(p), "size": p.stat().st_size} for p in library]
    bes_rows = [{"path": str(p), "sha256": sha256_of(p), "size": p.stat().st_size} for p in beside]

    def by_digest(rows: list[dict]) -> dict[str, list[str]]:
        out: dict[str, list[str]] = {}
        for r in rows:
            out.setdefault(r["sha256"], []).append(r["path"])
        return out

    lib_d, bes_d = by_digest(lib_rows), by_digest(bes_rows)
    matched_beside = [d for d in lib_d if d in bes_d]
    matched_door = [d for d in lib_d if d in door]
    converted = set(matched_beside) | set(matched_door)
    duplicates = {d: ps for d, ps in lib_d.items() if len(ps) > 1}
    return {
        "library_files": len(library),
        "library_distinct_digests": len(lib_d),
        "beside_files": len(beside),
        "beside_distinct_digests": len(bes_d),
        "door_applied_digests": len(door),
        "library_converted_beside": len(matched_beside),
        "library_converted_door": len(matched_door),
        "library_converted_any": len(converted),
        "library_never_converted": len(lib_d) - len(converted),
        "duplicate_digests": len(duplicates),
        "duplicate_files": sum(len(v) for v in duplicates.values()),
        "rows": {"library": lib_rows, "beside": bes_rows},
    }


def report(res: dict) -> None:
    """The table, every line carrying its own unit (BUG-1397's shape)."""
    print(f"library files                {res['library_files']:>6}   files on disk")
    print(f"library DISTINCT bytes       {res['library_distinct_digests']:>6}   digests")
    print(f"duplicate work-pairs         {res['duplicate_digests']:>6}   digest(s) held by "
          f"{res['duplicate_files']} file(s) - one text, two names")
    print(f"kept beside their artefacts  {res['beside_files']:>6}   files ({res['beside_distinct_digests']} digests)")
    print(f"admitted by the door         {res['door_applied_digests']:>6}   source digest(s) on record")
    print(f"library ALREADY converted    {res['library_converted_any']:>6}   distinct bytes "
          f"(beside {res['library_converted_beside']} / door {res['library_converted_door']})")
    print(f"THE WORKLIST, in bytes       {res['library_never_converted']:>6}   distinct library bytes "
          "converted by nothing on this host")


def selftest() -> int:
    """Known answers over a TemporaryDirectory: no books, no network, no git."""
    fails = 0

    def check(label: str, cond: bool, detail: str = "") -> None:
        nonlocal fails
        if not cond:
            fails += 1
            print(f"  !! FAIL {label}{(' - ' + detail) if detail else ''}")

    with tempfile.TemporaryDirectory() as td:
        base = pathlib.Path(td)
        (base / "L").mkdir()
        (base / "C").mkdir()
        (base / "L" / "one.epub").write_bytes(b"same bytes")
        (base / "L" / "one-copy.pdf").write_bytes(b"same bytes")       # ONE text, two names
        (base / "L" / "two.epub").write_bytes(b"other bytes")
        (base / "L" / "notes.txt").write_bytes(b"a source format")     # .txt IS a declared source format
        (base / "C" / "converted.epub").write_bytes(b"other bytes")    # beside an artefact: the same book
        lib = enumerate_sources(base / "L")
        bes = enumerate_sources(base / "C")
        check("enumerate_sources reads the DECLARED formats only (.txt IS one)", len(lib) == 4, f"got {len(lib)}")
        res = census(lib, bes, set())
        check("two files with ONE byte-set are ONE digest", res["library_distinct_digests"] == 3,
              f"got {res['library_distinct_digests']}")
        check("the duplicate pair is REPORTED, not silently collapsed", res["duplicate_digests"] == 1,
              f"got {res['duplicate_digests']}")
        check("a copy beside an artefact proves conversion BY CONTENT, not by name",
              res["library_converted_beside"] == 1, f"got {res['library_converted_beside']}")
        check("the worklist is BYTES: 3 digests, 1 converted -> 2",
              res["library_never_converted"] == 2, f"got {res['library_never_converted']}")
        #: BOTH DIRECTIONS on the door join. The exact digest the door holds must MATCH, and a NEAR MISS must not:
        #: a join loose enough to match a prefix is the name-based fuzzy join that BUG-1397 measured (a stem matched
        #: 809 unconverted sources to converted artefacts), and it would understate the worklist in silence.
        exact = hashlib.sha256(b"other bytes").hexdigest()
        hit = census(lib, [], {exact})
        near = census(lib, [], {exact[:-1], exact.upper()})
        check("the door's OWN digest counts as converted", hit["library_converted_any"] == 1,
              f"got {hit['library_converted_any']}")
        check("a near miss (prefix or upper-case) matches NOTHING - the join is exact, never fuzzy",
              near["library_converted_any"] == 0, f"got {near['library_converted_any']}")
    print(f"measure-corpus-identity --selftest: {7 - fails}/7 known answers")
    return 0 if fails == 0 else 1


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description="The conversion worklist in bytes (read-only).")
    ap.add_argument("--selftest", action="store_true", help="known-answer controls")
    args = ap.parse_args(argv)
    if args.selftest:
        return selftest()

    started = time.time()
    library: list[pathlib.Path] = []
    for root in (pathlib.Path(status.SOURCE_EPUB_DIR), pathlib.Path(status.SOURCE_PDF_DIR)):
        library.extend(enumerate_sources(root))
    beside = enumerate_sources(pathlib.Path(status.BOOKS_DIR))
    res = census(library, beside, door_digests(ROOT))
    report(res)
    print(f"  measured in {time.time() - started:.0f}s; roots {status.SOURCE_EPUB_DIR}, {status.SOURCE_PDF_DIR}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
