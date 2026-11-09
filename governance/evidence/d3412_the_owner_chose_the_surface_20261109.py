"""d3412_the_owner_chose_the_surface_20261109.py — mint D-3412.

ONE WRITE: config/decisions.yaml gains D-3412.

D-3411 offered the owner THREE words on the free tier. The owner took the second one, `free surface only`,
in answer to T-368. The row is now closed and its closure_evidence carries the word — but a word that lives
only in a closure cell is read by no instrument, and the two words NOT taken need to be recorded as DECLINED
rather than left looking pending. That gap is the same shape this week produced six times: a decision that
exists somewhere nothing reads.

This record therefore records only what the word BINDS, and its load-bearing clause is a negative: no
consent was signed, so no provider country was added, so the free lane stays ONE seat carrying source-bound
briefs — and it still closes no bug and still does not unblock T-362.

Run: python3 governance/evidence/d3412_the_owner_chose_the_surface_20261109.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, ".")

import yaml  # noqa: E402

from scripts.lib.write_guard import OWNED_ANY, canonical_text, write_document  # noqa: E402

WRITER = "governance/evidence/d3412_the_owner_chose_the_surface_20261109.py"

REC = {
    "id": "D-3412",
    "date": "2026-11-09",
    "state": "ACTIVE",
    "category": "OWNER WORD / FREE TIER / JURISDICTION / D-3411 / D-2898 / D-2939 / C3 / T-368",
    "title": (
        "THE OWNER CHOSE THE SURFACE — `free surface only`: no consent grant was signed, so no provider "
        "country was added and the free lane stays ONE seat carrying source-bound briefs, which closes no bug"
    ),
    "bugs": ["BUG-1340"],
    "related": ["D-3411", "D-3350", "D-3351", "D-2898", "D-2939", "D-3405", "D-3397"],
    "files": [
        "config/task_register.yaml",
        "config/escalation_policy.yaml",
        "governance/evidence/d3412_the_owner_chose_the_surface_20261109.py",
    ],
    "decision": (
        "1. THE WORD, WHERE IT LIVES, AND WHY IT ALSO LIVES HERE. T-368 closed 2026-11-09 with closed_by "
        "owner and the word `free surface only` in its closure_evidence (config/task_register.yaml). This "
        "record does not re-decide it and carries no vote of its own: it exists because A WORD IN A CLOSURE "
        "CELL IS READ BY NO INSTRUMENT, and because D-3411 offered three words without any register of which "
        "one landed. The other two are DECLINED, not pending — `grant consent` was not signed, `privacy lane "
        "only` was not taken. A future session may not read either as still open.\n"
        "2. WHAT WAS NOT SIGNED IS THE ENTIRE CONTENT OF THE CHOICE. The consent screen issues a broad "
        "one-time grant over the jurisdiction in which Maxwell material is processed — the D-2898/D-2939 "
        "shape, an OWNER ACT that no agent may perform on the owner's behalf. Unsigned means the seats "
        "answering 403 consent_required keep answering it and NO PROVIDER COUNTRY IS ADDED to this tree's "
        "surface. That is a statement about WHERE, and a where-statement is never bought to save a minute: "
        "the grant's only product would have been the measured lane D-3411 clause 7 quotes, which is a queue "
        "slower than the local engine.\n"
        "3. THE SURFACE, NAMED AND NOT RE-DERIVED. gemini-3.6-flash:free alone. The brief kinds, the "
        "assertion-kind refusal, the expiry date and the post-expiry lane are READ FROM "
        "config/escalation_policy.yaml#free_delegate_gate and are deliberately NOT restated here (C12, and "
        "this week's four declaration defects all began with a second copy of a rule). The lane's one job is "
        "SOURCE-BOUND external research: material that names no project, no path, no row.\n"
        "4. THE NEGATIVE THAT MUST SURVIVE THIS RECORD. No repository content, no owner data, no secret. "
        "Therefore the word closes NO bug, unblocks NO task, and does not move T-362 — which stays the "
        "critical path exactly as it was before the word was taken. The corollary is the clause that will be "
        "needed later: a session that finds this lane IDLE has found the decision, not a fault, and the lever "
        "is the brief, never the model.\n"
        "5. THE EXPIRY POSTURE IS NOW ZERO-COST, AND THAT IS WHY THIS WORD WAS THE RECOMMENDATION. Nothing "
        "was built, downloaded, wired or scheduled for it, so the switch to the `privacy` lane at the declared "
        "expiry removes nothing that exists. A choice that builds nothing is the only choice that cannot "
        "become future tax when a window closes — the same reasoning that keeps T-363 parked rather than "
        "actioned.\n"
        "6. WHAT WOULD RE-OPEN THE QUESTION, AND WHAT THIS RECORD DOES NOT DO. It re-opens if (a) the owner "
        "signs the grant, in which case ONE rung is wired at its measured width by a NEW row and never by "
        "widening this one; or (b) a brief class appears that is source-bound and repo-free and the lane can "
        "actually serve, in which case that is a brief authored through scripts/derive_brief.py and still not "
        "a bug. It does not widen the ladder, author a brief, download or promote a model, reassign any "
        "severity, restate the sovereignty rule or the brief kinds or the expiry date, and it does not reopen "
        "T-363."
    ),
    "evidence": (
        "THE ACT 2026-11-09: `python3 scripts/task_register.py --close T-368 --by owner --evidence <word>` "
        "followed by --apply wrote config/task_register.yaml (186 rows, updated 2026-11-09, writer "
        "scripts/task_register.py); T-368 now reads state done with closed 2026-11-09, closed_by owner and "
        "the word in closure_evidence, and the OWNER LANE - a DERIVED face, not a cell - no longer lists it. "
        "ZERO network calls and ZERO model calls were made for this word; the only file it changed is the "
        "register. The lane reading it depends on is unchanged from D-3411 clause 7, which is where the "
        "measurements live (roster, rate limit, latency, 403 seat count, reseller verdicts, expiry); they are "
        "named there and not re-quoted here, because a number copied into a second home is a number that will "
        "be wrong in one of them."
    ),
    "rationale": (
        "The narrow alternative was to leave the word in the closure cell and let the next session re-ask the "
        "question — which is precisely how T-368 arrived late: the consent grant was never a row, so the owner "
        "lane read zero while a real decision waited, and the free-tier question got asked anyway, months of "
        "seats later. The wide alternative was to sign the grant and unlock breadth, refused because it buys a "
        "jurisdiction statement to gain a lane that is slower than the hardware already on this desk — and "
        "because a signature that binds the owner is not an efficiency setting. Recording the DECLINED words "
        "is the cheap part and the part most likely to be skipped; skipping it is what makes a settled "
        "question come back as an unresolved one."
    ),
}


def mint() -> int:
    """Append D-3412 through the guarded writer, refusing a duplicate or a non-canonical HEAD."""
    P = Path("config/decisions.yaml")
    raw = P.read_text(encoding="utf-8")
    if canonical_text(yaml.safe_load(raw)) != raw:
        raise SystemExit(
            "FATAL: HEAD's registry is not its own canonical rendering - re-render BEFORE minting"
        )
    doc = yaml.safe_load(raw)
    if any(d["id"] == REC["id"] for d in doc["decisions"]):
        raise SystemExit(
            f"FATAL: {REC['id']} already exists - minting twice would be a duplicate identity"
        )
    before = len(doc["decisions"])
    doc["decisions"].append(REC)
    rep = write_document(P, canonical_text(doc), writer=WRITER, owned_keys={OWNED_ANY}, backup=True)
    print(
        f"registry: {before} -> {len(doc['decisions'])} {rep.mode} pre={rep.pre_sha16} post={rep.post_sha16}"
    )
    landed = yaml.safe_load(P.read_text(encoding="utf-8"))["decisions"]
    if landed[-1]["id"] != REC["id"]:
        raise SystemExit(f"REFUSED: the registry did not read back with {REC['id']} last")
    return len(landed)


if __name__ == "__main__":
    print(f"done: registry {mint()} decisions, last {REC['id']}")
