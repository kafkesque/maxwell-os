# T-410 — THE LINEAGE IS DECLARED ON ONE EDGE AND ABSENT ON THE OTHER

**Measured 2026-11-23 22:2x** by `scripts/check_stage_lineage.py` (built in this act; before it, T-410's gate named a
file the tree did not hold, so the task was *unmeasurable* rather than failed).

## The reading

```
python3 scripts/check_stage_lineage.py \
  --s5 "knowledge pipeline/stage5_verify/corpus-pass-20261112" \
  --s6 "knowledge pipeline/stage6_commit/corpus-pass-20261112"

S5 -> S4 declared: .../stage4_merge/corpus-pass-20261112/checkpoint.jsonl
  declared sha256 26728dcd1ab5b569 | live 26728dcd1ab5b569 | MATCH
  ids: S4 3411 | S5 3411 | S6 3411
  S5 ids absent from the DECLARED S4 face: 0
  S6 ids absent from S5: 0
S6 declares its input face: False (keys: ['fingerprint_id', 'stage_key'])
DEFECT: S6 declares no input face, so S6 -> S5 is undeclared rather than verified      [rc 1]
```

## What this establishes

1. **The S4 face S5 consumed is `corpus-pass-20261112`, and it is byte-identical to the digest S5 declared**
   (`26728dcd…`, 64,282,545 B). The edge is declared AND verified.
2. **`rechunk-v4-20260929` is not that face.** Its digest is `1112272d…` (77,176,235 B) and it matches its own
   manifest, so it is intact — it is simply a face S5 never read. T-410's premise as written ("S5 and S6 were derived
   from S4's earlier state") therefore does **not** hold for the production pair; it was true of a different pair.
3. **The id join closes, deduplicated by construction** (`fb_ids` is a SET, which is clause 3's requirement: "no new
   code joins on fb_id without de-duplicating first"): 3,411 ids in each face, zero gaps either way.
4. **S6 declares no input at all** (`{"fingerprint_id", "stage_key"}`). So the chain is *factually sound and
   declaratively incomplete*: the S6 → S5 edge is undeclared, not wrong. That is the defect this act leaves standing,
   and it is a one-field fix in S6's writer, not a data repair.

## What it does NOT establish (D-3273 — a verdict may not claim more than its instrument)

- **Clause (1), the field-by-field 2026-11-13 delta of `rechunk-v4-20260929`, is still owed.** That face does carry
  receipts — `checkpoint.repair_20261115.json`, `checkpoint.withdraw_20261115_161800.json`, `count_before_withdrawal:
  6591`, `withdrawn_n: 10` — so the delta is NAMED by receipt, but "identified field by field" is a different claim.
- **Clause (2)'s second half is owed**: the 1,050 S6-only rows named by class do not appear in *this* pair (all three
  faces are 3,411), so they belong to another run and need a reader that groups S6-only ids by `origin`. Not built.
- **Whether stage 5 dropped anything cannot be read from equality.** Merge, verify and commit hold the SAME 3,411 ids.
  That is compatible with "verification dropped nothing" and with "the funnel echoes the merge face"; only a field-level
  comparison of verdicts against inputs separates them. The instrument poses the question and refuses to answer it.

## The instrument's own controls (6/6)

Known-answer controls on synthetic faces, both directions: a fully declared joining chain is GREEN; a face declaring no
input is rc 1; **SAME COUNTS with DIFFERENT IDS is refused** (the shape a count-comparison passes — the hard negative);
a digest mismatch is refused; a strict subset that joins is GREEN (a face may drop rows, never invent them); a missing
declaration is rc 2, never rc 0.

**One defect in my own convention was caught by that selftest**: `raise SystemExit("message")` exits **1**, which is the
code that means "this is a fault". The cannot-measure path was therefore reporting a defect. Replaced with a typed
`CannotMeasure` folded into rc 2 at the boundary.

## Registry effect, in the same act

Building the file expired T-410's `instrument_missing` declaration by itself (D-3547), and the rail refused the
resulting slack: **outstanding 63 → 62, MUST 15 → 14, both ceilings shrunk in `config/decidability.yaml`**. T-410's own
`no_command_reason` is cleared and the payment is recorded in its `narrowed` history as a transition, not a deletion.
**T-410 stays OPEN** — an instrument makes the gate runnable, never passed.

---

# AMENDMENT 2026-11-23 (later the same day) — the two measurement clauses, the wrong store, and the tier that was declared all along

This section corrects the reading above and closes T-410's clauses (1) and (2). It is written after the first version
of `scripts/check_stage_lineage.py` had been committed, because two of its own statements were wrong.

## 1. The instrument looked for S6's declaration in the WRONG STORE

The reading above ends `S6 declares its input face: False (keys: ['fingerprint_id', 'stage_key'])`. The keys are right
and the conclusion was right, but the **place it looked** could never have shown anything else: `S6_FP` pointed at
`checkpoint.jsonl.code_fingerprint`, a sidecar whose whole purpose is to answer *which code wrote this*. An input
declaration does not belong there. The repo already had the right store and the right reader —
`scripts/verify_declared_inputs.py` scans every `*.input_fingerprint.json` under `knowledge pipeline` and verifies that
a key naming a path pairs with `<key>_sha256`, and `config/verify_declared_inputs.yaml#fingerprint_suffix` is that
suffix's one declared home.

