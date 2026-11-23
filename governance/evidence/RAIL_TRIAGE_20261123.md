# RAIL TRIAGE 2026-11-23 — 24 red rails, 7 cleared, the FATAL one among them

**Why this act.** `just health-full` at 19:29 exited 1: *"worst rc=1 over 279 line(s) run (tier all) in 1752.3s"*.
A tree that cannot run its own ladder green cannot land, so every other question (the empty reviewer seat, the next
download, the corpus pass) waits behind these 24 lines. This is the highest-leverage act available at zero model cost.

**Method.** Each red rail was re-run alone, its exit code and first fault captured (`temp/rail_triage/*.log`), then
classified. A red rail is one of five things, and they need five different acts:

| class | meaning | act |
|---|---|---|
| A **reader left behind** | a supersession moved a fact and one reader still asks the old place | fix the reader (cheap) |
| B **instrument lies** | the printed verdict and the exit code disagree, or the census reads examples as events | fix the instrument (cheap, compounding) |
| C **real defect** | code genuinely wrong | fix the code (bounded) |
| D **bookkeeping debt** | a shrink-only ceiling exceeded by declarations/dispositions | declare or disposition (mechanical, protected files) |
| E **owner decision** | cost ceiling, engine, seating, deletion | one word, cannot be automated |

---

## 1. WHAT WAS CLEARED TODAY (7 rails, 5 bugs, 0 model calls)

| rail | was | now | bug |
|---|---|---|---|
| `check_menu_reclass_gate --selftest` | rc 1 FAIL-CLOSED | **rc 0**, 13/13 controls | BUG-1715 |
| `check_menu_reclass_gate` | rc 1 FAIL-CLOSED | **rc 2** (OWNER-OWED, loud, not fatal) | BUG-1715 |
| `check_config_defaults --check` | rc 1, debt grew 300→307 | **rc 0**, 299 keys, receipt == measurement | BUG-1718 |
| `check_register_divergence` | rc 1 (its own example) | **rc 0**, 18/18 controls | BUG-1720 |
| `check_tests --check` (FATAL) | rc 1, **3 new failures** | **rc 0 — 890 collected, 889 passed, 1 skipped, 0 failed** | BUG-1718/1719 + 1 stale-source race |
| `tests/test_retrieval_serving_spec.py` | 1 failed (both directions) | **15/15** | BUG-1719 |
| `tests/test_stage4_preflight_smoke_stress.py` | 1 failed | **30/30** | test was asserting the pre-BUG-1648 contract |

Plus one defect found by a census written in this act and fixed: **BUG-1716** — `scripts/restamp_canonical_menu_v9.py`
read the retired `taxonomy_version` literal and `str(None)` is the truthy string `"None"`, so it would have stamped
`"None"` onto every row in its cohort, silently.

**Re-verify the whole set in one line each:**
```bash
python3 scripts/check_menu_reclass_gate.py --selftest && python3 scripts/check_menu_reclass_gate.py; test $? -eq 2
python3 scripts/check_config_defaults.py --check
python3 scripts/check_register_divergence.py
python3 scripts/check_tests.py --check
python3 tests/test_menu_reclass_reader.py
```

**The structural fix inside that set.** BUG-1718's cause is one habit: a config key is DECLARED and then read with
`.get(key, literal)`. Every such read moves the effective value out of config and grows a shrink-only ceiling that the
next act reddens a FATAL test with. The seven keys now read through `pipeline_paths.required()` / `required_mapping()`
— the helper written for exactly this — each naming its home. **Rule to carry forward:** a new config key gets its
`required()` read in the same act that declares it; otherwise the debt is paid by the next person, with interest.

---

## 2. WHAT IS STILL RED (19), AND WHO OWNS EACH

