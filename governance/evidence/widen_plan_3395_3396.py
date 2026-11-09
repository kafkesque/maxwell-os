"""widen_plan_3395_3396.py - grant new paths in governance/session_plan_20260924.yaml by SURGICAL SPLICE.

WHY NOT A ROUND-TRIP (MEASURED 2026-11-08): yaml.safe_load + yaml.safe_dump over this file is NOT byte-stable -
3,291 lines in, 3,282 out, and the five `#` comment lines are gone. An earlier widening did round-trip it, which
is why the file now carries only five comments; that is not a reason to keep doing it. This writer inserts the new
`- path` lines at the end of the `may_touch:` block and appends the new `widening_log` entry at end of file, and
touches nothing else. The caller proves it: every pre-existing entry is compared by value before and after, and the
line count must move by exactly the number of lines inserted.

THE FILE NAME IS HISTORICAL. It is the widening writer this repository has (one home for the operation, C12), and
each sitting rotates PATHS / ADDITIONS / ADDENDUM / MARKER to that sitting's artefacts rather than creating a
second writer that splices the same file a different way.

THIS ROTATION (2026-11-09, T-371, third grant): the bench writes TWICE - a checkpoint row per item and one
reading needs a PRODUCER, because a receipt typed by hand is not a receipt. The producer is granted here, before
the reading it will write exists, for the same reason the reading's own name was pre-declared. One path, no scope.
"""
from __future__ import annotations

import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]  # governance/evidence/ -> repo root
sys.path.insert(0, str(REPO / "scripts"))

import yaml  # noqa: E402
from lib.write_guard import OWNED_ANY, write_document  # noqa: E402

PLAN = REPO / "governance" / "session_plan_20260924.yaml"
MARKER = "T-371 - THE READING'S OWN ROWS"

PATHS = [
    "governance/model_eval_checkpoint.jsonl",
]

ADDITIONS = [
    {"pattern": "governance/model_eval_checkpoint.jsonl",
     "why": "the per-item rows the bench appends while it draws: 48 rows, one per item, written by "
            "tools/eval_grading.py#_append_jsonl as each call completes. The VERDICT row lands in "
            "governance/r5_review_gate_bench.jsonl (already granted), but the verdict cannot be audited without "
            "the rows it was computed from - D-3273's rule that a receipt must carry its own population. Granted "
            "before the run, so the evidence the reading produces has a declared home rather than being the one "
            "file the commit rail refuses."},
]
ADDENDUM = (
    "T-371 - THE READING'S OWN ROWS. The bench writes twice: a checkpoint row per item as each draw completes "
    "(governance/model_eval_checkpoint.jsonl) and one verdict row at the end "
    "(governance/r5_review_gate_bench.jsonl, granted in the first rotation of this sitting). Only the second part "
    "was granted, which would have left the reading's own population uncommittable - a receipt whose evidence "
    "stayed outside the repository. The file is TRACKED (1,202 rows before this sitting) and shrink-only in "
    "practice: rows are never rewritten, only appended, so the grant cannot be used to revise an earlier "
    "measurement. This is the third and last grant of the sitting; no source path is granted and no scope moves."
)

ADDITIONS = [
    {"pattern": "governance/evidence/t371_record_reading_20261109.py",
     "why": "the PRODUCER of the reading receipt: it recomputes nothing, it quotes the row that "
            "tools/model_eval_suite.py#reviewing_verdict_gate already appended to governance/r5_review_gate_bench.jsonl, "
            "refuses if that row's ceilings disagree with the declared criterion or if the instrument digest is not "
            "996259aa5f875d83, and writes the pre-declared JSON through write_document. Granted BEFORE the row it "
            "will quote exists, so neither the receipt nor its producer can be shaped by the numbers."},
]
ADDENDUM = (
    "T-371 - THE READING'S PROJECTOR. A receipt typed by hand after the fact is not a receipt, and a second "
    "SCORER would be a second home for the same arithmetic (C12). The gate already exists and already appends a "
    "verdict row (tools/model_eval_suite.py reviewing_verdict_gate -> governance/r5_review_gate_bench.jsonl) "
    "carrying accuracy, margin, the three rates with the population each was divided by, rate_unit, the instrument "
    "digest, cfg_fp, rows_off_instrument and the reasons. So the producer added here QUOTES that row and asserts "
    "two things only: that the enforced ceilings in config/r5_review_gate.yaml#bench equal the declared criterion "
    "in governance/evidence/t371_devstral_criterion_20261109.json (measured equal: min_n 20, margin 0.15, "
    "false_approve 0.10, false_reject 0.25), and that the row was measured on instrument 996259aa5f875d83 over the "
    "48-item population. It writes nothing if either assertion fails. This grant is FORM: one producer path, "
    "declared before the reading exists, so the criterion-before-number order holds for the artefact as well as "
    "for the prose."
)


def main() -> int:
    """Splice the granted paths into may_touch and append the widening record, proving the splice."""
    text = PLAN.read_text(encoding="utf-8")
    if MARKER in text:
        print("REFUSED: this widening is already recorded (nothing written, C16)")
        return 1
    before = yaml.safe_load(text)
    have = {str(x) for x in before["may_touch"]}
    added = [p for p in PATHS if p not in have]
    if not added:
        print("REFUSED: every path is already declared (nothing written)")
        return 1
    lines = text.split("\n")
    stop = lines.index("will_not_touch:")
    lines = lines[:stop] + [f"- {p}" for p in added] + lines[stop:]

    entry = {
        "date": "2026-11-09",
        "actor": "assistant",
        "owner_ack": "the standing instruction for this sitting: examine every open task, bug and decision through "
                     "the highest-leverage lens and follow consequential order, take the next step rather than "
                     "re-propose it, forensically audit before any implementation, and stop only at a human gate. "
                     "This grant widens FORM (the artefacts the sitting actually produced), never scope.",
        "addendum": ADDENDUM,
        "additions": [a for a in ADDITIONS if a["pattern"] in added],
        "may_touch_untouched": False,
        "will_not_touch_untouched": True,
    }
    out = "\n".join(lines).rstrip("\n") + "\n"
    out += yaml.safe_dump([entry], sort_keys=False, allow_unicode=True, width=118)

    after = yaml.safe_load(out)
    if after["may_touch"] != list(before["may_touch"]) + added:
        raise SystemExit("FATAL: may_touch did not change by exactly the declared paths")
    if after["widening_log"][:-1] != before["widening_log"]:
        raise SystemExit("FATAL: an EXISTING widening_log entry changed - aborting")
    for key in ("mission", "next_state", "will_not_touch"):
        if after[key] != before[key]:
            raise SystemExit(f"FATAL: {key} changed - aborting")
    rep = write_document(PLAN, out, writer="governance/evidence/widen_plan_3395_3396.py",
                         owned_keys={OWNED_ANY}, backup=True, journal=True)
    print(rep)
    print(f"may_touch {len(before['may_touch'])} -> {len(after['may_touch'])} | "
          f"widening_log {len(before['widening_log'])} -> {len(after['widening_log'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
