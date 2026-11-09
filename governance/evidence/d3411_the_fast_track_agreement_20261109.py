"""d3411_the_fast_track_agreement_20261109.py — mint D-3411.

ONE WRITE: config/decisions.yaml gains D-3411.

The owner asked two questions in one: how do we FAST-TRACK the remaining bugs, and how do we UTILISE the free-tier
cloud API models. This record answers both with a lane map, and its most important clause is a NEGATIVE: the free
tier cannot fast-track a single bug, because every open bug is repository content and repository content may never
leave. The lane it CAN serve already exists and is starved.

Run: python3 governance/evidence/d3411_the_fast_track_agreement_20261109.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, ".")

import yaml  # noqa: E402

from scripts.lib.write_guard import OWNED_ANY, canonical_text, write_document  # noqa: E402

WRITER = "governance/evidence/d3411_the_fast_track_agreement_20261109.py"

REC = {
    "id": "D-3411",
    "date": "2026-11-09",
    "state": "ACTIVE",
    "category": "FAST-TRACK / TRIAGE LANES / FREE-TIER UTILISATION / PARALLELISM CONTRACT / D-3350 / D-3351 / BUG-588 / BUG-1361 / D-3405 / C1 / C3 / P4",
    "title": (
        "THE FAST-TRACK AGREEMENT — the unit is the CLASS and not the row; four lanes each with a receipt shape; "
        "and the free tier's ONE job is brief-bound external research, because every open bug is repository "
        "content and may never leave"
    ),
    "bugs": ["BUG-588", "BUG-1361", "BUG-1340"],
    "related": ["D-3350", "D-3351", "D-3405", "D-3406", "D-3410", "D-3409", "D-3311", "D-3397"],
    "files": [
        "config/escalation_policy.yaml",
        "config/task_register.yaml",
        "scripts/check_gate_oracle.py",
        "governance/bug_status.json",
    ],
    "decision": (
        "1. THE POPULATION, QUOTED FROM ITS LEDGER RATHER THAN RESTATED (D-3397). The census the faces derive from "
        "(`governance/bug_status.json`, parser scripts/bug_status.py) reads 1206 ids: 302 open / 902 closed / 2 "
        "held, and `divergent_n: 0`. The face's severity buckets read 16 CRITICAL / 71 HIGH / 168 MED / 47 LOW. An "
        "INDEPENDENT reading of the same file (first heading at any depth) resolves 15 CRITICAL TITLES and leaves "
        "48 ids whose first heading that parser does not resolve; the 15 named ones are BUG-264, 464, 465, 468, "
        "475, 484, 523, 524, 526, 636, 638, 642, 650, 651, 677. The gap between 15 and 16 is a READER BOUNDARY, not "
        "a finding, and it is stated so nobody reconciles two numbers that were never measuring the same thing.\n"
        "2. THE UNIT IS THE CLASS, NOT THE ROW — AND THAT IS THE WHOLE FAST-TRACK ARGUMENT. 302 rows cannot be "
        "closed one at a time by any sitting; the classes can. This session alone produced six instances of ONE "
        "class without looking for it: BUG-482 (a declaration with no caller), BUG-1361 (a lane that could only be "
        "observed after it was served), BUG-1362 (a retention order in a closed bug's paragraph), BUG-1363 (a gate "
        "no instrument reads), BUG-1315 (a floor read by its old name), D-3409 (a floor copied tenfold wrong). Every "
        "one is the same shape: A RULE THAT EXISTS SOMEWHERE NOTHING READS IT. A remedy for that class closes rows "
        "in batches; a fix per row closes one row and leaves the shape. So triage assigns a LANE, and a lane is a "
        "statement about the REMEDY, never about the severity.\n"
        "3. FOUR LANES, EACH WITH THE RECEIPT THAT PROVES IT CLOSED. L1 ALREADY-LANDED-NEEDS-A-RECEIPT: the fix is "
        "in the tree and only the closure event is missing — evidence is a rail run plus the receipt, and this is "
        "the only lane a delegate may execute unattended. L2 RAIL-EXISTS-RUN-IT: a rail or instrument already "
        "decides the question, so the act is to RUN it and file its verdict (if the rail is red, the bug was never "
        "merely untested — it was reproduced). L3 CLASS-REMEDY: one decision or one rail closes a NAMED SET of rows "
        "at once; the receipt is the decision id plus the row ids it closes. L4 REAL WORK: needs design or authoring "
        "against a specific artifact — the only lane that consumes a sitting, and the only lane where a human's "
        "attention is worth spending. A row that cannot be placed in a lane is itself the finding: it means nobody "
        "can say what closing it would look like (the 67-of-78 undecidable-task measurement, one register over).\n"
        "4. THE ORDER IS L1 -> L2 -> L3 -> L4, WITH CRITICAL REORDERING WITHIN A LANE AND NEVER ACROSS ONE. The "
        "cheap lanes first because they cost evidence, not insight; severity decides which row inside a lane is "
        "touched first, because a CRITICAL that closes by receipt is worth more today than a MED that closes by "
        "design next week. This is the same reasoning that puts the red loop ahead of the fix (D-3036): run what can "
        "be run, then think about what cannot.\n"
        "5. THE FREE TIER'S ONE JOB, STATED AS A BOUNDARY AND NOT AS A CAPABILITY. `free_cloud_ladder.sovereignty_"
        "rule` already declares it and this record does NOT restate the rule: a free tier is assumed to retain and "
        "may train on its inputs, so it may carry ONLY non-proprietary material, and `free_delegate_gate.brief.kinds` "
        "already enumerates the four source-bound kinds plus `hand_authored` (which is an ASSERTION and is refused "
        "on the post-expiry lane). CONSEQUENCE, and it is the whole answer to 'can the free tier fast-track the "
        "bugs': NO. Every open bug is repository content — titles, gates, file paths, code. The free tier cannot "
        "carry ONE of them. Its job is UPSTREAM of bugs: public model cards, vendor pages, benchmark tables, "
        "technique comparisons, a de-identified second opinion — the material that FEEDS a decision this tree then "
        "makes locally. C3 outranks C1 and the $0 invoice never outranks it.\n"
        "6. THE CHANNEL IS ALREADY BUILT AND STARVED, SO THE LEVER IS THE BRIEF AND NEVER THE MODEL. Measured "
        "2026-11-04, before the brief block existed: 29 rows in `governance/free_delegate_fanout.jsonl`, briefs of "
        "276 B, answers of 3 characters. The lane was proven end-to-end and produced nothing, because a 276-byte "
        "brief can only buy a 3-character answer. `scripts/derive_brief.py` is the only CLI that writes a brief and "
        "`scripts/lib/brief_derive.py` derives it from public material at a workable size. So utilisation is a "
        "BRIEF-DERIVATION problem: the same three free providers answered every probe (last health 2026-11-04 "
        "08:33Z: F0 groq / F1 nvidia / F2 zai all OK), and what kept them idle was never availability.\n"
        "7. WHAT THE ROSTER ACTUALLY IS, MEASURED, so '4 or 5 parallel models' is answered once. THREE free "
        "providers carrying TWELVE free model ids (F0 groq: gpt-oss-20b, qwen3.8-27b, gpt-oss-120b; F1 nvidia NIM: "
        "seven; F2 zai: glm-4.7-flash, glm-4.5-flash) plus ONE paid rung (F3 deepseek). The four-tier LADDER is "
        "what '4' counts. It is NOT a parallel pool and must not become one: the measured verdict on the five "
        "reseller keys is xkiro WATCH, blazeapi SKIP, same-three-keys SKIP with the explicit finding 'ONE working "
        "free tier, not three — DO NOT BUILD A PARALLELISED FREE-TIER POOL'. unorouter authenticates and answers and "
        "is still not capacity: **2 requests/MINUTE** (15x stricter than F0 groq's 30 rpm) makes fan-out "
        "structurally impossible at ANY width, latency runs 3.1-49.2 s against 0.16 s on F0 and 1-5 s on the local "
        "engine, and its consent screen issues a BROAD ONE-TIME GRANT over the JURISDICTION where Maxwell material "
        "is processed — an OWNER ACT, never an agent act. With consent not given the usable free surface today is "
        "gemini-3.6-flash:free ALONE.\n"
        "8. THE PARALLELISM CONTRACT, BECAUSE 'PARALLEL' IS WHERE THIS TREE CAN LOSE CORRECTNESS QUIETLY. Repo work "
        "is LOCAL, always: delegate to the local engine, PARTITION BY FILE, one writer per file, and never let two "
        "workers touch one artifact (the same rule that makes stage fan-out safe). A delegate's claim is never the "
        "evidence — the receipt is: the rail that ran, the hash that changed, the row that closed. Free-tier "
        "fan-out is capped at ONE CHILD PER RUNG by P4 and, given the 2 rpm ceiling, a 'pool' of free children is "
        "not a slower version of parallelism, it is a queue with extra steps. And because the exception expires "
        "2026-12-06 (D-3350/D-3351), the fast lane is a WINDOW, not an architecture: whatever this agreement buys "
        "must survive the switch to the `privacy` lane, whose assertion rule already refuses an author's-word brief "
        "by name.\n"
        "9. WHAT THIS RECORD DOES NOT DO. It does not reassign severity, reopen a closed bug, or author a close "
        "condition for any row (authoring one without that bug's history is how slop enters). It does not restate "
        "the sovereignty rule, the brief kinds, the expiry date, the P4 width, or the reseller verdicts — it NAMES "
        "them, because a second copy of a rule is how this week's four declaration defects all began. And it does "
        "not claim the free tier is useless: it claims its usefulness is bounded to material that names no project, "
        "which is the only material a $0 invoice may ever buy."
    ),
    "evidence": (
        "POPULATION 2026-11-09: governance/bug_status.json = 1206 ids / 302 open / 902 closed / 2 held / divergent "
        "0; face buckets 16 CRITICAL / 71 HIGH / 168 MED / 47 LOW; an independent first-heading read resolves 15 "
        "CRITICAL titles and leaves 48 ids unresolved by that parser (a reader boundary, stated). ROSTER: 3 free "
        "providers / 12 free ids / 1 paid rung (config/escalation_policy.yaml#free_cloud_ladder.tiers); last health "
        "run governance/cloud_route_health.jsonl 2026-11-04T08:33:21Z, all three OK. STARVATION: free_delegate_"
        "fanout.jsonl 29 rows, briefs 276 B, answers 3 chars (measured 2026-11-04, quoted in escalation_policy). "
        "CEILINGS: unorouter ratelimit-limit 2 / minute (measured), latency 3.11-49.15 s per sentence, 403 "
        "consent_required on 7 of 12 seats; verdicts xkiro WATCH / blazeapi SKIP / same_three_keys SKIP. EXPIRY: "
        "free_tier_expiry 2026-12-06 with free_tier_post_expiry.lane = privacy. LANE EVIDENCE SHAPE: the six "
        "class instances named in clause 2 are BUG-482, BUG-1361, BUG-1362, BUG-1363, BUG-1315 and D-3409, each "
        "minted or measured in the last seven days."
    ),
    "rationale": (
        "The narrow alternative was to answer 'here are the free models, delegate the bugs to them' — which would "
        "have moved repository content onto a channel this tree's own sovereignty rule forbids, to buy a latency "
        "worse than the local engine and a quota too small to schedule against. The wider alternative was to treat "
        "302 bugs as 302 sittings, which is the same category error one register over: a population counted by rows "
        "whose remedy is counted by classes. The agreement refuses both, and its discipline is the one that has "
        "worked all week: name the lane, name the receipt that proves the lane closed, and put the human's attention "
        "only where a class remedy cannot be written."
    ),
}


def mint() -> int:
    """Append D-3411 through the guarded writer, refusing a duplicate or a non-canonical HEAD."""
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
