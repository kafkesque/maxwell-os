"""Known-answer controls for every route and every gate: each control is a fixture whose answer is DECLARED,
so a gate that has never been seen to fire is a comment (BUG-492).

WHY TOGETHER. A control's value is that it answers in BOTH directions - it fires on the defect and stays quiet
on the honest shape - and the pairs only mean something side by side: "a span in another record is refused"
next to "the same span in the named record is accepted". One home also keeps them honest about the route they
exercise: they call the SAME plan functions the routes call, never a re-implementation (D-2646). Pure: builds
fixtures in memory, prints nothing, writes nothing.
"""

from __future__ import annotations

import yaml

from . import WRITES_ALLOWED
from .constants import DECISIONS_YAML, STATES, WRITER
from .graph import (
    acknowledgement_prune_plan,
    set_state_plan,
    state_target_problems,
    successor_field,
)
from .narrative import membership_grammar, narrative_leg
from .registry import bug_licence_names_target, licence_names
from .route_mint import (
    _file_list,
    amendment_ref_problems,
    arrival_problems,
    lineage_problems,
    mint_validate,
    next_free_decision_id,
)
from .route_pins import pin_plan
from .route_prose import (
    _restore_route,
    amend_admit,
    amend_plan,
    rename_proved,
    rendering_drift,
    rendering_plan,
)
from .route_spelling import splice_problems
from .vocabulary import normalized_id as _norm
from .vocabulary import policy_states, spelling_problems