| rail | class | next act | cost |
|---|---|---|---|
| `check_import_contract` — `pipeline/build_works.py` → `scripts.detect_same_work_content` | **C + decision** | BUG-1717: move the 3 helpers to `scripts/lib/` (the declared exception `pipeline → scripts.lib`) or to `pipeline/`; D-2737 names the script as the home, so the move is a decision | 45 m |
| `bug_status --retake-gate` — 10 new bugs, 0 re-take lines (1694,1703,1704,1705,1707,1708,1709,1710,1711,1712) | D | one runnable line per bug, appended as a new event (mine: 1715-1721 already comply) | 30 m |
| `resolve_route --check` — 17 tasks + 85 bugs unrouted (ceilings 14/57) + stale BUG-223 declaration | D | declare the route or the disposition, per item | 45 m |
| `check_serving_gate` — 271 rows hold an `isor` score/rating the ONE derivation no longer produces (baseline 0/3) | **C (data)** | re-derive or declare the retired score class; this is a *model* change (authorship/domain/count), not a data-entry slip | 1-2 h |
| `scripts/restamp_content_type_adjudications.py --check` — prints "CLEAN", exits 1 | B | BUG-1721: print the refusal buckets, or make verdict and exit code one derivation | 20 m |
| `check_source_projections` | C | stored names vs re-derived source_ids (BUG-1435 class), 6+ works | 1-2 h |
| `check_store_columns --check` / `reconcile.py --check` | C/D | 2 = owner-owed debt by declaration; needs reading before any edit | 2 h |
| `write_guard --check-temp-names` — `scripts/wedge_call_deadline.py:374` derives a temp name from its destination | **C** | one line: `temp_beside(destination)` (C6 crash-safety) | **10 m** |
| `audit_flag_consumers` — `config/boundary_discriminators.yaml::enabled` path MISSING + 3 unregistered flags | D | register or drop the flag; the artifact the key points at does not exist | 15 m |
| `check_file_modes` — 7 files 0o600 where declared 0o644 | D | decide whether narrower is intended (BUG-1540 signature) then chmod or declare | 10 m |
| `check_silent_repair` — 7 undeclared `ignore/replace` sites | C/D | 7 declarations with reasons (`build_works`, `conversion_coverage`, `non_fb_tier_declaration`, `apply_identity_repair`, `check_declared_call_points` ×2, `wedge_call_deadline`) | 30 m |
| `check_undeclared_encoding` — 3 files / 5 sites / 3 writes over ceiling 0 | C | add `encoding="utf-8"` (C26) | 20 m |
| `pipeline/integrity_check --quick` — 9/10, one unnamed failure | C | name it from the log, then fix | ? |
| `build_anchor_store_bridge --check`, `check_menu_reclass_gate` rc 2, `agent_context_probe` rc 2, `check_dependency_drift` | D/E | declared owner-owed or drift baselines that need a `--record` after an install | 30 m |
| `delegation_economy --check` — **cloud cost 68.35 USD > ceiling 50.00** | **E** | owner: raise the ceiling with a reason, or route to T0/T1 | one word |
| `check_rail_families`, `check_rail_registry` | D | a rail without a family / a registry mismatch (both are 0.1-0.2 s scans over rail metadata) | 20 m |

**Net effect of today:** the *commit path* is open. The remaining reds are bookkeeping, one owner ceiling, and
research-shaped data defects — none of them blocks landing a change.

---

## 3. HIDDEN CONFLICTS IN THE PROPOSED PATH (future tax, audited before committing)

1. **The next reviewer is a 3-deep act, not a download.** Seating `tiers.deep.reviewer` needs (a) a cross-family
   *accuracy* gate on the 80-item ruler, (b) three *speed* receipts under 0.8.1 (`hardware_calibrate.py --record`),
   and (c) a protected-config edit + `model_roles.yaml` regeneration. Presenting a download as "the fix" would be the
   fifth act in a row that ends with an empty seat. **The seat is published debt, not a blocker** — `r5_review_gate.py`
   reads no seat (verified twice), so verdicts flow today.
2. **The `default_model` trap (BUG-1366, measured twice).** Adding a model directory to the serving tree re-derives
   `/health`'s `default_model` to it, so any caller that omits `model` silently gets the new artifact — that is how
   Devstral became the default in November. Any fetch must end with a `/health` read and, if the id sorts first,
   a park/unload decision recorded in the same act.
3. **`pipeline → scripts` (BUG-1717) is the same disease as a config literal**: a convenience import in a new file that
   a shrink-only contract forbids. It is cheap now and expensive later (the contract's exceptions are a human-edited
   list), which is why it is BUG-1717 and not a comment.
4. **The instrument keeps being re-cut mid-experiment.** In one week the reviewer ruler went 24 → 48 → 80 items
   (D-3415), each growth re-identifying the instrument and orphaning every earlier reading. Any further growth during
   a candidate search guarantees that no candidate has comparable evidence. **Freeze the instrument for the duration of
   a search** (a declared window), or the search cannot conclude.
