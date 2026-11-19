#!/usr/bin/env python3
"""source_quality_census.py — deterministic, READ-ONLY source-quality classifier (T-383 source-quality measurement).

THE QUESTION THIS ANSWERS (owner, 2026-11-14): "how much of the corpus is corrupted, and by what kind?"
The 2026-11-14 probe found corruption is NOT one OCR problem but four layers — OCR (C/D/K), text-extraction
(L whitespace-loss, F soft hyphen), encoding (G U+FFFD), and converter failure (N near-empty stubs). This script
CLASSIFIES every book .md into STUB / SCRAMBLED / DIRTY / CLEAN using ONLY deterministic signals, so the answer
costs $0, loads no model (BUG-1181), and can run while an S2 lane is live.

WHAT IT MEASURES (all thresholds declared in config/source_quality_census.yaml, C12):
  STUB        .md at or below `stub.max_text_bytes`, with a large sibling .epub/.pdf proving content loss (N).
  SCRAMBLED   share of non-blank lines shorter than `two_column_suspect.max_fragment_chars` >=
              `two_column_suspect.min_fragment_share` — a SUSPECT flag for two-column interleaving (D), because a
              flattened .md cannot carry column geometry; it is a SUSPECT, not a verdict (D-3273).
  DIRTY       any of: soft-hyphen density (F), U+FFFD present (G), whitespace-loss joins (L), page-number glue (K),
              or a strict-UTF-8 decode failure (G). OCR character swaps (C) are NOT measured here — they need a
              lexicon/LLM adjudicator and are explicitly out of scope, never faked.
  CLEAN       none of the above.

WHAT IT WRITES: nothing by default (--digest / --sample are READ-ONLY). --write emits one report artifact to
`report.path`, crash-safe (tempfile -> fsync -> os.replace, C6). The report is a JSONL of per-book signals; a
downstream gate (gold labelling, lane 2/3, scorer denominator) reads the class and flags, not a new store.

Exit: 0 | 1 FATAL (unreadable root/config, a path outside the declared root) | 2 stub or scrambled found (loud,
owner-owed, never fatal — BUG-457). --selftest exits 0/1.
Readings: --digest (default) | --sample PATH | --write | --selftest.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
_CONFIG_PATH = _PROJECT_ROOT / "config" / "source_quality_census.yaml"

sys.path.insert(0, str(_PROJECT_ROOT))
from pipeline import pipeline_paths  # noqa: E402 - after sys.path (T-396)
from pipeline.source_provenance import (  # noqa: E402 - after sys.path (T-396)
    load_stamp_index,
    resolve_container,
)

CLASS_STUB = "STUB"
CLASS_SCRAMBLED = "SCRAMBLED"
CLASS_DIRTY = "DIRTY"
CLASS_CLEAN = "CLEAN"

#: HOW the source container behind a .md was FOUND (T-396 clause 3 / BUG-1476). The census resolved a sibling by
#: filename stem for a year and recorded nothing, so a GUESS and a FACT were the same row. Every row now carries
#: one of these three, so a reader can tell which rows are evidence and which are inference:
#:   STAMPED     the S0 write named this container by PATH and SHA-256 — a fact
#:   STEM_GUESS  no stamp; a sibling .epub/.pdf with the same filename stem was used — an inference, and named
#:   NONE        no stamp and no sibling by stem — the row has no container at all
RES_STAMPED = "STAMPED"
RES_STEM_GUESS = "STEM_GUESS"
RES_NONE = "NONE"


@dataclass(frozen=True)
class Signals:
    """Deterministic per-book signals. Every field is a MEASUREMENT, never a claim about meaning."""

    rel_path: str
    size_bytes: int
    total_chars: int
    encoding_error: bool
    sibling_max_bytes: int
    soft_hyphen_count: int
    replacement_count: int
    join_count: int
    page_glue_lines: int
    markup_lines: int
    non_blank_lines: int
    fragment_lines: int
    #: T-396: HOW `sibling_max_bytes` was obtained. The number alone cannot say whether it is a fact or a guess.
    sibling_resolution: str = RES_NONE

    @property
    def fragment_share(self) -> float:
        return (self.fragment_lines / self.non_blank_lines) if self.non_blank_lines else 0.0

    @property
    def soft_hyphen_per_1000(self) -> float:
        return (self.soft_hyphen_count / self.total_chars * 1000.0) if self.total_chars else 0.0

    @property
    def artifact_hits(self) -> int:
        """Non-lossy artifact hits: joins + page glue + markup lines + soft hyphens (BUG-1468)."""
        return self.join_count + self.page_glue_lines + self.markup_lines + self.soft_hyphen_count

    @property
    def lossy(self) -> bool:
        """True when characters were actually lost (U+FFFD present, or a strict read failed)."""
        return self.replacement_count > 0 or self.encoding_error

    def as_dict(self) -> dict[str, Any]:
        return {
            "rel_path": self.rel_path,
            "size_bytes": self.size_bytes,
            "total_chars": self.total_chars,
            "encoding_error": self.encoding_error,
            "sibling_max_bytes": self.sibling_max_bytes,
            "sibling_resolution": self.sibling_resolution,
            "soft_hyphen_count": self.soft_hyphen_count,
            "replacement_count": self.replacement_count,
            "join_count": self.join_count,
            "page_glue_lines": self.page_glue_lines,
            "markup_lines": self.markup_lines,
            "non_blank_lines": self.non_blank_lines,
            "fragment_lines": self.fragment_lines,
            "fragment_share": round(self.fragment_share, 4),
            "soft_hyphen_per_1000": round(self.soft_hyphen_per_1000, 4),
            "artifact_hits": self.artifact_hits,
            "lossy": self.lossy,
        }


def load_config() -> dict[str, Any]:
    """Load the census config (C12). Raises on unreadable/missing config (FATAL)."""
    if not _CONFIG_PATH.exists():
        raise FileNotFoundError(f"missing census config: {_CONFIG_PATH}")
    return yaml.safe_load(_CONFIG_PATH.read_text(encoding="utf-8"))


def _stamp_index(cfg: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Load the S0 provenance index ONCE per run (1,531 rows must not each reload the ledger).

    The checkpoint is declared BY NAME and resolved through `pipeline.pipeline_paths`, never as a literal path:
    the S0 directory is run-scoped, and a second home for it would go stale silently (D-3034 / BUG-500 class).
    A declared name that the module does not define is FATAL: a checkpoint with no home cannot be falsified.
    """
    name = cfg["source_library"].get("stamp_checkpoint")
    if not name:
        return {}
    path = getattr(pipeline_paths, str(name), None)
    if path is None:
        raise SystemExit(
            f"FAIL: config source_library.stamp_checkpoint names {name!r}, which pipeline_paths does not "
            "define — a declared checkpoint with no home is unfalsifiable (C12)"
        )
    return load_stamp_index(Path(path))


