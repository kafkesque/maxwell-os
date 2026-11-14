# SESSION HANDOFF — 2026-11-14 — S2 LANE 1 IS LIVE ON THE REAL CORPUS (and a judged supervisor is watching it)

Read this file first, then `governance/CONTEXT_INDEX.md`. Everything below is stated with the number that proves it,
and the items marked **OWED** are the ones a new session must not assume are done.

---

## 1. WHAT IS RUNNING RIGHT NOW

**Lane 1 (convergent) of the 2026-11-12 corpus pass.**

```
run id      corpus-pass-20261112      MAXWELL_RUN_ID pinned via `s2_supervise.py --run-id`
targets     4,537 convergent (of 17,905; 13,368 single-source are lane 2)
model       Qwen3-Coder-30B-A3B-Instruct-MLX-4bit · temp=0.0 · worker=1 (D-3459)
decode      preserve_mid_system_cache: false   (asserted at launch: `engine_policy.py --check` → in force)
split probe OFF (D-3468)   hybrid gate OFF (D2276)
progress    ~97/4,432 remaining · 139 records · checkpoint 1.0 MB   [as at 2026-11-14T11:35Z]
artifacts   "knowledge pipeline/stage2_extract/corpus-pass-20261112/"
            checkpoint.jsonl + .segids + .gated_ids + s2_supervisor.jsonl + s2_advisor.jsonl + per-attempt logs
```

**RESUME WAS PROVEN ON A REAL KILL, not in a harness.** The machine logged out at 00:58:49Z; the child died with
`exit_code -15` at cluster 107. On restart the stage printed, unprompted:

```
📋 Resuming: 105 clusters processed → 77 FBs
📋 Remaining after resume filter: 4432 clusters (skipped 105 already-processed)
```

105 marked / 77 records matched the checkpoint measured independently. Zero lost, zero duplicated. That is D-3466's
thesis meeting its first real kill.

**Two supervisors watch it, and they hold different powers.**
- `scripts/s2_supervise.py` (deterministic, OWNS the kill): heartbeat every 30 s, stall warn 1800 s, stall kill 7200 s,
  max 8 restarts, exit-2 REFUSALS never retried, operator SIGINT/SIGTERM forwarded to the child's process group.
- `scripts/s2_advisor.py` (LLM judgement, ADVISORY, cannot touch the run): sends a **numeric-only** window (~630 bytes:
  counters, rates, byte deltas, exit codes, never corpus text) to **F0_groq_free / openai/gpt-oss-20b**, one bounded
  JSON verdict per 30 min, capped at 48 calls per run, journal in `s2_advisor.jsonl`. Latest verdict: **WATCH** (it
  flagged the null+gate rate), earlier **HEALTHY** (named clusters_done 55 vs 42, null_skip 16.36%, llm_failed 0.0%).

**Restart command if the lane dies:**
```bash
cd "/Users/barn/Library/CloudStorage/Dropbox/claude projects/maxwell os 2.0"
cp "knowledge pipeline/stage2_extract/corpus-pass-20261112/s2_supervisor.attempt01.log" \
   "knowledge pipeline/stage2_extract/corpus-pass-20261112/s2_supervisor.attempt01.$(date -u +%Y%m%dT%H%MZ).log"
MAXWELL_RUN_ID=corpus-pass-20261112 nohup /Users/barn/miniforge3/bin/python3 scripts/s2_supervise.py \
  --run-id corpus-pass-20261112 -- --only-convergent \
  > "knowledge pipeline/stage2_extract/corpus-pass-20261112.supervisor.out" 2>&1 &
```
The `cp` is not optional until **BUG-1459** is fixed (see §6).

---

## 2. ⚠️ THE TWO HARD CONSTRAINTS WHILE THE LANE IS LIVE

1. **DO NOT EDIT `pipeline/stage2_extract.py` (or anything in its fingerprint list).** The code fingerprint is written
   at the FINAL checkpoint from the files ON DISK at that moment; editing now would make the provenance of a 19-hour
   corpus describe code the run never executed. This is also why **BUG-1460** is filed and not fixed.
2. **DO NOT LOAD OR UNLOAD ANY LOCAL MODEL.** BUG-1181 (MEASURED): an unload of ANY resident model stops the scheduler
   every resident shares. **MEASURED THIS SESSION, and it is the most useful number in this document:** early lane rate
   was **~19 s/cluster** (10:06→10:16, 31 clusters); while R5 gates, pytest and two delegate attempts were running
   against the same engine, the rate fell to **~67 s/cluster** (10:24→11:35, 64 clusters) — a **3.5x slowdown caused by
   the verification work, not by the corpus**. Rule to carry forward: **run R5 gates and any local-model verification
   while the lane is paused, or accept a 3.5x tax on it.**

---

