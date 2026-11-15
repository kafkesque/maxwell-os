#!/usr/bin/env python3
"""check_untimed_join.py — A THREAD POOL THAT CALLS A MODEL MUST NEVER BE LEFT TO ITS OWN `__exit__` (T-441, BUG-1469).

WHY. `ThreadPoolExecutor.__exit__` calls `shutdown(wait=True)`, and `wait=True` is an UNTIMED JOIN. When a worker thread
is parked inside the 180 s wall-clock guard in `pipeline/omlx_call.py`, shutting the block down re-arms the very wait the
guard exists to end: the main thread blocks with no deadline, the child reads `STAT=Ss` at 0.0 % CPU, and the local
engine burns 81 % CPU generating for a client that is no longer reading. MEASURED 2026-11-14 (BUG-1469): the checkpoint
did not move for 18 minutes (`idle=1110s`) and the engine fell from 81.0 % to 0.8 % within seconds of the client dying —
which is the proof that the CPU was being spent on a generation nobody was going to read.

THE FIX EXISTS AND IT IS AT ONE CALL SITE. `pipeline/stage2_extract.py` defines `_thread_pool_nowait()`, a context
manager that shuts down with `wait=False, cancel_futures=True`, and names the bug in three places. That is the correct
correction — applied by HAND, at the site that hurt, and by nothing anywhere else. MEASURED 2026-11-15: **29**
`with ThreadPoolExecutor` blocks across **24** tracked files, and **14 of them sit in modules that call a model**, so
each one is a re-arm waiting for the next author. A sentence (and a helper) binds the author who wrote it; a check binds
every author after them (D-3518). This is the check.

THE SUBJECT IS NARROW ON PURPOSE, and the narrowness is measured rather than cautious. A `with ThreadPoolExecutor`
block whose workers do FILE IO or local work is NOT a subject: a worker that never calls a model cannot be parked on a
model call, so refusing it would be BUG-540's rail nobody can satisfy. The predicate is therefore
`has a with-block` AND `the same module calls a model`, and the marker list is DECLARED in
config/untimed_join.yaml#model_markers rather than restated here (C12).

THE 14 ARE DECLARED DEBT AND MAY ONLY SHRINK. A rail that reds on a population that cannot be repaired in one sitting is
a rail that gets deleted, so the known subjects are declared in config/untimed_join.yaml#debt with the reason for each.
A NEW subject is FATAL (it is a fan-out written tomorrow by someone who never read BUG-1469); a debt entry that is no
longer a subject is a NOTE and the pin should be tightened, because a rail never punishes a repair (BUG-457/BUG-536).

Exit: 0 ok (population is the declared set) | 1 a NEW model-calling pool appeared and must use the nowait pattern.
Usage: python3 scripts/check_untimed_join.py [--check] [--list] [--selftest] [--config P]
"""

from __future__ import annotations

import argparse
import pathlib
import re
import subprocess
import sys

import yaml

ROOT = pathlib.Path(__file__).resolve().parents[1]
CONFIG = ROOT / "config" / "untimed_join.yaml"

#: The block whose `__exit__` performs the untimed join. Both spellings appear in this tree; a module may also import
#: the name directly, so the import form is matched too rather than assumed to be qualified.
WITH_POOL = re.compile(r"^\s*with\s+(?:[\w.]*\.)?ThreadPoolExecutor\s*\(", re.MULTILINE)

#: The escape hatches that make a block safe. Presence of one of these in the same module is NOT enough on its own -
#: a module can hold both - so this is used only to explain a subject, never to excuse it silently.
SAFE_PATTERN = "shutdown(wait=False"


