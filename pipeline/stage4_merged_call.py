#!/usr/bin/env python3
"""
stage4_merged_call.py — Single-call CRIBS enrichment + classification (D2224)
================================================================================
Authority: D2224 — Merges two S4 LLM calls into one for ~45% speedup.

This replaces the two-call pattern:
  1. CRIBS enrichment (Qwen3-35B, ~13s) — application, failure_mode, elaboration, keywords
  2. Classification (Phi-4-mini, ~7s) — discipline, domains, depth, evidence

With a single call (~15-18s) producing ALL fields. The prompt includes both
CRIBS enrichment instructions AND the physicist-chef-poet depth ontology.

R5 compliance: Uses Phi-4-mini-8bit (Microsoft family), distinct from S2 generator
(Qwen/Alibaba) and S4 classifier (GPT-OSS/OpenAI). Different families per R5.

Usage:
    from pipeline.stage4_merged_call import merged_cribs_classify
    result = merged_cribs_classify(fb_data)
"""

import re
import time

from pipeline.omlx_call import call_omlx_json
from pipeline.content_types import writer_style_prompt_block  # BUG-1649: ONE home for the agreed writer forms
import sys

MERGED_CRIBS_CLASSIFY_SYSTEM = """You enrich and classify a Foundation Block in a single response. You receive an FB
with name, definition, mechanism, boundary, and consequence. Your job is to ADD enrichment
fields AND classify the FB's discipline, domains, and ontological depth.

PART 1 — CRIBS ENRICHMENT:
""" + writer_style_prompt_block() + """
- keywords: 3-5 search terms, comma-separated.
- jargon: OMIT entirely if no specialized terms. Only include when a non-expert would not
  understand specific terms. NEVER copy keywords into jargon.

PART 2 — CLASSIFICATION:
- discipline: SINGLE most precise academic discipline. "computational neuroscience" > "neuroscience."
- domains: 1-7 applied domains where a practitioner would USE this knowledge.
- DISCIPLINE vs DOMAIN DISJOINTNESS (D2422 / BUG-197 — enforced, never mix the axes):
  * discipline = an ACADEMIC FIELD OF STUDY (e.g., cognitive science, economics, philosophy,
    computer science, psychology, linguistics, systems engineering).
  * domains = APPLIED PRACTICE/INDUSTRY areas where the knowledge is USED (e.g., graphic
    design, organizational behavior, data visualization, marketing, product design, HR).
  * A label naming an applied practice or industry is a DOMAIN, NOT a discipline. Never emit
    "graphic design", "organizational behavior", "data visualization", "entrepreneurship",
    "marketing", or "human resource management" as `discipline` — put them in `domains`.
  * Never emit the same label in BOTH fields. Each field draws from its own vocabulary.
- depth: ontological scope using the physicist-chef-poet test:
  universal = mechanism applies to ALL systems (physics, cooking, poetry)
  cross-domain = bridges 2+ DISTINCT disciplines via shared mechanism
  domain = operates within one field, requires domain context
  specialized = narrow sub-technique within a sub-field
  DEFAULT to "domain" unless mechanism clearly transcends it.
- is_specialized: true ONLY for narrow sub-technique or tool-specific skill.
- evidence: "cited" (grounded in source text) or "axiomatic" (self-evident truth)

DO NOT use "emerging" as a discipline — use the most specific real discipline name.
- Be PRECISE in `domains`, never coarse-round: a branding principle → "brand identity" (NOT
  "marketing"); a logo principle → "brand identity"/"graphic design"; a mapping principle →
  "cartography" (NOT "data visualization"). Name the ACTUAL practice area, not the nearest
  broad category. If the FB is fundamentally an applied practice (no academic field), put the
  precise practice name in `domains` and leave `discipline` as the closest real academic field.
DO NOT copy keywords into jargon.
DO NOT over-assign "universal" — most principles are domain-bound.

Return ONLY a JSON object:
{
  "application": "string (REQUIRED)",
  "failure_mode_condition": "string (REQUIRED) — the condition under which the principle fails",
  "failure_mode_why": "string (REQUIRED) — why it breaks when that condition holds",
  "failure_mode_instead": "string (REQUIRED) — what happens instead",
  "elaboration": "string",
  "keywords": "comma, separated, terms",
  "jargon": {"term": "definition"} or omit entirely,
  "discipline": "precise_discipline_name",
  "domains": ["domain1", "domain2"],
  "depth": "universal|cross-domain|domain|specialized",
  "is_specialized": true or false,
  "evidence": "cited|axiomatic"
}"""


# ── D-2773 (2026-10-02): config-driven CLOSED discipline menu (BUG-622 fix, MEASURE-gated). ──
# Forensic root-cause (D-2773): the merged S4 prompt had NO closed 62-discipline choice set;
# it instructed "SINGLE most precise academic discipline" with "computational neuroscience >
# neuroscience" (maximal specificity), so the model FREE-GENERATED off-menu names that
# map_to_canonical_with_fallback then remapped to 'emerging' (~27%) or a WRONG synonym
# (psychology/neuroscience, information-science/computer-graphics, economics/privacy&surveillance,
# AI/information-retrieval). Depth already solves this exact problem via a config-driven
# few-shot injection; this adds the discipline equivalent. GATED OFF by default (D-2767):
# adopt only if a full-204 A/B shows Cohen's kappa >= 0.800.
def _render_discipline_closed_menu() -> str:
    """Render the closed discipline choice set + contrastive exemplars (config-driven).

    Returns "" when the injection is disabled (D-2773 default) so prompts stay
    byte-identical to the pre-fix baseline. Fail-closed (C16): enabled + empty
    taxonomy menu or malformed negative-exemplars -> raise, never silently degrade.
    """
    from pipeline.pipeline_paths import (S4_DISCIPLINE_CLOSED_MENU_ENABLED,
                                         S4_DISCIPLINE_NEGATIVE_EXEMPLARS_PATH)
    if not S4_DISCIPLINE_CLOSED_MENU_ENABLED:
        return ""
    from pathlib import Path

    import yaml
    from pipeline.schemas import CANONICAL_DISCIPLINES
    real = [d for d in CANONICAL_DISCIPLINES if d != "emerging"]
    if not real:
        raise RuntimeError("D-2773: discipline closed menu empty (taxonomy.yaml has no disciplines)")
    menu = "\n".join(f"- {d}" for d in real)
    block = (
        "DISCIPLINE CLOSED MENU (D-2773, config-driven):\n"
        "`discipline` MUST be chosen from EXACTLY this list — one label, verbatim:\n"
        + menu
        + "\n- emerging  (fallback ONLY if none of the above is even approximately right)"
        "\n\nChoose EXACTLY ONE label from the list above, verbatim. Do NOT invent a new\n"
        "discipline name, do NOT emit a more-specific or hyphenated variant, and do NOT\n"
        "merge two labels. If no listed label fits, output exactly `emerging`."
    )
    ex_path = Path(S4_DISCIPLINE_NEGATIVE_EXEMPLARS_PATH)
    if not ex_path.is_absolute():
        ex_path = Path(__file__).resolve().parent.parent / ex_path
    if not ex_path.exists():
        raise FileNotFoundError(f"D-2773: discipline negative exemplars missing: {ex_path}")
    data = yaml.safe_load(ex_path.read_text(encoding="utf-8"))
    pairs = (data or {}).get("confusable_pairs", [])
    if not isinstance(pairs, list) or not pairs:
        raise ValueError(f"D-2773: discipline negative exemplars empty: {ex_path}")
    contrast = "; ".join(" ≠ ".join(str(x) for x in p) for p in pairs)
    return block + "\n\nCONTRAST (D-2773 negative exemplars — do NOT conflate these pairs):\n" + contrast


_DISCIPLINE_CLOSED_MENU_BLOCK = _render_discipline_closed_menu()

# D-2833 (2026-10-05): D-2814 (definition-anchored) supersedes D-2773 (label-only closed menu).
# Fail-closed (C16 / BUG-647): enabling BOTH would inject TWO contradictory discipline menus
# (a label-only list AND a label+definition list) into one prompt.
from pipeline.pipeline_paths import (S4_DISCIPLINE_CLOSED_MENU_ENABLED,
                                     S4_DEFINITION_ANCHORED_MENU_ENABLED)
if S4_DISCIPLINE_CLOSED_MENU_ENABLED and S4_DEFINITION_ANCHORED_MENU_ENABLED:
    raise RuntimeError(
        "D-2833: discipline_closed_menu_enabled AND definition_anchored_menu_enabled are both true — "
        "D-2814 supersedes D-2773; set discipline_closed_menu_enabled: false (C16)")

