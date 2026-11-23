# MARKET RESEARCH 2026-11-05 — THE LANE'S MEASURED STATE, THE CANDIDATE VERDICTS, AND TWO VIDEOS

**Why this file exists (D-3038).** The owner asked three questions that the tree could only answer from
memory: *do the three research agents actually work*, *does `feed.opml` work and is it applied*, and *what of
five GitHub topics, one Karpathy interview and one IBM retrieval video is worth adapting*. Every claim below is
either a reading taken this sitting (the command or path is named) or a quote from a **stored ref** under
`research/refs/` (D-3324: a citation names bytes this repository holds). Nothing here is recalled.

**The refs this file rests on** — all `verify` green, 18 refs / 0 faults at the time of writing:

| ref | what it is |
|---|---|
| `ref:07dac445e6d36b72` | youtube.com/watch?v=3wCkFtIz88g — *How The #1 AI Engineer in The World Actually Uses AI* (Nick Saraev; guest Andrej Karpathy per the video's own description), 1,581,302 B |
| `ref:ca552c08111a64f4` | youtube.com/watch?v=rXFV1ivDe6c — *Are Vector Databases Still Needed? RAG, AI Agents & Search* (IBM Technology), 1,506,059 B |
| `ref:d54e0955cb2b883c` `ref:3e77edada386789b` `ref:978a1f9f20dfa537` `ref:6e0c499a9f8453b2` `ref:92e4cdcd57344b5a` | github.com/topics/{deep-research, research, web-search, trends, search} |
| `ref:8d2c5caff42ac811` | KnockOutEZ/wigolo README (29,812 B) |
| `ref:923e4e31e282d525` | mvanhorn/last30days-skill README (31,812 B) |
| `ref:61cb4e6e8f70b951` | Future-House/paper-qa README (60,496 B) |
| `ref:c4b4993644afedb9` | gomate-community/TrustRAG README (16,744 B) |
| `ref:5f88798debcc8706` | karust/openserp README (22,224 B) |
| `ref:05c3195304b2d0f4` | zhuyansen/new-term-radar README (54,254 B) |
| `ref:5bc522464ed362d9` | 666ghj/BettaFish README (37,829 B) |
| `ref:1bda80ca1bf6af9a` | bytedance/deer-flow README (380,614 B) |

---

## 1. THE THREE ROLES — DESIGNED 2026-10-31, ZERO BUILT

The researcher → analyzer → evaluator design was written on 2026-10-31
(`governance/NOT-YET-EVALUATED-RESEARCH.md` §3). **MEASURED 2026-11-05: no role object, no DAG, and no run
exists for it.** `temp/runs/` holds `fanout_*` and `harness_*` runs from 2026-10-15 and nothing else; no file
in the tree names a research role; `just --list` has no research-run verb that composes the three.

| role | declared seat | built? | what actually exists |
|---|---|---|---|
| **researcher** (what is Maxwell-relevant) | rung A shell/API, no LLM; Phi-4-mini only to summarise *fetched* text | **HALF** | `scripts/research_ref.py` — 18 declared doors, `search` / `resolve` / `resolve-top` / `verify`, 18 known-answer controls, the ref store. This is the discovery half and it works (`just research-canary`: 4/4 lanes). |
| **analyzer** (what to dive into) | gpt-oss-20b-MXFP4-Q8 | **NO** | the classifier exists and is the R5 reviewer, but nothing feeds it a research candidate set. There is no candidate set to feed. |
| **evaluator** (rank + verdict + register) | S-tier reasoning + a deterministic rail + the owner gate | **NO** | the register it would write to is this file, written by hand; `route_mint` would accept its records, but no process produces them. |

**What is missing is a JOIN, not a component.** The durable runner (`pipeline/research_run.py`: 38
known-answer controls, detached workstreams, TERMINAL-marker collection) and the doors (`research_ref.py`)
exist and do not know about each other. A market-research pass today is: a human or agent types
`just research-ref search`, reads the candidates, resolves a few, and writes prose. There is no candidate
record, no dedup across lanes, no verdict row, no citation assembly.

