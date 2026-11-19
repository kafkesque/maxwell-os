# HANDOFF — 2026-11-19 — AUTHORITY ALIGNED, T-392 LANDED, THREE GATES CLOSED

> **HEAD at write:** `feaba372` (four commits this sitting). Worktree clean; `preflight_commit` 10/10.
> **Registers:** 1678 decisions · 1450 bugs (371 open / 1077 closed / 2 held) · 121 open tasks · DIVERGENT 0.
> **Faces re-derived** through `gov_sync.py --apply` (decisions / bugs / tasks all equal their re-derivation).

---

## 1. The owner's words this session, and what each one unblocked

| owner word | what it licensed | where it landed |
|---|---|---|
| "grep `governance/evidence/` for an R5 packet before building an instrument" | a **working rule**, not a memo | `governance/AGENT_RULES.md`, D-3577 |
| "I confirm D-2874/75/76 + the 2026-10-08 sheet is the authority" | the one word BUG-677 waited on since 2026-10-08 | D-3578 + D-3579, derived referee on disk |
| "the 2 more human-gate manual things … I approve" | gate 2 realised, gate 3 closed as **no action** | D-3581 |

All three handoff gates are now **closed**, each naming an artifact that exists (D-3581).

---

## 2. What landed

**T-392 — the supersede / content-identity layers (state: `done`, closed on its OWN declared gate).**
- `config/supersede_merge.yaml` — the one home for the identity recipe, the anchor recipe, the closed state
  vocabulary + column DDL, the near-duplicate bar, and the recorded clustering choice.
- `pipeline/supersede_merge.py` — pure, LLM-free, I/O-free: `identity_key`, `content_digest`,
  `provenance_anchor`, `token_containment`, `plan_merge`, `near_duplicate_flags`, `state_of`.
- `pipeline/stage6_supersede.py` — the stamp, moved out of the orchestrator (see §3, the cap).
- `pipeline/migrate_supersede_columns.py` — the live-store migration, idempotent, **proves its own write**.
- `scripts/check_supersede_merge.py` — the falsifier: 5 clauses, 4/4 controls fire, prints the owed store
  reading rather than turning an absence into a green.
- `pipeline/stage1_5_embed_cluster.py --books` — the book-scoped entry point the gate demanded.
- **A defect the ruling did not cover, found by fixture:** the identity key does not move for a repaired book,
  so key-only logic calls a repair "identical" and the correction never lands. Hence `content_digest` +
  `identity.body_fields`: same key + same body = identical; same key + different body = SCD-2 supersede.
- **Instrument selection was measured, not preferred:** SimHash REFUSED (hamming 41 for the reworded pair it
  must catch vs 29 for the unrelated pair it must ignore — it ranks its own two cases backwards); token
  containment ADOPTED (0.50 vs 0.00).

**BUG-677 — the authority referee is DERIVED beside the immutable original.**
60 rows, positional join verified 60/60 by name, one declared exception (row 17 = R080), two D-2701 folds
name-verified. **Undeclared absence 0 of a shrink-only ceiling of 0.** Divergence *before* alignment is
**published, not hidden**: discipline 33/60, domains 47/60 — that number is the annotation-reliability ceiling.

**Four new records:** D-3577 · D-3578 · D-3579 · D-3580 (previous sitting) · D-3581 · D-3582, plus **BUG-1608**.

---

## 3. The measured constraints that bind the NEXT change (do not rediscover these)

| constraint | the number | what it forbids |
|---|---|---|
| `pipeline/stage6_commit.py` | **99,856 bytes — 144 under the 100,000 cap** | the next change to it must be a SPLIT (T-221/BUG-1492 method), not an addition |
| `pipeline/stage4_merge.py` | **158,199 bytes** | whole-file review is impossible; only diff scope can certify it — a change that needs whole-file reading is unreviewable |
| the R5 seat (`gpt-oss-20b-MXFP4-Q8`) | false_approve **0.0833** against a **0.10** ceiling | **one** further false approve puts it at 0.1667 and the gate REFUSES it — **zero margin**, see §4 |
| store columns | debt **7 of ceiling 7**, census moves **0** (re-recorded this sitting) | the next *debt-bearing* column change is blocked; a census move must be re-recorded, never left OWED |
| open tasks | **62** declare `instrument_missing`, **15** of them MUST | these rows cannot move until an instrument EXISTS — a declaration moves the number and pays nothing (D-3547) |

