#!/usr/bin/env python3
"""free_wave_shape_selftest.py — the offline controls for `scripts/lib/free_wave_shape.py` (D-3357 / BUG-1319).

WHY THIS RUNNER EXISTS AT ALL, AND WHY IT IMPORTS ALMOST NOTHING. The standing rule (D-2676) says a rule is not a
rule until a MUTATION has been SEEN to turn its oracle red, and the mutation gate builds its fixture from DECLARED
paths (`scripts/`, `config/`). The scheduler that USES this rule imports the free-tier door, which imports
`pipeline.io_guard` and `agent.adapters.goose.child_env` — MEASURED 2026-11-06: run inside that fixture, its
BASELINE is red for a reason that has nothing to do with any mutation, and the gate rightly refuses to read a red
it cannot attribute (BUG-589: the MISDIAGNOSIS class — is the mutation wrong, or the fixture?). So the control and
its oracle sit on the pure side of the seam, where both are measurable.

    python3 scripts/free_wave_shape_selftest.py            # 9 known-answer controls
    python3 scripts/free_wave_shape_selftest.py --selftest # the same, named explicitly (the house spelling)

No clock, no network, no write, no config: this file proves a pure function and nothing else.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.lib.free_wave_shape import (  # noqa: E402
    DIGEST_CHARS,
    DISTINCT_TASKS,
    MIXED,
    SAME_QUESTION_TRIANGULATION,
    SHAPE_KEYS,
    mixed_refusal,
    task_digest,
    unknown_shape,
    wave_shape,
)

DECLARED = {DISTINCT_TASKS: {"licenses": "each child is its own finding"},
            SAME_QUESTION_TRIANGULATION: {"licenses": "the disagreement"},
            MIXED: {"licenses": "nothing"}}


def selftest() -> int:
    """Every control states a claim a READER could otherwise make from a ledger row alone."""
    cases: list[tuple[str, object, object]] = [
        ("three DIFFERENT tasks are distinct_tasks — N units of work in one wall clock",
         wave_shape(["question A", "question B", "question C"]), DISTINCT_TASKS),
        ("ONE task asked of every child is same_question_triangulation — N drafts, ONE unit of work",
         wave_shape(["one question", "one question", "one question"]), SAME_QUESTION_TRIANGULATION),
        ("a task is compared AFTER stripping, so ' q ' and 'q' are ONE question (not two units of work)",
         wave_shape([" q ", "q"]), SAME_QUESTION_TRIANGULATION),
        ("one child is distinct_tasks — one unit of work, labelled honestly for what it is",
         wave_shape(["only question"]), DISTINCT_TASKS),
        ("two of three repeating is MIXED — the shape that may be cited as neither of the other two",
         wave_shape(["a", "a", "b"]), MIXED),
        ("no task at all is MIXED, never distinct_tasks (an empty ask is not N units of work)",
         wave_shape([]), MIXED),
        ("the refusal NAMES both lawful shapes, so the ask it wants is not left to the reader",
         all(key in (mixed_refusal(MIXED) or [""])[0] for key in (DISTINCT_TASKS, SAME_QUESTION_TRIANGULATION)), True),
        ("NEGATIVE: the refusal does NOT fire on a lawful shape (a rule that always fires is not a rule)",
         mixed_refusal(DISTINCT_TASKS), []),
        ("a shape the policy never declares is a code/config disagreement, and is named as one",
         bool(unknown_shape("nonsense", DECLARED)), True),
        ("that same check passes a shape the policy DOES declare (the control can be green and red)",
         unknown_shape(MIXED, DECLARED), []),
        (f"a question's identity is {DIGEST_CHARS} hex characters — the SAME width the door files (one identity)",
         bool(re.fullmatch(rf"[0-9a-f]{{{DIGEST_CHARS}}}", task_digest("a question"))), True),
        ("every name the rule can return is in the module's own declared vocabulary",
         sorted({wave_shape(["a"]), wave_shape(["a", "a"]), wave_shape(["a", "a", "b"])}), sorted(SHAPE_KEYS)),
    ]
    failed = 0
    for name, got, want in cases:
        ok = got == want
        failed += 0 if ok else 1
        print(f"  [{'PASS' if ok else 'FAIL'}] {name} (got={got}, want {want})")
    print(f"selftest: {len(cases) - failed}/{len(cases)} controls (all offline, no network, no spend)")
    return 0 if failed == 0 else 1


def main(argv: list[str] | None = None) -> int:
    """CLI: the controls. The flag is accepted for the house spelling; running it with no flag does the same."""
    ap = argparse.ArgumentParser(description="offline known-answer controls for the free wave's shape rule")
    ap.add_argument("--selftest", action="store_true", help="run the controls (this is the default)")
    ap.parse_args(argv)
    return selftest()


if __name__ == "__main__":
    sys.exit(main())
