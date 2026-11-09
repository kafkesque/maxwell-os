"""d3416_an_answer_key_is_not_source_20261109.py — mint D-3416.

ONE WRITE: config/decisions.yaml gains D-3416.

T-362 sharded the verdict fixture's corpus and the commit rail refused it twice: first OVERSIZED (108,438
bytes), then REJECT — because the shard contains deliberate defects and a competent reviewer says so. The
second refusal is the informative one: the rail's question ("is this code for that purpose and SAFE to run")
is about code that RUNS, and an answer key never runs. So the boundary gets a declared material class,
extension-bounded and controlled in both directions, rather than a debt row with a remedy nobody can perform.

Run: python3 governance/evidence/d3416_an_answer_key_is_not_source_20261109.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, ".")

import yaml  # noqa: E402

from scripts.lib.write_guard import OWNED_ANY, canonical_text, write_document  # noqa: E402

WRITER = "governance/evidence/d3416_an_answer_key_is_not_source_20261109.py"

REC = {
    "id": "D-3416",
    "date": "2026-11-09",
    "state": "ACTIVE",
    "category": "COMMIT BOUNDARY / VERIFIER SCOPE / MATERIAL vs SOURCE / D-3415 / BUG-1106 / D-3352 / C12 / C16",
    "title": (
        "AN ANSWER KEY IS NOT SOURCE — the rail asks a question a corpus of deliberate defects can only answer "
        "REJECT, so MATERIAL is a declared class with controls in both directions, never a hole"
    ),
    "bugs": ["BUG-1106"],
    "related": ["D-3415", "D-3414", "D-3352", "BUG-746", "T-221", "T-362"],
    "files": [
        "config/r5_review_gate.yaml",
        "scripts/check_r5_verdicts.py",
        "tools/r5_reviewer_fixture.py",
        "tools/r5_fixture_items/reject.json",
        "tools/r5_fixture_items/approve.json",
    ],
    "decision": (
        "1. THE OBSERVATION THAT FORCED THIS, MEASURED AND NOT IMAGINED. The R5 verdict corpus outgrew the "
        "deep-tier reviewer's declared max_source_chars (117,971 chars against 100000), so the gate answered "
        "INDECISIVE(SIZE_GUARD) with NO verdict. Moving the corpus to data produced ONE 108,438-byte JSON and the "
        "commit rail refused THAT at the same cap (`every staged path under a deep-tier root owes a reviewable "
        "whole file`). Sharding it under the cap produced the third answer and the informative one: "
        "`python3 scripts/r5_review_gate.py --file tools/r5_fixture_items/reject.json` returned REJECT, citing the "
        "first seeded defect - `write_receipt` writes the payload and never reads it back. THE REVIEWER WAS RIGHT. "
        "Half of an answer key is deliberately defective, so a competent reviewer must refuse the file that holds "
        "it; requiring an APPROVE there can only be satisfied by a WORSE reviewer, which is the opposite of what "
        "the rail exists for.\n"
        "\n"
        "2. THE DECLARATION. `config/r5_review_gate.yaml#material_paths` names material that owes no verdict, and "
        "the scope is EXTENSION-BOUNDED on purpose: `tools/r5_fixture_items/*.json` and nothing else. A .py file "
        "dropped in that same directory is still deep-tier source and still owes an APPROVE. The class is read by "
        "`scripts/check_r5_verdicts.py#is_material` and applied ONLY at the commit boundary - a human running the "
        "gate on the file still gets the verdict it gives, because that answer is true and useful.\n"
        "\n"
        "3. WHY NOT THE DEBT REGISTER THAT ALREADY EXISTS. `writer_census.debt` holds exactly one file "
        "(pipeline/stage4_merge.py): under the cap it cannot be reviewed, its remedy is SPLIT (T-221), and the "
        "register is shrink-only so the debt must disappear. An answer key is not temporarily unreviewable, it is "
        "PERMANENTLY so by construction, and its remedy is not a split but a different instrument. Filing it as "
        "debt would be a lie with a remedy nobody can perform, and shrink-only would make the lie permanent.\n"
        "\n"
        "4. WHAT REPLACES THE VERDICT, AND WHY IT IS STRONGER. `tools/r5_reviewer_fixture.py#selftest` refuses an "
        "item that is unattributable (no provenance tier/date/ref), indistinct (a reused id or filename), "
        "unbalanced (the constant-answer baseline stops being 0.50) or unparseable (a gold script that is not "
        "valid Python). And a MISLABELLED item cannot hide, because the corpus produces a reading of its own: a "
        "defect the reviewer approves is a false_approve against a declared ceiling, a clean item it refuses is a "
        "false_reject, and both are published per run (D-3415 clause 5 measured exactly this - one of each on the "
        "first run of the enlarged key, and one of the two was a real authoring defect). The rail that governs "
        "this class is the BENCH.\n"
        "\n"
        "5. THE CONTROLS, IN BOTH DIRECTIONS, BECAUSE ONE DIRECTION IS A HOLE. `scripts/check_r5_verdicts.py "
        "--selftest` now proves four things about the live config: a declared shard owes no verdict; a .py file in "
        "the SAME directory still owes one; a tool outside the class still owes one; and every declared material "
        "pattern is extension-bounded, so a bare directory glob - which would exempt source - fails the control "
        "rather than the tree. The rail also PRINTS the exempt count and names each path, so an exemption that "
        "starts swallowing source is visible in the commit log rather than inferable from a green line.\n"
        "\n"
        "6. WHAT IT DOES NOT DO, INCLUDING THE FAILURE MODE IT ADMITS. It does not touch the verdict rule, the draw "
        "policy, the budget or the ceilings (D-3352 stands exactly as written). It does not exempt any file that "
        "can execute. And it ADMITS this: no reviewer reads the corpus on the way in, so an item that is neither "
        "cleanly clean nor cleanly defective is caught by structure (selftest) and by effect (a candidate's rate "
        "looking wrong), not at the commit boundary. That is declared here rather than left to be discovered, and "
        "it is the same trade the tree already makes for every fixture: the instrument is controlled by its "
        "reading, not by a signature."
    ),
    "evidence": (
        "MEASURED 2026-11-09, three refusals in one sitting, each with its own instrument. (a) SIZE, module: "
        "`scripts/r5_review_gate.py --file tools/r5_reviewer_fixture.py` -> 'INDECISIVE(SIZE_GUARD) (0 model calls): "
        "117971 chars exceeds the declared cap 100000 for tier deep. NO verdict was recorded.' (b) SIZE, one data "
        "file: the commit rail -> 'tools/r5_fixture_items.json OVERSIZED (108438 bytes > declared cap 100000): no "
        "whole-file APPROVE is possible (BUG-746)'. (c) CONTENT, one shard: `--file "
        "tools/r5_fixture_items/reject.json` -> 'VERDICT REJECT ... concern: The function write_receipt writes the "
        "payload to disk but never reads the file back to confirm the write, violating the docstring promise' - "
        "i.e. the reviewer found seeded defect #1 in 1 of 12 items it was given, which is the fixture working. "
        "AFTER THE DECLARATION, the same tree reads: `python3 scripts/check_r5_verdicts.py --selftest` -> 34/34 "
        "controls held, including the four new material controls; the rail prints 'ok R5 commit rail: ... ; 2 "
        "declared NOT SOURCE, no verdict owed: tools/r5_fixture_items/approve.json, "
        "tools/r5_fixture_items/reject.json'. The instrument is unaffected: "
        "model_eval_suite._instrument_fp('reviewing_verdict') still reads 996259aa5f875d83, so the 48-row reading "
        "(acc 0.9375, false_approve 0.0417, false_reject 0.0833) remains a reading of the CURRENT instrument."
    ),
    "rationale": (
        "The narrow alternative was to leave the corpus in one 108 KB shard and declare it debt. That costs one "
        "config line instead of a class, and it lies twice: it says the file will be split when nothing will split "
        "it, and it puts a permanent entry in a shrink-only register whose whole point is that entries disappear. "
        "The other alternative was to raise max_source_chars. That is refused by an existing declaration and by a "
        "measurement (152,853 chars returned HTTP 400), so it would trade a permanent red for a permanent risk of "
        "a verdict that never existed - the exact failure BUG-746 recorded. The class is the smaller claim: it "
        "names what the artifact IS (material, not source), scopes itself to an extension in one directory, and "
        "carries four controls plus a printed manifest, so the failure mode it introduces is a mislabelled file in "
        "a known directory rather than an unreviewed module anywhere in the tree."
    ),
}


def main() -> int:
    """Append D-3416 through the guarded writer, refusing a duplicate or a non-canonical HEAD."""
    path = Path("config/decisions.yaml")
    raw = path.read_text(encoding="utf-8")
    if canonical_text(yaml.safe_load(raw)) != raw:
        raise SystemExit("FATAL: HEAD's registry is not its own canonical rendering - re-render BEFORE minting")
    doc = yaml.safe_load(raw)
    if any(entry["id"] == REC["id"] for entry in doc["decisions"]):
        raise SystemExit(f"FATAL: {REC['id']} already exists - minting twice would be a duplicate identity")
    before = len(doc["decisions"])
    doc["decisions"].append(REC)
    report = write_document(path, canonical_text(doc), writer=WRITER, owned_keys={OWNED_ANY}, backup=True)
    print(f"registry: {before} -> {len(doc['decisions'])} {report.mode} pre={report.pre_sha16} post={report.post_sha16}")
    readback = yaml.safe_load(path.read_text(encoding="utf-8"))
    last = readback["decisions"][-1]["id"]
    print("read back: last id is", last, "| ok" if last == REC["id"] else "| MISMATCH")
    return 0 if last == REC["id"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
