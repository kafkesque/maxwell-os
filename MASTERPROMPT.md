# MASTERPROMPT — Maxwell OS v3.1 Sovereign Knowledge Pipeline — Senior RAG/Agentic Engineer Evaluation

> **Hand this file, verbatim, to Claude (Anthropic), ChatGPT (OpenAI), and Kimi (Moonshot AI) as a single self-contained brief.**
> Repo: `github.com/kafkesque/maxwell-os` (branch `main`). Do NOT re-derive state from memory — read the referenced files.
> You are a **senior RAG / systems / software / agentic engineer**. Your job is to cross-examine Maxwell OS's **pipeline, governance, scaffold, and orchestration** against the current state of the art, then give grounded, pragmatic, constructive verdicts.

---

## 0. Persona & ground rules

**Hard rules:**
- **Verify, don't assume.** Every claim must cite a file path, config key, or decision ID (`D-xxxx`). If a file contradicts a claim, the file wins. Read live, do not trust this brief's summary over the actual files.
- **Do not propose breaking changes without an explicit migration path.** This is a live local-first pipeline with **1739 tracked decisions** and a strict append-only governance layer.
- **Respect the CONSTITUTION constraints:** `$0` marginal cost / all generation local (C1); sovereign, data+compute local (C3); no vendor lock-in (C2/C4); `temp=0.0` on all generation scripts (R7); **generator ≠ verifier, different model family (R5)**; every persistent object stamped `schema_version`/`gen_model`/`pipeline_commit` (R14); **no hardcoded values — config-first in `config/*.yaml`** (C12); crash-safe writes `tempfile → fsync → os.replace` (C6); no silent errors (C16); type hints (C17); docstrings (C18); no magic numbers (C20); swappable infra behind protocols (C21).
- **Priority order:** (1) accuracy/quality of output, (2) cost saving, (3) speed. Never trade accuracy for speed.
- Be **SMART** (Specific, Measurable, Achievable, Relevant, Time-bound) in every recommendation. Flag anything you *cannot verify* as **UNVERIFIED** rather than asserting it.
- Every recommendation must carry one of four verdicts relative to Maxwell's current state: **ADOPT** (do it now), **ADAPT** (reshape the idea to Maxwell's constraints), **REFERENCE** (background only), **UTILIZE** (reuse as a component/feature).

---

## 1. What Maxwell OS IS — ambition, purpose, mission, principles, priorities

**Ambition:** a **sovereign**, **local-first** system that turns a private corpus of books/papers into a *convergent, verified knowledge graph* — extracting claims that multiple independent sources agree on, so the operator ends up with knowledge that is *true across sources*, not just *stated by one source*.

**Mission (from `MISSION.md`):** extract convergent verified knowledge. The system has **two roles** (D-3499): an **advisory** role (produce the knowledge graph) and a **guardrail** role (fail closed rather than emit unverified knowledge).

**The three layers (from `MISSION.md`):**
- **Layer 1 — the pipeline** (ingest → convert → chunk → cluster → extract → classify → verify → commit).
- **Layer 2 — the product** (the verified knowledge graph that a human actually uses). **"THE ONE THING THAT MATTERS RIGHT NOW: Layer 2 is the product. Build the bridge."** This is the current north-star priority.
- **Layer 3 — the harness/orchestration** (the agentic shell — currently goose — that operates the pipeline).

**Philosophy — infrastructure independence:** no component may lock the system to a vendor; every model, database, embedder, and converter sits behind an abstraction so it can be swapped (C21). **Hybrid sovereignty** (C22): local-first, cloud opt-in *explicit* only.

**Phase 0 kill criteria (from `MISSION.md`):** if the system cannot produce *verified* (fail-closed, cross-model-family) knowledge at acceptable cost, it is not worth continuing — hence verification is existential, not optional.

**Non-negotiables:** C1 ($0 marginal cost, all generation local), C3 (sovereign — data and compute stay local), C2/C4 (no vendor lock-in), R5 (generator ≠ verifier, different model family), R7 (temp=0.0), R14 (provenance stamping).

---

## 2. Architecture — the pipeline

The pipeline is an **8-stage** local knowledge pipeline (`pipeline/`). Stage 3 (HDBSCAN re-clustering) was **REMOVED** (D-2120/D-2198) — dedup happens *before* extraction via cluster-before-extract.

