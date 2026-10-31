#!/usr/bin/env python3
"""loop_engine_log.py - the ENGINE-LOG READING layer of the T-187 loop measurement (split out of
scripts/measure_subagent_loop.py).

WHY THIS MODULE EXISTS (T-221/BUG-746). `scripts/measure_subagent_loop.py` stood at 102,312 bytes against
the declared deep-tier review cap of 100,000 (`config/r5_review_gate.yaml#deep.max_source_chars`, anchored
on a MEASURED reviewer context: 98,664 chars reviewed, 152,853 crashed the server). An oversized file can
never carry a whole-file R5 APPROVE, so every change to it was unlandable. It was SPLIT along a measured
seam, never trimmed: the functions below depend on nothing above them.

WHY `_yaml` LIVES HERE AND NOT IN ITS CALLER. It is used INSIDE this block (engine_block/engine_facts read
the declaration through it) and was defined after it in the original file. A straight move would have made
the new module import from its own importer - a cycle - so the helper travels with its callers, and the
main module imports it back.

THE THREE PATH CONSTANTS HAVE ONE HOME (C12): ROOT, CONFIG and ENGINE are defined here and imported by the
measurement module, so no second copy of a path exists in the tree.
"""
from __future__ import annotations

import pathlib
from typing import Any


ROOT = pathlib.Path(__file__).resolve().parent.parent
CONFIG = ROOT / "config/agent_context.yaml"
ENGINE = ROOT / "config/engine.yaml"

def engine_block() -> dict[str, Any]:
    """WHICH ENGINE this receipt measured: the referent any A/B rule compares (BUG-1018).

    MEASURED 2026-10-25: the pre-swap baseline (15:22) and the post-swap battery (19:12) BOTH
    carried no engine identity, so T-200's pre-declared rule had to INFER the baseline's engine
    from the install timeline. A receipt that does not name its engine cannot support a
    comparison, and a version written into a task description is not a reading (D-3034, D-3150).
    The mlx_lm dist-info name is the strongest cheap identifier: it carries the exact build
    (0.32.3.dev8+g0d4d3d04f) that every fixture verdict below is a statement ABOUT.
    """
    import plistlib

    conf = _yaml(ENGINE)["engine"]
    bundle = pathlib.Path(conf["bundle"])
    block: dict[str, Any] = {"bundle": str(bundle), "app_version": None, "mlx_lm": None}
    plist = bundle / "Info.plist"
    if plist.exists():
        try:
            block["app_version"] = plistlib.loads(plist.read_bytes()).get("CFBundleShortVersionString")
        except (OSError, ValueError, plistlib.InvalidFileException):
            block["app_version"] = "unreadable"      # reported, never guessed (C16)
    dist = sorted((bundle / conf["oracle_site"]).glob("mlx_lm-*.dist-info"))
    block["mlx_lm"] = dist[0].name if dist else None
    return block

# ── THE ENGINE'S OWN WITNESS: ONE HOME FOR THE BATTERY AND THE EMISSION GATE (BUG-1079, 2026-10-27) ─────
# A turn that emits NO tool call arrives as empty content with finish_reason=stop|length whether the model
# DECLINED or the engine's harmony parser ATE the call: the two are byte-identical from outside, so no reading of
# the API response can separate them and only the engine's own log can. This block was written for the T-213 gate
# (scripts/harmony_red_loop.py) and MOVED here when BUG-1079 was fixed, because the T-199 battery was reading the
# parser's failures as "the instrument cannot see this model" - the BUG-375 shape one layer in. One definition,
# two readers (D-3200 clause 2). Path and markers come from config/engine.yaml, never restated (C12).
def engine_facts() -> dict[str, Any]:
    """The engine block plus its log path and markers, with a FATAL on a missing key (C16: no invented value)."""
    conf = _yaml(ENGINE)["engine"]
    log = pathlib.Path(str(conf.get("log") or "").replace("~", str(pathlib.Path.home())))
    markers = conf.get("log_markers") or {}
    missing = [key for key in ("harmony_parse_error", "eviction", "completion") if not markers.get(key)]
    if not conf.get("log") or missing:
        raise SystemExit(f"FATAL: config/engine.yaml#engine is missing log/markers ({missing}) - this instrument "
                         f"cannot attribute a lost tool call without the engine's own witness (C16/C12)")
    return {"conf": conf, "log": log, "markers": markers}


def log_offset(path: pathlib.Path) -> int:
    """Byte offset of the log's end NOW: every line after it belongs to the turn about to be issued."""
    return path.stat().st_size


def log_since(path: pathlib.Path, offset: int) -> list[str]:
    """The lines written since `offset`. A read failure is LOUD (C16) - an unattributable turn is not a reading.

    A log that SHRANK below `offset` was rotated or truncated between the two reads, so the turn's window is not
    merely empty - it is UNKNOWN, and reading it as "0 parse errors" is BUG-1079 one layer in (a silent
    mis-attribution dressed as a clean window). This refuses rather than guesses (C16)."""
    if path.stat().st_size < offset:
        raise RuntimeError(f"engine log SHRANK below offset {offset} (rotation or truncation): this turn's window "
                           f"is UNATTRIBUTABLE")
    try:
        with path.open("r", encoding="utf-8", errors="replace") as handle:
            handle.seek(offset)
            return handle.read().splitlines()
    except OSError as exc:                                    # pragma: no cover - preflight proves the log opens
        raise RuntimeError(f"engine log became unreadable at offset {offset}: {exc}") from exc


