# HANDOFF 2026-11-02 I — T-221 landed: the register's only writer is ten reviewable files and still exactly ONE writer

> **Landed:** `61169d00` (the split, D-3287, BUG-1185 closed)
> **Carried, not landed:** nothing blocking. `scripts/lib/constants.py` is still an untracked decoy (owner call).
> **Read first:** `governance/CONTEXT_INDEX.md` if this is a cold start.

## 1. What landed, and why each act was owed

**BUG-1185 was the sitting's whole reason.** `scripts/recompute_decision_summary.py` — the `writer_of_record`
for `config/decisions.yaml`, its derived census and `config/decisions_policy.yaml` — measured 148,972 B in the
worktree (125,592 B at HEAD) against the deep-tier R5 source cap of 100,000. `scripts/check_r5_verdicts.py
--staged` classified it OVERSIZED and refused **every** commit that touched it. The gate named a remedy the repo
did not have (T-221), and the cap could not be raised: the dissolution test returned HTTP 400 in 0.4 s at the
larger size, the same shape BUG-746 measured. So the register's only writer was uncommittable, and nothing said
so until someone tried — five days, 133 commits.

**T-221, executed as a generator, not a rewrite.** `temp/split_writer_20261102.py` relocates top-level statements
by AST span and refuses a statement with two homes or none. 116 statements, one home each, no body retyped.
Where the module goes is decided by the POLICY, not by bytes: `constants`, `vocabulary`, `graph` (the supersession
graph **and** the one route that moves a record along it), `registry` (what the register is, plus the licence
join), `route_spelling`, `route_prose`, `route_pins`, `route_mint`, `controls`.

| file | bytes | headroom under 100,000 |
|---|---:|---:|
| `scripts/recompute_decision_summary.py` | 50,445 | 49,555 |
| `scripts/lib/decisions/__init__.py` | 1,133 | 98,867 |
| `…/constants.py` | 8,787 | 91,213 |
| `…/vocabulary.py` | 7,795 | 92,205 |
| `…/graph.py` | 15,189 | 84,811 |
| `…/registry.py` | 15,537 | 84,463 |
| `…/route_spelling.py` | 8,418 | 91,582 |
| `…/route_prose.py` | 9,815 | 90,185 |
| `…/route_pins.py` | 9,210 | 90,790 |
| `…/route_mint.py` | 17,158 | 82,842 |
| `…/controls.py` | 24,013 | 75,987 |

**Still exactly one writer.** `WRITER` is DERIVED from the entry point's own path (D-2693/BUG-583); a module that
wrote would derive a SECOND identity and `writer_of_record` would stop being a proof. So the entry point keeps
every `write_document` call site, and the package states the invariant as data (`WRITES_ALLOWED = False`) which
**three new known-answer controls JOIN** — `--selftest` went 57 → 60, all firing.

**The proofs (none of which trusts the generator).** Every emitted file compiles; the file set carries **no ruff
finding the frozen original did not already carry** (6 in, 6 out, compared as a multiset); the entry point's
**public surface is intact** (only private helpers and one collapsed duplicate are lost); and **17 invocations**
print byte-identical stdout/stderr with the same rc — the ORIGINAL and then the split, each run **at the real
path**, because `WRITER` derives from the path and a copy elsewhere would fail for a reason unrelated to the
move. `temp/verify_split_20261102.py` is the instrument; it reproduces the whole comparison on demand.

## 2. The deep reviewer refused twice, and both refusals were RIGHT

This is the most transferable thing in the sitting.

1. **First cut merged the two `state:` routes** into `route_state.py` (23,497 B). Verdict INSUFFICIENT: *a file
   carrying two routes asks a reviewer to certify two sets of business rules at once, and a verdict that cannot
   separate them is not a verdict.* The cut was rebuilt so each file mirrors ONE declared route.
2. **Then the route was split away from the graph** it moves records along (`route_supersede.py`, 8,019 B).
   Verdict INSUFFICIENT, in the reviewer's words: the function *"relies on several imported helpers … whose
   behaviour is not shown"*, and *"without inspecting those dependencies, the safety of the overall operation
   cannot be fully guaranteed"*. The route went back WITH the graph.

**The bound worth remembering: reviewability is a property of the CUT, not of size alone.** A 60 KB file with one
purpose can pass where a 15 KB file with two cannot. Anyone who tunes only the cap will rebuild BUG-1185.

Three `zip()` calls inherited a B905 finding that had survived a previous rewrite cycle and kept pulling the
reviewer's attention; they were made explicit with `strict=False` (the behaviour they already had) rather than
argued with. Recorded here rather than smoothed.

## 3. Receipts

