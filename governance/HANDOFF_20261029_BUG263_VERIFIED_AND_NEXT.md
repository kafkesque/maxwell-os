# HANDOFF — 2026-10-29 — BUG-263 verified-fixed & closed; D-3260 re-examination; grounded LLM inventory

**Commit:** dea50e5 (this session's governance close), on top of 45f1781 (D-3260/D-3261 mint) and da6324e (JSON retry fix).

---

## 1. What was decided/done this session (all committed, all checks green)

1. **BUG-263 root cause is verified FIXED and the bug is now CLOSED** in the register (265 open / 686 closed, divergent_n 0).
   - The root cause was already fixed in `da6324e`: `call_omlx_json` silently returned `[]` on JSON-parse failure
     (reasoning-model empty/truncated output — BUG-240/D2392/D2408 class). Only stage2 had a local retry. The fix
     generalized ONE higher-budget retry (`services.omlx.json_retry_max_tokens: 4096`) inside `call_omlx_json`.
   - **Fresh live evidence (this session):** `scripts/pipe_stage_probe.py --stages s2_relabel --limit 12`
     (`.venv_pplx/bin/python`, gpt-oss resident, no other oMLX consumer) returned **12/12 valid labels**
     (empirical_pattern / descriptive_model / normative_heuristic / causal_mechanism), med ~8.5s, agrees_with_stored 0.75.
   - The old `valid=0.00` was STALE: 12 Sep-17 rows with `RuntimeError: content missing (cold reload)` whose fb_ids
     have since moved out of the probe's first-12 query window — they never re-measure and pollute the aggregate.

2. **D-3260 re-examination of the five owner-word recommendations — all five are still the best solution.**
   No better option has emerged. But two GROUNDING FACTS in handoff §13.7 were STALE and are now corrected:
   - ❌ STALE: "gpt-oss-20b-MXFP4-Q8 is NOT resident; 11435 returns 401."
   - ✅ CORRECT: gpt-oss-20b-MXFP4-Q8 **IS resident** (loaded:true, 12.23GB). Port **11435 returns HTTP 200** with
     `Authorization: Bearer sk-maxwell-local`; it returns 401 ONLY without the auth header. 11434 = Ollama
     embeddings only (qwen3-embedding, bge-m3). This is exactly the D-3260 "stale grounding fact is itself a finding" case.

---

## 2. The five recommendations — re-examined under D-3260 (still best; implementation not yet started)

| # | rec | verdict after re-examination | implement? |
|---|---|---|---|
| 1 | D-3263 — split `health` into smoke/full/deep lanes | still best; no stale grounding | yes, code work (below) |
| 2 | BUG-832 — keep DeepSeek as brain, shrink-only per-role retirement gates | still best (see handoff §13.5) | yes, register/decision mint |
| 3 | BUG-487 — ratify stage4_merge.py + stage5_verify.py owner-gated exemptions | still best; already journaled | yes, flip to ratified |
| 4 | BUG-306 — accept pivot as terminal CLOSE | still best (external rater conflicts C1/C3) | yes, close in register |
| 5 | BUG-432 — pin rev-2 sha+mtime | still best; cheap | yes, record the pin |

All five are owner-approved; per D-3260 they were re-examined against current live state before implementation,
and none changed. Implementation is the next session's work (see §6).

---

## 3. Grounded local-LLM inventory (live `/v1/models/status`, not assumed)

**17 entries = 11 unique models + 6 duplicate HF-cache "community-path" shadows.** Resident (loaded) = 3:
Phi-4-mini-instruct-8bit (4.27GB, pinned), gemma-4-E4B-it-MLX-4bit (7.25GB), gpt-oss-20b-MXFP4-Q8 (12.23GB).
`current_model_memory` 24.1GB of a 66.2GB final ceiling.

**Unique models and their grounded role (DELEGATE-002 measured receipts + AGENTS.md routing):**

| model | size | role (grounded) | verdict |
|---|---|---|---|
| Qwen3-Coder-30B-A3B-Instruct-MLX-4bit | 18.03GB | single-shot codegen (34.5 tok/s, 79.9s/3-loop-calls) | KEEP |
| Qwen3.8-27B-MTP4 (vlm) | 17.11GB | MTP speculative; M1 has no M5 TensorOps | UNVERIFIED — benchmark or DELETE |
| Qwen3.8-27B-MLX-4bit (vlm) | 16.86GB | 27B MoE, no measured role | UNVERIFIED — benchmark or DELETE |
| Ornith-1.5-35B-A3B-REAP-19B (vlm) | 12.97GB | large MoE, no measured role | UNVERIFIED — benchmark or DELETE |
| gpt-oss-20b-MXFP4-Q8 | 12.23GB | classifier / verifier (S4, R5 deep-tier APPROVE) | KEEP (resident) |
| Ornith-1.5-9B-MLX-8bit | 9.99GB | loop driver (11.5s/3 calls) | KEEP |
| gemma-4-E4B-it-MLX-4bit | 7.25GB | review/classify with source (0.48s) | KEEP (resident) |
| gemma-4-12B-it-MLX-4bit (vlm) | 7.08GB | 12B, no measured role | UNVERIFIED — benchmark or DELETE |
| clef-flash-4bit (decision) | 6.50GB | decision-type, no measured role | UNVERIFIED — benchmark or DELETE |
| Phi-4-mini-instruct-8bit | 4.27GB | probe/summarize WITH source (NEVER tool loops) | KEEP (resident, pinned) |
| MiniCPM5-2B-MLX | 1.49GB | fastest loop driver (2.1s/3 calls) | KEEP |

**Duplicate shadows (same weights, second path — ~60GB of redundant disk, candidate for dedup, VERIFY disk first):**
`lmstudio-community--Qwen3-Coder-30B-...` (18GB), `mlx-community--Ornith-1.5-35B-...` (13GB),
`mlx-community--gpt-oss-20b-...` (12.7GB), `ornith-ai--Ornith-1.5-9B-...` (10GB),
`lmstudio-community--gemma-4-E4B-...` (7.2GB), `lmstudio-community--gemma-4-12B-...` (7.1GB),
`openbmb--MiniCPM5-2B-...` (1.5GB). These are HF-cache community paths OMLX registers as separate ids.

**Which to download (grounded):** NONE required now — the resident trio + MiniCPM5-2B + Ornith-1.5-9B already cover
every measured role (generation/classification/probe/review/fast-loop/loop). Community-benchmark numbers (llmrun.dev,
model cards, "tokens/s" README lines) are HYPOTHESES per D-3161, not evidence; the only evidence is DELEGATE-002's
device-matched receipts. The five UNVERIFIED models (Qwen3.8×2, Ornith-35B, gemma-12B, clef-flash) are the
T-187-style benchmark candidates before ANY download/delete decision.

**Which to delete (grounded):** only the 6 duplicate HF-cache shadows are clearly deletable (same weights, second
path) — and only AFTER `du -sh` confirms they are real on-disk duplicates, not symlinks/hardlinks. Do NOT delete
any UNVERIFIED unique model before benchmarking it.

---

## 4. Hidden conflicts / future-tax examined (grounded)

- **Model eviction (BUG-255/803):** real. `pipe_stage_probe` warns "NEVER run while another oMLX consumer is active."
  Any relabel/benchmark that loads a non-resident model evicts the current resident. Run such jobs solo.
- **C19 hardcoded-deepseek future-tax:** a grep found ~35 files referencing `deepseek` (scripts `deepseek_p5_review.py`,
  `deepseek_p5_verify.py`, `deepseek_frontier_audit.py`, many `vote_*`/`build_*` scripts, and pipeline `axis_authority.py`,
  `delegation_economy.py`, `integrity_check.py`). The handoff §13.7's "9 scripts" undercounts. LANCE ONLY AFTER the
  liveness audit (some cross-import live code, e.g. `tools/relabel_depth_bias.py` imports `label_vote`). Do not mass-delete.
- **Spec-drift (D-3038):** the auto-calibration spec must EXTEND D-3178 (DETECT/PREDICT/VERIFY), not re-propose ~70%-built work.
- **Probe non-determinism (NEW, minor):** `pipe_stage_probe._db_rows()` has no `ORDER BY`, so "first 12" varies per run
  and the `done_keys()` resume/skip logic is unreliable. Worth a one-line `ORDER BY` fix when convenient.
- **Port ambiguity:** RESOLVED (see §1). 11435=OMLX LLM (auth), 11434=Ollama embeddings.

---

## 5. Governance state (green)

- `gov_sync.py --check` = 4 faces equal (1357 decisions / 951 bugs / 68 open tasks), rc 0.
- `bug_status.py` = 265 open / 686 closed / 0 divergent. BUG-263 now CLOSED.
- BUG-263 buglog receipt appended (header carries `FIXED` → header/body divergence resolved).
- Session-plan rail respected: the probe checkpoint (24 fresh rows) is left UNCOMMITTED on disk because
  `governance/pipe_stage_probe_checkpoint.jsonl` is outside `governance/session_plan_20260924.yaml` `may_touch`.
  Widen `may_touch` (or add a dated probe-artifact grant) if you want the raw receipt rows in git.

---

## 6. Next critical steps (consequential order, highest-leverage first)

1. **Implement the 5 owner-approved recommendations** (now re-examined; see §2). Order by leverage:
   a. **BUG-306 → CLOSE** (terminal pivot, external rater conflicts C1/C3) — cheapest, removes a phantom-open CRITICAL-class item.
   b. **BUG-432 → pin rev-2 sha+mtime** — cheap, removes a drift vector.
   c. **BUG-487 → ratify** the two pipeline-writer exemptions (already journaled; flip to ratified).
   d. **BUG-832 → mint** the DeepSeek-brain shrink-only per-role retirement-gate decision (extends D-3101).
   e. **D-3263 → split `health`** into smoke/full/deep (code; move check_store_columns 24.7s + reconcile 16.5s out of smoke).
2. **Run the full 200-record cross-family relabel pass** — the only outstanding BUG-263 full-close evidence
   (probe 12/12 is the gate, not the full pass). Run SOLO (BUG-255). Only then lower chronic_open ceiling 11→10.
3. **C19 liveness audit of the ~35 deepseek-referencing scripts** before lancing dead ones via `safe_delete.py`.
4. **Dedup the 6 HF-cache shadow model paths** — `du -sh` first to confirm real disk duplication, then remove via
   the engine's own path (never hand-edit `config/engine.yaml`).
5. **Benchmark the 5 UNVERIFIED models** (Qwen3.8-MTP4, Qwen3.8-4bit, Ornith-35B, gemma-12B, clef-flash) with a
   T-187-style device-matched fixture before any download/delete.
6. **Build the ad-hoc inbox → triage → register intake script + DECISION→CONFIG→RAIL→RECEIPT loop template** (§13.4 rec).

---

## 7. Manual tasks (noob-proof, D-3100)

**Confirm gpt-oss is resident on the right endpoint:**
```bash
cd "/Users/barn/Library/CloudStorage/Dropbox/claude projects/maxwell os 2.0"
curl -s -H "Authorization: Bearer sk-maxwell-local" http://localhost:11435/v1/models/status \
  | python3 -c "import sys,json; d=json.load(sys.stdin); [print(m['id'],'loaded='+str(m['loaded'])) for m in d['models'] if m['loaded']]"
# expect: Phi-4-mini-instruct-8bit loaded=True, gemma-4-E4B-it-MLX-4bit loaded=True, gpt-oss-20b-MXFP4-Q8 loaded=True
# if gpt-oss is NOT loaded, load it via the engine UI/CLI first — do NOT hand-edit config/engine.yaml.
```

**Re-run the BUG-263 relabel probe (fresh):**
```bash
.venv_pplx/bin/python scripts/pipe_stage_probe.py --stages s2_relabel --limit 12 --report
# expect: 12 fresh rows valid (non-empty labels); if any fresh row errors with
# 'content missing (cold reload)', gpt-oss is not warm — warm it, then re-run.
```

**Check the two virtualenvs before any script (they differ):**
- `.venv_laya/bin/python` → has `yaml` (6.0.3), NOT `requests` — use for gov_sync / bug_status / config checks.
- `.venv_pplx/bin/python` → has `requests` (2.34.2) AND `yaml` — use for pipe_stage_probe / anything that POSTs to OMLX.

---

## 8. Files touched this session
- `governance/buglog.md` — appended BUG-263 FIXED receipt; census re-cut by gov_sync.
- `governance/bug_status.json` / `bug_status.md` — regenerated (BUG-263 → CLOSED).
- `DECISION-LOG.md`, `MASTER-TASK-REGISTER.md`, `agent/session_seed.yaml`, `governance/MUTATION_JOURNAL.jsonl` — census re-cut.
- `governance/pipe_stage_probe_checkpoint.jsonl` — 24 fresh s2_relabel rows appended (UNCOMMITTED, session-plan rail).
- `governance/HANDOFF_20261029_BUG263_VERIFIED_AND_NEXT.md` — this file.
