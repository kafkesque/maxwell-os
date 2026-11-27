# Maxwell OS v3.0 — Agent Loader
> **Loads at session start.** Points to CONSTITUTION.md (single source of truth).
> **v3.0:** Updated 2026-07-26 (cluster-before-extract, C12 enhanced, D2116 feeds).

<maxwell_os agent_version="3.0">

<!-- IRON RULES — NEVER break -->
<iron_rules>
- $0 marginal cost — all generation on local hardware (C1)
- Sovereign — all data and compute remain local (C3)
- No vendor lock-in — open formats, multiple model families (C2, C4)
- temp=0.0 on all generation scripts (R7)
- Generator ≠ Verifier — different model family for each (R5)
- Every persistent object stamped: schema_version, gen_model, pipeline_commit (R14)
- NEVER hardcode ANY value — paths, thresholds, model names, magic numbers → config/*.yaml (C12)
- ⚠️ C12 REVIEW-RULE: Before accepting any LLM/agent output, scan for hardcoded strings. Reject and re-prompt if found (C12d)
- Config-first default: if a value CAN be configurable, it MUST be in YAML. No excuses. (C12c)
- Crash-safe writes: tempfile → fsync → os.replace (C6)
- NEVER delete pipeline output — use pipeline/safe_delete.py (R-D410)
- Backups after batch writes: bash pipeline/backup_guardian.sh (C13)
- Buglog: 5+ unresolved → append to all handoffs (C15)
- No silent errors — except clauses must log AND raise (C16)
- AUTO-LOG BUGS: log to governance/buglog.md immediately upon discovery — never defer
- Type hints on all function signatures (C17)
- Docstrings on all functions >5 lines (C18)
- No dead code — _OLD files → archive/, no __pycache__ in repo (C19)
- No magic numbers — extract to named constants or YAML config (C20)
- Swappable Infrastructure — every component behind a protocol/abstraction (C21)
- Hybrid Sovereignty — local-first, API opt-in explicit (C22)
- Resilient by Design — survives component failures without data loss (C23)
- Hardware-Adaptive — auto-detect RAM, degrade gracefully (C24)
- Agent-Agnostic — expose via MCP, no agent-specific coupling (C25)
- Cross-Platform — psutil + pathlib, target macOS/Linux/Windows (C26)
- Zero Future Tax — protocols first, feature flags, no dead ends (C27)
- Quality-Tiered — lightweight default, bloat is opt-in (C28)
</iron_rules>

<!-- WORKING RULES — how a SERIOUS ACT is done. Each one is a decision, and each one was measured first. -->
<working_rules>
- A DECLARATION MUST RESOLVE (D-3034). A value that merely MENTIONS a thing declares nothing; only a RESOLUTION confers ownership - an entry whose realpath lands inside it, a value that IS the reference, a path that EXISTS. Before accepting any bucket, class or count, ask what RESOLVED it; a register whose values are SENTENCES declares no bytes.
- COMMAND FORM DECIDES WHAT IT REQUIRES (BUG-842/T-146). A declared command written as a BARE path must be executable; the 'python3 <path>' form needs no bit. Never mass-chmod 562 files to make a promise true - declare the form you actually run and let scripts/resolve_route.py --check refuse the rest.
- AN OPEN OWNER-LANE ROW IS A PROPOSAL, NOT AN APPROVAL. mover: owner + state: open = "registered, awaiting YOUR word" (D-3035 sitting). An approval flips mover to pipeline IN THE REGISTER (the face is DERIVED from it, so editing the face changes nothing); a deferral is RECORDED as deferred, never left to look like a pending question.
- A THEORY NEEDS A RED LOOP FIRST (D-3036). No hypothesis may be formed before ONE named command exists, already run once, that goes RED on this bug and GREEN when it is fixed. Phases are GATES; every guess stays labelled a hypothesis until a receipt speaks. For an intermittent bug the target is a debuggable REPRODUCTION RATE, not a clean repro.
- AN ACT THAT LEAVES NO TRACE DID NOT HAPPEN (D-3036/BUG-844). A delegated or detached run declares its budget, its purpose and the exact files it MAY write BEFORE it starts; an artifact it claimed but did not leave is a NAMED fault. Peek is session-scoped evidence, not a record - the RECORD is T-168's journal: declare the run with 'python3 scripts/delegate_journal.py start --purpose ... --model ... --may-write <path|none> --budget-s N' BEFORE the call and close it with 'end --id <id> --state <done|failed|cancelled> --artifact <path>'; 'status' names every open run past its budget (rc 2), and a 'done' whose artifact is absent is REFUSED rather than recorded.
- WHAT WE REJECT WE REGISTER (D-3038). A rejected idea is recorded WITH ITS REASON so it cannot be re-proposed; an accepted negative ("we deliberately do NOT do X, and here is why") is a first-class decision, not a silence.
</working_rules>

<!-- HARNESS FACTS — MEASURED 2026-10-17 (BUG-873). Not advice: readings taken from this machine, each with the
     reading that re-takes it. A line may be added here only together with its receipt. -->
<harness_facts>
- **A CONFIG WRITE IS NOT LIVE UNTIL A NEW SESSION STARTS.** MEASURED from
  `~/.local/share/goose/sessions/sessions.db#sessions.extension_data`: session 20261012_1 (born 2026-10-12,
  13,036 messages, still being written on 2026-10-16) carries NO YouTube extension while that extension is
  `enabled: true` in the config; every session BORN from 2026-10-13 onward carries it. A resumed or continued
  session — and every delegated subagent session — keeps the tool surface it was BORN with. To prove an extension
  change, start a NEW session (`goose run`); the current one can never show it.
- **A DEAD EXTENSION REPORTS TO THE TERMINAL, NEVER TO THE SESSION.** MEASURED two-sided with
  `goose run --with-extension '<deliberately broken>'`: the harness prints
  `Warning: Failed to start extension '<name>' ... continuing without it` plus a hint BEFORE the session starts,
  and NOTHING enters the conversation. An agent therefore cannot tell a dead extension from a capability that never
  existed, and a resumed session does not even reprint the banner. `reddit` failed this way in EVERY session
  (`ModuleNotFoundError: An HTTP transport library needs to be installed.`) while declared `enabled: true`;
  repaired 2026-10-17.
- **BEFORE ANY DELEGATE OR AGENT RELIES ON A TOOL, READ THE SURFACE — DO NOT ASSUME IT.** The reading is
  `sqlite3 "file:$HOME/.local/share/goose/sessions/sessions.db?mode=ro" "select extension_data from sessions
  where id='<session-id>'"`: it holds the surface that session was GIVEN, under the key `enabled_extensions.v0`.
  A session born before 2026-10-13 has NO such key and must be reported **NOT RECORDED** — never "absent" (a
  substring search inside those older blobs is contaminated by quoted todo prose). The model side has the same
  shape and its own reading: `python3 scripts/agent_context_probe.py` (served vs declared, fail-closed).
- **`enabled:` IS A GATE ON NAMED PROVISIONING, NOT ONLY A SESSION DEFAULT.** MEASURED two-sided 2026-10-17: a
  delegate given `extensions: ["developer","filesystem"]` while `filesystem` was `enabled: false` was born with
  **`developer` alone** (session `20261017_15`); the same call given `["analyze","memory"]` while both were enabled
  was born with **exactly those two** (`20261017_16`). So a name in a subagent's list is FILTERED by the config's
  flag, silently. A delegate profile that names a disabled extension is a declaration with no referent (D-3034), and
  `scripts/goose_profile.py --check` reports it OWNER-OWED. The reading that re-takes it is the child's own
  `enabled_extensions.v0` row — never the child's report of which tools it "had".
- **THE PER-SESSION FORM DOES NOT CONSULT `enabled:`.** MEASURED 2026-10-17: `goose run --no-profile --with-extension
  'npx -y @modelcontextprotocol/server-filesystem <dir>' …` started **11** extensions with **zero** start warnings
  while `filesystem` was `enabled: false` in the config (session `20261017_17`). A disabled declaration is therefore
  available ON DEMAND through `--with-extension`, and never through a subagent's name list. That asymmetry is the
  whole lever the extension policy rests on (D-3067).
- **THE BIRTH RECORD NAMES A STDIO MEMBER BY ITS COMMAND.** MEASURED 2026-10-17: four stdio members were supplied
  and the record holds three names — `python3`, `npx`, `uvx` — so two `uvx` members collapse into one row and a birth
  cannot be audited member-by-member from the store (session `20261017_17`, BUG-879). This is why an old record can
  show a "member" called `python3`: that is a command, not an extension.
</harness_facts>

<!-- DEBT RULE — owner word 2026-11-14, and it outranks convenience -->
<debt_rule>
**A SESSION MAY NOT LEAVE THE BUG REGISTER BIGGER THAN IT FOUND IT.** Owner word, verbatim:
*"why are you creating more bugs than you resolving? dont increase bug debt, reduce it"*. Measured cause: the three
sessions before this rule filed BUG-1459/1460/1461/1462 and closed nothing, taking the register to 328 open.

1. **NET-ZERO MINIMUM.** Every session closes at least as many items as it files. Filing is not progress; closure is.
2. **A FILING GATE.** A new bug is admissible ONLY with all four: (i) the remedy named, (ii) the trigger that would
   make it actionable, (iii) the ONE command that proves it, or an explicit "requires engine" with the reason, and
   (iv) the reason it is NOT an amendment to an existing item. An item missing any of the four becomes an
   **AMENDMENT** to the nearest existing bug — the register's own failure mode is prose that outlives the defect
   (BUG-571 class), so extending an entry is always preferred to minting one.
3. **CLOSURES ARE EVIDENCED, NEVER CLAIMED.** A closure names the artifact that now satisfies the remedy AND a command
   that would have failed before and passes now. Never close on a commit title: `7783ee11` says "BUG-875 FIXED" while
   `scripts/check_repo_integrity.py` still prints a BUG-875 warning today.
4. **A FINDING IS NOT AUTOMATICALLY A BUG.** Measurements, refutations and corrected rankings belong in an EVIDENCE
   file under `governance/`; only a defect another session could otherwise REPEAT becomes a register item.
5. **THE ESCAPE LEAVES WITH THE DEFECT IT EXCUSED.** Closing a bug also retires its unrouted/`bug_is_a_finding`
   declaration, its tier-table row, and any doc that still lists it as open — the register is one home and the
   derived faces must agree on the same run (nine rails, all rc=0).
</debt_rule>

<!-- BOOT SEQUENCE -->
<boot>
1. Read CONSTITUTION.md
2. Load agent/session_seed.yaml
3. Run: python3 pipeline/omlx_watchdog.py --pre-stage
4. Run: just health
5. Run: python3 pipeline/status.py
</boot>

<!-- KNOWLEDGE SOURCES -->
<knowledge_sources>
- CONSTITUTION.md (single source of truth, v3.0)
- DECISION-LOG.md (all architectural decisions D2000-D2487)
- MASTER-TASK-REGISTER.md (task tracker)
- config/decisions.yaml (auto-synced decision registry — 475 decisions)
- governance/buglog.md (live bug register)
- governance/aggregated_remaining_tasks.md (prioritized task register)
- governance/folder_protocol.md (file creation rules)
- agent/session_seed.yaml (session config)
- feed.opml (technology feed sources for weekly research)
- governance/CONTEXT_INDEX.md (RECALL MAP - read first when resuming: where everything lives,
  which claims are superseded, and the HUMAN GATE REGISTER)
- governance/SEQUENCE_STATUS_20260917.md (execution tracker + human gates)
- governance/FORENSIC_AUDIT_20260917.md (F-01..F-16) | governance/MARKET_RESEARCH_20260917.md (A1..A12)
- governance/PRIORITY_DECISION_20260917.md | governance/STRATEGIC_PLAN_20260917.md
- config/eval_integrity.yaml (floors + provenance tier vocabulary)
</knowledge_sources>

<!-- PIPELINE — 8-stage v3.0 (CONSTITUTION §2) -->
<pipeline>
  stage0_convert.py    → EPUB/PDF → MD (Pandoc/Docling)
  stage0_5_extract_metadata.py → MD → author/title (LLM)
  stage1_chunk.py      → MD → segments + SHA-256 dedup
  stage1_3_prefilter.py → regex pre-filter (D2080)
  stage1_5_embed_cluster.py → FAISS cosine + source diversity (cluster-before-extract)
  stage2_extract.py    → Clusters → convergent FBs (Qwen3-Coder, R5)
  # stage3_cluster.py  → REMOVED (D2120/D2198) — HDBSCAN dedup replaced by cluster-before-extract
  stage4_merge.py      → FBs → classified + formatted
  stage5_verify.py     → DeBERTa-v3-large NLI only (fail-closed, D2298)
  stage6_commit.py     → SQLite (sqlite-vec) + Parquet export
</pipeline>

<!-- DELEGATE RULES (DELEGATE-001 workaround verified 2026-07-26) -->
<delegate_rules>
- ALWAYS specify provider and model: delegate({provider: "maxwell_omlx", model: "..."})
- ⚠️ DELEGATION STATUS (2026-07-26, CONFIRMED):
  - ✅ gemma-4-E4B-it-MLX-4bit: CONFIRMED working. 0.48s response. Use for: code review, summarization, classification.
  - ⚠️ Qwen3-Coder-30B-A3B-Instruct-MLX-4bit: SINGLE-SHOT code gen ONLY (via curl/one-shot). Do NOT delegate multi-turn agentic tasks — decode collapses monotonically (~6.8→0.4 tok/s) as agent context grows, responses shrink to ~50-token stubs (DELEGATE-002, 2026-08-28).
  - ⚠️ Phi-4-mini-instruct-8bit: HALLUCINATES on open-ended research (BUG-053). Only for summarization WITH source text.
  - ❌ NEVER use custom_deepseek: reasoning_content passthrough bug (DELEGATE-001).
  - For research/fact-finding: use shell/curl directly. Do NOT delegate open-ended research.
- DELEGATION ROUTING (D2549 — task-type → right local LLM; ALWAYS route by this map):
  - Deterministic data-repair (SQL/scripts: T-311, kind-swap, FTS rebuild): EXECUTE directly (LLM-free). But delegate CODE REVIEW of any NEW repair script to gemma-4-E4B-it-MLX-4bit BEFORE --apply (R5: generator ≠ verifier).
  - Code review / classification sanity / summarization WITH source → gemma-4-E4B-it-MLX-4bit (CONFIRMED working; verified 2026-09-04 approving the T-311 script).
  - S4 discipline/domain classification → gpt-oss-20b-MXFP4-Q8 (OMLX classifier; batch via subprocess, NOT a delegate).
  - Promotion (emerging→canonical, discipline/domain) → deterministic `match_to_canonical` + owner-gate; NEVER an LLM (D-2898, `no_llm_canonical_promotion:true`). gpt-oss-20b is ADVISORY-ONLY for promotion (its proposal is never auto-applied).
  - Single-shot code generation → Qwen3-Coder-30B (curl one-shot ONLY — never multi-turn).
  - Summarization WITH source text → Phi-4-mini-instruct-8bit (never open-ended; BUG-053).
  - Open-ended research/fact-finding → shell/curl directly (NEVER delegate).
- Memory budget labels (THREE distinct concepts — do not conflate, D2496):
  - `delegate_model_budget` = ~24GB of 64GB — total for all delegate-served models combined (this file)
  - `omlx_guard_ceiling`  = 55GB — OMLX server memory-guard ceiling (D1804/D2208)
  - `run_wall_budget`     = 48GB — user hard wall for a pipeline run (memory_guard.py uses dynamic psutil.available, min_free_gb=8)
- Pipeline parallelism: use subprocess (pipeline/parallel.py), NOT delegates
</delegate_rules>

<!-- MODELS (CONSTITUTION §2 v3.0) -->
<models>
  Generator:    Qwen3-Coder-30B-A3B-Instruct-MLX-4bit (OMLX)
  Classifier:   gpt-oss-20b-MXFP4-Q8 (OMLX, S4 — D2249)
  Probe:        Phi-4-mini-instruct-8bit (OMLX, S2 fast probe — D2319; NOT an S5 verifier, D2298)
  Embeddings:   bge-m3 (Ollama, 512d Matryoshka)
  NLI:          MoritzLaurer/DeBERTa-v3-large-mnli-fever-anli-ling-wanli (local, D2298)
</models>

<!-- PROTECTED FILES — never overwrite -->
<protected>
  CONSTITUTION.md, DECISION-LOG.md, MASTER-TASK-REGISTER.md
  AGENTS.md, .env, config/*.yaml, governance/*.md
</protected>

</maxwell_os>
<!-- ═══════════════════════════════════════════════════════════════════════════════════════════════════════════
     DELEGATE-002 IS SUPERSEDED — READ THIS BEFORE THE `DELEGATION STATUS` BLOCK ABOVE (2026-10-17, BUG-890)
     This file is APPEND-ONLY by policy (docguard: append_only), so the stale line above could not be rewritten.
     The line that is superseded, quoted exactly, is:
       "Qwen3-Coder-30B-A3B-Instruct-MLX-4bit: SINGLE-SHOT code gen ONLY (via curl/one-shot). Do NOT delegate
        multi-turn agentic tasks — decode collapses monotonically (~6.8→0.4 tok/s) as agent context grows,
        responses shrink to ~50-token stubs (DELEGATE-002, 2026-08-28)."
     ═══════════════════════════════════════════════════════════════════════════════════════════════════════════ -->

## DELEGATE-002 superseded: the 6.8→0.4 tok/s collapse is NOT REPRODUCIBLE, and "only gemma can drive a loop" is RETIRED

**What was measured, on this machine, and what it retires.**

1. **The collapse did not reproduce.** On the two-tool probe (`scripts/measure_subagent_loop.py`) Qwen3-Coder-30B
   decoded **34.5 tok/s** and emitted a correct tool call with the right argument, the same answer the other served
   models gave. On the fixed 3-call loop it COMPLETED, correctly, with 79.9 s as its slowest turn against a 90 s
   budget (D-3058). Two independent fixtures, both contradicting "decode collapses to 0.4 tok/s … ~50-token stubs".
   The 2026-08-28 reading was ONE observation on ONE fixture, and it is now a claim the machine does not support.
2. **"Only gemma can do multi-turn / tool-calling" is REFUTED, not merely doubted.** 7 of 8 served models drove the
   3-call loop (D-2549/D-3058); 4 of 4 emitted a valid tool call on the 2-tool probe. Phi-4-mini is the single real
   exception (0 tool calls — the BUG-053 shape, measured on a loop).
3. **What is TRUE, and is the reason to route elsewhere anyway:** Qwen3-Coder is the SLOWEST loop driver measured
   (79.9 s for three calls), the fastest are MiniCPM5-2B (2.1 s) and Ornith-1.5-9B (11.5 s), and a cold model load
   costs 42 s – 134 s TTFT — a cost a warm model does not pay. So the rule is a SPEED rule, not a capability ban.

**The corrected rule — use this, not the line above.**

| task shape | model | why (measured) |
|---|---|---|
| multi-turn agentic loop, latency matters | MiniCPM5-2B, Ornith-1.5-9B | fastest completed loops (2.1 s, 11.5 s) |
| code review / classification / summarisation WITH source | gemma-4-E4B-it-MLX-4bit | confirmed, 0.48 s, and the R5 partner for a Qwen generator |
| single-shot code generation | Qwen3-Coder-30B-A3B-Instruct-MLX-4bit | correct; 34.5 tok/s decode; SLOW per loop turn |
| multi-turn on Qwen3-Coder | **ALLOWED, no longer banned** — budget for the wall clock | 79.9 s / 3 calls, completes correctly |
| open-ended research / fact-finding | NOT a delegate: `shell`/`curl` | BUG-053: open-ended delegation hallucinates |
| any tool loop | NEVER Phi-4-mini | 0 tool calls in 3 turns (BUG-053 shape, measured) |

**What remains UNMEASURED, stated as such (D-3036 — a hypothesis stays labelled until a receipt speaks).** Whether
Qwen3-Coder *sustains* a LONG multi-turn session (20+ turns with a large agent context) is NOT what these fixtures
tested, and no claim is made either way. **T-187 is the instrument that decides it** — the two-step / two-tool
fixture with a distractor, two DEPENDENT steps, and an expected answer only the second tool's output can produce;
TTFT and decode rate per step; a receipt. Nothing is promoted into `AGENT_LOOP_FAST` / `AGENT_LOOP_WORKHORSE`
before it lands (D-3058). The candidate register that fixture would rank is
`governance/NOT-YET-EVALUATED-RESEARCH.md` (2026-10-17 rows) — four MLX/4-bit candidates and two refusals, with
their reasons, so none is re-proposed from memory.

**Why this block is appended rather than edited in place:** `AGENTS.md` is protected as `append_only` (D824), and
that protection is worth more than a tidy file — a silent rewrite of a loader is exactly the drift this OS refuses.
A reader must therefore treat THIS block as the operative text and the `DELEGATION STATUS` block above as history
dated 2026-07-26. If the owner wants the stale line gone from the top of the file, that is an owner edit to a
protected file; the correction itself is already made here.

<!-- ════════════════════════════════════════════════════════════════════════════════════════════
     WORKING RULE ADDED 2026-10-18 (D-3100): A MANUAL TASK IS HANDED OVER NOOB-PROOF.
     Appended (AGENTS.md is append_only per D824) — same mechanism as the DELEGATE-002 block above.
     ════════════════════════════════════════════════════════════════════════════════════════════ -->

- A MANUAL TASK IS HANDED OVER NOOB-PROOF (D-3100). Any step the OWNER must perform is written as a numbered,
  copy-paste-able procedure: the exact command, the exact file, the expected output, and the "if it differs, do this"
  branch. A manual step named only in prose is a step the owner cannot run (BUG-588's shape applied to an instruction).
  This rule is the user-facing face of "manual tasks → clear step-by-step instructions"; it changes no pipeline behaviour.

<!-- ════════════════════════════════════════════════════════════════════════════════════════════
     WORKING RULE ADDED 2026-10-19 (D-3109): EVERY RECOMMENDATION IS DATA-GROUNDED.
     Appended (AGENTS.md is append_only per D824) — same mechanism as the blocks above.
     ════════════════════════════════════════════════════════════════════════════════════════════ -->

- EVERY RECOMMENDATION IS SENIOR-ARCHITECT LEVEL, FUTURE-PROOF, AND GROUNDED IN VERIFIED ACTUAL DATA (D-3109).
  A recommendation must cite the reading that produced it — a file read, a query result, a receipt — never
  training-data assumption or unverified prose. Before asserting a fact, RESOLVE it (D-3034): read the file,
  run the query, name the receipt. A claim whose only support is "likely"/"generally" is a hypothesis and
  must be labelled as such (D-3036). This applies to every decision, bug, and task, and is enforced on every
  turn.

<!-- ════════════════════════════════════════════════════════════════════════════════════════════
     WORKING RULES ADDED 2026-10-26 (D-3161): BEST-IN-CLASS-BY-DEFAULT RESEARCH + EXHAUSTIVE TOPIC FEEDS.
     Appended (AGENTS.md is append_only per D824) — same mechanism as the blocks above.
     ════════════════════════════════════════════════════════════════════════════════════════════ -->

- MARKET RESEARCH IS BEST-IN-CLASS-BY-DEFAULT (D-3161). Every research pass that asks "is this good / how fast is
  this / should we use this" must name the BEST MEASURED implementation of that capability on comparable hardware,
  WITH its runtime and its quant, and must state what THIS stack measures against it. "We benchmarked what we have"
  answers a different question and is not research. The owner must never have to point out that a faster or
  better-fit option exists: the obligation is DEFAULT, and its absence is a named defect (BUG-1033). A number read
  off a vendor or aggregator page (llmrun.dev, a model card, a "tokens/s" line in a README) is a HYPOTHESIS, never
  evidence (D-3036) — evidence is a device-matched receipt on THIS machine with the runtime, the quant, the context
  length and the model residency recorded. Every such answer therefore carries a row of this shape:
  (capability | reference implementation | its runtime+quant | its claimed rate | OUR rate | our runtime+quant |
  delta | what would close it) — and names which cell is measured and which is claimed.
- A GITHUB TOPIC FEED IS A STANDING FEED, MINED EXHAUSTIVELY (D-3161). feed.opml's topic list is not decoration:
  whenever research is asked for — general market research or a specific capability evaluation — the topics
  declared there are mined for that subject, and a topic is mined to its RELEVANT SET, not to its first screen:
  the top page is a RANKING, not a CENSUS. Each candidate is classified into exactly one of
  ADOPT / ADAPT / REFERENCE / WATCH / SKIP **with its reason recorded**, so a rejected project cannot be
  re-proposed from memory (D-3038). A topic that keeps returning nothing usable is recorded as such
  (a declared negative), never silently dropped.

<!-- ════════════════════════════════════════════════════════════════════════════════════════════
     WORKING RULE ADDED 2026-10-29 (D-3260): AN APPROVAL IS A RE-EXAMINATION TRIGGER, NOT AN ORDER.
     Appended (AGENTS.md is append_only per D824) — same mechanism as the blocks above.
     ════════════════════════════════════════════════════════════════════════════════════════════ -->

- AN APPROVAL IS A RE-EXAMINATION TRIGGER, NOT AN ORDER (D-3260). An owner's "approved" is not an
  implementation order; it is a RE-EXAMINATION trigger. Before implementing an approved recommendation,
  re-read the CURRENT state (registers, model residency, receipts, ports) and re-evaluate whether the
  recommendation is still the best solution. If a better solution has emerged — or a grounding fact has
  gone STALE (e.g. "model X is not resident" is now false) — notify the owner with the logic BEFORE
  implementing. Implement only after re-evaluation confirms the recommendation is still the best option.
  A stale grounding fact is itself a finding to report, never a reason to silently proceed. This is the
  guard against "approved yesterday, stale today."

<!-- ════════════════════════════════════════════════════════════════════════════════════════════
     WORKING RULE ADDED 2026-10-29 (D-3262): RE-EXAMINATION IS GENERAL — EVERY UN-IMPLEMENTED
     RECOMMENDATION, NOT ONLY THE FIVE OWNER-WORD APPROVALS.
     Appended (AGENTS.md is append_only per D824) — same mechanism as the blocks above.
     ════════════════════════════════════════════════════════════════════════════════════════════ -->

- RE-EXAMINATION IS A GENERAL TRIGGER, NOT A FIVE-ITEM LIST (D-3262). The D-3260 rule is NOT scoped to the
  five owner-word recommendations, nor to formally "approved" items only. It applies to EVERY recommendation
  or piece of advice the agent gave that was accepted but NOT yet ratified/implemented ("sitting on it"). At
  implementation time, re-read the CURRENT state (registers, model residency, receipts, ports, intervening
  decisions and commits) and re-evaluate whether it is still valid and still the best option; a better solution
  that has emerged — or a grounding fact that has gone STALE — is reported to the owner BEFORE implementing,
  never silently proceeding. D-3260 is the parent rule; this generalizes its scope.

<!-- ════════════════════════════════════════════════════════════════════════════════════════════
     CORRECTION ADDED 2026-10-29 (D-3176/D-3168): GEMMA IS NOT THE R5 REVIEWER.
     Appended (AGENTS.md is append_only per D824) — same mechanism as the blocks above.
     The stale lines this block supersedes (do NOT act on them): lines 134, 140, 141, 200 still
     route "code review" / "R5 partner" to gemma-4-E4B-it-MLX-4bit.
     ════════════════════════════════════════════════════════════════════════════════════════════ -->

- GEMMA IS NOT THE R5 REVIEWER (D-3176/D-3168). gemma-4-E4B-it-MLX-4bit was MEASURED and REFUSED as a
  reviewer: pass=False n=24 acc=0.7083 margin=+0.2083 false_approve=0.1250 (it approves 3 of 12
  unambiguous defects, over the 0.10 ceiling). The ONLY measured R5 gate passer is
  gpt-oss-20b-MXFP4-Q8: pass=True acc=0.9167 margin=+0.4167 false_approve=0.0000. The R5 reviewer seat —
  fast AND deep tier — is gpt-oss-20b-MXFP4-Q8 (config/r5_review_gate.yaml). This block supersedes the
  four stale "code review → gemma" references in the DELEGATE RULES and the corrected-routing table
  above. gemma-4-E4B remains valid ONLY for summarisation WITH source and STABILITY_FIRST; it is NOT a
  code reviewer and NOT the "R5 partner" for a Qwen generator.

<!-- ════════════════════════════════════════════════════════════════════════════════════════════
     WORKING RULE ADDED 2026-10-31 (D-3273 / BUG-1136): A VERDICT MAY NOT CLAIM MORE THAN ITS
     INSTRUMENT MEASURES. Appended (AGENTS.md is append_only per D824) — same mechanism as the
     blocks above. Derived from THREE measured instances in one sitting, across three subsystems.
     ════════════════════════════════════════════════════════════════════════════════════════════ -->

- A VERDICT MAY NOT CLAIM MORE THAN ITS INSTRUMENT MEASURES (D-3273 / BUG-1136). Every rail, verifier, gate and
  report states ONLY what its instrument actually measured, because an instrument measures a PROXY and the verdict
  is easily promoted to a FACT ABOUT THE SUBJECT. Three obligations:
  **(1) NAME THE QUANTITY** — the verdict says which observable produced it (a file LENGTH, a byte PREFIX hash, an
  engine LOAD FLAG, a tensor NAME SET), so a reader can tell a measurement from an inference.
  **(2) REFUSE RATHER THAN INFER** — when the instrument cannot decide the question asked, the answer is
  UNVERIFIED (an answerable third state) or a NAMED refusal, never the most plausible cause: a plausible-and-wrong
  cause sends the reader to the wrong subject and costs more than silence.
  **(3) THE REMEDY MUST BE REACHABLE** — a fault may prescribe only an act LICENSED in the very state it reports.
  A verdict whose remedy the system refuses by construction is a DEAD END, and a dead end teaches its reader to
  ignore the rail.
  Where the authority can be ASKED — the engine's own record, the loader with `strict=True`, a record-set
  comparison against the receipted bytes — ASK IT; never reimplement its rules in a second home (D-3034).
  **The three receipts, measured 2026-10-31, same mechanism in three subsystems:** `/v1/models` (a CATALOG with no
  load bit) reported a correct unload as `loaded=True` — BUG-1132/D-3271; a tensor-NAME bijection called a correct
  `mlx_lm.convert` 16 tensors short (mlx_lm renames per architecture, 141 → 357) — D-3058; `len(cur) < n` asserted
  "a truncation loses every record after the cut" about a rewrite with `LOST=NONE` — BUG-1135/D-3272.
  **WHY IT MATTERS MORE THAN A WRONG VERDICT:** a rail that fails on CORRECT behaviour spends its own authority —
  the next TRUE fault is read as noise, which is worse than having no rail at all (the BUG-257 shape inverted).
  This rule does NOT license a rail to weaken a check: refusing to infer is not declining to check. Where a
  question matters, the remedy is a BETTER INSTRUMENT (a poll to a deadline, a strict load, a record-set
  comparison), never a quieter verdict. Same discipline as D-3109, applied to a rail's own verdict.

<!-- ════════════════════════════════════════════════════════════════════════════════════════════
     WORKING RULE ADDED 2026-10-31 (D-3274): A CRITICAL/HIGH BUG IS PRICED AGAINST THE MARKET
     BEFORE IT IS PATCHED. Appended (AGENTS.md is append_only per D824) — same mechanism as the
     blocks above. Grounded in BUG-1118 and BUG-1141; applied to itself when BUG-1141 was logged.
     ════════════════════════════════════════════════════════════════════════════════════════════ -->

- A CRITICAL/HIGH BUG IS PRICED AGAINST THE MARKET BEFORE IT IS PATCHED (D-3274). The RED LOOP comes FIRST and is
  unchanged (D-3036: one named command, already RED, GREEN when fixed). This rule governs the FIX that follows it.
  **TRIGGER** — severity CRITICAL or HIGH, or ANY severity whose fix lands in a RAIL, GATE, RESOLVER or MEASUREMENT
  path: the four places a wrong shape is inherited by everything downstream. Four steps, each answered with a
  READING (D-3109), never a recollection:
  **(1) NAME THE CLASS, NOT THE SYMPTOM** — "a cold load is ranked as a turn", never "Qwen3-4B reads 4.0 s".
  **(2) ASK THE CATALOG** — the declared feeds (feed.opml topics, the NOT-YET-EVALUATED-RESEARCH register) plus one
  retrieval pass for a peer-reviewed technique or a mature implementer that solved this CLASS. Local LLMs CLASSIFY
  and RE-RANK what was RETRIEVED; they never recall facts (BUG-053: the LLM is a reranker, never a generator).
  **(3) CLASSIFY THE ANSWER** into exactly one of ADOPT / ADAPT / REFERENCE / REJECT **with its reason recorded**
  (D-3038), so a rejected precedent cannot be re-proposed from memory.
  **(4) PRICE IT** in lines, residents, rails and owner-gate — then take the CHEAPER of "fix + futureproof" and "fix
  now, improve later". The rule NEVER licenses rewriting a working path, and it never turns a bug fix into a refactor
  (C27 Zero Future Tax; do not over-engineer).
  **PROPORTIONALITY — the pass is a PRICE, not a ceremony.** MED/LOW: smallest correct fix, no pass. A class ALREADY
  codified (a working rule, a register row, a named precedent): cite that row and skip the search. A pass that finds
  nothing yields the RECORDED negative "NO BETTER TECHNIQUE RECORDED", never silence — the next reader inherits the
  negative instead of repeating the search.
  **WHY — this repo's most expensive defects were patched SYMPTOMS, not unpatched bugs.** BUG-1118 corrected the
  eviction threshold in one render while the class lived in three; BUG-1125 restored row identity in the CHECKPOINT
  while the RESOLVER kept reading a bench with no identity column at all (BUG-1141, found the day this rule was
  written). A fix that is not priced is a fix that will be paid again. Same discipline as D-3109, applied to the
  FIX rather than only to the finding.

<!-- ════════════════════════════════════════════════════════════════════════════════════════════
     BOOT STEP 4 SUPERSEDED 2026-10-31 (BUG-1157): THE LADDER'S WHOLE-SET VERDICT IS READ AT SESSION
     START, NOT ITS FIRST RED LINE. Appended (AGENTS.md is append_only per D824) - same mechanism as the
     blocks above. The line this block supersedes, quoted exactly, is:
       "4. Run: just health"
     ════════════════════════════════════════════════════════════════════════════════════════════ -->

- **BOOT STEP 4 IS `just health-boot`, NOT `just health`** (BUG-1157, owner word 2026-10-31). `just health` is a
  PREFIX ladder: it stops at the first non-zero line, so the first fault it happens to hit hides every line after
  it. MEASURED 2026-10-31 on this tree: the prefix reported **1** fault and the whole set reported **7**, and the
  line the prefix showed first (`resolve_route --check`, justfile:100) is precisely the one that blinds the other
  203. The whole-set instrument was never missing (D-2680/BUG-573/BUG-582 built it); **nobody invoked it**, and the
  boot sequence named the prefix. So:

  | when | command | why |
  |---|---|---|
  | session start | `just health-boot` | reads the RECORDED whole-set verdict, under a second: rc 0 green, rc 1 a red is recorded **and printed in full**, rc 2 UNKNOWN/stale and therefore FATAL (a session may not start in the not-knowing state) |
  | before a commit, and after any batch of changes | `just health-full` | the MEASUREMENT (657 s) this receipt remembers - and the only thing that can turn rc 1 into rc 0 |
  | a fast human read of the commit frontier | `just health-quick` | D-3263's curated ~8-10 s lane; it is NOT a substitute for either of the above |

- **WHY rc 1 IS NOT FATAL AT BOOT, and why that is not a quieter verdict (D-3273).** A RECORDED red is *knowledge*:
  the session is told the count and the lines, which is the opposite of blindness. What must never be reachable is
  starting a session on a stale or absent receipt (rc 2) - that is the state in which a person believes a ladder
  they have not measured. A known red is fixed by work; an unknown ladder is fixed by `just health-full`. If a
  future session finds rc 1 routinely ignored, the remedy is to fix the fault, never to weaken this line.


<!-- ════════════════════════════════════════════════════════════════════════════════════════════
     BOOT STEP 3 SUPERSEDED 2026-11-01 (BUG-1160): THE ENGINE IS STARTED, NOT ONLY CHECKED.
     Appended (AGENTS.md is append_only per D824) - same mechanism as the blocks above.
     The line this block supersedes, quoted exactly, is:
       "3. Run: python3 pipeline/omlx_watchdog.py --pre-stage"
     ════════════════════════════════════════════════════════════════════════════════════════════ -->

- **BOOT STEP 3 IS `bash pipeline/omlx_engine_guard.sh`** (BUG-1160, 2026-11-01). The watchdog CHECKED and started
  nothing, so a session that honoured the boot sequence could open onto a dead engine and fail every local turn
  with `Could not connect to localhost:11435` - MEASURED 2026-11-01 after a clean `Engine pool shutdown` at
  01:27:30. The guard is idempotent and is the DECLARED single-source starter (D-3007/BUG-802): it exits 0 and
  starts nothing when the engine answers `/health`, and brings the engine up when nothing does. So:

  | when | command | why |
  |---|---|---|
  | session start (boot step 3) | `bash pipeline/omlx_engine_guard.sh` | makes the engine EXIST; starts nothing when it already does (measured rc 0, "single-source preserved") |
  | after that, advisory | `python3 pipeline/omlx_watchdog.py --pre-stage` | the memory-trend check; rc 1 means a restart is ADVISED, never fatal |
  | engine appears hung | `just engine-guard` | the same guard behind a recipe name |

  A dead engine is not a network fault and not a provider fault: it is one missing invocation in front of a
  working engine, and the guard was already built for it. `pipeline/com.maxwell.omlx-engine.plist` also gains
  `StartInterval 300` so the guard is re-asked every 5 minutes; deploying a LaunchAgent stays a SYSTEM act
  (`bash pipeline/install_omlx_engine_agent.sh --confirm`), which is why boot step 3 exists at all.
<!-- ════════════════════════════════════════════════════════════════════════════════════════════
     OWNER-INSTRUCTION RULE ADDED 2026-11-03 (BUG-1227): AN INSTRUCTION THAT CAN SILENTLY NO-OP
     CANNOT REPORT THAT IT DID NOTHING. Appended (append_only per D824) - same mechanism as above.
     ════════════════════════════════════════════════════════════════════════════════════════════ -->

- **MANUAL INSTRUCTIONS END IN VERIFICATION, NEVER IN A WRITE** (BUG-1227, MEASURED 2026-11-03). The line
  `grep -q '^export NVIDIA_API_KEY=' ~/.zshrc || printf ... >> ~/.zshrc` was handed to the owner twice and was a
  NO-OP both times, because `temp/keychain_to_zshrc.py` had already created the line: it exited 0, printed
  nothing, and the two vendor refusals that followed (NVIDIA 403 "Authorization failed", ZAI 401 "身份验证失败")
  were reported as the owner's keys being bad. Fingerprints settled it: the pasted and the resident values had the
  SAME length and DIFFERENT sha256 prefixes (nvapi 70 chars, cbdc6a50 vs 1c2b233c; zhipu 49 chars, 38d0be89 vs
  2f6bee33), and only the owner's values answer (NVIDIA /v1/models 200 with an 8,160-byte catalogue; ZAI 200 on
  glm-4.5-flash and glm-4.7-flash). Every owner instruction I write therefore obeys three clauses:

  1. **NO `||`-GUARDED APPEND and no `>>` into a file the owner may already have edited.** Read the file, write the
     intended value UNCONDITIONALLY, read it back.
  2. **THE LAST LINE IS A FINGERPRINT COMPARISON, not an exit code.** Print `sha256(value)[:8]` of the LIVE value
     beside the sha8 of the INTENDED one; `identical=True` is the only success word. Silence is not success.
  3. **A CREDENTIAL CLAIM NAMES ITS CARRIER AND ITS DATE** — `${VAR}` in the environment, goose's secret store, or
     a file — because two carriers can hold different values of one name, and the ENVIRONMENT is the one that wins
     for a scrubbed child (measured two-sided 2026-11-03). The store's values for NVIDIA_API_KEY and ZHIPU_API_KEY
     did not authenticate that day: the door was right to read the environment, and the store is owner-owed.

  The failure this prevents is not a typo. It is an owner who did exactly what was asked, a command that said
  nothing, and an agent that reported the vendor's refusal as the owner's mistake (D-2957 one level up: SKIPPED IS
  NOT APPLIED).
- **TWO CARRIERS OF ONE NAME MUST BE RECONCILED, NEVER ASSUMED EQUAL** (BUG-1229, MEASURED 2026-11-03).
  A name can live in the ENVIRONMENT, in `~/.zshrc`, and in goose's keyring blob, and on this machine the three held
  DIFFERENT values with the same lengths. The door reads the environment; `scripts/cloud_route_health.py` reads the
  store; so the ladder reported two live rungs as AUTH/DEAD while the door could have used them. Reconciling is
  `python3 scripts/vault_sync.py` (report) then `--apply`, and the verdict is a READ-BACK COMPARISON. Never conclude
  "the credential works" without naming the carrier AND the date; never conclude it twice from one carrier.
- **`security add-generic-password` EXITS 0 IN FOUR MEASURED FAILURE MODES** (2026-11-03, all hit in one sitting):
  no tty and no stdin -> a ZERO-BYTE item, rc 0; `-w` with no operand -> two stdin prompts and a TRUNCATION at 128
  bytes, rc 0 (this cut a 677-byte store to 129 bytes); `-w -T /usr/bin/security` -> `-w` consumes the next argument
  and stores the literal "-T", rc 0; only `-w <payload>` as the LAST argument stores all 677 bytes. AND the payload
  then rides in argv, readable by any local process polling `ps` - a declared limitation, owed a SecItem* fix.
  The rule that caught it: THE LAST LINE IS A COMPARISON, NEVER AN EXIT CODE (BUG-1227 rule 2).
- **AN ENDPOINT THAT PASSES A BOGUS KEY IS NOT AN AUTHENTICATION INSTRUMENT** (BUG-1230, MEASURED 2026-11-03):
  NVIDIA's `GET /v1/models` answers 200 with NO Authorization header at all, so "200 + 8,160-byte catalogue" was
  recorded as proof that a key authenticated and could never have failed. Before quoting any pass, run the same call
  with a deliberately invalid key: if it also passes, the instrument is measuring nothing (D-3273).

- **A LEDGER APPEND IS A READ-MODIFY-REPLACE, SO IT NEEDS A CROSS-PROCESS LOCK — AND ITS CONTROL NEEDS A
  NULL BASELINE** (BUG-1234, MEASURED 2026-11-04). `write_guard.append_lines/append_rows` composed `pre + suffix`
  and `os.replace`d it with no exclusion at all: two writers each composed from a pre-image the other had already
  superseded, so the second replace silently DROPPED the first's rows while BOTH writers' `suffix_faults()` passed —
  each compared its own result with its own suffix. MEASURED: 4 processes x 25 appends -> **38/100 rows survive**
  unlocked, **100/100** through the lock. Any append control that cannot show its own failing baseline has proven
  nothing (D-3273), so the control answers UNMEASURED when the unlocked run loses no rows. The ONE lock shape is
  `write_guard.ledger_lock(path)` keyed on sha256(resolved path) under `temp/locks`; `doc_append#locked` calls it.
- **A NAME DERIVED FROM A SECOND-RESOLUTION CLOCK IS NOT A UNIQUE NAME, AND A NAME IS NOT A CLAIM** (BUG-1233,
  BUG-1237, MEASURED 2026-11-04). Two fan-outs started in the same second shared ONE stage directory, so two
  children wrote their briefs into one `AGENTS.md` and the birth reader — which joins a session to its stage BY PATH
  — could attribute either child to the other's provider; and two pre-images of one artifact in one second resolved
  to one path, so the second write DESTROYED the rollback copy the first existed to keep. The parallelism dimension
  belongs IN the name (pid for a process, microseconds for a clock), and a stage that already holds a DIFFERENT
  brief is refused rather than overwritten. Still open under this rule: `MAXWELL_RUN_ID` (BUG-1239) and five fixed
  `.json.tmp` publishers (BUG-1240).
- **A VERDICT FOUND BY POSITION IS A CLAIM ABOUT CONCURRENCY; FIND IT BY IDENTITY** (BUG-1235, MEASURED
  2026-11-04). The door proved its own filing by comparing the ledger's LAST line with the row it had just offered —
  so a sibling's row landing after it turned a perfectly intact filing into a FALSE cannot-measure, and the failure
  got likelier the more parallel the harness became. Match the row on its own identifying cells (ts + answer hash +
  subject). The same shape, one layer up: BUG-1241 nearly became "the two wires disagree" because the measurement
  varied model AND wire at once.
- **NEVER ASK THE OWNER TO RE-MINT OR RE-PASTE A CREDENTIAL THAT MEASURES LIVE** (2026-11-04, owner word:
  "if it worked I wont giv again new keY"). MEASURED twice in one sitting on a key-checked completion path with a
  deliberately bogus key as the baseline: F0 groq 200 in 0.12 s, F1 nvidia 200 in 4.16 s, F2 zai 200 in 0.89 s. The
  repo's own question was never "does the key work" — it was "an older value of one vendor key still authenticates
  after the carrier moved", which is a RESIDUAL EXPOSURE and a VENDOR-CONSOLE act, i.e. an OWNER DECISION. Rotation
  cannot be performed from here, so an entry that stays OPEN can only ask the owner again for something they already
  declined. Record the residual and the date, name the carrier, and re-measure — never re-ask. BUG-1231 is CLOSED on
  exactly this reasoning, with the residual kept in the text rather than tidied away.
- **A DECLARED RULE WITH NO READER IS A PREFERENCE, AND IT IS READ AS A CAPABILITY** (BUG-1241, MEASURED
  2026-11-04). Three rung `breakers` blocks had declared "step to the next MODEL on this tier" since 2026-11-01 and the
  door executed it ZERO times — it read `models[0]` and reported the breaker, so `--provider zai` said DEAD while the
  same account answered on its other declared model in 3.53 s. When a config block states a rule in prose, ask which
  function reads it. "Nothing reads it yet" is the finding; the fix is a reader, not a new declaration.
- **A RETRY MAY NOT BE A SECOND DRAW FROM THE SAME QUESTION** (BUG-1241). A model fallback fires on TWO
  half-conditions together: the attempt produced NO ANSWER **and** its fault text carries a mark the rung DECLARES.
  Retrying a run that answered is answer-shopping — drawing again from one question and keeping the draw you like —
  and no mark can justify it. An unlisted fault does not fall back either: stepping past a fault nobody declared is a
  guess wearing a retry's clothes.
- **A VERDICT ABOUT A RUN IS NOT A VERDICT ABOUT THE TASK** (BUG-1244, MEASURED 2026-11-04, first three-way wave).
  `answer_state: ANSWERED` says the TURN ended in a text block; it says nothing about the text answering the question.
  MEASURED: a free child called a builtin `load_skill` tool and its 2,303-char "answer" WAS the skill dump — filed
  honestly and read as success. Whenever a harness word is promoted into a claim about work, name the two subjects
  separately; when they are the same word, the promotion has already happened.
- **WHEN A FILE HITS A SHRINK-ONLY SOURCE CAP, THE CAP IS TELLING YOU WHERE THE SEAM IS** (BUG-1241/T-221, 2026-11-04).
  `scripts/check_free_tier_delegate.py` went from 93,914 to 102,015 chars with a needed behaviour fix, against a
  100,000 cap that may not move. Trimming the comments first did NOT fit (100,419) — and that attempt is worth
  remembering: prose is not the seam, it is the padding. The cap's own remedy is a split, and the honest seam is the
  part that is PURE by construction (no network, no write, no clock): `scripts/lib/free_fanout_plan.py`, re-exported by
  the door so every caller still names one door. Measure the headroom BEFORE writing, not after the rail refuses.

- **A CITATION MUST RESOLVE TO A CELL, AND A CELL MUST NAME ITS INSTRUMENT** (BUG-1245, MEASURED 2026-11-04).
  Ladder §10 found the R5 seat's headline triple (`0.9167 / +0.4167 / 0.0000`) pointing at ONE receipt row that
  carried no `cfg_fp`, no instrument fingerprint and no `rate_unit`; the same model on the identifiable cell
  reads `0.8750 / +0.3750 / 0.0833`, and for the unidentifiable one nobody can say whether that one-item gap is
  the model or the grader. Hence, in escalating strictness: (i) a seat cites a CELL — receipt, gate, model, ts —
  never a bare number, because a number three unrelated measurements can produce identifies none of them (the
  identical triple also sits on `plan_quality` for two other models); (ii) a cell is citable only when BOTH
  identity keys are present (`cfg_fp` AND `instrument_sha256_16`) and, for a NON-ZERO rate, `rate_unit`
  too — a ZERO rate is unit-invariant (0/24 == 0/12) and needs no unit, which is arithmetic, not a loophole;
  (iii) an identity that was never captured is a STATE (`ABSENT_BY_VINTAGE`, with the boundary measured from
  the receipt's own append order) and NEVER a back-filled value, because inventing a fingerprint is the exact
  failure the fingerprint exists to prevent (D-3273); (iv) the cell keeps its place in the receipt (R-D410) and
  a stamped cell NAMES the identifiable SUCCESSOR so a reader is routed, not merely warned; (v) the schema
  arrives in STAGES, so a cell with one key is `PARTIAL`, never `ABSENT` — the first version of this state
  machine understated 5 half-identified rows, and a state that understates the record is a state that lies.
  Census it leaves behind: 4 of 36 gate cells in this tree can name their instrument.

- **A TEMP NAME MAY NOT BE DERIVED FROM ITS DESTINATION, AND A CONTROL MUST BE ABLE TO CONTAIN THE DEFECT**
  (BUG-1240, MEASURED 2026-11-04). Twenty-two sites composed a temp name FROM the destination with a constant
  suffix (`path.with_suffix(".json.tmp")`, `str(path) + ".tmp"`, `path.with_name(name + ".tmp")`) and then renamed
  it into place. The rename is atomic and the WINDOW is not: two runs share the name, run B's temp file can be the
  very bytes run A publishes, and an artifact carries another run's content while BOTH processes report success.
  Hence: (i) a temporary-beside name is chosen in exactly ONE place, `write_guard.temp_beside()` (`mkstemp` in the
  destination's own directory), because "we remembered to make it unique" is not a property a 22-site class can
  hold; (ii) the rail that guards the class must be able to FIRE — self-controlled on every run, since a detector
  that only ever saw a clean tree reports "0 faults" for a pattern that matches nothing (BUG-492); (iii) its
  exemptions are MEASURED, not assumed (`mkstemp(suffix=dest.suffix + ".tmp")` is safe — mkstemp adds randomness —
  and refusing that shape would have been a false RED that spends the rail's authority); (iv) a rail must be able
  to tell a CONTROL from a defect or it teaches people to hide the shape it exists to find — the null baseline
  must CONTAIN the bad shape, so a line may declare itself with `# noqa: BUG1240 - <reason>`, and a bare marker is
  not a reason; (v) count SITES, never shapes: `path.with_suffix(path.suffix + ".tmp")` composes two shapes and the
  first version of the detector reported 30 faults for 22 sites — the BUG-1198 defect (one number, two
  populations) inside the very rail written to retire such numbers; (vi) a cited measurement lives in the TREE, not
  in gitignored `temp/` — a number whose instrument cannot be re-run is a claim, and this one's first committed
  instrument computed its destination at import time, so under `spawn` no two children shared one and the control
  arm passed for the wrong reason (only the third exit state, CANNOT MEASURE, caught it).
  Census it leaves behind: 22 sites in 21 modules are fixed; **5 still build their DESTINATION from a
  second-resolution timestamp** (two runs in one second overwrite each other — BUG-1239, OPEN), and
  `just temp-census` prints them by name.

- **AN ID IS MINTED FROM THE REGISTER, AND THE FACE MUST REACH IT** (BUG-1242, FIXED 2026-11-04). The next free id is
  read from `config/decisions.yaml` (`grep '^- id: D-'`), NEVER from the last entry of `DECISION-LOG.md`: the register
  is appended by a mint and the log is its rendered face, so the two agree only if every mint also renders. This
  already bit once — a mint taken from the log produced D-3289 while the register held it, so one id named two
  different decisions across two faces. And the rail that was supposed to catch it asserted the WRONG property:
  membership ("every id the log names exists") is SATISFIED by a lagging log, so the join had to be ORDER — the
  highest id the log names must reach the register's highest. Its first live run refused a commit for a minted
  D-3305 that never reached the face. Two habits follow: read the id from the register, and when a bug proposes a
  rail, check that the rail's assertion FAILS on the bug's own case before writing it.

- **A FIX IS VERIFIED WHERE IT RUNS, NOT WHERE IT WAS WRITTEN** (BUG-1240's follow-up, MEASURED 2026-11-04). Twenty-two
  files gained `from scripts.lib.write_guard import temp_beside`; the smoke test ran `python3 -c "import ..."` from the
  repository root, where `''` on `sys.path` makes the package resolve, and passed 21/21. The health ladder runs each
  door as a FILE — `python3 scripts/x.py` puts `scripts/` on `sys.path`, not the root — and SIX of them died at import
  the moment the ladder opened them. So: (i) prove an import from a NEUTRAL cwd (`cd /tmp`, load the module by path),
  because the root is the one directory where the mistake is invisible; (ii) a door that needs the root inserts it
  before the import and annotates `# noqa: E402` with the reason (the repo's own idiom); (iii) a module with relative
  imports (`pipeline/acquisition/mirrors.py`) cannot be run as a file at all, so it is not a door and its importer
  supplies the path; (iv) after any change to a ladder subject, run the LADDER (`just health-full`), because the rails
  that would have caught this are the ones the change touched.
  ALSO MEASURED, and it cost two false REDs in one scan: **run the ladder with the SYSTEM directories on `PATH`**
  (`/usr/sbin:/sbin` included). Without them `lsof` does not resolve, `guard_stacks_single_source.py` reads "no
  listener (server down)" for servers that are up, and `check_seat_claim.py` reads the live hardware as NOT RECORDED.
  A fault is re-run by hand before it is believed — 8 reported faults were 3 real and 2 measurement artifacts, and the
  artifact count would have doubled had each been "fixed" instead of re-measured.

<!-- ════════════════════════════════════════════════════════════════════════════════════════════
     CORRECTION ADDED 2026-11-07 (D-3370 / D-3284 / D-3285): THE DELEGATE SEAT IS PAID custom_deepseek,
     SO THE BAN ON IT IS SUPERSEDED. Appended (this file is append_only per D824) — same mechanism as the
     DELEGATE-002 and D-3176 blocks above. The lines this block supersedes, quoted exactly, are:
       "- ALWAYS specify provider and model: delegate({provider: "maxwell_omlx", model: "..."})"
       "- ❌ NEVER use custom_deepseek: reasoning_content passthrough bug (DELEGATE-001)."
     ════════════════════════════════════════════════════════════════════════════════════════════ -->

- **A STANDING RULE THAT CONTRADICTS A RATIFIED SEAT IS A TRAP, NOT A SAFEGUARD (2026-11-07).** This file is read by
  every session and "binds every turn", and until today it carried a blanket prohibition —
  *"❌ NEVER use custom_deepseek"* — against the provider that **two hosting seats now declare as their PRIMARY**:

  | seat | declared primary | where |
  |---|---|---|
  | conductor | **PAID custom_deepseek / deepseek-flash** | `config/escalation_policy.yaml#role_assignment.seats.conductor` |
  | delegate | **PAID custom_deepseek / deepseek-flash** — "the CONDUCTORs own host, inherited by DECLARATION now rather than by the client" | `...#seats.delegate`, ratified by **D-3370** (owner word 2026-11-07, T-358 option C) |

  **THE CONTRADICTION WAS LIVE, NOT THEORETICAL.** This very sitting is BORN on `custom_deepseek`
  (`just health-boot`: "tier PAID", "born on custom_deepseek, session 20261107_1") because the conductor seat has
  lived there since D-3284. And the session handoff that opened it had to spend a section saying *"STAY ON
  custom_deepseek — do NOT switch the sitting to maxwell_omlx"*, i.e. a prior session had to instruct its successor
  to disobey a rule that binds every turn. A rule a handoff must talk you out of is worse than no rule: it trains
  the reader to discount this file.

  **WHAT IS SUPERSEDED, AND WHAT IS NOT.** DELEGATE-001 is not declared "not real". It was ONE observation of a
  `reasoning_content` passthrough on ONE model/wire on 2026-07-26, and it is retired as a BLANKET BAN for three
  measured reasons: (i) the seat table is the ONE home of who may be called for what (C12) — a prose list in this
  file was a SECOND home, and the two disagreed, which is the defect; (ii) `custom_deepseek` is now the measured
  incumbent of BOTH hosting seats, and the journal holds **10 paid delegated runs at 0.0016…0.0519 USD (mean
  0.02954)** that completed without the passthrough symptom; (iii) the exposure is already bounded at the point of
  spend — `config/agent_surface.yaml#logging.per_run_cost_ceiling_usd` refuses a run above the ceiling at `start`
  (D-3370). **If the symptom returns it is still a fault**: a run whose only output is `reasoning_content` with an
  empty `content` is the shape to file (BUG-836 limb 2 is the measured instance on a different model), and this
  block licenses no exception to that.

  **THE FORM THE RULE NOW TAKES — ROUTE BY SEAT, NOT BY PROSE.** A delegate is chosen by
  `config/escalation_policy.yaml#role_assignment.seats` (which names a seat's primary, its fallbacks, its
  `proprietary` flag and whether it may host a session), and the run is declared to
  `scripts/delegate_journal.py start --purpose … --model … --may-write … --budget-s …` before the call. The
  superseded line *"ALWAYS specify provider and model: delegate({provider: "maxwell_omlx", …})"* is retired for the
  same reason: it hardcoded ONE provider in the instructions a session reads, so a seat change could not reach it —
  which is exactly how the two faces drifted apart. **Never restate a seat in prose; name the seat.**

  **WHAT THIS BLOCK DOES NOT LICENSE, AND THE HALF THAT STILL BITES.**
  1. It does not license a LOCAL session host. `seats.conductor.no_local_fallback` and
     `seat_invariants.local_may_host_a_session: false` stand, measured (D-3284 §2a: 3.81 h of engine wall clock,
     245 completions, 0 commits, 19 compactions). "Use custom_deepseek" never meant "or use local instead".
  2. It does not lift the per-run cost ceiling, the `may_write` overlap refusal, or the requirement to declare a
     run before it starts (D-3036: an act that leaves no trace did not happen).
  3. It does not touch the other stale lines in the `DELEGATE RULES` block, which the DELEGATE-002 and D-3176
     blocks above already supersede (gemma as code reviewer; Qwen3-Coder as single-shot-only). Those remain
     history with their corrections beside them, which is the point of an append-only file.

  **WHY THIS IS A CORRECTION AND NOT A DELETION.** The provenance is the finding: a 2026-07-26 observation was
  promoted into a permanent prohibition in the one file that binds every turn, and it survived four months because
  nothing joined this file to `config/escalation_policy.yaml`. The remedy this file's own D-3262 rule implies —
  re-examine a standing statement against current state before acting on it — is now applied BY the reader: when a
  line here names a provider, a model or a tool, ask the seat table and the config whether it still says so.
<!-- ═══════════════════════════════════════════════════════════════════════════════════════════════════════════════════
     RULE ADDED 2026-11-15 (owner word: "from now on codify: whenever there is youtube, use the youtube transcript
     extension automatically"). Appended, not inserted: this file is append-only and its history is the finding.
     ═══════════════════════════════════════════════════════════════════════════════════════════════════════════════════ -->

**RULE (2026-11-15, owner word) — A YOUTUBE LINK IS TRANSCRIBED, NOT SUMMARISED, AND THE ID IS VERIFIED BEFORE THE TEXT IS TRUSTED.**

Whenever a message, a feed item, a research door, a handoff or a TODO names a YouTube URL, the session calls
`youtubetranscript__get_transcript` on it BEFORE making any claim about its content, and records the transcript's own
`title` beside the disposition. "I know what that talk says" is the same failure as "I know that id exists": both are
prose pretending to be evidence (D-3273, D-3518).

**AND THE ID IS VERIFIED, because a transcript fetched for the wrong id is indistinguishable from a transcript of the
right one.** Feed titles and video ids are DIFFERENT lists, and zipping them by eye or by `paste` is a hand-rolled join —
MEASURED 2026-11-15: an off-by-one pairing over `videos.xml` (whose first `<title>` is the CHANNEL's name) produced a
false accusation against the instrument itself, which `youtubetranscript__get_video_info` then disproved by returning the
right uploader and duration. So: `get_video_info` FIRST, `get_transcript` second, and quote the title the instrument
returns rather than the one on the page. (This is the fourth appearance in one day of the same shape — a local join
standing in for the reader that owns the join. See D-3518 clause 5.)

**WHAT A TRANSCRIPT EARNS.** A transcribed talk is a SOURCE, not a verdict: it is dispositioned row-by-row against NAMED
residents (`governance/NOT-YET-EVALUATED-RESEARCH.md`, R-<n> namespace), each row carrying ALREADY PRESENT / ADOPT (with
the task or decision it becomes) / REFERENCE / REJECT, and any number the talk quotes is attributed to the talk and never
restated as a measurement on this repository. A talk that cannot be transcribed is DISPOSITIONED BY TITLE ONLY, and says
so - an untranscribed talk may not produce an ADOPT.

**RULE (2026-11-16, owner word "I approve your grokbot recommendations") — THREE STANDING RULES THAT NO RAIL CAN
ENFORCE, taken from the only engineering artifact in the grokbot ecosystem
(`governance/evidence/GROKBOT_EVALUATION_20261116.md`, census of 1,250 repos, one ADOPT).**

Each of these is a rule because it is an *agent behaviour*, not a repository state: a rail can read a file and cannot
read the hand that wrote it. They are therefore carried here, where the session reads them, not in a rail.

1. **URGENCY DOES NOT LOWER THE BAR.** An urgent request is answered with the same measurement, or with an explicit
   statement of WHICH step was skipped and why. A remedy that names a command but not its SIZE is a skipped step
   wearing the costume of an instruction (the shape that produced BUG-1519: `--record <model>` at the declared 2,048
   tokens can never enter a role measured at 26,214, so the seat stayed UNCALIBRATED however many times the owner
   ran it). Corollary, learned here rather than read: *urgency is highest exactly when the owner is waiting on
   something they cannot verify themselves, which is when a skipped step is least likely to be caught.*
2. **A MESSAGE IS NOT EVIDENCE.** A fix is announced only with the rc and the reading that shows it — never with the
   intention that it now works. This repo already has the mechanical half (`rc=2` is loud, never a pass; BUG-457) and
   the governance half (a claim is a receipt, not a commit message); the rule exists because the *phrasing* leaks
   first. "Done" is a claim; `rc=0 + the reading` is a fact.
3. **A CONTROL SURFACE HAS A BUDGET.** Every new rail, role, register or gate must name what it RETIRES, or which
   declared tier it joins, in the same act that adds it. Growth without retirement is how 156 ladder subjects, 13
   families, 1,619 decisions and 1,362 bugs became a map nobody holds in one head — each session re-derives a
   fraction of it, which reads as slow progress and is actually un-held context. This is the third independent
   argument for **T-447** (tier the ladder into fast/slow with two receipts) and the first from outside the repo.

**AND ONE RE-RANKING, ON OUTSIDE EVIDENCE (not a new rail).** Their antipattern #13 — *"the launch-day path wasn't
the tested path"* — is a red this repo already carries and has been treating as one of twenty:
`scripts/check_boundary_rehearsal.py` (53.5 s, rc 1) exists precisely to exercise the WRITE BOUNDARY AT A REAL
COMMIT. A boundary green in rehearsal and red in production is the failure they spent a launch day on, so that red is
re-ranked to the **top five** of the set, above every prose red, without adding a control.

**RULE (2026-11-16, owner word "why the fuck is it not codified that long sessions are automatically caffeinated")
— EVERY ACT THAT OUTLIVES THE IDLE-SLEEP TIMER HOLDS A POWER ASSERTION, AND IT GETS ONE FROM THE ONE READER, NOT
FROM MEMORY (BUG-1526, D-3313).**

The failure this closes, with its timestamp: a 493 s reviewer draw finished at 02:24 and the sitting was severed at
02:30 by an idle sleep. `config/rail_registry.yaml#keep_awake` had declared `caffeinate -dimsu -w <pid>` since D-3313
— so the rule was WRITTEN and the COVERAGE was three readers, none of them the longest act
(`tools/model_eval_suite.py`: a gate is ~500 s and a re-bench 1,142-1,288 s; `hardware_calibrate --record`: minutes
per model). A rule that each new long act must REMEMBER to join is a convention.

  * **the mechanism**: `scripts/lib/keep_awake.py#hold()` — one reader of the declared block, bound to this pid so
    the assertion cannot outlive the act, a LOUD note when the declaration is absent, and a RAISE when the file or
    the interpreter cannot be read (a silent "none declared" is the C16 shape). Any new act measured in minutes
    calls it; `run_ladder.py` still carries its own copy over the same block (T-451 consolidates it).
  * **the boundary**: an assertion is for MEASURING and SCANNING acts, not for a reading act — a `--check` that
    pins the display awake for a rail scan is the same defect from the other side.

**AND THE COMPANION RULE, learned in the same hour: NEVER A BARE `python3` — THE DECLARED INTERPRETER
(`config/pipeline_config.yaml#run.python_bin`) OR `just` (BUG-607, BUG-1001/BUG-375).** A fresh shell after a logout
resolved `python3` to `/usr/bin/python3` (framework 3.12, no pyyaml) and lost homebrew's `just` entirely, so every
bare invocation in that shell read a DIFFERENT TREE than the one the config declares — MEASURED 2026-11-16: the
first draft of the new keep-awake reader answered "no declaration" for a registry that declares one, because `yaml`
was simply absent from the interpreter that ran it. The environment is not a detail of the command; it is part of
the instrument, and an instrument that changes with the shell produces verdicts about the shell.

**AND THE RULE THAT REPLACED IT ON 2026-11-16, ON THE OWNER'S CORRECTION: THE RULER MUST BE THE ADOPTED ONE
(BUG-1529, HARNESS-GRADE, D-3526 — D-3525 was WRONG and is SUPERSEDED).** D-3525 said "an RC may measure, never
qualify" and made `qualifying_classes: [final]` load-bearing. On THIS machine that withholds **every** qualification,
permanently: `0.8.0rc1` IS the engine (plist `CFBundleShortVersionString`, `CFBundleVersion 3731`), it is what every
dependency was deliberately moved onto, and no final build is scheduled. The error in one line: it classified the
ruler by **upstream's release label**, which answers the vendor's question, not ours — *is this the instrument we
adopted, and is it the one installed?*

  * **the rule is ONE ENFORCED CONJUNCT in one function**, `scripts/lib/calib_reading.py#seat_status`:
    **(a) LEGITIMACY — ENFORCED** — the verdict's ruler IS the ADOPTED ruler. **(b) CURRENCY — DEFERRED as a task
    row in the D-3526 commit, NOT dropped** — the verdict's ruler must *also* be the LIVE one (stale evidence welds a
    current speed cell to an old accuracy cell = the BUG-1515 false pretence). It waits because applying it needs the
    live engine at a call site inside `hardware_calibrate.py`, which is over the review cap: FOUR measured attempts to
    review that one-line cross-file change returned two INSUFFICIENT and two REJECT, both naming the same blind spot
    (a diff reviewer cannot see the callee). Overriding the reviewer or raising the cap are the two bypasses this tree
    refuses by name, so (b) lands with T-451.
  * **the declaration**: `config/hardware_profile.yaml#qualification.adopted` — `{version, build, adopted_on, why}` —
    is the **one** home of "which instrument this harness uses". An instrument becomes ours by an **owner act recorded
    in config**, never by being installed. `qualification.class_marks` stays, but only to (i) make an *unclassifiable
    adoption RAISE* and (ii) NAME the instrument's class in every refusal. The class is no longer a gate either way
    (D-3525 also had `final` bypassing its own allow-list — an allow-list that was never authoritative).
  * **the visible consequence**: a gate PASS on a non-adopted or non-live ruler still SELECTS the seat and reads
    PROVISIONAL with `gate_ruler` naming the reason **and the remediation**. Emptying the seat was REFUSED as option
    (C): that is the outage the rule exists to prevent. `gate_ruler` is EMPTY on success — a non-empty cell means
    "this ruler could not qualify this seat".
  * **the asymmetry that matters in any claim**: over-claiming is a FAULT, under-claiming is a NOTE.
  * **a face where NO seat is QUALIFIED now SAYS SO**: `scripts/check_seat_claim.py#qualification_census` prints
    "NO SEAT READS QUALIFIED" on every run. A mass demotion is indistinguishable from a hard measurement, and that
    ambiguity is why a wrong rule survived a sitting. A NOTE, not a fault — a zero-qualified face is correct minutes
    after any engine change, and a rail that must be skipped is not a rail.
  * **THE TRANSFERABLE LESSON — A CONTROL MUST SPEAK ABOUT THE WORLD THIS HOST IS IN.** D-3525's only live-config
    control asserted `qualifies("0.7.3") and not qualifies("0.8.0rc1")`: **green on a machine that has never run
    0.7.3.** Where a rule is about a declaration, control it against the declaration actually in the tree (does it
    name a ruler? is it classifiable? does it admit ITSELF and refuse everything else?), not against a plausible
    fiction. Both conjuncts are now controlled independently against two declarations, because a set where both fail
    together cannot tell the rules apart.
  * **how to apply it without re-deriving anything**: when a verdict looks worse after an engine change, ASK THE
    RULER FIRST — `python3 scripts/measure_ruler_noise.py` before any ceiling, model or fixture is discussed. The
    order of suspicion is ruler, then fixture, then model. AND IF THE RULER IS FINE, the next question is CURRENCY:
    is the evidence from the same build we are running? A label is not a measurement — RULER_NOISE measured this RC
    reproducing 48 of 48 item verdicts byte-identically across two registered draws.

**NEW, MEASURED 2026-11-16, AND IT COSTS ONE FLAG: A `--scope diff` VERDICT MUST BE HANDED THE FILE'S OWN INTENDED USE
(BUG-1531 / T-453).** On `scripts/hardware_calibrate.py` — over the 100,000-char cap, so its ONLY reviewable scope is a
diff — the SAME staged digest `b709a0165fb2b440` drew **INSUFFICIENT** alone and **APPROVE** with
`--context-file` carrying the module's own header docstring, extracted verbatim by `ast` rather than written by hand.
The reviewer's own words explain why: *"a substantive behaviour change that must be reviewed in the context of the
script's intended use."* A diff shows WHAT moved; it cannot show WHAT THE FILE IS FOR.

  * **so**: before drawing a diff-scope verdict, write the target's module docstring (plus the docstring of the
    function the diff touches) to a temp file and pass it with `--context-file`. Extract it mechanically —
    `ast.get_docstring` — never retype it, because a hand-written summary of intent is advocacy, and advocacy is how a
    review becomes theatre.
  * **and do not re-roll a reviewer until it agrees.** The same file drew two INSUFFICIENT and two REJECT across four
    attempts on a ONE-LINE cross-file change; each named a real blind spot (a diff cannot see the callee's signature
    either). The honest exits are: supply the missing context, SHRINK the change, or split the file under the cap
    (T-451). Overriding a reviewer or raising a cap are the two bypasses this tree refuses by name. When the change
    cannot be made reviewable, DEFER it as a named residual with its reason measured — that is what (b) CURRENCY did
    in D-3526, and a named residual is a debt, never a silence.

**NEW, OWNER'S WORD 2026-11-16 (BUG-1539 / D-3530): A RECOMMENDATION BETWEEN OPTIONS ARRIVES WITH ITS A/B READING
ALREADY RUN.** Two recommendations went to the owner in one sitting on argument alone — one asserted a clause had
been deleted without grepping the file that carries it, the other proposed a rail without measuring what it would
convict (the first two drafts fired on 191 and then 23 live sites).

  * **so**: before a lettered option reaches the owner, STATE the discriminator — the one reading that separates the
    options — and RUN it. Free readings (a grep, an `ast` pass over the tree, a ledger reader, a fixture drive at 0
    model calls) are always run first; where it costs, quote the price and run the CHEAPEST discriminating arm first.
    Quote the reading beside the option, with its population.
  * **and publish the negative reading.** The draw that refuted "the criterion is diluted" (same three items
    approved, clean side collapsed to 0.2917) closed a road that would otherwise have cost a week of rewording — it
    is a result, not a failed test.
  * **where no reading exists at any price**, propose the option as UNCALIBRATED in that word (D-3189 limb c) and
    name why. The rule is about the ORDER of the recommendation and its reading, not a demand to test everything.

**NEW, MEASURED 2026-11-16 (BUG-1548 / D-3533): A SECOND MODEL IS ASKED FOR ITS FLIP, NOT FOR ITS VOTE — AND A PAIR
IS WORTH THE WALL CLOCK IT SAVES PLUS THE FALSIFIER IT FORCES, NEVER ITS AGREEMENT.** The owner asked for a parallel
cheap+capable A/B "if it is smart, reliable and futureproof". It was TESTED on a live remedy choice, not argued: one
byte-identical brief, both halves launched together, gemma-4-E4B-it-MLX-4bit 15.8 s and gpt-oss-20b-MXFP4-Q8 22.1 s
against a serial sum of 37.8 s — 1.7x, with the cheap half costing ZERO wall clock. Both returned VERDICT A, and
**BOTH FLIP LINES NAMED OPTION B**: the field each model nominated as its own falsifier carried the information, and
the agreed verdict was the one their own falsifier contradicted.

  * **so**: a two-model sitting asks for VERDICT / WHY / **FLIP**, and the FLIP is what gets read. Two models that
    agree have given ONE answer, not two — agreement is a statement about the BRIEF, not about the world.
  * **and the width is only free across DIFFERENT resources.** D-3319 measured ZERO wall-clock return for two
    SAME-resource deep reviewers (`concurrency.reviewers_in_flight: 1` is still the R5 seat's value and is NOT
    reopened — a generator is never its own verifier, R5). 1.7x is for two DIFFERENT models whose halves do not
    contend. Both readings are true; do not quote one against the other.
  * **the CLOUD half of the owner's idea is bounded by law, not taste**: C3 + D-3434 + `check_free_tier_delegate.py`
    allow a free-tier call to carry only INVENTED fixture material, and refuse a brief taken from inside the tree —
    a governance decision about this repository IS such a brief. The instrument for a legitimate cloud comparison
    already exists (`scripts/run_free_tier_superiority.py` + `scripts/check_free_tier_superiority.py`); it lacks
    CELLS, not machinery, so do NOT build a second one beside it (BUG-1544's rule). Nearest cell to grow: T-449.
  * **when NOT to use a pair**: a pair is not a substitute for a reading. If a deterministic test can separate the
    options, that is D-3530's rule and it comes FIRST; the pair is what remains when the discriminator is a
    judgement. And two agreeing models are never evidence that a claim about the tree is true.

**CORRECTION, MEASURED 2026-11-16 (D-3534, on the owner's word): THE CLOUD FREE RUNG WAS ACTUALLY SAT, AND WHAT IT BUYS
IS SUBSTITUTION, NOT WIDTH.** The block above (D-3533) codified the LOCAL pair and left the cloud half unmeasured. It is
measured now, through the DECLARED door and on the only material a free rung may legally see (an INVENTED fixture):
`run_free_tier_superiority.py --rung F0_groq_free --fixture substep_plan --baseline gpt-oss-20b-MXFP4-Q8 --apply` ->
`openai/gpt-oss-20b` **score 1.0000 at 0.84 s/item** vs `gpt-oss-20b-MXFP4-Q8` **0.8333 at 7.90 s/item**, n=12, same
day, same `ifp`, 24 rows written, `check_free_tier_superiority.py` still resolving F0 PROVEN (and F1/F2 UNPROVEN, refused).

  * **the arithmetic that corrects D-3533's rule 3**: a pair costs `max(t_A, t_B)`, so the saving is the CHEAPER half.
    Cloud + local here: 96 s serial -> 86 s paired = **1.09x**. Two local models in D-3533: 37.8 s -> 22.1 s = 1.7x.
    Both true; the difference is ASYMMETRY. With a 9x faster cloud half, pairing is worth ~10% — so do not buy a pair to
    be faster. **Route the substep to the PROVEN rung instead** (that is 9.4x faster AND better here), and keep the
    local model for work that needs sovereignty or judgement.
  * **when comparing models for speed, compare PER-ITEM MEDIANS** — pair wall clock can only ever hide the slower half.
  * **the free rung's boundary did not move**: C3 outranks C1, `tools/eval_seat_fixtures.py` is the only legal material,
    `check_free_tier_delegate.py` refuses an in-tree brief, and the R5 seat stays one family at `reviewers_in_flight: 1`
    (a generator is never its own verifier, R5 — and a free rung may not read the material R5 judges). A prompt over the
    8K TPM wall goes to F1; it is NEVER trimmed to fit, because a truncated prompt is a wrong answer presented as a right one.

**STANDING PROTOCOL, MEASURED 2026-11-16 (D-3535, owner's word "run with the most capable free tier api models
parallelly from now"): THE A/B SITTING IS A PARALLEL PANEL OF FAMILIES, AND ITS PRODUCT IS DIVERGENCE.** Measured on the
invented fixture, $0: three F0 models sat concurrently in **3.19 s** against a **7.12 s** serial sum = **2.23x**, with the
panel's cost set by its SLOWEST member (the fastest rode free). The same-family pair both scored 1.0 — agreement that only
proved the fixture saturates; the ONE new fact came from a different family (`qwen/qwen3.8-27b` scored 0.5 and the licence
refused it: "a rung that is worse is refused whatever its speed").

  * **run it as**: ONE local baseline + TWO free-rung models **from different families**, sat **concurrently** (thread per
    model), on **INVENTED fixtures only** (C3 outranks C1 — never book text, never an in-tree brief).
  * **report it as**: per-item MEDIAN + the FLIP. Never report agreement as a result; a panel is bought for the member that
    DISAGREES. Score decides ADMISSION (the licence), median decides SPEED, and neither decides the other.
  * **do not extend it to the R5 seat**: `reviewers_in_flight` stays 1 and the reviewer stays one family — a generator is
    never its own verifier (R5), and a free rung may not read the material R5 judges.
  * **know its ceiling (BUG-1550)**: only ONE of the three declared free rungs has a quota block, so the door REFUSES F1 and
    F2 — the two carrying the largest free weights (550B and 1T ids) — as "no positive quota.rpm, so no schedule can be
    derived and a run would spend a cap it never read". Unprovable by construction while reading as live routes. Declaring
    those quota cells from the providers' published limits (dated, as F0's are) — or retiring the rungs — is the
    precondition for a wider panel, and it needs an owner word, not a guess.

---

## STANDING RULE (owner word, 2026-11-18) — BEFORE PROPOSING ANY PIPELINE RUN, CITE THE OPEN MUST ROWS THAT GOVERN IT

**The rule.** No session may propose, book or start a pipeline run without first naming — in the same message — every
`MUST` row in `config/task_register.yaml` and every OPEN bug in `governance/bug_status.json` whose subject is the stage
that run would touch. A run proposed without its governing rows is a run proposed against a register nobody read.

**Why it binds, measured.** On 2026-11-18 the corpus strategy was derived FOUR times in one session. Three derivations
were wrong, and all three failed the same way: the governing rows already existed and were not read.
`D-3500`–`D-3503` (frozen chunk space; fork D; repair-then-grow) were in `config/decisions.yaml`; `T-120` (the ABSORPTION
path, naming the promotion mechanism *and* its remedy) was in `config/task_register.yaml`; `BUG-1465`/`BUG-1467`/`T-396`/
`T-392`/`T-390` (admissibility) were all open. The proposal "extract the 2,473 remaining lane_1 clusters now, 10.6 h" was
therefore refuted by the register before it was typed, and each retraction cost a turn.

**Its cheapest enforcement.** The rows are already machine-readable. The failure is not missing data; it is a missing
step. The step is: `grep` the stage name across `config/task_register.yaml`, `config/decisions.yaml` and the OPEN ids in
`governance/bug_status.json`, and quote what governs. If nothing governs, say so explicitly — an empty result is a
finding, and it must be stated rather than assumed.

**What it does NOT license.** It is not a permission gate: it never blocks a run the owner has already approved. It is a
DISCLOSURE duty, so a run is never proposed against a register nobody read, and a refutation arrives before the work
rather than after it.

## STANDING RULE (owner question, 2026-11-18) — A RECOMMENDATION WITHOUT A FALSIFIER IS A HYPOTHESIS, AND HYPOTHESES MAY NOT BE ACTED ON

The owner asked the only question that matters after a2: *"how should I trust any of your recommendations from now on?"*
The answer is not "trust me more carefully". It is that a recommendation should not be trusted at all, and should not need
to be. Every recommendation made in this repository must now carry TWO things, and a recommendation missing either is
downgraded to a hypothesis that may be discussed and may not be executed:

  1. **THE FALSIFIER.** The measurement that would prove the recommendation WRONG. Not a risk, not a caveat - a number
     with a direction. "It is safe to delete X" is not a recommendation; "X has 0 live readers, measured by Y" is.
  2. **THE COMMAND.** The exact invocation that takes that measurement, so the owner can run it without believing
     anything. A falsifier nobody can execute is a rhetorical device.

**IF NO COMMAND EXISTS, THE FIRST ACTION IS TO BUILD IT — NOT TO PROCEED.** This is the rule whose absence produced
a2. The archive was argued on REPRODUCIBILITY (`safe_delete.py` copies and digest-verifies, so the bytes are always
recoverable - true) and nobody asked the second question, DEPENDENCY (does anything still name this path?). One axis was
cheap to measure and the other had no instrument at all, so the argument converged on the axis that could be measured.
That is not carelessness; it is what happens when a decision is made in the shape of the available evidence. The
remedy is not more care, it is refusing to decide on a partial axis.

**IRREVERSIBLE ACTS ARE REPLAYED AGAINST THEIR INSTRUMENT BEFORE THEY ARE PROPOSED.** Archives, store writes,
re-clusterings, migrations: the act is run through the gate first, in a form that changes nothing, and the gate's
verdict is quoted in the proposal. `pipeline/safe_delete.py --dependents-ok` exists because of this rule; replayed
against a2 it refuses all three directories, 22 / 14 / 7 live readers. A recommendation refused by its own instrument
was never a recommendation.

**THE COROLLARY, WHICH IS THE PART THAT KEEPS THIS HONEST.** A gate that cannot answer must REFUSE. `dependents_of()`
returns `proven=False` when it cannot scan (not a checkout, git absent, subprocess failure) and that refuses even with
an owner word, because a licence that also licenses not-looking is not a gate (DC-01). Every new gate written under
this rule carries that limb, and its controls must include the cannot-answer case, not only the broken-subject case.

**WHY THE EXISTING 1,448 GUARDRAILS DID NOT STOP IT.** They were all checks of the same two axes - do the bytes match
their receipts, and does a declaration agree with its code. None of them asked who NAMES a path, so every one of them
read green while the act that broke two declared receipts proceeded. A guardrail set is only as strong as its axes, and
a new axis is discovered by a failure, never by adding a second check to an axis already covered. The response to a
failure of this kind is therefore a NEW QUESTION AT THE CHOKEPOINT, not a new guard beside the old ones.

<!-- ════════════════════════════════════════════════════════════════════════════════════════════
     WORKING RULE ADDED 2026-11-19 (D-3577, owner word): AN APPLY-WITH-FIXES PRECEDENT IS PRECEDENCE.
     Appended (AGENTS.md / AGENT_RULES.md are append_only per D824) - same mechanism as the blocks above.
     ════════════════════════════════════════════════════════════════════════════════════════════ -->

- **BEFORE BUILDING ANY INSTRUMENT FROM SCRATCH, GREP `governance/evidence/` FOR AN R5 PACKET NAMING IT** (D-3577,
  owner-authorised 2026-11-19). An **apply-with-fixes precedent beats design-from-zero**. The trigger is the moment a
  design is about to be AUTHORED, because that is the only moment the grep is cheap:
  `grep -ril '<instrument subject>' governance/evidence/*.md`. **A HIT** means the packet is the input: take its
  source, take its acceptance tests, repair what measurement shows to be wrong, and refuse design-from-zero as the
  more expensive route. **A MISS** is a RECORDED negative — write the grep and its result down, so the next reader
  inherits the search instead of repeating it (the D-3274 clause 4 shape). WHY IT IS A RULE AND NOT ADVICE,
  MEASURED: the T-396 provenance stamp had a complete R5 packet on disk —
  `governance/evidence/BUG1476_PROVENANCE_STAMP_20261115.md`, holding the module source, the exact `stage0_convert.py`
  hunk, the three readers that had to consume it in the same commit, and six acceptance tests with known-OCR and
  known-native controls — and the session that built the writer half did not read it first (BUG-1476). One
  30-second grep would have replaced the design phase. This rule buys the cheapest possible thing: it adds no rail,
  no config key and no dependency, and its only failure mode is a grep whose result was not written down.

<!-- ════════════════════════════════════════════════════════════════════════════════════════════
     WORKING RULES ADDED 2026-11-19 (D-3582 + the cap encounter): TWO RULES THE SESSION EARNED BY MEASUREMENT.
     Appended (AGENTS.md / AGENT_RULES.md are append_only per D824) - same mechanism as the blocks above.
     ════════════════════════════════════════════════════════════════════════════════════════════ -->

- **FIX A STANDING LINT FAULT AT THE MOMENT OF TOUCH ONLY IF THE FIX IS SMALLER THAN THE NOISE IT REMOVES.** Two deep-tier
  files carried a pre-existing `I001` this session. In `pipeline/stage1_5_embed_cluster.py` the mechanical fix was **5
  lines** and the file is reviewed WHOLE, so the fault recurred in every future review — fixed. In
  `pipeline/stage6_commit.py` the same fix is **107 lines** that rewrap single-name imports into three-line blocks and
  would GROW a module already at its R5 cap — refused, and the refusal is recorded with the line and the number
  instead of performed. The rule is not "don't clean up" and not "always clean up": it is that a mechanical fix
  larger than the change being certified is *a second, unreviewed change riding on the first*. Record the fault as a
  measured constraint and leave it.

- **WHEN AN AUTHORITY IS SUPERSEDED, EVERY DEFAULT MOVES WITH IT — AND EVERY HISTORICAL ARTIFACT KEEPS ITS OWN NAME.**
  `scripts/anchor2_kappa.py` defaulted to the pre-alignment referee, so a bare run would have silently measured the
  truth D-3578 had just replaced (divergence discipline 33/60, domains 47/60 — the two referees are not
  interchangeable). The one-line caution "defaults unchanged so no citation is silently re-pointed" had it exactly
  backwards for the SHEET and exactly right for the OUTPUTS: leaving the input default on the old authority is the
  silence, while re-using an old output filename for new bytes is the re-point. Move the input default to the declared
  authority, move the output names with the subject, and leave the historical artifact reachable only by naming it
  explicitly (`--sheet …20261007.csv`). MEASURED after the change: a bare run now FAILS CLOSED at the BUG-650 menu
  guard instead of producing a confident number against a superseded referee — which is the correct output for a
  referee that cannot yet be certified.

<!-- ════════════════════════════════════════════════════════════════════════════════════════════
     WORKING RULE ADDED 2026-11-19 (D-3583, owner standing rule - stated twice, codified zero times before now).
     Appended (AGENTS.md / AGENT_RULES.md are append_only per D824) - same mechanism as the blocks above.
     ════════════════════════════════════════════════════════════════════════════════════════════ -->

- **THROUGHPUT IS THE PRIORITY, AND IT IS THE WHOLE WORKLOAD — NOT THE PIPELINE ALONE** (D-3583, owner word
  2026-11-19). Bugs, tasks and decisions all count; take the item with the HIGHEST LEVERAGE in consequential order.
  The binding shape is four clauses: (1) name the ONE highest-leverage workload item BEFORE any governance act; (2)
  governance acts are permitted and are counted **against** that budget, never in place of it; (3) leverage is
  MEASURED, never felt — the item that retires the most downstream rows per hour; (4) a session whose only output is
  governance obliges the NEXT session to open with a workload item. MEASURED BASIS: 14 days to 2026-11-19 = 584
  commits, 70 (12%) touching `pipeline/`; 2,803 governance file-touches against 124 pipeline. Maintenance was running
  ~30× ahead of advancement, and the backlog said so. **THE TWO COUNTS THAT STOOD HERE ("371 open bugs, 229 of them LANE-A") ARE DELETED, NOT
  UPDATED** (2026-11-19): they were a SNAPSHOT quoted in prose, so they were wrong within a day — the census read
  363 open / 224 LANE-A while this line still claimed 371/229, and the owner read the stale one. BUG-588/D-2692 is
  explicit that the census is the ONE home and nothing below restates a count; this line was breaking that rule.
  Read counts from `governance/bug_status.md` or the GOV-INDEX block, which are RE-DERIVED on every sync — a count
  inside a standing rule is a second home for a fact that already has one (C12), and it fails silently by design. WHY A RULE AND NOT A
  PREFERENCE: a standing priority has three possible homes — a conversation (re-litigated every session), a task row
  (moves once), or a working rule (binds every session). Only the third survives a compaction or a new agent.

- **RE-MEASURE A BUG'S PREMISE BEFORE BELIEVING ITS TITLE** (D-3583, earned twice in one hour on 2026-11-19). A byte
  count, a line number and a one-file diagnosis all go STALE IN SILENCE, and a stale blocker costs more than an
  unfixed bug because it redirects work away from a door that is already open. MEASURED: **BUG-1153** claimed the
  decision register's writer of record was 129,514 bytes against a 100,000-byte cap and could not be changed at all —
  it is **81,314 bytes**, the split had already happened, and the hardcoded `width=110` it named is gone (replaced by
  `canonical_text()`). It had been telling every future session to route around an open door for nineteen days.
  **BUG-1048** claimed review coverage depends on file length, from three invocations on one file — the journal's 243
  rows carry **54 approvals above 60 KB**. The check is one command per limb (`wc -c`, `grep -n`, or a tabulation over
  the artifact the bug cites); the cost of not running it is a HIGH row that outlives its own repair.

- **THE GATE SCALES WITH BLAST RADIUS, NOT WITH HABIT** (owner question 2026-11-19: "do you still recommend R5 +
  10 preflight rails + gov_sync + evidence packet + decision mint prior to ANY product code moves, or can it be
  optimised without risking a hidden bug, drift, conflict or slop?"). THE RAILS STAY. THE CEREMONY SCALES. Measured
  cost of a full pass is 10-20 tool calls, of which the rails are about two; the rest is prose about the act, and
  prose about an act is not protection against slop — it is latency. Three tiers, and the tier is decided by what the
  act can BREAK, never by who is watching:
  **TIER 1 — ALWAYS, on every commit, no exceptions (~2 calls):** `scripts/preflight_commit.py` (its 10 declared
  rails incl. repo integrity, R5 commit rail, registry receipt, gate oracle, registry style, register inflow,
  review class) plus `gov_sync` for the faces. Cheap, deterministic, and they are the actual drift defence: a
  re-derivation that fails is a real fault, not a ritual.
  **TIER 2 — ONLY WHEN AN AUTHORITY CHANGES:** a decision mint + an evidence packet. "Authority" means a CONTRACT
  cell, a DEFAULT, a GATE, a SCOPE, a CEILING, or a LANE — something a later session will read as instruction. A row
  CLOSURE is not an authority change: it owes one buglog block plus the conductor's run of the rail the bug names,
  and nothing else. MEASURED 2026-11-19: the two mints that session (an approval with revocation, a measured
  refutation of a landed fix) were authority changes; the FOUR closures in the same session (BUG-821, 1217, 395,
  1110) needed no mint and no packet and cost four calls total.
  **TIER 3 — WHEN A DEEP-TIER FILE CHANGES:** the R5 deep review, diff scope first. Never skipped, never replaced by
  a summary of the change. A file over the 100,000-char cap is a signal to SPLIT it (T-221), never a reason to
  review less of it.
  WHY THIS IS SAFER THAN UNIFORM CEREMONY, not just faster: uniform ceremony makes every act look equally
  consequential, which is how a session spends its budget on mints for row closures and then has none left for the
  transport bug that actually burns CPU (BUG-1609). A tier is a claim about blast radius, and a claim about blast
  radius is checkable; "we always do everything" is not.

## STANDING RULE (owner word, 2026-11-19) — BEFORE AN OWNER-GATE RECOMMENDATION, GET ONE INDEPENDENT READING FROM THE FREE LADDER; AND AN AGREEMENT IS NOT A CONFIRMATION

WHAT THE OWNER ASKED FOR. 'From now could you automatically do A/B test with free tier api models whenever you have to
recommend the most futureproof and reliable senior recommendation prior to any owner gate decision' - and the same
discipline wherever a recommendation would otherwise rest on the assistant's own reasoning alone.

WHAT THE RULE OBLIGES, in order:
  1. **ABSTRACT THE QUESTION FIRST.** Each option is re-stated as a decision problem with NO repo path, NO row id, NO
     corpus text, NO owner data. That is not politeness: `config/escalation_policy.yaml#free_cloud_ladder.sovereignty_rule`
     admits only non-proprietary material to a free tier, and C3 outranks C1. A question that CANNOT be abstracted - one
     whose answer depends on a specific row, a specific number, or proprietary content - is not a candidate; it is a
     MEASUREMENT, and a measurement is taken with an instrument, not a vote.
  2. **AT LEAST TWO INDEPENDENT FAMILIES.** One model is an opinion; two families is a reading. Record every answer AND
     every non-answer (a 429 is UNMEASURED, never imputed).
  3. **REPORT IT AS AGREEMENT, NEVER AS CONFIRMATION.** D-3273 binds: a verdict may not claim more than its instrument.
     Agreement removes ONE explanation - 'the assistant's idiosyncratic preference' - and can never establish that an
     option is right.
  4. **THE DESIGN STILL HAS TO SURVIVE ITS OWN DRY RUN.** MEASURED 2026-11-19, the first use: three families voted 2/2 for
     'allow a raising write when the stored snapshot is provably stale', and the option was STILL WRONG as drafted - the
     dry run showed 3 served rows being promoted to the corpus's strongest epistemic label on an unverified cell, so the
     rule was narrowed before a single row was written. A unanimous vote that had been acted on unexamined would have
     shipped a claim upgrade. **The dry run outranks the vote, every time.**
  5. **WHEN THE LADDER IS DOWN, SAY SO.** The practice degrades to a single local reading plus an explicit
     'no independent reading was obtainable', and it never degrades to silence.

WHY THIS IS SAFER THAN NOT DOING IT, and cheaper than the alternative. It costs four abstract prompts and ~90 seconds.
The alternative it replaces is an owner spending their authority on a judgement the assistant could have second-sourced
first - and the failure mode it catches is the specific one this session kept hitting: a confident recommendation that
looks verified because it is well-argued.

## STANDING RULE (owner word, 2026-11-19) — A CLAIM THAT CARRIES NO WAY TO RE-TAKE IT IS NOT A FINDING, IT IS A MEMORY

WHAT THE OWNER ASKED FOR. That the 'ratio fix' (the re-take gate) be adopted, not just noted.

WHAT IT OBLIGES. (1) Every NEW bug entry carries ONE line naming a runnable command that re-takes its headline number, or
a declared 'not re-takeable, because <reason>' - a birth gate on what is written NEXT, never a rewrite of 1,459 legacy
entries (charging them for debt they did not create is how a rail teaches people to stop touching the register,
D-3518 clause 1). (2) The derived view (`bug_status.py`) grows that column so the read path is 387 lines of
claims-with-commands rather than a search over 53,010 lines of prose.

WHY, MEASURED 2026-11-19: 5 of the last 10 bug closures closed by REFUTING a number an earlier entry asserted; six
stale-census instances are on the record, including a CRITICAL bug whose stated cause was the wrong component entirely
(BUG-712). The read surface is ~2,737k tokens (~13.7x a 200k window), so every session must SEARCH the register before
it can work. The ratio of refutation-acts to fix-acts is the single number that decides how fast this system can move,
and this rule is the only change that moves it.

WHAT IT DOES NOT AUTHORISE: no deletion, no compaction, no rewriting of history (D824 stands). The archive stays
append-only; what changes is what a reader reads FIRST.

## STANDING RULE (owner word, 2026-11-19) — A GATE MAY NOT READ A COPY OF ANOTHER GATE'S COLUMN, AND A FALLBACK MAY NOT CHANGE THE POPULATION

1. THE TEST, applied to every filter, gate and predicate before it is trusted: *if I deleted this column and re-derived it
   from the axis it came from, would any DECISION change?* If the answer is no, the column carries no information the other
   axis lacks, so a filter over it can only SUBTRACT — and it will subtract whatever its writer happened not to agree with.
   Delete it from the decision path. Keep it as a REPORT (derived, checkable, recomputable), never as an INPUT to a gate.
2. WHY THIS IS A RULE AND NOT A STYLE NOTE, MEASURED 2026-11-19: `pipeline/retrieve.py` filtered on `classification_status`,
   added when that column was constant 'CLEAN' (so the filter could subtract nothing), and then a granted repair
   re-derived that column FROM `status` (PASS->CLEAN, QUARANTINE->FAILED, a perfect 4,514/4,514 + 3,135/3,135 partition).
   The no-op became a copy of the serving verdict, and because `status` is two-valued the copy could only subtract: the
   quarantine opt-in — D2330's entire contract, and the declared retrieval path for 1,049 procedural rows — returned 4,514
   of 7,649 rows and not one quarantined row. Every rail stayed green for a month because every rail compared CELLS and
   none measured what a QUERY RETURNS (BUG-1620, D-3599).
3. A REPAIR THAT MAKES ONE COLUMN A FUNCTION OF ANOTHER OWES A CENSUS OF THAT COLUMN'S READERS **in the same act**. This is
   D-3284's chain rule seen from the other end: it is not only that a producer repaired without its consumer is a red rail
   moved to the next limb — a producer repaired INTO A COPY silently redefines every consumer that read it as if it were
   independent. The repair is not finished when the column is correct; it is finished when its readers have been asked what
   they now mean by it.
4. A FALLBACK THAT CHANGES THE POPULATION, THE ARGUMENT SET OR THE FACETS IS NOT A DEGRADED ARM — IT IS A DIFFERENT ANSWER.
   MEASURED: `search_vector` fell back to `search_fts(conn, query, limit)` at four sites, dropping `include_quarantine` and
   every facet, so an opt-in query silently became a PASS-only query and a content_type-scoped query silently became
   corpus-wide the moment the vector index was unavailable. A fallback must carry the caller's contract or refuse (C16).
5. WHAT THIS DOES NOT AUTHORISE: deleting a column, or a gate. It forbids a COPY deciding anything, and it requires the
   instrument to measure the thing promised (a query, not just a cell) — D-3273 one layer out.

## WORKING RULE (2026-11-19, D-492 lineage — codified from THREE self-caught instances in one sitting)

**AN ASSERTION THAT PASSES BECAUSE TWO THINGS HAPPENED TO BE IDENTICAL IS NOT A CONTROL. FORCE THE DIFFERENCE, THEN COUNT.**

The rule exists because three controls written in one sitting all passed against broken implementations, and each
failure had the same shape: the control compared two things that were *incidentally* equal, so the defect had nowhere
to show.

| instance | the control | why it passed a mutant | the fix |
|---|---|---|---|
| **1. the docstring control** | `check("(2c) the exclusion was EXERCISED", build_auto_pairs.__doc__ is not None, True)` | a function having a docstring says nothing about whether a guard fired | the function returns `DrawStats(...)`; the control asserts `rejected > 0` |
| **2. the median fallback** | `best_precision` compared only *within* the grid | with the grid ending at 0.50, the median and the correct answer were the same row | `select_pass_threshold()` returns `(row, floor_met)`; a fixture where the median ≠ the ceiling |
| **3. the retention guard** | `if dest.exists(): return dest`, where `dest`'s name carries a **clock** | both selftest calls landed in the same second, so the names collided and one file appeared either way | dedupe by **content sha**; the control forces **two different clocks** and counts files |

**HOW TO APPLY IT, in order:**
1. **Name the quantity the defect would change.** Not the mechanism ("the guard exists"), the *observable* ("how many
   files", "how many draws were refused", "which row was returned").
2. **Ask what the broken version would ALSO produce.** If that set overlaps the correct answer for *any* input, the
   control is vacuous on that input — pick an input that separates them, or return a value that cannot coincide.
3. **Prefer a COUNT to a boolean.** Counting is what a reader would do, and it cannot be satisfied by luck.
4. **Then run the mutant.** A control never seen to fail is a claim, not a control (BUG-492). Every control added this
   sitting was proved by deleting the thing it protects and watching it report the failure with the right message.

**Why it matters here more than elsewhere.** This repository's product is that its vouchers are true, so a control
that cannot fail is worse than no control: it converts an unverified claim into a *verified-looking* one, which is the
failure mode the whole rail budget exists to prevent. The cost of finding these was three mutants; the cost of NOT
finding them would have been a false "all controls held" printed over a broken instrument and quoted by the next
sitting as evidence.

## WORKING RULE (2026-11-19, BUG-1630 / BUG-1459 lineage)

**ATOMIC IS NOT RETAINED. A WRITE THAT TARGETS ONE FIXED PATH IS AN EVIDENCE DESTROYER UNLESS IT ALSO KEEPS ITS PREDECESSOR — KEYED BY CONTENT, NEVER BY CLOCK.**

Three instances of one shape in four sittings, each caught only after it cost something:

- **BUG-1630.** `pipeline/nli_calibrate.py` wrote one fixed path through `safe_write` — atomic, crash-safe, fsynced,
  and every re-run DESTROYED the reading it replaced. That is why a claim I had made about the 2026-10-07 threshold
  grid became unfalsifiable, and why the retraction had to rest on the new reading alone. Atomicity is the property
  owed to a *reader of one file*; retention is the property owed to the *next sitting*.
- **BUG-1459.** The S2 supervisor truncates `s2_supervisor.attempt01.log` in place on every restart, so the runbook
  has to instruct a human to `cp` it first. A runbook step a human must remember is a retention policy with no
  instrument — it holds exactly as long as attention does.
- **2026-11-19 (this sitting).** The documented restart command redirects the supervisor's stdout to
  `...supervisor.out` — the same file the DEAD attempt wrote. Following the runbook *verbatim* destroys the only
  record of the death, and the death is the whole evidence base of BUG-1633.

**How to apply it.** Before adding or following a write to a fixed path, ask one question: *what does the NEXT run of
this do to the LAST run's evidence?* If the answer is "replaces it", the write owes one of two things:
1. **a content-keyed retention** — `name__<sha16-of-the-bytes>__<utc>.json` — because a clock-keyed name dedupes
   nothing (two writes in the same second collapse; that is the vacuous control BUG-1630's repair was caught by);
2. **or an append**, when the artifact is a log whose order carries meaning.

**Why it belongs beside the D-492 rule.** That rule says a control that cannot fail is a claim, not a control. This
one says an archive that cannot be distinguished from its successor is not an archive. Both are the same failure: a
thing that LOOKS like protection while protecting nothing. And both were found the same way — by asking what the
broken version would ALSO have produced.

## RESOURCE RULE (2026-11-19) — THE ENGINE IS A SINGLE TENANT DURING A LIVE LANE

**DELEGATE THINKING FREELY. NEVER DELEGATE LOCAL INFERENCE WHILE A PIPELINE LANE IS LIVE.**

This bounds the standing instruction "delegate subtasks to the right local LLMs so steps run in parallel", because
that instruction and the pipeline both draw on ONE resource: the oMLX engine on 127.0.0.1:11435.

**MEASURED, on this corpus, this run** (`governance/SESSION-HANDOFF-20261114-S2-LIVE-LANE.md` §2): the lane ran at
**~19 s/cluster** alone and fell to **~67 s/cluster** while R5 gates, pytest and two delegate attempts ran against the
same engine — **a 3.5x tax caused by the verification work, not by the corpus**. Worse than the tax is the stall:
**BUG-1181** — an unload of ANY resident model stops the scheduler every resident shares, and `stage4_merge.py`
classifies with `gpt-oss-20b-MXFP4-Q8` through `call_omlx_json`, i.e. S4 is a client of the same engine S2 is using.

**What this means in practice:**
1. Delegation is for work that does not touch the local engine — synthesis, review of a diff, reading a register,
   drafting a spec. That work costs the lane nothing.
2. Local-model verification (R5 seats, S4, S5's model load, pytest that imports a model) runs in a **pause window** or
   **not at all** while a lane is live. A "parallel" verification that triples the critical path is not parallel.
3. The correct unit of parallelism on this host is **lanes that are serial by construction** (S2 -> S4 -> S5), with
   the *thinking* around them parallelised. That is a cheaper system than a second GPU.
4. Before promising a speed-up from concurrency, name the resource it parallelises. On a 30B MoE decode the resource
   is memory bandwidth: a wider wave divides it, it does not add to it (the G/H arm table, `config/engine.yaml`).

**Why this is a rule and not a preference:** it is the one conflict where following the owner's own standing
instruction to the letter would *slow the mission down by 3.5x*. A rule that cannot be violated by enthusiasm is
worth more than one that has to be remembered.

**RAIL CONFLICT FOUND 2026-11-19 (and it recurs on every pipeline commit):** the R5 commit rail requires an
APPROVE from `gpt-oss-20b-MXFP4-Q8` for any deep-tier file, i.e. it requires a SECOND MODEL FAMILY to run. During a
live lane that is exactly what the resource rule above forbids: at best the measured 3.5x tax, at worst BUG-1181 —
an unload of any resident model stops the scheduler every resident shares, and the swap costs a cold re-prefill of
the 30B rather than a few seconds. MEASURED this sitting: 15 models registered, `Phi-4-mini-instruct-8bit` pinned,
`gpt-oss-20b` NOT pinned, so the seat may have to displace the S2 model to answer.
**Therefore: governance-only commits may run during a lane (they are not deep-tier and the rail is silent on them);
PIPELINE-CODE commits BATCH TO THE LANE BOUNDARY.** The correct sequence for work done during a run is: write the
code, leave it untracked, and commit it at the pause. An untracked file whose behaviour was proved by its own
mutants is safe to RUN for a few hours; a committed file whose review stalled the corpus is not.

## WORKING RULE (2026-11-19b) — A RAIL PIPED THROUGH `tail` CANNOT FAIL

**`rail | tail -n && commit` RUNS THE COMMIT ON A REFUSED RAIL, BECAUSE THE EXIT STATUS IS `tail`'s.**

Caught on myself this sitting, in the act: `gov_sync.py --apply 2>&1 | tail -3 && git add -A && ... && git commit`
printed `FAIL gov-sync: register-freshness guard refused the sync (BUG-945)` and then committed anyway. The rail was
right — `bug_status.py --retake-gate` does not rewrite the index, so the register was stale — and the pipe made that
correct refusal invisible to the shell. The commit landed with stale census faces and had to be followed by a second
commit re-cutting them.

**The rule:** any command whose exit status is load-bearing must not be the left side of a pipe. Use `set -o pipefail`
at the top of the block, or capture and test: `out=$(rail 2>&1); rc=$?; echo "$out" | tail -3; [ $rc -eq 0 ] || exit $rc`.
This is the D-492 family at the shell level — a control whose failure cannot be observed is not a control, and `| tail`
is the cheapest possible way to un-observe one while still printing its complaint for the log to ignore.

**Where it bites hardest:** the commit boundary, exactly where several rails are chained behind one `&&`. Every rail in
`preflight_commit.py` is safe because it runs INSIDE one process; the danger is the ad-hoc shell around it.

## WORKING RULE (2026-11-20) — A GUARD MUST LIVE IN A DOMAIN THAT SURVIVES THE FAILURE IT GUARDS

**A self-healing job whose home is destroyed by the failure it heals is not self-healing. It is a second copy of
the failure.** BUG-1637, measured: the lane guard was built, installed, selftested 12/12 and did its job — and then
the owner logged out at 23:57:39, `gui/501` was torn down, the lane got SIGTERM (`exit_code -15` at 22:59:12Z) and
the GUARD was removed from the domain with it. `launchd` then said `Could not find job with label
com.maxwellos.s2-lane` at 01:00:51, 03:57:48, 07:00:51 and 10:00:51 — four independent readings that it did not
exist — and the lane was only resumed at 10:19:37, after login. 10 h 20 m lost, to a guard that was present and
correct and unreachable.

**The rule, in the order it must be applied:** before building any supervisor, watchdog or resume hook, name the
FAILURE CLASSES it must survive (SIGKILL, logout, reboot, sleep, engine-down, network-down) and then name the
DOMAIN whose lifetime is strictly longer than all of them. Measured on this host:

| domain | survives SIGKILL | survives logout | survives reboot | cost to join |
|---|---|---|---|---|
| process tree launched from a shell | no | no | no | — |
| `gui/<uid>` (LaunchAgent in `~/Library/LaunchAgents`) | yes (KeepAlive) | **NO** | no (reloaded at login) | none |
| `user/<uid>` (`launchctl bootstrap user/<uid>`) | yes | yes | partial | **root** (measured: `Bootstrap failed: 5: Input/output error`) |
| `system` (`/Library/LaunchDaemons`, `UserName=<user>`) | yes | **yes** | **yes** | **root, once** |

**Corollary 1 — co-domain, or the guard feeds the failure.** A guard that resurrects a service into a domain where
the service's DEPENDENCY is also dead is a loop generator. The engine is a `gui/501` agent; promoting only the lane
guard would restart the lane into `Connection refused at http://localhost:11435` and burn the supervisor's
`max_restarts: 8` before quitting. Guard, engine and lane must share a domain. **This is the same class as BUG-1181
(unloading any resident model stops the shared scheduler): one component's lifetime silently setting another's.**

**Corollary 2 — one home, and the old home must be RETIRED IN THE SAME TRANSACTION.** Two guards can both read
`DEAD` inside one `StartInterval` and both start a supervisor, appending the same claims twice — BUG-802's shape,
on a file instead of a port. The installer therefore `mv`s the agent plist to `*.retired-<stamp>` (never `rm`) and
REFUSES to continue if the old job is still loaded. A migration that leaves both homes enabled is not a migration.

**Corollary 3 — probe the NEW domain's permissions before adopting it, with the verb that matters.** A daemon has a
different TCC subject than a GUI agent, so the BUG-940 measurement (import/listdir/write into the run dir succeed;
`ls` of the repo root denied) does NOT transfer. The installer runs a throwaway probe daemon that imports a repo
module, lists and writes the run directory, and reports `PROBE: PASS|FAIL`; on FAIL it changes nothing. D-3273: a
verdict may not claim more than its instrument — and "it should work as root" is not an instrument.

## WORKING RULE (2026-11-20b) — `caffeinate` ANSWERS THE SLEEP QUESTION, AND NOTHING ELSE

**"Is caffeinate running?" is one answer about ONE failure class.** It creates POWER assertions
(`PreventUserIdleSystemSleep`, `PreventSystemSleep`). It does not touch a SESSION policy, a REBOOT, or a `SIGKILL`.
Measured on this host 2026-11-19/20: `caffeinate` held both assertions for 01 h 49 m 41 s, and the machine logged
out anyway, because macOS enforces `com.apple.autologout.AutoLogOutDelay = 3600` (one hour of user inactivity)
inside `ScreenSaverDaemon`, which compares its own idle clock and calls `startLogout` without ever reading a power
assertion. The lane died at idleTime = 3600.002145 s. `pmset -g custom` had already shown `sleep 0`
`displaysleep 0` `disksleep 0` `standby 0` on both AC and battery: idle sleep was disabled before the run started,
so the sleep defence was never the binding constraint.

**The rule: never answer a durability question with a mechanism. Answer it with a failure-class table, and put the
measured value beside each row.**

| failure class | what actually decides it | the mechanism that answers it | measured here |
|---|---|---|---|
| idle system sleep | `pmset` sleep timer | `caffeinate -i` | already disabled (`sleep 0`) |
| display sleep | `pmset` displaysleep | `caffeinate -d` | already disabled |
| **auto-logout after inactivity** | `com.apple.autologout.AutoLogOutDelay` (s, system layer) | **nothing in caffeinate** | **3600 -> fired** |
| deliberate logout (Apple menu) | the human | nothing may veto it | allowed at any time |
| reboot | power / `shutdown` | `RunAtLoad` in a domain that starts without a login | `kern.boottime` Nov 15 21:15 |
| `SIGKILL` / crash | kernel | a supervisor (`s2_supervise.py`) | BUG-1633 |
| engine down | the engine's own job | co-domain with the lane | BUG-1181 / BUG-1637 cor. 1 |

**Corollary — the check must print the armed value, or it is not a check.** A guard that asks "is the lane alive"
and not "is there a policy armed that will kill it in <X> minutes" is answering yesterday's question. The lane
guard now prints the auto-logout policy in its dry-run line and refuses to describe a lane as safe while a
session-ending timer is armed.

## WORKING RULE (2026-11-20c) — `sudo` CHANGES TWO THINGS SILENTLY: THE SHELL AND `$HOME`

**Both are measurable, both produce a WRONG ANSWER rather than a loud error, and both bit the same script on the
same day (BUG-1640).**

1. **`sudo bash x.sh` runs `/bin/bash` 3.2.57 on this host.** Root's secure PATH does not contain
   `/opt/homebrew/bin`, so a bash 5 on the owner's PATH is not what executes. Bash-4 builtins and expansions —
   `mapfile`, `readarray`, `${var,,}`, `${var^^}`, `${!ref}`, `&>>` — **do not exist** and fail at the line that
   uses them, often hours into a run. Verify the target with `/bin/bash --version | head -1`, and test the script
   with `/bin/bash`, never with `bash`.
2. **`$HOME` is `/var/root` under sudo.** So `"$HOME/Library/LaunchAgents/..."` names a different directory than
   the one the owner's login reads, and `StandardOutPath` under `/var/root` is a log the job's own user cannot
   open. Resolve the real home: `RUN_USER="${SUDO_USER:-$(id -un)}"; RUN_HOME="$(eval echo "~$RUN_USER")"`, then
   build every per-user path from `RUN_HOME`.

**Corollary — a privileged script that cannot be dry-run is a script whose failures are undiscoverable.** Every
installer in this repo must take `--dry-run`, must traverse the same code path (config read, interpreter
resolution, selftest) and must stop immediately before the first privileged act. The dry-run is the control: it
proves the whole script **except** the two lines that need the password, so the password is spent on a script that
has already been executed end to end. Test the sudo case explicitly, without sudo:
`env HOME=/var/root SUDO_USER=<owner> /bin/bash <installer> --dry-run`.

**And: resolve the interpreter by CAPABILITY, not by name.** `resolve_python.sh` can legitimately answer
`/usr/bin/python3` under sudo's PATH, which has no third-party packages, so `import yaml` fails at the first
config read. Any script that resolves an interpreter must then prove it: `"$PY" -c 'import yaml' || die`, with a
bounded search of the owner's real homes before giving up.

## WORKING RULE (2026-11-20d) — A MANUAL INSTRUCTION IS A VERBATIM STRING, NOT A TEMPLATE

**If a human has to type it, it must be typeable.** Measured failure, 2026-11-20: the owner pasted
`launchctl list 'python3 <repo>/pipeline/s2_lane_guard.py --dry-run   →  rc in (0, 3)'` and got
`Could not find service "python3 <repo>/…" in domain for port`. Nothing was wrong with the system — the string I
printed as a command was *prose wearing a fence*: it carried a `<repo>` placeholder the shell cannot expand, an
arrow, and an expected-result clause. It was typed verbatim and failed verbatim.

**The rules, all four learned the expensive way:**

1. **One command per fenced block. No placeholders, no arrows, no expected-output text inside the fence.** Angle
   brackets (`<repo>`, `<stamp>`) are never typeable; spell the absolute path out, quoted if it contains spaces.
2. **Spell the interpreter absolutely when the shell's `python3` may not be the right one.** This host has
   `/usr/bin/python3` (no third-party packages) next to the repo's interpreter; `python3 <script>` in a plain
   terminal can therefore fail for a reason unrelated to the task.
3. **Run every non-privileged instruction yourself before printing it.** If it cannot be run by the agent (needs
   the password), run its closest runnable form and say which part is unverified.
4. **Print the state the instruction is supposed to change, read by the agent, immediately before and after.**
   "Expected: state = running" is a claim; `launchctl print … | grep state` before and after is a measurement.

**Why this is a rule and not politeness:** three of the last five failures in this sitting were instruction
defects, not system defects (a `mapfile` on bash 3.2, a `$HOME` that sudo rewrites, and this). The system was
telling the truth each time; the instruction was not.


## WORKING RULE (2026-11-20e) — A JOB THAT MUST RUN BEFORE LOGIN CANNOT DEPEND ON A GUI-SESSION RESOURCE

Measured on 2026-11-20, in the act of *planning* the next step rather than after it broke. The pending batch
contained "promote `com.maxwell.omlx-engine` to the system domain (~2 min engine outage)"; reading the engine's own
start route before executing it showed the promotion would have disabled the engine's recovery at boot (full
evidence at `### RETRACTED PLAN — the engine must NOT be promoted to the system domain`).

**For every launchd job, answer TWO questions, not one:**

| question | instrument | what it decides |
| - | - | - |
| what must this job SURVIVE? | the domain table (2026-11-20) | `system` for anything that must outlive a logout |
| what does this job NEED in order to START? | read its own start route, not its plist | a GUI session, a mounted volume, a network peer, a lock |

**A job's durable domain is the INTERSECTION of the two answers.** Here they do not intersect, and the asymmetry is
the whole lesson:

- the lane guard starts by exec'ing a path under Dropbox and speaking TCP to `127.0.0.1` — a mounted volume and a
  listening peer, both available with no login → `system` is correct;
- the engine starts by `open "$GUI_APP"` on a menubar app (`BUG-941`, `BUG-1373`) — LaunchServices in barn's GUI
  session, which does not exist before login and cannot be manufactured for a session that has not begun →
  `gui/501` is correct, and promoting it would have been the bug.

**A plist tells you the PROGRAM. Only the program tells you the PRE-CONDITIONS.** `ProgramArguments` said
`omlx_engine_guard.sh`, which looks domain-neutral; the GUI dependency was three hops away, inside the script's
`open`. Any migration must read one hop past the plist.

**Corollary — state a durability guarantee as a BOUND, never as a verb.** "Survives reboot" is not a claim this
system can make. The claim it can make is: *resumes at login + ≤ 300 s, unattended, and refuses rather than starts
before that.* A guarantee stated as a bound is falsifiable; one stated as a verb is rhetoric (D-3273).

## WORKING RULE (2026-20f) — MODEL RESIDENCY IS MANAGED (D34-LAZY), AND A SEAT IS A LOAD

**The question that produced this rule (owner, 2026-11-20): "why the fuck cant you lazyload unused llms if this in
AGENT.md as rule????"**

The honest answer, which is why this rule now exists: **it was a mechanism, not a rule.** `pipeline/model_lazyload.py`
has existed since D34-LAZY and documents itself thoroughly, and NOTHING in the governance required anybody to run
it. So nine R5 reviewer passes this morning left `gpt-oss-20b-MXFP4-Q8` **resident at 13.37 GB** with the pool at
**32.59 GB**, and no rule was broken, because there was no rule. **A mechanism nobody is required to run is a
mechanism that runs when someone remembers.** That is the whole failure, and it is the same class as BUG-1639:
`caffeinate` existed too, and the machine still logged out.

### 1. One home, and it already exists (C21)

`pipeline/model_lazyload.py` is the ONLY model loader/unloader: `--load <id> --warm <s>`, `--unload <id>`,
`--reset`, `--status`, `--daemon --idle-timeout <s>`. Model-role singletons live in
`pipeline/providers/mlx_provider.py` (`get_mlx_provider(role=...)`, lazy by construction). **Do not write a second
loader.** A second loader is a second truth about residency, and residency is exactly the thing that gets
mis-reported (rule 8).

### 2. `/admin/api/models` is the only authority on what is resident

| surface | what it answers | use |
| - | - | - |
| `/admin/api/models` | per model: `loaded`, `actual_size`, `pinned`, `last_access` | **the answer** |
| `/health` | `loaded_count` + `current_model_memory` | totals only, no names |
| `/v1/models` | the registered **CATALOG** — no load state at all | never a residency claim |

Reading the catalog as load state produced the **"41.2 GB loaded" over-report** of D2453 / BUG-1132 / D-3271
(ground truth: RSS 20.4 GB, `loaded_count` 2). `--status` already resolves to the admin surface — use it instead of
re-deriving, and put `--status` in the report rather than a remembered number.

### 3. A 200 is a REQUEST, not an achieved state

Every load and unload must be **read back** from `/admin/api/models` and reported VERIFIED / UNVERIFIED / FAILED.
The settle pair is config, not a literal (C12): `services.omlx.lazyload.state_settle_timeout_s` (20.0 — 30x the
measured settle so a busy pool is not read as a broken one) and `state_poll_interval_s` (0.2). Measured settle:
0.641 / 0.645 s.

### 4. Pins beat convenience

The protected set is the **UNION** of the engine's own `pinned` flag and this file's `PINNED_MODELS` floor — the
union is the safe direction, because a model the engine pins and the file does not must still never be unloaded by
`--reset`. Today the floor is `Phi-4-mini-instruct-8bit`.

### 5. An unload is not free — BUG-1181

**An unload of ANY resident model stops the scheduler every resident shares**, and a swap costs a **cold
re-prefill** of the 30B (measured cold load ~5.9 s, prefix cache lost). `config/engine.yaml` records
`engine.idle_timeout_seconds: 3600` with the reason in the file itself: *"a human pause between turns must not
destroy the prefix cache — 11.3 GB held idle on 64 GB"*.

Therefore: **residency changes belong to STAGE BOUNDARIES — never to a clock, never to the middle of a request.**
The engine's own 3600 s policy is the configured baseline; running `--daemon --idle-timeout` SHORTER than it is an
explicit, declared deviation, not something to reach for because a model looks idle.

### 6. What lazy-loading actually buys — and the measurement that is still MISSING

Two windows today, **same 3-model pool** (Phi-4-mini pin 3.89 GB + Qwen3-Coder-30B 16.13 GB + idle gpt-oss-20b
13.37 GB = 32.59 GB): **12.6 s/cluster** (272→291 in 240 s) and **13.9 s/cluster** (424→437 in 181 s). A 10%
spread — run-to-run noise, **and not evidence of a residency tax**.

What is NOT measured, and must not be asserted: the lane WITHOUT gpt-oss resident. No such window exists, because
the unload is itself an interruption (rule 5). A clean A/B — `--unload gpt-oss-20b-MXFP4-Q8`, measure N clusters,
`--load` it back, measure N clusters — is a **boundary-class experiment**. Until it runs, the claim "an idle
resident model costs memory headroom, not throughput" is a HYPOTHESIS (D-3273). Freeing residency is justified by
making room for the NEXT stage; it is not justified by an assumed speed-up of the current one.

### 7. A seat is a load — the concrete instance, and the one that cost today

Every R5 reviewer pass runs a **second model family** (R5). Nine passes today left `gpt-oss-20b` resident, which the
engine will hold for **up to an hour** under its own idle policy. So:

1. **before** spending a seat mid-lane, run `--status` and read whether the seat's model is already resident;
2. if it is NOT, the seat also buys 13-20 GB of residency you did not want — count that in its cost;
3. **after** spending seats, say what you loaded. A residency change that is not reported is indistinguishable from
   a residency change that did not happen (the D-492 shape);
4. the standing conclusion of the 2026-11-19 delegation rule is unchanged and this rule does not soften it — R5
   seats and any model-bearing check **batch to the lane boundary** with the commits they unblock. See that rule
   for the measured 3.5x contention table. This rule states the *residency half* of the same truth, not a second
   copy of it (C12: one home).

### 8. `MODEL_SIZES` is not evidence

The table in `model_lazyload.py` is **FALLBACK ONLY**: every reported size comes from the engine's own
`actual_size` (resident) or `estimated_size` (declared). It must never be the source of a residency claim —
BUG-1124's shape, where a table named models the server does not register and mis-accounted residency.

### 9. Owner carve-out, which BINDS (2026-11-20, owner word)

**`gpt-oss` does not need lazy loading.** The R5 seat is a one-shot read-only review; do **not** build a
load → warm → unload dance around it. This is an instruction against OVER-engineering the seat (the standing
"don't over-engineer" rule), and it is NOT a licence for either half of what this rule forbids: it does not license
loading the model mid-request (rule 5), and it does not license leaving it resident forever (rule 7).

### Re-take (copy-paste from the repository root, no hardcoded path)

```
"$(sh scripts/resolve_python.sh | tail -1)" pipeline/model_lazyload.py --status
```

Read `loaded models` and every `🔥 LOADED` line. After a seat, this is the line that tells you what you changed.

**Why this is a rule and not a preference:** the mechanism, the config keys, the authority surface and the read-back
contract all already existed, and the pool still ended up holding 13.37 GB of a model nobody was using. The gap was
never engineering. **It was that no rule said the reading had to be taken.**

### MEASURED ADDENDUM to 2026-20f (2026-11-20T12:20Z) — the `without` arm was run, and it refutes the speed hypothesis

Rule 6 says the lane-without-`gpt-oss` window does not exist and may not be asserted. It exists now — because
keeping a 13.37 GB model resident purely to protect a hypothesis is the wrong trade, and because the residency was
created by nine seats I spent, not by the pipeline.

```
"$(sh scripts/resolve_python.sh | tail -1)" pipeline/model_lazyload.py --unload gpt-oss-20b-MXFP4-Q8
🔻 Unloaded (verified): gpt-oss-20b-MXFP4-Q8
```

| arm | pool | rate |
| - | - | - |
| WITH `gpt-oss` resident (two windows) | 32.59 GB, 3/15 loaded | 12.6 and 13.9 s/cluster (mean **13.25**) |
| WITHOUT it (this window) | 20.78 GB, 2/15 loaded | **12.7** s/cluster (447 -> 466 in 241 s) |

**Two readings, both of which matter.**

1. **Freeing 11.81 GB bought NO measurable speed.** (Measured RSS delta 32.59 -> 20.78 GB. The `--status`
   line for the evicted model read 13.37 GB `actual_size`, which is the ENGINE's per-model figure and not the
   pool delta: the two differ by page-sharing and by what was not resident. Quote the DELTA, which is
   measured, not the per-model estimate — same class as rule 8.) 12.7 against a mean of 13.25 is 4%, i.e. inside the 12.6-13.9
   spread of the *with* arm itself. The hypothesis in rule 6 is **refuted**, not confirmed: on this host an idle
   resident model does not tax lane throughput. **Free residency for headroom, never for speed** (D-3273 — the
   verdict may not claim more than the instrument).
2. **The unload did not visibly interrupt the lane.** BUG-1181 states that an unload of ANY resident model stops the
   scheduler every resident shares. The lane advanced 447 -> 466 across the unload with no gap and no missed
   cluster. Both can be true — a scheduler stop can be brief enough to vanish at cluster granularity — but the
   practical consequence is now measured: **evicting an IDLE model while a different model is streaming cost this
   lane nothing observable at 241 s of resolution.** n=1 window. It is an observation, not a licence, and it does
   not soften rule 5 for the model being STREAMED FROM: that swap is the cold re-prefill.

**The remaining half of the A/B:** reload at the lane boundary and re-measure, so both arms share session
conditions. Until then this is one window, honestly labelled.

**And one instrument gap this exposed:** the rate is measurable only by taking two live samples, because the
supervisor's `[n/1522]` progress lines carry **no timestamp**. Every window I quoted today had to be measured
prospectively. One extra field on that line would make every past window retroactively measurable — the same
argument as the missing duty-cycle ledger, and cheaper to fix.

## 2026-20g — A PAUSE IS NOT A FAILURE, AND A CLOSURE IS NOT A PARAGRAPH (2026-11-20, BUG-1644/1646)

Two limbs, earned in the same hour from two directions.

**Limb 1 — a stage that stops ON PURPOSE must emit a code its orchestrator can READ.** Stage 4 stopped correctly
(SIGINT/SIGTERM at a checkpoint boundary, sidecars written, "0 clusters lost") by calling `sys.exit(130)` from three
places, and `pipeline/runner.py` knew only 0 (advance) and 2 (conditional success), so every deliberate pause printed
`❌ FAILED (exit code 130)`. The pause was right, the record was wrong, and the record is what a reader at hour 12
uses. The code now lives ONCE (`pipeline_paths.PAUSED_EXIT_CODE`, declared in
`config/pipeline_config.yaml#run.paused_exit_code`), emitted by the stage and read by the runner. **A pause must also
claim NOTHING**: no completion manifest, because `_checkpoint_is_valid` gates on `status == "COMPLETE"` and a resume
skips what carries one — writing it for a pause would make an unfinished 15.5 h stage read as done (BUG-636's 27 h
hazard from the opposite side).

**Limb 2 — a bug is CLOSED by a line of code plus an instrument, never by a header read.** The rule that stopped
BUG-636 being read as OPEN for six weeks ("a blocker claim must name a line of code, not a line of the register") is
SYMMETRIC, and I only ever applied one half of it. Measured consequence: BUG-1601 was closed today by naming
`stage4_merge.py:2478/2484/2501`, by measuring the INPUT (3,773/3,773 rows carry lists, 0 string-typed) and the
STORE (JSON, not reprs) — three layers, one verdict. The inverse also holds: **when the register's own text claims a
repair, that is evidence of nothing.** My claim census (36 / 94 / "41%") was my regex reading prose — quoted statuses,
limb notes, other bugs' titles — and it is retracted in BUG-1646. The honest residue was ONE id, correctly OPEN on
its own evidence.

**The corollary that names the real debt:** the register's SYNC is sound (1,108 ids closed by an event; exactly one
id carries a closure and reads OPEN, and it was genuinely reopened) and its TRIAGE is the gap — nothing re-examines
an open bug against the tree, because "the defect is gone" is a judgement about code, not a reading of a slot. That
is BUG-1646, and the only lawful instrument is a QUEUE of candidates (cited artifacts that all changed after the
deciding header), never a closure.

## WORKING RULE (owner word, 2026-11-23) — A BUG FIX IS THE SMALLEST EDIT THAT MAKES THE CLAIM TRUE; A CONVOLUTED FIX IS A NEW BUG WEARING THE OLD ONE'S NAME

Owner instruction, verbatim: *"whenever you fix bugs avoid convoluted fix (codify it)"*.

**Why this is a rule and not a preference.** Three fixes from one sitting, measured:
* **BUG-1704** — fixed by DELETING one false clause and INVERTING one assertion. Two files, ~20 lines. A "residency
  control subsystem" would have been larger than the defect it addressed.
* **BUG-1706** — fixed by MOVING ONE RULE three lines up. The convolution available there (a second classifier, a
  policy block, a new config key) would have preserved the ordering defect under more code.
* **The counter-example cost a whole act.** Completing the 0.8.2 install became `ditto` + `mv` + rename + restore,
  and briefly left a MIXED bundle (0.8.2 binary, no `Info.plist`, engine reporting a version it did not have). The
  simple correct route was Finder, which holds the permission the shell does not (`Operation not permitted` under
  App Management, macOS 27). The lesson is not "try harder in the shell"; it is "use the actor that owns the domain"
  — the same shape as WORKING RULE 2026-11-20, which says a guard must live in a domain that survives the failure
  it guards.

**The test, applied BEFORE the fix is written:**
1. **NAME THE FALSE STATEMENT OR THE WRONG ORDER.** If you cannot point at one line, you do not yet have a
   diagnosis — you have a symptom, and code written against a symptom is convolution by construction.
2. **COUNT THE FILES.** More than two without a measured reason is a design change, not a fix. Say so, split it out.
3. **PREFER, in order: delete > reorder > invert > add.** An added abstraction is justified only by a SECOND caller
   that exists TODAY — never by one that might exist later.
4. **THE NEW CONTROL MUST FAIL ON THE PRE-FIX REVISION**, materialised from git (`git show <rev>:<path>`, D-2646).
   A control that passes on both revisions is a comment (BUG-492).
5. **IF THE FIX NEEDS A NEW CONFIG KEY, MODULE OR RAIL, STOP.** That is a decision. Decisions are minted with their
   own evidence; they are not smuggled in under a bug id.

**Corollary, measured twice in the same sitting:** a CONTROL can encode the very defect it was written to catch.
BUG-1704's control asserted `"evicts between roles" in over["note"]` — the false claim, locked in. BUG-1706's year
control built its two texts from different words, so it only ever proved that a fact speaks when content is silent.
Both suites were GREEN. **A green suite is evidence about the tests, not about the code.**


---

## WORKING RULE (owner word, 2026-11-23) — EVERY EXPENSIVE FAILURE IS ONE DEFECT: A CLAIM THAT CANNOT NAME THE INSTRUMENT, THE CONDITION OR THE LEVEL THAT PRODUCED IT

**Accepted by the owner the same day it was observed**, after a sitting in which four separate bugs turned out to be
the same shape:

* **BUG-1703** — a rate receipt declared exclusive EXECUTION and said nothing about RESIDENCY, so a reading taken with
  four models resident was poolable with one taken from a clean pool. Measured cost of the missing condition on the
  same build, same cell, same session: prefill 3.4%, decode 1.5%.
* **BUG-1708** — `qualification.adopted` named 0.8.0rc1/3731 while the box ran 0.8.1/3845, and the ONE conjunct that
  would notice (CURRENCY) was the deferred residual T-452. Three seats read QUALIFIED on an instrument that was not
  running them.
* **BUG-1706** — `classify()` decided on CONTENT before reading DECLARED facts: an identity claim that could not name
  its LEVEL (work vs expression), so five works would have been retired as copies of a different expression.
* **BUG-1704** — a report asserted "the engine evicts between roles": a claim about ENGINE behaviour that its
  instrument never measured, and that was false on the host it printed on.

**The remedy that worked every time is two things, not more checks: ONE DECLARED HOME, and ONE CONTROL THAT CAN FAIL.**

**The test, applied BEFORE a claim is written or believed:**
1. **WHAT INSTRUMENT?** Name the engine version AND build that produced it. "The engine" is not an instrument; a
   version string without a build is a name, not a pinned object (BUG-1530).
2. **WHAT CONDITION?** Residency, configuration digest, fixture, prompt size, concurrency. A figure whose condition is
   unstated is a reading of an unknown experiment (BUG-1703). The condition must also be one the harness can CONTROL
   or honestly declare it cannot — `as_is` is allowed; a silent default is not.
3. **WHAT LEVEL?** For identity: work / expression / manifestation / item (D-3628). For measurement: execution /
   residency / memory. A rule that cannot say its level is a rule about to be wrong at another one.
4. **WHERE IS ITS ONE HOME?** The value lives in exactly one declared place; every other reference POINTS at it. A
   restated fact is a fact in neither place (D-3034), and two homes is how a pin rots unnoticed.
5. **WHAT CONTROL FAILS WITHOUT THE FIX?** It must fail on the pre-fix revision materialised from git (D-2646), and it
   must assert the OPPOSITE of the bug — never the bug's own words (BUG-1704's control asserted the false phrase).
   **If you cannot write a control that fails, the claim is not yet a claim: it is prose.**

**Corollary — the same defect wearing four different names is a signal, not a coincidence.** When two or three
"unrelated" bugs in one sitting share this shape, stop fixing instances and fix the missing declaration. That is the
difference between a session that closes four bugs and a session that closes one class.

**Cost of ignoring it, measured today:** four installs, four receipt-population invalidations, four ~30-minute
re-seats, and one 40-minute crash whose cause the receipt could not state. All of it was the price of claims that
could not name what produced them.

## WORKING RULE (2026-11-23, BUG-1712) — AN ABSTENTION AT SIZE IS FIRST A BADLY-POSED QUESTION, AND ONLY THEN AN INSTRUMENT LIMIT

**MEASURED, one sitting, no code changed between the pair.** The deep reviewer abstained on two files cold
(`eval_bench_gate.py` INSUFFICIENT, `model_eval_suite.py` UNPARSED, 449 and 560 tokens) and APPROVED the SAME two
digests in 279 tokens each when handed the staged diff as declared context. Same reviewer, same build, same budget,
same file bytes, same draw. The variable was the question. BUG-1498's standing explanation for large-file abstention
(`draw_measured`) is therefore refuted by a controlled pair, and its consequence — two harness files that could not
be changed at all, because the rail demands an APPROVE they could not obtain and the fix (split the file) required
changing them — was a deadlock of the question's making.

**The rule, in one line:** before concluding "the instrument cannot review this", check whether the reviewer was told
what it was reviewing. A reviewer of a CHANGE must be shown the change; a reviewer of an ARTEFACT from cold is a
different, stronger instrument, and it stays the default wherever it decides.

**Why this is not licence to steer.** Supplying the author's own diff can only make an APPROVE easier, so it is
admissible ONLY because `--context-file` inputs are digested and recorded on the receipt (`context_supplied`,
`context_files`) and a later reader can DISCOUNT the verdict. The rail currently reads none of that (BUG-1712 limb b),
which is the defect this rule exists beside: a steering field that nobody consumes is a discount nobody can take.

**Applies to any reviewer, not only this one** — a code review, a corpus label audit, a decision re-derivation. When a
judgement abstains, the first question is what it was asked, and the answer must be a noun the abstention names.

## STANDING RULE (owner word, 2026-11-24) — A FACT ASSERTED FROM MEMORY IS A CLAIM; VERIFY-BEFORE-CLAIM

Four claim classes MUST be read THIS turn, never recalled: (1) repo STATE ("X is built/done", a path exists) -> `git status`/`test -e`; (2) a COUNT (open bugs, bytes, targets) -> `config/task_register.yaml` / `governance/bug_status.json`; (3) the NEXT STEP -> `governance/COMMITTED_PLAN.yaml`; (4) a LITERATURE number -> re-open the source. Everything else (reasoning, recommendation, plan prose) may come from context, but any NUMBER not read this turn is LABELLED "from memory, unverified". A "done" that names no verifier is not done (D-3273): "done" is a claim, `rc=0` + the reading is a fact.

Cross-examined 2026-11-24 against the verification literature: Chain-of-Verification (Dhuliawala et al., 2023 — generate, then verify, then answer), retrieval-augmented generation (Lewis et al., 2020 — attribute every fact to retrieved evidence, not to parameters), and Self-Refine (Madaan et al., 2023 — iterate before emitting). This rule is chain-of-verification applied to REPO FACTS, not a new register, and it is the layer the existing "claim vs fact" rules (D-3273; "a claim that carries no way to re-take it is a memory") were always pointing at.

Measured this sitting, which is why it binds: the claim "no single plan/register exists, only ~70 competing files" was FALSE — `config/task_register.yaml` and its derived face `MASTER-TASK-REGISTER.md` existed the whole time, and only a `git show`/`sed` read caught it. The claim was fluent, confident, and wrong; the read was one command.

## CANDIDATE RULE (2026-11-26, BUG-1745) — WHEN A LIVE CORPUS MUST NOT BE ORPHANED, CHOOSE THE FIX SITE BY WHO OWNS THE CONSEQUENCE, NOT BY WHO OWNS THE CAUSE

**Awaiting a D-number (minting is the owner's word).** Presented by the FT-1 audit, where it was the difference between
fixing a defect now and waiting a generation.

`config/pipeline_config.yaml#stage2.fingerprint_files` names the SIX files whose content the BUG-614 rail fingerprints
(`stage2_extract/_engine/_prompts/_resume/_schema/io_guard`). A running corpus is bound to the fingerprint that produced
it: edit one of those six and every later `--resume` is refused as code drift, so a 19-hour checkpoint becomes
unresumable. That is the correct rail — it is what stops a later batch from re-extracting with a different instruction
set and silently disagreeing with an earlier one.

The mistake it invites is thinking the rail forbids the FIX. It forbids one SITE. BUG-1744 (a `route` field required by
the schema though the driver defaults it) is a CAUSE inside the fingerprinted set and correctly waits for the next
generation. BUG-1745's harm — a finished leg that `--resume` cannot distinguish from a stopped one — is a CONSEQUENCE
that lives entirely in `scripts/s2_supervise.py` and `pipeline/s2_lane_guard.py`, which the fingerprint does **not**
cover. The same defect was fixable in an hour without touching the corpus, and the guard also gained the two legs it
could never launch (`LEG_FLAGS`), which was the larger defect hiding behind it.

**The rule, in one line:** before deferring a defect to "the next generation", check whether the harm is produced by a
file the fingerprint covers — if not, fix it now and prove the fingerprint did not move.

**Controls that keep this honest:** (1) the fix must not change any of the six fingerprinted files (assert it:
`git diff --name-only` ∩ `fingerprint_files` = ∅); (2) the fix must be covered by a control that fails without it (here
guard selftest 30/30 with four mutants, plus `tests/test_s2_lane_terminal_state.py`); (3) the fix must not weaken the
rail it lives beside — the terminal receipt FAILS OPEN on an absent/foreign/corrupt record, because it may only REMOVE a
start and never block one.

**Where it does not apply:** a defect whose consequence is the OUTPUT itself (schema, prompt, resume ledger, evidence
gate) stays in the next generation, full stop. Moving the harm out of the frame is not the same as moving the cause out,
and only the former is ever legitimate.

## CANDIDATE RULE (2026-11-26, BUG-1750) — AN IDENTITY READER MUST DECLARE ITS **SCOPE** IN THE SAME BREATH AS ITS **KEY**, OR A REJECTION BECOMES A VETO

**The rule, in one line:** a lookup that decides "does this already exist?" is not specified by its key alone — the
key names the CONCEPT, the scope names the POPULATION that may answer. Declare both, on the same line, or the reader
will import a population nobody chose.

**Why this earned a rule.** `concept_key` was the right key (generation-invariant, D-3118 Phase A) and it was read
against **the whole table**: every run, every status, every tombstone. The consequence, measured 2026-11-26 on a live
corpus: **1,243 of 4,251 incoming rows (29.2%)** would never be written, **406 of them (9.6%) because a row the serving
gate had already QUARANTINED was named as "the same concept"**. The tier beside it — the one that was *gated off* — had
the scope right (`pipeline_run_id = canonical AND status = PASS AND duplicate_of IS NULL`) and even documented the
reason in a module comment. **The guard was written, believed, and then not applied to the tier that ran.**

**The three controls that make it checkable:** (1) every identity reader names its scope as a **parameter with a
declared default**, never as a bare WHERE clause — so `git diff` on the SQL is a review of the scope, not of a string;
(2) a row that the SERVING gate would not serve (not PASS, a duplicate tombstone, a retired run) can never be named as
an incumbent — assert it with a fixture that plants exactly such a row; (3) when two readers answer the same question
at different sensitivities, the one that is **ON** must be at least as guarded as the one that is OFF — a stricter
guard on a disabled path is a comment, not a control.

**Where it does not apply:** where the population genuinely IS the whole table and the writer can act on any row — e.g.
a uniqueness constraint, or a census. The rule is about **readers that REFUSE**, because a refusal is a decision that
nobody reviews.

## CANDIDATE RULE (2026-11-26, BUG-1750) — AN IDENTITY READER MUST DECLARE ITS **SCOPE** IN THE SAME BREATH AS ITS **KEY**, OR A REJECTION BECOMES A VETO

**The rule, in one line:** a lookup that decides "does this already exist?" is not specified by its key alone — the
key names the CONCEPT, the scope names the POPULATION that may answer. Declare both, on the same line, or the reader
will import a population nobody chose.

**Why this earned a rule.** `concept_key` was the right key (generation-invariant, D-3118 Phase A) and it was read
against **the whole table**: every run, every status, every tombstone. The consequence, measured 2026-11-26 on a live
corpus: **1,243 of 4,251 incoming rows (29.2%)** would never be written, **406 of them (9.6%) because a row the serving
gate had already QUARANTINED was named as "the same concept"**. The tier beside it — the one that was *gated off* — had
the scope right (`pipeline_run_id = canonical AND status = PASS AND duplicate_of IS NULL`) and even documented the
reason in a module comment. **The guard was written, believed, and then not applied to the tier that ran.**

**The three controls that make it checkable:** (1) every identity reader names its scope as a **parameter with a
declared default**, never as a bare WHERE clause — so `git diff` on the SQL is a review of the scope, not of a string;
(2) a row that the SERVING gate would not serve (not PASS, a duplicate tombstone, a retired run) can never be named as
an incumbent — assert it with a fixture that plants exactly such a row; (3) when two readers answer the same question
at different sensitivities, the one that is **ON** must be at least as guarded as the one that is OFF — a stricter
guard on a disabled path is a comment, not a control.

**Where it does not apply:** where the population genuinely IS the whole table and the writer can act on any row — e.g.
a uniqueness constraint, or a census. The rule is about **readers that REFUSE**, because a refusal is a decision that
nobody reviews.

## CANDIDATE RULE (2026-11-26, BUG-1750 second half) — A RAIL'S REPUTATION IS A CLAIM, AND A CLAIM WITH NO DOOR-CENSUS IS AN ASSUMPTION

**The rule, in one line:** the standing instruction *"do not recall from memory, verify"* applies to the **rails**
exactly as it applies to a bug — before trusting that a gate protects something, run the census that proves the gate is
reachable, scoped, and read by something.

**Why it earned a rule.** Four rails this week were believed because their *docstrings* described correct behaviour:
the concept gate's comment said a QUARANTINE row must never be named (the SQL named one); `evidence_accumulator.py`
described monotone accumulation (no stage called it); the singleton prefilter was armed while the ruling refused it;
`principle_index.py` advertised a pre-extraction dedup nothing ran. In every case the **document was right and the door
was absent**, and reading the document was mistaken for verifying the door.

**The three controls:** (1) for every gate, name its **caller** and its **scope** in one sentence — a gate with no
named caller is a library; (2) plant a row that the gate must REFUSE and prove it refuses (a control that fails without
the gate); (3) when two readers answer one question at different sensitivities, the one that is ON must be at least as
guarded as the one that is OFF.

**Where it does not apply:** a rail whose subject is a human act (an owner gate). There is no door to knock on; the
census is the question itself.

## CANDIDATE RULE (2026-11-26, BUG-1750 second half) — A RAIL'S REPUTATION IS A CLAIM, AND A CLAIM WITH NO DOOR-CENSUS IS AN ASSUMPTION

**The rule, in one line:** the standing instruction *"do not recall from memory, verify"* applies to the **rails**
exactly as it applies to a bug — before trusting that a gate protects something, run the census that proves the gate is
reachable, scoped, and read by something.

**Why it earned a rule.** Four rails this week were believed because their *docstrings* described correct behaviour:
the concept gate's comment said a QUARANTINE row must never be named (the SQL named one); `evidence_accumulator.py`
described monotone accumulation (no stage called it); the singleton prefilter was armed while the ruling refused it;
`principle_index.py` advertised a pre-extraction dedup nothing ran. In every case the **document was right and the door
was absent**, and reading the document was mistaken for verifying the door.

**The three controls:** (1) for every gate, name its **caller** and its **scope** in one sentence — a gate with no
named caller is a library; (2) plant a row that the gate must REFUSE and prove it refuses (a control that fails without
the gate); (3) when two readers answer one question at different sensitivities, the one that is ON must be at least as
guarded as the one that is OFF.

**Where it does not apply:** a rail whose subject is a human act (an owner gate). There is no door to knock on; the
census is the question itself.


---

## CANDIDATE RULE (2026-11-26) — WHEN A READER MISREADS THE PICTURE, THE PICTURE IS WRONG

**Claim.** If the owner reads a diagram and reports a fact that the diagram does not contain, the defect is in the
diagram, not in the reader. A visual artefact that requires the author present to explain it has failed its only
job, and patching the explanation (a caption, a footnote, "what I meant was…") is how a wrong drawing survives a
correct complaint.

**Why it is a rule and not taste.** This happened: the poster coloured ROLE (stage/gate/human/artifact/…), the owner
reported "S1.3, S5 and S6 are yellow", and no such claim existed anywhere in the governance tree. The correct
response was to delete the encoding, not to explain it — colour now states implementation STATE in *both*
artefacts, role is a word on the node, and the palette is shared so learning it once reads both
(`governance/DESIGN_PRINCIPLES.md` §3, commit 4c2b0120).

**Three controls before defending a drawing:**
1. **Name the channel.** For each attribute the drawing encodes, write down which visual channel carries it
   (colour / position / size / stroke / text). Two attributes on one channel is the defect that produces the
   misreading — check that first.
2. **Cover the channel and re-read.** Hide the colour (greyscale print). If the picture then asserts something
   different, the colour was carrying a claim it should not have carried alone.
3. **Re-derive, never re-explain.** The fix is a change to the GENERATOR and its spec (so `--check` fails until the
   drawing matches), not to the sentence that accompanies it. An explanation shipped instead of a fix is a debt
   with interest: the next reader pays it.

## STANDING RULE (owner word, 2026-11-27) — EVERY OWNER BULLET IS ADDRESSED ONE-BY-ONE, WITH A COVERAGE TABLE, OR IT IS UNANSWERED

**The rule.** When the owner's message contains N questions, bullets, or numbered points, the response MUST (1)
enumerate them all (1..N) exactly as written, (2) address each one in turn — never merge, reorder, or drop a bullet —
and (3) close with a COVERAGE TABLE mapping every bullet number to its answer and its status (ANSWERED / PENDING /
NEEDS-CLARIFY). A bullet absent from the table is a bullet that was not read, and the turn is not finished until the
table has one row for every bullet the owner wrote.

**Why it binds, measured.** Across 2026-11-27 the owner repeatedly wrote multi-part queries and the assistant answered a
subset, skipped the rest, and had to be re-asked — the "you still haven't addressed T3code / the other questions" family
of re-prompts. Each skipped bullet cost a full turn and destroyed trust. The failure was not a missing fact; it was a
missing MECHANICAL step: enumerate-then-cover.

**Its cheapest enforcement.** At the top of the answer, restate the bullet list as a numbered list (verbatim, not
paraphrased). At the bottom, emit the coverage table. The two bracket the answer; anything the owner wrote that appears
in neither is, by construction, unaddressed, and the assistant says so rather than leaving it silent.

**What it does NOT license.** It does not license answering a bullet the owner did NOT ask (scope creep), nor reordering
bullets to fit a narrative. Order follows the owner; coverage follows the table.

## STANDING RULE (owner word, 2026-11-27) — RESTATE-THEN-CONFIRM BEFORE ADVISING, RECOMMENDING, OR IMPLEMENTING; NEVER INFER AN INTENTION YOU DID NOT READ

**The rule.** Before advising, recommending, or implementing anything the owner did not ask for in those exact words, the
assistant MUST first restate its understanding of the owner's intention in its own words, then either (a) confirm that
restatement matches the owner's actual ask, or (b) ASK for clarification when the restatement is uncertain. A
"helpful" interpretation that substitutes a different task for the one the owner actually wrote is the defect this rule
bans — not sloppiness, but a silent edit of the owner's request.

**Why it binds, measured.** On 2026-11-27 the owner wrote "figure out a SYSTEM to store/retrieve information collected
during enormous tasks", and the assistant answered as if the owner had asked to "include specs in the MTR" — a fluent,
confident, wrong substitution. The owner's correction was: "I haven't asked anything to include spec in mtr." The cost
was a wasted answer and a trust breach. The fix is not more care; it is a GATE: restate, then act only on the
restatement the owner confirms.

**Its cheapest enforcement.** Before a recommendation or an implementation, write one sentence: "What I understand you
are asking: <restatement>. If that is not it, stop me." If the owner has already been unambiguous, the restatement is one
line and the action proceeds; if the restatement is a guess, the action WAITS for confirmation. Never act on the guess.

**What it does NOT license.** It does not block acting on an instruction the owner gave in explicit, unambiguous words.
It blocks the case where the assistant's plan is the source of the task, not the owner's words. When in doubt between two
readings, ask — the owner's correction is cheaper than a wrong implementation.
