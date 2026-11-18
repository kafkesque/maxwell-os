#!/usr/bin/env python3
"""check_import_contract.py — the import graph's TWO invariants, and the declared debt against them (T-360).

WHY (the class, not the instance). Three bugs in five days were one class: an import that RESOLVED — against the
wrong root, or before the bootstrap that made it importable. C11 asks "does this import resolve?", so it is green
through every member of the class (BUG-1128, BUG-1349, BUG-1359), and each was found by a human hitting it.
A machine settles both halves exactly, at zero cost.

WHAT IT CHECKS — both read from `config/import_contract.yaml`, never invented here (C12):
  R1 LAYERING       a module may import DOWNWARD (a rail consumes the library) and never UPWARD (the library may
                    not import a rail), with the allowed exceptions declared as data.
  R2 BOOTSTRAP      a MODULE-LEVEL `sys.path` mutation is THE bootstrap; no first-party import may precede it —
                    such an import resolves from one directory and dies from every other (BUG-1128's launch shape).
Both rules publish their DEBT as a set of IDENTITIES, and the debt is shrink-only: a live offender that is not
declared is a fault, and a declaration with no live offender behind it is a fault too, because an exemption that
outlives its offender is permission for the next one to take its place.

THE RULE SHAPE WAS MEASURED BEFORE IT WAS WRITTEN. "no first-party import above ANY sys.path mutation" reports 52
hits on this tree, 47 of them mutations inside FUNCTIONS that are not the bootstrap; an instrument that lies in the
strict direction still lies (D-3273), so R2 is scoped to module-level mutations. That version reports 5.

Exit: 0 no NEW offender and no stale declaration | 1 a fault (a new offender, or an exemption with nothing behind
it) | 2 the declaration is unreadable or incomplete (fail closed, C16).
--selftest: known-answer controls over SYNTHETIC sources — no filesystem scan, no model call (BUG-492).
"""
from __future__ import annotations

import argparse
import ast
import sys
from pathlib import Path
from typing import Any

import yaml

REPO = Path(__file__).resolve().parents[1]
CONTRACT = REPO / "config" / "import_contract.yaml"
SCAN_ROOTS = ("pipeline", "scripts", "tools")


# ── config ────────────────────────────────────────────────────────────────────────────────────────────────────
def load_contract() -> dict[str, Any]:
    """The declaration, or a LOUD failure — a rail that defaults an absent rule is a rail that checks nothing."""
    if not CONTRACT.exists():
        raise SystemExit(f"FAIL import-contract: {CONTRACT.relative_to(REPO)} is absent (C16)")
    cfg = yaml.safe_load(CONTRACT.read_text(encoding="utf-8")) or {}
    missing = [k for k in ("rules", "declared_debt") if k not in cfg]
    if missing:
        raise SystemExit(f"FAIL import-contract: the declaration lacks {missing} — fail closed (C16)")
    for rule in ("layer", "bootstrap"):
        if rule not in cfg["rules"]:
            raise SystemExit(f"FAIL import-contract: rules.{rule} is absent — an undeclared rule checks nothing")
        if rule not in cfg["declared_debt"]:
            raise SystemExit(f"FAIL import-contract: declared_debt.{rule} is absent — the debt must be STATED")
    return cfg


# ── scanning (pure over (path, source), so the controls need no filesystem) ──────────────────────────────────
def _module_level(tree: ast.Module) -> list[ast.stmt]:
    return list(tree.body)


def _walk_shallow(nodes: list[ast.stmt]) -> list[ast.AST]:
    """Every node at module level, including those inside a module-level `if`/`try` but NOT inside a def/class.

    A bootstrap is routinely written inside `if TYPE_CHECKING:` or a `try:` at module level, and BUG-1349's
    offender was a plain module-level import, so both shapes must be visible. Mutations inside a FUNCTION are a
    different thing (a lazy path fix, not the bootstrap) and are deliberately not returned.
    """
    out: list[ast.AST] = []
    stack: list[ast.AST] = list(nodes)
    while stack:
        n = stack.pop()
        out.append(n)
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        stack.extend(ast.iter_child_nodes(n))
    return out


def _is_sys_path_mutation(node: ast.AST, attrs: set[str], obj: str) -> bool:
    return (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr in attrs
        and isinstance(node.func.value, ast.Attribute)
        and node.func.value.attr == obj
    )


