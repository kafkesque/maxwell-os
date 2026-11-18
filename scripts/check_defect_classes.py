#!/usr/bin/env python3
"""Refuse a defect-class catalogue whose instruments or bug ids do not resolve.

WHY THIS RAIL EXISTS. `config/defect_classes.yaml` indexes the failure SHAPES this repository has
already suffered, one page per shape, each naming the instrument that catches it - the one thing
worth adapting from `claude-bughunter`, which ships 58 `hunt-*` skills, ONE PER BUG CLASS, rather
than one large security skill. Maxwell had 367 open bugs and no index of their shapes, so three
classes were REDISCOVERED rather than looked up on 2026-11-17/18, each costing a turn.

A CATALOGUE OF PROSE IS WORSE THAN NO CATALOGUE, because it reads as coverage. So this rail makes
three joins and refuses when any of them dangles:

  1. INSTRUMENT RESOLVES   every `catches:` path exists in the tree. A class whose catcher was
     renamed or deleted is a class nobody catches.
  2. INSTANCE RESOLVES     every `bug:` id exists in `governance/bug_status.json`, open or closed,
     unless the class declares `bug: null` AND a `because:` saying why no id exists (DC-10).
  3. CLASS IS COMPLETE     every class carries id, name, recognised_by, instance, catches, remedy.
     `recognised_by` is the field that makes the page usable: a symptom, not a category.
  4. CATCHER ACTUALLY RUNS a `catches:` path that EXISTS is not a catcher - it is a file. Join 1
     proves the instrument was not renamed or deleted; it says nothing about whether anything
     INVOKES it, and a dormant catcher reads as coverage exactly the way a prose catalogue does.
     This is DC-01 one level up, inside the catalogue itself (BUG-1604). Four routes count, and
     the route is REPORTED per class so the claim has a witness rather than a shape:
       guards   the path is a key of `config/rail_registry.yaml#guards` (a ladder command)
       recipe    the path is invoked from a RECIPE BODY (a comment is not a caller)
       suite     a `tests/test_*.py` collected by `scripts/check_tests.py`, provided that runner is
                 itself invoked from a recipe body - otherwise the suite route names nothing
       declared  the path is a `dormant` key with a non-empty `exercised_by` and NOTHING invokes it,
                 so the label says exactly that: a claim that it is run by hand (see reach_route)

It also refuses a duplicate id, an unknown top-level key, and an empty catalogue.

Usage:
    python3 scripts/check_defect_classes.py
    python3 scripts/check_defect_classes.py --selftest
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

CONFIG_REL = "config/defect_classes.yaml"
REGISTER_REL = "governance/bug_status.json"
RAIL_REGISTRY_REL = "config/rail_registry.yaml"
JUSTFILE_REL = "justfile"
SUITE_RUNNER = "scripts/check_tests.py"
PATH_TOKEN = re.compile(r"\b((?:scripts|tests)/[\w./-]+\.py)\b")

REQUIRED: tuple[str, ...] = ("id", "name", "recognised_by", "instance", "catches", "remedy")
ALLOWED_KEYS: frozenset[str] = frozenset({*REQUIRED, "bug", "because"})
ROUTES: tuple[str, ...] = ("guards", "recipe", "suite", "declared")


def load_config(path: Path | None = None) -> dict:
    """Read the catalogue. Missing or unparseable is a FAULT at the call site, never a default."""
    p = Path(path) if path else REPO / CONFIG_REL
    if not p.is_file():
        raise FileNotFoundError(f"check_defect_classes: missing {p} - fail-closed (C12/C16)")
    return yaml.safe_load(p.read_text(encoding="utf-8")) or {}


def register_ids(path: Path | None = None) -> set[str]:
    """Every bug id the register knows, OPEN or CLOSED. `open` is a list of DICTS, `closed` of ids."""
    p = Path(path) if path else REPO / REGISTER_REL
    data = json.loads(p.read_text(encoding="utf-8"))
    ids = {str(b.get("id")) for b in data.get("open", []) if isinstance(b, dict)}
    ids |= {str(b) for b in data.get("closed", [])}
    return ids


def rail_index(path: Path | None = None) -> tuple[set[str], dict[str, list[str]]]:
    """(guards, dormant) read from the rail registry. Unreadable is a FAULT at the call site, never `{}`.

    `guards` keys are COMMANDS (`scripts/x.py --selftest`), so the path is the first token; `dormant` keys
    are bare paths whose body must carry `exercised_by`. Returning an empty mapping on a parse failure
    would turn "the registry cannot be read" into "nothing is reachable" - the same defect (DC-02) this
    catalogue exists to index.
    """
    p = Path(path) if path else REPO / RAIL_REGISTRY_REL
    doc = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    guards = {str(k).split()[0] for k in (doc.get("guards") or {})}
    dormant = {str(k): list((v or {}).get("exercised_by") or []) for k, v in (doc.get("dormant") or {}).items()}
    return guards, dormant


def justfile_invocations(path: Path | None = None) -> set[str]:
    """Every scripts/ or tests/ path invoked from a RECIPE BODY, comments excluded.

    A comment naming a script is documentation, not a caller (BUG-574). Recipe headers end in `:`;
    their bodies are the indented lines after them, so a `#` line anywhere is dropped.
    """
    p = Path(path) if path else REPO / JUSTFILE_REL
    invoked: set[str] = set()
    for line in p.read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        invoked.update(PATH_TOKEN.findall(line))
    return invoked


def reach_route(catcher: str, guards: set[str], dormant: dict[str, list[str]],
                invoked: set[str], runner_reachable: bool) -> str | None:
    """Which route invokes this catcher, or None. STRONGEST WITNESS FIRST, declaration last.

    The order is the whole point. `guards` is a ladder command; `recipe` is a real caller in the
    justfile; `suite` is a collected test whose runner itself runs. Only when NOTHING invokes the path
    does `declared` apply - a `dormant` key with an exerciser, i.e. a claim that it is run by hand.
    Reporting a declared-dormant script as `dormant` while a recipe invokes it would let the label say
    something the tree contradicts, which is the defect this rail indexes (DC-07).
    """
    if catcher in guards:
        return "guards"
    if catcher in invoked:
        return "recipe"
    if catcher.startswith("tests/test_") and catcher.endswith(".py") and runner_reachable:
        return "suite"
    if catcher in dormant and dormant[catcher]:
        return "declared"
    return None


def faults_of(cfg: dict, known_ids: set[str], root: Path | None = None, *,
              guards: set[str] | None = None, dormant: dict[str, list[str]] | None = None,
              invoked: set[str] | None = None) -> tuple[list[str], dict]:
    """The four joins plus shape closure. Returns (faults, report).

    The route indices are INJECTABLE so the controls can prove each join fires without reading the live
    tree; when omitted they are read once here, and an unreadable index raises rather than defaulting.
    """
    base = Path(root) if root else REPO
    if guards is None or dormant is None:
        guards, dormant = rail_index(base / RAIL_REGISTRY_REL)
    if invoked is None:
        invoked = justfile_invocations(base / JUSTFILE_REL)
    runner_reachable = SUITE_RUNNER in invoked or SUITE_RUNNER in (guards or set())
    faults: list[str] = []
    report: dict = {"classes": 0, "routes": {}}

    if not isinstance(cfg.get("classes"), list) or not cfg["classes"]:
        return ["`classes` is absent or empty - a catalogue with no classes indexes nothing"], report

    seen: dict[str, int] = {}
    unresolved_instrument: list[str] = []
    unreachable_instrument: list[str] = []
    unresolved_bug: list[str] = []
    for i, cls in enumerate(cfg["classes"]):
        if not isinstance(cls, dict):
            faults.append(f"class #{i} is not a mapping")
            continue
        missing = [k for k in REQUIRED if not str(cls.get(k) or "").strip()]
        if missing:
            faults.append(f"class {cls.get('id') or f'#{i}'} is missing {missing} - a page without a symptom is a heading")
        extra = sorted(set(cls) - ALLOWED_KEYS)
        if extra:
            faults.append(f"class {cls.get('id') or f'#{i}'} carries unknown key(s) {extra} - the shape is closed")
        cid = str(cls.get("id") or f"#{i}")
        if cid in seen:
            faults.append(f"duplicate class id {cid} - one shape, one page")
        seen[cid] = i
        catcher = str(cls.get("catches") or "")
        if catcher and not (base / catcher).is_file():
            unresolved_instrument.append(f"{cid} -> {catcher}")
        elif catcher:
            route = reach_route(catcher, guards or set(), dormant or {}, invoked or set(), runner_reachable)
            if route is None:
                unreachable_instrument.append(f"{cid} -> {catcher}")
            else:
                report["routes"][cid] = route
        bug = cls.get("bug")
        if bug is None:
            if not str(cls.get("because") or "").strip():
                faults.append(f"class {cid} declares no bug and no `because` - an unowned class is a hunch")
        elif str(bug) not in known_ids:
            unresolved_bug.append(f"{cid} -> {bug}")

    report["classes"] = len(cfg["classes"])
    if unresolved_instrument:
        faults.append(
            "a class names a catcher that does not exist - a class nobody catches reads as coverage: "
            + ", ".join(unresolved_instrument)
        )
    if unresolved_bug:
        faults.append(
            "a class names a bug id the register does not know (open or closed): " + ", ".join(unresolved_bug)
        )
    if unreachable_instrument:
        faults.append(
            "a class names a catcher that EXISTS but NOTHING RUNS - a file is not a catcher, and a dormant "
            "instrument reads as coverage the way a prose catalogue does (DC-01 one level up, BUG-1604): "
            + ", ".join(unreachable_instrument)
            + f" - each must be a `guards` key, a `dormant` key with exercised_by, invoked from a justfile "
              f"recipe body, or a tests/test_*.py collected by {SUITE_RUNNER}"
        )
    return faults, report


# ── controls: known-answer ────────────────────────────────────────────────────────────────────────
def selftest() -> int:
    """Every join must FIRE on a broken fixture, not only pass on the real one."""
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

    def fixture() -> dict:
        return {
            "classes": [
                {
                    "id": "DC-01",
                    "name": "A CHECK THAT CANNOT FIRE",
                    "recognised_by": "green over an absent subject",
                    "instance": "a rail with no route",
                    "catches": "scripts/check_rail_registry.py",
                    "remedy": "declare an owner",
                    "bug": "BUG-574",
                }
            ]
        }

    #: The route indices are INJECTED, never read: a control that reads the live tree stops being a
    #: control the moment the tree changes (D-400), and the tree is exactly what this rail measures.
    known = {"BUG-574"}
    GUARDED = {"scripts/check_rail_registry.py"}
    DORMANT = {"scripts/check_cross_batch_updates.py": ["justfile"]}
    INVOKED = {"scripts/check_rail_registry.py", "scripts/check_tests.py"}

    def joined(cfg: dict, *, guards: set[str] | None = None, dormant: dict[str, list[str]] | None = None,
               invoked: set[str] | None = None) -> tuple[list[str], dict]:
        return faults_of(cfg, known, guards=GUARDED if guards is None else guards,
                         dormant=DORMANT if dormant is None else dormant,
                         invoked=INVOKED if invoked is None else invoked)

    faults, rep = joined(fixture())
    check("a complete, resolving class is CLEAN", faults == [], faults)
    check("the census counts classes", rep["classes"] == 1, rep)
    check("the ROUTE is reported, not merely assumed", rep["routes"].get("DC-01") == "guards", rep)

    cfg = fixture()
    del cfg["classes"][0]["recognised_by"]
    faults, _ = joined(cfg)
    check("a missing symptom field is a FAULT", any("missing" in f for f in faults), faults)

    cfg = fixture()
    cfg["classes"][0]["catches"] = "scripts/does_not_exist.py"
    faults, _ = joined(cfg)
    check("a catcher that does not exist is a FAULT", any("nobody catches" in f for f in faults), faults)

    cfg = fixture()
    cfg["classes"][0]["bug"] = "BUG-99999"
    faults, _ = joined(cfg)
    check("a bug id the register does not know is a FAULT", any("does not know" in f for f in faults), faults)

    cfg = fixture()
    cfg["classes"][0]["bug"] = None
    faults, _ = joined(cfg)
    check("an unowned class with no `because` is a FAULT", any("unowned class" in f for f in faults), faults)

    cfg = fixture()
    cfg["classes"].append(dict(cfg["classes"][0]))
    faults, _ = joined(cfg)
    check("a duplicate class id is a FAULT", any("duplicate class id" in f for f in faults), faults)

    cfg = fixture()
    cfg["classes"][0]["severity"] = "HIGH"
    faults, _ = joined(cfg)
    check("an unknown key is a FAULT (the shape is closed)", any("shape is closed" in f for f in faults), faults)

    faults, _ = joined({"classes": []})
    check("an empty catalogue is a FAULT", any("indexes nothing" in f for f in faults), faults)

    # ── join 4: a catcher that EXISTS but NOTHING RUNS (BUG-1604, DC-01 one level up) ──────────────
    cfg = fixture()
    cfg["classes"][0]["catches"] = "scripts/check_cross_batch_updates.py"
    faults, rep = joined(cfg)
    check("a dormant catcher WITH exercised_by and NO caller is reachable as `declared`", faults == [] and rep["routes"]["DC-01"] == "declared",
          (faults, rep))

    faults, _ = joined(cfg, dormant={"scripts/check_cross_batch_updates.py": []}, invoked={"scripts/check_tests.py"})
    check("a dormant catcher with NO exerciser is a FAULT - declared dormant by nothing that runs it",
          any("NOTHING RUNS" in f for f in faults), faults)

    faults, _ = joined(fixture(), guards=set(), dormant={}, invoked={"scripts/check_rail_registry.py"})
    check("a catcher invoked only from a justfile recipe body is reachable", faults == [], faults)

    cfg = fixture()
    cfg["classes"][0]["catches"] = "tests/test_evidence_accumulator.py"
    faults, rep = joined(cfg, guards=set(), dormant={})
    check("a tests/test_*.py is reachable while its runner runs", faults == [] and rep["routes"]["DC-01"] == "suite",
          (faults, rep))

    faults, _ = joined(cfg, guards=set(), dormant={}, invoked={"scripts/check_rail_registry.py"})
    check("the SAME test file is a FAULT when nothing invokes check_tests.py - the suite route would name nothing",
          any("NOTHING RUNS" in f for f in faults), faults)

    faults, _ = joined(fixture(), guards=set(), dormant={}, invoked={"scripts/check_tests.py"})
    check("a catcher reachable by NO route is a FAULT", any("NOTHING RUNS" in f for f in faults), faults)

    print(f"\n  controls {held}/{total} held")
    return 0 if held == total else 1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Join the defect-class catalogue to the tree and the register.")
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args(argv)
    if args.selftest:
        return selftest()

    cfg = load_config()
    faults, report = faults_of(cfg, register_ids())
    print("defect classes")
    print(f"  classes: {report.get('classes')}")
    for cls in cfg.get("classes") or []:
        route = (report.get("routes") or {}).get(str(cls.get("id")), "?")
        print(f"    {cls.get('id')}  {cls.get('bug') or '-':<10} {route:<8} {cls.get('catches')}")
    if faults:
        print("FAIL defect classes: the catalogue names something that does not resolve")
        for f in faults:
            print(f"  - {f}")
        return 1
    print("ok defect classes: every class names a symptom, an instance, a catcher that EXISTS and a bug")
    print("   the register knows - so the next occurrence of a known shape is a lookup, not a rediscovery")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