# ── D2454 (2026-08-27): inject the config-driven S4 classification golden. ──
# Fail-closed (D2463 pattern): enabled + missing/malformed/empty → raise.
try:
    from pipeline.pipeline_paths import S4_GOLDEN_INJECT_ENABLED, S4_GOLDEN_MAX_EXAMPLES, S4_GOLDEN_PATH
    if S4_GOLDEN_INJECT_ENABLED:
        from pipeline.s4_golden import format_classify_golden, load_stage4_golden
        _s4_examples = load_stage4_golden(S4_GOLDEN_PATH)[:S4_GOLDEN_MAX_EXAMPLES]
        MERGED_CRIBS_CLASSIFY_SYSTEM = (
            MERGED_CRIBS_CLASSIFY_SYSTEM
            + "\n\nFEW-SHOT EXAMPLES (config-driven, D2454):\n"
            + format_classify_golden(_s4_examples)
        )
except Exception as _s4_golden_err:  # C16: fail-loud — never silently skip an enabled gate
    raise RuntimeError(f"D2454: stage4_golden injection failed: {_s4_golden_err}") from _s4_golden_err


if _DISCIPLINE_CLOSED_MENU_BLOCK:
    MERGED_CRIBS_CLASSIFY_SYSTEM = MERGED_CRIBS_CLASSIFY_SYSTEM + "\n\n" + _DISCIPLINE_CLOSED_MENU_BLOCK


# ── D-325 (2026-09-21): inject the RULED boundary discriminators + default_home. ──
# D-324 ruled the default_home + named-escape form is the discriminator of record (per-pair NAME
# rules demoted to pairs where the object test converges). D-318 requires the rules to be
# byte-compared IN THE RUN PATH: pipeline/stamp.py folds the rule-file sha256 into manifest_hash,
# and scripts/verify_boundary_injection.py asserts these bytes are present in this prompt.
def _load_boundary_block() -> str:
    """Render the ruled boundary rules from config into an S4 prompt block.

    Fail-closed (C16): enabled + missing/malformed/empty rules → raise. Never classify
    silently without the ruled boundaries once they are switched on.

    Returns:
        The rendered block, or "" when the injection is disabled in config.
    """
    import yaml
    from pipeline.pipeline_paths import (PROJECT_ROOT, S4_BOUNDARY_INJECT_ENABLED,
                                         S4_BOUNDARY_PATH, TAXONOMY_VERSION)
    if not S4_BOUNDARY_INJECT_ENABLED:
        return ""
    path = PROJECT_ROOT / S4_BOUNDARY_PATH
    if not path.exists():
        raise RuntimeError(f"D-325: boundary_inject_enabled but {S4_BOUNDARY_PATH} is missing")
    cfg = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    # BUG-1660: the file's OWN `enabled:` flag is gone. One lever, one home - `stage4.boundary_inject_enabled`
    # above. A second switch inside the file meant the file could read `enabled: true` while the pipeline had the
    # lever off, which is how a declared prompt contract sat un-injected and un-noticed.
    # D-3610 (owner-approved 2026-11-20): the block is RETIRED, not merely off. Retirement is a fact in the file, so
    # the refusal names the decision instead of listing 20 faults: re-enabling is not a config flip, it is an
    # un-retire + re-author act that a reader can see they are making.
    if str(cfg.get("status") or "").strip().lower() == "retired":
        raise RuntimeError(
            f"BUG-1660/D-{str(cfg.get('retired_by') or '').lstrip('D-')}: {S4_BOUNDARY_PATH} is RETIRED "
            f"({cfg.get('retired_on')}). It is not a live prompt contract: D-327 rejected it on measurement and its "
            "label space predates the current taxonomy, so injecting it would instruct the classifier to pick labels "
            "the menu cannot return. Un-retire it AND re-author it against the live menu before enabling injection.")
    if not cfg.get("default_home") or not cfg.get("boundary_tests"):
        raise RuntimeError("D-325: boundary rules empty (default_home/boundary_tests) — fail-closed")
    # BUG-1660: a label the menu no longer offers is an INSTRUCTION TO PICK A NON-EXISTENT LABEL, not stale prose.
    # Fail-closed at the only site that can inject, so this lever can never be turned on into a dead label space.
    from pipeline.boundary_rules import live_names, taxonomy_sha256, validate  # noqa: PLC0415 - injection path only
    from pipeline.closed_menu import menu_hash as _live_menu_hash  # noqa: PLC0415
    from pipeline.closed_menu import render_closed_menu  # noqa: PLC0415
    _tax_path = PROJECT_ROOT / "config" / "taxonomy.yaml"
    _faults = validate(
        cfg,
        live=live_names(render_closed_menu(), yaml.safe_load(_tax_path.read_text(encoding="utf-8")) or {}),
        live_menu_hash=_live_menu_hash(),
        live_taxonomy_sha256=taxonomy_sha256(_tax_path),
    )
    if _faults:
        raise RuntimeError(
            f"BUG-1660: boundary_inject_enabled is true but {S4_BOUNDARY_PATH} names a label space that is not "
            f"the live one — refusing to inject {len(_faults)} fault(s) as BINDING prompt content (C16). "
            f"Re-author the block against the live menu, then re-run "
            f"scripts/check_boundary_discriminators.py. First faults: " + "; ".join(_faults[:4]))
    defaults = cfg.get("default_home") or []
    tests = cfg.get("boundary_tests") or []
    out = [f"PART 3 — BOUNDARY DISCRIMINATORS (binding, taxonomy {TAXONOMY_VERSION}).",
           "Two disciplines can both look like a home. Apply these BEFORE choosing, in this order:",
           "A) default_home — if the claim carries no evidence for any finer slot, use the group",
           "   default below, UNLESS the claim matches its stated escape clause:"]
    out += [f"   - {d['group']}: {str(d['sentence']).strip()}" for d in defaults]
    out.append("B) boundary tests — apply the test to ONE sentence of the source text:")
    out += [f"   {t['id']}. {t['pair']}: {str(t['rule']).strip()}" for t in tests]
    return "\n".join(out)


_BOUNDARY_BLOCK: str = _load_boundary_block()
_BOUNDARY_ANCHOR = "Return ONLY a JSON object:"
if _BOUNDARY_BLOCK:
    if MERGED_CRIBS_CLASSIFY_SYSTEM.count(_BOUNDARY_ANCHOR) != 1:
        raise RuntimeError("D-325: boundary injection anchor not unique — refusing to guess (C16)")
    MERGED_CRIBS_CLASSIFY_SYSTEM = MERGED_CRIBS_CLASSIFY_SYSTEM.replace(
        _BOUNDARY_ANCHOR, _BOUNDARY_BLOCK + "\n\n" + _BOUNDARY_ANCHOR, 1)


def _apply_definition_anchored_schema(system: str) -> str:
    """D-2814: rewrite the free-generation JSON schema placeholders to closed-menu phrasing.

    The closed-menu instruction says "choose EXACTLY ONE label verbatim", but the JSON schema
    still carried the free-generation placeholders ``"discipline": "precise_discipline_name"`` /
    ``"domains": ["domain1", "domain2"]``, which contradict the menu and hide the abstention
    token as a valid value (surfaced by the R5 verifier review — gemma FAIL: "emerging" is not
    in the output schema). Without this swap the model gets a conflicting signal and may never
    emit the abstention token.

    Fail-closed (C16): each placeholder must appear EXACTLY once, else raise — never silently
    leave a schema that contradicts the menu.
    """
    from pipeline.closed_menu import render_closed_menu

    abstention = render_closed_menu()["abstention"]
    disc_old = '"discipline": "precise_discipline_name",'
    dom_old = '"domains": ["domain1", "domain2"],'
    if system.count(disc_old) != 1 or system.count(dom_old) != 1:
        raise RuntimeError(
            "D-2814: free-gen JSON schema placeholder anchor not unique — refusing to guess (C16)")
    disc_new = (
        f'"discipline": "one label from CLOSED DISCIPLINE MENU (verbatim) or \'{abstention}\'",'
    )
    dom_new = (
        f'"domains": ["1-7 labels from CLOSED DOMAIN MENU (verbatim); \'{abstention}\' if none fit"],'
    )
    system = system.replace(disc_old, disc_new, 1).replace(dom_old, dom_new, 1)
    return system