def _imports(tree: ast.Module, deep: bool) -> list[tuple[int, str]]:
    """(line, dotted module) for every import; a relative import has no layer to judge and is skipped.

    `deep` is the difference between the TWO rules, and it is not cosmetic. R1 LAYERING is a DEPENDENCY fact, so
    it must see a lazy import inside a function — a library that reaches a rail lazily has inverted the direction
    just as surely as one that does it at the top, and MEASURED 2026-11-09 that is exactly the shape of this tree's
    two offenders. R2 BOOTSTRAP ORDER is a TEMPORAL fact: only a module-level import can precede the bootstrap, so
    a lazy one cannot violate it and must not be judged as if it could (D-3273).
    """
    nodes: list[ast.AST] = list(ast.walk(tree)) if deep else list(_module_level(tree))
    out: list[tuple[int, str]] = []
    for n in nodes:
        if isinstance(n, ast.Import):
            out += [(n.lineno, a.name) for a in n.names]
        elif isinstance(n, ast.ImportFrom) and n.level == 0 and n.module:
            out.append((n.lineno, n.module))
    return out


def _layer_of(module: str, roots: list[str], aliases: dict[str, str]) -> str | None:
    """The layer a DOTTED module name points at, or None when the name is not first party (C11 owns those)."""
    head = module.split(".")[0]
    if head in aliases:
        return aliases[head]
    if head not in roots:
        return None
    if module.startswith("scripts.lib"):
        return "scripts.lib"
    return head


def _sibling(name: str, here: Path) -> bool:
    """True when a BARE import resolves only because `here` (the importing file's own directory) is sys.path[0]."""
    head = name.split(".")[0]
    return (here / f"{head}.py").exists() or (here / head).is_dir()


def scan_source(rel: str, source: str, cfg: dict[str, Any]) -> tuple[set[str], set[str]]:
    """(layer offenders, bootstrap offenders) for ONE source. Identities are `path::detail`, never a line number:
    a line moves for reasons that are not a change of defect, and an identity that moves cannot be pinned."""
    rules = cfg["rules"]
    lay = rules["layer"]
    boot = rules["bootstrap"]
    roots: list[str] = list(lay["first_party_roots"])
    aliases: dict[str, str] = dict(lay.get("aliases") or {})
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return set(), set()

    layer_hits: set[str] = set()
    src_layer = _layer_of(rel.replace("/", ".").removesuffix(".py"), roots, aliases)
    if src_layer is None and rel.startswith("scripts/lib/"):
        src_layer = "scripts.lib"
    for _line, module in _imports(tree, deep=True):
        dst = _layer_of(module, roots, aliases)
        if dst is None or src_layer is None or dst == src_layer:
            continue
        for rule in lay["forbidden"]:
            if rule["from"] != src_layer:
                continue
            if not (dst == rule["to"] or module.startswith(str(rule["to"]) + ".")):
                continue
            if rule.get("except") and (module == rule["except"] or module.startswith(str(rule["except"]) + ".")):
                continue
            layer_hits.add(f"{rel}::{module}")

    boot_hits: set[str] = set()
    shallow = _walk_shallow(_module_level(tree))
    muts = [n.lineno for n in shallow
            if _is_sys_path_mutation(n, set(boot["mutation_attrs"]), str(boot["mutation_object"]))]
    if muts:
        first = min(muts)
        here = (REPO / rel).parent
        for line, module in _imports(tree, deep=False):
            if line >= first:
                continue
            if module.split(".")[0] in boot["first_party_roots"] or _sibling(module, here):
                boot_hits.add(f"{rel}::{module}")
    return layer_hits, boot_hits


def decode_source(rel: str, raw: bytes) -> str:
    """Decode ONE of this tree's own modules, STRICT, NAMING the artifact when it cannot be decoded (C16/BUG-521).

    WHY THIS IS NOT `errors="replace"` (D-2642, paid in code 2026-11-10 - the same payment D-2982 made in
    scripts/check_config_defaults.py, whose declaration was then deleted rather than left STALE). A repair does not
    crash: it CHANGES the text, and this rail would then attribute the resulting import shape to the FILE rather
    than to a defect in its bytes - a census of code that is not on disk. The failure names the module and the byte
    offset, which a bare UnicodeDecodeError cannot (the error leak scripts/lib/artifact_encoding.py exists to
    prevent). Paid, never declared: config/silent_repair.yaml classifies a source read that still repairs silently
    as `debt`, and a debt is a measurement that may only FALL.
    """
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise SystemExit(f"FAIL import-contract: {rel} is not valid UTF-8 ({exc.reason} at byte {exc.start}) - "
                         f"a source whose bytes were repaired would be censused as code that is not on disk "
                         f"(C16/BUG-521)") from exc


