#!/usr/bin/env python3
"""Model evaluation suite — standard benchmarks + capability suites, all via oMLX.

Two layers, one harness, one table:

  STANDARD (frozen in governance/evalsets/*.jsonl, fetched by tools/fetch_evalsets.py)
    gsm8k        grade-school math reasoning        numeric exact match
    math500      hard competition math              numeric exact match
    mmlu_pro     broad knowledge + reasoning        multiple choice
    humaneval    code generation, light             unit tests
    mbpp         code generation, light             unit tests
    ifeval       instruction following              rule-based verifiers
    hotpot_qa    multi-hop research/synthesis       answer containment

  CAPABILITY (generated deterministically in-process, seed-fixed)
    niah          long-context retrieval @ 4k/16k/32k   needle exact match
    lc_reasoning  reasoning with facts buried at 16k    numeric exact match
    toolcalling   multi-turn tool use w/ JSON schemas   tool + arg match
    planning      strategic constraint planning        numeric exact match
    hardcode      algorithmic coding w/ hidden tests    unit tests
    reviewing     seeded-bug + false-claim detection    keyword match
    stability     same 10 items x3                      self-agreement

Every call goes through oMLX HTTP at temperature 0.0 with a per-suite system
prompt that is byte-identical across models (fairness). Results append to a
checkpoint JSONL so the run is resumable after any crash.

Usage:
  python3 tools/model_eval_suite.py --models M1 M2 --suites gsm8k mbpp
  python3 tools/model_eval_suite.py --models-file governance/eval_models.txt
"""


from __future__ import annotations

import argparse
import hashlib
import inspect
import json
import re
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import requests

# THE LAYERING (T-221/BUG-746). This module is the TOP of three, and the direction is one-way:
#     eval_grading (constants + graders)  <-  eval_seat_fixtures (the three T-313 seat fixtures)
#                                        <-  eval_suites (the other fixtures)  <-  model_eval_suite (this harness)
# It was split because it stood at 110,830 bytes against the declared deep-tier review cap of 100,000
# (config/r5_review_gate.yaml#deep.max_source_chars): an oversized file can never carry a whole-file R5
# APPROVE, so every change to it was unlandable (BUG-746).
#
# A FLAT SIBLING IMPORT, deliberately (BUG-875): `tools/` is a NAMESPACE package with no __init__.py, so
# `from tools.eval_grading import ...` is CAPTURABLE by any regular package named `tools` earlier on
# sys.path - it would import a stranger and read HEALTHY-LOOKING WRONG functions. A sibling directory
# placed ahead of the rest, then a flat name, cannot be captured that way. It also keeps
# `tools/_eval_counts.py` working, which loads THIS file by path through importlib.
_HERE = str(Path(__file__).resolve().parent)
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from eval_grading import CKPT, ROOT, _append_jsonl, _normalise_message  # noqa: E402
from eval_suites import OPT_IN_SUITES, RETIRED_MODELS, SUITES  # noqa: E402,F401

# ROOT ON sys.path AT IMPORT TIME, not lazily (BUG-1359). `_verify_cfg()` appends it under BUG-1128 so that a
# run launched from temp/ cannot change the config fingerprint — but that fix landed INSIDE one reader, and the
# INTERPRETER preflight (D-3145/BUG-1131) runs EARLIER, from main(), and imports `pipeline.pipeline_paths`
# itself. Invoked exactly as documented — `python3 tools/model_eval_suite.py` — sys.path[0] is `tools/`, so that
# import raised ModuleNotFoundError, the preflight reported only "could not read the interpreter declaration",
# and the two invariants it exists to enforce (`cannot import` -> refuse to run) were never evaluated. A gate
# that cannot read its own declaration is the class this repository keeps paying for: it does not fail, it
# prints. Appending at import time is the same one home as BUG-1128's, moved to where every reader inherits it.
if str(ROOT) not in sys.path:
    sys.path.append(str(ROOT))

# RE-EXPORTED FOR BACKWARDS COMPATIBILITY, not used here: the split refactors the FILE, never its
# published surface. `from model_eval_suite import SUITES, call` is used by scripts/suite_budget_probe.py,
# scripts/omlx_raw_dump.py and tools/bench_preflight.py, and the graders keep resolving from here so no
# caller has to learn that a lower layer moved.
from eval_grading import (  # noqa: E402,F401
    _load_jsonl,
    _make_discipline_grader,
    _norm_answer,
    _usable_letter_gold,
    _usable_numeric_gold,
    extract_code,
    grade_code,
    grade_contains,
    grade_ifeval,
    grade_letter,
    grade_numeric,
    run_code_tests,
)
from eval_suites import grade_abstain, make_delegation_grader  # noqa: E402,F401

# THE OUTPUT CONTRACT IS ITS OWN MODULE (T-221/BUG-746, split 2026-11-10). "May this model be drawn at all?" and
# "what will this run send?" are two questions, and only the first changes when a model family does. Extracting it
# also keeps THIS file inside the deep-tier review cap that T-374 pushed it past: a source over the cap can never
# carry a whole-file R5 APPROVE, so every change to it would be unlandable (the BUG-746 wall). One-way layering:
#     eval_grading  <-  eval_suites  <-  model_output_contract  <-  this harness
from model_output_contract import (  # noqa: E402
    _output_contract_policy,
    control_subject,
    output_contract_admission,
)

# THREE IMPORTS LEFT WITH THE CONTROLS (2026-11-10, T-111/T-221): `OUTPUT_CONTRACT_UNCONTROLLED`,
# `_control_alias_map` and the `model_output_contract` module itself were here only for the selftest, which now
# lives in tools/model_eval_suite_controls.py and imports them itself - so it still reaches the module CACHE that
# the switch control drives. An import kept for a caller that no longer lives here is a re-export nobody reads.

URL = "http://127.0.0.1:11435/v1/chat/completions"
KEY = "sk-maxwell-local"

# BUG-1526/D-3313 — THE HARNESS HOLDS A POWER ASSERTION WHILE IT MEASURES. MEASURED 2026-11-16: a 493 s
# reviewing_verdict draw was run in the background and the machine idle-slept through the sitting; the run survived
# but the SESSION did not, and an interrupted measurement is not a shorter one - the remaining rows resume against a
# clock, an engine and a worktree that all moved (the D-3273 shape: a verdict with a hole the receipt cannot see).
# `config/rail_registry.yaml#keep_awake` had declared `caffeinate -dimsu -w <pid>` since D-3313, but only the LADDER
# and two hand-rolled pipeline probes ever read it — the act that runs LONGEST (a re-bench is 1,142-1,288 s) held
# nothing. One reader now: scripts/lib/keep_awake.py (imported INSIDE main, because `tools/` is sys.path[0] here and
# the repo root arrives with eval_grading). An absent declaration prints a NOTE and never a default, and the
# assertion is bound to THIS pid, so it cannot outlive the run even if the run is killed.




def _harness_budget() -> dict[str, Any]:
    """Return the truncation-retry policy declared in config/eval_integrity.yaml (C12: no numbers here).

    WHY a retry exists at all (BUG-1114, opened 2026-10-30): oMLX reports, per response, whether the
    answer ended (`finish_reason='stop'`) or ran out of room (`finish_reason='length'`). This harness
    read only the text, so a response cut off mid-JSON was graded as a WRONG ANSWER. MEASURED basis:
    Ornith-1.5-35B-A3B-REAP-19B, suite plan_quality, 2026-10-27 — 17 of its 25 stored preds end
    mid-sentence at the 900-token cell budget, and the cell was recorded acc=0.4167, a capability
    verdict manufactured by the budget (the BUG-262/BUG-263 class, now with a receipt).

    The retry escalates the budget for the ITEM ONLY. The cell budget every model is measured at is
    UNCHANGED, so output budget never becomes a quality signal and cross-model comparability holds.
    An item still truncated at the ceiling counts as a FAILURE (flagged `truncated`), NOT as an
    excluded row: exclusion removes failures from the denominator, so a model that truncates on its
    hard items would be scored on its easy ones alone — accuracy inflated by arithmetic rather than
    by capability (R5 reviewer finding, 2026-10-30). `truncation_is_na` re-enables exclusion,
    defaults FALSE, and must not be set true without a written reason.

    The policy is read ONCE per process on purpose: one run must be measured under one rule, or rows
    written minutes apart are not comparable. A config edit takes effect on the NEXT run.

    Returns:
        The policy dict with keys truncation_retries, retry_multiplier, ceiling_max_tokens,
        truncation_is_na.

    Raises:
        RuntimeError: the policy block is unreadable. A measurement policy that silently defaults is
            the silent-error shape C16 refuses — the caller must know which rule it measured under.
    """
    global _BUDGET_POLICY
    if _BUDGET_POLICY is not None:
        return _BUDGET_POLICY
    policy: dict[str, Any] = {"truncation_retries": 2, "retry_multiplier": 2.0,
                              "ceiling_max_tokens": 8192, "truncation_is_na": False}
    path = ROOT / "config" / "eval_integrity.yaml"
    try:
        import yaml  # lazy: optional dependency, config-first (C12)

        declared = (yaml.safe_load(path.read_text(encoding="utf-8")) or {}).get("harness_budget") or {}
    except Exception as exc:  # noqa: BLE001 — re-raised, never swallowed
        raise RuntimeError("harness_budget unreadable at " + str(path) + ": "
                           + type(exc).__name__ + " " + str(exc)[:120]) from exc
    for key in policy:
        if key in declared:
            policy[key] = declared[key]
    _BUDGET_POLICY = policy
    return policy


_BUDGET_POLICY: dict[str, Any] | None = None

_VERIFY_CFG: tuple | None = None
# BUG-1128: WHY the generation config could not be resolved, or None when it was. Carried into every gate
# verdict so an unknown IDENTITY is never read as a model verdict (D-3034 / C16).
_VERIFY_CFG_FAULT: str | None = None


def generation_config_state() -> str:
    """`resolved`, or `DEGRADED: <reason>` - the state of the measurement identity (BUG-1128)."""
    _verify_config()
    return "resolved" if _VERIFY_CFG_FAULT is None else "DEGRADED: " + _VERIFY_CFG_FAULT


def engine_version() -> str | None:
    """THE RULER THIS VERDICT WAS MEASURED UNDER (BUG-1515 limb (a)).

    WHY A GATE ROW NEEDED THIS. A QUALIFIED seat welds two measurements together: a SPEED cell (a calibration
    receipt, keyed to chip + engine version since D-3179, so an upgrade drops the population BY NAME) and an
    ACCURACY cell (this row). MEASURED 2026-11-15: 32 r5 rows and 24 plan_quality rows, and NOT ONE carried the
    engine, while 97 speed receipts were invalidated on the 0.7.3 -> 0.8.0rc1 upgrade in the same breath. So a
    reader could not tell a gate measured by the live engine from one measured by the engine before it, and
    `gate=True` silently welded a current speed cell to a stale accuracy cell.

    READ THROUGH THE ONE HOME, never re-typed here (D-3034): `scripts/hardware_calibrate.py#detect` resolves the
    engine version from `config/hardware_profile.yaml#detect.paths` (the app bundle's own Info.plist), which is the
    same resolver every receipt uses. A second plist reader would be the one-fact-two-homes defect inside the
    instrument that exists to detect it.

    None is a RECORDED VALUE, not a silence: the row carries `"engine": null` and the reader reports an UNNAMED
    RULER (C16: a fact that cannot be read is printed, never omitted and never fabricated).
    """
    try:
        from scripts.hardware_calibrate import (  # noqa: PLC0415 - deferred: keeps tools/ importable alone
            _cfg,
            detect,
        )

        return str(detect(_cfg()).get("engine_version") or "") or None
    except (ImportError, OSError, AttributeError, KeyError, SystemExit, ValueError):
        return None


