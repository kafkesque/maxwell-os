#!/usr/bin/env python3
"""research_prune.py — drop BODIES to meet a declared ceiling, or refuse and say whose act it is (T-339, D-3347).
================================================================================================================
Authority: D-3327 (the store has a declared ceiling and the unit is the BODY), D-3344 (protection = decisions UNION
standing verdicts), D-3347 (this mechanism), R-D410 (deletion happens only through `pipeline/safe_delete.py`), C12/C16.

WHAT THIS IS NOT. It does not choose what to keep. The plan is `research_refs.prune_plan(protected)`, the ONE home of
"which bodies may go, in what order" — the same object `research_ref.py --check` prints — and the protection set is
`research_judgement.protected_refs(...)`, the ONE reader of "which refs are load-bearing" (a decision cites it, or a
STANDING verdict rests on it; a superseded judgement protects nothing). A pruner that re-derived either would be a
second answer to a question that has one, and the disagreement would be measured in deleted evidence.

A ROW IS A CITATION; ONLY A BODY IS DROPPABLE (D-3327). So the index row, the meta and the extract STAY, and a pruned
ref is not a 0-byte ref: `held_bytes` simply stops counting it and every reader says "pruned", never "empty" (D-2957).
A store over its REF ceiling therefore has NO prune remedy at all and is reported as an alarm — the remedy is a raised
budget or a new store tier, which is a capacity decision and belongs to the owner (C12).

WHY `--apply` IS GATED TWICE. Dropping a body is destructive and irreversible in the working tree, so (1) the store must
be OVER the declared byte ceiling — a pruner that trims a store inside its budget is destroying evidence to satisfy
nobody — and (2) `--because` must NAME an in-effect decision: R-D410 reserves deletion to a DECLARED ACT, and an act
with no owner is a favour. The default verb is `--plan`: it prints the same plan and deletes nothing.

Usage:
    python3 scripts/research_prune.py [--plan] [--json] [--limit N]
    python3 scripts/research_prune.py --apply --because "D-3347 clause 4" [--json]
    python3 scripts/research_prune.py --selftest

Exit: 0 inside the ceiling (nothing to do) | 2 OVER the ceiling and nothing was deleted (owner-owed reading, the same
convention `research_ref.py --check` uses) | 1 refused (unreadable ledger, no licence, a delete rail refusal) | 0 with
--apply when every planned body went and the store is inside.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from pipeline import safe_delete  # noqa: E402  R-D410: the ONE deletion path
from pipeline.acquisition.config import AcquisitionError  # noqa: E402
from pipeline.stamp import get_git_commit  # noqa: E402
from scripts.lib import research_judgement, write_guard  # noqa: E402
from scripts.lib.research_refs import (  # noqa: E402
    held_bytes,
    load_index,
    prune_plan,
    store_dir,
)

WRITER = "scripts/research_prune.py"
SCHEMA_VERSION = "1.0"
GEN_MODEL = "none-deterministic"
DECISIONS = ROOT / "config/decisions.yaml"
GOV = ROOT / "config/gov_sync.yaml"
LICENCE_RE = re.compile(r"\bD-\d{3,4}\b")


def _refuse(message: str) -> AcquisitionError:
    """A named refusal: every failure here is a declaration, a ledger or a rail fault, never something to work around."""
    return AcquisitionError(WRITER + ": " + message)


def _jsonl(path: Path, what: str) -> list[dict[str, Any]]:
    """Read a ledger, refusing an unreadable line: a corrupt row cannot decide which bodies are load-bearing."""
    if not path.exists():
        return []
    rows = []
    for index, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError as error:
            raise _refuse(what + " " + str(path) + " line " + str(index) + " is not JSON — a ledger this act reads "
                          "cannot be half-read") from error
    return rows


def in_effect_states() -> list[str]:
    """The decision states that may authorise an act, read FAIL-CLOSED from the one home that declares them (C12).

    EXPORTED BECAUSE THE LICENCE HAS TWO DOORS AND MUST NOT GROW A SECOND RULE (T-342). A licence to DELETE evidence
    and a licence to EXCEED the store's budget are the same shape, so `research_ref.py` admits past the ceiling with
    the SAME `licence()` below rather than a copy of it; it needs the same vocabulary to judge with, and a second
    reader of this key that drifted would make one door stricter than the other with nothing to compare them.
    """
    if not GOV.exists():
        raise _refuse("config/gov_sync.yaml is missing — the in-effect state vocabulary has no home")
    declared = yaml.safe_load(GOV.read_text(encoding="utf-8")) or {}
    states = [str(state) for state in declared.get("decision_in_effect_states") or []]
    if not states:
        raise _refuse("config/gov_sync.yaml declares no decision_in_effect_states — a licence could not be judged")
    return states


def knobs() -> dict[str, Any]:
    """The declared paths this act needs, read FAIL-CLOSED (C12: no path and no budget typed into this module)."""
    states = in_effect_states()
    refs = {}
    config = yaml.safe_load((ROOT / "config/acquisition.yaml").read_text(encoding="utf-8")) or {}
    block = (config.get("research_ref") or {}).get("prune") or {}
    receipt = str(block.get("receipt") or "")
    if not receipt:
        raise _refuse("config/acquisition.yaml#research_ref.prune.receipt is not declared — a prune with nowhere to "
                      "write its receipt is a deletion nobody can audit")
    refs["receipt"] = ROOT / receipt
    refs["in_effect_states"] = states
    return refs


def protection() -> set[str]:
    """Every ref this act may not touch: cited by a decision or by a STANDING verdict (D-3344, BUG-1296)."""
    verdicts = ROOT / str(research_judgement.brief_knobs()["verdicts"])
    return research_judgement.protected_refs(_jsonl(verdicts, "verdict ledger"))


def licence(because: str, states: list[str], flag: str = "--because") -> str:
    """The reason must NAME an in-effect decision; an act with no owner is a favour (R-D410, D-2655).

    `flag` NAMES THE DOOR THE REASON ARRIVED THROUGH (T-342). This function is the ONE reader of "may this act happen
    without the owner", and it now has two callers: a prune (`--because`) and an admission past the store's ceiling
    (`--override`). The refusal has to quote the flag the caller actually typed, or the message sends a person looking
    for a `--because` they never wrote - so the wording is parameterised and the RULE is not.
    """
    named = LICENCE_RE.findall(because or "")
    if not named:
        raise _refuse(flag + " names no decision id (D-nnn) — a prune is a DECLARED ACT, and a reason with no owner "
                      "is a favour (R-D410, D-2655)")
    #: THE TWO SIDES SPELL A STATE DIFFERENTLY, AND THAT WAS A BUG, NOT A STYLE (BUG-1309). The register writes
    #: `state: ACTIVE`; `config/gov_sync.yaml#decision_in_effect_states` declares `[active, ratified]`; and the
    #: comparison here was EXACT — so the one gate that authorises a destructive act refused EVERY real decision, and
    #: its own control never caught it because the control hands in `["ACTIVE"]` by hand. MEASURED 2026-11-06: the live
    #: `--apply` had only ever refused EARLIER (inside the ceiling), so the licence branch had never been reached.
    #: The declared norm is `gov_sync.py`'s own: `str(s).strip().upper()`. Case-folding here rather than in the config
    #: keeps the declaration readable and makes this reader agree with the rail that owns the vocabulary.
    wanted = {str(state).strip().upper() for state in states}
    document = yaml.safe_load(DECISIONS.read_text(encoding="utf-8")) or {}
    body = document.get("decisions") if isinstance(document, dict) else document
    by_id = {str(record.get("id")): record for record in body or [] if isinstance(record, dict)}
    for did in named:
        record = by_id.get(did)
        if record is None:
            raise _refuse(flag + " names " + did + ", which is not in the register — a licence citing nothing is "
                          "not a licence")
        state = str(record.get("state") or "")
        if state.strip().upper() not in wanted:
            raise _refuse(flag + " names " + did + " whose state is " + repr(state) + ", not one of " + str(states)
                          + " — a retired decision cannot authorise an act")
    return named[0]


def plan_reading() -> dict[str, Any]:
    """The one plan, with the numbers the reading prints and the act executes."""
    protected = protection()
    plan = prune_plan(protected)
    plan["store"] = str(store_dir().relative_to(ROOT)) if store_dir().is_relative_to(ROOT) else str(store_dir())
    plan["index_rows"] = len(load_index())
    plan["bodies_on_disk"] = len(held_bytes())
    return plan


def apply_plan(plan: dict[str, Any], because: str, limit: int | None = None) -> dict[str, Any]:
    """Delete the planned BODIES through R-D410's path, recording every outcome in the receipt's own words."""
    entries = list(plan["entries"])
    if limit is not None:
        entries = entries[: int(limit)]
    root = store_dir()
    rows: list[dict[str, Any]] = []
    stopped = ""
    for entry in entries:
        body = root / str(entry["ref"]) / "body"
        if not body.exists():
            rows.append(dict(entry) | {"outcome": "already_pruned"})
            continue
        try:
            safe_delete.backup_then_delete(body, reason="declared retention ceiling: " + because, no_confirm=True)
        except SystemExit as refusal:  # safe_delete refuses by exiting; that is a REFUSAL, not a prune
            rows.append(dict(entry) | {"outcome": "refused", "why": "safe_delete exit " + str(refusal.code)})
            stopped = ("the delete rail refused " + str(body) + " — nothing further was deleted, because an unsafe "
                       "store is not a reason to keep deleting")
            break
        rows.append(dict(entry) | {"outcome": "pruned" if not body.exists() else "SURVIVED"})
        if body.exists():
            stopped = str(body) + " still exists after its delete — the mechanism did not do what it recorded"
            break
    after = prune_plan(protection())
    return {
        "schema_version": SCHEMA_VERSION,
        "gen_model": GEN_MODEL,
        "act": "research_prune",
        "pipeline_commit": get_git_commit(),
        "pruned_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "because": because,
        "rows": rows,
        "stopped": stopped,
        "bytes_before": plan["total_bytes"],
        "bytes_after": after["total_bytes"],
        "freed_bytes": plan["total_bytes"] - after["total_bytes"],
        "still_over": bool(after["problems"]),
    }


def render(reading: dict[str, Any]) -> None:
    """The human voice: what the ceiling says, what would go, and whose act it is."""
    print("store " + str(reading["store"]) + ": " + str(reading["refs"]) + " ref(s), " + str(reading["bodies"])
          + " with a body, " + str(reading["total_bytes"]) + " B of " + str(reading["max_body_bytes"])
          + " B declared; ceiling " + str(reading["max_refs"]) + " ref(s); " + str(reading["protected"])
          + " protected ref(s)")
    for problem in reading["problems"]:
        print("OVER-CEILING " + problem)
    if reading.get("refusal"):
        print("REFUSED " + reading["refusal"])
    for entry in reading["entries"]:
        print("  PRUNE " + entry["ref"] + " (" + str(entry["bytes"]) + " B, fetched " + (entry["fetched_at"] or "?")
              + ")  " + (entry["url"] or "")[:90])
    if reading["entries"]:
        print("plan frees " + str(reading["freed_bytes"]) + " B in " + str(len(reading["entries"]))
              + " body(ies); nothing was deleted — `--apply --because <D-id>` is the act")
    if not reading["problems"]:
        print("inside the declared ceiling: nothing to prune, and nothing was touched")


def selftest() -> int:
    """Known-answer controls that need no store: the licence rules and the plan arithmetic on fixture inputs."""
    from scripts.lib import research_refs

    checks = 0
    original = (research_refs.settings, research_refs.load_index, research_refs.held_bytes)
    try:
        states = ["ACTIVE"]
        research_refs.settings = lambda: {"max_body_bytes": 100, "max_refs": 50, "prune_order": "oldest_first"}
        research_refs.load_index = lambda path=None: [
            {"ref": "a" * 64, "url": "u-a", "fetched_at": "2026-01-01T00:00:00Z"},
            {"ref": "b" * 64, "url": "u-b", "fetched_at": "2026-02-01T00:00:00Z"},
        ]
        research_refs.held_bytes = lambda: {"a" * 64: 60, "b" * 64: 60}
        plan = research_refs.prune_plan(set())
        assert [entry["ref"][0] for entry in plan["entries"]] == ["a"], plan
        assert plan["freed_bytes"] == 60 and plan["problems"], plan
        checks += 1
        print("  ok   the oldest body goes first and the plan stops as soon as the ceiling is met")
        plan = research_refs.prune_plan({"a" * 64, "b" * 64})
        assert plan["entries"] == [] and plan["refusal"], plan
        checks += 1
        print("  ok   every body protected -> NO PRUNABLE REF, and the citation rule wins")
        research_refs.settings = lambda: {"max_body_bytes": 10_000, "max_refs": 1, "prune_order": "oldest_first"}
        plan = research_refs.prune_plan(set())
        assert plan["entries"] == [], plan
        assert any("NO PRUNE CAN LOWER A ROW COUNT" in problem for problem in plan["problems"]), plan
        checks += 1
        print("  ok   a REF-count breach plans NOTHING (rows are citations) and names the owner's remedy")
    finally:
        research_refs.settings, research_refs.load_index, research_refs.held_bytes = original
    for because, expected in (("no id here", "names no decision id"), ("D-9999 because", "not in the register"),
                              ("D-2978 because", "not one of")):
        try:
            licence(because, states)
        except AcquisitionError as refusal:
            assert expected in str(refusal), (because, str(refusal))
            checks += 1
        else:  # pragma: no cover - a control that cannot be seen to fire is a comment
            print("  FAIL the licence accepted " + repr(because))
            return 1
    print("  ok   the licence refuses a reason with no id, an unknown id, and an id that is not in effect")
    print("ok research_prune selftest: " + str(checks) + " control(s) passed")
    return 0


def main(argv: list[str] | None = None) -> int:
    """CLI: --plan (default, read-only), --apply (gated twice), --selftest."""
    parser = argparse.ArgumentParser(description="drop research store BODIES to meet a declared ceiling (T-339)")
    parser.add_argument("--plan", action="store_true", help="print the plan and delete nothing (the default)")
    parser.add_argument("--apply", action="store_true", help="drop the planned bodies (needs --because <D-id>)")
    parser.add_argument("--because", default="", help="the in-effect decision that authorises this prune")
    parser.add_argument("--limit", type=int, default=None, help="prune at most N bodies in this act")
    parser.add_argument("--json", action="store_true", help="machine voice")
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args(argv)
    if args.selftest:
        return selftest()
    try:
        declared = knobs()
        plan = plan_reading()
        if not args.apply:
            if args.json:
                print(json.dumps(plan, indent=2, sort_keys=True))
            else:
                render(plan)
            return 2 if plan["problems"] else 0
        if not plan["problems"]:
            raise _refuse("the store is INSIDE its declared ceiling (" + str(plan["total_bytes"]) + " B of "
                          + str(plan["max_body_bytes"]) + " B) — a prune inside the budget destroys evidence to "
                          "satisfy nobody")
        if plan["refusal"] or not plan["entries"]:
            render(plan)
            print("REFUSED: nothing is prunable — the ceiling and the citation rule disagree and the citation rule "
                  "wins (D-3324). This is an owner's decision: raise the ceiling or accept the size.")
            return 2
        licence_id = licence(args.because, list(declared["in_effect_states"]))
        reading = apply_plan(plan, because=args.because.strip(), limit=args.limit)
        write_guard.append_lines(declared["receipt"], [json.dumps(reading, sort_keys=True)], writer=WRITER)
        if args.json:
            print(json.dumps(reading, indent=2, sort_keys=True))
        else:
            for row in reading["rows"]:
                print("  " + str(row["outcome"]).upper() + " " + row["ref"] + " (" + str(row["bytes"]) + " B)")
            print("freed " + str(reading["freed_bytes"]) + " B under licence " + licence_id + "; bodies now "
                  + str(reading["bytes_after"]) + " B of " + str(plan["max_body_bytes"]) + " B")
            if reading["stopped"]:
                print("STOPPED " + reading["stopped"])
        return 0 if not reading["stopped"] else 1
    except AcquisitionError as refusal:
        print("REFUSED: " + str(refusal))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
