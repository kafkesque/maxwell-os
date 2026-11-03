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
