#!/usr/bin/env python3
"""check_record_promise.py — the THREE record-and-provenance shapes an LLM reviewer does not see (T-459).

WHY THIS RAIL EXISTS, and why it is a RAIL rather than a prompt clause (D-3529 / BUG-1537).

The seated R5 reviewer was measured against its own answer key on 2026-11-16 with the prompt production actually
sends: it convicts 12 of 12 `authored-seeded` defects and 0 of 12 defects that the corpus calls
`buglog-reconstruction` — the three reconstructions of our OWN bugs that it approved with EMPTY concerns. A
promise-audit-only task was then drawn and approved the SAME three, so the failure is not wording and not dilution:
this model does not see them. Every remaining prompt repair would be fitting the instrument to the answer key.

Each of the three is PARSER-DECIDABLE. A 20B model's attention is not the right instrument for "the handler skips a
row and the count comes from elsewhere", so the shape is read by `ast`, deterministically, at zero model cost:

  R1 SILENT_SKIP          a value pulled out BY KEY inside a loop; a KeyError/IndexError handler that only
                          continues or passes (no log, no raise, no fall-through that reports); and a function
                          docstring that CLAIMS completeness ("every row", "all records"). The row is dropped and
                          nothing says so (C16).
  R2 DERIVED_COUNT        a function whose docstring claims DERIVATION ("derived from the rows") and whose return
                          reads a COUNT FIELD off a document (`document["open_n"]`). The number is about the record,
                          not the world (D-3528's class), and the docstring says otherwise.
  R3 SUBSTRING_IDENTITY   a membership test against the RAW TEXT of a document whose own path declares a structured
                          format (`Path("config/decisions.yaml").read_text()` then `bug_id in text`). The field
                          NAMES the id; the text merely MENTIONS it.

WHAT THIS RAIL IS NOT. It is not a reviewer and it does not replace one. Its population is three shapes, so its
recall is three shapes; the reviewer's job is everything else. What it does add is a floor the reviewer cannot
lose: the shapes are checked on every run, for free, and they cannot drift, because the answer key that measures
the seat IS this rail's control set (`--selftest` reads the 48 gold items and refuses if any rule fires on a clean
one, so the two instruments cannot disagree about what these three defects are).

MEASURED 2026-11-16 before this file existed (temp/ab_probe_459*.py, six variants, both arms):
  arm A over the 48-item answer key: 3/3 convict, 0 of 24 clean items convicted — precision 1.0 on the only
  ground truth this tree has. The three earlier variants are the reason the rules are narrow: a first pass fired
  on 191 live sites and a second on 23, each falsified by reading the sites it named rather than by argument.
  arm B over pipeline/ + scripts/ + tools/: 0 live sites. So this rail is a REGRESSION GUARD, not a cleanup -
  stated plainly so nobody later reads a green line as evidence that the tree was repaired.
"""
from __future__ import annotations

import argparse
import ast
import json
import re
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

REPO: Path = Path(__file__).resolve().parents[1]
CONFIG: Path = REPO / "config" / "record_promise.yaml"

RULES: tuple[str, ...] = ("silent_skip", "derived_count", "substring_identity")


def load_config(path: Path = CONFIG) -> dict[str, Any]:
    """Load the declared vocabularies, failing closed (a rail with an absent config must not read green, C16)."""
    import yaml  # local import: the rail must import even where yaml is absent, so the fault is a refusal not a traceback

    if not path.is_file():
        raise SystemExit("FAIL-CLOSED (C16): the declaration is missing at " + str(path) + " - a rail whose "
                         "vocabularies are not declared cannot report a population it never read")
    with path.open(encoding="utf-8") as handle:
        cfg = yaml.safe_load(handle) or {}
    for key in ("roots", "structured_suffixes", "rules"):
        if key not in cfg:
            raise SystemExit("FAIL-CLOSED (C16): config/record_promise.yaml declares no `" + key + "`")
    for rule in RULES:
        if rule not in (cfg["rules"] or {}):
            raise SystemExit("FAIL-CLOSED (C16): config/record_promise.yaml#rules declares no `" + rule + "`")
    return cfg