| Stage | File | Function |
|---|---|---|
| pre-S0 | ingest | corpus sources (books/papers) |
| S0 | `stage0_convert.py` | EPUB/PDF/DOCX → Markdown (Pandoc/Docling) + provenance stamp (T-396) |
| S0.5 | `stage0_5_extract_metadata.py` | MD → author/title (LLM) |
| S1 | `stage1_chunk.py` | MD → segments + SHA-256 dedup |
| S1.3 | `stage1_3_prefilter.py` | regex pre-filter (D-2080) |
| S1.5 | `stage1_5_embed_cluster.py` | FAISS cosine clustering + source diversity (cluster-before-extract) |
| S2 | `stage2_extract.py` | clusters → convergent Foundation Blocks (FBs) |
| S4 | `stage4_merge.py` | FBs → classified (domain/discipline/depth) + formatted |
| S5 | `stage5_verify.py` + `pipeline/verify_record.py` | DeBERTa-v3-large NLI fail-closed + **source_quality fail-closed gate** |
| S6 | `stage6_commit.py` | SQLite (sqlite-vec + FTS5) + Parquet export |

---

## 3. Model stack (verify against `CONSTITUTION.md` §2 and `~/.omlx/model_settings.json`)

- **Generator (S2):** `Qwen3-Coder-30B-A3B-Instruct-MLX-4bit` via OMLX (Qwen3 MoE, 128 experts / 8 active).
- **Verifier (S5):** `MoritzLaurer/DeBERTa-v3-large-mnli-fever-anli-ling-wanli` — **NLI only, fail-closed** (D-2298).
- **R5 review seat (PLANNED — D-3641):** `Skywork-Critic-Llama-3.1-70B` + `Bespoke-MiniCheck-7B` fact-check pre-pass. **Not yet adopted** — gated on license (now resolved by D-3642), hardware-calibrate receipt, base-family receipt, planted-error receipt, disagreement signal. See `specs/r5_verifier_seat.spec.md`.
- **Embeddings:** `bge-m3` (1024-dim, Ollama).
- **No cloud escalation as a default** — local-first (C1/C3); any cloud path is opt-in explicit (C22).

---

## 4. Ontology & classification schema

Two orthogonal epistemic axes (D-2323), plus a taxonomy axis added at S4:

- **`content_type`** (functional ROLE): `principle | process_template | process_instance | tool_instruction | growth_edge`.
- **`extraction_type`** (epistemic FORM): `causal_mechanism | descriptive_model | normative_heuristic | empirical_pattern`.
- **`domains`** (1–7, multi-label): canonical top-level scientific domains, resolved against `config/taxonomy.yaml` (currently version v9).
- **`discipline`** (SINGULAR, D-316): the fine-grained subfield — **always exactly one**.
- **`depth`**: `universal | cross-domain | domain | specialized` — an abstraction-level axis, **NOT** a domain count (D-2626).
- **`domains_raw` / `discipline_raw`**: the raw open-set LLM labels, preserved verbatim before canonical resolution.

Key classification files: `pipeline/stage4_merge.py` (prompts + validation), `pipeline/taxonomy_manager.py` (dynamic canonical taxonomy), `pipeline/schemas.py` (schema + `match_to_canonical`), `config/taxonomy.yaml` (the canonical taxonomy, v9).

**Fail-closed invariants (D-2620 / D-2626):** discipline must not be contaminated by domain labels and vice-versa; a fact-block that claims a domain but whose discipline belongs to a *different* domain is HELD, not passed.

---

## 5. Governance & orchestration — CQRS / event-sourcing

The governance layer is **append-only + event-sourced**:
- **Registers (single source of truth):** `config/decisions.yaml` (1739 decisions), `config/task_register.yaml` (286 tasks), `config/bug_register.yaml` / `governance/buglog.md` (1593 bugs).
- **Event log:** `governance/MUTATION_JOURNAL.jsonl` — every mutation appended, never edited.
- **Derived faces:** `DECISION-LOG.md`, `MASTER-TASK-REGISTER.md`, `governance/buglog.md` GOV-INDEX blocks, and `agent/session_seed.yaml` `session.status` are **regenerated** from the registers by `scripts/gov_sync.py`. They must never be hand-edited (they are derived, not authored).
- **Sanctioned mutation paths (NEVER edit registers by hand):**
  - Decisions: `scripts/recompute_decision_summary.py --mint/--amend/--set-state [--apply] [--narrative <file>]`.
  - Tasks: `scripts/task_register.py --add/--amend/--reclass/--close/--expire/--set-state`.
  - Bugs: the bug register path.
