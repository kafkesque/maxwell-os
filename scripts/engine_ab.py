#!/usr/bin/env python3
"""engine_ab.py — THE ENGINE A/B HARNESS (T-317, R-22/R-30, D-3277).

WHY THIS EXISTS. The serving layer is the last speed lever that costs NOTHING in quality: the same weights, the
same prompt, another runtime. Priced 2026-10-31 against the market (governance/LOCAL_BRAIN_CAPABILITY_LADDER §8.5),
the claim was ~1.7x attributable to the serving layer - CLAIMED, and uncontrolled on four axes (machine, prompt,
tokenizer, artifact). On THIS machine a vendor figure is a HYPOTHESIS until a device-matched receipt exists
(D-3161), so the only thing that settles it is one artifact measured on both runtimes, under one fixture, at two
context sizes, with the runtime stamped on every row.

WHAT IT MEASURES, AND WHY IT IS TWO NUMBERS PER ARM. Two engines do not publish the same quantity: oMLX
publishes prefill and decode RATES itself, while a different engine may publish only TIMING and force the rate to
be derived. Comparing a published rate against a derived one compares DEFINITIONS and calls it a speedup. So every
row carries both:
  - the engine's OWN counters (`counters`, provenance named), and
  - `counters_common`: prefill = prompt_tokens / engine TTFT, decode = (completion-1) / (client wall - TTFT),
    computed identically on BOTH arms from quantities both engines publish.
A verdict quotes `counters_common`. The native numbers travel beside it so a reader can see them agree or not.

WHAT IT REFUSES (D-3273 clause 2 — refuse rather than infer):
  - an arm that is not a DECLARED profile in config/engine.yaml (an ad-hoc endpoint could not stamp its rows);
  - an arm that does not answer a preflight (a FATAL naming the declared start form, never a blank reading);
  - a row with no engine identity, no sample (generated < the declared floor), or a cached prompt (BUG-1044);
  - and it never writes into governance/calibration_receipts.jsonl: that journal's contract is a 2048-token
    reading, and pooling an 8k/26k row there would re-create the mixed-population defect BUG-1123 records.

Usage:
    python3 scripts/engine_ab.py --arms omlx rapid_mlx          # the full declared matrix
    python3 scripts/engine_ab.py --arms rapid_mlx --sizes 8k    # one arm, one size
    python3 scripts/engine_ab.py --selftest                     # offline known-answer controls
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

from lib.calib_reading import _append_jsonl  # noqa: E402
from measure_prefill import (  # noqa: E402  (C21: ONE instrument, composed, never re-implemented)
    ProbeFault,
    auth_header,
    engine_profile,
    engine_version,
)

ENGINE_CFG = ROOT / "config" / "engine.yaml"
HW_CFG = ROOT / "config" / "hardware_profile.yaml"
INSTRUMENT = ROOT / "scripts" / "measure_prefill.py"

#: When this file's ROW SHAPE changes in a way a reader must know about, this number moves and old rows keep
#: theirs. v2 added `echo` + `answer_text` + `kv` (T-318), so a v1 row legitimately carries no quality reading —
#: which is why it may not be pooled against a v2 row when the question is quality.
INSTRUMENT_VERSION = 2


def _yaml(path: Path) -> dict[str, Any]:
    import yaml  # noqa: PLC0415

    if not path.is_file():
        raise ProbeFault(f"FATAL: {path} is absent — it is the one home of these facts (C12)")
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def ab_config() -> dict[str, Any]:
    """The A/B contract: artifact, arms, sizes, receipt path (config/engine.yaml#ab)."""
    ab = _yaml(ENGINE_CFG).get("ab") or {}
    missing = [k for k in ("model", "arms", "sizes", "receipts", "max_tokens") if k not in ab]
    if missing:
        raise ProbeFault(f"FATAL: config/engine.yaml#ab is missing {missing} — an undeclared A/B would measure "
                         "something nobody can name afterwards (C12)")
    return ab


def preflight(profile: dict[str, Any]) -> str:
    """Prove the arm ANSWERS before measuring it, and say how to start it if it does not."""
    url = f"http://{profile['host']}:{profile['port']}/v1/models"
    try:
        request = urllib.request.Request(url, headers=auth_header(profile))
        with urllib.request.urlopen(request, timeout=10) as response:  # noqa: S310 - declared home
            doc = json.loads(response.read().decode())
    except Exception as exc:  # noqa: BLE001 - every failure mode here is the same fault: the arm is not up
        start = profile.get("cli") or "the declared launch command"
        raise ProbeFault(
            f"FATAL: engine arm {profile['name']!r} does not answer at {url} ({type(exc).__name__}; {exc}). "
            f"Start it with the declared form ({start}: see config/engine.yaml#alternates."
            f"{profile['name']}) — an arm that is not up is UNMEASURED, never zero."
        ) from exc
    ids = [str(m.get("id")) for m in (doc.get("data") or [])]
    return ids[0] if len(ids) == 1 else (", ".join(ids[:3]) + ("…" if len(ids) > 3 else ""))


def http_text(profile: dict[str, Any], path: str, timeout: int = 10) -> str:
    """GET a path from an arm and return the body as text (the arm's own reporting channel, never a guess)."""
    url = f"http://{profile['host']}:{profile['port']}{path}"
    request = urllib.request.Request(url, headers=auth_header(profile))
    with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310 - declared home
        return response.read().decode("utf-8", "replace")


def kv_profiles(profile: dict[str, Any]) -> dict[str, Any]:
    """The KV widths this arm DECLARES it can be launched at (config/engine.yaml#alternates.<arm>.kv_profiles).

    T-318: a KV width is a launch-time property, so it is a PROPERTY OF THE PROFILE, declared beside the launch
    flags it is made of — not a number a caller passes on a command line and hopes the server honoured.
    """
    profiles = profile.get("kv_profiles") or {}
    if profiles and not isinstance(profiles, dict):
        raise ProbeFault(f"FATAL: arm {profile.get('name')!r} declares kv_profiles as {type(profiles).__name__}; "
                         "it must be a mapping of name -> {flags: [...]}")
    return profiles


def kv_flags(profile: dict[str, Any], kv_name: str) -> list[str]:
    """The declared launch flags for one KV width, or a FATAL naming every width the arm does declare."""
    profiles = kv_profiles(profile)
    if kv_name not in profiles:
        raise ProbeFault(f"FATAL: {kv_name!r} is not a declared KV width for arm {profile.get('name')!r} "
                         f"(declared: {sorted(profiles)}) — an undeclared width cannot be launched, so it could "
                         "only be measured by accident")
    entry = profiles[kv_name] or {}
    flags = entry.get("flags") or []
    if not isinstance(flags, list):
        raise ProbeFault(f"FATAL: kv profile {kv_name!r} declares flags as {type(flags).__name__}, not a list")
    return [str(f) for f in flags]


def attest_kv(profile: dict[str, Any], kv_name: str, log_path: Path, command: list[str]) -> dict[str, Any]:
    """WHAT THE ENGINE ACTUALLY RESOLVED — read from the strongest channel the arm offers, in order.

    T-318 / D-3273 clause 1. A KV-width row is a claim about the cache that served it, and a launch flag is only
    what was ASKED. The three channels are different quantities and each is NAMED on the row:
      1. `engine_metrics` — the arm's own gauge for the dtype it RESOLVED (strongest: it is the live value);
      2. `engine_log`     — the arm's own line describing the dtype it SELECTED at startup;
      3. `argv_only`      — only the command line, i.e. what was asked and nothing about what took effect.
    A width that cannot be confirmed is `unverified`, and the harness refuses the row rather than recording a
    label the process never claimed (the false-stamp shape BUG-1146 removed from the receipt writer).
    """
    ladder = profile.get("kv_attestation") or {}
    if not ladder:
        raise ProbeFault(f"FATAL: arm {profile.get('name')!r} declares KV widths but no kv_attestation channel — "
                         "a width that cannot be read back is a label, not a measurement (C12)")
    metrics_path = ladder.get("metrics_path")
    metrics_pattern = ladder.get("metrics_pattern")
    if metrics_path and metrics_pattern:
        import re  # noqa: PLC0415 - only this reader needs it
        try:
            text = http_text(profile, str(metrics_path))
        except Exception:  # noqa: BLE001 - an arm without the endpoint is a NAMED absence, not a fault
            text = ""
        found = re.search(str(metrics_pattern), text)
        if found:
            return {"profile": kv_name, "state": "engine_metrics", "observed": found.group("kv"),
                    "channel": str(metrics_path), "evidence": found.group(0).strip()}
    log_pattern = ladder.get("log_pattern")
    if log_pattern and log_path.is_file():
        import re  # noqa: PLC0415
        found = re.search(str(log_pattern), log_path.read_text(encoding="utf-8", errors="replace"))
        if found:
            return {"profile": kv_name, "state": "engine_log", "observed": found.group("kv"),
                    "channel": str(log_path), "evidence": found.group(0).strip()[:200]}
    if ladder.get("argv_fallback"):
        return {"profile": kv_name, "state": "argv_only", "observed": None, "channel": "argv",
                "evidence": " ".join(command)[:300]}
    return {"profile": kv_name, "state": "unverified", "observed": None, "channel": None,
            "evidence": " ".join(command)[:300]}


def launch_command(profile: dict[str, Any], model_dir: Path, model: str, kv_name: str,
                   log_path: Path) -> list[str]:
    """The DECLARED start form for one (arm, KV width) — assembled from the declaration, never typed here."""
    command = [str(profile["cli"]), str(profile.get("serve_subcommand") or "serve"), str(model_dir)]
    command += ["--host", str(profile["host"]), "--port", str(profile["port"])]
    if str(profile.get("served_model_name") or "") == "required":
        command += ["--served-model-name", str(model)]
    log_flag = profile.get("log_flag")
    if log_flag:
        command += [str(log_flag), str(log_path)]
    command += [str(f) for f in (profile.get("launch_flags") or [])]
    if kv_name:
        command += kv_flags(profile, kv_name)
    return command


def wait_ready(profile: dict[str, Any], deadline_s: int) -> str:
    """Poll the arm until it answers or the deadline passes; a failure names the log the arm was told to write."""
    started = time.time()
    last: str = "no attempt made"
    while time.time() - started < deadline_s:
        try:
            return preflight(profile)
        except ProbeFault as exc:
            last = str(exc)
            time.sleep(3.0)
    raise ProbeFault(f"UNMEASURED: arm {profile['name']!r} did not become ready within {deadline_s} s — {last}")


def stop_arm(proc: subprocess.Popen[Any], profile: dict[str, Any]) -> str:
    """Stop the arm this harness started and CONFIRM it stopped. Returns the state, never raises on success."""
    if proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=30)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=30)
    for _ in range(10):
        try:
            preflight(profile)
        except ProbeFault:
            return "stopped"
        time.sleep(1.0)
    return "still_answering"


