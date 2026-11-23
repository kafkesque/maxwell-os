"""BUG-1696 — the stage0_5 filename heuristic must DEFER where it would GUESS.

The identity cache is the gate for keeper election, same-work dedupe and citations, so a heuristic that
invents an identity is worse than a heuristic that declines and lets the LLM read the book. These controls
pin the 16 measured mis-parses (all of which must now return empty and fall through to the LLM), the 3
no-regression cases that are genuinely unambiguous, and one corpus-wide invariant: NO accepted title may be
a lesson/asset CODE (the `M01L09-Pricing Spectrum` inversion class).
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pipeline.pipeline_paths import BOOKS_DIR
from pipeline.stage0_5_extract_metadata import _looks_like_code, parse_filename_heuristic

# v1 emitted a confident identity for every one of these; every one is WRONG (title truncated to fit an
# author window, or the lesson code taken as the title). The contract is now: return empty -> LLM decides.
MUST_DEFER = [
    "Everything Is Figureoutable Marie Forleo liber3.md",
    "Ways of Seeing John Berger liber3.md",
    "The Psychology of Totalitarianism Mattias Desmet liber3.md",
    "Semiotics The Basics Daniel Chandler liber3.md",
    "Six-Minute X-Ray Rapid Behavior Profiling Chase Hughes liber3.md",
    "Inclusive Design Patterns Pickering, Heydon liber3.md",
    "Linkography Unfolding the Design Process Gabriela Goldschmidt liber3.md",
    "On Web Typography Jason Santa Maria liber3.md",
    "The E-Myth Revisited Michael E. Gerber liber3.md",
    "HBR Guide to Critical Thinking Harvard Business Review liber3.md",
    "HBR Guide to Remote Work Harvard Business Review liber3.md",
    "HBR Guide to Unlocking Creativity Harvard Business Review liber3.md",
    "M01L09-Pricing Spectrum.md",
    "M04L05-Discovery Meeting-Unkown Project.md",
    "M04L07-Discovery Meeting-Print Design.md",
    "M04L08-Discovery Meeting-Website Design.md",
]

# Unambiguous shapes the heuristic SHOULD keep answering (coverage the LLM need not pay for).
MUST_KEEP = [
    ("Antifragile (Nassim Nicholas Taleb) (z-library.sk, 1lib.sk).md", "Nassim Nicholas Taleb", "Antifragile"),
    (
        "How to Read a Person Like a Book - Gerard I. Nierenberg.md",
        "Gerard I. Nierenberg",
        "How to Read a Person Like a Book",
    ),
    # "Color" is the real title; "A Course in Mastering..." is its subtitle.
    ("Color by Betty Edwards A Course in Mastering the Art of Mixing Colors liber3.md", "Betty Edwards", "Color"),
]


@pytest.mark.parametrize("filename", MUST_DEFER)
def test_ambiguous_filename_defers_to_the_llm(filename: str) -> None:
    r = parse_filename_heuristic(filename)
    assert not (r["author"] and r["title"]), f"{filename!r} must defer, got {r!r}"


@pytest.mark.parametrize("filename,author,title", MUST_KEEP)
def test_unambiguous_filename_still_parses(filename: str, author: str, title: str) -> None:
    r = parse_filename_heuristic(filename)
    assert (r["author"], r["title"]) == (author, title)


def test_bracket_pattern_strips_source_residue() -> None:
    r = parse_filename_heuristic("[Alexander_Osterwalder,_Yves_Pigneur]_Business_mod(z-lib.org).md")
    assert r["author"].startswith("Alexander Osterwalder")
    assert "z-lib" not in r["title"], f"source residue left in title: {r['title']!r}"


def test_corpus_invariant_no_code_titles() -> None:
    """No accepted title may be a lesson/asset code — the BUG-1696 inversion class, measured corpus-wide."""
    if not BOOKS_DIR.exists():
        pytest.skip("corpus not mounted")
    offenders = []
    for p in BOOKS_DIR.rglob("*.md"):
        r = parse_filename_heuristic(p.name)
        if r["title"] and _looks_like_code(r["title"]):
            offenders.append((p.name, r["title"]))
    assert not offenders, f"{len(offenders)} code-like titles, e.g. {offenders[:3]}"
