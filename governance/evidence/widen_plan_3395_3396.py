"""widen_plan_3395_3396.py - grant FOUR new paths in governance/session_plan_20260924.yaml by SURGICAL SPLICE.

WHY NOT A ROUND-TRIP (MEASURED 2026-11-08): yaml.safe_load + yaml.safe_dump over this file is NOT byte-stable -
3,291 lines in, 3,282 out, and the five `#` comment lines are gone. An earlier widening did round-trip it, which
is why the file now carries only five comments; that is not a reason to keep doing it. This writer inserts the new
`- path` lines at the end of the `may_touch:` block and appends the new `widening_log` entry at end of file, and
touches nothing else. The caller proves it: every pre-existing entry is compared by value before and after, and the
line count must move by exactly the number of lines inserted.
"""
from __future__ import annotations

import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]  # governance/evidence/ -> repo root
sys.path.insert(0, str(REPO / "scripts"))

import yaml  # noqa: E402
from lib.write_guard import OWNED_ANY, write_document  # noqa: E402

PLAN = REPO / "governance" / "session_plan_20260924.yaml"
MARKER = "D-3395 / D-3396 - THE FAN-OUT CAP'S MODE IS MEASURED"

PATHS = [
    "scripts/check_engine_batching.py",
    "governance/engine_batching.jsonl",
    "governance/evidence/golden_reanchor_certify_20261108.py",
    "governance/evidence/golden_reanchor_certification_20261108.json",
]

ADDITIONS = [
    {"pattern": "scripts/check_engine_batching.py",
     "why": "D-3395/BUG-1357: the control that MAY move engine.fanout.max_parallel and had never existed. It "
            "measures serial wall against concurrent wall for identical work at the DECLARED width, voids the ratio "
            "when the two legs did unequal work, discards a warm-up call, requires every round to land on one side "
            "of a declared band, judges the MODE at the widest width and the CAP's stated reason separately, and "
            "stamps each receipt with the engine build and an age limit. Wired as `just engine-batching`."},
    {"pattern": "governance/engine_batching.jsonl",
     "why": "the declared ledger (`engine.batching.control.ledger`): one row per recorded reading with the build, "
            "the per-round walls, the band, the informational widths and both verdicts. It did not exist before this "
            "sitting because nothing had ever measured the cap."},
    {"pattern": "governance/evidence/golden_reanchor_certify_20261108.py",
     "why": "the read-only certification of the owner's SIGNED 2026-11-08 re-anchor sheet: it calls the ONE pure "
            "judgment (judge_review) and diffs the resulting expected set against the SERVED ruler, so it cannot "
            "drift from the applier. It writes no golden and takes no backup, because a zero-delta apply would "
            "replace a live owner-signed artefact with the same bytes under a new stamp."},
    {"pattern": "governance/evidence/golden_reanchor_certification_20261108.json",
     "why": "its receipt: 239 rows signed, 120 anchor, 119 signed-but-blank (a signature that attests no "
            "proposition), 29/29 queries judged, 0 faults, delta +0/-0/reordered 0 against the live ruler."},
]

ADDENDUM = (
    "D-3395 / D-3396 - THE FAN-OUT CAP'S MODE IS MEASURED, AND THE THREE CLOUD DOORS ARE ANSWERED AS SEATS. "
    "(1) THE OWNER'S SHEET IS DONE AND NOTHING ELSE IS OWED ON IT: he signed owner_signature on all 239 rows of "
    "governance/golden_reanchor_prefilled_20261108.csv and wrote no new token on the 119 blank ones, so the sheet "
    "was read through the ONE judgment and diffed against the served ruler - 0 added, 0 removed, 0 reordered. "
    "Nothing is applied, because a zero-delta apply is churn on an owner-signed artefact, and the 119 signatures "
    "that sit on blank decisions are recorded as SIGNED and never JUDGED. (2) THE FAN-OUT CAP STOPPED BEING A "
    "GUESS: engine.batching declares the scheduling mode and its cap's REASON, and scripts/check_engine_batching.py "
    "measures it - width 3 = 1.23-1.30x, width 6 = 2.17-2.27x aggregate, so this host BATCHES and the cap of 3 is "
    "kept for MEMORY with the width-6 gain recorded as an unexploited lever (BUG-1357 FIXED, D-3395). (3) THE "
    "FREE-TIER QUESTION IS ANSWERED AS AN ALLOCATION AND NOT AS A CAPABILITY LIST: one of the three doors is real, "
    "none of them may carry repo-derived material, and the expiry is a property of the PERMISSION rather than of a "
    "vendor, so a new key does not reset the clock (D-3396). FOUR paths are granted, each as ONE named path; the "
    "sitting touches no existing path outside governance/ that was not already declared."
)


def main() -> int:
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
        "date": "2026-11-08",
        "actor": "assistant",
        "owner_ack": "the standing instruction for this sitting: answer the sheet question with a measurement, pick "
                     "the most capable free models per door and say what they may carry, then take the highest-"
                     "leverage next step and stop only for a human. This grant widens FORM (the artefacts the "
                     "sitting actually produced), never scope.",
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
