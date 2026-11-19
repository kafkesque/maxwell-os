# HANDOFF — 2026-11-19 · T-396 S0 provenance stamp (writer) + bug-census trust verification

> Pick-up doc. Read with `governance/CONTEXT_INDEX.md` and `governance/SEQUENCE_STATUS_20260917.md`.
> HEAD at handoff: **eb4fdf7d**, worktree clean.

## 1. What this session landed (commits)

| commit | what | closes / advances |
|---|---|---|
| `ebdb1c3b` | `scripts/check_call_deadline.py` + `config/call_deadline.yaml` (read-only falsifier for the BUG-1469 four-part remedy) + justfile recipes + rail_registry dormant + census 821→822 + decidability **65→64 / 18→17** | T-394 instrument (RED by design until the wedge runs) |
| `d0f97b89` | `pipeline/source_provenance.py` (NEW: `container_sha256` + `classify_text_layer` + `provenance_fields`) + `stage0_convert.py` one import + `**provenance_fields(book_path)` + `pymupdf` in C11 `KNOWN_PACKAGES` + `integrity_check.py` docstring 18→21 | **T-396 WRITER half** (BUG-1476/1477 — but NOT closed, see §3) |
| `eb4fdf7d` | journal append | — |

## 2. Verified current state (measured, not assumed)

- **Decidability:** 64 owed (17 MUST) / 0 undecidable; ceilings 64 / 17 (green, zero-slack holds). `python3 scripts/check_task_decidability.py`.
- **Bug census (VERIFIED this session):** `1448` total · `1076` closed · `370` open · `2` held · `0` divergent.
  - register-freshness rail green (`check_bug_status.py`), 65 known-answer controls fire, within-log divergence probe = 0.
  - **0 of 27 commit-claimed fixes are shown open** (every committed fix maps to CLOSED).
  - 5/5 spot-checks of "decision references an open bug" are genuinely single-event OPEN (partial work, not mis-registration).
  - NOTE: `bug_status.py` only runs under the PINNED interpreter `/Users/barn/miniforge3/bin/python3` (bare `python3` lacks `yaml` → crash).
- **CRITICAL genuinely open (4):** BUG-1469 (→ T-394 wedge closes), BUG-642 (alias_map migration), BUG-638 (METRICS truncation, root cause unconfirmed), BUG-677 (ANCHOR-2 two-truths). BUG-1468 is RESOLVED.
- **HIGH open:** 64 (most are partial/blocked; the pipeline-correctness family BUG-1587/1599/1600 is blocked on T-392).

## 3. T-396 is OPEN — the stamp is written but NOT read (D-3273: do not close)

`d0f97b89` landed the packet's **WRITER**. The packet (`governance/evidence/BUG1476_PROVENANCE_STAMP_20261115.md`, status "NOT APPLIED", now half-applied) requires the **3 readers in the same batch or the stamp is decoration**:

1. `scripts/source_quality_census.py::_sibling_max_bytes` — read the stamped container, stamp `sibling_resolution: STAMPED/STEM_GUESS/NONE`.
2. `pipeline/source_quality.py::load_census` — keep `text_layer`.
3. `governance/evidence/l1_layout_probe.py` callers — probe the stamped container, refuse non-STAMPED.
4. `governance/evidence/provenance_census.py` — emit `source_container_sha256` (the census lacks it; chicken-and-egg with the gate).
5. `scripts/check_s0_provenance_stamp.py` + `config/s0_provenance.yaml` — the falsifier (T-396's gate names it; absent ⇒ still owed).

**Bug found + fixed in the packet during this session:** `classify_text_layer` called `len(doc)` AFTER `doc.close()` → `ValueError: document closed`. Fixed (`pages_total` captured before close). Verified **16/16 label agreement** with the calibrated `r1_textlayer_probe` on live census PDFs (8 OCR inv_frac=1.0, 8 NATIVE inv_frac=0.0).

## 4. Bug-census trust — the answer to "how do I trust open/resolved?"

- **Trust the mechanical derivation:** yes. The tool re-derives from the prose log with 65 controls, a within-log divergence probe (0), and a freshness rail (green). 0 committed fixes shown open.
- **"370 open" is a FAIL-SAFE UPPER BOUND** ("no closure claim ⇒ open"). Some are partial/parked. The honest true-open count requires a triage pass, not a recount.
- **Root cause of any residual trust gap:** the join "fix landed → close bug" is **manual/discretionary**, not enforced. A fix that lands in code WITHOUT a bug-naming commit, or in a decision that cites the bug but appends no `FIXED` header, leaves the bug open. The 27 commits that DID name a bug are correctly closed — discipline holds there.
- **Codified improvement (candidate rail):** a "closure-gap" detector — flag open bugs where a CLOSED decision claims full resolution but the bug has no `FIXED` header — so unnoticed closures surface for review. (Not built; sized small.)

## 5. Next critical step (consequential, highest leverage first)

1. **T-396 completion** (the 5-item atomic batch in §3) → closes BUG-1476/1477, drops owed 64→63 / 17→16, unblocks T-398.
2. **T-392** supersede/merge (D-3473/D-3476) → unblocks T-398/T-418 and BUG-1587/1599/1600 (violating order = BUG-195 data-loss class).
3. **T-393** S0 refuse-garbage gate.
4. **T-398** re-convert 24 DIRTY_LOSSY books → `check_loss_origin.py` GREEN.
5. **T-394 wedge** (clauses 1-4) → closes CRITICAL **BUG-1469**.
6. **BUG-677** script fix (align to ruler + divergence report + re-measure kappa + freeze-sha guard) → closes CRITICAL **BUG-677**.
7. **Parallel (local fleet):** BUG-642 migration, BUG-638 forensics, 8 mechanical instruments (T-1/120/141/147/150/313/438/447, template = `check_loss_origin.py`).

## 6. Human gates

- **BUG-677 policy (one word):** confirm the owner's later adjudication (D-2874/75/76 + 2026-10-08) is the **authority to align to** — then it is a script fix. (Correction: last session I wrongly called this a decision you must make; it is machine-derivable.)
- **AGENT_RULES pre-flight (protected file):** authorize adding the rule "grep `governance/evidence/` for an R5 packet before building any instrument from scratch" (would have unblocked T-396 four days earlier).
- **oMLX:** do NOT update yet (trigger = 48-72h field exposure AND no active pipeline run).

## 7. Rules that bind this pick-up (do not re-derive)

- Falsifier rule (D-3036): a recommendation without a number+direction+executable command is a hypothesis; do not act on it.
- Zero-slack (D-3551): decidability ceiling must equal last measurement; building an instrument shrinks the ceiling in the SAME act.
- D-3547: an `instrument_missing` row expires by itself when the named file exists (no register edit).
- Generator ≠ Verifier (R5), temp=0.0, local-only ($0, sovereign — C1/C3; C22 API opt-in only, verification always local).
- Crash-safe writes, never delete pipeline output (`safe_delete.py`), backup after batch writes (`backup_guardian.sh`).
- BUG-1181: no second model during an active pipeline run (none active at handoff).
