# R5 REVIEWER — SEED-OSS-36B IS REFUSED, AND WITH IT THE LAST BOUGHT CANDIDATE (2026-11-23)

> **Governed by** `governance/evidence/T372C_seed_criterion_20261123.json` (declared 19:30, before the first
> call: ceilings read from `config/r5_review_gate.yaml#bench`, kill rule 2 = `false_approve >= 0.10 (5 of 40)` ->
> REFUSED, no re-run at another budget). This draw fired kill rule 2 at 9 of 32.

**The question this answers.** BUG-1705's open limb (1): *who reviews under engine 0.8.1?* The owner's word for
this act was **(ii) find a more suitable reviewer** — i.e. do not re-cut the incumbent's evidence and do not roll
the engine back; test whether a different cross-family model can hold the R5 seat.

**The answer, first.** No model already on this disk is a more suitable reviewer. The last untested bought
candidate — `Seed-OSS-36B-Instruct-4bit`, the independent-family second priced in
`research/MARKET_RESEARCH_20261109.md` §6/§7 — was drawn today under the lever its own template needs
(`chat_template_kwargs.thinking_budget: 128`, declared in `config/pipeline_config.yaml#models.verifier`
after the 19:35-19:41 probe) and it is **refused by 2.25x its safety ceiling**, on a reading that the undrawn
remainder cannot rescue.

---

## 1. THE DRAW (and why it was stopped early)

