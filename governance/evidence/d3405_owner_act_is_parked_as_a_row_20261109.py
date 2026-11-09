"""d3405_owner_act_is_parked_as_a_row_20261109.py — the R-2 the BUG-1361 block names, and why it could not be born as R-2.

ONE WRITE: config/decisions.yaml gains D-3405.

Run: /Users/barn/miniforge3/bin/python3 governance/evidence/d3405_owner_act_is_parked_as_a_row_20261109.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, ".")

import yaml  # noqa: E402

from scripts.lib.write_guard import OWNED_ANY, canonical_text, write_document  # noqa: E402

WRITER = "governance/evidence/d3405_owner_act_is_parked_as_a_row_20261109.py"

REC = {
    "id": "D-3405",
    "date": "2026-11-09",
    "state": "ACTIVE",
    "category": "GOVERNANCE / OWNER LANE / REGISTER PLACEMENT / BUG-1361 / BUG-842 / BUG-1318 / D-2981 / D-2985 / C12",
    "title": (
        "AN OWNER ACT IS PARKED AS A ROW BEFORE IT IS DISCUSSED — the rule the OWNER LANE depends on; this record IS "
        "the R-2 the bug block names, and the register's own birth gate has refused a new standing rule since "
        "2026-11-02, so the rule lane holds only what was born before it"
    ),
    "bugs": ["BUG-1361"],
    "related": ["BUG-842", "BUG-1318", "D-2981", "D-2985", "D-3404"],
    "files": ["config/task_register.yaml", "scripts/task_register.py", "scripts/gov_sync.py", "config/gov_sync.yaml"],
    "decision": (
        "1. THE RULE, AND IT IS ABOUT PLACEMENT. An owner act is parked as a row with `mover: owner` in "
        "config/task_register.yaml BEFORE it is discussed. The OWNER LANE on every face is DERIVED: gov_sync "
        "partitions the LIVE rows by mover and prints the owner-moved ones under a label that promises 'what ONLY "
        "YOU can move'. So an owner act living in a decision's prose, a chat message or an agent's memory is not "
        "merely undocumented — it is invisible to the one surface built to show it, and that surface then publishes "
        "a zero that reads as 'nothing is owed'. Talking about the act first is how it becomes invisible; the row is "
        "the act's only address.\n"
        "2. THE COROLLARY, WHICH KEEPS THE LANE HONEST IN THE OTHER DIRECTION. Park a row only when the owner can "
        "actually act on it, and when he cannot yet, put the precondition in the row's own gate and say in words "
        "that the word is NOT OWED YET. A lane of rows the owner cannot act on reproduces BUG-842 from the other "
        "side: the owner learns that the lane is noise and stops reading it, and then the one row that mattered is "
        "unread.\n"
        "3. THE SECOND FINDING, FOUND BY TRYING TO OBEY THE FIRST. The rule could not be born as a standing rule. "
        "`scripts/task_register.py` refuses a NEW row whose id is `R-<n>`, with the reason 'a standing rule, not a "
        "unit of work', and it normalises every new row's state to `open` — so after that gate landed (2026-11-02) "
        "there is no route by which a rule row can be created. The rule lane therefore holds exactly one row, R-1, "
        "born 2026-10-13, i.e. only what was born BEFORE the gate. This is the same shape as everything else this "
        "sitting touched: a lane that cannot receive, a declaration with no reader, a control nothing invokes. It is "
        "recorded rather than repaired because the alternative was to hand-append a row to a register whose writer "
        "exists precisely to stop hand-appendices — a two-writers-two-rules defect this tree already paid for once "
        "(BUG-1318/T-353).\n"
        "4. SO THIS RECORD IS THE RULE. D-3405 is the `R-2` the BUG-1361 block names, and a reader who follows that "
        "citation arrives here. A decision is the register of binding policy and is minted through the guarded "
        "writer, so the rule has a home that can actually accept it. What is NOT done: no row is added to the "
        "register's `tasks` list, R-1 is left untouched, and no bypass of the birth gate is introduced.\n"
        "5. WHAT WOULD CHANGE THIS is named so it can be contradicted by a reading rather than by an opinion: a "
        "DECLARED birth path for `R-` rows (who may create one, what state it is born in, and which reader must see "
        "it) — that is a task, and it is not this one. Until such a path exists, a new standing rule is a decision, "
        "and the rule lane's census is not evidence about how many rules are in force."
    ),
    "evidence": (
        "MEASURED 2026-11-09. (a) Every row in config/task_register.yaml that has ever carried `mover: owner` is "
        "`done`, and no live row does, so MASTER-TASK-REGISTER.md printed an empty OWNER LANE on every face — the "
        "derivation is unconditional in scripts/gov_sync.py#derive(). (b) `git log -S 'id: R-1'` dates the only rule "
        "row to 2026-10-13 (commit 0d653d74, D-2981); `git log -S 'a NEW row must be a TASK id'` dates the birth gate "
        "to 2026-11-02 (commit d77306db, T-321/D1). (c) `python3 scripts/task_register.py --add` on a rule record was "
        "RUN, not read: it printed both faults ('a NEW row must be state open', 'a NEW row must be a TASK id'), and "
        "then 'REFUSED: nothing was written (C16)'. (d) `config/gov_sync.yaml#task_movers` declares [owner, pipeline] "
        "and `face_owner_lane_label` is the lane's one home; the lane is therefore a working instrument whose input "
        "class was never populated, not a stub."
    ),
    "rationale": (
        "The narrow alternative was to leave the rule in the bug block's remedy list, which is where this sitting "
        "started. That is exactly the defect the rule forbids: a governance instruction that lives inside a bug's "
        "prose is readable by an agent who happens to open that bug and invisible to every surface that computes. The "
        "wider cost is the one this sitting paid: an owner reading his own register asked what he was supposed to do, "
        "and the honest answer — 'nothing, and here is why each of the three things you were told about has been "
        "retired by measurement' — took a forensic pass to establish because no row held any of it."
    ),
}


def mint() -> int:
    """Append D-3405 through the guarded writer, refusing a duplicate or a non-canonical HEAD."""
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
