"""pipeline/stage0_5_extract_metadata.py — the cache row must say whether the conversion produced a BOOK (BUG-1700).

S0 asks whether a FILE was produced. MEASURED 2026-11-23: of 1,531 converted files, 46 carry under 200 prose words, 13
under 50 and one carries ZERO while still being 1,102 characters — a title page and an image-only scan, both valid
`.md`, both entering identity, grouping, chunking, extraction and CITATION as books. The exclusion already exists in
`pipeline/conversion_coverage` and `pipeline/build_works`; what was missing is the READ SIDE — the verdict on the row a
consumer actually reads.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from pipeline.conversion_coverage import min_prose_words
from pipeline.stage0_5_extract_metadata import stamp_conversion_coverage


def _written(tmp_path: Path, name: str, words: int) -> Path:
    """A converted-looking `.md` with exactly `words` prose words."""
    path = tmp_path / name
    path.write_text(("word " * words).strip() + "\n", encoding="utf-8")
    return path


def test_a_real_book_and_a_stub_are_stamped_apart(tmp_path: Path) -> None:
    """The two states that matter, on files whose word counts are not near the floor (no boundary guessing here)."""
    floor = min_prose_words()
    book = _written(tmp_path, "book.md", floor * 4)
    stub = _written(tmp_path, "stub.md", max(1, floor // 20))
    records = [{"source_book": "book.md", "source_path": str(book)}, {"source_book": "stub.md", "source_path": str(stub)}]

    counts = stamp_conversion_coverage(records)

    assert counts == {"book": 1, "stub": 1, "unreadable": 0}
    by_name = {r["source_book"]: r for r in records}
    assert by_name["book.md"]["conversion_coverage"] == "book"
    assert by_name["stub.md"]["conversion_coverage"] == "stub"
    #: the row carries the MEASUREMENT, not just the verdict, so a reader can re-judge at another floor
    assert by_name["book.md"]["prose_words"] >= floor * 4
    assert by_name["stub.md"]["prose_words"] < floor
    assert by_name["book.md"]["coverage_chars"] > 0


def test_an_unreadable_source_is_never_silently_a_book(tmp_path: Path) -> None:
    """C16: a source that cannot be measured is NAMED, not assumed good — the failure direction that cited a title page."""
    records = [{"source_book": "gone.md", "source_path": str(tmp_path / "does_not_exist.md")}]
    counts = stamp_conversion_coverage(records)
    assert counts["unreadable"] == 1 and counts["book"] == 0
    assert records[0]["conversion_coverage"] == "unreadable"
    assert records[0]["prose_words"] is None


def test_a_row_with_no_source_path_is_stamped_unreadable(tmp_path: Path) -> None:
    """A legacy row that never recorded `source_path` must not read as measured (BUG-1700's own blindspot shape)."""
    records = [{"source_book": "legacy.md"}]
    assert stamp_conversion_coverage(records)["unreadable"] == 1
    assert records[0]["conversion_coverage"] == "unreadable"


def test_stamping_is_idempotent_so_a_re_run_cannot_drift_the_verdict(tmp_path: Path) -> None:
    """The stamp heals a cached row on every run; running it twice must not move a single value."""
    stub = _written(tmp_path, "s.md", max(1, min_prose_words() // 20))
    records = [{"source_book": "s.md", "source_path": str(stub)}]
    first = stamp_conversion_coverage(records)
    snapshot = [(r["conversion_coverage"], r["prose_words"], r["coverage_chars"]) for r in records]
    second = stamp_conversion_coverage(records)
    assert first == second
    assert snapshot == [(r["conversion_coverage"], r["prose_words"], r["coverage_chars"]) for r in records]
