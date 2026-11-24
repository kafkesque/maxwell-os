# SHOULD WE ADOPT "SPEC-DRIVEN AI DEBUGGING"? — assessment, 2026-11-24

**Source put to us:** *Spec-Driven AI Development: Spec Kit Bug Extension* — Joe Maddalone, YouTube `qLnbazimQm0`.
Description in the video's own words: *"automate root cause analysis, apply code remediation, and verify fixes in
seconds using a spec-driven AI debugging w[orkflow]"*.

**Grounding note.** Everything below labelled *the pattern* is read off that description plus the public shape of the
spec-kit command family; everything labelled *MEASURED* was read out of this repository this turn. No claim about the
video's internals is made beyond its own description — a review that invents detail is the slop we are trying to keep
out (D-3273).

---

## 1. What the pattern actually claims

1. **The failure is written as a SPEC before the code is touched** — expected behaviour, a reproduction, an acceptance
   test. The spec is the debugging input, not the bug report.
2. **Root-cause analysis is produced AGAINST the spec**, then a remediation, then a verification — the fix is proven
   against the spec's acceptance test, **not against the symptom that was reported**.
3. **"Done" is machine-checkable and fast**: a command runs the acceptance test and returns a verdict in seconds.

## 2. What Maxwell OS already does, and does harder

| the pattern's claim | our existing instrument | verdict |
|---|---|---|
| the spec is the input | `config/*.yaml` declarations + `DECISION-LOG` clauses, enforced by rails | **stronger** — our spec is machine-read, a prose spec drifts silently |
| root cause before remedy | every bug entry carries a causal chain *and* a "why it was invisible until now" paragraph | **stronger** |
| verification against the spec, not the symptom | BUG-1732 is the canonical case: `conservation()` passed its identity **exactly** while 61 % of the corpus would have been retired; the cure was a clause that asks what `incoming` was a re-extraction OF | **stronger, and already learned the hard way** |
| fast machine verdict | 12-rail `preflight_commit.py`, R5 deep review, `--selftest` mutation controls | **slower** (measured 20–90 s/commit) but far wider |

So the *philosophy* is not new to us. Three specific practices are, and they are the reason this assessment is not a
"no".

## 3. Verdict — one MUST, one WORTH, three DON'Ts

### MUST (adopt, small, mechanical): a bug's fix must name a verifier that RESOLVES

*The gap, MEASURED this turn.* Of the FIXED blocks written today, two carry a genuine reproduction
(`test_the_state_the_rail_exercised_could_not_be_written_before_this_module`, and the `rail_mutations.yaml` entries whose
whole point is that the control MUST fire). The rest name a commit hash and a passing count. `D-3273` says *"a done
that names no verifier is not done"* — but nothing checks that the named verifier EXISTS, so a typo, a renamed test, or
a deleted rail all keep reading as evidence.

*The build (declared, not yet written).* `scripts/check_bug_repro.py`:

* parse every `FIXED` / `PROGRESS` block in `governance/buglog.md` written after a declared cutover date;
* require a `verifier:` line naming one of: a pytest node id (must RESOLVE via collection), a `scripts/check_*.py`
  clause that FIRES under its `--selftest`, or a `rail_mutations.yaml` id;
* refuse a block that names none, or names something that does not resolve;
* `--selftest` with a known-answer control: a synthetic FIXED block naming a deleted test MUST go red.

Cost: pure parsing + one pytest collection (~2–4 s), no engine, $0. That is the video's best idea made into the one
thing this repo trusts: an instrument that cannot be satisfied by prose.

### WORTH (codify as a rule, no code): name the invariant the fix restores, and test it where the old instrument was blind

Two of this week's fixes only worked because someone asked *"what did the previous instrument structurally fail to
see?"* (BUG-1732: conservation cannot see a wrongful retirement; BUG-1735: a set-shaped instrument cannot see a
cardinality defect). Codify in `governance/AGENT_RULES.md` as a bug-writing rule, one sentence, no new machinery:
**a fix states the invariant it restores AND the reason the instrument that cleared the bug could not see it; if that
second sentence cannot be written, the root cause is not known yet.**

### DON'T (three things this repo must not take from that workflow)

1. **The toolchain.** A CLI that scaffolds specs adds a second home for contracts we already keep in `config/`, and a
   scaffolded spec that no rail reads is a declaration with no consumer — the exact defect class of BUG-1731/D-3640.
2. **The single-agent loop.** "AI writes the fix, then verifies its own fix" fails R5 (generator ≠ verifier). Our
   reviewer seat and the mutation controls exist precisely because self-certification is the failure mode.
3. **Speed over surface.** The offer is "verify in seconds"; our measured answer is that a 12-rail door catches what a
   single acceptance test cannot (two real regressions landed this week *because* two rails were missing from the
   door). Fast is a property of the *sweep*, not of the *proof*.

## 4. What changes in the tree as a result of this assessment

* `COMMITTED_PLAN.yaml` `deferred_not_on_ft1_path` gains the `check_bug_repro.py` build with this design and its
  measured cost, so it is ordered work rather than an idea in a chat.
* `governance/AGENT_RULES.md` gains the one-sentence rule from §3 WORTH at the next rules pass (a protected file — that
  edit is the owner's act, not this session's).
* Nothing else. This assessment deliberately produces **no new registry, no new config block, and no scaffold** —
  the recommendation is one script and one sentence.
