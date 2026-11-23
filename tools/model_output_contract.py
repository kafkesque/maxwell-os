#!/usr/bin/env python3
"""THE OUTPUT CONTRACT: which model a draw is ABOUT, and whether a thinking control actually reaches it.

ONE SUBJECT, ONE FILE (T-221/BUG-746, split 2026-11-10). These four functions lived inside
`tools/model_eval_suite.py` until T-374 pushed that harness from 95,653 to 101,156 bytes — past the declared
deep-tier review cap of 100,000 (config/r5_review_gate.yaml#tiers.deep.max_source_chars). A source over the cap can
never carry a whole-file R5 APPROVE, so every change to it becomes unlandable: the SAME wall the harness's own
header records from BUG-746, and the reason the repo's declared remedy is a SPLIT rather than a cap raise (raising
a number does not raise the reviewer's context window; the dissolution test returns HTTP 400 at size).

WHY THIS IS A SEAM AND NOT A CONVENIENCE CUT. The harness asks two different questions and they were interleaved:
"what will this run SEND?" (config fingerprints, payload building, retries — all still in model_eval_suite) and
"may this model be DRAWN AT ALL?" (this file). The second is the declared contract D-3421 made a precondition and
T-374 made alias-aware, and it is the one that changes when a model family changes. Separating it means the rule
can be reviewed on its own bytes, which is the only form of review this repository accepts.

THE LAYERING (one-way, no cycles):  eval_grading  <-  (eval_seat_fixtures beside eval_suites)  <-  eval_suites
                                    <-  model_output_contract  <-  model_eval_suite

A FLAT SIBLING IMPORT, deliberately (BUG-875): `tools/` is a NAMESPACE package with no `__init__.py`, so
`from tools.model_output_contract import ...` is CAPTURABLE by any regular package named `tools` earlier on
sys.path — it would import a stranger and read HEALTHY-LOOKING WRONG functions. A sibling directory placed ahead of
the rest, then a flat name, cannot be captured that way, and it keeps `tools/_eval_counts.py` (which loads the
harness BY PATH through importlib) working.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

#: The same sibling-first path rule the harness applies, so this module imports identically whether it is reached
#: as `python3 tools/model_eval_suite.py` (sys.path[0] == tools/), as `python3 tools/model_output_contract.py`, or
#: loaded by path through importlib. A module that only imports in one of those three ways is a module whose
#: controls can be run in one way.
_HERE = str(Path(__file__).resolve().parent)
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from eval_grading import ROOT  # noqa: E402  (ONE home for the repository root, C21)

#: THE OUTPUT CONTRACT'S REFUSAL WORD (D-3421). A model whose payload carries no thinking control has not been
#: measured under the declared condition — it has been measured under its own chat template's default, which
#: nobody declared and which may be UNBOUNDED (the D-3418 shape: 2,444-3,634 reasoning tokens, no verdict object).
OUTPUT_CONTRACT_UNCONTROLLED = "UNCONTROLLED"

_OUTPUT_CONTRACT: dict[str, Any] | None = None


_ALIAS_MAP: dict[str, str] | None = None


def _control_alias_map() -> dict[str, str]:
    """The SERVED id -> CONTROL SUBJECT map, read from its ONE home (T-374, D-3209, C12).

    WHY A THINKING CONTROL IS NOT ABOUT THE STRING. The control is a property of the WEIGHTS and their chat
    template: `enable_thinking` reaches the same template whether the registration says `gpt-oss-20b-MXFP4-Q8` or
    `mlx-community--gpt-oss-20b-MXFP4-Q8`. The engine registers both (same bytes, two ids), so a membership test on
    the raw id admits one spelling and REFUSES the other for one model - MEASURED 2026-11-10 on 15 served ids.

    This tree had already ruled what that is (D-3209): a namespaced registration is an ALIAS of its canonical id,
    "same bytes - resolve, never fault", and the map lives at config/agent_context.yaml#parity_rule.alias_map,
    read by scripts/agent_context_probe.py. This function RESOLVES THROUGH THAT HOME and declares no second one.

    Raises:
        RuntimeError: the declaration is unreadable or carries no map. A silent empty map would refuse every
            namespaced id and look exactly like the defect the rule fixes, so it is a fault, never a default.
    """
    global _ALIAS_MAP
    if _ALIAS_MAP is not None:
        return _ALIAS_MAP
    path = ROOT / "config" / "agent_context.yaml"
    try:
        import yaml  # lazy: optional dependency, config-first (C12)

        rule = ((yaml.safe_load(path.read_text(encoding="utf-8")) or {}).get("parity_rule") or {})
    except Exception as exc:  # noqa: BLE001 — re-raised with its home named, never swallowed
        raise RuntimeError("parity_rule unreadable at " + str(path) + ": "
                           + type(exc).__name__ + " " + str(exc)[:120]) from exc
    raw = rule.get("alias_map")
    if not isinstance(raw, dict) or not raw:
        raise RuntimeError("config/agent_context.yaml#parity_rule.alias_map is absent or empty - an alias rule that "
                           "silently reads as empty would REFUSE every namespaced id (T-374/D-3209)")
    _ALIAS_MAP = {str(k): str(v) for k, v in raw.items()}
    return _ALIAS_MAP


def control_subject(model: str, aliases: dict[str, str] | None = None) -> str:
    """The SUBJECT a thinking control is looked up against: the canonical id an alias resolves to (T-374).

    Used at EVERY site that asks "is a control declared for this id?" - the admission contract, the generation
    fingerprint and the payload builder - because a rule applied at one site and not the others is worse than no
    rule: the draw would be ADMITTED while the payload went out UNCONTROLLED (a false green).
    """
    table = _control_alias_map() if aliases is None else aliases
    return str(table.get(model, model))


def _output_contract_policy() -> dict[str, Any]:
    """Read the declared output contract from config/eval_integrity.yaml (C12: the switch is config, not a literal).

    WHY A SWITCH AND NOT A CONSTANT. This rule decides whether a multi-hour draw happens at all, so turning it off
    must be a DECLARED act with a reason in writing rather than a code edit — and an unreadable block must RAISE,
    because a contract that silently disables itself is the C16 silent-error shape wearing a default's clothes (the
    same rule `_harness_budget` applies to the truncation-retry policy in the harness that reads this module).

    Returns:
        The policy dict with keys enabled, decision, bug, declaration_home.

    Raises:
        RuntimeError: the block is unreadable, or declares no `enabled` switch — a contract with no switch cannot
            be turned off by a person and cannot be trusted by a gate.
    """
    global _OUTPUT_CONTRACT
    if _OUTPUT_CONTRACT is not None:
        return _OUTPUT_CONTRACT
    path = ROOT / "config" / "eval_integrity.yaml"
    try:
        import yaml  # lazy: optional dependency, config-first (C12)

        declared = (yaml.safe_load(path.read_text(encoding="utf-8")) or {}).get("output_contract") or {}
    except Exception as exc:  # noqa: BLE001 — re-raised, never swallowed
        raise RuntimeError("output_contract unreadable at " + str(path) + ": "
                           + type(exc).__name__ + " " + str(exc)[:120]) from exc
    if not isinstance(declared, dict) or "enabled" not in declared:
        raise RuntimeError("config/eval_integrity.yaml#output_contract declares no `enabled` switch — a contract "
                           "with no switch cannot be turned off by a person, so a gate must not trust it")
    policy: dict[str, Any] = {
        "enabled": bool(declared.get("enabled")),
        "decision": str(declared.get("decision") or "?"),
        "bug": str(declared.get("bug") or "?"),
        "declaration_home": str(declared.get("declaration_home")
                                or "config/pipeline_config.yaml#models.verifier"),
    }
    _OUTPUT_CONTRACT = policy
    return policy


def output_contract_admission(model: str, *, controls: tuple,
                              aliases: dict[str, str] | None = None,
                              model_kwargs: dict | None = None) -> dict[str, Any]:
    """Decide, from the payload `call_ex` will ACTUALLY send, whether `model` may be drawn at all (D-3421).

    PURE on purpose: no model is loaded, no request is made, and the levers are passed IN, so the rule can be driven
    with hand-computed answers by the harness's `_selftest` and mutated by config/rail_mutations.yaml (D-2676
    clauses ii and iv). Only the policy SWITCH is read from config, and only on the refusal path or when the switch
    is off.

    The three states are `off` (a template lever is sent), `bounded` (an explicit thinking_budget is sent) and
    `UNCONTROLLED` (neither). The last is a REFUSAL, not a low score: the model would be measured under its own chat
    template's default, and where that default is unbounded the declared answer budget is spent reasoning instead of
    answering (MEASURED, D-3418). A prompt prefix is NOT a control even when it is declared — the call site's own
    comment says the prefix alone is not enough (BUG-262), and a hint cannot bound a template.

    `max_tokens` is deliberately absent: the budget is declared per tier (config/r5_review_gate.yaml#tiers), and a
    contract that also carried one would be a second home for that number (C12).

    Args:
        model: model id as served by oMLX.
        controls: the tuple `_verify_config()` returns — (reasoning_off, reasoning_prefix, chat_kwargs,
            thinking_budget, thinking_off).
        aliases: the SERVED id -> SUBJECT map; defaults to the declared home. An alias is resolved BEFORE any
            control is looked up, so one weight-set cannot be admissible under one spelling and refused under
            another (T-374, D-3209).
        model_kwargs: a PER-SUBJECT template contract, when the declared home carries one for this subject
            (pipeline#VERIFY_CHAT_TEMPLATE_KWARGS_MODELS, BUG-1714). OPTIONAL AND ADDITIVE: absent means "this
            subject is judged by the five-element tuple alone", so every existing caller and control keeps its
            answer. A payload that sends it is CONTROLLED by definition - the argument that matters is not which
            lever, but whether a lever reaches the template at all.

    Returns:
        {"admissible": bool, "thinking": "off" | "bounded" | "UNCONTROLLED", "subject": str, "reason": str | None}.
    """
    #: C16/D-3421: the five-element contract is DECLARED in the docstring and ENFORCED here. A bare unpack of a
    #: wrong-length tuple raises `ValueError: not enough values to unpack` from inside a pure rule — an error that
    #: names neither the contract nor the producer. R5 review 2026-11-23 (gpt-oss-20b, digest 5f1ab67a5a30be56)
    #: REJECTED the file for exactly this shape, so the refusal is made explicit rather than left to the interpreter.
    if not isinstance(controls, (tuple, list)) or len(controls) != 5:
        raise ValueError(
            "output_contract_admission: `controls` must be the FIVE-element tuple (reasoning_off, reasoning_prefix, "
            "chat_kwargs, thinking_budget, thinking_off) that the verifier's `_verify_config()` returns; got "
            f"{type(controls).__name__} of length {len(controls) if hasattr(controls, '__len__') else 'n/a'}"
        )
    reasoning_off, _reasoning_prefix, chat_kwargs, thinking_budget, thinking_off = controls
    subject = control_subject(model, aliases)
    #: BUG-1714: a declared PER-SUBJECT contract reaches this subject's template, so the draw is controlled. The
    #: STATE is read from the keys, not assumed: a contract that carries a budget is `bounded`, anything else is `off`.
    #: Naming it `off` universally would be the false field this whole gate exists to prevent.
    if model_kwargs:
        return {"admissible": True,
                "thinking": "bounded" if "thinking_budget" in model_kwargs else "off",
                "subject": subject, "reason": None, "lever": "chat_template_kwargs_models"}
    sends_kwargs = bool(chat_kwargs) and (subject in reasoning_off or subject in thinking_off)
    sends_budget = thinking_budget is not None and subject in reasoning_off
    if sends_kwargs or sends_budget:
        out: dict[str, Any] = {"admissible": True, "thinking": "bounded" if sends_budget else "off",
                               "subject": subject, "reason": None}
        if subject != model:
            # The RESOLUTION is reported, not hidden: a reader must be able to see that the draw was admitted on
            # the canonical id's control rather than on a declaration for the namespaced string (T-374).
            out["resolved_from"] = model
        return out
    policy = _output_contract_policy()
    if not policy["enabled"]:
        # The switch off is a DECLARED act: the draw runs, and the row's own cfg_fp still identifies what was sent.
        return {"admissible": True, "thinking": OUTPUT_CONTRACT_UNCONTROLLED, "subject": subject, "reason": None}
    reason = ("no thinking control reaches " + model
              + ("" if subject == model else " (alias of " + subject + ")")
              + ": the payload carries neither chat_template_kwargs nor "
              "thinking_budget, so its chat template's own default applies. Where that default is UNBOUNDED the "
              "declared answer budget is spent reasoning and the response carries no answer object (MEASURED, "
              "Seed-OSS-36B 2026-11-09: 2,444-3,634 reasoning tokens, finish_reason 'stop', 0 verdict objects on "
              "4 of its 19 answered rows). A prompt prefix alone is not a control (BUG-262). Declare one at "
              + policy["declaration_home"] + " BEFORE the draw (" + policy["decision"] + ").")
    return {"admissible": False, "thinking": OUTPUT_CONTRACT_UNCONTROLLED, "subject": subject, "reason": reason}