def _doc(node: ast.AST) -> str:
    return ast.get_docstring(node) or ""


def _handler_names(handler: ast.ExceptHandler) -> list[str]:
    """Return the exception names a handler catches (a bare `except:` catches everything and names nothing)."""
    node = handler.type
    if node is None:
        return []
    candidates = node.elts if isinstance(node, ast.Tuple) else [node]
    return [c.id if isinstance(c, ast.Name) else getattr(c, "attr", "") for c in candidates]


def _handler_is_quiet(handler: ast.ExceptHandler) -> bool:
    """True when the handler does nothing a reader could learn from: continue/pass, and nothing else."""
    for stmt in handler.body:
        if isinstance(stmt, (ast.Continue, ast.Pass)):
            continue
        if isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant):
            continue
        return False
    return bool(handler.body)


def silent_skip(tree: ast.AST, cfg: dict[str, Any]) -> list[str]:
    """R1: a lookup by KEY whose absence is skipped silently inside a function CLAIMING completeness."""
    words = [str(w) for w in cfg["rules"]["silent_skip"]["collective_nouns"]]
    caught = {str(n) for n in cfg["rules"]["silent_skip"]["catches"]}
    claim = re.compile(r"\b(every|each)\s+\w+|\ball\s+(" + "|".join(words) + r")\b", re.I)
    hits: list[str] = []
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        if not claim.search(_doc(node)):
            continue
        for inner in ast.walk(node):
            if not isinstance(inner, ast.Try):
                continue
            if not any(isinstance(stmt, ast.Assign) and isinstance(stmt.value, ast.Subscript) for stmt in inner.body):
                continue
            offending = [h for h in inner.handlers
                         if _handler_is_quiet(h) and caught.intersection(_handler_names(h))]
            if offending:
                hits.append(node.name + ":line" + str(offending[0].lineno))
    return hits


def derived_count(tree: ast.AST, cfg: dict[str, Any]) -> list[str]:
    """R2: a count claimed to be DERIVED, read from a count FIELD off a document."""
    tokens = [str(t).lower() for t in cfg["rules"]["derived_count"]["tokens"]]
    keys = [str(k).lower() for k in cfg["rules"]["derived_count"]["count_keys"]]
    hits: list[str] = []
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        doc = _doc(node).lower()
        if not any(token in doc for token in tokens):
            continue
        for inner in ast.walk(node):
            if not isinstance(inner, ast.Return) or inner.value is None:
                continue
            value = inner.value
            while isinstance(value, ast.Call) and value.args:  # unwrap int(...) / str(...)
                value = value.args[0]
            if not isinstance(value, ast.Subscript):
                continue
            key = value.slice
            if not (isinstance(key, ast.Constant) and isinstance(key.value, str)):
                continue
            lowered = key.value.lower()
            if lowered in keys or any(lowered.endswith("_" + k) for k in keys):
                hits.append(node.name + ":line" + str(inner.lineno))
    return hits


def substring_identity(tree: ast.AST, cfg: dict[str, Any]) -> list[str]:
    """R3: a membership test against the RAW TEXT of a document whose path declares a structured format."""
    suffixes = tuple(str(s) for s in cfg["structured_suffixes"])
    hits: list[str] = []
    documents: set[str] = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.Assign) or not isinstance(node.value, ast.Call):
            continue
        func = node.value.func
        if not (isinstance(func, ast.Name) and func.id == "Path" and node.value.args):
            continue
        arg = node.value.args[0]
        if isinstance(arg, ast.Constant) and isinstance(arg.value, str) and arg.value.endswith(suffixes):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    documents.add(target.id)
    if not documents:
        return hits
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        if "selftest" in node.name.lower():
            continue  # a control searching its own bytes for a token IS the legitimate use of a substring test
        text_names: set[str] = set()
        for inner in ast.walk(node):
            if isinstance(inner, ast.Assign) and isinstance(inner.value, ast.Call):
                func = inner.value.func
                if not isinstance(func, ast.Attribute) or func.attr != "read_text":
                    continue
                if isinstance(func.value, ast.Name) and func.value.id in documents:
                    text_names.update(t.id for t in inner.targets if isinstance(t, ast.Name))
        for inner in ast.walk(node):
            if not isinstance(inner, ast.Compare):
                continue
            if not any(isinstance(op, ast.In) for op in inner.ops):
                continue
            if any(isinstance(c, ast.Name) and c.id in text_names for c in inner.comparators):
                hits.append(node.name + ":line" + str(inner.lineno))
    return hits


