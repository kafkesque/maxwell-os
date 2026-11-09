"""log_bug_1364_measured_20261109.py — append the FOLLOW-UP reading to BUG-1364 (one id, two headings).

The convention this repo already uses for a bug that is re-read later (see BUG-1208 CONFIRMED / FIXED): the id
keeps ONE identity and the second heading carries the new measurement. Appended through
`write_guard.append_lines`, because governance/buglog.md is append-only (BUG-1149).

WHY THE FOLLOW-UP EXISTS. The first entry claimed a verdict flip on byte-identical content. A claim like that
either survives a draw-count or it is an anecdote, and D-3400's rule (a verifier's sensitivity is a property of
the QUESTION, quoted with an n and a range) applies to the instrument's own stability. So it was measured.

Run: python3 governance/evidence/log_bug_1364_measured_20261109.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, ".")

from scripts.lib.write_guard import append_lines  # noqa: E402

WRITER = "governance/evidence/log_bug_1364_measured_20261109.py"
BUGLOG = Path("governance/buglog.md")

BLOCK = [
    "## BUG-1364 (HIGH, MEASURED 2026-11-09) — ONE DISAGREEMENT IN NINE DRAWS, so the flip is RARE and NOT ABSENT, "
    "and the rail's guarantee needs a direction rather than a hope",
    "",
    "**THE MEASUREMENT, with its n.** Two fixed subjects, verdicts counted from `governance/r5_reviews.jsonl` "
    "(append-only; every row carries its own `sha256_16`, so a draw can be tied to the exact bytes it judged):",
    "",
    "1. `scripts/check_task_decidability.py` @ sha256_16 `c2a2918ba2dee115` — **three draws, two distinct verdicts** "
    "(APPROVE, REJECT, APPROVE). This is the instance the bug was opened on, and the REJECT carried no `concern:` "
    "line at all: an empty refusal is the shape a sample can produce and a reader cannot audit.",
    "2. `scripts/check_bug_lanes.py` @ sha256_16 `3bdd97481a6925a7` — **six draws, one distinct verdict** "
    "(APPROVE x6). Same gate, same conditions block, same budget, same reviewer identity.",
    "",
    "**THE READING.** 1 disagreement in 9 draws, and both subjects are ordinary deep-tier files that had already "
    "passed the deterministic layers. So the honest statement is NOT 'the reviewer is unstable' (6/6 refutes that at "
    "this n) and NOT 'the reviewer is stable' (the flip is in the ledger and it happened on a file that went on to "
    "be committed). It is: **the advisory layer is a SAMPLER whose disagreement rate is low enough to hide inside a "
    "commit workflow and non-zero enough to be waited out.** At this n the point estimate is 0.11 with an interval "
    "that includes 0.001 — which is exactly why the remedy below is a DIRECTION and not a threshold.",
    "",
    "**WHY THE DIRECTION MATTERS MORE THAN THE RATE.** The rail asks a yes/no question of an append-only ledger: "
    "does an APPROVE exist for this sha? A REJECT does not remove an APPROVE. So the only move the current shape "
    "permits against a refusal is to re-roll, and a re-roll is free — which means the gate's real rule is 'a file "
    "may be committed after enough draws', i.e. a bounded wait standing in for a decision. The direction that closes "
    "it without pretending the sampler is deterministic: **the LAST verdict for a (file, sha256_16) governs.** A "
    "later REJECT then invalidates an earlier APPROVE, flakiness blocks instead of admitting, and the remedy for a "
    "flaky refusal becomes a human reading or a better model — never another draw.",
    "",
    "**NOT DONE HERE, DELIBERATELY.** Changing the rail's rule is a change to the commit boundary, which is the one "
    "surface where a mistake silently admits everything. It is opened as T-370 with a red-loop gate and controls in "
    "both directions (a later REJECT must REFUSE a commit that an earlier APPROVE would have admitted; a later "
    "APPROVE must still admit; and a single APPROVE with no REJECT must still admit), and it names what it must NOT "
    "do: it may not raise the draw count, relax the budget, or let the reader pick which verdict to read.",
]


def append() -> int:
    """Append the follow-up once. Refuses a second copy and refuses an unterminated pre-image."""
    text = BUGLOG.read_text(encoding="utf-8")
    marker = "ONE DISAGREEMENT IN NINE DRAWS"
    if marker in text:
        raise SystemExit("REFUSED: the follow-up is already in the buglog - appending twice invents a second reading")
    if not text.endswith("\n"):
        raise SystemExit("REFUSED: the buglog does not end with a newline - the suffix proof needs clean lines")
    report = append_lines(BUGLOG, [""] + BLOCK, writer=WRITER, backup=False)
    print(f"appended BUG-1364 follow-up: {report.mode} pre={report.pre_sha16} post={report.post_sha16}")
    if marker not in BUGLOG.read_text(encoding="utf-8")[-6000:]:
        raise SystemExit("REFUSED: the follow-up did not read back at the tail")
    return 0


if __name__ == "__main__":
    raise SystemExit(append())
