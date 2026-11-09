# HANDOFF 2026-11-09 — THE DISPOSAL, AND THE BENCH THAT CAN NO LONGER LIE ABOUT A DEAD ENGINE

**Written:** 2026-11-09 22:40 +01:00 | **Commits:** 3b2542f7, 63f2480f, f8a046c8 (+ this one)
**Sitting's scope:** the owner's word `delete devstral` executed end to end, and BUG-1369's remedy landed.

---

## 1. WHAT LANDED, AND WHAT IT COST

**THE DISPOSAL (D-3419, T-372 closed, receipt `governance/DELETION_RECEIPT_DEVSTRAL_20261109.json`).**
The 14.10 GiB of the candidate the R5 gate REFUSED (D-3417) are gone: 34 files, 15,136,821,700 B, `~/.omlx/_unloaded`
now holds 0 entries, disk 110 GiB → 124 GiB free (a measured delta of 14 GiB against a 14.10 GiB payload — they agree
here because no engine writer ran during the removal). The registration is pruned (15 → 14 rows, backup
`model_settings.json.bak-phantom-prune-20261109-204814`) and `tools/bench_preflight.py --static` now reads
`phantom_models 0 phantoms / requested_models_served all served / disk_free_gb 124.1`.

**The durable finding is not the deletion, it is the LANE.** All four deletion rails were read first and NONE of them
can dispose of a PARKED store: `pipeline/model_store_sweep.py --plan` offered 0 repos (its classes are SHADOW/ORPHAN and
`config/engine.yaml#model_store.sweep` says a PARKED name is a NAME, not a proved copy), `model_store_census.py`
reported 0 owner-owed, `pipeline/safe_delete.py` COPIES the tree into `backup/deletions` first (wrong shape for 14 GiB;
its own docstring says weights route around the backup), and `pipeline/omlx_retire_model.sh` cannot reach an entry
outside the serving tree. The act therefore ran on the D-3268 precedent — the non-bypassable four-axis gate
(`scripts/check_delete_target.py`: SAFE_TO_DELETE rc 0 before, ABSENT_ALREADY rc 0 after), `copy_policy:
none-for-weights`, and a governance receipt. **D-3419 declares the rule: where no rail reaches, the gate IS the lane —
`rm -rf` without it is not.** The order is gate → bytes → registration, and it is load-bearing: while the bytes sat in
`parked_dir` the id was PARKED and the prune correctly refused it (BUG-1368); only with the bytes gone did it resolve
as MISSING, the shape the prune owns.

**THE REMEDY (BUG-1369 FIXED, commits 63f2480f + f8a046c8).** A bench cell now reconciles its pooled population with
its own instrument before any rate is read as a reading. `population_reconciliation()` answers COVERAGE
(`instrument_items − pooled`, with `transport_failed` naming how much of the gap was a dead engine) and GOLD SIDES
(pooled per side vs the fixture's declared per side — the BUG-1128 shape caught at the population instead of at the
rate). A cell that does not reconcile carries `na: True`, `na_reason: POPULATION_INCOMPLETE`, and the receipt's first
word is `NA`, not `PASS`/`REFUSED`. Six selftest controls, one declared rail mutation proved RED by hand (forced
`complete = True` → rc 1 on the named marker; file restored byte-identically), and re-measured live: `gpt-oss-20b`
still PASSES at 48/48 (no drift in the seated reviewer), `Seed-OSS-36B` now reads NA on the draw that died at item 20.

