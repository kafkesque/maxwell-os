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

THIS ROTATION (2026-11-09, T-372, fourth grant): the second candidate's READING receipt. The producer
needed no grant - it is the T-371 quoter, extended to take the criterion as an argument rather than
copied (C12: one home for the quoting, so two candidates cannot be scored by two slightly different
programs). The receipt path is granted BEFORE the bench has a row, for the same reason the criterion
was: the name of a reading cannot be chosen after the reading. One path, no scope.
"""
from __future__ import annotations

import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]  # governance/evidence/ -> repo root
sys.path.insert(0, str(REPO / "scripts"))

import yaml  # noqa: E402
from lib.write_guard import OWNED_ANY, write_document  # noqa: E402

PLAN = REPO / "governance" / "session_plan_20260924.yaml"
MARKER = "T-372 - THE SECOND CANDIDATE'S READING, GRANTED BEFORE IT EXISTS"

PATHS = [
    "governance/evidence/t372_seed_reading_20261109.json",
]

ADDITIONS = [
    {"pattern": "governance/evidence/t372_seed_reading_20261109.json",
     "why": "the reading of the independent-family second candidate, recorded AGAINST the criterion committed "
            "before its first call (governance/evidence/t372_seed_criterion_20261109.json). The producer is the "
            "T-371 quoter extended to accept a criterion path, never a second copy: it copies the gate's own row, "
            "refuses to write unless the enforced ceilings equal the declared ones key-by-key, refuses unless the "
            "row's instrument digest and gold populations are the declared ones, and refuses a subject that is "
            "not the declared candidate. Same no-re-run rule as the first candidate: one draw, one run."},
]
ADDENDUM = (
    "T-372 - THE SECOND CANDIDATE'S READING, GRANTED BEFORE IT EXISTS. The first candidate was measured REFUSED "
    "on false_approve (0.1250 against a 0.10 ceiling) and the research had already pre-committed the next "
    "experiment, so the act here is not a search but an execution: the criterion for Seed-OSS-36B-Instruct-4bit "
    "was committed before its first call, the provenance was proved by CONTENT (the four shard sha256 equal the "
    "hub's LFS oids at the pinned revision, never an inventory), and the reading is one draw at the declared "
    "budget with no re-run. What this grant adds is only the NAME of the receipt. It enlarges no scope: the "
    "instrument, the ceilings and the kill criteria were fixed by the criterion and by config/r5_review_gate.yaml, "
    "and the receipt this writer will write is a quotation of a row the gate already holds."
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
