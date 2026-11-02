# HANDOFF H — 2026-11-02 (second sitting): the seat table now OBEYS the law it declares, the register can REPAIR its own prose, and the writer that owns the register STILL cannot be committed

> **Updated:** 2026-11-02 | **Registers:** `config/decisions_summary.json`, `governance/bug_status.json` (counts are re-derived; this header deliberately restates none)
> **Landed:** `bc9e1dbc` (the substance), `79b15f32` (an obligation text corrected by its own reader)
> **Carried, NOT landed:** `scripts/recompute_decision_summary.py` — see §2, this is the sitting's one real debt

---

## 1. What landed, and why each act was the one owed

**BUG-1182 — the seat table contradicted the ratified law one day after it was ratified.** `config/escalation_policy.yaml`
(the ACTIVE routing contract) still declared a `session_host` with a LOCAL primary, `fallback_2: LOCAL (same)`, and
listed `orchestration` as `local_mandatory` — directly against D-3284. `scripts/route_seat.py` was **green** over it,
because it asked only whether a link EXISTS (D-3273: a verdict may not claim more than its instrument measures).
Fixed at ONE home rather than in the rail: the seat is `conductor`, `hosts_a_session: true`, PAID primary, and the
law is EXECUTABLE as `role_assignment.seat_invariants` — **S1** a host must be a declared host, **S2** no link of a
hosting seat may resolve LOCAL while `local_may_host_a_session: false`, **S3** every seat declares `what` and
`proprietary`. `route_seat.py` reads and enforces them, with 6 synthetic known-answer controls and a **rc 2 refusal
when its own controls did not fire** (an unreadable instrument may not return a green verdict). Red loop FIRST
(D-3036): `temp/route_seat_redloop_20261102.py` replays the pre-fix table through the SAME `audit()` and is SEEN to
go rc 0 → rc 1. `local_may_host_a_session: true` is therefore exactly one place for a future owner to supersede
D-3284 — the law stayed in the config, never in the script (C12).

**BUG-1184 — a fatal rail whose subject has no repair route is a DEAD END (C27).** Found minutes later, by the rail
itself: D-3285's payload typed a possessive without its apostrophe, `#citation` is owner-ruled FATAL
(`report_only: false`), and **no declared route can move a record's PROSE** — `write_guard` has no splice primitive
at all. The only exits were a hand edit outside the guard or a junk superseding record. D-3286 closes both ends:
- **inflow** — mint CLAUSE 6 refuses a record whose own payload cites an unresolvable D-token, and it asks the
  RAIL'S OWN READER (`check_decision_membership.citation_problems`) with every minted id declared allowed, so the
  gate asks "does THIS record cite an id that resolves", never "is the register clean", and the two can never
  disagree about what a citation is. Proved both directions on the live register.
