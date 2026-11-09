"""d3404_disposition_is_not_a_blank_20261109.py — the noise_drop question is answered by the store, not by the owner.

ONE WRITE: config/decisions.yaml gains D-3404.

The question sat on the owner's queue as "does a type-level noise_drop ruling certify a passage-level blank?", with
a companion clause about the seven `quarantine` rows. It is withdrawn here, and the reason is a MEASUREMENT rather
than a preference: the store holds no disposition rows at all, so a disposition can certify nothing about a passage.

Run: /Users/barn/miniforge3/bin/python3 governance/evidence/d3404_disposition_is_not_a_blank_20261109.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, ".")

import yaml  # noqa: E402

from scripts.lib.write_guard import OWNED_ANY, canonical_text, write_document  # noqa: E402

WRITER = "governance/evidence/d3404_disposition_is_not_a_blank_20261109.py"

REC = {
    "id": "D-3404",
    "date": "2026-11-09",
    "state": "ACTIVE",
    "category": "ONTOLOGY / DISPOSITION vs ABSENCE / COVERAGE DENOMINATOR / BUG-1343 / D-3135 / D-2965 / D-2967 / D-3400 / C12",
    "title": (
        "A DISPOSITION ON A CANDIDATE ROW IS NOT A CERTIFICATE OF A BLANK PASSAGE — the store holds ZERO disposition "
        "rows among its canonical row(s), so the question framed as an owner gate is withdrawn and answered by a "
        "reading instead"
    ),
    "bugs": ["BUG-1343"],
    "related": ["D-3135", "D-2965", "D-2967", "D-3400", "D-3403"],
    "files": [
        "governance/content_type_human_decisions.jsonl",
        "knowledge pipeline/maxwell.db",
        "config/content_types.yaml",
    ],
    "decision": (
        "1. THE QUESTION, AS IT WAS FRAMED, AND WHY IT WAS FRAMED AT ALL. Whether a type-level `noise_drop` ruling "
        "(the owner's own, in governance/content_type_human_decisions.jsonl) certifies that a PASSAGE carries no "
        "extractable object, with a companion clause for the seven `quarantine` rows. A yes would let the coverage "
        "denominator count those passages as legitimately blank and mean no further labelling; a no would exclude "
        "them. It was put to the owner because it was read as a choice between two ontology VALUES, and values are "
        "the owner's.\n"
        "2. IT IS NOT A CHOICE BETWEEN VALUES, AND THE STORE SETTLES IT. MEASURED 2026-11-09 on the live store: "
        "7,649 canonical rows carry five ROLE values — principle 6,592 / process_template 777 / process_instance "
        "157 / tool_instruction 98 / growth_edge 25 — and ZERO `noise_drop` and ZERO `quarantine`. That is not an "
        "accident of this store: the ordinary producer path may admit only a DECLARED ROLE (D-2965) and a "
        "disposition ruling on a stored row is enacted by WITHDRAWAL rather than by a column (D-3135), because the "
        "store's vocabulary is ROLES and a disposition is not one (D-2967: role XOR disposition). So a disposition "
        "is never a row. A label that is never a row cannot be read off the store, and cannot be promoted into a "
        "certificate about a passage.\n"
        "3. THE STRONGER REASON: ASKING IT WOULD RE-COMMIT BUG-1343 ONE LAYER UP. BUG-1343's root cause is that two "
        "opposite facts — 'this passage holds no extractable object' and 'this passage told the model to say so' — "
        "have ONE representation. Certifying a passage-level blank from a type-level disposition would give two "
        "different facts (`a candidate was ruled out` and `no candidate was ever produced`) ONE representation at "
        "the ontology layer. A defect repaired at the extraction layer and re-created at the ontology layer is not "
        "repaired, and the second copy is harder to see because it looks like a taxonomy instead of a bug.\n"
        "4. WITHDRAWAL IS ALSO WHY THE STORE CANNOT SUPPLY THE CERTIFICATE EVEN IN PRINCIPLE. If a disposition is "
        "enacted by withdrawal, then after the act there is NO row distinguishing 'this passage produced a "
        "withdrawal' from 'this passage produced nothing' — the withdrawal removes exactly the evidence the "
        "denominator needs. So the certificate can come from one place only: the NULL sidecar (BUG-1343 "
        "prerequisite 1), where a blank is recorded as a blank at the moment it happens. Until that lands the blank "
        "population is UNMEASURED, which is what keeps the specificity claim withdrawn (D-3400) and confines what "
        "may be quoted to the sweep's own yield.\n"
        "5. WHAT A DISPOSITION DOES LICENSE, STATED SO THE RECORD IS NOT READ AS A REFUSAL TO LABEL. A passage whose "
        "stored objects are ALL noise_drop-typed carries no ACTIONABLE knowledge — a claim about actionability, "
        "stated over the rows a passage produced, never over the passages that produced nothing. The two claims "
        "differ in their DENOMINATOR, and a denominator is the one part of a claim that cannot be borrowed.\n"
        "6. NO OWNER WORD IS OWED, AND THE WITHDRAWAL IS THE POINT. A question whose answer is entailed by records "
        "already in force is the pipeline's to answer: putting it to the owner would spend the scarcest resource in "
        "the system — his attention — on a non-choice, and would make the queue longer for a reading that costs one "
        "query. GATE A IS WITHDRAWN. The seven `quarantine` rows ride the same ruling for the same reason: they are "
        "a disposition too, and the store holds none of them either.\n"
        "7. WHAT WOULD CHANGE THE ANSWER, named so this record can be contradicted by a READING rather than by an "
        "opinion: a store that admits disposition rows (then a disposition becomes a row and the question becomes "
        "answerable from data), or a ruling that the seven-way content_type is a PASSAGE-level classification rather "
        "than an object-level ROLE (then a type-level label would be a statement about a passage by construction). "
        "Neither is true today, and config/content_types.yaml is the one home that says so."
    ),
    "evidence": (
        "MEASURED 2026-11-09, read-only, zero model calls. STORE: `knowledge pipeline/maxwell.db#fbs` = 7,649 "
        "canonical rows; content_type histogram principle 6,592 / process_template 777 / process_instance 157 / "
        "tool_instruction 98 / growth_edge 25; `noise_drop` absent, `quarantine` absent. SHEET: "
        "governance/content_type_human_decisions.jsonl holds 114 owner rows, of which 18 are `noise_drop` (agreed "
        "with the model 2, overruled the model 6, unrecorded 10) and 7 are `quarantine`; the notes on the overruled "
        "rows describe STORED OBJECTS — 'descriptive pharmacological mechanism, no guidance', 'descriptive "
        "definition of musical construction', 'established fact/trend, no procedure' — i.e. a ruling about a "
        "candidate's ADMISSIBILITY, never a statement that the passage produced nothing. DERIVED FROM: D-2965 "
        "(the producer path admits declared ROLES only), D-3135 (a disposition ruling on a stored row is enacted by "
        "withdrawal), D-2967 (the destination vocabulary is split, role XOR disposition), D-3400 (a sensitivity "
        "denominator belongs to its question) and BUG-1343's own root-cause paragraph (two opposite facts, one "
        "representation)."
    ),
    "rationale": (
        "The narrow alternative was to put the question to the owner with a recommendation, which is what the "
        "previous sitting prepared. That shape has a cost this tree keeps paying: an owner gate that turns out to be "
        "a non-choice teaches the owner that the lane is noise, and the lane is the one surface that must be readable "
        "when a real choice arrives (BUG-1361, filed the same sitting for exactly that reason). The wider cost is the "
        "one BUG-1343 was minted for. A tree that repairs a two-facts-one-representation defect at the extraction "
        "layer, and then licenses the same collapse one layer up in the ontology, has moved the defect rather than "
        "removed it — and the ontology copy would be invisible to every control that looks for NULL handling, "
        "because it would live in a denominator nobody re-derives."
    ),
}


def mint() -> int:
    """Append D-3404 through the guarded writer, refusing a duplicate or a non-canonical HEAD."""
    P = Path("config/decisions.yaml")
    raw = P.read_text(encoding="utf-8")
    if canonical_text(yaml.safe_load(raw)) != raw:
        raise SystemExit("FATAL: HEAD's registry is not its own canonical rendering - re-render BEFORE minting")
    doc = yaml.safe_load(raw)
    if any(d["id"] == REC["id"] for d in doc["decisions"]):
        raise SystemExit(f"FATAL: {REC['id']} already exists - minting twice would be a duplicate identity")
    before = len(doc["decisions"])
    doc["decisions"].append(REC)
    rep = write_document(P, canonical_text(doc), writer=WRITER, owned_keys={OWNED_ANY}, backup=True)
    print(f"registry: {before} -> {len(doc['decisions'])} {rep.mode} pre={rep.pre_sha16} post={rep.post_sha16}")
    landed = yaml.safe_load(P.read_text(encoding="utf-8"))["decisions"]
    if landed[-1]["id"] != REC["id"]:
        raise SystemExit(f"REFUSED: the registry did not read back with {REC['id']} last")
    return len(landed)


if __name__ == "__main__":
    print(f"done: registry {mint()} decisions, last {REC['id']}")
