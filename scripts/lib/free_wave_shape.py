#!/usr/bin/env python3
"""free_wave_shape.py — PURE: what a free fan-out wave's SHAPE is, in a closed vocabulary (D-3357 / BUG-1319).

WHY THIS IS ITS OWN MODULE. The shape a wave may be CITED as (D-3273) is a function of its TASKS alone — no clock,
no network, no write, no config. That is exactly the seam this repository splits on (T-221's lesson: "the honest
seam is the part that is PURE by construction"), and it is what makes the rule MUTATION-TESTABLE: the scheduler
that owns the rule cannot be run inside the mutation gate's fixture, because it imports the free-tier door, which
imports `pipeline.io_guard` and `agent.adapters.goose.child_env` — MEASURED 2026-11-06: the fixture copies
`scripts/` and `config/`, so that runner's BASELINE is red for a reason that has nothing to do with any mutation
(a BUG-589 misdiagnosis waiting to happen). A rule that cannot be mutated is prose (D-2676), so the rule moved to
where it can be, rather than living where it cannot.

THE VOCABULARY IS CLOSED AND HAS THREE MEMBERS, because the three cases are exhaustive and disjoint: every child
asks a different question (N units of work), every child asks the SAME question (one unit of work, N drafts of one
answer), or neither. `mixed` exists so that "neither" has a NAME — a wave that is half one shape and half the other
can be cited as whichever of the two a reader prefers, and a name is what lets the scheduler refuse it instead.

WHAT THIS MODULE DOES NOT DECIDE. It does not decide whether a vendor may be reached (the door's question), how
wide a wave may be (`free_delegate_gate.fanout.concurrency`), or what a shape LICENSES (the policy's sentences,
read by the scheduler). It answers one question — which of three shapes is this wave — and it answers it the same
way for every caller (C21).
"""
from __future__ import annotations

import hashlib
from typing import Any

#: The code's vocabulary. `free_delegate_gate.fanout.wave_shapes` declares the same three names with the sentences
#: that give each one meaning; the scheduler holds a LIVE control asserting the two SETS are equal, so a name added
#: on one side and not the other is a failure rather than a silent default.
DISTINCT_TASKS = "distinct_tasks"
SAME_QUESTION_TRIANGULATION = "same_question_triangulation"
MIXED = "mixed"
SHAPE_KEYS: tuple[str, ...] = (DISTINCT_TASKS, SAME_QUESTION_TRIANGULATION, MIXED)

#: How many hex characters of a digest identify a question. Sixteen matches the door's `task_sha256_16`, so one
#: question has ONE identity across the two ledgers (a second truncation width would be a second identity).
DIGEST_CHARS = 16


def task_digest(task: str) -> str:
    """The identity of a QUESTION — computed the same way the door files it, so the two ledgers cannot disagree."""
    return hashlib.sha256(task.strip().encode("utf-8")).hexdigest()[:DIGEST_CHARS]


def wave_shape(tasks: list[str]) -> str:
    """PURE: which of the three DECLARED shapes this wave is, read from the tasks alone.

    A task is compared AFTER stripping, so `' q '` and `'q'` are one question: a wave whose author padded one copy
    is not two units of work, and reading it as two is the exact promotion this function exists to prevent.
    """
    if not tasks:
        return MIXED
    digests = {task_digest(task) for task in tasks}
    if len(digests) == len(tasks):
        return DISTINCT_TASKS
    if len(digests) == 1:
        return SAME_QUESTION_TRIANGULATION
    return MIXED


def mixed_refusal(shape: str) -> list[str]:
    """PURE: the refusal a MIXED wave earns, or nothing. The sentence NAMES both lawful asks, not just the fault."""
    if shape != MIXED:
        return []
    return [f"REFUSED: this wave is MIXED — some children repeat a task and others do not, so it is neither N units "
            f"of work ({DISTINCT_TASKS}) nor N drafts of one ({SAME_QUESTION_TRIANGULATION}). Name the ask you "
            f"actually have: '--jobs' with a DIFFERENT task per child, or one '--task' for every child"]


def unknown_shape(shape: str, declared: dict[str, Any]) -> list[str]:
    """PURE: the refusal a shape the POLICY does not declare earns (a code/config disagreement is not a verdict).

    Both directions are faults, and this function states the one it can see from here: a name the rule returned
    that the policy never declared. The other direction — declared and never returnable — is the scheduler's LIVE
    set-equality control, because only that side knows the whole vocabulary.
    """
    if shape in declared:
        return []
    return [f"CANNOT MEASURE: the rule returned {shape!r} and the policy declares {sorted(declared)} — a code/config "
            f"disagreement is not a verdict"]
