# LOCAL-BRAIN CAPABILITY LADDER — 2026-10-31

> **The owner's question.** What does it take to run a brain on THIS box at "Opus-5-or-better" accuracy,
> efficiency and slop-proof reliability with **no cloud API at all**, how far are we, and which layer must catch
> up first?
>
> **Method (D-3109 / D-3161).** Every number in the *OUR* column is MEASURED on this host and names the
> instrument that took it. Every number in a *reference* column is CLAIMED by the source named beside it and is
> labelled **CLAIMED** — a vendor or aggregator figure is a hypothesis until a device-matched receipt exists
> (D-3036). No claim here is promoted to evidence by repetition.

---

## 1. What "frontier quality" actually decomposes into

A frontier brain's advantage is not one number. On the task classes this OS runs (agentic repo work, extraction,
classification, planning, review) it decomposes into seven quantities, and they are **separately purchasable**:

| # | quantity | who has it | can a layer substitute? |
|---|---|---|---|
| Q1 | per-step reasoning quality | frontier weights | **NO** — only a smaller task can |
| Q2 | long-horizon reliability (compounding) | frontier weights + harness | **YES** — decomposition + verification |
| Q3 | calibration / knowing when to abstain | frontier weights | **PARTLY** — a gate can refuse for it |
| Q4 | instruction + format adherence | frontier weights | **YES** — deterministic validation + repair |
| Q5 | tool-call robustness | frontier weights + structured decoding | **PARTLY** — see L2 gap |
| Q6 | context handling (long prompt, no lost-middle) | frontier weights | **PARTLY** — retrieval + prefix discipline |
| Q7 | world knowledge | frontier weights | **YES, and this is the cheapest win** — externalise it |

The literature says the compensating layers are worth **10-25 points** (CLAIMED: harness-only change moved
Terminal-Bench 2 pass@1 69.7 → 77.0 on one model; up to ~15 points of scaffold-only variation on SWE-bench
Verified; best-of-16 test-time scaling 53.9 → 65.8; a hybrid execution + model verifier 42-43 → 51). The model
gap between a 3B-active 35B MoE and a frontier-class model is **larger than 25 points on agentic tasks**. That
arithmetic, not opinion, is why the plan below is *bounded-task parity*, never "a frontier model on this desk".

**The one-line thesis.** Reliability ≠ capability. A 90%-per-step brain with every error **detected and bounded**
is shippable; a 97%-per-step brain with silent errors is not. Maxwell's governance layer is therefore not a
substitute for capability — it is the **error-containment layer that makes a weaker brain usable**, and it is
already this OS's genuine differentiator.

---

## 2. The parity table (measured vs claimed, side by side)

| capability | best reference (CLAIMED) | its runtime+quant | OUR measured | our runtime+quant | delta | what would close it |
|---|---|---|---|---|---|---|
| top open-weight agentic model size | Kimi K3 2.8T MoE; DeepSeek-V4-Pro 1.6T/49B active; Qwen3.5 397B/17B | server-class, ≥8×H100 | **Qwen3.6-35B-A3B-6bit** (35B/3B active) | MLX 6-bit, 27.1 GiB, oMLX 0.7.3rc1 | ~45× fewer total params; ~16× fewer active | **hardware**, not software: a 400B-class MoE at 4-bit + 32k ctx needs ~220 GB unified memory (this box: 54 GiB effective cap) |
| decode rate | vendor figures 50-200 tok/s on H-class GPUs (CLAIMED) | — | **54.73** tok/s (oQ4e), 49.42 (6bit), 40.47 (gpt-oss-20b), 80.77 (MiniCPM5-2B) | MLX 4-6 bit, cold prompt, single-flight | not the binding constraint for a brain | nothing to close; decode is adequate — the *prefill* leg is the cost (below) |
| prefill / long-context turn | frontier TTFT ~1-5 s at 100k (CLAIMED, unverifiable here) | — | 417.75 (6bit) · 350.81 (oQ4e) · 281.65 (Qwen3-Coder) · 275.88 (gpt-oss) · **48.14 (Qwen3.8-27B-MTP4)** tok/s | same | **26k-token cold turn = 63 s best case**; 27B dense = 612 s (D-3199) | **prefix caching**: MEASURED 25.01× (cold 6.90 s → warm 0.16-0.39 s, R-12). The lever is context discipline, not a faster model |
| tool-call robustness | frontier + grammar-constrained decoding | — | **4/8** served models pass the T-199 4-fixture battery; 1/8 incapable (BUG-053 shape); constrained decoding REFUTED on this stack (D-2753: xgrammar breaks gpt-oss Harmony) | oMLX has no grammar path | a malformed tool call is a *hard* failure, not a partial credit | validate-and-repair loop (cheap, unbuilt) + a loop-battery gate per role (D-3198) |
| long-context reasoning | frontier 200k+ attention | — | lc_reasoning_16k: gpt-oss **6/6 = 1.0**; gemma-4-E4B and Qwen3-Coder **0.0** (BUG-832) | served, 16k fixture | binary pass/fail, no gradient | a 32k and 131k fixture so the axis has resolution |
| code generation | SWE-bench Verified ~93 (CLAIMED, and the benchmark was RETIRED in Feb 2026 for 59.4% flawed items) | — | no SWE-style fixture exists here; `plan_quality` 0.9167 (n=24) is a *narrow* gate | local fixture | **not comparable** — different instruments | the brain gate (§5 P3); do not quote a cross-instrument delta |
| memory / continual learning | MemoryBench, LongMemEval, MemoryAgentBench (2025-2026 literature) | — | registers only (decisions/bugs/tasks); **no episodic memory layer** | — | a correction this OS records is not *retrieved* when the same shape recurs | P6: write-policy memory + failure→fixture loop |
| compound reliability | METR 50% time horizon doubling ~every 7 months (CLAIMED; frontier ≈ 50 min in 2025, ≈ 4.8 h claimed for 2026) | — | **no local time-horizon reading exists**; per-step error is unmeasured for any role | — | unknown → unmanageable | a step-level reliability fixture per role (P3) |

