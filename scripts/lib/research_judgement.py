"""The research JUDGEMENT's pure rules: what a verdict is, what makes one INADMISSIBLE, and which one STANDS.

WHY THIS MODULE EXISTS (T-221 / BUG-746). `scripts/research_ref.py` crossed the deep-tier R5 source cap (104,975 B
against a declared 100,000) when the judgement's rules landed, and a file that cannot be whole-file reviewed cannot be
committed - the same wall `scripts/lib/decisions/` was split for. What moved is the part with NO socket and NO write:
the declared knobs, the sequence reading, the standing-order rule and the admissibility test. What did NOT move is the
only function that APPENDS, which stays beside the entry point's own writer identity.

THE CONTRACT, and it is the one the decisions package states: a module here may READ the world and return a PLAN or a
PROBLEM LIST; it may not write, and it may not print a claim as if it had measured something. Every function below is
pure over rows the caller hands it, which is also why the controls can drive them from fixtures with no ledger on disk.
"""

from __future__ import annotations

from typing import Any

from scripts.lib.research_refs import settings

WRITER = "scripts/lib/research_judgement.py"


def brief_knobs() -> dict[str, Any]:
    """The brief's declared knobs - refused rather than invented when the block is absent or incomplete (C12)."""
    block = settings().get("brief")
    if not isinstance(block, dict):
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): config/acquisition.yaml#research_ref.brief is not declared - "
                         "a brief whose ledgers, top-N and verdict vocabulary are code defaults is a brief every "
                         "caller invents for itself (C12)")
    missing = [key for key in ("candidates", "verdicts", "runs", "lanes", "per_door", "resolve_top",
                               "verdict_vocabulary", "min_term_chars", "stopwords", "resolve_attempts")
               if block.get(key) in (None, "", [])]
    if missing:
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): config/acquisition.yaml#research_ref.brief is missing "
                         + ", ".join(missing) + " - a knob nobody declared is a knob no reader can check (C12)")
    return block




# ── THE JUDGEMENT: the third role, written as an APPEND with a judge on it (D-3331) ──────────────────────────
#: A verdict row's shape. It is DELIBERATELY not a candidate column (D-3330): the candidate ledger records what was
#: FOUND, this ledger records what somebody DECIDED, and the two are separate appends so the hand that grades can
#: never rewrite the evidence it grades.
def verdict_knobs() -> dict[str, Any]:
    """The brief's block plus the judgement's three declared rules, refused rather than invented (C12)."""
    block = brief_knobs()
    missing = [key for key in ("verdict_requires_ref", "verdict_why_min_chars", "verdict_supersession")
               if block.get(key) in (None, "", [])]
    if missing:
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): config/acquisition.yaml#research_ref.brief is missing "
                         + ", ".join(missing) + " - a judgement whose admissibility rules are code defaults is a "
                         "judgement every caller makes up (C12)")
    if str(block["verdict_supersession"]) != "latest_wins":
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): verdict_supersession is declared "
                         + repr(block["verdict_supersession"]) + " and this reader implements exactly one rule, "
                         "`latest_wins` - an unimplemented supersession policy is a ledger nobody can order")
    return block


def _seq_of(row: dict[str, Any]) -> int:
    """A judgement's sequence number, or 0 when the cell cannot be read as one.

    WHY 0 AND NOT A REFUSAL. A reader that raised on one corrupt cell would make the whole ledger unreadable, and the
    ledger is the audit trail. 0 is the only value that is SAFE in this direction: it sorts BELOW every readable
    judgement, so a corrupt sequence can never depose a good one - it can only fail to depose (and the audit's own
    count of unreadable lines is what surfaces it).
    """
    try:
        return int(row.get("verdict_seq") or 0)
    except (TypeError, ValueError):
        return 0


def standing_verdicts(rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """The STANDING judgement per candidate: the row with the highest `verdict_seq` (declared: latest wins).

    WHY A SEQUENCE AND NOT A CLOCK. Two judgements recorded inside one second tie on `verdict_at`, and a tie broken
    by file order is a tie nobody declared. `verdict_seq` is assigned by the writer as "one more than the HIGHEST
    sequence this candidate already has", so the standing row is decidable from the ledger alone and a reader never
    needs the writer's clock - the same reason the store is content-addressed instead of time-named. The comparison
    here is STRICT: equal sequences never displace one another, so a torn or hand-edited ledger cannot make the
    later-written line win a tie it never earned.
    """
    standing: dict[str, dict[str, Any]] = {}
    for row in rows:
        candidate = str(row.get("candidate_id") or "")
        if not candidate:
            continue
        prior = standing.get(candidate)
        if prior is None or _seq_of(row) > _seq_of(prior):
            standing[candidate] = row
    return standing


def verdict_problems(*, candidate_id: str, verdict: str, why: str, refs: list[str], judge: str, known: set[str],
                     standing: dict[str, dict[str, Any]], knobs: dict[str, Any]) -> list[str]:
    """Everything that makes this judgement INADMISSIBLE, empty when it may be appended (pure: controls drive it).

    FOUR ADMISSIBILITY REFUSALS, each with the reason it exists: the candidate must be one this lane actually found
    (a verdict on a URL nobody enumerated is an opinion with no evidence base), the word must be one of the declared
    five (a sixth word is a vocabulary nobody proved), the why must clear the floor (a shrug with a label is not a
    judgement), and a verdict that PROPOSES WORK must cite a resolvable ref (that is the provenance spine).

    AND A FIFTH RULE THAT IS NOT ADMISSIBILITY: an IDEMPOTENCE guard. The SAME judge re-appending the SAME word, why
    and refs on the same candidate is refused as ledger inflation - pressing the key twice is not a second opinion.
    It is deliberately scoped to the same judge: a DIFFERENT judge recording the same verdict is CORROBORATION and is
    allowed (R5 - the generator and the verifier are different hands, and two independent hands agreeing is a fact
    worth having on the record).
    """
    problems: list[str] = []
    if candidate_id not in known:
        problems.append("no candidate " + repr(candidate_id) + " in " + str(knobs["candidates"])
                        + " - a judgement on something the lane never enumerated is a judgement about nothing")
    if verdict not in [str(word) for word in knobs["verdict_vocabulary"]]:
        problems.append("verdict " + repr(verdict) + " is outside the declared vocabulary "
                        + str(list(knobs["verdict_vocabulary"])))
    if len(why.strip()) < int(knobs["verdict_why_min_chars"]):
        problems.append("the why is " + str(len(why.strip())) + " char(s) and the declared floor is "
                        + str(knobs["verdict_why_min_chars"]) + " - a judgement nobody explained cannot be re-judged")
    if verdict in [str(word) for word in knobs["verdict_requires_ref"]] and not refs:
        problems.append("verdict " + repr(verdict) + " PROPOSES WORK and carries no ref - the three proposals in "
                        "the vocabulary (adapt / reference / reverse_engineer) may rest only on evidence that "
                        "resolves, while reject and defer may rest on nothing (D-3331)")
    prior = standing.get(candidate_id)
    if prior is not None and str(prior.get("verdict_by")) == judge and str(prior.get("verdict")) == verdict \
            and list(prior.get("refs") or []) == list(refs) and str(prior.get("why")) == why.strip():
        problems.append("this exact judgement by this same judge is already the standing one (verdict_seq "
                        + str(prior.get("verdict_seq")) + ", " + str(prior.get("verdict_at")) + ") - pressing the "
                        "key twice is not a second opinion, and a second judge agreeing is (so name them)")
    return problems


