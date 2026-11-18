#!/usr/bin/env python3
"""resolve_route_controls - the route graph's KNOWN-ANSWER CONTROLS, moved out of resolve_route.py (T-461/D-3561).

WHY THE SPLIT EXISTS (MEASURED 2026-11-18). `scripts/resolve_route.py` stood at 102,224 bytes against the deep-tier
whole-file review cap of 100,000 characters (`config/r5_review_gate.yaml#deep.max_source_chars`), so no reviewer
could APPROVE it in one pass and `scripts/check_review_class.py` refused the tree: an act (D-3560) had silently
changed its own file's review class from whole-file to diff. The two lawful repairs were to DECLARE the class
change under `diff_scope.whole_file_infeasible#cause: cap` or to SPLIT on a measured seam. Every prior `cause: cap`
entry in that file was eventually retired by a split, so the declaration would have been a debt with a known
outcome; this is the split, and it costs the tree nothing it was not already paying.

THE SEAM IS THE ONE THE RAIL ALREADY EXPRESSED: it JUDGES items (the graph, the ceiling, the census) and it also
PROVES its judgements fire (the controls). The proof is a separate subject with a separate lifetime - it changes
when a rule is added, which is exactly when a reviewer wants to read it alone. Separation of a generator from its
verifier is also this repository's own R5 principle made structural, one level down.

WHY THE RAIL IS IMPORTED HERE AND NOT THE OTHER WAY ROUND (T-463, measured twice in this repo). `main()` stays in
`scripts/resolve_route.py`, so no `justfile` recipe, no `config/rail_registry.yaml` entry and no mutation runner is
rewired. It imports `selftest` LAZILY inside its branch, because a module-level back-import would close the cycle -
and, when the rail runs as a script, a flat `import resolve_route` here would build a SECOND module object distinct
from `__main__`, handing these controls a copy to certify instead of the code that just ran. The rail therefore
aliases the running module under its import name before the lazy import (see `main()`), which is the same remedy
`scripts/lib/write_guard.py` carries for the same reason.

WHAT DID NOT MOVE, AND THE PROOF IT DID NOT. Every line of the control body below is a BYTE SLICE of
resolve_route.py's former `# ---- controls` section, taken by index (`temp/split_resolve_route_t461.py`), and
`--selftest` still answers the same 40 known answers afterwards. The one deletion is a proven-dead line: a
`if False` no-op whose only effect was to keep the name `check` referenced for a linter (`check` is reached by
`check_world` below, so the no-op was never load-bearing) - C19, and recorded in D-3561 rather than left as a
puzzle for the next reader.
"""
from __future__ import annotations

import dataclasses
import datetime
from collections.abc import Callable  # noqa: F401 - named only in a STRING annotation

import yaml

#: `Callable` is never CALLED: it appears only inside `"Callable[[str], list[str]]"`, an annotation that
#: `from __future__ import annotations` makes a string and never evaluates, so the import exists for the F821
#: check and for a reader - the F401 exemption above is the honest spelling of that, not a deletion.
#: The rail is imported BARE, because `scripts/` is sys.path[0] both when it runs as a script (the documented
#: `python3 scripts/resolve_route.py --selftest`) and when a probe imports it as `resolve_route` (the two callers
#: that exist). See the docstring: the rail aliases `__main__` under that name BEFORE importing this module, so
#: this import resolves to the code that just ran rather than to a second copy (T-463).
from resolve_route import (  # noqa: E402
    HISTORY_KEY,
    INSTRUMENT_MISSING,
    Item,
    World,
    apply_ceiling,
    ceiling_faults,
    check,
    drop_empty_decisions,
    item_faults,
    lane_faults,
    outcome,
    recipe_bodies,
    render,
)


# ------------------------------------------------------------------ controls
def ceiling_fixture(tasks: int = 1, bugs: int = 0, date: str = "2026-01-01",
                    history: "list[dict] | None" = None) -> dict:
    """A well-formed routing_debt block for fixtures: DATED, and ANCHORED by one row per class (BUG-1097).

    Every control below turns ONE declared fact false, so every OTHER fact has to be true or the fault it counts
    is a fault it merely happened to trip on. Here the numbers and the history agree BY CONSTRUCTION, which is
    exactly the property the guard reads in the live registry.
    """
    rows = history if history is not None else [
        {"date": date, "target": f"unrouted_open_{cls}", "frm": n, "to": n, "decision": None, "why": "fixture"}
        for cls, n in (("tasks", tasks), ("bugs", bugs))]
    return {"measured": date, "unrouted_open_tasks": tasks, "unrouted_open_bugs": bugs, HISTORY_KEY: rows}