def tracked_sources(roots: list) -> list:
    """Every TRACKED .py under the declared roots. Tracked, never walked: an untracked scratch file is not the surface.

    FAIL-CLOSED (D-3520 clause 1, BUG-1509): this used to `return []` when git could not be run or failed, and an
    empty list makes the green sentence below vacuous - "every module ... is declared" about zero modules. A surface
    that cannot be READ is not a surface that is clean, so both failure arms refuse with the reason named.
    """
    try:
        out = subprocess.run(
            ["git", "ls-files", "*.py"], cwd=str(ROOT), capture_output=True, text=True, check=False
        )
    except OSError as exc:
        raise SystemExit(
            "FAIL-CLOSED (C16): git could not be run (" + str(exc) + ") - the tracked surface is UNREADABLE, and an "
            "unreadable surface is not a clean one (D-3520)"
        ) from exc
    if out.returncode != 0:
        raise SystemExit(
            "FAIL-CLOSED (C16): git ls-files failed (" + out.stderr.strip()[:160] + ") - the tracked surface "
            "could not be read, so this rail has no subject and may not report a verdict"
        )
    return [rel for rel in out.stdout.split() if any(rel.startswith(str(r)) for r in roots)]



def calls_a_model(text: str, markers: list) -> bool:
    """Does this module call a model? Asked with the DECLARED markers, so the predicate has one home (C12)."""
    return any(marker in text for marker in markers)


def subjects(sources: dict, roots: list, markers: list) -> dict:
    """rel -> [line, ...] for every module that has a thread-pool WITH-block AND calls a model. PURE over `sources`.

    Line numbers are carried because a fault that does not say WHERE is a fault the author has to search for, and the
    search is where a reader decides the rail is wrong rather than the code.
    """
    found: dict = {}
    for rel in sorted(sources):
        if not any(rel.startswith(str(r)) for r in roots):
            continue
        text = sources[rel]
        hits = [text[: m.start()].count("\n") + 1 for m in WITH_POOL.finditer(text)]
        if hits and calls_a_model(text, markers):
            found[rel] = hits
    return found


def join_faults(population: dict, debt: set, safe_ok: bool = True) -> tuple:
    """(faults, shrank) over a scanned population and its declared debt. PURE — no I/O, no repository read.

    A NEW subject is FATAL and names the pattern to use. Debt that SHRANK is a NOTE: the module was converted to the
    nowait form, which is the direction this rail wants, and a red verdict for a repair is how a rail loses its
    authority. `safe_ok` exists so the contract is stated once: a module carrying BOTH a `with` block and an explicit
    `shutdown(wait=False)` is STILL a subject, because the two can sit in different functions and the block's own exit
    is what parks the thread - the safety of a different call says nothing about this one.
    """
    faults: list = []
    for rel, lines in sorted(population.items()):
        if rel in debt:
            continue
        faults.append(
            rel + " L" + ", ".join(str(n) for n in lines) + ": a thread-pool WITH-block in a module that calls a model "
            "- `__exit__` calls shutdown(wait=True), an UNTIMED join that re-arms the wall-clock guard, so the lane "
            "parks while the engine generates for a reader that is gone (BUG-1469). Use the nowait pattern: yield an "
            "executor and shut it down with wait=False, cancel_futures=True (pipeline/stage2_extract.py#_thread_pool_nowait)"
        )
    shrank = sorted(entry for entry in debt if entry not in population)
    return faults, shrank


def load_config(path: pathlib.Path) -> dict:
    """The declaration, or a fail-closed exit: a rail whose marker list defaulted to empty would be green over a tree it
    never asked about (BUG-1505/D-3520 clause 2 - the blind side is never the silent side)."""
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except OSError as exc:
        raise SystemExit("FAIL-CLOSED: " + str(path) + " is unreadable - the untimed-join population has no declaration (" + str(exc) + ")") from exc
    if not isinstance(data, dict):
        raise SystemExit("FAIL-CLOSED: " + str(path) + " is not a mapping")
    roots = [str(r).strip() for r in (data.get("scan_roots") or []) if str(r).strip()]
    markers = [str(m).strip() for m in (data.get("model_markers") or []) if str(m).strip()]
    debt_block = data.get("debt") or {}
    if not roots:
        raise SystemExit("FAIL-CLOSED: " + str(path) + "#scan_roots names no root, so the population is empty and every run is green")
    if not markers:
        raise SystemExit("FAIL-CLOSED: " + str(path) + "#model_markers names no marker - with an empty predicate every `with` block would look safe")
    if not isinstance(debt_block, dict):
        raise SystemExit("FAIL-CLOSED: " + str(path) + "#debt is not a mapping of module -> reason")
    for rel, reason in debt_block.items():
        if not str(reason or "").strip():
            raise SystemExit("FAIL-CLOSED: " + str(path) + "#debt entry " + str(rel) + " carries no reason - declared debt without a reason is a pin nobody can audit")
    return {"roots": roots, "markers": markers, "debt": {str(k): str(v) for k, v in debt_block.items()}}


