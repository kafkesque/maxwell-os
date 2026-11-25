"""Controls for scripts/build_answer_key.py — the owner's words must map onto classes without guesswork.

Every control here exists because a MISCLASSIFICATION IS SILENT: a growth edge absorbed into FIRST_CLASS inflates the
recall bar with a claim that was not an established principle, and a generic fact absorbed the same way makes the bar
reward trivia. Both look like a normal key.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import build_answer_key as key  # noqa: E402


def build_overlay(decisions: list[dict], rows: list[dict]) -> dict:
    """Run build() with a stubbed addendum, so the overlay logic is testable without touching the real file."""
    original = key.load_addendum
    key.load_addendum = lambda *a, **k: {str(d["row_id"]): d for d in decisions}
    try:
        return key.build(rows, {})
    finally:
        key.load_addendum = original


@pytest.mark.parametrize(
    ("verdict", "note", "expected"),
    [
        ("KEEP", "", "FIRST_CLASS"),
        ("KEEP", "true its common general wisdom, but still second class principle", "SECOND_CLASS"),
        ("KEEP", "true but its a secondclass principle theoratical, not directly applicable", "SECOND_CLASS"),
        ("KEEP", "maybe its growth edge", "GROWTH_EDGE"),
        ("UNCERTAIN", "its true, but its really general, generic fact", "GENERIC"),
        ("UNCERTAIN", "its true, but its more like a growth edge not a principle in terms of its relevancy", "GROWTH_EDGE"),
        ("UNCERTAIN", "its not clear, or not acesible to understand, but might be principle", "INACCESSIBLE"),
        ("DROP", "its true, but its woke", "DROPPED_FRAMING"),
        ("DROP", "its true,but more like growth edge", "DROPPED_GROWTH_EDGE"),
    ],
)
def test_the_owners_own_phrases_map_onto_the_ladder(verdict: str, note: str, expected: str) -> None:
    """The nine note shapes the owner actually wrote, every one of them verbatim from the returned sheet."""
    assert key.classify(verdict, note, absence_row=False) == expected


def test_an_explicit_rank_outranks_a_generic_word() -> None:
    """'common general wisdom, BUT STILL SECOND CLASS' contains both words; the owner ranked it, so the rank wins."""
    assert key.classify("KEEP", "common general wisdom, but still second class", absence_row=False) == "SECOND_CLASS"
    assert key.classify("UNCERTAIN", "generic and second class", absence_row=False) == "SECOND_CLASS"


def test_an_unknown_note_fails_loudly_instead_of_being_absorbed() -> None:
    """A phrase the ladder does not know means the owner said something the key cannot represent — refuse, never guess."""
    with pytest.raises(ValueError, match="unclassifiable"):
        key.classify("KEEP", "hmm, quite good actually", absence_row=False)
    with pytest.raises(ValueError, match="unclassifiable"):
        key.classify("UNCERTAIN", "hmm", absence_row=False)


def test_an_unstated_row_is_not_a_verdict() -> None:
    """A blank note on a principle row is silence, and silence must never be read as FIRST_CLASS."""
    with pytest.raises(ValueError, match="unstated"):
        key.classify("UNCERTAIN", "", absence_row=False)
    with pytest.raises(ValueError, match="reason is part of the evidence"):
        key.classify("DROP", "", absence_row=False)


def test_an_absence_row_needs_no_note_but_still_needs_a_decision() -> None:
    """A no-principle row carries no quote, so an undecided one is ABSENCE_UNCONFIRMED — visible, never scored."""
    assert key.classify("UNCERTAIN", "", absence_row=True) == "ABSENCE_UNCONFIRMED"


def test_an_invented_verdict_is_refused() -> None:
    """Only the three words the owner may give are verdicts."""
    with pytest.raises(ValueError, match="KEEP / DROP / UNCERTAIN"):
        key.classify("MAYBE", "", absence_row=True)


def test_the_denominators_add_up_to_the_rows() -> None:
    """A class census that does not sum to the row count hides a lost principle."""
    rows = key.load_rows()
    built = key.build(rows, {})
    per_row = built["denominators"]["per_row"]
    assert sum(per_row.values()) == built["denominators"]["total_rows"] == len(rows)
    assert built["denominators"]["recommended_bar"] == "FIRST_CLASS"
    assert per_row.get("FIRST_CLASS", 0) > 0, "an empty bar would make recall undefined"


def test_every_real_row_classifies_and_the_key_is_stamped() -> None:
    """The contract over the REAL returned sheet: no row is unclassifiable, and the key carries its R14 stamps."""
    built = key.build(key.load_rows(), {})
    assert len(built["principles"]) == len(key.load_rows())
    for principle in built["principles"]:
        assert principle["class"], f"row {principle['row_id']} has no class"
        assert principle["owner_verdict"] in {"KEEP", "DROP", "UNCERTAIN"}
    for field in ("schema_version", "gen_model", "pipeline_commit", "generated_at", "source_sha256"):
        assert built[field], f"the key is missing its R14 stamp {field}"
    json.dumps(built), "the key must be serialisable as the artifact it is written as"


def test_a_distinct_sentence_is_counted_once_per_class() -> None:
    """The second denominator: two rows on one sentence are one piece of evidence, whatever labels they carry."""
    rows = [
        {"row_id": "1", "bundle": "1", "name": "a", "claim": "c1", "quote": "the same sentence about a thing",
         "passage": "1", "quote_status": "FOUND_EXACT", "verdict": "KEEP", "note": ""},
        {"row_id": "2", "bundle": "1", "name": "b", "claim": "c2", "quote": "the same sentence about a thing",
         "passage": "2", "quote_status": "FOUND_EXACT", "verdict": "KEEP", "note": ""},
    ]
    built = build_overlay([], rows)  # empty overlay: the REAL addendum names rows this fixture does not hold
    assert built["denominators"]["per_row"]["FIRST_CLASS"] == 2
    assert built["denominators"]["per_distinct_quote"]["FIRST_CLASS"] == 1
    assert built["denominators"]["total_distinct_quotes"] == 1


def test_the_owner_addendum_overrides_the_sheet() -> None:
    """SETTLED arrives as a LATER owner word for a row the sheet left open; it must win, and say that it won."""
    key = build_overlay([{"row_id": "42", "class": "SECOND_CLASS", "verdict": "KEEP", "note": "settled"}], [
        {"row_id": "42", "bundle": "1", "name": "n", "claim": "c", "quote": "a" * 0, "passage": "1",
         "quote_status": "FOUND_EXACT", "verdict": "UNCERTAIN", "note": "not clear"},
    ])
    row = key["principles"][0]
    assert row["class"] == "SECOND_CLASS"
    assert row["ratified_by"] == "owner-addendum"


def test_an_addendum_row_that_does_not_exist_fails_the_build() -> None:
    """A decision about a row that is not there is not a decision — it is a typo that would silently not apply."""
    with pytest.raises(ValueError, match="do not exist"):
        build_overlay([{"row_id": "999", "class": "FIRST_CLASS"}], [
            {"row_id": "1", "bundle": "1", "name": "n", "claim": "c", "quote": "", "passage": "",
             "quote_status": "", "verdict": "KEEP", "note": ""},
        ])


def test_an_addendum_may_not_decide_one_row_twice(tmp_path: Path) -> None:
    """Two decisions for one row is a contradiction; the build refuses rather than picking a winner."""
    path = tmp_path / "addendum.json"
    path.write_text(json.dumps({"decisions": [{"row_id": "1", "class": "FIRST_CLASS"},
                                              {"row_id": "1", "class": "SECOND_CLASS"}]}))
    with pytest.raises(ValueError, match="twice"):
        key.load_addendum(path)


def test_the_real_addendum_closes_every_owed_row() -> None:
    """The contract over the REAL addendum: after SETTLED, no row may still be owed."""
    built = key.build(key.load_rows(), {})
    per_row = built["denominators"]["per_row"]
    assert per_row.get("INACCESSIBLE", 0) == 0
    assert per_row.get("ABSENCE_UNCONFIRMED", 0) == 0
    assert per_row.get("EMPTY_CONFIRMED", 0) == 5
    assert built["denominators"]["recommended_bar"] == "FIRST_CLASS"
    assert per_row["FIRST_CLASS"] >= 31
