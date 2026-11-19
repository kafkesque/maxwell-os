# BUG LANE PARTITION — RETAKE 2026-11-19 (supersedes the 2026-11-15 reading)

**Why this file exists.** `governance/evidence/BUG_LANE_PARTITION_20261115.md` placed 62 bugs in LANE-B on the rule
"the lane is the lane of the CLOSING ACT" (D-3507), reading every closing act that touches the pipeline as a CORPUS
ACT. D-3474 clause 3 then parked them. That reading was never re-derived, and this act asks the question it skipped:

> does the closing act need **COMPUTE** (a model call, a re-extraction, a stage re-run), or only a **READ** of what
> those rows already recorded?

**The ruling this rests on, quoted not paraphrased.** D-3474 clause 3 says: *"NO CORPUS RERUN IS AUTHORISED: a rerun
would re-spend ~117 h to produce rows the same gate would hold … re-extraction is TARGETED only."* The prohibition is
on **RE-EXTRACTION** — spending model calls to produce rows the gate would re-default. It is **not** a prohibition on
reading a checkpoint, re-aggregating a stored score, running a rail that already exists, or re-verifying passages that
are already on disk. The 2026-11-15 reading collapsed that distinction; 32 rows were parked by an inference.

**Method.** For each of the 62, the last `## BUG-<id>` heading in `governance/buglog.md` was read, the proof it names
was extracted (VERIFY / EVIDENCE / REMEDY / gate / rail), and the proof was classified:

| verdict | meaning |
|---|---|
| **DISK** | closing proof is a read or a deterministic transform of artefacts already on disk — no model, no stage re-run |
| **CORPUS** | closing genuinely needs a model call or a stage re-run |

**PROVENANCE DISCIPLINE (this is why the counts below are narrower than the audit that produced them).** A row moves
lane only when this act **RAN** its proof. A row whose proof was only *identified* is marked `candidate` and stays in
LANE-B until it is run. A mass re-lane on unverified claims is the defect this file exists to avoid.

## VERIFIED BY RUNNING, 2026-11-19 (these are the only rows that move on this act)

| id | sev | what was run | rc | result |
|---|---|---|---|---|
| BUG-773 | HIGH | `python3 scripts/check_commit_scope_guard.py` | 0 | green — rule holds (`never_at_commit=True`, writer scoped) |
| BUG-1435 | MED | `python3 scripts/check_source_projections.py` | 0 | green — 7,649/7,649 rows re-derive exactly from their own `source_ids` |
| BUG-728 | LOW | `python3 scripts/audit_edition_layers.py` | 0 | census emits (31 literal / 90 carrier rows); **the dedupe is a write and was NOT run** |
| BUG-1464 | MED | one read over the S1.5 checkpoint | — | **LIVE DEFECT**: declared `max_cluster_size: 500`, **284 clusters exceed it, worst 1,111, holding 183,548 segments** |
| BUG-711 | HIGH | `python3 scripts/repair_displaced_canonical_domains.py` (dry by default) | 1 | **LIVE DEFECT**: `axis guard: ['research & methodology'] … is not a canonical domain` — the repair refuses |
| BUG-780 | HIGH | `python3 scripts/check_corroboration_collapse.py` | 0 | **NOT closable**: `limb_voice not_run` — a limb of its own rail is unrun |
| BUG-737 | MED | `python3 scripts/normalize_absent_shape.py --list` | 0 | normalise limb DONE (0 non-conforming); 19 columns are declared-absent; **the per-reader audit is not evidenced** |
| BUG-1408 | MED | `apply_source_rename.py --dry-run` | not run | instrument present; **execution is a governed write**, not a reading |

**NO ROW IS CLOSABLE FROM THIS ACT — and this correction is the most useful line in the file.** An earlier draft of
this paragraph read "3 rows are closable from this act (773, 1435, and 1464's measurement)". That is the *same defect*
the BUG-780 row above demonstrates: a green instrument read as a done limb. Re-read against their own text, all three
keep a named limb:

| id | limb that is DONE (proof re-taken this act) | limb that REMAINS | where the remaining limb lives |
|---|---|---|---|
| BUG-773 | the fence: rail green rc=0 (`never_at_commit=True`, dispatch present, writer scoped) | `content_basis` is still a **reserved name with no writer**, so a supersession stays invisible on both paths | LANE-A (repo text: a writer) |
| BUG-1435 | the four derived projections are functions of the unioned `source_ids`; parity rail rc=0, 7,649/7,649 | the **9,141-row retroactive backfill** and the source_id→segment/cluster index | LANE-A (a deterministic governed write, then repo text) |
| BUG-1464 | the measurement: 284 clusters over a declared cap of 500, worst 1,111, 183,548 segments | the **enforcement** (re-cut after the k-means split) + the declared sampling rule — and it repairs **future** passes only | LANE-A, **but the edit may only land at a run-id boundary** (D-3463 pass^k comparability) |

