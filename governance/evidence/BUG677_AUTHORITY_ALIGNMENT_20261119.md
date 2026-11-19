# BUG-677 — THE TWO TRUTHS ARE RECONCILED, AND THE KAPPA IS STILL REFUSED FOR A DIFFERENT REASON (2026-11-19)

**Owner word that unblocked it, verbatim:** *"I confirm D-2874/75/76 + the 2026-10-08 sheet is the authority to
align to."* BUG-677 has been open since 2026-10-08 because its fix is a FOLLOW-THROUGH DECISION, not a repair.

**Decisions:** `D-3578` (the reconciliation) · `D-3579` (the amendment that corrected D-3578's first reading).
**Instrument:** `scripts/derive_anchor2_authority_sheet.py --check` (deterministic, no model, no store read).
**Artifacts:** `governance/ANCHOR2_BLIND_SHEET_V8_AUTHORITY_20261119.csv`,
`governance/ANCHOR2_KEY_V8_AUTHORITY_20261119.json`, `governance/ANCHOR2_AUTHORITY_ALIGNMENT_20261119.json`.

---

## 1. What was decided, and what the fix may not do

The frozen ruler (`governance/DOMAIN_RULER_FROZEN_20261008.json`, the owner's 2026-10-08 adjudication) is the HUMAN
side wherever it carries a row. The original blind sheet is **immutable provenance** — it is the independent-pass
signal, and rewriting it would destroy the only record that two truths ever existed. So the aligned referee is
**derived beside it**, byte-reproducible, and the divergence between the two is **published**, because that number
is the annotation-reliability ceiling any kappa on the unaligned sheet was silently reporting.

No label is minted by a script: the human cells come from the owner's frozen ruler, the pipeline cells are carried
from the existing key by `fb_id`, and the instrument only says which authority a cell came from.

## 2. The three readings (all measured today, none quoted)

| reading | value |
|---|---|
| rows aligned / keyed | 60 / 60 |
| basis | `ruler` 51 · `ruler_abstention` 3 · `noise_drop` 4 · `ruler_folded` 2 |
| **sheet-vs-ruler divergence BEFORE alignment** | **discipline 33/60 · domains 47/60** |
| undeclared absence | **0** of a shrink-only ceiling of **0** |
| out-of-menu labels (v8 menus) | 0 |
| `--check` | all three derived artifacts reproduce byte-identically |

BUG-677 measured 31/60 discipline and 45/60 domains on the 2026-10-07 sheet. The 2026-10-08 CTFIX sheet moved one
discipline cell; the two folded rows (below) add one discipline and two domain disagreements because they now enter
a comparison they had been excluded from. The subject widened — the earlier figure was not unstable.

**Freeze (the identity of the bytes this reading was taken on).** sheet `4dc734814eda3331…`, ruler
`7843253a710df237…`, immutable sheet `c5f95ce4568c260c…`. Every future ANCHOR-2 kappa carries the same field: a
kappa may no longer be cited without naming the pair it measured (`referee_freeze` in `scripts/anchor2_kappa.py`).

## 3. How the join works, and why it is not a name match

ANCHOR-2 row N is anchor item `R(150+N)` — verified: all 60 sheet names agree with their positional item id. A NAME
join fails on four rows because the ruler truncates names at 40 characters. One declared exception: row 17 is `R080`.

A row whose item is absent from the ruler is classified by its **declared disposition**, never by a default:

| class | rows | what the aligned sheet carries |
|---|---|---|
| `noise_drop` (owner-ratified drop, `config/owner_domain_rulings_20261008.yaml`) | 4 | axes blank, basis recorded |
| `ruler_abstention` (empty discipline in the authority) | 3 | empty discipline, domains kept |
| `ruler_folded` (D-2701: R161=R055, R194=R041) | 2 | the SURVIVING row's labels, fold name-verified |

## 4. The correction worth keeping (D-3579)

The first run reported R161 and R194 as absent with **no declared disposition** and D-3578 recorded that as measured
debt against a ceiling of 2. It was wrong. `D-2701` (2026-09-29) had already stripped both as duplicates of R055 and
R041, so the authority existed under the surviving id; the instrument had read ONE disposition register and concluded
about the world. The fold is now declared and **verified by name at derive time** — a fold whose target describes a
different item RAISES, because aligning a principle to a stranger would look exactly like agreement. The ceiling went
2 → 0 in the same act (D-3551 zero-slack).

## 5. The limb that is NOT paid, and is not faked

BUG-677 also asks for the kappa to be **re-measured**. It cannot be, and the refusal is the receipt:

```
$ python3 scripts/anchor2_kappa.py --sheet governance/ANCHOR2_BLIND_SHEET_V8_AUTHORITY_20261119.csv \
    --key governance/ANCHOR2_KEY_V8_AUTHORITY_20261119.json \
    --out-json governance/anchor2_kappa_authority_20261119.json --out-md governance/anchor2_kappa_authority_20261119.md
BUG-650 FAIL-CLOSED: ANCHOR2_KEY_V8_AUTHORITY_20261119.json: anchor menu stamp(s)
['5bd9456802db9efe…', '8218d6db91add988…'] match NEITHER menu-v6 live pin — cannot certify referee (BUG-650).
```

`pipeline/anchor_menu_guard.py` refuses the ANCHOR-2 key because its menu stamp is neither the LIVE pin
(`config/menu_axis_hashes.yaml`, generated from `config/closed_menu_v10.json`) nor the frozen one. The referee is not
**menu-current**, so a kappa drawn from it is the circular measurement D-2839 exists to forbid — and this is
independent of the alignment: reconciling two human sources says nothing about which menu they were adjudicated under.

The remedy is a REFEREE RE-DERIVATION plus an owner signature (D-2820/D-2839). `scripts/rederive_anchor_axes_v6.py`
is the declared harness for the same problem on the sibling 201-row authority (`--plan → --generate → owner
adjudicates → --adjudicate → --verify → --finalize`), and `--finalize` is the only step that can flip D-2839. The
aligned sheet is an INPUT to that sitting, not a substitute for it.

Re-stamping the key's pins to the live menu would have produced a number nobody could defend in exchange for closing
a row; that is the trade this repository refuses.

## 6. What the numbers now say, and what they do not

- The 0.6408 domains micro-kappa is NOT withdrawn. It is the reading of the pair it was measured on, and D-3578's
  freeze field is what makes that pair identifiable.
- The two truths are reconciled: for every one of the 60 items the aligned referee carries the owner's latest word,
  with a named basis, and the 1,044-char repair queue that would have instructed the pipeline to adopt superseded
  labels is now measured against the authority instead.
- Nothing here says the pipeline's domain labels are better or worse than before. That claim needs the kappa, and the
  kappa needs a menu-current referee.