---

## 4. Hidden conflicts and future tax — examined, with the basis for each

1. **THE COMMIT BOUNDARY RESTS ON ONE MODEL WITH ZERO MARGIN.** Every deep-tier file in this repo is certified
   by one seat. Its measured false_approve is 0.0833 of 12 REJECT-gold items against a declared 0.10 ceiling, so
   a single further false approve refuses it outright; its over-block rate (2 of 12) carries **no declared
   ceiling** at all (BUG-1199). If that model degrades — and the oMLX gate exists precisely because an engine
   update can move a window — **no deep-tier file can be committed**, which is not a slowdown but a halt. This is
   the single highest-leverage risk in the tree, and it is why gate 3 ("do not update") was the right call.
   *Remedy is a second cross-family passer, measured on the fixture — not a loosened ceiling (D-2956).*

2. **`stage4_merge.py` is over the cap and its assurance is diff-only.** Every future change to the corpus-merge
   orchestrator is reviewable only as a diff. A defect that is a property of the whole file (which is exactly what
   BUG-1498 measured for `stage6_commit`) cannot be adjudicated there. It is declared, so this is not drift — but
   it is the next file that will demand a split.

3. **`stage6_commit` is 144 bytes from its ceiling.** Any future one-line edit breaks `check_review_class`, and
   the failure appears at the commit boundary, not at the edit — the most expensive place to discover it.

4. **The store is a snapshot and the supersede columns are not in it.** Deferred *by decision* (D-3580): the
   delta's S6 rewrites the store anyway, so migrating twice is future tax. The rail prints `OWED` so nobody reads
   the absence as a green. **The cascade to watch:** when the delta's S6 does run, it will need the column debt
   headroom before it can add five columns.

5. **A second truth still exists on disk, and that is deliberate.** The unaligned 2026-10-07 sheet and key are
   immutable provenance and the independent-pass signal. The mitigation is now in the tool, not in a reader's
   memory: `scripts/anchor2_kappa.py` **defaults to the authority** and a bare run **fails closed** at the BUG-650
   menu guard. What it must never become is a default anyone can forget to change.

6. **BUG-677's fourth limb is not paid and the kappa is blocked.** `config/menu_axis_hashes.yaml` is generated
   from `closed_menu_v10.json` while the ANCHOR-2 key is v8-stamped, so the referee cannot be certified. This is a
   *human* gate (re-derivation + owner sign-off), not a code defect (§6).

---

## 5. Why progress is slow — the measurement, not the impression

**MEASURED over 14 days: 584 commits, of which 70 (12%) touch `pipeline/`.** File-touches: **2,803 governance,
985 config, 379 scripts … 124 pipeline.** The system is being maintained roughly thirty times more than it is
being advanced. That is not laziness; it is five mechanisms compounding:

1. **The ratchet.** Every failure produces a new invariant, and every invariant must be re-run at every commit.
   This is stated in the repo's own rule text: a guardrail set is only as strong as its axes, and a new axis is
   discovered by a failure. Governance surface grows *superlinearly* while pipeline output grows linearly.
2. **One seat, serialised against the engine.** Review needs `gpt-oss-20b`; BUG-1181 forbids a second model
   during a pipeline run. So review and extraction cannot overlap — this sitting spent **11 draws** on 8 files,
   and each draw is a local generation at temperature 0.
3. **Falsifier-first (D-3036).** A session's deliverable is often a RED instrument, not a green feature. Correct
   discipline, but the visible product lags the effort by one or two sittings — every time.
4. **Ceilings are zero-slack (D-3551).** `stage6_commit` has 144 bytes; store debt is 7 of 7; the decidability
   ceiling is 63 and stands at 62. Each act must first *pay* structural debt, so throughput is bounded by ceilings
   rather than by ideas.
5. **Gates that only one person can move.** T-417 alone holds 237 repo-text bugs, 15 at a time.