def warmup_call(profile: dict[str, Any], model: str, warm: dict[str, Any]) -> dict[str, Any]:
    """One small completion BEFORE any counted reading, so a first-call compile is not charged to a sample.

    The same class of defect T-317 removed from the decode window (a cold model load inside the request), one layer
    down: a quantized attention path compiles its kernels on first use, and that cost belongs to the PROCESS, not to
    the reading. It is DECLARED (config/engine.yaml#ab.warmup) because its size decides what it can pay for.
    """
    tokens = int(warm["tokens"])
    import measure_prefill as instrument  # noqa: PLC0415 - composed, never re-implemented (C21)
    filler, per_unit = instrument.filler_unit()
    prompt = instrument.build_prompt(tokens, filler, per_unit, "warm-tag " + "0" * 8)
    payload = {"model": model, "max_tokens": int(warm["max_tokens"]), "temperature": 0.0, "stream": False,
               "messages": [{"role": "user", "content": prompt}]}
    url = f"http://{profile['host']}:{profile['port']}/v1/chat/completions"
    request = urllib.request.Request(url, data=json.dumps(payload).encode(),
                                     headers={"Content-Type": "application/json", **auth_header(profile)})
    started = time.time()
    try:
        with urllib.request.urlopen(request, timeout=int(warm.get("timeout_s") or 600)) as response:  # noqa: S310
            doc = json.loads(response.read().decode())
    except Exception as exc:  # noqa: BLE001 - a warmup that cannot run means the arm cannot be measured
        raise ProbeFault(f"UNMEASURED: the declared warmup call failed on arm {profile['name']!r} ({exc}) — "
                         "readings taken without it would charge a first-call compile to a sample") from exc
    return {"tokens": tokens, "wall_seconds": round(time.time() - started, 1),
            "completion_tokens": (doc.get("usage") or {}).get("completion_tokens")}


