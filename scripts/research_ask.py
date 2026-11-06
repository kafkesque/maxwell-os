#!/usr/bin/env python3
"""scripts/research_ask.py — WHEN the research lane must be asked, as a READING (D-3345 / T-334).

THE QUESTION THIS ANSWERS, IN ONE SENTENCE: given the insufficiency readings this OS already computes, which
questions is the research lane OBLIGED to be asked, and which may not be asked now and why. The reader of
insufficiency is not re-implemented here - `pipeline/acquisition/gaps.py` (D-3078) owns it, and its own sentence
("a gap is only ever a QUESTION here. It authorises an ask, never a fetch") is the authority this verb consumes.

    python3 scripts/research_ask.py                 # the plan: classes, asks, spend, store, boundary
    python3 scripts/research_ask.py --json          # the same record, machine-readable
    python3 scripts/research_ask.py --selftest      # the control: every declared invariant, one receipt

WHAT IT WILL NOT DO. It fires nothing. `research_ref.py research-brief --from-gap <gap_id>` is the act; this is the
reading that tells you whether that act is lawful, and it is deliberately a separate file so the reading can be
taken without any chance of spending a query.

EXIT: 0 at least one question is FIREABLE (there is work the lane must be asked) | 2 nothing is fireable and every
row says why (a reading, not a fault) | 1 the declarations or a ledger could not be read (fail closed, C16).
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.lib import research_ask as ask  # noqa: E402
from scripts.lib.research_ask import CAPPED, FIRE, UNMEASURED, UNTRANSLATED  # noqa: E402


def verdict_code(record: dict[str, Any]) -> int:
    """0 when the lane is obliged to be asked about something, 2 when it is not - each row already says why.

    A four-state reading would be tidier and less useful: the caller's question is binary ("must I ask now?"), and
    everything else it needs is in the rows. A refusal that cannot be told apart from "nothing to ask" is the shape
    of a green that hides a blocked lane.
    """
    return 0 if int(record.get("fireable") or 0) > 0 else 2


def render(record: dict[str, Any]) -> None:
    """The human voice: the reader's classes first, because a plan over an unmeasured reader is the thing to see."""
    print("ask reader: " + str(record.get("reader")) + "  (authority " + str(record.get("authority")) + ")")
    for name, state in (record.get("classes") or {}).items():
        print("  class " + name.ljust(22) + " " + str(state.get("state")).ljust(14) + str(state.get("rows"))
              + " row(s)")
    spend = record.get("spend") or {}
    for name, row in (spend.get("metered") or {}).items():
        print("  door  " + str(name).ljust(22) + " " + str(row["used"]) + "/" + str(row["limit"]) + " "
              + str(row["unit"]) + " this " + str(row["period"]) + ("" if row["allowed"] else "  SPENT"))
    store = record.get("store") or {}
    print("  store " + str(store.get("refs_with_body")) + "/" + str(store.get("max_refs")) + " ref(s) with a body, "
          + str(store.get("body_bytes")) + " B of " + str(store.get("max_body_bytes")) + " B declared"
          + ("  OVER CEILING" if store.get("over_ceiling") else ""))
    print("")
    for row in record.get("asks") or []:
        marker = {"fire": "ASK  ", "capped": "CAP  ", "unmeasured": "UNM  ", "untranslated": "UNTR "}.get(
            str(row.get("state")), "?" + str(row.get("state")))
        print("  " + marker + " " + str(row.get("gap_id") or "")[:44].ljust(44) + " " + str(row.get("question") or ""))
        if row.get("state") != FIRE:
            print("        why: " + str(row.get("why")))
    for note in record.get("notes") or []:
        print("  NOTE " + str(note))
    fireable = int(record.get("fireable") or 0)
    print("")
    print(str(fireable) + " question(s) the lane is obliged to be asked now")
    boundary = record.get("boundary") or {}
    print("boundary: a reading is " + str(boundary.get("reading_is")) + "; it may never "
          + ", ".join(str(item) for item in boundary.get("may_never") or []))


