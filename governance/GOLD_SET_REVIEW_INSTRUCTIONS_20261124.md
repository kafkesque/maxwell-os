# GOLD SET REVIEW — step by step (noob-proof), v2 — 2026-11-25

**What this is.** Two spreadsheets that let you ratify the T-383 answer key by ticking rows, instead of reading 40
bundle files. Everything is local: no corpus text leaves the machine while you review.

**Why you must do it.** The pipeline's recall is measured *against this key*. If the key contains a bad principle, the
pipeline gets credit for reproducing it; if the key misses one, the pipeline is punished for finding something true.
No script can decide "is this a general principle" — that is the one judgement only you can make.

**What changed in v2, and why.** You asked why the key relied on Claude alone and why agreement was not used to
settle rows automatically. Two answers, both measured:

1. **You were right about the defect.** The sheets had an `also_seats` column that was **empty on all 84 rows** — the
   cross-examination had never been computed for the key. It is computed now, by
   `scripts/build_gold_set_review.py`, and it is in the sheet.
2. **You were wrong about the rule, and the numbers say why.** Agreement is *reliability*, not *validity*: the seats
   share one prompt and one task, so they share failure modes. Fabrication is **not** uniform (NVIDIA 10.0 %, Groq
   10.4 %, Claude 0.0 %), so a majority can be *made of* fabricating seats. And 106 of the 126 union-only rows carry
   zero corroboration while 112 of 126 quotes are verbatim — "agreement = KEEP" would have deleted 84 % of the extra
   recall **without reading it**, and most of it is real text. "Everyone disagrees = DROP" is worse: six seats naming
   six *different* true principles is maximal coverage with zero overlap.

   So agreement is used to **triage**, never to decide. That is why your job just shrank from 215 rows to **60**.

---

## The two files

| file | rows | what it is | your work |
|---|---|---|---|
| `governance/GOLD_SET_REVIEW_KEY_20261124.csv` | **89** | **84 Claude principles** (the answer key) + 5 rows asking you to confirm 5 bundles teach nothing. All 84 quotes verified character-for-character (`FOUND_EXACT`). **72 of 84 are now corroborated by at least one other seat; row 1 is corroborated by all 5.** | **12 rows** |
| `governance/GOLD_SET_REVIEW_EXTRA_20261124.csv` | 126 | principles the other seats found. 18 of them rest on a sentence Claude already has under a different name; 108 are genuinely new evidence. | **48 rows** |

## The columns the machine filled (read-only — do not edit)

| column | meaning |
|---|---|
| `also_seats` | other seats that independently state **the same sentence** (matched on quote text, ≥0.80 token containment). Empty = nobody else found it. |
| `corroborated_n` | how many seats that is. |
| `quote_group` | id of the **sentence**. Two rows sharing it rest on one sentence — the same evidence, differently labelled. |
| `proposed` | `KEEP` / `DROP` / `REVIEW` — what the machine would decide, and why (below). |
| `reason` | the one-line justification, so you can audit the machine instead of trusting it. |

**The triage rule** (in `scripts/build_gold_set_review.py`, with 9 controls):

| condition | proposed | why |
|---|---|---|
| quote not present in the source | `DROP` | the evidence is fabricated; agreement cannot rescue it |
| quote verbatim **and** ≥1 other seat found it | `KEEP` | real text + independent reproduction |
| quote verbatim but **no** other seat found it | `REVIEW` | could be rare-and-true (recall) or trivial — only reading decides |
| a bundle no seat found a principle in, vouched by ≥3 seats | `KEEP` | agreement about *absence* is valid: there is no text to fabricate |
| anything else | `REVIEW` | punctuation drift, unverified status, or a single voice |

## What you type — two ways to ratify a row

Fill **only** the `verdict` column (and optionally `note`). **Do not edit any other column.**

* **Leave `verdict` blank** → the `proposed` value stands. This is the fast path for rows you agree with, and the
  answer key records that row as *block-accepted*, not as individually read. Use it freely on `KEEP` rows.
* **Type your own verdict** → your word wins, always. Use one of:
  * `KEEP` — the quote supports the claim **and** it is a general, transferable principle.
  * `DROP` — too specific to one passage, trivially obvious, or a duplicate.
  * `UNCERTAIN` — you cannot tell; I will pull the passages.
* **You MUST type a verdict on every `REVIEW` row.** There is no proposal there to inherit — that is the whole point.

For the 5 `EMPTY` rows: type `KEEP` if you agree the bundle teaches no general principle. *(All seats that returned
an object for those bundles report zero principles — 3 to 5 witnesses each — so this is the best-evidenced block in
the file.)*

## Suggested order (about 20–25 minutes total)

1. Open the **KEY** file. Sort by `bundle`. Read the 12 `REVIEW` rows properly; skim the 72 `KEEP` rows and split
   them into "obviously right" (leave blank) and "wait, that's not a principle" (type `DROP`).
2. The 5 `EMPTY` rows: confirm.
3. Optional, later: the **EXTRA** file — 48 `REVIEW` rows, 68 `KEEP`, 10 `DROP` (their quotes are not in the source;
   `DROP` is the default, override only if the *claim* is a real principle and I will find the true quote).

## When you are done

Save both files as-is (same names, same folder) and say **"gold set reviewed"**. Then I:

1. convert your verdicts into `governance/evidence/s2_annotations/ANSWER_KEY_20261124.json`, carrying **per-row
   provenance** (`owner` vs `block-accepted`) so a later audit can see how each row was ratified;
2. record the recall denominator **both ways** — per principle (row count) and per distinct sentence (`quote_group`,
   currently 187 + 5 absence rows) — and declare which one the bar uses, so a shared sentence cannot be credited twice;
3. archive the CSVs as the signed evidence for the ratification and unblock order 6 in `COMMITTED_PLAN.yaml`.

## If you want to go faster still

* Trust `reason`. If it says *verbatim + corroborated by 3 seat(s)*, three independent models reproduced the same
  sentence — the only open question is whether it is *general*, and you can judge that from the claim line alone.
* `UNCERTAIN` is a first-class answer, not a failure. It costs me one passage pull; it costs you nothing.
