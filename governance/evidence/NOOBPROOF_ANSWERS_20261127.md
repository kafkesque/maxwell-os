# NOOBPROOF ANSWERS — 2026-11-27 (corpus alignment, journals:notes, code fingerprint)

> Plain-language answers, every number re-read from live files THIS turn:
> `config/task_register.yaml`, `config/corpus_landing.yaml`, `config/ingest_identity_gate.yaml`,
> `config/pipeline_config.yaml`, `pipeline/stamp.py`, `scripts/census_source_names.py --brief`.

---

## 1. Corpus alignment — do we redownload 445 sources? NO.

### The one-sentence answer
**You do NOT redownload 445 sources.** The 445 are source files that *already* have a `.md` next to
them (they were converted in the "before-the-door" era). What is actually missing is **1,096 source
files that were never converted at all** — those need *conversion* (S0), not re-downloading. Only
**5 books** need a real re-*download* (their source is simply gone).

### The numbers, decoded (from T-375's own measurement)
| Number | What it means in plain English |
|---|---|
| 1,281 library files | total source files (epub/pdf/mobi/…) the owner has |
| 1,256 distinct digests | of those, 25 books are saved TWICE under two names (so 1,281 files = 1,256 unique books) |
| **445 beside-artefacts** | source files that already sit NEXT to a converted `.md` — they are *already converted*, no action |
| 444 on the ingest door | source digests the identity door has already seen |
| 160 "already converted by content" | the subset of the 445 whose `.md` is a *real* conversion of that source (the rest may be stubs/dupes) |
| **1,096 worklist** | distinct library bytes converted by NOTHING — **this is the actual to-do list** |

### What alignment actually requires (the checklist, in order)
1. **Convert the 1,096** (T-375) — run S0 over the worklist, sized by *content digest* so a book saved
   twice is converted once (D-3407: bytes beat the name).
2. **Chunk the 555 never-chunked works** (T-380) — S1 over what admission already deposited.
3. **Do it as an ADDITIVE pass** (T-413) — a *separate* run id, merged at S6 behind the dedup gate.
   NEVER re-chunk the whole corpus (that is exactly what `corpus-pass-20261112` did, and it orphaned a
   whole S0–S6 pass and left nothing servable).
4. **Then close `corpus_state.open`** and extract lane_2/lane_3 (currently deferred because the corpus
   is open).

### The "misalignment" in one picture
```
what you SERVE  = rechunk-v4-20260929  → 7,649 rows (929 works)   ← what's live
what you DECLARE = corpus-pass-20261112 → 0 rows (1,486 works)    ← never landed
what's MISSING  = 1,096 unconverted + 555 never-chunked           ← the gap
```
So "full corpus at S1.5" is NOT all 1,400+ sources today — it is a 929-work serving face, and the
rest is the open worklist. **Consistent = one additive pass that lands the 1,096 + 555, then all
stages (S0→S1→S1.5→S2) cover the same full source set.**

---

## 2. `education/journals:notes` — is it wired into S0? Partly declared, NOT auto-wired.

### The direct answer
`education/journals:notes` **is declared as a source root that admits into the corpus**, but it is
**not automatically wired into S0 convert** — and its `.md` files are *deliberately excluded*. This is
a real gap, and the owner's suspicion is correct.

### The facts (re-read this turn)
- `journals_notes` root = `~/Library/CloudStorage/Dropbox/education/journals:notes`, kinds `[pdf, docx, md, txt]`,
  `admits_to: corpus_home` (= `knowledge pipeline/books`).
- **BUT `not_a_work_kinds: [md]`** — a `.md` inside the notes home is the owner's *reading note*, never a
  work: "not admitted, not converted, never offered for admission." Only `pdf`/`docx`/`txt` are works.
- **S0 convert reads ONLY `knowledge pipeline/books`** (`books_dir = knowledge pipeline/books`,
  config line 257). It does **not** read `education/journals:notes` directly.
- The S0 source dirs point only at the books home: `source_epub_dir = …/education/books/epub`,
  `source_pdf_dir = …/education/books/pdf` — **`education/journals:notes` is NOT in S0's source dirs.**
