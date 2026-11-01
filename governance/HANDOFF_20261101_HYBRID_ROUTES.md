# HANDOFF 2026-11-01 — hybrid routes: paid parent, free delegates, and the bound that keeps it sovereign

**Read this first if you are a NEW session.** A session cannot change the provider it was born with
(measured harness fact), so picking up this work means picking a birth provider **before** the first turn. This
file says which one and why, what was measured, and what the next critical step is.

---

## 0. The state of the tree

* Last commit on this line of work: see `git log --oneline -3`; the ladder + instruments + census are committed
  together, with `just health-boot` green and the worktree clean at handoff time.
* New this sitting: `scripts/free_tier_census.py` (+ `governance/free_tier_census.jsonl`),
  `config/escalation_policy.yaml#free_tier_census`, a corrected `scripts/cloud_route_health.py`,
  `governance/FREE_TIER_CENSUS_20261101.md`, BUG-1172 / BUG-1173 / BUG-1174.
* The ladder's F1 tier was **re-populated from measurement**: six ids that answer, and an explicit
  `catalogue_only` list of the 45 + 5 that do not.

## 1. The one-line answer

**Yes, there is a free surface worth using, it is already paid for (no new key needed), and the correct pattern is:
keep the paid provider for the three cloud-eligible classes on proprietary material, run everything that touches
the repo LOCALLY, and delegate bounded sub-steps on *public* material to a free frontier model — with the delegate
given NO repo-reading extension.**

## 2. What is proven, with the receipt beside it

| claim | receipt |
|---|---|
| A paid session can delegate to a free model at $0 | subagent `20261101_15`, `nvidia/nemotron-3-ultra-550b-a55b`, 3 calls, 17,610 tokens, `cost 0.0` in `usage_ledger` |
| The NVIDIA account is a frontier surface, not a toy | 85 ids entitled; **8** answered a valid tool call; `mistral-large-4-1t-a52b` (1 T params) and `nemotron-3-ultra-550b` (1 M ctx) among them |
| The fastest free route is fast | `nemotron-3.5-lightning-30b-a3b` **3/3, median 0.95 s** — faster than the fastest local loop measured in this repo (MiniCPM5-2B, 2.1 s) |
| A catalogue id is not an entitlement | **45 of 61** chat ids listed by `/v1/models` return `404 "not found for account"` |
| Z.AI serves free ids its catalogue omits | `glm-4.5-flash` 3/3 at 5.07 s while absent from `/models` — hence catalogue ∪ declared |
| The old ladder under-reported live routes | a transient `HTTP 500` and a 200-token probe budget made a live model read 0/3 → BUG-1173, fixed, 20/20 + 16/16 controls |
| The free tier is NOT sovereign | a free-tier delegate read `config/escalation_policy.yaml` and sent it to NVIDIA — that is **BUG-1172**, and it is why §4 has a hard bound |

## 3. How to start the next session (choose ONE, in this order)

**1 — The default: LOCAL, sovereign, $0.**

```bash
cd "/Users/barn/Library/CloudStorage/Dropbox/claude projects/maxwell os 2.0"
bash pipeline/omlx_engine_guard.sh        # makes the engine EXIST (starts nothing if it answers)
goose session --provider maxwell_omlx --model Qwen3.6-35B-A3B-oQ4e-mtp
```

Expected banner: `● new session · maxwell_omlx Qwen3.6-35B-A3B-oQ4e-mtp`.
If it names a different provider, the flag was not honoured — exit and re-run; **do not continue**, that session
will bill.

**2 — If the sitting's work is mostly NON-PROPRIETARY analysis (market research, technique comparisons, public
docs) and you want frontier capability at $0, prove the rung and then start on it:**

```bash
python3 scripts/cloud_route_health.py --probe
# expect: F1_nvidia_nim  OK  LIVE via nvidia/nemotron-3-ultra-550b-a55b
#         VERDICT free tier LIVE (F1_nvidia_nim)
goose session --provider nvidia --model nvidia/nemotron-3-ultra-550b-a55b
```

Expected banner: `● new session · nvidia nvidia/nemotron-3-ultra-550b-a55b`.
**If it prints `VERDICT no free tier answered`** — stop and start on the LOCAL route instead; do not open a paid
session to read this file. **If the banner reads `custom_deepseek`,** the flag did not take; exit and re-run.

**3 — Paid, deliberately, for a sitting whose deliverable IS proprietary strategy.** Only after
`python3 scripts/cloud_balance.py --check` shows a spendable number you accept:

```bash
python3 scripts/cloud_balance.py --check     # expect: spendable … BOUND BY: balance
goose session --provider custom_deepseek --model deepseek-v4-pro
```

A paid-born session bills **every orchestration turn** — that is BUG-1174, and it is why this option is third, not
first.

**First instruction to whichever session you start:**

> Read `governance/HANDOFF_20261101_HYBRID_ROUTES.md` and `governance/FREE_TIER_CENSUS_20261101.md`, then continue
> with the next critical step.

## 4. The hybrid recipe — and its hard bound

A delegate's provider is independent of the parent's. Use it exactly like this:

