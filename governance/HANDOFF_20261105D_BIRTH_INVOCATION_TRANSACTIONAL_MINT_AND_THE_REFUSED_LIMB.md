# HANDOFF 2026-11-05 (D) — THE BIRTH READING GETS AN INVOCATION, THE MINT GETS A TRANSACTION, AND ONE VERDICT THAT REFUSED TO LAND

**Head at close** `f2dda9a0` · **whole-set scan** 219 line(s), **0 fault(s)**, 695.1 s at that head (fingerprint
`572d2bc82376624b`) · **registers** 1419 decisions (stamp `a49705bba278edd9`) / 1107 bugs (296 open, DIVERGENT 0) /
71 open tasks (0 OWNER-moved) · **boot** rc 0 against the receipt.

**CERTIFIED, AND THE CERTIFICATION TOOK THREE SCANS — which is itself the lesson.** Scan 1 (`346a4f09`) was red on the
config-default census (707 ≠ 708) because this sitting added a module: BUG-1263. Scan 2 (`4e7e718b`) was red on the
route graph because CLOSING BUG-1251 left its disposition behind: the closure cascade, recorded as an addendum to that
bug. Scan 3 (`f2dda9a0`) is green. **Every one of the two reds was a consequence of a change this sitting made
correctly** — the set does what D-2983 built it for.

---

## §1 WHAT THIS SITTING DID, IN ORDER

**1.1 D-3319 — the R5 width decision (owner word).** The owner took remedy (c): `reviewers_in_flight` 2 → 1, on the
cache-matched reading (median ratio 0.984, concurrent wall = the serial SUM). BOUNDED supersession of D-3311's width
clause only; D-3318 acknowledged, not superseded.

**1.2 D-3320 (BUG-1262) — the birth reading is a BOOT step.** `just health-boot` now runs
`scripts/session_birth_preflight.py --record`. rc 1 BREACH is FATAL (a declared class the birth contradicts must be
resolved before the sitting conducts); rc 2 CANNOT DECIDE stays loud and tolerated (a resumed session inherits a stale
declaration). Its ledger is a TRACKED file, so `already_recorded` makes the append idempotent per
(session, class, class_source, sitting_declared_at, verdict_rc) — a re-run writes nothing.
MEASURED: run 1 `VERDICT OK` + `RECORDED`; run 2 `ALREADY RECORDED (stamp 20261105T123201Z)`, ledger untouched;
selftest 41/41.

