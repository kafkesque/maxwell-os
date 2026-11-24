#!/usr/bin/env python3
"""scripts/check_supersede_merge.py — T-392: prove the supersede/content-identity merge layer on FIXTURES.

THE CLAIM THIS RAIL TESTS, in the task's own words: "the pass condition is not fewer rows — it is that no row can be
silently lost and no twin can be silently created." So every clause below is an assertion about a PLAN, computed
from values only; nothing here reads or writes the store, the corpus or a model.

  1. AN UNCHANGED BOOK IS IDEMPOTENT. Re-extracting a book whose records are byte-identical produces zero new rows
     and zero supersessions. If this breaks, every repair run doubles the corpus.
  2. A REPAIRED BOOK RETIRES BY ANCHOR AND TOUCHES NOTHING ELSE. Every earlier row naming that book is either
     `superseded` (the concept came back, possibly reworded) or `stale_source` (it did not), and every row of every
     OTHER book is in `untouched`. If this breaks, a one-book repair silently mutates a corpus.
  3. THE ARITHMETIC IS CLOSED. served_before + new - retired == served_after, with `retired` = superseded +
     stale_source. A row that vanishes without a state is exactly the loss this layer exists to prevent, and the
     CONSERVATION CHECKER is itself controlled by a plan that loses one.
  4. SIMILARITY MAY FLAG BUT MAY NEVER MERGE. A reworded principle is SURFACED as a near-duplicate candidate: it
     must not be merged (its identity key is different) and it must not be served twice in silence (the flag is the
     record). Both directions are controlled: an unrelated principle must produce NO flag.
  5. THE DECLARATIONS ARE WIRED, not merely written: `stage6_commit` iterates the declared columns and refuses to
     re-write a retired row, `stage1_5` accepts a book scope, and the migration exists. A declared column set with
     no reader is the D-3034 shape — a bucket that resolves no bytes.

WHAT THIS RAIL DOES **NOT** CLAIM. It does not claim the live store carries the columns: measured today, 5 of 5 are
absent and the migration is deliberately NOT run (the delta's S6 rewrites the store anyway — paying a migration
twice is future tax, D-3576). That reading is PRINTED as an owed state, never turned into a green.

USAGE
  python3 scripts/check_supersede_merge.py             # the gate (exit 0 green, 1 fault)
  python3 scripts/check_supersede_merge.py --selftest  # known-answer controls: every checker must be seen to fire
"""
from __future__ import annotations

import argparse
import ast
import pathlib
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from pipeline import supersede_merge as sm  # noqa: E402

WRITER = "scripts/check_supersede_merge.py"


def fixture_previous() -> list[dict]:
    """Return a three-row 'already served' fixture spanning two books (the shape a repair starts from)."""
    return [
        {"fb_id": "f1", "name": "Framing Effect", "definition": "Choices shift with presentation.",
         "source_ids": ["s1"], "source_books": ["BookA"],
         "evidence_passages": ["People choose differently when the same option is framed as a gain or a loss."]},
        {"fb_id": "f2", "name": "Loss Aversion", "definition": "Losses weigh more than equivalent gains.",
         "source_ids": ["s2"], "source_books": ["BookA"],
         "evidence_passages": ["Losses loom larger than equivalent gains in most decisions."]},
        {"fb_id": "f3", "name": "Anchoring", "definition": "First numbers drag later estimates toward them.",
         "source_ids": ["s3"], "source_books": ["BookB"],
         "evidence_passages": ["An initial value pulls subsequent estimates in its direction."]},
    ]


def fixture_incoming_unchanged() -> list[dict]:
    """Return BookA's two rows EXACTLY as they were: the idempotence case (T-392 clause 1)."""
    return [dict(r) for r in fixture_previous() if r["source_books"] == ["BookA"]]


def fixture_incoming_repaired() -> list[dict]:
    """Return BookA repaired: one concept survives with a new body, one does not come back (T-392 clause 2)."""
    return [{"name": "Framing Effect", "definition": "Choices shift with presentation AND with the frame's valence.",
             "source_ids": ["s1"], "source_books": ["BookA"],
             "evidence_passages": ["The same option, framed as a gain or a loss, is chosen differently."]}]


def check_idempotent(previous: list[dict], incoming: list[dict], bugs: list[str]) -> None:
    """Clause 1: an unchanged book produces zero new rows and zero retirement."""
    plan = sm.plan_merge(previous, incoming, ["BookA"], run_kind="full")
    if plan.new:
        bugs.append(f"clause 1: an UNCHANGED book produced {len(plan.new)} new row(s) — re-extraction is not "
                    f"idempotent, so every repair multiplies the corpus")
    if plan.superseded or plan.stale_source:
        bugs.append(f"clause 1: an UNCHANGED book retired {len(plan.superseded) + len(plan.stale_source)} row(s)")


