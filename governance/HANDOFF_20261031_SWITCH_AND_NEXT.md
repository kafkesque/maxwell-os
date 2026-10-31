# HANDOFF 2026-10-31 — THE SWITCH IS LIVE; CONTINUE ON THE LOCAL SESSION

> **Read this first, then work. It is written to be read in a 32,768-token session, so it carries conclusions and
> receipts, not prose.** Every number below was read on this machine on 2026-10-31; none is recalled (D-3109).

## 1. STATE: the provider switch is DONE and VERIFIED

- `~/.config/goose/config.yaml#active_provider` = **maxwell_omlx**; `providers.maxwell_omlx.model` =
  **gpt-oss-20b-MXFP4-Q8**. Applied by the declared writer
  (`agent/adapters/goose/apply_provider_flip.py --apply-flip`), read back in effect.
- `scripts/check_harness_homes.py` — **RED before** (`active_provider: CONFLICT — home says 'custom_deepseek',
  declaration says 'maxwell_omlx'`, naming D-295/D-3023/D-3044/T-174), **GREEN after**: `5 declared facts | bound 5
  | conflicting 0`. RED→GREEN on the same command is the red loop (D-3036).
- End-to-end proof, not an assertion: session `20261031_1` (a `goose run`) returned `OK` and the store records
  `provider_name=maxwell_omlx`, `model=gpt-oss-20b-MXFP4-Q8`. The owner's own session `20261031_7` is the same.
- The cloud session `20261029_1` (`custom_deepseek`) is the one the work was done in: **$20.13** spent
  (deepseek-v4-pro $17.33 + flash $2.80), 402.8 M input tokens, 4,931 calls. It cannot change its born provider
  (BUG-877) — **do not continue there.**

## 2. THE THREE WINDOW NUMBERS — do not conflate them

| # | quantity | value | authority |
|---|---|---|---|
| 1 | model window (`gpt-oss-20b-MXFP4-Q8`) | **131,072** (128k), served AND declared | `/v1/models.max_model_len` + `maxwell_omlx.json` |
| 2 | THIS session's effective limit | **32,768**, compacts at **30,801** | the process env at birth (`GOOSE_CONTEXT_LIMIT=32768`, threshold 0.94) |
| 3 | measured COST at size | 65,634-token prompt → **ttft 346.6 s**, decode **~17.3 tok/s** (derived); 131,170-token prompt → **REFUSED** | `~/.omlx/logs/server.log` 21:43:59 and 21:38:00 |

- The window is a **prompt + completion + template** budget, so a 128k PROMPT is unbuildable (`131170 > 131072`).
- **A 65,634-token prompt was a TEST SIZE, not a limit.** Nothing about this model is 64k.
- Keeping 32,768 for the interactive loop is CORRECT and ratified; BUG-1154 is the measured reason.
- The prefix cache IS proven and working: the same 10,366-token prompt took **45.92 s cold, 7.49 s warm (6.1x)**
  (`server.log` 21:47:23 then 21:47:49). Compaction, not window size, is what destroys that cache.

## 3. WHAT LANDED (two commits, all rails green)

- **`76a9b6c`** — BUG-1154 (the window is a total window; both readings) + BUG-1155 (a retirement census that
  omitted the harness home; the dangling `GOOSE_PLANNER_MODEL: Ornith-1.5-35B-A3B-REAP-19B` line removed with a
  timestamped backup) + the provider flip.
- **`cfbebb4`** — BUG-1156 (a delegate inherits no PATH and no spare turn).
- Register: **1,378 decisions / 999 bugs / 68 open tasks**; bugs OPEN 273 / CLOSED 726 / **DIVERGENT 0**;
  `gov_sync` 4/4 equal; `write-guard-style` both registries at width 200; `repo-integrity` 0 dirty.

## 4. OPEN FINDINGS THAT MATTER FOR THE NEXT STEP