## 3. COMMITS THIS SESSION (all rails green at `5792de8f`)

| commit | what |
|---|---|
| `7195b150` | BUG-1444 (split probe declared off + start-time refusal), BUG-1449 (engine arm rides in `manifest_hash`), BUG-1434 (supervisor), BUG-1454 (depth print), BUG-1428 (stage-4 batteries hoisted out of module scope), BUG-1456/1457 (two unverifiable writers R5 caught) |
| `64c77fda` | **D-3467** (a corpus can say which engine arm made it) + **D-3468** (a declared capability that cannot act refuses at the start); gov faces synced |
| `e0435dcb` | **16 GB bloat reclaimed** + `scripts/s2_advisor.py` (free-rung judged supervisor) + BUG-1459/1460 filed |
| `5792de8f` | route-graph disposition for BUG-1459 (and the INERT-declaration lesson on BUG-1460) |
| `33cb824b` | **THIS HANDOFF** + the derived gov faces re-cut after BUG-1459/1460 landed |
| `d502a863` | **BUG-1461** — the nine paid call sites the repo still carries (`scripts/` only, none on the S2 path) get a machine home under `provider_bounds`, because BUG-949 named them as a "follow-on" and never filed it |

Registry: **1564 decisions / 1304 bugs (327 open · 975 closed · 2 held · 0 divergent) / 76 open tasks.**
Mint stamps: D-3467 `646fb99738be81be`, D-3468 `10b374022306aff5`. Latest gov-sync: 4 faces agree.

---

## 4. THE ANSWER TO "CAN YOU 100% CONFIRM NO MORE S2 ITEMS?" — **NO, AND HERE IS THE HONEST LIST**

324 open bugs were searched for S2 relevance (keyword census over the register, then read). **18 candidates, 8 of them
material to S2**, ranked by leverage on cost/time/accuracy. A new session should treat this as the real backlog, not
the summary line.

| id | class | why it is S2's business | leverage |
|---|---|---|---|
| ~~**BUG-1358**~~ | ~~speed~~ | ⚠️ **RANKING OVERTURNED BY MEASUREMENT, 2026-11-14** (`EVIDENCE_20261114_S2_TIME_AND_FREE_TIER.md` §2b): the generator is a **non-thinking** Qwen3-Coder-Instruct and its 463-token completion IS the record body (median 2,017 chars of content = 4.35 chars/token) — **no reasoning tokens are being spent, so there is nothing for the prefix to suppress.** The bug stays OPEN at its own recorded LOW as a *divergence* (config declares a knob one path ignores); it is **not** a speed task and must not be scheduled as one. | ~~HIGH~~ **ZERO for this lane** |
| **BUG-1181** | ops | an unload/load of any resident model stalls the shared scheduler — **MEASURED 3.5x this session**. Governs everything else you do while a lane runs. | **HIGH** |
| **BUG-805** | measurement | "decode is a function of CONTEXT LENGTH: the decode axis was measured on tiny prompts." The 14.9 s/cluster baseline S2 planning rests on was measured at a prompt size S2 does not use. Any speed claim before this is re-measured is soft. | **HIGH** |
| **BUG-1033** | market research | "market research had NO reference-class obligation, so a **2x throughput gap to a rival runtime** sat undetected." This is the owner's research question turned into a rail, and it says the gap is real and unmeasured. | **HIGH** |
| **BUG-1052** | speed/config | `specprefill_enabled: true` on models whose prompts never reach its 8192-token trigger — a **no-op capability**, the same class as the split probe we just declared off. Our live `~/.omlx/settings.json` has no specprefill key at all: verify what is actually on. | MED |
| **BUG-303** | quality | stored `extraction_type` over-claims `causal_mechanism`; `normative_heuristic` 50% mislabelled. A classification-accuracy defect on the field S2 writes. | MED |
| **BUG-1432 / BUG-1433** | identity | `cluster_id` is an ORDINAL, and the partition is not insertion-stable (adding 5% re-cuts 98.9% of memberships). Under that, a corpus cannot be extended without invalidating cluster identity — future tax on every re-run. | MED (structural) |
| **BUG-169 / BUG-182** | quality | singleton / single-source empty shells and empty TI params. Lane 2/3 quality, not lane 1. Both old (Aug) — the earlier audit marked them heading-only UNVERIFIED; nobody has re-read them. | LOW-MED |
| **BUG-1455** | gate | S2's failed-cluster gate is per-ATTEMPT, so across resumes the ratio can never trip `max_failed_ratio: 0.01`. A WEAK gate, not a blind spot (failures are retried and printed). Needs a 4th sidecar + a union-based ratio. Trigger: the first lane that reports a failure. | LOW (today) |
| **BUG-1459 / BUG-1460** | NEW this session | supervisor log overwritten by a fresh invocation; code fingerprint written only at the END so an interrupted run carries none. Both filed with the fix named. | MED |
| **BUG-1461** | NEW this session (cost/sovereignty) | **NINE superseded scripts under `scripts/` each carry a hardcoded live POST to `api.deepseek.com`** (paid). `pipeline/` carries none, so the lane is not affected — but the owner has now said "no paid API" twice and these are the only paid call sites left in the repo, and their URL is hardcoded (C12) so no config could redirect them. | MED (owner-facing) |

