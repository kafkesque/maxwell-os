# EVIDENCE 2026-11-14 — WHERE S2'S WALL CLOCK ACTUALLY GOES, AND WHY THE FREE TIER CANNOT TAKE THE S2 SEAT

**Status:** measurement record, written while lane 1 of `corpus-pass-20261112` was LIVE (100 % engine occupancy).
Nothing in this file required a new engine call: every number below is read from artifacts already on disk
(`~/.omlx/usage.sqlite3`, `~/.omlx/logs/server.log`, the S1.5 cluster checkpoint, the run's own checkpoint).
It exists to answer four owner questions with arithmetic instead of opinion, and to correct one ranking in
`SESSION-HANDOFF-20261114-S2-LIVE-LANE.md` §4 that the same measurements contradict.

Owner questions it answers:
1. *Is the S2 convergent lane running right now?* — §1.
2. *Did we test every free-tier API, and is one of them the right model for S2?* — §3 (with the capacity arithmetic
   nobody had done), §4 (verdict).
3. *Why are we progressing so terribly slowly, and can the remainder be fast-tracked reliably?* — §2, §5.
4. *Does the conductor/paid-seat conflict still stand?* — §6 (owner word received this turn).

---

## 1. THE LANE IS LIVE (measured, not asserted)

```
pid 47498  pipeline/stage2_extract.py --only-convergent
pid 47497  scripts/s2_supervise.py --run-id corpus-pass-20261112
pid 48618  scripts/s2_advisor.py --run-id corpus-pass-20261112 --watch
progress   246 / 4,432 clusters processed · 259 records · checkpoint 3.36 MB   [2026-11-14T12:10Z]
arm        Qwen3-Coder-30B-A3B-Instruct-MLX-4bit · temp=0.0 · worker=1 · split probe OFF · hybrid gate OFF
provenance 254/254 records carry ONE pipeline_commit (64c77fda) and ONE manifest_hash (56f3b6f4b3fb) — single arm,
           taxonomy v5.7, schema 3.0, run_id corpus-pass-20261112. Verified by grouping the checkpoint.
```

Resume after the 00:58Z kill is still holding: 105 marks / 77 records matched the checkpoint exactly, and the
post-restart slice (11:05→12:10) added records with no duplicate `fb_id` and no gap in cluster ids.

---

## 2. WHERE THE TIME GOES — 80 % OF THE LANE IS DECODE, AND THE OUTPUT IS ALL PAYLOAD

Method: parse every `Chat completion:` line in `~/.omlx/logs/server.log` for 2026-11-14 (586 Qwen completions),
attribute the request wall clock, and cross-check against `~/.omlx/usage.sqlite3`'s hourly aggregates.

| quantity | measured | source |
|---|---|---|
| median prompt | **4,782 tok** (p90 5,072) | server.log, n=586 |
| median completion | **463.5 tok** | server.log |
| median request wall | **14.9 s** | server.log |
| effective decode | **26.6 tok/s** (max 38.5) | server.log |
| single-request decode on a short burst (declared) | 49.5 tok/s | `config/agent_context.yaml:839` |
| prefix-cache hit share | **88.9 %** of prompt tokens | usage.sqlite3, hour 11:00 |
| prefill time share of the hour | **20 %** (643 s of 3,218 s) | usage.sqlite3 |
| generation time share of the hour | **80 %** (2,576 s) | usage.sqlite3 |
| engine occupancy, last 2 h | **100 %** (3,814 s of 3,829 s) | server.log intervals |
| idle between requests | median 0.04 s | server.log |
| prefix-cache *reconstruct* cost | 117 ms/request (28.8 s / 247) | server.log scheduler line |

Three consequences, each falsifiable:

**(a) Prompt-side work is capped at 20 %.** Prefix cache, chunked prefill, "stable context first", golden-few-shot
trimming — every one of them addresses the smaller fifth. The remaining four-fifths is token-by-token decode of a
~463-token JSON. Any speed claim that does not name a decode-side lever is bounded at 1.25×.

**(b) The output IS the payload — there is no reasoning to strip.** The six content fields measure a median
**2,017 characters**; a **463-token completion** against that body is **4.35 characters per token**, i.e. exactly the
record plus its JSON structure and nothing else. (For scale: gpt-oss on the same kind of task spends 76 % of its output
on reasoning — `escalation_policy.yaml#thinking_off`. A reasoning span here would show as ≥ 1,500 tokens. There is none.) This is the measurement BUG-1358 needed and never had. `reasoning_off_prefix` is
OpenAI-Harmony vocabulary applied to `gpt-oss-20b`; the S2 generator is a **non-thinking Qwen3-Coder-Instruct**,
so there is no reasoning prefix in the stream at all. **BUG-1358 cannot make this lane faster, at any price.**
The handoff ranked it "HIGH — cheapest large speed win"; that ranking is wrong and is corrected in §7.

**(c) Decode at S2's real context runs at ~59 % of the declared burst rate — and the gap is CONTEXT, not contention.**
Per-hour, from the same log (`mean_tps` = tokens ÷ seconds, so it is a throughput and not a median of ratios):

| hour | requests | median prompt | mean decode | note |
|---|---|---|---|---|
| 01:00 | 111 | 4,817 tok | **32.6 tok/s** | uncontended (lane alone) |
| 11:00 | 205 | 4,844 tok | **26.3 tok/s** | contended (pytest + R5 gates + delegates) |
| 12:00 | 58 | 5,034 tok | **27.1 tok/s** | lane alone again after the verification stopped |
| declared | — | **2,616 tok** | **49.5 tok/s** | `config/agent_context.yaml:839`, a short-burst probe |

Within the 479 requests whose prompt exceeds 3,000 tokens, Pearson r(prompt, tok/s) = **−0.149**: prompt size
explains almost nothing *inside* that band, and the band itself sits ~40 % below the 2,616-token declaration. So the
honest reading is: **≈ 30 tok/s is what this model does at S2's 4.8 k shape, the 49.5 tok/s declaration was taken on a
shape S2 does not use, and that is BUG-805's thesis confirmed on real traffic.** The recoverable headroom is therefore
~1.5× (not the 1.86× a naive ratio suggests), and its recoverability is exactly what the T2 probe in §5 must decide.

**(d) The "3.5× verification tax" is QUEUEING, not slow tokens — and the distinction changes what to do about it.**
Per-token decode falls only **~15 %** under contention (32.6 → 26.3 tok/s). The 3.5× slowdown the previous handoff
recorded (19 s/cluster → 67 s/cluster) is far larger than that, so it was not the engine computing slower: it was the
lane WAITING. `scheduler.max_concurrent_requests: 6` lets verification work occupy slots ahead of a single-flight
extraction lane, and the wall clock absorbs the queue. Both facts are true and they are not the same fact; the
practical rule ("no verification beside a live lane") stands, but the reason is admission control, not arithmetic.

---

## 3. THE FREE-TIER ARITHMETIC — THE BINDING CONSTRAINT IS TOKENS PER DAY, NOT TOKENS PER SECOND

Owner question: *if a free cloud API is faster/more reliable/better, use it for S2.* Three independent gates, and the
third one ends the discussion regardless of the first two.

**Gate 1 — material (C3, `free_cloud_ladder.sovereignty_rule`).** A free tier is assumed to retain and may train on
its inputs. It may carry only non-proprietary material: **"It may NOT carry repo content, owner data, secrets, or a
full working-context dump"**, and the owner's answer to the C3 scope question ("for temporarily I approve a)") keeps
third-party book text local. S2's prompt is 4,782 tokens of third-party book passages. **Refused, whatever the score.**
D-3434 says the licence "never converts a proprietary task into a free one" — the fixture that proves a rung is
*invented*, precisely so the proof never moves a book.

