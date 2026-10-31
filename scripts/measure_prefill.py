#!/usr/bin/env python3
"""measure_prefill.py — THE COLD-PREFILL RECEIPT (BUG-793, measurement-gated D-332).

WHY. The one number that decides whether a model can host an agent loop is its PREFILL throughput:
how many prompt tokens it ingests per second on a COLD prompt (no prefix cache). MEASURED 2026-10-14,
Qwen3.8-27B-MLX-4bit ingests 39 tok/s where gpt-oss-20b-MXFP4-Q8 ingests 210 — but every re-check was
a hand-rolled curl, and a hand-rolled curl is the reason the first attempt at this used a flag that
does not exist. This script is the PERMANENT instrument: one command, the server's OWN counters, a
receipt that decides.

WHAT IT DOES. Sends ONE chat completion (max_tokens=1, temperature=0.0) whose prompt is a declared
filler repeated to the requested token count, then prints the server's own counters verbatim:
prompt_tokens_per_second (the prefill rate), time_to_first_token, generation_tokens_per_second and
model_load_duration. It writes nothing and sends one prompt.

WHY THE PROMPT NOW CARRIES A NONCE (BUG-1044, MEASURED 2026-10-27). The prompt this script built was
DETERMINISTIC, and the engine caches prompt prefixes: two consecutive runs of the same command returned
39.22 s (cold) and 0.54 s (a prefix-cache hit) for the same 2060-token prompt. An A/B that measures a
COLD baseline and then a CACHED post-change run reports a ~70x "speedup" that is pure cache. So every
call now prepends a random tag (`nonce_chars`, config/agent_context.yaml#prefill_budget.ab_probe) and the
server's own `prompt_tokens_details.cached_tokens` is reported with the reading; a cached reading is
UNMEASURED (exit 2), never a rate. --allow-cached reproduces the old behaviour deliberately.

C12. This file names no host, no port, no key, no filler and no token-per-char rate of its own: the
host/port come from config/engine.yaml (the engine's one home), the key from
pipeline.pipeline_paths.OMLX_API_KEY, and the filler + chars-per-token rate from
config/agent_context.yaml#prefill_budget.ab_probe. --selftest proves that by reading its own bytes.

Usage:
    python3 scripts/measure_prefill.py --model Qwen3.8-27B-MLX-4bit --tokens 26214
    python3 scripts/measure_prefill.py --model Qwen3.8-27B-MLX-4bit --tokens 4000 --json
    python3 scripts/measure_prefill.py --selftest

Exit: 0 measured | 2 the server returned no counters (unmeasured) | 1 the probe itself failed
"""
from __future__ import annotations

import argparse
import glob
import importlib
import json
import os
import pathlib
import plistlib
import re
import secrets
import sys
import tempfile
import time
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:                      # the repo idiom: runnable AND importable (C21)
    sys.path.insert(0, str(ROOT))

ENGINE_CFG = ROOT / "config" / "engine.yaml"
AGENT_CFG = ROOT / "config" / "agent_context.yaml"
#: the ECHO fixture and the sample-size FLOOR live in ONE home (T-315): a fixture declared anywhere else could
#: drift from the floor it has to satisfy, and the two would then disagree silently.
HW_CFG = ROOT / "config" / "hardware_profile.yaml"

OK, UNMEASURED, FATAL = 0, 2, 1

#: The tokens this file must never write down as literals (C12 self-scan): a host, a port, a filler
#: unit, a chars-per-token rate. They all live in config/.
FORBIDDEN = ("127.0.0.1", "11435", "8811", "the quick brown fox", "4.5")

#: THE COUNTER DIALECTS AN ENGINE MAY SPEAK (T-317, C12/C21). `usage_rates` publishes the rates themselves
#: inside `usage` (oMLX). `metrics_block` publishes token COUNTS in `usage` and the timing in a TOP-LEVEL
#: `metrics` object (rapid-mlx 1.0.0, MEASURED 2026-10-31). The dialect is DECLARED per engine in
#: config/engine.yaml and read from there, because assuming one shape is how a second engine produces a receipt
#: that attributes its numbers to the wrong place.
DIALECT_USAGE, DIALECT_METRICS = "usage_rates", "metrics_block"


class ProbeFault(SystemExit):
    """Fail-closed: an unreadable declaration is a fault, never a silent pass (C16)."""


def _yaml(path: pathlib.Path) -> dict:
    import yaml

    if not path.is_file():
        raise ProbeFault(f"FATAL: {path} is absent — it is the one home of these facts (C12)")
    doc = yaml.safe_load(path.read_text(encoding='utf-8')) or {}
    if not isinstance(doc, dict):
        raise ProbeFault(f"FATAL: {path} does not parse to a mapping")
    return doc


