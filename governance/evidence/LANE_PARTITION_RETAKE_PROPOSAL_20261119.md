# LANE PARTITION RETAKE — the 29 post-partition ids (2026-11-19)

**WHAT THIS FILE IS, AND WHAT IT IS NOT.** It is a PLACEMENT PROPOSAL for the 29 open bugs that
`governance/evidence/BUG_LANE_PARTITION_20261115.md` cannot place, because that reading was taken on 2026-11-15 and
these rows were born after it. It is **not** the lane partition: `config/lane_a_waves.yaml#partition.artifact` still
names the 2026-11-15 reading, and it will keep naming it until a SUPERSEDING reading is derived and the cell moves
with it (D-3034 — a second copy of a reading is the drift). Until then,
`python3 scripts/lane_a_wave_report.py` correctly prints "29 OPEN bug(s) have NO lane" and refuses a second wave.

**WHY IT EXISTS NOW.** Wave 2 cannot be declared while 29 rows are unplaced, and a placement takes a body read
(1,012,987 chars produced the 2026-11-15 reading). Doing it at the moment the wave is declared would put a
multi-hour read on the critical path. Proposing it now makes the retake a DERIVATION rather than an act.

**WHO PRODUCED IT, AND WHAT THAT IS WORTH.** An independent read-only delegate (2026-11-19), applying the partition's
own rule — *the lane is the lane of the CLOSING ACT* — to each bug's full body, every section, later sections winning.
A delegate's reading is EVIDENCE, not a verdict (D-3504 clause 4). The conductor has re-read and CONFIRMED two rows
(BUG-1605 and BUG-1606, both closed this session against their own rails — the delegate's "fix paid, header stale"
reading was right on both), and confirmed BUG-1604's limb 2 is genuinely open as the delegate said. The remaining 26
are unverified and are labelled so.

## The placements

| bug | lane | latest state read | closing act | named instrument / path |
|---|---|---|---|---|
| BUG-1491 | B | OPEN | account every absent S2 `fb_id` with a written route | `scripts/audit_s4_final.py` |
| BUG-1492 | A | OPEN | census all 777 deep-tier modules against the cap, read the worktree | `scripts/check_r5_verdicts.py --census` |
| BUG-1493 | B | OPEN | dispose the 4 unaccounted S2 ids; drive ceiling 4 → 0 | `scripts/audit_s4_final.py` |
| BUG-1495 | C | OPEN | owner rules on the log-only experiment or ratifies a narrower C3 claim | — |
| BUG-1497 | A | OPEN | audit accepts multiple values, each explained by a receipted write | `scripts/audit_s4_final.py` |
| BUG-1498 | C | OPEN | owner rules to widen the diff route to debt-declared files | `config/r5_review_gate.yaml` |
| BUG-1499 | B | OPEN | S4 convergent rows record merged input ids | `pipeline/stage4_merge.py` |
| BUG-1510 | A | OPEN | schedule the whole-set act, split tiers, move the receipt out of `temp/` | `scripts/run_ladder.py` |
| BUG-1516 | A | OPEN | build two tiers with two receipts, each age-named | `scripts/run_ladder.py` |
| BUG-1521 | A | OPEN | declare two Qwen3.8 thinking-off models, retire Phi-4, fix the remedy text | `config/pipeline_config.yaml#models.verifier` |
| BUG-1524 | A | OPEN | `unmeasured_remedy` takes gate state and fails closed | `scripts/lib/calib_reading.py` |
| BUG-1527 | A | OPEN | census every engine-calling module for `keep_awake.hold()` | `scripts/lib/keep_awake.py` |
| BUG-1528 | A | OPEN | narrow `CMD_RE` so a flag value is never a command target | `lib/decidability.CMD_RE` |
| BUG-1530 | A | OPEN | carry `CFBundleVersion` as a separate gate-row field | `tools/model_eval_suite.py#_row_key` |
| BUG-1531 | A | OPEN | the gate attaches the reviewed file's declared intent as a policy key | T-453 |
| BUG-1549 | A | OPEN | census the 68 DB-path homes with an allow-list; adjudicate or retire | `pipeline/pipeline_paths.py` |
| BUG-1564 | C | OPEN | measure the cross-day floor, then declare a resolution floor and max gap | fixture + session baseline |
| BUG-1572 | A | OPEN-RE-SCOPED | census minimal amendment spans; the first real >4000 B instance decides | `route_prose.amend_plan` |
| BUG-1574 | A | OPEN | date every declared-red entry; refuse past a declared age | `config/test_isolation.yaml#suite_rail.known_red` |
| BUG-1587 | C | OPEN | owner picks per-artifact ownership or two new route kinds | `config/capability_registry.yaml#routing_debt` |
| BUG-1599 | B | OPEN | build scoped REPLACE-on-conflict for named ids; prove live | `pipeline/stage4_merge.py` |
| BUG-1600 | B | OPEN | embedding join over `vec_fbs` marks re-chunked FBs `duplicate_of` | `pipeline/dedup_gate.py` |
| BUG-1601 | A | OPEN | one fail-closed `as_list` home; migrate private readers | shared library |
| BUG-1602 | A | OPEN | declare the `concept_key` coordinate; wire the accumulator at S6 | `config/derivations.yaml` |
| BUG-1603 | B | OPEN | candidate-raising surface for same `concept_key`, different label | T-392 limb 4 |
| BUG-1604 ✅ | A | **CONFIRMED by conductor** | limb 2 open: delta preflight must invoke both rails and refuse without them | `scripts/check_cross_batch_updates.py` |
| BUG-1605 ✅ | A | **CLOSED 2026-11-19** | fix was paid in-act; the header was stale | `pipeline/evidence_accumulator.py` |
| BUG-1606 ✅ | A | **CLOSED 2026-11-19** | archive fully reversed; dependents gate paid | `pipeline/safe_delete.py` |
| BUG-1607 | A | OPEN | the reader compares the artifact to its own digest or a receipt | `governance/evidence/provenance_census.jsonl` |

**Totals: LANE-A 19 · LANE-B 6 · LANE-C 4.**

## What the retake costs, and what it needs

The derivation is mechanical once the table above is accepted: parse the 2026-11-15 reading with the wave report's own
parser, merge these 29 placements, emit a SUPERSEDING artifact whose three headers sum to their own lists, assert
0 duplicates and 0 dropped ids, then move `config/lane_a_waves.yaml#partition.artifact` to it. What it must NOT do is
restate the 348 ids by hand — a hand-copied reading is the drift the config cell exists to avoid.

**Two rows are flagged torn by the delegate** and should be settled rather than averaged: BUG-1495 (an owner ruling
vs a one-line claim edit — LANE-C here) and BUG-1497 (a rail edit vs an (a)/(b) fork — LANE-A here).
