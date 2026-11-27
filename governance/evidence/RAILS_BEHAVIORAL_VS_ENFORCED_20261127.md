# RAILS — BEHAVIORAL vs ENFORCED (codified 2026-11-27)

> Owner ask: codify which rails are ENFORCED (deterministic, machine-checked, fail-closed) vs
> BEHAVIORAL (prompt-level, advisory, human/LLM-dependent). The rule: a rail whose violation cannot
> be *detected by code* is a BEHAVIORAL rail and must be labelled as such — an unlabelled behavioral
> rail reads as coverage it does not have (the BUG-582 shape).

## ENFORCED rails (deterministic; a violation is detected and refused by code, no LLM)

| Rail | Enforcing mechanism | What failure it prevents |
|---|---|---|
| Code fingerprint (BUG-614) | `pipeline/stamp.py` `check_stage_code_fingerprint` + `<ckpt>.code_fingerprint` sidecar; keyed on checkpoint existence (not `.segids`) | resuming a batch silently mixing two code versions |
| Governed-write receipt | `scripts/lib/write_guard.py` → `governance/MUTATION_JOURNAL.jsonl` (pre/post sha16, writer, stamp) | an unrecorded edit of a governed file |
| Face↔register drift | `scripts/gov_sync.py --check` (tri-state 0/1/2) | a derived `.md` face disagreeing with its register |
| Source-quality gate | `pipeline/verify_record.py` `source_quality_gate()` → `method="source_quality_held"` (S5 limb, T-390a DONE) | a held ALL-corrupt row re-certified by a self-consistent verifier |
| Ingest identity gate | `config/ingest_identity_gate.yaml` door (`defer_new`, `compute_source_id`) | re-converting a work the door already ingested |
| S0 shape gate | `pipeline/stage0_convert.py` `verify_artifact` | a garbage/oversized artifact reaching chunking |
| Task birth gate | `scripts/task_register.py --add/--validate` | a task row missing id/state/oracle fields |
| Decision membership | `scripts/check_decision_membership.py` | a decision id named in the log with no registry record |

## BEHAVIORAL rails (advisory; enforced only by review discipline, NOT by code — label honestly)

| Rail | Why it is behavioral | The gap (what would make it enforced) |
|---|---|---|
| R5 generator ≠ verifier (family) | the FAMILY is checkable, but "reliable verifier" is not — the seat is currently `model:null/UNCALIBRATED` | planted-error capability receipts + disagreement-rate signal (spec `r5_verifier_seat.spec.md` INV-V2) |
| R7 temp=0.0 | it is a **sampling policy**, not a reproducibility guarantee (arXiv 2408.04667; C1) | a determinism harness (TARr@N/TARa@N), T-468 |
| C12 no-hardcoded-values | config-first is enforced by the defaults census, but the *review* of agent output for hardcoded strings (C12d) is a discipline | an automated C12d scan in the preflight ladder |
| C18 docstrings / C19 no-dead-code | hygiene checks exist but are not fail-closed on every commit | lint in the preflight gate |

## The rule going forward

When documenting a "rail", state its CLASS (enforced/behavioral) and its ENFORCING MECHANISM (file+script).
A rail with no enforcing mechanism is a **behavioral** rail and must say so. This is the anti-drift
discipline: we do not let a prose rule read as a machine gate.