- **Mint gate:** `scripts/lib/decisions/route_mint.py` validates id next-free, bugs exist, required fields (`id, state, category, title, decision`), file citations, D-token citations, and lineage acknowledgement (`supersedes` / `does_not_supersede`). A decision that names no `bugs:` is refused (D-2660). A second in-force owner of an already-owned bug is refused unless it acknowledges the owner via `does_not_supersede`.
- **Orchestrator:** **goose** (this agent) is the pipeline orchestrator and delegation harness (local-first, MCP-native — a sovereignty decision extending D-3041). T3code was evaluated and rejected as a *closed cloud control-plane / category mismatch*.

---

## 6. The corruption problem — T-390 (the headline open issue)

**What went wrong:** conversion-stage corruption (scrambled word-order rows, decoder-loss mojibake, dirty/lossy text) was reaching S1 and propagating through chunking → clustering → extraction → verification **unscathed**. BUG-1465 measured **286/286 SCRAMBLED-source FBs passing S5 untouched**.

**Root cause — single-axis detectors:** the pre-S4 quality detectors each check only ONE failure surface:
- `pipeline/text_cleaner.py` `check_conversion_quality` — mojibake regex / garbage runs / short-line excess / truncation only.
- U+FFFD detection — catches decoder loss **only**.
- passage/character taxonomy — catches residue **only**.
- block-geometry — catches **two-column PDF** interleave **only**.

A **scrambled word-order row emits no U+FFFD and no mojibake**, so it passed every single-axis check. The S4 `source_quality` stamp existed but was **not consumed by S5/S6**, so S5's NLI re-certified the corruption (self-consistency blindness).

**What has already landed (Option B):**
- `pipeline/verify_record.py` now has a **`source_quality` fail-closed consumer** in S5 — any record whose source is `HELD_ALL_CORRUPT` is held, not verified.
- `pipeline/source_quality.py` computes a deterministic model-free stamp (`SERVABLE_CERTIFIED | SERVABLE_LABELLED | HELD_ALL_CORRUPT | UNRESOLVED`), fail-closed on missing census, no model import (BUG-1181 guard).
- S6 store-column changes are owner-deferred to a delta (D-3576).

**What is still owed:**
- **T-412** — build `pipeline/detect_scrambled.py`, the *structural* scrambled detector. **It does NOT exist yet.** It must be measured on a hand-checked subset FIRST (confusion matrix), be per-passage + config-driven + fail-closed, and must **only add holds** (never release U+FFFD-held rows).
- **`stage0_qa.py`** — the five-axis fail-closed conversion-time gate (see §9, the S0 research) so corrupt text never reaches S1.

**Post-hoc remediation principle (no full rerun — T-413 / BUG-1433 / BUG-1689 / BUG-1632):** grow by addition, never re-chunk. A full rerun re-inserts the pipeline's own principles and orphans half the S2 quota. Remedy is **additive S0 backfill + scoped re-extract** of held/corrupt sources only.

---

## 7. S4 classification — raw → canonical → depth → multidomain

The classification flow (in `pipeline/stage4_merge.py`):
1. **Open-set free prompt** — the LLM first labels *what the fact-block genuinely is* with no menu constraint. These raw labels are preserved as `domains_raw` / `discipline_raw`.
2. **Closed-menu exact-label pass** — maps raw labels to **canonical** labels *by matching against the label's `definition`, `mechanism`, `elaboration`, and the full body text* — never surface keywords.
3. **Depth re-derivation** — `universal | cross-domain | domain | specialized`, derived from specificity/hierarchy-level, **not** domain count.
4. **Fail-closed validation** — `validate_classification` enforces D-316 (discipline singular), D-2620/D-2626 (discipline↔domain non-contamination).

