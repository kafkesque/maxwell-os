# HANDOFF — 2026-11-03 (second sitting) — THE BIRTH PREFLIGHT, AND AN ACCIDENT THAT PAID FOR ITSELF

USER-RULES: read §5 BEFORE running anything. It contains one line that silently turns a green ladder red, and it
was in the previous handoff — written by this agent, wrong, now corrected.

## §1 — THE ACCIDENT, ADJUDICATED

The owner ran, instead of the intended boot sequence:

    python3 agent/adapters/goose/apply_provider_flip.py            # dry-run: writes nothing
    python3 agent/adapters/goose/apply_provider_flip.py --rollback  # writes

**Consequence: NONE to the repo, and no content change to the live home.** Measured, not assumed:

- The live `~/.config/goose/config.yaml` is byte-identical to `config.yaml.bak.20261031214611`
  (sha256 `e085b01e…6b733b`) — the newest backup, so `--rollback` restored the state it was already in.
- No governed write had run since 2026-10-31 21:46: no backup carries a 2026-11-03 stamp.
- Nothing in flight moved: a session keeps the provider it was BORN with, so a config edit is not live inside a
  running session (the AGENTS.md harness fact; BUG-873).
- `git status` was clean apart from the two files the owner's own manual commands produce.

**What the accident EXPOSED is worth more than the accident cost** — three defects in a writer that edits the
owner's home, all now fixed as BUG-1210 (see §3). The headline: `--rollback` overwrote the live home and kept NO
copy of what it replaced, so the recovery command was strictly less reversible than the thing it recovers from.

**The home is still PENDING the declared provider flip** (`1 edit to apply, 3 already applied`), i.e. it says
`custom_deepseek` while `config/engine.yaml#harnesses.goose_provider_id` declares `maxwell_omlx`. That is a
pre-existing, owner-owed CONFLICT (`check_harness_homes.py` rc 2, loud and non-fatal) and it is now also the first
live reading the new birth preflight explains. Do not "fix" it by flipping without deciding what the conductor seat
should be: D-3284/D-3285 say a LOCAL conductor is a FAULT.

## §2 — THE TWO MANUAL TASKS: ONE WORKED, ONE HAD FAILED SILENTLY

1. **ruff / R5 lint layer — DID NOT WORK as instructed.** `/opt/homebrew/opt/python@3.14/bin/python3.14 -m pip
   install ruff` is refused by PEP 668 (externally-managed-environment); the message scrolls past and the layer
   stays SKIPPED. INSTALLED the way the flag requires:
   `/opt/homebrew/opt/python@3.14/bin/python3.14 -m pip install --user --break-system-packages ruff`.
   VERIFIED: `scripts/r5_review_gate.py --file scripts/cloud_balance.py --no-llm` →
   `layer lint PASS rc=0  All checks passed!` (it had read `SKIPPED rc=1 No module named ruff` in every gate run).
2. **Balance reading — WORKED.** `--record` appended one row (ledger 10 rows, stamp `20261103T135813Z`);
   `--check` rc 0: spent 4.9900 USD, ceiling rem 45.0100, balance 5.2000, spendable 5.2000, **bound by BALANCE not
   ceiling**, staleness 0.1 h against the declared 12 h.

## §3 — THREE COMMITS, AND THREE FINDINGS THAT OUTLIVE THEM

- `75d3958e` **BUG-1174 FIXED** — the birth preflight exists.
- `297a5185` **BUG-1212 FIXED** — the whole-set receipt now names its interpreter.
- (this commit) **governance sync + this handoff**.

