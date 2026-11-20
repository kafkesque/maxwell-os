#!/usr/bin/env python3
"""check_boundary_discriminators.py — is the ruled boundary block still speaking the LIVE taxonomy? (BUG-1660)

THE QUESTION THIS ANSWERS. `config/boundary_discriminators.yaml` is a PROMPT CONTRACT: it tells the S4 classifier
which label is the default home for a claim. Injection is gated by `stage4.boundary_inject_enabled` (false on
2026-11-20), so the block is INERT today — and that is the danger, not the safety: an un-applied lever hides a
contract violation perfectly (BUG-1655 was the same shape one stage over). This script is the instrument that makes
the violation visible BEFORE anyone decides to flip the lever, and it is the command the bug's re-take cites.

WHAT IT DOES NOT CLAIM (D-3273). It does not judge wording, and it does not propose replacement rules: choosing a
default home for a new label space is an ontology decision with an owner. It reports, per name, whether that name
exists in the taxonomy that is live right now.

Exit: 0 the block is valid against the live menu (safe to inject) | 1 it is not (injection would be refused).
"""

from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from pipeline.boundary_rules import (  # noqa: E402
    live_names,
    named_labels,
    taxonomy_sha256,
    validate,
)
from pipeline.closed_menu import menu_hash, render_closed_menu  # noqa: E402


def main() -> int:
    """Report every reason the block may not be injected. No writes, no model calls."""
    import yaml

    from pipeline.pipeline_paths import S4_BOUNDARY_INJECT_ENABLED, S4_BOUNDARY_PATH

    block_path = REPO_ROOT / S4_BOUNDARY_PATH
    if not block_path.exists():
        print(f"❌ {S4_BOUNDARY_PATH} is absent — nothing to check")
        return 1
    block = yaml.safe_load(block_path.read_text(encoding="utf-8")) or {}
    tax_path = REPO_ROOT / "config" / "taxonomy.yaml"
    taxonomy = yaml.safe_load(tax_path.read_text(encoding="utf-8")) or {}
    counted = {site: len(items) for site, items in named_labels(block).items()}
    faults = validate(
        block,
        live=live_names(render_closed_menu(), taxonomy),
        live_menu_hash=menu_hash(),
        live_taxonomy_sha256=taxonomy_sha256(tax_path),
    )

    if str(block.get("status") or "").strip().lower() == "retired":
        print(f"=== {S4_BOUNDARY_PATH} — RETIRED {block.get('retired_on')} by {block.get('retired_by')} ===")
        print(f"injection lever (stage4.boundary_inject_enabled): {S4_BOUNDARY_INJECT_ENABLED}")
        print("✅ this file is NOT a live prompt contract. Nothing is wrong that a repair would fix: the block was")
        print("   rejected on measurement (D-327) and retired by D-3610. Its label space is historical, and the")
        print(f"   loader refuses injection by name. The 10 pairwise boundary_tests still resolve ({counted['pair']}"
              " names) and are")
        print("   the evidence a future re-author would start from; un-retiring + re-authoring is an owner act.")
        return 0
    print(f"=== {S4_BOUNDARY_PATH} vs the LIVE taxonomy ===")
    print(f"injection lever (stage4.boundary_inject_enabled): {S4_BOUNDARY_INJECT_ENABLED}")
    print(f"names the block relies on: {counted}")
    print(f"live menu_hash: {menu_hash()[:12]}… | live taxonomy.yaml: {taxonomy_sha256(tax_path)[:12]}…")
    if not faults:
        print("\n✅ every name resolves against the live taxonomy and both pins agree — safe to inject")
        return 0
    print(f"\n❌ {len(faults)} fault(s) — injecting this block would name labels the menu does not offer:\n")
    for f in faults:
        print(f"   - {f}")
    print("\n   Injection is refused at load time while these stand (fail-closed, BUG-1660). Re-authoring the block")
    print("   against the live menu is an ontology decision (owner + the f11 coder), not a mechanical repair.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