def amend_controls() -> list[tuple[str, bool]]:
    """Known-answer controls for the amendment route, in BOTH directions (BUG-492: a control nothing runs...).

    The first control is not invented: it is the measured 2026-11-02 defect replayed - a possessive typed without
    its apostrophe, inside one record's `decision:` cell - and every other control is a way this same route could
    be something other than a repair: two identical spans, a span in another record, a span over `id:`, a span
    over `state:`, a span that moves nothing, a span too large to be a repair, and a route with no declared home.
    """
    rule = {"route": WRITER, "occurrences": 1, "max_bytes": 4000}
    fixture = ("decisions:" + chr(10) + "- id: D-9001" + chr(10) + "  state: ACTIVE" + chr(10) + "  category: FIXTURE" + chr(10)
               + "  decision: 'the receipts D-9001s own engine carries'" + chr(10)
               + "- id: D-9002" + chr(10) + "  state: ACTIVE" + chr(10) + "  category: FIXTURE" + chr(10)
               + "  decision: 'unrelated prose'" + chr(10))
    fixed, fixed_problems = amend_plan(fixture, "D-9001", "D-9001s own", "D-9001''s own", rule)
    twin = fixture.replace("'unrelated prose'", "'the receipts D-9001s own engine carries'")
    twice, twice_problems = amend_plan(twin, "D-9001", "D-9001s own", "D-9001''s own", rule)
    elsewhere, elsewhere_problems = amend_plan(fixture, "D-9001", "unrelated prose", "related prose", rule)
    idline, idline_problems = amend_plan(fixture, "D-9002", "- id: D-9002", "- id: D-9003", rule)
    cell, cell_problems = amend_plan(fixture, "D-9001", "state: ACTIVE", "state: RESOLVED", rule)
    same, same_problems = amend_plan(fixture, "D-9001", "D-9001s own", "D-9001s own", rule)
    wide, wide_problems = amend_plan(fixture, "D-9001", "D-9001s own", "D-9001''s own",
                                     {"route": WRITER, "occurrences": 1, "max_bytes": 4})
    homeless, homeless_problems = amend_plan(fixture, "D-9001", "D-9001s own", "D-9001''s own", {})
    #: BUG-1571: the bug-grain licence. Two directions, because a widened subject set is exactly where a gate
    #: turns into a rubber stamp - so the missing-target case must be REFUSED as firmly as the named one is allowed.
    check_named = bug_licence_names_target("## BUG-9001 (MED, FIXED) - prose that names D-9001 in its body",
                                           "D-9001")
    check_absent = not bug_licence_names_target("## BUG-9002 (MED, FIXED) - prose about something else", "D-9001")
    check_empty = not bug_licence_names_target("", "D-9001")
    rows_bug_licence = [("a BUG record that names the record it moves IS an order (BUG-1571)", check_named),
                        ("a BUG record that names nothing is refused at the bug grain too", check_absent),
                        ("an empty bug record cannot licence anything", check_empty)]

    fixed_data = yaml.safe_load(fixed) or {}
    untouched = [r for r in (fixed_data.get("decisions") or []) if isinstance(r, dict) and r.get("id") == "D-9002"]
    before_data = yaml.safe_load(fixture) or {}
    neighbour = [r for r in (before_data.get("decisions") or []) if isinstance(r, dict) and r.get("id") == "D-9002"]
    #: ADMISSION controls (BUG-1188 limb e). These do NOT reuse the hand-written fixture above: they need a pre-image
    #: that is BY CONSTRUCTION equal to its own declared rendering, because the admission proof refuses anything
    #: else - so the fixture is built and then rendered by the same reader the route uses (D-2646: never a
    #: re-implementation of the thing under test).
    from lib.write_guard import (
        canonical_text,  # noqa: PLC0415 - same reason as route_prose: plans stay guard-free
    )

    prose = ("the receipt names its subject and never a count, " * 4) + "and the marker D-9001SENTINEL sits here"
    canonical_doc = {"decisions": [
        {"id": "D-9001", "state": "ACTIVE", "category": "FIXTURE", "decision": prose},
        {"id": "D-9002", "state": "ACTIVE", "category": "FIXTURE", "decision": "unrelated prose"}]}
    canonical = canonical_text(canonical_doc)
    longer = ("D-9001SENTINEL " + ("carries a much longer phrase that must cross the declared wrap width, " * 3)).strip()
    spliced, spliced_problems = amend_plan(canonical, "D-9001", "D-9001SENTINEL", longer, rule)
    admitted, admit_problems, admit_notes = amend_admit(canonical, spliced, "D-9001")
    drifted = canonical.replace("  decision: ", "  decision:  ", 1)
    refused, drifted_problems, _drifted_notes = amend_admit(
        drifted, drifted.replace("D-9001SENTINEL", "D-9001MARKERED"), "D-9001")
    plain, plain_problems = amend_plan(canonical, "D-9001", "D-9001SENTINEL", "D-9001MARKERED", rule)
    quiet, quiet_problems, quiet_notes = amend_admit(canonical, plain, "D-9001")
    return list(rows_bug_licence) + [
        ("the 2026-11-02 shape: a possessive typed without its apostrophe is REPAIRED inside the named record",
         not fixed_problems and fixed != fixture and "D-9001''s own" in fixed
         and "D-9001's own" in str((yaml.safe_load(fixed) or {}).get("decisions", [{}])[0].get("decision"))),
        ("the record the span did NOT name is byte-identical afterwards (the diff is the proof)",
         untouched == neighbour and len(fixed_data.get("decisions") or []) == len(before_data.get("decisions") or [])),
        ("a span that occurs TWICE is refused rather than spliced blind (C16)",
         bool(twice_problems) and twice == twin),
        ("a span that lies in ANOTHER record is refused - this route amends ONE record (C16)",
         bool(elsewhere_problems) and elsewhere == fixture),
        ("a span that covers the `id:` line is refused - an id is MINTED, never amended (D-2660/C21)",
         bool(idline_problems) and idline == fixture),
        ("a span that moves `state:` is refused - that cell belongs to --set-state (one act, one route)",
         bool(cell_problems) and cell == fixture),
        ("an amendment that moves nothing is refused as a stale declaration (D-405)",
         bool(same_problems) and same == fixture),
        ("a span wider than #amendment.max_bytes is refused - this route repairs, it never re-publishes (C12)",
         bool(wide_problems) and wide == fixture),
        ("a span refused for SIZE names its remedy - the bound is on the SPAN, never on the record (BUG-1572)",
         bool(wide_problems) and "narrower span" in str(wide_problems[0])),
        ("a route with NO declared home refuses rather than editing (C12/C27: a rule with no home is a favour)",
         bool(homeless_problems) and homeless == fixture),
        ("ADMITTED: a spliced text that is NOT its own rendering is written as the EMITTER renders it, not as it was "
         "authored (BUG-1188 limb e)",
         not spliced_problems
         and spliced != canonical_text(yaml.safe_load(spliced))     # the PREMISE, measured - or this control lapses
         and not admit_problems and admitted != spliced
         and admitted == canonical_text(yaml.safe_load(admitted))),
        ("the re-flow keeps the CONTENT it was authored with and leaves the record it did not name byte-identical",
         (yaml.safe_load(admitted) or {}).get("decisions", [{}, {}])[0].get("decision") == prose.replace(
             "D-9001SENTINEL", longer)
         and admitted.split("- id: D-9002")[-1] == spliced.split("- id: D-9002")[-1]),
        ("a PRE-IMAGE already unequal to its own rendering is refused, and the refusal names the route that owns it "
         "(D-2642: a drift this act did not make is not this act's to repair)",
         bool(drifted_problems) and refused == drifted and _restore_route() in " ".join(drifted_problems)),
        ("a span that is ALREADY the declared rendering is written unchanged and SAID SO - no silent re-flow",
         not plain_problems and not quiet_problems and quiet == plain
         and bool(quiet_notes) and "nothing was re-flowed" in quiet_notes[0]),
        #: D-3326 - CLAUSE 7's mirror. `--amend` is the only route that can REWRITE a published `research_refs:`,
        #: and the four controls below are the DELTA rule seen from both sides: an amendment may not INTRODUCE a
        #: citation this repository cannot resolve, and must not be blocked from REMOVING one that it inherited.
        #: The broken ref is a well-formed digest that was never stored, so the control cannot drift with the store.
        ("an amendment that INTRODUCES a citation naming no stored bytes is refused (D-3326)",
         bool(amendment_ref_problems({}, {"research_refs": ["ref:0123456789abcdef"]}))),
        ("the same amendment is NOT refused where the record already carried that broken ref - the DELTA rule, which "
         "is what made repairing D-3324 possible instead of a dead end (D-3326/D-3273 cl.3)",
         not amendment_ref_problems({"research_refs": ["ref:0123456789abcdef"]},
                                    {"research_refs": ["ref:0123456789abcdef"]})),
        ("an amendment that REMOVES a broken citation is not refused - a repair is a repair (D-3326)",
         not amendment_ref_problems({"research_refs": ["ref:0123456789abcdef"]}, {})),
        ("an amendment that introduces a URL where a ref belongs is refused - a citation is a ref, never a link",
         bool(amendment_ref_problems({}, {"research_refs": ["https://example.org/a-paper"]}))),
    ]


