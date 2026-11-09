# HANDOFF 2026-11-09 — THE SECOND VERIFIER IS BEING MEASURED; EVERYTHING ELSE THIS SITTING IS COMMITTED

Written mid-flight, deliberately: the bench below runs for hours and this session must survive a context cut.
If you are resuming, read §1, poll §2, and run §3 the moment the draw completes. Do not re-run anything.

## 1. STATE — WHAT IS DONE, AND ON WHAT EVIDENCE

Owner word this sitting: `download devstral`, then "if not working delete it / find a model that fits the role".

- **Devstral (candidate 1) — MEASURED, REFUSED, PARKED.** Provenance by CONTENT (3 shard sha256 = hub LFS oids,
  revision `97228558fcbdd1adefd39d515155db3a894b37f7`). Reading: n=48, acc 0.8958, margin +0.3958,
  **false_approve 0.1250 (3 of 24) against a 0.10 ceiling** → REFUSED on safety; context probe ADMITTED at
  100,162 chars. Minted **D-3417**. Bytes NOT deleted (D-3035): moved to `/Users/barn/.omlx/_unloaded/`, engine
  restarted through the control socket, `/v1/models` no longer offers it. **T-372 owes the owner's one-word
  ruling** (`delete devstral` / `keep devstral parked`); the registration stands.
- **A cascade from that park, found and fixed: BUG-1368.** Parking left the id registered with its bytes in the
  declared `parked_dir`, and the two-root phantom rule called it phantom, so `bench_preflight` refused EVERY
  bench — including a reading about a different model. `scripts/list_model_phantoms.py` now resolves
  served/parked/missing (12/12 controls, five new), R5 APPROVE `sha256_16=09a116411695400a`.
- **T-322 — CLOSED on measurement.** 8 items × 3 rotated rounds = 24 draws, 0 verdict flips, 0 text flips
  (232.2 s). Option order at n=20: all 10 REJECT-gold invariant, 2 of 10 APPROVE-gold moved AWAY from an
  over-block (`rvv3-ok-atomic-write` REJECT→INSUFFICIENT, `rvv3-ok-dry-run` REJECT→APPROVE), flip_rate 0.1 — and
  those two are exactly the incumbent's published 0.0833 false_reject. Option order is part of instrument
  identity: `996259aa5f875d83` → `82aad8b033483e97` (measured with `_IFP_CACHE` cleared). Clause (a) hunk order is
  not performable on a whole-file seat (D-3168) — recorded as scope, not faked.
- **BUG-1367** filed (lane census classifies by "the path exists", not "the instrument can decide"; five limbs).
  Remedy NOT taken: `scripts/check_bug_lanes.py` is deep tier and needs its own R5 + red loop.
- **BUG-399, BUG-526 CLOSED** on readings the 2026-11-07 closure audit had held them for. BUG-524 deliberately
  NOT closed (the register holds it for a second finding with no other home).
- Faces synced and equal: **1513 decisions / 1211 bugs / 303 open bugs / 75 open tasks**.

## 2. IN FLIGHT — THE SEED CANDIDATE'S SINGLE DECLARED DRAW

- Model: `mlx-community/Seed-OSS-36B-Instruct-4bit`, revision `ae959dfb7aaa98154fdfe18dd46a003c46112bc2`,
  apache-2.0, 36.15 B, 524,288 positions, 18.95 GiB. **Provenance proved:** the four shard sha256 equal the hub's
  LFS oids at that revision, byte sizes equal too.
- Criterion declared BEFORE the first call: `governance/evidence/t372_seed_criterion_20261109.json`
  (margin ≥ 0.15, false_approve ≤ 0.10, false_reject ≤ 0.25, min_n 20, temp 0.0, budget 4000; the four
  kill criteria declared first; a separate `seat_change_bar` FA ≤ 0.0417 / acc ≥ 0.9375 that decides only a
  RECOMMENDATION, never admissibility).
- Run: `tools/model_eval_suite.py --models Seed-OSS-36B-Instruct-4bit --suites reviewing_verdict`, PID 90618,
  log `temp/t372_seed_bench.log`, started 18:27:27 local. **ONE draw, NO re-run, NO re-prompt.**
- Per-item rows land in `governance/model_eval_checkpoint.jsonl` (`model == Seed-OSS-36B-Instruct-4bit`).
  It reasons before it answers: ~5.3–6.0 tok/s, ~150–410 s per item, so the draw takes ~5 h.
- **DO NOT run anything else on the engine while it draws.** Measured cost of doing so: the R5 review of the
  phantom fix loaded a third model, and the reviewer itself fell to 3.0 tok/s (10× slower). No R5 draw, no bench,
  no probe until this finishes.

## 3. THE MOMENT THE DRAW ENDS — exact commands, in order

1. Read the gate row: `python3 -c` over `governance/r5_review_gate_bench.jsonl`, last `r5_review/reviewing_verdict`
   row whose `model` is `Seed-OSS-36B-Instruct-4bit`. It carries acc, margin, the three rates WITH their
   populations, `rate_unit`, `instrument_sha256_16`, `cfg_fp`, `rows_off_instrument`, `reasons`.
2. Record it — the producer is the T-371 quoter, extended to take a criterion (one home, no near-copy):
   `python3 governance/evidence/t371_record_reading_20261109.py Seed-OSS-36B-Instruct-4bit --criterion governance/evidence/t372_seed_criterion_20261109.json --receipt governance/evidence/t372_seed_reading_20261109.json`
   It refuses unless (i) `config/r5_review_gate.yaml#bench` equals the declared criterion key-by-key, (ii) the row
   is on instrument `996259aa5f875d83` over 24/24 gold, (iii) the subject is the declared candidate. It also runs
   the 100,000-char context probe through `bench_preflight.probe_cell` and quotes `cost_of_the_draw`.
   Both refusals were tested RED before the draw: no-row → rc 1; wrong subject → rc 1.
