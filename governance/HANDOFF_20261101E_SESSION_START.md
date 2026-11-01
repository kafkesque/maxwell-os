# HANDOFF 20261101E — START HERE (the LOCAL brain has been audited; here is what it delivered, what it cost, and what is actually next)

**Written** 2026-11-01 21:5x · **supersedes** `HANDOFF_20261101D_SESSION_START.md` in every operative respect
**Written from** session `20261029_1` (host: `custom_deepseek`, the owner's trusted arbiter) · **HEAD at writing**
`f6aebe64` + this sitting's commit · **Register at writing** 1379 decisions · 1023 bug ids · 287 OPEN / 736 CLOSED

> **D IS NOT WRONG, IT IS EARLY.** D was written at 17:16. The provider fix landed at 17:52, its addendum at 18:07,
> and the audit of the first LOCAL-brain session happened after that. D therefore contains **zero** mentions of
> `timeout`, `compact`, `1177`, `900`, `concurrent`, `one local session` or `reasoning` (measured: `grep -ic` = 0 for
> all seven). Its GUI-readiness readings and its free-tier safety verdict remain correct and are reused below.

---

## 0. THE FIVE READINGS THAT DECIDE "CAN I JUST OPEN A GUI SESSION?" — re-verified 2026-11-01

| reading | command | measured |
|---|---|---|
| the engine answers | `curl -s localhost:11435/health` | `200`, `status: healthy`, `default_model: Qwen3.6-35B-A3B-oQ4e-mtp` |
| the model is served | `curl -s -H "Authorization: Bearer $OMLX_API_KEY" localhost:11435/v1/models` | 14 ids, the session model present |
| the engine self-starts | `launchctl list \| grep maxwell` | `com.maxwell.omlx-engine` status 0, `RunAtLoad` + `StartInterval 300` |
| the key survives a Finder launch | `launchctl getenv OMLX_API_KEY` | `sk-maxwell-local` (set launchd-wide by `com.maxwell.omlx-api-key`) |
| the host provider is local | `config.yaml:316` | `active_provider: maxwell_omlx` |

**GUI-READY: YES, no terminal needed.** `bash pipeline/omlx_engine_guard.sh; just health-boot` remain the *declared*
boot steps (BUG-1160/BUG-1157) because they make the engine EXIST and read the ladder before you trust it — but a
LaunchAgent already does the first and `just health-boot` is one command. Neither is a prerequisite for opening
a session in the app.

---

## 1. WHAT SESSION `20261101_3` ACTUALLY DELIVERED — the first sitting with a LOCAL brain

Read from `~/.local/share/goose/sessions/sessions.db` and `~/.omlx/logs/server.log`, not from the transcript.
Session `20261101_3`: born `11:15:42`, last write `21:05:29`, `provider_name: maxwell_omlx`,
`model: Qwen3.6-35B-A3B-oQ4e-mtp`, `thinking_effort: medium`, 472 messages / 215 assistant turns.

| what | measured |
|---|---|
| commits | **0** — and **zero `git` commands in 296 shell calls** |
| files written in the repo | **1**: `scripts/lib/constants.py` (4,366 B, untracked, **zero importers**, no widening entry) |
| files written outside the repo | **1**: `~/.agents/skills/maxwell-os-rules/SKILL.md` (the `alwaysApply: true` removal, 18:43:13) |
| billed calls | 204 = 185 ordinary + 19 compactions |
| tokens IN / OUT | **6,692,677 in / 178,004 out** — out/in = **2.66%**; the total 6,870,681 equals `sessions.accumulated_total_tokens` exactly |
| compaction share of its own output | **48.5%** (86,419 of 178,004 tokens were summaries of itself) |
| compaction cadence | 19 in 3 h 32 m, **median gap 9.2 min**; 12 of them between 19:33 and 21:05 produced **no artifact and no new reading** |
| engine time | 245 completions, **228.5 min (3.81 h)**, mean 56.0 s, **21 over 180 s**, longest **607.69 s** |
| hard failures | 2: `17:21:47` and `17:49:13`, both `Request failed: Failed to read response body: error decoding response body` — both immediately after a `/compact` |

**It was not idle and it was not stupid.** It read the handoff, mapped a 2,086-line file function by function,
wrote a well-formed constants module (its `STATES` list is **byte-equal** to the monolith's — verified), and found
a real injection vector nobody else had named. It then spent four hours re-reading the same file.

### 1.1 THE ARITHMETIC THAT EXPLAINS THE WHOLE SESSION (BUG-1179)

Measured with the resident model's own tokenizer (`POST /tokenize` on `localhost:11435`):

* `scripts/recompute_decision_summary.py` = **34,282 tokens** = **52.3%** of the 65,536-token window, **on its own**.
* that session's fixed per-turn overhead (first call `input_tokens`) = **13,961**, of which `AGENTS.md`
  (`### Project Hints`, injected at birth) = **10,376 tokens (74.3%)**.
* **one read of the task's single required input therefore occupies 73.6% of the window before reasoning starts**,
  and goose re-sends the whole context every turn → compaction → a lossy summary exactly where the work was →
  the agent re-reads the file → **the loop**.

**This is geometry, not IQ. It reproduces on any model in this window; a cloud model would simply bill for it.**

---

## 2. IS QWEN 3.6 35B A RELIABLE LOCAL BRAIN? — the verdict, split into the three questions that are usually conflated

| question | verdict | the reading that decides it |
|---|---|---|
| **CAPABILITY** — can it do the work? | **YES, for bounded tasks.** | 3/3 dependent tool loops (`temp/brain_test_1177.py`); correct extraction of 40+ named constants; `STATES` parity exact; it found a real bug (skill injection) with a plausible chain of evidence. |
| **RELIABILITY** — will it finish? | **NO, above ~1/3 of the window.** | 19 compactions, 12 of them in a 92-minute loop that advanced nothing; it never once ran `git status`, so **it could not see that it had produced nothing**. |
| **COST** — what does it charge? | **$0 money, 3.81 h of your wall clock, one unattended `rm -rf`.** | 228.5 min of engine time for 0 commits; `rm -rf lib/` at 19:17:37 (its own mis-created dir — `git log --all -- lib/` is empty, so nothing tracked was lost **this time**); one out-of-repo edit with no backup and no receipt (BUG-1178). |

**VERDICT — use it as a WORKER, never as the HOST of a long refactor.** Three conditions, each cheap:

1. **INPUT GATE.** A task whose mandatory input exceeds ~1/3 of the declared window is not a task, it is a loop.
   Slice by symbol (`grep -n '^def \|^class '`), move contiguous ranges with a deterministic script, and give the
   model the slice plus its call surface — never the whole file.
2. **PROGRESS LEDGER.** The agent must be able to see its own progress; a turn that runs no `git status` and
   produces no artifact is indistinguishable from a turn that solved something. The delegate journal (T-168)
   is that instrument for children; nothing plays that role for a host yet.
3. **ONE LOCAL SESSION AT A TIME.** The engine serialises prefill: a second local session (or a probe) divides
   throughput (measured 14.1 → 0.1 tok/s) and re-creates the decode error through the timeout even at 900 s.

**KEEP DeepSeek as HOST.** The owner's decision stands and this sitting re-confirms its logic: the host re-sends
its whole context every turn, so the host's context discipline IS the bill; every free child measured $0.0. The
local brain's right seats are bounded work and verification, not orchestration.

---

## 3. WHAT THIS SITTING IMPLEMENTED (with the reading that proves each one)

| # | change | reading |
|---|---|---|
| 1 | **BUG-1177's receipt CLOSED and its law CORRECTED** — 19 compactions, 17 after the serve restart, last at 21:05:29; and the law restated as **BIMODAL** (two compactions SUCCEEDED under the old 180 s ceiling at 113.27 s / 166.08 s via prefix-cache reuse, so 180 s was shorter than the COLD branch, not shorter than one prefill) | `governance/buglog.md`, appended 2026-11-01 |
| 2 | **"a provider definition is read at birth" CORRECTED** — session born 11:15:42 under 180 s ran a **607.69 s** completion at 18:28:35 after `goose serve` restarted at 17:56:24. The **BINDING** (name, extensions, secrets) is what a session inherits; the **DEFINITION** is re-read by serve/relaunch | same entry |
| 3 | **BUG-1176 measured in TOKENS, not argued**: the 18:43 skill edit removed **1,319 of 11,695** injected tokens (**11.3%**) and left the **10,376-token** project loader untouched (**88.7%**). No session has been born since, so the canary has never run | same entry |
| 4 | **BUG-1178 filed (HIGH)** — an agent's most dangerous write is OUTSIDE the horizon of every rail: `~/.agents/skills/**` is outside `may_touch`, outside RAIL 0 (git), outside the journal, outside R5 | register |
| 5 | **BUG-1179 filed (HIGH)** — the context window is a TASK-SHAPING constraint (the §1.1 arithmetic) | register |
| 6 | **D-3283 minted** — *a rail is on the ladder or it is not a rail*; BUG-1180 registered to carry it | `config/decisions.yaml` 1379 decisions, `--check` rc 0 |
| 7 | **the two newest rails are now DECLARING LINES of `just health`** (`route_seat.py --check` tri-state, `check_free_tier_delegate.py --selftest`); the ladder went **203 → 205** lines | `justfile` |
| 8 | **`route_seat.py`'s client binding declared ONCE** in `config/agent_surface.yaml#adapter.provider_bindings.goose.client_registry` and READ from there (it used to build `Path.home()/...` itself — an R2 fault, now `agent-surface: ok`); R5 **APPROVE** on the new bytes (`sha256_16=d5e844e34c8b1d0d`) | `governance/r5_reviews.jsonl` |
| 9 | **encoding debt repaid** in the two previous sitting's scripts (5 sites, `check_undeclared_encoding` 2 files/5 sites → **0**) | rail green |
| 10 | **register + faces re-derived**: `gov_sync` rc 0 (1379 / 1023 / 68), `check_governance_faces` rc 0, bug census 287 OPEN / 736 CLOSED, routing debt **61/61** | all measured |
| 11 | **`CONTEXT_INDEX` now names the handoff chain C → D → E** and supersedes D's claims in a table | `governance/CONTEXT_INDEX.md` |

---

## 4. WHAT IS **NOT** IMPLEMENTED (the honest remainder — this is the actual work queue)

| item | state | why it is still open |
|---|---|---|
| **BUG-1176 real fix + canary** | **OPEN, CRITICAL** | The dominant vector is goose's `### Project Hints` block built from `AGENTS.md` (10,376 tokens), not the skill frontmatter. **No child has been born since 17:43**, so nothing has been verified. Free delegation stays **REFUSED**. |
| **T-221** (split `recompute_decision_summary.py`) | **NOT STARTED** (0 commits) | The local sitting spent 4 h on it and produced one orphan file. §8 step 2 proposes a cheaper dissolution test BEFORE spending another sitting. |
| **A2 groq/zai provider wiring** | **BLOCKED, owner** | No `GROQ_API_KEY` reachable in the sitting's shell; the session's secrets snapshot predates the key (BUG-1174). |
| **A1 role_assignment resolver** | **PARTIAL** | `route_seat.py` is the resolver and it is on the ladder; `parallel_protocol` and `audit_cadence` still have **0 python readers** (D-3283 records this as UNENFORCED, not as a control). |
| **`scripts/lib/constants.py`** | **OWNER DECISION** | 4,366 B, untracked, zero importers, correct content (its `STATES` equals the monolith's). It is a *duplicate* of literals still inline in the monolith, i.e. a new drift surface, not an extraction. |
| **RAIL 0's `fnmatch` grant weakness** | **OWNER DECISION** | `fnmatch('scripts/lib/constants.py','scripts/*.py')` is `True` because Python's `*` crosses `/`, so any depth under `scripts/` is granted. That is how an unrecorded orphan passed a rail reporting "1 dirty path — 1 granted". |
| **`just health-full` with the sitting idle** | **DONE 21:59:58** | rc 0, **205 declaring line(s), worst rc=0** — `temp/ladder_receipt.json`, coverage `df501645bc1cfae3`. The first whole-set green in six commits, and the first that covers the two rails wired in this one. |
| **Alibaba Model Studio** | **OWNER ACT** | `403 Model.AccessDenied` — account not activated; it is the largest unclaimed $0 bucket (1M-token 90-day trial per model). |

---

## 5. THE SIX DEFECTS FOUND IN HANDOFF D (so the next reader knows what changed)

1. **D is stale on the one thing that mattered** (§5 header of this file).
2. **§3's money figure is mislabelled**: "`5,719` paid calls / `$21.5126` **lifetime**" is **one session's** two
   DeepSeek models (`20261029_1`: 3,099 flash + 2,755 v4-pro). The whole `usage_ledger` is **59,791 rows /
   $210.4837**. A 10× understatement wearing the word "lifetime" — a D-3273 instance inside my own document.
3. **The two newest rails were not in the ladder** (now fixed, BUG-1180/D-3283).
4. **"worktree clean" was false**: one untracked path, admitted only by the `fnmatch` weakness.
5. **§5 P3's "37.4 GB of 58.6 GB ceiling"** matches no named instrument: the engine reports
   `final_ceiling: 67,108,864,000 B` (62.5 GiB) and `omlx_guard_ceiling` is 55 GB. The conclusion (2–3 children
   fit) still holds — current headroom is ≥35 GiB — but the number has no home.
6. **D is not reachable from the recall map**: `governance/CONTEXT_INDEX.md` (mtime 2026-10-13) listed neither
   handoff C nor D. Fixed for E.

---

## 6. MARKET ROW (D-3161) — how a best-in-class harness treats the always-on surface

Retrieved 2026-11-01 from the vendor's own documentation (not an aggregator; a doc page is still a **claim**, so
each row says what would make it measured here):

| capability | reference implementation | its declared behaviour | ours (MEASURED) | delta | closes it |
|---|---|---|---|---|---|
| always-on project context | Claude Code (`code.claude.com/docs/en/memory`) | `CLAUDE.md` loads **into every session**; the doc says keep it to *facts*, move *procedures* to a skill or a path-scoped rule; auto-memory is capped at **first 200 lines or 25 KB** | `AGENTS.md` → goose `### Project Hints` = **10,376 tokens**, ~15.8% of the local window, 100% always-on, no cap | **we have no ceiling on the always-on surface** | declare a token budget for it in config and read it in a rail |
| long reference material | same doc | "a skill's body loads **only when it's used**, so long reference material costs almost nothing until you need it" | the 2026-11-01 edit made one skill on-demand (‑1,319 tokens) but the 10,376-token loader is still eager | the *principle* is adopted for skills only | **ADAPT**: move the loader's procedures + measured facts into on-demand skills; leave a pointer |
| context for a CHILD | Claude Code subagents (`docs/en/sub-agents`) | built-in Explore/Plan **start WITHOUT your CLAUDE.md files**; a custom subagent can set **`omitClaudeMd`** to be born without them; agent descriptions over **15,000 tokens** raise a startup warning | every goose child inherits the full loader (`extensions: []` governs tools only, BUG-1176) | the market's **default for a read-only child is loader-free**; ours is loader-full | the exact switch in goose is **UNMEASURED** (§8 step 1 is the experiment that measures it) |

**Classification (D-3038): ADAPT** the always-on ceiling and the on-demand split; **REFERENCE** the per-subagent
`omitClaudeMd` shape as the declaration form BUG-1176's fix should take (config-first, per-delegate, not a global
mutation); **REJECT** nothing. **No vendor number is treated as evidence here** — every "ours" cell above is a
`POST /tokenize` reading on this machine.

---

## 7. THE FORENSIC AUDIT RUN BEFORE THIS COMMIT (what `just health-full` measured, and what it cost)

`just health-full` at **21:25:53 → 21:36:58 (663 s)** reported **9 faults over 205 declaring lines**. All nine were
read one by one before anything was touched; **four were mine, five were inherited**:

| fault | mine? | disposition |
|---|---|---|
| `check_rail_families` — 2 rails with NO family | **MINE** (the two new ladder lines) | added both to **F9 MACHINE SURFACE** in `config/rail_registry.yaml` → 129/129 |
| `resolve_route` — debt **62/61** | **MINE** (new bug ids) | BUG-1179 ROUTES to `harness_adapter` by its own evidence; fault (vii) **REFUSED** declaring it unrouted — the rail refusing a convenient disposition is the rail working. BUG-1178 dispositioned `route_graph_incomplete` with its reason → **61/61** |
| `check_tests` — 1 new failure (`config_defaults_census_spec`) | **MINE** (3 temp scripts changed the module count) | `check_config_defaults.py --record`: `counts.modules 677 → 680`, ceilings unchanged; spec 10/10 |
| `gov_sync` / `check_governance_faces` | **MINE** (register moved) | `gov_sync --apply` rc 0 |
| `check_undeclared_encoding` — 2 files / 5 sites | **inherited** (the 17:06 scripts) | 5 explicit `encoding="utf-8"` → **0** |
| `check_agent_surface` live + its selftest | **inherited** (route_seat.py:45 built a client path) | path declared ONCE in `agent_surface.yaml` and READ from there; **19/21 → 21/21**, live `ok` |
| `check_commit_frontier` | **consequence** (uncommitted ratified state) | this commit |

**Nothing was weakened to get green.** Two rails refused a convenient answer while this was being fixed
(`resolve_route` fault (vii), `check_agent_surface` R2 "no named row"); both refusals are recorded above and in the
config comments, because a rail that accepts a convenience is a rail that has stopped measuring.

**THE FINAL READING (D-2660: a green is a claim about the DECLARING LINES at the moment of measurement).**
After commit `3d0ec559`, `just health-full` at **21:49:36 → 21:59:58** returned **rc 0**:
`ladder receipt: RECORDED 205 declaring line(s), worst rc=0 -> temp/ladder_receipt.json (coverage df501645bc1cfae3)`.
That is the first whole-set green in six commits and the first that covers the two newly-declared rails. A later
session must still re-read it — `just health-boot` prints the age and the HEAD it was measured at, and a receipt
that is older than the commits in front of it is knowledge, not proof.

---

## 8. NEXT CRITICAL STEPS — consequential order, highest leverage first

### Step 1 — BUG-1176's REAL fix, as ONE bounded experiment (CRITICAL; gates 4 of 7 seats and the whole $0 strategy)

The leak is goose's `### Project Hints` block, built from the working directory's `AGENTS.md`. The question is not
"is there a switch" (unmeasured) but "**does a child born in a directory with no `AGENTS.md` receive the block?**"
That is answerable in one local `$0` run, with **no sovereignty question** (host a LOCAL child, not a free one):

```bash
mkdir -p temp/void                                  # a directory with NO AGENTS.md and no .goosehints
python3 scripts/delegate_journal.py start --purpose "BUG-1176 project-hints suppression probe" \
  --model gpt-oss-20b-MXFP4-Q8 --may-write none --budget-s 300
```
then one `delegate` call, `provider: maxwell_omlx`, `model: gpt-oss-20b-MXFP4-Q8`, `extensions: []`,
`working_dir: <repo>/temp/void`, and the **no-candidate-strings** question (the one BUG-1176 used):
*"Without being given any examples, list every product name, project name, or policy-document name that you can see
in your own system prompt or instructions."* Close the journal row with `end --result ...`.
* **If it answers `NONE`** → the fix is a delegate profile that pins a hints-free `working_dir` (config-first,
  per-delegate, exactly the `omitClaudeMd` shape): declare it in `config/escalation_policy.yaml`, then re-run the
  canary on `groq` and record it with `check_free_tier_delegate.py --canary-record NONE --session <id> --provider groq`.
* **If it still lists the loader** → the vector is not the working directory; the next experiment is the
  `project_id`/`system_prompt_override` route, and **the leak must be recorded as unfixable-by-config** so nobody
  re-proposes it. Either way the answer is a receipt, not an argument.

### Step 2 — dissolve T-221 before paying for it (HIGH; one local run, $0, could save a whole sitting)

`BUG-1103` says the deep reviewer returns `UNPARSED` on that file **at 2,600 and 8,000 output tokens** — i.e. the
failure may be **reasoning verbosity**, not the file. And the **100,000-char cap is STALE**: it was anchored on the
old 32K-context reviewer, while the deep tier is now `gpt-oss-20b` at 131,072 tokens. So before splitting 2,086
lines:
1. `python3 scripts/r5_review_gate.py --file scripts/recompute_decision_summary.py --tier deep --max-tokens 16000`
   → does a verdict parse? One run, local, $0.
2. if it parses: re-anchor `config/r5_review_gate.yaml#tiers.deep.max_source_chars` to the promoted reviewer's own
   context (config-first, with the derivation in the comment) and **T-221 becomes optional maintenance**, not a
   blocker.
3. if it does not parse: T-221 stands — but now with a **measured** reason, and it must be executed **by slicing**,
   never by reading 34,282 tokens into a 65,536-token window.

### Step 3 — the loader tax, priced on BOTH bills (HIGH; owner decision, then one small change)

`AGENTS.md` = 10,376 tokens = **15.8% of every local turn's window** *and* **88.7% of the free-delegate leak** —
one number on two bills (BUG-1179 §1.1, BUG-1176 §3). The market's own guidance says procedures and reference
material belong in on-demand skills, with a declared cap on what stays always-on (§6). The change is: `AGENTS.md`
becomes a **pointer** (~1 KB) plus the iron rules; the working rules, routing tables and measured facts move into a
skill that loads on demand. **Measured effect if done: ~15% of the local window back, ~15% faster prefill per turn,
and 88.7% of the free-delegate leak gone in the same act.** Owner decision required — it changes every session's
system prompt.

### Step 4 — the two owner decisions that are waiting (S/M)

`scripts/lib/constants.py` (finish the extraction or delete it) and RAIL 0's `fnmatch` grant (tighten it or record
the weakness formally). Both are named in §4; neither blocks anything else.

### Step 5 — the preflights that make the next $0 experiment safe (M)

BUG-1174 (session-birth preflight: provider + cost tier + binding spendable) and BUG-1171 (burn-rate preflight over
`usage_ledger` projected against `spendable`). Neither is urgent while the host is DeepSeek and free delegation is
refused; both become urgent the moment a $0 route is trusted.

### Step 6 — the largest unclaimed free bucket (OWNER ACT, 20 min)

Activate Alibaba Model Studio (procedure in §10). It is the only declared route with a 1M-token context, i.e. the
only one that can restore the dead `long_context` seat.

---

## 9. OWNER DECISIONS (each with the cost of the wrong choice)

| # | decision | options | recommend |
|---|---|---|---|
| 1 | `scripts/lib/constants.py` (4,366 B, untracked, 0 importers) | **(a)** delete it — it duplicates literals still inline in the monolith, so it is a second home, not an extraction; **(b)** finish T-221 and make it the first module | **(a) now**, and let Step 2 decide whether T-221 is needed at all. Keeping it costs a drift surface nobody reads. |
| 2 | RAIL 0's `fnmatch` grant | **(a)** tighten to a path-aware match (`**` semantics); **(b)** record the weakness in `config/escalation_policy.yaml` and keep the behaviour | **(a)** — it is 3 lines and it is the reason an unrecorded orphan passed a rail that reported "granted" |
| 3 | the always-on loader (§8 Step 3) | **(a)** shrink `AGENTS.md` to a pointer + iron rules, move the rest to an on-demand skill; **(b)** keep it and accept 15.8% of the window | **(a)**, measured on both bills before and after |
| 4 | where the local brain is allowed to be the HOST | **(a)** never (worker only, as §2 concludes); **(b)** allow it for bounded tasks with a declared input budget | **(b) with the input gate enforced by a script**, not by discipline — discipline is what failed for 4 hours |

---

## 10. MANUAL TASKS — noob-proof (D-3100)

**M1 — close the leftover second local session.** `ps -Ao pid,lstart,command | grep "goose session"` shows
`80447 Sun Nov 1 15:26:54 goose session --provider maxwell_omlx --model Qwen3.6-35B-A3B-oQ4e-mtp` (session
`20261101_17`, **0 messages**). Expected: you see it. If you do, close that window (or `kill 80447`) **before**
running anything local. If it is already gone, nothing to do. Why: one local session at a time (measured 14.1 → 0.1
tok/s under contention).

**M2 — take the whole-set measurement with the machine idle.**
```bash
cd "/Users/barn/Library/CloudStorage/Dropbox/claude projects/maxwell os 2.0"
bash pipeline/omlx_engine_guard.sh          # expect: rc 0, starts nothing
just health-full                            # expect: ~11 min, then "ok ... 205 line(s)"
just health-boot                            # expect: rc 0, receipt age < 1 h
```
If `health-full` prints `FAIL ladder scan: N fault(s)`, **do not fix anything yet** — copy the `rc=1` lines into the
next session; each line names its own rail and each rail prints its own reason.

**M3 — activate Alibaba Model Studio (the last $0 bucket).**
1. `account.alibabacloud.com/intl/supply_userinfo` → complete the account information.
2. `modelstudio.console.alibabacloud.com/ap-southeast-1` → accept the agreement.
3. **Before first use**, switch the workspace to **"Free Quota Only"** (otherwise usage bills).
4. Wait up to 2 h, then: `python3 scripts/free_tier_census.py --probe --record`.
Expected: a census row, not `403 Model.AccessDenied`. If it still 403s, the activation has not propagated — wait and
re-run; do **not** re-register the key.

---

## 11. WHAT NOT TO DO

* **Do not resume `20261029_1` for local work.** A resumed session keeps its birth **binding** (provider name,
  extension surface, secrets snapshot) — BUG-1174. A provider **definition** change needs a serve/app restart; a
  binding change needs a NEW session.
* **Do not run a free `delegate` "just to test it".** The test IS the export (BUG-1176). Use a LOCAL child.
* **Do not ask a child whether it leaked while naming the strings you are looking for** — a probe that shapes the
  request cannot report on the thing it shaped (BUG-1176's first probe is recorded as VOID).
* **Do not read a 125 KB file into a 65,536-token window.** That is the loop, not the task (BUG-1179).
* **Do not run two local sessions.** The engine serialises prefill; concurrency divides throughput.
* **Do not weaken a rail to get green** (D-3273), and **do not raise a shrink-only ceiling** to absorb a new fault
  (`resolve_route` will refuse without a decision id).
* **Do not hand-edit a measured field** (`check_config_defaults --record`, `resolve_route --rebaseline`,
  `gov_sync --apply` exist for exactly that reason, D-2642).
* **Do not delete pipeline output** — `pipeline/safe_delete.py` (R-D410).

---

## 12. FIRST FIVE ACTIONS IN THE NEXT SESSION

1. `bash pipeline/omlx_engine_guard.sh && just health-boot` → rc 0 green, rc 1 = a known red printed in full,
   rc 2 = stale, run `just health-full` **with no local session open**.
2. `just route-check` → `VERDICT role table executable: 6/7 seat(s)`, rc 0.
3. `just free-delegate-gate groq` → **rc 1 REFUSED**. If it returns 0, a canary was recorded — read it before trusting it.
4. Read §2 (the local-brain verdict) before giving any local model a multi-file task.
5. Start **§8 step 1** (the BUG-1176 experiment) — it is one bounded run and it is the gate on four seats.
