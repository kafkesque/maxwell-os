# S2 gold-set — 3-PACKAGE delivery (most reliable route)

**Why packages.** `ALL_40_BUNDLES.txt` is 290,786 bytes (~72k input tokens) and asks for 40 JSON objects in one
reply. Long-context + long-output is where frontier models degrade and truncate. These three packs are **character-
balanced** (~23–26k input tokens each), each **self-contained** (carries the full instruction header), and each asks
for **one JSON object per bundle present, one per line** — the format the source file already declares.

| Pack | Bundles | Chars | ~in-tokens | Reply you save as |
|---|---|---|---|---|
| `PACK_1_of_3_bundles_01-11.txt` | 1–11  | 103,262 | ~25.8k | `out/pack_1_reply.txt` |
| `PACK_2_of_3_bundles_12-23.txt` | 12–23 | 100,787 | ~25.2k | `out/pack_2_reply.txt` |
| `PACK_3_of_3_bundles_24-40.txt` | 24–40 | 92,917  | ~23.2k | `out/pack_3_reply.txt` |

Every bundle 1–40 appears exactly once across the three packs (verified).

## Step-by-step (per pack, three times)

1. Open one pack, e.g. `governance/evidence/annotator_bundles_txt/packages/PACK_1_of_3_bundles_01-11.txt`.
2. **Copy its entire content** and paste it as the single prompt. Do **not** attach the master prompt; do **not** split it.
3. The model replies with one JSON object per line (one per bundle). If it ends with `STOPPED_AFTER: <cluster_id>`,
   paste `continue from bundle <next>` to finish that pack.
4. Copy the model's **entire reply** verbatim (JSON lines + any `STOPPED_AFTER` line) into `out/pack_N_reply.txt`.
5. Repeat for PACK_2 and PACK_3, then **concatenate the three replies of that one annotator** into a single file:
   `cat out/pack_1_reply.txt out/pack_2_reply.txt out/pack_3_reply.txt > out/annotator_X.jsonl`
   (each pack's output is JSON-lines, so concatenation is safe — this is ONE file per annotator, covering all 40 bundles).

## Verify before any number is trusted (local, mechanical)

```
python3 governance/evidence/verify_annotator_output_20261114.py out/annotator_X.jsonl [out/annotator_Y.jsonl ...]
```

**One file per annotator** (the script treats each file as a separate annotator and prints pairwise agreement when you
pass two or more). It checks every `quote` field character-for-character against local source text and counts any miss
as a fabrication. Hosted output is never trusted as-is; it is always checked against the corpus on this machine.

## C3 gate (read before pasting into a hosted model)

Hosted use (Claude / ChatGPT / Kimi / GLM / DeepSeek-hosted) is **not currently authorized**: the per-use C3 exception
(`governance/DECISION_DRAFT_C3_HOSTED_ANNOTATION_20261114.md`, Amendment 3) expired **2026-11-21**. A fresh owner word
naming the material, the vendor seats, and the purpose re-opens it for one pass. The **local ensemble** (gpt-oss-20b,
Seed-OSS-36B, Phi-4-mini via `BatchedEngine`) is C3-clean, $0, family-independent of the Qwen generator (R5-satisfied),
and loadable once lane 1 stops (BUG-1181) — the standing examiner with zero egress.