**Consequence for honesty.** Any sentence in this repository that implies market research *runs* is drift.
This section is the correction: **one half of one role, plus the substrate the other two would sit on.**

---

## 2. `feed.opml` — IT WORKS, AND IT IS *NOT* APPLIED BY ANYTHING

**MEASURED.** 398 lines, 114 `<outline>` elements, 43 GitHub topic feeds, parses clean
(`xml.etree.ElementTree`, 2026-11-05). A grep for a reader over `scripts/`, `pipeline/`, `config/` and
`justfile` finds exactly one non-comment reference: `config/curator_intake.yaml#rss_opml` —
`route: 'feed.opml / FreshRSS-compatible OPML import'`, i.e. a declared **import path**, not a consumer.

So the accurate statement is: `feed.opml` is a **standing list a review sitting reads** (D-3161: a topic feed
is mined EXHAUSTIVELY, not skimmed). It is **declared, not applied** — nothing turns a topic into a request,
and nothing turns a repo into a candidate row. That is the same missing join as §1.

**What changed this sitting.** Five topics added under the GitHub Topic Feeds outline, each carrying what it
feeds and what to read it for (2026-11-05 block): `deep-research`, `research`, `web-search`, `trends`,
`search`. Head `dateModified` bumped. The five were also mined, through the **API** rather than the topic
pages: 5 × `api.github.com/search/repositories?q=topic:<t>&sort=stars&per_page=40` → **191 unique repos**
with stars/license/`pushed_at`/archived as fields (`temp/market_research_topics_20261105.json`).

---

## 3. CANDIDATE VERDICTS — so none of them can be re-proposed from memory (D-3038)

### 3a. ADAPT (the technique, natively; the dependency is REFUSED by name)

| candidate | what is worth taking | what is refused, and why |
|---|---|---|
| **wigolo** (`ref:8d2c5caff42ac811`, 5.5k★) | A per-result **evidence score decomposed into semantic + lexical + engine_consensus**, a **junk flag** on weak results, **failed engines reported per response**, and **stale cache labelled**. `research_ref` today emits a flat candidate list and a note string — it has none of these, and "which doors failed" is the difference between a reading and a vibe. | The dep: AGPL-3.0, Node ≥ 20, ~1.5 GB on-disk browser engine, and a tiered router that escalates into a headless browser on anti-bot challenges. A captcha fight is the one thing BUG-1265 measured as unwinnable and D-3038 already refused. |
| **last30days-skill** (`ref:923e4e31e282d525`, 66.7k★) | The **recency-window + engagement-weighted + momentum-labelled** shape for the `trends` lane: a claim about a 30-day window, scored by what people actually engaged with (upvotes, likes, transcripts, odds), with the window declared. Keyless sources: Reddit, HN, Polymarket, GitHub, arXiv, Techmeme. | X / TikTok / Telegram require keys, and Telegram is named against `SCRAPECREATORS_API_KEY` in its own README; a hosted scrape API is C1/C3. The skill form is fine (it is a SKILL.md), the paid sources are not. |
| **paper-qa / PaperQA2** (`ref:61cb4e6e8f70b951`) | The **citation-grounded answer** shape, and one thing this repository does not have at all: paper **metadata with a retraction check** (citation counts + journal quality + retraction status are fetched as metadata, not inferred). A stored ref that points at a retracted paper still `verify`s green today. | The dep: LiteLLM, a Numpy vector DB, and **OpenAI embeddings/models by default** — a second retrieval stack beside SQLite+FTS5+sqlite-vec, which C21 forbids. |
| **TrustRAG** (`ref:c4b4993644afedb9`) | The **"reliable input, trusted output"** split: input trust is a property of the RETRIEVAL step, output trust of the GENERATION step, and the framework refuses to conflate them. That is the same distinction as "a rung-B hit is not evidence" and as L5 `verify` being fail-closed. | Configurability as a product: every component pluggable is C28 bloat for a stack that already has one component of each kind. |
| **ast-grep** (~16.5k★) + **ripgrep** (69.7k★) | The **code lane's sovereign answer to an auth-only `gh_code`**: clone shallow, search structurally. Cheaper than a PAT, works offline, and answers "how does this project do X" better than a code-search API. | Nothing — both are already installed or one `brew install` away, and neither is a dependency of the pipeline. |

