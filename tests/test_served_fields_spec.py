#!/usr/bin/env python3
"""tests/test_served_fields_spec.py — the paired contract for specs/served_fields.spec.md (D-2978).

One test per invariant, named in the spec. The tests drive the rail's PURE classifier (`verdict_for`) as known
answers, the rail's own AST scan, the declaration that is the ONE home, the LIVE verdict, and the ledger↔cache arm
(the formula imported, never restated).
"""
from __future__ import annotations

import ast
import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SPEC = PROJECT_ROOT / "specs" / "served_fields.spec.md"
SRC = PROJECT_ROOT / "scripts" / "check_served_fields.py"
PARITY = PROJECT_ROOT / "scripts" / "check_feedback_parity.py"
DECLARATION = PROJECT_ROOT / "config" / "served_fields.yaml"
FEEDBACK_POLICY = PROJECT_ROOT / "config" / "feedback.yaml"
FEEDBACK_SRC = PROJECT_ROOT / "pipeline" / "feedback.py"

_spec = importlib.util.spec_from_file_location("check_served_fields", SRC)
sf = importlib.util.module_from_spec(_spec)
assert _spec and _spec.loader
_spec.loader.exec_module(sf)

DECL = yaml.safe_load(DECLARATION.read_text())
VOCAB = set(DECL["owner_word"]["vocabulary"])
#: DERIVED FROM THE DECLARATION, never restated (D-2646/BUG-589): the test used to carry its own copy of the flag
#: vocabulary, so adding a status in config made the spec silently wrong - the second-home class this whole file guards.
FLAGGED_DERIVED = {f"derivations:{s}" for s in DECL["flagged_status"]["derived"]}


def _state(**kw) -> dict:
    base: dict = {"field": "f", "surfaces": ["mcp"], "flags": ["derivations:dead_but_read"]}
    base.update(kw)
    return base


def _live() -> tuple[int, str]:
    """Run the LIVE rail - the claim is the exit code and the text, not an abstraction."""
    proc = subprocess.run(
        [sys.executable, str(SRC)], capture_output=True, text=True, cwd=str(PROJECT_ROOT), check=False
    )
    return proc.returncode, proc.stdout + proc.stderr


# ── INV-1 — an advertised field is a CLAIM, read from the AST ────────────────────────────────────────────────────

def test_the_scan_reads_the_ast_and_joins_the_store() -> None:
    """INV-1: the payload's own keys are found, and only the ones that name a store column count."""
    columns = sf.columns_of_store()
    found = sf.advertised_fields("maxwell_mcp_server.py", "dict_keys", columns)
    assert "confidence_score" in found, sorted(found)
    #: D-2993/T-107: the retired scalar and the bare feedback column LEFT this payload. The machine proof of a
    #: retirement is that the AST scan - which reads the payload's OWN keys - no longer finds them (INV-12).
    assert "borp_score" not in found, "the retired borp_score scalar is still advertised by the MCP payload"
    assert "feedback_score" not in found, sorted(found)
    assert "rank" not in found, "a payload key that names no store column is STRUCTURE, not a claim"


def test_a_comment_cannot_advertise_a_field(tmp_path: Path) -> None:
    """INV-1: a mention in a comment or a docstring is not an advertisement (the AST, not the text)."""
    rel = "temp_advert_probe.py"
    probe = PROJECT_ROOT / rel
    probe.write_text('"""borp_score lives here"""\n# borp_score in a comment\nX = {"other": 1}\n')
    try:
        found = sf.advertised_fields(rel, "dict_keys", sf.columns_of_store())
        assert "borp_score" not in found, found
    finally:
        probe.unlink()


# ── INV-2 — a flagged advertised field must carry a declaration ──────────────────────────────────────────────────

def test_an_undeclared_advert_is_refused() -> None:
    """INV-2: an advertised field a register flags, with no disposition, is a DEFECT (the BUG-511 family)."""
    verdict, detail = sf.verdict_for(_state(), VOCAB)
    assert verdict == sf.DEFECT_UNDECLARED, detail
    assert "BUG-511" in detail


# ── INV-3 — the owner word is vocabulary-checked and SIGNED ──────────────────────────────────────────────────────

def test_a_word_outside_the_vocabulary_is_refused() -> None:
    """INV-3: a token no reader implements is refused BY NAME (the T-101 lesson)."""
    verdict, detail = sf.verdict_for(_state(declared={"word": "drop", "anchor": "x"}), VOCAB)
    assert verdict == sf.DEFECT_WORD, detail


