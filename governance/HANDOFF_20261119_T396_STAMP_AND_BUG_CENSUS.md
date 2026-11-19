# HANDOFF — 2026-11-19 · T-396 completed to the point its own gate allows, and the bug census verified twice

> Pick-up doc. Read with `governance/CONTEXT_INDEX.md` and `governance/SEQUENCE_STATUS_20260917.md`.
> HEAD at handoff: **9b32d57a**, worktree clean.

## 1. What this session landed (5 commits)

| commit | what | state |
|---|---|---|
| `ebdb1c3b` | `scripts/check_call_deadline.py` + `config/call_deadline.yaml` (falsifier for the BUG-1469 four-part remedy) + justfile + rail_registry dormant + decidability **65→64 / 18→17** | T-394 instrument, RED by design (wedge not run) |
| `d0f97b89` | `pipeline/source_provenance.py` (writer) + `stage0_convert.py` hunk + `pymupdf` in C11 `KNOWN_PACKAGES` + `integrity_check.py` docstring 18→21 | **T-396 writer half** |
| `eb4fdf7d` | journal append | — |
| `d77b77e0` | this handoff's first version | — |
| `143618f4` | **T-396 READER half**: `resolve_container` + `load_stamp_index`; `sibling_resolution` on the census; `source_container_sha256`; `load_census_text_layer`; `check_s0_provenance_stamp.py` + `config/s0_provenance.yaml`; census re-recorded; decidability **64→63 / 17→16**; BUG-1607 logged | T-396 advanced, still OPEN (its gate is RED) |

## 2. Verified current state (measured today, twice)

- **Bug census:** `1449` total · `1076` closed · `371` open · `2` held · `0` divergent.
  - `python3 scripts/check_bug_status.py` → *"register equals its re-derivation"* (freshness rail green).
  - 65 known-answer controls fire; within-log divergence probe = 0.