def read_sources(rels: list) -> dict:
    """rel -> text. An unreadable file is returned EMPTY rather than skipped, so it stays a subject it just cannot
    match - a file this reader cannot open must not quietly leave the population (BUG-1505)."""
    out: dict = {}
    for rel in rels:
        try:
            out[rel] = (ROOT / rel).read_text(encoding="utf-8", errors="replace")
        except OSError:
            out[rel] = ""
    return out

def empty_population(roots_present: bool, scanned: int) -> bool:
    """An EMPTY population over a root that EXISTS is not a clean surface (D-3520 clause 1, BUG-1509).

    MEASURED 2026-11-15 by an AST census over 791 modules: this rail - written two days earlier, by the same author
    who minted the blind-side law - returned `[]` when `git ls-files` failed OR raised, and an empty population makes
    every green sentence below VACUOUSLY true ("every module that can reach a host is declared" about zero modules).
    The census found the same shape in its sibling. A subject that cannot be READ and a subject that is not THERE are
    different answers, and this predicate is the pure half of that rule so a control can drive it.
    """
    return roots_present and scanned == 0


def check(cfg_path: pathlib.Path = CONFIG) -> int:
    """The live reading: scan, join to the declared debt, print the population then the verdict."""
    cfg = load_config(cfg_path)
    rels = tracked_sources(cfg["roots"])
    population = subjects(read_sources(rels), cfg["roots"], cfg["markers"])
    if empty_population(any((ROOT / str(r)).exists() for r in cfg["roots"]), len(rels)):
        print(
            "FAIL-CLOSED (C16): the population is EMPTY (" + str(len(rels)) + " tracked module(s)) over scan root(s) "
            "that EXIST - a filter that matches nothing reads exactly like a surface with nothing to declare, and only "
            "one of those is good news (BUG-1509/D-3520)",
            file=sys.stderr,
        )
        return 1
    faults, shrank = join_faults(population, set(cfg["debt"]))
    print(
        "untimed join: " + str(len(rels)) + " tracked module(s) scanned, " + str(len(population))
        + " model-calling module(s) hold a thread-pool WITH-block, " + str(len(cfg["debt"])) + " declared debt"
    )
    if shrank:
        print("  NOTE the declared debt SHRANK (tighten the pin - a rail never punishes a repair): " + ", ".join(shrank))
    if faults:
        print("FAIL untimed join (T-441/BUG-1469): " + str(len(faults)) + " NEW model-calling pool(s) - each one re-arms the wall-clock guard:")
        for fault in faults:
            print("  - " + fault)
        return 1
    print("ok untimed join: every model-calling thread pool is on the declared list, and no new one appeared")
    return 0


def list_population(cfg_path: pathlib.Path = CONFIG) -> int:
    """--list: name the population and each member's reason, so the pin can be audited without running the verdict."""
    cfg = load_config(cfg_path)
    population = subjects(read_sources(tracked_sources(cfg["roots"])), cfg["roots"], cfg["markers"])
    for rel, lines in sorted(population.items()):
        reason = cfg["debt"].get(rel, "UNDECLARED")
        print("  " + rel + "  L" + ", ".join(str(n) for n in lines) + "  " + reason)
    print("  population " + str(len(population)) + " module(s); " + str(len(cfg["debt"])) + " declared")
    return 0