- **BUG-1153 (HIGH, OPEN)** — `scripts/recompute_decision_summary.py` is **125,592 bytes** against
  `config/r5_review_gate.yaml#max_source_chars: 100000`, and `check_r5_verdicts.py`'s `oversized` branch returns
  BEFORE any verdict is read, so **no change to the writer of 1,378 decisions can be committed**. Its `--mint`
  path also types `width=110, indent=2` (BUG-1149's class, second site), so **the very next mint leaves the registry
  unequal to its own canonical 200-width rendering**. T-221 is the split that fixes both.
- **BUG-951 (HIGH, OPEN)** — gpt-oss can emit malformed harmony tool names (`shell<|channel|>commentary`) in long,
  tool-heavy conversations. **It did NOT reproduce** in three delegate runs or in the owner's session on
  2026-10-31 (clean emission). Trigger is contextual/unisolated. This is the accepted risk of the switch.
- **BUG-950 (OPEN)** — a SECOND resident model triggers evict → deep reset → the whole prompt re-prefills from
  zero. The engine log shows three `Deep reset completed` events on 2026-10-31 (20:45, 20:56, 21:18). Keep ONE
  model resident during a loop; never make a planner model differ from the executor.
- **BUG-1152 (MED, OPEN)** — `pipeline/embeddings.py` declares a HOST and a DIMENSION but no FUNCTION
  (weights digest + pooling + normalisation). A runtime swap changes semantics in silence; gated on R-33/T-320.
- **BUG-1156 (MED, OPEN)** — delegation contract: **name the interpreter absolutely** (`/Users/barn/miniforge3/bin/…`,
  never bare `python3`, `just`, `node`) and **delegate a COMMAND, not a QUESTION** (a question-shaped delegate burned
  6 turns exploring and never answered; a command-shaped one passed verbatim, zero drift).
- **C-42 (open)** — `scripts/agent_context_probe.py` reports `Qwen3.6-35B-A3B-6bit` and `…-oQ4e-mtp` as
  `UNMEASURED throughput → NO route, fail-closed`, although `governance/calibration_receipts.jsonl` holds
  43.15 and 55.48 tok/s for them. The DECLARED planner (`harness_roles.PLANNER_STRATEGY`) is therefore unroutable
  by the declared contract. Adding the rows to `config/agent_context.yaml#measured_*` closes it.

## 5. WHERE THE HEALTH LADDER STOPS, AND THE ONE OWNER WORD THAT MOVES IT

`just health` fails on **line 100 of the recipe** at the route graph, so every later rail is UNMEASURED:

```
routing debt: tasks 17/14  bugs 69/68   (measured / ceiling, SHRINK-ONLY)
debt facts: 101 item(s) name an artifact that EXISTS and NO capability owns (a missing ROUTE);
            33 item(s) name a path that does not exist; 15 name a bare basename
```

**The ceiling is a COUNT, not a list: green needs 3 tasks + 1 bug, NOT 86.** 84 of the 86 are legitimate inherited
debt UNDER the ceiling. Measured earlier (`temp/probe_ownership_gap.py`): 144 unowned artifacts sit behind 184
item references and almost **none** is mentioned by any declared capability's entrypoint/check source — so
"just extend `owns:`" is NOT available; that would be the paper-over the registry header forbids.

**Owner ask (one word):** reply **"pay the 4"** (the agent dispositions ONLY items whose declared reason is
genuinely TRUE, and will say so if fewer than 4 qualify rather than invent one), or **"rebaseline with D-XXXX"**
naming a decision that EXISTS — `--rebaseline --set tasks=17|bugs=69 --because D-XXXX` is the only way to move a
SHRINK-ONLY ceiling.

## 6. NEXT CRITICAL STEPS, IN CONSEQUENTIAL ORDER

1. **T-221** — split `scripts/recompute_decision_summary.py` into `scripts/lib/registry_writer.py` so both halves
   fall under the 100,000-char cap and become R5-reviewable, carrying the one-line width fix (read
   `document_style()['yaml_width']`, never type a number and never pass `indent`) and the data-preserving `--reflow`
   mode that ALREADY RAN GREEN before being reverted (26,076 → 26,056 lines, 1,378 records preserved, 0 changed).
   **Do the split with STRUCTURAL SURGERY, not by reading the file**: it is 2,086 lines and ~35k tokens, which does
   NOT fit a 32,768-token session. Use `grep -n "^def \|^class "` for the map and move contiguous line ranges with a
   script. Natural boundary: the mint family (`bug_register_ids`, `next_free_decision_id`, `payload_text`,
   `_file_list`, `_bug_list`, `_supersedes_list`, `in_force_states`, `lineage_problems`, `mint_validate`,
   `arrival_problems`, `top_level_ids`, `mint_controls`, `mint_selftest`, `mint_main` ≈ lines 1356–1900).
2. **C-42** — add the two Qwen3.6 prefill/decode rows so the declared planner stops reading `NO route`.
3. **The route-graph 4** — needs the owner word above.
4. **BUG-1148** — a face check over `config/model_roles.yaml` against `hardware_calibrate --json`.
5. **R-33 / T-320** — Ollama retirement is measured-legal (`--pooling cls`, cosine 1.000000, top-1 8/8) but gated on
   a declared `--embeddings` lane in `config/engine.yaml`; it buys ~5.9 GB and one less runtime, explicitly **not**
   speed.

## 7. HOW TO START THE NEXT SESSION (manual, copy-paste, no inline comments)

Terminal line 1:

```
export PATH=/Users/barn/miniforge3/bin:/opt/homebrew/bin:$PATH
```

Terminal line 2 (binds the 32k loop contract — THIS is what makes the session born at 32k):

```
eval "$(python3 pipeline/harness_env.py --print --scope agent_loop)"
```

Terminal line 3 (must print `bound`, no `UNBOUND`):

```
python3 pipeline/harness_env.py --check
```

Terminal line 4 (launch from THIS terminal, not the Dock):

```
/Applications/Goose.app/Contents/Resources/bin/goose session
```

Then say: **"read governance/HANDOFF_20261031_SWITCH_AND_NEXT.md and start T-221"**.

## 8. THE RULE THAT KEPT FAILING — manual steps must not carry inline comments

Two manual blocks in this session were pasted and failed because each line ended in a `# comment`; the shell passed
`#`, `the`, `17` … to `grep` as filenames, and `--dry-run  # writes nothing` handed `apply_provider_flip.py` the mode
`'#'` (`FATAL: unknown mode '#'`). That is a D-3100 violation: a step written as prose is a step the owner cannot
run. **State the command alone; put the explanation on its own line above it.**