**Gate 2 — evidence (D-3434).** A rung may carry only the KIND of work a recorded cell won. Today exactly one cell
exists: F0/groq `openai/gpt-oss-20b` on `substep_plan`, 12/12 @ 0.95 s vs local 11/12 @ 7.15 s, day 2026-11-11.
There is **no extraction-shaped cell for any rung**, and none is obtainable on real material under Gate 1.

**Gate 3 — capacity (new here, and decisive).** Using the declared, header-confirmed quotas:

| | number | derivation |
|---|---|---|
| lane-1 prompt tokens | **21.9 M** | 4,537 clusters × 4,834 tok (hour-11 measured mean) |
| lane-2 prompt tokens | **~27 M** | 13,368 clusters × ~2,000 tok (single-source shape) |
| whole-pass tokens (in+out) | **≈ 52 M** | + ~1.9 M completion for lane 1 |
| F0_groq_free ceiling | **600 K tok/day** | `quota.tpd: 200000` × 3 answering chat ids |
| F0 wall clock for the pass | **≈ 87 days** | 52 M ÷ 0.6 M |
| F1_nvidia_nim | undeclared TPM; **free developer credits are finite and account-scoped** | `escalation_policy.yaml` breakers |
| local (today, measured) | **≈ 85 h** | 4,186 remaining × 15.4 s + lanes 2/3 at the same rate |

**The free tier is ~25× slower in calendar time and ~1,000× worse in $/quality terms than the machine already
sitting here**, and its 8 K TPM wall would refuse every cluster whose passage set exceeds 8,000 tokens. "Free and
fast per call" and "usable for a 52 M-token corpus pass" are different claims; only the first is true.

