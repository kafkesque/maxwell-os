"""scripts/lib/yaml_fast.py — the ONE YAML entry point for the rails: the C parser when the box has one.

WHY THIS FILE EXISTS (MEASURED 2026-11-24, cProfile over `scripts/check_config_defaults.py --quiet`). 16.4 s of
that rail's 26.4 s profiled runtime was PURE-PYTHON YAML PARSING: 166 registry documents through
`yaml.safe_load`, ~0.098 s each. That is the single largest cost in the ladder's F2 family, and it is the reason
those rails could not be wired to the commit door (a 10.6 s rail at every commit is a tax the owner pays for
every edit).

MEASURED on the four largest registries (config/pipeline_config.yaml, rail_registry.yaml, task_register.yaml,
decisions.yaml), same process, same bytes: `yaml.safe_load` 4.14 s vs `Loader=CSafeLoader` 0.21 s — **20x**.

WHY THE SUBSTITUTION IS SAFE. `CSafeLoader` is the SAME `SafeConstructor` and the SAME `Resolver` behind the
libyaml C parser, not a different parser: the object graph is identical, merge keys (`<<`) work, and duplicate
keys keep their documented behaviour (last wins — which `scripts/lib/yaml_guard.py` refuses at WRITE time, on the
bytes, so nothing about that guard depends on the loader's speed). Only the error message text differs on a
malformed document, and a malformed document still raises `yaml.YAMLError`.

WHY THE FALLBACK IS NOT A nicety. libyaml is an optional C extension. A host without it must run the pipeline
SLOWER, never differently (C23/C24/C26) — so the pure-Python `SafeLoader` stays the declared fallback and nothing
in the tree imports `yaml.safe_load` on a hot path again.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

#: The declared loader: the C safe loader when the box has libyaml, the pure-Python safe loader otherwise.
LOADER = getattr(yaml, "CSafeLoader", yaml.SafeLoader)

#: True when the C parser is in use (a receipt may record it; nothing may BRANCH on it).
ACCELERATED: bool = LOADER is not yaml.SafeLoader


def safe_load(text: str | bytes) -> Any:
    """Parse ONE YAML document with the fastest safe loader available (same constructor, same result)."""
    return yaml.load(text, Loader=LOADER)


def load(path: Path | str) -> Any:
    """Parse one YAML FILE by decoded text, so a BOM or encoding fault fails exactly where it always did.

    Deliberately text-mode and not `yaml.load(path)`: a bytes reader would silently accept a different encoding
    and move a decode fault out of the caller's sight (C16).
    """
    return safe_load(Path(path).read_text(encoding="utf-8"))
