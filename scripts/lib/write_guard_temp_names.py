#!/usr/bin/env python3
"""write_guard_temp_names - the temp-name census rail, moved out of write_guard.py by line range (T-462).

WHY the split exists: write_guard.py measured 104,112 bytes against the review gate's 100,000-character
whole-file cap, so no reviewer could APPROVE it in one pass (T-462). The rail is a READER over the tree - it
shares nothing with the write mechanism except `REPO` and the two style accessors it reports through - so it
moves whole, byte-identical to write_guard.py lines 1416-1727.

WHY the guard is still imported here: `REPO` is the ONE definition of the tree root (C12), and `document_style`
the ONE declaration reader; copying either would be a second home. `main()` in write_guard.py reaches
`check_style`/`check_temp_names`/`census_temp_sites` through a LAZY import, so no cycle exists at import time.
"""

import ast

from scripts.lib.write_guard import REPO, WriteRefused, document_style, style_faults


def check_style() -> int:
    """Print, per DECLARED registry, whether it equals its own canonical rendering (BUG-1149's red loop).

    The population is config/artifact_ownership.yaml#document_style.checked: a registry is checked because it
    was DECLARED, never because a filename pattern happened to match. An artifact that carries comments cannot
    join this list without losing them (safe_dump drops comments), so membership is a decision, not a sweep.
    """
    try:
        style = document_style()
    except WriteRefused as exc:
        print("FAIL write-guard-style: " + str(exc))
        return 1
    checked = [str(q) for q in (style.get("checked") or [])]
    if not checked:
        print("FAIL write-guard-style: document_style.checked names no registry - a style rail with an empty "
              "population cannot go RED, which is indistinguishable from passing")
        return 1
    faults = 0
    for rel in checked:
        found = style_faults(REPO / rel)
        if found:
            faults += 1
            for line in found:
                print("  !! " + line)
        else:
            print("  ok " + rel + ": equals its own canonical rendering (declared width "
                  + str(style["yaml_width"]) + ")")
    if faults:
        print("FAIL write-guard-style: " + str(faults) + " of " + str(len(checked)) + " declared registry(ies) do "
              "not equal their own canonical rendering - re-write each through write_guard.canonical_text")
        return 1
    print("ok write-guard-style: " + str(len(checked)) + " declared registry(ies) equal their canonical rendering "
          "(width " + str(style["yaml_width"]) + ")")
    return 0


TEMP_NAME_APIS: frozenset[str] = frozenset({"mkstemp", "NamedTemporaryFile", "TemporaryFile"})
CLOCK_ATTRIBUTES: frozenset[str] = frozenset({"now", "today", "utcnow", "strftime", "localtime"})


def _call_name(node: ast.Call) -> str:
    """The bare name of a call's callee (`temp_beside`, `now`, ...), or '' when it is not a simple name."""
    if isinstance(node.func, ast.Attribute):
        return str(node.func.attr)
    if isinstance(node.func, ast.Name):
        return str(node.func.id)
    return ""


def _constant_tmp(node: ast.AST) -> bool:
    """Does this expression carry a literal string ending in '.tmp'?"""
    for child in ast.walk(node):
        if isinstance(child, ast.Constant) and isinstance(child.value, str) and child.value.endswith(".tmp"):
            return True
    return False


def _temp_api_args(tree: ast.AST) -> set[int]:
    """Id() of every node sitting inside a mkstemp/NamedTemporaryFile call - the SAFE shape (a measured exemption)."""
    exempt: set[int] = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or _call_name(node) not in TEMP_NAME_APIS:
            continue
        for arg in list(node.args) + [kw.value for kw in node.keywords]:
            exempt.update(id(child) for child in ast.walk(arg))
    return exempt


CONTROL_MARKER = "noqa: BUG1240"


def _declares_control(source_lines: list[str], lineno: int) -> bool:
    """Is this line DECLARED a measurement control? (`# noqa: BUG1240 - <reason>`)

    WHY AN EXEMPTION EXISTS AT ALL. The null baseline for this class must CONTAIN the bad shape - that is what a
    control arm is - so a detector that cannot tell a control from a defect forces the control to be written to
    dodge the detector, which is how a rail teaches people to hide the shape it exists to find. The exemption is
    LINE-LEVEL, PRINTED on every run, and must carry a REASON after the marker: a bare marker is not a reason and
    is therefore not an exemption (fail-closed - an unexplained hole is exactly what a rail may not have, C16).
    """
    if not 1 <= lineno <= len(source_lines):
        return False
    line = source_lines[lineno - 1]
    if CONTROL_MARKER not in line:
        return False
    return bool(line.split(CONTROL_MARKER, 1)[1].strip())