S6 now writes that sidecar (`pipeline/stamp.py#write_stage_input_fingerprint`, suffix read from that config), and the
instrument reads it. The S5 face committed by S6 is therefore declared *and* re-verified against the live bytes.

    production pair (corpus-pass-20261112)
      before the writer existed:  S6 declares its input face: False   -> rc 1
      with the declaration:       S5 0ff7d9b231fa27c7 | live 0ff7d9b2 | MATCH
                                  S4 26728dcd1ab5b569 | live 26728dcd | MATCH
                                  3,411 / 3,411 / 3,411 join, 0 gaps   -> rc 0

The counterfactual was run on a copy of the real face with only the sidecar added, so the rc 0 is a measurement of the
declaration and not of a changed dataset. **No backfill of the legacy faces**: a declaration computed today cannot
state which bytes a 2026-10-12 run read, and inventing one is the class D-3632 refused one act earlier.

## 2. T-410 clause (1) — the delta is TEN DELETIONS AND NOTHING ELSE

Measured against `knowledge pipeline/stage4_merge/rechunk-v4-20260929/checkpoint.jsonl.pre_withdraw_20261115_161800`:

    pre_withdraw 6,591 rows | live 6,581 rows | only-in-pre 10 | only-in-live 0
    fields that changed across the 6,581 survivors: NONE
    row order for survivors: IDENTICAL
    receipt: checkpoint.withdraw_20261115_161800.json
      sha256_before ef77e346c812ccf7...  = the digest S5 DECLARED
      sha256_after  1112272d6f664258...  = the face on disk
      authority     checkpoint.repair_T409_20261115_150202.json (T-409, BUG-1493)
      populations   s2_distinct 8207 | s4_distinct 6591 -> 6581 | s2_minus_s4 1626
      routed_n 10   invariant_faults []

So the rewrite is **fully identified field by field**: every surviving row is byte-identical, and the only change is
ten row *removals* whose ids the receipt enumerates. The register's date (2026-11-13) is two days off the receipt's
(2026-11-15); the receipt is the authority.

## 3. T-410 clause (2) — the 1,049 "S6-only" rows are the D2590 tier, named by class

The register says 1,050. The measured number is **1,049** (7,640 − 6,591). They are not a lineage gap: S6 appends the
non-principle tier by declaration (`stage6_commit.py`: `fbs.extend(non_fb_rows)` under `S6_COMMIT_NON_FB`, D2590), so
they never pass S5 and never should.

| class (role)      | rows |
|-------------------|------|
| process_template  | 774  |
| process_instance  | 157  |
| tool_instruction  | 93   |
| growth_edge       | 25   |
| **total**         | **1,049** |

Containment, measured by id and not by count: **1,049 / 1,049** are present in the run's four declared S4 sidecars
(`process_templates.jsonl`, `process_instances.jsonl`, `tool_instructions.jsonl`, `growth_edges.jsonl`, 1,245 distinct
ids), **0 unattributed**. In the store every one carries `s5_reason='s5_not_applicable'` and `status='QUARANTINE'`.

The instrument now joins the tier to the sidecars and refuses only what no sidecar explains (control: *an S6-only row in
NO declared sidecar is refused BY ID, not by count*). Clause (3)'s hazard is closed at the join itself: `fb_id` is not
unique upstream (S2: 8,217 rows / 8,212 distinct), so every face is now read as (distinct, lines, repeats) and a face
that repeats an id is a fault — measured 0 on all six live faces.

## 4. Store versus face — three discrepancies, NONE of them a defect

While attributing the 1,049, three populations looked like corruption. Each has a receipt, and minting bugs for them
would have been three false measurements.

    run rechunk-v4-20260929: S6 face 7,640 | store 7,649
      +15 in the store, in NO checkpoint of any stage
          writer: pipeline/insert_single_concept.py (the single-concept path, D-3136/BUG-994)
          authority: governance/EXTRACTION_RECALL_TIER_B_RULINGS_20261023.jsonl (45 rulings, exactly 15 'MATCH')
          status: all 15 PASS, content_type principle, created 2026-10-24
      -6 in the store that the S6 face records as UPDATED
          act: scripts/withdraw_curation_rows.py (BUG-741b/BUG-977, D-3135)
          receipts: governance/evidence/curation_withdrawal_receipt.json (7641 -> 7635, fbs 6)
                    archive/curation_withdrawals/20261023T164040Z/ (MANIFEST + 6 archived rows)
      +10 in the store under the WRONG run id
          the ten are in BOTH runs' S4/S5/S6; the store holds one row per fb_id (INSERT OR REPLACE), so
          `pipeline_run_id` is a FIRST-WRITER attribution, never a face count
    run corpus-pass-20261112: S6 face 3,411 | store 3,401 — the same ten, counted under the older run

**The standing risk is a MASK, not corruption.** A future unprovenanced row would land inside the known 15 and be
invisible, because nothing measures store↔face parity. That is named here for the owner; it is not patched by
guessing at a writer, and it is not a bug until a row exists that no receipt explains.

## 5. What this instrument still does NOT establish

Unchanged from the reading above, and restated because the section is easy to over-read: it does not verify that S6's
declared face is the *right* face (only that it is the one S6 named and that it still hashes to what S6 declared), it
does not detect a field rewritten underneath a stable `fb_id`, and it cannot tell a correct funnel from a passthrough
whose ids happen to line up — only the join, never the semantics. T-410 stays OPEN on clause (3)'s LAST half: no
source-pattern rail refuses a *new* `fb_id` join written tomorrow, and a heuristic that guessed at joins would
false-fault (the D-3410 reasoning). The reference implementation deduplicates and now REPORTS that it did, which is the
pattern a rail would have to teach.