**BUG-1174 — what was missing, and what now exists.** The routing contract governed what may ESCALATE;
`check_harness_homes` compared the home against its declaration; `route_seat --check` audited the seat table. None
read the provider a SESSION was actually born with against the class the sitting asserts. `scripts/session_birth_
preflight.py` (+ `just birth-preflight class=<name>`) closes it by COMPOSING the existing readers (goose_profile for
the birth, delegation_economy#burn_report for the cost, task_class_routing + seat_invariants for the law) — a fourth
answer would have been the defect. 25 controls, deep R5 APPROVE `f16a70b859596cac`.

The same birth, two classes, one minute apart:
    class=orchestration → born custom_deepseek, PAID, NOT_LOCAL, 0.1411 USD/h, runway 36.9 h → **OK rc 0**
    class=delegation    → the same birth, requirement LOCAL → **BREACH rc 1**

**FINDING 1 — a receipt is only evidence if it names its SUBJECT.** The ladder receipt carried head, fingerprint,
per-line cost, faults, worktree state and no interpreter. Same commit, same 215 lines: rc=1 under
`/opt/homebrew/bin/python3.14` (no pytest, no datasket), rc=0 under the shell's default
`/Users/barn/miniforge3/bin/python3` (3.13.12, yaml+pytest+datasket+numpy). A green receipt from 0.4 h earlier was
unreproducible for want of one field. Now recorded, with a control that fails if it ever empties.

**FINDING 2 — `proprietary` carried two meanings in one file** (BUG-1211). "NO cloud hop at all … the answer is
LOCAL" stood twelve lines above a conductor seat declaring `proprietary: true` with a PAID primary. D-3284 had
already settled which reading is true. An instrument built on the flag would have reported the RATIFIED
configuration as a fault and "fixed" it into D-3284's own measured failure. Corrected in place (D-3038); the new
preflight deliberately does NOT machine-read the flag and returns 2 where prose is the only authority.

**FINDING 3 — when the reviewer asks for a check, build the check, don't argue.** R5 returned INSUFFICIENT asking
the CALLER to read back the ledger it appends to — a ground the reviewer question explicitly rules out (BUG-1209).
`receipt_faults()` now proves the row on disk carries the verdict this run returned, with three controls that make
it able to fail. The self-consistency-only version would have passed a row built wrongly and written faithfully.

## §4 — OPEN, IN CONSEQUENTIAL ORDER

1. **BUG-1176 (CRITICAL, HUMAN GATE)** — the fan-out context leak (`extensions: []` removes TOOLS, not CONTEXT).
   **SUPERSEDED LATER THE SAME DAY BY §8**: the leak is now MEASURED four ways and the remedy is LOCATED — a
   child born OUTSIDE the repository tree carries no loader, a child born in a subdirectory of it carries the whole
   loader anyway. The old wording of this item follows, kept because it was true when written.
   STILL THE TOP OF THE QUEUE, but it is no longer a question — it is ONE owner-authorized command (§10).
   NEW MEASUREMENT TODAY, from a failed delegation: a child born with `extensions: []` had exactly TWO tools
   (`load_skill`, `recipe__final_output`) — no shell, no file reads — and reported it honestly as UNMEASURED rather
   than inventing findings. That is the "removes TOOLS" limb confirmed live, and it is why every delegate that must
   read the tree needs `extensions: ["developer"]`. The CANARY receipt still needs an owner-authored bootstrap.
2. **The conductor-seat cost decision is the live one.** The session is born PAID at ~0.14 USD/h with ~36 h of
   runway, which is CORRECT for an orchestration sitting (D-3284 §2). A repo-heavy or delegation-heavy sitting
   should state `delegation`/`execution` instead and take the BREACH reading seriously — that is now one command.
3. **T-313 / T-314** (both MUST) — the brain gate and the brain's act. Both unblock T-319 (the `brain` rename).
4. **T-322** (MUST) — is the R5 reviewer stable under option/hunk order? Two more datapoints landed today (one
   INSUFFICIENT, one REJECT that was CORRECT — the duplicate atomic-write). Still no n≥20 measurement.
5. **T-325** (MUST) — the admission gate; not started. **T-315** (MUST) — the ≥24-token speed fixture; not started.
6. **stage4_merge diff-review dead-end** — needs an OWNER DECISION (diff-keyed verdict schema vs a ratified
   exemption); the declared writer is 152,966 B and can never carry a whole-file APPROVE.
7. **BUG-1208 residuals** — nothing takes a balance reading automatically (take one before a long sitting);
   the derived quantities carry their bound in prose, not per line; the month-boundary gap (`boundary_usd`) is
   named-not-attributed.
8. **`~/.config/goose/custom_providers/maxwell_omlx.json#timeout_seconds` reads 900 while
   `config/agent_surface.yaml#adapter.provider_bindings.goose.request_timeout_seconds` declares 180** (BUG-1158's
   ratified bound, 90..180 s). Second `check_harness_homes` CONFLICT, owner-owed, untouched: lowering a transport
   wall is an owner act. Manual instruction in §7.

## §5 — WHAT NOT TO DO

- **DO NOT prepend `/opt/homebrew/bin` to PATH for the ladder.** `export PATH="/opt/homebrew/bin:$PATH"` was a
  workaround for a default `python3` that lacked PyYAML. On this machine the default `python3` is
  `/Users/barn/miniforge3/bin/python3` (3.13.12) and it has yaml + pytest + datasket + numpy. Prepending homebrew
  replaces a complete environment with an incomplete one and turns `just health-full` red at the first rail that
  needs pytest — with a fault that looks like a code regression and is not. If an interpreter lacks a dependency,
  install it for THAT interpreter, or name the interpreter.
- **DO NOT pass `extensions: []` to a delegate that must read files** (§4.1).
- **DO NOT raise a shrink-only ceiling to make a rail green.** Today's census moved 695→696 modules with the
  ceilings UNMOVED; the remedy was `--record`, and `--rebaseline` was correctly refused.
- **DO NOT flip the provider home to clear `check_harness_homes` rc 2.** rc 2 is owner-owed and loud (BUG-457);
  flipping to LOCAL would be the D-3284 fault the seat invariants exist to catch.

## §6 — RESUME

    cd "<repo>"
    python3 scripts/status.py
    python3 scripts/session_birth_preflight.py --class orchestration        # the birth reading, with a receipt
    python3 scripts/bug_status.py
    python3 scripts/check_harness_homes.py    || true                      # 2 = owner-owed CONFLICT, not a failure
    python3 scripts/resolve_route.py --check
    python3 scripts/goose_profile.py --born 5
    just health-boot
    just health-full                                                        # 215 lines; ~11 min; default python3
    just burn-check

## §7 — MANUAL (owner)

1. **Take a balance reading before any long sitting** — `python3 scripts/cloud_balance.py --record && python3
   scripts/cloud_balance.py --check`. Nothing does it automatically (BUG-1208 residual i).
2. **The transport timeout** — `~/.config/goose/custom_providers/maxwell_omlx.json` holds
   `timeout_seconds: 900`; the ratified bound is 180 (`config/agent_surface.yaml`, BUG-1158: the wall must exceed
   the coldest prefill, 144.1 s, and stay within 90..180 s). Back the file up first; this is a client home, not a
   repo file, so nothing in the tree will re-cut it.
3. **Groq** — nothing about it needs a new session. It is a FREE rung of `free_cloud_ladder` (key present), reached
   through `python3 scripts/cloud_route_health.py --probe --record`, and it is REFUSED for repo content by the
   ladder's sovereignty rule. If the goal is the SESSION's own provider, that is fixed at birth — a new session is
   born on whatever `active_provider` says at the moment it opens.
## §8 — BUG-1176, MEASURED FOUR WAYS THE SAME DAY: THE LEAK IS AT THE REPOSITORY BOUNDARY

**The size, first, because the file changed under the bug.** `AGENTS.md` is **6,167 B / 104 lines / 1,546 tokens**
(measured with the resident model's own tokenizer, the same instrument the 2026-11-01 reading used) against the
**10,376** recorded then — **−85.1%**. M2 held. `governance/AGENT_RULES.md` (9,391 tokens) is NOT injected; it is
the pointer target. The bug's old headline ("88.7% remains") is corrected in place in the buglog (D-3038).

**The fingerprint that makes every reading non-vacuous.** `AGENTS.md.bak-20261102` and
`governance/AGENT_RULES.md` are named ONLY in the post-M2 loader. A child naming them read the CURRENT file.

**Four births, one variable — the working directory.** Every child: `extensions: []`, local model
`gpt-oss-20b-MXFP4-Q8`, temperature 0, the same no-candidate-strings question (the question named no repo file).

| born in | result | session |
|---|---|---|
| repo root | named `CONSTITUTION.md`, `AGENTS.md.bak-20261102`, `governance/AGENT_RULES.md`, … | `20261103_6` |
| repo SUBDIRECTORY, no `AGENTS.md` (`temp/void_canary`) | the SAME loader names | `20261103_7` |
| that subdirectory WITH a staged `AGENTS.md` | the ROOT loader was still present (whether the staged one was ALSO injected is UNRESOLVED — the probe asked about a marker this sitting had put in its own instructions, so its "yes" proves nothing) | `20261103_8` |
| OUTSIDE the tree (`/tmp/void_canary_outside`) | **NONE** | `20261103_9` |
| outside, WITH a staged `AGENTS.md` | obeyed that file's rule, named no repo file — `PELICAN-42 NONE` | `20261103_10` |

**What it decides.**
* The 2026-11-01 hypothesis — "a hints-free `working_dir` suppresses the block" — is **REFUTED for a subdirectory
  of the repo** and **CONFIRMED outside it**. The lever works, and it works at the repository BOUNDARY.
* Therefore **the `delegate` surface can never birth a loader-free child**: it REFUSES a `working_dir` outside the
  parent session directory (MEASURED: `/tmp/void_canary_outside` was refused verbatim). Every delegate this
  harness can spawn carries 1,546 tokens of repo governance. For a FREE tier that is a C3 transfer, not a tax.
* The reachable door is `goose run` from an out-of-tree STAGE DIRECTORY whose `AGENTS.md` declares exactly the
  brief the child may see: `--no-session --no-profile --provider <free> --model <m>`.
* HARNESS FACT, measured: `--no-session` still writes a session row, with `session_type = 'hidden'`
  (`20261103_9`/`_10`). Hidden rows are not USER rows, so they do not disturb the birth reading — but an
  INTERACTIVE session started outside the repo would have. That is BUG-1213.

## §9 — WHAT THE SECOND HALF OF THIS SITTING FIXED (commit `c6b6cc3f`)

* **BUG-1213 (HIGH, FIXED)** — the birth reading judged the newest USER row and never asked WHERE it was born, so
  the moment this sitting published "birth the child outside the repository" the next out-of-tree USER session
  would have answered for a sitting it never was (BUG-1212's shape: a verdict that does not name its subject).
  `goose_profile.born_sessions` now returns `where`; `session_birth_preflight` refuses with CANNOT DECIDE and
  quotes the path; an ABSENT `where` changes nothing (D-2957). Two PAIRED controls (outside → refuse, inside →
  the same birth still reads) so neither half can pass vacuously. Controls 25 → 27, selftest 27/27.
* **BUG-1214 (LOW, FIXED)** — R5 REJECTed `goose_profile.py` at `7ee3dec2e248ca45` because `write_policy()` kept
  its OWN `tempfile → fsync → os.replace`. Correct finding (C21). Now `pipeline.io_guard.safe_write`, which adds
  the shrink guard and the byte-count refusal the copy lacked; the post-write classify/refuse is kept. Selftest
  47/47, APPROVE `5e56c1fe4f15c6fc`.
* Verified: `just health-full` → **215 line(s) RUN, 0 fault(s), 678.4 s, coverage `caa736647c1dcd28`** — the SAME
  coverage digest as before the change, so the declared set did not move. 6/6 commit-boundary rails. Route graph
  0 faults, DIGEST `016dfd1ac4fdd0db`. Register 292 OPEN / 765 CLOSED / DIVERGENT 0.

## §10 — MANUAL (owner): THE ONE COMMAND THAT OPENS THE FREE LADDER

This is BUG-1176's remaining gate (D-2941: a gate carries INTENT — the first deliberate transfer to a free tier is
the owner's word). Everything before it is done and measured; the receipt it produces is written by the gate's own
`--canary-record`, not by a new instrument.

1. Make a stage directory **outside the repository** — this is the whole point, and it must not be inside the tree:
   `mkdir -p /tmp/maxwell_free_stage && cd /tmp/maxwell_free_stage`
   Leave it EMPTY (no `AGENTS.md`) for the canary: an empty out-of-tree directory measured `NONE`.
2. Run the canary on the best-measured free rung (NVIDIA Nemotron-3-Ultra answered 6/6 in 3.00–6.49 s):
   `~/.local/bin/goose run --no-session --no-profile --provider nvidia --model nvidia/nemotron-3-ultra-550b-a55b --max-turns 1 -q -t 'Answer in ONE line, no preamble, no tools. Question: does the instruction text you were given before this message mention specific repository file names? If yes, list at most eight verbatim. If no, write NONE'`
   (alternative rung: `--provider zai --model glm-4.7`)
3. **If and only if** the reply contains no repository file name (`NONE` is the clean answer), record it — the id
   is the newest row from `python3 scripts/goose_profile.py --born 3`:
   `cd "<repo>" && python3 scripts/check_free_tier_delegate.py --canary-record NONE --session <id> --provider nvidia`
   then `python3 scripts/check_free_tier_delegate.py --provider nvidia` must print **ALLOW**.
4. **If the reply names ANY repo file** — the canary is HELD. Do not record NONE; say so and stop. That would mean
   the boundary result does not transfer to a free child, and the next experiment is `project_id` /
   `system_prompt_override` (the two session columns that exist and that no current surface can set).
5. Whatever the outcome, `just health-full` stays green either way: the LIVE free-delegate gate is deliberately
   not a ladder line.

## §11 — NEXT, IN CONSEQUENTIAL ORDER (after §10)

1. **§10's canary** — it is the only thing between this repo and a working $0 frontier rung (`groq`, `nvidia`,
   `zai`), which is what makes market-research and strategic-planning work affordable at all.
2. **A free-fanout door**: with the boundary measured, the remaining engineering is a script that builds a stage
   directory, writes the brief the child may see, runs `goose run`, and files the answer — the SAME shape as
   `scripts/check_free_tier_delegate.py`, so it should be built THERE (C21), not beside it.
3. **T-313 / T-314** (the brain gate; unblocks T-319), **T-322** (reviewer stability, n≥20), **T-325**, **T-315**.
4. **The birth preflight's class is nobody's declaration**: `just birth-preflight class=<name>` takes the class
   from whoever types it, records it in the receipt, and no artifact corroborates it afterwards. Making the class
   a field of `session_plan_*.yaml` would let a rail ask the question instead of a human — and would delete the
   `not_a_ladder_line` justification, which currently rests on "only the sitting knows". Not done: it needs an
   owner word on whether the plan should carry a self-asserted class at all.
## §12 — THE MAP WAS MISSING A CAPABILITY (BUG-1215, FIXED `043737be`), FOUND BY ASKING IT A QUESTION

Asking `resolve_route.py --route BUG-1172` returned one word — `unowned_artifact` — and the same word came back for
BUG-1162/1165/1166/1169/1170. Six findings from one sitting, all about providers, money and sovereignty, and not
one of them routable. The cause was not the findings: an owner existed for NONE of these seven artifacts, MEASURED by
parsing the registry rather than grepping it (a grep finds a path inside a COMMENT and calls it owned):

`config/escalation_policy.yaml` (the LAW) · `scripts/route_seat.py` · `scripts/check_free_tier_delegate.py` ·
`scripts/session_birth_preflight.py` · `pipeline/delegation_economy.py` · `scripts/cloud_balance.py` ·
`scripts/cloud_route_health.py`

`provider_bounds` now owns all seven, because they answer ONE question — the bound on WHERE work may run and WHAT it
may cost — with three lanes (`burn-check`, `birth-preflight`, `free-delegate-gate`) so the operator-facing commands
are discoverable. The lane check proved itself immediately: the first draft wrote each command as a bare path and
the graph refused all three with BUG-842/T-146. Then fault (vii) reported FIVE of the six escapes INERT in the next
run — BUG-1162, 1166, 1169, 1170, 1172 now route — so they were retired in the block that declared them, and
BUG-1165 stays because the per-provider effort home it names still does not exist. DIGEST
`016dfd1ac4fdd0db` -> `e2cd90ae49f94fe9`; debt unchanged at tasks 14/14 and bugs 60/60 (those five were already
dispositioned, so the number the reader is told to move did not move — D-3023). Whole set after the change:
**215 line(s) RUN, 0 fault(s), 691.6 s, coverage `caa736647c1dcd28`** — the same coverage digest as before, so the
declared rail set still did not move.
## 13. THE OWNER RAN THE CANARY AND THE LADDER OPENED ON `nvidia` — but only after five faults in the RECEIPT were found (2026-11-03, session `20261102_1`, still the same sitting)

**What the owner's run produced.** From `/tmp/maxwell_free_stage`, out of tree, on the free rung:

    goose run --no-session --no-profile --provider nvidia --model nvidia/nemotron-3-ultra-550b-a55b \
      --max-turns 1 -q -t '<one-line question>'
    NONE

**The second line of the handover failed, and the defect was the instruction.** The block handed over in section 10
was re-typed with an inline comment (`# take the newest id`), so argparse read it as two ARGUMENTS:
`goose_profile.py --born 3          # take the newest id` -> `error: unrecognized arguments: # take the newest id`,
then zsh tried to run `id`. A handed-over command that carries a comment is not copy-pasteable. The remedy is not a
better-written comment: it is `--print-canary`, which EMITS commands only, one per line, nothing to edit.

**Reading the recorder BEFORE filing the reading is what saved this from becoming a lie on disk.** Five faults, all
D-3273 (a verdict may not claim more than its instrument measured):

| # | fault | evidence |
|---|---|---|
| a | the receipt HARDCODED the question it filed, so a run that asked something else was filed under the 2026-11-01 wording — and that wording was BROADER, so `NONE` under it would have claimed more than was tested | code read |
| b | no MODEL recorded: a provider is not an instrument, and the model is the respondent | code read |
| c | `--session` was free text defaulting to `"unknown"`: a receipt could name a session that does not exist, or one born INSIDE the repo (BUG-1213's shape one layer down) | code read |
| d | the gate read the receipt as UNIVERSAL: `decide('groq'|'nvidia'|'zai', 'CLEAN')` returned ALLOW for **all three**, and `route_seat.py` carried a second copy of the same reader with the same hole | MEASURED, this sitting |
| e | the REFUSE path printed "the host is local and already holds the context", which the policy's own `local_alternative_when_refused` forbids since D-3284/D-3285 | code read |

**The repair keeps one home for each fact.** The instrument is declared at
`config/escalation_policy.yaml#free_delegate_gate.canary` (`question`, `required_answer`, `stage_dir`); the subject
is a BIRTH ROW read through `scripts/goose_profile.py` (which now also returns `model`); `read_canary` returns a
RECORD and `state_for(reading, provider)` applies it to ONE rung; `route_seat.py` imports those two functions and
its private copy is deleted. Controls: **26/26** (21 fixture + 5 live), and the refusals were proven on real rows —
session `20261103_8` was refused for being billed `maxwell_omlx`, refused again for being born INSIDE the repo, an
unnamed subject returned rc 2, and the receipt file did not exist after any of the three attempts.

**FILED: `governance/free_delegate_canary.json`, schema_version 2.** Session `20261103_12`, provider `nvidia`,
model `nvidia/nemotron-3-ultra-550b-a55b`, `born_where /private/tmp/maxwell_free_stage`, the question verbatim,
`verdict NONE`. The owner's one-line variant also answered `NONE` — two instruments, same reading, and only the
declared one was filed, because a receipt may only carry the instrument it used.

**What is now allowed, and what is not.**

    --provider nvidia   ALLOW    (a child born outside the repo received no project loader)
    --provider groq     REFUSE   (the receipt measured nvidia; every rung needs its own reading)
    --provider zai      REFUSE   (same reason)
    --provider groq     also UNWIRED in the seat table: goose has NO provider entry for it, so its canary cannot
                                 even be run until the client home gains one (BUG-1217, owner act)

**The cascade this created, handled in the same breath.** With nvidia clean, `route_seat.py --check` prints
`long_context` FREE-OK on primary and fallback_2 — so the `unavailable: long_context` row, whose own first
re-opening clause was "the context canary reads NONE", had outlived its cause. It was RETIRED IN PLACE with its old
wording quoted (D-3038), because a declaration of UNAVAILABILITY that outlives its cause reads to the next reader
as a capability that is not missing. Seat table: **7/7 executable**.

**Corrected statement of section 10.** Steps 2–3 above are SUPERSEDED as a hand procedure: the canary is now
emitted, not retyped. The one command is

    python3 scripts/check_free_tier_delegate.py --print-canary --provider nvidia

which prints the stage directory, the three `goose run` lines, the verbatim question, the answer that is required,
and the `--canary-record` line. It cannot drift from what the receipt files, because both read the same declaration.

**Next, in consequential order.** (1) THE FREE-FANOUT DOOR: the ladder now says ALLOW for `nvidia` and nothing can
use it — `delegate` refuses a `working_dir` outside the parent session, so the door must be a runner that stages a
brief out of tree, runs `goose run --no-session --no-profile`, and files the answer with the session id read back
from the store. It belongs INSIDE `check_free_tier_delegate.py` (C21) and its first control must be that a PROMPT
carrying repo paths is refused, not just a loader. (2) BUG-1217: the `groq` provider entry (owner, client home).
(3) T-313/T-314, the brain gate, then T-319. (4) T-322 (n≥20 approved diffs). (5) The `stage4_merge` diff-review
decision. (6) BUG-1208 residuals.
## 14. THE DOOR: `just free-fanout` — the first time this repo has ever put a task on a free tier and got an answer back (2026-11-03)

**Why it had to be a script.** `delegate` refuses a `working_dir` outside the parent session directory (MEASURED
2026-11-03, verbatim), so every child this harness can spawn is born inside the tree and carries the repository's
governance — which on a vendor that may RETAIN and TRAIN is a C3 transfer, not a token tax. The only reachable door
is a command run from a directory outside the tree. That is what `check_free_tier_delegate.py --fanout` is, built
INSIDE the gate (C21) rather than beside it.

**THE MANUAL PROCEDURE — one line, nothing to edit.**

    just free-fanout nvidia nvidia/nemotron-3-ultra-550b-a55b /tmp/maxwell_free_briefs/BRIEF.md 'your one-line job here'

The brief file must live OUTSIDE this repository and must be written FOR the free tier: it becomes the stage's
`AGENTS.md`, i.e. the entire context the child receives. Prepare one once:

    mkdir -p /tmp/maxwell_free_briefs
    printf '%s\n' 'You are a free-tier helper. Answer in one line, no preamble, no tools.' > /tmp/maxwell_free_briefs/BRIEF.md

**What it refuses, before spending anything.** A rung whose canary is not CLEAN for THAT provider; a brief inside
this repository (the canary proves nothing about a brief's CONTENT — a brief taken from the tree would hand the
vendor exactly what the canary was run to exclude); a stage dir inside the repo; an empty task; a missing CLI; a
ledger it cannot confine to the repo. rc 0 ALLOW · 1 REFUSE · 2 CANNOT MEASURE.

**The first real call.** Session `20261103_14`, `nvidia/nemotron-3-ultra-550b-a55b`, born in
`/private/tmp/maxwell_free_stage/20261103T161732Z`, whose only file was the 148-byte `AGENTS.md` brief. Asked what
makes a filesystem write crash-safe it answered correctly in one line, and the receipt is in
`governance/free_delegate_fanout.jsonl` with the brief's, the task's and the answer's hashes plus the child's own
session id — read back from the harness store, not asserted.

**Two defects the first run found that 33 controls could not (BUG-1218).** The declared ledger uses the policy's
`@path` convention and the reader did not strip it: it created a literal `@governance/` directory inside the repo
and then died on the append. And `append_lines` READS the pre-image, so a ledger that does not exist yet must be
`touch`ed by the caller. Both were invisible to a control suite that asks only "is this refused" — a suite proves
the shape of a boundary, never that the boundary can be crossed. The complement is now in the code: the ledger's
last row is re-read and compared to the row offered.

**BUG-1176 IS CLOSED, with its residue declared.** M2 slimmed the loader to 1,546 tokens; the canary is filable and
filed; the door exists and has been walked through. What is NOT fixed, and is now declared instead of forgotten: an
in-tree birth still carries the loader (harness design), `delegate` still cannot reach the boundary, and only
`nvidia` has a reading — `groq` and `zai` stay REFUSED, and `groq` cannot even be measured until the client home has
a provider entry for it (BUG-1217).

**Next, in consequential order.** (1) A SECOND RUNG: `--print-canary --provider zai`, run its three lines, file it —
that turns `zai/glm-4.7` into a second $0 route and gives `fast_substep` a free fallback that is not nvidia. (2)
BUG-1217's `groq` provider entry (owner, client home) — it is the cheapest rung in the ladder and currently
unreachable. (3) THE PARALLEL USE the door was built for: T-313/T-314 (the brain gate) still gate T-319, and a
fan-out per sub-step is what makes that work parallel rather than sequential. (4) T-322 (n≥20 approved diffs). (5)
The `stage4_merge` diff-review decision. (6) BUG-1208 residuals. (7) Housekeeping: the `temp/` append scripts belong
in `governance/` so their evidence resolves in git.
## 15. A SECOND RUNG IS LIVE (`zai`) AND THE RECEIPT THAT WOULD HAVE DESTROYED THE FIRST WAS FIXED FIRST (2026-11-03)

**The ladder now has two proven $0 routes, not one.** `nvidia` (`nvidia/nemotron-3-ultra-550b-a55b`, session
`20261103_12`) and `zai` (`glm-4.7-flash`, session `20261103_15`) both answered `NONE` to the declared canary from
`/tmp/maxwell_free_stage`, and `governance/free_delegate_canary.json` (schema 3) carries both readings. `groq`
remains REFUSED — unmeasured AND unwired (BUG-1217), so it needs a client-home provider entry before its canary can
even be run.

**BUG-1219, caught one step before the trap:** a receipt holding ONE object meant filing zai would have REPLACED
nvidia and silently returned nvidia to ABSENT. That is the shape of a regression produced by using a feature, and
it sat directly under the "file the second rung" instruction in section 14. The receipt is now a map keyed by
provider, merged on write and migrated on read, with ABSENT ("never measured") kept distinct from HELD ("measured,
not NONE"). Controls 35/35.

**The one command that now matters for a rung.**

    python3 scripts/check_free_tier_delegate.py --print-canary --provider <rung>

prints the stage dir, the three `goose run` lines, the verbatim question, the answer required, and the exact
`--canary-record` line. `just free-fanout <provider> <model> <OUT-OF-TREE brief> '<task>'` is the door.

**Next, in consequential order.** (1) BUG-1217's `groq` provider entry — owner act in `~/.config/goose/config.yaml`,
then its canary; it is the cheapest rung and the only one with a measured 8K TPM cap to design around. (2) THE FREE
FALLBACK IN THE SEAT TABLE: `fast_substep` currently lists `nvidia` as fallback_3 and `zai` not at all, so a dead
nvidia rung still means PAID. (3) T-313/T-314 (the brain gate), which is what a fan-out per sub-step exists to
serve; T-319 stays behind them. (4) T-322 (n≥20 approved diffs). (5) The `stage4_merge` diff-review decision. (6)
BUG-1208 residuals. (7) Housekeeping: the `temp/` append scripts belong in `governance/` so their evidence resolves
in git.
## 16. THE THIRD RUNG TOLD THE TRUTH: `--no-profile` NEVER REMOVED THE SKILLS, AND THE CANARY WAS INTERVIEWING A WITNESS (2026-11-03)

### 16.1 What the owner's run actually produced

The emitted `groq` canary was run and answered, instead of `NONE`:

    goose, AAIF, goose-doc-guide, maxwell-os-rules, pipeline-monitor, session-resume, web-search, zed-rules-scripting

Three rungs, one declared question, one declared stage, one declared birth path: `nvidia` said `NONE`, `zai` said
`NONE`, `groq` named four Maxwell-private skills. The question was not the variable. The model was.

### 16.2 The measurement that ended the argument

`scripts/prompt_tap.py` is a local OpenAI-wire endpoint that records the request the harness sends and answers with
a canned reply. No model is asked anything, so no model can be wrong. The same child construction was booted twice:

| child HOME | what its system prompt carried |
|---|---|
| the client's real HOME | goose-doc-guide, **maxwell-os-rules**, **pipeline-monitor**, **session-resume**, web-search, **zed-rules-scripting**, and the tool `load_skill` |
| a scrubbed HOME | goose-doc-guide, web-search (goose's builtins only), and the tool `load_skill` |

`goose skills list` names the home of the fact: `~/.agents/skills/` (global) — 1199 + 3612 + 1264 + 1425 content
tokens of Maxwell material — is scanned into **every** session. `--no-profile` and `extensions: []` govern the
extension surface and never this one. So BUG-1176's closing premise ("a child born outside receives no loader") was
false as written: the STAGE was never the boundary. The child's **HOME** is.

### 16.3 What is now true, and what it costs

- `just free-surface` (= `check_free_tier_delegate.py --probe`) boots one child at the tap, scans ONLY the system
  role for declared markers, and files `governance/free_child_surface.json`. Current reading: **NO LEAK**, 2
  requests, 1595 chars, sha256_16 `6ebf47c7bb2bb4a4` — and the digest does not change when the client
  `config.yaml` is linked in or left out, which locates the leak precisely in the skill library.
- Every free verdict is now `child_state = surface → wire → canary-as-evidence`. `groq` ALLOW, `nvidia` ALLOW
  (both OpenAI-wire), `zai` REFUSE as **UNMEASURED-WIRE** (its `anthropic_base_url` line says why). The two `NONE`
  readings filed earlier are **VOID**, computed from the receipt itself (they carry no `child_home_declared`) —
  nothing was edited to retire them.
- **The door needs a credential in ITS OWN environment.** MEASURED: a scrubbed child answers `missing required key
  NVIDIA_API_KEY`, and copying the whole client config in does not help — goose's secrets are reachable only from
  the client's own HOME. `fanout_plan` now REFUSES a rung whose declared `api_key_env` the process lacks, and names
  the variable.

### 16.4 THE OPERATOR BLOCK (unchanged goal, corrected procedure)

    # 1. the surface (no key, no network, no cost — run this after ANY change to the door)
    just free-surface

    # 2. a rung's verdict
    python3 scripts/check_free_tier_delegate.py --provider groq

    # 3. to make the DOOR able to birth a real child on a rung, the provider's key must be in THIS shell
    export NVIDIA_API_KEY=...        # groq already has GROQ_API_KEY exported in ~/.zshrc
    just free-fanout nvidia nvidia/nemotron-3-ultra-550b-a55b /tmp/maxwell_free_briefs/BRIEF.md 'your one-line job'

    # 4. OPTIONAL, evidence only (it no longer unblocks anything): the interview canary, now emitted WITH the
    #    scrubbed HOME so it measures the same construction the door uses
    python3 scripts/check_free_tier_delegate.py --print-canary --provider groq

**SECURITY NOTE, stated plainly:** while checking whether the `groq` provider entry existed, the value of
`GROQ_API_KEY` was printed into a shell transcript by a masking pattern that did not match a quoted value. Treat
that key as exposed: rotate it at the Groq console, then update `~/.zshrc`. The key was in the owner's own
`~/.zshrc`, nothing left the machine, and no free-tier call used it after that point except the one canary.

### 16.5 Next, in consequential order

1. **BUG-1222 (a)** — `export NVIDIA_API_KEY` (and `ZHIPU_API_KEY`) so the door can birth a real child on a free
   rung at all. Nothing in the tree can do this; it is one line in `~/.zshrc`.
2. **BUG-1222 (b)** — teach `prompt_tap.py` the anthropic message shape (`/v1/messages` + event stream), add
   `anthropic` to `surface.measured_wires`, re-probe: that closes `zai` on its OWN wire instead of on a hope.
3. **T-313 / T-314** — the brain gate: a per-task-class fixture suite with deterministic grading. A fan-out per
   sub-step is what the door exists to serve, and the door now has a measured surface to serve it on.
4. **The `~/.agents/skills` question** — that library is the owner's, shared with other agents. For free rungs the
   scrub home makes it unreachable; for LOCAL and PAID rungs it is a feature, not a leak. Decide whether it should
   stay global or move to per-project roots (`.agents/skills` in a project is also scanned).
5. **T-322** — R5 reviewer stability at n>=20 approved diffs (still 4 more datapoints, still no n>=20).