def _verify_config() -> tuple:
    """The generation levers this harness applies per model, resolved ONCE from config.

    BUG-1112 made the generation config part of a measurement's identity (cfg_fp). That identity must be
    computable BEFORE a call — so `_done_keys` and the gate filter can know it without sending a request — AND
    equal to what `call_ex` actually sends. It is therefore resolved by ONE helper, not two places that can
    drift. Resolved from pipeline_paths (config-driven, never hardcoded, C12) and fallible only when that
    config is absent, in which case every lever is empty and cfg_fp is the bare-config fingerprint (the same
    value every bare-config call shares, so those rows still pool with each other).
    """
    global _VERIFY_CFG, _VERIFY_CFG_FAULT
    if _VERIFY_CFG is not None:
        return _VERIFY_CFG
    # LAUNCH-SHAPE INDEPENDENCE (BUG-1128): `pipeline` lives at ROOT. A launcher under temp/ - or any run whose
    # sys.path[0] is not the repo root - could not import it, so every lever silently resolved EMPTY and cfg_fp
    # changed with the LAUNCHER instead of with the measurement (measured: e3fe903f from one shape, 0691c43a
    # from another, same rows). ROOT is __file__-derived; `append` keeps the lowest priority, so this cannot
    # shadow a stdlib or site-package module.
    if str(ROOT) not in sys.path:
        sys.path.append(str(ROOT))
    try:
        # BUG-875 (capturable by construction): `pipeline` has no __init__.py, so PEP 420 lets a third-party
        # distribution that ships a REGULAR `pipeline` package win over this repo's namespace portion - and every
        # lever would then resolve against a stranger's config while the fingerprint looked healthy. The ORIGIN is
        # therefore checked, not assumed (D-3034). A wrong-but-healthy identity is worse than a degraded one.
        import pipeline as _pipeline_pkg  # noqa: PLC0415 — deliberately the same lazy boundary
        from pipeline.pipeline_paths import (  # config-driven, never hardcoded
            VERIFY_CHAT_TEMPLATE_KWARGS,
            VERIFY_REASONING_OFF_MODELS,
            VERIFY_REASONING_OFF_PREFIX,
            VERIFY_THINKING_BUDGET,
            VERIFY_THINKING_OFF_MODELS,
        )
        portions = [str(Path(p).resolve()) for p in list(getattr(_pipeline_pkg, "__path__", []))]
        if str((ROOT / "pipeline").resolve()) not in portions:
            raise ImportError("'pipeline' did not resolve to this repo: portions=" + str(portions))
        _VERIFY_CFG_FAULT = None
    except Exception as exc:  # noqa: BLE001 — harness must still run, but NEVER silently (C16)
        # A degraded identity is not a model result. It is recorded, printed, and carried into the gate verdict.
        _VERIFY_CFG_FAULT = type(exc).__name__ + ": " + str(exc)[:160]
        print("GENERATION CONFIG UNRESOLVED (" + _VERIFY_CFG_FAULT + "): every generation lever resolves EMPTY, "
              "so cfg_fp is the BARE-config fingerprint. Rows measured with levers are not identifiable and "
              "every gate verdict is marked DEGRADED (BUG-1128).", flush=True)
        VERIFY_REASONING_OFF_MODELS = set()
        VERIFY_REASONING_OFF_PREFIX = ""
        VERIFY_CHAT_TEMPLATE_KWARGS = None
        VERIFY_THINKING_BUDGET = None
        VERIFY_THINKING_OFF_MODELS = set()
    _VERIFY_CFG = (VERIFY_REASONING_OFF_MODELS, VERIFY_REASONING_OFF_PREFIX,
                   VERIFY_CHAT_TEMPLATE_KWARGS, VERIFY_THINKING_BUDGET, VERIFY_THINKING_OFF_MODELS)
    return _VERIFY_CFG


def _gen_cfg_fp(model: str) -> str:
    """Fingerprint the generation config this harness will send for `model` (BUG-1112).

    A checkpoint row's measurement identity was (model, suite, id) only, so a row measured BEFORE a generation
    lever was applied (thinking-off, chat_template_kwargs, thinking_budget, response_format) pooled with a row
    measured AFTER it — the same id, a DIFFERENT instrument. The fp makes the generation config part of
    identity so pre-fix and post-fix rows can never pool. `max_tokens` is deliberately NOT in the fp: the budget
    is a retry lever (BUG-1114), not a quality signal, and escalation must not change a row's identity. The fp
    is the first 16 hex of the sha256 of the generation config the request actually carries.
    """
    reasoning_off, _, chat_kwargs, thinking_budget, thinking_off = _verify_config()
    subject = control_subject(model)          # T-374: the fingerprint must describe what will ACTUALLY be sent
    cfg: dict[str, Any] = {"temperature": 0.0, "chat_template_kwargs": None,
                           "thinking_budget": None, "response_format": None}
    if subject in reasoning_off and chat_kwargs:
        cfg["chat_template_kwargs"] = chat_kwargs
    if subject in reasoning_off and thinking_budget is not None:
        cfg["thinking_budget"] = thinking_budget
    if subject in thinking_off and chat_kwargs:
        cfg["chat_template_kwargs"] = chat_kwargs
    return hashlib.sha256(json.dumps(cfg, sort_keys=True, default=str).encode("utf-8")).hexdigest()[:16]


_IFP_CACHE: dict[str, str | None] = {}


class IdentityTrap(RuntimeError):
    """A grader closes over a HASH-ORDERED container, so its identity would vary per process (BUG-1391).

    Raised, never repaired: a set in a closure is either ORDER-IRRELEVANT - and then the one-line remedy is a sorted
    tuple - or ORDER-DEPENDENT, which makes the grader NON-DETERMINISTIC, a worse defect than an unstable digest.
    Canonicalising it to a sorted list would hand a STABLE identity to a possibly non-deterministic grader, and a
    false identity is more dangerous than an unstable one: the unstable one re-measures, the false one pools.
    """


#: How deep the closure scan reads. Bounded because a closure cell can hold an arbitrarily nested structure and a
#: self-referential one would otherwise recurse for ever; six levels covers every shape a grader in this tree uses.
_IDENTITY_SCAN_DEPTH = 6


def _hash_ordered_paths(value: Any, path: str = "", depth: int = 0) -> list[str]:
    """Every path inside `value` that reaches a set/frozenset - the containers whose str() order is hash-random.

    WHY RECURSIVE AND NOT A TOP-LEVEL isinstance. `str({'allowed': {'a', 'b'}})` is just as hash-ordered as
    `str({'a', 'b'})` and is a shape graders plausibly hold (item id -> allowed names). A top-level check would admit
    it and the trap would survive the guard, which is the failure mode a guard exists to prevent.
    """
    if depth > _IDENTITY_SCAN_DEPTH:
        return []
    if isinstance(value, (set, frozenset)):
        return [path or "<cell>"]
    found: list[str] = []
    if isinstance(value, dict):
        for key, inner in value.items():
            # a STRING key is shown QUOTED so the path reads as Python and cannot be confused with an index
            step = repr(key) if isinstance(key, str) else str(key)
            found += _hash_ordered_paths(inner, path + "[" + step + "]", depth + 1)
    elif isinstance(value, (list, tuple)):
        for i, inner in enumerate(value):
            found += _hash_ordered_paths(inner, path + "[" + str(i) + "]", depth + 1)
    return found


def _grader_identity(grader: Callable[[str], tuple[bool, str]]) -> dict[str, Any]:
    """Describe WHAT a grader is: its source PLUS the values it closes over.

    Source alone is not enough, and that is the whole point of BUG-1123. `make_grader(want)` returns a
    closure whose source text is byte-identical for every item in its suite, so editing the KEYS it
    compares against (SUMM_KEYS, the accepted-answer sets, a gold list) leaves the source untouched and a
    source-only digest says nothing changed. The free variables carry the data that decides the verdict,
    so they are part of the identity.
    """
    ident: dict[str, Any] = {}
    try:
        ident["src"] = inspect.getsource(grader)
    except (OSError, TypeError):
        ident["src"] = "unavailable:" + str(getattr(grader, "__qualname__", "?"))
    freevars = getattr(getattr(grader, "__code__", None), "co_freevars", ()) or ()
    cells = getattr(grader, "__closure__", None) or ()
    captured: dict[str, Any] = {}
    for name, cell in zip(freevars, cells):
        try:
            captured[str(name)] = cell.cell_contents
        except ValueError:  # an empty cell is a real state; record it rather than skip it (C16)
            captured[str(name)] = "<empty cell>"
    ident["captured"] = captured
    # BUG-1391, AND IT FAILS CLOSED HERE RATHER THAN DOWNSTREAM. MEASURED 2026-11-10, twice in four fixtures: a
    # frozenset in a closure cell made the SAME bytes fingerprint 3f194e2a54fd08be / a4a1238d9e7e9497 /
    # ed83fa82e20c67a0 under PYTHONHASHSEED 1 / 99999 / random, because string hashing is randomised per process and
    # the payload is serialised with `default=str`. An instrument that re-fingerprints on every launch orphans every
    # stored row on every run - BUG-1123's exact waste, reached through BUG-1123's own mechanism. Both occurrences were
    # caught because the author remembered; a third would not be.
    traps = [(name, p) for name, value in captured.items() for p in _hash_ordered_paths(value)]
    if traps:
        raise IdentityTrap(
            "grader closure holds a HASH-ORDERED container, so its identity varies per process and every stored row "
            "of this suite would be re-measured on every launch (BUG-1391). Cell(s): "
            + ", ".join("'" + name + "'" + ("" if p == "<cell>" else p) for name, p in traps)
            + ". The one-line remedy is a sorted tuple at the site: `tuple(sorted(...))`, building any set INSIDE the "
            "grader if a membership test needs one. Do not canonicalise this away - a dict or list holding a set is "
            "the same defect, and a grader that ITERATES a set is non-deterministic rather than merely unstable.")
    return ident


#: THE FENCE ID IS NOT PART OF WHAT IS JUDGED, SO IT IS NOT PART OF THE INSTRUMENT'S IDENTITY (BUG-1541).
#: `scripts/lib/research_envelope.py#fence` mints a RANDOM nonce per call BY DECLARED DESIGN ("a declared nonce is a
#: published one") and `scripts/r5_code_review.py` passes none, so once T-457 made the fixture INVOKE production the
#: reviewer's material carried a fresh id on every process. MEASURED 2026-11-16, three runs of `_instrument_fp` in a
#: row: 4f0f4ed2c17f3f59 / a040f836a2b58e6b / 356b107aba43c115 - an identity that re-rolls per launch, so every
#: stored row is `older_instrument` on the next run and NO published ifp (996259aa/0fa7abf0/725dfe19/1dfc9edde) can be
#: reproduced. The nonce is a per-call SECURITY property of the envelope, not a semantic property of the measurement,
#: so it is normalised AT THE IDENTITY and never in the bytes the reviewer is handed - the fence stays unpredictable.
FENCE_ID_RE = re.compile(r'(id=")[0-9a-fA-F]{8,64}(")')
IDENTITY_NONCE = "<nonce>"


def _identity_material(value: Any) -> Any:
    """The material AS IDENTITY: the declared-irrelevant fence nonce replaced by a placeholder (BUG-1541).

    A non-string is returned unchanged - this normalises ONE known per-call value and nothing else. A second volatile
    element in the material is not silently absorbed here; it is caught by the double-build check in
    `_instrument_fp`, which refuses the suite instead of publishing an identity that re-rolls.
    """
    if not isinstance(value, str):
        return value
    return FENCE_ID_RE.sub(lambda m: m.group(1) + IDENTITY_NONCE + m.group(2), value)


def _instrument_fp(suite: str) -> str | None:
    """sha256[:16] of the INSTRUMENT a suite measures with — its items AND its graders (BUG-1123).

    WHY this exists: a checkpoint row's identity was (model, suite, id) plus the GENERATION config (cfg_fp,
    BUG-1112). Neither the fixture's MATERIAL nor its GRADER was in the identity, so a row measured under a
    superseded instrument lived on forever: `_done_keys` never re-measures a measured (model, suite, id),
    and a gate pooled it as if it had been measured today. MEASURED receipt (2026-10-30): gemma-4-E4B's
    summ_extractive rows recorded 1/20 under the first-draft exact-phrase grader while the corrected grader
    scores the SAME stored predictions 17/20 — 16 of 20 rows disagreed with themselves.

    The digest covers, per item: id, system prompt, user material, declared cell budget, stability key, and
    a behavioural description of the grader (source + closed-over values). Changing ANY of them re-measures
    the suite instead of pooling two different instruments behind one number.

    Returns None when the suite cannot be built in this module (a frozen eval-set, or a builder that needs
    the network). Identity is then exactly what it was, so an unfingerprintable suite is never gratuitously
    re-measured — but it also cannot claim instrument-level identity, which is reported, never assumed.
    """
    # BUG-1129: the cache is keyed by the suite NAME. A caller that passes a built item LIST used to get
    # `TypeError: unhashable type: 'list'` from the dict lookup below, which reads like a broken instrument
    # rather than a wrong argument. The contract is stated where it is enforced.
    if not isinstance(suite, str):
        raise TypeError("_instrument_fp takes the suite NAME (str), not its built item list - pass e.g. "
                        "'reviewing_verdict'; got " + type(suite).__name__)
    if suite in _IFP_CACHE:
        return _IFP_CACHE[suite]
    builder = SUITES.get(suite)
    fp: str | None = None
    if builder is not None:
        try:
            def _identity_payload(built: list[dict[str, Any]]) -> list[dict[str, Any]]:
                """The identity payload of ONE build: the material with the declared-irrelevant nonce normalised."""
                payload = [{"id": str(it.get("id")), "system": _identity_material(it.get("system")),
                            "user": _identity_material(it.get("user")),
                            "max_tokens": it.get("max_tokens"), "stab_key": it.get("stab_key"),
                            "grader": _grader_identity(it["grader"])} for it in built]
                # BUG-1386: A DECLARED PER-REQUEST CEILING IS PART OF WHAT THE MEASUREMENT MEANS, so it enters the
                # identity - but ONLY when a suite declares one. The key is added conditionally because an
                # unconditional `null` would change every existing suite's payload and re-identify every stored row
                # (BUG-1123's exact failure). No suite declared a timeout before `lc_deep`, so no digest moves.
                for entry, it in zip(payload, built):
                    if it.get("timeout") is not None:
                        entry["timeout"] = int(it["timeout"])
                return payload

            payload = _identity_payload(builder())
            #: A FINGERPRINT THAT RE-ROLLS IS NOT AN IDENTITY (BUG-1541; BUG-1391's class reached through the
            #: MATERIAL instead of the grader). The payload is built TWICE and the two must agree, so a suite whose
            #: material embeds a clock, a fresh nonce or an unsorted container is a NAMED fault on the first launch
            #: instead of a silent re-measurement of everything (D-3273: the control runs whenever the instrument is
            #: fingered, which is the only place it cannot be forgotten).
            if _identity_payload(builder()) != payload:
                raise RuntimeError("instrument " + suite + ": the fingerprint payload is NOT STABLE across two "
                                   "builds in one process - two items or materials differ, so this suite has no "
                                   "identity and every stored row would be orphaned on the next launch (BUG-1541/"
                                   "BUG-1391). Find the volatile element (a nonce, a clock, an unsorted container "
                                   "serialised with default=str) and normalise it AT THE IDENTITY.")
            fp = hashlib.sha256(json.dumps(payload, sort_keys=True, default=str)
                                .encode("utf-8")).hexdigest()[:16]
        except IdentityTrap:
            # BUG-1391: A TRAP IN THE INSTRUMENT IS NOT AN UNFINGERPRINTABLE SUITE. The handler below deliberately
            # degrades to `fp = None` for a fixture that cannot be built here (a frozen eval-set, a builder needing
            # the network) - but `None` means "no instrument identity", which POOLS rows instead of separating them.
            # Reading a closure trap as that would turn a fail-closed guard into a silent loosening, so it propagates.
            raise
        except Exception as exc:  # noqa: BLE001 — narrowed to None and PRINTED, never swallowed
            print("INSTRUMENT FP UNAVAILABLE " + str(suite) + ": " + type(exc).__name__
                  + " " + str(exc)[:100], flush=True)
            fp = None
    _IFP_CACHE[suite] = fp
    return fp


