# HANDOFF 2026-11-06F — THE EVIDENCE CLASS, THE FALSIFIED PREMISE, AND THE BUSINESS PLAN THAT WAS OUTSIDE THE REPOSITORY

Sitting: 2026-11-06 (continues 2026-11-06E). Class declared: `orchestration`.
Two commits: `92277acb` (BUG-1310 fixed) and `f976c1d5` (D-3349). Two decisions minted: **D-3349**, **D-3350**.
Register: **1446 decisions / 1153 bugs / 163 tasks**, gov_sync 4 faces equal.

---

## 1. WHAT THE OWNER ASKED, AND THE THING THAT WAS ACTUALLY MISSING

Two asks. The first was to continue in consequential order from the owner's approvals. The second was sharper:
*"for business idea evaluation you still haven't recalled either from previous session or from those several archives
the plan and their related plan features — please do it."*

The owner was right and the failure was not recall, it was **location**. The business plan is **not in this repository
and never was**. It lives one folder up:

```
/Users/barn/Library/CloudStorage/Dropbox/claude projects/future poof maket research/brand strategey.md   (985 lines)
/Users/barn/Library/CloudStorage/Dropbox/claude projects/future poof maket research/c5_ultimate_review.md (225 lines)
/Users/barn/Library/CloudStorage/Dropbox/claude projects/business/ultimate_brand_frameworks_ranking.md   (1288 lines)
```

`archive/index.yaml` indexes `archive/` only (51 entries, 27,413,499,546 B), and `archive/` contains none of these.
D-3083 calls the business idea "the idea line" and gates it on four readiness checks **without pointing at the plan it
is the idea for** — so every session that tried to recall it searched a repository that could not contain it. That is a
one-home violation (C12) in the shape that costs the most: the plan existed, was detailed, and was unreachable.

---

## 2. THE RECALL — what the plan actually is

**`brand strategey.md` — "INTEREST VIABILITY FILTER (PHASE 0.5)"**, a standalone transfer document.

| Element | The plan's own content |
|---|---|
| **Thesis** | "Find out which of your interests are worth pursuing BEFORE investing months of research/effort." An AI- powered decision tool that analyses 10–15 interests/opportunities and ranks them by long-term viability. |
| **Tiers** | Tier 1 FREE "Quick Screen" (manual 5-factor scoring, 30 min, CSV) · Tier 2 PRO **$500** (10 automated metrics, PDF + dashboard) · Tier 3 ENTERPRISE **$5K–50K** (consulting + Bayesian modelling, delivered manually). |
| **User types** | 4, explicitly selected at the start, never auto-detected: **Solo individual**, **Startup** (VC-fundable), **Agency** (service positioning), **Corporate** (strategic initiatives). Each has DIFFERENT metrics and weights. |
| **Solo/agency metric set** | market CAGR 20 %, market size (modifier), job growth 15 %, demographic growth 10 %, automation risk 10 %, social adoption 10 %, regulatory environment 10 %, funding trends 10 %, skills gap 7.5 %, ESG 7.5 %, resilience 10 %. |
| **Startup metric set** | TAM 15 %, CAGR 15 %, market timing 10 %, defensibility/moat 15 %, GTM viability 10 %, unit economics 10 %, technical feasibility 10 %, regulatory risk 5 %, competitive intensity 5 %, exit potential 5 %. |
| **Maturity adjustment** | Established / Emerging / Disruptive, and the maturity class **re-weights the score** (Disruptive: growth ×1.25, competition ×0.5, risk ×1.5) and triggers warnings (e.g. "Disruptive + Solo = career risk"; "TAM < $1B is too small for VC"). |
| **Output discipline** | weighted 0–100 score, **confidence intervals** (±5 / ±10 / ±15 from data completeness and per-metric confidence), risk warnings, PDF/CSV, "not just scores — what they mean". |
| **Build sequence** | MVP weeks 1–2 (10 h: Tier 1 dashboard, Cloudflare worker, landing page, Stripe) → iteration 1 (maturity detection, warnings, PDF) → iteration 2 (Google Trends, BLS, UN, scenario analysis, Notion handoff). |
| **Success metrics** | 500+ free users month 1; 2–5 % free→pro; 10–20 Pro purchases ($5K–$10K); Tier 1 < 30 min; **accuracy 75–80 % validated against 5-year historical data**; 70 %+ analyses at High/Medium confidence; 80 %+ "would recommend". |

**`c5_ultimate_review.md` — the pragmatic correction to that plan.** It narrows the product to **SOLOIST-ONLY** and
records what four model critiques agreed on:

