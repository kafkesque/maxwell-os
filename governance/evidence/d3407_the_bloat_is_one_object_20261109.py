"""d3407_the_bloat_is_one_object_20261109.py — mint D-3407, the census that turns "probably redundant" into
"measured redundant", and the denominator T-364 never had.

ONE WRITE: config/decisions.yaml gains D-3407.

WHY A SECOND RECORD SO SOON AFTER D-3406. D-3406 declared the four redundancy classes and built the read-only
audit. The audit classifies by ADDRESS (a declared home gives its children a route), and an address is not an
object: the same `maxwell.db.bak_*` file is a sole copy in `knowledge pipeline/`, a tombstone in `archive/`,
and a snapshot in `backups/`, and every one of those readings is about where it sits rather than what it is.
Measured 2026-11-09, that classification error had a price: the owner's decision was priced against "37
snapshots across the two homes" when the population is 187 files across six, and the 9.72 GiB of DB
pre-images inside `archive/` inherited "CITED, never automatic" from a FAMILY DIRECTORY NAME that no
individual file was ever cited by.

Run: python3 governance/evidence/d3407_the_bloat_is_one_object_20261109.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, ".")

import yaml  # noqa: E402

from scripts.lib.write_guard import OWNED_ANY, canonical_text, write_document  # noqa: E402

WRITER = "governance/evidence/d3407_the_bloat_is_one_object_20261109.py"

REC = {
    "id": "D-3407",
    "date": "2026-11-09",
    "state": "ACTIVE",
    "category": "DISK HYGIENE / RETENTION / REDUNDANCY BY CONTENT / INSTRUMENT CHOICE / BUG-1363 / D-3406 / D-3273 / D-3013 / D-2713 / D-3403",
    "title": (
        "THE BLOAT IS ONE OBJECT WEARING SIX ADDRESSES — 187 database pre-images, 131 distinct states, 30.86 GiB; "
        "a listing proves what is there and a hash proves what is redundant, and the owner's decision was priced "
        "against the wrong denominator"
    ),
    "bugs": ["BUG-1363", "BUG-1362"],
    "related": ["D-3406", "D-3273", "D-3013", "D-2713", "D-2714", "D-3403", "D-3399"],
    "files": [
        "governance/evidence/db_preimage_census_20261109.py",
        "governance/evidence/db_preimage_census_20261109.json",
        "scripts/reclaim_audit.py",
        "config/retention.yaml",
    ],
    "decision": (
        "1. THE DENOMINATOR WAS WRONG, AND THAT DEFECT IS OLDER THAN THE PRICES. D-3406 classified by HOME: a "
        "declared home hands its children a route, so `backups/` files are git-duplex or snapshots, `archive/` "
        "files are cited tombstones, `knowledge pipeline/` strays are sole copies. Measured 2026-11-09 against the "
        "object rather than the address: there are 187 `maxwell.db*` pre-images totalling 30.86 GiB and encoding "
        "131 DISTINCT states of a 209.3 MiB live database, spread across six addresses — `knowledge pipeline/` "
        "13.64 GiB, `archive/bak_sweep_20260923/` 8.00 GiB, `backups/` 4.29 GiB, `knowledge pipeline/backups/` "
        "2.86 GiB, `archive/bloat_20260929/` 1.72 GiB, `backup/deletions/` 0.20 GiB. The audit could see four of "
        "those and T-364's gate said 'the newest three DB snapshots across the two homes ... frees roughly 6 GiB'. "
        "A route is a property of the OBJECT, never of the ADDRESS: the same bytes are a sole copy in the data "
        "root, a tombstone in the archive and a snapshot beside the write guard, and three readings of one object "
        "cannot all be right.\n"
        "2. TWO INSTRUMENTS, TWO QUESTIONS, AND NEITHER MAY ANSWER THE OTHER'S. A LISTING (path, size, mtime) "
        "proves existence and a size and cannot prove content identity, so the inventory deliberately takes no "
        "hash (D-3273). REDUNDANCY BY CONTENT is a different question and needs a different instrument: "
        "`governance/evidence/db_preimage_census_20261109.py` takes one sha256 per object, 27.1 s for 36 GiB, and "
        "writes `db_preimage_census_20261109.json`. Answer: ZERO pre-images are byte-identical to the live "
        "database, 56 are older duplicates of a newer state (9.78 GiB), and 131 are the newest copy of a state "
        "they alone carry (21.08 GiB). The first number is the one that surprises: nothing in seven weeks of "
        "copying ever produced a wasted duplicate of the live file, which is the opposite of what a bloat "
        "hypothesis predicts and is why the reading had to be taken before the argument continued.\n"
        "3. THE MEASURED DISPOSITION LADDER, WITH EVERY CITED NAME KEPT WHATEVER THE RULE SAYS. 26 of the 187 "
        "files (4.90 GiB) are named in a register, decision or bug, and D-3406's ordering keeps them: CITED "
        "outranks every other class. On top of those, keeping the newest K DISTINCT states frees — K=0 (cited "
        "only, 26 files, 4.90 GiB): 25.96 GiB; K=3 (29 files, 5.51 GiB): 25.34 GiB; K=10 (35 files, 6.74 GiB): "
        "24.12 GiB; K=30 (51 files, 10.01 GiB): 20.85 GiB. The ladder is monotone and every rung is a measurement "
        "rather than a repeated figure, which is what makes it usable as a gate: the three options T-364 offers "
        "are the same act at three depths, and the only thing that was missing was the arithmetic.\n"
        "4. THE ONE CLASS THAT CANNOT BE RE-OBTAINED, NAMED SO NOBODY BATCHES IT WITH THE REST. The 9 archived "
        "`classifier_*/model_state.pt` files in `archive/bloat_20260929/` are 5.00 GiB, are 9 DISTINCT states "
        "(not one model copied nine times), and are the product of LOCAL TRAINING runs — the download doors are "
        "403 in this jurisdiction (D-3403), so 'we can fetch it again' is false for exactly this class and true "
        "for almost nothing else here. D-2713 already recorded why they were archived (depth classifiers failed a "
        "<0.85 gate and were superseded by gpt-oss-20b per D-2549/D-3259; modernbert/p4/p4_clean superseded by "
        "p5final, which is in the hold set of `_MANIFEST_20260929.json`). Superseded is evidence, not permission: "
        "D-3013 orders the NAME retired before the bytes leave, and retraining is the only route back.\n"
        "5. T-364'S GATE IS WRONG IN TWO FIELDS, NOT ONE (BUG-1363, third instance). Its PRICES were wrong "
        "(~6 GiB and ~7.4 GiB against 25.34 GiB and ~30 GiB) and its DENOMINATOR was wrong ('the newest three DB "
        "snapshots across the two homes' when the population is 187 files across six). The row itself stays, "
        "because it is the owner's decision and the OWNER LANE is derived from rows; this record supersedes its "
        "arithmetic, and the answer to it must be read against clause 3. No amendment is attempted: `--amend` is "
        "defined over FAULTS and narrows a gate, it does not correct a FACT, and that rule is correct.\n"
        "6. THE DISK FLOOR IS A VOLUME STATEMENT WEARING A BUDGET'S CLOTHES. `config/retention.yaml` reports "
        "below 150 GiB free; measured 2026-11-09 the volume is 926 GiB with 781 GiB used and 105 GiB free, and "
        "this repository is ~70 GB of that 781. So the entire releasable set in the tree — 25.34 GiB of pre-images "
        "at K=3, 5.00 GiB of archived classifiers, 4.98 GiB of stale checkpoint sessions, 1.07 GiB of git-duplex "
        "surplus — reaches about 36 GiB and lands near 141 GiB: still below the floor, with the shortfall caused "
        "by bytes that are not in this tree. A reclaim that moves 25 GiB and leaves the instrument reporting "
        "BELOW FLOOR is an instrument that will be dismissed the third time it speaks, so the floor must either be "
        "restated as a REPO budget (bytes this tree owns) or be acknowledged as a volume alert with an owner "
        "outside the tree. That restatement is a declaration change and the number is the owner's, so it is "
        "NAMED here and not edited.\n"
        "7. WHAT THIS RECORD DOES NOT DO. It deletes nothing, moves nothing, retires no name. The 56 older "
        "duplicates are proven redundant by CONTENT and still may not be swept on that proof alone, because a "
        "duplicate also carries a DATE: 'the database looked like this on 2026-09-04' is evidence that survives "
        "only if the receipt maps the older path and its mtime to the newer twin that outlives it, which "
        "`db_preimage_census_20261109.json` now does per object. That mapping is the futureproofing; the deletion "
        "is a separate receipted step behind the owner's word (D-3013, D-2714).\n"
        "8. WHAT WOULD CHANGE THE ANSWER, named so a reading can contradict it. A git-duplex proof per pre-image "
        "(one `git cat-file` sweep) would move 1.07 GiB from probable to measured. An external volume turns every "
        "delete into a move. And a keep-rule with a number the owner picks converts T-364 from a decision into a "
        "rotation — which is the whole point of pricing the ladder."
    ),
    "evidence": (
        "MEASURED 2026-11-09, read-only throughout. CENSUS (`db_preimage_census_20261109.py`, 27.1 s, one sha256 "
        "per object): 187 `maxwell.db*` files, 30.86 GiB, 131 distinct states; 0 byte-identical to the live "
        "209.3 MiB database; 56 older duplicates of a newer state at 9.78 GiB; 131 newest-of-state at 21.08 GiB. "
        "DISTRIBUTION: knowledge pipeline 13.64 GiB / archive/bak_sweep_20260923 8.00 GiB / backups 4.29 GiB / "
        "knowledge pipeline/backups 2.86 GiB / archive/bloat_20260929 1.72 GiB / backup/deletions 0.20 GiB. "
        "CITED: 26 files / 4.90 GiB carry a name in a citation surface, 25 of them are the newest copy of their "
        "state. LADDER (cited always kept): K=0 -> 25.96 GiB freed / 4.90 kept; K=3 -> 25.34 / 5.51; K=10 -> "
        "24.12 / 6.74; K=30 -> 20.85 / 10.01. MODELS: 9 `classifier_*/model_state.pt` at 5.00 GiB, 9 distinct "
        "states, superseded per D-2713 and in the archive manifest under D-2714. VOLUME: 926 GiB total, 781 used, "
        "105 free (89% intended), repo ~70 GB. AUDIT: `scripts/reclaim_audit.py --selftest` 12/12, 9 homes, 2,072 "
        "entries — regenerable 603 / 0.02 GiB, git_duplex 927 / 1.09 GiB, sole_copy 287 / 19.06 GiB, cited 255 / "
        "29.71 GiB. The audit's sole_copy total (19.06 GiB) is 11.8 GiB smaller than the object's true mass "
        "(30.86 GiB) because the remainder is filed under `archive`'s tombstone class, which is clause 1's defect "
        "in one number."
    ),
    "rationale": (
        "The narrow alternative was to answer 'what can we delete' from the audit's own totals, which is what the "
        "audit is for. That answer would have been wrong twice: wrong about how much (19.06 GiB instead of "
        "30.86 GiB of the same object) and wrong about which objects (a family directory name marks 9.72 GiB of "
        "database pre-images as cited evidence when no individual file was cited by anything). Classification by "
        "address is comfortable because an address is easy to enumerate and it always yields a route; but a route "
        "that changes when a file moves is not a property of the file, and a retention policy built on it will "
        "always be one directory away from being wrong. The remedy is the same one this tree keeps rediscovering: "
        "ask the question of the OBJECT, take the reading that the question actually needs, and let the arithmetic "
        "be a measurement rather than a figure someone remembered."
    ),
}


def mint() -> int:
    """Append D-3407 through the guarded writer, refusing a duplicate or a non-canonical HEAD."""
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
