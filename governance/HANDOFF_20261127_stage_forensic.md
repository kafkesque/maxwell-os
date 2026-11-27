# HANDOFF — Stage-by-stage forensic + market research (2026-11-27)

> **Purpose:** anti-drift anchor for a multi-turn job. Every user question is inventoried below;
> every "VERIFIED" fact carries file:line evidence (read THIS turn, never recalled).
> Update this file at the end of every turn. Do NOT re-derive state from memory.

## OWNER'S STANDING INSTRUCTIONS (bind every turn)
- At each instruction: DO NOT assume / recall from memory — VERIFY (read files, run scripts).
- Approach from a senior agentic / RAG / system knowledge architect + principal software engineer POV.
- Delegate market research to free-tier APIs + local LLMs IN PARALLEL; factor each LLM's context-window,
  reliability, tool-calling, long-context ability. Review EVERY delegate output for slop/drift before relaying.
- For each stage/aspect/mechanism/rule/logic: FIRST identify conflict / blindspot / gap-risk / hidden-conflict /
  error-issue surface, THEN market-research the best-available methods/literature/repos to cross-examine.
- Create handoffs so no context/results are lost.
- Deliver noob-proof explanations for EVERY stage so the owner never re-asks.

## KEY CONSTRAINTS (VERIFIED)
- **BUG-1181:** no second LOCAL model may be loaded while the engine runs. External API research = unblocked.
  The single-source S2 leg is RUNNING (stage2_extract.py --only-single-source). Do NOT start a local LLM.
- **R5 gate:** deep-tier script edits need APPROVE from gpt-oss-20b-MXFP4-Q8 (Generator≠Verifier).
- **gov_sync.py** is the ONE writer for user-facing faces (DECISION-LOG.md, MASTER-TASK-REGISTER.md,
  governance/buglog.md, agent/session_seed.yaml). Re-run `--apply` after any register change.
- **Registers:** decisions = config/decisions.yaml (LIST of 1,736 dicts, NOT keyed by id).
  bugs = governance/buglog.md (1,593: 426 open/1165 closed/2 held). tasks = config/task_register.yaml
  (286: 165 done/120 open/1 rule). **120 open tasks (NOT 119).**

## LIVE NUMBERS (VERIFIED this turn)
- 1,736 decisions · 1,593 bugs (426 open) · 120 open tasks (MUST 34 / SHOULD 82 / WORTH 4).
- DB: 7,649 FBs (PASS 4,514 / QUARANTINE 3,135). S2 single-source leg RUNNING; checkpoint 7,887 rows.

---

## QUESTION INVENTORY + STATUS  (legend: ✅answered+verified · 🟡answered-needs-re-read · ⬜not-yet-answered)

### I. GOVERNANCE MESS + one-YAML-per-register
- ⬜ Why is governance/ a mess (1,068 files: .DS_Store, .taxonomy_emb_v5.npz, 50×HANDOFF, 43×SESSION, 40×FORENSIC,
  37×ANCHOR, 25×ADMISSION_PLAN_* duplicated .json/.md/.fold.json/.keep.rows).
- ⬜ Cross-examine best practices (one YAML per register + MD faces). **GAP: bugs are MD-first (buglog.md), NOT
  YAML-first — only decisions/tasks are YAML-first. This asymmetry is the incoherence.**
- ⬜ State tracking coherence (open/ratified/resolved/superseded/planned/…).
- ⬜ Cleanup + ontology + safe-delete guardrails (ADMISSION_PLAN_*, HANDOFF/SESSION/ANCHOR).