---

## 3. The layer audit — where the gap actually is

**L0 · Serving runtime.** MEASURED `323.4 GB/s` streaming bandwidth; calibrated `decode_efficiency 0.38`. A
first-order efficiency fact that decides model *class*: the dense `Qwen3.8-27B-MLX-4bit` reads its weights
sequentially and reaches **247 GB/s effective (76% of measured bandwidth)**, while a 3B-active MoE reaches only
**101 GB/s (oQ4e) / 122 GB/s (6bit) — 31-38%** — because 8 scattered expert blocks per token destroy burst
locality. **Consequence: at equal memory, a dense model is ~2-3× faster per token and carries fewer parameters.**
Gap: no runtime A/B (llama.cpp/Ollama already installed, `v0.40.11`), no speculative decoding beyond MTP (which
is MEASURED neutral at ~1.00×, D-293), no grammar path.
**Closing act:** a same-artifact cross-runtime decode+prefill A/B (cheap, one afternoon, R-22).

**L1 · Model.** Capped by hardware: with the owner's 54 GiB effective residency cap the largest hostable
intelligence is a 35B/3B-active MoE at 6-bit or a ~27B dense at 4-bit with 32k ctx. A frontier-class open model
(1.6T/49B) needs ~800 GB. **This gap is physical and no software layer closes it.** It is closed by (a) buying
memory, or (b) never asking the brain to do long tasks undecomposed.

**L2 · Harness / loop.** Maxwell has recipes, bounded loops, per-role routing and witness-attested turns
(D-3204). Missing: a **task→role router with a measured latency budget per task class**, a **validated tool-call
path** (validate + repair on malformed calls), and **parallel worker orchestration** (D-3198: four models proven
as parallel workers, *no* qualified orchestrator). This layer is worth 10-25 claimed points and is the single
cheapest quality purchase available.

**L3 · Verification.** The strongest layer this OS has: R5 cross-lineage reviewer with a MEASURED operating point
(gpt-oss-20b acc 0.9167, false-approve 0.0000; gemma REFUSED at 0.1250 false-approve), a DeBERTa NLI verifier
(fail-closed), seven deterministic pre-commit rails, and D-3273's discipline about what a verdict may claim.
Missing: verification **inside** the loop (per step, not only per file), execution-based verifiers for non-code
tasks, and a **rubric verifier** for work that has no test (CLAIMED: rubrics beat test-based baselines under
best-of-16).

**L4 · Knowledge / retrieval.** sqlite-vec + bge-m3 + cluster-before-extract, with a fail-closed S5. Missing: an
**end-to-end resolve-rate** benchmark (recall has been optimised; correctness-under-budget has not), hybrid
lexical+vector (+graph) evaluated on this corpus (R-04/R-05/R-06 are registered and *unbenchmarked*), and the
"**resolve, don't recall**" doctrine enforced as a rule (D-3109 is the principle; the enforcement is new).
This is where a small model most cheaply matches a big one: a local model **with** the right 2k tokens of
retrieved context beats a frontier model **without** it.

**L5 · Memory.** Registers are durable *declarative* memory; there is no *episodic* memory and no retrieval over
it. The 988-bug register is the most valuable training/eval asset this project owns and nothing reads it back
when a new task arrives. **Closing act:** failure→fixture conversion (P6) — the cheapest self-improvement loop
that exists, and it needs no fine-tuning.

**L6 · Governance / safety.** Already stronger than most production stacks: append-only registers, one writer per
document, seven rails, receipted acts, `--write` refusals that name a reachable remedy (D-3273 clause 3).
Missing: a **sandbox/execution boundary** for generated code (runs are trusted today) and a **blast-radius
declaration** per act (the deepseek-stack pattern, R-17).

**L7 · Self-improvement.** No fine-tuning pipeline; no per-role regression harness beyond `plan_quality`; no
prompt-optimisation loop. The literature's rule of thumb is the right one: **fine-tune against a DIAGNOSED
failure, never by default**. That diagnosis does not exist yet (P3), which is precisely why P3 comes first.

---

## 4. How far are we — three distances, stated as numbers

1. **Model-class distance (hardware):** 54 GiB usable vs ~800 GB for a frontier-class open model = **~15×**. For
   a 400B-class MoE at 4-bit with 32k ctx (~220 GB) = **~4×**. *Not closeable in software.*
2. **Serving distance:** the prefill leg is 5-15× slower than an interactive budget (26k cold turn: 63 s at
   best, 612 s on the 27B dense). *Closeable to ~1× on WARM turns only*, via prefix stability (MEASURED 25×),
   which is a context-discipline problem, not a hardware one.
3. **Task-composition distance:** currently unmeasured, because no fixture measures success rate at a fixed
   budget per task class. This is the distance that decides whether "usable locally" is true, and it is the only
   one we can shrink this month.

**Conclusion.** "Opus-5-class on this desk" is **not achievable**, and pretending otherwise would be the exact
slop this OS rejects (D-3038 records the refusal). What IS achievable, and what the ladder targets, is
**bounded-task parity**: for task classes that are *decomposed*, *register-grounded*, *verified by a
deterministic instrument*, and *budgeted*, a local brain meets the same pass bar as a frontier model on **that
class**, and **refuses** the rest. The metric is therefore three numbers per task class — **success at fixed
budget, refusal rate, false-approve rate** — never a single "quality" score.

---

## 5. Priority ladder (consequential order — each step makes the next measurable)

