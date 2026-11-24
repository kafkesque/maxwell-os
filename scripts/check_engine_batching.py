#!/usr/bin/env python3
"""MEASURE whether this engine BATCHES or QUEUES — the instrument that may move `fanout.max_parallel`.

THE DEFECT THIS CLOSES (BUG-492 on a live number). `config/engine.yaml#fanout.max_parallel: 3` has governed every
local fan-out in this repository and nothing ever measured what it buys. Two worlds are possible and they license
opposite caps:

  * CONTINUOUS BATCHING — N concurrent requests share decode steps, so a wider wave is the only lever that raises
    aggregate tokens/second. The cap then exists for MEMORY, not for throughput.
  * A SERIAL QUEUE — N concurrent requests take N times as long and the aggregate throughput is flat. A wider
    wave then buys LATENCY AND PREFILL PRESSURE and nothing else, and the cap is not a cap at all: it is the
    whole of the throughput.

WHY A RATIO AND NOT A TOKENS/SECOND NUMBER. Tokens/second is comparable only within one build, one model and one
machine; a ratio of two walls over the SAME WORK is comparable to 1.0 everywhere, including on a different host.
So the instrument measures `serial wall / concurrent wall` at the DECLARED width and asks which side of the band
the reading falls on. The band is declared in config because it is a property of the claim (a 1.02x is not a
batching engine and a 1.30x is not obviously either), and the reading is VOID — not red — when the two sides did
different amounts of work, because a ratio over unequal work is arithmetic on nothing.

Usage:
    python3 scripts/check_engine_batching.py              # measure, print, write nothing
    python3 scripts/check_engine_batching.py --record     # also append the reading to the declared ledger
    python3 scripts/check_engine_batching.py --selftest   # the verdict rule, offline

EXIT: 0 the declared mode AGREES with the measurement; 1 it CONTRADICTS it (stale declaration, D-3034);
      2 CANNOT DECIDE — engine unreachable, work unequal, or the ratio landed inside the undecided band.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import pathlib
import plistlib
import statistics
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from typing import Any

ROOT = pathlib.Path(__file__).resolve().parent.parent
CONFIG = ROOT / "config" / "engine.yaml"
LEDGER_FALLBACK = "governance/engine_batching.jsonl"
WRITER = "scripts/check_engine_batching.py"
OK, CONTRADICTS, UNDECIDED = 0, 1, 2
HTTP_OK_FLOOR, HTTP_OK_CEIL = 200, 300

sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
from lib import transport_wall  # noqa: E402  (BUG-1088: the ONE derivation of a transport wall)
from lib.write_guard import append_lines  # noqa: E402  (C6/BUG-560: the suffix-only LEDGER appender)

MODES: tuple[str, ...] = ("serial", "continuous")


def conf() -> dict[str, Any]:
    """The WHOLE engine document, validated fail-closed (C12/C16); a missing key is the error, never a default.

    The document is returned rather than just its `engine:` block because `engine.batching.cap_home` names a
    path that may live OUTSIDE it (`fanout.max_parallel` is a top-level key). Resolving a declared pointer only
    inside one subtree would either force a second home for the cap or make the pointer a lie.
    """
    import yaml
    doc = yaml.safe_load(CONFIG.read_text(encoding="utf-8")) or {}
    engine = doc.get("engine")
    if not isinstance(engine, dict):
        raise SystemExit(f"FATAL ({WRITER}): config/engine.yaml#engine is ABSENT")
    if not isinstance(doc.get("fanout"), dict):
        raise SystemExit(f"FATAL ({WRITER}): config/engine.yaml#fanout is ABSENT - it is the cap's ONE home")
    for k in ("host", "port", "batching"):
        if k not in engine:
            raise SystemExit(f"FATAL ({WRITER}): config/engine.yaml#engine.{k} is ABSENT")
    batching = engine["batching"]
    if not isinstance(batching, dict):
        raise SystemExit(f"FATAL ({WRITER}): engine.batching is not a mapping")
    for k in ("mode", "modes", "cap_home", "control"):
        if k not in batching:
            raise SystemExit(f"FATAL ({WRITER}): engine.batching.{k} is ABSENT")
    if str(batching["mode"]) not in [str(m) for m in batching["modes"]]:
        raise SystemExit(
            f"FATAL ({WRITER}): engine.batching.mode {batching['mode']!r} is not in the implemented "
            f"list {batching['modes']} - a mode no instrument can interpret is a word, not a declaration")
    ctl = batching["control"]
    for k in ("model", "prompt", "max_tokens", "temperature", "timeout_s", "rounds",
              "min_speedup_to_be_continuous", "max_speedup_to_be_serial", "token_tolerance"):
        if k not in ctl:
            raise SystemExit(f"FATAL ({WRITER}): engine.batching.control.{k} is ABSENT (C12 - no code default)")
    return doc


def cap_width(doc: dict[str, Any]) -> int:
    """The width the control measures AT: the very cap this declaration governs (one home, C12)."""
    home = str(doc["engine"]["batching"]["cap_home"])
    node: Any = doc
    for step in home.split("."):
        node = node.get(step) if isinstance(node, dict) else None
    width = int(node) if isinstance(node, int) else 0
    if width < 2:
        raise SystemExit(
            f"FATAL ({WRITER}): {home} reads {node!r}; a concurrency ratio needs at least 2")
    return width


STAGE_CONFIG = ROOT / "config" / "pipeline_config.yaml"


def stage_concurrency_faults(doc: dict[str, Any], pcfg: dict[str, Any] | None = None) -> list[str]:
    """The PIPELINE's own concurrency: DECLARED in engine.yaml, VALUED in the pipeline config, PINNED here.

    WHY THIS EXISTS (D-3459, BUG-1438). `stage2.max_workers` governed every S2 extraction for months with no
    declared home and no reader: a number with a reason attached to nothing. It is NOT the same quantity as
    `fanout.max_parallel` (an AGENT fan-out, one conversation per child, capped for memory and servability), and
    conflating the two is how a pipeline cap gets raised by editing an agent knob. So the declaration lives
    beside the cap, the VALUE stays in its own config, and this function is the reader that makes the
    declaration more than a comment (BUG-492: a control nothing runs is a comment).

    MEASURED BASIS: continuous batching returned 1.21x at width 3 while 0 of 6 outputs were byte-identical to
    the serial reference, and the drift landed on ontology-bearing fields. So the basis is `determinism`, and a
    paying wider wave does NOT contradict it - exactly the shape `judge_cap` already uses for a memory cap.

    `pcfg` is injectable so the selftest can exercise the rule without a live config.
    """
    batching = doc.get("engine", {}).get("batching", {})
    decl = batching.get("stage_concurrency")
    if not isinstance(decl, dict):
        return [f"{WRITER}: engine.batching.stage_concurrency is ABSENT - a pipeline cap with no declared home "
                f"is the state C12 exists to end (D-3459)"]
    missing = [k for k in ("home", "value", "basis", "because") if k not in decl]
    if missing:
        return [f"{WRITER}: engine.batching.stage_concurrency is missing {missing} (C12 - no code default)"]
    home = str(decl["home"])
    if pcfg is None:
        import yaml
        pcfg = yaml.safe_load(STAGE_CONFIG.read_text(encoding="utf-8")) or {}
    node: Any = pcfg
    for step in home.split("."):
        node = node.get(step) if isinstance(node, dict) else None
    if not isinstance(node, int):
        return [f"{WRITER}: {home} resolves to {node!r} - the declared home must exist and be an int"]
    want = int(decl["value"])
    if node != want:
        return [f"{WRITER}: STAGE CONCURRENCY DRIFTED - {home} is {node}, the declaration says {want} "
                f"(basis {decl['basis']!r}). {str(decl['because']).splitlines()[0][:220]}"]
    return _determinism_control_faults(decl)


def _determinism_control_faults(decl: dict[str, Any]) -> list[str]:
    """The raise condition must name a RUNNABLE instrument, not only a sentence (BUG-1734).

    WHY (MEASURED 2026-11-24). `stage_concurrency.basis` says the value may rise only against "a passing S2
    determinism control". This function pinned the VALUE and nothing else, so the condition could be met by editing
    two config lines in agreement - a value pin is not evidence about determinism, and the pin that only ever reads
    "agrees" cannot tell a met condition from a deleted one. That is the BUG-1731 shape one remove out: a declared
    condition with no act. The bar is deliberately not restated here - it lives beside the value, so a future change
    to the bar is one edit and this reader cannot drift from it.
    """
    ctl = decl.get("determinism_control")
    if not isinstance(ctl, dict) or not str(ctl.get("script") or "").strip():
        return [f"{WRITER}: stage_concurrency declares basis {decl.get('basis')!r} but names no "
                f"determinism_control.script - the raise condition has no instrument, so it can be neither met nor "
                f"refused (BUG-1734)"]
    if not (ROOT / str(ctl["script"])).exists():
        return [f"{WRITER}: the declared determinism control {str(ctl['script'])!r} does not exist - a raise "
                f"condition pointing at an absent script is a sentence, not a control (BUG-1734)"]
    if not str(ctl.get("bar") or "").strip():
        return [f"{WRITER}: the declared determinism control has no `bar` - a control with no criterion can be run "
                f"forever and report nothing (C12)"]
    return []


def build_identity(engine: dict[str, Any]) -> str:
    """The BUILD a reading belongs to. A verdict about an engine version is a statement about THAT build.

    AN ORACLE ALREADY EXISTS FOR THIS (BUG-1016): pipeline/model_loadability_probe.py keys its cache on the
    bundle, the app version from Info.plist, the mlx_lm dist-info and a sha256 over the model module names.
    This instrument does NOT re-derive that identity - it reads the ONE field that moves when the app is
    replaced, because a scheduling reading is invalidated by an app install and by nothing else. An unreadable
    bundle returns 'unreadable' rather than an empty string: a receipt with a BLANK build is a receipt that
    cannot say what it measured (C16).
    """
    bundle = engine.get("bundle")
    if not bundle:
        return "undeclared"
    info = pathlib.Path(str(bundle)) / "Info.plist"
    try:
        with info.open("rb") as fh:
            doc = plistlib.load(fh)
    except (OSError, plistlib.InvalidFileException) as exc:
        print(f"  note: engine build UNREADABLE ({info}): {type(exc).__name__}: {exc}")
        return "unreadable"
    short = str(doc.get("CFBundleShortVersionString") or "")
    build = str(doc.get("CFBundleVersion") or "")
    return " ".join(x for x in (short, build) if x) or "undeclared"


def last_reading(ledger: pathlib.Path) -> dict[str, Any] | None:
    """The newest row of the declared ledger, or None. A ledger that cannot be read is the error, not empty."""
    if not ledger.is_file():
        return None
    rows = [json.loads(line) for line in ledger.read_text(encoding="utf-8").splitlines() if line.strip()]
    return rows[-1] if rows else None


def api_key() -> str:
    """The engine key from its one home (C12)."""
    from pipeline.pipeline_paths import OMLX_API_KEY
    return str(OMLX_API_KEY)


def one_call(engine: dict[str, Any], ctl: dict[str, Any], key: str) -> dict[str, Any]:
    """POST one completion and return (tokens, wall_s, error). PURE enough to run in a thread pool."""
    body = {"model": str(ctl["model"]),
            "messages": [{"role": "user", "content": str(ctl["prompt"])}],
            "max_tokens": int(ctl["max_tokens"]),
            "temperature": float(ctl["temperature"])}
    url = f"http://{engine['host']}:{engine['port']}/v1/chat/completions"
    request = urllib.request.Request(
        url, data=json.dumps(body).encode("utf-8"), method="POST",
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    started = time.monotonic()
    try:
        with urllib.request.urlopen(request, timeout=transport_wall.read(int(ctl["timeout_s"]))) as resp:
            raw = resp.read().decode("utf-8", "replace")
            status = int(resp.status)
    except urllib.error.HTTPError as exc:
        return {"tokens": 0, "wall_s": time.monotonic() - started,
                "error": f"HTTP {exc.code}: {exc.read()[:200].decode('utf-8', 'replace')}"}
    except Exception as exc:  # C16: log AND surface - a swallowed call would be read as a zero-token success
        return {"tokens": 0, "wall_s": time.monotonic() - started, "error": f"{type(exc).__name__}: {exc}"}
    wall = time.monotonic() - started
    if not (HTTP_OK_FLOOR <= status < HTTP_OK_CEIL):
        return {"tokens": 0, "wall_s": wall, "error": f"HTTP {status}: {raw[:200]}"}
    try:
        doc = json.loads(raw)
        tokens = int(((doc.get("usage") or {}).get("completion_tokens")) or 0)
    except (json.JSONDecodeError, TypeError, ValueError) as exc:
        return {"tokens": 0, "wall_s": wall, "error": f"unreadable response: {exc}"}
    if tokens <= 0:
        return {"tokens": 0, "wall_s": wall, "error": "zero completion tokens (the work did not happen)"}
    return {"tokens": tokens, "wall_s": wall, "error": ""}


def run_serial(engine: dict[str, Any], ctl: dict[str, Any], key: str, width: int) -> dict[str, Any]:
    """`width` requests, ONE AT A TIME. This is the denominator of the ratio."""
    started = time.monotonic()
    rows = [one_call(engine, ctl, key) for _ in range(width)]
    return {"wall_s": time.monotonic() - started, "tokens": sum(r["tokens"] for r in rows),
            "errors": [r["error"] for r in rows if r["error"]]}


def run_concurrent(engine: dict[str, Any], ctl: dict[str, Any], key: str, width: int) -> dict[str, Any]:
    """`width` requests IN FLIGHT TOGETHER. This is the numerator of the ratio."""
    started = time.monotonic()
    with ThreadPoolExecutor(max_workers=width) as pool:
        rows = list(pool.map(lambda _: one_call(engine, ctl, key), range(width)))
    return {"wall_s": time.monotonic() - started, "tokens": sum(r["tokens"] for r in rows),
            "errors": [r["error"] for r in rows if r["error"]]}


def judge(mode: str, speedup: float, min_continuous: float, max_serial: float) -> tuple[int, str]:
    """PURE: does the declared mode agree with a measured speedup? The whole instrument is this function.

    Args:
        mode: the DECLARED mode ('serial' | 'continuous') - never inferred from the reading (INV-3 in spirit:
            a mode read off its own measurement cannot be contradicted by it).
        speedup: serial wall / concurrent wall at the declared width. 1.0 = a queue, >1 = batching.
        min_continuous: at or above this the reading IS batching.
        max_serial: at or below this the reading IS a serial queue.

    Returns:
        (exit_code, sentence). The band between the two thresholds returns UNDECIDED on purpose: a ratio of
        1.2x is neither, and a gate that forces it into a verdict is a gate inventing a reading (D-3273).
    """
    if speedup >= min_continuous:
        measured = "continuous"
    elif speedup <= max_serial:
        measured = "serial"
    else:
        return UNDECIDED, (f"the ratio {speedup:.2f}x lies INSIDE the undecided band "
                           f"({max_serial:.2f}x .. {min_continuous:.2f}x): this host neither queues nor batches "
                           f"clearly, so it cannot confirm or contradict the declared {mode!r}")
    if measured == mode:
        return OK, f"declared {mode!r} and measured {measured!r} at {speedup:.2f}x - they agree"
    return CONTRADICTS, (f"declared {mode!r} but measured {measured!r} at {speedup:.2f}x - the declaration has "
                         f"gone STALE (D-3034: a reason may not outlive the defect it was written for)")


def side_of(speedup: float, min_continuous: float, max_serial: float) -> str:
    """Which side of the band ONE reading falls on: 'continuous' | 'serial' | 'band'.

    Declared as its own function because the DIRECTION rule needs it in two places and a rule copied twice
    drifts (the D-2642 class, in a control instead of a value).
    """
    if speedup >= min_continuous:
        return "continuous"
    if speedup <= max_serial:
        return "serial"
    return "band"


def judge_cap(basis: str, reading: float | None, min_continuous: float) -> tuple[int, str]:
    """PURE: is the DECLARED reason for the cap contradicted by the reading taken at the cap?

    `cap_basis: memory` is a decision this instrument cannot overturn - a fan-out child is a whole agent
    conversation, so the cap protects prefill/RAM and a paying wider wave is still refused on purpose. Only
    `cap_basis: throughput` makes the claim "a wider wave does not pay", and only that claim is checkable.
    """
    if basis != "throughput":
        return OK, (f"cap_basis {basis!r} is a decision, not a throughput claim - the reading at the cap "
                    f"({('n/a' if reading is None else f'{reading:.2f}x')}) is reported and decides nothing")
    if reading is None:
        return UNDECIDED, "cap_basis 'throughput' but the cap width produced no reading"
    if reading >= min_continuous:
        return CONTRADICTS, (f"cap_basis 'throughput' but a {reading:.2f}x wave at the declared cap says a wider "
                             f"wave DOES pay - the stated reason for the cap has gone stale (D-3034)")
    return OK, f"cap_basis 'throughput' and the cap width returns {reading:.2f}x - the reason holds"


def do_check(record: bool) -> int:
    """Measure, judge the MODE and the CAP REASON, and optionally append the reading to the declared ledger."""
    doc = conf()
    stage_faults = stage_concurrency_faults(doc)
    if stage_faults:
        #: RED BEFORE ANY NETWORK CALL. A drifted pipeline cap is a defect in the DECLARATION, and making it wait
        #: for a served engine would report "cannot decide" on a question that is already decided (D-3459).
        for f in stage_faults:
            print(f"FAIL {f}")
        return CONTRADICTS
    engine = doc["engine"]
    ctl = engine["batching"]["control"]
    decl = engine["batching"]
    width = cap_width(doc)
    key = api_key()
    build = build_identity(engine)
    ledger = ROOT / str(ctl.get("ledger") or LEDGER_FALLBACK).lstrip("@")
    prev = last_reading(ledger)
    if prev:
        #: `receipt_age_days` is DECLARED, so it is READ here: a key no code reads is the drift C12 exists to stop.
        age_limit = float(ctl.get("receipt_age_days") or 0)
        try:
            age_days = (dt.datetime.now().astimezone()
                        - dt.datetime.strptime(str(prev["ts"]), "%Y-%m-%dT%H:%M:%S%z")).total_seconds() / 86400
        except (KeyError, ValueError):
            age_days = float("inf")
        stale = [f"{age_days:.1f} d old > {age_limit:.0f} d"] if age_days > age_limit else []
        if str(prev.get("engine_build")) != build:
            stale.append(f"taken on build {prev.get('engine_build')!r}, this host is {build!r}")
        print(f"previous reading: {prev['ts']} mode {prev.get('declared_mode')!r} "
              f"cap {prev.get('cap_reading')}x build {prev.get('engine_build')!r}"
              + (f" - HISTORICAL, not citable: {'; '.join(stale)}" if stale else " - current"))
    rounds = max(1, int(ctl["rounds"]))
    warmup = max(0, int(ctl.get("warmup_calls") or 0))
    min_cont, max_ser = float(ctl["min_speedup_to_be_continuous"]), float(ctl["max_speedup_to_be_serial"])
    tol = float(ctl["token_tolerance"])

    for _ in range(warmup):
        #: DISCARDED ON PURPOSE. MEASURED 2026-11-08: the same fixture read 1.56x on a cold engine and 1.23x on a
        #: warm one, so an un-warmed first round is a measurement of the LOADER wearing the name of the scheduler.
        warm = one_call(engine, ctl, key)
        if warm["error"]:
            print(f"CANNOT DECIDE: the warm-up call failed - {warm['error']}")
            return UNDECIDED

    def wave(w: int) -> dict[str, Any] | None:
        """One (serial, concurrent) pair at width `w`; None when the pair is void or inconsistent."""
        ser = run_serial(engine, ctl, key, w)
        if ser["errors"]:
            print(f"  width {w}: serial leg failed - {ser['errors'][0]}")
            return None
        con = run_concurrent(engine, ctl, key, w)
        if con["errors"]:
            print(f"  width {w}: concurrent leg failed - {con['errors'][0]}")
            return None
        drift = abs(ser["tokens"] - con["tokens"]) / max(1, ser["tokens"])
        if drift > tol:
            print(f"  width {w}: the legs did DIFFERENT work ({ser['tokens']} vs {con['tokens']} tokens, "
                  f"{drift:.0%} apart > {tol:.0%}) - a ratio over unequal work is arithmetic on nothing")
            return None
        return {"width": w, "serial_wall_s": round(ser["wall_s"], 3),
                "concurrent_wall_s": round(con["wall_s"], 3), "tokens": ser["tokens"],
                "speedup": round(ser["wall_s"] / con["wall_s"], 3)}

    readings: list[dict[str, Any]] = []
    for n in range(rounds):
        row = wave(width)
        if row is None:
            return UNDECIDED
        row["round"] = n + 1
        readings.append(row)

    speedups = [r["speedup"] for r in readings]
    cap_reading = statistics.median(speedups)
    #: THE DECLARATION SAID "every round must land on the same side" AND THE FIRST VERSION DID NOT CHECK IT. A
    #: median hides a sample that straddles the boundary: the first live run read 1.56x and 1.23x and reported
    #: their median 1.40x as a clean 'continuous' while one reading was INSIDE the undecided band. That is a
    #: verdict assembled out of a direction the instrument never observed.
    sides = {side_of(x, min_cont, max_ser) for x in speedups}
    if len(sides) > 1:
        print(f"CANNOT DECIDE: the rounds at width {width} do not agree in direction ({sorted(sides)}, "
              f"readings {[round(x, 2) for x in speedups]}) - a median over a straddling sample is not a reading")
        return UNDECIDED

    info: list[dict[str, Any]] = []
    #: The declared cap is ALREADY measured by the gate rounds above; re-measuring it would be four extra engine
    #: calls buying a second reading of one width - the same number priced twice.
    for w in [int(x) for x in (ctl.get("informational_widths") or []) if int(x) != width]:
        row = wave(w)
        if row is None:
            info.append({"width": w, "speedup": None, "note": "leg failed - not a reading"})
            continue
        row["note"] = "INFORMATION ONLY - taken at a width nobody declared, so it can MOVE the cap question and "
        row["note"] += "never ANSWERS it (D-3273)"
        info.append(row)

    #: THE MODE IS AN EXISTENTIAL CLAIM: "does concurrency buy aggregate throughput HERE, at ANY width". A serial
    #: queue returns ~1.00x at EVERY width, so ONE decisive width proves batching and no width can disprove it.
    #: The CAP's width is then a separate question with a separate verdict (judge_cap) - conflating the two is how
    #: a small gain at width 3 was read as "this engine queues" when width 6 returns 2.20x.
    best = max([cap_reading] + [r["speedup"] for r in info if r.get("speedup")])
    code, sentence = judge(str(decl["mode"]), best, min_cont, max_ser)

    print(f"engine batching control - declared mode {decl['mode']!r}, cap {width} "
          f"(engine.{decl['cap_home']}), cap_basis {decl.get('cap_basis')!r}")
    print(f"  fixture {ctl['model']} · {ctl['max_tokens']} tok/request · warm-up {warmup} discarded")
    for r in readings:
        print(f"  width {r['width']} round {r['round']}: serial {r['serial_wall_s']:>7.3f}s · concurrent "
              f"{r['concurrent_wall_s']:>7.3f}s · speedup {r['speedup']:.2f}x")
    info = [dict(readings[0], note="INFORMATION ONLY - the DECLARED cap width, measured by the gate rounds "
                                  "above and reported here beside the wider widths so one table answers "
                                  "'may the cap move?'")] + info
    for r in info:
        sc = "n/a" if r.get("speedup") is None else f"{r['speedup']:.2f}x"
        print(f"  INFO width {r['width']}: speedup {sc}" + (" (leg failed)" if r.get("speedup") is None else
              f" · {r['tokens']} tok · serial {r['serial_wall_s']:.2f}s vs concurrent {r['concurrent_wall_s']:.2f}s"))
    print(f"  band: serial <= {max_ser:.2f}x · undecided · continuous >= {min_cont:.2f}x · build {build}")
    print(("VERDICT OK: " if code == OK else "VERDICT CONTRADICTS: " if code == CONTRADICTS
           else "VERDICT UNDECIDED: ") + sentence)
    cap_code, cap_sentence = judge_cap(str(decl.get("cap_basis") or ""), cap_reading, min_cont)
    print(("CAP OK: " if cap_code == OK else "CAP CONTRADICTS: " if cap_code == CONTRADICTS
           else "CAP UNDECIDED: ") + cap_sentence)

    if record:
        ledger.parent.mkdir(parents=True, exist_ok=True)
        row = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "writer": WRITER, "engine_build": build,
               "declared_mode": decl["mode"], "measured_mode_speedup": best, "cap_reading": cap_reading,
               "cap_basis": decl.get("cap_basis"), "width": width, "model": ctl["model"],
               "readings": readings, "informational": info,
               "band": {"max_serial": max_ser, "min_continuous": min_cont},
               "exit": code, "cap_exit": cap_code, "sentence": sentence, "cap_sentence": cap_sentence}
        #: THE LEDGER IS APPENDED THROUGH write_guard, NOT `open(..., "a")` - raised by the R5 reviewer on this
        #: file 2026-11-08 and it was right: a bare append takes no lock and leaves no attribution, so two readings
        #: racing would interleave and neither would be a post-image anyone could name. `append_lines` is the
        #: suffix-only appender that VERIFIES the suffix shape before and after the write (BUG-560/D-2685) and
        #: journals a receipt, which is what makes a receipt a receipt (BUG-796).
        append_lines(ledger, [json.dumps(row, sort_keys=False)], writer=WRITER, journal=True)
        print(f"  recorded -> {ledger.relative_to(ROOT)}")
    return code


def selftest() -> int:
    """The verdict rule, offline: every branch, including the band that must NOT become a verdict."""
    faults = 0

    def check(name: str, got: Any, want: Any, why: str) -> None:
        nonlocal faults
        if got != want:
            faults += 1
            print(f"  FAIL {name}: got {got!r} want {want!r} - {why}")

    check("serial+queue agrees", judge("serial", 1.00, 1.35, 1.15)[0], OK, "a queue IS serial")
    check("serial+batching contradicts", judge("serial", 1.60, 1.35, 1.15)[0], CONTRADICTS,
          "a declared queue that batches is a stale declaration")
    check("continuous+batching agrees", judge("continuous", 1.60, 1.35, 1.15)[0], OK, "batching IS continuous")
    check("continuous+queue contradicts", judge("continuous", 1.00, 1.35, 1.15)[0], CONTRADICTS,
          "a declared batch that queues is a stale declaration")
    check("band is NOT a verdict", judge("serial", 1.20, 1.35, 1.15)[0], UNDECIDED,
          "1.20x is neither - forcing it would be inventing a reading")
    check("edge of band reads serial", judge("serial", 1.15, 1.35, 1.15)[0], OK, "the boundary is INCLUSIVE")
    check("edge of band reads continuous", judge("continuous", 1.35, 1.35, 1.15)[0], OK,
          "the boundary is INCLUSIVE")
    check("side_of: above the band", side_of(1.60, 1.35, 1.15), "continuous", "direction is read, not guessed")
    check("side_of: inside the band", side_of(1.20, 1.35, 1.15), "band", "the band is its own side")
    check("side_of: below the band", side_of(1.00, 1.35, 1.15), "serial", "direction is read, not guessed")
    check("cap_basis memory never reds", judge_cap("memory", 2.20, 1.35)[0], OK,
          "a memory cap is a decision; a paying wider wave does not contradict it")
    check("cap_basis throughput reds on a paying wave", judge_cap("throughput", 2.20, 1.35)[0], CONTRADICTS,
          "the stated reason for the cap is checkable and it fails")
    check("cap_basis throughput holds on a flat wave", judge_cap("throughput", 1.02, 1.35)[0], OK,
          "a flat wave at the cap is what 'throughput' claims")
    check("cap with no reading cannot decide", judge_cap("throughput", None, 1.35)[0], UNDECIDED,
          "no reading is not a pass")
    doc = conf()
    check("config mode is DECLARED",
          str(doc["engine"]["batching"]["mode"]) in [str(m) for m in doc["engine"]["batching"]["modes"]],
          True, "a mode outside the implemented list is a word, not a declaration")
    check("width comes from the cap home", cap_width(doc), int(doc["fanout"]["max_parallel"]),
          "the control must measure AT the cap it governs, never at a literal")
    #: D-3459 known-answer controls for the PIPELINE cap. Both directions, because a pin that only ever reads
    #: "agrees" is a pin nobody has seen fire.
    check("stage concurrency pin AGREES on the live config", stage_concurrency_faults(doc), [],
          "the shipped value must be the declared value, or the declaration is a lie")
    check("stage concurrency pin FIRES on a raised value",
          len(stage_concurrency_faults(doc, {"stage2": {"max_workers": 6}})), 1,
          "a width raised without a passing determinism control must RED (BUG-1438/D-3459)")
    check("stage concurrency pin FIRES on a missing home",
          len(stage_concurrency_faults(doc, {})), 1,
          "an absent home is a declaration that resolves to nothing - fail loudly, never silently pass")
    check("stage concurrency pin FIRES on an absent declaration",
          len(stage_concurrency_faults({"engine": {"batching": {}}})), 1,
          "the block itself must exist; deleting it is the quiet way to un-pin a value")
    #: BUG-1734, both directions: the raise condition must name a runnable instrument, and the pin must notice when
    #: it stops doing so. A control that can only ever read "the script is there" is a check nobody has seen fire.
    import copy as _copy
    _no_ctl = _copy.deepcopy(doc)
    _no_ctl["engine"]["batching"]["stage_concurrency"].pop("determinism_control", None)
    check("stage concurrency pin FIRES when the raise condition names no instrument",
          len(stage_concurrency_faults(_no_ctl)), 1,
          "basis 'determinism' with no determinism_control.script is a condition nobody can meet or refuse")
    _bad_ctl = _copy.deepcopy(doc)
    _bad_ctl["engine"]["batching"]["stage_concurrency"]["determinism_control"]["script"] = "tools/absent_control.py"
    check("stage concurrency pin FIRES when the named control does not exist",
          len(stage_concurrency_faults(_bad_ctl)), 1,
          "a raise condition pointing at an absent script is a sentence, not a control")
    print("selftest: " + ("PASS" if not faults else f"{faults} FAULT(S)"))
    return 0 if not faults else 1


def main(argv: list[str]) -> int:
    """CLI."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--record", action="store_true", help="append the reading to the declared ledger")
    ap.add_argument("--selftest", action="store_true", help="the verdict rule, offline")
    args = ap.parse_args(argv[1:])
    return selftest() if args.selftest else do_check(args.record)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
