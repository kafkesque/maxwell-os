# HANDOFF — 2026-10-29 — the bug-recall untraced fix landed; the chronic debt is REAL and owner/work-gated

**Read this before the new session.** It carries the whole state: what was fixed, what was measured, what only the
owner can settle, what is still open, and the exact commands to resume. Nothing here is reconstructed from memory —
every claim carries the reading that produced it (D-3109).

Repo: `9b1a415` · working tree clean · gov_sync `--check` clean (4 faces equal, 1355 decisions / 951 bugs / 68 open
tasks). Health ladder is GREEN by construction: the only changed rail is `check_bug_recall`, whose selftest passes
26/26 and whose live `rc 2` is tolerated by justfile line 50 (`|| [ $? -eq 2 ]`).

---

## 1. The short version

| # | Finding | State |
|---|---|---|
| 1 | `scripts/check_bug_recall.py` misread **7 closed findings that honestly carry a runnable control** (`red loop`, `--selfcheck`, `selftest 78/78`, `controls pin`, `new control`, …) as UNTRACED, because the declared `traces.control.pattern` was narrower than the register's own idiom. | **FIXED** — pattern expanded to the MEASURED idiom frequencies; `untraced_closed` fell 26→21, ceiling 27→22 (shrink-only). Commits `ffd465a` + `9b1a415`. |
| 2 | The bare word `control` (a "control flow", a "control group") must NOT read as a trace — a control nothing runs is a comment (BUG-492). | **PINNED** — negative known-answer control #20 added; selftest 23→26/26. |
| 3 | `chronic_open` is **13 above its ceiling of 11** (rc 2, loud NOT fatal). This is NOT a pattern bug. All 13 are **genuinely OPEN** findings with named exit conditions — owner-gated or work-gated. It cannot be discharged by an agent without slop. | **REAL DEBT** — §4 has the full verdict list and §6 the owner decisions. |
| 4 | `unresolved_reference` 56 is **within** its ceiling (112). | GREEN (no action). |
| 5 | 9 scripts hardcode `https://api.deepseek.com/v1/chat/completions` (C12), and several are referenced by LIVE files (`tools/relabel_depth_bias.py`, `governance/session_plan_20260924.yaml`), so they are **not trivially dead** (C19). | **C19 future tax** — scoped in §7, NOT lanced (cascade risk). |
| 6 | The prior "8 unverifiable served models" task is **SUPERSEDED** by D-3209: those 8 were 6 hub-cache aliases + 2 parked models, now classified `alias`/`parked` rather than `unverifiable`. | **CLOSED** by D-3209 (prior session). |

---

## 2. What landed this session (and how to verify it)

**Change:** `config/bug_recall.yaml#traces.control.pattern` expanded; `ceilings.classes.untraced_closed` lowered
(measured 26→21, ceiling 27→22, `measured_on: 2026-10-29`). `scripts/check_bug_recall.py` gained known-answer
controls 18–20 (RED LOOP→TRACED, selftest count→TRACED, bare `control`→UNTRACED).