def scan_tree(cfg: dict[str, Any], roots: tuple[str, ...] = SCAN_ROOTS) -> tuple[set[str], set[str]]:
    """Scan the tree. A file with no module-level bootstrap cannot violate R2, so it costs one parse."""
    layer: set[str] = set()
    boot: set[str] = set()
    for top in roots:
        for p in (REPO / top).rglob("*.py"):
            if "__pycache__" in str(p):
                continue
            rel = p.relative_to(REPO).as_posix()
            l_hits, b_hits = scan_source(rel, decode_source(rel, p.read_bytes()), cfg)
            layer |= l_hits
            boot |= b_hits
    return layer, boot


def faults(live: set[str], declared: set[str]) -> tuple[list[str], list[str]]:
    """(new offenders, stale declarations). Both directions are faults: the debt is SHRINK-ONLY, not 'at most'."""
    return sorted(live - declared), sorted(declared - live)


# ── THE INVERSE QUERY: whose edges point AT this subject (D-3558) ─────────────────────────────────────────────
#
# WHY (the class, not the instance). BUG-1590: a retirement was prepared from the evidence "nothing calls
# `record_feedback`", and FOUR modules imported `pipeline.feedback` at MODULE level - the MCP door, the S6 export
# stage, retrieval's fail-closed prior read, and one silent `try`. Every rail was green with the module archived,
# because no rail asks this direction: all of them start from a DECLARED subject and go outward, and the four
# importers were declared nowhere. The one-liner that would have caught it (`grep -rn 'from pipeline.feedback
# import'`) was available and was not run - and MEASURED 2026-11-18, even that one-liner would have MISSED the
# `from pipeline import feedback` form that this tree uses in 8 live places.
#
# WHY THIS IS A MODE AND NOT A SCRIPT. `config/rail_mutations.yaml` records that `include_files` is already the
# FOURTH home of this tree's import closure; a standalone probe would be the fifth, and it could not even be
# DECLARED a rail, because `check_rail_registry.py` sees `RAIL_GLOBS = (check_*.py, verify_*.py)` and nothing else.
# The graph, the strict decoder and the fail-closed config read are all here already. This adds a QUESTION, not a home.
#
# WHAT IT ANSWERS, and the three shapes it must see - each was MEASURED as invisible to every other rail:
#   `from pipeline.feedback import declared`   MODULE/LAZY, names=('declared',)     <- E6, by-name
#   `from pipeline import feedback`            MODULE/LAZY, names=('feedback',)     <- the form grep MISSES
#   `import pipeline.feedback`                 MODULE/LAZY, names=()                <- E1, plain
#
# WHAT IT DOES NOT ANSWER, printed on EVERY run so the gap is never inferred away: (E3) a config key that NAMES the
# path, (E4) a rail or recipe that INVOKES it, (E5) a spec or test that MENTIONS it. Those are TEXTUAL edges and
# they are the `just why` recipe's job; a mention in a docstring is not an import (check_revoked_references.py:116),
# and an instrument that lies in the quiet direction lies (D-3273).
#
# IT RETURNS A READING, NOT A VERDICT: rc 0 when the subject resolves, rc 2 when it does NOT. That asymmetry is the
# whole guard. "No importers" and "no such module" must never print the same thing, or the tool would certify the
# exact inference that produced BUG-1590.

Edge = tuple[str, int, str, str, tuple[str, ...]]


def _module_exists(dotted: str) -> bool:
    """True when `dotted` names a real module file or package in this tree (the subject must EXIST to be judged)."""
    base = REPO.joinpath(*dotted.split("."))
    return (base.with_suffix(".py")).is_file() or (base / "__init__.py").is_file()


