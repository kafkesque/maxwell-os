# MARKET RESEARCH 2026-11-15 — the harness, security and memory populations; Memorilla; llama.cpp; Strata

**What this document is.** Four questions the owner asked in one message, each answered against a MEASURED
population and a named source, and each closed with one of three verdicts — `ADOPT`, `ADAPT`, `REFERENCE`,
`REJECT` — in the vocabulary of D-3038. **A row with no verdict is an open action, and an open action that a
receipt has already closed may not stay open** (that is the D-3038 discipline this file is written under).

**What was MEASURED on this box today versus what was READ.** Every population count below was taken
2026-11-15 with `api.github.com/search/repositories?q=topic:<t>&per_page=1`; the engine numbers are quoted
from this repository's own receipt journal (`governance/engine_ab_receipts.jsonl`, D-3279/D-3273), never from a
vendor README; the Memorilla numbers are quoted from the owner's own reproduction (`andrisgauracs/memorilla-demos`,
`FINDINGS.md` + `results/`, pushed 2026-11-14) and from arXiv:2610.21375v3 for the claims that reproduction
did NOT test. A number whose provenance is not one of those three is marked CLAIMED and is not evidence.

---

## 1. The three GitHub topics the owner named — 244 / 2,829 / 72,990

| population | measured | what it is | verdict |
|---|---|---|---|
| `harness-ai` | **244** | the agent-harness population: tools, loop, context assembly, permissions | **ADAPT (one item) + REFERENCE** |
| `harness` | **2,829** | the unbounded form; also test/CI/hardware harnesses — a MIXED population | **REFERENCE (one item)** |
| `security` | **72,990** | the largest population in `feed.opml`, 598x `cost-reduction` | **REJECT as an adoption surface; kept as an outside signal** |

**TREATMENT DIFFERS BY SIZE, AND THAT IS THE WHOLE POINT.** 244 repos can be mined exhaustively in one review
(D-3161 asks for exactly that); 72,990 cannot — a topic page lists 20 repos, so on `security` the page is
**0.027%** of the topic and any reading of it is a SAMPLE BY CONSTRUCTION. All three are now feeds, but two are
declared SAMPLE ONLY in their own text and point at the RANKED query, because the rank is the only thing that
makes a sample honest.

**The one ADAPT candidate, named:** `alibaba/open-code-review` (**51,807★**, Go, Apache-2.0, pushed the morning
of this reading) — *"hybrid architecture code review: deterministic pipelines + LLM Agent, line-level comments,
built-in multi-language ruleset"*. **This is the same architecture as this repository's R5 rail**, arrived at
independently at Alibaba's scale: deterministic checks decide what they can, a model reviews the residue, and the
output is line-level. It is a **REFERENCE and a cross-check, not an adoption**: R5's verdicts certify against
our own receipts, and a second implementation converging on the same split is evidence that the split is not
idiosyncratic — which is worth exactly as much as the evidence, and no more.

**`gepa-ai/gepa`** (**7,435★**, MIT, Jupyter) — reflective optimisation of prompts and code. **REFERENCE**: it
asks the same question as the S4 prompt/depth A/Bs already in `scripts/benchmark_s4_*`, generically. It does not
displace them; a generic optimiser has no access to this pipeline's convergent-frequency objective.

**`huggingface/safeagents`** (218★, Apache-2.0) — **already handled** by D-3511: two axioms adopted, nothing
wired as a gate, no new failure domain in the serving path. Re-reading it today changes nothing.

**Why `security` is a REJECT and not a feed with a hope:** this pipeline's security posture is not "find CVEs in
dependencies". It is (a) **no corpus text leaves the box** (C3) and (b) **no generated object is committed
unverified** (R5/R14). Neither is served by a 72,990-repo CVE population. The population that DOES map onto this
system's real attack surface is `llm-security` (**5,635**) — prompt injection into the extractor (the corpus is
text written by strangers, so an instruction inside a book is untrusted input by construction), into the R5
reviewer (a diff could carry instructions aimed at the reviewer), and into any agent holding write access. Both
are now feeds; the reading budget goes to the narrow one.

---

## 2. Memorilla — `REJECT` for this corpus, `REFERENCE` for the idea

**What it is** (arXiv:2610.21375v3, `snap-stanford/memorilla`): a frozen LLM is given a fixed number (**16**) of
query-dependent *memory tokens*; documents are encoded once into reusable embeddings and retrieval is learned
into the model's **input embedding space**. Apache-2.0; checkpoints at `huggingface.co/memorilla`.