- **Admission is owner-lane (manual).** `flow.transitions.admission.actor: owner`, "NO engine admits a file
  because of its name." So journals:notes files enter S0 **only after the owner manually admits them** via
  `plan_admission.py`.
- Measured library: **718 files under journals:notes (247 pdf + 99 docx + 4 md)** — 346 of those are
  potential *works* (pdf/docx) that are sitting in the library but only enter the corpus on manual admission.

### The precise verdict
| journals:notes kind | Status |
|---|---|
| `.md` (4 files) | **Excluded by design** — reading notes, never converted |
| `.pdf` / `.docx` (346 files) | **Declared works, but NOT auto-wired** — need manual owner admission into `knowledge pipeline/books` |
| `.txt` | declared kind, admission manual |

**Recommendation (a real finding, not yet a register row):** the journals:notes work-population (346 pdf/docx)
is the single largest *declared-but-possibly-left-out* source set. Before closing the corpus, run
`scripts/plan_admission.py --plan` to enumerate exactly which of those 346 are unadmitted, and fold the
result into the T-375 worklist so "full corpus" genuinely means books **and** journal articles.

---

## 3. CODE FINGERPRINT (BUG-614) — what it does, in plain English

### The one-sentence answer
Every pipeline stage, when it saves its output, also saves a **fingerprint (hash) of the exact code that
made it**. When you later *resume* that batch, the stage checks "is the code about to run the **same** code
that made this checkpoint?" — and if not, it **refuses** to continue, so you can never silently mix two
different code versions into one batch.

### What it is actually for (your 2.2 question, answered directly)
> "is it checkpoint/batch related so we can identify batch within each stage, everything traced and
> resumed/adjusted without breaking/corrupting the batch?"

**Yes — exactly that.** It does three things:
1. **Identify which code produced which batch** — every checkpoint carries a `.code_fingerprint` sidecar.
2. **Trace/resume safely** — `check_stage_code_fingerprint()` refuses to resume a checkpoint whose
   producing code differs from the code about to run.
3. **Adjust without corrupting** — if you change the code, the next run *loudly refuses* to continue the old
   batch instead of silently producing mixed results.

### The mechanism (re-read this turn — note: it is NOT just "six files")
- **Config-owned file lists.** Each stage declares `{stage}.fingerprint_files` in `config/pipeline_config.yaml`
  (C12 — never hardcoded). For `.py` files the hash is of the **AST with docstrings/encoding dropped**
  (whitespace-insensitive, semantic).
- **It covers EVERY stage, not just S2.** Verified live:
  - `stage0` → stage0_convert.py + io_guard.py
  - `stage0_5` → stage0_5_extract_metadata.py + io_guard.py
  - `stage1` → stage1_chunk.py + text_cleaner.py + io_guard.py + passage_gate.py
  - `stage1_3`, `stage1_5`, `stage2` (6 files: extract/engine/prompts/resume/schema/io_guard), `stage2_relabel`,
    `stage2_singletons`, `stage4`, `stage5`, `stage6` → each has its own list.
- **Two sidecars, two jobs** (from `pipeline/stamp.py`):
  - `<ckpt>.code_fingerprint` → *which code* wrote it (resume gate).
  - `<ckpt>.input_fingerprint.json` → *which input face* it read (S4→S5→S6 lineage join + `verify_declared_inputs`).
- **There was a bug here (fixed):** the S2 code-fingerprint rail used to be gated behind
  `if checkpoint.exists() and os.path.exists(segids_file)` — so losing the `.segids` sidecar **silently disabled
  the fingerprint protection**. `stage2_resume.py` documents the fix (the rail is now keyed on the checkpoint's
  existence, never a sidecar's).

### The one gap this still has
The fingerprint is **per-stage**, but there is no *corpus-wide* "one fingerprint for the whole S0–S6 run"
tying all stages together. That is precisely the hole that let `rechunk-v4` (serving) and `corpus-pass`
(declared) diverge without a loud refusal. The research recommendation is to add a **run-level fingerprint**
(a single id binding all six stages of one pass) so the run-id discontinuity from Part 1 becomes impossible
to silently produce.