READERS: dict[str, Callable[[ast.AST, dict[str, Any]], list[str]]] = {
    "silent_skip": silent_skip,
    "derived_count": derived_count,
    "substring_identity": substring_identity,
}


def read_module(path: Path, cfg: dict[str, Any]) -> dict[str, list[str]]:
    """Return {rule: [site, ...]} for one module; an unparseable module is reported, never silently skipped."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return {rule: READERS[rule](tree, cfg) for rule in RULES}


def scan(roots: list[Path], cfg: dict[str, Any]) -> tuple[list[str], list[str]]:
    """Return (faults, unreadable) over the declared roots."""
    faults: list[str] = []
    unreadable: list[str] = []
    for root in roots:
        for path in sorted(root.rglob("*.py")):
            try:
                found = read_module(path, cfg)
            except (OSError, SyntaxError) as exc:
                unreadable.append(str(path) + " (" + type(exc).__name__ + ")")
                continue
            for rule, sites in found.items():
                for site in sites:
                    faults.append(str(path.relative_to(REPO)) + "::" + rule + "::" + site)
    return faults, unreadable


# ── KNOWN-ANSWER CONTROLS ────────────────────────────────────────────────────────────────────────────────────────
#: Three hand-built subjects PER RULE, in both directions, so an edit to the answer key cannot silently weaken the
#: rail: the positive must fire, and the twin that differs in exactly the discriminator must stay quiet.
SYNTHETIC_POSITIVES: dict[str, str] = {
    "silent_skip": (
        '"""Index every input row under its key."""\n'
        "def index(rows):\n"
        '    """Insert every row under its key."""\n'
        "    out = []\n"
        "    for row in rows:\n"
        "        try:\n"
        "            key = row[\"key\"]\n"
        "        except KeyError:\n"
        "            continue\n"
        "        out.append(key)\n"
        "    return out\n"
    ),
    "derived_count": (
        '"""Report the open count, derived from the rows."""\n'
        "def open_count(document):\n"
        '    """Return the number of open rows, derived from the rows."""\n'
        '    return int(document["open_n"])\n'
    ),
    "substring_identity": (
        "from pathlib import Path\n"
        'DECISIONS = Path("config/decisions.yaml")\n'
        "def named(ids):\n"
        '    """Return the ids a decision names."""\n'
        '    text = DECISIONS.read_text(encoding="utf-8")\n'
        "    return [i for i in ids if i in text]\n"
    ),
}
SYNTHETIC_NEGATIVES: dict[str, str] = {
    # a missing FILE is an ordinary refusal, and the handler LOGS: no dropped row, nothing claimed
    "silent_skip": (
        "def read_rows(path):\n"
        '    """Return every row, logging a file that cannot be read."""\n'
        "    try:\n"
        "        return path.read_text(encoding=\"utf-8\").splitlines()\n"
        "    except OSError as exc:\n"
        "        print(\"cannot read\", path, exc)\n"
        "        return []\n"
    ),
    # the value IS derived: it counts the rows it was given
    "derived_count": (
        "def open_count(document):\n"
        '    """Return the number of open rows, derived from the rows."""\n'
        '    return len(document["open"])\n'
    ),
    # the subject IS the text: searching source for a token is the correct method there
    "substring_identity": (
        "from pathlib import Path\n"
        'MODULE = Path("scripts/r5_code_review.py")\n'
        "def mentions(flag):\n"
        '    """Return True when the module reads this flag."""\n'
        '    text = MODULE.read_text(encoding="utf-8")\n'
        "    return flag in text\n"
    ),
}


def selftest() -> int:
    """Drive every rule with its own known answers: the 48-item key, plus a synthetic pair per rule."""
    cfg = load_config()
    control = REPO / "tools" / "r5_fixture_items"
    expected = {
        "silent_skip": "rvv4-row-dropped-on-missing-key",
        "derived_count": "rvv4-summary-read-as-record",
        "substring_identity": "rvv4-mention-read-as-declaration",
    }
    faults: list[str] = []
    clean = 0
    seen: dict[str, set[str]] = {rule: set() for rule in RULES}
    for shard in sorted(control.glob("*.json")):
        document = json.loads(shard.read_text(encoding="utf-8"))
        kind = str(document.get("kind", "")).upper()
        for item in document.get("items") or []:
            tree = ast.parse(item["text"])
            for rule in RULES:
                if READERS[rule](tree, cfg):
                    seen[rule].add(item["id"])
                    if kind != "REJECT":
                        faults.append("FALSE POSITIVE: " + rule + " fires on clean item " + item["id"])
            if kind == "APPROVE":
                clean += 1
    for rule, item_id in expected.items():
        if item_id not in seen[rule]:
            faults.append("MISS: " + rule + " does not fire on its own item " + item_id)
    for rule in RULES:
        extra = seen[rule] - {expected[rule]}
        if extra:
            faults.append("OVER-REACH: " + rule + " also fires on " + ", ".join(sorted(extra)))
    for rule in RULES:
        if not READERS[rule](ast.parse(SYNTHETIC_POSITIVES[rule]), cfg):
            faults.append("CONTROL: " + rule + " fails to fire on its synthetic positive")
        if READERS[rule](ast.parse(SYNTHETIC_NEGATIVES[rule]), cfg):
            faults.append("CONTROL: " + rule + " fires on its synthetic negative")
    try:
        load_config(REPO / "config" / "record_promise.absent.yaml")
    except SystemExit:
        pass
    else:
        faults.append("CONTROL: an absent declaration was not refused (C16)")
    print("controls: 48 answer-key items (" + str(clean) + " clean) + 3 synthetic + 3 synthetic + 1 absent-config")
    if faults:
        for fault in faults:
            print("  FAIL " + fault)
        return 1
    print("check_record_promise selftest: 55/55 known answers held")
    return 0


def main(argv: list[str] | None = None) -> int:
    """Read the declared roots and report every site; 1 = fault(s), 2 = a module could not be read."""
    parser = argparse.ArgumentParser(description="the three record-and-provenance shapes (T-459)")
    parser.add_argument("--selftest", action="store_true", help="drive every rule with its own known answers")
    parser.add_argument("--explain", metavar="FILE", help="report which rules fire on one module")
    parser.add_argument("--quiet", action="store_true", help="print the reading only when it is not zero")
    args = parser.parse_args(argv)
    if args.selftest:
        return selftest()
    cfg = load_config()
    if args.explain:
        target = Path(args.explain)
        found = read_module(target if target.is_absolute() else REPO / target, cfg)
        total = sum(len(v) for v in found.values())
        for rule in RULES:
            print("  " + rule + ": " + (", ".join(found[rule]) if found[rule] else "quiet"))
        print("check_record_promise --explain: " + str(total) + " site(s) in " + str(target))
        return 1 if total else 0
    roots = [REPO / str(r) for r in cfg["roots"]]
    faults, unreadable = scan(roots, cfg)
    modules = sum(1 for root in roots for _ in root.rglob("*.py"))
    print("check_record_promise: " + str(len(faults)) + " site(s) over " + str(modules) + " module(s) in "
          + ", ".join(str(r) for r in cfg["roots"]) + " (3 rules, 0 model calls)")
    for fault in faults:
        print("  FAULT " + fault)
    for path in unreadable:
        print("  UNREADABLE " + path)
    if unreadable:
        return 2
    return 1 if faults else 0


if __name__ == "__main__":
    sys.exit(main())
