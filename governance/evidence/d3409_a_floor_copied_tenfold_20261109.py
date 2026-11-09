"""d3409_a_floor_copied_tenfold_20261109.py — mint D-3409, the correction that D-3407 clause 6 owed.

ONE WRITE: config/decisions.yaml gains D-3409.

WHY A CORRECTION RECORD AND NOT AN EDIT. `config/decisions.yaml` is append-only; a minted record is not rewritten,
it is superseded by a later one that NAMES what it withdraws. That is the only route in this tree that keeps the
old claim readable next to its correction, which is the whole reason the registry is append-only in the first
place.

Run: python3 governance/evidence/d3409_a_floor_copied_tenfold_20261109.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, ".")

import yaml  # noqa: E402

from scripts.lib.write_guard import OWNED_ANY, canonical_text, write_document  # noqa: E402

WRITER = "governance/evidence/d3409_a_floor_copied_tenfold_20261109.py"

REC = {
    "id": "D-3409",
    "date": "2026-11-09",
    "state": "ACTIVE",
    "category": "CORRECTION / DECLARATION DRIFT / DISK FLOOR / INSTRUMENT CHOICE / D-3407 / D-3399 / BUG-1363 / BUG-1315",
    "title": (
        "THE FLOOR WAS COPIED TENFOLD WRONG INTO THE FILE THAT FORBADE COPYING IT — D-3407 clause 6 is WITHDRAWN; "
        "the reclaim was right for the reason that survives, which was never disk pressure"
    ),
    "bugs": ["BUG-1363", "BUG-1315"],
    "related": ["D-3407", "D-3406", "D-3399", "D-3408", "T-366"],
    "files": ["config/retention.yaml", "scripts/reclaim_audit.py", "config/bench_preflight.yaml"],
    "decision": (
        "1. THE ERROR, NAMED PLAINLY. `config/retention.yaml` carried `disk_floor.report_below_gib: 150` together "
        "with a comment saying a floor copied into config 'is a number that goes stale in silence'. The host's ONE "
        "declared free-space floor is `config/bench_preflight.yaml#environment.bench_min_free_gb: 15`, and that "
        "file's own comment records a reader that once asked for a renamed key and raised before measuring "
        "anything (BUG-1315). So the number was wrong by 10x, and the sentence forbidding it was in the same "
        "block. It shipped into a receipt (`reclaim_audit_20261109.json`: '107.1 GiB free (floor 150)') and into "
        "D-3407 clause 6, which then argued that the tree's releasable bytes could not reach the floor and that "
        "the floor ought to be restated as a repo budget.\n"
        "2. THE CORRECTED READING. The floor is 15 GiB. Free space was 107.1 GiB before the T-364 act and 129.1 "
        "GiB after it: the tree stands 8.6x ABOVE its floor, not 43 GiB below it. NOTHING IS OWED ON THE FLOOR. "
        "D-3407 clause 6 is WITHDRAWN in full - both the shortfall and the remedy - and no future reader should "
        "act on either.\n"
        "3. WHAT SURVIVES, AND IT IS THE PART THAT MATTERED. The reclaim was never justified by disk pressure: it "
        "was justified by BUG-276 ('rotate, do not accumulate', ordered 2026-09-19 and never built) and by "
        "D-3406/D-3407 (an undeclared population that no file could see). 25.14 GiB of duplicate-or-historical "
        "database states left because there was no keep-rule, not because there was no space. The act, its "
        "receipt, its trajectory and its corrected ladder all stand unchanged; what is withdrawn is the SECOND "
        "reason, the one that was invented rather than measured. A record that keeps a right act and drops a wrong "
        "justification is doing its job.\n"
        "4. THE FIX RUNS IN THE DIRECTION THE FILE ALREADY DECLARED. `retention.yaml#disk_floor` now NAMES its "
        "source (`declared_at: config/bench_preflight.yaml`, `declared_key: environment.bench_min_free_gb`) instead "
        "of repeating the number, and `scripts/reclaim_audit.py#declared_floor` resolves it at read time and "
        "reports `floor UNRESOLVED: <source>#<key> (<cause>)` when it cannot - a made-up floor is a reading that "
        "cannot be contradicted, so the instrument is built to fail toward saying it does not know. Two "
        "declarations became one, which is the only durable repair for a copy that drifts.\n"
        "5. THE PATTERN IS NOW FOUR INSTANCES IN TWO SITTINGS, AND ONE OF THEM IS MINE. T-362's committed gate "
        "named `scripts/bench_preflight.py`, a path that does not exist; T-364's gate priced the shallower act "
        "ABOVE the deeper one; T-364's gate counted '37 snapshots across the two homes' where 186 files stood; and "
        "this record's own seed was a floor copied 10x wrong into the file that forbade copying it. Every one is a "
        "NUMBER or a COMMAND inside a declaration that no instrument checked against its source. That is BUG-1363 "
        "exactly, and this instance is the strongest argument T-366 (the gate oracle) will ever have: the defect "
        "is not confined to gates written in a hurry, it reproduces in the same sitting as the instrument that "
        "documents it, so the check has to be mechanical or it is a hope.\n"
        "6. WHAT THIS RECORD DOES NOT DO. It does not retract the act, re-open T-364, or touch the 30 kept states. "
        "It does not amend a committed gate - the `--amend` route is defined over FAULTS and corrects no FACT, and "
        "that rule is correct (D-3407 clause 5). And it does not claim the registry is now free of copied "
        "constants: it claims one copy was found, named, and replaced by a reference that cannot drift without "
        "saying so."
    ),
    "evidence": (
        "DECLARED FLOOR: `config/bench_preflight.yaml#environment.bench_min_free_gb: 15`, read by "
        "`tools/bench_preflight.py#check_environment` (BUG-1315 fixed the key name; the preflight run of "
        "2026-11-09T13:26:03 printed 'disk_free_gb 129.1 GiB (floor 15.0) OK'). THE WRONG COPY: "
        "`config/retention.yaml#disk_floor.report_below_gib: 150` (10x), which appears in "
        "`governance/evidence/reclaim_audit_20261109.json` and in D-3407 clause 6. READINGS: 107.1 GiB free "
        "immediately before the T-364 act, 129.1 GiB after it (volume 926 GiB, 756 used, capacity 89% -> 86%). "
        "POST-FIX: `python3 scripts/reclaim_audit.py --receipt` prints '129.1 GiB free (floor 15)'; `--selftest` "
        "12/12 unchanged."
    ),
    "rationale": (
        "The narrow alternative was to fix the number quietly in YAML and let the receipt stand. That would have "
        "left a minted decision asserting a shortfall that does not exist, and the next reader of D-3407 would "
        "have inherited a remedy for a problem invented by a typo. A correction record costs one page and buys the "
        "only thing that makes an append-only registry trustworthy: the old claim stays visible, the correction is "
        "attributable, and the difference between them is a measurement rather than a preference."
    ),
}


def mint() -> int:
    """Append D-3409 through the guarded writer, refusing a duplicate or a non-canonical HEAD."""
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
