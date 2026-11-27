#!/usr/bin/env python3
"""T-475 gate (D-3647 stage 0): the S4 depth rubric AND the S5 depth-NLI hypotheses
derive from ``config/depth_classes.yaml`` — no hardcoded physicist-chef-poet prose.

The defect this gate closes is the BUG-1465 self-consistent-blindness shape: two renderings
of one fact. Before T-475, the S4 prompt hardcoded its own "physicist-chef-poet" depth prose
while the level DEFINITIONS already lived in ``config/depth_classes.yaml``. The prompt could
therefore disagree with the verifier on what a level MEANS. After T-475, ``pipeline/depth_rubric.py``
is the single rendering authority and both the S4 rubric and the S5 NLI hypotheses come from it.

Fail-closed checks (C16):
1. ``depth_rubric.load_depth_classes()`` returns exactly the 4 classes in config (ids 1-4, unique labels).
2. ``depth_rubric.depth_nli_hypotheses()`` is a byte-equal mirror of config labels -> definitions,
   so the T-477 verifier can never drift from the prompt.
3. Every rendered S4 depth block carries the config definitions verbatim (the universal definition
   ``"holds in every field tried"`` is the canary) and leaks no ``__DEPTH_`` placeholder token.
4. Neither stage4 file still hardcodes the old depth prose: the physicist/chef/cooking/poet
   example words and the ``- depth: ontological scope`` header must be gone.
"""
from __future__ import annotations

import sys
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[1]
CFG = REPO / "config" / "depth_classes.yaml"
RUBRIC = REPO / "pipeline" / "depth_rubric.py"
STAGE4_CALL = REPO / "pipeline" / "stage4_merged_call.py"
STAGE4_MERGE = REPO / "pipeline" / "stage4_merge.py"

# The old hardcoded depth block used these example domains to illustrate the four levels.
# They must be GONE from the stage4 files (the closed DISCIPLINE menu lives in closed_menu.py,
# not here, so any occurrence in these two files is a residual hardcoded depth rendering).
_OLD_DEPTH_EXAMPLE_WORDS = ("physicist", "chef", "cooking", "poet", "poetry")
_OLD_DEPTH_HEADER = "- depth: ontological scope"
_PLACEHOLDERS = ("__DEPTH_RUBRIC__", "__DEPTH_ONTOLOGY__", "__DEPTH_LEVELS__")
_UNIVERSAL_CANARY = "holds in every field tried"


def main() -> int:
    """Run the fail-closed config-first checks and return a process exit code."""
    bad: list[str] = []

    # 1. Config parses and holds exactly the 4 closed classes.
    cfg = yaml.safe_load(CFG.read_text(encoding="utf-8"))
    classes = cfg.get("classes") or []
    ids = [c["id"] for c in classes]
    labels = [c["label"] for c in classes]
    if ids != [1, 2, 3, 4]:
        bad.append(f"depth_classes.yaml ids must be exactly [1,2,3,4], got {ids}")
    if len(set(labels)) != 4:
        bad.append(f"depth_classes.yaml must hold 4 unique labels, got {labels}")

    # Import the single rendering authority and re-derive from config.
    sys.path.insert(0, str(REPO))
    from pipeline.depth_rubric import (  # noqa: PLC0415 — import after path setup
        depth_level_lines,
        depth_nli_hypotheses,
        render_depth_ladder,
        render_depth_ontology_block,
        render_depth_prompt_rubric,
    )

    # 2. NLI hypotheses are a byte-equal mirror of config (no independent copy).
    hyps = depth_nli_hypotheses()
    expected = {c["label"]: c["definition"] for c in classes}
    if hyps != expected:
        bad.append(f"depth_nli_hypotheses() drifted from config: {hyps} != {expected}")
    if set(hyps) != set(labels):
        bad.append(f"depth_nli_hypotheses() labels {set(hyps)} != config labels {set(labels)}")

    # The 4 level lines are config verbatim (label = definition).
    level_lines = depth_level_lines()
    if level_lines != [f"{c['label']} = {c['definition']}" for c in classes]:
        bad.append("depth_level_lines() is not config verbatim")

    # 3. Every rendered block carries the config definitions and leaks no placeholder.
    rendered = {
        "render_depth_prompt_rubric": render_depth_prompt_rubric(),
        "render_depth_ontology_block": render_depth_ontology_block(),
        "render_depth_ladder": render_depth_ladder(),
    }
    for name, text in rendered.items():
        for ph in _PLACEHOLDERS:
            if ph in text:
                bad.append(f"{name} leaked placeholder {ph!r}")
        if _UNIVERSAL_CANARY not in text:
            bad.append(f"{name} missing the config universal definition {_UNIVERSAL_CANARY!r}")

    # The full S4 prompts (imported) must also be clean. This is the end-to-end proof.
    from pipeline.stage4_merge import CLASSIFY_SYSTEM_PROMPT  # noqa: PLC0415
    from pipeline.stage4_merged_call import (  # noqa: PLC0415
        BATCH_CRIBS_CLASSIFY_SYSTEM,
        DEPTH_BATCH_SYSTEM,
        DEPTH_FOCUSED_PROMPT,
        MERGED_CRIBS_CLASSIFY_SYSTEM,
    )

    prompt_names = {
        "MERGED_CRIBS_CLASSIFY_SYSTEM": MERGED_CRIBS_CLASSIFY_SYSTEM,
        "DEPTH_FOCUSED_PROMPT": DEPTH_FOCUSED_PROMPT,
        "DEPTH_BATCH_SYSTEM": DEPTH_BATCH_SYSTEM,
        "BATCH_CRIBS_CLASSIFY_SYSTEM": BATCH_CRIBS_CLASSIFY_SYSTEM,
        "CLASSIFY_SYSTEM_PROMPT": CLASSIFY_SYSTEM_PROMPT,
    }
    for name, prompt in prompt_names.items():
        for ph in _PLACEHOLDERS:
            if ph in prompt:
                bad.append(f"{name} still carries an unreplaced {ph!r} placeholder")
        if _UNIVERSAL_CANARY not in prompt:
            bad.append(f"{name} does not render the config universal definition")
        if _OLD_DEPTH_HEADER in prompt:
            bad.append(f"{name} still hardcodes the old {_OLD_DEPTH_HEADER!r} header")

    # 4. Source-level check: no residual hardcoded depth prose in the stage4 files.
    for path in (STAGE4_CALL, STAGE4_MERGE):
        src = path.read_text(encoding="utf-8")
        lowered = src.lower()
        for word in _OLD_DEPTH_EXAMPLE_WORDS:
            if word in lowered:
                bad.append(f"{path.name} still contains hardcoded depth example word {word!r}")
        if _OLD_DEPTH_HEADER in src:
            bad.append(f"{path.name} still contains the hardcoded {_OLD_DEPTH_HEADER!r} header")

    if bad:
        print("FAIL depth config-first (D-3647/T-475):")
        for b in bad:
            print("  -", b)
        return 1
    print(
        "ok depth config-first: rubric + NLI hypotheses derive from config/depth_classes.yaml, "
        "5/5 prompts render config definitions with no placeholder leaks or hardcoded depth prose"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
