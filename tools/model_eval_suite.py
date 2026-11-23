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
#: BUG-1714: the PER-SUBJECT template contracts, cached BESIDE the five-element tuple (not inside it - see
#: _subject_chat_kwargs for why adding a sixth element would break a pure function's every caller).
_VERIFY_KWARGS_MODELS: dict = {}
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


def conditions() -> dict:
    """THE CONDITIONS OF THE READING: the engine's RESIDENCY and the SETTINGS digest, on every eval row.

    WHY THIS LIMB EXISTS (BUG-1710 limb 2, D-3631). MEASURED 2026-11-23: two full draws of the same 80-item
    instrument, same build 0.8.1/3845, same generation config, same instrument fingerprint, two hours apart,
    disagreed on 12 verdicts (5 toward the gold verdict, 7 away). Temperature is 0.0, so the residual is either
    engine nondeterminism or RESIDENCY / PROMPT-CACHE state - and the two could not be separated, because the
    measurement layer that decides seat qualification was the ONE layer whose rows did not declare the condition
    they ran under. Calibration rows have carried both since BUG-1703 limb (a); eval rows carried neither.

    READ THROUGH THE ONE HOME (D-3034), exactly as `engine_version` does: `scripts.hardware_calibrate.py` owns the
    snapshot shapes and this file must not grow a second definition of them. BYTES, NOT GIB, for the same reason
    it gives (a divisor is a literal this tree may not carry, C12).

    A pool that cannot be read is REPORTED ON THE ROW and never omitted (C16) - `pool_snapshot` already returns
    `{"error": ...}` rather than raising, and this wrapper adds the same convention for a failed import, so a row
    whose residency is unknown says so instead of looking clean.
    """
    try:
        from scripts.hardware_calibrate import (  # noqa: PLC0415 - deferred: keeps tools/ importable alone
            _cfg,
            pool_snapshot,
            settings_digest,
        )

        cfg = _cfg()
        return {"residency": pool_snapshot(cfg), "settings": settings_digest(cfg)}
    except (ImportError, OSError, AttributeError, KeyError, SystemExit, ValueError) as exc:
        failed = {"error": type(exc).__name__ + ": " + str(exc)[:120]}
        return {"residency": dict(failed), "settings": dict(failed)}


def _verify_config() -> tuple:
    """The generation levers this harness applies per model, resolved ONCE from config.

    BUG-1112 made the generation config part of a measurement's identity (cfg_fp). That identity must be
    computable BEFORE a call — so `_done_keys` and the gate filter can know it without sending a request — AND
    equal to what `call_ex` actually sends. It is therefore resolved by ONE helper, not two places that can
    drift. Resolved from pipeline_paths (config-driven, never hardcoded, C12) and fallible only when that
    config is absent, in which case every lever is empty and cfg_fp is the bare-config fingerprint (the same
    value every bare-config call shares, so those rows still pool with each other).
    """
    global _VERIFY_CFG, _VERIFY_CFG_FAULT, _VERIFY_KWARGS_MODELS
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
            VERIFY_CHAT_TEMPLATE_KWARGS_MODELS,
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
        VERIFY_CHAT_TEMPLATE_KWARGS_MODELS = {}
    _VERIFY_CFG = (VERIFY_REASONING_OFF_MODELS, VERIFY_REASONING_OFF_PREFIX,
                   VERIFY_CHAT_TEMPLATE_KWARGS, VERIFY_THINKING_BUDGET, VERIFY_THINKING_OFF_MODELS)
    _VERIFY_KWARGS_MODELS = dict(VERIFY_CHAT_TEMPLATE_KWARGS_MODELS or {})
    return _VERIFY_CFG


