#!/usr/bin/env python3
"""standing_acceptance.py — the CLASS authorisation's readers (D-3452), and nothing else.

WHY THIS IS A MODULE AND NOT MORE LINES IN THE APPLIER. MEASURED 2026-11-12: `scripts/apply_admission.py` stood at
92,645 chars and the R5 deep tier's declared floor is `max_source_chars: 100000`, anchored to a measurement (an
8-bit-sized file returned APPROVE; a 152,853-char file returned HTTP 400 — a crash the gate refuses to record as a
verdict). Adding the class word in place took it to 100,255: a file that **cannot be reviewed at all**, which is a
worse state than a file whose lines are spread across two homes. The extraction is not tidying — it is the difference
between a reviewable act and an unreviewable one, and it leaves the applier headroom for the next repair.

WHAT LIVES HERE. The three readers a standing word needs before it may write anything:
  * `plan_prefix_of`   — the door's plan prefix, from the declaration the applier was handed (C12: no reach-across);
  * `policy`           — the class block itself, read FAIL-CLOSED (absent is FATAL, `enabled` must be a real bool);
  * `guards`           — the four ways the delegation could become wider than the class it names.

WHAT DOES NOT LIVE HERE, ON PURPOSE. No signature is written, no plan is read, no row is selected, no file is
touched. Writing the word stays in the applier, so the ownership of the act does not move (C21: this is a policy
reader behind the same writer).

THE `error` AND THE TWO CALLABLES ARE INJECTED, never imported. The applier's refusal type is `ApplierError`, which
is the applier's own; importing it here would make this module and its caller a cycle. Injection is this tree's own
idiom for exactly this (plan_admission.py's `not_a_work_kinds(entry, root, error)`), and it has a second benefit:
every refusal in this module can be exercised without the applier's whole fixture.
"""
from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

#: The keys a class word MUST declare. A subset would be a delegation whose edges nobody wrote down (D-3038).
REQUIRED_KEYS = ("authority", "owner_word", "enabled", "command", "scope", "signs_as", "modes", "never", "revoke")


def plan_prefix_of(decl: dict[str, Any], error: type[SystemExit], policy_name: str) -> str:
    """The door's plan prefix, from the declaration the applier was handed (never a reach into another module)."""
    value = str(decl.get("plan_prefix") or "").strip()
    if not value:
        raise error(f"FATAL: {policy_name}#source_library.admission.plan_prefix is not declared — the standing "
                    f"word has to name the door's CURRENT plan and the prefix is its only home (C12)")
    return value


def policy(block: Any, error: type[SystemExit], policy_name: str) -> dict[str, Any]:
    """THE CLASS AUTHORISATION, read fail-closed from its one home.

    THE RISKY READING A DELEGATION CAN MAKE IS ENABLED-BY-DEFAULT, so every field is required, `enabled` must be a
    real bool (a truthy "yes" would switch a delegation on by accident, C12d), and an ABSENT block is FATAL rather
    than a revocation — deleting a declaration is a silence, and a silence must never read as a decided state
    (D-3038). A revocation is `enabled: false`: one line, loudly refused with its own sentence.
    """
    if not isinstance(block, dict) or not block:
        raise error(
            f"FATAL: {policy_name}#source_library.admission.standing_acceptance is not declared — the class word "
            f"(D-3452) has one home and an absent one is a silence, never a revocation. Declare it with "
            f"`enabled: false` to revoke, or with `enabled: true` to delegate (C12/D-3038)."
        )
    missing = [key for key in REQUIRED_KEYS if key not in block]
    if missing:
        raise error(f"FATAL: standing_acceptance does not declare {missing} (C12: an absent value is FATAL and never "
                    f"defaulted)")
    if not isinstance(block["enabled"], bool):
        raise error(
            f"FATAL: standing_acceptance.enabled is {block['enabled']!r} — only the BOOLEANS true/false are "
            f"declarations here: a truthy string would delegate an owner's word by accident (C12d)"
        )
    if list(block["modes"]) != ["all"]:
        raise error(f"FATAL: standing_acceptance.modes is {block['modes']!r} — a class word is `[all]` and nothing "
                    f"else: selecting rows IS the per-row judgement being delegated")
    return block


def guards(plan_path: Path | None, decl: dict[str, Any], who: str, mode: str, rows_path: Path | None, *,
           error: type[SystemExit], policy_name: str, newest_fn: Callable[[str, str], Path | None],
           identity_fn: Callable[[dict[str, Any]], str]) -> dict[str, Any]:
    """EVERY CONDITION A STANDING WORD MUST MEET, proved before anything is written.

    Four guards, each one a way the delegation could become wider than the class it names: it may speak only for the
    door's CURRENT plan (a historical plan is a BATCH, and a batch takes a batch word), only as the DECLARED identity
    (a process may never acquire a name — this path cannot create the identity file), only over the WHOLE plan (a
    hand-picked subset IS the per-row judgement being delegated), and only while a human-set boolean is true.
    """
    block = policy(decl.get("standing_acceptance"), error, policy_name)
    if not block["enabled"]:
        raise error(
            f"REFUSED: the standing word is REVOKED — standing_acceptance.enabled is false ({block['authority']}). "
            f"Record a human word instead: `{decl['command']} --sign --as <your name>`. Existing signatures stand: "
            f"a word already spent is a fact, not a setting."
        )
    if mode != "all" or rows_path is not None:
        raise error(
            f"FATAL: a standing word may not select rows (mode={mode!r}, rows={rows_path!r}) — the class the door "
            f"proved is the whole plan, and a hand-picked subset is the per-row judgement this delegation replaces"
        )
    declared = identity_fn(decl)
    if not declared:
        raise error(
            f"FATAL: no owner identity is declared ({decl['accept_by_identity']}) and a standing word signs as the "
            f"DECLARED identity only — a delegation may never be the act that invents a signer. Give the word once "
            f"by hand (`--sign --as <your name>`), and every later batch can be signed standing."
        )
    if who and who.strip() and who.strip().lower() != declared.lower():
        raise error(f"FATAL: this would sign as {who!r} while the declared identity is {declared!r} — a standing "
                    f"word carries the declared name or it refuses (D-3072)")
    live = newest_fn(plan_prefix_of(decl, error, policy_name), ".json")
    if live is None or plan_path is None or live.resolve() != Path(plan_path).resolve():
        raise error(
            f"FATAL: a standing word authorises the door's CURRENT answer and {plan_path} is not it "
            f"(newest: {live.name if live else 'none'}) — a historical plan is a batch, and a batch takes a batch "
            f"word (`--sign --as`). Re-derive: python3 scripts/plan_admission.py --plan"
        )
    return block