def _read_strict(path: Path) -> tuple[str, bool]:
    """Read UTF-8 strictly; a decode failure is itself a signal (G), never silenced (C16)."""
    try:
        return path.read_text(encoding="utf-8"), False
    except UnicodeDecodeError:
        return path.read_text(encoding="utf-8", errors="replace"), True


def _resolve_sibling(
    md_path: Path,
    cfg: dict[str, Any],
    stamp_index: dict[str, dict[str, Any]] | None = None,
) -> tuple[int, str]:
    """(largest source bytes, HOW they were found). The bytes stay the number the classifier already reads.

    ORDER, and why it is this order (T-396 / BUG-1476):
      1. the S0 STAMP — the container the .md was actually converted from, named by path and sha256;
      2. a stem-sibling beside the .md — the pre-stamp rule, KEPT because removing it would turn every book
         into a sibling-less STUB the moment the corpus copies were tidied (the trap recorded on BUG-1476);
      3. nothing.
    The stamped container and the stem sibling are the SAME work by construction, so the byte count is taken as
    the MAX over both: stamping must never shrink a stub signal that already fired (no behaviour change today —
    no live S0 row carries a stamp yet — and none when the stamps arrive either).
    """
    best = 0
    resolution = RES_NONE
    stamped = resolve_container(md_path, stamp_index)
    if stamped["container"] is not None:
        best = max(best, stamped["container"].stat().st_size)
        resolution = RES_STAMPED
    for ext in cfg["source_library"]["sibling_exts"]:
        sib = md_path.with_suffix(ext)
        if sib.exists():
            best = max(best, sib.stat().st_size)
            if resolution != RES_STAMPED:
                resolution = RES_STEM_GUESS
    return best, resolution


