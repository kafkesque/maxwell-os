# Golden re-anchor — what you actually have to do (2026-11-08)

**Short answer: you do NOT have to fill 233 cells. Your work is 120 keystrokes in ONE column, and
seven of them are a yes/no you have already answered once.**

MEASURED, not assumed (receipt: `governance/evidence/golden_reanchor_gap_20261108.json`):

| what | count |
|---|---|
| queries in the sheet | 29 |
| candidate rows in the sheet | 232 |
| rows that REPLAY a name you already signed on 2026-10-13 | **113** |
| rows that are genuinely NEW candidates (never judged by you) | 119 |
| your signed names that fell OUT of the 8-row window | **7** (across 3 queries) |
| decisions you MUST make for the ruler to stay correct | **0** |

## Why 113 rows are not new work

Your 2026-10-13 review sheet (`governance/golden_reanchor_candidates_20261011.reviewed.csv`,
signature `human`) is, byte for byte, the live ruler (`config/golden/retrieval_queries.yaml`):
29 of 29 queries, the same 120 names, in the same order. I checked all 29 — zero mismatches.
So when the sheet proposes `anchor` on a name, it is not proposing a new label: it is replaying
**your own signature**. D-2898 ("no agent mints a label") is not touched — nothing new is minted.

## The four tokens, and the logic (this is the whole vocabulary)

`config/pipeline_config.yaml → retrieval_benchmark.reanchor.decisions` declares exactly four words.
Any other word (even a typo like `ambigouos`) fails the whole sheet, so copy them exactly:

| token | write it on | what it does |
|---|---|---|
| `anchor` | a candidate row that IS a correct answer to that query | it joins the query's **expected set**. `anchor_mode: set` = the marked rows ARE the answer set, ordered by rank. More anchors = a STRICTER ruler (recall@k is micro over `expected`), never an easier one. |
| `ambiguous` | a candidate row you refuse to judge | an **ABSTENTION**: that row is excluded from the expected set and COUNTED in the report. It is how you drop one individual name without dropping the query. |
| `retire-query` | any ONE row of a query you want gone from the ruler | the whole query is removed from the golden set and reported. Use it when the query no longer belongs in the ruler at all. |
| `rewrite-query` | any ONE row of a query whose wording is wrong | same removal, but it declares the intent to re-phrase and re-run it. |

Rules the applier enforces (so you cannot silently break the ruler):

* a query with **no** `anchor` and **no** retire/rewrite token → the apply **refuses** (a guess is not a label);
* a live query **missing** from the draft → the apply refuses (absence would delete it without a verdict);
* every row marked `anchor` **must carry `owner_signature`** — D-2939, and no model may sign for you;
* a chosen name that does not resolve in the store → the apply refuses (it would silently vanish later).

## Your three steps

1. Open `governance/golden_reanchor_prefilled_20261108.csv`.
   The `decision` column is already filled: `anchor` on 120 rows (113 replays + the 7 reinstated
   names), blank on the 119 new candidates. Column `owner_note` tells you which is which.
2. Fill `owner_signature` on every row that says `anchor` — 120 cells, one operation:
   select the column, use *Fill → Down*, or type your name once and drag. That IS the signature act.
   Nothing else has to be filled.
3. Hand the file back (or move it to `governance/golden_reanchor_candidates_20261108.reviewed.csv`).
   I then run `--check` → `--apply`, and the ruler is re-stamped at the canonical run.

**Do you want to strengthen the ruler (optional, not required)?** The 119 blank rows are candidates
the current leg serves that you have never judged. Marking `anchor` on any that are ALSO correct
answers makes the ruler stricter (a better measurement). Leaving them blank is *conservative*: the
ruler then under-counts the system (it looks worse than it is), never better.

## Where a model panel would help — and where it would not

You asked whether a panel of the most capable local + free-tier models should do this and leave you
only the disagreements. Measured answer, in two parts:

* **On the 113 replay rows: strictly worse.** A panel would cost ~230 local calls to reproduce labels
  you already signed, and if its output were written into `decision` it would be minting labels —
  exactly what D-2898 forbids. The cheapest reliable instrument here is your own signature, at 0 calls.
* **On the 119 new rows: a legitimate ATTENTION-ORDERING assist, never a label.** Two local families
  vote YES/NO per row; the panel is CALIBRATED first against the 113 rows you signed (a known-answer
  control), and only then used to sort your reading order. It writes nothing into `decision`.
  Cost measured on this machine: one family ≈ 4–6 min for 232 rows at temp 0.0. Say the word and I run
  it; until then the sheet is complete without it.

## Verification already done for you

The pre-filled sheet passes the applier's OWN judgment (`judge_review`, the same function `--check`
and `--apply` use): 29 queries, 120 anchor names, **0 faults** once the signature is present,
0 unreviewed, 0 dropped, 0 abstentions. Without the signature it fails with exactly 29 faults —
one per query, "a chosen anchor carries no owner_signature" — which is the control D-2939 wanted.
