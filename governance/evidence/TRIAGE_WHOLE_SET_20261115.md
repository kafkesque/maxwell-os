# WHOLE-SET TRIAGE — 21 faults, measured 2026-11-15 in ONE run

Receipt: `python3 scripts/run_ladder.py --collect health` → **1,218.6 s, worst rc=1 over 252 declaring line(s), 21 fault(s), 0 rc=2**
(0 rc=2 matters: not one red is "declared debt", so nothing below is a rail that is merely loud).
`python3 scripts/run_ladder.py --receipt-check` → rc 1, "a red is RECORDED ... 21 fault(s) measured 0.0h ago".
The 21 fault LINES are 19 distinct rails: `check_agent_surface.py` and `check_rail_mutations.py` fail in both their
`--selftest` and live invocation, which is one defect each seen twice.

## The table (cost is the measured wall clock from the same run)

| # | rail | s | the fault, as the rail states it | class | remedy | owner gate |
|---|---|---|---|---|---|---|
| 1 | `check_buglog_coverage.py` | 0.1 | 1 `###` heading names a bug and is not parsed (buglog:45570, `PATH CORRECTION ... BUG-289`) | declaration shape | reword the heading (the amendment above already names the id) | no |
| 2 | `check_rail_families.py` | 0.1 | **FIXED THIS SITTING** — 4 ladder rails had no family (`check_egress_surface`, `check_feed_census`, `check_source_projections`, `check_untimed_join`) | ownership gap | declared into F4/F5/F9 with reasons | done |
| 3 | `check_rail_registry.py` | 0.2 | 2 rails nothing runs: `check_depth_enum_guard.py`, `check_run_pointer.py` | dead control | #1 add to the ladder; #2 the registry reads only ladder LINES, so a rail executed THROUGH another ladder subject (`pipeline/integrity_check.py`) reads as run by nobody — a FALSE red | partly |
| 4 | `check_store_authority.py` | 0.2 | `pipeline/segment_embeddings.sqlite` exists and is declared nowhere | undeclared authority | declare it, or tombstone it if dead | no |
| 5 | `delegate_journal.py coverage` | 0.2 | 2 sessions exceeded the declared $0.10/run ceiling ($0.1201, $0.5178) | cost bleed (C1) | not mut(e)able: either the ceiling is re-declared or the spend is owned | **yes** |
| 6 | `lint_gate.py --check` | 0.3 | certified lint 71 > ceiling 62 (+9) | shrink-only ceiling | fix 9 lint hits | no |
| 7 | `check_source_projections.py` | 1.7 | 4,739 rows whose stored `source_books`/`source_authors`/`primary_source` disagree with their own re-derivation | store truth (F5) | re-materialise via the ONE writer `materialize_source_projections` — a DATA repair, not a code change | no |
| 8 | `check_task_decidability.py` | 2.1 | rows with `undecidable.no_command` / `instrument_absent` (T-411…T-438…) | prose task register | give each row a run command, batch, delegable | no |
| 9 | `check_encoding_homes.py` | 2.8 | declared debt over ceiling | second decode | route to `scripts/lib/artifact_encoding.py` | no |
| 10 | `check_silent_repair.py` | 2.9 | drift 13 / ceiling 13, unknown 8 | error leak (C16) | delegate the 13 sites | no |
| 11 | `resolve_route.py --check` | 7.0 | open task/bug routes to no declared capability, over its ceiling | routing debt | batch | no |
| 12 | `audit_flag_consumers.py` | 8.7 | a config flag with no consumer (or a consumer with no flag) | undeclared default (C12) | one declaration | no |
| 13 | `check_config_defaults.py --check` | 8.9 | a config value read with a code default | C12/C12c | batch | no |
| 14 | `check_agent_surface.py` (selftest + live) | 13.2 / 13.1 | the adapter-surface controls and the live reading | surface drift | needs the live reading to the bottom | no |
| 15 | `build_archive_index.py --check` | 11.1 | the archive index disagrees with the tree | derived face stale | re-cut | no |
| 16 | `reconcile.py --check` | 26.2 | owner-owed debt (rc 2 is acceptable; it returned 1) | reconciliation | triage | no |
| 17 | `check_boundary_rehearsal.py` | 53.5 | the write boundary at a real commit | rehearsal | triage | no |
| 18 | `check_rail_mutations.py` (selftest + live) | 0.8 / 241.1 | every declared rule seen to red through its own control at a mutation | the standing rule's own teeth | triage | no |
| 19 | `check_tests.py --check` | 332.1 | a test failed / collected count under the floor | suite as a rail | read the failure | no |

Cost distribution, which is the finding behind BUG-1516: **six rails cost under 1 s in total (1.2 s) and four cost
950 s.** The monolithic receipt makes the 0.1 s rail pay the 332 s rail's price of admission, every time.

## Why this triage is worth its bytes

21 reds read as "21 equal problems". They are not: 6 are DECLARATION-ONLY (a line in a YAML or a heading reworded),
1 is a DATA repair (4,739 rows through the declared writer), 6 are prose/debt batches that a local model can do,
4 need a human decision, 1 is a genuine cost breach only the owner can rule on, and 3 are the rails that judge
other rails (tests, mutations, rehearsal) whose own failure invalidates their verdict about everything else.

## Hidden conflicts found while triaging

1. `check_rail_registry` reports 2 "rails nothing run" — one is TRUE (`check_depth_enum_guard.py`) and one is FALSE
   (`check_run_pointer.py` runs through `pipeline/integrity_check.py`, which IS a ladder line). A false red spends a
   rail's authority (the repo's own sentence), so fixing it by declaring the rail DORMANT would be the exact lie this
   register exists to prevent. The fix is to teach the registry to resolve TRANSITIVE invocation, or to declare the
   indirect execution in a section of its own.
2. BUG-1515 (gate provenance) was found by READING `gates()`, not by any rail. It is the same class as BUG-1511 one
   layer over: the seats were re-measured, the accuracy gates were not, and a gate row carries no engine to compare,
   so `QUALIFIED` silently welds a 0.8.0rc1 speed cell to a 0.7.3 accuracy cell.
3. `delegate_journal`'s two ceiling breaches are TODAY's spend (`20261115_3`, $0.1201 over 4.87 M tokens, plus
   20261113_1 at $0.5178). Under C1 ($0 marginal cost, local compute) a paid session over the ceiling is the
   clearest C1 signal in the tree, and it was green-ish until the whole set was finally run.