def _subject_chat_kwargs(subject: str) -> dict | None:
    """The PER-SUBJECT template contract declared for this subject, or None (D-3421/BUG-1714).

    WHY A SEPARATE LOOKUP AND NOT A SIXTH TUPLE ELEMENT: `_verify_config()`'s five-element tuple is unpacked by
    `tools/model_output_contract.py#output_contract_admission` and driven by hand-built tuples in the controls, so a
    sixth element would break a PURE function's every caller to carry a field only one of them needs. The declaration
    still has ONE home (pipeline_paths, beside its five siblings) - this is the read, not a second home.

    MEASURED 2026-11-23 with three identical probes on Seed-OSS-36B: uncontrolled the reply spent all 700 tokens on
    `<seed:think>` and carried 0 verdict objects (`finish_reason: length`); with `chat_template_kwargs:
    {thinking_budget: 128}` it stopped at 212-261 tokens and carried a parseable verdict. The global dict
    (`enable_thinking: false`) does not move that template at all, which is why the per-subject shape exists.
    """
    _verify_config()          # resolve (and report) the levers first, so a degraded config is never masked here
    entry = (_VERIFY_KWARGS_MODELS or {}).get(subject)
    return dict(entry) if isinstance(entry, dict) and entry else None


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
    #: BUG-1714: a per-subject contract REPLACES the global dict, so it must also replace it in the FINGERPRINT -
    #: otherwise two draws that send different levers would share an identity and pool (the BUG-1112 class exactly).
    override = _subject_chat_kwargs(subject)
    if override:
        cfg["chat_template_kwargs"] = override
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
    for name, cell in zip(freevars, cells, strict=True):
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
             engine: str | None = None, tag: str | None = None) -> str:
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

    BUG-1710 (2026-11-23): THE DRAW IS THE SIXTH COMPONENT, and it is the one axis that exists to make a
    DELIBERATE repeat expressible. MEASURED: two full draws of the same 80-item instrument on the same build,
    same generation config, same instrument fingerprint disagreed on 7 items whose prompts were BYTE-IDENTICAL.
    Until this component existed, `_done_keys` refused every repeat (a measured cell is never re-measured), so
    "measured twice" could only be attempted by editing the fixture - i.e. by destroying the instrument in order
    to repeat it - and the door's own re-run wrote a gate row identical to the first except `ts` (BUG-1708).
    ABSENT MEANS THE UNLABELLED DRAW (the empty string), which is what every historical row is: they are not
    "unknown", they are the first draw, so a constant suffix on both sides leaves every historical key matching
    itself and re-measures nothing (control in model_eval_suite_controls.py).
    """
    return "|".join([str(model), str(suite), str(item_id), str(cfg_fp), str(ifp or "unidentified"),
                     str(engine or "unrecorded"), str(tag or "")])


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
    #: BUG-1714: the per-subject contract is the ONE this model obeys; it REPLACES the global dict rather than
    #: merging with it, because a merged payload would carry two levers while the receipt named one.
    _subject_override = _subject_chat_kwargs(subject)
    if _subject_override:
        payload["chat_template_kwargs"] = _subject_override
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
                        d.get("engine"), d.get("tag")))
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



# ── SUBJECT G NOW LIVES IN tools/eval_bench_gate.py (T-462, split 2026-11-16) ─────────────────────────────────
# H MEASURES, G JUDGES. The gate — `_GATE_CONFIG` through `_report_plan_quality_gate`, lines 714..1496 of this file
# — moved as BYTES: no line of it was retyped, so the only thing that changed is which module owns the names. It is
# still reachable from HERE because this module's surface is FROZEN: tools/model_eval_suite_controls.py imports six
# of the names at module scope and scripts/instrument_purity_probe.py reaches `pool_decision` by ATTRIBUTE, and no
# importer may be edited to serve a move.
#
# WHY THE RE-EXPORT IS LAZY INSTEAD OF `from eval_bench_gate import (POOL as POOL, ...)`. The gate binds THIS file's
# identity functions (`_instrument_fp`, `_gen_cfg_fp`, `engine_version` ...) at ITS module scope, because its bodies
# call them by bare name — so loading the gate loads this module. A module-level import of the same shape back
# would close a cycle that resolves in exactly one order and, under the documented invocation
# `python3 tools/model_eval_suite.py`, would hand the gate a SECOND harness (`__main__` vs `model_eval_suite`) —
# the trap measured twice in this repo (T-463, T-462 limb 1). The names below are the same explicit names-only
# surface, resolved on first touch: identical objects, identical identity, and no import order that can fail.
_BENCH_GATE_SURFACE = (
    "POOL", "SET_ASIDE_KEYS", "RATE_UNIT", "CEILING_KEYS", "TIER_FIELD", "TIER_UNDECLARED",
    "NA_POPULATION_INCOMPLETE", "_GATE_CONFIG", "_GATE_RECEIPT", "_PLAN_GATE_CONFIG",
    "tier_gate_reasons", "ceiling_reasons", "population_reconciliation", "pool_decision", "newest_draw_tag",
    "residency_census",
    "_bench_gate", "reviewing_verdict_gate", "plan_quality_gate",
    "_report_gate", "_report_reviewer_gate", "_report_plan_quality_gate",
)


def __getattr__(name: str) -> Any:
    """Serve SUBJECT G's names from the module that owns them, on first touch (PEP 562). See the block above."""
    if name in _BENCH_GATE_SURFACE:
        import eval_bench_gate as _gate  # noqa: PLC0415  (the back-edge, deferred on purpose: see above)
        return getattr(_gate, name)
    raise AttributeError("module " + repr(__name__) + " has no attribute " + repr(name))