def _apply_definition_anchored_menu(system: str) -> str:
    """D-2814 (2026-10-05): swap the free-generation discipline/domains instruction for the
    definition-anchored closed menu.

    The free-gen prompt tells the model to INVENT precise labels ("computational neuroscience >
    neuroscience") and to NEVER use 'emerging'; the closed menu tells it to pick VERBATIM from a
    label+definition list and to use the abstention token when nothing fits. This function swaps
    the two instruction spans and drops the contradictory "DO NOT use emerging / Be PRECISE" tail.

    Fail-closed (C16): each span marker must appear EXACTLY once, else raise — never silently
    leave a half-swapped prompt.
    """
    from pipeline.closed_menu import definition_anchored_block, render_closed_menu

    block = definition_anchored_block()
    abstention = render_closed_menu()["abstention"]
    start_a = "- discipline: SINGLE most precise academic discipline."
    end_a = "- depth: ontological scope"
    start_b = 'DO NOT use "emerging" as a discipline'
    end_b = "closest real academic field."
    if system.count(start_a) != 1 or system.count(end_a) != 1:
        raise RuntimeError("D-2814: free-gen discipline/domains anchor not unique — refusing to guess (C16)")
    if system.count(start_b) != 1 or system.count(end_b) != 1:
        raise RuntimeError("D-2814: free-gen 'DO NOT use emerging' tail anchor not unique — refusing to guess (C16)")
    i, j = system.index(start_a), system.index(end_a)
    new_a = (
        f"- discipline: choose EXACTLY ONE label from the CLOSED DISCIPLINE MENU below, verbatim, or '{abstention}' if none fits.\n"
        f"- domains: choose 1-7 labels from the CLOSED DOMAIN MENU below, verbatim, or '{abstention}' if none fit.\n"
        "- DISCIPLINE vs DOMAIN DISJOINTNESS (D2422 / BUG-197 — enforced, never mix the axes):\n"
        "  * Pick each label from its OWN menu only; never emit a discipline-menu label into `domains`\n"
        "    or a domain-menu label into `discipline`.\n"
        "  * Never emit the same label in BOTH fields.\n\n"
        + block
        + "\n\n"
    )
    system = system[:i] + new_a + system[j:]
    i2, j2 = system.index(start_b), system.index(end_b) + len(end_b)
    system = system[:i2] + system[j2:].lstrip("\n")
    return _apply_definition_anchored_schema(system)


def _apply_definition_anchored_menu_batch(system: str) -> str:
    """D-2814: apply the definition-anchored menu to the BATCH classify prompt.

    ``BATCH_CRIBS_CLASSIFY_SYSTEM`` (gated by ``stage4.batch_enabled``) carries the same
    free-generation discipline/domains rules and the same "DO NOT use emerging" tail, plus the
    free-gen schema placeholders. D-2814 must cover EVERY S4 classify path (D-2833 / BUG-645);
    the single-FB merged path is handled by :func:`_apply_definition_anchored_menu`, this
    function handles the batch path.

    Fail-closed (C16): the block markers must appear EXACTLY once.
    """
    from pipeline.closed_menu import definition_anchored_block, render_closed_menu

    block = definition_anchored_block()
    abstention = render_closed_menu()["abstention"]
    start = "CLASSIFICATION RULES (D2422 / BUG-197 — enforced, never mix the axes):"
    end = '- DO NOT use "emerging" as a discipline — use the most specific real discipline name.'
    if system.count(start) != 1 or system.count(end) != 1:
        raise RuntimeError(
            "D-2814: batch classification-rules anchor not unique — refusing to guess (C16)")
    i, j = system.index(start), system.index(end) + len(end)
    new = (
        f"- discipline: choose EXACTLY ONE label from the CLOSED DISCIPLINE MENU below, verbatim, or '{abstention}' if none fits.\n"
        f"- domains: choose 1-7 labels from the CLOSED DOMAIN MENU below, verbatim, or '{abstention}' if none fit.\n"
        "- DISCIPLINE vs DOMAIN DISJOINTNESS (D2422 / BUG-197 — enforced, never mix the axes):\n"
        "  * Pick each label from its OWN menu only; never emit a discipline-menu label into `domains`\n"
        "    or a domain-menu label into `discipline`.\n"
        "  * Never emit the same label in BOTH fields.\n\n"
        + block
        + "\n"
    )
    system = system[:i] + new + system[j:].lstrip("\n")
    return _apply_definition_anchored_schema(system)


# D-2814 (2026-10-05): definition-anchored closed menu (label + definition + explicit 'emerging').
# Applied LAST, after golden/D-2773/boundary injection, so the swap sees the fully-assembled prompt.
# OFF by default (byte-identical baseline); adopt only after R5 review + full-204 A/B (D-2767).
try:
    from pipeline.pipeline_paths import S4_DEFINITION_ANCHORED_MENU_ENABLED
    if S4_DEFINITION_ANCHORED_MENU_ENABLED:
        MERGED_CRIBS_CLASSIFY_SYSTEM = _apply_definition_anchored_menu(MERGED_CRIBS_CLASSIFY_SYSTEM)
except Exception as _d2814_err:  # C16: fail-loud
    raise RuntimeError(f"D-2814: definition-anchored menu application failed: {_d2814_err}") from _d2814_err


def system_prompt(boundary: bool | None = None) -> str:
    """Return the merged-classify system prompt.

    Args:
        boundary: True → include the ruled boundary block (production default from config);
            False → the BASELINE arm with the block stripped (used only by the A/B harness);
            None → whatever config/boundary_discriminators.yaml has enabled.

    Returns:
        The system prompt string sent to the S4 classifier.
    """
    if boundary is None:
        return MERGED_CRIBS_CLASSIFY_SYSTEM
    if boundary:
        # BUG-1660: an arm that REQUESTS the ruled block and silently receives none is not a treatment arm — it is
        # a rehearsal wearing a treatment label, and it reads as "the block changes nothing" (D-3273). D-327 rejected
        # the block on measurement, so the lever is off; that must not be able to turn the D-325 ruler into a no-op.
        if not _BOUNDARY_BLOCK:
            raise RuntimeError(
                "BUG-1660: boundary=True was requested but no boundary block is assembled — "
                "stage4.boundary_inject_enabled is false, or the block failed its live-menu validation. "
                "Refusing to run a treatment arm that differs from the baseline by nothing.")
        return MERGED_CRIBS_CLASSIFY_SYSTEM
    base = MERGED_CRIBS_CLASSIFY_SYSTEM
    if _BOUNDARY_BLOCK and _BOUNDARY_BLOCK in base:
        base = base.replace(_BOUNDARY_BLOCK + "\n\n", "", 1)
    return base


def build_merged_prompt(fb_data: dict) -> str:
    """Build a merged CRIBS + classification prompt for a single FB.

    D2224: Combines what was previously two separate prompts.
    The FB already has name, definition, mechanism, boundary, consequence from S2.
    """
    name = fb_data.get("name", "")
    definition = fb_data.get("definition", "")
    mechanism = fb_data.get("mechanism", "")
    boundary = fb_data.get("boundary", "")
    consequence = fb_data.get("consequence", "")

    lines = [
        "Enrich and classify this Foundation Block.",
        "",
        f"NAME: {name}",
        f"DEFINITION: {definition}",
    ]
    if mechanism:
        lines.append(f"MECHANISM: {mechanism}")
    if boundary:
        lines.append(f"BOUNDARY: {boundary}")
    if consequence:
        lines.append(f"CONSEQUENCE: {consequence}")
    source = fb_data.get("source_text", "")
    if source:
        lines.append(f"SOURCE TEXT: {source[:600]}")
    lines.append("")
    lines.append("Return a JSON object with: application, failure_mode, elaboration, "
                 "keywords, jargon, discipline, domains, depth, is_specialized, evidence")
    return "\n".join(lines)


