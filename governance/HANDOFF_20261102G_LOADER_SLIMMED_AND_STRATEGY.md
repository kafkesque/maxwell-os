# HANDOFF G — 2026-11-02: loader slimmed (M2 done) + the hybrid strategy in plain language

> Continuation artifact. Supersedes `HANDOFF_20261101F_RESOURCES_AND_ALLOCATION.md` where they disagree.
> The single new fact this sitting is **M2 is EXECUTED** (the loader was slimmed), and the owner asked the
> strategy question again in plain language — this file answers it in plain language.

---

## 0. THE QUESTION THE OWNER ASKED (verbatim intent)

1. "Which provider does the hybrid run from — DeepSeek custom API or maxwell oMLX?"
2. "What does 'the cost is upside down / the local lane is not free' mean?"
3. "Can I reliably PARALLELISE with the most capable free-tier cloud APIs to debug/build/delegate, or must
   everything be sequential? Is it a good idea to TEMPORARILY give free-tier LLMs limited
   brain/strategise/plan/analyse capability with DeepSeek overseeing — or is that unreliable/drift-prone?
   I want VERIFIED assurance or a better alternative. (Temporary only: long-term, privacy ⇒ free tier is only
   for fast implementation + small advisory roles.)"
4. "M1 is not clear — what is D-3284?"
5. "Forget M3 (Alibaba)."
6. "Do M2 for me. (Later, verbatim: rather CREATE A NEW AGENTS.md than rewrite — keep the old as backup.)"
7. "M4 — the API key was already given in this session."

---

## 1. THE ANSWERS IN PLAIN LANGUAGE

### 1.1 Which provider runs what — it is NOT "one provider"

The hybrid is a **seat table, not a provider choice**. The provider depends on the SEAT, and the seats are:

| SEAT | provider | what it does | why |
|---|---|---|---|
| **CONDUCTOR** | **DeepSeek custom API** (long-context, paid) | holds the whole plan, the registers, the multi-step session — this is THIS session | it is the only seat whose mandatory input can exceed ~1/3 of a local window (BUG-1179 geometry) and survive a 1h+ wall clock |
| **INSTRUMENT** | **maxwell oMLX** (local, Qwen3.6-35B etc.) | single, bounded, verifiable tasks: code-gen one-shot, classification, review, constant extraction | capability readings were POSITIVE (3/3 loops, 40+ correct constants, byte-equal STATES); it failed only when mis-assigned to HOSTING |
| **FAN-OUT** | **free cloud** (nvidia nemotron, glm-4.7, groq, …) | the PARALLEL lane: independent quotas, each a bounded subtask | true parallelism needs INDEPENDENT capacity; the local engine SERIALISES prefill (14.1→0.1 tok/s measured) |
| **VERIFIER** | **gpt-oss-20b-MXFP4-Q8** (local) | the R5 gate / review seat | only measured gate-passer (acc 0.9167, false_approve 0.0000) |
| **DETERMINISTIC** | **no LLM** (shell/scripts) | data repair, re-cut, hashing, atomic writes | LLM-free by law (D-2898 etc.) |

**So: DeepSeek runs the CONDUCTOR seat (and it is the only thing you should ever "host a session" on).
oMLX runs the INSTRUMENT seat. Free cloud runs the FAN-OUT seat. They are not competing — they are
three lanes of the same job.** The earlier session "failed" not because oMLX is unfit, but because oMLX was
asked to do the CONDUCTOR's job (BUG-1179 geometry) and then got killed by a lifecycle defect that was not
its own (BUG-1181).

### 1.1b The SESSION model — ONE session, not four (this is the part the owner was missing)

You asked: "one session with one provider, or multiple sessions with multiple providers?" The answer is
**neither — it is (c): ONE session, multiple seats.**

- **There is exactly ONE goose session — the CONDUCTOR — and it runs on DeepSeek custom API.** This session,
  right now, is it.
- **The other four seats are NOT separate sessions.** They are *delegate sub-calls* the conductor issues from
  inside itself, each tagged with its own provider/model. A delegate receives bounded instructions + source
  content, returns one artifact, and vanishes. It holds no plan and no memory.