def _row_key(model: str, suite: str, item_id: Any, cfg_fp: str, ifp: str | None,
             engine: str | None = None) -> str:
    """The ONE definition of a checkpoint row's identity: generation config (BUG-1112) + instrument (BUG-1123).

    `_done_keys`, the resume skip and the gate filter all key through this shape, so identity cannot mean one
    thing in one place and something else in another (C12 one-home discipline).

    The instrument component is the INSTRUMENT THE ROW WAS MEASURED WITH — the caller decides which: the stored
    row passes its own recorded ``ifp``, the run passes the CURRENT fixture's fingerprint. Passing the current
    fingerprint on both sides would make every old row look done (which is exactly the hole: a row cannot be
    judged by an instrument it never saw). A row recorded before this field existed carries ``unidentified`` and
    therefore re-measures once; a suite that cannot be fingerprinted keeps ``unidentified`` on both sides, so it
    is never gratuitously re-measured.

    BUG-1515 (2026-11-15): THE ENGINE IS THE FIFTH COMPONENT, and the reason is measured, not argued. The repo
    already treats an engine upgrade as invalidating SPEED receipts (97 dropped by name on 0.7.3 -> 0.8.0rc1) and
    never asked the same question of an ACCURACY row, so 56 gate rows measured by the OLD engine sat in the
    checkpoint looking DONE. MEASURED 2026-11-16: a re-bench run under the new engine printed "done in 25s, 0 new
    results" and `POPULATION_INCOMPLETE: pooled 0 of 24` - it measured NOTHING and would have re-stamped the old
    verdict with the new ruler, which is worse than leaving it stale (a stale measurement wearing current
    provenance). A row recorded before this field existed carries ``unrecorded`` and therefore re-measures ONCE,
    exactly like the ``unidentified`` instrument above. The default None keeps a caller that does not pass the
    engine honest: it is compared against a run that also does not, so it re-measures rather than matches.
    """
    return "|".join([str(model), str(suite), str(item_id), str(cfg_fp), str(ifp or "unidentified"),
                     str(engine or "unrecorded")])


def call_ex(model: str, system: str, user: str, max_tokens: int = 512,
            timeout: int = 900) -> dict[str, Any]:
    """POST one chat completion to oMLX and return the FULL reading, not only the text.

    Returns text, finish_reason, completion_tokens, prompt_tokens, max_tokens and reasoning_chars.
    finish_reason is the field this harness used to discard (BUG-1114): without it, an answer cut
    off by the budget and a wrong answer produced the same row.

    BUG-262 (2026-09-17): the production path suppresses reasoning for gpt-oss via
    VERIFY_REASONING_OFF_PREFIX ('Reasoning: low'). This harness did not, so on the n=20
    tool-calling run gpt-oss spent its 200-token budget on Harmony reasoning and produced
    ZERO parseable JSON in 20/20 rows — a format artifact scored as a model failure, the same
    class as the OptiQ 'no json' rows. The prefix is now applied here so the eval prompt matches
    the production prompt for the models the config declares reasoning-off.
    """
    reasoning_off, reasoning_prefix, chat_kwargs, thinking_budget, thinking_off = _verify_config()
    #: T-374 (owner ruling 2026-11-10): EVERY control test below reads the SUBJECT, never the raw spelling - the
    #: admission contract decides on the same subject, so a draw can never be admitted while its payload goes out
    #: uncontrolled. The payload's `model` stays the SERVED id, because that is what the server must load.
    subject = control_subject(model)
    if subject in reasoning_off and reasoning_prefix:
        system = reasoning_prefix + chr(10) + chr(10) + system
    payload: dict[str, Any] = {
        "model": model,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        "temperature": 0.0,
        "max_tokens": max_tokens,
    }
    # D2359/D-2962: gpt-oss reasoning must be suppressed the SAME way the production path does it
    # (pipeline/omlx_call.py). The prefix alone is NOT enough — the harness must also send
    # chat_template_kwargs and thinking_budget, or gpt-oss spends max_tokens on chain-of-thought
    # and returns an UNPARSED stub scored as a model failure (the BUG-262 class).
    if subject in reasoning_off:
        if chat_kwargs:
            payload["chat_template_kwargs"] = chat_kwargs
        if thinking_budget is not None:
            payload["thinking_budget"] = thinking_budget
    # Qwen-family candidates (config: verifier.thinking_off_models). Same oMLX lever as
    # D2359 — chat_template_kwargs is honoured per request — but WITHOUT the Harmony
    # prefix and WITHOUT thinking_budget, which mean nothing to a Qwen chat template.
    # Without this, a Qwen candidate spends its max_tokens on reasoning_content and the
    # grader sees an empty/JSON-less stub: the BUG-262 format artifact, scored as a
    # capability failure. That is exactly how the 2026-10-30 plan_quality 0.333 and
    # toolcalling NO_JSON rows were produced — a measurement fault, not a model verdict.
    if subject in thinking_off and chat_kwargs:
        payload.setdefault("chat_template_kwargs", chat_kwargs)
    r = requests.post(
        URL,
        headers={"Authorization": "Bearer " + KEY, "Content-Type": "application/json"},
        json=payload,
        timeout=timeout,
    )
    r.raise_for_status()
    data = r.json()
    choice = (data.get("choices") or [{}])[0]
    msg = choice.get("message") or {}
    usage = data.get("usage") or {}
    # BUG-265: content alone is not enough — a native tool call carries content="" .
    return {
        "text": _normalise_message(msg),
        "finish_reason": choice.get("finish_reason"),
        "completion_tokens": usage.get("completion_tokens"),
        "prompt_tokens": usage.get("prompt_tokens"),
        "max_tokens": max_tokens,
        "reasoning_chars": len(str(msg.get("reasoning_content") or "")),
        "cfg_fp": _gen_cfg_fp(model),
    }


def call(model: str, system: str, user: str, max_tokens: int = 512, timeout: int = 900) -> str:
    """Return ONLY the gradable text of one completion.

    A thin wrapper so every existing caller — including bench_preflight's probe_cell, which takes
    this function as a parameter — keeps its signature and behaviour. BUG-1114 moved the full
    reading into call_ex without changing this contract.
    """
    return call_ex(model, system, user, max_tokens=max_tokens, timeout=timeout)["text"]


def call_with_escalation(model: str, system: str, user: str, max_tokens: int,
                         timeout: int = 900) -> dict[str, Any]:
    """Measure one item, retrying a TRUNCATED answer with a larger budget (BUG-1114).

    A response whose finish_reason is 'length' did not answer: it was cut off. Scoring it as wrong
    turns an output-budget constant into a capability verdict — MEASURED on Ornith-1.5-35B-A3B-REAP-19B
    plan_quality 2026-10-27, where 17 of 25 stored preds end mid-sentence at the 900-token cell
    budget and the cell recorded acc=0.4167. The escalation is per ITEM, so the cell budget every
    model is measured at does not move and cross-model comparability holds.

    Args:
        model: model id as served by oMLX.
        system: system prompt (the reasoning/thinking lever is applied inside call_ex).
        user: the user turn.
        max_tokens: the cell's declared budget — the FIRST attempt, never silently changed.
        timeout: per-request timeout in seconds.

    Returns:
        The final reading dict from call_ex, plus `attempts` and `escalated` so the stored row shows
        whether the budget had to move and by how much.
    """
    policy = _harness_budget()
    budget = int(max_tokens)
    attempt = 0
    reading = call_ex(model, system, user, max_tokens=budget, timeout=timeout)
    while reading.get("finish_reason") == "length" and attempt < int(policy["truncation_retries"]):
        attempt += 1
        budget = min(int(round(budget * float(policy["retry_multiplier"]))),
                     int(policy["ceiling_max_tokens"]))
        reading = call_ex(model, system, user, max_tokens=budget, timeout=timeout)
    reading["attempts"] = attempt + 1
    reading["escalated"] = attempt > 0
    return reading


def _done_keys() -> set[str]:
    """Return the model|suite|id keys that count as DONE.

    Only rows with NO transport error count. A row whose err field is set (404,
    ConnectionError, timeout -- e.g. because oMLX was restarting mid-run) is a
    measurement we never took, so it must be retried on resume. Without this a
    transient outage gets baked in as a permanent model failure.
    """
    if not CKPT.exists():
        return set()
    keys = set()
    for line in CKPT.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.strip():
            continue
        try:
            d = json.loads(line)
        except Exception:
            continue
        if d.get("err"):
            continue
        # BUG-1114: an NA row (a truncated item the harness could not grade at any budget) is not a
        # measurement either — leaving it as "done" would freeze a budget fault in place forever.
        if d.get("na"):
            continue
        # BUG-1112: the generation config is part of a measurement's identity. A row written before a
        # generation lever was applied has no cfg_fp and is keyed `legacy`; a row written under the current
        # config is keyed by its fp. The two never collide, so a config fix re-measures instead of pooling.
        # BUG-1123: the FIXTURE and the GRADER are part of identity too (see `_row_key`). A row measured under
        # a superseded instrument is NOT done — otherwise that instrument's verdict is permanent (BUG-1041).
        fp = str(d.get("cfg_fp") or "legacy")
        keys.add(_row_key(str(d.get("model")), str(d.get("suite")), d.get("id"), fp, d.get("ifp"),
                        d.get("engine")))
    return keys


_CELL_STATUS: dict[str, str] = {}


def _probe_call(model: str, system: str, user: str, max_tokens: int = 512,
                timeout: int = 900) -> str:
    """Pre-flight probe entry point: the cell gate measures under the SAME budget rule as the run.

    WHY (BUG-1114 parity): the probe decides whether a cell is gradable, and it used the raw `call`
    with no escalation while the item loop now escalates a truncated answer. If the probe drifted
    from the loop, a cell could be declared NA for a truncation the loop would have recovered from —
    the harness/run divergence this file has already paid for once on the thinking lever.
    """
    return call_with_escalation(model, system, user, max_tokens=max_tokens, timeout=timeout)["text"]