def __dir__() -> list[str]:
    """`dir()` must show the frozen surface, or a discovery pass reads the gate as GONE rather than moved."""
    return sorted(set(globals()) | set(_BENCH_GATE_SURFACE))


def main() -> int:
    """Run the selected suites across the selected models, checkpointing each result."""
    #: T-464 (the T-463 shape, in the bench). Invoked as documented, this file RUNS as `__main__`, and the
    #: controls' module-scope `from model_eval_suite import ...` then builds a SECOND, DISTINCT harness object
    #: with its own `_IFP_CACHE` - so every control certifies a copy while the copy is behaviourally identical
    #: (MEASURED 2026-11-16: `_IFP_CACHE is` False, `POOL is` False, `SUITES is` False). Registering the RUNNING
    #: module under its dotted name first makes that copy unbuildable. `setdefault`, never an assignment: on a
    #: library import this module IS already registered under its own name, and overwriting it would be the same
    #: defect pointing the other way. Fail-closed by construction - if a copy was built BEFORE this line, the
    #: `harness identity` control goes RED rather than quiet (tools/model_eval_suite_controls.py).
    sys.modules.setdefault("model_eval_suite", sys.modules[__name__])

    ap = argparse.ArgumentParser()
    ap.add_argument("--models", nargs="*", default=None)
    ap.add_argument("--models-file", default=None)
    ap.add_argument("--suites", nargs="*", default=None)
    ap.add_argument("--limit", type=int, default=0, help="cap items per suite (0 = all)")
    # D-3353: the ceiling rule's own control. Runs before anything that needs a model, a network or a config:
    # it is the ONE way to ask "are the benches' bounds real" without spending an inference (D-2676 (iv)).
    ap.add_argument("--selftest", action="store_true",
                    help="drive the bench-ceiling rule with known answers and exit; makes no model calls")
    #: BUG-1710: THE VERB THAT MAKES "MEASURED TWICE" EXPRESSIBLE. A measured cell is never re-measured, so a
    #: repeat used to be possible only by changing the fixture - which re-identifies the instrument and destroys
    #: the very comparability the repeat was for. A tag is a DRAW LABEL: same instrument, same build, same config,
    #: a second set of rows. The gate then reads ONE named draw (see `newest_draw_tag` in eval_bench_gate.py)
    #: and reports how many rows belong to other draws, so a repeat cannot silently double a denominator.
    ap.add_argument("--rerun-tag", default=None,
                    help="LABEL this draw so a measured cell is measured AGAIN (default: the unlabelled draw)")
    args = ap.parse_args()
    rerun_tag = str(args.rerun_tag or "")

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
        _admission = output_contract_admission(
            _model, controls=_controls,
            model_kwargs=_subject_chat_kwargs(control_subject(_model)))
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
                key = _row_key(model, suite, it["id"], expected_fp, expected_ifp, run_engine, rerun_tag)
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
                       "ifp": expected_ifp,
                       #: BUG-1710: the DRAW LABEL on the evidence row itself, for the same reason the engine is
                       #: there (BUG-1515): a row that cannot name its own draw cannot be pooled honestly or
                       #: excluded honestly, and the gate would have to guess which repeat it is reading.
                       "tag": rerun_tag,
                       #: BUG-1710 limb 2: the RESIDENCY and the SETTINGS the reading was taken under, PER ITEM -
                       #: per item because BUG-1703 measured residency accumulating INSIDE one run, so an
                       #: end-of-run stamp would describe a condition most of the items never saw.
                       **conditions()}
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
        from eval_bench_gate import (
            _report_reviewer_gate,  # noqa: PLC0415  (SUBJECT G, T-462: deferred, see the seam block)
        )
        _report_reviewer_gate(models)
    if "plan_quality" in suites:
        from eval_bench_gate import (
            _report_plan_quality_gate,  # noqa: PLC0415  (SUBJECT G, T-462: deferred, see the seam block)
        )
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
