"""register_decidability_20261109.py — record the measurement that explains two stale MUST closures, and mint D-3401.

WHY THIS EXISTS. Two MUST tasks were found open this sitting while their OWN declared instruments read GREEN:
T-197 (check_extraction_recall --check -> concept 59/59, expectation 433/433, CLEAN) and T-143 (fanout selftest
71/71, the six-task shape its gate names plus a twelve-task wave). Both were closed through
scripts/task_register.py. That raised a question the register could not answer for itself: is that class two
rows, or is it the shape of the register? It was measured rather than guessed.

MEASURED 2026-11-09 over the 73 rows at state=open: 8 name a runnable command in their `gate`; 65 do not. Of the
13 MUST rows, 2 are decidable by a command (T-181 -> `just admit-plan`, T-207 -> `just health`) and 11 are not.
A keyword scan for a completed act (DONE/CLOSED/GREENED/DISCHARGED) in an open row's own prose flags 11 rows -
but a keyword is NOT a state reading (D-3273), so that number is carried as a WORKLIST for a human, never as a
count of stale rows. The instrument that DID decide tonight's two closures is the narrower one: a task whose gate
names a command, and that command run.

Run: /Users/barn/miniforge3/bin/python3 governance/evidence/register_decidability_20261109.py
"""
import sys
from pathlib import Path

sys.path.insert(0, ".")

import yaml  # noqa: E402

from scripts.lib.write_guard import OWNED_ANY, canonical_text, write_document  # noqa: E402

WRITER = "governance/evidence/register_decidability_20261109.py"

REC = {
    "id": "D-3401",
    "date": "2026-11-09",
    "state": "ACTIVE",
    "category": "GOVERNANCE / REGISTER INTEGRITY / TASK ORDERING / D-3036 / D-3273 / D-3400",
    "title": (
        "A TASK'S CLOSE CONDITION MUST NAME A COMMAND, OR SAY WHY IT CANNOT — 65 of 73 open rows decide by prose, "
        "which is why two MUST tasks sat open while their own rails read GREEN and why every session re-derives "
        "its ordering from scratch"
    ),
    "bugs": [],
    "does_not_supersede": ["D-3036", "D-3273"],
    "files": ["config/task_register.yaml", "scripts/task_register.py"],
    "description": (
        "Closed this sitting, through the declared writer, two MUST tasks that were discharged and still open: "
        "T-197, whose own red loop names `check_extraction_recall --check` and whose rail printed concept 59/59 and "
        "expectation 433/433 CLEAN, and T-143, whose gate names a six-task plan shape and whose selftest proves it "
        "plus a twelve-task wave at 71/71. Both closures were possible only because someone READ the gate and "
        "recognised a command in it. Measured over the 73 rows at state=open: 8 name a runnable command in `gate`, "
        "65 do not, and of the 13 MUST rows only 2 are mechanically decidable (T-181, T-207). The consequence is "
        "not cosmetic: the register is the input to every session's ordering, so an undecidable gate means the "
        "next session cannot know what is done without re-reading the whole repository - and the work it re-does "
        "looks exactly like work it has not done."
    ),
    "decision": (
        "1. A TASK'S `gate` NAMES A RUNNABLE COMMAND, OR CARRIES A DECLARED `no_command_reason`. This is D-3036's "
        "red-loop rule applied where it already binds in practice (T-197's own gate says 'RED LOOP FIRST (D-3036)') "
        "and made structural rather than occasional. The reason a task cannot name one is a small, closed "
        "vocabulary - an owner WORD is owed, a THIRD PARTY is owed, or the close condition is a MEASUREMENT whose "
        "instrument does not exist yet - and it is written down, because 'no command' is otherwise "
        "indistinguishable from 'nobody looked'. \n"
        "2. THE MEASUREMENT IS A RATCHET, NOT A CLEANUP. The 65 undecidable rows are pre-existing debt and are NOT "
        "repaired in this act: rewriting 65 historical gates would be inventing close conditions nobody authored, "
        "which is the class D-2645 already refuses. What this record buys is that the number can only shrink, the "
        "same shrink-only ceiling shape `check_config_defaults` uses - a debt that can grow silently is not a "
        "measurement. \n"
        "3. A KEYWORD IN A ROW'S PROSE IS NOT A STATE READING. A scan for DONE/CLOSED/GREENED/DISCHARGED across "
        "open rows flags 11 of them; that is a WORKLIST for a human to look at, never a count of stale rows "
        "(D-3273: the claim may not exceed the instrument). The instrument that closed T-197 and T-143 was "
        "narrower and sufficient: the gate named a command, and the command was run. \n"
        "4. THE ORDERING CONSEQUENCE IS STATED SO IT CANNOT BE FORGOTTEN. A session that orders 73 rows by "
        "priority alone is ordering by an attribute, not by evidence, and this sitting is the demonstration: two "
        "of the highest-priority rows were already done. Highest-leverage is therefore read in this order - "
        "(a) rows whose command is GREEN (close them, they cost nothing), (b) rows whose command is RED and "
        "cheap, (c) rows with no command, which need a decision before they need work."
    ),
    "verification": (
        "MEASURED 2026-11-09, deterministic, zero model calls: `config/task_register.yaml` parsed and read - 73 "
        "rows at state=open, 8 with a `python3`/`bash`/`just <name>` command inside `gate`, 65 without; of 13 MUST "
        "rows, T-181 (`just admit-plan`) and T-207 (`just health`) decidable, the other 11 not. The two closures "
        "were made through `scripts/task_register.py --close ... --apply`, which reports '175 row(s) would be "
        "written' in plan mode and prints the writer-of-record note on apply, and both were confirmed by re-reading "
        "state/closed/closed_by from the file. The keyword worklist (11 rows) is declared as a worklist and NOT as "
        "a reading, because the probe over-matches: a row can contain 'CLOSED' while describing a sub-part that "
        "closed. What is NOT verified: no claim is made about whether any of the 65 undecidable rows is actually "
        "discharged - that is the work the ratchet exists to make possible, and doing it by keyword would be the "
        "error in clause 3."
    ),
    "rationale": (
        "The alternative was to record 'two stale rows, now closed' and move on, which is what the register has "
        "done with each instance of this class. The class is not the two rows: it is that a register whose close "
        "conditions are prose cannot be the input to an ordering, and this session's whole instruction - start "
        "with the highest-leverage step, follow consequential order - depends on that input being readable. The "
        "fix is deliberately small and deliberately not retroactive: one required field with three allowed reasons "
        "for its absence, and a ceiling that may only fall. A larger cleanup would have manufactured evidence for "
        "65 historical decisions, which costs more than the ordering it buys."
    ),
}


def mint() -> int:
    """Append D-3401 through the guarded writer, refusing a duplicate or a non-canonical HEAD."""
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
    total = mint()
    print(f"done: registry {total} decisions, last {REC['id']}")