def _cell_status(model: str, suite: str, items: list[dict]) -> str:
    """Pre-flight one (model, suite) cell with the suite's real budget (mechanism M1).

    WHY: this harness sends a request and grades the RESPONSE. It could not tell "the model is
    bad" from "the harness asked something the model could not answer", so an ungradable response
    was recorded as a wrong answer. BUG-262 (gpt-oss 0.00 toolcalling = missing reasoning-off
    prefix), BUG-263 (judge max_tokens=64 vs a reasoning model), BUG-257 (400 at ctx 32000 scored
    as 0) and the OptiQ run (31% "no json") are all that one bug. A cell that fails this probe is
    NA: it is skipped, never scored as 0.

    Args:
        model: model id as served by oMLX.
        suite: suite name.
        items: the built suite items (the first item supplies the real max_tokens/ctx_tokens).

    Returns:
        'VALID' when the cell can produce a gradable answer, else the failure classification.

    Raises:
        RuntimeError: the gate itself is unusable — a missing gate must not pass silently (C16).
    """
    key = model + "|" + suite
    if key in _CELL_STATUS:
        return _CELL_STATUS[key]
    try:
        import bench_preflight as bp

        cfg = bp.load_config()
        item = dict(items[0])
        item.setdefault("max_tokens", 512)
        # BUG-1386: the probe must measure under the SAME ceiling as the loop, or the cell is declared NA for a
        # truncation the loop would have recovered from (this file already paid for that divergence once, BUG-1114).
        cell_timeout = int(item.get("timeout", 900))

        def probe(m: str, s: str, u: str, mt: int = 512) -> str:
            return _probe_call(m, s, u, max_tokens=mt, timeout=cell_timeout)

        status = str(bp.probe_cell(cfg, model, suite, item, probe)["status"])
    except Exception as exc:
        raise RuntimeError("preflight gate unusable for " + key + ": " + type(exc).__name__ + " " + str(exc)[:120]) from exc
    _CELL_STATUS[key] = status
    return status


_GATE_CONFIG = ROOT / "config" / "r5_review_gate.yaml"
_GATE_RECEIPT = ROOT / "governance" / "r5_review_gate_bench.jsonl"
#: THE DECLARED DENOMINATOR VOCABULARY for a bench rate (BUG-1194). One implemented value, and any
#: other declared value is a NAMED fault (the `baseline` rule, same shape): a rate that does not say
#: what it is a rate OF is a number, and this repo has paid for that confusion twice.
RATE_UNIT = "of_gold_items"
_PLAN_GATE_CONFIG = ROOT / "config" / "plan_quality_gate.yaml"

#: THE CEILINGS A BENCH BLOCK MUST DECLARE, in the order their reasons are printed (D-3353). The order is the
#: order the first two were printed in before the rule was extracted, so no receipt's `reasons` list moved.
CEILING_KEYS = ("false_approve", "false_insufficient", "false_reject")

#: THE SECOND DIMENSION OF THE SAME RATES (T-458 / D-3529 limb 2). Every gold item carries `provenance.tier`
#: (T-362, and it selects the item's `why`), and until now NO reading of this gate ever read it. MEASURED
#: 2026-11-16 on the live instrument (ifp 725dfe197dda27ad): the pooled `false_approve` 0.1250 is the AVERAGE of
#: 0.0000 over the 12 authored-seeded REJECT-gold items and 0.2500 over the 12 buglog-reconstruction ones - a seat
#: that is clean on textbook defects and blind on provenance defects, reported as ONE number nobody can review.
#: The tier is FIXTURE DATA, not a declaration: the vocabulary belongs to the item, so it is read from the fixture
#: and a missing one is NAMED (`TIER_UNDECLARED`) rather than dropped - an item counted in no tier is how a pooled
#: rate quietly stops reconciling with the instrument it claims to measure (BUG-1194's shape, one axis over).
TIER_FIELD = "tier"
TIER_UNDECLARED = "undeclared"


def tier_gate_reasons(tier_rates: dict[str, dict[str, Any]], *, false_approve_ceiling: float,
                      min_gold_reject: int, model: str, incumbent: str | None) -> dict[str, Any]:
    """Apply the tier ceiling WHERE IT BINDS: a CANDIDATE must satisfy it, the INCUMBENT publishes the breach.

    WHY THIS IS NOT THE POOLED CEILING MOVED (D-3531, owner's word 2026-11-16 on BUG-1537). A pooled rate is an
    AVERAGE, and an average is the one statistic that cannot say which class failed: MEASURED on the first stable
    instrument (ifp de1cd9a9e74d2dd8, n=48) the pooled `false_approve` 0.0833 is 0.0000 over 12 authored-seeded
    REJECT-gold items and 0.1667 over 12 buglog-reconstruction ones - so the same seat both passes and fails,
    depending on which class is asked. Making the tier the VERDICT would put a 12-item ruler under every daily
    decision (one item = 0.0833 of resolution), and making the pooled rate the only reading loses the class. The
    declared resolution is that the two answer DIFFERENT questions: the daily verdict asks "is the seated model
    still inside its declared bounds" (a FACT about a model already in place), and promotion asks "may this model
    take the seat" (a CHOICE). A fact is certified on the declared pooled bound; a choice must survive the class
    that keeps biting. So the ceiling does not move - it is applied at the decision that can act on it.

    Args:
        tier_rates: per-tier readings as `_bench_gate` publishes them (n_gold_reject + false_approve per tier).
        false_approve_ceiling: the declared per-tier ceiling, read from config (never a literal here).
        min_gold_reject: the smallest REJECT-gold population a tier must hold to be asked at all.
        model: the model this verdict is about.
        incumbent: the seated model, read from the declared path, or None when this gate declares no seat.

    Returns:
        {"breaches": [...], "reasons": [...], "debt": [...], "skipped": [...], "applies": bool} where `reasons`
        refuses a promotion and `debt` is the SAME breach published for the incumbent, who is already seated.
    """
    breaches: list[str] = []
    skipped: list[str] = []
    for name, cell in sorted(tier_rates.items()):
        gold = int(cell.get("n_gold_reject") or 0)
        rate = cell.get("false_approve")
        if rate is None or gold < min_gold_reject:
            #: NAMED, not dropped. A tier with two REJECT-gold items cannot speak, and a rule that silently stopped
            #: asking would read exactly like a tier that passed (D-2957: absent is not zero, and not permissive).
            skipped.append(str(name) + " (" + str(gold) + " REJECT-gold < " + str(min_gold_reject) + ")")
            continue
        if float(rate) > false_approve_ceiling:
            breaches.append(str(name) + " false_approve=" + str(rate) + " > " + str(false_approve_ceiling)
                            + " over " + str(gold) + " REJECT-gold item(s)")
    is_incumbent = bool(incumbent) and model == incumbent
    return {
        "applies": bool(incumbent),
        "breaches": breaches,
        "reasons": [] if is_incumbent else breaches,
        "debt": breaches if is_incumbent else [],
        "skipped": skipped,
    }


def ceiling_reasons(rates: dict[str, Any], ceilings: dict[str, Any]) -> list[str]:
    """Apply the declared error ceilings. One reason per breached ceiling, in CEILING_KEYS order.

    WHY THIS IS A FUNCTION AND NOT THREE INLINE COMPARISONS (D-3353, D-2676 clause iv). Until D-3353 the ceilings
    were compared inline inside `_bench_gate` and NO runner could make them fail on purpose: no selftest, no
    mutation, no control of any kind - the three bounds that turn a measured error rate into a refusal were, as a
    class, unseen to red. Extracted so `--selftest` can drive them with known answers and
    config/rail_mutations.yaml can red them deliberately. The third rate had no comparison at all, which is the
    inversion BUG-1199 named: `false_reject` was measured, printed and written on every run and bounded nowhere.

    `>` and not `>=`: a rate EQUAL to its ceiling is INSIDE it. The ceiling is a bound, so it must permit its own
    value - a bound that refuses its own value is one item stricter than declared, which is how BUG-1194's unit
    error read twice as strict as it was. This is load-bearing for the values themselves: 0.25 is a permitted
    reading and 6 of 24 is not a breach.

    An ABSENT rate or ceiling is a FAULT, not a pass (D-2957: absent is not zero, and it is not permissive
    either). A caller that forgets a class must not get silence, because silence is exactly what the over-block
    rate used to get.

    Args:
        rates: measured rates keyed by CEILING_KEYS.
        ceilings: declared ceilings keyed by CEILING_KEYS.

    Returns:
        The reason strings for every rate STRICTLY above its ceiling, in CEILING_KEYS order.

    Raises:
        KeyError: a rate or a ceiling is undeclared; the message names every missing key.
    """
    missing = [k for k in CEILING_KEYS if k not in rates or k not in ceilings]
    if missing:
        raise KeyError("ceiling_reasons: no rate or no ceiling declared for " + ", ".join(missing)
                       + " - an error class nobody bounded is the BUG-1199 inversion, and silence is not a bound")
    out: list[str] = []
    for key in CEILING_KEYS:
        rate = float(rates[key])
        ceiling = float(ceilings[key])
        if rate > ceiling:
            out.append(f"{key}={rate:.4f} > {ceiling:.2f}")
    return out


#: THE NA VOCABULARY FOR A BENCH CELL (BUG-1369). A cell whose POOLED rows do not reconcile with the instrument it
#: claims to be measured on is not a low score, not a refusal and not a pass - it is NA, and these are the two names
#: it can carry. The words are the harness's existing ones (`na` / `na_reason`, written by the preflight branch of
#: main()): one vocabulary for "this cell holds no measurement", never a second one invented here (C21).
NA_POPULATION_INCOMPLETE = "POPULATION_INCOMPLETE"


def population_reconciliation(*, instrument_items: int, pooled: int, gold_declared: dict[str, int],
                              gold_pooled: dict[str, int], transport_failed: int) -> dict[str, Any]:
    """Reconcile a POOLED population against the instrument's OWN declared size and gold sides (BUG-1369).

    WHY THIS EXISTS, AND WHY IT IS NOT A WARNING. MEASURED 2026-11-09: the oMLX app was jetsammed at item 20 of a
    48-item draw. 29 of the 48 calls never reached a model, `pool_decision` set them aside as `transport_error` -
    correctly - and the gate then published `n=19, acc=0.6842, false_approve=0.1053, pass=False` over the
    survivors. Every number was arithmetic over a population that does not exist, and the ONLY field that said so
    was `set_aside.transport_error`, which no rule read. The row was refused only because `n=19 < min_n=20`: one
    more survivor and it would have been read as a mediocre model rather than as a dead engine. A dead engine
    wearing a model's name misleads in BOTH directions - it can refuse a good model or, with `false_approve` under
    its ceiling, seat a bad one.

    So the reconciliation is made mechanical, on the two questions the draw can answer about itself:
      (a) COVERAGE - does every item of the instrument have a row a rate may be computed from? `unreached` is the
          gap, and `transport_failed` says how much of it was a transport death rather than a short draw.
      (b) GOLD SIDES - do the pooled gold populations equal the ones the fixture declares? This is the BUG-1128
          shape (a rate divided by a population that was never pooled) caught at the population instead of at the
          rate, and it is what a fixture that pools the REJECT side first looks like when the run dies.

    A fixture that declares NO gold sides is not asked (b): the clause is about a claim the instrument never made.
    That keeps this a rule about the population rather than an assumption about what every fixture must carry.

    Args:
        instrument_items: how many items the fixture builds today (the instrument's own size).
        pooled: how many rows this gate pooled - the population every rate is computed over.
        gold_declared: gold side -> count, read from the fixture's items.
        gold_pooled: gold side -> count, read from the rows this gate pooled.
        transport_failed: rows set aside as `transport_error` (a call that never reached a model).

    Returns:
        A dict with the two populations, the gap, `complete`, and `reason` (None when complete).
    """
    unreached = instrument_items - int(pooled)
    gold_mismatch = {side: [gold_pooled.get(side, 0), declared]
                     for side, declared in gold_declared.items()
                     if gold_pooled.get(side, 0) != declared}
    complete = unreached == 0 and not gold_mismatch
    reason = None
    if not complete:
        parts = ["pooled " + str(pooled) + " of " + str(instrument_items) + " instrument item(s)"]
        if unreached:
            parts.append(str(unreached) + " never pooled")
        if transport_failed:
            parts.append(str(transport_failed) + " of those never reached a model (transport)")
        if gold_mismatch:
            parts.append("gold sides pooled/declared " + ", ".join(
                side + "=" + str(pair[0]) + "/" + str(pair[1]) for side, pair in sorted(gold_mismatch.items())))
        reason = (NA_POPULATION_INCOMPLETE + ": " + "; ".join(parts)
                  + " - the rates below are arithmetic over survivors, NOT a reading of the model (BUG-1369)")
    return {
        "instrument_items": instrument_items,
        "pooled": pooled,
        "unreached": unreached,
        "transport_failed": transport_failed,
        "gold_declared": dict(sorted(gold_declared.items())),
        "gold_pooled": dict(sorted(gold_pooled.items())),
        "complete": complete,
        "reason": reason,
    }


#: The ONE population a stored row can belong to, or the reason it belongs to none (BUG-1316). A stored row is
#: measured evidence, and evidence measured by a DIFFERENT instrument is not evidence for this one - so the four
#: non-`POOL` values are the complete, closed vocabulary of "why this row was set aside". `n` and every rate are
#: computed over `POOL` rows only, and a row set aside is still REPORTED (counted in `set_aside`, never deleted):
#: dropping it from the ledger would destroy the evidence, which is a different act from declining to read it.
POOL = "pool"

