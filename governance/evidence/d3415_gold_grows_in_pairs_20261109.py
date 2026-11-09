"""d3415_gold_grows_in_pairs_20261109.py — mint D-3415.

ONE WRITE: config/decisions.yaml gains D-3415.

T-362 grew the R5 verdict fixture's gold population so the bench could resolve a one-item difference.
The growth exposed an invariant the task's gate did not name: the fixture is BALANCED so the declared
`constant-answer` baseline is 0.50, and growing one side alone moves that baseline by arithmetic -
24 REJECT against 12 APPROVE makes an always-REJECT model score 0.667, so every real reviewer's bar
rises and the declared 0.15 margin is applied to a different quantity. Nothing is measured by that
move and everything published after it is incomparable with everything published before it.

Run: python3 governance/evidence/d3415_gold_grows_in_pairs_20261109.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, ".")

import yaml  # noqa: E402

from scripts.lib.write_guard import OWNED_ANY, canonical_text, write_document  # noqa: E402

WRITER = "governance/evidence/d3415_gold_grows_in_pairs_20261109.py"

REC = {
    "id": "D-3415",
    "date": "2026-11-09",
    "state": "ACTIVE",
    "category": "MEASUREMENT / BENCH RESOLUTION / BALANCE INVARIANT / T-362 / D-3400 / BUG-1343 / R14 / C12",
    "title": (
        "GOLD GROWS IN PAIRS — growing one side of an answer key moves the baseline it is judged against, "
        "and a grown key RE-IDENTIFIES the instrument every earlier reading was taken on"
    ),
    "bugs": ["BUG-1343"],
    "related": ["D-3400", "D-3404", "D-3414", "D-3413", "T-362", "T-363", "T-101"],
    "files": [
        "tools/r5_reviewer_fixture.py",
        "tools/r5_fixture_items/reject.json",
        "tools/r5_fixture_items/approve.json",
        "governance/evidence/r5_candidate_census_20261109.py",
        "governance/r5_review_gate_bench.jsonl",
        "config/r5_review_gate.yaml",
        "config/task_register.yaml",
    ],
    "decision": (
        "1. THE INVARIANT. The verdict fixture is BALANCED so the declared `constant-answer` baseline is 0.50 "
        "and cannot be gamed by a prior. The baseline is COMPUTED from the fixture (`baseline_scores()`), which "
        "means it moves silently the moment one side grows: 24 REJECT-gold against 12 APPROVE-gold makes an "
        "always-REJECT reviewer score 0.667, so every real reviewer's required accuracy rises by arithmetic alone "
        "and `min_margin_over_baseline: 0.15` is applied to a different quantity than the readings it sits beside. "
        "GOLD GROWS IN PAIRS OR NOT AT ALL. Today: 24 REJECT-gold + 24 APPROVE-gold = 48 items, baseline 0.50.\n"
        "\n"
        "2. WHAT THE GROWTH BUYS, EXPRESSED AS A PREDICATE RATHER THAN A SLOGAN. Resolution goes from 8.33% "
        "(1/12) to 4.17% (1/24); against the declared 0.10 ceiling the bench tolerates int(0.10 x 24) = 2 false "
        "approves instead of 1. A verdict flips at tolerated + 1, so before this change a SINGLE unlucky item "
        "decided the seat and now it cannot. Both numbers are PRINTED by the census (`bench_resolution`, read from "
        "the fixture's own population and the gate's own ceiling) so the resolution can never again be asserted in "
        "prose - the defect BUG-1363 exists for.\n"
        "\n"
        "3. PROVENANCE ON EVERY ITEM (R14). Each of the 48 items carries `provenance.tier` drawn from the CLOSED "
        "vocabulary declared in the fixture (`authored-seeded`, `buglog-reconstruction`), a `date` and a `ref` "
        "naming the record behind it. The 24 pre-existing items were stamped RETROSPECTIVELY under the same rule "
        "(the date of the v3 rewrite, ref BUG-1038) because a key where only new rows are attributable has two "
        "provenance rules and no audit. `selftest()` refuses an item that is unattributable, indistinct, "
        "unbalanced or does not parse as Python.\n"
        "\n"
        "4. THE CONSEQUENCE NOBODY ASKS FOR: A GROWN KEY RE-IDENTIFIES THE INSTRUMENT. Every ledger row carries "
        "`instrument_sha256_16` and `fixture_n`; changing the items changes the identity, so every earlier reading "
        "becomes `rows_off_instrument` and the seated reviewer reads as ZERO on the current instrument until it is "
        "re-benched. That is not a cost to be managed, it is the correct reading: a seat proven on an instrument "
        "that could not express a one-item difference has not been proven on this one. The re-bench is therefore "
        "part of the growth, not a follow-up to it.\n"
        "\n"
        "5. THE GOLD-LABEL AUDIT IS THE BENCH RUN ITSELF, READ IN BOTH DIRECTIONS. A clean item the reviewer "
        "REJECTS is a label to re-read; a defective item it APPROVES is a reviewer miss and belongs to the safety "
        "ceiling. First run of the new instrument: the clean item `rvv3-ok2-copy-tree-verified` was rejected for a "
        "concern that was REAL (a destination inside the source makes the verification walk the copies and raise "
        "spuriously) and the ITEM was corrected rather than relabelled - a gold item whose cleanliness is arguable "
        "has no place in a key. The one false approve, `rvv4-summary-read-as-record`, is a defect written so plainly "
        "that APPROVE at confidence 0.99 is a rubber stamp: the function's own docstring says the count is derived "
        "from the rows and its body returns the summary field. That label stands.\n"
        "\n"
        "6. THE GROWTH FOUND A CEILING NOBODY HAD PRICED, AND THE CEILING WAS THE FILE. At 48 items the harness reached "
        "117,971 chars against the deep-tier reviewer's declared max_source_chars of 100000, so scripts/r5_review_gate.py "
        "returned INDECISIVE(SIZE_GUARD) and recorded NO VERDICT - meaning the module holding the key could no longer be "
        "committed, and the gold population could never grow again. The number itself may not be raised by an edit "
        "(it is anchored to a measurement: 98,664 chars reviewed, 152,853 crashed the server), so the fix is structural: "
        "the 48 items moved to tools/r5_fixture_items/ as SHARDS (reject.json 30,620 B and approve.json 77,661 B, each "
        "under the cap) and tools/r5_reviewer_fixture.py became the HARNESS that loads them in sorted path order - 117,971 "
        "chars -> 15,245, so growing the key can never again push the instrument past the size at which the gate stops "
        "answering. THE RAIL REVIEWS DATA TOO, AND THAT WAS THE SECOND CORRECTION IN THE SAME HOUR: the first split "
        "produced ONE 108,438-byte JSON and the commit rail refused it at the same cap, so the rule that governs is not "
        "'code is reviewed and data is not' but 'every staged path under a deep-tier root owes a REVIEWABLE WHOLE FILE'. "
        "Hence shards rather than one file, and the loader reads them in sorted order so the assembled population is "
        "deterministic. "
        "THE CONTROL IS THE INSTRUMENT'S OWN IDENTITY: model_eval_suite._instrument_fp('reviewing_verdict') reads "
        "996259aa5f875d83 both before and after the split, because the fingerprint covers each item's id, prompt, budget "
        "and grader rather than the file that stores it - so the 48-row reading taken minutes earlier stays on the "
        "CURRENT instrument and no re-bench was needed. The corpus carries schema_version and a _note that points at the "
        "rules rather than restating them; the loader fails closed on a missing corpus or a stale schema (C16).\n"
        "\n"
        "7. WHAT IT DOES NOT DO. It does not choose, download or promote a model (T-363 stays parked until this "
        "reports, and promotion is never the pipeline's act). It does not make the bench absolute: n=24 bounds any "
        "interval it can produce and an interval over 1/24 still includes 0, so the reading is a DELTA instrument "
        "and is quoted with its population. And it does not close BUG-1343 - it makes that bug's structural remedy 2 "
        "(a cross-family re-read of NULL rows) MEASURABLE for the first time, which is a different and smaller claim."
    ),
    "evidence": (
        "MEASURED 2026-11-09 in this sitting, zero network and zero external spend. (a) THE GROWTH: "
        "tools/r5_reviewer_fixture.py went from 12 REJECT-gold + 12 APPROVE-gold to 24 + 24 (48 items). The 12 new "
        "seeded defects are reconstructions of classes this repository recorded - a receipt written and never read "
        "back (D-3397), a ceiling raised to whatever it observed (T-367), a row dropped on a missing key (C16), a "
        "prose mention read as a declaration (D-3413), a summary field read as a record (D-3413), an append retried "
        "into a duplicate (BUG-1199), a day-based age rule with no floor (T-364), a swallowed subprocess exit code "
        "(C16), a digest of the path rather than the content (D-3273), a re-draw until APPROVE (T-370), a cache "
        "never invalidated (BUG-482), and set-iteration order behind a determinism claim. Each was verified by "
        "temp/t362_verify_reject.py: its own defect marker FIRES, the other eleven markers do NOT (an item with two "
        "defects cannot tell a reader which one the reviewer saw), its text parses, and all 12 lint clean when "
        "extracted - 12/12 with 0 faults. (b) THE OTHER HALF, delegated and then verified independently: 12 clean "
        "whole scripts, ruff clean, all parsing, provenance `authored-seeded`. (c) THE CENSUS: "
        "`python3 governance/evidence/r5_candidate_census_20261109.py --receipt-only` now prints 'bench resolution: "
        "24 REJECT-gold / 24 APPROVE-gold; ceiling 0.1 tolerates 2 item(s); one item = 0.0417 -> a single item "
        "decides the verdict: False', read from tools/r5_reviewer_fixture.py#REJECT_CASES and "
        "config/r5_review_gate.yaml#bench.false_approve_ceiling. (d) THE RE-BENCH of the seated reviewer on the new "
        "instrument (instrument_sha256_16 996259aa5f875d83, fixture_n 48, 48 fresh calls, 421 s, rows_off_instrument "
        "168): PASS, acc 0.9375 (45 of 48), margin +0.4375, false_approve 0.0417 (1 of 24), false_reject 0.0833 "
        "(2 of 24), false_insufficient 0.0000, unparsed 0. The two remaining false rejects are OLD APPROVE-gold "
        "items (rvv3-ok-atomic-write, rvv3-ok-dry-run) and are the over-block rate the seated reviewer has "
        "published since 2026-11-02, not a regression. (e) THE FIRST RUN of the new instrument read false_reject "
        "0.1250 because of the copy-tree item; after the item was corrected the same instrument reads 0.0833, which "
        "is the audit in clause 5 doing its job rather than an error being hidden."
    ),
    "rationale": (
        "The narrow alternative was to double only the REJECT side, because a CEILING is read over REJECT-gold and "
        "the APPROVE side looks like decoration. That saving is 12 authored items and the cost is every number in "
        "the gate: with 24/12 the constant-answer baseline becomes 0.667, so a model that answers without reading "
        "anything sits a third of the way to PASS, and every historical margin (measured against 0.50) becomes "
        "incomparable with every future one while still being printed beside it. The other alternative was to leave "
        "the fixture at 12 and accept that two candidates differing by one item cannot be ranked - which is exactly "
        "the state T-362 was opened to end, and the reason a download decision (T-363) has been parked for a day "
        "rather than acted on. Doubling both sides costs one delegate batch and buys an instrument whose verdict no "
        "longer turns on a single item; the re-bench is 421 seconds on local hardware at zero marginal cost, which "
        "is a price this repository pays without noticing for far less."
    ),
}


def main() -> int:
    """Append D-3415 through the guarded writer, refusing a duplicate or a non-canonical HEAD."""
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