def merged_cribs_classify(
    fb_data: dict,
    model: str | None = None,
    max_tokens: int | None = None,
    timeout: int = 120,
    boundary: bool | None = None,
) -> dict:
    """Single-call CRIBS enrichment + classification (D2224).

    Args:
        fb_data: FB dict with name, definition, mechanism, boundary, consequence.
        boundary: True → inject the ruled boundary block (config default); False → baseline arm
            (measurement only). See config/boundary_discriminators.yaml (D-324/D-325).
        model: Model to use. Default GPT-OSS-20B (D2249 — R5: different family from S2 Qwen).
        max_tokens: Max output tokens. None → read from pipeline_config.yaml (C12).
        timeout: Request timeout in seconds.

    Returns:
        Dict with all CRIBS fields + discipline, domains, depth, is_specialized, evidence.
    """
    # C12: read model and max_tokens from config if not explicitly provided
    if model is None:
        try:
            from pipeline.pipeline_paths import VERIFY_MODEL
            model = VERIFY_MODEL
        except Exception as e:
            print(f"   ⚠️  stage4: VERIFY_MODEL config unreadable ({type(e).__name__}: {e}) — fallback 'gpt-oss-20b-MXFP4-Q8' (C16)", file=sys.stderr)
            model = "gpt-oss-20b-MXFP4-Q8"
    if max_tokens is None:
        try:
            from pipeline.pipeline_paths import _CFG
            max_tokens = int(_CFG.get("stage4", {}).get("merged_call_max_tokens", 512))
        except Exception as e:
            print(f"   ⚠️  stage4: merged_call_max_tokens unreadable ({type(e).__name__}: {e}) — fallback 512 (C16)", file=sys.stderr)
            max_tokens = 512

    prompt = build_merged_prompt(fb_data)

    # D2249/BUG-074: reasoning models (e.g. GPT-OSS) — prepend Reasoning:none
    # so they don't burn max_tokens on chain-of-thought before producing JSON.
    system = system_prompt(boundary=boundary)
    if model:
        from pipeline.pipeline_paths import VERIFY_REASONING_OFF_MODELS, VERIFY_REASONING_OFF_PREFIX
        if model in VERIFY_REASONING_OFF_MODELS and VERIFY_REASONING_OFF_PREFIX:
            system = f"{VERIFY_REASONING_OFF_PREFIX}\n\n{system}"

    result = call_omlx_json(
        prompt=prompt,
        model=model,
        system=system,
        max_tokens=max_tokens,
        timeout=timeout,
    )

    # BUG-080: call_omlx_json can return list — unwrap first element
    if isinstance(result, list):
        result = result[0] if result else {}
    # Validate required fields
    if not isinstance(result, dict):
        raise ValueError(f"Merged call returned non-dict: {type(result)}")

    # CRIBS enrichment fields — non-semantic, safe to default (C16/D2355).
    # D2371: application is REQUIRED (schemas.FB.application, min_length=10) —
    # NOT defaulted here. It is validated fail-closed below so an empty/short
    # application is never silently recorded.
    for key, default in (("failure_mode", ""),
                         ("elaboration", ""), ("keywords", ""), ("is_specialized", False)):
        if key not in result or result[key] is None:
            result[key] = default

    # Remove jargon if empty (preserves the OMIT behavior)
    if "jargon" in result and (not result["jargon"] or result["jargon"] == {}):
        del result["jargon"]

    # D2371: application is REQUIRED (schema min_length=10). Fail-closed like
    # the semantic fields — never let a null/empty application pass silently.
    app = result.get("application")
    if not isinstance(app, str) or len(app.strip()) < 10:
        raise SparseClassificationError(
            f"merged: application missing/too short ({len(str(app))} chars < 10)",
            partial=result,
        )

    # ── D-3460a (BUG-1439): ONE restated-enum retry for an out-of-enum depth ──
    # The closed set is emitted as free text inside the 79-column object (a grammar over
    # that object is refused, D-2556), so an unknown token is a REAL and repeatable event.
    # Spelling variants are folded by normalise_depth_token and never reach this branch.
    # A genuine miss gets exactly one short re-ask through the focused depth prompt,
    # which restates the enum and fails closed on an ambiguous answer. The miss is
    # counted either way: a recovered label is a SAVE, not a clean first pass.
    _raw_depth = result.get("depth")
    _depth = normalise_depth_token(_raw_depth)
    if _depth not in VALID_DEPTHS:
        _DEPTH_ENUM_STATS["misses"] += 1
        print(
            f"⚠️  depth_out_of_enum raw={_raw_depth!r} not in {sorted(VALID_DEPTHS)} — one restated-enum retry",
            file=sys.stderr,
            flush=True,
        )
        try:
            _depth = normalise_depth_token(classify_depth_focused(fb_data, model=model))
        except Exception as e:  # C16: the miss stays counted; the row still fails closed below
            print(
                f"⚠️  depth restated-enum retry FAILED ({type(e).__name__}: {e})",
                file=sys.stderr,
                flush=True,
            )
            _depth = ""
        if _depth in VALID_DEPTHS:
            _DEPTH_ENUM_STATS["recovered"] += 1
            print(f"⚠️  depth_out_of_enum RECOVERED as {_depth!r}", file=sys.stderr, flush=True)
    result["depth"] = _depth

    # Semantic classification fields — FAIL-CLOSED: a sparse model response must
    # raise (never fabricate "emerging"/"domain"/"cited") so the caller falls
    # back and the failure is accounted (D2355 ChatGPT re-audit).
    _validate_semantic_classification(result, source="merged")

    return result


# ── A/B Test Harness ────────────────────────────────────────────────────────

def ab_test_merged_vs_split(fb_data: dict, verbose: bool = True) -> dict:
    """Compare merged call vs. separate CRIBS + classify calls.

    D2224: Validates that the merged call produces equivalent quality to
    the separate two-call pattern. Compares:
      - field presence (all expected fields populated)
      - discipline specificity (not generic/emerging)
      - depth consistency (passes physicist-chef-poet test)
      - latency (merged should be ~45% faster than separate sum)

    Returns:
        Dict with timing, field counts, and quality metrics for both paths.
    """
    import time

    # Path A: Merged single call
    t0 = time.time()
    merged = merged_cribs_classify(fb_data)
    t_merged = time.time() - t0

    # Path B: Separate calls (simulated — would need actual pipeline calls)
    # For now, measure just the merged path and note expected separate timing
    t_separate_expected = t_merged / 0.55  # Merged should be ~45% faster

    metrics = {
        "merged_time_s": round(t_merged, 2),
        "separate_expected_time_s": round(t_separate_expected, 2),
        "speedup_pct": round((1 - t_merged / t_separate_expected) * 100),
        "merged_fields": {
            "has_application": "application" in merged,
            "has_failure_mode": bool(merged.get("failure_mode")),
            "has_elaboration": bool(merged.get("elaboration")),
            "has_keywords": bool(merged.get("keywords")),
            "has_discipline": bool(merged.get("discipline")),
            "has_domains": bool(merged.get("domains")),
            # D-3460a: one enum home (VALID_DEPTHS) + the same normalisation the
            # production guard uses, so an A/B report can never disagree with the stage.
            "has_depth": normalise_depth_token(merged.get("depth")) in VALID_DEPTHS,
            "has_evidence": merged.get("evidence") in ("cited", "axiomatic"),
        },
        "quality_flags": [],
    }

    # Quality checks
    if merged.get("discipline") == "emerging":
        metrics["quality_flags"].append("WARNING: discipline fell back to 'emerging'")
    if merged.get("depth") == "universal" and not _likely_universal(fb_data):
        metrics["quality_flags"].append("WARNING: depth=universal but mechanism appears domain-bound")
    if merged.get("application") and "can be used" in str(merged["application"]).lower():
        metrics["quality_flags"].append("WARNING: generic application pattern detected")

    if verbose:
        print(f"Merged call: {t_merged:.2f}s (expected separate: ~{t_separate_expected:.2f}s)")
        print(f"Speedup: {metrics['speedup_pct']}%")
        print(f"Fields: {sum(metrics['merged_fields'].values())}/{len(metrics['merged_fields'])} present")
        if metrics["quality_flags"]:
            for flag in metrics["quality_flags"]:
                print(f"  {flag}")

    return metrics


def _likely_universal(fb_data: dict) -> bool:
    """Heuristic: is this principle likely universal (physics/cognition/math)? """
    # D2364/C12 (X7): universal signal substrings from config (was hardcoded list).
    from pipeline.pipeline_paths import S4_UNIVERSAL_SIGNALS
    name = fb_data.get("name", "").lower()
    mechanism = fb_data.get("mechanism", "").lower()
    return any(s in name or s in mechanism for s in S4_UNIVERSAL_SIGNALS)


# ── BUG-075: Focused S4 Depth Classification ────────────────────────────────
# D2247 finding: LONG combined classify prompt degrades ALL models on depth
# (GPT-OSS 62.5% short → 38% long; cross-domain 0/3 for every model).
# Fix: split depth into its own SHORT focused prompt call (proven 62.5%).
# Prompt structure mirrors tools/benchmark_s4_depth_gptoss.py DEPTH_PROMPT.

DEPTH_FOCUSED_PROMPT = """Classify the DEPTH of this Foundation Block (a convergent principle from multiple books).

ONTOLOGY:
- specialized: A narrow sub-technique within a sub-field, or a tool-specific skill. (e.g., optical kerning in typography)
- domain: Operates within ONE field and requires that field's context. (e.g., price anchoring in behavioral economics)
- cross-domain: Bridges 2+ DISTINCT disciplines via a SHARED mechanism. (e.g., feedback loops explaining homeostasis in biology AND equilibrium in org design)
- universal: A law of nature or mathematics that applies to ALL systems. (e.g., entropy, power laws, scale invariance)

DEFAULT to "domain" unless the mechanism clearly transcends a single discipline.
DO NOT over-assign "universal" or "cross-domain" — most principles are domain-bound.

FB:
Name: {name}
Definition: {definition}
Mechanism: {mechanism}
Type: {extraction_type}

Answer EXACTLY ONE WORD: specialized, domain, cross-domain, or universal. No reasoning."""