### 3b. REFERENCE (the shape, never the code)

`openserp` (`ref:5f88798debcc8706`) — a multi-engine JSON broker that returns **source engine + rank** per
result; dep refused (Go + Docker + a browser that loads the search page). `deer-flow`
(`ref:1bda80ca1bf6af9a`, 85.0k★) — the long-horizon harness shape (plan → sandbox → memory → code), cloud
sandbox refused. `BettaFish` (`ref:5bc522464ed362d9`, 42.6k★) — public-opinion analysis across platforms with
no framework dependency; GPL-2.0 is a derivative flag. `new-term-radar` (`ref:05c3195304b2d0f4`) — a daily
"new-term" radar; read for the novelty-detection heuristic, not the X dependency. The report-writing family
(`stanford-oval/storm`, `assafelovic/gpt-researcher`, `dzhng/deep-research`, `Alibaba-NLP/DeepResearch`,
`InternLM/MindSearch`, `zilliztech/deep-searcher`) — all assume a frontier cloud model and most assume a
sandbox; REFERENCE the outline-then-write discipline only. `VIDA-NYU/ache` — a focused, domain-bounded crawler;
the only shape on this list that is a legitimate rung-C crawl policy.

### 3c. REJECT (named, with the reason, so the next session does not re-litigate it)

- **firecrawl** (198.9k★, AGPL-3.0) — hosted-first web-data API; the sovereign part is a browser and the point is the cloud. C1/C3.
- **exa-mcp-server, anysearch, search2ai, mcp-searxng, hermes-web-search-plus, wigolo-as-dependency** — each is a *second HTTP surface* beside `pipeline.acquisition.net` (C21) and each routes through a cloud key or a proxy.
- **meilisearch / typesense / sonic / zincsearch / manticore / opensearch / doris / qdrant** — server-shaped search DBs. Maxwell's SQLite + FTS5 + sqlite-vec is the correct shape at this corpus size; D-3161 already ruled this, and it is unchanged.
- **ScrapeGraphAI / getmaxun / whoogle-search / googler** — scraping and consent-wall tooling. BUG-1265's measurement is the ruling: the sovereign path is rung A plus a local clone, never a scraper war.
- **`jarun/ddgr`** — a DDG CLI. No advantage over the declared `ddg_html` door, which already answers 200 with ten result rows.
- **`TheAlgorithms/*`, `microsoft/qlib`, `AirSim`, `carla-simulator`, `ipatool`, `linux-command`, `list.js`,
  `flexsearch`, `Flow.Launcher`, `TanStack/router`** — in the `search` / `research` topics because those words
  are broad. Out of lane entirely; listed so their presence in a future topic page is not mistaken for a signal.

---

## 4. THE KARPATHY VIDEO (`ref:07dac445e6d36b72`) — FIVE ALIGNMENTS, ONE ADAPT

**Honesty limit, first.** YouTube's `timedtext` endpoint answered **HTTP 200 with 0 bytes** for both the ASR
and the manual caption track (measured twice, two URL forms), so the transcript could not be archived. What is
citable is the publisher's own description and chapter list. **A chapter title is a claim by the publisher, not
a reading of the technique** (D-3273).

Chapters, verbatim from the description: *Plain English and Short Prompts · Pictures Beat Long Explanations ·
Why He Doesn't Trust Benchmarks · His Weird Model Tests · Building Fixes: HackerTube · Cheap Filters, Then
Sonnet Subagents · Share the Data, Not the App · Why He Is Polite to Claude.*