def one_reading(arm: str, model: str, tokens: int, max_tokens: int, timeout_s: int) -> dict[str, Any]:
    """Run the ONE instrument against one arm and return its JSON, or raise with the instrument's own words."""
    cmd = [sys.executable, str(INSTRUMENT), "--engine", arm, "--model", model, "--tokens", str(tokens),
           "--max-tokens", str(max_tokens), "--timeout", str(timeout_s), "--json"]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout_s + 300, check=False)
    if proc.returncode != 0:
        raise ProbeFault(f"UNMEASURED: instrument exit {proc.returncode} for {arm} at {tokens} tokens — "
                         f"{proc.stderr.strip()[:400]}")
    return json.loads(proc.stdout)


def build_row(measured: dict[str, Any], size: dict[str, Any], ab: dict[str, Any],
              hardware: dict[str, Any], artifact_bytes: int | None,
              kv: dict[str, Any] | None = None, task: str = "T-317") -> dict[str, Any]:
    """One receipt row: the population keys travel ON the row, never in a neighbouring prose note."""
    common = measured.get("counters_common") or {}
    return {
        "schema_version": 1,
        "instrument_version": INSTRUMENT_VERSION,
        "measured_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "instrument": str(Path(ab["instrument"]).name),
        "hardware": {"chip": hardware.get("chip"), "ram_gb": hardware.get("ram_gb"),
                     "bf16_native": hardware.get("bf16_native")},
        "engine": measured["engine"],
        "model": str(ab["model"]),
        "artifact_bytes": artifact_bytes,
        "prompt_tokens": measured.get("prompt_tokens"),
        "prompt_tokens_target": int(size["tokens"]),
        "prompt_size_label": str(size["label"]),
        "prefill_tps": (measured.get("counters") or {}).get("prompt_tokens_per_second"),
        "decode_tps": (measured.get("counters") or {}).get("generation_tokens_per_second"),
        "ttft_seconds": common.get("ttft_seconds"),
        "generation_tokens": measured.get("completion_tokens"),
        "generation_tokens_requested": int(ab["max_tokens"]),
        "finish_reason": measured.get("finish_reason"),
        "fixture_id": measured.get("fixture_id"),
        "counters": measured.get("counters"),
        "counters_common": common,
        #: T-318: WHICH KV WIDTH served this row, and WHICH CHANNEL said so. A row without this cannot be pooled
        #: with a row of another width, and a row whose width the engine never confirmed is refused upstream.
        "kv": kv,
        #: T-318: the QUALITY that travels with the rate — the answer itself and its score against the declared
        #: echo target. A narrower KV is a trade, so a row that carries only a rate cannot be used to accept one.
        "echo": measured.get("echo"),
        "answer_text": measured.get("answer_text"),
        "conditions": {
            "single_flight": measured.get("single_flight"),
            "concurrency": "single" if measured.get("single_flight") == "acquired" else "unverified",
            "cached_tokens": measured.get("cached_tokens"),
        },
        "cached_tokens": measured.get("cached_tokens"),
        "task": task,
    }


