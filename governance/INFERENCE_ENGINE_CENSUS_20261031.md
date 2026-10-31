# THE INFERENCE-ENGINE CENSUS — every engine this repo has named, classed, with its reason

**Date:** 2026-10-31 · **Question (owner):** "considering the T-318 result, is it worth examining other inference
engines? Exhaust them — including the ones we examined that looked better than rapid-mlx or vLLM — and say which
*should* and which *should not* be examined. Also: is it worth keeping Ollama now that we have llama.cpp?"

**Why this document exists.** Five separate research passes (2026-09-22, 2026-10-15, 2026-10-25, 2026-10-27,
2026-10-31) each named engines in their own tables, and a rejected engine could therefore be re-proposed from
memory because no single page carried the whole set (D-3038). This is that page. It adds no new claim about any
engine that was not measured here, and every measured cell names its receipt.

---

## 1. What is MEASURED on this host (the only three numbers that decide the question)

| axis | reading | receipt |
|---|---|---|
| serving layer (MLX vs MLX) | oMLX 0.7.3rc1 vs rapid-mlx 1.0.0, same bytes, n=3: **every delta within ±3.4%** against a 3.6% within-arm spread | `governance/engine_ab_receipts.jsonl`, D-3279 |
| GGUF (llama.cpp) vs MLX | gpt-oss-20b MoE **wash** (45.81 vs ≈47 tok/s); Qwen3.8-27B dense **MLX wins ~1.75×** (9.3 vs 5.31 tok/s) | `governance/GGUF_MLX_AB_20261027.md` |
| KV width (the long-context cost) | a narrower cache is a **loss on both axes**: int8 −33.7 % / int4 −20.8 % decode at 26k, and the loss **grows** with context | `governance/engine_ab_receipts.jsonl`, D-3281/T-318 |

**The class conclusion, and it is the answer to the owner's question.** Three independent measurements — a second
MLX server, the GGUF stack, and the cache-width knob — all land on parity or worse. **Decode speed is not
recoverable from an engine swap on this hardware.** The ~1.7× that R-30 priced off a vendor README does not exist
here; the box is bandwidth-bound at 159.19 tok/s prefill over 26k tokens on a measured 323.4 GB/s.

So "examine more engines" is no longer a *speed* question. It is only ever one of three other questions, and each
has its own instrument (§3). Anything that is not one of those three is a bet against a receipt.

---

## 2. The census — 24 named runtimes, each in exactly one class

Classes are the register's own (D-3161): **ADOPT · ADAPT · REFERENCE · WATCH · REJECT · REFUSE · NOT EXAMINED**.
"REFUSE" = it cannot legally/mechanically run here; "NOT EXAMINED" = we have no reading, and saying so is the
reading (D-3036).