**What the free tier IS good for, and already does:** the S2 advisor seat — a numeric-only window (~630 bytes of
counters, rates, byte deltas, exit codes, error CLASS names — never corpus text), one bounded verdict per 30 min,
capped at 48 calls/run. Latest four verdicts: HEALTHY → WATCH → WATCH → PROGRESS_ONLY. That is Gate 1-compliant,
Gate 2-proven (the same rung, the same kind of work: judgement over a small numeric window), and it costs 0.

---

## 4. THE MODEL QUESTION, ANSWERED SEPARATELY FROM THE TIER QUESTION

- **Reachability census: DONE and recorded.** F0 Groq: 3 chat ids at 3/3 tool calls (0.16 / 0.24 / 0.53 s) plus
  catalogue-wide non-chat exclusions; F1 NVIDIA: **61 chat ids probed, 8 answered**, 43 stable 404s, 4 double-timeouts,
  each with its reading; F2 Z.AI: `NO_ANSWER_EMPTY` on 1302 and 1305 → the run reported CANNOT MEASURE rather than
  two-of-three. This is a real sweep, and it is on the ladder with the reason each id sits where it does.
- **Superiority on S2's work: NOT DONE and NOT LAWFUL** (Gates 1+2). No free rung can hold the S2 extraction seat.
- **The right model for S2 is therefore a LOCAL one, and the incumbent stands.** `Qwen3-Coder-30B-A3B-Instruct-MLX-4bit`
  is not a default: D-3459 measured the alternatives and refused them (R5-family-illegal or worse κ), and its own
  ruling 4 stands — *"No model change to S2 without an S2-quality harness. Building one is a project, not a step."*
  The owner's "better classification" instinct is correct but it targets **BUG-303** (`extraction_type` over-claims
  `causal_mechanism`; `normative_heuristic` ~50 % mislabelled), which is a **relabel** problem on a field S2 writes —
  fixable without touching the generator, and gated on engine time the lane is currently using.

---

## 5. THE FAST-TRACK LEDGER — EVERY OPTION WITH ITS NUMBER AND ITS BLOCKER

| # | lever | expected saving | cost / risk | status |
|---|---|---|---|---|
| T1 | **Concurrency width 2** (batching) | **1.21× measured → ≈ 18 h of 85 h** | determinism of a temp=0 corpus is *unmeasured under batching*; D-3459 ruled width 1 pending the queued S2 determinism control | BLOCKED by measurement, not opinion |
| T2 | **Decode at real context** (≈30 → up to 49.5 tok/s) | up to **1.5× → ≈ 28 h** | needs a **prompt-length sweep** (1 k / 2.6 k / 5 k tokens, uncontended, same model) to decide whether the 40 % gap is the shape's floor or a stale declaration; only THEN do engine knobs (`burst_decode_mode`, `decode_fairness`, `chunked_prefill`) become a question | **UNMEASURED — best ratio on the board, and the probe can FAIL** |
| T3 | Trim prompt / goldens | ≤ 5 % (prompt is 20 % of the clock, and already 89 % cached) | none | not worth a sitting |
| T4 | Deterministic pre-filter for NULL/skip clusters (26.4 % of clusters produce nothing) | 12–16 h | **REFUTED by data — see §5a** | closed, do not re-propose |
| T5 | Cut lanes 2/3 scope | **≈ 63 h** (the largest lever by far) | changes the corpus's character: 88 % of the existing 7,649 FBs are single-source (6,751 of 7,649) | **OWNER DECISION**, not an engineering one |
| T6 | Serialize verification away from the live lane | removes the **3.5× queueing** tax (BUG-1181; mechanism in §2d — a 15 % per-token penalty, amplified by 6-slot admission) | none — process rule | already the standing rule; holds today (occupancy 100 %) |

**§5a — the pre-filter hypothesis, tested and killed.** The obvious optimisation was: 26.4 % of clusters return
`NULL/skip`; predict them deterministically and stop paying 15 s each. Measured on the 246 clusters processed so far,
joined to S1.5 and the S1 segment text:

```
NULL  (n=125 segments)  median 1,572 chars  p25 1,125  p75 1,773
GATED (n=7)             median 1,528 chars
OK    (n=1,225)         median 1,577 chars  p25 1,336  p75 1,733
segment count: NULL median 2 (p90 4) · OK median 2 (p90 9)
```

The skipped clusters are **byte-for-byte the same size** as the extracted ones. The decision is semantic, not
structural — no deterministic gate can take it without dropping real principles. **T4 is dead.** What survives is a
different question §6 of the handoff should carry: a convergent cluster made of two full-length passages yielding
nothing is either honestly non-extractable or a **recall loss**, and that is a quality audit (the existing review
sample, `65e808a5`, is the instrument), not a speed fix.

---

## 6. THE ONE GOVERNANCE CONFLICT — RESOLVED BY OWNER WORD THIS TURN (no ratified decision was edited)

