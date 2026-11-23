#!/usr/bin/env python3
"""model_eval_suite_controls.py - the bench harness's KNOWN-ANSWER CONTROLS, split out 2026-11-10.

WHY THIS MODULE EXISTS (T-111/T-221/T-320, MEASURED). The guard for BUG-1391 took tools/model_eval_suite.py to
101,835 bytes, over the 100,000-byte cap a deep-tier file must fit under to carry an R5 verdict at all - and an
over-cap file can NEVER carry one, so every future edit to the harness would be refused by the commit rail. This is
the SECOND crossing of that cliff in one session and the fourth file overall, so the split follows the seam the file
itself already documents: when T-374's bytes crossed it, the output contract moved out and the note above
`include_files` records the rule ("the loader reads what the runner IMPORTS, not what the directory contains").

WHY THE CONTROLS ARE THE RIGHT SEAM, ATTRIBUTED BY USES. They are (a) a PURE DEV PATH - reached only by
`--selftest`, making no model calls, mutating no artifact, and returning an exit code; (b) the GROWTH VECTOR - every
new rule added to the harness lands with a control beside it, so this block grows monotonically and the harness grows
only when a rule is added; and (c) already mutation-pinned BY LABEL, not by line: config/rail_mutations.yaml mutates
the RULE in the harness and matches the control's printed label, so moving the controls changes no marker.

THE LAYERING, AND WHY A DEFERRED IMPORT IS NOT A CYCLE. The controls call the harness's own rules with known answers,
so they must see the harness: they import it at module scope. The harness imports THIS module only inside `main()`,
when `--selftest` is passed, so nothing is imported at harness-import time and the one-way order holds in practice:
controls -> harness at import, harness -> controls at call. The controls share the harness's `SUITES`, `_IFP_CACHE`
and rule objects by identity, which is why the identity-trap control can register a temporary suite and remove it.

WHAT DID NOT MOVE: not one control, not one label, not one hand-computed answer. The block moved as bytes; the proof
is that `--selftest` prints IDENTICAL output before and after the move, diffed line for line.
"""
from __future__ import annotations

import sys
import types
from pathlib import Path
from collections.abc import Callable
from typing import Any

_HERE = str(Path(__file__).resolve().parent)
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import model_output_contract  # noqa: E402  (the switch control drives its CACHE, so it must reach the module)
from eval_suites import SUITES  # noqa: E402
from model_eval_suite import (  # noqa: E402  (the harness owns the rules these controls falsify)
    _IFP_CACHE,
    POOL,
    SET_ASIDE_KEYS,
    IdentityTrap,
    _grader_identity,
    _instrument_fp,
    _row_key,
    ceiling_reasons,
    conditions,
    newest_draw_tag,
    pool_decision,
    residency_census,
    population_reconciliation,
    tier_gate_reasons,
)
from model_output_contract import (  # noqa: E402
    OUTPUT_CONTRACT_UNCONTROLLED,
    _control_alias_map,
    _output_contract_policy,
    control_subject,
    output_contract_admission,
)

#: The ONE home of "the controls certify the module that RUNS" (T-464, the T-463 shape). Pure, and driven with
#: known answers by the controls below, because a check that can only ever return `[]` is not a control (BUG-492).
HARNESS_FILE = "model_eval_suite.py"


def harness_identity_faults(entry: Any, registered: Any) -> list[str]:
    """Do the controls certify the harness that RUNS, or a second import of it? `(entry, registered) -> faults`.

    `entry` is the module the interpreter is executing as `__main__`; `registered` is whatever `sys.modules` holds
    under the harness's dotted name. When `entry` is not the harness (a library import) the question does not apply
    and silence is correct. When it IS, a missing or different registration means every control in this file is
    driving a COPY - the defect T-463 repaired in the rail and T-464 repairs here.
    """
    if entry is None or Path(getattr(entry, "__file__", "") or "").name != HARNESS_FILE:
        return []
    if registered is None:
        return ["the harness RUNS as __main__ and nothing is registered under its dotted name"]
    if registered is not entry:
        return ["sys.modules['model_eval_suite'] is a SECOND module object, not the harness that RUNS"]
    return []