**2 live defects are now named with numbers** (1464, 711). **1 limb is missing** (780). **1 is a governed write**
(1408). **1 is partly done** (737).

**BUG-1464 CARRIES A SECOND LIMB THE LANE READ HAD NOT SEPARATED.** The 183,548 segments are *already* in over-cap
clusters and S2 read 5 of each (`stage2.max_cluster_samples: 5`), so the convergent FBs built from them carry a
convergence claim at 0.77% coverage. Re-cutting those 284 clusters is **TARGETED re-extraction — the door D-3474
clause 3 opens in its own words** ("re-extraction is TARGETED only"): 284 clusters, ~5 segments each, $0 on local
hardware. It is LANE-B work and it is priced; it is not claimed here, and it may not run mid-pass either.


## CANDIDATE DISK — identified, NOT yet verified (these stay LANE-B until run)

`312` (DB export vs two checkpoints) · `341` (S4↔S5 sha comparison, one `shasum` + one `grep`) · `604` (rename
re-resolve; `detect_title_renames.py` present) · `1473` (severity-aware hold; `load_census_severity` landed) · `1477`
(text-layer probe at the recorded `source_path`; deterministic, no model) · `1487` (two on-disk artefacts compared) ·
`289` (works-not-filenames from `source_ids`) · `290` (`emerging` remap) · `298` (**premise falsified** — see below) ·
`630` (deterministic REPLAY over stored raw labels, by the bug's own words) · `703` (`discipline_raw` backfill from the
S4 checkpoint) · `706` (macro projection is deterministic since D-2929) · `899` (S0 re-key; 0 duplicate basenames
measured) · `919` (two named files, `keep_pre_existing`) · `921` (needs one config key + two owner words) · `1474`
(content-hash passages) · `1475` (40/40 pairs byte-identical; `safe_delete` for 610 copies) · `1436` (`check_checkpoint_integrity.py` is **ABSENT** — repo text, then a pure read)

## CORPUS — closing genuinely needs compute (grouped, not per-row, so no reason is invented)

- **model re-extraction / re-classification:** 279, 303, 304, 629, 635 (4 clusters, minutes), 700, 701, 749, 772, 1333, 1343, 1432, 1433, 169 (31 rows), 237 (3-model vote), 238 (673 verdicts, none on disk), 704, 719, 1479, 1481
- **re-chunk / re-embed / re-convert:** 288, 595, 594, 1465, 1476, 1478 (the 19 books), 1486, 723, 293, 800
- **needs a fresh harvest or instrumented run:** 915
- **CRITICAL — BUG-651**, priced separately below

## BUG-651, THE ONE CRITICAL — bounded, and NOT a 117-hour rerun

VERIFIED IN CODE 2026-11-19: the S5 checkpoint `knowledge pipeline/stage5_verify/t11/checkpoint.jsonl` carries
`evidence_passages` / `evidence_passages_shown` / `s5_reason` and **no per-passage scores**; the one score ledger,
`knowledge pipeline/metrics/nli_calibration.json#raw_scores` (32,030 scores), has **no `fb_id`**, so pairs cannot be
regrouped into FBs.

Therefore the closing act is: **(1) add `fb_id` to `raw_scores` in the calibration producer** (repo text, ~10 lines —
WITHOUT this, the pass produces scores that still cannot be re-aggregated), then **(2) one verification pass** over the
**19,078 evidence passages already on disk**, then **(3)** re-aggregation by the already-landed, model-free
`_or_entail_and_no_contra_verdict()` (`pipeline/stage5_verify.py:278`, `tests/test_or_entail_no_contra.py`).

PRICED: ~19k DeBERTa inferences — smaller than the 32,030-pair calibration artefact already in the repo, minutes-to-an-
hour on local hardware, $0. This is **verification of rows already extracted**, which D-3474 clause 3 does not forbid;
it is not re-extraction, and no new corpus is produced.

## Counts

