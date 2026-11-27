# journals_notes_admission.spec.md — DRAFT design spec (R5: model-drafted, runner unbuilt)

**Status:** DRAFT — a SPEC PLAN, NOT yet paired with a `tests/test_journals_notes_admission_spec.py`
contract. Per `specs/README.md` rule 1, the contract is minted in the SAME change that wires the
first detector. Until then this file is a DESIGN, not a rail.

**Authority:** owner ask "does education/journals:notes … are those source files left out of the
current corpus and not wired into S0 convert?" (2026-11-27). Answered in
`governance/evidence/NOOBPROOF_ANSWERS_20261127.md` §2 and
`governance/evidence/CORPUS_ALIGNMENT_AND_IV_GOVERNANCE_20261127.md`.

**Grounded in:** `config/ingest_identity_gate.yaml` (source_library roots; journals_notes kinds
`[pdf, docx, md, txt]`, `not_a_work_kinds [md]`, admission actor `owner`), `config/pipeline_config.yaml`
(`books_dir: knowledge pipeline/books`; source dirs point only to `education/books/epub` and
`education/books/pdf`), `pipeline/pipeline_paths.py` (`BOOKS_DIR` is the only S0 input),
`scripts/plan_admission.py` (84 KB), `scripts/census_source_names.py --brief`.

---

## 1. THE PROBLEM (verified)

`education/journals:notes` (a single directory with a colon in its name) is **NOT in the pre-S0/S0
flow**. S0 convert reads only `knowledge pipeline/books` (`pipeline/pipeline_paths.py`:
`BOOKS_DIR = PROJECT_ROOT / _CFG['books_dir']`), and the configured source dirs point only to
`education/books/epub` and `education/books/pdf` — NOT to journals:notes.

The declared source_library admits journals:notes with kinds `[pdf, docx, md, txt]` to `corpus_home`,
BUT `not_a_work_kinds [md]` excludes the owner's reading notes (the `.md` files), and the admission
actor is **owner / manual** — no engine admits a file because of its name (D-3450).

Measured (live `census_source_names.py --brief`): journals:notes holds **718 files** (247 pdf +
99 docx + 4 md). So **~346 pdf/docx are declared works but are NOT auto-wired into S0 convert** — they
are left out of the current corpus today.

## 2. THE DECISION

The ~346 pdf/docx journal works are **declared works** and belong in the corpus, but their admission is
**manual (owner lane)** and must be enumerated by `scripts/plan_admission.py --plan`, then folded into
T-375 (the corpus pass, sized in bytes) BEFORE any "corpus closed" declaration.

The `.md` files are **owner reading notes**, correctly excluded by `not_a_work_kinds [md]`, and stay out.

## 3. INVARIANTS (falsifiable)

### INV-J1 — `.md` notes are EXCLUDED, not silently admitted
A journals:notes `.md` file is never admitted as a work (it is an owner note). *Failure prevented:*
owner notes polluting the corpus as if they were sources.

### INV-J2 — pdf/docx works are declared-works but MANUAL admission
A journals:notes `.pdf`/`.docx` is a declared work but is admitted ONLY via the owner-lane
(`plan_admission.py --plan` → explicit accept), never auto-moved by name. *Failure prevented:* an
engine moving a file because of its NAME (D-3450 move-lane violation).

### INV-J3 — the enumeration is a READING, then a plan, then a run
`plan_admission.py --plan` must first print the unadmitted pdf/docx set (read-only), and only after
owner confirmation is the set folded into T-375's digest worklist. *Failure prevented:* admitting
1,524 out-of-declaration files (the education_unsorted census showed 1,731 files → 206 placeable,
1,524 outside declaration) by mistake.

### INV-J4 — no "corpus closed" claim until journals:notes is accounted for
The corpus may not be declared full/aligned while journals:notes pdf/docx works remain unadmitted and
unconverted. *Failure prevented:* the silent exclusion of the journal-article half the owner cares
about (flagged in `RESEARCH_DECISIONS_20261127.md` §6.4).

## 4. ACCEPTANCE GATE (draft)

`python3 scripts/plan_admission.py --plan` prints a non-empty, digest-keyed worklist for
journals:notes pdf/docx, and the resulting set is merged into the T-375 worklist with the door's own
shape (source, source_sha256, md_target) — never a name scan.

**MTR reference:** backs the pre-corpus-close gate named in
`governance/evidence/RESEARCH_DECISIONS_20261127.md` §6.4 and §7 step 5 (fold into T-375 before
closing the corpus).