**1.3 D-3321 (R-29, owner-approved) — the mint is ONE transaction.** `--mint --apply` now REQUIRES `--narrative <file>`;
the block is judged against `config/decisions_policy.yaml#membership.id_patterns` (the membership rail's own grammar),
staged BEFORE the registry moves, with the census re-derived in the same invocation. The order is a decision: an orphan
narrative is a membership FAULT (loud), a record with no narrative is a lag the log's header DECLARES (silent) — the
act may leave only the loud one. Exemptions named: preview, `--restore-ids`, and a block already staged.
MEASURED: D-3321 minted through it (`staged narrative +31 line(s)`, `merged 1 … total=1417`), membership 0 faults,
selftest 90/90, and the refusal seen to fire with nothing written.

**1.4 D-3322 (BUG-1248) — the memory floor has one home.** `config/pipeline_config.yaml#resources.memory_floor_gb: 8.0`
is read by `pipeline/memory_guard.py#declared_memory_floor_gb()`, which fails closed on an absent key. The code default
becomes `None`, the `just preflight` line drops its own LOWER `--min-gb 6`, and the bench floor is renamed
`bench_min_free_gb` (a different quantity, no reader). `--min-gb` survives with NO default, as a visibly STRICTER
override. MEASURED: `python3 pipeline/memory_guard.py` → "need ≥8 GB", rc 0, no flag.

**1.5 D-3323 (BUG-1264) — one limb did not land, and the register says so.** `pipeline/stress_test.py`'s `6.0` was
fixed and REVERTED: the R5 commit rail requires a deep-tier APPROVE and the reviewer returned
`INSUFFICIENT` → `UNPARSED` → `INSUFFICIENT` → `INSUFFICIENT` on the same bytes in 55 s, its one readable concern being
a PRE-EXISTING whole-file property. D-3322 was corrected in place through the declared amendment route with D-3323 as
its licence (`--because D-3323`), so no claim in the register asserts an edit that does not exist (BUG-1252).

**1.6 Bug register moves.** BUG-1262 FIXED (the boot invocation). BUG-1263 FIXED (the config-default census counted
modules; second occurrence in one day → the R-30 FAMILY is named). BUG-1251 CLOSED (dissolved by D-3319, not by a better
instrument). BUG-1261 CORRECTED (remedy (a) in force since `abf08251`; the residue is the DOOR). BUG-1264 OPENED (file-
scoped vs diff-scoped review).

---

## §2 THREE READINGS CORRECTED BY MEASUREMENT — DO NOT REPEAT THEM (D-3038)

1. **"D-3310's owed reading is doubly owed" is FALSE.** D-3310 is SUPERSEDED by D-3311, and the reading was taken:
   `governance/R5_WIDTH_READING_20261105.json` (0.970 / 0.984 / 1.046, median 0.984, arms declared cache-matched vs
   cold). BUG-1254's entry records it as owed no longer. **A re-take is 16 model calls to re-learn a fact.**
2. **BUG-1261's remedy (a) was already in force.** `scripts/run_ladder.py#run_lines` sets `env = child_env()` since
   `abf08251` (2026-10-29). The bug's fourth sentence is false as written; the residue is a rail invoked BY HAND.
3. **BUG-1251 could not flap any more.** At declared width 1, `declared_width` returns `(1, 0.0)` and
   `headroom = … if declared > 1 else True` (`r5_review_gate.py:818`): the sample is never taken.

---

## §3 HIDDEN CONFLICTS AND FUTURE TAX FOUND (the owner asked for these explicitly)

1. **`config/r5_review_gate.yaml#concurrency.min_free_gb` is now INERT.** It is parsed only when the declared width is
   > 1, and the width is 1. A declared value that decides nothing is a reader trap (a future reader will believe the
   memory floor gates R5 reviewing) and the BUG-548 shape. **Disposition owed**: declare it receipt-only, or retire it
   under BUG-1258's expiry rule. Do not leave it silently inert.
2. **BREACH-is-fatal at boot is a deliberate sharp edge.** A sitting that declares `execution`/`code_generation`
   (`local_mandatory`) while born on `custom_deepseek` fails `just health-boot`. Intended — but a failing boot step
   looks like a broken repository. The remedy prints both stamps; the manual instruction is §4.3.
3. **The R5 gate judges the FILE, not the DIFF** (BUG-1264). A one-line fix inherits the whole file's standing verdict,
   and the only door left is a re-draw — the shopping BUG-1199 names. Four draws in 55 s is also new evidence for
   BUG-1199, and one draw returned `INSUFFICIENT` with NO readable concern at all (a verdict a reader cannot act on).
4. **The config-default census counts MODULES**, so every new file is a governance event (BUG-1263, twice in one day).
   Options priced in the entry; the choice changes what the receipt MEANS, so it is a decision.
5. **R-29 covers `--mint` only.** `--amend`, `--set-state` and the repair routes still edit a record without staging
   prose. Named, not hidden.

---

## §4 MANUAL STEPS (each one is verifiable, and none is urgent)

**4.1 Certify the head as a whole set** (the one thing this sitting could not afford twice — ~12 min, 0 model calls):
```
caffeinate -dimsu /Users/barn/miniforge3/bin/python3 scripts/run_ladder.py --collect health
```
Expect 219 lines / 0 faults (the census fault is repaired and `check_tests.py --check` is green at `87e4824f`).
**Run it with the lid OPEN** (§4.2 of handoff 2026-11-05C still binds: `SleepDisabled` is 0).

**4.2 Re-declare the sitting on the NEXT sitting.** `agent/session_seed.yaml#sitting` must be written with a FRESH
`declared_at` in one act with the class. Forgetting it is loud by design — `just health-boot` answers CANNOT DECIDE with
both stamps printed. This sitting's declaration is `2026-11-05T12:07:35Z`, class `orchestration`.

**4.3 If `just health-boot` prints BREACH** (rc 1): read the two stamps it prints. Either the class is wrong for this
sitting (re-declare `sitting.class`) or the birth is (move the provider). Do NOT edit the rail: the refusal is the point.

**4.4 Minting is now two files.** A decision needs its record AND its narrative:
```
python3 scripts/recompute_decision_summary.py --mint /tmp/dNNNN.yaml --apply --narrative /tmp/dNNNN.md
```
A preview without `--apply` still owes nothing.

---

## §5 NEXT CRITICAL STEPS, IN CONSEQUENTIAL ORDER

1. **`just health-full` to certify `87e4824f`** (§4.1). It is the only receipt a later sitting can inherit, and the last
   one is red-by-one at an older head.
2. **BUG-1264's diff-scoped review decision** — the highest-leverage rail change left: it unblocks every one-line fix to
   a deep-tier file, and its exit already exists (`gate_one(..., context, ...)`). A rule, not a mechanism.
3. **`concurrency.min_free_gb`'s disposition** (bug + decision, one line): receipt-only or retired under BUG-1258.
4. **BUG-1258's second rail — R5's own `generator ≠ verifier` premise.** Copy the shape at
   `config/r5_review_gate.yaml#capability_assumption`; one rail per sitting.
5. **BUG-1246's measurement leg** (owner-gated: ONE real door child). Measure before building.
6. **Fan-out over independent verification** (owner-gated: model calls). Only against a measured baseline, width 1.
7. **BUG-1199's remedy** (owner decision: a stability suite on the reviewer gate, or a pooled run as the unit of a
   verdict). This sitting added four-draw evidence to it.
8. **D-3314 trigger watch** (no action): oMLX release touching MXFP4/oQ4e decode, 4-bit single-shot first-request
   latency, or the M1 prefill route. `just r5-width-reading` is the one command that re-tests the width.

---

## §6 WHAT THIS HANDOFF MAY NOT CLAIM

It does not claim the head is certified as a whole set (§4.1 owes that). It does not claim `orchestration` is the right
class for the sitting — the recorded disagreement stands: this sitting's dominant activity was `execution`, which is
`local_mandatory`, and under that class the SAME birth reads BREACH. It does not claim the R5 reviewer is wrong about
`stress_test.py` at the file level; it claims a file-level verdict is the wrong instrument for a one-line diff. It does
not claim the memory floor is unified everywhere: `config/r5_review_gate.yaml#concurrency.min_free_gb` is untouched and
inert, and `pipeline/run_diagnostic.py` still prints its own 8. It does not claim `gov_sync` is retired by R-29 — the bug
registry and the boot face are still re-derived there, and it remains the drift detector.