def test_an_unsigned_word_is_refused() -> None:
    """INV-3: a word with no anchor is not a rule."""
    verdict, detail = sf.verdict_for(_state(declared={"word": "retire", "anchor": ""}), VOCAB)
    assert verdict == sf.DEFECT_ANCHOR, detail


def test_a_pending_word_is_owner_owed_and_a_written_word_is_owed_until_it_lands() -> None:
    """INV-3/INV-6: pending and written-but-not-landed are BOTH owner-owed (loud), never silently OK."""
    pending, _ = sf.verdict_for(_state(declared={"word": "pending", "anchor": "", "owed": "T-107"}), VOCAB)
    written, _ = sf.verdict_for(_state(declared={"word": "retire", "anchor": "owner 2026-10-13"}), VOCAB)
    assert (pending, written) == (sf.OWNER_OWED, sf.OWNER_OWED)


# ── INV-4 — a declaration tracks its subject in BOTH directions ──────────────────────────────────────────────────

def test_a_stale_declaration_is_refused() -> None:
    """INV-4: a declaration whose subject no surface advertises is an assertion (BUG-488/D-405)."""
    verdict, detail = sf.verdict_for(
        {"field": "ghost", "surfaces": [], "flags": [], "declared": {"word": "retire", "anchor": "x"}}, VOCAB
    )
    assert verdict == sf.DEFECT_STALE, detail


def test_an_acknowledgement_must_still_be_advertised() -> None:
    """INV-4: the same rule for a SOURCE-owned row, in the other direction."""
    live, _ = sf.verdict_for(
        _state(field="jargon", flags=["store_columns:status=debt"], acknowledged={"owned_by": "x"}), VOCAB
    )
    stale, _ = sf.verdict_for(
        {"field": "jargon", "surfaces": [], "flags": [], "acknowledged": {"owned_by": "x"}}, VOCAB
    )
    assert (live, stale) == (sf.ACKNOWLEDGED, sf.DEFECT_STALE)


# ── INV-5 — a promotion names a home that RESOLVES ───────────────────────────────────────────────────────────────

def test_a_promotion_must_name_a_resolving_home() -> None:
    """INV-5: a missing home is a DEFECT; the declared promotion's home resolves in the tree."""
    verdict, detail = sf.verdict_for(
        _state(home_ok=False, declared={"word": "promote corroboration", "anchor": "x"}), VOCAB
    )
    assert verdict == sf.DEFECT_HOME, detail
    home = DECL["promotions"]["corroboration"]["home"]
    assert sf.home_exists(home), f"{home} does not resolve"


# ── INV-6 — the debt is loud, not fatal, and shrink-only ─────────────────────────────────────────────────────────

def test_the_debt_is_loud_not_fatal_and_shrink_only() -> None:
    """INV-6: rc 2 with debt == ceiling; the ceiling may never be raised by an edit, and the floor is 0."""
    rc, out = _live()
    declared_fields = {str(row["field"]) for row in DECL["declared"]}
    assert DECL["coverage"]["min_declared_debt"] == 0
    assert DECL["coverage"]["max_declared_debt"] == len(declared_fields), (
        "the ceiling is born at the MEASURED debt; raising it later is a DECISION (C12/D-2644)"
    )
    assert rc == 2, out
    assert f"{len(declared_fields)} declared-absent advertised" in out, out
    assert "0 undeclared, 0 stale" in out, out
    for field in declared_fields:
        assert f"owed: {field}:" in out, f"{field} is declared but the rail does not report it as owed"


def test_every_declared_row_names_a_flag_a_register_actually_raises() -> None:
    """INV-6/INV-2: a declaration must cite the register reason it answers (no invented defects)."""
    flags = sf.register_flags(DECL)
    for row in DECL["declared"]:
        assert flags.get(str(row["field"])), f"{row['field']} is declared but no register flags it"
        assert any(f in FLAGGED_DERIVED or f.startswith("store_columns:") for f in flags[str(row["field"])])


# ── INV-7 — the loop is RETIRED and the guard proves the ABSENCE (D-3555) ────────────────────────────────────────

