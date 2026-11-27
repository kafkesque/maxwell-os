"""Config-first depth rubric renderer (D-3647 / T-475).

Single source of truth for the depth axis is ``config/depth_classes.yaml``. Both the S4
ordinal prompt rubric AND the S5 depth-NLI hypotheses derive from THIS module, so the prompt
that SELECTS a level and the verifier that CONFIRMS it cannot disagree on what a level means
(the BUG-1465 self-consistent-blindness shape: "two renderings of one fact").

This module loads no model and performs no I/O beyond reading the config once (cached).
temp=0, and the depth axis obeys generator != verifier != signal (D-3647 clause 1).
"""
from __future__ import annotations

import functools
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[1]
DEPTH_CONFIG = REPO / "config" / "depth_classes.yaml"

# Operational bias policy (D2483/D2364), NOT level definitions. These two lines are what
# ``_apply_depth_prompt_variant`` strips in the v3_contrastive branch, so they must remain
# byte-stable here — the level DEFINITIONS are the fact being de-duplicated, not this guidance.
_DEPTH_GUIDANCE = (
    'DEFAULT to "domain" unless the mechanism clearly transcends a single discipline.\n'
    'DO NOT over-assign "universal" or "cross-domain" — most principles are domain-bound.'
)


@functools.lru_cache(maxsize=1)
def load_depth_classes() -> dict:
    """Load ``config/depth_classes.yaml`` (cached). Fail-closed on any parse error (C16)."""
    try:
        cfg = yaml.safe_load(DEPTH_CONFIG.read_text(encoding="utf-8"))
    except Exception as e:  # noqa: BLE001 — C16: never silently degrade
        raise RuntimeError(f"depth_classes.yaml unreadable: {e}") from e
    if not isinstance(cfg, dict) or not cfg.get("classes"):
        raise RuntimeError("depth_classes.yaml is empty or lacks 'classes'")
    return cfg


def _classes() -> list[dict]:
    """Return the class list ordered by ordinal id (1..4 = broad -> narrow)."""
    return sorted(load_depth_classes()["classes"], key=lambda c: c["id"])


def depth_level_lines() -> list[str]:
    """Return the 4 level lines as ``label = definition`` (config verbatim)."""
    return [f"{c['label']} = {c['definition']}" for c in _classes()]


def depth_nli_hypotheses() -> dict[str, str]:
    """Return ``{label: definition}`` for the S5 depth-NLI verifier (T-477).

    A mirror of config, never a copy: T-477 builds its entailment hypotheses from these
    exact strings, so a config edit propagates to the verifier with no code change.
    """
    return {c["label"]: c["definition"] for c in _classes()}


def render_depth_ladder(indent: str = "  ") -> str:
    """Render the 4 levels as an indented ordinal ladder (``label = definition``).

    For prompts that already carry their own header (e.g. ``stage4_merge.CLASSIFY_SYSTEM_PROMPT``),
    where the renderer supplies only the level lines and the prompt owns the surrounding prose.
    """
    return "\n".join(indent + ln for ln in depth_level_lines())


def render_depth_ontology_block() -> str:
    """Render the ``ONTOLOGY:`` block (4 level lines) for the focused/batch depth prompts.

    Kept separate from :func:`render_depth_prompt_rubric` because the focused/batch prompts
    retain their own bias lines (which ``_apply_depth_prompt_variant`` strips) and answer line.
    """
    lines = ["ONTOLOGY:"]
    lines.extend("- " + ln for ln in depth_level_lines())
    return "\n".join(lines)


def render_depth_prompt_rubric() -> str:
    """Render the full ordinal depth rubric for the merged S4 prompt (D-3647 clause 2)."""
    cfg = load_depth_classes()
    lines = [
        "- depth: "
        + cfg.get("what_it_measures", "epistemic SCOPE, never subject matter")
        + " on a CLOSED ordinal ladder.",
        "  Scope test: " + cfg.get("scope_test", ""),
    ]
    lines.extend("  " + ln for ln in depth_level_lines())
    band = cfg.get("soft_band", {})
    if band:
        band_txt = ", ".join(f"{k} {v}" for k, v in band.items())
        lines.append(f"  Soft band (informs, never decides): {band_txt}.")
    lines.append(_DEPTH_GUIDANCE)
    return "\n".join(lines)