`config/escalation_policy.yaml` records D-3284 (RATIFIED 2026-11-02): the **CONDUCTOR** seat — the long multi-step
sitting that holds the plan — is the **PAID host**, and that is the seat this session runs on. The previous handoff
named the collision between that record and the owner's "I dont want to use paid api", and refused to resolve it by
an agent's inference. **The owner has now ruled, in his own words, in this turn:**

> *"for conducting supervising for safety still can use deepseek (paid) until you ensures about it that it work
> after that can use local llm for supervising"*

Read as recorded — the owner's "no paid API" is scoped to **pipeline/server seats**; the **conductor and the safety
supervision** may stay on the paid host until a local rung is *proven* to do that job. That is **D-3284 unchanged**,
not superseded: the ratified decision is confirmed, and the free-tier rule keeps its existing and narrower job.

Three consequences, all already true in the tree, which is why no code or policy edit follows from the ruling:

1. **S2's supervisor seat is already free** (F0_groq_free, numeric-only payload) — the ruling does not move it back.
2. **The local supervision path is already measured**: R5's verifier `gpt-oss-20b-MXFP4-Q8` is the one *measured*
   gate passer (acc 0.875 / false-approve 0.0833) — so "after that we can use local for supervising" has an
   evidence row already, for the R5 class of work.
3. **A local conductor is the one thing measured to fail**: an orchestration turn routed LOCAL ran **3.81 h and
   produced 0 commits** (recorded in `escalation_policy.yaml`). The ruling's own sequencing ("until you're sure it
   works") therefore keeps the conductor paid for now, with a named exit condition rather than a date.

---

## 7. CORRECTION TO THE HANDOFF'S BACKLOG RANKING (the only thing this file overturns)

`SESSION-HANDOFF-20261114-S2-LIVE-LANE.md` §4 ranked **BUG-1358 HIGH — "cheapest large speed win"**. §2(b) above
measures that claim false for this lane: the generator emits no reasoning tokens (463-token completion = the record
body), so there is nothing for the prefix to suppress. BUG-1358 remains a real *divergence* (config declares a knob
one code path ignores) and stays OPEN at its own recorded LOW — but it must not be scheduled as a speed task.

Consequently the same handoff's owed-item order changes at its head:

```
was:  1 finish lane 1 · 2 BUG-1358 · 3 BUG-1460/1459 · 3b BUG-1461 · 4 §5 harness · 5 advisor cell · 6 t11 · 7 S4/T-111 · 8 BUG-1264
now:  1 finish lane 1 (auto) · 2 THE SPEED A/B (T2, at the lane boundary — 2 h to potentially buy 40 h) · 3 BUG-1460/1459 · 4 BUG-1461
      · 5 BUG-1358 (as a divergence, not a speed win) · 6 advisor superiority cell · 7 t11 fixture · 8 T-111 (blocks S4) · 9 BUG-1264
```

---

## 8. HOW TO RE-RUN EVERY NUMBER HERE (so this file can fail, not just be believed)

```bash
# 2. decode/prompt shape
grep -E "Chat completion: model=Qwen3-Coder" ~/.omlx/logs/server.log \
  | sed -E 's/.*, ([0-9]+) tokens in ([0-9.]+)s \(([0-9.]+) tok\/s\), prompt: ([0-9]+).*/\1 \2 \3 \4/' \
  | awk '{ct+=$1; s+=$2; pt+=$4; n++} END {print "reqs",n,"mean_pt",pt/n,"mean_ct",ct/n,"mean_s",s/n,"tok_s",ct/s}'
# 2. hourly prefill vs generation split
sqlite3 -header -column ~/.omlx/usage.sqlite3 "SELECT datetime(timestamp_hour,'unixepoch','localtime') h, requests,
  prompt_tokens, completion_tokens, cached_tokens, prefill_seconds, generation_seconds FROM model_usage_hourly
  WHERE model_id LIKE 'Qwen3-Coder%' ORDER BY timestamp_hour DESC LIMIT 6;"
# 3. capacity: tokens the pass needs vs 600 K/day  (declared quota in config/escalation_policy.yaml#F0.quota)
# 5a. NULL-vs-OK size test: join the run log's NULL/skip ids -> S1.5 checkpoint segment_ids -> S1 segment text lengths
```

**What this file does not claim.** (i) It does not claim 1.5× is recoverable — only that the gap exists (≈30 tok/s at S2's shape vs a 49.5 tok/s
declaration taken at 2.6 k prompt) and that its cause is unmeasured; T2's prompt-length sweep is the experiment that
could fail, and a failure is a RESULT: it would prove ≈30 tok/s is this shape's floor and close the question. (ii) It does not claim the 26.4 % null rate is a defect — only that
nothing *structural* predicts it and that the recall question deserves the review sample. (iii) It makes no claim
about lanes 2/3 rates beyond an estimate marked as such; their real number will be measured at launch.
