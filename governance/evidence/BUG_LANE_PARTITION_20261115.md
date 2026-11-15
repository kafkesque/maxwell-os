# OPEN-BUG LANE PARTITION — 348 open bugs, body-level triage (2026-11-15)

Instrument: independent read-only delegate over `governance/bug_status.json#open` (348 entries) and the full body of
each bug in `governance/buglog.md` (1,012,987 chars read; min 83, median 2,035, max 29,360 (BUG-1343); 63 bugs carry
more than one section, all sections concatenated). Ten open bugs (BUG-099, 151, 160, 169, 223, 224, 228, 237, 242, 267)
have **no body in the current log** — they sit in the 2026-10-06 reconciliation block where headings were re-synced after
the 2026-09-03 tiering without bodies; their text was recovered from
`archive/governance_pre_tiered_2026-09-03/buglog.md` and `temp/buglog_full.md`.

**Rule applied: the lane is the lane of the CLOSING ACT.** Where the trigger is a code defect but the closure is a corpus
write, the bug is B and the code side is named; where the code work is trivial and the gate is an owner word, a
threshold, a fork or a ratification, the bug is C.

| Lane | n | % | The closing act | Delegable to a single-shot no-loop auditor |
|---|---|---|---|---|
| **LANE-A / REPO-TEXT** | **237** | 68.1 % | author or audit repo text — rail, script, config key, register/face, gate, instrument, test, boot/handoff | **yes** |
| **LANE-B / CORPUS-BOUND** | **62** | 17.8 % | read or rewrite book text or an S0–S6 artifact — chunks, clusters, embeddings, extracted records, labels, NLI, store rows | no |
| **LANE-C / DECISION-BOUND** | **49** | 14.1 % | an owner ruling, a threshold, a fork, or a governed ratification | no (it can only recommend) |

Nine bugs span two lanes; the lane named is the closing act and the other is named as secondary (4 secondary-A,
5 secondary-B: BUG-1406, 1410, 1438, 1439, 1445, 1446, 1447, 1462, 1463).

## A title screen was measured against this partition and failed

A keyword screen over the 348 **titles** produced 119 repo-text / 78 corpus-bound / **151 undecidable**. Reconstructing
the same discriminator reproduces its shape (129 / 69 / 150), so the aggregate is stable and one or two borderline rows
may swap.

- Said repo-text, is corpus-bound: **2** (BUG-919, BUG-1408).
- Said corpus-bound, is repo-text: **29** (BUG-151, 260, 295, 317, 331, 333, 355, 411, 420, 426, 450, 477, 640, 698, 736,
  774, 836, 900, 912, 914, 1113, 1152, 1303, 1348, 1395, 1455, 1472, 1485, 1489) — their titles carry label/sheet/model
  vocabulary ("ANCHOR", "FORM", "ruler", "kappa") while the artifact being repaired lives under `governance/evidence/`.
- Said repo-text, closing act is a decision: **21**.
- Said corpus-bound, closing act is a decision: **7**.
- **Misclassified: 59 of the 197 it was willing to place (30 %); plus 150 of 348 (43 %) it declined to place at all — of
  which 102 are LANE-A.**

**The abstention was the screen's most expensive error: the biggest block of delegable work is exactly what a title could
not see.** The pattern a title cannot encode: a title names *the thing that surprised the author*, not the thing that must
be touched. "Chunker dead" (BUG-594) is a corpus re-chunk; "ANCHOR-2 sheet disagrees with ruler" (BUG-677) is a
governance artifact; "owner lane reads zero" (BUG-1361) is a register fix.

## LANE-A — 237 (delegable, repo text only)

BUG-099, 151, 224, 242, 253, 255, 257, 258, 259, 260, 264, 265, 266, 275, 277, 282, 287, 292, 294, 295, 296, 314, 315,
317, 318, 331, 333, 334, 336, 343, 349, 351, 352, 354, 355, 356, 359, 360, 366, 367, 377, 378, 382, 389, 395, 398, 401,
406, 411, 412, 417, 419, 420, 426, 427, 431, 432, 433, 450, 452, 456, 464, 465, 468, 475, 477, 478, 482, 484, 520, 523,
524, 529, 545, 559, 593, 638, 640, 642, 643, 648, 650, 677, 680, 698, 702, 705, 720, 721, 736, 738, 743, 750, 771, 774,
781, 789, 790, 793, 795, 797, 802, 803, 805, 806, 810, 811, 812, 813, 815, 817, 818, 819, 820, 821, 834, 836, 846, 869,
875, 876, 877, 879, 889, 890, 891, 900, 901, 902, 906, 912, 914, 948, 950, 951, 964, 967, 972, 992, 999, 1001, 1002,
1028, 1030, 1033, 1034, 1035, 1041, 1048, 1049, 1050, 1051, 1052, 1053, 1054, 1055, 1056, 1057, 1058, 1064, 1069, 1074,
1076, 1077, 1103, 1107, 1110, 1113, 1126, 1136, 1141, 1152, 1153, 1154, 1156, 1157, 1159, 1160, 1162, 1165, 1166, 1179,
1181, 1190, 1195, 1199, 1217, 1232, 1238, 1246, 1258, 1261, 1264, 1280, 1299, 1303, 1306, 1320, 1337, 1338, 1340, 1342,
1348, 1358, 1361, 1362, 1363, 1364, 1366, 1367, 1373, 1380, 1382, 1384, 1392, 1395, 1400, 1406, 1416, 1419, 1430, 1437,
1440, 1455, 1458, 1459, 1460, 1461, 1462, 1463, 1466, 1469, 1472, 1480, 1482, 1485, 1489.

## LANE-B — 62 (corpus-bound, not delegable)

BUG-160, 169, 223, 237, 238, 279, 288, 289, 290, 293, 298, 303, 304, 312, 341, 594, 595, 604, 629, 630, 635, 651, 700,
701, 703, 704, 706, 711, 719, 723, 728, 737, 748, 749, 772, 773, 780, 800, 899, 915, 919, 921, 1333, 1343, 1408, 1432,
1433, 1435, 1436, 1464, 1465, 1467, 1473, 1474, 1475, 1476, 1477, 1478, 1479, 1481, 1486, 1487.

## LANE-C — 49 (decision-bound, not delegable)

BUG-228, 267, 270, 273, 278, 280, 281, 316, 326, 381, 391, 400, 415, 416, 425, 448, 451, 454, 466, 480, 532, 731, 757,
832, 862, 905, 909, 911, 1024, 1036, 1059, 1106, 1133, 1150, 1178, 1202, 1204, 1206, 1207, 1239, 1254, 1285, 1407, 1410,
1438, 1439, 1445, 1446, 1447.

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
