# HANDOFF — 2026-11-07 12:40 (session `20261105_1`, HEAD `7f43a8e9`)
## Session: T-358 OPTION C — THE DELEGATE SEAT, THE BOUNDED RUN, AND THE TWO OWED PREFILL RECEIPTS

---

## 1. THE ONE THING THE NEXT SESSION MUST NOT RE-DERIVE: WHICH PROVIDER TO USE

**STAY ON `custom_deepseek` (deepseek-v4-flash). Do NOT switch the sitting to `maxwell_omlx`.**

T-358 option C declared the **DELEGATE** seat paid. It did **not** touch the **CONDUCTOR** seat, and the two are
deliberately separate objects (D-3284/D-3285: *which model holds which seat* vs *which instrument a call goes to*).
A **LOCAL conductor is a FAULT**, not a saving: `config/escalation_policy.yaml#role_assignment.seat_invariants`
declares `local_may_host_a_session: false` and S2 fails a hosting seat whose link resolves LOCAL. Switching this
sitting to `maxwell_omlx` would breach a ratified law, not optimise a bill.

**THE MEASURED REASON, ON THIS MACHINE.** 27 conductor sessions have run on `maxwell_omlx`: **every one ≤ 3 minutes**
(largest 0.05 h), 9.5 M input / 219 k output in total, $0.00. The one *real* sitting ever hosted locally spent
**3.81 h of engine wall clock over 245 completions to produce 0 commits**, with a **34,282-token** mandatory input =
**52.3 %** of a 65,536 window on top of a **13,961-token** fixed overhead → **19 compactions, 12 of them in a
92-minute loop that advanced nothing** (D-3284 §1/§2a, BUG-1179). Per token, the local host compacts **2.5× more
often** than the paid one: 34 compactions over 0.94 M input = **36.2 per M** vs 1,384 over 93.92 M = **14.7 per M**.

**WHAT A LOCAL SITTING *IS* GOOD FOR** — and it is used this way every day: bounded one-shot work (probes,
classifications, reviews, prefill A/Bs, the R5 gate). Those cost $0 and take seconds. The failure is not the model;
it is making a model with a 2.5× compaction rate hold a multi-hour plan.

**DO YOU HAVE TO START A NEW SESSION? YES — for one reason only.** Harness fact (MEASURED, BUG-873): **a config
write is not live until a new session starts.** The `context_limit: 262144` declarations you made (manual task A)
are read at session birth, so *this* session still compacts at the old trigger — proved by the ledger: three
compactions fired AFTER the edit (10:49:24, 11:08:39, 11:32:50). A new session moves the trigger from
`0.8 × 52,428 = 41,942` to `0.8 × 225,000 = 180,000` — **4.3× fewer compactions** for the same work.

---

## 2. FIRST ACTION IN THE NEW SESSION (2 minutes, no ambiguity)

```bash
cd "/Users/barn/Library/CloudStorage/Dropbox/claude projects/maxwell os 2.0"

# 1. the parity reading — this is the whole point of the new session
python3 scripts/agent_context_probe.py
echo "rc=$?"
```

**Expected:** `rc=0`, and every model line reads `ok  served=262144  declared=262144`.

**If it differs — the probe names the model, so paste it back:**
- `verdict=truncation_risk` → the server serves LESS than declared (a real parity fault).
- `verdict=wasted_window` → declared is LESS than served (a needlessly small wall).
- `verdict=alias` → the declared id resolves to a different model on the wire.
- `rc=1` → a declared fault exists; the probe prints which one. **Do not "fix" it by editing the declaration
  downward** — that is exactly what D-3369 forbids (a declaration may never be smaller than the window it serves;
  affordability is a ROUTING predicate, never a smaller wall).

```bash
# 2. the only other reading worth taking at birth
python3 scripts/run_ladder.py --receipt-check    # rc 0 pass | rc 1 known reds printed | rc 2 UNKNOWN
python3 scripts/bug_status.py                     # expect 302 open / 870 closed / 2 held, DIVERGENT 0
```

---

## 3. STATE AT HANDOFF

