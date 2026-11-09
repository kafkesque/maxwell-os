"""log_bug_1364_corrected_20261109.py — the third heading for BUG-1364: MY INFERENCE WAS FALSIFIED BY A DECLARATION.

Append-only through `write_guard.append_lines` (governance/buglog.md is declared append-only, BUG-1149).

WHAT THIS RETRACTS. The first entry claimed the commit gate could be WAITED OUT, and T-370 was opened as a MUST row
to fix it. Reading `scripts/check_r5_verdicts.py#certify` and `config/r5_review_gate.yaml#draw_policy` — the
declaration that would already enforce such a rule — shows it is already law: `terminal: [REJECT]`, and a digest
carrying a terminal verdict alongside an APPROVE is returned as `contested` and REFUSED unless an acknowledgement
names the file, the digest and a reason. `max_draws: 3` is declared too. So the loop I described does not exist, and
the observation I generalised from was 2 rows of a journal I had not read.

WHAT SURVIVES, and it is the part worth keeping: the SAME BYTES drew APPROVE and then REJECT (both rows are in
governance/r5_reviews.jsonl against sha256_16 c2a2918ba2dee115, budget 4000, reviewer gpt-oss-20b-MXFP4-Q8). That
digest is therefore CONTESTED, which is why the bytes I actually committed were a different digest. A sampler that
disagrees with itself is a real fact about the instrument; a gate that can be shopped is a claim I had not checked.

Run: python3 governance/evidence/log_bug_1364_corrected_20261109.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, ".")

from scripts.lib.write_guard import append_lines  # noqa: E402

WRITER = "governance/evidence/log_bug_1364_corrected_20261109.py"
BUGLOG = Path("governance/buglog.md")

BLOCK = [
    "## BUG-1364 (HIGH, CORRECTED 2026-11-09) — THE FAIL-OPEN I INFERRED DOES NOT EXIST: `terminal: [REJECT]` already "
    "makes a contested digest UNCOMMITTABLE, and the claim is retracted rather than narrowed",
    "",
    "**THE RETRACTION, IN FULL.** The first two entries concluded that the commit gate could be waited out, because "
    "an append-only ledger never REMOVES an earlier APPROVE and a re-draw is free. T-370 was born MUST on that "
    "reading. Then the declaration that would already enforce such a rule was opened — `config/r5_review_gate.yaml"
    "#draw_policy` (D-3352) and `scripts/check_r5_verdicts.py#certify`: `terminal: [REJECT]`, and a digest holding a "
    "terminal verdict beside an APPROVE is returned `contested` and REFUSED unless an `acknowledgements` entry names "
    "the file, the exact digest and the reason. `max_draws: 3` is declared as well. So the loophole does not exist, "
    "and the generalisation was made from two ledger rows without reading the reader that judges them.",
    "",
    "**WHY THAT IS THE SAME DEFECT THE WHOLE SITTING HAS BEEN ABOUT.** A claim was made from the instrument nearest to "
    "hand (the journal) instead of from the declaration that governs it (the policy + the reader). It is BUG-482 one "
    "level up: a rule that exists, is read, and was not consulted. The remedy is not a new rail — the rail is fine — "
    "it is the ordering rule recorded as D-3414: BEFORE A REMEDY IS WRITTEN, READ THE DECLARATION THAT COULD ALREADY "
    "ENFORCE IT. T-370 was closed by the same reading that falsified it, as the first row ever to occupy the L1 lane "
    "the map declared empty.",
    "",
    "**WHAT REMAINS TRUE AND STILL MATTERS.** The instability is real and measured: sha256_16 c2a2918ba2dee115 drew "
    "APPROVE, then REJECT, both at budget 4000, both from gpt-oss-20b-MXFP4-Q8, and the REJECT carried no `concern:` "
    "line. Under the declared policy that digest is CONTESTED — which is why the bytes that were actually committed "
    "are a different digest, and why the rail's verdict on them (`ok`, 3 deep-tier files approved) is not evidence "
    "that the flip was ignored. An advisory sampler that disagrees with itself is a property of the INSTRUMENT; the "
    "correct reading is the one D-3400 gives for verifiers: quote the n, name the question, and put a decision on it "
    "rather than a threshold. T-322 owns that measurement.",
    "",
    "**WHAT IT DOES NOT CHANGE.** No commit was admitted by the loophole (there was none). No floor, budget, tier or "
    "policy value was relaxed. The ledger rows stand as recorded; only my INFERENCE about them is withdrawn.",
]


def append() -> int:
    """Append the retraction once; refuse a duplicate and an unterminated pre-image."""
    text = BUGLOG.read_text(encoding="utf-8")
    marker = "THE FAIL-OPEN I INFERRED DOES NOT EXIST"
    if marker in text:
        raise SystemExit("REFUSED: the retraction is already recorded - a second copy would be a third claim")
    if not text.endswith("\n"):
        raise SystemExit("REFUSED: the buglog does not end with a newline - the suffix proof needs clean lines")
    report = append_lines(BUGLOG, [""] + BLOCK, writer=WRITER, backup=False)
    print(f"appended BUG-1364 correction: {report.mode} pre={report.pre_sha16} post={report.post_sha16}")
    if marker not in BUGLOG.read_text(encoding="utf-8")[-6000:]:
        raise SystemExit("REFUSED: the correction did not read back at the tail")
    return 0


if __name__ == "__main__":
    raise SystemExit(append())
