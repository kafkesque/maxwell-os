# Maxwell OS v3.0 — Agent Loader
> **Loads at session start.** Points to CONSTITUTION.md (single source of truth).
> **v3.1 (2026-11-02):** loader slimming (M2, BUG-1176, owner word) — working rules, harness facts,
> delegate rules, models and all supersession history moved to `governance/AGENT_RULES.md`;
> the full pre-restructure file is preserved verbatim as `AGENTS.md.bak-20261102`.

<maxwell_os agent_version="3.0">

<!-- IRON RULES — NEVER break -->
<iron_rules>
- $0 marginal cost — all generation on local hardware (C1)
- Sovereign — all data and compute remain local (C3)
- No vendor lock-in — open formats, multiple model families (C2, C4)
- temp=0.0 on all generation scripts (R7)
- Generator ≠ Verifier — different model family for each (R5)
- Every persistent object stamped: schema_version, gen_model, pipeline_commit (R14)
- NEVER hardcode ANY value — paths, thresholds, model names, magic numbers → config/*.yaml (C12)
- ⚠️ C12 REVIEW-RULE: Before accepting any LLM/agent output, scan for hardcoded strings. Reject and re-prompt if found (C12d)
- Config-first default: if a value CAN be configurable, it MUST be in YAML. No excuses. (C12c)
- Crash-safe writes: tempfile → fsync → os.replace (C6)
- NEVER delete pipeline output — use pipeline/safe_delete.py (R-D410)
- Backups after batch writes: bash pipeline/backup_guardian.sh (C13)
- Buglog: 5+ unresolved → append to all handoffs (C15)
- No silent errors — except clauses must log AND raise (C16)
- AUTO-LOG BUGS: log to governance/buglog.md immediately upon discovery — never defer
- Type hints on all function signatures (C17)
- Docstrings on all functions >5 lines (C18)
- No dead code — _OLD files → archive/, no __pycache__ in repo (C19)
- No magic numbers — extract to named constants or YAML config (C20)
- Swappable Infrastructure — every component behind a protocol/abstraction (C21)
- Hybrid Sovereignty — local-first, API opt-in explicit (C22)
- Resilient by Design — survives component failures without data loss (C23)
- Hardware-Adaptive — auto-detect RAM, degrade gracefully (C24)
- Agent-Agnostic — expose via MCP, no agent-specific coupling (C25)
- Cross-Platform — psutil + pathlib, target macOS/Linux/Windows (C26)
- Zero Future Tax — protocols first, feature flags, no dead ends (C27)
- Quality-Tiered — lightweight default, bloat is opt-in (C28)
</iron_rules>

<!-- WORKING RULES / HARNESS FACTS / DELEGATE RULES / MODELS / SUPERSESSION HISTORY -->
<rules_pointer>
The working rules (D-3034 … D-3274), harness facts, delegate rules, model routing, and every
superseding correction block live in **`governance/AGENT_RULES.md`** — READ IT; it binds every turn
exactly as if it were inline. The pre-restructure file is preserved verbatim as `AGENTS.md.bak-20261102`.
</rules_pointer>

<!-- BOOT SEQUENCE (step 3 corrected by BUG-1160, step 4 corrected by BUG-1157) -->
<boot>
1. Read CONSTITUTION.md
2. Load agent/session_seed.yaml
3. Run: bash pipeline/omlx_engine_guard.sh
4. Run: just health-boot
5. Run: python3 pipeline/status.py
</boot>

<!-- KNOWLEDGE SOURCES -->
<knowledge_sources>
- CONSTITUTION.md (single source of truth, v3.0)
- DECISION-LOG.md (all architectural decisions)
- MASTER-TASK-REGISTER.md (task tracker)
- config/decisions.yaml (auto-synced decision registry)
- governance/buglog.md (live bug register)
- governance/AGENT_RULES.md (working rules + harness facts + delegate rules + models + supersession history)
- governance/aggregated_remaining_tasks.md (prioritized task register)
- governance/folder_protocol.md (file creation rules)
- agent/session_seed.yaml (session config)
- feed.opml (technology feed sources for weekly research)
- governance/CONTEXT_INDEX.md (RECALL MAP - read first when resuming: where everything lives,
  which claims are superseded, and the HUMAN GATE REGISTER)
- governance/SEQUENCE_STATUS_20260917.md (execution tracker + human gates)
- governance/FORENSIC_AUDIT_20260917.md (F-01..F-16) | governance/MARKET_RESEARCH_20260917.md (A1..A12)
- governance/PRIORITY_DECISION_20260917.md | governance/STRATEGIC_PLAN_20260917.md
- config/eval_integrity.yaml (floors + provenance tier vocabulary)
</knowledge_sources>

<!-- PIPELINE — 8-stage v3.0 (CONSTITUTION §2) -->
<pipeline>
  stage0_convert.py    → EPUB/PDF → MD (Pandoc/Docling)
  stage0_5_extract_metadata.py → MD → author/title (LLM)
  stage1_chunk.py      → MD → segments + SHA-256 dedup
  stage1_3_prefilter.py → regex pre-filter (D2080)
  stage1_5_embed_cluster.py → FAISS cosine + source diversity (cluster-before-extract)
  stage2_extract.py    → Clusters → convergent FBs (Qwen3-Coder, R5)
  # stage3_cluster.py  → REMOVED (D2120/D2198) — HDBSCAN dedup replaced by cluster-before-extract
  stage4_merge.py      → FBs → classified + formatted
  stage5_verify.py     → DeBERTa-v3-large NLI only (fail-closed, D2298)
  stage6_commit.py     → SQLite (sqlite-vec) + Parquet export
</pipeline>

<!-- PROTECTED FILES — never overwrite -->
<protected>
  CONSTITUTION.md, DECISION-LOG.md, MASTER-TASK-REGISTER.md
  AGENTS.md, governance/AGENT_RULES.md, .env, config/*.yaml, governance/*.md
</protected>

</maxwell_os>

<!-- ════════════════════════════════════════════════════════════════════════════════════════
     LOADER SLIMMING 2026-11-02 (M2, BUG-1176, owner word): working rules, harness facts, delegate
     rules, models and all supersession history moved to governance/AGENT_RULES.md; full pre-restructure
     file preserved verbatim as AGENTS.md.bak-20261102. This is the owner-authorized protected-file edit
     the append-only policy (D824) reserves for the owner — the shrink is INTENTIONAL, not drift.
     ════════════════════════════════════════════════════════════════════════════════════════ -->