| chapter | Maxwell's existing rule | verdict |
|---|---|---|
| **Cheap Filters, Then Sonnet Subagents** | the delegation cascade (DELEGATION ROUTING; the 12.7× / 4.1× cost ratio measured in D-3273 and explicitly **CLAIMED, not budgeted**) | **ALIGNED, and this is the gap**: the research lane has no declared cascade because it has no analyzer to cascade *to*. Rungs A/B/C are all $0; the unbudgeted step is the model that READS 40 candidates — which is exactly the missing role in §1. |
| **Why He Doesn't Trust Benchmarks** | D-3161: a vendor throughput claim is a HYPOTHESIS until a device-matched receipt exists | **CONFIRMS** |
| **His Weird Model Tests** | BUG-492: a detector nobody has seen fail is a comment; every gate here carries known-answer controls | **CONFIRMS** |
| **Share the Data, Not the App** | C2 (no vendor lock-in) / open formats / content-addressed evidence | **CONFIRMS** |
| **Plain English and Short Prompts** | — | **NOT ADOPTABLE as a rule.** It is a preference about a human's prompts, and this repository's prompts are ratified artifacts with their own contracts. Recording it prevents a future session from "simplifying" a ratified prompt in its name. |

**The one ADAPT:** a **declared per-lane model cascade** — the filter model, the escalation condition, and the
ceiling — as a config block, so "cheap filters then one good model" is a rule with a home (C12) rather than a
habit. It lands only when the analyzer exists (§7.1); before that it would be a declaration nothing reads.

---

## 5. THE IBM VECTOR-DATABASE VIDEO (`ref:ca552c08111a64f4`) — CONFIRMS; NOTHING TO ADOPT

Chapters, verbatim: *What Vector Databases Actually Do · **The Retrieval Pyramid** · 3 Reasons You Might Not
Need a Vector Database · Agentic Search vs Vector Search · Do Long Context Windows Make Retrieval Obsolete? ·
The Hidden Costs of Embeddings and Vector Indexes · When Vector Search Outperforms Keyword Search · Vector
Index vs Vector Database · How to Decide the Right Retrieval Approach.*

**The pyramid is already built, one level further than the video goes.** `pipeline/retrieve.py` declares six
modes in ascending cost — keyword SQL → FTS5 → sqlite-vec cosine → **hybrid RRF** (D2176) → graph expansion
(D2205 P1) → agentic critique loop — with a cross-encoder rerank gate (D2521) and a declared degradation to
FTS when sqlite-vec fails to load (C23). The video's "3 reasons you may not need a vector DB" land on three
decisions this repository already took: FTS-first fusion, an index **inside** the database you own rather than
a second daemon, and local `bge-m3` embeddings rather than a metered API.

**Verdict: NO ADOPTION.** Recorded here so it is not re-proposed. One residual worth a MEASUREMENT (not a
decision): *"the hidden costs of embeddings and vector indexes"* — Maxwell has never measured its own
sqlite-vec index maintenance cost on this corpus. That is a cheap probe and belongs on the task register, not
in a decision.

---

## 6. HIDDEN CONFLICTS AND FUTURE TAX THIS PATH CREATES (named, not discovered later)

| id | conflict | status |
|---|---|---|
| **C-30** | The ref store grew **310 KB → 6.6 MB** in one sitting (18 refs; two YouTube pages are ~1.5 MB each). Git history is permanent, so a ceiling bounds the working tree and **not** the history. | **CEILING DECLARED** (D-3327: 250 refs / 32 MB, tri-state reading on `--check`). Pruning is PLAN-ONLY; the apply is OWED. |
| **C-31** | A per-request-volatile HTML page (measured: same URL, 8 s apart, same size, different sha) can never be re-verified after its body is pruned — the citation survives, the evidence does not. | **NAMED.** The prune plan skips any ref a decision cites; the residue is only for uncited refs. |
| **C-32** | **This sitting mined the topic pages before querying the API.** Five topic pages = 2.6 MB of presentation-layer HTML for a repo list the search API returns in ~40 KB with stars/license/pushed_at as FIELDS. Both rows are declared doors; the API row is strictly better for this question. | **RECORDED as a lesson**: a scrape of a presentation layer is a rung-C reading of something rung A answers. The 5 topic refs stay (they are the discovery receipt) and are not the source of any count in this file. |
| **C-33** | `problems_for_row` lets a ref with `raw_kept: true` and **no body** pass silently — the same shape as a citation nobody can read. | **OWED**, untested branch. Named in D-3327's payload. |
| **C-34** | `feed.opml` gained five topics that **nothing reads**. Adding a feed is not applying a feed. | **NAMED in §2.** The join is §7.1. |
| **C-35** | Every "market research" sentence in the tree that implies three running agents is drift. | **CORRECTED by §1 of this file.** |
| **C-36** | A video's chapter title used as evidence for a technique is a verdict claiming more than its instrument. | **NAMED.** §4 and §5 label the instrument as the publisher's abstract. |

