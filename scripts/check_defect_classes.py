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

It also refuses a duplicate id, an unknown top-level key, and an empty catalogue.

Usage:
    python3 scripts/check_defect_classes.py
    python3 scripts/check_defect_classes.py --selftest
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

CONFIG_REL = "config/defect_classes.yaml"
REGISTER_REL = "governance/bug_status.json"

REQUIRED: tuple[str, ...] = ("id", "name", "recognised_by", "instance", "catches", "remedy")
ALLOWED_KEYS: frozenset[str] = frozenset({*REQUIRED, "bug", "because"})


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


def faults_of(cfg: dict, known_ids: set[str], root: Path | None = None) -> tuple[list[str], dict]:
    """The three joins plus shape closure. Returns (faults, report)."""
    base = Path(root) if root else REPO
    faults: list[str] = []
    report: dict = {"classes": 0}

    if not isinstance(cfg.get("classes"), list) or not cfg["classes"]:
        return ["`classes` is absent or empty - a catalogue with no classes indexes nothing"], report

    seen: dict[str, int] = {}
    unresolved_instrument: list[str] = []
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

    known = {"BUG-574"}
    faults, rep = faults_of(fixture(), known)
    check("a complete, resolving class is CLEAN", faults == [], faults)
    check("the census counts classes", rep["classes"] == 1, rep)

    cfg = fixture()
    del cfg["classes"][0]["recognised_by"]
    faults, _ = faults_of(cfg, known)
    check("a missing symptom field is a FAULT", any("missing" in f for f in faults), faults)

    cfg = fixture()
    cfg["classes"][0]["catches"] = "scripts/does_not_exist.py"
    faults, _ = faults_of(cfg, known)
    check("a catcher that does not exist is a FAULT", any("nobody catches" in f for f in faults), faults)

    cfg = fixture()
    cfg["classes"][0]["bug"] = "BUG-99999"
    faults, _ = faults_of(cfg, known)
    check("a bug id the register does not know is a FAULT", any("does not know" in f for f in faults), faults)

    cfg = fixture()
    cfg["classes"][0]["bug"] = None
    faults, _ = faults_of(cfg, known)
    check("an unowned class with no `because` is a FAULT", any("unowned class" in f for f in faults), faults)

    cfg = fixture()
    cfg["classes"].append(dict(cfg["classes"][0]))
    faults, _ = faults_of(cfg, known)
    check("a duplicate class id is a FAULT", any("duplicate class id" in f for f in faults), faults)

    cfg = fixture()
    cfg["classes"][0]["severity"] = "HIGH"
    faults, _ = faults_of(cfg, known)
    check("an unknown key is a FAULT (the shape is closed)", any("shape is closed" in f for f in faults), faults)

    faults, _ = faults_of({"classes": []}, known)
    check("an empty catalogue is a FAULT", any("indexes nothing" in f for f in faults), faults)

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
        print(f"    {cls.get('id')}  {cls.get('bug') or '-':<10} {cls.get('catches')}")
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
