# HANDOFF — 2026-11-07 12:15 (session `20261107_1`, HEAD `7d804bba`)
## Session: THE RULER WAS MEASURING ITSELF — the leg that substituted FTS, and the anchors that could not have been missed

---

## 1. THE ONE THING THE NEXT SESSION MUST NOT RE-DERIVE: WHICH INTERPRETER ANSWERS A RETRIEVAL QUERY

**There are TWO interpreters on this machine and they answer the same query DIFFERENTLY. Neither is "the" one.**

| interpreter | has `sqlite_vec` | has `mcp` + `datasketch` | the vector leg |
|---|---|---|---|
| `/Users/barn/miniforge3/bin/python3` (3.13.12) — **the DECLARED `run.python_bin`** | **NO** | yes | **DEGRADES TO FTS** |
| `/opt/homebrew/bin/python3.14` (3.14.6) — the declared `config/curation_withdrawal.yaml#vec_loader.interpreter` | yes | **NO** | LIVE |

**The pipeline's stage chain needs the first; the retrieval measurement needs the second.** Do not "fix" this by
repointing `run.python_bin` — it was created for the stage chain (BUG-607/BUG-1000) and homebrew 3.14 has neither
`mcp` nor `datasketch`. The minimal coherent act is one module into the pin: **manual task A** below.

**As of this handoff the ruler REFUSES instead of lying** (BUG-1332/D-3371):
- `python3 pipeline/retrieval_benchmark.py` under the declared pin → **rc 2 CANNOT MEASURE**, naming
  `production, vector, hybrid`, with the remedy printed.
- `--methods fts` → **rc 0**, a real lexical measurement (asked for, never fallen into).
- under `/opt/homebrew/bin/python3.14` → **rc 0**, `vector leg: LIVE`.
- **every** run prints `vector leg: LIVE|DEGRADED — <why> [interpreter <path>]`, and `--emit` records
  `vector_leg=…; interpreter=…` in the T-127 note. Two receipts can no longer be compared across two interpreters
  without the difference being visible inside the row.

---

## 2. WHAT THIS SESSION DID (all committed in `7d804bba`, or recorded)

### 2.1 Boot: the birth gate was in CANNOT DECIDE, and the remedy was the sitting's own first act
`just health-boot` printed `CANNOT DECIDE` at 12:46 because `agent/session_seed.yaml#sitting.declared_at` read
`2026-11-05T12:07:35Z` — a declaration that **predates its own subject**. Re-declared as `orchestration` with a
fresh stamp **in one act** (D-3317) → `ACKNOWLEDGE / OK rc 0`. Committed separately as `9f25a39c` so the act is
separable. Verified before writing that `gov_sync` owns only `session.pipeline_commit` + `session.status` in that
file, so the block is not silently overwritten.

**Birth readings:** probe `rc=0`, every model `ok` (the 262,144 declarations are live at birth — handoff
20261107A §5 item 1 is therefore **satisfied**; the local compaction trigger is now `min(0.8 × 262144, 225000) =
209,715` against the old `41,942`). `cloud_balance --check`: **1.5 h** stale, VERIFIED — **manual task B was NOT
due** (it is the 12 h gate; see §6B for the trigger).