def synthetic(**over) -> World:
    """A small well-formed graph, so every control below turns ONE declared fact false and proves the fault fires."""
    cfg = {"schema_version": "1", "authority": "fixture", "kinds": {"script": "x", "recipe": "y"},
           "capabilities": [{"id": "cap_a", "kind": "script", "entrypoint": "python3 scripts/check_a.py",
                             "check": "python3 scripts/check_a.py --selftest", "receipt": "temp/receipt.json",
                             "cost_tier": "T0", "owns": ["scripts/check_a.py"]}],
           "lanes": [{"recipe": "lane_a", "cmd": "scripts/check_a.py --selftest", "produces": "reading",
                      "why": "fixture"}],
           "dispositions": {"tasks": {"pipeline": "r_no_route"}, "bugs": {"default": "r_bug"}},
           "reasons": {"r_no_route": "fixture", "r_bug": "fixture"},
           "routing_debt": ceiling_fixture(tasks=1, bugs=0)}
    cfg.update(over.pop("cfg", {}))
    w = World(cfg=cfg, recipes={"lane_a": "    python3 scripts/check_a.py --selftest"}, governed=("health",),
              exists=lambda p: p in {"scripts/check_a.py", "temp", "temp/receipt.json"},
              executable=lambda p: p == "scripts/check_a.py", resolve=lambda t: [],
              tiers={"T0", "T1", "T2"},
              items=[Item("T-X", "task", "pipeline", "no artifact here")], edges=(0, 0),
              decisions=lambda: {"D-0001"})
    return dataclasses.replace(w, **over) if over else w


