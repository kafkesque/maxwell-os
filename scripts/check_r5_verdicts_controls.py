"""The KNOWN-ANSWER CONTROLS of the R5 commit rail (T-463).

These are the 82 controls that certify the rail's PURE decisions - tier resolution, materiality, journal reading,
budget accounting, the census and widening faults, the size contract - and they live HERE, in their own module,
because they were moved out of `scripts/check_r5_verdicts.py` and not rewritten. That rail sits 4,123 bytes under a
whole-file review cap it can never be diff-reviewed against (`config/r5_review_gate.yaml#diff_scope.never_self_review`),
so its size is a CORRECTNESS property: every byte it carries is a risk to the one artifact that certifies every
commit. The controls are 706 lines and 38% of that file, and they are a SEPARATE SUBJECT from the rail's decision.

They drive no git index, no LLM and no network: every control asserts an answer the decisions already declare, over
synthetic journals and fixture paths, so the whole module runs anywhere Python runs.

THE MOVE CHANGED NO CONTROL - not one label, not one expected value, not one assertion, not the order they run in.
Two mechanical transformations, and only two:

1. every reference to a name defined at module level in the rail is qualified `rail.<name>` (the rail is the ONE
   subject under test, so its namespace is addressed explicitly rather than star-imported);
2. the `git_blob`/`git_has` monkeypatches, which wrote through `globals()` while they lived in the rail, now assign
   attributes ON THE RAIL MODULE. This is not a cosmetic difference - it is the only reason they still work after the
   move: the rail's own lookups resolve those names in ITS globals, so patching this module's globals would leave
   the rail reading its own real git functions and the BLIND controls would silently assert nothing.

Run it directly (`python3 scripts/check_r5_verdicts_controls.py`) or through the rail's unchanged entry point
(`python3 scripts/check_r5_verdicts.py --selftest`); both print the same 83 lines and return 0 only if every control
held.
"""

from __future__ import annotations

import ast
import hashlib
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
# The rail is a SCRIPT module: its own `from r5_review_gate import ...` resolves against scripts/, so its directory is
# on the path here too - otherwise these controls could not import their subject from any entry point but
# `python3 scripts/check_r5_verdicts_controls.py`.
sys.path.insert(0, str(Path(__file__).resolve().parent))

def _rail() -> object:
    """The subject under test. Used ONLY when this module is run directly.

    WHY THIS IS A FUNCTION AND NOT A MODULE-LEVEL IMPORT: `python3 scripts/check_r5_verdicts.py --selftest` executes
    the rail as `__main__`, so an eager dotted import of it builds a SECOND, DISTINCT module object (MEASURED
    2026-11-16 with `-X importtime` on the real command: `scripts.check_r5_verdicts` was loaded as well as the
    running `__main__`). The controls would then certify a copy rather than the rail that runs - today that copy is
    behaviourally identical, so it passes, but any module-level state read at import time would be asserted in the
    copy while production read its own, which is a control that cannot fire where it matters (BUG-492, one level
    down). So the caller HANDS IN its own module (`selftest(rail_module=sys.modules[__name__])`), and this lazy
    fallback is reached ONLY when there is no running rail to hand in - i.e. when this module is run directly.
    """
    from scripts import check_r5_verdicts  # noqa: PLC0415 - lazy by construction; see the docstring

    return check_r5_verdicts


