# MARKET RESEARCH CROSS-EXAMINATION — 2026-11-27

> Verify-not-recall. Every register fact below was re-read THIS turn from config/task_register.yaml,
> config/decisions.yaml, config/ingest_identity_gate.yaml, and governance/bug_status.json.
> Every external claim carries a URL from one of 8 parallel research delegates; anything I could not
> independently ground is flagged UNVERIFIED. This file cross-examines the pipeline stage-by-stage
> against best practice, peer-reviewed literature, and open-source repos — to surface hidden
> blindspots, gaps, conflicts, unidentified risk surfaces, hidden errors, and failure modes.

---

## 0. DELEGATE DRIFT/SLOP REVIEW (standing instruction)

8 delegates ran in parallel (free-tier DuckDuckGo + curl page-extraction). Verdict per delegate:

| Stream | Delegate | Grounding | Drift/Slop |
|---|---|---|---|
| S0 conversion | 20261127_6 | PyMuPDF/GROBID/provenance, all URL'd | PASS — 1 DeepWiki wording flagged UNVERIFIED |
| S1.3/S1.5 dedup+cluster | 20261127_7 | SemDeDup/NeMo/MinHash/ROOTS/RedPajama, URL'd | PASS — D4 threshold + text-dedup upstream URL flagged |
| S2 extraction | 20261127_2 | Outlines/spaCy-LLM/GLiNER/arXiv 2408.04667, URL'd | PASS — no cross-doc convergent-claim library found (flagged) |
| S4 merge/classify | 20261127_4 | Splink/Fellegi-Sunter/blocking/truth-discovery/HTC, URL'd | PASS — cosine 0.92 as a number unverified (flagged) |
| S5 verify | 20261127_3 | SummaC/TRUE/AlignScore/MiniCheck/SelfCheckGPT/entropy, URL'd | PASS — no ECE-of-NLI paper found (flagged) |
| S6 commit | 20261127_8 | Snowplow/IPFS/DVC/Splink/Wikidata/Delta, URL'd | PASS — Delta/MLflow mechanics snippet-only (flagged) |
| governance/rails | 20261127_1 | Nygard/AWS/MADR/NeMo/LangChain guardrails, URL'd | PASS — 2 paywalled snippet-only (flagged) |
| scaffold/context | 20261127_5 | Context-eng survey/Anthropic/Letta/LangGraph/MCP/drift, URL'd | PASS — "Agent Drift" arXiv 2601.04170 (42%/3.2×) is delegate-sourced, NOT independently re-verified |

**Verdict: no material drift.** No delegate fabricated a claim about THIS repository (all repo-internal facts
were supplied by me and they mapped to them, not asserted them). The only number I will not treat as settled
is the "Agent Drift" 42% success-drop figure — treat as directional, not canonical.

---

## 1. CROSS-CUTTING FINDINGS (recurring across stages — highest leverage)

### C1 — `temp=0.0` is NOT a reproducibility guarantee (constitution-level hidden error)
Iron rule R7 says "temp=0.0 on all generation scripts". The S2 delegate surfaced **arXiv 2408.04667**
(Atil et al., "Non-Determinism of 'Deterministic' LLM Settings"): temp=0 yields **accuracy variation up to 15%
across runs, best-vs-worst gap up to 70%, and "none of the LLMs consistently delivers … identical output
strings."** https://arxiv.org/abs/2408.04667
- **Hidden error:** R7 is framed as a determinism guarantee. It is only a *variance-reduction* measure. A
  generation script at temp=0 can still vary row-for-row (T-468 already names this for S2, but the deeper
  point is that the IRON RULE itself is a partial truth).
- **Fix:** a determinism HARNESS, not temp=0 faith — run N=10 over a fixed sample, report TARr@N / TARa@N
  (raw + parsed agreement) from github.com/breckbaldwin/llm-stability. Pin gen_model/quant/commit (R14 already).
  Folds into **T-468** (S2 not proven reproducible) and **T-383** (S2 gold set).