def mint_controls() -> list[tuple[str, bool]]:
    """Known-answer controls for the D-2660 MINT gate (BUG-492: a detector nobody has seen fail is not a detector)."""
    live = (yaml.safe_load(DECISIONS_YAML.read_text(encoding="utf-8")) or {}).get("decisions") or []
    good = {
        "id": next_free_decision_id(live),
        "state": "OPEN",
        "category": "GOVERNANCE / RULES",
        "title": "control record - never written",
        "decision": "a control payload naming BUG-549 and scripts/recompute_decision_summary.py",
        "bugs": ["BUG-549"],
        "files": ["scripts/recompute_decision_summary.py"],
    }

    def rec(**kw) -> dict:
        """One mutated copy of the control record: a control must be able to fire on ONE field change."""
        base = dict(good)
        base.update(kw)
        return base

    def fires(record: dict) -> bool:
        """True when the gate REFUSES the record (the only evidence a gate exists)."""
        return bool(mint_validate(dict(record), live))

    last = live[-1] if live else {"id": "D-0"}
    # BUG-587: the ABSORBED shape - the minted record lands as ONE MORE ENTRY of the previous record's files: list.
    absorbed_after = live[:-1] + [dict(live[-1], files=list(_file_list(live[-1])) + [dict(good)])] if live else [dict(good)]
    skipped = "D-" + str(int(next_free_decision_id(live).split("-")[1]) + 1)
    return [
        ("the control record itself PASSES - a gate that refuses everything proves nothing", not fires(good)),
        ("an id that SKIPS the next free one fires", fires(rec(id=skipped))),
        ("an id already minted fires", fires(rec(id=str(last.get("id"))))),
        ("a bug that is NOT in the register fires", fires(rec(bugs=["BUG-9999"], decision="naming BUG-9999"))),
        ("no `bugs:` list fires", fires(rec(bugs=[]))),
        ("a payload naming NONE of its own bugs fires (the BUG-550 tell)",
         fires(rec(bugs=["BUG-549"], decision="a record about nothing in particular"))),
        ("a cited FILE that does not exist fires", fires(rec(files=["scripts/does_not_exist_9f3.py"]))),
        ("a `research_refs:` entry that names NO stored ref fires (D-3324)",
         fires(rec(research_refs=["ref:0123456789abcdef"]))),
        ("a URL typed into `research_refs:` fires - a citation is a ref, never a link",
         fires(rec(research_refs=["https://example.org/a-paper"]))),
        ("a malformed ref id fires", fires(rec(research_refs=["ref:zz"]))),
        ("NO `research_refs:` field is not a defect - the clause is forward-only (a legacy record is untouched)",
         not fires(rec())),
        ("a comma-joined `files` BLOB fires", fires(rec(files="scripts/a.py, scripts/b.py"))),
        #: D-3329/BUG-1269 - a cited path under an IGNORED prefix exists on the machine and nowhere in the
        #: repository. The control uses the declared prefix so it cannot drift from the policy it enforces.
        ("a `files:` path the repository does NOT carry (an ignored prefix) fires",
         fires(rec(files=["temp/a_receipt_nobody_else_will_have.json"]))),
        ("a WHOLE-PAYLOAD CLONE of the last record on disk fires",
         fires(dict(last, id=next_free_decision_id(live)))),
        ("a missing required key fires", fires(rec(title=""))),
        ("a mint that ARRIVES is accepted - the count moves by exactly the mint size and the id is TOP-LEVEL",
         not arrival_problems(len(live), live + [dict(good)], [good["id"]])),
        ("a mint whose id is ABSENT from the top level fires (the BUG-587 ABSORBED shape)",
         bool(arrival_problems(len(live) - 1, absorbed_after, [good["id"]]))),
    # BUG-590 (D-2690): the COUNT is landed EXACTLY here (len(live) - 1 before + 1 minted == len(absorbed_after)),
    # so this control can only PASS or FAIL through the TOP-LEVEL clause it names. MEASURED by the mutation gate:
    # with len(live) the control fired through the COUNT clause instead, and the arrival mutation could not be
    # seen to red it - a control whose NAME and REASON disagree is not a control (D-2676 iv, one level down).
        ("a minted id that lands TWICE as a top-level record fires",
         bool(arrival_problems(len(live) + 1, live + [dict(good), dict(good)], [good["id"]]))),
        ("a mint that does not move the count by its own size fires",
         bool(arrival_problems(len(live), live, [good["id"]]))),
        ("a state spelled in a NON-CANONICAL case with no pin is a NAMED fault (BUG-583)",
         bool(spelling_problems([{"id": "D-9001", "state": "active"}], pinned=[]))),
        ("the same spelling is TOLERATED while pinned BY IDENTITY, and the pin goes STALE once canonical",
         not spelling_problems([{"id": "D-9001", "state": "active"}], pinned=["D9001"])
         and bool(spelling_problems([{"id": "D-9001", "state": "ACTIVE"}], pinned=["D9001"]))),
        ("a splice that moves a state the PIN never named is a NAMED fault (D-2655/BUG-583)",
         bool(splice_problems([{"id": "D-9001", "state": "active"}, {"id": "D-9002", "state": "ACTIVE"}],
                              [{"id": "D-9001", "state": "ACTIVE"}, {"id": "D-9002", "state": "PROPOSED"}],
                              ["D9001"]))),
        ("a splice that canonicalises the PINNED cell and NOTHING else is accepted, so the pin may shrink to empty",
         not splice_problems([{"id": "D-9001", "state": "active"}], [{"id": "D-9001", "state": "ACTIVE"}],
                             ["D9001"])),
    ] + narrative_controls()