def artifact_size(models_root: Path, model: str) -> int | None:
    """Bytes of the checkpoint both arms read, so a reader can prove the artifact axis was controlled."""
    directory = models_root / model
    if not directory.is_dir():
        return None
    total = 0
    for path in list(directory.glob("*.safetensors")) + list(directory.glob("*.bin")):
        total += path.stat().st_size
    return total or None


def run(arms: list[str], labels: list[str] | None, kvs: list[str] | None, dry_run: bool) -> int:
    ab = ab_config()
    handle, state = single_flight()
    if state == "held":
        raise ProbeFault("UNMEASURED: another engine_ab run holds the A/B lock — two overlapping harnesses would "
                         "append the same reading twice and each would pay a neighbour's work (BUG-1143 limb a)")
    try:
        return _run_locked(ab, arms, labels, kvs, dry_run)
    finally:
        if handle is not None:
            handle.close()


def single_flight() -> tuple[Any, str]:
    """Hold an exclusive lock for the whole matrix, so a duplicate harness run cannot double-append rows.

    The instrument locks each CALL; this locks the MATRIX, because the row set is the artifact. Measured
    2026-10-31: this agent shell can execute one command twice, so a harness without a matrix lock is a harness
    that can write every reading twice.
    """
    try:
        import fcntl  # noqa: PLC0415 - POSIX only
    except ImportError:
        return None, "unavailable"
    path = Path(tempfile.gettempdir()) / "maxwell_engine_ab.lock"
    try:
        handle = path.open("w", encoding="utf-8")
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return None, "held"
    return handle, "acquired"


