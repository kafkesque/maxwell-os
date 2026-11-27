# Market Research — @aiDotEngineer latest videos (AI Engineer World's Fair / CODE Summit 2026)

**Date:** 2026-11-27 · **Method:** YouTube transcript extraction of the 30 most-recent uploads (Nov 10–27
2026); 15 analysed against Maxwell OS aspects (governance, orchestration, research, tool calling, safety,
self-testing, maintenance, optimization, knowledge pipeline). **Caveat:** machine-transcribed; long talks
truncated to opening sections; findings grounded in actual transcript/description text, not inferred.

## Verdict table (abridged — full survey in the delegate report)

| # | Video | Core technique | Maxwell aspect | Verdict |
|---|---|---|---|---|
| 1 | Glean (Jev) — decision models for yes/no | Replace bounded classify/rank/route with a **decision model**: 8× lower latency, 99.2% on-time, zero invalid outputs | Optimization, S1.3 prefilter, S5 verify | **ADAPT** (pattern; model stays LOCAL, C1/C22) |
| 2 | Weitekamp — recursive decision models | "System One" fast classifiers; reasoning = many small decisions | Pipeline decomposition | **ADAPT** |
| 3 | Osman — local AI in production | quant/memory-bandwidth/batching; local Qwen 27B 51 tok/s vs GPT-5.5 cloud 34 | C1/C3/C22/C24 | **ADAPT** (validate + sharpen local stack) |
| 4 | Petrov (Intel) — SKILL.md ablation | Split a skill into checkable claims; run with vs without; map teaches/already-known/makes-worse | Governance, AGENT_RULES | **ADAPT** (ablation audit of governance docs) |
| 5 | Kotyal (AWS) — Kiro SMT/SAT | Formalize spec to SMT-LIB; catch contradictory rules before agent codes | Governance, session-plan rails, C12 | **ADAPT** (pre-commit consistency check) |
| 6 | Martin (Anthropic) — 1,000 agents | Coordination tables + self-reassignment + "dreaming over transcripts" | Orchestration, S2/S4, memory | **ADAPT** |
| 7 | Agrawal (Duolingo) — 225k lines of tests | Untested-code → PR → lifecycle manager → human gate; coverage 11%→24% | Self-testing / self-regression | **ADAPT** |
| 8 | Buykin (Maersk) — maintenance | Mutation-test the prose; 18-question audit; weekly pruning | Maintenance, forensic audit | **ADAPT** |
| 9 | Horthy — 12 rules anti-slop | Slop Code Bench (~16%); lint against slop; forward/back pressure | Quality, governance | REFERENCE |
| 10 | Ronacher — workshop over factory | Unchanged harness a year; human attention is the limit; open formats | C27/C28/C2 | REFERENCE |
| 11 | Lloyd (Warp) — factories-as-code | Recorded agent runs; code-defined closed loop; swappable models | C21, self-improvement | **ADAPT** |
| 12 | Sumner (Anthropic) — ship millions of lines | Tests that predate the project make agent code trustworthy | R5, S5 | REFERENCE |
| 13 | Yegge — software factories | "Don't try to make LLMs smarter" (bitter lesson); memory control | Organization | REFERENCE |
| 14 | Almeida — automation gap | Decision models framing; overpromise/underdeliver | C1 | REFERENCE |
| 15 | Willison — 2026 in LLMs | Prompt injection + rogue agents; productivity question | Safety (C22) | REFERENCE |

## Top 5 improvements (ranked by cost/time/accuracy leverage)

1. **Ablation audit of governance docs (Petrov #4).** Split `governance/AGENT_RULES.md` +
   `CONSTITUTION.md` + config thresholds into checkable claims; run the generator on a fixed task suite
   with vs without each claim; emit teaches / already-known / makes-worse. Prune the ~70%-known lines to
   reclaim context and sharpen compliance (C12). *Cheapest, immediate accuracy/context win.*

2. **Local "decision model" layer for bounded steps (Glean #1 + Weitekamp #2).** Extend the DeBERTa-NLI
   pattern already in `stage5_verify.py` to `stage1_3_prefilter.py` (routing) and `stage4_merge.py`
   (classify) via a LOCAL fast classifier. NOT cloud Jev (violates C1/C3/C22); the pattern transfers, the
   model stays local. ~8× latency/cost cut on those steps.

3. **SMT/SAT consistency check on governance rails (Kotyal #5).** Pre-commit step that formalizes
   session-plan rails + decision-register rules into SMT-LIB and flags contradictory rules before an agent
   acts — hardens the "session-plan rails gate commits" mechanism and C12d.

4. **Closed-loop self-testing + mutation-testing + weekly prune (Duolingo #7 + Maersk #8 + Lloyd #11).**
   Record every pipeline run as an eval trace; a lifecycle manager finds untested stages, opens self-fix
   PRs, human gates merge; mutation-test the prose (break one rule, require a red test); adopt the
   18-question audit as the forensic-audit checklist; weekly prune of dead config/rules (C19).

5. **Coordination tables + "memory dreaming" for S2/S4 (Martin #6).** S2 lead agent maintains a SQLite
   coordination table of cluster→FB claims, reassigns subagents dynamically, then "dreams" over merged
   transcripts to detect/repair conflicting or poisoned FBs before S5 verify.