- **repair** — `--amend <D-id> --old <file> --new <file> --because <D-id> [--apply]`, declared in
  `config/decisions_policy.yaml#amendment`: ONE span of ONE cell of ONE record; the span must occur EXACTLY the
  declared number of times; it must lie INSIDE the named record; it may not cover `id:` and may not move `state:`
  (that cell is `--set-state`'s — one act, one route); it may not exceed `#amendment.max_bytes`; and the licence must
  NAME the record it amends. 9 known-answer controls, 57/57 total.
- **the detail nobody would have read out of the code**: a span is YAML TEXT. The registry writes `harness''s`, so a
  repair inserting a bare `'` ENDS the single-quoted scalar — and `amend_proof` refuses the write because the amended
  registry no longer parses. The route produces the repaired record or nothing.

**Two measured constraints for whoever writes the register next.**
1. *The register may not QUOTE a malformed id, even to document it.* The gate refused this sitting's own record for
   naming the broken token while explaining it — a token is a token to every reader, and no join can tell
   documentation from a claim.
2. *A licence must speak its subject.* `--because D` only authorises an amend of a record that `D`'s payload names,
   so "a decision that orders an act" and "a decision that could order any act" are different things (D-2972
   generalised).

**Loader + register hygiene (from the previous sitting, committed here).** `AGENTS.md` 39,510 B → 6,167 B with the
full text preserved verbatim in `governance/AGENT_RULES.md` and `AGENTS.md.bak-20261102`; both granted in
`governance/session_plan_20260924.yaml` with a dated widening entry. T-319 minted to retire the `brain` vocabulary
D-3284 retired. D-3285/D-3286 minted through the governed route; the registry's attribution join is by CONTENT and
it was repaired the sanctioned way, never synthetically.

---

## 2. CARRIED, NOT LANDED — `scripts/recompute_decision_summary.py` (BUG-1185)

**This is the sitting's one real debt and it is PRE-EXISTING, not caused here.** The commit boundary refused it:
`OVERSIZED (148972 bytes > declared cap 100000)`. Measured on the LANDED bytes, with no worktree involved:
`git show HEAD:scripts/recompute_decision_summary.py | wc -c` = **125,592** — already over the same cap. Chronology,
proved with `git merge-base --is-ancestor`: the R5 commit rail landed in `44d91ffc` (2026-10-28) AFTER the last change
to that file (`42d9ae73`). Since then **133 commits, 0 touching it**.

**The cap cannot be raised, and that was measured rather than assumed.** T-221's dissolution test, run against the
declared deep reviewer: `r5_code_review.py --file scripts/recompute_decision_summary.py --max-tokens 16000` →
`HTTPError: 400 Client Error` in 0.4 s at 148,972 chars. The engine will not take the source at this size.

**The two rails name two remedies that do not intersect.** The gate refuses to send, records `VERDICT_SIZE_GUARD`,
and says *"Review the CHANGE (its diff) instead of the whole file."* The commit rail accepts exactly one thing: a
whole-file APPROVE keyed `(file, sha256_16)`. There is no diff-keyed verdict in the journal schema.

**So the instrument is HELD IN THE WORKTREE** (granted by `scripts/*.py`), where every rail reads it and where
`--amend` actually ran. Its declaration (D-3286) and its repaired registry DID land, because blocking the whole
commit would leave ratified governance state uncommitted — the worse defect (D-2860). The gap is NAMED in BUG-1185
rather than smoothed. **T-221 is now the only exit**, and it is the first item in §5 for that reason.

---

## 3. Receipts (all measured this sitting)

| rail | reading |
|---|---|
| `health-full` (H1, at session start) | 7 faults in one pass — a prefix report would have shown only the FIRST |
| `health-full` (H2, after the seat + attribution fixes) | 2 faults — the commit, and the dangling citation |
| `health-full` (H3, after this sitting's landing) | see §3a below |
| `check_decision_membership` | `0 fault(s)` over 1382 top-level records (was 1 dangling token) |
| `recompute --check` | registry records-only, census `source_sha256 dd129cc1cf71f206` |
| `handoff.py --selftest` | attribution joined on all 4 subjects, by CONTENT, never by recency |
| `check_registry_receipt --selftest` | `controls 5/5` — the LIVE registry is a journalled post-image |
| `check_rail_mutations` | 69/69 declared rules SEEN to red through their own control |
| `check_tests --check` | 580 collected, 568 passed, 0 new failures, 12 skipped |
| `gov_sync` | 4 faces equal their re-derivation |
| `verify_handoffs --check` | 6 paths, 13 digests, 3 revisions agree |
| `--rebaseline` (attempted, D-3286) | **REFUSED** — `the receipted bytes are still a APPENDED of the live file` |

**That refusal is a receipt, not a failure.** The spliced record lay in the APPENDED TAIL, so no receipted byte
moved, and the reader refused to move a baseline nobody measured a break in (D-2642). It also refuted the obligation
TEXT, which had claimed a splice lands in the receipted region *by construction* — corrected in `79b15f32`, and the
corrected text now names no subject and no commit, because the machine derives them (D-2646).

### 3a. H3 (the closing ladder)

```
ladder receipt: RECORDED 206 declaring line(s), worst rc=0 -> temp/ladder_receipt.json (coverage d4b0246d055f1df2)
RC=0
```

**Zero faults over 206 declaring lines, after 7 faults in one pass at the session's first run.** The arc was
7 → 2 → 0, and every step was a root cause rather than a symptom: the 7 were ONE unattributed registry write; the
last 2 were the commit boundary (which the landing cleared) and the dangling citation (which `--amend` cleared).
The single `FAIL agent-context: 4 declared fault(s)` line above is `rc=2 OWNER-OWED` — four models the harness
declares with no served window — which the ladder tolerates BY DECLARATION (BUG-457), not by silence. What the
number does NOT say: `scripts/recompute_decision_summary.py` is dirty in the worktree, so this green is the green of
a tree whose writer is versioned at `42d9ae73` and whose rails read the worktree. The ladder judges the TREE; the
commit boundary judges the LANDING; only the second one is still owed (BUG-1185).

---

## 4. Hidden conflicts named, not silenced

1. **A gate whose remedy another gate cannot accept** (BUG-1185, item above). Generic shape: when rail A names a
   remedy, nothing checks that rail B can *receive* it. Worth a rail of its own, and cheap: the two remedy strings
   are both in declarations.
2. **A file that must be edited but is illegal to commit.** No rail asks that question. The boundary only judges what
   it is given, so a file nobody stages is green forever (D-3034 applied to the boundary itself).
3. **The register cannot QUOTE a defect.** New, measured, and it will bite the next author who documents a bad token
   in a decision payload. The fix is not to loosen the gate — it is to describe, and to let the buglog (which is not
   a citation subject) carry the verbatim bytes.
4. **`just` is not on the non-interactive PATH.** A background ladder launched as `bash -c '... just health-full'`
   died with `RC=127` and wrote a 2-line log that *looked* like a run. Launched via `python3 scripts/run_ladder.py
   --collect health` (the recipe's own body) it ran. Anyone scripting the health loop in the background should call
   the script, not the recipe name.
5. **`scripts/lib/constants.py`** — untracked, 0 importers, still the owner's call (delete, or finish T-221 and make
   it the first module). Deliberately NOT committed: laundering an orphan into the tree is not a decision.
6. **Free fan-out stays REFUSED** (`governance/free_delegate_canary.json` absent) and `long_context` has no
   executable link. Both are DECLARED-UNAVAILABLE with reasons, not permanent reds (D-3038/D-3101).
7. **BUG-1183's route (b) is REJECTED** in D-3286 with its reason, so the alternative is not silently forgotten.

---

## 5. Next critical steps, in consequential order

1. **T-221 — split `scripts/recompute_decision_summary.py` into R5-reviewable modules.** Now BLOCKING, not
   housekeeping: it is the only exit (BUG-1185). Constraints: each part lands under the cap and earns its own deep
   APPROVE; `WRITER` must stay `scripts/recompute_decision_summary.py` (it is the registry's `writer_of_record`, so
   the entry point must keep performing the writes); every declared route must stay reachable; behaviour-neutral is
   proved by the 57 known-answer controls plus the suite. **Immediately after it lands, land the held change.**
2. **BUG-1185's class** — add the missing question: *is every file that MUST be edited still legal to commit?* It is
   one comparison between the R5 cap and the tracked blob sizes, and it would have caught five days of silence.
3. **BUG-1176 — the free-fan-out second experiment** (also handoff G's item): gate the whole lane via
   `project_id`/`system_prompt_override`, run UNDER `engine_residency_preflight.py`, answer recorded by the canary.
   **Needs a NEW session**: BUG-1174 means `GROQ_API_KEY` written to `~/.zshrc` binds only at session birth.
4. **The FAN-OUT seat + the policy≠interlock gap in ONE act.** The free lane is refused by
   `check_free_tier_delegate.py` yet 13 free calls went out on 2026-11-01; a policy that is not an interlock is a
   preference. Encode the FAN-OUT row in the seat table at the same time, so the table stays the single home.
5. **BUG-1171 / BUG-1174** — routing governs ESCALATION but never SESSION BIRTH; a session's own burn rate is not
   surfaced anywhere it can be read before the bill is paid.
6. **T-319** — retire the `brain` vocabulary: move `hardware_calibrate.py` (the WRITER) and
   `config/model_roles.yaml` (the generated face) in ONE act, prove the receipts still join, and prove
   `route_seat.py --check` reads the same verdict before and after (BUG-1148 shape: renaming the face alone forks
   the receipt from its reader).
7. **Owner lane, cheap**: `scripts/lib/constants.py` (delete or promote); RAIL 0's `scripts/*.py` fnmatch grant that
   silently covers `scripts/lib/*` (tighten to `**` semantics, or record the weakness deliberately).

---

## 6. Owner decisions owed

1. **T-221's split shape** — two modules, or a package? The constraint that decides it is not style: the registry has
   ONE `writer_of_record`, and the split must not create a second identity that can splice.
2. **`constants.py`** — delete, or finish T-221 and make it the first module.
3. **RAIL 0's glob** — tighten, or record.
4. **BUG-1183's rejected route (b)** — confirm the rejection stands now that (a) is live and gated.

---

## 7. Standing cost levers (agreed, carried forward — do not re-propose)

FAN-OUT first for bounded public subtasks; keep `AGENTS.md` lean (do not regrow the always-injected block); context
discipline IS the bill (96.4 % of input is cache-read, so the bill is OUTPUT + churn); stable prompt prefix, no
timestamps or rotating lists at the head; window caps `GOOSE_CONTEXT_LIMIT` 32768 / `AUTO_COMPACT` 32768,
`max_compactions_per_session` 1; watch the bill via `usage_ledger` rather than refusing the ticket.
