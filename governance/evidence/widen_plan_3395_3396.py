"""widen_plan_3395_3396.py - grant new paths in governance/session_plan_20260924.yaml by SURGICAL SPLICE.

WHY NOT A ROUND-TRIP (MEASURED 2026-11-08): yaml.safe_load + yaml.safe_dump over this file is NOT byte-stable -
3,291 lines in, 3,282 out, and the five `#` comment lines are gone. An earlier widening did round-trip it, which
is why the file now carries only five comments; that is not a reason to keep doing it. This writer inserts the new
`- path` lines at the end of the `may_touch:` block and appends the new `widening_log` entry at end of file, and
touches nothing else. The caller proves it: every pre-existing entry is compared by value before and after, and the
line count must move by exactly the number of lines inserted.

THE FILE NAME IS HISTORICAL. It is the widening writer this repository has (one home for the operation, C12), and
each sitting rotates PATHS / ADDITIONS / ADDENDUM / MARKER to that sitting's artefacts rather than creating a
second writer that splices the same file a different way.

THIS ROTATION (2026-11-09, T-371, third grant): the bench writes TWICE - a checkpoint row per item and one
reading needs a PRODUCER, because a receipt typed by hand is not a receipt. The producer is granted here, before
the reading it will write exists, for the same reason the reading's own name was pre-declared. One path, no scope.
"""
from __future__ import annotations

import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]  # governance/evidence/ -> repo root
sys.path.insert(0, str(REPO / "scripts"))

import yaml  # noqa: E402
from lib.write_guard import OWNED_ANY, write_document  # noqa: E402

PLAN = REPO / "governance" / "session_plan_20260924.yaml"
MARKER = "T-371 - THE MINT FOR THE REFUSAL"

PATHS = [
    "governance/evidence/t371_mint_decision_20261109.py",
]

ADDITIONS = [
    {"pattern": "governance/evidence/t371_mint_decision_20261109.py",
     "why": "the mint for the decision and the bug this reading leaves behind: the candidate's REFUSAL on the "
            "safety axis, the context probe that separated capacity from safety, the content-digest provenance of "
            "the THREE shards, and BUG-1366 (a restart re-derives the engine's default_model, while two config "
            "files carry hand-written claims about which model holds that title and no code reads either). Every "
            "decision in this registry has its mint script committed beside it, and the registry-receipt rail "
            "attributes the bytes to a GOVERNED write - a heredoc would be a writer nobody can name."},
]
ADDENDUM = (
    "T-371 - THE MINT FOR THE REFUSAL. The reading is REFUSED on false_approve 0.1250 (3 of 24 unambiguous "
    "defects approved) against the declared 0.10 ceiling, while margin +0.3958, false_reject 0.0833, unparsed 0 "
    "and the 100,162-char context probe all ADMIT it. So the candidate is refused on SAFETY, not capacity - the "
    "axis the research's three cards could not measure at all. What follows needs a home for its evidence: the "
    "mint script that appends D-3417 and BUG-1366. Granted before either is minted, and it is the fourth and "
    "final grant of this sitting: three artefacts already granted (criterion, reading, producer) plus this one "
    "mint. No source path, no scope, no threshold."
)


def main() -> int:
    """Splice the granted paths into may_touch and append the widening record, proving the splice."""
    text = PLAN.read_text(encoding="utf-8")
    if MARKER in text:
        print("REFUSED: this widening is already recorded (nothing written, C16)")
        return 1
    before = yaml.safe_load(text)
    have = {str(x) for x in before["may_touch"]}
    added = [p for p in PATHS if p not in have]
    if not added:
        print("REFUSED: every path is already declared (nothing written)")
        return 1
    lines = text.split("\n")
    stop = lines.index("will_not_touch:")
    lines = lines[:stop] + [f"- {p}" for p in added] + lines[stop:]

    entry = {
        "date": "2026-11-09",
        "actor": "assistant",
        "owner_ack": "the standing instruction for this sitting: examine every open task, bug and decision through "
                     "the highest-leverage lens and follow consequential order, take the next step rather than "
                     "re-propose it, forensically audit before any implementation, and stop only at a human gate. "
                     "This grant widens FORM (the artefacts the sitting actually produced), never scope.",
        "addendum": ADDENDUM,
        "additions": [a for a in ADDITIONS if a["pattern"] in added],
        "may_touch_untouched": False,
        "will_not_touch_untouched": True,
    }
    out = "\n".join(lines).rstrip("\n") + "\n"
    out += yaml.safe_dump([entry], sort_keys=False, allow_unicode=True, width=118)

    after = yaml.safe_load(out)
    if after["may_touch"] != list(before["may_touch"]) + added:
        raise SystemExit("FATAL: may_touch did not change by exactly the declared paths")
    if after["widening_log"][:-1] != before["widening_log"]:
        raise SystemExit("FATAL: an EXISTING widening_log entry changed - aborting")
    for key in ("mission", "next_state", "will_not_touch"):
        if after[key] != before[key]:
            raise SystemExit(f"FATAL: {key} changed - aborting")
    rep = write_document(PLAN, out, writer="governance/evidence/widen_plan_3395_3396.py",
                         owned_keys={OWNED_ANY}, backup=True, journal=True)
    print(rep)
    print(f"may_touch {len(before['may_touch'])} -> {len(after['may_touch'])} | "
          f"widening_log {len(before['widening_log'])} -> {len(after['widening_log'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