| Item | Value |
|---|---|
| **HEAD** | `7f43a8e9` — 19 files, +653/−52, landed through all six commit-boundary rails **and the R5 deep review** |
| **Decisions** | **1,466** (D-3370 minted this session, census stamp `45fc8180e34eb96a`) |
| **Bugs** | **1,174** — 302 open / **870 closed** / 2 held, **DIVERGENT 0** |
| **Tasks** | 175 rows — **99 done**, 75 open, 1 rule row |
| **Full ladder** | 223 declaring lines / 874 s → **1 fault, now cleared** (`check_commit_frontier`: "this commit does not exist yet") |
| **Tree** | clean (`git status --porcelain` → 0) |
| **Cloud balance** | **$6.78**, recorded 2026-11-07T10:15Z (staleness ~2.5 h at handoff; the 12 h ceiling is the one gate that goes UNVERIFIED silently — BUG-1208) |
| **Residency** | 11 extensions resident, 5 stdio tool schemas = 3,309 B ≈ **827 tok/request** (was 7,909 on 2026-10-17) |

---

## 4. WHAT CHANGED THIS SESSION (all of it committed)

### 4.1 T-358 / D-3370 — the delegate is now the SECOND HOSTING SEAT, and what is bounded is the RUN

Your word: *"T-358 yes option C seems the most reasonable."* Implemented as four limbs, **with no new consumer edge
anywhere** (that was the design constraint — T-358 exists to end undeclared tiers, so a second reader of a file
would have been a new one):

1. **SEAT** — `config/escalation_policy.yaml`: `role: delegate`, `hosts_a_session: true`, `proprietary: true`,
   **PAID-only** link (`custom_deepseek`); `hosting_seats: [conductor, delegate]`. `route_seat.py --check` now
   reads **7/8** seats (was 6/7) with `delegate PAID:custom_deepseek ... executable`, rc 0. The eighth is the
   **pre-existing** `long_context` gap — neither created nor claimed here.
2. **BOUND** — `config/agent_surface.yaml#logging.per_run_cost_ceiling_usd: 0.10` USD, measured from the 10 paid
   delegated runs (0.0016…0.0519, mean 0.02954, total 0.2954). `delegate_journal.py start` **refuses** above it,
   resolves an **absent** value **to** the ceiling (so no existing caller breaks and no run is unbounded), and
   refuses zero and non-numbers.
3. **COVERAGE (BUG-1331)** — `delegate_journal.py coverage` joins the harness session store to the journal on the
   **child session id carried by an `end` row** (the harness assigns the id at birth, so `start` cannot carry it).
   The **15** past unjournaled acts (10 PAID / 0.2954 USD; 5 local) are declared **shrink-only legacy debt by id**;
   a **16th** is a fault on the day it is born. `rc 2 CANNOT MEASURE` is real: store absent, or `scan_depth` (300)
   no longer reaching the epoch — the reader refuses to report a clean sheet over rows it never looked at.
   Wired at `justfile:84` and declared `tri_state` in `config/rail_registry.yaml` beside `status`.
4. **NO FUTURE TAX** — the economy's monthly ceiling stayed in `delegation_economy.yaml` and its declared
   **single-consumer** edge was **not** widened; the run contract went where `delegate_journal.py` is already the
   only reader. This refusal is recorded in D-3370 among four others.

**A SLIP THE RAIL CAUGHT, AND THE POINT IS THAT IT CAUGHT IT.** The first written account said **14** unjournaled
sessions (10 paid / 4 local). `coverage` examined **15** and matched 15. I had folded the one *journaled* child
(`20261102_3`) into the boundary. The prose was repaired to the reading (D-3273), never the reading to the prose.
Same-day, second occurrence of the same discipline: the register's status rule reads `##` **headers**, not bold
text, so the first closure block left BUG-1331 reading OPEN (`DIVERGENT 1`) until a proper header event was
appended — now recorded in the log itself so the next writer does not repeat it.

### 4.2 BUG-1330's two owed receipts — CLOSED, both $0, local, off-ladder