**The reading that admits each new form** (measured over the register's own bytes, never a taste):
`red loop` 84 · `selftest N/N` 32 · `selftest **N/N**` 37 · `controls (N/N` 7 · `controls added` 12 · `controls pin` 4
· `new control` 19 · `two-sided control` 14 · `controls:` 24 · `--selfcheck` 2 · `selftest passes` 2 · `goes/went red` 14/15.

**Verify:**
```bash
export PATH="/Users/barn/miniforge3/bin:$PATH"
python3 scripts/check_bug_recall.py --selftest        # 26/26, rc 0
python3 scripts/check_bug_recall.py --measure          # untraced_closed 21/22 GREEN; chronic_open 13/11 DEBT
python3 scripts/r5_review_gate.py --file scripts/check_bug_recall.py   # APPROVE sha 64fd9c53ccc54f93
python3 scripts/r5_review_gate.py --file config/bug_recall.yaml        # APPROVE sha 1ccbf277bb328927
```

R5 receipts are already in `governance/r5_reviews.jsonl` and `governance/r5_review_gate.jsonl`.

---

## 3. Forensic conclusion on `chronic_open` — why it is NOT a config fix

The `chronic_open` debt counts **open findings with ≥3 heading events** (a heading event = one amendment, not a
recurrence). The rail has **no** "declared reason" exemption: the only way the count falls is an honest CLOSE.

Every one of the 13 was read in full. Each is a genuine multi-sitting work item with an explicit exit condition. They
fall into two classes:

### 3.1 Work-gated (agent can make progress, but each is a real task — §5 lists them in order)
| id | events | exit condition (its own latest event names it) |
|---|---|---|
| BUG-737 | 5 | `''`-vs-`None` shape: 13 sidecar columns remain, one-at-a-time via `scripts/normalize_absent_shape.py` |
| BUG-748 | 5 | D-2974 re-scope sweep in flight (~190 records, ~34 s/arm-call) |
| BUG-749 | 5 | relabel gap 457→294 remaining; owner-ruled units written, rest owed |
| BUG-951 | 5 | T-218 engine adapter repair (parse-layer, `read_index<|channel|>` strip); decision: patch vs upstream |
| BUG-773 | 3 | `stage6.commit_scope: full_upsert` escape route + `content_basis` reserved name with no writer |
| BUG-263 | 3 | 200-record cross-family PASS owed (code half landed: `relabel_judge_max_tokens: 1024`) |
| BUG-921 | 3 | no per-work dedup key (owner's word D-3089 closed the GYST instance; the CLASS stays open) |
| BUG-911 | 3 | Anna's-archive SEARCH needs a headed browser (download is proven headless/keyless) |
| BUG-736 | 5 | S5 NLI edge unmeasured + R5 uninformative-rate monitoring (a LIVE instrument, D-2961 ratified) |

### 3.2 Owner-gated (agent must NOT decide — §6 gives the noob-proof decision list)
| id | events | the word that is owed |
|---|---|---|
| BUG-832 | 4 | owner ruled "keep deepseek until governance fixed"; the cloud-ceiling-vs-retained-brain tension is FLAGGED for the owner's next word |
| BUG-306 | 3 | BLOCKED permanently: no second human exists, so true inter-rater κ is unmeasurable; pivot declared |
| BUG-432 | 3 | owner drop-in edited after commit; re-opens existence-negatives until `NEG-001.last_dropin_considered` names rev 2 |
| BUG-487 | 3 | agent work DONE (first write landed 2026-09-25, `--audit` 11/14 guarded, hygiene closed); remaining word = authorize routing the 2 pipeline writers (`stage4_merge.py`, `stage5_verify.py`, owner-gated BUG-376/BUG-475) or ratify their exemptions |

**Do NOT append "verdict" heading events to these.** A new heading event *raises* the event count and makes a
finding *more* chronic. A "declared reason" (D-3038 accepted negative) belongs in the finding body only when a real
discharge (close) is also happening, or in a separate governance note — never as a bare new `## BUG-XXX` event.

---

## 4. Current debt snapshot (the one command to re-take)

```bash
python3 scripts/check_bug_recall.py --measure
```
| class | count | ceiling | verdict |
|---|---|---|---|
| untraced_closed | 21 | 22 | GREEN (was 28>27 before this session) |
| chronic_open | 13 | 11 | **DEBT** (rc 2, loud NOT fatal) |
| unresolved_reference | 56 | 112 | GREEN |

`just health` / `just health-full` run the full 201-line ladder (~620 s; macOS has no `timeout`, run it directly).
It is GREEN: the chronic debt's `rc 2` is tolerated by justfile line 50.

---

## 5. Next critical steps — consequential order

1. **Discharge `chronic_open` by closing work-gated findings (§3.1), lowering the ceiling behind each close.**
   The highest-leverage single work-gated close is **BUG-263** (run the 200-record cross-family relabel pass — the
   only evidence owed; the code half is landed, `relabel_judge_max_tokens: 1024`). **BUG-487 is NOT here:** its
   agent-doable work is already landed (first guarded write `scripts/reconcile.py`→`RECONCILIATION.json` on
   2026-09-25, `MUTATION_JOURNAL.jsonl` carries 4178 receipts, `write_guard --audit` shows 11/14 guarded, and the
   hygiene steps closed by D-2853/D-315) — the residue is owner-gated (§3.2). Each close lowers `chronic_open`'s
   ceiling from 11 toward the new measured count, never raised (D-3023/D-2644).
2. **BUG-832 owner word** — the tension between the shrink-only cloud ceiling (D-3101) and the retained deepseek
   brain needs the owner's explicit ruling (§6.1).
3. **BUG-951 / T-218** — the engine adapter parse-repair (patch-vs-upstream is a DECISION, not an edit).
4. **Lance the 9 hardcoded-deepseek scripts** (§7) — but only after a per-script liveness audit; two are imported
   by live code, so a naive archive breaks `tools/relabel_depth_bias.py` and the session plan.
5. **T-1…T-5 llmfit calibration chain** — re-assess whether still applicable before resuming (context may have
   shifted under D-3209/D-3109).
6. **D-3161 market research** — the next "is this good/fast/should-we-use-it" pass must name the BEST MEASURED
   implementation with its runtime+quant, against THIS stack's device-matched receipt (a vendor number is a
   hypothesis, not evidence).

---

## 6. Owner decisions — noob-proof (D-3100)

### 6.1 BUG-832 — the deepseek brain vs the shrink-only cloud ceiling
The owner's 2026-10-28 word ("keep deepseek until governance is fully fixed, then re-decide") is now in **direct
tension** with the shrink-only cloud ceiling (D-3101). This is FLAGGED, not resolvable by an agent.
- **Read** the flag: `python3 pipeline/delegation_economy.py --check` (rc 2 = UNMEASURED/flagged, not fatal).
- **Your word is one of:** (a) keep deepseek and re-declare the ceiling with a reason (owner raise, D-3023 allows
  owner-raise-with-reason), or (b) switch to a local brain now that passes the four conditions named in BUG-832.
- **Record it** as a decision id via the standard intake; do not edit `config/delegation_economy.yaml` by hand.

### 6.2 BUG-306 — the single-coder κ ceiling is permanently unmeasurable
There is no second human, so true inter-rater κ is impossible (intra-rater upper bound 0.333 is contaminated). The
pivot to "pipeline-vs-user agreement" is already declared in the finding.
- **Your word:** accept the pivot as the terminal verdict (CLOSE BUG-306 with a `RESOLVED` heading that names the
  pivot), or name a specific external rater to unblock it.
- If you accept, the close lowers `chronic_open` by one.

### 6.3 BUG-432 — the edited-after-commit drop-in
Your drop-in was committed at `075ae65` (rev 1) and edited in place ~5 h later (rev 2). The standing rule requires
`NEG-001.last_dropin_considered` to name rev 2 (sha + mtime) with `search_complete: false`.
- **Your word:** confirm the rev 2 sha/mtime is the one to pin (the finding names the exact fields), or say the
  search is actually complete.

---

## 7. The 9 hardcoded-deepseek scripts (C19 future tax — scoped, NOT lanced)

`scripts/`: `deepseek_p5_review.py`, `build_depth_vote_set.py`, `build_joint_vote_set.py`, `revote_queue_59.py`,
`build_discipline_domain_vote.py`, `revote_stragglers.py`, `tier_b_adjudicate.py`, `label_vote.py`,
`deepseek_p5_verify.py` — each hardcodes `https://api.deepseek.com/v1/chat/completions` (C12).

**Cascade risk, measured:** `tools/relabel_depth_bias.py` references `label_vote`; `governance/session_plan_20260924.yaml`
references `tier_b_adjudicate`; `config/decisions.yaml` and `DECISION-LOG.md` cite several. So these are **historically
referenced and at least two are live-imported**, not simply dead. The honest cleanup order is: (1) confirm which are
invoked by any live pipeline path (grep the justfile + `pipeline/` for the script names, not just the decisions), (2)
archive the truly-dead ones via `pipeline/safe_delete.py` (R-D410), (3) for the live ones, move the URL to
`config/*.yaml` (C12) rather than delete. Do this as its own focused pass, not bundled with other work.

---

## 8. How to resume

```bash
cd "/Users/barn/Library/CloudStorage/Dropbox/claude projects/maxwell os 2.0"
export PATH="/Users/barn/miniforge3/bin:$PATH"     # Python 3.13.12 — /usr/bin/python3 is 3.9.6 and fails `from datetime import UTC`
/Users/barn/.local/bin/just health                 # full ladder, ~620 s (macOS has no `timeout`; run it directly)
python3 scripts/gov_sync.py --check                # must print "4 face(s) equal"
python3 scripts/check_bug_recall.py --measure      # the debt snapshot in §4
```

Then pick the highest-leverage step from §5. The single best next work-gated commit is **BUG-263** (run the
200-record cross-family relabel pass) — BUG-487's agent work is already landed and its residue is owner-gated (§3.2).

---

## 9. Health-ladder "timeout" — root-caused and fixed (same day, later session)

The "health constantly timing out" symptom was investigated to completion. **It was never a hang.**

**Root cause (measured, not assumed).** The full pytest suite hung *apparently* at
`tests/test_config_defaults_census_spec.py::test_the_delta_is_attributed_two_ways`, and a `faulthandler` ABRT placed
the thread inside `yaml.safe_load` in `scripts/check_config_defaults.py::declared_keys`. That read as a YAML hang but
is wrong: `declared_keys('config/*.yaml')` parses **130 YAML files / 4.28 MB** (2.2 MB of it `config/decisions.yaml`
at 1.59 s/parse) on *every* call, and the test calls it **5×** plus re-scans 662 modules **4×**. One test was 27.1 s
of pure redundant re-parsing, not an infinite loop.

**Fix (1 file, landed `0ff242e`).** `scripts/check_config_defaults.py`: memoized `declared_keys` and `scan` with
`functools.cache` (the config surface and scan roots are this tree's own artifacts and do not change mid-run; the
cached set/dict is read-only downstream). Both stay pure over a hashable key (`declared_keys` on the glob string;
`scan` via a frozen-arg `_scan_cached` helper). `lru_cache(maxsize=None)` was first used, then the lint layer (UP033)
required `functools.cache`; the change is semantically identical.

**Verification (all green):**
- Census file `57.1 s → 26.7 s`; the flagged test `27.1 s → 8.2 s`.
- `check_config_defaults.py --selftest` 15/15; `--check` rc 0 with **identical** measured numbers (574 sites / 300
  shadowed / 3 undeclared, key-set equals receipt, coverage `62dbab7f98e862c4`) — the cache is semantically transparent.
- `lint_gate.py --check` rc 0 (62 ≤ 62); `check_tests.py --selftest` 11/11.
- **Full suite: `568 passed, 12 skipped in 152.05 s`.**

**Corrected picture (this is the important part).** The full pytest suite is **152 s**, not the dominant cost. The
`~620 s` in §8 is the *whole 201-rail ladder*: ~470 s of it is the ~200 non-suite rails. Measured slow rails (this
session): `check_store_columns.py` **24.7 s** (opens the vec0 store), `reconcile.py` **16.5 s**, `gov_sync.py`
**5.5 s**, `check_decision_membership.py` 2.1 s — plus many ~2 s rails that each re-read `decisions.yaml`.

**So "timeout at 300 s" is a BUDGET MISMATCH, not a bug.** `just health` is a ~10-min full-ladder run by design
(D-2656 wires the suite in as a rail). The memoization above removes ~30 s; the real lever for a fast ladder is the
slow non-suite rails (a shared in-process cache for `decisions.yaml`, and the 25 s store census). Owner decision
(D-3263): raise the budget / split a fast smoke ladder, vs. optimize those rails.

**Landed 2026-10-29 (`0ff242e`).** R5 review run and APPROVEd (`gpt-oss-20b-MXFP4-Q8`, `governance/r5_reviews.jsonl`),
the R5 commit rail passed on the staged deep-tier file, and the cited commit `0ff242e` is on head. The remaining
**owner decision (D-3263) is still open** — raise the budget / split a fast smoke ladder, vs. optimize the slow
non-suite rails (`check_store_columns.py` 24.7 s vec0 census, `reconcile.py` 16.5 s, `gov_sync.py` 5.5 s) — none of
which this memoization touches.

---

## 10. BUG-487 handoff drift corrected — the "first guarded write" was already landed (2026-10-29)

**The premise of §5 step 1 ("route a production writer through `write_guard.py` so MUTATION_JOURNAL carries its
first receipt") was STALE.** Resolved against the live artifacts (D-3034), not the prose:

- `governance/MUTATION_JOURNAL.jsonl` line 1 is `20260925T184933Z`, writer `scripts/reconcile.py`, artifact
  `governance/RECONCILIATION.json` — the first guarded production write landed 2026-09-25 (session 20260925F).
- The journal holds **4178 records**, the latest `20261029T123416Z` (`scripts/bug_status.py`).
- `python3 scripts/lib/write_guard.py --audit` reports **11/14 declared writers guard** (rc 2 = owner-owed, loud
  NOT fatal); the 3 unguarded are all *declared* exemptions, not drift.
- Hygiene (Step 6) is closed: `config/flag_consumer_registry.yaml` registers `load_bearing.enabled` and
  `pct_scalar.enabled` (lines 512/529); `known_collisions: []` resolved by D-2853 (2026-10-06); the `D-271a`
  citation is now id-shaped (`D-315`).

**The register (`bug_status.json`) was right all along — "OPEN (owner gate)".** The only residue is an owner word:
route `pipeline/stage4_merge.py` + `pipeline/stage5_verify.py` through the guard (owner-authorized pipeline edit,
BUG-376/BUG-475), or ratify their exemptions. `scripts/render_closed_menu.py` is NOT to be routed blindly — its
D-371 exemption is ratified (the refusal is now *in the mechanism*, I2 `--mint-version`), so routing it would
re-open a settled decision.

**Corrected §3.1/§3.2/§5/§8.** BUG-487 moves out of the work-gated table (§3.1) into owner-gated (§3.2). The
highest-leverage work-gated close is now **BUG-263** (200-record cross-family relabel pass).

---

## 11. Auto-calibration: already ~70% built — the gap is engine/harness selection + UX + cross-platform (2026-10-29)

**Answer to the owner's auto-calibration questions, resolved against the repo (D-3034), not assumed.**

**What ALREADY EXISTS (measured this session):**
- **D-3178** `scripts/hardware_calibrate.py` + `config/hardware_profile.yaml` — a DETECT → PREDICT → VERIFY resolver. Its docstring: *"assigns roles from RECEIPTS — never from model cards, download counts or a vendor claim."* That is exactly the owner's "device-specific benchmarks, not theoretical vendor specs" requirement, already implemented.
- **`config/model_roles.yaml`** (generated): hardware facts (M1 Max, 64 GiB, wired 56, bf16 false, engine 0.7.3rc1) + roles with device-matched receipts (brain = gpt-oss-20b-MXFP4-Q8, MEASURED 40.47 t/s; review = gpt-oss-20b, MEASURED 0.353 s/item).
- **`config/hardware_profile.yaml#memory`**: `effective_residency_cap_gb: 54.0` (the D-334/D-3023 single home), `decode_efficiency: 0.30` (calibrated from the MEASURED ~164 GB/s ≈ 41% of the theoretical 400 GB/s — the owner's own bandwidth finding is already the anchor).
- **`config/engine.yaml`**: engine abstraction + a `harnesses:` block (goose_provider_id `maxwell_omlx`).
- **`scripts/specdec_probe.py`** (D-3170), **`scripts/omlx_apply_best_m1_config.py`**, **`pipeline/model_loadability_probe.py`** (BUG-1016, engine-identity-keyed cache).

**GAPS (the spec to prepare so it's plug-in ready — NOT code to build now):**
1. **Engine selection is single-engine** (`omlx`/MLX only). C21 "swappable infrastructure" is DECLARED but only MLX is wired. Need an engine-candidate resolver (llama.cpp / ollama / vLLM / MLX → probe → rank → select).
2. **Harness selection is single-harness** (goose only; pi/opencode undeclared). `config/ab_harness_t137.yaml` is ONE A/B gate, not a general harness resolver.
3. **UX layer is absent** — CLI only (`--write`/`--json`), no noob-proof report/wizard/transparency. This is the "seamless/frictionless/noob-proof" half of the ask.
4. **Cross-platform (C26) is declared but DETECT is macOS-only** (`machdep.cpu.brand_string`, `iogpu.wired_limit_mb`). Windows/Linux need `psutil`/`platform` equivalents.

**Recommendation (senior): MODULAR, built-before (no user-in-loop), with a post-calibration REPORT.**
- Core (detect/predict/verify) is deterministic → build fully before; NO user feedback during calibration (that is the "minimal cognitive load" requirement). The user should READ a post-calibration report, not ANSWER questions mid-run.
- Market references (D-3161, ADOPT/ADAPT/REFERENCE/WATCH/SKIP): ADAPT **Ollama** (frictionless UX); ADAPT **llama.cpp** (cross-platform Metal/CUDA/CPU offload); REFERENCE **roofline model** (Williams 2009) + **FlexGen/PowerInfer** (offload for limited memory); WATCH **vLLM** (GPU-cluster, overkill for single-user M1 Max); SKIP none. Harness selection stays a DECLARED preference + an A/B gate, never auto-magic.
- **Not priority now.** The prerequisite is a 4-item SPEC (engine resolver interface, harness resolver interface, UX report schema, cross-platform DETECT interface) recorded as a future T-item — no code.

---

## 12. Session close-out: what was done, and the owner words still owed

**Done this session (all committed):**
- `0ff242e` health-ladder timeout fix (memoization in `check_config_defaults.py`, R5 APPROVE).
- `10eca1a` handoff §9 correction (timeout = budget mismatch, not a bug).
- `5b05a29` handoff §10 correction (BUG-487 "first write" already landed 2026-09-25; reclassify owner-gated).

**Owner words still owed (noob-proof, per §6):**
1. **D-3263** — health ladder budget: raise / split fast smoke ladder / optimize the slow rails (check_store_columns 24.7s, reconcile 16.5s, gov_sync 5.5s).
2. **BUG-832** — deepseek brain vs shrink-only cloud ceiling (§6.1).
3. **BUG-487** — ratify the 2 pipeline-writer exemptions (stage4_merge/stage5_verify, BUG-376/475) or authorize routing them.
4. **BUG-306** — accept the pivot as terminal (CLOSE) or name an external rater (§6.2).
5. **BUG-432** — confirm the rev-2 sha/mtime to pin (§6.3).

**Next work-gated close (highest leverage):** BUG-263 (run the 200-record cross-family relabel pass — the only evidence owed; lowers chronic_open 13→12 toward ceiling 11).

**Governance state:** `gov_sync.py --check` = 4 faces equal (1355 decisions / 951 bugs / 68 tasks), rc 0. `resolve_route.py --check` = graph well-formed, rc 0. `bug_recall` = chronic_open 13/11 DEBT (the open work above), unresolved 56/112 GREEN, untraced_closed 21/22 GREEN.

---

## 13. Market research pass + the future-proof abstraction (2026-10-29, same session)

The owner was right that engine/harness "references" had been training-data classification, not research. This
section is the D-3161-grounded pass (device-matched receipts are hypotheses; only THIS machine's numbers are
evidence). Sources mined this pass: DuckDuckGo + GitHub topic feeds (`llm-inference`, `mlx`, `ai-agents`) +
primary papers. `feed.opml` already carried the MLX-engine and on-device evaluations (dated 2026-10-26) — it had
**no harness axis**, which this section now adds.

### 13.1 Inference engines — classified (ADOPT/ADAPT/REFERENCE/WATCH/SKIP)

| class | engine | why |
|---|---|---|
| **ADOPT** (now) | OMLX (`jundot/omlx` / `nlpxio/omlx`) | proven baseline, continuous batching + SSD cache, 30 tok/s Qwen3.6-35B-A3B on M1 Max. Already deployed. |
| **ADAPT** (highest lever) | Rapid-MLX / **vllm-mlx** (`raullenchai/Rapid-MLX`) | arXiv 2601.19139: **21–87% faster than llama.cpp**, continuous batching 4.3×@16 concurrent, OpenAI+Anthropic API + MCP. BLOCKED by C1/C3: v0.11.0 pulls models from HF network, not `~/.cache/huggingface/`. Unblock = single highest throughput win. |
| **REFERENCE** | llama.cpp/GGUF, MLC-LLM, vllm-mlx methodology | llama.cpp = portability + the C26 cross-platform fallback; MLC-LLM = lowest TTFT at moderate prompts (arXiv 2511.05502, M2 Ultra 192GB); vllm-mlx = the continuous-batching design to copy. |
| **WATCH** | `shimmy` (pure-Rust **WebGPU**, GGUF-native, OpenAI-compatible, any GPU), `mlx-serve` (no-Python Swift), MTPLX (MTP speculative, M5-only) | shimmy is the durability/cross-platform play (C26); mlx-serve = smaller footprint, no perf gain; MTPLX needs M5 TensorOps (M1 Max: "hardware acceleration confirmed: false"). |
| **SKIP** | vLLM-metal, TensorRT-LLM, ExLlamaV2, `splash` | NVIDIA-shaped or M3+/Metal-4-only; splash = proprietary format + hard-excludes M1 (violates C2/C12/C21). |

Key receipts (treat as hypothesis, not evidence — D-3036): arXiv 2511.05502 (MLX/MLC-LLM/llama.cpp/Ollama/PyTorch-MPS
on M2 Ultra 192GB — "MLX highest sustained throughput, MLC-LLM lowest TTFT, Ollama lags throughput/TTFT"); arXiv
2601.19139 (vllm-mlx 21–87% > llama.cpp). The conflicting vendor claims (one blog says "MLX 30-50% faster", another
"llama.cpp 21-59% faster on M5 Max") are exactly why D-3161 forbids vendor numbers as evidence.

### 13.2 Harnesses — classified (the missing axis)

| class | harness | why |
|---|---|---|
| **ADOPT** (now) | goose | current session; per-session `--with-extension` form is the live harness surface. |
| **ADAPT** | opencode (SST), `claude-code-local` (MLX-native Anthropic-API server) | opencode = terminal-native + strong MCP/local-model; claude-code-local = the exact "harness↔local-engine bridge" pattern Maxwell needs. |
| **REFERENCE** | claude code (`/v1/messages`+tool-use shape), aider (repo-map + edit format), gemini-cli, `deepseek-harness` ("everything is a plugin") | the API shapes + plugin abstraction to mirror, not adopt. |
| **WATCH** | `osaurus` (native macOS harness, any-model + persistent memory), `deer-flow` (long-horizon), `OmniRoute` (one-endpoint→many-engines gateway) | watch; the OmniRoute "one endpoint" pattern is the engine-resolver idea, already commoditised. |

### 13.3 The future-proof abstraction — NOT a list, a protocol boundary (Q1 answer)

Every engine worth adopting and every harness worth using have converged on **one** stable boundary:
`OpenAI-compatible HTTP (v1/chat/completions + SSE)` **+** `Anthropic /v1/messages` **+** `MCP for tools` **+**
`load(model,quant)→generate`. A future engine that doesn't expose it won't be adopted; a future harness that can't
speak it can't be driven. So:

- **EngineResolver** = probe a candidate's OpenAI endpoint → measure TTFT/throughput on THIS device → rank → select.
  A future engine plugs in by pointing at its endpoint, not by writing a per-engine adapter. (This is C21 done
  right: one adapter to the PROTOCOL, not N adapters to N engines.)
- **HarnessResolver** = verify "endpoint + MCP tools reachable from any harness". Maxwell is the **provider** (OMLX
  as OpenAI/Anthropic server + tools as MCP); goose/opencode/pi/claude-code/… are drop-in **consumers** (C25).
- **Anti-bloat (C28/C27):** do NOT build a per-engine plugin framework. One protocol adapter + a probe is enough.

### 13.4 Local-LLM delegation + loop/skill engineering (Q2 answer)

Routing is already built (DELEGATE-002 corrected + delegation economy T0/T1/T2). Market (BFCL v4, 2026) confirms the
"~4B trio" (Phi-4-mini / Gemma-4-E4B / Qwen3-4B-2507) + `xLAM` 1B/7B for function-calling + grammar-constrained
decoding; repo's own receipts (DELEGATE-002) already map: loop→MiniCPM5-2B(2.1s)/Ornith-1.5-9B(11.5s),
review/classify-with-source→gemma-4-E4B(0.48s), single-shot-codegen→Qwen3-Coder-30B, NEVER-Phi-4-mini-for-tools.
The offload lever is **loop-ification**: freeze a repetitive task → deterministic script → justfile recipe →
capability_registry route → receipt. Rule: a task asked >2× stops being ad-hoc and becomes a named, receipted recipe
so it never re-costs DeepSeek tokens. Build: (1) the "ad-hoc inbox → triage → register" intake script (recommended,
not built), (2) the DECISION→CONFIG→RAIL→RECEIPT loop template. The `loop_emission` route (17 open items) is the hook.

### 13.5 DeepSeek swap — senior verdict (NOT a binary swap)

**Keep DeepSeek as the strategic-advisory "brain", bound as a shrink-only, per-role retirement ceiling.** Orchestration
is already NOT DeepSeek's job (deterministic route graph + T0/T1) and must stay local/deterministic. The "brain"
(open-ended architecture/reasoning) is where frontier models beat local small models today (measured: Phi-4-mini
hallucinates open-ended, BUG-053). The swap is not a milestone ("fully built" drifts forever) — it is a **per-role
retirement gate**: each DeepSeek role gets a measurable accuracy floor + a local-model eval; when the local model
passes, retire that role. This is D-3101's shrink-only ceiling applied correctly.

### 13.6 Owner words — senior recommendations (5)

1. **D-3263** — split to 3 lanes: `health` smoke (≤60s core), `health-full` (per-line budget = measured p99 + headroom,
   not flat 300s), `health-deep` (nightly). Move check_store_columns (24.7s rc2) + reconcile (16.5s) out of smoke.
2. **BUG-832** — keep DeepSeek as brain, shrink-only role ceiling with per-role retirement gates (see 13.5).
3. **BUG-487** — **ratify** stage4_merge.py + stage5_verify.py as declared owner-gated exemptions (already journaled);
   routing them as "new writers" is ceremony, not safety.
4. **BUG-306** — **accept the pivot** as terminal (CLOSE, RESOLVED names the pivot). External rater conflicts with C1/C3;
   the R5 generator≠verifier (different local model family) is the attainable cross-model disagreement.
5. **BUG-432** — **pin** the rev-2 sha+mtime. Cheap; removes a drift vector.

### 13.7 Hidden conflicts found (grounded, not speculative)

- **Engine port ambiguity (cascade risk):** `config/engine.yaml` declares LLM port **11435**, but 11435 returns **401
  API-key-required** while **11434** serves only embeddings (`qwen3-embedding`, `bge-m3`). The gpt-oss-20b-MXFP4-Q8
  classifier is **not resident**. "Run BUG-263" without first confirming the classifier is resident + on the right
  endpoint = silently reproduce the bug (silent empty output).
- **Model eviction (BUG-803/255):** running the gpt-oss relabel will evict the currently-resident model; `pipe_stage_probe`
  warns "NEVER run this while another oMLX consumer is active". Run BUG-263 solo.
- **C19/C21 future-tax:** the 9 hardcoded-deepseek scripts cross-reference live code (`tools/relabel_depth_bias.py`
  imports `label_vote`). Lance only after the §7 liveness audit, else live imports break.
- **Spec-drift (D-3038):** the auto-calibration spec must EXTEND D-3178 (DETECT/PREDICT/VERIFY), not re-propose what's
  already ~70% built.

### 13.8 Next critical step — BUG-263 noob-proof (highest-leverage work-gated close)

```bash
cd "/Users/barn/Library/CloudStorage/Dropbox/claude projects/maxwell os 2.0"
export PATH="/Users/barn/miniforge3/bin:$PATH"
# 1. confirm the classifier is resident on the right endpoint (currently it is NOT — only embeddings on 11434):
curl -s http://localhost:11434/v1/models      # expect: gpt-oss-20b-MXFP4-Q8 present BEFORE running; else load it
# 2. run the relabel VERIFY probe (12 records, objective grade) — the code-half is landed:
python3 scripts/pipe_stage_probe.py --stages s2_relabel --limit 12 --report
# 3. expected: NON-EMPTY valid-label rows; if empty, BUG-263 is NOT fixed — do not close it
# 4. then the full 200-record pass, then lower chronic_open ceiling 11→10 behind the close (never raise, D-3023)
```
**If gpt-oss is not resident:** load it via the engine's own path first (do not hand-edit `config/engine.yaml`). The
port mismatch (11435 declared vs 11434 serving) is itself worth a one-line decision note when resolved.

