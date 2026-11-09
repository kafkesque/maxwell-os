"""d3403_free_door_jurisdiction_20261109.py — record the OWNER WORD on the free-tier seat: it refuses on jurisdiction.

ONE WRITE: config/decisions.yaml gains D-3403. The record does not retire D-3396 (the seat exists and D-3396's other
clauses stand); it records a fact D-3396 could not have had — that from THIS jurisdiction the seat carries nothing,
and that the lane it was supposed to buy is carried instead by the two transports that actually answered.

Why a decision and not a bug: nothing here is broken. The endpoint behaves as its consent gate says it should, the
key is valid, and the account authenticates. What was wrong was a PLAN built on an unmeasured capability.

Run: /Users/barn/miniforge3/bin/python3 governance/evidence/d3403_free_door_jurisdiction_20261109.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, ".")

import yaml  # noqa: E402

from scripts.lib.write_guard import OWNED_ANY, canonical_text, write_document  # noqa: E402

WRITER = "governance/evidence/d3403_free_door_jurisdiction_20261109.py"

REC = {
    "id": "D-3403",
    "date": "2026-11-09",
    "state": "ACTIVE",
    "category": "SOVEREIGNTY / FREE-TIER CHANNEL / JURISDICTION / C3 / D-3034 / D-3396 / D-3398 / BUG-1340",
    "title": (
        "THE FREE DOOR IS NAMED AND IT REFUSES ON JURISDICTION — no key, no retry, and the market-research lane is "
        "carried by the two transports that DID answer"
    ),
    "bugs": ["BUG-1340"],
    "related": ["D-3396", "D-3398"],
    "files": ["research/MARKET_RESEARCH_20261109.md", "governance/evidence/r5_candidate_census_20261109.json"],
    "decision": (
        "1. THE READING, WITH ITS PROVENANCE. The free-tier seat answers 403 `consent_required` naming the "
        "jurisdictions its consent page serves, and the OWNER'S OWN WORD (2026-11-09) is that the models are "
        "restricted to specific countries. Two independent statements agree — one from the endpoint, one from the "
        "person who owns the account — so the blocker is not a key, a header, a balance or a spelling, and no "
        "further probe from this jurisdiction can change the answer.\n"
        "2. WHAT THIS RETIRES. The claim that this seat BUYS the market-research lane (D-3396) is not carried by it "
        "from here. The LANE is not blocked; it is carried differently, and both carriers were MEASURED working in "
        "the sitting that needed them: `api.github.com` search (topic sizing — 2,729 repositories for `refactoring`, "
        "1,415 for `optimizer`) and `api.search.brave.com` (14 of 14 literature queries returned 200). Neither "
        "sends repository content; both are public material only, which is D-3396's own scope rule and D-3398's.\n"
        "3. NO RETRY IS OWED (D-3034). A defect may not outlive its reason, and the converse holds too: a reason may "
        "not outlive its defect. The reason for probing was that the seat's CAPABILITY was unknown; it is known now, "
        "and it is a fact about the vendor's consent gate rather than a defect in this tree. Re-probing it from the "
        "same jurisdiction re-measures the same fact at the cost of a sitting — which is what the last three "
        "sittings spent on this one seat (declared DEAD, un-dead when the door was named, refusing on consent, and "
        "now named as a jurisdiction restriction).\n"
        "4. WHAT WOULD CHANGE THE ANSWER is named so the record can be contradicted by a READING rather than by an "
        "opinion: egress from a served region, or a published served-region list that includes this one. Either is a "
        "new measurement. Neither is a retry.\n"
        "5. THE SOVEREIGNTY NOTE STANDS AND IS THE DEEPER POINT. Even seated, a cloud model that reviews SOURCE CODE "
        "or corpus text moves that text off the machine, so C3 confines any such use to material the owner declares "
        "public. The seat's inaccessibility was never the binding constraint on using it as an R5 reviewer; the "
        "binding constraint is C3. That is why the second-verifier question is answered by a DOWNLOAD (a measured "
        "candidate on this disk) and not by a seat.\n"
        "6. THE PENDING LIST SHRINKS BY ONE AND THE QUEUE IS CLEANER FOR IT. The seat leaves the owner's pending "
        "acts, and the two carriers that work are named in a record instead of living in a session's memory."
    ),
    "evidence": (
        "MEASURED 2026-11-08: the free tier answered 403 `consent_required` (consent page naming jurisdictions CN "
        "and HK); the only free model that ever answered was `nemotron-3-super-120b-a12b:free` with providers in the "
        "US. OWNER WORD 2026-11-09: the models are restricted to specific countries — the endpoint reading restated "
        "by the account holder. CARRIERS THAT DID ANSWER, same sitting: `api.github.com/search/repositories` (two "
        "measured topic counts, 2,729 and 1,415) and `api.search.brave.com/res/v1/web/search` (14/14 queries, HTTP "
        "200), while `api.semanticscholar.org` and `api.crossref.org` both returned 429 — which is why the research "
        "document cites arXiv ids as the index returned them rather than fetched abstracts (D-3273)."
    ),
    "rationale": (
        "The narrow alternative was to leave the seat on the pending list with a note, which is the shape that cost "
        "three sittings: a key declared DEAD, then un-dead when its door was named (D-3398 — the door was one vowel "
        "away), then measured refusing on consent, and only now named as the mechanism. Each step was honest and "
        "each step was avoidable by one question to the account holder. The wider cost of not recording the answer is "
        "the one D-3396 was minted to prevent one level up: a lane planned around a seat that cannot carry it, while "
        "the two carriers that DO work stay undeclared and therefore get re-discovered by hand every time."
    ),
}


def mint() -> int:
    """Append D-3403 through the guarded writer, refusing a duplicate or a non-canonical HEAD."""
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