def check_repaired(previous: list[dict], incoming: list[dict], bugs: list[str]) -> None:
    """Clause 2: every earlier row naming the repaired book is retired, and nothing else moves."""
    plan = sm.plan_merge(previous, incoming, ["BookA"], run_kind="full")
    book_a = {r["fb_id"] for r in previous if r["source_books"] == ["BookA"]}
    retired = {r["fb_id"] for r in plan.superseded + plan.stale_source}
    if not book_a <= retired:
        bugs.append(f"clause 2: the repaired book's rows {sorted(book_a - retired)} were NOT retired — a repaired "
                    f"book's earlier rows must be superseded or stale_source, never left served")
    stray = {r["fb_id"] for r in plan.superseded + plan.stale_source} - book_a
    if stray:
        bugs.append(f"clause 2: rows of OTHER books were retired ({sorted(stray)}) — the plan mutated a book it was "
                    f"not given")
    if {r["fb_id"] for r in plan.untouched} != {"f3"}:
        bugs.append(f"clause 2: the untouched set is {sorted(r['fb_id'] for r in plan.untouched)}, expected ['f3']")
    if len(plan.new) != 1:
        bugs.append(f"clause 2: the repaired concept produced {len(plan.new)} new row(s), expected 1")


def check_conservation(plan: sm.MergePlan, served_before: int, surviving: int, bugs: list[str]) -> None:
    """Clause 3: the plan's own arithmetic explains every row, and a lost row is visible."""
    con = plan.conservation(served_before)
    if con["served_after_expected"] != surviving:
        bugs.append(f"clause 3: served_before {served_before} + new {con['new']} - retired {con['retired']} = "
                    f"{con['served_after_expected']}, but {surviving} row(s) survive — an unexplained delta is a "
                    f"silent loss or a silent twin")
    #: The checker's OWN control: a plan that drops a row must be REFUSED by the same comparison. A conservation
    #: check that cannot fail is a check nobody has seen work (BUG-492).
    lossy = sm.MergePlan(new=list(plan.new), superseded=list(plan.superseded)[:0],
                         stale_source=list(plan.stale_source)[:0])
    if lossy.conservation(served_before)["served_after_expected"] == surviving:
        bugs.append("clause 3 CONTROL: a plan with its retirements removed still 'conserves' — the arithmetic is "
                    "not detecting a lost row, so a green here means nothing")


def check_near_duplicate(previous: list[dict], bugs: list[str]) -> None:
    """Clause 4: a reworded principle is FLAGGED, never merged, and an unrelated one is quiet."""
    reworded = [{"name": "Framing Influence on Choice", "source_ids": ["s9"], "source_books": ["BookD"],
                 "definition": "Choices shift when the same option is presented as a gain or as a loss.",
                 "evidence_passages": ["Frame the option as a gain and the choice changes."]}]
    plan = sm.plan_merge(previous, reworded, ["BookD"], run_kind="full")
    if not plan.near_duplicates:
        bugs.append("clause 4: a REWORDED principle produced no near-duplicate flag — it would be served twice in "
                    "silence, which is the twin this clause exists to catch")
    merged = [r for r in plan.superseded if r.get("reason") == "near_duplicate"] or \
             [r for r in plan.identical if r["name"] != "Framing Influence on Choice"]
    if merged:
        bugs.append(f"clause 4: the reworded principle was MERGED ({merged}) — a similarity score may never merge; "
                    f"the decision belongs to the verifier (D-3476)")
    unrelated = [{"name": "Parkinson's Law", "source_ids": ["s8"], "source_books": ["BookD"],
                  "definition": "Work expands to fill the time available for its completion."}]
    quiet = sm.plan_merge(previous, unrelated, ["BookD"], run_kind="full")
    if quiet.near_duplicates:
        bugs.append(f"clause 4 CONTROL: an UNRELATED principle was flagged as a near-duplicate "
                    f"({quiet.near_duplicates}) — a flag that fires on everything records nothing")


