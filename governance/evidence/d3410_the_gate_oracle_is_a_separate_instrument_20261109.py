"""d3410_the_gate_oracle_is_a_separate_instrument_20261109.py — mint D-3410.

ONE WRITE: config/decisions.yaml gains D-3410.

Why the reader for a gate's two machine-checkable claims could NOT go where T-366 said it would, and why the
deviation is stronger than the instruction.

Run: python3 governance/evidence/d3410_the_gate_oracle_is_a_separate_instrument_20261109.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, ".")

import yaml  # noqa: E402

from scripts.lib.write_guard import OWNED_ANY, canonical_text, write_document  # noqa: E402

WRITER = "governance/evidence/d3410_the_gate_oracle_is_a_separate_instrument_20261109.py"

REC = {
    "id": "D-3410",
    "date": "2026-11-09",
    "state": "ACTIVE",
    "category": "GATE INTEGRITY / INSTRUMENT PLACEMENT / PURITY / BUG-1363 / T-366 / D-2985 / D-3034 / D-3409 / D-3407",
    "title": (
        "A GATE'S TWO MACHINE-CHECKABLE CLAIMS GET A READER — and the reader lives in its OWN rail, because the "
        "register's oracle is PURE and an existence test is I/O; three findings, two of which are faults and one "
        "of which must never be"
    ),
    "bugs": ["BUG-1363"],
    "related": ["D-2985", "D-3034", "D-3407", "D-3409", "T-366", "T-359", "T-362", "T-364"],
    "files": [
        "scripts/check_gate_oracle.py",
        "justfile",
        "config/task_register.yaml",
        "scripts/gov_sync.py",
    ],
    "decision": (
        "1. THE FOUR INSTANCES THIS CLOSES, NAMED ONCE. (i) T-362's gate named `python3 scripts/bench_preflight.py` "
        "while the tool is `tools/bench_preflight.py`; (ii) T-364's gate priced `delete oldest five` ABOVE what "
        "`keep three` frees, inverting a monotone ladder; (iii) T-364's gate counted '37 snapshots across the two "
        "homes' where the population was 186 files across six (D-3407); (iv) `config/retention.yaml` carried a disk "
        "floor of 150 where the host declares 15, inside the block whose own comment forbade copying a floor "
        "(D-3409). Four shapes, one cause: a NUMBER or a COMMAND inside a declaration, with no instrument comparing "
        "it to its source. All four were found by a human re-reading, which is the definition of a defect class "
        "that has no rail.\n"
        "2. WHY THE READER IS NOT WHERE T-366 SAID IT WOULD BE, AND WHY THAT IS THE STRONGER ANSWER. T-366 asked "
        "for the rules to be declared fault CODES in `gov_sync.task_faults_coded`. That oracle's own contract is "
        "PURE - 'no I/O, so the oracle is testable' - and every one of its known-answer controls builds synthetic "
        "rows with invented paths. An existence test is I/O. Wiring it in would have made the pure oracle impure "
        "AND false-faulted every fixture, i.e. the fix would have broken the instrument it was meant to protect. "
        "So the codes live in a NEW rail's own declared catalogue (`scripts/check_gate_oracle.py`), which keeps the "
        "discipline T-366 actually wanted - declared codes, never prose, so an exemption can name one fault on one "
        "row - while the oracle stays pure. This is a deviation from the LETTER of a gate in service of its "
        "INTENT, recorded rather than silently taken (D-3038: quote the superseded wording, do not delete it).\n"
        "3. THREE FINDINGS, AND ONE OF THEM MUST NEVER BE A FAULT. `gate_command_mispathed` is a FAULT: a path the "
        "gate would run does not exist but a file with the SAME BASENAME does elsewhere, so the tool is real and "
        "the path is wrong - correcting it is always right, and this is instance (i) exactly. "
        "`gate_literal_unreceipted` is a FAULT: a size or money literal with no receipt path in the row's own "
        "evidence, i.e. a price a reader must simply trust. `gate_command_absent` is a NOTE and NEVER a fault: "
        "nothing by that basename exists anywhere in the tree, which is what CREATING a tool looks like - T-359's "
        "gate says so in words ('which does not exist yet - so run it now and READ THE RED'). A rail that faults a "
        "row for naming its own deliverable would teach the next author to stop naming it, and the gate would go "
        "quiet instead of going right.\n"
        "4. SCOPE IS PART OF THE RULE: LIVE ROWS ONLY. A `done` row's gate is HISTORY, not an instruction, and this "
        "tree has NO route to amend a closed row's prose (BUG-1363) - so including closed rows would make the rail "
        "permanently red for facts nobody may now correct. That is the same failure the shrink-only ceiling exists "
        "to prevent (T-353), applied at the moment the rail is born instead of after it has already cried.\n"
        "5. THE MEASURED BLAST RADIUS, TAKEN BEFORE THE RAIL WAS WIRED ANYWHERE. 78 live rows of 183; 6,329 "
        "command basenames indexed; RESULT: 0 faults and exactly 1 note (T-359, whose gate names the script it "
        "exists to create). That reading is why this could be added without a grandfather pin: a rail that arrives "
        "already red is a rail that gets muted in a week. `--selftest` = 9/9 known answers, including the two "
        "historical instances as controls, the mispath/absent distinction, the receipt rule in both directions, the "
        "done-row exclusion, and the `-m`/`-c` extractor control.\n"
        "6. WHAT THIS DOES NOT DO. It is not in the commit rails yet: the pre-commit hook lives in the git dir "
        "outside the synced tree, and adding a seventh rail is a change to an enforcement surface that deserves "
        "its own reading (T-367). It does not retro-edit any gate (T-366's own NOT-IN-SCOPE). And it cannot check "
        "the two claims that are not machine-checkable - whether a price is the RIGHT price (instance ii was a "
        "monotonicity error, which needs a ladder, not a path) or whether a denominator is the right population "
        "(instance iii needed D-3407). A rail catches spelling; arithmetic still needs a measurement."
    ),
    "evidence": (
        "BUILT 2026-11-09: `scripts/check_gate_oracle.py` (205 lines, ruff clean), `--selftest` 9/9 known answers; "
        "live run over config/task_register.yaml = 78 live rows of 183, 6,329 basenames indexed, 0 faults, 1 note "
        "(T-359 / `gate_command_absent`), exit 0. Recipe `just gate-oracle` added beside `reclaim-audit` and "
        "deliberately NOT in the health boot chain (it indexes the tree). Codes declared: gate_command_mispathed, "
        "gate_command_absent, gate_literal_unreceipted. Blast radius measured BEFORE wiring, per D-3036's red-loop "
        "order: 1 candidate finding in 78 live rows, and it is the exempt class."
    ),
    "rationale": (
        "The narrow alternative was to obey T-366's letter, add two codes to `gov_sync.task_faults_coded`, and "
        "watch 40-odd fixtures and every synthetic control start faulting on invented paths. The wider cost of not "
        "building this at all is the one this week already paid four times: a declaration contains the only reading "
        "anyone will ever take of what a task requires, and until now nothing compared it to the tree. The "
        "placement matters as much as the check - an instrument put where it cannot be tested becomes a rule people "
        "route around, and the tree has enough of those already."
    ),
}


def mint() -> int:
    """Append D-3410 through the guarded writer, refusing a duplicate or a non-canonical HEAD."""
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
