#!/usr/bin/env python3
"""check_declared_call_points.py — the DECLARED-POINT JOIN (D-2669 family; closes the class behind BUG-1669).

WHY THIS EXISTS (MEASURED 2026-11-21). `config/ingest_identity_gate.yaml#door.points` declares TWO screening
points, `[pre_s0, pre_s1_5]`. A tree-wide AST scan finds ZERO references to either name outside a docstring: the
door is invoked once, UNLABELLED, from `stage0_convert.apply_ingest_door`. So the config describes two doors, the
code has one door and no label, and NOTHING noticed for months — the tree had a consumer join for declarations
(`check_declaration_consumers.py`, D-2669) and for derivations (`check_derivation_homes.py`, D-2646), but none for
a declared CALL POINT. That gap is the class that let a duplicate book into the corpus.

THE CONTRACT (deliberately narrow, so a green reading means something):
  * a declaration is a config key named `points`, `hooks` or `call_sites` whose value is a list of strings;
  * every declared point must appear in a .py file as a SYMBOL — an identifier (`pre_s0`) or a NON-DOCSTRING
    string constant (`"pre_s0"`). A mention inside a docstring is prose, not a call site: that is the exact shape
    of the defect this rail exists for, so it must not satisfy the join;
  * an absent point is a FAULT unless the declaring file exempts it under `point_exemptions:` WITH a non-empty
    `reason`. An exemption without a reason is itself a fault (an acceptance may be a WORD, never a default).

WHAT THIS RAIL DOES NOT DO. It does not execute the point, does not check that the invocation happens at the right
MOMENT, and does not know whether the point's body is correct. It proves only that the declared name is referenced
by code — a necessary condition, never a sufficient one. Saying so here is the difference between a measurement and
a claim.

usage: python3 scripts/check_declared_call_points.py [--root DIR] [--selftest]
exit:  0 every declared point has a symbol reference | 1 a fault | 2 cannot evaluate
"""
from __future__ import annotations

import argparse
import ast
import sys
import tempfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent

#: The declaration keys this rail joins. Adding a key here widens the population the rail certifies, so it is a
#: declaration, not a convenience: a new key must be a list of point names with the same meaning.
POINT_KEYS: tuple[str, ...] = ("points", "hooks", "call_sites")

#: The exemption key a declaring file may use, and the field every entry must carry.
EXEMPTION_KEY: str = "point_exemptions"
REASON_FIELD: str = "reason"

#: Directories scanned for call sites. `temp/` and `archive/` are excluded: scratch code is not a call site.
SCAN_DIRS: tuple[str, ...] = ("pipeline", "scripts")
CONFIG_DIR: str = "config"