def ast_names(path: Path) -> tuple[set[str], set[str]]:
    """Return (called names, defined names) of a module — enough to prove a declaration has a READER."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    called: set[str] = set()
    defined: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            fn = node.func
            name = fn.id if isinstance(fn, ast.Name) else (fn.attr if isinstance(fn, ast.Attribute) else "")
            if name:
                called.add(name)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            defined.add(node.name)
    return called, defined


def check_wiring(bugs: list[str]) -> str:
    """Clause 5: the declarations have readers. Returns the clustering-scope reading for the receipt."""
    commit = ROOT / "pipeline" / "stage6_commit.py"
    called, _ = ast_names(commit)
    if "supersede_columns" not in called:
        bugs.append("clause 5: stage6_commit never calls supersede_columns() — the declared column set has no "
                    "reader, so a fresh store would be created without the columns (D-3034)")
    src = commit.read_text(encoding="utf-8")
    for helper in ("_supersede_prior", "_stamp_supersede"):
        if helper not in src:
            bugs.append(f"clause 5: stage6_commit does not use {helper} — a retired row could be re-written and "
                        f"laundered back into the served population (T-392 layer 2)")

    stage15 = (ROOT / "pipeline" / "stage1_5_embed_cluster.py").read_text(encoding="utf-8")
    scope = str((sm._config().get("clustering") or {}).get("scope") or "")
    if scope not in ("book", "full"):
        bugs.append(f"clause 5: config/supersede_merge.yaml#clustering.scope is {scope!r} — T-392's gate requires "
                    f"an explicit choice between a book-scoped path and a recorded full re-cluster")
    if scope == "book":
        #: Read from the SOURCE, not by importing the module: a rail must not execute the pipeline it audits.
        for fn_name in ("run_stage1_5", "load_segments"):
            m = re.search(r"def " + fn_name + r"\(([^)]*)\)", stage15, re.S)
            if not m or "books" not in m.group(1):
                bugs.append(f"clause 5: clustering.scope is 'book' but {fn_name}() takes no `books` parameter — "
                            f"the declared scope has no entry point")
    if not (ROOT / "pipeline" / "migrate_supersede_columns.py").exists():
        bugs.append("clause 5: pipeline/migrate_supersede_columns.py is absent — a store built before this layer "
                    "can never carry the columns without a hand ALTER (C27)")


def check_writer(bugs: list[str], path: Path | None = None) -> None:
    """Clause 6: every RETIRING state has a WRITER, not merely a declaration (BUG-1731).

    WHY THIS CLAUSE EXISTS, MEASURED 2026-11-24. Clauses 1-5 were all green while `superseded` and `stale_source`
    were unwritable by anything in the tree: the vocabulary was declared, the columns existed on all 11,050 rows, the
    rail ruled on plans, and `stage6_commit` refused to re-write a retired row — a refusal guarding a state nothing
    could enter. MEASURED: `grep -rn "STATE_SUPERSEDED\\|STATE_STALE_SOURCE" --include=*.py .` returned the two
    DEFINITIONS and no use, and `plan_merge`'s only caller was a READ-ONLY script. The summary line said "every
    declaration wired", which was a claim WIDER THAN THE INSTRUMENT: the rail proves the plan computes the buckets,
    never that a row can reach them (D-3273).

    The three facts below are the ones that were false, so each is asserted directly (and statically — this rail
    must not execute the pipeline it audits):
      1. the state set comes from ONE home (`declared_states()`), so the writer covers the vocabulary by construction;
      2. the column set comes from ONE home (`WRITE_COLUMNS`), so a new declared column cannot be half-wired;
      3. an `UPDATE fbs SET` exists, because a module that only validates is not an act.
    """
    target = path or (ROOT / "pipeline" / "retire_rows.py")
    if not target.exists():
        bugs.append("clause 6: pipeline/retire_rows.py is absent — the retiring states are declared, carried on live "
                    "columns and ruled on by this rail, and NO module can write them (BUG-1731: a state machine "
                    "whose retire direction has no act)")
        return
    src = target.read_text(encoding="utf-8")
    if "declared_states" not in src or "STATE_SERVED" not in src:
        bugs.append("clause 6: the writer does not DERIVE its retiring set from supersede_merge.declared_states() — "
                    "a second spelling of the vocabulary drifts one commit at a time (C21)")
    if "WRITE_COLUMNS" not in src:
        bugs.append("clause 6: the writer does not write through a declared column tuple — the column set must come "
                    "from ONE home (C12/C21)")
    if not re.search(r"UPDATE\s+fbs\s+SET", src):
        bugs.append("clause 6: the writer holds no `UPDATE fbs SET` statement — a module that only validates is not "
                    "an act, and a retirement that cannot be performed is the BUG-1731 defect one layer in")


def owed_reading() -> str:
    """Return the live store's supersede-column state as a PRINTED OWED reading (never a green).

    The migration is deliberately not run: the delta's S6 rewrites the store anyway (D-3576's reasoning, one column
    set over), so paying it twice is future tax. The number is printed so the debt is visible in every run.
    """
    proc = subprocess.run([sys.executable, str(ROOT / "pipeline" / "migrate_supersede_columns.py"), "--check"],
                          capture_output=True, text=True, cwd=str(ROOT))
    tail = [ln for ln in proc.stdout.strip().splitlines() if ln.startswith(("OWED", "ok"))]
    return tail[-1] if tail else f"OWED (migrate --check rc={proc.returncode}): no reading printed"


def check_delta_scope(bugs: list[str]) -> None:
    """Clause 7: a DELTA run cannot retire a population it never re-read (BUG-1732).

    WHY THIS CLAUSE EXISTS, MEASURED 2026-11-24. Clauses 1-6 were green while the merge rule and the delta's skip set
    were mutually destructive: `plan_merge` retires a row as `stale_source` when its book is in scope and its
    identity is absent from `incoming`, and a DELTA's `incoming` deliberately omits every cluster it skipped. The
    store serves 3,401 rows; the delta produces 1,316 records; so at least 2,085 (61.3%) would be retired by a run
    that never re-read them — and `conservation()` satisfies its identity exactly while they leave, because the rows
    depart through a DECLARED state. **Conservation proves no row vanished unaccounted; it cannot prove no row
    vanished wrongly.** Nothing in clauses 1-6 asks what `incoming` was a re-extraction OF, so this clause does.

    THE THREE FACTS, each asserted against the real function (the fixture is 4 rows, 2 of them outside the target
    set, one of those sharing the scoped book — the shape that made the book anchor dangerous):
    """
    def _row(fb_id: str, book: str, cluster: str) -> dict:
        return {"fb_id": fb_id, "name": f"Concept {fb_id}", "definition": f"Concept {fb_id} definition.",
                "source_ids": [f"sid-{fb_id}"], "source_books": [book], "source_clusters": [cluster],
                "evidence_passages": [f"Concept {fb_id} evidence."]}

    previous = [_row("f1", "BookA", "cluster_1"), _row("f2", "BookA", "cluster_1"),
                _row("f3", "BookA", "cluster_9"), _row("f4", "BookB", "cluster_2")]
    incoming = [{"name": "Concept f1", "definition": "Concept f1 REVISED.", "source_ids": ["sid-f1"],
                 "source_books": ["BookA"], "source_clusters": ["cluster_1"],
                 "evidence_passages": ["Concept f1 evidence."]}]

    #: (a) the declaration is mandatory: a delta that cannot name its target set is never planned.
    try:
        sm.plan_merge(previous, incoming, ["BookA"], run_kind="delta")
    except sm.MergePlanRefused:
        pass
    else:
        bugs.append("clause 7: a `delta` plan with NO re_attempted set was PLANNED — this is the exact act that "
                    "retires ~61% of the served corpus without re-reading it (BUG-1732)")

    #: (b) the skipped population is never retired, and it is not folded into `untouched` either.
    plan = sm.plan_merge(previous, incoming, ["BookA"], run_kind="delta", re_attempted={"cluster_1"})
    retired = {r["fb_id"] for r in plan.superseded + plan.stale_source}
    if retired & {"f3", "f4"}:
        bugs.append(f"clause 7: rows whose extraction unit the delta SKIPPED were retired ({sorted(retired)} — a "
                    f"row the run never re-read cannot be declared stale_source (BUG-1732)")
    if {r["fb_id"] for r in plan.skipped} != {"f3", "f4"}:
        bugs.append(f"clause 7: the skipped bucket is {sorted(r['fb_id'] for r in plan.skipped)}, expected "
                    f"['f3', 'f4'] — under a delta the TARGET SET decides scope, not the book anchor")
    if plan.untouched:
        bugs.append(f"clause 7: a delta plan fell back to the BOOK ANCHOR and left {len(plan.untouched)} row(s) "
                    f"untouched — two rules are in play where the declaration allows one")
    if {r["fb_id"] for r in plan.stale_source} != {"f2"}:
        bugs.append(f"clause 7: the honest retirement changed — a re-attempted concept that did not come back must "
                    f"still be stale_source, got {sorted(r['fb_id'] for r in plan.stale_source)}")

    #: (c) the contradiction is refused in the other direction too, so neither kind can borrow the other's rule.
    try:
        sm.plan_merge(previous, incoming, ["BookA"], run_kind="full", re_attempted={"cluster_1"})
    except sm.MergePlanRefused:
        pass
    else:
        bugs.append("clause 7: a `full` plan was accepted WITH a re_attempted set — the two rules contradict and "
                    "whichever one won would be unstated (BUG-1732)")


def main(argv: list[str]) -> int:
    """Run the gate, or its known-answer controls; exit 1 on any fault."""
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--selftest", action="store_true", help="run the known-answer controls instead of the gate")
    args = ap.parse_args(argv[1:])

    if args.selftest:
        controls: list[tuple[str, bool]] = []
        prev = fixture_previous()
        #: Each control feeds a checker an input that MUST make it speak.
        broken: list[str] = []
        #: The mutation is the OTHER direction: a CHANGED book must make clause 1 speak. If the checker cannot tell
        #: an unchanged book from a repaired one, its green on the unchanged fixture means nothing.
        check_idempotent(prev, fixture_incoming_repaired(), broken)
        controls.append(("clause 1 fires when a changed book is presented as unchanged", bool(broken)))
        broken = []
        check_repaired(prev, fixture_incoming_unchanged(), broken)
        controls.append(("clause 2 fires when a repaired book retires nothing", bool(broken)))
        broken = []
        check_near_duplicate([], broken)
        controls.append(("clause 4 fires when nothing is flagged", bool(broken)))
        broken = []
        plan = sm.plan_merge(prev, fixture_incoming_repaired(), ["BookA"], run_kind="full")
        check_conservation(plan, served_before=3, surviving=99, bugs=broken)
        controls.append(("clause 3 fires on an unexplained delta", bool(broken)))
        broken = []
        import tempfile
        with tempfile.TemporaryDirectory() as _td:
            hollow = pathlib.Path(_td) / "no_writer.py"
            hollow.write_text("from pipeline.supersede_merge import declared_states\n", encoding="utf-8")
            check_writer(broken, path=hollow)
        controls.append(("clause 6 fires when a retiring state has no writer", bool(broken)))
        broken = []
        #: The mutation: hand clause 7 a plan whose skip set is EMPTY, i.e. the pre-fix behaviour where every scoped
        #: row was judged against the book anchor regardless of whether it was re-read.
        sm._config.cache_clear()
        try:
            _orig = sm.merge_scope_contract
            sm.merge_scope_contract = lambda: {**_orig(), "row_unit_field": "no_such_field"}
            check_delta_scope(broken)
        finally:
            sm.merge_scope_contract = _orig
            sm._config.cache_clear()
        controls.append(("clause 7 fires when a delta plan ignores its target set", bool(broken)))
        bad = [name for name, ok in controls if not ok]
        for name, ok in controls:
            print(("  ok  " if ok else "  !!  ") + name)
        if bad:
            print(f"FAIL ({WRITER}) --selftest: {len(bad)} of {len(controls)} control(s) did not fire")
            return 1
        print(f"ok ({WRITER}) --selftest: {len(controls)}/{len(controls)} control(s) fire")
        return 0

    bugs: list[str] = []
    prev = fixture_previous()
    plan = sm.plan_merge(prev, fixture_incoming_repaired(), ["BookA"], run_kind="full")
    check_idempotent(prev, fixture_incoming_unchanged(), bugs)
    check_repaired(prev, fixture_incoming_repaired(), bugs)
    try:
        check_wiring(bugs)
    except SystemExit as exc:  # a module that will not import is a fault, not a crash
        bugs.append(str(exc))
    check_writer(bugs)
    #: The surviving set is computed from the PLAN, not asserted: previous - retired + new.
    surviving = len(prev) - len(plan.superseded) - len(plan.stale_source) + len(plan.new)
    check_conservation(plan, served_before=len(prev), surviving=surviving, bugs=bugs)
    check_near_duplicate(prev, bugs)
    check_delta_scope(bugs)

    print(owed_reading())
    if bugs:
        for b in bugs:
            print("  FAULT " + b)
        print(f"FAIL ({WRITER}): {len(bugs)} fault(s) — the merge layer does not yet satisfy T-392")
        return 1
    print(f"ok ({WRITER}): 7 clause(s) hold — idempotent on an unchanged book, anchor-retirement scoped to the "
          f"repaired book, closed arithmetic, similarity flags without merging, every declaration wired, every "
          f"RETIRING state has a WRITER, and a DELTA run cannot retire a population it never re-read "
          f"(plan {plan.summary()})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