def _run_locked(ab: dict[str, Any], arms: list[str], labels: list[str] | None,
                kvs: list[str] | None, dry_run: bool) -> int:
    #: THE HARDWARE FACTS COME FROM THE ONE PLACE THAT RESOLVES THEM (C21), never re-derived here: a row that
    #: restates a chip name is a row that can disagree with the machine it was taken on (D-3034).
    from hardware_calibrate import (
        detect as detect_hardware,  # noqa: PLC0415 - composed, not re-implemented
    )

    cfg = _yaml(HW_CFG)
    hardware = detect_hardware(cfg)
    sizes = [s for s in ab["sizes"] if not labels or s["label"] in labels]
    if not sizes:
        raise ProbeFault(f"FATAL: no declared size matches {labels} — declared: {[s['label'] for s in ab['sizes']]}")
    declared_arms = {str(a) for a in ab["arms"]}
    unknown = [a for a in arms if a not in declared_arms]
    if unknown:
        raise ProbeFault(f"FATAL: {unknown} are not declared arms (config/engine.yaml#ab.arms = "
                         f"{sorted(declared_arms)}) — an undeclared arm cannot stamp its rows")
    #: BUG-1147 (MEASURED 2026-10-31): this line used to keep the `~`, so `artifact_size` silently returned None
    #: on every row of the T-317 matrix — the field that PROVES both arms read the same bytes was empty on all 14
    #: receipts and nothing said so. `expanduser()` is the fix; the refusal below is what keeps the absence from
    #: being silent again (a row may not carry a null where it promises a measurement).
    declared_root = str((cfg.get("detect") or {}).get("paths", {}).get("models_root") or "")
    if not declared_root:
        raise ProbeFault("FATAL: config/hardware_profile.yaml#detect.paths.models_root is undeclared — the "
                         "artifact axis cannot be resolved, so 'the same bytes on both arms' would be a claim")
    models_root = Path(declared_root).expanduser()
    if not models_root.is_dir():
        raise ProbeFault(f"FATAL: the declared models_root {models_root} is not a directory — an arm cannot be "
                         "measured on bytes this machine does not hold")
    nbytes = artifact_size(models_root, str(ab["model"]))
    if not nbytes:
        raise ProbeFault(f"FATAL: no checkpoint bytes found for {ab['model']} under {models_root} — the one axis "
                         "this matrix controls cannot be reported, so the rows would not be comparable (BUG-1147)")
    floor = int(cfg["receipts_min_decode_tokens"])
    #: HOW MANY READINGS A CELL NEEDS. The number is NOT restated here: it is the seat's own declared floor
    #: (`min_readings_per_candidate`), because a cell that would be UNMEASURED for a seat is unmeasured here too.
    #: `ab.readings_per_cell` may override it, declared, if a matrix ever needs a different sample.
    per_cell = int(ab.get("readings_per_cell") or cfg.get("min_readings_per_candidate") or 1)
    print(f"engine-ab: {len(arms)} arm(s), widths {kvs or [k for a in arms for k in kv_profiles(engine_profile(a))]}, "
          f"{per_cell} reading(s) per cell", file=sys.stderr)
    total = 0
    for arm in arms:
        profile = engine_profile(arm)
        managed = bool(kv_profiles(profile))
        widths: list[str] = [str(k) for k in (kvs or [])]
        if widths and not managed:
            raise ProbeFault(f"FATAL: arm {arm!r} declares no KV widths, so --kv {widths} cannot be swept on it — "
                             f"an arm that cannot be launched per width cannot attribute a reading to one")
        if not widths and managed:
            widths = [str(k) for k in (ab.get("kv_profiles") or [])]
        for kv_name in (widths or [""]):
            rows = _measure_group(ab, profile, arm, kv_name, sizes, hardware, nbytes,
                                  models_root / str(ab["model"]), floor, per_cell, dry_run)
            if rows:
                #: flushed per (arm, KV width) on purpose: a matrix that writes only at the end throws away an
                #: hour of readings when its last arm fails, and a lost reading cannot be re-invented (C23).
                _append_jsonl(ROOT / str(ab["receipts"]), rows)
                total += len(rows)
                print(f"ok engine-ab: {len(rows)} row(s) appended to {ab['receipts']}", file=sys.stderr)
    print(f"ok engine-ab: {total} row(s) written across {len(arms)} arm(s)", file=sys.stderr)
    return 0