* **Keep:** ranges not point estimates (EV90, not one number) · a **binary guillotine before scoring** (do not spend
  computation on impossible ideas) · client market ≠ user location · **an outcome calibration loop as the only moat**
  (30/90-day feedback) · TTFD (time-to-first-dollar) modelling · channel/distribution feasibility · brutal priors for
  power-law markets (content/SaaS close rates 0.06/0.03).
* **Drop:** Wardley mapping exercises, the 14-sector heatmap, S++/S+ tier gamification, separate startup/corporate paths.
* **Its #1 risk, in its own words: "LLM Search Dependency = Citation Laundering."** An LLM can cite SEO spam, stale
  data (2023 masquerading as 2026) and non-representative outliers. **This is the same failure class this OS exists to
  prevent, and it is the reason the research lane's own doors, refs and verdicts matter here.**
* **THE THREE-LAYER DATA ARCHITECTURE — the part that answers the owner's question:**
  - **LAYER 1 — LLM web search (primary).** Fast, flexible, any niche. Weakness: can be stale or wrong.
  - **LAYER 2 — a curated, dated fallback** (the plan's "Google Sheet", recommended quarterly: Upwork median pricing,
    LinkedIn job counts, LinkedIn Economic Reports CAGR, Brookings AI-exposure). Source URL + date on every cell.
  - **LAYER 3 — user-reported outcomes (the moat).** 30/90-day check-ins: actual revenue, utilisation, close rate. After
    50 users the priors update themselves; **after 200 users "this IS the product".**
  - Its own rule: LLM first → if no 2024+ data or confidence Low → the curated layer → if both fail, output
    **"⚠ DATA GAP — manual research required". Never hallucinate.**

---

## 3. THE MAPPING — how much of that this lane can serve, TODAY

This is the honest answer to *"can the market-research feature be used for dynamic business idea evaluation?"* —
**partially, and the split is not arbitrary: it is the same split the plan's own Layer 1 / Layer 2 / Layer 3 draws.**

| Plan feature | Shape of the evidence it needs | Served by this lane? |
|---|---|---|
| Market CAGR, market size, funding trends, regulatory environment, automation risk, competitive intensity, moat narrative, GTM feasibility | **Documents and discourse about a market** — immutable text, judged once, cited | **YES — this is exactly the research lane.** A brief enumerates, the resolver stores the body, the evaluator judges it (`capability` / `evidence` / `discourse`), the reading states what the table supports. **D-3349 makes those judgements retrievable**, so a second evaluation of a related idea no longer re-pays for them. |
| The citation-laundering risk | Provenance that can be checked | **YES, and it is the lane's whole design**: content-addressed bodies, `ref:` citations that must be HELD or PRUNED-BUT-CITED, a rail that refuses a reading citing a row it was not shown, and a verifier from a different model family. The plan's #1 risk is the one thing this stack already solves. |
| "⚠ DATA GAP — manual research required" | A declared absence, never a hallucinated number | **YES**: absent is not zero (D-2957) is the same rule; a component that could not be measured is reported `absent` and the score says so. |
| Job growth (BLS), demographic growth (UN), search-volume trend (Google Trends), live funding rounds | **TIME SERIES** — a number per period, with a freshness/decay model | **NO — different feature.** The lane holds immutable documents; a time series is a stream. Nothing in a document store gives you "this quarter vs last quarter". |
| 30/90-day outcome calibration (revenue, close rate, utilisation) | **THE OWNER'S OWN FACTS**, appended over time | **NO — and it is the moat.** This is an append-only FACT ledger keyed by (idea, period), not a verdict ledger. It is small, sovereign, and it is the only part of the plan that cannot be researched at all. |
| Month-over-month re-evaluation of declared plans | A **time-indexed** record of what was declared, and a difference against what happened | **NO.** This is the layer that makes it "dynamic" — and it is the one the current stack has no home for. |