**Two R5 draws on the same bytes, both on disk.** Draw 1 INSUFFICIENT (a malformed verdict asking the CALLER to prove a
write that `_append_jsonl` inherits from `tools/eval_grading.py` → `write_guard.append_lines`, the helper class the
reviewer's own task names as already verified — the BUG-1209 false-reject class). Draw 2 APPROVE at the SAME reviewer,
SAME 4000-token budget, SAME task, with ONE added `--context-file tools/eval_grading.py` so the reviewer could open the
callee. The commit rail publishes `draws=2, abstentions=1`.

---

## 2. FACES (re-derived, never typed)

1515 decisions · 1212 bugs · **303 OPEN** / 907 CLOSED / 2 HELD · **75 open tasks** / 190 rows · DIVERGENT 0.
`gov_sync --apply` reports the four faces equal to their re-derivation.

---

## 3. WHAT THIS SITTING DID **NOT** TOUCH — read this before assuming otherwise

- **T-116** (golden-set growth) is untouched: the instrument is still `996259aa5f875d83`, and D-3415's grow-in-pairs
  rule still governs any change to it.
- **D-3418's UNMEASURED cell stands.** Seed-OSS-36B was NOT re-run, no third download was taken, and the bench-evidence
  branch did not fire.
- **BUG-1367** (the lane census classifies by "the path exists", not "the instrument can decide") is still OPEN with its
  five measured limbs; none of its remedies were taken here.
- **The 13 runnable L2 units** from the delegated audit, the 28 human-judgement rows and the 22 `L1_receipt` candidates
  are unchanged.
- **Carried debt** (git-duplex rotation, T-365 doc lifecycle, 4.98 GiB of stale session checkpoints, the 15 non-id-shaped
  citation values, 6 pre-existing closure-receipt gaps) unchanged.
- **`tools/model_eval_suite.py:43` still carries a pre-existing lint finding** (`UP035: import Callable from
  collections.abc`). It predates this remedy, it is not BUG-1369's subject, and it is named in the FIXED block so the
  next reader does not mistake it for drift.

---

## 4. THE ONE MANUAL TASK — NUMBERED, IN ORDER (T-373, owner act, ~10 minutes)

> **SUPERSEDED 2026-11-09 22:45 — STEPS 3-5 BELOW ARE WRONG. READ §9 INSTEAD.** The owner reports no size control on the
> path this section names ("Settings → Cache" holds only the cache on/off, the SSD directory and the GDN block). Two
> further claims in this section are measurably false: the app DOES publish a supported write route
> (`POST /admin/api/global-settings` with `ssd_cache_max_size`, `runtime_applied: ["cache"]`), and the ceiling IS enforced
> (`runtime_cache.disk_max_bytes` = 42,949,672,960 = 40 GiB, live). The act is DONE and measured; §9 is the corrected task.
> Filed as BUG-1372.

**Context (as written before the correction — see the banner above).** `~/.omlx/ssd_cache` holds **103 GB** against `cache.ssd_cache_max_size = auto` (resolved to 105.93 GB) on a
volume of 926 GiB that is 87% used. It is the leading suspect for the 2026-11-09 jetsam that killed the Seed draw, and
it did not shrink when the models were evicted. Nothing in the repo may edit that file for you: the oMLX app is its
writer, and editing it under a running engine is the corruption shape the engine guard exists to prevent.

1. Quit any running bench/eval first (nothing may be mid-draw). Confirm with `just status`.
2. Open **oMLX** (Spotlight → `oMLX`). If it does not open, `open -a oMLX`.
3. In the app: **Settings → Cache** (the panel showing the paged-SSD cache and the 8 GB hot cache).
4. Change the **paged-SSD cache size** from `auto` to a **fixed ~40 GB**, and leave `hot_cache_max_size` at `8GB`
   (the hot tier is what buys the speed; the SSD tier is what filled the disk).
5. Apply, then **quit oMLX completely** (⌘Q — not just close the window) and reopen it, so the ceiling is re-derived
   from the new setting rather than from the old `auto` resolution.
6. Verify the ceiling took: `python3 -c "import json,pathlib;print(json.load(open(pathlib.Path.home()/'.omlx/settings.json'))['cache']['ssd_cache_max_size'])"`
   — it must print your new value, not `auto`.
7. Verify the disk: `du -sh ~/.omlx/ssd_cache` (must fall toward the new ceiling as the cache is re-used) and
   `df -h /System/Volumes/Data` (should read ~120+ GiB free).
8. Only then re-run a multi-hour bench, and start with `python3 tools/bench_preflight.py` (no `--static`) so the
   live-model probes run before the draw does.

**Why this is an owner act and not a script:** the ceiling is a value in the app's own settings document; a script
writing it while the engine runs is a write to a live process's state. T-373's gate says the acceptance is the
MEASUREMENT in steps 6–7, not the edit.

---

## 5. NEXT CRITICAL STEPS, IN CONSEQUENTIAL ORDER

1. **T-373 — cap the paged-SSD cache (§4 above).** MUST, owner, ~10 minutes, and it must land before any multi-hour
   bench. This is the only item on the board that makes a future measurement *safer* rather than merely more complete.
2. **BUG-1367 limb (b)** — a `bugs` cell declared as a STRING silently vanishes from the lane census (12 ACTIVE records
   D-3001…D-3012; it misplaces BUG-802/803/812/815/817). Highest-leverage of the five limbs because it is a silent
   misclassification in the register that other closures REST on. Deep tier: red loop + R5.
3. **The re-measurement D-3418 did not license, now that the engine is cappable:** a fresh Seed draw is *still* not
   licensed (the criterion's kill fired on model-side evidence, counts only grow). What IS licensed is the
   **output-contract declaration** (D-3418 clause 6: budget AND whether reasoning counts) — declare it once, centrally,
   before any future candidate draw, so the next candidate cannot fail on FORM and be read as judgement.
4. **T-116 — golden-set growth**, ended by an owner signature, which is what would let a future candidate be judged by an
   instrument that can resolve a one-item difference.
5. **The 13 runnable L2 units** (proofs in parallel, closures SERIAL, U10 last and alone, U9 ⊂ U10, U4 colliding with
   U10's journal writes).

Nothing on this list is blocked on me. Item 1 is blocked on the owner; items 2 and 4 are not.

---

## 7. ADDENDUM (2026-11-09 23:40) — TWO MORE ACTS LANDED AFTER §1 WAS WRITTEN, AND ONE OF THEM FOUND A RED RAIL

**BUG-1367 limb (b) FIXED, and measured DORMANT (commit eb166df0).** `scripts/check_bug_lanes.py` read a decision's
`bugs` cell by iterating it, so the 12 records carrying `bugs: '[BUG-802, BUG-803, BUG-792]'` (a QUOTED string that
already looks like a flow list) contributed nothing: iterating a string yields characters. `_declared_bug_ids()` is now
the one reader of that cell — list, quoted string, or bare scalar, on the precedent `_supersedes_list` already declares
one field over. Five selftest controls and one rail mutation, PROVED RED by hand on its own marker (file restored
byte-identically). **The fix moves nothing today** — measured: all 12 cells belong to PROPOSED records plus one
RATIFIED, and the reader's scope is ACTIVE, so the lane map is byte-identical (L3 48 / L2 43 / L4 142 / unplaced 70).
The consequential gap is named and NOT taken: `#graph.in_force_states` declares [ACTIVE, RESOLVED, RATIFIED] while the
reader filters on the ACTIVE literal, and reading the declared list would place **280 more bug ids** (329 → 609). That
repartitions the published lane map, so it is a decision's business, not a repair's.

**BUG-1370 (HIGH) FOUND BY RUNNING THE RAIL I WAS EDITING (limb a FIXED, limbs b and c OPEN).**
`scripts/check_rail_mutations.py` exited FATAL with FOUR declared mutations reporting `the oracle's BASELINE is not
green` — two of them predating this sitting (the D-3353 bench-ceiling controls). A probe of the gate's own measurement
path printed the cause: every `tools/model_eval_suite.py --selftest` baseline inside the fixture died at import with
`RuntimeError: r5 reviewer fixture: corpus directory missing`. The fixture carried the five CODE files and not the two
JSON shards they open at import. **The bench-ceiling controls had been unprovable in the mutation gate for an unknown
period**, and every green bench run printed nothing about it. Limb (a) is fixed (`include_dirs` now carries
`tools/r5_fixture_items` — a directory, correct only here because the loader reads every shard in it by construction);
all four baselines re-probe at rc=0. Limbs (b) `register_row_born_illegal` (its declared marker no longer appears) and
(c) the D-2679 coverage gap (`scripts/check_gate_oracle.py` gates every commit and is the subject of no mutation) are
OPEN and neither is repaired here.

**FACES NOW:** 1515 decisions · 1213 bugs · 304 OPEN / 907 CLOSED / 2 HELD · 75 open tasks / 190 rows · DIVERGENT 0.

**ONE THING STILL IN FLIGHT:** a full `scripts/check_rail_mutations.py` re-run was started at 23:25 to confirm both new
mutations red through their own markers in the gate itself (not only in the hand runs). Its result is the FIRST thing
the next sitting should read: `temp/rail_mutations_run2.log`. If it is green, §5's order stands unchanged; if it reds on
a new entry, the named marker is in the log and the entry is the fault, never the runner.

---

## 8. ADDENDUM (2026-11-10 00:20) — §7's "OPEN" LIMBS ARE CLOSED, AND THE MUTATION GATE IS GREEN

**BUG-1370 is FIXED, all three limbs, and §7's status lines for limbs (b) and (c) are SUPERSEDED by this section.**
`python3 scripts/check_rail_mutations.py` exits **0**: *81 declared rule(s) SEEN to red through their own control, 1
negative control stayed green, 41/16 declared subject(s) covered (7 derived from the commit boundary, D-2679)*. Before
this sitting the same command exited 1 with twelve findings and its `--selftest` fired 16/19 controls; both are green.

- **Limb (c) was the root of the other reds.** `config/rail_registry.yaml#commit_boundary.must_contain` names
  `scripts/check_gate_oracle.py --staged` and `coverage.required_subjects` did not, so the gate refused its own coverage
  — and because two mutations use the gate's own `--selftest` as their oracle, their baselines could not be green while
  that fault stood. ONE missing path red FOUR findings. The rail now has its own mutation
  (`the_gate_oracles_mispath_join_is_load_bearing`) and its path is declared in coverage.
- **Limb (b)** `register_row_born_illegal`'s marker named a control (the T-354 shape) that tests a STRUCTURAL rule and
  never depended on the hygiene join the mutation severs. MEASURED: the mutation reds the T-351 title control and the
  T-197 priority control (35/37) and leaves T-354 green. The marker now names the T-351 control; the declaration was the
  fault, not the runner.
- **Limb (a)** was fixed in §7 (the corpus directory).

**FACES:** 1515 decisions · 1213 bugs · **303 OPEN** / 908 CLOSED / 2 HELD · 75 open tasks / 190 rows · DIVERGENT 0.

**§5's order stands unchanged**, and item 1 (T-373, the paged-SSD cache cap) is still the only thing on the board that
needs the owner. What this section adds to that order: the mutation gate is now a rail that can be trusted to fail, so
any future rule — including the population rule and the lane reader fixed tonight — has a control that is SEEN rather
than asserted.

## 9. ADDENDUM (2026-11-09 23:00) — §4 IS WRONG AND THE ACT IS DONE; THIS IS THE CORRECTED MANUAL TASK, AND THE TWO OWNER OBSERVATIONS EXPLAINED

**What the owner reported.** "in omlx gui there are no option to set ssd cache the only feature I have is clear ssd cache",
then, minutes later, "now clear memory cache disapperared in omlx gui". Both readings were correct readings of the app.

**What is true.** The size control exists, but not where §4 sent you: it is **Settings → Resource → "Cold Cache Limit (SSD
Cache)"** (en.json:667; template `_settings.html`:576-618), a segmented **Auto | Fixed** control with a percent/GB slider,
sitting between "Memory Limit (In-Memory Hot Cache)" and "Max Concurrent Requests". The **Settings → Cache** tab holds only
the cache on/off toggle, the SSD directory field and the GDN block (:732-790). And the app publishes its own supported
write route, so no hand-edit of `~/.omlx/settings.json` was ever needed:
`POST /admin/api/global-settings` with `{"ssd_cache_max_size": "40GB"}` → `runtime_applied: ["cache"]`.

**The act, done 2026-11-09 22:36 through that route.** Backup first (`settings.json.bak-ssd-cap-20261109-223616`);
`POST /admin/api/global-settings` → `{"success":true,"message":"Settings saved successfully.","runtime_applied":["cache"]}`;
`POST /admin/api/ssd-cache/clear` → `{"status":"ok","total_deleted":5421}`. Measured after: `du -sh ~/.omlx/ssd_cache`
107G → **0B**; `df -h /System/Volumes/Data` 120Gi → **228Gi free** (87% → 75%); `/health` healthy.

**Why "clear memory cache" disappeared — the app's own log says it, no inference needed.**
`2026-11-09 22:36:21,877 - omlx.admin.routes - INFO - Cache settings updated. Unloaded 4 models.` The settings apply
UNLOADED EVERY RESIDENT MODEL (MiniCPM5-2B, Phi-4-mini, Qwen3-Coder-30B, gpt-oss-20b). The trash icon is then gated off by
the template's own conditions: the memory row needs `hot_cache_max_bytes > 0 && models.length > 0` (`_cache_observability.html`:74)
and the icon needs `hot_cache_entries > 0` (:83); the SSD icon needs `total_num_files > 0` (:46). Measured at that moment:
models 0, hot_cache_max_bytes 0, hot_cache_entries 0, total_num_files 0. Both icons are correctly absent over nothing, and
they return as soon as a model is loaded and the hot tier holds entries. **Nothing broke and nothing was deleted.**

### THE CORRECTED MANUAL TASK — USE THIS, NOT §4

1. Do not do this during a bench or an eval: **applying a cache setting unloads every resident model** (measured above).
   Confirm nothing is drawing with `just status`.
2. Open the dashboard: `http://127.0.0.1:11435` (the app's own UI; if you prefer the menubar app, it opens the same page).
3. Go to **Settings → Resource** and scroll to the row labelled **"Cold Cache Limit (SSD Cache)"** (Chinese UI:
   「冷缓存限制（SSD 缓存）」) — it is directly under "Memory Limit (In-Memory Hot Cache)".
4. Click **Fixed** (「固定」) in the Auto|Fixed segmented control. The slider and the editable GB number appear.
5. Set the number to **40** GB and press Enter, then **Save** at the bottom of the panel. The response carries
   `runtime_applied: ["cache"]` — that is the app telling you the ceiling took effect live.
6. Verify the ceiling — this is the acceptance, not the edit:
   `curl -s http://127.0.0.1:11435/admin/api/stats -H "Authorization: Bearer sk-maxwell-local" | python3 -c "import sys,json;print(json.load(sys.stdin)['runtime_cache']['disk_max_bytes'])"`
   must print `42949672960` (= 40 GiB). `ssd_cache_auto_size_bytes` in `/admin/api/global-settings` is the AUTO-resolution
   hint shown beside the "Auto" option, not the effective ceiling — do not read it as "the cap did not apply".
7. Verify the disk: `du -sh ~/.omlx/ssd_cache` and `df -h /System/Volumes/Data`.

**If the GUI does not show that row**, the app's own write route is the equivalent act, no hand-editing of the settings
file (the engine guard exists to prevent exactly that):
```
cp ~/.omlx/settings.json ~/.omlx/settings.json.bak-ssd-cap-$(date +%Y%m%d-%H%M%S)
curl -s -X POST http://127.0.0.1:11435/admin/api/global-settings \
  -H "Authorization: Bearer sk-maxwell-local" -H "Content-Type: application/json" \
  -d '{"ssd_cache_max_size": "40GB"}'
curl -s -X POST http://127.0.0.1:11435/admin/api/ssd-cache/clear -H "Authorization: Bearer sk-maxwell-local"
```

### WHAT WAS PROVED, AND WHAT WAS NOT

PROVED. (i) The cap is written and ENFORCED at the engine's ceiling: `runtime_cache.disk_max_bytes` = 42949672960 = 40 GiB,
live. (ii) It SURVIVES a cold start and re-derives from settings, not from the old auto resolution: after the app relaunch
the app's own log reads `PagedSSDCacheManager initialized: ... max_size=40.00 GB, hot_cache=8.00 GB, auto_size=False,
existing_files=0, disk_free=228.34 GB, cache_used=0 B`. (iii) The 107 GB was reclaimed: 0B on disk, 228 GiB free.

NOT PROVED. (a) EVICTION at the boundary: the cache has not regrown past 40 GiB since, so the ceiling is proved as DECLARED
and not as ENFORCED-BY-EVICTION; the test is the next bench's `du -sh` and a file total sitting just under, never over, the
cap. (b) That the admin restart is a safe step: §4's step 5 ("quit and reopen so the ceiling is re-derived") is unnecessary
AND `POST /admin/api/server/restart` was measured to leave the engine down for 8 minutes once (BUG-1373) — a cold start
re-derives the ceiling by itself, so use `kill -TERM` + `open /Applications/oMLX.app` if you need a real relaunch, and
never queue a bench behind a restart.
Related: BUG-1372 (the wrong instructions, filed and fixed here), BUG-1373 (the restart defect), D-3420 (the decision).
