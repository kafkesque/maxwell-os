#!/usr/bin/env python3
"""BUG-1649 / BUG-1655 controls — EVERY S4 writer prompt must render the ONE writer contract.

WHY THIS FILE EXISTS (and why it is in tests/, not temp/):

BUG-1649 found that the agreed CRIBS writer forms were written out TWICE, in two prompt
literals, and the two had DIVERGED — the prompt that actually ran asked for an arrow form
nobody had specified. The repair collapsed the prose into ONE home
(``config/content_types.yaml#writer_style.prompt_lines``, rendered by
``pipeline.content_types.writer_style_prompt_block()``) and added a control.

That control lived in ``temp/test_writer_style_home.py`` — a GITIGNORED directory. A control
that cannot be committed is a control that cannot run in preflight, so the writer contract was
guarded by a file the repository does not hold.

BUG-1655 is what that gap cost. S4 has THREE classify prompt homes, not two:

  1. ``stage4_merged_call.MERGED_CRIBS_CLASSIFY_SYSTEM``  — live (``merged_call_enabled: true``)
  2. ``stage4_merge.CRIBS_ENRICHMENT_SYSTEM``             — fallback (merged call off)
  3. ``stage4_merged_call.BATCH_CRIBS_CLASSIFY_SYSTEM``   — the D2265 batched path

Home 3 renders NO writer block. It asks for ``"application": "string (REQUIRED)"`` with no
contract at all. That is invisible today only because ``stage4.batch_enabled: false`` makes it
dead code — i.e. the one un-applied SPEED lever is booby-trapped: flipping it would write
application/failure_mode/elaboration with no contract, at 3x speed, and ``_pre_classified``
REPLACES the merged call (``stage4_merge.py:1950``) so there is no second path to correct it.

So the controls below are shaped to fail on a FOURTH home too: any module-level ``*_SYSTEM``
prompt in the S4 classify modules that asks for ``application`` must render the block. A new
prompt cannot be added silently.

Run:  "$(sh scripts/resolve_python.sh | tail -1)" -m pytest tests/test_s4_prompt_homes.py -q
      "$(sh scripts/resolve_python.sh | tail -1)" tests/test_s4_prompt_homes.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from pipeline.content_types import writer_style_prompt_block  # noqa: E402
import pipeline.stage4_merged_call as MC  # noqa: E402
import pipeline.stage4_merge as S4  # noqa: E402

# Tokens the contract must carry. Declared here as the CONTROL's own assertion of coverage —
# the prose itself lives only in config/content_types.yaml (C12: never a second copy).
REQUIRED_TOKENS: tuple[str, ...] = (
    " because ",                 # the REASON clause (BUG-1652b: now a declared marker family)
    "failure_mode_condition",     # GATE 2 (2026-11-20): failure_mode is THREE NAMED PARTS. These are pinned as
    "failure_mode_why",           # ABSOLUTE literals, not derived from the config this file checks, so the control
    "failure_mode_instead",       # cannot lose its expectation when the declaration it audits is edited.
    "3-5 substantive sentences",
)


def _classify_prompt_homes() -> dict[str, str]:
    """Every S4 prompt that authors FB fields — the census a new home cannot escape.

    A prompt is a "writer home" iff it is a module-level string in one of the S4 classify
    modules AND it asks the model for ``application``. Enumerating by that RULE (not by a
    hardcoded list of three names) is what makes a fourth home a control failure rather than
    a silent gap — the exact defect class of BUG-1649/BUG-1655.
    """
    homes: dict[str, str] = {}
    for mod in (MC, S4):
        for name in dir(mod):
            if not name.endswith("_SYSTEM"):
                continue
            val = getattr(mod, name)
            if isinstance(val, str) and '"application"' in val:
                homes[f"{mod.__name__}.{name}"] = val
    return homes


def test_block_declares_every_required_token() -> None:
    block = writer_style_prompt_block()
    missing = [tok for tok in REQUIRED_TOKENS if tok not in block]
    assert not missing, f"the ONE writer home is missing declared token(s): {missing}"


def test_block_declares_the_two_anti_patterns() -> None:
    block = writer_style_prompt_block()
    assert "bare noun phrase" in block
    assert "does not apply" in block


def test_live_prompt_renders_the_block() -> None:
    """The writer that actually runs (merged_call_enabled: true) must render the one home."""
    assert writer_style_prompt_block() in MC.MERGED_CRIBS_CLASSIFY_SYSTEM


def test_fallback_prompt_states_the_same_requirements() -> None:
    """Parity of TOKENS, not of prose: the fallback may phrase it its own way but cannot omit it."""
    block = writer_style_prompt_block()
    missing = [
        tok for tok in (" because ", "failure_mode_condition", "failure_mode_instead")
        if tok not in S4.CRIBS_ENRICHMENT_SYSTEM and tok not in block
    ]
    assert not missing, f"fallback prompt lost token(s): {missing}"


def test_batch_prompt_renders_the_block() -> None:
    """BUG-1655 RED: the D2265 batched path is a writer home and rendered NO contract.

    It is dead only while ``stage4.batch_enabled: false``. The moment the 3x speed lever is
    flipped it becomes the writer for every pre-classified cluster, and ``_pre_classified``
    replaces the merged call — so an unstyled batch prompt is not a cosmetic gap, it is the
    writer contract silently reverting at scale.
    """
    assert writer_style_prompt_block() in MC.BATCH_CRIBS_CLASSIFY_SYSTEM


def test_every_writer_home_renders_the_block() -> None:
    """The generalising control: a FOURTH prompt home cannot be added without failing this."""
    block = writer_style_prompt_block()
    homes = _classify_prompt_homes()
    assert len(homes) >= 3, f"prompt-home census found only {len(homes)}: {sorted(homes)}"
    offenders = sorted(name for name, text in homes.items() if block not in text)
    assert not offenders, (
        "S4 writer prompt home(s) do NOT render the agreed writer contract "
        f"(BUG-1649/BUG-1655): {offenders}"
    )


def test_no_arrow_form_in_any_writer_home() -> None:
    """MUTANT: the un-agreed arrow form BUG-1649 removed must not survive in any home."""
    offenders = sorted(
        name for name, text in _classify_prompt_homes().items() if "→ do" in text
    )
    assert not offenders, f"arrow form reintroduced in: {offenders}"


def test_batch_prompt_forbids_keyword_copying_into_jargon() -> None:
    """jargon-parity: the merged prompt bans keyword→jargon copying twice; the batch one did not."""
    assert "keywords into jargon" in MC.BATCH_CRIBS_CLASSIFY_SYSTEM


def test_empty_config_refuses_instead_of_un_constraining() -> None:
    """MUTANT: the block is DERIVED, never a fallback — an empty home refuses (C16)."""
    import pipeline.content_types as CT

    saved = CT._CT
    try:
        CT._CT = {"writer_style": {"prompt_lines": []}}
        with pytest.raises(RuntimeError):
            CT.writer_style_prompt_block()
    finally:
        CT._CT = saved

# ── BUG-1658: the jargon key must be MANDATORY on the batched path ────────────
# Measured 2026-11-20 on the same population in one sitting: the batched prompt
# yielded `jargon` on 0/23 rows while the merged prompt yielded 24/25. Nothing in the
# write path differs (stage4_merge.py:1954 copies jargon on both paths), so the cause
# is the prompt's own blanket licence ("OMIT this key entirely if no specialized
# terms exist"), which a 4-FB batch answers by taking the cheapest route and dropping
# the key. The repair keeps the anti-fabrication intent and removes the licence: the
# KEY is mandatory, the VALUE may be {}. These controls are BATCH-PATH ONLY and the
# asymmetry with the merged prompt is deliberate and measured — the merged prompt is
# left unchanged because it already yields 24/25 and changing a working path needs its
# own measurement. The divergence is therefore DECLARED, not drift.
def test_batch_prompt_requires_the_jargon_key() -> None:
    assert "ALWAYS return the `jargon` object" in MC.BATCH_CRIBS_CLASSIFY_SYSTEM


def test_batch_prompt_carries_no_blanket_jargon_omit_licence() -> None:
    assert "OMIT this key entirely" not in MC.BATCH_CRIBS_CLASSIFY_SYSTEM


def _main() -> int:
    """Standalone runner (same controls, no pytest dependency) for a pre-commit eyeball."""
    fails: list[str] = []
    for name, fn in sorted(globals().items()):
        if not name.startswith("test_") or not callable(fn):
            continue
        try:
            fn()
            print(f"  ✅ {name}")
        except AssertionError as exc:
            print(f"  ❌ {name}: {exc}")
            fails.append(name)
        except Exception as exc:  # noqa: BLE001 — a control that ERRORS is a control that failed
            print(f"  ❌ {name}: {type(exc).__name__}: {exc}")
            fails.append(name)
    total = sum(1 for n, f in globals().items() if n.startswith("test_") and callable(f))
    print()
    if fails:
        print(f"❌ test_s4_prompt_homes: {len(fails)}/{total} control(s) FAILED")
        return 1
    print(f"✅ test_s4_prompt_homes: {total}/{total} controls held")
    return 0


if __name__ == "__main__":
    raise SystemExit(_main())