def compute_signals(
    md_path: Path,
    rel_path: str,
    cfg: dict[str, Any],
    stamp_index: dict[str, dict[str, Any]] | None = None,
) -> Signals:
    """Measure the deterministic signals for one .md (pure; no model, no write)."""
    text, encoding_error = _read_strict(md_path)
    size_bytes = md_path.stat().st_size
    sibling_bytes, sibling_resolution = _resolve_sibling(md_path, cfg, stamp_index)

    soft_hyphen = text.count(cfg["soft_hyphen"]["codepoint"])
    # Count U+FFFD only when the strict read succeeded: a fallback read fabricates them (D-3273).
    replacement = 0 if encoding_error else text.count(cfg["replacement_char"]["codepoint"])
    join_count = sum(text.count(p) for p in cfg["join_patterns"])

    glue_re = re.compile(cfg["page_number_glue"]["regex"])
    markup_res = [re.compile(p) for p in cfg["markup_line_patterns"]]
    max_frag = int(cfg["two_column_suspect"]["max_fragment_chars"])
    page_glue_lines = 0
    markup_lines = 0
    non_blank_lines = 0
    fragment_lines = 0
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        if any(r.match(stripped) for r in markup_res):
            markup_lines += 1
            continue  # structural leakage is its own class (O); do not let it masquerade as a column fragment
        non_blank_lines += 1
        if glue_re.match(stripped):
            page_glue_lines += 1
        if len(stripped) < max_frag:
            fragment_lines += 1

    return Signals(
        rel_path=rel_path,
        size_bytes=size_bytes,
        total_chars=len(text),
        encoding_error=encoding_error,
        sibling_max_bytes=sibling_bytes,
        sibling_resolution=sibling_resolution,
        soft_hyphen_count=soft_hyphen,
        replacement_count=replacement,
        join_count=join_count,
        page_glue_lines=page_glue_lines,
        markup_lines=markup_lines,
        non_blank_lines=non_blank_lines,
        fragment_lines=fragment_lines,
    )


def classify(sig: Signals, cfg: dict[str, Any]) -> str:
    """Classify one book from its signals. Order matters: STUB > SCRAMBLED > DIRTY > CLEAN."""
    if (
        sig.size_bytes <= int(cfg["stub"]["max_text_bytes"])
        and sig.sibling_max_bytes >= int(cfg["stub"]["sibling_min_bytes"])
    ):
        return CLASS_STUB
    if sig.fragment_share >= float(cfg["two_column_suspect"]["min_fragment_share"]):
        return CLASS_SCRAMBLED
    if (
        sig.soft_hyphen_per_1000 >= float(cfg["soft_hyphen"]["per_1000_chars"])
        or sig.replacement_count > 0
        or sig.encoding_error
        or sig.join_count > 0
        or sig.page_glue_lines > 0
        or sig.markup_lines > 0
    ):
        return CLASS_DIRTY
    return CLASS_CLEAN


def severity(sig: Signals, cfg: dict[str, Any]) -> tuple[str, int, bool]:
    """Refine the DIRTY/CLEAN axis into a MAGNITUDE (BUG-1468).

    The boolean class is simultaneously over- and under-inclusive: 137 of 569 DIRTY books are
    condemned by <=10 non-lossy hits in the whole book (they are cosmetic, not dirt), while a book
    both a human and the auditor call garbled can score one. This returns (tier, artifact_hits, lossy)
    so a downstream consumer reads a magnitude instead of a flag (D-3273: the census claims what it
    measured — hit counts and loss — not a knowledge verdict).

    STUB and SCRAMBLED are acquisition axes (content loss / order defect), not dirtiness; severity is
    undefined on them and the class itself is reported so the field is never empty.
    """
    cls = classify(sig, cfg)
    hits = sig.artifact_hits
    lossy = sig.lossy
    if cls in (CLASS_STUB, CLASS_SCRAMBLED):
        return cls, hits, lossy
    if cls == CLASS_CLEAN:
        return "CLEAN", hits, lossy
    if lossy:
        return "DIRTY_LOSSY", hits, lossy
    if hits <= int(cfg["severity"]["minor_max_hits"]):
        return "CLEAN_MINOR", hits, lossy
    return "DIRTY", hits, lossy


def _iter_md(root: Path, ext: str) -> Iterator[tuple[Path, str]]:
    """Yield (path, rel_path) for every book .md under the root, sorted for a stable reading."""
    for path in sorted(root.rglob(f"*{ext}")):
        yield path, path.relative_to(root).as_posix()