```
python3 temp/split_writer_20261102.py            PLAN ok: 116 statements, one home each
python3 temp/verify_split_20261102.py            ok T-221: behaviour identical, surface intact, ONE writer, every file reviewable
python3 scripts/recompute_decision_summary.py --selftest     60/60 known-answer control(s) fire
python3 scripts/check_r5_verdicts.py --staged    ok: 11 staged deep-tier file(s) carry an APPROVE from gpt-oss-20b-MXFP4-Q8
python3 scripts/check_config_defaults.py --record --because D-3287
                                                 ok: counts.modules 681 -> 691, ceilings UNCHANGED {shadowed 300, undeclared 3}
python3 -m pytest                                568 passed, 12 skipped
git commit                                       61169d00 (all six boundary rails green)
python3 scripts/lib/handoff.py --rebaseline decisions_registry --because D-3287 --commit 61169d00 --apply
                                                 REFUSED, correctly: "the receipted bytes are still a APPENDED of the live
                                                 file, so nothing was rewritten and there is nothing to re-baseline"
python3 scripts/verify_handoffs.py --check        ok: 6 path(s), 13 digest(s), 3 revision(s) all agree
python3 scripts/check_governance_faces.py         ok gov-sync: 1383 decisions / 1029 bugs / 70 open tasks
```

The rebaseline refusal is the **fourth** time the receipt rail has been asked and refused for the same reason
(D-3287 was appended at the tail; the two `--amend` splices landed inside it). It is not an un-discharged
obligation; it is the obligation being correctly found empty.

## 4. Hidden conflicts named, not silenced

1. **RAIL 0's `scripts/*.py` grant now silently covers a whole package.** MEASURED:
   `fnmatch("scripts/lib/decisions/graph.py", "scripts/*.py") is True` — `*` crosses `/`. The ten new files are
   "granted" by a glob written for a flat directory. **If owner decision 3 tightens it to `**` semantics, this
   package becomes UNGRANTED and every future session touching it fails the worktree rail.** Decide the two
   together and prefer an explicit `scripts/lib/decisions/*.py` grant.
2. **The same over-broad glob is CORRECT in the R5 tier map** (`scripts/*` → deep), which is why the split could
   not launder a tier. One pattern, two opposite judgements: a global "fix the glob" would silently reclassify
   the package to FAST and remove its reviews. Any change must be per-consumer, never global.
3. **`scripts/lib/constants.py` is now a DECOY.** The package has `…/decisions/constants.py`; the untracked
   orphan still sits at `scripts/lib/constants.py` and imports cleanly. Its values are provably wrong
   (`WRITER` = the repo ROOT path, not the writer; `CANONICALISE_FLAG = "--canonicalise"`, not
   `--canonicalise-states`) and its successor now exists. Recommend **delete** (owner decision 2, below).
4. **`WRITTEN_BY` left the entry point's public surface** (collapsed into `WRITER`, one fact one home). MEASURED:
   nothing in the tree imports it. An external scratch script would break — named, accepted.
5. **The config-defaults census now counts ten more modules** (681 → 691). Every future module added under
   `pipeline/`, `scripts/`, `tools/` moves that number and needs its own `--record --because <D-id>` act. Ceilings
   did **not** move (300 shadowed-declared / 3 undeclared), so the split added no debt — but the recurring act is
   real and should not be misread as drift.
