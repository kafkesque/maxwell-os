"""bug1343_null_sidecar_20261109.py — append the BUG-1343 amendment for prerequisite 1 (the NULL sidecar).

WHY AN APPEND AND NOT AN EDIT. governance/buglog.md is append-only under write_guard, so a bug's history is a
suffix: the block that said "no row anywhere carries the passage id and the model's own words for a NULL" must
still be readable after the row exists, because the record of the defect is what the fix is measured against.

Run: /Users/barn/miniforge3/bin/python3 governance/evidence/bug1343_null_sidecar_20261109.py
"""
import sys
from pathlib import Path

sys.path.insert(0, ".")

from scripts.lib.write_guard import append_lines  # noqa: E402

WRITER = "governance/evidence/bug1343_null_sidecar_20261109.py"

BLOCK = """
**AMENDMENT 2026-11-09 — PREREQUISITE 1 LANDED: THE NULL SIDECAR. THE BUG STAYS OPEN.**

The symptom this block opens with — "no row anywhere carries the passage id and the model's own words for a NULL" —
is now FALSE for every future extraction, and it is false without a single model call. Until this sitting the three
readings the 2026-11-08 amendment added (`_null_shape`, `_null_cue`, `_null_model_reason`) existed only as loop
counters: a run that ended took them with it, so a NULL could be COUNTED and never REPAIRED, and the run in which
it happened was the only place it ever existed.

WHAT LANDED. `knowledge pipeline/stage2_extract/{run_id}/null_rows.jsonl`, declared as
`config/pipeline_config.yaml#stage_files.stage2_null` and resolved through the same `_sp()` helper as every other
stage artefact — a filename written by hand would have been the second home this repository keeps paying for (the
row above it, `singleton_fbs.jsonl`, is exactly that and is deliberately left alone rather than quietly changed
mid-sitting). Each row carries cluster_id, leg (convergent/singleton), shape, cue, the model's own reason, the gate
reason, the cluster's source_books, and the R14 provenance stamps applied by `stamp_record` rather than by hand.
Written LAST, merged on (cluster_id, leg) so a resume UPDATES a re-processed cluster instead of duplicating it or
erasing what an earlier attempt resolved. C23 applies and is honoured in the direction it names: the ledger is a
census decorating the run, so a failed write may not fail the extraction — but it is counted, printed, and named as
LOST in the summary, never swallowed (C16).

THE FORENSIC FINDING, WHICH MATTERS MORE THAN THE FILE. `_gate_reason` was written at the hybrid-gate's NULL and
READ NOWHERE, and that path returned `_null: True` with NO shape — so the counting site's `or "bare"` default folded
every PRE-EXTRACTION-GATE decision into `bare`. `bare` is precisely the one shape an HONEST ABSTENTION also
produces, and the whole blind-directive census rests on reading `bare` ALONGSIDE the cue. Every gate decision was
therefore diluting the only bucket the census can read, and it did so silently, for as long as the counter existed.
The gate now names its own shape (`gated`) and keeps its reason. A shape produced by a pre-filter is not a reading
of the model's bytes and must never sit in the bucket that is.

CONTROLS. `scripts/check_prompt_injection.py` 11/11 (9 before; two added): a gate NULL is not counted as bare, and
the sidecar merges a resume rather than replacing or duplicating. BOTH WERE SEEN TO FAIL — the first by stripping the
gate's shape, the second by making the merge return `fresh`. The second only failed AFTER ITS FIXTURE WAS CORRECTED:
the first version's `fresh` alone already produced the expected answer, so it would have passed on a merge that
replaced everything. A control that cannot be made to fail is a comment with a tick beside it (BUG-492), and this
one was written, run, found vacuous, and rewritten inside the same sitting. End-to-end proof on a throwaway pipeline
root: the declared path resolves under the root, run 1 persists, the resume updates c1 and adds c2 with no duplicate.

WHAT IS STILL OPEN, AND NONE OF IT IS PREREQUISITE 1. The three structural remedies remain exactly as this block
scopes them: (1) a NULL carrying its own justification was BUILT AND MEASURED — honest extraction fell 8/10 -> 1/10
while the directive still got through (D-3385), so it is REFUTED and must not be rebuilt; (2) a cross-family re-read
of NULL rows is now SCHEDULABLE against a ledger that names the rows, which it could not be before this sitting; (3)
grammar-constrained decoding closes the shape and not the route. The bug is OPEN because the class is open: a
directive can still be obeyed and still produce a schema-valid NULL. What changed is that the corpus is no longer
the only evidence, and a sweep can now be run over a FILE instead of over a re-extraction.
"""

if __name__ == "__main__":
    import yaml  # noqa: F401  (write_guard composes/verifies the suffix itself)
    rep = append_lines(Path("governance/buglog.md"), BLOCK.strip("\n").split("\n"),
                       writer=WRITER, journal=True)
    print(rep)