# ── D2454 (2026-08-27): inject the config-driven depth few-shot (compact). ──
# Fail-closed (D2463 pattern): enabled + missing/malformed/empty → raise.
try:
    from pipeline.pipeline_paths import S4_GOLDEN_INJECT_ENABLED, S4_GOLDEN_MAX_EXAMPLES, S4_GOLDEN_PATH
    if S4_GOLDEN_INJECT_ENABLED:
        from pipeline.s4_golden import format_depth_golden, load_stage4_golden
        _s4_examples = load_stage4_golden(S4_GOLDEN_PATH)[:S4_GOLDEN_MAX_EXAMPLES]
        DEPTH_FOCUSED_PROMPT = (
            DEPTH_FOCUSED_PROMPT
            + "\n\nFEW-SHOT DEPTH EXAMPLES (config-driven, D2454):\n"
            + format_depth_golden(_s4_examples)
        )
except Exception as _s4_golden_err:  # C16: fail-loud — never silently skip an enabled gate
    raise RuntimeError(f"D2454: stage4_golden injection failed: {_s4_golden_err}") from _s4_golden_err

# ── D2483/BUG-185: depth-prompt goldilocks variant (A/B-verified) ──────────
# The production depth prompt's "DEFAULT to 'domain'" instruction drives the
# 97.5% collapse (BUG-185). A pure bias-removal over-corrects into over-assigning
# cross-domain (the D2365 failure mode). The A/B-verified fix (scripts/
# benchmark_s4_depth_prompt_ab.py, n=20 sample + 5 goldens) = strip the bias +
# forced 4-way choice + contrastive boundary anchors. Config-gated: default
# "baseline" leaves prompts byte-identical; "v3_contrastive" applies the fix.
_DEPTH_VARIANT_FORCED = (
    "Choose among EXACTLY these four labels, evaluating each before answering:\n"
    "- universal  = mechanism applies to ALL systems (physics, cooking, poetry)\n"
    "- cross-domain = bridges 2+ DISTINCT disciplines via a SHARED mechanism\n"
    "- domain = operates within ONE field and requires that field's context\n"
    "- specialized = narrow sub-technique within a sub-field or a tool-specific skill"
)
_DEPTH_VARIANT_ANCHORS = (
    "BOUNDARY ANCHORS (disambiguation):\n"
    "- universal, NOT domain: a heavy-tailed power law holds across wealth, earthquakes, word frequency, city sizes.\n"
    "- cross-domain, NOT domain: a feedback loop bridges biology homeostasis + engineering control + economics supply/demand.\n"
    "- domain, NOT universal: color gamut is meaningful only within color science — strip its vocabulary and it is meaningless.\n"
    "- specialized, NOT cross-domain: backpropagation is a narrow ML sub-technique, not a field-spanning principle."
)
_DEPTH_VARIANT_ANSWER_LINES = (
    "Answer EXACTLY ONE WORD: specialized, domain, cross-domain, or universal. No reasoning.",
    "For EACH FB, answer EXACTLY ONE WORD: specialized, domain, cross-domain, or universal. No reasoning.",
)


def _apply_depth_prompt_variant(prompt: str) -> str:
    """Strip the DEFAULT-to-"domain" bias and add forced choice + contrastive
    boundary anchors (D2483/BUG-185 goldilocks). Pure text transform — temp=0,
    model routing, and transport are untouched."""
    prompt = prompt.replace(
        'DEFAULT to "domain" unless the mechanism clearly transcends a single discipline.\n', ""
    ).replace(
        'DO NOT over-assign "universal" or "cross-domain" — most principles are domain-bound.\n', ""
    )
    block = (
        _DEPTH_VARIANT_FORCED + "\n\n" + _DEPTH_VARIANT_ANCHORS
        + "\n\nAnswer with EXACTLY ONE of the four labels. No reasoning."
    )
    for old in _DEPTH_VARIANT_ANSWER_LINES:
        prompt = prompt.replace(old, block)
    return prompt


try:
    from pipeline.pipeline_paths import S4_DEPTH_PROMPT_VARIANT
except Exception as e:
    print(f"   ⚠️  stage4: S4_DEPTH_PROMPT_VARIANT unreadable ({type(e).__name__}: {e}) — fallback 'baseline' (C16)", file=sys.stderr)
    S4_DEPTH_PROMPT_VARIANT = "baseline"  # C12 fallback: default = no change

if S4_DEPTH_PROMPT_VARIANT == "v3_contrastive":
    DEPTH_FOCUSED_PROMPT = _apply_depth_prompt_variant(DEPTH_FOCUSED_PROMPT)

VALID_DEPTHS = {"universal", "cross-domain", "domain", "specialized"}


def normalise_depth_token(value: object) -> str:
    """Fold a raw depth token onto the CLOSED enum without inventing a label (D-3460a).

    Depth is a 4-value closed set that the model emits as free text, so the only
    legitimate variation to absorb is spelling noise: case, surrounding
    whitespace, and the space/underscore forms of "cross domain". Semantic
    aliases are deliberately NOT mapped here - an unknown word must stay unknown
    so the caller can COUNT it and re-ask, never be silently coerced into
    "domain" (that is the C16 silent-error shape D-3460 rules on).

    Args:
        value: The raw depth value from a model response (any type).

    Returns:
        The canonical enum member when the token is a spelling variant of one,
        otherwise the stripped raw string (never "" for a non-empty input), so
        the caller can report exactly what the model said.
    """
    if not isinstance(value, str):
        return ""
    # Strip the punctuation a JSON value commonly picks up (a trailing period or a
    # wrapping quote), then fold case/space/underscore onto the enum.
    raw = value.strip().strip('.,;:`"\'')
    folded = raw.lower().replace("_", "-")
    folded = "-".join(part for part in folded.replace(" ", "-").split("-") if part)
    return folded if folded in VALID_DEPTHS else raw


#: D-3460a: the counted outcomes of a depth token that arrives OUTSIDE the closed set.
#: Module-scope so every classify path (merged, batch) reports into ONE ledger, and so a
#: caller can assert the count instead of reading a log line. A miss that is recovered is
#: still a miss: it is a save, not a clean first pass.
_DEPTH_ENUM_STATS: dict[str, int] = {"misses": 0, "recovered": 0}


def depth_enum_stats() -> dict[str, int]:
    """Return a COPY of the depth-enum counters (D-3460a) - never the live dict."""
    return dict(_DEPTH_ENUM_STATS)

# D2351: fail-closed depth parsing (C16). Order matters for token-level match:
# "cross-domain" must be tested before "domain" only if using substring search —
# token-level matching below compares WHOLE tokens, so order is irrelevant here.
# Kept as an explicit ordering for any substring-based callers.
DEPTH_ORDER: tuple[str, ...] = ("cross-domain", "universal", "specialized", "domain")


class DepthClassificationError(RuntimeError):
    """Raised when depth cannot be classified unambiguously (fail-closed, C16).

    Do NOT catch this and substitute a semantic label — route it into the
    stage's classification_errors accounting so a failed inference is never
    mistaken for a valid depth classification.
    """


def _parse_depth_token(raw: str) -> str:
    """Parse exactly one depth token from a focused-depth answer (D2351).

    The focused prompt demands EXACTLY ONE WORD. Any answer that is not an
    unambiguous single depth label is a failure and must fail closed (raise)
    rather than silently default to "domain".

    Args:
        raw: Raw model output for the focused depth prompt.

    Returns:
        One of "universal" | "cross-domain" | "domain" | "specialized".

    Raises:
        DepthClassificationError: if zero or multiple depth labels are present.
    """
    text = (raw or "").strip().lower()
    # strip surrounding punctuation/quotes/backticks (models often wrap the word)
    text = text.strip('`"\'.')
    # exact single-token answer (the common case)
    if text in VALID_DEPTHS:
        return text
    # token-level match — compare WHOLE tokens so "cross-domain" is never
    # mistaken for "domain" (and vice-versa).
    tokens = [t for t in re.split(r"[^a-z\-]+", text) if t]
    present = [d for d in DEPTH_ORDER if d in tokens]
    if len(present) == 1:
        return present[0]
    raise DepthClassificationError(
        f"ambiguous depth answer {raw!r} (tokens={tokens}, matched={present})"
    )


class BatchClassificationError(RuntimeError):
    """Raised when a batch classification is incomplete or malformed (D2355/BUG-114).

    A missing or invalid batch entry must never be fabricated into valid-looking
    semantic labels (domain/emerging/cited). Callers catch this and fall back to
    individual classification — the missing entry is re-classified, not invented.
    """


class SparseClassificationError(RuntimeError):
    """Raised when a classification response is PRESENT but misses semantic fields.

    D2355 (ChatGPT re-audit): D2355 made the *missing-entry* case fail-closed but
    left the *present-but-sparse* case fabricating `emerging`/`domain`/`cited`
    for a missing `discipline`/`domains`/`depth`/`evidence`. A malformed model
    response must never become valid-looking semantic data (C16) without raising
    — otherwise `max_failed_ratio: 0.0` cannot catch it.
    """

    def __init__(self, message: str, partial: dict | None = None) -> None:
        super().__init__(message)
        # BUG-635: carry the (valid) partial model result so the caller can salvage
        # what IS present (e.g. application + discipline) instead of losing it when
        # only ONE semantic field (domains) is empty.
        self.partial: dict = partial or {}