6. **`config/task_register.yaml` has no `writer_of_record`** — the register that moves every other row has no
   governed route for moving its own rows. Filed as **T-321**; closing T-221 was done by a scratch script that
   names itself (honest, not re-runnable — BUG-583's judgement).
7. **The R5 gate does not record the context it gave the reviewer** — filed as **BUG-1186**. A verdict produced
   with supplied evidence is indistinguishable from one produced without.
8. **The health-boot receipt** refused to be read as a verdict about a commit while the writer was held; that
   condition is now gone and `check_commit_frontier` reads green.

## 5. Next steps, in consequential order

1. **T-320 — the rail that asks whether a file which MUST be edited is still legal to commit.** It is the systemic
   fix; it would have caught BUG-1185 in a day instead of five. One comparison (declared cap vs tracked blob size
   of every declared writer), both-directions controls, must name T-221 as the remedy.
2. **T-321 — declare `config/task_register.yaml` and give it a route.** Small, cheap, closes an ungoverned-write
   hole that every session uses.
3. **Owner decisions** (section 6) — the glob and the decoy are cheap now and expensive later.
4. **BUG-1186** — record the R5 context inputs (or withdraw `--context-file`).
5. **T-319** — retire the `brain` vocabulary (writer + generated face in one act; BUG-1148 shape).
6. **BUG-1176 / BUG-1171 / BUG-1174** — the free-lane and session-birth work; both need a NEW session (a key
   written to the shell binds only at session birth).

## 6. Owner decisions owed (none of them blocks the tree)

1. **RAIL 0's glob, now coupled to a permanent directory.** (a) add `scripts/lib/decisions/*.py` to may_touch
   explicitly and keep the glob as-is — cheapest, honest; (b) tighten to `**` semantics AND add the explicit
   grant in the same act; (c) record the crossing as deliberate. Recommendation: **(a) now, (b) when convenient**
   — the package is permanent, so its grant should not depend on a quirk of `fnmatch`.
2. **`scripts/lib/constants.py` — delete.** It is proved stale (two wrong values), unreferenced, and its
   successor exists. Keeping it is a decoy with a plausible name.
3. **BUG-1183 route (b) — confirm the rejection stands.** `--amend` (route (a), narrower) is live, gated and
   exercised; (b) cannot repair a typo and would mint a permanent record whose only content is another record's
   misspelling.
4. **The R5 tier budget** — `max_tokens: 2600` was never the binding constraint in this sitting (the refusals were
   about the CUT, not truncation), so there is no measurement justifying a change. Leave it.

## 7. Standing cost levers (agreed; do not re-propose)

FAN-OUT first for bounded public subtasks; keep `AGENTS.md` lean; context discipline IS the bill (96.4 %
cache-read); stable prompt prefix; window caps `GOOSE_CONTEXT_LIMIT`/`AUTO_COMPACT` 32768 with
`max_compactions_per_session: 1`; watch the bill through `usage_ledger` rather than refusing the ticket.
**Delegation used this sitting:** none to a local LLM — the work was inherently serial (one register, one writer,
a red loop before every claim), and the four deep reviews are evidence, not delegation. Free delegation remains
refused (`governance/free_delegate_canary.json` absent).

## 8. REPAIR 2026-11-02 (same sitting): the four ladder faults the split caused, closed; one graph gap it exposed

The split committed; the closing whole-set ladder then reported four faults. Three were REPOINTING work — a
declaration whose text no longer matched the bytes it named — and the fourth was a gap the split only made
visible. All four are closed in `5eb26f1c`.

| # | fault | what was actually wrong | remedy | reading after |
|---|-------|------------------------|--------|---------------|
| 1 | `check-derivation-homes: 3 home problem(s)` | `decisions.summary`, `decisions.decisions_sha256_16` and `decisions.census_json` still cited `scripts/recompute_decision_summary.py::<fn>`; the three functions MOVED to `scripts/lib/decisions/registry.py` | `home:` re-pointed; the `parity_rail:` was NOT touched, because the entry point still runs them and `WRITER` is derived from its path, so a module never writes | `ok … every registered home exists and is UNIQUE` |
| 2 | `rail mutations: find-text matches 0 time(s)` | four mutation `subject:` values pointed at the entry point; the guarded lines moved with their code | subjects re-pointed to `route_mint.py`, `vocabulary.py`, `route_spelling.py`, `registry.py`; every RUNNER stays `--selftest` of the entry point (the oracle must be seen to red) | `ok rail mutations: 69 declared rule(s) SEEN to red` |
| 3 | `route graph: ROUTING DEBT GREW 62 > 61` | BUG-1186 was filed and nothing owned the R5 gate, so the graph could not route it — a per-item disposition is what BUG-972 had been paid with in October, one item at a time | **D-3288**: capability `r5_review` (T0, receipt `governance/r5_review_gate.jsonl`) owns the six artifacts the gate reads/writes/is. BUG-972's escape went INERT when the route arrived and is RETIRED, not deleted | `ok … routing debt within its shrink-only ceiling`; debt 62 → **60**, ceiling followed the reading **down** 61 → 60 (D-2644/D-3023) |
| 4 | `agent-context: 4 declared fault(s)` | pre-existing, owner-owed (`wasted_window` on four models) | NOT touched — it is tolerated by declaration (BUG-457) | unchanged |

The hidden conflict this repair leaves NAMED, so the next reader does not "fix" it by accident: the R5 runner
and its verdict reader are now named by BOTH `config/rail_registry.yaml` (the rail census: *must this run?*) and
`config/capability_registry.yaml` (the route graph: *which work routes here?*). They are different questions
about one file; deleting either to remove the "duplicate" would remove a real answer.

Two smaller facts, recorded because they were measured and not assumed:
- `config/*` is the FAST tier and the commit boundary reviews only DEEP-tier staged files, so a change to the
  capability graph itself rides on the deterministic rails (registry receipt, faces, route graph, config
  defaults) and NOT on a reviewer. That mapping is asserted by a control in `check_r5_verdicts.py --selftest`,
  so it is declared rather than silent.
- D-3287 clause 9's obligation command named an UNDECLARED handoff artifact id (`--rebaseline decisions`). The
  act fails CLOSED and names the real problem; the declared id is `decisions_registry`, and with the correct id
  the act still refuses BY DESIGN while the registry grows by appends, which makes `verify_handoffs --check` the
  act actually owed (it is CLEAN). Filed as **BUG-1187** (LOW, routed to `decision_mint`) rather than hand-edited,
  because `--amend` cannot license itself (`licence_names_target('D-3287','D-3287')` is False) and a hand edit of
  receipts is the one act BUG-796 exists to refuse.
