"""boundary_rules.py — the LIVENESS check for config/boundary_discriminators.yaml (BUG-1660).

WHY THIS EXISTS. The boundary block is not a comment: it is a PROMPT CONTRACT. Its sentences tell the S4
classifier "the default home for a claim about X is <label>". A label that the closed menu no longer offers is
therefore not stale prose — it is an instruction to choose something the menu cannot give back, which the model
resolves either by coercing onto a neighbour (BUG-630's class) or by abstaining to `emerging` (the label that is
already the #1 domain at 12.3%). Measured 2026-11-20: the file's 10 `default_home` groups and 11 of its arrow
targets name a label space that no longer exists, and its `menu_hash` / `taxonomy_sha256` pins both disagree with
the live files.

WHY IT IS A FUNCTION AND NOT A COMMENT. Injection is gated by `stage4.boundary_inject_enabled` (false today), so
the block is inert NOW. That is precisely the shape this repository keeps finding: an un-applied lever hiding a
contract violation (BUG-1655 was the same shape one stage over). The check runs at the only place that can inject,
so the lever cannot be turned on into a dead label space, and it is exposed as a script so the gap is measurable
and budgetable before anyone decides.

The check makes NO judgement about wording. It asks one question per name: does this name exist in the taxonomy
that is live right now, either as a label value or as a declared group? Everything else in the block is free text.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

#: `(-> some label)` / `(-> a / b)` / `(-> a, inside this same group)`. A target is kept VERBATIM here and
#: resolved by `_resolves` below, because the pinned conventions inside `default_home.sentence` mix a label name
#: with a trailing remark after a comma ("software engineering, inside this same group") while a label name may
#: itself contain a comma ("computing, ai & information"). Guessing which comma is which would be a checker
#: inventing a rule — and a checker that mis-reads a name manufactures a fault (D-3273).
_ARROW = re.compile(r"\(\s*->\s*([^)]+)\)")


def _norm(name: Any) -> str:
    """Case- and whitespace-insensitive label key (the menu is matched by name, never by position)."""
    return " ".join(str(name or "").lower().split())


def named_labels(block: Mapping[str, Any]) -> dict[str, list[str]]:
    """Every name the block tells the model to choose, grouped by the site that names it, VERBATIM.

    Args:
        block: the parsed boundary file.

    Returns:
        {"default_home": [...], "arrow": [...], "pair": [...]} with every name as written, de-duplicated per site.
    """
    raw: dict[str, list[str]] = {"default_home": [], "arrow": [], "pair": []}
    for d in (block.get("default_home") or []):
        if isinstance(d, Mapping) and d.get("group"):
            raw["default_home"].append(str(d["group"]))
        raw["arrow"].extend(t.strip() for t in _ARROW.findall(str((d or {}).get("sentence") or "")) if t.strip())
    for t in (block.get("boundary_tests") or []):
        if not isinstance(t, Mapping):
            continue
        raw["arrow"].extend(x.strip() for x in _ARROW.findall(str(t.get("rule") or "")) if x.strip())
        raw["pair"].extend(s.strip() for s in str(t.get("pair") or "").split(" vs ") if s.strip())
    return {site: list(dict.fromkeys(items)) for site, items in raw.items()}


def _resolves(target: str, names: set[str]) -> bool:
    """True when the arrow target names something that exists.

    The three declared spellings, tried in this order: the whole text is a name; `<a> / <b>` where every part is a
    name; `<name>, <remark>` where the text before the first comma is a name.
    """
    t = _norm(target)
    if t in names:
        return True
    if "/" in target:
        return all(_norm(p) in names for p in target.split("/") if p.strip())
    if "," in target:
        return _norm(target.split(",", 1)[0]) in names
    return False


def live_names(menu: Mapping[str, Any], taxonomy: Mapping[str, Any] | None = None) -> set[str]:
    """The set of names that EXIST in the live taxonomy: every label value plus every declared group name.

    A `default_home` may legitimately name a GROUP rather than a leaf label (that is what "default home" means),
    so a group name counts as live when the taxonomy declares it. Both axes are included because the block does not
    distinguish them and a checker that guessed would be inventing a rule.
    """
    names: set[str] = set()
    for axis in ("disciplines", "domains", "content_types", "extraction_types"):
        for e in (menu.get(axis) or []):
            if isinstance(e, Mapping) and e.get("value"):
                names.add(_norm(e["value"]))
    for axis_groups in ((taxonomy or {}).get("groups") or {}).values():
        for g in (axis_groups or []):
            names.add(_norm(g))
    return names


def validate(
    block: Mapping[str, Any],
    *,
    live: Iterable[str],
    live_menu_hash: str,
    live_taxonomy_sha256: str,
) -> list[str]:
    """Return every reason this block may not be injected into a classifier prompt. Empty list = valid.

    Args:
        block: the parsed boundary file.
        live: names that exist in the live taxonomy (see `live_names`).
        live_menu_hash: `pipeline.closed_menu.menu_hash()` right now.
        live_taxonomy_sha256: sha256 of the live `config/taxonomy.yaml` bytes.

    Returns:
        One string per fault, prefixed by the site that carries it, so a reader can act on each line.
    """
    faults: list[str] = []
    names = {_norm(n) for n in live}
    for site, items in named_labels(block).items():
        for name in items:
            if site == "arrow":
                if not _resolves(name, names):
                    faults.append(f"{site}: {name!r} is not a live label or group of the current taxonomy")
            elif _norm(name) not in names:
                faults.append(f"{site}: {name!r} is not a live label or group of the current taxonomy")
    declared_menu = str(block.get("menu_hash") or "").strip()
    if declared_menu and declared_menu != live_menu_hash:
        faults.append(f"menu_hash: pinned {declared_menu[:12]}… but the live menu is {live_menu_hash[:12]}… "
                      f"(the rules were authored against a different menu)")
    declared_tax = str(block.get("taxonomy_sha256") or "").strip()
    if declared_tax and declared_tax != live_taxonomy_sha256:
        faults.append(f"taxonomy_sha256: pinned {declared_tax[:12]}… but config/taxonomy.yaml is "
                      f"{live_taxonomy_sha256[:12]}… (the pinned bytes no longer exist)")
    return faults


def taxonomy_sha256(path: Path) -> str:
    """sha256 of the taxonomy file BYTES — the pin's own definition, in one place."""
    return hashlib.sha256(path.read_bytes()).hexdigest()
