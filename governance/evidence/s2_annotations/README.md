# S2 gold-set annotation pass — evidence + coverage receipt (2026-11-24)

Four hosted annotation replies were submitted. All quotes were verified mechanically against local source text
(`verify_annotator_output_20261114.py`; full output in `VERIFIER_OUTPUT.txt`). Numbers below are from that run.

## Coverage & quote fidelity

| File | Bundles | Principles | Quotes OK | Fabricated | Fabrication rate | `none` |
|---|---|---|---|---|---|---|
| `claude_003.jsonl` | **40 / 40** | 84 | 84 | 0 | **0.0%** | 11 |
| `gemini_003.jsonl` | 18 / 40 | 38 | 36 | 2 | 5.3% | 1 |
| `kimi_003.jsonl` | 17 / 40 | 99 | 98 | 1 | 1.0% | 1 |
| `kimi_003_DUPLICATE_subset.jsonl` | 6 / 40 | 40 | 40 | 0 | 0.0% | 0 |

## Two facts that decide the "19 vs 40" question

1. **Claude already covers all 40 bundles with 0 fabricated quotes.** The complete answer key exists — there is no
   coverage gap to fill. The 4 non-JSON lines in Claude's reply are its own running commentary ("I'm reading…"), not
   truncation.
2. **`kimi_003_DUPLICATE_subset.jsonl` is a byte-identical subset of `kimi_003.jsonl`** (6 bundles, 100% agreement) —
   it is NOT a 4th independent annotator. This is the exact trap `DECISION_DRAFT_C3_HOSTED_ANNOTATION_20261114.md`
   AMENDMENT 1 warned about: *count seats by digest, not by file name.* Effective independent seats = **Claude, Gemini,
   Kimi (3)**.

## Independent-annotator coverage

- **18 bundles** have ≥2 independent annotators (the "first ~19").
- **22 bundles** have **only Claude**: `30226 38585 38898 39196 39264 42040 46405 48365 4963 51600 51958 53189 56353
  56857 58743 7659 7781 801 8677 8892 928 9650`. These are packaged for a single second pass in
  `../annotator_bundles_txt/packages/PACK_GAP_22_second_annotator.txt`.

## Cross-annotator agreement (context, NOT a quality bar)

claude↔gemini 22%, claude↔kimi 65%, gemini↔kimi 29%. Per the C3 decision, **no thresholded lexical agreement rate may
judge the pipeline** — the models disagree with themselves too often to be evidence. What survives is (a) quote
verification (arithmetic; Claude maxes it at 0 fabricated) and (b) human confirmation.

## Recommendation

- **Keep all 40** — do not shrink to 19; Claude's verified 40/40 is complete and higher-value than a 19-bundle subset.
- **Optional, free, and worth it:** one second independent pass on the 22 gap bundles (`PACK_GAP_22_second_annotator.txt`)
  via a free-tier cloud → then all 40 have ≥2 independent annotators, closing the only real gap (single-lineage blind
  spots). If skipped, Claude's 40/40 + human confirmation is still a valid gold set.
- **The decisive next step is HUMAN confirmation** of Claude's 84 principles — order 6 measures recall *only* on the
  human-confirmed subset.

## COMBINED PASS (2026-11-24) — all 40 bundles now have ≥2 independent annotators

A ChatGPT reply (`chatgpt_004.jsonl`, from `temp/gpt004.txt`) was added. Combined coverage across the independent
seats (Claude, ChatGPT, Gemini, Kimi; the kimi subset is a duplicate and excluded):

| Bundle set | Independent annotators |
|---|---|
| **All 40 / 40** | **≥2** (Claude + ChatGPT for the 22 that were Claude-only; + Gemini/Kimi for the other 18) |
| ≥3 | 18 bundles |
| Only one annotator | **0** |

**Quality ranking (fabrication rate, verified):** Claude **0.0%** (84 principles) > Kimi 1.0% > Gemini 5.3% >
**ChatGPT 9.1%** (worst, 44 principles). ChatGPT also has **2 malformed JSON objects** — `cluster_13935`,
`cluster_30226` (they carry valid `cluster_id` strings but cannot be parsed). Because `cluster_30226` was a
Claude-only bundle, a *valid-JSON-only* reading leaves it Claude-only; re-run just that bundle from ChatGPT if a clean
second opinion is wanted there.