| | 2026-11-15 reading | this retake |
|---|---|---|
| LANE-A | 237 | **240** (773, 1435, 1464 moved in after their proofs were RUN) |
| LANE-B | 62 | **58** (3 moved to LANE-A; **BUG-223 removed because it is CLOSED** — the list is corrected, not just the count) |
| LANE-C | 49 | **49** |
| **placed total** | 348 | **347** — the 348 of the 2026-11-15 reading included BUG-223, closed 2026-11-19 |
| — closable by a read (DISK) | 0 placed | **22 open candidates** (223 closed; 773/1435/1464 moved to LANE-A) |
| — of those, VERIFIED this act | — | 3 moved + 2 live defects named (711, 1464's enforcement) |
| — genuinely CORPUS | 62 | **36** |
| — closable from this act | — | **0** (see above: each of the three keeps a named limb) |

**D-3590's record was minted at 348 / 59, minutes before this correction, and that is not a contradiction.** The
sentence was true of the artifact at the moment of mint; the artifact then corrected itself in the same act. **The
artifact is the home of the count** (it is what `config/lane_a_waves.yaml#partition.artifact` parses), and a decision
states a rule. D-3591 carries the one-line reconciliation so a reader who compares the two numbers finds the
explanation rather than a discrepancy.

## What this does NOT claim

1. **Not** that the 18 candidates are closable — only that their proof needs no compute. Each must be run; two of the
   eight that WERE run turned out to be red or partial, which is the argument against re-laning on identification.
2. **Not** a re-scope of D-3474. The clause stands; this file reads its scope. If that reading is wrong, the act to
   correct it is a decision, not an edit to this artifact.
3. **Not** that LANE-B is empty-able. 36 rows need compute and 32 of them need a model; the debt is real, it is simply
   smaller than the label said.

## Supersession

This reading **supersedes** `BUG_LANE_PARTITION_20261115.md` as the lane reading named by
`config/lane_a_waves.yaml#partition.artifact`. The 2026-11-15 file is retained unedited as the historical reading.

## LANE-A — 240 (delegable, repo text only)

BUG-099, 151, 224, 242, 253, 255, 257, 258, 259, 260, 264, 265, 266, 275, 277, 282, 287, 292, 294, 295, 296, 314, 315, 317, 318, 331, 333, 334, 336, 343, 349, 351, 352, 354, 355, 356, 359, 360, 366, 367, 377, 378, 382, 389, 395, 398, 401, 406, 411, 412, 417, 419, 420, 426, 427, 431, 432, 433, 450, 452, 456, 464, 465, 468, 475, 477, 478, 482, 484, 520, 523, 524, 529, 545, 559, 593, 638, 640, 642, 643, 648, 650, 677, 680, 698, 702, 705, 720, 721, 736, 738, 743, 750, 771, 774, 781, 789, 790, 793, 795, 797, 802, 803, 805, 806, 810, 811, 812, 813, 815, 817, 818, 819, 820, 821, 834, 836, 846, 869, 875, 876, 877, 879, 889, 890, 891, 900, 901, 902, 906, 912, 914, 948, 950, 951, 964, 967, 972, 992, 999, 1001, 1002, 1028, 1030, 1033, 1034, 1035, 1041, 1048, 1049, 1050, 1051, 1052, 1053, 1054, 1055, 1056, 1057, 1058, 1064, 1069, 1074, 1076, 1077, 1103, 1107, 1110, 1113, 1126, 1136, 1141, 1152, 1153, 1154, 1156, 1157, 1159, 1160, 1162, 1165, 1166, 1179, 1181, 1190, 1195, 1199, 1217, 1232, 1238, 1246, 1258, 1261, 1264, 1280, 1299, 1303, 1306, 1320, 1337, 1338, 1340, 1342, 1348, 1358, 1361, 1362, 1363, 1364, 1366, 1367, 1373, 1380, 1382, 1384, 1392, 1395, 1400, 1406, 1416, 1419, 1430, 1437, 1440, 1455, 1458, 1459, 1460, 1461, 1462, 1463, 1466, 1469, 1472, 1480, 1482, 1485, 1489, 773, 1435, 1464.

## LANE-B — 58 (corpus-bound, not delegable)

BUG-160, 169, 237, 238, 279, 288, 289, 290, 293, 298, 303, 304, 312, 341, 594, 595, 604, 629, 630, 635, 651, 700, 701, 703, 704, 706, 711, 719, 723, 728, 737, 748, 749, 772, 780, 800, 899, 915, 919, 921, 1333, 1343, 1408, 1432, 1433, 1436, 1465, 1467, 1473, 1474, 1475, 1476, 1477, 1478, 1479, 1481, 1486, 1487.

## LANE-C — 49 (decision-bound, not delegable)

BUG-228, 267, 270, 273, 278, 280, 281, 316, 326, 381, 391, 400, 415, 416, 425, 448, 451, 454, 466, 480, 532, 731, 757, 832, 862, 905, 909, 911, 1024, 1036, 1059, 1106, 1133, 1150, 1178, 1202, 1204, 1206, 1207, 1239, 1254, 1285, 1407, 1410, 1438, 1439, 1445, 1446, 1447.

## Recurring defect shapes the reading turned up (each carrying many rows)

| Shape | Rows |
|---|---|
| a declaration with no consumer (D-3034 class) | 482, 484, 1362, 1407, 1445, 1466 |
| a rail nothing invokes | 482, 484, 529, 545 |
| a ladder that reports a prefix as the whole set | 573, 1157, 1232 |
| an instrument that states a proxy as a fact about the subject | 1136, 1480, 1482, 1489 |
| a register that cannot correct its own prose | 1204, 1206, 1400, 1395 |
| a write path that is not idempotent | 1034, 1342, 1159 |
| a review instrument that goes quiet exactly where it matters | 1048, 1103, 1153, 1416, 1458, 1464 |

## The first wave — 15 LANE-A rows, ranked by what they unblock

| # | Bug | Why it is first |
|---|---|---|
| 1 | **BUG-1469 (CRITICAL)** | the model-call wall-clock guard is defeated by an untimed nested thread join — a lane can sit dead 18+ min while the engine burns 81 % CPU for a client that is gone |
| 2 | **BUG-875** | a `scripts` import can resolve to a foreign site-packages package, making a declared FATAL rail interpreter-dependent |
| 3 | **BUG-1048** | R5 coverage depends on the reviewed file's length (UNPARSED at 26 KB) — the review rail is blind on the large files, and "no verdict" is indistinguishable from a pass |
| 4 | **BUG-1153** | the register's own writer is frozen by its own size cap — the file that mints decisions cannot be reviewed, therefore cannot be fixed |
| 5 | **BUG-1157** | the ladder reports a prefix as the whole set (6 of 7 faults hidden); this is the receipt every "health is green" claim rests on |
| 6 | **BUG-1367** | the lane census classifies by "a path exists" rather than "an instrument can decide"; a string-typed `bugs:` cell hides 12 ACTIVE records — the prior artifact this triage replaces |
| 7 | **BUG-1466** | a prose parenthetical in a heading is read as a status slot, so a live bug is parked by wording — the 348 population is not stable under edits |
| 8 | **BUG-1364** | the R5 reviewer returned APPROVE then REJECT on byte-identical content: "commit by waiting" is a standing fail-open |
| 9 | **BUG-545** | 17 of 60 health rails are untracked — the control plane cannot see a quarter of itself |
| 10 | **BUG-482** | three checks are invoked by no recipe and nothing diffs `check_*`/`verify_*` against the justfile |
| 11 | **BUG-523** | reserved fixture ids D-2650/D-2651 were spent as fixture data — a fabricated record is indistinguishable from a governed one |
| 12 | **BUG-999** | a single-concept store write bypasses `write_guard` and the mutation journal |
| 13 | **BUG-1342** | one `safe_append` wrote the same block twice; the append-only register can duplicate itself and still look well-formed |
| 14 | **BUG-1361** | the owner lane reads zero because an owner act is never parked as a row — the face promises the opposite of what it does |
| 15 | **BUG-1380** | a declared served window is contested by nothing: the register says 131,072, the engine refuses 32,866 |

Close runners-up, same shapes: BUG-1373 (app alive, port silent — the guard's only action was a no-op), BUG-1136 (rails
promote a proxy to a fact), BUG-1181 (one model's unload aborts another's request), BUG-1261 (the whole-set verdict
depends on which `python3` the caller exported), BUG-992 (the S4 writer derives `classification_status` from
`failure_mode` length).

## Delegability, stated plainly

**LANE-A is the only lane a single-shot no-loop auditor can carry.** In every row the defect and its whole verification
material are repo text: the bug names a file, a key, a rail, a register cell or a receipt, and one invocation
(`just <recipe>`, `python3 scripts/<check>.py`, a grep, a diff of a declared expectation against an extracted value)
produces a verdict comparable to what the bug claims. **LANE-B is not delegable** — closing requires touching book text
or an S0–S6 artifact (re-chunk, re-cluster, re-label stored rows, backfill projections, re-stamp 17,905 clusters,
re-verify 286 bundles, run a stage that has not run), and a hosted seat cannot read the corpus at all without moving it
off the box (C3). **LANE-C is not delegable** — the closing act is an owner word, a threshold, a fork or a ratification;
an auditor handed one can only produce a recommendation, which leaves the bug exactly as open as it was.

## Six rows assigned on judgement the text does not fully settle

- **BUG-1438** → C. Missing: the owner of the 1.48× ontology-drift trade-off and a declared determinism requirement.
- **BUG-1439** → C. Missing: the statistic of record and a bar; the body proves the current pair is a category error and names no replacement value.
- **BUG-1446** → C. Missing: whether the depth axis is repaired, re-scoped or retired.
- **BUG-1407** → C. The bug says of itself that wiring the age rule "is a decision, not a patch"; missing: whether entry mtime or declared provenance decides age.
- **BUG-1455** → A, with secondary B if a reader counts sidecars as stage artifacts.
- **BUG-1406** → A, secondary B; the body settles which number is the work (the door's 106), and what is missing is a register sentence retiring the census's unit for planning.
