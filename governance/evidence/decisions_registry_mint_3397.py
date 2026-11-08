"""decisions_registry_mint_3397.py - mint D-3397 (the D-3395 reading correction) THROUGH write_guard.

This file is the writer the receipt names. It exists so the attribution in governance/.write_journal (and in the
registry-receipt check) points at bytes that are actually on disk: a receipt naming a writer that is not there is
attribution to nothing (BUG-796). It was first run from /tmp, which is exactly the unattributable shape the rail
exists to refuse, so the script is preserved at its declared path.
"""
import sys
from pathlib import Path
sys.path.insert(0, ".")
import yaml
from scripts.lib.write_guard import OWNED_ANY, canonical_text, write_document

P = Path("config/decisions.yaml")
raw = P.read_text(encoding="utf-8")
doc = yaml.safe_load(raw)
assert canonical_text(yaml.safe_load(raw)) == raw, "HEAD is not canonical"

REC = {
    "id": "D-3397",
    "date": "2026-11-08",
    "state": "ACTIVE",
    "category": "GOVERNANCE / RECORD INTEGRITY / MEASUREMENT DISCIPLINE / D-3273 / D-2655 / D-3395 / BUG-1357 / C16",
    "title": "A READING QUOTED IN A RECORD IS QUOTED FROM ITS LEDGER, WITH ITS n — one sitting after D-3395 was minted, the ledger it cites was found to hold a wider spread and a lower floor than the sentence quoted, so the sentence is CORRECTED here rather than edited in place",
    "bugs": ["BUG-1357"],
    "does_not_supersede": ["D-3395"],
    "files": ["config/decisions.yaml", "governance/engine_batching.jsonl", "governance/buglog.md"],
    "description": (
        "D-3395 recorded the engine-batching readings as 'width 3 = 1.23, 1.25, 1.26, 1.27, 1.28, 1.30x' across "
        "four runs. By the end of the same sitting governance/engine_batching.jsonl held seventeen gate rounds at "
        "width 3 and five at width 6, and reading the ledger back showed the sentence was wrong in two ways. Its "
        "TOP value, 1.30x, appears in no row (the highest warm reading is 1.285x), and its FLOOR, 1.23x, sits above "
        "the real floor of the warm distribution (1.188x). The error was not fabrication and it was not a "
        "transcription slip: it was QUOTING FROM IMPRESSION - a decision written from the readings still in mind "
        "rather than from the file those readings had been written to - and the two artifacts disagreed about the "
        "same measurement within the same hour. An in-place correction was attempted through write_guard, which "
        "REFUSED it: 'decisions changed without being EXTENDED (1492 -> 1492): an artifact declared "
        "mutability=append_only may add records, never rewrite one'. That refusal is correct and is the reason this "
        "record exists rather than a silent edit."
    ),
    "decision": (
        "1. THE CORRECTED READING IS THE LEDGER'S, AND THE LEDGER IS THE INSTRUMENT OF RECORD. Warm gate rounds at "
        "width 3 (n=17, the single 1.559x pre-warm-up round excluded): 1.188x to 1.285x. Informational rounds at "
        "width 6 (n=5): 2.172x to 2.269x. Every row carries its own per-round walls and the engine build, so the "
        "spread can be re-derived by any reader from governance/engine_batching.jsonl alone.\n"
        "2. D-3395's CONCLUSION IS UNAFFECTED and stands in full. The mode is continuous and the 2.2x at width 6 is "
        "the decisive reading; nothing in this correction moves either verdict, because the corrected numbers are "
        "all on the same side of the declared band the record already reported. What is corrected is the PRECISION "
        "of a quoted range, not the finding.\n"
        "3. THE RULE, AND IT BINDS EVERY LATER RECORD. A measurement quoted in a decision, a bug block or a task "
        "evidence field is quoted FROM its ledger with an explicit n and a RANGE - never from memory, never rounded "
        "into a list of favourites, and never as a single cherry-picked value. If the floor of a distribution is "
        "unflattering, the floor is quoted: a range whose bottom is missing is a claim exceeding its instrument "
        "(D-3273), and the cost of that class of drift is that the ledger and the record disagree about the same "
        "hour.\n"
        "4. THE REGISTRY IS APPEND-ONLY AND A CORRECTION IS AN APPEND. A superseding record (D-2655) is the "
        "sanctioned shape for a correction and write_guard enforces it. An in-place edit of a minted record is not "
        "a tool this repository should own, and the refusal it produced is a feature to cite rather than a roadblock "
        "to route around."
    ),
    "verification": (
        "The ledger was read back and every number above re-derived from it: 17 gate rounds at width 3 with the "
        "warm-up-corrected floor 1.188 and ceiling 1.285, five informational rounds at width 6 spanning 2.172 to "
        "2.269, and the single 1.559x round identified as the pre-warm-up run whose defect the warm-up discard "
        "exists to remove. The attempted in-place amendment was REFUSED by write_guard with the append_only "
        "extension rule, which is the mechanism this record relies on; the refused writer was then deleted rather "
        "than left in the tree, because a helper that the substrate refuses by design is dead code (C19)."
    ),
    "rationale": (
        "The alternative was to leave a rounded number in a record that other records cite, on the grounds that the "
        "conclusion held anyway. That is exactly how a registry stops being an instrument: the first imprecise "
        "sentence is harmless and the fourth one is what a reader finds when they check. The repository already has "
        "the apparatus for this - append_only mutability, a refusal that names the sanctioned route, and D-2655 for "
        "the superseding shape - and using it costs one short record while not using it costs the trustworthiness "
        "of every range the next sitting quotes."
    ),
}
doc["decisions"].append(REC)
assert [d["id"] for d in doc["decisions"]][-1] == "D-3397"
text = canonical_text(doc)
rep = write_document(P, text, writer="governance/evidence/decisions_registry_mint_3397.py",
                     owned_keys={OWNED_ANY}, backup=True)
print(rep)
