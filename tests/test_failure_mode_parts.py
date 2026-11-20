#!/usr/bin/env python3
"""GATE 2 (approved 2026-11-20) — failure_mode must have THREE NAMED PARTS, composed, or be refused.

THE DEFECT THIS CLOSES (BUG-1652). `failure_mode` is declared as three parts — when it fails, why it breaks,
what happens instead — and the writer asked for them in ONE string. Measured on 17 post-fix rows: the
condition opener appeared 17/17, a why-marker 2/17, a consequence-marker 7/17, and ALL THREE 0/17. The
writer-style receipt could not see it either: it scores `sentences<2`, so a row that says "The principle fails
when X, or when Y" passes punctuation and still carries no consequence (D-3273: a verdict may not claim more
than its instrument).

WHY PARTS AND NOT A RE-PUNCTUATOR. The obvious repair — deterministically re-punctuate the single string into
sentences — was written, measured and REFUSED: the dominant failing shape is two alternative CONDITIONS, so
splitting at the comma yields two conditions and no third part. The gate would have gone green while the text
still lacked the consequence. Asking for the parts removes the possibility instead of measuring around it.

THE CONTRACT. `config/content_types.yaml#writer_style.fields.failure_mode.parts` declares the three keys and
their order (ONE home, C12/C21). The prompts render the requirement from `prompt_lines`; S4 COMPOSES the
sentence at assembly; a part that is absent refuses the row through the existing D2488 quarantine path rather
than publishing two thirds of a failure mode.

Run:  "$(sh scripts/resolve_python.sh | tail -1)" -m pytest tests/test_failure_mode_parts.py -q
      "$(sh scripts/resolve_python.sh | tail -1)" tests/test_failure_mode_parts.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

import pipeline.content_types as CT  # noqa: E402
import pipeline.stage4_merged_call as MC  # noqa: E402

GOOD = {
    "failure_mode_condition": "the niche is too small to sustain a business",
    "failure_mode_why": "concentrated resources create overhead that cannot be recovered",
    "failure_mode_instead": "competitors ignore the market entirely and the focus becomes waste",
}


def test_spec_declares_three_ordered_parts():
    spec = CT.failure_mode_parts_spec()
    assert spec["order"] == ["condition", "why_it_breaks", "what_happens_instead"]
    assert set(spec["keys"]) == set(spec["order"])


def test_compose_emits_three_sentences_from_three_parts():
    text, complete = CT.compose_failure_mode(GOOD)
    assert complete is True
    # the contract form opens the first sentence and each part ends with a full stop
    assert text.lower().startswith("the principle fails when ")
    assert text.count(".") >= 3
    assert "concentrated resources create overhead" in text
    assert "competitors ignore the market" in text


def test_compose_is_deterministic():
    assert CT.compose_failure_mode(GOOD) == CT.compose_failure_mode(dict(GOOD))


def test_a_missing_part_is_incomplete_never_half_composed():
    for missing in ("failure_mode_condition", "failure_mode_why", "failure_mode_instead"):
        partial = {k: v for k, v in GOOD.items() if k != missing}
        text, complete = CT.compose_failure_mode(partial)
        assert complete is False, f"{missing} absent must not compose"
        assert text == "", "an incomplete set must compose NOTHING (no two-thirds sentence)"


def test_blank_part_is_incomplete():
    blank = dict(GOOD, failure_mode_why="   ")
    _text, complete = CT.compose_failure_mode(blank)
    assert complete is False


def test_legacy_single_string_is_never_upgraded_into_a_fake_three_part():
    """MUTANT: a legacy `failure_mode` string must NOT be silently accepted as complete."""
    legacy = {"failure_mode": "The principle fails when X, or when Y."}
    text, complete = CT.compose_failure_mode(legacy)
    assert complete is False
    assert text == ""


def test_the_one_writer_home_asks_for_the_three_keys():
    block = CT.writer_style_prompt_block()
    for key in CT.failure_mode_parts_spec()["keys"].values():
        assert key in block, f"the ONE writer home does not ask for {key}"


def test_both_live_prompts_carry_the_three_keys():
    keys = CT.failure_mode_parts_spec()["keys"].values()
    for name, text in (("merged", MC.MERGED_CRIBS_CLASSIFY_SYSTEM), ("batch", MC.BATCH_CRIBS_CLASSIFY_SYSTEM)):
        for key in keys:
            assert key in text, f"{name} prompt does not request {key}"


def test_empty_spec_refuses_instead_of_composing_nothing():
    """MUTANT: an emptied config must raise, not return an empty spec (C16)."""
    saved = CT._CT
    try:
        CT._CT = {"writer_style": {"fields": {"failure_mode": {}}}}
        with pytest.raises(RuntimeError):
            CT.failure_mode_parts_spec()
    finally:
        CT._CT = saved


def test_condition_sentence_capital_is_folded_into_the_opener():
    """Measured on the 12-row GATE 2 probe: "fails when The system lacks" — mechanically right, unreadable."""
    text, ok = CT.compose_failure_mode(dict(GOOD, failure_mode_condition="The system lacks verification"))
    assert ok is True
    assert "fails when the system lacks verification" in text


def test_a_proper_noun_survives_the_fold():
    """MUTANT: blanket lowercasing would corrupt names — only the declared sentence-start words are folded."""
    text, _ = CT.compose_failure_mode(dict(GOOD, failure_mode_condition="Apple's review process fails"))
    assert "Apple's review process" in text
    assert "apple's" not in text


def test_an_echoed_opener_is_not_doubled():
    text, _ = CT.compose_failure_mode(dict(GOOD, failure_mode_condition="The principle fails when the niche is tiny"))
    assert text.count("The principle fails when") == 1


def test_the_composed_shape_is_persisted_by_the_record_builder():
    """A stamp on fb_data that never reaches the row is D-2938 (computed then discarded) — measured: all 12 probe
    rows carried `failure_mode_shape: None` because the record builder listed explicit keys and omitted it."""
    src = (REPO / "pipeline" / "stage4_merge.py").read_text(encoding="utf-8")
    assert '"failure_mode_shape": fb_data.get(' in src, "the record builder drops the shape stamp again"
    assert '"writer_contract_generation": S4_WRITER_CONTRACT_GENERATION' in src


def _main() -> int:
    fails: list[str] = []
    names = [n for n, f in sorted(globals().items()) if n.startswith("test_") and callable(f)]
    for name in names:
        try:
            globals()[name]()
            print(f"  ✅ {name}")
        except AssertionError as exc:
            print(f"  ❌ {name}: {exc}")
            fails.append(name)
        except Exception as exc:  # noqa: BLE001
            print(f"  ❌ {name}: {type(exc).__name__}: {exc}")
            fails.append(name)
    print()
    if fails:
        print(f"❌ test_failure_mode_parts: {len(fails)}/{len(names)} control(s) FAILED")
        return 1
    print(f"✅ test_failure_mode_parts: {len(names)}/{len(names)} controls held")
    return 0


if __name__ == "__main__":
    raise SystemExit(_main())
