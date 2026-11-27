# RESEARCH DECISIONS + STRATEGY — 2026-11-27

> Verify-not-recall. This file consolidates three parallel research delegates (R5 verifier LLM,
> T3code-vs-goose, governance anti-fragmentation) into DECISIONS, then answers the owner's strategy
> questions: why we are slow, how to fast-track, hidden conflicts/future-tax, and the consequential
> next-step order. Every register fact re-read live this turn.

---

## 1. R5 VERIFIER SEAT — DECISION (was: vacant/UNCALIBRATED)

**The baseline the owner doubted is confirmed WORSE than suspected.** gpt-oss-20b has essentially
**no verification evidence at all**: its official model card reports **no RewardBench/JudgeBench/
fact-checking scores**, and shows **SimpleQA accuracy 6.7% / hallucination rate 91.4%**. It is not on
the official RewardBench leaderboard. So gpt-oss-20b was never a reliable verifier — the BUG-1573
"context too small" was only the surface symptom; the deeper problem is it was never a *verifier*.

**Decision — review seat = `Skywork/Skywork-Critic-Llama-3.1-70B`**, paired with
**`Bespoke-MiniCheck-7B`** (or MiniCheck-Flan-T5-L 770M) as the factual-entailment pre-pass.

| Role | Model | Family | Evidence | Local (64GB) |
|---|---|---|---|---|
| Review (R5 seat) | **Skywork-Critic-Llama-3.1-70B** | Llama-3.1 (≠ Qwen ✓) | **RewardBench v1 93.3%** (beats GPT-4o 86.7, Claude-3.5 84.2); generative verdict+critique | ~40GB @4-bit ✓ |
| Fact-check pre-pass | **Bespoke-MiniCheck-7B** / MiniCheck-Flan-T5-L | (checker) | **#1 LLM-AggreFact ~77.4**; MiniCheck-Flan-T5-L ≈ GPT-4 at 400× lower cost | trivially ✓ |
| Fallback (scalar) | Skywork-Reward-V2-Llama-3.1-8B | Llama-3.1 (≠ Qwen ✓) | RB1 96.4 / RB2 84.1 / JudgeBench 80.0 | 8B ✓ (custom reward-head) |

**Rejected:** CompassJudger (Qwen-based → same family as generator, violates R5); DeepSeek-R1-Distill-Qwen
(same); Llama-3.3-70B (LLM-AggreFact 67.4, mediocre judge); JudgeLM (superseded 2023); gpt-oss-20b (no evidence).

**Licensing flag (RE-EXAMINE before wiring):** Skywork models use the **Skywork Community License**
(not Apache/MIT) — must be checked against C2/C4 (sovereignty, no vendor lock-in) before adoption.
Pre-built GGUF/MLX not confirmed for the Critic; plan to convert HF safetensors.

**The reliability fix stays as previously established (C-2.3):** a different family is necessary-not-
sufficient — the seat must also carry (a) **planted-error capability receipts** (not a scorecard), and
(b) **generator↔verifier disagreement-rate** as the drift signal. Chunked hierarchical review (~28K hunks)
remains the BUG-1573 fix; it does not require buying a bigger context window.

---

## 2. T3CODE vs GOOSE — DECISION (stay on goose)

**T3code = `pingdotgg/t3code` (81.8k★, MIT)** — a GUI *control plane for cloud coding agents*
(Claude Code, Codex, Cursor, Grok Build…). Its own FAQ: **"Does T3 Code support local models? — No.
T3 Code focuses on frontier coding agents."**

**Verdict: T3code is a category mismatch.** Its entire value proposition (bring-your-own *cloud*
subscription) is the inverse of Maxwell OS's C1 ($0 marginal cost) and C3 (sovereign). Goose is
local-first (Ollama/LM Studio/vLLM→llama.cpp/MLX), MCP-native, Apache-2.0, with sessions/recipes/
parallel subagents — exactly what this project needs. **Stay on goose.**