- **The BUG-677 trust question, answered with two independent probes** (both re-run this session, not quoted):
  - Of the 352 bug ids named in the last 400 commits, **106 are still OPEN** — and every one spot-checked is an
    honest PARTIAL (e.g. BUG-1599's commit fixes only the SILENT half and says so; BUG-1602's amendment 2 says
    "limb 4 and the call site remain open"). 67 of the 371 open rows carry >1 event (recorded partial work);
    303 are single-event (never touched).
  - Of 207 un-negated close-claim sentences, 29 name an id that is still open — and **all 29 are conditional or
    refer to a different subject** ("Closes BUG-1476/1477 only when the readers consume it", "BUG-1181 while the
    lane runs"). **No case was found where a commit asserts a bug is fixed and the register says open.**
  - CONCLUSION: the derivation is trustworthy, and 371 is a **fail-safe UPPER bound** ("no closure claim ⇒ open").
- **CRITICAL open (14 by title):** the 5 that are load-bearing today are BUG-1469 (→ T-394 wedge), BUG-677
  (ANCHOR-2 two truths), BUG-642 (alias_map migration), BUG-638 (METRICS truncation, cause unconfirmed),
  BUG-1607 (NEW today, artifact vanished after publish).
- **Decidability:** `63` owed (16 MUST) / `0` undecidable; ceilings shrunk to **63 / 16** in the same act.

## 3. T-396 — what is now true, and the one thing that is not

**TRUE:** the stamp is written AND read. `resolve_container` is the single door; the source-quality census labels
every row `STAMPED / STEM_GUESS / NONE`; the provenance census carries `source_container_sha256`; `text_layer` is
loadable as a third axis; the gate measures three of T-396's four clauses with 13 controls.

**NOT TRUE:** no live row carries a stamp. Measured: S0 checkpoint **1,532 rows → 940 `.md` passthrough excluded →
592 container rows → 0 stamped.** The gate is RED and prints that population. Text-layer provenance on a served
book is therefore still an inference from a filename stem — now a **labelled** one.

**What closes T-396:** T-398's re-conversion. Nothing else.

## 4. The forced order (re-derived this session; do not reorder)

`T-392` → (`T-398` conversion clause → T-396 GREEN) → `T-398` extraction → `T-393`, `T-418`.

**Why T-392 is first even for the CONVERSION clause.** Re-converting a book rewrites its `.md`. Segments are keyed
`segment_id = sha256(text)` (T-392's own evidence), so old S1/S2 rows keep ids whose text no longer exists at that
path while the new text mints new ids — a fork with no supersede column to reconcile it. That is exactly the
BUG-195 `INSERT OR REPLACE` / BUG-700 twin class T-392 exists to prevent. **So T-398 is fully blocked on T-392, not
half-blocked** — this is the one place where "just re-convert 24 books" looks cheap and is not.

## 5. Hidden conflicts / future tax, flagged before any of it is built

1. **Two classifiers for one column.** `pipeline/source_provenance.classify_text_layer` and
   `governance/evidence/r1_textlayer_probe` both label a text layer. They agreed 16/16 on the calibration set, and
   today only R1 writes the census, but nothing prevents a future reader from calling the other. This is the
   BUG-677 shape one layer down: two truths for one book. Fix when convenient: make one call the other.
2. **`no_command_reason: instrument_missing` is now stale on T-396** (its named file exists). D-3547 makes that
   harmless by construction (the row expired out of the owed axis by itself, no register edit), and BUG-478 makes
   it unfixable by `--amend`. Do NOT "clean" it; a future reader who sees it must check the file, not the field.
3. **An artifact can RESURRECT STALE (BUG-1607, narrowed by measurement).** `os.replace` was PROVEN correct on
   this volume (two controlled probes), so the write path is not the defect: what re-materialised after the second
   census run was a path `os.replace` had already consumed — the sync layer restoring an uploaded-then-deleted
   file. A resurrected `.tmp` is noise. A resurrected **stale target** is not: it puts an old measurement back
   under the name every reader trusts, and the readers fail closed on ABSENT, not on stale-present. Remedy
   direction: the artifact must carry its own digest and the reader must check it. Do not "fix" this with a
   directory fsync — durability was never the failure.
4. **MUST-debt queue is 16 deep and every entry is a one-file instrument** — meaning the fastest way to make the
   number fall is volume, and the fastest way to make it fall dishonestly is to build instruments that measure
   nothing. Each must name a real subject with a population on the line, as this session's gate does.

## 6. Next critical step (highest leverage, consequential order)

1. **T-392 — the supersede / content-identity merge layer.** Gate names `scripts/check_supersede_merge.py`
   (absent). It must add `(source_book, excerpt_sha16)` identity + a supersede column, and a book-scoped S1.5
   entry point (`run_stage1_5` currently clusters the whole corpus with no subset mode). D-3473/D-3476/D-3477 are
   all already minted — **no human gate**. This single act unblocks T-398, T-393, T-418, T-396's green, and
   BUG-1587/1599/1600.
2. **T-398** then: re-convert (backup first, drop the S0 row), re-extract, regenerate the census → `check_loss_origin.py`
   GREEN **and** `check_s0_provenance_stamp.py` GREEN together.
3. **T-394 wedge** (clauses 1-4) → closes CRITICAL BUG-1469.
4. **BUG-677** script fix → closes CRITICAL BUG-677. Blocked only on a one-word policy confirmation (§7).
5. **Parallel lane (legal, no pipeline running):** the 16 MUST instruments are mostly one-file falsifiers with
   `check_loss_origin.py` as the template — but only the 8 that do NOT depend on pipeline semantics may be
   delegated to the local fleet (T-1/120/141/147/150/313/438 + T-447).

## 7. Human gates (only three)

1. **BUG-677, one word:** confirm the owner's later adjudication (D-2874/75/76 + the 2026-10-08 sheet) is the
   **authority to align to**. Then it is a script fix, not a decision.
2. **AGENT_RULES pre-flight (protected file):** authorise the rule "grep `governance/evidence/` for an R5 packet
   before building any instrument from scratch" — one 30-second grep would have unblocked T-396 four days earlier.
3. **oMLX:** do NOT update yet (trigger = 48-72h field exposure AND no active pipeline run).

## 8. Rules that bind this pick-up (do not re-derive)

- Falsifier rule (D-3036): a recommendation without a number + direction + executable command is a hypothesis.
- Zero-slack (D-3551): a ceiling must EQUAL the last measurement; building an instrument shrinks it in the SAME act.
- D-3547: an `instrument_missing` row expires by itself the day the named file exists.
- D-3273: a verdict may not claim more than its instrument measures — this is why T-396 stays OPEN with a green
  writer and RED gate, and why clause 4 is declared out of scope rather than faked.
- Generator ≠ Verifier (R5 separate family), temp=0.0, local-only (C1/C3; C22 API opt-in only, verification always
  local). BUG-1181: no second model during an active pipeline run (none active at handoff).
- Run `bug_status.py` and `check_*.py` under the PINNED interpreter `/Users/barn/miniforge3/bin/python3`; bare
  `python3` lacks `yaml` and the census tool crashes (recorded defect, unfixed).
