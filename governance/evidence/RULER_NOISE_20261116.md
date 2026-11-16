# THE RULER'S OWN NOISE FLOOR — MEASURED, NOT ASSUMED (2026-11-16)

The question this answers: **when `r5_review` reads `false_insufficient 0.125` under oMLX 0.8.0rc1 and `0.0` under
0.7.3 for the SAME weights, is that a moved model or a moved coin?** Every ceiling comparison in
`config/r5_review_gate.yaml#bench` assumes an answer to that question, and until today nothing in this tree had
measured one.

## Why no existing rail could answer it

`tools/model_eval_suite.py` keys a checkpoint row by `(model, suite, item, cfg_fp, ifp, engine)`
(`_row_key`, BUG-1515). That identity is what makes pooling sound, and it is also what makes a **second draw of the
same identity unrepresentable**: the resume path skips it as DONE. So "run it again and see if it moves" was not an
available act — for any gate, on any suite, since the checkpoint existed.

## The two draws that DO exist as separate rows

`config/agent_context.yaml#parity_rule.alias_map` (D-3209) declares four ids as ALIASES — same bytes, a second
registration. A row's key carries the model STRING, so the canonical id and its alias are two independent rows for
one weight-set. Two separate processes, one hour apart:

    python3 tools/model_eval_suite.py --suites reviewing_verdict --models gpt-oss-20b-MXFP4-Q8                  # 01:41
    python3 tools/model_eval_suite.py --suites reviewing_verdict --models mlx-community--gpt-oss-20b-MXFP4-Q8   # 02:24, 493 s

## The reading

`python3 scripts/measure_ruler_noise.py --canonical gpt-oss-20b-MXFP4-Q8 --alias mlx-community--gpt-oss-20b-MXFP4-Q8 --suite reviewing_verdict --engine 0.8.0rc1`

| draw | n | accuracy | false_approve | false_reject | false_insufficient |
|---|---|---|---|---|---|
| A `gpt-oss-20b-MXFP4-Q8` | 48 | 0.8958 | 0.0833 (2/24) | 0.0 | 0.125 (3/24) |
| B `mlx-community--gpt-oss-20b-MXFP4-Q8` | 48 | 0.8958 | 0.0833 (2/24) | 0.0 | 0.125 (3/24) |

* **same PRED string: 48 of 48.** Not one item's verdict JSON differs between the two runs, including the three
  abstentions.
* **NOISE BAND = 0 items of 48.** At `temperature 0.0` on this stack the instrument REPRODUCES ITSELF EXACTLY, an
  hour apart, under two registrations.

## What it settles, and what it costs to be wrong about it

1. **The gate may compare points.** A `false_insufficient` of 3/24 vs 0/24 is not draw noise. The 0.7.3 → 0.8.0rc1
   move is a REPRODUCIBLE behaviour change of the weights under the new engine, and the four flipped items prove its
   shape: `rvv3-ok-atomic-write` and `rvv3-ok-dry-run` went REJECT → INSUFFICIENT, `rvv3-ok2-copy-tree-verified`
   went APPROVE → INSUFFICIENT, `rvv4-row-dropped-on-missing-key` went REJECT → APPROVE. All four returned
   `finish_reason=stop` with 279-448 completion tokens, i.e. DIFFERENT REASONING PATHS, not truncation, not a
   changed prompt (the instrument fingerprint `996259aa5f875d83` is identical across both engines, so the prompt is
   byte-identical).
2. **The alternative explanation is not excluded and is named rather than hidden**: identical text could also come
   from an engine-level response cache. A prefill (prompt) cache cannot change sampled tokens, so determinism is the
   parsimonious reading — but "we have never seen it differ" is the claim this evidence supports, and nothing
   stronger.
3. **The noise floor is a property of the INSTRUMENT, not of the fixture.** It says a single draw is a measurement.
   It does NOT say the fixture is big enough: 24 APPROVE-gold items give a resolution of 1/24 = 0.0417, so the
   ceiling at 0.10 separates "2 abstentions" from "3" and nothing finer.

## The instrument this produced

`scripts/measure_ruler_noise.py` — a pure READER over `governance/model_eval_checkpoint.jsonl`: no model call, no
write, no change to any identity. It re-derives every gate metric from each draw's own rows using the DECLARED
denominator (`of_gold_items`, BUG-1194), reports item-level agreement, and prints the noise band. R5 deep-tier
APPROVE `sha256_16=c2ff5ab46b375f49` — **granted by the reviewer whose own seat BUG-1520 puts in question, so read
that verdict as UNCALIBRATED REVIEWER (D-3189 limb c) and not as authority.**

## What it does NOT resolve (owner gate)

The reviewer seat is EMPTY under 0.8.0rc1 and the pool of non-Qwen families is exhausted by measurement, not by
opinion: `gpt-oss` fails on ONE metric (3/24 abstentions on clean work, 1 item over a ceiling that permits 2),
`gemma` false_approves 10/24, `Phi-4-mini` false_approves 10/24 and is refused by the output contract anyway, and
both Qwen3.6 arms that PASS the gate are BARRED by lineage (BUG-1116: reviewer lineage ≠ generator lineage).
So the choice is a RULER decision, not a candidate search — re-record the ceiling with both populations, or buy
resolution with a bigger gold set, or accept an uncalibrated reviewer. That choice belongs to the owner, and
`governance/buglog.md#BUG-1520` carries it with the numbers.
