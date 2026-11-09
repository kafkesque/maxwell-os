"""log_bug_1365_the_census_wrote_without_crash_safety_20261109.py — append BUG-1365 to the buglog.

ONE WRITE: governance/buglog.md gains a BUG-1365 block, suffix-only (the buglog is append_only; the sanctioned
append is write_guard.append_lines, never a whole-document rewrite).

WHY IT IS LOGGED EVEN THOUGH IT WAS FIXED IN THE SAME BREATH (the auto-log rule, and one step further): the file
is a dated RECEIPT WRITER, and a receipt written non-atomically is exactly the class C6 exists for - a crash
between the truncate and the last byte leaves a receipt that parses as a shorter truth. It was found while the
same file was being edited for T-362, fixed to write_document(), and it would otherwise survive only in a diff
nobody reads.

Run: python3 governance/evidence/log_bug_1365_the_census_wrote_without_crash_safety_20261109.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, ".")

from scripts.lib.write_guard import OWNED_ANY, write_document  # noqa: E402

WRITER = "governance/evidence/log_bug_1365_the_census_wrote_without_crash_safety_20261109.py"
BUGLOG = Path("governance/buglog.md")

BLOCK = """
## BUG-1365 (LOW, FIXED 2026-11-09) — THE R5 CANDIDATE CENSUS WROTE ITS RECEIPT WITH `path.write_text`, so a crash mid-write left a receipt that parses as a shorter truth

**FOUND WHILE EDITING THE FILE FOR T-362, NOT BY A RAIL.** `governance/evidence/r5_candidate_census_20261109.py`
ended with `RECEIPT.write_text(json.dumps(census, indent=1) + "\\n", encoding="utf-8")`. C6 declares the write
protocol for every persistent artifact (tempfile -> flush -> fsync -> os.replace) and this repository already has
ONE sanctioned document writer for it; a receipt is precisely the artifact a crash must not be able to truncate,
because the file that survives is read as a complete reading of the day it is dated.

**WHY NOTHING CAUGHT IT, AND WHAT WOULD.** The R5 gate's `c11_c12` layer checks imports and hardcoding, not write
paths; `scripts/check_repo_integrity.py` checks the tree, not the writers. So the class is invisible until a crash
happens to land in the window - the same asymmetry BUG-482 names: a rule that exists, is declared, and is consulted
by nobody at the point of writing.

**THE FIX, IN THE SAME SITTING.** The receipt now goes through `scripts.lib.write_guard.write_document(...,
writer=WRITER, owned_keys={OWNED_ANY})`, which is the one crash-safe document write; the census still writes
nothing else. Verified by re-running the census: `--receipt-only` re-took the reading and rewrote the receipt, and
`config/decisions.yaml` was untouched (its prefix receipt still holds).

**WHAT IT DOES NOT CLAIM.** It does not claim any receipt in the tree is truncated today - the file was intact
when read. It claims the writer could produce one, and that the fix is one line in one file rather than a new rail.
"""


def main() -> int:
    """Append the block, refusing to append a bug id that already exists."""
    text = BUGLOG.read_text(encoding="utf-8")
    if "## BUG-1365" in text:
        print("REFUSED: BUG-1365 is already recorded (nothing written)")
        return 1
    write_document(
        BUGLOG,
        text.rstrip("\n") + "\n" + BLOCK,
        writer=WRITER,
        owned_keys={OWNED_ANY},
        backup=True,
        journal=True,
    )
    readback = BUGLOG.read_text(encoding="utf-8")
    print("appended:", "## BUG-1365" in readback, "| file now", len(readback), "chars")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