**Stale / not S2's business (checked, not assumed):** BUG-341 (S5 checkpoint), BUG-343 (a smoke test), BUG-604
(stage0_5 metadata), BUG-772 (S4/S5 corroboration), BUG-1154 (window accounting), BUG-1435 (partial, deriving fields),
BUG-1436 (t11 torn line — writer is atomic and reader refuses; the *fixture* obligation is real, see §6).

**What "100%" would actually require:** every row above re-read against the current bytes (this census verified
headings and greps, not all ten files end-to-end), plus the S4-side items that only bite after S2 finishes. **The
honest statement is "no KNOWN open S2 item can silently corrupt this lane", not "there is nothing left".**

---

## 5. THE MARKET-RESEARCH QUESTION — **NOT EXHAUSTED. SAY SO PLAINLY.**

The owner asked whether the research "exhausted all possible angles / features / configurations / peer-reviewed
literature / repos" for speed without quality loss. **It has not, and this session did not complete it**: both research
delegates failed at the harbour (the local engine was saturated by the lane — BUG-1181 again), and I did not run the
web sweep myself. What EXISTS as measured ground truth:

- worker=1 is a MEASURED decision (D-3459), MTP A/B measured (Qwen3.6-35B-oQ4e-mtp ≈14.6 s vs 14.9 s, pass^k 0.9524 vs
  1.0000 → refused, keep the incumbent).
- Prefix caching, burst decode, chunked prefill, decode fairness are declared in `~/.omlx/settings.json`, and their
  EFFECT on S2 was never measured (BUG-805 says the axis was measured on the wrong prompt size).
- **BUG-1033 says a 2x gap to a rival runtime was detectable and was not detected** — i.e. the literature/reference-class
  sweep the owner is asking for is a KNOWN, already-filed obligation.

**The exhaustive sweep, defined so it can be executed and can FAIL:**
1. Build a **12-item invented fixture** at S2's real prompt size (5–8 k tokens) — the existing `tools/eval_seat_fixtures.py`
   pattern, no corpus text, so any rung may legally see it (D-3434 material gate).
2. Measure, on that fixture, one cell each: baseline (current config) · reasoning-off · prefix-cache-warm vs cold ·
   `max_workers` 1 vs 2 vs 4 · speculative/draft decoding if the engine supports it · guided-JSON decoding vs free JSON.
