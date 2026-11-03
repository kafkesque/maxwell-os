# HANDOFF 2026-11-03 — THE BURN READING'S OWN DEFECT, AND A COMMIT RAIL THAT COULD NOT BE SATISFIED

> Written at the end of the sitting that landed BUG-1171's defect-finder and then its first finding. Read §4 first
> if you only have one minute: it lists the open items in consequential order. §6 is the resume command set.

## 1. What landed (three commits, in order)

| commit | what |
|---|---|
| `9f2f41f7` | **BUG-1208 FIXED** — a stale balance can no longer read GREEN. `resolve_state()` downgrades ONLY a green verdict; a measured BREACH stays 1; an undateable reading is never fresh. The money lines print with `LOWER BOUND` / `UPPER BOUND` and the age that opened them. One home for the staleness ceiling (`config/escalation_policy.yaml#pricing.spend_instrument.max_reading_age_hours` = 12 h), read by `--burn` through a pointer. |
| `c9348c53` | **BUG-1209 FIXED** — the R5 reviewer question enumerated its atomic-write helpers and omitted `append_lines`, which made a deep-tier file uncommittable by a prose edit. Named as a CLASS rule; controlled A/B on identical bytes turned 3× UNPARSED into APPROVE. |
| (this commit) | governance sync: BUG-1208/1209 FIXED in the buglog, `unrouted` repaired after fault (v) read BUG-1208's disposition as STALE, faces re-derived. |

## 2. The two findings that matter beyond their own bugs

**(a) A PURE HELPER CANNOT BE WRONG ABOUT A LINE NOBODY PRINTS.** All 30 BUG-1208 controls passed while the repair's
whole user-visible payoff was dead code: the pre-existing `if state == VERDICT_UNKNOWN` branch returned before the
labels, so a stale run would have printed "spend needs TWO readings" — the wrong diagnosis — and never its bounds.
`do_check()` now takes an injectable `now` and six controls RENDER it and read its own lines. **The pattern to carry
forward: when a fix's value is in what it PRINTS or RETURNS, the control must exercise the caller, not the helper.**
The same sitting found the sibling shape in `pipeline/delegation_economy.py`: a C12 needle built from the RAW yaml
stopped matching the moment `burn.max_balance_age_hours` became a pointer, so the control stayed green with the bulb
removed. Both now carry a "control of the control".

**(b) AN ENUMERATED LIST IN A REVIEWER'S QUESTION IS A CONTROL WITH A HOLE.** `config/r5_review_gate.yaml#task`
names the atomic helpers it has been taught about; anything not named is a call site the reviewer cannot verify, and
its own system prompt then makes INSUFFICIENT the honest answer. That has now cost four verdicts across four bugs
(BUG-1073, BUG-1193/D-3294, BUG-1186, BUG-1209). The clause is a CLASS rule now — but the lesson generalises: **any
gate whose instructions enumerate get stale the moment the world grows one more member.**

## 3. What is measured, so nobody has to re-argue it

* `scripts/cloud_balance.py --check`, live: `spent 4.86 USD` (LOWER-bound capable), `balance 5.33`, `spendable 5.33`,
  `BOUND BY: balance`, staleness 0.1 h against a declared 12 h ceiling → **rc 0**.
* The same 9 ledger rows rendered at +46.2 h → **rc 2**, both bounds labelled, `46.2 h old, past the declared 12 h
  ceiling`. The stale path is demonstrable at will: `do_check(block, now=last + timedelta(hours=46.2))`.
* `pipeline/delegation_economy.py --burn`: rate 0.1375 USD/h over a 23.95 h active span, 1,945 rows (1 without a
  cost, counted UNKNOWN), runway 38.8 h, `VERDICT OK` rc 0.
* `cost_source: estimated` calibration (from `2699caf8`): 4.69 estimated vs 4.72 authoritative over 46.71 h = 0.994.
  One window is one window; it is a baseline, not a licence.