def state_controls() -> list[tuple[str, bool]]:
    """Known-answer controls for the STATE TRANSITION route (D-3035/M2) - every one SEEN to fire or accept."""
    text = ("schema_version: '1'\ndecisions:\n"
            "- id: D-9001\n  state: PROPOSED\n  category: X\n  title: control\n  decision: control\n"
            "- id: D-9002\n  state: ACTIVE\n  category: X\n  title: control\n  decision: control\n")
    twice = ("schema_version: '1'\ndecisions:\n"
             "- id: D-9001\n  state: PROPOSED\n  state: PROPOSED\n  category: X\n")
    carrying = ("schema_version: '1'\ndecisions:\n"
                "- id: D-9001\n  state: PLANNED\n  superseded_by: D-9003\n  category: X\n"
                "- id: D-9002\n  state: ACTIVE\n  category: X\n"
                "- id: D-9003\n  state: RESOLVED\n  category: X\n")
    linking = ("schema_version: '1'\ndecisions:\n"
               "- id: D-9001\n  state: SUPERSEDED\n  category: X\n"
               "- id: D-9002\n  state: ACTIVE\n  category: X\n")
    decisions = [{"id": "D-9001", "state": "PROPOSED"}, {"id": "D-9002", "state": "ACTIVE"}]

    def refuses(problems) -> bool:
        return bool(problems)

    def moves_exactly_one_line() -> bool:
        new_text, problems = set_state_plan(text, "D-9001", "RATIFIED")
        if problems:
            return False
        lines_before, lines_after = text.split(chr(10)), new_text.split(chr(10))
        return (sum(1 for a, b in zip(lines_before, lines_after, strict=False) if a != b) == 1
                and len(lines_before) == len(lines_after)
                and "  state: RATIFIED" in new_text
                and [r for r in (yaml.safe_load(new_text) or {})["decisions"] if r["id"] == "D-9002"][0]["state"]
                == "ACTIVE")

    def carries_its_successor() -> bool:
        """BUG-1099/D-3216: the accepted supersession must move ONE replaced line and ONE inserted link, and the
        record must READ BACK the successor it was given - a write nobody can read back is not a write."""
        new_text, problems = set_state_plan(text, "D-9001", "SUPERSEDED", "D-9002")
        if problems:
            return False
        post = {r["id"]: r for r in (yaml.safe_load(new_text) or {})["decisions"]}
        return (len(new_text.split(chr(10))) == len(text.split(chr(10))) + 1
                and post["D-9001"].get("state") == "SUPERSEDED"
                and post["D-9001"].get(successor_field()) == "D-9002"
                and post["D-9002"].get("state") == "ACTIVE"
                and "  " + successor_field() + ": D-9002" in new_text)

    def link_only_repair_moves_the_link_and_not_the_state() -> bool:
        """D-3216 legacy discharge: a record ALREADY reading SUPERSEDED gets its missing successor, and the state
        cell is rewritten in place without changing - so the repair is provable and not a silent no-op."""
        new_text, problems = set_state_plan(linking, "D-9001", "SUPERSEDED", "D-9002")
        if problems:
            return False
        post = {r["id"]: r for r in (yaml.safe_load(new_text) or {})["decisions"]}
        return (len(new_text.split(chr(10))) == len(linking.split(chr(10))) + 1
                and post["D-9001"].get("state") == "SUPERSEDED"
                and post["D-9001"].get(successor_field()) == "D-9002"
                and post["D-9002"].get("state") == "ACTIVE")


    return [
        ("a_state_word_not_in_the_declared_vocabulary_is_REFUSED",
         lambda: refuses(state_target_problems(decisions, "D-9001", "BANANA"))),
        ("a_transition_to_the_state_a_record_ALREADY_reads_is_REFUSED_as_a_stale_declaration",
         lambda: refuses(state_target_problems(decisions, "D-9002", "ACTIVE"))),
        ("a_transition_of_a_record_that_does_NOT_exist_is_REFUSED",
         lambda: refuses(state_target_problems(decisions, "D-9999", "RATIFIED"))),
        ("a_record_carrying_TWO_state_cells_is_REFUSED_rather_than_guessed",
         lambda: refuses(set_state_plan(twice, "D-9001", "RATIFIED")[1])),
        ("a_state_of_a_record_this_registry_does_NOT_carry_is_REFUSED",
         lambda: refuses(set_state_plan(text, "D-9999", "RATIFIED")[1])),
        ("a_valid_transition_moves_EXACTLY_ONE_line_and_leaves_every_other_record_alone",
         moves_exactly_one_line),
        ("every_state_the_vocabulary_declares_is_classified_by_the_policy_so_none_can_enter_silently",
         lambda: all(s in (policy_states("graph") + policy_states("whole")) for s in STATES)),
        ("a_transition_to_the_SUPERSESSION_state_WITHOUT_a_successor_is_REFUSED_that_is_the_BUG-1099_defect",
         lambda: refuses(set_state_plan(text, "D-9001", "SUPERSEDED")[1])),
        ("a_successor_naming_no_record_is_REFUSED_rather_than_written_as_a_link_to_nothing",
         lambda: refuses(set_state_plan(text, "D-9001", "SUPERSEDED", "D-9999")[1])),
        ("a_SELF_LINK_supersession_is_REFUSED_a_chain_that_goes_nowhere",
         lambda: refuses(set_state_plan(text, "D-9001", "SUPERSEDED", "D-9001")[1])),
        ("a_successor_on_a_transition_to_a_state_that_reads_none_is_REFUSED_a_link_no_reader_consults",
         lambda: refuses(set_state_plan(text, "D-9001", "RATIFIED", "D-9002")[1])),
        ("a_record_already_carrying_a_DIFFERENT_successor_is_REFUSED_one_supersession_one_link",
         lambda: refuses(set_state_plan(carrying, "D-9001", "SUPERSEDED", "D-9002")[1])),
        ("a_supersession_WITH_its_successor_is_ACCEPTED_and_the_record_READS_BACK_the_link",
         carries_its_successor),
        ("an_ALREADY_superseded_record_given_its_MISSING_successor_is_ACCEPTED_as_a_LINK_ONLY_repair",
         link_only_repair_moves_the_link_and_not_the_state),
        ("an_ALREADY_superseded_record_given_the_SAME_successor_again_is_REFUSED_as_a_stale_no_op",
         lambda: refuses(set_state_plan(linking, "D-9001", "SUPERSEDED", "D-9002")[1]) is False
         and refuses(set_state_plan(
             set_state_plan(linking, "D-9001", "SUPERSEDED", "D-9002")[0], "D-9001", "SUPERSEDED", "D-9002")[1])),
    ]