3. Score each cell on BOTH axes — median s/item AND agreement with the baseline's labels — so "faster" cannot be bought
   with quality. Tie → baseline keeps the seat (D-3434's own rule).
4. Search the literature only for candidates that survive step 2's shape; the engine's own knobs come first because
   they cost no new dependency.
That is the harness that turns "did you research?" into a number. **It does not exist yet. It is the single highest-value
non-lane task.**

---

## 6. OWED ITEMS, IN CONSEQUENTIAL ORDER  — **RE-ORDERED 2026-11-14 by measurement**

> The head of this list changed after `EVIDENCE_20261114_S2_TIME_AND_FREE_TIER.md` measured where the wall clock
> actually goes (80 % decode, 20 % prefill, 0 reasoning tokens, 100 % engine occupancy). BUG-1358 dropped out of the
> head; the speed A/B (T2) took its place. Re-derive nothing — read that file's §5 ledger before starting any item.

1. **Finish lane 1** (≈ 18 h at the measured 15.4 s/cluster, longer while verification runs). Then lane 2
   (`--only-single-source`, 13,368, ≈ 63 h at the same rate) then lane 3 (singletons). Same run id, resume merges
   across lanes; `--limit` REFUSES a non-empty checkpoint by design.
2. **NO SPEED LEVER ANYMORE — that is a RESULT, and the next step is a DECISION, not an experiment.** Decode at S2's
   shape measures **27.5–28.6 tok/s sustained** against a **49.5 tok/s declaration taken with `max_tokens=32`**
   (BUG-805, confirmed and completed on real traffic). There is no gradient with prompt size and no knob that changes
   a bandwidth-bound sustained rate, so the remaining ≈ 85 h is this machine's physics. The ONLY remaining lever is
   **T1: concurrency, measured 1.21× / ≈ 18 h**, and its price is the determinism question D-3459 left queued. That is
   an owner call (determinism of the corpus vs 18 hours), not an engineering one — see
   `EVIDENCE_20261114_S2_TIME_AND_FREE_TIER.md` §5 T1/T5.
3. **BUG-1460** (write the fingerprint at the FIRST beat) and **BUG-1459** (name the per-attempt log by invocation).
   Both are blocked only by the live lane; do them between lanes.
3b. **BUG-1461** (retire the nine paid-endpoint scripts under C19 via `pipeline/safe_delete.py --git-proof`) — same
   "between lanes" trigger, and the one item in this list that answers an OWNER CONSTRAINT rather than a defect. Nine
   R5-reviewed deletions, so it waits for the engine to be free by the same rule as 3.
4. **A dedicated free-tier superiority cell for the advisor seat**: F0_groq_free is PROVEN on `substep_plan`; the
   licence admits a rung only for the KIND of work its cell won, so the health-window verdict is the same shape but not
   the same fixture. One instrument run makes it lawful (`scripts/check_free_tier_superiority.py --check` reads it).
   **NOTE (2026-11-14): this is the ONLY free-rung work still worth doing.** No free rung can take the S2 extraction
   seat — C3 bars book text, D-3434 admits only work a cell won, and the declared quota makes the pass ≈ 87 days
   (`EVIDENCE_20261114_S2_TIME_AND_FREE_TIER.md` §3). That question is CLOSED; do not re-open it by re-asking.
6. **BUG-1436's t11 fixture harvest** — it BLOCKS the 3.1 GB t11 disposal (see §7).
7. **S4 readiness, because it starts the moment lane 1 ends:** `stage4_merge.py` is **152,966 bytes** against the
   100,000-char R5 cap, so **T-111 (BUDGET, open) blocks every S4 edit** — not T-221. **T-221 is `state: done`
   (closed 2026-11-02, closed_by D-3287) and its subject is `scripts/recompute_decision_summary.py`; the earlier belief
   that "T-221 blocks every S4 change" was a misreading and must not be repeated.** T-111's own text also claims
   `stage2_extract.py` exceeds the cap — it does NOT (89,588 chars): measured, and BUG-1458 is the reason that matters
   (a file UNDER the cap that the reviewer still could not hold).
8. **BUG-1264 (diff-scoped review)** — still OWED as a decision, and it is the one governance change that would remove
   the verification tax that slowed this session.

---

## 7. BLOAT: WHAT WAS FREED, AND WHAT IS DELIBERATELY BLOCKED

MEASURED: repo **55 G → 39 G**, `/System/Volumes/Data` free **171 G → 187 G**. Receipt:
`governance/DISPOSAL_20261114_BLOAT.md`. Deleted: `archive/bloat_20260929` (7.9 G, D-2714's archive; its `_MANIFEST`
PRESERVED at `governance/evidence/BLOAT_20260929_MANIFEST.json` because it names the 15-path hold_set that keeps every
`t11` and every `latest/` alive), `archive/session_20260923` (5.1 G), `archive/bak_sweep_20260923` (3.1 G),
`temp/yt/*.mp4` (287 M, transcripts kept).

**Still on the table, each needing something other than a deletion:**
- `knowledge pipeline/admission_quarantine/` **8.6 G** — largest reclaimable item; BUG-1430 protects it; needs an owner
  RULING on what it is.
- `*/t11` **~3.1 G** — BUG-1436 requires a 200-row fixture harvested FIRST.
- `maxwell.db.bak-*` **~1.05 G** — protected tree + `safe_delete`'s vault copy = net-zero; needs a no-vault decision.
  (Live DB verified before touching anything: `integrity_check` ok, 7,649 FBs.)
- `backup/deletions/` **2.4 G** — the tool's own rollback vault from earlier sweeps.

---

## 8. GOVERNANCE STATE / TRAPS FOR THE NEXT SESSION

- **A handoff is not evidence until the rails agree**: after any register edit run
  `bug_status.py` → `gov_sync.py --apply` → then the nine: `resolve_route --check`, `check_decision_membership --check`,
  `check_governance_faces --check`, `verify_handoffs --check`, `check_register_divergence`,
  `check_gate_oracle`, `task_register --check`, `check_config_defaults --check/--record`, `check_supersession_graph`.
  All nine were GREEN at `5792de8f`.
- **`governance/session_plan_20260924.yaml#may_touch` is enforced at commit time** — a new governance file must be
  declared (patterns `governance/HANDOFF_*.md` are NOT declared; `governance/SESSION-HANDOFF-*.md` IS, which is why this
  file is named the way it is).
- **The R5 gate's `max_source_chars` is a SEND anchor, not an attention limit** (BUG-1458): a file under the cap can
  still return INSUFFICIENT twice and REJECT once, on three different claims, two of which violate BUG-1193. The exit
  is to CHANGE THE BYTES, never to draw a fourth time.
- **Free-tier licence (D-3434)**: F0_groq_free PROVEN, F1_nvidia/F2_zai UNPROVEN. A free rung may carry only the kind
  of work its cell won, and only non-proprietary material — the advisor's numeric payload is the designed instance.
- **THE CONDUCTOR-SEAT CONFLICT IS RESOLVED — BY OWNER WORD, 2026-11-14, NOT BY INFERENCE.** `config/escalation_policy.yaml`
  records D-3284 (RATIFIED 2026-11-02): the CONDUCTOR seat — the long multi-step sitting that holds the plan — is the
  PAID host, and that is the seat this very session runs on. This handoff previously NAMED the collision with "I dont
  want to use paid api" and refused to retire a ratified decision on an agent's inference. The owner has now ruled, in
  his own words: *"for conducting supervising for safety still can use deepseek (paid) until you ensures about it that
  it work after that can use local llm for supervising"* → **the ban covers PIPELINE/SERVER seats; the conductor and
  safety supervision may stay paid until a local rung is PROVEN for that job. D-3284 is CONFIRMED, not superseded, and
  no routing changes.** Receipt and reasoning: `EVIDENCE_20261114_S2_TIME_AND_FREE_TIER.md` §6, mirrored as a
  `SCOPE OF THE OWNER'S "NO PAID API"` block in the escalation policy's own header (the place a reader looks first).
  Note both halves were already true in the tree: the S2 supervisor is F0_groq_free (free), R5's verifier is local and
  is the one *measured* gate passer (acc 0.875 / false-approve 0.0833), and the one thing measured to FAIL locally is
  the conductor turn itself (3.81 h / 0 commits) — which is the ruling's exit condition, not a date.
- **Credential**: the repo's one declared store is keychain `service=goose, account=secrets` — readable
  non-interactively in 6.8 s here (BUG-1351's GUI gate did not trigger). `GROQ_API_KEY` present; `DEEPSEEK_API_KEY`
  present but **paid = now refused by owner word**.
- **Backups**: `python3 pipeline/safe_delete.py` is the only sanctioned deletion path for pipeline trees;
  `bash pipeline/backup_guardian.sh` after batch writes.

---

## 9. MANUAL STEPS THE OWNER MAY WANT

1. Nothing is blocking. The lane runs unattended; both supervisors are started and will survive this session.
2. If you want the free-tier research seat used for more than S2 health, say so — that needs the §5 harness first.
3. If the machine must sleep/log out again: the lane will die at the next checkpoint and resume on restart with ≤5
   clusters of exposure (**proven**, §1). Restart with the command in §1.
4. Decide what `knowledge pipeline/admission_quarantine/` (8.6 G) is — it is the last large reclaimable space.

---

## 10. CORRECTIONS TO §§6–8, MEASURED 2026-11-14 — read this before acting on any item above

The owner pushed back on T-111 ("the t11 checkpoints already exist, so review the change"), and answering it by measurement
changed three things in this handoff. The full argument is
`governance/RESEARCH_SWEEP_20261114_E_MEANS_AND_RAG_LANDSCAPE.md` §7–§9; this is the delta.

1. **THE BLOCKED PAIR IS NOT THE PAIR §6 NAMES.** `wc -m` at HEAD: `stage4_merge.py` **152,966** (over),
   `stage6_commit.py` **100,687** (over, and named in no open item), `stage2_extract.py` **92,024** (**under** — item 7's
   89,588 is a stale reading of a file that was never over the cap). Both blocked files are POST-extraction: **S4 and S6**.
   `--census` is green today only because `stage6_commit.py` is not a declared `writer_of_record`; it is refused the moment
   it is staged, i.e. on the first S6 edit after the lane.
2. **THE CAP'S OWN WITNESS HAS CROSSED THE CAP.** `config/r5_review_gate.yaml:112` anchors 100,000 on *"stage6_commit.py
   (98,664 chars) returned a real verdict (APPROVE 2026-10-12)"*. That file is now 100,687. The largest module ever shown
   reviewable is now over the line — which is a stronger argument for diff-scoped review than any prose in BUG-1264.
3. **BUG-1264 (item 8) IS A BUILD, NOT A DECISION — AND IT IS ONE COMMIT.** `certify()` returns `"oversized"` **before** it
   reads a single draw (`scripts/check_r5_verdicts.py:186`), so a diff verdict, an output diff against t11, or a checkpoint
   comparison can never satisfy the rail. The reviewer itself was never the blocker (`r5_review_gate.py` already takes
   `--file` and `--context-file`, :918/:920). Cost: one config block + one journal `scope` field + one clause in
   `certify()`. **One commit**, not the two §6.7 of the sweep first claimed — the two-commit constraint binds a NEW MODULE
   (the rehearsal overlays only DECLARED mutation subjects, BUG-1322), and this route adds neither a path nor a rail.
4. **AND THE ADVANCES DO NOT WAIT ON IT.** Measured door accounting (sweep §7.4): **13 of 15** candidate doors from the
   full S0–S6 sweep need no over-cap edit. The three highest-leverage S2 items are `tools/` harnesses (gold set, golden-block
   ablation, grammar A/B) that measure the stage the lane is already producing. Only S4 classification and S6 retrieval are
   shut.
5. **THE POST-LANE WINDOW, IN ORDER** (supersedes the ordering inside §6 item 1):
   `lane 1 ends` → **boundary window**: declare `max_workers`' config home, run the **T1 determinism control** (20 clusters,
   width 1 x2 vs width 2 x2, scratch run id, records diffed byte-for-byte), then BUG-1459+1460+1461+1462 in one re-stamp →
   **BUG-1264 build** (unblocks S4 *and* S6) → **S0.5 / BUG-604 identity repair** (pure function, no engine) → **S4/S5 on
   lane 1** (~1–2 h) → read the review sample `65e808a5` → **lane 2**. Sequential, not concurrent: one engine, so overlap
   re-creates the queueing tax.
6. **DO NOT RE-RUN S0→S2.** Unchanged and re-derived (§6.1/§6.4 of the sweep): merging the 2-segment population yields ~74
   FBs against 130 today — a measured loss — and a re-extracted corpus flowing into a frozen S4 is still a frozen S4.
   Trigger for re-running anyway: **≥300-cluster comparison showing +15% FB yield at no loss of type-accuracy.**

---

## 11. THE BATCHES, THE OWNER'S APPROVALS, AND THE TWO INSTRUCTIONS THAT CHANGED (2026-11-14, later)

### 11a. `governance/BATCH_LEDGER_20261114.md` is the new index — read it before any corpus or re-run argument
It exists because the owner asked which existing batches make the decision educated, and the answer found three facts
that had been measured, recorded, and then **not consulted**:
1. **S0.5 -> S1 -> S1.5 were ALREADY re-run for this pass** — 1,519 books, 442,840 segments, 697.7M chars chunked, 17,905
   clusters + 41,889 singletons, 2026-11-12/13. The "shouldn't we re-run rather than finish S2?" question is answered by
   the tree: the expensive deterministic half of the re-run is one day old. Only the non-deterministic half (S2) is open.
2. **S2 is not reproducible and never was** — `PHASE0_IDEMPOTENCY_REPORT.md` measured two width-1 runs of the same 521
   clusters at **jaccard 0.001**; re-measured today from the arms' own checkpoints, 229 `fb_id`s in common and **0**
   byte-identical. So every quality claim needs a paired, same-sitting instrument — which is what the gold set is for.
3. **`t11/singleton_fbs.jsonl` holds 5,202 singleton FBs** that overlap the committed corpus by name at **0.3%**. The
   singleton lane is additive material, not a duplicate factory — and it is the only singleton baseline on disk, which is
   why the 3.1 GB `t11` disposal (blocked by BUG-1436's harvest) must stay blocked until lane 3 is sampled.

### 11b. The owner's approvals, recorded verbatim, with the condition attached
> *"I approve your recommendation T1 and T5 in case if they dont be affected by those proposed advancements"*

**Both are mechanically unaffected, and the condition is discharged by measurement rather than by assurance.**
- **T1** (concurrency): no candidate in the sweep touches engine concurrency, so the width-2 question is orthogonal. **But
  its CONTROL changed** (§11c) — the approval is for the decision, and the test that decides it is now cheaper.
- **T5** (lane 2/3 scope): no candidate changes lane composition, so the scope question stands. **Its shape sharpened**
  (§11d): lane 2 keeps its place; lane 3 gets a ~2 h sample before its ~43 h remainder.

### 11c. T1's instruction is CORRECTED: "byte-identical" was unattainable
The bar is now the **divergence RATE**, because width-1 against itself already diverges (jaccard 0.001). Run 20 real
clusters at width 1 twice and at width 2 twice on a **scratch** run id, compare divergence rate per arm and the
content-type mix per arm, and adopt width 2 only if it is not worse beyond the binomial interval at that n. D-3459 already
asked for "the same clusters at width 1 twice, plus width 3 against width 1" — this is that control with a metric that can
actually be met. Expect ≈14–18 h returned depending on the remaining-hours estimate (1.21x at width 3).

### 11d. T5's instruction is SHARPENED: lane 3 is the largest block with no measured rate
lane 1 remaining ≈ **19 h** · lane 2 (13,368) ≈ **57 h** at lane 1's measured 15.4 s/cluster · lane 3 (41,889 records
at `singleton_batch_size: 4` ≈ 10,472 calls) ≈ **45 h at the same call time — a rate nobody has measured.** Run a
stratified **2,000-record sample (~2 h)** of lane 3 first and measure FB-per-target on the same instrument as lane 1.
Sequencing unchanged and sequential: `lane 1 -> S4/S5 on lane 1 (~1–2 h) -> read 65e808a5 -> S4 sample -> lane 2 -> lane 3
sample -> lane 3 decision`.

### 11e. What did NOT change
The re-run ruling (DO NOT STOP, DO NOT RE-RUN: a third pass is earned by the gold set, not by opinion), the door
(BUG-1264/D-3469 ready to land), D-3459's width-1 ruling until the control says otherwise, and the debt position
(327 open, no new bugs).

---

## 12. LANES 2/3 PRE-FLIGHT — the 81-hour lever that was measured and refused (2026-11-14)

`governance/S2_LANE23_PREFLIGHT_20261114.md` (T-381, T-382). The headline, because it will be proposed again:
**the deterministic keyword prefilter would remove 84.0% of the singletons and 68.4% of the single-source clusters (~81 h
of calls) — and 4,195 of the 6,489 committed FBs that join to it (64.6%) came from clusters it would SKIP.** It is a
recall cut, not a noise cut; the measurement is now written beside its key in `config/filtering.yaml` so a future session
cannot switch it on believing it is free. The t11 singleton join (5,202 to EXTRACT, zero to SKIP) is **circular** and must
never be cited as validation: that run was already gated by the same rule.

**The bound that shapes every remaining proposal:** decode is the payload (80% generation / 20% prefill, measured). Every
batching lever amortises only the prefill, so **the ceiling is ~1.25x, and T1's width is 1.21x. There is no 10x lever.**
`stage2.batch_size: 10` looks like one and has **no reader** (D-3034's exact shape).

**Logged for the boundary window, in order:** (a) `singleton_batch_size` 4 / 8 / 12 on 40 targets, arm-stamped;
(b) the T1 width control by divergence rate; (c) a 2,000-record stratified lane-3 sample to price the only 45 h block with
no measured rate; (d) the §3(d) LEARNED value gate — the only scope lever above 1.25x, trainable offline on 12,514
labelled clusters with a **95% recall floor declared before any result exists**.

---

## 13. THE RECONCILIATION LEDGER — every conflict and future tax of this session, and WHERE IT LIVES (2026-11-14, 14:05)

The owner asked, twice, whether the conflicts and future taxes named across the last five turns and this session were
**registered and corrected, or lost**. Answer by item, because "yes" without a home is the same as lost.

### 13.1 REGISTERED AND CORRECTED (a reader exists; a rail or a control fires)

| # | The claim | Where it lives now | Its reader |
|---|---|---|---|
| 1 | The R14 stamp names the engine arm and not the pipeline knobs, so two arms from one commit share one provenance | **BUG-1463** (MED, OPEN) + the proof command | `config/pipeline_config.yaml#pipeline_manifest` is the declared home; the fix is one config block |
| 2 | Lane 2/3 pre-flight: every extraction setting is unmeasured, and the only big lever was measured and rejected | **T-381** (MUST) + `governance/S2_LANE23_PREFLIGHT_20261114.md` | `resolve_route.py` routes it to `pipeline_extract` (the routing-debt ceiling forced that, and raising the ceiling was refused) |
| 3 | The learned value gate is the only scope lever above the 1.25x decode bound | **T-382** (SHOULD) | 95% recall floor declared before any result; 12,514 labelled clusters on disk |
| 4 | There is no instrument that can say whether extraction improved | **T-383** (MUST), keying corrected 2026-11-14 (see 13.3) | the sampling frame already exists in the S1.5 checkpoint |
| 5 | The singleton path has never reached the corpus, and its resolver is outside the hold_set | **T-384** (SHOULD), two limbs | `origin='singleton'` count in `maxwell.db` = 0 |
| 6 | The `writer_census.remedy` named T-221, which is `state:done` for a different file | `config/r5_review_gate.yaml#writer_census.remedy` → D-3469 | `check_r5_verdicts.py --census` → ok, 1 declared debt |
| 7 | The keyword prefilter is a recall cut on this corpus, not a noise cut | written beside the key in `config/filtering.yaml` | the measurement text sits under `prefilter:`; no session can switch it on believing it is free |
| 8 | An acknowledgement outlived its bytes, so the rail's 34th control was red at HEAD | the entry retired + burial record in `config/r5_review_gate.yaml` (commit `615adce3`) | `--selftest` measured **34/34 at HEAD**, 36/36 with `stale_acks()` in the worktree |
| 9 | `stage2.batch_size: 10` has no reader | `S2_LANE23_PREFLIGHT` §2 + T-381 | `pipeline_paths.py:530` binds it; no extract path reads it |
| 10 | T-111 named the wrong blocked pair for seven days | T-111 corrected in place, D-3469 / BUG-1264 | `wc -m` at HEAD: S4 152,966 · S6 100,687 · S2 92,024 (**under**) |

### 13.2 REGISTERED BY DESIGN, NOT AS AN ITEM (a declared record, and why no item was minted)

Debt rule in force ("why are you creating more bugs than you are resolving"): a finding earns a register row only when a
consumer fails today. These are recorded where their reader is, and none of them was minted as a bug.

- **`fb_id` is not a content id** (229 of 521 ids shared between two arms, zero byte-identical) → `BATCH_LEDGER` §2a;
  it is *why* T-383 keys on anchors, so it has a consumer and a home.
- **The t11 3.1 GB disposal may not be lifted before lane 3 is sampled** → `BATCH_LEDGER` tax 3 + T-384 limb (b).
- **A width-2 change mid-pass makes the manifest stamp a lie** → `BATCH_LEDGER` tax 4; BUG-1463 is the mechanism.
- **A grammar A/B must be paired in one warm sitting** → `BATCH_LEDGER` tax 5; `tools/ab_test_grammar.py` exists.
- **`singleton_batch_size` must end up inside `settings_digest`** → BUG-1463's scope, not a separate item.
- **One unparseable line in `t11/checkpoint.jsonl`** and **the 41% S5 rate** → `BATCH_LEDGER` items 7 and 6, with dates,
  deliberately not filed (no failing consumer; and BUG-992/T-198 already own the S4 status writer).

### 13.3 THREE FINDINGS FROM THIS AUDIT THAT CHANGED A PLAN (measured today)

1. **THE GOLD SET WOULD HAVE DIED AT THE FIRST CHUNKER RESET.** A segment id is `make_hash_id(chunk_body)`
   (`stage1_chunk.py:314`; `:334` says "segment_id stays sha256(text)"), so it is content-addressed and dies when
   `chunk_size_words`/`chunk_overlap_words` change — exactly the S1 change the sweep recommends as a SHOULD. T-383 was
   re-keyed today onto a **content anchor** (book id + sha256 of a normalised 300-char excerpt) with segment ids demoted
   to locator. Caught before the build, which is the only cheap moment.
2. **THE CORPUS IS A 21-DAY-OLD SNAPSHOT.** `maxwell.db` `max(created_at) = 2026-10-24T17:04Z`; nothing has been written
   since. So "S5 quarantines 41%" describes the code as it stood before the T-221 split, and the parity rail's clean
   reading is clean *because nothing has been written*. Stamped into `BATCH_LEDGER` row I and item 6.
3. **T-198 (BUG-992) IS A PRECONDITION OF THE S4/S5 STEP IN THE T5 PLAN, AND NOBODY SEQUENCED IT.** The writer derives
   `classification_status` from failure_mode length (`scripts/reinject_bug198_singletons.py:260`), so an S4 pass that
   writes rows a later NLI quarantines emits `CLEAN` over a quarantine and the parity rail (`repair_classification_status
   --check`) turns the ladder red. Therefore the window order is: **T-198 first**, then S4/S5 on lane 1:

   `lane 1 ends` → boundary window (declare `max_workers` home · T1 control · `singleton_batch_size` 4/8/12 probe ·
   one re-stamp for BUG-1459…1463 · land `stale_acks()`) → **BUG-1264/D-3469** (one commit) → **T-198** (writer, red loop
   first) → **S0.5/BUG-604** → **S4/S5 on lane 1** → read `65e808a5` → lane 2 → 2,000-record lane-3 sample → lane 3.

### 13.4 THE STRUCTURAL TAX NOBODY WROTE DOWN: THE QUEUE AND THE LANE EXCLUDE EACH OTHER

Any `scripts/*`, `pipeline/*` or `tools/*` change is **deep-tier**, a deep-tier file needs an APPROVE for its **new
digest**, and the deep reviewer may not be loaded while the lane runs (**BUG-1181**). So for the length of the lane —
~19 h for lane 1, then ~57 h for lane 2, then ~45 h for lane 3 — **no pipeline or tooling change can be committed**, and
delegation to a local model is unavailable for the same reason. That is why this session's script work (the `stale_acks()`
reader, the BUG-1264 patch, T-198) sits written-but-unlanded: the machine is working, so the improvement queue is frozen.
The only correct handling is the one now in force: **batch every code change into boundary windows, and keep the window
itself short by having the patch pre-written and pre-controlled** — which is what `BUG1264_READY_TO_LAND_20261114.md` and
this section are. What must NOT happen is a mid-lane "quick fix" that loads the reviewer and silently halves the lane's
throughput or invalidates its timings.