| # | engine | what it is (source of the claim) | class | reason (recorded so it cannot be re-proposed blind) |
|---|---|---|---|---|
| 1 | **oMLX** (`jundot/omlx`, 0.7.3rc1, installed) | MLX server, continuous batching via `mlx-lm` `BatchGenerator`, tiered KV (hot RAM + SSD), embeddings + vision + audio endpoints | **ADOPT (incumbent)** | the only runtime holding **all four** roles the pipeline needs: generation, classification, embeddings *endpoint*, vision. §8.7 of the ladder prices it at parity with the best MLX alternative |
| 2 | **rapid-mlx** 1.0.0 (successor of `waybarrios/vllm-mlx`) | MLX server with `--kv-cache-dtype`, `--enable-prefix-cache`, turboquant, paged KV | **REJECT (measured)** | ±3.4 % against a 3.6 % spread. The premise was stale too: the incumbent is already a continuous-batching MLX server, so this was kernels-vs-kernels. Installed at `~/.venvs/rapid-mlx`, declared as `config/engine.yaml#arms` — kept as the declared A/B arm, never as a candidate |
| 3 | **llama.cpp** 9430 (homebrew) | GGUF/Metal runtime | **ADAPT** | decode: loses 1.75× on dense, ties on MoE. It wins exactly ONE role, measured today: **the embeddings home** — identical vectors to Ollama with `--pooling cls` (§4). The 2026-10-27 verdict ("do not write a llama_cpp_provider") stands for *generation* and is unaffected |
| 4 | **Ollama** 0.40.13 (installed, :11434) | a thin wrapper that spawns its own `llama-server` child (measured: PID 67326, `--embedding`) | **ADAPT → retirement candidate** | it is not a rival engine to oMLX and never was; its one unique capability (the native MRL 512-d head) was **measured today to be not unique** (§4). Keep until the declared replacement home exists, then remove 1 runtime + ~5.9 GB of model store |
| 5 | **vLLM** | CUDA-first scheduler; on Apple Silicon only via the community `vllm-mlx` wrappers | **REJECT (as a server)** | its Metal path *is* R-22/R-30, which was installed and measured at parity and closed. The **techniques** (paged KV, continuous batching) are already in the incumbent; the rest is CUDA-only |
| 6 | **SGLang** | RadixAttention prefix cache + scheduler | **REFERENCE (not a server here)** | CUDA-first; named in our records only because Recursive Flint ships an `sglang/` kit. Its one transferable idea — prefix reuse — is the open lever (R-32), and it is testable on the incumbent |
| 7 | **Magnitude** (`magnitudedev/magnitude`, Apache-2.0, 6.7k★) | Rust/Bun kernels over `llama-cpp-rs`, autotuned per chip, "2× faster than Ollama" | **WATCH** | the claim is aimed at a runtime we do not run; no embeddings, no NLI, curated families. Admissible only through the T-131 preflight into ONE slot, never as a migration |
| 8 | **TensorFold** (Zig, Metal kernels) | independent of Python/MLX (a real resilience property, C23) | **WATCH** | young, single-author, **no timed comparison on our models**. Its non-MLX independence is a reason to re-read, not to install |
| 9 | **PMetal** (`Epistates/pmetal`) | "Apple Silicon inference framework" | **WATCH** | too little evidence to price |
| 10 | **vllm-swift** (`TheTom/vllm-swift`) | vLLM Metal plugin on mlx-swift | **WATCH (stale)** | last push 4 months before the 2026-10-15 read; a stale port is a second failure surface with no measured upside |
| 11 | **MTPLX** (`mtplx` 1.0.4, installed) | native MTP speculative decoding | **REFUSE (hardware-gated)** | its own `mtplx hardware` on this box: `M5 TensorOps eligible: false`, `hardware acceleration confirmed: false`. The 2–3× figures are from an **M5 Pro** receipt |
| 12 | **splash** (`incoai`) | fused Metal kernels + per-model draft, "built around the model" | **REJECT** | M3+ gate; single-model drafts. Recorded 2026-09-22, not overturned |
| 13 | **turbo-fieldfare** (`drumih`) | Gemma-4-26B-A4B single-model engine with SSD paging | **REJECT as an engine / REFERENCE as an experiment log** | one model; its SSD-paging value proposition is the D2460 thrash anti-pattern on 64 GB |
| 14 | **mlx-dspark** | speculative-draft engine | **REJECT (measured net loss on M1)** | a draft that costs more than it saves on this silicon is a negative, not a WATCH |
| 15 | **CIDER** | carried from `feed.opml` prior verdicts | **WATCH (no device receipt)** | named in our own feed census with no measurement; it stays a name until a fixture speaks |
| 16 | **AngelSpec / DFlash / DSpark / EAGLE-3** | speculative-decoding family (drafters + heads) | **REFERENCE (technique) / REJECT (as this host's engine)** | each requires a model-matched draft, and every draft path measured here (MTP, dspark) is M5/M3-gated or a net loss. EAGLE-3 is the technique worth borrowing if a draft ever lands |
| 17 | **mlx-serve** (`ddalcu`) | MLX server, no-batching claims | **WATCH** | a weaker arm of a class that just measured at parity |
| 18 | **SwiftLM** (`SharpAI`) | Swift MLX runtime with SSD streaming | **WATCH** | its bet on SSD streaming is the same D2460 thrash anti-pattern on a 64 GB host |
| 19 | **qwisp** (`penta2himajin`) | Qwen3.6-35B-A3B specialist server | **WATCH (unvetted, 17★)** | too young to price; recorded so the topic is mined to its relevant set (D-3161) |
| 20 | **paddock** (`truespar`) | Rust inference server | **WATCH** | same class as 17–19 |
| 21 | **TinyChatEngine** | MIT edge runtime, weight-only quantized kernels | **WATCH** | aimed at phone-class budgets; nothing it offers that the incumbent lacks at 64 GB |
| 22 | **LiteRT-LM** | Google edge LM runtime | **WATCH** | no Metal/MLX path proven on this host; would need its own artifact conversion |
| 23 | **Recursive `rec`** (Flint's engine) | claims 1.4–2.6× llama.cpp, hardware-gated | **REFUSE** | the card requires one B300/H200 per replica and the SGLang kit; the grammar path is not available in `mlx-lm`/oMLX |
| 24 | **exo · ramalama · MLC-LLM · llamafile · TensorRT-LLM · Apple Foundation Models** | cluster orchestration / container packaging / compiler stack / single-file bundle / NVIDIA-only / system model | **NOT EXAMINED (reason named)** | exo and ramalama are *packaging and orchestration*, not a decode path — they would run one of the runtimes above; MLC-LLM needs its own compiled artifacts and has no measured Metal path here; llamafile ships llama.cpp; TensorRT-LLM is NVIDIA-only (nothing on this host); Apple Foundation Models exposes only the system model, not our weights — refusing it is C2/C4, not performance |

**Not one row in this table is a live speed hypothesis.** That is the point of the census: the set is *finite and
closed* until a new number appears, and no member of it can be re-proposed from memory.

---

## 3. The three axes that ARE still engine-dependent — and the instrument for each

An engine is worth examining only if it attacks one of these. Each has a named instrument, so none of them
requires an opinion.

| axis | why it is still open | instrument | what would close it |
|---|---|---|---|
| **A. prefix reuse across a growing turn** (R-32) | both runtimes pay it; the loss from 8k→26k is 39.2 % decode / 36.2 % prefill and the KV width cannot buy it back (D-3281) | a MULTI-TURN fixture (turn N at context N), not a cold prompt — the existing harness is cold-prompt only and would produce a false negative | a per-turn latency curve, cache-on vs cache-off, on ONE engine |
| **B. MoE expert scatter** | the 3B-active MoE reaches 31–38 % of the measured 323.4 GB/s while the dense 27B reaches 76 %. Either sparse gather is the floor, or ~2× is being left | the same fixture at concurrency 1 vs >1 (batching changes the gather), plus a `top-k` sweep | a bytes-per-token ceiling test: if batching does not move it, the floor is the model, not the runtime |
| **C. the embeddings home** | the pipeline's vector contract runs on a runtime that is a wrapper around another runtime we already have installed | a fixed-text identity probe (this session) | **CLOSED TODAY** — see §4 |

**Axes A and B are the same experiment**, and both are already declared (R-32 → T-314). **Axis C is closed.**

---

## 4. The Ollama verdict — measured, and it is not the verdict I expected

### 4.1 What Ollama actually is here (read from the process table, not from a README)
`Ollama.app` serves :11434 and spawns **`llama-server`** as a child for the loaded model. So on this host Ollama is
a model-store + supervisor + OpenAI shim **around llama.cpp** — and homebrew `llama.cpp 9430` is already installed.
Two runtimes, one of them a wrapper.

### 4.2 The hypothesis I formed first — and the measurement that killed it
`pipeline/embeddings.py` sends `dimensions: 512` (D2551 "native MRL head"), which looked like a capability
llama.cpp lacks. So the first hypothesis was: *Ollama is load-bearing, keep it*.

**Refuted on the same bytes** (`temp/probe_embedding_identity.py`): Ollama's 512-d MRL head and the first 512
dimensions of its own 1024-d vector are the **same function** — cosine **1.000000** on all 8 texts, top-1
neighbour agreement **8/8**. The MRL preference is real but the *provider* is irrelevant; truncation is equivalent.

### 4.3 The swap, measured twice (the first attempt failed for a reason worth keeping)
| arm | pooling | dim | cosine vs Ollama | top-1 | verdict |
|---|---|---|---|---|---|
| llama.cpp 9430, default | `mean` | 1024 | **0.7275** | **2/8** | **NOT legal** — a silently DIFFERENT embedding space |
| llama.cpp 9430, `--pooling cls` | `cls` | 1024 | **1.000000** | **8/8** | **legal**, with the 512-d projection equal to the store's head |

Receipts: `governance/embedding_identity_receipt_T320.json`, `governance/embedding_identity_pooling_T320.json`.
Weights identical by construction: llama.cpp was pointed at the **GGUF blob Ollama itself loads**
(`sha256:daec91ff…`, 1,157,671,200 bytes, magic `GGUF`).

> **THE TRAP, recorded (D-3038).** llama.cpp's **default pooling is `mean`**, and bge-m3 needs **`cls`**. A swap done
> without that flag produces plausible-looking vectors that are a *different* embedding space — cosine 0.73, five
> of eight nearest neighbours changed — and **nothing in the pipeline would fail**: S1.5 would cluster slightly
> differently and S6 would store vectors written under a function nothing names. This is the BUG-1149 shape
> (a number living in a writer instead of in config) applied to an inference flag. Any such flag must be declared
> in `config/engine.yaml`, never typed into a launch script.

### 4.4 The verdict
**Ollama is removable with ZERO semantic change — and it should NOT be removed yet.** It goes when, and only
when, three things exist (this is the gate, not a wish):
1. a **declared** embeddings home: a `llama-server --embeddings --pooling cls` lane in `config/engine.yaml`, with the
   GGUF moved out of `~/.ollama/models/blobs/` into a declared model directory (sha256 receipted), and the
   `--pooling cls` value read from config rather than typed;
2. **boot survival** for that lane — BUG-802's shape ("the $0 engine does not survive a reboot") must not be
   re-created for embeddings;
3. a **live re-verify**: recompute N stored `vec_fbs` rows through the new lane and compare to the stored vectors
   (cosine ≥ 0.9999). Receipts 4.2/4.3 prove the functions match on 8 texts; this proves the *pipeline path* does.

**What it buys when it lands:** one fewer runtime and supervisor, one fewer upgrade surface, ~5.9 GB of model store
(`bge-m3` 1.2 GB + `qwen3-embedding` 4.7 GB — the latter has **no consumer found in this session** and is dead
weight until one is named), and one 12-month-old dependency removed from the sovereign path (C2/C23).
**What it does not buy:** speed. This is a simplification, not a performance change, and it must not be sold as one.

---

## 5. What would reopen the engine axis (the only admissible triggers)

1. **A prefix-reuse differential** on axes A/B (§3) — a measured per-turn latency win that the incumbent cannot
   match by configuration. This is the ONLY live engine hypothesis on this hardware.
2. **An upstream capability the incumbent lacks and we NEED** — named, not gestured: a hardware feature (M5
   TensorOps, ANE), or a control (`--enable-prefix-cache` semantics, paged KV at >1 concurrent, grammar-constrained
   decoding — `xgrammar` is ABSENT here and is register row #1).
3. **A device change.** Every refusal above (MTPLX, splash, dspark, `rec`) is gated on **silicon**, so the
   refusals are conditional on M1 Max, not eternal. A new box re-opens the set; that is a re-read, not a re-argument.
4. **A measured regression in the incumbent** (a version bump that costs throughput or a model it can no longer load).

Anything else — "another runtime might be ~2×" — is closed by three receipts and stays closed (D-3038).

---

## 6. Recorded negatives (so no future session re-pays for them)

- **NOT** worth examining for speed: any further MLX server (class measured at parity), any GGUF stack (measured
  loss on dense), any draft/speculative engine (M3/M5-gated), any packaging layer (exo/ramalama/llamafile).
- **NOT** a lever: a narrower KV cache — it is a memory trade, and the loop pays the time (D-3281).
- **NOT** a second engine for "resilience": a second server is a second failure surface (C23 is served by a
  protocol behind `config/engine.yaml`, which already exists, not by running two servers).
- **NOT** true: that Ollama is required for 512-d bge-m3. Measured false (§4.2); the flag is what matters (§4.3).
- **NOT** examined, and labelled as such: MLC-LLM, exo, ramalama, llamafile, TensorRT-LLM, Apple Foundation Models.
  A future sweep may price them; none has a Metal path or a role this OS needs today.
