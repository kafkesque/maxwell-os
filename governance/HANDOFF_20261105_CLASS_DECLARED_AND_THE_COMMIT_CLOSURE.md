# HANDOFF — 2026-11-05 — THE SITTING DECLARES ITS CLASS, AND THE COMMIT GATE'S PATH BECOMES A DECLARED CLOSURE

**USER-RULES: unchanged and NOT re-worded here** (owner's standing block: senior RAG/system/ontological lens; clear
MANUAL instructions; Maxwell's ambition and drift/slop-proof priorities; delegate to local models but audit for
drift; forensic audit before any serious implementation; sync governance dependencies; never stop the sequence until
human-in-the-loop; end with the next critical steps in consequential order). Nothing in this sitting amended them.

**Tree state:** see `git log --oneline -3`. Registers **1413 decisions / 1103 bugs (296 open) / 71 open tasks**,
DIVERGENT 0; `gov_sync --check` 4 faces equal; `just health-boot` rc 0 (before this sitting's changes; the whole-set
scan is re-run below).

---

## §0 — THE THREE MACOS SETTINGS, MEASURED (the owner asked "check if this worked")

| Setting | Command that reads it | MEASURED | Verdict |
|---|---|---|---|
| `AutoLogOut -int 0` | `defaults read /Library/Preferences/com.apple.loginwindow AutoLogOut` | key **ABSENT**; `lastLoginPanic` = 2026-11-04 20:59:09 | **WORKS, by absence.** `0` is how macOS spells "disabled", and the key is not carried at all, which is the same outcome. Nothing to do. |
| Lock Screen → "Require password…" → **Never** | `sysadminctl -screenLock status` | **`screenLock delay is 900 seconds`** | **DID NOT TAKE.** It is at 15 minutes, not Never. Owner action below. |
| Energy → "Prevent automatic sleeping when display is off" | `pmset -g custom` | AC and Battery both `sleep 0`, `displaysleep 0`, `disksleep 0`, `standby 0`, `hibernatemode 0` | **WORKS.** |

**Two facts that matter more than the settings themselves.**
1. **`SleepDisabled = 0`** (`pmset -g`, `ioreg -c IOPMrootDomain`) — clamshell sleep is still armed, which is
   consistent with the standing rule: *never run a 12-minute scan with the lid closed.* Assertions cannot hold that.
2. **The machine PANICKED on 2026-11-04 at 20:59** (`lastLoginPanic` 815518749.43 in Apple epoch). There is no
   `.panic` report on disk and there IS a `JetsamEvent-2026-11-04-111159.ips` (memory-pressure kill, 11:11). So the
   previous sitting ended in an unclean shutdown whose cause is **not recorded** — not sleep, not the lid. Worth
   knowing before blaming any future lost run on power management.
3. **No `caffeinate` was running** when this sitting began (`pgrep -fl caffeinate` → none). Ladder runs hold their
   own (`D-3313`); non-ladder runs still need `caffeinate -dimsu <cmd>` **at the call site**.

---

## §1 — WHAT WAS FIXED, AND WHY IT WAS THE HIGHEST-LEVERAGE THING

**BUG-222 (CRITICAL, now FIXED) — the sitting declares its class; D-3317.** BUG-222 was never a provider bug by
2026-11-04 (D-3307/D-3284 §2 ratified the paid conductor). Its residue was one sentence: *"Nothing in this repository
records the class a sitting declares, so the two-sided law can only be read by whoever remembers to type the
argument."* That is now closed by giving the class a **HOME**:

* `agent/session_seed.yaml#sitting.{class, declared_at}` — the **BOOT-LOADED** face, read at step 2 of every session;
* `--class` becomes **OPTIONAL** in `scripts/session_birth_preflight.py`, which reads the seed and records
  `class_source: argument|seed` on the printed reading **and** on the receipt row (`schema_version 1.1`, plus
  `sitting_declared_at`);
* the justfile line becomes `just birth-preflight` with **no argument** — the `class="orchestration"` default is
  **deleted**, because a default is the recipe answering for the sitting;
* `config/escalation_policy.yaml#birth_preflight.sitting_declaration` declares `home`, `class_key` and `stamp_key`,
  so the reader holds no path of its own (C12).

**Two refusals replace the guessing, and neither of them guesses.** *No declaration is not a default* (CANNOT
DECIDE). *A declaration dated before the session was born is not this sitting's* — `declared_at` is joined to the
newest USER session's own `created_at` (MEASURED: the store records it in **UTC**), so an inherited declaration
reads CANNOT DECIDE **with both stamps printed**. The asymmetry mirrors the burn rule on purpose: the gate may only
**downgrade a green**, never launder a BREACH.

**PROOF, taken in this sitting** (session `20261105_1`, born `2026-11-05 08:46:57` UTC on `custom_deepseek`):

```
just birth-preflight          class=orchestration  source=seed  declared 2026-11-05T08:57:28Z
                              tier PAID  requirement NOT_LOCAL  0.2478 USD/h  runway 17.6 h
                              VERDICT OK      rc 0  -> RECORDED governance/session_birth_preflight.jsonl
just birth-preflight-class delegation
                              class=delegation    source=argument  requirement LOCAL   VERDICT BREACH rc 1
selftest                      37/37 (10 new)      check_rail_registry 23/23 (3 new)
```

