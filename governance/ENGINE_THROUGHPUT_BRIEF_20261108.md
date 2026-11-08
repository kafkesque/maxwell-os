# Inference engine: KV cache, prefill/decode, and multi-agent throughput — which engine for which scenario

**2026-11-08 · Maxwell OS · written for decision-making, not for reading around.** Every row says how it is
known. `MEASURED` = a number taken on this machine today; `SOURCE` = a claim read from a named source and
NOT re-measured here; `INFERENCE` = a conclusion drawn from the two, whose reach is exactly its premises
(D-3273: a verdict names its instrument).

---

## 0. The one number that changes how we plan

**MEASURED 2026-11-08, 20:40 local** — the running oMLX server (pid 38506, `http://127.0.0.1:11435`,
`gpt-oss-20b-MXFP4-Q8`, temp 0.0, `max_tokens=48`, warm-up discarded):

| concurrency | wall time | ratio to a single request |
|---|---|---|
| 1 | 1.22 s | 1.00x |
| 4 | 4.74 s | **3.88x** |
| 8 | 8.82 s / 8.44 s | **7.23x / 6.91x** |

A perfectly batched engine lands near 1.0x at low concurrency (requests share the same forward passes); a
fully serialised engine lands at N. **Our engine lands at N.** Per-request times (4.57–4.73 s for work that
takes 1.22 s alone) show every request paid the queue, not just the last one.

**Consequence, and it is arithmetic rather than opinion:** parallel delegation on this engine buys **latency
and isolation, never throughput**. `engine.fanout.max_parallel = 3` is still a correct cap — it is not a
speedup lever, and any plan that assumes "4 agents at once = 4x the work" is wrong here by ~3.9x. Recorded
against BUG-803 / T-140.

---

## 1. What actually decides speed, in order of size

1. **Memory bandwidth** (decode, batch 1). Each generated token streams the weights once. On a Mac this is
   the whole game: decode tok/s ≈ bandwidth ÷ active-parameter bytes. This is why a 4-bit 30B-A3B
   (3B active) beats a dense 27B at 8-bit, and why quantisation choice moves decode more than engine choice.
2. **Batching** (multi-agent). Continuous batching lets N requests share ONE weight read. It is the only
   lever that multiplies aggregate throughput, and it is a *scheduler* feature, not a model feature.
3. **Prefill / prompt processing.** Compute-bound (matmul), not bandwidth-bound. Long prompts, RAG context
   and re-priming a 164 s cold prefill (BUG-1158) live here. **KV/prefix caching** is what turns a repeated
   8k-token system prompt from a cost into a memory hit.
4. **KV cache management.** PagedAttention (vLLM) and RadixAttention (SGLang) exist to stop the cache from
   wasting memory to fragmentation and to share prefixes across requests. They matter when context is long
   AND concurrency is high. At batch 1 they buy almost nothing.

So: **KV-cache smartness is a throughput feature; bandwidth is a latency feature.** Optimising the wrong one
for the workload is the classic waste.

---

## 2. The landscape, honestly separated by platform

