#!/usr/bin/env python3
"""reconcile_census_to_store.py — join the source-quality census onto downstream artifacts (T-383 gate).

PURPOSE
-------
`scripts/source_quality_census.py` scores every source `.md` as STUB / SCRAMBLED / DIRTY / CLEAN.
Downstream artifacts (S1.5 clusters, S2 FBs, S6 rows) record `source_books` names that may carry
archive/piracy suffixes or a leading ordinal, so a naive basename join produces a large FALSE
"unmatched" population. This script folds BOTH sides through the same declared normalization
(config/source_quality_census.yaml -> reconcile.book_key_strip, C12) and reports, per artifact
population, how many rows are drawn from a source of each class and — the number the T-383 gate
needs — how many rows are drawn from a MATERIALLY CORRUPTED source (STUB or SCRAMBLED).

WHY THIS EXISTS (measured 2026-11-14)
-------------------------------------
The S2 lane's own output shows corruption is INVISIBLE IN YIELD: ALL-SCRAMBLED clusters produced
FBs at 86.6% vs CLEAN at 88.2% (null rate 9.0% vs 7.0%). A scrambled two-column source therefore
yields plausible-looking principles at the same rate as clean text, so yield cannot be used as a
quality signal and the gold set MUST be source-quality gated before any labelling. This script
produces that gate mechanically instead of by recollection.

CONTRACT
--------
- READ-ONLY. Loads no model (BUG-1181), costs nothing (C1). Pure stdlib + PyYAML.
- Every threshold/pattern is config-declared (C12); the script holds no literals.
- The report is written crash-safe (tempfile -> fsync -> os.replace, C6) with --write.
- Exit 0 on success; the report carries a digest so a later run can detect drift.

USAGE
-----
    python3 scripts/reconcile_census_to_store.py              # print the summary (no write)
    python3 scripts/reconcile_census_to_store.py --write      # write the JSON report
    python3 scripts/reconcile_census_to_store.py --selftest   # known-answer control, no I/O
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import tempfile
from pathlib import Path
from typing import Any

import yaml

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
_CFG_PATH = _PROJECT_ROOT / "config" / "source_quality_census.yaml"


def _load_cfg() -> dict[str, Any]:
    """Load and minimally validate the census+reconcile config."""
    with open(_CFG_PATH, encoding="utf-8") as f:
        cfg: dict[str, Any] = yaml.safe_load(f)
    for key in ("report", "reconcile"):
        if key not in cfg:
            raise SystemExit(f"FAIL: {_CFG_PATH.name} missing required top-level '{key}'")
    rec = cfg["reconcile"]
    for key in ("class_order", "book_key_strip", "book_key_collapse_ws", "materially_corrupted", "populations", "report"):
        if key not in rec:
            raise SystemExit(f"FAIL: reconcile block missing '{key}'")
    return cfg


def _make_folder(strip_patterns: list[str], collapse_ws: str) -> Any:
    """Build the book-key normalization from config patterns (strip rules replace with ""; last
    step collapses whitespace to `collapse_ws`). All rules come from config (C12)."""
    compiled = [re.compile(p) for p in strip_patterns]
    ws_run = re.compile(r"\s+")

    def fold(name: str) -> str:
        """Fold a source_books entry to the same key the census keys its .md basename on."""
        out = os.path.basename(name or "")
        for pat in compiled:
            out = pat.sub("", out)
        out = ws_run.sub(collapse_ws, out)
        return out.strip().lower()

    return fold


def _load_census_classes(cfg: dict[str, Any], fold: Any) -> dict[str, str]:
    """Load census JSONL into {folded_basename: class}. Raw basename is also keyed as a fallback."""
    path = (_PROJECT_ROOT / cfg["report"]["path"]).resolve()
    if not path.exists():
        raise SystemExit(f"FAIL: census report not found: {path} (run source_quality_census.py --write)")
    classes: dict[str, str] = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            rec = json.loads(line)
            base = os.path.basename(rec["rel_path"])
            classes[fold(base)] = rec["class"]
            classes.setdefault(base, rec["class"])  # raw fallback for exact-name artifacts
    return classes


def _worst_class(names: list[str], classes: dict[str, str], fold: Any, order: list[str]) -> str:
    """Return the worst source class present among an artifact row's source_books (order = precedence)."""
    found = {classes[fold(n)] for n in names if fold(n) in classes}
    for cls in order:
        if cls in found:
            return cls
    return "UNMATCHED"