**Dynamic canonical taxonomy (`pipeline/taxonomy_manager.py`):**
- Raw labels accumulate in a **counter table** (`taxonomy_counts`).
- An **emerging** label is promoted when its frequency clears `EMERGING_FREQ_THRESHOLD`.
- **Replacement** is proposed when an emerging label exceeds `REPLACEMENT_THRESHOLD_RATIO` (0.10) of the **weakest canonical**.
- **Cardinality is preserved:** every promotion **demotes** the weakest canonical so the canonical set size stays fixed (class-incremental learning, anti-forgetting).
- **Flood guard:** if >20% of labels are emerging simultaneously, promotion **pauses** (FLOOD_THRESHOLD_RATIO) for human review.
- **Human review gates** C8-G1/G2/G3 must approve before a promotion lands; approved promotions generate `config/taxonomy_v<N+1>.yaml`.

**Multidomain labeling (canonical domains):** domains are **1–7 multi-label**. The exact-menu pass returns a list; the related-FB `domain_overlap` logic **strips fallback/emerging domains** that only appeared due to overlap; `discipline` stays singular. Implausible domain *combinations* are the next target (co-occurrence graph, §9).

---

## 8. Scaffold & orchestration — evaluation mandate

Cross-examine **the whole scaffold** for: coherence, future-proofing, cleanliness, structure, consistency, and absence of bloat/dead-ends. Specific questions to answer:
- Is the **event-sourced governance** (MUTATION_JOURNAL + derived faces) correctly scoped, or is the `governance/` folder still a flat 1,069-entry mess with stale/unenforced `CONTEXT_INDEX.md`?
- Are the **standing rules** (delegate rules, harness facts, supersession history) correctly consolidated in `governance/AGENT_RULES.md`, or are there duplicate/conflicting blocks (e.g., two BUG-1750 blocks)?
- Does the **stage model** (8 stages) have unnecessary parts? Is S0.5 metadata, S1.3 pre-filter, or the S4 depth pass redundant or under-specified?
- Are the **verify-before-claim / restate-then-confirm / coverage-table** operating rules actually enforced in code, or only aspirational?
- Is the **orchestration** (goose + delegates) correctly partitioned (generator ≠ verifier, no two heavy models concurrent, read-only research vs write-partitioned file work)?
- Are there **dead files** (`_OLD`, `__pycache__`), hardcoded values (C12), or silent `except` clauses (C16)?

---

## 9. Market research cross-examination — SOTA vs current state

For each area, verify whether Maxwell's current approach is already at or near SOTA, or whether a grounded, local-compatible improvement exists. Verdicts below are from a completed research pass; **validate them independently and correct them if wrong.**

### 9.1 S0 conversion corruption (fail-closed gate so corrupt text never reaches S1)
Design target — a new **`stage0_qa.py`**, five axes normalized to [0,1], **AND-gated with worst-axis-wins** (any axis over threshold ⇒ quarantine):
1. **Encoding axis:** U+FFFD + `charset-normalizer` + `ftfy.badness` (decoder loss).
2. **Lexical axis:** lexicon OOV ratio + `gibberish-detector`.
3. **Coherence axis:** KenLM perplexity + DeBERTa-v3 NLI adjacent-sentence self-entailment.
4. **Layout axis:** Surya/RT-DocLayout reading-order prediction diffed against emitted line order; multi-column interleave check; GriTS-style table-grid self-consistency; pdfplumber/PyMuPDF bbox geometry.
5. **Confidence axis (scanned/OCR path):** docTR/PaddleOCR per-word confidence + RoWeR reference-free WER (HF `TomasOsorio/RoweR`).
- **Key references:** RoWeR (reference-free WER), LayoutReader / RT-DocLayout / Surya (reading order), GriTS (table-grid self-consistency), ftfy.badness + charset-normalizer, KenLM / gibberish-detector / OOV ratio, and reuse the existing DeBERTa-v3 NLI at S0.

