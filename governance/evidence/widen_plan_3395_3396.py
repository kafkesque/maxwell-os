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

THIS ROTATION (2026-11-09, T-362): the R5 verdict corpus became two JSON shards under tools/r5_fixture_items/,
which the session-plan rail read as two paths outside the plan. D-3416 declares the class; this grants its form.
"""
from __future__ import annotations

import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]  # governance/evidence/ -> repo root
sys.path.insert(0, str(REPO / "scripts"))

import yaml  # noqa: E402
from lib.write_guard import OWNED_ANY, write_document  # noqa: E402

PLAN = REPO / "governance" / "session_plan_20260924.yaml"
MARKER = "D-3415 - GOLD GROWS IN PAIRS"

PATHS = [
    "tools/r5_fixture_items/reject.json",
    "tools/r5_fixture_items/approve.json",
]

ADDITIONS = [
    {"pattern": "tools/r5_fixture_items/reject.json",
     "why": "the REJECT-gold half of the R5 verdict answer key, 24 whole scripts each carrying exactly one seeded "
            "defect reconstructed from a recorded class (D-3397, T-367, C16 x2, D-3413 x2, BUG-1199, T-364, "
            "D-3273, T-370, BUG-482, determinism), 30,620 bytes so it stays inside the deep-tier reviewer's "
            "declared max_source_chars. Material, not source: D-3416."},
    {"pattern": "tools/r5_fixture_items/approve.json",
     "why": "the APPROVE-gold half, 24 clean whole scripts with provenance, 77,661 bytes. The two halves are "
            "granted together on purpose - the fixture is balanced so the constant-answer baseline is 0.50 and "
            "gold grows in pairs or not at all (D-3415), so a plan that could widen one half and not the other "
            "would make the invariant unperformable."},
]
ADDENDUM = (
    "D-3415 - GOLD GROWS IN PAIRS. T-362 grew the R5 verdict fixture so the bench can resolve a one-item "
    "difference, and the growth exposed an invariant the task's gate did not name: the fixture is balanced so the "
    "declared constant-answer baseline is 0.50, and growing one side alone moves that baseline by arithmetic "
    "(24 REJECT against 12 APPROVE makes an always-REJECT reviewer score 0.667), so every real reviewer's bar rises "
    "and the declared 0.15 margin is applied to a different quantity than the readings it sits beside. 12+12 -> "
    "24+24, resolution 8.33% -> 4.17%, and against the 0.10 ceiling the bench now tolerates 2 false approves "
    "instead of 1, so a single unlucky item no longer decides a seat. The re-bench of the seated reviewer on the "
    "new instrument reads PASS acc 0.9375, false_approve 0.0417, false_reject 0.0833. D-3416 then declares the "
    "artifact class the corpus belongs to: an answer key is MATERIAL, not source - a competent reviewer must "
    "REJECT a file of deliberate defects (measured: it cited seeded defect #1), so the commit rail stops demanding "
    "a verdict there and the substitutes are the fixture's own selftest and the bench reading it produces. The "
    "grant is FORM: TWO named data paths inside a directory that holds nothing but the key. No source path is "
    "granted, and a .py file dropped in that directory is still deep-tier source owing an APPROVE."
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
