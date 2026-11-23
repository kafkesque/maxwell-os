#!/usr/bin/env python3
"""test_menu_reclass_reader.py — the menu-reclass gate must READ the one taxonomy home, not a retired literal.

THE DEFECT THESE PIN (measured 2026-11-23). BUG-1657 moved the taxonomy version's single home to
`config/taxonomy.yaml#version` and left a POINTER in `config/version.yaml#taxonomy_version_home`.
`pipeline.pipeline_paths._resolve_taxonomy_version()` was updated; `scripts/check_menu_reclass_gate.py` was NOT,
so it raised "declares no taxonomy_version" on every run from the day the key moved. The rail was therefore
PERMANENTLY FATAL (rc 1) and its own `--selftest` failed for the same reason, which made the reader defect read
as a missing declaration. A gate that cannot pass does not protect anything; it spends its own authority (D-3101).

WHAT THE FIX IS. The reader imports `pipeline_paths.TAXONOMY_VERSION` — the ONE resolver — instead of opening
`config/version.yaml` and looking for a key that is no longer there. A second resolver in the rail would be the
second home BUG-1657 removed (C12/D-3034).

THE THIRD CONTROL IS THE CENSUS (BUG-1655's lesson): it walks the tree for any OTHER reader that still asks
`config/version.yaml` for a literal `taxonomy_version`, so the next one is caught without editing a list.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

import yaml  # noqa: E402

from pipeline import pipeline_paths as PP  # noqa: E402

_RAIL = REPO / "scripts" / "check_menu_reclass_gate.py"
_VERSION_CFG = REPO / "config" / "version.yaml"


def _load_rail():
    """Import the rail by path (it is a script, not a package module)."""
    spec = importlib.util.spec_from_file_location("_menu_reclass_gate_under_test", _RAIL)
    assert spec and spec.loader, "the rail cannot be loaded by path"
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _pointer_target() -> str:
    """Read the pointer declaration and return the version it resolves to, independently of the resolver."""
    doc = yaml.safe_load(_VERSION_CFG.read_text(encoding="utf-8")) or {}
    pointer = str(doc.get("taxonomy_version_home") or "").strip()
    assert pointer, "config/version.yaml declares no taxonomy_version_home pointer (BUG-1657 regression)"
    path_part, _, key = pointer.partition("#")
    assert path_part and key, f"the pointer is not a path#key: {pointer!r}"
    target = yaml.safe_load((REPO / path_part).read_text(encoding="utf-8")) or {}
    value = target.get(key)
    assert value, f"{path_part} declares no {key} (the pointer resolves to nothing)"
    return str(value)


def test_the_reader_agrees_with_the_one_resolver() -> None:
    """The rail's live version is the resolver's version — never a value read from a second place."""
    rail = _load_rail()
    assert rail._live_taxonomy_version() == str(PP.TAXONOMY_VERSION), (
        "the rail resolved a different taxonomy version than pipeline_paths: "
        f"{rail._live_taxonomy_version()!r} vs {PP.TAXONOMY_VERSION!r}"
    )


def test_the_reader_does_not_depend_on_a_retired_literal() -> None:
    """The version must resolve from the POINTER, even though version.yaml carries no literal any more."""
    doc = yaml.safe_load(_VERSION_CFG.read_text(encoding="utf-8")) or {}
    assert "taxonomy_version" not in doc, (
        "config/version.yaml has a literal taxonomy_version again — this control assumed BUG-1657's shape; "
        "the pointer, not the literal, is the declaration (re-read BUG-1657 before editing this)"
    )
    rail = _load_rail()
    assert rail._live_taxonomy_version() == _pointer_target(), (
        "the rail's version is not what its own pointer resolves to"
    )


def test_no_other_reader_asks_version_yaml_for_a_literal_taxonomy_version() -> None:
    """THE CENSUS: the fix is a rule, not one edit — no module may read the retired key off version.yaml.

    READ BY AST, not by substring (MEASURED 2026-11-23: a substring test flagged `pipeline/stage6_commit.py`,
    whose `fb.get("taxonomy_version")` reads a CHECKPOINT field and merely shares a file with a version.yaml read,
    and it flagged this very rail, whose only remaining mention is an error message). The shape is two facts
    CONNECTED: a name assigned from an expression naming `version.yaml`, and that same name indexed with the
    literal `taxonomy_version`.
    """
    import ast

    offenders: list[str] = []
    for path in sorted(list((REPO / "scripts").rglob("*.py")) + list((REPO / "pipeline").rglob("*.py"))
                       + list((REPO / "tools").rglob("*.py"))):
        if "__pycache__" in path.parts:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8", errors="replace"))
        aliases: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, (ast.Assign, ast.AnnAssign)) and node.value is not None:
                if any(isinstance(c, ast.Constant) and "version.yaml" in str(c.value) for c in ast.walk(node.value)):
                    targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                    aliases |= {t.id for t in targets if isinstance(t, ast.Name)}
        for node in ast.walk(tree):
            key = None
            base = None
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "get"
                    and node.args and isinstance(node.args[0], ast.Constant)):
                key, base = node.args[0].value, node.func.value
            elif isinstance(node, ast.Subscript) and isinstance(node.slice, ast.Constant):
                key, base = node.slice.value, node.value
            if key == "taxonomy_version" and isinstance(base, ast.Name) and base.id in aliases:
                offenders.append(f"{path.relative_to(REPO)}:{getattr(node, 'lineno', '?')}")
    assert not offenders, (
        "these sites still read the RETIRED literal taxonomy_version off a version.yaml document - the value moved to "
        "config/taxonomy.yaml#version behind a pointer (BUG-1657), and `str(None)` is the truthy string 'None', so "
        "the failure is a SILENT wrong stamp, not a crash: " + ", ".join(offenders)
    )
    assert not offenders, (
        "these modules still read version.yaml for a literal taxonomy_version (BUG-1657 left-behind class): "
        + ", ".join(offenders)
    )


def _main() -> int:
    tests = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_") and callable(f)]
    bad = 0
    for name, fn in tests:
        try:
            fn()
            print(f"  ✅ {name}")
        except Exception as e:  # noqa: BLE001 - a control reports, it does not raise into the harness
            print(f"  ❌ {name}: {type(e).__name__}: {e}")
            bad += 1
    print(f"\n{'✅' if not bad else '❌'} test_menu_reclass_reader: {len(tests) - bad}/{len(tests)} controls held")
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(_main())