**Consequence:** the gold set is COMPLETE at 40 with a second opinion everywhere. Claude remains the PRIMARY answer
key (0 fabricated), and the human confirms Claude's principles; the noisier seats (ChatGPT 9.1%) serve to *flag* where
to look, never as truth. Agreement remains 12–65% and is NOT a usable bar (per the C3 decision) — quote verification
+ human confirmation are the surviving signals.

## FREE-TIER FAN-OUT (2026-11-24, C3 AMENDMENT 5) — all 40 bundles now carry >= 3 independent annotators

Owner word: *"we have 3 free tier api ... fan them out for this task ... do it here use the free tier api most capable
llms."* The instrument is `scripts/annotate_fanout.py` (ONE bundle per request, ONE file per model, resumable,
`temperature 0.0`, credential from goose's one secret store). MEASURED against the live accounts, in this order:

| seat | model | route | bundles | principles | fabricated | why it stopped there |
|---|---|---|---|---|---|---|
| `nvidia_ultra550b_005` | `nvidia/nemotron-3-ultra-550b-a55b` | F1 NVIDIA NIM | **40/40** | 110 | **10.0 %** | complete (3 pack calls at 72/127/122 s, then one per-bundle repair) |
| `groq_gptoss120b_005` | `openai/gpt-oss-120b` | F0 Groq | **39/40** | 154 | **10.4 %** | daily token cap: `TPD 200,000`, and one bundle costs ~5 k tokens, so `28353` needs the next window (the other two landed on the resume). Resume command in the note below. |
| `zai_glm45_005` | `glm-4.5-flash` | F2 Z.AI | 2/40 | 21 | 0.0 % (n=2) | 90–100 s per bundle plus constant `429 code 1305`; abandoned mid-run, not failed |

**Combined coverage, MEASURED this turn:** 40/40 bundles covered; annotators per bundle = 4 (x21), 3 (x1), 5 (x5),
6 (x11), 7 (x2). **No bundle has fewer than three.**

**Groq resume (measured, 2026-11-25 00:10).** The cap is per-day per-model over a ROLLING window, and a failed request
still costs a slot, so retrying in a tight loop does not help: at 23:12 the 429 read `Used 195,711 / Limit 200,000,
Requested 5,184, try again in 6m26s`. Re-probing every ~4 minutes harvested `29909` then `25732` as the window rolled.
**One bundle remains (`28353`).** Its reply needs a large `max_tokens` — the NVIDIA pass needed `16384` before it would
stop — so resume it with the big budget rather than letting a 4096-truncated object be dropped:

```
python3 scripts/annotate_fanout.py --seat groq_gptoss120b_005 --tier F0_groq_free \
    --model openai/gpt-oss-120b --only 28353 --concurrency 1 --min-interval 40 --max-tokens 16384
```

It resumes by itself (bundles already in the file are skipped), so this command is safe to run any number of times.
Coverage is unaffected while it waits: every one of those bundles already carries Claude + ChatGPT + NVIDIA-550B.

### Seats that were REJECTED, with the reason (a rejected seat is evidence, not a loss)