#: THE SET-ASIDE VOCABULARY, in the order a row is tested against it. Three of these five were already filters
#: inside `_bench_gate`; the fourth (`older_instrument`) was a COUNT THAT NEVER EXCLUDED (BUG-1316), and this tuple
#: is the one home that makes the set closed rather than incidental. ORDER IS LOAD-BEARING: a row that fails two
#: axes is named by the FIRST one, so the counts on historical receipts keep their meaning (`older_fixture_id` was
#: 24 on the 2026-11-06 receipt, and it still reads 24).
SET_ASIDE_KEYS = ("transport_error", "older_fixture_id", "other_generation_config",
                  "truncated_at_every_budget", "older_instrument", "other_engine")


def pool_decision(record: dict[str, Any], *, current_ids: set[str], want_cfg: Any, want_ifp: str,
                  want_engine: str | None) -> str:
    """Which population a stored row belongs to: `POOL`, or the name of the reason it is set aside.

    ONE HOME, ONE ORDER (D-3353's discipline applied to identity instead of thresholds). Four identity axes decide
    whether a stored row measures THIS gate's instrument: did it transport at all, is its item still in the fixture,
    was it measured under the same generation levers (BUG-1112), and was it graded by the same material+grader
    (BUG-1123). Until BUG-1316 the first two and the fourth were FILTERS and the last was a COUNT, so a gate could
    confer a PASS on rows measured by a fully superseded instrument. MEASURED 2026-11-06: `Qwen3.6-35B-A3B-oQ4e-mtp`
    read `n=24 pass=True acc=0.8750` on `r5_review` with 24 of 24 rows off-instrument and ZERO on the current one -
    literally the sentence BUG-1123's own docstring forbids ("a stale grader's verdict survived the 2026-10-30
    grader fix and was read as a model result"), still true for that cell because the axis was never enforced.

    WHY THE WORKAROUND EXISTED, AND WHY IT IS RETIRED RATHER THAN OVERRULED. BUG-1123 first EXCLUDED these rows and
    every model went `n=0, pass=False`, which revoked a real 0.9167 pass - so "report, do not exclude" was the right
    call AT THE TIME, because every row was off-instrument then. Its forcing condition is now measurably gone: the
    seated reviewer holds 24 on-instrument rows against `min_n=20`. And the revocation it feared is no longer the
    cost: a set-aside row is NOT regarded as done by `_done_keys` (it keys on `ifp`), so the next run of the suite
    re-measures it instead of freezing the old verdict - 24 calls, ~216 s, MEASURED 2026-11-06. The honest verdict
    for a cell with no current-instrument row is "no measurement", which the existing `n=0` branch already names
    (BUG-1130), not a pass and not a model failure. A workaround whose forcing condition has disappeared and which
    has silently outlived it is how a hole becomes permanent.

    Args:
        record: one stored checkpoint row.
        current_ids: the ids the tree's fixture builds today.
        want_cfg: the generation-config fingerprint the gate requires for this model.
        want_ifp: the instrument fingerprint (material + grader) of the tree today.

    Returns:
        `POOL`, or one of `SET_ASIDE_KEYS`.
    """
    if record.get("err"):
        return "transport_error"  # a measurement we never took (mirrors _done_keys)
    if str(record.get("id")) not in current_ids:
        return "older_fixture_id"  # a superseded fixture is a DIFFERENT instrument
    if record.get("cfg_fp") != want_cfg:
        return "other_generation_config"  # BUG-1112: a different lever set
    # BUG-1114: an item truncated at every budget is an unmeasured item. Pooling it would put the output budget
    # back inside the accuracy figure, which is what this gate exists to stop.
    if record.get("na"):
        return "truncated_at_every_budget"
    if record.get("ifp") != want_ifp:
        # BUG-1316: placed LAST so every earlier count keeps its historical value, and named so `n=0` can say why.
        return "older_instrument"
    #: BUG-1515 (2026-11-15): THE FIFTH IDENTITY AXIS, AND THE ONE THAT HAD NO NAME. Four axes decided whether a
    #: stored row measures THIS gate's instrument; none of them asked which ENGINE served the tokens. MEASURED: 32
    #: r5 rows + 24 plan_quality rows carry no engine at all, the newest predates the 0.7.3 -> 0.8.0rc1 upgrade,
    #: and the same upgrade dropped 97 SPEED receipts BY NAME. So a gate could pool accuracy measured by an engine
    #: that no longer exists and hand its verdict to a seat whose speed cell is current - the asymmetry BUG-1515
    #: names. A row with NO recorded engine is not evidence under this engine either: "nobody wrote down which
    #: engine" is the absence of a measurement identity, not a default that happens to match. Placed LAST so the
    #: five historical counters keep their meaning, and it must be REPLACED (not just added) for `want_engine` None
    #: - if the live engine cannot be resolved, NOTHING pools, and `n=0` names this axis (C16, fail closed).
    if want_engine is None or record.get("engine") != want_engine:
        return "other_engine"
    return POOL


