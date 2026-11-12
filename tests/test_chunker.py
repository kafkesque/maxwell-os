"""Tests for the chunker fix: paragraph boundaries + numbered lists + aphorisms.
Validated: 30/30 tests pass after applying qwen maxw.md diff.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import pytest

from pipeline import pipeline_paths
from pipeline.pipeline_paths import S1_MIN_RETENTION_PCT
from pipeline.stage1_chunk import chunk_text, clean_line, retention_reading, split_on_headings

SAMPLE = """## Chapter 4: Pricing Psychology

Anchoring is one of the most reliable levers in pricing. When a customer sees a high reference price before the actual offer, their willingness to pay shifts upward substantially.

This works because human judgment relies on comparison rather than absolute evaluation. We are bad at knowing what something is intrinsically worth, so we lean on whatever number appeared first.

Price is a signal, not a number.

Consider three tactics for using this on a product page:

1. Show the annual plan first so the monthly plan looks cheap by comparison.
2. Cross out a higher list price next to the discounted price.
3. Offer a premium tier nobody buys, just to anchor the middle tier as reasonable.

Subscription pricing behaves differently from one-time pricing because commitment and switching costs change the psychology entirely.
"""


class TestCleanLine:
    """The single shared function — both callers depend on it."""

    def test_blank_line_returns_empty_string(self):
        assert clean_line("") == ""

    def test_whitespace_only_returns_empty_string(self):
        assert clean_line("   ") == ""

    def test_numbered_list_preserved(self):
        r = clean_line("1. Show the annual plan first so the monthly plan looks cheap.")
        assert r is not None
        assert "Show the annual" in r

    def test_aphorism_preserved(self):
        assert clean_line("Price is a signal, not a number.") == "Price is a signal, not a number."

    def test_code_fence_filtered(self):
        assert clean_line("```python") is None

    def test_high_skip_words_filtered(self):
        assert clean_line("Subscribe newsletter twitter instagram facebook") is None


class TestSplitOnHeadings:
    """Paragraph boundaries must survive to chunk_text."""

    def test_paragraph_boundaries_preserved(self):
        sections = split_on_headings(SAMPLE)
        _, body, _ = sections[0]
        assert "\n\n" in body
        assert len(body.split("\n\n")) >= 4

    def test_numbered_list_in_body(self):
        sections = split_on_headings(SAMPLE)
        _, body, _ = sections[0]
        assert "1. Show the annual" in body
        assert "2. Cross out" in body
        assert "3. Offer a premium" in body

    def test_aphorism_in_body(self):
        sections = split_on_headings(SAMPLE)
        _, body, _ = sections[0]
        assert "Price is a signal, not a number." in body


class TestChunkText:
    """Paragraph-aware splitting, not blind word-window."""

    def test_uses_paragraph_path(self):
        sections = split_on_headings(SAMPLE)
        _, body, _ = sections[0]
        chunks = chunk_text(body, chunk_size=60, overlap=10)
        assert len(chunks) >= 3

    def test_numbered_list_not_split(self):
        sections = split_on_headings(SAMPLE)
        _, body, _ = sections[0]
        chunks = chunk_text(body, chunk_size=60, overlap=10)
        list_chunk = next(c for c in chunks if "1. Show the annual" in c)
        assert "2. Cross out" in list_chunk
        assert "3. Offer a premium" in list_chunk

    def test_aphorism_in_chunk(self):
        sections = split_on_headings(SAMPLE)
        _, body, _ = sections[0]
        chunks = chunk_text(body, chunk_size=60, overlap=10)
        assert any("Price is a signal, not a number." in c for c in chunks)


class TestRetentionReading:
    """BUG-1423: S1 reported SUCCESS for a work that kept 1.4% of itself.

    The reading is a LADDER (clean_markdown -> normalize_paragraphs -> structure -> dedup) so the loss is
    attributable, and it is a READING, never a refusal: a work that legitimately keeps little text must be
    SEEN, not failed.
    """

    def test_thin_work_is_flagged_and_the_cause_is_named(self):
        # the measured outlier: '[Sean Adams] The Designer s Dictionary of Type' 17,994 words, of which
        # normalize_paragraphs kept 250 (a dictionary of short entries dies in the short-paragraph rule)
        pct, line = retention_reading("book.md", 17_994, 17_966, 250, 250, 250, 0, 30.0)
        assert pct is not None and pct < 30.0
        assert "BELOW THE 30.0% FLOOR" in line
        assert "(normalize_paragraphs)" in line, "the ladder must name WHERE the words went, not only that they went"
        assert "17,994 in -> 250 kept" in line

    def test_healthy_work_is_not_flagged(self):
        pct, line = retention_reading("book.md", 10_000, 9_950, 9_800, 10_100, 10_100, 3, 30.0)
        assert pct is not None and pct > 30.0
        assert "BELOW" not in line
        assert "3 duplicate chunk(s)" in line

    def test_overlap_can_exceed_one_hundred_percent(self):
        # CHUNK_OVERLAP_WORDS inflates the share by design (measured median 114.2%) - never flagged
        pct, line = retention_reading("book.md", 1_000, 1_000, 1_000, 1_400, 1_400, 0, 30.0)
        assert pct == pytest.approx(140.0)
        assert "BELOW" not in line

    def test_no_text_is_a_reading_not_a_zero(self):
        pct, line = retention_reading("empty.md", 0, 0, 0, 0, 0, 0, 30.0)
        assert pct is None, "an empty read is not 0% - a percentage of nothing is not a percentage"
        assert "NO TEXT READ" in line

    def test_dedup_is_named_when_dedup_is_the_loss(self):
        pct, line = retention_reading("dup.md", 10_000, 9_990, 9_970, 10_000, 900, 40, 30.0)
        assert pct == pytest.approx(9.0)
        assert "(dedup)" in line

    def test_clean_markdown_is_named_when_that_step_is_the_loss(self):
        pct, line = retention_reading("dirty.md", 10_000, 400, 400, 400, 400, 0, 30.0)
        assert pct == pytest.approx(4.0)
        assert "(clean_markdown)" in line

    def test_the_stage_actually_calls_the_reading(self):
        """A control that FAILS if the reading is removed from the run loop."""
        src = (Path(__file__).parent.parent / "pipeline" / "stage1_chunk.py").read_text(encoding="utf-8")
        assert "def run_stage1" in src
        run_body = src.split("def run_stage1", 1)[1]
        assert "retention_reading(" in run_body, "BUG-1423: the reading must be WIRED, not merely defined"
        assert "flagged.append(" in run_body, "the run must keep the works it flagged for the summary"


class TestRetentionFloorIsDeclared:
    """C12/C20: the floor is a declaration, refused if absent or out of range - never a code constant."""

    def test_floor_is_declared_and_in_range(self):
        assert 0.0 < S1_MIN_RETENTION_PCT < 200.0

    def test_absent_floor_is_fatal_not_defaulted(self, monkeypatch):
        monkeypatch.setattr(pipeline_paths, "_CFG", {"stage1": {"fingerprint_files": []}})
        with pytest.raises(RuntimeError, match="min_retention_pct is not declared"):
            pipeline_paths._s1_retention_floor()

    def test_floor_of_zero_is_refused(self, monkeypatch):
        monkeypatch.setattr(pipeline_paths, "_CFG", {"stage1": {"min_retention_pct": 0}})
        with pytest.raises(RuntimeError, match="outside"):
            pipeline_paths._s1_retention_floor()