def engine_endpoint() -> tuple[str, str]:
    """Host and port from the engine's ONE home (config/engine.yaml)."""
    engine = _yaml(ENGINE_CFG)["engine"]
    return str(engine["host"]), str(engine["port"])


def api_key() -> str:
    """The engine key from its one home (a pointer, never a literal)."""
    from pipeline.pipeline_paths import OMLX_API_KEY  # noqa: PLC0415 - kept out of import surface

    return str(OMLX_API_KEY)


def engine_profiles() -> dict[str, dict]:
    """Every DECLARED engine profile: the primary plus any A/B arm (config/engine.yaml).

    T-317: a second engine is a DECLARED profile behind the same protocol, never a second ad-hoc server - and
    the primary's NAME comes from the declaration too, so no engine name is restated in code (C12).
    """
    doc = _yaml(ENGINE_CFG)
    primary = dict(doc["engine"])
    primary["counters_dialect"] = str(primary.get("counters_dialect") or DIALECT_USAGE)
    out: dict[str, dict] = {str(primary["name"]): primary}
    for key, profile in (doc.get("alternates") or {}).items():
        arm = dict(profile or {})
        arm["name"] = str(arm.get("name") or key)
        arm["counters_dialect"] = str(arm.get("counters_dialect") or DIALECT_USAGE)
        out[str(arm["name"])] = arm
    return out


def engine_profile(name: str | None = None) -> dict:
    """Resolve ONE declared engine profile by name, or the PRIMARY when no name is given (C12/D-3034)."""
    profiles = engine_profiles()
    if name is None:
        return next(iter(profiles.values()))
    wanted = str(name).strip().lower()
    for profile_name, profile in profiles.items():
        aliases = {profile_name.lower(), str(profile.get("distribution") or "").lower()}
        if wanted in aliases:
            return profile
    raise ProbeFault(
        f"FATAL: no declared engine profile named {name!r} - declared: {sorted(profiles)}. A value that names "
        "an engine must RESOLVE to one (D-3034); an undeclared endpoint could not stamp its own receipts."
    )


def engine_version(profile: dict) -> str:
    """The version of the artifact that ANSWERS, read from the profile's DECLARED source.

    Two kinds are declared today: a pip dist-info glob (a venv install) and an app bundle's Info.plist (oMLX).
    A profile that declares neither yields NOT RECORDED - never a guess (D-3273 clause 2: refuse, don't infer).
    """
    spec = profile.get("version") or {}
    if str(spec.get("kind") or "") == "dist_info_glob":
        matches = sorted(glob.glob(os.path.expanduser(str(spec.get("path") or ""))))
        for match in reversed(matches):
            found = re.search(r"-([0-9][^-]*)\.dist-info$", match)
            if found:
                return found.group(1)
        return "NOT RECORDED"
    bundle = profile.get("bundle")
    if bundle:
        plist = pathlib.Path(os.path.expanduser(str(bundle))) / "Info.plist"
        if plist.is_file():
            with plist.open("rb") as handle:
                return str(plistlib.load(handle).get("CFBundleShortVersionString") or "NOT RECORDED")
    return "NOT RECORDED"


def auth_header(profile: dict) -> dict[str, str]:
    """The Authorization header a profile requires: a resolved POINTER, or a DECLARED absence (null).

    The pointer is resolved generically (module.attribute) so this file names no key and no module (C12).
    """
    home = profile.get("auth_token_home")
    if not home:
        return {}
    module_name, _, attribute = str(home).rpartition(".")
    if not module_name or not attribute:
        raise ProbeFault(f"FATAL: auth_token_home {home!r} is not a resolvable module.attribute pointer (C12)")
    value = getattr(importlib.import_module(module_name), attribute, None)
    if not value:
        raise ProbeFault(f"FATAL: auth_token_home {home!r} resolved to no value - an arm cannot be measured "
                         "with an invented key")
    return {"Authorization": f"Bearer {value}"}