**Therefore, stated as an ontology rather than an opinion:** this lane answers *"what does the world say about X"* with
**immutable, judged, cited documents**. Business-idea evaluation needs *"what is X doing RIGHT NOW, and did my last
declared plan come true"* — **time series and outcomes**, which are different objects with different lifetimes and a
different failure mode (staleness, not drift). Calling them one feature would be exactly the classification drift this
system is built to prevent. **The correct shape is one lane, three stores, one join:** documents (this lane, built) +
series (feeds, not built) + outcomes (the owner's ledger, not built), joined by the idea identifier.

**And the gate is unchanged.** D-3083 (owner ruling) fixes the order: harness → pipeline drain → chunk → orchestration →
**THEN** the idea line. What changed this sitting is that the blocker "we do not know what the plan is" is **removed**:
the plan is now named, summarised, and pointed at. The remaining blockers are D-3083's four gates, not memory.

---

## 4. WHAT LANDED THIS SITTING (with receipts)

### 4.1 BUG-1310 — FIXED, and its sibling found in the same act (`92277acb`)

`refs_from_citations()` derives a reading's `refs` from its own `cand:` citations at **write** time, from the same rows
the table was shown. Seen two-sided: `--check` before → *"5 readings, 0 declare a ref, 5 written before the derivation |
25 citations, 0 resolve to no body"*; a new reading over `retrieval augmented generation` (the question's first, 6
citations, verified by `gemma-4-E4B-it-MLX-4bit` — a different family from the `gpt-oss-20b` judge, R5) → *"6 HELD, 0
PRUNED-BUT-CITED"*.

The **rail** (`--check`, fatal inside `just research-canary`) fastens on two faults only: a declared ref no citation in
its own row resolves to, and a declared ref whose bytes are neither held nor recorded as pruned. A pruned body with a
live citation is a **legal** state. Five historical rows are **measured, never faulted** — an append-only ledger's past
is a fact and a number is how a reader sees it.

The **sibling**: `citation_problems` compared bare hex from `REF_RE` against `{row["ref"]}`, and `body_ref` returns
`ref:<hex>` — so *every* ref a model could copy out of the table would have been refused as an invention. It had never
fired because no stored reading has ever written a `ref:` token, which is the other half of the same bug. Fixed, with a
two-sided control. Controls 19 → **23**.

### 4.2 D-3349 — the evidence class (`f976c1d5`)

`scripts/research_recall.py`: **127 standing verdicts + 3 distinct readings**, served with `status` + `citation`.
Derived, read-only, no table/index/database/cache; nothing written, so nothing to prune and nothing that can fall stale.
A **reject is retrievable** on purpose — the rejects are the rows that stop duplicate spend. Six clauses, all in the
decision; the two that matter most here:

* **two axes, two cells** (`stance` = what the source IS, `status` = what WE will do), with a control that reads the two
  DECLARED vocabularies and refuses if they intersect — the defect that once made `reference` mean both;
* **never mixed into the primitives**, enforced by scanning the module's own source for a database driver, the primitive
  reader and the primitive table names (GRADE: evidence quality ≠ recommendation strength).

Two things were **discovered by running it, not by reasoning about it**:
1. **Readings duplicated**: 6 stored readings stood on **3** evidence tables, and the first draft served all six as
   separate evidence. Fixed at read time by supersession on `table_sha16` (the lane's own `latest_wins` order, applied
   to the second ledger rather than invented again). The write-time half is **T-345**.
2. The census rail **refused the commit**: `tests/test_config_defaults_census_spec.py` failed 726 vs 727 modules because
   a new module is a new measured module. Re-recorded through the declared route (`--record --because D-3349`), ceilings
   unchanged. That is the rail working, not a bump.

`--check` on the live ledgers: `research_verdict=127, research_reading=3`, citations answerable **84**, refused **0**,
rows with **no ref: 46** (counted, printed, never hidden). Selftest **9/9**. Reachability gap declared as **T-344** (recipe
yes, MCP no).

### 4.3 T-343 — FALSIFIED BY MEASUREMENT, and closed as falsified

T-343 asserted that "two near-identical questions pay twice" because IR (91 candidates) and RAG (92) *"found the same
pages twice and judged the same bodies twice"*. **That was my claim and it was wrong.** Three independent measurements,
all zero:

| test | agent-harness × IR | agent-harness × RAG | IR × RAG |
|---|---|---|---|
| shared `canonical_url` (even normalised: scheme, `www`, trailing slash, query) | 0 | 0 | 0 |
| shared normalised title | 0 | 0 | 0 |
| shared stored `ref` (identical bytes) | 0 | 0 | 0 |

The 0.58-bodies-per-judgement reading was right about the **budget** and wrong about the **cause**: the cost is the **123
outstanding judgements**, not a page bought twice. Closed with the measurement as its receipt (identity cells are frozen,
so the correction lives in the receipt and in **T-345**, not in a rewritten title). **The specimen matters more than the
task**: an adjacent-sounding hypothesis, stated confidently, that the register would have carried as fact.

