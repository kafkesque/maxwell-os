"""bug1361_owner_lane_zero_20261109.py — record BUG-1361 (the OWNER LANE has always read zero).

ONE WRITE: an append-only BUG-1361 block. Nothing is repaired here beyond the row that parks the one live owner act
(T-363) and the standing rule that stops the next one from living only in a decision's prose (R-2).

Why a bug and not a decision: this is a surface that publishes a false negative. `MASTER-TASK-REGISTER.md` prints
"OWNER LANE (0) — what ONLY YOU can move" on every face, and the owner read it and asked what he was supposed to do.
The question is the symptom.

Run: /Users/barn/miniforge3/bin/python3 governance/evidence/bug1361_owner_lane_zero_20261109.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, ".")

from scripts.lib.write_guard import append_lines  # noqa: E402

WRITER = "governance/evidence/bug1361_owner_lane_zero_20261109.py"

BLOCK = """
## BUG-1361 (MED, OPEN 2026-11-09) — THE OWNER LANE HAS READ ZERO SINCE IT WAS BUILT, BECAUSE AN OWNER ACT IS NEVER PARKED AS A ROW

**FOUND BY ASKING WHAT IT SAID.** The owner read his own face and asked what a "human gate" is and what he had to
decide. The face answers that question in its third line and has always answered it with the same number:
`**OWNER LANE (0) — what ONLY YOU can move; the pipeline cannot advance these, each needs YOUR word:**` followed by
an empty table. The lane is not broken and its label is not a placeholder: `config/gov_sync.yaml#task_movers`
declares `[owner, pipeline]`, `face_owner_lane_label` has one home in that file, `scripts/gov_sync.py#derive()`
partitions the live rows by `mover`, and the faces rail REQUIRES the lane to be present. Every part works.

**THE MEASUREMENT.** Read off `config/task_register.yaml` (2026-11-09): of the rows that have ever existed, several
carry `mover: owner` and every one of them is `done`; of the live rows, none does. So the lane's zero is not a
quiet week — it is structural. An owner act is discussed in a decision's prose, executed, and only appears in the
register at the moment it is CLOSED. Between `open` and `done` there is no row, so there is nothing for the lane to
show. A queue that can only be observed after it has been served cannot tell anyone what to serve.

**WHY THAT IS WORSE THAN AN EMPTY QUEUE.** The lane's own sentence promises the opposite of what it does: *"what
ONLY YOU can move … each needs YOUR word"*. An owner reading it learns that nothing is owed, and the agent reading
it learns the same thing, so the two agree on a falsehood and neither files the disagreement. The scar this repeats
is BUG-842/T-142, where the PIPELINE LANE announced more rows than it printed and the owner concluded the lane
never moved. The repair then was to make the lane declare its own order and name what it withheld; this is the
sibling defect on the OWNER lane and it is worse, because a withheld row is still countable and an uncreated row is
not.

**THE SECOND HALF OF THE SAME DEFECT: THE RECALL MAP POINTS AT A STALE REGISTER.** `governance/CONTEXT_INDEX.md` §0
tell a resuming reader to read `governance/SEQUENCE_STATUS_20260917.md` for "where we are, what is gated on a
human", and its §1 row marks that file **live**. The file's own HUMAN GATE REGISTER block is 2026-09-23 vintage and
reads `73 OPEN / 51 CLOSED of 124` against the current census's 299 open / 902 closed of 1,203, and the seven gates
it lists are from a September plan. So a reader who follows the map is sent to a superseded page that was correct
when it was written, and the live answer — the OWNER LANE, derived from the task register — is on the face he
already has.

**WHAT IS NOT THE DEFECT, NAMED SO THE REPAIR DOES NOT OVERSHOOT.** The three "gates" this sitting inherited are not
live owner acts, and all three were retired by MEASUREMENT rather than by a word (recorded in D-3404 and D-3403 and
T-361): one refused on jurisdiction and its own endpoint names the mechanism; one asked for a permission the
configuration already grants at the pool the lever belongs to; one asked an ontological question the store already
answers, with zero disposition rows among 7,649 canonical row(s). The re-anchor signature that had been carried as
outstanding was performed by the owner on 2026-11-08 and certified at zero delta. So this bug hides nothing TODAY.
It is filed MED rather than LOW because it is a guarantee that the NEXT owner act will also be invisible, and the
first thing it cost was this sitting's question.

**REMEDY, AND IT NEEDS NO NEW MACHINERY.**
1. `R-2` — a STANDING RULE: an owner act is parked as a row with `mover: owner` BEFORE it is discussed, because the
   lane is derived from rows and from nothing else.
2. `T-363` — the one live owner act that exists (releasing a model download) is parked, with its precondition in
   its gate so it is not owed before it can be acted on.
3. `governance/CONTEXT_INDEX.md` — the §1 status cell stops calling a dated snapshot `live` and names the OWNER LANE
   as the live surface, with a pointer section recording the correction rather than rewriting the September page.

**WHAT IT DOES NOT CLAIM.** It does not say the owner owed anything this sitting. It says the register could not
have told him if he had, and that the surface whose entire job is to answer his question has been answering it
wrongly since the day it was rendered.
"""


def main() -> int:
    """Append the BUG-1361 record."""
    rep = append_lines(Path("governance/buglog.md"), BLOCK.strip("\n").split("\n"), writer=WRITER, journal=True)
    print("buglog:", rep)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