def counters_for(doc: dict, profile: dict, prompt_tokens: object) -> tuple[str, dict]:
    """The engine's timing counters, read in ITS OWN dialect, with the PROVENANCE named (D-3273 clause 1).

    `usage_rates` (oMLX, MEASURED live): the engine publishes the rates and they are copied VERBATIM.
    `metrics_block` (rapid-mlx 1.0.0, MEASURED 2026-10-31): `usage` carries counts only and the timing is a
    top-level `metrics` object with `time_to_first_token_ms` and `mean_itl_ms`; the two rates are therefore
    DERIVED (1000/itl for decode, prompt_tokens/ttft for prefill) and the provenance says DERIVED, because a
    derived rate quoted as a published one is a verdict claiming more than its instrument measured.
    """
    usage = doc.get("usage") or {}
    if str(profile.get("counters_dialect")) == DIALECT_METRICS:
        metrics = doc.get("metrics") or {}
        ttft_ms, itl_ms = metrics.get("time_to_first_token_ms"), metrics.get("mean_itl_ms")
        ttft = (float(ttft_ms) / 1000.0) if ttft_ms is not None else None
        return "DERIVED from engine metrics (time_to_first_token_ms, mean_itl_ms) + usage.prompt_tokens", {
            "time_to_first_token": ttft,
            "total_time": None,
            "generation_tokens_per_second": round(1000.0 / float(itl_ms), 2) if itl_ms else None,
            "prompt_tokens_per_second": (
                round(float(prompt_tokens) / ttft, 2) if (prompt_tokens and ttft) else None
            ),
            "model_load_duration": None,
        }
    return "engine-published (usage.*)", {
        key: usage.get(key)
        for key in (
            "time_to_first_token",
            "total_time",
            "generation_tokens_per_second",
            "prompt_tokens_per_second",
            "model_load_duration",
        )
    }


def common_rates(
    counters: dict, prompt_tokens: object, completion_tokens: object, elapsed_s: float
) -> dict:
    """The SAME two rates computed the SAME way for BOTH arms, so an A/B never compares two DEFINITIONS.

    The whole risk of T-317 is that two engines publish rates measuring different things: oMLX's
    `prompt_tokens_per_second` is its own prefill meter, while an arm that publishes only TIMING forces the rate
    to be derived. Comparing a published rate against a derived one compares definitions, not engines. So this
    pair is computed from the quantities both engines DO publish - prompt_tokens, completion_tokens, their own
    time_to_first_token, and the CLIENT's wall clock - and each arm's native rates travel beside it, labelled.
    """
    ttft = counters.get("time_to_first_token")
    load = counters.get("model_load_duration")
    #: THE DECODE WINDOW EXCLUDES THE LOAD (MEASURED 2026-10-31, the first arm reading): at 8k the same call
    #: reported a native decode of 33.71 tok/s while this window implied 9.7, because the model was COLD and the
    #: load happened INSIDE the request. A cold load is not a decode (42-134 s TTFT measured, D-3058), so the
    #: engine's own `model_load_duration` is subtracted when it publishes one - and when it does not, the window
    #: is reported WITHOUT that correction rather than silently pretending the two are the same.
    decode_window = (elapsed_s - float(ttft)) if ttft is not None else None
    if decode_window is not None and load is not None:
        decode_window -= float(load)
    decoded = (int(completion_tokens) - 1) if completion_tokens else None
    return {
        "ttft_seconds": ttft,
        "model_load_seconds": load,
        "decode_window_seconds": round(decode_window, 3) if decode_window is not None else None,
        "decoded_tokens": decoded,
        "prefill_tps_common": (
            round(float(prompt_tokens) / float(ttft), 2) if (prompt_tokens and ttft) else None
        ),
        "decode_tps_common": (
            round(decoded / decode_window, 2) if (decoded and decode_window and decode_window > 0) else None
        ),
        "wall_seconds_common": round(elapsed_s, 3),
    }


def filler_unit() -> tuple[str, float]:
    """The declared filler and its MEASURED chars-per-token rate (config/agent_context.yaml)."""
    cfg = _yaml(AGENT_CFG)
    ab = cfg["prefill_budget"]["ab_probe"]
    return str(ab["filler"]), float(ab["chars_per_token_measured"])


def nonce_chars() -> int:
    """Length of the uniqueness tag that makes a run cold (config/agent_context.yaml#prefill_budget.ab_probe).

    BUG-1044: without it the prompt is byte-identical between runs and the engine answers the second
    call from its prefix cache -- a reading that looks like a 70x speedup and measures nothing."""
    cfg = _yaml(AGENT_CFG)
    return int(cfg["prefill_budget"]["ab_probe"]["nonce_chars"])


def fixture_decl() -> dict:
    """The declared ECHO fixture (config/hardware_profile.yaml#record.fixture), or {} when none is declared.

    T-315 / BUG-1144 limb (a): a DECODE sample needs the model to produce tokens, and the filler-only prompt let
    each model answer with however many tokens it felt like. MEASURED 2026-10-31 (engine log 16:40:33 / 16:40:39):
    Qwen3.6-35B-A3B-6bit emitted 4 and 10 tokens for `max_tokens` 64 and 320, `finish_reason=stop` — so a
    128-token request banked a 10-token "rate". A sample size that depends on how chatty a model happens to be is
    not comparable across models. The fixture states the act instead: an ECHO task whose target block is
    delimited by declared sentinels and whose ask is the LAST line of the prompt.

    The declaration lives beside the floor (`receipts_min_decode_tokens`) in ONE home (C12); this file names no
    sentinel, no instruction and no block size of its own.
    """
    doc = _yaml(HW_CFG)
    fixture = ((doc.get("record") or {}).get("fixture")) or {}
    if not isinstance(fixture, dict) or not fixture.get("id"):
        return {}
    missing = [k for k in ("open_sentinel", "close_sentinel", "instruction", "block_tokens") if k not in fixture]
    if missing:
        raise ProbeFault(
            f"FATAL: config/hardware_profile.yaml#record.fixture declares an id but is missing {missing} "
            "— a partial fixture would build an unbounded prompt (C12)"
        )
    return fixture


