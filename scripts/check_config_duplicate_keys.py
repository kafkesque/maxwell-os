#!/usr/bin/env python3
"""scripts/check_config_duplicate_keys.py — fail loudly on duplicate keys in config (BUG-730).

WHY THIS EXISTS. PyYAML's `safe_load` and Python's `json.load` both keep the LAST duplicate key
and raise nothing. A second top-level block therefore does not ADD to a mapping — it REPLACES it.
That happened for real on 2026-10-12: a `reroute:` block was appended to `config/content_types.yaml`
while the file already had a `reroute:` mapping higher up, so `reroute.ti_to_pt_keywords` silently
became empty, `TI_TO_PT_KEYWORDS` became `()`, and the entire `tool_instruction -> process_template`
routing tier went DEAD — measured as 10 moves disappearing from the router diff, with no error,
no warning and no failing test. It was caught by a DIFF, which is luck.

That is the C16 class (no silent errors) applied to the CONFIG SURFACE: every governed threshold,
vocabulary and flag in this repo is loaded from config/, so one duplicate key can disable a rule
that a whole decision depends on while every rail stays green.

WHAT IT CHECKS:
  * every `config/**/*.yaml` — duplicate keys at ANY nesting depth (last-wins is silent);
  * every `config/**/*.yaml` — a LIST ITEM pushed into a trailing comment by a hand edit, which stops
    being an item and becomes prose (BUG-1558, MEASURED 2026-11-17: `- openai/gpt-oss-20b` was swallowed
    into the previous item's comment and `yaml.safe_load` still said "ok");
  * every `config/**/*.json` — same defect, same silence.
It does NOT validate values, types or intent; other rails own that. This one answers a single
question: can any file here silently LOSE something that was written into it — a key, or an item?

Exit: 0 clean | 1 duplicate(s) found | 2 could not scan.
Usage: python3 scripts/check_config_duplicate_keys.py [--quiet] [--paths config ...]
"""

from __future__ import annotations

import argparse
import collections
import json
import re
import sys
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_PATHS: tuple[str, ...] = ("config",)


class _DuplicateKeyError(ValueError):
    """Raised with the offending key(s) and 1-based line number."""


class _StrictLoader(yaml.SafeLoader):
    """A SafeLoader that REFUSES duplicate mapping keys instead of letting the last one win."""


def _construct_mapping(loader: _StrictLoader, node: yaml.MappingNode, deep: bool = False) -> dict:
    """Build a mapping, failing on any key that appears twice in the SAME block."""
    keys: list[str] = []
    for key_node, _ in node.value:
        try:
            keys.append(str(loader.construct_object(key_node, deep=True)))
        except yaml.YAMLError:
            keys.append("<unhashable>")
    duplicates = [key for key, count in collections.Counter(keys).items() if count > 1]
    if duplicates:
        raise _DuplicateKeyError(
            f"duplicate key(s) {duplicates} at line {node.start_mark.line + 1}"
        )
    return yaml.SafeLoader.construct_mapping(loader, node, deep)


_StrictLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _construct_mapping
)


def _json_pairs(pairs: list[tuple[str, Any]]) -> dict:
    """`object_pairs_hook` that raises on a duplicate JSON key."""
    keys = [key for key, _ in pairs]
    duplicates = [key for key, count in collections.Counter(keys).items() if count > 1]
    if duplicates:
        raise _DuplicateKeyError(f"duplicate key(s) {duplicates}")
    return dict(pairs)


_DISPLACED_ITEM = re.compile(r"\s{2,}-\s+(\S+)\s*$")


def _split_comment(line: str) -> tuple[str | None, str | None]:
    """Split one YAML line into (live content, comment text), or (None, None) if it has no comment.

    A `#` opens a comment only at line start or after whitespace, and only OUTSIDE a quoted scalar —
    otherwise `key: "a#b"` would be misread.

    Args:
        line: one physical line of a YAML file.

    Returns:
        The content before the `#`, and the comment text after it (empty string for a bare `#`), or
        (None, None) when the line carries no comment at all.
    """
    quote: str | None = None
    for index, char in enumerate(line):
        if quote:
            if char == quote:
                quote = None
            continue
        if char in "\"'":
            quote = char
            continue
        if char == "#" and (index == 0 or line[index - 1].isspace()):
            return line[:index], line[index + 1:]
    return None, None


