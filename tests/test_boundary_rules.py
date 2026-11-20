#!/usr/bin/env python3
"""test_boundary_rules.py — BUG-1660 controls: the ruled boundary block must speak the LIVE taxonomy.

THE DEFECT THESE PIN. `config/boundary_discriminators.yaml` is injected into the S4 classifier prompt as BINDING
content, and its `default_home` sentences name the label a claim should land on. Measured 2026-11-20: all 10 group
homes and 8 arrow targets name labels the current menu does not offer, and both provenance pins (`menu_hash`,
`taxonomy_sha256`) describe files that no longer exist. D-327 rejected the block ON MEASUREMENT, so the lever is
off — which is exactly why nobody noticed: an inert contract cannot fail a soft instrument.

WHAT THESE CONTROLS PROTECT.
 1. The validator FINDS a dead label (and does not invent one).
 2. It accepts the three declared spellings (`a`, `a / b`, `a, remark`) so a checker cannot manufacture a fault.
 3. An empty/absent block is valid — "no rules" is not a violation, "unresolvable rules" is.
 4. Injection is refused at load time while faults stand (the lever cannot be flipped into a dead label space).
 5. A requested treatment arm whose block is empty RAISES instead of silently equalling the baseline (the D-325
    ruler would otherwise measure two identical prompts and report "no effect").
 6. The boundary file carries ONE switch (the pipeline's) and NO restated taxonomy version (BUG-1657).
"""

from __future__ import annotations

import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

import yaml  # noqa: E402

from pipeline import boundary_rules as BR  # noqa: E402

LIVE = {"design & visual arts", "computing", "software engineering", "human & behavioral science"}


def _block(**over: object) -> dict:
    base = {"default_home": [{"group": "design & visual arts", "sentence": "x"}],
            "boundary_tests": [{"id": "1", "pair": "computing vs software engineering", "rule": "y"}],
            "menu_hash": "m", "taxonomy_sha256": "t"}
    base.update(over)
    return base


def test_a_dead_label_is_found():
    faults = BR.validate(_block(), live=LIVE, live_menu_hash="m", live_taxonomy_sha256="t")
    assert faults == [], faults
    dead = _block(default_home=[{"group": "life & health science", "sentence": "x"}])
    faults = BR.validate(dead, live=LIVE, live_menu_hash="m", live_taxonomy_sha256="t")
    assert len(faults) == 1 and "life & health science" in faults[0], faults


def test_the_three_declared_arrow_spellings_all_resolve():
    """`a` / `a / b` / `a, remark` — the checker must not manufacture a fault out of punctuation."""
    for target in ("software engineering", "computing / software engineering",
                   "software engineering, inside this same group"):
        b = _block(default_home=[{"group": "design & visual arts", "sentence": f"(-> {target})"}])
        assert BR.validate(b, live=LIVE, live_menu_hash="m", live_taxonomy_sha256="t") == [], target


def test_a_comma_inside_a_label_is_not_read_as_a_remark():
    """'computing, ai & information' is ONE name that contains a comma; a split would invent 'computing'."""
    names = BR.named_labels(_block(default_home=[
        {"group": "design & visual arts", "sentence": "x (-> computing, ai & information)"}]))
    assert "computing, ai & information" in names["arrow"], names["arrow"]


def test_an_empty_block_is_valid():
    assert BR.validate({}, live=LIVE, live_menu_hash="m", live_taxonomy_sha256="t") == []


def test_a_stale_pin_is_a_fault():
    faults = BR.validate(_block(menu_hash="old"), live=LIVE, live_menu_hash="new", live_taxonomy_sha256="t")
    assert len(faults) == 1 and "menu_hash" in faults[0]
    faults = BR.validate(_block(taxonomy_sha256="old"), live=LIVE, live_menu_hash="m", live_taxonomy_sha256="new")
    assert len(faults) == 1 and "taxonomy_sha256" in faults[0]


def test_the_live_block_is_measurably_dead_against_the_live_menu():
    """The finding itself, as a control: the shipped block must not be re-enableable without re-authoring.

    This control will RED the day someone re-authors the block against the live menu — which is the correct signal
    to update the counts here, because the bug's premise will have become false.
    """
    from pipeline.closed_menu import menu_hash, render_closed_menu
    tax_path = REPO / "config" / "taxonomy.yaml"
    block = yaml.safe_load((REPO / "config" / "boundary_discriminators.yaml").read_text(encoding="utf-8"))
    faults = BR.validate(
        block,
        live=BR.live_names(render_closed_menu(), yaml.safe_load(tax_path.read_text(encoding="utf-8"))),
        live_menu_hash=menu_hash(),
        live_taxonomy_sha256=BR.taxonomy_sha256(tax_path),
    )
    dead_homes = [f for f in faults if f.startswith("default_home:")]
    assert len(dead_homes) == 10, f"expected the 10 measured dead group homes, got {len(dead_homes)}: {faults}"


def test_the_file_carries_one_switch_and_no_version_copy():
    block = yaml.safe_load((REPO / "config" / "boundary_discriminators.yaml").read_text(encoding="utf-8"))
    assert "enabled" not in block, (
        "a second switch lets the file read `enabled: true` while the pipeline has the lever off (BUG-1660)"
    )
    assert "taxonomy_version" not in block, "the PART 3 header renders the live version; a copy is drift (BUG-1657)"


def test_a_requested_treatment_arm_cannot_silently_equal_the_baseline():
    src = (REPO / "pipeline" / "stage4_merged_call.py").read_text(encoding="utf-8")
    assert "boundary=True was requested but no boundary block is assembled" in src
    assert "Boundary injection anchor not unique" in src or "anchor not unique" in src


def test_the_loader_refuses_to_inject_a_dead_block():
    src = (REPO / "pipeline" / "stage4_merged_call.py").read_text(encoding="utf-8")
    assert "refusing to inject {len(_faults)} fault(s) as BINDING prompt content" in src, (
        "the fail-closed guard at the only injection site was removed"
    )


def test_the_block_declares_its_own_retirement():
    """D-3610: retirement is a FACT IN THE FILE, not a comment — so a reader (and the loader) can see it."""
    block = yaml.safe_load((REPO / "config" / "boundary_discriminators.yaml").read_text(encoding="utf-8"))
    assert str(block.get("status") or "").lower() == "retired"
    assert block.get("retired_by") == "D-3610" and block.get("retired_on")


def test_the_loader_refuses_a_retired_block_by_name():
    """The refusal must name the DECISION, not list 20 faults — re-enabling has to look like a decision."""
    src = (REPO / "pipeline" / "stage4_merged_call.py").read_text(encoding="utf-8")
    assert '== "retired"' in src and "is RETIRED " in src
    assert "Un-retire it AND re-author it against the live menu" in src


def test_retirement_does_not_require_deleting_the_evidence():
    """The 10 pairwise tests still resolve; keeping them is the difference between retiring and destroying."""
    from pipeline.closed_menu import render_closed_menu
    block = yaml.safe_load((REPO / "config" / "boundary_discriminators.yaml").read_text(encoding="utf-8"))
    tax = yaml.safe_load((REPO / "config" / "taxonomy.yaml").read_text(encoding="utf-8"))
    live = BR.live_names(render_closed_menu(), tax)
    dead_pairs = [p for p in BR.named_labels(block)["pair"] if p.lower() not in live]
    assert dead_pairs == [], f"the retained pairwise evidence no longer resolves: {dead_pairs}"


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
    print(f"\n{'✅' if not bad else '❌'} test_boundary_rules: {len(tests) - bad}/{len(tests)} controls held")
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(_main())