def resolve_subject(argument: str) -> tuple[str, str, str]:
    """(module, symbol, fault) for a user-supplied subject. The LONGEST module prefix wins; the rest is a filter.

    A trailing part that names no module is a SYMBOL, not a typo: `pipeline.feedback.mark_fb_retrieved` is a
    legitimate question ("who imports THAT function"), and answering "no such module" would be false.
    """
    cleaned = argument.strip().replace("/", ".").removesuffix(".py")
    if cleaned.endswith(".py"):
        cleaned = cleaned[: -len(".py")]
    parts = [p for p in cleaned.split(".") if p]
    if not parts:
        return "", "", "an EMPTY subject names nothing"
    for cut in range(len(parts), 0, -1):
        module = ".".join(parts[:cut])
        if _module_exists(module):
            return module, ".".join(parts[cut:]), ""
    return "", "", (
        f"{argument!r} names no module in this tree (tried "
        f"{', '.join('.'.join(parts[:c]) for c in range(len(parts), 0, -1))}) - refusing to answer, because "
        "'no importers' and 'no such module' must never read the same (BUG-1590)"
    )


def edge_rows(subject: str, sources: dict[str, str]) -> list[Edge]:
    """Every import edge that RESOLVES to `subject`, as (rel, line, scope, edge, names). PURE over sources.

    `scope` is MODULE or LAZY, and the split is the one that mattered in BUG-1590: a LAZY import inside a `try`
    is the SILENT one, because it degrades instead of crashing, so an answer that folded it into the module-level
    list would make the quietest edge look like the loudest.

    WHAT COUNTS AS AN EDGE, and MEASURED 2026-11-18 because the first cut over-reported by 14 rows. `import pkg`
    does NOT import `pkg.sub` - Python executes `pkg/__init__.py` and nothing else - so a bare package import is
    NOT an edge to a leaf, and reporting it as one is an instrument lying in the LOUD direction (D-3273), which
    would make every `from pipeline import pipeline_paths` look like a dependency on `pipeline.feedback`. Exactly
    THREE shapes are edges to a module M:
      `import M`                          the module itself;
      `from M import ...`                 the module itself;
      `from P import leaf` where P.leaf == M   the leaf form Python also imports eagerly.
    A fourth is accepted for a SYMBOL subject: `from P import leaf` where P.leaf is a PREFIX of M is an edge to
    `M.symbol`, because importing the submodule is how you reach it.
    """
    rows: list[Edge] = []
    for rel in sorted(sources):
        try:
            tree = ast.parse(sources[rel])
        except SyntaxError:
            continue
        class _V(ast.NodeVisitor):
            #: BOTH FACTS ARE INSTANCE STATE, not closure over the loop variable (ruff B023 was RIGHT): a visitor
            #: that closed over `rel` and `depth` would be a class DEFINED in a loop and reading that loop's binding
            #: - correct today only because it is used inside the same iteration, which is exactly the shape that
            #: breaks the day someone hoists the definition out of the `for`.
            def __init__(self, rel: str) -> None:
                self.rel = rel
                self.depth = 0

            def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
                self.depth += 1
                self.generic_visit(node)
                self.depth -= 1

            visit_AsyncFunctionDef = visit_FunctionDef  # type: ignore[assignment]

            def visit_Import(self, node: ast.Import) -> None:
                scope = "LAZY" if self.depth else "MODULE"
                for alias in node.names:
                    if alias.name == subject:
                        rows.append((self.rel, node.lineno, scope, alias.name, ()))
                self.generic_visit(node)

            def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
                scope = "LAZY" if self.depth else "MODULE"
                module = node.module or ""
                if node.level:
                    return  #: a relative import resolves inside its own package; C11's subject, not this one
                names = tuple(a.name for a in node.names if a.name != "*")
                #: ONE EDGE PER STATEMENT, and the MOST SPECIFIC one wins. Emitting both the package and the
                #: leaf for `from pipeline import feedback` prints the same edge twice, and a duplicate makes a
                #: count of importers a count of statements rather than of dependencies (D-3273: an instrument
                #: that over-reports in the loud direction lies too).
                hit = False
                for name in names:
                    combined = f"{module}.{name}"
                    if combined == subject or subject.startswith(combined + "."):
                        rows.append((self.rel, node.lineno, scope, combined, names))
                        hit = True
                #: NO PACKAGE-PREFIX FALLBACK. `from pipeline import pipeline_paths` is an edge to
                #: `pipeline.pipeline_paths`, never to `pipeline.feedback`: a prefix is not a dependency, and the
                #: 14 extra rows the first cut printed were exactly that mistake (pinned by a control below).
                if not hit and module == subject:
                    rows.append((self.rel, node.lineno, scope, module, names))
                self.generic_visit(node)

        _V(rel).visit(tree)
    return rows


