#!/usr/bin/env python3
"""Refuse a cross-batch update contract that the code does not implement.

WHY THIS RAIL EXISTS (owner question, 2026-11-18). "If a future batch affects an old batch, how do
they get synced - metadata, content_type, extraction_type, depth, domain, discipline, the body
fields?" The true answer was spread across `config/accumulate.yaml#merge_fields`, one UPDATE dict
inside `pipeline/evidence_accumulator.py::_apply`, four columns repaired by BUG-1435, four columns
still naming the first generation, and about ten one-shot remediation scripts. No single artefact
joined them, so the honest answer to the owner was "it depends which column you mean".

`config/cross_batch_updates.yaml` is that artefact. This rail is what stops it becoming prose.

WHAT IT JOINS (four joins, each a different failure):
  A. DECLARATION vs STORE COLUMNS   every column the serving store carries is declared EXACTLY
     once. An omission is the defect: a column nobody classified reads as "ungoverned" and the
     next writer may do as it likes. A GHOST (declared, not in the store) is the mirror fault.
  B. DECLARATION vs CODE            the set of columns declared `union | recompute |
     conditional_flip` must EQUAL the set of keys `_apply` actually assigns as literals, read from
     the AST. This is the join that would have caught BUG-1435 on the day it was written: four
     columns were silently frozen while their siblings were recomputed, and only prose said so.
     SCOPE, stated: `fill_only` is written through a loop with a variable key (`updates[f]`), so it
     cannot be read from the AST; it is joined separately in C.
  C. DECLARATION vs ITS OTHER CONFIG   the `fill_only` set must EQUAL
     `config/accumulate.yaml#accumulate.merge_fields`, and the code must still loop over that key.
     Two lists of the same seven fields, joined, or one of them drifts.
  D. NEVER-WRITABLE vs CODE         `adjudication_required | union_owed | frozen | observable` and
     the code's write set must be DISJOINT. A frozen column that the accumulator writes is a
     silent category rewrite; an `union_owed` column that it writes is a debt paid without the
     register noticing.

AND ONE CENSUS, because a rule with no population is a rule nobody can see: the count of served
concepts carrying TWO different ontological labels is reported against
`adjudication_ceiling` (declared 0). MEASURED 2026-11-18: 1. The ceiling is unreachable until the
candidate-raising instrument exists (T-392 limb 4), so the count is reported every run - never
silently tolerated, never silently green.

Usage:
    python3 scripts/check_cross_batch_updates.py
    python3 scripts/check_cross_batch_updates.py --selftest
"""

from __future__ import annotations

import argparse
import ast
import sqlite3
import sys
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))  # repo idiom: the store's path lives in pipeline.pipeline_paths

CONFIG_REL = "config/cross_batch_updates.yaml"
ACCUMULATE_REL = "config/accumulate.yaml"
ACCUMULATOR_REL = "pipeline/evidence_accumulator.py"

OUTCOMES: tuple[str, ...] = (
    "union",
    "recompute",
    "conditional_flip",
    "fill_only",
    "adjudication_required",
    "union_owed",
    "frozen",
    "observable",
)
#: The outcomes a later batch is licensed to WRITE. Everything else must never appear in code.
WRITABLE: frozenset[str] = frozenset({"union", "recompute", "conditional_flip", "fill_only"})
#: The outcomes that must never be written by the accumulator.
NEVER_WRITABLE: frozenset[str] = frozenset(
    {"adjudication_required", "union_owed", "frozen", "observable"}
)


def load_config(path: Path | None = None) -> dict:
    """Read the declaration. Missing or unparseable is a FAULT at the call site, never a default."""
    p = Path(path) if path else REPO / CONFIG_REL
    if not p.is_file():
        raise FileNotFoundError(f"check_cross_batch_updates: missing {p} - fail-closed (C12/C16)")
    return yaml.safe_load(p.read_text(encoding="utf-8")) or {}


def declared_by_outcome(cfg: dict) -> tuple[dict[str, list[str]], list[str]]:
    """Flatten the declaration into {outcome: [columns]}, collecting every declaration fault."""
    faults: list[str] = []
    fields = cfg.get("fields")
    if not isinstance(fields, dict) or not fields:
        return {}, ["`fields` is absent or empty - a contract with no fields declares nothing"]
    out: dict[str, list[str]] = {}
    seen: dict[str, str] = {}
    for outcome, block in fields.items():
        if outcome not in OUTCOMES:
            faults.append(f"unknown outcome {outcome!r} - outcomes are {list(OUTCOMES)}")
            continue
        cols = block.get("columns") if isinstance(block, dict) else None
        if not isinstance(cols, list) or not cols:
            faults.append(f"outcome {outcome!r} declares no columns - an empty group is not a rule")
            continue
        if not isinstance(block.get("why"), str) or not block["why"].strip():
            faults.append(f"outcome {outcome!r} has no `why` - an undeclared reason is a label, not a rule (BUG-492)")
        if outcome == "union_owed" and not block.get("bug"):
            faults.append("`union_owed` must name the bug that owes it, or it is an unowned debt")
        out[outcome] = [str(c) for c in cols]
        for c in out[outcome]:
            if c in seen:
                faults.append(f"column {c!r} is declared TWICE ({seen[c]} and {outcome}) - one column, one rule")
            seen[c] = outcome
    return out, faults


