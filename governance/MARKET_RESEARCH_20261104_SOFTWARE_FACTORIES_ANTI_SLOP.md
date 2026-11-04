# Maxwell OS — Market Research 2026-11-04: Software Factories & Anti-Slop Literature

> **Source:** owner request — cross-examine 9 external resources against Maxwell OS and classify each
> (D-3161: ADOPT / ADAPT / REFERENCE / WATCH / SKIP, reason recorded — D-3038: what we reject we register).
> **Authority:** D-3161, D-3274, D-3038, D-3109, D-3273, D-3036, D-3284/D-3285, C1/C2/C3/C6/C12/C27/C28.
> **Method:** each verdict is grounded in a read of the resource vs. the CURRENT Maxwell rails; external numbers
> are attributed to their source (D-3273 — a Maxwell verdict claims only what its instrument measured).

## Classification

| # | Resource | Verdict | Why (mapped to a Maxwell rail already in force) |
|---|----------|---------|--------------------------------------------------|
| 1 | YouTube — Dexter Horthy, "State of Software Factories / Slop Bench" | **REFERENCE** (+WATCH Slop Bench) | A talk, not an artifact. Maxwell is already a *measured* factory (red-loop-first D-3036, reject-register D-3038, cite-a-reading D-3109). Slop Bench is a public benchmark not yet shipped → WATCH, no build. |
| 2 | humanlayer/12-factor-agents | **ADAPT** (audit lens, no code import) | The 12 factors already have a home here: own control flow → `delegate_journal` (D-3036/BUG-844); tools-as-structured-outputs → deterministic rails; unify execution+business state → ledger/receipts; compact errors → C16; stateless reducer → D-3284 "local model is an INSTRUMENT, one-shot". Cheap harvest = a 12-point self-audit checklist, nothing wired. |
| 3 | SlopCodeBench (arXiv:2603.24755) | **REFERENCE** (+WATCH) | Evidence, not infrastructure. "Explicit quality guidance cuts initial verbosity/erosion up to ~1/3" already backs the golden/few-shot discipline; its 14.8% best-pass / 2.3× verbosity / 2.0× erosion figures are the PAPER's, never Maxwell's own (D-3273). Building the 36-problem/196-checkpoint bench = over-engineering (C27/C28). WATCH for a lightweight erosion/verbosity audit lens later. |
| 4 | aaif.io | **REFERENCE** | The 8 working-group taxonomy (Accuracy & Reliability, Agentic Commerce, Governance/Risk/Regulatory, Identity & Trust, Observability & Traceability, Security & Privacy, Workflows, Taxonomy & Landscape) is an alignment landscape, not code. |
| 5 | humanlayer.dev/blog resources | **REFERENCE** | Thesis chronology (RPI→QRSPI; "token use / task count ≠ maintainability"). Already encoded as "a number without an instrument is a claim" (D-3109/D-3273). |
| 6 | GitHub topics: orchestration / anti-slop / ai-slop | **ADOPT** (standing feeds) | Added to `feed.opml` 2026-11-04; mined exhaustively to the relevant set per D-3161 (the topic page is a RANKING, not a census). |
| 7 | miqdadbadjuber/anti-slop | **SKIP** (+REFERENCE SKILL.md pattern only) | It is an `npx`/npm tool → external dependency (C1/C3 sovereignty, C2 no lock-in); "direction comes from DESIGN.md" = a SECOND home for anti-slop policy (C12/D-3034). Maxwell already owns anti-slop rails: D-3036, D-3038, D-3109, D-3273. Reference only its SKILL.md packaging shape if Maxwell ever ships skills. |

## Cross-examination summary (what Maxwell already owns)

No resource above is a *replacement* for an existing Maxwell rail — every "adopt-able" idea is already
encoded, which is the point D-3161's best-in-class-default rule exists to confirm:

- **Anti-slop / drift-proof grounding** is already D-3036 (red loop before a fix) + D-3038 (register refusals)
  + D-3109 (every recommendation cites its reading) + D-3273 (a verdict claims no more than its instrument
  measured) + D-3283 (an unread declaration is unenforced). The literature VALIDATES these; it does not
  supersede them.
- **Software-factory scaffold** is already D-3284/D-3285 (local model = INSTRUMENT, paid host = CONDUCTOR,
  invocation contract enforced by a script) + the ladder (`just health-boot`/`health-full`) + the
  decision/bug/task registers. The 12-factor list is a *lens*, not a gap.
- **Sovereignty (C3) outranks cost (C1)** — the single rule that decides whether any of #1-#7 may even be
  fetched onto this machine as a dependency.

## Consequential next actions (pointer — see the session's forensic audit, not re-derived here)

1. **BUG-1172 (HIGH, OPEN)** — re-measure and close/update: its body still says "instrument to build:
   `scripts/check_free_tier_delegate.py` … until it exists", but that door NOW EXISTS and is the governing
   surface/canary writer (2026-11-03/04). The surface tap reads clean (`markers_found []`); the groq CANARY
   still reads GOOSE — the agent's self-name, not repository text — a canary false-positive to re-measure.
2. **D-3205 / D-3208** — re-scope to the D-3284/D-3285/D-3306 premise (local=INSTRUMENT, conductor=ACTIVE host)
   is an **owner-lane act** per D-3306's own text; a recommendation with receipts is owed, not a silent rewrite.
3. **BUG-1165 / BUG-1169 (MED, OPEN)** — the executable tail of D-3306 (per-model thinking-effort; three ids
   DECLARED in engine.yaml, not left to `configured: true`).

*This record is a classification (D-3161/D-3038). It changes no rule, mints no decision, and touches no
pipeline stage.*