def displaced_items(text: str) -> list[str]:
    """Return faults for list items that a hand edit PUSHED INTO a trailing comment (BUG-1558).

    MEASURED 2026-11-17. `config/escalation_policy.yaml` carried, inside `catalogue_only.timed_out_twice`,
    the line::

        - z-ai/glm-5.3-flash   # reachable; kept in the record so the desire is not re-litigated   - openai/gpt-oss-20b

    The next item had been collapsed onto the END of the previous item's comment, so `openai/gpt-oss-20b`
    stopped being an item and became prose. `yaml.safe_load` returned a document and said nothing; the
    strict duplicate-key loader above also said nothing, because no KEY was lost. Only the ITEM was.

    That is this rail's own question one grain down. The docstring asks "can any file here silently LOSE
    a key that was written into it?" — and the answer this class gives is yes, also an item. The detector
    is deliberately narrow so it can be true over all 173 config files: it fires only when a line carries
    BOTH live content before the `#` AND, at the very end of that line's comment, a run of two or more
    spaces followed by `- item`. A comment that BEGINS the line (`#   - some-model`) is a deliberate
    commented-out entry, not a displacement, and is never reported.

    Args:
        text: the whole file's text.

    Returns:
        One fault string per displaced item, each carrying its 1-based line number.
    """
    faults: list[str] = []
    for line_no, line in enumerate(text.splitlines(), start=1):
        before, comment = _split_comment(line)
        if before is None or not before.strip() or not comment:
            continue
        match = _DISPLACED_ITEM.search(comment)
        if match:
            faults.append(f"DISPLACED-ITEM: line {line_no}: `- {match.group(1)}` sits inside the comment of "
                          f"a LIVE line, so it is prose and not an item — split it onto its own line")
    return faults


def check_file(path: Path) -> list[str]:
    """Return the faults for ONE config file (empty list = clean).

    Args:
        path: A .yaml/.yml or .json file.

    Returns:
        Human-readable fault strings.
    """
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        return [f"UNREADABLE: {exc}"]
    try:
        if path.suffix in (".yaml", ".yml"):
            yaml.load(text, Loader=_StrictLoader)
            return displaced_items(text)
        elif path.suffix == ".json":
            json.loads(text, object_pairs_hook=_json_pairs)
        else:
            return []
    except _DuplicateKeyError as exc:
        return [f"DUPLICATE-KEY: {exc}"]
    except yaml.YAMLError as exc:
        return [f"YAML-ERROR: {str(exc)[:160]}"]
    except json.JSONDecodeError as exc:
        return [f"JSON-ERROR: {str(exc)[:160]}"]
    return []


_SELFTEST_DUPLICATE_YAML = "a:\n  x: 1\na:\n  z: 2\n"
_SELFTEST_CLEAN_YAML = "a:\n  x: 1\nb:\n  z: 2\n"
_SELFTEST_DUPLICATE_JSON = '{"a": 1, "a": 2}'
#: BUG-1558's own bytes, reproduced: the second item is collapsed onto the end of the first one's comment.
_SELFTEST_DISPLACED_YAML = (
    "a:\n"
    "  - one    # first, and a long enough reason   - two\n"
    "  - three\n"
)
#: The INVERSION control: a full-line commented-out entry is deliberate and must never be reported.
_SELFTEST_COMMENTED_OUT_YAML = "a:\n  - one\n  #   - two\n  - three    # a plain trailing note\n"


