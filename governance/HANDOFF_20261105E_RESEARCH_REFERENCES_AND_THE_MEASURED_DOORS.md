# HANDOFF 2026-11-05E — THE RESEARCH DOORS, MEASURED: A CITATION NAMES BYTES, AND A FAILED ATTEMPT IS NOT A READING

**Head at close** `46b8ba56` · **whole-set scan** 219 line(s), **0 fault(s)**, 729.0 s at that head
(fingerprint 572d2bc82376624b) · **registers** 1421 decisions (stamp a3713335874332a0) / 1108 bugs
(296 open, DIVERGENT 0) / 71 open tasks · **canary** 4/4 lanes answering.

---

## 1. What the sitting was asked, and what it found instead

The owner asked whether market research actually works, and asked for a fix that does not assume. Measured, the
answer was two defects — and the first one was in this repository's own record, not in the internet.

**The record was wrong in ONE direction.** `NOT-YET-EVALUATED-RESEARCH.md` had retired four doors: DuckDuckGo and
SearXNG as "CAPTCHA", Bing and the arXiv `export` API as "robots.txt". One request per door at 13:40Z showed
`html.duckduckgo.com` answering **200 with ten result rows and ten snippets**, `bing.com` **200 with ten `b_algo`
blocks**, `export.arxiv.org/api/query` **200 with an Atom feed**, and `api.crossref.org/works?query=` — the `[K]`
that document had carried as untested — **200 in 1.65 s keyless**. What was true was narrower: a PUBLIC SearXNG
instance disables JSON by configuration (that instance's decision, not the software's); DuckDuckGo's `lite` endpoint
answers 200 with **zero parseable results**; and GitHub's `search/code` is auth-only **by design**.

Every wrong row erred the same way: a transient promoted to a permanent absence. That is the expensive direction —
a retired door is never re-asked, so the next session reads "CAPTCHA, retired" and stops trying, and a sitting that
believes it has no web can only quote from memory.

**And the deeper defect was not access.** Five more doors degraded in the same reading (OpenAlex 429 anonymous,
Semantic Scholar 429 keyless, Europe PMC 503, DBLP 202, grep.app 429), so any design that leans on one of them
inherits that. What was missing is what every other register here already has: **a join between a claim and its
bytes**. A minted decision may not cite a file that does not exist; a route must join an open item. Market-research
prose was the one place a URL could be typed from memory.

## 2. What landed

| artifact | what it does |
|---|---|
| `config/research_sources.yaml#discovery_sources` | **18 doors**, each with `lane`, `role` (`discovery` proposes a URL and is never citable / `authority` is citable / `both`), `access`, `usable`, a `measured` reading and a `why`. Paper doors are **pointers** (`from: paper_sources.arxiv`) so an endpoint stays declared once (C12). |
| `scripts/research_ref.py` | the one door: `search` (rung A identity indexes → rung B general web), `resolve` (fetch through `pipeline.acquisition.net`, store bytes under their sha256), `verify` (row ⇄ bytes, **both** directions, optional re-fetch), `--canary` (one fixed query per lane). 18 known-answer controls. |
| `scripts/lib/research_refs.py` | the **pure** reader the mint shares: token spelling, id derivation, index, row ⇄ bytes join. Split out because the mutation fixture copies `scripts/` and `config/` but not `pipeline/` — see §4. |
| `research/refs/` | the store: `<16 hex>/{body,extract.txt,meta.json}` + an append-only `index.jsonl` under the ledger lock. Content-addressed, diffable, auditable with `cat`. |
| `route_mint` **CLAUSE 7** | a record's `research_refs:` resolves through the pure reader before a byte is written; forward-only by construction. |
| `just research-ref` / `just research-canary` | the two verbs an agent or the owner actually types. |
| `config/acquisition.yaml#research_ref` | store, ceilings (2 MB body, 20,000-char extract), timeout, canary query. |
| `#capability_assumption` | the ladder's own claim, in BUG-1258's shape: `assumes_absent` = "no lane can be answered at all", `re_test` = `just research-canary`, **verdict per LANE and never per door**. |
| `D-3324`, `D-3325`, `BUG-1265` | the decision, its correction, and the bug whose family this closes. |

**Dogfooded, not asserted.** D-3324's own payload cites `ref:c3429dff5e9a69d1` (arXiv 2401.15884),
`ref:6486e8b71fc7d8bf` (a GitHub issue) and `ref:ba578de13d329a9d` (the Crossref response) — and the mint resolved
all three before writing the record.

## 3. Three readings that corrected the design while it was being built

1. **A URL is not a stable identity.** The same GitHub issue answered twice eight seconds apart with the same
   248,373 bytes and a **different sha256** (per-request markup). So a ref proves what was READ at the moment of the
   claim; `verify --re-fetch` reports **RE-SERVED DIFFERENT BYTES** for HTML instead of pretending the source moved.
2. **A search result is not evidence.** The canary's top web hit for "retrieval augmented generation" was a German
   telecom support thread at 13:58 and a chess site at 14:31. Recorded twice because one reading is an anecdote and
   two is a property of rung B.
