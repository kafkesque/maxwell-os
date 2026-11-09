"""bug1343_prereq2_status_20261109.py — append the dependency update BUG-1343 now owes.

ONE WRITE: an append-only UPDATE block on BUG-1343. No new claim about the bug is made; what changes is the STATUS of
its three prerequisites and the removal of one thing that was being carried as if it were a gate.

Run: /Users/barn/miniforge3/bin/python3 governance/evidence/bug1343_prereq2_status_20261109.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, ".")

from scripts.lib.write_guard import append_lines  # noqa: E402

WRITER = "governance/evidence/bug1343_prereq2_status_20261109.py"

BLOCK = """
## BUG-1343 (HIGH, OPEN 2026-11-07) — UPDATE 2026-11-09: PREREQUISITE 2 HAS A ROW AND A PRECONDITION, AND THE GATE THAT WAS STANDING IN FRONT OF IT WAS WITHDRAWN BY A READING

**WHAT CHANGED, AND NOTHING ABOUT THE BUG ITSELF.** The 2026-11-08 owner word ("remedy 2 is accepted as priced, not
swept, and the three prerequisites are the queue") stands in full. What was missing was an ADDRESS: prerequisite 2
lived in this block's prose, so it was invisible to the one surface that shows the owner what only he can move
(BUG-1361, filed the same sitting for exactly that). It is now two rows with a declared order:

- **T-362** (pipeline) — grow the REJECT-gold population until the bench can resolve a one-item difference. This is
  the precondition, and it is FIRST because of arithmetic rather than caution: `false_approve` is measured over the
  REJECT-gold items against a declared 0.10 ceiling, so at the current population the bench tolerates exactly one
  false approve and two refuse. A candidate that is genuinely better and a candidate that sits just under the ceiling
  are therefore indistinguishable, and a new family's marginal value is capped by the FIXTURE, not by the family.
- **T-363** (owner, parked and explicitly NOT OWED YET) — release the download: one named model, priced, with the
  precondition written into its own gate. Three filters were applied to model cards rather than to a leaderboard
  (MEMORY: a reviewer must COEXIST with the generator; CONTEXT: `max_source_chars` puts a deep-tier file beyond a
  16k model; LINEAGE: the generator is Qwen3-Coder, so an NVIDIA name over a Qwen2ForCausalLM architecture is not a
  new family). One candidate survives as primary and a second, deliberately from an INDEPENDENT family, because a
  second failure inside the same family is evidence about the MODEL while a second failure in an independent family
  is evidence about the BENCH. Details: research/MARKET_RESEARCH_20261109.md section 6.

**THE GATE THAT WAS STANDING IN FRONT OF THIS IS WITHDRAWN (D-3404).** A question had been carried as an owner gate:
whether a type-level `noise_drop` ruling certifies a passage-level blank, with a companion clause for the seven
`quarantine` rows. The store settles it — MEASURED 2026-11-09: 7,649 canonical rows carry five ROLE values and ZERO
disposition values, because the producer path admits declared ROLES only (D-2965) and a disposition on a stored row
is enacted by WITHDRAWAL (D-3135). A disposition is never a row; a label that is never a row cannot certify anything
about a passage; and because the disposition is enacted by removal, the store cannot supply the distinction even in
principle. Certifying a blank from a disposition would also give two different facts one representation — this bug's
own root cause, one layer up. So the blank population stays UNMEASURED until the NULL sidecar (prerequisite 1) lands,
and the specificity claim stays withdrawn (D-3400).

**WHAT IS STILL FORBIDDEN, UNCHANGED.** Quoting the raw 1.9-2.0% as the false-NULL rate; quoting the withdrawn 8.9%
coefficient as anything; using `contamination_cue()` as a free detector; treating the 6+ band hint as a rate. The
sweep's own yield remains the only number that prices a sweep.
"""


def main() -> int:
    """Append the BUG-1343 dependency update."""
    rep = append_lines(Path("governance/buglog.md"), BLOCK.strip("\n").split("\n"), writer=WRITER, journal=True)
    print("buglog:", rep)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