def test_the_retirement_guard_fires_and_the_formula_is_gone() -> None:
    """INV-7 (D-3555): the guard's known answers fire, and the formula it used to defend NO LONGER EXISTS.

    This test used to drive `declared_aggregate` - the formula that turned ledger ratings into the cache. The
    formula, the producer and the cache writer were deleted with the loop, so the assertion is now BOTH ways: the
    guard fires on the absence, AND the retired symbols are unimportable (a half-retirement would leave a formula
    with no caller, which C19 forbids and which invites a future reader to "just wire it up").
    """
    spec = importlib.util.spec_from_file_location("check_feedback_parity", PARITY)
    cp = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(cp)
    assert cp.controls() == [], cp.controls()
    from pipeline import feedback as fb

    for gone in ("declared_aggregate", "record_feedback", "_update_fb_aggregates", "_ensure_feedback_table",
                 "get_retirement_candidates", "FEEDBACK_TABLE"):
        assert not hasattr(fb, gone), f"D-3555 retired {gone}; a survivor is the loop half-deleted"


def test_the_rail_owns_no_formula_and_reads_no_ledger() -> None:
    """INV-7 (D-3555): the guard is an ABSENCE check - it may not carry an aggregate or touch the module's wiring."""
    src = PARITY.read_text()
    tree = ast.parse(src)
    assert not any(
        isinstance(node, ast.FunctionDef) and "aggregate" in node.name.lower() for node in ast.walk(tree)
    ), "the guard owns no aggregate: the loop's formula was deleted, not relocated (D-2646)"
    assert "pipeline.feedback" not in src, (
        "the guard must not import the serving module - it asserts the STORE's shape, and an import would couple the"
        " retirement proof to the code it retired"
    )
    main = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "main")
    assert "mode=ro" in src and "uri=True" in src, (
        "the live arm must open the store READ-ONLY (the store carries a vec0 table; D-2915/BUG-1346)"
    )
    assert "live()" in ast.unparse(main), "the live arm must call the same guard the controls drive"


# ── INV-8 — absence is NULL, never hollow, DECLARED, and now PERMANENT ───────────────────────────────────────────

def test_the_absence_is_permanent_and_declared() -> None:
    """INV-8 (D-2957/D-3555): the absence shape holds, the retired blocks are GONE, and the SURVIVOR is declared."""
    policy = yaml.safe_load(FEEDBACK_POLICY.read_text())
    assert policy["absence"]["shape"] == "feedback_score IS NULL AND feedback_count = 0"
    assert policy["absence"]["permanent"] is True, "D-3555: nothing can ever write the score again"
    for key in ("ledger", "aggregate", "thresholds"):
        assert key not in policy, (
            f"D-3555 retired `{key}`; a surviving block is a policy nothing enforces (C19) and it re-opens the door"
            " scripts/check_feedback_parity.py holds shut"
        )
    assert policy["retirement"]["decision"] == "D-3555"
    assert policy["retirement"]["measured_nonnull_scores"] == 0
    # BOTH DIRECTIONS: the retirement must not have swept away the SURVIVOR (the ranking's neutral prior).
    assert policy["serving"]["neutral_prior"] == 0.5
    from pipeline.feedback import feedback_wire

    wire = feedback_wire({"feedback_score": None, "feedback_count": 0})
    assert wire["state"] == "no_feedback" and wire["score"] is None and wire["effective"] == 0.5


# ── INV-9 — a failed read is never a healthy verdict ────────────────────────────────────────────────────────────

def test_a_failed_read_reports_unmeasured(tmp_path: Path) -> None:
    """INV-9: the tri-state - an error can never be read as 'this FB is fine' (C16)."""
    from pipeline.feedback import get_fb_feedback_stats

    stats = get_fb_feedback_stats("fb-does-not-exist", tmp_path / "empty.db")
    assert stats["state"] == "unmeasured", stats
    assert stats["needs_retirement"] is None and stats["needs_boost"] is None, stats
    assert stats.get("error")


def test_the_surviving_policy_has_one_home_and_no_code_default() -> None:
    """INV-8/INV-9 (C12/D-2644/D-3555): the read is fail-closed, and the RETIRED keys are unreachable."""
    src = FEEDBACK_SRC.read_text()
    for literal in ("RETIREMENT_THRESHOLD", "RETIREMENT_MIN_FEEDBACKS", "BOOST_THRESHOLD"):
        assert literal not in src, f"{literal} is a policy value with no home (C12)"
    assert "no default" in src.lower() or "fail-closed" in src
    from pipeline import feedback as fb

    # BOTH DIRECTIONS: a retired key is UNREACHABLE through the same fail-closed read that serves the survivor.
    with pytest.raises(KeyError):
        fb.declared("ledger.table")
    with pytest.raises(KeyError):
        fb.declared("thresholds.retirement.not_a_key")
    assert fb.declared("serving.neutral_prior") == 0.5

