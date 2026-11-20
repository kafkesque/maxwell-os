#!/usr/bin/env python3
"""test_writer_contract_digest.py — GATE 1b controls: the generation must describe the contract that EXISTS.

THE FUTURE TAX THESE CLOSE. GATE 1 (BUG-1654) trusts a row only when `writer_contract_generation` matches the live
value. That number is one a human must REMEMBER to bump, and this repository has already been bitten by exactly that
shape: BUG-1657 is five copies of one version literal, one of which a maintenance script existed to keep in sync and
which had still drifted. A gate whose correctness rests on memory is a gate that is green until it is not.

GATE 1b makes the identity MACHINE-CHECKED. `pipeline.content_types.writer_contract_digest()` hashes the canonical
JSON of `config/content_types.yaml#writer_style`; `pipeline/stage4_merge` refuses to import when that differs from
`stage4.writer_contract_digest`. So the only way to change what S4 writes is to move the digest — and re-stamping the
digest without bumping the generation is a visible, reviewable act rather than an omission.

WHY CANONICAL JSON. A comment, a reordering or a reformat must NOT redden the gate (that would teach people to
re-stamp reflexively, which is how a gate becomes noise); a changed FORM must. Sorted keys + no whitespace is the
declared rule, and one control here proves a reformat is invisible.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

import yaml  # noqa: E402

from pipeline import content_types as CT  # noqa: E402
from pipeline import pipeline_paths as PP  # noqa: E402


def test_the_declared_digest_is_the_live_one():
    assert CT.writer_contract_digest() == PP.S4_WRITER_CONTRACT_DIGEST, (
        "stage4.writer_contract_digest does not describe the live contract — S4 would refuse to start"
    )


def test_the_digest_is_a_sha256_and_the_generation_is_positive():
    assert re.fullmatch(r"[0-9a-f]{64}", CT.writer_contract_digest())
    assert isinstance(PP.S4_WRITER_CONTRACT_GENERATION, int) and PP.S4_WRITER_CONTRACT_GENERATION >= 1


def test_a_changed_form_moves_the_digest():
    """MUTANT: the digest must be a function of the CONTRACT, not a constant."""
    before = CT.writer_contract_digest()
    saved = CT._CT["writer_style"]["fields"]["application"]["shapes"][0]["statement"]
    try:
        CT._CT["writer_style"]["fields"]["application"]["shapes"][0]["statement"] = "When [x], do [y]."
        assert CT.writer_contract_digest() != before, "a changed shape statement did not move the digest"
    finally:
        CT._CT["writer_style"]["fields"]["application"]["shapes"][0]["statement"] = saved
    assert CT.writer_contract_digest() == before, "the digest did not return to its value after the mutant"


def test_a_reformat_does_not_move_the_digest():
    """A gate that reddens on whitespace teaches people to re-stamp without looking."""
    block = yaml.safe_load((REPO / "config" / "content_types.yaml").read_text(encoding="utf-8"))["writer_style"]
    reformatted = json.loads(json.dumps(block))          # round-trip: same content, different object identity
    a = CT.writer_contract_digest()
    saved = CT._CT["writer_style"]
    try:
        CT._CT["writer_style"] = reformatted
        assert CT.writer_contract_digest() == a
    finally:
        CT._CT["writer_style"] = saved


def test_an_absent_contract_block_raises():
    saved = CT._CT.get("writer_style")
    try:
        CT._CT.pop("writer_style", None)
        try:
            CT.writer_contract_digest()
        except RuntimeError as e:
            assert "no home" in str(e)
        else:
            raise AssertionError("an absent writer_style block produced a digest instead of failing closed")
    finally:
        CT._CT["writer_style"] = saved


def test_stage4_refuses_to_start_when_the_two_disagree():
    src = (REPO / "pipeline" / "stage4_merge.py").read_text(encoding="utf-8")
    assert "_LIVE_WRITER_CONTRACT_DIGEST: str = writer_contract_digest()" in src
    assert "GATE 1b (BUG-1654): the writer contract has MOVED but its generation has not." in src


def test_the_declaration_names_both_homes():
    """A refusal that does not say WHERE to fix it is a puzzle, not a gate (D-2644)."""
    cfg = yaml.safe_load((REPO / "config" / "pipeline_config.yaml").read_text(encoding="utf-8"))
    block = cfg["stage4"]
    assert "writer_contract_digest" in block and "writer_contract_generation" in block
    src = (REPO / "pipeline" / "stage4_merge.py").read_text(encoding="utf-8")
    assert "config/pipeline_config.yaml#stage4.writer_contract_digest" in src
    assert "config/content_types.yaml#writer_style" in src


def _main() -> int:
    tests = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_") and callable(f)]
    bad = 0
    for name, fn in tests:
        try:
            fn()
            print(f"  ✅ {name}")
        except Exception as e:  # noqa: BLE001 - a control reports
            print(f"  ❌ {name}: {type(e).__name__}: {e}")
            bad += 1
    print(f"\n{'✅' if not bad else '❌'} test_writer_contract_digest: {len(tests) - bad}/{len(tests)} controls held")
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(_main())