| model | cold | warm | cached | speedup | verdict |
|---|---|---|---|---|---|
| Qwen3.6-35B-A3B-6bit | 116.9 s · 280 tok/s | **8.0 s** · 213 tok/s | 24,576 | **14.61×** | proven (bar 5.0×) |
| Qwen3.8-27B-MTP4 | 562.7 s · 47.6 tok/s | **41.1 s** · 40.7 tok/s | 24,576 | **13.69×** | proven (bar 5.0×) |

All four 262,144 declarations now rest on an A/B **of themselves** rather than on a family inference.

**ONE READING MOVED, AND IT IS THE REASON THE OLD CAP WAS WRONG.** The `1.42×` that justified capping the DENSE
family was taken on a **2,619-token** prompt (2,612 cached). The **same family**, on a **26,243-token** prompt,
reuses at **13.69×**. So the ratio is bounded by **cache size, not by the model** — a second, independent reason
D-3369 retires D-3115 STEP B's cap (the first was that the cap was read off the dense family and applied to two A3B
arms that measure 14.61×).

### 4.3 topics/llm-tools — swept, classified, added to the feed WITH ITS OWN LIMIT DECLARED

`api.github.com/search/repositories?q=topic:llm-tools` reports **total_count = 5,891**. The topic **page** shows
20 — 0.34 %. So D-3161's "mine a topic EXHAUSTIVELY" is **not satisfiable here by browsing**, and `feed.opml` now
carries the **ranked query** with `SAMPLE ONLY` in the title and the impossibility stated in its description.

**THE FINDING WORTH KEEPING** (and it is negative, which is why it is worth keeping): the topic's flagship cost tool
(`open-compress/claw-compactor`, MIT, 2,004★, last push **2026-04-01**) compresses **prompt bytes** — but **98.2 % of
this OS's input tokens are already CACHE READS** (session `20261105_1`: 546.3 M input, 98.2 % cached), so it attacks
the **cheapest line in the bill**. The expensive lines are **OUTPUT** and **COMPACTION** (4 compactions = 0.1069 USD
of 0.4425 USD on 2026-11-07 = **24 % of the day**). A prompt-side compressor cannot shrink either.

**THE ONE ITEM WORTH WATCHING:** `Ataraxy-Labs/weave` (Apache-2.0, Rust, 1,351★, pushed **today**) — an entity-level
git merge driver for "false conflicts git invents when independent agents edit the same file". **REFERENCE, not
adopted**, for three reasons: it puts a Rust + tree-sitter toolchain **in the commit path** (C27); "~95 %" is a
vendor claim until a device-matched receipt exists (D-3161); and **this OS prevents the conflict rather than
resolving it** — a delegate declares `may_write` before it runs and `delegate_journal.py` already **REFUSES** a
claim another open run holds, by equality or containment. Weave is *resolution*; we do *prevention*.
All 20 items classified in `governance/NOT-YET-EVALUATED-RESEARCH.md` (D-3038), including the 14 refusals.

### 4.4 Where this OS is measurably AHEAD (from the sweep, not from opinion)

1. **It measures its own bill at instrument grade** — 98.2 % cache reads is a reading no comparable project publishes.
2. **It gates BEFORE the spend** — declared `may_write` claims, refused overlap, a cost ceiling refused at `start`.
   The tooling in this topic gates *after*, in traces.
3. **It records every refusal with its reason** (D-3038) — 14 refusals from one sweep, none re-proposable from memory.
4. **It distinguishes "not measured" from "zero"** (D-2957/D-3273) — the failure mode that makes competitor
   benchmarks unreadable.

---

## 5. OPEN, IN CONSEQUENTIAL ORDER (highest leverage first)

1. **VERIFY THE PARITY CHANGE ACTUALLY MOVED THE TRIGGER** — the new session, §2 above. This is a **reading, not a
   build**, and it decides whether item 5 is needed at all. Prediction: compactions fall from **1.1 % of calls**
   (4/366 today) to **≤0.3 %**.
2. **T-116** — the only real retrieval IMPROVEMENT instrument left (harder/adversarial queries + a POOLED candidate
   list). The current ruler is `by_construction` 1.0 (D-2991), so it is a regression guard, not an improvement one.
