# FORENSIC AUDIT 2026-11-14 14:40 — THE LIVE LANE, THE TWO STAGES AROUND IT, AND THE ACCOUNTING BETWEEN THEM

**Scope.** Everything that can be inspected without loading a model (BUG-1181 forbids that while S2 runs): the lane's
own artifacts (checkpoint, supervisor log, supervisor JSONL), the two stages that fed it (S1, S1.5), the store it will
write into (maxwell.db), the code vintage it is executing, and the claims this session has been making about all three.
**Zero model calls. Zero writes to any run directory.** Read-only.

**Why this file exists.** The owner asked for a forensic pass to confirm the pipeline is serving at maximum
speed/accuracy/precision and to name any hidden failure, drift, leak, cascade or blindspot. What follows is graded the
way the sweep grades evidence: **MEASURED** (read off an artifact in this sitting), **REFUTED** (a hypothesis I held and
the artifact killed), **CLEARED** (checked, nothing wrong), **RECORD** (true, no register item earned).

---

## 1. THE FINDING THAT MATTERS: THE CONSTRAINT IS UPTIME, NOT DECODE

**MEASURED.** The lane's 735 checkpoint records span `2026-11-14T00:34:15Z → 13:32:20Z` = **12.97 h** of wall clock. The
largest inter-record gap is **32,880 s = 9.13 h**. The steady-state interval is **17.2 s** median (p90 24.0 s), and it is
**flat**: quarter medians 17.9 → 17.5 → 16.6 → 17.1 s. So the extractor did not slow down; it **stopped**.

| | value |
|---|---|
| records | 735 |
| elapsed | 12.97 h |
| achievable at 17.2 s/record in that elapsed time | ~2,715 records |
| achieved | 735 = **27% duty cycle** |
| the 9.13 h gap | the lane was killed at `00:58Z` (log: `s2_supervisor.attempt01.KILLED_20261114T0058Z.log`) and resumed at ~`10:00Z` |

**Consequence, and it is the whole fast-track answer.** Lane 1's remaining work is ~3,700 clusters × 17.2 s ≈ **17.5 h of
work**. At today's duty cycle that is a **~2.5 day** campaign; at ~95% uptime it finishes **overnight**. The model,
the engine, the prompt and the batch size are not the constraint — **not being interrupted is.**

**The operational rule this earns (no code):** a lane is not stopped to land a change; the change waits for the lane, or
the lane is stopped once, deliberately, with the change already written and controlled (which is what
`governance/BUG1264_READY_TO_LAND_20261114.md` and handoff §13.4 exist for). Today's 9.13 h is the measured price of the
old behaviour.

## 2. CLEARED — the lane's output is sound and its provenance is honest

- **Integrity:** 735 records; **0 clusters with more than one record**; **0 empty** `name`, `definition`, `mechanism`,
  `boundary`, `evidence_passages`, `source_cluster`, `source_segments`; definition length 188–432 chars (median 288).
- **Coverage:** the run header says 4,537 convergent / 13,368 single-source / 0 noise / 4,432 remaining after a 105-cluster
  resume, and the log counts monotonically to `[789/4432]`. Nothing is being skipped silently.
- **No error surface:** 0 `ERROR`, 0 `WARN`, 0 `retry`, 0 `timeout`, 0 `truncat`, 0 `FAIL` in 801 log lines. The single
  `429` hit is the progress counter `[429/4432]`, not a rate limit.
- **Provenance is ONE stamp across all 735 records:** schema `3.0`, `Qwen3-Coder-30B-A3B-Instruct`, taxonomy `v5.7`,
  `pipeline_commit 64c77fda`, `manifest_hash 56f3b6f4b3fbbab7`. **And the stamp is truthful about the code:** the lane's
  first record is `01:34` local, the last commit to touch `pipeline/stage2_extract.py` is `7195b150` at `01:26` local, and
  nothing has touched that file since. The running process is executing the same code HEAD carries — so BUG-1451/1452/1453
  and BUG-1444/1449/1434/1454 **are in this run**, and the mid-pass-drift worry (D-3463) does not apply to it.

## 3. REFUTED — two hypotheses I brought in, killed by the artifacts

- **"`application` is empty on every record, so the lane is dropping a schema field."** It is empty **by design**:
  `pipeline/stage2_extract.py:1068` folds `application` into `boundary`, and `pipeline/stage4_merge.py:346` states
  *"application: REQUIRED for EVERY principle — descriptive or prescriptive. NEVER null, never omit"*, with `:384` saying
  the S4 prompt *"only asks for the fields stage2 doesn't produce: application, failure_mode, …"*. Nothing is missing;
  the field is an S4 product. **No action.**