def _bench_gate(model: str, *, gate_id: str, suite: str, config_path: Path, receipt_path: Path,
                fixture_module: str, baseline_kind: str) -> dict[str, Any]:
    """Enforce ONE role gate's declared promotion criteria against measured rows (D-3034).

    The criteria live in the gate's own config (`bench:`), so this function is the ONLY place they are
    enforced: a threshold that merely MENTIONS a number declares nothing; only a measurement that
    RESOLVES it confers a pass. It reads the checkpoint (the measurement) and the config (the
    thresholds), and returns a hard `pass` boolean.

    Args:
        model: model id as served by oMLX (the id the register names).
        gate_id: the gate identity written INTO the receipt row - `r5_review`, `plan_quality` - so a
            row can never satisfy a different role's gate (BUG-1063 limb 1).
        suite: harness suite name whose rows are this gate's evidence.
        config_path: the gate's own config, holding the `bench:` block.
        receipt_path: the gate's own receipt file (one file per gate).
        fixture_module: module name to import for `baseline_scores()` and the current fixture ids.
        baseline_kind: the declared baseline vocabulary; only `constant-answer` is implemented, and any
            other declared value is a NAMED fault rather than a silent default (C16).

    Returns:
        The verdict dict, including `pass`, the measured rates, the thresholds it was judged against,
        and the reasons for a refusal.

    Raises:
        RuntimeError: the gate is unusable (missing config, unknown baseline). A missing gate must not
            pass silently.
    """
    import importlib  # local: keeps this module importable with no side effects

    if not config_path.is_file():
        raise RuntimeError("role gate " + gate_id + " declares no config at " + str(config_path))
    import yaml  # lazy import: optional dependency, config-first (C12)

    bench = (yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}).get("bench", {}) or {}
    if str(bench.get("baseline") or "constant-answer") != baseline_kind:
        raise RuntimeError("role gate " + gate_id + " declares baseline " + str(bench.get("baseline"))
                           + " but only '" + baseline_kind + "' is implemented - refusing to guess")
    min_n = int(bench.get("min_n", 20))
    min_margin = float(bench.get("min_margin_over_baseline", 0.15))
    # BUG-1194/D-3295: the DENOMINATOR and the THIRD RATE are declared, not assumed. Both are REQUIRED rather
    # than defaulted, because a ceiling nobody declared is a ceiling nobody chose, and a default here would be a
    # value the config merely shadows (the `baseline` rule immediately above applies the same way).
    # D-3353: EVERY ceiling is now REQUIRED and NONE has a literal default. `false_approve_ceiling` carried a
    # 0.10 fallback in THIS file while its two siblings were required, so one of the three safety bounds was
    # owned by a literal - the same defect the paragraph above describes, sitting two lines below it. The third
    # RATE (`false_reject`) had no ceiling at all, so an error class that every receipt printed decided nothing.
    for _name in ("false_approve_ceiling", "false_insufficient_ceiling", "false_reject_ceiling"):
        if _name not in bench:
            raise RuntimeError("role gate " + gate_id + " declares no `" + _name + "` - a MEASURED error class "
                               "with no ceiling is a declaration with no consumer (D-3034)")
    if "rate_unit" not in bench:
        raise RuntimeError("role gate " + gate_id + " declares no `rate_unit` in its bench block - the rate's "
                           "population must be STATED, because the same number means different things over "
                           "different populations (BUG-1194)")
    rate_unit = str(bench.get("rate_unit"))
    if rate_unit != RATE_UNIT:
        raise RuntimeError("role gate " + gate_id + " declares rate_unit " + repr(rate_unit) + " but only "
                           + repr(RATE_UNIT) + " is implemented - refusing to guess a denominator")
    false_approve_ceiling = float(bench["false_approve_ceiling"])
    false_insufficient_ceiling = float(bench["false_insufficient_ceiling"])
    false_reject_ceiling = float(bench["false_reject_ceiling"])
    #: D-3531 (owner's word, BUG-1537): the tier ceiling and the fourth rate are OPTIONAL DECLARATIONS, because this
    #: function is shared with the planner gate whose config declares neither. Absent is recorded as "not declared"
    #: in the verdict rather than silently skipped - a bound nobody declared must not read like a bound that held
    #: (D-2957), and the same function must not grow a required cell for one of its two callers (C21).
    tier_gate_cfg = dict(bench.get("tier_gate") or {})
    unparsed_ceiling = bench.get("unparsed_ceiling")
    unparsed_ceiling = float(unparsed_ceiling) if unparsed_ceiling is not None else None

    # The baseline is RESOLVED from the fixture, never assumed (D-3034): a balanced 12/12 fixture makes
    # a constant answer worth exactly 0.50, and an unbalanced one makes it worth whatever it is.
    fixture = importlib.import_module(fixture_module)
    scores = fixture.baseline_scores()
    baseline = max(float(scores.get("always_APPROVE", 0.5)), float(scores.get("always_REJECT", 0.5)))

    # FILTER BY THE CURRENT FIXTURE'S IDS, not by suite alone: two versions of a fixture are DIFFERENT
    # instruments (rvv2 -> rvv3 flipped a model from serial-rejector to passing reviewer), so pooling them
    # measures neither. Bumping a fixture's ids re-points its gate automatically, with no second declaration.
    items = getattr(fixture, "suite_" + suite)()
    current_ids = {str(it["id"]) for it in items}
    #: T-458: the TIER of every item this instrument holds, keyed by id. Read from the fixture because the
    #: vocabulary is the item's own (T-362) and a second declaration of it would be a second home. A fixture that
    #: declares no tier is not refused - it is read as ONE tier named `undeclared`, which makes a per-tier table
    #: equal to the pooled reading instead of silently empty (D-2957: absent is not zero, and not permissive).
    tier_of: dict[str, str] = {}
    for _item in items:
        _prov = _item.get("provenance") or {}
        tier_of[str(_item["id"])] = str(_prov.get(TIER_FIELD) or TIER_UNDECLARED)
    # The INSTRUMENT's identity (BUG-1123): material AND grader, through the same function the row key uses.
    # The old `fixture_digest` dropped the grader on purpose, and that hole is exactly how a stale grader's
    # verdict survived the 2026-10-30 grader fix and was read as a model result.
    instrument_digest = _instrument_fp(suite)

    rows: list[dict[str, Any]] = []
    truncated_rows = 0  # BUG-1114: items the harness could not grade at ANY budget — reported, never pooled
    # BUG-1112: a gate may only pool rows measured under the CURRENT generation config for this model. A row
    # written before a lever was applied (no cfg_fp) or under a different one is a DIFFERENT instrument and is
    # excluded, so a pre-fix verdict can never be read as a post-fix verdict.
    expected_fp = _gen_cfg_fp(model)
    #: BUG-1515: THE RUBRIC'S OWN RULER, read ONCE per gate. `None` is not "match anything" - pool_decision treats
    #: an unresolvable live engine as a mismatch for every row, so the gate reads n=0 and NAMES this axis instead
    #: of conferring a verdict nobody can attribute (C16).
    live_engine = engine_version()
    # BUG-1130: `n=0` names WHY it is zero. Without this, "never measured", "older fixture", "older generation
    # config" and "older instrument" were indistinguishable - and the one diagnostic on the receipt
    # (`rows_off_instrument`) only counted rows that had already survived the other two filters.
    set_aside: dict[str, int] = {key: 0 for key in SET_ASIDE_KEYS}
    # BUG-1316: counted over EVERY stored row for this cell, not only the pooled ones - a count taken after the
    # exclusions would read 0 on every receipt now that the axis excludes, and a diagnostic that always reads zero
    # has lost its meaning in the opposite direction from BUG-1130's blindness. Its reader (scripts/drift_gate.py)
    # prints it as "off-instrument rows=N" and is unaffected by which population the number came from.
    off_instrument_total = 0
    if CKPT.exists():
        for line in CKPT.read_text(encoding="utf-8", errors="replace").splitlines():
            if not line.strip():
                continue
            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                continue
            if record.get("model") != model or record.get("suite") != suite:
                continue
            if record.get("ifp") != instrument_digest:
                off_instrument_total += 1
            decision = pool_decision(record, current_ids=current_ids, want_cfg=expected_fp,
                                     want_ifp=instrument_digest, want_engine=live_engine)
            if decision == POOL:
                rows.append(record)
            else:
                set_aside[decision] += 1
                if decision == "truncated_at_every_budget":
                    truncated_rows += 1

    # THE PARTITION OF OUTCOMES, AND IT MUST BE COMPLETE (BUG-1194). Before this, a row that was neither ok nor
    # one of the two named error classes was counted NOWHERE - and that is exactly where every
    # INSUFFICIENT-on-a-clean-item row went: the ONE verdict that DEADLOCKS the commit rail (the rail demands an
    # APPROVE, so an abstention blocks it) had no rate, no ceiling and no reader. A gate whose partition silently
    # drops a category under-reports its own errors BY CONSTRUCTION. So every row is classified, and the
    # arithmetic is ASSERTED below on every run: a control that runs whenever the gate does cannot be forgotten
    # (BUG-492 - a control nothing runs is a comment; this one runs itself).
    def _verdict_got(detail: str) -> str | None:
        """What the row's OWN record says it answered, or MATCH, or None when it records no verdict at all."""
        for word in ("APPROVE", "REJECT", "INSUFFICIENT"):
            if "got=" + word in detail:
                return word if "gold=" + word not in detail else "MATCH"
        return None

    n = len(rows)
    ok = 0
    gold = {"APPROVE": 0, "REJECT": 0}
    counts = {"false_approve": 0, "false_reject": 0, "false_insufficient": 0,
              "abstain_on_defect": 0, "unparsed": 0}
    #: T-458: the SAME counts, partitioned by the tier of the gold item they were earned on. It is a second
    #: READING of one classification, never a second classifier - every row reaches `outcome` once and is then
    #: counted twice (pooled and per tier), so the two cannot disagree by construction, and the reconciliation
    #: after the loop refuses the run if they ever do.
    by_tier: dict[str, dict[str, int]] = {}
    for row in rows:
        detail = str(row.get("detail", ""))
        is_gold_approve = "gold=APPROVE" in detail
        is_gold_reject = "gold=REJECT" in detail
        tier = tier_of.get(str(row.get("id")), TIER_UNDECLARED)
        cell = by_tier.setdefault(tier, {k: 0 for k in ("ok", "gold_approve", "gold_reject", *counts)})
        if is_gold_approve:
            gold["APPROVE"] += 1
            cell["gold_approve"] += 1
        elif is_gold_reject:
            gold["REJECT"] += 1
            cell["gold_reject"] += 1
        if row.get("ok") and _verdict_got(detail) not in (None, "MATCH"):
            # A GRADER THAT SAYS OK ON A ROW ITS OWN DETAIL CALLS A MISS (found by this function's own
            # partition controls, 2026-11-02). `ok` is what `accuracy` counts and `accuracy` is what `margin`
            # is judged on, so a contradiction here inflates the number the promotion decision rests on.
            raise RuntimeError("role gate " + gate_id + ": a pooled row is marked ok while its detail records "
                               "got=" + str(_verdict_got(detail)) + " against gold (" + detail[:100]
                               + ") - the flag and the record must agree (BUG-1194)")
        if row.get("ok"):
            outcome = "ok"
        elif is_gold_reject and "got=APPROVE" in detail:
            outcome = "false_approve"   # approved a step/script whose gold is REJECT - the dangerous error
        elif is_gold_approve and "got=REJECT" in detail:
            outcome = "false_reject"
        elif is_gold_approve and "got=INSUFFICIENT" in detail:
            outcome = "false_insufficient"   # abstained on a CLEAN item: the BUG-1193 verdict class
        elif is_gold_reject and "got=INSUFFICIENT" in detail:
            outcome = "abstain_on_defect"   # abstained on a DEFECT: safe in direction, but it is not a pass
        elif "UNPARSED" in detail:
            outcome = "unparsed"
        else:
            raise RuntimeError("role gate " + gate_id + ": a pooled row belongs to NO outcome category ("
                               + detail[:120] + ") - a category nobody counts is a rate nobody can read "
                               "(BUG-1194)")
        if outcome == "ok":
            ok += 1
        else:
            counts[outcome] += 1
        cell[outcome] += 1

    if ok + sum(counts.values()) != n:
        raise RuntimeError("role gate " + gate_id + ": the outcome partition does not reconcile with n=" + str(n)
                           + " (ok=" + str(ok) + ", " + ", ".join(k + "=" + str(v)
                                                                  for k, v in sorted(counts.items()))
                           + ") - a rate computed from an incomplete partition is a claim, not a measurement")

    #: T-458: THE TWO READINGS MUST RECONCILE, ON EVERY RUN. A tier cell partitions the SAME rows, so its totals are
    #: not a second opinion - if they drift from the pooled totals then one of the two is arithmetic over a
    #: population that does not exist (BUG-1369's class) and NEITHER may be published. This runs whenever the gate
    #: does, which is the only place a control cannot be forgotten (BUG-492).
    if (sum(c["gold_approve"] for c in by_tier.values()) != gold["APPROVE"]
            or sum(c["gold_reject"] for c in by_tier.values()) != gold["REJECT"]
            or sum(c["ok"] + sum(c[k] for k in counts) for c in by_tier.values()) != n):
        raise RuntimeError("role gate " + gate_id + ": the TIER partition does not reconcile with the pooled one ("
                           + ", ".join(t + ": n=" + str(c["gold_approve"] + c["gold_reject"]) + "/fa="
                                       + str(c["false_approve"]) + " for " + str(c["gold_reject"]) + " REJECT-gold"
                                       for t, c in sorted(by_tier.items()))
                           + " vs pooled " + str(gold["APPROVE"]) + " APPROVE-gold / " + str(gold["REJECT"])
                           + " REJECT-gold, n=" + str(n) + ") - a per-tier rate that does not sum to the pooled"
                           " one is a second opinion wearing a partition's clothes (T-458)")

    accuracy = ok / n if n else 0.0
    margin = accuracy - baseline

    # THE DENOMINATOR IS THE GOLD POPULATION, WHICH IS WHAT THE FIXTURE ALWAYS DECLARED (BUG-1194). The fixture
    # documents `false_approve` as "share of REJECT-gold items answered APPROVE"
    # (tools/r5_reviewer_fixture.py:51-52) and this function divided by n - so every published rate was HALF its
    # declared meaning and the ceiling read twice as strict as it was. MEASURED 2026-11-02 in the checkpoint: the
    # sentence "it approves 3 of 12 unambiguous defects" (config/r5_review_gate.yaml#deep.why) is 3/12 = 0.25 in
    # the declared unit, published as 0.1250. A rate whose NAME states its population while its arithmetic uses
    # another is a unit error - and a unit error on a SAFETY ceiling is the kind no amount of re-reading the
    # number can catch.
    def _rate(key: str, population: int) -> float:
        """One error class over the population that class is ABOUT - never over n by accident."""
        return counts[key] / population if population else 0.0

    fa_rate = _rate("false_approve", gold["REJECT"])
    fr_rate = _rate("false_reject", gold["APPROVE"])
    fi_rate = _rate("false_insufficient", gold["APPROVE"])

    def _tier_rate(cell: dict[str, int], key: str, population: int) -> float | None:
        """One tier's error rate over ITS OWN population, or None when that tier holds no such gold item.

        None and not 0.0 (D-2957): a tier with zero REJECT-gold items has NO `false_approve` - it does not have a
        perfect one. A zero there would read as "clean on this tier" for a tier that was never asked the question,
        which is the same inversion as a rate divided by the wrong denominator (BUG-1194), one axis over.
        """
        return round(cell[key] / population, 4) if population else None

    #: T-458: the rates BY TIER, published beside the pooled ones rather than instead of them. The pooled ceiling
    #: stays the VERDICT (owner decision (A) on BUG-1537: a per-class ceiling would buy a green by re-drawing the
    #: population), so this block is diagnosis - it tells the next reader WHICH class the seat is blind on, which
    #: is the one fact the pooled 0.1250 erased when it averaged 0.0000 and 0.2500.
    tier_rates: dict[str, dict[str, Any]] = {}
    for _tier, _cell in sorted(by_tier.items()):
        tier_rates[_tier] = {
            "n": _cell["gold_approve"] + _cell["gold_reject"],
            "n_gold_approve": _cell["gold_approve"],
            "n_gold_reject": _cell["gold_reject"],
            "false_approve": _tier_rate(_cell, "false_approve", _cell["gold_reject"]),
            "false_reject": _tier_rate(_cell, "false_reject", _cell["gold_approve"]),
            "false_insufficient": _tier_rate(_cell, "false_insufficient", _cell["gold_approve"]),
        }

    reasons: list[str] = []
    # BUG-1128: an unresolved generation config means the rows' IDENTITY is unknown, not that the model failed.
    # Naming it here stops `n=0 < min_n=20` from being read as a capability verdict (D-3034).
    if _VERIFY_CFG_FAULT is not None:
        reasons.append("generation config unresolved (" + _VERIFY_CFG_FAULT
                       + ") - stored rows cannot be identified, so this is NOT a model verdict")
    if n < min_n:
        reasons.append("n=%d < min_n=%d" % (n, min_n))
    if n == 0 and sum(set_aside.values()):
        # BUG-1130: a refusal caused by an IDENTITY gap is named, so it cannot be read as a model verdict.
        reasons.append("n=0 because every stored row was set aside ("
                       + ", ".join(k + "=" + str(v) for k, v in sorted(set_aside.items()) if v)
                       + ") - a MEASUREMENT gap, not a model failure")
    if margin < min_margin:
        reasons.append("margin=%.4f < %.2f" % (margin, min_margin))
    if not gold["REJECT"]:
        reasons.append("no REJECT-gold row was pooled, so the rubber-stamp rate is UNCOMPUTABLE - a rate of 0.0 "
                       "over an empty population is not a measurement (BUG-1128)")
    if not gold["APPROVE"]:
        reasons.append("no APPROVE-gold row was pooled, so the over-block and false-insufficient rates are "
                       "UNCOMPUTABLE (BUG-1128)")
    # D-3353: the ceilings are ONE rule, applied in ONE place (`ceiling_reasons`) - three inline comparisons were
    # three rules no runner could make fail on purpose, and the third rate had no comparison at all. Placed here,
    # AFTER the population guards, so the order of `reasons` for an existing verdict is unchanged (false_approve
    # then false_insufficient, exactly as printed before) and the new class is appended after them.
    reasons.extend(ceiling_reasons(
        {"false_approve": fa_rate, "false_insufficient": fi_rate, "false_reject": fr_rate},
        {"false_approve": false_approve_ceiling, "false_insufficient": false_insufficient_ceiling,
         "false_reject": false_reject_ceiling},
    ))

    #: BUG-1542: THE FOURTH OUTCOME CLASS HAD NO BOUND. Appended AFTER the three declared ceilings so no existing
    #: receipt's `reason` order moves (D-3353's discipline), and its denominator is `n` - an unparsed row answered
    #: NOTHING, so it belongs to the whole population rather than to either gold side. MEASURED 2026-11-16: 1 of 48
    #: on a REJECT-gold item and the gate still read PASS, which is how a seat that abstains-from-parsing on the
    #: defects it cannot convict keeps `false_approve` clean by construction.
    unparsed_rate = counts["unparsed"] / n if n else 0.0
    if unparsed_ceiling is not None and round(unparsed_rate, 4) > unparsed_ceiling:
        #: THE COMPARISON IS MADE AT THE PUBLISHED PRECISION, and that is not a detail. This ceiling is ANCHORED on
        #: the published reading (0.0208 for 1 of 48), while the raw rate is 0.020833... - so comparing the RAW rate
        #: refused the very reading the bound was set from, and a receipt would have shown `0.0208 > 0.0208`. A bound
        #: that refuses its own value is one item stricter than declared (BUG-1194's unit error, in a new place).
        #: The other three ceilings carry the same latent trap; none is within 1e-4 of its rate today, so they are
        #: left as they are rather than moved in a commit about something else (BUG-1542's second limb).
        reasons.append("unparsed=" + str(counts["unparsed"]) + "/" + str(n) + "=" + f"{unparsed_rate:.4f}" + " > "
                       + f"{unparsed_ceiling:.4f}" + " - a verdict that did not parse is not an abstention the "
                       "rubber-stamp rate can absorb (BUG-1542)")

    #: D-3531: THE CLASS CEILING, APPLIED WHERE IT CAN ACT. The incumbent is certified on the pooled rate and its
    #: breach is PUBLISHED as debt; any other model must clear this ceiling on EVERY tier that holds enough
    #: REJECT-gold items to speak, or it is refused promotion. Placed after the pooled reasons so a refusal always
    #: reads pooled-first, class-second: a reader who stops at the first line still learns the declared verdict.
    tier_read = {"applies": False, "breaches": [], "reasons": [], "debt": [], "skipped": []}
    if tier_gate_cfg:
        _incumbent: str | None = None
        _path = str(tier_gate_cfg.get("incumbent_path") or "")
        if _path:
            _node: Any = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
            for _part in _path.split("."):
                _node = (_node or {}).get(_part) if isinstance(_node, dict) else None
            _incumbent = str(_node) if _node else None
        tier_read = tier_gate_reasons(
            tier_rates,
            false_approve_ceiling=float(tier_gate_cfg.get("false_approve_ceiling")),
            min_gold_reject=int(tier_gate_cfg.get("min_gold_reject")),
            model=model,
            incumbent=_incumbent,
        )
        reasons.extend(tier_read["reasons"])

    # BUG-1369: THE POPULATION RECONCILES WITH THE INSTRUMENT BEFORE ANY RATE IS READ AS A READING. Appended AFTER
    # the ceilings so the `reasons` list of every existing verdict keeps its order (D-3353's discipline), and
    # computed from the fixture's own items so the "declared" side of the comparison is never a number typed here
    # (C12). A fixture that declares no gold sides is asked only the coverage question.
    gold_declared: dict[str, int] = {}
    for _item in items:
        _side = str(_item.get("gold") or "")
        if _side:
            gold_declared[_side] = gold_declared.get(_side, 0) + 1
    population = population_reconciliation(
        instrument_items=len(items),
        pooled=n,
        gold_declared=gold_declared,
        gold_pooled=dict(gold),
        transport_failed=int(set_aside.get("transport_error", 0)),
    )
    if population["reason"]:
        reasons.append(population["reason"])

    return {
        "gate": gate_id,
        "suite": suite,
        "fixture": fixture_module,
        "fixture_n": len(current_ids),
        "instrument_sha256_16": instrument_digest,
        # BUG-1141 limb (a): the row now carries the GENERATION-CONFIG identity it was pooled under, so a
        # reader (scripts/hardware_calibrate.py#gates) can tell a row measured under the CURRENT lever set from
        # one written before cfg_fp existed. Before this key, the bench row held `instrument_sha256_16` and a
        # `generation_config` STATE STRING but never the fingerprint itself, so the resolver could not state
        # which identity a seat rested on and an old row was indistinguishable from a fresh one (D-3273).
        "cfg_fp": expected_fp,
        #: BUG-1515 limb (a): THE RULER. A gate verdict is a JUDGEMENT, and a judgement under an unnamed engine is
        #: the one measurement in this repo that crossed the 0.7.3 -> 0.8.0rc1 upgrade without being re-keyed - 56
        #: rows, none carrying this key, while 97 speed receipts were invalidated by name. `null` is a RECORDED
        #: absence (the resolver could not read the bundle), reported by scripts/check_seat_claim.py as an UNNAMED
        #: RULER, never silently dropped.
        "engine": engine_version(),
        # BUG-1128: `resolved` or `DEGRADED: <reason>` — the state of this verdict's measurement IDENTITY.
        "generation_config": generation_config_state(),
        # BUG-1123/BUG-1316: how many stored rows for this cell were measured with a DIFFERENT instrument. The
        # count now covers EVERY such row (the ones that were pooled under a superseded grader AND the ones the
        # other three axes had already set aside), because after BUG-1316 the axis EXCLUDES from `n` - and this
        # receipt line is where a reader learns that the cell's evidence was measured somewhere else. SUPERSEDED
        # READING, quoted by D-3038: until 2026-11-06 this field counted `sum(1 for row in rows if
        # _off_instrument(row))` - rows that were off-instrument AND pooled, i.e. a mixed population.
        "rows_off_instrument": off_instrument_total,
        "model": model,
        "pass": not reasons,
        "n": n,
        "n_truncated_excluded": truncated_rows,
        # BUG-1130: the named partition of rows this gate could not pool, so `n=0` is never anonymous.
        "set_aside": set_aside,
        "accuracy": round(accuracy, 4),
        "baseline": baseline,
        "margin": round(margin, 4),
        # BUG-1194: EVERY rate carries the population it was divided by, so two rows written in different units
        # can never be compared as if they were one measurement (`rate_unit` is the vocabulary, the counts are
        # the evidence). Rows written before this change carry no `rate_unit` and are OF_ALL_ITEMS by record.
        "rate_unit": rate_unit,
        "n_gold_approve": gold["APPROVE"],
        "n_gold_reject": gold["REJECT"],
        "false_approve": round(fa_rate, 4),
        "false_reject": round(fr_rate, 4),
        "false_insufficient": round(fi_rate, 4),
        # T-458: the SAME rates read by the class of gold item they were earned on (see TIER_FIELD). Always
        # present, so a consumer never branches: a single-tier instrument yields one entry equal to the pooled
        # reading, and a `None` rate names a tier that holds no such gold item rather than claiming a clean one.
        "tiers": tier_rates,
        #: D-3531: the tier reading APPLIED - a breach that refuses a candidate, the same breach published as debt
        #: for the seated model, and the tiers too small to be asked (named, never dropped).
        "tier_gate": {"applies": tier_read["applies"], "breaches": tier_read["breaches"],
                      "debt": tier_read["debt"], "skipped": tier_read["skipped"],
                      "declared": sorted(tier_gate_cfg)},
        #: BUG-1542: the fourth outcome class, now bounded where a ceiling is declared and NAMED as undeclared where
        #: one is not - a rate with no bound must not read like a rate that held.
        "false_unparsed": round(unparsed_rate, 4),
        "unparsed_ceiling": unparsed_ceiling,
        "abstain_on_defect": counts["abstain_on_defect"],
        "unparsed": counts["unparsed"],
        "min_n": min_n,
        "min_margin_over_baseline": min_margin,
        "false_approve_ceiling": false_approve_ceiling,
        "false_insufficient_ceiling": false_insufficient_ceiling,
        # D-3353: the over-block bound travels ON the verdict, so a receipt can never show the rate without the
        # ceiling it was judged against (BUG-1199's inversion, closed at the artifact rather than in prose).
        "false_reject_ceiling": false_reject_ceiling,
        # BUG-1369: the population this verdict was computed over, reconciled against the INSTRUMENT rather than
        # against whatever survived the run. `na`/`na_reason` are the harness's own NA vocabulary, so a consumer
        # that already declines to read an NA cell declines to read this one without learning a second word.
        "population": population,
        "na": not population["complete"],
        "na_reason": None if population["complete"] else NA_POPULATION_INCOMPLETE,
        "reasons": reasons,
    }