### 4.4 D-3350 — the free-tier exception, narrowed and dated

Permitted: **drafting/reviewing prose, docs, test skeletons**. Forbidden regardless of speed: **verification** (R5 stays
local, C22), **every governance write** (no decision/bug/task/ledger row authored by a cloud generator), **execution and
code generation**, **secrets/keys/`.env`**. Every call still passes `check_free_tier_delegate.py`'s **context canary** and
is logged with its `gen_model`. **Expires 2026-12-06, then VOID.** And its bound is declared honestly weaker than it
sounds: no rail reads the date yet — **T-346** gives it a reader.

---

## 5. HIDDEN CONFLICTS NAMED, NOT DISCOVERED LATER

1. **THE PLAN HAD NO HOME INSIDE THE REPOSITORY.** D-3083 gates "the idea line" without a pointer to the plan, and the
   plan lives outside every declared sync root. Fixing that properly needs a decision (a `refers:` clause or a governance
   note), not a handoff — this document is the recall, not the home.
2. **THE SURFACE RETRIEVES DUPLICATE READINGS UNTIL IT COLLAPSES THEM.** Fixed at read time; the ledger keeps growing at
   write time until **T-345** lands. An append-only ledger cannot be cleaned afterwards, so the guard belongs at the write.
3. **46 OF 133 ROWS CARRY NO REF.** They are judgements whose body was never resolved (or readings written before
   BUG-1310's derivation). The surface prints the number; nothing yet decides whether that is acceptable. It is the
   next honest question about the class, and it is not a bug yet.
4. **THE EXPIRY HAS NO READER** (T-346). A permission that lapses only if someone remembers is not temporary.
5. **`research_recall.py` IMPORTS `score_of` FROM `research_analyzer.py`.** Deliberate (one home for "absent is not
   zero"), but it means the analyzer is now a **library** as well as a CLI: a change to its scoring semantics silently
   changes retrieval. The dependency direction is one-way and should stay that way; if the analyzer is ever split, this
   import is the first thing to notice.

---

## 6. MANUAL STEPS (the owner's, in order, each with its expected output)

1. **See both new rails answer** (no model calls, ~2 s):
   ```
   cd "/Users/barn/Library/CloudStorage/Dropbox/claude projects/maxwell os 2.0"
   just research-canary
   ```
   Expected: `ok research_analyzer --check: every declared ref is held or pruned-but-cited` and
   `ok research_recall --check: complete, every citation answerable, and no primitive is reachable here`.
2. **Ask the lane what it already knows** (uses the local embedder; `--no-semantic` if the engine is down):
   ```
   just research-recall --query "graph-based retrieval over knowledge graphs"
   ```
   Expected: rank 1 = the verified RAG reading; rank 2 = the `microsoft/graphrag` verdict with `adapt / capability` and
   its ref.
3. **Decide the free-tier date.** D-3350 says 2026-12-06. If you want a different date, say so — it is one line in the
   record and one in T-346.
4. **The `## D-356` pair (still open, unchanged).** `DECISION-LOG.md` lines 627 and 642 are two *versions* of one
   decision ("capability, with the ratified curve still owed" vs "measured, not transplanted"). A repair script may only
   delete a byte-identical copy; choosing between two versions is a **history question for the owner**. Say which
   survives, or "leave both".
5. **Nothing else requires you.** D-3083's four gates are machine-checkable and every one of them is a command.

---

## 7. NEXT CRITICAL STEPS, IN CONSEQUENTIAL ORDER

1. **T-345 — the write-time re-read guard** (`--reread --because <reason>`, prints the row it matched). It is the
   measured waste, it is small, and it closes the half that a read-time collapse cannot.
2. **The remaining 64 IR judgements + 47 RAG judgements — prioritised, never swept** (≤10 per pass, ~6 bodies each, a
   reading after each pass so readings accumulate *with* the headroom). 52 bodies of room remain of 250 refs.
3. **T-344 — the agent door** (MCP binding over `research_recall.rank`, thin, no second scoring rule). The class exists
   and an agent still cannot call it.
4. **T-336 — give `claim_unsupported` a producer** (RARR attribute-then-verify, arXiv 2210.08726; the S5 checkpoint is
   absent, so the producer is a small report written *beside* it).
5. **T-346 — the expiry reader** (small, and it is what makes D-3350 a mechanism rather than a sentence).
6. **D-3083's four gates** — harness → pipeline drain → chunk → orchestration → then the idea line. Unchanged by this
   sitting, and now *informed* by it: the idea line's document half is already served by this lane.