| engine | platform | KV cache / prefill | decode (batch 1) | multi-agent throughput | best for |
|---|---|---|---|---|---|
| **MLX** (`mlx-lm`, LM Studio MLX engine, Ollama's MLX runner) | Apple Silicon only | in-memory KV per request; prompt cache exists but its reuse across turns is engine-specific; **no PagedAttention** | usually the fastest at batch 1 on Apple Silicon for the same weights | **the differentiator**: LM Studio's MLX engine batches (`SOURCE`, video ch. 2), Ollama's new MLX runner serialises one request at a time regardless of `OLLAMA_NUM_PARALLEL` (`SOURCE`, video, citing GitHub issue 17280) — **and our own oMLX measures 3.88x, i.e. serial** | single-stream speed + fan-out, IF the engine batches |
| **llama.cpp / GGUF** | Metal, CUDA, Vulkan, CPU | explicit **prompt-cache state save/restore**, per-slot KV, `-np` slots; GBNF grammar-constrained decoding | competitive, more quant formats (k-quants, i-quants) | slots are parallel *processes-worth* of KV memory, not batched compute — throughput rises with memory, not with batching | long-context reuse, structured/JSON output, portability, memory-constrained machines |
| **vLLM** | NVIDIA CUDA / ROCm / TPU (**no Metal**) | **PagedAttention**, continuous batching, prefix caching | not its selling point | **the reference for multi-agent throughput** | serving many agents at once on a GPU box |
| **SGLang** | NVIDIA CUDA (**no Metal**) | **RadixAttention** (prefix tree shared across requests), continuous batching; strong structured-output (compressed FSM) | not its selling point | the strongest *prefix-heavy* fan-out (agents sharing one long system prompt/RAG block) | agent fleets with a shared context |
| **TensorRT-LLM** | NVIDIA only | paged KV, in-flight batching, FP8/FP4 kernels | fastest per-GPU when the model is compiled for it | excellent | a fixed model, a fixed GPU, max tokens/s, engineering budget to spare |

**The honest line for us:** vLLM, SGLang and TensorRT-LLM do not run on Apple Silicon. On this machine the
only real choice is **MLX vs llama.cpp**, and the choice is decided by *batching*, not by brand.

---

## 3. Which engine for which scenario (Maxwell OS specific)

| scenario | engine | why |
|---|---|---|
| One long pipeline job, sequential stages (S1→S2→S4) | **current oMLX / MLX** | nothing to batch; bandwidth governs; keep it |
| Second-turn / repeated system prompt (R5 reviewer, adjudicator, agent loop) | **llama.cpp with prompt-cache restore**, or an engine with prefix reuse | a prefill that is recomputed is pure waste; measured cold re-prefill here is 164 s (BUG-1158) |
| **Fan-out (delegates, adjudication panels, per-document extraction)** | **an engine that BATCHES**, i.e. LM Studio's MLX engine, or mlx-lm's batch API, or vLLM/SGLang on a GPU | this is where our measured 3.88x lives. Until the engine batches, `max_parallel` is a queue depth |
| Grammar/JSON-shaped output (BUG-1343 remedy 3, extraction schemas) | **llama.cpp GBNF** | closes the *shape* at the sampler; no retry loop, no post-hoc repair |
| Speculative decoding (draft model) | Ollama's MLX path or mlx-lm draft models | ~2x on single-stream writing for some families (`SOURCE`, video); irrelevant to throughput |
| Many agents, long shared context | SGLang (if a GPU ever appears) | RadixAttention shares the prefix tree across requests |

---

## 4. What this brief does NOT claim

* It does not say another engine is faster on this machine — that would need a device-matched receipt on
  the same model and the same prompts in the same sitting.
* It does not rank brands. The video's headline (LM Studio ≈5.4x at 16 concurrent on an M5 Ultra) is a
  `SOURCE` reading on different hardware; our 3.88x at 4 concurrent on an M-series machine is the number we
  own.
* It does not touch model quality. Engine choice changes *when* tokens arrive, never *which* tokens.

---

## 5. The next instrument (not built; the shape is what matters)

`config/engine.yaml` declares the pool's SIZE but not its **batching mode**, so "serial" lives as a sentence
in a task's evidence instead of a declared, controlled fact.

1. **Declare** `engine.batching: serial | continuous` (C12 — the mode has one home, and a cap is read
   against it).
2. **Control**: one script that runs the 4-vs-1 ratio at the declared width and REDS if the mode and the
   measurement disagree. A cap sized for a serial engine becomes a *throttle* on a batching one, and a
   control is the only thing that catches that swap (BUG-492: a limit nobody re-measures outlives its reason).
3. **Only then** decide whether to move fan-out to a batching engine — the decision is worth one afternoon
   of measurement, and it is the difference between "3 parallel agents" and "3 queued agents".

*Source for the `SOURCE` rows: "I Tested Local AI on My Mac Studio So You Don't Have To" (Kai), which
measures Ollama vs LM Studio on an M5 Ultra Mac Studio and names GitHub issue 17280 for the serial MLX
runner. Treated as a hypothesis about *engines in general* and as a prompt to measure *ours* — which we
then did.*

---

## 6. Addendum, 2026-11-08 (second sitting): "isn't Ollama or LM Studio better than oMLX or llama.cpp at *anything*?"

Asked directly by the owner, so answered engine by engine rather than by scenario. First, what is actually on
this machine — a comparison that does not start from the installed inventory is a comparison of brochures:

| engine | installed | version | what it can be measured on | status |
|---|---|---|---|---|
| **oMLX** | yes | pid 38506, :11435 | 14 registered models, 2 resident | the incumbent; the numbers in §0 are its numbers |
| **llama.cpp** | as a library, not a server | bundled inside oMLX/MLX toolchain | nothing standalone | no `llama-server` on PATH to measure |
| **Ollama** | yes | **0.40.15** | **only 2 embedding models** (`qwen3-embedding`, `bge-m3`) | ≥0.40.0, so it ships the MLX runner — but there is no LLM pulled, and pulling one is a multi-GB download that has to be justified before it is spent |
| **LM Studio** | **NO** | — | nothing | `/Applications/LM Studio.app` does not exist here |

**So the honest answer is bounded by the inventory: two of the four cannot be measured on this machine today.**
What can be said without pretending otherwise:

**Ollama — better at nothing we need.** Since 0.40 it runs supported models on the *same* substrate (MLX), so
it is not a different engine with different arithmetic; it is the same arithmetic behind a different scheduler
and a model registry. Its scheduler is the problem: SOURCE — GitHub issue 17280, Ollama's MLX runner processes
requests **one at a time regardless of `OLLAMA_NUM_PARALLEL`**. That is precisely the behaviour §0 measured on
oMLX. Moving would trade one serial queue for another and add a model re-download. **No case.**

**LM Studio — better at exactly one thing, and it is the thing we deliberately do not do.** SOURCE — LM
Studio's MLX engine has batched parallel requests since 0.4.2 and measured ≈5.4x at 16 concurrent on an M5
Ultra. That is the only real aggregate-throughput lever in §1 and LM Studio is the only one of these four that
demonstrably pulls it on Apple Silicon. But: (a) it is not installed, so the claim is a source claim at 16-wide
concurrency on *different hardware*; (b) Maxwell OS caps fan-out at 3 (T-140), where a batching engine's
advantage is small and the measured serial queue is already the binding constraint; (c) adopting it means a new
install, a new model store and a new set of served paths to re-verify — real future tax for a workload we do not
run. **WATCH, not adopt.** The trigger that would change this is a sitting that genuinely needs >8 concurrent
agent calls.

**llama.cpp — better at two specific jobs, and both of them are ours.** This is the one real finding of the
addendum, and it is narrow on purpose:
1. **Prompt-cache state save/restore.** llama.cpp can persist the KV/prefix state and restore it, so a *repeated
   long system prompt* skips re-prefill. That is BUG-1158 exactly: our cold re-prefill was **164 s**, and oMLX
   destroys its KV cache on the TTL unload (`TTL expired … idle 301s > ttl 300s`, then 26,112 of 37,265 tokens
   had to be prefilled again before the transport wall cancelled the call). The R5 reviewer and the adjudicator
   paths both re-send a long fixed system prompt. **llama.cpp is the right tool for those two paths** — as a
   sidecar with its own declared reach, not as a replacement engine.
2. **GBNF grammar-constrained decoding.** llama.cpp enforces an output grammar at the sampler, so a JSON shape is
   guaranteed rather than hoped for. This is BUG-1343 remedy 3, and the reason it is a *partial* remedy is worth
   restating: a grammar closes the SHAPE and not the ROUTE — a perfectly-shaped wrong answer is still wrong.

**What this does not change:** the §0 conclusion. Neither Ollama nor LM Studio nor a llama.cpp sidecar makes
parallel delegation buy throughput on this machine today; the only lever that does is a batching engine at
≥8 concurrent, and we do not have that workload. The next instrument stays what §5 says: declare
`engine.batching: serial | continuous` and add ONE control that runs the 4-vs-1 ratio at the declared width and
REDS when the mode and the measurement disagree. **A cap sized for a serial engine is a throttle on a batching
one** (BUG-492), and today the declaration does not exist, which is why the cap is still a guess.