def store_columns(db_path: Path | None = None) -> list[str] | None:
    """The serving store's own column list, or None when the store is absent (never a silent [])."""
    if db_path is None:
        from pipeline.pipeline_paths import DB_PATH as _declared  # an import failure must RAISE

        db_path = _declared
    p = Path(db_path)
    if not p.is_file():
        return None
    conn = sqlite3.connect(f"file:{p}?mode=ro", uri=True)
    try:
        return [r[1] for r in conn.execute("PRAGMA table_info(fbs)")]
    finally:
        conn.close()


def code_write_set(path: Path | None = None) -> tuple[set[str], bool]:
    """Every column `_apply` assigns as a literal, read from the AST, plus "does it loop merge_fields".

    Read rather than executed: the rail must work on a tree where the store is absent, and a
    monkeypatched module would make the join test itself.
    """
    p = Path(path) if path else REPO / ACCUMULATOR_REL
    tree = ast.parse(p.read_text(encoding="utf-8"))
    keys: set[str] = set()
    loops_merge_fields = False
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "_apply":
            for sub in ast.walk(node):
                if isinstance(sub, ast.Assign):
                    for tgt in sub.targets:
                        if isinstance(tgt, ast.Name) and tgt.id == "updates" and isinstance(sub.value, ast.Dict):
                            for k in sub.value.keys:
                                if isinstance(k, ast.Constant) and isinstance(k.value, str):
                                    keys.add(k.value)
                        if (
                            isinstance(tgt, ast.Subscript)
                            and isinstance(tgt.value, ast.Name)
                            and tgt.value.id == "updates"
                            and isinstance(tgt.slice, ast.Constant)
                            and isinstance(tgt.slice.value, str)
                        ):
                            keys.add(tgt.slice.value)
                if isinstance(sub, ast.For) and isinstance(sub.iter, ast.Name) and sub.iter.id == "merge_fields":
                    loops_merge_fields = True
    return keys, loops_merge_fields