class _Symbols(ast.NodeVisitor):
    """Collect every symbol a module references: identifiers and NON-DOCSTRING string constants."""

    def __init__(self) -> None:
        self.names: set[str] = set()
        self.strings: set[str] = set()
        self._docstrings: set[int] = set()

    def _record_docstring(self, node: ast.AST) -> None:
        body = getattr(node, "body", None)
        if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant):
            if isinstance(body[0].value.value, str):
                self._docstrings.add(id(body[0].value))

    def visit_Module(self, node: ast.Module) -> None:
        self._record_docstring(node)
        self.generic_visit(node)

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._record_docstring(node)
        self.generic_visit(node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        self._record_docstring(node)
        self.generic_visit(node)

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        self._record_docstring(node)
        self.generic_visit(node)

    def visit_Name(self, node: ast.Name) -> None:
        self.names.add(node.id)
        self.generic_visit(node)

    def visit_Attribute(self, node: ast.Attribute) -> None:
        self.names.add(node.attr)
        self.generic_visit(node)

    def visit_Constant(self, node: ast.Constant) -> None:
        if isinstance(node.value, str) and id(node) not in self._docstrings:
            self.strings.add(node.value)
        self.generic_visit(node)


#: THIS FILE IS EXCLUDED FROM ITS OWN SCAN, and the reason is a MEASURED defect, not tidiness: the first version
#: of this rail certified the real tree because its own selftest fixtures carry the point names as string constants
#: (`"pre_s0"`), so the instrument counted its own test data as evidence. An instrument that certifies itself is
#: the self-referential defect this rail exists to catch; excluding exactly one file, named, is the narrowest fix.
SELF_PATH: Path = Path(__file__).resolve()


def _py_files(root: Path) -> list[Path]:
    """Every module in the declared scan dirs, sorted for determinism, minus this rail's own file."""
    out: list[Path] = []
    for rel in SCAN_DIRS:
        base = root / rel
        if base.is_dir():
            out.extend(sorted(p for p in base.rglob("*.py") if p.resolve() != SELF_PATH))
    return out


def collect_symbols(root: Path) -> tuple[set[str], set[str], list[str]]:
    """Union of identifiers and non-docstring strings across the scanned tree, plus unreadable files."""
    names: set[str] = set()
    strings: set[str] = set()
    unreadable: list[str] = []
    for path in _py_files(root):
        try:
            tree = ast.parse(path.read_text(encoding="utf-8", errors="ignore"), filename=str(path))
        except (SyntaxError, OSError) as exc:
            unreadable.append(f"{path.relative_to(root)}: {type(exc).__name__}")
            continue
        visitor = _Symbols()
        visitor.visit(tree)
        names |= visitor.names
        strings |= visitor.strings
    return names, strings, unreadable


def _top_level_configs(root: Path) -> list[Path]:
    """Top-level YAML files only. Nested fixtures and backups are not declarations of THIS tree."""
    base = root / CONFIG_DIR
    return sorted(p for p in base.glob("*.yaml")) if base.is_dir() else []


def _declared_points(path: Path) -> list[tuple[str, str, dict[str, str]]]:
    """(point, declaring_file, exemptions) for every declared point in one config file.

    Parsed with a line scanner rather than a YAML loader so that a block nested under any parent key is found:
    the join is about the KEY NAME, and requiring a known parent would silently shrink the population.
    """
    import yaml  # local import: the rail is importable without PyYAML for its selftest

    text = path.read_text(encoding="utf-8", errors="ignore")
    data = yaml.safe_load(text) or {}
    exemptions: dict[str, str] = {}

    def walk(node: object) -> None:
        if isinstance(node, dict):
            for key, value in node.items():
                if key == EXEMPTION_KEY and isinstance(value, list):
                    for entry in value:
                        if isinstance(entry, dict) and entry.get("point"):
                            exemptions[str(entry["point"])] = str(entry.get(REASON_FIELD) or "").strip()
                elif key in POINT_KEYS and isinstance(value, list):
                    for item in value:
                        if isinstance(item, str) and item.strip():
                            found.append(item.strip())
                walk(value)
        elif isinstance(node, list):
            for item in node:
                walk(item)

    found: list[str] = []
    walk(data)
    return [(p, path.name, exemptions) for p in found]


def check(root: Path) -> int:
    """Run the join over `root`. Returns 0 clean, 1 fault, 2 cannot evaluate."""
    configs = _top_level_configs(root)
    if not configs:
        print(f"cannot evaluate: no top-level config under {root / CONFIG_DIR}")
        return 2
    names, strings, unreadable = collect_symbols(root)

    declared: list[tuple[str, str, dict[str, str]]] = []
    for cfg in configs:
        try:
            declared.extend(_declared_points(cfg))
        except Exception as exc:  # noqa: BLE001 - an unreadable declaration is reported, never skipped silently
            print(f"cannot evaluate: {cfg.name}: {type(exc).__name__}: {exc}")
            return 2

    faults: list[str] = []
    for point, cfg_name, exemptions in declared:
        if point in names or point in strings:
            continue
        if point in exemptions:
            if exemptions[point]:
                continue
            faults.append(f"{cfg_name}: '{point}' is exempted with NO reason — an acceptance may be a word, never a default")
            continue
        faults.append(f"{cfg_name}: '{point}' is declared but NO .py file references it as a symbol")

    for note in unreadable:
        faults.append(f"unreadable module (the join cannot certify what it cannot read): {note}")

    total = len(declared)
    if faults:
        print(f"FAIL declared-point join: {len(faults)} fault(s) across {total} declared point(s)")
        for f in faults:
            print(f"  - {f}")
        print("  a declared point with no symbol reference is a door that was never wired (BUG-1669)")
        return 1
    print(f"ok declared-point join: {total} declared point(s), every one referenced by a symbol")
    return 0


# ── known-answer controls (BUG-492: a control nothing runs is a comment) ───────────────────────

_FIXTURE_CLEAN = """
from __future__ import annotations
POINT = "pre_s1_5"
def door(point: str) -> None:
    print(point)
door(POINT)
"""

_FIXTURE_DOCSTRING_ONLY = '''
"""The door screens at pre_s0 and pre_s1_5."""
def door() -> None:
    pass
'''

_FIXTURE_EXEMPTED = """
from __future__ import annotations
def door() -> None:
    pass
"""


def selftest() -> int:
    """Known-answer controls: a wired point passes, a docstring-only point fails, an un-reasoned exemption fails."""
    results: list[tuple[str, bool]] = []
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "config").mkdir()
        (root / "pipeline").mkdir()

        # 1. a wired point (identifier) passes
        (root / "config" / "a.yaml").write_text("door:\n  points: [pre_s0]\n", encoding="utf-8")
        (root / "pipeline" / "m.py").write_text(_FIXTURE_CLEAN.replace("pre_s1_5", "pre_s0"), encoding="utf-8")
        results.append(("a wired point passes", check(root) == 0))

        # 2. a point named ONLY in a docstring FAILS — the exact BUG-1669 shape
        (root / "pipeline" / "m.py").write_text(_FIXTURE_DOCSTRING_ONLY, encoding="utf-8")
        results.append(("a docstring-only point fails", check(root) == 1))

        # 3. the same point exempted WITHOUT a reason still FAILS
        (root / "config" / "a.yaml").write_text(
            "door:\n  points: [pre_s0]\n  point_exemptions:\n    - point: pre_s0\n", encoding="utf-8"
        )
        results.append(("an un-reasoned exemption fails", check(root) == 1))

        # 4. the same point exempted WITH a reason passes
        (root / "config" / "a.yaml").write_text(
            "door:\n  points: [pre_s0]\n  point_exemptions:\n    - point: pre_s0\n      reason: wired by the applier\n",
            encoding="utf-8",
        )
        results.append(("a reasoned exemption passes", check(root) == 0))

        # 5. a nested declaration is still found (the join reads the KEY, not a known parent)
        (root / "config" / "a.yaml").write_text("a:\n  b:\n    hooks: [late_hook]\n", encoding="utf-8")
        (root / "pipeline" / "m.py").write_text(_FIXTURE_EXEMPTED, encoding="utf-8")
        results.append(("a nested hook is found", check(root) == 1))

        # 6. an unreadable module is a fault, not a silent pass
        (root / "config" / "a.yaml").write_text("door:\n  points: [pre_s0]\n", encoding="utf-8")
        (root / "pipeline" / "m.py").write_text(_FIXTURE_CLEAN.replace("pre_s1_5", "pre_s0"), encoding="utf-8")
        (root / "pipeline" / "bad.py").write_text("def broken(:\n", encoding="utf-8")
        results.append(("an unreadable module is a fault", check(root) == 1))

    for label, ok in results:
        print(f"  {'ok  ' if ok else 'FAIL'} {label}")
    passed = sum(1 for _, ok in results if ok)
    print(f"selftest: {passed}/{len(results)}")
    return 0 if passed == len(results) else 1


def main(argv: list[str] | None = None) -> int:
    """CLI: `--selftest` runs the known-answer controls; `--root` scans another tree (used by the controls)."""
    parser = argparse.ArgumentParser(description="join a declared call point to a symbol reference")
    parser.add_argument("--root", default=str(PROJECT_ROOT), help="tree to scan (default: this repository)")
    parser.add_argument("--selftest", action="store_true", help="run the known-answer controls")
    args = parser.parse_args(argv)
    if args.selftest:
        return selftest()
    return check(Path(args.root).resolve())


if __name__ == "__main__":
    sys.exit(main())
