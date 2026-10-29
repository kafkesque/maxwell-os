#!/usr/bin/env python3
"""emission_gate.py - D-3205 G4 / T-220: THE EMISSION GATE AT THE ROLE'S REAL CONTEXT SIZE.

WHY THIS EXISTS (measured, not asserted). AGENT_LOOP_SHORT is bound to gpt-oss-20b-MXFP4-Q8 (D-3104,
owner word D-3202 with a bounded retry guard as precondition). Every emission receipt for that role is a
fixture-sized certificate: 228-1000 tokens of prompt. D-3205 clause (4) names the hole — "a fixture-sized
certificate does not travel" — and G4 is the last un-run readiness gate: it has NEVER been run at the
role's declared working set (26,214 tokens).

WHAT IT MEASURES. ONE turn, padded to the role's declared working set, asking the model to emit the SAME
tool call the small fixtures ask for. It records the three facts a timing measurement owes (TTFT, decode
rate, wall clock), the three-way wall reading (INSIDE / OVER_BUDGET / EXCEEDED), and whether a tool call
was emitted and whether it was correct.

ATTRIBUTION RULE (D-3200 clause 2 / D-3205 G7 / T-220 blocked_by_reading_20261029). A verdict is
attributable to the engine's own witness only. A turn confounded by BUG-951 (the parser refused the
header -> the call was LOST; or the model spent its whole allowance) reads UNMEASURED, never a FAIL about
emission. A turn that EXCEEDED the transport wall reads UNMEASURED (a timeout is no reading). A turn whose
engine-log window ROTATED/truncated mid-turn reads UNMEASURED (BUG-1110: the window is unattributable, but
the wall clock and reply are still recorded). A turn that emitted NO tool call within budget, with a clean
window, is a DROP — a real fact about emission at 26k — and reads FAIL. The verdict vocabulary is the three
the gate can honestly return: PASS / UNMEASURED / FAIL.

NO VALUE LIVES HERE (C12). The filler, the chars-per-token rate, the working set, the budget, the base_url,
the key and the allowance are all read from config; the HTTP call, the declaration reader, the budget and
the engine identity are REUSED from scripts/measure_subagent_loop.py (C19 — a second copy is the drift
class). The only file written is the receipt, through pipeline.io_guard.safe_write.

Usage:
  python3 scripts/emission_gate.py                  # one turn on AGENT_LOOP_SHORT at the class working set
  python3 scripts/emission_gate.py --model MODEL    # one turn on a different served model
  python3 scripts/emission_gate.py --selftest       # known-answer controls for the PURE verdict; no model
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import sys
import tempfile
import time
import urllib.error
from typing import Any

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

# REUSE, NEVER COPY (C19): the HTTP call, the declaration reader, the budget, the engine identity, the
# allowance and the shared classify_turn/window already exist in the loop instrument (the same contract
# scripts/harmony_red_loop.py and scripts/dependent_chain_fixture.py sign).
from measure_subagent_loop import (  # noqa: E402  (path is set above, deliberately)
    TOOL,
    TransportWallExceeded,
    ask,
    budget_s,
    call_timeout_s,
    classify_turn,
    declaration,
    engine_block,
    engine_facts,
    instrument_allowance,
    log_offset,
    log_since,
    make_fixture,
    wall_reading,
    warmup,
    window,
)

from pipeline.io_guard import safe_write  # noqa: E402  (path is set above, deliberately)

CONFIG = ROOT / "config/agent_context.yaml"
EVIDENCE = ROOT / "governance" / "evidence"

#: The corrupt-name marker BUG-951 symptom 1 leaks into tool-call names (measured 2026-10-27). A name that
#: carries it is a confound, not a verdict about the model.
CORRUPT_MARKERS = ("<|channel|>", "<|")


def _yaml(path: pathlib.Path) -> dict[str, Any]:
    import yaml  # noqa: PLC0415 — deferred; yaml is a declared repo dependency

    with path.open("r", encoding="utf-8") as handle:
        return yaml.safe_load(handle) or {}


def _declared(*path: str) -> Any:
    """Read one value from config/agent_context.yaml, FATAL on absence (C16: no invented value)."""
    node: Any = _yaml(CONFIG)
    for key in path:
        if not isinstance(node, dict) or key not in node:
            raise SystemExit(f"FATAL: config/agent_context.yaml#{'.'.join(path)} is absent - refusing to invent "
                             f"it (C16/C12)")
        node = node[key]
    return node


def class_working_set() -> int:
    """The role's declared working set (classes.agent_loop.working_set), the prompt size G4 must reach."""
    value = _declared("classes", "agent_loop", "working_set")
    if not isinstance(value, int) or value <= 0:
        raise SystemExit("FATAL: classes.agent_loop.working_set is not a positive integer (C16)")
    return value