**What the owner's reproduction measured** (`andrisgauracs/memorilla-demos`, 2026-11-13, 1x H100 PCIe 80 GB;
samples are 4-10 questions per demo, so read them as behaviour, not statistics):

| demo | no memory | RAG top-5 | full context | Memorilla |
|---|---|---|---|---|
| The Hound of the Baskervilles (72K-token book, 8 questions) | 2/8 | 4/8 | **5/8** | **1/8** |
| The Buried Clue (4 questions, clue buried in 150 chats) | 0/4 | 1/4 | 0/4 | **0/4** |
| PersonaMem-v2, 10 rows (chance = 25%) | 1/10 | 1/10 | 1/10 | 2/10 |

**Three findings that decide it:**

1. **It fails exactly where this OS lives.** On ONE long book — the closest analogue to a 929-book corpus — it
   scored **1/8** against full context's 5/8, and it **invented** facts ("Sir Charles Barrymore is the escaped
   convict"; "Lady Laura, persuaded by Dr. Roylott", a character from another Holmes story). Its own diagnostic
   shows why: *one vector per document keeps the gist, not the details, and the signal fades as the collection
   grows*. Inventing a plausible detail is the precise failure this OS exists to prevent (R5/R14, C16).
2. **The speed claim is priced on the cheapest segment.** The README's 0.74 s vs 19.9 s (27x) excludes document
   encoding. Measured end-to-end on 512 documents: **19.43 s vs 3.31 s ≈ 6x**, and that 6x is dominated by the
   embedding pass, which grows linearly — **not 27x**. The answering step IS flat (0.12 s), which is real.
3. **It cannot run here at all.** The pinned stack needs vLLM 0.9.1's V0 engine plus `enable_prompt_embeds`,
   and it does not build for an RTX 5090's sm_120; upstream states an 80 GB GPU. On this box — Apple Silicon,
   MLX, no CUDA — it is **not runnable**, so adopting it would break C1 ($0 marginal cost on local hardware)
   and C2/C4 (no vendor lock-in) in one move.

**Verdict: `REJECT` for the S5 retrieval seat.** This OS's obligation at S5 is to certify a **claim against a
SPAN with a source hash** (D2376). A system that compresses N documents into k query-dependent tokens is
proposing to pay a **DETAIL-with-citation** obligation with a **GIST** instrument. That is a category error, and
the reproduction is the measurement of it.

**What is worth keeping (REFERENCE):** the *shape* of the result — a fixed, small, query-dependent budget over a
large collection is the right question, and the paper's Figure-level claim that retrieval can be learned into
the input embedding space is a real idea. What this OS must NOT do is adopt it as the retrieval path. The
existing S1.5 (cluster-before-extract) + S5 (claim-level NLI against a span) design is the correct counter to
exactly the two failures the reproduction found: detail loss and confabulation.

---

## 3. llama.cpp — the question is already answered `NEGATIVE`, and there is nothing to update FOR

Three facts, in order of decisiveness:

1. **This machine holds ZERO `.gguf` files above 100 MB.** Measured today: `find /Users/barn -name "*.gguf"
   -size +100M` returns nothing; every served model is **MLX safetensors** (`gpt-oss-20b-MXFP4-Q8`,
   `Qwen3-Coder-30B-A3B-Instruct-MLX-4bit`, `Qwen3.8-27B-MLX-4bit`, …). llama.cpp therefore **cannot serve a
   single model the pipeline runs**. Adopting it is not a speed dial, it is a **second weight format** — a second
   fleet of quantised artifacts, a second tokenizer parity question, and a second answer to "which build produced
   this output" (C2/C4/C21/R14). That is future tax paid up front.
2. **The runtime was already priced, and it lost.** `scripts/engine_ab.py` measured `omlx` against `rapid_mlx`
   on one artifact (`Qwen3-Coder-30B-A3B-Instruct-MLX-4bit`), two context sizes, single-flight
   (`governance/engine_ab_receipts.jsonl`): prefill 262 vs 212 tok/s at the small size and **157 vs 158** at the
   long one; decode 33.8 vs ~32, and ~19.2 vs ~19.6 at long context. **Every delta inside ±3.4% against a
   within-arm spread of up to 3.6%.** Verdict recorded as **D-3279**: the serving layer is AT PARITY, and the
   ~1.7x that R-30 priced off a vendor README **does not exist on this hardware**. A third runtime in a
   different weight format is not going to beat a floor set by unified-memory bandwidth.