def why_not(argument: str, cfg: dict[str, Any]) -> int:
    """Print the inverse reading for ONE subject. rc 0 resolved / rc 2 unresolvable (never rc 0 for nothing)."""
    module, symbol, fault = resolve_subject(argument)
    if fault:
        print(f"REFUSED (C16): {fault}")
        return 2
    globs = list(((cfg["rules"].get("invert") or {}).get("scan_globs")) or [])
    if not globs:
        print("REFUSED (C16): config/import_contract.yaml#rules.invert.scan_globs is absent - a scan with no "
              "declared scope would answer 'no importers' from a file set nobody named (C12)")
        return 2
    seen: set[str] = set()
    sources: dict[str, str] = {}
    for pattern in globs:
        for path in sorted(REPO.glob(pattern)):
            if not path.is_file() or "__pycache__" in str(path):
                continue
            rel = path.relative_to(REPO).as_posix()
            if rel in seen:
                continue
            seen.add(rel)
            sources[rel] = decode_source(rel, path.read_bytes())
    rows = edge_rows(module, sources)
    if symbol:
        rows = [r for r in rows if symbol in r[4] or r[3] == f"{module}.{symbol}"]
    subject_label = f"{module}.{symbol}" if symbol else module
    print(f"subject   : {subject_label}")
    print(f"scope     : {len(sources)} module(s) from {globs}")
    if not rows:
        print(f"edges     : NONE - no import in the declared scope resolves to {subject_label}. This is a READING "
              f"of IMPORTS only; it is not permission to delete (see NON-SCOPE below).")
    module_rows = [r for r in rows if r[2] == "MODULE"]
    lazy_rows = [r for r in rows if r[2] == "LAZY"]
    for label, block in (("MODULE-LEVEL (fails at import: the loud ones)", module_rows),
                         ("LAZY (inside a function: degrades instead of crashing: the SILENT ones)", lazy_rows)):
        if not block:
            continue
        print(f"{label}: {len(block)}")
        for rel, line, _scope, edge, names in block:
            named = f" names={list(names)}" if names else ""
            print(f"  {rel}:{line}  {edge}{named}")
    print("NON-SCOPE - this answers E1/E2/E6 (import edges) and NOTHING else. It does NOT see:")
    print("  E3 a config key that NAMES the path  (config/*.yaml, governance/session_plan_*.yaml#may_touch)")
    print("  E4 a rail or recipe that INVOKES it    (justfile, rail_mutations runner:, r5 gate argv:)")
    print("  E5 a spec or test that MENTIONS it     (specs/*.spec.md, tests/*.py)")
    print("  -> for those, run: just why <path>   (TEXTUAL: a mention may be a docstring)")
    return 0


# ── selftest: known answers over synthetic sources ────────────────────────────────────────────────────────────
_CLEAN_BOOT = "import sys\nsys.path.insert(0, '/x')\nfrom pipeline import io_guard\n"
_ABOVE_BOOT = "from pipeline import io_guard\nimport sys\nsys.path.insert(0, '/x')\n"
_IN_FUNC = "from pipeline import io_guard\nimport sys\n\n\ndef f():\n    sys.path.insert(0, '/x')\n"
_SIBLING_ABOVE = "import lib\nimport sys\nsys.path.insert(0, '/x')\n"
_PIPE_LIB = "from scripts.lib.write_guard import append_lines\n"
_PIPE_RAIL = "from scripts.cloud_balance import read\n"
_SCRIPTS_RAIL = "from scripts.check_x import main\n"
_SCRIPTS_PIPE = "from pipeline.io_guard import safe_write\n"


def refusal_of(rel: str, raw: bytes) -> str:
    """The message `decode_source` refuses with, or "" when it decodes - so a control can read the refusal."""
    try:
        decode_source(rel, raw)
    except SystemExit as exc:
        return str(exc)
    return ""


