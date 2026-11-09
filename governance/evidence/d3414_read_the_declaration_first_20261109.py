"""d3414_read_the_declaration_first_20261109.py — mint D-3414.

ONE WRITE: config/decisions.yaml gains D-3414.

Twice in one sitting a remedy was written for a defect that a declaration already forbade, and once a constant was
re-typed as a literal beside the constant itself. The three failures have one shape and one fix, and the fix is an
ORDERING rule rather than a new rail: the tree is already full of readers; what it keeps producing is remedies that
never asked them.

Run: python3 governance/evidence/d3414_read_the_declaration_first_20261109.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, ".")

import yaml  # noqa: E402

from scripts.lib.write_guard import OWNED_ANY, canonical_text, write_document  # noqa: E402

WRITER = "governance/evidence/d3414_read_the_declaration_first_20261109.py"

REC = {
    "id": "D-3414",
    "date": "2026-11-09",
    "state": "ACTIVE",
    "category": "WORK METHOD / SLOP PREVENTION / BUG-482 INVERTED / D-3352 / C12 / D-3034",
    "title": (
        "READ THE DECLARATION BEFORE YOU WRITE THE REMEDY — a rule that already exists is found by asking the file "
        "that would enforce it, never by inferring its absence from the instrument nearest to hand"
    ),
    "bugs": ["BUG-1364", "BUG-482", "BUG-1199"],
    "related": ["D-3352", "D-3413", "D-3410", "D-3273", "D-3034", "T-322"],
    "files": [
        "config/r5_review_gate.yaml",
        "scripts/check_r5_verdicts.py",
        "config/task_register.yaml",
        "governance/buglog.md",
    ],
    "decision": (
        "1. THE RULE. Before a remedy is written for a defect, the DECLARATION THAT COULD ALREADY ENFORCE IT is read "
        "and named in the remedy's own evidence. Not a grep for a keyword - the specific file that would hold the "
        "rule if the rule existed (`config/*.yaml` for a policy, the reader's `certify`/`faults` function for a "
        "judgement, the constant's own module for a name). A remedy whose evidence does not name what it checked, "
        "and what that check returned, is not ready to be a row.\n"
        "2. THE TWO INSTANCES THAT PRODUCED THIS, AND THEY COST REAL WORK. (a) T-370 was born MUST on the inference "
        "that the R5 commit gate could be WAITED OUT, because an append-only ledger never removes an earlier "
        "APPROVE. `config/r5_review_gate.yaml#draw_policy` already declares `terminal: [REJECT]` and "
        "`scripts/check_r5_verdicts.py#certify` already returns `contested` for a digest holding a terminal verdict "
        "beside an APPROVE - the commit is REFUSED unless a reasoned acknowledgement names it. The loophole did not "
        "exist; the row was closed by the reading that falsified it, in the sitting it was born in. (b) A verification "
        "script re-typed the route name `rotate` as a literal while the module exported `ROUTE_ROTATE`, and crashed on "
        "the guess - a constant that existed, re-invented one file away (C12's exact prohibition, committed by the "
        "author of the rule).\n"
        "3. WHY THIS IS BUG-482 ONE LEVEL UP, AND WHY IT KEEPS HAPPENING TO THE SAME SESSION. BUG-482 is 'a "
        "declaration with no caller'. This is 'a caller with no declaration check': an agent with a good observation, "
        "a nearby instrument, and a remedy shaped like the last one it wrote. The failure is not ignorance of the "
        "tree - it is READING THE NEAREST THING. The journal was nearer than the policy; the string was nearer than "
        "the constant; a title was nearer than the record. Every instance today has the same structure: THE "
        "INSTRUMENT THAT WAS CLOSE ANSWERED A NARROWER QUESTION THAN THE ONE BEING ASKED (D-3273).\n"
        "4. WHAT MAKES IT CHECKABLE RATHER THAN ASPIRATIONAL. Two cheap forms, both already in use here: a remedy's "
        "`evidence` cell must name the declaration it read and the reading it got (the register's own required cell, "
        "so this needs no new field); and a claim about a MECHANISM must quote the function or the key, not a "
        "paraphrase - `terminal: [REJECT]` and `certify` -> `contested`, never 'the rail probably refuses'. Neither "
        "is a new rail. Both are the existing writing rules applied one level earlier.\n"
        "5. WHY NOT A RAIL, DELIBERATELY. A rail that asks 'did you read the policy' cannot be built: the honest "
        "mechanical version - does any declaration already name this defect - cannot tell a rule that forbids the "
        "defect from one that merely mentions it, which is the falsified L3 predicate in D-3413 measured one day "
        "earlier. So this stays a rule of method with a writing obligation, and the instrument that enforces it is "
        "the reader who can see a row's evidence cell. Building a rail here would be an over-engineering of the "
        "exact class this rule is about.\n"
        "6. WHAT THIS DOES NOT DO. It does not license a longer investigation before every edit - the rule applies to "
        "writing a REMEDY (a row, a decision, a new script, a config change), not to reading code or running a "
        "measurement. It does not reopen T-370, restate D-3352's draw policy, or re-derive D-3413's lanes; it names "
        "them. And it does not claim the tree has too many rules - it claims the tree has more rules than its agents "
        "consult, which is a different problem with a different fix."
    ),
    "evidence": (
        "INSTANCES 2026-11-09, both measured in this session's own artifacts. (a) T-370 opened and closed the same "
        "day: opened on governance/r5_reviews.jsonl (2 rows for sha256_16 c2a2918ba2dee115, APPROVE then REJECT at "
        "budget 4000), closed after reading `terminal: [REJECT]` in config/r5_review_gate.yaml#draw_policy and "
        "`certify` in scripts/check_r5_verdicts.py, whose `contested` return is the refusal the row claimed was "
        "missing. The correction is published as the third heading under BUG-1364 rather than deleted, because a "
        "retracted inference is evidence about the method. (b) A throwaway verification script hardcoded 'rotate' "
        "beside `scripts/reclaim_audit.ROUTE_ROTATE` and raised ValueError; fixed by importing the constant, then "
        "re-verified 7 of 7 sampled rows against `git cat-file`."
    ),
    "rationale": (
        "The alternative is to treat each instance as carelessness and move on, which is what the tree has been doing "
        "- and the class keeps reproducing in new authors and in old ones. The narrower alternative was to make this "
        "a rail; the measurement that refuses it is in D-3413, where three text-matching predicates were falsified "
        "in one sitting, so a fourth text-matching predicate would be slop with a receipt's shape. The cost of the "
        "rule is one paragraph of evidence per remedy; the cost of not having it is a MUST row built on an unread "
        "file, which is more expensive than the defect it was meant to fix."
    ),
}


def mint() -> int:
    """Append D-3414 through the guarded writer, refusing a duplicate or a non-canonical HEAD."""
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
