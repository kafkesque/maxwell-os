# governance_restructure.spec.md — DRAFT design spec (R5: model-drafted, runner unbuilt)

**Status:** DRAFT — a SPEC PLAN, NOT yet paired with a `tests/test_governance_restructure_spec.py`
contract. Per `specs/README.md` rule 1, the contract is minted in the SAME change that wires the
first detector. Until then this file is a DESIGN, not a rail.

**Authority:** owner ask IV-GOVERNANCE 2.4 GOV-SYNCH, 3.1 PROTECTED FILES, 3.2 REGISTERS, 3.3 BUGLOG
(2026-11-27) + subagent 20261127_16 governance anti-fragmentation. Consolidated in
`governance/evidence/RESEARCH_DECISIONS_20261127.md` §3.

**Grounded in:** live scan of `governance/` (1,069 flat entries), `governance/buglog.md` (5.9 MB),
`DECISION-LOG.md` (1.8 MB), `MASTER-TASK-REGISTER.md` (296 KB), `governance/CONTEXT_INDEX.md`
(208 KB — exists, unenforced), `config/decisions.yaml` (1,736 records), `config/bug_status.json`
(1,593 total / 426 open), `config/task_register.yaml` (286 total / 120 open), `scripts/gov_sync.py`
(97.5 KB single-writer).

---

## 1. THE PROBLEM (verified)

The register files are treated as **sources of truth and edited in place**, so every append grows them
forever, and every artifact lands in one flat folder. Measured noise: 102 HANDOFF / 46 SESSION /
46 FORENSIC / 60 ANCHOR / 20 ADMISSION_PLAN, plus 8 `.numbers`, `.DS_Store`, a `.npz`, `*.bak_*`.

Consequence: every turn re-derives state by re-reading 5.9 MB + 1.8 MB + 1,069 entries instead of
reading one clean register. This is a **tax on every turn** and is specifically hostile to
small-context-window local LLMs.

## 2. THE DECISION — event-sourcing-lite (CQRS-lite), no Kafka needed

Append-only files + SQLite is sufficient at this scale (~1.7k decisions, ~1.6k bugs).

1. **Journal** (append-only, immutable, MADR format) — one record per decision/bug/task; a change is a
   NEW record that `supersedes:` the old (AWS ADR rule). The journal is the **write** face.
2. **Projections** (regenerable) — DECISION-LOG.md / buglog.md / MASTER-TASK-REGISTER.md /
   CONTEXT_INDEX.md become *generated outputs* of the Journal. Safe to delete/truncate/rebuild.
   The projection is the **read** face.
3. **`index.db`** — SQLite **FTS5** (keyword recall) + **sqlite-vec** (semantic recall over
   titles+status only, never raw bodies).
4. **Three-tier memory** (MemGPT/Letta): **core** (<10 KB: AGENT_RULES + seed + recall-map pointers) /
   **recall** (index.db query results) / **archival** (journal + archive/).
5. **Consolidation passes** (a `just` step, not an always-on agent): distills converged facts upward,
   N bugs → one root-cause note; snapshot + compaction.

**Operative rule:** write → `journal/`; read → query `index.db` or read `projections/`; stale →
`archive/`; **never edit a projection in place.**

## 3. INVARIANTS (falsifiable)

### INV-G1 — a projection is REGENERABLE, never hand-edited
Every projection (.md face) is produced from the Journal by `scripts/gov_sync.py`. A hand-edit to a
projection is refused (or overwritten) because the projection is a function of the Journal, not a
source. *Failure prevented:* the "edited in place forever" growth loop that caused the bloat.

### INV-G2 — the Journal is append-only and immutable
A Journal record, once written, is never edited. A correction is a NEW record that `supersedes:` the
old by id. *Failure prevented:* silent in-place history rewriting (the append-only D824 policy).

### INV-G3 — ONE writer owns the migration
The CQRS move goes behind the existing `scripts/gov_sync.py` single-writer, gated on no-drift
(build projection, diff against frozen archive, fail on drift). *Failure prevented:* the migration
orphaning the live register mid-flight.

### INV-G4 — decision-state collapse (11→4) is MECHANICAL, not hand-edited
Collapsing the 11 decision states to 4 {Proposed, Accepted, Superseded, Rejected} over 1,736 records
must be a re-derivation in `gov_sync.py` with a no-drift gate, not a hand-edit. *Failure prevented:*
introducing its own inconsistency while cleaning up.

### INV-G5 — the index is a VIEW, not a new source of truth
`index.db` is rebuilt from the Journal; a query result that disagrees with the Journal means the index
is stale and must be rebuilt, never trusted. *Failure prevented:* a second, drifting register.

### INV-G6 — core memory stays bounded
The core tier must stay <10 KB regardless of corpus growth (pointer-based, not content-based).
*Failure prevented:* the recall-map itself bloating into the next 5.9 MB file.

## 4. SKIP (over-engineering at this scale)

Full ontology/KG (Neo4j/RDF — revisit past ~50k records), full CQRS + event-store + sagas, full
Zettelkasten link-web, embedding the 5.9 MB log.

## 5. MIGRATION ORDER (write-heavy — do not orphan the live register)

1. Freeze current .md faces as `archive/` (read-only snapshot).
2. Build the Journal from `config/decisions.yaml` / `config/bug_status.json` /
   `config/task_register.yaml` (already canonical — not from the .md).
3. Regenerate projections from the Journal via `gov_sync.py`, gated on no-drift.
4. Build `index.db` (FTS5 + sqlite-vec).
5. Land consolidation pass to collapse noise (HANDOFF/SESSION/FORENSIC/ANCHOR → one note each).

**MTR reference:** this spec is referenced by name from
`governance/evidence/RESEARCH_DECISIONS_20261127.md` §3 (step 9 of the consequential order).