One fact, two CORRECT answers, decided by the class the sitting **declares**.

**BUG-1259 (LOW, FIXED) — the documented override was a TOKEN, not a class.** Found while closing the above.
`just birth-preflight class=<name>` — the form `config/escalation_policy.yaml` and two handoffs printed — hands the
**literal string** `class=delegation` to `--class`: just binds recipe parameters **positionally**, and `name=value`
on its command line overrides a **variable**. MEASURED twice in a scratch justfile. Had anyone used it, the result
would have been `REQ_DENY` → `unrecognised_class_verdict: DENY` → **BREACH rc 1** about a class nobody named. It was
invisible because the recipe *also* defaulted the class, so the broken path was never taken. **FIX by removal**: an
argument-free recipe, plus `birth-preflight-class <class>` whose parameter is **required**.

**BUG-1260 (LOW, FIXED) — the commit gate's PATH was the one part of it nothing declared.** Handoff 2026-11-04C
§4.5 called the hook's PATH unpinned and recorded a `bash: just: command not found`. **Part of that reading was
already stale and is corrected by measurement** (D-3038): the hook has pinned the interpreter since BUG-1000, the
route resolves to the declared file at mode 0755, **no rail shells `just` at all** (zero hits across `scripts/`,
`pipeline/`, `tools/`), and all six declared lines were rehearsed under the closure's own PATH and each reached its
own verdict. What survived the correction is the real defect: **the prelude was not in `must_contain`**, so deleting
it left every declared line matching while the first rail died on `No module named yaml` — a red about the shell,
not the tree. **FIX**: the prelude lines join `must_contain`; `commit_boundary.path_closure` declares
`tools`/`pin_lines`/`not_needed`; `scripts/check_rail_registry.py#closure_faults` refuses a declared line naming a
tool outside the closure, with three known-answer controls (23/23 fire, including the pair that proves it is not a
blanket refusal).

---

## §2 — THE POST-WRITE AUDIT (every write was read back)

| Write | Read back | Result |
|---|---|---|
| `config/escalation_policy.yaml#birth_preflight` | `python3 -c "law_of(...)"` path via the preflight run | `sitting_declaration` resolves; `law_of` still FATALs on a missing law |
| `agent/session_seed.yaml#sitting` | `grep '^sitting:' -A2` **after** `gov_sync --apply` | **survived the face re-cut** — gov_sync only rewrites its declared `derived_fields` (`pipeline_commit`, `status`), so `sitting.class` is preserved. This was the one hidden conflict checked BEFORE the write, not after. |
| `scripts/session_birth_preflight.py` | `--selftest` 37/37 | every pre-existing control still fires; 10 new, each paired |
| `config/rail_registry.yaml#commit_boundary` | `check_rail_registry.py` (live) | "holding every line", including the two prelude lines |
| `config/capability_registry.yaml` | `resolve_route.py --check` | rc 0, route graph well-formed |
| `justfile` | `just --list`, `just birth-preflight`, `just birth-preflight-class delegation` | rc 0 / rc 0 / rc 1 as designed |
| `governance/buglog.md` (3 events) | `bug_status.py` → `1103 / OPEN 296 / DIVERGENT 0`; `check_buglog_coverage` | parsed, no byte-identical twin |
| `config/decisions.yaml` (D-3317) | `recompute_decision_summary.py --check` | 1413 decisions, stamp `d98ea9b5fcd4827a`, census equal |
| `agent/session_seed.yaml`, `DECISION-LOG.md`, `MASTER-TASK-REGISTER.md`, `buglog.md` | `gov_sync.py --check` | 4 faces equal |
| `governance/DECISION-LOG.md` (a MISTAKE) | `ls` | **created in the wrong directory by an append that named `governance/DECISION-LOG.md`**; removed through `pipeline/safe_delete.py` (backup `backup/deletions/20261105_100332_243970/`), content re-appended to the root face, verified `## D-3317` at line 6289 |

---

## §3 — HIDDEN CONFLICTS AND FUTURE TAX FOUND THIS SITTING

1. **`gov_sync`'s `derived_fields` writer is keyed on the LAST dotted segment with `count=1`.** `session.status` is
   rewritten by `re.sub(r'^([ \t]*)status:.*$', ..., count=1)`. A future key named `status` (or `pipeline_commit`)
   placed **above** `session:` would be silently clobbered and the boot face would carry the wrong one. The
   `sitting:` block was deliberately placed **after** `session:` and uses neither name. **This is a live trap**, and
   it is one line of `gov_sync` away from being a *checkable* one (the reporter must prove the key it rewrites is
   the one it means).
2. **A justfile recipe parameter cannot be set as `name=value` from the command line.** This is now MEASURED, filed
   as BUG-1259, and it is a general property of every recipe in this justfile, not of the birth preflight. Any future
   recipe that documents `recipe name=<value>` is documenting a token, not an assignment.
