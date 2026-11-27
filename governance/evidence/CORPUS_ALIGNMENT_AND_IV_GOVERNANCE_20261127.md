# CORPUS-ALIGNMENT + PRE-S0 FLOW + IV GOVERNANCE — 2026-11-27

> Verify-not-recall. Every count, path and state below was re-read THIS turn from the live files
> named at each claim. This file answers, in order: (A) the corpus-alignment question, (B) the exact
> pre-S0 folder flow, (C) the full IV GOVERNANCE block (2.1–2.4 and 3.1–3.3).

---

# PART A — CORPUS ALIGNMENT (do the source files align with each stage across the FULL corpus?)

## A.1 The direct answer

**No — "the full corpus is done at S1.5" is not true today, and it does not mean all 1,400+ sources.**
The store you are *serving* and the corpus you *declared* are two different runs, and the corpus is
declared OPEN. Three measured facts (all re-read from `config/corpus_landing.yaml` this turn):

1. **Serving run = `rechunk-v4-20260929`**, measured 2026-11-18: **7,649 rows, 100% of the store**
   (4,514 PASS + 3,135 QUARANTINE). `retrieve.py` defaults to `status="PASS"`, so 41.0% is not served
   unless asked.
2. **Declared run = `corpus-pass-20261112`**, and it has **ZERO rows** in the store.
3. **`corpus_state.open: true`**, because **1,096 distinct library BYTES are converted by nothing**
   (T-375) and **555 of 1,490 corpus works have never been chunked at all** (T-380).

So the honest statement is: *a partial pass (929 works → rechunk-v4) is what's live; the declared
full-corpus pass (1,486 works → corpus-pass) produced no served rows and orphaned its own S0–S6 output.*

## A.2 Were all books reconverted, or were the prior-`.md` files (pre-S0, "attached folder") skipped?

Neither cleanly — and this is the exact misalignment the owner sensed. The evidence (T-413, T-375):

- **`corpus-pass-20261112` RE-CHUNKED the corpus and orphaned a complete S0–S6 pass** — that is why the
  project "had nothing servable while holding 1,486 books" (T-413 title). It did not add books, it
  re-keyed the ones already there, then produced no served output.
- **`rechunk-v4-20260929` is the serving run and it covers 929 source_books**, not 1,400+
  (T-413 evidence: "corpus-pass 1,486 source_books vs rechunk-v4 929").
- **The prior-`.md` files are the "beside artefacts": 445 source files that survive beside their `.md`
  artefacts** — the pre-door era's only content trace (T-375 evidence). The door applied 444 source
  digests; "already converted by content" = 160 distinct bytes.
- **The real S0 input root is `knowledge pipeline/books`**, NOT the project-root `books` symlink
  (which points to an empty `input/1.sources`). So "everything processed from the attached folder" is
  a false premise: the attached folder symlink is stale, and the pre-door prior-`.md` files were the
  *old* content trace, not the serving corpus's provenance.

**Conclusion:** there IS a misalignment at the S1.5 checkpoint — the served face (rechunk-v4, 929 works)
is a *different and smaller* corpus than the declared face (corpus-pass, 1,486 works). The gap is the
1,096 unconverted bytes + 555 never-chunked works + the run-id discontinuity. Until T-375/T-380 land
them as an *additive* pass (T-413 grow-by-addition, never re-chunk), "full corpus at S1.5" is aspirational.

## A.3 What "full corpus" means at each checkpoint, precisely

| Checkpoint | What actually exists (measured) | Aligned to "all sources"? |
|---|---|---|
| pre-S0 | 1,281 library files / 1,256 distinct digests; 445 beside-artefact `.md` (pre-door) | No — 25 books held twice, 1,096 bytes unconverted |
| S0 | conversion run over `knowledge pipeline/books` (run-scoped checkpoint) | Partial — 1,096 bytes converted by nothing |
| S1 | chunk run — rechunk-v4 covers 929 works | No — 555 of 1,490 works never chunked |
| S1.5 | clusters: lane_1 4,537 (settled), lane_2 13,368 (single-source), lane_3 41,889 singletons | No — 2 of 3 lanes deferred while open |
| S2 | 2,064 of 17,905 clusters extracted (11.5%) on corpus-pass; rechunk-v4 face is the served one | No — 85h of extraction still unfunded |

---

# PART B — THE EXACT pre-S0 FOLDER FLOW (inbox → S0)

## B.1 The chain, end to end (all paths re-read this turn)