def selftest(rail_module: object | None = None) -> int:
    """Known-answer controls (D-355): a control must assert the state it is in. No git, no LLM, no network."""
    rail = rail_module if rail_module is not None else _rail()
    results: list[bool] = []

    def check(label: str, ok: bool, got: object) -> None:
        results.append(ok)
        print(("  PASS  " if ok else "  FAIL  ") + label + "  (" + str(got) + ")")

    #: T-463 — THE SUBJECT MUST BE THE MODULE THAT RUNS, and this control exists because the move made the defect
    #: REACHABLE and only an identity check catches it. `python3 scripts/check_r5_verdicts.py --selftest` executes the
    #: rail as `__main__`; an eager `from scripts import check_r5_verdicts` inside this module then builds a SECOND,
    #: DISTINCT module object, and every control below would certify that copy instead of the rail that executes.
    #: MEASURED 2026-11-16 with `-X importtime` on the real command: both objects loaded, ids 4312454048 and
    #: 4319282176. Today the copy is behaviourally identical, so nothing failed - which is exactly why it needed a
    #: control rather than a comment: any module-level state read at import time would be asserted in the copy while
    #: production read its own. The rule reads: if the dotted name is loaded AT ALL, it must BE the object driven.
    _dotted = sys.modules.get("scripts.check_r5_verdicts")
    check(
        "the subject under test is the module that RUNS, not a second import of it",
        _dotted is None or _dotted is rail,
        "absent" if _dotted is None else ("the same object" if _dotted is rail else "A SECOND COPY - see _rail()"),
    )

    check(
        "digest16 is the first 16 hex chars of sha256 (matches the gate's identity)",
        rail.digest16(b"abc") == hashlib.sha256(b"abc").hexdigest()[:16],
        rail.digest16(b"abc"),
    )

    # tier_for is imported (ONE home) - prove the declared mapping holds against the live config.
    cfg = rail.load_config()
    check(
        "scripts/* resolves to DEEP",
        rail.tier_for("scripts/check_r5_verdicts.py", cfg) == "deep",
        rail.tier_for("scripts/check_r5_verdicts.py", cfg),
    )
    check(
        "pipeline/* resolves to DEEP",
        rail.tier_for("pipeline/stage2_extract.py", cfg) == "deep",
        rail.tier_for("pipeline/stage2_extract.py", cfg),
    )
    check(
        "tools/* resolves to DEEP",
        rail.tier_for("tools/relabel_depth_bias.py", cfg) == "deep",
        rail.tier_for("tools/relabel_depth_bias.py", cfg),
    )
    check(
        "config/* resolves to FAST (catch-all)",
        rail.tier_for("config/r5_review_gate.yaml", cfg) == "fast",
        rail.tier_for("config/r5_review_gate.yaml", cfg),
    )
    check(
        "the declared deep reviewer is present in the config",
        bool(str(cfg["tiers"]["deep"]["reviewer"]).strip()),
        cfg["tiers"]["deep"]["reviewer"],
    )
    # D-3416: the NOT-SOURCE class, controlled in BOTH directions, because one direction alone is a hole - a
    # pattern that matched everything, or a scope on the directory rather than the extension, would exempt
    # deep-tier SOURCE and the rail would stop asking about the very files it exists for.
    check(
        "a declared material shard owes no verdict",
        rail.is_material("tools/r5_fixture_items/reject.json", cfg),
        rail.is_material("tools/r5_fixture_items/reject.json", cfg),
    )
    check(
        "a .py file in the SAME directory is still deep-tier source and still owes one",
        not rail.is_material("tools/r5_fixture_items/loader.py", cfg),
        rail.is_material("tools/r5_fixture_items/loader.py", cfg),
    )
    check(
        "a tool that is not declared material still owes a verdict",
        not rail.is_material("tools/r5_reviewer_fixture.py", cfg),
        rail.is_material("tools/r5_reviewer_fixture.py", cfg),
    )
    check(
        "every material pattern is extension-bounded (no bare directory glob)",
        bool(cfg.get("material_paths"))
        and all(
            "." in str(pattern).rsplit("/", 1)[-1] for pattern in cfg.get("material_paths") or []
        ),
        list(cfg.get("material_paths") or []),
    )

    # journal_draws + certify over a synthetic journal (approve/reject/wrong-reviewer/malformed/D-3352 shapes).
    reviewer = str(cfg["tiers"]["deep"]["reviewer"])
    budget = int(cfg["tiers"]["deep"]["max_tokens"])
    policy = rail.draw_policy(cfg)
    cap = int(cfg["tiers"]["deep"]["max_source_chars"])
    tmp = Path(tempfile.mkdtemp(prefix="r5_commit_rail_selftest_")) / "journal.jsonl"
    tmp.write_text(
        json.dumps(
            {
                "verdict": "APPROVE",
                "reviewer": reviewer,
                "file": "scripts/a.py",
                "sha256_16": "d1",
                "max_tokens": budget,
            }
        )
        + "\n"
        + json.dumps(
            {"verdict": "REJECT", "reviewer": reviewer, "file": "scripts/b.py", "sha256_16": "d2"}
        )
        + "\n"
        + json.dumps(
            {
                "verdict": "APPROVE",
                "reviewer": "gemma-4-E4B-it-MLX-4bit",
                "file": "scripts/c.py",
                "sha256_16": "d3",
            }
        )
        + "\n"
        # D-3352 shape 1: a REJECT and an APPROVE on IDENTICAL bytes (the shopping BUG-1199 forbids).
        + json.dumps(
            {
                "verdict": "REJECT",
                "reviewer": reviewer,
                "file": "scripts/e.py",
                "sha256_16": "d5",
                "max_tokens": budget,
            }
        )
        + "\n"
        + json.dumps(
            {
                "verdict": "APPROVE",
                "reviewer": reviewer,
                "file": "scripts/e.py",
                "sha256_16": "d5",
                "max_tokens": budget,
            }
        )
        + "\n"
        # D-3352 shape 2: an ABSTENTION then an APPROVE on the same bytes (not a judgement, so not contested).
        + json.dumps(
            {
                "verdict": "UNPARSED",
                "reviewer": reviewer,
                "file": "scripts/f.py",
                "sha256_16": "d6",
                "max_tokens": budget,
            }
        )
        + "\n"
        + json.dumps(
            {
                "verdict": "APPROVE",
                "reviewer": reviewer,
                "file": "scripts/f.py",
                "sha256_16": "d6",
                "max_tokens": budget,
            }
        )
        + "\n"
        # D-3352 shape 3: an APPROVE drawn at the FAST tier's budget against a DEEP-tier file (BUG-1311 laundering).
        + json.dumps(
            {
                "verdict": "APPROVE",
                "reviewer": reviewer,
                "file": "scripts/g.py",
                "sha256_16": "d7",
                "max_tokens": int(cfg["tiers"]["fast"]["max_tokens"]),
            }
        )
        + "\n"
        # D-3352 shape 4: a PRE-D-3352 row with NO budget recorded (declared debt, admitted).
        + json.dumps(
            {"verdict": "APPROVE", "reviewer": reviewer, "file": "scripts/h.py", "sha256_16": "d8"}
        )
        + "\n"
        # D-3352 shape 5 (BUG-1311): a sub-budget APPROVE then a later at-budget APPROVE on IDENTICAL bytes - the
        # at-budget verdict certifies the file and the earlier truncated one must not poison it.
        + json.dumps(
            {
                "verdict": "APPROVE",
                "reviewer": reviewer,
                "file": "scripts/i.py",
                "sha256_16": "dA",
                "max_tokens": int(cfg["tiers"]["fast"]["max_tokens"]),
            }
        )
        + "\n"
        + json.dumps(
            {
                "verdict": "APPROVE",
                "reviewer": reviewer,
                "file": "scripts/i.py",
                "sha256_16": "dA",
                "max_tokens": budget,
            }
        )
        + "\n"
        # D-3352 shape 6 (BUG-1355): the NEW value, and the two things it must never do. A TRUNCATED row is what a
        # draw the BUDGET cut is written as (scripts/r5_code_review.py#review); it is an ABSTENTION, so it cannot
        # certify these bytes and it cannot CONTEST a later APPROVE on them either.
        + json.dumps(
            {
                "verdict": "TRUNCATED",
                "reviewer": reviewer,
                "file": "scripts/j.py",
                "sha256_16": "dB",
                "max_tokens": budget,
                "finish_reason": "length",
            }
        )
        + "\n"
        + json.dumps(
            {
                "verdict": "TRUNCATED",
                "reviewer": reviewer,
                "file": "scripts/k.py",
                "sha256_16": "dC",
                "max_tokens": budget,
                "finish_reason": "length",
            }
        )
        + "\n"
        + json.dumps(
            {
                "verdict": "APPROVE",
                "reviewer": reviewer,
                "file": "scripts/k.py",
                "sha256_16": "dC",
                "max_tokens": budget,
                "finish_reason": "stop",
            }
        )
        + "\n"
        + "{not json}\n",
        encoding="utf-8",
    )
    draws = rail.journal_draws(tmp, reviewer)
    check(
        "an APPROVE from the deep reviewer is 'ok'",
        rail.certify(
            "scripts/a.py", "d1", 1000, cap, draws[("scripts/a.py", "d1")], policy, set(), budget
        )
        == "ok",
        draws.get(("scripts/a.py", "d1")),
    )
    check(
        "a REJECT with no APPROVE is 'no_approve'",
        rail.certify(
            "scripts/b.py", "d2", 1000, cap, draws[("scripts/b.py", "d2")], policy, set(), budget
        )
        == "no_approve",
        draws.get(("scripts/b.py", "d2")),
    )
    check(
        "an APPROVE from the FAST reviewer is not a deep draw (no tier laundering by NAME)",
        ("scripts/c.py", "d3") not in draws,
        sorted(draws),
    )
    check("a malformed journal line does not stop the scan (C16)", len(draws) == 9, len(draws))
    check(
        "a changed digest is 'no_approve' (re-review owed)",
        rail.certify("scripts/a.py", "dX", 1000, cap, [], policy, set(), budget) == "no_approve",
        "dX",
    )
    check(
        "at/under the cap is reviewable (not oversized)",
        rail.certify(
            "scripts/a.py", "d1", cap, cap, draws[("scripts/a.py", "d1")], policy, set(), budget
        )
        != "oversized",
        cap,
    )
    check(
        "over the cap is 'oversized' (T-221), never silently passed",
        rail.certify("pipeline/stage4_merge.py", "d9", 152966, cap, [], policy, set(), budget)
        == "oversized",
        152966,
    )
    check(
        "a REJECT then an APPROVE on IDENTICAL bytes is 'contested' - one APPROVE may not erase a judgement "
        "(BUG-1199/D-3352)",
        rail.certify(
            "scripts/e.py", "d5", 1000, cap, draws[("scripts/e.py", "d5")], policy, set(), budget
        )
        == "contested",
        draws.get(("scripts/e.py", "d5")),
    )
    check(
        "the SAME contested digest is 'ok' once an acknowledgement names it (the lawful way out, not a sixth draw)",
        rail.certify(
            "scripts/e.py",
            "d5",
            1000,
            cap,
            draws[("scripts/e.py", "d5")],
            policy,
            {("scripts/e.py", "d5")},
            budget,
        )
        == "ok",
        "acknowledged",
    )
    check(
        "an ABSTENTION then an APPROVE is 'ok' - an abstention is not a judgement, so re-drawing it shops for "
        "nothing (D-3352)",
        rail.certify(
            "scripts/f.py", "d6", 1000, cap, draws[("scripts/f.py", "d6")], policy, set(), budget
        )
        == "ok",
        draws.get(("scripts/f.py", "d6")),
    )
    # BUG-1355: TRUNCATED is a THIRD abstention and it must behave like the other two at this rail, or the repair
    # trades a misleading verdict for a deadlocked one. Both directions, because they fail differently: a truncated
    # draw that CERTIFIED would let a cut reply approve a file, and one that CONTESTED would make every budget fault
    # unfixable without an acknowledgement.
    check(
        "the declared abstention vocabulary HOLDS the truncated value (a config that loses it would count a budget "
        "fault as a judgement - BUG-1355)",
        "TRUNCATED" in {str(v) for v in policy["abstention"]},
        policy["abstention"],
    )
    check(
        "a TRUNCATED draw NEVER certifies bytes no reviewer approved (it is not a judgement about the file)",
        rail.certify(
            "scripts/j.py", "dB", 1000, cap, draws[("scripts/j.py", "dB")], policy, set(), budget
        )
        == "no_approve",
        draws.get(("scripts/j.py", "dB")),
    )
    check(
        "a TRUNCATED draw does not CONTEST a later APPROVE on the same bytes - a budget fault must be fixable by a "
        "re-draw, not by an acknowledgement (BUG-1355)",
        rail.certify(
            "scripts/k.py", "dC", 1000, cap, draws[("scripts/k.py", "dC")], policy, set(), budget
        )
        == "ok",
        draws.get(("scripts/k.py", "dC")),
    )
    check(
        "an APPROVE drawn at the FAST tier's budget does not certify a DEEP file (BUG-1311 truncation made "
        "mechanical)",
        rail.certify(
            "scripts/g.py", "d7", 1000, cap, draws[("scripts/g.py", "d7")], policy, set(), budget
        )
        == "under_budget",
        draws.get(("scripts/g.py", "d7")),
    )
    check(
        "a PRE-D-3352 APPROVE with NO budget recorded is ADMITTED (declared debt, shut out of history by nothing)",
        rail.certify(
            "scripts/h.py", "d8", 1000, cap, draws[("scripts/h.py", "d8")], policy, set(), budget
        )
        == "ok",
        draws.get(("scripts/h.py", "d8")),
    )
    check(
        "an at-budget APPROVE certifies a DEEP file even when an earlier sub-budget APPROVE exists on the same "
        "bytes (BUG-1311 - a later full-budget verdict is not poisoned by a prior truncated one)",
        rail.certify(
            "scripts/i.py", "dA", 1000, cap, draws[("scripts/i.py", "dA")], policy, set(), budget
        )
        == "ok",
        draws.get(("scripts/i.py", "dA")),
    )
    check(
        "the LIVE policy declares a REJECT terminal and an abstention re-drawable, and names the field",
        "REJECT" in [str(x) for x in policy["terminal"]]
        and "INSUFFICIENT" in [str(x) for x in policy["abstention"]]
        and str(policy["budget_field"]) == "max_tokens",
        {k: policy[k] for k in ("terminal", "abstention", "budget_field")},
    )
    check(
        "every declared acknowledgement names a file, a digest and a REASON, and the LIVE set is exactly the declared "
        "entries (two as of 2026-11-23) - never a set that grew or shrank quietly (D-3273/D-3352)",
        #: PINNED AS AN EXACT SET, and the pin was WIDENED twice, deliberately (2026-11-16, 2026-11-22). The pin
        #: exists so an acknowledgement cannot accumulate unnoticed - an ack is a bypass of the contested rule and a
        #: bypass that arrives without an argument is a mute. Entry 2 (scripts/hardware_calibrate.py @64457037bb6087ad)
        #: arrived exactly the way entry 1 did: one REJECT whose single premise is answered BY THE CALLEE'S OWN CODE
        #: (the write helper reads the result back and raises), and the SAME reviewer returned APPROVE on the SAME
        #: digest once that contract was attached to the prompt (BUG-1531's measured class, not a dispute about taste).
        #: Entry 3 (pipeline/edition_merge.py @5eaec4a68e1a4fde) is the same shape, one step simpler: one REJECT
        #: that contradicts the file's OWN docstring (`strength()` declares "LOWEST is strongest", so `new > old` IS
        #: weaker), against three APPROVE draws on identical bytes.
        #: Adding an entry therefore means editing THIS line, under review - which is the whole point of a pin.
        #: ENTRY 2 RETIRED 2026-11-23 (deafc0e1, BUG-1704): `scripts/hardware_calibrate.py` was edited, so the digest
        #: it was acknowledged at ceased to exist - and a stale acknowledgement REFUSES (D-405), which is exactly what
        #: that commit's own rail told the operator to do. The pin was NOT updated when the entry was deleted, so this
        #: control - declared `fatal` in config/rail_registry.yaml and run by `just health` - has been RED ever since,
        #: and nothing noticed. THAT is the finding this edit records: a control whose subject another act changes must
        #: be edited BY that act, or the pin becomes a claim about a file nobody can stage. The live set is now two.
        rail.ack_keys(policy) == {("scripts/dependent_chain_fixture.py", "4183a7d487ec9cdc"),
                             ("pipeline/edition_merge.py", "5eaec4a68e1a4fde")},
        sorted(rail.ack_keys(policy)),
    )
    check(
        "no declared acknowledgement names bytes that have since changed - an ack for a superseded digest can never "
        "fire and answers 'was this examined?' with a record about a file that no longer exists (D-405/D-3034)",
        rail.stale_acks(policy) == [],
        rail.stale_acks(policy),
    )
    check(
        "and that reader is SEEN TO REFUSE: the same live file acknowledged at a digest it does not have reads stale "
        "(a control never seen to fail is a comment, BUG-492)",
        rail.stale_acks(
            {
                "acknowledgements": [
                    {
                        "file": "scripts/dependent_chain_fixture.py",
                        "sha256_16": "0" * 16,
                        "reason": "negative control: the digest is deliberately wrong",
                    }
                ]
            }
        )
        == ["scripts/dependent_chain_fixture.py"],
        "stale by construction",
    )
    try:
        rail.ack_keys({"acknowledgements": [{"file": "scripts/a.py", "sha256_16": "d1"}]})
        bad_ack_refused = False
    except SystemExit:
        bad_ack_refused = True
    check(
        "an acknowledgement with NO reason REFUSES the rail rather than waving bytes through (D-405/D-3273)",
        bad_ack_refused,
        "SystemExit" if bad_ack_refused else "no refuse",
    )
    try:
        rail.draw_policy({})
        refused = False
    except SystemExit:
        refused = True
    check(
        "an ABSENT draw policy REFUSES the rail instead of defaulting to 'any APPROVE' (C16/D-2957)",
        refused,
        "SystemExit" if refused else "no refuse",
    )

    # T-320 CENSUS CONTROLS: the shrink-only debt decision, in BOTH directions (a rail never seen to refuse is a
    # comment, BUG-492). The 2026-11-02 shape: a NEW over-cap writer against a pin that declared only the pre-existing
    # debt must read RED even though the file was never staged.
    rc, grew, shrank = rail.census_verdict(
        {"scripts/recompute_decision_summary.py"}, {"pipeline/stage4_merge.py"}
    )
    check(
        "a NEW over-cap writer reads RED even when absent from the staged set (T-320/BUG-1185)",
        rc == 1 and grew == ["scripts/recompute_decision_summary.py"],
        (rc, grew, shrank),
    )
    rc, grew, shrank = rail.census_verdict({"pipeline/stage4_merge.py"}, {"pipeline/stage4_merge.py"})
    check(
        "the SAME over-cap writer declared as debt stays GREEN (the rail cannot go red on history)",
        rc == 0 and not grew,
        (rc, grew, shrank),
    )
    rc, grew, shrank = rail.census_verdict(set(), {"pipeline/stage4_merge.py"})
    check(
        "debt that SHRANK is loud and NOT fatal (a repair is never punished)",
        rc == 0 and shrank == ["pipeline/stage4_merge.py"],
        (rc, grew, shrank),
    )
    rc = rail.census_verdict({"scripts/x.py"}, set())[0]
    check(
        "an over-cap writer with NO declared pin reads RED (fail closed, never silently green)",
        rc == 1,
        rc,
    )

    # T-425/BUG-1502 DRAW-SIZE CONTROLS: the population is a DECLARED SPLIT, so the rule is asked in all three
    # directions - a sized row is silent, a v2 row missing a field is RED, and a row drawn BEFORE the contract is not
    # asked at all (demanding a field of it would be the D-3516 restamping defect at the journal layer).
    fields, min_version = rail.size_contract(cfg)
    sized_ok = {("scripts/a.py", "d1"): [{"verdict": "APPROVE", "review_prompt_version": min_version,
                                         "prompt_tokens": 606, "source_bytes": 1842, "tier": "deep", "scope": "diff"}]}
    #: T-437/R-42: the REGIME is now a declared cell, so an otherwise honest row that omits it is RED - and that arm is
    #: the one that matters, because a row without its regime is the "win on paper" the literature names: the same
    #: artifact can pass at one budget and abstain at another, so a comparison across regimes is not a comparison.
    regime_missing = {("scripts/a2.py", "d1b"): [{"verdict": "APPROVE", "review_prompt_version": min_version,
                                                  "prompt_tokens": 606, "source_bytes": 1842, "scope": "diff"}]}
    #: THE CONTROL TESTS THE LAW, NOT THE LIVE DECLARATION (fixed 2026-11-15 minutes after it went red): asking it with
    #: the repository's current `row_fields` made it a control on TODAY'S CONFIG, so it turned red when the regime cell
    #: was rightly reverted for T-440 - a control that fails because the world changed is a control that will be edited
    #: rather than obeyed. It now drives the list explicitly: when the regime IS required, a row without it is RED.
    check("a sized row that omits its REGIME reads RED once the regime is required (a win without its regime is a win on paper)",
          rail.undeclared_sizes(regime_missing, [*fields, "tier"], min_version)[0] != [], True)
    check(
        "a row drawn under the data-region contract that states its size is SILENT (the rule refuses no honest row)",
        rail.undeclared_sizes(sized_ok, fields, min_version) == ([], 1),
        rail.undeclared_sizes(sized_ok, fields, min_version),
    )
    sized_bad = {("scripts/b.py", "d2"): [{"verdict": "APPROVE", "review_prompt_version": min_version,
                                           "prompt_tokens": 606, "tier": "deep", "scope": "file"}]}
    check(
        "a sized row that OMITS a declared field reads RED - the writer cannot quietly drop the size again (BUG-492)",
        rail.undeclared_sizes(sized_bad, fields, min_version)[0] != []
        and rail.undeclared_sizes(sized_bad, fields, min_version)[1] == 1,
        rail.undeclared_sizes(sized_bad, fields, min_version),
    )
    pre_fix = {("scripts/c.py", "d3"): [{"verdict": "APPROVE", "max_tokens": 4000}]}
    check(
        "a row drawn BEFORE the contract is the declared pre-fix split and is NOT asked for a field invented later "
        "(D-3509/D-3516)",
        rail.undeclared_sizes(pre_fix, fields, min_version) == ([], 0),
        rail.undeclared_sizes(pre_fix, fields, min_version),
    )
    try:
        rail.size_contract({k: v for k, v in cfg.items() if k != rail.DATA_REGION_KEY})
        size_refused = False
    except SystemExit:
        size_refused = True
    check(
        "an ABSENT data_region declaration REFUSES the rail instead of asking every row for nothing "
        "(a population of zero is the defect, not a pass)",
        size_refused,
        "SystemExit" if size_refused else "no refuse",
    )

    # ── D-3512 CONTROL MATRIX (6 cases, deterministic, no model, no network) ────────────────────────────────────
    #: Cases 1 and 3 are the two that matter: 1 proves the route cannot LOOSEN the rail for a file nobody diffed,
    #: and 3 proves a verdict cannot MIGRATE to different bytes. Without them this change is a loosening with a
    #: design document; with them it is a control.
    over = 152966
    cap = 100000
    pol = {"terminal": ["REJECT"], "budget_field": "max_tokens", "abstention": ["INSUFFICIENT", "TRUNCATED"]}
    acked_none: set = set()
    file_approve = [{"verdict": "APPROVE", "max_tokens": 4000, "sha256_16": "aaaa"}]
    scope_ok = {"present": True, "digest": "bbbb", "size": 4529, "diff_cap": 60000, "forbidden": False}
    div_approve = [{"verdict": "APPROVE", "max_tokens": 4000, "sha256_16": "bbbb", "scope": "diff"}]

    # 1 - an over-cap file with a FILE approve but NO diff declared is still refused (today's behaviour, preserved)
    check("D-3512 case 1: an over-cap file with only a whole-file APPROVE stays 'oversized'",
          rail.certify("pipeline/stage4_merge.py", "aaaa", over, cap, file_approve, pol, acked_none, 4000) == "oversized",
          rail.certify("pipeline/stage4_merge.py", "aaaa", over, cap, file_approve, pol, acked_none, 4000))

    # 2 - the same file with a MATCHING diff APPROVE certifies
    check("D-3512 case 2: a matching diff APPROVE on an over-cap file certifies 'ok'",
          rail.certify("pipeline/stage4_merge.py", "aaaa", over, cap, div_approve, pol, acked_none, 4000,
                  scope=scope_ok) == "ok",
          rail.certify("pipeline/stage4_merge.py", "aaaa", over, cap, div_approve, pol, acked_none, 4000, scope=scope_ok))

    # 3 - a verdict about OTHER bytes must not migrate (simulated restage)
    stale = {"present": True, "digest": "cccc", "size": 4529, "diff_cap": 60000, "forbidden": False}
    check("D-3512 case 3: a diff APPROVE on a STALE digest is 'oversized' (a verdict cannot migrate)",
          rail.certify("pipeline/stage4_merge.py", "aaaa", over, cap, div_approve, pol, acked_none, 4000,
                  scope=stale) == "oversized",
          rail.certify("pipeline/stage4_merge.py", "aaaa", over, cap, div_approve, pol, acked_none, 4000, scope=stale))

    # 4 - a diff REJECT is terminal on those bytes: contested, exactly as a file REJECT would be (BUG-1199 intact)
    both = [{"verdict": "REJECT", "max_tokens": 4000, "sha256_16": "bbbb", "scope": "diff"},
            {"verdict": "APPROVE", "max_tokens": 4000, "sha256_16": "bbbb", "scope": "diff"}]
    check("D-3512 case 4: a diff REJECT plus a diff APPROVE is 'contested' (BUG-1199 unchanged)",
          rail.certify("pipeline/stage4_merge.py", "aaaa", over, cap, both, pol, acked_none, 4000,
                  scope=scope_ok) == "contested",
          rail.certify("pipeline/stage4_merge.py", "aaaa", over, cap, both, pol, acked_none, 4000, scope=scope_ok))

    # 5 - a diff APPROVE under the declared budget is refused by the SAME clause as a file one (not a weaker rule)
    cheap = [{"verdict": "APPROVE", "max_tokens": 2000, "sha256_16": "bbbb", "scope": "diff"}]
    check("D-3512 case 5: a diff APPROVE at 2000 under budget 4000 is 'under_budget' (same clause as a file draw)",
          rail.certify("pipeline/stage4_merge.py", "aaaa", over, cap, cheap, pol, acked_none, 4000,
                  scope=scope_ok) == "under_budget",
          rail.certify("pipeline/stage4_merge.py", "aaaa", over, cap, cheap, pol, acked_none, 4000, scope=scope_ok))

    # 6 - the diff's OWN cap, which is a property of the reviewer and not of the file
    big = {"present": True, "digest": "bbbb", "size": 61000, "diff_cap": 60000, "forbidden": False}
    check("D-3512 case 6: a 61,000-char diff is 'diff_oversized' (the diff carries its own cap)",
          rail.certify("pipeline/stage4_merge.py", "aaaa", over, cap, div_approve, pol, acked_none, 4000,
                  scope=big) == "diff_oversized",
          rail.certify("pipeline/stage4_merge.py", "aaaa", over, cap, div_approve, pol, acked_none, 4000, scope=big))

    # 7 - CLAUSE A AS A CONTROL, not a comment: the route may not review its own loosening
    for self_path in (cfg.get(rail.DIFF_SCOPE_KEY) or {}).get("never_self_review") or []:
        forb = {"present": True, "digest": "bbbb", "size": 4529, "diff_cap": 60000, "forbidden": True}
        check("D-3512 clause A fires for " + self_path + " (diff scope refused on the gate's own files)",
              rail.certify(self_path, "aaaa", over, cap, div_approve, pol, acked_none, 4000, scope=forb) == "diff_forbidden",
              rail.certify(self_path, "aaaa", over, cap, div_approve, pol, acked_none, 4000, scope=forb))

    # 8 - an absent scope reproduces the pre-D-3512 answer exactly (the change cannot alter the old path)
    check("D-3512: scope=None on an over-cap file is still 'oversized' (the old path is untouched)",
          rail.certify("pipeline/stage4_merge.py", "aaaa", over, cap, div_approve, pol, acked_none, 4000) == "oversized",
          rail.certify("pipeline/stage4_merge.py", "aaaa", over, cap, div_approve, pol, acked_none, 4000))

    # 9-12 - D-3514/BUG-1498: a DECLARED file UNDER the cap is reviewed by its change, and the declaration is what
    # licenses it. Control 10 is the load-bearing one: identical size, identical draws, no declaration -> refused.
    # Without it, control 9 would only prove that an under-cap file can be certified at all.
    small = cap - 1000
    declared_ok = {"present": True, "digest": "bbbb", "size": 4529, "diff_cap": 60000, "forbidden": False,
                   "declared_why": "BUG-1498: control fixture"}
    check("D-3514 case 9: an UNDER-cap DECLARED file with a matching diff APPROVE is 'ok'",
          rail.certify("pipeline/stage6_commit.py", "aaaa", small, cap, div_approve, pol, acked_none, 4000,
                  scope=declared_ok) == "ok",
          rail.certify("pipeline/stage6_commit.py", "aaaa", small, cap, div_approve, pol, acked_none, 4000,
                  scope=declared_ok))
    no_decl = [{"verdict": "APPROVE", "max_tokens": 4000, "sha256_16": "bbbb", "scope": "diff"}]
    check("D-3514 case 10: the SAME under-cap file with the SAME diff APPROVE but NO declaration refuses "
          "(the declaration licenses the route, not the size)",
          rail.certify("pipeline/stage6_commit.py", "aaaa", small, cap, no_decl, pol, acked_none, 4000) != "ok",
          rail.certify("pipeline/stage6_commit.py", "aaaa", small, cap, no_decl, pol, acked_none, 4000))
    empty_diff = {"present": False, "digest": "", "size": 0, "diff_cap": 60000, "forbidden": False,
                  "declared_why": "BUG-1498: control fixture"}
    check("D-3514 case 11: a DECLARED file with an EMPTY staged diff refuses (no diff means no verdict)",
          rail.certify("pipeline/stage6_commit.py", "aaaa", small, cap, div_approve, pol, acked_none, 4000,
                  scope=empty_diff) != "ok",
          rail.certify("pipeline/stage6_commit.py", "aaaa", small, cap, div_approve, pol, acked_none, 4000,
                  scope=empty_diff))
    for self_path in (cfg.get(rail.DIFF_SCOPE_KEY) or {}).get("never_self_review") or []:
        forb_small = {"present": True, "digest": "bbbb", "size": 4529, "diff_cap": 60000, "forbidden": True,
                      "declared_why": "control"}
        check("D-3514 case 12: clause A still fires on the gate's own files at ANY size (" + self_path + ")",
              rail.certify(self_path, "aaaa", small, cap, div_approve, pol, acked_none, 4000,
                      scope=forb_small) == "diff_forbidden",
              rail.certify(self_path, "aaaa", small, cap, div_approve, pol, acked_none, 4000, scope=forb_small))

    #: BUG-1503/T-430 — THE KIND SPLIT, in BOTH directions plus the hole that would make it an exemption rather than a
    #: certification. Fixtures are PURE (a hand-built config), so the refusal can be SEEN rather than assumed.
    split_cfg = {
        rail.CERTIFICATION_KEY: {
            "kinds": {
                "declaration": {
                    "instrument": "declaration_rails",
                    "paths": ["config/*.yaml"],
                    "rail_commands": ["python3 scripts/check_declaration_consumers.py --staged"],
                },
                "code": {"instrument": rail.SEAT_INSTRUMENT, "paths": []},
            }
        }
    }
    boundary_ok = ["python3 scripts/check_declaration_consumers.py --staged"]
    check("SPLIT: a declaration is certified by the declaration rails, not the seat",
          rail.certifier_for("config/domain_anchors.yaml", split_cfg) == "declaration_rails", "declaration_rails")
    check("SPLIT: a module is still the SEAT question (the split did not touch code)",
          rail.certifier_for("scripts/task_register.py", split_cfg) == rail.SEAT_INSTRUMENT, rail.SEAT_INSTRUMENT)
    check("SPLIT: an UNKNOWN kind falls back to the seat (fail closed, never a free exemption)",
          rail.certifier_for("pipeline/weird.bin", {"nonesuch": True}) == rail.SEAT_INSTRUMENT, rail.SEAT_INSTRUMENT)
    check("SPLIT: a well-formed split raises no fault",
          rail.certification_faults(split_cfg, boundary_ok) == [], [])
    hole_cfg = {
        rail.CERTIFICATION_KEY: {
            "kinds": {
                "declaration": {
                    "instrument": "declaration_rails",
                    "paths": ["config/*.yaml"],
                    "rail_commands": ["python3 scripts/check_nobody_invokes_this.py --staged"],
                }
            }
        }
    }
    check("SPLIT: an instrument the commit boundary does NOT run is REFUSED (the exemption-as-hole test)",
          bool(rail.certification_faults(hole_cfg, boundary_ok)), True)
    nameless_cfg = {rail.CERTIFICATION_KEY: {"kinds": {"declaration": {"instrument": "declaration_rails",
                                                                  "paths": ["config/*.yaml"]}}}}
    check("SPLIT: an instrument that names no rail is a NAME, not an instrument (BUG-540)",
          bool(rail.certification_faults(nameless_cfg, boundary_ok)), True)
    pathless_cfg = {rail.CERTIFICATION_KEY: {"kinds": {"declaration": {"instrument": "declaration_rails",
                                                                  "paths": [],
                                                                  "rail_commands": boundary_ok}}}}
    check("SPLIT: a kind that names no paths certifies nothing while reading as a split",
          bool(rail.certification_faults(pathless_cfg, boundary_ok)), True)

    #: THE BYPASS (D-3514 clause A), in BOTH directions. A split that can take a PROGRAM off the seat is not a split,
    #: it is an exemption - and the fixture is the exact YAML that would have done it, which every other test in this
    #: block passes. The quiet arm matters as much as the loud one: a guard that reds on the lawful split would be a
    #: rail nobody can satisfy (BUG-540), and this repository has refused two of those in one day.
    bypass_cfg = {
        rail.CERTIFICATION_KEY: {
            "code_suffixes": [".py"],
            "kinds": {
                "bypass": {
                    "instrument": "declaration_rails",
                    "paths": ["scripts/*.py"],
                    "rail_commands": ["python3 scripts/check_declaration_consumers.py --staged"],
                },
                "code": {"instrument": rail.SEAT_INSTRUMENT, "paths": []},
            },
        }
    }
    check("SPLIT: a kind that claims a PROGRAM is REFUSED (a config edit may not stop a module being read)",
          bool(rail.seat_bypass_faults(bypass_cfg, ["scripts/task_register.py"])), True)
    check("SPLIT: the lawful split raises no bypass fault on the same module (the quiet arm)",
          rail.seat_bypass_faults({rail.CERTIFICATION_KEY: {"code_suffixes": [".py"], "kinds": split_cfg[rail.CERTIFICATION_KEY]["kinds"]}},
                             ["scripts/task_register.py", "config/domain_anchors.yaml"]) == [], [])
    check("SPLIT: a split that never says what a PROGRAM is cannot show it leaves programs alone",
          bool(rail.seat_bypass_faults(split_cfg, ["config/domain_anchors.yaml"])), True)

    #: T-436 — THE WIDENING COMPARATOR, asked of the PURE core only: the I/O wrapper reads the repository, so a fixture
    #: cannot stand in for it and pretending otherwise would be a control that tests nothing. Three arms: a rise is
    #: seen, a FALL is quiet (a repair must never be punished - BUG-540), and a DELETED limit is a rise to infinity.
    staged_limits = {"tiers": {"deep": {"max_tokens": 8000, "max_source_chars": 100000}}, "diff_scope": {"diff_cap_chars": 60000}}
    head_limits = {"tiers": {"deep": {"max_tokens": 4000, "max_source_chars": 100000}}, "diff_scope": {"diff_cap_chars": 60000}}
    rises = rail.widened("cfg", rail.numeric_leaves(staged_limits), rail.numeric_leaves(head_limits))
    check("WIDEN: a limit that ROSE is a fault", len(rises) == 1 and "max_tokens: 4000 -> 8000" in rises[0], True)
    check("WIDEN: a limit that FELL is quiet (a repair is never punished)",
          rail.widened("cfg", rail.numeric_leaves(head_limits), rail.numeric_leaves(staged_limits)) == [], [])
    check("WIDEN: a limit that VANISHED is a rise to infinity, not a clean diff",
          any("ABSENT" in r for r in rail.widened("cfg", rail.numeric_leaves({"a": 1}), rail.numeric_leaves({"a": 1, "b": 2}))), True)
    check("WIDEN: a BOOLEAN is not a number (a flag flipped off is not a narrowing)",
          rail.numeric_leaves({"flag": True, "n": 3}) == {"n": 3}, True)
    check("WIDEN: a rise with NO minted record is REFUSED (the silent-diff arm)",
          len(rail.licence_for(rises, set())[0]) == 1, True)
    check("WIDEN: a rise WITH a newly minted record is AUTHORISED (the authored-act arm)",
          rail.licence_for(rises, {"D-9999"}) == ([], list(rises)), True)
    check("WIDEN: nothing rising is never a licence question", rail.licence_for([], {"D-9999"}) == ([], []), True)

    #: BUG-1505 — THE BLIND SIDE. Measured on four degenerate inputs before the fix: 3 of 4 answered CLEAN. The four are
    #: now controls, because a guard's degenerate branch is where it quietly becomes a comment, and the only defence is
    #: a control that watches the branch itself. The two "no subject" arms stay LOUD-FREE on purpose: they are the only
    #: two inputs where "clean" is TRUE, and refusing them would make the rail answer a question nobody asked.
    real_blob, real_has = rail.git_blob, rail.git_has
    head_ok = "tiers:\n  deep:\n    max_tokens: 4000\n"
    staged_big = "tiers:\n  deep:\n    max_tokens: 99000\n"
    cases = {
        "INDEX unreadable": (lambda p_, r: "" if r == "" else head_ok, True, True),
        "HEAD unreadable": (lambda p_, r: "" if r != "" else head_ok, True, True),
        "staged UNPARSEABLE": (lambda p_, r: "tiers: [oops\n" if r == "" else head_ok, True, True),
        "raise, both readable": (lambda p_, r: staged_big if r == "" else head_ok, True, True),
        "not in the INDEX at all": (None, False, False),
        "not in HEAD at all (new file)": (None, True, False),
    }
    for label, (blob, has_index, has_head) in cases.items():
        if blob is not None:
            rail.git_blob = blob
        rail.git_has = lambda p_, r, hi=has_index, hh=has_head: (hi if r == "" else hh)
        out = rail.widening_faults({})
        quiet_expected = label.startswith("not in")
        check(
            "BLIND: " + label + (" is QUIET (nothing to compare)" if quiet_expected else " is LOUD, never clean"),
            (out == []) if quiet_expected else bool(out),
            out,
        )
    rail.git_blob, rail.git_has = real_blob, real_has

    #: BUG-1364/D-3571 — THE SEAT'S SAMPLING CONTRACT, in BOTH directions. The defect these controls exist for is a
    #: MEASUREMENT-vs-DEPLOYMENT mismatch, which is invisible by construction: every past accuracy reading keeps its
    #: published number while the boundary quietly samples differently. Control 1 is the LIVE agreement; 2 and 3 are
    #: the two ways it can break (the value drifts inside the transport, the seat switches transport); 4 is the
    #: fail-closed limb, because an undeclared contract must refuse rather than default to the value it happens to
    #: already send.
    live_cfg = rail.load_config()
    check(
        "SAMPLING: the live declaration is the contract the seat's transport actually SENDS",
        rail.sampling_faults(live_cfg) == [],
        rail.sampling_faults(live_cfg),
    )
    with tempfile.TemporaryDirectory() as fx:
        fx_path = Path(fx)
        (fx_path / "tools").mkdir()
        (fx_path / "scripts").mkdir()
        (fx_path / "tools" / "t_mod.py").write_text('payload = {"temperature": 0.7}\n', encoding="utf-8")
        (fx_path / "scripts" / "r_mod.py").write_text(
            "from t_mod import call_ex\n", encoding="utf-8"
        )
        drifted = {
            "draw_policy": {
                "sampling": {
                    "temperature": 0.0,
                    "transport": "tools/t_mod.py",
                    "function": "call_ex",
                    "reviewer": "scripts/r_mod.py",
                }
            }
        }
        out = rail.sampling_faults(drifted, root=fx_path)
        check(
            "SAMPLING: a transport sending a DIFFERENT temperature is a FAULT, never a note",
            len(out) == 1 and "does not send the DECLARED" in out[0],
            out,
        )
        (fx_path / "tools" / "t_mod.py").write_text('payload = {"temperature": 0.0}\n', encoding="utf-8")
        (fx_path / "scripts" / "r_mod.py").write_text("from other_mod import call_ex\n", encoding="utf-8")
        out = rail.sampling_faults(drifted, root=fx_path)
        check(
            "SAMPLING: a seat that imports a DIFFERENT transport is a FAULT (C21 second request shape)",
            len(out) == 1 and "does not import from" in out[0],
            out,
        )
        (fx_path / "scripts" / "r_mod.py").write_text("from t_mod import something_else\n", encoding="utf-8")
        out = rail.sampling_faults(drifted, root=fx_path)
        check(
            "SAMPLING: importing the transport but NOT the declared callable is a FAULT",
            len(out) == 1 and "not `call_ex`" in out[0],
            out,
        )
    try:
        rail.sampling_contract({"draw_policy": {}})
        undeclared = "PASSED - an undeclared contract reads green"
    except SystemExit:
        undeclared = "refused"
    check(
        "SAMPLING: an UNDECLARED sampling contract is FAIL-CLOSED, never defaulted to 0.0",
        undeclared == "refused",
        undeclared,
    )

    # ── THE REVIEW CONTEXT (BUG-1712 limb (b); the WIRE repaired by BUG-1713) ────────────────────────────────
    # An APPROVE is evidence about the ARTEFACT only if the reviewer was judging the artefact. A context may POINT at
    # the change and may never ARGUE for it, and the difference is decided by ONE question: is every AUTHOR-supplied
    # context digest the staged diff of this file? No threshold, no fitted cut-off, no model call.
    #
    # THESE CONTROLS ALL PASSED WHILE THE RULE WAS INERT, and that is the lesson they now carry. They synthesised
    # `context_files` - the name the GATE's receipt uses - because that is the name the reader asked for. But the
    # VERDICT JOURNAL is written by scripts/r5_code_review.py, which records `context_inputs`, and no row in 1,554
    # ever carried the key under test. On the rule's FIRST live use, three approvals taken with their staged diff in
    # front of the model all read `cold`. A control that tests the function and not the WIRE is a control of nothing,
    # so the junction is now controlled directly (CONTEXT/WIRE below) against the writer's own source, and every
    # control here uses the journal's real key and the real origin vocabulary.
    diff_d = "abc1234567890abc"
    def draw(**kw: object) -> dict:
        return {"file": "x.py", "sha256_16": "d" * 16, "verdict": "APPROVE", **kw}
    def ctx(digest: str, origin: str = "operator") -> dict:
        return {"path": "ctx.patch", "sha256_16": digest, "origin": origin}
    check(
        "CONTEXT: nothing supplied is COLD, the strongest mode",
        rail.context_reading([draw()], {diff_d}) == ("cold", []),
        rail.context_reading([draw()], {diff_d})[0],
    )
    check(
        "CONTEXT: a context that IS the staged diff is a diff-POINTER and is admitted",
        rail.context_reading([draw(context_inputs=[ctx(diff_d)])], {diff_d}) == ("diff", []),
        rail.context_reading([draw(context_inputs=[ctx(diff_d)])], {diff_d})[0],
    )
    steered, faults = rail.context_reading([draw(context_inputs=[ctx("0" * 16)])], {diff_d})
    check(
        "CONTEXT: a context that is ANYTHING ELSE is STEERED and names the digest",
        steered == "steered" and len(faults) == 1 and "0" * 16 in faults[0],
        steered,
    )
    check(
        "CONTEXT: a COLD approval beside a steered one still carries the file (one clean instrument is enough)",
        rail.context_reading([draw(), draw(context_inputs=[ctx("0" * 16)])], {diff_d}) == ("cold", []),
        rail.context_reading([draw(), draw(context_inputs=[ctx("0" * 16)])], {diff_d})[0],
    )
    mixed = rail.context_reading([draw(verdict="REJECT"), draw(context_inputs=[ctx("0" * 16)])], {diff_d})
    check(
        "CONTEXT: STEERED is returned only when EVERY approval was steered (a REJECT in the mix changes nothing)",
        mixed[0] == "steered" and len(mixed[1]) == 1,
        mixed[0],
    )
    check(
        "CONTEXT: no approval at all is certify()'s finding, never this function's",
        rail.context_reading([draw(verdict="INSUFFICIENT", context_inputs=[ctx("0" * 16)])], {diff_d})
        == ("cold", []),
        rail.context_reading([draw(verdict="INSUFFICIENT", context_inputs=[ctx("0" * 16)])], {diff_d})[0],
    )
    check(
        "CONTEXT: a malformed context entry is IGNORED, not crashed on",
        rail.context_reading([draw(context_inputs=["not-a-dict"])], {diff_d}) == ("cold", []),
        rail.context_reading([draw(context_inputs=["not-a-dict"])], {diff_d})[0],
    )
    #: THE HARNESS'S OWN INPUTS ARE NOT ARGUMENTS. The evidence file, the derived contracts and the ride-along file are
    #: supplied to EVERY draw, so a reader that counted them would read every draw as steered and refuse the repo.
    check(
        "CONTEXT: a draw whose only inputs are the HARNESS's own reads COLD, not steered (or every draw would refuse)",
        rail.context_reading([draw(context_inputs=[ctx("0" * 16, "gate")])], {diff_d}) == ("cold", []),
        rail.context_reading([draw(context_inputs=[ctx("0" * 16, "gate")])], {diff_d})[0],
    )
    check(
        "CONTEXT: the harness's own input beside the author's diff is still a diff-POINTER (noise does not spoil it)",
        rail.context_reading([draw(context_inputs=[ctx("0" * 16, "gate"), ctx(diff_d)])], {diff_d})
        == ("diff", []),
        rail.context_reading([draw(context_inputs=[ctx("0" * 16, "gate"), ctx(diff_d)])], {diff_d})[0],
    )
    #: AN ABSENT ORIGIN IS THE AUTHOR'S. The reverse default would make the whole rule inert again - a harness input
    #: misread as an argument costs a re-draw, an argument misread as harness noise costs the guarantee.
    check(
        "CONTEXT: an input that declares NO origin is read as the AUTHOR's (the fail-closed direction)",
        rail.context_reading([draw(context_inputs=[{"path": "u.md", "sha256_16": "0" * 16}])], {diff_d})[0]
        == "steered",
        rail.context_reading([draw(context_inputs=[{"path": "u.md", "sha256_16": "0" * 16}])], {diff_d})[0],
    )
    #: BUG-1713: the state in which the rail CANNOT TELL is not a kind of steering. Naming it `steered` would publish a
    #: conclusion about the author's intent that the evidence does not support, and would send the reader to the wrong
    #: remedy - change the context, rather than draw again from a writer that records one.
    unprov, unprov_faults = rail.context_reading([draw(context_inputs=[{"path": "old.patch"}])], {diff_d})
    check(
        "CONTEXT: context with NO digest is UNPROVENANCED and refuses - never silently read as cold (BUG-1713)",
        unprov == "unprovenanced" and len(unprov_faults) == 1 and "cannot be checked" in unprov_faults[0],
        unprov,
    )
    check(
        "CONTEXT: the vocabulary is CLOSED, its order is the preference order, and ADMISSIBLE is its first two",
        rail.CONTEXT_MODES == ("cold", "diff", "steered", "unprovenanced")
        and rail.ADMISSIBLE_CONTEXTS == ("cold", "diff"),
        (rail.CONTEXT_MODES, rail.ADMISSIBLE_CONTEXTS),
    )
    #: CONTEXT/WIRE - the control the nine above needed and did not have. It reads the JOURNAL WRITER's own source and
    #: asserts that every key this reader depends on is a key that writer EMITS. Static on purpose: importing
    #: r5_code_review would execute a second module object of the door under test (the `_rail()` BUG-492 lesson, one
    #: level over), while the defect being guarded is a NAME, and a name is in the source exactly.
    def writer_keys() -> set:
        source = (Path(__file__).resolve().parent / "r5_code_review.py").read_text(encoding="utf-8")
        for node in ast.walk(ast.parse(source)):
            if isinstance(node, ast.FunctionDef) and node.name == "load_context":
                for sub in ast.walk(node):
                    if isinstance(sub, ast.Dict) and sub.keys and all(isinstance(k, ast.Constant) for k in sub.keys):
                        keys = {str(k.value) for k in sub.keys}
                        if "path" in keys:
                            return keys
        return set()
    required = {"path", "sha256_16", "origin"}
    check(
        "CONTEXT/WIRE: every key this rail reads is a key r5_code_review.load_context EMITS (BUG-1713)",
        required <= writer_keys(),
        sorted(required - writer_keys()),
    )
    rail_source = Path(__file__).with_name("check_r5_verdicts.py").read_text(encoding="utf-8")
    check(
        "CONTEXT/WIRE: the rail reads `context_inputs` and NEVER the gate receipt's `context_files` (the name "
        "mismatch that made this rule inert on its first live use)",
        'draw.get("context_inputs")' in rail_source and 'draw.get("context_files")' not in rail_source,
        "context_inputs",
    )

    print("  controls " + str(sum(results)) + "/" + str(len(results)) + " held")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(selftest())
