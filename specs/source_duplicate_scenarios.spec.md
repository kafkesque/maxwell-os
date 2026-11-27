# source_duplicate_scenarios.spec.md — DRAFT design spec (R5: model-drafted, runner unbuilt)

**Status:** DRAFT — this is a SPEC PLAN (the "create spec plan" deliverable), NOT yet paired with a
`tests/test_source_duplicate_scenarios_spec.py` contract. Per `specs/README.md` rule 1, the contract is
minted in the SAME change that wires the first detector. Until then this file is a DESIGN, not a rail.

**Authority:** owner ask Q3-Q4 (2026-11-27). Grounded in: `config/ingest_identity_gate.yaml` (D-2997),
`config/dedup_identity.yaml` (D-2950/D-3118), `config/corroboration_collapse.yaml` (BUG-780/D-2996),
`config/source_quality_census.yaml` (T-383/T-397), `config/supersede_merge.yaml` (T-392),
`pipeline/book_metadata.py::compute_source_id` (D-2176/D-2308).

---

## 1. THE PROBLEM (the four scenarios, verified)

A duplicate source lands in the inbox after its better/canonical copy was already sorted and moved.
The four ways that landing can go, and what exists today (read from files, not memory):

| # | scenario | today's behaviour (verified) | the gap |
|---|---|---|---|
| (a) | bad quality, REFUSED at S0 | `verify_artifact` shape gate refuses (size>8MB / data:image); never chunked | **no refusal ledger keyed by source digest** — the refusal is not recorded as "this digest was tried and rejected", so the next identical download is refused AGAIN from scratch |
| (b) | converted but STILL bad | passes `verify_artifact` (shape only), gets chunked, held at **S4** (`stage4_merge.py` → `source_quality.partition`) | **census is wired at S4, not S1** — corrupt .md reaches chunk/embed/cluster/extract before the $0 classifier holds it |
| (c) | good quality, downloaded AGAIN | ingest door defers (identity match, `absent_from_metadata_cache` → `defer_new`) | **door defers, never deletes** — no "good copy already exists → delete the inbox duplicate" branch; the duplicate sits in inbox indefinitely |
| (d) | other: format / edition / noise-suffix / no-author | identity key = `SHA-256(normalize_author\|normalize_title)`; **empty-author notes fail the key** | **no quality comparator** — when two copies of one work exist, nothing prefers the better one; the better copy can be the one that loses |

**The single design goal that spans all four:** *the better version converts; the bad version never
reaches chunking; a good existing conversion makes the inbox duplicate deletable.*

---

## 2. SPEC A — IDENTITY-LEVEL DEDUP (pre-S0 door)

**Where it lives (already):** `config/ingest_identity_gate.yaml` — `door.action: defer_new`,
`points: [pre_s0, pre_s1_5]`, `identity.candidate_lookup: [exact_name, exact_path]`,
`record_lookup: [exact_name, exact_path, canonical_name]`.

**Key (already declared):** `compute_source_id = SHA-256(normalize_author | normalize_title)`
(`pipeline/book_metadata.py`, D-2176/D-2308). Editions collapse BY DESIGN (D-2308: `normalize_title`
strips subtitles).

### INV-A1 — same author|title in any format/edition is ONE identity
A `.epub`, `.pdf` and `.md` of the same author|title resolve to the same `source_id` and are one work,
never three. *Failure prevented:* re-converting a work the door already ingested (the pre-S0 duplicate
act `defer_new` exists to stop).

### INV-A2 — empty-author notes must not silently become "new work"
A file whose `author|title` is empty (notes, clippings, unlabelled) must fall back to a **byte digest**
key (`sha256(bytes)`), never to an empty identity string. *Failure prevented:* the D-2957 class — absent
is not zero; an empty key would make every no-author file look identical to every other.

### INV-A3 — the door may DEFER and RECORD, and may DELETE only on a declared branch
`defer_new` (skip in place, receipt) stays the default. NEW branch, `delete_inbox_duplicate`, is admitted
ONLY when BOTH hold: (i) a canonical copy already exists in the library (resolved by `record_lookup`), AND
(ii) the inbox file's digest equals the canonical copy's digest OR the canonical copy is strictly
higher-quality (see SPEC C). *Failure prevented:* deleting a genuinely-new work because its title
collided with an existing one (the BUG-799/BUG-848 class).

### INV-A4 — refusal ledger keyed by digest (fixes scenario (a))
A new register `governance/evidence/source_refusal_ledger.jsonl` records, per refused attempt:
`{source_sha256, source_name, refused_by, reason, at}`. On the next identical download, the door reads
the ledger and short-circuits: "this digest was already refused for `reason`" — no second conversion
attempt, no second 60-hour spend. *Failure prevented:* paying the conversion cost twice for the same
known-bad bytes.

---

## 3. SPEC B — TEXT-LEVEL DEDUP (post-S0 collapse / merge)

