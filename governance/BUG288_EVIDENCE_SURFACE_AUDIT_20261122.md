# BUG-288 FORENSIC AUDIT + SCOPED PLAN — the evidence surface (2026-11-22)

**Why this wave is the ratchet's root.** Every verification relation the last three decisions wrote (D-3617 limb 1,
D-3618 limbs 1a/1b/3b, D-3616 clause 1's body comparison) needs a *per-work verbatim evidence surface*. It does not
exist. So each spec was unexecutable on contact, and the only place left to put an answer was prose — which is why
governance has been touched ~30× more often than the pipeline.

## 1. What exists today — measured, not assumed

| surface | state | consequence |
|---|---|---|
| `evidence_passages` | **100%** of 11,050 rows carry them; **34,086** passages; **7,583,550 chars** | indexed by **nothing** |
| `fbs_fts` | `name, definition, keywords, jargon` only | the FTS leg is blind to the passages and to `mechanism`/`boundary`/`consequence`/`failure_mode` |
| `vec_fbs` | one table, `definition_embedding float[512]` | the vector leg sees 11.1% of the body (BUG-288's original number) |
| `source_text` | `"[book] " + definition` (`stage4_merge.py::_collect_source_text`) | 96.0% self-referential; not source |
| per-work attribution | `book_metadata.py:499` — *"Unused today; reserved for per-quote attribution"* | the seam exists and is unwired, so "a passage from EACH contributing work" has no data |

## 2. Blast radius (sized by grep, not by memory)

**Writers.** `stage4_merge.py` (`_collect_source_text`, incl. `_collect_source_books`), `stage6_commit.py:229-241`
(`fbs_fts` create/insert) and the vec insert path, `backfill_embeddings.py` (`vec_fbs` DDL + loader).
**Readers.** `retrieve.py:550` (FTS join), the vector leg, `query.py:213`, `dedup_gate.py:44`, `reclassify_merged_axis.py:83`,
`migrate_supersede_columns.py`, `insert_single_concept.py`, and `stage5_verify.py` (which reads `source_text` as its premise).
**Conclusion.** `source_text` has a SMALL read set — but it feeds the verification gate, so changing its *semantics*
moves verification, not just display.

## 3. Risks, each with its mitigation

| # | risk | mitigation |
|---|---|---|
| R1 | rebuilding `fbs_fts` moves retrieval rankings → serving door + eval floors drift | ADD a new `evidence_fts` table as a fourth RRF leg; never rebuild in place |
| R2 | embedding the body moves the retrieved unit → ranking changes | ADD `vec_body` beside `vec_fbs`; A/B behind a flag, default off |
| R3 | changing `source_text` to real passages changes every NLI score → gate flips mass | NEVER rewrite history; apply to NEW rows only, and version the row (`fb_version` already exists) |
| R4 | index size / build time | 7.6M chars of passages is ~30MB of FTS text — smaller than the existing DB growth per run |
| R5 | crash mid-rebuild (C6/C13) | tempfile → fsync → `os.replace`; `backup_guardian.sh` before and after |

## 4. Sequencing — four additive steps, each independently reversible

1. **`evidence_fts`** (additive, default-off flag): index `evidence_passages` as a fourth RRF leg. Recovers 4.8M chars
   of real source text for retrieval. *Acceptance test*: D-1374's known-0.00 query `resilient-distributed-systems` must
   stop returning zero recall.
2. **Per-work attribution**: populate the reserved field so each passage carries its work id. *No behaviour change*
   until a limb reads it. This is what makes limb 1a computable.
3. **`vec_body`** (additive): embed `definition+mechanism+boundary+consequence` into a second table; keep `vec_fbs`
   untouched so the A/B is honest.
4. **`source_text` semantics, new rows only**: replace the definition-copy with attributed verbatim passages for rows
   written *from now on*. Existing rows keep their bytes and their verification records stay valid.

Only after step 4 does a "grounded" claim mean anything — which is the honest reason the commit gate must not move
before it.

## 5. What must NOT be done

- **Do not rewrite `source_text` in place for the 11,050 existing rows.** It would silently invalidate every
  `verification_results` and every S5 verdict derived from it, and there is no re-verification budget for that.
- **Do not raise `min_source_diversity`** to compensate (D-2734's measured R2 risk).
- **Do not union-commit the two runs** to "fix" duplication: D-3619 measured the real redundancy at 3.3%.
- **Do not implement limb 1b on `source_text`.** It would re-create D-3618's defect in code.

## 6. Why this is the fast-track, in one line

One wave makes limb 1a, limb 1b, limb 3b, the twin table and retrieval quality simultaneously computable — instead of
each being re-litigated in a new prose record every fortnight.