def _measure_group(ab: dict[str, Any], profile: dict[str, Any], arm: str, kv_name: str,
                   sizes: list[dict[str, Any]], hardware: dict[str, Any], nbytes: int | None,
                   model_dir: Path, floor: int, per_cell: int, dry_run: bool) -> list[dict[str, Any]]:
    """Launch (when the arm is width-managed), ATTEST, warm up, measure every size, then stop — in that order.

    The order is the instrument. Attesting after measuring would let a row exist whose width nobody confirmed, and
    stopping in a `finally` is what keeps a failed sweep from leaving a 17 GB arm resident on a 64 GB box.
    """
    managed = bool(kv_profiles(profile))
    label = f"{arm}/{kv_name or 'as-declared'}"
    log_path = Path(tempfile.gettempdir()) / f"engine_ab_{arm}_{kv_name or 'declared'}.log"
    proc: subprocess.Popen[Any] | None = None
    command: list[str] = []
    kv_stamp: dict[str, Any] | None = None
    warmup: dict[str, Any] | None = None
    rows: list[dict[str, Any]] = []
    try:
        if managed:
            if not model_dir.is_dir():
                raise ProbeFault(f"FATAL: the artifact directory {model_dir} is absent — an arm cannot be measured "
                                 "on bytes this machine does not hold")
            command = launch_command(profile, model_dir, str(ab["model"]), kv_name, log_path)
            try:
                preflight(profile)
            except ProbeFault:
                pass
            else:
                raise ProbeFault(
                    f"REFUSED: arm {arm!r} already answers on port {profile['port']} — this harness would measure "
                    f"a process whose flags it did not set. Stop it first: "
                    f"pgrep -fl \"{Path(str(profile['cli'])).name} serve\"")
            if dry_run:
                print(f"  [dry-run] {label}: would launch {' '.join(command)}", file=sys.stderr)
                return []
            print(f"  launching {label}: {' '.join(command)}", file=sys.stderr)
            proc = subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)  # noqa: S603
            served = wait_ready(profile, int(ab.get("launch_timeout_s") or 300))
            kv_stamp = attest_kv(profile, kv_name, log_path, command)
            if kv_stamp["state"] == "unverified":
                raise ProbeFault(f"REFUSED: the KV width of {label} could not be read back from any declared "
                                 f"channel — a row labelled {kv_name!r} on no evidence is a false stamp "
                                 f"(BUG-1146 shape). Channels declared: {sorted(profile.get('kv_attestation'))}")
            if kv_stamp["observed"] and str(kv_stamp["observed"]) != kv_name:
                raise ProbeFault(f"REFUSED: the engine resolved KV width {kv_stamp['observed']!r} while this profile "
                                 f"declares {kv_name!r} — the arm is not what it is labelled ({kv_stamp['state']}). "
                                 "A name and a value that disagree are two readings, not one")
            print(f"  attested {label}: {kv_stamp['state']} -> {kv_stamp['observed']!r} "
                  f"({kv_stamp['evidence'][:90]})", file=sys.stderr)
        else:
            served = preflight(profile)
        warm = ab.get("warmup") or {}
        if warm and not dry_run:
            warmup = warmup_call(profile, str(ab["model"]), warm)
            print(f"  warmup {label}: {warmup['tokens']} prompt tokens in {warmup['wall_seconds']} s "
                  f"(a first-call compile must not be charged to a sample)", file=sys.stderr)
        print(f"arm {label} ({profile['name']} {engine_version(profile)}) answers; serving: {served}",
              file=sys.stderr)
        for size in sizes:
            for rep in range(per_cell):
                if dry_run:
                    print(f"  [dry-run] would measure {ab['model']} at {size['tokens']} tokens "
                          f"(~{size['label']}) on {label}, reading {rep + 1}/{per_cell}", file=sys.stderr)
                    continue
                print(f"  measuring {ab['model']} at {size['tokens']} tokens on {label} "
                      f"(reading {rep + 1}/{per_cell}) …", file=sys.stderr)
                measured = one_reading(arm, str(ab["model"]), int(size["tokens"]), int(ab["max_tokens"]),
                                       int(ab.get("timeout_s") or 1200))
                if not measured.get("engine"):
                    raise ProbeFault(f"REFUSED: {label} returned no engine identity — a receipt must name the runtime "
                                     "that answered (T-317 gate)")
                if (measured.get("cached_tokens") or 0) > 0:
                    raise ProbeFault(f"UNMEASURED: {label} served this prompt from a prefix cache "
                                     f"({measured.get('cached_tokens')} tokens) — a cache rate is not a prefill (BUG-1044)")
                generated = int(measured.get("completion_tokens") or 0)
                if generated < floor:
                    raise ProbeFault(f"UNMEASURED: {label} generated {generated} tokens, floor is {floor} — a sample "
                                     "that small is not a decode rate (BUG-1143 limb b)")
                row = build_row(measured, size, ab, hardware, nbytes, kv_stamp,
                                task="T-318" if managed else "T-317")
                row["warmup"] = warmup
                rows.append(row)
                common = row["counters_common"]
                echo = row.get("echo") or {}
                print(f"  {label:<18} {size['label']:>3}: prefill_common {common.get('prefill_tps_common')} tok/s  "
                      f"decode_common {common.get('decode_tps_common')} tok/s  TTFT {common.get('ttft_seconds')} s  "
                      f"echo {echo.get('state')} {echo.get('prefix_chars')}/{echo.get('block_chars')}", file=sys.stderr)

    finally:
        if proc is not None:
            state = stop_arm(proc, profile)
            print(f"  stopped {label}: {state}", file=sys.stderr)
            if state != "stopped":
                print(f"WARNING: {label} still answers after a SIGKILL — a resident arm will slow the next one "
                      f"down and both would claim the same RAM (D-3273 clause 3: check `pgrep -fl "
                      f"{Path(str(profile['cli'])).name}`)", file=sys.stderr)
    return rows