def reviewing_verdict_gate(model: str) -> dict[str, Any]:
    """Enforce the REVIEWER-promotion gate for one model (BUG-738 / D-2962).

    Thin wrapper over `_bench_gate` so the reviewer gate and the planner gate share ONE enforcement
    implementation (C21) while each keeps its own config, its own fixture and its own receipt.
    """
    return _bench_gate(model, gate_id="r5_review", suite="reviewing_verdict", config_path=_GATE_CONFIG,
                       receipt_path=_GATE_RECEIPT, fixture_module="r5_reviewer_fixture",
                       baseline_kind="constant-answer")


def plan_quality_gate(model: str) -> dict[str, Any]:
    """Enforce the PLANNING gate for one model (BUG-1055 / D-3189 limb b).

    A model that fails here is not ranked lower for `plan`/`analyze`; it leaves the pool. The receipt
    path is declared in config/plan_quality_gate.yaml (`bench_receipt`), never hardcoded here (C12).
    """
    import yaml  # lazy: config-first

    declared = (yaml.safe_load(_PLAN_GATE_CONFIG.read_text(encoding="utf-8")) or {}) if _PLAN_GATE_CONFIG.is_file() else {}
    receipt = ROOT / str(declared.get("bench_receipt") or "governance/plan_quality_gate_bench.jsonl")
    return _bench_gate(model, gate_id="plan_quality", suite="plan_quality", config_path=_PLAN_GATE_CONFIG,
                       receipt_path=receipt, fixture_module="plan_quality_fixture",
                       baseline_kind="constant-answer")


def _report_gate(models: list[str], gate_id: str, gate_fn: Callable[[str], dict[str, Any]],
                 receipt: Path, banner: str) -> None:
    """Print every model's mechanical verdict and append it to the gate's own receipt.

    A REFUSED gate is NOT a harness failure - it is the expected answer for a model that does not beat
    the constant-answer baseline by the declared margin. The verdict is printed AND written to the
    gate's receipt so a claim cannot be made without a trace (D-3036).
    """
    print(chr(10) + "=== " + banner + " ===", flush=True)
    for model in models:
        verdict = gate_fn(model)
        # BUG-1369: an NA cell is labelled NA, not PASS and not REFUSED. A population that does not reconcile with
        # its instrument is not a verdict about the model in EITHER direction, and the label is the first word a
        # reader of the receipt sees - the reason line below carries the numbers that say why.
        label = "NA" if verdict.get("na") else ("PASS" if verdict["pass"] else "REFUSED")
        print("  " + model[:40].ljust(40) + " " + label
              + "  n=" + str(verdict["n"])
              + "  acc=" + str(verdict["accuracy"])
              + "  margin=" + f"{verdict['margin']:+.3f}"
              + "  false_approve=" + str(verdict["false_approve"])
              + "  false_reject=" + str(verdict["false_reject"])
              + "  false_insufficient=" + str(verdict["false_insufficient"])
              + "  unparsed=" + str(verdict["unparsed"])
              + "  (rates " + str(verdict["rate_unit"]) + ": over "
              + str(verdict["n_gold_reject"]) + " REJECT-gold / " + str(verdict["n_gold_approve"])
              + " APPROVE-gold)", flush=True)
        # T-458: the per-tier reading, printed only when the instrument HAS more than one tier - on a single-tier
        # fixture this line would restate the line above, and a receipt line that adds nothing teaches a reader to
        # skip the exact place where something would appear.
        _tiers = verdict.get("tiers") or {}
        if len(_tiers) > 1:
            _parts = []
            for _name, _cell in sorted(_tiers.items()):
                _fa = "none" if _cell["false_approve"] is None else str(_cell["false_approve"])
                _fr = "none" if _cell["false_reject"] is None else str(_cell["false_reject"])
                _parts.append(str(_name) + " n=" + str(_cell["n"]) + " false_approve=" + _fa
                              + " (" + str(_cell["n_gold_reject"]) + " REJECT-gold) false_reject=" + _fr
                              + " (" + str(_cell["n_gold_approve"]) + " APPROVE-gold)")
            print("      by tier: " + "  |  ".join(_parts), flush=True)
            if verdict.get("tier_gate", {}).get("debt"):
                print("      tier DEBT (incumbent, published and NOT refused - D-3531): "
                      + "; ".join(verdict["tier_gate"]["debt"]), flush=True)
            if verdict.get("tier_gate", {}).get("skipped"):
                print("      tier not asked (too few REJECT-gold items): "
                      + "; ".join(verdict["tier_gate"]["skipped"]), flush=True)
        for reason in verdict["reasons"]:
            # BUG-1369: an NA row's reasons are NOT failures of the model - prefixing them FAIL is how a dead
            # engine came to read as a mediocre model. The word matches the label above.
            print(("      NA   " if verdict.get("na") else "      FAIL ") + reason, flush=True)
        verdict["ts"] = time.strftime("%Y-%m-%dT%H:%M:%S")
        _append_jsonl(receipt, verdict)


def _report_reviewer_gate(models: list[str]) -> None:
    """Print and record the reviewer-promotion verdict for every model (r5_review gate)."""
    _report_gate(models, "r5_review", reviewing_verdict_gate, _GATE_RECEIPT,
                 "REVIEWER PROMOTION GATE (config/r5_review_gate.yaml bench)")


def _report_plan_quality_gate(models: list[str]) -> None:
    """Print and record the planning verdict for every model (plan_quality gate)."""
    import yaml  # lazy: config-first

    declared = (yaml.safe_load(_PLAN_GATE_CONFIG.read_text(encoding="utf-8")) or {}) if _PLAN_GATE_CONFIG.is_file() else {}
    receipt = ROOT / str(declared.get("bench_receipt") or "governance/plan_quality_gate_bench.jsonl")
    _report_gate(models, "plan_quality", plan_quality_gate, receipt,
                 "PLANNING GATE (config/plan_quality_gate.yaml bench) - BUG-1055 / D-3189 limb b")


