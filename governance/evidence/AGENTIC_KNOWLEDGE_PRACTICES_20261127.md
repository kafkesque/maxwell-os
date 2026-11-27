# AGENTIC KNOWLEDGE PRACTICES — 2026-11-27 (EXTEND the existing CQRS, never rebuild)

> Owner ask: best practices for logs / historical evidence / benchmarks / evaluation / archive /
> recursive learning, in an agentic-friendly (low-clutter, fast-recall) way. Verified ground truth:
> the CQRS machinery ALREADY exists — `governance/MUTATION_JOURNAL.jsonl` (append-only receipts) +
> `scripts/gov_sync.py` (registers → derived faces, currently IN SYNC: 1736/1593/120). So every
> recommendation EXTENDS this, it does not rebuild it.

## 1. Logs — append-only, receipt-carried, one writer
- **Already have:** `MUTATION_JOURNAL.jsonl` records every governed write (pre/post sha16, writer, stamp).
- **Do:** every new writer routes through `scripts/lib/write_guard.py`; never append to a governed file
  by hand. The journal IS the log; do not create a parallel one.
- **Add:** a `just` recipe that tails the journal filtered by `writer`/`path` (fast recall of "who changed X").

## 2. Historical evidence — immutable, supersede-by-edge
- **Already have:** registers are append-only (D824); decisions carry `id`+`state`; `supersedes:` links.
- **Do:** a correction is a NEW record that supersedes the old (never edit-in-place). The `governance/evidence/`
  folder is the home for dated receipts/packets (e.g. `BUG1476_PROVENANCE_STAMP_20261115.md`).
- **Add:** a `superseded_by` pointer on register rows so "what replaced this" is one hop, not a grep.

## 3. Benchmarks — planted-error receipts + drift signal + versioned checkpoints
- **Already have:** `config/eval_integrity.yaml` (floors + provenance tiers); `specs/` pairs surface↔contract.
- **Do:** the R5 verifier seat is gated on **planted-error capability receipts** (a deliberately-planted
  false fact must be caught at a measured rate), NOT a scorecard. The **generator↔verifier disagreement-rate**
  is the live drift signal. Version every checkpoint (`<run_id>.run_fingerprint.json`).
- **Add:** a benchmark ledger (`governance/evidence/benchmarks/`) with one row per measured run (model, date,
  floor, pass/fail) so scores are historical, not scrollback.

## 4. Evaluation — deterministic detectors FIRST, advisory LLM second
- **Already have:** `specs/README.md` rule 4: code decides what code can decide; the LLM is advisory.
- **Do:** every invariant is a falsifiable line with a named remedy (never a bare assert). The pytest runner
  is the grader; a model may only DRAFT a spec.

## 5. Archive — cold storage, compaction, snapshot discipline
- **Do:** stale faces → `archive/` (never delete; R-D410 safe-delete only). The 1,069 flat `governance/`
  entries collapse via a **consolidation pass**: N HANDOFF/SESSION/FORENSIC/ANCHOR notes → one root-cause note.
- **Add:** a `just consolidate` step (not an always-on agent) that snapshots + compacts, gated on no-drift.

## 6. Recursive learning — the recall map is the memory
- **Already have:** `governance/CONTEXT_INDEX.md` (208 KB recall map — exists, unenforced).
- **Do:** three-tier memory (MemGPT/Letta): **core** (<10 KB: AGENT_RULES + seed + recall pointers) /
  **recall** (query `index.db`) / **archival** (journal + archive/). Read core → query index → cold archive.
- **Add:** `index.db` = SQLite **FTS5** (keyword) + **sqlite-vec** (semantic over titles+status only, never raw bodies).

## What to SKIP (over-engineering at 1.7k decisions / 1.6k bugs)
Full ontology/KG (Neo4j/RDF — revisit past ~50k records), full CQRS+event-store+sagas, full Zettelkasten
link-web, embedding the 5.9 MB log.

## Operative rule (one line)
**write → `journal/`; read → query `index.db` or `projections/`; stale → `archive/`; never edit a projection in place.**