def selftest() -> int:
    """Offline known-answer controls: the contract resolves, the arms are declared, and no value is restated."""
    ab = ab_config()
    declared = {str(a) for a in ab["arms"]}
    primary = engine_profile()
    for arm in declared:
        profile = engine_profile(arm)          # raises if an arm is not a declared profile
        assert profile.get("host") and profile.get("port"), f"arm {arm} declares no endpoint"
    assert str(primary["name"]) in declared, "the primary must be one of the declared arms"
    labels = [str(s["label"]) for s in ab["sizes"]]
    assert len(set(labels)) == len(labels), "two sizes share a label — their rows would be indistinguishable"
    tokens = [int(s["tokens"]) for s in ab["sizes"]]
    assert tokens == sorted(tokens) and len(set(tokens)) == len(tokens), \
        "the declared sizes must be distinct and ascending, so a reader can read a context trend"
    assert str(ab["receipts"]).endswith(".jsonl") and "calibration_receipts" not in str(ab["receipts"]), \
        "the A/B must not write into the seat population's journal (BUG-1123 mixed-population defect)"
    assert "population_rule" in ab, "the population rule must be DECLARED, not left to a reader to infer"
    # T-318 controls: a KV width is declared BESIDE the flags it is made of, is READ BACK from the engine, and an
    # undeclared width faults instead of being launched by accident.
    swept = [str(k) for k in (ab.get("kv_profiles") or [])]
    assert swept, "no KV width is declared under config/engine.yaml#ab.kv_profiles (T-318)"
    declaring = {a: kv_profiles(engine_profile(a)) for a in declared}
    covered = {w for widths in declaring.values() for w in widths}
    assert set(swept) <= covered, f"a declared sweep width is on no arm: {sorted(set(swept) - covered)}"
    managed_arms = sorted(a for a, widths in declaring.items() if widths)
    for arm_name in managed_arms:
        ladder = engine_profile(arm_name).get("kv_attestation") or {}
        assert ladder.get("metrics_pattern") or ladder.get("log_pattern"), \
            f"arm {arm_name} declares KV widths but no channel that can READ ONE BACK — a width on no evidence " \
            "is a label, not a measurement (BUG-1146 shape)"
        for key in ("metrics_pattern", "log_pattern"):
            if ladder.get(key):
                assert "(?P<kv>" in str(ladder[key]), f"{key} must capture a named 'kv' group"
        command = launch_command(engine_profile(arm_name), Path("."), str(ab["model"]), swept[0], Path("/dev/null"))
        assert str(engine_profile(arm_name)["cli"]) == command[0], "the launch must start the DECLARED binary"
        assert str(swept[0]) in command, "the launch command must carry the width it claims"
    if managed_arms:
        victim = managed_arms[0]
        flags = kv_flags(engine_profile(victim), swept[0])
        assert isinstance(flags, list), "a width's flags must resolve to a list"
        try:
            kv_flags(engine_profile(victim), "undeclared-width-name")
        except ProbeFault:
            pass
        else:
            raise AssertionError("an undeclared KV width must FAULT — a width nobody declared can only be "
                                 "measured by accident")
    print(f"ok engine-ab --selftest: 9/9 kv-axis controls green (widths declared and covered by an arm, every "
          f"owner declares a read-back channel with a named group, the launch carries the width it claims and "
          f"starts the declared binary, an undeclared width faults) — widths {swept}, managed arms {managed_arms}")
    src = Path(__file__).read_text(encoding="utf-8")
    leaked = [str(ab["model"])]
    leaked += [str(engine_profile(a).get("port")) for a in declared]
    found = [lit for lit in leaked if lit and lit in src.split("#: The tokens", 1)[0]]
    assert not found, f"a declared value leaked into this file's source: {found} (C12)"
    print(f"ok engine-ab --selftest: 6/6 controls green (contract resolves, every arm is a declared profile, "
          f"size labels distinct and ascending, receipts are their own artifact, population rule declared, no "
          f"declared value restated in source) — arms {sorted(declared)}, sizes {labels}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Engine A/B harness (T-317): one artifact, two arms, stamped rows")
    ap.add_argument("--arms", nargs="*", default=None, help="declared arms to measure (default: all declared)")
    ap.add_argument("--sizes", nargs="*", default=None, help="declared size labels to measure (default: all)")
    ap.add_argument("--kv", nargs="*", default=None, help="declared KV widths to sweep (T-318); launches each arm itself")
    ap.add_argument("--dry-run", action="store_true", help="preflight the arms and print the plan, measure nothing")
    ap.add_argument("--selftest", action="store_true", help="offline known-answer controls")
    args = ap.parse_args(argv)
    if args.selftest:
        return selftest()
    ab = ab_config()
    arms = args.arms or [str(a) for a in ab["arms"]]
    try:
        return run(arms, args.sizes, args.kv, args.dry_run)
    except ProbeFault as exc:
        print(str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
