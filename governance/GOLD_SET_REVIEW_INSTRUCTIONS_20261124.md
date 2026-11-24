# GOLD SET REVIEW — step by step (noob-proof), 2026-11-24

**What this is.** Two spreadsheets that let you ratify the T-383 answer key by ticking rows, instead of reading 40
bundle files. Everything is local: no corpus text goes anywhere while you review.

**Why you must do it.** The pipeline's recall is measured *against this key*. If the key contains a bad principle, the
pipeline gets credit for reproducing it; if the key misses one, the pipeline is punished for finding something true.
There is no way for a script to decide "is this a general principle" — that is the one judgement only you can make.

---

## The two files

| file | rows | what it is | how long |
|---|---|---|---|
| `governance/GOLD_SET_REVIEW_KEY_20261124.csv` | **89** | **84 Claude principles** (the answer key) + 5 rows that ask you to confirm 5 bundles teach nothing. Every quote already checked character-for-character against the source: **84/84 FOUND_EXACT, 0 fabricated.** | 25–40 min |
| `governance/GOLD_SET_REVIEW_EXTRA_20261124.csv` | 126 | principles that **other seats found and Claude did not** (deduplicated, max 4 per bundle). 112 quotes exact, 4 punctuation-normalised, 10 not in the source. | 20 min (optional) |

Do the **KEY** file first. The EXTRA file only *adds recall*; skipping it costs nothing today and can be done later.

## What to type

Open the file in Numbers, Excel, or VS Code (any editor that shows columns). **Fill only two columns:**

* **`verdict`** — one of:
  * `KEEP` — the quote supports the claim **and** it is a general, transferable principle.
  * `DROP` — it is too specific to one passage, trivially obvious, or a duplicate of another row.
  * `UNCERTAIN` — you cannot tell without re-reading the bundle; I will pull the passages for you.
* **`note`** — optional, and only useful in two cases: `duplicate of row 34`, or one line on why you dropped it.

For an `EMPTY` row (5 of them): type `KEEP` if you agree the bundle teaches no general principle, `DROP` if it does.

**Do not edit any other column.** `row_id`, `bundle`, `quote_status` are the machinery: `quote_status=FOUND_EXACT`
means the quote is verbatim in the bundle; `NOT_IN_SOURCE` means that seat invented or paraphrased it — for those
`DROP` is usually right, but if the *claim* is a real principle you may `KEEP` and I will find the true quote.

## When you are done

Save the file as-is (same name, same folder) and say **"gold set reviewed"**. Then I:

1. convert your verdicts into `governance/evidence/s2_annotations/ANSWER_KEY_20261124.json`;
2. record the ratified count as the **recall denominator** (the number the pipeline is scored against);
3. archive the CSVs as the signed evidence for the ratification, and unblock order 6 in `COMMITTED_PLAN.yaml`.

## If you want to go faster

* Sort by `bundle` and do one bundle per sitting — the file is 40 bundles; 10 minutes gets you 10 bundles.
* Trust the `quote_status` column: on the KEY sheet all 84 are `FOUND_EXACT`, so the only question is "is this a
  principle worth keeping", not "is the quote real".
* Skip rows you are unsure about — `UNCERTAIN` is a first-class answer, not a failure.