def _all_source_corrupt(names: list[str], classes: dict[str, str], fold: Any,
                        corrupted_set: set[str]) -> bool:
    """True when EVERY resolved source is materially corrupt — the SAME set predicate the S4 gate uses.

    WHY THIS IS A SEPARATE MEASURE FROM _worst_class. _worst_class answers "how bad is the worst page in
    this bundle" and is descriptive. Certifiability asks "can ANY of this bundle's sources certify a
    claim" and is a decision. A bundle with one scrambled chapter and three clean books is SCRAMBLED by
    _worst_class and CERTIFIABLE by the predicate. Reporting only the first as "corrupted" overstated the
    uncertifiable population by 2.3x on the live S2 checkpoint (307 vs 134 held, 2026-11-14) — the same
    false-corruption class of error that mislabelled cluster_25732_s20 and cluster_34012_s32. Both numbers
    are therefore reported, labelled distinctly, and only the predicate may gate.
    """
    resolved = {classes[fold(n)] for n in names if fold(n) in classes}
    return bool(resolved) and all(cls in corrupted_set for cls in resolved)


def _iter_artifact(path: Path, books_field: str, flt: dict[str, Any]) -> Any:
    """Yield (id, names) for each artifact row that passes the declared filter."""
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            rec = json.loads(line)
            if all(rec.get(k) == v for k, v in flt.items()):
                yield rec.get(books_field) or []


def reconcile(cfg: dict[str, Any]) -> dict[str, Any]:
    """Reconcile every declared population against the census and return the report dict."""
    rec = cfg["reconcile"]
    fold = _make_folder(rec["book_key_strip"], rec["book_key_collapse_ws"])
    order = rec["class_order"]
    corrupted_set = set(rec["materially_corrupted"])
    classes = _load_census_classes(cfg, fold)

    report: dict[str, Any] = {
        "schema": "T-383 census reconciliation v1",
        "census": {
            "path": cfg["report"]["path"],
            "distinct_keys": len(classes),
        },
        "materially_corrupted": list(rec["materially_corrupted"]),
        "populations": {},
    }

    for pop in rec["populations"]:
        art_path = (_PROJECT_ROOT / pop["path"]).resolve()
        if not art_path.exists():
            report["populations"][pop["name"]] = {"status": "ABSENT", "path": pop["path"]}
            continue
        counts: dict[str, int] = {}
        total = 0
        corrupted = 0
        uncertifiable = 0
        for names in _iter_artifact(art_path, pop["books_field"], pop.get("filter") or {}):
            total += 1
            cls = _worst_class(names, classes, fold, order)
            counts[cls] = counts.get(cls, 0) + 1
            if cls in corrupted_set:
                corrupted += 1          # descriptive: the worst page is corrupt
            if _all_source_corrupt(names, classes, fold, corrupted_set):
                uncertifiable += 1      # decision: no source can certify a claim
        report["populations"][pop["name"]] = {
            "path": pop["path"],
            "id_field": pop["id_field"],
            "filter": pop.get("filter") or {},
            "total": total,
            "by_class": counts,
            "worst_class_corrupt_source": corrupted,
            "worst_class_corrupt_share": round(corrupted / total, 4) if total else 0.0,
            "corrupted_source": corrupted,          # kept for older receipts; same value as above
            "corrupted_share": round(corrupted / total, 4) if total else 0.0,
            "usable_denominator": total - corrupted,
            "all_source_corrupt": uncertifiable,
            "all_source_corrupt_share": round(uncertifiable / total, 4) if total else 0.0,
            "decidable_denominator": total - uncertifiable,
        }

    body = json.dumps(report, sort_keys=True, indent=2)
    report["digest"] = hashlib.sha256(body.encode("utf-8")).hexdigest()[:16]
    return report


def _write_report(report: dict[str, Any], cfg: dict[str, Any]) -> Path:
    """Write the report crash-safe (C6): tempfile -> fsync -> os.replace."""
    out = (_PROJECT_ROOT / cfg["reconcile"]["report"]["path"]).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(report, sort_keys=True, indent=2) + "\n"
    fd, tmp = tempfile.mkstemp(dir=out.parent, prefix=out.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(payload)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, out)
    except Exception:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise
    # R5 finding, fixed 2026-11-15 (BUG-1199-class). tempfile -> fsync -> os.replace is ATOMIC but not VERIFIED:
    # a short or truncated write is indistinguishable from success, and this report is the only record of what the
    # reconcile concluded. `scripts/lib/write_guard.write_document` is the repo's verified helper, but it requires a
    # whole-document declaration for this path (D-401) - so the reviewer's stated alternative applies: read the
    # bytes back and compare. Fail closed (C16), never print "wrote <path>" over bytes nobody read.
    written = out.read_bytes()
    expected = payload.encode("utf-8")
    if written != expected:
        raise SystemExit(
            f"FAIL-CLOSED (C16): {out} holds {len(written)} bytes but {len(expected)} were written - "
            "the report is NOT trustworthy and must not be read"
        )
    return out