# ── INV-10 — a granted owner word is JOINED to the thing it names, never restated ─────────────────────────────────

def test_the_tier_word_is_joined_to_the_measure_it_names() -> None:
    """INV-10 (T-118): the tier vocabulary must be the MEASURE's own, and the word must be SIGNED."""
    policy = DECL.get("tier_policy")
    assert isinstance(policy, dict), "T-118 is granted: the declaration must carry the tier policy"
    assert policy["word"] == "tier" and policy["word"] in sf.TIER_WORDS
    assert str(policy.get("granted") or "").strip(), "an unsigned word is not a rule (T-101)"
    assert str(policy.get("granted_by") or "").strip()
    rel, _, symbol = str(policy["vocabulary_home"]).partition("::")
    tokens = sf.symbol_literals(rel, symbol)
    assert set(policy["vocabulary"]) <= tokens, "a tier token living only in config is a RIVAL definition (C12)"
    joined = sf.tier_faults(policy, tokens, sf.home_exists(policy["vocabulary_home"]), sf.home_exists(policy["accessor"]))
    assert joined == [], joined
    rival = {**policy, "vocabulary": [*policy["vocabulary"], "gold"]}
    assert sf.tier_faults(rival, tokens, True, True), "a tier defined in config must be REFUSED, not tolerated"
    rc, out = _live()
    assert sf.DEFECT_TIER not in out, out
    assert rc != 1, out

# ── INV-11 — a WIRE SHAPE has ONE home: the builder, joined to the declaration ──────────────────────────────────

def test_the_wire_shapes_equal_the_builders_that_emit_them() -> None:
    """INV-11 (D-2993/D-2994): the declared keys must BE the builder's keys, for both contracts."""
    feedback_policy = yaml.safe_load(FEEDBACK_POLICY.read_text())
    tuple_keys = sf.module_tuple("pipeline/corroboration.py", "TUPLE_KEYS")
    wire_keys = sf.module_tuple("pipeline/feedback.py", "WIRE_KEYS")
    assert tuple_keys == DECL["promotions"]["corroboration"]["keys"], "a shape restated in config is the BUG-499 class"
    assert wire_keys == feedback_policy["wire"]["keys"]
    assert sf.shape_faults(DECL, feedback_policy, tuple_keys, wire_keys) == []
    assert sf.shape_faults(DECL, feedback_policy, tuple_keys, [*wire_keys, "drifted"]), "a drift must be SEEN to fire"


def test_the_corroboration_builder_publishes_a_measure_and_never_a_default() -> None:
    """INV-11: an unrated row publishes `independence: null` - not `weak`, not 0.0 (D-2957)."""
    from pipeline.corroboration import corroboration_tuple

    unrated = corroboration_tuple({"source_ids": '["a"]', "is_convergent": 0})
    assert unrated["independence"] is None and unrated["independence_score"] is None
    assert unrated["sources"] == 1 and unrated["convergent"] is False
    rated = corroboration_tuple(
        {"source_ids": '["a", "b"]', "is_convergent": 1, "isor": '{"score": 0.667, "rating": "medium"}'}
    )
    assert (rated["sources"], rated["convergent"], rated["independence"]) == (2, True, "medium")
    assert list(rated.keys()) == list(sf.module_tuple("pipeline/corroboration.py", "TUPLE_KEYS"))


# ── INV-12 — a COMPLETED owner word is joined in BOTH directions ────────────────────────────────────────────────

def test_the_retired_field_left_every_declared_surface() -> None:
    """INV-12 (D-2994): the retirement LANDED, and the payload's own keys prove it."""
    found = sf.advertised_fields("maxwell_mcp_server.py", "dict_keys", sf.columns_of_store())
    assert "borp_score" not in found, found
    retired = {str(r["field"]): r for r in DECL["retired"]}
    assert retired["borp_score"]["word"] == "retire" and str(retired["borp_score"]["anchor"]).strip()
    assert sf.retired_faults(DECL["retired"], found) == []
    assert sf.retired_faults(DECL["retired"], found | {"borp_score"}), "a retirement that did not land must fire"
    rc, out = _live()
    assert sf.DEFECT_UNJOINED not in out and sf.DEFECT_TIER not in out, out
    assert rc != 1, out