**The honest conclusion:** the slowness is the *price of the guarantee*, and the guarantee is worth it — this
sitting found three real defects in code that had already passed every deterministic layer, two of them in code
written the same day. What is NOT worth it is paying that price on work that does not need it (§6).

---

## 6. How to fast-track it, reliably — in the order I would do it

1. **Batch the ceilings instead of discovering them.** One structural-debt wave: split `stage4_merge.py` under
   the cap (the BUG-1492 method, already proven twice in this tree) and take `stage6_commit` back to real
   headroom. Gate: `check_review_class` reports **0** files over cap, and the 144-byte margin is gone.
2. **Build instruments, not declarations — that is where the 62 owed rows are.** 15 MUST rows are stuck on
   instruments that do not exist. One instrument can retire several rows (this sitting moved outstanding **63→62**
   and MUST **16→15** by making one file exist). Pick the MUST rows whose instrument serves two or more.
3. **Drain the review queue in the engine's idle gaps, not against it.** The mutex is a RAM fact, not a policy;
   a queue that drains between lanes removes the serialisation without touching BUG-1181's safety.
4. **Protect the seat before optimising anything else (§4.1).** Re-measure the fixture now, and only then consider
   any engine movement. A second cross-family passer is the only real fix; a raised ceiling is forbidden.
5. **One governance act per sitting, not one per fix.** This sitting covered three defects in one bug record and
   two decisions. Five decisions for five defects is ceremony that competes with pipeline time.

---

## 7. Human gates remaining (only what genuinely needs a person)

1. **BUG-677 limb 4 — the referee re-derivation against the LIVE menu.** `scripts/rederive_anchor_axes_v6.py`
   `--plan` → `--generate` → **owner adjudicates** → `--adjudicate` → `--verify` → `--finalize`. Only `--finalize`
   can flip D-2839. Until then the kappa is refused **by design**, and the manual instruction is exactly that
   six-step sequence — nothing else in the tree can certify the referee.
2. **T-417 — LANE-A as declared waves** (237 repo-text bugs, 15 at a time). Gate: `python3
   scripts/lane_a_wave_report.py`. This is the only row in the OWNER lane.
3. **oMLX:** closed as *no action* (D-3581). Re-open only on the declared trigger — 48–72 h field exposure **and**
   no active pipeline run — and never without re-measuring the seat first (§4.1).

---

## 8. Next critical steps, in consequential order

1. **T-398** — re-convert the 19 source-clean DIRTY_LOSSY books (backup first, drop the S0 row), re-extract,
   regenerate the census → `check_loss_origin.py` GREEN **and** `check_s0_provenance_stamp.py` GREEN together.
   This is the first real use of the layer that just landed, and it turns T-396 green.
2. **The ceiling wave (§6.1)** — `stage4_merge` split + `stage6_commit` headroom. It unblocks the two most
   consequential modules and it is pure structural work, no semantics.
3. **T-394 wedge** (clauses 1–4) → closes CRITICAL **BUG-1469**.
4. **BUG-677 limb 4** (human, §7.1).
5. **Parallel lane** — the 8 of 16 MUST instruments that do not depend on pipeline semantics; each one is also a
   decidability payment.
6. **Seat protection (§4.1)** — re-measure the R5 fixture; then decide whether a second passer is sought.

---

## 9. Rules that bind this pick-up (do not re-derive)

- **Grep `governance/evidence/` before designing an instrument** (D-3577). A hit is the input; a miss is a
  recorded negative.
- **A theory needs a RED loop first** (D-3036). This sitting's swap bug is the proof: the reviewer approved the
  shape, the control caught the values.
- **A verdict may not claim more than its instrument measures** (D-3273) — which is why T-392's closure says
  explicitly what it does NOT claim.
- **Fix lint at the moment of touch only when the fix is smaller than the noise it removes** (AGENT_RULES
  2026-11-19): 5 lines yes, 107 lines no.
- **When an authority is superseded, every default moves with it and every historical artifact keeps its name**
  (AGENT_RULES 2026-11-19).
- **Never hardcode** (C12); **crash-safe writes** (C6); **no silent errors** (C16); **generator ≠ verifier,
  family included** (R5).