5. **`str(None)` is truthy** (BUG-1716). Every "fail-closed" guard of the shape `if not str(doc.get(key))` is
   unreachable — the guard must test the RAW value before stringifying. This is a one-line census candidate and it is
   the kind of check that should exist once, not per file.
6. **The re-take gate makes new bugs unfixable-adjacent**: any new finding mints a red rail until a re-take line exists.
   That is good discipline, and it means a finding is not "done" at the entry — it is done at the entry *plus one
   runnable line*. Codified in today's entries.

---

## 4. WHY THE PROJECT IS MOVING SLOWLY — measured, not editorial

1. **The tree measures everything, including its own instruments, and each measurement is a session.** 1,562 bug ids
   (411 open), 1,728 decisions, 120 open tasks (34 MUST), 279 ladder lines, ~1,750 s per full health scan, ~330-600 s
   per test-suite rail. The verification apparatus is now larger than the pipeline it verifies.
2. **The dominant defect class is "declared, not wired"** — a label where a mechanism was promised. In the last 20
   bugs, **8** are exactly that: BUG-299 (serving gate is a label), 1704 (seat report asserts eviction on a box where
   it is disabled), 1708 (harness declares an instrument it no longer runs), 1709 (remedy names an act that cannot
   fix), 1713 (rail read a key the journal never writes), 1715 (reader left behind), 1716 (writer would stamp "None"),
   1719 (inventory wrong in both directions). Each costs a sitting to discover and an hour to fix, and none of them is
   found by the rail that was supposed to guard it — they are found by a human reading a *printed sentence* against a
   *measured fact*.
3. **Evidence expires by design.** Six engine builds measured this week (0.7.3 → 0.8.3); every install invalidates
   every seat receipt (41/21/15 rows dropped). Re-seating is not work on the product; it is work on the ruler.
4. **The measurement plane is serial and single-draw.** 80 items × ~6-40 s per item = 8-60 minutes per model, and
   BUG-1710 showed 7-9 of 80 verdicts flip per draw at temperature 0.0 — so a "pass" and a "fail" can be the same
   model on the same bytes. We pay full price for a number with ±2 items of noise and then argue about one item.

**The fast-track, if you want it (all four are policy, i.e. your word, not a refactor):**
- **F1 Pin the ruler for a window.** No engine install and no instrument growth for 14 days; re-open only on a
  measured cell regression >5%. Kills the re-seat cascade outright.
- **F2 Convert the defect class into one rail.** A fail-open census (T-446) that asks, for every declared key, flag,
  row field and remedy string: *is there a reader, and does it read the thing it names?* One red line at declaration
  time instead of one bug per week afterwards. This is the highest structural leverage left in the tree.
- **F3 Give every sitting a production quota.** e.g. 1 measurement act : 2 pipeline acts. The pipeline's own next
  moves (T-410 lineage proof, T-380 corpus pass, T-417 lane-A waves) have been queued while the measurement plane was
  repaired; that ratio, not the repair itself, is what has stalled the mission.
- **F4 Judge seats pairwise, not absolutely** (market practice: LLM-judge pairwise preference with position swap,
  `pass^k` over k draws). Compare candidate vs incumbent on the SAME items with the order swapped; a decision is then
  a *sign test over discriminating items*, which is robust to the per-draw flips that make the absolute 40-item count
  unstable. Cheaper (only discriminating items need drawing) and it produces a decision with a stated confidence
  instead of a number one item from a cliff. This directly answers BUG-1710 and would let a candidate be seated — or
  refused — on evidence that survives a second draw.

---

## 5. NEXT CRITICAL STEPS, IN CONSEQUENTIAL ORDER

1. **`write_guard --check-temp-names`** (10 min, real C6 crash-safety defect, one line) — cheapest real fix on the board.
2. **The 10 re-take lines** (30 min, mechanical) — clears the rail that guards every future finding.
3. **BUG-1717 import inversion** (45 min, needs your word if the helpers move out of D-2737's declared home).
4. **Routing debt** (45 min) — 17 tasks / 85 bugs to route or disposition.
5. **`restamp_content_type_adjudications` verdict/exit** (20 min, BUG-1721) — the last "instrument lies" on the board.
6. **serving-gate `isor` drift** (1-2 h) — the only remaining red that is about the DATA rather than the machinery.
7. **Production**: T-410 (prove the S4→S5→S6 lineage on the current store) then T-380 (corpus pass under its own run id).
8. **Owner words owed**: `delegation_economy` ceiling (68.35 > 50.00), `download devstral` (or `hold`), and F1/F3 above.