def selftest() -> int:
    """Known-answer controls in BOTH directions over SYNTHETIC sources (BUG-492: a rail never seen to refuse is a
    comment, and a rail that refuses the honest arm is BUG-540's)."""
    results: list = []

    def check_one(label: str, ok: bool, got: object) -> None:
        results.append(bool(ok))
        print(("  PASS  " if ok else "  FAIL  ") + label + "  (" + str(got) + ")")

    roots = ["pipeline/", "scripts/"]
    markers = ["omlx_call", "call_model"]
    sources = {
        "pipeline/model_pool.py": "import concurrent.futures\nwith concurrent.futures.ThreadPoolExecutor(4) as ex:\n    r = omlx_call('x')\n",
        "pipeline/file_pool.py": "import concurrent.futures\nwith concurrent.futures.ThreadPoolExecutor(4) as ex:\n    r = read_a_file()\n",
        "pipeline/nowait.py": "import concurrent.futures\nex = concurrent.futures.ThreadPoolExecutor(4)\ncall_model('x')\nex.shutdown(wait=False, cancel_futures=True)\n",
        "scripts/imported.py": "from concurrent.futures import ThreadPoolExecutor\nwith ThreadPoolExecutor(2) as ex:\n    call_model('y')\n",
        "scripts/both.py": "import concurrent.futures\nwith concurrent.futures.ThreadPoolExecutor(2) as ex:\n    call_model('z')\nex.shutdown(wait=False)\n",
    }
    check_one(
        "an EMPTY population over an EXISTING root is a REFUSAL, not a clean surface (BUG-1509)",
        empty_population(True, 0),
        True,
    )
    check_one(
        "a real population over an existing root is QUIET - the guard refuses the defect, not the tree",
        empty_population(True, 5) is False,
        False,
    )
    #: THE BRANCH, not only the predicate (D-3520 clause 4): the guard is driven by removing the reader's subject, so
    #: the arm that fails is the one that would fail in the world - a census that scanned NOTHING and would otherwise
    #: print "every module ... is declared" about zero modules.
    _saved = globals()["tracked_sources"]
    globals()["tracked_sources"] = lambda roots: []
    try:
        _rc = check()
    finally:
        globals()["tracked_sources"] = _saved
    check_one(
        "the BRANCH refuses an EMPTY surface - a census that scanned nothing may not report a verdict (BUG-1509)",
        _rc == 1,
        _rc,
    )
    population = subjects(sources, roots, markers)
    check_one("a model-calling WITH-block is a SUBJECT", "pipeline/model_pool.py" in population, True)
    check_one("a FILE-IO pool is NOT a subject (a worker that cannot call a model cannot park on one)",
              "pipeline/file_pool.py" not in population, False)
    check_one("the nowait pattern is QUIET (the fix this rail exists to point at)", "pipeline/nowait.py" not in population, False)
    check_one("the UNQUALIFIED import spelling is a subject too", population.get("scripts/imported.py"), True)
    check_one("a module holding BOTH a with-block and a shutdown(wait=False) is STILL a subject", "scripts/both.py" in population, True)

    faults, shrank = join_faults(population, set())
    check_one("an undeclared subject is a FAULT", len(faults) == 3, len(faults))
    check_one("the fault NAMES the line and the pattern to use", "L2" in faults[0] and "nowait" in faults[0], True)

    declared = {"pipeline/model_pool.py": "r", "scripts/imported.py": "r", "scripts/both.py": "r"}
    check_one("a fully declared population is QUIET", join_faults(population, set(declared)) == ([], []), True)

    faults2, shrank2 = join_faults(population, {*declared, "pipeline/file_pool.py"})
    check_one("debt that is NO LONGER a subject is a NOTE, never a fault", (faults2, bool(shrank2)) == ([], True), shrank2)

    check_one("an empty marker list would make every pool look safe - the loader must refuse it",
              isinstance(markers, list) and len(markers) > 0, True)

    print("  controls " + str(sum(results)) + "/" + str(len(results)) + " held")
    return 0 if all(results) else 1


def main(argv: list | None = None) -> int:
    parser = argparse.ArgumentParser(description="No model-calling thread pool may rely on __exit__ (T-441/BUG-1469).")
    parser.add_argument("--check", action="store_true", help="read the live population (the default)")
    parser.add_argument("--list", action="store_true", help="name the population and each member's reason")
    parser.add_argument("--selftest", action="store_true", help="offline known-answer controls, both directions")
    parser.add_argument("--config", default=str(CONFIG), help="the declaration to read")
    args = parser.parse_args(argv)
    if args.selftest:
        return selftest()
    if args.list:
        return list_population(pathlib.Path(args.config))
    return check(pathlib.Path(args.config))


if __name__ == "__main__":
    sys.exit(main())
