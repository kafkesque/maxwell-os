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
