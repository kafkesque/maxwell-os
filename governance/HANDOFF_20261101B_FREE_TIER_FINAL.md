# HANDOFF 2026-11-01B — free tiers finalised, three $0 routes live, one instrument defect fixed

**Read first:** `governance/FREE_TIER_FINAL_RECOMMENDATION_20261101.md` (the quota matrix + role assignment),
then `governance/FREE_TIER_CENSUS_20261101.md` (the original census and its two-pass correction).
Machine-readable homes: `config/escalation_policy.yaml#free_cloud_ladder`, `#free_quota`, `#role_assignment`,
`#free_tier_census`.

---

## 1. THE STATE IN ONE LINE

**Three independent $0 tool-calling routes are live at once (Groq 0.36 s, NVIDIA 2.56 s, Z.AI 2.92 s), Groq is the
fastest tool-calling route measured anywhere on this machine (0.16 s median), the paid balance is 10.05 USD after
the owner's 9.75 top-up, and no free tier needs to be — or may be — used for anything proprietary.**

---

## 2. WHAT CHANGED THIS SITTING (and the reading behind each)

| change | reading |
|---|---|
| **Groq keyed and adopted as ladder rung `F0_groq_free`** | `gpt-oss-20b` 3/3 **0.16 s**, `qwen3.8-27b` 3/3 **0.24 s**, `gpt-oss-120b` 3/3 **0.53 s**; headers `limit-requests=1000`, `limit-tokens=8000`; vendor table 30 RPM / 1 K RPD / 8 K TPM / 200 K TPD per model per org |
| **OpenRouter keyed and classified WATCH (not a rung)** | 14 `:free` ids, **7 answered**, **4 upstream-429/503 on the first ask**, `cost: 0` confirmed; its frontier free ids are **the same referents** F0/F1 already reach |
| **Alibaba keyed and classified OWNER-OWED** | **403 `Model.AccessDenied` on all 16 ids** with and without UA (Singapore); Beijing 401 `invalid_api_key` → key valid, **account not activated** |
| **BUG-1175 opened and FIXED** | Groq answered **403 `error code: 1010`** with no `User-Agent` and **200 + full catalogue** with one → four LIVE routes read as AUTH |
| **BUG-1175 SECOND SITE found and fixed** | the first patch fixed only the probe; `fetch_catalogue()` still sent no UA, so a run printed `groq catalogue http=403 ids=0` **and still exited 0** — the census's central question silently disabled. Both requests now go through `headers_for()`; verified `catalogue http=200 ids=11`; R5 re-APPROVE `6a1d87949be18c2a` |
| **`probe.user_agent` declared for both instruments** | controls **20/20 → 23/23** (`cloud_route_health`) and **16/16** (`free_tier_census`); R5 APPROVE `b92582099b0b4780`, `46ed49fa2a044abb` |
| **`free_quota` + `role_assignment` declared in config** | the quota matrix and the 7 seats, machine-readable, so the ranking is not re-litigated in prose |
| **balance re-recorded: 10.05 USD** | `RECORDED … balance 10.05 USD`, top-up 9.75 USD (a top-up is reported, never subtracted) |
| **census capability exclusion extended** | Groq's catalogue is 7/11 ASR/TTS/classifier ids — the exclusion now **names** those families, still capability-shaped |

---

## 3. HOW TO START THE NEXT SESSION (pick ONE, in this order of preference)

### ① SOVEREIGN DEFAULT — every repo task (recommended)
```bash
cd "/Users/barn/Library/CloudStorage/Dropbox/claude projects/maxwell os 2.0"
bash pipeline/omlx_engine_guard.sh                  # expect: "single-source preserved" (rc 0)
just health-boot                                    # expect: rc 0 (a RECORDED red is rc 1, also fine; rc 2 is FATAL)
goose session --provider maxwell_omlx --model Qwen3.6-35B-A3B-oQ4e-mtp
```
- **Expected banner:** `● new session · maxwell_omlx …` · **cost 0, sovereign.**
- **If it names `custom_deepseek`:** the flag did not take — exit and re-run. That session bills.
- **Never** resume an old session id to "save context": a resumed session keeps its **birth** provider (BUG-1174).

### ② FREE — only if the work is non-proprietary
```bash
python3 scripts/cloud_route_health.py --probe        # expect: VERDICT free tier LIVE (F0_groq_free)
goose session --provider nvidia --model nvidia/nemotron-3-ultra-550b-a55b
```
- **Why NVIDIA and not Groq for a host:** Groq's **8 K TPM** cannot hold a working context. Groq is a
  **delegate/sub-step** engine, never a session host.
