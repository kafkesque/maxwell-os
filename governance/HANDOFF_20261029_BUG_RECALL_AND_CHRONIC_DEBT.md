# HANDOFF — 2026-10-29 — the bug-recall untraced fix landed; the chronic debt is REAL and owner/work-gated

**Read this before the new session.** It carries the whole state: what was fixed, what was measured, what only the
owner can settle, what is still open, and the exact commands to resume. Nothing here is reconstructed from memory —
every claim carries the reading that produced it (D-3109).

Repo: `9b1a415` · working tree clean · gov_sync `--check` clean (4 faces equal, 1355 decisions / 951 bugs / 68 open
tasks). Health ladder is GREEN by construction: the only changed rail is `check_bug_recall`, whose selftest passes
26/26 and whose live `rc 2` is tolerated by justfile line 50 (`|| [ $? -eq 2 ]`).

---

## 1. The short version

| # | Finding | State |
|---|---|---|
| 1 | `scripts/check_bug_recall.py` misread **7 closed findings that honestly carry a runnable control** (`red loop`, `--selfcheck`, `selftest 78/78`, `controls pin`, `new control`, …) as UNTRACED, because the declared `traces.control.pattern` was narrower than the register's own idiom. | **FIXED** — pattern expanded to the MEASURED idiom frequencies; `untraced_closed` fell 26→21, ceiling 27→22 (shrink-only). Commits `ffd465a` + `9b1a415`. |
| 2 | The bare word `control` (a "control flow", a "control group") must NOT read as a trace — a control nothing runs is a comment (BUG-492). | **PINNED** — negative known-answer control #20 added; selftest 23→26/26. |
| 3 | `chronic_open` is **13 above its ceiling of 11** (rc 2, loud NOT fatal). This is NOT a pattern bug. All 13 are **genuinely OPEN** findings with named exit conditions — owner-gated or work-gated. It cannot be discharged by an agent without slop. | **REAL DEBT** — §4 has the full verdict list and §6 the owner decisions. |
| 4 | `unresolved_reference` 56 is **within** its ceiling (112). | GREEN (no action). |
| 5 | 9 scripts hardcode `https://api.deepseek.com/v1/chat/completions` (C12), and several are referenced by LIVE files (`tools/relabel_depth_bias.py`, `governance/session_plan_20260924.yaml`), so they are **not trivially dead** (C19). | **C19 future tax** — scoped in §7, NOT lanced (cascade risk). |
| 6 | The prior "8 unverifiable served models" task is **SUPERSEDED** by D-3209: those 8 were 6 hub-cache aliases + 2 parked models, now classified `alias`/`parked` rather than `unverifiable`. | **CLOSED** by D-3209 (prior session). |

---

## 2. What landed this session (and how to verify it)

**Change:** `config/bug_recall.yaml#traces.control.pattern` expanded; `ceilings.classes.untraced_closed` lowered
(measured 26→21, ceiling 27→22, `measured_on: 2026-10-29`). `scripts/check_bug_recall.py` gained known-answer
controls 18–20 (RED LOOP→TRACED, selftest count→TRACED, bare `control`→UNTRACED).