def selftest() -> int:
    """Known-answer controls: a registry that never reports a fault is not a registry (BUG-492)."""
    ok = fail = 0

    def control(name: str, faults: "list[str] | int", want: int, why: str) -> None:
        """One known answer: a COUNT (already filtered by the caller) or the fault list itself."""
        nonlocal ok, fail
        n = faults if isinstance(faults, int) else len(faults)
        if n == want:
            ok += 1
            print(f"  ok   selftest/{name}: {why}")
        else:
            fail += 1
            print(f"  FAIL selftest/{name}: {why} (got {n} fault(s), want {want})")
            if isinstance(faults, list):
                for x in faults:
                    print(f"         -> {x}")

    f, _c = check_world(synthetic())
    control("clean_graph", f, 0, "a well-formed graph over a resolvable recipe is silent")

    w = synthetic()
    w.cfg["capabilities"][0].pop("check")
    f, _ = check_world(w)
    control("capability_without_check", f, 1, "a capability with no CHECK is refused (T-156's gate)")

    w = synthetic()
    w.cfg["capabilities"][0]["entrypoint"] = "python3 scripts/absent.py"
    f, _ = check_world(w)
    control("entrypoint_absent", f, 1, "a declared route whose ENTRYPOINT is absent is refused")

    w = synthetic()
    w.cfg["capabilities"][0]["entrypoint"] = "just no_such_recipe"
    f, _ = check_world(w)
    control("recipe_absent", f, 1, "a `just <recipe>` route whose recipe is gone is refused")

    # A PARAMETRISED RECIPE IS STILL A RECIPE (BUG-880, MEASURED 2026-10-17): the header pattern required the
    # colon IMMEDIATELY after the name, so `admit-apply *ARGS:` - a real, runnable recipe - was invisible, and a
    # lane pointing at it read "the ladder file declares no such recipe". A route that exists read as absent: the
    # exact defect class (D-3034) the lane check exists to catch, turned against a working declaration.
    bodies = recipe_bodies("admit-apply *ARGS:\n    python3 x.py\n\nplain:\n    y\n")
    control("parametrised_recipe_header",
            [] if bodies.get("admit-apply", "").strip() == "python3 x.py" and bodies.get("plain") == "    y"
            else ["a parametrised header is unreadable"], 0,
            "a recipe with a parameter is parsed, so a lane may point at one")

    w = synthetic()
    w.cfg["capabilities"][0]["entrypoint"] = "scripts/check_a.py --selftest"
    w = dataclasses.replace(w, executable=lambda p: False)
    f, _ = check_world(w)
    control("bare_path_not_executable", f, 2, "the BARE form is refused at BOTH sites (a capability and a lane) - "
            "this is the command the owner typed and got permission denied (BUG-842/T-146)")

    w = synthetic()
    w.cfg["capabilities"][0]["entrypoint"] = "python3 scripts/check_a.py --selftest"
    w.cfg["lanes"][0]["cmd"] = "python3 scripts/check_a.py --selftest"
    w = dataclasses.replace(w, executable=lambda p: False)
    f, _ = check_world(w)
    control("interpreter_form_needs_no_exec_bit", f, 0, "the OTHER direction: 562 tracked .py files carry a "
            "shebang and are not executable, so the declared 'python3 X' form must NOT require the bit")

    lane = {"recipe": "lane_a", "cmd": "scripts/check_a.py --selftest", "produces": "reading", "why": "fixture"}
    w = dataclasses.replace(synthetic(), recipes={
        "lane_a": "    python3 scripts/check_a.py --selftest",
        "health": "    echo ok   # scripts/check_a.py --selftest is run by a lane, never by this recipe"})
    control("a_MENTION_in_a_COMMENT_is_not_a_RUN", lane_faults(lane, w), 0,
            "MEASURED 2026-10-25/BUG-1014: a comment that merely NAMED a lane's command made this rail report that "
            "the lane was a ladder rail - the mention acted as a declaration (BUG-838 limb 3, one register over), "
            "and a FALSE RED is worse than an UNKNOWN (D-3150)")

    w = dataclasses.replace(synthetic(), recipes={
        "lane_a": "    python3 scripts/check_a.py --selftest",
        "health": "    scripts/check_a.py --selftest"})
    control("a_REAL_line_in_a_governed_recipe_IS_a_RUN", lane_faults(lane, w), 1,
            "the other direction, unchanged: stripping comments must NOT hide a genuine ladder rail - a lane whose "
            "command really runs in a governed recipe still has to move to rail_registry#guards (T-164)")

    w = synthetic()
    w.cfg["capabilities"][0]["cost_tier"] = "T9"
    f, _ = check_world(w)
    control("tier_outside_economy", f, 1, "a cost tier the economy does not declare is refused (composed vocabulary)")

    w = synthetic()
    w.cfg["capabilities"][0]["kind"] = "wizard"
    f, _ = check_world(w)
    control("kind_not_declared", f, 1, "a kind outside the declared vocabulary is refused")

    w = synthetic()
    w.cfg["capabilities"][0]["owns"] = "scripts/check_a.py"
    f, _ = check_world(w)
    control("owns_is_not_a_list", f, 1, "a bare string for owns is ONE fault, not a fault per letter")

    w = synthetic()
    w.cfg["capabilities"][0]["owns"] = ["scripts/absent_dir/"]
    f, _ = check_world(w)
    control("owned_path_absent", f, 1, "owning a path that does not exist is an assertion (D-405/BUG-488)")

    w = synthetic()
    w.cfg["lanes"][0]["cmd"] = "scripts/check_a.py --census"
    f, _ = check_world(w)
    control("lane_cmd_left_the_recipe", f, 1, "a lane whose command the recipe no longer carries is refused")

    w = synthetic(recipes={"lane_a": "    python3 scripts/check_a.py --selftest", "health": "    python3 "
                                                                                            "scripts/check_a.py "
                                                                                            "--selftest || exit 1"})
    f, _ = check_world(w)
    control("lane_cmd_is_a_ladder_rail", len([x for x in f if "ALSO run" in x]), 1,
          "a lane command that a GOVERNED recipe also runs belongs in rail_registry#guards (T-164)")

    w = synthetic()
    w.cfg["dispositions"]["tasks"] = {}
    f, _ = check_world(w)
    control("mover_not_dispositioned", len([x for x in f if "mover" in x.lower()]), 1,
          "an open item whose MOVER has no declared disposition is refused")

    w = synthetic()
    w.cfg["unrouted"] = {"T-CLOSED": "r_no_route"}
    f, _ = check_world(w)
    control("stale_unrouted_declaration", len([x for x in f if "STALE" in x]), 1,
          "an unrouted declaration for an item that is not open is refused")

    # D-3212: the OTHER end of the same declaration. (v) above asks whether the item is still OPEN; this asks
    # whether it is still UNROUTED. An escape on a routed item excuses nothing, and the day the bug reader was
    # widened TEN of the fifteen live declarations went inert while the rail stayed silent.
    w = synthetic(items=[Item("T-X", "task", "pipeline", "scripts/check_a.py")])
    w.cfg["unrouted"] = {"T-X": "r_no_route"}
    f, _ = check_world(w)
    control("inert_unrouted_declaration", len([x for x in f if "INERT" in x]), 1,
          "an unrouted declaration on an item the graph DOES route is refused - it excuses nothing and hides the "
          "fact that the cure arrived (D-3034/D-3212)")

    w = synthetic(items=[Item("T-X", "task", "pipeline", "x"), Item("T-Y", "task", "pipeline", "y")])
    f, _ = check_world(w)
    control("debt_grew", len([x for x in f if "DEBT GREW" in x]), 1,
          "routing debt above the declared shrink-only ceiling is refused (D-3023 shape)")

    # BUG-855: the assertion is on the IDS, never on the fault's existence - a fault that names nothing passed the
    # control above, which is why nothing caught this. A world of two unrouted BUGS against a ceiling of one.
    wb = synthetic(items=[Item("B-1", "bug", "", "x"), Item("B-2", "bug", "", "y")],
                   cfg={"routing_debt": ceiling_fixture(tasks=1, bugs=1)})
    fb, _ = check_world(wb)
    control("debt_grew_names_the_bugs_it_is_about",
          len([x for x in fb if "DEBT GREW" in x and "B-1" in x and "B-2" in x]), 1,
          "the routing-debt fault PRINTS the ids it is about, never an empty list (BUG-855)")

    w = synthetic()
    _f, c = check_world(w)
    r1, r2 = render(c, w), render(c, w)
    control("report_is_byte_stable", [] if r1 == r2 else ["digest differs"], 0,
          "the report is byte-stable: two renders of one world agree")

    w = synthetic()
    w.cfg["reasons"] = {}
    f, _ = check_world(w)
    control("reason_not_declared", len([x for x in f if "not declared" in x]), 2,
          "a disposition or an unrouted override naming an undeclared reason is refused")

    # ── BUG-1097: the ceiling itself is a value a reader can be wrong about, in the OTHER direction ──────────
    # The red loop this file's own fault (viii) exists for: the declared number and the record that explains it
    # disagree, i.e. the ceiling MOVED by an edit. MEASURED 2026-10-28 before the guard: 172 -> 173 by a bare
    # edit, rail rc 0. The control drives the same shape on a fixture.
    moved = ceiling_fixture(tasks=1, bugs=1)
    moved["unrouted_open_bugs"] = 2
    control("ceiling_moved_by_an_edit", len([x for x in ceiling_faults(moved, lambda: {"D-0001"})
                                             if "UNANCHORED" in x]), 1,
            "a ceiling that is not the number its own record ENDS at is refused - the raise limb (BUG-1097)")

    unsigned = ceiling_fixture(tasks=1, bugs=1)
    unsigned[HISTORY_KEY] = unsigned[HISTORY_KEY][:1] + [
        {"date": "2026-01-02", "target": "unrouted_open_bugs", "frm": 1, "to": 2, "decision": None,
         "why": "raised for no stated reason"}]
    unsigned["unrouted_open_bugs"] = 2
    control("raise_with_no_decision", len([x for x in ceiling_faults(unsigned, lambda: {"D-0001"})
                                           if "UNSIGNED RAISE" in x]), 1,
            "a RAISE that cites no decision is refused - a raise is a decision, not an edit (D-2644)")

    absent = ceiling_fixture(tasks=1, bugs=1)
    absent[HISTORY_KEY] = absent[HISTORY_KEY][:1] + [
        {"date": "2026-01-02", "target": "unrouted_open_bugs", "frm": 1, "to": 2, "decision": "D-9999",
         "why": "cited a record that does not exist"}]
    absent["unrouted_open_bugs"] = 2
    control("raise_citing_an_absent_decision", len([x for x in ceiling_faults(absent, lambda: {"D-0001"})
                                                    if "UNSIGNED RAISE" in x]), 1,
            "a raise citing an id that is not in config/decisions.yaml is refused (D-2660)")

    signed = ceiling_fixture(tasks=1, bugs=1)
    signed[HISTORY_KEY] = signed[HISTORY_KEY][:1] + [
        {"date": "2026-01-01", "target": "unrouted_open_bugs", "frm": 1, "to": 2, "decision": "D-0001",
         "why": "the OTHER direction: a cited, chained raise, dated the day of the measurement it rests on"}]
    signed["unrouted_open_bugs"] = 2
    control("signed_raise_is_accepted", ceiling_faults(signed, lambda: {"D-0001"}), 0,
            "a raise that cites a decision WHICH EXISTS and chains onto the record is silent - the guard refuses "
            "the act it cannot justify, never the act it can (note the row must ALSO be dated no later than "
            "`measured`: a raise recorded after the reading is the stale shape)")

    stale = ceiling_fixture(tasks=1, bugs=0)
    stale["measured"] = "2025-12-31"
    control("measurement_predating_the_act", len([x for x in ceiling_faults(stale, lambda: set())
                                                 if "STALE MEASUREMENT" in x]), 2,
            "`measured` is READ, once per class: a reading older than the last recorded act is refused, which is "
            "the consumer D-3034 required and nothing had (BUG-1097)")

    unquoted = ceiling_fixture()
    unquoted["measured"] = datetime.date(2026, 1, 1)     # the SAME declaration, spelled without quotes
    control("measurement_as_a_yaml_date", [x for x in ceiling_faults(unquoted, lambda: set())
                                           if "STALE MEASUREMENT" in x], 0,
            "`measured: 2026-10-28` unquoted arrives as a datetime.date and is ACCEPTED - one reader for one fact, "
            "so a valid registry can never be refused for its quoting")

    undated = ceiling_fixture()
    undated["measured"] = "fixture"
    control("measurement_is_not_a_date", len([x for x in ceiling_faults(undated, lambda: set())
                                             if "STALE MEASUREMENT" in x]), 1,
            "a `measured` that is not an ISO date is refused - a reading nobody can date cannot be re-taken")

    # THE WRITE ACT, proved as a transform before any byte is committed: the fixture carries ONE history row (bugs
    # 3 -> 3) and the act must re-record the number, APPEND the row that chains onto it, re-date `measured` and
    # leave the OTHER class untouched - a scope guard, because an act that rewrites a neighbouring number is the
    # defect it was meant to prevent.
    fixture = ("x: 1\n"
               "routing_debt:\n"
               "  measured: '2026-01-01'\n"
               "  unrouted_open_tasks: 2\n"
               "  unrouted_open_bugs: 3\n"
               f"  {HISTORY_KEY}:\n"
               "    - {date: '2026-01-01', target: unrouted_open_bugs, frm: 3, to: 3, decision: null, why: 'o'}\n"
               "tail: 9\n")
    try:
        after = yaml.safe_load(apply_ceiling(fixture, "bugs", 5, decision="D-0001", why="fixture raise",
                                             date="2026-02-02")) or {}
        block = after.get("routing_debt") or {}
        rows = block.get(HISTORY_KEY) or []
        bad = [why for why, ok in (
            ("bugs not re-recorded", block.get("unrouted_open_bugs") == 5),
            ("the appended row does not END at the new value",
             bool(rows) and rows[-1].get("to") == 5 and rows[-1].get("frm") == 3),
            ("the row does not carry its decision", bool(rows) and rows[-1].get("decision") == "D-0001"),
            ("measured was not re-dated", block.get("measured") == "2026-02-02"),
            ("the OTHER class was touched", block.get("unrouted_open_tasks") == 2),
            ("the row was appended outside its block", after.get("tail") == 9),
        ) if not ok]
    except SystemExit as exc:                                   # fail closed is a PASS for the control only if named
        bad = [f"the act refused a well-formed fixture: {exc}"]
    control("rebaseline_writes_the_number_and_the_row", bad, 0,
            "the one act that moves a ceiling re-records the number, APPENDS the chained row that justifies it and "
            "re-dates `measured` - and touches nothing else (C6/D-401)")

    #: THE FIELD THE ACT MAY NOT FILL (MEASURED 2026-11-10). Both directions, because a control that only proves the
    #: field is OMITTED would also pass if the act dropped it from a RAISE - which is the one case the id is REQUIRED.
    lowered = yaml.safe_load(apply_ceiling(fixture, "bugs", 2, decision=None, why="fixture lower",
                                           date="2026-02-03")) or {}
    low_rows = ((lowered.get("routing_debt") or {}).get(HISTORY_KEY) or [])
    raised = yaml.safe_load(apply_ceiling(fixture, "bugs", 5, decision="D-0001", why="fixture raise",
                                          date="2026-02-03")) or {}
    hi_rows = ((raised.get("routing_debt") or {}).get(HISTORY_KEY) or [])
    bad = [why for why, ok2 in (
        ("a LOWERING recorded a decision field", bool(low_rows) and "decision" not in low_rows[-1]),
        ("a LOWERING lost its reason", bool(low_rows) and low_rows[-1].get("why") == "fixture lower"),
        ("a LOWERING still ENDS at the new value", bool(low_rows) and low_rows[-1].get("to") == 2),
        ("a RAISE lost the decision it cites", bool(hi_rows) and hi_rows[-1].get("decision") == "D-0001"),
    ) if not ok2]
    control("a_lowering_records_no_decision_field_it_cannot_fill", bad, 0,
            "a shrink writes NO `decision` (absence already means no decision, and a literal null is a citation "
            "value no rail can validate) while a raise still carries its id - the field is written only when it can "
            "hold one")

    #: THE WAY BACK, proved in all three directions a repair can fail: it removes ONLY the empty field, it leaves a
    #: row that carries an ID untouched (a repair that stripped a real citation would be the defect it repairs), and
    #: a second run is a NO-OP so the act cannot churn a receipted file.
    legacy = ("x: 1\n"
              "routing_debt:\n"
              "  measured: '2026-01-01'\n"
              "  unrouted_open_bugs: 3\n"
              f"  {HISTORY_KEY}:\n"
              "    - {date: '2026-01-01', target: unrouted_open_bugs, frm: 3, to: 3, decision: null, why: 'o'}\n"
              "    - {date: '2026-01-02', target: unrouted_open_bugs, frm: 3, to: 5, decision: D-0001, why: 'r'}\n"
              "tail: 9\n")
    repaired, count, probs = drop_empty_decisions(legacy)
    rows_after = ((yaml.safe_load(repaired) or {}).get("routing_debt") or {}).get(HISTORY_KEY) or []
    again, count2, _ = drop_empty_decisions(repaired)
    bad = [why for why, ok2 in (
        ("the empty field was NOT removed", count == 1 and "decision: null" not in repaired),
        ("the repair reported a problem on a well-formed file", probs == []),
        ("a row carrying an ID was touched", len(rows_after) == 2 and rows_after[1].get("decision") == "D-0001"),
        ("the repaired row lost a field", rows_after[0].get("to") == 3 and rows_after[0].get("why") == "o"),
        ("a byte outside the block moved", (yaml.safe_load(repaired) or {}).get("tail") == 9),
        ("a second repair was not a no-op", count2 == 0 and again == repaired),
    ) if not ok2]
    control("the_way_back_removes_only_the_field_it_wrote", bad, 0,
            "`--drop-empty-decisions` removes an empty `decision` from a history row, leaves a cited row alone, "
            "moves no byte outside its block, and is idempotent")

    # --- BUG-1098: a BARE basename is a legitimate citation and must RESOLVE, never be dropped ---
    def classify(text: str, resolve: "Callable[[str], list[str]]", owned=()) -> "tuple[str, dict]":
        w = synthetic()
        w.cfg["capabilities"][0]["owns"] = list(owned)
        w = dataclasses.replace(w, items=[Item("B-X", "bug", "", text)],
                                exists=lambda p: p in {"pipeline/feedback.py", "scripts/check_a.py"},
                                resolve=resolve)
        cat, _hits, facts = outcome(w.items[0], list(w.cfg["capabilities"] or []), w)
        return cat, facts

    def cat_control(name: str, cat: str, facts: dict, want: str, want_bare: "list[str]", why: str) -> None:
        nonlocal ok, fail
        if cat == want and sorted(facts.get("bare", [])) == sorted(want_bare):
            ok += 1
            print(f"  ok   selftest/{name}: {why}")
        else:
            fail += 1
            print(f"  FAIL selftest/{name}: {why} (got {cat!r} + bare {sorted(facts.get('bare', []))!r}, "
                  f"want {want!r} + bare {want_bare!r})")

    cat, facts = classify("cites feedback.py", lambda t: {"feedback.py": ["pipeline/feedback.py"]}.get(t, []),
                          owned=["pipeline/"])
    cat_control("bare_basename_routes_to_a_dir_owner", cat, facts, "routed", [],
                "a bare `feedback.py` that resolves to a file a `pipeline/` owner holds is ROUTED, not dropped")
    cat, facts = classify("cites feedback.py", lambda t: {"feedback.py": ["pipeline/feedback.py"]}.get(t, []))
    cat_control("bare_basename_resolving_to_an_unowned_file", cat, facts, "unowned_artifact", [],
                "a bare basename resolving to an EXISTING file NO capability owns is unowned_artifact - a real "
                "engineering item, never 'names no artifact'")
    cat, facts = classify("cites config.json", lambda t: {"config.json": ["a/x.json", "b/x.json"]}.get(t, []))
    cat_control("bare_basename_ambiguous_is_named", cat, facts, "no_artifact_named", ["config.json"],
                "a bare basename resolving to MANY files is NAMED in the `bare` fact, never guessed (D-3034)")

    # --- D-3560: a row whose only missing thing is the instrument IT OWES is not route debt ---
    #: Every control below drives the SAME row and turns ONE declared fact false, because the exemption is a
    #: NARROW reading and a rule never seen failing is a comment (BUG-492). The four facts are: the reason, the
    #: named target's existence, who owns it, and whether the gate names anything at all.
    def owed_control(name: str, *, gate: str, reason: str, exists: set[str] | None = None,
                     owned: tuple[str, ...] = (), want: str, want_debt: bool, why: str) -> None:
        nonlocal ok, fail
        w = synthetic()
        w.cfg["capabilities"][0]["owns"] = list(owned)
        w = dataclasses.replace(w, items=[Item("T-Y", "task", "pipeline", f"no artifact here {gate}", gate, reason)],
                                exists=lambda p, _e=exists or set(): p in _e)
        rows = [(i, *outcome(i, list(w.cfg["capabilities"] or []), w)[:2]) for i in w.items]
        cat = rows[0][1]
        _faults, _rows, debt = item_faults(w)
        got_debt = bool(debt["tasks"])
        if cat == want and got_debt == want_debt:
            ok += 1
            print(f"  ok   selftest/{name}: {why}")
        else:
            fail += 1
            print(f"  FAIL selftest/{name}: {why} (got {cat!r} debt={got_debt}, want {want!r} debt={want_debt})")

    owed_control("owed_instrument_is_not_debt",
                 gate="python3 scripts/check_new_thing.py", reason=INSTRUMENT_MISSING,
                 want="owed_instrument", want_debt=False,
                 why="a row whose gate names a script the tree does not hold, with `instrument_missing` declared, "
                     "is OWED - the decidability ceiling already charges it and this one must not")
    owed_control("a_reason_with_no_subject_is_not_owed",
                 gate="rebuild the thing by hand", reason=INSTRUMENT_MISSING,
                 want="no_artifact_named", want_debt=True,
                 why="`instrument_missing` with NO command named is a FAULT in the decidability rail "
                     "(fault.reason_without_subject), so it buys no exemption here either")
    owed_control("the_other_reasons_are_not_owed",
                 gate="python3 scripts/check_new_thing.py", reason="word_owed",
                 want="absent_path", want_debt=True,
                 why="`word_owed` is a human signature, not an instrument: the same absent gate is real debt")
    owed_control("an_owed_instrument_that_EXISTS_lapses",
                 gate="python3 scripts/check_new_thing.py", reason=INSTRUMENT_MISSING,
                 exists={"scripts/check_new_thing.py"}, owned=("scripts/",),
                 want="routed", want_debt=False,
                 why="the day the named instrument exists the exemption is GONE, and if a capability owns it the row "
                     "routes instead - the expiry in the flattering direction")
    owed_control("an_owed_instrument_that_exists_UNOWNED_is_debt",
                 gate="python3 scripts/check_new_thing.py", reason=INSTRUMENT_MISSING,
                 exists={"scripts/check_new_thing.py"},
                 want="unowned_artifact", want_debt=True,
                 why="the day the named instrument exists and nobody owns it, the row is REAL debt - the expiry in "
                     "the direction that costs, which is the one a mute would have hidden")

    print(f"resolve-route controls: {ok}/{ok + fail} known-answer control(s) fire")
    return 1 if fail else 0


def check_world(w: World) -> tuple[list[str], dict]:
    """A thin alias so the controls read as judgements about a WORLD (and so `check` stays PURE)."""
    return check(w)

