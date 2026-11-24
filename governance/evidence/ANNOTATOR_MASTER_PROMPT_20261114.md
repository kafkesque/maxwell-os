# ANNOTATOR MASTER PROMPT — the ensemble instrument for the T-383 gold set

**DO NOT PASTE THIS FILE AS A PROMPT.** This file is the design record and contains placeholder text; a model that
receives it correctly replies that there is nothing to annotate (that happened). The READY-TO-PASTE version of every
bundle is one self-contained file per bundle:

```
governance/evidence/annotator_bundles_txt/bundle_01_cluster_12164.txt   ...   bundle_40_cluster_9650.txt
```

**MOST RELIABLE ROUTE (2026-11-24): three balanced packages.** If you want to avoid 40 pastes AND avoid the 72k-token
one-shot degradation, use the character-balanced 3-pack split in
`governance/evidence/annotator_bundles_txt/packages/` (PACK_1 = bundles 1–11, PACK_2 = 12–23, PACK_3 = 24–40; each
~23–26k tokens, each self-contained, one JSON object per bundle per line). See that folder's `README.md` for the exact
steps and the verify command. The single-bundle `.txt` files above remain valid for one-at-a-time runs.

Each `.txt` bundle ALREADY merges the full instructions (TASK + SIX RULES + output format + calibration examples) with
its passages, so the bundle IS the prompt. Open one, copy its ENTIRE content, paste into the model. That is the whole
instruction — do NOT paste this master-prompt file, and no separate prompt is needed.
(CORRECTED 2026-11-24: the path was previously written as `annotator_bundles/row_XX_cluster_XXX.md`, which never
existed — the directory is `annotator_bundles_txt/`, files are `.txt`, named `bundle_XX_cluster_XXX.txt`.)

Status: **ready to run (via annotator_bundles_txt/, not via this file).** Designed 2026-11-14 in response to the owner's question *"can the annotation be delegated
to other LLMs?"* The answer that survived scrutiny is **yes as a SCREENING instrument, no as a gold standard**, and
this file is the instrument.

**WHERE THIS MAY RUN (decide before you paste anything):**
- **LOCAL MODELS — recommended, C3-clean, $0.** `BatchedEngine` can serve gpt-oss-20b (Harmony family), Seed-OSS-36B
  (ByteDance), Phi-4-mini (Microsoft) and MiniCPM5. All are different families from the generator
  (Qwen3-Coder-30B-A3B), so R5 is satisfied. **They may only be loaded once lane 1 stops** (BUG-1181).
- **HOSTED MODELS — this file does not authorise it.** The passages below are 259,088 characters of verbatim text from
  **62 distinct books**. That is corpus text, and C3 is an iron rule, not a risk budget
  (`governance/RULING_20261114_HOSTED_FALLBACK.md` §3(1), §8). Using Claude / ChatGPT / Kimi / GLM / DeepSeek-hosted
  requires an explicit owner decision recording the exposure. DeepSeek IS family-independent of Qwen, so the R5 objection
  does not apply to it — the objection is C3 alone, and C3 is the one you have to consciously set aside.

---

## THE PROMPT (paste verbatim, once per bundle, with ROW below replaced)

You are an expert analyst building an **answer key**. Your output will be used to measure a separate extraction system,
so accuracy matters more than completeness: a wrong principle is worse than a missing one.

**TASK.** Read the passages in BUNDLE below. Write down the **principles those passages actually teach** — the general,
transferable claims an experienced practitioner would take away and reuse. Then, for each principle, quote the exact
sentence(s) from the passages that state or directly support it.

**SIX RULES — follow exactly.**

1. **GROUND EVERY PRINCIPLE IN A VERBATIM QUOTE.** The `quote` field must be copied character-for-character from the
   passages, 10-40 words long, with no paraphrasing, no ellipsis stitching, no combining two passages. If you cannot
   quote it, you did not find it — drop the principle. A machine will check every quote against the source text and will
   count a miss as a fabrication.
2. **A PRINCIPLE IS GENERAL, NOT A FACT.** "Hannibal crossed the Alps in 218 BC" is a fact, not a principle.
   "A smaller force can beat a larger one by making the larger one's own momentum the trap" is a principle.
   Reject: dates, names, statistics, plot, definitions of jargon, and descriptions of what a document is *about*.
