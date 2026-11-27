# Bug status index (mechanical, re-derived)

Re-derive with `python3 scripts/bug_status.py` (source: `governance/buglog.md`).

**429 open** / 1165 closed / 2 held of 1596 ids.
**MUST_FIX 429 / WAIVED 0** (D-3613: a decided not-to-fix bug leaves MUST_FIX by a scoped, dated, owner-signed waiver in `config/repair_waivers.yaml`; it stays OPEN in the register, because the register records what happened, not what was decided about it).
C15 append-to-handoffs required: **True** (threshold 5).
Re-take gate (D-3600): **12 new / 352 legacy** open id(s) carry no runnable re-take command
(boundary BUG-1620; the legacy ceiling is shrink-only, so this number may fall and may not rise).

**DIVERGENT 0** open id(s) whose OWN last paragraph claims a
closure that no header event records (BUG-481). They stay counted OPEN - the header is the event
(D-2642) - so nothing is closed by a paragraph and nothing is hidden by one either.

| id | title (last header) | events | re-take |
|---|---|---|---|
| BUG-099 | (MED, OPEN, 2026-08-13) — Model registry (`config/engine.yaml`) drift: gpt-oss/Phi misnamed 'verifier' (rename deferred) | 1 | no |
| BUG-151 | (MED, OPEN, 2026-08-20) — taxonomy structural overlap (education dual-listed + 267 raw aliases) | 1 | no |
| BUG-160 | (MED, OPEN, 2026-08-21) — evidence-passage topical relevance not verified | 1 | no |
| BUG-169 | (MED, OPEN, 2026-08-24) — TI parameters empty on 31/143 single-source + 100/307 singleton | 1 | no |
| BUG-224 | (HIGH, OPEN, 2026-09-05) — OMLX server wedges under sustained load (MITIGATED D2581) | 1 | no |
| BUG-228 | (LOW, OPEN, 2026-09-08) — Dead/aspirational schema fields — 0 code references | 1 | no |
| BUG-237 | (MED, OPEN, 2026-09-10) — production fbs.depth unverified silver (PARTIALLY ADDRESSED D2610/D2611) | 1 | no |
| BUG-238 | (MED, OPEN, 2026-09-10) — content_type is a VACUOUS axis (99.6% principle unverified) | 1 | no |
| BUG-242 | (MED, OPEN, 2026-09-11) — frontier69_v2 data-quality defects — override figures still to recompute | 1 | no |
| BUG-253 | (MED) — reasoning models scored 0 under a small max_tokens budget (harness artifact, NOT model failure) | 1 | no |
| BUG-255 | (MED) — `POST /admin/api/reload` swaps the single resident model and silently wedges an in-flight benchmark | 1 | no |
| BUG-257 | (MED) — the niah top tier exceeded oMLX's context window, making it unmeasurable | 2 | no |
| BUG-258 | (HIGH) — model_eval_report.py counted transport errors as model failures (CORRUPTED THE DELIVERABLE TABLE) | 1 | no |
| BUG-259 | (MED) — report tables quoted PRUNED models as if they were candidates | 1 | no |
| BUG-260 | (HIGH) — pipe_s4_classify_gold scored the RAW LLM label against CANONICAL gold (S4 swap gate [[G2]] was mis-measured) | 1 | no |
| BUG-264 | (CRITICAL) — poisoned rows survive every re-run (found by drift_monitor, 2026-09-17) | 1 | no |
| BUG-265 | (HIGH) — toolcalling scored the HARNESS, not the model: native tool_calls ignored | 2 | no |
| BUG-266 | (HIGH) — gpt-oss toolcalling is truncated, not incapable | 1 | no |
| BUG-267 | (MED, OPEN, 2026-09-17) — min_human_share floor is a substring classifier (F-16) | 1 | no |
| BUG-270 | (HIGH) — OPEN (2026-09-17) — the frontier69 audit artifact disagrees with the runtime KB on 10 of 69 objects, and two concepts exist in | 1 | no |
| BUG-273 | (MED) — the domains axis violates its own cardinality contract (2026-09-17) | 1 | no |
| BUG-275 | (MED) — LINK is unenforceable at retrieval, and both facets are unindexed (2026-09-17) | 1 | no |
| BUG-277 | (LOW) — the content_type axis mixes two vocabularies, and the docs say "7 values" (2026-09-17) | 1 | no |
| BUG-278 | (HIGH) — stage 5 treats "unverifiable" as "untrue", and never persists which one it was (2026-09-19) | 1 | no |
| BUG-279 | (HIGH) — the production classifier is instructed to FREE-GENERATE labels, contradicting its own docstring and D316 (2026-09-19) | 1 | no |
| BUG-280 | (HIGH) — `content_type` (ROLE) is functionally single-valued in production, and `depth` is undefined without it (2026-09-19) | 1 | no |
| BUG-281 | (HIGH) — `noise_drop` fuses two different questions; there is no relevance axis (2026-09-19) | 1 | no |
| BUG-282 | (HIGH) — the schema is 53% dead, and the dead columns are the instrumentation (2026-09-19) | 1 | no |
| BUG-287 | (HIGH) — graph expansion re-admits the 3,250 quarantined rows it was meant to hide (2026-09-19) | 1 | no |
| BUG-288 | (HIGH) — the retrieval corpus is 11.1% of the knowledge, and `source_text` is not source (2026-09-19) | 1 | no |
| BUG-289 | (MED) — `source_diversity` counts FILENAMES, not works: 29.1% of "convergence" is duplicate ingestion (2026-09-19) | 4 | no |
| BUG-290 | (MED) — two illegal values sit inside the retrieval facets (2026-09-19) | 1 | no |
| BUG-292 | (LOW) — `fbs_fts` has an INSERT trigger only, and nothing checks the index (2026-09-19) | 1 | no |
| BUG-293 | (LOW) — mega-merges up to 244 sources for a single FB (2026-09-19) | 1 | no |
| BUG-294 | (MED) — the ruler's sampling frame is not crossed with `status`, so two estimands are conflated (2026-09-19) | 1 | no |
| BUG-295 | The ruler compares stored-label ACCURACY to a human-provenance SHARE (HIGH, gemma advisory overrides MEDIUM) | 1 | no |
| BUG-296 | F-14 pocket retarget is statistically null; the claim is withdrawn (MED, my instrument) | 1 | no |
| BUG-298 | No label carries human provenance; the floor gate is unsatisfiable (MED) | 1 | no |
| BUG-303 | Stored extraction_type over-claims causal_mechanism; normative_heuristic 50% mislabeled (HIGH, 2026-09-19) | 1 | no |
| BUG-304 | Stored content_type over-calls principle; stored discipline 47% wrong with 8 zero-agreement slots (HIGH, 2026-09-20) | 1 | no |
| BUG-312 | NEW: three divergent label snapshots (HIGH, provenance drift, 2026-09-20) | 1 | no |
| BUG-314 | Frozen ruler csv_sha256 provenance mismatch (MED, 2026-09-21) | 1 | no |
| BUG-315 | Hardcoded oMLX API key fallback (LOW-MED, C12, 2026-09-21) | 1 | no |
| BUG-316 | goose main-loop model is the known-bad agentic model (MED, Phase 3 risk, 2026-09-21) | 1 | no |
| BUG-317 | Bake-off arm layer silently ran the NLI arm on CPU (MED, own wiring, 2026-09-21) | 1 | yes |
| BUG-318 | Bake-off: config JSON braces killed the LLM arm + non-atomic artifact (HIGH, own wiring, 2026-09-21) | 1 | no |
| BUG-326 | (MED - BLOCKED 2026-09-21): the repair's TARGET NUMBERS do not reproduce on the live DB | 2 | no |
| BUG-331 | Serving-gate write to the production DB has no R5 review on record (MED, OPEN) | 1 | no |
| BUG-333 | (MED - OPEN 2026-09-21): the R5 verifier (gemma-4-E4B) can return a schema-shaped rubber stamp | 2 | no |
| BUG-334 | (MED - OPEN 2026-09-21): a pre-registered n is not automatically the measurable n | 1 | no |
| BUG-336 | (MED - OPEN 2026-09-21, NEW STANDING RULE): an agent's measurement claim is not evidence | 1 | no |
| BUG-341 | (HIGH — OPEN 2026-09-21, regression of BUG-311): the LIVE stage5 checkpoint is absent again | 2 | no |
| BUG-343 | (LOW-MED — OPEN 2026-09-21) — a smoke test asserts a checkpoint that its own fixture cannot produce | 2 | no |
| BUG-349 | (LOW — OPEN 2026-09-21, found by the session-11 forensic audit F-A) | 1 | no |
| BUG-351 | (LOW-MED — OPEN 2026-09-21, found by the session-11 audit F-C) | 1 | no |
| BUG-352 | (MED — OPEN 2026-09-21, found by the session-11 audit F-D) | 1 | no |
| BUG-354 | (MED — OPEN): the shared resolver rejects the catch-all on BOTH axes | 1 | no |
| BUG-355 | (MED — OPEN): one surface string, two canonicals — and a dead entry in the domain block of normalization_map | 2 | no |
| BUG-356 | (LOW — OPEN): the repair queue's own "Next:" line is stale and hides the real next action | 1 | no |
| BUG-359 | (LOW — process, LOGGED 2026-09-21): a carried "pending fix" note that was never re-verified | 1 | no |
| BUG-360 | (LOW — process, LOGGED 2026-09-21): a second stale carried claim in one session | 1 | no |
| BUG-366 | (LOW - process, OPEN): an LLM coder silently under-delivered (79 of 122 rows) | 1 | no |
| BUG-367 | (MED - OPEN, ruler data quality, found by the F-11 worksheet 2026-09-22): the human FORM column is mostly non-canonical spellings | 1 | no |
| BUG-377 | (LOW-MED — OPEN 2026-09-23, found by the session-18 audit): pidfiles that outlive their pid, one of them recycled | 1 | no |
| BUG-378 | (LOW-MED — OPEN 2026-09-23, found by the session-20 audit): repository hygiene drift | 1 | no |
| BUG-381 | (HIGH) | 1 | no |
| BUG-382 | (MED) | 1 | no |
| BUG-389 | MED - Two verdicts were derived from checks that could not resolve what they were checking (BUG-375 class), and both were WRONG: (a) | 1 | no |
| BUG-391 | (HIGH, OPEN) - the ratified abstention operating point is not reproducible on the ruler in force | 1 | no |
| BUG-398 | (MED, OPEN) - a receipt claimed a dated artifact that does not exist | 2 | no |
| BUG-400 | (HIGH, OPEN) - the sovereign corpus and the served store live inside a Dropbox File Provider domain (C3/C22) | 2 | no |
| BUG-401 | (MED, OPEN) - the disk-chore instruction handed to the owner could not execute, and it aimed at 2 percent of the deficit | 1 | no |
| BUG-406 | (HIGH, MITIGATED 2026-09-23) - the temp auto-purge rule had no declared-input guard: a sweep moved 35 declared inputs out of temp/ | 1 | no |
| BUG-411 | (LOW, OPEN) - D2577 cites D2454 as the source of the gemma-depth refutation, and D2454 says something else | 1 | no |
| BUG-412 | (LOW, OPEN) - the archive index declares an absolute cloud path with no guard that it still resolves | 1 | no |
| BUG-415 | (MED, OPEN 2026-09-23) - depth is the only production axis with NO anchor row, while D2577 plans a fine-tuned depth model that D274f says | 1 | no |
| BUG-416 | (MED, OPEN 2026-09-23) - the depth axis is not a MENU: no config surface declares its 4 classes, so nothing can verify, route or pin them | 1 | no |
| BUG-417 | (HIGH, OPEN 2026-09-23) - the A2 corrected list's headline candidate is NOT a duplicate: `blobs/` is the target store of 14 live symlinks, | 1 | no |
| BUG-419 | (LOW, OPEN 2026-09-23) - bug_status.json is schema-ASYMMETRIC: open is a list of objects, closed is a list of plain id strings | 2 | no |
| BUG-420 | (MED, OPEN 2026-09-24) - the anchor family has NO fb_id bridge: its item_id is a sheet-local row label (R001...), so existing human depth | 2 | no |
| BUG-425 | (MED, OPEN 2026-09-24) - the `domains` axis is owned by a DIFFERENT cohort (intersection 2/150) and the family registry never said so | 2 | no |
| BUG-426 | (HIGH, OPEN - UNRESOLVED) - twice asserted "the 150's domain axis was never asked" while the owner states it WAS done. My search was | 1 | no |
| BUG-427 | (LOW, OPEN) - the F-11 human instrument carries 4 trailing blank-`item_id` padding rows, so `len(rows)` is 154 while the anchor is 150 | 1 | no |
| BUG-431 | ANCHOR-4 FORM column was refreshed from ruler_raw, so the sheet's declared 1-4 menu is not what it holds (2026-09-24, MED, OPEN) | 1 | no |
| BUG-432 | (MED) - INSTANCE 2 (2026-09-24): the tracked sheet's whole CONTEXT block is also pre-consolidation, so the | 4 | no |
| BUG-433 | a committed artifact was clobbered by an out-of-band writer 3 hours later, silently (2026-09-24, HIGH, OPEN) | 1 | no |
| BUG-448 | (MED) - OPEN - the depth and domain axes had no consistency contract (existence gap, not a regression) | 1 | no |
| BUG-450 | (HIGH) - OPEN - the FORM (extraction_type) axis carries 150 labels with VOID rater provenance | 2 | no |
| BUG-451 | (MED) - OPEN - MEASURED: FORM (1-4) has ZERO discriminative power for depth-class-1 admission | 1 | no |
| BUG-452 | (LOW) - OPEN - the FORM panel is raw-agreement only, and it is 2 of 4 models | 1 | no |
| BUG-454 | (LOW) - OPEN - the token `flags` names two different things; the flag-consumer rail cannot see the new consumer | 1 | no |
| BUG-456 | (MED) - OPEN - the S4 "rolling" backup held 6 byte-identical slots: one recovery point, six names | 1 | no |
| BUG-464 | (CRITICAL) - OPEN - a bookkeeping column that reads as 192 open items when 4 cells are open | 1 | no |
| BUG-465 | (CRITICAL) - OPEN - a blank cell carries four meanings and the contract can only see one | 2 | no |
| BUG-466 | (HIGH) - OPEN - 148 adjudicated rows against a declared 150-row cohort, with no exclusion rule | 1 | no |
| BUG-468 | (CRITICAL) - OPEN - a digest recorded in prose for a live file that has since been written | 1 | no |
| BUG-475 | (CRITICAL) - OPEN (pipeline-side, needs owner ack) - a path constant bound at import cannot be isolated | 1 | no |
| BUG-477 | (LOW) - OPEN - the FORM coder columns are `label (margin)` strings, and `owner_form` is declared but empty | 1 | no |
| BUG-478 | OPEN (severity HIGH) - the only declared panel ingester REWRITES the ANCHOR-4 workbook and blanks the owner's adjudicated cells | 1 | no |
| BUG-480 | OPEN (severity MED) - the CLAIM-SHAPE gate is a perfect screen and a weak classifier: 10/11, not shippable | 1 | no |
| BUG-484 | (CRITICAL) - OPEN | 1 | no |
| BUG-520 | (MED, DETECTOR LANDED 2026-09-26) - a silent repair is not a protection from crashing; it is a protection from NOTICING | 2 | no |
| BUG-524 | (CRITICAL, OPEN 2026-09-26) - the STORES and COLUMNS axes had NO machine: two rails land, and their own controls found 3 defects in the | 1 | no |
| BUG-529 | (HIGH, OPEN 2026-09-26) - .pre-commit-config.yaml declares a C11/C12 gate that NOTHING invokes, and the hook slot has exactly ONE occupant | 1 | no |
| BUG-532 | (MED, OPEN 2026-09-26) - one lock, two homes: the session plan RESTATED the owner-instrument lock that a rail already checks | 1 | no |
| BUG-559 | (CRITICAL, STRUCTURAL - D-2666, OPEN 2026-09-26): a receipt can be cut over bytes joined to NO revision, so `mutability: human_authored` | 1 | no |
| BUG-593 | (OPEN, MED - the MUTATION GATE's fixture carries ONE commit, so a rule whose oracle joins GIT HISTORY cannot satisfy limb (iv) - FILED | 1 | no |
| BUG-594 | (MED, OPEN, 2026-09-29, D-2706) — chunker structural heading-splitting is DEAD (clean_markdown strips `#` before split_on_headings) | 1 | no |
| BUG-595 | (HIGH, OPEN, 2026-09-29, D-2706) — clean_markdown() never applies _CLEAN_SUBS (D2471); Pandoc/calibre residue in 41.4% of S1 bodies | 1 | no |
| BUG-604 | (HIGH, OPEN, 2026-09-30) — stage0_5 metadata extractor mis-splits "liber3.md" filenames, leaking title words into the author field (split | 2 | no |
| BUG-629 | (HIGH, OPEN, 2026-10-04) — S4 discipline=emerging regression 26.9% on the v4 re-chunk corpus (above the 15% threshold); 1,253 DEMOTIONS | 1 | no |
| BUG-630 | (MED, OPEN, 2026-10-04) — the cross-axis guard is TOO BLUNT: a raw label that is canonical on the OPPOSITE axis is forced to 'emerging' | 1 | no |
| BUG-635 | (HIGH, OPEN, 2026-10-04) — merged-call sparse classification is quarantined under D2371 as "empty application", masking the true failure | 1 | no |
| BUG-638 | (CRITICAL, OPEN, 2026-10-05) — governance/METRICS.jsonl append-only journal truncated 817→70 lines (747 samples lost); root cause | 1 | no |
| BUG-640 | (MED, IN PROGRESS, 2026-10-05) — D-2815 B&M discipline slot "entrepreneurship" string-collides with existing DOMAIN; owner ruling D-2829 | 1 | no |
| BUG-642 | (CRITICAL, OPEN, 2026-10-05) — alias_map.yaml retirement (D-2814) cascade: 14 consumers (pipeline/schemas.py + 13 scripts) | 1 | no |
| BUG-643 | (MED, IN PROGRESS, 2026-10-05) — dual abstention token 'none' (_ABSTENTION_VALUE) vs 'emerging' (catch_all); owner ruling D-2830 | 1 | no |
| BUG-648 | (MED, OPEN, 2026-10-05) — definition-anchored menu ~5k tokens/call bloat (prefix-cache amortization) | 1 | no |
| BUG-650 | (CRITICAL, PARTIAL, 2026-10-05) — full-204 A/B (D-2767) has no fail-closed guard against a frozen-invalid anchor; a pre-D-2820 kappa is | 1 | no |
| BUG-651 | (CRITICAL, PARTIAL, 2026-10-05) — S5 majority NLI aggregation hides supported claims + passes contradictory claims (D-2822 Gate A(d)) | 3 | yes |
| BUG-677 | (CRITICAL, OPEN, 2026-10-08) — two owner-facing truths for the SAME 60 items (ANCHOR-2 sheet vs frozen ruler) | 3 | no |
| BUG-680 | (MED, OPEN, 2026-10-08) — the upstream anchor faces still encode discipline abstention as the out-of-menu token 'emerging' (BUG-676 | 2 | no |
| BUG-698 | (HIGH, OPEN, 2026-10-10) — v8→v9 discipline-anchor off-menu rows are 22 in THREE categories, not the "7 delta rows" assumed in GATE-2; | 1 | no |
| BUG-700 | (HIGH - OPEN 2026-10-10): cross-generation entity identity gap (root cause of the dual-generation store) | 1 | no |
| BUG-701 | (HIGH - OPEN 2026-10-10): the anchor-store bridge binds 193/208 rows to the NO-LONGER-SERVED generation | 1 | no |
| BUG-702 | (MED - OPEN 2026-10-10): S5 `practicality` is STORED but was not a first-class retrieval facet | 1 | no |
| BUG-703 | (MED - OPEN 2026-10-10): 190/6,591 v9 rows have EMPTY `discipline_raw` while `discipline` is populated | 1 | no |
| BUG-704 | (MED - OPEN 2026-10-10): S4 taxonomy scatter — engineering/agentic principles misclassified into Human&Design / Method&Business / emerging | 1 | no |
| BUG-705 | (HIGH - OPEN 2026-10-10): the S5 recall path is still-pending code — and 2,258 neutral rows are recoverable | 1 | no |
| BUG-706 | (MED - OPEN 2026-10-10): the macro re-classify gate needs a v9-stamped referee | 1 | no |
| BUG-719 | (MED - OPEN 2026-10-12): the non-principle sidecars are not content-type pure, and the "81 tool_instruction remaining" figure was an | 1 | no |
| BUG-720 | (LOW - OPEN 2026-10-12): the S4 sidecar reconciliation tolerates a magic 7 instead of reconciling exactly | 1 | no |
| BUG-721 | (HIGH - OPEN 2026-10-12): a DELEGATE returned a FABRICATED code-review verdict without reading the code (false assurance) | 1 | no |
| BUG-723 | (MED - OPEN 2026-10-12): t11-unique corpus coverage debt after the superseded-run purge | 1 | no |
| BUG-728 | (LOW - OPEN 2026-10-12) — `source_authors` (FILE layer) repeats one source: 31 rows literally, 90 by carrier key | 1 | no |
| BUG-731 | (MED - OPEN 2026-10-12) — the undeclared-default census is 12 over its ceiling (PRE-EXISTING), and the rail's receiver list cannot see | 2 | no |
| BUG-736 | (MED - OPEN 2026-10-12) — the verifier instruments, measured: the R5 reviewer is uninformative ~40-50% of the time and the S5 NLI's edge is | 5 | no |
| BUG-737 | (MED - OPEN 2026-10-12) — the store's ABSENT SHAPE is `''` on 20 of 78 columns while the code declares `None` | 5 | no |
| BUG-738 | (MED - OPEN 2026-10-12) - R5 code review had NO deterministic layer: 7 of 43 verdicts were not decisions, and the deep auditor was the | 2 | no |
| BUG-743 | (LOW - OPEN 2026-10-12) - a DELEGATED reviewer's verdict is not re-readable after the fact, so a receipt that cites it must CAPTURE THE | 1 | no |
| BUG-748 | (MED - OPEN 2026-10-13) - D-2928's definition re-scope left 177 canonical rows ON the moved boundary, and the audit D-2905's precedent | 5 | no |
| BUG-749 | (HIGH - OPEN 2026-10-13) - 1,072 in-subject rows (16.3%) carry a discipline the live production mapper does NOT reproduce from their own | 5 | no |
| BUG-750 | (LOW - OPEN 2026-10-13) - a GENERATED artifact can go stale behind its own generator and no rail sees it: the canonical-labels reference | 1 | no |
| BUG-757 | (MED - OPEN, found 2026-10-13 while auditing the user-facing faces) - 125 open bugs carry NO severity token, so the open register cannot be | 1 | no |
| BUG-771 | (MED - OPEN 2026-10-13) - the review sheet compared every candidate against a golden state that no longer existed | 1 | no |
| BUG-772 | (HIGH - OPEN 2026-10-13) - corroboration is frozen by ONE run's clustering, so a later independent source can never raise a row's tier | 1 | no |
| BUG-773 | (HIGH - OPEN 2026-10-13) - the declared rule "a commit may never rewrite an existing row's body" is contradicted by the live upsert | 4 | no |
| BUG-774 | (MED - OPEN 2026-10-13, PREVENTIVE) - the planned non-book intake has no identity, and the branch it would fall to is the one a closed | 1 | no |
| BUG-780 | (HIGH - OPEN 2026-10-14) - WORK IDENTITY COLLAPSE: 84 work-pairs are ONE TEXT under TWO NAMES, so 530 "corroborated" rows (369 of them | 1 | no |
| BUG-781 | (HIGH - OPEN 2026-10-14) - THE IDENTITY MACHINERY HAD NO ENFORCEMENT POINT: the owner ledger sat 59 pairs PENDING for a fortnight while the | 1 | no |
| BUG-789 | (MED — OPEN) — the local model server's app config carries a Hugging Face token in plaintext | 1 | no |
| BUG-790 | (LOW — OPEN) — the ingest door's refusal names the WRONG TASK | 1 | no |
| BUG-793 | (MED — OPEN 2026-10-14) — Qwen3.8-27B prefills at 39 tok/s, four times worse than its parameter ratio predicts | 1 | no |
| BUG-795 | (LOW — OPEN 2026-10-14) — one ledger row carries a NULL model and 156,098,139 input tokens | 1 | no |
| BUG-797 | (MED — OPEN 2026-10-15) — the `llmfit` preflight cell is a control that CANNOT FAIL | 1 | no |
| BUG-800 | (LOW — OPEN 2026-10-15) — the approved corpus-name rename is a CASCADE until it rides a re-ingest | 1 | no |
| BUG-802 | (MED — OPEN 2026-10-15) — the $0 local engine does not survive a reboot, and nothing starts it | 1 | no |
| BUG-803 | (MED — OPEN 2026-10-15) — a prefill reading without the POOL STATE it was taken at is not comparable either | 2 | no |
| BUG-805 | (MED — OPEN 2026-10-15) — decode is a function of CONTEXT LENGTH: the decode axis was measured on tiny prompts | 1 | no |
| BUG-806 | (LOW - OPEN 2026-10-15) - my bench wrote its receipt only on the SUCCESS path, so the two REFUSALS were not persisted | 1 | no |
| BUG-810 | (MED - OPEN 2026-10-15) - a YAML insert that re-parents a mapping passes every parse check and is caught only by the consumer | 1 | no |
| BUG-811 | (HIGH - OPEN 2026-10-15) - a new instrument told three lies before its own selftest was written | 1 | no |
| BUG-812 | (MED - OPEN 2026-10-15) - a comment inserted into a plist silently broke the XML, and launchd reported only "Input/output error" | 1 | no |
| BUG-813 | (MED - OPEN 2026-10-15) - the cache was enabled before its baseline was taken | 1 | no |
| BUG-815 | (HIGH - OPEN 2026-10-15) - `goose run` was not bound to the local engine, so a headless agent run went elsewhere | 1 | no |
| BUG-817 | (HIGH - OPEN 2026-10-15) - a failed edit was read as a success, so two declared config blocks never existed while three instruments | 2 | no |
| BUG-818 | (MED - OPEN 2026-10-15) - the retire tool's dry run promises a park and its code performs a delete; and safe_delete would copy model | 1 | no |
| BUG-819 | (MED - OPEN 2026-10-15) - a face that says "generated from the live oMLX registry" was hand-copied and had drifted | 1 | no |
| BUG-820 | (MED - OPEN 2026-10-15) - a guard artifact rewritten by a generic YAML dumper loses the comments that ARE the guard | 1 | no |
| BUG-832 | (MED - OPEN 2026-10-15) — the session brain is the provider a CLOSED bug banned, and nothing in the repo can see it change | 5 | yes |
| BUG-834 | (MED - OPEN 2026-10-15) — a delegate's handle did not resolve, so the deliverable of an in-process delegation was unretrievable in the same | 1 | no |
| BUG-836 | (MED - OPEN 2026-10-15) - the R5 cross-family review route produced NO usable review from either local verifier, and one of the two | 1 | no |
| BUG-846 | (LOW - OPEN 2026-10-16) - governance/buglog.md is a REGISTER while the intake assessment is only a DOCUMENT: a rejected research finding | 1 | no |
| BUG-862 | (MED — OPEN 2026-10-16) — scripts/census_source_names.py now measures TWO MATERIALISATIONS of one work and config/ingest_identity_gate.yaml | 1 | no |
| BUG-869 | (MED — OPEN 2026-10-16) — pipeline/subagent_fanout.py delivered an `async: true` delegate as a FOREGROUND run that BLOCKED its parent, and | 1 | no |
| BUG-876 | (MED, OPEN 2026-10-17) — THE ATTRIBUTION CONTROL CANNOT GO GREEN ON THE REGISTRY IT MEASURES | 1 | no |
| BUG-877 | (MED, OPEN 2026-10-17) — A GOVERNED WRITE TO THE HARNESS HOME DOES NOT SURVIVE: scripts/check_harness_homes.py reads CONFLICT again, and no | 1 | no |
| BUG-879 | (LOW, OPEN 2026-10-17) — THE BIRTH RECORD NAMES A STDIO MEMBER BY ITS COMMAND, SO `scripts/goose_profile.py --born` CANNOT DISTINGUISH TWO | 1 | no |
| BUG-889 | (MED, OPEN 2026-10-17) — `scripts/normalise_corpus_names.py --census` CANNOT SEE THE 6 NFD NAMES IT EXISTS TO CURE: ITS DEFECT CLASSES ARE | 1 | no |
| BUG-890 | (MED, ADDRESSED 2026-10-17) — `AGENTS.md#delegate_rules` STILL CARRIES DELEGATE-002's "SINGLE-SHOT ONLY / 6.8→0.4 tok/s COLLAPSE", A CLAIM | 1 | no |
| BUG-891 | (MED, OPEN 2026-10-17) — `config/agent_surface.yaml`'s SWAP CHECKLIST NAMES A RENDER SOURCE THAT DOES NOT EXIST, SO EVERY CORRECTION TO | 1 | no |
| BUG-899 | (MED — OPEN 2026-10-17) — `pipeline/stage0_convert.py` — `--book` CAN SILENTLY SKIP A WORK WHOSE NAME IT HAS SEEN BEFORE | 1 | no |
| BUG-900 | (MED — OPEN 2026-10-17) — A BOOK CAN PASS EVERY CONTAINER PROBE IN `pipeline/container_integrity.py` AND STILL BE UNCONVERTIBLE, AND THIS | 2 | no |
| BUG-901 | (MED — OPEN 2026-10-17) — `pipeline/ingest_gate.py` — THE INGEST DOOR COUNTS A WORK'S OWN CONVERSION AS A DUPLICATE OF ITSELF | 2 | no |
| BUG-902 | (MED — OPEN 2026-10-17) — THE ROUTE-GRAPH DEBT WAS OVER ITS SHRINK-ONLY CEILING IN `config/capability_registry.yaml` BEFORE TODAY'S FINDINGS | 1 | no |
| BUG-905 | (MED — OPEN 2026-10-17) — THE KINDLE ENGINE EXISTS AND STILL CANNOT BE USED: config/ingest_identity_gate.yaml DECLARES A KIND FOLDER THAT | 1 | no |
| BUG-906 | (LOW — OPEN 2026-10-17) — A READ-ONLY DELEGATE RUN CANNOT BE CLOSED AS `done`: scripts/delegate_journal.py REFUSES `--artifact none` | 1 | no |
| BUG-909 | (HIGH — OPEN 2026-10-17) — THE ONLY SHADOW RUNG THAT WORKS IS A SINGLE POINT OF FAILURE: EVERY LibGen FRONT ANSWERS `500 | 2 | no |
| BUG-911 | (MED — OPEN 2026-10-17) — THE ONLY ROUTE INTO ANNA'S ARCHIVE IS A HEADED BROWSER WINDOW | 3 | no |
| BUG-912 | (LOW — OPEN 2026-10-17) — An `open_access` ROUTE CAN DELIVER AN HTML LANDING PAGE FOR A DOI | 1 | no |
| BUG-914 | (MED — OPEN 2026-10-17) — THE LANE RECORDS DELIVERY AND NEVER CUSTODY, SO IT PAID THE SHADOW PRICE FOR A WORK THE CORPUS ALREADY HELD | 1 | no |
| BUG-915 | (MED — OPEN 2026-10-17) — THE DOCLING BUDGET'S DECLARED BASIS IS **BYTES**, AND BYTES DO NOT PREDICT CONVERSION COST (MEASURED r = −0.131) | 1 | no |
| BUG-919 | (MED, OPEN 2026-10-18) — A SECOND ARTEFACT DEFECT: WHITESPACE PADDING, AND ARTEFACTS NO ENGINE PRODUCED | 1 | yes |
| BUG-921 | (MED, OPEN 2026-10-18) — 19 DUPLICATE STEMS (38 FILES) IN THE CORPUS MD FROM FILENAME PUNCTUATION DRIFT; NO PER-WORK DEDUP KEY | 3 | yes |
| BUG-948 | (MED, OPEN 2026-10-19) — owner_marks.rule_digest is a whole-file sha256; any append to the rule file stale-ifies the pair object | 1 | no |
| BUG-950 | (HIGH, OPEN 2026-10-20) — THE HARNESS ABORTS A LOCAL-MODEL REQUEST AT ~120 s AND REPORTS IT AS "Failed to read response body: error | 2 | no |
| BUG-951 | (HIGH, OPEN 2026-10-20) — gpt-oss-20b-MXFP4-Q8 (`GOOSE_PLANNER_MODEL`) EMITS A MALFORMED HARMONY HEADER, SO TOOL NAMES ARRIVE AS | 6 | no |
| BUG-964 | (LOW, OPEN 2026-10-22) — gpt-oss-20b same-row verdict flip: NONE(0.1) -> MATCH(0.85) on R111 (determinism unverified) | 2 | no |
| BUG-967 | (LOW, OPEN 2026-10-23) — the Phase 0 receipt reports S0.5 as "identical" over two EMPTY sets | 1 | no |
| BUG-972 | (LOW, OPEN 2026-10-23) — `r5_code_review.py --out <a path outside the repo>` writes the verdict, then DIES with a traceback | 1 | no |
| BUG-999 | (MED — OPEN 2026-10-24) — the store mutated at 19:07:30 with NO MUTATION_JOURNAL entry: the single-concept write path bypasses the | 1 | no |
| BUG-1001 | (LOW, OPEN 2026-10-25) — `guard_stacks_single_source.py` went RED once on a transient engine blip, so a flaky live-dependency can write a | 2 | no |
| BUG-1002 | (LOW - OPEN 2026-10-25) - the delegate journal's END vocabulary cannot express a READ-ONLY run: `done` demands an artifact, and | 1 | no |
| BUG-1024 | (MED - OPEN, OWNER-OWED 2026-10-26) - the oMLX Hugging Face token has NO Settings surface: two instructions named a door that does not | 1 | no |
| BUG-1028 | (LOW - OPEN 2026-10-26, RE-SCOPED out of BUG-1020 limb 2) - a delegate failure is reported as the word `Other`: the harness names no cause, | 1 | no |
| BUG-1030 | (MED, OPEN 2026-10-26) — the governance rail surface accreted five hidden couplings, so any consolidation is a non-atomic cascade (future | 1 | no |
| BUG-1033 | (MED, OPEN 2026-10-26) - market research had NO reference-class obligation, so a 2x throughput gap to a rival RUNTIME sat undetected across | 2 | no |
| BUG-1034 | (HIGH, OPEN 2026-10-26) - the execute_javascript bridge ran each tools.call TWICE, so one append landed TWO identical blocks in AGENTS.md | 1 | no |
| BUG-1035 | (MED, OPEN 2026-10-26) - the decision register has NO governed append route, so every hand append leaves its bytes attributable to no | 1 | no |
| BUG-1036 | (MED, OPEN 2026-10-26) - DECISION-LOG's tier tables lag the register by 22 records and NO rail can tell that from curation: the face | 1 | no |
| BUG-1041 | (MED, OPEN) - a reviewer's stability cannot be re-measured: model_eval_suite has no re-run channel | 1 | no |
| BUG-1049 | (LOW, OPEN 2026-10-27) - the severity vocabulary is DECLARED as MED and WRITTEN as MEDIUM: 20 headings use the undeclared word, and a bug | 1 | no |
| BUG-1050 | (HIGH, OPEN 2026-10-27) - `hf cache prune` names the SERVED snapshot of a live model as "detached", and `du -shL` reports 48G for a 16G | 1 | no |
| BUG-1051 | (HIGH, OPEN 2026-10-27) - oMLX 0.7.3rc1 makes the RATIFIED advisory best-arm UNLOADABLE (pplx-decider -> HTTP 409 on both endpoints), and | 1 | no |
| BUG-1052 | (MED, OPEN 2026-10-27) - rc1 ships `specprefill_enabled: true` on three models whose prompts never reach its 8192-token trigger: a | 2 | no |
| BUG-1053 | (MED, OPEN 2026-10-27) - the documented §7.1 re-baseline command cannot run on this host: bare `python3` is /usr/bin/python3, which has no | 1 | no |
| BUG-1054 | (MED, OPEN 2026-10-27) - the delete-safety test has TWO more holes: the served portfolio spans 3 roots, and the engine's pool (17 ids) is | 1 | no |
| BUG-1055 | (MED, OPEN 2026-10-27) - `plan` and `analyze` are assigned on SPEED alone: a REAP-pruned 19B now holds both over a 27B, and nothing | 1 | no |
| BUG-1056 | (MED, OPEN 2026-10-27) - the handover was UNRUNNABLE AS WRITTEN: interactive zsh does not treat `#` as a comment, so the verification line | 1 | no |
| BUG-1057 | (MED, OPEN 2026-10-27) - after the bytes were deleted the engine still ADVERTISED the model and kept its full flag set: a declaration with | 1 | no |
| BUG-1058 | (MED, OPEN 2026-10-27) - `hf cache delete` reported "freed 24.1G" with no measured counterpart: the cache arithmetic accounts for the 14G | 1 | no |
| BUG-1059 | (MED, OPEN 2026-10-27) - the inventory has a reference axis no check follows: one model's weight shards are symlinks INTO another model's | 1 | no |
| BUG-1064 | (MED, OPEN 2026-10-27, root cause MEASURED and named) - a reasoning model cannot emit a verdict at the declared budget: | 1 | no |
| BUG-1069 | (MED, OPEN 2026-10-27) - the store census partitions the HUB, so a store the engine also writes is outside every class it can report - and | 1 | no |
| BUG-1074 | (LOW, OPEN 2026-10-27) - the delegate journal's `--model` is a CALLER'S DECLARATION and nothing compares it to the model that did the work, | 1 | no |
| BUG-1076 | (MED, OPEN 2026-10-27) - "unverifiable" is ONE word for a harmless duplicate id and for a role model that cannot be reached, and nothing | 1 | no |
| BUG-1077 | (MED, OPEN 2026-10-27) - THE RECEIPT LEDGER HAS NO WRITER: `governance/calibration_receipts.jsonl` is declared append-only, 36 rows rest on | 1 | no |
| BUG-1103 | (MED, OPEN 2026-10-28) — THE GOVERNED WRITER IS R5-UNREVIEWABLE: `scripts/recompute_decision_summary.py` is 119,095 chars and gpt-oss-20b | 1 | no |
| BUG-1106 | (MED, OPEN 2026-10-28) — THE PROMOTED gpt-oss DEEP REVIEWER IS DECLARED BUT NOT MECHANICALLY ENFORCED AT ANY LANDING BOUNDARY | 1 | no |
| BUG-1107 | (MED, OPEN 2026-10-28) — harness_policy.yaml L4 STILL ROUTES interactive_edit_loop_short_context TO gemma, A native_two_step_fail MODEL — A | 1 | no |
| BUG-1113 | (MED, OPEN 2026-10-30) — THE `toolcalling` CELL DECLARES `max_tokens=200` WHILE THE VERIFIER'S `thinking_budget` IS 256, SO A REASONING | 2 | no |
| BUG-1126 | (MED, OPEN 2026-10-31) - the M1 environment gate REFUSES a run launched from a wrapper, because the wrapper's own command line carries the | 1 | no |
| BUG-1133 | (MED, OPEN 2026-10-31) - `~/.omlx/drafts` holds real model bytes and is NOT in the delete-safety roots, so the four-axis gate answers "not | 1 | no |
| BUG-1136 | (MED, OPEN 2026-10-31) - a rail verdict may promote a PROXY measurement to a fact about the subject, and nothing in the working rules names | 1 | no |
| BUG-1141 | (HIGH, OPEN 2026-10-31) — THE RESOLVER SEATS THREE ROLES FROM A GATE ROW IT CANNOT RE-DERIVE: the bench it reads carries no | 1 | no |
| BUG-1150 | (MED, OPEN 2026-10-31) — THE REGISTER OF RECORD FOR TASKS HAS NO OWNERSHIP DECLARATION AT ALL | 1 | no |
| BUG-1152 | (MED, OPEN 2026-10-31) — THE EMBEDDING FUNCTION HAS NO DECLARED IDENTITY, SO A BACKEND SWAP CHANGES SEMANTICS IN SILENCE | 1 | no |
| BUG-1154 | (MED, OPEN 2026-10-31) — THE ADVERTISED WINDOW IS A TOTAL WINDOW, AND NO ROUTE RECORDS THE PROMPT CEILING, SO A "128K LOOP" READS AS | 1 | no |
| BUG-1156 | (MED, OPEN 2026-10-31) — A DELEGATE INHERITS NO PATH AND NO TURN BUDGET TO SPARE, SO A COMMAND THAT WORKS IN THE PARENT FAILS IN THE CHILD | 1 | no |
| BUG-1159 | (MED, OPEN 2026-11-01) - `write_document` REPORTS `mode="regenerate"` FOR EVERY WHOLE-DOCUMENT WRITE, APPENDS INCLUDED, SO THE JOURNAL | 1 | no |
| BUG-1160 | (HIGH, OPEN 2026-11-01) - THE BOOT SEQUENCE CHECKS THE ENGINE AND STARTS NOTHING, SO A SESSION OPENED ONTO A DEAD ENGINE FAILS EVERY LOCAL | 1 | no |
| BUG-1162 | (MED, OPEN 2026-11-01) - THE CLOUD PROVIDER ID RESOLVES BUT ITS DEFINITION HOME IS NOT LOCATABLE BY INSPECTION, SO AN EDIT TO THE CLOUD | 1 | no |
| BUG-1165 | (MED, OPEN 2026-11-01) — thinking effort is a GLOBAL harness knob, so a cheap escalation cannot turn reasoning off | 1 | no |
| BUG-1166 | (LOW, OPEN 2026-11-01) — the provider started billing for server-side Search & Fetch per request on 2026-10-31T16:00Z, and whether this | 1 | no |
| BUG-1178 | (HIGH, OPEN 2026-11-01) — AN AGENT'S MOST DANGEROUS WRITE IS OUTSIDE THE HORIZON OF EVERY RAIL | 1 | no |
| BUG-1179 | (HIGH, OPEN 2026-11-01) — THE CONTEXT WINDOW IS A TASK-SHAPING CONSTRAINT: a 125,592-byte input cost 19 compactions, half the brain's | 1 | no |
| BUG-1181 | (HIGH, OPEN 2026-11-01) — AN UNLOAD OF ANY RESIDENT MODEL STOPS THE SCHEDULER THAT EVERY OTHER RESIDENT MODEL IS USING, so the caller sees | 4 | no |
| BUG-1190 | (LOW, OPEN 2026-11-02) — THE FILE THAT DECIDES WHICH RAILS RUN CANNOT BE REVIEWED AT ALL: the justfile is 3,324 chars past the reviewer's | 1 | no |
| BUG-1195 | (MED, OPEN 2026-11-02) — THE INSTRUMENT DOES NOT REACH THE REGIME THAT FAILED: the reviewer's worst observed failure is a 62,743-character | 1 | no |
| BUG-1199 | (MED, OPEN 2026-11-02) — ONE RUN IS ONE DRAW, AND THE OVER-BLOCK RATE HAS NO CEILING: the same fixture item was answered INSUFFICIENT on | 2 | no |
| BUG-1202 | (MED, OPEN 2026-11-02) — A TASK ROW'S `source:` IS FROZEN **AND** UNRAILED, SO A CITATION TO A DECISION THAT DOES NOT EXIST CAN NEITHER BE | 1 | no |
| BUG-1204 | (MED, OPEN 2026-11-02) — PROSE INSIDE AN append_only FILE CANNOT BE CORRECTED, SO A DATED MEASUREMENT'S UNDATED CONCLUSION OUTLIVES ITS | 1 | no |
| BUG-1206 | (MED, OPEN 2026-11-03) — A REGISTER THAT CANNOT CORRECT ITS OWN PROSE: `config/task_register.yaml` refuses every cell but | 1 | no |
| BUG-1207 | (HIGH, OPEN 2026-11-03) — THE ROUTING HOME HAS NO OWNER: `config/model_assignments.yaml` is the file that actually carries a role and it is | 1 | no |
| BUG-1232 | (MED, OPEN 2026-11-03) — 67 RECIPES END IN `|| [ $? -eq 2 ]`, SO 67 WAYS TO SAY "CANNOT MEASURE" EXIT 0 | 2 | no |
| BUG-1238 | (MED, OPEN 2026-11-04) — NINE LEDGERS ARE STILL APPENDED BY READ-MODIFY-REPLACE, WHILE THE GUARDED APPENDER THAT NOW HOLDS A LOCK EXISTS | 2 | no |
| BUG-1239 | (HIGH, OPEN 2026-11-04) — `MAXWELL_RUN_ID` IS DERIVED FROM A SECOND-RESOLUTION STAMP, SO TWO PIPELINE RUNS STARTED IN ONE SECOND SHARE THE | 1 | no |
| BUG-1246 | (MED, OPEN 2026-11-04) — the free lane has no audit independent of its own door: the fan-out ledger's only reader is a selftest fixture, so | 1 | no |
| BUG-1254 | (MED, OPEN 2026-11-04) — THE DECLARED REVIEW WIDTH CAN COST VERDICT QUALITY | 2 | no |
| BUG-1258 | (MED, OPEN 2026-11-04) — A RAIL THAT EXISTS BECAUSE A MODEL COULD NOT DO SOMETHING HAS NO EXPIRY AND NO RE-TEST | 2 | no |
| BUG-1261 | (MED, OPEN 2026-11-05) — THE WHOLE-SET VERDICT DEPENDS ON WHICH `python3` THE CALLER EXPORTED: the same tree, the same head and the same | 2 | no |
| BUG-1264 | (MED, OPEN 2026-11-05) — THE DEEP-TIER REVIEW JUDGES THE FILE, NOT THE DIFF, SO A ONE-LINE FIX INHERITS THE FILE'S STANDING VERDICT AND THE | 2 | no |
| BUG-1280 | (MED, OPEN 2026-11-05) - FOUR CLAIMS THIS SITTING PUBLISHED THAT ITS OWN MEASUREMENT DOES NOT SUPPORT, FOUND BY THE FORENSIC AUDIT IT | 1 | no |
| BUG-1285 | (MED, OPEN 2026-11-05) - THE DEEP REVIEWER RETURNED INSUFFICIENT AND THEN APPROVE ON THE SAME PRE-IMAGE, SO AN APPROVE OBTAINED BY | 1 | no |
| BUG-1299 | (MED, OPEN 2026-11-06) — THE `claim_unsupported` CLASS READS A REPORT **NO STAGE WRITES**: `gaps.verify_report` names | 1 | no |
| BUG-1303 | (MED, OPEN 2026-11-06) — `search_vector` CANNOT SAY WHICH MODE ANSWERED: the vector leg degrades to FTS, returns rows with NO `distance`, | 1 | no |
| BUG-1306 | (LOW, OPEN 2026-11-06) — A REGISTER ROW'S TITLE RESTATED A MEASUREMENT, AND NOBODY RE-MEASURED IT: T-337 said 98,495 chars for a file that | 1 | no |
| BUG-1320 | (MED, OPEN 2026-11-06) — THE LADDER DECLARES WHAT EACH FREE RUNG IS FOR, AND NOTHING READS IT: a wave may put the 1M-token question on the | 1 | no |
| BUG-1333 | (HIGH, OPEN 2026-11-07) — THE GOLDEN SET WAS ANCHORED FROM THE LIST IT IS SCORED AGAINST, SO recall@10 = 1.000 IS AN ARITHMETIC IDENTITY, | 2 | no |
| BUG-1337 | (HIGH, OPEN 2026-11-07) — 58 OF 69 DECLARED FEEDS DELIVER NOTHING, AND NOTHING IN THE TREE READS feed.opml AT ALL | 2 | no |
| BUG-1338 | (MED, OPEN 2026-11-07) — THE BILL IS AN INPUT BILL, AND THE ONE POLICY THAT GOVERNS WHICH MODEL PAID FOR IT CANNOT BE CHECKED AFTER THE FACT | 1 | no |
| BUG-1340 | (MED, OPEN 2026-11-07) — THE ATTENTION LANE HAS NO RSS DOOR, AND THE BLOCKED THING WAS NEVER THE CAPABILITY: THE OPEN WEB SERVES LISTINGS | 1 | no |
| BUG-1342 | (MED, OPEN 2026-11-07) — ONE `safe_append` INVOCATION WROTE THE SAME 60-LINE BLOCK TWICE INTO THE CANONICAL BUG REGISTER, AND NOTHING | 1 | no |
| BUG-1343 | (HIGH, OPEN 2026-11-07) — AN OBEYED DIRECTIVE BECOMES A `route=NULL` THAT NOTHING DISTINGUISHES FROM A GENUINE FINDING | 7 | no |
| BUG-1348 | (HIGH, OPEN 2026-11-07) — THE DOOR CANNOT SAY "THE CORPUS HAS NO ANSWER": no score, no distance, no abstention, so an agent reads a lexical | 2 | no |
| BUG-1358 | (LOW, OPEN 2026-11-09) — FOUR MODULES APPLY THE `reasoning_off_prefix` THE CONFIG DECLARES AND THE S2 EXTRACTION PATH APPLIES NONE OF IT | 1 | no |
| BUG-1361 | (MED, OPEN 2026-11-09) — THE OWNER LANE HAS READ ZERO SINCE IT WAS BUILT, BECAUSE AN OWNER ACT IS NEVER PARKED AS A ROW | 1 | no |
| BUG-1362 | (MED, OPEN 2026-11-09) — THE DB BACKUP WAS FIXED AND THE ROTATION IT WAS ORDERED WITH WAS NEVER BUILT, SO SEVEN WEEKS OF SNAPSHOTS | 1 | no |
| BUG-1363 | (MED, OPEN 2026-11-09) — A GATE IS PROSE NO INSTRUMENT READS, SO ITS TWO CHECKABLE CLAIMS GO UNCHECKED: THE COMMANDS IT NAMES AND THE | 1 | no |
| BUG-1366 | (LOW, OPEN 2026-11-09) — A RESTART RE-DERIVES THE ENGINE'S `default_model`, WHILE TWO CONFIG FILES CARRY HAND-WRITTEN CLAIMS ABOUT WHICH | 1 | no |
| BUG-1367 | (MED, OPEN 2026-11-09) — THE LANE CENSUS CLASSIFIES BY "THE PATH EXISTS", NOT "THE INSTRUMENT CAN DECIDE", AND DROPS DECLARATIONS FOUR MORE | 8 | no |
| BUG-1373 | (HIGH, PARTIALLY FIXED 2026-11-09) - AN ADMIN-API RESTART CAN LEAVE THE ENGINE DOWN WITH THE APP ALIVE, AND THE ENGINE GUARD COULD NOT HEAL | 1 | no |
| BUG-1380 | (HIGH, OPEN 2026-11-10) — THE REGISTER SAYS gpt-oss CAN TAKE 131,072 TOKENS AND THE ENGINE REFUSES 32,866: NOTHING CONTESTS A DECLARED | 3 | yes |
| BUG-1382 | (HIGH, OPEN 2026-11-10) — A 135K-TOKEN PREFILL STARVES THE WHOLE ENGINE FOR QUARTER OF AN HOUR AND LOGS NOTHING WHILE IT DOES: the operator | 2 | no |
| BUG-1384 | (MED, OPEN 2026-11-10) — A HANDOFF RESTATED A TASK STATE FROM MEMORY AND OFFERED A 14 GB RE-DOWNLOAD OF BYTES THE OWNER HAD ALREADY ORDERED | 1 | no |
| BUG-1392 | (MED, OPEN 2026-11-11) — THE RESIDENCY PREDICATE IS A LOWER BOUND, SO A HOLDER CAN PASS IT AND STILL FORCE A PREFILL THROTTLE: the number | 1 | no |
| BUG-1395 | (HIGH, OPEN 2026-11-11) - two records were minted with `write_guard.append_lines`, so the SEMANTIC mint gate never ran, and the registry | 1 | no |
| BUG-1400 | (MED, OPEN 2026-11-11) - the buglog has no repair route for an entry whose BODY names an id that carries no heading, so the only exit is a | 1 | no |
| BUG-1406 | (MED, OPEN 2026-11-11) — THE MISSION WORKLIST IS STATED IN TWO UNITS THAT DIFFER BY TEN, and the operative one is the DOOR's, not the byte | 1 | no |
| BUG-1407 | (LOW, OPEN 2026-11-11) — FIVE KEEP/AGE PARAMETERS IN config/retention.yaml ARE READ BY NOTHING, so the regenerable proposal applies no age | 1 | no |
| BUG-1408 | (MED, OPEN 2026-11-11) — 160 OF THE DOOR'S 185 NAME-DEFECT ROWS CANNOT BE NAMED BY THE ONLY NAMING INSTRUMENT, AND THE 25 THAT CAN HAVE NO | 1 | no |
| BUG-1410 | (MED, OPEN 2026-11-12) — 7.1 GiB SITS IN `knowledge pipeline/admission_quarantine`, WHICH NO DECLARED RETENTION HOME COVERS | 2 | no |
| BUG-1416 | (MED, OPEN 2026-11-12) — THE R5 RAIL HAS GONE QUIET ON THE TREE'S MOST CONSEQUENTIAL WRITER: at 96,646 chars `scripts/apply_admission.py` | 1 | no |
| BUG-1419 | (MED, OPEN 2026-11-12) — AN EPUB THAT OPENS AS A ZIP AND WHOSE MANIFEST PANDOC REFUSES: the declared probe proves the CONTAINER is whole | 1 | no |
| BUG-1430 | (MED, OPEN 2026-11-12) — THE PEN LANE'S PROBE PROVES THE CONTAINER OPENS, NOT THAT THE CONTAINER CARRIES TEXT: 18 OF 27 PDFs IN ONE FOLDER | 1 | no |
| BUG-1432 | (HIGH, OPEN 2026-11-12) — CLUSTER IDENTITY IS AN ORDINAL, NOT A FUNCTION OF THE CLUSTER'S CONTENT: `cluster_id` names "the 7th community | 1 | no |
| BUG-1433 | (HIGH, OPEN 2026-11-12) — THE PARTITION IS NOT INSERTION-STABLE: adding 5% to the corpus re-cuts 98.9% of the cluster memberships, so no | 1 | no |
| BUG-1435 | (MED, OPEN 2026-11-13) — THE ACCUMULATOR GROWS THE EVIDENCE SET BUT NOT ITS PROJECTIONS: `source_ids` unions to N sources while | 3 | no |
| BUG-1436 | (HIGH, OPEN 2026-11-13) — A TORN CHECKPOINT LINE IS DATA LOSS NOTHING COUNTS: `stage2_extract/t11/checkpoint.jsonl` line 1 lost 8 field(s) | 1 | no |
| BUG-1437 | (LOW, OPEN 2026-11-13) — THE TEST-ISOLATION GUARD ATTRIBUTES ANY FILESYSTEM CHANGE TO THE TEST SUITE, so while a real stage is running it | 1 | no |
| BUG-1438 | (HIGH, OPEN 2026-11-13) — continuous batching is NOT bitwise-deterministic on oMLX 0.8.0rc1: the D2492 byte-identity gate FAILS, and the | 2 | no |
| BUG-1439 | (HIGH, OPEN 2026-11-13) — THE DEPTH CONFORMANCE FLOOR APPLIES A KRIPPENDORFF **ALPHA** CONVENTION AS A **COHEN'S KAPPA** GATE, AND THE | 1 | no |
| BUG-1440 | (HIGH, OPEN, 2026-11-13) — the depth enum has a SECOND home in an R5-UNCOMMITTABLE file, so the duplication can be seen and cannot be | 1 | no |
| BUG-1445 | (HIGH, OPEN 2026-11-13) — `run.default_id` NAMES THE SUPERSEDED CORPUS AND NOTHING IN THE REPOSITORY COMPARES IT TO THE CORPUS, SO EVERY | 1 | no |
| BUG-1446 | (HIGH, OPEN 2026-11-13) — THE DEPTH CLASSIFIER IS A NEAR-CONSTANT "domain" PREDICTOR ON THE FROZEN ANCHOR (κ=0.1864) AND DOES NOT REPRODUCE | 1 | no |
| BUG-1447 | (MED, OPEN 2026-11-13) — THE POINTER FLIP HAS FOUR SITES, NOT ONE, AND TWO OF THEM ARE STALE HARDCODES: the serving-layer canonical run, | 1 | no |
| BUG-1455 | (MED, OPEN 2026-11-14) — S2's FAILED-CLUSTER GATE IS PER-ATTEMPT, SO A RESUME DILUTES IT | 1 | no |
| BUG-1458 | (MED, OPEN 2026-11-14) — ONE FILE'S R5 HISTORY SHOWS THE INSTRUMENT ABSTAINING, THEN REJECTING, ON CLAIMS ITS OWN CLAUSE REFUSES | 1 | no |
| BUG-1459 | (MED, OPEN 2026-11-14) — THE SUPERVISOR'S PER-ATTEMPT LOG IS NAMED BY ATTEMPT NUMBER, SO A FRESH INVOCATION OVERWRITES THE KILLED RUN'S | 1 | no |
| BUG-1460 | (MED, OPEN 2026-11-14) — THE CODE FINGERPRINT IS WRITTEN ONLY AT THE END OF A RUN, SO IT CANNOT PROTECT THE CASE IT EXISTS FOR | 1 | no |
| BUG-1461 | (MED, OPEN 2026-11-14) — NINE SUPERSEDED SCRIPTS CARRY A LIVE POST TO A PAID ENDPOINT, AND THE FOLLOW-ON THAT NAMED THEM WAS NEVER GIVEN A | 1 | no |
| BUG-1462 | (MED, OPEN 2026-11-14) — THE CORPUS'S PROVENANCE IS ASSEMBLED FROM THINGS THAT ARE NOT THE CODE THAT RAN: HEAD RE-STAMPS A DOCS-ONLY | 1 | no |
| BUG-1463 | (MED, OPEN 2026-11-14) — THE R14 STAMP NAMES THE ENGINE ARM AND NOT THE PIPELINE KNOBS, SO TWO ARMS TAKEN FROM ONE COMMIT CARRY ONE | 1 | no |
| BUG-1464 | (MED, OPEN 2026-11-14) — `max_cluster_size` IS A REQUEST, NOT A CONTROL: ALL 284 BREACHES ARE CONVERGENT AND THEY CARRY 51.1% OF THE | 4 | no |
| BUG-1465 | (HIGH, OPEN 2026-11-14) — THE S5 EVIDENCE GATE IS BLIND TO TWO-COLUMN SCRAMBLED SOURCE: 100% OF SCRAMBLED-SOURCE FBs PASS IT UNTOUCHED, SO | 3 | no |
| BUG-1467 | (HIGH, OPEN 2026-11-14) — `DIRTY` IS NOT A SAFE CLASS AND `fragment_share` IS NOT A CORRUPTION VERDICT: ON 7 HUMAN-JUDGED `DIRTY` BUNDLES | 1 | no |
| BUG-1472 | (MED, OPEN 2026-11-14) — THE GOLD FILTER REGENERATES THE ANSWER SHEET FROM ITS OWN SOURCE AND WOULD SILENTLY DESTROY THE HUMAN COLUMNS | 1 | no |
| BUG-1473 | (HIGH, OPEN 2026-11-15) — THE S4 SOURCE-QUALITY GATE IS SEVERITY-BLIND: DIRTY_LOSSY BOOKS (U+FFFD, REAL CHARACTER LOSS) ARE STAMPED | 1 | no |
| BUG-1474 | (MED, OPEN 2026-11-15) — DUPLICATE PASSAGES SURVIVE CONTENT DEDUP: T-391 BUNDLE b17 CARRIES THE SAME PASSAGE TWICE, BECAUSE THE BUILDER | 1 | no |
| BUG-1475 | (MED, OPEN 2026-11-15) — THE CORPUS DUPLICATES THE SOURCE LIBRARY: 610 OF 612 SOURCE CONTAINERS IN knowledge pipeline/books ARE | 1 | no |
| BUG-1476 | (HIGH, OPEN 2026-11-15) — THE .md HAS NO RECORDED SOURCE-CONTAINER PROVENANCE, SO THE L1 LAYOUT AUDIT MEASURES THE WRONG FILE, AND THE L1 | 2 | no |
| BUG-1477 | (HIGH, OPEN 2026-11-15) — TEXT-LAYER PROVENANCE IS NEVER RECORDED, SO 19 BOOKS SERVED AS `CLEAN` / `CLEAN_MINOR` ARE UNVERIFIED OCR | 2 | no |
| BUG-1478 | (HIGH, OPEN 2026-11-15) — DIRTY_LOSSY WAS DIAGNOSED AS UNREPAIRABLE; MEASURED, 19 OF 24 ARE LOSSLESSLY RE-EXTRACTABLE BECAUSE THE CONVERTER | 1 | no |
| BUG-1479 | (MED, OPEN 2026-11-15) — THE REMEDIATION POPULATION WAS INFLATED AND THE DOWNLOAD LIST WAS UNVERIFIED: 312 DOWNLOADS WAS 5, 422 NEED ONLY A | 1 | no |
| BUG-1480 | (HIGH, OPEN 2026-11-15) — A TRUNCATED COLUMN LOOKUP MADE A FULLY-ANSWERED OWNER SHEET READ AS EMPTY, AND THE EMPTINESS WAS WRITTEN INTO A | 1 | no |
| BUG-1481 | (HIGH, OPEN 2026-11-15) — THE CORPUS POINTS AT 57,709 FIGURES THAT DO NOT EXIST, AND S1 ERASES THE EVIDENCE THAT THEY WERE EVER THERE | 1 | no |
| BUG-1482 | (MED, OPEN 2026-11-15) — A COUNT WITHOUT ITS DENOMINATOR MISREPORTED A COMPLETE HUMAN SHEET TWICE, AND THE SECOND TIME IT LOOKED LIKE THE | 1 | no |
| BUG-1485 | (LOW, SELF-CAUGHT 2026-11-15) — T-406 FIRST DRAFT SCORED S2's content_type AGAINST AN S4 VOCABULARY | 1 | no |
| BUG-1486 | (HIGH, DISCOVERED 2026-11-15) — THE KNOWN-GOOD STRATUM IS UNEXTRACTED: S4 AND SINGLE-SOURCE HAVE NOT RUN, AND T-391 IS CONFOUNDED | 1 | no |
| BUG-1487 | (HIGH, DISCOVERED 2026-11-15) — THE SEVERITY AXIS IS UNDEFINED FOR SCRAMBLED, SO A BOOK WITH 19,090 DESTROYED CHARACTERS READS AS | 1 | no |
| BUG-1489 | (HIGH — AUDIT INTEGRITY, DISCOVERED 2026-11-15) — A HAND-WRITTEN FIELD LIST REPORTED "0 FBs CARRY U+FFFD" WHEN THE TRUE NUMBER IS 5: THE | 1 | no |
| BUG-1491 | (HIGH, DISCOVERED 2026-11-15) — THE COMPLETE BASELINE'S S4 CHECKPOINT COVERS 6,591 OF S2's 8,207 DISTINCT fb_ids, SO A SCOPED S4 WRITE IS | 1 | no |
| BUG-1492 | (HIGH, DISCOVERED 2026-11-15) — THE WRITER CENSUS AND THE COMMIT RAIL MEASURE DIFFERENT POPULATIONS, SO `pipeline/stage6_commit.py` IS 687 | 1 | no |
| BUG-1493 | (HIGH, DISCOVERED 2026-11-15) — 10 S4 RECORDS SURVIVE THE S2 SOURCE THAT T-409 WITHDREW, ALL STAMPED `CLEAN`; AND THE ROUTE FIELD WAS NEVER | 2 | no |
| BUG-1495 | (MED, DISCOVERED 2026-11-15) — C3 SOVEREIGNTY HAS NO CALL-TIME INSTRUMENT: NOTHING OBSERVES WHAT THE AGENT *DID*, ONLY WHAT IT COMMITTED | 1 | no |
| BUG-1497 | (MED, OPEN 2026-11-15) — THE PRE-S5 AUDIT DEMANDS A SINGLE `pipeline_commit` AND `manifest_hash`, WHICH NO RESUMED OR REPAIRED RUN CAN EVER | 1 | no |
| BUG-1498 | (HIGH, DISCOVERED 2026-11-15) — SHRINKING A MODULE UNDER THE CAP DESTROYS THE ONLY ROUTE THAT CAN REVIEW IT: THE DIFF ROUTE IS GATED ON | 1 | no |
| BUG-1499 | (MED, DISCOVERED 2026-11-15) — `source_principle_ids` IS A ONE-ELEMENT SELF-REFERENCE ON 100% OF S4 ROWS, SO THE PRE-S5 PROVENANCE CHECK IS | 1 | no |
| BUG-1510 | (HIGH, OPEN 2026-11-15) — THE DECLARED REMEDY FOR THE PREFIX WAS NEVER RUN: 1,298.6 s IS THE REASON, AND ITS FIRST USE FOUND 22 RED RAILS | 1 | no |
| BUG-1516 | (HIGH, OPEN 2026-11-15) — THE WHOLE-SET VERDICT COSTS 1,218.6 s AND ANY ONE JUSTFILE LINE INVALIDATES IT, SO THE CHEAPEST RELIABLE ACT IN | 1 | no |
| BUG-1524 | (HIGH, OPEN 2026-11-16) — THE SEAT'S REMEDY CANNOT SAY "THE GATE WAS MEASURED AND IT FAILED", SO IT KEEPS PRESCRIBING THE ONE ACT THAT | 2 | no |
| BUG-1527 | (MED, OPEN 2026-11-16) — THE GATE THAT SPENDS THE MOST MODEL TIME HOLDS NO POWER ASSERTION, AND THE KEEP-AWAKE ROSTER IS STILL A LIST THREE | 1 | no |
| BUG-1528 | (LOW, OPEN 2026-11-16) — TWO RAILS DISAGREE ABOUT WHETHER ONE GATE CELL IS LEGAL, AND NEITHER CAN BE ASKED TO RECONSIDER: the register's | 1 | no |
| BUG-1530 | (LOW, OPEN 2026-11-16) — THE RULER'S IDENTITY IS A VERSION STRING, SO TWO DIFFERENT BUILDS OF "0.8.0rc1" ARE THE SAME INSTRUMENT TO EVERY | 1 | no |
| BUG-1531 | (MED, OPEN 2026-11-16) — THE REVIEWER WAS ASKED WHAT A CHANGE MEANT WITHOUT BEING TOLD WHAT THE FILE IS FOR, AND SAID SO IN THE ONLY WAY IT | 1 | no |
| BUG-1549 | (MED, OPEN 2026-11-16) — 68 TRACKED SCRIPTS CONNECT TO A HARDCODED DATABASE PATH AND NOT ONE OF THEM ASKS WHETHER IT EXISTS, SO AN ABSENT | 1 | no |
| BUG-1564 | (MED, OPEN 2026-11-17) — THE LOCAL BASELINE IS A NON-DETERMINISTIC OPPONENT: TWO OF TWELVE ITEMS FLIP BETWEEN DAYS WITH AN IDENTICAL | 1 | no |
| BUG-1572 | (MED, OPEN-RE-SCOPED 2026-11-17) — THE CAP IS ON THE SPAN AND NEVER ON THE RECORD: A REFUSAL THAT DID NOT NAME ITS REMEDY READ AS A DEAD | 1 | no |
| BUG-1574 | (MED, OPEN 2026-11-17) — AN EMPTY DECLARED-RED SET CANNOT TELL A CLEAN SUITE FROM AN UNRUN ONE, SO `check_tests` HAD BEEN RED FOR DAYS AND | 1 | no |
| BUG-1587 | (HIGH, OPEN 2026-11-17) — THE ROUTE GRAPH'S DEBT MORE THAN DOUBLED AGAINST A SHRINK-ONLY CEILING, AND THE POPULATION CONTAINS ROWS OLDER | 1 | no |
| BUG-1599 | (HIGH, OPEN 2026-11-18) — A SCOPED PROMOTION OF REPAIRED FBs CANNOT WORK BY CONSTRUCTION: the seeded dedup set makes the repaired record a | 2 | no |
| BUG-1600 | (HIGH, OPEN 2026-11-18) — THE S2 DOOR HAS NO WORK-IDENTITY JOIN, SO IT RE-EXTRACTS WHAT THE SERVING KB ALREADY HOLDS AND MINTS PARAPHRASES | 2 | no |
| BUG-1602 | (MED, OPEN 2026-11-18) — THE CROSS-BATCH PROMOTION LAYER IS DECLARED TESTED, HOMED AND CONFIGURED; IT IS NONE OF THE THREE, AND ITS | 3 | no |
| BUG-1603 | (MED, OPEN 2026-11-18) — `content_type` IS FROZEN AGAINST THE VERY FIELD THE TAXONOMY NAMES AS ITS DISCRIMINATOR, AND IT IS THE | 1 | no |
| BUG-1604 | (MED, OPEN 2026-11-18) - THE DEFECT-CLASS CATALOGUE PROVED ITS CATCHERS EXIST AND NEVER ASKED WHETHER ANYTHING RUNS THEM | 1 | no |
| BUG-1607 | (HIGH, OPEN 2026-11-19) — AN ATOMICALLY-REPLACED ARTIFACT UNDER THE SYNCED EVIDENCE TREE DISAPPEARED AFTER ITS OWN READ-BACK PASSED, | 2 | no |
| BUG-1610 | (HIGH, OPEN 2026-11-19) — THE REGISTER HAS NO LAWFUL ROUTE TO CHANGE A GATE WHEN THE RULING CHANGES, SO A CLOSED ROW CAN CARRY A GATE THAT | 3 | yes |
| BUG-1612 | (HIGH, OPEN 2026-11-19) — THE DERIVED FACE ASSERTED THREE THINGS IT DID NOT DO: AN INVISIBLE CRITICAL, A "NEWEST FIRST" LIST FROZEN ON THE | 1 | no |
| BUG-1614 | (MED, OPEN 2026-11-19) — THE S0 STAMP GATE'S POPULATION IS ONE RUN, SO THE 592 LEGACY ROWS LEAVE ITS COUNT THE DAY THE NEXT PASS STARTS, | 3 | yes |
| BUG-1615 | (HIGH, OPEN 2026-11-19) — THE LOSS-ORIGIN VERDICT IS A 12-PAGE SAMPLE: THE DERIVED FILES CARRY 40,533 U+FFFD, 99.7% OF THEM IN PROSE, AND A | 2 | no |
| BUG-1618 | (HIGH, OPEN 2026-11-19) — NOTHING RE-DERIVES A BUG'S HEADLINE NUMBER, SO THE REGISTER'S NUMBERS DECAY FASTER THAN THEY ARE CONSUMED: SIX | 1 | yes |
| BUG-1619 | (HIGH, OPEN 2026-11-19) — ISOR'S DOMAIN LIMB READS A CLAIM-LEVEL LABEL AS AN EVIDENCE-LEVEL PROPERTY: A CLAIM THAT TOUCHES THREE TOPICS IS | 4 | yes |
| BUG-1621 | (HIGH, OPEN 2026-11-19) — THE AUTHOR LIMB SCORES A SINGLE WORK AS MAXIMUM AUTHOR INDEPENDENCE: `n_authors / n_sources` IS 1.0 WHEN THERE IS | 3 | yes |
| BUG-1622 | (HIGH, OPEN 2026-11-19) — A RE-RUN MERGES INTO THE EXISTING EDITION WHILE CLAIMING TO BE A NEW RUN: `fb_id` IS SHA-256(name|definition) AND | 5 | yes |
| BUG-1623 | (HIGH, OPEN 2026-11-19) — SIX CLAIMS WERE VERIFIED AT S5, ARE PRESENT IN THE S6 CHECKPOINT, AND ARE ABSENT FROM THE STORE — FOUR OF THEM | 1 | yes |
| BUG-1624 | (LOW, OPEN 2026-11-19) — TWO CONTROLS IN THE SUITE ARE RED AND NEITHER IS ABOUT THE CODE THEY TEST: THE RETRIEVAL-LEG INVENTORY OMITS TWO | 1 | yes |
| BUG-1625 | (MED, OPEN 2026-11-19 — INSTRUMENT REPAIRED AND VERIFIED; THE STAMP IT UNBLOCKS IS STILL OWED) — THE CALIBRATION INSTRUMENT ASSUMED THE | 1 | yes |
| BUG-1626 | (LOW, OPEN) — THE RESEARCH-REGISTER ID SPACE WAS NEVER UNIQUE AND ITS SCOPING WAS NEVER DECLARED, SO FIFTEEN IDS ARE CLAIMED TWICE AND A | 1 | yes |
| BUG-1632 | (MED, OPEN 2026-11-19) — THE NEW CORPUS WAS CUT WITHOUT INTERSECTING THE STORE, SO HALF OF THE REMAINING S2 QUEUE RE-EXTRACTS BOOKS WE | 1 | yes |
| BUG-1634 | (MED, OPEN, 2026-11-19) — the D-3600 re-take detector does not declare the SCOPE over which it looks for a command, and the same register | 1 | yes |
| BUG-1635 | (MED, OPEN, 2026-11-19) — the corpus provenance stamp is per-ATTEMPT, not per-RUN: every resume re-stamps the run with a different commit, | 1 | yes |
| BUG-1638 | (HIGH, OPEN, 2026-11-20) — the declared singleton lock is not in force on the S2 lane path | 1 | yes |
| BUG-1642 | (MED, OPEN, 2026-11-20) — at boot the guard tracebacks once per 60 s until the corpus tree is presented | 1 | yes |
| BUG-1646 | (MED, OPEN 2026-11-20) — THE REGISTER'S SYNCHRONISATION IS SOUND AND ITS TRIAGE IS NOT: NOTHING RE-EXAMINES AN OPEN BUG AGAINST THE TREE, | 2 | yes |
| BUG-1647 | (HIGH, OPEN 2026-11-20) — AN EMPTY `--cluster` MEANS "NO FILTER" AND RAN THE WHOLE CORPUS, SO A ONE-CHARACTER FAILURE IN A SHELL VARIABLE | 2 | yes |
| BUG-1651 | (MED, OPEN 2026-11-20) — `test_leg_caller_inventory_is_declared_both_directions` FAILS ON TWO UNDECLARED DIRECT LEG CALLERS | 2 | yes |
| BUG-1653 | (HIGH, OPEN 2026-11-20) — THREE CLASSIFICATION AXES HAVE COLLAPSED TO ONE VALUE EACH, AND ONE OF THEM IS SERVING "emerging" AS A LABEL | 2 | yes |
| BUG-1659 | (HIGH, OPEN 2026-11-20) — ON THE ONE PATH THAT ACTUALLY DISCRIMINATES content_type, AN OMITTED LABEL SILENTLY BECOMES `principle` AND BOTH | 1 | yes |
| BUG-1664 | (MED, OPEN 2026-11-20) — `pipeline/probe_run.py`'s MODEL-UNLOAD HELPER IS DEAD AGAINST THE CURRENT ENGINE: IT POSTS TO A ROUTE THAT RETURNS | 1 | yes |
| BUG-1665 | (HIGH, OPEN 2026-11-21) — THE PROMPT FORBIDS "emerging" AS A DISCIPLINE AND THE LIVE CORPUS STILL CARRIES IT ON 40 ROWS, BECAUSE NOTHING | 1 | yes |
| BUG-1666 | (HIGH, OPEN 2026-11-21) — THE PROMPT ASKS FOR `jargon` AS AN OBJECT, THE STORE DECLARES IT AS A STRING, AND 1,365 LIVE ROWS CONTAIN NOT ONE | 1 | yes |
| BUG-1667 | (MED, OPEN 2026-11-21) — S2 TRUNCATES FOUNDATION-BLOCK NAMES AT 40 CHARACTERS, MID-WORD, AND S4 THEN DISAMBIGUATES THE COLLISIONS IT CREATES | 1 | yes |
| BUG-1668 | (MED, OPEN 2026-11-21) — 118 LIVE ROWS RESTATE THE FAILURE_MODE OPENER INSIDE ITS OWN "WHY" PART, SO THE COMPOSED SENTENCE SAYS "THE | 1 | yes |
| BUG-1670 | (HIGH, OPEN 2026-11-21) — THE "ONLY THE BEST FORMAT" AGREEMENT IS A SPEC CLAUSE WITH NO CODE BEHIND IT | 1 | yes |
| BUG-1671 | (HIGH, OPEN 2026-11-21) — THE KEEPER LEDGER HAS NEVER BEEN READ, NEVER BEEN RULED, AND UNDER-COUNTS THE CORPUS | 2 | yes |
| BUG-1676 | (MED, OPEN 2026-11-21) — THE WRITER CONTRACT HAS NO EPISTEMIC-STANCE REGISTER: HEDGES ON 1,120 ROWS AND SECOND PERSON ON 20, NEITHER | 1 | yes |
| BUG-1678 | (HIGH, PARTIAL 2026-11-23) — keeper election ranks completeness by BYTE SIZE and has no edition comparison in code (2026-11-21) | 1 | yes |
| BUG-1679 | (CRITICAL) — identity and edition were INFERRED everywhere; the corpus DECLARES them on the copyright page (2026-11-21) | 1 | yes |
| BUG-1682 | (MED) —  the declared-ISBN harvest takes the FIRST `ISBN`-labelled number in the front matter, and 313 of 695 books label MORE THAN ONE | 1 | yes |
| BUG-1683 | (HIGH) — the S4 artifacts were never a PARTITION BY ROLE: 27 rows whose router verdict was `quarantine` and 1 stamped `growth_edge` sat in | 1 | yes |
| BUG-1684 | (HIGH) — the S4 HOLD shelf is written as a per-run SNAPSHOT: a resume that quarantines anything rewrites `quarantined.jsonl` from only the | 1 | yes |
| BUG-1685 | (HIGH) — the record-count resume guard compares the checkpoint to a scalar written at the last PERIODIC write, so a run that finishes | 1 | yes |
| BUG-1687 | (HIGH) — EIGHT CORPUS-DERIVED LABELLING EXPORTS LEFT THE MACHINE UNDER NO DECLARED BRIEF KIND AND NO RECEIPT, and no rail could have seen | 1 | yes |
| BUG-1689 | (HIGH) — A RERUN RE-INSERTS ITS OWN PRINCIPLES AS NEW ROWS (S0→S1.5 reproduce to the byte, S2 reproduces 1 OF 521 bodies): the | 1 | yes |
| BUG-1694 | (MED) — S0.5 buffers every extraction in memory and writes the metadata cache ONCE at the end, so a crash loses the whole run's partial | 1 | yes |
| BUG-1695 | (MED) — the keeper election's completeness proxy reads prose_words, which is GARBAGE if a caller measures a PDF/DJVU by its raw bytes | 1 | yes |
| BUG-1697 | (MED) — the D2459 sentinel gate guards the AUTHOR channel only, so a placeholder can arrive as the TITLE (2026-11-23) | 1 | yes |
| BUG-1698 | (MED) — 22 identity-cache rows describe filenames that no longer exist, and one of them carries the identity its LIVE file lost (2026-11-23) | 1 | yes |
| BUG-1700 | (HIGH) — S0 never asks whether a conversion PRODUCED A BOOK: 46 files carry under 200 prose words and one carries ZERO, yet every later | 3 | yes |
| BUG-1701 | (HIGH) — the WORK boundary cannot be verified by content OR by title: measured class overlap makes every merge unfounded (2026-11-23) | 1 | yes |
| BUG-1703 | (MED) — the measurement receipts declare exclusive EXECUTION but not exclusive RESIDENCY, and residency is the axis on which an 8k prefill | 4 | yes |
| BUG-1704 | (HIGH) — the seat report asserts "the engine evicts between roles" on a box where eviction is DISABLED, and the assigned portfolio's | 2 | yes |
| BUG-1705 | (HIGH) — the 0.8.3 Metal patch layer has NO opt-out and measures 6-13% SLOWER than the build it replaced, on the exact chip its own comment | 3 | yes |
| BUG-1707 | (MED) — the ISBN extractor emits malformed values (14, 11 and 17 digits), and a malformed "fact" manufactures a declared difference that | 1 | yes |
| BUG-1709 | (LOW) — the seat face's REMEDY names an act that cannot fix the named cause: an UNCALIBRATED seat that is empty because its GATE FAILED | 1 | yes |
| BUG-1710 | (HIGH, OPEN 2026-11-23) — ONE DRAW IS NOT A VERDICT, MEASURED ON OUR OWN GATE: 7 of 80 item verdicts changed on BYTE-IDENTICAL prompts | 3 | yes |
| BUG-1711 | (MED, OPEN 2026-11-23) — THE REVIEWER'S ANSWER KEY HAS NO DECLARED MEMBERSHIP: `glob("*.json")` IS THE POPULATION, so any file dropped in | 1 | yes |
| BUG-1712 | (HIGH, OPEN 2026-11-23) — THE DEEP REVIEWER ABSTAINS ON LARGE FILES BECAUSE THE QUESTION WAS UNDER-SPECIFIED, NOT BECAUSE THE FILE WAS TOO | 2 | yes |
| BUG-1717 | (HIGH, OPEN 2026-11-23) — `pipeline/build_works.py` IMPORTS THREE HELPERS FROM `scripts/`, A DECLARED LAYERING INVERSION THAT REDS THE | 1 | yes |
| BUG-1721 | (MED, OPEN 2026-11-23) — A RAIL PRINTS "store census CLEAN" AND EXITS 1: THE VERDICT AND THE EXIT CODE ARE COMPUTED FROM TWO DIFFERENT | 1 | yes |
| BUG-1727 | (HIGH, OPEN 2026-11-24) — THE REVIEWER SEAT'S PASS/FAIL CELL CANNOT CERTIFY A COMPLIANT REVIEWER: at 40 REJECT-gold items a true-0.10 | 3 | yes |
| BUG-1728 | (MED, OPEN 2026-11-24) — THE REVIEW SEAT'S REMEDY PRESCRIBES READINGS WHILE THE BLOCKER IS A FAILING GATE: FOUR CLEAN READINGS LATER IT | 2 | yes |
| BUG-1730 | (HIGH, OPEN 2026-11-24) — S2'S 22.6 h LINE IS THE SAME DISEASE AS BUG-1729'S 22.5 h ONE, AND THE DELTA WAS NEVER MEASURED: THE POPULATION | 3 | yes |
| BUG-1733 | OPEN (LOW) 2026-11-24 — a measuring instrument emits a file shaped like an S1.5 checkpoint with a subset schema and a different | 1 | yes |
| BUG-1734 | OPEN (LOW) 2026-11-24 — the width-raise condition names "a passing determinism control", and until today nothing in the tree could RUN one; | 1 | no |
| BUG-1735 | OPEN (HIGH) 2026-11-24 — the approved retirement's successor pointer is 1:1, and the re-cut is 1:2 or 1:3 for EVERY one of the 284 | 3 | no |
| BUG-1741 | OPEN (LOW) 2026-11-25 — two registers state a population and a value that the artefact now contradicts | 1 | no |
| BUG-1742 | OPEN (LOW) 2026-11-25 — THE PLAN'S FT-1 GO ACTION SKIPS A STAGE: `corpus-pass-20261124` HAS NO S1 SEGMENTS, SO THE FIRST COMMAND OF THE | 1 | yes |
| BUG-1743 | OPEN (LOW) 2026-11-25 — THE "FIGURE/TABLE CAPTION" PREFILTER DROPS 549,779 CHARS OF CAPTION-LED SEGMENTS, AND D-3492 SAYS A CAPTION IS THE | 1 | yes |
| BUG-1744 | OPEN (LOW) 2026-11-26 — `route` IS GATED AS A REQUIRED MODEL FIELD WHILE THE DRIVER ALREADY DEFAULTS IT, SO THREE COMPLETE PRINCIPLES WERE | 1 | no |
| BUG-1746 | OPEN (MED) 2026-11-26 — THE ORDERING REGISTER CANNOT BE PARSED AND NOTHING READS IT, SO "ORDER 1..9" IS A HUMAN CONVENTION WEARING A DATA | 1 | yes |
| BUG-1748 | OPEN (LOW) 2026-11-26 — A SUPERSEDED RUN'S CHECKPOINT IS UNPARSEABLE, AND ANY TOOL THAT SWEEPS RUN DIRECTORIES DIES ON IT | 1 | no |
| BUG-1749 | OPEN (LOW) 2026-11-26 — A MODULE ADVERTISES A PRE-EXTRACTION DEDUP RAIL THAT NO CODE RUNS | 1 | no |
| BUG-1750 | OPEN (HIGH) 2026-11-26 — THE COMMIT GATE'S INCUMBENT LOOKUP IS UNSCOPED, SO A **QUARANTINED** ROW CAN VETO A FRESH EXTRACTION AND A | 2 | no |
| BUG-1751 | OPEN (MED) 2026-11-26 — A SUPERSESSION NEEDS AN OWNER WORD AND HAS NO DOOR: `concept_supersede_review` IS A COUNTER AND A RECEIPT FILE THAT | 2 | no |
| BUG-1752 | OPEN (MED) 2026-11-26 — S4's DEDUP **DROPS** THE LOSER AND ITS WITNESSES INSTEAD OF UNIONING THEM (cos >= 0.92), SO A NEW BOOK'S | 2 | no |
| BUG-1753 | OPEN (MED) 2026-11-27 — THE MCP SURFACE PREDATES MCP 2.0, SO ITS PROTOCOL MECHANICS ARE UNVERSIONED AND THE CLOUD SURFACE IS UNEVALUATED — | 1 | no |
| BUG-1754 | OPEN (LOW) 2026-11-27 — FIVE HIGH-LEVERAGE IMPROVEMENTS FROM THE @AIDOTENGINEER SURVEY ARE CODIFIED IN MARKET RESEARCH BUT REGISTERED AS NO | 1 | no |
| BUG-1755 | OPEN (MED) 2026-11-27 — THE DEPTH PLAN, THE FORENSIC AUDIT AND THE SESSION-PLAN ADDENDUM ALL CITE D-3636 AS "CONFIG-FIRST DEPTH RUBRIC", | 1 | no |

**HELD 2** id(s) the owner has DECIDED not to work now. They are
not repaired and not hidden: they leave `open` so the burndown means what it says, and they
are listed here so a park is a decision on the record rather than a silence (BUG-1283).

| id | title (LAST header - the condition it is parked on) |
|---|---|
| BUG-1275 | (HIGH, HELD 2026-11-05 - PARKED BY DECISION, NOT REPAIRED: NO PARSER REACHES A CLIENT-RENDERED SERP) - RUNG B IS HOLLOW AND THAT IS NOW A |
| BUG-1277 | (HIGH, HELD 2026-11-05 - THE GUARD LANDED; WHAT REMAINS IS NOT A GUARD PROBLEM) - A DISCOVERY DOOR RETURNED A PAGE THAT WAS NOT AN ANSWER, |
