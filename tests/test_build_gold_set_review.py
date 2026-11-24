"""Controls for scripts/build_gold_set_review.py — the cross-seat corroboration ladder.

Each control names a way the ladder could be SILENTLY WRONG, because a wrong corroboration does not look wrong: it
looks like consensus, and consensus is the thing the sheet is asked to report.
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import build_gold_set_review as build  # noqa: E402

SENTENCE = "the key was to break down the question with more questions like what would have to be true for this"


def _seat_file(directory: Path, stem: str, bundle: str, principles: list[dict]) -> Path:
    """Write one seat file holding one bundle object."""
    path = directory / f"{stem}.jsonl"
    obj = {"cluster_id": f"cluster_{bundle}", "none": not principles, "principles": principles}
    path.write_text(json.dumps(obj) + "\n", encoding="utf-8")
    return path


def _row(**kw: str) -> dict[str, str]:
    """Return a row with the sheet's defaults, overridden by kw."""
    base = {
        "row_id": "1", "sheet": "KEY", "bundle": "100", "seat": "claude", "also_seats": "",
        "name": "n", "claim": "a claim about breaking a question down into more questions",
        "quote": SENTENCE, "passage": "1", "quote_status": "FOUND_EXACT", "verdict": "", "note": "",
    }
    base.update(kw)
    return base


def test_seat_key_removes_only_a_run_suffix() -> None:
    """The run number is not the seat: `claude_003` IS claude, while `claude_prime` is a different seat."""
    assert build.seat_key("claude_003") == "claude"
    assert build.seat_key("nvidia_ultra550b_005") == "nvidia_ultra550b"
    assert build.seat_key("claude") == "claude"
    assert build.seat_key("claude_prime") == "claude_prime"
    assert build.seat_key("claude_0071") == "claude_0071", "a 4-digit suffix is not a run number"


def test_a_seat_never_corroborates_itself(tmp_path: Path) -> None:
    """THE controlling defect: the sheet says `claude`, the file is `claude_003`, and comparing them by spelling
    made Claude corroborate its own 84 rows at score 1.000 (MEASURED, caught before this script ever wrote a file).
    """
    principle = {"name": "n", "claim": "a claim", "quote": SENTENCE, "passage_index": 1}
    _seat_file(tmp_path, "claude_003", "100", [principle])
    seats = build.load_seat_principles(tmp_path)
    others, absent = build.corroborators(_row(seat="claude"), seats)
    assert others == [], "the same seat's own file counted as an independent corroborator"
    assert absent == 0


def test_an_independent_seat_quoting_the_same_sentence_corroborates(tmp_path: Path) -> None:
    """The positive case: a DIFFERENT seat, the same sentence with a different lead-in, scores above the bar."""
    _seat_file(tmp_path, "claude_003", "100", [{"name": "n", "claim": "x", "quote": SENTENCE, "passage_index": 1}])
    _seat_file(tmp_path, "kimi_003", "100", [
        {"name": "m", "claim": "y", "quote": "Fermi knew people could do better and " + SENTENCE, "passage_index": 1},
    ])
    seats = build.load_seat_principles(tmp_path)
    others, _ = build.corroborators(_row(), seats)
    assert others == ["kimi"]


def test_unrelated_text_never_clears_the_bar() -> None:
    """A loose matcher inflates consensus in the flattering direction, so the bar must reject a different sentence."""
    assert build.covers(SENTENCE, "pricing has two parts analyse the situation then choose a structure") < 0.5
    assert build.covers(SENTENCE, "Fermi knew people could do better and " + SENTENCE) >= 0.95


def test_a_fabricated_quote_is_dropped_even_when_corroborated() -> None:
    """Evidence that is not in the source cannot be rescued by agreement."""
    proposed, reason = build.propose(_row(quote_status="NOT_IN_SOURCE"), {"a": 1}, 0)
    assert proposed == "DROP"
    assert "not in source" in reason


def test_verbatim_but_single_seat_is_REVIEW_never_an_automatic_KEEP() -> None:
    """The owner's rule taken to its limit: no consensus is NOT evidence of falsity, so it may never auto-DROP —
    and it may not auto-KEEP either, because a rare-and-true principle looks identical to a trivial one."""
    proposed, reason = build.propose(_row(), [], 0)
    assert proposed == "REVIEW"
    assert "single-seat" in reason


def test_a_dropped_row_can_never_be_proposed_on_absence() -> None:
    """An ABSENCE row is a claim about a LABEL, not text; it needs witnesses, and two are not enough."""
    empty = _row(sheet="EMPTY", seat="all seats", quote="", claim="confirm this bundle teaches no general principle")
    assert build.propose(empty, [], 2)[0] == "KEEP", "1 own seat + 2 witnesses = 3, the declared bar"
    assert build.propose(empty, [], 1)[0] == "REVIEW"


def test_a_rebuild_preserves_the_humans_word_and_every_row(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The machine proposes; it may never overwrite a filled verdict, drop a row, or renumber one."""
    sheet = tmp_path / "sheet.csv"
    rows = [
        _row(row_id="1", verdict="DROP", note="too specific"),
        _row(row_id="2", verdict="", note=""),
    ]
    with sheet.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(build.FIELDS), extrasaction="ignore", lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow(row)
    _seat_file(tmp_path, "kimi_003", "100", [
        {"name": "m", "claim": "y", "quote": SENTENCE, "passage_index": 1},
    ])
    seats = build.load_seat_principles(tmp_path)
    enriched = build.enrich(rows, seats)
    build.write_sheet(sheet, enriched)
    back = list(csv.DictReader(sheet.open(encoding="utf-8", newline="")))
    assert [r["row_id"] for r in back] == ["1", "2"], "a row was lost or renumbered"
    assert back[0]["verdict"] == "DROP" and back[0]["note"] == "too specific", "the human's word was overwritten"
    assert back[1]["proposed"] == "KEEP" and back[1]["corroborated_n"] == "1"


def test_every_real_row_gets_a_non_blank_proposal() -> None:
    """The contract over the REAL sheets: no row may be left in an unstated state (a blank is a silent pass)."""
    seats = build.load_seat_principles()
    assert seats, "no seat file found; this control would pass vacuously"
    for sheet in (build.KEY_SHEET, build.EXTRA_SHEET):
        rows = list(csv.DictReader(sheet.open(encoding="utf-8", newline="")))
        enriched = build.enrich(rows, seats)
        assert len(enriched) == len(rows)
        for row in enriched:
            assert row["proposed"] in {"KEEP", "DROP", "REVIEW"}, f"{sheet.name} row {row['row_id']} is blank"
            assert row["reason"].strip(), f"{sheet.name} row {row['row_id']} carries a proposal with no reason"