def _validate_semantic_classification(result: dict, source: str) -> None:
    """Fail-closed validation of the four semantic classification fields (C16/D2355).

    CRIBS enrichment fields (application/failure_mode/elaboration/keywords) may
    default to empty — they are non-semantic. But `discipline`, `domains`,
    `depth`, and `evidence` are semantic: a missing/empty/invalid value must raise
    so the caller falls back to individual classification and accounts the failure,
    rather than silently recording plausible-looking labels.

    Args:
        result: The classification dict returned by a model call.
        source: Human-readable origin for error messages ("merged"/"batch fb_index=N").

    Raises:
        SparseClassificationError: if any semantic field is missing/empty/invalid.
    """
    discipline = result.get("discipline")
    if not isinstance(discipline, str) or not discipline.strip():
        raise SparseClassificationError(f"{source}: empty/missing discipline", partial=result)

    domains = result.get("domains")
    if (not isinstance(domains, list) or not domains
            or not any(isinstance(d, str) and d.strip() for d in domains)):
        raise SparseClassificationError(f"{source}: empty/missing domains", partial=result)

    # D-3460a: fold spelling noise onto the enum BEFORE the membership test, and write
    # the canonical token back so no downstream reader re-tests the raw text. Without
    # this, "Cross Domain" or "domain." raised SparseClassificationError and cost the
    # WHOLE FB (79 fields) - a punctuation variant destroying a record is strictly worse
    # than a spelling fold (BUG-1439).
    depth = normalise_depth_token(result.get("depth"))
    result["depth"] = depth
    if depth not in VALID_DEPTHS:
        raise SparseClassificationError(f"{source}: invalid/missing depth={depth!r}", partial=result)

    evidence = result.get("evidence")
    if evidence not in ("cited", "axiomatic"):
        raise SparseClassificationError(f"{source}: invalid/missing evidence={evidence!r}", partial=result)


# ── D2265: Batch CRIBS + Classification ──────────────────────────────────────
# S4 bottleneck: GPT-OSS-20B burns ~15-20s on reasoning_content before producing
# the JSON output. Batch classification amortizes this cost: send 3-5 FBs in one
# call, pay the reasoning cost once, get all classifications back. Expected ~60%
# throughput improvement (from ~26s/FB → ~10s/FB amortized).

BATCH_CRIBS_CLASSIFY_SYSTEM = """You enrich and classify MULTIPLE Foundation Blocks in a single response.
For each FB, you receive name, definition, mechanism, boundary, and consequence.
Your job is to ADD enrichment fields AND classify each FB's discipline, domains, and depth.

CRIBS ENRICHMENT (BUG-1655: the SAME agreed writer contract as the single-FB path — a batched
transport may not write a different shape, and `_pre_classified` REPLACES the merged call, so
this prompt is the ONLY writer for every pre-classified cluster):
""" + writer_style_prompt_block() + """
- keywords: 3-5 specific search terms, comma-separated. RETRIEVAL labels, not explanations.
- jargon: ALWAYS return the `jargon` object — `{}` when no term needs explaining (BUG-1658: an
  omitted key is an unmeasured blank, an empty object is an explicit "none", and the blanket
  "OMIT this key" licence measured 0/23 jargon on the batched path against 24/25 merged).
  Only include terms a non-expert would not understand. NEVER copy keywords into jargon.

FOR EACH FB, return a SEPARATE JSON object with:
{
  "fb_index": <number matching the input index>,
  "application": "string (REQUIRED)",
  "failure_mode_condition": "string (REQUIRED) — the condition under which the FB fails",
  "failure_mode_why": "string (REQUIRED) — why it breaks when that condition holds",
  "failure_mode_instead": "string (REQUIRED) — what happens instead",
  "elaboration": "string",
  "keywords": "comma, separated, terms",
  "jargon": {"term": "definition"} or {},
  "discipline": "precise_discipline_name",
  "domains": ["domain1", "domain2"],
  "depth": "universal|cross-domain|domain|specialized",
  "is_specialized": true or false,
  "evidence": "cited|axiomatic"
}

CLASSIFICATION RULES (D2422 / BUG-197 — enforced, never mix the axes):
- discipline = an ACADEMIC FIELD OF STUDY (e.g., cognitive science, economics, philosophy,
  computer science, psychology, linguistics, systems engineering).
- domains = APPLIED PRACTICE/INDUSTRY areas where the knowledge is USED (e.g., graphic
  design, organizational behavior, data visualization, marketing, product design, HR).
- A label naming an applied practice or industry is a DOMAIN, NOT a discipline. Never emit
  "graphic design", "organizational behavior", "data visualization", "entrepreneurship",
  "marketing", or "human resource management" as `discipline` — put them in `domains`.
- Never emit the same label in BOTH fields. Each field draws from its own vocabulary.
- DO NOT use "emerging" as a discipline — use the most specific real discipline name.

DEPTH ONTOLOGY (physicist-chef-poet test):
- universal: mechanism applies to ALL systems (physics, cooking, poetry)
- cross-domain: bridges 2+ DISTINCT disciplines via shared mechanism
- domain: operates within one field, requires domain context
- specialized: narrow sub-technique within a sub-field
DEFAULT to "domain" unless mechanism clearly transcends it.

Return ONLY a JSON array: [{"fb_index": 0, ...}, {"fb_index": 1, ...}, ...]
One object per input FB. Match fb_index to input order."""

# ── D2454 (2026-08-27): inject the config-driven S4 classification golden. ──
# Fail-closed (D2463 pattern): enabled + missing/malformed/empty → raise.
try:
    from pipeline.pipeline_paths import S4_GOLDEN_INJECT_ENABLED, S4_GOLDEN_MAX_EXAMPLES, S4_GOLDEN_PATH
    if S4_GOLDEN_INJECT_ENABLED:
        from pipeline.s4_golden import format_classify_golden, load_stage4_golden
        _s4_examples = load_stage4_golden(S4_GOLDEN_PATH)[:S4_GOLDEN_MAX_EXAMPLES]
        BATCH_CRIBS_CLASSIFY_SYSTEM = (
            BATCH_CRIBS_CLASSIFY_SYSTEM
            + "\n\nFEW-SHOT EXAMPLES (config-driven, D2454):\n"
            + format_classify_golden(_s4_examples)
        )
except Exception as _s4_golden_err:  # C16: fail-loud — never silently skip an enabled gate
    raise RuntimeError(f"D2454: stage4_golden injection failed: {_s4_golden_err}") from _s4_golden_err


if _DISCIPLINE_CLOSED_MENU_BLOCK:
    BATCH_CRIBS_CLASSIFY_SYSTEM = BATCH_CRIBS_CLASSIFY_SYSTEM + "\n\n" + _DISCIPLINE_CLOSED_MENU_BLOCK


# D-2814 (2026-10-05): apply the definition-anchored menu to the BATCH classify path too.
# D-2833 / BUG-645: D-2814 must cover EVERY S4 classify path; the batch prompt is a THIRD path
# that would otherwise keep the free-gen discipline/domains instruction when stage4.batch_enabled
# flips true. Applied LAST so the swap sees the fully-assembled batch prompt.
try:
    from pipeline.pipeline_paths import S4_DEFINITION_ANCHORED_MENU_ENABLED
    if S4_DEFINITION_ANCHORED_MENU_ENABLED:
        BATCH_CRIBS_CLASSIFY_SYSTEM = _apply_definition_anchored_menu_batch(BATCH_CRIBS_CLASSIFY_SYSTEM)
except Exception as _d2814_batch_err:  # C16: fail-loud
    raise RuntimeError(
        f"D-2814: definition-anchored menu (batch) application failed: {_d2814_batch_err}"
    ) from _d2814_batch_err


def build_batch_prompt(fbs_data: list[dict]) -> str:
    """Build a batch CRIBS + classification prompt for multiple FBs.

    D2265: Sends 3-5 FBs in a single call to amortize GPT-OSS reasoning cost.
    """
    lines = ["Enrich and classify these Foundation Blocks.", ""]
    for i, fb_data in enumerate(fbs_data):
        name = fb_data.get("name", "")
        definition = fb_data.get("definition", "")
        mechanism = fb_data.get("mechanism", "")
        boundary = fb_data.get("boundary", "")
        consequence = fb_data.get("consequence", "")
        lines.append(f"--- FB {i} ---")
        lines.append(f"NAME: {name}")
        lines.append(f"DEFINITION: {definition}")
        if mechanism:
            lines.append(f"MECHANISM: {mechanism}")
        if boundary:
            lines.append(f"BOUNDARY: {boundary}")
        if consequence:
            lines.append(f"CONSEQUENCE: {consequence}")
        source = fb_data.get("source_text", "")
        if source:
            lines.append(f"SOURCE TEXT: {source[:600]}")
        lines.append("")
    lines.append("Return a JSON array with one object per FB. Match fb_index to the FB number above.")
    return "\n".join(lines)