```
delegate(provider="nvidia", model="nvidia/nemotron-3.5-lightning-30b-a3b",
         extensions=[],                      # ← NO filesystem / developer / shell / analyze
         max_turns=2,                        # ← 2, not 1: see the calibration note below
         instructions="<the QUESTION, with the material INLINED in the prompt>")
```

**Calibration, measured 2026-11-01 (subagent `20261101_16`, `nemotron-3.5-lightning-30b-a3b`):** with
`max_turns=1` and no extensions the child produced a complete, correct 60-word answer and was then reported as
`failed: max turns reached` — the answer was on the last turn and the harness had no turn left to close on. Use
`max_turns=2`. The same call is the receipt for the sovereignty-safe shape: **1 call, 16,091 tokens, `cost 0.0`**.
Note what the "$0" does and does not buy: the dollars are zero, the **tokens are not** (a 60-word answer still
carries the child's whole system prompt), which is why a free delegate should be a **bounded sub-step**, never a
conversation.

**Why `extensions=[]` is not optional.** The delegate tool requires `working_dir` to sit inside the parent's working
directory, so a free-tier child granted any repo-reading extension holds an unbounded read of the repository, and
every byte it reads leaves the machine. Free tiers are assumed to **retain** and may **train** on inputs; no free
tier publishes a no-training guarantee. C3 outranks C1 — sovereignty is not tradeable for a $0 invoice. So:

* **Allowed on a free tier:** a question about material the parent pastes in — public documentation, a market
  research extract, a technique comparison, a generic second opinion on a public code idiom.
* **Never on a free tier:** repo content, owner data, secrets, a working-context dump, a review of our own code
  (R5 stays LOCAL — also because it needs determinism and a pinned model).
* **What to do when the task needs repo content:** route it LOCAL. Cost 0, sovereign, and the correct route anyway.

**If in doubt, choose LOCAL.** Nothing in this sitting showed the free tier beating a local model on a task we are
allowed to send it — it showed the free tier is *faster and larger*, on material that may leave.

## 5. Re-proving any of this (30 seconds, at any time)

```bash
python3 scripts/cloud_route_health.py --probe            # is a declared rung live right now?
python3 scripts/free_tier_census.py --probe              # is there a rung we never declared?
python3 scripts/free_tier_census.py --selftest           # 16 offline controls, no network
python3 scripts/cloud_route_health.py --selftest         # 20 offline controls, no network
python3 scripts/cloud_balance.py --check                 # what can actually be SPENT (balance binds)
```

Add `--record` to either probe to append a receipt row to its ledger. **Never** quote a route as available from a
memory of a previous run: `glm-4.7-flash` measured 6/6 one sitting and 0/3 the next.

## 6. Open items in consequential order

1. **BUG-1174 (HIGH, OPEN)** — the routing contract governs escalation, not **session birth**; 206.4 M tokens in a
   day went to the class the policy calls local. A birth preflight (provider + `cost_usd_per_m` + binding spendable
   + the class the sitting expects) is worth more than every model swap combined.
2. **BUG-1172 (HIGH, OPEN)** — build `scripts/check_free_tier_delegate.py`: refuse a delegation whose provider is
   free (`cost_usd_per_m == 0`) **and** whose extension set intersects the declared repo-reading set.
3. **BUG-1171 (HIGH, OPEN)** — the per-session burn-rate preflight over `usage_ledger`, projected against
   `spendable`, so a sitting cannot silently consume a balance.
4. **BUG-1170 (MED, OPEN)** — its enforcement shape is now specified by BUG-1172 (the same rule, the same
   mechanism: a preflight that reads the declaration, because a rule in prose is not a control).
5. **BUG-1169 (MED, OPEN)** — join goose's `configured:` flags to the ladder and report OWNER-OWED on divergence.
6. **BUG-1165 (MED, OPEN)** — `GOOSE_THINKING_EFFORT` is harness-global, so a "cheap" escalation can still run at
   the most expensive effort.
7. **Housekeeping** — the `temp/` receipts from these sittings
   (`model_route_probe_20261101.py/.json`, `free_route_stability_20261101.py`, `append_buglog_*.py`,
   `cloud_route_probe_20261101.json`, `cost_lever_probe_20261101.*`) belong in `governance/` so the evidence
   resolves in git rather than in a gitignored directory.
8. **Optional owner step** — a Groq signup (free, no card) would add a genuinely new free rung; run the census
   against it before believing its published rate limits.

## 7. What NOT to do (learned the hard way, this sitting)

* Do not send repo content to a free tier — including "just a config file, just the tier ids". That is BUG-1172.
* Do not open a paid session to read a handoff file. Read it locally; the paid session is for the three
  cloud-eligible classes.
* Do not trust a single-shot route reading: latency variance was 1.96 s → 10.79 s for one id and 13.6 s → 2.16 s
  for another. Take the median of three, or quote the worst case.
* Do not read a `REJECT`/`INSUFFICIENT` from the R5 reviewer as a finding without checking its premise — one
  refusal this sitting asserted a control was missing that was present; the productive response was to add the
  control it implied (the negative case) rather than to argue.
