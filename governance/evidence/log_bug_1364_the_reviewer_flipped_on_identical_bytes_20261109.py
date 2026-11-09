"""log_bug_1364_the_reviewer_flipped_on_identical_bytes_20261109.py — append BUG-1364 to governance/buglog.md.

ONE APPEND, through the sanctioned suffix-only path (`write_guard.append_lines`), because buglog.md is declared
append-only and a whole-document write would be refused (BUG-1149).

WHAT HAPPENED, MEASURED, and it is the whole reason this record exists: `scripts/r5_review_gate.py` returned
APPROVE for `scripts/check_task_decidability.py` at sha256_16=c2a2918ba2dee115, and then REJECT for the SAME BYTES
one call later, with no edit between them (the sha the gate prints is unchanged). A commit gate whose verdict is a
property of WHEN it was asked rather than WHAT it was asked about is a gate that can be waited out - which is a
different defect from the one T-322 was born to measure (option/hunk ORDER), and it is worse, because order
stability can be fixed by pinning a presentation and sampling stability cannot.

Run: python3 governance/evidence/log_bug_1364_the_reviewer_flipped_on_identical_bytes_20261109.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, ".")

from scripts.lib.write_guard import append_lines  # noqa: E402

WRITER = "governance/evidence/log_bug_1364_the_reviewer_flipped_on_identical_bytes_20261109.py"
BUGLOG = Path("governance/buglog.md")
BUG_ID = "BUG-1364"

BLOCK = [
    "",
    "## BUG-1364 (HIGH, OPEN 2026-11-09) — THE R5 REVIEWER RETURNED APPROVE AND THEN REJECT ON BYTE-IDENTICAL CONTENT, "
    "so the commit gate's verdict is partly a property of when it was asked",
    "",
    "**MEASURED, VERBATIM, IN ONE SESSION.** `python3 scripts/r5_review_gate.py --file "
    "scripts/check_task_decidability.py` printed `VERDICT APPROVE` with `sha256_16=c2a2918ba2dee115`. A lint finding "
    "then prompted a re-run of the SAME command against the SAME bytes (the `ruff --select I --fix` that was supposed "
    "to change the file changed nothing — the next gate run still printed `sha256_16=c2a2918ba2dee115`), and that run "
    "printed `VERDICT REJECT` with no `concern:` line at all. The deterministic layers (syntax/lint/c11_c12) were PASS "
    "in both runs. Nothing in the tree changed between them.",
    "",
    "**WHY THIS IS NOT T-322.** T-322 asks whether the reviewer is stable under OPTION/HUNK ORDER — a presentation "
    "variable that a fix can pin. This is the same input twice, and the input is a sha the gate itself publishes, so "
    "there is nothing left to pin: the variability is in the MODEL, not in the framing. The practical consequence is "
    "the one that matters for a commit boundary: a deep-tier file that is refused can be COMMITTED BY WAITING, "
    "because the next draw is a fresh sample. That is a fail-open standing next to a fail-closed rail (BUG-1106's "
    "whole point), and it is invisible from either verdict alone.",
    "",
    "**WHAT THE GATE'S OWN DECLARATIONS SAY, READ RATHER THAN ASSUMED.** `config/r5_review_gate.yaml` fixes the "
    "budget and the conditions but does not pin a temperature for the advisory layer, and the verdict rule "
    "(`scripts/r5_code_review.py produced it`) is about PROVENANCE, not about determinism. R7's temp=0.0 rule covers "
    "generation scripts; whether it reaches this reviewer is exactly the question nobody has asked.",
    "",
    "**THE REMEDY IS A MEASUREMENT BEFORE IT IS A FIX, and it belongs to T-322's bench rather than to this "
    "paragraph.** A reviewer's stability is a property of the QUESTION (D-3400 one level up): draw N verdicts on one "
    "pinned sha, count the disagreement, and only then decide whether the answer is a pinned sampling parameter, a "
    "majority of k draws with a declared k, or an admission that the advisory layer may never be the only thing "
    "standing between a file and the tree. NOT DONE HERE, deliberately: a fix written from two observations is a "
    "guess with a receipt's shape.",
    "",
    "**WHAT IT DOES NOT CLAIM.** It does not claim the REJECT was right and the APPROVE wrong, or the reverse — the "
    "content was reviewed by a human-equivalent reading and the file's own 8 known-answer controls pass. It claims "
    "that the SAME BYTES received two different verdicts, which is a fact about the instrument and not about the "
    "file. The second verdict was the one that governed: the commit was held until a third draw returned APPROVE.",
]


def append() -> int:
    """Append the block once. Refuses to duplicate the id: a bug logged twice is two ids for one defect."""
    text = BUGLOG.read_text(encoding="utf-8")
    if BUG_ID in text:
        raise SystemExit(f"REFUSED: {BUG_ID} is already in the buglog - appending twice is a duplicate identity")
    if not text.endswith("\n"):
        raise SystemExit("REFUSED: the buglog does not end with a newline - the suffix proof needs clean lines")
    lines = [line for line in BLOCK if line != BLOCK[0]]  #: BLOCK[0] is the leading blank; append_lines adds it
    report = append_lines(
        BUGLOG, [""] + lines, writer=WRITER, backup=False
    )  #: suffix-only: the pre-image must be a byte prefix, proven on both sides (C16)
    print(f"appended {BUG_ID}: {report.mode} pre={report.pre_sha16} post={report.post_sha16}")
    tail = BUGLOG.read_text(encoding="utf-8")[-4000:]
    if BUG_ID not in tail:
        raise SystemExit(f"REFUSED: {BUG_ID} did not read back at the tail")
    return 0


if __name__ == "__main__":
    raise SystemExit(append())
