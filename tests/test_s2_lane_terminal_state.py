#!/usr/bin/env python3
"""tests/test_s2_lane_terminal_state.py — BUG-1745's receipt, from both ends.

WHY. The measured defect was not a crash loop: `s2_supervisor.jsonl` shows the 19 h convergent leg exiting **0** at
2026-11-26T07:49:34Z and a NEW supervisor being started at 08:20:06Z that re-loaded the 30B model to re-fail the same
three permanently-failing clusters for 6 min 31 s. Nothing on disk distinguished "this leg finished" from "an operator
stopped it mid-run", because both states leave no live argv and an old checkpoint. `lane_state.json` is that
distinction; these controls pin both halves so a later refactor cannot quietly remove it.

The three properties that matter, and why each has a control:
  1. a finished leg is RECORDED with the leg, the verdict and a row count (else the rail reads nothing);
  2. the record is keyed to a LEG, not to the run — three legs share one run directory and one pause marker, so
     "the singles-source leg finished" must never read as "the run is done" (the mutant below);
  3. the rail FAILS OPEN: an unreadable or foreign receipt must never block a legitimate start, because the receipt
     only ever exists to REMOVE a redundant one.
"""
from __future__ import annotations

import json

from pipeline.s2_lane_guard import LANE_STATE, completed_leg
from scripts.s2_supervise import infer_leg, write_terminal_receipt


def _ckpt(tmp_path, rows: int = 3):
    p = tmp_path / "checkpoint.jsonl"
    p.write_text("".join(json.dumps({"i": i}) + "\n" for i in range(rows)), encoding="utf-8")
    return p


def test_receipt_round_trips_and_is_keyed_to_its_leg(tmp_path) -> None:
    ckpt = _ckpt(tmp_path, rows=3)
    path = write_terminal_receipt(tmp_path, run_id="r1", leg="single-source",
                                  stage_args=["--only-single-source"], attempt=1, ckpt=ckpt)
    assert path is not None and path.name == LANE_STATE
    doc = completed_leg(tmp_path, "single-source")
    assert doc is not None
    assert doc["run_id"] == "r1" and doc["leg"] == "single-source" and doc["verdict"] == "COMPLETE"
    assert doc["fb_count"] == 3, "the receipt must carry the row count it vouches for"
    # MUTANT: the SAME receipt must not close a DIFFERENT leg — otherwise one finished leg hides the others.
    assert completed_leg(tmp_path, "convergent") is None
    assert completed_leg(tmp_path, "singletons") is None


def test_missing_or_corrupt_receipt_fails_open(tmp_path) -> None:
    assert completed_leg(tmp_path, "convergent") is None
    (tmp_path / LANE_STATE).write_text("{not json", encoding="utf-8")
    assert completed_leg(tmp_path, "convergent") is None
    (tmp_path / LANE_STATE).write_text(json.dumps({"leg": "convergent", "verdict": "PARTIAL"}),
                                       encoding="utf-8")
    assert completed_leg(tmp_path, "convergent") is None


def test_uncountable_checkpoint_still_records_the_verdict(tmp_path) -> None:
    """A receipt whose row count cannot be read must still say COMPLETE: the verdict is the part the rail reads."""
    missing = tmp_path / "nope.jsonl"
    path = write_terminal_receipt(tmp_path, run_id="r1", leg="convergent",
                                  stage_args=["--only-convergent"], attempt=2, ckpt=missing)
    assert path is not None
    doc = completed_leg(tmp_path, "convergent")
    assert doc is not None and doc["fb_count"] == -1


def test_leg_is_inferred_from_the_stage_flag(tmp_path) -> None:
    assert infer_leg(["--only-convergent"]) == "convergent"
    assert infer_leg(["--only-single-source"]) == "single-source"
    assert infer_leg(["--only-singletons"]) == "singletons"
    # No leg flag at all is stage2_extract's own default shape: the convergent sweep.
    assert infer_leg(["--limit", "5"]) == "convergent"