3. **The lever is the SIZE OF THE UNIT, not the engine.** Measured, same receipt class: prefill ~157 tok/s at
   long context, ~250 tok/s at short. So an R5 whole-file draw on a 97.6 KB module (≈24k tokens) costs
   **≈155 s of TTFT alone**, while a 4.6 KB diff (≈1.2k tokens) costs **≈5 s** — a **~30x** difference in the
   cost of the same review. That is the entire fast-track: it is a review-scope decision (D-3512), not an engine
   decision. Spending a week on llama.cpp to chase ±3% would be optimising the segment while the path is 30x.

**Verdict: do not update llama.cpp; do not add it as an arm.** It stays a **feed** (`llama-cpp`, 5,621 repos)
because a runtime question becomes real only when a GGUF artifact is adopted for a reason of its own — and then
the existing `engine_ab.py` protocol prices it in an afternoon without a new instrument.

---

## 4. Strata — a real engine, one capability this OS does not have, and that capability is off-mission

**"Strata" is `Niko1221/Strata`** (**44,421★**, C++, **MIT**, pushed 2026-11-12): a local inference engine with a
one-click installer and an OpenAI/Anthropic-compatible server on localhost. It publishes macOS **arm64** builds
(`Strata-0.2.13-macos-arm64.dmg`) alongside Windows and Linux, and supports Apple Silicon M1+ — so unlike
Memorilla it **does** run here.

**What it uniquely offers:** IQ2/IQ3-class GGUF quants of very large models **streamed from SSD when they do not
fit in memory** ("what does not fit in memory is read from your SSD"). On a 64 GB box that is the only way to
hold a model of a class this OS currently cannot.

**Why it is not an adoption:**

- Its published hardware table is **19-21 tok/s decode** on a 128 GB Strix Halo and **87 tok/s prefill at 4K**.
  This box already measures **~250 tok/s prefill / ~33 tok/s decode** on a 30B-A3B at 4-bit. Stata buys a
  *bigger model*, not a *faster pipeline* — and it buys it at **2-3 bits**, which the accuracy rail cannot
  accept for the generator seat.
- It is a **GGUF** engine: the same second-weight-format tax as §3.
- Any engine swap remains bounded by D-3279's parity result and by `config/engine.yaml` being the ONE home of
  the engine's identity (a swap is a config-level change behind a protocol, never a second ad-hoc server).

**Verdict: `REFERENCE`.** Named in `feed.opml` (`llama-cpp` population, where its siblings live: `strata-manager`,
`talus-public` — a Rust fork of Strata for AMD Strix Halo — `stratoscope`, `speculum`). The one thing worth
carrying forward is the **capability note**: "a model larger than unified memory, streamed from SSD" is a real
option this OS does not have, and if the deep tier ever needs a model that will not fit, that is the technique
to evaluate — priced as a *quality* trade (2-3 bit), not a speed one.

---

## 5. The one rule this quarter of research produced

Three systems, three markets (memory, runtime, macro-model), one defect shape:

> **Memorilla** claims 27x on *answering*; the path it sits on is 6x once *embedding* is counted.
> **rapid-mlx** claimed ~1.7x on *the serving layer*; measured ±3.4%, i.e. parity, on the *same* path.
> **Strata** claims a frontier-class model on consumer hardware; its *decode* is 19-21 tok/s, i.e. a different
> trade, not a faster path.

**Proposed rule (NOT minted — see below): an advantage is a property of the WHOLE PATH, never of the segment
that was quoted; a receipt must re-price the path, and a claim measured on the vendor's own distribution is not
a measurement on ours.** D-3161 already requires a *device-matched* receipt; this is the *path-matched* and
*population-matched* extension of it, and it is the rule that would have killed all three claims in one reading.

**Why it is recorded here and not minted as a decision.** `--mint` CLAUSE 2 (BUG-550) requires a record to name
at least one bug it owns and to name it in its own payload; CLAUSE 5 permits a bug to be owned by at most ONE
in-force decision. There is **no open bug of this shape** — the ~1.7x claim was closed correctly by D-3279, and
the Memorilla/Strata claims were never adopted, so inventing a bug to give the rule a home would be exactly the
cloned-record shape BUG-550 exists to refuse. The rule is therefore stated once, here, with its three
measurements, and it binds through D-3161 + D-3509 until a real defect of that shape opens a decision that can
own it. **Naming the reason it is not minted is part of the record** (D-3034: a declaration must resolve).

---

## 6. What changed in the repository as a result of this reading