**Fold (owner word 2026-11-27): this is a PLATFORM/SOVEREIGNTY confirmation, NOT a bug.** It extends
and confirms the governing harness decision **D-3041** (ACTIVE 2026-10-16 — "the harness choice is
declared, measured and never left to a model: goose headless is the DEFAULT"). No new bug is filed for
T3code; no bug-citing mint is used. The comparison is recorded here, in the research decision face, and
the platform verdict is unchanged: goose remains the local-first MCP-native sovereign default.

---

## 3. GOVERNANCE ANTI-FRAGMENTATION — DECISION (CQRS + digest + index)

The delegate measured the live repo: **`governance/` = 1,069 flat entries** (not 1,072); **buglog.md
5.9 MB**, **DECISION-LOG.md 1.8 MB**, MASTER-TASK-REGISTER.md 296 KB; **CONTEXT_INDEX.md 208 KB already
exists** (the recall map is there, just unenforced). Noise grew: 102 HANDOFF / 46 SESSION / 46 FORENSIC /
60 ANCHOR / 20 ADMISSION_PLAN, plus 8 `.numbers`, `.DS_Store`, a `.npz`, `*.bak_*`.

**Root cause: the register files are treated as sources of truth and edited in place, so every append
grows them forever, and every artifact lands in one flat folder.** The fix is event-sourcing-lite (no
Kafka needed — append-only files + SQLite is enough at this scale):

1. **Journal** (append-only, immutable, MADR format) — one file per decision/bug/task; a change is a NEW
   record that `supersedes:` the old (AWS ADR rule).
2. **Projections** (regenerable) — DECISION-LOG.md / buglog.md / MASTER-TASK-REGISTER.md / CONTEXT_INDEX.md
   become *generated outputs* of the Journal. Safe to delete/truncate/rebuild.
3. **`index.db`** — SQLite **FTS5** (keyword recall) + **sqlite-vec** (semantic recall over titles+status
   only, never raw bodies).
4. **Three-tier memory** (MemGPT/Letta): **core** (<10 KB: AGENT_RULES + seed + recall-map pointers) /
   **recall** (index.db query results) / **archival** (journal + archive/).
5. **Consolidation passes** (a `just` step, not an always-on agent): distills converged facts upward,
   N bugs → one root-cause note; snapshot + compaction.

**Skip (over-engineering at this scale):** full ontology/KG (Neo4j/RDF — revisit past ~50k records),
full CQRS+event-store+sagas, full Zettelkasten link-web, embedding the 5.9 MB log.

**The operative rule:** write → `journal/`; read → query `index.db` or read `projections/`; stale →
`archive/`; **never edit a projection in place.** This turns 5.9 MB into ~10 KB core + queryable index
+ cold archive. (Full layout in `specs/governance_restructure.spec.md`.)

---

## 4. WHY WE ARE PROGRESSING SLOWLY (honest, grounded)

The slowness is **not primarily the agent being slow** — it is four measurable structural causes:

1. **~100h of genuine queued work.** 2,064 of 17,905 clusters extracted = **11.5%** (T-381: 15.4 s/cluster).
   1,096 conversions (T-375) + 555 never-chunked works (T-380) pending. This is throughput, not drift.
2. **The verifier seat is vacant.** R5 = `model: null / UNCALIBRATED`. The anti-drift gate that would let
   the pipeline run unattended is **not armed**, so every batch needs human review. (§1 fixes this.)
3. **Governance bloat taxes every turn.** 5.9 MB buglog + 1.8 MB decision-log + 1,069 flat entries means
   every turn re-derives state instead of reading a clean register. (§3 fixes this.)
4. **One orphaned pass = ~85h lost.** `corpus-pass-20261112` re-chunked the corpus and orphaned a whole
   S0–S6 pass (T-413). The serving face (rechunk-v4, 929 works) is only part of what was declared (1,486).
   Re-work is the tax on that design error.

Plus the root defect that makes existing work untrustworthy: **T-390** — 1,359 of 7,649 committed rows are
ALL-corrupt, 758 carry `classification_status CLEAN` + `s5_reason entail`, so corruption is served as
trusted knowledge today and re-extraction looms.

## 5. FAST-TRACK (reliable, effective, in consequential order)

1. **Arm the verifier** (Skywork-Critic-70B + MiniCheck; §1) → pipeline can self-verify unattended.
2. **Fix T-390** (wire S5/S6 to consume source_quality) → stop serving corruption, kill the re-work.
3. **Additive corpus pass** (T-375/T-380/T-413) → land 1,096+555 as a **separate run id merged at S6**,
   never re-chunk. S0 conversion is $0 and embarrassingly parallel — run it across cores.
4. **Governance restructure** (§3) → agent reads ~10 KB instead of 5.9 MB every turn.
5. **Deterministic preflights on file-watch** (C6) → auto-trigger compliance on any change.

---

## 6. HIDDEN CONFLICTS / FUTURE-TAX (examined, as requested)

1. **Skywork Community License vs C2/C4.** The recommended verifier is not Apache/MIT. If the license
   conflicts with "no vendor lock-in," the fallback is Skywork-Reward-V2-8B (same license) or Prometheus-2
   (Mistral, more permissive but weaker RewardBench). **RE-EXAMINE before adoption — do not wire silently.**
2. **Verifier family ≠ generator is necessary-not-sufficient.** If both Critic and MiniCheck turn out
   Qwen-backed (flagged: Bespoke-MiniCheck base family unpublished), R5 silently collapses to same-family.
   **Verify base families before seating.**
3. **Additive pass must merge behind the dedup gate, not re-key.** T-413's whole point is "never re-chunk."
   If the additive pass is allowed to re-key baseline segments, it recreates the corpus-pass orphan.
   **The run-level fingerprint (§CODE FINGERPRINT gap) is the guard against this — add it.**
4. **journals:notes admission gap** (346 pdf/docx declared works, not auto-wired; NOOBPROOF file §2). If
   unadmitted, "full corpus" silently excludes the journal-article half the owner cares about. **Fold
   `plan_admission.py --plan` into T-375 before closing the corpus.**
5. **Governance restructure is a WRITE-heavy migration.** It must not orphan the live register. The CQRS
   move is: freeze current .md as `archive/`, build journal from YAML (already canonical), regenerate
   projections, gate on no-drift. **Do it behind the existing `gov_sync.py` single-writer, not by hand.**
6. **Decision-state collapse (11→4) touches 1,736 records.** It must be a mechanical re-derivation in
   `gov_sync.py` with a no-drift gate, not a hand-edit, or it introduces its own inconsistency.

---

## 7. CONSEQUENTIAL NEXT-STEP ORDER (highest leverage first)

**Leverage = (cost × time × accuracy × effectiveness) of the downstream everything-else depends on.**

1. **T-390** — wire S5/S6 to consume `source_quality` (the ROOT defect; cheapest, stops corrupt serving).
2. **T-396** — provenance stamp (prerequisite that makes T-390/T-393/T-412 *correct*, not guessy).
3. **T-393 + T-412** — S0 refuse garbage + structural scrambled detector (stop corruption at the door).
4. **Arm R5** — seat Skywork-Critic-70B + MiniCheck, calibrate with planted-error receipts (§1).
5. **T-375 + T-380 + T-413** — additive corpus pass (land 1,096 + 555, merge at S6).
6. **T-399** — S0.5 metadata ladder over un-metadata'd census rows.
7. **T-418 + T-424** — account for 1,616 absent fb_ids + diagnose 4 IDs absent everywhere.
8. **T-398** — re-extract 19 DIRTY_LOSSY (source clean, zero download).
9. **Governance restructure (§3)** — journal + projections + index.db (the "stop being slow" enabler).
10. **T-207 + T-468 + C1** — governance consolidation + determinism harness.

**The first step (T-390) is the highest-leverage and the cheapest.** It is a *consumer wiring* (S5/S6 read
the stamp D-3469 already writes), not a new build. The forensic audit of exactly what to change is the
next action before any commit (owner's standing rule: forensic audit before serious implementation).