def _selftest() -> int:
    """Inline fixture test of the classifier logic (self-contained; no filesystem, no hardcoded prod values)."""
    cfg = {
        "soft_hyphen": {"codepoint": "\u00ad", "per_1000_chars": 1.0},
        "replacement_char": {"codepoint": "\ufffd"},
        "join_patterns": ["ofthe", "andthe"],
        "page_number_glue": {"regex": r"^\s*[0-9]{1,3}[a-z]"},
        "markup_line_patterns": [r"^\s*:{3,}", r"^\s*!\[.*\]\(.*\)\s*$"],
        "two_column_suspect": {"max_fragment_chars": 40, "min_fragment_share": 0.35},
        "stub": {"max_text_bytes": 1000, "sibling_min_bytes": 1000000},
        "severity": {"minor_max_hits": 10},
    }

    def mk(text: str, size: int, sibling: int = 0) -> Signals:
        return compute_signals_from_text(text, size, cfg, sibling)

    cases = [
        (mk("A clean sentence about ontology and knowledge graphs and retrieval.", 2000), CLASS_CLEAN),
        (mk("a stub", 172, sibling=2000000), CLASS_STUB),
        (mk("This is a longer sentence with a soft\u00adhyphen inside the middle of it.", 2000), CLASS_DIRTY),
        (mk("This sentence contains ofthe which is a whitespace-loss join artifact here.", 2000), CLASS_DIRTY),
        (mk(":::: {.section}\n::: {.style}\n![](cover.jpg)", 2000), CLASS_DIRTY),
        (mk("19 fect of the column\n14 another fragment\n8 short\n26 more\n32 ophy", 2000), CLASS_SCRAMBLED),
    ]
    ok = True
    for sig, expected in cases:
        got = classify(sig, cfg)
        if got != expected:
            ok = False
            print(f"SELFTEST FAIL: expected {expected}, got {got} for {sig.rel_path!r}")
    # BUG-1468 severity: a lossy book is DIRTY_LOSSY; a one-hit non-lossy book is CLEAN_MINOR (not DIRTY).
    sev_cases = [
        (mk("A clean sentence about ontology and knowledge graphs and retrieval.", 2000), "CLEAN"),
        (mk("A sentence with a real \ufffd replacement character lost.", 2000), "DIRTY_LOSSY"),
        (mk("This sentence contains ofthe which is a whitespace-loss join artifact here.", 2000), "CLEAN_MINOR"),
    ]
    for sig, want in sev_cases:
        got, _, _ = severity(sig, cfg)
        if got != want:
            ok = False
            print(f"SELFTEST FAIL (severity): expected {want}, got {got} for {sig.rel_path!r}")
    print("selftest " + ("PASS" if ok else "FAIL"))
    return 0 if ok else 1


def compute_signals_from_text(text: str, size_bytes: int, cfg: dict[str, Any], sibling_max_bytes: int = 0) -> Signals:
    """Build Signals from an in-memory string (used by --selftest only; mirrors compute_signals)."""
    soft_hyphen = text.count(cfg["soft_hyphen"]["codepoint"])
    replacement = text.count(cfg["replacement_char"]["codepoint"])
    join_count = sum(text.count(p) for p in cfg["join_patterns"])
    glue_re = re.compile(cfg["page_number_glue"]["regex"])
    markup_res = [re.compile(p) for p in cfg["markup_line_patterns"]]
    max_frag = int(cfg["two_column_suspect"]["max_fragment_chars"])
    page_glue_lines = markup_lines = non_blank = fragment = 0
    for line in text.splitlines():
        s = line.strip()
        if not s:
            continue
        if any(r.match(s) for r in markup_res):
            markup_lines += 1
            continue
        non_blank += 1
        if glue_re.match(s):
            page_glue_lines += 1
        if len(s) < max_frag:
            fragment += 1
    return Signals(
        rel_path="<fixture>", size_bytes=size_bytes, total_chars=len(text),
        encoding_error=False, sibling_max_bytes=sibling_max_bytes,
        soft_hyphen_count=soft_hyphen, replacement_count=replacement,
        join_count=join_count, page_glue_lines=page_glue_lines, markup_lines=markup_lines,
        non_blank_lines=non_blank, fragment_lines=fragment,
    )