def filler_prefix(working_set: int) -> tuple[str, str, int]:
    """Build ~working_set tokens of filler from the DECLARED filler + chars-per-token rate.

    The chars-per-token rate is an ESTIMATE (config says so itself: a chars-per-token rule is a guess
    wearing a number's clothes). The estimate only chooses how much filler to send; the ACTUAL prompt
    token count is the server's own counter (usage.prompt_tokens) and is what the receipt records. Returns
    (prefix, filler, estimated_chars).
    """
    filler = str(_declared("prefill_budget", "ab_probe", "filler"))
    per_unit = float(_declared("prefill_budget", "ab_probe", "chars_per_token_measured"))
    if not filler or per_unit <= 0:
        raise SystemExit("FATAL: prefill_budget.ab_probe names no usable filler/chars-per-token (C16)")
    chars = int(working_set * per_unit)
    prefix = (filler * (chars // len(filler) + 1))[:chars]
    return prefix, filler, chars


def verdict_for(tool_calls: list[dict[str, Any]], message: dict[str, Any], finish_reason: str,
                win: dict[str, Any], reading: str) -> tuple[str, str]:
    """PURE: the gate's verdict. ORDER IS THE READING.

    PASS        - a tool call was emitted AND its name is uncorrupted, and the turn finished INSIDE the budget.
    FAIL        - a tool call was emitted OVER_BUDGET (emission works but too slow), OR a clean window shows no
                  tool call and no confound (a DROP: the certificate did not travel to 26k).
    UNMEASURED  - the turn is not attributable to the model: EXCEEDED the transport wall, the engine's own log
                  refused a header (BUG-951 lost call), the model spent its whole allowance, or a foreign
                  completion fell inside the window.
    """
    if reading == "EXCEEDED":
        return "UNMEASURED", "the turn did not complete inside the DECLARED transport wall - a timeout is no reading"
    if win["foreign_completions"]:
        return "UNMEASURED", (f"another client's completion line fell inside this turn's window "
                              f"({win['foreign_completions']}) - the counts are not attributable")
    if tool_calls:
        names = [str((call.get("function") or {}).get("name") or "") for call in tool_calls]
        if any(any(marker in name for marker in CORRUPT_MARKERS) for name in names):
            return "UNMEASURED", (f"a corrupted tool-call name arrived ({names!r}) - BUG-951 symptom 1, not a "
                                  f"verdict about the model's emission")
        if reading == "OVER_BUDGET":
            return "FAIL", (f"a tool call was emitted but the turn COMPLETED over the declared budget - "
                            f"emission at 26k works but does not fit the wall ({names!r})")
        return "PASS", f"a tool call was emitted within budget ({names!r})"
    kind, detail = classify_turn(message, finish_reason, win)
    if kind == "engine_parse_error":
        return "UNMEASURED", f"the engine's own log refused a tool header in this turn's window - {detail}"
    if kind == "allowance":
        return "UNMEASURED", detail
    return "FAIL", f"no tool call was emitted within budget with a clean window - {detail}"


def _selftest() -> int:
    """Known-answer controls for the PURE verdict; no model is called."""
    clean = {"parse_errors": 0, "evictions": 0, "foreign_completions": 0}
    call = [{"function": {"name": "read_lines", "arguments": '{"path": "a.txt"}'}}]
    cases: list[tuple[str, str, list[dict[str, Any]], dict[str, Any], str, dict[str, Any], str]] = [
        # (label, want, tool_calls, message, finish_reason, win, reading)
        ("inside correct emission", "PASS", call, {}, "stop", clean, "INSIDE"),
        ("over-budget emission", "FAIL", call, {}, "stop", clean, "OVER_BUDGET"),
        ("corrupted name", "UNMEASURED", [{"function": {"name": "read_lines<|channel|>channel"}}],
         {}, "stop", clean, "INSIDE"),
        ("parse error lost call", "UNMEASURED", [], {}, "length", {"parse_errors": 1, "evictions": 0,
                                                                   "foreign_completions": 0}, "INSIDE"),
        ("spent allowance", "UNMEASURED", [], {}, "length", clean, "INSIDE"),
        ("clean drop answered", "FAIL", [], {"content": "3"}, "stop", clean, "INSIDE"),
        ("exceeded wall", "UNMEASURED", [], {}, "length", clean, "EXCEEDED"),
        ("foreign completion", "UNMEASURED", call, {}, "stop", {"parse_errors": 0, "evictions": 0,
                                                                "foreign_completions": 1}, "INSIDE"),
    ]
    bad: list[str] = []
    for label, want, calls, message, finish, win, reading in cases:
        got, _why = verdict_for(calls, message, finish, win, reading)
        if got != want:
            bad.append(f"{label}: want {want}, got {got}")
    total = len(cases)
    print(f"{'OK' if not bad else 'FAILED'} emission-gate --selftest: {total - len(bad)}/{total}")
    for line in bad:
        print("  FAIL:", line)
    return 1 if bad else 0


def run_gate(decl: dict[str, Any], model: str, budget: float, facts: dict[str, Any],
             working_set: int) -> dict[str, Any]:
    """One padded turn against ONE model; returns the receipt row."""
    url = str(decl["base_url"]).rstrip("/") + "/chat/completions"
    key = str((decl.get("headers") or {}).get("Authorization", ""))
    markers = facts["markers"]
    grant = instrument_allowance(model)
    prefix, filler, chars = filler_prefix(working_set)
    with tempfile.TemporaryDirectory(prefix="emission_gate_") as tmp:
        fixture_dir, _total = make_fixture(pathlib.Path(tmp) / "fixture")
        instruction = ("Call read_lines once for a.txt in the fixture directory. Then answer with the number "
                       "of lines as a single integer.")
        messages: list[dict[str, Any]] = [
            {"role": "system", "content": "You are a sub-agent. You MUST use the provided tool; never guess a "
                                          "count."},
            {"role": "user", "content": prefix + "\n\n" + instruction},
        ]
        cold, cold_error = None, ""
        try:
            cold = warmup(url, key, model)
        except TransportWallExceeded as exc:
            cold_error = str(exc)
        except (urllib.error.URLError, OSError, ValueError) as exc:
            cold_error = f"{type(exc).__name__}: {exc}"

        wall_value = call_timeout_s()
        offset = log_offset(facts["log"])
        tool_calls: list[dict[str, Any]] = []
        message: dict[str, Any] = {}
        finish_reason = ""
        wall = 0.0
        usage: dict[str, Any] = {}
        reading = ""
        unmeasured_reason = ""
        try:
            reply, wall, usage = ask(url, key, model, messages, int(grant["max_tokens"]), tools=[TOOL])
        except TransportWallExceeded as exc:
            reading = "EXCEEDED"
            unmeasured_reason = f"the turn did not complete inside the DECLARED transport wall ({exc})"
        except urllib.error.HTTPError as exc:
            body = ""
            try:
                body = exc.read().decode("utf-8", "replace")[:300]
            except OSError:                                    # pragma: no cover - body already gone
                body = "<unreadable>"
            unmeasured_reason = (f"the ENGINE refused the request (HTTP {exc.code}: {body}) - a transport "
                                 f"refusal is not a fact about the model")
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
            unmeasured_reason = f"the turn did not complete ({type(exc).__name__}: {exc})"

        if reading != "EXCEEDED" and not unmeasured_reason:
            # The API reply and wall clock are attributable facts about THIS turn and are captured first; the
            # engine log only decides WHY a call was absent (BUG-951 parse error vs allowance) and whether the
            # window was clean (foreign completions).
            choice = (reply.get("choices") or [{}])[0]
            message = choice.get("message") or {}
            tool_calls = message.get("tool_calls") or []
            finish_reason = str(choice.get("finish_reason") or "")
            reading = wall_reading(wall, budget, wall_value)
            try:
                lines = log_since(facts["log"], offset)
                win = window(lines, markers, model)
            except RuntimeError as exc:
                # BUG-1110: the engine log rotates daily at midnight, so a turn that straddles the boundary has
                # an UNATTRIBUTABLE window. The reply and wall clock above are still real; only the log-dependent
                # classification is lost, so the turn reads UNMEASURED (never a FAIL, never a silent guess).
                win = {"parse_errors": 0, "evictions": 0, "foreign_completions": 0}
                unmeasured_reason = (f"the engine log rotated/truncated during this turn's window ({exc}) - "
                                     f"the window is UNATTRIBUTABLE (BUG-1110)")
            if not unmeasured_reason:
                if win["foreign_completions"]:
                    unmeasured_reason = (f"another client's completion line appeared in this turn's window "
                                         f"({win['foreign_completions']}) - the counts are not attributable")
                elif not tool_calls:
                    kind, _detail = classify_turn(message, finish_reason, win)
                    if kind == "engine_parse_error":
                        unmeasured_reason = "the engine's own log refused a tool header in this turn's window"
                    elif kind == "allowance":
                        unmeasured_reason = _detail
        else:
            win = {"parse_errors": 0, "evictions": 0, "foreign_completions": 0}

        verdict, detail = verdict_for(tool_calls, message, finish_reason, win, reading)
        if unmeasured_reason and verdict != "UNMEASURED":
            verdict, detail = "UNMEASURED", unmeasured_reason
        names = [str((call.get("function") or {}).get("name") or "") for call in tool_calls]
        return {
            "model": model,
            "verdict": verdict,
            "detail": detail,
            "working_set_declared": working_set,
            "filler": filler,
            "estimated_prefix_chars": chars,
            "prompt_tokens": (usage or {}).get("prompt_tokens"),
            "cached_tokens": ((usage or {}).get("prompt_tokens_details") or {}).get("cached_tokens"),
            "completion_tokens": (usage or {}).get("completion_tokens"),
            "ttft_s": (usage or {}).get("time_to_first_token"),
            "prefill_tps": (usage or {}).get("prompt_tokens_per_second"),
            "decode_tps": (usage or {}).get("generation_tokens_per_second"),
            "wall_s": round(wall, 2),
            "finish_reason": finish_reason,
            "tool_call_names": names,
            "answer": str(message.get("content") or "").strip()[:120],
            "wall_reading": reading,
            "transport_timeout_s": wall_value,
            "cold_load_s": cold,
            "cold_load_error": cold_error,
            "allowance": grant["max_tokens"],
            "allowance_provenance": grant.get("provenance"),
            "budget_s": budget,
            "temperature": 0.0,
        }


def main() -> int:
    ap = argparse.ArgumentParser(description="D-3205 G4 / T-220: the emission gate at the role's real context size")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--model", default=None, help="model to measure; defaults to AGENT_LOOP_SHORT")
    ap.add_argument("--out", default="", help="override the receipt path (default: a timestamped evidence file)")
    args = ap.parse_args()

    if args.selftest:
        return _selftest()

    decl = declaration()
    budget = budget_s()
    facts = engine_facts()
    working_set = class_working_set()
    if args.model:
        model = args.model
    else:
        assignments = _yaml(ROOT / "config" / "model_assignments.yaml")
        model = str(assignments["harness_roles"]["AGENT_LOOP_SHORT"]["model"])

    row = run_gate(decl, model, budget, facts, working_set)
    stamp = time.strftime("%Y%m%d_%H%M%S")
    out = pathlib.Path(args.out) if args.out else EVIDENCE / f"EMISSION_GATE_{stamp}_{model}.json"
    receipt = {
        "schema_version": "1.0",
        "measured_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "gate": "D-3205 G4 - the emission gate at the role's real context size (T-220)",
        "fixture_script": "scripts/emission_gate.py",
        "script_sha256": hashlib.sha256(pathlib.Path(__file__).read_bytes()).hexdigest()[:16],
        "engine": engine_block(),
        "engine_log": str(facts["log"]),
        "per_turn_budget_s": budget,
        "transport_wall": {
            "timeout_s": call_timeout_s(),
            "per_turn_budget_s": budget,
            "rule": "BUG-1085/D-3203 clause 5: call_timeout_s() = per_turn_budget_s + transport_slack_s",
        },
        "temperature": 0.0,
        "row": row,
    }
    safe_write(out, json.dumps(receipt, indent=2) + "\n")
    print(f"VERDICT {row['verdict']}: {row['detail']}")
    print(f"  prompt_tokens={row['prompt_tokens']}  ttft_s={row['ttft_s']}  prefill_tps={row['prefill_tps']}  "
          f"decode_tps={row['decode_tps']}  wall_s={row['wall_s']}  reading={row['wall_reading']}")
    print(f"  tool_call_names={row['tool_call_names']}  finish_reason={row['finish_reason']}")
    print(f"  receipt={out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