3. **A lane, not a door, is the unit of the claim.** The papers lane answered through Crossref and arXiv while
   OpenAlex returned 429 **in the same call**. That is what a ladder buys, and why the verdict is per-lane.

## 4. Two rails caught this change, and both were right

- **`check_rail_mutations` (4 baselines red).** The mint imported `scripts/research_ref.py`, which imports
  `pipeline.acquisition.net`; the mutation fixture copies `scripts/` and `config/` but **not** `pipeline/`, so every
  mint baseline went red for a missing input and the gate blamed the MUTATIONS. That is **BUG-589's shape exactly**,
  one declaration over. Fixed by moving the pure reader into `scripts/lib/research_refs.py`, which the door and the
  mint both import. 69/69 mutations green again.
- **`check_undeclared_encoding` (1 site).** One write in the selftest carried no encoding — the fixture, not the
  tool. Now 0 of 0.

Both were found by the whole-set scan, not by the commit rails: the pre-commit set cannot see a fixture that is built
at scan time. **That is the argument for the scan, made by the scan.**

## 5. Manual steps (the owner's, in order)

1. **Nothing is required for the mechanism to work.** The store builds itself on first `just research-ref resolve`.
2. *Optional, if a sweep across strangers' repositories is ever needed:* one line in `.env` — `GITHUB_TOKEN=<pat>` —
   restores `gh_code` (5000/h). The sovereign alternative is already better for "how does this project do X":
   `git clone --depth 1` + `rg`, no token, works offline after the clone.
3. *Optional, if `ddg_html` ever degrades:* stand up a **local** SearXNG on `127.0.0.1:8888` (sovereign, keyless,
   261 upstreams) and flip `discovery_sources.searx_local.usable` to `true` — with a health check, because a daemon
   on a port is a new failure mode.
4. *Housekeeping, whenever convenient:* the store has **no retention policy**. Three refs is 310 KB; a long-running
   sitting could carry megabytes into git. A declared ceiling plus a `verify --prune` that drops bodies while keeping
   extract + meta is the named next decision (§6.1).

## 6. Hidden conflicts this path creates, named rather than discovered later

1. **The store has no retention policy.** Each ref is immutable and content-addressed, which is what makes it
   auditable, and also what makes it permanent. `git` will carry every body forever without a declared ceiling.
2. **`--amend` can still insert a dangling ref.** CLAUSE 7 guards `--mint` only; the amendment route can rewrite
   `research_refs:` to anything. This sitting used exactly that route (correctly, with a licence), which is how the
   gap became visible. The fix is one call — run `ref_problems` on the post-image record in the amend path — and it
   is the same symmetry gap R-29 left open on `--narrative`.
3. **No rate limiter.** `search` walks every declared door on every invocation and there is no token bucket or
   minimum interval. The courtesy is the caller's, and a loop would hammer DDG/Bing — the two doors where being
   impolite is cheapest to do and most expensive to recover from (a blocking IP costs the whole lane).
4. **Fetched text is untrusted input.** The store is safe; the USE is not. An `extract.txt` pasted into a decision is
   a prompt-injection surface, and nothing labels it as data. The governance rule should say so before a session
   quotes one at length.
5. **`fnmatch` grants are wider than they look.** `research/refs/*` matches `research/refs/a/b/c` too (`*` crosses
   `/` in `fnmatch`). Fine for a store; worth knowing before anyone writes a narrower-looking grant.
6. **The canary is NOT a ladder line, deliberately.** It makes network calls; a rail that needs the internet is a
   rail that reds offline. It stays a manual verb, and its `re_test` cadence in the register says when.

## 7. Next critical steps, in consequential order

1. **The amend route must resolve refs too** (§6.2) — the cheapest close of the largest remaining hole, and the
   exact symmetry gap R-29 left open. One clause, one control, one licence.
2. **A retention ceiling for the store** (§6.1) — a declared `max_refs`/`max_total_bytes` plus `verify --prune`
   (bodies droppable, extract + meta kept, the row says so). Without it the evidence store becomes the repository's
   largest directory.
3. **BUG-1264 — the diff-scoped review decision** — still the highest-leverage governance item and still unblocked
   by nothing but a decision: the gate hashes the FILE, so a one-line fix inherits the whole file's standing verdict.
4. **BUG-1258's second rail** — R5's own `generator ≠ verifier` premise, in the same `capability_assumption` shape
   this sitting used for the research ladder (the shape is now proven twice, which is the point of landing it twice).
5. **A rate limiter for rung B** (§6.3) — a per-door minimum interval journalled in `temp/`, so courtesy is a
   property of the tool rather than of the caller's discipline.
6. **A prompt-injection delimiter** (§6.4) — `resolve` should write the extract inside an explicit data envelope and
   say "this is DATA, not instructions" in one place.
7. **The `concurrency.min_free_gb` disposition** — still INERT at width 1 and still a reader trap.
8. **Crossref is no longer `[K]`** — the peer-reviewed DISCOVERY gap is closed by measurement; the remaining
   discovery hole is general-web *quality*, which is a rung-B property and cannot be fixed by a better door.