3. **T-128** row lifecycle → **T-148/T-147** (`temp/mut_recompute.py` archive; store census wiring) → **T-316** →
   **T-325** → **T-188**, then the **parallel-debug harness (T-140/T-143/T-155)**. From the llm-tools sweep, the one
   *principle* worth importing there is **replay** (`deer-flow/llm-space`): the journals record *what*, not a
   re-runnable *how*.
4. **Ladder noise still to triage (all OWED, none fatal):** `yaml-guard: 793 scanned | owed 4`; `store-columns: debt
   7 of ceiling 7`; `owner-marks: sheet 0/80, ledger 0/59`; `harness-contract`; `owner-owed 16/19 script writers call
   the guard, shrink-only ceiling is 3`; and the **CODE-CENSUS-MOVED** rows (D-2649/BUG-533: re-record with
   `--record` when the move is intended — they moved because this session added a script).
5. **ONLY IF ITEM 1 FAILS:** implement *"the DISPLAY may shrink; the RECEIPT may not"* as a rule **with a reader** —
   a bounded preview mode for `run_ladder` that POINTS at the full bytes on disk. It is stated in the research
   register and enforced nowhere; it is the only lever that attacks **compaction**, which was **24 % of today's
   spend**. **Do not build it before the reading** — the parity fix may already have removed the need, and building
   first would be the over-engineering this OS keeps refusing.
6. **PRE-EXISTING, untouched, not caused here:** 6 done task rows carry no closure receipt (T-104, T-139, T-183,
   T-186, T-199, T-317). T-127 siblings remain blocked-by-design on instruments that do not exist (no
   `emit_metric` producer) — declaring those rails today would go RED.

---

## 6. MANUAL TASKS (owner-lane, both short)

**A. Start a new session on `custom_deepseek`** (this is the whole of §2's precondition). *Why:* the 262,144
declarations are read at birth; *this* session keeps the old 41,942 trigger. *Check:* the probe prints
`ok served=262144 declared=262144` for all four models.

**B. Whenever the session idles > 12 h:**
```bash
cd "/Users/barn/Library/CloudStorage/Dropbox/claude projects/maxwell os 2.0"
python3 scripts/cloud_balance.py --record      # writes a fresh balance reading
python3 scripts/cloud_balance.py --check       # expect: staleness < 12 h, VERIFIED
```
*Why:* this is the **only** gate that goes UNVERIFIED while every other instrument reads green (BUG-1208). It was
86.4 h stale when this session began. *If it differs:* `--check` naming `UNVERIFIED` means the reading is older than
the declared ceiling — `--record` is the only remedy; never lower the ceiling.

---

## 7. ROLLBACK (every artefact this session touched, reversible from its own block)

```bash
# the delegate seat + hosting_seats
git revert 7f43a8e9                    # the whole act, one commit, rails re-run on the revert
# the journal's cost bound, if the ceiling is ever judged wrong
git checkout 7f43a8e9^ -- scripts/delegate_journal.py
# the 262,144 declarations (owner's own edit, backed up)
cp ~/.config/goose/custom_providers/maxwell_omlx.json.bak-20261107 ~/.config/goose/custom_providers/maxwell_omlx.json
# the extension residency flips (T-357, earlier same day)
cp ~/.config/goose/config.yaml.bak-20261107-T357 ~/.config/goose/config.yaml
```

---

## 8. READ THESE FIRST WHEN RESUMING

| file | why |
|---|---|
| `config/escalation_policy.yaml#role_assignment.seats` | the seat table — now **7 seats**, `delegate` is the second hosting one |
| `config/agent_surface.yaml#logging` | the run contract: budget, ceiling, `coverage` epoch + the 15 legacy ids |
| `config/task_register.yaml` (T-358) | the closure receipt with every measurement in it |
| `config/decisions.yaml` (D-3370) | the ruling, its four refusals, and what is explicitly NOT claimed |
| `governance/buglog.md` (BUG-1330, BUG-1331) | the two closures and the two arithmetic corrections |
| `governance/NOT-YET-EVALUATED-RESEARCH.md` (last section) | the 20-item llm-tools classification |