- **If the probe says `VERDICT no free tier answered`:** do not force it — start LOCAL instead.
- **A free host still may not read the repo.** Use it for a question with the material pasted in, nothing else.

### ③ PAID — deliberate, and only for the three cloud-eligible classes
```bash
python3 scripts/cloud_balance.py --check             # expect: spendable 10.05 USD BOUND BY balance
goose session --provider custom_deepseek --model deepseek-v4-pro
```

### Free delegation from ANY session (sovereignty-safe shape)
```python
delegate(provider="groq", model="openai/gpt-oss-20b",
         extensions=[],          # ← NO filesystem / developer / shell / analyze (BUG-1172)
         max_turns=2,            # ← 2, not 1: with 1 the child answers and is then reported "max turns reached"
         instructions="<the QUESTION, with the material INLINED — the child can see nothing else>")
```
**Measured cost of that shape:** 1 call, ~16 K tokens, **$0.0**. The dollars are zero; the **tokens are not** — a
free delegate is a bounded sub-step, never a conversation.

---

## 4. RE-PROOF ANY ROUTE AT ANY TIME

```bash
python3 scripts/cloud_route_health.py --probe                 # the ladder: which rung is live now
python3 scripts/cloud_route_health.py --probe --record        # + a receipt row
python3 scripts/free_tier_census.py --probe --record          # the full census: every id on every keyed account
python3 scripts/cloud_route_health.py --selftest              # expect 23/23
python3 scripts/free_tier_census.py --selftest                # expect 16/16
python3 scripts/cloud_balance.py --check                      # the only authoritative spend reading
```
**A route reading is a SAMPLE, not a PROPERTY.** Measured 2026-11-01: three ids changed STATE between two passes an
hour apart. Re-probe before relying on a negative — and before quoting one.

---

## 5. OPEN ITEMS, IN CONSEQUENTIAL ORDER

1. **BUG-1174 (HIGH, OPEN) — the session-birth preflight.** *The highest-leverage item left.* State provider +
   `cost_usd_per_m` + binding spendable + the class the sitting expects, before the first turn. $21.39 over four
   days on one session is a **birth** choice, not a model choice. *(Live receipt this sitting: session
   `20261029_1`, 5,613 calls / 472.7 M input / $21.39; a new session `20261101_17` was created and left with 0
   turns.)*
2. **BUG-1172 (HIGH, OPEN) — `scripts/check_free_tier_delegate.py`.** Refuse a delegation whose provider is free
   (`cost_usd_per_m == 0`) **AND** whose extension set intersects the repo-reading set. Until it exists,
   `extensions: []` is a **hand rule** and every free delegation is an unrecorded export surface.
3. **BUG-1171 (HIGH, OPEN)** — per-session burn-rate preflight over `usage_ledger` projected against `spendable`.
4. **Alibaba activation (OWNER step, §10② of the recommendation)** — the largest free bucket (16 M tokens/90
   days) is locked behind one console step; **enable "Free Quota Only" first** or $0 is not guaranteed.
5. **BUG-1169 / BUG-1165** — the configured-vs-ladder join (3 of 6 cloud provider ids point at a dead/empty
   account) and a per-provider `GOOSE_THINKING_EFFORT` home.
6. Housekeeping: move the `temp/` receipts into `governance/` (`temp/probe_free_routes_20261101b.py`,
   `temp/free_route_stability_20261101c.py`, `temp/reprobe_with_user_agent.py`, `temp/store_free_tier_keys.py`,
   `temp/free_provider_scan.py`, `temp/append_buglog_1175.py`).
7. Mint this sitting's ratification as a registered decision id in `config/decisions.yaml`.

---

## 6. WHAT NOT TO DO

- **Do not send repo content to any free tier.** Not "just the config", not "just the schema" — the proof that
  this is real is BUG-1172: a probe read `config/escalation_policy.yaml` and sent it to NVIDIA.
- **Do not trim a prompt to fit Groq's 8 K TPM.** A truncated prompt is a wrong answer presented as a right one.
  Send it to NVIDIA instead.
- **Do not treat a 429 as a dead route** without reading the body: Z.AI `1113` is a wallet, `1305` is contention.
- **Do not believe a provider is dead when every id refuses in under 100 ms** — suspect our own request first
  (BUG-1175: a missing `User-Agent` made Groq look like an auth failure on all four ids).
- **Do not plan against a weekly or monthly free quota.** No provider here offers one; the absences are declared
  in `config/escalation_policy.yaml#free_quota` so nobody invents a number.
- **Do not claim a free tier is "better" on our work.** What is measured is tool-loop latency and success rate.
  Quality on our fixtures is unmeasurable there **by construction**.