def lineage_controls() -> list[tuple[str, bool]]:
    """Known-answer controls for the anti-self-sabotage LINEAGE clause (mint_validate CLAUSE 5).

    The fixture is a MINIATURE registry, not the live one: the live register carries real multi-owner bugs
    (BUG-630 -> 11 RATIFIED owners), so a control that borrowed the live set could only be satisfied by naming
    every owner it happens to hold today - a control whose answer moves with the data is not a control. The three
    fixture owners are chosen to cover the three states that matter: an in-force owner (refused), a second
    in-force owner of a DIFFERENT bug (the escape must name the RIGHT owner), and a non-in-force owner (tolerated).
    """
    owners = [
        {"id": "D-9001", "state": "ACTIVE", "bugs": ["BUG-9001"]},
        {"id": "D-9002", "state": "RESOLVED", "bugs": ["BUG-9002"]},
        {"id": "D-9003", "state": "SUPERSEDED", "bugs": ["BUG-9003"]},
    ]
    base = {
        "id": "D-9004",
        "state": "ACTIVE",
        "category": "GOVERNANCE / RULES",
        "title": "control record",
        "decision": "a control payload naming the cited bug",
        "bugs": ["BUG-9001"],
        "files": ["scripts/recompute_decision_summary.py"],
    }

    def rec(**kw) -> dict:
        b = dict(base)
        b.update(kw)
        return b

    def fires(record: dict) -> bool:
        return bool(lineage_problems(dict(record), owners))

    return [
        ("a mint citing a bug an IN-FORCE decision owns is REFUSED (anti-self-sabotage)",
         fires(rec())),
        ("the SAME mint naming that owner in `supersedes:` is ACCEPTED",
         not fires(rec(supersedes=["D-9001"]))),
        ("a scalar `supersedes:` naming the owner is ACCEPTED the same way",
         not fires(rec(supersedes="D-9001"))),
        ("a `supersedes:` naming a record that does NOT exist is REFUSED (a link to nothing)",
         fires(rec(supersedes=["D-9999"]))),
        ("a mint citing a bug owned by a NON-in-force decision is ACCEPTED (no owner stands)",
         not fires(rec(bugs=["BUG-9003"]))),
        ("a mint citing a bug NO decision owns is ACCEPTED",
         not fires(rec(bugs=["BUG-9004"]))),
        ("naming the owner of a DIFFERENT bug does not satisfy the cited bug's owner (the escape must be RIGHT)",
         fires(rec(bugs=["BUG-9002"], supersedes=["D-9001"]))),
        ("a mint citing TWO owned bugs must name BOTH owners",
         fires(rec(bugs=["BUG-9001", "BUG-9002"], supersedes=["D-9001"]))),
        #: T-325 limb (b), D-3291: THE SECOND ESCAPE, and the controls that make it an escape rather than a hole.
        #: The narrowing is deliberate - the acknowledgement is checked BEFORE it is used as a permission, so an
        #: acknowledgement that does not describe the register is refused as a CLAIM. The knowing control is the
        #: FIRST one: the 2026-11-02 lie must still be refused when the new field is ABSENT, or the fix would have
        #: been a widening rather than a typing.
        ("the 2026-11-02 shape: the SAME mint is still REFUSED while it carries no acknowledgement at all "
         "(the fix is a TYPING, not a widening)",
         fires(rec()) and "does_not_supersede" in lineage_problems(dict(rec()), owners)[0]),
        ("`does_not_supersede:` naming the in-force owner is ACCEPTED - same bug, no replacement (T-325 limb b)",
         not fires(rec(does_not_supersede=["D-9001"]))),
        ("the acknowledgement must name an owner of the CITED bug, not any in-force decision - an unrelated "
         "acknowledgement is the same bookkeeping claim in the other direction (D-3291)",
         fires(rec(does_not_supersede=["D-9002"]))),
        ("an acknowledgement that RESOLVES to nothing is refused (an acknowledgement of nothing is a sentence)",
         fires(rec(bugs=["BUG-9004"], does_not_supersede=["D-9999"]))),
        ("an acknowledgement of a record that is NOT in force acknowledges no owner",
         fires(rec(does_not_supersede=["D-9003"]))),
        ("a record may not acknowledge ITSELF as an owner of the bug it carries",
         fires(rec(id="D-9004", bugs=["BUG-9004"], does_not_supersede=["D-9004"]))),
        ("naming the SAME record in `supersedes:` and `does_not_supersede:` is refused - one relation per pair "
         "(D-3034: the register contradicting itself in two cells)",
         fires(rec(supersedes=["D-9001"], does_not_supersede=["D-9001"]))),
    ]


