"""bug1363_a_gate_is_prose_no_instrument_reads_20261109.py — two sittings, two factual errors in a gate, no repair route.

ONE WRITE: an append-only BUG-1363 block.

Run: /Users/barn/miniforge3/bin/python3 governance/evidence/bug1363_a_gate_is_prose_no_instrument_reads_20261109.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, ".")

from scripts.lib.write_guard import append_lines  # noqa: E402

WRITER = "governance/evidence/bug1363_a_gate_is_prose_no_instrument_reads_20261109.py"

BLOCK = """
## BUG-1363 (MED, OPEN 2026-11-09) — A GATE IS PROSE NO INSTRUMENT READS, SO ITS TWO CHECKABLE CLAIMS GO UNCHECKED: THE COMMANDS IT NAMES AND THE NUMBERS IT PRICES

**TWO INSTANCES IN TWO SITTINGS, BOTH MINE, BOTH CAUGHT BY RE-READING RATHER THAN BY A CONTROL.**

1. **T-362 (2026-11-09, born and corrected the same hour).** The gate named
   `python3 scripts/bench_preflight.py --suite reviewing_verdict --report`. MEASURED: the tool is
   `tools/bench_preflight.py`, its flags are `--models/--suites/--static/--selftest`, and there is no
   `scripts/bench_preflight.py` at all. A gate whose first command cannot be run is a dead pointer, and the row was
   corrected at birth only because it had not yet been committed.
2. **T-364 (2026-11-09, committed before the arithmetic was re-derived).** Its option set read "keep three ...
   frees roughly 6 GiB; or `delete oldest five` (the same act, deeper, frees roughly 7.4 GiB)". Both halves are
   wrong in the same direction: keeping three of 37 snapshots frees MORE than deleting five, so the second option
   is not "the same act, deeper" — it is the same act, SHALLOWER, and it was priced higher. The arithmetic was
   re-derived from the audit receipt and is recorded below.

**THE NUMBERS, RE-DERIVED FROM THE RECEIPT RATHER THAN FROM MEMORY (D-3397 clause 3).** Source:
`governance/evidence/reclaim_audit_20261109.json`. DB snapshots: 37 entries across TWO homes (`backups` 23,
`knowledge pipeline/backups` 14) totalling 7.15 GiB. Keep newest 1 -> frees 6.95 GiB; newest 3 -> 6.54 GiB;
newest 5 -> 6.13 GiB. Deletion vault: 20 directories, 2.41 GiB; keep newest 3 -> 2.41 GiB (the byte mass sits in
the oldest three), newest 5 -> 2.21 GiB. So the coherent option set is MONOTONE in one direction: keep all = 0,
keep three = roughly 8.9 GiB, keep one = roughly 9.4 GiB.

**WHY THIS IS A BUG AND NOT SLOPPINESS.** The register's writer already refuses a new row that restates a measured
count (T-351/BUG-1318) and refuses a gate naming the owner under `mover: pipeline` (T-354). Those are the two
claims that were CHECKABLE AT BIRTH. The two claims that were not are the ones that failed, and the reason they
failed is structural: nothing in the tree expands a backticked `python3 <path>` to ask whether the file exists,
and nothing reconciles a GiB literal in prose against the receipt it came from. A gate is the one field of a row
that tells the next agent WHAT TO RUN, and it is the only field no instrument reads.

**WHY THERE WAS NO REPAIR ROUTE, AND THIS IS THE PART THAT COST A SECOND THINKING.** `task_register.py --amend`
narrows `gate`/`title` ONLY when the row already carries a hygiene fault, and it must leave a STRICT SUBSET of
that fault set (T-353). That rule is correct and should stay: an amendment of a clean cell is a rewrite. But it
means a FACTUAL error in a committed gate is permanent — T-362 was fixable only because it was still uncommitted,
and T-364 was not. So the defect has two halves: gates go unchecked, and the one repair route is defined over
FAULTS rather than over FACTS.

**THE REMEDY, PARKED AS T-366 AND NOT BUILT HERE.** Two mechanical rules, both cheap, both deterministic: (a) a
backticked command in a gate must name a path that EXISTS; (b) a size or money literal in a gate is admitted only
when `evidence` cites a receipt file, because a number in prose with no receipt behind it is the D-3397 class. A
`--correct` route for a factual claim is the third piece and is deliberately not proposed here: inventing a second
mutation verb while the first is still unmeasured is the future tax this repository keeps paying.

**WHAT IT DOES NOT CLAIM.** It does not claim either error changed a decision: no owner act was performed on
T-364, and T-362 had not run. It claims the class is live, that both instances were found by a human re-reading
prose, and that the loop from "gate is written" to "gate is wrong" has no control in it at all.
"""


def main() -> int:
    """Append the BUG-1363 record."""
    rep = append_lines(Path("governance/buglog.md"), BLOCK.strip("\n").split("\n"), writer=WRITER, journal=True)
    print("buglog:", rep)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