3. **NO ABSTRACTION INFLATION.** Do not inflate a specific observation into a universal law. If the passage says
   "in this study, participants preferred A", do not write "people always prefer A". Keep the scope the passage claims.
4. **`NONE` IS A VALID AND EXPECTED ANSWER.** Some bundles are front matter, tables of contents, references, boilerplate,
   or prose with no transferable claim. For those return `"principles": []` and `"none": true`. Guessing here corrupts
   the whole measurement.
5. **NO CROSS-PASSAGE SYNTHESIS.** For a multi-passage bundle, write principles per passage and then deduplicate. Do not
   invent a grand principle that no single passage states.
6. **OUTPUT JSON ONLY.** No preface, no commentary, no markdown fences. Exactly this shape:

```json
{
  "cluster_id": "<copied from BUNDLE>",
  "none": false,
  "principles": [
    {
      "name": "short label, 2-6 words",
      "claim": "one sentence stating the principle, in its own terms",
      "quote": "verbatim sentence(s) copied from the passages",
      "passage_index": 3
    }
  ]
}
```

**CALIBRATION EXAMPLES** (these show the standard, they are not from this corpus):

- Fact, REJECT: `{"name": "Cannae", "claim": "Hannibal won at Cannae in 216 BC", "quote": "..."}`
- Principle, ACCEPT: `{"name": "Design over decision", "claim": "A strategist often constructs a novel response rather
  than choosing among given options, so strategy work resembles design more than selection.",
  "quote": "many effective strategies are more designs than decisions", "passage_index": 2}`
- Boilerplate, ACCEPT as none: `{"cluster_id": "...", "none": true, "principles": []}`

---

**BUNDLE**

```
cluster_id: <CLUSTER_ID>
band: <BAND>   (number of passages in the bundle: <SIZE>)
```

<PASSAGE BLOCK — for each passage: index, source book, then the text>

---

## WHAT THIS INSTRUMENT MEASURES — AND WHAT IT MAY NOT CLAIM (read before quoting any number)

**IT MEASURES:**
- **Cross-model agreement** on what a bundle teaches: if several independent model families converge on principles close
  to the pipeline's, the pipeline's *systematic* error is small. If they scatter, it is not.
- **Fabrication rate, mechanically.** Rule 1 makes every principle carry a verbatim quote, and
  `governance/evidence/verify_annotator_output_20261114.py` checks each quote against the source. A principle whose
  quote is not found is a fabrication, detected with **no model in the loop** — that check is exact, not another opinion.
- **Relative precision**: whether the pipeline invents principles that no independent reader would extract.

**IT MAY NOT CLAIM:**
- **It is not precision and recall against truth.** Several models agreeing measures agreement. A shared blind spot — all
  models abstracting the same way — is invisible to it (D-3273).
- **Recall is weak here.** A model ensemble cannot tell you what a bundle teaches but nobody mentioned. Recall needs the
  blind human read, which is why the recommended protocol keeps a small human core.
- **The three local models are weaker than frontier hosted models.** Their silence is weaker evidence than Claude's
  silence. Declare which tier produced each number.

## THE RECOMMENDED PROTOCOL — the two-tier version that gets 90% of the value for 25 minutes of your time

1. **TIER 1 — human core, 10-12 band-2 rows, BLIND, ~25 minutes.** Unchanged from the worksheet: you write the
   principles, you never see the machine's output. This is the only part that can anchor "truth".
2. **TIER 2 — the ensemble, all 40 rows, quote-grounded, running locally after lane 1 ends.** Three different families.
3. **CALIBRATE the ensemble against your 10-12 rows.** How often does the ensemble reproduce what you wrote? That
   number says how much the ensemble's judgements on the remaining 28 rows can be trusted.
4. **THEN score the pipeline** against the ensemble on all 40, with the human-calibrated uncertainty attached, and
   report agreement — never "precision" (D-3273).

**Why this ordering and not the reverse:** if you read the ensemble's answers first, your own annotation is cued and the
calibration in step 3 becomes circular. The 25 minutes is what makes everything else a measurement.