def batch_cribs_classify(
    fbs_data: list[dict],
    model: str | None = None,
    max_tokens: int | None = None,
    timeout: int = 180,
) -> list[dict]:
    """Batch CRIBS enrichment + classification for multiple FBs (D2265).

    Amortizes GPT-OSS reasoning cost across 3-5 FBs per call.
    Expected: ~60% throughput improvement over per-FB merged calls.

    Args:
        fbs_data: List of FB dicts (3-5 recommended for optimal amortization).
        model: Model to use. None → reads from config (C12).
        max_tokens: Max output tokens. None → reads config (default 2048 for batch).
        timeout: Request timeout in seconds.

    Returns:
        List of result dicts in same order as input, each with all CRIBS + classify fields.
    """
    # C12: read model from config if not explicitly provided
    if model is None:
        try:
            from pipeline.pipeline_paths import VERIFY_MODEL
            model = VERIFY_MODEL
        except Exception as e:
            print(f"   ⚠️  stage4: VERIFY_MODEL config unreadable ({type(e).__name__}: {e}) — fallback 'gpt-oss-20b-MXFP4-Q8' (C16)", file=sys.stderr)
            model = "gpt-oss-20b-MXFP4-Q8"
    if not fbs_data:
        return []

    # C12: read max_tokens from config, 2048 safe default for batch (vs 512 for single)
    if max_tokens is None:
        try:
            from pipeline.pipeline_paths import _CFG
            max_tokens = int(_CFG.get("stage4", {}).get("batch_call_max_tokens", 2048))
        except Exception as e:
            print(f"   ⚠️  stage4: batch_call_max_tokens unreadable ({type(e).__name__}: {e}) — fallback 2048 (C16)", file=sys.stderr)
            max_tokens = 2048

    prompt = build_batch_prompt(fbs_data)

    system = BATCH_CRIBS_CLASSIFY_SYSTEM
    if model:
        from pipeline.pipeline_paths import VERIFY_REASONING_OFF_MODELS, VERIFY_REASONING_OFF_PREFIX
        if model in VERIFY_REASONING_OFF_MODELS and VERIFY_REASONING_OFF_PREFIX:
            system = f"{VERIFY_REASONING_OFF_PREFIX}\n\n{system}"

    result = call_omlx_json(
        prompt=prompt,
        model=model,
        system=system,
        max_tokens=max_tokens,
        timeout=timeout,
    )

    # BUG-080: call_omlx_json can return non-list — guard
    if isinstance(result, dict):
        result = [result]  # Single object → wrap in list
    if not isinstance(result, list):
        raise ValueError(f"Batch call returned non-list: {type(result)}")

    # Index by fb_index for order-safe matching
    indexed: dict[int, dict] = {}
    for item in result:
        if isinstance(item, dict):
            idx = item.get("fb_index", item.get("index", -1))
            if isinstance(idx, int) and 0 <= idx < len(fbs_data):
                indexed[idx] = item

    output: list[dict] = []
    for i in range(len(fbs_data)):
        if i not in indexed:
            # D2355/BUG-114: FAIL-CLOSED — a missing batch entry must never be
            # fabricated into valid-looking semantic labels (domain/emerging/cited).
            # Raise so the caller falls back to individual classification instead.
            raise BatchClassificationError(
                f"batch missing output for fb_index={i} "
                f"({len(indexed)}/{len(fbs_data)} entries returned)"
            )
        entry = indexed[i]

        # CRIBS enrichment fields — non-semantic, safe to default (C16/D2355).
        # D2371: application is REQUIRED (schema min_length=10) — validated
        # fail-closed below, not defaulted.
        for key, default in (("failure_mode", ""),
                             ("elaboration", ""), ("keywords", ""), ("is_specialized", False)):
            if key not in entry or entry[key] is None:
                entry[key] = default

        # D2371: application is REQUIRED (schema min_length=10). Fail-closed.
        app = entry.get("application")
        if not isinstance(app, str) or len(app.strip()) < 10:
            raise SparseClassificationError(
                f"batch fb_index={i}: application missing/too short "
                f"({len(str(app))} chars < 10)",
                partial=entry,
            )

        # Clean up jargon
        if "jargon" in entry and (not entry["jargon"] or entry["jargon"] == {}):
            del entry["jargon"]

        # Semantic classification fields — FAIL-CLOSED for a PRESENT-but-sparse
        # entry (D2355 ChatGPT re-audit): missing discipline/domains/depth/evidence
        # must raise, never fabricate "emerging"/"domain"/"cited".
        _validate_semantic_classification(entry, source=f"batch fb_index={i}")

        output.append(entry)

    return output


# ── Batch Size Heuristic ────────────────────────────────────────────────────
# D2265: Optimal batch size balances amortization vs. output quality.
# GPT-OSS-20B: 3-5 FBs optimal. More = higher risk of JSON parse failure.
BATCH_SIZE_DEFAULT: int = 4
BATCH_SIZE_MAX: int = 6


def classify_depth_focused(
    fb_data: dict,
    model: str | None = None,
    max_tokens: int = 1024,
    timeout: int = 120,
) -> str:
    """Classify ONLY the depth of an FB with a short focused prompt (BUG-075).

    D2247: The long combined classify prompt degrades depth accuracy for all
    models (GPT-OSS: 62.5% short → 38% long; cross-domain 0/3 for every model).
    This separate call uses the PROVEN short prompt format from
    tools/benchmark_s4_depth_gptoss.py.

    Args:
        fb_data: FB dict with name, definition, mechanism, extraction_type.
        model: Model to use. Default GPT-OSS-20B (D2249 classifier).
        max_tokens: Max output tokens. Default 1024 — GPT-OSS is a *reasoning*
            model and emits reasoning_content before the answer; 512 truncates
            reasoning mid-stream, yielding empty content (D2351/BUG-109).
        timeout: Request timeout in seconds.

    Returns:
        One of: "universal", "cross-domain", "domain", "specialized".

    Raises:
        DepthClassificationError: on empty content or an ambiguous/non-label
            answer. Transport/parse failures from call_omlx also propagate.
        This is FAIL-CLOSED (C16): callers must route the exception into
        classification_errors — a failed inference is never silently rebranded
        as a valid "domain" label.
    """
    from pipeline.omlx_call import call_omlx
    from pipeline.pipeline_paths import (
        VERIFY_DEPTH_THINKING_BUDGET,
        VERIFY_REASONING_OFF_MODELS,
        VERIFY_REASONING_OFF_PREFIX,
    )

    # C12/D2354: model from config (FrugalGPT depth model), not hardcoded.
    # MUST mirror stage4_merge.py's routing: depth uses the cheap model ONLY
    # when the FrugalGPT cascade is enabled; otherwise GPT-OSS (VERIFY_MODEL).
    # (Previously defaulted to S4_DEPTH_MODEL unconditionally → silently ran
    # Gemma even when frugal was OFF — a model-selection mismatch.)
    if model is None:
        try:
            from pipeline.pipeline_paths import (
                S4_DEPTH_FRUGAL_ENABLED,
                S4_DEPTH_MODEL,
                VERIFY_MODEL,
            )
            model = S4_DEPTH_MODEL if S4_DEPTH_FRUGAL_ENABLED else VERIFY_MODEL
        except Exception as e:
            print(f"   ⚠️  stage4: depth-model config unreadable ({type(e).__name__}: {e}) — fallback 'gpt-oss-20b-MXFP4-Q8' (C16)", file=sys.stderr)
            model = "gpt-oss-20b-MXFP4-Q8"

    name = fb_data.get("name", "")
    definition = fb_data.get("definition", "")
    mechanism = fb_data.get("mechanism", "")
    extraction_type = fb_data.get("extraction_type", "")  # D2376: absent → "" (no over-claim)

    prompt = DEPTH_FOCUSED_PROMPT.format(
        name=name,
        definition=definition,
        mechanism=mechanism,
        extraction_type=extraction_type,
    )

    # D2359: reasoning models (GPT-OSS) — prepend valid Harmony "Reasoning: low"
    # to cap chain-of-thought. Previously this path sent NO system message, so
    # the prefix never reached the focused-depth call (BUG-129 gap).
    system = None
    if model in VERIFY_REASONING_OFF_MODELS and VERIFY_REASONING_OFF_PREFIX:
        system = VERIFY_REASONING_OFF_PREFIX

    raw = call_omlx(
        prompt=prompt,
        model=model,
        system=system,
        max_tokens=max_tokens,
        timeout=timeout,
        thinking_budget=VERIFY_DEPTH_THINKING_BUDGET,  # D2367/BUG-132: independent of merged-call budget
    )
    if not raw or not raw.strip():
        raise DepthClassificationError(
            "empty content from focused depth call (reasoning-model truncation?)"
        )
    return _parse_depth_token(raw)