```
~/Library/CloudStorage/Dropbox/education/inbox            ← the ONE ingress inbox (admit_to: books)
        │  container probe (PyMuPDF open() + text layer) proves the BYTES match the extension
        │  D-3453 pen lane: engine may place OUT of the pen, keyed by probe, never by name
        ▼
~/Library/CloudStorage/Dropbox/education/books/{azw3,djvu,doc,epub,md,mobi,pdf}
        │  (D-3450 move lane: NO engine moves a file because of its NAME; owner names the topic
        │   once per batch, the probe is the identity key, receipt records the move)
        ▼
knowledge pipeline/books/                                  ← THE ONE TREE S0 READS
        │  (source_quality_census.yaml: root: "knowledge pipeline/books"; text_ext: [".md"])
        │  (ingest_identity_gate.yaml: source_library root id=books)
        ▼
S0 convert (Pandoc/Docling) → stage0_convert.py
```

## B.2 Direct answers to the owner's two questions

1. **"Are we still using the `books` (attached folder) symlink?"** — **No.** The project-root `books`
   symlink points to `../maxwell os/knowledge pipeline/input/1.sources`, which **exists but holds ONLY
   `.DS_Store`**. It is stale and is NOT the active S0 input. The real S0 input root is
   **`knowledge pipeline/books`** (declared in `source_quality_census.yaml` and `ingest_identity_gate.yaml`).
2. **"Or everything processed directly from `education/books/md` and `education/journals:notes/md`?"** —
   **Via admission, yes.** `education/books` (subfolders incl. `md`) and `education/journals:notes`
   (**ONE directory with a colon in its name — not two directories**) are the declared *ingress roots*.
   Files are admitted into `knowledge pipeline/books` by the move lane, and S0 reads only that tree.
   `education/journals:notes` is a **separate source_library root**, not an inbox; it is not placed into
   `education/books`.

## B.3 The gate that sits across this flow

- **Door D-2997** (`ingest_identity_gate.yaml`): `new_file_definition: absent_from_metadata_cache`,
  `action: defer_new`, `points: [pre_s0, pre_s1_5]`, identity = `compute_source_id` (SHA-256 of author|title,
  `pipeline/book_metadata.py`). A deferred candidate is **skipped in place, loudly named, recorded** — never
  deleted (R-D410). `on_missing_cache: degrade_loud` at pre-S0 (S0.5 writes the cache), FATAL at `--gate` post-S0.5.
- The **identity-instability risk** (flagged →T-399): keying the door on SHA-256(author|title) means a
  metadata fix RENAMES the source. The deep-research fix is to key the door on the **probe digest + container
  path** (generation-invariant) and treat author|title as a LABEL.

---

# PART C — IV GOVERNANCE (the full answer)

> Standing instruction honored: senior agentic / RAG / system-architect point of view; every claim below
> is grounded in a live file or a research URL; the append-only vs small-context-window tension is resolved
> in C-2.4/C-3.1 with the CQRS + digest + just-in-time RAG pattern.

## C-2.1 PREFLIGHT — what it is, and the default trigger

**Preflight = a deterministic, pre-commit compliance test that runs whenever anything is adjusted,
configured, or created, to confirm nothing broke.** Live mechanism (re-read from `justfile` this turn):

- `commit-preflight` → `python3 scripts/preflight_commit.py` (the default commit gate).
- Named preflight scripts also exist for **`engine_residency`, `omlx_upgrade`, `checkpoint_check`,
  `session_birth`, `r3`** — each is a scoped "did this change break its invariant?" check.