| change | why |
|---|---|
| `feed.opml`: **6 feeds added** (`harness-ai`, `harness`, `security`, `llm-security`, `llm-memory`, `llama-cpp`), each SIZED in its own text and each mapped to the axis it serves | the owner asked; a feed without a stated population cannot be mined exhaustively (D-3161) |
| `feed.opml`: **44 of 51 pre-existing GitHub topic feeds stamped with their population** | BUG-1501: 86% of the file's own topic population was unsized, so "mined exhaustively" was unfalsifiable for it. The file's 2026-11-08 convention existed and had been applied to 7 rows only |
| `governance/buglog.md`: **BUG-1501** | the defect above, with its population (44/51) and its remedy (measure + stamp, re-measure before declaring exhaustion) |
| nothing wired, nothing adopted | every verdict above is `REFERENCE` except `security`, which is `REJECT` |

**Explicit non-claims.** No claim here that any of the four systems is bad — three of them are good work. The
claims are narrow: none of them pays an obligation this OS actually has, on this hardware, today.

---

## 7. TESTED 2026-11-15 (second pass) — the fast-track table, measured rather than argued

The fast-track proposed in §2 of the previous round was five claims. Two are now receipts, one is a fixture that
held twice in one turn, one is retired as undecidable, and one is untested by declaration.

| # | claim | status | basis |
|---|---|---|---|
| 1 | review the CHANGE, not the FILE — ~30x | **CONFIRMED at 35x** | measured, both arms, cold, reviewer model: 606 tokens → **2.4 s** vs 23,111 tokens → **84.4 s** (`measure_prefill.py --model gpt-oss-20b-MXFP4-Q8 --tokens 515/23026 --max-tokens 1`) |
| 2 | one preflight before authoring | **CONFIRMED, and now built** | `scripts/preflight_commit.py` (R5 APPROVE, 7/7 controls): 8/8 declared boundary rails in one pass; live run named exactly one refusal with its remedy, then 8/8 green after the draw. Twice earlier in the same day a refusal was discovered one rail at a time |
| 3 | write lineage at the write (T-418) | **untested — it IS the work** | its cost is already measured in the other direction: BUG-1493's headline was wrong by ~400x because lineage was never written |
| 4 | batch closures with delegates (T-417) | **untested by declaration** | D-3504: a delegate's output is EVIDENCE, never a VERDICT, and the adoption criterion must be fixed before the run — not after. Not started |
| 5 | never let a module cross 100k | **CONFIRMED by BUG-1498** | crossing it costs the review ROUTE, not just time: the whole-file draw abstains and the diff route is the only one left |

**THE EXACT TOKEN COUNTS, because a ratio is only as good as its denominator** (reviewer's own tokenizer, not a
chars/4 estimate): `pipeline/pipeline_paths.py` whole = **23,026 tokens** from 81,852 bytes; its own diff = **515
tokens** from 1,842 bytes; ratio **44.7x in tokens**, **35x in measured wall time** (the long prompt prefills
slower per token, which *shrinks* the wall ratio rather than inflating it). `pipeline/stage6_commit.py` at HEAD =
**24,329 tokens**.

**ONE CRITERION RETIRED, AND WHY THAT IS THE HONEST RESULT.** T-421 asked for the whole verdict "against the
intended file set **without requiring a staged index**". That is undecidable for the rails whose SUBJECT is the
index bytes (D-3273 — the same reasoning RAIL 9 states for itself): a preflight over a hypothetical set would judge
a *different population* than the hook judges, which is D-3509's defect one level down. The achievable tool
preflights the index at the moment of authoring, and it is bound to the index it SAW — staging anything afterwards
voids it (SEEN: a green R5 preflight followed by a red commit once one more path was staged, which is also the
proof that a preview never becomes a receipt).

**TWO FINDINGS ESCALATED INTO THE REGISTER RATHER THAN INTO PROSE.**
- **T-425** (from `llm-security`, the one security population that maps onto this system): the R5 reviewer is
  handed untrusted content and asked for a verdict, and nothing delimits the diff as DATA; and every verdict row
  omits the size it judged (**BUG-1502**), so the rail cannot price itself. Both live in the same seat and are one
  repair.
- **T-426** (found by doing, not by reading): the task register **refuses to repair a criterion that has turned out
  undecidable** ("an amendment of a clean cell is a rewrite, not a repair"), so T-421's wrong clause could only be
  retired by closing the row, and the amended reading had to be parked in a closure note where a criterion does not
  belong. A register of intent whose intent cannot be corrected will accumulate criteria that authors work around —
  D-3514's shape ("no remedy may consume its own route") applied to the register itself.