- **"`content_type` is 100% `principle` in 730 records against 8.4% non-principle in the idempotency arms — the lane is
  collapsing into the `result.get('content_type', 'principle')` default."** No: it is **population-consistent**. In the
  committed store the **convergent** population is 894 principle + 4 process_template (**99.6% principle**), while every
  other type lives in the single-source path (773 of 777 process_template, all 98 tool_instruction, all 25 growth_edge).
  The default at `:1072` is a latent risk but it is **not firing here**. **No action — but see §5.**

## 4. RECORD — the one real gap, and why it is not a bug

**S1 → S1.5 has no declared in/out accounting.** Full set reconciliation of `corpus-pass-20261112`:
S1 holds **442,840** distinct segments; S1.5 clusters cover **400,950**; singletons cover **41,889**; overlap between the
two buckets **0**; dangling ids **0**; **1 segment is in neither bucket**. The dropped segment's entire text is
`"Document Outline"` (2 words, 16 chars) — i.e. it was removed for being unusable, which is **correct behaviour**.
The defect is not the drop; it is that **nothing declared it**. A one-line reconciliation (`in`, `clustered`,
`singleton`, `dropped` with a reason histogram) written by S1.5 next to its own counts would make a 1-segment discrepancy
readable in a second instead of requiring a 1 GB stream and a script, and would catch a 10,000-segment regression.
**No bug minted:** no consumer fails today and the behaviour is right (debt rule). It is owed at the next S1.5 touch.

**Also recorded:** S2 writes **no** `checkpoint.jsonl.code_fingerprint` sidecar while S1.5 does — a concrete artifact
under **BUG-1462** (the stage fingerprint exists in `pipeline/stamp.py:267` and is unused by the manifest). Already
registered; this is its corroboration, not a new item.

## 5. WHAT THE AUDIT CHANGES IN THE PLAN — one insight that is worth more than the audit itself

**ALL NON-PRINCIPLE CONTENT LIVES IN THE SINGLE-SOURCE PATH.** Measured: convergent rows are 99.6% principle; the
process templates, process instances, tool instructions and growth edges are almost entirely single-source. Combined
with three facts already on the record — 68.0% of small convergent clusters are a passage meeting itself (BUG-289), only
~52% of clusters are cited by a committed FB at all, and the singleton path has never reached the corpus (T-384) — the
corpus's **ontological diversity** is produced by the two lanes that have not been run, not by the one that is running.

**Therefore:** lane 2 (13,368 single-source) is worth more per hour than more convergent work, and the corpus will remain
ontologically monotone (a dictionary of principles) until lane 2 and a validated lane 3 land. That is a **content**-level
consequence of a **forensic** finding, and it argues for finishing lane 1, doing the post-hoc label work, and moving to
lane 2 without buying further convergent scope.

## 6. UNBLOCKED WORK THAT IS WORTH DOING WHILE THE LANE RUNS (ranked by leverage ÷ cost, none needs the engine)

1. **Keep the lane alive** — the highest-leverage act available is not interrupting it (§1).
2. **The `convergence_basis` table** over all 4,537 convergent clusters (BUG-289's owed deliverable): deterministic,
   ~10–20 min of compute, no model, and it is the label S4/S5 will consume when D-3469 lands.
3. **The gold-frame annotation sitting** — the only instrument that converts any of the above into a number.
4. **The lane-3 sampling frame** (2,000 stratified records + prefilter verdicts): read-only, makes the window's most
   expensive step start at step one instead of step zero.
5. **Do NOT** build a learned value gate (T-382, measured at 5.7% headroom), re-partition S1.5 mid-lane (a new
   population without a frame to score it), or load any model (BUG-1181).

## 7. WHAT THIS FILE MAY NOT CLAIM

- It is not a review of the extraction **quality** of the 735 records: no gold set exists yet (T-383's frame is drawn but
  unannotated), so nothing here says whether the FBs are good, only that they are well-formed, fully stamped, unduplicated
  and consistent with their reference population.
- It does not audit S4/S5/S6 code paths, which cannot run while the lane holds the engine.
- The 17.2 s/record figure is this arm on this machine with `max_workers: 1`; it is not a property of the model.
- The duty-cycle number is one day's sample, not an average — but the 9.13 h gap is a measurement, not an inference.