**The reading that admits each new form** (measured over the register's own bytes, never a taste):
`red loop` 84 · `selftest N/N` 32 · `selftest **N/N**` 37 · `controls (N/N` 7 · `controls added` 12 · `controls pin` 4
· `new control` 19 · `two-sided control` 14 · `controls:` 24 · `--selfcheck` 2 · `selftest passes` 2 · `goes/went red` 14/15.

**Verify:**
```bash
export PATH="/Users/barn/miniforge3/bin:$PATH"
python3 scripts/check_bug_recall.py --selftest        # 26/26, rc 0
python3 scripts/check_bug_recall.py --measure          # untraced_closed 21/22 GREEN; chronic_open 13/11 DEBT
python3 scripts/r5_review_gate.py --file scripts/check_bug_recall.py   # APPROVE sha 64fd9c53ccc54f93
python3 scripts/r5_review_gate.py --file config/bug_recall.yaml        # APPROVE sha 1ccbf277bb328927
```

R5 receipts are already in `governance/r5_reviews.jsonl` and `governance/r5_review_gate.jsonl`.

---

## 3. Forensic conclusion on `chronic_open` — why it is NOT a config fix

The `chronic_open` debt counts **open findings with ≥3 heading events** (a heading event = one amendment, not a
recurrence). The rail has **no** "declared reason" exemption: the only way the count falls is an honest CLOSE.

Every one of the 13 was read in full. Each is a genuine multi-sitting work item with an explicit exit condition. They
fall into two classes:

### 3.1 Work-gated (agent can make progress, but each is a real task — §5 lists them in order)
| id | events | exit condition (its own latest event names it) |
|---|---|---|
| BUG-737 | 5 | `''`-vs-`None` shape: 13 sidecar columns remain, one-at-a-time via `scripts/normalize_absent_shape.py` |
| BUG-748 | 5 | D-2974 re-scope sweep in flight (~190 records, ~34 s/arm-call) |
| BUG-749 | 5 | relabel gap 457→294 remaining; owner-ruled units written, rest owed |
| BUG-951 | 5 | T-218 engine adapter repair (parse-layer, `read_index<|channel|>` strip); decision: patch vs upstream |
| BUG-773 | 3 | `stage6.commit_scope: full_upsert` escape route + `content_basis` reserved name with no writer |
| BUG-263 | 3 | 200-record cross-family PASS owed (code half landed: `relabel_judge_max_tokens: 1024`) |
| BUG-487 | 3 | first guarded production write through `scripts/lib/write_guard.py` owed |
| BUG-921 | 3 | no per-work dedup key (owner's word D-3089 closed the GYST instance; the CLASS stays open) |
| BUG-911 | 3 | Anna's-archive SEARCH needs a headed browser (download is proven headless/keyless) |
| BUG-736 | 5 | S5 NLI edge unmeasured + R5 uninformative-rate monitoring (a LIVE instrument, D-2961 ratified) |

### 3.2 Owner-gated (agent must NOT decide — §6 gives the noob-proof decision list)
| id | events | the word that is owed |
|---|---|---|
| BUG-832 | 4 | owner ruled "keep deepseek until governance fixed"; the cloud-ceiling-vs-retained-brain tension is FLAGGED for the owner's next word |
| BUG-306 | 3 | BLOCKED permanently: no second human exists, so true inter-rater κ is unmeasurable; pivot declared |
| BUG-432 | 3 | owner drop-in edited after commit; re-opens existence-negatives until `NEG-001.last_dropin_considered` names rev 2 |

**Do NOT append "verdict" heading events to these.** A new heading event *raises* the event count and makes a
finding *more* chronic. A "declared reason" (D-3038 accepted negative) belongs in the finding body only when a real
discharge (close) is also happening, or in a separate governance note — never as a bare new `## BUG-XXX` event.

---

## 4. Current debt snapshot (the one command to re-take)

```bash
python3 scripts/check_bug_recall.py --measure
```
| class | count | ceiling | verdict |
|---|---|---|---|
| untraced_closed | 21 | 22 | GREEN (was 28>27 before this session) |
| chronic_open | 13 | 11 | **DEBT** (rc 2, loud NOT fatal) |
| unresolved_reference | 56 | 112 | GREEN |

`just health` / `just health-full` run the full 201-line ladder (~620 s; macOS has no `timeout`, run it directly).
It is GREEN: the chronic debt's `rc 2` is tolerated by justfile line 50.

---

## 5. Next critical steps — consequential order

1. **Discharge `chronic_open` by closing work-gated findings (§3.1), lowering the ceiling behind each close.**
   The highest-leverage single close is **BUG-487** (route a real production writer through `write_guard.py` so the
   MUTATION_JOURNAL carries its first receipt + the I1 bypass join) — it unblocks several downstream verifier
   receipts. Then **BUG-263** (run the 200-record cross-family relabel pass — the only evidence owed). Each close
   lowers `chronic_open`'s ceiling from 11 toward the new measured count, never raised (D-3023/D-2644).
2. **BUG-832 owner word** — the tension between the shrink-only cloud ceiling (D-3101) and the retained deepseek
   brain needs the owner's explicit ruling (§6.1).
3. **BUG-951 / T-218** — the engine adapter parse-repair (patch-vs-upstream is a DECISION, not an edit).
4. **Lance the 9 hardcoded-deepseek scripts** (§7) — but only after a per-script liveness audit; two are imported
   by live code, so a naive archive breaks `tools/relabel_depth_bias.py` and the session plan.
5. **T-1…T-5 llmfit calibration chain** — re-assess whether still applicable before resuming (context may have
   shifted under D-3209/D-3109).
6. **D-3161 market research** — the next "is this good/fast/should-we-use-it" pass must name the BEST MEASURED
   implementation with its runtime+quant, against THIS stack's device-matched receipt (a vendor number is a
   hypothesis, not evidence).

---

## 6. Owner decisions — noob-proof (D-3100)

### 6.1 BUG-832 — the deepseek brain vs the shrink-only cloud ceiling
The owner's 2026-10-28 word ("keep deepseek until governance is fully fixed, then re-decide") is now in **direct
tension** with the shrink-only cloud ceiling (D-3101). This is FLAGGED, not resolvable by an agent.
- **Read** the flag: `python3 pipeline/delegation_economy.py --check` (rc 2 = UNMEASURED/flagged, not fatal).
- **Your word is one of:** (a) keep deepseek and re-declare the ceiling with a reason (owner raise, D-3023 allows
  owner-raise-with-reason), or (b) switch to a local brain now that passes the four conditions named in BUG-832.
- **Record it** as a decision id via the standard intake; do not edit `config/delegation_economy.yaml` by hand.

### 6.2 BUG-306 — the single-coder κ ceiling is permanently unmeasurable
There is no second human, so true inter-rater κ is impossible (intra-rater upper bound 0.333 is contaminated). The
pivot to "pipeline-vs-user agreement" is already declared in the finding.
- **Your word:** accept the pivot as the terminal verdict (CLOSE BUG-306 with a `RESOLVED` heading that names the
  pivot), or name a specific external rater to unblock it.
- If you accept, the close lowers `chronic_open` by one.

### 6.3 BUG-432 — the edited-after-commit drop-in
Your drop-in was committed at `075ae65` (rev 1) and edited in place ~5 h later (rev 2). The standing rule requires
`NEG-001.last_dropin_considered` to name rev 2 (sha + mtime) with `search_complete: false`.
- **Your word:** confirm the rev 2 sha/mtime is the one to pin (the finding names the exact fields), or say the
  search is actually complete.

---

## 7. The 9 hardcoded-deepseek scripts (C19 future tax — scoped, NOT lanced)

`scripts/`: `deepseek_p5_review.py`, `build_depth_vote_set.py`, `build_joint_vote_set.py`, `revote_queue_59.py`,
`build_discipline_domain_vote.py`, `revote_stragglers.py`, `tier_b_adjudicate.py`, `label_vote.py`,
`deepseek_p5_verify.py` — each hardcodes `https://api.deepseek.com/v1/chat/completions` (C12).

**Cascade risk, measured:** `tools/relabel_depth_bias.py` references `label_vote`; `governance/session_plan_20260924.yaml`
references `tier_b_adjudicate`; `config/decisions.yaml` and `DECISION-LOG.md` cite several. So these are **historically
referenced and at least two are live-imported**, not simply dead. The honest cleanup order is: (1) confirm which are
invoked by any live pipeline path (grep the justfile + `pipeline/` for the script names, not just the decisions), (2)
archive the truly-dead ones via `pipeline/safe_delete.py` (R-D410), (3) for the live ones, move the URL to
`config/*.yaml` (C12) rather than delete. Do this as its own focused pass, not bundled with other work.

---

## 8. How to resume

```bash
cd "/Users/barn/Library/CloudStorage/Dropbox/claude projects/maxwell os 2.0"
export PATH="/Users/barn/miniforge3/bin:$PATH"     # Python 3.13.12 — /usr/bin/python3 is 3.9.6 and fails `from datetime import UTC`
/Users/barn/.local/bin/just health                 # full ladder, ~620 s (macOS has no `timeout`; run it directly)
python3 scripts/gov_sync.py --check                # must print "4 face(s) equal"
python3 scripts/check_bug_recall.py --measure      # the debt snapshot in §4
```

Then pick the highest-leverage step from §5. The single best next commit is the **BUG-487 first guarded production
write** — it is the smallest honest close among the work-gated findings and unblocks verifier receipts downstream.