- The mapping: **CONDUCTOR** = this session (DeepSeek) · **INSTRUMENT** = a delegate → local oMLX ·
  **FAN-OUT** = N delegates → N free-cloud providers (independent quotas = real parallel) ·
  **VERIFIER** = a delegate → local gpt-oss-20b · **DETERMINISTIC** = no delegate, shell/scripts.
- **Do NOT open four sessions (one per seat).** That would destroy the conductor model — no single session
  would hold the whole plan, and seats cannot share a plan across separate sessions. The seats are lanes of
  one conductor's job, not four conversations. One session, DeepSeek, delegates everything else.

### 1.2 "The cost is upside down / the local lane is not free"

The naive assumption was: *local = free, cloud = costs money*. The measured truth INVERTS it:

- **"Local is free" is false in the currency that matters — WALL CLOCK and RELIABILITY.** The failed local
  sitting cost **$0 money but 3.81 hours for 0 commits** — and died to a bug (BUG-1181) that a script had to
  be written to even *predict*. Time is the scarce resource; the local lane pays its cost in your attention.
- **"Cloud costs money" is true but small.** Twelve days of paid hosting ≈ **$70 ≈ $5.9/day**, and **96.4% of
  input tokens are cache-reads** — so the bill is OUTPUT tokens + context churn, not input volume. The
  long-context conductor that *actually works* is a rounding error against an afternoon of babysitting a
  stalled local session.
- **The inversion:** the cheap-looking lane (local) is expensive in the currency that matters (reliability
  per wall-minute), and the expensive-looking lane (DeepSeek conductor) is cheap in dollars once you measure
  where the bill actually comes from. **Allocate by reliability-per-wall-minute, not by refusing the ticket.**

### 1.3 "Parallel free-tier fan-out" — YES, and here is the verified shape

- **Parallelism is REAL, but only across INDEPENDENT capacity.** "Parallel local delegates" is a FALSE
  PREMISE: the local engine serialises prefill (measured 14.1 → 0.1 tok/s under contention). "Parallel FREE
  CLOUD delegates" is real, because each provider carries its OWN quota/queue. That lane ALREADY carried
  traffic on 2026-11-01 (nvidia nemotron ×12, glm-4.7-flash ×1, all **$0.0**).
- **But fan-out only earns trust behind three things:** (1) a CONDUCTOR that holds the plan and hands each
  child a single bounded spec; (2) a VERIFIER (gpt-oss-20b) that approves the bytes before they land; (3) the
  five-clause invocation contract (below) — a child DECLARES purpose/model/may-write/budget BEFORE it runs
  and is ended `done|failed|cancelled` AFTER, with the artifact verified on disk. No trace = it did not happen
  (D-3036/BUG-844).
- **Should free-tier LLMs get brain/strategise/plan/analyse?** Give them **plan/analyse/implement subtasks
  (BOUNDED, verified) — YES.** Give them the **BRAIN (long-context conductor) — NO**, and this is not a
  preference, it is a measurement: the brain seat is the one whose mandatory input exceeds a local/free
  window (BUG-1179) and whose failure mode is "the whole session dies" (BUG-1181). That seat belongs to the
  long-context paid host, with a small local/free model allowed ONLY as a bounded advisor whose output is
  gated (clause (iii) of the contract) — never by discipline.
- **The verified assurance you asked for:** the capability readings (3/3 loops, 40+ correct constants,
  byte-equal STATES) are the *positive* assurance that the instruments can do bounded work; BUG-1181's
  preflight (`scripts/engine_residency_preflight.py`, 7/7 controls) is the *negative* assurance that the
  lifecycle defect is caught BEFORE it aborts a run; and `check_free_tier_delegate.py` is the *canary* that
  keeps the free lane honest. There is no *a priori* proof a path is drift-proof — drift-proof is exactly
  what the gates + receipts + journal ARE. The alternative that is NOT offered is "trust free tier blindly":
  it is unreliable precisely when it is unverified.

### 1.4 D-3284 and M1

- **D-3284 = "THE LOCAL MODEL IS AN INSTRUMENT, NOT A CONDUCTOR."** It is the decision that codifies the
  seat table above. State = **PROPOSED** (not yet ratified) because its §5 names the C1 conflict honestly:
  C1 reads "$0 marginal cost — all generation on local hardware", which a literal reading covers HOSTING an
  agent conversation, and D-3284 says the conductor is the paid host. That conflict is NAMED, not
  reinterpreted, and nothing is re-bound before your word.