### II. STAGE-BY-STAGE (all need noob-proof + risk surface + market research)
#### S0 CONVERT — ✅ FULLY answered (turn 2)
- budget `bytes` = TIME-ALLOWANCE knob, NOT corruption/download filter ✅ (Q1a)
- corruption/timeout detection = 5 layers (budget_expired, container_unreadable, verify_artifact, probe, census) ✅ (Q1b)
- 1,096 = T-375 unconverted worklist, NOT folders ✅ (Q1c). 45 textless = image-only scans, NOT corrupt ✅ (Q1d).
- malformed-conversion scenarios + prevention ✅ (Q2)
- duplicate-slip scenarios (7 named) ✅ (Q3). dedup location (identity@door vs text@collapse) ✅ (Q4)
- source dedup location ✅ (INGEST DOOR, config/ingest_identity_gate.yaml#D-2997, NOT S0)
- short-text 250/17,994 rule + BUG-1423 status ✅ (BUG-1423 FIXED 2026-11-12; stage1.min_retention_pct:30.0)
- max_failed_ratio:0.0 + conversion_budget.basis ✅ (**basis is `bytes`, NOT "the work itself"**)
- dedup should NOT happen at S0 (future-tax) ✅ (Q4: author|title unknown reliably pre-S0)
- where books download → pen → S0 flow → education folder ontology → .md lifecycle ✅ (acquisition.yaml pens.land=education_inbox; ingest_identity_gate.yaml source_library.placement.pens; BOOK-FOLDER-ONTOLOGY archive)
- "pre-S0 everyday market research not in visualization" 🟡 (3 research roles explained Q5; visualization still to build)
- 🟡 market research (S0/accumulation) — delegation plan ready, unrun.

#### S0.5 METADATA — 🟡
- canonical work id ✅ = compute_source_id = SHA-256(author|title) (D2176/D2308, pipeline/book_metadata.py).
- D-3447 ✅ (decision text read). **CORRECTION: 1096 ≠ D-3447 population.** 1096 = T-375 "1,096 distinct library
  BYTES converted by nothing". D-3447 measured 103 PDF candidates (42 read text p3-12, 45 textless, 3 borderline).
  The "45 textless" is out of 103 PDF candidates, NOT out of 1,096 works. VERIFIED conflation in owner's question.
- how many works processed S0-S1.5 ⬜ (needs corpus census read).

#### S1 CHUNK — ✅ mostly answered
- chunk logic ✅ (stage1_chunk.py: split \n\n → pack paragraphs to 300 words w/ 50 overlap; heading split;
  word-sliding if single paragraph). chunk_size_words:300, overlap:50, min_chunk_words:10.
- paragraph-aware ✅ / sentence-aware ❌ (word-based within paragraph; a chunk CAN span paragraphs).
- SHA-256 exact dedup ✅ (hash each chunk; identical text deduped across run).
- min/max ✅ (min 10 words, target 300, overlap 50; no hard char/sentence cap).
- "every batch re-cuts segments" ✅ (Q7: segment_id survives 57.6%; D-3500 rule 4 = frozen invariant, add never re-chunk).
- captions/alt-text prefilters (BUG-1743 OPEN) ✅ — figures stripped from text; must be read from .md not
  checkpoint; image↔segment correlation = separate post-hoc process, NOT built yet (gap).
- figure/image/diagram correlation ✅ (Q8: T-403 MUST bind figure_refs; T-404 SHOULD EmbeddingGemma-2; T-405 WORTH ColQwen2).
- rerun S0-S2 vs post-hoc ✅ (Q9: 29 broken books re-run; additive pass; zero churn for intact).
- "250 words passes with almost nothing" ✅ (BUG-1423 retention ladder, flags not fixes).

#### S1.3 PREFILTER — ✅ mostly answered
- heuristic markers = causal/definitional/procedural (stage1_3_prefilter.py#89-161 has_principle_markers).
- "KEEP IT UNFED" ✅ (BUG-1747: measured RECALL cut not noise cut → flag false in config/filtering.yaml).
- content-aware semantic prefilter ✅ (Q10: KEEP IT UNFED BUG-1747 recall cut; semantic filter not built = market-research deliverable).
- S1.3 prefilter NOT used by research lane + research does NOT transit pipeline ✅ (Q11, verified grep empty).
- S2 anti-slop correlation 🟡 (summary gate + passage gate — need to map to S1.3).

#### S1.5 EMBED+CLUSTER — ✅ answered (knobs verified)
- FAISS IndexFlatIP cosine → R-NN (reciprocal nearest-neighbor) edges → Louvain.
- threshold 0.75 = cosine sim for R-NN edge. k=50 = KNN neighbors. max 500 = max cluster (measured max 1,111).
- min diversity 2 = distinct source_ids (works) for is_convergent. singleton = no R-NN edge ≥ threshold.

#### S2 EXTRACT — 🟡 (three legs verified; classification Q open)
- convergent leg = principle ONLY vs single-source/singleton = all 5 types (VERIFIED prior).
- "convergent process_template never PRODUCED" — re-evaluate ⬜ (BUG-231 deep Q).
- content-type classification in S2 vs S4 ⬜ (market research — this is item (a)).
- anti-slop gates: summary gate + passage gate (mechanical) ✅ concept; "generic description" classifier ⬜.

#### GATES (S0-S2-S4-S5-S6) — 🟡
- BUG-1471 ✅ (evidence eligibility allow-list at S2 write time; TOC/page-number/image-residue dropped).
- BUG-1465 ✅ (scrambled-source blind spot; fixes at S4 intake; corruption not repaired).
- Resume Contract + Code Fingerprint + "FBs are the record, sidecars are optimization" ✅ concept.
- BUG-614 ✅ RESOLVED (stage-code fingerprint). BUG-1745 ✅ FIXED (finished-leg terminal state).

#### S4 MERGE+CLASSIFY — 🟡
- depth classification ✅ (depth_classes.yaml: universal/cross-domain/domain/specialized; epistemic scope).
  **VISUALIZATION GAP: depth axis not in atlas.yaml yet.**
- BUG-1752 ✅ (S4 dedup drops loser+witnesses, cos≥0.92, no source_ids union).
- raw vs canonical domain/discipline ⬜ (need read domain_anchors.yaml / label_provenance.yaml / depth_domain_contract).
- multi-domain logic ⬜. name normalization ⬜. D-2069 name uniqueness (name-only vs body-aware) ⬜.

#### S5 VERIFY — 🟡
- pass/quarantine/refuse criteria ⬜ (need read stage5_verify.py + practicality.yaml).
- transferable vs theoretical principle + "20-sec rule" ⬜.
- DeBERTa-v3-large NLI only, fail-closed ✅ (from summary; re-read to confirm).

#### S6 COMMIT — 🟡
- D-2933 rule V ✅ (commit verification-scoped; never rewrites existing row; S4 owns ontology, S5 provenance).
- BUG-1750 ✅ (incumbent lookup unscoped; quarantined/tombstone rows veto fresh extraction; 1,243/4,251).
- refute/quarantine/approve decision location ⬜ (S5 sets verification; S6 writes only S5-owned cols).

#### 3.2 CONCEPT GATE + SERVING + ACCUMULATION — 🟡
- D-3118 concept gate ✅ (concept_key generation-invariant vs fb_id generation-sensitive; Phase A landed 7640/7640;
  Phase B embedding-recall open).
- BUG-1750 LOSS ✅ · BUG-1751 NOT WIRED ✅ (supersede_review counter+receipt, no module reads) ·
  D-2951 dedup gate ✅ (same name+work+convergent = duplicate, linked+quarantined never deleted) · MERGE GATE 🟡.
- serving gate ✅ (serving_gate.yaml: status = f(verification) ONLY, D274a).
- accumulation pass ✅ (accumulate.yaml D-3117: mode=report, never --apply; is_convergent_scope=all).
- evidence tier ⬜.

### III. NEW-BATCH SCENARIOS + EVOLUTION + LIFECYCLE COMBOS — 🟡
- 5 scenarios ✅ (atlas.yaml). Exhaustiveness proof of content-type × extraction-type × batch × lifecycle ⬜.
- market research for accumulation ⬜.

### IV. GOVERNANCE RAILS
- 2.1 preflight ✅ (fires on change; preflight_commit.py).
- 2.2 code fingerprint ✅ (BUG-614 stage-code drift guard; checkpoint bound to code).
- 2.3 R5 Generator≠Verifier — gpt-oss-20b window too small (BUG-1573) → is verifier reliable ⬜ (market research).
- 2.4 gov-sync — append-only confusion / small-window LLM ⬜ (market research).
- 3.1 protected files / append vs better option ⬜.
- 3.2 registers (1,736/1,593/120 — tracked correctly? all bugs actually bugs?) ⬜.
- 3.3 buglog (MUST/SHOULD/WORTH for decisions/tasks/research too) ⬜.
- 3.4 committed plan (why only pipeline next steps; frozen-in-time) ✅ partially (COMMITTED_PLAN.yaml IS current
  mtime 2026-11-27; owner-facing faces are census restatements not strategic order; governance/debt/cleanup
  NOT admitted into the ordered home).

### V. MASTERPROMPT.md rewrite + Claude/ChatGPT/Kimi eval prompt — ⬜
- MASTERPROMPT.md STALE (448 decisions, old model stack, no 3-leg S2). Needs full rewrite.

---

## VERIFIED FACT LEDGER (file:line evidence)

### S0
- budget formula: `docling_budget_s` = `docling_floor_s(300) + int(docling_per_mb_s(40) * size_mb)`,
  capped `[docling_floor_s, docling_ceiling_s(1500)]` (stage0_convert.py#205-218).
- `conversion_budget.basis: bytes` (config/pipeline_config.yaml#556) — the owner's "basis: the work itself"
  is the DESCRIPTIVE comment (#554 "computed FROM THE WORK"), NOT the literal value.
- Wim Wenders refusal (287.28s vs flat 180s) = the motivating case (config/pipeline_config.yaml#549-552).
- max_failed_ratio:0.0 = whole run fails if ANY conversion fails (stage0_convert.py#1009,1134).
- dedup = INGEST DOOR (config/ingest_identity_gate.yaml: D-2997, action:defer_new, new_file_definition:
  absent_from_metadata_cache, points:[pre_s0, pre_s1_5]). Failure class `deferred_for_identity`.
- compute_source_id = SHA-256(author|title) (pipeline/book_metadata.py, D2176/D2308).
- quality check = RECEIPT FIELD (quality_status), NOT admission gate (config/pipeline_config.yaml#660).
- artifact shape declared: image_export_mode placeholder, max_embedded_images 0, max_artifact_mb 8
  (config/pipeline_config.yaml#604-610).

### S0.5 / D-3447
- D-3447: probe_text_layer reads probe_pages(2) then probe_window_pages(12) before image-only verdict;
  skipped receipt carries `probe` identity; verdict re-opened if grounds moved.
- 103 PDF candidates: 42 text p3-12, 45 textless, 3 borderline 102-113 chars (D-3447 rationale).
- 1,096 = T-375 "distinct library BYTES converted by nothing" (task_register.yaml#5735, buglog.md#43162),
  NOT the D-3447 population.

### S1
- chunk_text: split \n\n → pack paragraphs to chunk_size(300) w/ overlap(50); single-para → word-sliding
  (stage1_chunk.py#124-155). split_on_headings preserves paragraph boundaries (#168).
- retention_reading + min_retention_pct:30.0 flags 12/933 (1.3%) (config/pipeline_config.yaml#666-678).
- passage_gate: U+FFFD zero-leak (fffd_max_absolute:0) (config/pipeline_config.yaml#680-700).

### S1.3
- has_principle_markers = causal/definitional/procedural (stage1_3_prefilter.py#151-161).
- KEEP IT UNFED = BUG-1747 recall cut (config/filtering.yaml#51).

### S1.5
- threshold 0.75, k=50, max 500, min diversity 2 (stage1_5_embed_cluster.py; threshold=R-NN cosine,
  diversity=distinct source_ids/works, is_convergent = sid_count >= min_diversity).

### Gates
- BUG-1423 FIXED 2026-11-12 (buglog.md#44093). BUG-1471 RESOLVED 2026-11-14 (#46160). BUG-1465 OPEN
  (remedies 1-2 done, corruption not repaired) (#45745). BUG-614 RESOLVED 2026-10-03 (#8417).
  BUG-1745 FIXED 2026-11-26 (#61692). BUG-1743 OPEN LOW (#61619). BUG-1750/1751/1752 OPEN 2026-11-26
  (#61945/#62005/#62027).

### S4/S5/S6/concept/serving/accumulate
- depth_classes.yaml: 4 classes (universal/cross-domain/domain/specialized), measures epistemic SCOPE.
- D-2933 rule V: S6 verification-scoped; commit never rewrites existing row (never_at_commit:true).
- serving_gate.yaml: status = f(verification) ONLY (D274a); PASS ⟹ factual.passed AND s5_reason not negative.
- accumulate.yaml D-3117: mode=report (never --apply), is_convergent_scope=all (owner option c),
  convergent_min_sources:2, merge_fields = 7 body fields, NEVER overwrite non-empty (D-2933 rule V).

## MARKET RESEARCH DELEGATION PLAN (free-tier + local, parallel, BUG-1181-safe)
Stages to research (each → independent delegate, review output for drift):
1. S0/accumulation: source dedup + document identity (DupDetector/SimHash/MinHash LSH; content-addressed
   ingest; exact-vs-near dedup; "keep highest-quality copy" policies).
2. S1.3/S1.5: semantic chunking + filtering (LangChain/LlamaIndex semantic splitter, late-chunking, context-
   aware segmentation, small-model relevance filtering for "transferable vs generic").
3. S2: content-type classification at extraction vs merge time (few-shot classifier vs post-hoc; label noise).
4. S4: entity/domain classification + multi-label + label normalization (weak supervision, Snorkel).
5. S5: NLI verification + factuality (DeBERTa vs alternatives; entailment calibration; abstention).
6. S6/concept gate: record identity + dedup at commit (blocking, LSH, vector dedup, tombstone handling).
7. governance/rails: rule-as-code vs behavioral; state-machine governance; append-only + snapshot compaction.
8. scaffold: agent handoff/context management (subagent graphs, memory compaction, skill libraries).

Each delegate MUST return: cited sources, concrete techniques, and a "should/must adopt vs reject" verdict.

## SECOND-PASS ANSWERS (VERIFIED 2026-11-27, turn 2) — owner's 13 questions, noobproof

> Every claim below was re-read from the file THIS turn. File:line evidence in the ledger above.
> The "3 market-research agents" the owner asks about are NOT my 8-stream plan — they are the
> RESEARCH LANE'S THREE DECLARED ROLES (D-3343): **researcher → evaluator → analyzer**.

### Q1a — is `conversion_budget.basis: bytes` a "fully downloaded / not corrupt" filter?
**NO. It is a TIME-ALLOWANCE knob, not a corruption/download filter.**
`docling_budget_s()` = `docling_floor_s(300) + int(docling_per_mb_s(40) * size_mb)`, capped [300,1500]
(stage0_convert.py#205-222). The PDF's BYTE SIZE decides how many SECONDS Docling gets. The reason is
D-3076/BUG-897: a flat 180s refused Wim Wenders (287.28s) — big scanned books need more time. `bytes` is
the *signal the allowance is derived from* (no page-count dependency, cross-platform C26). It says
NOTHING about whether the file is complete or corrupt. Corruption is a SEPARATE set of instruments (Q1b).

### Q1b — what actually detects corruption / truncated download / timeout?
FOUR separate layers, in order:
1. **Timeout** → failure_class `budget_expired` (converter didn't finish in its declared budget; remedy = MORE TIME, never a new copy).
2. **Container corruption** → failure_class `container_unreadable` (converter refused the container; "bytes pass a zip/PDF probe, so this is an AUTHORING defect, not a truncated download"). `no_output` (reported success, wrote nothing).
3. **Shape gate** → `verify_artifact()` (stage0_convert.py#548-586): refuses >8MB (max_artifact_mb) or any `data:image` base64 blob BEFORE the corpus sees it. This stops a layout dump / picture archive from being chunked as a book.
4. **Text-layer probe** → `probe_text_layer()` (stage0_convert.py#125-165): born-digital vs scan. Reads 2 pages, then 12 pages if ambiguous; <100 chars = image-only → SKIPPED (never OCR'd).
5. **POST-conversion, read-only** → `config/source_quality_census.yaml`: deterministic, no model, $0. Detects STUB (≤1000 bytes + big sibling), soft-hyphen U+00AD, U+FFFD replacement char, whitespace-loss joins ("ofthe"), page-number glue, markup leakage, two-column scramble. THIS is the corruption classifier. **GAP (T-390 OPEN): S5/S6 do NOT yet consume source_quality**, so a SCRAMBLED source can still be committed+served today.

### Q1c — what is 1,096?
**NOT a folder count. NOT the number of books.** It is T-375: "1,096 distinct library BYTES are converted
by nothing on this host" (corpus_landing.yaml + task_register.yaml#5735 + buglog.md#43162). = 1,096 distinct
SOURCE FILES (identified by their bytes) that S0 has never converted. The corpus is 1,490 works; 555 of them
have never been chunked (T-380). 1,096 is the unconverted worklist, NOT folders.

### Q1d — are the 45 textless (D-3447) images-only or corrupt?
**Images-only (image-heavy scans), NOT corrupt.** D-3447 measured 103 PDF candidates: 42 read text p3-12,
45 read NONE in 12 pages, 3 borderline (102/110/113 chars). The 45 are genuinely textless SCANS. The owner's
convert-text-only policy SKIPS them (never OCR'd) — they are "written off", not corrupted. Corruption is a
DIFFERENT class (SCRAMBLED/STUB/U+FFFD in source_quality_census).

### Q2 — S0 malformed-conversion prevention + remaining scenarios
PREVENTED by: `verify_artifact()` (size + embedded-image gate) + probe (scan-vs-text) + `resume_has_work()`
(existence + floor, not digest). STILL-POSSIBLE scenarios (NOT caught at S0 shape gate, caught LATER):
scrambled/two-column text (BUG-1465), soft-hyphen splits, U+FFFD char loss, markup leakage, page-number glue.
These pass `verify_artifact` (small, no data:image) but are caught POST-HOC by `source_quality_census` +
S1 passage gate (fffd_max_absolute:0). The MISSING link: S5/S6 consume source_quality (T-390 OPEN) — until
then corrupt sources can still be served as trusted knowledge.

### Q3 — all scenarios where duplicate source files slip into education folder
1. **Manual download** (owner drags into ~/Dropbox/education/inbox) — door only catches author|title match.
2. **Agent-triggered download** (acquisition lane `scripts/acquire.py fetch` writes into pen).
3. **Re-download after repair** (same book, new bytes → new source_id if author|title changed).
4. **Same text, DIFFERENT name** (BUG-780: 530/1,393 corroborated rows = ONE TEXT under TWO NAMES) — identity key misses it.
5. **Different format of same work** (epub vs pdf vs mobi of one book) — different bytes, same content.
6. **Noise-suffixed re-download** ("z-library.sk, 1lib.sk" tails) — door key strips marker but a genuinely new stem = new candidate.
7. **Same text, NO author** (notes/unnamed) — identity key SHA-256(author|title) fails with empty author.

### Q4 — WHERE dedup must happen (identity vs text level)
- **IDENTITY-level (author|title) = AT THE INGEST DOOR, pre-S0** (config/ingest_identity_gate.yaml, D-2997).
  `compute_source_id = SHA-256(author|title)`. `action: defer_new` (skip in place, loudly, recorded).
  "deferred at door" = the file is NOT converted; it's set aside with a named reason + owner-word requirement.
  S0's failure class `deferred_for_identity` names it. Points: [pre_s0, pre_s1_5].
- **TEXT-level (same content, different names / no name) = LATER, at corroboration collapse**
  (config/corroboration_collapse.yaml, BUG-780), NOT at S0 (future-tax: author|title isn't known reliably yet).
  **GAP: no "prefer higher-quality copy" comparator exists** — same text under two names is detected later
  but quality preference (keep epub over pdf, keep CLEAN over DIRTY) is NOT implemented.

### Q5 — the 3 market-research agents (the RESEARCH LANE's three roles, D-3343)
The lane is `config/acquisition.yaml` + `scripts/research_*.py`. THREE ROLES, each a separate module, each
append-only ledger, R5 Generator≠Verifier inside each:
1. **RESEARCHER** (`scripts/research_brief.py` / `research_ref.py`): enumerates candidates (rung A), resolves
   top-N bodies (rung C). NO model appears — pure door/network. Writes `research_candidates.jsonl`
   (first sightings, keyed question+url).
2. **EVALUATOR** (`research_judge_model.py` + `research_judgement.py`): judges each candidate's body.
   writer=gpt-oss-20b-MXFP4-Q8, verifier=gemma-4-E4B-it-MLX-4bit (different families, R5). Writes
   `research_verdicts.jsonl` (append-only; "empty verdict" = not judged yet).
3. **ANALYZER** (`scripts/research_analyzer.py`, D-3343): turns question → EVIDENCE TABLE (arithmetic join
   over the two ledgers + store; NO model ranks — weights semantic 0.45/lexical 0.30/engine_consensus 0.25
   declared in config). Model shown the TABLE (fenced, never a page body) writes ONE cited reading
   (min 3 citations, ≤1800 chars). Writes `research_readings.jsonl`. Verifier must agree reading follows
   from table, else nothing is recorded.
RULES (boundary, D-3345): a reading is EVIDENCE FOR a decision, never a verdict; may never lift a human
gate, close the gap that authorised it, or stand in for the evaluator. All receipts carry schema_version,
gen_model, gen_verifier, pipeline_commit (R14), table_sha16.

### Q6 — folder structure / ontological sorting (recall from archive)
Current: `knowledge pipeline/books` = 8 DOMAIN dirs (0..7) + LOOSE root .md/.epub/.pdf (incl. 5 STUB .md
≤390 bytes: Jia Huang, Val Andrei Fajardo, Graph NN MEAP, Domain-Specific SLM, Prompt Engineering — all
welcome.html/copyright-*.html EPUB shells converted to near-empty .md).
Archive plan: `BOOK-FOLDER-ONTOLOGY-2026-06-11.md` — FIELD → CROSS-DOMAIN → DOMAIN → DISCIPLINE;
"a book lives at the shallowest level that fully contains it"; fix typo'd folders, merge duplicate copies
(Ghyka/Rutherford), add AI field. Archive `education/inbox/Research/{Deep,Daily}` shows the OLD pre-Anytype
research inbox shape. Target tree already maps the 8 DOMAINs to cross-domain → domain → discipline.

### Q7 — "every batch re-cuts segments" clarified
MEASURED (corpus_generations.yaml + D-3500): segment_id = sha256(text) survives only **57.6%** across the
two live S1 checkpoints (193,163 of 335,602); the other 42.4% were re-cut. cluster_id re-cuts ALMOST
ENTIRELY on a tiny insertion (BUG-1432/1433). fb_id = sha256(name+definition) → 6.7% name collision
(BUG-1600). So "every batch re-cuts segments" = re-chunking re-keys most segment/cluster ids and orphans
S1.5→S6 + the T-391 oracle. THE RULE (D-3500 rule 4): chunk space is a FROZEN INVARIANT; grow by ADDITION
under a new run id, merge at S6 — NEVER re-chunk. A re-chunk is a DECISION requiring owner sign-off.

### Q8 — figure/image/diagram correlation (already researched)
`governance/evidence/MULTIMODAL_MARKET_RESEARCH_20261115.md` (live-verified) verdict:
- MUST (T-403): extract figures at S0 into `knowledge pipeline/assets/<book>/`, bind `figure_refs` to each
  FB from segment metadata (NOT proximity-guess), render inline (Anytype /file, Obsidian embed). Figure is
  an ADJACENT ARTIFACT, never a warrant (picture-only claim stays NOT_TEXT_WARRANTED, D-3492).
- SHOULD (T-404): EmbeddingGemma-2 vision encoder (170M) over figure crops, shared 768-d space → text query
  retrieves figure. Do NOT swap bge-m3 (would re-embed 323k segments + re-cluster).
- WORTH (T-405, deferred): ColQwen2 page-image retrieval, ONLY the 67 OCR + 3 no-text-layer books.
- NO: whole-corpus page-image index (~120GB), vision-captioning figures into evidence store.

### Q9 — rerun S0-S2 vs post-hoc fix for already-processed principles
D-3503/D-3500 fork: **re-run S0→S6 ONLY for the 29 confirmed-broken books** (per-book, idempotent, D-3480);
**grow by ADDITIVE pass** over the ~557 books the baseline lacks, merged at S6. The 1,502 intact books =
ZERO churn. Post-hoc fix is the rule (T-409 already fixed 57 U+FFFD FBs post-hoc). Never a silent full
re-chunk — that's the D-3500 mistake (rechunk-v4 → corpus-pass orphaned a complete S0-S6 proof).

### Q10 — S1.3 content-aware semantic prefilter (after market research, must not lose principles)
`config/filtering.yaml#51-60` (BUG-1747): KEEP IT UNFED — the heuristic (≥1 imperative verb AND ≥1
procedural phrase) would drop 84% of singletons + 68.4% of single-source + 64.6% of committed FBs. It's a
RECALL cut, not a noise cut. A content-aware SEMANTIC prefilter ("transferable principle" vs "generic
description") does NOT exist yet — it IS a market-research deliverable, and MUST be tested against the
T-391 oracle + a holdout before wiring, with the same recall-cut discipline.

### Q11 — is S1.3 prefilter used by the research lane? Does research transit the pipeline?
**NO and NO (verified: grep of scripts/research_*.py + pipeline/acquisition/*.py for stage1_3/prefilter =
empty).** The research lane is SEPARATE from the S0-S6 knowledge pipeline. It reads doors (OpenAlex/
Crossref/ArXiv/etc via config/research_sources.yaml + research_doors.py), not the S1.3 prefilter. One-time
market research does NOT transit S0-S6 stages — its receipts land in governance/evidence/*.jsonl and are
served by the `retrievable_evidence` class (D-3349), not by the FB store. The pipeline ingests BOOKS;
research ingests EVIDENCE for decisions. Two lanes, one OS.

---

## NEXT ACTIONS (consequential order)
(a) S2 auto-classification market research (BUG-231) — UNBLOCKS II+S2+III.
(b) MASTERPROMPT.md rewrite + eval prompt (V).
(c) Governance cleanup + rails-vs-behavioral codification (I+IV).
(d) Order 10 BUG-1750 fix — BLOCKED on running single-source leg.

---

## THIRD-PASS ANSWERS (VERIFIED 2026-11-27, turn 3) — Q1b/Q1c/Q2/Q3-Q4/Q5/Q8/VI

> All facts re-read from files THIS turn. This supersedes the SECOND-PASS where the two disagree.

### Q1b — T-390 (how do we know corruption? does it surface at S5? debt-free implementation)
- **Detection is DONE, deterministic, $0.** `pipeline/source_quality.py` + `config/source_quality_census.yaml`
  classify the library model-free (8.5s / 1,531 books, BUG-1181-safe). MEASURED: **1,359/7,649 committed rows
  ALL-source corrupt (17.8%); 758 live-retrievable as trusted (classification_status=CLEAN + s5_reason=entail);
  286/286 SCRAMBLED-source FBs passed S5** (source_quality.py docstring + T-390 evidence agree).
- **NOT "turns out at S5" — S5 is structurally blind.** The DeBERTa NLI is self-referential: it checks the claim
  against the SAME scrambled passage it was extracted from → "entails" → pass. Scrambled = clean ASCII wrong order.
- **S5 must NOT re-detect.** Detection has ONE home (census, reads source files). S5's job = read `source_quality`
  stamp and quarantine BEFORE NLI, reason naming the FIELD not the verifier (T-390 gate verbatim).
- **Debt-free impl = consumer wiring, not a new detector.** (a) S5 quarantines on HELD_ALL_CORRUPT stamp pre-NLI;
  (b) S6 preserves source_quality AND classification_status as SEPARATE columns (never merge — T-390 clause c);
  (c) control proves a held row cannot reach served corpus by ANY route. Instrument exists:
  `scripts/check_source_quality_consumption.py` (verified 2026-11-23).
- **VERIFIED greps:** stage5_verify.py has ZERO source_quality/SCRAMBLED/quality_status refs; stage6_commit.py has
  only classification_status (D-2184, a DIFFERENT column).

### Q1c — 1,096 / spotlessness / consistency / 555
- **1,096 ≠ "already-md". It is the OPPOSITE.** measure_corpus_identity.py reads 3 registers in 3 units:
  LIBRARY 1,281 files → 1,256 distinct digests (25 books twice under 2 names); BESIDE 445 (source kept beside .md,
  pre-door content trace); DOOR 444 digests; already-converted-by-content 160; WORKLIST **1,096 = bytes in NEITHER
  beside NOR door** = converted by nothing. The "already-md" files are the 445 beside + door's ~160, NOT the 1,096.
- **They are NOT "spotless" — they are UNVERIFIED.** "converted by nothing" = no shape gate, no probe, no census has
  run. Unconverted ≠ clean.
- **Consistency conflict #1 (big): RUN-ID DISCONTINUITY.** served store = 100% rechunk-v4-20260929 (7,649 rows);
  current extraction = corpus-pass-20261112 with ZERO rows in store (corpus_landing.yaml#serving). Served ≠ extracted.
- **Consistency conflict #2: four-register unit mismatch.** 1,096 (bytes) ≠ 555 (works) ≠ 1,140 (names) ≠ 103 (PDFs).
  Each correct in its own unit; nothing states all four side by side → conflation (the "1096 vs 45 textless" error).
- **555 never chunked:** T-380 — "555 of 1,490 corpus works NEVER chunked (935 ever segmented)". S1 runs AFTER S0;
  unconverted bytes were never converted so never chunked. Sequencing fact, not refusal.

### Q2 — why 5 slip-through classes not caught at S0 (strategic-consequence critique ACCEPTED)
- **Technical:** S0 `verify_artifact()` is a SHAPE gate (size ≤8MB max_artifact_mb + no data:image), NOT a content
  gate. Cannot see scrambled/soft-hyphen/U+FFFD/markup/page-glue (order/lossy defects invisible to size+shape).
- **Sequencing mistake:** census is deterministic/$0/8.5s and reads .md files (which exist right after S0), but is
  wired at S4 intake (stage4_merge.py imports source_quality, .partition()), NOT S0/S1. VERIFIED: stage0_convert.py
  and stage1_chunk.py have ZERO source_quality refs. So corrupt sources get converted→chunked→embedded→clustered→
  extracted→merged BEFORE the cheap classifier holds them = the 60h.
- **Why late:** two-column scramble taxonomy DISCOVERED 2026-11-14 (BUG-1465), AFTER the corpus pass ran. Census =
  post-hoc remedy to a post-hoc discovery.
- **Accepted:** prior next-step list did NOT front-load "hold corrupt before chunking". Re-derived order below does.

### Q3-Q4 — duplicate scenarios + dedup spec plans
Scenario table:
- (a) bad quality REFUSED at S0 → never chunked; GAP: no "refused-attempt" ledger keyed by source digest.
- (b) converted but STILL bad → passes verify_artifact, chunked, held at S4 only; GAP: census not wired at S1.
- (c) good quality downloaded AGAIN → door defers (identity match); GAP: door defers never deletes, no "good copy
  exists → delete inbox duplicate" branch.
- (d) other: format/edition/noise-suffix/no-author → identity key misses no-author notes; no quality comparator.
SPEC A (identity, pre-S0 door): key = compute_source_id SHA-256(normalize_author|normalize_title) D2176/D2308;
  where = ingest_identity_gate.yaml D-2997 action:defer_new points:[pre_s0,pre_s1_5]; catches same author+title any
  format/edition (editions collapse by design); GAPs: empty-author fallback (byte digest) + delete-inbox-duplicate branch.
SPEC B (text, post-S0 collapse/merge): key = sha256(bytes) + token-containment 0.50 (SimHash REJECTED in T-392);
  where = corroboration_collapse.yaml BUG-780 (530/1393 one-text-two-names) + supersede_merge.yaml T-392;
  GAP: NO "prefer higher-quality copy" comparator — seed exists = source_quality_census.yaml#severity_rank
  (CLEAN>CLEAN_MINOR>DIRTY>DIRTY_LOSSY>SCRAMBLED>STUB) but nothing consumes it.

### Q5 — feed.opml/reddit/youtube + 3-agent optimality
- **feed.opml:** BUG-1337 — access vocabulary has no rss/opml door, parsers dispatch by door name → "declaration
  with no reader". Also it is a PIPELINE-TECH feed register, not owner-interest source.
- **reddit:** LISTING (.rss per sub) 200/122,770B/25 entries anonymously; QUERY (search.json) 403 OAuth-only.
- **youtube:** consent-walled (consent.youtube.com in never_evidence_hosts); ~1.5MB pages.
- **recorded design:** "this lane's growth is a CENSUS OF PUBLISHERS plus a poller, never a key" = exactly the
  owner's interest-group idea → owner interests → per-publisher RSS (substack/medium/youtube/x/podcasts) → poller.
- **tools listed (shelfmark/wallabag/medium-parser/ladder/freedium/readmedium):** several already declared in
  research_sources.yaml, licence_class paywalled_personal, OWNER-SIDE manual, never into books. Keep that posture.
- **3-agent optimality:** D-3343 split (researcher/evaluator/analyzer) sound for TARGETED case; MISSING for GENERAL
  case = feed/discovery layer upstream. Recommend: keep 3 roles + add feed-aggregation layer; research adapt
  RSSHub/Miniflux/Wallabag/CommaFeed/FreshRSS vs extend research_ref.py doors.

### Q8 — folder ontology (not from memory)
- archived BOOK-FOLDER-ONTOLOGY-2026-06-11.md = complete plan: FIELD→CROSS-DOMAIN→DOMAIN→DISCIPLINE, rule "shallowest
  level that fully contains it", 7 measured defects. Target tree's 8 DOMAIN dirs ALREADY = live books root (DOMAIN 0..7).
- NOT done: sub-levels + loose root files (Elam, Eric Siegel, Jia Huang 172B stub .md, Smith RAG verified this turn).
- Enforcement machinery EXISTS: move_lane D-3450 (apply_library_move.py) + pen lane D-3453 (container probe → kind).
- Future-proof property: one parent, one copy, intent in metadata (intent_tags), never physical copies.

### VI — governance double-check
- debt rule = BEHAVIORAL (AGENT_RULES.md owner word 2026-11-14, net-zero + filing gate + evidenced closures),
  NO mechanical rail. = the "codify behavioral vs enforced" gap.
- register asymmetry: bugs MD-first (buglog.md) vs decisions/tasks YAML-first (decisions.yaml/task_register.yaml).

### RE-DERIVED NEXT STEPS (register-grounded, front-loading no-waste)
1. T-390 (MUST open) — source_quality into S5/S6 (instrument exists).
2. census-at-S1 (60h fix) — hold corrupt .md BEFORE chunking; NOT yet a register row (file as new MUST or fold into T-380).
3. T-375 + T-380 (MUST open) — corpus pass in DIGESTS not names.
4. T-396 (MUST open) — S0 provenance stamp (prereq for T-398 + D-3485 dedup).
5. T-398 (MUST open) — re-extract 19 DIRTY_LOSSY books w/ clean source (zero downloads).

---

## FOURTH-PASS (VERIFIED 2026-11-27 14:1x, turn 4) — re-read from files, register reconciliation + spec delivered

> Re-read THIS turn, working dir `maxwell os 2.0`. All THIRD-PASS facts re-confirmed against live files.

### Register-count reconciliation (the 1593 vs 1329 confusion, RESOLVED)
- `governance/bug_status.json` (DERIVED source, scripts/bug_status.py) = **total_ids 1593, open_n 426,
  closed_n 1165, held_n 2, must_fix_n 426**. THIS is the canonical bug count. The earlier "1593 bugs /
  426 open" was CORRECT.
- `grep -c '^- ' governance/buglog.md` = **1329** is a DIFFERENT measure — `- ` bullet count inside bug
  entries, NOT bug IDs. The two were never the same unit; the "not yet reconciled" note is now resolved.
- `config/task_register.yaml` = **121 open / 286 total**. `config/decisions.yaml` = **1040 `- id: D-`**.
- C15 is ACTIVE: 426 open >> 5, so "append to all handoffs" is in force.

### Q3-Q4 deliverable shipped
- `specs/source_duplicate_scenarios.spec.md` (144 lines) — SPEC A (identity pre-S0 door, INV-A1..A4),
  SPEC B (text collapse/merge, INV-B1..B3), SPEC C (the "prefer higher-quality copy" comparator gap,
  INV-C1..C3 seeded from `source_quality_census.yaml#severity_rank`), log-all-scenarios ledger (3 sheets,
  ONE home D-2692) + MTR (chunk-avoided count is the gate), falsifiable acceptance gate.
- Citation verified: `config/supersede_merge.yaml` `method: token_containment`, `min_containment: 0.5`,
  SimHash REJECTED (Hamming 41 catch / 29 ignore).

### Re-confirmed next steps (unchanged, register-grounded)
1. T-390 (open) — source_quality into S5/S6 (scripts/check_source_quality_consumption.py exists).
2. census-at-S1 hold — NOT yet a register row (fold into T-380, no net-new debt).
3. T-375 + T-380 — corpus pass in DIGESTS.
4. T-396 — S0 provenance stamp (prereq T-398).
5. T-398 — re-extract 19 DIRTY_LOSSY books (zero downloads).

---

## FIFTH-PASS (VERIFIED 2026-11-27 14:5x, turn 5) — market research delegated + cross-examined

> Owner directive "do b) first, then cross-examine per stage" EXECUTED. b) = 8-stream parallel market-research
> delegation (option b of the green-light). All 8 delegates returned grounded (URL-cited) findings; reviewed for
> drift/slop (PASS, no fabricated repo-internal claims). Cross-examination written to
> `governance/evidence/MARKET_RESEARCH_CROSS_EXAMINATION_20261127.md` (246 lines).

### Register re-verified THIS turn
- bug_status.json: total 1593 / open 426 / closed 1165 / held 2 / must_fix 426 (unchanged).
- task_register.yaml: 120 open (was 121 — T-15's earlier bump reconciled); T-375/380/390/393/396/398/399/407/
  410/412/413/418/424/468 all re-read, all open.
- ingest_identity_gate.yaml D-2997: door action=defer_new, points=[pre_s0,pre_s1_5], identity=compute_source_id.

### 8 streams + delegates (results in cross-exam file)
S0 conversion (20261127_6), S1.3/S1.5 dedup+cluster (7), S2 extraction (2), S4 merge/classify (4),
S5 verify (3), S6 commit (8), governance/rails (1), scaffold/context (5).

### Cross-cutting findings (C1..C7 — see file)
- C1 temp=0 ≠ reproducibility (arXiv 2408.04667) — R7 is a partial truth → fold into T-468.
- C2 self-referential verifier is the ROOT (T-390 title names it) — stamp is necessary-not-sufficient.
- C3 "union, don't drop" consensus across S1.5/S4/S6 → validates BUG-1752 + BUG-1751.
- C4 provenance tracing closes lineage loss → T-418/T-424/T-407/T-410.
- C5 block-scoped record linkage → BUG-1750.
- C6 deterministic rails + ADR-Consequences next-step derivation → T-207 + memory-based-next-step fix.
- C7 versioned checkpoints + wire-or-delete census → T-158/T-165/T-152.

### Newly-surfaced hidden risks (flag, NOT minted — fold into open rows)
1. R7 overclaims (→T-468). 2. S5 self-reference on clean source (→T-390). 3. identity-key instability from LLM
metadata (→T-399). 4. deferred files get no census loop (→T-375/T-393). 5. S1.5 embedding dedup chunk-boundary
(→T-380). Zero net-new debt.

### Re-derived next steps (register-grounded)
1. T-393+T-390+T-412 (S0 refuse + wire stamp = the 60h front-load). 2. T-396 provenance. 3. T-375+T-380 corpus
pass. 4. T-399 S0.5 metadata. 5. T-468+C1 determinism harness. 6. T-418+T-424 lineage. 7. T-398 re-extract 19.
8. T-207+C6 governance rails.

### Owner decision STILL OPEN
Market research (b) is DONE and grounded. Remaining: implement T-390 (+C2 fold-in) now, OR run deeper 9-stage
register-vs-research verification before any write.

---

## SIXTH-PASS (VERIFIED 2026-11-27, turn 6) — deep research synthesized + corpus/pre-S0/IV-GOV answered

> Owner directive "deeper research for each stage + corpus-alignment + pre-S0 flow + full IV GOVERNANCE"
> EXECUTED. 6 parallel optimization delegates (governance-deep, verifier-seat, accumulation, S0/S0.5,
> S1/S1.3/S1.5, S2/S4/S5/S6) all returned URL-grounded findings; reviewed for drift/slop (PASS).
> Deliverables written this turn:
> - `governance/evidence/DEEP_RESEARCH_OPTIMIZATION_CROSS_EXAMINATION_20261127.md` (187 lines, 6 axes)
> - `governance/evidence/CORPUS_ALIGNMENT_AND_IV_GOVERNANCE_20261127.md` (264 lines, Parts A–D)

### Register re-verified THIS turn (live files)
- config/decisions.yaml: 1,736 records, 11 states (ACTIVE 980 / RESOLVED 457 / RATIFIED 168 / OPEN 33 /
  SUPERSEDED 27 / PROPOSED 26 / DEFERRED 16 / REJECTED 14 / ARCHIVED 8 / PLANNED 6 / DRAFT 1). All have id+state.
- governance/bug_status.json: 1,593 total / 426 open / 1,165 closed / 2 held / must_fix 426.
- config/task_register.yaml: 286 total = 120 open + 165 done + 1 rule (owner said 119; LIVE is 120).

### Corpus-alignment answer (Part A)
Serving run = rechunk-v4-20260929 (7,649 rows, 100% of store; 929 source_books). Declared run =
corpus-pass-20261112 (1,486 source_books) has ZERO served rows. corpus_state.open:true because 1,096 distinct
library BYTES converted by nothing (T-375) + 555/1,490 works never chunked (T-380). So "full corpus at S1.5"
is NOT all 1,400+ — it is a partial 929-work serving face; corpus-pass RE-CHUNKED (not re-converted) and
orphaned its S0-S6 pass (T-413). Prior-.md files = 445 beside-artefacts (pre-door trace), NOT the serving
provenance. MISALIGNMENT CONFIRMED at S1.5.

### pre-S0 flow (Part B)
inbox → container-probe (D-3453 pen lane) → education/books/{azw3,djvu,doc,epub,md,mobi,pdf} → (D-3450 move
lane, probe=identity) → knowledge pipeline/books (THE ONE tree S0 reads). Project-root `books` symlink is
STALE (points to input/1.sources, holds only .DS_Store). education/journals:notes is ONE dir (colon in name),
a separate source_library root, not an inbox.

### IV GOVERNANCE (Part C)
- 2.1 PREFLIGHT: scripts/preflight_commit.py + commit-preflight recipe + engine_residency/omlx_upgrade/
  checkpoint_check/session_birth/r3 preflights; make "default trigger" mechanical via file-watch (C6/T-207).
- 2.2 CODE FINGERPRINT: stage2.fingerprint_files = SIX files (extract/_engine/_prompts/_resume/_schema/
  io_guard) bound by BUG-614; running corpus bound to producing fingerprint → batch trace/resume/adjust.
- 2.3 R5: review seat is model=null UNCALIBRATED today; analyze REFUSED gpt-oss-20b (32768<131072, BUG-1573).
  Fix = chunked hierarchical review into 28K hunks on qualified Qwen3.6-35B (262K), NOT a served_ctx gate;
  reliability = different family + planted-error capability receipts + disagreement-rate drift signal +
  MiniCheck pre-pass. Verdict: seat is VACANT until calibrated.
- 2.4 GOV-SYNCH: CQRS single-writer (gov_sync.py) + digest+CONTEXT_INDEX+FTS5 just-in-time RAG (fixes
  small-context append fragmentation) + collapse 11 decision states → 4 {Proposed,Accepted,Superseded,Rejected}
  + mechanical ADR-Consequences next-step derivation.
- 3.1 PROTECTED FILES: append-only YAML log + regenerable .md projections + no-drift CI gate; owner noobproof
  .md vs agent digest/index; stop reading 5.8MB whole.
- 3.2 REGISTERS: 1,736/1,593/120 corrected; all 1,736 have id+state; 11-state vocab is the defect (collapse to 4).
- 3.3 BUGLOG: should/must/worth extended to decisions/tasks/market-research/derived-implementations;
  research finding folds into existing row or is WORTH, never a new row (net-zero debt).

### Re-derived next steps (register-grounded, no new debt)
1. T-393+T-390+T-412 · 2. T-396 · 3. T-375+T-380 · 4. T-399 · 5. T-468+C1 · 6. T-418+T-424 · 7. T-398 ·
8. T-207+C6.

### Owner decision STILL OPEN
Deep research + cross-examination + governance answers are DONE and grounded. Next candidate writes (all
behind owner green-light, standing rule): T-390 consumer wiring (+C2), census-at-S1 hold, T-375/T-380 additive
corpus pass, T-396 provenance stamp, T-398 re-extract 19, plus noobproof visualizations + MASTERPROMPT.md
rewrite + governance cleanup (collapse to 4 states) + behavioral-vs-enforced rails codification.

---

## SEVENTH-PASS (VERIFIED 2026-11-27, turn 7) — T-390 forensic audit + spec mint + governance sync

### A. 5 DRAFT specs minted (owner ask: "temporarily create spec for each finding")
- `specs/r5_verifier_seat.spec.md` — R5 seat Skywork-Critic-Llama-3.1-70B + Bespoke-MiniCheck-7B; INV-V1..V5.
- `specs/governance_restructure.spec.md` — CQRS Journal + regenerable projections + index.db + three-tier memory.
- `specs/run_level_code_fingerprint.spec.md` — run-level fingerprint across S0-S6 (the T-413 orphan guard).
- `specs/journals_notes_admission.spec.md` — ~346 pdf/docx declared works, manual owner-lane, fold into T-375.
- `specs/corpus_alignment_additive_pass.spec.md` — additive pass T-375/T-380/T-413, never re-chunk.
All are DRAFT (SPEC PLAN, runner unbuilt); NOT added to `specs/README.md` inventory (matches the
`source_duplicate_scenarios.spec.md` convention: inventory rows are for LIVE spec+contract pairs only).

### B. T-390 FORENSIC AUDIT — CORRECTION to the SIXTH-PASS summary
PRIOR claim ("stage5_verify.py has zero source_quality references") was technically true but MISLEADING.
The S5 consumer lives in `pipeline/verify_record.py` (a stage5 fingerprint file):
- `verify_record.py:57` imports `source_quality`; `:115-138` `source_quality_gate()` reads `HELD_ALL_CORRUPT`;
  `:328-339` sets `method="source_quality_held"`.
- LIVE PROOF: `python3 scripts/check_source_quality_consumption.py` reports
  `S5 reads it: YES -> source_uncertifiable` and `servable reaches NLI: YES`.
=> **T-390 limb (a) (S5 consume) is DONE.** Only limb (b) (S6 store column) is OWED, and it is
   **OWNER-DEFERRED 2026-11-18** ("C then A" / D-3469 remedy 3). `stage6_commit.py` has zero
   source_quality refs (confirmed). The register's T-390 gate ("S5 and S6 both READ") is now STALE —
   it must be narrowed to limb (b) only.

### C. T-396 substantially landed (NOT from-scratch)
- `pipeline/source_provenance.py` EXISTS (8,137 B, Nov 23).
- `stage0_convert.py:42` already imports `provenance_fields` (BUG-1476/1477).
- `scripts/check_s0_provenance_stamp.py` EXISTS (16,151 B, Nov 19).
- `governance/evidence/BUG1476_PROVENANCE_STAMP_20261115.md` EXISTS (R5 review packet).
=> Remaining T-396 work = prove the 4 fields land on a NEW conversion + the three readers consume them
   (the acceptance is already encoded in `check_s0_provenance_stamp.py`).

### D. Governance CQRS is ALREADY IN PLACE (extend, not rebuild)
- `governance/MUTATION_JOURNAL.jsonl` = append-only mutation journal (`scripts/lib/write_guard.py`, C6+D824).
- `scripts/gov_sync.py` = registers -> derived .md faces; tri-state (0 in sync | 1 drift | 2 fault).
- `python3 scripts/gov_sync.py --check` **PASSES**: "4 face(s) equal their re-derivation (1736 decisions /
  1593 bugs / 120 open tasks)" => **no drift**.
=> The restructure recommendation is EXTEND: add `index.db` (FTS5 + sqlite-vec), three-tier memory
   (core/recall/archival), and consolidation passes. NOT a from-scratch CQRS rebuild (that part of the
   research delegate was redundant with existing machinery).

### E. Re-derived next steps (CORRECTED for the T-390 finding)
1. T-396 (finish landing the provenance stamp — the prerequisite that makes T-393/T-412/T-390-limb-b correct).
2. T-390 limb (b) S6 store column — OWNER-DEFERRED; do not start (owner: "land with the delta, not now").
3. T-393 + T-412 (S0 refuse garbage + structural scrambled detector).
4. Arm R5 (Skywork-Critic-70B + MiniCheck, planted-error receipts, license check).
5. T-375 + T-380 + T-413 (additive corpus pass, merge at S6 behind dedup gate).
6. T-399 (S0.5 metadata ladder).
7. T-418 + T-424 (fb_id accounting).
8. T-398 (re-extract 19 DIRTY_LOSSY).
9. Governance EXTEND (index.db + three-tier + consolidation).
10. T-207 + T-468 + C1 (determinism harness).

### F. Register update plan (protected config/*.yaml — via sanctioned mint, not hand-edit)
1. Narrow T-390 gate to limb (b) only; record owner-deferred disposition.
2. Mint decisions: R5 seat (Skywork-Critic + MiniCheck), T3code-reject (stay on goose), governance-EXTEND.
3. Reference the 5 new specs from MTR as SPEC PLANs.

---

## EIGHTH-PASS (VERIFIED 2026-11-27) — sanctioned mutation paths resolved + T-396 forensic done

Full detail in `governance/evidence/SANCTIONED_MUTATION_PATHS_20261127.md`. Summary:

### A. The sanctioned mutation paths (determined live, not recalled)
- **Decision mint** = `scripts/recompute_decision_summary.py --mint <record.yaml|json|-> [--narrative <file>] [--apply]`
  (the `writer_of_record` for `config/decisions.yaml`; gate = `scripts/lib/decisions/route_mint.py`,
  7 clauses incl. next-free-id D-3641, bug-exists+payload-names-it, files-exist, no-clone, lineage, citation-resolve).
- **Task routes** = `scripts/task_register.py --add/--amend/--reclass/--close/--expire/--set-state`.
  Cell classes: IDENTITY frozen / ATTRIBUTE (priority,mover) / NARROW (gate,title,no_command_reason).

### B. T-390 "narrow to limb (b)" is INEXPRESSIBLE — confirmed the refusal is CORRECT
`--amend T-390` refuses: "gate carries no fault … an amendment of a clean cell is a rewrite, not a repair".
T-390's gate is CLEAN (names a live instrument, describes the S5∧S6 AND). `amend_row` repairs FAULTED
cells only (strict-subset of fault codes). No route expresses "one limb satisfied / other deferred":
`--close` would falsely claim the whole gate passed, `--set-state` moves lifecycle only.
=> **HUMAN GATE**: (A) owner re-words gate/title to limb (b) (owner exception, D-824), or
   (B) leave T-390 OPEN + mint a decision recording "S5 done (verify_record.py) / S6 owner-deferred".
   RECOMMEND (B) + offer the exact re-word for (A).

### C. Mint status of the three greenlit decisions
- **R5 seat — CLEAN.** Cite `BUG-1728` + `BUG-1709` (both UNOWNED, no lineage conflict); files
  `specs/r5_verifier_seat.spec.md` + `config/model_roles.yaml` + RESEARCH_DECISIONS; state ACTIVE; id D-3641.
- **T3code-reject — NOT clean.** No bug names the platform-choice question; mint gate REQUIRES a bugs list.
  Must register a new bug first, or fold into an existing sovereignty/platform decision. In progress.
- **5 specs → MTR — doc append.** specs/README: DRAFT SPEC PLANs are NOT inventory rows. Add a SPEC PLAN
  section to MTR (pending), do NOT touch the specs inventory.

### D. T-396 forensic (read-only) — exact result
`python3 scripts/check_s0_provenance_stamp.py` → FAIL "the stamp is not read by the whole chain — it is decoration".
Measured on `corpus-pass-20261124/checkpoint.jsonl`: 2138 rows (1531 .md passthrough excluded) |
container 607 | stamped 15 | stampless 592 | bytes verified 0 | readers checked 3.
Root cause: producer WIRED (`stage0_convert.py:42/:961` + `pipeline/source_provenance.py`), but the
CURRENT corpus was converted BEFORE the stamp landed → 592/607 container rows unstamped, 0 bytes verified.
Change plan (ordered, gated): enumerate re-convert set (digest-keyed, NEW run id) → re-convert via wired S0
(.epub→UNPROBED) → verify sha256 (20-book sample first) → prove 3 readers consume → D-3480 determinism
(CLEAN book reproduces sha256) → gate green → `--close T-396`. Overlap guard vs T-413: SEPARATE run-id pass,
merge at S6 behind dedup, never re-chunk the served baseline.

### E. Next critical steps (consequential order)
1. OWNER decide T-390 option A vs B. 2. Mint R5-seat decision (preview→apply). 3. Resolve T3code bug
citation, then mint. 4. T-396 re-convert pass (§D). 5. T-393+T-412. 6. Arm R5. 7. Additive pass
T-375/T-380/T-413. 8. T-399 → T-418/T-424 → T-398 → governance EXTEND → T-207/T-468/C1.