def census(declared: dict[str, list[str]], store: list[str] | None, code_keys: set[str],
           loops: bool, cfg: dict, accumulate: dict | None,
           adjudication_population: int | None = None) -> tuple[list[str], dict]:
    """Run the four joins and the adjudication census. Returns (faults, report)."""
    faults: list[str] = []
    report: dict = {}

    writable = {c for o in declared for c in declared.get(o, []) if o in WRITABLE}
    literal_writable = (
        set(declared.get("union", []))
        | set(declared.get("recompute", []))
        | set(declared.get("conditional_flip", []))
    )
    never = {c for o in declared for c in declared.get(o, []) if o in NEVER_WRITABLE}

    # JOIN A - declaration vs the store's own column list.
    if store is None:
        report["store"] = "absent"
        print("  store absent - joins A and D are SKIPPED, and this line is the record of it (never a silent pass)")
    else:
        report["store"] = f"{len(store)} column(s)"
        all_declared = {c for cols in declared.values() for c in cols}
        missing = sorted(set(store) - all_declared)
        ghosts = sorted(all_declared - set(store))
        if missing:
            faults.append(
                f"{len(missing)} store column(s) are declared NOWHERE - ungoverned, so the next writer may "
                f"do as it likes: {missing[:12]}"
            )
        if ghosts:
            faults.append(f"{len(ghosts)} declared column(s) are not in the store (a ghost rule): {ghosts[:12]}")

    # JOIN B - declaration vs the code's literal write set. The BUG-1435 catch.
    unwritten = sorted(literal_writable - code_keys)
    undeclared = sorted(code_keys - writable)
    if unwritten:
        faults.append(
            f"{len(unwritten)} column(s) are declared writable by a later batch but `_apply` never assigns them "
            f"- the contract promises a write that does not exist: {unwritten}"
        )
    if undeclared:
        faults.append(
            f"{len(undeclared)} column(s) `_apply` writes are not declared writable - the code grants itself "
            f"a licence the contract does not: {undeclared}"
        )

    # JOIN C - the two lists of between-batch body fields.
    merge = (accumulate or {}).get("merge_fields") if isinstance(accumulate, dict) else None
    if merge is None:
        faults.append("config/accumulate.yaml has no #accumulate.merge_fields - the code loops over a key that does not exist")
    else:
        if set(map(str, merge)) != set(declared.get("fill_only", [])):
            faults.append(
                "the `fill_only` set and config/accumulate.yaml#accumulate.merge_fields disagree - two lists "
                f"of one rule: declared={sorted(declared.get('fill_only', []))} config={sorted(map(str, merge))}"
            )
        if not loops:
            faults.append("`_apply` no longer loops over `merge_fields` - the declared fill must be the written fill")

    # JOIN D - nothing in the never-writable classes may appear in code.
    breached = sorted(never & code_keys)
    if breached:
        faults.append(
            f"{len(breached)} column(s) declared NEVER writable are written by `_apply`: {breached} - a frozen "
            "category rewritten by evidence, or a debt paid without the register seeing it"
        )

    # CENSUS - the population that owes an adjudication instrument.
    ceiling = cfg.get("adjudication_ceiling")
    if not isinstance(ceiling, int):
        faults.append("adjudication_ceiling is not an integer - a ceiling must be COUNTED, never assumed")
    elif store is not None:
        try:
            n = adjudication_population
            if n is not None:
                raise StopIteration  # injected by a control: never read the live store
            from pipeline.pipeline_paths import DB_PATH

            conn = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
            try:
                n = conn.execute(
                    "SELECT COUNT(*) FROM (SELECT concept_key FROM fbs GROUP BY concept_key "
                    "HAVING COUNT(DISTINCT content_type) > 1)"
                ).fetchone()[0]
            finally:
                conn.close()
        except StopIteration:
            pass
        except Exception as exc:  # pragma: no cover - store shape guard
            faults.append(f"could not measure the adjudication population: {exc!r} (fail-closed, C16)")
            n = None
        if n is not None:
            report["adjudication_population"] = n
            report["adjudication_ceiling"] = ceiling
            instrument = cfg.get("adjudication_instrument")
            report["adjudication_instrument"] = instrument or "ABSENT"
            if n > ceiling:
                faults.append(
                    f"{n} served concept(s) carry TWO different ontological labels, over a counted ceiling of "
                    f"{ceiling} - an unresolved contradiction inside the knowledge layer is growing, and "
                    f"adjudication_instrument is {instrument or 'None'} so nothing can raise the revision. The label "
                    "is mutable only by decree, while config/content_types.yaml:32 declares it is decided by "
                    "epistemic status. Build the candidate-raising surface (T-392 limb 4, D-3476)"
                )
            elif n > 0 and not instrument:
                print(f"  note             : {n} known cross-label concept(s) sit at the counted baseline and NO "
                      "instrument can raise the revision yet - owed by T-392 limb 4 / BUG-1603")

    report["fill_only"] = len(declared.get("fill_only", []))
    report["union_owed"] = declared.get("union_owed", [])
    report["writable"] = len(writable)
    return faults, report


# ── controls: known-answer ────────────────────────────────────────────────────────────────────────
def _fixture() -> tuple[dict, list[str], set[str], dict]:
    """A tiny declaration whose four joins all hold by construction."""
    cfg = {
        "adjudication_ceiling": 0,
        "adjudication_instrument": None,
        "fields": {
            "union": {"why": "w", "columns": ["source_ids"]},
            "recompute": {"why": "w", "columns": ["source_diversity"]},
            "conditional_flip": {"why": "w", "columns": ["is_convergent"]},
            "fill_only": {"why": "w", "columns": ["definition", "mechanism"]},
            "adjudication_required": {"why": "w", "columns": ["content_type"]},
            "union_owed": {"why": "w", "bug": "BUG-1435", "columns": ["source_segments"]},
            "frozen": {"why": "w", "columns": ["fb_id", "name"]},
            "observable": {"why": "w", "columns": ["usage_count"]},
        },
    }
    store = ["source_ids", "source_diversity", "is_convergent", "definition", "mechanism",
             "content_type", "source_segments", "fb_id", "name", "usage_count"]
    code = {"source_ids", "source_diversity", "is_convergent"}
    return cfg, store, code, {"merge_fields": ["definition", "mechanism"]}