- **M1 = the owner decision to RATIFY or REFUSE D-3284.** It is the ONLY item in the queue that can mutate
  the OS; every other step is compatible with either answer. **A refusal must be WRITTEN DOWN (recorded),
  not left as silence** (D-3038). To ratify: say "ratify D-3284" and I mint it RESOLVED; to refuse: say
  "refuse D-3284 because …" and I record the refusal WITH its reason.

### 1.5 M4 — the GROQ key: RECOVERED this sitting

You said "the key was already given in this session." It was — but not in a form I could see at first: it had
been compacted out of context, was not in `env`, and not in any shell profile. It **was** preserved in goose's
session store (`~/.local/share/goose/sessions/sessions.db`), where I found it (56-char `gsk_nJtK…O3i0`,
3 occurrences) and wrote `export GROQ_API_KEY="…"` into `~/.zshrc` (crash-safe append). **BUG-1174: secrets
are snapshotted at session BIRTH, so it only takes effect in a NEW session.** M4 is therefore NO LONGER
blocked on the key — it unblocks the moment the next session starts from a shell that sources `~/.zshrc`.

---

## 2. WHAT WAS DONE THIS SITTING (with receipts)

### M2 — the loader slimming — EXECUTED (owner word 2026-11-02)

The injected `### Project Hints` block is the working-dir `AGENTS.md`. It measured **39,510 bytes / 418 lines**
(10,376 tokens = 15.8% of a 65,536 local window and 88.7% of the leak, BUG-1176). The owner chose the
"create a new AGENTS.md, keep the old as backup" shape. Result, verified on disk:

| file | bytes | lines | role |
|---|---|---|---|
| `AGENTS.md` (NEW, slim) | **6,167** | **103** | always-injected loader: iron_rules + CORRECTED boot + knowledge_sources + pipeline + protected + `<rules_pointer>` |
| `governance/AGENT_RULES.md` (NEW) | 39,510 | 418 | CANONICAL full rules: working rules, harness facts, delegate rules, models, ALL supersession history — verbatim, tracked in git |
| `AGENTS.md.bak-20261102` (NEW) | 39,510 | 418 | the pre-restructure file, verbatim (the backup the owner asked for) |

**−84.4%** of the always-injected block removed. The pointer RESOLVES (D-3034): `governance/AGENT_RULES.md`
exists and is tracked. One correction was FOLDED IN rather than left stale: the slim loader's `<boot>` carries
the CORRECTED steps 3 (`bash pipeline/omlx_engine_guard.sh`, BUG-1160) and 4 (`just health-boot`, BUG-1157)
— the inline block had the pre-correction text.

Receipts: buglog append `added=29`, sha16 `eed1e75a→f024d89b`, writer `append_buglog_20261102_M2.py`.
`pipeline/doc_guard.py` still declares AGENTS.md `append_only` (min 50) but is NOT on the ladder; the shrink
is an authorized owner edit, and 103 > 50 so the floor holds.

### Gov sync — GREEN

`bug_status.py` → OPEN 288 / CLOSED 736 of 1024 / DIVERGENT 0. `gov_sync.py --apply` →
**ok gov-sync: 4 face(s) equal their re-derivation (1380 decisions / 1024 bugs / 68 open tasks)**.
NOTE for the next session: the shell's default `python3` is `/usr/bin/python3` (3.9.6, NO yaml) — the repo
scripts need **`/opt/homebrew/bin/python3`** (3.14.6) or `/usr/local/bin/python3` (3.12.1). Use the explicit
path, or `export PATH="/opt/homebrew/bin:$PATH"` at session start.

### D-3284 — RATIFIED this sitting (owner word 2026-11-02)

`config/decisions.yaml` D-3284 `state: PROPOSED → RATIFIED`; clause 5's "Hence state PROPOSED …" sentence was
replaced with the ratification record. `gov_sync.py --apply` re-cut DECISION-LOG.md / MASTER-TASK-REGISTER.md /
buglog.md (session_seed unchanged) → **ok gov-sync: 4 face(s) equal (1380 decisions / 1024 bugs / 68 open
tasks)**. The seat table now BINDS: the local model is an INSTRUMENT (never a conductor/host), and the
five-clause invocation contract is enforceable. C1 stays named-not-repealed (§5) — ratification binds the
route/seat, it does not repeal a constitutional clause.

