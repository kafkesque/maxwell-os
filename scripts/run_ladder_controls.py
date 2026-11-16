#!/usr/bin/env python3
"""run_ladder_controls.py - the ladder's KNOWN-ANSWER CONTROLS, split out of scripts/run_ladder.py 2026-11-16.

WHAT MOVED, AND THE MEASURED SIZE OF IT. The body of `selftest()` in scripts/run_ladder.py (its def line through
`return EXIT_FATAL if fail else EXIT_CLEAN`, 34,505 characters, holding its own nested `check()` and `ladder()`
helpers and 68 labelled controls) moved here as bytes. scripts/run_ladder.py: 110,378 -> 76,409 characters. This
file: 37,518 characters.

WHY. scripts/run_ladder.py stood at 110,378 characters against the deep-tier reviewer's declared
config/r5_review_gate.yaml#tiers.deep.max_source_chars of 100,000, and a source over that cap can never carry a
whole-file R5 verdict (BUG-746, D-3512): the gate refuses an oversized source rather than describe it, so every
edit to the harness cost a diff-scope negotiation instead of a review.

WHY THE CONTROLS ARE THE SEAM. They are reached by ONE caller - `--selftest` - which makes no model calls, mutates
no artifact, and returns the tri-state exit code; and they are the growth vector: every new collector rule lands
with a control beside it, so this block grows while the harness grows only when a rule is added. One control holds
a real `caffeinate` assertion and releases it; that behaviour moved unchanged.

THE LAYERING, AND WHY A DEFERRED IMPORT IS NOT A CYCLE. The controls call the harness's own rules with known
answers, so they import it at MODULE scope. The harness imports THIS module only inside `selftest()`, so nothing is
imported at harness-import time and the order is one-way in practice: controls -> harness at import, harness ->
controls at call. The control LABELS are matched, not read: config/rail_mutations.yaml mutates a RULE in the
harness and matches the `FAIL selftest/<label>` marker the control prints, so the labels moved as bytes and were
not retyped - no control, no label and no hand-computed answer changed.

PROOF. `scripts/run_ladder.py --selftest` prints IDENTICAL output before and after the move (68/68 controls),
diffed line for line.
"""
from __future__ import annotations

import contextlib
import io
import os
import subprocess
import sys

import yaml
import tempfile
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

_HERE = str(Path(__file__).resolve().parent)
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from run_ladder import (  # noqa: E402  (the harness owns the rules these controls falsify)
    EXIT_CLEAN, EXIT_FATAL, EXIT_OWED, GIT_OVERRIDES, REPO, SELF, TEMPLATE, _prepend_path, banner, body,
    by_products_declaration, cleared, cross_recipe_refusal, declared, duplicate_declaring_lines,
    duplicated_refusal, fast_budget, head_sha, line_set_fingerprint, names_rail, parse, parse_report,
    power_assertion, receipt_verdict, release_power_assertion, remedy_for, run_lines, scan_payload, shell_split,
    CFG, declared_boundary, opening_payload, receipt_path, tier_doc, tier_partition, uncollectable, whole_set_entry, worktree_state,
)


