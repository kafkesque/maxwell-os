# HANDOFF 2026-10-31 — THE LOCAL SEAT IS SERVABLE AGAIN, AND HERE IS WHY IT WAS NOT

Commit `cc26f67` (BUG-1158, HIGH, FIXED). Read `governance/buglog.md#BUG-1158` for the full receipt set; this
page is the orientation, not the evidence.

## 1. What was wrong (arithmetic, not flakiness)

The local session `20261031_6` answered eleven turns in 1.49–32.85 s, then failed twice with
`Failed to read response body: error decoding response body`. The engine log shows a **cold prefill** killed by a
**transport wall**:

- `22:25:24` `TTL expired … (idle 301s > ttl 300s)` → the model unloaded and the KV/prefix cache with it.
- `23:37:31` the next turn had to prefill `suffix=37265` of a 45,969-token prompt, only 8,704 cached.
- `23:39:25` the client cancelled at 114 s; `Prefill interrupted at 26112/37265 tokens`.

**26,112 tokens in 114.8 s = 227.4 tok/s.** So the coldest prompt a 120 s wall can ever serve is 27,288 tokens,
while the ratified window is 32,768 (144.1 s to prefill). The compaction that would have shrunk the session is
itself a full cold prefill, so it was cancelled by the same wall — and a failed compaction does not stop the turn,
so the session grew to 45,969 and could never recover. One transient failure became permanent.

## 2. What changed (two numbers, both now railed)

| value | was | now | declared at | live home |
|---|---|---|---|---|
| engine idle TTL | 300 s | **3600 s** | `config/engine.yaml#engine.idle_timeout_seconds` | `~/.omlx/settings.json#idle_timeout.idle_timeout_seconds` |
| harness request timeout | 120 s | **180 s** | `config/agent_surface.yaml#adapter.provider_bindings.goose.request_timeout_seconds` | `~/.config/goose/custom_providers/maxwell_omlx.json#timeout_seconds` |

Both are rows in `config/agent_context.yaml#home_facts`, read back by `scripts/check_harness_homes.py`:
`7 declared fact(s) | bound 7 | conflicting 0`. A launcher default, a reinstall or a settings reset is now a
CONFLICT reading rather than a session that silently cannot answer.

The TTL was applied through the engine's own API (`POST /admin/api/global-settings` → `runtime_applied`), never a
hand edit (D-3034). The timeout is read at provider construction, so **a NEW session is required** to pick up 180 s.

## 3. The first thing to do in a new local session

```
just health-boot
```
Expect rc 0 with `1 fault(s)` — the recorded red is `verify_handoffs` (`config/decisions.yaml` is `append_only`
and was re-rendered in place), still blocked behind T-221. Any other count means the tree moved; measure with
`just health-full` before believing it.

## 4. Next steps, in consequential order

1. **T-221 — split `scripts/recompute_decision_summary.py`** (125,592 bytes; the R5 deep cap is 100,000 chars, so no
   commit touching it is possible). Structural surgery: `grep -n '^def \|^class '` for the map, move contiguous
   line ranges with a script, mint family ≈ lines 1356–1900 into `scripts/lib/registry_writer.py`, carrying the
   `document_style()['yaml_width']` fix (mint renders at 110; declared 200). Then the R5 review on
   `gpt-oss-20b-MXFP4-Q8`. This unblocks the LAST ladder fault.
2. **The one decision that unblocks `verify_handoffs`** — "a reflow of an `append_only` registry is a NAMED rewrite,
   and its receipt is re-cut in the same act" — then
   `python3 scripts/lib/handoff.py --rebaseline decisions_registry --because <that D> --commit <sha> --apply`.
3. **`config/escalation_policy.yaml`** — the 90 % orchestration. Five tripwires, DEFAULT-DENY, mandatory receipt
   `{trigger, class, local-attempt digest, outcome}`. T1 WINDOW, T2 BILL, T3 VERIFICATION, T4 BUDGET are already
   instrumented; T5 UNCERTAINTY (k=5 semantic disagreement) lands only after the receipt corpus exists. The research
   and the four refusals are in this session's record; do not re-derive them.
4. **The window has TWO homes** (hidden conflict, unmeasured consequence): the provider declares
   `context_limit: 131072` for gpt-oss while the ratified window is 32,768, and a failed compaction does not stop
   the turn — so the harness can and did grow to 45,969 against a declaration that says 32,768. Until one home owns
   the window, "the binding is 32,768" is a belief, not a limit.
5. **C-42 is no longer owner-gated for this model**: 227.4 tok/s at 45,969 tokens gives 115.3 s at the 26,214-token
   working set — misses `agent_loop` 60 s, meets `agent_loop_patient` 120 s by 4.7 s. 4.7 s is not a seat, so the
   planner question is now about MARGIN. The 29 GB bench (`measure_prefill.py --model Qwen3.6-35B-A3B-6bit
   --tokens 26214`) is still the only way to price the alternative, and it is still owner-gated (it evicts the
   resident model, BUG-950).
