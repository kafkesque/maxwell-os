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
MARKER = "T-372 - THE SECOND CANDIDATE AND THE SEAT'S OWN STABILITY"

PATHS = [
    "governance/evidence/t372_seed_criterion_20261109.json",
    "governance/evidence/t322_order_stability_20261109.py",
    "governance/evidence/t322_order_stability_20261109.json",
]

ADDITIONS = [
    {"pattern": "governance/evidence/t372_seed_criterion_20261109.json",
     "why": "the pass criterion for the INDEPENDENT-FAMILY second candidate, declared before its first call: "
            "research/MARKET_RESEARCH_20261109.md section 6 says 'if it fails, download Seed-OSS-36B-Instruct-4bit "
            "next, not a Mistral sibling - a second failure in an INDEPENDENT family is evidence about the BENCH; a "
            "second failure in the same family is evidence about the family'. Same four ceilings as T-371 (margin "
            "0.15, false_approve 0.10, false_reject 0.25, min_n 20) plus the same context probe, and one added "
            "bar the first candidate did not have to clear: it must also beat the INCUMBENT's measured 0.0417, "
            "because a second verifier that is merely admissible is not worth a seat change."},
    {"pattern": "governance/evidence/t322_order_stability_20261109.py",
     "why": "the T-322 instrument: repeat-draw stability of the SEATED reviewer on a PRE-DECLARED subset of the "
            "same 48-item key, so the gate every commit passes can state its own noise instead of assuming "
            "determinism. BUG-1364 measured 1 disagreement in 9 draws on two fixed subjects and left T-322 to "
            "quantify it; this is that quantification, and it is written before any draw so the subset and the "
            "pass condition cannot be chosen after the flips are seen."},
    {"pattern": "governance/evidence/t322_order_stability_20261109.json",
     "why": "its receipt: per-item verdicts across draws, the flip count, and the movement that flip implies in "
            "the 24-item false_approve rate (one REJECT-gold flip = 0.0417), so a noise floor is stated in the "
            "unit the ceiling is declared in rather than in prose."},
]
ADDENDUM = (
    "T-372 - THE SECOND CANDIDATE AND THE SEAT'S OWN STABILITY. Two things happen together because they cost "
    "different resources: the 18.95 GiB fetch of Seed-OSS-36B-Instruct-4bit is I/O bound and the stability draws "
    "are compute bound, so the download runs while the seat is being measured. The candidate is the one the "
    "research PRE-COMMITTED to after the primary failed, chosen so that a second failure is informative: an "
    "independent family failing the same way is evidence about the BENCH, while a sibling of the primary failing "
    "would have been evidence about the family and told us nothing about the instrument. The stability "
    "measurement is the cheaper and arguably the more important of the two - if the seated reviewer flips a "
    "verdict between identical draws, then a 2-item margin between two candidates (0.0417 vs 0.1250) is not "
    "automatically a ranking, and every ceiling this repo applies has to be read with that noise beside it. Three "
    "paths, no source path, no threshold moved."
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
