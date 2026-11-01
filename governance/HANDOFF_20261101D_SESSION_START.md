# HANDOFF 20261101D — START HERE (GUI session, no terminal)

**Written** 2026-11-01 17:20 · supersedes the *procedure* in `HANDOFF_20261101C_FREE_TIER_SAFETY.md`
(C's analysis stays valid and is still the reference for BUG-1176 and the alignment audit A1–A8)
· **HEAD** `05c680d9` + this sitting's final commit · **worktree clean** · **all rails green**

---

## 0. THE ONE-LINE ANSWER TO "WHAT DO I DO?"

Open a **new goose session in the GUI** on `maxwell_omlx / Qwen3.6-35B-A3B-oQ4e-mtp`, paste this file's
§2 into the first message, and continue. **No terminal. No restart. No engine start.** All five prerequisites
were measured green at 17:16 (see §1).

---

## 1. GUI readiness — MEASURED, not assumed (17:16)

| prerequisite | reading | verdict |
|---|---|---|
| local engine answers | `GET /health` → **200**, `status: healthy`, `default_model: Qwen3.6-35B-A3B-oQ4e-mtp` | PASS |
| the session model is served | `GET /v1/models` (with key) → **14 models**, `Qwen3.6-35B-A3B-oQ4e-mtp` **present** | PASS |
| engine self-heals with no terminal | LaunchAgent `com.maxwell.omlx-engine` **loaded**, `RunAtLoad true`, `StartInterval 300` | PASS |
| the GUI inherits the API key | LaunchAgent `com.maxwell.omlx-api-key` runs `launchctl setenv OMLX_API_KEY …` as an ENV variable - **that is why `launchctl getenv` carries it** | PASS |
| goose defaults to the local host | `~/.config/goose/config.yaml` → `active_provider: maxwell_omlx` | PASS |

**`GUI-READY: YES — no terminal needed.`**

Why the terminal block existed at all, and why it is now withdrawn: it was written defensively *before* those
five readings existed. The one that would genuinely have broken a GUI session is **#4** — a key exported only
from `~/.zshrc` is invisible to an app launched from Finder/Spotlight. It is not from `.zshrc` alone: launchd
carries it. That is the whole difference between "GUI works" and "GUI silently 401s", so it is now recorded.

**Terminal is needed only if #1 or #2 ever fails**, and then one line is enough: `bash pipeline/omlx_engine_guard.sh`.

**Do I have to restart goose?** No. goose is not a daemon holding a stale config: every session reads config at
birth. What a session is BORN with cannot change afterwards (BUG-1174: provider, extension surface and the
secrets snapshot are fixed at creation), so the correct act is always **a NEW session**, never a restart and
never resuming `20261029_1`.

---

## 2. PASTE THIS AS THE FIRST MESSAGE OF THE NEW SESSION

> Continue Maxwell OS from `governance/HANDOFF_20261101D_SESSION_START.md`. Read it, plus
> `governance/HANDOFF_20261101C_FREE_TIER_SAFETY.md` §4–§7, then run `just health-boot` and `just route-check`
> and report both verdicts before doing anything else.
>
> Standing constraints: C1 `$0` marginal (local generation), C3 sovereignty **first** (proprietary material
> never reaches a free tier), R5 generator ≠ verifier with the LOCAL `gpt-oss-20b-MXFP4-Q8` reviewer, C12 config
> first, and the `$50/month` ceiling with `D-3101` (never let a gate go permanently red).
>
> Next task in order: **BUG-1176** — find the harness switch that stops the project loader being injected into a
> subagent's system prompt, declare it config-first, then re-run the canary (the exact question is in §5 of C)
> until it answers `NONE`. Free delegation stays REFUSED until then. After that: BUG-1174 (session-birth
> preflight), BUG-1171 (burn-rate preflight), then A1/A3/A5.

---

## 3. HOW THE HYBRID ACTUALLY WORKS (the question you asked twice — answered plainly)

**A provider is a model endpoint and cannot call another provider.** Only the **session** orchestrates. So
"maxwell_omlx coordinates local + free + paid" is true in exactly this sense:

| what | true? | evidence |
|---|---|---|
| the local host IS the orchestrator (reads the repo, edits files, issues delegate calls) | **YES** | it is the session |
| it can delegate to a **free** tier | **mechanism works, currently REFUSED** | `nvidia` children measured `$0.0` (sessions `_19/_20/_21/_22`); refused now by `check_free_tier_delegate.py` because of BUG-1176 |
| it can ask **paid DeepSeek** | **ALLOWED and cheap** | gate returns rc 0 for `custom_deepseek`; a bounded question costs cents |
| DeepSeek silently supervises every turn | **NO — that mechanism does not exist** | DeepSeek speaks only when invoked: a session born on it, a `delegate` to it, or rung `F3_paid_deepseek` |
| the pipeline calls cloud models | **NO** | generation is local (C1); the ladder is a probe, not a router |

**The bill follows the HOST, not the children.** Measured: `5,719` paid calls / `$21.5126` lifetime; host turns
were ~99% of it; every free child cost `$0.0`. Local host = same orchestration at `$0`; DeepSeek as *arbiter*
= keep the intelligence, drop the hourly burn. That is the shape of the hybrid.

---

## 4. SEAT ASSIGNMENT + FALLBACK OPTIMISATION (as built and enforced)

Run `python3 scripts/route_seat.py --seat <role>` for any of these.

| seat | primary | speed | quota | quality evidence |
|---|---|---|---|---|
| session_host | LOCAL Qwen3.6-35B-A3B | resident | — | judged by the rails, not a benchmark |
| fast_substep | groq `gpt-oss-20b` | **0.16 s** | 1,000 req + 200K tok **per model/day** | success 3/3 |
| deep_analysis | nvidia `nemotron-3-ultra-550b` | **7.57 s**, 1M ctx | unpublished, finite credits | success 3/3 |
| long_context | — | — | — | **UNAVAILABLE** (declared, §6) |
| r5_review | LOCAL `gpt-oss-20b-MXFP4-Q8` | local | — | **acc 0.9167, false_approve 0.0000** |
| summarisation | groq `gpt-oss-20b` | 0.16 s | shared with fast_substep | success 3/3 |
| probe_measurement | LOCAL only | — | — | BUG-1173/1175 |

Six rules order the chain — sovereignty filter first, advance only on a **breaker** (never on "felt slow"),
separate quota buckets count as real depth (Groq is per-model, so 3 ids = **3,000 req / 600,000 tok/day**), a
capability wall (8K TPM) sends the prompt **elsewhere rather than trimming it**, latency ordering minimises
compounded hops, and the LOCAL floor is last and always executable.

**Honest scoring.** Speed and tool-success are **measured**. Quality on *your* corpus is **not measurable on a
free tier by construction** — measuring it means shipping your fixtures, which C3 forbids. The one measured
quality seat is R5, because the repo carries a labelled benchmark for it.

---

## 5. PARALLELISM — allowed, bounded, and never at the cost of drift

Declared config-first in `config/escalation_policy.yaml → parallel_protocol`. The governing idea: **parallelism
is bounded by dependency and file ownership, never by how many delegates fit at once.**

| rule | what it forbids |
|---|---|
| **P1 barrier before fan-out** | a wave where one delegate consumes another's output — that is two waves |
| **P2 one writer per file** | two delegates touching one file; shared files (registers, config, buglog, session plan) are written by the **parent alone** |
| **P3 memory gate** | widening a local fan-out without reading `/health`. Measured 17:16: 37.4 GB of 58.6 GB ceiling, **21.1 GB headroom**, host 25.5 GB free — so 2–3 local children is the honest ceiling |
| **P4 free fan-out is quota-bound** | parallel free children: **cap 0 while the canary is unclean**, cap 1 after. 8,000 TPM is per model per org, so 3 parallel children near the cap breach it — a wider wave changes provider, never trims the prompt |
| **P5 verification stays serial** | parallel *approval*. Generation may fan out; the R5 verdict is one reviewer per file, and the commit rails run once on the staged set |
| **P6 declare before you detach** | an undeclared detached run. `scripts/delegate_journal.py start/end` is the record; an artifact claimed but never left is a NAMED fault (D-3036) |

**Where parallelism actually buys speed today:** read-only research/measurement waves (cap 3), and write waves on
**disjoint files** (cap 2). Where it does not: anything free (refused), anything sharing a file, and verification.

---

## 6. PERIODIC AUDIT — "keep the subagents centred"

Declared in `config/escalation_policy.yaml → audit_cadence`. Four tiers, cheapest first:

| tier | who | when | enforced by |
|---|---|---|---|
| **A0** | LOCAL `gpt-oss-20b-MXFP4-Q8` | every file before commit | `check_r5_verdicts.py --staged` (already a rail) |
| **A1** | LOCAL reviewer | every **5 delegate runs** | `delegate_journal.py status` + claimed-vs-left artifacts |
| **A2** | **PAID `custom_deepseek`** | **class-triggered**: a routing/decision change, a sitting over **$1.00**, or every **10 commits** | a bounded QUESTION with material inlined — never a host session |
| **A3** | tripwire | a delegate needs >1 rework, or a local APPROVE is later found wrong | escalate that CLASS to A2 until two consecutive clean audits, recorded with its reason (D-3038) |

The point of A2 is to review the **shape** of the work — are the seats still honoured, did a rail get weakened,
is anything drifting to slop — not to re-read every file. That is how DeepSeek keeps everything centred at
cents instead of dollars.

---

## 7. ULTIMATE RECOMMENDATION (reliability · futureproof · drift-proof)

**Adopt: sovereign host + bounded parallel fan-out + serial local verification + class-triggered paid audit.**
Not "DeepSeek as host", not "free tiers everywhere".

Why this is the most reliable: **reliability comes from the verifier, not the host's IQ.** The only measured gate
passer in this repo is LOCAL `gpt-oss-20b-MXFP4-Q8` (`0.9167 / +0.4167 / 0.0000`); gemma-4-E4B was measured and
**refused** (`0.1250`). A stronger host does not fix a weak verifier — it just makes the slop more fluent.

Why it is futureproof: every seat is a **declared cell** in one YAML, behind a protocol (C21/C25), so replacing a
model is a config edit plus a receipt — not a rewrite. Nothing in this design names a vendor in code.

Why it is drift-proof: five independent brakes — generator ≠ verifier (R5), the canary gate on any $0 route
(BUG-1176), `route-check` proving every seat's link exists, the commit rails, and A2's periodic outside look.
Drift needs all five to fail at once.

**What to refuse, with the reason:** DeepSeek as host (a `$1.35`/hour birth choice, not a model choice);
free `delegate` before the canary reads `NONE` (it ships the loader — measured); parallel writers (conflict);
parallel free calls (TPM wall, multiplied export); and any rail weakened to make a gate go green (D-3273).

---

## 8. WHAT IS NOT READY — the honest gap list

| gap | state | becomes ready when |
|---|---|---|
| free delegation (groq / nvidia / zai) | **REFUSED** by the gate | the canary answers `NONE` (BUG-1176) |
| `long_context` seat | **declared unavailable** under `role_assignment.unavailable` | canary clean, or openrouter declared+censused, or an activated 1M route |
| openrouter | no goose provider entry, uncensused → `UNKNOWN` | declared **and** censused; note its upstreams may train |
| Alibaba | `403 Model.AccessDenied` — account unactivated | owner completes the console activation |
| `config/model_roles.yaml` | still zero readers (BUG-1148) | a consumer lands, or it is retired |
| 3 supersession notes | report-only | your decision (D-3075→3074, D-3087→3048, D-3261→3146) |
| BUG-1174 / BUG-1171 | OPEN | the birth preflight and the burn-rate preflight |

---

## 9. FIRST FIVE ACTIONS IN THE NEW SESSION

1. `just health-boot` → expect a **recorded** verdict; rc 0 green, rc 1 = a known red printed in full, rc 2 = stale, run `just health-full`.
2. `just route-check` → expect **`VERDICT role table executable: 6/7 seats`**, rc 0.
3. `just free-delegate-gate groq` → expect **rc 1 REFUSED**. If it returns 0, the canary was recorded — read it before trusting it.
4. Read §4 of `HANDOFF_20261101C` before touching `config/escalation_policy.yaml`.
5. Start **BUG-1176** (§2).

## 10. WHAT NOT TO DO

- Do **not** resume `20261029_1`. A resumed session keeps its birth provider (BUG-1174).
- Do **not** run a free `delegate` "just to test it" — the test *is* the export (BUG-1176).
- Do **not** ask a free child whether it leaked; a probe that names its search strings measures its own prompt.
- Do **not** hand-edit measured fields in config (D-2642), and do **not** weaken a rail to get green (D-3273).
- Do **not** delete pipeline output; use `pipeline/safe_delete.py` (R-D410).
- Do **not** treat `role_assignment` as enforcement — it is enforced only where a script reads it (`route_seat`,
  `check_free_tier_delegate`). Everything else is still a hand rule.