| # | step | why it is at this position | evidence it produces |
|---|---|---|---|
| **P1** | **Make the seat layer trustworthy** — BUG-1142 ✅ (quiet-sample provenance + dedupe + write gate), BUG-1144(a) (a fixture the model actually answers), C-42 (no PROVISIONAL_CEILING) | every routing decision downstream is noise until the numbers that seat a model are stable and renewable | identical seat across a load; a receipt per candidate with `generation_tokens` attested |
| **P2** | **Give the brain role an objective that matches the act** — turn latency at class context + a quality gate, not `decode_tps` on a 2k prompt | MEASURED: the resolver ranks on a 2k-prompt decode rate while the role's real cost is 26k prefill (Qwen3.8-27B wins decode-per-parameter and bills 612 s) | a seat that cannot be won by the wrong quantity |
| **P3** | **Build THE BRAIN GATE** — N tasks × M roles, deterministic grading, fixed budget, refusal as a first-class output | nothing above can be judged without it; it converts every later change from opinion to receipt | per-class success / refusal / false-approve |
| **P4** | **Verification inside the loop** — validate+repair tool calls, deterministic step checks, rubric verifier for non-code, a declared stop rule (best-of-4, not best-of-∞; the literature plateaus ~16) | the layer worth 10-25 claimed points, and the one this OS can build uniquely well | per-step verdicts, not just per-file |
| **P5** | **Retrieval resolve-rate** — hybrid lexical+vector benchmarked end-to-end on this corpus; "resolve, don't recall" enforced | the cheapest route to matching a bigger model's knowledge | resolve-rate at fixed budget, tokens-in |
| **P6** | **Memory + failure→fixture loop** — episodic memory with a write policy; every closed bug becomes a test | makes learning cumulative without fine-tuning; the register is already the raw material | fixtures produced per week, regressions caught |
| **P7** | **Orchestration** — a qualified orchestrator over proven parallel workers (D-3198's named blocker) | multiplies throughput, not quality; only worth it once P3 grades the output | wall-clock per completed graded task |
| **P8** | **Hardware decision** — name the threshold (≥128 GB unified memory for a 200-400B MoE at 4-bit, 32k ctx) and price it as a capital decision | the ONLY path to model-class parity; everything else is compensation | a price, not a promise |

---

## 6. What this document explicitly does NOT claim (recorded negatives, D-3038)

- **NOT claimed:** any local model on this box reaches frontier per-step quality. No fixture here measures that,
  and the model-class distance is ~15× in memory.
- **NOT claimed:** "better scaffolding closes the gap". Scaffolding is worth 10-25 CLAIMED points; the gap is
  wider. It converts a 90% brain into a shippable one, not into a frontier one.
- **NOT claimed:** benchmark numbers from vendors or aggregators. SWE-bench Verified was retired in Feb 2026
  (59.4% of 138 hard items flawed, CLAIMED); its successor was audited and re-ran 59-63 across very different
  models once leakage was closed (CLAIMED). Cross-instrument deltas are not evidence.
- **NOT claimed:** that more tokens fix reliability. Best-of-k plateaus around k≈16 and extra iterations can
  break a correct answer (CLAIMED). The lever is verification quality, not sample count.
- **NOT claimed:** that a bigger local model fixes tool calls. 4/8 served models pass the loop battery at their
  current size; the failure mode is instruction-following under schema, which is a harness-validated property.

---

## 7. Receipts for the OUR column

- `governance/calibration_receipts.jsonl` — decode/prefill per model with `conditions` (single-flight, actual
  generated tokens, cached tokens) — BUG-1143's fix.
- `governance/ceiling_readings.jsonl` — ceiling with `quiet/measuring/loading/moving` provenance — BUG-1142's fix.
- `config/hardware_profile.yaml#predict` — MEASURED streaming bandwidth 323.4 GB/s (2026-10-27) and the 0.38
  efficiency anchor; the dense-vs-MoE effective-bandwidth figures in §3 are derived from it and the table above.
- `governance/evidence/LOOP_BATTERY_20261025.json` — 8 models × 4 fixtures, tool-call battery (D-3148).
- `governance/r5_review_gate.jsonl` + `governance/r5_reviews.jsonl` — the reviewer's measured operating point.
- `config/agent_context.yaml#measured_decode_20261015` — the declared class-context readings (D-3199: 612 s TTFT
  at 26k for the 27B dense).
- Literature (CLAIMED): `mdpgroup.com/en/blog/open-weight-coding-agents-in-2026-a-literature-guide/` (2026-10-20);
  Snell et al. arXiv **2408.03314** (test-time compute can beat parameter scaling); METR arXiv **2503.14499**
  (50% time horizon, ~7-month doubling); MemoryBench arXiv **2510.17281**; R2E-Gym / Agentic Rubrics / CWM as
  summarised in the guide.

---

## 8. THE COMPENSATION LEDGER — what a LAYER can buy that memory cannot

The owner's question is the right one: the weights are capped, so **where else can the missing capability be
bought?** The honest framing (D-3273) is that the gap decomposes into seven quantities (§1) and only **Q1
(per-step reasoning) is not purchasable at any layer**. Everything else is purchasable, and the price is
wall-clock and discipline, not dollars. The ledger below is ordered by **leverage per unit of risk**, and each
row states which quantity it buys, what the evidence class is, and which named step owns it.

### 8.1 The three arithmetic facts that decide the strategy (all MEASURED on this host)

| fact | reading | instrument | what it forces |
|---|---|---|---|
| **Prefill is the binding leg, not decode.** | 381–425 tok/s at a 2.1k prompt on the 3B-active MoE; 40–48 tok/s at 26–33k on the dense 27B; **612 s TTFT at 26k** | `governance/calibration_receipts.jsonl`, `gov/kv_working_set.jsonl`, D-3199 | a long-context turn must be made **rare and cacheable**, not made faster by a bigger model |
| **The portfolio does not co-reside.** | assigned weights **55.6 GiB** vs an admission soft target of **43.7 GiB**; the engine evicts between roles | `scripts/hardware_calibrate.py` RESIDENCY line, 2026-10-31T17:25 | **crossing roles pays a cold load** (measured 5.8–7.2 s small, 37.7 s at 27B). Seating is a *regime* decision (D-3276), not a preference |
| **Context is affordable in RAM but not in TIME.** | KV is **PAGED**: 0.29 GiB retained at 32,813 tokens over 3 clean points; the 8 GiB figure is a **cap**, not a per-token model | `gov/kv_working_set.jsonl`, `kv_reserve()` | 131k is not refused by memory — it is refused by *prefill seconds*. Do not model KV as a per-token cost (D-3196) |

### 8.2 The ledger

| # | lever | buys | evidence | price | owner |
|---|---|---|---|---|---|
| **1** | **Prefix-stability architecture** — append-only session context, cache-aligned prefixes, compaction at a declared boundary | **latency**: a warm turn measured 0.16–0.39 s against 6.90 s cold = **25.01x** | **MEASURED** (R-12, cached 2613/2616) | harness discipline; **no model cost** | **R-27 (ADOPT)** |
| **2** | **Regime-based seating** — short-prompt work to the 4-bit (20.6 GiB, 54.73 tok/s), long-prefill one-shot to the 6-bit (27.1 GiB, gate 0.9167) | **Q6 + Q2** at zero quality cost | **MEASURED** (D-3276) | landed | D-3276 |
| **3** | **Runtime A/B (R-22)** — llama.cpp/Ollama vs oMLX on ONE artifact, 8k/26k, decode+prefill+TTFT | **everything**: the serving layer is the only place a speed win is quality-free. The 3B-active MoE reaches **31–38%** of the measured 323.4 GB/s while the dense 27B reaches **76%** — if the runtime (not expert scatter) is the limiter, **~2x is on the table** | **MEASURED inputs, UNMEASURED conclusion** — DERIVED, not proven | **one afternoon, reversible, no quality risk** | **R-22 (BENCHMARK REQUIRED)** |
| **4** | **Verification inside the loop** — deterministic step checks, tool-call validate+repair, rubric verifier where no test exists | **Q2 + Q4 + Q5**: the layer that makes a 90%-per-step brain shippable | **CLAIMED 10–25 pts** (scaffold-only); OUR operating point exists only for review (**false_approve 0.0000 at acc 0.9167**) | build cost; no runtime cost | **P4 / R-23 / R-25** |
| **5** | **Refusal as a first-class output** — the gate refuses on the model's behalf | **Q3**: the closest purchasable analogue of "knows what it does not know" | **MEASURED anchor**: one gate with a *measured* operating point beats any unbounded model. A brain that answers everything is the slop | policy + one rail | **T-313** |
| **6** | **Retrieval resolve-rate ("resolve, don't recall")** | **Q7**: world knowledge without parameters — the cheapest points per GiB | **UNMEASURED end-to-end here**; the corpus + indexes exist | benchmark, then routing | **P5** |
| **7** | **Episodic memory + failure→fixture** | **Q2 compounding**: 988 logged bugs become retrievable precedent and regression tests | **UNBUILT** (R-26); blocked behind T-313 by design | build | **P6** |
| **8** | **Task decomposition into bounded classes** | the **composition gain**: no single model must be good at everything, because each class routes to its measured best | **MEASURED per class only where a fixture exists** (plan 0.9167, review 0.0000 false-approve, lc_reasoning 6/6, tool-calls 4/8) | the fixtures themselves | **T-313** |
| **9** | **Hardware** — ~128–220 GB unified for a 200–400B MoE at 4-bit, 32k ctx | **Q1**, the only lever that buys per-step reasoning | **CLAIMED** model sizes; OUR cap is 54 GiB (≈15x short of an ~800 GB frontier open model) | capital | **P8** |

### 8.3 What this refuses (recorded negatives, D-3038)

- **Q1 is not purchasable at any layer.** No configuration, prompt, or orchestrator turns a 3B-active brain into a
  frontier per-step reasoner. The compensation strategy is therefore not "be as smart" but **"avoid needing to
  be"**: decompose until every step is bounded, verify deterministically, and refuse the residue.
- **A bigger context is not a bigger brain.** Because KV is paged and prefill is linear, 131k buys *time cost*,
  not capability, on this box — and no receipt here covers a >33k turn on any current brain.
- **More samples are not more reliability.** Best-of-k plateaus ≈16 and can break a correct answer (CLAIMED).
- **A vendor's tokens/s is not evidence.** R-22 exists precisely because the only comparable number is one taken
  on THIS box with the same fixture, the same quant and the same context length (D-3121's obligation).

### 8.4 The layer this document had missed: L8 · judgment calibration

The ladder audits L0–L7 but the OS has **no instrument that scores its own advice**. Bugs get red loops, rails get
operating points, decisions get states — but a *recommendation with a quantitative prediction* ("this will cut the
turn 2x", "this seat will hold") is never scored against what happened. Without that, "local strategy at Opus
level" is **unfalsifiable**, which is the definition of slop this OS refuses.

- **Status:** NOT BUILT. Registered as **T-316** (SHOULD, not a prerequisite for P1–P7 unless a decision makes a
  numeric prediction).
- **The cheap shape:** a `predictions` ledger (decision id, prediction, quantity, due date, instrument) plus one
  checker that resolves each open prediction from a receipt and reports **hit rate and calibration**, not prose.
- **Why it belongs to the compensation strategy:** it is the only mechanism that tells us whether the layers in
  §8.2 are actually working *on our own work*, rather than only on fixtures.

### 8.5 Priced against the market — the one cell this ledger could not fill, and now can

D-3161's rule is that a research pass must name the **best measured implementation of the capability on comparable
hardware**, its runtime and its quant, and what THIS stack measures against it — and must say which cells are
measured and which are claimed. The ledger above was missing that row for the serving layer. Here it is.

| capability | reference implementation (CLAIMED) | its runtime + quant | its claimed rate | OUR rate (MEASURED) | our runtime + quant | delta | what would close it |
|---|---|---|---|---|---|---|---|
| 30B-class MoE decode | `waybarrios/vllm-mlx` (1.6k★, active): continuous batching, paged KV, **trie prefix cache**, SSD-tiered KV, `--enable-mtp`, **MoE top-k sweeps** | vLLM-style server, native MLX, **4-bit**, ~18 GB | **127.7 tok/s** (`Qwen3-30B-A3B-4bit`, README performance table) | **45.25 tok/s** median, n=6 (`Qwen3-Coder-30B-A3B-Instruct-MLX-4bit`, 16.0 GiB) | oMLX, MLX 4-bit, 2.1k cold prompt, single-flight | **2.82x** raw; **~1.7x after pricing the hardware** (see below) | **R-22**: one artifact, one fixture (`echo-v1`), 8k and 26k, decode **and** prefill **and** TTFT, on this box |

**How the 2.82x is priced (this is the part a vendor table never tells you).** The reference host is not named, and
the only current M-series part that plausibly posts 127.7 tok/s on a 30B-A3B 4-bit is a Max-tier part with roughly
**546 GB/s** of unified bandwidth. This host is an **M1 Max, 64 GB**, with **323.4 GB/s MEASURED**
(`config/hardware_profile.yaml#predict`). Bandwidth alone accounts for **546 / 323.4 = 1.69x**, which leaves
**~1.7x attributable to the serving layer** — and that residual is the whole of R-22's value, because a serving
layer is the only place a speed win costs **nothing** in quality.

**Why this is a claim and not a receipt (D-3036).** Four things differ between the two columns and none of them is
controlled: the machine, the prompt (ours is 2.1k tokens, theirs is unstated), the tokenizer's own accounting, and
the artifact (`Qwen3-Coder-30B-A3B` is a code-tuned sibling of `Qwen3-30B-A3B`, not the same weights). No cell in
the OUR column was taken under their conditions and no cell in theirs was taken under ours. **The honest statement
is: there is a ~1.7x residual with a named, cheap, reversible test — not that we are leaving 1.7x on the table.**

**What the candidate would also fix, if it measures out.** Two of this sitting's defects are *concurrency* defects
that a continuous-batching server would make structurally impossible rather than merely refused:
`measure_prefill`'s single-flight lock exists because two overlapping probes made the engine attribute a
neighbour's work to this request's generation bucket (BUG-1143 limb a, 13.8 tok/s read for a 54.73 tok/s
artifact). A batched server reports per-request counters by construction.

**What it would NOT fix.** Nothing about Q1. A runtime is a multiplier on the same weights: 45 → ~77 tok/s is a
better loop, not a smarter brain. And it is a **second server** — a swap must go behind `config/engine.yaml`
(C12: one home for the endpoint) and must not fork the receipt's `engine` field, which every receipt in
`governance/calibration_receipts.jsonl` already carries and pools on.
### 8.6 P8 IS DECLINED BY OWNER CONSTRAINT — the lever that was "pending capital" is CLOSED, and the ceiling is now stated as a number

**THE RULING (owner, 2026-10-31):** there is no capital for hardware; if a lever requires buying hardware, forgo it.
Recorded as D-3278. Lever **9 (hardware)** in §8.2 is therefore **CLOSED — DECLINED BY OWNER CONSTRAINT**, not
"pending", and no future pass may cite it as a live option (D-3038).

**WHAT THE THRESHOLD WAS, MEASURED (so the record cannot be misread as an SSD, a GPU or a wish):**

| candidate | reading on THIS host | verdict |
|---|---|---|
| unified memory | `MacBookPro18,2` · Apple M1 Max · **64 GB** · 10 cores — **soldered** | **this is the threshold** (128-220 GB for a 200-400B MoE at 4-bit @ 32k); it is a different COMPUTER, not a part |
| SSD | 926 GiB volume, **116.5 GiB free** | not the constraint; disk hosts a KV/prefix CACHE tier (a time lever) and can never host a 200-400B working set (prefill is already the binding leg: 612 s TTFT at 26k) |
| GPU card | no MLX-addressable discrete-GPU path on Apple Silicon | nothing to buy |

**WHAT THIS COSTS, IN ONE LINE.** The memory distance to a frontier open model is ≈15x (54 GiB effective cap vs
~800 GB), and **Q1 is not purchasable at any layer** — so the honest target is **bounded-task parity** (success at a
fixed budget, refusal correctness, false-approve rate, register-groundedness), measured by declared instruments,
never "a frontier model on this desk".

**WHAT IT CHANGES IN THE ORDER OF WORK.** The serving layer (§8.2 lever 3, T-317) becomes the highest-value SPEED
lever by elimination — it is free, it costs nothing in quality, and the only lever that could have dwarfed it is
gone. The remaining eight levers are unchanged in price; only their ranking moved.


### 8.7 THE SERVING LAYER IS AT PARITY — the ~1.7x was never the runtime, and the surviving cost is the KV width (2026-10-31)

**The lever this closes.** §8.5 priced the market's 127.7 tok/s claim as ~1.69x bandwidth plus **~1.7x serving
layer**. The owner released the second engine. It was installed and measured on the same bytes:

| cell | oMLX 0.7.3rc1 | rapid-mlx 1.0.0 | delta |
|---|---|---|---|
| 8k prefill | 249.44 tok/s | 257.87 tok/s | +3.4% |
| 8k TTFT | 33.05 s | 31.95 s | +3.4% |
| 8k decode | 32.23 tok/s | 31.86 tok/s | -1.1% |
| 26k prefill | 159.19 tok/s | 157.86 tok/s | -0.8% |
| 26k TTFT | 164.99 s | 166.37 s | -0.8% |
| 26k decode | 19.60 tok/s | 19.22 tok/s | -1.9% |

n=3 per cell, `echo-v1`, medians, `counters_common` (one definition, both arms), cold prompts, artifact
`Qwen3-Coder-30B-A3B-Instruct-MLX-4bit` read from the SAME directory by both engines. Source:
`governance/engine_ab_receipts.jsonl`.

**Reading it honestly.** The 8k prefill delta (+3.4%) is the largest and it is still inside the primary's
own within-arm spread (3.6%). At 26k the two engines are within 0.8%. There is no
serving-layer multiplier on this box, and the primary is not leaving ~2x on the table — it is bandwidth-bound at
**159.19 tok/s prefill** on 26k tokens of context, on a machine whose measured streaming bandwidth is
323.4 GB/s.

**The cost that survives BOTH runtimes — and therefore the ACTUAL lever.** From 8k to 26k this artifact loses
39.2% of decode (32.23 -> 19.60 tok/s) and 36.2% of prefill
(249.44 -> 159.19 tok/s). A 3.2x larger context costs ~39% of the decode rate, on both engines, which
is the KV cache being read on every token rather than a scheduler property. So the next lever is the **KV width**
a long context makes the engine read — the one knob in the ladder that trades bytes for quality instead of time
for nothing. It opens as **T-318 / R-31 with a quality guard**, because it is the first speed lever here that can
cost an ANSWER.

**What this does NOT license.** Do not uninstall the arm and do not re-propose "another runtime will be ~2x"
from memory: R-22/R-30 are CLOSED with their reason (D-3038), and re-opening them requires a NEW instrument, not
a new opinion.
### 8.8 THE KV WIDTH IS A MEMORY TRADE, NOT A SPEED TRADE (T-318 / R-31, 2026-10-31)

**The question this closes.** §8.7 left one cost that survives BOTH runtimes: 8k -> 26k costs 39.2% of decode and
36.2% of prefill. If that is the bytes the cache reads, a narrower cache should buy it back. 3 widths
were launched, attested and measured at 2 sizes, n>=3 per cell, on ONE artifact and ONE fixture.

| cell | bf16 | int8 | int4 |
|---|---|---|---|
| 8k decode tok/s | 31.45 | 25.07 | 29.2 |
| 8k prefill tok/s | 241.11 | 200.68 | 203.36 |
| 8k echo prefix chars | 579 | 579 | 579 |
| 26k decode tok/s | 18.71 | 12.41 | 14.82 |
| 26k prefill tok/s | 155.74 | 110.13 | 111.14 |
| 26k echo prefix chars | 579 | 579 | 579 |

**The verdict: a narrower KV is a loss on both axes.** Against the control's own spread (2.6% CV), no narrower
width produced a decode gain at either size, and the ORDER of the losses (int4 -20.8% vs
int8 -33.7% decode at 26k) matches the arm's own help text to the sign.

**The cost COMPOUNDS with context.** bf16 -40.5% decode, int8 -50.5% decode, int4 -49.2% decode from 8k to
26k. The control loses the least, so the quantized path pays MORE as the context grows — the signature of an
O(context) dequant-on-read, and the opposite of what a cache-size argument would predict.

**What a narrower KV IS good for on this box: bytes.** 2x (int8) and 4x (int4) smaller cache — a RESIDENCY trade
(how much context fits in RAM), never a loop-time one, because the loop pays the time. This host is not
memory-constrained today, so the trade buys nothing it needs.

**The quality that travelled with every rate.** `echo prefix chars` is verbatim prefix agreement with the declared
echo block — a target that is byte-identical on every arm, so a corrupted read shows as an EARLIER divergence. It
read 579 chars on all 3 widths at both sizes: no quality difference was
DETECTED. It is bounded by the declared 128-token output budget, so it sees an early divergence and cannot see a
late one — a fuller quality reading needs a longer budget, which is a different fixture.
---

## 9. SEAT → FIXTURE CENSUS (ADDED 2026-11-03) — T-313 IS A MAPPING PLUS FOUR FIXTURES, NOT A HARNESS BUILD

> **What this section corrects, in the ladder's own words.** §2's compound-reliability row reads *"no local
> time-horizon reading exists; per-step error is unmeasured for any role"*, and §4 reads *"currently unmeasured,
> because no fixture measures success rate at a fixed budget per task class"*. BOTH STAND AS WRITTEN — the first is
> about per-step error across a long horizon, the second about success at a fixed budget per class. What neither
> may be read as, and what the next session would have read them as, is **"no seat has a graded, receipted operating
> point"**. Two do. Measured by reading the seats and their receipts on 2026-11-03, not by assuming.

| seat (config/escalation_policy.yaml#role_assignment) | the ACT | what is actually MEASURED today | where | what is MISSING |
|---|---|---|---|---|
| `conductor` | holds the plan, the registers, a multi-step session | a FIELD reading, not a fixture: 3.81 h of local engine wall clock over 245 completions and 0 commits (D-3284 §1) | decisions.yaml#D-3284 | no bounded fixture for "did the plan advance", and every fixture run here costs money because the seat is PAID |
| `fast_substep` | one bounded agentic hop on PUBLIC material | T-199 loop battery: 4 fixtures × 8 LOCAL models (tool discipline, per-turn budget 90 s) + latency on the free ids | governance/evidence/LOOP_BATTERY_20261025.json | a SUCCESS-RATE fixture for the act on the FREE ids — and it cannot be built from our material (C3) |
| `deep_analysis` | strategic reasoning over PUBLIC material | reachability + latency only: the ladder probe asks for a REAL tool call (cloud_route_health) | governance/cloud_route_health.jsonl | any quality reading — impossible without a public analogue of the act |
| `long_context` | one analysis over more than 132K tokens | accuracy at **16K only**: lc_reasoning_16k gpt-oss 6/6, gemma-4-E4B and Qwen3-Coder 0.0 (BUG-832); TTFT at 26K (D-3199) | governance/ + config/agent_context.yaml | **the axis has no resolution ABOVE 16K while the seat is DEFINED above 132K.** The seat's own boundary is unmeasured |
| `r5_review_and_classification` | the R5 generator/verifier split + S4 discipline classification | a graded operating point: pass, acc 0.9167, margin +0.4167, false_approve 0.0000 | config/escalation_policy.yaml#seats[*].primary; bench rows in governance/ | the seat row does NOT name its receipt, and a second seat quotes the SAME three numbers — see the open question below |
| `summarisation_with_source` | summarise WITH the source text in context | a DRIFT eval 0.80/0.80/0.85 that seated gemma-4-E4B (D-3176) | decisions.yaml#D-3176 | drift is not fidelity: nothing measures whether the summary keeps what the source said |
| `probe_and_measurement` | measure the engine | LOCAL-only, by declaration | seats[*].primary | nothing — a delegated probe would be a probe reporting on its own route |

**THE OPEN QUESTION THIS TABLE CANNOT SETTLE (named, not guessed — D-3273).** `r5_review_and_classification` and the
`brain`/plan seat in `config/model_assignments.yaml#harness_roles` cite **the same three numbers** (acc 0.9167,
margin +0.4167, false_approve 0.0000 / 0.0). They may be two different instruments that coincide, or one citation
borrowing the other's receipt. They are NOT the same file: the review bench is `governance/R5_VERDICT_BENCH_20261026.jsonl`
while the plan gate is reported through `tools/model_eval_suite.py#plan_quality_gate` into `governance/bench_preflight_*.json`.
Settling it is one comparison of two receipts and it must happen BEFORE either number is quoted again — a seat that
cites a number it cannot resolve to a cell is the D-3034 shape (a declaration whose referent is absent reads as
capability).

**WHAT T-313 THEREFORE IS (the correction to its own framing).** The harness is NOT missing and must not be rebuilt:
`tools/model_eval_suite.py` already keys every cell on `cfg_fp` + instrument fingerprint, declares its own
truncation-retry budget rather than letting the budget manufacture a capability verdict (BUG-262/BUG-263), carries a
grader-IDENTITY fingerprint (BUG-1123), resumes from done-keys, and ships an **abstain suite of 108 items** — refusal
is already a first-class output at the item level. So T-313 is three things, in this order:

1. **A MAPPING, not code**: a declared `class → suite → seat → receipt` table, so a seat can never again cite a
   number whose cell cannot be found. (The table above is its first draft.)
2. **A RESOLUTION FIX on the axis that is already defined**: a long-context fixture at the seat's own boundary
   (>132K, not 16K), because a seat defined at 132K and measured at 16K is measured in the wrong regime.
3. **FOUR PUBLIC-ANALOGUE fixtures** for the free seats, built to the rule that follows.

**THE SCOPE RULE THAT MAKES (3) LEGAL (C3 outranks C1, D-3273).** A free tier may carry only non-proprietary
material, so a free seat's fixture must be a **PUBLIC ANALOGUE of the act** — a public document for
summarisation_with_source, a public record set for classification, a public corpus for long_context — and the
verdict it produces is *parity on the public analogue of the class*, **never** parity on our material. A receipt that
does not say which of the two it measured is a receipt that will be quoted as the wrong one.
## 10. THE TWO-SEATS-ONE-NUMBER QUESTION IS SETTLED (2026-11-03) — AND §9 NAMED THE WRONG TWO FILES

**§9 SAID, VERBATIM:** "the r5 bench is governance/R5_VERDICT_BENCH_20261026.jsonl; the plan gate reports through
tools/model_eval_suite.py#plan_quality_gate into governance/bench_preflight_*.json." **BOTH REFERENTS ARE REFUTED BY
MEASUREMENT**: the triple `0.9167 / +0.4167 / 0.0000` appears **0 times** in `R5_VERDICT_BENCH_20261026.jsonl` and
**0 times** in all 16 `bench_preflight_*.json` files. §9 is corrected here rather than rewritten, because its point
(a seat quotes a number whose cell cannot be found) was right and its evidence was not.

**THE TRIPLE HAS ONE RECEIPT, AND IT IS THIS ONE.** `governance/r5_review_gate_bench.jsonl`, summary row verbatim:
`{"model": "gpt-oss-20b-MXFP4-Q8", "pass": true, "n": 24, "accuracy": 0.9167, "baseline": 0.5, "margin": 0.4167,
"false_approve": 0.0, "false_reject": 0.0833, "unparsed": 0, "min_n": 20, "min_margin_over_baseline": 0.15,
"false_approve_ceiling": 0.1, "reasons": [], "ts": "2026-10-27T10:03:35"}`. The per-item rows are in
`governance/model_eval_checkpoint.jsonl` under ids `rvv3-*` (192 rows). So the seat's number is ONE measurement, and it
is not a second copy of anything: it is a LATER run than the JSONL that §9 blamed.

**WHAT THE JSONL ACTUALLY HOLDS.** `R5_VERDICT_BENCH_20261026.jsonl` = 48 per-item rows (`rvv-` prefix, 24 items x 2
models) + 2 summary rows: `gemma-4-E4B-it-MLX-4bit` `acc 0.8333 / margin_over_baseline 0.3333 / false_approve 0.25`
and `gpt-oss-20b-MXFP4-Q8` `acc 0.5833 / margin 0.0833 / false_approve 0.0`. **DIFFERENT FIXTURE GENERATION, DIFFERENT
RESULT** — `rvv-` is fixture v2 (unscoped), `rvv3-` is fixture v3 (scoped clause). Two runs of two fixtures are not
two copies of one number, and the discriminating field is the ID PREFIX, not the filename.

**A COINCIDENCE THAT PROVES THE POINT.** The identical triple also appears in `governance/plan_quality_gate_bench.jsonl`
for `Qwen3.8-27B-MTP4` and `Qwen3.6-35B-A3B-6bit` on `plan_quality_fixture` — a DIFFERENT suite, DIFFERENT models,
same three numbers. A number that three unrelated measurements can produce is a number that identifies none of them;
**a seat must therefore cite the RECEIPT, not the value.**

**WHAT IS STILL OPEN, AND IT IS THE WHOLE OF T-313 INCREMENT 1.** The 0.9167 record carries **no `cfg_fp`, no
instrument fingerprint, no fixture hash, no session id** — it names its model, its suite and its 24 items, and nothing
about the instrument that graded them. The sibling `rvv2-*`/`plan_quality` cells in `model_eval_checkpoint.jsonl` DO
carry `cfg_fp` (e.g. `0691c43a1e3311f9`), so the schema exists and this one row predates it. Increment 1 of T-313 is
therefore not "build a mapping table": it is (a) stamp the R5 verdict cell with the identity keys the harness already
supports, and (b) declare `class -> suite -> seat -> receipt` so no seat can cite a number whose cell cannot be found.

**RETIRED BY THIS SECTION:** §9's "THE OPEN QUESTION" paragraph. **NOT RETIRED:** §9's conclusion that T-313 is a
mapping plus four fixtures rather than a harness build — that stands, with the addition that one fixture in the set is
this R5 bench, which needs a re-stamp rather than a rebuild.

## 11. THE §5 "OPERATING POINT" TRIPLE WAS AN IDENTITY-LESS CELL (ADDED 2026-11-04; BUG-1245, D-3305) — T-313 INCREMENT 1 IS LANDED

**§5 P4 READ, VERBATIM:** "**MEASURED anchor**: one gate with a *measured* operating point beats any unbounded model.
A brain that answers everything is the slop" — and its parenthetical evidence was `false_approve 0.0000 at acc 0.9167`.
§2 named the same pair (`gpt-oss-20b acc 0.9167, false-approve 0.0000; gemma REFUSED at 0.1250 false-approve`). §10
already proved the triple has exactly ONE receipt row. What §10 could not yet say, and what this section records, is
that **the row names no instrument**: `governance/r5_review_gate_bench.jsonl` ts `2026-10-27T10:03:35` carries no
`cfg_fp`, no `instrument_sha256_16`, no fixture hash and no `rate_unit`, and neither do its 24 per-item rows in
`governance/model_eval_checkpoint.jsonl`. The identity was never captured, so it cannot be recovered (D-3273).

**THE SAME MODEL ON THE CELL THAT IS IDENTIFIED** (ts `2026-11-02T23:04:09`, n=48, `cfg_fp=0691c43a1e3311f9`,
`instrument=dada1ebeaee387ed`, `rate_unit=of_gold_items`) reads **acc 0.8750 / margin +0.3750 / false_approve 0.0833**
— one item, and unanswered. Two consequences the ladder must carry rather than absorb:

- **`false_approve` is 0.0833, not 0.0000, on the current instrument.** That is 1 of 12 REJECT-gold items and the
  declared ceiling is 0.10, so the seat has ONE abstention of headroom, not an unbounded margin (BUG-1194: 12 gold
  items make the resolution 1/12 = 0.0833). A reader that quotes 0.0000 is quoting a number nobody can re-measure.
- **The seat does not move and no floor moves (D-3023).** The incumbent still PASSES (0.375 >= 0.15 AND 0.0833 <= 0.10).
  What moved is the RECEIPT the decision rests on, which is the one thing that had to move.

**WHAT T-313 INCREMENT 1 NOW IS ON DISK.** `config/seat_receipts.yaml` declares `class -> suite -> seat -> receipt`
for all eight seats of §9 — including the six with NO receipt, printed as `FIELD_READING`, `LOOP_BATTERY`,
`REACHABILITY_ONLY`, `WRONG_REGIME`, `DRIFT_ONLY`, `NOT_APPLICABLE` so absence is named instead of inferred.
`scripts/check_seat_receipts.py --check` resolves each seat's cell by the cell's own identity, reads the seat's own
prose for `field=value` claims, and REFUSES a claim that disagrees with the cell. `--stamp` writes the census, and the
census is the finding this section leaves for the next session: of **36** summary rows across the two trusted gate
receipts, **4 are RESOLVED, 10 PARTIAL, 22 ABSENT_BY_VINTAGE** — 11 % of this tree's gate evidence can name the
instrument that produced it. Both cells a seat actually cites are RESOLVED, and that is the only reason §9's table can
stand at all.

**NOT RETIRED BY THIS SECTION:** §9's conclusion holds with one addition — T-313 is a MAPPING plus FOUR FIXTURES, and
increment 1 was the mapping plus a reader. **STILL OPEN:** increment 2 (a long-context fixture at the seat's OWN
boundary, >132K, because `long_context` is declared above 132K and measured at 16K) and increment 3 (four
PUBLIC-ANALOGUE fixtures for the free seats, C3).