def _selftest() -> int:
    """Known-answer controls (BUG-492): the detector must be SEEN to fire AND to stay quiet.

    A control nothing runs is a comment, so this rail ships with five: a duplicate YAML key, a
    clean YAML mapping, a duplicate JSON key, a list item pushed into a trailing comment (BUG-1558),
    and its inversion — a deliberately commented-out item, which must stay quiet.

    Returns:
        0 when every control behaves, 1 otherwise.
    """
    import tempfile

    checks: list[tuple[str, bool]] = []
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        duplicate_yaml = root / "dup.yaml"
        duplicate_yaml.write_text(_SELFTEST_DUPLICATE_YAML, encoding="utf-8")
        clean_yaml = root / "clean.yaml"
        clean_yaml.write_text(_SELFTEST_CLEAN_YAML, encoding="utf-8")
        duplicate_json = root / "dup.json"
        duplicate_json.write_text(_SELFTEST_DUPLICATE_JSON, encoding="utf-8")
        displaced_yaml = root / "displaced.yaml"
        displaced_yaml.write_text(_SELFTEST_DISPLACED_YAML, encoding="utf-8")
        commented_yaml = root / "commented.yaml"
        commented_yaml.write_text(_SELFTEST_COMMENTED_OUT_YAML, encoding="utf-8")
        checks.append(("a duplicate YAML key IS reported", bool(check_file(duplicate_yaml))))
        checks.append(("a clean YAML mapping is NOT reported", not check_file(clean_yaml)))
        checks.append(("a duplicate JSON key IS reported", bool(check_file(duplicate_json))))
        checks.append(("a list item pushed INTO a comment IS reported (BUG-1558)",
                       any("DISPLACED-ITEM" in fault for fault in check_file(displaced_yaml))))
        checks.append(("a deliberately commented-out item is NOT reported (the inversion)",
                       not check_file(commented_yaml)))

    for label, ok in checks:
        print(f"  {'✅' if ok else '❌'} {label}")
    misbehaved = [label for label, ok in checks if not ok]
    if misbehaved:
        print(f"FAIL duplicate-keys selftest: {len(misbehaved)} control(s) misbehaved: {misbehaved}")
        return 1
    print(f"✅ duplicate-keys selftest: {len(checks)} controls behaved (fires on duplicates, quiet on clean).")
    return 0


def discover(paths: tuple[str, ...]) -> list[Path]:
    """Every .yaml/.yml/.json under the given roots, sorted for a stable report."""
    found: list[Path] = []
    for raw in paths:
        root = (ROOT / raw) if not Path(raw).is_absolute() else Path(raw)
        if root.is_file():
            found.append(root)
            continue
        for pattern in ("**/*.yaml", "**/*.yml", "**/*.json"):
            found.extend(sorted(root.glob(pattern)))
    return sorted({p for p in found if p.is_file()})


def main() -> int:
    ap = argparse.ArgumentParser(description="Fail on duplicate config keys and displaced list items (BUG-730/BUG-1558).")
    ap.add_argument("--paths", nargs="+", default=list(DEFAULT_PATHS), help="roots to scan (default: config)")
    ap.add_argument("--quiet", action="store_true", help="print only the verdict line")
    ap.add_argument("--selftest", action="store_true", help="known-answer controls (BUG-492): the detector must be SEEN to fire")
    args = ap.parse_args()

    if args.selftest:
        return _selftest()

    files = discover(tuple(args.paths))
    if not files:
        print(f"FAIL duplicate-keys: nothing to scan under {args.paths} — refusing to pass vacuously (C16).")
        return 2

    faulty: dict[Path, list[str]] = {}
    for path in files:
        faults = check_file(path)
        if faults:
            faulty[path] = faults

    for path, faults in faulty.items():
        for fault in faults:
            print(f"  ❌ {path.relative_to(ROOT) if path.is_relative_to(ROOT) else path}: {fault}")

    if faulty:
        print(f"\nFAIL duplicate-keys: {len(faulty)} of {len(files)} file(s) can SILENTLY lose a key or an item.")
        print("A duplicate key does not add to a mapping — it REPLACES the earlier one (BUG-730).")
        print("An item pushed into a trailing comment stops being an item and becomes prose (BUG-1558).")
        return 1
    if not args.quiet:
        print(f"✅ duplicate-keys: {len(files)} config file(s) scanned, no duplicate keys and no displaced item "
              f"— nothing written into them can be lost silently.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
