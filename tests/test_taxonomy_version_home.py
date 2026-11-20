#!/usr/bin/env python3
"""test_taxonomy_version_home.py — BUG-1657 controls: ONE home for the taxonomy version.

THE DEFECT THESE PIN. The taxonomy's version had two declared homes — `config/taxonomy.yaml#version` (the
taxonomy's own) and a literal `pipeline.taxonomy_version` in `pipeline_config.yaml` — and they disagreed (v9 vs
v5.7). Every S4 row was stamped with the LITERAL, through `pipeline.stamp.stamp_record()`, so 3,448 rows classified
against the v9 menu would have carried `v5.7`. The strong identity (`menu_hash`) travelled on another axis and was
correct, which is why nothing reddened: the corpus would have been traceable by hash and mis-described by version.

WHAT THE FIX IS. A POINTER, not a copy: `pipeline.taxonomy_version_home: 'config/taxonomy.yaml#version'`.
`pipeline_paths._resolve_taxonomy_version()` resolves it and REFUSES a restated literal that disagrees. A pointer
cannot drift from its target, so the disagreement is removed structurally rather than policed by a reviewer.

THE CENSUS IS A RULE, NOT A LIST (BUG-1655's lesson). `test_no_config_file_restates_a_taxonomy_version` walks
every `config/*.yaml` and fails on ANY mapping key named `taxonomy_version` whose value looks like a version, so a
new file that restates the fact is caught without this test being edited.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

import yaml  # noqa: E402

from pipeline import pipeline_paths as PP  # noqa: E402

_VERSION_LITERAL = re.compile(r"^v\d+(\.\d+)?$")

#: Declared vocabulary: a literal under one of these keys is a RECORD OF THE PAST ("the fingerprint moved because
#: taxonomy_version was v5.5"), not a declaration of the present. The rule is general — any file, any depth — and
#: the vocabulary is declared once here rather than exempting files by name (a per-file exception list is how a
#: census rots). Same pattern as the GATE 2 sentence-start word set: a marker family, not a case list.
_HISTORY_KEYS: frozenset[str] = frozenset(
    {"fingerprint_moved_because", "superseded_because", "history", "note", "notes", "reason", "rationale"})


def _walk(node, path=()):
    """Yield (key-path, key, value) for every MAPPING key in a parsed YAML document."""
    if isinstance(node, dict):
        for k, v in node.items():
            yield path + (str(k),), str(k), v
            yield from _walk(v, path + (str(k),))
    elif isinstance(node, list):
        for i, v in enumerate(node):
            yield from _walk(v, path + (str(i),))


def test_the_live_version_is_the_taxonomy_files_own():
    tax = yaml.safe_load((REPO / "config" / "taxonomy.yaml").read_text(encoding="utf-8"))
    assert PP.TAXONOMY_VERSION == str(tax["version"]).strip()
    assert PP.TAXONOMY_VERSION, "an empty version is an untraceable label space (D-279)"


def test_the_declaration_is_a_pointer_not_a_copy():
    cfg = yaml.safe_load((REPO / "config" / "pipeline_config.yaml").read_text(encoding="utf-8"))
    block = cfg["pipeline"]
    assert "taxonomy_version_home" in block, "the pointer is the ONE declaration"
    assert _VERSION_LITERAL.match(str(block.get("taxonomy_version") or "x")) is None, (
        "pipeline.taxonomy_version must not carry a version LITERAL again — that is the BUG-1657 defect"
    )


def test_no_config_file_restates_a_taxonomy_version():
    """The census. Any config file may hold the fact ONLY as a pointer or a field-name list."""
    offenders: list[str] = []
    for path in sorted((REPO / "config").glob("*.yaml")):
        try:
            doc = yaml.safe_load(path.read_text(encoding="utf-8"))
        except yaml.YAMLError:  # pragma: no cover - a broken config is another test's subject
            continue
        for key_path, key, val in _walk(doc):
            if key != "taxonomy_version" or not isinstance(val, str):
                continue
            if any(seg in _HISTORY_KEYS for seg in key_path[:-1]):
                continue  # a record of what a past run saw, not a declaration of the present
            if _VERSION_LITERAL.match(val.strip()):
                offenders.append(f"{path.name}:{'.'.join(key_path)} = {val!r}")
    assert not offenders, "a second literal home for the taxonomy version: " + "; ".join(offenders)


def test_a_disagreeing_restatement_is_refused(monkeypatch=None):
    """The guard itself: a literal that disagrees with the pointer is a runtime error, not a preference."""
    src = (REPO / "pipeline" / "pipeline_paths.py").read_text(encoding="utf-8")
    assert "restates {restated!r} while" in src, "the disagreement refusal was removed"
    assert "two homes for one fact (BUG-1657/C12)" in src


def test_an_unresolvable_pointer_is_refused(tmp_path=None):
    """A pointer that cannot resolve must raise MissingDeclaredKey, never return a default."""
    bad = ["config/does_not_exist.yaml#version", "config/taxonomy.yaml", "config/taxonomy.yaml#no_such_key"]
    for pointer in bad:
        try:
            PP._read_yaml_home(pointer, where="test")
        except PP.MissingDeclaredKey:
            continue
        raise AssertionError(f"pointer {pointer!r} resolved instead of failing closed (C16)")


def test_the_schema_default_is_a_blank_not_a_confident_lie():
    from pipeline.schemas import StampedRecord
    assert StampedRecord.model_fields["taxonomy_version"].default == "", (
        "a stamped record with no version must read as a HOLE (C16), never as 'v5.0'"
    )


def test_the_stage4_prompt_header_renders_the_live_version():
    src = (REPO / "pipeline" / "stage4_merged_call.py").read_text(encoding="utf-8")
    assert "BOUNDARY DISCRIMINATORS (binding, taxonomy {TAXONOMY_VERSION})" in src, (
        "the PART 3 header must render the live version, never read a copy out of the boundary file"
    )
    assert "cfg.get('taxonomy_version'" not in src


def test_the_commit_writer_does_not_invent_a_version():
    """stage6 writes whatever the row carries; a missing one is a HOLE, not a confident "v5.0"."""
    src = (REPO / "pipeline" / "stage6_commit.py").read_text(encoding="utf-8")
    assert '_safe_str(fb.get("taxonomy_version"), "v5.0")' not in src, (
        "the commit writer is stamping a version the row never claimed"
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
    print(f"\n{'✅' if not bad else '❌'} test_taxonomy_version_home: {len(tests) - bad}/{len(tests)} controls held")
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(_main())