### 2.2 BUG-1332 / D-3371 — four legs ran the lexical path while printing a vector label
MEASURED two-sided on ONE query and ONE store (§1's table). `search_vector` catches its own failure and **returns
`search_fts(...)`**; `run.python_required_modules` names the modules the **rails** need and never the one the
**served path** needs; the fact was already declared (`curation_withdrawal.yaml#vec_loader`, 2026-10-23) and the
benchmark's own Usage line already named the right interpreter; and the ruler had **no selftest and no ladder
line**. Fix: `vec_leg_state` / `degraded_legs` (fail-closed whitelist: `fts` is the only proven-lexical leg) /
`--methods` / `--selftest` 5/5 / receipt names its instrument / ladder line at `justfile:191`. **R5 gate: APPROVE**
by gpt-oss-20b-MXFP4-Q8 (`draws=1, abstentions=0`). `ruff`: the same 3 pre-existing findings as HEAD, **0 new**.

### 2.3 BUG-1333 — the golden set was anchored from the list it is scored against
The sharpest reading of the session, and it is **arithmetic, not opinion**:
- `rank` values in `governance/golden_reanchor_candidates_20261011.reviewed.csv`: **[1,2,3,4,5]**
- 120 rows marked `anchor`; **max anchor rank = 5**; harness `k` = **10**
- ⇒ `anchor ⊆ production_top5 ⊆ production_top10` ⇒ **`recall@10 = 1.000` by set inclusion**
- `leg` column: **150 of 150 rows = `vector+rerank`**; **0 of 30** queries had a pool mixing two legs.

So the headline number is an **identity**. BUG-717 fixed *which leg* the pool came from; this is underneath it —
**the expected set is drawn from the ranked list it is scored against**, so changing the leg only moved the
tautology onto a better leg. The 8 `abstract`-labelled queries did not help: a type label is not a difficulty
measurement. **No committed number is wrong; the number is unfalsifiable**, which is worse because it cannot be
corrected, only inherited (D-3273).

### 2.4 Governance state: verified, not tidied
- `T-325` — all **three declared limbs are landed and railed** (R1 typing with `pinned_prose_supersedes: []`;
  `does_not_supersede:` R7 checked; the graph rail green at 1467 records / 25 edges / 30 declared non-edges). The
  row stays **OPEN on a much smaller scope**: **2** records pinned as shrink-only debt because their bodies are
  byte-identical, so neither can be given a distinguishing span to name its successor. **The register REFUSED to
  let me restate its gate** — "an amendment of a clean cell is a rewrite, not a repair" — and the refusal is
  correct. Closure is the pin reaching zero, never a recollection.
- `T-148` — its premise is now **half-obsolete and the refusal proves it**: `temp/mut_recompute.py --mint --apply`
  refused its own emitter ("the written bytes are NOT the file's own canonical rendering") and directed me to
  `scripts/recompute_decision_summary.py --mint --narrative` — which is the **declared writer**. The mint side has
  therefore already moved into `scripts/`; what remains of T-148 is the **census** writer, not the mint.
- `check_commit_frontier` re-verified GREEN with `governance/MUTATION_JOURNAL.jsonl` dirty (a read like
  `bug_status.py` appends there). **Checked, not assumed** — it is not a false red, because the frontier reads its
  own declared `critical_files` and the journal is not among them.

### 2.5 Market pass (D-3274/D-3161), bounded, on the class "a ruler that saturates"
Class named: *an evaluation set that saturates because its items — and its expected answers — come from the same
distribution the system was built on; the fix is **failure-driven difficulty mining** over a **pooled** candidate
list, not more items of the same kind.*

| precedent | date | classification | why |
|---|---|---|---|
| **BRIGHT** — reasoning-intensive retrieval benchmark | 2024-07-16 | **ADAPT** | its thesis is this bug: information-seeking queries are "usually sufficient" for keyword/semantic retrieval, so those benchmarks saturate. Adopt the *query type* axis (bridge / inference-requiring), not the corpus. |
| **Cluster-Aware Hard-Negative Mining** for scientific source retrieval | 2026-05-22 | **ADOPT (the principle)** | hard negatives are *semantically related* distractors. This tree already has the clusters (S1.5) — the pool should carry same-cluster distractors so a query is hard for the right reason. |
| **BRIGHT+ / MARCUS** | 2025-06-08 | **REFERENCE** | corpus structural cleanliness is a precondition of benchmark validity — this pipeline's stage1 dedup + cluster partition already satisfies it. |
| **Adaptive Retrieval for Reasoning-Intensive Retrieval** ("bridge documents") | 2026-01-08 | **REFERENCE** | a bridge doc contributes to reasoning without being the answer — a caution for how `expected` sets are drawn, not a change to make now. |
| **REPAIR** (long-tail confusion, fact-verified refinement) | 2026-09-16 | **REFERENCE** | closest to stage5's NLI verify; no adoption while D2298 stands. |
| **adopting BRIGHT's corpus as our ruler** | — | **REJECT (D-3038)** | a foreign corpus measures a foreign distribution; our anchors must resolve in `canonical_run` (BUG-710). |

---

## 3. STATE AT HANDOFF

| Item | Value |
|---|---|
| **HEAD** | `7d804bba` (+ `9f25a39c` the boot act) |
| **Decisions** | **1467** (D-3371 minted this session, stamp `9e237aca523879d0`) |
| **Bugs** | **1176** — 304 open / 870 closed / 2 held, **DIVERGENT 0** |
| **Tasks** | 175 rows — 99 done, 75 open, 1 rule row |
| **Faces** | `gov_sync --apply` → 4/4 equal their re-derivation; re-check green |
| **R5** | APPROVE on `pipeline/retrieval_benchmark.py`, 1 deep-tier file, draws=1 |
| **Cloud balance** | **6.78 USD** as of 2026-11-07T10:15Z; staleness ~2 h (ceiling 12 h) |
| **Full ladder** | **GREEN** — `just health-full` on a STABLE post-commit tree: **1702 ok / 0 faults**, 224 declaring lines, fingerprint `64ab2a1c86f06d9d` at head `ad2bf8ab`. It had **1** fault before this session's last act: `check_rail_families.py` refused the ladder line that `7d804bba` added, because a rail with no FAMILY has no owner (class (i), one level up). Fixed by joining F7 — the family whose stated invariant is *"the ruler is not leaked, stale or silently re-anchored"* — now 139 subjects / 13 families / 139 members. **The rail caught my own change; that is the rail working, and it is the second time this session a rail refused me and was right.** |

---

## 4. OPEN, IN CONSEQUENTIAL ORDER (highest leverage first)

1. **T-116 limb (2) — POOLED GROWTH, and it is now the substantive half, not the mechanical one.** A declared
   generator that emits a **MERGED draft** (the 29 live queries carried forward verbatim) + a **MERGED review
   sheet** (the existing 150 signed rows byte-preserved, so the human fills ONLY the new rows) whose candidate pool
   is **pooled across `production`/`fts`/`vector`/`hybrid`** and whose new queries are kept **only if the served leg
   MISSES** its own source concept (difficulty MEASURED, never assumed — BUG-1333). Must refuse when
   `vec_leg_state` is not LIVE (D-3371). Ends in **manual task C**.
2. **T-325's last 2 pins** — small, bounded, and it is the only thing between the graph and TOTALITY.
3. **BUG-1332 manual task A** — 10 seconds, and it is what lets the rails run under the declared pin (§6A).
4. **T-116 limb (1)/(3)** after the generator: the applier is already the only writer; nothing new to build.
5. **Ladder debt still owed (none fatal):** `yaml-guard: 793 scanned | owed 4`; `store-columns: debt 7 of ceiling
   7` (at the ceiling — the next store column change is BLOCKED); `owner-marks`; `harness-contract`; the
   **CODE-CENSUS-MOVED** rows (re-record with `--record` when the move is intended).
6. **T-143 is the reason this session did NOT fan out.** The engine pool is a mutex: "any job that loads a fourth
   model changes the latency of every other job". A parallel delegate fan-out today is bounded by what is already
   resident — the user's standing instruction to parallelise collides with this open MUST, and the collision is
   real, not theoretical. Do not fan out before reading residency.

---

## 5. HIDDEN CONFLICTS AND FUTURE TAX FOUND THIS SESSION (the class, not the instance)

1. **One config key, two objects.** `run.python_bin` (a *stage-chain* pin) and
   `curation_withdrawal.yaml#vec_loader.interpreter` (a *vector-capability* interpreter) are both "the python" and
   both correct. Any future reader that assumes one of them is "the" interpreter will re-create BUG-1332 the moment
   it publishes a leg-labelled number. **Guard in place**: refuse, don't warn.
2. **`run.python_required_modules` proves the RAILS, not the SERVED PATH.** Generalising it would be a new key and
   a new reader for every served capability — deliberately NOT built (C27). The guard is placed where a number is
   PUBLISHED, which is the only point a wrong leg becomes a claim.
3. **A declared fact with no reader reads as a capability.** Three instances this session: the vec loader (fixed),
   the benchmark's Usage line naming the right interpreter (fixed, by the guard), and T-325's gate text still
   describing limbs that are already railed (cannot be corrected — the register refuses to rewrite a clean cell;
   the honest route is closure, and it is not yet earned).
4. **A clean cell cannot be restated.** This is a *deliberate* property of `task_register.py --amend` and it has a
   cost: a task whose scope shrinks looks unchanged until it closes. Record it in the closure receipt, not in the
   gate.
5. **`recall@k` over an expected SET is only as honest as the pool it was drawn from.** Any future re-anchoring
   that reads its candidates from one leg re-creates BUG-1333 *and* passes every existing rail, because all of them
   read the ruler's *contents*, never its *provenance*.

---

## 6. MANUAL TASKS (owner-lane; each ends in a VERIFICATION, never in an exit code — BUG-1227)

### A. Give the declared interpreter the ONE module it lacks (~10 s, reversible)

```bash
cd "/Users/barn/Library/CloudStorage/Dropbox/claude projects/maxwell os 2.0"

# 1. the act (version is the one already pinned in requirements.lock:215)
/Users/barn/miniforge3/bin/python3 -m pip install "sqlite-vec==0.1.9"

# 2. THE VERIFICATION IS A COMPARISON, NOT AN EXIT CODE. This prints the top-5 for a known query;
#    `identical=True` is the ONLY success word.
/Users/barn/miniforge3/bin/python3 -c "
import sys; sys.path.insert(0, '.')
from pipeline.retrieve import get_conn, search
want = ['Institutional Response to Crisis','Resilience in Adversity','Mentorship Through Adversity',
        'Institutional Vision As Survival Mechanism','Global Pandemic Response Framework']
got = [r['name'] for r in search(get_conn(), 'how do organizations recover from a major crisis', limit=5)]
print('LIVE   :', got); print('VECTOR :', want); print('identical =', got == want)
"
```

**Expected:** `identical = True` (and no `⚠️ vec_fbs unavailable` line).
**If it differs:** `identical = False` means the module did not land in THIS interpreter — run
`/Users/barn/miniforge3/bin/python3 -m pip show sqlite-vec`; if that is empty, the pip call targeted a different
Python (`-m pip` on the full path is what makes it bind). **Do not** install it into `/opt/homebrew` instead and
call it done: that interpreter lacks `mcp` + `datasketch`, so it cannot run the stage chain.
**Why it matters:** until this lands, `just health-full` cannot measure a retrieval leg under the declared pin, and
every such line will (correctly) refuse rather than report a lexical number under a vector label.
**Reversible:** `/Users/barn/miniforge3/bin/python3 -m pip uninstall sqlite-vec`.

### B. Whenever the session idles > 12 h (NOT due now: 2 h of 12 h used)

```bash
cd "/Users/barn/Library/CloudStorage/Dropbox/claude projects/maxwell os 2.0"
python3 scripts/cloud_balance.py --record
python3 scripts/cloud_balance.py --check      # expect: staleness < 12 h, VERIFIED
```

*Why:* the only gate that goes UNVERIFIED while every other instrument reads green (BUG-1208). `--record` is the
only remedy; never lower the ceiling.

### C. When T-116's merged sheet exists (after step 1 in §4) — the owner signs ONLY the new rows

The generator will print the sheet path and the exact count of NEW rows. Fill `decision` (`anchor` |
`rewrite-query` | `retire-query` | `ambiguous`) and `owner_signature` **only on those rows**; the 150 existing
signed rows are carried forward untouched and must not be re-marked. Then:

```bash
cd "/Users/barn/Library/CloudStorage/Dropbox/claude projects/maxwell os 2.0"
python3 scripts/reanchor_retrieval_goldens.py --check     # expect rc 0 and the new query count
python3 scripts/reanchor_retrieval_goldens.py --apply     # the ONLY writer; C13 backup taken
/opt/homebrew/bin/python3 pipeline/retrieval_benchmark.py # the FIRST number that can move
```

**Never** sign an anchor a model proposed without reading the NAME: D-2898/D-2939 — the query may be proposed, the
label is yours.

---

## 7. ROLLBACK (everything this session touched, reversible from its own block)

```bash
# the leg guard + D-3371 + BUG-1332/1333 + the ladder line, one commit
git revert 7d804bba
# the boot act only (the sitting re-declaration), separate by design
git revert 9f25a39c
# if the guard is ever judged too strict, the file alone
git checkout 7d804bba^ -- pipeline/retrieval_benchmark.py
# the ladder line alone
git checkout 7d804bba^ -- justfile
```

---

## 8. READ THESE FIRST WHEN RESUMING

| file | why |
|---|---|
| `pipeline/retrieval_benchmark.py` | `vec_leg_state` / `degraded_legs` / `_leg_refusal` / `_selftest` — the guard, and the reading every retrieval number now carries |
| `config/decisions_policy.yaml#graph` | the supersession pins: `pinned_prose_supersedes: []` (class closed) and 2 shrink-only ids (T-325's whole remainder) |
| `config/pipeline_config.yaml#retrieval_benchmark.reanchor` | `anchor_mode: set`, the reviewed sheet + draft the generator must MERGE into |
| `config/curation_withdrawal.yaml#vec_loader` | the declared vector-capable interpreter (the ONE home of that fact) |
| `governance/buglog.md` (BUG-1332, BUG-1333) | the two measurements, in full, with their arithmetic |
| `config/decisions.yaml` (D-3371) | the ruling, its four clauses, and the one thing it explicitly does not decide |