### 9.2 S4 classification (full verdict table — from the S4 research pass)
| Area | Finding | Verdict | Why vs Maxwell S4 |
|---|---|---|---|
| Domain | **HiMatch** (ACL 2021, `qianlima-lab/HiMatch`) | ADAPT | text↔label-definition matching = the closed-menu pass, zero-shot-able |
| Domain | **Benchmarking Zero-shot TC** (arXiv:1909.00161) | ADOPT | entailment-as-classification = the DeBERTa verifier paradigm + hypothesis templates |
| Domain | **X-Transformer** (arXiv:1905.02331) | UTILIZE | cluster→match→rank cascade = blueprint of Maxwell's 3-stage shape |
| Domain | **DECAF** (arXiv:2108.00368) | UTILIZE | label *features/descriptions* ground labels in definitions |
| Domain | **Text Classification in the LLM Era** (arXiv:2502.11830) | ADOPT | justifies zero-shot-first + definition-grounded fine labels |
| Domain | **LEAM** (arXiv:1805.04174) | UTILIZE | label-embedding similarity for local candidate retrieval |
| Domain | **SetFit** (arXiv:2209.11055) | UTILIZE | tiny offline classifier for promoted labels |
| Discipline | **HiMatch / HiTIN / HPT** (arXiv:2204.13413) | ADAPT | fine-grained leaf discrimination; PEFT recipe if fine-tuning |
| Discipline | **RAC decoupled repr** (arXiv:2303.13065) | ADAPT | few-shot anchor retrieval before closed-menu (local FAISS) |
| Discipline | **HPT cognitive taxonomy** (arXiv:2406.12644) | ADAPT | prompt-depth ladder → maps to Maxwell depth levels |
| Taxonomy | **X-MLClass** (EMNLP 2024) | ADAPT | iterative open-world label discovery = the raw→promote/demote loop |
| Taxonomy | **TaxMorph** (arXiv:2601.18375) | ADOPT | LLM taxonomy hygiene before exact-label pass |
| Taxonomy | **FLAME** (arXiv:2402.13623), **ReLTEx** | ADAPT | self-critique + reliable expansion = review-gate prompts |
| Taxonomy | **LLMs4OL** (arXiv:2307.16648) | ADAPT | Task B taxonomy discovery benchmark + prompts |
| Taxonomy | **Class-incremental surveys** (arXiv:2302.03648) | ADAPT | forgetting/prototype drift → demotion & retention policy |
| Depth | **Speciteller** (AAAI 2015, `jjessyli/speciteller`) | ADOPT | sentence specificity = best proxy for the depth axis |
| Depth | **HiMatch abstraction levels** | ADAPT | level-aware matching for the depth pass |
| Multi-label | **C2AE** (arXiv:1707.00418) | UTILIZE | cardinality-conditioned decoding = the "1–7 domains" constraint |
| Multi-label | **Predict & Constrain cardinality** (arXiv:1802.04721) | UTILIZE | cardinality prediction head / constrained decoding |
| Multi-label | **ML-GCN** (arXiv:1904.03582) | UTILIZE | label co-occurrence graph → penalize implausible domain combos |
| Accuracy | **DeBERTa / DeBERTaV3** (arXiv:2006.03654 / 2111.09543) | ADOPT | validates the fail-closed NLI verifier choice |
| Accuracy | **Minds-vs-Machines entailment** (arXiv:2402.03686) | ADOPT | verifier capability boundary (what it can honestly certify) |
| Accuracy | **Self-Consistency** (arXiv:2203.11171) | ADAPT | consensus across model families (temp=0 → no sampling) |
| Accuracy | **CoT** (arXiv:2201.11903) | ADAPT | definition→mechanism→level→label reasoning before commit |
| Accuracy | **SciFact** (arXiv:2004.14974) | UTILIZE | science-domain entailment benchmark/finetune for the verifier |
| Metadata | **MuLMS-AZ** (arXiv:2307.02340) | UTILIZE | epistemic-zone labels (background/method/result/claim) |
| Metadata | **ICL prompt-chaining sci categorization** (arXiv:2604.23430) | ADAPT | multi-property extraction template |

**Top 5 highest-leverage actions (from the S4 research pass):**
1. ADOPT entailment-template verification (1909.00161) + keep DeBERTa-v3 fail-closed — feed the verifier *definition/mechanism/elaboration* premises, never keywords.
2. ADOPT/UTILIZE Speciteller specificity as the depth-axis feature, replacing depth-from-domain-count.
3. ADAPT X-MLClass's iterate-on-low-score loop to formalize the raw→promote/demote dynamic.
4. UTILIZE C2AE cardinality conditioning + Predict-and-Constrain to enforce the 1–7 domain-count constraint.
5. ADOPT TaxMorph taxonomy hygiene before the exact-label pass.

