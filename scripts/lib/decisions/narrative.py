"""The NARRATIVE leg of a governance act: does this record's DECISION-LOG block exist, and is it THIS record's?

WHY THIS MODULE EXISTS (R-29 / D-3321, desync #1). A decision is TWO acts — the record in `config/decisions.yaml`
and the prose in `DECISION-LOG.md` — and only the record had a WRITER. Prose cannot be derived without inventing
the sitting's voice, so the lag was structural: the log followed the register by however long the next sitting's
memory lasted, and the only reader that could see it was the ladder, AFTER the fact. The fix is not to derive the
prose; it is to make the ACT transactional — the mint refuses to complete unless the narrative is staged beside it
(ArgoCD's reconcile-at-the-source: the drift detector already exists, `gov_sync --check`; what was missing was a
mint that reconciles all of its faces in one transaction).

WHAT IT MAY NOT CLAIM. Naming an id is all this module can check. It cannot tell whether the prose is TRUE, whose
voice wrote it, or whether it says anything worth reading — those are the sitting's acts and no reader here judges
them (D-3273: a verdict may not claim more than its instrument).

ONE HOME FOR THE GRAMMAR. The subject set is `config/decisions_policy.yaml#membership.id_patterns` — the SAME
declaration `scripts/check_decision_membership.py` reads — so the gate that refuses a mint and the rail that
reports a lag cannot disagree about what "naming an id" means (C12/D-2646).
"""

from __future__ import annotations

import re
from typing import Any

#: The block is refused when it is EMPTY: a heading with no body stages a narrative that says nothing, which is the
#: same failure as no narrative at all, one keystroke harder to see.
EMPTY_BLOCK = "the narrative block is empty - a heading with no body stages no reading (D-3321)"


def membership_grammar(policy: dict[str, Any]) -> tuple[list[str], str, list[str]]:
    """The declared narrative grammar: `(id_patterns, log_path, problems)`.

    A missing or empty grammar is a NAMED problem, never a default (D-2644/BUG-487): a gate that reads no pattern
    would accept every block and every absence, which is the vacuous pass this leg exists to prevent.
    """
    block = (policy or {}).get("membership")
    if not isinstance(block, dict):
        return [], "", ["config/decisions_policy.yaml#membership is absent - the narrative leg has no grammar"]
    patterns = [str(p) for p in (block.get("id_patterns") or []) if str(p).strip()]
    log_path = str(block.get("log") or "").strip()
    problems: list[str] = []
    if not patterns:
        problems.append("membership.id_patterns is absent or empty - a join with no subject set reads nothing")
    if not log_path:
        problems.append("membership.log is absent - the narrative's home is a path, and this one is not declared")
    return patterns, log_path, problems


def named_ids(text: str, patterns: list[str]) -> list[str]:
    """Every id NAMED in `text`, normalised and deduped — the ONE reader of the membership grammar.

    The log repeats an id across its tiers (MEASURED), so a subject is a SET. Normalisation is the register's own
    spelling rule, imported by the caller rather than re-implemented here (the module stays free of the registry).
    """
    found: set[str] = set()
    for pattern in patterns:
        for hit in re.findall(pattern, text or "", re.M):
            found.add(str(hit))
    return sorted(found)


def stage_problems(block: str, ids: list[str], patterns: list[str], normalise: Any) -> list[str]:
    """Why this block is NOT the narrative for these records — empty means it is.

    THREE REFUSALS, each of them a way the act could lie. (1) A block that names NO id stages prose nothing can
    join to a record. (2) A block that omits one of the minted ids leaves that record without its narrative while
    the act reports success. (3) A block that names an id NOT being minted creates an ORPHAN — an id the log names
    and the register never minted, which the membership rail reports as a fault and the next reader inherits as a
    typo with a decision-shaped scar.
    """
    if not (block or "").strip():
        return [EMPTY_BLOCK]
    named = {normalise({"id": value}) for value in named_ids(block, patterns)}
    wanted = {normalise({"id": value}) for value in ids}
    problems: list[str] = []
    if not named:
        problems.append("the narrative names no decision id - prose no reader can join to a record is not a "
                        "narrative (D-3321)")
    missing = sorted(wanted - named)
    if missing:
        problems.append("the narrative does not name " + ", ".join(missing)
                        + " - a record minted without its block is the desync this act refuses")
    extra = sorted(named - wanted)
    if extra:
        problems.append("the narrative names " + ", ".join(extra) + ", which this act is NOT minting - that id "
                        "would be an ORPHAN the membership rail reports (D-3321)")
    return problems


def narrative_leg(records: list[dict[str, Any]], block: str, *, patterns: list[str], log_text: str,
                  normalise: Any, apply_now: bool, allow_gap: bool, path_named: bool) -> tuple[list[str], list[str]]:
    """The whole leg as ONE pure decision: `(problems, lines_to_append)`.

    `paths`:
      * `apply_now=False` — preview: nothing is required and nothing is appended.
      * `allow_gap=True` — the declared RESTORE route (`--restore-ids`) mints ids whose narrative predates the rule;
        it is exempt BY DECLARATION, and its exemption is visible in the route's own argument.
      * `path_named=False` on an apply — the mint is REFUSED: this is R-29's whole point.
      * already staged (the log names every id) — nothing is appended and the act continues, so a re-run after a
        failed registry write is safe rather than doubling the prose.
    """
    ids = [str(r.get("id") or "") for r in records if isinstance(r, dict)]
    if not apply_now or allow_gap:
        return [], []
    if not path_named:
        return (["a mint with --apply names no --narrative <file> - the record and its DECISION-LOG block are ONE "
                 "act (R-29/D-3321); stage the block and name it, or preview without --apply"], [])
    problems = stage_problems(block, ids, patterns, normalise)
    if problems:
        return problems, []
    if all(normalise({"id": value}) in {normalise({"id": hit}) for hit in named_ids(log_text, patterns)}
           for value in ids):
        return [], []  # ALREADY STAGED: a re-run after a failed write must not append the block twice
    return [], [line for line in block.rstrip("\n").splitlines()]