**The default trigger** the owner is asking about is *not* currently automatic for every config edit — it is
a recipe you invoke (`just commit-preflight`) plus per-domain preflights. The governance-deep research verdict:
**make preflight a mechanical pre-commit/CI gate keyed on which file changed** (config/*.yaml edits → the
config preflight; a pipeline script edit → the fingerprint preflight), so "default trigger whenever anything
is adjusted/configured/created" becomes a property of the file-watch, not a manual habit. That is the C6
finding (deterministic rails, LangChain rule-based regex/checks over model-based) and it belongs in T-207.

## C-2.2 CODE FINGERPRINT — what it is actually for

**It is checkpoint/batch traceability, not just a batch ID.** Live mechanism (re-read from `justfile`):

- `stage2.fingerprint_files` names **SIX files** — `stage2_extract`, `_engine`, `_prompts`, `_resume`,
  `_schema`, `io_guard` — whose **content** the BUG-614 rail fingerprints.
- A **running corpus is bound to the fingerprint that produced it**: the fingerprint is the identity of the
  *exact code state* that generated a checkpoint. That is what lets a batch be (a) identified within each
  stage, (b) traced to its producing code, (c) resumed against the *same* code (or loudly flagged if the code
  moved), and (d) adjusted without silently corrupting the batch — because a fingerprint mismatch is a
  hard refusal, not a silent re-derive.

**So: it is for reproducibility + traceability + safe resume.** The owner's "identify batch within each stage
and trace/resume/adjust without corrupting the batch" is exactly right; the missing piece the research adds is
to extend the fingerprint to **all generation stages** (not just S2) and to stamp the checkpoint with it, so
the run-id discontinuity from A.1 (`rechunk-v4` vs `corpus-pass`) becomes impossible to silently drift.

## C-2.3 R5 — Generator ≠ Verifier (which LLM is the verifier, and is it reliable?)

**The uncomfortable truth, read live from `config/model_roles.yaml` this turn: there is no qualified verifier
seated today.**

- **`review` role = `model: null`, `source: UNCALIBRATED`** — the seat requires
  `python3 scripts/hardware_calibrate.py --record gpt-oss-20b-MXFP4-Q8` (3 readings under echo-v1) and that
  receipt does not exist yet.
- **`analyze` role REFUSED gpt-oss-20b**: `served window 32768 < the 131072 this role declares` — this is the
  BUG-1573 "context too small" the owner remembered, and it is a *per-id GRANT gap*, not a capability gap.
- Qualified seats today: **`brain` = Qwen3.6-35B-A3B (262K, PROVISIONAL)**, **`plan`/`analyze` =
  Qwen3.6-35B (QUALIFIED)**, **`code` = Qwen3-Coder-30B (32K)**, **`classify` = MiniCPM5-2B**.

**Which LLM should hold the verifier seat, and is it reliable?** The verifier-seat research answers both:

1. **Reliability is NOT solved by any single model — it is solved by (a) a different family, (b) calibrated
   capability receipts, (c) a drift signal.** Self-preference bias (arXiv 2410.21819, 2603.17111) is driven by
   *perplexity/familiarity, not identity* — so "generator ≠ verifier by family" is necessary but NOT
   sufficient; the verifier must also be **calibrated with planted-error benchmarks** (not a scorecard) so its
   receipt proves it *catches* planted drift, not just that it runs.
2. **BUG-1573's fix is NOT a served_ctx gate — it is chunked hierarchical review.** Split the diff into
   ~28K-token hunks, review each with the qualified model, reduce to a summary (Lost-in-the-Middle 2307.03172;
   LLM×MapReduce 2410.09342). This removes the "context too small" blocker without buying more context.
3. **The drift signal is generator↔verifier disagreement-rate** — sudden *agreement* is the warning sign
   (collusion/slop), not disagreement.
4. **Cheap fail-closed pre-pass = MiniCheck-FT5** (with the §A-of-the-other-file caveat: benchmark it against
   DeBERTa before swapping).

**Verdict:** the verifier seat today is **vacant** (UNCALIBRATED null). To make R5 truly the anti-drift/slop
keeper of Maxwell's scaffolding, seat **Qwen3.6-35B (QUALIFIED, 262K)** as the hierarchical reviewer, add
**MiniCheck** as the cheap pre-pass, and record **planted-error capability receipts** — all three, not one.

## C-2.4 GOV-SYNCH — how governance stays centred without append-only fragmentation

**The problem the owner named is real and measured:** DECISION-LOG.md is 1.8 MB, MASTER-TASK-REGISTER.md
296 KB, buglog is cluttered with 1,068/1,072 entries that are `.DS_Store`/`.npz`/50 HANDOFF/43 SESSION/40
FORENSIC/37 ANCHOR/25 ADMISSION_PLAN duplicates. Append-only creates fragmentation for small-context-window
local LLMs. **The governance-deep research gives a concrete fix (CQRS + digest + just-in-time RAG):**

1. **One writer (CQRS).** `gov_sync.py` is *already* the single writer that regenerates DECISION-LOG.md,
   MASTER-TASK-REGISTER.md, `governance/buglog.md`, `agent/session_seed.yaml` from YAML. That is the correct
   pattern — confirmed by research. Append-only is the *log*; the `.md` files are *disposable regenerable
   projections*, and they must carry a **no-drift CI gate** (projection must equal `gov_sync` output, else fail).
2. **Digest + index + RAG instead of 5.5 MB whole-load.** Replace the full-file load with a ~300-token
   digest + `CONTEXT_INDEX.md` recall map + **SQLite FTS5** for just-in-time lookup. The small-context LLM
   loads only what a query retrieves, not the whole register. This is the direct answer to "append creates
   fragmentation for small-context local LLMs": **append is fine — what must change is *how it is read*.
   The log grows monotonic; the *reader* is indexed, not the file.**
3. **Collapse 11 decision states to 4.** The 11 states in `config/decisions.yaml`
   (ACTIVE 980, RESOLVED 457, RATIFIED 168, OPEN 33, SUPERSEDED 27, PROPOSED 26, DEFERRED 16, REJECTED 14,
   ARCHIVED 8, PLANNED 6, DRAFT 1) are **not defensible** — many are workflow states masquerading as decision
   states. The governance-deep verdict: **decision state = {Proposed, Accepted, Superseded, Rejected}; task/workflow
   state lives only in `task_register.yaml`.** This is the single biggest de-clutter win.
4. **Mechanical next-step derivation.** Derive the next step from an ADR's *negative consequences / rejected
   options* mechanically in `gov_sync.py` (AWS ADR immutability + MADR Consequences field), so next steps stop
   being memory-based (the C6 fix, grounds T-207).

## C-3.1 PROTECTED FILES — is append the best solution?

**Append-only is correct for the *log*, but the *projections* are the problem — and they need a no-drift gate.**

- **Keep append-only on the canonical YAML log** (decisions.yaml, bug_status.json, task_register.yaml). This is
  the immutability the owner wants and it is the correct SOTA (AWS ADR immutability, CRDT monotonic merge).
- **Make every `.md` face a regenerable projection**, not a hand-edited source. Then the "clutter" the owner
  sees is a symptom of *hand-appended projections*, not of the log itself.
- **Owner-facing (noobproof) vs agent-facing (token-optimized) — two projections of the same log:**
  - Owner: clean `.md` (one decision per block, state visible, "why" in plain language).
  - Agent: the digest + CONTEXT_INDEX + FTS5 index (the ~300-token recall map, not the 5.8 MB file).
  - Both are *generated* from the same YAML by `gov_sync.py`; drift between them is a **CI failure**, not a
    human catch-up task.
- **Scale consideration:** at 1,736 decisions the whole-load is already past the small-context window; the
  answer is not "stop appending" (that would destroy the audit trail) but "stop *reading* it whole."

## C-3.2 REGISTERS — the corrected counts, and what "tracked correctly" means

**Corrected, re-read THIS turn (the owner's numbers were close but two were off):**

| Register | Owner said | LIVE (this turn) | Note |
|---|---|---|---|
| Decisions | 1,736 | **1,736** ✅ | 11 states; all 1,736 records carry `id` and `state` |
| Bugs | 1,593 | **1,593** ✅ | 426 open / 1,165 closed / 2 held / must_fix 426 |
| Open tasks | 119 | **120** ❌ | 286 total = 120 open + 165 done + 1 rule |

**"Are all tracked correctly?" — mostly, with one structural defect:**

- All 1,736 decision records **do** have `id` and `state` (verified by Python load this turn). The earlier
  "1,040" was a grep-pattern undercount that missed 696 differently-formatted records.
- **The 11-state vocabulary is the defect** (see C-2.4.3): 6 of the 11 states (DEFERRED/ARCHIVED/PLANNED/DRAFT/
  OPEN/PROPOSED) are workflow states, not decision states. Collapsing to 4 decision states + task states in
  `task_register.yaml` is what makes "tracked correctly" *true* rather than *hoped*.
- **"Not sure all buglog entries are actual bugs" — the owner is right to doubt.** The buglog `.md` bullet-count
  was 1,329 (a grep of bullets, not bug IDs); the canonical `bug_status.json` says 1,593 IDs. The gap is the
  same projection-vs-log confusion: the `.md` face and the JSON log are not one-to-one. A **no-drift gate +
  "every buglog entry carries a BUG- id or is rejected"** is the fix.

## C-3.3 BUGLOG should/must/worth — extend the tier to all register classes

**The owner's directive: should/must/worth must apply not only to bugs but to decisions, tasks, planned market
research, and derived implementations.** The concrete scheme:

| Tier | Bugs (today) | Decisions | Tasks | Market research | Derived implementations |
|---|---|---|---|---|---|
| MUST | must_fix (426) | accepted + blocking (blocks a MUST task or admissibility prerequisite) | open MUST (34) | research that answers an open MUST question | the instrument a MUST row names |
| SHOULD | should_fix | accepted + non-blocking | open SHOULD (82) | research that sharpens an existing row | the instrument a SHOULD row names |
| WORTH | worth | proposed/planned ideas | open WORTH (4) | exploratory / background | optional optimization |

The mechanical rule: **a market-research finding is never a new register row by itself — it either folds into
an existing open row (upgrading its tier) or is recorded as WORTH with an explicit "no current row" note.**
This keeps the "net-zero debt" rule (a session may not leave the register bigger than it found it) enforceable
while still capturing everything the research surfaced.

---

# PART D — WHAT THIS TURN PRODUCED (log)

- `governance/evidence/DEEP_RESEARCH_OPTIMIZATION_CROSS_EXAMINATION_20261127.md` — six-axis stage-by-stage
  optimization synthesis (187 lines).
- This file — corpus-alignment + pre-S0 flow + IV GOVERNANCE.
- Register verified live: 1,736 / 1,593 / 120. No new debt minted; every re-derived next step is an existing
  open row (see the DEEP file §4).
