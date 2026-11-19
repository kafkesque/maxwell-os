# HEADER-vs-BODY AUDIT — 368 open bugs read against their own last section (2026-11-19)

**WHY THIS EXISTS.** Twice in one week a bug was found with its fix PAID and its header still saying OPEN (BUG-1605,
BUG-1606), and a delegate's triage of 29 post-partition rows found **6 of 29** in the same condition — 21 %. A register
that is a fifth wrong about its own state taxes every planning act: rows are prioritised, waves are declared and owner
time is spent against work that is already done. This audit asks one question of every open row: **does the body's own
last word discharge the subject?**

**WHO READ IT, AND WHAT THAT IS WORTH.** An independent read-only delegate, 2026-11-19: every `##`/`###` BUG heading
parsed into sections (last section wins), a closure-term grep over the last section of each of the 368 open ids (207
hits), a second pass where the last section was a silent addendum (3 hits), a third for synonyms ("GONE", "no longer
reproduces", "works now"), then 19 candidates read IN FULL. A delegate's reading is EVIDENCE, not a verdict (D-3504
clause 4) — every closure below was re-run by the conductor against the rail or source the bug itself names.

---

## CLOSED by this audit (conductor's own run)

| bug | the body's word | the conductor's measurement |
|---|---|---|
| **BUG-821** | "AFTER THE FIX: 1144 decisions … and both gates pass" | `recompute_decision_summary.py --check` → 1681 decisions, stamp `d4d7f0e81307c4f8`, summary describes those exact bytes, rc 0 |
| **BUG-1217** | "Closing as a misdiagnosis" | `route_seat.py --check` rc 0; the rung is reachable through the environment key |
| **BUG-395** | "wired into just health as the 10th control; health exit 0" | `check_depth_load_bearing.py` rc 0 (state-aware, OFF branch correct); `justfile:180` invokes it |
| **BUG-1110** | "Landed for all three consumers 2026-10-29" | all three consumers carry the guard: `emission_gate.py:250`, `harmony_red_loop.py:398`, `dependent_chain_fixture.py:250` |

## OWED — 12 rows the delegate reads as discharged, each with the exact command

None of these is closed on the delegate's word. Each needs one conductor run; the command is the one the bug names.

| bug | severity | the body's word | the command to run |
|---|---|---|---|
| BUG-265 | HIGH | "the defect itself stands and is fixed: `call()` read `content` only and never `tool_calls`" | `python3 tools/bench_preflight.py --selftest` |
| BUG-815 | HIGH | "FIX (measured working) … the engine's counter moved 52 → 54" | `python3 -m pipeline.harness_env --selftest` |
| BUG-258 | HIGH | "Fix: `if r.get("err"): errs[model] += 1; continue`" | `python3 tools/model_eval_report.py` on a fixture with a transport error |
| BUG-406 | HIGH | "Fix (applied): `protected_paths` in `config/archive_index.yaml` names every declared temp/ path" | `python3 scripts/check_archive_paths.py` (or the gate the block names) |
| BUG-478 | HIGH | "the workbook write is now CREATE-ONLY and DECLARED … an existing workbook is SKIPPED" | `python3 scripts/cross_examine_anchor_axes.py` (P4 control) |
| BUG-702 | MED | "this row is STALE … `--practicality` + the facet DO exist today" | `python3 -m pipeline.retrieve --practicality` |
| BUG-1057 | MED | "FIXED THIS TURN … the dead key was removed atomically … `/v1/models` = 16 ids" | `python3 scripts/check_delete_target.py <the key path named in the block>` |
| BUG-259 | MED | "Fix: `PRUNED_MODELS` list in the report; pruned models excluded from the decision table" | `python3 tools/model_eval_report.py` (pruned fixture) |
| BUG-253 | MED | "Fix: raised the voting suite budget to `max_tokens=512`" | re-run the small-budget arm at 512 |
| BUG-317 | MED | "the same arm runs at 0.40 s per 16 hypotheses … Device is now declared in config" | `python3 scripts/device_declared.py` (or the block's gate) |
| BUG-349 | LOW | "Fix (applied here). The C15 block now names its generator and its generation stamp." | `python3 scripts/check_c15_blocks.py` |
| BUG-1485 | LOW | "Fix (applied) … re-scoped to measure only what S2 can truthfully be scored on" | `python3 governance/evidence/t406_microrun_20261115.py` |

## PREMISE REFUTED — 7 rows where the bug's own measurement contradicts its title

These are not closures; they are re-scopings that need a decision about what the row now means.

BUG-341 (HIGH — "It is not absent"), BUG-1333 (HIGH→MED — "THAT HEADLINE IS WRONG AND THIS BLOCK RETIRES IT"),
BUG-1493 (HIGH — "That is false for 1,622 of the 1,626"), BUG-420 (MED — "wrong in two ways … a real corpus bridge
exists for 22/150"), BUG-1113 (MED — "That cause is wrong and is refuted on the fixture's OWN item"), BUG-343
(LOW-MED — "the premise no longer holds"), BUG-1001 (LOW — "the earlier '1 in 3 runs' label was WRONG").

## TORN — 3 rows, and what is missing from each

- **BUG-264** (CRITICAL): the guards and the purge tool EXIST; nothing states the 20 poisoned rows were actually
  purged. Closure needs one run of `check_stale_toolcall_rows.py` plus the archive receipt.
- **BUG-890** (MED): a superseding block was appended to an `append_only` file while the stale sentence still stands
  at the top — whether that counts as closure is a policy question, not a measurement.
- **BUG-805** (MED): `decode_context_size` was declared required in a config cell; whether the producer ENFORCES it
  is unmeasured, and BUG-1462 still calls the schema obligation open.

---

## What this audit says about the register, not about the bugs

Of 368 open rows, **210 carry closure language in their last section** and 16 survive a strict read. That is not
sloppiness by any one author: the register derives state from a STATUS EVENT in a heading, and the newest, truest
statement about a bug is almost always a sentence in its body. The fix is not a policy — it is the same instrument
class as BUG-1605: **a reading that changes nothing is a comment.** One delegable read plus one conductor command per
row is the cheapest throughput available in this tree, and it costs no model time and touches no corpus artifact.
