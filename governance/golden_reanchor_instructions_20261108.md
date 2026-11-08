# The golden re-anchor — what you actually have to do, and what happened when I tried to do it for you

**2026-11-08 · v2.** This replaces v1 of the same file. v1 told you to fill 120 signature cells and said a panel
could legitimately order the rest. The first half was right, the second half was tested this sitting and **did not
survive its own control**. Everything below is either measured or marked as a recommendation.

---

## 1. Why all 232 rows were empty — it was the file, not your work

You opened `temp/golden_reanchor_candidates_20261108.csv`. That is the **generator's raw output**, and
`decision` and `owner_signature` are empty in it **by construction** — it is the input to the review, not the review. The
path came from your own message, so this was my fault for leaving a blank sheet at the address you had.

Two files, one of them is work and one is not:

| file | rows | `decision` filled | what it is |
|---|---|---|---|
| `temp/golden_reanchor_candidates_20261108.csv` | 232 | **0** | the generator's raw candidate list. Do not open this one. |
| `governance/golden_reanchor_prefilled_20261108.csv` | 239 | **120** | **the review sheet.** 120 rows already say `anchor`. |

Verified this sitting, by counting: raw = `{'': 232}`, prefilled = `{'anchor': 120, '': 119}`.

---

## 2. Do you have to redo all 232, or 119, or neither?

**Neither, strictly.** The sheet splits into two jobs of completely different size and weight:

**Job A — 120 rows: no judgment at all, just your signature.**
113 of them carry a name you already signed on 2026-10-13, and the other 7 are names you also signed that had fallen
outside the 8-row window (they are at rank 9-14; all still in the store, all still PASS). So `anchor` there is a
**record of your own prior decision**, not a new one. All you do is put your name on it. This is the D-3386
re-certification and it **changes nothing about the ruler** — signed, the ruler is byte-for-byte what is live today.

**Job B — 119 rows: real judgment, and entirely optional.**
These are blocks that rank in the top 8 for your queries but are **not** in your expected set. Nothing is owed on
them. Leaving every one blank keeps the ruler exactly as it is today, which is a valid, signed state. Marking one
`anchor` **adds another name that must be retrieved** — it does not give the query an easier alternative.

That last point is the one that decides whether you want to do Job B at all:

| | queries | expected names | mean per query |
|---|---|---|---|
| today (your 2026-10-13 signature) | 29 | 120 | 4.14 |
| if you marked all 119 `anchor` | 29 | 239 | **8.24** |

Recall@k is micro-averaged over `expected`, so a longer list is a **harder** test, not an easier one. Marking all 119 is
a deliberate decision to demand twice as much of the retriever. It is legitimate — D-2991 allows a set — but it will
show up as recall falling, and that fall would be the measurement working, not a regression.

**The four tokens, in your terms:**

| token | means | effect on the ruler |
|---|---|---|
| `anchor` | **this block is a legitimate answer to this query** — including a narrower instance, a specific application, a concrete case | adds its name to that query's expected set |
| `ambiguous` | **you looked and could not decide** — it is excluded from the expected set and *counted as undecided* | excludes it; PARKS the query only if that query then has no anchor at all |
| `retire-query` | **the query should no longer be asked** — it is not a question this system answers | drops the query from the set |
| `rewrite-query` | **the question is worth keeping but the wording is broken** | drops the query now; it comes back only as a new query |

**Logic:** per query you mark the rows that are answers (`anchor`). A row you cannot decide → `ambiguous`. A query that is
wrong → `retire-query` or `rewrite-query`. Leave blank = "not an answer, no opinion" and the ruler keeps its current
state for that row. Blank is a perfectly good answer for all 119.

---

## 3. The fast-track you asked for — I built it, and it failed its own control

You asked: let the strongest local and free-tier models do the judgment, give you only the disagreements. That is
the right instinct and I built exactly that — `governance/evidence/golden_reanchor_panel_20261108.py`, three local model
families, temp 0.0, resumable, with the owner's own 2026-10-13 labels as a **known-answer control**, and a declared
floor: a family may reorder your attention **only** if it clears sensitivity ≥ 0.85 and specificity ≥ 0.70 on your
own past decisions.

**It has to be scored on your labels, and this is why that matters.** All 150 reviewed rows carry a candidate name
*different* from that query's old anchor, so your 120 `anchor` rows are real positives for exactly this question and your
19 `ambiguous` rows are real negatives. The control is your own judgment, about the same kind of decision.

**Two questions, three families, six readings. None cleared the floor.**

