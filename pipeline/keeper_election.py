#!/usr/bin/env python3
"""keeper_election.py — the committed keeper-election instrument (BUG-1678 / BUG-1671).

WHY THIS MODULE EXISTS. The 2026-11-21 keeper election that produced
``governance/evidence/BUG1671_KEEPER_ELECTION_20261121.json`` was a throwaway session
script with NO committed home, and its completeness tiebreak ranked copies by BYTE SIZE
(``st_size``). Bytes are not prose: a rip carrying a base64 cover blob has more bytes and
less text. Measured inversion (BUG-1678 defect 1): *Complex Adaptive Systems* — the elected
"keeper" (640,934 B) was a strict SUBSET of the file it wanted to retire (637,740 B).

This module is the corrected, committed, deterministic home for the election. It is
READ-ONLY (like the 2026-11-21 table): it never moves, renames, rewrites or deletes a file
(R-D410). It names one keeper and the retire candidates per work; the APPLY step is a
separate, receipted, owner-approved applier (BUG-1671).

RANKING (config-first, ``config/eval_integrity.yaml#keeper_election``):
  1. format rank (ACQUISITION_PIPELINE_SPEC §2.3: EPUB/AZW3 > TXT/MD > PDF > DJVU)
  2. edition ordinal — ONLY when the format-tied copies BOTH declare an edition, and the
     ordinals DIFFER. BUG-1678 defect 2: editions are different TEXT, so retiring an older
     edition is EDITION_SUPERSEDED, not DUPLICATE_COPY — that distinction is an OWNER
     ontology word, so an edition-differing pair is routed to the owner, never auto-retired.
  3. completeness = prose word count after ``strip_nonprose`` (NEVER bytes).

Deterministic, dependency-free (no model call, no numpy, no network, no file I/O in the
core — ``elect_keeper`` ranks caller-supplied copy facts).

Exit codes: 0 = clean; 2 = --selftest control failure.
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_PROJECT_ROOT))

import yaml  # noqa: E402

from scripts.lib.text_surface import prose_word_count  # noqa: E402

CONFIG_REL = "config/eval_integrity.yaml"
CONFIG_BLOCK = "keeper_election"

#: Fallback format rank (C12: the live value is config-first). EPUB/AZW3/MOBI outrank
#: TXT/MD outrank PDF outrank DJVU; an UNKNOWN/missing extension ranks BELOW every declared
#: format so a copy whose format we cannot name never outranks one whose format we CAN.
_DEFAULT_FORMAT_RANK: dict[str, int] = {
    "epub": 5,
    "azw3": 5,
    "mobi": 5,
    "md": 4,
    "txt": 4,
    "pdf": 3,
    "djvu": 2,
}
_UNKNOWN_FORMAT_RANK: int = 1


def _config() -> dict[str, Any]:
    """Load the ``keeper_election`` block (C12 config home), merged over the defaults."""
    cfg_path = _PROJECT_ROOT / CONFIG_REL
    merged: dict[str, Any] = {"format_rank": dict(_DEFAULT_FORMAT_RANK)}
    if cfg_path.exists():
        data = yaml.safe_load(cfg_path.read_text(encoding="utf-8")) or {}
        block = data.get(CONFIG_BLOCK) or {}
        if isinstance(block.get("format_rank"), dict):
            merged["format_rank"] = {k: int(v) for k, v in block["format_rank"].items()}
        if "unknown_format_rank" in block:
            merged["unknown_format_rank"] = int(block["unknown_format_rank"])
        if "edition_tiebreak" in block:
            merged["edition_tiebreak"] = block["edition_tiebreak"]
    merged.setdefault("unknown_format_rank", _UNKNOWN_FORMAT_RANK)
    merged.setdefault("edition_tiebreak", "owner_gated")
    return merged


def format_rank(ext: str | None) -> int:
    """Rank a file extension by the declared format preference (higher wins)."""
    key = (ext or "").lstrip(".").lower()
    return int(_config()["format_rank"].get(key, _config()["unknown_format_rank"]))


def elect_keeper(copies: list[dict[str, Any]]) -> dict[str, Any]:
    """Elect the keeper among the on-disk copies of ONE work.

    Args:
        copies: one dict per copy, each with at least:
            ``path`` (str) — the file name/path;
            ``ext`` (str) — the extension (may be ``""``);
            ``prose_words`` (int) — prose word count after ``strip_nonprose``;
            ``edition`` (int | None) — declared edition ordinal (None if undeclared).
        Optional ``bytes`` (int) is accepted and IGNORED for ranking (it must never decide).

    Returns:
        ``{keeper, retire, reason, decided_by_rule, owner_word_needed}``.

    Ranking is format rank (desc) → edition (desc, only when a format-tie carries distinct
    declared editions) → prose words (desc) → deterministic lexicographic fallback. A byte
    blob contributes zero prose words, so a larger-byte copy with less prose can never win.
    """
    if not copies:
        return {"keeper": None, "retire": [], "reason": "no copies", "decided_by_rule": False, "owner_word_needed": False}

    ranked = sorted(
        copies,
        key=lambda c: (format_rank(c.get("ext")), 0),  # stable pre-sort on format
        reverse=True,
    )
    best_format = format_rank(ranked[0].get("ext"))
    format_tied = [c for c in ranked if format_rank(c.get("ext")) == best_format]

    if len(format_tied) == 1:
        keeper = format_tied[0]
        return {
            "keeper": keeper["path"],
            "retire": [c["path"] for c in copies if c["path"] != keeper["path"]],
            "reason": f"format rank ({format_rank(keeper.get('ext'))})",
            "decided_by_rule": True,
            "owner_word_needed": False,
        }

    # Format tie. Edition is only a tiebreak when the tied copies DECLARE distinct editions;
    # an undeclared edition never loses to a declared one on edition alone (defect 2 boundary).
    declared = [c for c in format_tied if c.get("edition") is not None]
    if len(declared) >= 2 and len({c["edition"] for c in declared}) > 1:
        # Distinct declared editions among format-tied copies => EDITION_SUPERSEDED territory,
        # which is an owner ontology word (BUG-1678 defect 2). Do not auto-retire on edition.
        return {
            "keeper": None,
            "retire": [],
            "reason": "format tie with distinct declared editions — owner word (EDITION_SUPERSEDED vs DUPLICATE_COPY)",
            "decided_by_rule": False,
            "owner_word_needed": True,
        }

    # Completeness: prose word count (NEVER bytes). Highest wins.
    best_words = max(c["prose_words"] for c in format_tied)
    prose_tied = [c for c in format_tied if c["prose_words"] == best_words]
    keeper = sorted(prose_tied, key=lambda c: str(c["path"]))[0]  # deterministic fallback
    return {
        "keeper": keeper["path"],
        "retire": [c["path"] for c in copies if c["path"] != keeper["path"]],
        "reason": f"prose word count ({best_words})",
        "decided_by_rule": True,
        "owner_word_needed": False,
    }


def _selftest() -> int:
    """Known-answer controls (BUG-1678 defect 1): a byte blob must never win completeness."""
    blob_min = 120
    base64_blob = "QUJDREVGR0hJSktMTU5PUFFSU1RVVldYWVo=" * 50  # ~2200 chars of non-prose

    prose_a = "The quick brown fox jumps over the lazy dog. " * 10  # 90 words, no blob
    prose_b = "The quick brown fox jumps over the lazy dog. " * 20  # 180 words, no blob
    blobbed = prose_a + " " + base64_blob  # 90 prose words + a large blob

    # Control 1 — byte blob cannot win: A has fewer prose words but a HUGE blob (many bytes);
    # B has more prose and no blob. B must win on prose words even though A has more bytes.
    wa, wb = prose_word_count(blobbed, blob_min), prose_word_count(prose_b, blob_min)
    assert wa == 90, f"control1: expected 90 prose words, got {wa}"
    assert wb == 180, f"control1: expected 180 prose words, got {wb}"
    r1 = elect_keeper([
        {"path": "blobbed.md", "ext": ".md", "prose_words": wa, "edition": None, "bytes": 999_999},
        {"path": "clean.md", "ext": ".md", "prose_words": wb, "edition": None, "bytes": 4_000},
    ])
    assert r1["keeper"] == "clean.md", f"control1: blob copy won ({r1})"
    assert r1["decided_by_rule"] is True

    # Control 2 — superset wins: B holds all of A's prose plus more; B must win.
    r2 = elect_keeper([
        {"path": "subset.md", "ext": ".md", "prose_words": 100, "edition": None},
        {"path": "superset.md", "ext": ".md", "prose_words": 160, "edition": None},
    ])
    assert r2["keeper"] == "superset.md", f"control2: subset won ({r2})"

    # Control 3 — format dominates: a low-word MD outranks a high-word PDF (spec §2.3).
    r3 = elect_keeper([
        {"path": "scanned.pdf", "ext": ".pdf", "prose_words": 500, "edition": None},
        {"path": "born.md", "ext": ".md", "prose_words": 50, "edition": None},
    ])
    assert r3["keeper"] == "born.md", f"control3: PDF won over MD ({r3})"
    assert "format rank" in r3["reason"]

    # Control 4 — distinct declared editions are owner-gated (defect 2 boundary), never auto.
    r4 = elect_keeper([
        {"path": "v2.md", "ext": ".md", "prose_words": 200, "edition": 2},
        {"path": "v3.md", "ext": ".md", "prose_words": 200, "edition": 3},
    ])
    assert r4["owner_word_needed"] is True, f"control4: edition tie was auto-decided ({r4})"
    assert r4["keeper"] is None

    print("ok keeper_election selftest: 4/4 "
          "(blob-cannot-win, superset-wins, format-dominates, edition-owner-gated)")
    return 0


def main(argv: list[str]) -> int:
    if "--selftest" in argv:
        return _selftest()
    print("keeper_election.py: read-only keeper election (BUG-1678/BUG-1671).")
    print("  --selftest   run known-answer controls")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