**Where it lives (already):** `config/corroboration_collapse.yaml` (BUG-780: 530/1,393 corroborated rows
are ONE text under TWO names, 369 served) and `config/supersede_merge.yaml` (T-392: token-containment
0.50 adopted; **SimHash REJECTED** — hamming 41 on the pair it must catch, 29 on the pair it must ignore).
Also `config/dedup_identity.yaml` (D-2950: grouping key `(normalize_name(name), source_id)`,
`merge_jaccard_min: 0.5`, `merge_seq_min: 0.55`; D-3118 `concept_key`).

### INV-B1 — one text under two names collapses to one FB
`limb_voice` (lexical, `collapse_at_or_above: 0.80`) can CERTIFY a collapse and can NEVER certify
independence (lower bound only). A collapse is recorded as `link_duplicate`, never a delete (R-D410).
*Failure prevented:* two FBs served as independent corroboration when they are one text (BUG-780).

### INV-B2 — re-extraction supersedes, never forks
`supersede_merge` (T-392, landed 2026-11-19) marks the superseded row and merges by token-containment
0.50; `never_at_commit: true` (D-2933 rule V — a commit may never rewrite an existing row's body).
*Failure prevented:* the BUG-195 (INSERT OR REPLACE clobbers) and BUG-700 (fork leaves the corrupt row)
classes.

### INV-B3 — the better copy wins (the gap, see SPEC C) — the one missing text-level predicate.

---

## 4. SPEC C — THE IDENTIFIED GAP: "prefer higher-quality copy" comparator

**The gap (verified):** no consumer reads `source_quality_census.yaml#severity_rank`
(`CLEAN:0 < CLEAN_MINOR:1 < DIRTY:2 < DIRTY_LOSSY:3 < SCRAMBLED:4 < STUB:5`). The door defers, the
collapse merges, but NOTHING compares two copies of one identity and prefers the better one. The
deterministic seed already exists; it is read by zero comparators.

### INV-C1 — a deterministic comparator, no model
`copy_quality_rank(digest) -> severity_rank` is computed by `scripts/source_quality_census.py`
(model-free, 8.5s/1,531 books, BUG-1181-safe). The comparator only compares ranks; it never invents one.
*Failure prevented:* the BUG-1465 self-consistent-blindness class — a model judging copy quality would
be shown the same scrambled text and agree it is fine.

### INV-C2 — "prefer higher-quality" is a DECLARED ORDER, never a tie
When two copies share one identity, the higher `severity_rank` wins. On a tie, `prefer_existing` (the
copy already in the library wins; the inbox duplicate is `delete_inbox_duplicate`). The tie-break is
declared, never a silent default. *Failure prevented:* a nondeterministic flip where two equal copies
leave the better one behind.

### INV-C3 — the comparator fires BEFORE conversion and BEFORE chunking
The rank of a *source file* (which exists before S0) decides which copy converts. A lower-rank copy is
deferred/held at `[pre_s0]`; it never converts, never chunks. This is the same wiring `T-390` asks for
at S5/S6, moved upstream to the only point that prevents the 60-hour waste. *Failure prevented:* the
Q2 strategic defect — the classifier is $0 and reads pre-S0 files, but is wired at S4.

---

## 5. LOG-ALL-SCENARIOS + MTR (owner ask: "log all scenarios", "so they can to mtr")

**One ledger, append-only, three sheets** (never three ledgers — a count has ONE home, D-2692):

1. `source_refusal_ledger.jsonl` — scenario (a): digest, name, `refused_by` (shape/probe/census), reason, at.
2. `source_duplicate_ledger.jsonl` — scenario (c)/(d): inbox path, canonical path, `source_id`, both
   digests, both `severity_rank`, disposition (`defer_new` | `delete_inbox_duplicate`), at.
3. `governance/duplicate_adjudication.json` — ALREADY EXISTS (D-2738, 59 pairs PENDING). This spec does
   NOT mint a new adjudication home; it reuses this one for the owner-ruled cases.

**MTR = measure → track → report.** The rail (`scripts/check_source_duplicate_scenarios.py`, unbuilt)
prints, per run: refused-digests, duplicate-deletions, held-before-chunk, and the ONE number that gates
the whole feature — **chunk-avoided count** (conversions that never happened because SPEC C held the bad
copy at `[pre_s0]`). A comparator that holds nothing is a comparator doing nothing; the count proves the
wiring, exactly as T-390's gate demands a control rather than an inspection.

---

## 6. FALSIFIABLE GATE (the definition of "done", stated before code)

> `python3 scripts/check_source_duplicate_scenarios.py` — take one inbox duplicate of an already-sorted
> source and prove, for each scenario: (a) a refused bad download is re-refused from the ledger without a
> second conversion; (b) a converted-but-bad download is held at `[pre_s0]`/`[pre_s1_5]` and never
> chunked; (c) a re-download of a good copy resolves to the canonical copy and the inbox duplicate is
> deleted on the declared branch; (d) two copies of one identity are compared by `severity_rank` and the
> higher rank converts. The pass condition is NOT fewer conversions — it is that a BAD copy cannot reach
> chunking by ANY route, and a GOOD existing copy makes the duplicate deletable without touching the
> canonical bytes.