def _selftest() -> int:
    """Drive `ceiling_reasons` with known answers, printing one line per control (D-2676 clauses ii and iv).

    WHY THIS EXISTS. The three bench ceilings are the only place a MEASURED error rate becomes a refusal, and until
    D-3353 no runner could make any of them fail on purpose - so a refactor could have severed a ceiling and every
    gate would still have printed PASS. Each control below has a known answer computed by hand in its own comment,
    and config/rail_mutations.yaml mutates the rule and asserts that a named one of them goes RED.

    Returns:
        0 when every control passes, 1 otherwise (the mutation gate reads this exit code as its oracle).
    """
    failures = 0

    def check(label: str, got: Any, want: Any) -> None:
        nonlocal failures
        ok = got == want
        failures += 0 if ok else 1
        print(("ok    " if ok else "FAIL  ") + label + ("" if ok else "   got=" + repr(got) + " want=" + repr(want)),
              flush=True)

    def raises(label: str, fn: Callable[[], Any]) -> None:
        nonlocal failures
        try:
            got = fn()
        except KeyError:
            print("ok    " + label, flush=True)
            return
        failures += 1
        print("FAIL  " + label + "   got=" + repr(got) + " want=KeyError", flush=True)

    every_ceil = {"false_approve": 0.10, "false_insufficient": 0.10, "false_reject": 0.25}

    # Two breaches, in CEILING_KEYS order: false_approve 0.2917 > 0.10 and false_reject 0.1250 > 0.05. Hand answer:
    # exactly those two strings, in that order, and NO false_insufficient entry (0.0417 is inside 0.10).
    check("a rate ABOVE its ceiling is refused, in CEILING_KEYS order",
          ceiling_reasons({"false_approve": 0.2917, "false_insufficient": 0.0417, "false_reject": 0.1250},
                          {"false_approve": 0.10, "false_insufficient": 0.10, "false_reject": 0.05}),
          ["false_approve=0.2917 > 0.10", "false_reject=0.1250 > 0.05"])
    # THE BOUNDARY. A ceiling that refuses its own value is one item stricter than declared (BUG-1194's unit
    # error read twice as strict as it was), and 6 of 24 = 0.25 is precisely the reading this repo must permit.
    check("a rate EXACTLY equal to its ceiling is INSIDE it",
          ceiling_reasons({"false_approve": 0.10, "false_insufficient": 0.10, "false_reject": 0.25}, every_ceil), [])
    check("a rate BELOW its ceiling is INSIDE it",
          ceiling_reasons({"false_approve": 0.0, "false_insufficient": 0.0, "false_reject": 0.0}, every_ceil), [])
    # THE BUG-1199 CLASS ITSELF: the over-block rate must be a key the rule actually reads. Mutating only the two
    # rates that always had ceilings leaves this control green, which is why it is separate.
    check("the OVER-BLOCK class is judged, not only the two rates that had ceilings",
          ceiling_reasons({"false_approve": 0.0, "false_insufficient": 0.0, "false_reject": 0.3000}, every_ceil),
          ["false_reject=0.3000 > 0.25"])
    # ABSENT IS NOT PERMISSIVE (D-2957). A caller that drops a class must get a fault, never silence: silence is
    # exactly what the over-block rate used to get.
    raises("an UNDECLARED rate is a fault, not a pass",
           lambda: ceiling_reasons({"false_approve": 0.0, "false_insufficient": 0.0}, every_ceil))
    raises("an UNDECLARED ceiling is a fault, not a pass",
           lambda: ceiling_reasons({"false_approve": 0.0, "false_insufficient": 0.0, "false_reject": 0.0},
                                   {"false_approve": 0.10, "false_insufficient": 0.10}))

    print(("ok " if not failures else "FAILED ") + "ceiling_reasons controls: " + str(6 - failures) + "/6", flush=True)

    # ── WHERE THE CLASS CEILING BINDS (D-3531 / BUG-1537) ────────────────────────────────────────────────────────
    # The owner's word: the daily verdict is certified on the POOLED rate and promotion must clear EVERY tier. The
    # two arms below are the same breach, differing ONLY in who the model is - so a rule that published debt and
    # refused nobody, or refused everybody, fails one of them.
    before_tier = failures
    breach = {"authored-seeded": {"n_gold_reject": 12, "false_approve": 0.0},
              "buglog-reconstruction": {"n_gold_reject": 12, "false_approve": 0.1667}}
    clean = {"authored-seeded": {"n_gold_reject": 12, "false_approve": 0.0}}
    # The INCUMBENT: the same breach, published as DEBT, and `reasons` EMPTY - a seated model is a fact, and its
    # certificate is the pooled bound (option A). Hand answer: one breach, zero reasons.
    _inc = tier_gate_reasons(breach, false_approve_ceiling=0.10, min_gold_reject=6,
                             model="seated", incumbent="seated")
    check("the INCUMBENT's tier breach is published as DEBT and refuses nothing",
          (_inc["debt"], _inc["reasons"]), (["buglog-reconstruction false_approve=0.1667 > 0.1 over 12 REJECT-gold "
                                             "item(s)"], []))
    # A CANDIDATE: the identical breach REFUSES the promotion. Hand answer: one breach, one reason.
    _cand = tier_gate_reasons(breach, false_approve_ceiling=0.10, min_gold_reject=6,
                              model="candidate", incumbent="seated")
    check("the SAME breach REFUSES a CANDIDATE - the rule is about who is asking, not how bad the number is",
          (len(_cand["reasons"]), _cand["debt"]), (1, []))
    # A candidate inside the ceiling passes both arms: the rule must be satisfiable, or it is a wall (BUG-574).
    check("a CANDIDATE inside every tier is promoted",
          tier_gate_reasons(clean, false_approve_ceiling=0.10, min_gold_reject=6,
                            model="candidate", incumbent="seated")["reasons"], [])
    # A tier too small to speak is NAMED, never silently passed - absent is not zero (D-2957).
    _small = tier_gate_reasons({"thin": {"n_gold_reject": 2, "false_approve": 0.5}},
                               false_approve_ceiling=0.10, min_gold_reject=6,
                               model="candidate", incumbent="seated")
    check("a tier with too few REJECT-gold items is SKIPPED BY NAME and cannot refuse",
          (_small["reasons"], _small["skipped"]), ([], ["thin (2 REJECT-gold < 6)"]))
    # A tier whose false_approve is UNCOMPUTABLE (no REJECT-gold at all) must not be read as clean-and-passing.
    _none = tier_gate_reasons({"approve-only": {"n_gold_reject": 0, "false_approve": None}},
                              false_approve_ceiling=0.10, min_gold_reject=6,
                              model="candidate", incumbent="seated")
    check("a tier with NO REJECT-gold population is not asked and not counted as inside",
          (_none["reasons"], len(_none["skipped"])), ([], 1))
    # NO DECLARED SEAT: the rule cannot say who the incumbent is, so it must not refuse anybody (`applies` False) -
    # a gate that invented an incumbent would refuse every model on a config that names no seat.
    check("with NO declared incumbent the tier rule does not apply",
          tier_gate_reasons(breach, false_approve_ceiling=0.10, min_gold_reject=6,
                            model="anyone", incumbent=None)["applies"], False)
    print(("ok " if not failures else "FAILED ") + "tier_gate controls: " + str(6 - (failures - before_tier)) + "/6",
          flush=True)

    # ── THE POOLING RULE (BUG-1316) ───────────────────────────────────────────────────────────────────────────
    # Which stored rows a rate may be computed from. Every control below has a hand-computed answer, and
    # config/rail_mutations.yaml mutates the instrument axis and asserts that a NAMED one of them goes RED.
    before = failures
    ids = {"a", "b"}
    cfg = "cfg"
    ifp = "cur"
    eng = "0.0-engine"
    good = {"id": "a", "cfg_fp": cfg, "ifp": ifp, "engine": eng}
    n_poold = 0

    def _c(label: str, got: Any, want: Any) -> None:
        """Count the block's controls, so the printed denominator cannot drift from the number of checks."""
        nonlocal n_poold
        n_poold += 1
        check(label, got, want)

    # A row that satisfies every axis is the ONLY kind a rate may be computed from.
    _c("a row on the CURRENT instrument is pooled",
          pool_decision(dict(good), current_ids=ids, want_cfg=cfg, want_ifp=ifp, want_engine=eng), POOL)
    # THE DEFECT ITSELF. This row's item is in the fixture and its levers match, so it survives every filter that
    # existed before BUG-1316 - and it was GRADED BY ANOTHER INSTRUMENT. Hand answer: set aside, by name.
    _c("a row graded by ANOTHER instrument is SET ASIDE, not pooled",
          pool_decision(dict(good, ifp="old"), current_ids=ids, want_cfg=cfg, want_ifp=ifp, want_engine=eng), "older_instrument")
    # ORDER IS DECLARED, so the counts on historical receipts keep their meaning: a row failing two axes is named
    # by the first. Hand answer: an out-of-fixture row is `older_fixture_id` even though its ifp is old too.
    _c("a row that fails TWO axes is named by the FIRST one",
          pool_decision({"id": "gone", "cfg_fp": "old", "ifp": "old", "engine": "old"}, current_ids=ids,
                        want_cfg=cfg, want_ifp=ifp, want_engine=eng), "older_fixture_id")
    _c("a TRANSPORT error is set aside before any instrument question is asked",
          pool_decision(dict(good, err="timeout"), current_ids=ids, want_cfg=cfg, want_ifp=ifp, want_engine=eng),
          "transport_error")
    _c("a row measured under OTHER generation levers is set aside (BUG-1112)",
          pool_decision(dict(good, cfg_fp="other"), current_ids=ids, want_cfg=cfg, want_ifp=ifp, want_engine=eng),
          "other_generation_config")
    _c("a row TRUNCATED at every budget is set aside (BUG-1114)",
          pool_decision(dict(good, na=True), current_ids=ids, want_cfg=cfg, want_ifp=ifp, want_engine=eng),
          "truncated_at_every_budget")
    #: BUG-1515: THE FIFTH IDENTITY AXIS. A gate verdict is a JUDGEMENT about a model, and the engine that served
    #: the tokens is part of the instrument that produced it - the repo already treated it that way for SPEED
    #: receipts (97 dropped BY NAME on the 0.7.3 -> 0.8.0rc1 upgrade) and never asked the question of ACCURACY.
    #: Both directions are proved here: the wrong ruler is set aside, the right one pools, and a row that never
    #: recorded a ruler at all is NOT evidence under this one.
    _c("a row measured under ANOTHER ENGINE is set aside (BUG-1515)",
          pool_decision(dict(good, engine="0.8.0rc1"), current_ids=ids, want_cfg=cfg, want_ifp=ifp,
                        want_engine=eng), "other_engine")
    _c("a row that recorded NO engine is not evidence under this one (the absence is not a match)",
          pool_decision({"id": "a", "cfg_fp": cfg, "ifp": ifp}, current_ids=ids, want_cfg=cfg, want_ifp=ifp,
                        want_engine=eng), "other_engine")
    _c("a live engine that cannot be resolved pools NOTHING (fail closed, C16)",
          pool_decision(dict(good), current_ids=ids, want_cfg=cfg, want_ifp=ifp, want_engine=None),
          "other_engine")
    #: BUG-1710: THE SIXTH AXIS, and the ONLY one that is about WHICH REPEAT rather than WHICH INSTRUMENT. Once a
    #: re-draw is expressible the same cell can hold two rows per item; without this axis the gate pools 160 rows
    #: for an 80-item instrument, finds `unreached = -80` and refuses every time somebody measures twice - a gate
    #: that breaks when asked to repeat cannot measure a draw's stability, which is the whole of BUG-1710.
    _c("a row of ANOTHER DRAW is set aside, not pooled on top of this one (BUG-1710)",
          pool_decision(dict(good, tag="b"), current_ids=ids, want_cfg=cfg, want_ifp=ifp, want_engine=eng,
                        want_tag="a"), "other_draw")
    _c("a row of THE draw being read is pooled",
          pool_decision(dict(good, tag="a"), current_ids=ids, want_cfg=cfg, want_ifp=ifp, want_engine=eng,
                        want_tag="a"), POOL)
    _c("an UNLABELLED row IS the first draw, not an unknown one",
          pool_decision(dict(good), current_ids=ids, want_cfg=cfg, want_ifp=ifp, want_engine=eng, want_tag=""), POOL)
    # THE VOCABULARY IS CLOSED (the partition discipline of BUG-1194). A name the rule could return but the receipt
    # does not declare would make `set_aside[key] += 1` a KeyError at run time - a gate that cannot report what it
    # threw away, which is strictly worse than one that pools it.
    _c("every set-aside name the rule returns is DECLARED in SET_ASIDE_KEYS",
          sorted({pool_decision({"id": "a", "cfg_fp": "x", "ifp": "x", "err": "e", "engine": "x"},
                                current_ids=ids, want_cfg=cfg, want_ifp=ifp, want_engine=eng),
                  pool_decision({"id": "gone"}, current_ids=ids, want_cfg=cfg, want_ifp=ifp, want_engine=eng),
                  pool_decision(dict(good, cfg_fp="x"), current_ids=ids, want_cfg=cfg, want_ifp=ifp,
                                want_engine=eng),
                  pool_decision(dict(good, na=True), current_ids=ids, want_cfg=cfg, want_ifp=ifp, want_engine=eng),
                  pool_decision(dict(good, ifp="x"), current_ids=ids, want_cfg=cfg, want_ifp=ifp,
                                want_engine=eng),
                  pool_decision(dict(good, engine="x"), current_ids=ids, want_cfg=cfg, want_ifp=ifp,
                                want_engine=eng),
                  pool_decision(dict(good, tag="x"), current_ids=ids, want_cfg=cfg, want_ifp=ifp, want_engine=eng,
                                want_tag="y")}),
          sorted(SET_ASIDE_KEYS))

    print(("ok " if failures == before else "FAILED ") + "pool_decision controls: "
          + str(n_poold - (failures - before)) + "/" + str(n_poold), flush=True)

    # ── THE DRAW COMPONENT OF A ROW'S IDENTITY (BUG-1710) ─────────────────────────────────────────────────────
    # The sixth component has ONE dangerous direction: if it changed the key of a row that carries NO tag, every
    # historical row would look unmeasured and the next resume would silently re-buy 160 calls. So backward
    # compatibility is a CONTROL, not a claim.
    before = failures
    n_draw = 0

    def _d(label: str, got: Any, want: Any) -> None:
        """Count this block's controls, for the same reason `_c` does."""
        nonlocal n_draw
        n_draw += 1
        check(label, got, want)

    _d("an UNTAGGED row keys exactly as it did before the sixth component existed (no mass re-measure)",
       _row_key("m", "s", "i", "c", "f", "e"), _row_key("m", "s", "i", "c", "f", "e", ""))
    _d("a TAGGED row keys differently, so the same cell is measured again rather than skipped",
       _row_key("m", "s", "i", "c", "f", "e", "b") == _row_key("m", "s", "i", "c", "f", "e", ""), False)
    _d("two DIFFERENT tags are two different keys",
       _row_key("m", "s", "i", "c", "f", "e", "a") == _row_key("m", "s", "i", "c", "f", "e", "b"), False)
    #: The gate must read ONE draw, and the checkpoint is append-only, so "newest" is a question about ORDER in the
    #: file - never about a clock a machine wrote. Both answers are hand-computed below.
    rows = [{"model": "m", "suite": "s", "id": "i", "tag": "a"},
            {"model": "m", "suite": "s", "id": "j", "tag": "b"},
            {"model": "other", "suite": "s", "id": "i", "tag": "c"}]
    _d("the NEWEST draw for this cell is the tag on the last row for it (a trailing row of another model is ignored)",
       newest_draw_tag(rows, "m", "s"), "b")
    _d("a cell with no tag anywhere reads the UNLABELLED draw", newest_draw_tag([{"model": "m", "suite": "s"}], "m", "s"), "")
    _d("a cell that was never measured reads the unlabelled draw rather than raising", newest_draw_tag([], "m", "s"), "")

    print(("ok " if failures == before else "FAILED ") + "draw-identity controls: "
          + str(n_draw - (failures - before)) + "/" + str(n_draw), flush=True)

    # ── THE CONDITIONS OF A READING (BUG-1710 limb 2) ────────────────────────────────────────────────────────────
    # A stamp nobody reads is the BUG-1541 shape, so the census is a control too - and the census must REPORT what a
    # row declares rather than filter on it, because a residency filter would be a pooling policy nobody declared.
    before = failures
    n_cond = 0

    def _n(label: str, got: Any, want: Any) -> None:
        """Count this block's controls, for the same reason `_c` does."""
        nonlocal n_cond
        n_cond += 1
        check(label, got, want)

    live = conditions()
    _n("the row's conditions always carry BOTH residency and settings, even when the pool cannot be read",
       sorted(live.keys()), ["residency", "settings"])
    _n("a condition that cannot be read is REPORTED on the row, never omitted (C16)",
       isinstance(live.get("residency"), dict), True)
    _n("the residency census counts a row that declares nothing as UNRECORDED, not as clean (D-2957)",
       residency_census([{"id": "a"}, {"id": "b", "residency": None}])["unrecorded"], 2)
    _n("the census groups the pooled rows by how many models were resident when each was read",
       residency_census([{"residency": {"loaded_count": 0}}, {"residency": {"loaded_count": 1}},
                         {"residency": {"loaded_count": 1}}])["residents_when_read"], {"0": 1, "1": 2})
    _n("a residency dict with no count reads UNREADABLE rather than being counted as zero residents",
       residency_census([{"residency": {"error": "boom"}}])["residents_when_read"], {"unreadable": 1})
    _n("the census declares itself a REPORT and not a filter - a filter would be an undeclared pooling policy",
       "not a filter" in str(residency_census([])["why"]), True)

    print(("ok " if failures == before else "FAILED ") + "conditions controls: "
          + str(n_cond - (failures - before)) + "/" + str(n_cond), flush=True)

    # ── THE POPULATION RECONCILIATION (BUG-1369) ──────────────────────────────────────────────────────────────
    # A cell may only publish a rate over a population that reconciles with its INSTRUMENT. Every control below
    # has a hand-computed answer; config/rail_mutations.yaml mutates the `complete` line and asserts that the
    # named one goes RED.
    before = failures
    declared_balanced = {"APPROVE": 24, "REJECT": 24}
    balanced_pooled = {"APPROVE": 24, "REJECT": 24}

    check("a FULLY pooled instrument reconciles",
          population_reconciliation(instrument_items=48, pooled=48, gold_declared=declared_balanced,
                                    gold_pooled=balanced_pooled, transport_failed=0),
          {"instrument_items": 48, "pooled": 48, "unreached": 0, "transport_failed": 0,
           "gold_declared": {"APPROVE": 24, "REJECT": 24}, "gold_pooled": {"APPROVE": 24, "REJECT": 24},
           "complete": True, "reason": None})
    # THE DEFECT ITSELF, at the numbers it was measured at on 2026-11-09: 29 calls never reached a model, the
    # fixture pools the REJECT side first, so the survivors are 19 REJECT-gold and no APPROVE-gold at all.
    _dead = population_reconciliation(instrument_items=48, pooled=19, gold_declared=declared_balanced,
                                      gold_pooled={"REJECT": 19}, transport_failed=29)
    check("a MID-RUN TRANSPORT DEATH does not reconcile (BUG-1369)", _dead["complete"], False)
    check("the transport death is NAMED with its own count, not as a low score",
          "29 of those never reached a model (transport)" in str(_dead["reason"]), True)
    check("the gold sides that were never pooled are NAMED",
          "APPROVE=0/24" in str(_dead["reason"]), True)
    # THE ONE THAT MATTERS FOR min_n: 47 of 48 is ABOVE the declared `min_n` of 20, so every pre-BUG-1369 rule
    # passed it - and it is still not a reading of the instrument.
    check("a population ONE item short is incomplete even though n clears min_n",
          population_reconciliation(instrument_items=48, pooled=47, gold_declared=declared_balanced,
                                    gold_pooled={"APPROVE": 24, "REJECT": 23}, transport_failed=1)["complete"],
          False)
    # A SPLIT BRAIN between the fixture and the rows: coverage is complete, the sides are not the declared ones
    # (a fixture whose ids moved under already-stored rows). The gold clause is the only thing that catches it.
    check("pooled gold sides that differ from the DECLARED ones are incomplete even at full coverage",
          population_reconciliation(instrument_items=4, pooled=4, gold_declared={"APPROVE": 2, "REJECT": 2},
                                    gold_pooled={"APPROVE": 3, "REJECT": 1}, transport_failed=0)["complete"],
          False)
    # A fixture that declares NO gold sides is asked only the coverage question - the clause is about a claim the
    # instrument made, and inventing one here would be a second home for the fixture's own population.
    check("a fixture declaring NO gold sides is judged on COVERAGE alone",
          population_reconciliation(instrument_items=8, pooled=8, gold_declared={},
                                    gold_pooled={"APPROVE": 5, "REJECT": 3}, transport_failed=0)["complete"],
          True)

    print(("ok " if failures == before else "FAILED ") + "population_reconciliation controls: "
          + str(6 - (failures - before)) + "/6", flush=True)

    # ── BUG-1391: A HASH-ORDERED CONTAINER IN A GRADER CLOSURE IS REFUSED, AND THE REFUSAL PROPAGATES ──────────
    # The trap was measured twice in four fixtures and both times caught by memory. These controls make the guard
    # itself falsifiable: each has a hand-computed answer, and the propagation control is the one that matters - a
    # refusal degraded to `fp = None` would POOL rows across two different instruments instead of separating them.
    def _trap_grader():
        allowed = frozenset({"a", "b"})          # noqa: F841 - the trap is the CLOSURE, not a use
        def g(pred: str):
            return pred in allowed, "x"
        return g

    def _tuple_grader():
        allowed = tuple(sorted({"a", "b"}))       # the remedy the refusal message prescribes, verbatim
        def g(pred: str):
            return pred in allowed, "x"
        return g

    def _nested_grader():
        allowed = {"item": {"a", "b"}}            # a shape graders plausibly hold: id -> allowed names
        def g(pred: str):
            return pred in allowed["item"], "x"
        return g

    _trap_msg = ""
    try:
        _grader_identity(_trap_grader())
    except IdentityTrap as exc:
        _trap_msg = str(exc)
    check("BUG-1391: a frozenset in a grader closure is REFUSED, naming the cell and the remedy",
          ("'allowed'" in _trap_msg) and ("sorted tuple" in _trap_msg), True)
    check("BUG-1391: the SAME members as a sorted tuple are ADMITTED (the prescribed remedy works)",
          isinstance(_grader_identity(_tuple_grader()).get("captured"), dict), True)
    _nested_msg = ""
    try:
        _grader_identity(_nested_grader())
    except IdentityTrap as exc:
        _nested_msg = str(exc)
    check("BUG-1391: a set NESTED inside a dict is refused too, and the message names WHERE",
          "['item']" in _nested_msg, True)
    # THE PROPAGATION CONTROL. A temporary suite is registered, fingerprinted, and removed again in `finally`, so a
    # failure cannot leave a phantom entry that would silently change the census.
    _probe = "__selftest_identity_trap__"
    SUITES[_probe] = lambda: [{"id": "x", "system": "s", "user": "u", "max_tokens": 8,
                               "grader": _trap_grader()}]
    try:
        _propagated = False
        try:
            _instrument_fp(_probe)
        except IdentityTrap:
            _propagated = True
        check("BUG-1391: _instrument_fp PROPAGATES the trap instead of degrading to fp=None (which would POOL rows)",
              _propagated, True)
    finally:
        SUITES.pop(_probe, None)
        _IFP_CACHE.pop(_probe, None)

    # ── THE OUTPUT CONTRACT (D-3421, from D-3418 clause 6) ────────────────────────────────────────────────────
    # A model may be DRAWN only when the payload the harness will send carries a THINKING CONTROL. Every control
    # below has a hand-computed answer; config/rail_mutations.yaml mutates the `sends_kwargs or sends_budget` line
    # and asserts that the named one goes RED — because a precondition nobody can make fail is a comment.
    before = failures
    _qw = (set(), "", {"enable_thinking": False}, None, {"qwen-cand"})
    _gpt = ({"gpt-cand"}, "Reasoning: low", {"enable_thinking": False}, 256, set())
    _prefix_only = ({"prefix-cand"}, "Reasoning: low", {}, None, set())
    _empty_lever = (set(), "", {}, None, {"qwen-cand"})

    check("output contract: a template lever alone is ADMISSIBLE and reads 'off'",
          output_contract_admission("qwen-cand", controls=_qw),
          {"admissible": True, "thinking": "off", "subject": "qwen-cand", "reason": None})
    check("output contract: an explicit thinking_budget reads 'bounded'",
          output_contract_admission("gpt-cand", controls=_gpt)["thinking"], "bounded")
    # THE DECLARATION THAT LOOKS CONTROLLED AND IS NOT (BUG-262): a Harmony prefix is prompt text, not a lever.
    check("output contract: a PREFIX-ONLY declaration is REFUSED",
          output_contract_admission("prefix-cand", controls=_prefix_only)["admissible"], False)
    check("output contract: a thinking_off model with NO chat_template_kwargs is REFUSED",
          output_contract_admission("qwen-cand", controls=_empty_lever)["admissible"], False)
    #: BUG-1714: the FOURTH declared shape - a PER-SUBJECT template contract, for a template that takes its OWN
    #: thinking bound and is unmoved by the global `enable_thinking: false`. Both directions, because this gate's
    #: characteristic failure is a lever that reaches nothing while the receipt says "controlled" (the 2026-11-09
    #: Seed row: a stop-reason of 'stop' and ZERO verdict objects).
    check("output contract: a declared PER-SUBJECT contract is ADMISSIBLE and reads 'bounded'",
          output_contract_admission("seed-cand", controls=_gpt, model_kwargs={"thinking_budget": 128}),
          {"admissible": True, "thinking": "bounded", "subject": "seed-cand", "reason": None,
           "lever": "chat_template_kwargs_models"})
    check("output contract: a PER-SUBJECT contract carrying NO budget reads 'off', never 'bounded' (no false field)",
          output_contract_admission("seed-cand", controls=_gpt,
                                    model_kwargs={"enable_thinking": False})["thinking"], "off")
    check("output contract: an ABSENT per-subject contract preserves every existing answer",
          output_contract_admission("seed-cand", controls=_gpt, model_kwargs=None)["admissible"], False)
    #: THE CONTRACT IS PART OF THE PAYLOAD, SO IT MUST BE PART OF THE IDENTITY (BUG-1112's class): a row drawn WITH a
    #: per-subject lever and one drawn without are different instruments and must never pool.
    #: THE HARNESS MODULE OBJECT IS REACHED THROUGH `sys.modules`, NEVER A SECOND IMPORT. This file was split out of
    #: the harness (2026-11-10) and its `from model_eval_suite import ...` binds NAMES, not the module — so the
    #: `model_eval_suite.` spelling below was a NameError waiting for its first run (caught 2026-11-23 by this very
    #: selftest, in a control that had never executed since it was written). `sys.modules` also GUARANTEES identity:
    #: a second module object is the fault `harness_identity_faults` exists to report.
    _suite = sys.modules["model_eval_suite"]
    _saved_kwargs_models = _suite._VERIFY_KWARGS_MODELS
    try:
        _bare = _suite._gen_cfg_fp("seed-cand")
        _suite._VERIFY_KWARGS_MODELS = {"seed-cand": {"thinking_budget": 128}}
        _after = _suite._gen_cfg_fp("seed-cand")
        check("output contract: a PER-SUBJECT contract CHANGES cfg_fp, so the two draws cannot pool",
              _bare != _after, True)
        check("output contract: the contracted subject resolves to EXACTLY the declared kwargs",
              _suite._subject_chat_kwargs("seed-cand"), {"thinking_budget": 128})
        check("output contract: a subject the contract does not name gets NO kwargs (the map is per-id)",
              _suite._subject_chat_kwargs("gpt-cand"), None)
    finally:
        _suite._VERIFY_KWARGS_MODELS = _saved_kwargs_models
    check("output contract: the per-subject cache is RESTORED after the identity control",
          _suite._VERIFY_KWARGS_MODELS is _saved_kwargs_models, True)
    # A control declared for ANOTHER model is not a control for this one: the lists are per-id, never global.
    check("output contract: a control declared for a DIFFERENT model is REFUSED",
          output_contract_admission("seed-cand", controls=_gpt)["admissible"], False)
    _reason = str(output_contract_admission("seed-cand", controls=_gpt)["reason"])
    _policy = _output_contract_policy()
    check("output contract: the refusal NAMES the home to declare it and the record that owns the rule",
          (_policy["declaration_home"] in _reason) and (_policy["decision"] in _reason), True)
    # THE SWITCH IS A DECLARED ACT and it must actually work: off means the draw runs, LABELLED, never silently.
    #: THE CACHE LIVES WHERE THE CONTRACT LIVES (the split, 2026-11-10). A `global` here would rebind a name this
    #: file no longer owns, and the control would pass while proving nothing - the BUG-1371 class inside a test.
    _saved_policy = model_output_contract._OUTPUT_CONTRACT
    try:
        model_output_contract._OUTPUT_CONTRACT = dict(_policy, enabled=False)
        check("output contract: the declared switch-off ADMITS the draw and labels it UNCONTROLLED",
              output_contract_admission("seed-cand", controls=_gpt),
              {"admissible": True, "thinking": OUTPUT_CONTRACT_UNCONTROLLED, "subject": "seed-cand",
               "reason": None})
    finally:
        model_output_contract._OUTPUT_CONTRACT = _saved_policy
    check("output contract: the policy cache is RESTORED after the switch control",
          model_output_contract._OUTPUT_CONTRACT is _saved_policy, True)

    # ── T-374 (OWNER RULING 2026-11-10): A NAMESPACED ID IS THE SAME SUBJECT AS ITS CANONICAL ID ──────────────
    # Both directions in one pair, because a resolver that only ever ADMITS would pass by admitting everything.
    _alias = {"org--gpt-cand": "gpt-cand"}
    check("output contract: a NAMESPACED alias of a controlled model is ADMISSIBLE and names its subject (T-374)",
          output_contract_admission("org--gpt-cand", controls=_gpt, aliases=_alias),
          {"admissible": True, "thinking": "bounded", "subject": "gpt-cand", "reason": None,
           "resolved_from": "org--gpt-cand"})
    check("output contract: the SAME namespaced id with NO alias rule is still REFUSED (the rule is not a rubber "
          "stamp)",
          output_contract_admission("org--gpt-cand", controls=_gpt, aliases={})["admissible"], False)
    # ...and the declared home is READ, not assumed: the live map must be the one this tree already carries.
    _live = _control_alias_map()
    check("output contract: the alias map comes from the DECLARED home and resolves its namespaced entries (T-374)",
          (len(_live) >= 1) and all(k != v for k, v in _live.items())
          and all(control_subject(k) == v for k, v in _live.items()), True)

    print(("ok " if failures == before else "FAILED ") + "output_contract controls: "
          + str(10 - (failures - before)) + "/10", flush=True)

    # ── T-464 (the T-463 shape, in the bench): THE CONTROLS MUST CERTIFY THE MODULE THAT RUNS ────────────────
    #: `--selftest` reaches this file from the harness's main(), where the harness IS `__main__`. Before T-464 the
    #: module-scope import above then built a SECOND harness object with its own `_IFP_CACHE`, so every control
    #: above drove a copy and not one of them could say so. The second control below is the LIVENESS half: a
    #: forced second copy must be SEEN, or the check cannot see the defect it names (BUG-492).
    before = failures
    _fake = types.ModuleType("model_eval_suite")
    _fake.__file__ = "/nowhere/" + HARNESS_FILE
    check("harness identity: the runner registered under its own name is the SAME object (no fault)",
          harness_identity_faults(_fake, _fake), [])
    check("harness identity: a SECOND copy forced in under the dotted name IS a fault",
          harness_identity_faults(_fake, types.ModuleType("model_eval_suite")),
          ["sys.modules['model_eval_suite'] is a SECOND module object, not the harness that RUNS"])
    check("harness identity: NOTHING registered under the dotted name IS a fault",
          harness_identity_faults(_fake, None),
          ["the harness RUNS as __main__ and nothing is registered under its dotted name"])
    check("harness identity: a LIBRARY import is not this control's subject (silence, not a rubber stamp)",
          harness_identity_faults(types.ModuleType("some_other_entry"), None), [])
    #: THE LIVE HALF, and the only witness that the harness's registration line exists: with that line removed
    #: this goes RED via the second branch. It is silent - correctly - when this file was imported as a library.
    check("harness identity: the LIVE pair is faultless (the harness registers itself before importing this file)",
          harness_identity_faults(sys.modules.get("__main__"), sys.modules.get("model_eval_suite")), [])
    print(("ok " if failures == before else "FAILED ") + "harness_identity controls: "
          + str(5 - (failures - before)) + "/5", flush=True)
    return 0 if not failures else 1