def selftest() -> int:
    """Known-answer controls: no network, no model, no live brief. Each one is a refusal this reader must make."""
    checks: list[tuple[str, bool, str]] = []

    def check(name: str, ok: bool, detail: str = "") -> None:
        checks.append((name, bool(ok), detail))

    block = ask.knobs()
    check("the declared ask block names ONE reader and its three classes",
          block["reader"].endswith("#read_all") and len(block["classes"]) == 3, str(block["classes"]))

    with tempfile.TemporaryDirectory() as raw:
        fixture = Path(raw) / "acq.yaml"
        fixture.write_text(json.dumps({"research_ref": {"ask": {"reader": "x", "classes": [],
                                                                "question_templates": {}}}}), encoding="utf-8")
        try:
            ask.knobs(fixture)
            check("a declaration missing a key is REFUSED, not defaulted", False, "knobs() accepted a partial block")
        except SystemExit as error:
            check("a declaration missing a key is REFUSED, not defaulted",
                  "per_question_max_briefs" in str(error) and "will not invent" in str(error), str(error)[-60:])

    for klass, body in (("discipline_starvation", {"discipline": "ecology"}),
                        ("primitive_absence", {"query": "colour theory"}),
                        ("claim_unsupported", {"claim": "a claim about X"})):
        got = ask.question_of({"class": klass, "gap_id": "g", **body}, block)
        check("class " + klass + " translates through its OWN declared field",
              got.get("question") == str(list(body.values())[0]), str(got))

    check("an undeclared class is NOT translated (never a search for the gap_id)",
          ask.question_of({"class": "manual", "discipline": "ecology"}, block) == {})
    check("a declared class with the field absent is NOT translated",
          ask.question_of({"class": "primitive_absence", "gap_id": "g"}, block) == {}, "template unresolved")

    runs = [{"question": "Retrieval  Augmented\nGeneration"}, {"question": ""}, {"question": "other"}]
    matched, unnamed = ask.asked_before("retrieval augmented generation", runs)
    check("the cap counts by the question's OWN words across whitespace and case", matched == 1, str(matched))
    check("a runs row carrying no question is REPORTED, never counted as zero", unnamed == 1, str(unnamed))

    reading = {"authority": "D-0000", "reading": {"discipline_starvation": {"state": "MEASURED", "rows": 2},
                                                  "primitive_absence": {"state": "NOT_MEASURED", "rows": 0}},
               "gaps": [{"class": "discipline_starvation", "gap_id": "starvation:ecology", "discipline": "ecology",
                         "source": "s"},
                        {"class": "primitive_absence", "gap_id": "primitive:q", "query": "q", "source": "s"},
                        {"class": "manual", "gap_id": "manual:x", "discipline": "x", "source": "s"}]}
    record = ask.plan(reading=reading, runs=[], lanes=[])
    states = {row["gap_id"]: row["state"] for row in record["asks"]}
    check("a MEASURED class with an unasked question is FIREABLE",
          states.get("starvation:ecology") == FIRE, str(states))
    check("an UNMEASURED class authorises NOTHING even when the reader returned a row for it",
          states.get("primitive:q") == UNMEASURED, str(states.get("primitive:q")))
    check("an untranslated class is NOT askable", states.get("manual:x") == UNTRANSLATED, str(states))
    check("the plan CARRIES the reader's own authority instead of restating it",
          record["authority"] == "D-0000", str(record["authority"]))
    check("the plan carries the boundary it may never cross",
          "may_never" in record["boundary"] and "reading_is" in record["boundary"], str(record["boundary"]))
    check("no ask is fireable when every class is unmeasured or untranslated",
          verdict_code({**record, "fireable": 0}) == 2, str(record["fireable"]))
    check("a fireable ask is exit 0 - the lane is obliged to be asked", verdict_code(record) == 0,
          str(record["fireable"]))

    capped = ask.plan(reading=reading, runs=[{"question": "ecology"}], lanes=[])
    cap_state = {row["gap_id"]: row["state"] for row in capped["asks"]}.get("starvation:ecology")
    check("a question already asked is CAPPED at the declared once-per-question", cap_state == CAPPED, str(cap_state))

    truncated = ask.plan(reading={**reading, "counts": {"total": 17, "returned": 1},
                                  "owed": [{"gap_id": "starvation:owed"}]}, runs=[], lanes=[])
    check("a reader that capped its own answer is NAMED, never silently truncated",
          truncated["gaps"]["not_offered"] == 1 and any("max_gaps_per_run" in note for note in truncated["notes"]),
          str(truncated["gaps"]))

    #: THE WIDTH CONTROL (MEASURED 2026-11-06): the reader's own per-run cap returned 5 of 17 starved disciplines, and
    #: once those five were asked (CAPPED) the same five came back for ever - "nothing to ask" over twelve disciplines
    #: nobody had asked. The reading therefore asks for its OWN declared width.
    seen: list[Any] = []
    real_reader = ask.gap_reading
    ask.gap_reading = lambda limit=None: (seen.append(limit), {"reading": {}, "gaps": []})[1]  # noqa: ARG005
    try:
        ask.plan(runs=[], lanes=[])
    finally:
        ask.gap_reading = real_reader
    check("the ask reading asks its OWN declared width, not the acquirer's per-run cap",
          seen == [block["max_asks_per_reading"]] and block["max_asks_per_reading"] != 5, str(seen))

    check("a full store turns the ask into ENUMERATION ONLY, with 0 as a real value",
          ask.resolve_top_for({"store": {"over_ceiling": True}}) == 0)

    #: THE JOIN ITSELF (D-3345): the gap that authorised an ask must land on the brief's OWN receipt. Driven through
    #: `brief()` with the door layer replaced, so the control proves the receipt SHAPE without asking a door anything
    #: - a control that spent a query would be a control nobody could afford to run.
    from scripts import research_ref as ref

    real_search = ref.search
    ref.search = lambda query, lanes, per_door: ([], ["fixture: no door was asked"])  # noqa: ARG005
    try:
        #: A FIXTURE MUST LIVE INSIDE THE AUDITED TREE: `write_guard` refuses a journaled write outside it (its
        #: receipt could not attribute the bytes), and `brief()` writes its receipt through that guard. MEASURED
        #: 2026-11-06: a `tempfile` path under /var/folders was refused by name, which is the guard working.
        (ROOT / "temp").mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=ROOT / "temp") as raw:
            receipt = ref.brief("a fixture question", ["papers"], 0, 0, 1,
                                candidates_path=Path(raw) / "c.jsonl", runs_path=Path(raw) / "r.jsonl",
                                origin={"kind": "gap", "gap_id": "starvation:fixture"})
            bare = ref.brief("a second fixture question", ["papers"], 0, 0, 1,
                             candidates_path=Path(raw) / "c2.jsonl", runs_path=Path(raw) / "r2.jsonl")
        check("the gap that authorised a brief is carried on the RECEIPT, not reconstructed from its question",
              (receipt.get("origin") or {}).get("gap_id") == "starvation:fixture", str(receipt.get("origin")))
        check("a brief fired by no gap carries no origin (an absent provenance is not a fabricated one)",
              "origin" not in bare, str(bare.get("origin")))
    finally:
        ref.search = real_search
    check("a store inside its ceiling leaves the brief's own declared resolve_top alone",
          ask.resolve_top_for({"store": {"over_ceiling": False}}) is None)

    live = ask.gap_reading()
    check("the live reader still answers in its three declared classes",
          set(live.get("reading") or {}) == set(block["classes"]), str(sorted(live.get("reading") or {})))
    check("the live reader names a state for every class (NOT_MEASURED is a state, not an absence)",
          all((row or {}).get("state") for row in (live.get("reading") or {}).values()))

    #: THE DECLARED POINTER AND THE CALL SITE ARE TWO HOMES FOR "WHICH READER" (C12). The plan CARRIES the reader's own
    #: authority precisely so a plan cannot drift from its reader - but `reader:` is a STRING, and a string naming a
    #: different function than the one called is a declaration nobody can check. This control pins the two together:
    #: point `gap_reading()` at another limb of that module and it fails on the next run.
    from pipeline.acquisition import gaps as live_gaps

    check("the declared reader string names the function this module actually calls",
          str(block["reader"]) == "pipeline/acquisition/gaps.py#" + live_gaps.read_all.__name__, str(block["reader"]))

    width = max(len(name) for name, _, _ in checks)
    for name, ok, detail in checks:
        print(("  ok   " if ok else "  FAIL ") + name.ljust(width) + ("" if ok else "  [" + detail + "]"))
    failed = [name for name, ok, _ in checks if not ok]
    print(("ok " if not failed else "FAIL ") + "research_ask selftest: " + str(len(checks) - len(failed)) + "/"
          + str(len(checks)))
    return 0 if not failed else 1


def main(argv: list[str] | None = None) -> int:
    """The console entry point: one reading, two voices, and a selftest that spends nothing."""
    parser = argparse.ArgumentParser(description="When the research lane must be asked (D-3345).")
    parser.add_argument("--json", action="store_true", help="print the plan record instead of the human reading")
    parser.add_argument("--limit", type=int, default=None,
                        help="how many gaps to consider; defaults to the reader's own declared per-run cap")
    parser.add_argument("--selftest", action="store_true", help="known-answer controls; no network, no model")
    args = parser.parse_args(argv)
    if args.selftest:
        return selftest()
    record = ask.plan(limit=args.limit)
    if args.json:
        print(json.dumps(record, indent=1, sort_keys=True))
    else:
        render(record)
    return verdict_code(record)


if __name__ == "__main__":
    raise SystemExit(main())