3. **`check_declared_routes.py` / `resolve_route.py --check` audit config routes; NOTHING reads a recipe's parameter
   binding.** BUG-1192/D-3293's rule ("every declared route is an act the machine accepts") therefore has **no
   exerciser for the justfile** — the one surface a human reads most. Recorded as an unowned gap, not patched.
4. **The commit gate lives OUTSIDE the synced tree** (`/Users/barn/maxwell_os_gitdirs/maxwell_os_2_0.git/hooks/`),
   so no diff and no backup shows an edit to it. Its contents are mirrored by `must_contain`, which is why adding the
   prelude to that list mattered: it is the *only* reader that would notice a deletion.
5. **D-3310's owed reading is still owed** — and it is now the natural **first** declared capability assumption under
   BUG-1258, which is why it stays at the top of §6.
6. **The route-graph debt is still at its shrink-only ceiling.** This sitting added no open bug (BUG-1259 and
   BUG-1260 were filed CLOSED, BUG-222 closed), so the debt did not move. The next unaudited open item still reds the
   ladder; the `unrouted:` disposition trap from 2026-11-04C §4.2 still applies.
7. **The owner question this sitting could not answer** is written into the seed beside the declaration: whether
   `orchestration` is the right class for a sitting whose dominant *activity* is `execution`. Closing BUG-222 gives
   that question a place to be **recorded**; it does not answer it.

---

## §4 — MANUAL, OWNER-ONLY (no repo code can do these)

1. **The Lock Screen setting did not take.** Do ONE of these, then re-read it:
   ```
   sysadminctl -screenLock off -password <your-admin-password>   # "Require password ... Never"
   sysadminctl -screenLock status                                # must print: screenLock is off
   ```
   Or System Settings → Lock Screen → "Require password after screen saver begins or display is turned off" →
   **Never**. Verify with the status command above; the UI has been silently reporting 15 minutes. **Note the honest
   cost/benefit**: locking the screen does not stop a background process, and display sleep is already disabled, so
   this setting is a *convenience*, not a rail. It is not worth lowering a security posture for a benefit this
   sitting could not measure.
2. **Never run a 12-minute scan with the lid closed** (unchanged; `SleepDisabled = 0`).
3. **Any long run that does not go through the ladder** (a bench, a calibration, a pipeline batch) must be prefixed
   `caffeinate -dimsu <command>` at the call site.
4. **Shell facts for this box:** repo root is this Dropbox path; git dir is **external**
   (`/Users/barn/maxwell_os_gitdirs/maxwell_os_2_0.git`); `export PATH="/opt/homebrew/bin:/Users/barn/miniforge3/bin:$PATH"`
   for `just`/`ruff`; the pinned interpreter is `$(bash scripts/resolve_python.sh | tail -1)` (bare `python3` has no
   PyYAML); **`timeout` does not exist on macOS**; tool calls cap at 300 s, so long gates run under `nohup … &` and
   are polled with `sleep`; **`just recipe name=value` passes the literal `name=value`** (BUG-1259).
5. **`agent/session_seed.yaml#sitting` must be re-declared by the NEXT sitting, as its first act**, with a fresh
   `sitting.declared_at`. If it is not, `just birth-preflight` reads **CANNOT DECIDE** and says both stamps. That is
   the mechanism working, not a defect.

---

## §5 — NEXT CRITICAL STEPS, IN CONSEQUENTIAL ORDER

1. **D-3310's owed reading** (a cold/warm-balanced repeat of the R5 review over the real corpus, ~10 min). It decides
   the BUG-1254 width remedy **and** it is the natural **first declared capability assumption** under BUG-1258.
   Run it under `nohup … &` with the ladder's own assertion pattern, never with the lid closed.
2. **BUG-1258's first mechanism step, on ONE rail only** (start with the R5 width claim): declare
   `assumes ABSENT: <capability>, evidenced by <receipt>` beside the rail, re-test against one fixture, write the
   three-way verdict (STILL ABSENT / NO LONGER ABSENT / CANNOT DECIDE). Do not build the schema key before a rail
   needs it.
3. **Fan-out over independent verification** — only against a **measured baseline** (one rail family, one bug-bash,
   same tokens). The 12.7×/4.1× ratio is CLAIMED on a vendor's unreleased models and is **not** a budget (D-3273).
4. **BUG-1246's measurement leg** (cheap, unblocks an audit): does a `--no-session --no-profile` door child write a
   `usage_ledger` row? Measure before building.
5. **BUG-1248 / BUG-1251** — both LOW, both one declared home for a memory floor / the concurrency instrument. Do them
   together; they are the same shape as the `sitting_declaration` fix landed today.
6. **D-3314 trigger watch** (do not re-argue): oMLX only when a release note touches MXFP4/oQ4e decode, 4-bit
   single-shot first-request latency, or the M1 prefill route; when 0.7.4 ships a fix for a defect actually hit; or
   when a second Mac is planned.
7. **Close the `gov_sync` `derived_fields` trap** (§3.1) as a small rail on the next governance sitting: the writer
   must prove the key it rewrites is the one it means, by counting matches before substituting.