---

## 7. NEXT CRITICAL STEPS, in consequential order

1. **THE JOIN (highest leverage, and it needs no model).** One declared verb — `research-brief` — that
   (a) enumerates candidates from rung A for a named question, (b) resolves the top N through rung C, (c)
   writes a candidate set as JSONL with `ref`, `source`, `lane`, `stars`/`fetched_at` and a verdict column
   left EMPTY, and stops. Deterministic, no LLM, journaled. That is the analyzer's input, and it is the first
   thing that makes the three roles real.
2. **Retention apply** — `verify --prune --apply` behind a licence, plus the `raw_kept`/missing-body branch
   (C-33).
3. **The evidence score** — wigolo's one good idea, natively: `semantic`, `lexical`, `engine_consensus` per
   candidate, and a junk flag. Cheap, deterministic, and it makes a rung-B list judgeable.
4. **A rung-B rate limiter** — `search` walks every declared door on every invocation; courtesy is currently
   the caller's.
5. **An extract envelope** — fetched text is untrusted input; an `extract.txt` pasted into a decision is a
   prompt-injection surface and should be written inside an explicit DATA envelope.
6. **BUG-1264** — the diff-scoped review decision (the R5 gate hashes the FILE, not the diff).

---

## 8. AMENDMENT 2026-11-23 — THE `last30days-skill` QUESTION, ANSWERED FROM THE STANDING VERDICT (NOT RE-LITIGATED)

**The ask.** Owner: "can we utilize, reference, or adopt this in market research for general, business-idea viability,
trends and Maxwell OS improvements — https://github.com/mvanhorn/last30days-skill".

**The answer is §3a's, and §3a is not re-decided.** `last30days-skill` was adjudicated 2026-11-05: *adapt the
recency-window + engagement-weighted + momentum-labelled shape; refuse the paid-source dependency by name.* D-3038
exists so the next session reads the verdict instead of re-running the negotiation. What this section adds is only
what measurement today changed, and where each of the owner's three use cases actually lands.

### 8a. Re-read today (`api.github.com` + `raw.githubusercontent` + `CHANGELOG`, 2026-11-23 21:05)

MIT, Python, **73,336★** (66.7k on 2026-11-05), pushed same day, v4.6.0, 57.6 MB. `SKILL.md` declares
`optionalEnv: SCRAPECREATORS_API_KEY, OPENAI_API_KEY, XAI_API_KEY, X_BEARER_TOKEN, OPENROUTER_API_KEY,
PERPLEXITY_API_KEY, PARALLEL_API_KEY, BRAVE_API_KEY, APIFY_API_TOKEN, AUTH_TOKEN, CT0, BSKY_*, TRUTHSOCIAL_TOKEN,
XIAOHONGSHU_API_BASE` and `bins: node, python3`. The CHANGELOG now declares a leg that was not in the 11-05 reading and
that matters more than the social ones: **`--corpus` "register local directories as a private, offline, deterministic
source; matching notes rank alongside social evidence under a LOCAL ONLY badge and are excluded from hosted publishing
and agent JSON by default"** (PR #808), plus a `library.db` with O(1) incremental indexing, content-hash dedup,
owner-only permissions, brief-first precedence and `## From your files` redaction.

### 8b. The three verbs, each with its reason