def pin_controls() -> list[tuple[str, bool]]:
    """Known-answer controls for the PIN-SHRINK route (D-3218/BUG-1100); each is SEEN to accept or refuse.

    The fixture is a MINIATURE of the two list styles the live policy uses - a BLOCK list and a FLOW list -
    because this route's proof is SHAPE-specific: a control that only ever saw one style would leave the other
    unproven, and the flow style is exactly where a naive splice rewrites a line into something YAML reads
    differently. The DECLARED subjects are passed in explicitly (the live policy's own keys) so the fixture
    cannot authorise itself; a control whose subject came out of its own input would prove nothing.
    """
    fixture = ("schema_version: '1'\n"
               "revocation:\n"
               "  legacy_debt_ids:\n"
               "  - D-9001\n"
               "  - D-9002\n"
               "  - D-9003\n"
               "  measured: kept\n"
               "graph:\n"
               "  pinned_forward_citations: [config/a.yaml:decided=D-9004, config/b.yaml:decided=D-9005]\n")
    declared = ["revocation.legacy_debt_ids", "graph.pinned_forward_citations"]

    def refuses(problems) -> bool:
        return bool(problems)

    def block_shrink_moves_exactly_its_item() -> bool:
        new_text, problems = pin_plan(fixture, "revocation.legacy_debt_ids", ["D-9002"], declared)
        if problems:
            return False
        post = yaml.safe_load(new_text) or {}
        lines_before = fixture.split(chr(10))
        lines_after = new_text.split(chr(10))
        return (len(lines_before) - len(lines_after) == 1
                and (post.get("revocation") or {}).get("legacy_debt_ids") == ["D-9001", "D-9003"]
                and (post.get("revocation") or {}).get("measured") == "kept"
                and (post.get("graph") or {}).get("pinned_forward_citations")
                == ["config/a.yaml:decided=D-9004", "config/b.yaml:decided=D-9005"])

    def flow_shrink_stays_a_flow_list() -> bool:
        new_text, problems = pin_plan(fixture, "graph.pinned_forward_citations", ["config/a.yaml:decided=D-9004"],
                                      declared)
        if problems:
            return False
        post = yaml.safe_load(new_text) or {}
        return ((post.get("graph") or {}).get("pinned_forward_citations") == ["config/b.yaml:decided=D-9005"]
                and "  pinned_forward_citations: [config/b.yaml:decided=D-9005]" in new_text
                and len(fixture.split(chr(10))) == len(new_text.split(chr(10))))

    def addition_is_refused() -> bool:
        return refuses(pin_plan(fixture, "revocation.legacy_debt_ids", ["D-9999"], declared)[1])

    def undeclared_key_is_refused() -> bool:
        return refuses(pin_plan(fixture, "graph.in_force_states", ["ACTIVE"], declared)[1])

    def empty_shrink_is_refused() -> bool:
        return refuses(pin_plan(fixture, "revocation.legacy_debt_ids", [], declared)[1])

    def the_same_token_twice_is_refused() -> bool:
        return refuses(pin_plan(fixture, "revocation.legacy_debt_ids", ["D-9002", "D-9002"], declared)[1])

    def the_last_item_is_removable_and_reads_back_empty() -> bool:
        # BUG-1191 limb b, MEASURED 2026-11-02: removing the FINAL item of a block list left `key:` followed by no
        # items, which PARSES AS None - so the plan refused its own last step ("the splice changed something OTHER
        # than <key>") and NO block-style pin could reach zero. Every obligation this repo printed as "shrink <key>
        # to []" was printing an act the route refused. Both directions: the emptied list must READ BACK as [] and
        # be rendered explicitly, and a shrink that LEAVES items must not be silently re-rendered as a flow list.
        emptied, emptied_problems = pin_plan(fixture, "revocation.legacy_debt_ids",
                                            ["D-9001", "D-9002", "D-9003"], declared)
        two_gone, two_problems = pin_plan(fixture, "revocation.legacy_debt_ids", ["D-9001", "D-9002"], declared)
        one_gone, one_problems = pin_plan(fixture, "revocation.legacy_debt_ids", ["D-9001"], declared)
        if emptied_problems or two_problems or one_problems:
            return False
        empty_doc = yaml.safe_load(emptied) or {}
        two_doc = yaml.safe_load(two_gone) or {}
        return ((empty_doc.get("revocation") or {}).get("legacy_debt_ids") == []
                and "  legacy_debt_ids: []" in emptied
                and (empty_doc.get("revocation") or {}).get("measured") == "kept"
                and (two_doc.get("revocation") or {}).get("legacy_debt_ids") == ["D-9003"]
                and "  legacy_debt_ids:" in one_gone)

    def the_licence_must_name_the_token_it_drops() -> bool:
        # D-3217 is the decision that ORDERED the last real shrink and its payload speaks the tokens it dropped
        # (D2100 -> D2094 etc.); it speaks no other pin, so both directions are known answers, not assumptions.
        return licence_names("D-3217", ["D2100"]) == [] and licence_names("D-3217", ["D2999"]) == ["D2999"]

    return [
        ("a_block_list_shrink_removes_EXACTLY_the_dropped_item_line", block_shrink_moves_exactly_its_item()),
        ("a_flow_list_shrink_stays_a_FLOW_list_on_one_line", flow_shrink_stays_a_flow_list()),
        ("a_token_NOT_in_the_list_is_REFUSED_as_an_ADDITION", addition_is_refused()),
        ("a_key_that_is_NOT_a_declared_pin_list_is_REFUSED", undeclared_key_is_refused()),
        ("an_EMPTY_shrink_is_REFUSED_as_a_no_op_declaration", empty_shrink_is_refused()),
        ("the_same_token_dropped_TWICE_is_REFUSED", the_same_token_twice_is_refused()),
        ("the_LAST_item_is_REMOVABLE_and_the_list_READS_BACK_EMPTY_as_[]_so_a_pin_can_reach_zero",
         the_last_item_is_removable_and_reads_back_empty()),
        ("the_LICENCE_must_NAME_each_token_it_drops", the_licence_must_name_the_token_it_drops()),
    ]



def writer_name_agrees(derived: str, declared: str = WRITER) -> bool:
    """Does the writer name the ENTRY POINT derives from its OWN PATH agree with the DECLARED one (T-221)?

    WHY A JOIN AND NOT A SINGLE DECLARATION. Before the split there were two names for one fact inside one
    file: a DERIVED `WRITER` (the path that licenses an in-place splice, D-2693/BUG-583) and a TYPED
    `WRITTEN_BY` (the value the census records). The split had to leave the derivation where the WRITES are -
    in the entry point - while the routes' refusal messages still need a writer name to print, so
    `scripts/lib/decisions/constants.py` DECLARES the expected value. Two declarations of one fact are only safe
    when something JOINS them: this is that join, and it is asked in both directions, so a module that performed
    a write (and would therefore derive its own path) could never pass it.
    """
    return derived == declared


def writer_name_controls(derived: str) -> list[tuple[str, bool]]:
    """Known-answer controls for the split's ONE invariant: one writer, and a package that does not write."""
    return [
        ("the_DECLARED_writer_name_IS_the_entry_point's_own_derived_path", writer_name_agrees(derived)),
        ("the_SAME_join_REFUSES_a_path_that_is_not_the_entry_point_so_a_second_identity_cannot_pass_it",
         not writer_name_agrees("scripts/lib/decisions/controls.py")),
        ("the_PACKAGE_DECLARES_that_no_module_in_it_may_write_and_the_control_READS_that_declaration",
         WRITES_ALLOWED is False),
    ]