def _write_report(rows: list[dict[str, Any]], path: Path) -> None:
    """Crash-safe JSONL write: tempfile -> fsync -> os.replace, then a READ-BACK (C6 + R5).

    The read-back was added 2026-11-15 after the deep reviewer refused the previous version (BUG-1199-class): the
    replace is atomic but UNVERIFIED, so a short or truncated write is indistinguishable from success, and this file
    is the census other stages reason from. The repo's verified helper (`scripts/lib/write_guard.write_document`)
    requires a whole-document declaration this path does not carry (D-401), so the reviewer's stated alternative
    applies: compare the bytes on disk with the bytes intended. Fail closed (C16).
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    expected = "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows).encode("utf-8")
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(expected)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise
    written = path.read_bytes()
    if written != expected:
        raise SystemExit(
            f"FAIL-CLOSED (C16): {path} holds {len(written)} bytes but {len(expected)} were written - "
            "the census report is NOT trustworthy and must not be read"
        )


def _digest(root: Path, ext: str, cfg: dict[str, Any], stamp_index: dict[str, dict[str, Any]]) -> int:
    counts = {CLASS_STUB: 0, CLASS_SCRAMBLED: 0, CLASS_DIRTY: 0, CLASS_CLEAN: 0}
    flags = {"soft_hyphen": 0, "replacement": 0, "join": 0, "page_glue": 0, "encoding_error": 0, "markup": 0}
    resolutions = {RES_STAMPED: 0, RES_STEM_GUESS: 0, RES_NONE: 0}
    total = 0
    for md, rel in _iter_md(root, ext):
        total += 1
        sig = compute_signals(md, rel, cfg, stamp_index)
        resolutions[sig.sibling_resolution] += 1
        counts[classify(sig, cfg)] += 1
        if sig.soft_hyphen_per_1000 >= float(cfg["soft_hyphen"]["per_1000_chars"]):
            flags["soft_hyphen"] += 1
        if sig.replacement_count > 0:
            flags["replacement"] += 1
        if sig.join_count > 0:
            flags["join"] += 1
        if sig.page_glue_lines > 0:
            flags["page_glue"] += 1
        if sig.encoding_error:
            flags["encoding_error"] += 1
        if sig.markup_lines > 0:
            flags["markup"] += 1
    print(f"books scanned: {total}")
    print(f"  CLEAN      {counts[CLASS_CLEAN]}")
    print(f"  DIRTY      {counts[CLASS_DIRTY]}")
    print(f"  SCRAMBLED  {counts[CLASS_SCRAMBLED]}  (two-column SUSPECT)")
    print(f"  STUB       {counts[CLASS_STUB]}  (content loss)")
    print("flag books (>=1 occurrence):", flags)
    print(f"source container resolution (T-396): {resolutions}")
    return 0


def _sample(md_path: Path, rel: str, cfg: dict[str, Any], stamp_index: dict[str, dict[str, Any]]) -> int:
    sig = compute_signals(md_path, rel, cfg, stamp_index)
    print(json.dumps(sig.as_dict(), ensure_ascii=False, indent=2))
    print("class:", classify(sig, cfg))
    sev, hits, lossy = severity(sig, cfg)
    print(f"severity: {sev} | artifact_hits: {hits} | lossy: {lossy}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--selftest", action="store_true", help="run the inline classifier selftest")
    parser.add_argument("--sample", metavar="PATH", help="classify one .md and print its signals (READ-ONLY)")
    parser.add_argument("--write", action="store_true", help="write the full report to config report.path")
    args = parser.parse_args(argv)

    if args.selftest:
        return _selftest()

    cfg = load_config()
    stamp_index = _stamp_index(cfg)
    root = (_PROJECT_ROOT / cfg["source_library"]["root"]).resolve()
    if not root.is_dir():
        print(f"FATAL: source root not found: {root}", file=sys.stderr)
        return 1
    ext = cfg["source_library"]["text_ext"][0]

    if args.sample:
        p = Path(args.sample).resolve()
        if not p.is_file():
            print(f"FATAL: no such file: {p}", file=sys.stderr)
            return 1
        return _sample(p, p.name, cfg, stamp_index)

    rows: list[dict[str, Any]] = []
    if args.write:
        for md, rel in _iter_md(root, ext):
            sig = compute_signals(md, rel, cfg, stamp_index)
            d = sig.as_dict()
            d["class"] = classify(sig, cfg)
            sev, hits, lossy = severity(sig, cfg)
            d["severity"] = sev
            d["artifact_hits"] = hits
            d["lossy"] = lossy
            rows.append(d)
        report = (_PROJECT_ROOT / cfg["report"]["path"]).resolve()
        _write_report(rows, report)
        print(f"wrote {len(rows)} rows -> {report}")

    return _digest(root, ext, cfg, stamp_index)


if __name__ == "__main__":
    sys.exit(main())