def selftest() -> int:
    """Drive both rules and both debt directions on synthetic sources — a stale exemption must be SEEN to fail."""
    cfg = {
        "rules": {
            "layer": {"first_party_roots": ["pipeline", "scripts", "tools"], "aliases": {"lib": "scripts.lib"},
                      "forbidden": [{"from": "pipeline", "to": "scripts", "except": "scripts.lib"},
                                    {"from": "pipeline", "to": "tools"},
                                    {"from": "scripts.lib", "to": "scripts", "except": "scripts.lib"},
                                    {"from": "scripts.lib", "to": "tools"}]},
            "bootstrap": {"mutation_attrs": ["insert", "append", "extend"], "mutation_object": "path",
                          "first_party_roots": ["pipeline", "scripts", "tools"], "sibling_imports_count": True},
        },
        "declared_debt": {"layer": {}, "bootstrap": {}},
    }

    def scan(rel: str, src: str) -> tuple[set[str], set[str]]:
        return scan_source(rel, src, cfg)

    def boot_of(rel: str, src: str) -> set[str]:
        return scan(rel, src)[1]

    def layer_of(rel: str, src: str) -> set[str]:
        return scan(rel, src)[0]

    rows = [
        ("R2: a first-party import ABOVE a module-level bootstrap is FOUND",
         boot_of("scripts/a.py", _ABOVE_BOOT) == {"scripts/a.py::pipeline"}),
        ("R2: the same import BELOW the bootstrap is clean",
         boot_of("scripts/a.py", _CLEAN_BOOT) == set()),
        ("R2: a mutation inside a FUNCTION is NOT the bootstrap (the 52-hit rule would be wrong)",
         boot_of("scripts/a.py", _IN_FUNC) == set()),
        ("R2: a bare import of a SIBLING above the bootstrap is FOUND (it resolves from one directory only)",
         boot_of("scripts/a.py", _SIBLING_ABOVE) == {"scripts/a.py::lib"}),
        ("R2: without a bootstrap there is no order to violate",
         boot_of("scripts/a.py", "import lib\nfrom pipeline import io_guard\n") == set()),
        ("R1: a pipeline module importing the shared LIBRARY is clean",
         layer_of("pipeline/a.py", _PIPE_LIB) == set()),
        ("R1: a pipeline module importing a RAIL is a fault",
         layer_of("pipeline/a.py", _PIPE_RAIL) == {"pipeline/a.py::scripts.cloud_balance"}),
        ("R1: the shared library importing a rail is a fault too (the inversion one level down)",
         layer_of("scripts/lib/a.py", _SCRIPTS_RAIL) == {"scripts/lib/a.py::scripts.check_x"}),
        ("R1: a rail importing the pipeline library is the ALLOWED direction",
         layer_of("scripts/a.py", _SCRIPTS_PIPE) == set()),
        ("R1: a LAZY import inside a function still violates the direction (a dependency is not a moment)",
         layer_of("pipeline/a.py", "def f():\n    from scripts.rail import x\n    return x\n")
         == {"pipeline/a.py::scripts.rail"}),
        ("DEBT: a live offender that is not declared is a fault, naming the offender",
         faults({"x::y"}, set()) == (["x::y"], [])),
        ("DEBT: a declaration with NO live offender behind it is a fault (an exemption outliving its offender)",
         faults(set(), {"x::y"}) == ([], ["x::y"])),
        ("DEBT: an exact match is quiet in BOTH directions",
         faults({"x::y"}, {"x::y"}) == ([], [])),
        # READ (D-2642, paid in code 2026-11-10): the rail decodes its own subjects strictly. BOTH directions -
        # a refusal-only control would also pass if decode_source refused EVERYTHING.
        ("READ: a source whose bytes are not UTF-8 is REFUSED BY NAME, never repaired",
         "pipeline/bad.py" in refusal_of("pipeline/bad.py", b"x = '\xff'\n")),
        ("READ: a valid UTF-8 source carrying non-ASCII text decodes unchanged (strict is not ASCII)",
         decode_source("pipeline/a.py", "# em dash \u2014 here\n".encode())
         == "# em dash \u2014 here\n"),
        # D-3558: THE INVERSE ARMS. Five controls, and the LAST is the one that matters: an unresolvable subject
        # must be REFUSED, because the inference that produced BUG-1590 was "no callers" read off an instrument
        # that could not have found one. A rule that answers "NONE" for a subject that does not exist is the defect
        # wearing the remedy's clothes.
        ("INV: `from pipeline.feedback import declared` is FOUND and NAMES the imported name",
         edge_rows("pipeline.feedback", {"a.py": "from pipeline.feedback import declared\n"})
         == [("a.py", 1, "MODULE", "pipeline.feedback", ("declared",))]),
        ("INV: `from pipeline import feedback` is FOUND - the form a `from X import` grep MISSES",
         edge_rows("pipeline.feedback", {"a.py": "from pipeline import feedback\n"})
         == [("a.py", 1, "MODULE", "pipeline.feedback", ("feedback",))]),
        ("INV: `import pipeline.feedback` is FOUND (the plain shape)",
         edge_rows("pipeline.feedback", {"a.py": "import pipeline.feedback\n"})
         == [("a.py", 1, "MODULE", "pipeline.feedback", ())]),
        ("INV: a LAZY import inside a try is FOUND and labelled LAZY (the SILENT one, BUG-1590)",
         edge_rows("pipeline.feedback",
                   {"a.py": "def f():\n    try:\n        from pipeline.feedback import x\n    except Exception:\n"
                            "        x = None\n"})
         == [("a.py", 3, "LAZY", "pipeline.feedback", ("x",))]),
        ("INV: an import of a DIFFERENT module is NOT reported (the query is not a substring match)",
         edge_rows("pipeline.feedback", {"a.py": "from pipeline.io_guard import safe_write\n"}) == []),
        #: THE OVER-REPORT ARM, and it is here because the FIRST CUT FAILED IT: 14 of 27 reported rows were
        #: `from pipeline import <other leaf>`, which imports the package, not the subject. An instrument that lies
        #: in the loud direction lies (D-3273) - it would have made this rail's answer unusable as evidence.
        ("INV: `from pipeline import another_leaf` is NOT an edge to pipeline.feedback (a prefix is not a dependency)",
         edge_rows("pipeline.feedback", {"a.py": "from pipeline import pipeline_paths\n"}) == []),
        ("INV: a bare `import pipeline` is NOT an edge to a LEAF (the package's __init__ is all it runs)",
         edge_rows("pipeline.feedback", {"a.py": "import pipeline\n"}) == []),
        ("INV: a SYMBOL subject is still reachable through the leaf form (the fourth shape)",
         edge_rows("pipeline.feedback",
                   {"a.py": "from pipeline import feedback\n"}) != []
         and any(r[3] == "pipeline.feedback" for r in edge_rows("pipeline.feedback",
                                                               {"a.py": "from pipeline import feedback\n"}))),
        ("INV: an UNRESOLVABLE subject is REFUSED, never answered with an empty list",
         resolve_subject("pipeline.no_such_module_xyz")[2] != ""),
    ]
    bad = 0
    for name, ok in rows:
        print(("  ok  " if ok else "  !!  ") + name)
        bad += 0 if ok else 1
    if bad:
        print(f"FAIL import-contract --selftest: {bad} known answer(s) did not fire")
        return 1
    print(f"ok import-contract --selftest: {len(rows)} known answers (a rule that cannot fail is not a check)")
    return 0


