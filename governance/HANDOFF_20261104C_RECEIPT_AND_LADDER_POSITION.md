# HANDOFF — 2026-11-04 (third sitting) — THE RECEIPT THAT COULD NOT READ ITSELF, AND WHERE MAXWELL SITS ON THE AGENT LADDER

**USER-RULES: unchanged and NOT re-worded here** (owner's standing block: senior RAG/system/ontological lens; clear
MANUAL instructions; Maxwell's ambition and drift/slop-proof priorities; delegate to local models but audit for
drift; forensic audit before any serious implementation; sync governance dependencies; never stop the sequence until
human-in-the-loop; end with the next critical steps in consequential order). Nothing in this sitting amended them.

**Tree state:** clean at the last commit of this sitting (see `git log`); registers **1412 decisions / 1101 bugs
(297 open) / 71 open tasks**, DIVERGENT 0; gov_sync 4 faces equal; `just health-boot` **rc=0**; whole-set scan
**green 711.0 s, 0 faults** on a clean tree.

---

## §1 — WHAT WAS FIXED, AND WHY IT WAS THE HIGHEST-LEVERAGE THING

**BUG-1257 (was HIGH, now FIXED, receipt in the register).** A green whole-set scan could never be read as a verdict
about its own commit. Measured twice before the fix (730.2 s and 721.2 s, both `worst rc=0`, 0 faults): `--receipt-check`
answered rc=2 both times — `1 TRACKED file(s) differed from <HEAD> when it ENDED (governance/MUTATION_JOURNAL.jsonl)`
— because the ladder's own `--selftest` lines exercise governed writers and EVERY governed write appends a receipt
row through `write_guard`. The journal is dirtied **by construction**, so the refusal's remedy ("re-measure on a
clean tree") was **unachievable**, and `just health-boot` failed on a clean tree. UNKNOWN at session start is the one
state a sitting may not begin in.

**D-3315 — the fix.** `config/rail_registry.yaml#ladder_receipt.by_products` declares the ONE file, and the receipt
carries its own `pre/post sha256_16`, so the difference is **accounted, not excused** (D-3273). Properties that make
it safe: the declaration is the ONE home (no exemption list inside the comparison function); digests are taken
**before the first rail** (a close-time digest would report `pre == post` about every by-product); `by_products`
defaults to **EMPTY = the old strict rule**, so the stored pre-fix receipt still answers rc=2; no glob, no directory,
no untracked path (D-3191); controls 50 → **53**, including a **negative** control that a by-product does not launder
an undeclared tracked change.

**Proof (this is the leg to trust, not the prose):**

```
ladder scan: opened at head bfef9a49 with 0 tracked change(s) and 0 untracked file(s)
ladder scan: power assertion HELD (caffeinate -dimsu -w 93594)
ok ladder scan: 218 line(s) RUN, 0 fault(s), 711.0s
--receipt-check -> rc=0, message names: 1 declared by-product(s) changed
   (governance/MUTATION_JOURNAL.jsonl a8c97f5cd0db5a87->b63fd2f51ec6e438)
just health-boot -> rc=0        pgrep -fl caffeinate -> (none)
```

**D-3316 — where Maxwell sits on the agent ladder** (see `governance/NOT-YET-EVALUATED-RESEARCH.md`, R-22…R-27).
Stays at **pairs**, with the pair separated by **MODEL FAMILY** (R5), not persona. **Fan-out is licensed ONLY over
independent verification work.** Personas / long-lived peer leads / open-ended swarms over coupled work are
**refused as policy** on the source's own measured collapse. **No model may ever shrink WHICH rails run** (cost is
dialled by EFFORT — R5 width, concurrency, retries — never coverage). It adopts the harness-assumption rule and
files **BUG-1258**.

**BUG-1258 (MED, OPEN)** — a rail that exists because a model could not do something has **no declared referent and
no re-test**. The source sentence that produced it: *"every component in a harness encodes an assumption about what
the model can't do on its own … those assumptions can quickly go stale."* Remedy shape is in the entry; the
**mechanism is deliberately not built** (a schema key with no consumer is not a rule, BUG-548).

---

## §2 — THE MARKET RESEARCH, CONDENSED (full text in the research register)

Owner asked for the video (`yrRpnx_iugY`, OpenAI "What Comes After Loops" via that video) **and** `tester-army/e2e`,
plus the fields they name. What was actually READ is recorded there, including what was **NOT** read (the DevDay talk
and Anthropic's "Patterns and Problems" post are known only through the video — every figure is CLAIMED, none is a
receipt here).