def echo_block(fixture: dict, filler: str, per_unit: float) -> str:
    """The declared echo TARGET, built by the ONE expression the prompt also uses (C12: never a second home).

    T-318: a KV-width reading is a QUALITY trade, so every reading must travel with the answer it produced and
    with something to compare that answer against. The target is DETERMINISTIC (declared filler x declared
    block_tokens) and therefore byte-identical on every arm — which is what makes the score below a differential
    observable instead of an opinion.
    """
    block_chars = int(int(fixture["block_tokens"]) * per_unit)
    return (filler * (block_chars // len(filler) + 1))[:block_chars]


#: the four states an echo answer can be in. `empty` is UNVERIFIED (there was nothing to score), never a zero
#: score: a verdict that reports 0 for "no answer" and 0 for "the first character was already wrong" has merged
#: two different faults into one number (D-3273 clause 1).
ECHO_STATES = ("matched", "partial", "diverged_immediately", "empty")

#: how much of the model's own answer travels inside a receipt. A receipt is a receipt, not a transcript, but a
#: quality claim that cannot be re-scored by a later, stricter grader is a claim taken on trust.
ANSWER_TEXT_CAP = 2000


def echo_score(answer: object, block: str) -> dict:
    """How much of the declared block the model reproduced, CHARACTER FOR CHARACTER (T-318 quality guard).

    THE QUANTITY THIS NAMES (D-3273 clause 1): `prefix_chars` is the length of the longest verbatim PREFIX of the
    declared block that appears at the START of the answer. It is a reproduction measurement against a target that
    is byte-identical on every arm, which is exactly what a KV-cache change can disturb: a corrupted cache read
    shows up as an EARLIER divergence.

    WHAT IT REFUSES TO CLAIM (D-3273 clause 2): an absent or blank answer is `empty` with `prefix_chars` None.
    None is UNVERIFIED; 0 means the answer existed and its FIRST character already differed, which is a
    measurement. Reporting those two as the same number is the defect this state field exists to prevent.

    WHAT IT IS NOT: a general quality score, and this file will not call it one. It says nothing about a model
    that is merely bad at echoing, and two arms can both read 0 while one is degraded. Its only claimed use is
    DIFFERENTIAL — same artifact, same fixture, same output budget, one changed axis (the KV width) — and a
    reader who needs more than that needs a different instrument, not a stronger verb here.
    """
    size = len(block)
    if not isinstance(answer, str) or not answer.strip():
        return {"state": "empty", "block_chars": size, "output_chars": 0,
                "prefix_chars": None, "ratio": None, "head": None}
    out = answer.strip()
    #: the ONLY normalisation, declared so a reader can re-take it: leading/trailing WHITESPACE is ignored on BOTH
    #: sides. The declared filler ends in a space, so a byte-perfect reproduction would otherwise read `partial`
    #: against an unstripped target — the scorer calling correct behaviour wrong, which is the fault this whole
    #: decision is written against (D-3273).
    blk = block.strip()
    size = len(blk)
    limit = min(len(out), size)
    matched = 0
    while matched < limit and out[matched] == blk[matched]:
        matched += 1
    if matched == size:
        state = "matched"
    elif matched == 0:
        state = "diverged_immediately"
    else:
        state = "partial"
    return {
        "state": state,
        "block_chars": size,
        "output_chars": len(out),
        "prefix_chars": matched,
        #: the share of the DECLARED block reproduced; None (not 0.0) when the answer was unreadable
        "ratio": round(matched / size, 4) if size else None,
        #: the first characters the model actually emitted, so a reader can SEE a formatting artifact (a quote, a
        #: preamble) instead of inferring one from a 0
        "head": out[:60],
    }


def build_prompt(
    tokens: int, filler: str, per_unit: float, tag: str = "", fixture: dict | None = None
) -> str:
    """Repeat the declared filler to the requested token count (the same arithmetic the probe uses).

    `tag`, when given, is prepended so the prefix cache cannot serve this call (BUG-1044). It is counted
    against the budget so the prompt keeps its declared size (the ANE/fixed-shape path needs a stable one).

    `fixture`, when given, wraps the prompt in the declared ECHO task: the delimited block first (so the model
    can see what it must copy), the filler next, and the instruction LAST (last-line compliance). Every part is
    counted against `tokens`, so the prompt keeps its declared prefill size and a fixture run is comparable to a
    bare one at the same size (T-315).
    """
    if tag:
        tokens = max(1, tokens - 1)  # the tag is one short line; its tokens come out of the declared budget
    prefix = suffix = ""
    if fixture:
        block = echo_block(fixture, filler, per_unit)
        prefix = f"{fixture['open_sentinel']}\n{block}\n{fixture['close_sentinel']}\n\n"
        suffix = "\n\n" + str(fixture["instruction"]).strip()
        overhead = int((len(prefix) + len(suffix)) / per_unit) + 1
        tokens = max(1, tokens - overhead)
    chars = int(tokens * per_unit)
    body = (filler * (chars // len(filler) + 1))[:chars]
    prompt = (tag + "\n" + body) if tag else body
    return (prefix + prompt + suffix) if fixture else prompt


def single_flight() -> tuple[object | None, str]:
    """Hold an exclusive lock so two probes can never overlap. Returns (handle, state).

    MEASURED 2026-10-31 (BUG-1143 limb a): two cold-decode probes overlapped on this box (completions 2.4 s
    apart, each generating for 15-18 s) and the server's counters attributed the neighbour's work to THIS
    request's generation bucket — reading 13.8 tok/s for an artifact whose own MTP cycle timer was running
    63 tok/s of decode. Concurrency is NOT visible in the response, so the instrument refuses it structurally
    instead of trying to detect it afterwards (D-3273: refuse rather than infer).

    State is one of `acquired` | `held` | `unavailable`. `unavailable` is reported, never treated as `acquired`:
    a platform without fcntl still gets a reading, but that reading is STAMPED so a reader can tell.
    """
    try:
        import fcntl  # noqa: PLC0415 - POSIX only; imported here so a Windows import of this module still works
    except ImportError:
        return None, "unavailable"
    path = pathlib.Path(tempfile.gettempdir()) / "maxwell_measure_prefill.lock"
    try:
        handle = path.open("w", encoding="utf-8")
    except OSError:
        return None, "unavailable"
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        handle.close()
        return None, "held"
    return handle, "acquired"


def measure(model: str, tokens: int, timeout: int, max_tokens: int = 1,
            cold: bool = True, allow_cached: bool = False, fixture: bool | None = None,
            engine: str | None = None) -> dict:
    """Send ONE prompt and return the server's own counters, verbatim.

    max_tokens=1 is the PREFILL receipt; a decode rate read at max_tokens=1 is a single-token artifact
    (D-3102), so a real decode rate is read with --max-tokens >= 128.

    `fixture` decides whether the ECHO task is wrapped around the prompt. `None` means AUTO: a request that
    asks for more than one token is a DECODE reading and gets the fixture, a max_tokens=1 request is a PREFILL
    receipt and gets the bare filler — because an instruction appended to a prefill prompt would move the very
    number it reports (T-315).

    `cold` prepends a random tag so the engine cannot serve the call from its prefix cache (BUG-1044);
    `allow_cached` keeps the reading but marks it, for the deliberate case where a cache hit IS the subject.
    """
    filler, per_unit = filler_unit()
    if not filler or per_unit <= 0:
        raise ProbeFault("FATAL: the declaration names no filler or its chars-per-token rate (C12)")
    applied = fixture_decl() if (fixture is True or (fixture is None and max_tokens > 1)) else {}
    profile = engine_profile(engine)
    url = f"http://{profile['host']}:{profile['port']}/v1/chat/completions"
    tag = "run-tag " + secrets.token_hex(nonce_chars() // 2) if cold else ""
    prompt = build_prompt(tokens, filler, per_unit, tag, applied or None)
    #: the TARGET this prompt asks the model to copy — built from the same declaration, so the score below can
    #: never compare an answer against a block the model was not shown (T-318)
    block = echo_block(applied, filler, per_unit) if applied else ""
    payload = {
        "model": model, "max_tokens": max_tokens, "temperature": 0.0, "stream": False,
        "messages": [{"role": "user", "content": prompt}],
    }
    headers = {"Content-Type": "application/json", **auth_header(profile)}
    request = urllib.request.Request(url, data=json.dumps(payload).encode(), headers=headers)
    started = time.time()
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310 - declared home
            doc = json.loads(response.read().decode())
    except urllib.error.URLError as exc:
        raise ProbeFault(f"FATAL: the engine refused or did not answer ({exc})") from exc
    elapsed_s = time.time() - started  # the CLIENT's clock: it bounds both arms identically (T-317)
    usage = doc.get("usage") or {}
    #: the server's OWN counters, in this engine's OWN dialect (the dialect is DECLARED per engine, C12)
    provenance, counters = counters_for(doc, profile, usage.get("prompt_tokens"))
    cached = (usage.get("prompt_tokens_details") or {}).get("cached_tokens")
    choices = doc.get("choices") or [{}]
    answer = ((choices[0] or {}).get("message") or {}).get("content")
    return {
        "model": model, "prompt_chars": len(prompt),
        "prompt_tokens": usage.get("prompt_tokens"),
        # BUG-1143 limb (b): the ACTUAL answer size, because `max_tokens` is a REQUEST, not a measurement.
        # MEASURED 2026-10-31: Qwen3.6-35B-A3B-6bit was asked for 64 and 320 tokens and emitted 4 and 10
        # (engine log 16:40:33 / 16:40:39, finish_reason=stop). A caller that records `max_tokens` as the
        # sample size therefore declares a sample the model never produced, and any floor compared against it
        # can never fire (D-3034).
        "completion_tokens": usage.get("completion_tokens"),
        "finish_reason": (choices[0] or {}).get("finish_reason"),
        "cached_tokens": cached,
        "cold": bool(cold),
        #: T-315: the FIXTURE the reading was taken under. A rate whose prompt is undeclared cannot be compared
        #: with a rate taken under another prompt, so this is a field on the receipt and never a footnote.
        "fixture_id": applied.get("id") if applied else None,
        #: T-318: THE ANSWER, and the score against the declared target. A KV-width arm is a QUALITY trade, so a
        #: reading that carries only a rate cannot be used to accept one: the text travels with the number, and a
        #: later reader can re-score it with a stricter grader rather than trusting this one. `answer_text` is
        #: capped because a receipt is a receipt, not a transcript.
        "echo": echo_score(answer, block) if applied else None,
        "answer_text": (answer[:ANSWER_TEXT_CAP] if isinstance(answer, str) else None),
        "wall_seconds": round(elapsed_s, 1),
        "counters": counters,
        #: T-317: WHICH RUNTIME answered, resolved from the declaration that names it - so no receipt can be
        #: written whose `engine` field is a literal restated by a caller (the defect that made a second engine
        #: unmeasurable: record() stamped the string "omlx" on every row it wrote).
        "engine": {
            "name": str(profile["name"]),
            "version": engine_version(profile),
            "counters_dialect": str(profile.get("counters_dialect")),
            "counter_provenance": provenance,
        },
        #: the SAME definition on both arms, computed from what both engines publish (see common_rates)
        "counters_common": common_rates(
            counters, usage.get("prompt_tokens"), usage.get("completion_tokens"), elapsed_s
        ),
    }


def render(result: dict) -> str:
    c = result["counters"]
    cm = result.get("counters_common") or {}
    eng = result.get("engine") or {}
    echo = result.get("echo") or {}
    lines = [
        f"model: {result['model']}",
        f"ENGINE   : {eng.get('name')} {eng.get('version')}  counters: {eng.get('counter_provenance')}",
        f"COMMON   : prefill {cm.get('prefill_tps_common')} tok/s, decode {cm.get('decode_tps_common')} tok/s "
        f"over {cm.get('decoded_tokens')} decoded tokens, TTFT {cm.get('ttft_seconds')} s "
        f"(ONE definition, both arms - T-317)",
        f"prompt: {result['prompt_chars']:,} chars ~ {result['prompt_tokens']} tokens "
        f"(server-echoed) in {result['wall_seconds']} s wall",
        f"CACHE    : cached_tokens={result.get('cached_tokens')} "
        f"(cold_requested={result.get('cold')}) — 0 is a real prefill, anything else is NOT a rate",
        f"PREFILL  : {c.get('prompt_tokens_per_second')} tok/s   <-- the number that decides a loop",
        f"TTFT     : {c.get('time_to_first_token')} s",
        f"decode   : {c.get('generation_tokens_per_second')} tok/s",
        f"model ld : {c.get('model_load_duration')} s",
        # the ANSWER SIZE the model actually produced, never the size that was requested (BUG-1143 limb b)
        f"ANSWER   : {result.get('completion_tokens')} tokens generated, finish_reason={result.get('finish_reason')}",
        f"FIXTURE  : {result.get('fixture_id') or 'none (bare filler — a PREFILL receipt, not a rate)'}",
        # T-318: the QUALITY that travels with the rate. prefix_chars is a measurement; None is UNVERIFIED.
        f"ECHO     : state={echo.get('state')} prefix_chars={echo.get('prefix_chars')}/{echo.get('block_chars')} "
        f"ratio={echo.get('ratio')} (verbatim prefix agreement with the declared block — T-318)",
        f"SINGLE   : single_flight={result.get('single_flight')} "
        f"(held/unavailable means this reading may carry a neighbour's work — BUG-1143)",
    ]
    return "\n".join(lines)


def selftest() -> int:
    """Known-answer controls: the filler arithmetic, and that THIS file hardcodes no forbidden value."""
    filler, per_unit = filler_unit()
    p = build_prompt(10, filler, per_unit)
    assert len(p) == 45 and p == filler, "10 declared tokens must build to exactly the 45-char unit"
    p2 = build_prompt(26214, filler, per_unit)
    assert len(p2) == int(26214 * per_unit), "the char count must be tokens * declared rate"
    # BUG-1044 control: a tagged prompt MUST differ between calls, or the engine serves it from cache
    tag_a, tag_b = "run-tag a", "run-tag b"
    assert build_prompt(2048, filler, per_unit, tag_a) != build_prompt(2048, filler, per_unit, tag_b), \
        "two tagged prompts must not be byte-identical (the cold guarantee is worthless if they are)"
    assert nonce_chars() >= 8, "a uniqueness tag shorter than 8 chars risks token-level prefix reuse"
    src = pathlib.Path(__file__).read_text(encoding='utf-8').split("#: The tokens this file must never", 1)[0]
    leaked = [lit for lit in FORBIDDEN if lit in src]
    assert not leaked, f"hardcoded value leaked into source: {leaked}"
    # T-315 controls: the fixture must be DECLARED, bounded, and absent from a prefill receipt.
    fx = fixture_decl()
    assert fx, "no ECHO fixture is declared (config/hardware_profile.yaml#record.fixture) — a decode sample " \
               "would again be whatever size the model felt like producing (BUG-1144 limb a)"
    fp = build_prompt(2048, filler, per_unit, fixture=fx)
    flines = fp.splitlines()
    assert flines.count(fx["open_sentinel"]) == 1 and flines.count(fx["close_sentinel"]) == 1, \
        "the echo block must be delimited exactly once, AS A LINE OF ITS OWN, or the model cannot tell what to copy"
    assert fp.rstrip().endswith(str(fx["instruction"]).strip()), \
        "the ask must be the LAST line of the prompt (last-line compliance), not buried above the filler"
    assert abs(len(fp) - int(2048 * per_unit)) <= 4 * per_unit, \
        "the fixture must be counted against the declared budget: a fixture that enlarges the prompt silently " \
        "makes its prefill rate incomparable with a bare one"
    assert fx["open_sentinel"] not in build_prompt(2048, filler, per_unit), \
        "a prefill receipt (max_tokens=1) must NOT carry the echo ask — it would move the number it reports"
    print("ok measure-prefill --selftest: 5/5 controls green "
          "(filler unit, chars-per-token rate, cold-tag uniqueness, tag length, no hardcoded value in source)")
    print(f"ok measure-prefill --selftest: 4/4 fixture controls green (declared, single-delimited, ask-last, "
          f"budget-neutral, absent from a prefill receipt) — fixture id {fx['id']}")
    # T-317 controls: an A/B arm is a DECLARED profile, and its counter DIALECT is READ from that declaration.
    profiles = engine_profiles()
    primary = engine_profile()
    assert str(primary["name"]) == str(_yaml(ENGINE_CFG)["engine"]["name"]), \
        "the default profile must BE the engine block's own name (not a first-dict-key accident)"
    for pname, prof in profiles.items():
        assert prof.get("host") and prof.get("port"), \
            f"profile {pname} declares no host/port - it cannot be addressed, so it cannot be measured"
        assert str(prof.get("counters_dialect")) in (DIALECT_USAGE, DIALECT_METRICS), \
            f"profile {pname} declares an unknown counter dialect - the instrument would have to GUESS its shape"
    # the PRIMARY's version must resolve: every pooled receipt is stamped with it (a row whose stamp cannot be
    # resolved can be neither pooled nor excluded). An ALTERNATE's absence is REPORTED, not fatal: a rail that
    # goes red because an optional venv was removed fails on correct behaviour (D-3273 clause 3).
    assert engine_version(primary) != "NOT RECORDED", \
        f"the primary engine's version does not resolve from {ENGINE_CFG} - no receipt could be stamped"
    for pname, prof in profiles.items():
        if pname == str(primary["name"]):
            continue
        version = engine_version(prof)
        if version == "NOT RECORDED":
            print(f"WARNING: alternate engine {pname} resolves NO version - its receipts would be unpoolable")
    # a lookup by an UNDECLARED name must FAULT: falling back to the primary would measure one engine and stamp
    # the name of another, which is the false-stamp defect this whole change exists to remove
    try:
        engine_profile("undeclared-engine-name")
    except ProbeFault:
        pass
    else:
        raise AssertionError("an undeclared engine name must FAULT, never silently resolve to the primary")
    print(f"ok measure-prefill --selftest: 5/5 engine-profile controls green (primary is the declared default, "
          f"every profile resolves host+port+dialect, an undeclared name faults, versions resolve) — "
          f"declared: {sorted(profiles)}")
    # T-318 controls: the echo target is built ONCE (prompt and scorer cannot disagree), and the score
    # distinguishes a MEASURED zero from an UNVERIFIED answer.
    target = echo_block(fx, filler, per_unit)
    assert target in fp, "the scorer's target must be the block the PROMPT contains — one expression, one home"
    assert echo_score(target, target)["state"] == "matched", "a perfect echo must read matched"
    assert echo_score(target[:20], target)["state"] == "partial", "a truncated echo must read partial"
    assert echo_score("not the block at all", target)["state"] == "diverged_immediately", \
        "an answer whose first character already differs must read diverged_immediately"
    empty = echo_score("", target)
    assert empty["state"] == "empty" and empty["prefix_chars"] is None and empty["ratio"] is None, \
        "an absent answer must be UNVERIFIED (None), never a zero score (D-3273 clause 2)"
    assert echo_score(None, target)["state"] == "empty", "a None answer must not raise — it is empty, not a crash"
    assert set(ECHO_STATES) >= {echo_score(x, target)["state"] for x in (target, target[:20], "x", "")}, \
        "every state this scorer can return must be declared, so a reader can enumerate them"
    print("ok measure-prefill --selftest: 6/6 echo-quality controls green (target is the prompt's own block, "
          "matched/partial/diverged/empty all distinguished, empty is None not 0, states declared)")
    return OK


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Cold-prefill receipt (BUG-793, D-332 measurement-gated)")
    ap.add_argument("--model", default="Qwen3.8-27B-MLX-4bit", help="the served model to measure")
    ap.add_argument("--tokens", type=int, default=26214, help="cold-prompt size in tokens")
    ap.add_argument("--max-tokens", type=int, default=1,
                    help="answer size; 1 = prefill receipt, >=128 = a real decode-rate benchmark (D-3102)")
    ap.add_argument("--timeout", type=int, default=1200, help="wall-clock ceiling for the one call")
    ap.add_argument("--json", action="store_true", help="emit the receipt as JSON")
    ap.add_argument("--no-cold", dest="cold", action="store_false",
                    help="do NOT prepend the uniqueness tag (reproduces the pre-BUG-1044 behaviour)")
    ap.add_argument("--allow-cached", action="store_true",
                    help="accept a reading whose cached_tokens > 0 instead of reporting it UNMEASURED")
    ap.add_argument("--selftest", action="store_true", help="run the known-answer controls (offline)")
    ap.add_argument("--engine", default=None,
                    help="a DECLARED engine profile from config/engine.yaml (default: the primary); the A/B "
                         "arm T-317 measures is one of these, never an ad-hoc endpoint")
    args = ap.parse_args(argv)
    if args.selftest:
        return selftest()
    handle, lock_state = single_flight()
    if lock_state == "held":
        print("UNMEASURED: another measure_prefill run holds the single-flight lock — two overlapping probes "
              "contaminate each other's generation bucket (BUG-1143 limb a). Nothing was measured.", file=sys.stderr)
        return UNMEASURED
    try:
        result = measure(args.model, args.tokens, args.timeout, args.max_tokens, args.cold, args.allow_cached,
                         engine=args.engine)
    finally:
        if handle is not None:
            handle.close()
    result["single_flight"] = lock_state
    if lock_state == "unavailable":
        print("WARNING: no single-flight lock on this platform — this reading is STAMPED single_flight="
              "unavailable and must not be compared against a reading that holds the lock (BUG-1143)", file=sys.stderr)
    if args.json:
        print(json.dumps(result, indent=2, sort_keys=True))
    else:
        print(render(result))
    prefill = result["counters"].get("prompt_tokens_per_second")
    if prefill is None:
        print("UNMEASURED: the server returned no prompt_tokens_per_second counter", file=sys.stderr)
        return UNMEASURED
    cached = result.get("cached_tokens") or 0
    if cached and not args.allow_cached:
        print(f"UNMEASURED: cached_tokens={cached} of {result['prompt_tokens']} — the engine served this "
              f"from its prefix cache, so the rate above is a cache rate, not a prefill rate (BUG-1044)",
              file=sys.stderr)
        return UNMEASURED
    return OK


if __name__ == "__main__":
    sys.exit(main())