def rename_controls() -> list[tuple[str, bool]]:
    """Known-answer controls for the DECLARED RENAME, in BOTH directions (BUG-1191 limb a).

    The fixture replays the MEASURED 2026-11-02 refusal: five PROPOSED records carry an English PRACTICE in
    `supersedes:`, a field whose every entry must resolve to a record, and moving that value into
    `supersedes_note:` moved TWO cells - so the one-cell rule refused it, correctly, and left the act the policy
    had already ordered with no route at all. The controls answer four questions rather than one: does a DECLARED
    rename move the value and nothing else; is an UNDECLARED rename still refused as the two-cell rewrite the
    one-cell rule forbids; is a rename onto a cell the record ALREADY carries refused as an overwrite wearing a
    rename's name; and can the declared pair be run BACKWARDS into the typed field.
    """
    prose = "the practice of running open-ended research as in-session subagents"
    fixture = ("decisions:" + chr(10) + "- id: D-9001" + chr(10) + "  state: PROPOSED" + chr(10)
               + "  category: FIXTURE" + chr(10) + "  supersedes: " + prose + chr(10)
               + "- id: D-9002" + chr(10) + "  state: PROPOSED" + chr(10) + "  category: FIXTURE" + chr(10)
               + "  supersedes_note: an existing note" + chr(10) + "  supersedes: D-9001" + chr(10))
    declared = {"route": WRITER, "occurrences": 1, "max_bytes": 4000,
                "rename_pairs": [{"from": "supersedes", "to": "supersedes_note"}]}
    undeclared = {"route": WRITER, "occurrences": 1, "max_bytes": 4000}
    old, new = "  supersedes: " + prose, "  supersedes_note: " + prose
    renamed, renamed_problems = amend_plan(fixture, "D-9001", old, new, declared)
    bare, bare_problems = amend_plan(fixture, "D-9001", old, new, undeclared)
    overwrite, overwrite_problems = amend_plan(fixture, "D-9002", "  supersedes: D-9001",
                                               "  supersedes_note: D-9001", declared)
    pair = [("supersedes", "supersedes_note")]
    forwards_span = rename_proved("  supersedes: n", "  supersedes_note: n", pair)
    reverse_span = rename_proved("  supersedes_note: n", "  supersedes: n", pair)
    records = [r for r in (yaml.safe_load(renamed) or {}).get("decisions") or [] if isinstance(r, dict)]
    first = records[0] if records else {}
    other = records[1] if len(records) > 1 else {}
    return [
        ("the 2026-11-02 shape: an English PRACTICE in the id-only `supersedes:` is RETYPED into "
         "`supersedes_note:` by a DECLARED rename", not renamed_problems and "supersedes" not in first
         and first.get("supersedes_note") == prose),
        ("the rename moves NO other record and no other cell of the named one (the diff is the proof)",
         other.get("supersedes_note") == "an existing note" and other.get("supersedes") == "D-9001"
         and len(records) == 2),
        ("a rename the policy does NOT declare is still refused as the TWO-CELL rewrite the one-cell rule forbids",
         bool(bare_problems) and bare == fixture),
        ("a rename onto a cell the record ALREADY carries is refused - that is an OVERWRITE wearing a rename's name",
         bool(overwrite_problems) and overwrite == fixture),
        ("the declared pair cannot be run BACKWARDS into the typed field - the span proof only reconstructs "
         "from -> to, so the reverse is not a rename at all (and the splice it would make leaves TWO `supersedes:` "
         "keys in one mapping, which yaml_guard refuses at the write: D-2649/BUG-525, PyYAML resolves a duplicate "
         "key silently and lies)",
         forwards_span == ("supersedes", "supersedes_note") and reverse_span is None),
    ]


def rendering_controls() -> list[tuple[str, bool]]:
    """Known-answer controls for --restore-rendering, in BOTH directions (BUG-1188, second limb).

    The fixture is the MEASURED defect replayed: an author splices a cell carrying single quotes the declared
    emitter does not emit, so the registry stops equalling its own declared rendering. The controls then answer the
    two questions that make this route safe rather than convenient - does it move the BYTES back without moving
    the CONTENT, and does it stay QUIET (write nothing) when there is nothing to restore? A repair route that
    rewrites a healthy artifact on every call is not a repair; it moves a receipt for free.
    """
    from lib.write_guard import (
        canonical_text,  # noqa: PLC0415 - the control asks the SAME reader the route does
    )

    document = {"decisions": [{"id": "D-9001", "state": "ACTIVE", "category": "FIXTURE",
                               "description": "an editor typed this cell in its own hand-chosen form"},
                              {"id": "D-9002", "state": "ACTIVE", "category": "FIXTURE",
                               "description": "unrelated"}]}
    canonical = canonical_text(document)
    hand = canonical.replace("description: an editor", "description: 'an editor", 1)
    hand = hand.replace("own hand-chosen form" + chr(10), "own hand-chosen form'" + chr(10), 1)
    restored, restored_problems = rendering_plan(hand)
    clean, clean_problems = rendering_plan(canonical)
    shape, shape_problems = rendering_plan("decisions: 0" + chr(10))
    return [
        ("the 2026-11-02 shape: a cell quoted in the author's hand is RESTORED to the declared rendering",
         not restored_problems and restored == canonical and rendering_drift(hand, restored) > 0),
        ("the restoration moves BYTES and never CONTENT - the re-render parses back to the same document "
         "(D-3273 clause 3)", (yaml.safe_load(restored) or {}) == document),
        ("an ALREADY-canonical registry is QUIET: the plan returns it unchanged and the drift is 0",
         not clean_problems and clean == canonical and rendering_drift(canonical, clean) == 0),
        ("a text that is not the registry is REFUSED and returned untouched - this route serves one artifact",
         bool(shape_problems) and shape.startswith("decisions: 0")),
    ]