def _temp_sites(source: str) -> list[tuple[int, list[str], bool]]:
    """Every site that derives a temp name FROM its destination: ONE entry per line, every shape, and its exemption.

    WHY ONE ENTRY PER LINE. A site can compose TWO shapes at once - `path.with_suffix(path.suffix + ".tmp")` is a
    `with_suffix(...)` call AND a `str-path + ".tmp"` - and the first version of this detector appended a fault for
    each, so it reported **30 faults for the 22 sites** in this tree. A count eight larger than its population is
    the defect this tree keeps paying for (BUG-1198: one number carrying two populations), and the remedy is the
    same one this rail applies to temp names: one home, one count.
    """
    tree = ast.parse(source)
    lines = source.splitlines()
    exempt_nodes = _temp_api_args(tree)
    per_line: dict[int, list[str]] = {}
    for node in ast.walk(tree):
        if id(node) in exempt_nodes:
            continue
        lineno = int(getattr(node, "lineno", 0) or 0)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) \
                and node.func.attr in {"with_suffix", "with_name"} and node.args and _constant_tmp(node.args[0]):
            per_line.setdefault(lineno, []).append(f"{node.func.attr}(...)")
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add) \
                and isinstance(node.right, ast.Constant) and str(node.right.value).endswith(".tmp"):
            per_line.setdefault(lineno, []).append("str-path + '.tmp'")
    return sorted((line, list(dict.fromkeys(shapes)), _declares_control(lines, line))
                  for line, shapes in per_line.items())


def fixed_temp_faults(source: str, label: str = "<string>") -> list[str]:
    """Every DESTINATION-DERIVED FIXED temp name in one module's source, ONE fault per site (BUG-1240).

    THE RULE: a temporary name may not be computed FROM the destination with a CONSTANT suffix, because then two
    runs share it. `path.with_suffix(".json.tmp")`, `str(path) + ".tmp"` and `path.with_name(path.name + ".tmp")`
    all fail the same way: the rename is atomic, the WINDOW is not, so run B's temp can be the bytes run A renames
    into place and an artifact carries another run's content while both processes report success.

    MEASURED 2026-11-04 (`scripts/audit_temp_publish_race.py`, 8 processes, one destination, one variable varied):
    the fixed shape produced **1** distinct temp path for 8 writers, `temp_beside` produced 8. The bug's own census
    named 5 sites; this scan found 22 sites in 21 modules, which is why the rule is a reader and not an edit.

    TWO EXEMPTIONS, both measured rather than assumed (a rail that cries wolf is spent authority):
      * a name handed to `tempfile.mkstemp`/`NamedTemporaryFile` as its prefix/suffix is SAFE - mkstemp appends its
        own randomness, so `mkstemp(suffix=path.suffix + ".tmp")` is unique. The first version of this scan
        reported 39 faults, 17 of them exactly that shape; refusing them would have been a false RED.
      * a destination-derived name that carries NO constant `.tmp` (e.g. `with_suffix(kind + suffix)`) is not
        judged here: this rail decides ONE question - is a CONSTANT temp name derived from the destination.

    Parsed with `ast`, never a line regex: this module's own docstring QUOTES the bad shape, and a text scan would
    flag the explanation as the defect (the BUG-1058 class - a reader that cannot tell prose from code).
    """
    return [f"{label}:{lineno} derives a temp name FROM the destination via {' and '.join(shapes)} - two runs "
            f"share it, so the rename is atomic and the WINDOW is not; call temp_beside(destination)"
            for lineno, shapes, control in _temp_sites(source) if not control]


def _assignments(tree: ast.Module) -> dict[int, dict[str, list[ast.expr]]]:
    """Scope -> {name: every right-hand side assigned to it}. Scope id 0 is the module; a function keys on id(fn)."""
    scopes: dict[int, dict[str, list[ast.expr]]] = {}

    def collect(root: ast.AST, key: int) -> None:
        table = scopes.setdefault(key, {})
        for node in ast.walk(root):
            if not isinstance(node, (ast.Assign, ast.AnnAssign)) or node.value is None:
                continue
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            for target in targets:
                if isinstance(target, ast.Name):
                    table.setdefault(target.id, []).append(node.value)

    collect(tree, 0)  # module scope first, so a function-local re-assignment also lands in its own table
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            collect(node, id(node))
    return scopes