def selftest() -> int:
    """Known-answer controls over SYNTHETIC ladders: the collector's own rule must be SEEN to fire (BUG-492)."""
    ok = fail = 0

    def check(name: str, got: bool, why: str) -> None:
        nonlocal ok, fail
        if got:
            ok += 1
            print("  ok   selftest/" + name + ": " + why)
        else:
            fail += 1
            print("  FAIL selftest/" + name + ": " + why)

    def ladder(body_lines: list[str], neighbour: bool = False) -> str:
        text = "probe:\n" + "".join("    " + ln + "\n" for ln in body_lines)
        if neighbour:
            text += "other:\n    echo NOT_MY_LINE\n"
        return text

    one = ladder(["echo MARK_ONE", "sh -c 'exit 1'", "echo MARK_LATE", "sh -c 'exit 2'"])
    got = parse(one, "probe")
    check("one_recipe_is_not_the_whole_file", got == ["echo MARK_ONE", "sh -c 'exit 1'", "echo MARK_LATE",
                                                      "sh -c 'exit 2'"],
          "a ladder is a SET of recipes: only the collected recipe's declaring lines are read, in order")
    code, faults, _ = run_lines(got, quiet=True)
    check("late_fault_is_visible", len(faults) == 2 and code == EXIT_FATAL,
          "a RED line does NOT hide the fault after it: 2 fault(s) collected in one pass, worst rc=1 (BUG-573)")
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        run_lines(got)
    shown = buf.getvalue()
    check("a_late_line_still_RAN", "MARK_ONE" in shown and "MARK_LATE" in shown,
          "the line AFTER the fault was still executed and its own output is in the report: the scan is not a "
          "prefix - a collector that stopped at the first red would lose MARK_LATE")
    code2, faults2, _ = run_lines(["sh -c 'exit 2'"], quiet=True)
    check("owner_owed_only_is_not_fatal", code2 == EXIT_OWED and len(faults2) == 1,
          "the tri-state survives collection: 2 owner-owed outranks nothing and is NOT escalated to 1 (BUG-457)")
    code3, faults3, _ = run_lines(["sh -c 'exit 2' || [ $? -eq 2 ]", "echo TOLERATED"], quiet=True)
    check("the_line_own_guard_decides", code3 == EXIT_CLEAN and not faults3,
          "a line whose OWN text tolerates owner-owed is not a fault: the ladder's text is the ruler, not intent")
    code4, faults4, _ = run_lines(["echo BEFORE", "true", "echo AFTER"], quiet=True)
    check("negative_control_a_green_ladder_is_clean", code4 == EXIT_CLEAN and not faults4,
          "a ladder with no fault reports 0 fault(s) - a collector that always faults is a collector nobody reads")
    code5, faults5, _ = run_lines(["echo BEFORE", "sh -c 'exit 9'", "echo AFTER"], quiet=True)
    check("an_unknown_code_is_FATAL_not_owner_owed", code5 == EXIT_FATAL and len(faults5) == 1,
          "a code that is neither 0 nor 2 is not silently read as owner-owed: it is FATAL (C16)")
    neigh = parse(ladder(["echo MINE"], neighbour=True), "probe")
    check("a_neighbour_recipe_is_not_collected", neigh == ["echo MINE"],
          "the scan starts and ends at the collected recipe: another recipe's lines are not run")
    selfline = parse(ladder(["echo KEEP", "python3 scripts/" + SELF + " --banner probe"]), "probe")
    check("self_invocation_is_skipped", selfline == ["echo KEEP"],
          "a line that invokes the collector itself is dropped (a ladder that collects itself would recurse)")
    # BUG-1008 - the known instance is the LIVE line that produced the false red, not an invented one.
    tmpl = "{{just_executable()}} --list >/dev/null || { echo \"died\"; exit 1; }"
    kept, dropped = shell_split(["echo KEEP", tmpl])
    check("a_just_TEMPLATE_line_is_NOT_handed_to_the_shell", kept == ["echo KEEP"] and dropped == [tmpl],
          "BUG-1008: /bin/sh read `{{just_executable()}}` as `syntax error near unexpected token '}}'` (rc=2) "
          "and the whole-set receipt recorded a FAULT that turned `just health` from OWNER-OWED to FATAL")
    check("the_excluded_line_is_COUNTED_not_silently_dropped", len(parse_report(ladder([tmpl]), "probe")[1]) == 1,
          "a narrowed census that is REPORTED is not a blind spot: the exclusion count is the receipt of the "
          "narrowing (both directions of the BUG-1008 rule)")
    check("a_plain_line_is_untouched_by_that_rule", shell_split(["python3 x.py || exit 1"])[0] == ["python3 x.py || exit 1"],
          "the exclusion narrows ONLY template lines - a rule that drops every line would report a clean scan of "
          "nothing (negative control, BUG-492)")
    check("the_live_ladder_reports_its_own_TEMPLATE_exclusion",
          all(TEMPLATE.search(ln) for ln in uncollectable("health")) and len(uncollectable("health")) >= 1,
          "MEASURED on the LIVE ladder: every line the census excludes really carries just-template syntax, so "
          "the exclusion is a fact about the interpreter and not a filter that hides work")
    try:
        banner("health", "")
        banner_refused = False
    except SystemExit:
        banner_refused = True
    check("a_banner_with_no_WHOLE_SET_recipe_REFUSES_instead_of_crashing", banner_refused,
          "MEASURED 2026-10-25: `--banner health` with no --full raised TypeError AFTER printing its first line, "
          "so a declared mode produced a traceback - a crash reports nothing about the tree (C16/D-3150)")
    try:
        body("__no_such_recipe__")
        refused = False
    except SystemExit as e:
        refused = "rail_registry.yaml#recipes" in str(e)
    check("undeclared_recipe_is_refused", refused,
          "fail closed (C16): a recipe the ladder's OWN declaration does not govern is refused, not collected")
    try:
        body("__no_such_recipe__")
        named = False
    except SystemExit as e:
        named = "declared ladder" in str(e) or "rail_registry.yaml" in str(e)
    check("the_refusal_names_the_declaration", named, "the refusal names the home that decides, never a bare exit")
    dup_text = ladder(["echo MARK", "python3 scripts/lib/fixture.py --selftest || exit 1",
                       "python3 scripts/lib/fixture.py --selftest || exit 1"])
    dup_lines = parse(dup_text, "probe")
    dups = duplicate_declaring_lines(dup_lines)
    refused = duplicated_refusal("probe", "justfile", dups)
    check("a_duplicated_declaring_line_is_refused",
          len(dups) == 1 and dups[0][1] == 2 and dup_lines.count(dups[0][0]) == 2 and "justfile" in refused
          and "x2" in refused and dups[0][0] in refused,
          "BUG-584: a declaring line standing TWICE is refused, and the refusal NAMES the ladder, the count and "
          "the line - the census IS the count of these lines, so one line stands ONCE")
    check("negative_control_a_unique_ladder_is_refused_by_nothing",
          not duplicate_declaring_lines(parse(ladder(["echo A", "echo B"]), "probe")),
          "a ladder whose declaring lines are UNIQUE earns no refusal - a rule that refuses everything is not a "
          "rule (BUG-492; BUG-582 is the zero case)")
    ladder_path, recipes = declared()
    live = REPO / ladder_path
    both = live.is_file() and all(parse(live.read_text(encoding="utf-8"), r) for r in recipes)
    check("every_declared_recipe_has_declaring_lines", both,
          "D-405 both directions: each recipe config/rail_registry.yaml#recipes names yields >= 1 line ("
          + ", ".join(recipes) + ")")
    live_census = {r: duplicate_declaring_lines(parse(live.read_text(encoding="utf-8"), r)) for r in recipes}
    check("the_live_ladder_declares_each_line_once", not any(live_census.values()),
          "the LIVE ladder is clean in every declared recipe - the control that would have caught BUG-584 at the "
          "boundary (MEASURED 2026-09-27 before this landing: recipe health carried 98 line(s) where 97 are "
          "DISTINCT)")
    # ---- the TIER boundary (T-447): every input synthetic, so the cut is proved without running 1,219 s of rails
    deep = {"scripts/slow.py": 100.0, "scripts/also_slow.py": 50.0}
    always = {"scripts/pinned.py": "the anti-circle gate"}
    body_tier = ["python3 scripts/slow.py --check", "python3 scripts/fast.py --check",
                 "python3 scripts/pinned.py --check", "echo not a rail"]
    ran, skipped = tier_partition(body_tier, deep, always)
    check("a_fast_scan_skips_exactly_the_declared_deep_rails",
          ran == ["python3 scripts/fast.py --check", "python3 scripts/pinned.py --check", "echo not a rail"]
          and [rail for _line, rail, _s in skipped] == ["scripts/slow.py"],
          "T-447: the boundary is the DECLARED list, so a line the declaration does not name can never be skipped "
          "by it - and a line that is not a rail at all stays in the scan")
    check("an_always_rail_outranks_the_deep_list",
          any(names_rail(line, "scripts/pinned.py") for line in ran) and len(skipped) == 1,
          "T-447: the always list WINS over the cheap cut, because the only reason to be on it is that skipping it "
          "would make the fast scan a licence rather than a reading")
    check("a_rail_name_does_not_match_a_LONGER_name",
          not names_rail("python3 scripts/check_tests_extra.py", "scripts/check_tests.py"),
          "T-447: the match is boundary-aware - a substring rule would let a future rail inherit a skip it never "
          "asked for, which is the one way a fast path silently loses coverage")
    check("the_fast_population_is_the_complement_of_the_declared_one",
          len(ran) + len(skipped) == len(body_tier),
          "T-447: every declaring line is accounted for exactly once - a partition that dropped a line would read "
          "as a green scan that never ran it (C16)")

    breakages = [
        ("no tiers block", {}),
        ("an empty deep list", {"tiers": {"deep": [], "always": [{"rail": "scripts/fast.py", "why": "w"}]}}),
        ("a deep rail that does not exist",
         {"tiers": {"deep": [{"rail": "scripts/no_such_rail.py", "seconds": 1.0}],
                    "always": [{"rail": "scripts/fast.py", "why": "w"}]}}),
        ("a deep rail with no measured seconds",
         {"tiers": {"deep": [{"rail": "scripts/fast.py"}], "always": [{"rail": "scripts/parse.py", "why": "w"}]}}),
        ("an always rail with no reason",
         {"tiers": {"deep": [{"rail": "scripts/fast.py", "seconds": 1.0}],
                    "always": [{"rail": "scripts/parse.py"}]}}),
        ("a rail listed as BOTH deep and always",
         {"tiers": {"deep": [{"rail": "scripts/parse.py", "seconds": 1.0}],
                    "always": [{"rail": "scripts/parse.py", "why": "w"}]}}),
    ]
    for label, broken in breakages:
        try:
            tier_doc(broken)
            answered = "no raise"
        except SystemExit:
            answered = "raise"
        check("tier_declaration_refuses_" + label.replace(" ", "_"), answered == "raise",
              "T-447/D-405: a skip list is the one place a fast path can lose coverage silently, so every shape "
              "that could name nothing, name a ghost or name a rail twice is REFUSED rather than defaulted")

    budgets = [("a missing budget", {"tiers": {"deep": [{"rail": "scripts/parse.py", "seconds": 1.0}],
                                               "always": [{"rail": "scripts/fast.py", "why": "w"}]}}),
               ("a zero budget", {"tiers": {"fast_budget_seconds": 0, "deep": [], "always": []}})]
    for label, broken in budgets:
        try:
            fast_budget(broken)
            answered = "no raise"
        except SystemExit:
            answered = "raise"
        check("the_interactive_budget_refuses_" + label.replace(" ", "_"), answered == "raise",
              "T-447 clause 2: a tier with no declared wall-clock budget cannot be claimed to COMPLETE inside "
              "one, so the refusal is the claim's precondition rather than a formality")

    #: MEASURED 2026-11-16 - THIS CONTROL USED TO MAKE FOUR MUTATIONS UNPROVABLE. It asserted that the LIVE
    #: boundary resolves against the TREE. `config/rail_mutations.yaml#fixture` copies `scripts`, `config` and
    #: `tools/r5_fixture_items` and never `pipeline`, and four tier rails live in `pipeline/`, so every sandbox
    #: read "already red before any mutation" and the rules those mutations exist to prove proved NOTHING - the
    #: gate's teeth lost to a control, which is the one place they can be lost silently. The D-3526 lesson one
    #: layer over: a control must speak about the world it is in, and a sandbox is BY CONSTRUCTION a partial copy.
    #: So the question is split where the answers live - the LIVE block must be READABLE anywhere (pure parse, no
    #: tree), and the ghost refusal is proven on a KNOWN-ANSWER declaration that names its ghost in both
    #: directions. The live ghost check is not dropped: it stays in tier_declaration(), where a scan of the real
    #: tree meets it as a named refusal, and check_rail_registry independently proves every declared rail runs.
    live_doc = yaml.safe_load(CFG.read_text(encoding="utf-8")) or {}
    try:
        live_deep, live_always = tier_doc(live_doc)
        named = "read (" + str(len(live_deep)) + " deep, " + str(len(live_always)) + " always)"
    except SystemExit as err:
        named = "REFUSED: " + str(err)
    check("the_LIVE_tier_boundary_is_READABLE_in_any_tree", named.startswith("read") and live_deep and live_always,
          "T-447: the declared boundary PARSES wherever this selftest runs - " + named)
    #: BOTH DIRECTIONS, and the ROOT is a parameter rather than this repo: the honest declaration must be READ and
    #: the ghost must RAISE. A control that only showed the quiet case would leave the refusal unproven, and one
    #: that only showed the raise would leave the reader free to refuse everything.
    honest = {"tiers": {"fast_budget_seconds": 1, "always": [{"rail": "scripts/run_ladder.py", "why": "known answer"}],
                        "deep": [{"rail": "scripts/run_ladder_controls.py", "seconds": 1.0}]}}
    ghosted = {"tiers": {"fast_budget_seconds": 1, "always": [{"rail": "scripts/run_ladder.py", "why": "known answer"}],
                         "deep": [{"rail": "scripts/run_ladder_controls.py", "seconds": 1.0},
                                  {"rail": "scripts/no_such_rail_anywhere.py", "seconds": 2.0}]}}
    kd, ka = declared_boundary(honest, REPO)
    refused = ""
    try:
        declared_boundary(ghosted, REPO)
    except SystemExit as err:
        refused = str(err)
    check("a_GHOST_rail_is_REFUSED_and_a_REAL_one_is_NOT",
          bool(kd) and bool(ka) and "scripts/no_such_rail_anywhere.py" in refused
          and "scripts/run_ladder_controls.py" not in refused,
          "D-405/T-447: a typo in a skip list is a rail that silently stops running - the one failure a fast path "
          "introduces - so the honest declaration beside the ghost must be READ and the ghost NAMED and refused. "
          "The blank form of this control is what let the fixture's missing `pipeline` directory read as a real "
          "fault for a day (MEASURED 2026-11-16)")

    # ---- the RECEIPT (D-2983/BUG-759): one rule, five answers, every input synthetic (no live tree)
    moment = datetime(2026, 10, 13, 12, 0, tzinfo=UTC)
    coverage = line_set_fingerprint("probe", got)
    clean_tree = {"modified_at_start": [], "modified_at_end": [], "untracked_at_start": [], "minted_during_scan": []}
    fresh = {"state": "finished", "line_count": len(got), "line_set_fingerprint": coverage, "worst_rc": EXIT_CLEAN,
             "faults": [], "measured_at": (moment - timedelta(hours=1)).isoformat(timespec="seconds"),
             "head_at_start": "abc1234", "head_at_end": "abc1234", "worktree": dict(clean_tree)}
    rc, message = receipt_verdict(fresh, coverage, len(got), recipe="probe", now=moment, max_age_hours=72)
    check("a_recorded_green_scan_is_green", rc == EXIT_CLEAN and "MEASURED GREEN" in message,
          "D-2983: a whole-set verdict recorded over EXACTLY this coverage, inside its age budget, is the one "
          "state in which 'the ladder is green' is a measurement rather than a hope")
    #: BUG-1533, and it is the SAME defect as the one above one writer over: the OPEN record must belong to the
    #: home its FINISH will land on. MEASURED 2026-11-16: `record_open` carried no tier and took write_record's
    #: `all` default, so ONE `just health-fast` opened a claim on the whole-set home and closed it on the fast
    #: home - the full door then read UNKNOWN and only a 1,219 s scan could clear it. Both directions here: the
    #: default still means `all`, and a fast scan's opening names `fast` on the fast path.
    fast_open = opening_payload("probe", got, {}, tier="fast")
    all_open = opening_payload("probe", got, {})
    check("a_scan_OPENS_the_claim_it_will_CLOSE",
          fast_open.get("tier") == "fast" and all_open.get("tier") == "all"
          and receipt_path("fast") != receipt_path("all"),
          "T-447/BUG-1533: two paths, two claims - and the claim belongs to the PAIR of writes. An open record on "
          "one home with its finish on another leaves the first home reading UNKNOWN forever, which is a speed-up "
          "that costs the thing it was buying time for")
    fast_rec = dict(fresh, tier="fast", skipped_deep=["scripts/slow.py"])
    rc, message = receipt_verdict(fast_rec, coverage, len(got), recipe="probe", now=moment, max_age_hours=72)
    check("a_FAST_record_never_satisfies_the_whole_set_obligation",
          rc == EXIT_OWED and "tier fast" in message and "1 declared deep rail" in message,
          "T-447/D-2983: the fast path exists to be SKIPPED in the daily loop, so it must never be able to "
          "discharge the full-scan obligation - otherwise the 9.9x speed-up is bought by never measuring the "
          "slow third of the ladder again")
    pre_field = {k: v for k, v in fresh.items() if k != "tier"}
    rc, message = receipt_verdict(pre_field, coverage, len(got), recipe="probe", now=moment, max_age_hours=72)
    check("a_record_written_BEFORE_the_tier_field_still_reads_as_a_full_scan",
          rc == EXIT_CLEAN,
          "T-447: absent reads as 'all', which is what every pre-existing record did - a new field that silently "
          "invalidated the history it did not describe would be a false red on a true measurement")
    red = dict(fresh, worst_rc=EXIT_FATAL, faults=[{"line": "sh -c 'exit 1'", "rc": 1, "seconds": 0.1}])
    rc, message = receipt_verdict(red, coverage, len(got), recipe="probe", now=moment, max_age_hours=72)
    check("a_recorded_ladder_red_is_not_silently_green", rc == EXIT_FATAL and "1 fault" in message,
          "D-2983/BUG-759: a red the whole-set scan MEASURED may not go quiet - once a fault is recorded the "
          "fast ladder is red until it is fixed AND re-measured (C16)")
    rc, message = receipt_verdict(None, coverage, len(got), recipe="probe", now=moment, max_age_hours=72,
                                  absent="no receipt at .ladder_receipt.json")
    check("a_never_measured_ladder_is_UNKNOWN", rc == EXIT_OWED and "UNKNOWN" in message and "no receipt" in message,
          "D-2983: 'never measured on this machine' is a REPORTED state (loud, owner-owed, rc=2) - BUG-759 was a "
          "whole-set fault set that read as clean because nobody had asked")
    rc, message = receipt_verdict(fresh, "0000000000000000", len(got), recipe="probe", now=moment, max_age_hours=72)
    check("a_changed_ladder_invalidates_its_receipt", rc == EXIT_OWED and "UNKNOWN" in message
          and "0000000000000000" in message,
          "D-2983: a record measured over a DIFFERENT line set is evidence for a ladder that no longer exists "
          "(D-2660) - a coverage that changed is not a coverage that was met")
    old = dict(fresh, measured_at=(moment - timedelta(hours=80)).isoformat(timespec="seconds"))
    rc, message = receipt_verdict(old, coverage, len(got), recipe="probe", now=moment, max_age_hours=72)
    check("a_stale_record_is_UNKNOWN_by_age", rc == EXIT_OWED and "80.0h" in message,
          "D-2983: the age budget is DECLARED (config/rail_registry.yaml#ladder_receipt), so a green record "
          "cannot be relied on forever by silence")
    same = line_set_fingerprint("probe", ["echo A"]) == line_set_fingerprint("probe", ["echo A"])
    differs = line_set_fingerprint("probe", ["echo A"]) != line_set_fingerprint("probe", ["echo B"])
    elsewhere = line_set_fingerprint("probe", ["echo A"]) != line_set_fingerprint("other", ["echo A"])
    check("the_fingerprint_follows_the_line_set", same and differs and elsewhere,
          "D-2983: the coverage is the recipe AND its ordered declaring lines - an added line, a reordering or "
          "another recipe is a different coverage, and only a matching coverage makes a record comparable")
    with_entry = ladder(["echo A"], neighbour=True) + "fuller:\n    python3 scripts/" + SELF + " --collect probe\n"
    check("the_whole_set_entry_point_is_DERIVED_from_the_ladder", whole_set_entry("probe", with_entry) == "fuller",
          "D-2983: the entry point a remedy names is READ from the ladder's own bytes, so renaming that recipe "
          "cannot leave the remedy naming a recipe that is gone (D-405)")
    near = ladder(["echo A"]) + "deeper:\n    python3 scripts/" + SELF + " --collect probe-deep\n"
    check("a_longer_recipe_name_is_not_the_entry_for_a_shorter_one",
          whole_set_entry("probe", near) == "" and "NO entry point" in remedy_for("probe", near),
          "D-2983/BUG-492: '--collect probe-deep' is NOT an entry point for 'probe' - a prefix match would "
          "produce a remedy the ladder does not declare, and a whole-set mode nothing invokes is a control "
          "nothing runs")
    payload = scan_payload("probe", got, EXIT_FATAL, [("sh -c 'exit 1'", 1, 0.25)], 1.5, ladder="justfile",
                           opening={"started_at": (moment - timedelta(minutes=9)).isoformat(timespec="seconds"),
                                    "head": "abc1234", "worktree": {"modified": [], "untracked": []}},
                           head_at_end="abc1234", worktree={"modified": [], "untracked": []}, now=moment,
                           state="finished",
                           timings=[("echo MARK_ONE", 0.1), ("sh -c 'exit 1'", 0.2),
                                    ("echo MARK_LATE", 0.3), ("sh -c 'exit 2'", 0.4)])
    check("the_record_equals_the_measurement_it_took",
          payload["line_count"] == len(got) and payload["line_set_fingerprint"] == coverage
          and payload["worst_rc"] == EXIT_FATAL and len(payload["faults"]) == 1
          and payload["faults"][0]["rc"] == 1 and str(payload["measured_at"]).startswith("2026-10-13"),
          "D-2983: the record IS the measurement - a receipt that can drift from the run it describes would be "
          "read as evidence, which is worse than no receipt at all")
    check("the_record_persists_EVERY_line_cost_not_only_faults",
          len(payload["line_seconds"]) == len(got) and payload["line_seconds"][0]["line"] == "echo MARK_ONE"
          and payload["line_seconds"][1]["seconds"] == 0.2
          and payload["line_seconds"][3]["line"] == "sh -c 'exit 2'",
          "D-3263 F2: per-line seconds are recorded for EVERY declaring line, in order - a slow rail is usually "
          "a GREEN line, and `faults` alone cannot name which green lines are slow (the old shape discarded "
          "green timings)")
    # ---- WHICH BYTES (BUG-1010/D-3152 clause 2): an attribution rule with BOTH ends driven
    def record(**overrides: Any) -> dict:
        """A finished record over `got` with the opening/close readings a control wants to drive."""
        opening = {"started_at": (moment - timedelta(minutes=9)).isoformat(timespec="seconds"), "head": "abc1234",
                   "worktree": {"modified": [], "untracked": []}}
        worktree = {"modified": [], "untracked": []}
        opening = overrides.pop("opening", opening)
        worktree = overrides.pop("worktree", worktree)
        built = scan_payload("probe", got, EXIT_CLEAN, [], 540.0, ladder="justfile", opening=opening,
                             head_at_end="abc1234", worktree=worktree, now=moment, state="finished",
                             timings=[])
        built.update(overrides)
        return built

    rc, message = receipt_verdict(record(), coverage, len(got), recipe="probe", now=moment, max_age_hours=72)
    check("a_clean_scan_names_the_bytes_it_ran", rc == EXIT_CLEAN and "abc1234" in message,
          "BUG-1010: a record read on a clean tree at an unmoved HEAD is a verdict about that commit - the one "
          "state in which the commit sha is a NAME for the bytes that ran")
    rc, message = receipt_verdict(record(head_at_end="def5678"), coverage, len(got), recipe="probe", now=moment,
                                  max_age_hours=72)
    check("a_scan_whose_HEAD_MOVED_is_not_a_verdict_about_either_commit",
          rc == EXIT_OWED and "abc1234" in message and "def5678" in message,
          "BUG-1010 (b): a commit landed MID-SCAN, so the bytes measured belong to no commit - both shas are "
          "named, because the reader has to see WHICH two agreed no verdict covers")
    rc, message = receipt_verdict(record(opening={"started_at": "2026-10-13T11:51:00+00:00", "head": "abc1234",
                                                 "worktree": {"modified": ["scripts/run_ladder.py"],
                                                              "untracked": []}}),
                                  coverage, len(got), recipe="probe", now=moment, max_age_hours=72)
    check("a_scan_that_BEGAN_on_a_MODIFIED_tracked_file_is_OWNER_OWED",
          rc == EXIT_OWED and "run_ladder.py" in message and "does not contain" in message,
          "BUG-1010's OBSERVED case: a green receipt naming e239b52 for a run whose run_ladder.py was NOT "
          "e239b52 - the scan ran code no commit contains, and the path is NAMED so it can be fixed")
    rc, message = receipt_verdict(record(worktree={"modified": ["scripts/check_x.py"], "untracked": []}),
                                  coverage, len(got), recipe="probe", now=moment, max_age_hours=72)
    check("a_scan_that_ENDED_on_a_MODIFIED_tracked_file_is_OWNER_OWED",
          rc == EXIT_OWED and "check_x.py" in message,
          "the same defect at the close: something the scan RAN rewrote the tree it was measuring, so the later "
          "rails did not see the bytes the earlier ones did")
    rc, message = receipt_verdict(record(head_at_end=""), coverage, len(got), recipe="probe", now=moment,
                                  max_age_hours=72)
    check("a_record_that_names_NO_commit_is_OWNER_OWED_never_green",
          rc == EXIT_OWED and "names no commit" in message,
          "D-405/BUG-1018's class: git refusing to answer is not a clean answer - a verdict whose subject is "
          "absent may not be reported as a verdict (fail-closed)")
    rc, message = receipt_verdict(record(state="running", worst_rc=None, head_at_end=""),
                                  coverage, len(got), recipe="probe", now=moment, max_age_hours=72)
    check("an_UNFINISHED_scan_is_OWNER_OWED_and_never_green",
          rc == EXIT_OWED and "BEGAN" in message and "half-run" in message,
          "BUG-1010 (a): a scan that was KILLED leaves `state: running` - MEASURED 2026-10-25 a detached scan "
          "vanished at rail 180/194 and left the tree indistinguishable from one never scanned")
    unschema = record()
    unschema.pop("state")
    rc, message = receipt_verdict(unschema, coverage, len(got), recipe="probe", now=moment, max_age_hours=72)
    check("a_record_that_cannot_say_it_FINISHED_is_UNKNOWN_not_green",
          rc == EXIT_OWED and "FINISHED" in message,
          "the schema-1 shape is NAMED rather than assumed: a record written by a collector younger than this "
          "rule had no field in which to say it finished, so no old green survives the change by silence")
    minted = record(worktree={"modified": [], "untracked": ["governance/evidence/NEW.json"]})
    rc, message = receipt_verdict(minted, coverage, len(got), recipe="probe", now=moment, max_age_hours=72)
    check("an_artefact_the_scan_MINTED_does_not_make_it_un_attributable",
          rc == EXIT_CLEAN and "1 minted during the scan" in message,
          "D-3151: gating on the record's OWN OUTPUTS would mark every scan that mints an evidence file "
          "un-attributable, and a rule that costs that much is a rule that gets bypassed - so it is REPORTED")
    # ---- D-3315/BUG-1257: the DECLARED by-product set, and the two directions that must BOTH hold
    declared_rows = by_products_declaration()
    tracked_and_named = bool(declared_rows) and all(
        "/" in row["path"] and not any(ch in row["path"] for ch in "*?[") and row["why"]
        and subprocess.run(["git", "ls-files", "--error-unmatch", row["path"]], cwd=str(REPO),
                           capture_output=True, text=True, env=cleared()).returncode == 0
        for row in declared_rows)
    check("every_declared_by_product_is_a_NAMED_TRACKED_file_with_a_reason",
          tracked_and_named,
          "D-3315: a by-product row must NAME one tracked file and say WHY (no glob, no directory - D-3191), "
          "because a PATTERN would let a future writer dirty the tree without anyone declaring it, and an "
          "UNTRACKED path can never gate, so declaring it would read as coverage while changing nothing")
    product_path = str(declared_rows[0]["path"]) if declared_rows else "governance/MUTATION_JOURNAL.jsonl"
    accounted = record(worktree={"modified": [product_path], "untracked": []})
    accounted["worktree"]["by_products"] = [{"path": product_path, "why": "control", "pre_sha16": "aaaa1111aaaa1111",
                                             "post_sha16": "bbbb2222bbbb2222", "changed": True}]
    rc, message = receipt_verdict(accounted, coverage, len(got), recipe="probe", now=moment, max_age_hours=72)
    check("a_DECLARED_by_product_makes_the_scan_attributable_AND_is_ACCOUNTED_with_its_digest_pair",
          rc == EXIT_CLEAN and "aaaa1111aaaa1111->bbbb2222bbbb2222" in message,
          "BUG-1257's MEASURED case: the rails' own selftests append a receipt row to "
          "governance/MUTATION_JOURNAL.jsonl, so EVERY green whole-set scan was un-attributable by construction "
          "and the remedy printed ('re-measure on a clean tree') was unachievable. The exclusion is not a shrug: "
          "the pre/post digest pair travels in the verdict sentence so the reader can re-hash and check")
    mixed = record(worktree={"modified": ["scripts/check_x.py", product_path], "untracked": []})
    mixed["worktree"]["by_products"] = [{"path": product_path, "why": "control", "pre_sha16": "aaaa1111aaaa1111",
                                         "post_sha16": "bbbb2222bbbb2222", "changed": True}]
    rc, message = receipt_verdict(mixed, coverage, len(got), recipe="probe", now=moment, max_age_hours=72)
    check("a_by_product_does_NOT_launder_an_UNDECLARED_tracked_change",
          rc == EXIT_OWED and "check_x.py" in message and product_path not in message,
          "the fail-closed direction is UNTOUCHED: one declared by-product excuses exactly one path, so a scan "
          "that also rewrote a rail still may not be read as a verdict - and the verdict names ONLY the "
          "undeclared path, so the reader is not sent to audit the file the declaration already accounts for")
    inherited = record(opening={"started_at": "2026-10-13T11:51:00+00:00", "head": "abc1234",
                                "worktree": {"modified": [], "untracked": ["notes.py"]}},
                       worktree={"modified": [], "untracked": ["notes.py", "art.json"]})
    rc, message = receipt_verdict(inherited, coverage, len(got), recipe="probe", now=moment, max_age_hours=72)
    check("what_was_UNTRACKED_BEFORE_and_what_APPEARED_are_counted_APART",
          rc == EXIT_CLEAN and "1 file(s) untracked at start" in message and "1 minted" in message,
          "the one distinction the record has to keep: an inherited uncommitted file is state the run did not "
          "create, an appearing one is the run's own output - counting them as one number would make the note "
          "unreadable and its absence in the verdict unfalsifiable")
    rc, message = receipt_verdict(record(), coverage, len(got), recipe="probe", now=moment, max_age_hours=72,
                                  current_head="fa913db")
    check("a_green_record_says_when_the_tree_MOVED_after_it",
          rc == EXIT_CLEAN and "measured at abc1234" in message and "the tree now stands at fa913db" in message,
          "T-204: a receipt naming head abc1234 read while the tree is at fa913db names BOTH, so a reader knows "
          "'head abc1234' means 'measured there, since left' and never 'still here'")
    rc, message = receipt_verdict(record(), coverage, len(got), recipe="probe", now=moment, max_age_hours=72,
                                  current_head="abc1234")
    check("a_green_record_at_the_CURRENT_head_adds_NO_clause",
          rc == EXIT_CLEAN and "the tree now stands at" not in message,
          "T-204 negative: equal heads earn no clause - a message that always names the tree moved is noise the "
          "eye learns to skip, and the absence is what makes the clause falsifiable")
    check("a_SAME_recipe_rewrite_is_ALLOWED", cross_recipe_refusal({"recipe": "health"}, "health") == "",
          "BUG-1021: the ledger is meant to be replaced - a killed `health` run is recovered by re-running "
          "`health`, so a same-recipe rewrite is not refused (a rule that refuses both is not a rule, BUG-492)")
    deep_over_health = cross_recipe_refusal({"recipe": "health"}, "health-deep")
    health_over_deep = cross_recipe_refusal({"recipe": "health-deep"}, "health")
    check("a_CROSS_recipe_rewrite_is_REFUSED_naming_BOTH",
          deep_over_health != "" and "health" in deep_over_health and "health-deep" in deep_over_health
          and health_over_deep != "",
          "BUG-1021: `--collect health-deep` may not destroy a `health` verdict (and vice versa) - the refusal "
          "names both recipes and fires at WRITE time, not to the next reader")
    check("a_first_write_and_an_unschema_record_are_NOT_refused",
          cross_recipe_refusal(None, "health") == "" and cross_recipe_refusal({}, "health") == ""
          and cross_recipe_refusal(["not", "a", "dict"], "health") == "",
          "BUG-1021 negative: an absent, recipe-less or non-object existing record carries no recipe to compare, "
          "so the writer recovers it rather than bricking the ladder over recoverable runtime state")
    check("git_OWN_overrides_are_CLEARED_before_the_worktree_is_read",
          all(name not in cleared({"GIT_DIR": "d", "GIT_WORK_TREE": "w", "GIT_INDEX_FILE": "i", "PATH": "/bin"})
              for name in GIT_OVERRIDES)
          and cleared({"PATH": "/bin"})["PATH"] == "/bin",
          "BUG-527/BUG-568's class: GIT_DIR/GIT_WORK_TREE/GIT_INDEX_FILE are inherited by every child, and this "
          "reading now decides a verdict - everything else is kept, so the scrub is a filter and not a wipe")
    check("the_canonical_dir_is_PREPENDED_to_the_child_PATH_and_an_empty_head_is_idempotent",
          _prepend_path("/usr/bin:/bin", "/canonical/bin") == "/canonical/bin" + os.pathsep + "/usr/bin:/bin"
          and _prepend_path("/usr/bin:/bin", "") == "/usr/bin:/bin",
          "BUG-1000/R2: a rail's bare `python3` must resolve to the pin FIRST (prepend, never append); an "
          "unresolved pin leaves PATH untouched so a wrong-pin fault stays loud in the rail instead of being "
          "silently moved - the injection is a repair of the caller's drift, never a rewrite of it")
    live = worktree_state()
    armed = worktree_state({"GIT_INDEX_FILE": os.path.join(tempfile.gettempdir(), ".no_such_index_for_a_control"),
                            "PATH": os.environ.get("PATH", "")})
    check("an_INHERITED_index_cannot_change_what_the_worktree_reads",
          not head_sha() or (armed == live),
          "MEASURED on this clone: an inherited empty GIT_INDEX_FILE made the same command answer 3973 lines "
          "against 0, which would have marked EVERY scan un-attributable - the reading is taken through THIS "
          "repository or not at all (the live leg is vacuous only where git cannot answer, which head_sha() names)")
    probe = scan_payload("probe", ["echo A"], EXIT_CLEAN, [], 0.1, ladder="health", opening={}, head_at_end="h",
                         worktree={}, now=datetime.now(UTC), state="finished")
    subject = probe.get("interpreter") or {}
    check("the_receipt_NAMES_the_interpreter_that_produced_it",
          bool(subject.get("path")) and bool(subject.get("version")),
          "BUG-1212: the same declaring lines can read GREEN under one `python3` and FATAL under another (a rail "
          "that cannot import pytest fails closed), so a receipt naming no interpreter cannot be reproduced - the "
          "subject of the verdict was unrecorded (D-3273)")
    held, held_line = power_assertion()
    check("the_scan_HOLDS_a_power_assertion_and_its_declaration_is_read_from_the_registry",
          held is not None and "HELD" in held_line and "caffeinate" in held_line,
          "D-3313: a whole-set scan measured 730.2 s here, and a Mac that idle-sleeps mid-scan SUSPENDS it - the "
          "rails then resume against a clock, an engine and a worktree that all moved, which is a verdict with a "
          "hole in it the receipt cannot see. The assertion is started with the declared command+flags and expires "
          "with THIS pid (-w), so a killed process cannot leak it")
    release_power_assertion(held)
    missing, missing_line = power_assertion(command="no-such-instrument-declared-here", flags=["-dimsu"])
    check("an_ABSENT_assertion_command_is_DECLARED_and_LOUD_never_silent",
          missing is None and "NO power assertion" in missing_line,
          "C16: a host without the declared command still runs the ladder, but the scan SAYS it could not hold "
          "the line - a silent absence would read exactly like a held assertion")
    print("ladder controls: " + str(ok) + "/" + str(ok + fail) + " known-answer control(s) fire")
    return EXIT_FATAL if fail else EXIT_CLEAN