### C2 — Self-referential verification is the root defect, corruption is a symptom
T-390's own title names it: "the **self-referential verifier** can re-certify them." The S5 delegate confirms
the mechanism: an NLI verifier that checks a claim against the **same passage it was extracted from** entails
by construction — even on CLEAN source. SelfCheckGPT-NLI compares a claim to *re-sampled generations*, not the
source (https://arxiv.org/abs/2303.08896); FActScore and RARR ground against an *independent* corpus/retrieval
(https://arxiv.org/abs/2305.14251, https://arxiv.org/abs/2210.08726).
- **Implication:** T-390 (read the source_quality stamp) is NECESSARY but NOT SUFFICIENT. Even after the stamp
  is read, S5 still verifies against the extraction passage. The fix has two parts: (1) quarantine on the stamp
  BEFORE NLI (T-390), and (2) verify against the full clean document or an independent re-retrieval, not the
  extraction passage. Part (2) is NOT yet a register row — fold into T-390 rather than mint new debt.

### C3 — "Union, don't drop" is the industry consensus across S1.5, S4, AND S6
Three delegates independently converged on the same pattern:
- **S1.5:** NeMo Curator SemDeDup `perform_removal=False` tag-only mode; RedPajama keeps deduped + quality-signal
  docs as **separate artifacts** (dedup as provenance, not deletion). https://docs.nvidia.com/nemo/curator/curate-text/process-data/deduplication/semdedup
- **S4:** Splink models linkage as clustering into connected components (union-find), every member survives
  (https://moj-analytical-services.github.io/splink/index.html); truth discovery *retains conflicting values
  with provenance* instead of discarding the low-confidence copy (https://arxiv.org/abs/1505.02463).
- **S6:** Wikidata merge emits a dereferenceable redirect, never a silent drop (https://www.wikidata.org/wiki/Help:Merge).
This validates **BUG-1752** (S4 dedup drops loser + witnesses), **BUG-1751** (orphaned supersede counter), and
extends the same critique to S1.5. One fix family: `{cluster_id, source_ids[], is_duplicate}` union + tombstone/redirect.

### C4 — Provenance/citation tracing is the recurring fix for lineage loss
VeriTrail (hallucination detection + provenance tracing, https://www.microsoft.com/en-us/research/blog/veritrail-detecting-hallucination-and-tracing-provenance-in-multi-step-ai-workflows/),
FActScore (atomic facts scored against an independent source), RARR (retrofit attribution), MLflow lineage
columns (https://mlflow.org/docs/latest/ml/dataset/), and truth-discovery source-reliability bookkeeping
(https://arxiv.org/abs/1505.02463) all point the same way: **content-address IDs + per-stage reconciliation**.
This is the grounding for **T-418** (1,616 S2 fb_ids never reached S4), **T-424** (4 IDs absent everywhere),
**T-407** (per-evidence-passage provenance at S2), and **T-410** (prove S4→S5→S6 lineage).

### C5 — Record linkage must be BLOCK-SCOPED, never whole-table
Splink + the blocking/filtering survey (https://arxiv.org/abs/1905.06167) mandate: scope comparisons via
blocking keys, and "block cleaning" to purge quarantined/low-quality entries from blocks. This is a 1:1 map to
**BUG-1750** (unscoped incumbent lookup → 1,243/4,251 refused, 406 by a QUARANTINED row).

### C6 — Governance: deterministic rails + ADR-derived next steps (not memory)
AWS ("when the team accepts an ADR, it becomes immutable … a new ADR supersedes",
https://docs.aws.amazon.com/prescriptive-guidance/latest/architectural-decision-records/adr-process.html) and
Nygard (https://cognitect.com/blog/2011/11/15/documenting-architecture-decisions) both specify a **Consequences**
(+ "Considered Options"/"Alternatives") field — which is exactly what a script should parse to derive next steps.
LangChain's "deterministic guardrails" (rule-based regex/checks) vs "model-based guardrails"
(https://docs.langchain.com/oss/python/langchain/guardrails) is the mechanical answer to the behavioral-only debt
rule. Grounds **T-207** (rail consolidation), **T-446** (fail-open census), and the "codify behavioral vs
enforced" gap.

### C7 — Context: versioned checkpoints + wire-or-delete census + scored drift gate
LangGraph checkpoints (immutable snapshots, time-travel) map the recall-map/handoff to a checkpoint store
(https://reference.langchain.com/python/langgraph/checkpoints). MCP's declare/answer contract
(https://modelcontextprotocol.io/docs/2026-07-28/learn/architecture) formalizes "a listed-but-dead tool is a
broken capability contract." Grounds **T-158** (context diet), **T-165** (32 dead files), **T-152** (declaration
with no reader).

---

## 2. PER-STAGE CROSS-EXAMINATION

### pre-S0 — corpus/library + identity door
- **Register (re-read this turn):** LIBRARY 1,281 files / 1,256 distinct digests (25 books twice); BESIDE 445;
  DOOR 444 digests; already-converted-by-content 160; WORKLIST **1,096 distinct library works converted by
  nothing** (T-375, a READING not a name-scan). Identity door D-2997 (ingest_identity_gate.yaml): `action:
  defer_new`, `points: [pre_s0, pre_s1_5]`, identity = `pipeline/book_metadata.py::compute_source_id`
  SHA-256(author|title) (D2176/D2308).
- **Blindspot/gap:** the door is **identity-only** (author|title). A text-level duplicate with a different
  author/title **passes** it — that is BUG-780 "one-text-two-names" (530/1393), only caught much later at
  corroboration collapse. Identity is necessary-not-sufficient.
- **Unidentified risk surface (NEW):** the 1,096 worklist is UNVERIFIED — "converted by nothing" = no shape
  gate, no probe, no census has run. And the door **defers-never-deletes**, so a deferred bad file can sit
  indefinitely with no quality verdict and no re-admission trigger. There is no loop that runs the census over
  deferred files.
- **Hidden error (NEW, cross-cutting C1 applies):** `compute_source_id = SHA-256(author|title)` depends on
  LLM-extracted metadata (S0.5). Because temp=0 is not deterministic (C1), the SAME book can get a DIFFERENT
  source_id across runs if author|title extraction wobbles → identity-key instability at the door itself.
- **Market grounding:** Splink/Fellegi-Sunter for identity when no exact key exists
  (https://moj-analytical-services.github.io/splink/index.html); suffix-array/substring dedup for text-level
  (https://github.com/togethercomputer/RedPajama-Data).
- **Grounded fix:** T-375 (worklist in bytes) + SPEC A/B/C (identity + text + prefer-higher-quality comparator,
  `specs/source_duplicate_scenarios.spec.md`) + T-399 (S0.5 metadata over no-metadata rows).

### S0 — conversion (shape gate → content gate)
- **Register:** `verify_artifact` is a SHAPE gate (size ≤8MB + no data:image); `max_failed_ratio: 0.0` fails the
  whole run on one failure; `docling_budget_s` is a TIME-ALLOWANCE knob, NOT a corruption filter; corruption
  census wired at S4, not S0 (stage0_convert.py has ZERO source_quality refs — verified prior turns).
- **Blindspot (the 60h):** shape can't see scrambled/soft-hyphen/U+FFFD/markup/page-glue. Corrupt bytes get
  converted→chunked→embedded→extracted before the cheap classifier holds them.
- **NEW depth (S0 delegate):** two-column reading-order scrambling is a **LAYOUT** defect no character taxonomy
  can see — T-393's own title confirms "the two-column class no character taxonomy can see". The deterministic
  counter is PyMuPDF `columnboxes`/`pymupdf4llm` reading-order (https://github.com/pymupdf/pymupdf4llm), GROBID
  coordinate extraction (https://grobid.readthedocs.io/), and `TEXT_DEHYPHENATE` + `TEXT_CID_FOR_UNKNOWN_UNICODE`
  flags (https://pymupdf.readthedocs.io/en/latest/app1.html) to make U+FFFD emitters and soft-hyphens detectable
  AT conversion time.
- **Grounded fix (front-load, $0 GPU):** T-393 (block-geometry refusal at conversion) → T-396 (provenance stamp)
  → T-390 (wire the stamp consumer) → T-412 (structural scrambled detector, the gap the passage gate can't close).

### S0.5 — metadata extraction
- **Register:** `stage0_5_extract_metadata.py` author/title via LLM. T-399 = run S0.5 over census rows with no
  metadata record. Door comment: "the identity screen is stronger after S0.5 (author|title exists)".
- **Conflict/risk:** the door is WEAK at pre_s0 (no author/title yet) and STRONG at pre_s1_5 — this asymmetry is
  why the identity gate has two declared call points. But the metadata is LLM-generated → C1 (temp=0
  non-determinism) means the identity key's stability rests on an unstable extraction.
- **Grounded fix:** T-399 + constrained generation (Outlines/instructor typed schema,
  https://github.com/dottxt-ai/outlines) for the author|title extraction — pin the schema, shrink format variance.

### S1.3 — prefilter (recall-cut vs noise-cut)
- **Register:** BUG-1747 — "THIS RULE IS A RECALL CUT ON THIS CORPUS, NOT A NOISE CUT. KEEP IT UNFED."
- **Market verdict:** the distinction is only measurable against a **labeled in-domain holdout** scored on
  precision AND recall separately (Springer "Evaluation of Document Deduplication Algorithms",
  https://dl.acm.org/doi/10.1007/978-3-031-82481-4_27; D4 memorization cost, https://arxiv.org/abs/2107.06499).
- **Verdict:** the existing "keep unfed" posture is CORRECT. Add the recall axis as the measurement that proves it.

### S1.5 — embedding cluster + dedup
- **Register:** FAISS cosine k=50, reciprocal-NN 0.75, Louvain, source_diversity ≥2. Chunk space is a FROZEN
  INVARIANT (D-3500/T-413 grow-by-addition). segment_id survives only 57.6% across checkpoints.
- **Blindspot (NEW):** embedding dedup is chunk-boundary-dependent (growlix/sem-dedupe averages per-chunk vectors
  https://github.com/growlix/sem-dedupe) — so semantic identity is only as stable as the chunker, which is the
  57.6% problem. Exact SHA-256 dedup and embedding dedup live on TWO drifting chunk spaces.
- **Grounded fix:** move near-dedup to document/substring level (suffix-array/SimHash on normalized text), leave
  chunk space frozen; tag-don't-delete with `union source_ids`; this is exactly T-380's gate — "proving the S1
  global dedup cannot silently drop a work."

### S2 — extraction
- **Register:** T-468 (not proven reproducible, "row-for-row is a property of the MODEL"), T-418 (1,616 fb_ids
  never reached S4), T-424 (4 IDs absent everywhere), T-383 (gold set), T-402 (excerpt boundary in prompt).
- **Market verdict:** constrained two-axis enums via Outlines/spaCy-LLM/GLiNER (https://github.com/explosion/spacy-llm,
  https://github.com/urchade/GLiNER) to stop content_type/extraction_type conflation; C1 determinism harness for
  reproducibility; FActScore atomic-fact gold eval with judge≠generator (R5); VeriTrail provenance for lineage.
- **Grounded fix:** content-address fb_id + stage-boundary reconciliation (closes T-418/T-424); determinism
  harness (T-468); atomic gold eval (T-383).

### S4 — merge + classify
- **Register:** BUG-1752 (dedup at cosine ≥0.92 drops loser + witnesses); BUG-1750 (unscoped incumbent lookup);
  depth axis missing from atlas.
- **Market verdict:** Splink union-find → union, never hard-delete; blocking key + purge-quarantined (C5);
  truth discovery → retain conflicting values with provenance; HTC (https://www.mdpi.com/2079-9292/13/7/1199) →
  hierarchy-aware metrics for the depth axis (flat accuracy is misleading on a hierarchy).
- **Grounded fix:** union + tombstone/redirect (BUG-1752); block-scoped lookup with `status != quarantined`
  (BUG-1750); surface depth axis in atlas + hierarchical precision/recall/F1.

### S5 — verification
- **Register:** T-390 — "S5 and S6 must consume source_quality, or … the self-referential verifier can
  re-certify them." Measured 286/286 SCRAMBLED FBs passed S5. stage5_verify.py has ZERO source_quality refs.
- **Market verdict:** SummaC (https://arxiv.org/abs/2111.09525) / AlignScore (https://github.com/yuh-zha/AlignScore)
  / MiniCheck (https://arxiv.org/abs/2404.10774) / FactCC (https://arxiv.org/abs/1910.12840) are trained on
  *synthesized contradictions* and don't default to entail on noisy input; SelfCheckGPT-NLI (multi-sample
  agreement) + semantic entropy (https://www.nature.com/articles/s41586-024-07421-0) provide a genuine abstain
  signal; SummaC reaches only 74.4% balanced accuracy → even the best NLI is an imperfect discriminator.
- **Grounded fix (two parts):** (1) read the stamp and quarantine BEFORE NLI (T-390, zero-cost); (2) break
  self-reference — verify against the full clean document or independent re-retrieval, not the extraction
  passage (C2, fold into T-390). Optional upgrade: replace raw DeBERTa with a trained fact-checker (MiniCheck/
  AlignScore) or add a SelfCheckGPT/entropy abstain arm.

### S6 — commit + concept canonicalization
- **Register:** BUG-1751 (concept_supersede_review is a counter no module reads); concept_key generation-invariant
  vs fb_id generation-sensitive (D-3118, Phase A 7,640/7,640, Phase B open); source_quality vs classification_status
  are SEPARATE columns; D-2933 rule V (never rewrite an existing row).
- **Market verdict:** Snowplow supersede-vs-patch (supersede = new version, patch only pre-commit,
  https://docs.snowplow.io/docs/fundamentals/schemas/versioning/); IPFS/DVC content-addressable identity
  (https://docs.ipfs.tech/concepts/merkle-dag/); Wikidata merge → dereferenceable redirect (https://www.wikidata.org/wiki/Help:Merge);
  Fowler parallel-change for separate columns (https://martinfowler.com/bliki/ParallelChange.html); Splink
  blocking for Phase B embedding-recall calibration.
- **Grounded fix:** emit a dereferenceable supersede row (not a counter) — fixes BUG-1751; derive concept_key
  from a content hash of the normalized payload, keep fb_id as locator; Phase B via Splink blocking + calibrated
  match probability.

---

## 3. NEWLY-SURFACED HIDDEN RISKS (not yet register rows — flag, do NOT mint yet)

1. **R7 temp=0 is a partial truth** (C1). The iron rule's wording overclaims determinism. → fold into T-468.
2. **S5 self-reference persists on CLEAN source** (C2). T-390 covers the stamp; the "independent evidence" arm
   is not yet a row. → fold into T-390.
3. **Identity-key instability from LLM metadata** (pre-S0, C1 × compute_source_id). The door's key is only as
   stable as S0.5's LLM extraction. → fold into T-399 + determinism harness.
4. **Deferred files get no census loop** (pre-S0). The door defers-never-deletes with no quality re-admission.
   → fold into T-375/T-393 (run census over deferred before re-admission).
5. **S1.5 embedding dedup is chunk-boundary-dependent** (S1.5). Semantic identity rides the unstable chunker. →
   fold into T-380.

None of these need a net-new bug — each folds into an existing open task, honoring the debt rule
("may not leave the bug register bigger than it found it").

---

## 4. RE-DERIVED CRITICAL NEXT STEPS (register-grounded, front-loading no-waste)

Ordered by leverage × waste-avoidance (not memory — each cites the open row):

1. **T-393 + T-390 + T-412 together** — refuse garbage at S0 (block-geometry, $0 GPU) and wire the stamp into
   S5/S6 so corrupt rows are excluded, not re-certified. This is the single "60h fix" front-load.
2. **T-396** — S0 provenance stamp (prereq for T-398 and dedup).
3. **T-375 + T-380** — corpus pass in bytes/digests, after proving S1 dedup cannot drop a work (C3 union fix).
4. **T-399** — S0.5 metadata over no-metadata rows (closes identity-door weakness).
5. **T-468 (+ C1 harness)** — prove S2 reproducible with TARr@N/TARa@N, before more extraction burns compute.
6. **T-418 + T-424** — fb_id lineage reconciliation (drive conservation ceiling to 0).
7. **T-398** — re-extract 19 DIRTY_LOSSY books (zero downloads).
8. **Governance (T-207 + C6)** — consolidate rails into ~12 invariants; make next-step derivation mechanical
   from ADR "Consequences"; wire-or-delete census (T-165/T-152).

**Owner decision still open:** proceed to implement T-390 (+ fold-in C2) now, or first run the deeper 9-stage
verification (each stage's register rows re-read against its research finding) before any write. The market
research (option b) is now DONE and grounded; implementation is the remaining choice.
