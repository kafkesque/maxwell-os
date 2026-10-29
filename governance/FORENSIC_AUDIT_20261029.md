# FORENSIC AUDIT — 2026-10-29

Run after `just health-full` went green (worst_rc=0) and the RAIL 6 second-home sync landed.
Every line below carries the receipt that produced it (D-3109 / D-3034: resolved, not assumed).

## Gate status (measured this session)

| gate | reading | receipt |
|---|---|---|
| `just health-full` | **GREEN** — 201 declaring lines, 0 faults, 622.6 s | `temp/ladder_receipt.json` worst_rc=0, head e42eb31 |
| `scripts/gov_sync.py --check` | GREEN — 4 faces equal | 1355 decisions / 951 bugs / 68 open tasks |
| `pipeline/integrity_check.py` | GREEN — 18/18 | C12/C16/D2196/D2184/D2478 all pass |
| `scripts/check_bug_recall.py` | **OWNER-OWED** — 2 classes above shrink-only ceiling | untraced_closed 28>27, chronic_open 13>11 |
| `scripts/agent_context_probe.py` | **OWNER-OWED** — 8 declared models UNMEASURED | rc=2, fail-closed (tolerated, not fatal) |

## Findings by class

### BREAKAGE — none.
Health ladder is worst_rc=0. No active-path failure introduced or discovered.

### CASCADE — none triggered by this session's act.
The cloud→local route retirement (commit e42eb31) had **zero consumers**: grep across
`pipeline/ scripts/ tools/` shows no `.py` reads `model_assignments.yaml#routing.depth_reasoning`
or `#routing.concept_summarization`. The only `routing[...]` reads are `research_run.py` (a
*measured* context dict), `verify_menu_routing.py`/`menu_merge_map.py` (menu axes). So the edit
was declaration-only and could not cascade.

### DRIFT / MISMATCH — MEMORY CAP has no single authoritative home (TOP FINDING).
Four numbers live in config, and they are four *different* concepts, only two of which are dated:

| value | home | concept | status |
|---|---|---|---|
| 57344 MB = **56.0 GiB** | `sysctl iogpu.wired_limit_mb` (live) + `config/model_roles.yaml#hardware.wired_limit_gb: 56.0` | Metal wired-memory cap (raw hardware reading) | correct as a raw reading |
| **64 GiB** | `sysctl hw.memsize = 68719476736` | unified RAM | fact |
| 52708965240 = **49.09 GiB** | `config/engine.yaml#observed.final_ceiling_bytes` | engine /health ceiling, measured 2026-10-15, MOVES with availability | stale (moves) |
| **55 GB** | ~8 decision rows (D1804/D2208 "guard ceiling") + `config/harness_policy.yaml` + `config/agent_context.yaml` | OMLX server memory-guard ceiling | stale pre-raise value |
| **54 GB** | owner ruling 2026-10-20 ("including T memory cache") | effective model-residency cap | **NOT declared in any config home** |

The owner's ruling is 54 GB, and it is recorded nowhere in config — the system still advertises
55 GB guard / 56 GB wired. This is a genuine mismatch, not a cosmetic one: a local-model routing
decision computed against 55/56 GB will over-commit vs the owner's 54 GB effective cap.

### BLINDSPOTS / GAPS.
- **D-3101 (open):** `pipeline_ingestion` metering reads UNMEASURED — no writer creates
  `logs/pipeline_usage/usage_ledger.db` (confirmed absent). Residual risk now narrowed to
  undeclared/adhoc cloud calls (harness_metering counts those).
- **8 declared models UNMEASURED throughput** → fail-closed ("NO route"): the `lmstudio-community--` /
  `mlx-community--` / `openbmb--` / `ornith-ai--` hub IDs have no on-record throughput reading, so
  they cannot be routed even though they are served (gemma-4-E4B, gpt-oss-20b, Qwen3-Coder etc.
  all appear as `routable`/`prefill_bill` in the same probe).

### HIDDEN FAILURES / ERROR LEAKS — minimal.
- Single-line `except …: pass/continue` on the active S0–S6 path: **0** (grep).
- Multi-line `except …: pass` sites are log-swallow / cache-cleanup (`stage1_5_embed_cluster.py`
  `mps.empty_cache`, `metrics.py`, watchdog) — benign, no data loss.
- Non-atomic writers: the `open(…,"a")` sites are append-only evidence ledgers; the
  `os.fdopen(fd,"w")` sites are tempfile+replace (crash-safe). No new overwrite-in-place
  persistent-object writer found on the critical path.

### CONFLICTS — none live.
`gov_sync --check` green. `D-3101.open_leg` and `BUG-949` are now consistent with the retired
routes (both edited this session, commits e42eb31 + cde9e6f).

### BLOAT (declared, not acted on).
- `routing.daily_zed`/`complex_coding` still declare `qwen-plus`/`qwen-max`/`deepseek-v4-flash` —
  these are the **owner's Zed editor** external-tool routes ("Cloud OK (external tool)"), not
  pipeline, so left in place by design.
- `config/capability_registry.yaml:624` notes the economy has a READER and no declared WRITER — the
  same gap D-3101 names.

## Next critical steps (consequential order)

1. **Reconcile the memory cap to 54 GB effective** (owner ruling) in ONE authoritative home, then
   propagate to the stale 55 GB guard references. Requires naming the exact config key the
   memory guard consumes (red-loop first, D-3036) — do NOT touch the guard before a receipt.
2. **D-3101: wire the pipeline_ingestion ledger writer** (red-loop: one command RED today / GREEN
   when a pipeline cloud call is counted) — the only remaining limb of BUG-949.
3. **check_bug_recall owner-owed debt**: route 1 untraced_closed item (28→27) and 2 chronic_open
   items (13→11) — declare routes or lower ceilings with a reading, never raise.
4. **Measure the 8 unverifiable models' throughput** to un-fail-closed the agent-context routes.
5. **T-1 calibration chain** (adopt llmfit 5-level confidence vocabulary) → T-2…T-5.