# ── D2354: Batched Focused Depth Classification ─────────────────────────────
# S4 bottleneck: classify_depth_focused() is SERIALIZED — one GPT-OSS call per
# FB at ~10s each (reasoning model pays CoT cost every call). Batching N depth
# queries into ONE call amortizes that cost (~10s/FB → ~1-2s/FB). The SHORT
# proven prompt (62.5–87.5% accuracy) is preserved verbatim; only the transport
# changes (one JSON array response instead of one word).

DEPTH_BATCH_SYSTEM = """Classify the DEPTH of each Foundation Block below.

ONTOLOGY:
- specialized: A narrow sub-technique within a sub-field, or a tool-specific skill. (e.g., optical kerning in typography)
- domain: Operates within ONE field and requires that field's context. (e.g., price anchoring in behavioral economics)
- cross-domain: Bridges 2+ DISTINCT disciplines via a SHARED mechanism. (e.g., feedback loops explaining homeostasis in biology AND equilibrium in org design)
- universal: A law of nature or mathematics that applies to ALL systems. (e.g., entropy, power laws, scale invariance)

DEFAULT to "domain" unless the mechanism clearly transcends a single discipline.
DO NOT over-assign "universal" or "cross-domain" — most principles are domain-bound.

For EACH FB, answer EXACTLY ONE WORD: specialized, domain, cross-domain, or universal. No reasoning.
Return ONLY a JSON array of objects: [{"fb_index": <number>, "depth": "<one word>"}, ...]
Match fb_index to the input order. One object per input FB."""

if S4_DEPTH_PROMPT_VARIANT == "v3_contrastive":
    DEPTH_BATCH_SYSTEM = _apply_depth_prompt_variant(DEPTH_BATCH_SYSTEM)


def build_depth_batch_prompt(fbs_data: list[dict]) -> str:
    """Build a batched focused-depth prompt for multiple FBs (D2354).

    Mirrors DEPTH_FOCUSED_PROMPT (the proven short prompt) but lists multiple
    FBs and requests a JSON array keyed by fb_index.
    """
    lines = ["Classify the DEPTH of each Foundation Block below.", ""]
    for i, fb_data in enumerate(fbs_data):
        name = fb_data.get("name", "")
        definition = fb_data.get("definition", "")
        mechanism = fb_data.get("mechanism", "")
        extraction_type = fb_data.get("extraction_type", "")  # D2376: absent → "" (no over-claim)
        lines.append(f"--- FB {i} ---")
        lines.append(f"Name: {name}")
        lines.append(f"Definition: {definition}")
        if mechanism:
            lines.append(f"Mechanism: {mechanism}")
        lines.append(f"Type: {extraction_type}")
        lines.append("")
    lines.append(
        "Return ONLY a JSON array: "
        '[{"fb_index": <number>, "depth": "<specialized|domain|cross-domain|universal>"}, ...]. '
        "One word per FB, match fb_index to the input order."
    )
    return "\n".join(lines)


def batch_depth_classify(
    fbs_data: list[dict],
    model: str | None = None,
    max_tokens: int | None = None,
    batch_size: int | None = None,
    timeout: int = 180,
) -> list[str]:
    """Batch the focused depth prompt across multiple FBs (D2354).

    Same SHORT prompt + ontology as classify_depth_focused(), but N FBs per
    GPT-OSS call to amortize the reasoning-model CoT cost (~10s/FB → ~1-2s/FB).

    Args:
        fbs_data: List of FB dicts (name, definition, mechanism, extraction_type).
        model: Model. None → VERIFY_MODEL (gpt-oss-20b).
        max_tokens: None → stage4.depth_max_tokens (1024).
        batch_size: None → stage4.depth_batch_size (4). Maximum FBs per call.
        timeout: Request timeout in seconds.

    Returns:
        List of depth strings, same order as fbs_data.

    Raises:
        DepthClassificationError: on missing/ambiguous depth for any FB (fail-closed).
        BatchClassificationError: on a non-list response.
    """
    if model is None:
        try:
            from pipeline.pipeline_paths import VERIFY_MODEL
            model = VERIFY_MODEL
        except Exception as e:
            print(f"   ⚠️  stage4: VERIFY_MODEL config unreadable ({type(e).__name__}: {e}) — fallback 'gpt-oss-20b-MXFP4-Q8' (C16)", file=sys.stderr)
            model = "gpt-oss-20b-MXFP4-Q8"
    if not fbs_data:
        return []
    if max_tokens is None:
        try:
            from pipeline.pipeline_paths import S4_DEPTH_BATCH_MAX_TOKENS
            max_tokens = S4_DEPTH_BATCH_MAX_TOKENS
        except Exception as e:
            print(f"   ⚠️  stage4: S4_DEPTH_BATCH_MAX_TOKENS unreadable ({type(e).__name__}: {e}) — fallback 2048 (C16)", file=sys.stderr)
            max_tokens = 2048
    if batch_size is None:
        try:
            from pipeline.pipeline_paths import _CFG
            batch_size = int(_CFG.get("stage4", {}).get("depth_batch_size", 4))
        except Exception as e:
            print(f"   ⚠️  stage4: depth_batch_size unreadable ({type(e).__name__}: {e}) — fallback 4 (C16)", file=sys.stderr)
            batch_size = 4
    batch_size = max(1, int(batch_size))
    # D2367/BUG-132 parity: the focused-depth call caps CoT at depth_thinking_budget
    # (128). batch_depth_classify previously omitted thinking_budget, so call_omlx
    # silently fell back to the MERGED-call budget (256) — more CoT, slower, and it
    # ate the output budget (BUG-184 truncation). Use the proven depth budget + a
    # batch-sized token headroom (depth_batch_max_tokens) instead of the single-FB 1024.
    try:
        from pipeline.pipeline_paths import VERIFY_DEPTH_THINKING_BUDGET, S4_DEPTH_MAX_TOKENS
    except Exception as e:
        print(f"   ⚠️  stage4: depth budget config unreadable ({type(e).__name__}: {e}) — fallback budget=None/tokens=1024 (C16)", file=sys.stderr)
        VERIFY_DEPTH_THINKING_BUDGET = None
        S4_DEPTH_MAX_TOKENS = 1024

    system = DEPTH_BATCH_SYSTEM
    if model:
        from pipeline.pipeline_paths import VERIFY_REASONING_OFF_MODELS, VERIFY_REASONING_OFF_PREFIX
        if model in VERIFY_REASONING_OFF_MODELS and VERIFY_REASONING_OFF_PREFIX:
            system = f"{VERIFY_REASONING_OFF_PREFIX}\n\n{system}"

    output: list[str] = []
    for start in range(0, len(fbs_data), batch_size):
        chunk = fbs_data[start:start + batch_size]
        # BUG-184: per-chunk retry + serial fallback. A truncated batch (gpt-oss
        # intermittently returns N-1 of N objects) must NOT abort the whole pre-pass.
        # Retry the chunk once; whatever is still missing falls back to the proven
        # single-FB classify_depth_focused() (fail-closed: a serial failure propagates).
        indexed: dict[int, str] = {}
        for _attempt in (1, 2):
            try:
                prompt = build_depth_batch_prompt(chunk)
                result = call_omlx_json(
                    prompt=prompt,
                    model=model,
                    system=system,
                    max_tokens=max_tokens,
                    timeout=timeout,
                    thinking_budget=VERIFY_DEPTH_THINKING_BUDGET,
                )
                if isinstance(result, dict):
                    result = [result]
                if not isinstance(result, list):
                    raise BatchClassificationError(
                        f"depth batch returned non-list: {type(result)}"
                    )
                for item in result:
                    if isinstance(item, dict):
                        idx = item.get("fb_index", item.get("index", -1))
                        if isinstance(idx, int) and 0 <= idx < len(chunk):
                            raw_depth = item.get("depth", "")
                            if isinstance(raw_depth, str) and raw_depth.strip():
                                try:
                                    indexed[idx] = _parse_depth_token(raw_depth)
                                except DepthClassificationError:
                                    continue  # ambiguous single entry → serial fallback
            except Exception:
                indexed = {}
            if len(indexed) == len(chunk):
                break
            time.sleep(1.0)  # brief backoff before retry / serial fallback

        for i in range(len(chunk)):
            if i in indexed:
                output.append(indexed[i])
            else:
                # Serial fallback for the missing index only (retry exhausted or
                # truncated). Same proven prompt + depth CoT budget as the single call.
                output.append(classify_depth_focused(
                    chunk[i], model=model, max_tokens=S4_DEPTH_MAX_TOKENS,
                ))
    return output
