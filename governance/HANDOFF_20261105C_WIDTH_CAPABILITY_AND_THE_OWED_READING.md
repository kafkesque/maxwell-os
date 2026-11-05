# HANDOFF 2026-11-05 (C) — THE COMMIT CLOSURE, THE WIDTH'S CAPABILITY CLAIM, AND THE READING D-3310 OWED

**Head at close** `abd95dd6` · **ladder** 219 line(s), **0 fault(s)**, 688.8 s, worst rc=0 (fingerprint
`572d2bc82376624b`) · **boot** rc 0 against that receipt · **faces** 1414 decisions (stamp `936da1b380015c8c`) /
1103 bugs (296 open, DIVERGENT 0) / 71 open tasks.

---

## §1 WHAT THIS SITTING DID, IN THE ORDER IT DID IT

**1.1 The sitting's class is now declared on the boot face** (D-3317 / BUG-222, committed earlier at `f9a232b3`).
`--class` became optional, its SOURCE is recorded on every receipt, and a declaration dated before the session was born
is refused instead of read as this sitting's claim. `just birth-preflight` carries no argument.

**1.2 The commit boundary's PATH is a declared closure** (BUG-1260). `commit_boundary.path_closure` declares the tools
the prelude guarantees and the `pin_lines` that establish it; `check_rail_registry.py#closure_faults` refuses a declared
rail line whose tool is outside that closure and refuses a hook that has DROPPED its prelude. 24/24 controls.

**1.3 The two regressions that fix caused were repaired at `62285e0c`** — both were the rails doing their job:
`must_contain` is a RAIL LIST consumed by `config/rail_mutations.yaml#coverage.boundary_join`, so appending two shell
assignments to it made `boundary_rails()` return `([], [fault])` and the consumer died with
`IndexError: list index out of range` at `check_rail_mutations.py:381`; and closing BUG-222 left its `unrouted`
exemption behind, read as `(v) STALE unrouted declaration`. The prelude moved to `pin_lines`; the exemption was removed.
Ladder at that head: 218 lines, 0 faults, 687.2 s.

**1.4 The R5 width's capability claim is declared, read and re-testable** (D-3318 / BUG-1258, `388a34a6`). This is the
sitting's substantive act. `config/r5_review_gate.yaml#capability_assumption` sits beside the width it justifies;
`scripts/r5_review_gate.py#capability_assumption` is its consumer and refuses five ways the declaration can lie;
`scripts/r5_width_reading.py` + `config/r5_width_reading.yaml` are the re-test instrument (11 controls, `--recompute`
door, `just r5-width-reading`), wired into the ladder as `--selftest` with guard class `fatal`.

**1.5 The three rails the new instrument tripped were repaired at `abd95dd6`**: a rival `decisions.summary`-shaped
derivation (`recompute` + a `summary` key) → renamed `rederive_from_receipt` / `reading_summary`; a new ladder rail with
no invariant family → F6 EXTRACTION & VERIFICATION RECALL; and a new module moved the config-default census 706 → 707, so
its receipt was re-recorded by its ONE writer (`counts.modules` 706 → 707, ceilings unchanged).

---

## §2 THE READING, AND WHY ITS NUMBER IS SMALLER THAN THE ONE THAT WAS QUOTED

`governance/R5_WIDTH_READING_20261105.json` — three pairs of real deep-tier files, each pair run SERIALLY (one file per
invocation; `plan_width` can never widen a one-file run) and CONCURRENTLY (the declared width 2) over the SAME bytes,
the cold call separated and the arms crossed:

| pair | subjects (chars) | serial, cache-matched | concurrent | ratio |
|---|---|---|---|---|
| a | `scripts/lib/brief_derive.py` (20,636) · `scripts/check_r5_verdicts.py` (18,099) | 24.148 s | 24.547 s | **0.984** |
| b | `scripts/check_rail_registry.py` (34,974) · `scripts/derive_brief.py` (33,265) | 26.890 s | 27.735 s | **0.970** |
| c | `scripts/session_birth_preflight.py` (56,674) · `scripts/lib/handoff.py` (58,220) | 35.026 s | 33.496 s | **1.046** |

Median **0.984**; no pair cleared the declared 1.3 threshold; **the concurrent wall equals the serial SUM of its two
subjects in every pair.** The engine serializes decode, so a second reviewer in flight is QUEUED, not overlapped.

