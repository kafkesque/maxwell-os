# Maxwell OS — Not-Yet-Evaluated Research Opportunities
> **Date:** 2026-08-09 (register opened) | **Last synced:** 2026-11-13 | **Source:** feed.opml + senior RAG developer assessment
> **Status:** A LIVE register: the P1–P3 rows below are candidates, and the DATED sections at the foot are the
> evaluations that have since been run (D-3038: what we reject we register, with its reason). A row whose
> "why deferred" has been ANSWERED by a measurement is re-cut in place rather than left standing — see R-12.

---

## 🔴 P1 — Implement Now (validated, low risk)

| # | Technology | What | Stage | Gain | Risk | Effort |
|---|-----------|------|-------|------|------|--------|
| **R-01** | Prompt trimming | Remove redundant CRIBS editing rules | S4 | 19% input tokens saved (233 chars) | ✅ NONE — same semantics | ✅ IMPLEMENTED |
| **R-02** | Structured JSON output | OMLX `response_format: json_object` | S2/S4/S5 | Fewer JSON repairs, faster parsing | ⚠️ Needs A/B test | 1h |
| **R-03** | llmfit preflight | Hardware-model fit check in `just preflight` | DevEx | Model selection quality | ✅ NONE — read-only | ✅ ADDED |

---

## 🟡 P2 — Benchmark Required

| # | Technology | What | Stage | Potential Gain | Current Status | Effort |
|---|-----------|------|-------|---------------|----------------|--------|
| **R-04** | USearch | SIMD NEON FAISS replacement | S1.5 clustering | 10x search speed | ⭐4,216 GH. Deferred T3.1. NEVER benchmarked on Maxwell corpus. | 3h |
| **R-05** | TurboVec integration | Quantized search accelerator | S1.5 k-NN, retrieval | 4-8x search speed | ✅ Installed (v0.8.0). NOT wired into pipeline. | 2h |
| **R-06** | LightRAG evaluation | Graph-based RAG, EMNLP2025 | FB retrieval | Better recall via graph traversal | ⭐37,713 GH. EMNLP2025 paper. NOT tested on Maxwell FB corpus. | 1d |
| **R-07** | Merged CRIBS+Classification | Single LLM call for both tasks | S4 | 73% token savings (2M tokens/S4 run) | ⚠️ Needs A/B quality test first | 3h |

---

## 🔵 P3 — Research / Monitor

| # | Technology | What | Stage | Why Deferred |
|---|-----------|------|-------|-------------|
| **R-08** | LEANN | 97% storage savings RAG | FB retrieval | MLsys2026. Needs benchmarking on M1 Max. |
| **R-09** | memvid | Agent memory layer (serverless) | Agent harness | ⭐15,901. Knowledge graph support. Evaluated for Maxwell agent, not pipeline. |
| **R-10** | zvec | Alibaba embedded vector DB | Persistent vectors | ⭐14,942. HNSW, embedded. May replace FAISS for storage. |
| **R-11** | SiliconScope | Apple Silicon native monitor | System diagnostics | ⭐802. ANE/Memory-bandwidth tracking. Diagnostic only. |
| **R-12** | Prompt caching | Cache system prompts across calls | S4 | ~500 tokens saved per FB | ✅ **ANSWERED 2026-10-16 (BUG-872): the cache is LIVE and was never disproven** — byte-identical 2,616-token prefix, gemma-4-E4B cold 6.90 s → warm 0.16–0.39 s, `cached 2613/2616`, **25.01x** against a declared 5.0x bar, confirmed independently by `agent_context_probe --prefill-ab`. Two corrections the measurement forced: the cache is **PER-MODEL** (`cached = 0` on both Orniths), and the binding constraint is **PREFIX STABILITY**, not prefill throughput — one byte changed at the head converts a 0.16 s turn back into a 6.90 s one. The `2,000-token comparable floor` this row's stage relied on is **DISPROVEN** (gpt-oss-20b-Q8: 71.3 tok/s @ 2,677 vs 210 tok/s @ 50,082). |
| **R-13** | Token-efficient prompt patterns | Systematic prompt optimization | All stages | 10-30% across pipeline | Requires per-stage analysis. |
| **R-14** | Recursive Flint (40B-A2.5B MoE coding model) | Coding-agent MoE; 39.8B total / ~2.5B active, 256 experts (6+1 shared), 262K ctx, sliding-window 513 | Pipeline generator / agent loop | **Both target runtimes EXIST and are measured fast** (Ollama 87–115 tok/s on M5 Pro 64GB 4-bit; MLX conversion in `mlx-community/flint-mixed-3-4bit`) | ❌ **NOT ADOPTED 2026-10-25** — four blockers, each measured: (1) operating point is **temp 1.0 / top-p 0.95 / top-k 20**, a direct conflict with R7 (temp=0.0 on all generation scripts); (2) **tool calls fail without a constrained-decoding grammar** (41/85 failed in OpenCode with a community MLX build; 0/50 after adding a grammar — mlx-lm/OMLX has no grammar path); (3) Recursive's own fast engine `rec` (1.4–2.6× llama.cpp) **requires an M4 Pro/M5 Pro/M5 Max + ≥48 GB — this box is an M1 Max**; (4) community quality is **behind Qwen3.6-35B-A3B** and it **overthinks** (20K+ reasoning tokens). Full receipt below. |
| **R-15** | Underdog Saluki 27B 1.0 (ConwayResearch) | 2-bit **IQ2-mix** requant of **Qwen3.8-27B** (base `ISTA-DASLab/Qwen3.8-27B-GSQ-RCO-GGUF`), Apache-2.0, weight file **7.89 GB**, thinking switchable per request, optional vision add-on (`mmproj`, 0.6–0.9 GB) | Tool-calling / agent-loop **only** — never pipeline generation, classification or verification | **Ollama: YES, MLX: NO.** Ollama is supported through the card's own `ollama create` recipe and is stated as tested ("Ollama 0.40.4 on Apple silicon: chat, thinking and tool calling work"). MLX has **no** build: 9 hub repos match `saluki` and **none** is MLX; the bf16 dequant (`rty813/…-bf16`) exists but re-quantising it to MLX 4-bit returns the base model already served at 4-bit, because Saluki's whole contribution **is** the GGUF IQ2 recipe | ⏸️ **REFUSED TO DOWNLOAD 2026-10-25 — LANE LEFT OPEN, NOT CLOSED.** Five measured reasons: (1) **engine-ROLE-bound** (CORRECTED 2026-10-25 — see the correction block at the end of this section): Ollama **is** installed and running on this box (v0.40.11); its declared role is the **embedder**, while the generation pool is OMLX-only, so a generation role for it is a new role on a stack whose lifecycle is not governed as a generation engine; (2) **2-bit costs the axis Maxwell is most exposed on** (card's own: MuSR 67.5 vs 79.6, AIME 2025 79.2 vs 96.7, MBPP+ 78.0 vs 83.9); (3) the headline **88-vs-84 is the VENDOR's own 120-task set**, and the card concedes "120 tasks is a modest test", "a few tasks of any gap is run-to-run variation" and "about a fifth of parallel-call replies have small formatting slips"; (4) it **duplicates a served model** (`Qwen3.8-27B-MLX-4bit`, 15 GB measured) at LOWER precision, so D-3009's pool rule would demand a RETIREMENT to seat it; (5) **the instrument cannot see the claimed effect** — T-187's two-step fixture DOES grade argument values and name-drift, but on ONE fixture, and a 1-task instrument cannot resolve a 3-point gap on 120 tasks. **Its one genuine merit, recorded so it is not lost: it is temp-0-native** (card: thinking off, temperature 0 for tool calls), so unlike Flint (R-14) it does **NOT** conflict with R7. Full receipt below. |

| **R-16** | worktrunk (max-sixty/worktrunk) | Rust git-worktree manager for parallel AI agents: `wt switch/list/remove`, create/pre-merge/post-merge hooks, LLM commit messages, APFS-reflink build-cache sharing, `wt switch -c -x <agent> feat` spawns an agent in a fresh worktree | Agent parallelism / worktree isolation | 📚 **REFERENCE (pattern only) 2026-10-31.** Borrowable idea: worktree-per-agent isolation + a deterministic merge boundary (hooks as the commit gate). NOT adoptable: assumes a standard per-repo checkout, while Maxwell's git dir is EXTERNAL (`/Users/barn/maxwell_os_gitdirs/maxwell_os_2_0.git` bare repo; working tree's `.git` is a 58-byte pointer) and parallel work runs in a shared quarantine layout — adopting it would mint a SECOND home for "where a worktree lives" (D-2642). 9,607★, NOASSERTION, pushed 2026-10-31. Full receipt below. |
| **R-17** | deepseek-stack (aicodeking/deepseek-stack) | SKILL.md agent discipline: ds-mode/plan-loop, verify-loop ≤5 rounds, review-loop ≤4, ds-jury 2-3 models, best-of-n, swarm, tdd, blast-radius, PROGRESS.md context-reset | Agent recipe / loop discipline | ✅ **INTEGRATE (technique, re-encoded natively) 2026-10-31.** The bounded-loop + jury + blast-radius discipline maps DIRECTLY onto Maxwell's existing R5 (Generator≠Verifier), S5 verifier, and D-3273 ("a verdict may not claim more than its instrument measures"). MIT. But its SKILL.md files copied verbatim would be a SECOND convention (D-2642); the technique is adapted into Maxwell-native skills/config, not the files. 27★ (young/unproven — judged on content merit, not stars). Full receipt below. |
| **R-18** | pandacode (aicodeking/pandacode) | Rust/Tauri-2 + SQLite multi-agent desk: architect + ≤3 workers, task board Pending→In-progress→Review→Completed, local model routing 10-25ms, bots (Telegram/Slack/Discord/WhatsApp), Tart local VMs, cloud agents (Daytona/Cloudflare/AWS/E2B/Modal) | Team topology / task board | 📚 **REFERENCE (topology only) 2026-10-31.** The architect+N-workers task-board pattern is the direct informant of the researcher/analyzer/evaluator pipeline design (§pipeline below). NOT adoptable: cloud-agent routes and messaging bots violate C3 sovereignty; the "PandaCode License" (NOASSERTION = MIT + fork-attribution clause) is a read-the-license flag for any derivative fork. 929★. Full receipt below. |
| **R-19** | Cline Desktop / ClinePass (cline/cline) | Autonomous coding agent as SDK + IDE extension + CLI; Desktop = GUI app; ClinePass = credential/pass surface | Agent surface / SDK | 📚 **REFERENCE (surface only) 2026-10-31.** cline's "agent as SDK/MCP" is the reference architecture for C25 (agent-agnostic). Desktop is a GUI — Maxwell is headless-first (measured 712 MB CLI vs 4.7 GB desktop renderer, D-3037); ClinePass is a cloud-credential surface, irrelevant to a local-only stack. Apache-2.0, 71,094★. Full receipt below. |
| **R-20** | Bend (bendlang/bend) | "LAWS.bend + PROOF.bend" — declarative laws + AI-written proofs, dependent/affine types, divide-and-conquer GPU parallelism, targets C/Metal/CUDA/JS | Declarative invariant + mechanical proof | 📚 **REFERENCE (framing) / ❌ REJECT (language) 2026-10-31.** The IDEA (declarative invariant file + mechanical check) is EXACTLY Maxwell's already-existing rail_registry + verifier receipts + D-3273. But Bend's proofs cover BEND semantics, not Python rails — claiming it verifies Maxwell would itself violate D-3273. Language immature: no type inference, no U64/I64/F64 (Metal has no f64), strings=linked lists, no TLS/HTTP/JSON/regex, single-C-file compiler 99% AI-written, backends may differ from proven semantics. YouTube critique recorded (toy laws prove capability not business logic; 485-line proof for a flag game; AWS Cedar as the production reference). Apache-2.0, 24,580★. Full receipt below. |
| **R-21** | FP + theorem-proving/proof topic sweep | FP principles (purity, immutability, exhaustive matching, totality, effects-as-values) + reference set (LeanCopilot, seL4/l4v, creusot, rocq-of-rust, mostly-adequate-guide) | Software-factory methodology | 📚 **REFERENCE — CONFIRMS architecture, ONE new borrowable 2026-10-31.** Maxwell's governance layer already IS functional-style (append-only registers, temp=0.0 deterministic stages, verifier receipts = proof-carrying). The one genuinely new borrowable: **effects-as-values** — make every pipeline stage declare its read-set/write-set/effects in a manifest, so side effects are CHECKABLE rather than discovered (maps to D-3036 "an act that leaves no trace did not happen"). LeanCopilot = the LLM-writes / verifier-checks pattern Maxwell already runs as R5. Full receipt below. |
---

## ❌ Already Evaluated & Rejected

| Technology | Why Rejected | Source |
|-----------|-------------|--------|
| Cloud burst (GPT-4o-mini) | C1/C3 violation | Kimi |
| LangChain/LlamaIndex | C2 vendor lock-in | D2010 |
| Microsoft GraphRAG | Cloud-native | D2118 |
| LanceDB/DuckDB | SQLite adequate (C5) | D2048 |
| Dagster/Prefect | PipelineRunner <300 LOC | D2061 |
| Full Pydantic migration | Schema accessors sufficient | D2120 |
| Leiden algorithm | Louvain adequate. Revisit at scale. | Kimi |
| OpenFActScore | Overengineered | Kimi |
| Self-RAG training | C1 + R7 temp=0.0 | D2205 |
| CRAG web search | C3 sovereignty | D2205 |
| ColBERT late interaction | M1 Max memory | D2205 |
| Multi-agent swarm | 39-70% coordination tax | D2205 |
| Neo4j graph database | C3 external service | D2205 |
| Rapid-MLX | HF network cache issue (C1/C3 violation) | feed.opml eval |
| MTPLX | M5 TensorOps required, M1 benefit minimal | feed.opml eval |
| CIDER | INT8 TensorOps only on M5+ | feed.opml eval |

---

## Implementation Log

| Date | Item | Action |
|------|------|--------|
| 2026-08-09 | R-01 (Prompt trimming) | ✅ IMPLEMENTED — 233 chars removed from CRIBS_ENRICHMENT_SYSTEM (19%) |
| 2026-10-16 | First-party import resolution (BUG-875) | ✅ IMPLEMENTED — NOT a research candidate but a rail this register's "is it drift-proof?" column kept asking for: `config/repo_integrity.yaml#import_resolution` + `scripts/check_repo_integrity.py` (RAIL 0) now DERIVE every first-party top-level name from disk and fail closed when one resolves OUTSIDE the tree, naming the capturing distribution. 3 new two-sided known-answer controls (17 → 20). Measured RED naming `skillopt-0.1.0`, then GREEN. |
| 2026-10-17 | Harness session-surface staleness (BUG-873 limb b) | ✅ **MEASURED — it RETIRES a candidate, not adds one.** `sessions.extension_data` in `~/.local/share/goose/sessions/sessions.db` is the surface a session was GIVEN and is enabled-only (verified: `pdfreader: enabled:false` is absent from it). Session `20261012_1` (born 10-12 11:22 local, still written 10-16 23:32) carries NO youtube extension and says so in its own reasoning; every session born from 10-13 11:31 does. The 13:16 write is NOT the enabling — the `extensions:` block is byte-identical to the 10-15 21:08 backup and 13:16 changed `GOOSE_THINKING_EFFORT` only. ⇒ **a config write is not live until a NEW session starts.** Constraint for any rail: `enabled_extensions.v0` exists only for sessions born from 10-13, older blobs record the surface NOT AT ALL, and substring search inside them is contaminated by todo prose. |
| 2026-10-17 | Grounded `ask` (knowledge layer as everyday advisory) | ⬜ **GAP MEASURED, NOT YET CLOSED.** The corpus is queryable (7,640 FBs, FTS + sqlite-vec in the DECLARED `knowledge pipeline/maxwell.db`), but `just ask` runs `pipeline/oneshot_ask.py` — a BARE one-shot call (imports `OMLX_API_KEY` only: no DB, no retriever). Until `ask` retrieves, cites and refuses when the corpus is silent, no everyday decision can be grounded in the knowledge layer. |
| 2026-08-09 | R-03 (llmfit preflight) | ✅ ADDED to just preflight |
| 2026-08-09 | R-02 (Structured JSON) | ⬜ PENDING A/B test |
| 2026-08-09 | R-07 (Merged CRIBS+Classify) | ⬜ PENDING A/B test |


---

## Exhaustive competitor / alternative sweep for "make Maxwell OS engineering faster, less hallucinatory, more accurate" (OWNER-APPROVED 2026-09-26; home widened by widening_log entry 14)

**Scope (the owner's definition):** everyday Maxwell OS engineering - fixing bugs, writing rails/scripts,
engineering the pipeline's *code*, skill orchestration. NOT the pipeline's own inference quality (that stays
open only if a change PROVABLY raises quality).

**The question this sweep answers:** is there an EXISTING solution that improves it, and if so which one.
**Decision rule applied to every row (the house gates, not preference):** a RAIL beats a MODEL for accuracy
(deterministic > probabilistic for anything a rail can decide); C1 $0 marginal; C3 sovereign/local;
C2/C4 no single closed model family, no vendor lock-in; C21 swappable behind a protocol; C25 agent-agnostic;
prefer ALREADY-INSTALLED over a new dependency. Evidence tiers are marked, because a recalled claim is not a
measurement: **[M]** measured on this machine | **[D]** read from disk/config/repo metadata | **[K]** engineering
knowledge, NOT verified here (must be verified before adoption).

| # | Class / candidate | Verdict | Tier + why |
|---|---|---|---|
| 1 | **Grammar / structured decoding** - `outlines` + `pydantic` present; Ollama 0.34.2 `format: <json schema>`; `xgrammar` ABSENT | **ADOPT (first)** | [M] dependencies measured present. The single biggest accuracy/tool-calling lever for the S4/menu-routing chores, and it costs no new dependency. `xgrammar` only if benchmarked. |
| 2 | **Prefix/prompt caching + speculative decoding** - `mlx_lm.generate --prompt-cache-file`; draft-model speculation | **ADOPT behind a config flag** | [M] the capability exists in the installed `mlx_lm`; the 1.5-2.5x speedup itself is [K] LITERATURE, NOT measured here - adopt behind a flag, then measure on the eval rail (row 10). |
| 3 | **Typed-decision / verifier arms** - laya-mlx, CLM (Contrastive-LM/CLM, CLM-8B), Jev-class heads | **WATCH-LIST, not adopt** | [D] `config/bakeoff_laya.yaml` role=labeler, phase_a=feasibility, `imports_in_production_code:false`; the arm is a STUB (`arm_typed_head()` raises NotImplementedError) so it has never produced a number. [D] CLM is the same lineage: a typed decision head over a CALLER-SUPPLIED criteria vocabulary; an 8B Qwen3 encoder served by vllm (the "no Metal/MLX path" ground is **RETIRED 2026-11-19**, see the amendment below: vLLM now documents an Apple Silicon path via vllm-metal plus an Apple-silicon CPU path, so engine portability is no longer the objection), repo 3 days old at filing, self-reported benchmarks, and the card's OWN Limitations: **ENCODER-LOCKED** to Qwen3-8B last-token pooling, **NO GENERATION** (it only scores the candidates you hand it, and its probabilities are relative to that set), and the SOTA agentic numbers come from **FINE-TUNED** heads, not this zero-shot checkpoint; HF task tag = Text Ranking, 986 likes / 795 downloads per month. Its real claim is VERIFIER on agentic coding - which is row 9's loop, and it is still gated by D-300 + Phase B (D-317). |
| 4 | **Verification COVERAGE (NLI)** - DeBERTa-v3-large, fail-closed | **EXTEND COVERAGE** | [D] "less hallucinatory" in a pipeline is coverage of verification, not model IQ. Swapping the verifier is C2/C4 risk; extending what it covers is free and monotone. |
| 5 | **Agent frameworks** - LangGraph, CrewAI, AutoGen, OpenAI Agents SDK, smolagents | **REJECT** | [D] goose + MCP already provide the loop and the tool surface (C25); a framework would be a second orchestration home (the D-2646 one-home rule) plus future tax (C27). |
| 6 | **Hosted workspaces** - Notion (the notion.site link), cloud agent platforms | **REJECT** | [M] HTTP 200, `<title>Notion</title>` - a marketing/workspace page, not a model or library; and hosted = C3/C1/C2 violations by construction. |
| 7 | **Local inference servers** - OMLX (incumbent) vs vLLM vs llama.cpp vs Ollama | **KEEP OMLX** | [D] Metal/MLX-native, already serving the generator; moving would trade a $0 sovereign stack for a portability claim Maxwell does not need. |
| 8 | **Deterministic codegen scaffolds** - libcst / ast-grep / `ast` + templates instead of asking a model to patch a script | **ADOPT as method** | [K] this is the house rule already ("the fix must be a rail, not a prompt") mechanized; needs one installed-check before use. |
| 9 | **Agentic-coding eval harnesses** - SWE-bench Verified, Terminal-Bench, DeepSWE, plus CLM's claimed 87.6/81.6 | **ADOPT as METHOD, not as a leaderboard** | [K] the harness idea is right and the numbers are self-reported; what matters is row 10. |
| 10 | **A per-capability EVAL SET for everyday engineering** (30-50 golden tasks: a rail to fix, a config to edit, a bug to root-cause) | **THE MISSING PREREQUISITE - ADOPT FIRST AFTER row 1** | [M] ABSENT on disk. Without it "faster / more accurate / less hallucinatory" is UNMEASURABLE, and every claim in rows 2, 3, 8, 9 is unfalsifiable. This is the acceptance test for everything else in this table. |
| 11 | **Prompt-optimization tooling** - DSPy, guidance, LMQL; `promptfoo` (present, 1 owed artifact) | **DEFER to row 10** | [D] promptfoo config is an open debt; compiling prompts without an eval set optimizes nothing measurable. |
| 12 | **Observability** - Langfuse / Phoenix (hosted) vs the local `METRICS.jsonl` + measure --gaps | **REJECT hosted / KEEP local** | [D] 321 metric records with floor/ruler/denominator already carry what an external tool would add, locally. |
| 13 | **Static enforcement for the fleet** - pyright/mypy/ruff gate on C17's "type hints on all signatures" | **CANDIDATE (cheap, verifiable)** | [D] C17 is a DECLARED rule with no rail enforcing it - the BUG-492 shape ("a rule in a message is not a rule"). A repo-wide type gate is deterministic and would catch the sentinel-default class of defect that hit BUG-535 in-flight. |
| 14 | **Recurrence detection over the buglog/decisions** - cluster root causes so a FAMILY cannot be fixed one member at a time | **CANDIDATE (the anti-treadmill lever)** | [M] BUG-526/528/531/533/536 are ONE family ("enforcement by name, not identity; an abort hides its successors") and were fixed as five separate incidents. A rail that names the family at the second occurrence is the cheapest available protection against going in circles. |

**Honest limit of this register:** rows are CLASSIFIED and the decision rule is fixed; the [M]/[D] rows were
verified on this machine, and the [K] rows are explicitly marked as NOT verified here - a per-candidate web
sweep (current alternatives, licenses, benchmark provenance, and whether a candidate duplicates an installed
capability) is the REMAINING WORK, not a claim made here. Retrying the entry shape that was recorded as a
NEGATIVE RESULT (a reconciliation entry pointing at a JSON/markdown register) is forbidden (BUG-534).

**Not adopted, and why (one line each):** CLM = 8B + vllm, no Metal path, 3-day-old self-reported benchmarks,
gated by D-300/Phase B -> WATCH. laya-mlx = labeler head, zero scaffolding surface, arm never run -> WATCH.
Notion = hosted workspace -> REJECT. Apple FM = see `config/apple_fm.yaml` (enabled:false, arms:[]) -> GATED
ON MEASUREMENT, verdict in the buglog's BUG-538 discussion; it is an ARM for schema-shaped chores, never a
generator (C2/C4) and never a verifier (S5 stays DeBERTa, D2298).

---

## 🧩 REA Reverse-Engineering Targets (closed-source only — open source is read directly)

Decision (2026-10-13): REA is for CLOSED artifacts where source is unavailable. For open-source
targets (LlamaIndex, Instructor, Docling, RAGChecker/Ragas/BGE-M3, Argilla, RAGFlow, DSPy) read
the repo directly — REA would return decompiled/minified approximations WORSE than the source.

| Tier | Target | REA entry | Feature to mine -> Maxwell |
|------|--------|-----------|----------------------------|
| MUST | DEVONthink 3 (native macOS) | native + Apple bundle anatomy | related-document ranking ("See Also"/"Classify") -> replaces dead borp_score |
| MUST | Cursor (Electron) | analyze-javascript/electron | semantic code-search + derived codebase index (+12.5% acc) -> scout-lane derived index |
| SHOULD | Notion (Electron client) | analyze-javascript | retrieval/index surface (partial; server core inaccessible) |
| NOT WORTH | Glean / Perplexity / Elicit / Consensus | web JS bundle only | server-side engine inaccessible -> use blogs/whitepapers |

Open-source targets are QUEUED (P4, after P0-P3): LlamaIndex content+config cache invalidation,
Instructor typed response contract, Docling layout/table order-aware recovery, RAGChecker/Ragas/
BGE-M3 retrieval-quality baseline.


## FRONTEND/AGENT-DESIGN TOOLS ASSESSED 2026-10-13 (owner-asked) - REFERENCE ONLY, not adoptable

| repo | what it is | verdict for Maxwell OS |
|---|---|---|
| pbakaus/impeccable | design guidance skill for AI coding agents: 1 skill, 24 commands, live browser iteration, **59 deterministic detector rules** for AI-generated frontend design | **NOT ADAPTABLE** (Maxwell OS has no UI surface). Two MECHANISMS borrowed into specs/README.md: a durable product-truth file read before any change, and a BOUNDED set of deterministic detectors with the LLM layer strictly advisory |
| shadcn-ui/lint | agent-first linter for Tailwind design systems: you declare what is allowed, and a violation explains the problem and SUGGESTS a fix derived from your own components and theme | **NOT ADAPTABLE** (React/Svelte/Vue design systems). One MECHANISM borrowed: every failure must NAME ITS DERIVED REMEDY, not merely fail - now rule 5 of the spec/test sandbox |

Both are recorded here so the question is answered ONCE instead of re-asked per session, and both are referenced
from specs/README.md (the sandbox charter) where the borrowed mechanisms are stated as rules.


## OWNER'S DESKTOP INDEX ASSESSED 2026-10-16 (owner-asked) — REFERENCE ONLY, NO CONSUMER

| tool | what it is (MEASURED on this machine) | verdict for Maxwell OS |
|---|---|---|
| DigUp 0.6.1 (com.abdurrahim.DigUp, ARahim3/DigUp) | an on-device semantic search panel (hotkey + LSUIElement) over the owner's chosen folders; embeddinggemma-2-Q8_0 GGUF (309,855,456 B) + a multi-modal projector (554,821,024 B) on llama.cpp b11461; index.sqlite ~242 MB + a separate code index; word and meaning lanes answering in ~120-640 ms, first query after a 7.5 s model load; Sparkle auto-update ON | **ACCEPTED AS THE OWNER'S FRONT DOOR, NO CONSUMER IN THE OS.** Nothing in the scaffold, the tools, the skill orchestration or the knowledge pipeline reads it: it exposes no callable interface, its version floats with its own auto-update, and its index is derived, un-stamped and unreproducible (BUG-868, D-3052). Its MODEL is a hashable GGUF and is recorded as REACHABLE for a future multi-modal arm ONLY as its own declared vector space — never mixed into bge-m3's store or dimension. REFUSED explicitly: an agent-facing wrapper, an MCP surface over the GUI, an index-of-the-corpus read from it, and any placement decision informed by its meaning search (D-2898: a topic is never decided by a model or a heuristic; BUG-864). |

The admission plan (`governance/ADMISSION_PLAN_<date>.md`, D-3051) is built to be worked FROM this panel: 244
candidate works and 1,741 pen files need the owner's own eye, and describing a book is how a human finds it.
Recorded here, in the register and in D-3052, so the question is answered ONCE instead of re-asked per session.

REACH RE-OPENED FOR THE RECORD (D-3054): DigUp 0.6.1 stays ACCEPTED AS THE OWNER'S FRONT DOOR / NO
CONSUMER IN THE OS. The re-open condition is written as a PIN and not a hope: a declared CLI or MCP
surface whose binary AND index are BOTH hashable, plus ONE NAMED consumer that calls it. Until all
three exist, no arm of the OS may depend on it - an unpinned surface cannot be a dependency (D-3052),
the same fault as an unpinned value (BUG-869), one layer out.

---

## EVALUATED 2026-10-16 — three candidates put to the test (D-3038: what we reject we register)

### 1. AnyJev (`nokia-applied-research/AnyJev`) — REVISED 2026-10-16: **REFUSED for labeller/classifier lanes.** The ORDER-ROTATION PROBE is adopted as a control; the METHOD is not.
- **REVISION REASON:** the first reading of this entry was written from the repo README and its public
  leaderboard placement. An INDEPENDENT third-party test was then READ (not skimmed): "Nokia Just Released a
  Free Jev Alternative (AnyJev)", Better Stack, video `hJz7zi17mXA`, transcript obtained via the
  `youtubetranscript` extension. A README is a claim; an adversarial replication is evidence. The claim did not
  survive contact with the replication, and the register is corrected before anything was installed.
- **WHAT THE INDEPENDENT TEST MEASURED** (Qwen ~8B on a MacBook, L0 vs the hosted Jev vs raw readout):
  * **order-flip rate: raw = 4% (20/500 headlines changed answer when the two options were SWAPPED);
    L0 = 0.** Position bias is REAL and dramatic in the raw readout (one headline read 1% satire with one
    ordering and 99.8% with the reverse); L0 returned the same answer both ways. **This is the one claim that
    replicated, and it replicated completely.**
  * **accuracy: Jev ~12 points MORE accurate than AnyJev.** AnyJev does not catch up to the purpose-built
    decision model.
  * **sequential round (one item at a time, so `content_free_prior` is forced): AnyJev 60%, raw 80%, Jev 90%.
    AnyJev LOST.**
  * **the failure mode, and it is the one that disqualifies it here: removing a lean OVERSHOOTS when the MIX of
    answers changes.** With an even 50/50 mix the content-free correction TRADED AWAY satire answers the raw
    model had RIGHT and won back none (66.6%, two points below its own point estimate). The correction is
    estimated FROM THE BATCH, so the ruler moves with the corpus.
  * **calibration: L0's error is 0.3, essentially the same as raw.** The docs say so themselves: L0 removes
    BIAS, not calibration. 87% of raw answers arrived at >=99% confidence and were wrong on 30% of those. The
    levels that DO calibrate need a few hundred LABELLED examples - which contradicts "no training" for the
    mode worth having.
- **WHY THAT IS DISQUALIFYING FOR US, ontologically rather than by taste.** A debiaser whose correction is
  estimated from the batch makes the DECISION DEPEND ON THE CORPUS MIX. Maxwell OS's standing rule is
  drift-proof, do-not-mutate: a labeller whose answer changes when the surrounding batch changes is a labeller
  that DRIFTS BY CONSTRUCTION. It cannot sit under an eval-integrity floor, and it cannot be an S2/S4
  classifier on the current labels (session_seed `do_not`: no provenance column exists). And a probability that
  is not calibrated cannot be used where a floor is expressed in pp.
- **WHAT IS ADOPTED (token, not tool): THE ORDER-ROTATION PROBE.** Permute the option order, ask again, count
  flips. It needs no model swap, no new dependency and no licence - and the independent test shows it catches a
  real defect that ours could not see: raw readouts flip on 4% of items. NO MAXWELL OS RAIL MEASURES THIS TODAY.
  Registered as a candidate control against the S3/S4 classification path.
- **Status: REFUSED as a labeller for governed lanes. Not installed. `pip install anyjev` is NOT a step.**
- **What it actually is:** a training-free READOUT/PROTOCOL layer that turns an EXISTING local model into typed
  decisions with real probabilities (`state`/`question`/`options` -> `answer`, `probs`, `route`). It is not a
  labeler and not a generator: it WRAPS a model we already serve. Apache-2.0, Python, `pip install anyjev`,
  runs on transformers / in-process vLLM / `vllm serve`. arXiv report 2610.00831. Its own self-distilled
  models ("Tacit", 1.7B-9B, one forward pass per decision) are a separate download.
- **Community evidence cited (a CLAIM, not a control):** order-flip rate 0.230 -> 0.073 and accuracy
  0.747 -> 0.803, auto-decidable at 5% risk 7.7% -> 46.3% (Qwen3-8B, BANKING77-20, raw readout vs L0); the
  training-free L0 Decider on UNCHANGED Gemma-4-31B scores 60.22 on the public Decision Index 0.3
  (5th of 149 entries, 2026-10-12). Numbers measured on THEIR benchmark, not on Maxwell OS's frozen ruler.
- **Why it is NOT "better or worse than Laya":** the two objects do not answer the same question. Laya is a
  benchmark-only ARBITRATION arm (`config/bakeoff_laya.yaml`: role `labeler`, `enabled: false`, bar D-300
  ">=5.0 absolute pp error-rate gain on the frozen ruler at equal-or-lower abstention", Phase B blocked on
  F-11 second coder, `imports_in_production_code: false`). AnyJev is a readout over whatever model we already
  run, and could WRAP Laya. Comparing their headline numbers would be comparing a ruler to a reading.
- **The one thing here that is NEW to us, and it is not the accuracy figure:** Maxwell OS has NO rail that
  measures whether a label SURVIVES A PERMUTATION OF ITS OPTIONS. An order-flip rate is exactly the
  drift/stability control the standing rules ask for and none of our 60+ checks implement. The 5%-risk
  auto-decidable share is the same abstention axis D-300's bar is phrased in.
- **Condition to proceed (fail-closed, same ruler):** enter as a SECOND ARM of the existing laya bakeoff -
  same frozen ruler, same D-300 adoption bar, same single-coder caveat (F-11) - never on community numbers.
  Revisions must be PINNED (D-382/R14). Engine friction to weigh: transformers/vLLM-oriented, NOT MLX-native,
  while this host's local stack is MLX.
- **Status: registered as a candidate arm + one candidate new rail (order-flip control). Nothing installed.**

### 2. `desert-ant-labs/title` — REFUSED on three independent grounds.
- **(a) Licence.** Card: `license: other` / `license_name: desert-ant-labs-source-available-1.0` /
  `license_link: https://license.desertant.com/1.0` — SOURCE-AVAILABLE, not open source. It cannot enter a
  $0-marginal, sovereign, no-lock-in stack (C1/C2/C3); D-322's treatment of a checkpoint with an advisory-only
  licence is the precedent.
- **(b) Task mismatch.** It "suggests a title and description for any text" — GENERATION. Maxwell OS's title
  NORMALISATION is DETERMINISTIC (`pipeline/book_metadata.py#normalize_title`: NFKC->NFKD, combining marks
  stripped, `_SPACE_SUBTITLE_SPLIT`), and D-2898 forbids a model from deciding a canonical/topic. Replacing a
  deterministic normaliser with a generator would be a REGRESSION of an already-decided rule.
- **(c) No control.** 10 likes / ~29.9k downloads / 2026-08, 286 MB (`GraniteMoeHybridForCausalLM`), no
  Maxwell OS measurement. A floating release is not a dependency (D-382/R14).
- **Status: REFUSED. Do not re-propose without a licence change AND a deterministic-interface argument.**

### 3. `divinetribe/Hermes-4-14B-abliterated-4bit-mlx` — REFUSED for every GOVERNED lane.
- **Licence is fine** (apache-2.0) — the refusal is not about licence. It is about provenance and purpose.
- **(a) Provenance is one ungoverned hop deep.** `base_model: Babsie/Hermes-4-14B-BF16-abliterated` (itself
  already abliterated), derived from NousResearch Hermes-4-14B (a Qwen3-14B derivative). The upstream that
  released THESE weights never published them; R14 requires every persistent object to be stamped with its
  `gen_model`, and a weight edit with no release note cannot be stamped.
- **(b) Its defining edit removes a REFUSAL DIRECTION** (tags: `abliterated`, `uncensored`). The lanes it was
  proposed for — verification, classification, fail-closed gates — exist TO REFUSE (S5/D2298). A lane whose
  job is refusing must not run a model edited to refuse less.
- **(c) Redundant against the declared roster.** Tool calling / one-shot already has
  `AGENT_TOOL_SHORT_ONESHOT -> Qwen3-Coder-30B-A3B-Instruct-MLX-4bit`; classification has
  `CLASSIFIER_S4 -> gpt-oss-20b-MXFP4-Q8`. A 14B dense 4-bit adds a new `harness_roles` entry, a parity
  check and a bench, and buys nothing the roster lacks. 5 likes / 1,078 downloads / 2026-05.
- **Status: REFUSED for governed lanes. Not installed. If ever wanted for OFF-LANE drafting, that is a
  separate proposal with its own reason — an off-lane use does not license an on-lane one.**

| 2026-10-17 | Sub-agent loop, per model (D-2549/T-131) | ✅ **MEASURED - and it RETIRES a claim.** `scripts/measure_subagent_loop.py`: one fixed 3-call tool loop, same generated fixture, temperature 0.0, every SERVED model, budget read from `ratified.knobs.per_turn_budget_s` (90 s). **7/8 PASS**; Phi-4-mini FAILS with 0 tool calls (answers from memory - BUG-053 on a loop). Two `never_for` strings in model_assignments.yaml were false as written and are corrected. ⇒ "only gemma can drive a loop" is RETIRED. |
| 2026-10-17 | Plugin/MCP market sweep (the register's named REMAINING WORK) | ✅ **ANSWERED** by `governance/evidence/PLUGIN_SURVEY_20261017.md` (23 searches, each third-party claim with its URL, aligned against 19 already-REJECTED items so nothing is re-proposed). ADOPT ruff+mypy as the C17 rail; TRIAL ripwire (pinned, read-only) against the measured excerpt weakness; REFUSE the conversion/ebook/memory plugin classes as second homes. |
| 2026-10-17 | Extension residency / extension rot (owner's question) | ✅ **DECIDED - D-3056.** `config/extension_profiles.yaml` classifies all 26 declared extensions (10 always / 8 on_demand / 8 never, totality enforced as a FAULT not a silence); `scripts/measure_extension_cost.py` measures what residence costs by spawning each server (37 stdio tool schemas = 31,636 B ≈ 7,909 tok/request); `scripts/goose_profile.py --check` compares policy to live state (0 agree / 1 fault / 2 owner-owed; 9 resident against policy today). The switch is the harness's own `--no-profile`, measured two-sided. |  |
| 2026-10-17 | Plugin verdicts (the row above, converted) | ✅ **REGISTERED - D-3057.** The survey is now a register of verdicts: ADOPT ruff+mypy rails and mcp-read-pdf (repaired, on_demand); TRIAL ripwire pinned/read-only against the measured excerpt truncation; REFUSE document-conversion, ebook/bibliography, byte-equality dedup, filesystem watch and second-home memory/SQL surfaces. The gap found is WIRING (`just ask` grounding), not a download. |  |
| 2026-10-17 | Local tool-calling roster (owner's question) | ✅ **DECIDED - D-3058, with one test still owed.** "Only gemma can tool-call" is RETIRED by the D-2549 measurement (7/8 served models drove a 3-call loop). Two candidates named and NEITHER promoted: MiniCPM5-2B (fastest, 131k) and Ornith-1.5-9B (262k). Qwen3.5-9B has no measured use and its name is retired everywhere; llmfit's top pick (DeepSeek-R1-0528-Qwen3-8B) is REFUSED - a hardware-fit score is not a loop measurement. T-187 owes the two-step/two-tool discrimination. |  |
| 2026-10-17 | llmfit's capability tags vs a MEASURED loop (the owner's "market research with llmfit") | ❌ **THE TAGS ARE INVERTED ON THIS ROSTER.** llmfit 0.9.38 carries 5,103 models and tags 1,259 `tool_use`, but of the models this machine SERVES only ONE carries the tag: Qwen3-Coder-30B-A3B (the SLOWEST loop driver measured, 79.9 s, DELEGATE-002). `gemma-4-E4B` is tagged `caps=[]` and `MiniCPM5` is tagged `caps=[]` - the two fastest models that actually completed the 3-call loop (14.3 s and 2.1 s). Filtering `tool_use` and <=16B outside merges/repacks returns TEN entries, every one a `tiny-random`/testing repo. Its top recommendation (DeepSeek-R1-0528-Qwen3-8B, score 95.3) is a hardware-FIT score at an 8,192-token estimate. ⇒ llmfit is usable as a HARDWARE-FIT oracle and NOT as a capability oracle; D-3058 stands, and T-187 is the only instrument that can rank a loop. |  || 2026-10-17 | llmfit's capability tags vs a MEASURED loop (CORRECTION of the row above) | ⚠️ **THE CLAIM WAS TOO STRONG; THE CONCLUSION SURVIVES.** The tag is PER-REPO and a quantisation DROPS it: `google/gemma-4-E4B-it` carries `['vision','tool_use']` while six quantised variants - including the served `MLX-4bit` - carry `caps=[]`. So "gemma-4-E4B is tagged caps=[]" was true only of the variant, and "MiniCPM5 is tagged caps=[]" was an ABSENCE misread as a tag: MiniCPM5 is not in the catalogue at all. ALSO MEASURED: FOUR of the eight served models are absent from llmfit entirely (MiniCPM5-2B, Ornith-1.5-9B, Ornith-1.5-35B-A3B, Qwen3.8-27B), so the fit oracle covers HALF this roster. What survives unchanged: on the repos this machine serves, the only `tool_use` tag belongs to the SLOWEST loop driver (Qwen3-Coder-30B, 79.9 s). ⇒ llmfit remains a FIT oracle, not a capability oracle - now with its coverage and its tag mechanics stated. D-3061. | temp/llmfit_fit.json |
| 2026-10-17 | Qwen3-Coder-class models faster/better at tool use, and "is there a capability oracle" | ✅ **DECIDED (D-3061): DOWNLOAD NOTHING THIS CYCLE, and the oracle question is answered by a declared ladder.** (a) No drop-in FASTER model exists in this class on this hardware: Qwen3-30B-A3B-Instruct-2507 is the same 30.5B MoE shape and llmfit estimates the IDENTICAL 59.3 tok/s at its 8192-token cap - while the model it would replace measured 79.9 s for a 3-call loop. Speed comes from the SHAPE (3B active), which we already own, and the models that beat it on a loop (MiniCPM5-2B 2.1 s, Ornith-9B 11.5 s) are already served. (b) The catalogue's own top-50 of `tool_use` + fits + <=40B is 32 distinct families in 50 rows, 20 distillation repos, and FIVE quantisations of the same #1 (DeepSeek-R1-0528-Qwen3-8B) - a REASONER, the worst loop shape, since it spends tokens before a tool call. A duplicate-inflated, distill-inflated, reasoner-topped ranking is not a shortlist. (c) The only real upgrade path is QUALITY at equal speed: Qwen3-30B-A3B-Instruct-2507 publishes BFCL-v3 65.1 and tau2-retail 57.0 with long-context retention 89.1 avg at 128k vs 76.9 for the old 30B-A3B - a candidate, gated on T-187 and priced at 30.5 GB. (d) ORACLES: only `measure_subagent_loop` gates a promotion; llmfit is fit-only; BFCL / tau2-bench / SWE-bench-Verified are PRIORS. Refused as evidence: parameter count, catalogue tags, card prose, vendor demos, estimated_tps-as-loop-time. | config/model_oracles.yaml; governance/evidence/LLM_CANDIDATE_20261017_Qwen__Qwen3-30B-A3B-Instruct-2507.json |
| 2026-10-17 | Session/extension model — mid-session profile switching vs task-labelled sessions (owner's question) | ✅ **ANSWERED BY ONE MEASURED ASYMMETRY, not by preference.** The two switches are not equivalent: `enabled:` is read at BIRTH (BUG-873 limb b, proven from `sessions.db`), and the only runtime switch (`extensionmanager.manage_extensions`) advertises **`disable` + `install`** — it can SHED a tool, never GAIN one. So mid-session switching is a ONE-WAY DOOR and cannot be the primary mechanism: **the act labels the session and the profile is chosen at birth**, which is what `config/extension_profiles.yaml` already declares (workshop / research / documents / recall / web / sandbox / everything, plus delegate profiles review / sweep / extract). Continuity is not lost, because this OS's memory is the REGISTERS AND RECEIPTS (`memory` is always resident, `chatrecall` is on-demand, and the handoff/decision/bug registers are the durable record — D-3036), and a NEW session is cheap when its opening bytes are stable (25.01x prefix cache, BUG-872). ONE lever left, now declared: `core` (the `always` set alone) — switching the default frees **5,633 tok/request** (filesystem 3,727 + gitmcp-mcp 1,906, both duplicating `developer.shell`), and it is an OWNER act because it edits the harness home and takes effect in the NEXT session. |
| 2026-10-17 | "2507" — what the D-3061 row actually names, and what it is NOT | ⬜ **CLARIFIED; STILL NOT A PURCHASE.** The candidate is **Qwen3-30B-A3B-Instruct-2507** — the *Instruct* MoE, a DIFFERENT model from the generator this pipeline runs (**Qwen3-Coder-30B-A3B-Instruct-MLX-4bit**); "2507" is a release-date suffix, not a version of the coder. Its numbers (BFCL-v3 **65.1**, τ²-retail **57.0**, long-context retention **89.1 avg @128k** vs **76.9** for the older 30B-A3B) are EXTERNAL published priors — `machine_truthful: false` in `config/model_oracles.yaml`, i.e. they may decide what is worth DOWNLOADING and may never gate a promotion. The claim is **quality at equal speed**, not more speed: the shape is the same 3B-active MoE and llmfit estimates the IDENTICAL **59.3 tok/s** at its 8192-token cap. **30.5 GB** is the priced fit, not a purchase, and nothing was downloaded this cycle. The gate is T-187's two-step/two-tool fixture — a single 3-call read does not rank a model. |
| 2026-10-17 | pstack (cursor/plugins) + its explainer video — "adapt, reference or integrate?" | ⬜ **REFERENCE + PARTIAL ADAPT; REFUSED AS A BUNDLE.** pstack is 54 skills / 23 playbooks / 2 agents / 24 principles, MIT, manifest on the `agent-plugins.org` (Open Plugins) schema. MEASURED: installing it wholesale adds **2,676 description tokens to EVERY request** (54 frontmatter descriptions; 48,269 tokens of content on demand) — half the extension tax just removed, for skills that would then need keeping in sync with our own decisions. Four ideas are worth porting as OUR OWN single skills: `prove-it-works` (demonstrate an artefact, never assert it), `benchmark-checklist` (vet a number: limiter, repeats, end-to-end — this is D-3061's ladder in plain words), `deslop`/`unslop` (C12/C19/C20 as a procedure), `interrogate` (N models try to break a diff — R5 done properly). REFUSED: the `poteto-mode` 23-playbook router (a second routing surface beside `resolve_route`/`capability_registry` = two homes for one decision), and the Cursor-specific fleet (C25). The YouTube link is the same artefact, not a source. | governance/HANDOFF_20261016_LANES_AND_MEASUREMENT.md#1f
| 2026-10-17 | "can llmfit check ALL HuggingFace models, and is there anything better — including in OMLX?" | ✅ **NO, IT CANNOT, AND THE HARNESS ALREADY HAS THE BETTER DISCOVERY TOOL (used for the first time 2026-10-17).** llmfit is a FIT oracle over a bundled catalogue (5,103 models, `llmfit update` refreshes it) plus `hf-search` — **GGUF only**, i.e. the format this machine does NOT serve. Its roster coverage is 4/8 and its `estimated_tps` is an 8,192-token-cap model (D-3061). `goose local-models search "<query>"` returns LIVE HuggingFace results for **GGUF *and* MLX**; MEASURED: 8 MLX repos for "Qwen3-30B-A3B MLX 4bit", including `Qwen3-30B-A3B-Instruct-2507-MLX-4bit` (lmstudio-community) and `mlx-community/Qwen3-30B-A3B-Instruct-2507-4bit` — the D-3061 candidate IS available in MLX 4bit; nothing downloaded. Caveat from the tool's own output: `MLX support was not compiled in`, so it can FIND MLX but `local-models download` is GGUF-only (a fetch stays `hf`/`huggingface-cli`). OMLX itself is a SERVING surface (`/v1/models` max_model_len, `~/.omlx/model_settings.json`, `stats.json#total_requests`) and knows nothing about HuggingFace. ⇒ discovery has an owner now; the ladder is unchanged: discover → FIT → PRIOR → **MEASURE THE LOOP** (the only gate). | `goose local-models search`; config/model_oracles.yaml
| 2026-10-17 | goose's own plugin + hook surfaces — are they useful for extension profiles? | ✅ **YES, AND ONE OF THEM IS THE TRIGGER T-190 SAID WAS MISSING.** (a) PLUGINS: `plugin.json` + `skills/` + `hooks/hooks.json`, formats Open Plugins or Gemini extensions, discovered from `~/.agents/plugins/`, installed with `goose plugin install <git-url>` (`--auto-update` rate-limited), disabled via `disabledPlugins` in `~/.config/goose/settings.json`. A plugin is a DISTRIBUTION container — worth it only for anything we intend to share; it grants no residency. (b) HOOKS: `SessionStart`, `SessionEnd`, `UserPromptSubmit`, `PreToolUse`, `PreToolUseResult`, `PostToolUse`, `PostToolUseFailure`, `BeforeReadFile`, `AfterFileEdit`, `BeforeShellExecution`, `AfterShellExecution` — with `on_failure` policy and payload on stdin. **`SessionStart` is the birth receipt, and `PreToolUse`/`PostToolUse` are the toggle receipt** T-190 owes (the toggle is model-driven, so the trigger must be the tool call, not a config diff). NOT YET BUILT: the hooks themselves. | `goose-docs.ai/docs/guides/context-engineering/plugins`, `/hooks`; `goose plugin --help`
| 2026-10-17 | "who picks the extension profile — the LLM/agent, or me by hand? do I keep one session per profile?" — cross-examined against Claude Code, Gemini CLI and the tool-retrieval literature | ✅ **NOBODY PICKS: THE SYSTEM RESOLVES, AND SPECIALISATION MOVES TO WORKERS (D-3065).** Peer evidence, READ not recalled: Anthropic's Agent Skills preload only `name` + `description` and read the body on demand (progressive disclosure); Anthropic's engineering posts state that loading all tool definitions upfront is what "overloads the context window" and that agents scale by NOT doing so (Sep 11 2025 / Nov 04 2025); Claude Code's own docs say each subagent runs "in its own context window with a custom system prompt, **specific tool access**, and independent permissions", that Claude delegates by matching the subagent's DESCRIPTION, and that it WARNS when non-builtin subagent descriptions exceed **15,000 tokens** (measured text, docs.claude.com/en/docs/claude-code/sub-agents). Gemini CLI's `extensions` are a distribution/install surface (`gemini extensions list/install`) — the same lesson as goose plugins: packaging ≠ residency. The academic line is consistent and is about RETRIEVAL rather than static sets — arXiv 2025-03-03 "Retrieval Models Aren't Tool-Savvy: Benchmarking Tool Retrieval for LLMs", plus 2026 set-level and budget-aware tool-retrieval work — i.e. picking the right tools per task is a studied problem, which is exactly why a HAND-MAINTAINED profile list is the wrong owner. ⚠️ NOT VERIFIED THIS SITTING: Codex's `config.toml` profile mechanism (the config doc fetch returned nothing), so it is cited as evidence neither way. ⇒ Confirms D-3065: deterministic resolution at birth, a `core`-cheap default, delegation for depth. The peer gap we do NOT close yet is true progressive disclosure — MCP tool schemas are static per session in goose, so `core` + delegate is our faithful approximation. | docs.claude.com/en/docs/claude-code/sub-agents; anthropic.com/engineering/equipping-agents-for-the-real-world-with-agent-skills; anthropic.com/engineering/code-execution-with-mcp; export.arxiv.org |
| 2026-10-17 | THE CANDIDATE REGISTER — "is there a HuggingFace model worth fast-tracking for the agent workload, and what decides between them?" (owner's question, after DELEGATE-002 was retired) | ⬜ **SIX NAMED, NONE PROMOTED, ONE INSTRUMENT OWED — and the instrument, not the roster, is the blocker (T-187).** Every entry carries a STATE and the reason it has it; none carries a slot. **(1) Qwen3-30B-A3B-Instruct-2507** — 30.5 GB, the same 3B-active MoE shape the pipeline already runs, so its claim is QUALITY AT EQUAL SPEED, not more speed: published BFCL-v3 65.1 / τ²-retail 57.0 / long-context retention 89.1 avg @128k vs 76.9 (PRIORS, `machine_truthful: false`). Available in MLX 4-bit (lmstudio-community + mlx-community seen 2026-10-17); reach: AWQ 213,667 downloads, MLX builds 20,277 + 12,861 — reach is not evidence. NOT the coder: "2507" is a release suffix. **UNMEASURED.** **(2) Devstral-Small-2-24B-Instruct-2512** — 15.1 GB dense, agentic-CODING lineage (SWE-bench), MLX 4-bit 11,130 downloads. Its lane, if any, is code work and review, never the pipeline generator (a dense 24B is outside the 3B-active cost model). **UNMEASURED.** **(3) Hermes-4-14B** — function-calling tuned, but the only MLX build found is an ABLITERATED derivative one ungoverned hop deep (upstream a Qwen3-14B derivative): a provenance that cannot be stated is not admissible into a stamped lane. **REFUSED.** **(4) granite-4.0-h-small** — ~5 GB, 185 downloads, no published loop numbers: present because it is CHEAP TO MEASURE, not because it is promising. **UNMEASURED.** **(5) GLM-4.5-Air** — 106B, outside the ~24 GB delegate budget, so it cannot be measured on this machine at all: a candidate that cannot be measured is not a candidate. **REFUSED.** **(6) "only gemma can do multi-turn"** — already REFUTED by D-3058 (7/8 drove a 3-call loop) and retired in this register's D-3058 row. **WHAT DECIDES BETWEEN THEM IS NOT A BENCHMARK AND NOT A DOWNLOAD COUNT:** `scripts/measure_subagent_loop.py`'s TWO-STEP / TWO-TOOL fixture — two tools with a DISTRACTOR, two DEPENDENT steps, an expected answer only the second tool's output can produce, the same served set, and a receipt carrying TTFT and DECODE RATE per step (T-187). A single trivial read ranks nothing: it passed a 2B model. Until that fixture lands, `AGENT_LOOP_FAST` / `AGENT_LOOP_WORKHORSE` stay undeclared and nothing is downloaded (D-3061). | config/model_oracles.yaml; governance/evidence/LLM_CANDIDATE_20261017_Qwen__Qwen3-30B-A3B-Instruct-2507.json; config/task_register.yaml#T-187 |

| 2026-10-18 | Reference sweep (owner's list): NCM, HybridAgent, Mercury, OpenAI reasoning guide — "adapt, reference or ignore?" | ✅ **ALL FOUR ASSESSED — ZERO ADOPTED, TWO TRACKED, ONE KNOB MIRRORED, ONE REFUSED.** **(1) NCM** (arxiv 2610.14162, `HazyResearch/ncm`) — **TRACK ONLY, not adopt.** No measured applicability to Maxwell's cluster-before-extract (S1.5) or convergent-FB (S2) lanes; revisit only if the FB-retrieval lane shows a measured recall gap, never on the paper's own numbers. **(2) HybridAgent** (arxiv 2610.18861, `togethercomputer/HybridAgent`) — **TRACK ONLY.** A cloud-oriented agent scaffold; on-lane use conflicts C1/C3 (sovereignty); nothing to port that D-3065 doesn't already own. **(3) Mercury** (inceptionlabs.ai, introducing-mercury) — **REFUSED as a dependency.** Speed-only headline, closed weights + cloud, conflicts C1/C3; no deterministic or ontology value. **(4) OpenAI reasoning guide** (developers.openai.com, api-mode=responses, `reasoning`) — **MIRROR THE KNOB, NOT THE VENDOR.** `reasoning_effort` (low/medium/high) is the same dial Maxwell already owns as R7 `temp=0.0` + per-lane model routing (D-2549/D-3058); the guide is advisory for *how to budget thinking per task*, never a dependency or an on-lane surface. | arxiv.org/abs/2610.14162; arxiv.org/abs/2610.18861; inceptionlabs.ai; developers.openai.com |
| 2026-10-18 | Two YouTube videos (transcript-first via the YouTube Transcript extension, now the DEFAULT for video assessment) | ✅ **ONE TRACK (directly relevant), ONE ADVISORY (non-transferable specifics).** **(1) `KZdY2a5IbOw` — "OMLX + Splash: Run MLX LLMs 5x Faster on a Mac" (Joe Maddalone).** OMLX 0.7.1-RC1 serves **Splash (Inko AI) as an external engine** → ~5x decode on the *standard* MLX Qwen3.6-35B-A3B (no custom model), via a **Dflash-2 companion draft model** (`use_external_engine=Splash` + the draft model downloaded). **TRACK: directly relevant** because Maxwell serves through OMLX (`maxwell_omlx`); this is a SERVING-SPEED optimization, not an ontology change. Action owed (advisory, NOT now): pin OMLX ≥0.7.1 stable and re-benchmark the served generator's decode when it lands — same model family, no C1/C2/C3 cost. **(2) `h_KqS4GtU3I` — "How I Got Frontier Performance on 16GB VRAM (Qwen 3.8 27B)" (Kai).** The benchmark-vs-card gap is ONE template line: `reasoning_effort=medium` receives **no instruction** (the chat template only writes text for `low` and `x-high`), so most guides silently drop ~6 Artificial-Analysis points; `x-high` is the leaderboard default. Transferable lessons (already Maxwell's shape): *treat reasoning effort as a DIAL not a fixed setting*, and *multi-token prediction is where most of the speed comes from*. **ADVISORY only**: the 16GB-NVIDIA specifics (Swift 1.5 overthinking reduction, 8-bit vs 4-bit KV-cache sizing, 250k-token windows) do **not** transfer to Maxwell's Apple-Silicon/MLX stack. | youtube KZdY2a5IbOw; youtube h_KqS4GtU3I |
| 2026-10-19 | Non-autoregressive generation family — DELTA on the owner's list (Meta LCM, DiffusionGemma 26B-A4B-it, LLaDA/ORL 2.1 mini, RTX-50 bandwidth); NCM + Mercury were already TRACK/REFUSED 2026-10-18 | ✅ **SAME FAMILY AS NCM — CONCEPT ON-TARGET, ZERO ARTIFACT RUNNABLE TODAY.** The whole family trades a little quality for a lot of decode speed via parallel / non-autoregressive generation — which is EXACTLY Maxwell's #1 measured inefficiency (delegate decode latency: Qwen3-Coder 79.9 s / 3-call loop, D-3058; cold-load TTFT 42–134 s). But the serving stack (OMLX/MLX) is autoregressive-only, and every member needs a bespoke non-AR sampler — none exists in evidence. **(1) Meta LCM** (2412.08821) — **REFERENCE.** Concept/sentence-level granularity in SONAR embedding space is the closest published analogue to Maxwell's cluster-before-extract FB granularity (S1.5), but it is an embedding-space research model with no local serving path and no MLX port. **(2) DiffusionGemma 26B-A4B-it** (google/diffusiongemma-26B-A4B-it) — **THE ONE CONCRETE OPEN-WEIGHTS CANDIDATE** (Apache 2.0; 25.2B total / 3.8B active MoE = the same 3.8B-active budget shape as the Qwen3-Coder-30B-A3B generator). **GATED, NOT ADOPTED:** (a) it is a discrete-DIFFUSION decoder (256-token canvas, EB sampler) — no OMLX/MLX serving path is confirmed; (b) its OWN card shows quality a STEP DOWN from the AR Gemma 4 26B A4B (MMLU-Pro 77.6 vs 82.6, AIME 69.1 vs 88.3, Tau2 56.2 vs 68.2) — the speed buys the drop, and Maxwell will not swap quality for speed on the generator/verifier lanes; (c) no MLX port confirmed. It enters the SAME gate as the candidate-register row above (T-187 two-step/two-tool loop + an MLX/OMLX non-AR serving path + a red-loop speed receipt vs the AR generator). **(3) LLaDA / ORL 2.1 mini** — **TRACK.** Masking-based large-language diffusion, same family; the mini variant is plausibly budget-sized, but no MLX port is confirmed and the gate is identical. **(4) RTX-50 memory bandwidth** — **NOT RELEVANT.** Maxwell serves Apple-Silicon MLX, not CUDA; a GDDR7 bandwidth table is a C24/C26 hardware-adaptive data point for a hypothetical CUDA future, never a decision now. ⇒ Nothing downloaded this cycle; the family is TRACKED as the most promising DECODE-SPEED direction, gated on a non-AR serving path + T-187 (D-3061). | arxiv.org/abs/2412.08821; huggingface.co/google/diffusiongemma-26B-A4B-it; blog.google/…/diffusion-gemma-faster-text-generation; en.wikipedia.org/wiki/GeForce_RTX_50_series |


---

## SCATTERED RESEARCH — CONSOLIDATED INDEX (2026-10-18, owner-asked aggregation)

> The owner asked "did you aggregate all tracked research potential developments from all archive and old
> project folders worth keeping?" Answer: the dated evaluation rows above were kept in this register, but the
> OLDER per-topic research docs lived scattered across `governance/`, `research/` and `governance/frontier_audit/`.
> This index is the aggregation: ONE line per scattered doc — its date, its verdict, and the pointer to the full
> receipt — so the question "what did we research, and what did we decide" is answered once, here, and never
> re-asked per session. Full docs are NOT copied in: a pointer preserves the receipt without bloat (C28).

| Doc | Date | Verdict (one line) | Full receipt |
|-----|------|--------------------|--------------|
| MARKET-RESEARCH-2026-08-09 | 2026-08-09 | Speed/accuracy sweep: continuous batching (4-8x), KV-cache prefix sharing, pipeline parallelism, merge CRIBS+classify → mostly folded into R-01/R-02/R-07 and the rejected table. | `governance/MARKET-RESEARCH-2026-08-09.md` |
| MARKET-RESEARCH-QWEN3.8-HARNESS | 2026-08-14 | Qwen3.8-27B MLX-4bit available (16.08 GB); harness landscape → KEEP goose, adopt Aider/Open WebUI/smolagents as daily drivers. | `governance/MARKET-RESEARCH-QWEN3.8-HARNESS-2026-08-14.md` |
| S4_MODEL_RESEARCH | 2026-08-30 | **Q4 vs Q8 A/B (measured, live OMLX): Q4 is 2.8× SLOWER and 31 pp LESS accurate (62.5% vs 93.8%). Keep `gpt-oss-20b-MXFP4-Q8`; no last-month model beats it.** | `governance/S4_MODEL_RESEARCH_2026-08-30.md` |
| RETRIEVAL-RESEARCH | 2026-09-02 | Retrieval stack (FTS5 + sqlite-vec + RRF + graph BFS) verified live; USearch/TurboVec/LightRAG/ColBERT/GraphRAG/RAPTOR/zvec/memvid all deferred with reason → already in R-04..R-13 + rejected table. | `governance/RETRIEVAL-RESEARCH-2026-09-02.md` |
| MARKET_RESEARCH_20260917 | 2026-09-17 | 12 method candidates (A1-A12): statistical stop-rules (2607.08522), Krippendorff's α over gold_4axis, judge datasheets (2606.15610), harness sensitivity (2605.26731), RAGChecker/Ragas recall decomposition, Argilla annotation, contamination audit (2502.14425), response normalisation, quant A/B instrument (2609.18005), DSPy re-open discipline, ImpossibleRubrics. **ADOPT as PATTERNS, not dependencies.** | `governance/MARKET_RESEARCH_20260917.md` |
| MARKET_RESEARCH_20260921 | 2026-09-21 | oMLX pin dev2 (dev4 startup bug), Lightning MTP for S2, oQ4e quant A/B, prompt-cache thrash flags (`cache.enabled:true` AND `gdn_ssd_split`), `active_provider:custom_deepseek` bug (DELEGATE-001). | `governance/MARKET_RESEARCH_20260921.md` |
| MARKET_RESEARCH_20260922 | 2026-09-22 | Engine eval: **KEEP oMLX** (only M1 engine); REJECT `splash` (M3+ gate); REJECT `turbo-fieldfare` (single model); REFERENCE `mlx-dspark` (self-calibration methodology). | `governance/MARKET_RESEARCH_20260922.md` |
| MARKET_RESEARCH_20260922_M1 | 2026-09-22 | **mlx-dspark RUNS on M1 but speculative decode is a NET LOSS (0.55–0.93×). D-332: community benchmarks outrank vendor claims.** | `governance/MARKET_RESEARCH_20260922_M1.md` |
| MARKET_RESEARCH_20260922_PIPELINE | 2026-09-22 | `nano-graphrag` MUST-REFERENCE (local graph store), LightRAG ADAPT, `fastembed-rs` reranker SHOULD, CoALA/ReAct/Reflexion as formal orchestration basis. | `governance/MARKET_RESEARCH_20260922_PIPELINE.md` |
| MARKET_RESEARCH_ONTOLOGY | 2026-09-19 | **The ontology candidates (R1-R20), the deepest scattered doc: R1 entailment/definition-anchored classification ADOPT; R3 BCTTv1 ADOPT as template; R4 inter-annotator agreement gate ADOPT; R5 label-error detection ADOPT; R6 OntoClean ADAPT; R8 SHACL ADOPT (already 60% built); R10 selective classification ADOPT; R12 PROV-O ADAPT; R13 truth discovery ADAPT; R15 QuRating ADOPT; R16 FineWeb ADOPT; R17 Saracevic relevance REFERENCE; R19 constrained clustering DEFER; R20 weak supervision DEFER.** | `governance/MARKET_RESEARCH_ONTOLOGY_20260919.md` |
| MARKET_RESEARCH_TOOL_BENCHMARK | 2026-10-06 | Knowledge-layer tool stack: `yt-dlp` acquire, `mlx-whisper` transcribe, Docling+Pandoc convert, OpenKB read-only benchmark (copy its lint rules, never a dependency). | `governance/MARKET_RESEARCH_TOOL_BENCHMARK_20261006.md` |
| MARKET_RESEARCH_20261002 | 2026-10-02 | D-2767 S4 recommendation; D-2768 **Splash is model-scoped, NOT a general GGUF runner** (Splash A/B moot); D-2771 Prism Ternary Bonsai 2 not worth testing. | `governance/MARKET_RESEARCH_20261002.md` |
| MARKET_RESEARCH_20261015 | 2026-10-15 | Delegation axis: engines (Magnitude → worth a slot, not a migration; TensorFold/PMetal/vllm-swift WATCH); models (Ternary-Bonsai-2 REFUSE fork-loader, Ornith-1.5-35B WATCH no-license, Qwen3.8-35B-A3B REFUSE 71.9 GB, LFM2.5-24B-A2B WATCH non-OSI, embeddinggemma-2 high-risk swap); harness = C25 front-end. | `governance/MARKET_RESEARCH_20261015.md` |
| RESEARCH_RUNNER | 2026-10-15 | Infrastructure, not a candidate: `pipeline/research_run.py` ends "child subagent cancelled by a new message" (6/7 lost); BUG-811 filed. | `governance/RESEARCH_RUNNER_20261015.md` |
| CHUNKING_RESEARCH (frontier_audit) | 2026-09-29 | **KEEP the current chunker** (no rip-and-replace); re-chunk verification WORKS. | `governance/frontier_audit/CHUNKING_RESEARCH_20260929.md` |
| PRIMITIVES_DEPLOYMENT_RESEARCH | 2026-10-12 | Knowledge-layer primitives: current direction is AHEAD of the 2026 frontier; target = a per-turn primitives context compiler; BUG-712 is architectural, not wiring. | `research/PRIMITIVES_DEPLOYMENT_RESEARCH_20261012.md` |
| SURGICAL_KNOWLEDGE_EXTRACTION | 2026-10-10 | Surgical on-demand extraction: ReAct/Toolformer decomposition, multimodal (video/audio/image) extraction, streaming feeds. | `research/SURGICAL_KNOWLEDGE_EXTRACTION_20261010.md` |
| TAXONOMY_EVOLUTION_TOOLING | 2026-10-04 | Drift/label-promotion tooling: River, Evidently, PSI, cleanlab (challenger audit), pySHACL, weak supervision (Snorkel); **blocking prerequisite: `menu_hash` NULL on 7,995/7,995 rows — drift across menu versions is undefined until backfilled.** | `research/TAXONOMY_EVOLUTION_TOOLING_20261004.md` |
| COLLABORATION_CONTINUITY_CORTEX | 2026-10-12 | 3-tier continuity (session-side / repo-side / context compiler) — drift-proof project memory. | `research/COLLABORATION_CONTINUITY_CORTEX_20261012.md` |
| D-B_PARAPHRASE_PATH_SPEC | 2026-10-11 | Design spec (BUG-705 recall fix), not research. | `research/D-B_PARAPHRASE_PATH_SPEC_20261011.md` |
| LAYER2_RETRIEVAL_CONTRACT | 2026-10-11 | Design spec (Layer-2 retrieval contract), not research. | `research/LAYER2_RETRIEVAL_CONTRACT_20261011.md` |
| STATE_MACHINES_GUARDRAILS | 2026-10-12 | State machines as the determinism backbone — RECOMMENDATION (owner gate), formalizes an existing pattern, no new dependency. | `research/STATE_MACHINES_GUARDRAILS_20261012.md` |
| VERIFIER_MODEL_SURVEY | 2026-10-12 | Verifier model survey — S5 stays DeBERTa (D2298). | `governance/VERIFIER_MODEL_SURVEY_20261012.md` |
| REPRESENTABILITY_SWEEP | 2026-09-23 | Representability sweep over the corpus. | `governance/REPRESENTABILITY_SWEEP_20260923.md` |
| cleanlab_label_audit / nli_label_audit | 2026-10-xx | Label-audit runs (cleanlab challenger + NLI audit). | `governance/cleanlab_label_audit.md`, `governance/nli_label_audit.md` |
| BORP_FEEDBACK_ASSESSMENT | 2026-10-13 | BORP feedback assessment. | `governance/BORP_FEEDBACK_ASSESSMENT_20261013.md` |
| INTAKE_ASSESSMENT | 2026-10-14 | Intake/curator assessment. | `governance/INTAKE_ASSESSMENT_20261014.md` |
| MARKET_RESEARCH_20261021 | 2026-10-21 | Agentic-RAG video audit (turbopuffer "RIP vector DB"): **MAXWELL ALREADY AT FRONTIER** (Keyword/FTS5/Vector/Hybrid-RRF/Graph/Agentic all shipped in retrieve.py); D-3118 dual-identity (lexical + embedding) independently confirmed; REFERENCE ColBERT late-interaction + Frames/Enterprise-RAG-Bench as eval harnesses; DEFER hop-count routing. | `governance/MARKET_RESEARCH_20261021.md` |
| MARKET_RESEARCH_20261021_KARPATHY | 2026-10-21 | Karpathy "99% use AI wrong" (beamnxw): **CONFIRMATION ONLY** — context-window=working-memory + distraction-degrades-accuracy validates selective verified-extraction injection; search/tool-use = "most useful tool" (already shipped). REFERENCE context-hygiene framing; no new technique. | `governance/MARKET_RESEARCH_20261021.md` |

**Net of the aggregation:** 27 scattered research docs indexed in one place. The two genuinely-NEW candidate families
that were NOT yet reflected in this register's P1/P2/P3 rows are (a) the **ontology R1-R20 set** and (b) the
**taxonomy-evolution tooling** (River/Evidently/cleanlab/pySHACL/weak-supervision). Both are now named here with their
receipts; neither is promoted to a numbered row because their adoption gates are decisions (SHACL is the only one
already 60% built — `config/taxonomy_shacl.ttl`), not research. No new dependency is implied by this index; it is a
recall map, not a purchase order.


---

## 2026-10-25 — EVALUATION: Recursive Flint (R-14) — MLX/OMLX vs Ollama availability, and the verdict

**The question asked:** is `RecursiveSI/flint` available for the MLX / OMLX inference engine, or can it be as fast in
Ollama? Every line below is a reading taken 2026-10-25; nothing is from memory (D-3109).

### 1. What the model IS (from the repository, not the tag metadata)

`config.json` → `architectures: ["FlintForCausalLM"]`, **`model_type: "flint"`** — a CUSTOM architecture, not a
Llama/Qwen shape. 49 layers (2 dense + 47 MoE), 256 routed experts (6 selected + 1 always-active shared), sliding
window **513**, 14 full-attention layers with **no positional encoding** (`no_rope_layer_indices`), per-head QK
RMSNorm + **learned per-head attention sinks**, `router_score_function: sigmoid`, `softmax_type: learnable`,
vocab 150,144, ctx 262,144. BF16 = 39,785,287,456 params / 79.6 GB in 15 shards. License Apache-2.0.

The model card says, verbatim: *"Flint runs on one B300 or H200 GPU per replica with the SGLang kit in `sglang/`.
**Transformers modeling code is not included yet.**"* and *"Quantized variants are prepared separately for NVIDIA
and Apple Silicon runtimes."* Note the trap: the HF repo metadata says `library_name: transformers` /
`AutoModelForCausalLM`, but **no `modeling_flint.py` is in the repo** — the tag is an autoloader alias, not shipped
code. Claiming "it has Transformers support" from the tag alone would be a false reading.

### 2. MLX / OMLX — available, but NOT through the engine installed here

- **`mlx-lm` has first-class Flint support**: `mlx_lm/models/flint.py` exists at HEAD; the PR *"Recursive Flint model
  support"* merged **2026-10-21**; a further perf PR (*"Skip fully masked key tiles in Flint sliding-window prefill"*)
  is **still OPEN (2026-10-24)** — i.e. the support is real but still stabilising.
- **A validated MLX conversion exists**: `mlx-community/flint-mixed-3-4bit` (lastModified 2026-10-22, 768 downloads) —
  mixed 3/4-bit (3-bit on the expert `switch_mlp` matrices, 8-bit embed), 4 shards, ships `eval_kl.py` (a KL-divergence
  quality check, not just a convert-and-hope). Plus community MLX builds (`pgmharikrishnan/Flint-MLX-Serve-*`,
  `dima6312/...-MLX-4bit`).
- **BUT the engine in this repo cannot load it today.** MEASURED: `/usr/local/bin/python3` carries **mlx-lm 0.31.3**,
  and `flint` is **NOT** in its 118 model modules (`import mlx_lm.models; 'flint' in …` → False). PyPI latest is
  **0.32.2**. So OMLX would need an mlx-lm upgrade (0.31.3 → ≥0.32.x) before `flint` resolves at all.
- **The fast MLX path is Recursive's own engine `rec`**, and it is hardware-gated: `rec` claims **1.4–2.6× llama.cpp
  throughput on M4 Pro**, but its stated requirements are *"Apple Silicon Mac with an **M4 Pro, M5 Pro, or M5 Max**"*
  and *"At least **48 GB** unified memory"*, and it is *"optimized for **single-session** usage"*. **This machine is an
  Apple M1 Max, 64 GB** — the M1 Max is not in `rec`'s supported list, and single-session-only excludes a multi-model
  pipeline anyway.

### 3. Ollama — YES, measured, and it is already the fastest *simple* path

Official GGUF ships from Recursive (`RecursiveSI/flint-int4-gguf`, `flint-nvfp4-gguf`) and upstream support exists
(`ggml-org/Flint-GGUF`). Community numbers, quoted with their source:

| Reading | Hardware / runtime | Number | Source |
|---|---|---|---|
| Short prompt | M5 Pro Mac mini 64 GB, **Ollama 4-bit** | **115 tok/s** | HF discussion #15 (@pratikgx) |
| 20K-token codebase | same | read in 11 s, then **87 tok/s** writing | #15 / #8 (@pratikgx) |
| Full ctx, NVFP4 GGUF | RTX Pro 5000 48 GB, llama.cpp | ~26 GB VRAM, **~115 t/s** | #17 (@curiousily) |
| Memory fit | 4-bit | int4 MLX 22.6 GB → ~24 GB total; Q4_K_XL 25.1 → ~27 GB; Q3 fits 24 GB | #8 (@localllmrig) |

So **"as fast in Ollama?" → yes; 87–115 tok/s**, entirely local, on exactly this machine class (64 GB Apple Silicon).
MLX/`rec` would be *faster*, but not on an M1 Max and not multi-session.

### 4. The blockers that decide it (this is the part that matters)

1. **R7 conflict — the decisive one.** Recommended generation is **temperature 1.0, top-p 0.95, top-k 20**; the card
   even says the server applies these when a request omits them. Maxwell's IRON RULE **R7 = temp 0.0 on all
   generation scripts**. The pipeline's determinism/reproducibility rests on R7 (D-3143 re-mints a pin precisely
   because a *byte* move invalidates a certificate). Running Flint at 0.0 is off its trained operating point; running
   it at 1.0 breaks R7. Either way it cannot hold a pipeline generator/classifier role.
2. **Tool calling is the model's known weak spot and needs grammar constraints.** Measured in HF #11 (@Nav8ha):
   with `--grammar none`, Flint called a `read` tool with `path` instead of `filePath` on 2 of 3 seeds; in OpenCode
   with a 3-bit MLX build **41 of 85 tool calls failed**; adding a schema grammar + all four EOS stop tokens took it
   to **0 of 50 failures with no decode slowdown** (mlx-vlm PR #2571). HF #19: *"speed is impressive, but tool call is
   disaster."* HF #12: it re-plans repeatedly and inspects unrelated files instead of calling an already-supplied
   tool; rec's MLX server accepts `grammar:"flint"` + `max_tokens` but **not** `reasoning_effort` /
   `thinking_token_budget`, so the only lever is a hard output cap.
3. **Quality is below the incumbent it would replace.** HF #5/#18/@curiousily: *"still behind Qwen"*, *"Not even close
   to the Qwen 3.8 27B, it is alternative for Qwen 3.6 35B A3B"*, *"clumsy, uses a lot of tools … but it is fast"*,
   *"it feels more is needed"*. Harness-reported: Terminal-Bench 2.1 **54.9%**, SWE-bench Pro v2 **89.7%**, SWE-bench
   Verified **74.2%** (temp 1.0; web-retrieved solutions counted as failures).
4. **Overthinking.** HF #15: *"some runs used 20K+ reasoning tokens before writing any code"*; the only mitigation is
   `max_tokens`, which truncates rather than reduces thinking.

### 5. VERDICT — DO NOT DOWNLOAD. Registered as R-14 (P3 monitor), not adopted.

- **MLX/OMLX**: available in principle (mlx-lm `flint.py`, `mlx-community/flint-mixed-3-4bit`), **but not with today's
  engine** — it needs an mlx-lm upgrade **and** a grammar-constrained tool path that plain mlx-lm/OMLX does not have.
- **Ollama**: available and fast (87–115 tok/s), **but** Ollama's GGUF path has the same tool-call grammar dependency
  and cannot honour R7.
- **Not worth the ~23–25 GB** while it (a) violates R7 for any pipeline role, (b) is weaker than the models already
  serving, and (c) cannot run on the fastest engine (`rec`) on an M1 Max.

**RE-OPEN CONDITIONS (all must be re-measured, not assumed).** (a) A grammar-constrained tool-call path exists in
OMLX (or mlx-vlm PR #2571-equivalent lands in mlx-lm), AND the sliding-window-prefill PR closes. (b) A **temp=0.0**
reading on Maxwell's OWN eval set beats the incumbent for the specific role proposed — otherwise the role would need
to be one that does not require R7 determinism. (c) If the hardware moves to an M4/M5 Pro/Max with ≥48 GB, `rec`
becomes a candidate engine in its own right and should be evaluated separately from Flint. **Nothing is downloaded or
promoted before (a) and (b) both speak (D-3058/D-3036).**

---

## 2026-10-25 — EVALUATION: Underdog Saluki 27B 1.0 (R-15) — Ollama/MLX availability, and whether it beats the local tool-calling roster

**The question asked.** "Can Underdog Saluki be found in Ollama or MLX, and is it worth using for tool calling if it is
better than any current local tool-calling LLM?"

### 1. WHAT IT ACTUALLY IS (read off the hub, not recalled)

`ConwayResearch/Underdog-Saluki-27B-1.0` — `library_name: gguf`, `pipeline_tag: text-generation`, `license:
apache-2.0`, created 2026-10-08, last modified 2026-10-15, **549,535 downloads / 622 likes**. Three weight-adjacent
files only: `Underdog-Saluki-27B-1.0-IQ2-mix.gguf` (7.89 GB), and two optional `mmproj-…-{F16,Q8_0}.gguf` vision
projectors. Its tags are the claim under test: `tool-calling`, `function-calling`, `agents`, `2-bit`, `qwen3.8`.
Base models declared: `Qwen/Qwen3.8-27B` and `ISTA-DASLab/Qwen3.8-27B-GSQ-RCO-GGUF` — i.e. a **quantized derivative
of the model this box already serves**, not a new model family.

### 2. THE AVAILABILITY ANSWER — two different answers, and the difference is decisive

| Runtime | Available? | Evidence |
|---|---|---|
| **Ollama** | **YES** | The card ships an `ollama create` recipe and states the test: *"Tested with Ollama 0.40.4 on Apple silicon: chat, thinking and tool calling work."* |
| **MLX / OMLX** | **NO** | `GET /api/models?search=saluki` returns **9** repos; every one is `gguf`, `transformers`, or `ninfer`. **Zero MLX.** The one `transformers` hit (`rty813/…-bf16`, 160 downloads) is a dequant, not a runtime |

**Why the MLX route is not merely "missing" but VALUE-DESTROYING.** Saluki's entire contribution is the **IQ2-mix
quantization recipe** — its reason for existing is that a 27B at ~2 bits keeps tool calling. To reach MLX you would
dequantise to bf16 and re-quantise to MLX 4-bit, which discards the recipe and reproduces **the base model this box
already serves at 4-bit (`Qwen3.8-27B-MLX-4bit`, 15 GB measured)**. So: in OMLX it is either impossible or pointless.
This is the opposite of Flint's shape (R-14), where MLX support existed and Ollama merely existed too.

### 3. THE TOOL-CALLING ANSWER — better than the local roster? **UNPROVEN, and the instrument is why**

Saluki's published numbers (vendor's own "Underdog Bench", 120 frozen BFCL-v4 tasks, thinking off, temperature 0):

| Model | Size | Passed / 120 |
|---|---|---|
| Underdog Saluki 27B 1.0 | 7.89 GB | **88** (73.3 %) |
| Qwen3.8-27B, full size | 54 GB | 84 (70.0 %) |
| Bonsai 2 | 5.95 GB | 70 |

A +4-task margin over its own full-size base. The card's own caveats are the strongest evidence against buying it:
*"120 tasks is a modest test, and a few tasks of any gap is run-to-run variation"*, *"about a fifth of parallel-call
replies have small formatting slips"*, *"clumsy"* is the shape community reviewers report. **A small formatting slip
in a tool call is precisely the failure class this OS refuses** — a malformed call is a governed write that
half-succeeds.

**Against the local roster, no comparison is possible today, and that is the finding.** Maxwell has never measured
tool-call **accuracy** for ANY served model. `scripts/measure_subagent_loop.py` (T-187) is the only instrument, and
it is honest but narrow: it grades that step 2's argument equals the seed-derived key (`grade_two_step`: *"lookup_token
keys … never used the seed-derived key"*), so it **does** catch wrong argument VALUES and therefore name-drift (the
Flint failure, `path` vs `filePath`). But it is **one fixture**. A one-task instrument cannot resolve a 3-point
difference on 120 tasks — the claimed effect size is below the instrument's resolution. So the honest sentence is:
**Saluki is not measurably better than the served roster, because nothing here measures tool-call accuracy at a
resolution that could say so.**

### 4. THE HIDDEN CONFLICT — what adopting it would actually cost (the future tax)

1. **A SECOND INFERENCE ENGINE.** Ollama is not installed on this machine (`command not found`); the declared engine
   is OMLX (`config/engine.yaml#name: omlx`, port 11435). Adopting Saluki means installing and living with a second
   engine. `pipeline/memory_guard.py` measures **host-wide** `psutil.virtual_memory().available`, so a second resident
   model is *not* invisible to the memory guard — that one cascade is genuinely contained. But the **lifecycle** is
   not: `pipeline/omlx_engine_guard.sh` manages OMLX only, so a second engine would have no boot guard, no
   adaptive eviction, and no retirement discipline (BUG-808: *"a name that lies"*).
2. **PROVENANCE LOSES ITS SUBJECT.** R14 stamps `gen_model` + `pipeline_commit`. The SAME model name served by TWO
   engines can produce different outputs (different quant, different sampler defaults, different template). The stamp
   would still resolve — but no longer re-produce. Under D-3034 (a declaration must RESOLVE) that is a degraded
   receipt, not a broken one — which is exactly the kind of quiet drift this OS exists to refuse.
3. **THE POOL RULE BITES.** D-3009: *"a DOWNLOAD is paired with a RETIREMENT when the pool is full."* Seating a
   2-bit copy of a model already resident at 4-bit means retiring the **better** copy for the **worse** one, to gain
   a tool-calling margin that is not measurable here.
4. **NO R7 CONFLICT — recorded because it is real.** The card's fast-tool-call setting is *thinking off, temperature 0*,
   which is **compatible** with the temp=0.0 iron rule. This is the one axis on which Saluki is strictly better
   positioned than Flint, and it is why the lane is left OPEN rather than closed.

### 5. VERDICT — DO NOT DOWNLOAD. Registered as R-15, §lane OPEN, model REFUSED.

- **Ollama**: works, and is the only route. **MLX/OMLX**: does not exist, and converting the bf16 dequant would
  reproduce a model already served — so there is nothing to gain on this engine.
- **Worth it for tool calling?** Not on today's evidence: the margin is a vendor self-measurement inside run-to-run
  noise, purchased with a 2-bit accuracy cut on the reasoning axis (MuSR −12.1, AIME −17.5), paid for with a second
  engine and a retirement of the 4-bit incumbent.
- **What would actually change the answer is an INSTRUMENT, not a download:** widen T-187 from one fixture to a
  task-family battery (distractor, parallel-call formatting, argument-NAME trap, enum-arg trap). That instrument is
  engine-agnostic and settles Saluki, Flint and every future candidate at **zero GB**.

**RE-OPEN CONDITIONS (all must be re-measured, never assumed).** (a) An MLX build of the **IQ2 recipe** (not a 4-bit
re-quant) appears, **or** OMLX gains a GGUF/llama.cpp route so the engine stays single. (b) T-187 widens to a
task-family battery **and** Saluki beats the best served model on it at temp=0. (c) A tool-calling role is declared
that does not sit in the governed-write path, so a "small formatting slip" cannot corrupt a store write. **Nothing is
downloaded or promoted before (a) and (b) both speak (D-3058/D-3036).** D-3009's earlier "REFUSE (no model_type: not
an MLX repack)" is hereby **confirmed and superseded in scope**: the observation stands, the refusal was scoped to the
resident pool, and this row is the wider question the owner asked (D-3038: what we reject we register, with reason).

### 6. CORRECTION (2026-10-25, measured after the first write-up) — the §4/§5 engine objection was WRONG, and it was wrong by the very bug this session fixed

**What I claimed and what is true.** The first write-up of §4/§5 said *"Ollama is not even installed here —
`command not found`"* and priced adoption as *"installing a second engine"*. That was **FALSE**, and it was produced by
exactly the defect BUG-1000 names: I probed with a bare `ollama` name, which is resolved by PATH ORDER, and this
shell's PATH did not contain `/usr/local/bin`. Measured properly:

- `curl -s http://127.0.0.1:11434/api/version` → `{"version":"0.40.11"}`
- `/usr/local/bin/ollama -> /Applications/Ollama.app/Contents/Resources/ollama` (installed, 71.9 MB binary)
- `python3 pipeline/status.py` → `Services: OMLX ✅ | Ollama ✅`, `Versions: OMLX 0.7.2 | Ollama 0.40.11`
- `python3 scripts/guard_stacks_single_source.py` → `✅ Single-source invariant holds for all stacks: ollama, omlx`

So Ollama is not a hypothetical second engine: it is an **already-installed, already-running, already-declared stack**
whose single-source invariant the repository already guards. A bare-name probe answered a question about a SERVICE
using a fact about a shell — the identical shape as `python3` answering a question about an interpreter. **The lesson
is general and is the reason this correction is recorded rather than quietly edited: on this box, "not found" is a
claim about PATH, not about existence, and it must never be written down as the latter.**

**What the correction does to the verdict — one blocker weakens, none fall.** The objection is no longer "a new
engine must be installed"; it is **"a new ROLE on an existing engine whose lifecycle is not governed for it"**:

- The engine POOL is OMLX's: `/health` reports `engine_pool {model_count: 8, loaded_count: 2, final_ceiling:
  46822972304, current_model_memory: 16959830621}`. A model resident **in Ollama** is invisible to that pool's
  accounting and its adaptive eviction — the *host* memory guard (`psutil.available`) would see the bytes, but the
  thing that decides WHICH model to evict would not. That is the cascade, and it is sharper than the original claim,
  not softer.
- Ollama's declared role is the **embedder** (`bge-m3`, 512d — D2190/D2196/D2202). Promoting it to a generation role
  is a role change on a shared stack, which needs its own decision, not a download.
- Blockers (2) 2-bit accuracy, (3) vendor self-benchmark inside run-to-run noise, (4) duplicate-of-a-served-model at
  lower precision, and (5) instrument resolution are **untouched** by this correction.

**Verdict unchanged: DO NOT DOWNLOAD.** R-15 stays §lane-OPEN, model-REFUSED, and re-open condition (a) is now
narrower and more honest: it is not "get an MLX build" alone, it is **"declare a governed generation role for the
Ollama stack (its own pool accounting and eviction), AND widen T-187 past one fixture, AND beat the served roster on
it at temp=0"**. Until all three speak, a 7.89 GB 2-bit duplicate of a model already served at 4-bit buys a margin
this machine cannot measure.
| 2026-10-25 | **"gated on T-187" — the gate in five rows above now resolves to NOTHING, and this row says what replaced it** (found while re-deriving the declared next steps) | ⬜ **CORRECTED, NOTHING IN THE ROWS ABOVE IS RETRACTED. T-187 is CLOSED (state done, 2026-10-19)** — `scripts/measure_subagent_loop.py#run_two_step_model` landed, the full served-set run was recorded (`temp/subagent_loop_two_step_full_20261019.json`), and the promotion it gated was made by **D-3104** (AGENT_LOOP_SHORT = gpt-oss-20b-MXFP4-Q8). So every sentence above that says a candidate is "gated on T-187" is naming a referent that no longer exists (D-3034: a declaration must RESOLVE). What those rows were actually waiting for is the thing T-187 deliberately did not build: **one fixture ADMITS a model to a role, a BATTERY RANKS one.** R-15's own recorded limit is the proof — a 1-task instrument cannot resolve a 3-point gap on 120 tasks — and it is why `AGENT_LOOP_FAST` / `AGENT_LOOP_WORKHORSE` are still undeclared. **REPLACEMENT GATE: `config/task_register.yaml#T-199` (registered 2026-10-25, mover pipeline)** — four fixtures beyond the two-step one (distractor, parallel-call formatting, argument-NAME trap, enum-argument trap), each with a derived expected answer and a known-answer control, and promotion refused until a candidate beats the incumbent across the whole battery at temperature 0. **Nothing is downloaded to run it:** the served roster is the first population, 0 GB. The verdicts in the rows above are unchanged — R-14 (Flint) stays REFUSED for its temp-conflict with R7, R-15 (Saluki) stays §lane-OPEN / model-REFUSED on five measured reasons of which the instrument is only the fifth, and D-3061's "download nothing this cycle" stands on its own argument. | `config/task_register.yaml#T-199`; `config/task_register.yaml#T-187`; D-3058; D-3104 |
| 2026-10-25 | **R-15 (Saluki): its re-open condition (b) now RESOLVES — the BATTERY exists and four served models pass it 4/4 — so the "instrument cannot see the claim" objection is retired; what it must now beat is measured** | ⏸️ **STILL REFUSED, on the two conditions that did not move.** The gate this row was waiting on was T-199, and T-199 is CLOSED the same day (D-3148): `scripts/measure_subagent_loop.py --battery` ran the whole served roster at temperature 0.0 — 8 models × 4 fixtures, 32 rows, `governance/evidence/LOOP_BATTERY_20261025.json`, **0 GB downloaded**. Four models passed 4/4 with WARM turns of **1.5 s (MiniCPM5-2B), 7.3 s (Ornith-35B), 14.7 s (Ornith-9B) and 15.8 s (Qwen3.8-27B)**; nothing on this roster failed a fixture except Phi-4-mini (0/4, the BUG-053 shape again) and gemma (distractor only). So the honest sentence is no longer "the effect is below the instrument's resolution" — it is "**Saluki would have to beat a 4/4 roster at 1.5–15.8 s warm, on this exact battery, at 2 bits, and its vendor margin (+4 tasks of 120 over its own base) does not survive that comparison being made at all**". Unchanged and still decisive: (a) **no MLX build of the IQ2 recipe** exists (9 hub repos, zero MLX) and dequantising to MLX 4-bit reproduces the 4-bit base already served; (c) **Ollama has no governed GENERATION role** — its declared role is the embedder, and a model resident there is invisible to the OMLX pool's accounting and adaptive eviction. The lane stays OPEN, the model stays REFUSED, and re-measuring it is now cheap instead of impossible: download nothing, run the battery. | `config/task_register.yaml#T-199`; D-3148; `governance/evidence/LOOP_BATTERY_20261025.json` |

---

## 2026-10-25 — CORRECTION TO R-14 (Flint): the row was RIGHT and the agent's SUMMARY of it was WRONG. Four propositions, four readings, never again one sentence.

**What was said, and what is true.** The agent told the owner *"Flint is not available in oMLX."* The owner answered with
two names — **`flint-Optiq-4bit`** and **`flint mixed 3 4bit`** — and asked how future market research would be enforced.
**Both names are real upstream.** The R-14 row above already said so verbatim ("Both target runtimes **EXIST** and are
measured fast", "a validated MLX conversion exists: `mlx-community/flint-mixed-3-4bit`"). The agent therefore **contradicted
its own register from recollection** — the drift was in the summary, not in the record. That distinction is the whole point
of this correction: a register that is right cannot defend itself against a reader who does not read it.

**THE FOUR PROPOSITIONS.** One sentence fused them; each has its own reading, and only P4 is false. Durable receipt:
`governance/evidence/MODEL_AVAILABILITY_FLINT_20261025.json`.

| # | proposition | verdict | the reading that decides it |
|---|---|---|---|
| **P1** | `mlx-community/flint-mixed-3-4bit` **exists upstream** | ✅ **TRUE** | `curl -sS 'https://huggingface.co/api/models?search=flint&limit=100'` → repo present, **dl 1166**; probe → `fetch=OK`, **17.84 GB**, `model_type=flint`, created 2026-10-22, apache-2.0 |
| **P2** | `mlx-community/flint-OptiQ-4bit` **exists upstream** (the owner's name) | ✅ **TRUE** | same read → repo present, **dl 138**, **27.48 GB**, created **2026-10-24** (one day old when the owner named it) |
| **P3** | the **bytes** are on THIS machine | ❌ **FALSE — a name without bytes** | `du -sh ~/.cache/huggingface/hub/models--mlx-community--flint-mixed-3-4bit` → **12 K**, and `find` over it returns exactly two files: `blobs/cf7c7f09…` (the README) and `refs/main`. **No weights.** For scale, same command: `clef-4bit` 8.2 G, `MiniCPM5-2B-MLX` 1.3 G. `flint-OptiQ-4bit` is present in **none** of `~/.omlx/models`, `~/.cache/huggingface/hub`, `~/.lmstudio/models`, `~/models`, `~/Downloads`, `~/Documents`, `/Volumes` |
| **P4** | oMLX can **serve** either today | ❌ **FALSE — measured twice** | (a) the engine's own oracle: **`ARCH_UNSUPPORTED` for BOTH**, *"model_type=flint has no module in the engine's mlx_lm build"* (`mlx_lm 0.31.4.dev132`, **134 architectures**); (b) the bundle itself: 135 files under `mlx_lm/models/`, **no `flint.py`**. `~/.omlx/models` holds 8 served models, flint not among them |

**P3 and P4 are NOT existence claims, and P1/P2 are NOT servability claims.** R-14's four blockers are all P4-class
(operating point, grammar path, `rec` hardware, quality) plus one adoption cost — none of them ever said the models do not
exist. The project already owned the correct vocabulary and the agent did not use it: `MARKET_RESEARCH_20261015.md:88`
distinguishes *"Already on disk (bytes), NOT yet served"*, and **BUG-808** records the **inverse** failure ("an entry that
reads as on disk is not on disk"). BUG-808 and this event are **one defect**: collapsing a multi-state availability
ontology into a binary.

**TWO SECONDARY CORRECTIONS TO R-14 (both from live reads, neither changing the verdict).**
1. R-14 says *"`flint` is **NOT** in its **118** model modules"*. Live oracle: **134** architectures. The number is stale;
   a row carrying a count the instrument contradicts had not been re-measured, which is exactly the condition in which a
   verdict silently outlives its evidence.
2. R-14 presents the runtime absence as final. The distance is now **one upgrade**: upstream `mlx-lm` gained
   `mlx_lm/models/flint.py` on **2026-10-21**, so the engine at `0.31.4.dev132` is **below** the `>=0.32.x` that would
   resolve `flint`. P4 is therefore false **at this engine version**, not false in principle — and it becomes
   `LOADABLE_CANDIDATE` the moment the engine's mlx_lm moves, which is precisely what **T-200** (the oMLX A/B) is holding.

**WHY AN INSTRUMENT ALREADY ANSWERED THIS, AND WHY THAT IS THE ENFORCEMENT.**
`python3 pipeline/model_loadability_probe.py <repo>` is **TIER-A, needs no download, runs in ~2 s**, and answers in the
engine's own runtime with the vocabulary this question needs: `LOADABLE_CANDIDATE / ARCH_UNSUPPORTED /
NEEDS_FORK_RUNTIME / NO_MLX_WEIGHTS / EMPTY_REPO`, with TIER-B for the post-download fact. **The honest read was cheaper
than the recollection.** That is the principle earned here and registered as **D-3151**: *a discipline that costs more
than its shortcut will not be kept — so the fix for research drift is not a promise to be careful, it is making the
truthful read the cheapest action available, and making a verdict without it REFUSE.*

**The rail that follows from it (one home, no fourth instrument).** `config/engine.yaml#candidates.refused` is now the
**machine-readable refusal register** (D-3038, *what we reject we register*, applied to models), and
`python3 scripts/check_model_claims.py` refuses any refusal whose verdict does not RESOLVE to an engine reading. A
refusal recorded only as a sentence is a recollection; a refusal recorded as a repo id plus a resolvable probe verdict is
evidence (D-3034). Nothing is downloaded and no candidate is re-opened by this correction: **R-14's refusal stands
unchanged** — it is its *reason* that is now stated exactly.

---

## 2026-10-25 — THE WHOLE DECLARED REGISTER RE-PROBED AT THE INSTALLED ENGINE: 0 of 11 verdicts moved, and a published cell was REFUTED by a monotonic counter

**Why this pass exists.** D-3152 clause 1 (BUG-1016) says a cache may not outlive its **referent**. The same
question applies one level up, and nothing had asked it: every verdict in this file and in
`governance/MARKET_RESEARCH_20261015.md` was recorded against the engine that was installed THEN
(`mlx_lm 0.31.4.dev132`, 134 architectures). The engine was replaced on 2026-10-25 (oMLX 0.7.3.dev2,
`mlx_lm-0.32.3.dev8+g0d4d3d04f`, 137 module files). So after the swap every stored research verdict was a verdict
whose referent had changed — the exact shape that produced a wrong answer one layer down.

**The pass, in one command, with no downloads.** `python3 pipeline/model_loadability_probe.py <every repo in
config/engine.yaml#candidates>` — 8 declared candidates plus 4 refused repos, TIER-A, **7.1 s wall, 0 GB
downloaded, 0 model adopted**. Receipt: `governance/evidence/MODEL_SWEEP_20261025_POSTENGINE.json`. The receipt now
carries the **engine identity it measured** (bundle, app version, `mlx_lm` dist-info, module count, sha256 digest
over the model module names) — BUG-1018's fix reached the battery and the probe's own `--json-out` was still
writing only version strings, so the engine block was added there and controlled (17/17 known-answer).

**THE ANSWER: no verdict moved.** `openbmb/MiniCPM5-2B-MLX`, `Edge0/Edge0-35B-A3B-preview`,
`LiquidAI/LFM2.5-24B-A2B` and `ornith-ai/Ornith-1.5-35B-A3B-MLX-4bit` are `LOADABLE_CANDIDATE`;
`mlx-community/flint-mixed-3-4bit`, `mlx-community/flint-OptiQ-4bit` and
`mlx-community/gemma-4-12B-it-qat-OptiQ-4bit` are `ARCH_UNSUPPORTED`; `prism-ml/Ternary-Bonsai-2-27B-mlx-2bit` is
`NEEDS_FORK_RUNTIME`; `google/embeddinggemma-2` is `ARCH_UNSUPPORTED`; `ConwayResearch/Underdog-Saluki-27B-1.0` is
`UNDETERMINED`; `empero-ai/Qwen3.8-35B-A3B-Distill` is `LOADABLE_CANDIDATE` (its refusal is size, not
architecture). **The app install is arch-neutral for this register**, so nothing recorded here is invalidated by
it — that is now a measurement rather than a hope, and it is the reading that retires the suspicion.

**A `LOADABLE_CANDIDATE` VERDICT IS P4 ONLY, and the distinction is the whole R-14 lesson.** P4 says the engine can
SERVE the architecture. It says nothing about size, licence or quality, and three of the four loadable rows are
refused or deferred on exactly those grounds (71.9 GB for the Distill, a non-OSI licence for LFM2.5, no declared
licence for Ornith-35B). Reading the word "LOADABLE" as "approved" is the four-proposition fusion this file was
corrected for, one row up.

**And a published social-signal cell was REFUTED.** The sweep also re-read the numbers, and one of them cannot
have come from the repo it is attached to: `Edge0/Edge0-35B-A3B-preview` was published on 2026-10-15 as
"57,485 downloads, **3,582 likes**", and reads **4,894 downloads / 1,083 likes** today. **A likes count is
MONOTONIC** — it never decreases — so a fall of 2,499 proves the older cell was not a reading of this repo id;
both the model endpoint and the search endpoint answer 1,083, which closes the endpoint-mismatch objection. The
download figure is NOT refuted by the same test (that field is a rolling 30-day count, so four of eight candidates
legitimately decreased), which is exactly why the monotonic field is the one that decides. **Withdrawn: the
corroboration and the superlative "the strongest community signal of any candidate found" (embeddinggemma-2 reads
2,918 likes). NOT withdrawn: the HOLD**, which rests on architecture (`qwen3_5_moe`, re-measured loadable) and on
pool scarcity. The number was never load-bearing, and the record should not make it look as though it were.
Filed as an **addendum to BUG-811** (lie 6 named this very number as not-a-measurement the same day it was
published as one) with the closure condition registered as **T-203** — a doc cites the receipt that owns a count,
or a network-free limb reports the doc.

## THE REVIEWER CANDIDATE SET — GEMMA FAMILY UNDER 14 GB (2026-10-27, D-3109/D-3161)

WHY THIS BLOCK EXISTS: "is there a better reviewer than gpt-oss in the gemma family, under 14 GB, as fast or faster,
more accurate" has been asked in at least three sessions and answered from memory each time. It is answerable from two
readings, so it is written down here instead.

**WHAT IS MEASURED (this host, rvv3 gate, governance/r5_review_gate_bench.jsonl — thresholds min_n 20,
min_margin_over_baseline 0.15, false_approve_ceiling 0.10):**

| reviewer | bytes | verdict | acc | false_approve | note |
|---|---|---|---|---|---|
| gpt-oss-20b-MXFP4-Q8 | 11 GB | **PASS** | 0.9167 | 0.0 | the incumbent; `review` role QUALIFIED, 0.353 s/item |
| gemma-4-E4B-it-MLX-4bit | 6.86 GB | **FAIL** | 0.7083 | 0.125 | over the false-approve ceiling, and 1 unparsed answer |

**WHAT IS NOT MEASURED — exact repo sizes from the Hub manifest, not from memory:**

| candidate | bytes | status |
|---|---|---|
| lmstudio-community/gemma-4-12B-it-MLX-4bit | **6.77 GB** | bytes arriving (download started 2026-10-27); the ONE open cell |
| lmstudio-community/gemma-4-E4B-it-MLX-8bit | **8.97 GB** | metadata only, never downloaded; highest precision that stays under budget |
| lmstudio-community/gemma-4-12B-it-MLX-8bit | **12.75 GB** | metadata only, never downloaded |
| lmstudio-community/gemma-4-26B-A4B-it-QAT-MLX-4bit | **15.64 GB** | **EXCLUDED by the budget**: over 14 GB |

**THE FACT THAT REORDERS THE QUESTION: the 12B-4bit candidate (6.77 GB) is SMALLER than the gemma that failed
(6.86 GB).** So "a better gemma reviewer" is not a size upgrade and not a memory trade — it is the same footprint.
An earlier reading in this file's siblings called these models "12-40 K metadata stubs, never downloaded"; that was
true of the FILE SIZES ON DISK, not of the models, and the distinction matters: the candidate was never testable,
not tested-and-rejected.

**HYPOTHESIS, EXPLICITLY NOT EVIDENCE (D-3036):** the E4B failure has two limbs — one unparsed answer and a
false-approve rate above the ceiling. Both are quantisation-sensitive failure modes, so `gemma-4-E4B-it-MLX-8bit`
(8.97 GB) is the direct test of "is it the quantisation or the model". Nothing is promoted on that reasoning; the
rvv3 gate decides, and a gemma may only be promoted if `tools/model_eval_suite.py` reproduces the artifact.

**THE ROUTE (either candidate):** the model must be measured THROUGH oMLX (`gemma4_unified` is mapped only in the
engine's mlx_lm/mlx_vlm), never in-process, and the result recorded into `governance/r5_review_gate_bench.jsonl`
plus `governance/r5_reviews.jsonl`. Until then the answer stands as it is: **on measured evidence, nothing beats
gpt-oss-20b-MXFP4-Q8 as the reviewer, and the only cheap way that changes is the 6.77 GB candidate now downloading.**

## THE REVIEWER CANDIDATE SET — MEASURED RESOLUTION (2026-10-27, D-3161 classification)

The 12B download completed (6.3 GiB on disk = the 6.77 GB Hub figure) and was gated on the SAME instrument as
every other row — `tools/model_eval_suite.py --suites reviewing_verdict` (24 items, 12 seeded-defect / 12 clean,
constant-answer baseline 0.5000, production `extract_verdict` parser), THROUGH oMLX over HTTP at 127.0.0.1:11435
(never in-process: `gemma4_unified` is mapped only in the engine's mlx_lm/mlx_vlm), temp 0.0. 458 s for 24 items.

| reviewer | bytes | acc | margin | false_approve | false_reject | unparsed | verdict |
|---|---|---|---|---|---|---|---|
| gpt-oss-20b-MXFP4-Q8 | 11 GB | **0.9167** | **0.417** | 0.000 | 0.083 | 0 | PASS (incumbent) |
| gemma-4-12B-it-MLX-4bit | 6.77 GB | 0.7083 | 0.208 | **0.000** | 0.250 | 1 | PASS |
| gemma-4-E4B-it-MLX-4bit | 6.86 GB | 0.7083 | 0.208 | 0.125 | 0.125 | 1 | FAIL (false_approve > 0.10) |
| gemma-4-E4B-it-MLX-8bit | 8.97 GB | — | — | — | — | — | NOT MEASURED |
| gemma-4-12B-it-MLX-8bit | 12.75 GB | — | — | — | — | — | NOT MEASURED |
| gemma-4-26B-A4B-it-QAT-MLX-4bit | 15.64 GB | — | — | — | — | — | EXCLUDED by the 14 GB budget |

**THE ANSWER TO THE RECURRING QUESTION, with the number that settles it.** There is NO gemma under 14 GB that beats
gpt-oss on accuracy. The 12B does not improve on the gemma family's accuracy AT ALL — it reproduces E4B's 0.7083
exactly — and it trails gpt-oss by 0.2084 accuracy and 0.209 margin. What it fixes is ONE axis: false_approve drops
from 0.125 to 0.000, which is why it clears the gate E4B fails. It buys that by rejecting twice as much clean code
(0.250 vs 0.125). So the honest classification:

- `gpt-oss-20b-MXFP4-Q8` — **ADOPT** (deep-tier reviewer of record). Highest accuracy, highest margin, zero false
  approve, fewest unparsed, and 11 GB still under the budget.
- `gemma-4-12B-it-MLX-4bit` — **ADAPT** (a SAFER SUBSTITUTE FOR E4B, not a successor to gpt-oss). Choose it where a
  false APPROVE is far more costly than a false reject. Its doubled false_reject is the price, named.
- `gemma-4-E4B-it-MLX-4bit` — **SKIP for the verdict gate** (false_approve 0.125 > the 0.10 ceiling), but KEEP as the
  R5 prose partner it is in practice (0.48 s, and it approved two rails on 2026-10-27).
- `gemma-4-E4B-8bit` (8.97 GB) / `gemma-4-12B-8bit` (12.75 GB) — **WATCH**, unmeasured. The quantisation question is
  now sharper, not answered: 12B-4bit ties E4B-4bit exactly, so the 12B's extra parameters bought NO accuracy on
  this construct, and 8-bit is the remaining test of whether the ceiling is precision or the model.
- `gemma-4-26B-A4B-QAT-4bit` (15.64 GB) — **EXCLUDED** by the declared budget; recorded so it is not re-proposed.

**STILL BLOCKING A PROMOTION (not this row):** BUG-1048 (R5 coverage silently depends on file length) and BUG-1041
(no re-measure channel / tag-blind `_done_keys`). This table is a BENCH VERDICT; the production deep tier changes
only when those two are closed. Engine state after the session's work: reload answered `Re-discovered 17 models from
2 directories` (16 -> 17, the new repo picked up by the HF-cache discovery dir).

## 2026-10-29 — GROUNDED LOCAL-LLM INVENTORY (17 engine entries → 11 unique + 6 HF-cache shadows) — NO download warranted yet

**The register is the designated home for these findings** (this file, opened 2026-08-09). The prior two sessions'
model-residency work is folded here so it is not re-derived from memory.

**Measured residency** (`GET /v1/models/status` on 11435, 2026-10-29): `model_count=17`, `loaded_count=3`.
The 17 = **11 unique models + 6 duplicate HF-cache shadow paths** (the same weights re-discovered under
`~/.cache/huggingface/hub` community snapshots). Resident trio (pinned): `Phi-4-mini-instruct-8bit` (4.28 GB),
`gemma-4-E4B-it-MLX-4bit` (7.25 GB), `gpt-oss-20b-MXFP4-Q8` (12.23 GB).

**Five UNIQUE models still UNVERIFIED — benchmark before ANY download/delete decision** (D-3036: unmeasured = a
hypothesis, never a verdict). Each is a candidate only until a T-187-style device-matched fixture lands:
`Qwen3.8-MTP4`, `Qwen3.8-MLX-4bit`, `Ornith-1.5-35B-A3B-REAP-19B`, `gemma-4-12B-it-MLX-4bit`, `clef-flash-4bit`.

**No download is warranted now.** The 6 shadows are a dedup task, not a new-model task: confirm real on-disk
duplicates with `du -sh` FIRST, then remove via the engine's discovery path — never hand-edit `config/engine.yaml`.

**Measured delegation routing (DELEGATE-002 superseded, BUG-890) — the operative table, not the stale AGENTS.md
head-line:** tool-loop → `MiniCPM5-2B` (2.1 s) / `Ornith-1.5-9B` (11.5 s); review/classify WITH source →
`gemma-4-E4B` (0.48 s); single-shot codegen → `Qwen3-Coder-30B`; **Phi-4-mini NEVER for a tool loop** (0 tool calls,
BUG-053 shape). Port split: **11434 = Ollama embeddings only; 11435 = OMLX LLM** (requires `Authorization: Bearer
sk-maxwell-local`; 401 without it).

**Outcome:** keep the resident trio + the measured-role models; benchmark the five before any delete/download; dedup
the six shadows only after `du -sh`; no new weights to pull this cycle.

## 2026-10-30 — "Qwen3.6-35B-A3B-MTP-4bit" (owner question) — CLASSIFIED SKIP-UNTIL-GATED: the name CONFLATES two
different artifacts, and neither has a local receipt

**The name does not RESOLVE (D-3034).** No served, on-disk, or measured model named `Qwen3.6-35B-A3B-MTP-4bit` exists
in this repo. The string fuses two distinct things this host HAS measured separately:

1. **`Qwen3.6-35B-A3B`** — a 35B-total / 3B-active MoE (`model_type: qwen3_5_moe`, base `Qwen/Qwen3.6-35B-A3B`).
   It was a PHANTOM in `~/.omlx/model_settings.json` (BUG-808) and was DELETED 2026-10-15 (DELETION_RECEIPT_20261015).
   ~30 tok/s on M1 Max via OMLX (HANDOFF_20261029). The `Nail-Qwen3.6-35B-A3B` fine-tune reports HumanEval 155/164
   (94.5%) — a VENDOR claim, hypothesis until device-matched (D-3036).
2. **`MTP` (multi-token prediction)** — the draft-head trick, MEASURED only on the DENSE `Qwen3.8-27B-MTP4`
   (15.2 GB, 1.54× decode over its non-MTP control, D-3177). MTP buys SPEED, not analysis quality. There is NO
   "35B-A3B-MTP" in any repo record; the MTP win is on the 27B dense, which already holds the `plan` role.

**Why NOT a brain/analyze swap (D-3161 row):** the `brain`/`analyze`/`review` roles are the ONE model that clears the
LOCAL gates, not the biggest model. gpt-oss-20b-MXFP4-Q8 is the only served model clearing all three (D-3104/D-3210):
R5 verdict gate accuracy **0.9167 / false_approve 0.0** (the sole measured passer, D-3176); plan_quality 0.7083;
T-187 two-step loop PASS (35.3 s); lc_reasoning 6/6 at 16k; decode **40.47 t/s**, prefill **275.88 t/s**, 12.08 GB.
gpt-oss publishes NO leaderboard table (arm4_published_benchmarks.md), so a benchmark head-to-head is impossible by
construction — its quality is established LOCALLY. The Qwen 35B-A3B lineage's published SWE-bench-Verified ~79 /
GPQA ~89 are strong but are vendor numbers = hypotheses, and it has ZERO local gate receipts. A bigger, slower
(30 vs 40.47 t/s), +6–7 GB heavier, unmeasured model is not "more reliable" in this OS — it is an unmeasured risk.

**Memory math (54 GiB residency cap, D-334/D-3023):** 35B-A3B-4bit ≈ 17.5–19 GB resident vs gpt-oss 12.08 GB. As
brain it leaves room for ONE more similar-size model (e.g. Qwen3-Coder 16 GB) + small probes (MiniCPM5 1.3 GB) —
the owner's "only 1 more similar-size" intuition is roughly right, but note the brain is SINGLE-model (goose's loop
is one orchestrator); "3 in parallel" applies to DELEGATED sub-roles (codegen/classify/verify), not the brain.

**Hidden future-tax if adopted un-gated:** (a) re-opens the BUG-808 phantom naming class AND the documented
Qwen3.6-vs-Qwen3-Coder naming drift (CROSS_EXAMINATION_V2_D2254); (b) MTP conflation → likely download/measure the
wrong artifact; (c) Splash (D-2768) accelerates EXACTLY Qwen3.8-27B / Qwen3.6-35B-A3B / Prism Bonsai 2 — so adopting
the 35B-A3B silently bets on OMLX ≥0.7.1 stable (installed 0.7.0) to make it fast, both NOT landed; (d) R5
cross-family: if Qwen becomes generator, gpt-oss must STAY as the R5 verifier (the only passer), so you still pay
gpt-oss residency and gain nothing by also swapping the brain.

**Gated re-open (owner word owed):** confirm the EXACT artifact (which repo/quant, and is it MTP or not), wait for
OMLX ≥0.7.1 stable, then run the local gates (R5, plan_quality, T-187, lc_reasoning, drift) + Splash A/B before any
role change. Until then: SKIP-UNTIL-GATED. The `plan` role's Qwen3.8-27B-MTP4 already captures the MTP speed win.

## 2026-10-30 — RE-OPEN (owner supplied exact artifacts): the "35B-A3B-MTP" name now RESOLVES, and MTP is output-identical — brain question narrows to "Qwen3.6-35B-A3B-4bit vs gpt-oss", RavenX is a category SKIP

The gated re-open condition (owner word = exact artifact) was met. DETECT step (curl, no download) resolved both names:

1. **`TensorFold/Qwen3.6-35B-A3B-MLX-4bit-MTP`** — RESOLVES. `model_type: qwen3_5_moe`, base `Qwen/Qwen3.6-35B-A3B` (OFFICIAL Qwen base — supersedes the earlier "no 35B-A3B-MTP exists" claim; the earlier phantom was the BUG-808 entry in `~/.omlx/model_settings.json`, a different thing). Affine 4-bit / group_size 64 / routers 8-bit. README: the four `model-*.safetensors` shards are **byte-identical to `mlx-community/Qwen3.6-35B-A3B-4bit`@`38740b8`**; TensorFold's ONLY addition is `mtp-4bit.safetensors` (native MTP layer, tensors `language_model.mtp.*`). **MTP is speculative decoding and is output-identical** — README: "verifies every drafted token against the model, so its output equals the model's own decoding." So MTP buys decode SPEED (only under an engine that drafts), NOT accuracy. The accuracy/reliability question is therefore identical to the non-MTP `mlx-community` body. Adoption signal: 964 downloads / 1 like (vs 47,229 for the body it wraps).
2. **`RavenX-CyberAgent-Qwen3.6-35B-A3B-Opus-4.7-OpenMythos-Pentester-BugHunter-RATH-mlx-mtp`** — RESOLVES to a family of 17+ repos (deadbydawn101, Tree3media, Ck-TnT, mlx-community, keXjos, Kiliver, wazimondo, ScottzillaSystems, maoruiq, Neurona, ArkhAngelLifeJiggy, yannipang/Splash-Q4, lsdgem/Q8_0, …). It is a CYBERSECURITY fine-tune (pentester / bug-hunter / RATH). Its objective function (find vulnerabilities) is categorically different from the brain/analyze/review objective (orchestrate + accurate verdicts + plan quality). Testing it AS a brain is a category error. Candidate at most for a separate security-agent role — a different decision, not on this table. Repo-proliferation itself is a pin-exactly-one-revision risk (BUG-808 class).

**DRIFT FLAG (D-3262 — stale grounding fact):** `HANDOFF_20261029` states OMLX "0.7.0 installed", but `governance/calibration_receipts.jsonl` tail (newer, authoritative) reports `engine.name=omlx, version=0.7.3rc1`. The Splash/MTP gating claim ("wait for OMLX ≥0.7.1 stable") must be re-read against the ACTUAL installed version. Owner word owed: is the gate "≥0.7.1 stable", and is 0.7.3rc1 sufficient?

**Revised verdict — NARROW TEST, NOT a benchmark bake-off:** the brain selection instrument is the LOCAL GATE BATTERY (R5 0.9167/0.0-false_approve, plan_quality 0.7083, T-187 loop, lc_reasoning), NOT speed/benchmarks (D-3006/D-3011). MTP is a speed lever only, so the single legitimate candidate to gate-test is `mlx-community/Qwen3.6-35B-A3B-4bit` (pinned `38740b8`). It is a VLM (`image-text-to-text`) → verify the text-only brain harness drops/ignores the vision tower (misconfig + wasted residency risk). Prior: 4-bit MoE (17.5–19 GB, ~30 t/s) must beat gpt-oss Q8 (12.08 GB, 40.47 t/s) on ALL gates to win the seat, AND R5 cross-family (D-3176) means gpt-oss stays resident as verifier regardless. Classified: **HOLD-ON-OWNER-WORD** — do not download until the owner picks (a) pin `mlx-community/Qwen3.6-35B-A3B-4bit@38740b8` and run the gate battery, or (b) defer to OMLX-stable so MTP/Splash speed A/B is measurable in the same run.

## 2026-10-30 — ON-DISK INVENTORY (owner asked "don't we already have it?"): YES, twice — no download needed, and the MTP layer is irrelevant to the brain test

The prior `DELETION_RECEIPT_20261015` removed only the phantom REGISTRY entry in `~/.omlx/model_settings.json`, NOT the files. The files were never gone. On disk today (all `model_type: qwen3_5_moe`, VLM `image-text-to-text`):

1. **`~/Library/CloudStorage/Dropbox/app/models/Qwen3.6-35B-A3B-4bit`** — 19 GB, 4 shards, provenance `mlx-community/Qwen3.6-35B-A3B-4bit` (README + `model.yml`). Affine 4-bit / g64 / routers 8-bit. **NO MTP layer.** `config.json` was hand-edited Jun 16: it ADDS `max_position_embeddings: 32768` (a 32k context cap) absent from the original `config.json.bak` — a config drift to resolve before gate-testing.
2. **`~/models/Qwen3.6-35B-A3B-6bit`** — 27 GB, 6 shards, provenance `mlx-community/Qwen3.6-35B-A3B-6bit`. Affine 6-bit / g64 / routers 8-bit. **NO MTP layer.** Clean config (no hand-edit).

**MTP verdict (unchanged, now confirmed against the local body):** neither local model has the MTP layer, and neither needs it. MTP is speculative decoding and is output-identical (TensorFold README: "verifies every drafted token against the model, so its output equals the model's own decoding"). The brain gate battery (R5 / plan_quality / T-187 / lc_reasoning) measures accuracy+reliability, which is IDENTICAL with or without MTP. Do NOT download the MTP draft part: it adds zero to the brain decision and is only usable by a drafting engine that is not landed (OMLX 0.7.3rc1, TensorFold "in development").

**Storage/drift tax found (report-only, no action taken):** (a) 46 GB of near-duplicate weights (19 GB 4-bit + 27 GB 6-bit) plus 8+ abandoned HF-cache stubs and 8+ `.locks` (OptiQ, UD, Uncensored, MTP-4bit, RavenX-msq, …) = repo-proliferation drift made concrete (BUG-808 class); (b) the 19 GB 4-bit lives under `~/Library/CloudStorage/Dropbox/...` so Dropbox is syncing a model to cloud (bandwidth + storage + sync churn) — models should not be under sync; (c) `model.yml` path is stale (`/Users/barn/Dropbox/app/...` vs actual `/Users/barn/Library/CloudStorage/Dropbox/app/...`); (d) OMLX drift: HANDOFF_20261029 says 0.7.0, calibration_receipts say 0.7.3rc1.

**Corrected plan (option-a, zero download):** gate-test the LOCAL 6-bit first (clean config, highest fidelity — most decisive: if 6-bit fails R5/plan_quality, the 4-bit is dead-on-arrival), then the 4-bit (after restoring/removing the 32k `max_position_embeddings` cap) to see if quality survives the quantization drop. gpt-oss stays brain/analyze/review unless a local gate receipt displaces it.

## 2026-10-30 — CORRECTION (owner): MTP is a real DECODE-speed lever, not "zero"; OMLX-version gate RETIRED in favor of a direct drafting test

Owner corrected the MTP framing. Corrected position (replaces "adds zero" language above where overbroad):
- **MTP improves DECODE speed only** — measured 1.54× over its non-MTP control on `Qwen3.8-27B-MTP4` (D-3177). It does **NOT** improve PREFILL (parallel prompt processing) and does **NOT** change accuracy (self-speculative decoding is output-verified-identical).
- **Role split:** `analyze` is PREFILL-bound (gpt-oss prefill 275.88 t/s is the selection basis) → MTP gives nothing there. `brain`/`plan` are DECODE-bound → MTP is relevant there, but the brain's GATE is reliability (R5 / plan_quality / T-187), which MTP does not touch. So MTP is a speed lever for the `plan` role (already `Qwen3.8-27B-MTP4`) and a HYPOTHESIS for the 35B decode (~30 × 1.54 ≈ 46 t/s vs gpt-oss 40.47) — NOT a brain-selection change.
- **OMLX gating RETIRED** (owner: "ignore OMLX 0.7, untested on newest"). MTP drafting is **UNTESTED**, not "not landed". Correct test = measure MTP drafting on the resident `Qwen3.8-27B-MTP4` with the newest OMLX (zero download), before fetching any 35B MTP layer.
- **32k config cap → recommend RESTORE (a):** the hand-added `max_position_embeddings: 32768` in the 4-bit `config.json` is absent from BOTH the official `Qwen/Qwen3.6-35B-A3B` config and the clean 6-bit; it caps long-context (hurts brain/analyze) with no memory benefit (MLX allocates KV cache dynamically). Drift artifact → remove.

## 2026-10-30 — STRATEGIC CORRECTION (owner): 27B MTP test DROPPED as low-leverage; test the 35B-A3B directly. Role strategy + test order confirmed.

- Manual task verified: the hand-added `max_position_embeddings: 32768` was removed from the 4-bit config.json (now absent, matching official + clean 6-bit).
- **27B MTP drafting test DROPPED** — owner correct: we already know Qwen3.8-27B is 16 t/s (too slow for brain), it is the `plan` role, and its MTP result would not transfer to the 35B-A3B (dense vs MoE, different geometry). Low-leverage.
- **Role strategy CONFIRMED:** `plan` = Qwen3.8-27B(-MTP4) until Qwen4 releases (MTP already gives plan its decode speed). `brain`/`analyze` = the open decision under test.
- **Candidate correction:** the 35B-A3B is an MoE (3B active) → FAST, not dense. Comparable MoE Qwen3-Coder-30B-A3B measures 44.39 t/s decode (receipt). So 35B-A3B decode ~40–45 t/s is the hypothesis (the old ~30 t/s handoff number is stale); MTP (1.54×, D-3177 on 27B) → ~60+ t/s decode hypothesis. SPEED: plausibly ≥ gpt-oss (40.47). ACCURACY: zero local receipts — vendor SWE-bench ~79 / GPQA ~89 are hypotheses. Speed is the owner's correct reason to test; accuracy is the gate.
- **Test order (token-optimal):** (1) ACCURACY first — R5 + plan_quality + T-187 + lc_reasoning on the local 35B-A3B (6-bit highest fidelity) — this is the decisive gate; if it fails, done. (2) SPEED second — measure decode+prefill on the local 35B (MoE-fast?). (3) MTP last — fetch the small `mtp-4bit.safetensors` only if (1)+(2) pass, for the decode A/B vs gpt-oss. Never measure speed of a model that fails accuracy.

## 2026-10-30 — VERSION RESOLVED: local models are Qwen3.6-35B-A3B (NOT 3.5), proven by weight-size; and 3.5/3.6 are CONFIG-IDENTICAL (naming-drift trap)

Owner asked "do we have Qwen3.6 or Qwen3.5 35B 6bit?" Resolved by file-size fingerprint (config cannot distinguish them):
- BOTH `Qwen/Qwen3.6-35B-A3B` (4.73M dl) and `Qwen/Qwen3.5-35B-A3B` (1.75M dl) exist officially, and BOTH `mlx-community/Qwen3.5-35B-A3B-6bit` (202 dl) and `Qwen3.6-35B-A3B-6bit` (1920 dl) exist.
- **Their config.json is IDENTICAL** (text_config: hidden 2048, 40 layers, 256 experts, 8/tok, ctx 262144, vocab 248320; vision 1152) — so config/model_type CANNOT tell 3.5 from 3.6. Only the WEIGHTS differ.
- Local 6-bit `model-00006` = 2,901,321,907 B = 3.6 exactly (3.5 = 2,900,926,769). Local 4-bit `model-00004` = 4,377,211,365 B = 3.6 exactly (3.5 = 4,375,105,375). **Verdict: both local models are Qwen3.6-35B-A3B.**
- **Tax:** a re-download identified by name/config alone can silently be 3.5. Pin by file SHA256/size, never by name (BUG-808 class). Both local models are VLM (vision_config present) → text-only brain harness must drop the vision tower.

## 2026-10-30 — OPS: 35B registered + lazy-unload enabled, but the REAL memory hog is NOT the LLMs (corrects "lazyload" premise)

- Registered `Qwen3.6-35B-A3B-6bit` via symlink in `~/.omlx/models/` → `/Users/barn/models/Qwen3.6-35B-A3B-6bit` (reversible; needs an oMLX restart to become visible — `/v1/models` still shows 16).
- Enabled lazy-unload: `~/.omlx/settings.json` `idle_timeout_seconds: None → 300` (backup written beside it). Applies on next restart.
- **DIAGNOSIS CORRECTION:** omlx-server RSS = **981 MB** — **NO LLM is resident.** The memory is NOT consumed by loaded models. `PhysMem: 54G used (3.6G wired, **33G compressor**), 9.1G unused`; swap **18.3/19.4 GB (94%) full**. The machine is memory-starved by OPEN APPS + a bloated compressor + full swap, not by LLMs. So "lazyload the unused llms" does not free meaningfully — there is nothing loaded to evict.
- **Consequence:** a 19 GB (4-bit) or 27 GB (6-bit) load needs ~27–35 GB free; the machine has ~9 GB truly free + ~9.6 GB inactive = ~19 GB. It CANNOT load the 35B without a **reboot** (clears 33 GB compressor + 18.3 GB swap) or closing heavy apps + `sudo purge` (needs owner password).
- Structural changes persist across reboot (symlink on disk; idle_timeout in settings.json), so post-reboot the 35B is visible and loadable.

## 2026-10-30 — GATE BATTERY RESULT: Qwen3.6-35B-A3B-6bit BEATS gpt-oss on the R5 review gate (0.9583 vs 0.9167, 0 false_approve) but FAILS plan_quality (0.333, 16 unparsed) and toolcalling (NO_JSON) — a REVIEW candidate, NOT a brain

Measured on the local 6-bit (27 GB, verified Qwen3.6 by shard size), OMLX 127.0.0.1:11435, temp 0.0:
- **Speed (smoke):** decode **70.05 t/s** (generation_tokens_per_second) vs gpt-oss **40.47 t/s** — the MoE (3B active) IS faster, as the owner argued.
- **R5 review gate (`reviewing_verdict`, n=24):** **PASS** acc=**0.9583**, margin=**+0.4583**, false_approve=**0.0**, false_reject=0.0, unparsed=1 → **BEATS gpt-oss's 0.9167/+0.4167** and ties its 0.0 false_approve.
- **plan_quality (n=24):** **REFUSED/FAIL** acc=**0.3333**, margin=**-0.1667**, unparsed=**16** vs gpt-oss 0.7083/+0.2083 and the plan role Qwen3.8-27B-MTP4 0.9167.
- **toolcalling (n=20):** **NA, harness-invalid: NO_JSON** — it emitted no parseable tool-call JSON.

**Verdict:** NOT a better BRAIN. The brain must emit structured verdicts + plans + tool calls; Qwen3.6 fails 2 of 3 (plan, toolcalling). gpt-oss keeps brain/analyze/review. **BUT** it is a compelling **REVIEW** candidate — it literally beats gpt-oss on the R5 gate. Two caveats gate that: (a) the 16 unparsed + NO_JSON are the signature of THINKING MODE consuming the output budget before the structured answer — a fair re-run with `enable_thinking:false` is owed before any review-role claim; (b) R5 cross-family (D-3176/D-3168): the generator is Qwen3-Coder, so a Qwen reviewer would be SAME-family → violates generator≠verifier. The plan role stays Qwen3.8-27B-MTP4 (0.9167).

**CRITICAL co-finding (blocks the fair re-run + the plan role):** `Qwen3.8-27B-MLX-4bit` (the plan role's backing base) is ABSENT from disk — not in `models_archive/`, `models_stashed/`, `~/.cache/huggingface` (0B stubs), `~/.cache/maxwell_models`, or `.Trash`. `models_staged/Qwen3.8-27B-MTP4` symlinks its 3 main shards INTO that missing dir → **3 dangling shards, plan role cannot reload.** Links to T-141 (this exact repo `lmstudio-community--Qwen3.8-27B-MLX-4bit` has a documented download-fragmentation history). The gate-battery preflight correctly refused; this run was scoped by TEMPORARILY removing Qwen3.8-27B-MLX-4bit from `config/bench_preflight.yaml` expected_models (RESTORED immediately after — verified 1 line back).

## 2026-10-30 (9) — THE VERDICT REVERSES: Qwen3.6-35B-A3B-6bit is the best MEASURED candidate for brain + plan + analyze once ONE config fault is fixed. Finetune search: NOTHING to adopt. MTP: real but not the lever this machine needs.

### 9a. What was actually wrong (the fault, not the model)

`mlx-community/Qwen3.6-35B-A3B-6bit` was the ONLY registered model whose `~/.omlx/model_settings.json` entry lacked `enable_thinking: false` — every peer model carries it. Its chat template emits `reasoning_content` (Qwen template line 149 honours `enable_thinking`), and `tools/model_eval_suite.py` sent `chat_template_kwargs` only for `verifier.reasoning_off_models`, which did not name this model. A/B on ONE three-field JSON request, `temperature 0.0`, same prompt:

| arm | wall | completion tokens | reasoning chars | content |
|---|---|---|---|---|
| thinking ON (as the 13:47 run ran it) | **21.4 s** | 301 | 951 | correct JSON |
| thinking OFF (`chat_template_kwargs`) | **0.5 s** | 20 | 0 | **byte-identical** JSON |

So `plan_quality 0.3333 / 16 unparsed` and `toolcalling NO_JSON` were BUDGET STARVATION, not capability. D-3036 asked for a red loop before a theory; here the red loop was a 2-call A/B, and it went GREEN.

### 9b. Corrected gate battery — one coherent configuration (temp 0.0, thinking off)

| model | R5 review gate | plan_quality gate | toolcalling |
|---|---|---|---|
| **Qwen3.6-35B-A3B-6bit** | **PASS 0.9583** margin +0.4583 fa 0.0 unp **0** | **PASS 0.9167** margin +0.4167 fa 0.0 unp **0** | **VALID 0.750** n=20 |
| gpt-oss-20b-MXFP4-Q8 | PASS 0.9167 margin +0.4167 fa 0.0 unp 0 | PASS 0.7083 margin +0.2083 fa 0.0833 unp 2 | **NA (NO_JSON — cell structurally blocked, BUG-1113)** |
| Ornith-1.5-35B-A3B-REAP-19B | — | REFUSED 0.4167 unp 14 | — |

The 35B beats the incumbent on BOTH gated roles and is the only model with a valid tool-calling reading. It still may NOT take the review seat: the generator is `Qwen3-Coder-30B-A3B`, so a Qwen reviewer breaks generator != verifier (D-3176/D-3168). That is a **rule cost, recorded as such**: the best-measured reviewer (0.9583) is barred by a constraint the incumbent (0.9167) satisfies.

### 9c. Calibration receipts (D-3178 VERIFY layer, `hardware_calibrate.py --record`, n=3)

| model | weights | decode t/s | prefill t/s | source |
|---|---|---|---|---|
| **Qwen3.6-35B-A3B-6bit** | **27.1 GB** | **49.42** | **417.75** | MEASURED n=3 (48.76/50.47 decode; 407.58/425.25 prefill) |
| gpt-oss-20b-MXFP4-Q8 | 11.2 GB | 40.47 | 275.88 | MEASURED n=3 |
| Qwen3-Coder-30B-A3B | 16.0 GB | 44.39 | 281.65 | MEASURED n=3 |
| Ornith-1.5-35B-A3B-REAP-19B | 11.5 GB | 48.54 | 396.63 | MEASURED n=3 |

Resolver verdict: `brain = Qwen3.6-35B-A3B-6bit PROVISIONAL (decode 49.42)`, `plan = QUALIFIED (gate=True)`, `analyze = QUALIFIED (gate=True, prefill 417.75)`, `review = gpt-oss QUALIFIED`. An earlier smoke figure of 70.05 t/s is NOT adopted — the instrument's 49.42 is the reading that survives, and the delta is the prefix-cache difference between a warm repeat and a cold run.

### 9d. THE HIDDEN CONFLICT that decides the assignment: residency, not accuracy

The same resolver, on the same run, prints `RESIDENCY 55.6 GiB of 31.0 usable — the assigned WEIGHTS exceed the budget: the engine evicts between roles, so a call that crosses roles pays a cold load`. Before this candidate existed the figure was **28.5 GiB of 31.0 — it FIT**. So adopting the 35B as an always-resident brain turns a co-resident portfolio into an evicting one, and the tax is paid at every stage boundary (measured cold load ~20 s). Accuracy bought, wall-clock sold. The mitigation that preserves both: phase-aligned residency — `brain` + `review` on gpt-oss (11.2 GB, co-resides with Coder 16.0 + MiniCPM 1.3 = 28.5, FITS) and the 35B loaded for the **plan** and **analyze** phases, where the cold load is amortised across a batch instead of paid per call. `config/model_roles.yaml` is deliberately NOT rewritten: the resolver's ranking keys `brain` on decode tps alone (the brain gate is None), so its top pick ignores co-residency — a proposal, not an approval (D-3035).

### 9e. Finetune search for plan / tool-calling — classified, and the answer is that mitigation beat replacement

Mined `Qwen3.6-35B-A3B` to 200 repos and to every MLX build (D-3161: the top page is a ranking, not a census). Classified only those that could plausibly change plan/tool-calling behaviour on this machine:

| candidate | class | reason (measured or read from its own card) |
|---|---|---|
| `mlx-community/Qwen3.6-35B-A3B-6bit` (incumbent artifact) | **ADOPT** | PASSES both gates at 0.9583/0.9167 with the thinking-off config; no download needed |
| `stamsam/…-Claude-4.7-Opus-Reasoning-Distilled-MLX-oQ4-MTP` | **WATCH (named trigger)** | the only MLX build carrying **MTP tensors verified in oMLX** (`mtp_num_hidden_layers=1`, 42 tensor entries, `language_model.mtp.fc.weight`). Explicitly "not a new training run" — a conversion of `r3lax/lordx64`. Trigger: adopt only if the base's plan margin ever falls under the gate, then re-run the same two gates before promotion |
| `allura-org/Qwen3.6-35B-A3B-Anko` | **SKIP** | Doubao-Seed distillation whose card *requires* a `You are Claude…` system prompt and says "DO NOT USE QWEN'S SAMPLERS" (temp 1.1) — both conflict with R7 temp 0.0 and with Maxwell's own system prompts; no MLX build exists (GGUF only), so adoption costs a conversion plus a full gate battery for zero measured evidence |
| `texdata/Qwen3.6-35B-A3B-Tool-Slo-LoRA-v3` | **SKIP** | Slovenian **medical** tool-calling LoRA, author states "Ni evalviran" (not evaluated); wrong domain, wrong language, peft adapter not servable by oMLX unmerged |
| `nerkyor/…-DSV4Pro-SFT-GPT56Sol-RL-Agent` | **SKIP for now** | the only agentic-RL SFT found, but GGUF-only and unmeasured on any of our instruments; a 20 GB+ conversion gamble against a base that already passes |
| `deadbydawn101/RavenX-CyberAgent-…-Pentester-BugHunter-RATH-mlx` | **SKIP (category)** | cybersecurity fine-tune family (17+ repos); objective function categorically different from an orchestrator's |
| `lordx64`, `hesamation` …-Claude-4.7/4.6-Opus-Reasoning-Distilled (base tunes) | **REFERENCE** | the upstream of the one WATCH build; read for provenance, not adopted |

**Answer to the owner's question:** there is no finetune on Hugging Face with evidence of being better at plan/tool-calling on THIS machine, and there does not need to be — the failure was a config fault worth 42x in latency and +0.58 in plan accuracy, fixed in one config key. Replacement would be a 20 GB download against a base that already clears both gates.

### 9f. MTP: measured lever, wrong bottleneck, and no artifact for this checkpoint

- **It does improve decode, and only decode.** Native MTP is self-speculative: every drafted token is verified by the target model, so output is **identical** — accuracy cannot move. Prefill is untouched, so the `analyze` role gains nothing.
- **The measured precedent on this machine is 1.54x decode** (D-3177, `Qwen3.8-27B-MTP4` vs the same checkpoint without it). That number is a different model and is NOT transferable as a claim about the 35B.
- **No MTP artifact exists for the artifact we run.** `~/models/Qwen3.6-35B-A3B-6bit` contains **no** `mtp*` file (`find` returns nothing), and HF carries only `mlx-community/Qwen3.6-35B-A3B-MTP-4bit` (**0.475 GB, head-only: config.json + model.safetensors**) and `-MTP-5bit`. There is **no 6-bit MTP build**. Grafting a 4-bit head onto 6-bit weights is a *hypothesis* (D-3036), not a plan — the `stamsam` card shows MTP tensors quantised **with** their checkpoint (`language_model.mtp.fc.weight` inside the model), which is evidence against a la carte grafting.
- **Therefore the MTP question is really "4-bit+MTP vs 6-bit plain".** Decode at 49.42 t/s is not this machine's bottleneck — `brain` calls are already sub-second and `analyze` is prefill-bound at 417.75 t/s. The 4-bit+MTP path is interesting for a *different* reason: 19 GB instead of 27.1 GB would materially relieve the 9d residency conflict. **Recommendation: DEFER MTP; the trigger to spend 20 GB is a role that needs sustained bulk generation, and the cheaper first test is the ALREADY-ON-DISK 4-bit** (`~/Library/CloudStorage/Dropbox/app/models/Qwen3.6-35B-A3B-4bit`, 19 GB, no download) run through the two gates — if 4-bit matches 6-bit on the gates, the 4-bit+MTP checkpoint becomes a low-risk upgrade for residency AND speed at once.

### 9g. Benchmark-configuration changes applied (config-first, no new constants)

1. `config/pipeline_config.yaml`: new `models.verifier.thinking_off_models: [Qwen3.6-35B-A3B-6bit]` — a SEPARATE key from `reasoning_off_models`, because `reasoning_off_prefix` is OpenAI-Harmony vocabulary and is meaningless noise to a Qwen template. Two mitigations, two keys; neither family inherits the other's lever.
2. `pipeline/pipeline_paths.py`: `VERIFY_THINKING_OFF_MODELS` resolved from that key (C12 — no model name in code).
3. `tools/model_eval_suite.py` **and** `pipeline/omlx_call.py`: the same lever applied in BOTH paths, so bench and production cannot diverge (that divergence is what made BUG-262's tool-calling rows meaningless).
4. `config/hardware_profile.yaml`: `Qwen3.6-35B-A3B-6bit` declared as a candidate with `roles: [brain, plan, analyze]` and its measured `why`. Additive only; `roles` deliberately excludes `review` (9b, cross-family rule).

## 2026-10-30 (9h) — THREE NAMED CANDIDATES SCREENED, AND A CLAIM FROM §9f IS RETRACTED: A 6-BIT MTP BUILD DOES EXIST

### 9h.0 RETRACTION FIRST (D-3038: what we rejected is registered with its reason, and a wrong claim is retracted rather than quietly dropped)

§9f concluded: *"there is NO 6-bit MTP build"*. **That is FALSE and it is retracted.** MEASURED 2026-10-30 against the Hub API: **`scottlowry/Qwen3.6-35B-A3B-oQ6e-mtp` exists** — tags `mlx, oq, quantized, mtp, base_model:Qwen/Qwen3.6-35B-A3B, 6-bit`, `lastModified 2026-10-25`, and its `model.safetensors.index.json` declares **2052 tensors of which 42 are `mtp.*`**, i.e. a COMPLETE 6-bit checkpoint with the MTP head quantised *with* its weights (not a grafted head). The earlier conclusion came from a `find` over the local store plus a `-MTP-4bit`/`-MTP-5bit` name search that did not reach the `oQ6e` naming. **The lesson is the naming one:** a quantiser's product is named after the quantiser (`oQ4e`, `oQ6e`), so a search for `MTP-6bit` cannot find it.

What this changes, and what it does not: it makes a 6-bit+MTP upgrade path REAL (28.235 GiB, of which the MTP head is 0.656 GiB, at an effective **6.746 bits/weight** over four storage formats — affine 6-bit/g128, 6-bit/g64, 8-bit/g128, 8-bit/g64 and BF16 for 1.329% of weights). It does **not** change the brain arithmetic below, because 28.235 GiB still cannot co-reside with the reviewer.

### 9h.1 THE THREE NAMED REPOS, EACH CLASSIFIED WITH ITS READING

| repo | size | quant | MTP tensors | verdict | reason (measured, not inferred) |
|---|---|---|---|---|---|
| `scottlowry/Ornith-1.5-35B-A3B-oQ4e-mtp` | **21.595 GB = 20.11 GiB** | 4-bit (oQ) | **42, verified** (`language_model.mtp.fc.weight` + 41 layer tensors; `mtp_num_hidden_layers: 1`) | **SKIP as a brain** | 20.11 GiB + 11.25 GiB reviewer = **31.36 GiB against 31.0 usable** — it misses the only non-evicting shape by **0.36 GiB**, while its own pruned sibling reaches plan PASS at 11.51 GiB with zero download (§9h.3). MTP buys DECODE, and the `analyze` role is PREFILL-bound (D-3177). |
| `leonsarmiento/Huihui-Qwen3.6-35B-A3B-abliterated-6bit-XL-MTP-mlx` | **30.604 GB = 28.5 GiB** | 6-bit | declared (`mtp` tag, `mlx-vlm`) | **SKIP on three counts** | (1) 28.5 GiB of 31.0 leaves 2.5 GiB — it cannot share residency with anything; (2) **abliterated** = refusal behaviour surgically removed, which is a calibration/instruction-following change on the very axis a fail-closed pipeline depends on, and no gate has seen it; (3) `image-text-to-text` via mlx-vlm processor path adds a failure surface the pipeline does not use. |
| `scottlowry/Qwen3.6-35B-A3B-oQ6e-mtp` | **30.317 GB = 28.235 GiB** (repo carries a SECOND, orphaned 30.3 GB shard set → 60.5 GB total; the index resolves only the `-of-00007` set) | 6-bit | **42, verified** | **WATCH — the only MTP upgrade worth a later A/B** | It is the SAME base as `Qwen3.6-35B-A3B-6bit` but a DIFFERENT quantiser (oQ mixed-precision 6.746 bpw vs mlx-community uniform 6-bit), so it is **not** numerically a drop-in: both gates must be re-passed. +1.17 GiB over the incumbent buys an accuracy-INVARIANT decode gain (every drafted token is verified by the target). **Trap recorded:** a plain `hf download` fetches all 60.5 GB, because the orphaned `-of-00006` shards are repo files the index never references. |

### 9h.2 WHY THE 20.11 GiB FIGURE IS THE DECIDING ARITHMETIC

Usable residency is **31.0 GiB** (`scripts/hardware_calibrate.py` ROLE ASSIGNMENT / RESIDENCY block, derived from the engine's own hot-cache ceiling and the measured 8.0 GiB KV reserve). Weight bytes are the instrument's own `bytes` field, not a README claim:

| model | weights | decode t/s | prefill t/s | plan acc | review acc | fits WITH the 16.00 GiB generator? |
|---|---|---|---|---|---|---|
| `Ornith-1.5-35B-A3B-REAP-19B` | **11.51 GiB** | 49.42 | 379.62 | **0.8333 PASS** | 0.6667 REFUSED | **16.00+11.51+1.32 = 28.83 ✓** |
| `gpt-oss-20b-MXFP4-Q8` | **11.25 GiB** | 40.15 | 274.78 | 0.7083 PASS | **0.9167 PASS** | **16.00+11.25+1.32 = 28.57 ✓** |
| `Qwen3.8-27B-MTP4` | 15.17 GiB | 14.22 | 48.48 | 0.9167 PASS | — | 31.17 ✗ (by 0.17) |
| `Qwen3.6-35B-A3B-6bit` | **27.07 GiB** | 49.55 | 416.86 | 0.9167 PASS | 0.9583 PASS (**barred**, Qwen generator) | 43.07 ✗ |
| `scottlowry/…oQ6e-mtp` (proposed) | 28.235 GiB | unmeasured | unmeasured | unmeasured | unmeasured | 44.24 ✗ |
| `scottlowry/…Ornith-oQ4e-mtp` (proposed) | 20.11 GiB | unmeasured | unmeasured | unmeasured | unmeasured | 31.36 ✗ **by 0.36 GiB** |

**The shape that fits is not the shape with the highest point estimate.** `Ornith-REAP-19B` for plan/analyze + `gpt-oss-20b` for review + `MiniCPM5-2B` = **22.76 GiB, one resident set, ZERO eviction boundaries**, against the incumbent arrangement's measured `RESIDENCY 55.6 GiB of 31.0 usable — the engine evicts between roles`.

### 9h.3 THE ORNITH FAMILY FINALLY MEASURED, AND THE GAP TO THE 35B IS NOT STATISTICALLY REAL

Two faults, both fixed today (BUG-1114, BUG-1115), had made every earlier Ornith number meaningless. Under one coherent configuration (temp 0.0, `thinking_off_models`, truncation-aware harness, same fixture digest, 24 items):

- `Ornith-1.5-35B-A3B-REAP-19B` — plan **PASS 0.8333** margin +0.333 false_approve 0.0 false_reject 0.125 unparsed 0; review **REFUSED 0.6667** false_approve **0.2917**; toolcalling **0.750 VALID n=20**. Plan mean **3.43 s/item, 88 completion tokens**.
- `Qwen3.6-35B-A3B-6bit` — plan PASS 0.9167 margin +0.4167 fa 0.0 unp 0; review PASS 0.9583 (barred); toolcalling 0.750. Plan mean 4.53 s/item.

**PAIRED ITEM ANALYSIS, because a 2-item gap invites a wrong conclusion:** both right 20, only-35B right **2**, only-Ornith right **0**, both wrong 2 (shared failure `pq2-gate-the-role`). **McNemar exact two-sided p = 0.500** on 2 discordant pairs. The single-proportion SE is 0.056 (35B) and 0.076 (Ornith), so the 0.083 difference sits inside one standard error.

**Conclusion, stated as the rule requires (D-3109/D-3036):** on this fixture the 35B and the REAP-19B are **not measurably different as planners**, and the 35B's advantage is **+2 items out of 24 (p=0.5) paid for with +15.56 GiB of residency and an eviction boundary**. A 24-item binary fixture can separate 0.58 from 0.92; it cannot separate 0.83 from 0.92. **Nothing in this record licenses "the 35B plans better".**

### 9h.4 IS QWEN3.8 A BETTER STRATEGIC PLANNER THAN QWEN3.6 OR ORNITH? NO RECEIPT SAYS SO.

`Qwen3.8-27B-MTP4` plan **0.9167** vs `Qwen3.6-35B-A3B-6bit` **0.9167** — tied, on the same fixture, under the same conditions. Per-item: **complementary single failures** (3.8 fails `pq2-correct-by-new-record`; 3.6 fails `pq2-disclose-then-measure`; both fail `pq2-gate-the-role`). Wall clock: **18.56 s mean per plan item vs 4.53 s — 4.1x slower**. So the standing "Qwen3.8 until Qwen4" rule is a **POLICY** preference; it is NOT supported by any measurement of superior strategic planning, and it should stop being described as if it were (D-3262: a stale grounding fact is a finding to report, not a reason to proceed). It IS supported as a *continuity* choice: a larger dense model, already re-downloaded and gate-passing, whose behaviour is known.

**Structural gap this exposes (named, not fixed):** the plan fixture is **SATURATED** — two candidates tie at 22/24. A saturated instrument cannot rank its own top. Until a harder planning fixture exists (longer horizons, multi-step dependency, a distractor), no plan-role decision may be justified by accuracy, only by residency, latency and policy.

### 9h.5 TRIAGE OF THE IN-FLIGHT DOWNLOAD — an OWNER act, with the arithmetic attached

`~/.omlx/models/scottlowry/Ornith-1.5-35B-A3B-oQ4e-mtp` was downloading throughout this pass (12 GiB of 21.595 GB, 3 `*.incomplete` at 14:52; `hf_download_tasks.json` still reads `status: pending, progress: 0.0` — the task file's progress fields are NOT live, BUG-1111's warning holds). **Recommendation: stop it.** Three readings decide it — (1) it cannot enter the non-evicting shape (31.36 > 31.0 GiB); (2) the family's pruned sibling already **passes** the planner gate at 11.51 GiB with zero download; (3) its distinguishing feature is MTP, which accelerates DECODE and the brain role is PREFILL-bound. That is a recommendation, not a unilateral act: it is the owner's transfer to cancel.

### 9h.6 CORRECTION TO 9h.3 (2026-10-30 15:12, controlled A/B, same day) — ORNITH'S PLANNER FIGURE IS A RANGE, NOT A POINT, AND THE TWO ARMS CANNOT BE SEPARATED

§9h.3 reported Ornith at plan **0.8333**. A controlled full-fixture A/B (24 items, same fixture digest, same engine 0.7.3rc1, same 900-token cell budget) shows the ORIGINAL config — Harmony prefix + `chat_template_kwargs` + `thinking_budget 256` — at **acc 0.9167 (22/24), mean 87 tokens, max 131, 0 truncated, 0 unparsed, 3.27 s**, against the config of record (kwargs only) at **0.8333 (20/24), mean 88 tokens, max 130, 0 truncated, 0 unparsed, 3.35 s**.

**Two corrections follow, both against this session's earlier reasoning.**
1. **The 2026-10-27 damage was NOT the lever.** Those rows show `fx= None` in `governance/plan_quality_gate_bench.jsonl` — no fixture digest — while today's show `ddd40f50b39aeaed`. **Two runs whose instrument identity differs cannot be pooled or attributed across**, so the 965-token/17-truncation reading came from a different instrument (fixture version or engine state), not from the prefix. BUG-1115's causal claim is retracted in the buglog on the same reading.
2. **Ornith's planner accuracy is therefore reported as 0.8333-0.9167 across two configurations that differ by 2 items**, which is noise at n=24 (McNemar p≈0.500 on 2 discordant pairs; single-proportion SE 0.056-0.076). The higher arm is recorded WITH ITS NUMBER as an available alternative, not as a rejected one — and the config of record keeps the ontologically correct arm, because "a prefix its template has no token for" (D-3034) is not a lever and no evidence at this n licenses re-adopting it.

**Net effect on the decision, and it strengthens rather than weakens it:** on this instrument `Qwen3.6-35B-A3B-6bit` (0.9167), `Qwen3.8-27B-MTP4` (0.9167) and `Ornith-1.5-35B-A3B-REAP-19B` (0.8333-0.9167) are **indistinguishable as planners**, so the plan/analyze choice must be made on residency and latency — where Ornith wins on both — and not on accuracy, where nothing separates them.

### 9h.7 THE FAMILY QUESTION IS SETTLED — ORNITH IS QWEN3.5-MoE, NOT A CROSS-FAMILY ALTERNATIVE (2026-10-30)

**The question the whole pass hinges on: is Ornith "derived from Qwen", and does that bar it from the R5 reviewer seat the way Qwen3.8 is barred?** Answered by reading the model's own `config.json`, not by reputation:

- `ornith-ai/Ornith-1.5-35B-A3B` → `model_type: qwen3_5_moe`, `architectures: ["Qwen3_5MoeForConditionalGeneration"]`, `text_config.model_type: qwen3_5_moe_text`, `vision_config.model_type: qwen3_5_moe_vision`, `vocab_size: 248320` (the Qwen3 tokenizer), `hidden_size: 2048`. The `scottlowry/…-oQ4e-mtp` quant carries the SAME `model_type: qwen3_5_moe` and `architectures`.
- **Verdict:** Ornith-1.5 is a **Qwen3.5-MoE fine-tune/rebrand** of the same 35B-A3B size class. It is **NOT a distillation** in the strict sense (a distillation compresses a larger teacher into a smaller student; Ornith is the SAME 35B-A3B size, so it is a same-size derivative, not a compressed one). For the only rule that cares — D-3176/D-3168, generator ≠ verifier *across families* — **Ornith shares the Qwen lineage exactly as Qwen3.8 does, and is barred from the R5 seat on the same ground** (`not_candidates_why` already cites "Qwen lineage" for Qwen3.8).
- **Consequence for the R5 seat:** there is now NO third cross-family reviewer candidate. The R5 seat is `gpt-oss-20b-MXFP4-Q8` alone, and this is not a preference, it is a family-arithmetic fact: every Qwen-lineage model (Qwen3.6, Qwen3.8, Ornith) is barred; gemma is REFUSED (false_approve 0.125); Ornith is both barred AND REFUSED (review 0.6667, false_approve **0.2917**, receipt `ts 2026-10-30T14:52:27`). **Qwen3.6 scores the highest raw review (0.9583) of any model measured, but the rule bars it — that asymmetry is exactly BUG-1116 and it is now confirmed, not hypothetical.**

### 9h.8 THE oQ4e-mtp DOWNLOAD COMPLETED — §9h.5's "STOP IT" RECOMMENDATION IS MOOT (2026-10-30)

`~/.omlx/models/scottlowry/Ornith-1.5-35B-A3B-oQ4e-mtp` is now **fully materialised: 20 GiB, 5 safetensors shards (`model-00001..00005`), `config.json`, `chat_template.jinja`, tokenizer, `oq_imatrix_report.json`** — complete, no `*.incomplete` remaining. §9h.5's "stop the in-flight transfer" instruction is retired by completion, not by decision. The arithmetic that made it skippable is unchanged: 20.09 GiB + gpt-oss reviewer 11.25 GiB = **31.34 GiB > 31.0 usable**, and its MTP head accelerates DECODE while the plan/analyze role it would serve is PREFILL-bound. **Keep it on disk as a WATCH artifact (its full-35B sibling may out-score the pruned REAP-19B on a harder fixture), but do not make it resident and do not benchmark it for S4** — see §9h.9.

### 9h.9 WHY S4 SHOULD NOT MOVE TO ORNITH — A FAMILY-CONCENTRATION BLIND SPOT, NOT A CAPABILITY ONE (2026-10-30)

The user asked whether S4 (the discipline/domain classifier, currently `gpt-oss-20b`, already retiring to `ModernBERT` student per D2577/D2580) should switch to Ornith. **Answer: no, and it should not even be benchmarked for S4.** Three grounds, all read from the current config:

1. **Unmeasured.** There is no S4-classification receipt for Ornith; every number for it (plan 0.8333-0.9167, review REFUSED, toolcalling 0.75) is a *different role*. Proposing it for S4 would be a hypothesis, not a recommendation (D-3036).
2. **Family concentration.** S4's silver labels are verified by a 3-model cross-family vote whose current voters are DeepSeek + Qwen3.8 + Qwen3-Coder — **two of three already Qwen-lineage**. Making the S4 teacher Ornith (Qwen-lineage) would leave gpt-oss as the only non-Qwen model in the entire label path, i.e. one family's systematic blind spots would pass undetected through both the label and its verification. The R5 seat is already the only guaranteed cross-family checkpoint; widening Qwen's share of the classifier path erodes the one diversity guarantee the pipeline still enforces.
3. **Forked trajectory.** S4 is mid-retirement to ModernBERT (a cross-family, 100×-cheaper student). Re-pointing it at a 20 GiB Qwen MoE is rework against an already-decided direction (D-3262: re-examine, then decline).

**The same family-concentration test is the hidden conflict to hold EVERY future proposal against:** count how many of {generate, plan, analyze, toolcall, classify, review, verify} resolve to a Qwen-lineage model. The stack is safe while the VERIFICATION boundary (review + the 3-voter label check) stays cross-family. Any proposal that puts another Qwen-lineage model on the verify side must be refused on the same ground, whatever its accuracy.

## 2026-10-30 (9i) — lc_reasoning DRAINED, SIX EXTERNAL MODELS SCREENED, ALL REJECTED FOR BRAIN (D-3038 register)

### 9i.1 THE 16k LONG-CONTEXT-REASONING SUITE IS COMPLETE — FINAL TABLE

`lc_reasoning` (6 items, 16k context, numeric exact-match) ran to completion. Final scores, read from `governance/model_eval_checkpoint.jsonl`:

| model | score | per-item secs | size | lineage |
|---|---|---|---|---|
| gpt-oss-20b-MXFP4-Q8 | **6/6** | 7.6–108.3 | 11G | gpt_oss |
| Qwen3.6-35B-A3B-6bit | **6/6** | 8.2–79.8 | 27G | qwen |
| Qwen3.8-27B-MLX-4bit | **6/6** | 94.7–603.7 (attempts=2) | 15G | qwen |
| Qwen3-Coder-30B-A3B-Instruct-MLX-4bit | **1/6** | 6.0–205.1 | 16G | qwen |
| Ornith-1.5-35B-A3B-REAP-19B | **0/6** | 0.6–75 | ~12G | qwen |

Two findings, each a receipt not a hypothesis:
1. **Qwen3-Coder is 1/6** on 16k long-context numeric reasoning — its wrong answers are degenerate stubs (`ANSWER: 1035`, `ANSWER: 1034`, completion_tokens 7–8) suggesting a prompt-following/format failure on this task, not a code defect. It remains the S5_GENERATOR/code seat and is validated by humaneval/mbpp/hardcode/toolcalling, **not** by lc_reasoning; it must never be proposed as brain. This is a named negative (D-3038), not a fix item.
2. **Qwen3.8's 6/6 came with attempts=2** (a retry on every item, raw secs inflated); even so it is the slowest brain candidate by ~5–6x. §9h.5 already established the brain role is **prefill-bound**, so its decode-oriented MTP head is the wrong lever.

### 9i.2 SIX EXTERNAL MODELS SCREENED — ALL REJECTED, WITH REASONS (so none is re-proposed from memory)

| candidate | verdict | reason (read from its own config/README, not reputation) |
|---|---|---|
| `mlx-community/gpt-oss-20b-OptiQ-4bit` | **REJECT** | Same base (`openai/gpt-oss-20b`), same 11G. Its only benchmark table compares OptiQ vs a **uniform-4 strawman** (+18.03), never vs MXFP4-Q8. gpt-oss ships **natively in MXFP4**; MXFP4-Q8 is the native format with no re-quant error, OptiQ is a re-quantization. No device-matched A/B exists. Zero evidence of superiority over the model already resident. |
| `mlx-community/Qwen3.6-35B-A3B-OptiQ-4bit-REAP-19B` | **REJECT** | REAP prunes 128/256 experts → 18.8B params, Capability 76.57 vs parent 80.03 (**-3.47**), **MMLU -21.4** (83.7→62.3). Worse than the dense 6-bit already on disk (6/6 lc_reasoning, full 35.1B). The 13.8G/11.6G memory saving is not needed. Also Qwen-lineage (qwen3_5_moe). |
| `kapitsaprime/Clover-35B-A3B-Preview-MLX-4bit` | **REJECT** | `mlx-lm has no clover_moe` — it runs **only on Kapitsa**, a different Metal engine. Adopting it forks the serving stack (second engine + quant toolchain) = the exact cascading-inconvenience tax to avoid. Speed (319–332 tok/s) measured on **M5 Max 128GB**, not this M1 Max. 114 downloads, 2 likes, "Preview", 2 days old. |
| `HireTheRobots/Qwen3.8-27B-Turbo-Brilliance-50X-Reasoning-Instruct-MTP-MLX-4bit` | **REJECT** | "50X" and MTP are M4/M5 vendor claims. MTP speculative decode is a **NET LOSS (0.55–0.91x)** on M1 Max (ARahim3/mlx-dspark#38, `scripts/mtp_ab.py`) — native MTP is M5-TensorOps-only. |
| `scottlowry/Qwen3.8-27B-oQ4e-mtp` | **REJECT** | Same MTP net-loss on M1 Max. Its base (Qwen3.8) already scores 6/6 but at 424–604 s/item — too slow for brain regardless of the drafter. (Distinct from the already-materialised `scottlowry/Ornith-…-oQ4e-mtp` §9h.8.) |

**Net answer to "are these faster/more accurate/better than the proposed brain?":** no. Every speed claim above is an M4/M5 vendor number; every "OptiQ beats the default" claim is against a strawman baseline; the one genuinely different engine (Clover/Kapitsa) is an infrastructure fork. The proposed brain `gpt-oss-20b-MXFP4-Q8` (6/6, 11G, cross-family) stands.

### 9i.3 BRAIN DECISION STATUS — NOT FLIPPED, AND WHY

lc_reasoning shows gpt-oss and Qwen3.6 both 6/6. The brain seat stays **gpt-oss-20b-MXFP4-Q8 (PROVISIONAL)** on three grounds that lc_reasoning alone cannot overturn: (1) the role is **prefill-bound** (§9h.5) so Qwen3.6's decode edge is not the binding constraint; (2) gpt-oss is **cross-family** — it is the only non-Qwen model in the {brain, review, analyze} cluster, and moving brain to Qwen3.6 would triple Qwen's share of the core path (§9h.9 family-concentration test); (3) gpt-oss at 11G leaves 43G for co-residency vs Qwen3.6's 27G. A multi-suite run (toolcalling + ifeval + planning) is the only instrument that could justify a flip, and it has not run.

## 2026-10-30 (9j) — ORNITH-REAP vs QWEN3.6-OPTIQ-REAP HEAD-TO-HEAD, AND THE BRAIN-SPLITTING STRATEGY

### 9j.1 ORNITH-1.5-35B-A3B-REAP-19B vs QWEN3.6-35B-A3B-OPTIQ-4bit-REAP-19B — SAME RECIPE, DIFFERENT BASE

The owner's question was the direct cross-examination, and the two models are the **same recipe applied to two bases**: both are REAP 50%-expert-pruned (128/256), OptiQ-4bit, 18.8B params, ~13 GB, of a 35B-A3B Qwen3.5-MoE. The only variable is the base fine-tune (Ornith-1.5 vs Qwen3.6).

| dimension | Ornith-REAP-19B | Qwen3.6-OptiQ-REAP-19B |
|---|---|---|
| published Capability Score | **NONE — card says "not separately benchmarked"** | **76.57** (own table) |
| own on-card measurement | KL 0.331 from unpruned parent ("indistinguishable in review") | MMLU 62.3, GSM8K 90.5, IFEval 76.9, BFCL 91.5, HumanEval 90.2, HashHop 48.0 |
| device lc_reasoning (16k) | **0/6** | parent (dense 6-bit) **6/6** |
| device review (R5) | **REFUSED** (0.6667, false_approve 0.2917) | parent (dense 6-bit) **0.9583 raw** (but BARRED) |
| device plan | 0.8333–0.9167 | parent 0.9167 |

**Verdict on the head-to-head, for brain/reasoning/planning: Qwen3.6-OptiQ-REAP-19B wins** — it is the only one of the two with a published capability score, and its base line (Qwen3.6) beats Ornith's line decisively on every device receipt we hold (6/6 vs 0/6 reasoning; 0.9583 vs REFUSED review). The Ornith card itself concedes it has no independent benchmark.

**The one place Ornith *claims* an edge is coding/agentic — and it is a vendor claim, contradicted by our receipts, and NOT yet device-tested.** The Ornith-1.5-35B-A3B *parent* card claims Ornith beats Qwen3.6-35B-A3B on SWE-bench Verified (79 vs 73.4) and Terminal-Bench (67.8 vs 52.5). Three cautions apply before this is treated as anything: (1) it is unpruned-vs-unpruned, not the REAP checkpoints; (2) it is vendor-published (D-3036: hypothesis, not evidence); (3) our device receipts run the *opposite* way on reasoning/review. The coding question is therefore **genuinely open** and is the reason the coding benchmark (§9i.3 next step) must run — but the claim does not justify keeping Ornith resident for a code seat without a device receipt.

**"Worth to swap?"** We already hold the **dense Qwen3.6-35B-A3B-6bit (6/6, full 35.1B)** — which beats *both* REAP variants (the pruned 18.8B checkpoints lose -3.47 capability / -21.4 MMLU). So downloading Qwen3.6-OptiQ-REAP-19B would be a *downgrade from what is already on disk*. The only live question is whether Ornith's coding claim justifies a device coding run; it does not justify a download or a resident seat yet.

### 9j.2 THE BRAIN-SPLITTING STRATEGY (PROPOSAL — owner-gated, not applied)

The brain is currently ONE seat (gpt-oss, PROVISIONAL) and gpt-oss also holds review + analyze — a single-model concentration. The measured edges license a split into cognitive sub-functions, subject to the §9h.9 family-concentration rule (verify side stays cross-family):

| cognitive function | seat | lineage | receipt | status |
|---|---|---|---|---|
| verify / review (R5 gate) | gpt-oss-20b-MXFP4-Q8 | gpt_oss | false_approve 0.0000, ONLY passer (§9h.7) | LOCKED |
| analyze (structured extraction) | gpt-oss-20b-MXFP4-Q8 | gpt_oss | 275.88 prefill QUALIFIED; cross-family | LOCKED |
| decision / synthesis | gpt-oss-20b-MXFP4-Q8 | gpt_oss | cross-family anchor; **no dedicated "decision" receipt exists** | KEEP (default, HYPOTHESIS) |
| deep reasoning (16k multi-step) | Qwen3.6-35B-A3B-6bit | qwen | 6/6 lc_reasoning, fastest (~80s) | PROPOSED (new) |
| planning / strategy | Qwen3.6-35B-A3B-6bit | qwen | 0.9167 @ 4.53s — tied with Qwen3.8 but **4.1x faster** | PROPOSED (displaces Qwen3.8) |
| code / S5 | Qwen3-Coder-30B | qwen | humaneval/mbpp PROVISIONAL | LOCKED |
| classify | MiniCPM5-2B-MLX | — | 80.77 PROVISIONAL | LOCKED |
| tool-call loop | MiniCPM5-2B / Ornith-1.5-9B | — | 2.1s / 11.5s completed loop | LOCKED |

**Qwen3.8-27B's fate under this split:** with plan moving to Qwen3.6 (same 0.9167 accuracy, 4.1x faster), Qwen3.8 has **no measured edge** — its plan seat is a continuity preference, not a measurement (§9h.4 already said so). It is retained as (a) the continuity fallback, (b) the **dense-27B architecture hedge** (Qwen3.6 is MoE, Qwen3.8 is dense — different failure modes), and (c) the explicit **Qwen4-27B upgrade slot** the owner names. KEEP on disk, move plan to Qwen3.6, leave Qwen3.8 as plan-fallback/Qwen4-slot.

**Named gap (not papered over):** there is **no dedicated "decision" or "strategy" suite** in the registry (proxies are planning/plan_quality/delegation/voting/abstain). The "decision → gpt-oss" seat is therefore a **cross-family default, not a measured win** (D-3036). To make decision/strategy a measured split needs a fixture that does not yet exist — flagged, not hidden.

**Family-concentration audit of this split (generate side):** Qwen = {reason, plan, code} (3); non-Qwen = {verify, analyze, decision, classify} (4). Verify boundary stays gpt-oss (cross-family). Balanced, but note the **single cross-family hold** risk: gpt-oss is the only non-Qwen model in the core path, so retiring it from any seat without a non-Qwen replacement would erase the diversity guarantee.

## 2026-10-30 (9k) — TWO FINDINGS FROM THE CODE-SEAT AUDIT: AN UNSUPPORTED CLAIM AND A RESIDENCY TAX §9j.2 DID NOT FLAG

### 9k.1 THE "CODE SEAT VALIDATED BY humaneval/mbpp/hardcode" CLAIM HAS NO RECEIPT (D-3034 — a claim whose referent does not exist)

MEASURED 2026-10-30: `governance/model_eval_checkpoint.jsonl` holds **zero** rows for suites `humaneval`, `mbpp`, or `hardcode` — for any model. The handoff (`HANDOFF_20261030_MODEL_SCREENING.md` §2.4) and the earlier "Qwen3-Coder validated by humaneval/mbpp/hardcode/toolcalling" wording therefore assert a validation that never ran. The only toolcalling rows are Ornith-20 / Qwen3.6-20 / gpt-oss-1 (the gpt-oss-1 is the BUG-1113 empty-final-content NO_JSON case). `model_roles.yaml` is correct that code is `PROVISIONAL`; the prose overstates it. **Corrected by firing the coding benchmark (this pass):** `humaneval mbpp hardcode` across Qwen3.6-35B-A3B-6bit / Qwen3-Coder-30B / Ornith-REAP-19B — the FIRST device receipt for the code seat. A decision made on the old wording ("code → Qwen3-Coder LOCKED") was made on an unsupported claim (D-3262 — report, do not proceed silently).

### 9k.2 THE §9j.2 plan→Qwen3.6 MOVE CARRIES A RESIDENCY TAX THE TABLE DID NOT CARRY (cascading-inconvenience check)

§9j.2 proposed "planning/strategy → Qwen3.6-35B-A3B-6bit (0.9167 @ 4.53s, 4.1x faster)". The table cited the per-item wall-clock win but **not the residency cost**: Qwen3.6 is **27.07 GiB** (§9h.2), which **cannot co-reside** with the 16 GiB generator + 11.25 GiB reviewer (16.00+27.07+1.32 = **44.39 GiB > 31.0 GiB** non-evicting shape). The "4.1x faster" holds only while the model is already resident; a cold load costs 42–134 s TTFT (corrected DELEGATE-002 rule), which erases the win for a short planning burst. So moving plan→Qwen3.6 turns every plan call into an eviction boundary — the exact tax §9h.2 warned against. **The §9j.2 plan seat must stay on a resident-size model until either (a) the owner accepts the eviction, or (b) a harder planning fixture un-saturates (§9h.4) and a resident-size Qwen planner is measured ahead.** gpt-oss (11.25 GiB) already passes plan (0.7083) and IS resident — the cheap resident option.

### 9k.3 "TWO BRAINS" IS PHYSICALLY A SEQUENTIAL CROSS-CHECK, NOT A CO-RESIDENT ENSEMBLE (answers the 2-brain question)

gpt-oss (11.25 GiB) + Qwen3.6 (27.07 GiB) = **38.3 GiB** as two resident brains; +16 GiB generator = **54 GiB = the policy ceiling with zero margin**, and ~54 GiB ≫ the ~31 GiB non-evicting shape. **Two full brains do not co-reside on this M1 Max.** The only "two-brain" pattern that fits is the one already in force: **sequential generate → cross-family verify (R5, generator ≠ verifier)**, where gpt-oss is the only measured R5 passer (false_approve 0.0000) and the second "brain" is invoked on the high-stakes/verify/decision boundary, not resident in parallel. "Always two brains" = prefill latency tax (the role is prefill-bound, §9h.5) with no measured gain; "a cross-family second opinion where the decision is irreversible" = already the design.

## 2026-10-30 (9l) — CODING BENCHMARK DRAINED, ORNITH VENDOR CLAIM REFUTED, AND THE RESOLVER ALREADY SEATS QWEN3.6 FOR brain/plan/analyze

### 9l.1 THE CODE SEAT IS NOW MEASURED — Qwen3-Coder WINS, ORNITH'S VENDOR CODING CLAIM IS REFUTED (D-3038)

`humaneval mbpp hardcode` across Qwen3.6-35B-A3B-6bit / Qwen3-Coder-30B / Ornith-REAP-19B drained (649 s, 162 rows). This is the FIRST device receipt for the code seat, and it RETIRES the §9k.1 unsupported-claim defect:

| suite | Qwen3-Coder | Qwen3.6-35B | Ornith-REAP-19B |
|---|---|---|---|
| humaneval (25) | **0.80** | 0.52 | 0.60 |
| mbpp (25) | **0.68** | 0.68 | 0.56 |
| hardcode (4) | 1.00 | 1.00 | 1.00 (trivial/saturated) |

**Verdict:** Qwen3-Coder wins or ties every real suite (0.80/0.68). Ornith-REAP loses the only suite where it was hyped (coding/agentic): its parent card's SWE-bench 79 vs 73.4 / Terminal-Bench 67.8 vs 52.5 claim (§9j.1) is now a **named negative** — device humaneval 0.60 vs Qwen3-Coder 0.80 runs the OPPOSITE way. Qwen3.6's low humaneval (0.52) is consistent with its 1/6 lc_reasoning: it is a reasoner/planner, not a coder. **Code seat stays Qwen3-Coder, now QUALIFIED-by-receipt (not PROVISIONAL-by-assertion).**

### 9l.2 THE RESOLVER ALREADY SEATS brain/plan/analyze → Qwen3.6; model_roles.yaml IS STALE (the D-3260 re-examination finding)

`python3 scripts/hardware_calibrate.py` (read-only) and BUG-1116's 17:57 selftest (15/15) BOTH show the live resolver seats:

| seat | model | metric |
|---|---|---|
| brain | Qwen3.6-35B-A3B-6bit | decode 49.42 (gpt-oss 40.47) |
| plan | Qwen3.6-35B-A3B-6bit | decode 49.42, plan_quality pass (0.9167) |
| analyze | Qwen3.6-35B-A3B-6bit | prefill 417.75 (gpt-oss 275.88) |
| review | gpt-oss-20b-MXFP4-Q8 | seconds_per_item 0.353, r5_review pass, cross-family |
| code | Qwen3-Coder-30B | decode 44.39 |
| classify | MiniCPM5-2B | decode 80.77 |

`config/model_roles.yaml` on disk still shows brain=gpt-oss / plan=Qwen3.8 / analyze=gpt-oss — it was generated BEFORE Qwen3.6's receipts landed today. So **§9i.3 ("brain stays gpt-oss") and §9j.2 ("analyze → gpt-oss LOCKED") are STALE**: both were decided when Qwen3.6 was UNMEASURED. Now measured, Qwen3.6 beats gpt-oss on BOTH prefill (417.75 vs 275.88) and decode (49.42 vs 40.47), so the resolver flips brain+analyze to it the moment `--write` runs. The cross-family hold on {brain, analyze} was never a POLICY bar — it was a stale generated file. The resolver's own report confirms the residency tax: **"RESIDENCY 55.6 GiB of 31.0 usable — the engine evicts between roles"** (§9k.2, now resolver-confirmed).

### 9l.3 OWNER RATIFICATIONS (2026-10-30)

1. **Two-brain tiered policy APPROVED**: cross-family verify gate (gpt-oss) invoked at high-stakes/irreversible/decision boundaries; NOT a co-resident ensemble (§9k.3 — 38.3 GiB two-brains + 16 GiB generator = 54 GiB ceiling).
2. **plan/strategize → Qwen3.6 RATIFIED** — and it is the resolver's natural outcome, not an override (§9l.2).
3. **Finalized "when to use what"** (see §9l.4 table): Qwen3.6 = workhorse (brain/plan/analyze/long-context); gpt-oss = cross-family gate (review + decision boundary); Qwen3-Coder = code; MiniCPM5 = classify/tool-loop.

### 9l.4 FINALIZED ROLE TABLE + THE LONG-CONTEXT-REASONING 1st CANDIDATE

| function | model | family | receipt (measured) |
|---|---|---|---|
| brain (workhorse) | Qwen3.6-35B-A3B-6bit | qwen | decode 49.42, prefill 417.75 |
| plan / strategy | Qwen3.6-35B-A3B-6bit | qwen | 0.9167 @ 4.53 s |
| analyze | Qwen3.6-35B-A3B-6bit | qwen | prefill 417.75 (fastest) |
| **long-context reasoning** | **Qwen3.6-35B-A3B-6bit (1st)** | qwen | prefill 417.75, lc_reasoning 6/6 @ 8.2–79.8 s, 262144 declared ctx |
| code / S5 | Qwen3-Coder-30B | qwen | humaneval 0.80, mbpp 0.68 |
| review (R5 gate) | gpt-oss-20b-MXFP4-Q8 | gpt-oss (cross) | false_approve 0.0000, ONLY passer |
| decision (2nd brain @ boundary) | gpt-oss-20b-MXFP4-Q8 | gpt-oss (cross) | cross-family anchor |
| classify | MiniCPM5-2B | minicpm | 80.77 |
| tool-call loop | MiniCPM5-2B / Ornith-1.5-9B | minicpm / qwen | 2.1 s / 11.5 s |

**Long-context 1st candidate = Qwen3.6-35B-A3B-6bit.** Grounds: fastest measured prefill (417.75 t/s — long-context is prefill-bound), 6/6 lc_reasoning at the fastest per-item wall-clock (max 79.8 s vs gpt-oss 108.3 s vs Qwen3.8 603.7 s), 262144 declared canonical ctx, and it is ALREADY the brain/analyze seat so it costs no extra residency (ONE 27.07 GiB load serves brain+plan+analyze+long-context). **Honest caveat (D-3036):** lc_reasoning is 16k and SATURATED (3-way 6/6); the plan/analyze `min_ctx` of 131072 is "currently unmetered" for every model, so no candidate is MEASURED beyond 16k. The 262144 figure is a DECLARED capability, not a receipt. The instrument that would rank long-context reasoners on accuracy is a harder fixture (longer than 16k, multi-hop, distractor) — same un-saturation needed as §9h.4's plan fixture.

### 9l.5 FAMILY-CONCENTRATION AUDIT OF THE FINALIZED STACK (the load-bearing caveat)

Qwen-lineage now holds {brain, plan, analyze, code} = 4 generate-side seats; gpt-oss holds {review, decision} = 2 boundary seats; MiniCPM holds {classify, tool-call} = 2 (a third family). **The cross-family guarantee reduces to ONE model (gpt-oss) at ONE boundary (R5 review + high-stakes decision).** The §9h.9 rule is satisfied (verify boundary stays cross-family), but the margin is now thin: the two-brain tiered policy (§9l.3) is **LOAD-BEARING, not optional** — if the gpt-oss gate is ever skipped for a "cheap" generation, there is ZERO cross-family protection in the thinking path. The 3-voter S4 label check is already 2/3 Qwen (DeepSeek + Qwen3.8 + Qwen3-Coder), so gpt-oss's review seat is the only hard non-Qwen checkpoint left. This is a named risk, not a fix item — it is discharged by enforcing the tiered policy, which must be minted as a FORMAL decision (see next step) so it survives a naive `--write`.

### 9m.1 RETRACTION (2026-10-30 20:40) — §9l.2's "the resolver already seats brain → Qwen3.6" IS NOT EVIDENCE OF A ROUTE (BUG-1117)

§9l.2 read the resolver's ROLE ASSIGNMENT block as proof the runtime brain had moved, and concluded the only gap was
a stale file. **That was a category error and is retracted here.** `scripts/hardware_calibrate.py` writes
`config/model_roles.yaml`, and **nothing in the tree reads that file**: `grep -rl 'model_roles.yaml' --include=*.py .
| grep -v hardware_calibrate` → no output. `config/hardware_profile.yaml#roles` is read by `hardware_calibrate.py`
alone (5 hits, all inside it). A resolver SEAT is a ranked recommendation inside a report; a ROUTE is a value some
code resolves. The report was right about the ranking and wrong about the world.

**Consequence:** the planned `--write` would have rewritten an unread face, and the planned mint would have cited it as
if a policy had landed. Both were stopped. **Nothing was minted and no config was written this pass** (BUG-1117).

### 9m.2 THE ROUTE AUDIT — THREE NAMESPACES OWN ROUTING, AND `brain` IS NOT ONE OF THEM

Each row is a value that RESOLVES (D-3034), with the reader that proves it routes:

| function | the value that RESOLVES | model | reader |
|---|---|---|---|
| interactive agent brain | `model_assignments.yaml#harness_roles.AGENT_LOOP_SHORT.model` | **gpt-oss-20b-MXFP4-Q8** | `pipeline/subagent_recipe.py:100`, `scripts/harmony_red_loop.py:279`, `pipeline/harness_env.py` (GOOSE_MODEL) |
| long-ctx agent edit | `…harness_roles.AGENT_EDIT_LONG_CONTEXT` | gpt-oss (one-shot, `class: agent_probe`) | same readers; the class is enforced by `role_model()` |
| pipeline generator | `pipeline_config.yaml#models.generator.model` | Qwen3-Coder-30B-A3B | every stage script |
| pipeline verifier | `pipeline_config.yaml#models.verifier.model` | gpt-oss | S5, cross-family to the Qwen generator |
| delegate (MCP) | `pipeline_config.yaml#mcp.delegate_local.allowed_models` | 5 models — **Qwen3.6 ABSENT** | `maxwell_mcp_server.py:293` refuses anything else |
| role ontology | `hardware_profile.yaml#roles` → `model_roles.yaml` | Qwen3.6 / Coder / gpt-oss / MiniCPM | **no runtime reader; owned by nothing** (`artifact_ownership.yaml` declares neither file) |

So the ratified "strategize/plan → Qwen3.6" is **currently unexecutable**: not the agent brain, not the generator, not
the verifier, not delegate-eligible, and the archived `PLANNER` role is a row with no consumer (BUG-1084). The owner
ratified a capability, and no value in the OS resolves to it.

### 9m.3 THE CHOICE BEFORE THE OWNER — route A or route B (the face is not the decision)

**Route A — phase-aligned residency (RECOMMENDED).** `AGENT_LOOP_SHORT` stays gpt-oss; a NEW named harness role
(e.g. `PLANNER_STRATEGY`: Qwen3.6, `class: agent_probe`, `mode: oneshot`, `not_a_loop:` naming the 131k prefill
bill) plus `Qwen3.6-35B-A3B-6bit` added to `delegate_local.allowed_models`. Arithmetic: hot loop = gpt-oss 11.2 +
Coder 16.0 + MiniCPM 1.3 = **28.5 of 31.0 GiB: FITS**, zero evictions across a brain→code→review cycle; Qwen3.6
(27.1) loads ONLY for a planning/analysis phase, where one cold load is amortised over a batch. Cross-family holds
**by construction** in the loop (gpt-oss thinking, Qwen-Coder generating, gpt-oss reviewing) — which IS the two-brain
policy the owner approved. Cost: planning is a named role, not the always-on default.

**Route B — literal flip** (`AGENT_LOOP_SHORT` → Qwen3.6). Gain: the stronger planner (plan_quality 0.9167 vs
0.7083) on every turn and the best measured prefill (417.75 t/s). Loss: a 27.1 GiB brain cannot co-reside with the
16.0 GiB generator, so **every brain→code→brain cycle pays two evictions** (6.24 s of weights each per
`config/agent_context.yaml#model_load_s`, plus an uncached prefix — the 42–134 s TTFT class), and the generate path
becomes **mono-lineage Qwen** (brain + coder both Qwen), leaving gpt-oss as the single cross-family point at the
review gate. Rule: Route B only if a session's value is dominated by thinking rather than by building.

**What is NOT a decision:** re-running `--write`. It changes a document nobody reads; it must FOLLOW the route, never
substitute for it.

### 9m.4 SIX HIDDEN CONFLICTS THAT WOULD HAVE BECOME FUTURE TAX (forensic audit, pre-commit)

1. **A face promoted to policy (governance illusion).** `model_roles.yaml` has no reader; mint + `--write` would have
   presented a landed policy over an unchanged runtime. *Mitigation:* declare both config files in
   `artifact_ownership.yaml` with `consumers: []` plus an explicit `exempt_reason`, so
   `check_declaration_consumers.py` (today 11 homes / 14 edges, all green — these two sit OUTSIDE its population) can
   see them. **No policy content: this is the one limb that can land without an owner word.**
2. **A ratified decision with no route** (§9m.2). *Mitigation:* Route A/B, owner word, then the config write.
3. **A resolver objective that omits the deciding constraint.** `brain` ranks on `decode_tps` alone, so it re-emits
   "brain → Qwen3.6" on every run while printing `RESIDENCY 55.6 GiB of 31.0 — the engine evicts` in the same
   report. A standing recommendation that must be vetoed by hand every time is a drift generator. *Mitigation:*
   declare `co_resident_with:` on the hot-loop roles and render an EXCLUSION with its arithmetic (BUG-1117 limb 3).
4. **Two different quantities under one name "brain".** `roles.brain` (ontology, unread) vs `AGENT_LOOP_SHORT` (the
   real agent brain). *Mitigation:* never write "the brain" without its namespace; §9m.2 is the resolution table.
5. **Two different cold-load numbers.** 6.24 s = weight load (`config/agent_context.yaml#model_load_s`); 42–134 s =
   TTFT on a cold model with an uncached prompt (buglog, subagent loop). Quoting one as the other is the
   "two quantities presented as one" defect. *Mitigation:* always say which.
6. **The allowlist and the ontology disagree in BOTH directions.** `delegate_local.allowed_models` OMITS Qwen3.6
   (which the ontology recommends for 3 roles) and INCLUDES `Qwen3.8-27B-MLX-4bit` (which the ontology gives
   `roles: []`). An allowlist not derived from eligibility is a second home for one fact. *Mitigation:* derive one
   from the other, or declare the independence and why (C12/C19; D-3034).

**Also owed, from this pass:** the 21-file working tree carrying today's receipts (162 new eval rows, §9h–§9m, the
BUG-1114/1115/1116 fixes) is **uncommitted**. Under D-3036 an act that leaves no trace did not happen; those rows are
the evidence for every claim above and must be committed before the next measurement pass appends to the same
checkpoint.

## 2026-10-30 (9n) — THE oQ4e CHECKPOINT MEASURED BEFORE ITS BYTES ARRIVED: 20.61 GiB, AND IT IS THE ARTIFACT THAT MAKES §9l.3's TWO-BRAIN POLICY PHYSICALLY RESIDENT

### 9n.1 WHAT WAS READ (device-local, no vendor claim)

`Jundot/Qwen3.6-35B-A3B-oQ4e-mtp`, download IN FLIGHT into `~/.omlx/models/Jundot/` (2.3 GiB of 20.61 GiB at
21:31, five `*.incomplete` shards advancing). The bytes are not needed to price it — `model.safetensors.index.json`
and `config.json` landed first:

| reading | value | source |
|---|---|---|
| weights | **22,134,045,993 bytes = 20.61 GiB** | `index.json#metadata.total_size`, cross-checked by `pipeline/model_loadability_probe.py` → `22.13 GB` |
| tensors / shards | 2052 / 5 | `index.json` |
| quant scheme | **global `bits=4, group_size=64, affine`**, with **360 tensors overridden to 8-bit** (g64 + g128) | `config.json#quantization_config` |
| effective bits/weight | **4.925** overall, 4.786 language backbone | repo README table (quantiser's own arithmetic) |
| MTP head | **0.468 GiB**, 8 tensors, `bits=8` | README breakdown + `quantization_config …mtp.layers.0.*` |
| vision encoder | 0.832 GiB | README breakdown |
| arch | `qwen3_5_moe` / `Qwen3_5MoeForConditionalGeneration`, 40 layers, 256 experts, top-8, hidden 2048, declared ctx 262144 | `config.json` |
| **loadability** | **`LOADABLE_CANDIDATE`** — `model_type=qwen3_5_moe is implemented by the engine's mlx_lm` | `pipeline/model_loadability_probe.py`, oracle mlx_lm 0.32.3.dev8 / mlx 0.32.4 / 136 archs / **engine 0.7.3rc1** |
| quantiser | oMLX **0.7.3** improved oQe (re-quantised 2026-10-29; README says re-download earlier copies) | repo README |
| market signal | dl=15212, likes=28 (oQ6e sibling: dl=159, likes=1) | probe — **a signal, NOT an instrument** (D-3006) |

### 9n.2 THE ARITHMETIC THAT DECIDES IT — IT IS THE ENABLER OF §9l.3, NOT A MARGINAL UPGRADE

Weight bytes only, each figure measured on this box:

| shape | with `Qwen3.6-35B-A3B-6bit` | with `…oQ4e-mtp` | vs `final_ceiling` 48.4 |
|---|---|---|---|
| workhorse alone | 27.07 | **20.61** | both ✓ |
| **resident set** (workhorse + Coder 16.00 + MiniCPM 1.32) | **44.39** | **37.93** | both ✓, +5.3 vs +10.5 GiB headroom |
| **§9l.3 two-brain shape** (workhorse + Coder 16.00 + gpt-oss 11.25) | **54.32** — exceeds the **54.0 policy cap outright** and exceeds every ceiling reading | **47.86** — inside 48.4 | **the difference between a policy that can be resident and one that cannot** |
| full portfolio (+ MiniCPM 1.32) | 55.64 | **49.18** | −6.46 GiB |

So the honest answer to "is oQ4e better than 6-bit for Route B" is: **on memory, yes and materially — 6.46 GiB, which
is exactly the amount by which the owner-ratified two-brain tiered policy (§9l.3 item 1) fails to fit with 6-bit.**
On speed and quality it is **unmeasured** and no claim is made (D-3036). The `-mtp` in the name is **not** a speed
promise here: D-293 measured MTP **0.98x NEUTRAL** on this M1 Max for short-JSON decode
(`governance/mtp_ab_results.jsonl`, n=8), which is the agent-loop's dominant shape.

### 9n.3 THE HIDDEN TAXES IN THIS PATH, NAMED BEFORE THE BYTES LAND

1. **The engine turns MTP ON by itself.** Receipt, Ornith-oQ4e discovery at 15:14:59: `Applied initial settings for
   Ornith-1.5-35B-A3B-oQ4e-mtp: {'temperature': 1.0, 'top_p': 0.95, 'top_k': 20, 'mtp_enabled': True}`. Two taxes:
   (a) `mtp_enabled: True` is applied to a `-mtp` checkpoint by DEFAULT, so D-293's measured-neutral result must be
   re-checked on this artifact rather than assumed either way; (b) **the initial sampling is temperature 1.0** — any
   call path that relies on the SERVER default instead of passing `temperature=0.0` would silently generate at 1.0
   against R7. The check is one command per path, not a rewrite.
2. **A quant change voids the 6-bit receipts.** Every Qwen3.6 number on file (49.42 decode, 417.75 prefill, plan
   0.9167, lc_reasoning 6/6) is for `…-6bit` bytes. oQ4e is a different artifact: `4.925` bpw mixed-precision, so
   **none of those numbers transfers** (D-3034). Gating the 6-bit and routing the oQ4e would be a receipt for bytes
   nobody serves. Gate the artifact you pipe to.
3. **Zero brain-gate receipts for either artifact.** No T-187 two-step dependent loop, no `lc_reasoning`, no drift
   eval has been run on an oQ4e checkpoint, and the 6-bit's three numbers are the *reason* §9l.3 was ratified —
   which means the ratified policy currently rests on receipts for an artifact that this download is about to
   supersede. That is the real cost of the swap, and the gates are cheap to re-run.
4. **D-291 is stale.** It pins oMLX `0.7.0.dev2`; the live engine is **0.7.3rc1** and the checkpoint was produced by
   0.7.3. Arch support is measured (`qwen3_5_moe` implemented), and the oQe scheme is standard MLX affine
   (bits/group_size per tensor), so the format risk is LOW — but `rc1` ≠ the `0.7.3` the quantiser names, and that
   residual is recorded rather than dismissed.
5. **D-294 is the already-registered instrument for the quality question.** "oQ4e/oQe quantization A/B for S2/S4
   (A10 instrument)" has been **ACTIVE since 2026-09-21** and unexecuted. The 4-bit-vs-6-bit quality delta does not
   need a new decision invented — it needs that decision run.

### 9n.4 A CORRECTION TO §9h.8 (D-3034: a claim must resolve)

§9h.8 states `~/.omlx/models/scottlowry/Ornith-1.5-35B-A3B-oQ4e-mtp` is "**fully materialised: 20 GiB, 5 safetensors
shards**" and instructs "keep it on disk as a WATCH artifact". **That no longer describes the machine.** MEASURED
2026-10-30 21:25: the path does not exist, no `scottlowry` org folder exists, nothing of it is in `~/.Trash` or
`models_archive`, and no `model-0000*-of-00005` shard exists anywhere under `~/.omlx` or `~/models`.
**The receipt for the disappearance is the engine itself:** `~/.omlx/logs/server.log` →
`2026-10-30 17:15:25,002 omlx.admin.routes — Deleted model directory: …/scottlowry/Ornith-1.5-35B-A3B-oQ4e-mtp`,
followed two lines later by `Removed empty org folder`. So this was a **deliberate admin deletion, NOT data loss** —
no bug is logged. What IS retired is §9h.8's WATCH instruction: it is retired **by a receipt, not by a decision**.

### 9n.5 WHAT WOULD CLOSE THIS ENTRY

1. When the download completes: `pipeline/model_loadability_probe.py` again (it will then read local bytes) + one
   real load + one call — a model that loads is not a model that serves.
2. Run the three brain gates on **these** bytes (T-187 two-step dependent loop, `lc_reasoning` at 16k, drift eval),
   and record them as the oQ4e artifact's own receipts, not as Qwen3.6's.
3. Decide `mtp_enabled` on measurement, not by the engine's default.
4. Only then may §9l.3's ratified policy be written into a route — and BUG-1118 must be settled first, because the
   co-residency threshold that route will be checked against is the one BUG-1118 says is currently wrong.

### 9n.6 THE OPTION SET CLOSED WITH THE ENGINE'S OWN READINGS (D-3161/D-3038)

Every 4-bit-or-better Qwen3.6-35B-A3B checkpoint that came up in this pass is now classified, each by
`pipeline/model_loadability_probe.py` against the engine we actually run (mlx_lm 0.32.3.dev8, 136 architectures,
engine 0.7.3rc1) — not by a download count:

| repo | verdict | reading |
|---|---|---|
| `Jundot/Qwen3.6-35B-A3B-oQ4e-mtp` | **ADOPT-CANDIDATE (downloading)** | `LOADABLE_CANDIDATE` 22.13 GB, 20.61 GiB, quantised by **oMLX 0.7.3 itself**, 4.925 bpw, MTP head 0.468 GiB |
| `samuelfaj/Qwen3.6-35B-A3B-4bit-MTPLX-Optimized-Speed` | **SKIP** | `LOADABLE_CANDIDATE` but **22.09 GB — no memory advantage over oQ4e's 22.13 GB**, a third-party quantiser (ungated), dl=265/likes=6. It would cost a full gate re-run to buy 0.04 GB. |
| `mlx-community/Qwen3.6-35B-A3B-MTP-4bit` | **SKIP — DECLARED NEGATIVE** | **`ARCH_UNSUPPORTED`: `model_type=qwen3_5_mtp` has no module in the engine's mlx_lm build.** Its 0.48 GB total also identifies it as an MTP head/drafter, not a checkpoint. This is the BUG-808/D-3151 shape: a name that reads loadable resolves to an architecture the engine refuses. |
| `scottlowry/Qwen3.6-35B-A3B-oQ6e-mtp` | **WATCH** (unchanged, §9h.1) | `LOADABLE_CANDIDATE`, 60.44 GB repo / 28.235 GiB resolved index — it buys decode, not footprint, so it cannot relieve the residency conflict that §9l.3 depends on. |
| `scottlowry/Ornith-1.5-35B-A3B-oQ4e-mtp` | **SKIP as brain** (unchanged) + bytes deleted 17:15:25 (§9n.4) | 20.11 GiB; 20.11 + 11.25 = 31.36 under the old yardstick, and its pruned sibling reaches plan PASS at 11.51 GiB with zero download. |

**Why oQ4e is the only one that survives the comparison:** it is (i) the SMALLEST of the loadable full checkpoints,
(ii) produced by the engine's own quantiser at the engine's own version, and (iii) the only one whose bit budget was
allocated by measured layer sensitivity rather than uniformly — `oq_imatrix_report.json` records `enabled: true`,
`entry_count: 523`, `calib_dataset: oqe_code_multilingual`, `zero_count_experts: 0`, `active_ratio: 1.0`,
`min_count: 10` over 31,488 experts, i.e. the expert-importance matrix covered every expert with no zero-count
holes. That last line is the one that matters for a MoE: a calibration set that never routed to an expert would
quantise that expert from noise.

## §9o — THE oQ4e ARTIFACT'S OWN GATE RECEIPTS, AND A CORRECTION OF §9n.2's ARITHMETIC (2026-10-30, measured)

> Appended rather than edited into §9n: §9n.2's numbers came from MODEL-CARD weights and are superseded here by the
> ENGINE's own accounting. The claims below are the ones that resolve; §9n.2 is history.

### §9o.1 THE THREE BRAIN GATES, ON THESE BYTES (owner green-light 2026-10-30)

| gate | instrument | oQ4e result | 6-bit arm, same instrument |
|---|---|---|---|
| T-187 two-step dependent loop | `scripts/measure_subagent_loop.py --two-step` | **PASS** read=1 lookup=1 key 7, answer `token-7` (`temp/t187_oq4e_20261030.json`) | **PASS** read=1 lookup=1 key 7 (`temp/t187_6bit_20261030.json`) - measured tonight, it had NO T-187 row before |
| lc_reasoning @16k | `tools/model_eval_suite.py --suites lc_reasoning` | **6/6 = 1.0000** exact (326 s, 6 rows) | 6/6 = 1.0000 (pre-existing) |
| drift leg A - class | `--suites stability` (30 = 10 items x 3 reps) | **0.6000** | **0.6000** |
| drift leg B - code-review | `--suites reviewing` (10) | **1.0000** | **1.0000** |
| drift leg C - summ | `--suites summ_extractive` (20) | **0.9500** | **0.9500** |

**THE DRIFT LEGS CANNOT DISTINGUISH THESE TWO ARTIFACTS AT ALL: 40/40 PAIRED ITEMS AGREE, 0 DISAGREE**
(`stability` keyed by `stab_key` x 3 reps, `reviewing` and `summ_extractive` by id). Not "the same accuracy" - the
same items right and the same items wrong. A 4-bit sensitivity-allocated quantization reproduced a 6-bit checkpoint's
behaviour on every drift item this OS can grade. That is the strongest available counterfactual for the quant swap and
it is a MEASUREMENT, not a prior borrowed from the 6-bit's file.

**BUT NO FLOOR IS DECLARED FOR THE DRIFT GATE, so it cannot PASS or FAIL mechanically.** `config/eval_integrity.yaml`
carries no threshold for `stability` / `reviewing` / `summ_extractive`; D-3104's "class 0.80 / code-review 0.80 /
summ 0.85 - no catastrophic drift" was prose. By D-3034 a verdict that names a number but resolves no threshold
declares nothing, so tonight's 0.60 / 1.00 / 0.95 is a READING with no gate around it. Declaring the floor is an owner
act (it decides what a brain may be). Recorded, not invented.

### §9o.2 THE ARITHMETIC, CORRECTED TO THE ENGINE'S OWN NUMBERS (and §9n.2 WITHDRAWN)

`/v1/models/status` publishes `resident_estimated_size` per model - the number the engine PLANS with - and the log
publishes the ACTUAL on unload. Both, GiB:

| | planning estimate | measured actual |
|---|---|---|
| Qwen3.6-35B-A3B-6bit | 28.42 | **27.07** (`freed=27.07GB`) |
| Qwen3.6-35B-A3B-oQ4e-mtp | 21.64 | **20.77** (`actual: 20.77GB`) / 21.37 (`freed=`) |
| Qwen3-Coder-30B-A3B | 16.80 | - |
| gpt-oss-20b-MXFP4-Q8 | 11.81 | 11.25 (`freed=`) |
| Phi-4-mini-instruct-8bit (PINNED) | 3.99 | 3.89 |
| MiniCPM5-2B-MLX | 1.38 | - |
| Qwen3-4B-Instruct-2507 | 2.21 | - |

Shapes (estimate / measured), and the threshold they must clear - **the engine evicts against an ADMISSION SOFT TARGET,
printed by itself: 46.11-47.17 GiB tonight, moving with the ceiling** (`soft_threshold 0.85`), NOT against the 48-53
GiB `final_ceiling` and NOT against the 30.7 GiB prefill-safe budget:

| shape | 6-bit | oQ4e | delta | verdict against a 46.1-47.2 target |
|---|---|---|---|---|
| brain alone | 28.42 / 27.07 | 21.64 / 20.77 | 6.78 | both fit |
| brain + code | 45.22 / 43.87 | 38.44 / 37.57 | 6.78 | 6-bit is AT the target |
| brain + code + pinned Phi-4 | **49.21 / 47.86** | **42.43 / 41.56** | 6.78 | **6-bit is IN THE EVICTION BAND; oQ4e is 4-5 GiB under** |
| brain + code + pinned + MiniCPM5 | 50.59 / 49.24 | 43.81 / 42.94 | 6.78 | ditto |
| TWO-BRAIN (+ gpt-oss) | 61.02 / 59.67 | 54.24 / 53.37 | 6.78 | **neither fits** |

**§9n.2's conclusion is WITHDRAWN.** It said oQ4e (47.86) makes the owner-ratified two-brain tiered shape fit inside
48.4 while 6-bit (54.32) does not. Measured: the two-brain shape is 54.24 GiB estimated and 53.37 GiB measured at
oQ4e - **over the admission target at BOTH quantizations**. What oQ4e actually buys is the HOT LOOP (brain + code +
the pinned probe) moving from the eviction band into 4-5 GiB of headroom, which is worth having and is a smaller
claim. The tiered two-brain policy must therefore be executed as ON-DEMAND loading at role boundaries, and the thing
worth measuring next is the boundary cost, not the residency.

### §9o.3 THE TWO THINGS THAT STILL BLOCK A ROUTE WRITE (unchanged in kind, narrower in scope)

1. **`plan_quality` has never been run on these bytes.** The 6-bit's 0.9167 (22/24) is its OWN receipt. oQ4e holds
   lc_reasoning + loop + drift and NOT the plan gate, so the planner seat is still graded-on-the-other-artifact.
   One command closes it (`--suites plan_quality`, 24 items, ~2 min warm).
2. **The served context window for this id is UNRESOLVED.** `~/.omlx/model_settings.json#models.Qwen3.6-35B-A3B-oQ4e-mtp`
   declares `max_context_window: null` while `/v1/models` advertises `max_model_len: 262144` and
   `~/.omlx/settings.json#sampling.max_context_window` is `32768`. Three numbers, one id. The `plan` and `analyze`
   roles declare `min_ctx: 131072`, so **whether oQ4e may hold those seats is currently decided by an unset field** -
   and a route write that assumes 131k would be asserting a served window nobody has measured. Resolve by sending a
   real >32k request (the receipt), not by reading a third number.

### §9o.4 WHAT THE ENGINE DID TO THE CANDIDATE WITHOUT BEING ASKED (unchanged, now measured on these bytes)

`Applied initial settings for Qwen3.6-35B-A3B-oQ4e-mtp: {'temperature': 1.0, 'top_p': 0.95, 'top_k': 20, 'mtp_enabled': True}`
(22:09:51). Both harnesses send `temperature: 0.0` explicitly, so R7 held for every number above. MTP is ON and it is
doing real work: `MTP[8] finish=length tokens=444 cycles=136 tok/cycle=3.26 accept=305/336 (90.8%)`. Any client that
relies on the SERVER's defaults is at temperature 1.0 - the standing conflict recorded in §9n.3 is still standing.

### §9o.5 CAN A SECOND MODEL RUN **IN PARALLEL** WITH THE BRAIN? MEASURED, NOT ASSUMED (2026-10-30)

The engine permits it on paper: `~/.omlx/settings.json#scheduler.max_concurrent_requests = 6`, and two models were
resident at once all evening (`loaded_count 2`). So the question was put to the device with one prompt, one
`max_tokens=256`, temperature 0.0, warm on both lanes (`temp/concurrency_probe_20261030.json`):

| arm | wall | tokens | tok/s |
|---|---|---|---|
| MiniCPM5-2B solo | 2.85 s | 256 | **93.8** |
| oQ4e solo | 4.85 s | 256 | **54.0** |
| MiniCPM5-2B **concurrent with oQ4e** | 6.54 s | 256 | **40.0** (0.43x) |
| oQ4e **concurrent with MiniCPM5** | 8.10 s | 256 | **33.0** (0.61x) |
| **both, wall to finish both** | **8.10 s** | 512 | aggregate **63.2 tok/s** |

Sequential wall for the same two turns = 2.85 + 4.85 = **7.70 s**; concurrent = **8.10 s**. So two decodes at once is
**5% SLOWER in aggregate** (63.2 vs 66.5 tok/s), while each lane loses 39-57% of its own rate. Decode on this box is
memory-bandwidth-bound: contention does not create throughput, it divides it and adds scheduling cost. **Parallelism
therefore buys LATENCY FOR THE SMALL LANE, never machine throughput** - a 6.5 s router answer while the brain works is
a real user-facing win, and a "run two loops in parallel to go faster" plan is refuted by this table.

Two further measured constraints on the same idea:
1. **The 1B candidate does not exist on this machine.** `~/.cache/huggingface/hub/models--inference-optimization--Qwen3.8-1.0B-A0.6B`
   and `models--piskle--Qwen3.8-0.6B` are **4.0 KB metadata directories** (no weights, no snapshot files) and neither id
   is served by the engine. Using one requires a download, an adoption, and its own T-187/T-214 receipt - and the size
   class is where loop capability dies: gemma-4-E4B (**~4B**) FAILS the dependent second step (read=1, lookup=0), while
   MiniCPM5-2B is the FASTEST passer measured (1.2 s, 81-84 tok/s). The measured loop worker at that size is already
   MiniCPM5-2B.
2. **`scheduler.chunked_prefill = false` with `prefill_priority = context`** means one long prefill owns the engine: a
   131k `analyze` prefill on the brain blocks a small lane's turn behind it. The pairing is therefore WORST exactly
   where it looks best (big-context brain pass + a small agent loop beside it), and any design that assumes otherwise
   needs a chunked-prefill decision first.

**Standing side-note for BUG-1119.** The harness declaration
`~/.config/goose/custom_providers/maxwell_omlx.json` now lists **12** ids, not 11: `Qwen3.6-35B-A3B-oQ4e-mtp` was added
to run the gates, and `Qwen3.6-35B-A3B-6bit` was added because the INCUMBENT had never been declared either (which is
why it had no T-187 row). Declaring an id is not routing it: no role, allowlist or `harness_roles` value was touched.


## §9p — THE LOOP-WORKER QUESTION ANSWERED BY MEASUREMENT, THE CONTEXT CONFLICT CLOSED FROM THE ENGINE'S OWN SOURCE, AND A DELETION CENSUS TAKEN IN REAL BYTES (2026-10-30)

### §9p.1 THE LOOP WORKER IS Qwen3-4B, NOT (ONLY) MiniCPM5-2B — and the reading that decides it is WARM WALL TIME, not tok/s

Owner question: "isnt better to run Qwen3-4b for loopenineering /subagent task or both qwen3-4B and mincpm5 aswell? for better efficiency?"

`scripts/measure_subagent_loop.py --two-step` (T-187: read a tool's output, then use ONLY that output's value to call a
second tool; a distractor is present; a key that cannot be guessed). MEASURED 2026-10-30, same evening, same engine
(0.7.3rc1), all receipts on disk:

| model | verdict | slowest turn | per-turn wall (s) | decode (tok/s) | turns |
|---|---|---|---|---|---|
| Qwen3-4B-Instruct-2507-4bit, COLD | PASS | 4.0 s | 3.96 / 0.59 / 0.48 | 52.1 / 71.6 / 66.2 | 3 |
| Qwen3-4B-Instruct-2507-4bit, WARM (run 2) | PASS | **0.7 s** | 0.58 / 0.65 / 0.51 | 82.9 / 64.4 / 62.0 | 3 |
| Qwen3-4B-Instruct-2507-4bit, WARM (run 3) | PASS | **0.7 s** | 0.57 / 0.74 / 0.50 | 86.5 / 53.0 / 52.1 | 3 |
| MiniCPM5-2B-MLX, same minute | PASS | 3.7 s | 3.70 / 0.90 / 0.96 / 0.48 | 102.7 / 103.5 / 104.4 / 117.3 | **4** |

**Three findings, and one of them overturns the assumption.**
1. **Qwen3-4B PASSES the dependent two-step fixture** (read=1, lookup=1, key 7, answer token-7), reproducibly: 0.7 s
   on two consecutive runs. It is NOT in the class of gemma-4-E4B, which FAILS this fixture (read=1, lookup=0) — so
   "4B cannot drive a loop" is false as a size claim and was always a MODEL claim.
2. **Higher tok/s LOSES on the metric that matters.** MiniCPM5 decodes 102-117 tok/s against Qwen3-4B's 52-86, yet its
   slowest turn is 3.7 s against 0.7 s, because it took an EXTRA TURN (read_lines twice). A loop is priced in turns
   and wall time, never in tok/s: the small model's speed advantage is spent on re-reading.
3. **The 4.0 s "slowest turn" on Qwen3-4B's first run is the COLD LOAD, not the loop** — the same BUG-1121 shape
   already recorded: step 0 wall 3.96 s with ttft 0.31 s, steps 1-2 at 0.48-0.59 s. Any ranking taken from a
   first-ever run ranks what ran first.

**Recommendation (grounded, and deliberately narrow).** Qwen3-4B-Instruct-2507-4bit is the DEFAULT loop worker: it
passes the dependent fixture, it is the fastest to a correct dependent answer measured tonight, and it costs 2.26 GB.
MiniCPM5-2B keeps the cheap lane (1.42 GB, sub-second settle turns) for loops that need no code competence. BOTH
resident costs 3.64 GB planning / 3.60 GB measured — affordable *beside* the oQ4e brain (20.77 + 3.60 = 24.4 GB, far
under the 46.1-47.2 GiB admission target), so "both" is a memory-positive answer, not a compromise.
**WHAT REMAINS UNMEASURED, stated as such:** "loop engineering" means writing and repairing code inside the loop, and
NEITHER model has a `hardcode` (AST+execution) or `toolcalling` row. Tokens are not evidence. The settling run is
`--suites hardcode,toolcalling` on both (4 + 20 items each); nothing above claims code competence.

### §9p.2 THE SERVED-CONTEXT CONFLICT (C-5) IS CLOSED — from the engine's OWN source, not from an inference

`~/.omlx/model_settings.json#models.Qwen3.6-35B-A3B-oQ4e-mtp.max_context_window` is now **262144** (owner ran M-2;
file mtime 22:46:30). The remaining question was whether the global `sampling.max_context_window: 32768` caps it.
RESOLVED by reading the shipped engine (`/Applications/oMLX.app/Contents/Resources/omlx/server.py:2265`), a three-tier
ladder:
  1. **per-model override — `always wins`, and `max_context_window_policy` does not clamp it** (`server.py:2300`);
  2. model-native context, optionally clamped by `sampling.max_context_window_policy` when set (it is unset);
  3. the global `SamplingSettings.max_context_window` — **a FALLBACK DEFAULT, explicitly "NOT capped by the policy"**,
     reached only when tiers 1-2 yield nothing.
`get_max_context_window()` then returns `min(configured, engine-planned max_context_tokens)`, so a declared number is an
UPPER BOUND the engine narrows to what it actually budgeted at load — it cannot over-promise prompt capacity.
**CORRECTION to an earlier reading in this file:** the global 32768 was treated as a live CAP on the 6-bit brain. It is
not. The 6-bit brain declares `max_context_window: null`, so it resolves through tier 2 to its NATIVE length (262144),
not to 32768. The "three numbers, one id" conflict was two numbers plus one fallback that never applied. **C-5 CLOSED.**
The brain route write is no longer blocked by it — but note §9p.4 (C-11): what the brain SEAT resolves to today is
gpt-oss, not either Qwen3.6 artifact, so "route the brain to the oQ4e" is a swap *against gpt-oss*.

### §9p.3 DELETION CENSUS — measured in REAL bytes, including two candidates the instrument over-reported

Measured with `du -skL` per HF revision (du without -L undercounts snapshot symlinks; `du -L` on a whole repo dir
DOUBLE-COUNTS because it follows each snapshot's symlink into the same blob). Disk: 104 GiB free.

| candidate | real size | why it is a candidate | recommendation |
|---|---|---|---|
| `lmstudio-community--gemma-4-12B-it-MLX-4bit` | **6.74 GB** | registered but declared "served but deliberately never loaded/routed (rejected by D-2788)"; `reviewing_verdict` 0.7083 (below the 0.75 gate) | **DELETE** (retire the registration + the agent_context line in the same act) |
| `models--convaiinnovations--laya` | **3.22 GB** (2 revisions) | audio model, referenced by NO config and no pipeline path | **DELETE** |
| `models--BAAI--bge-m3` older revision | **2.29 GB** | two revisions materialised; the live embedding model uses one | **DELETE the older revision only** |
| `Ornith-1.5-35B-A3B-REAP-19B` | **13.74 GB** | weakest measured model on the reasoning axis: lc_reasoning **0/6** (finish=stop, 7-205 tokens, wrong arithmetic — NOT truncation, NOT a stale instrument: cfg_fp 88644722 is the corrected one), plan 0.833, reviewing_verdict 0.667 | **OWNER CALL**: delete + drop from `bench_preflight.expected_models`, or keep as the mid-size control |
| `~/models/Qwen3.6-35B-A3B-6bit` | **27.00 GB** | the brain COMPARISON ARM. Largest single item on disk | **KEEP until the brain decision is ratified and one full pipeline run passes; then archive/delete** — it is the 27 GB paid for the rollback window |
| ~40 HF metadata-only repo dirs (SmolLM family, quant variants never fetched) | ~0 GB | 1 blob each, no weights | **NO disk win.** Recorded as a declared negative: deleting them reclaims nothing and their only live effect is that `resolve_model_dir` can answer "resolves" for an id that has no weights |
| `Qwen3.8-27B-MTP4` | **0.23 GB** | — | **NOT a duplicate.** Its 3 main shards are SYMLINKS into the base 27B repo; only the 238 MB MTP head is its own bytes. An earlier reading of 16.29 GB came from following those symlinks and double-counting the base |
| `Qwen3.8-27B-MLX-4bit` | 16.08 GB | the base those symlinks point at | KEEP (it is the byte-source for two registrations — C-6) |

**Nothing was deleted in this pass** (R-D410: no pipeline output, and a model deletion is an owner act with a receipt).
`Qwen3-4B-Instruct-2507-4bit` was re-verified as ONE copy: the HF `models--mlx-community--Qwen3-4B-Instruct-2507-4bit`
dir is a 0.0 MB metadata STUB and the 2.26 GB lives once at `~/.omlx/models/mlx-community/Qwen3-4B-Instruct-2507-4bit`,
which `~/.omlx/models/Qwen3-4B-Instruct-2507-4bit` symlinks to. Same for the oQ4e: `models--Jundot--...` is a 8 KB
stub; the 22.13 GB exists once under `~/.omlx/models/Jundot/`.

### §9p.4 HIDDEN CONFLICTS — the list after tonight (C-5 CLOSED, three new)

| id | conflict | state |
|---|---|---|
| C-5 | oQ4e served window: null vs 262144 vs global 32768 | **CLOSED 2026-10-30** — declared 262144; engine ladder read (§9p.2); the global is a fallback, not a cap |
| **C-11** | **the brain SEAT resolves to gpt-oss-20b-MXFP4-Q8** (`config/model_roles.yaml#roles.brain`, status PROVISIONAL, objective decode_tps 40.47), NOT to either Qwen3.6 artifact — so "is the oQ4e better than the default 35B for brain" answers a swap the register does not currently contain: the real swap is **oQ4e vs gpt-oss** on plan_quality (0.875 vs 0.720) and reviewing_verdict (0.958 vs 0.750) | **OPEN** — and neither of those two comparisons is PAIRED |
| **C-12** | `config/model_roles.yaml` is a GENERATED face with **ZERO READERS** (BUG-1117, declared `consumers: []`). A "brain route write" into it would change nothing at runtime, while looking like a route | **OPEN — it decides WHERE the route write goes** (the read surface is `config/agent_context.yaml` + the goose provider file, not model_roles.yaml) |
| **C-13** | `plan_quality` rows carry **n=25** for Qwen3.8-27B-MTP4 and gpt-oss, and **n=24** for the three others — a ranking across TWO fixtures, and Ornith's 24 rows carry `cfg_fp: null` (pre-BUG-1112) so they are attributable to no generation config | **OPEN — BUG-1123** |
| C-1 | false phantom ⇒ `--apply` deletes a served registration | FIXED (BUG-1119) |
| C-2 | name-keyed thinking lever ⇒ false capability FAIL | instance FIXED (BUG-1120); class owner-gated |
| C-3 | `slowest_turn_s` carries the cold load; `cold_load_s` declared but absent (proved again tonight on Qwen3-4B: 4.0 s cold vs 0.7 s warm) | OPEN (BUG-1121) |
| C-6 | five model ids share one byte-copy (two registrations per model) | OPEN — two identities can be asked to hold the same weights twice |
| C-7 | pinned Phi-4 costs 3.99 GB in every shape | OPEN |
| C-8 | engine auto-applies temperature 1.0 / top_p .95 / top_k 20 / mtp_enabled True on discovery | STANDING (both harnesses pin 0.0) |
| C-9 | D-291 pins 0.7.0.dev2 while live is 0.7.3rc1 | STANDING |
| C-10 | no declared drift-gate floor | **CLOSED 2026-10-30 — D-3265** (reviewing 0.70/3, summ 0.80/4, stability SUSPENDED on BUG-1122) |
| **C-14** | the "stability" leg runs 3 reps at temperature 0.0, so its 30 rows were BYTE-IDENTICAL on all three models measured tonight — the leg's repeatability axis is deterministic by construction and cannot inform the accuracy number it is folded into | **OPEN — part of BUG-1122** |

## 9q — OWNER LANE 2026-10-30 (evening): the deletion census re-measured in REAL BYTES, the Ornith-9B use-case question, the Qwen3-4B duplicate check, and whether a 1B lane can run beside the brain

Everything below is measured on THIS machine in this turn. Where a number is a declaration rather than a reading it says so.

### 9q.1 The deletion census, CORRECTED IN REAL BYTES — and a correction to my OWN earlier numbers

| artifact | I previously reported | MEASURED now | how it was measured | verdict |
|---|---|---|---|---|
| `gemma-4-12B-it-MLX-4bit` | 6.74 GB "delete" | **0 bytes** | `find` over `~/.omlx/models`, `~/models`, `~/.cache/huggingface/hub`; only a `.locks` file and a 0.00 GB **8-bit** stub exist | nothing to delete; the 6.59 GB was a DECLARED number in `MODEL_SIZES` (D-3034) |
| `convaiinnovations--laya` | 3.22 GB "delete" | **1.42 GB** | `du -sk` on `blobs/` — its two revisions SHARE one `model.safetensors` blob (`891102d3…`), so per-revision `du -L` double-counts | retired; staged to Trash |
| `.venv_laya` (in-repo) | not counted | **0.274 GB** | `du -sh` | retired; staged to Trash |
| `Ornith-1.5-35B-A3B-REAP-19B` | 13.74 GB, OWNER CALL | **12.81 GB** | `du -sk` on `blobs/` | still OWNER CALL |
| `Ornith-1.5-9B-MLX-8bit` | not assessed | **8.88 GB** | `du -sk` on `blobs/` | see 9q.2 |
| 27 GB `Qwen3.6-35B-A3B-6bit` | KEEP | **27.09 GB** | `du -skL` | unchanged: KEEP until the brain decision is ratified + one clean pipeline run |

**Two corrections to my own earlier report, both mine, both material.** (1) "gemma-4-12B = 6.74 GB" was `du -L` on a path that
does not exist plus a DECLARED 6.59 GB from `MODEL_SIZES`; the bytes were already gone before this turn, so the only thing to
retire was its declaration — which is what was retired. (2) "laya = 3.22 GB" was a symlink-following double count; the real payload
is 1.42 GB. A `du -L` on an HF repo directory follows every snapshot symlink into the same blob, so it measures the sum of
revisions, not the disk. Per-revision `du -skL` or `du -sk` on `blobs/` is the correct instrument.

**And the fact a deletion receipt must not hide: moving to Trash reclaims NOTHING.** `df` was byte-identical across both moves
(110.0 GB free before, 108.3 GB after — and it went DOWN, because the engine and the re-measure wrote to disk in between). The
1.42 GB + 0.274 GB come back when the owner empties the Trash; until then the retirement is reversible, which is the right default
for an act of this kind and the wrong thing to describe as "space freed".

### 9q.2 Does `Ornith-1.5-9B-MLX-8bit` have a use case in Maxwell OS? — NO MEASURED ONE, and one narrow case where it could

| axis | Ornith-1.5-9B-MLX-8bit | Qwen3-4B-Instruct-2507-4bit | MiniCPM5-2B-MLX |
|---|---|---|---|
| disk (engine estimate) | **9.30 GB** (8.88 GB blobs) | **2.21 GB** | **1.38 GB** |
| decode, warm | **17.1–18.4 tok/s** (measured 2026-10-21 at 26 214 ctx: 17.12; first reading 18.4) | **62–86 tok/s** (T-187, 2026-10-30) | **102–117 tok/s** (T-187, 2026-10-30) |
| prefill | 141.4 tok/s @ 26 214 | not measured at that ctx | not measured at that ctx |
| 3-call agent loop | completed, **11.5 s** (7 of 8 served models completed) | completed, **0.7 s** warm | completed, **3.7 s** (needed an EXTRA turn) |
| dependency loop (T-187 two-step) | not run | **PASS** read=1 lookup=1 key=7 | PASS |
| eval-suite rows in the checkpoint | **ZERO** — no hardcode, toolcalling, planning, reviewing_verdict or summ row | none yet either (the settling run is outstanding) | none yet either |
| declared role | `BATCH_ONLY` (`model_assignments#harness_roles`) |

**Verdict: it has never earned a seat.** It is 4x the disk of Qwen3-4B for ~1/4 the decode, its one loop credential (11.5 s) is
16x slower than Qwen3-4B's 0.7 s, and it carries no quality row at all — so "no use case" is grounded in a measured speed deficit
and an ABSENCE of quality evidence, not in a measured failure. The honest formulation: it is unmeasured, and everything that HAS
been measured about it is dominated.

**The one condition under which it earns a seat** (stated so it is not re-proposed from memory, D-3038): if the loop lane needs a
NON-QWEN driver for R5 family independence. Today that role is gemma-4-E4B's, and gemma FAILS the dependency loop (lookup=0). So
Ornith-9B would be the only non-Qwen model that completes a loop. That is a real argument — but the loop lane's verifier is
gpt-oss-20b (non-Qwen, measured 0.9167 on the R5 fixture), so diversity is already covered at the VERIFIER seat, where R5 actually
binds. **Recommendation: delete (8.88 GB) unless the owner wants a family-diverse loop driver; it is an OWNER CALL, not a
recommendation, because it is the only non-Qwen loop-capable artifact on the box.**

### 9q.3 Is Qwen3-4B downloaded twice? — NO. One copy, proved by inode

| path | what it is |
|---|---|
| `~/.omlx/models/Qwen3-4B-Instruct-2507-4bit` | **a symlink** → `~/.omlx/models/mlx-community/Qwen3-4B-Instruct-2507-4bit` |
| `~/.omlx/models/mlx-community/Qwen3-4B-Instruct-2507-4bit` | the real directory, 2.12 GB |
| `~/.cache/huggingface/hub/models--mlx-community--Qwen3-4B-Instruct-2507-4bit` | metadata only (0.00 GB of blobs) |

`stat -f "%i %z"` on `model.safetensors` through both paths: **inode 261316591, size 2 263 022 417 B, identical.** One copy. The
engine registers both names as one byte-set, which is exactly the `alias_map` shape in `config/agent_context.yaml` (D-3209/D-3034:
one id per bytes). Third independent verification of this question; the answer has not changed.

### 9q.4 Can MiniCPM5 AND a Qwen3-1B-class model run in PARALLEL with the brain? — the 1B lane is not available, and parallelism buys latency, not throughput

**The 1B candidates have NO weights on disk.** `models--inference-optimization--Qwen3.8-1.0B-A0.6B` and
`models--piskle--Qwen3.8-0.6B` both exist as metadata directories with an EMPTY `blobs/` — so a 1B lane cannot be measured today
without a download, and the class it would serve is already covered by a model 2.21 GB in size that PASSES the dependency loop in
0.7 s.

**What the engine actually does with concurrent requests (read from `~/.omlx/settings.json`, this turn):**

```
scheduler: {max_concurrent_requests: 6, chunked_prefill: false, prefill_priority: "context", decode_fairness: true}
memory:    {soft_threshold: 0.85, hard_threshold: 0.95, prefill_safe_zone_ratio: 0.8}
idle_timeout: {idle_timeout_seconds: 300}
```

So concurrency IS allowed (6 in flight), but with `chunked_prefill: false` and `prefill_priority: "context"` **one long prefill
owns the engine** until it finishes: a 131k-token analyze blocks the small lane rather than interleaving with it. That is the
mechanism behind the earlier aggregate measurement — **0.95x** (63.2 vs 66.5 tok/s) — parallelism on this box is
memory-bandwidth-bound, so two lanes cost the same bandwidth and finish no later in aggregate.

**Verdict (unchanged, now with the config that explains it):** run MiniCPM5 + Qwen3-4B **sequentially** as two lanes, not
concurrently, unless the work is I/O-bound (a fetch, a file walk, a pipeline stage) — in which case concurrency is free and the
engine will hold both. Adding a 1B as a third lane buys nothing: the smallest measured loop driver already costs 1.38 GB and
decodes at 102–117 tok/s, and a loop is priced in TURNS and wall time, not tokens/s. Memory is not the constraint at 3.60 GiB for
both — the constraint is the unbudgeted prefill.

### 9q.5 Hidden conflicts after this turn

| id | conflict | status |
|---|---|---|
| **C-15** | `MODEL_SIZES` omitted 52.27 GB of served models, so `total_loaded_gb()` could read 0 with 50 GB resident while `unload_idle()` evicts on that number | **CLOSED** — BUG-1124 minted and fixed (12 entries / 145.94 GB) |
| **C-16** | `plan_quality`'s published numbers are still a PRE-FIX reading: its rows now carry an `ifp` and its fixture ids are in `current_ids`, but the suite has NOT been re-measured | **OPEN** — fixed by the same mechanism, one run away; do not rank on plan_quality until it runs |
| **C-17** | EVERY fingerprinted suite re-measures once, because its old rows are `unidentified` | **DECLARED CONSEQUENCE, not a fault** — intended (that is what "a superseded instrument's verdict is not permanent" means); the code-gen suites are the expensive ones |
| **C-18** | stability TIES all three candidates at 9/10 post-fix, and item stab-8 is ambiguous by construction | **DECLARED** — a floor does not need to discriminate; recorded in `eval_integrity.yaml` so nobody reads the 9/10 tie as a ranking |
| C-11 | the brain SEAT resolves to gpt-oss-20b-MXFP4-Q8, so the real swap is oQ4e-vs-gpt-oss and it is UNPAIRED | **OPEN** — unchanged, and now the highest-leverage open item |
| C-12 | `config/model_roles.yaml` is a generated face with ZERO readers (BUG-1117), so a route write there changes nothing | **OPEN** — the read surface is `config/agent_context.yaml` + the goose provider file |
| C-13 | plan_quality pools a 25-item and a 24-item case set | **OPEN** (sub-case of C-16) |
| C-14 | the 3 stability reps are byte-identical per model at temperature 0.0 | **DECLARED** — they measure determinism, not 30 samples; grid stays 10 |
| C-1 | (FIXED BUG-1119) | closed |
| C-2 | the thinking-off lever is NAME-KEYED; the fact is a MODEL-family property | instance only; the class is M-4, still unruled |
| C-3 | `slowest_turn_s` carries the cold load (BUG-1121) | **OPEN** — re-proved this turn: 4.0 s cold vs 0.7 s warm on the same fixture |
| C-5 | served-context conflict | **CLOSED** from the engine's own resolution ladder (§9p.2) |
| C-6..C-9, C-10 | dual-id registrations; pinned Phi-4; engine sampling defaults; D-291 pin vs live 0.7.3rc1; drift floor | C-10 CLOSED (D-3265 + rc 0); the rest unchanged |

### 9q.6 What the instrument change means for anything that QUOTES a drift number

Reading from this turn forward: a stored row's identity is `model|suite|id|cfg_fp|ifp`. A row measured before 2026-10-30 carries
`ifp: null` (reported as `off-instrument`), and the gate re-grades its `pred` with the live grader so its VERDICT is current even
while its identity is old. That distinction — verdict current, identity stale — is exactly the one that was missing when gemma's
summ leg read 0.05 in the checkpoint and 0.85 in the tree. Both numbers were "true"; only one was about the instrument in force.

### 9q.5 addendum, 23:56 — C-19, and the false RED the fix nearly shipped

| id | conflict | status |
|---|---|---|
| **C-19** | the R5 reviewer gate and the planning gate cannot re-derive a verdict for ANY model: every `reviewing_verdict` / `plan_quality` row for gpt-oss-20b and gemma carries `cfg_fp: null` (they predate BUG-1112), so the gate prints `n=0, pass=False`. The 0.9167 that SEATS gpt-oss is a receipt in `r5_review_gate_bench.jsonl`, not a re-derivable reading | **OPEN** — BUG-1125; one run fixes it AND produces the paired oQ4e-vs-gpt-oss comparison C-11 needs |
| **C-20** | the first shape of BUG-1123's gate check EXCLUDED off-instrument rows, which made both role gates read `n=0, pass=False` for every model — a FALSE RED that would have revoked a measured reviewer pass | **CLOSED in the same sitting** — the gates now POOL and REPORT (`rows_off_instrument`), because those two suites are declared not regradable (D-3265): their stored verdict is their only record |

C-19 sharpens the ordering below. The brain comparison (C-11) is not merely "unpaired" — one side of it currently has no readable
row at all on the two suites that decide it.


---

## 2026-10-31 — MARKET-RESEARCH SYNTHESIS: worktrunk / deepseek-stack / pandacode / Cline / Bend + the FP & theorem-proving sweep (owner-asked) — ADOPT / REFERENCE / INTEGRATE / REVERSE-ENGINEER / REJECT under Maxwell constraints

**Scope.** The owner asked: (1) whether five agent-scaffold tools and the automation / functional-programming / theorem-proving / proof topic sweeps are worth adopting, referencing, integrating or reverse-engineering for Maxwell OS; (2) how functional programming can be adapted to AI coding to minimize bugs/failures/mistakes; (3) how a senior veteran agentic engineer would build the market-research pipeline itself (researcher → analyzer → evaluator roles + abilities). Everything below is grounded in the READMEs fetched this session (GitHub API raw, 2026-10-31) — never recalled from training data (D-3109 / D-3034).

### The Maxwell filter (every candidate is tested against it)
- **C1** $0 marginal cost, all generation local (MLX/oMLX). **C3** sovereign — no cloud compute/data. **C2/C4** no lock-in, open formats, multiple model families.
- **External git dir** — the repo's git dir is EXTERNAL (`/Users/barn/maxwell_os_gitdirs/maxwell_os_2_0.git`, a bare repo; the working tree's `.git` is a 58-byte pointer file). Any tool that assumes a standard per-repo checkout must be checked against this.
- **D-2642** no second home for a convention. **C25** agent-agnostic. **C28** bloat is opt-in. **R5** Generator ≠ Verifier. **D-3273** a verdict may not claim more than its instrument measures. **D-3038** what we reject we register.

### 1. The five candidates, one paragraph each

**worktrunk — REFERENCE (pattern), not ADOPT.** The real value is the *discipline*: one agent = one worktree, a deterministic merge, and hooks as the commit boundary — the same "boundary as a rail" idea Maxwell already applies via commit gates (BUG-796's commit-boundary rail is the same shape). But worktrunk assumes a normal per-repo checkout with worktrees under it; Maxwell's git dir is an external bare repo and its parallel work (delegates, research_run workstreams) runs in a *shared quarantine* layout, not isolated worktrees. Adopting it would mint a second home for "where does a worktree live" (D-2642) and couple the spawn step to named agents (`-x claude`) in violation of C25. The borrowable idea is already expressible in Maxwell's own terms; nothing about it needs worktrunk's Rust binary.

**deepseek-stack — INTEGRATE (the technique), not the files.** This is the single most Maxwell-relevant candidate: its skill taxonomy (plan-loop, verify-loop capped at 5 rounds, review-loop capped at 4, a 2–3 model jury, best-of-n, tdd, blast-radius-before-edit, PROGRESS.md context-reset) is a *declarative encoding* of exactly the discipline Maxwell already enforces as rules (R5 Generator≠Verifier, the verifier gates, D-3273's "instrument measures" clause). The verdict is INTEGRATE rather than ADOPT because copying its SKILL.md files verbatim would create a second convention for "how an agent loops" (D-2642); the correct move is to re-encode the *bounded-loop + jury + blast-radius* invariants as Maxwell-native skills/config entries. MIT license is clean. 27 stars means unproven, but the content is judged on merit, not popularity.

**pandacode — REFERENCE (team topology only).** The architect + ≤3 workers + a Pending→In-progress→Review→Completed board is the direct ancestor of the researcher/analyzer/evaluator design below, and it maps onto Maxwell's MASTER-TASK-REGISTER + owner-gate. Everything else is out of scope or hostile to the mission: cloud agents (Daytona/Cloudflare/AWS/E2B/Modal) and messaging bots (Telegram/Slack/Discord/WhatsApp) are C3 sovereignty violations, and the Tauri GUI is C28 bloat against a headless-first stack. License flag: the "PandaCode License" (API reports NOASSERTION) is MIT + a fork-attribution clause — permissible but a named read-the-license item before any derivative is cut.

**Cline Desktop / ClinePass — REFERENCE (surface only).** cline/cline's "agent as an SDK / MCP surface" is the reference architecture for C25 (Maxwell should *expose* its pipeline via MCP, not couple to any one agent). Desktop (GUI) and ClinePass (cloud-credential surface) are both irrelevant: Maxwell is headless-first (D-3037 measured 712 MB CLI vs 4.7 GB desktop renderer) and local-only (a pass manager for API keys is a solution to a problem Maxwell deliberately avoids). Apache-2.0 is clean.

**Bend — REFERENCE the framing, REJECT the language.** Bend's one-line positioning ("LAWS.bend is AGENTS.md backed by proof") is the *exact* idea Maxwell already implements natively: a declarative invariant file (rail_registry.yaml) + a mechanical check (verifier receipts) + the D-3273 rule that a verdict may not claim more than its instrument measures. The borrowable insight is therefore *framing*, not code. Bend the language is rejected for the reasons its own README concedes — no type inference, no U64/I64/F64 (Metal has no f64), strings as linked lists, no TLS/HTTP/JSON/regex, a single-C-file compiler that is 99% AI-written, and "the backends can still differ" from the proven semantics. The critical category error to avoid: Bend's proofs prove things about *Bend's* semantics; they prove nothing about Maxwell's Python rails, so any claim that "Bend verifies Maxwell" would itself violate D-3273 (a verdict claiming more than its instrument measures). The YouTube critique (foo.community, 2026-10-27) is recorded as the counterweight: the showcase laws (escape-quit, last-press) prove technical capability, not business logic; a 485-line proof for a trivial flag game; and AWS Cedar is named as the production reference for formal verification.

### 2. Functional programming → AI coding: what transfers (and what Maxwell already has)

The FP principles that minimize bugs/failures/mistakes in AI coding, each mapped to what Maxwell already does vs what is genuinely new:

| FP principle | What it buys | Maxwell already has | Genuinely new borrowable? |
|---|---|---|---|
| **Pure functions / referential transparency** | same input → same output → reproducible receipts | temp=0.0 generation, idempotent pipeline stages | — |
| **Immutability** | no in-place mutation → append-only history | append-only registers, versioned writes, crash-safe writes (tempfile→fsync→os.replace, C6) | — |
| **Exhaustive matching (ADTs)** | no unhandled state → refuse rather than infer | fail-closed gates, D-3273 "refuse rather than infer" | — |
| **Totality / total functions** | no partial function → no uncaught exception | C16 (except must log AND raise) | — |
| **Effects as values / explicit effects** | side effects are declared, not discovered | D-3036 (an act that leaves no trace did not happen) + T-168 delegate journal | ✅ **THE ONE NEW BORROWABLE** — a per-stage read-set/write-set/effects manifest |
| **Proof-carrying code / dependent types** | the artifact carries its own check | R5 Generator≠Verifier + verifier receipts | — |
| **Associativity / monoids** | parallelizable, order-independent merge | parallel merge stages (pipeline/parallel.py) | — |

**The S-tier finding: Maxwell's governance layer already IS a functional-style system.** Append-only registers, deterministic stages, verifier receipts — these are the FP patterns, already in production. The FP research *confirms* the architecture rather than demanding new adoption. The single genuinely new borrowable is **effects-as-values**: make every pipeline stage declare its read-set / write-set / effects in a manifest, so that a stage's side effects are *checkable* (and therefore verifiable by a deterministic rail) instead of discovered after the fact. This is the natural extension of D-3036 ("an act that leaves no trace did not happen") and T-168's journal, and it is the one thing worth a future task (below).

### 3. The market-research pipeline: researcher → analyzer → evaluator (S-tier recommendation)

The three roles, their assigned abilities, their mapped seat, and the S-tier recommendation on how a senior veteran agentic engineer would run this at top-industry standard.

| Role | Decides | Abilities (assigned) | Maxwell seat (model) |
|---|---|---|---|
| **Researcher** | what is Maxwell-relevant | source enumeration; candidate discovery (GitHub topic mining, feed.opml mining); metadata capture (stars/license/pushed-date); dedup; relevance triage against the C1–C28 filter | **shell/curl for discovery (no LLM — per DELEGATION ROUTING: open-ended research is never delegated)**; Phi-4-mini-instruct-8bit for *summarization WITH a fetched source* only |
| **Analyzer** | what to dive deeper into | license analysis; architecture review; constraint mapping (which iron rules a candidate touches); conflict detection; cost/benefit + coverage scoring | **gpt-oss-20b-MXFP4-Q8** (the classifier; the measured R5 reviewer, acc 0.9167) |
| **Evaluator** | rank adopt/reference/integrate/reverse-engineer/reject | final verdict with reason; future-tax analysis; hidden-conflict detection; register-write; D-3273 compliance check (verdict claims no more than its reading) | **S-tier reasoning (this agent) + a DETERMINISTIC register-rail + the OWNER gate** — never an LLM auto-applies a verdict (D-2898 no-LLM-promotion) |

**The S-tier recommendation (how a senior veteran agentic engineer would run it, adapting `temp/research_methodology_20261015.md`):**

1. **Separate EXPLORATION from EXPLOITATION.** The researcher explores (broad, Thompson sampling over *sources* — the multi-armed-bandit-over-sources pattern of Chapelle-Li / Auer, with a Beta arm per source); the evaluator exploits (narrow, deep). Letting one model do both degenerates the explore/exploit tradeoff. This is the single highest-leverage structural rule.
2. **The LLM is a RERANKER, never a GENERATOR of facts.** Candidates come from source mining (GitHub API / feed), never from model memory. The evaluator re-ranks a *given* list (RankGPT's permutation constraint / learning-to-rank, Liu 2009). This is D-3038 (rejections are registered so nothing is re-proposed from memory) + D-3034 (a declaration must resolve).
3. **Every verdict cites its reading (D-3109).** A star count is a fetch; a license is the API's license object; a "pushed date" is an API field. UNMEASURED is labelled as such (D-3036). No "likely"/"generally".
4. **Coverage before ranking.** MMR (Carbonell-Goldstein, λ) + submodular 1−1/e coverage (Lin-Bilmes / Nemhauser) keep the candidate SET diverse — the difference between "ten worktree tools" and "a worktree tool + a proof tool + a team-topology tool".
5. **Rejections are first-class data (D-3038).** A REJECT table with reasons is a named negative; a rejected candidate cannot be re-proposed from memory.
6. **Three roles ≠ three new model residents.** Role separation is the invariant; resident count is a budget question (delegate_model_budget ~24 GB, C28 bloat-opt-in). On Maxwell the researcher is mostly *non-LLM* (shell/curl + a probe for the summarization sub-step), the analyzer is the already-served classifier, and the evaluator is S-tier reasoning + a deterministic rail + the owner gate. Zero new residents, zero new bytes.
7. **Make it durable.** Map the three roles onto `pipeline/research_run.py` workstreams (classes from `config/agent_context.yaml#workstreams.mode_class`) as a DAG: researcher (fan-out) → analyzer (filters the candidate set) → evaluator (ranks + writes the register). The evaluator's `00_brief.md` receives the researcher+analyzer `10_report.md` files as input, so it ranks a *received* list. Workstreams are detached (survive session cancellation), journaled (T-168 delegate_journal), and collected at the TERMINAL marker, not process-exit.

### 4. Hidden conflicts in the proposed path (future tax / cascading inconvenience)

| id | conflict | status |
|---|---|---|
| **C-21** | worktrunk assumes per-repo worktrees; Maxwell's git dir is an external bare repo — adopting it mints a second home for "where a worktree lives" (D-2642) | **AVOIDED** — REFERENCE only, not ADOPT |
| **C-22** | pandacode's cloud-agent routes (Daytona/Cloudflare/AWS/E2B/Modal) + messaging bots violate C3 sovereignty; the fork-attribution license is a derivative flag | **AVOIDED** — REFERENCE topology only |
| **C-23** | Bend's proofs cover Bend semantics, not Python rails — any "Bend verifies Maxwell" claim self-violates D-3273 (verdict > instrument) | **AVOIDED** — REJECT the language, REFERENCE the framing |
| **C-24** | deepseek-stack's SKILL.md files copied verbatim = a second convention for "how an agent loops" (D-2642) | **AVOIDED** — INTEGRATE re-encodes the technique natively |
| **C-25** | "three research roles" naively = three new model residents → blows the 24 GB delegate budget + C28 | **AVOIDED** — roles are SEATS on existing models; zero new residents |
| **C-26** | any new bug/task minted from this research must name its artifacts (D-3212), or it re-triggers routing debt 70→71 | **ACTIVE GUARD** — see the next-steps list |

### 5. What this session did NOT adopt, and why (D-3038 — so none can be re-proposed from memory)

- **worktrunk** — not adopted: external-git-dir conflict + named-agent coupling (C25) + second-home-for-worktree (D-2642). Pattern only.
- **pandacode** — not adopted: cloud/bots violate C3; Tauri GUI is C28 bloat; attribution license is a derivative flag. Topology only.
- **Cline Desktop / ClinePass** — not adopted: GUI bloat + irrelevant cloud-credential surface. Surface pattern only.
- **Bend (the language)** — not adopted: proofs don't transfer to Python rails; immature single-C-file AI-written compiler; backends may differ from proven semantics. Framing only.
- **n8n / dify / orca** (automation topic) — not adopted: cloud workflow engines, C3 conflict. **playwright / puppeteer / Scrapling** — not adopted: browser automation, not Maxwell's domain. **awesome-claude-skills** — the one automation-topic repo worth a follow-up: a SKILL.md catalog that overlaps deepseek-stack's pattern (see next steps).
- **mostly-adequate-guide / Functional-Light-JS / fp-ts / milewski-ctfp** — FP learning resources; REFERENCE only, already absorbed by §2.
- **LeanCopilot** — the LLM-writes / Lean-verifier-checks pattern Maxwell already runs as R5; no adoption, the analogy is recorded.
- **seL4/l4v** — the gold standard for "what real proof looks like"; recorded as the ceiling, not a target (proving Maxwell's Python rails to seL4 level is not the mission).

### 6. Next critical steps in consequential order (highest leverage first)

1. **The Route A/B owner word for the brain swap** (governance/HANDOFF_20261030_MODEL_SCREENING.md §5) remains the single blocking *manual* step — see the "owner rulings" report in the session output. Research above does NOT depend on it.
2. **BUG-796 commit-boundary rail** (refuse a staged config/decisions.yaml whose live digest is not a journalled post-image) — highest-leverage *code* step; it is the same "boundary as a rail" idea worktrunk/Bend independently confirm.
3. **The effects-as-values stage manifest** (§2's one new borrowable) — mint as a T-task, not a rule yet: a per-stage read-set/write-set/effects declaration + a deterministic check rail. This is the D-3036/T-168 extension.
4. **Encode deepseek-stack's bounded-loop discipline natively** — a SKILL.md/config entry capping verify-loop (5) / review-loop (4) / jury (2-3) / blast-radius-before-edit, so it is a Maxwell-native invariant rather than an imported convention (C-24).
5. **awesome-claude-skills follow-up** — mine the SKILL.md catalog for anything Maxwell's own skill set lacks; INTEGRATE the deltas natively.


---

## 2026-10-31 — LOCAL-BRAIN LAYER SWEEP (R-22..R-29)

> Mined for the owner's question "what does a fully local brain at frontier quality require". Each row is
> classified ADOPT / ADAPT / REFERENCE / WATCH / SKIP **with its reason** so a rejected idea cannot be re-proposed
> from memory (D-3038). The full analysis, with measured-vs-claimed labels, is
> `governance/LOCAL_BRAIN_CAPABILITY_LADDER_20261031.md` and the decision is D-3277.

| # | candidate | what it would buy | class | reason (recorded) |
|---|---|---|---|---|
| **R-22** | Cross-runtime serving A/B: llama.cpp/Ollama (installed, v0.40.11) vs oMLX on ONE artifact | the serving layer is the only place a speed win costs nothing in quality | **BENCHMARK REQUIRED** | MEASURED 2026-10-31 from this box's own receipts: the dense 27B 4-bit moves **247 GB/s effective (76% of the measured 323.4 GB/s)** while the 3B-active MoE moves **101-122 GB/s (31-38%)**. Either the MoE's expert scatter is the floor (then no runtime helps) or oMLX's MoE path is leaving ~2x on the table. One afternoon, same artifact, decode AND prefill AND TTFT at 8k/26k. |
| **R-23** | Tool-call **validate + repair** loop (schema check → one repair turn → named failure), explicitly NOT grammar-constrained decoding | a malformed tool call is a HARD failure; 4/8 served models pass the battery and 1/8 is incapable | **ADAPT** | D-2753 already measured constrained decoding FAILING on this stack (xgrammar breaks gpt-oss Harmony; json_object is not a grammar). The literature's own finding is that a grammar was worth 41/85 → 0/50 failures on another stack, so the *effect* is real and the *mechanism* is unavailable here. A deterministic validator + bounded repair is the reachable substitute and maps onto the existing retry_guard. |
| **R-24** | Speculative decoding beyond MTP (EAGLE-3, n-gram/prompt-lookup, draft-model pairing) | decode is NOT the binding constraint for a brain, so this is a throughput nicety | **WATCH** | MEASURED: MTP on this box is **neutral ~1.00x** (D-293, n=8; re-derived from the MTP cycle arithmetic 2026-10-31: 3.12 tokens/cycle accepted and ~3 steps/cycle paid, 54.3 tok/s computed vs 54.73 measured). A prompt-lookup/n-gram drafter is the only variant worth a probe, and only after R-22 says the runtime itself is not the limit. |
| **R-25** | **Rubric verification** (Agentic Rubrics class: a codebase/task-specific checklist scored WITHOUT executing) as the R5 alternative where no test exists | verification is worth more than samples; best-of-k plateaus ~16 and can break a correct answer | **ADAPT** | CLAIMED: rubrics beat test-based and execution-free baselines under best-of-16, and "stronger rubric generators helped". This OS already has the right seat for it (a cross-lineage reviewer with a MEASURED operating point, false-approve 0.0000) - what is missing is a rubric per task class, which is T-313's output. Not adoptable as a library (C2/C3); the *technique* is. |
| **R-26** | Episodic memory with a write policy (MemoryBench / LongMemEval / MemoryAgentBench class) | turns 988 logged bugs into retrievable precedent instead of a file nobody reads | **WATCH → ADAPT after T-313** | The registers are declarative memory; there is NO episodic layer and no retrieval over it. But a memory layer built before a fixture exists cannot be evaluated, and the literature measures memory on feedback-driven tasks this OS does not yet have. Sequence: T-313/T-315 → failure-to-fixture loop → memory. |
| **R-27** | **Prefix-stability engineering** (append-only context, cache-aligned prefixes, compaction at a declared boundary) | the ONLY route to interactive latency on this box | **ADOPT (extend what is measured)** | MEASURED 25.01x cache gain (cold 6.90 s → warm 0.16-0.39 s, `cached 2613/2616`, R-12), and the binding constraint is PREFIX STABILITY, not throughput. With a 26k cold turn billing 63-95 s and a warm turn billing 0.3 s, context discipline is worth ~200x on the interactive leg - more than any model swap on this hardware. |
| **R-28** | Fine-tuning against a DIAGNOSED failure (LoRA on MLX) | the only way weights improve on this box | **BLOCKED (not refused)** | The literature's rule is "fine-tune against a diagnosed failure, never by default", and this OS has no diagnosis instrument yet - T-313 produces it. Cold-start data would come from the bug register. Blocked, with the reason, rather than rejected. |
| **R-29** | "Small language models are the future of agentic AI" (position paper line of work) | independent confirmation of the split-of-roles architecture this OS already runs | **REFERENCE** | It argues for many small specialised models over one large one on cost/latency/controllability grounds - which is `config/model_assignments.yaml` and D-3198's worker matrix in different words. Cited as support, never as evidence for a local number (D-3109). |

**Explicit non-claims for this sweep.** No row here asserts that a local model reaches frontier per-step quality,
and none treats a vendor/aggregator benchmark as evidence. SWE-bench Verified was retired in Feb 2026 (59.4% of 138
hard items flawed, CLAIMED) and its successor audited to a 59-63 band across very different models once leakage was
closed (CLAIMED) - which is exactly why this OS grades on its own receipts.

## 2026-10-31 — R-30 · THE SERVING LAYER, PRICED (continuation of the local-brain sweep)

| # | candidate | what it would buy | class | reason (recorded) |
|---|---|---|---|---|
| **R-30** | **`waybarrios/vllm-mlx`** as the concrete arm of R-22 — continuous batching, paged KV, trie prefix cache, SSD-tiered KV, `--enable-mtp`, documented **MoE top-k** sweeps | the serving layer is the only speed lever that is quality-free; the MoE top-k knob is the direct test of the hypothesis this sweep already derived from THIS box's receipts (the 3B-active MoE reaches **31-38%** of the measured 323.4 GB/s while the dense 27B reaches **76%** — either expert scatter is the floor, or the runtime is leaving ~2x) | **BENCHMARK REQUIRED (ADAPT candidate)** | Its own README claims **127.7 tok/s** on a `Qwen3-30B-A3B-4bit` at ~18 GB; OUR nearest comparable reads **45.25 tok/s** median (n=6) on the same artifact class. Priced: ~1.69x of that gap is explained by unified-memory bandwidth (reference host implied ~546 GB/s vs this box's 323.4 GB/s MEASURED), leaving **~1.7x attributable to the serving layer** — CLAIMED, uncontrolled on four axes (machine, prompt, tokenizer, artifact). One afternoon, same fixture `echo-v1`, 8k and 26k, decode+prefill+TTFT; if it does not measure out, the sweep records a NEGATIVE (D-3038) and R-22 closes. Caveat recorded in advance: the engine endpoint has ONE home (`config/engine.yaml`) and every receipt pools on its `engine` field, so a swap is a config-level change behind the protocol (C21), never a second ad-hoc server. |

## 2026-10-31 — R-22 / R-30 MEASURED AND CLOSED (NEGATIVE), and R-31 opened in their place

The candidate register exists so a rejected project cannot be re-proposed from memory (D-3038). This is the
first row in it decided by a DEVICE-MATCHED RECEIPT rather than by pricing a README.

| # | candidate | what it would buy | class | reason (recorded) |
|---|---|---|---|---|
| **R-22/R-30** | `waybarrios/vllm-mlx` → its successor **`raullenchai/Rapid-MLX`** (installed: `rapid-mlx 1.0.0`) as "the serving layer, ~1.7x" | a quality-free speed multiplier | **REJECT (measured)** | MEASURED 2026-10-31 on this box, same bytes, same fixture, n=3: every delta within ±3.4% against a within-arm spread of up to 3.6%. The premise was also stale: the PRIMARY is already a continuous-batching MLX server (`jundot/omlx`, `mlx-lm`'s `BatchGenerator`), so the comparison was kernels-vs-kernels, and they tie. Receipts: `governance/engine_ab_receipts.jsonl`; verdict: D-3279. |
| **R-31** | **a narrower KV cache** (`--kv-cache-dtype int8/int4`) as "the 39.2% the long context costs" | a quality-free decode recovery at long context | **REJECT (measured)** | Launched, attested and measured at 8k and 26k, n>=3 per cell: decode -33.7% (int8) and -20.8% (int4) against the control at 26k, and the loss GROWS with context (control -40.5% vs int8 -50.5% from 8k to 26k). It buys BYTES (2x/4x), not time. Re-take with `python3 scripts/engine_ab.py --arms rapid_mlx --kv bf16 int8 int4`. |
| — | four other MLX servers surfaced while mining the topic: `ddalcu/mlx-serve` (no-batching claims, weaker arm), `SharpAI/SwiftLM` (Swift, SSD streaming), `penta2himajin/qwisp` (Qwen3.6-35B-A3B specialist, 17 stars, unvetted), `truespar/paddock` (Rust) | — | **WATCH** | Recorded so the topic is mined to its relevant set rather than to its first screen (D-3161). None is ADOPTed: R-22's result removes the entire "swap the serving engine for speed" class as a live hypothesis on THIS hardware, and re-testing a fourth member of a class that just measured at parity is a bet against a receipt. |
## R-31 MEASURED (CLOSED) and R-32 OPENED — the KV width was the wrong lever, the prefix is the right one (2026-10-31)

| id | candidate | what it promises | class | reason |
|---|---|---|---|---|
| **R-31** | **a narrower KV cache** (`--kv-cache-dtype int8/int4`) as "the 39.2% the long context costs" | a quality-free decode recovery at long context | **REJECT (measured)** | Launched, attested and measured at 8k and 26k, n>=3 per cell: **a narrower kv is a loss on both axes** against the control's 2.6% spread; deltas int4 -7.2%, int8 -20.3% decode at 8k. The cache width buys BYTES (2x/4x), not time. Re-take with `python3 scripts/engine_ab.py --arms rapid_mlx --kv bf16 int4 int8`. |
| **R-32** | **prefix reuse at long context** (TurboQuant `v4`/`k8v4` on the RETAINED cache, `--enable-prefix-cache`) | the turn latency a GROWING session actually pays | **BENCHMARK REQUIRED (ADAPT candidate)** | NOT swept in R-31 because it cannot be: the installed source shows live-cache quantization is SKIPPED when `kv_cache_turboquant` is set, and TurboQuant compresses the prefix cache (`memory_cache.store/load`), so under `--disable-prefix-cache` an arm would be a FALSE NEGATIVE. ~4.6x KV compression on dense models per the vendored `turboquant_fused.metal` path. The experiment is a MULTI-TURN one (turn N at context N), not a cold-prompt one — it feeds T-314. |
| | the primary's own `turboquant_kv_*` per model | the same compression inside oMLX | **WATCH (owner-gated)** | `~/.omlx/model_settings.json` carries `turboquant_kv_enabled: false` for every model; enabling it is an ENGINE-HOME write outside this repo plus a model reload, i.e. an owners' act. Recorded so it cannot be re-proposed as free. |

## 2026-10-31 — THE ENGINE CENSUS (D-3282): ONE CLASS CLOSED, ONE HOME CONSOLIDATED, TWO AXES STILL OPEN

The owner asked whether, after T-318, other inference engines are worth examining — and to exhaust the set. The
census is `governance/INFERENCE_ENGINE_CENSUS_20261031.md` (24 runtimes, each in exactly one class, each with its
reason). Three device-matched receipts close the whole "swap the engine for speed" class on THIS hardware: two MLX
servers within ±3.4 % against a 3.6 % spread (D-3279); GGUF tying on the MoE and losing 1.75× on the dense 27B;
and a narrower KV cache losing on both axes and worsening with context (D-3281). What remains is one row:

| id | candidate | what it would buy | class | reason (recorded) |
|---|---|---|---|---|
| **R-33** | **retire Ollama** and serve `bge-m3` from homebrew `llama.cpp 9430` with `--pooling cls` | one fewer runtime + supervisor, ~5.9 GB of model store (`bge-m3` 1.2 GB + an unused `qwen3-embedding` 4.7 GB), one upgrade surface off the sovereign path — **explicitly NOT speed** | **ADAPT (measured legal, gated)** | MEASURED 2026-10-31 on the SAME weights Ollama loads (`sha256:daec91ff…`, 1,157,671,200 B, magic `GGUF`): llama.cpp reproduces the store's 512-d head EXACTLY at `--pooling cls` (cosine **1.000000**, top-1 **8/8**) and NOT at its own default `mean` pooling (cosine **0.7275**, top-1 **2/8**). So the swap is semantically free WITH the flag and silently destructive WITHOUT it. Gated on: a declared `--embeddings` lane in `config/engine.yaml` with the pooling value READ from config, the GGUF moved to a declared model dir with its sha256 receipted, boot survival (BUG-802's shape must not be re-created), and a live re-verify of stored `vec_fbs` at cosine ≥ 0.9999. Receipts: `governance/embedding_identity_receipt_T320.json`, `governance/embedding_identity_pooling_T320.json`; the defect the flag exposes is **BUG-1152**. |

| axis | still open? | instrument |
|---|---|---|
| **A. prefix reuse across a growing turn** | **OPEN** — the only live engine hypothesis; a cold-prompt harness would produce a FALSE NEGATIVE here | R-32 → T-314 multi-turn fixture (turn N at context N) |
| **B. MoE expert scatter** (3B-active reaches 31-38 % of the measured 323.4 GB/s, dense reaches 76 %) | **OPEN** — either sparse gather is the floor or ~2× is unclaimed | the same fixture at concurrency 1 vs >1, plus a `top-k` sweep |
| **C. the embeddings home** | **CLOSED TODAY** by the two receipts above | the identity probe in `temp/probe_llamacpp_embed_pooling.py` |

**Recorded negatives added by this census (so none is re-proposed from memory, D-3038):** no further MLX server is
worth a slot (the class measured at parity); no GGUF stack for *generation* (measured loss on dense); no
draft/speculative engine (`mtplx` reports `hardware acceleration confirmed: false` on this M1 Max; splash is M3+;
mlx-dspark is a net loss); no packaging layer (exo / ramalama / llamafile would each run one of the runtimes above);
`not examined and named as such`: MLC-LLM, TensorRT-LLM (NVIDIA-only), Apple Foundation Models (system model only,
no arbitrary weights — C2/C4).

## 2026-11-02 — DECISION-SPEED SWEEP: why an A/B adjudication costs HOURS, whether a free-tier cloud judge can cut it, and the five sources worth adapting (owner-asked)

The owner asked three things in one breath: (a) examine a supplied reading list for anything worth adapting or
referencing, (b) explain why verifying an A/B decision took hours and whether that verification could be delegated
— to free-tier cloud APIs, or automated so the most reliable option is always picked, (c) do the market research on
cutting that cost without losing accuracy. Every source below was FETCHED, not recalled. One of them was not what
its URL implied, and that correction is the most useful line in the table.

### 1. The reading list, verified source by source

| # | source (fetched 2026-11-02) | what it actually is | class | reason (recorded) |
|---|---|---|---|---|
| 1 | `deepseek-ai/dsh-superagent-prototype` + `docs/001-domain.md`, `002-authorization.md`, `003-execution.md`, `004-prompts.md` | a DeepSeek **research prototype** for a proactive coding agent on one GitHub repo: Source → Trigger → Thread → **Eval** → Ticket/**Mandate** → Executor → Channel, with a versioned **Policy**, an authorization gate that messages cannot alter, one worker session + one directory per ticket, and a two-level filter (plain code fast path, then the model). Its own README: "research code, not production-ready… not identical to our internal version." | **REFERENCE** | The domain model is the closest published analogue of Maxwell's own ontology (Policy≈DECISION-LOG, Mandate≈an in-force decision, Eval≈a rail, Ticket≈a task row, Channel≈a receipt). It confirms the shape; it does not improve it. Three ideas are named in R-37; none is urgent. |
| 2 | `arxiv.org/abs/2601.13295` | **NOT the super-agent paper.** It is **CooperBench** (Khatua, Zhu … Yang, v2 26 Jan 2026): 600+ collaborative coding tasks, two agents per task, real repos, expert tests. Finding: **"the curse of coordination" — agents score ~30 % LOWER working together than working the same two tasks individually**, because channels jam, agents deviate from commitments, and they hold wrong models of each other's plans. | **ADAPT (as a quoted constraint)** | This is the measured basis for the delegate rule this repo already runs on ("delegates cannot coordinate; same-file work = conflicts"). It converts a house style into a cited result: **delegation pays only across INDEPENDENT work, and coupling is what the benchmark prices at −30 %.** |
| 3 | `aicodeking/PandaOrchestrator` (video 1, `Xa0Zhl8ljPY`) | a 31 MB int8 ONNX **task profiler** (Ettin-32M, distilled from a 150 M teacher) that emits category / difficulty 1-10 / skills / flags, a learned calibrated P(success) head, and a **deterministic policy in code** that scores ~65 model cards on success, expected cost (failures included) and latency; returns a choice + an **escalation ladder**; 10-25 ms on CPU, nothing leaves the machine. The author's stated principle: *"I kept the judgment in the model and the policy in code on purpose because you can test code. The models are just data."* | **REFERENCE (architecture already matched)** | Maxwell already IS this shape — `config/capability_registry.yaml` + `config/delegation_economy.yaml` are model cards and policy-as-data, and `config/escalation_policy.yaml` is the escalation ladder. Adopting the *code* would duplicate a layer we own; the *principle* is confirmed. Do not build. |
| 4 | `aicodeking/pandacode` (video 1) | an open-source multi-CLI agent workspace (Claude Code / Codex / Kimi / OpenCode side by side) with an "architect + parallel workers" team model and Cheap/Balanced/Best team presets. | **REJECT (out of scope)** | A UI/workspace over third-party CLIs. Every lane it manages is a vendor CLI: it would put the generation path behind closed APIs (C2/C4) and add a second orchestration layer over the one this repo already governs. |
| 5 | `nokia-applied-research/AnyJev` (topic `decision-model`) | "turn any LLM into a Jev-style decision model, no training": `decide(state, question, options=[...])` → `{answer, probs, route}`, types `choice` / `yes_no` / `score`. Two properties matter: **option-order invariance** (their own demo: a raw logit readout *flips its answer* when the option order is reversed) and **`adaptive=True` with `tau` + a CAPPED `max_cot_share`** — only low-confidence decisions escalate to reasoning, at most X % of a window, with every escalation reported. | **ADAPT (R-34, one experiment)** | The cap + escalation-report shape is exactly a Maxwell ceiling; but the adoptable part is the *control*, not the model: **the R5 gate has NO position/order control at all (measured: zero matches for permut/order/swap/position/bias in `config/r5_review_gate.yaml`)**. See R-34. |
| 6 | `offloop.org/learn/deepseek-super-agent-design`, `agentspulse.github.io/.../deepseek-super-agent-architecture` | secondary write-ups of source #1 (agentspulse is the better one: module table, two-level filter, watchdog, the explicit note that the essay is "an architecture exploration, not existing product features"). | **REFERENCE ONLY (never a source)** | Cite the repo + the essay, never the summary. A summariser of a design essay cannot be the receipt for a design claim. |
| 7 | video 2, `YVB2L0LYZ-0` ("DeepSeek's God of All Harnesses") | an adversarial read of the *same* material: traces the "more than doubles efficiency" headline to **one internal user anecdote**, and notes the single-agent-vs-super-agent comparison **had helpers available the whole time**, and that the repo README is more careful than the headlines. | **ADAPT (as method)** | This is the reference-class rule in the wild: a vendor throughput claim is a hypothesis until a device-matched receipt exists. It is a model of how to read source #1, and it is why #1 is REFERENCE and not ADOPT. |
| 8 | topics `decision-model` (504 repos), `system-one`, `calibration`; siblings `Laya`, `laya-mlx` (7-14 ms, M-series), `laya-coreml` (~5 ms, Neural Engine), `jev`/`von`, `ollaya` (`/v1/systemone`) | an entire family of **typed, non-autoregressive decision heads** that return a label distribution in ONE forward pass, locally, at single-digit milliseconds — no generation, no parsing, no cloud. | **WATCH (R-35), 3 feeds added to feed.opml** | Native MLX/CoreML ports mean this family runs on THIS box (C1/C3). It is viable **only** where the judgement is classification rather than reading. R-35 names exactly where, and the bar to clear before any adoption. |

**The correction worth carrying:** the arXiv link was assumed (in the asking) to be the super-agent design paper. It is a
multi-agent *coordination* benchmark. The substituted paper is more useful to this repo than the assumed one would
have been, because it measures the exact failure mode our delegate rule exists to avoid.

### 2. Why the A/B took hours — measured, not guessed

The decision was never the slow part. On this sitting the split's options were enumerable in minutes; the hours went
to five things, none of which is "thinking harder":

1. **The writer was FROZEN.** T-221 was already decided, but the register could not be written AT ALL until the split
   landed — every decision act in the sitting was blocked behind one file that exceeded the reviewer's 100,000-char
   cap. A blocked dependency costs whatever the downstream queue is, not whatever the decision is.
2. **Each claim was proved by a NEGATIVE control** (see the rail FAIL before the fix, then see it PASS). That is
   correct and it is the expensive half: a claim with no observed failure is a claim about nothing.
3. **The whole-set ladder is 614.7 s per pass**, and a register move invalidates several passes at once.
4. **Every census move forces face re-derivation** (`gov_sync --apply` → `check_governance_faces` → `recompute --check`).
5. **Concurrency, not compute**: two ladder runs collided and were killed; the 300 s foreground timeout forced
   background redirects and polling.

So the cost is **evidence acquisition + ledger re-derivation**, and the decision is a rounding error inside it. This
is the single most important line for the owner's question: *a faster JUDGE would not have made this sitting faster.*

### 3. Verdict on delegating the verification to a free-tier cloud API

**REJECT — three independent reasons, each sufficient on its own.**

| # | reason | the measurement behind it |
|---|---|---|
| i | **Epistemic — it cannot see the subject.** A free-tier model handed a prompt cannot verify a claim about local bytes; it returns confident prose. That is the definition of the slop this architecture exists to make impossible. A judgement is only admissible in this repo when it has a receipt a stranger can re-run. | every closure this sitting was a rail exit code, a byte count, or a sha256 — none of them is reachable from a prompt |
| ii | **Structural — the free lane is already a declared hazard, not a spare capacity.** `check_free_tier_delegate.py` refuses the lane on policy, yet 13 free calls went out on 2026-11-01: a policy ≠ interlock gap that is still OPEN. Routing *governance adjudication* through it would widen the exact hole the interlock exists to close, and C3 (sovereignty) is an iron rule, not a preference. | the free-tier lane's own census/ledgers (`governance/free_tier_census.jsonl`, `governance/cloud_route_health.jsonl`) record ids that answered, never quality (D-3273 says so explicitly) |
| iii | **Economic — there is no price to win.** The local reviewer is €0 marginal at temp 0.0 and already guards every commit. The comparison is "free but unverifiable and unstable" against "free and verifiable": quota is not the binding constraint, and exhausting it buys nothing. | R5 ran 11 deep reviews this sitting on local hardware |

### 4. What would actually cut it — five levers, ordered by measured impact

| # | lever | what it replaces | why it is not over-engineering |
|---|---|---|---|
| **L1** | **Batch the adjudication, not the evidence.** One evidence pass, one face re-derivation, one commit for a SET of decisions taken in the same sitting. This is DeepSeek's own two-level/batched-Eval shape (source #1: judge each thread's new messages as a *batch*, plain code first) applied to a sitting. | 5 ladder passes → 2 | it is a sequencing rule, not a subsystem |
| **L2** | **Pre-register the criteria before the evidence arrives.** Enumerate the options, name the **falsifier per option**, name the **decision rule** ("this observation picks this option"), name the **cost-of-proof budget** — before the first rail runs. Then the last control is a table lookup, not a debate. Source #1 states the same rule structurally: a Policy change **discards a running Eval** (criteria are fixed at admission); dsh's gate cannot be re-written by the message being judged. | the deliberation after the evidence | it is one block in the file that already owns decision routes — `config/decisions_policy.yaml`, beside `amendment:` |
| **L3** | **Answer a claim from a receipt, not a re-run.** A measured fact is keyed by (claim, subject sha256, instrument, timestamp) and INVALIDATED by a change to the subject's bytes. **FIRST ASK WHETHER `governance/evidence_accumulator_receipt.jsonl` ALREADY ANSWERS THIS** before minting a second home — a new ledger for a fact that has one is a second home (D-3034). | re-measuring facts the tree already measured | it is a lookup, and only if the existing accumulator cannot serve |
| **L4** | **Cheap-first rails during deliberation; the whole ladder only at the frontier.** Run the ONE rail the claim touches plus a both-directions control while deliberating; run the 614.7 s set once, at the commit. A whole-set pass used to answer a single-rail question is 600 s of noise. | 5 × 614.7 s → 1 × 614.7 s | it is a routing rule over rails that already exist (D-2680's governed-recipe discipline) |
| **L5** | **Parallelise only across INDEPENDENT probes** — and now with a citation: CooperBench's ~30 % coordination penalty (source #2) prices exactly what happens when two workers share a subject. Partition by file AND by decision, declare the partition before the work starts, never let two delegates own one register. | this sitting's refusals-to-delegate, which were correct | it *reduces* work: it forbids the expensive mistake instead of managing it |

**And the honest ceiling on automation:** what can be automated is the *enumeration*, the *falsifier*, the *evidence
collection*, and the *stability of the judge*. The **pick** must fall out of a pre-registered rule. A system that
"picks the most reliable option" without a device-matched receipt is generating prose about the repo — and in this
repo the judge should be a **rail**, with a model used only where the judgement cannot be mechanised. Every time a
model is asked to decide what a rail could decide, we pay tokens for a worse answer that can also change its mind;
R-34 is the experiment that measures whether the one model we DO trust to judge is stable at all.

### 5. Candidates opened by this sweep

| id | candidate | what it would buy | class | reason (recorded) |
|---|---|---|---|---|
| **R-34** | **an option-order / hunk-order STABILITY control on the R5 reviewer** | the only thing that tests the gate every commit passes: MEASURED 2026-11-02, `config/r5_review_gate.yaml` carries **no** permutation, order, swap, position or bias control, and R5 is staffed by ONE reviewer family. Present the same already-approved diff with its hunks REVERSED (and the verdict options swapped) and require the same verdict. | **ADAPT — gated, one experiment** | Cost: one extra review call per sampled diff; no new rail until the flip rate is measured. AnyJev's flip.gif is the *hypothesis's* evidence, not ours (D-3161: a claim about a model is a hypothesis until a device-matched receipt). If the flip rate is > 0, the gate has a slop channel and this becomes a rail; if it is 0 at n≥20, the gate has a measured invariance and the control is retired with its receipt. **Highest value per token in this sweep.** |
| **R-35** | **a typed decision head for the judgements that are really CLASSIFICATION** (Laya/MLX at 7-14 ms, laya-coreml ~5 ms, AnyJev training-free, a distilled Panda-Router-style profiler at 31 MB) | a calibrated P(option) instead of a prose verdict, for: bug severity class, "finding vs bug", lane/route selection, "does this diff match its declared mutability" | **BENCHMARK REQUIRED** | NOT for anything that must READ a diff for correctness — R5 stays a generating reviewer. The bar, before any adoption: a held-out set ≥ 20 with the fixture discipline of `tools/model_eval_suite.py` (min_margin_over_baseline 0.15, false_approve_ceiling 0.10) showing it beats the deterministic route we already have, on a judgement we actually make repeatedly. Adopting one for a judgement a rail already answers would be a second, worse home. |
| **R-36** | **route → verify → escalate-on-failure** ("escalation ladder", source #3) | a cheaper first attempt with a named fallback | **REFERENCE** | `config/escalation_policy.yaml` already declares this. Adopting the repo's version would be a second home for one rule (D-3034). |
| **R-37** | **three ideas from the dsh domain model**: (a) a *Trigger* is idempotent — "accepting a Trigger twice creates one Ticket"; (b) a *Mandate* records the **Policy version** it was granted under, and a later Policy change is delivered to a live Ticket but does **not** revoke it; (c) the Policy block is **placed LAST in the prompt so a policy change leaves the preceding prompt text unchanged** (a cache-prefix rule stated as architecture). | (a) closes a real hazard: the buglog append has **no idempotence key**, so a re-run append driver double-appends; (b) a decision could record the register version it was minted against; (c) external corroboration of the standing "stable prompt prefix" lever | **REFERENCE (a = name the hazard; b/c = no work)** | (a) is worth a bug row when a second append driver is written; (b) is close to what `supersedes:` + the anti-self-sabotage check already do, and adding a version field would be a second spelling of "in force"; (c) confirms a lever already agreed — do not re-propose. |
| **R-38** | **the "super-agent doubles efficiency" class of claim** | nothing | **REJECT (as claimed)** | Its own deep-dive (source #7) traces it to one internal anecdote, and the comparison it rests on had helpers throughout. Registered so no future sitting quotes the number as a receipt (D-3038). |
## 2026-11-04 — THE LADDER LADDER (OpenAI "What Comes After Loops" + tester-army/e2e): WHAT MAXWELL OS ADAPTS, WHAT IT REFUSES, AND WHY THE NEXT RUNG IS NOT AN ORG CHART

> **Owner question (2026-11-04):** read `youtube.com/watch?v=yrRpnx_iugY` and `github.com/tester-army/e2e`,
> research the fields they name, and say what Maxwell OS should adapt — then continue the critical path.
> **What was actually read (D-3273: the referent, not the recollection):** the full video transcript (29,951
> chars); the e2e repository README; `e2e.com/docs/decision-models`, `/docs/filters`, `/docs/quickstart`;
> Anthropic's `engineering/multi-agent-research-system`. **What was NOT read:** the OpenAI DevDay talk itself and
> Anthropic's "Patterns and Problems in Emerging Multi-Agent Systems" post, both of which exist in this write-up
> only as the VIDEO's report of them. Every figure below is therefore **CLAIMED-BY-THE-VIDEO**, not measured here,
> and the one figure this repo must not quote as its own is the vendor ladder's ordering. Maxwell OS has no
> receipt for any of it; what it has is a decision about where its OWN workload sits on it (D-3316).

### 1. THE LADDER, AS THE VIDEO STATES IT

`one agent (goal + self-check)` → `fan-out` → `effort scaling` → `pairs` → `manager thread` →
`long-lived leads` → `swarms`. The thesis: each lower rung is progressively ABSORBED INTO THE MODEL. Loops
(`/goal`, Ralph) are gone because models now self-continue; spec→ticket decomposition is obsolete because
compaction works; a separate reviewer MAY be next. What survives is COORDINATION, and coordination is where the
measured failures are.

### 2. THE ONE MEASURED DATUM THAT DECIDES MAXWELL'S POSITION

The video reports an Anthropic comparison whose shape matters far more than its numbers:

| Shape | Findings | Tokens | Ratios |
|---|---|---|---|
| parallel fan-out (no coordination) | 21 vulnerabilities | 6.5 M | 1× tokens |
| coordinating agent swarm | 266 vulnerabilities | 27 M | 4.1× tokens, **12.7× findings** |

And the mirror image, reported in the same video: 50 agents set an OPEN-ENDED goal in Minecraft built
"elaborate bureaucracy with permits, ledgers and distinct roles", rationed food, and starved; the video's author
reports his own 15–20 persona software factory doing the SAME THING — active for hours, then "they spent
more time messaging each other about the rules and systems they had in place rather than actually getting any
work done". Anthropic's own diagnosis is the load-bearing sentence: agents work when they treat each other as
TOOLS (well-defined inputs and outputs) and stumble when they treat each other as PEERS with their own goals.

**CLASSIFIED (this is the finding, not the story):** coordination pays in proportion to how INDEPENDENT the work
is. Vulnerability hunting is independent — one agent's finding does not change another's search space —
so 4× the tokens buys 12× the findings. Civilisation-building is tangled, so the same mechanism buys
stagnation. **A swarm is not a bigger agent; it is a bet on independence, and the bet is only won where the work
decomposes without a shared mutable state.**

### 3. WHAT THIS MEANS FOR MAXWELL OS — POSITION, NOT ASPIRATION

Maxwell OS is ALREADY at the **pairs** rung, with one deliberate strengthening the video does not have: the pair
is separated by MODEL FAMILY, not by persona (R5, Generator ≠ Verifier), because a second persona on the same
weights is one opinion wearing two hats. Everything below that rung is already absorbed here too — the 8-stage
pipeline does not decompose a spec into tickets, it declares STAGES with schemas and receipts (that is not the
obsolete pattern: those stages exist for AUDITABILITY, not to fit a context window, so the video's advice to stop
decomposing does not reach them — and this distinction is the thing to check before anyone "simplifies" the
pipeline on the strength of a YouTube video).

What the ladder says about the NEXT rung is the actionable part, and it says something uncomfortable:

* **`long-lived leads` / `swarms` over Maxwell's core work would be a DOWNGRADE.** The core work — reconcile
  the registers, mint a decision, extend a rail — is maximally TANGLED: every act writes the same append-only
  files. That is the Minecraft shape. A persona org chart here would build exactly the bureaucracy the video
  measured, and Maxwell already has a governance layer that generates rules faster than any persona could.
* **`swarms` over Maxwell's VERIFICATION surface is the one rung that pays**, because that surface is the
  independent shape: 218 declaring lines, 135 rail subjects in 13 families, an audit corpus, a bug register with
  ~300 open findings. Bug-bashing across DISJOINT rail families or DISJOINT pipeline stages is independent work
  with a deterministic verdict at the end of each.
* **The precondition is the thing Maxwell already has and already broke.** The video's swarm design works because
  "the team leads could talk to each other … the whole point here was to basically stop duplicate work" —
  a SHARED WORK LOG. Maxwell's shared work log is `governance/MUTATION_JOURNAL.jsonl` + the session plan +
  `may_touch`. **BUG-1257 was a defect in exactly that substrate**: every green whole-set scan was un-attributable
  because the rails' own selftests append to the journal. So the market research and the local bug register agree
  on the priority, independently: the coordination substrate is load-bearing for every rung above "one agent", and
  ours could not certify itself. That is why BUG-1257 outranks every fan-out experiment.

### 4. R-22 … R-27 — THE FIELDS THE VIDEO NAMES, CLASSIFIED

| ID | Field / artefact | What it is | Verdict |
|---|---|---|---|
| **R-22** | **Agent-orchestration topology** (the ladder; the orchestration-framework market: graph/workflow orchestrators, role-based "crew" frameworks, peer-to-peer agent protocols, tool-protocol layers) | The market is converging on "agent as tool call" + a supervisor graph, and is still failing at "agent as peer" (the video's own reproduction). | ✅ **ADAPT ONE RUNG ONLY: fan-out over INDEPENDENT verification work.** ❌ **REFUSE personas, long-lived leads and open-ended swarms** for Maxwell's core loop (evidence: §2). Frameworks: refused as before — C2 vendor lock-in, D2010's class; Maxwell's orchestrator is a 218-line declared rail set, which is smaller than any framework's config. |
| **R-23** | **Record-and-replay agentic testing** (`tester-army/e2e`: "an agent step that a later assertion verifies records its actions, and the next run replays them with no model calls until the app changes") | The single most transferable idea in the repo. The agent's trajectory is only TRUSTED once an assertion verifies it; after that the trajectory is DATA, not inference. | 📚 **REFERENCE — pattern, not tool.** e2e is TypeScript/Node over Playwright with hosted browser/device integrations and telemetry: it would be a second stack, a cloud dependency and a C3 violation. But the DISCIPLINE is exactly D-3036 ("an act that leaves no trace did not happen") one step further: **a verified act should be REPLAYED, not re-derived.** Where Maxwell already does this: the decision register (a decided question is not re-argued), the ladder receipt (a measured scan is not re-run inside its age budget), the calibration receipts. Where it does NOT: session-to-session work is re-derived from the files every time because no *invalidation key* says what would make a replay wrong. **The missing mechanism already exists in ONE place** — `scripts/check_seat_claim.py` compares a CLAIM's `engine_version`/`chip`/`ram_gb` identity against the DERIVED one and faults on a disagreement — so the honest conclusion is **NO NEW SURFACE**: a future decision that rests on a measurement should CITE that rail instead of restating a trigger in prose. |
| **R-24** | **Test-impact / selective verification** (`decisionFilter()`: run only the tests a PR can affect; skip when BOTH the test and its setup rate under 20% likely affected; **"tests the model can't judge RUN"**; when every call fails, **run every test**) | The commercial face of test-impact analysis, with the safety disciplines spelled out. | 🔒 **REFUSE FOR COVERAGE, ADAPT FOR EFFORT — and the refusal is a SECURITY rule, not a taste.** e2e's own docs: "Never pass it on `pull_request_target`: that run holds your secrets, and **a fork's diff could talk the model into leaving tests out**." A model that can be argued into skipping a check is an ATTACK SURFACE, and Maxwell's gates guard a register, not a UI. So: **no model may ever shrink WHICH rails run.** What may shrink is REVIEW EFFORT (R5 width, concurrency, retries) — which is precisely the open question in D-3310 / BUG-1254 / BUG-1251, and this gives that question its boundary: the dial is effort, never coverage. e2e's fail-closed defaults ("can't judge → run", "every call failed → run everything") are the same shape as Maxwell's UNKNOWN → OWNER-OWED, independently arrived at. |
| **R-25** | **Decision-model executors / bounded action spaces** (`@e2e-dev/decision`: for each action the model "picks an operation, then an element … **It never writes free text**"; a separate small text model writes field values; "the runner still authorizes every action") | Constrained decoding, productised: the model chooses from an ENUMERATED set instead of emitting free-form commands. | 📚 **REFERENCE — and it CLOSES a question this register left open.** R-14 (Flint) was refused partly because "tool calls fail without a constrained-decoding grammar (41/85 failed … 0/50 after adding a grammar) — mlx-lm/oMLX has no grammar path". e2e's answer is the same idea WITHOUT a grammar engine: shrink what the model may say to a choice over enumerated operations. Maxwell's rails are already this shape (a verdict is OWNED/UNKNOWN/CLEAN over a declared line), which is why they do not drift. **Actionable residue, cheap:** any generation step that emits a STRUCTURED verdict should emit a choice over declared names, never free text — and the `free_delegate_brief` channel's declared marker scan is the existing precedent. |
| **R-26** | **Capability-edge verification & harness-assumption decay** — "every component in a harness encodes an assumption about what the model can't do on its own, and those assumptions are worth stress testing, both because they may be inaccurate, and both because they can **quickly go stale as models improve**" | The strongest governance sentence in the source set. | ⚠️ **ADOPT AS A RULE, AND IT FILES A BUG (BUG-1258).** Maxwell's whole rail layer is a set of such assumptions — R5 exists because a generator cannot be trusted to verify itself; S5 is fail-closed because NLI can be wrong in one direction; the ladder gates because an agent will miscount. **None of those declarations records WHICH capability it assumes absent, and nothing re-tests it when the engine or model changes** — which is BUG-1256's shape ("an engine-version question with no standing verdict restarts the argument every release") applied to the rail layer itself. The remedy is deliberately NOT a new mechanism tonight: the rule is that a rail whose justification is a capability claim must NAME that claim in its declaration, and the mechanism lands with the first rail that needs it (a schema key with no consumer is not a rule, BUG-548). |
| **R-27** | **Shared work log / coordination substrate** as the precondition for every rung above `pairs` | The video: leads "all … aligned in a shared work log … see the overall goal, see what's in progress, who's doing what". | ✅ **ALREADY ADOPTED (D-2983 lineage) — and it was the thing that failed.** `MUTATION_JOURNAL.jsonl` + `session_plan#may_touch` + the ladder receipt ARE this substrate. BUG-1257 (HIGH) is a defect in it, which is why it was fixed before any fan-out experiment (D-3315). **The external validation is the point: Maxwell did not over-build a coordination layer; it built the one the whole market says is load-bearing.** |

### 5. WHAT MAXWELL OS MUST **NOT** TAKE FROM THIS (registered so it is not re-proposed)

1. **A persona org chart** (tester/builder/verifier/designer/ops … 15–20 roles). Measured collapse, twice, in
   the source itself. Maxwell's separation is by MODEL FAMILY (R5) and by RAIL, not by job title.
2. **A model-decided coverage shrink** (R-24). Attack surface; refused as policy, not tuned as a parameter.
3. **A second test stack** (e2e/Playwright/Node). The transferable content is the discipline (R-23/R-24/R-25),
   already expressible in the rails Maxwell has.
4. **Free-text verdicts from an agent** (R-25). A choice over declared names, or nothing.
5. **"Models got better, so delete the verifier."** The video is honest that this is a *stress test*, not a
   default: "it's quite likely that as models get better, then you have to verify less … but it may also be
   the case that as models get better, you take on more ambitious work, which means that you have to verify more."
   Removing a rail requires a MEASUREMENT that its assumption is now false (BUG-1258), never a vibe.

### 6. PRIORITY (consequential, not thematic)

1. **P1 — the coordination substrate must certify itself**: BUG-1257 → D-3315 (done: declared by-product
   set + per-file pre/post digests, 53/53 controls). Everything on rungs ≥ `fan-out` depends on it.
2. **P1 — write the position down**: D-3316 (ladder position, the one adopted rung, the five refusals).
   A position that lives only in a chat log is re-argued every release (BUG-1256's shape).
3. **P2 — the capability-edge audit** (BUG-1258): make a rail's assumed-absent capability visible, then
   re-test ONE of them against the served models before touching any other.
4. **P3 — fan-out over independent verification work**, bought only against a measured baseline (one rail
   family, one bug-bash, same tokens): the 12.7×/4.1× ratio is CLAIMED on vulnerability hunting by a
   vendor's unreleased models, never measured here. **Do not budget on it (D-3273).**

---

## EVALUATED 2026-11-05 — the workflow-efficiency audit (owner-asked: "why is Maxwell terribly slow, and why does governance sync reactively?")

**Trigger.** After the width reading landed (D-3318) and a four-step sitting cost ~2 h across four commits, the
owner asked: (1) why do `buglog ↔ bug_status` and `DECISION-LOG ↔ decisions.yaml` desync and get repaired ad-hoc,
(2) what else burns tokens/time, (3) is self-learning monitoring this, and (4) re-engineer vs fine-tune. This
section registers the ANSWERS once, and the candidates they raise. **Live web search was CAPTCHA/robots-blocked at
evaluation time** (DuckDuckGo/SearXNG = image challenge; Bing/arXiv = robots.txt), so the sweep was re-routed
through the sources that DID answer: direct docs fetches + the GitHub search API. Evidence tiers as always.

### A. The two desyncs, root-caused (measured this sitting)

1. **DECISION-LOG ↔ decisions.yaml** — `scripts/recompute_decision_summary.py --mint` writes EXACTLY ONE home
   (config/decisions.yaml + its census). `check_decision_membership.py` (BUG-1242) then REDs because the log's
   newest named id lags the register's. The narrative heading is PROSE and cannot be derived — gov_sync owns only
   the GOV-INDEX block, not the `## D-####` narrative — so a decision is TWO acts and the second has no writer.
   The mint refuses a bad RECORD but does not refuse "narrative not staged beside it", so the lag is caught
   REACTIVELY by the next ladder, not at mint time. **[D]**
2. **buglog ↔ bug_status** — `bug_status.py` has no `--check`; freshness is `scripts/check_bug_status.py`
   (`stale_register_files`). This sitting's desync was not a census lag but BYTE-IDENTICAL DUPLICATE BLOCKS in
   `governance/buglog.md`, from the harness running every command TWICE (BUG-1145) into an append that held no
   lock — the same twin-race that made `append_once`'s read-back fail on the BUG-1260 addendum. BUG-570's
   coverage rail caught the duplicates reactively. **[M]**

**Shared root cause.** The governance write path is FRAGMENTED across ~23 scripts, each owning one artifact and
each needing a manual trigger, with NO transactional act that writes register + narrative + census + plan
together and refuses an incomplete bundle at the source instead of REDing at the next ladder. A DERIVED face is
safe (gov_sync re-derives it); a HAND-WRITTEN prose face is the one that lags, every time.

### B. The time/token tax, ranked by measured impact

1. **Harness double-execution (BUG-1145)** — every shell command runs twice. Doubles every rail's cost and is
   the proximate cause of both append races. **[M]**
2. **A full ~688 s ladder per commit**, sequenced so a GREEN ladder exists at each step (4 commits ≈ 4 scans).
   `health-full` re-runs all ~219 declaring lines regardless of what the commit touched; `health-boot` already
   skips via a receipt age-budget, so the skip DISCIPLINE exists but is not extended per-rail. **[M]**
3. **R5 deep-tier review on every staged file** (gpt-oss-20b-MXFP4-Q8, 2600 tok): ~68.8 s cold first touch,
   ~17.4 s warm — a prefix-cache confound that cost 15 invocations to disentangle from concurrency. **[M]**
4. **Per-artifact bookkeeping fan-out**: one new file ⇒ session_plan `may_touch` + `widening_log` (two entries
   that must agree), rail_registry family + guard, config-default census `--record`, DECISION-LOG narrative,
   decisions.yaml record, handoff — 6–8 acts, each with its own writer. **[D]**

### C. Self-learning: what is and is not monitored

Monitored (deterministic rails): supersession graph, membership, census drift, coverage, live recall
(`check_bug_recall.py`). NOT monitored: (a) per-sitting time/token budget vs plan, (b) recurrence of root-cause
FAMILIES across sessions (competitor-sweep row 14, still not built), (c) the double-execution tax as a cost
signal. Learning is REACTIVE (a rail REDs → the agent patches) rather than PREDICTIVE (name the family at its
second occurrence).

### D. Candidates raised (tiers by the house rule; cross-examined against the live sources that answered)

| ID | Candidate | What it is | Verdict |
|---|---|---|---|
| **R-28** | **Content-addressed ladder skip (effort, never coverage)** | The ladder's ~219 lines re-derive in full every `health-full`; a rail whose inputs (file bytes + config) are unchanged and whose last receipt is within budget should REPLAY its receipt instead of re-deriving. | 📚 **CANDIDATE — the single highest-leverage time cut.** Cross-examined and CONFIRMED by two [D]-verified sources fetched 2026-11-05: Turborepo's "fingerprint inputs → restore outputs from cache" (turbo.build/docs/.../caching, lastUpdated 2026-11-02) and Nx's `nx affected` ("run only the tasks a PR affects; most PRs change a few files, so CI should only run the tasks those files affect" — nx.dev/concepts/affected). The boundary is R-24's rule: **the dial is effort, never coverage** — a rail with NO invalidation key still RUNS (fail-closed), and no model may ever shrink WHICH rails run. |
| **R-29** | **Transactional governance act** | ONE command that mints a decision AND appends its DECISION-LOG narrative AND re-derives the census, refusing the bundle if any leg is missing. | 📚 **CANDIDATE — closes desync #1 at its source.** Cross-examined and CONFIRMED by ArgoCD's GitOps model ([D] fetched 2026-11-05, argo-cd.readthedocs.io/en/stable/core_concepts): "Target state (desired, from Git) vs Live state; the controller reconciles" — the drift detector is not the goal, RECONCILE-AT-THE-SOURCE is. gov_sync --check IS already the drift detector; the gap is that the mint act does not reconcile all its faces in one transaction. Prose cannot be derived, but the ACT can refuse to mint until the narrative is staged beside it. |
| **R-30** | **Recurrence / family detection** | A rail that, on the SECOND occurrence of a root-cause shape, names the family (the anti-treadmill lever). | 📚 **CANDIDATE — the "self-learning" gap.** Re-surfaced from competitor-sweep row 14 (unchanged; GitHub API was rate-limited at fetch time, so no new repo citation — carried as [K] until verified). Observed this sitting: the "one logical change ⇒ 6–8 bookkeeping acts" pattern is itself the family to name. |

**Honest limit.** R-28/R-29 are grounded in [D]-verified live docs; R-30 remains [K] (the recurrence-detection
repo sweep did not complete). The disciplines these instantiate (replay-not-re-derive = R-23, effort-not-coverage
= R-24, reconcile-at-source = R-29) are ALREADY validated in this register and in the local bug register
(BUG-1145, BUG-1242, BUG-570) independently — which is the register's own test for a candidate worth the next
governance sitting.

## RESPONSE 2026-11-05 — STRATEGIC RECOMMENDATIONS (SMART), THE VERIFIED MARKET-RESEARCH ROUTE, AND THE CONSEQUENTIAL NEXT STEPS

This is the answer to the owner's standing demand: recommendations that FIX or explicitly DECIDE NOT TO FIX, not
issue-naming. Two facts are RE-VERIFIED this sitting before anything is recommended, because §A/B carried a stale
line I will not repeat.

### 0. Two corrections re-verified before recommending (do not assume)

- **Double-execution is NOT currently reproducing, and BUG-1145 is FIXED.** BUG-1145 (MED, FIXED 2026-10-31) landed
  `scripts/lib/doc_append.py#append_once` = exclusive `flock` on a SIDECAR + atomic write + read-back assertion. I
  probed the harness twice this sitting (4 invocations, unique nanosecond markers, appended once each) — single
  execution, both times. **§B's #1 "tax" is STALE: it was already paid.** The 2026-11-05 "duplicate blocks" were the
  guard FAIL-CLOSING as designed, not a fresh bug. Any future recommender reading this file must NOT re-propose
  "fix the double-execution" — it is done; the only residual is the opt-in adopter gap (§7.2).
- **The market-research route is now VERIFIED, not guessed** (§6). Fetched live this sitting.

### 2. The desync question — FIX the two seams; deliberately DO NOT re-architect the rest

**Verdict: fix is worth it at exactly two seams; the rest is correct as-is and must be left alone.**

- **desync #1 (DECISION-LOG ↔ decisions.yaml) → FIX via R-29.** A decision is TWO acts and the narrative (prose)
  has no writer, so it lags the register every time. Make the mint act TRANSACTIONAL: refuse to complete unless the
  narrative is staged beside the record, and re-derive the census in the SAME invocation. This converts the failure
  mode from "RED at the next ladder + ad-hoc `gov_sync --apply` + re-check" (measured this sitting: a 4-round-trip
  repair cycle) to "refused at the moment of error" (one act). The narrative stays prose — the act merely refuses to
  mint without it.
- **desync #2 (buglog ↔ bug_status) → FIX the one real gap.** The 2026-11-05 desync was BUG-1242 (log heading id
  lag, FIXED 2026-11-04) plus `append_once` refusing a concurrent twin — neither is a live bug. The real gap is that
  `bug_status.py` has no `--check` to mirror `check_decision_membership.py`, so bug_status is only caught REACTIVELY
  by the coverage rail. **Add `bug_status --check`** (a day's work) so both registers are checked at the SAME gate.
- **JUSTIFIED NOT to fix (register this so it is not re-proposed):** (a) do NOT derive DECISION-LOG prose from the
  register — the prose is the owner's voice and the "why"; derivation strips exactly what the narrative exists to
  carry; (b) do NOT merge the ~23 governance scripts into a monolith — one-artifact-per-script is the correct
  modularity (C21 swappable). The inefficiency is not "too many scripts", it is "no transactional boundary around the
  multi-artifact act" — which R-29 supplies without touching the modularity.

### 3. Time/token tax — concrete reductions, ordered by measured return

1. **R-28 content-addressed ladder skip (effort, never coverage).** The full ladder (~688 s) re-derives all ~219
   declaring lines every commit, green at each of 4 commits ≈ 4 scans. Replay a rail's receipt when its inputs (file
   bytes + config) are unchanged and its receipt is within budget; FAIL-CLOSED to RUN when no invalidation key exists
   (R-24's boundary). **Target: a no-op commit's ladder < 60 s.** Turborepo/Nx confirmed [D]. Biggest single cut.
2. **Warm the R5 deep-tier prefix.** 68.8 s cold → 17.4 s warm is a prefix-cache confound, not a concurrency problem
   (BUG-1254). Pin the shared prompt prefix so every staged-file review runs warm. **Target: ~4× per staged file.**
   One-line prefix stabilization, immediate.
3. **R-29 transactional act** collapses the 6–8 bookkeeping acts per logical change (may_touch + widening_log +
   rail_registry + census `--record` + narrative + record + handoff) into ONE command that writes the bundle and
   refuses a partial. This is the direct answer to "why did a 4-step task take 2 h".
4. **Delete the double-execution line item** from any tax ledger — it is fixed and verified absent (§0). Registered
   so it is not re-proposed from memory.

### 4. Self-learning — what is monitored, and the one change that makes it predictive

- Monitored (deterministic rails, REACTIVE: RED → agent patches): supersession graph, decision membership, census
  drift, coverage, live recall, write-guard style.
- NOT monitored: (a) per-sitting time/token budget vs plan; (b) recurrence of root-cause FAMILIES across sessions
  (competitor-sweep row 14, still unbuilt); (c) the double-exec cost signal (now moot).
- **The change that makes it predictive: build R-30** — a ledger that keys each root-cause by SHAPE (not instance),
  and a rail that on the SECOND occurrence names the family, links the fixing decision, and refuses to open a third
  sibling bug for the same shape. Seed it with the family observed THIS sitting: "one logical change ⇒ N bookkeeping
  acts that must agree" (the fan-out shape behind BUG-1248's code-default + just-line duplication). Also add (a): a
  per-sitting time/token budget field in `agent/session_seed.yaml`, diffed against plan at `health-boot`.

### 5. Repetitive patterns — the scaffold to simplify

The recurring pattern is the FAN-OUT: every new persistent object requires may_touch + widening_log (two entries that
must agree), a rail_registry family + guard, a config-default census `--record`, a DECISION-LOG narrative, a
decisions.yaml record, and a handoff. Two moves simplify it without losing a rail:
1. **R-29** makes the governance bundle (record + narrative + census + plan) one transactional act — 6–8 acts → one.
2. **One-home definitions (BUG-1248 pattern):** stop declaring a value in two places that must agree (code default +
   just line + consumer restatement); extract to one config home (C12) so the "a third consumer restates it"
   failure class cannot recur.

### 6. Market research — the VERIFIED route (no more fabricated findings)

Tested live this sitting. Retire the search-engine path; use this order:

| Rank | Source | Status (verified 2026-11-05) | Role |
|---|---|---|---|
| 1 | GitHub REST API `search/repositories`, `search/issues` | ✅ returns JSON, unauth (10 req/min) | DISCOVERY (repos/issues/practices) |
| 2 | Direct fetch to canonical primary URLs — nx.dev, turbo.build, argo-cd.readthedocs.io, arXiv `abs/<id>` | ✅ returns markdown | VERIFICATION |
| 3 | Crossref API `api.crossref.org/works?query=…` | ⚠️ UNTESTED [K] — do not claim until fetched | peer-reviewed DISCOVERY candidate |
| ✗ | DuckDuckGo / SearXNG | ❌ CAPTCHA | retired |
| ✗ | Bing / arXiv `export` API / arXiv `/search` | ❌ robots.txt | retired |
| ✗ | Semantic Scholar API | ❌ network fail from this env | retired |
| ✗ | GitHub `search/code` | ❌ 401 (needs token) | add token or skip |

**Peer-reviewed literature honest gap:** arXiv `abs/<id>` works for KNOWN papers, but arXiv's own search and export
API are robots-blocked, so DISCOVERY of NEW papers is the one hole. Crossref API is the named next candidate; it is
carried as [K] until a fetch proves it.

### 7. Consequential next steps (highest leverage first; task/bug/decision/research)

1. **R-29 transactional governance act** [decision + code] — closes desync #1, collapses the fan-out, and is the
   precondition for "the diff is the proof" at mint time. Do FIRST.
2. **BUG-1145 residual: a reader that REDs any ledger append NOT routed through `append_once`** [bug + guard] —
   double-exec is environmental and intermittent; the guard is correct but opt-in per script. Make it total.
3. **R-28 content-addressed ladder skip** [code] — largest measured time cut (~688 s → touched-rails only), fail-closed.
4. **BUG-1248 + BUG-1251 (one-home definitions)** [bug] — the code-default-with-second-value and
   volatile-quantity-sampling classes that produced the D-3311/D-3319 width churn. Fix the HOME, not the value.
5. **BUG-1199 remedies** [bug] — the over-block rate with no ceiling; now decidable under D-3318/D-3319.
6. **BUG-1246 measurement leg** [bug] — the free-lane audit door, before fan-out.
7. **BUG-1258 adoption (capability-claim expiry/re-test)** [bug + decision].
8. **R-30 recurrence/family detection** [code] — the predictive-self-learning lever; seed with the fan-out family.

## RESPONSE 2026-11-05B — WHAT LANDED, WHAT WAS CORRECTED BY MEASUREMENT, AND THE HIDDEN CONFLICTS THIS PATH CREATES

This appendix exists so the next sitting does not re-litigate what this one settled, and does not act on a claim this
one measured false (D-3038). Every number below is from a receipt taken in this sitting, not from memory.

### 1. Landed, with the evidence that it landed
| id | act | evidence |
|---|---|---|
| **D-3319** | R5 deep-tier width `2 → 1`; D-3311's width clause retired (BOUNDED); D-3318 acknowledged | census 1414 → 1415, stamp `e75a5b8f47d0dd30`; `r5_review_gate.py --selftest` 38/38 with `reviewers_in_flight = 1` |
| **D-3320** | the birth reading is a BOOT step (`just health-boot`), and records at most once per reading | `health-boot` run 1 `VERDICT OK` + `RECORDED`; run 2 `ALREADY RECORDED … no row appended`; selftest 41/41 |
| **D-3321 (R-29)** | the mint is ONE transaction: `--narrative <file>` required on `--apply`, staged before the registry, census in the same invocation | D-3321 minted through the new route: `staged narrative: DECISION-LOG.md +31 line(s)` then `merged 1 record(s) … total=1417`; membership 0 faults; selftest 90/90; refusal seen to fire with nothing written |

### 2. Corrected by measurement — do not repeat these three readings
1. **"D-3310's owed reading is now doubly owed" is FALSE.** D-3310 is `SUPERSEDED` by D-3311, and the reading it owed
   was taken (`governance/R5_WIDTH_READING_20261105.json`: ratios 0.970 / 0.984 / 1.046, median 0.984, concurrent wall
   equal to the serial SUM, arms declared cache-matched vs cold). BUG-1254's entry records it as owed no longer. **A
   re-take is 16 model calls to re-learn a fact, and R-28's own rule (effort, never coverage) forbids it.** It re-opens
   only on a declared trigger: an engine/model change (D-3314's watch) or a new width question.
2. **BUG-1261's remedy (a) was already in force.** `scripts/run_ladder.py#run_lines` sets `env = child_env()` (since
   `abf08251`, 2026-10-29), so a ladder scan CANNOT inherit the caller's interpreter. The residue is the DOOR (a rail
   invoked directly by hand), which is the entry's own remedy (b).
3. **BUG-1251 is dissolved by D-3319, not by a better instrument.** At a declared width of 1, `declared_width` returns
   `(1, 0.0)` and `headroom = … if declared > 1 else True` (`r5_review_gate.py:818`): the memory sample is not taken
   at all, so the 1↔2 flap has no boundary to flap across.

### 3. Hidden conflicts and future tax this path creates (found while implementing, not after)
- **`concurrency.min_free_gb` now has NO READER in effect.** It is parsed only when the declared width is > 1, and the
  width is 1. A declared value that decides nothing is the BUG-548 shape (a key with no consumer) and a reader trap: a
  future reader will believe the memory floor gates R5 reviewing, and it does not. **Disposition owed**: either declare
  it receipt-only (and say so in the block) or retire it under BUG-1258's expiry rule. Do not leave it silently inert.
- **BREACH-is-fatal at boot is a deliberate sharp edge.** A sitting that declares `execution`/`code_generation`
  (`local_mandatory`) while born on `custom_deepseek` now fails `just health-boot`. That is the intended refusal — the
  sitting must change its class or its provider — but a failing boot step looks like a broken repository. The remedy
  names both stamps; the manual instruction below says which line to read.
- **`--narrative` makes the OLD one-off mint helpers refuse.** `scripts/lib/reconcile_d3309_d3310.py` and the
  `temp/*.py` one-offs call `--mint --apply`. Re-running one now fails closed by design; pass `--narrative` or, for a
  genuine restore, `--restore-ids`. This is declared, not discovered: the refusal message names the remedy.
- **The narrative gate is exactly as wide as the log's own reader.** A block naming the id in a table row
  (`| D-3322 | …`) passes, because `membership.id_patterns` says so. The gate is not stricter than the log — which is
  what keeps it from becoming a style police (D-3273).

### 4. Ordered next steps, highest leverage first (consequential, with the gate each one needs)
1. **BUG-1258's second rail — R5's own `generator ≠ verifier` premise** (decision + config + consumer). It is the rail
   the width lives inside, so its claim is the next one a reader will ask for; the shape to copy is
   `config/r5_review_gate.yaml#capability_assumption`.
2. **`concurrency.min_free_gb`'s disposition** (bug + decision, 1 line): receipt-only or retired. This is the residue
   D-3319 created and it costs one sitting to close.
3. **BUG-1246's measurement leg** (owner-gated: it needs ONE real door child). Measure before building — the bug says so.
4. **Fan-out over independent verification** (owner-gated: model calls). Only against a measured baseline, width held
   at 1, one rail family, same token budget. The 12.7×/4.1× ratio remains CLAIMED and is not a budget (D-3273).
5. **BUG-1199's two remedies** (an owner decision: a stability suite on the reviewer gate, or a pooled run as the unit
   of a verdict). It decides which models may hold the seat; no rail can take it.
6. **BUG-1261 remedy (b)** (code): a population-subject rail refuses when `sys.executable` is not the pin.
7. **D-3314 trigger watch** (no action): revisit oMLX when a release touches MXFP4/oQ4e decode, 4-bit single-shot
   first-request latency, or the M1 prefill route. `just r5-width-reading` is the one command that re-tests the width.

### 5. Market research — what is verified, and the honest gap that remains
Verified live on 2026-11-05: GitHub REST `search/repositories` and `search/issues` (unauth JSON), and direct fetches of
canonical documentation (`nx.dev`, `turbo.build`, `argo-cd.readthedocs.io`). arXiv `abs/<id>` works for a KNOWN paper;
arXiv's export API and `/search` are `robots.txt`-refused; DuckDuckGo/SearXNG are CAPTCHA-walled; GitHub `search/code`
needs auth; Semantic Scholar's API failed at the network. **No repository finding in this document is invented**: the
rows that could not be fetched are marked `[K]`, and R-30 remains `[K]` for that reason. The one next probe that would
close the peer-reviewed DISCOVERY gap is `api.crossref.org/works?query=…` — still `[K]` until it is actually fetched,
and it must be fetched before any candidate cites it.

### 6. Addendum (same sitting, after §1–§5 were written): two acts landed and one verdict was refused

- **D-3322 landed** — the host's memory floor now has ONE home (`config/pipeline_config.yaml#resources.memory_floor_gb`),
  the guard reads it and fails closed without it, the `just preflight` line no longer passes a LOWER floor of its own,
  and the bench floor lost the shared name. MEASURED: `python3 pipeline/memory_guard.py` → "need ≥8 GB", rc 0, no flag.
- **D-3323 landed, and it is the interesting one** — one limb of D-3322 could NOT land (`pipeline/stress_test.py`'s
  `6.0`), because the R5 commit rail requires a deep-tier APPROVE and the reviewer returned `INSUFFICIENT`, `UNPARSED`,
  `INSUFFICIENT`, `INSUFFICIENT` on the SAME bytes in 55 seconds. The record was CORRECTED in place through the declared
  amendment route with D-3323 as its licence, so the register does not assert an edit that does not exist.
- **BUG-1264 opened by that refusal, and it outranks several items in §4** — the gate judges the FILE, not the DIFF, so
  a one-line fix inherits the whole file's standing verdict and the only remaining door is a re-draw (the shopping
  BUG-1199 names). Its exit is a decision, not an edit: a diff-scoped review using the context channel the gate already
  has. **Place it immediately after §4.2** in the order, above the owner-gated measurements.
- **A symmetry gap R-29 did not close, named rather than hidden**: `--narrative` is required on `--mint` only. The
  in-place routes (`--amend`, `--set-state`, the repair routes) still edit a record without staging prose, so the same
  seam exists one door over. It is not taken here because each route would need its own licence semantics; it is
  recorded so the next R-29 step is known.

## RESPONSE 2026-11-05C — FOUR DOORS WERE RETIRED ON EVIDENCE THAT DOES NOT DESCRIBE THE DOOR

**Written after the owner's question: "market research actually does not work — how do we fix it, without assuming."**
Every number below is one request per door from this machine, 2026-11-05 13:40Z, `temp/probe_research_doors_20261105.py`
(31 doors, one attempt each, body-classified so a 200 that is a challenge is not counted as a door).

### 1. The correction — the previous route table was wrong in five of six rows, and wrong in ONE direction

§§3–4 of `RESPONSE 2026-11-05` retired doors. A retirement is the most expensive act in this register: it removes a
capability permanently and silently, because nothing re-asks a retired question. All four retirements rested on a
FAILED ATTEMPT, never on a reading of the door.

| the retired claim | what was actually measured today | verdict |
|---|---|---|
| ✗ DuckDuckGo / SearXNG — "CAPTCHA" | `html.duckduckgo.com/html/?q=` → **200, 34,662 B, TEN result rows + TEN snippets, 0.84 s, no challenge.** `searx.be/search?format=json` → 200 whose body IS a captcha (public instances disable JSON by config; that is a fact about that instance, not about SearXNG). `lite.duckduckgo.com` → 200 with **zero parseable results** (a 200 is not a result). | **WRONG as generalised.** DDG works on the html path. SearXNG has no local instance (`127.0.0.1:8888` connection refused). |
| ✗ Bing / arXiv `export` / arXiv `/search` — "robots.txt" | `bing.com/search?q=` → **200, 132,083 B, TEN `b_algo` blocks.** `export.arxiv.org/api/query` → **200 Atom feed, 5,492 B.** | **WRONG.** The robots reading was about a different URL, and is a policy question rather than a reachability one. |
| ✗ Semantic Scholar — "network fail" | **429** with a body asking for a key or patience. | **WRONG CLASS.** Not a network failure: a rate limit, which is a state. |
| ✗ GitHub `search/code` — "401, needs token" | **401 confirmed**, and `/rate_limit` still advertises an anonymous `code_search` bucket of 60 — the endpoint is auth-only **by design**. | **RIGHT, wrong alternative.** A token is not the best fix; a shallow local clone + `rg` is (unlimited, offline, and the answer is the source). |
| ⚠️ Crossref `api.crossref.org/works?query=` — `[K]` untested | **200, 8,853 B, 1.65 s, keyless.** | **CLOSED.** The peer-reviewed DISCOVERY gap is a measurement now, not a hope. |
| (not previously recorded) | **OpenAlex 429** "Anonymous search is temporarily rate-limited while the search cluster is under …"; **Europe PMC 503**; **DBLP 202 (bot-check)**; **grep.app 429**; **Google Books 429** keyless. | **DEGRADED, and it does not matter** — because the lane, not the door, is the unit. Crossref + arXiv carried the papers lane today; the registry lane answered on npm/crates/HF/HN/SE. |

**The one-directional error is the finding.** Every wrong row erred the same way: a door that failed once was recorded
as a door that CANNOT work. That converts a transient (a rate limit, a public instance's configuration, a mistyped
URL) into a permanent capability loss, and the record then teaches the next session not to try. The register now
carries `measured` per door, `usable` for a door switched off WITH its reading, and one `re_test` — so re-opening a
question costs one command, not one argument.

### 2. What replaced the prose route

- **`config/research_sources.yaml#discovery_sources`** — 18 doors, each with `lane`, `role` (`discovery` proposes a
  URL / `authority` is citable / `both`), `access`, `usable`, a `measured` row and a `why`. Paper doors are
  **pointers** (`from: paper_sources.arxiv`) so an endpoint is declared once (C12).
- **`scripts/research_ref.py`** — one door, four verbs: `search` (walks the declared doors of the declared lanes),
  `resolve` (fetch through `pipeline.acquisition.net`, store the bytes under their sha256), `verify` (row ⇄ bytes,
  both directions, plus an optional re-fetch), `--canary` (one fixed query per lane). 18 known-answer controls.
- **`ref:<16 hex>`** — the only form in which a decision may rest on an external source. The mint now asks the door's
  own reader (`route_mint.CLAUSE 7`), so a ref that names no stored bytes is refused **before** the record is written.
- **The store** — `research/refs/<16 hex>/{body,extract.txt,meta.json}` + an append-only `index.jsonl`, written under
  the ledger lock. Content-addressed, diffable, auditable with `cat`.

MEASURED, end to end: `search --lanes papers` returned three real 2026 arXiv papers while OpenAlex 429'd in the same
call and the ladder continued; `resolve` stored `ref:c3429dff5e9a69d1` (arXiv 2401.15884, 41,031 B) and
`ref:db4fb77cf137be8c` (a GitHub issue, 248,373 B); `verify` → 3 refs, 0 faults; `--canary` → **4/4 lanes answering**.

### 3. What is NOT fixed, and the honest reason

- **A URL is not a stable identity.** MEASURED: the same GitHub issue URL answered twice eight seconds apart with the
  same 248,373 bytes and a **different sha256** — the page embeds per-request markup. So `ref` proves what was READ
  at the moment of the claim; it does not promise the source will re-serve it. `verify --re-fetch` therefore reports
  **RE-SERVED DIFFERENT BYTES** for HTML and **MOVED** for everything else, instead of one word for two findings.
- **Rung B is unlicensed for automation.** DDG and Bing answer, and both are scraping-shaped. They are `discovery`
  only, low-rate, never cited — a rung-B hit is a URL to resolve at rung C. A `200` from a search engine is a
  relevance opinion; MEASURED on the canary, Bing's top hit for "retrieval augmented generation" was a German
  telecom support thread, which is exactly why a SERP may never be evidence.
- **No tool solves the last mile.** `trafilatura`/`bs4`/`lxml` are NOT installed; extraction is a 6-line tag strip, so
  an HTML excerpt is honest-but-rough while the **bytes** remain the authority. Adding a parser is a dependency
  decision (C28), not a bug fix.
- **No local SearXNG.** It stays the named upgrade path if `ddg_html` degrades — sovereign, keyless, 261 upstreams —
  but a daemon on a port is a new failure mode that has to be health-checked, so it is an owner act.

### 4. The recommendation for the advisory path, in one sentence

**Ground answers in identity indexes and archived bytes, never in a SERP**: rung A to find the work (DOI / permalink /
package / commit), rung B only to discover a URL, rung C to freeze the bytes, and a `ref:` to cite. Cross-examined
against the two architecture proposals in `temp/claude.md` and `temp/venice.md`: their broker/ladder/canary shape is
right and is adopted as a **register plus one command**, while their residential proxy pools, rented SearXNG VPS,
hosted readers (`r.jina.ai`), paywall bypasses and captcha solvers are **refused by the register by name** (C1/C3 —
each routes the owner's queries and often the owner's text through a third party, and the register already refuses
`nopecha` and the hosted paywall proxies under D-3038).

---

## 2026-11-07 — SIX REPOS SUBMITTED BY THE OWNER, CLASSIFIED (D-3038), AND THE COST-LEVER CENSUS THEY EXPOSED

**Why this section exists.** Six links were handed over for evaluation under the standing rule that every arrival is
classified with its REASON (D-3038) so it is not re-proposed from memory, and under D-3161's reference-class rule (a
vendor claim is a HYPOTHESIS until a device-matched receipt exists). The evaluation then produced something more
useful than six verdicts: a census of where this OS actually stands on cost, which is §B.

### A. The six

| # | What it is | Verdict | Why (the reason is the verdict) |
|---|---|---|---|
| A-1 | **obra/superpowers** — skills framework + SDLC methodology (TDD, subagent-driven development, two-stage review); Shell, MIT, ~8 MB | **REFERENCE — corroboration, no adoption** | (a) It targets harnesses this OS does not run (Claude Code / Codex / Cursor plugin surfaces). (b) It is a PROMPT SURFACE, and prompt surface is a per-request cost: 15+ skills would be paid on every turn for acts performed occasionally — the same trade T-357 just closed in the other direction. (c) Its two strongest ideas are **already here and already governed**: subagent-driven development is `delegate()`, and "two-stage review" is R5 (generator ≠ verifier) with an APPROVE receipt keyed by `sha256_16`. Adopting the package would add a second implementation of both. |
| A-2 | **affaan-m/ECC** — "agent harness performance optimization system": skills, instincts, memory, security; JavaScript, MIT, ~63 MB | **REFERENCE ONLY (vocabulary)** | (a) It is a COMPETING HARNESS OS delivered as npm packages into Claude Code's plugin model — vendor coupling of exactly the kind C2/C25 refuse. (b) 63 MB plus an npm supply chain is a security surface its own README warns about (unofficial mirrors = malware). (c) Its "instincts" and "memory" answer questions `CONSTITUTION.md` and `governance/` already own — a second memory is a second source of truth, and C12 makes that a defect on day one. |
| A-3 | **rtk-ai/rtk** — CLI proxy that compresses shell output before the agent reads it, claims 60-90% on common dev commands; Rust, **Apache-2.0 CLI + BUSL-1.1 engine**, ~16 MB | **ADOPT THE PRINCIPLE, REFUSE THE BINARY** | (a) **Licence:** the compression engine is BUSL-1.1 — source-available with a commercial restriction — so it may be invoked as a tool but never vendored into this tree (C2), and a rule that lives in a dependency cannot be checked by a rail. (b) **Lossiness:** it interposes a transform between an instrument and its reader, and D-3366 (strict decode, no repair) plus D-3293 ("a verdict may not claim more than its instrument measures") say bytes we own may be SHRUNK FOR DISPLAY but never replaced. (c) **Its own README is honest** that the saving is bounded — *"RTK reduces the bash output your agent reads. That is what RTK measures, and it is not the same as cutting your bill by the same amount"* — and that its tokens are `bytes / 4` (*"the percentages are reliable but the absolute token numbers are approximate"*), which is D-3273's exact class. **What it corrected in us:** the biggest measured cost event on 2026-11-07 was COMPACTION (3 events, $0.0798 = 23% of that day's $0.3413), and compaction is triggered by CONTEXT GROWTH, to which tool output is a direct contributor. So the derived rule is not "compress the bill" but **"the DISPLAY may shrink; the RECEIPT may not"** — a bounded preview that POINTS at the full bytes on disk (already the practice: `run_ladder` records 222 declaring lines and prints verdicts). Not yet a declared invariant, and NOT adopted on the strength of a vendor percentage. |
| A-4 | **tashfeenahmed/freellmapi** — one OpenAI-compatible `/v1` over 34 free providers / 635 endpoints, smart routing, failover, per-key caps; TypeScript, MIT | **REFUSE AS A ROUTER; HARVEST AS A CANDIDATE LIST** | (a) A third-party router holding our keys sits in the path of every call — C3 (sovereignty) and C2 (vendor) both refuse it, and its own limitation list concedes *"no SLA ... the effective intelligence of the endpoint dips late in the day"*. (b) 635 endpoints is a **catalogue, not an entitlement** — MEASURED 2026-11-01 on our own NVIDIA account: 43 of 61 catalogued chat ids answered `404 "not found for account"` in both passes (D-3034). (c) It would become a SECOND resolver beside `scripts/resolve_route.py`, which is the one thing T-156 exists to prevent (C12/C21). What it IS good for: its provider list is a candidate set for `scripts/free_tier_census.py`, which is **our** instrument and produces **our** receipt. |
| A-5 | **ayghri/i-have-adhd** — a skill forcing answer-first, numbered-steps output; Python, MIT, 442 KB | **REFERENCE — principle already held, not installed** | (a) A prompt-surface skill for a harness we do not run. (b) The property it enforces — the answer before the reasoning, the next step at the foot — is already the owner's standing instruction and is visible in every report this sitting produces. (c) Installing a style overlay the constitution does not derive is soft drift, and it is paid per turn. |
| A-6 | **github.com/topics/cost-reduction** — a GitHub TOPIC feed, not an artefact | **ADOPTED into `feed.opml` (2026-11-07)** | The only one of the six that is a SOURCE rather than a repository. Added with the D-3161 reminder that a topic is mined EXHAUSTIVELY: the first screen is a sample, never a census. |

**The one-line reading of the set:** three are other people's harness operating systems (A-1, A-2, A-6-adjacent), one is a
lossy interposer with a split licence (A-3), one is a router that would become a second resolver (A-4), one is a style
overlay (A-5). **Nothing here is a component this OS may take whole.** What is worth taking is a *rule* from A-3 and a
*candidate list* from A-4, and both are taken without the dependency.

### B. THE COST-LEVER CENSUS — where this OS actually stands (read 2026-11-07)

Each row names the command that RE-DERIVES it. A lever whose state cannot be re-derived is not a lever, it is a hope.

| Lever | State | The gate that re-derives it | What it reads |
|---|---|---|---|
| **Prefix cache reuse** | **IMPLEMENTED — and it is doing most of the work** | `python3 scripts/agent_context_probe.py --prefill-ab` | 15.56x on a byte-identical 26,241-token prefix (cold 127.6 s → warm 8.2 s, 24,576 cached) against a declared 5.0x bar. On 2026-11-07, **36.2M of 36.8M input tokens (98.4%) were cache reads** — the same bytes cost ~$0.11 as cache hits instead of ~$5.43 as fresh input. The lever is not "use the cache"; it is **never move the prefix**: one byte changed at the head converts a 0.17 s turn back into a 127 s one. |
| **Compaction control** | **PARTIAL — measured, not controlled** | ledger query on `is_compaction` | 3 events on 2026-11-07 = **$0.0798 of $0.3413 (23%)**; each is a cache-COLD 77k-159k prompt that destroys a live 15.56x-cheaper prefix. Trigger is now `0.8 x min(declared, 225,000)` = 180,000 for the four models (D-3369). |
| **Extension residency** | **IMPLEMENTED 2026-11-07 (T-357 CLOSED)** | `python3 scripts/goose_profile.py --check` → rc 0, ZERO residents | `measure_extension_cost.py` → RESIDENT 11, 5 tool schemas = 3,309 B ≈ **827 tokens per request** (was 37 tools / 31,636 B ≈ 7,909 on 2026-10-17 with a larger enabled set). Three residents flipped off in the home; `code_execution` NAMED in `always` because it is the batching surface and a platform extension pays no schema. |
| **Conductor seat** | **DECLARED, and not a defect** | `config/escalation_policy.yaml` + D-3284/D-3306 | The session's own seat is the PAID host **by owner-ratified decision**, taken after a measured 3.81 h local-conductor sitting produced 0 commits. "Route the session itself to a free tier" is therefore closed by decision, not by oversight — and it is the reason this sitting's bill is a bill at all. |
| **Instrument escalation** | **DECLARED: default DENY** | `python3 scripts/escalation_policy.py --check` (ladder line) | A cloud instrument call needs a fired tripwire + a receipt from the declared reason vocabulary. |
| **Delegate seat** | **PARTIAL — undeclared** | `select ... from sessions where session_type='sub_agent'` | 4 sub-agent sessions since 2026-11-05 inherited the PARENT's paid provider (deepseek-flash/pro, **$0.198 total**). Not a D-3284 violation — a delegate that holds a plan is conductor-class — but **no config declares what a delegate's seat should be**, so the only reading is the ledger. Named as the next lever below. |
| **Free-tier routes** | **IMPLEMENTED as INSTRUMENTS ONLY** | `python3 scripts/cloud_route_health.py` / `free_tier_census.py` | 3 live $0 tool-calling routes (NVIDIA Nemotron-3.5-lightning 0.95 s median, 3/3; Z.AI `glm-4.5-flash`, 3/3; Groq `gpt-oss-20b`) carrying ~0.1% of calls. **C3 bounds them hard:** repo content, owner data, secrets and working-context dumps may NOT go there — they carry non-proprietary material only. |
| **Pipeline cloud spend** | **DECLARED ZERO** | `python3 pipeline/delegation_economy.py --burn` | `pipeline_ingestion` is `local_only: true` (D-3023: the pipeline declares no cloud route), so zero is a declared state and never a fabricated one (D-2957). |
| **Tool-output size discipline** | **ABSENT** (the rtk class, A-3) | — | No invariant bounds what a command may print into a context. The derived rule ("the DISPLAY may shrink; the RECEIPT may not") is stated here and not yet enforced anywhere. |
| **Delegate/fan-out prompt trimming** | **PARTIAL** | R-01 (P1 table above) / R-07 (P2) | R-01 implemented; R-07 still wants an A/B quality test before it is switched on. |

**The next lever, in one sentence:** the only undeclared seat left in the economy is the DELEGATE — every other tier
(local instrument, paid conductor, escalation denial, free-tier probe) has a home, and the delegate's provider is
currently inherited from the parent with no declaration and no gate.


## 2026-11-07 — topics/llm-tools SWEPT AND CLASSIFIED (D-3038), AND THE ONE MEASURED REASON ITS FLAGSHIP COST TOOL CANNOT PAY HERE

**THE TOPIC IS A UNIVERSE, NOT A FEED.** `api.github.com/search/repositories?q=topic:llm-tools&sort=stars` reported
**total_count = 5,891** on 2026-11-07. The topic PAGE shows **20** — 0.34 %. So D-3161's rule ("a topic feed is
mined EXHAUSTIVELY") **cannot be satisfied for this topic by browsing**, and the honest form of the entry is a
**RANKED QUERY** with the inability stated in the feed itself (`feed.opml`, added 2026-11-07, "SAMPLE ONLY"). The
sweep below therefore covers **20 of 5,891** and is declared as a sample, not a census.

**A-1 Ataraxy-Labs/weave — REFERENCE, and the strongest item in the sweep.** Apache-2.0, Rust, 1,351 stars, pushed
2026-11-07. "Entity-level git merge driver. Resolves false conflicts git invents when independent agents edit the
same file. ~95 % reduction vs line-based merge." **Why it matters:** parallel delegation is the owner's standing
rule, and the failure mode of parallel delegation is exactly the one this tool names. **Why it is NOT adopted:**
(a) it puts a Rust + tree-sitter toolchain **in the commit path**, the one place C27 forbids a new dependency;
(b) 95 % is a **VENDOR CLAIM** — a hypothesis until a device-matched receipt exists (D-3161); (c) most importantly,
this OS **prevents** the conflict rather than **resolving** it: a delegate declares `may_write` before it runs and
`scripts/delegate_journal.py` already **REFUSES** a claim another open run holds, by equality or by containment.
Weave is *resolution*, which is additive to *prevention*, not a replacement for it. WATCH.

**A-2 open-compress/claw-compactor — REFERENCE, and its own flagship claim does not survive contact with THIS bill.**
MIT, Python, 2,004 stars, **last push 2026-04-01** (seven months stale). "14-stage Fusion Pipeline for LLM token
compression — reversible compression, AST-aware code analysis, intelligent content routing. Zero LLM inference."
**The tempting part is real:** "reversible" removes the single strongest reason `rtk-ai/rtk` was refused on
2026-11-07 (a LOSSY transform interposed between the receipt and the model). **The measured reason it still does not
pay here:** this OS's own ledger reads **98.2 % of input tokens as CACHE READS** (session `20261105_1`: 546.3 M
input, 98.2 % cached) at cache-read price, so the line a compressor attacks is **already the cheapest line in the
bill**. The expensive lines are **OUTPUT** and **COMPACTION** (4 compactions = 0.1069 USD of 0.4425 USD on
2026-11-07 = 24 % of the day), and a prompt-side compressor cannot shrink either. Refused as a dependency; recorded
so it is not re-proposed from memory (D-3038).

**A-3 latitude-dev/latitude-llm — REFERENCE (principle only).** MIT, 4,746 stars. "Observability for AI agents —
find where your agents fail, dispatch your coding agent to fix it, verify the fix against real traces." The
*principle* is already this repo's: a rail that goes red on the defect (D-3036), and the journal as the trace. A
SELF-HOSTED observability PLATFORM would be a **second telemetry home** (C12) beside `governance/*.jsonl`, so the
product is refused and the principle is already implemented.

**A-4 deer-flow/llm-space — REFERENCE.** MIT, 2,104 stars. "Prototype agent ideas, inspect every harness step,
replay failures, evaluate performance, local-first." **Replay** is the one capability this repo genuinely lacks —
the journals record *what*, not a re-runnable *how*. A desktop app is a second surface; the idea is a candidate for
T-140/T-143/T-155 (the parallel-debug harness), not a dependency.

**A-5 SoMarkAI/OXR — WATCH, gated on a LICENCE READ.** 3,660 stars, **license NOASSERTION**. An open document-
parsing model with "SOTA accuracy and speed". `stage0_convert.py` (Pandoc/Docling) is where a better parser would
land, and parsing quality is upstream of every extracted fact. NOT usable until a human reads the licence: an
unasserted licence is not a permissive one (and CC-BY-NC-shaped terms would forbid a commercial pipeline).

**A-6 REFUSED, with reasons.** `Ar9av/obsidian-wiki` and `huohua325/Memslides` — a second MEMORY home is a second
source of truth (C12), the same refusal `affaan-m/ECC` earned. `Nya-Foundation/NyaProxy` — a central API manager is
a **router**, i.e. a second resolver beside `resolve_route.py`, the `freellmapi` refusal. `nizos/tdd-guard` —
Claude-Code-specific enforcement, agent coupling C25 forbids. `UditAkhourii/adhd` — the same family as
`ayghri/i-have-adhd`, already classified as a per-turn-paid style overlay on 2026-11-07. `Panniantong/Agent-Reach`
(Twitter/Reddit/YouTube scraping — licence and C3 risk), `taylorwilsdon/google_workspace_mcp`,
`simonlin1212/a-stock-data`, `simonlin1212/global-stock-data`, `patrickchugh/terravision`,
`sergebulaev/linkedin-skills`, `KhazP/vibe-coding-prompt-template`, `ReScienceLab/opc-skills`,
`Prismer-AI/PrismerCloud`, `nethical6/conversation-steganography`, `stackql/stackql`, `ashhart/TensorFold`
(an inference engine swap is C2-legal but a swap of the one component every rail's timing rests on),
`Mirascope/mirascope` ("anti-framework" is still a framework).

**A-7 RyanAlberts/best-of-Agent-Harnesses — REFERENCE for POSITIONING ONLY.** CC-BY-SA-4.0, 1,467 stars, "ranked list
of 187 AI agent harnesses". Useful as a **market census of competitors**, and the licence forbids vendoring it into
the tree. Read, never copied.

**WHAT THIS SWEEP CHANGED IN THE BUILD.** Nothing was adopted. The one actionable output is negative and worth more
than a dependency: **the topic's flagship cost tool attacks the cheapest line in this OS's bill**, which is a
finding about *where the remaining cost actually is* — output and compaction, not prompt bytes.


## 2026-11-07 — TWO AI ENGINEER TALKS + THE @code4AI CHANNEL, CLASSIFIED (D-3038), AND THE DEAD FEED THEY WERE HANDED OVER BY HAND TO EXPOSE

**EVIDENCE TIER, DECLARED BEFORE ANY VERDICT (D-3273).** The TRANSCRIPTS WERE **NOT** OBTAINED. `yt-dlp
--write-auto-subs` returned `HTTP Error 429: Too Many Requests` on both videos across three attempts (per-client
extractor args `ios/web_safari/mweb`, `android_vr/tv`, and a direct `timedtext` fetch of the 147 English `json3`
track URLs), and the third-party mirror returned `403`. What was read is the AUTHORS' OWN ABSTRACT (the video
description, retrieved via `yt-dlp -J`), plus title, channel, date and duration. So every "the talk STATES" below
is a claim by its authors, NOT a measurement reproduced here — and **no number quoted from either talk has been
reproduced in this tree.** That is the same tier D-3161 gives a vendor throughput claim: a HYPOTHESIS.

### A. `maitMe9HCvw` — "How to Get Frontier Coding Results at 70% Lower Cost", Nouha Dziri (Cohere), 2026-11-07, 31:22

**What it states.** Teams of coding agents — a LEAD splits the work, WORKERS explore/build/check in parallel —
beat a single agent on long software tasks but cost several times more; hundreds of experiments on ProgramBench
and Commit0 produced three transferable findings: *delegate the STAGE where the task is stuck*; *use a lead that
WAITS for its workers instead of running ahead*; *pair a strong lead with cheaper planning workers* to get close
to an all-frontier team at ~70 % lower cost.

| # | The stated finding | Class | Maxwell's home today | Verdict and reason |
|---|---|---|---|---|
| A-1 | A lead+workers TEAM beats one agent on long tasks and costs several times more | REFERENCE | `delegate()` + T-140 fan-out executor + T-143 (the engine pool is a MUTEX) | **Nothing to adopt.** The architecture is already here and this tree has already paid its bill: D-3284 §1 measured a LOCAL conductor at 3.81 h of engine wall clock over 245 completions for **0 commits**. The talk's cost claim is a reason this OS already routes the conductor to the paid seat. |
| A-2 | **Delegate the STAGE where the task is stuck** | **ADAPT — the only genuinely new lever in either talk** | `config/escalation_policy.yaml#activation` (default DENY + tripwire), `#role_assignment.seats` (conductor / delegate), D-3317 (the sitting declares its CLASS) | This OS routes by **SEAT** and by **CLASS**. It has no grain at TASK STATE — so an escalation is currently priced as a WHOLE RUN, which is why default-DENY is cheap to enforce and expensive to use. The talk's finding says the price belongs to the STUCK STAGE. **Not implemented, and deliberately not implemented blind:** the form it would take here is a tripwire that fires on a stage that has failed N times (`tripwires:` already exists as the home, and `receipt` already demands a declared reason vocabulary), and a tripwire added without a measured N is a preference. Recorded as the candidate, with its tripwire, so the next session prices it instead of re-deriving it. |
| A-3 | **A lead that WAITS for its workers instead of running ahead** | REFERENCE — strong corroboration of two rails already here | `scripts/delegate_journal.py` REFUSES a `may_write` claim another open run holds (by equality or containment); T-143: any job that loads a fourth model changes the latency of every other job (BUG-803) | The talk supplies the **reason** for rails this tree already built for other reasons. A rail with a re-derivable reason is worth more than a rail obeyed: a lead that runs ahead splits the NEXT tranche on information it did not wait for, which is how two delegates get assigned overlapping files. No change; the reason is now citable. |
| A-4 | **Strong lead + cheaper planning workers ≈ 70 % lower cost, close to all-frontier** | ADAPT — but the missing half is NOT the one it sounds like | `free_cloud_ladder` rungs (`rung_purpose: [fast_substep, summarisation_with_source, classification_rerank]`, measured tool-calling medians 0.16/0.24/0.53 s at $0), `free_delegate_gate`, C3 | A price gradient **already exists** — as the FREE rung ladder, bounded by C3 to non-proprietary material. What this OS does not have is a cheap tier *under the conductor*, and it must not: D-3370 declared the delegate a second HOSTING seat on the same paid host because a delegated child inherits the parent's context, and context IS the repo. So "cheaper planning workers" here means **the free rungs for non-proprietary substeps**, which is a routing question (`task_class_routing:`), not a purchase. The 70 % is a claim about a price sheet this OS does not share. |
| A-5 | "How agents message each other"; ProgramBench / Commit0 | REFERENCE | — | The benchmarks measure code-task solving; a knowledge pipeline is not that task. The **method** worth noting (hundreds of trials with cost recorded beside quality) is already this OS's T-127 discipline: baseline \| value \| declared ceiling, emitted into `governance/METRICS.jsonl`. |

**What this talk changes in the build: nothing today, and one ADAPT recorded (A-2).** The honest reason it is not
adopted whole is that its operating point is a paid coding-agent fleet on English software tasks, every number in
it is author-side, and the one lever that does transfer is a *grain of measurement*, which costs a tripwire rather
than a dependency.

### B. `SUqQlvyI3N8` — "Your AI Agent Keeps Making the Same Mistakes", Sparsh Jain (CentralAgent AI), 2026-11-06, 14:58

**What it states.** More memory is not learning: after two years the same agent still repeated its mistakes, so
memory was rebuilt as an EXPERIENTIAL system — (i) form notes from new experiences, (ii) update or deactivate old
ones, (iii) **keep inactive notes as the record of how a judgment was reached**, (iv) forget what no longer
matters, (v) a regular cleanup loop that works like a good night's sleep; and an agent that learns from every
teammate keeps compounding.

**The mapping is unusually exact, because this OS already has (i), (ii) and (iii) and has never implemented (iv)
and (v) in the READ path.**

| their element | Maxwell's instrument | state |
|---|---|---|
| form a note | the buglog / a decision record; the mint path is ONE act (R-29/D-3321) | **HELD** |
| update or deactivate an old note | `state:` on a decision + TYPED `supersedes:` edges checked by `scripts/check_supersession_graph.py` R1–R8 (1467 records / 25 edges / 30 declared NON-edges) | **HELD** |
| keep the inactive note as the record of WHY | R-D410 (never delete pipeline output), the OPEN block kept beside its CLOSURE, `does_not_supersede:` | **HELD, and STRICTER THAN THE TALK** — the talk's version permits deletion after forgetting; this tree forbids it |
| forget what no longer matters | — | **ABSENT** |
| a periodic cleanup loop | `scripts/gov_sync.py`, the census, the whole-set ladder | DERIVATION, not forgetting — it re-derives counts, it does not retire anything |
| learn from every teammate | `governance/delegate_journal.jsonl` records the acts; a delegate's result does not persist into the NEXT delegate | PARTIAL |

**The measurable defect their model names, with a receipt from THIS sitting.** `governance/AGENT_RULES.md` is
**637 lines / 51,537 chars ≈ 12,884 tokens** and the loader declares that it *binds every turn*. It carries
**22 superseded/correction banners**. This sitting was **BOUND BY A SUPERSEDED LINE** — `❌ NEVER use
custom_deepseek: reasoning_content passthrough bug (DELEGATE-001)` — against a seat table (D-3370) that declares
that same provider as the delegate's PRIMARY, until the line was appended over this afternoon. The file is
append-only by D824 and that is CORRECT for the record; the defect is that **append-only makes a superseded rule
more dangerous than a missing one**, because it is read FIRST and contradicted 440 lines later. That is precisely
"the same mistake twice", with a receipt.

**ADAPT — and it is the only adoption in this whole entry.** Separate **DEACTIVATED** from **DELETED**. R-D410
forbids deletion and stays. What is missing is the verb *deactivate*: the hot path should carry the rules that
bind, and a cold path should keep every superseded block citable. The shape that fits (and that adds no new
mechanism): a **DERIVED active-face**, generated exactly the way `scripts/gov_sync.py` already derives four faces
inside `GOV-INDEX` sentinels — never a hand edit to a protected file, never a change to *what* binds, and no rule
text touched (the owner's standing rule against updating existing rules is untouched by it).

**AND THE SAVING IS NOT PUBLISHED, BECAUSE IT WAS NOT MEASURED (D-3273).** Named correctly: the quantity is
*"the tokens a session pays ONCE to read the rule corpus"*, not per turn. With the prefix cache measured at
15.56× on a byte-identical prefix, a 12,884-token read is a one-time cost per session, and the file's share of it
that is superseded is what a deactivation would save. **The first act is a measurement, not a refactor:** how much
of the 637 lines is superseded history, and is the file read on demand or injected per turn. Until both are
measured, the verdict is REFERENCE and the "12.9k tokens per turn" reading is exactly the kind of number this tree
refuses everywhere else.

### C. `https://www.youtube.com/@code4AI/videos` — "Discover AI", 45 titles retrieved (channel `UCfOvNb3xj28SNqPQ_JIbumg`)

**It is a SOURCE, not an artefact.** One 15–45 min episode per arXiv paper, uploads most days. The 45 titles read
are the first screen of a deeper back catalogue, so by D-3161 this is a **SAMPLE** and the feed is a **RANKED
QUERY**, never a census. **ADOPTED into `feed.opml` (2026-11-07)**, verified live the same day (15 entries).

**Five candidates, ranked by WHICH OPEN INSTRUMENT THEY WOULD MOVE — not by how interesting they sound.** A row
that would move nothing is not a candidate, it is a bookmark.

| # | Episode (duration) | Would move | Verdict |
|---|---|---|---|
| C-1 | **"A New Way to Distill Local AI Models: OPTD?"** (26:39) / **"Post-Train Your Local AI: Which Method Actually Works"** (37:23) | **THE R5 GATE — the binding constraint on the whole verification layer.** Today exactly ONE model is a measured gate passer (gpt-oss-20b-MXFP4-Q8: pass=True, acc 0.875, margin +0.375) and gemma-4-E4B was REFUSED as a reviewer (0.7083, false-approve 0.1250). A second local verifier **family** is the single highest-value missing component in the tree, and C1 ($0 marginal) leaves distillation as the only route to one | **WATCH — highest strategic value of the five, highest cost.** Gated on a device-matched receipt: a distilled student must be scored on the SAME gate as gpt-oss-20b, in its OWN family, or it is a second copy of the generator wearing a verifier's name |
| C-2 | **"Your Embeddings Are Haunted: MAGE Exorcises Similarity"** (35:07) | **S1.5 clustering + the vector leg.** If embedding similarity is systematically distorted, every cluster (and `is_convergent`, the S1.5 merge criterion) and every vector-leg number inherits the distortion | **WATCH** — and the first test is cheap and local: are the vec_fbs neighbours of the 120 signed anchors sensible? No dependency needed to ask |
| C-3 | **"NVIDIA Solves Context Rot, Invents New State Space Model"** (30:57) | The 12,884-token always-read corpus + **compaction**, measured at 3 events / $0.0798 = **23 % of the 2026-11-07 bill** and each one a cache-COLD 77k–159k prompt that destroys a live 15.56× prefix | **WATCH** — the lever here is *context growth*, which is the thing compaction pays for; a state-space model is an inference-engine swap (C2-legal, C27-costly) and is not proposed |
| C-4 | **"JitMem: Optimizing AI Memory at Read Time"** (19:23) | Element (iv)/(v) of the Sparsh Jain model: read-time memory selection is the mechanism a "deactivate the hot path, keep the record" design needs | **WATCH** — same measurement first (§B); refused as a component until the read-path quantity is measured |
| C-5 | **"MIT & Stanford Rethink RAG: AI Memory in 16 Soft Tokens"** (29:43) | Would replace text memory with LEARNED tokens | **REFUSE for the knowledge layer, REFERENCE for the agent layer.** A memory whose content cannot be read, diffed or cited cannot be audited: C12 (one declarable home) and D-3034 (a declaration must resolve) both fail on it. It may be a fine agent-state cache; it may never be the knowledge layer |
| — | **REFUSED as a cluster, with the reason recorded because the channel will propose it again:** "Recursive Self Improvement (RSI) of an AI Harness" (33:43), "Recurrent Harness \| How AI Rewrites Its Own Memory" (36:42), "AI Agent Self-Learning per 1000 US$" (24:58), "The 'God Particle' of AI: Building Infinite Agents with One Command" (31:01), "Forget Token in AI: LLM Now Predicts DECISIONS" (41:03) | — | **REFUSE (C27 + D-3273).** An agent that rewrites the harness it is measured by is the exact defect BUG-1333 was filed for this morning — except BUG-1333 was found by hand, in one sitting, and was *correctable*. A self-rewriting harness produces the same class of tautology at a rate no human rail can audit. The refusal is a position, not a mood: this OS's whole claim is that a verdict may not claim more than its instrument measures, and a harness that re-authors its instrument cannot make that claim |

**What this channel changes in the build: one feed entry and one ranked candidate list (C-1 is the strategic one).**
Nothing was adopted as a component.

### D. THE FINDING NOBODY ASKED FOR: THE YOUTUBE RESEARCH FEED WAS ENTIRELY DEAD (BUG-1334)

**MEASURED 2026-11-07, while adding C above.** All THREE declared YouTube channels in `feed.opml` returned
`HTTP 404 (Not Found)` with **0 `<entry>` nodes**:

| declared by this tree | the feed it actually resolved | the LIVE id, verified the same day |
|---|---|---|
| AI Engineer — `UCkA3AB6Y4MQKu3NwAaZfB6g` | **Error 404** | `UCLKPca3kwwd-B59HNr-_lvA` → 15 entries, incl. the Dziri talk this entry classifies |
| IBM Technology — `UCKWaEZ-_VweaEx1jVdoCCRw` | **Error 404** | `UCKWaEZ-_VweaEx1j62do_vQ` → 15 entries |
| Blaizzy — `UCWg7K2a6BwCk1jNj9R2EeRg` | **Error 404** | `UCYQuKfK0Xm_bUIlWU5H3G-w` → title resolves, **0 entries** (an IDLE channel — NOT the same finding) |

**Three structural notes, because each is a class this tree has already paid for once.**
1. **A `channel_id` is not a name.** It is a 24-character handle that survives a rename and dies on a migration,
   so a dead feed and a quiet channel look IDENTICAL — which is why this survived unread.
2. **The IBM pair differs only after character 13** (`...Ex1jVdoCCRw` vs `...Ex1j62do_vQ`). A prefix comparison
   would have called them equal and PASSED. That is BUG-344/345 (a one-character typo in a sha256 pin that
   passed for two sessions because every check compared a 16-char prefix) at the feed layer, one year later.
3. **Nothing in this tree reads `feed.opml`.** The "weekly review" section is a declaration with no reader
   (BUG-1241) — the owner has been hand-delivering links, which is what produced this entry.

**Remedy taken, and the remedy deliberately NOT taken.** The four ids are corrected/added above with their
verified `entries=` counts and a one-line re-verification command in the OPML comment. **A ladder rail was
refused on purpose:** the whole-set ladder must run OFFLINE, and a network-dependent rail would convert a dead
feed into a red ladder on a plane, which is a false red that spends the rail's authority (D-3273). The honest
state is a DATED MANUAL VERIFICATION whose command is in the file it verifies.

## 2026-11-07 (cont.) — "THE FUTURE OF AI (FROM HARNESS TO RSI)" + THE SELF-IMPROVEMENT LITERATURE, CLASSIFIED (D-3373)

**EVIDENCE TIER, DECLARED BEFORE ANY VERDICT.** The source talk is `youtube.com/watch?v=T6HLeCiUyI0` — *"The Future of
AI (From Harness to RSI)"*, Discover AI (@code4AI), 2026-08-12, 47m41s, 3,452 views. Its **transcript is unobtainable
from this machine**: `youtube.com/api/timedtext` returns **HTTP 429** on the English track across every client set the
prior sitting tried, so everything below rests on the **author's own description** ("my current view on the future of
AI, especially AI training, AI optimisation and self-improving via RSI... Can AI improve itself? From LLM Harnesses to
Recursive Self-Improvement") and on its **title and framing**. **No number from the talk is reproduced here.** The
literature items below are a different tier: each was fetched once and confirmed resolvable (status 200 + title).

### A. The talk's thesis, as far as it can be read

The framing is *"from harness to RSI"* — i.e. the same arc as the previous sitting's two AI Engineer talks, arriving
one step further: not "the scaffold matters more than the weights" but "**the scaffold is what get improved next**".
That is a real and correct observation about the field, and it is also the exact place where this OS has to be
*stricter* than the field, because its whole value proposition is drift-proof accuracy.

### B. Classification against the four layers

| # | candidate | where it would land | verdict | why |
|---|---|---|---|---|
| **1** | **The harness, not the weights, is the improvement surface** | scaffold / orchestrator | **ADOPT — already the bet** | It is C1+C12 restated: this OS spends its effort on rails, prompts, routing and context rather than on fine-tuning. Nothing to build; something to *name*, so the RSI boundary is explicit instead of implicit (D-3373 limb 2). |
| **2** | **A fixed external evaluator is what makes self-improvement real** (SICA, arXiv 2504.15228) | scaffold | **ADOPT — exists, and is the load-bearing part** | SICA's gain comes from an agent editing its own codebase **against a benchmark it cannot edit**. This OS already owns that shape: the ladder (224 lines), the owner-signed golden ruler, the R5 reviewer from a *different* model family. The ADOPT is the *declaration* that these are the RSI boundary — not new machinery. |
| **3** | **Learning the ROUTE from measured outcomes** (ADAS, arXiv 2408.08435; the ledger already in the tree) | orchestrator | **ADAPT — highest value per dollar, and it is free to start** | `usage_ledger` + `delegate_journal` + R5 verdicts already record which seat answered which class and what it cost. Nothing reads them as a *policy*. The loop is: class → measured outcome → route. No model training, no new service, one reader. |
| **4** | **Reflective prompt evolution over a fixed eval set** (GEPA, arXiv 2507.19457; DSPy/MIPRO) | knowledge layer (S2 extraction prompts, R5 reviewer prompts) | **ADAPT — the only weight-free optimizer that fits C1** | It needs a fixed set of items with known answers and no weight updates. This tree has both (the golden ruler; the extraction fixtures) and has touched DSPy before. Cheap, bounded, and measurable on the ladder. |
| **5** | **An evolving, PRUNED context** (ACE, arXiv 2510.04618) | scaffold (the always-loaded rules/context) | **ADAPT — and it is the cost lever too** | ACE's mechanism is a curator that grows *and prunes* a context. This tree's `governance/AGENT_RULES.md` is 637 lines / ≈12.9k tokens with **22 superseded banners**, and append-only policy makes a superseded rule MORE dangerous than a missing one (read first, contradicted 440 lines later — measured instance this sitting: a `❌ NEVER use custom_deepseek` ban binding against D-3370's seat table). A derived active-face (gov_sync-style sentinels, no rule text touched) is the honest form. **Blocked on a measurement**: is the file injected per turn or read on demand? Publishing "12.9k tokens per turn" before measuring would be the D-3273 class. |
| **6** | **A verified skill library** (Voyager, arXiv 2305.16291) | knowledge layer / scaffold | **REFERENCE — the shape, not the growth** | A library of reusable procedures each carrying its own check is the right analogy for this tree's recipes+rails. Voyager's growth is unsupervised; ours cannot be. |
| **7** | **Archive-based open-ended evolution** (Darwin Gödel Machine, arXiv 2505.22954) | governance | **REFERENCE — the ARCHIVE only** | A lineage of variants with measured outcomes is *already* `DECISION-LOG` + `config/decisions.yaml`, and it is the single most valuable thing this OS has that the papers do not. The **unbounded** evolution is refused: no termination criterion, no owner gate, and no way for a human rail to audit a rate of change. |
| **8** | **Massively parallel evaluator search** (AlphaEvolve, DeepMind 2025) | orchestrator | **REFERENCE — precondition absent** | Its gains presuppose an evaluator farm. This machine has ONE engine pool that is a **mutex** (T-143, BUG-803), where a fan-out of nine schedules an eviction. A technique whose precondition inverts here is reference, never adapt — this is the clearest example in the whole sweep. |
| **9** | **Weight-level self-editing** (SEAL, arXiv 2506.10943) | knowledge layer | **REFUSE** | It makes every claim untraceable to a commit, which is R14's whole purpose. Sovereignty (C3) and auditability are the products here, not benchmark deltas. |
| **10** | **Self-proposed curricula with no external task** (Absolute Zero, arXiv 2505.03335) | knowledge layer | **REFUSE** | There is no fixed scorer to hold it. Its own claim is "zero data" — this OS's claim is "ontologically reliable labels against sources", which is the opposite bet. |
| **11** | **A loop permitted to rewrite its own harness/measurement** | scaffold / governance | **REFUSE — this is the whole line** | MEASURED instance, four hours before this note: BUG-1333 filed a `recall@10 = 1.000` derived from an artifact's *design*; the live store read 0.400–0.750. The theory agrees — Goodhart (arXiv 1803.04585) and reward-model overoptimization (arXiv 2210.10760) both give **monotone** degradation of a proxy's correlation under optimization pressure, so an unbounded inner loop over a fixed ruler saturates at *wrong*, not at *perfect*. |
| **12** | **Moving consolidation off the critical path** (sleep-time compute, arXiv 2504.13171) | orchestrator / knowledge layer | **ADAPT — a cost lever first** | A nightly, local, $0 pass that consolidates/compacts what the day produced. Directly attacks the measured 26% compaction share (BUG-1338) instead of the 0.6% output share. |
| **13** | **Why multi-agent systems fail** (MAST, arXiv 2503.13657) | orchestrator | **REFERENCE — an argument for FEWER seats** | Its top failure modes are specification and coordination, not model capability. On a 40-hour runway that is an argument against adding seats and for specifying the ones we have. |
| **14** | **Catastrophic forgetting under continual update** (arXiv 2308.08747) | knowledge layer | **REFERENCE — the reason supersession is the write model** | Every L1 loop that adds to the corpus must SUPERSEDE, never overwrite. This tree already does (R-D410 + typed `supersedes:`); the paper is the *why* it must keep doing it. |
| **15** | **A second local verifier family** (OPTD distillation; carried from the previous sweep, C-1) | scaffold (R5 gate) | **WATCH — highest strategic value, gated on a device-matched receipt** | Unchanged from yesterday's classification and now *more* pointed: the measured state is exactly ONE passing R5 reviewer (gpt-oss-20b-MXFPQ4-Q8, acc 0.875) with gemma-4-E4B refused at 0.7083/0.1250. R5 is the gate that makes L1 admissible, and it is the thinnest instrument in the tree. |

### C. What this sweep changes about the OS's own plan

Three things, and none of them is "build a self-improving loop":

1. **The boundary is now DECLARED** (D-3373): content and routing may improve; the instrument may not. Without that
   sentence, a future sitting could propose a loop that moves its own scorer and nothing would call it a violation.
2. **The cheapest admissible loop is a READER, not a trainer** (limb 3): the routing ledger already exists and nothing
   reads it as policy. That is one script against data already on disk.
3. **The cost arithmetic now bounds ambition**: 40.6 h of runway against 29 calendar days. Any loop that ADDS context
   is negative-ROI by construction on this bill (BUG-1338), which turns the ACE/sleep-time items from "nice" into the
   only two that pay for themselves.

**One feed correction owed to the previous entry in this file:** @code4AI was added to `feed.opml` as a SOURCE on
2026-11-07 and this talk is why — but see BUG-1337: the OPML is read by nothing in the tree, so "added as a source"
currently means "recorded as intended", not "ingested". The distinction is stated here rather than papered over.

---

## 2026-11-08 — TokenEconomizer (arXiv 2610.22732) CLASSIFIED (D-3038), AND THE ONE MECHANISM OF ITS THREE THAT IS A LIVE DEFECT IN THIS TREE (BUG-1354)

### A. The source, and why it is ONE source and not two

The owner handed over two URLs: `github.com/microsoft/TokenEconomizer` and `huggingface.co/papers/2610.22732`.
They are **the same work** — the HF page renders the arXiv HTML of the repo's own paper, "TokenEconomizer:
Experience-Driven Black-Box Cost Control for Coding Agents" (Li, Xu, Singh, Chen, Inala, Siska, Tamersoy, Yu,
Stoica, Galley, Gao — UC Berkeley + Microsoft Research + Microsoft Security), published **2026-10-19**, Apache 2.0.
Recorded once, not twice, because a duplicate source row is how a register inflates without adding information
(the same defect D-3376 found between `feed.opml` and `config/research_sources.yaml`).

**Its claim, at its own width** (D-3273 — no claim may exceed its instrument): 18.4–30.9% lower **mean token cost**
across five agent–model combinations on SWE-Bench tasks, cheaper in **all 30** repository × combination cells,
Pass@1 up in **4 of 5**; and 6.4–21.2% on sequential web development and security auditing. The instrument is
**billed tokens on frontier commercial agents** (Claude Code + Sonnet 5 / Opus 4.8, Codex + GPT-5.6 Terra / Sol,
Copilot CLI + Sonnet 5). Nothing else.

### B. The three mechanisms, and the one distinction that decides everything here

The controller is **external and black-box** — it never modifies the agent. It acts through three surfaces:

| mechanism | what the paper does | does it transfer to Maxwell OS? |
|---|---|---|
| **Micro-skills** | learns repo facts (a build step that must run first, the spelling of a working command, an env var a command needs) from repeated failures **and** from a model that reviews recent sessions every *k*=3 sessions; a fact is stated once **three sessions have confirmed it** and **dropped when later sessions contradict it** | **REFERENCE — the shape exists, the two disciplines do not.** This tree's equivalent is `governance/AGENT_RULES.md` + `CONTEXT_INDEX.md` + the session seed + handoffs. What it lacks is (i) a CONFIRMATION THRESHOLD and (ii) CONTRADICTION EVICTION. But **building a second eviction system would be two homes for one thing**: supersession is already the write model here (R-D410 + typed `supersedes:`, D-3373 §14). The paper is the argument *for* keeping that, not a reason to add a parallel curator. **Not adopted; no build.** |
| **Tool pruning** | every loaded tool definition is sent with **every** request; a tool unused over *p*=10 prompts across ≥*m*=2 sessions, or over *s*=5 sessions of any length, is left out — and can be recovered | **REFERENCE — already owned by `workflow-audit`.** The paper's measured numbers are the useful part: of 19 tools, **16 are never called and 3 account for 98% of all calls**. This harness exposed **23 tools** in the 2026-11-08 session snapshot. That is one measurement `workflow-audit` can take; it is not new machinery. **Not adopted as code.** |
| **Failure-loop intervention** | a guard that redirects **before** it terminates, on a repeated failure signature (the normalised first error line of a failing output), calibrated by a per-repo turn budget | **THIS IS A LIVE DEFECT IN THIS TREE — filed as BUG-1354.** See §C. |

### C. The finding that is not about the paper: our retry loop cannot tell "retry will help" from "retry cannot help"

Read the paper's own negative result first, because it is the part that stops a wrong fix:
> "45 trajectories repeat an earlier failure signature … **36 of the 50 successful runs also repeat a signature**,
> and more than half of the spend after a repetition falls in runs that go on to succeed. A guard must therefore
> separate persistent loops from recoverable ones … and **should redirect before it terminates**."

So **repetition is not failure.** The discriminator is not "did it happen again", it is "can another attempt change
the answer". Applied to `pipeline/stage2_extract.py:722-742`, the loop is:

```python
for attempt in range(S2_OMLX_RETRY + 1):
    try:
        result = call_llm(...)
        if result is not None:
            break
    except CircuitOpenError:
        raise
    except Exception:                       # <-- no log, no type, no message
        if attempt < S2_OMLX_RETRY:
            time.sleep(2)
            continue
if result is None:
    return []                               # caller counts this as a terminal failure (D2331 holds)
```

Two defects, one region:
1. **The last attempt's exception is DISCARDED** — nothing logs its type or message, so the run prints
   `❌ <cid>: LLM failed` and the cause is unrecoverable from the log. C16 ("an except clause must log AND raise")
   is violated in the narrow but real sense that the reason is lost. The failure is **counted**, so this is
   diagnosability, not silent loss — stated at that width deliberately.
2. **The retry cannot separate transient from deterministic.** At `temp=0.0` an identical prompt returns identical
   bytes, so a *deterministic* failure (rejected generation, schema refusal) is retried to the same end — and
   **BUG-609 already wrote this reasoning down**, but applied it only at the RUN level
   (`accept_conditional_within_tolerance`), never at the ATTEMPT level inside `_process_cluster`. Each wasted
   attempt costs a full local generation. Under C1 that is **$0 and therefore not a money cost — it is a TIME
   cost**, and on a bounded calendar runway time is the binding resource.

**Boundary stated so nobody over-reads it:** this is a MED, not a HIGH. The cluster is not lost, it is counted and
not marked processed, so it re-enters on resume (D-2403). What is lost is (i) the reason and (ii) the wall-clock.

### D. What is REFUSED from this paper, and why

1. **The micro-skills proposer that writes facts into the always-loaded prefix.** It is a model proposing knowledge
   with no owner gate, straight into the text every turn is measured against. D-3373's boundary — content and
   routing may improve, **the instrument may not** — plus the measured ACE risk already recorded above (a
   superseded rule in an append-only always-loaded file is *more* dangerous than a missing one) makes this a
   REFUSE, not a watch.
2. **The percentage, as a forecast for this box.** 18.4–30.9% is theirs, on SWE-Bench, on frontier models, against
   **billed** tokens. **Maxwell OS's pipeline is $0 marginal (C1)** — the pipeline pays no token bill at all, so a
   billing-optimiser is structurally inapplicable to it. The only layer here that bills is the **agent session and
   the delegation economy** (measured 2026-11-08: 8.04 USD spent this calendar month). That is where any future
   adoption would have to be measured, and it is not measured yet.
3. **Its population.** Five commercial agent–model combinations; this tree has one local generator family and one
   local R5 reviewer family (C-1). A technique whose precondition is five frontier agents on a rented harness does
   not transfer to a two-family local stack by analogy — it transfers by receipt, and there is none.

### E. Feed state after this sitting (measured, not asserted)

`feed.opml` was checked for the owner's five topic URLs. **One was present** (`cost-reduction`); **four were
absent**. Sized before added, per D-3161 + BUG-1337:

| topic | measured `total_count` 2026-11-08 | form |
|---|---|---|
| `cost-reduction` | 116 | already declared **as a feed** (page is mineable) |
| `agentic-coding` | 2,832 | added as a **RANKED QUERY** |
| `cost-optimization` | 3,016 | added as a **RANKED QUERY** |
| `ai-coding` | 8,694 | added as a **RANKED QUERY** |
| `agentic-ai` | 28,611 | added as a **RANKED QUERY** — census declared out of reach |

Four of five are **universes, not feeds**: a topic page lists 20 repos, which on `agentic-ai` is **0.07%** of the
topic. They are recorded as ranked queries with their counts in the title, and `feed.opml` re-verified to PARSE
after the edit (D-3379 found it non-parsing once; 121 outlines, 73 with `xmlUrl`, 0 duplicate URLs).

**And the standing caveat applies unchanged (BUG-1337): nothing in the tree reads `feed.opml`.** Adding four rows
to it makes the register more complete and makes **nothing** more measured. The file is a declared source map with
no consumer; this sitting adds four honest rows to it and does not pretend that is ingestion.
## 2026-11-10 — RETIRED: the gemma-4-12B 4-bit reviewer-quant row (BUG-1379, D-3426), and what it was actually carrying

THE ROW. `config/hardware_profile.yaml#candidates` carried `lmstudio-community--gemma-4-12B-it-MLX-4bit` with
`roles: []` and the justification "THE OPEN REVIEWER-QUANT TEST … MEASURED 2026-10-27 it PASSED the r5_review gate at
accuracy 0.7083 with false_approve 0.0000 over 24 items … the id is the one THE ENGINE SERVES". Retired here, and
these are the numbers it carried, kept where a number belongs once its subject has left the box (D-3268's precedent).

THE THREE AXES (the same three the refusal register in `config/engine.yaml` keeps, stated rather than assumed):
  * LOCAL BYTES — ABSENT. `GET /v1/models` registers 15 ids and serves neither form. `~/.cache/huggingface/hub`
    holds `models--lmstudio-community--gemma-4-12B-it-MLX-8bit` as a **12 KB shell** (blobs 8 K, snapshots 0 B) and
    `models--lmstudio-community--gemma-4-12B-it-MLX-4bit` as a `.locks` stub with no repo directory at all.
    `~/.omlx/models` holds no gemma-4-12B. The 6,773.4 MB the 2026-10-27 census classified as ORPHAN is GONE.
  * UPSTREAM — fetchable. Both the 4-bit and 8-bit repos exist on the hub, so the row's own `source_repo_id`
    resolves to a real subject; the local copy is what vanished, not the model.
  * ENGINE SUPPORT — unknown for the 4-bit MLX form: it has never been probed on THIS build, so no
    `ARCH_UNSUPPORTED` claim is made here (the refusal register's `probe:` field exists precisely to stop a
    verdict being invented for an artifact nobody fetched).

THE EVIDENCE, AUDITED — AND IT DOES NOT SURVIVE. `governance/r5_review_gate_bench.jsonl` names this id twice:
  1. `2026-10-27T13:21:59` — accuracy 0.7083, false_approve 0.0000, n=24, **unparsed 1**, and `gate: null`,
     `suite: null`, `fixture: null`. A row with no GATE identity and no FIXTURE identity is the class BUG-1245
     records: it cannot be joined to the instrument that produced it, so it cannot be re-taken and it cannot be
     compared to a row that carries its identity.
  2. `2026-11-06T18:55:18` — gate `r5_review`, suite `reviewing_verdict`, fixture `r5_reviewer_fixture`,
     **accuracy 0.0 over n=0**. An empty cell, not a reading: nothing was graded, so 0.0 is the arithmetic of a
     zero denominator and not a refusal of anything.
So "the open reviewer-quant test" rested on ONE unidentified row. That is a claim, not a measurement (D-3273), and
it is the reason the row could not be renewed: the instrument that produced it cannot be re-run against bytes that
are not here.

WHAT IT WAS ACTUALLY CARRYING, AND WHERE THAT LIVES NOW. The question was not "should this quant be seated" — it was
"should the verifier seat have a SECOND candidate at all". That question is owned, by name and with a protocol:
  * `T-362` — grow the REJECT-gold population until the bench can resolve a one-item difference. Its stated order of
    operations is the reason no download was spent here: "a new family's marginal value is capped by the
    INSTRUMENT, not by the family".
  * `T-363` / `T-371` — the owner's word on the second verifier, with the candidates NAMED (`download devstral`,
    `download seed`, `hold`) and the pass criterion declared BEFORE the first call (margin ≥ 0.15,
    false_approve ≤ 0.10, false_reject ≤ 0.25).
A candidate row promising the same seat through an unnamed quant, with no protocol and no price, is a competing
path to a decision the tree has already declared — future tax, not insurance. That is why the exit chosen was the
retirement and not a download.

IF THE REDUNDANCY IS EVER WANTED, HERE IS ITS PRICE (measured today, so the next reader does not re-derive it):
one fetch of a ~6.8 GB MLX 4-bit through the acquisition lane (`config/acquisition.yaml`, behind a disk pre-check:
201.2 GB free here), one r5_review run on the IDENTIFIED fixture, and one `served_ctx` declaration. No standing
residency cost: a reviewer is loaded instead of the incumbent, not beside it. The comparison it would have to win is
against the incumbent's measured 0.9167 accuracy / 0.0000 false_approve, not against the 0.7083 this row quoted.


---

# 2026-11-13 — TEN LINKED TALKS, TRANSCRIBED AND READ IN FULL (10/10, temp/yt/transcripts/)

**PROVENANCE OF THIS SECTION.** The transcripts were captured with the **YouTube Transcript
extension** (`mcp-youtube-transcript`, id `youtubetranscript`, declared in
`~/.config/goose/config.yaml`) — not by downloading video and not by a browser. 169 KB across the
ten. Every quotation below is verbatim from those files. Peer-reviewed anchors were fetched and
confirmed on 2026-11-13 (arXiv abstract pages and the GitHub repo), so they are citations, not
recollections.

**WHAT THE TEN ARE, HONESTLY.** Six are evaluation talks (AyzLIRBuUN8, 0cBJ4X1LS1A, GatM9XV0gOw,
ZwtjpqEqdXo, 31GUkCBD-Uc, wIPr9GmLRaQ); one is model/skill co-evolution (fYrN5z8TTfQ); one is a
supply-chain threat model (YwonyNc8C5E); one is a 2-minute graph-DB demo (FeAysJe6FGA); and
**u5smHqCKYNQ is a Java `ThreadPoolExecutor` tutorial**, not an agentic talk — recorded here so
nobody re-derives that.

---

## ADOPTED — 2026-11-13

### R-16 · pass^k as the reliability metric · ADOPTED SAME DAY
**Source.** τ-bench, arXiv:**2406.12045** (verified 2026-11-13): "We also propose a new metric
(pass^k) to evaluate the reliability of agent behavior over multiple trials … even
state-of-the-art function calling agents (like gpt-4o) … are quite inconsistent (pass^8 <25% in
retail)."
**Why this box needs it.** Maxwell OS had **no pass^k anywhere**, and the width sweep produced
exactly this signal without a name for it: serial 2/2 byte-identical, width 3 **0/6**. A single-shot
κ is a pass^1 that cannot see instability.
**Where it landed.** `scripts/s2_quality_gate.py` + `config/s2_quality_gate.yaml#pass_k`
(`--checkpoint` repeated k times → `pass_k` = fraction of clusters whose ontology-bearing projection
is identical in ALL k runs; a cluster missing from a run counts AGAINST, never as an exclusion).
**First live reading.** 8,401-record incumbent, twice: `pass^k = 1.0` (instrument works; not a
determinism claim until two INDEPENDENT runs exist).

### R-17 · deterministic scorer before judge · ADOPTED (already our direction, now sourced)
**Source.** Google, 0cBJ4X1LS1A: "we try and use deterministic scores wherever possible. We really
don't want results to change just because the underlying model grading the evaluations changed."
**Where it already lives.** D-2767/D-2782 (κ vs owner gold), BUG-260, BUG-1439/D-3460. This quote is
the external statement of the rule those decisions fought over — cite it instead of re-arguing it.

### R-22 · model-artifact and tool-surface hardening · ADOPTED AS A TASK (no download)
**Source.** YwonyNc8C5E: "The scanner fails because the malware is the logic. The malware is not the
syntax." Three named mechanisms — WASM tokenizer payloads inside **GGUF** files, **MCP chaining**
(benign tools composed into an exfiltration path), and **unified-memory VRAM scraping** on Apple
Silicon.
**Maxwell exposure, checked against this repo's shape.** oMLX is **MLX/safetensors, not GGUF**, so
the tokenizer-exec path is not directly available — say so rather than inflate it. What IS true:
`.env` sits **inside the agent's working directory**; the shell tool has network; weights come from
third-party `mlx-community` repos; the engine is already loopback-only (`127.0.0.1:11435`) ✓.
**Proposed five (the talk's own playbook):** loopback only ✓ · update the runner · **official weights
only** · **secrets out of the agent working dir** · **split powers so the command-runner has no
network**. Not yet implemented; it is a 1-hour task, and it is the only row here that can lose data.

---

## REGISTERED — candidates, not adopted

### R-18 · EvalBench (Google, open source) · P2 · REGISTER
`github.com/GoogleCloudPlatform/evalbench` (verified 2026-11-13: "a framework for evaluating AI
agents … runs real agents"). The talk's own artifact, and the only one of the ten that shipped code.
**Why not adopt now:** it grades **tool-call trajectories and user simulation** (CUJ turns, reset to a
clean stage). S2/S4 emit JSONL, not trajectories — there is nothing for it to drive yet. **Trigger to
revisit:** the day any Maxwell stage is graded on tool paths (the agent layer), not on output bytes.

### R-19 · NVIDIA nat eval / NeMo evaluator · P2 · REGISTER
ZwtjpqEqdXo. Concrete properties worth copying if the instrument grows: **`reps`** (repeat a run to
see variation — the same idea as pass^k, as a flag) and **custom evaluators by decorator** returning
`(score, reasoning)`, plus **17 built-in benchmarks behind one registry**.
**Why not adopt now:** it is a benchmark *runner* around an LLM judge; our gate is deterministic and
cheap, and the judge is the last resort, not the first.

### R-20 · Omnigraph · P3 · REGISTER (validates an OPEN item)
FeAysJe6FGA: "When an agent gets a field wrong, the write is refused. Nothing changes and the error
tells the agent what to fix." Ontology as a typed schema, per-agent branches, PR-style review/merge,
commits, hybrid keyword+vector+graph query, open format on your own bucket.
**Why it matters here:** that is exactly the D-3460(a) guard implemented on 2026-11-13 (refuse the
write, name the field), and it is the intent of the **still-OPEN pySHACL wiring (D-2816/BUG-641)** —
`config/taxonomy_shacl.ttl` exists and no writer validates against it. **Why not adopt:** replacing
S6's SQLite+Parquet+sqlite-vec store is a migration, and the demo carries no numbers ("a hundred
agents", no benchmark). The transferable idea costs nothing; the migration does not.

### R-24 · Skill-Duet / on-policy distillation · WATCH · lane stays closed
fYrN5z8TTfQ, and its peer-reviewed form arXiv:**2306.13649** "On-Policy Distillation of Language
Models: Learning from Self-Generated Mistakes" (verified 2026-11-13).
**The measured finding worth keeping:** static skills DECAY — "by the end of the training having those
same tips on the prompt here in your context window … actually made the model perform worse than
having no tips, no skills at all." Reported table: vanilla 37 / GRPO 86 / Seed 96 / Skill-Duet 98.5.
**Why the lane stays closed:** it needs an RL loop, an external 27B analyzer, 8 trajectories/task and
training compute — none of which this box has. **The one cheap thing to steal:** **skill retirement**
and **skill ablation**. Google's version is explicit (0cBJ4X1LS1A): "same model, same user journeys,
same harness, once with skill on and once without, compare goal completion rate and token cost." No
Maxwell skill has ever been ablated; a skill that cannot show a delta in tokens or goal completion is
prose we pay for on every turn.

### R-21 · closed-loop auto-tuning · REFUSED
31GUkCBD-Uc ("no human in the loop"; auto-tuning against human-labelled golden data; guardrail metric
**recall** — "we don't want any bad image to slip through"). Refused for a measured reason, not a
temperamental one: the loop is only as good as its golden set, and the depth panel's own human α is
**0.408** (146 units, below the 0.667 reporting floor, BUG-1439). **Auto-tuning against a golden set
our own raters cannot agree on would automate disagreement.** The grading RULE is adopted instead:
for a coverage axis, the guardrail is **recall**, not precision — D-3460(c) already ranks discipline
coverage above depth for the same reason.

### R-23 · "harness vs skill" as a binary · REFUSED, replaced
wIPr9GmLRaQ is the load-bearing talk and it refuses my earlier framing: "the distinction between
these two things is like unhelpful. In fact, I think the word harness is like starting to lose its
value as something that means anything precise." The axis it actually argues is **bounded capability
+ its own eval**, with the blast-radius argument ("It will just say: No, I can't do that. I literally
don't have the tools to do that" vs a skill agent shutting down production "as a preventive measure")
and the evaluability argument ("You can eval that exact business process so much easier").
**Adopted as the repo's rule:** anything that WRITES ONTOLOGY is a harness (declared inputs, fixed
tool surface, output schema, deterministic checker, receipt); a skill is prose guidance and has no
failure surface. **Two of its claims are adopted as warnings, not plans:** its historic analogy —
"for about 30 years after the induction motor, we just kept doing the same thing … that's very much
like upgrading the model in the middle of all your skills" — is a description of what a model swap
without a quality gate IS; and its governance answer ("you should have your own evals, non-public
benchmarks … you actually shouldn't care about the upgrade until the model's deprecated") is
D-2767/D-2782 already in force.
**Evidentiary weight, stated so it is not over-read:** it is a vendor talk with "forward-looking
statements", a spec that does not exist yet, and **no falsifiable numbers**. It is cited for its
*arguments*, never as evidence that a design works.

### R-25 · ThreadPoolExecutor semantics · NOTE (and one open question)
u5smHqCKYNQ: core pool → bounded queue → max pool → **RejectedExecutionHandler** (AbortPolicy
default; CallerRunsPolicy available); `newFixedThreadPool` uses an **unbounded** `LinkedBlockingQueue`
(so max pool "never came into the picture").
**Why it is here:** S2 runs `ThreadPoolExecutor(max_workers=1)` (D-3459) and BUG-224 is a WEDGE class.
An unbounded submission path with no rejection policy is exactly the shape that turns backpressure
into a hang. **Status: unverified hypothesis.** The check is one read of `pipeline/stage2_extract.py`
around line 1051 (bounded queue? rejection handler? backpressure?) and it is queued, not claimed.

---

## THE PEER-REVIEWED ANCHOR THIS SECTION ADDS (all fetched 2026-11-13)

| # | work | why it is cited here |
|---|------|---------------------|
| 1 | **τ-bench**, arXiv:2406.12045 | pass^k — the metric R-16 adopts; the measured "pass^8 <25% in retail" |
| 2 | **Judging LLM-as-a-Judge with MT-Bench and Chatbot Arena**, arXiv:2306.05685 | the judge is a measuring instrument with known biases (position, verbosity); it is why a judge-derived κ must be calibrated against human labels (BUG-260/BUG-1439) before it gates anything |
| 3 | **On-Policy Distillation of Language Models**, arXiv:2306.13649 | the correct name for the fYrN5z8TTfQ lane; the reason "distil the teacher" is a later step, not a fix |
| 4 | **GoogleCloudPlatform/evalbench** (GitHub) | the only shipped artifact among the ten talks; R-18's trigger |

## WHAT THIS SECTION DOES NOT CLAIM
No new model was downloaded and none is proposed: the ten talks contain **zero** evidence about which
local model classifies better, and the box-measured physics (throughput ≤ memory-bandwidth ÷
model-bytes; only ~3B-active MoE 4-bit is competitive) is unchanged. There is also no claim that any
of these techniques improves S4 classification quality — that question has exactly one instrument in
this repository (D-2767/D-2782 κ vs owner gold), and it is not in any of these videos.

---

## 2026-11-13 — oMLX 0.8.0rc1 + goose 1.57→1.59 + the @Defi_Warhol repo thread, CLASSIFIED (D-3038), AND THE ONE SETTING THAT OUTWEIGHS ALL OF THEM

**Scope the owner asked for.** Two toolchain upgrades ("I updated omlx and goose to their newest version —
do any new features improve S2, S4, the scaffolding, the knowledge layer, the pipeline or orchestration?"),
and a list of fifteen fast-growing repos to classify as adopt / reference / refuse.

**What was actually verified, and how.**
- oMLX **0.8.0rc1, build 3731** (`/Applications/oMLX.app/Contents/Info.plist`). **This IS the newest**:
  the release was cut 12 Nov and 0.7.3 is the stable line (github.com/jundot/omlx/releases, fetched).
- goose **1.57.0**, binary dated **2026-10-28**. The newest is **1.59.0**. **THE UPDATE DID NOT LAND** —
  see the manual step at the foot.
- The X thread is **not fetchable by the autonomous fetcher** (`x.com/robots.txt` disallows it). Retrieved
  through `r.jina.ai` instead, which returns only the **head tweet, truncated at item 10 of 15**. Items
  11-15 are in the thread continuation and were **NOT retrievable**. Ten classified, five unretrieved.

### A. THE oMLX UPGRADE: its headline feature is not the one that matters here

**Headline: the Prefill Accelerator** (a second Mac, a DGX Spark or an NVIDIA PC computes the first layers
of each prompt chunk while the Mac decodes and keeps the KV cache; the release quotes +98% to +434%
prefill tok/s on 64K prompts over 2.5 GbE). Genuinely large, and **it targets exactly the cost this window
just measured** — with the KV cache off, prefill is what you pay for (below). REGISTERED as **R-23**;
the trigger is a second machine, not a decision.

**`seed` in `ChatCompletionRequest`** — supported by the engine, **never sent by this repo**. It looked like
a free reproducibility fix. **MEASURED 2026-11-13 and CLOSED**: `temp/probe_seed_det.py` sent the same plan
twice, with and without a fixed seed — 5/5 identical in **both** arms, i.e. **the seed changes nothing**,
so the drift was never the sampler. Recording this as a refusal is the point: the hunch is now a measurement
and cannot be revived by the next reader.

**The KV/prefix cache (`cache.enabled`, `hot_cache_only`, `preserve_mid_system_cache`, `gdn_ssd_split_enabled`,
`initial_cache_blocks`, 8 GB hot / 40 GB SSD) — MEASURED to change the decoded tokens, and this is the finding
that outranks every repo and every other feature in this sweep.** The same prompt returned **2,784 chars with
the cache on and 2,574 with it off**, and the four-arm pipeline control went from `pass_k_text 0.0526`
(the old default) to **1.0000** under `preserve_mid_system_cache: false` — at **14.9 s/cluster against 17.3**,
i.e. the reproducible arm is also the fastest. D-3465 records the measurement, declares the setting in
`config/engine.yaml#engine.decode_policy`, and asserts it at the first OMLX call of every process
(`pipeline/omlx_call.py`), so this is now a RAIL and not a research note. Everything else in this section is a
candidate; that one was a live defect.

**Per-model settings as first-class objects** — `/admin/api/models/{id}/settings`, `/settings/optimal`,
`/settings/recipe`, `/profiles`, `/generation_config`. **REGISTER (R-24):** if a *server-side* setting moves
the output by 7.5% in length, then `gen_model` alone is no longer a complete provenance stamp — R14 records
the model and the commit but **not the decode context**. Trigger to act: the next `schema_version` bump,
when a stamp field can be added once for everything.

**`moe-offload-fit` and `import-mtplx`** — MTP import exists, so the queued
`Qwen3.6-35B-A3B-oQ4e-mtp` A/B is mechanically possible. It was blocked by a real reason (S2 had no
falsifiable bar), and that reason is **now gone**: the S2 gate reads `pass_k_text 1.0` on a clean setting,
so a model swap can finally be scored instead of argued. REGISTER (R-26), not adopt — a model change is a
generation-wide decision and must clear both the gate and the pass^k.

**`/v1/web/search`, `/v1/web/fetch`, `/v1/mcp/{tools,servers,execute}`** — the inference server can now
reach the network and proxy tools. **REFUSE to use, and record the shape**: R-22's rule is "split powers so
the command-runner has no network"; the identical argument now applies to the **inference** server. It is
loopback-only and unconfigured today ✓, so nothing is exposed — but this is one settings screen away from
being an egress path that no rail in this tree inspects. Note added to the R-22 task, not a new task.

**Scheduler knobs that are still unmeasured**: `chunked_prefill: false`, `burst_decode_mode: balanced`,
`decode_fairness`, `max_concurrent_requests: 6`. REGISTER only — the batching measurement that exists
(BUG-1438) is contaminated by the cache finding above and has to be re-read before any of these is tuned.

### B. THE goose UPGRADE: 1.57.0 installed, 1.59.0 released

Relevant to this tree, in order of value:
- **Stop / approval / tool hooks for the agent runtime (v1.59, GDK)** — REGISTER. Hooks are the missing
  half of the rails: the commit gate guards the *repository*, a tool hook guards the *agent*. Nothing in
  this tree enforces anything at the tool-call boundary today.
- **Resume a completed delegate with a follow-up (v1.59)** — already in this session's tool surface and
  directly on the standing rule "delegate to the most reliable capable local LLMs": a delegate that returns
  a near-miss can now be corrected instead of re-run from scratch.
- **Minimal deferred MCP tools (v1.59)** and **context window report (v1.58)** — token-cost reductions on
  the agent layer (C28). REGISTER.
- **`goose review`** — REFUSE as an R5 reviewer: it reviews the current diff with the session's own model,
  i.e. the same family and no verdict rule. `scripts/r5_review_gate.py` is the instrument of record and the
  reason is BUG-1106/D-3352, unchanged.
- **`goose schedule`** — already the shape this repo uses for unattended runs; nothing to add.

**MANUAL STEP (owner, ~1 minute).** The installed CLI is 1.57.0 and the binary is from 2026-10-28, so the
update did not land:
1. `goose update` (or reinstall from the release page if the subcommand refuses).
2. `goose --version` must print **1.59.0**.
3. Restart any running goose session, since the tool surface changes at process start.

### C. THE FIFTEEN REPOS — ten retrieved and classified, five unretrieved

| # | repo | what it is | verdict | why |
|---|---|---|---|---|
| 1 | morluto/rea | inspect binaries/apps with AI agents | **REFUSE** | reverse engineering; no Maxwell surface |
| 2 | storytold/craft-anything | "understand existing software, build your own version" | **REFUSE** | a re-implementation generator; the opposite of an audited single source |
| 3 | meta/astryx | agent-ready design system | **REFUSE** | UI layer, none here |
| 4 | pingdotgg/t3code | drive Claude Code / Codex from a phone | **REFUSE** | C3 sovereignty, C2 no vendor lock-in; also a remote-control surface |
| 5 | cloudflare/security-audit-skill | multi-stage security review with coding agents | **REFERENCE** | the *stage* structure is the shape of R-22's five tasks; borrow the pattern, not the code |
| 6 | milind-soni/OpenMausBot | bots with a VM they operate | **REFUSE, loudly** | an agent with a VM and network is the exact exfiltration shape R-22 names |
| 7 | stablyai/orca | several coding agents in one workspace | **REFUSE for now** | a second orchestrator beside goose = an orchestration fork; delegate+resume covers it |
| 8 | pbakaus/impeccable | review/improve interfaces | **REFUSE** | UI |
| 9 | vercel-labs/agent-browser | browser automation for agents | **REFUSE** | puppeteer already present; and it is egress |
| 10 | blader/humanizer | strip AI-writing tells | **REGISTER (R-25)** | see below — the one repo on the list that touches the mission |
| 11-15 | — | — | **UNRETRIEVED** | the head tweet truncates at 10/15; the rest is in the thread continuation |

**R-25 (REGISTERED, with a first step that costs nothing).** S2's prose is the object S5's NLI adjudicates,
and **AI-writing tells in that prose are invisible to every gate this repo has**: `pass_k_labels` does not
read prose, `required_field_share` only counts presence, `min_text_chars` only counts length. A deterministic
tell-scorer (a declared phrase/pattern set, no model) is a WARN row in `scripts/s2_review_sample.py`, which
already has a WARN channel that does not gate. **Trigger to promote it into a bar:** a measurement showing the
tell rate discriminates two known-different corpora (a synthetic slop set vs the S2 probe records).

### WHAT THIS SECTION DOES NOT CLAIM
- It does not claim any of the ten repos is *bad*. It claims each was read against this tree's actual
  surfaces and given a reason either way (D-3038) — and that "not adoptable" is not the same as "not good".
- It does not claim the oMLX feature list is complete: the sweep read the release notes, the live
  `/openapi.json` of the running engine, and `~/.omlx/settings.json`. GUI-only features are not visible there.
- It does not claim items 11-15 were evaluated. They were not retrieved, and inventing a classification for
  them would be the failure mode this register exists to prevent.
## 2026-11-15 — R-33..R-37 · THE HARNESS, SECURITY, MEMORY AND RUNTIME POPULATIONS, AND THE ONE RULE THEY SHARED

The owner named four populations and one system, and asked what is worth taking. Measured 2026-11-15 with
`api.github.com/search/repositories?q=topic:<t>&per_page=1` and, where a system was tested, against OUR OWN
artefacts. The full argument lives in `governance/MARKET_RESEARCH_20261115_EXTERNAL_SYSTEMS.md`; this table is the
register entry, because the register exists so a rejected project cannot be re-proposed from memory (D-3038).

| # | candidate | what it would buy | class | reason (recorded) |
|---|---|---|---|---|
| **R-33** | **Memorilla** — `snap-stanford/memorilla`, arXiv:2610.21375v3, HF `memorilla`, Apache-2.0: 16 query-dependent "memory tokens" for a FROZEN LLM, documents encoded once, retrieval learned into the input embedding space | a fixed-size memory budget over an unbounded collection, at 27x lower answering latency (CLAIMED) | **REJECT (measured on our own reproduction)** | MEASURED 2026-11-13 by `andrisgauracs/memorilla-demos` (1x H100 PCIe 80 GB, 4-10 questions per demo): **1/8** on a 72K-token book against full context's **5/8** and RAG's 4/8; **0/4** on a buried clue while inventing facts ("Sir Charles Barrymore is the escaped convict"; a character from another Holmes story). Its own diagnostic: one vector per document keeps the GIST, not the details. The 27x is priced on the ANSWERING segment - end to end at 512 documents it is **19.43 s vs 3.31 s = 6x**, and the embedding pass that erases the rest grows linearly. It cannot run on this box at all (vLLM 0.9.1 V0 + `enable_prompt_embeds`, 80 GB CUDA), so adoption breaks C1 and C2 in one move. **The category error is the verdict**: S5 owes a claim-to-SPAN certification with a source hash (D2376/R5), and a GIST instrument cannot pay a DETAIL obligation |
| **R-34** | **llama.cpp / any GGUF runtime** as a third engine | a quality-free speed multiplier | **REJECT (measured)** | MEASURED 2026-11-15: **zero `.gguf` over 100 MB exist on this machine** - llama.cpp cannot serve a single MLX checkpoint the pipeline runs, so it is a SECOND WEIGHT FORMAT (second quant fleet, second tokenizer parity, second "which build produced this output"), not a speed dial. The runtime question was already priced: D-3279 measured rapid-mlx vs omlx at 262/212 tok-s (small) and 157/158 (long), every delta inside +-3.4% against a 3.6% within-arm spread. The floor is unified-memory bandwidth, not the runtime. Kept as a FEED (`llama-cpp`, 5,621 repos); the arm can be drawn in an afternoon by `scripts/engine_ab.py` if a GGUF is ever adopted for a reason of its own |
| **R-35** | **`Niko1221/Strata`** (44,421 stars, C++, MIT, pushed 2026-11-12, macOS arm64 builds, OpenAI/Anthropic-compatible local server) | **a model larger than unified memory, streamed from SSD** - a capability this OS does not have - plus a one-click installer | **REFERENCE (capability note)** | Its own hardware table: **19-21 tok-s decode** on a 128 GB Strix Halo and **87 tok/s prefill at 4K**, against this box's measured ~250/~33 on a 30B-A3B at 4-bit - so it buys a BIGGER MODEL, not a faster pipeline, and it buys it at **IQ2/IQ3 (2-3 bits)**, which the accuracy rail cannot accept for the generator seat. The technique is the only part worth carrying: if the deep tier ever needs a model that will not fit in 64 GB, SSD streaming is how, PRICED AS A QUALITY TRADE and not as a speed one |
| **R-36** | **`alibaba/open-code-review`** (51,807 stars, Go, Apache-2.0, pushed 2026-11-15): "hybrid architecture code review: deterministic pipelines + LLM Agent, line-level comments, built-in multi-language ruleset" | a cross-check of the R5 architecture at industrial scale | **REFERENCE** | It is the SAME SPLIT this repository's R5 rail already uses - deterministic checks decide what they can, a cross-family model reviews the residue, the output is line-level - reached independently at Alibaba scale. Worth exactly what convergent evidence is worth: it says the split is not idiosyncratic. NOT an adoption: R5's verdicts certify against OUR receipts, and importing a ruleset would import a second authority for "is this change safe" |
| **R-37** | **`gepa-ai/gepa`** (7,435 stars, MIT): reflective optimisation of prompts, code and pipelines | a generic optimiser for the S4 prompts | **REFERENCE** | It asks the same question as the existing `scripts/benchmark_s4_*` A/Bs, generically. It does not displace them: a generic optimiser has no access to this pipeline's objective (convergent frequency under a verification floor), and optimising against a proxy is how a generator drifts off the mission |
| **R-48** | **`huggingface/Alibaba-Aone/aacr-bench`**: real-PR diffs (C++/Python/…) with HUMAN-labelled review comments — each row carries the file, the side, the line span, a defect/refactor/performance class, the granularity (file or diff level), and WHICH model produced the comment | a **sealed known-answer control for a code-reviewer instrument** — exactly what D-400 demands before an instrument may decide | **REFERENCE (calibration candidate, not adopted)** | It answers a DIFFERENT question than the one this repository asks. R5 is a GATE: its verdict is certified against our own receipts (the reviewed INDEX, the file hash, the rails), not measured as a classifier against someone else's labels. aacr-bench would measure reviewer precision on OTHER projects' diffs, while every failure this repo actually had is project-specific — namespace capture (BUG-875), a config default shadowed twice (C12), a census that overstated its instrument (D-3273). The domain shift makes a good score uninformative and a bad score ambiguous. **Condition that would flip it:** a SEAT BAKE-OFF between two local reviewer models, or a need to justify R5's precision to a third party — then run both seats over the same N PRs, score line-level precision/recall against the human labels, and require the winner to beat the seated model by MORE than the within-arm spread (the D-3279 rule). It is also the evidence half of the programme whose tool half is R-36 (both Aone), which is why the pair is recorded together |
| — | `huggingface/safeagents` (218 stars) | constrained agent execution | **already dispositioned** | D-3511: two axioms adopted, nothing wired as a gate, no new failure domain in the serving path. Re-reading it on 2026-11-15 changes nothing |
| — | the six topic populations | feed coverage | **feeds, sized before added** | `harness-ai` **244** (exhaustive-eligible), `harness` **2,829**, `security` **72,990**, `llm-security` **5,635**, `llm-memory` **735** (exhaustive-eligible), `llama-cpp` **5,621**. `security` is the WRONG population for this system (a page is 0.027% of the topic and the posture is not CVE-hunting); `llm-security` is the right one and it escalated into **T-425** - the reviewer is handed a staged diff as untrusted input with nothing marking it as DATA, which is a gate that can be talked into an APPROVE |

**THE RULE THE FOUR ROWS SHARED, recorded here because it is the reusable part.** Three of them quote an advantage
on the CHEAPEST SEGMENT of a path: Memorilla quotes answering and not embedding; rapid-mlx quoted a serving layer
that measures at parity; Strata quotes model class and not decode. D-3161 already demands a DEVICE-matched receipt;
the path-matched extension (an advantage is a property of the WHOLE path, and a claim measured on the vendor's own
distribution is not a measurement on ours) is stated with its three measurements in the memo and is deliberately
NOT minted as a decision - mint CLAUSE 2 (BUG-550) requires a record to own a bug and CLAUSE 5 allows one owner per
bug, so inventing a bug to give the rule a house is the cloned-record shape BUG-550 exists to refuse.

**2026-11-15 - R-38: "All Code Is Slop (Except Mine)", Lauren Tan (SpaceXSI Grok Bot), AI Engineer, 2026-11-14
(18 min, transcript read in full).** One talk, and it is the FIRST external source this round whose thesis is
STRUCTURALLY the same as this repo's: *trust is bought by making corrections deterministic, not by writing more
rules*. Dispositions below, each against a named resident of this repository rather than against plausibility.

| id | the claim in the talk | where it lands here | disposition |
|---|---|---|---|
| **R-38a** | The inverted trust pyramid: code/architecture and lint/types first, then runtime+formal verification, prose (rules, AGENTS.md) LAST and thin | `CONSTITUTION.md` iron rules, the rail registry, `preflight_commit.py`, the authoring validators (`--validate`, the new `--close/--amend/--reclass` previews), 44+ selftest controls | **ALREADY PRESENT, and this repo is further along than the talk's own advice**: the boundary is 8 executable rails and `goose`'s own rules file was SHRUNK to a pointer (`AGENTS.md` -> `governance/AGENT_RULES.md`, BUG-1176) precisely because prose was the worst-performing layer |
| **R-38b** | "Whenever you correct your agent, turn it into a deterministic check instead of another line in your rules" | the 2026-11-15 sitting converted three boundary refusals into controls by hand (T-421's 5, T-428's 5) and the pattern is real - but the CONVERSION was never an obligation, and a correction could silently fall back to prose | **ADOPT - minted as D-3518**, with the missing half: a correction that CANNOT be mechanised must be DECLARED as such with the instrument it would need, so the prose route stops being the quiet default |
| **R-38c** | "Ban what requires nuance" (`useEffect` banned in product code): categorical elimination instead of review | `writer_census` shrink-only pins, D-3516 (restamping REFUSED), D-3514 (no remedy may consume its own route), `check_revoked_references` (a tombstoned token is refused in live code) | **ALREADY PRESENT as instances, never as a DEFAULT** - D-3518 makes "what would make this class impossible?" the first question and a gate the second |
| **R-38d** | "Ban 99% of comments: they go stale, nobody reads them, and they are where an agent writes its justification for not doing the right thing" | this repo is comment-dense BY DESIGN - the comments carry measurements, refusals and decision ids, and `check_revoked_references` already states the binding doctrine: *"a docstring is archaeology and is NOT a reference; a comment is invisible to the AST and is NOT a reference"* | **REJECT AS STATED, ADOPT THE RULE UNDERNEATH IT.** Blindly applying this would delete the drift-defence: what makes this repo anti-slop is that prose is QUARANTINED (non-binding) and the binding lives in code. The transferable rule - *a comment may never carry a CONTROL that nothing runs* - is already BUG-492. The residual risk is real and is what R-38e attacks |
| **R-38e** | comments/markdown as an escape hatch: they are unenforceable, so a "rule" written there is trusted for nothing | code cites `D-xxxx`/`BUG-xxxx` in thousands of comments and docstrings, and **no rail resolves those citations** (`check_revoked_references` resolves revoked TOKENS, `check_decision_membership` resolves ids NAMED IN DECISION-LOG - neither reads code) | **ADOPT - filed as T-431**: a dead decision id cited in live code is fabricated authority, and it is mechanically checkable |
| **R-38f** | "Feature map" - a shared vocabulary of the app's features so an agent does not guess at "the thingy in the left sidebar" | `governance/CONTEXT_INDEX.md` (recall map), `just --list`, `agent/session_seed.yaml`, `governance/folder_protocol.md` | **ALREADY PRESENT** - same function, different name |
| **R-38g** | Reusable custom CLIs inside skills: agents drive the same instrument every time, which cuts tokens and is testable | `just` recipes, `scripts/*.py` with `--selftest`, `preflight_commit.py` | **ALREADY PRESENT** - and this repo adds the property the talk does not claim: the instruments are BOUND by a control count |
| **R-38h** | Verification is where the tokens go (70% of daily tokens); "spend tokens on verification" | the R5 journal now states `prompt_tokens` per draw (BUG-1502), so a review-vs-generation ratio is finally computable | **REFERENCE** - the ratio is computable but has never been computed; computing it is worth one line in a later round, not a register entry |
| **R-38i** | Formal verification (TLA+ model checking of multi-device flows, Lean for algorithms) found real bugs; "another layer, not a silver bullet" | nothing equivalent here; the nearest resident is the decision/bug/supersession GRAPH checks (`check_supersession_graph`, `check_decision_membership`) which are graph-invariant checks, not model checking | **REFERENCE** - and the honest boundary: Maxwell OS's subject is CORPUS CLAIMS, whose properties are not the properties TLA+ checks. A model checker for "no claim survives without a join" would be an invariant check, which this repo already does by rail |
| **R-38j** | 11,000 PRs/month with a ~0.5% revert rate; the precondition for auto-merge was a codebase good enough that PRs are good by default | no auto-merge here, and the commit boundary is 8 rails + an R5 verdict + a receipt; the METRIC has no analogue because nothing records which landing a later bug came from (lineage is T-418) | **REFERENCE, PRECONDITION NAMED**: the talk's own thesis is that auto-merge is a CONSEQUENCE of the foundations, never a starting point - which is exactly why this repo's rails exist and why "let agents merge their own work" is not adoptable before lineage lands |

**WHAT THE TALK CHANGES ABOUT THIS REPO, in one line.** It supplies the missing OBLIGATION, not a missing mechanism:
this repository already builds the pyramid, but it never required that a correction END UP at the bottom of it.
D-3518 makes that a rule; T-431 and T-432 are the two places where prose is currently doing binding work.

**CORRECTION to R-38b, same day (2026-11-15), and it is a small demonstration of the rule it corrects.** The row above
says the conversion obligation was "minted as D-3518". It was NOT, and the mint refused correctly:
`scripts/recompute_decision_summary.py --mint` returns FAIL-CLOSED on a record that names no `bugs:` list (D-2660), and
D-3518's rule fixes no bug - it changes the DEFAULT ORDER in which a correction is expressed. Inventing a bug to give
the rule a house is the cloned-record shape BUG-550 CLAUSE 2 exists to refuse, so the record was not minted and the rule
is NOT pretending to a decision id.

**Where the obligation actually lives.** In its two INSTRUMENTS, both of which are binding register entries and neither
of which is prose: **T-431** (a dead decision id cited in live code is fabricated authority - resolve every `D-xxxx`
and `BUG-xxxx` named in tracked source against its register) and **T-432** (every gate must state its population and
whether every member of it is certifiable - the question that would have found BUG-1503 on the day it appeared). That
is the rule applied to itself: a correction that cannot be mechanised today is DECLARED as an inability with the
instrument it would need, and never written as a paragraph that reads like a control.
**SECOND UPDATE to R-38b, later on 2026-11-15 — THE RULE NOW HAS A HOUSE, AND THE CORRECTION ABOVE IS SUPERSEDED BY A
MINT RATHER THAN REWRITTEN.** The correction above is still TRUE about the ORDER: a rule may not be minted to give a
citation somewhere to point. It stopped being true four hours later for the opposite reason, and the reason is the
distinction worth keeping: **D-3518 was minted once it had a bug it actually fixes.** `BUG-1504` — the task register
accepted a row citing a decision that names no record, into a `source` cell no route may amend — is that bug, and its
first two instances are T-431 and T-432 citing `D-3518` hours before `D-3518` existed. So the sequence that ran today
is the honest one and it is the reverse of the one the correction forbids: **bug first, rule second, citation last.**
The row above ("ADOPT - minted as D-3518") is therefore correct again, by ORDER and not by tidying; the correction is
left in place because a record of the wrong order is evidence about the right one.

| what | state |
|---|---|
| **D-3518** | **MINTED ACTIVE 2026-11-15** (`config/decisions.yaml`, 1,614 records, census stamp `e0cca620447c4c29`): a correction is expressed as a check in the seat where the defect is born, and the check asks its question of the INFLOW before the corpus |
| **BUG-1504** | **OPEN then FIXED the same sitting**: `scripts/task_register.py` gained `citation_faults(record, known)` at `--validate`/`--add`, `citation_debt(doc, known)` as REPORTED debt on `--check`, and `route_mint.unresolved_decision_citations` extracted so the decision register's CLAUSE 6 and this gate share ONE reader (51/51 controls) |
| **R-38e → T-431** | **T-431 CLOSED, REFUSED ON MEASUREMENT** (1,061 pre-existing defective sites in 1,586 tracked files: a rail nobody can satisfy, BUG-540). The residual is **T-433**, in the shape that IS satisfiable: citations ADDED BY A CHANGE |
| **R-38b's "missing half"** | **LANDED, not declared**: a correction that cannot be mechanised must say which instrument it would need — D-3518 clause 6 records its own first violation rather than tidying it, and clause 4 turns "is every member of your population certifiable?" into an obligation (T-432) |
| the fabricated citations this talk's row was about | **6 rows at the start of the sitting, 4 after**: `D-3518` resolved T-431 and T-432 by existing; T-107, T-313, T-323 and T-327 (`D3330S`, a typo) remain as declared debt whose repair route is T-426 |
**2026-11-15 (later) — R-39: the AI Engineer channel read directly (three talks transcribed in full with the
YouTube transcript extension; the channel was ALREADY in `feed.opml` as RSS `UCLKPca3wwd...`/`@aiDotEngineer`, verified
today, so no feed row was added).** Dispositions against named residents, as before.

| id | talk | the claim that matters | where it lands here | disposition |
|---|---|---|---|---|
| **R-39a** | *Your Spec Has Bugs. Catch Them Before Your Agent Codes.* (Rajath Kotyal, AWS, 8 min) | two rules in one spec can each be sensible and jointly unsatisfiable; a spec has CONFLICTS (rule vs rule) and GAPS (no rule covers a case); verify the spec BEFORE the agent codes; sample the model's interpretation 7-10 times and CLUSTER by logical equivalence to tell incapability from genuine ambiguity; when it is genuinely ambiguous, ASK THE HUMAN **WITH TWO CONCRETE OPTIONS**, and abstain if no answer | birth gates (D-3510, and D-3518's citation gate landed today) are the spec-side check; `check_declaration_consumers.py` IS their gap detector (a declared name with no consumer is a gap); abstention-on-divergence is D-3380 clause 4 arriving independently; the HUMAN GATE REGISTER states gates as open questions | **ALREADY PRESENT on three of four limbs; ADOPT the fourth — an owner gate must present 2-3 CONCRETE OPTIONS (this one / that one / keep as is), never an open "clarify" → T-434.** Their 20-40%/60-90% figures are THEIR citations, not our measurements, and nothing here rests on them |
| **R-39b** | *Your SKILL.md Is 70% Stuff the Model Already Knows* (Nikolay Petrov, Intel, 14 min) | split an instruction file into ITEMS; run each item's question WITH and WITHOUT the file; classify: already-known / **HARMFUL (answered right without it, worse with it)** / newly-learnable / not-taught; strict vs lenient split matters (Opus: 70% general understanding → 22% exact details); then REMOVE the already-known items and re-run the eval | **MEASURED HERE TODAY, on our own law, and it landed in the HARMFUL cell**: the R5 seat's `data_region.statement` produced a finding against the gate's own config (BUG-1503 fourth event) - one draw, n=1, and NOT a claim that the law is harmful in general (T-429's three-arm reading says it moved no verdict on code) | **ADOPT THE METHOD, not the scale-up**: a novelty reading per declared instruction block, arms with/without, PER ARTIFACT KIND → **T-435**. It also externally vindicates keeping `AGENTS.md` a pointer (BUG-1176): prose the model already knows is not free, it can cost accuracy |
| **R-39c** | *225,000 Lines of Tests, Written and Merged by Agents* (Kush Agrawal, Duolingo, 16.7k chars read to ~60%) | "writing code isn't the hard part any more; verifying it is"; tests as agent guardrails and living documentation; a SELECTOR that scores each file by confidence an agent can do the job; 50% merge rate on the first batches and that was the goal (learn the failure modes, do not productionise first); every failure mode fixed with a LINT RULE or a better example, never a paragraph | the 8 commit-boundary rails + R5 are the same argument; "learn failure modes before productionising" is the bugs-first discipline; "fix it with a lint rule" is D-3518 verbatim - **third external arrival at the rule minted today**; their selector is a SCORED table where ours maps by size and got burned (BUG-1503) | **REFERENCE - vindication, no new mechanism.** The one transferable caution: a tier mapping is a SCORE, and a score is a table somebody must measure (T-430) |
| **R-40** | **pstack** (`github.com/cursor/plugins/tree/main/pstack`) - Lauren Tan's own skill pack, i.e. R-38 in ARTEFACT form | skills named `architect`, `arena`, `automate-me`, `benchmark-checklist`, `blast-radius`, `correct` (the listing continues; 7 read before truncation); model routing BY STRENGTH (opus for code/prose/judgment, "fable" for the hardest changes); a `/setup-pstack` that writes model choices to ONE rules file the skills read; harness adapters with a GENERATED COPY whose freshness fails CI | `blast-radius` ↔ D-3512 (review the change); `correct` ↔ D-3518 (a correction becomes a durable check); `arena` ↔ `scripts/engine_ab.py`; `benchmark-checklist` ↔ our `--selftest` control counts; model-routing-from-one-file ↔ "never restate a seat in prose; name the seat" (the AGENT_RULES correction); generated-copy freshness ↔ `gov_sync`'s faces-equal rail | **REFERENCE, NOT ADOPT.** Adoption would import a Cursor/Claude-Code harness into a C3/C2 sovereignty repo AND route to frontier API models as the default, which C1 ($0 marginal) forbids. What it is worth is corroboration: four of its six named skills are mechanisms this repository already holds as DECISIONS, which is the strongest external evidence yet that today's D-3518/D-3512 line is the convergent answer, not a local idiosyncrasy. Nothing to build |

**SELF-CAUGHT, AND THE THIRD TIME TODAY THE SAME FAILURE APPEARED.** My first mapping of the channel's titles to video ids
was OFF BY ONE (a `paste - -` over a feed whose first `<title>` is the CHANNEL's own name), and on that basis I concluded
the transcript extension had returned another video's text. `get_video_info` proved the instrument right and the pairing
wrong. That is the same defect as the 24-vs-6 citation count and as the second fence: **a hand-rolled join substituted for
the reader that owns the join.** The rule is codified below, in the file that binds every turn.

## R-41 … R-47 — THE SECOND SITTING ON THE TWO CHANNELS, WITH THE POPULATION MEASURED BEFORE THE NUMBERS (2026-11-15)

**THE COVERAGE ANSWER FIRST, because the question was "did you examine all the relevant videos from both channels from
the last 6 months", and the honest answer is a measurement and not a yes.** MEASURED 2026-11-15 by reading the feed
itself rather than a note about it: `@aiDotEngineer` (`UCLKPca3kwwd-B59HNr-_lvA`) returns **15 entries spanning
2026-11-10 → 2026-11-14, i.e. FIVE DAYS**. A YouTube RSS feed is a rolling 15-entry window, so **"the last 6 months" is
not enumerable from any surface this repository has** — the window is complete and every member is dispositioned below,
and the window is NOT the population. `@AgenticAI-Foundation` **still cannot be enumerated**: no channel id resolves, the
feed URL built from an empty id returns 404, and no row was added to `feed.opml` (D-3233: refuse rather than infer;
BUG-1334's lesson is that a dead feed row looks like coverage). Its videos are **out of scope by declaration**, not by
oversight. **A finding fell out of measuring the window: our weekly review has no cursor**, so a missed week loses
videos silently and nothing reports the gap — the same shape as a dead feed that looks populated. That is T-438.

| id | talk (instrument-verified title) | the claim that matters | where it lands here | disposition |
|---|---|---|---|---|
| **R-41** | *Your Agent Doesn't Need an LLM for Every Decision* — Raymond Weitekamp, OpenProse (41,826 chars, thesis + three rules read) | a DECISION MODEL cannot generate, it can only pick among options; "what if reasoning was actually many small decisions?"; its rule 3 is that such a system **must work with no generative model at all**; and "even with infinite tokens you have infinite divergence — someone still has to decide what makes it into production" | **D-3519, minted the same hour**: a declaration is certified by deterministic rails that pick pass/fail and cost zero model calls, a program by the seat. Rule 3 is the split's own justification, and the divergence sentence is the charter of the commit boundary | **ADOPT (one cell)** → **T-437**: every audit row must declare `decision_class` (system1 = zero model calls, answers offline / system2 = model-scored). **REFERENCE** for the convergence charter |
| **R-42** | *Stop Shipping LLM Settings That Only Win on Paper* — Pandey & Varadarajan, DigitalOcean (4,821 chars — a 5-minute DEMO, and the body does not deliver the title's thesis) | four **REGIMES** (chat-short, chat-long, rag, batch-classify), each with its own token profile; Bayesian search over the serving recipe; the win is reported as **GOODPUT** (tokens that satisfy the latency SLO), never raw throughput; 9 and 50 trials, each row recorded | our own size-band refutation WAS a controlled pair (66,134 B code APPROVED @19,543 tokens vs 62,843 B YAML abstaining @19,709/19,784) — and **nothing in the evidence table says both draws were deep tier at one question**. A reader comparing a fast draw to a deep draw rebuilds the exact failure the pair refuted. "Goodput" is the right shape for our metric too: a verdict that satisfies the rail, not tokens produced | **ADOPT (one limb)** → **T-437**: `regime` (fast\|deep) per evidence row. **REFERENCE** otherwise. NOTED: the title promised a thesis and the body delivered a demo — dispose the TEXT, never the title |
| **R-43** | *Your PR Says the Tests Passed. Prove It.* — Stephen Chin & Cassandra Chin (19,367 chars) | PRs are rejected "not because the code is bad but because the PRs contain incorrect information"; an agent writing its own PR description re-reads a context it has already compressed and **gets more inaccurate as it goes**; remedy is an INDEPENDENT writer and an INDEPENDENT reviewer fed from the **audit trail**, not from the diff summary | three limbs already resident: (i) generator ≠ verifier (R5) with a separate verdict WRITER, DRAW gate and COMMIT rail; (ii) an artifact's own description is a CLAIM and never evidence — the diff is the proof (D-3512); (iii) evidence from the trail: the verdict is keyed to `sha256_16` of the staged diff, not to anyone's account of it | **ALREADY PRESENT (3 limbs) + REFERENCE.** Their one quotable addition is a NAMED MECHANISM for our `never_self_review` clause: a self-reporting instrument degrades as its own context compresses, which is a reason a seat must not read its own work — citable, not new |
| **R-44** | *Rethinking Claude Code Best Practices* — Lydia Hallie, Anthropic (19,138 chars) | instruction files written for older models now make models **go off track**: "IMPORTANT", "NEVER … !" produce MORE tool calls and WORSE results; a prompt file should carry only what the model **cannot see from the code**; Anthropic ships `doctor prompt audit` to find what a new model no longer needs; auto-mode blocked 89% of dangerous commands where humans caught 14%, but ~1 in 10 still passed, so a GUARANTEE can only be enforced in the harness (deny rules), never in a model | this is **T-435's HARMFUL cell arriving from the model vendor**, i.e. the n=1 local reading now has an independent second arrival — and their harm metric (more tool calls, worse results) is exactly our `prompt_tokens` + `draws=1`. **GROUNDED AND UNCOMFORTABLE:** `AGENTS.md`, `governance/AGENT_RULES.md` and the standing owner rules are append-only and dense with "IMPORTANT", "NEVER", "ONE OF THE MOST IMPORTANT" — the exact shape the vendor says now costs accuracy. This is the strongest available argument for T-435 being MUST rather than SHOULD, and it is our own corpus that supplies the evidence | **ADOPT as EVIDENCE** (the vendor's audit SHAPE: an instruction block that only restates what the artifact itself shows is removable) → strengthens **T-435**. No new row |
| **R-45** | *Your Team's Agents Are All Shipping to the Same Code at Once* — Patrick Debois (19,803 chars) | agents collide; PR volume rises ~10x; agents go ROUNDS on the same code (one changes it, the other changes it back); fixes are to split work BEFORE coding (units\|files\|functions from the dependency graph), have an agent **CLAIM** a ticket and **ANNOUNCE** the files it will touch, give each its own worktree and DB snapshot, and on collision WAIT / RETRY / **RENEGOTIATE the plan** | our delegate rule already IS their answer in prose — "partition files strictly, no two delegates touch the same file" — and `check_commit_frontier` is the anti-circle rail that keeps a second writer from starting on uncommitted ratified state. What is NOT railed: a delegate announces nothing, because the CONDUCTOR assigns its file set instead; and the harness's own twin processes are prevented from colliding only on governance appends (`doc_append`'s sidecar lock, BUG-1145) | **REFERENCE.** Their "claim + announce" is our conductor's assignment seen from the other side; the un-railed remainder is small and DECLARED here rather than silently assumed absent |
| **R-46** | `y9JtCCZP2MQ` *AIE CODE: Google DeepMind, OpenAI, ArtCraft, Cognition, Exa, Anthropic, Amp, et al* and `ZZ19zhYnDKY` *AIE CODE: … (System One theme)* | **nothing that can be dispositioned**: both are 8-hour multi-speaker CONFERENCE LIVESTREAMS (Day 2 and Day 1 of the same summit) | **REJECT AS A TRANSCRIPT UNIT.** A livestream is a CONTAINER, not a talk: its sentences are speaker introductions, and a claim attributed to "the stream" would name no author and no argument. This is the same distinction as a population versus a window, one layer down | **REJECT (container, not unit)** — declared so that two of fifteen rows are not silently missing |
| **R-47** | `oeknLUsN_GE` *Agents Made Code Free. Maintaining It Didn't Get Cheaper.* (Maersk), `iK9gmxXyBR0` *Pick Problems That Survive When AI Solves Coding* (Cline), `3Krz7Rdd4JI` *Every Company Is Building Agents That Can't Work Together* (Standard Agents) | by TITLE only — maintenance cost does not fall with generation cost; choose problems that survive capability gains; interop fails without shared protocols | each is STRATEGIC and none names a resident it would change: the first is our own cost thesis stated by a shipping team, the second is what this repository does by construction (governance work is not code generation), the third is the direction MCP already takes (D-3342's fence) | **DISPOSITIONED BY TITLE ONLY, and that is stated rather than glossed** — per the codified rule, an untranscribed talk may produce no ADOPT, so these three produce none. They must be transcribed before any becomes an action |

**WHAT CHANGED IN THE REGISTER BECAUSE OF THIS SITTING.** Two rows born (T-437 from R-41+R-42 — one law, two sites, where
the two independent talks describe the same defect; T-438 from the coverage measurement). One existing row strengthened
with evidence rather than code (T-435, by R-44). Three things named that were previously implied: the containers, the
title-only dispositions, and the unenumerable channel. **NOTHING in this table is restated as our own measurement except
where the row says MEASURED and gives a date.**

**CORRECTION (2026-11-15, same sitting): `D-3233` IS NOT A RECORD — the token in R-41..R-47 above should read `D-3273`.**
The rule is the same one ("refuse rather than infer", a verdict may not claim more than its instrument measures) and the
id was wrong: `D-3233` names no minted record, and it was carried from memory into prose exactly the way it was carried
into a task row twenty minutes later — where the BIRTH GATE REFUSED IT (`T-438` cites `D-3233`, which names no minted
record ... a task row may not be BORN citing a decision that names no record — BUG-1504/D-3518). So the register
refused the citation in the cell that is permanent, and the prose accepted it, because prose has no reader. That
asymmetry is the whole reason D-3518 puts the check at the inflow: **the same author, in the same hour, produced the
same wrong id twice, and only one of the two seats could see it.** The row was repointed to `D-3273`; this paragraph is
the prose's equivalent, appended rather than edited because a governance face is a record of what was claimed.

### 2026-11-19 — R-48 (id corrected from R-39) and the CLM amendment: the RECIPE is adopted, the ARTIFACT is not

**Two acts, both corrections, both cheap, both of the drift class this register exists to prevent.**

**(1) ID COLLISION, mine, corrected in place.** The aacr-bench row was filed earlier today as **R-39**. R-39 was
already owned: the AI Engineer block of 2026-11-15 is headed `R-39` and carries `R-39a`/`R-39b`, and `R-39a` is
cited by `T-434`. The renumber that produced R-39 was itself the fix for an earlier collision (R-38 was taken at
line 1928), which is the lesson: **an id is allocated by a lookup, never by "the next number looks free."** The row
is now **R-48** (highest live id is R-47; nothing else referenced it — one grep, one site). The id was rewritten in
place rather than superseded because **a duplicate identifier is not history, it is a defect**: leaving two R-39s
makes every future citation of "R-39" ambiguous, and a register whose ids are ambiguous stops being a register
(D-3038). The rewrite is declared here so the record still shows its own edit.

**(2) CLM — the ground under the verdict was stale, the verdict is not.** Row 3 of the table above rejected the
CLM lineage partly on "an 8B Qwen3 encoder served by vllm = **no Metal/MLX path** (breaks C1/C3)". Re-verified
2026-11-19 against vLLM's own installation docs: vLLM documents an **Apple Silicon** path (via `vllm-metal`) and an
Apple-silicon CPU path. **That ground is RETIRED.** A reason that has outlived its truth is worse than no reason,
because it argues in the wrong direction later — it would have been quoted to reject some *other* candidate that
is in fact Metal-viable. Re-read live, the model card and the repo supply durable grounds instead:

| ground | reading | tier |
|---|---|---|
| CHECKPOINT IS ENCODER-LOCKED | the heads require **Qwen3-8B last-token-pooled** embeddings; "a head only makes sense with the encoder and pooling it was trained with" | [M] card + README, read 2026-11-19 |
| IT CANNOT GENERATE | "CLM only scores the candidates you give it, and its probabilities are relative to that set" — it is a **ranker**, HF task tag `Text Ranking` | [M] card |
| THE HEADLINE NUMBERS ARE FINE-TUNED | DeepSWE 81.6 / Terminal-Bench 2.1 87.6 are **fine-tuned heads**, not this zero-shot checkpoint (the card's own Limitations say so) | [M] card |
| THE SPLIT IS HEADS-ON-CPU, ENCODER-ON-GPU | `clm-serve` (CPU, :8700) holds 20M-param heads + an embedding cache; `vLLM Qwen3-8B pooling` sits on the GPU at :8090 | [M] README architecture diagram |
| TASK MISMATCH | training = 60M Nemotron Q&A + 30M synthetic hard negatives + 1M agentic trajectories. Our confirm question is *principle-level mutual entailment between two claim records* | [M] card/README |
| ADOPTION IS THIN AND v0.1 IS MOVING | 2 models, 2 datasets, 986 likes / **795 downloads per month**, org last updated ~2 months; CLM-35B announced for "early October" and still unreleased | [M] org page |

**VERDICT: unchanged (WATCH-LIST, not adopt) — but now for reasons that will still be true next year.** The
decisive one is not hardware, it is **shape**: CLM answers *"which of these N candidates best matches this state"*.
Maxwell's open question is *"do these two records assert the same thing"* — a binary/3-way **entailment** call, which
the seated `DeBERTa-v3-large` NLI already makes at $0, offline, on this machine, inside the fail-closed S5 rail
(row 4 of the table: **EXTEND COVERAGE**, do not swap the verifier).

**WHAT IS ADOPTED FROM IT — the RECIPE, which is C1-compatible at our scale.** CLM's transferable engineering is:
*one frozen encoder + a small trainable projection head + a contrastive (InfoNCE) objective + hard negatives mined
from your own index + cached side-specific embeddings*. That is exactly what **SetFit** (arXiv:2209.11055, verified
live 2026-11-19) formalises at a scale we can run: a contrastive Siamese fine-tune of a sentence transformer on a
few labelled pairs, then a classification head — "orders of magnitude fewer parameters", "an order of magnitude
faster to train", CPU/MPS-friendly. Two supporting live-verified results: InfoNCE itself (arXiv:1807.03748,
contrastive loss with negative sampling) and the hard-negative mechanism CLM's mid-training depends on
(arXiv:2007.00808, ANCE: draw negatives from the ANN index of the *corpus*, not at random — CLM's "30M synthetic
hard negatives" is the same insight). MTEB (arXiv:2210.07316) is the standing caution: **"no particular text
embedding method dominates across all tasks"** — so a swap is never free and never assumed.

**Where the recipe would be used, and what blocks it.** Maxwell already holds the scarce input: the calibration run
produces **15,989 positive + 15,989 negative** NLI pairs over 6,581 claims, and S5 carries real verdicts
(entail / neutral / contra). A typed head trained on *our own receipts* is therefore feasible at $0. It may only
enter as a **LABELER ARM in a bake-off against the seated DeBERTa**, never as a silent replacement: R5 keeps
generator ≠ verifier by model family, and **D-3279** requires a challenger to beat the seated model by **more than
the within-arm spread**. The seat for this is *already reserved and still a stub* —
`arm_typed_head()` at `scripts/bakeoff_typed_decision.py:365` raises `NotImplementedError`, so the honest act is to
**implement the declared stub**, not to import a second mechanism (C21, one home).

**FLIPPING CONDITION (named, so this cannot be re-proposed from vibes).** Any of:
(a) the typed-head arm is implemented and, on the sealed 15,989+15,989 pair set, beats DeBERTa-v3-large by more
than the within-arm spread (D-3279); (b) a *latency-bound* workload appears where best-of-N selection over ~1k
candidates is the actual shape (CLM's caching advantage is real but only pays in that shape — nothing in this repo
is that shape today); (c) CLM-35B ships with a Metal-native path AND a published NLI/entailment evaluation. Absent
one of those, **do not re-open this row.**

### 2026-11-19 — R-49: the WHOLE CONTRASTIVE/CLM FAMILY SURVEYED, AND NONE OF IT IS ADOPTABLE — BUT NOT FOR THE REASON THE FILE PREVIOUSLY GAVE

Asked directly: *are there any CLM models worth adopting?* Six candidates read live (cards, org pages, repo, one
sibling licence page). The answer is **no**, and the reason is a single shared property that no benchmark number can
fix.

| candidate | what it is | verdict | the ground |
|---|---|---|---|
| **`Contrastive-LM/CLM-v0.1-8B`** | typed-decision head (state + action, 20M params each) over a **frozen Qwen3-8B**; InfoNCE; Apache-2.0 | **WATCH-LIST (not adopt)** | encoder-locked to Qwen3-8B last-token pooling; **no generation** (scores only the candidate set you hand it); HF task = **Text Ranking**; the headline agentic numbers are **fine-tuned heads**, not this checkpoint; 795 downloads/month, v0.1, CLM-35B still unreleased |
| **`Contrastive-LM/deepswe-clm-heads-8k`** | the actual SOTA head behind "DeepSWE 81.6%" | **REJECT as a candidate** | it is a **task-specific head** trained on **75 tasks / 38 held out**, seed 42, Bo4. It is not a general model; it is one benchmark's operating point. Adopting it would adopt a benchmark, not a capability |
| **`Qwen/Qwen3-Reranker-0.6B`** | 0.6B cross-encoder, 32k ctx, 100+ languages, Text Reranking | **REJECT (wrong primitive)** | it scores **query→document relevance**. Maxwell's open question is **entailment between two claim records**. See the row below — this exact confusion already cost us |
| **`BAAI/bge-reranker-v2-m3`** | lightweight multilingual reranker on bge-m3 | **REJECT (wrong primitive)** | same objection; also it would put a *reranker* on top of an *embedder* we already own, which is a second relevance home (C21) |
| **`jinaai/jina-reranker-v2-base-multilingual`** | cross-encoder reranker | **REJECT (LICENCE)** | **CC-BY-NC-4.0 — research/eval only; commercial use requires Jina's paid API.** That is a C2/C4 violation *by construction*: a model whose lawful local use expires the moment the project is not research is not sovereign |
| **`Contrastive-LM` org (2 models / 2 datasets)** | the whole published footprint | **REFERENCE** | measured for churn: 2 models, 2 datasets, last update ~2 months, 986 likes / **795 downloads per month** |

**THE SHARED REASON, and it is the reusable finding.** Every candidate in this family is a **relevance ranker**:
it answers *"which of these N candidates best matches this state?"* Maxwell's verification question is *"do these two
records assert the same thing?"* — a binary/three-way **entailment** call. **We have already paid for this lesson
once, in a different model:** D-2932 retired the paraphrase path because *"bge-m3 STS cosine measures semantic
relatedness, NOT paraphrase/entailment — it is the WRONG primitive to override the stronger DeBERTa entailment
signal"* (measured non-discriminative, Δ=0.048). A reranker is the same primitive wearing a better costume. So the
answer is not "this one is too big" or "this one is too new" — it is **category error**, and category errors do not
improve with scale.

**WHAT IS ADOPTED FROM THE FAMILY (unchanged from the amendment above, restated because it is the only live part).**
The **recipe**: one frozen encoder + a small trainable projection head + InfoNCE + hard negatives mined from your own
ANN index + cached side-specific embeddings. Runnable at our scale as **SetFit** (arXiv:2209.11055), trained on the
**15,989 + 15,989** pairs the calibration now produces, entering ONLY as a **labeler arm** against DeBERTa under
**D-3279** (must beat the seated model by more than the within-arm spread), through the **already-declared stub**
`arm_typed_head()` (`scripts/bakeoff_typed_decision.py:365`, `NotImplementedError`). No new dependency, no 8B
residency, no vLLM.

**FLIPPING CONDITION (unchanged, so it cannot be re-proposed from vibes).** (a) the typed-head arm wins the
D-3279 bake-off; (b) a genuinely **latency-bound best-of-N** workload appears (CLM's caching pays only in that
shape — nothing here is that shape); (c) CLM-35B ships Metal-native **with** a published entailment/NLI evaluation.
Absent one of those, **do not re-open this row.**