| candidate | measured behaviour | verdict |
|---|---|---|
| `nvidia/nemotron-3.5-lightning-30b-a3b` | echoed the instruction's PLACEHOLDER as the id: `"cluster_id":"<the id printed above the bundle>"`, `...`, `<id>` — 40 objects, 35 principles, most bundles empty | **REJECTED** (template-following failure; file moved out of the evidence set) |
| `mistralai/mistral-large-4-1t-a52b` | `RemoteDisconnected` on every per-bundle request (and on the pack at 340 s) | **REJECTED** (transport, not capability) |
| `glm-4.7-flash` (Z.AI's stronger id) | `429` on every attempt including a 16-token probe | not used; the declared fallback `glm-4.5-flash` answered |

### What the new seats are, and are not

They are a **SCREEN**: 10.0 % (NVIDIA) and 13.3 % (Groq) of their quotes do not appear character-for-character in the
source, so their value is *coverage and disagreement*, never truth. Claude remains the only 0.0 %-fabrication seat and
remains the answer key; the human confirms Claude's principles. Agreement between seats stays 7–50 % and is NOT a
quality bar (per the C3 decision): two models can disagree and both be right, and a fabricated quote can agree with
another fabricated quote.

## WHAT THE NEW SEATS CHANGED ABOUT THE MEASUREMENT DESIGN (measured 2026-11-24)

Two readings, both computed from the seat files above (never from memory):

| question | answer |
|---|---|
| bundles where **Claude found nothing** and ≥ 2 other seats found principles | **0** — no bundle-level Claude blind spot |
| bundles where **another seat found ≥ 3 MORE principles than Claude** | **13** (e.g. `12164` Claude 6 vs Kimi 10 / Z.AI 12; `19705` Claude 2 vs Z.AI 9; `30179` Claude 1 vs Kimi 4) |

So Claude is not missing bundles; it is **precise but not exhaustive** — 0.0 % fabricated quotes and 84 principles,
against seats that return 100–120 principles at 10–13 % fabrication. Consequence for the answer key: a recall number
measured against **Claude alone** would score the pipeline against a *floor*, not a ceiling, and would read as a defect
in S2 rather than a limit of the key. The recall measurement must therefore be run against the **union** of seat
principles with the human ruling each candidate in or out on the human-confirmed subset — which is exactly the owner
gate already standing in `COMMITTED_PLAN.yaml` order 6, now with its input widened by evidence rather than by taste.

Second consequence, worth stating because it is the opposite of what a majority vote would do: **agreement is not the
bar.** The seats where most principles appear disagree most (7–50 % pairwise), and the seat with the fewest principles
has the best quote fidelity. Counting votes would select for length, not for truth.

## JOIN TRAP (MEASURED 2026-11-24) — two bundle ids carry a `_sNN` SUFFIX, so an exact-match join silently drops 2 of 40

`bundle_08_cluster_25732_s20.txt` and `bundle_15_cluster_34012_s32.txt` are emitted with a suffix that the other
thirty-eight do not have, and BOTH annotators (Claude line 8/19, ChatGPT object 8/14) faithfully echoed the suffixed
id: `"cluster_id": "cluster_25732_s20"` / `"cluster_34012_s32"`. A join written against the store's spelling — or a
count written with the pattern `cluster_(\d+)$` — therefore reports **38/40** and looks like two bundles nobody
annotated. Re-measured with a tolerant pattern (`cluster_(\d+)(?:_s\d+)?`): **Claude 40/40, ChatGPT 40/40, Gemini
18/40, Kimi 17/40, all 40 bundles with >= 2 independent annotators.** The numbers above stand; this note exists so the
next instrument does not rediscover the 38.

## DOUBLE-COUNT TRAP (fixed 2026-11-25) — a DUPLICATE file is not a second annotator

`kimi_003_DUPLICATE_subset.jsonl` held 6 objects that are a strict subset of `kimi_003.jsonl` (MEASURED: 6/6 rows
present in the main file). `annotate_fanout.py`'s own rule is *the seat is the model, the FILE is one annotator*, so a
future script that globs `*.jsonl` in this directory would count Kimi **twice** and inflate cross-seat agreement by
construction — the same defect class as the JOIN TRAP above, and equally silent. It is now
`kimi_003_DUPLICATE_subset.jsonl.disabled`, which keeps the evidence on disk while removing it from any `*.jsonl`
sweep. Nothing reads that file by name; the ACTIVE annotator index in this directory is **7** files — claude 40/40,
chatgpt 40/40, nvidia-550b 40/40, groq-120b 39/40, gemini 18/40, kimi 17/40, zai-glm45 2/40. (An earlier revision of
this note said "6" and silently dropped the Z.AI seat; corrected here, because a seat count that loses a seat is the
same class of defect as the duplicate that started this section.)

Rule for the recall measurement: normalise the id (`cluster_\1`) on BOTH sides before comparing, and assert the join
returns 40 of 40 before any recall number is computed — a silent 2/40 drop inflates recall by construction.

## C3 note

These are hosted outputs, so corpus text left the box again (the per-use exception expired 2026-11-21). The outputs are
stored locally; every quote was checked against the local corpus. If this pass is to stand, record it as a fresh
per-use act (material = the 40 bundles; seats = Claude, Gemini, Kimi; purpose = answer key).