3. Mint the decision the reading leaves behind (write_guard `canonical_text`; `--restore-rendering` if refused).
4. `python3 scripts/bug_status.py && python3 scripts/recompute_decision_summary.py --apply && python3 scripts/gov_sync.py --apply`
   then commit. The receipt path is already granted in the plan (537 may_touch entries).

## 4. WHAT THE READING WILL AND WILL NOT SAY, DECLARED BEFORE IT LANDS

- **A pass is not a promotion.** Moving a model into the R5 seat is an owner act; the incumbent keeps the seat.
- **A pass is not "better".** One interval is 1/24 = 4.17%; two rows inside it are the same measurement.
- **Cost is quoted, never judged.** The criterion declares NO latency ceiling. A candidate at ~5 min per file
  against the incumbent's ~10 s is a fact the PROMOTION decision must weigh — inventing a bar now would be a
  threshold chosen by its result (BUG-1199/D-3323).
- **The bench-evidence branch is pre-declared:** if an INDEPENDENT family also fails on `false_approve`, the
  inference is about the KEY, not the market, and the next act is T-116 plus T-322's line of work — not a third
  download.

## 5. NEXT CRITICAL STEPS, IN CONSEQUENTIAL ORDER

1. The Seed reading (§3) — the only live measurement.
2. **T-372, owner**: one word on the 14.07 GiB parked in `~/.omlx/_unloaded` (`delete devstral` / `keep devstral
   parked`). Owner lane, 1 row open.
3. **BUG-1367 remedy** — limb (b) first (a `bugs` cell declared as a STRING silently vanishes, moving five rows);
   needs a red loop and a deep-tier R5. Limbs (a), (c), (d), (e) each need their own decision; (d) (date-only
   receipt) will destroy today's 14:07 receipt on the next `--receipt` run, so fix it before re-running the census.
4. **T-116** — the generator that ADDS harder/abstract/adversarial goldens for the retrieval ruler (a DIFFERENT
   instrument from the R5 bench, which T-362 already grew to 48 items / 24 REJECT-gold). Gate: merged draft +
   merged review sheet, candidates pooled across production/fts/vector/hybrid legs, human signs only the new rows,
   and the existing applier is the only writer. Ends at an owner signature.
5. The 13 runnable L2 units from the delegated audit (`U1 STORES … U13 RESEARCH RUNNER`), proofs parallel and
   CLOSURES SERIAL, with U10 (whole-set ladder) alone and last, U9 ⊂ U10, U4 colliding with U10's journal writes.
6. The 28 L2 rows that need a human judgement — each with a quoted reason — and the 22 `L1_receipt` candidates
   (D-3413: not machine-assignable).
7. Carried debt, unchanged: git-duplex rotation at `keep_newest_per_name: 2` for the 477 content-confirmed rows
   only; T-365 doc lifecycle (414 .md against a "5 newest" table nothing reads); 4.98 GiB stale checkpoints;
   `decision_registry_wellformed` 15 non-id-shaped citation values; ladder debt; BUG-1363's open owner question.

## 6. OUTCOME — §2 AND §3 ARE SUPERSEDED BY THIS SECTION (added 2026-11-09 21:20)

**The draw resolved, and the answer is UNMEASURED.** 48 per-item rows exist: **19 carry a verdict, 4 carry none,
29 never reached a model.** At item 20 the oMLX app was **jetsammed** (control socket gone, no `omlx-server`
process, a Metal compiler service failure in the same minute); draw 20 died in `ChunkedEncodingError` after 320 s and
draws 21–48 each failed in **0.0 s** with `ConnectionError`.

**The criterion decided it before the draw did.** Kill 1: *more than 2 UNPARSED/INSUFFICIENT of 48 → the cell is
UNMEASURED and the candidate is not ranked.* Measured **4**, each at `finish_reason stop` after 2,444–3,634 tokens.
Counts only grow, so **no re-run was taken** — a re-run could change only a rate, which is the shopping the criterion
forbids by name. **The engine was restarted; nothing else was run against it.**

- **D-3418** minted (registry 1513 → 1514): the draw as it went, why the gate row is not a reading, the kill applied,
  the contract finding, and the forward rule that the OUTPUT CONTRACT (budget **and** whether reasoning counts) must
  be declared BEFORE any future draw.
- **BUG-1369 (HIGH, OPEN)**: a mid-run transport death publishes a plausible gate row and misleads in **both**
  directions — the survivors read as a weak reviewer, while failed draws drop out of the denominator (a death at item
  25 would have cleared `min_n` on a denominator of its own choosing). Remedy NOT taken: `tools/model_eval_suite.py`
  is deep tier and is the live instrument; it needs a red loop against this draw's own 48 rows and an R5 APPROVE.
- **Receipt**: `governance/evidence/t372_unmeasured_reading_20261109.json`, written by
  `governance/evidence/t372_unmeasured_reading_20261109.py`, which computes **no rate** and refuses to write unless
  the criterion's kill has actually fired.
- **Faces**: 1514 decisions / 1212 bugs / 304 open bugs / 75 open tasks.

**THE NEXT ACT IS NOT ANOTHER DOWNLOAD.** §5 order stands, with two amendments: (1) T-372's owner word is now the
only open item on this thread; (2) the **103 GB `~/.omlx/ssd_cache` on a disk with 105 GB free (89 % full)** is the
most likely cause of the jetsam and will kill the next long bench too — it needs a row of its own before any further
multi-hour measurement is attempted.