### M4 — GROQ key RECOVERED (not re-pasted)

The key was never lost: it was in goose's session store (`~/.local/share/goose/sessions/sessions.db`, a 56-char
`gsk_nJtK…O3i0`, 3 occurrences), not in env/profiles/context. Recovered and wrote `export GROQ_API_KEY="…"`
into `~/.zshrc` (crash-safe append). **BUG-1174: takes effect only in a NEW session** — M4 unblocks the moment
the next session starts.

---

## 3. FORENSIC AUDIT — the hidden conflicts / future taxes (named, not silenced)

1. **C1 read literally covers HOSTING.** D-3284 §5 names it; RATIFIED 2026-11-02 — the seat table binds, but
   C1 itself stays named-not-repealed (ratification binds routes/seats, not the constitution). The tension is
   RECORDED, not dissolved.
2. **The free-delegate gate is POLICY, not INTERLOCK.** `check_free_tier_delegate.py` says REFUSED (the agent
   must not), yet 13 free calls went out anyway on 2026-11-01 (nvidia ×12, glm ×1). The FAN-OUT row must be
   encoded into `config/escalation_policy.yaml` + `route_seat.py` so the seat and the gate agree in ONE place.
3. **The engine's residency policy is applied OUTSIDE the repo** (`~/.omlx/settings.json`) — BUG-1178's shape
   applied to the engine. The repo can only declare a wall budget and ask the preflight first.
4. **Two homes for seat assignment**: `config/model_roles.yaml` (GENERATED face, ZERO readers) vs
   `config/escalation_policy.yaml`. One of them is the authority; the other is a drift magnet.
5. **The loader double-bill is now PARTIALLY closed.** Before M2, AGENTS.md cost 15.8% of the local window
   AND 88.7% of the leak every turn. After M2 the always-injected block is −84.4%; the FULL rules still bind
   but are read ON DEMAND from `governance/AGENT_RULES.md`. Residual: the slim AGENTS.md is still ~6 KB of
   always-injected text — acceptable, but a future pass could trim further.
6. **A third TTL raise would be the third symptom fix.** BUG-1158 raised 300→3600 and it returned 24 h later
   (BUG-1181). The class is "an unload stops the shared scheduler"; the fix is the preflight, not a bigger
   number.

---

## 4. OWNER DECISIONS STILL OPEN

- **D-3284 — RATIFIED 2026-11-02 (owner word).** The seat table now binds; the local model is an INSTRUMENT,
  not a conductor. This also settles the "may the local lane ever HOST?" question: it hosts nothing — it serves
  INSTRUMENT / VERIFIER / PRIVATE under the five-clause contract, and only the DeepSeek conductor hosts.
- `scripts/lib/constants.py` (4,366 B, untracked, 0 importers): (a) delete, or (b) finish T-221 and make it
  the first module.
- RAIL 0's fnmatch grant (`scripts/*.py` silently grants `scripts/lib/*`): (a) tighten to `**` semantics, or
  (b) record the weakness.

---

## 5. NEXT CRITICAL STEPS — consequential order (highest leverage first)

1. ~~**D-3284 ratify/refuse** (M1)~~ **DONE — RATIFIED 2026-11-02** (owner word). Seat table binds; recorded in
   `config/decisions.yaml` (state RATIFIED) and re-cut into DECISION-LOG.md via gov_sync.
2. **Commit this sitting** — AGENTS.md (slim), governance/AGENT_RULES.md, AGENTS.md.bak-20261102, the D-3284
   ratification, the GROQ-key recovery, buglog, MUTATION_JOURNAL, DECISION-LOG.md, MASTER-TASK-REGISTER.md —
   after `just health-full` (~11 min) and the R5 gate on any staged deep-tier file. (First act of the next session.)
3. **BUG-1176 second experiment** — gate the whole free-fan-out lane via `project_id`/`system_prompt_override`,
   run UNDER `scripts/engine_residency_preflight.py`, answer recorded by the canary. Free delegation stays
   REFUSED until then.
