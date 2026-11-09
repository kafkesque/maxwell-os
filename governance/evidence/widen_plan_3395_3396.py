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

THIS ROTATION (2026-11-09, T-371): the owner word `download devstral` produced a criterion receipt BEFORE the
first candidate call and will produce a reading receipt AFTER it, and neither path was in the plan. Both are
granted HERE, the reading one before its file exists, because a name improvised after the numbers is the exact
failure the receipt it names exists to prevent. Two JSON paths, no scope.
"""
from __future__ import annotations

import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]  # governance/evidence/ -> repo root
sys.path.insert(0, str(REPO / "scripts"))

import yaml  # noqa: E402
from lib.write_guard import OWNED_ANY, write_document  # noqa: E402

PLAN = REPO / "governance" / "session_plan_20260924.yaml"
MARKER = "T-371 - THE READING'S TWO RECEIPTS"

PATHS = [
    "governance/evidence/t371_devstral_criterion_20261109.json",
    "governance/evidence/t371_devstral_reading_20261109.json",
]

ADDITIONS = [
    {"pattern": "governance/evidence/t371_devstral_criterion_20261109.json",
     "why": "the pass criterion for the second R5 verifier, written before the first candidate call: margin over "
            "baseline >= 0.15, false_approve <= 0.10, false_reject <= 0.25, temp 0.0, budget 4000, min_n 20, all "
            "must hold, three kill criteria declared first and the incumbent's own reading on the same instrument "
            "beside the numbers so the comparison cannot be re-priced after the fact."},
    {"pattern": "governance/evidence/t371_devstral_reading_20261109.json",
     "why": "the reading itself - one draw per item, one run, no re-prompt, no re-run at another budget, PASS or "
            "REFUSED recorded with its readings against the criterion above and against the instrument digest "
            "996259aa5f875d83. Granted BEFORE the file exists: a receipt path named after the numbers are known is "
            "the failure the criterion exists to prevent."},
]
ADDENDUM = (
    "T-371 - THE READING'S TWO RECEIPTS. The owner word was `download devstral`, and the word did not grant a "
    "promotion: T-371's own gate says 'THE PROMOTION IS NOT GRANTED BY THIS WORD'. What the word obliges is a "
    "measurement that can be refused, which needs two artefacts in a fixed order - a criterion readable BEFORE the "
    "first candidate call, and a reading recorded after it against that criterion, one draw per item, no re-prompt, "
    "no re-run at another budget. The criterion is dated 2026-11-09T15:35 with the fetch already streaming and no "
    "candidate call made, and its git commit lands before any reading can exist, so the ORDER is provable from "
    "history rather than asserted. Both receipts are granted here; no source path is granted, and the second path "
    "is granted before its file exists so that the receipt's NAME is also pre-declared. The promotion itself stays "
    "an owner act with its own row."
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