- **The one decisive datum:** parallel fan-out found **21 vulnerabilities / 6.5 M tokens**; a coordinating swarm
  found **266 / 27 M** — 4.1× tokens for **12.7× findings**. Coordination pays in proportion to **INDEPENDENCE**.
  The mirror image: 50 Minecraft agents and a 15–20 persona factory both built bureaucracy and **stagnated**.
  ⇒ Maxwell's core loop is maximally **tangled** (shared append-only registers) = the failing shape; Maxwell's
  **verification surface** (218 rails, 135 subjects, ~300 open bugs) is the winning shape.
- **e2e's record-and-replay** ("an agent step that a later assertion verifies records its actions, and the next run
  replays them with no model calls until the app changes") = **a verified act should be replayed, not re-derived**.
  Maxwell already does this in the decision register / ladder receipt / calibration receipts. **No new surface** —
  the invalidation mechanic already exists at `scripts/check_seat_claim.py` (`chip`/`ram_gb`/`engine_version` CLAIM
  vs DERIVED). A future decision resting on a measurement should **cite that rail**, not restate a trigger in prose.
- **e2e's `decisionFilter()`** = test-impact analysis with its safety rails spelled out ("tests the model can't
  judge RUN"; "when every call fails, run every test"; **never** on `pull_request_target` because "a fork's diff
  could talk the model into leaving tests out"). ⇒ adopted as the **coverage-vs-effort boundary** above.
- **e2e's decision-model executor** ("It never writes free text … the runner still authorizes every action") is the
  constrained-decoding shape that R-14/Flint needed and MLX/OMLX lacks a grammar path for. Residue, cheap: any
  generation step emitting a structured verdict emits a **choice over declared names**.