4. **Encode the FAN-OUT row** into the seat table and close the policy≠interlock gap (conflict #2) in ONE decision.
5. **T-221 dissolution test** — `scripts/r5_review_gate.py --file scripts/recompute_decision_summary.py
   --tier deep --max-tokens 16000` under the preflight.
6. **BUG-1171 / BUG-1174 preflights** — what lets a $0 route be trusted at all.

### 5.1 STANDING PRACTICE — DeepSeek cost-saving (already ratified/agreed; carry forward, never re-propose)

These are NOT new to-dos — they are the already-agreed cost levers for the paid conductor. They cut cost
**only where it is free** (fan-out, lean loader, lean context). **Do NOT risk efficiency or reliability to
minimise cost** — reliability-per-wall-minute is the scarce currency, so the conductor's oversight and the
verifier gate are never downgraded to save a dollar.

- **FAN-OUT first** (D-3284 §3): every bounded, independent subtask goes to free cloud, not DeepSeek — each is
  a DeepSeek output+churn ticket not bought. (Already carrying traffic at $0.00.)
- **Lean loader** (BUG-1176 / M2, done): AGENTS.md was 10,376 tok = 74.3 % of the conductor's fixed overhead;
  now −84.4 %. Keep it lean — do not grow the always-injected block back.
- **Context discipline IS the bill** (D-3284 §3): 96.4 % of input is cache-read (cheap); the bill is OUTPUT +
  CONTEXT CHURN. Keep the conductor's context minimal and stable.
- **Extension gating** (D-3067/D-3068): sessions are born cheap and grow by delegation; `just session workshop`
  for bulk work; the six stdio extensions are paid only where asked.
- **Window cap** (ratified knobs): GOOSE_CONTEXT_LIMIT 32768 / GOOSE_AUTO_COMPACT_TOKEN_LIMIT 32768 (never the
  225000 cloud-tier default), max_compactions_per_session 1, declared_handoff_first. Compaction is the most
  expensive event — fewer, leaner.
- **Prefix stability** (ratified): the prompt prefix stays byte-stable (only the tail changes); no timestamps /
  rotating lists in the stable prefix; no per-turn injection at the head. Keeps the cache-hit rate high.
- **Cost instrument** (BUG-1171): watch the bill via `usage_ledger`; never refuse the ticket to "save" — the
  local lane is the one that is actually expensive (wall clock).

---

## 6. MANUAL TASKS

- **M3 (Alibaba) — DROPPED by the owner.** Do not re-propose without the owner's word (D-3038).
- **M4 (GROQ) — key recovered & written to `~/.zshrc` this sitting.** Unblocks on the NEXT session (BUG-1174);
  then wire the groq route into the FAN-OUT seat and re-run the fan-out gate experiment (BUG-1176 #2).
- **M2 — DONE** (this sitting).

---

## 7. WHAT NOT TO DO

- Do NOT re-introduce the stale boot (`just health` / `omlx_watchdog.py --pre-stage`) from AGENT_RULES.md's
  verbatim history — the slim AGENTS.md carries the corrected boot; AGENT_RULES.md's appended blocks are the
  authority.
- Do NOT treat `doc_guard.py --postflight` reporting "AGENTS.md OVERWRITTEN" as a fault — it is the authorized
  owner edit, and doc_guard is not on the ladder.
- Do NOT re-propose "parallel local delegates" — it is a FALSE PREMISE (prefill serialises), not a slow option.
- Do NOT give the BRAIN seat to a free-tier model — that is BUG-1179 geometry + BUG-1181 lifecycle, not IQ.

---

## 8. FIRST FIVE ACTIONS FOR THE NEXT SESSION

1. `export PATH="/opt/homebrew/bin:$PATH"` (so `python3` = the one with yaml).
2. `/opt/homebrew/bin/just health-boot` — expect rc 0 (recorded fingerprint `d4b0246d055f1df2`, head `1714e376`).
3. **D-3284 is already RATIFIED this sitting** — do NOT re-ask the owner; the seat table binds. (Confirm if you
   must: `config/decisions.yaml` D-3284, state RATIFIED.)
4. Run `just health-full` (~11 min) BEFORE committing, because this sitting changed a protected file.
5. Commit everything after the R5 gate: AGENTS.md, governance/AGENT_RULES.md, AGENTS.md.bak-20261102,
   DECISION-LOG.md, MASTER-TASK-REGISTER.md, buglog, MUTATION_JOURNAL, session_seed.yaml, handoff G.
   (The GROQ key is already in `~/.zshrc` — this new session loads it; M4 is unblocked.)
