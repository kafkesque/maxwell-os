"""bug1360_census_digest_20261109.py — record BUG-1360 (the census declared its source and nothing read it).

ONE WRITE: an append-only BUG-1360 block. The fix landed in the same sitting (scripts/gov_sync.py), so the record
is FIXED and carries the red loop that was actually run rather than a plan to run one.

Run: /Users/barn/miniforge3/bin/python3 governance/evidence/bug1360_census_digest_20261109.py
"""
import sys
from pathlib import Path

sys.path.insert(0, ".")

from scripts.lib.write_guard import append_lines  # noqa: E402

WRITER = "governance/evidence/bug1360_census_digest_20261109.py"

BLOCK = """
## BUG-1360 (MED, FIXED 2026-11-09) — THE DECISION CENSUS DECLARED THE REGISTRY DIGEST IT READ AND NOTHING COMPARED THEM, SO A MINT FOLLOWED BY A SYNC PUBLISHED THE PREVIOUS COUNTS UNDER THE CURRENT DATE

**FOUND BY HITTING IT.** Minting D-3402 took `config/decisions.yaml` from 1,497 rows to 1,498. The next `gov_sync`
printed `ok gov-sync: 4 face(s) equal their re-derivation from the registers (1497 decisions / 1202 bugs / 74 open
tasks)`, and `MASTER-TASK-REGISTER.md` published `1497 decisions (census stamp ae573ca42c153b97, 2026-11-09)` —
with the CURRENT date on it — while the register those numbers claim to derive from held 1,498 rows and one more
ACTIVE state (`active 775` on the face against `ACTIVE 776` in the register). The green was true in the only sense
gov_sync checks, which is that every face equalled its re-derivation; the re-derivation read a **stale input**.

**THE DEFECT IS AN UNREAD DECLARATION.** `config/decisions_summary.json` has carried `source_sha256` since it was
written by `scripts/recompute_decision_summary.py` — the full digest of the registry it was computed from — and
`grep` finds no reader in the tree. A provenance field with no reader is the D-3034 class exactly: the instrument
records what it read, and nothing ever asks. `gov_sync` already REFUSES a sync cut from a stale BUG register
(BUG-945) by re-deriving it; the sibling register had no such guard, so the one place the guard did not reach is
where the drift happened to be.

**THE FIX, AND IT IS THE DECLARATION ITSELF.** `scripts/gov_sync.py#census_digest_fault` compares
`decisions_summary.json#source_sha256` against `sha256(config/decisions.yaml)` BEFORE `derive()` reads the census,
and refuses with both digests named. FAIL CLOSED on the absent case (C16): a census that declares no digest cannot
be verified at all, so it is refused rather than trusted. Wired into `main()` beside the BUG-945 guard, so it
inherits that guard's invocation — `just health` line 120 — instead of needing one of its own.

**THE RED LOOP, RUN, NOT DESCRIBED.** With `config/decisions_summary.json` restored to HEAD's copy (1,497 rows,
digest 9bf3f5342dfc664f) against a registry at fbd5c80da272f40d, `python3 scripts/gov_sync.py` printed
`!! the decision census is STALE (registry digest fbd5c80da272f40d, census computed from 9bf3f5342dfc664f) - re-run:
python3 scripts/recompute_decision_summary.py` and `FAIL gov-sync: decision-census guard refused the sync
(BUG-1360)`. Restoring the fresh census returns `ok ... 1498 decisions`. Three known-answer controls were added to
`gov_sync.py --selftest` (passing digest, mismatched digest naming both, absent digest refused), so the guard is
SEEN to fire on every run of the rail (BUG-492) — the selftest now reads 63 known answers.

**WHAT IT DOES NOT CLAIM.** It does not make the census authoritative; the registry is, and remains, the record. It
makes the census's own claim checkable, which is the whole difference between a provenance field and a decoration.
"""


def main() -> int:
    """Append the BUG-1360 record and prove the pre-image survives."""
    rep = append_lines(Path("governance/buglog.md"), BLOCK.strip("\n").split("\n"), writer=WRITER, journal=True)
    print("buglog:", rep)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
