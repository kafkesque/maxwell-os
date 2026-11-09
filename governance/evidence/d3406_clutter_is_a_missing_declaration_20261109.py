"""d3406_clutter_is_a_missing_declaration_20261109.py — mint D-3406, the reclaim doctrine and its measurement.

ONE WRITE: config/decisions.yaml gains D-3406.

Run: /Users/barn/miniforge3/bin/python3 governance/evidence/d3406_clutter_is_a_missing_declaration_20261109.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, ".")

import yaml  # noqa: E402

from scripts.lib.write_guard import OWNED_ANY, canonical_text, write_document  # noqa: E402

WRITER = "governance/evidence/d3406_clutter_is_a_missing_declaration_20261109.py"

REC = {
    "id": "D-3406",
    "date": "2026-11-09",
    "state": "ACTIVE",
    "category": "DISK HYGIENE / RETENTION / REDUNDANCY CLASSES / DOC LIFECYCLE / BUG-276 / BUG-1362 / BUG-1361 / D-3013 / D-2714 / R-D410 / C12 / C19",
    "title": (
        "CLUTTER IS NOT A SIZE, IT IS A MISSING DECLARATION — sort by redundancy, never by bytes; the audit that had "
        "to exist before any byte moved, and the finding that most of what looks like bloat is not the pipeline's to "
        "delete"
    ),
    "bugs": ["BUG-276", "BUG-1362", "BUG-1361"],
    "related": ["D-2713", "D-2714", "D-3013", "D-2937", "D-3035"],
    "files": ["config/retention.yaml", "scripts/reclaim_audit.py",
              "governance/evidence/reclaim_receipt_20261109.json", "governance/folder_protocol.md"],
    "decision": (
        "1. WHY SIZE IS THE WRONG AXIS, STATED WITH THE TREE'S OWN NUMBERS. The repository is 70 GB and the four "
        "largest trees are `knowledge pipeline/` 36 GB (the corpus, the store and the model checkpoints — the "
        "mission), `archive/` 26 GB (the tombstone store of removals an owner already ratified, D-2714), "
        "`backups/` 5.4 GB (write_guard's pre-image store, which R-D410 makes evidence) and `backup/` 2.4 GB (the "
        "safe_delete vault). Sorted by size, a deletion order would delete the mission, then the ledger of past "
        "removals, then the evidence. So the audit sorts by REDUNDANCY instead, and redundancy is established by "
        "a READING.\n"
        "2. FOUR CLASSES, ONE ROUTE EACH, AND THE ROUTE IS THE WHOLE POLICY. REGENERABLE — the bytes are a pure "
        "function of a command that reruns in seconds (bytecode, lint/test caches, the 7-day scratch window "
        "folder_protocol.md already declares): deletable. GIT_DUPLEX — a pre-image of a file git TRACKS, so the "
        "object store already holds it: rotatable to the newest N per name. SOLE_COPY — bytes that exist nowhere "
        "else in this tree: the OWNER's word, because that is a decision and not a cleanup. CITED — the name "
        "appears in a register, a decision or a bug: never automatic, because a register that names a byte is that "
        "byte's only claim to being evidence (D-3013: retire the NAME first, delete the BYTES second). CITED "
        "outranks every other class, and a git-duplex claim git cannot substantiate DOWNGRADES to sole copy. Both "
        "of those orderings point at KEEPING, which is the correct direction for a deletion guard to fail.\n"
        "3. THE MEASURED ANSWER TO 'DELETE THE BLOAT'. 2,830 entries classified on 2026-11-09 with 107.7 GiB free "
        "against a declared 150 GiB floor: regenerable 118 MiB, git-duplex 1.09 GiB (of which 1.07 GiB is surplus "
        "over two per name), sole-copy 8.89 GiB, cited 26.24 GiB. So of the ~36 GiB that could plausibly be called "
        "bloat, ONE CLASS WAS DELETABLE TODAY and the rest is either a sole copy or evidence. That is the finding, "
        "and it is not the one the request assumed: the folder is not disorganised so much as UNDECLARED. Nothing "
        "was accumulating because someone was careless; things accumulated because no file said how many of them "
        "there should be.\n"
        "4. WHAT WAS ACTUALLY RECLAIMED, AND THE GUARD THAT EARNED ITS KEEP BEFORE IT COULD HURT ANYTHING. 1,402 "
        "targets, ~124 MiB (temp 138 MB -> 40 MB; 88 bytecode directories to zero), receipt "
        "governance/evidence/reclaim_receipt_20261109.json. 255 targets / 19 MiB were EXCLUDED because a register "
        "names them — among them `temp/OWNER_WORD_register_divergence_20261015.md`, an OWNER WORD record sitting "
        "in a scratch directory that the folder protocol calls auto-purgeable. The guard existed before the act, "
        "which is the only order in which a guard is worth having.\n"
        "5. THE ACT EXPOSED A DEFECT IN ITS OWN INSTRUMENT, FIXED IN THE SAME SITTING. Nine targets were children "
        "of a directory removed in the same pass, so the run reported `1402/1411` — a SHORTFALL that was pure "
        "bookkeeping. A control that reports a failure it cannot have teaches the next reader to discount its "
        "shortfall line, so the plan is now de-duplicated LEXICALLY (a path that is a strict prefix of another "
        "path in the list IS a directory), which also makes the rule testable without a live tree.\n"
        "6. THE DECLARATION IS THE FIX; THE DELETION IS NOT. BUG-276 (RESOLVED 2026-09-19) ordered 'rotate, do not "
        "accumulate' in the same paragraph that fixed the backup path. The path was fixed, the rotation was never "
        "built, and seven weeks later 37 full DB snapshots sit across two homes. `config/retention.yaml` now holds "
        "the policy as DATA (C12) and `scripts/reclaim_audit.py` reads it, runs read-only, and cannot delete "
        "anything at all — the instrument that recommends is never the instrument that executes (D-2713 -> "
        "D-2714, D-3013).\n"
        "7. THE FRAGMENTED DOCS, MEASURED, AND THE ANSWER IS NOT TO MOVE THEM. Root carries eight `*.md` against "
        "folder_protocol.md's '6 canonical'. Three are extra — FOUNDATION-BLOCK-TO-SKILL-SPEC (3 inbound "
        "references), KNOWLEDGE-PIPELINE-ARCHITECTURE (12) and MASTERPROMPT (12) — and two of those are cited by "
        "`config/decisions.yaml` and `governance/buglog.md`, which are APPEND-ONLY. Moving them would manufacture "
        "dead pointers inside records that may never be edited, which is precisely the 0-inbound-ref precondition "
        "D-2937 already requires before a file may move. So they stay where they are, and the honest statement is "
        "that the protocol's roster is behind the tree rather than the tree being wrong; the roster is a protected "
        "file and updating it is the owner's act, not the pipeline's. What IS genuinely fragmented is `governance/`: "
        "414 .md of which 248 carry a date, against a lifecycle table whose '5 newest' rules nothing enforces — the "
        "same shape as the backups, a rule with no reader, parked as T-365 rather than swept in this record.\n"
        "8. WHAT THIS RECORD DOES NOT DO. It does not move a corpus byte, an archive byte, a DB snapshot or a "
        "vault byte. The 8.89 GiB of sole copies is parked as T-364 in the OWNER LANE with three named options, "
        "because a rollback point's value is a question about how many are enough and that question is the owner's. "
        "It does not claim the tree is tidy after one pass: it claims the tree can now SAY what is tidy.\n"
        "9. WHAT WOULD CHANGE THE ANSWER, named so it can be contradicted by a reading. A byte-proof that a "
        "pre-image duplicates a git blob would move 1.07 GiB from 'probably redundant' to 'measured redundant' — "
        "one `git cat-file` sweep, not an opinion. An external volume would turn 'delete' into 'move' for the "
        "tombstones. And a declared keep-rule with a number the owner picks would convert T-364 from a decision "
        "into a rotation."
    ),
    "evidence": (
        "MEASURED 2026-11-09, read-only except the declared regenerable class. TREE: 70 GB total — knowledge "
        "pipeline 36 GB, archive 26 GB, backups 5.4 GB, backup 2.4 GB, frozen 191 MB, temp 138 MB -> 40 MB, "
        "governance 116 MB. BACKUPS: 985 entries in `backups/` (952 carry PRE_, of which 553 are decisions.PRE_* at "
        "883 MB) plus 23 `maxwell.db*` snapshots at 4.3 GB; 14 more snapshots in `knowledge pipeline/backups/` at "
        "2.9 GB; 19 timestamped directories in `backup/deletions/` at 2.4 GB. GIT: the object store is 123 MB, and "
        "`git ls-files backups` returns 3 paths — so the snapshots are untracked, which is why git offers no "
        "history pressure on them and no pre-image for them either. AUDIT READING: 8 declared homes, 2,830 "
        "entries — regenerable 1,586 / 0.12 GiB, git_duplex 926 / 1.09 GiB, sole_copy 84 / 8.89 GiB, cited 234 / "
        "26.24 GiB; rotation would free 841 of 926 pre-images (1.07 GiB) at two-per-name. INSTRUMENT: "
        "`python3 scripts/reclaim_audit.py --selftest` = 12/12 known answers, and the live run's own faults list is "
        "empty. RECLAIM: 1,402 targets / ~124 MiB removed, 255 targets / 19 MiB kept because cited. DOCS: root has "
        "8 `*.md`; `governance/` has 414 `.md`, 248 of them dated."
    ),
    "rationale": (
        "The narrow alternative was to answer the request literally — sort by size, delete the biggest, report a "
        "number. That would have deleted the corpus first, and the corpus is the mission and the only copy. The "
        "wider cost is the one this tree keeps paying: every defect fixed this week had the same shape — a rule "
        "that existed somewhere nothing reads it (a declaration with no reader, a lane with no rows, a retention "
        "order inside a closed bug). The remedy is the same each time and it is always cheaper than the defect: "
        "give the rule a HOME, give it an INSTRUMENT, and let the instrument be read-only so its recommendation can "
        "never quietly become its act."
    ),
}


def mint() -> int:
    """Append D-3406 through the guarded writer, refusing a duplicate or a non-canonical HEAD."""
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