def selftest() -> int:
    """Known-answer controls: every join must FIRE on a broken fixture, not only pass on a good one."""
    held = 0
    total = 0

    def check(label: str, condition: bool, detail: object = None) -> None:
        nonlocal held, total
        total += 1
        if condition:
            held += 1
            print(f"  ok   {label}")
        else:
            print(f"  FAIL {label}  {detail}")

    cfg, store, code, acc = _fixture()
    declared, faults = declared_by_outcome(cfg)
    check("a well-formed declaration parses with no fault", faults == [], faults)

    faults, _ = census(declared, store, code, True, cfg, acc, 0)
    check("a declaration the code implements is CLEAN", faults == [], faults)

    # JOIN A
    faults, _ = census(declared, store + ["jargon"], code, True, cfg, acc, 0)
    check("an UNGOVERNED store column is a FAULT", any("ungoverned" in f for f in faults), faults)
    faults, _ = census(declared, store[:-1], code, True, cfg, acc, 0)
    check("a GHOST declared column is a FAULT", any("ghost rule" in f for f in faults), faults)

    # JOIN B - the BUG-1435 catch, both directions.
    faults, _ = census(declared, store, code | {"citation"}, True, cfg, acc, 0)
    check("a column the code WRITES that the contract does not license is a FAULT",
          any("licence the contract does not" in f for f in faults), faults)
    cfg2, _, _, _ = _fixture()
    cfg2["fields"]["recompute"]["columns"] = ["source_diversity", "citation"]
    declared2, _ = declared_by_outcome(cfg2)
    faults, _ = census(declared2, store, code, True, cfg, {"merge_fields": ["definition", "mechanism"]}, 0)
    check("a column the contract promises to write that the code never assigns is a FAULT "
          "(the BUG-1435 shape)", any("promises a write that does not exist" in f for f in faults), faults)

    # JOIN C
    faults, _ = census(declared, store, code, True, cfg, {"merge_fields": ["definition"]}, 0)
    check("a fill_only set that disagrees with accumulate.merge_fields is a FAULT",
          any("two lists" in f for f in faults), faults)
    faults, _ = census(declared, store, code, False, cfg, acc, 0)
    check("a code path that stopped looping merge_fields is a FAULT", any("no longer loops" in f for f in faults), faults)

    # JOIN D
    faults, _ = census(declared, store, code | {"content_type"}, True, cfg, acc, 0)
    check("writing a NEVER-writable column is a FAULT", any("NEVER writable" in f for f in faults), faults)

    # the growth guard: the failure the counted baseline exists to catch
    faults, _ = census(declared, store, code, True, cfg, acc, 2)
    check("a cross-label population GROWING past its counted ceiling is a FAULT",
          any("counted ceiling" in f for f in faults), faults)

    # declaration-shape faults
    cfg3, _, _, _ = _fixture()
    cfg3["fields"]["strange"] = {"why": "w", "columns": ["x"]}
    _, faults = declared_by_outcome(cfg3)
    check("an unknown outcome is a FAULT", any("unknown outcome" in f for f in faults), faults)

    cfg4, _, _, _ = _fixture()
    cfg4["fields"]["frozen"]["columns"].append("source_ids")
    _, faults = declared_by_outcome(cfg4)
    check("a column declared TWICE is a FAULT", any("declared TWICE" in f for f in faults), faults)

    cfg5, _, _, _ = _fixture()
    del cfg5["fields"]["union_owed"]["bug"]
    _, faults = declared_by_outcome(cfg5)
    check("an `union_owed` with no bug is a FAULT (an unowned debt)", any("unowned debt" in f for f in faults), faults)

    print(f"\n  controls {held}/{total} held")
    return 0 if held == total else 1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Join the cross-batch update contract to the code and the store.")
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args(argv)
    if args.selftest:
        return selftest()

    cfg = load_config()
    declared, faults = declared_by_outcome(cfg)
    if faults:
        print("cross-batch update contract: FAIL")
        for f in faults:
            print(f"  - {f}")
        return 1
    acc = yaml.safe_load((REPO / ACCUMULATE_REL).read_text(encoding="utf-8"))
    code_keys, loops = code_write_set()
    store = store_columns()
    joins, report = census(declared, store, code_keys, loops, cfg, acc.get("accumulate") if acc else None)

    print("cross-batch update contract")
    print(f"  store            : {report.get('store')}")
    print(f"  writable columns : {report['writable']}  (union + recompute + conditional_flip + fill_only)")
    print(f"  fill_only        : {report['fill_only']} body field(s), joined to accumulate.merge_fields")
    print(f"  union_owed       : {report['union_owed']}")
    if "adjudication_population" in report:
        print(f"  adjudication     : population {report['adjudication_population']} against ceiling "
              f"{report['adjudication_ceiling']}, instrument {report['adjudication_instrument']}")
    if joins:
        print("FAIL cross-batch updates: the declaration and the code disagree")
        for f in joins:
            print(f"  - {f}")
        return 1
    print("ok cross-batch updates: every store column is classified once, and the code writes exactly what the")
    print("   contract licenses - no frozen label is rewritten and no promised write is missing")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