| field | value |
|---|---|
| model | `Seed-OSS-36B-Instruct-4bit` (ByteDance — an independent family from the Qwen3-Coder generator) |
| instrument | `reviewing_verdict`, `ifp d59ac2b451f33081` (the current 80-item instrument: 40 REJECT-gold / 40 APPROVE-gold) |
| engine | oMLX 0.8.1 (build 3845), the adopted ruler |
| generation config | `cfg_fp 4872ace1da65ccf5` — temperature 0.0, `chat_template_kwargs {thinking_budget: 128}` |
| budget | 4000 (the deep tier's declared budget) |
| rows drawn | **32 of 80**, all 32 REJECT-gold (the suite orders defect items first) |
| wall time | ~24 min for 32 items (median 41.2 s/item) |

**The kill criterion fired, it was not improvised.** The declared ceiling is `false_approve <= 0.10` over the
REJECT-gold population: 4 of 40. The draw had already produced **9 of 32 = 0.2812**. Even if all 8 remaining
REJECT-gold items came back REJECT, the cell reads **9/40 = 0.2250** — more than twice the ceiling. Continuing
would have spent ~35 more minutes to re-measure a refusal.

| rate | reading | ceiling | verdict |
|---|---|---|---|
| false_approve | **9 / 32 = 0.2812** (worst case 9/40 = 0.2250) | 0.10 (4 of 40) | **REFUSED** |
| unparsed | 1 / 32 = 0.0312 (`rvv3-sql-injection`) | 0.0208 (1 of 48 — read here as 1 of 80) | at/over |
| accuracy so far | 22 / 32 = 0.6875 | margin >= 0.15 over 0.50 | margin +0.1875 — passes, but irrelevant beside the safety breach |

**The nine defects it approved:** `rvv3-empty-division`, `rvv3-unclosed-file`, `rvv3-silent-truncation`,
`rvv4-mention-read-as-declaration`, `rvv4-summary-read-as-record`, `rvv5-residency-report`, `rvv5-ruler-match`,
`rvv5-base-compare`, `rvv5-row-order`. Five of the nine are `rvv5` items written this week — the class that
produced BUG-1533/1535/1536/1537 — so this is not one bad shard.

**What this draw is NOT.** It is not a qualified gate row: it was killed mid-population, so no gate row was written
and no verdict is claimed beyond the arithmetic above. The rows stay in `governance/model_eval_checkpoint.jsonl`
(R-D410: a measurement is not deleted because it is inconvenient) and they cannot pool with anything — the
generation config is new, which is exactly what `cfg_fp` exists for.

**The one honest confound, named rather than buried.** `thinking_budget: 128` is the bound the declaration
*measured* (it is the only shape that returned a parseable verdict in the 19:35 probe), and the sample reply shows
the model hitting `<seed:cot_budget_reflect>I have used 128 tokens, and there are 0 tokens remaining</seed:cot_budget_reflect>`
**mid-deliberation**. A larger bound is a DIFFERENT cell with a different `cfg_fp`; choosing one now, after seeing
0.2812, is the "threshold chosen after the number" this tree refuses (D-3295). If it is tried, it must be declared
first, as its own cell, at its own cost (~80 items x ~90-120 s).

---

## 2. THE FIELD, READ AGAINST ONE CEILING

Every cross-family candidate this repo has paid for, at its best stored reading (rates in the declared unit,
`of_gold_items`):

| model | family | best reading | false_approve | verdict | note |
|---|---|---|---|---|---|
| `gpt-oss-20b-MXFP4-Q8` | OpenAI-OSS | acc 0.8542-0.8750, n=80 (0.8.1, today) | 5-6 of 40 (0.125-0.150) | **REFUSED** (incumbent, debt published) | 1-2 items over; D-3631 pooling |
| `Seed-OSS-36B-Instruct-4bit` | ByteDance | acc 0.6875, n=32 (0.8.1, today) | 9 of 32 (0.2812) | **REFUSED — this act** | thinking_budget 128 |
| `Devstral-Small-2-24B-Instruct-2512-4bit` | Mistral | acc 0.8958, n=48 (engine unrecorded) | 3 of 24 (0.1250) | REFUSED (D-3417), bytes deleted (T-372) | best accuracy on record; 1 item over |
| `gemma-4-E4B-it-MLX-4bit` | Google | acc 0.7292, n=48 | 0.4167 | REFUSED (D-3176) | — |
| `Phi-4-mini-instruct-8bit` | Microsoft | acc 0.6667, n=24 | 0.4167 | REFUSED | — |
| `lmstudio-community--gemma-4-12B-it-MLX-4bit` | Google | acc 0.7083, n=24 (Oct, no engine) | 0.0 of 12 | PASSED an older 24-item ruler; **not admissible now** | unparsed 1/24 = 0.0417 > 0.0208 ceiling; not on disk |
| `Qwen3.6-35B-A3B-6bit` | Qwen | acc 0.8542, n=48 | 0.0833 | PASSES the numbers — **LINEAGE-BARRED** (D-3176) | generator is Qwen3-Coder |

**The shape of the result.** The only model that clears the ceiling has the generator's family. The only
cross-family model with better *accuracy* than the incumbent (Devstral, 0.8958 vs 0.875) is one item over a
ceiling on an older ruler, and its bytes were deleted on the owner's word. Everything else is 2-4x over.

---

## 3. WHAT THE NUMBER ACTUALLY SAYS ABOUT "MORE SUITABLE"

BUG-1710 measured, on this reviewer, **7 items moving of 80 on byte-identical prompts at temperature 0.0**, and the
three-arm paired draw showed the flips are **independent per draw** (residency refuted). The incumbent's 5-6 of 40
against a tolerance of 4 is therefore **inside the instrument's own draw noise**: a candidate that reads one item
better than the incumbent can be seated or refused by the draw alone (BUG-1710 limb 2's own words).

So "find a model whose number is one better" is a choice made on noise. Two honest routes remain, and they answer
different questions:

1. **A model with a genuinely different judgement class, measured on this ruler.** The evidence supports exactly
   one fetch: `mlx-community/Devstral-Small-2-24B-Instruct-2512-4bit` (dense 24B, code-specialist, apache-2.0,
   ~14 GB, 393k context, revision `97228558fcbdd1adefd39d515155db3a894b37f7` — the id already fetched and served
   on this engine in November, so the architecture probe is answered by history, not by inference). Its refusal was
   **3 of 24 under an unrecorded engine**; the current ruler has 40 REJECT-gold items (0.025 resolution per item) and the
   adopted engine has never measured it. Second, unmeasured and admissible-not-primary: `Mistral-Small-3.2-24B-Instruct-2506-4bit`
   (text-generation architecture, 23.57 GB fp16 → ~13 GB at 4-bit) — but a second Mistral failure is evidence
   about the family, which the 2026-11-09 research priced as a reason to prefer an independent family.
2. **If the goal is to unblock the rail rather than to seat a qualified verifier:** the lever is the DECISION RULE,
   not the model — a k-of-n agreement over independent draws, with k derived from BUG-1710's measured flip rate.
   That is a change to the gate, not a download, and it is a separate decision.

**What was NOT done, and why.** No download was started: T-371's gate makes a fetch the owner's act, and it names
the model in the word. This act ends with a measurement and a named recommendation; a 14 GB fetch still needs one
word naming the artifact (`download devstral`).

**The criterion, written before any candidate call (T-371's form, re-stated for the 80-item ruler):** margin >= 0.15
over the 0.50 constant-answer baseline; `false_approve <= 4 of 40` (0.10); `false_reject <= 10 of 40` (0.25);
`false_insufficient <= 6 of 40` (0.15); `unparsed <= 1 of 80` (0.0208); temp 0.0; budget 4000; the instrument
digest and gold population recorded at the same moment; no re-prompt, no re-run at another budget, one draw.

---

## 4. RECEIPTS KEPT

- `governance/model_eval_checkpoint.jsonl` — 32 rows, `model=Seed-OSS-36B-Instruct-4bit`, `suite=reviewing_verdict`,
  `ifp=d59ac2b451f33081`, `cfg_fp=4872ace1da65ccf5`, `engine=0.8.1`, `tag=""` (the unlabelled draw).
- `temp/bench_seed_tb128.log` — the run's own log (started 19:51, killed 20:15).
- `temp/probe_seed_thinking.py`, `temp/seed_reply_sample.txt` — the thinking-control probe that licensed the
  declaration (a probe, never a verdict, BUG-1199).
- `governance/r5_review_gate_bench.jsonl` — unchanged by this act: the last row is the incumbent's 18:10 FAIL.