**§2.1 THE 2.0–2.5× THAT THE FIRST TWO RUNS SHOWED WAS A PREFIX-CACHE ARTIFACT.** Same files, same digest, same tier,
same budget: `scripts/lib/handoff.py` costs **68.8 s on its first touch and 17.4 s on its second**. Both early runs put
the concurrent condition BETWEEN a cold serial pass and a warm one, so they compared a warmed concurrent run against a
cold serial sum — D-3310's own cold/warm confound, one layer down. It is why `config/r5_width_reading.yaml#arms` now
DECLARES which serial pass is cache-matched and which is the cold reference instead of the instrument choosing after
the numbers arrive. **Any future quote of a width "factor" must name its arm.**

**§2.2 WHAT THE READING MAY NOT CLAIM, AND WHAT IT REPRODUCED INSTEAD.** Verdict flips were seen at width 2 AND at
width 1 in the same sitting (`brief_derive.py` and `derive_brief.py`, unchanged digests, minutes apart, temp 0.0), so
this reading cannot attribute verdict loss to the width. BUG-1254's five-file reading remains that evidence;
**BUG-1199 is now reproduced on production files** rather than on the fixture bench.

---

## §3 HIDDEN CONFLICTS AND FUTURE TAX FOUND (the owner asked for these explicitly)

1. **A list a JOIN consumes cannot also be a list humans append to.** `commit_boundary.must_contain` is read by
   `coverage.boundary_join`, which refuses any line naming no `scripts/*.py`. Appending shell to it was not an extra
   item, it was a new fault class. Found the hard way; now documented in the block that carries it.
2. **`--recompute` had no source of truth until the receipt recorded one.** The first version stored only flat verdict
   lists, so the per-file quality column could not be re-derived and the reading had to be re-measured (16 model calls)
   to publish a readable receipt. A receipt that cannot be read back is not a receipt: `rows_brief` is now recorded at
   take-time, and `--recompute` REFUSES a receipt without it.
3. **A receipt path is a one-way door.** The second measurement was refused by the shrink guard AFTER its model calls
   were spent. Now declared: a new measurement may never reuse a receipt path; only `--recompute` may rewrite the one it
   read.
4. **`just` prepends the pinned interpreter, a rail invoked OUTSIDE `just` does not.** With `python3` = homebrew 3.14 the
   suite rail reports TWO false reds (`No module named datasketch`) that pass under `run.python_bin`. A whole-set verdict
   that depends on the caller's PATH order is a verdict about the shell — the BUG-1260 class at the ladder grain, and
   NOT fixed here. **Manual rule: export the pin first** (`PATH="$(sh scripts/resolve_python.sh --dir):$PATH"`).
5. **The width's premise is now formally defeated but the width is unchanged** (owner authority, P5/D-3311). This is a
   deliberate, recorded asymmetry, not drift: `capability_assumption.owner_owed` names it, and the next sitting must not
   read the reading as a licence to edit `reviewers_in_flight`.
