# MARKET RESEARCH — 2026-11-07 · agent-application stacks, agent scaffolds, and the cost ladder

> **CONTEXT.** Continuation of the 2026-09-17 report set and its 2026-10-15 / 2026-10-27 successors.
> Read `governance/CONTEXT_INDEX.md` first. Do not restate a config value here — cite the path.

**Question (owner, this sitting).** Is it worth creating an agent from the Maxwell OS scaffold, the
knowledge layer, the knowledge pipeline or the orchestration — and is anything in this batch of external
references better than what the repo already does?

**Method.** Five sources supplied by the owner, each fetched live today: `goose-docs.ai/docs/gdk` (+ the
`state-machine` and `operations` concept pages), `cohere-ai/cohere-toolkit`, the two videos
(`maitMe9HCvw`, `iSclUEm5hSs`, `of628n5754g`) and `benjitaylor/skills/stageshow`. Plus **one measurement
this repo needed anyway** — because "should we grow an agent" is answerable by measuring the agent door the
repo already ships, and the measurement is cheap while the build is not.

**Reading discipline (as in the 2026-09-17 report, and it binds).** Video and repository verdicts here are
**title/abstract/README-level signal, not verified reviews** — no transcript and no benchmark was run for
any of them. A claim that cannot be falsified locally is marked REFERENCE, never ADOPT.

---

## A. ANSWERED BY MEASUREMENT — do not build an agent; the door already exists and was not wired

`maxwell_mcp_server.py` is the declared C25 (agent-agnostic) surface: 5 tools, and it answers
`initialize`, `tools/list` and `tools/call` with real Foundation Blocks. It is the surface a *new* agent
would have had to call anyway. Probing it found it was answering **lexically**: its connection never loaded
the sqlite-vec extension, so `search_vector`'s `definition_embedding MATCH` raised `no such module: vec0`,
the raise was swallowed by its own `except Exception: pass`, and 7,649 x `float[512]` vectors sat unconsulted
behind every "hybrid" answer. **Fixed this sitting (BUG-1346); the door's answers change once the leg is live.**

**Therefore: a new agent (GDK app, MCP wrapper, orchestration layer) is NOT proposed.** The capability gap
was not a missing agent — it was an unwired loader. What the probe *did* find is BUG-1348: the door returns
the same confident payload whether or not the corpus holds an answer, which is the one property an
ontologically-reliable knowledge layer must not have.

## B. REFERENCE — take the idea, not the dependency

### B1. GDK — "state belongs to the application", and an operation DECLINES or APPLIES
`goose-docs.ai/docs/gdk`. A Rust agent runtime: an ordered `StateMachine` of `Operation`s, each returning
`not_applicable` / `applied(effects)` / `yielded`, decided from **state loaded fresh on every pass**, with
the application owning persistence.
**Why it matters here:** two of its clauses are external attestations of rules this repo already made.
(i) *"Operations must record decisions that matter to subsequent runs rather than keep them only in local
variables"* is **D-3381's mutable-state clause** stated at the agent grain — the same reason
`_EXTRACTION_TYPE_DEFAULTED_COUNT` became an attribute read (a frozen `from x import COUNTER` read 0, which
is indistinguishable from "no defaults happened").
(ii) *"A step is not a program counter: the next pass starts at the top of the list"* is the idempotent
re-entry discipline the ladder already assumes.
**Why it is not adopted:** it is a Rust runtime, it serves no act this repo has, and standing it up would
create a **second agent runtime** beside the harness — a C2/C4/C21 violation bought with real migration cost.

### B2. Cohere Toolkit — REJECT the stack, but its connector catalogue is the shape already declared
A deployable all-in-one RAG application (Next.js + Postgres + Docker + vendor Command models, Cohere/
SageMaker/Bedrock/Azure/HuggingFace providers, 8 connector guides). **REJECT** on C1 ($0 marginal cost),
C3 (sovereignty) and C2/C4 (lock-in): it replaces convergent-FB extraction + fail-closed NLI verification
with chat-over-connectors, i.e. it removes the two stages that make this store worth querying.
**The one thing it corroborates:** its per-source connector catalogue (Drive/Gmail/Slack/GitHub/Sharepoint)
is the same shape as this repo's access vocabulary, which is already declared and already has a costed order
(BUG-1340: `rss` in the vocabulary, one `_p_atom`/JSON parser, doors with `measured:` cells). Nothing to adopt.

### B3. "Frontier coding results at 70% lower cost" (Cohere, Nouha Dziri) — the lesson transfers at a
### different grain than the talk's
The claim's mechanism, at title level, is that the price table is not the bill and the routing between
tiers is where the money is. **Measured here the same day, at this repo's grain:** the ledger's per-call
ESTIMATE agrees with the authoritative balance delta to within 1.7% (1.5757 estimated vs 1.55 actual USD
over 11.4 h) — so the estimate is sound — while the **24 h WINDOW the rate is divided by** disagrees with
both by 35% (0.0892 vs 0.1368 USD/h). The transferable lesson is therefore *not* "route to a cheaper model"
(this repo already sits at the bottom of the cloud ladder: 100% of window calls are the cheapest tier) but
**"divide by the span that is being asked about"** — filed as BUG-1347.

### B4. "Same AI Brain, Different Coding Agents — Which One Actually Wins?" — harness is a co-variable
Title-level claim: with the model held fixed, the agent harness decides the outcome. **This repo has no
such measurement**: it routes by MODEL (`config/agent_context.yaml`, the delegate rules) and records no
harness comparison. n=1, no data, so it changes no decision — it names a measurement the repo does not have.

## C. REJECT (with the reason, so it is not re-proposed)

| Source | What it is | Why not |
|---|---|---|
| GDK as a dependency (§B1) | Rust agent runtime + Python/Kotlin bindings | a second agent runtime beside the harness; C2/C4/C21; no act it serves |
| Cohere Toolkit (§B2) | hosted-model RAG chat application | C1/C3 violations; duplicates S0–S6 and drops extraction + verification |
| `benjitaylor/skills#stageshow` + "Head of Design at X's Claude Skill" (`of628n5754g`) | a skill + React kit for product illustrations, cursor stories and motion design, filmed with playwright | zero overlap with the knowledge pipeline. The transferable idea — *a skill is a declared procedure with staged gates and its own verification commands* — is already what `.agents/skills/*/SKILL.md` is, with its gates wired to rails. A demo/illustration surface is a documentation want, not a layer |

## D. What this research does NOT establish

- No transcript was read for any video; no third-party benchmark was run; the 70% figure is **unverified here**
  and is cited only for its mechanism.
- The B2/B3 verdicts are arguments from this repo's declared iron rules, not measurements of those products.
- The probe in §A was run on ONE store (7,649 FBs, 4,514 PASS / 3,135 QUARANTINE) under two interpreters; it
  establishes that the leg was unloaded and that loading it changes the ranking. It does **not** establish
  that retrieval is now good — the corpus has no answer for `interest rate` (0 FBs) or `memory consolidation`
  (0 FBs), which is BUG-1348's subject, not a defect of the fusion.