| verb | verdict | reason |
|---|---|---|
| **UTILIZE** (run it as the research tool) | **NO** | Paid lanes are C1 (ScrapeCreators / Bright Data / Apify / X bearer are metered); the query and the read corpus leave for a dozen third parties (C3); its synthesis is an **agent judge with no verifier** — a second epistemology beside stage5's fail-closed NLI and R5 (C16/R5). |
| **REFERENCE** (read the shape, never the code) | **YES — already standing** | The window + recency weight is *already home*: `config/acquisition.yaml#score.recency_weight: 0.35`. The engagement-score *shape* is already home as the three-component evidence score (`semantic 0.45 / lexical 0.30 / engine_consensus 0.25`, `junk_stances`, `uncitable_stances`) — §7.3 landed it. Read it for two things only: the **`--corpus` LOCAL-ONLY badge** (external and private evidence ranked in one table, provenance kept separable) and **`library.db`** (finished briefs as first-class objects with content-hash dedup and an incremental index). |
| **ADOPT** (depend on it) | **NO** | 159 KB `CONFIGURATION.md` is a second config home (C12); `uv`/`node` deps and an agent-skill host Maxwell OS does not run (C25 says MCP); C28 bloat for a surface that is already declared. |

### 8c. Where each of the owner's use cases lands

- **General research** — the **keyless subset only** (Reddit JSON, HN, Polymarket, GitHub, arXiv, Techmeme) is $0 and
  needs no account, so it is the one unit that could be adopted natively behind the acquisition lane: fetch →
  candidates with all fields populated and the **verdict column left EMPTY** → pen. Never the store, never a brief.
- **Business-idea viability** — it is a **signal source, not an instrument**. Viability needs (i) complaint volume over
  time, (ii) who already sells into it, (iii) willingness to pay. It answers (i) partly and (ii) barely; (iii) has no
  leg at all (Polymarket prices *events*, not businesses). T-438 stays the binding rule: **the research window is not a
  population**, and popularity is not demand.
- **Trends** — the one place the shape earns its place, and only inside a lane **declared untrusted by construction**.
  Engagement velocity imported into the principle store would be popularity-as-corroboration, a category error against
  fail-closed verification.
- **Maxwell OS improvements** — two are worth taking and both are cheap: (1) the **LOCAL-ONLY badge**, i.e. every row
  records whether its evidence may leave the machine; (2) **`observed_at` as a mandatory field on any stored count**,
  because a brief that carries live upvotes without a timestamp is unfalsifiable (the C-31 class).

### 8d. Hidden conflicts this re-opens (named, so the next session pays once)

| id | conflict | standing |
|---|---|---|
| **C-37** | **Ambient dependency widening.** Its sources "auto-enable when `*-pp-cli` is on PATH": installing a CLI the config never named silently widens the network surface. That is the inverse of C22 (explicit opt-in). | NAMED. Rule: a source is enabled by a *declaration*, and a PATH probe may only ever *refuse*, never *enable*. |
| **C-38** | 159 KB `CONFIGURATION.md` is a second config home (C12) if imported. | REFUSED by §8b. |
| **C-39** | Its "agent judge synthesises" is a synthesis with no verification leg; importing it puts a second epistemology beside stage5. | REFUSED by §8b. |
| **C-40** | The 30-day window is a default in a prompt, not a declared value. Adopting the shape without moving the window into config reproduces "declared, not wired". | NAMED. The window is a config key or the shape is not adopted. |
| **C-41** | Live counts decay: a stored brief is unfalsifiable without `observed_at` (same class as C-31). | NAMED; see §8c(4). |

### 8e. One addition proposed, and REFUSED until the owner says the word

The skill's **"Secret Signals"** heuristic is the only *ontological* idea here that Maxwell OS has no home for: a single
observation becomes evidence only when it is **out of character** (a patent filing for something unshipped; a job req
for an unannounced product). Maxwell's admissibility rule is *convergence* (n≥2 independent, NLI-verified), so a
one-source anomaly is currently inadmissible at any confidence. The candidate type is a **LEAD**: `n=1`, admissible as
a lead, carrying `observed_at` and `why_out_of_character`, **never citable by stage5**, never a row in the principle
store. It is proposed and **not built**, because widening the admissibility vocabulary is a decision and every widening
is a decision (shrink-only discipline).

### 8f. Consequence for §7

§7.1 (**THE JOIN**) is still the highest-leverage market-research step and is still **unbuilt**; nothing in this
amendment moves it. Everything above is reading, and reading without the join is how this lane accumulated 25
market-research documents and one verb's worth of machinery.