def window(lines: list[str], markers: dict[str, str], model: str) -> dict[str, Any]:
    """PURE: what the ENGINE said during one turn's byte window. Foreign-model lines are counted, not ignored:
    a second client on the engine makes every count in this window unattributable (reported, never hidden)."""
    parse = [line for line in lines if markers["harmony_parse_error"] in line]
    stream = [line for line in lines if markers.get("harmony_stream_fallback") and
              markers["harmony_stream_fallback"] in line]
    evict = [line for line in lines if markers["eviction"] in line]
    pressure = [line for line in lines if markers.get("prefill_pressure") and
                markers["prefill_pressure"] in line]
    completions = [line for line in lines if markers["completion"] in line]
    foreign = [line for line in completions if f"model={model}," not in line]
    return {"parse_errors": len(parse) + len(stream), "evictions": len(evict),
            "prefill_pressure": len(pressure), "completions": len(completions),
            "foreign_completions": len(foreign),
            "evidence": (parse + stream + evict)[:4]}


def classify_turn(message: dict[str, Any], finish_reason: str, win: dict[str, Any]) -> tuple[str, str]:
    """PURE: a turn that emitted NO tool call is one of FOUR things, and they are not interchangeable.

    'engine_parse_error' - the engine logged a refused tool header in this turn's window: the call was LOST.
                           This is BUG-951 symptom 2, and the log is the only witness (a lost call and a spent
                           allowance both arrive as empty content with finish_reason=length).
    'answered'           - the model answered in words where a call was owed (a drop: the loop cannot proceed).
    'silent_stop'        - empty content, finish_reason=stop, no parse error: a real non-answer (a drop).
    'allowance'          - empty content, finish_reason=length, NO parse error anywhere in the window: the turn
                           spent its whole allowance and the instrument cannot see the model (UNMEASURED).

    The ORDER is the whole point, and it is why this function is shared rather than written twice: a parse error
    is checked FIRST, so the shape the T-199 battery recorded as "spent its whole token allowance" (2026-10-27
    16:10, 16:12 - gpt-oss, finish_reason=length, 1024 tokens) is attributed to the parser that failed rather
    than to an allowance it never reached (BUG-1079). The allowance wording itself is NOT restated here: it comes
    from turn_unmeasured, so the battery and the gate cannot drift apart on one sentence.
    """
    if win["parse_errors"] > 0:
        return "engine_parse_error", (f"the engine's own log refused a tool header in this turn's window "
                                      f"({win['parse_errors']} line(s)); the call was LOST, not declined")
    content = str(message.get("content") or "").strip()
    if content:
        return "answered", f"answered in words where a call was owed: {content[:80]!r}"
    if str(finish_reason or "") == "length":
        return "allowance", turn_unmeasured(message, finish_reason)
    return "silent_stop", "empty content with finish_reason=stop and no parse error: a real non-answer"


def no_call_verdict(kind: str, why: str, evictions: int) -> tuple[str, str]:
    """PURE: the BATTERY's verdict for a turn that emitted no tool call - the BUG-1079 mapping, in one place.

    ORDER IS THE READING (D-3200 clause 3, applied to the battery as well as to the gate):
      a PARSE ERROR means the call was LOST -> FAIL, and the detail names the parser, because a lost call is a
        failure of the loop the battery exists to measure. Before this fix the same shape read UNMEASURED, i.e.
        "the instrument cannot see this model" - two of four gpt-oss rows were silently RED.
      an EVICTION in the same window is a SECOND sufficient cause (BUG-950 mechanism A: two resident models
        thrash, the engine deep-resets, the stream dies) -> UNMEASURED, never charged to the model. A parse error
        outranks it: an eviction cannot make a parser refuse a header it was given.
      a SPENT ALLOWANCE with neither is the instrument's own limit -> UNMEASURED (the reading this bug must not
        delete: the boundary between the two is the whole point of the fix).
    ('', why) means the turn was a real answer and the fixture's own grader decides - this function never grades.
    """
    if kind == "engine_parse_error":
        return "FAIL", (f"{why} - BUG-1079: the battery used to report this shape as UNMEASURED (an allowance "
                        f"limit); the engine's own log says the parser refused the header")
    if evictions > 0:
        return "UNMEASURED", (f"an engine EVICTION fell inside this turn's window ({evictions} line(s)) - a second "
                              f"sufficient cause for a lost call (BUG-950 mechanism A), so this row is not a "
                              f"verdict about the model")
    if kind == "allowance":
        return "UNMEASURED", why
    return "", why


def _yaml(path: pathlib.Path) -> dict[str, Any]:
    """Read one declared YAML file (the repository's own idiom: a local import, no helper invented)."""
    import yaml
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}

def turn_unmeasured(message: dict[str, Any], finish_reason: str) -> str:
    """PURE: did this turn spend its whole allowance without saying anything? A reasoning model that answers in
    `reasoning_content` returns an EMPTY content and no tool calls, and that is NOT a tool-calling verdict - it is
    an unmeasured model (reported, never graded: C16/BUG-375, a probe's limit is not a fact about its subject)."""
    if str(message.get("content") or "").strip():
        return ""
    if str(finish_reason or "") != "length":
        return ""
    return ("the turn spent its whole token allowance (finish_reason=length) and returned no content - the "
            "instrument cannot see this model at this allowance, so this is UNMEASURED, not a FAIL")