| pass | question asked | family | sensitivity | specificity | floor |
|---|---|---|---|---|---|
| 1 | "is this the SAME principle?" | Qwen3.6-35B-A3B | **0.33** | 0.95 | BELOW |
| 1 | " | gpt-oss-20b | **0.12** | 1.00 | BELOW |
| 2 | "would a reader ACCEPT this, including a narrower instance?" | Qwen3.6-35B-A3B | **0.52** | 0.84 | BELOW |
| 2 | " | Qwen3-4B | 0.87 | **0.53** | BELOW |
| 2 | " | gpt-oss-20b | 1.00 | **0.40** | BELOW (and only 8 control rows) |

**What the numbers say.** Pass 1's families said `different` to **two of every three rows you had marked `anchor`**. The
why-strings show it is not noise: *"specific application, not the general mechanism"*, *"focuses on white, not
cross-cultural color meaning"*, *"a specific example, not general compounding"*. They were answering the question I
asked — and the question I asked was not the one you answered. Your standard is broader: you marked *Meal Plan
Development Return on Investment* as an anchor for *"how do small consistent investments compound"*, i.e. **a
narrower instance is an answer.**

So I re-asked it your way, on a **held-out** sample of your anchors that pass 1 had never seen — because a question
fitted to its own control has no control left. Sensitivity moved a lot (0.33 → 0.52, and 0.87 for the small model).
Specificity fell with it (0.95 → 0.84 → 0.53): loosening the question to accept more of what you accepted also made
it accept rows you had explicitly declined.

**The honest conclusion: this is a trade-off with no corner on it, for these models.** They can be made strict
(miss most of your anchors) or loose (accept your rejections too), and the distance between your `anchor` and your
`ambiguous` is finer than any of the three families resolves from a 220-character snippet. That is a property of the task,
not a bug I can prompt away — and I am not going to keep tuning a question against the same 30 labels until it
agrees with them, because at that point it is fitted and measures nothing.

**So: no, I cannot cut your 119 to a handful.** The panel produced 44 "same", 40 "different", 35 "no verdict", with
66 rows splitting the families — and none of it has standing, so `governance/golden_reanchor_sheet_20261108_panel.csv`
marks every row `0-NO-STANDING` rather than ranking it. The readings are kept as evidence, not as a work queue. A file
that looked like a shortlist would have been a lie about an instrument that failed (D-3273).

**One thing worth naming as a possible cause.** The panel only ever saw `cand_definition` truncated to 220 characters. The
distinction you drew between "this is an answer" and "I can't decide" may well live in the part that was cut. That is
a testable next step — but it is a *different* experiment (full definition, fewer rows), not a tweak to this one.

---

## 4. What I recommend, and the one action that needs you

**Recommended — about 10 minutes, changes nothing, closes the re-anchor:**
1. Open `governance/golden_reanchor_prefilled_20261108.csv`.
2. Select the `owner_signature` column across the **120 rows whose `decision` already says `anchor`** — type your
   handle once, then Fill → Down (or drag the fill handle). It is the only column you need to touch.
3. Leave all 119 blank rows blank. That is not an omission; it is "keep the ruler as it is".
4. Hand it back. I run `--check` → `--apply`, re-read the 29 queries, and mint the record that retires the D-3386 residual.

**Optional — Job B, whenever you want a stricter ruler:** judge the 119 in a later sitting (or tell me to run the
full-definition panel experiment first). Do not let them block Job A; they are an enhancement, not a debt.

**What NOT to do:** mark rows `anchor` because a model said so. Six readings say the models cannot reproduce your
standard on this task. You are the instrument here, and that is exactly what D-2939 says.

---

## 5. What was measured to produce this document

- `governance/evidence/golden_reanchor_gap_20261108.py` / `.json` — the live ruler IS your 2026-10-13 signature
  (29/29 queries, 120/120 names, same order); 113 of 232 rows replay it; 7 signed names sit at rank 9-14.
- `governance/evidence/golden_reanchor_panel_20261108.py` / `.json` / `.calls.jsonl` — the panel, both passes, every
  raw record. `--selftest` passes, and it caught a real defect on first run: a 1-1 tie was reporting a verdict, so
  the owner's attention would have been ordered by dictionary order.
- Row counts and the 120 → 239 consequence: counted directly off the two CSVs and `config/golden/retrieval_queries.yaml`.
- Config: `config/pipeline_config.yaml#retrieval_benchmark.reanchor.panel` — the roster, both questions, the floors,
  the seeds. Nothing about this instrument lives in its own source (C12).