**Not taken, recorded so it is not re-proposed:** persona org charts; a second test stack (TS/Node + hosted browsers
+ telemetry — C3, D2010's class); free-text verdicts; "models got better, delete the verifier" as a default.

---

## §3 — THE OTHER OWNER QUESTIONS, ANSWERED

**"Should I update oMLX 0.7.4.dev1?"** — **NO, and there is nothing to prepare** (D-3314, minted in the previous
sitting and unchanged). This host runs **0.7.3** (CFBundleVersion 3574, ONE bundle); upstream's own banner says the
dev release is not for use; every headline gain is quoted on hardware this host does not have (M3 Ultra/M5, a second
Mac) or for models it does not serve; and every calibration receipt is **keyed to `engine_version`**, so a bump makes
all six roles UNCALIBRATED until re-measured (at 0.7.3rc1 that cost 15 fresh receipts for +2.4/−3.7/−3.3 % decode).
D-3314 carries a **three-part trigger** that reverses the verdict and a **six-step reversible** procedure. Do not
re-argue from scratch (BUG-1256's whole point).

**"Make fucking sure the computer doesn't log out while the process is running."** — Implemented as a **guarantee,
not a habit** (D-3313): every scan through `scripts/run_ladder.py` holds `caffeinate -dimsu -w <its own pid>`, flags
DECLARED at `config/rail_registry.yaml#keep_awake`. Expiry is the scan's **own pid**, not a `finally`, because a
killed process tree does not run its cleanup and a leaked assertion pins the display awake all day. Proven again this
sitting (`power assertion HELD (caffeinate -dimsu -w 93594)` … `pgrep` empty afterwards).

---

## §4 — HIDDEN CONFLICTS AND FUTURE TAX FOUND THIS SITTING

1. **`governance/MUTATION_JOURNAL.jsonl` had NO owning capability** while EVERY governed write appends to it — the
   ledger that records the integrity of all four governance faces was itself unrouted, so a defect in it could only
   be expressed as routing debt. Now owned by `governance_faces` **with** its writer (`scripts/lib/write_guard.py`).
2. **The route-graph debt sits exactly at its shrink-only ceiling (60/60).** The next unrouted open bug reds the
   ladder. Worse: a `unrouted:` disposition for an item that later CLOSES becomes fault **(v) STALE** — so the
   disposition must be removed when the bug closes. **This is why BUG-1257 was routed, not dispositioned.** Trap
   recorded so nobody "fixes" the next one by dispositioning.
3. **A filed severity can never be revised in place** (BUG-429/D-2642): `bug_status.py` reads the FIRST status
   heading, so BUG-1257's escalation lived in an addendum and its closure is a **new appended heading** (the LAST
   one wins — `REOPEN` cannot un-close a `CLOSED`).
4. **The harness may execute one non-idempotent command TWICE inside a single call** (paid for twice now). Every
   ledger append / mint / dispose in this sitting ran behind `O_CREAT|O_EXCL` **plus a re-read of the effect under
   the lock**. Any future agent that appends without that guard will duplicate a block, and BUG-570's rail will
   refuse the whole ladder.
5. **`bash: just: command not found` inside a pre-commit hook pass** (seen in the previous sitting): the hook does
   not pin PATH, so a hook pass could silently skip rails. **Not yet a bug entry — this is a latent false-green.**
6. **R5 width degrades to 1 when the host is under the declared 8.0 GB floor** (BUG-1251's instrument, working).
   Width is not free, and BUG-1254 measured that width 2 cost **2 of 5** verdicts at the same budget.
7. **Any FUTURE tracked file that a rail's selftest rewrites will red the scan again.** That is deliberate: the
   declaration costs one measured sentence, and a silent widening would be worse (D-3315 clause 4).

---

## §5 — MANUAL, OWNER-ONLY (no repo code can do these)

1. **Auto-logout is a macOS setting.** `sudo defaults write /Library/Preferences/com.apple.loginwindow AutoLogOut -int 0`
   (revert: `sudo defaults delete /Library/Preferences/com.apple.loginwindow AutoLogOut`); System Settings → Lock
   Screen → "Require password after screen saver begins" → **Never**; → Energy → "Prevent automatic sleeping when
   display is off" → **on**.
2. **Do not run a 12-minute scan with the lid closed.** That is a hardware suspend no assertion can hold.
3. **Any long run that does NOT go through the ladder** (a bench, a calibration, a pipeline batch) must be prefixed
   `caffeinate -dimsu <command>` at the call site.
4. **Shell facts for this box:** repo root is
   `/Users/barn/Library/CloudStorage/Dropbox/claude projects/maxwell os 2.0`; git dir is **external**
   (`/Users/barn/maxwell_os_gitdirs/maxwell_os_2_0.git`); `export PATH="/opt/homebrew/bin:/Users/barn/miniforge3/bin:$PATH"`
   for `just`/`ruff`; the pinned interpreter is `$(bash scripts/resolve_python.sh | tail -1)` (bare `python3` has no
   PyYAML); **`timeout` does not exist on macOS**; tool calls cap at 300 s, so long gates run under `nohup … &` and
   are polled with `sleep`.

---

## §6 — NEXT CRITICAL STEPS, IN CONSEQUENTIAL ORDER

1. **DECLARE THE SITTING CLASS** (BUG-1174 follow-through / BUG-222 residue). This is the highest-leverage remaining
   step and it is **four ordered edits**: (a) `agent/session_seed.yaml#sitting.{class, declared_at}`; (b) make
   `--class` **OPTIONAL** in `scripts/session_birth_preflight.py`, reading the seed and recording the **source**
   (`argument` | `seed`), refusing any class outside `task_class_routing`'s 11 declared names; (c) the ladder line
   becomes `just birth-preflight` with **no argument** (justfile 317–318 currently hardcodes `class="orchestration"`);
   (d) a decision + the BUG-222 status event. Evidence can only come from the **NEXT** session born under the
   declaration — the subject is already in the past — and it must **not** be a ladder line that guesses the class
   (D-3283/BUG-1136). **Standing proposal, unanswered by the owner:** declare `orchestration` (the conductor seat,
   which `role_assignment.seat_invariants` says must **not** be hosted locally, while this sitting is born on
   `custom_deepseek` — the BUG-222 shape). Proceed with it and record the disagreement unless told otherwise.
2. **Close the pre-commit `just` PATH hole** (§4.5): file it and pin PATH in the hook, or declare why the hook may
   run without it. A hook that can silently skip rails is a false-green generator.
3. **D-3310's owed reading**: a cold/warm-balanced repeat of the R5 review over the real corpus (~10 min). It is the
   reading that decides the BUG-1254 width remedy **and** it is now the natural FIRST declared capability assumption
   under BUG-1258.
4. **BUG-1258's first mechanism step**: declare the assumption on ONE rail (start with the R5 width claim), re-test
   it, write the three-way verdict (STILL ABSENT / NO LONGER ABSENT / CANNOT DECIDE). Do not build the schema key
   before a rail needs it.
5. **Fan-out over independent verification work** — only against a measured baseline (one rail family, one
   bug-bash, same tokens). The 12.7×/4.1× ratio is CLAIMED on a vendor's unreleased models and is **not** a budget
   (D-3273).
6. **Cheap, unblocks an audit**: BUG-1246's measurement leg — does a `--no-session --no-profile` door child write a
   `usage_ledger` row? Measure before building.
7. **BUG-1248 / BUG-1251** (both LOW, both about ONE declared home for memory floors / the concurrency instrument).
8. **D-3314 trigger watch** (do not re-argue): revisit oMLX when a release note touches MXFP4/oQ4e decode, 4-bit
   single-shot first-request latency, or the M1 prefill route; when 0.7.4 ships a fix for a defect actually hit; or
   when a second Mac is planned.

---

## §7 — COMMITS THIS SITTING

`bfef9a49` D-3315 + D-3316 (the by-products declaration + the ladder position, research R-22…R-27, MUTATION_JOURNAL
route gap closed), then the registers' own commits for BUG-1257's closure and the face re-cut. `git log --oneline -6`
is the authority; every register face was re-derived from the register, not hand-edited.
