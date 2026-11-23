"""BUG-1699 / D-3628 — the work grouping must not manufacture a work, and every class must be earned.

Each control is a MEASURED failure this table exists to prevent:
  * a HYPHEN is not a subtitle separator  -> 'Discovery Meeting-Website' vs '-Print' are two works (BUG-1699)
  * a COLON is                             -> 'Data Sketches: A journey ...' is one work
  * the author separates                  -> two people do not share a work because they share a title
  * content decides ONE verdict only      -> identical text = DUPLICATE; overlap mid-band = OWNER, never a merge
  * a fragment is a containment, not a similarity -> the superset keeps (BUG-1678's Complex Adaptive Systems)
  * the declared floor EXCLUDES           -> a 100-word file is a stub, a 600-word file is a book (BUG-1700)
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pipeline.build_works import classify, title_key, work_key
from pipeline.conversion_coverage import measure, min_prose_words

BASE_WORDS = [f"alpha{i}" for i in range(400)]


def _members(tmp_path: Path, texts: list[str], years: list[int | None] | None = None) -> list[dict]:
    """Materialise one member per text; `facts` carries only the declared year, which is what is tested."""
    out = []
    for i, text in enumerate(texts):
        p = tmp_path / f"m{i}.md"
        p.write_text(text, encoding="utf-8")
        year = (years[i] if years else None)
        out.append({"path": str(p), "facts": {"year": year, "edition": None, "edition_ordinal": None, "isbn": None}})
    return out


# ── the work key ─────────────────────────────────────────────────────────────

def test_hyphen_is_not_a_subtitle_separator() -> None:
    assert title_key("Discovery Meeting-Website Design") != title_key("Discovery Meeting-Print Design")
    assert title_key("CASESTUDY-TROPOLIS-JANDA-V1") != title_key("CASESTUDY-GENERIC-JANDA-V1")


def test_colon_and_em_dash_are_subtitle_separators() -> None:
    assert title_key("Data Sketches: A journey of imagination") == title_key("Data Sketches")
    assert title_key("The Design of Everyday Things \u2014 Revised") == title_key("The Design of Everyday Things")


def test_author_separates_identical_titles() -> None:
    assert work_key("Ellen Lupton", "Thinking with Type") != work_key("Nigel French", "Thinking with Type")
    assert work_key("Ellen Lupton", "Thinking with Type") == work_key("Ellen  Lupton", "Thinking with Type!")


# ── the classification ───────────────────────────────────────────────────────

def test_identical_text_is_a_duplicate(tmp_path: Path) -> None:
    text = " ".join(BASE_WORDS)
    klass, ev = classify(_members(tmp_path, [text, text]))
    assert klass == "DUPLICATE", (klass, ev)
    assert ev[0]["jaccard"] == pytest.approx(1.0)


def test_unrelated_text_is_a_distinct_collapsed_key(tmp_path: Path) -> None:
    a = " ".join(f"alpha{i}" for i in range(400))
    b = " ".join(f"bravo{i}" for i in range(400))
    klass, _ = classify(_members(tmp_path, [a, b]))
    assert klass == "DISTINCT_COLLAPSED_KEY"


def test_superset_is_a_fragment_not_a_merge(tmp_path: Path) -> None:
    """BUG-1678's shape: the bigger file CONTAINS the smaller one, so the superset keeps."""
    small = " ".join(BASE_WORDS)
    big = small + " " + " ".join(f"extra{i}" for i in range(120))
    klass, ev = classify(_members(tmp_path, [small, big]))
    assert klass == "FRAGMENT", (klass, ev)
    assert ev[0]["containment"] == pytest.approx(1.0)
    assert ev[0]["jaccard"] < 0.80


def test_mid_band_overlap_is_an_owner_case_never_a_merge(tmp_path: Path) -> None:
    """Two editions of one book measured 0.021; anything in the middle band is the OWNER's, not the code's."""
    a = " ".join(BASE_WORDS)
    b = " ".join(BASE_WORDS[:300]) + " " + " ".join(f"other{i}" for i in range(300))
    klass, ev = classify(_members(tmp_path, [a, b]))
    assert klass == "EXPRESSION_CANDIDATE", (klass, ev)


def test_a_declared_year_difference_makes_it_an_expression(tmp_path: Path) -> None:
    a = " ".join(f"alpa{i}" for i in range(400))
    b = " ".join(f"beta{i}" for i in range(400))  # content says nothing
    klass, ev = classify(_members(tmp_path, [a, b], years=[2011, 2018]))
    assert klass == "EXPRESSION_CANDIDATE", (klass, ev)
    assert "year" in ev[0]["declared_difference"]


def test_a_declared_isbn_conflict_beats_identical_text(tmp_path: Path) -> None:
    """BUG-1706 — content may not overrule a DECLARED fact, even at jaccard 1.0.

    The old order returned DUPLICATE before any declared check ran, and MEASURED 2026-11-23 the real corpus held
    FIVE such groups (66 files, 35 marked retirable) whose copies declare DIFFERENT ISBNs: Design Is a Job
    (9781937557041 vs 9781937557058), Atomic Design (9780998296609 vs 9780998296616), The Art of Strategy,
    Culture Jam (two edition statements), The Age of AI. Retiring those loses a different EXPRESSION.
    This control uses IDENTICAL text on purpose: on the old ordering it returns DUPLICATE and FAILS here.
    """
    a = " ".join(f"alpha{i}" for i in range(400))
    members = _members(tmp_path, [a, a])  # jaccard 1.0 — the duplicate floor is satisfied
    members[0]["facts"]["isbn"] = "9781937557041"
    members[1]["facts"]["isbn"] = "9781937557058"
    klass, ev = classify(members)
    assert klass == "EXPRESSION_CANDIDATE", (klass, ev)
    assert "isbn" in ev[0]["declared_difference"], ev[0]


def test_identical_text_and_agreeing_facts_is_still_a_duplicate(tmp_path: Path) -> None:
    """The ordering fix must not destroy the legitimate case: same text AND same declared fact is a copy."""
    a = " ".join(f"alpha{i}" for i in range(400))
    members = _members(tmp_path, [a, a])
    members[0]["facts"]["isbn"] = "9781937557041"
    members[1]["facts"]["isbn"] = "9781937557041"
    klass, _ = classify(members)
    assert klass == "DUPLICATE", klass

def test_absence_is_not_a_declared_difference(tmp_path: Path) -> None:
    """D-2957: one side declaring 2011 and the other declaring NOTHING is not a disagreement."""
    a = " ".join(f"alpa{i}" for i in range(400))
    b = " ".join(f"beta{i}" for i in range(400))
    klass, ev = classify(_members(tmp_path, [a, b], years=[2011, None]))
    assert klass == "DISTINCT_COLLAPSED_KEY"
    assert ev[0]["declared_difference"] == ""


# ── the stub floor ───────────────────────────────────────────────────────────

def test_declared_floor_excludes_a_title_page(tmp_path: Path) -> None:
    """The stub that opened BUG-1700 holds 449 prose words, which is why the floor is not 200."""
    page = tmp_path / "titlepage.md"
    page.write_text(" ".join(f"w{i}" for i in range(min_prose_words() - 1)), encoding="utf-8")
    assert measure(page)["coverage"] == "stub"
    book = tmp_path / "book.md"
    book.write_text(" ".join(f"w{i}" for i in range(min_prose_words() + 1)), encoding="utf-8")
    assert measure(book)["coverage"] == "book"
