# Sanctioned mutation paths + T-396 forensic change plan (VERIFIED 2026-11-27)

Determines the ONLY sanctioned ways to move the three owner-greenlit governance updates,
then states the read-only T-396 forensic result and the exact change plan. **No `--apply`
was run this turn** — this is the preview/plan that precedes any write.

---

## 1. The sanctioned mutation paths (verified live this turn)

### 1a. Mint a DECISION → `scripts/recompute_decision_summary.py`
This is the `writer_of_record` for `config/decisions.yaml` (D-2693/BUG-583; its writer
name is DERIVED from its own path — a proof, not a promise). The route is:

```
python3 scripts/recompute_decision_summary.py --mint <record.yaml|record.json|-> [--narrative <file>] [--apply]
```

- The record is VALIDATED by `scripts/lib/decisions/route_mint.py` (the gate) and RENDERED,
  never hand-typed. Preview is the default; `--apply` writes.
- Mint gate clauses (route_mint.mint_validate):
  1. `id` is the NEXT FREE id (D-3641 next — namespace extends by one, never sampled).
  2. `bugs:` list is non-empty, every bug EXISTS in `governance/bug_status.json`, and the
     payload NAMES ≥1 of its own bugs (anti-clone, BUG-550).
  3. `files:` list non-empty and every path EXISTS in the tree (no `temp/` prefixes).
  4. Not a whole-payload clone of an existing record.
  5. LINEAGE — a bug may be owned by ≤1 in-force decision; a second owner must `supersedes:`
     or `does_not_supersede:` the incumbent.
  6. Every D-token the record CITES resolves (the rail's own reader, C12).
  7. Research refs it rests on resolve.
- Required keys: `id, state, category, title, decision` (+ `bugs`, `files`). Canonical states
  only (e.g. `ACTIVE`). Optional: `date, clauses, verification, supersedes, does_not_supersede`.

### 1b. Move a TASK → `scripts/task_register.py`
```
--add RECORD.yaml      birth gate (mint hygiene + decidability + citation join)
--amend T-n --set CELL=VALUE --because <reason> [--apply]   # narrow a FAULTED cell only
--reclass T-n --set CELL=VALUE --because <reason> [--apply]  # priority | mover only
--close T-n --evidence <text> [--apply]                      # open -> done + receipt
--expire T-n                                                # retire a satisfied instrument_missing
--set-state ...                                             # lifecycle only
```
Cell classes: IDENTITY (id/title/source — frozen), ATTRIBUTE (priority/mover), NARROW
(gate/title/no_command_reason). `state` moves only along the lifecycle (open→done; closed never reopens).

---

## 2. T-390 "narrow to limb (b)" — INEXPRESSIBLE, and why (the finding)

`--amend T-390` was REFUSED with the exact, correct message:

> `!! T-390: gate carries no fault (hygiene or decidability) - an amendment of a clean cell is
> a rewrite, not a repair; there is nothing to narrow`

Why it is correct: `amend_row` only REPAIRS a cell that already carries a fault code (hygiene
or decidability), and must leave a STRICT SUBSET of those codes. T-390's `gate` is CLEAN — it
names a valid instrument (`check_source_quality_consumption.py`) and describes the full AND of
two limbs. It has no fault code to narrow.

**The gap:** the task register has NO route to express "a multi-limb gate where one limb is
satisfied and the other is deferred". `--amend` repairs faults, `--close` claims the whole gate
passed (it has not — S6 still doesn't read source_quality), `--set-state` only moves the
lifecycle. So **"limb (a) done / limb (b) owner-deferred" cannot be recorded on the task row by
any sanctioned route.**

Two honest options (HUMAN GATE — owner chooses):
- **(A) Owner re-word** T-390's `gate`/`title` to scope it to limb (b) (S6 store column) only.
  This is the owner exception to the append-only policy (D-824); a clean-cell rewrite by the
  owner is an authorized act, not drift.
- **(B) Leave T-390 OPEN** (it legitimately is — limb (b) is owed) and mint a DECISION that
  records "S5 consumer landed in `pipeline/verify_record.py` (proven by
  `check_source_quality_consumption.py`: 'S5 reads it: YES'); S6 consumer owner-deferred
  2026-11-18 (D-3469 remedy 3)". The decision cites the bug that justified T-390's split.

Recommendation: **(B) mint the decision + leave the task open**, and offer the owner the exact
re-worded gate/title for (A) if they want the task row itself scoped.

---

## 3. Mint status of the three greenlit decisions

| Update | Verdict | Sanctioned path |
|---|---|---|
| R5 seat = Skywork-Critic-Llama-3.1-70B + Bespoke-MiniCheck-7B | **CLEAN + PREVIEW PASSED (live this turn); state is the open question** | cite `BUG-1728` + `BUG-1709` (both UNOWNED — no lineage conflict); files = `specs/r5_verifier_seat.spec.md`, `config/model_roles.yaml`, `governance/evidence/RESEARCH_DECISIONS_20261127.md`; id `D-3641`. A staged record at `/tmp/r5_seat_mint.json` ran `--mint` PREVIEW clean ("1 record(s) would be inserted", zero faults). **State nuance:** the seat still carries two open re-examine flags (Skywork Community License vs C2/C4; Bespoke-MiniCheck base family unpublished) → mint as `PROPOSED`/`PLANNED`, NOT `ACTIVE`, until those close; or defer the mint until the flags resolve. |
| T3code-reject / stay on goose | **NOT clean — needs a bug first** | no existing bug names the platform-choice question; mint gate REQUIRES a `bugs:` list the payload names. Either register a new bug (`governance/buglog.md` append → `scripts/bug_status.py` regen) then mint citing it, OR fold the finding into an existing sovereignty/platform decision (e.g. `BUG-400` Dropbox/C3-C22 sovereignty is adjacent, not exact). Flagged as a decision-in-progress. |
| Reference 5 specs from MTR | **doc append, not a mint** | `specs/README.md` rule: DRAFT SPEC PLANs are NOT inventory rows (inventory = live spec+contract pairs only). Add a SPEC PLAN section to MTR listing the 5 DRAFTs as pending; do NOT add them to the specs inventory. |

---

## 4. T-396 forensic (read-only) — result and exact change plan

### What the audit found (live, this turn)
- **Producer WIRED:** `pipeline/source_provenance.py` exists (the `provenance_fields` module);
  `stage0_convert.py:42` imports it, `:961` stamps `**provenance_fields(book_path)` on NEW
  conversions. `probe_text_layer`/`convert_pdf_text_layer` route by text layer.
- **Readers partially wired:** `source_quality.py` declares the `text_layer` axis
  (`load_census_text_layer` reads the provenance census); `pipeline_paths.py` +
  `config_audit.py` reference `source_container_path`/`text_layer`/`ocr_*`.
- **Gate instrument FAILS:** `python3 scripts/check_s0_provenance_stamp.py` →
  `FAIL s0 provenance stamp (T-396): the stamp is not read by the whole chain — it is decoration`.
  Measured on checkpoint `knowledge pipeline/stage0_convert/corpus-pass-20261124/checkpoint.jsonl`:
  `2138 rows (1531 .md passthrough excluded) | container rows 607 | stamped 15 | stampless 592 |
  bytes verified 0 | readers checked 3`.

### Root cause (noobproof)
The stamp is wired for **new** conversions, but the **current** corpus
(`corpus-pass-20261124`) was generated **before** the stamp landed — so **592 of 607 container
rows carry no provenance fields**, and `bytes verified 0` means no `source_container_sha256` has
been re-checked against actual container bytes. The stamp exists but has not been applied to the
corpus that S4/S5/S6 actually read. That is exactly what "decoration" means.

### Exact change plan (no write yet — ordered, each step gated)
1. **Enumerate the re-convert set** from the checkpoint (the 592 stampless container rows),
   intersect with T-399's `RECONVERT 422` so the work is keyed by digest, not name, and scoped
   to a NEW run id (do NOT touch the baseline `corpus-pass-20261124`).
2. **Re-convert** those rows through the now-wired `stage0_convert.py` so all four fields
   (`source_container_path`, `source_container_sha256`, `text_layer`, + the census sibling field)
   land. Assert `.epub → text_layer=UNPROBED` (never NATIVE) on the probe.
3. **Verify bytes:** re-hash each named container and assert `source_container_sha256` matches;
   probe on a 20-book sample FIRST (publish the sample receipt before the full pass).
4. **Prove the three readers consume it** (the acceptance already encoded in
   `check_s0_provenance_stamp.py`): (i) `source_quality_census` stamps
   `sibling_resolution ∈ {STAMPED, STEM_GUESS, NONE}`; (ii) the S4 gate reads the stamped
   container; (iii) the L1 diagnostic reads it.
5. **D-3480 determinism:** re-convert a CLEAN book and assert its `.md` sha256 is reproduced
   (no byte drift from adding the stamp).
6. **Run the gate to green** (`check_s0_provenance_stamp.py`), then `--close T-396` with the
   receipt.

**Precondition / future-tax guard:** this re-convert overlaps T-413 ("grow by addition, never
re-chunk") and T-399. The re-convert must be a SEPARATE run-id pass that merges at S6 behind the
dedup gate, never a re-chunk of the served baseline — otherwise it recreates the orphaned
`corpus-pass` discontinuity (the run-level code fingerprint spec exists to prevent exactly this).

---

## 5. Next critical steps (consequential order)

1. **Owner decision on T-390** (option A vs B above) — the only blocked item needing a human.
2. **Mint the R5-seat decision** (clean; D-3641, BUG-1728/BUG-1709) — preview first, then `--apply`.
3. **Resolve the T3code bug-citation** (register a bug, or fold into an existing sovereignty
   decision), then mint.
4. **T-396 re-convert pass** per §4 (forensic plan above) — the true next BUILD.
5. **T-393 + T-412** (S0 refuse garbage + structural scrambled detector), then **arm R5**.
6. **Additive corpus pass T-375/T-380/T-413** (merge at S6 behind dedup gate).
7. **T-399 → T-418/T-424 → T-398 → governance EXTEND → T-207/T-468/C1.**
