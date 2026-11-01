# HANDOFF — 2026-11-01 · the free-first cloud ladder, and the session that is the bill

**Read this before starting a new session.** It exists because a running session cannot change the provider it was
born with (measured harness fact, 2026-10-17), so the only way to move the work onto a $0 route is a NEW session
carrying a fresh, small context — which needs this file to exist first.

---

## 1. State of the tree

- Commit **`2facb45`** — "free-first cloud ladder: two $0 frontier routes measured, and the spend gate stops
  overstating capacity 135x". All rails green at commit.
- `config/escalation_policy.yaml#free_cloud_ladder` — the ratified routing contract now has a **ladder**:
  **F1 `nvidia`** → **F2 `zai`** → **F3 paid `deepseek-flash` / `deepseek-v4-pro`**.
- `scripts/cloud_route_health.py` — the instrument that resolves the ladder (12/12 controls, R5 APPROVE
  `577480c9f8593c65`). `--probe --record` appends to `governance/cloud_route_health.jsonl`.
- `scripts/cloud_balance.py` — fixed (BUG-1168, R5 APPROVE `7850a5c8d4f25d51`, 21/21 controls): it now prints
  `ceiling rem`, `balance`, and **`spendable = min(...)` with the binding quantity NAMED**.
- `governance/CLOUD_ROUTE_MARKET_20261101.md` — the classified census (ADOPT/ADAPT/WATCH/SKIP, each with its reason,
  plus the recorded taxonomy trap).
- Bug register re-derived: **OPEN 281 / CLOSED 732 of 1013, DIVERGENT 0**; `check_bug_status` = ok.

## 2. What was MEASURED today (not quoted)

| Route | Cost | Tool call | Latency | Rate |
|---|---|---|---|---|
| F1 `nvidia/nemotron-3-ultra-550b-a55b` | **$0** | ✅ | 1.96–6.49 s | **6/6** |
| F2 `glm-4.7-flash` (Z.AI) | **$0** | ✅ | 4.3–38.8 s | 2/6 (429 ×4) |
| F2 `glm-4.5-flash` (in-tier fallback) | **$0** | ✅ | 4.2–25.3 s | 4/4 |
| F3 `deepseek-flash` | 0.15 / 0.60 per M | ✅ | 1.05 s | 1/1 |
| Moonshot / HuggingFace | — | — | balance 0 / HTTP 402 | **DEAD** |

**Switching is PROVEN at session level, not just HTTP:** `goose run --no-profile --provider nvidia --model
nvidia/nemotron-3-ultra-550b-a55b --max-turns 1 -t "Reply with exactly: FREE_ROUTE_OK"` → session `20261101_11`
answered `FREE_ROUTE_OK`; the same with `--provider zai --model glm-4.7-flash` → session `20261101_12`. Both logged
`cost 0.0` in `usage_ledger`. The `enabled: false` flag on those providers does not block `--provider`.

## 3. THE FINDING THAT CHANGES THE NEXT STEP — the session is the bill

`usage_ledger` for the 24 h to 2026-11-01T12:22Z, session `20261029_1` (the long-running sitting):

| model | calls | input tokens | cached | cache % | paid |
|---|---|---|---|---|---|
| deepseek-flash | 1,618 | 173,839,145 | 170,171,008 | **97.9 %** | $2.0779 |
| deepseek-v4-pro | 519 | 32,582,631 | 31,164,672 | 95.6 % | $2.8515 |
| **total** | **2,137** | **206.4 M** | — | — | **$4.93** |

**Uncached, the same day would have cost ≈ $49.8 — the entire monthly ceiling, in one session, in one day.** The
97.9 % cache hit is the only reason the ceiling survives. Cache discipline is not an optimisation here; it is the
control that keeps the account alive (`pricing.cost_levers.stable_prefix`, measured 50x hit-vs-miss on flash).

**Burn rate now: ~0.15 USD/hour** (measured between two ledger readings: 0.06 USD over 23.7 min). Balance was
**0.31 USD** → roughly **two hours** of this session remain. That is the real deadline, not the 50.00 ceiling, and
the reason this handoff exists.

## 4. The next session — start it at $0 (noob-proof)

1. Open a terminal in the repo and run:
   ```
   cd "/Users/barn/Library/CloudStorage/Dropbox/claude projects/maxwell os 2.0"
   python3 scripts/cloud_route_health.py --probe
   ```
   Expected: `F1_nvidia_nim ... LIVE via nvidia/nemotron-3-ultra-550b-a55b`, then
   `VERDICT free tier LIVE (F1_nvidia_nim)`. If it prints `VERDICT no free tier answered`, STOP and read §6.

2. Start the session on the free rung:
   ```
   goose session --provider nvidia --model nvidia/nemotron-3-ultra-550b-a55b
   ```
   Expected: the banner reads `● new session · nvidia nvidia/nemotron-3-ultra-550b-a55b`.
   **If it reads `custom_deepseek`, the flag was not honoured** — exit and re-run the exact command above; do not
   continue, because that session will bill.

3. Or, for the highest-fidelity option with zero cost and no retention risk, start on the LOCAL brain:
   ```
   goose session --provider maxwell_omlx --model Qwen3.6-35B-A3B-oQ4e-mtp
   ```
   Expected banner: `● new session · maxwell_omlx Qwen3.6-35B-A3B-oQ4e-mtp`. Slower per turn, but sovereign (C3)
   and free.

4. First instruction to give the new session: *"Read governance/HANDOFF_20261101_FREE_ROUTES.md and
   governance/CLOUD_ROUTE_MARKET_20261101.md, then continue with the next critical step."*

## 5. Sovereignty note the new session must not lose

A free tier may carry **only non-proprietary material** (`free_cloud_ladder.sovereignty_rule`). Repo content, owner
data, secrets and full context dumps go LOCAL or PAID. This handoff is repo content: do not paste it into a free
tier's prompt wholesale — sum the task, not the tree.

## 6. If no free rung answers

1. `python3 scripts/cloud_balance.py --check` → read `spendable` and `BOUND BY`.
2. If `spendable` is under ~0.05: cloud is finished until a top-up — https://platform.deepseek.com/top_up, then
   `python3 scripts/cloud_balance.py --record && python3 scripts/cloud_balance.py --check`
   (expected: `topped up` rises by the amount; if it shows `0.0000`, payment has not settled — wait 2 min and repeat).
3. Stay LOCAL in the meantime. Local is not a degraded mode for execution, classification, code gen or review — it is
   the declared home for all of them.

## 7. Open, in consequential order

1. **BUG-1171 (HIGH, OPEN)** — nothing surfaces a session's own burn rate; the ceiling is a monthly balance delta,
   so it notices after the money is gone. Next instrument: a per-session cost preflight on the escalation path.
2. **BUG-1170 (MED, OPEN)** — the free-tier sovereignty rule is declared, unenforced.
3. **BUG-1169 (MED, OPEN)** — `configured: true` does not resolve for 3 of 6 cloud providers.
4. **BUG-1165 (MED, OPEN)** — `GOOSE_THINKING_EFFORT` is harness-global, so a "cheap" escalation runs at effort high.
5. **BUG-950 Mechanism B** — the deliberate >120 s receipt is still owed (one accidental one exists).
6. Owner top-up decision; Alibaba `qwen3.7-flash` (0.03/0.13, 5x under deepseek-flash) is the cheapest paid fallback
   measured if a paid rung is ever wanted again.