def _carries_clock(expr: ast.AST) -> bool:
    """Does this expression read a clock? (`now()`, `today()`, `utcnow()`, `strftime(...)`, `localtime(...)`)"""
    for child in ast.walk(expr):
        if isinstance(child, ast.Attribute) and child.attr in CLOCK_ATTRIBUTES:
            return True
        if isinstance(child, ast.Name) and child.id in {"strftime", "localtime"}:
            return True
    return False


def _destination_built_from_clock(argument: str, table: dict[str, list[ast.expr]],
                                  *, max_nodes: int = 60) -> str:
    """Follow the destination's definition chain (EVERY identifier, breadth-first) and return its clock evidence.

    TWO EARLIER VERSIONS OF THIS TEST WERE WRONG, and both wrong answers are why it is written this way (D-3273: a
    verdict may not claim more than its instrument measured). v1 asked "is there a clock token anywhere in the
    enclosing function" and answered 11, counting a payload field like `"validated_at": now()` as a destination. v2
    followed only the FIRST known identifier per hop and answered 4, missing `dest = DIR / f"{stamp}.json"` with
    `stamp = now().strftime(...)`. Breadth-first over every identifier answers 5, and each of the five was read by
    hand before the number was published.
    """
    queue, seen = [argument], set()
    while queue and len(seen) < max_nodes:
        name = queue.pop(0)
        if name in seen:
            continue
        seen.add(name)
        for expr in table.get(name, []):
            if _carries_clock(expr):
                return f"{name} = {ast.unparse(expr)}"
            queue.extend(sorted({n.id for n in ast.walk(expr) if isinstance(n, ast.Name)}))
    return ""


def census_temp_sites(roots: tuple[str, ...] = ("pipeline", "scripts", "tools")) -> int:
    """REPORT, never a rail: every temp name derived from a destination, and which half of BUG-1240 it still carries.

    BUG-1240 has TWO halves and this tree fixed one of them. A UNIQUE temp name removes the torn publish (run B's
    temp file being the bytes run A renames into place). It does NOT remove the shared DESTINATION: where the
    destination itself is built from a second-resolution timestamp, two runs in one second still land on one file,
    and the second one overwrites the first. That is BUG-1239's class (a timestamp is not an identity), and this
    command is how its exposure is counted rather than remembered.

    It is deliberately NOT on the health ladder and always exits 0: a report that turned RED would be a second rail
    with an unowned threshold, and a rail nobody has decided to hold is a rail that gets waived.
    """
    sites: list[tuple[str, int, str, str, str]] = []
    declared: list[str] = []
    for root in roots:
        for path in sorted((REPO / root).rglob("*.py")):
            try:
                source = path.read_text(encoding="utf-8")
                tree = ast.parse(source)
            except (OSError, UnicodeDecodeError, SyntaxError):
                continue
            scopes = _assignments(tree)
            lines = source.splitlines()
            for node in ast.walk(tree):
                if not isinstance(node, ast.Call) or _call_name(node) != "temp_beside" or not node.args:
                    continue
                if _declares_control(lines, int(getattr(node, "lineno", 0) or 0)):
                    declared.append(f"{path.relative_to(REPO)}:{node.lineno}")
                    continue
                arg = ast.unparse(node.args[0]).strip()
                owner = _enclosing_function(tree, node)
                table = scopes.get(id(owner) if owner else 0, {})
                evidence = (_destination_built_from_clock(arg, table) if arg.isidentifier()
                            else (f"inline: {arg}" if _carries_clock(node.args[0]) else ""))
                published = "replace" if _publishes_by_replace(tree, node) else "NO replace"
                sites.append((str(path.relative_to(REPO)), int(getattr(node, "lineno", 0) or 0), arg,
                              "CLOCK" if evidence else "STATIC", published))
                if evidence:
                    print(f"  CLOCK {path.relative_to(REPO)}:{node.lineno}  destination={arg}  <- {evidence[:100]}")
    clocked = sum(1 for s in sites if s[3] == "CLOCK")
    replaced = sum(1 for s in sites if s[4] == "replace")
    modules = len({s[0] for s in sites})
    if declared:
        print(f"  NOTE: {len(declared)} site(s) are declared measurement controls and are excluded from the census: "
              + ", ".join(declared))
    print(f"temp-site census: {len(sites)} site(s) in {modules} module(s); {clocked} build their destination from a "
          f"CLOCK (BUG-1239's half, still open); {len(sites) - clocked} from a stable path; {replaced} publish by "
          f"replace, {len(sites) - replaced} without")
    return 0