def _selftest() -> None:
    """Known-answer control for the fold + worst-class logic (no file I/O)."""
    order = ["STUB", "SCRAMBLED", "DIRTY", "CLEAN"]
    fold = _make_folder(
        [
            r"(?i)\.md$",
            r"(?i)\s*\((?:z-library|1lib|z-lib)[^)]*\)",
            r"(?i)\s*[-–—]+\s*(?:Anna.?s Archive|libgen[^)]*)$",
            r"\s*\[[^\]]*\]\s*$",
            r"^\s*\d+[-_]\s*",
        ],
        " ",
    )
    # A store-style long name and a census-style short name must fold to the SAME key.
    store = "365 habits of successful graphic designers insider secrets from top designers on working smart and staying creative (Laurel Saville).md"
    census = "365 habits of successful graphic designers  insider secrets from top designers on working smart and staying creative (Laurel Saville) (z-library.sk, 1lib.sk, z-lib.sk).md"
    assert fold(store) == fold(census), f"fold mismatch:\n {fold(store)!r}\n {fold(census)!r}"

    classes = {
        fold(store): "SCRAMBLED",
        "clean book": "CLEAN",
        "dirty book": "DIRTY",
    }
    # worst-class precedence: a cluster mixing a clean and a scrambled source is SCRAMBLED.
    got = _worst_class([store, "clean book"], classes, fold, order)
    assert got == "SCRAMBLED", f"expected SCRAMBLED, got {got}"
    # a fully unknown row is UNMATCHED, never silently CLEAN.
    # The two measures MUST disagree on a mixed bundle - that is the whole point of reporting both.
    mixed = [store, "clean book"]
    assert _worst_class(mixed, classes, fold, order) == "SCRAMBLED"
    assert _all_source_corrupt(mixed, classes, fold, {"SCRAMBLED", "STUB"}) is False
    # ...and agree when nothing else resolves
    assert _all_source_corrupt([store], classes, fold, {"SCRAMBLED", "STUB"}) is True
    assert _all_source_corrupt([store, "dirty book"], classes, fold, {"SCRAMBLED", "STUB"}) is False
    # an unresolved name is NOT corruption (D-2957)
    assert _all_source_corrupt(["nope"], classes, fold, {"SCRAMBLED", "STUB"}) is False
    assert _all_source_corrupt([], classes, fold, {"SCRAMBLED", "STUB"}) is False
    assert _worst_class(["nope"], classes, fold, order) == "UNMATCHED"
    # a single clean row is CLEAN.
    assert _worst_class(["clean book"], classes, fold, order) == "CLEAN"
    print("selftest PASS")


def main(argv: list[str] | None = None) -> int:
    """CLI entry: --write emits the report, otherwise print the summary."""
    ap = argparse.ArgumentParser(description="Reconcile source-quality census onto artifacts (T-383 gate)")
    ap.add_argument("--write", action="store_true", help="write the JSON report crash-safe")
    ap.add_argument("--selftest", action="store_true", help="run known-answer control, no I/O")
    args = ap.parse_args(argv)

    if args.selftest:
        _selftest()
        return 0

    cfg = _load_cfg()
    report = reconcile(cfg)
    for name, pop in report["populations"].items():
        if pop.get("status") == "ABSENT":
            print(f"{name}: ABSENT ({pop['path']})")
            continue
        print(
            f"{name}: total={pop['total']} "
            f"worst_class_corrupt={pop['worst_class_corrupt_source']} ({pop['worst_class_corrupt_share']:.1%}) "
            f"ALL_source_corrupt={pop['all_source_corrupt']} ({pop['all_source_corrupt_share']:.1%}) "
            f"decidable_denominator={pop['decidable_denominator']} by_class={pop['by_class']}"
        )
    print(f"DIGEST {report['digest']}")
    if args.write:
        out = _write_report(report, cfg)
        print(f"wrote {out.relative_to(_PROJECT_ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