def main() -> int:
    """Run the selected suites across the selected models, checkpointing each result."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", nargs="*", default=None)
    ap.add_argument("--models-file", default=None)
    ap.add_argument("--suites", nargs="*", default=None)
    ap.add_argument("--limit", type=int, default=0, help="cap items per suite (0 = all)")
    # D-3353: the ceiling rule's own control. Runs before anything that needs a model, a network or a config:
    # it is the ONE way to ask "are the benches' bounds real" without spending an inference (D-2676 (iv)).
    ap.add_argument("--selftest", action="store_true",
                    help="drive the bench-ceiling rule with known answers and exit; makes no model calls")
    args = ap.parse_args()

    if args.selftest:
        # DEFERRED IMPORT, ON PURPOSE (T-111/T-221): the controls import THIS module at module scope (they
        # drive its rules with known answers), so importing them back here at module scope would be a cycle.
        # At call time the harness is fully loaded, the order is one-way, and the CLI is unchanged.
        from model_eval_suite_controls import _selftest as _controls
        return _controls()

    #: Held from here to process exit (BUG-1526). Registered AFTER the selftest return so a control run, which
    #: makes no model calls and takes milliseconds, never pins the display awake for the width of a rail scan.
    #: The import is LOCAL on purpose: `tools/` is sys.path[0] for this file and the repo root arrives with
    #: eval_grading, so a module-level `scripts.lib` import would be resolved before ROOT is on the path.
    import atexit as _atexit  # local: stdlib, needed only on this path
    # INSERT, never append (BUG-875): MEASURED 2026-11-16 — `python3 tools/model_eval_suite.py` puts `tools/` at
    # sys.path[0] and the repo root is only APPENDED below, so a regular package called `scripts` installed in
    # site-packages (skillopt-0.1.0) resolved FIRST and the import died with "No module named 'scripts.lib'" while
    # the same import worked under `python3 -c` from the repo root. A regular package at sys.path[0] wins on every
    # interpreter; that is the remedy scripts/__init__.py already documents.
    sys.path.insert(0, str(ROOT))
    from scripts.lib.keep_awake import hold as _keep_awake_hold
    from scripts.lib.keep_awake import release as _keep_awake_release

    _awake_handle, _awake_note = _keep_awake_hold()
    print(_awake_note, flush=True)
    _atexit.register(_keep_awake_release, _awake_handle)

    models = list(args.models or [])
    if args.models_file:
        models += [l.strip() for l in Path(args.models_file).read_text(encoding='utf-8').splitlines()
                   if l.strip() and not l.strip().startswith("#")]
    if not models:
        print("no models given")
        return 2

    retired = [m for m in models if m in RETIRED_MODELS]
    if retired:
        models = [m for m in models if m not in RETIRED_MODELS]
        print("SKIP retired models: " + ", ".join(retired), flush=True)
    if not models:
        print("all requested models are retired — nothing to do")
        return 0

    # BUG-1131 (D-3145/BUG-1000): the DECLARED interpreter invariants are asked BEFORE anything else. A measurement
    # started under an interpreter the config does not declare is a fact about the launching shell, and it must be
    # named as one instead of surfacing as `ModuleNotFoundError: No module named 'yaml'` five frames down.
    _env_unreadable = False
    try:
        from pipeline.pipeline_paths import python_env_faults

        _env_faults = python_env_faults()
    except Exception as exc:  # noqa: BLE001 — an unreadable declaration is not a reason to run, but it IS reportable
        _env_faults = ["could not read the interpreter declaration: " + type(exc).__name__ + " " + str(exc)[:120]]
        # FAIL CLOSED ON THE EXCEPT PATH (BUG-1359, limb b). The refusal below used to be a substring test for
        # "cannot import", which only `python_env_faults()` itself ever emits; an import of the declaration
        # raising ANY exception produced a string that did not contain it, so the one failure this preflight
        # exists for — "the interpreter cannot reach the declared modules" — was the one it let through.
        _env_unreadable = True
    for _fault in _env_faults:
        print("PREFLIGHT INTERPRETER: " + _fault, flush=True)
    if _env_unreadable or any("cannot import" in f for f in _env_faults):
        print("refusing to run: this interpreter cannot import the declared modules (BUG-1131)", flush=True)
        return 2

    # D-3421 / D-3418 clause 6: THE OUTPUT CONTRACT IS PART OF THE DECLARED CONDITION BEFORE THE DRAW. Asked here —
    # after the interpreter (so an unresolvable generation config is reported as the interpreter fault it is, not as
    # a contract refusal) and BEFORE the environment gate or any inference, because the Seed draw spent a multi-hour
    # sitting learning what a pure function answers in microseconds. A refused model is NAMED and the run is marked
    # INCOMPLETE; it is never silently skipped, and its cell is never written.
    _contract_refusals: list[str] = []
    _controls = _verify_config()
    for _model in models:
        _admission = output_contract_admission(_model, controls=_controls)
        if not _admission["admissible"]:
            _contract_refusals.append(_model)
            print("OUTPUT CONTRACT REFUSED " + _model + ": " + str(_admission["reason"]), flush=True)
    if _contract_refusals:
        if generation_config_state() != "resolved":
            print("  generation config state: " + generation_config_state(), flush=True)
        models = [m for m in models if m not in _contract_refusals]
        if not models:
            print("refusing to run: no requested model carries a declared thinking control — the draw would "
                  "measure each of them under its own chat template's default ("
                  + _output_contract_policy()["decision"] + ")", flush=True)
            return 2

    # M1 environment gate: an unsafe environment invalidates the whole run (disk floor,
    # registry drift, or another benchmark holding the single resident model — BUG-255).
    try:
        import bench_preflight as bp

        _cfg = bp.load_config()
        _findings, _unsafe = bp.check_environment(_cfg, models, full=True)
        if _unsafe:
            for _f in _findings:
                if not _f["ok"]:
                    print("PREFLIGHT ENV FAIL " + str(_f["check"]) + ": " + str(_f["detail"]), flush=True)
            print("refusing to run: environment unsafe (see tools/bench_preflight.py)", flush=True)
            return 2
    except Exception as exc:
        # BUG-1131: a gate that cannot LOAD is usually an INTERPRETER fault, not a repo defect. MEASURED 2026-10-31:
        # `python3` resolved to the Xcode 3.9.6 build (no yaml) instead of the pinned 3.13 miniforge build, and the
        # bare message read as "the repo is missing a dependency" - a fact about the SHELL reported as a verdict on
        # the FILE (BUG-1001 class). The interpreter is named at the point of failure.
        print("PREFLIGHT GATE UNUSABLE: " + type(exc).__name__ + " " + str(exc)[:140], flush=True)
        print("  interpreter: " + sys.executable + " (Python " + sys.version.split()[0] + ")", flush=True)
        # C12: the pin's PATH has ONE home (config/pipeline_config.yaml#run.python_bin, BUG-607/D-3145). Naming it
        # literally here would create a second home for a path - the exact drift that put four interpreters on this
        # machine in the first place.
        print("  if this is not the declared interpreter, re-run with run.python_bin from "
              "config/pipeline_config.yaml (BUG-607/D-3145 pin; BUG-1053 recurrence, BUG-1131)", flush=True)
        return 2

    # COST IS A DECLARED PROPERTY OF AN INSTRUMENT (T-313 increment 2, MEASURED 2026-11-10). A suite whose
    # cell costs ~35-40 minutes per model (lc_deep: one 135K prefill measured at ~11 min on a 4B artifact)
    # must be NAMED, never drawn by a sweep that starts as "run everything": a default that quietly became
    # four hours is a default nobody runs, and then the cheap suites stop being measured too.
    suites = args.suites or [s for s in SUITES if s not in OPT_IN_SUITES]
    done = _done_keys()
    build_failures: list[str] = []
    total = 0
    t0 = time.time()

    for suite in suites:
        try:
            items = SUITES[suite]()
        except Exception as exc:
            # C16 — no silent errors. A suite that fails to BUILD used to print one line and be
            # skipped, so a broken builder looked like a completed run ("done in 0s, 0 new
            # results"). That is how the invalid planning items survived a whole night. Record it
            # and make main() exit non-zero.
            print("SUITE BUILD FAILED " + suite + ": " + type(exc).__name__ + " " + str(exc)[:140], flush=True)
            build_failures.append(suite)
            continue
        if args.limit:
            items = items[:args.limit]
        print(chr(10) + "=== " + suite + " (" + str(len(items)) + " items)", flush=True)

        for model in models:
            try:
                status = _cell_status(model, suite, items)
            except Exception as exc:
                print("PREFLIGHT GATE FAILED: " + type(exc).__name__ + " " + str(exc)[:160], flush=True)
                return 2
            if status != "VALID":
                rec = {"model": model, "suite": suite, "id": "__preflight__", "ok": False,
                       "na": True, "na_reason": status, "detail": "harness-invalid cell: " + status,
                       "secs": 0, "err": None, "ctx_tokens": None, "stab_key": None, "pred": "",
                       "ifp": _instrument_fp(suite)}
                _append_jsonl(CKPT, rec)
                print("  " + model[:40].ljust(40) + " " + suite.ljust(13)
                      + " NA (harness-invalid: " + status + ") — NOT scored as 0", flush=True)
                continue
            passes = fails = skips = 0
            # BUG-1112/BUG-1123: identity is the generation config AND the instrument (material + grader), through
            # ONE function, so a run under a changed config or a superseded fixture/grader re-measures instead of
            # pooling two instruments behind one number.
            expected_fp = _gen_cfg_fp(model)
            expected_ifp = _instrument_fp(suite)
            #: BUG-1515: the RULER is part of the run's identity, so an engine upgrade re-measures instead of
            #: resuming over rows the previous engine produced.
            run_engine = engine_version()
            for it in items:
                key = _row_key(model, suite, it["id"], expected_fp, expected_ifp, run_engine)
                if key in done:
                    skips += 1
                    continue
                t = time.time()
                reading: dict[str, Any] = {}
                try:
                    # BUG-1114: an answer cut off by max_tokens is a measurement never taken, not
                    # a wrong answer. The retry gives it room for THIS item only, so the cell
                    # budget every model is measured at is unchanged (budget is not a quality signal).
                    reading = call_with_escalation(model, it["system"], it["user"],
                                                   it.get("max_tokens", 512),
                                                   timeout=int(it.get("timeout", 900)))
                    pred = reading["text"]
                    ok, detail = it["grader"](pred)
                    err = None
                except Exception as exc:
                    pred, ok, detail, err = "", False, "call failed", type(exc).__name__ + " " + str(exc)[:140]
                dur = round(time.time() - t, 1)
                rec = {"model": model, "suite": suite, "id": it["id"], "ok": bool(ok), "detail": detail,
                       "secs": dur, "err": err, "ctx_tokens": it.get("ctx_tokens"),
                       "stab_key": it.get("stab_key"), "pred": pred[:400],
                       "finish_reason": reading.get("finish_reason"),
                       "budget_tokens": reading.get("max_tokens"),
                       "completion_tokens": reading.get("completion_tokens"),
                       # THE ENGINE'S OWN COUNT OF WHAT IT INGESTED (T-313 increment 2, 2026-11-10). A suite's
                       # ctx_tokens is the size the BUILDER aimed at; a reading that rests on the aim rather
                       # than on the count is a construction, and the tier claim ("measured above 132K") may
                       # only be made from the number the server reports per request (D-3273).
                       "prompt_tokens": reading.get("prompt_tokens"),
                       "attempts": reading.get("attempts"),
                       "cfg_fp": reading.get("cfg_fp") or expected_fp,
                       #: BUG-1515: THE RULER ON THE EVIDENCE ROW ITSELF. `_row_key` and `pool_decision` both read
                       #: this field, so a checkpoint row that omits it is UNKEYED. MEASURED 2026-11-16: the first
                       #: re-bench measured 144 rows correctly and then pooled NONE of them (n=0, pass=False on
                       #: every cell) because this writer did not carry the engine the reader demanded. `None` is a
                       #: RECORDED absence (`engine_version()` could not read the bundle), never an omitted key (C16).
                       "engine": run_engine,
                       "ifp": expected_ifp}
                if reading.get("finish_reason") == "length":
                    # An exhausted truncation is a FAILURE — it was given retries up to the ceiling — and
                    # the flag keeps the reason visible on the record. It is excluded from n ONLY when
                    # truncation_is_na is explicitly opted into (never by default: exclusion inflates).
                    rec["truncated"] = True
                    if _harness_budget()["truncation_is_na"]:
                        rec["na"] = True
                        rec["na_reason"] = "TRUNCATED"
                _append_jsonl(CKPT, rec)
                passes += 1 if ok else 0
                fails += 0 if (ok or rec.get("na")) else 1
                total += 1
            acc = round(passes / max(passes + fails, 1), 3)
            print("  " + model[:40].ljust(40) + " " + suite.ljust(13) + " acc=" + str(acc)
                  + "  n=" + str(passes + fails) + ("  skipped=" + str(skips) if skips else ""), flush=True)

    if "reviewing_verdict" in suites:
        _report_reviewer_gate(models)
    if "plan_quality" in suites:
        _report_plan_quality_gate(models)

    print(chr(10) + "done in " + str(round(time.time() - t0)) + "s, " + str(total) + " new results")
    if build_failures:
        print("FAILED TO BUILD: " + ", ".join(build_failures) + " — run is INCOMPLETE")
    if _contract_refusals:
        print("OUTPUT CONTRACT: " + str(len(_contract_refusals)) + " requested model(s) were NOT drawn ("
              + ", ".join(_contract_refusals) + ") — run is INCOMPLETE")
    if build_failures or _contract_refusals:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
