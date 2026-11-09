"""bug1362_backup_retention_never_built_20261109.py — BUG-276's rotation limb was ordered in 2026-09 and never built.

ONE WRITE: an append-only BUG-1362 block.

Run: /Users/barn/miniforge3/bin/python3 governance/evidence/bug1362_backup_retention_never_built_20261109.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, ".")

from scripts.lib.write_guard import append_lines  # noqa: E402

WRITER = "governance/evidence/bug1362_backup_retention_never_built_20261109.py"

BLOCK = """
## BUG-1362 (MED, OPEN 2026-11-09) — THE DB BACKUP WAS FIXED AND THE ROTATION IT WAS ORDERED WITH WAS NEVER BUILT, SO SEVEN WEEKS OF SNAPSHOTS ACCUMULATED ACROSS TWO HOMES WITH NOTHING ABLE TO SEE THEM

**FOUND BY ASKING FOR A CLEANUP.** The owner asked whether the folder could be tidied and the bloat removed. The
honest first step is a measurement, and the measurement produced this: `backups/` holds 23 full copies of
`maxwell.db` (4.3 GB) and `knowledge pipeline/backups/` holds 14 more (2.9 GB) — 37 snapshots of one database, in
two homes nobody had reconciled, plus a 2.4 GB `backup/deletions/` vault. None of it was hidden; all of it was
unowned.

**THE ORDER THAT WAS NEVER CARRIED OUT IS ON THE RECORD.** BUG-276 (HIGH, RESOLVED 2026-09-19) fixed a
non-functional C13 backup path and, in the same paragraph, ordered *"a retention policy that respects the F-08 disk
floor (46 GiB free vs floor 150 GiB — rotate, do not accumulate)"*. The path was fixed. The rotation was not built.
Seven weeks later the disk reads 107.7 GiB free against that same 150 GiB floor and the accumulation the fix
forbade is the single largest reclaimable class in the tree. This is not a forgotten sentence: it is a sentence
with no reader. A policy that lives inside a closed bug's paragraph is not a policy, it is a wish (D-3034 — a
reason may not outlive its defect), and the repository has now paid for that shape three times this week: a
declaration with no reader (BUG-1356), a lane with no rows (BUG-1361), and a retention rule with no home.

**WHY NOTHING COULD HAVE NOTICED.** No file declared a limit. `pipeline/backup_guardian.sh` writes a consistent
copy and integrity-checks it, which is exactly its job; nothing in the tree asks how MANY exist. The census that
counts everything else counts bugs, decisions and tasks, not bytes. So the growth was invisible by construction,
which is the same defect as a rail nothing runs, one register over.

**THE REMEDY, AND WHAT PART OF IT LANDED.**
1. `config/retention.yaml` — the policy now has ONE home with four CLASSES and a route per class (regenerable /
   git-duplex / sole-copy / cited). It is a declaration, so a future agent can read the rule instead of
   re-deriving it from a closed bug.
2. `scripts/reclaim_audit.py` — the instrument, READ-ONLY by construction (no `--apply`, no deletion path), with a
   twelve-answer selftest. MEASURED 2026-11-09 on the live tree: 2,830 entries, 107.7 GiB free — regenerable
   118 MiB, git-duplex 1.09 GiB, sole-copy 8.89 GiB, cited 26.24 GiB.
3. The regenerable class was RECLAIMED in the same sitting (1,402 targets, ~124 MiB, receipt
   `governance/evidence/reclaim_receipt_20261109.json`), and 255 targets / 19 MiB were EXCLUDED because a register
   names them — including `temp/OWNER_WORD_register_divergence_20261015.md`, an owner-word record. The guard was
   built before the act and refused nothing it should have taken.
4. What did NOT land, and cannot without a word: the 37 snapshots, the deletion vault and the archive tombstones
   are SOLE copies (or cited), so their removal is a decision, not a cleanup. Parked as T-364 in the OWNER LANE.

**WHAT IT DOES NOT CLAIM.** It does not claim the snapshots are worthless: each is a rollback point, and a
rollback point is only worthless if a newer one exists — which is precisely the keep-rule the project never
declared. It does not claim `backups/` is bloat: that store is R-D410 evidence of every governed write, and the
audit classifies 234 entries / 26.24 GiB as CITED for that reason.
"""


def main() -> int:
    """Append the BUG-1362 record."""
    rep = append_lines(Path("governance/buglog.md"), BLOCK.strip("\n").split("\n"), writer=WRITER, journal=True)
    print("buglog:", rep)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