def narrative_controls() -> list[tuple[str, bool]]:
    """Known-answer controls for R-29/D-3321: the mint's NARRATIVE leg.

    The grammar is the LIVE membership declaration, never a fixture: a control written against its own copy of
    `id_patterns` would pass while the gate and the rail disagreed about what an id even looks like (C12/D-2646).
    """
    policy = yaml.safe_load((DECISIONS_YAML.parent / "decisions_policy.yaml").read_text(encoding="utf-8")) or {}
    patterns, _log, problems = membership_grammar(policy)
    if problems or not patterns:
        return [("the LIVE membership grammar is readable - a control against an unreadable grammar proves nothing",
                 False)]

    def leg(block: str, *, ids: list[str] | None = None, log: str = "", apply_now: bool = True,
            allow_gap: bool = False, path_named: bool = True) -> tuple[list[str], list[str]]:
        """Run the leg over fixture records whose ids are the ones the block is expected to name."""
        records = [{"id": value} for value in (ids or ["D-9101"])]
        return narrative_leg(records, block, patterns=patterns, log_text=log, normalise=_norm,
                             apply_now=apply_now, allow_gap=allow_gap, path_named=path_named)

    return [
        ("a block naming the minted id PASSES - a gate that refuses every block proves nothing",
         leg("## D-9101 - the fixture block" + chr(10) + "body") == ([], ["## D-9101 - the fixture block", "body"])),
        ("a block naming NO id fires", bool(leg("prose with no heading")[0])),
        ("a block that omits one of TWO minted ids fires", bool(leg("## D-9101 x", ids=["D-9101", "D-9102"])[0])),
        ("a block naming an id NOT being minted fires (it would be an ORPHAN) ",
         bool(leg("## D-9101 x" + chr(10) + "## D-9999 y")[0])),
        ("an EMPTY block fires", bool(leg("   " + chr(10))[0])),
        ("an apply naming NO --narrative file is REFUSED (R-29's whole point)",
         bool(leg("## D-9101 x", path_named=False)[0])),
        ("a PREVIEW requires no narrative and appends nothing",
         leg("", apply_now=False) == ([], [])),
        ("the declared RESTORE route is exempt BY DECLARATION, not by accident",
         leg("", allow_gap=True) == ([], [])),
        ("an id the log ALREADY names is not appended twice (a re-run after a failed write is safe)",
         leg("## D-9101 x", log="## D-9101 - already staged" + chr(10)) == ([], [])),
    ]

def prune_controls() -> list[tuple[str, bool]]:
    """Known-answer controls for the acknowledgement PRUNE (BUG-1371), in BOTH directions and on the ACT's oracle.

    THE DEFECT REPLAYED, not invented: MEASURED 2026-11-10, the live register carried 15 `does_not_supersede:` entries
    across 8 records naming a record that owns none of the citing record's bugs, and no route could remove them. The
    fixture below carries one of each shape the register holds - an ack of a record that shares NO bug, an ack of a
    record that DOES, an ack of an id that names nothing, an ack of a record that is not in force, and a record with no
    acknowledgement at all - so every control answers a question the live corpus actually asks.

    THE LAST CONTROL IS THE ONE THAT MAKES THE ACT SAFE TO RE-RUN: a pruned document, pruned again, must come back
    BYTE-IDENTICAL with no removals. Without it a route could "repair" the register on every invocation and no reader
    would see the churn until the stamp moved under a receipt.
    """
    fixture = (
        "decisions:" + chr(10)
        + "- id: D-9001" + chr(10) + "  state: ACTIVE" + chr(10) + "  bugs: [BUG-1]" + chr(10)
        + "  does_not_supersede:" + chr(10) + "  - D-9002" + chr(10) + "  - D-9999" + chr(10)
        + "- id: D-9002" + chr(10) + "  state: ACTIVE" + chr(10) + "  bugs: [BUG-1]" + chr(10)
        + "- id: D-9003" + chr(10) + "  state: PROPOSED" + chr(10) + "  bugs: [BUG-9]" + chr(10)
        + "- id: D-9004" + chr(10) + "  state: ACTIVE" + chr(10) + "  bugs: [BUG-9]" + chr(10)
        + "  does_not_supersede:" + chr(10) + "  - D-9003" + chr(10)
        + "- id: D-9005" + chr(10) + "  state: ACTIVE" + chr(10) + "  bugs: []" + chr(10)
        + "  does_not_supersede:" + chr(10) + "  - D-9002" + chr(10)
        + "- id: D-9006" + chr(10) + "  state: ACTIVE" + chr(10) + "  bugs: [BUG-7]" + chr(10)
    )
    pre = [r for r in (yaml.safe_load(fixture) or {}).get("decisions") or [] if isinstance(r, dict)]
    post_text, removals, problems = acknowledgement_prune_plan(fixture, pre)
    post = [r for r in (yaml.safe_load(post_text) or {}).get("decisions") or [] if isinstance(r, dict)]
    by_id = {str(r.get("id")): r for r in post}
    again_text, again_removals, again_problems = acknowledgement_prune_plan(post_text, post)
    return [
        ("the prune REMOVES an acknowledgement of a record that shares NO bug (the live defect, replayed)",
         not problems and "D-9005: D-9002" in removals and "does_not_supersede" not in by_id["D-9005"]),
        ("the prune REMOVES an acknowledgement of an id that names NOTHING (an acknowledgement of nothing is a "
         "sentence)",
         "D-9001: D-9999" in removals and "D-9999" not in post_text),
        ("the prune KEEPS a legal acknowledgement byte for byte, and keeps the cell's own order",
         by_id["D-9001"].get("does_not_supersede") == ["D-9002"]),
        ("the prune REMOVES an acknowledgement of a record that is NOT in force",
         "D-9004: D-9003" in removals and "does_not_supersede" not in by_id["D-9004"]),
        ("a record whose acknowledgements are ALL legal is not touched by the splice at all",
         by_id["D-9002"] == next(r for r in pre if str(r.get("id")) == "D-9002")),
        ("the splice moves NO membership and NO key outside the acknowledgement field",
         len(pre) == len(post) and {str(r.get("id")) for r in pre} == {str(r.get("id")) for r in post}
         and all({k: v for k, v in a.items() if k != "does_not_supersede"}
                 == {k: v for k, v in b.items() if k != "does_not_supersede"} for a, b in zip(pre, post, strict=True))),
        ("the ACT's oracle: the post-image carries NO acknowledgement the register refuses",
         not problems and post_text != fixture
         and not any("does_not_supersede" in str(r) for r in post if str(r.get("id")) in {"D-9004", "D-9005"})),
        ("a SECOND prune is a NO-OP - the document comes back IDENTICAL, so the act cannot churn a receipted region",
         not again_problems and again_removals == [] and again_text == post_text),
    ]