# ── reading ──────────────────────────────────────────────────────────────────────────────────────────────────
def main(argv: list[str]) -> int:
    """Report the two rule sets against their declared debt, and refuse BOTH a new offender and a stale exemption."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--why-not", metavar="SUBJECT",
                    help="INVERSE: who imports this? <path|dotted.module|dotted.module.symbol>. A READING of "
                         "import edges only (D-3558) - rc 0 when the subject resolves, rc 2 when it does not")
    args = ap.parse_args(argv)
    if args.selftest:
        return selftest()
    if args.why_not:
        return why_not(args.why_not, load_contract())

    cfg = load_contract()
    live_layer, live_boot = scan_tree(cfg)
    declared_layer = set((cfg["declared_debt"].get("layer") or {}).keys())
    declared_boot = set((cfg["declared_debt"].get("bootstrap") or {}).keys())
    bad = 0
    for rule, live, declared in (("R1 layering", live_layer, declared_layer),
                                 ("R2 bootstrap order", live_boot, declared_boot)):
        new, stale = faults(live, declared)
        print(f"{rule}: {len(live)} live offender(s), {len(declared)} declared "
              f"({'shrink-only' if live else 'no debt'})")
        for ident in new:
            print(f"  !! NEW OFFENDER {ident} — a rule this declaration forbids, introduced after {cfg['measured']}")
            bad += 1
        for ident in stale:
            print(f"  !! STALE EXEMPTION {ident} — declared debt with nothing behind it; remove it, or it is "
                  f"permission for the next offender to take its place")
            bad += 1
        for ident in sorted(live & declared):
            print(f"     declared: {ident}")
    if bad:
        print(f"FAIL import-contract: {bad} fault(s) — the import graph changed without the declaration "
              f"(config/import_contract.yaml)")
        return 1
    print("ok import-contract: no new offender, no stale exemption — the debt may only fall")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
