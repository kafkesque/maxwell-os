"""d3413_the_lane_map_is_a_reading_20261109.py — mint D-3413.

ONE WRITE: config/decisions.yaml gains D-3413.

T-369 asked for the bug lane split as a READING. Building the reader took three falsifications and one
surface correction, and the outcome is not the map anyone expected: the cheapest lane is EMPTY. That is
not a defect in the instrument — it is the instrument working, and it changes what "fast-track" can mean
for this register. This record AMENDS D-3411 clause 3's lane definitions and supersedes nothing else.

Run: python3 governance/evidence/d3413_the_lane_map_is_a_reading_20261109.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, ".")

import yaml  # noqa: E402

from scripts.lib.write_guard import OWNED_ANY, canonical_text, write_document  # noqa: E402

WRITER = "governance/evidence/d3413_the_lane_map_is_a_reading_20261109.py"

REC = {
    "id": "D-3413",
    "date": "2026-11-09",
    "state": "ACTIVE",
    "category": "TRIAGE LANES / INSTRUMENT DESIGN / D-3411 AMENDMENT / D-3273 / BUG-588 / T-369",
    "title": (
        "THE LANE MAP IS A READING — three of its predicates had to be falsified before it could be trusted, "
        "and the result empties the cheapest lane: this register is mostly work, not bookkeeping"
    ),
    "bugs": ["BUG-482", "BUG-1363"],
    "related": ["D-3411", "D-3273", "D-3406", "D-3397", "T-369", "T-359"],
    "files": [
        "scripts/check_bug_lanes.py",
        "governance/evidence/bug_lanes_20261109.json",
        "governance/bug_status.json",
        "governance/buglog.md",
        "config/decisions.yaml",
    ],
    "decision": (
        "1. THE MAP EXISTS AND IT SUMS, WHICH IS ALL A PARTITION HAS TO DO. `python3 scripts/check_bug_lanes.py "
        "--receipt` reads the open id set from governance/bug_status.json (never a second copy) and partitions "
        "it, first match winning, with 15/15 known-answer controls: L1_receipt 0, L2_rail 43, L3_class 47, "
        "L4_work 142, unplaced 70, summing to the census open_n of 302 in 4.4 s with zero model calls. The "
        "receipt is governance/evidence/bug_lanes_20261109.json and carries a per-row DECLARED CODE plus the "
        "surface that placed it, so a reader can contradict one code instead of re-reading a paragraph.\n"
        "2. THREE PREDICATES WERE BUILT, RUN AND FALSIFIED, AND EACH FALSIFICATION IS PUBLISHED RATHER THAN "
        "DELETED. (a) 'the text names a commit that resolves' placed 16 rows; all 16 are FOUND-AT markers - a "
        "commit in a bug body says WHERE the bug was observed ('measured at head 784d3d3', 'tree clean at "
        "b6f0bd1', 'the commit that carried those bytes is 5018564'), never WHERE it was fixed. A sha answers "
        "WHERE; L1 asks WHETHER. (b) 'the text names an existing receipt under governance/evidence/' placed 6 "
        "rows and 6 of 6 named the receipt that FOUND the bug - a population audit, a review, a reclaim "
        "receipt. A receipt that opens a row is not a receipt that closes it. (c) matching a bug id ANYWHERE "
        "in an ACTIVE decision's text placed 68 rows, and every sampled non-declaration was a MENTION: 'a "
        "BUG-391 class error', a list member, or the row a paragraph was arguing about. MENTION IS NOT "
        "REMEDY, so L3 now reads the decision's own `bugs` cell - the only cell that declares what a decision "
        "is ABOUT - and the lane fell from 68 to 47 by exactly the decisions that merely talked.\n"
        "3. L1_receipt IS HEREBY DECLARED NOT MACHINE-ASSIGNABLE, AND THIS AMENDS D-3411 CLAUSE 3 RATHER THAN "
        "SUPERSEDING IT. Whether a landed fix's symptom still reproduces is an EXECUTION, not a text read, so "
        "no register-side predicate can decide the lane; its 22 candidates are REPORTED with the marker that "
        "made them candidates, never assigned. The consequence must be stated because it inverts the "
        "expectation the lane map was built to confirm: D-3411 called L1 'the only lane a delegate may run "
        "unattended', and that lane is EMPTY. The unassisted fast-track therefore reduces to L2's 43 runs - "
        "where the act is to run an instrument that exists and read its verdict - and NOT to a closure sweep.\n"
        "4. THE RECORD OUTRANKS THE SUMMARY, MEASURED. The first run read each bug's census TITLE and reported "
        "204 of 302 unplaced. A pass over the bug's own buglog block found an EXISTING path or recipe in 134 "
        "of those 204, so the predicates now read the block and fall back to the title, and each row records "
        "which surface placed it (body | title). A summary is a pointer to a record: treating its silence as "
        "the world's silence is D-3273 one instrument over, and it nearly shipped a map claiming two thirds "
        "of the register was unroutable.\n"
        "5. WHAT THE NUMBERS SAY ABOUT THE FAST-TRACK, STATED BEFORE ANYONE PLANS AROUND THEM. 212 of 302 "
        "open rows are L4 work or unplaceable prose, i.e. rows that need a sitting or a re-reading and are "
        "exactly the population D-3401 forbids inventing close conditions for. 43 are existing instruments to "
        "run. 47 are class remedies already written. So the honest expectation of a fast-track on THIS "
        "register is: roughly ninety rows addressable by instrument, and a hard core that no lane map can "
        "shrink. A future plan that promises otherwise is reading the map as a plan instead of as a "
        "measurement.\n"
        "6. WHAT THIS RECORD DOES NOT DO. It does not close a bug, reassign a severity, author a close "
        "condition, or claim any lane is finished. It does not restate D-3411's lane list, D-3406's classes, "
        "D-3273's two-instrument rule or D-3397's quoting rule - it names them and amends exactly one clause. "
        "It does not widen the ladder, touch the free tier, or speak for T-359, whose subject (row-level "
        "decidability) remains a different question from lane assignment."
    ),
    "evidence": (
        "ACT 2026-11-09: scripts/check_bug_lanes.py created (ruff clean, 15/15 selftest), run with --receipt "
        "4.4 s; T-369 closed by the same run. FALSIFICATION READINGS, all taken from the tree and not "
        "asserted: 16 of 16 commit-sha placements were found-at markers and all 16 shas are ancestors of "
        "HEAD, which is exactly why 'resolves' never implied 'landed'; 6 of 6 receipt-path placements named a "
        "finding receipt; 4 of 4 sampled loose L3 placements were mentions. SURFACE READING: titles-only left "
        "204 unplaced, the body pass placed 134 of those 204, final unplaced 70 of 302. NO NETWORK AND NO "
        "MODEL CALL was made for any of it - the instrument is deterministic and re-runnable, and the JSON it "
        "writes is byte-stable."
    ),
    "rationale": (
        "The alternative was to ship the first map: 87 class, 11 work, 204 unplaced, with an L1 lane of 22 "
        "rows that a delegate could have started closing unattended the same hour. Every one of those numbers "
        "was an artefact of the weakest evidence available - a mentions scan, a title-only surface, and a "
        "marker that answers WHERE. The three falsifications cost about an hour and removed the only lane in "
        "this system where a wrong act is silent, which is the same trade D-3410 made when it refused to put "
        "an existence test inside a declared-pure oracle. The uncomfortable result is kept: the fast-track "
        "buys 90 rows of instrument work, not 302, and the remaining core is the part that was always going "
        "to need a person."
    ),
}


def mint() -> int:
    """Append D-3413 through the guarded writer, refusing a duplicate or a non-canonical HEAD."""
    P = Path("config/decisions.yaml")
    raw = P.read_text(encoding="utf-8")
    if canonical_text(yaml.safe_load(raw)) != raw:
        raise SystemExit(
            "FATAL: HEAD's registry is not its own canonical rendering - re-render BEFORE minting"
        )
    doc = yaml.safe_load(raw)
    if any(d["id"] == REC["id"] for d in doc["decisions"]):
        raise SystemExit(
            f"FATAL: {REC['id']} already exists - minting twice would be a duplicate identity"
        )
    before = len(doc["decisions"])
    doc["decisions"].append(REC)
    rep = write_document(P, canonical_text(doc), writer=WRITER, owned_keys={OWNED_ANY}, backup=True)
    print(
        f"registry: {before} -> {len(doc['decisions'])} {rep.mode} pre={rep.pre_sha16} post={rep.post_sha16}"
    )
    landed = yaml.safe_load(P.read_text(encoding="utf-8"))["decisions"]
    if landed[-1]["id"] != REC["id"]:
        raise SystemExit(f"REFUSED: the registry did not read back with {REC['id']} last")
    return len(landed)


if __name__ == "__main__":
    print(f"done: registry {mint()} decisions, last {REC['id']}")