* Route graph: 0 faults, digest `442b1ada38144428`, routing debt inside its shrink-only ceiling (60).
* Bug census: 293 OPEN / 759 CLOSED of 1,052, DIVERGENT 0.

## 4. Open items, in consequential order

1. **BUG-1176 (CRITICAL, OPEN)** — the fan-out context leak: `extensions: []` removes TOOLS, not CONTEXT, so a free
   child is born with the whole project loader in its system prompt. No suppression switch identified yet
   (`### Project Hints`, `crates/goose/src/hints/load_hints.rs` are in the binary; no `GOOSE_*HINT*` env exists), and
   `governance/free_delegate_canary.json` is still ABSENT, so four seats read FREE-HELD.
2. **BUG-1174 (HIGH, OPEN)** — the SESSION-BIRTH preflight is named and NOT built: join the provider the session is
   born on (`config/engine.yaml#harnesses.goose_provider_id` + `scripts/goose_profile.py --born`), the class the
   sitting asserts (`task_class_routing`) and the hourly cost (`--burn`), and return 0/1/2.
3. **T-313 / T-314 (MUST, open)** — the brain gate and the brain's own objective. Both are the gate ahead of T-319.
4. **T-319 (MUST, BLOCKED)** — retiring the `brain` vocabulary; its own gate needs T-313/T-314 to settle first, or
   the rename forks the receipt from its reader (BUG-1148 shape).
5. **T-325 (MUST)** — THE ADMISSION GATE (supersession typing, escape field, totality rail). **T-322 (MUST)** — R5
   reviewer stability under option/hunk order: BUG-1209's A/B is a free first datum (the reviewer is stable-per-file
   and decisive once the question is answerable; it was deterministic-and-wrong on an unanswerable one). **T-315**
   (MUST) — the >=24-token speed fixture.
6. **BUG-1208 residuals** — (i) nothing takes a balance reading automatically: `--check` returns 2 until a human runs
   `--record` (one HTTP GET); (ii) the derived quantities carry their bound in the verdict paragraph and in the
   declaration's rationale, not stamped on each line; (iii) `boundary_usd` (BUG-1167) is still named-not-attributed.
7. **stage4_merge diff-review dead-end** — needs an OWNER decision: a diff-keyed verdict schema, or an explicit
   ratified exemption (the declared writer is 152,966 B and can never carry a whole-file APPROVE).

## 5. What not to do (learned here, the hard way)

* **Do not read an `UNPARSED` as a finding about the file.** It is a statement about the REVIEW, and the first thing
  to check is whether the reviewer was asked something it could answer. Three UNPARSED replies and one APPROVE were
  produced by the same bytes.
* **Do not iterate prose against a broken instrument.** The honest sequence is: measure the trigger, fix the
  QUESTION, then re-review. The intermediate version of the BUG-1208 print was withdrawn for exactly this reason.
* **Do not raise a ceiling to make a rail green.** The routing debt returned to 60 by retiring declarations whose
  defects died, never by moving the number.
* **Do not put a live assertion on the `just health` ladder.** `--burn` is a PREFLIGHT (`just burn-check`), because a
  reading that asserts on a stale balance would go red on correct behaviour and spend the rail's authority.

## 6. Resume

```bash
export PATH="/opt/homebrew/bin:$PATH"          # /usr/bin/python3 is 3.9.6 and has no yaml
cd "/Users/barn/Library/CloudStorage/Dropbox/claude projects/maxwell os 2.0"
bash pipeline/omlx_engine_guard.sh
just health-boot
python3 pipeline/status.py
python3 scripts/bug_status.py                  # BEFORE any gov_sync: a sync cut from a stale register is a false green
python3 scripts/resolve_route.py --check
python3 scripts/cloud_balance.py --record && python3 scripts/cloud_balance.py --check   # take one reading, then read
just burn-check
```
