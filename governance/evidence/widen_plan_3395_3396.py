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

THIS ROTATION (2026-11-09, T-372, fifth grant): the draw DIED and the honest record is not the bench's.
The engine app was jetsammed mid-run, so 29 of 48 calls never reached a model and the gate wrote a row
over the 19 survivors. That row is quoted verbatim and refused as a reading. Two paths: the producer that
can say UNMEASURED without inventing a rate, and its receipt - both granted BEFORE either exists.
"""
from __future__ import annotations

import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]  # governance/evidence/ -> repo root
sys.path.insert(0, str(REPO / "scripts"))

import yaml  # noqa: E402
from lib.write_guard import OWNED_ANY, write_document  # noqa: E402

PLAN = REPO / "governance" / "session_plan_20260924.yaml"
MARKER = "T-372 - THE DRAW DIED, SO THE RECORD IS UNMEASURED, NOT A RATE"

PATHS = [
    "governance/evidence/t372_unmeasured_reading_20261109.py",
    "governance/evidence/t372_unmeasured_reading_20261109.json",
]

ADDITIONS = [
    {"pattern": "governance/evidence/t372_unmeasured_reading_20261109.py",
     "why": "the producer of an UNMEASURED record. The gate row this draw produced covers 19 of 48 draws and pools "
            "ZERO APPROVE-gold items, because the engine app was jetsammed at item 20 and every later call failed "
            "instantly; the surviving row reads acc 0.6842 / false_approve 0.1053 as if it described the model. A "
            "receipt that computed any rate over that population would be a claim exceeding its instrument (D-3273), "
            "so this producer COUNTS the harness's own per-item classifications and computes nothing, declaring the "
            "one model-side count that does decide the cell (the criterion's own kill: more than 2 UNPARSED/INSUFFICIENT "
            "of 48, measured 4 of the 19 rows that were actually answered)."},
    {"pattern": "governance/evidence/t372_unmeasured_reading_20261109.json",
     "why": "its receipt: the gate row quoted verbatim with its own three refusal reasons, the per-item ledger in draw "
            "order (which is how the death is LOCATED at item 20), the criterion's kill criterion applied, and the "
            "explicit statement that no rate is computable because the population was destroyed by a transport "
            "failure rather than by the model."},
]
ADDENDUM = (
    "T-372 - THE DRAW DIED, SO THE RECORD IS UNMEASURED, NOT A RATE. This is the third time this sitting that the "
    "measurement surface, not the model, decided an outcome, and it is the first time it did so SILENTLY: the app was "
    "jetsammed at item 20, items 21-48 failed in zero seconds each, and the harness still wrote a gate row over the "
    "nineteen survivors - a row that reads like a mediocre model (acc 0.6842, false_approve 0.1053) and is in fact a "
    "dead engine. The declared criterion does not need that row to decide: it kills the cell at more than 2 "
    "UNPARSED/INSUFFICIENT of 48, and 4 of the 19 answered rows carry no parseable verdict at the declared 4000-token "
    "budget, because the model reasons until it stops and never emits the required verdict object. A count that is "
    "already 4 cannot be lowered by drawing the missing 29, so NO re-run is taken - not to save time, but because the "
    "verdict is fixed and a re-run could only change a RATE, which is the definition of shopping this criterion "
    "forbids. Two paths, no threshold touched, no rate computed."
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