def _enclosing_function(tree: ast.Module, node: ast.AST) -> ast.AST | None:
    """The innermost function containing `node`, or None at module scope (C12: ONE home for this question)."""
    best: ast.AST | None = None
    for candidate in ast.walk(tree):
        if isinstance(candidate, (ast.FunctionDef, ast.AsyncFunctionDef)) \
                and candidate.lineno <= getattr(node, "lineno", 0) <= (candidate.end_lineno or candidate.lineno):
            if best is None or candidate.lineno > getattr(best, "lineno", 0):
                best = candidate
    return best


def _publishes_by_replace(tree: ast.Module, node: ast.AST) -> bool:
    """Does the scope that writes this temp file also rename it into place? (`tmp.replace(dest)` / `os.replace`)"""
    scope = _enclosing_function(tree, node) or tree
    return any(isinstance(child, ast.Call) and _call_name(child) == "replace" for child in ast.walk(scope))


def check_temp_names(roots: tuple[str, ...] = ("pipeline", "scripts", "tools")) -> int:
    """The rail: no module in the declared roots may derive a temp name from its destination (BUG-1240).

    SELF-CONTROLLED ON EVERY RUN: the scan is first asked to FIRE on two known-bad sources and to stay QUIET on
    the good one. A detector never seen to fire is a comment (BUG-492), and a detector that only ever ran on a
    clean tree would report "0 faults" for a regex that matches nothing.
    """
    controls = [
        ('import os\nfrom pathlib import Path\np = Path("a.json")\nt = p.with_suffix(".json.tmp")\n', 1),
        ('import os\np = "a.json"\nt = p + ".tmp"\n', 1),
        ('from scripts.lib.write_guard import temp_beside\np = "a.json"\nt = temp_beside(p)\n', 0),
        # the exemption must WORK when it carries a reason, and must NOT work when it does not (fail-closed)
        ('import os\np = "a.json"\nt = p + ".tmp"  # noqa: BUG1240 - the OLD arm of a null baseline\n', 0),
        ('import os\np = "a.json"\nt = p + ".tmp"  # noqa: BUG1240\n', 1),
    ]
    for source, want in controls:
        got = len(fixed_temp_faults(source))
        if got != want:
            print(f"FAIL-CLOSED (write_guard): the temp-name detector itself is broken - it found {got} fault(s) "
                  f"in a control that must yield {want}. A rail that cannot see the shape it names is a comment.")
            return 2
    faults: list[str] = []
    scanned = 0
    controls_declared = 0
    for root in roots:
        for path in sorted((REPO / root).rglob("*.py")):
            try:
                source = path.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError) as exc:
                faults.append(f"{path.relative_to(REPO)}: unreadable ({exc}) - a module this rail cannot read is "
                              f"UNMEASURED, never clean")
                continue
            scanned += 1
            faults.extend(fixed_temp_faults(source, str(path.relative_to(REPO))))
            controls_declared += sum(1 for _lineno, _shapes, control in _temp_sites(source) if control)
    for fault in faults:
        print("  !! " + fault)
    if controls_declared:
        print(f"  NOTE: {controls_declared} site(s) carry a declared control exemption (`{CONTROL_MARKER} - <reason>`) "
              f"and are not counted as faults; a control arm must contain the shape it measures")
    print(f"temp-name rail: {scanned} module(s) scanned, {len(faults)} site(s) deriving a temp name from a "
          f"destination" + (f", {controls_declared} declared control(s)" if controls_declared else ""))
    if faults:
        print("  REMEDY: `from scripts.lib.write_guard import temp_beside` and `tmp = temp_beside(destination)` - "
              "the ONE place that name is chosen, unique per process (C6).")
        return 1
    return 0