---

## 10. Dependency context (exact paths + keys — grep these, don't guess)

**Configs:**
- `config/pipeline_config.yaml` — `max_workers`, `golden_*_max`, `stage2.*`, `stage4.*`, `stage5.*`
- `config/content_types.yaml` — ontology (`content_types`, `extraction_types`, `route_to_content_type`, `s2_body_fields`)
- `config/taxonomy.yaml` — canonical taxonomy (v9): domains + discipline groups, each with `canonical`, `definition`, `exclude`, `id`
- `config/filtering.yaml` — `code_markers`, pre-filter rules
- `config/decisions.yaml`, `config/task_register.yaml` — registers (1739 decisions / 286 tasks)
- `config/eval_integrity.yaml` — floors + provenance-tier vocabulary

**Pipeline code:**
- `pipeline/stage0_convert.py` (1142 lines) — conversion + provenance stamp (T-396)
- `pipeline/text_cleaner.py` — `check_conversion_quality` (single-axis; the gap)
- `pipeline/source_quality.py` — deterministic S4 source-quality stamp/gate
- `pipeline/verify_record.py` — **S5 fail-closed `source_quality` consumer** (T-390 Option B)
- `pipeline/stage4_merge.py` — classification prompts + `validate_classification`
- `pipeline/taxonomy_manager.py` — dynamic canonical taxonomy (counter table + promotion)
- `pipeline/schemas.py` — schema literals + `match_to_canonical` + `validate_discipline_domain`
- `pipeline/stage2_extract.py`, `pipeline/stage5_verify.py`, `pipeline/stage6_commit.py`
- `pipeline/omlx_call.py`, `pipeline/model_lazyload.py`, `pipeline/parallel.py`

**Governance / orchestration:**
- `CONSTITUTION.md` (§0 C1–C28), `MISSION.md`, `DECISION-LOG.md`, `MASTER-TASK-REGISTER.md`
- `governance/AGENT_RULES.md` (working rules + harness facts + delegate rules + models + supersession history)
- `governance/MUTATION_JOURNAL.jsonl` + `scripts/gov_sync.py` (event-sourcing + derived faces)
- `governance/buglog.md` (1593 bugs), `governance/CONTEXT_INDEX.md`
- `scripts/recompute_decision_summary.py`, `scripts/task_register.py`, `scripts/lib/decisions/route_mint.py`

**Specs (draft design specs — read for open work):**
- `specs/r5_verifier_seat.spec.md` (R5 seat, D-3641)
- `specs/journals_notes_admission.spec.md` (D-3643)
- `specs/corpus_alignment_additive_pass.spec.md`, `specs/governance_restructure.spec.md`, `specs/run_level_code_fingerprint.spec.md`

**Key decisions to read first:** D-2323 (ontology), D-2128 (route→content_type), D-2094 (cluster-before-extract), D-2298 (DeBERTa-only), D-316/D-2620/D-2626 (discipline singular + non-contamination), D-2066 (dynamic taxonomy auto-replacement), D-3641 (R5 seat, PLANNED), D-3642 (Skywork license resolved), D-3643 (journals:notes admission), D-3041/D-3499 (goose harness / two roles).

---

## 11. Deliverable format

Return findings as a numbered list, each with: **[SEVERITY: critical/major/minor]** · **[CATEGORY: gap/conflict/blindspot/mismatch/misalignment/failure/drift/contamination/leak/bloat/future-tax/bottleneck/improvement]** · **file(s) + line/decision ID** · **one-line evidence** · **SMART recommendation with a verdict (ADOPT/ADAPT/REFERENCE/UTILIZE) and quality-risk rating**.

Then close with:
1. A **prioritized action list** (top 10) ordered by impact on **accuracy → cost → speed**.
2. A short **"is this coherent, future-proof, reliable, streamlined?"** verdict per layer (pipeline / governance / scaffold / orchestration).
3. Anything you found that **I (the operator) should cross-examine in turn** — disagreements with Maxwell's current design, or claims you could not verify.
