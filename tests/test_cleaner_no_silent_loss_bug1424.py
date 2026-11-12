"""BUG-1424 — S1's cleaning deleted up to 98.6% of a work and nothing in the run said a word.

Measured 2026-11-12 by replaying the 933 already-chunked works through the stage's own functions:

  `[Sean Adams] The Designer s Dictionary of Type`  17,994 words -> 250 kept (1.4%)
     5,126 short paragraphs (median 2 words); once one 250-word block filled, every later entry was dropped
  `Live Visuals (Routledge)`                       183,013 -> 29,786  - `published by\\b.*` truncated 135,984
  `Bringhurst, The Elements of Typographic Style`  128,725 -> 30,186  - `<[^>]+>` crossed newlines: 98,503
  `[Guy Debord] The Society of the Spectacle`       48,251 -> 5,594   - the same html-tag span: 42,245

These controls fail if any of the three mechanisms comes back.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from pipeline.text_cleaner import clean_markdown, normalize_paragraphs


def words(text: str) -> int:
    return len(text.split())


def kept_share(text: str) -> float:
    return 100.0 * words("\n\n".join(normalize_paragraphs(text))) / max(words(text), 1)


class TestShortEntriesAreNotDiscarded:
    """A dictionary is 5,126 entries of two words. Nothing may vanish because a block is full."""

    def test_a_dictionary_of_short_entries_keeps_its_words(self):
        entry = "Gotham A sans serif of geometric construction, drawn for headlines."
        text = "\n\n".join([entry] * 400)
        assert kept_share(text) > 95.0, "short entries must ACCUMULATE into blocks, not be dropped"

    def test_a_full_block_seeds_the_next_block(self):
        # 3 paragraphs already at the 250-word ceiling, then 300 two-word entries
        sentence = "This analysis describes the practice and its consequences. "  # 9 words, punctuated
        long_para = (sentence * 27).strip()  # 243 words: inside the Goldilocks window
        entries = "\n\n".join(["Alpha Beta"] * 300)
        text = "\n\n".join([long_para, long_para, long_para]) + "\n\n" + entries
        out = normalize_paragraphs(text)
        assert len(out) > 3, "after the first blocks filled, the entries must start new blocks"
        assert kept_share(text) > 95.0

    def test_a_single_short_paragraph_at_the_start_is_kept(self):
        assert normalize_paragraphs("Gotham") == ["Gotham"]

    def test_a_short_paragraph_still_merges_into_an_open_block(self):
        base = " ".join(["word"] * 20)
        out = normalize_paragraphs(base + "\n\nTiny tail.")
        assert out == [base + " Tiny tail."], "merging into an open block is still the first choice"

    def test_aphorism_behaviour_is_unchanged(self):
        aphorism = "Price is a signal, not a number and it always frames the next choice."
        out = normalize_paragraphs(aphorism)
        assert out == [aphorism]


class TestBoilerplateIsLineBounded:
    """`published by\\b.*` and `copyright\\s.*?reserved` ate everything after the marker on the line."""

    def test_a_long_line_is_not_truncated_at_published_by(self):
        body = " ".join(["analysis"] * 5_000)
        line = f"{body} Published by Routledge 2019 {body}"
        assert words(clean_markdown(line)) > 9_000, "a marker inside a real line is content, not a cut point"

    def test_a_long_line_is_not_truncated_at_a_copyright_notice(self):
        body = " ".join(["analysis"] * 3_000)
        line = f"Copyright 2019 Routledge, all rights reserved {body}"
        assert words(clean_markdown(line)) > 2_800

    def test_a_short_boilerplate_line_is_still_removed(self):
        text = "Published by Routledge, 2019\nA real sentence about stage lighting practice."
        out = clean_markdown(text)
        assert "Routledge" not in out
        assert "stage lighting practice" in out


class TestHtmlSpanDoesNotCrossLines:
    """`<[^>]+>` deleted everything between a stray '<' and a distant '>'."""

    def test_text_between_stray_brackets_survives(self):
        text = "The ratio is 3 < 5 and the mapping is\nstill being described\nhere > than the other value."
        out = clean_markdown(text)
        assert "still being described" in out, "a span must never cross a newline"

    def test_real_tags_are_still_stripped(self):
        text = '<span class="calibre1">Type</span> matters <div>\nand so does rhythm\n</div>'
        out = clean_markdown(text)
        assert "<span" not in out and "</div>" not in out
        assert "Type" in out and "rhythm" in out


class TestConverterAttributeSpansAreBounded:
    """`\\{#(?:chapter|part|sec|ch)[^}]*\\}` ate 29,138 words of 'Obviously Awesome' (37,489 -> 8,196).

    The behaviour is IDENTICAL for a well-formed attribute; only an unclosed marker differs, and there the
    old rule deleted a whole chapter while the new one deletes at most 200 characters on the same line.
    """

    def test_a_well_formed_attribute_is_still_removed(self):
        out = clean_markdown('## Birds in Trees {#ch01.html_birds .title style="clear: both"}')
        assert "{#" not in out
        assert "Birds in Trees" in out

    def test_an_unclosed_marker_keeps_the_text(self):
        body = " ".join(["analysis"] * 5_000)
        out = clean_markdown("{#ch01 anchor " + body + " }")
        assert words(out) > 4_900, "a span must never run for thousands of words looking for its brace"

    def test_converter_artifacts_are_still_stripped(self):
        out = clean_markdown('A sentence {.calibre1} about type. Image{width="40%"} end.')
        assert "calibre1" not in out and "width=" not in out
        assert "A sentence" in out and "about type" in out


class TestTheThreeMechanismsAreNamedInTheSource:
    """A control that fails if the three bounds are removed from text_cleaner.py."""

    def test_bounds_are_present(self):
        src = (Path(__file__).parent.parent / "pipeline" / "text_cleaner.py").read_text(encoding="utf-8")
        assert r"published by\b[^\n]{0,80}" in src, "the published-by span must stay line-bounded"
        assert r"copyright[^\n]{0,60}?reserved" in src, "the copyright span must stay line-bounded"
        assert r"<[A-Za-z/!?][^<>\n]{0,200}>" in src, "the html-tag grammar must stay line-bounded"
        assert "SEED one, never discard" in src, "the short-paragraph rule must never discard"
        assert r"\{#(?:chapter|part|sec|ch)[^}\n]{0,200}\}" in src, "the converter-attribute span must stay bounded"
        patterns = [ln for ln in src.splitlines() if ln.lstrip().startswith("(r'")]
        assert not any("[^}]*" in ln or "[^:]*" in ln for ln in patterns), \
            "no span in the cleaning pattern lists may be unbounded"
