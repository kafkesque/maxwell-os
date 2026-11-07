---
name: zed-rules-scripting
description: Anti-loop scripting rules for Maxwell OS — write the DONE-WHEN / MAX STEPS / STOP-IF contract before any script task so a run cannot loop, pollute an API, or fail silently; use when writing or repairing a script.
disable-model-invocation: true
---

# Scripting Skill — Anti-Loop Rules (Maxwell OS Edition)
<!-- 2026-04-30 · Synthesized from 4-model roundtable (Gemini, Kimi, Grok, DeepSeek) -->
<!-- Apply to all Zed agent script tasks. Prevents infinite loops, API pollution, and silent failure. -->

---

## Done condition format (required before ANY script task)

State this block out loud before starting work:

```
DONE WHEN: [binary condition — observable, measurable]
MAX STEPS: [N — default 10, max 50]
STOP IF:   [error state that means escalate, not retry]
IN SCOPE:  [exact list of what this run does]
OUT OF SCOPE: [explicit list of what this run does NOT do]
```

No work begins until all five lines are written. No exceptions.

---

## Step counting

- Each script task has N named steps defined upfront.
- After completing each step: `print(f"Step {N} complete: {description}")`
- After step N: **stop**. Do not invent step N+1.
- If a new step is discovered mid-run: stop, report it, wait for instruction.

---

## Retry logic

- Max 3 retries on any single operation.
- After 3 failures: `print("FATAL: {operation} failed after 3 retries — {error}")` then `exit(1)`.
- **Never use `while True`** without an explicit `break` condition.
- **Never loop on an error** — a loop that fails once will fail again.

---

## API backoff (Anytype-specific B-laws)

| Situation | Wait | Rule |
|---|---|---|
| Between body PATCH and properties PATCH | 1.2s | B7 |
| Between any two consecutive API calls | 0.3s | B22 |
| On HTTP 500 (server error) | Retry once after 3s, then STOP | B7 |
| On HTTP 429 (rate limit) | Exponential: 1.2s → 2.4s → 4.8s, then STOP | B22 |
| On HTTP 401 (auth failure) | STOP immediately — token may have rotated | B174 |
| On HTTP 400 (bad request) | STOP immediately — log the request body | B201 |

**Exponential backoff rule:** `wait = base * (2 ** attempt)` where `base = 1.2`, `attempt` = 0, 1, 2.

---

## Checkpointing (required when MAX STEPS > 5)

After every successful PATCH, append to `{script_name}.checkpoint.json`:
```json
{"oid": "...", "step": "body|props", "status": "ok", "ts": "2026-04-30T..."}
```

On restart:
1. Read checkpoint file if it exists.
2. Skip any OID where both `"body"` and `"props"` steps have `"status": "ok"`.
3. Resume from the first incomplete OID.

Delete checkpoint file only after `--all` run completes with zero failures.

**For single-object scripts (`--test "discipline"`):** No checkpointing needed.

---

## Scope fence enforcement

Before starting any work block, state:

```
IN SCOPE:    {exact list — e.g., "patch body for 24 Unit MOCs"}
OUT OF SCOPE: {explicit list — e.g., "re-patch foundation_blocks, modify moc-registry.json, create new objects"}
```

If mid-run a new operation is discovered (e.g., "should also fix X"):
1. **Do not add it to the current run.**
2. Print: `SCOPE FENCE: {new operation} detected — deferring to next run.`
3. Log it in the session report.

---

## Zero-inference law (B147-H, applied to scripting)

- Never resolve an object ID from a title. IDs must come from `moc-registry.json`, the export, or a prior `GET` call.
- If an OID is missing: print `MISSING OID: {discipline}` and **skip that MOC** — do not attempt title-based lookup.
- Never assume a property key. Read it from the export or GROUND-TRUTH.md.
- If a property key is absent from the reference: **stop and report**.

---

## Session report (always print before exit)

```
=== Session Report ===
[PASS] body_patch typography_moc (bafyrei...)
[PASS] props_patch typography_moc (bafyrei...)
[FAIL] body_patch visual_rhetoric_moc — HTTP 500 after 3 retries
[SKIP] props_patch visual_rhetoric_moc — body_patch failed
[PASS] body_patch color_theory_moc ...
...
Total: {N} passed · {M} failed · {K} skipped
```

---

## max-steps parameter

```bash
python3 script.py --dry-run              # Always run first
python3 script.py --test "typography"    # Single MOC
python3 script.py --all                  # Full batch
python3 script.py --all --max-steps 50   # Override (hard ceiling: 50)
```

- Default: `MAX_STEPS = 10`
- Hard ceiling: `MAX_STEPS = 50` (enforced in script — cannot be overridden via CLI)
- Step count is per-object, not per-run (each MOC has its own step count)

---

## B-law quick reference (for scripting context)

| Law | Rule |
|---|---|
| B5 | Body PATCH uses `{"markdown": text}` key |
| B7 | Body + properties must be separate PATCH calls. 1.2s between. |
| B22 | Minimum 0.3s between any two API calls |
| B33 | Deduplicate OIDs before any PATCH (`list(dict.fromkeys(ids))`) |
| B174 | Token is in env var `USER_TOKEN`, never hardcoded |
| B194 | Properties as array: `[{"key": ..., "select": ...}]` |
| B201 | Select field values must be OIDs, not display names |
| B202 | `objects` PATCH appends to existing list — do not re-patch if already set |

---

## What good looks like (done condition for this rules file)

A script session is clean when:
- `--dry-run` runs without error and prints expected output for ≥3 objects
- `--test "discipline"` patches one MOC, a `GET` call verifies the result
- `--all` produces a session report with zero `[FAIL]` lines
- No checkpoint file left behind after successful run