6. **`capability_assumption` exists on ONE rail.** Five other rails still justify themselves with an unrecorded claim
   (R5's own generator≠verifier premise, S5's fail-closed NLI, D-2680's prefix rule, BUG-1010's attribution rules,
   BUG-1174's birth reading). That worklist is the residue BUG-1258 stays OPEN for.
7. **The reviewer's verdict is a draw, not a function of its input.** Two files flipped between APPROVE and INSUFFICIENT
   on unchanged digests within minutes at temp 0.0. Every rail that reads ONE run (including the commit rail) is reading
   one draw; the pooled run is the honest unit (BUG-1199).
8. **`gov_sync`'s `derived_fields` still keys on the LAST dotted segment** (`re.sub(..., count=1)`); a future `status:`
   above `session:` would be silently clobbered. Unchanged from handoff 2026-11-05(B) §3.1.

---

## §4 MANUAL STEPS (owner only, and each one is verifiable)

**4.1 The R5 width decision — the one this sitting exists to hand over.** Read §2, then choose ONE:
   * **(c) width 1 for the deep tier** — the reading points here; one line in `config/r5_review_gate.yaml`
     (`reviewers_in_flight: 1`) plus D-3311's successor naming this reading as the reason. Cheapest, and it removes a
     measured quality risk that buys no wall clock;
   * **(a) keep width 2** — defensible only if a wall-clock-neutral width has some OTHER declared benefit; name it in
     the block, or the next sitting will re-open this;
   * **(b) bind the width to the budget** — dies with the performance premise it was answering; do not take it without a
     new reason.

**4.2 Re-apply the Lock Screen setting** (still 900 s at the last reading, i.e. NOT taken):
   ```
   sysadminctl -screenLock off -password <your password>
   sysadminctl -screenLock status        # must print: screenLock is off
   ```
   The other two settings are confirmed by measurement: `AutoLogOut` is ABSENT from
   `/Library/Preferences/com.apple.loginwindow` (so no idle logout), and `pmset -g custom` shows sleep/display/disk
   sleep 0 on AC and battery with `hibernatemode 0`.

**4.3 Never run a ladder with the lid closed.** `SleepDisabled` is 0 (clamshell sleep armed) and every long run must
carry `caffeinate -dimsu <cmd>` at the CALL SITE. The ladder itself asserts `caffeinate -dimsu -w <pid>`; a 12-minute
scan with the lid shut is hardware suspend no assertion can hold.

**4.4 Re-declare `agent/session_seed.yaml#sitting` at the start of the NEXT sitting**, with a fresh
`sitting.declared_at`. Forgetting it is loud by design: `just birth-preflight` reads CANNOT DECIDE with both stamps.

**4.5 If you want the width re-tested after an engine or model change** (D-3310's trigger, D-3314's watch):
   ```
   just r5-width-reading                 # ~10 min, 16 real reviewer calls, under caffeinate
   ```
   A new DATE-STAMPED receipt is written; the arms and the corpus are in `config/r5_width_reading.yaml`.

---

## §5 NEXT CRITICAL STEPS, IN CONSEQUENTIAL ORDER

1. **§4.1 — the width decision.** Highest leverage by construction: it is the only open item where a measurement is
   already in hand and the act is one line. Everything below is independent of it.
2. **BUG-1248 + BUG-1251 together** (both LOW, same shape as the sitting-class fix): one declared home for the memory
   floor (a code default plus a second value on a just line today) and one for the concurrency instrument. Observed LIVE
   this sitting: the gate printed `concurrency 1: DEGRADED … under the declared 8.0 GB memory floor` while
   `memory_guard` read 20.5 GB free — the flapping instrument BUG-1251 describes.
3. **BUG-1258's adoption across the other five rails** — one rail per sitting, using the shape this sitting landed
   (`assumes_absent` / `evidenced_by` / `re_test{instrument,command,cadence}` / `verdict` + `verdict_detail` /
   `may_not_claim`, with a consumer that refuses the four ways it can lie). Start with R5's own premise, because it is
   the rail the width sits inside.
4. **BUG-1246's measurement leg** (cheap, unblocks an audit): does a `--no-session --no-profile` door child write a
   `usage_ledger` row? Measure before building.
5. **Fan-out over independent verification — only against a measured baseline.** The 12.7×/4.1× ratio is CLAIMED and is
   not a budget (D-3273). The first honest unit is one rail family, one bug-bash, same token budget, with the width
   held at 1 so the measurement is about the fan-out and not about a queue.
6. **D-3314 trigger watch** (do not re-argue): revisit oMLX only when a release note touches MXFP4/oQ4e decode, 4-bit
   single-shot first-request latency, or the M1 prefill route; when 0.7.4 ships a fix for a defect actually hit; or when
   a second Mac is planned. **This sitting adds a datum for that trigger**: decode does not overlap at width 2, which is
   an engine fact a future release could change — and `just r5-width-reading` is now the one command that re-tests it.
7. **BUG-1199's two remedies** are now better evidenced than when it was filed (a stability suite attached to the
   reviewer gate, or a pooled run as the unit of a verdict). Neither is a rail's act: it decides which models may hold
   the seat, and it is a decision.

---

## §6 WHAT THIS HANDOFF MAY NOT CLAIM

It does not claim the width is wrong — it claims the width's PERFORMANCE case is absent at equal warmth on this host and
that the quality cost is real, and it hands the decision to the owner. It does not claim the five other rails are
documented. It does not claim verdict instability is caused by the width: the reading cannot attribute it, and says so
in the receipt. It does not claim a fan-out factor, and it does not claim the ladder's verdict is independent of the
shell's PATH (§3.4, unfixed).
