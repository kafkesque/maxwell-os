#!/usr/bin/env python3
"""calib_reading.py — THE READING LAYER beneath the personal-calibration resolver (BUG-1144 limb b).

WHAT THIS MODULE IS. The resolver (`scripts/hardware_calibrate.py`) assigns a seat from RECEIPTS. Before a seat
can be assigned, two questions must be answered, and answering them is this module's whole job:

    1. WHICH ROWS MAY BE COUNTED — `receipts` (only rows from THIS chip and THIS engine version), `gates` (the
       latest verdict per (gate, model), keyed on the row's OWN gate identity), `predict_decode` (the roofline,
       which may PRUNE a candidate and may never assign a role).
    2. WHAT A MEMORY FIGURE MAY BE PLANNED ON — `ceiling_reading` (two samples, a clock, and the provenance that
       makes a sample QUIET), the planning statistics over the quiet window, and `effective_budget` (the owner's
       policy cap, applied as `min(reading, cap)` because a cap is a CEILING and never a target).

WHAT IT MAY NOT DO. It assigns no seat, reads no config file of its own (`cfg` is always passed in, C12), and
holds no threshold, path or model name as a literal. It is a leaf: it imports nothing from the calibrator, so
the calibrator may import it without a cycle (C21).

WHY IT EXISTS AS A SEPARATE FILE (measured, not stylistic). MEASURED 2026-10-31: the calibrator stood at 98,526
chars against `config/r5_review_gate.yaml#tiers.deep.max_source_chars` = 100,000 - 1,474 chars of headroom, and
an OVERSIZED file can never carry a deep-tier verdict (scripts/check_r5_verdicts.py; BUG-746 is the crash that
anchored the cap at 98,664 reviewed chars). Three queued resolver edits (BUG-1123's fixture-aware aggregation,
T-314's objective, BUG-1141 limbs (b)/(c)) would each have failed the rail. The remedy is a smaller FILE - never
a raised CAP, because raising the cap re-admits the crash.

BEHAVIOUR-PRESERVING BY CONSTRUCTION. Every function below was moved VERBATIM from the calibrator: same name,
same signature, same docstrings, same provenance comments. The extraction's receipt is the calibrator's own
`--selftest` (22/22 controls) plus a key-path and roster comparison against the pre-split file; no line was
edited to make the move work.

⚠️ THE ONE RULE A FUTURE EDITOR MUST KEEP. A rate aggregate that selects rows by `generation_tokens` alone MIXES
POPULATIONS (BUG-1123: the same model read 49.42 t/s on a bare filler and 49.09 once one echo-v1 row entered the
median, n=3 -> n=4). The population filter belongs HERE, where the rows are chosen - not in the renderer.

CONTRACT (stated because a reading layer with an implicit contract is read two ways):
  * a DECLARATION that cannot be read is a FAULT and RAISES (C16) - a config this layer cannot parse must never
    become "no rows", because "no rows" and "unreadable" are different answers to a seat question;
  * a ROW that cannot be parsed is COUNTED and REPORTED through the caller's report dict, never silently dropped:
    MEASURED 2026-10-31, both loops below used `except JSONDecodeError: continue`, so a corrupt line shrank a
    population with no trace - the same shape as a verdict claiming more than its instrument measured (D-3273);
  * a ROW from a DIFFERENT chip or engine version is ALSO COUNTED and NAMED (not silently dropped), so an engine
    upgrade that empties the population reads as INVALIDATION — which versions, how many — and never ABSENCE
    (BUG-1201 limb a);
  * every WRITE is the one sanctioned append (`_append_jsonl` -> pipeline/io_guard.safe_write_jsonl: tempfile,
    fsync, byte-count verify, os.replace). No other function in this module mutates anything.
"""

from __future__ import annotations

import json
import re
import statistics
import sys
import tempfile
import time
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:  # the repo idiom: importable from a subprocess as well as from the calibrator
    sys.path.insert(0, str(ROOT))

def _now() -> str:
    """The clock every dynamic figure is stamped with (BUG-1060: a reading without a time is a claim)."""
    return time.strftime("%Y-%m-%dT%H:%M:%S")


def _pool(cfg: dict[str, Any]) -> dict[str, Any]:
    """ONE read of the engine's pool document: ceiling, resident and the loaded set come from the SAME instant.

    The endpoint is `config/engine.yaml#engine.status_endpoint`, not a literal, and the key is the declared
    pointer. Reading the ceiling from /health and the residency from /v1/models/status would be two instants
    presented as one — the exact defect this function exists to remove.
    """
    import yaml  # noqa: PLC0415

    engine = yaml.safe_load((ROOT / str(cfg["detect"]["engine"])).read_text(encoding="utf-8"))[
        "engine"
    ]
    url = f"http://{engine['host']}:{engine['port']}{engine['status_endpoint']}"
    from pipeline.pipeline_paths import OMLX_API_KEY  # noqa: PLC0415

    request = urllib.request.Request(url, headers={"Authorization": "Bearer " + str(OMLX_API_KEY)})
    with urllib.request.urlopen(request, timeout=10) as response:  # noqa: S310 - the declared home
        return json.loads(response.read().decode())


def unload_url(engine: dict[str, Any], model_id: str) -> str:
    """The DECLARED unload address for one model (BUG-1703 limb b). C12: the path is declared, never spelled here.

    RAISES when the declaration is absent rather than guessing a default: a harness that cannot say where a model is
    shed cannot honestly claim a clean pool, and a hardcoded fallback would make the claim look satisfied on a host
    whose engine never supported it.
    """
    template = str(engine.get("unload_endpoint") or "")
    if not template:
        raise RuntimeError(
            "calib_reading: config/engine.yaml#engine.unload_endpoint is not declared, so no model can be unloaded "
            "and a clean pool cannot be claimed (BUG-1703 limb b). Declare the endpoint, do not guess it."
        )
    return (
        f"http://{engine['host']}:{engine['port']}" + template.replace("{id}", model_id)
    )


def unload_all(cfg: dict[str, Any]) -> dict[str, Any]:
    """Shed every resident model so a measurement GROUP starts from a VERIFIED empty pool (BUG-1703 limb b).

    WHY THIS IS A FUNCTION AND NOT A FLAG. MEASURED 2026-11-23: a default `--record A B C D` sweep left four models
    resident (47.0 GB of a 55.3 GB ceiling - the admission soft target exactly, eviction disabled by declaration,
    BUG-803), so reading 1 was taken with 0-1 residents and reading 3 with 2-3, and residency ALONE moved prefill
    3.4% and decode 1.5%. A row that declares its residency (limb a) makes that visible; only shedding it makes the
    reading comparable.

    The result is a REPORT, never a bare boolean: what was asked, what failed and what is resident AFTER, because
    "unloaded" is a claim about the pool and the pool is the only thing that can confirm it. A failure is returned,
    not raised - one model refusing to unload must not abort a measurement group, but it must be visible on the
    caller's stderr and in the returned `errors`.
    """
    import yaml  # noqa: PLC0415

    engine = yaml.safe_load((ROOT / str(cfg["detect"]["engine"])).read_text(encoding="utf-8"))["engine"]
    from pipeline.pipeline_paths import OMLX_API_KEY  # noqa: PLC0415

    before = _pool(cfg)
    requested = sorted(
        str(m.get("id")) for m in (before.get("models") or []) if isinstance(m, dict) and m.get("loaded")
    )
    errors: list[str] = []
    for model_id in requested:
        request = urllib.request.Request(
            unload_url(engine, model_id),
            method="POST",
            headers={"Authorization": "Bearer " + str(OMLX_API_KEY)},
        )
        try:
            with urllib.request.urlopen(request, timeout=30) as response:  # noqa: S310 - the declared home
                response.read()
        except Exception as exc:  # noqa: BLE001 - reported, per C16
            errors.append(f"{model_id}: {type(exc).__name__}: {exc}")
    after = _pool(cfg)
    return {
        "requested": requested,
        "errors": errors,
        "loaded_count_after": after.get("loaded_count"),
        "loaded_ids_after": sorted(
            str(m.get("id")) for m in (after.get("models") or []) if isinstance(m, dict) and m.get("loaded")
        ),
        "read_at": _now(),
    }


def _append_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    """Append receipt rows through the ONE sanctioned JSONL writer (C6, BUG-188, R5 D-2962).

    A receipt a crash can truncate is not a receipt (D-3036); raw open("a")+fsync is NOT atomic — a crash
    mid-line leaves a torn record no reader can size-check. Append is therefore expressed as read-existing +
    write-all through pipeline/io_guard.safe_write_jsonl, which streams to a temp file, fsyncs, verifies the
    byte count on disk, and os.replace()s the result. shrink_guard is OFF: an append can never shrink the file.
    """
    from pipeline.io_guard import safe_write_jsonl  # noqa: PLC0415

    existing: list[dict[str, Any]] = []
    if path.is_file():
        existing = [
            json.loads(line)
            for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
    safe_write_jsonl(path, [*existing, *rows], shrink_guard=False)


def ceiling_reading(cfg: dict[str, Any], hardware: dict[str, Any]) -> dict[str, Any]:
    """The memory budget as a READING: clock, a second sample, the observed range, and the resident figure.

    BUG-1060: `final_ceiling` is computed against AVAILABLE memory, so it MOVED between 49.2 and 61.3 GiB within
    one hour on this host. A single sample printed as a property turned "43.7 GiB into 40.4 usable" into a
    standing fact when neither number was stable. Two samples per call make a moving figure VISIBLE in the run
    that reads it; the receipt keeps every reading so the quoted range is a set of measurements, not a memory.
    """
    spec = cfg["memory"].get("ceiling_readings") or {}
    fallback = round(float(hardware["ram_gb"]) - float(cfg["memory"]["fallback_reserve_gb"]), 1)
    try:
        first = _pool(cfg)
    except Exception as exc:  # noqa: BLE001 - the fallback is declared, and its reason is reported
        return {
            "gb": fallback,
            "source": f"RAM minus reserve (engine unreachable: {type(exc).__name__})",
            "at": _now(),
            "planning": {
                "gb": effective_budget(cfg, fallback),
                "basis_gb": fallback,
                "code": "REFUSED",
                "quiet_n": 0,
                "min_quiet": int(spec.get("min_quiet_samples") or 0),
                "stable": False,
                "excluded": {},
                "range_gb": (None, None),
            },
            "planning_gb": effective_budget(cfg, fallback),
            "gb_second": None,
            "range_gb": None,
            "n_readings": 0,
            "receipt": None,
            "resident_gb": None,
            "loaded": None,
            "quiet": None,
        }
    at = _now()
    ceiling_gb = round(float(first["final_ceiling"]) / 2**30, 1)
    resident_gb = round(float(first["current_model_memory"]) / 2**30, 1)
    loaded = sorted(m.get("id") for m in first.get("models") or [] if m.get("loaded"))
    #: BUG-1142 limb (a): the pool document already says whether a LOAD is in flight — `is_loading` is a field the
    #: engine publishes (MEASURED 2026-10-31 against /v1/models/status), so the provenance is RESOLVED rather than
    #: inferred from residency (which is not a discriminator: resident 32.4 GiB read 48.0 while resident 4.0 GiB
    #: read 47.4). A sample taken during a load measures the load.
    loading = sorted(m.get("id") for m in first.get("models") or [] if m.get("is_loading"))
    measuring = _measuring_in_flight(cfg) if spec.get("provenance") else None
    second_gb: float | None = None
    moving = False
    if spec.get("receipt"):
        time.sleep(float(spec.get("second_sample_gap_s") or 0))
        try:
            second = _pool(cfg)
            second_gb = round(float(second["final_ceiling"]) / 2**30, 1)
            #: the SAME pool read twice: a residency that changed inside the gap means a load or an eviction is
            #: happening in this window, whoever triggered it — the one perturbation no lock of ours can see.
            moving = abs(
                float(second["current_model_memory"]) - float(first["current_model_memory"])
            ) > (float(spec.get("moving_tolerance_gb") or 0) * 2**30)
            loading = sorted(
                set(loading)
                | {m.get("id") for m in second.get("models") or [] if m.get("is_loading")}
            )
        except Exception:  # noqa: BLE001 - a second sample is evidence, and its absence is reported not faked
            second_gb = None
        quiet = not loading and not moving and measuring is not True
        receipt = ROOT / str(spec["receipt"])
        _append_jsonl(
            receipt,
            [
                {
                    "at": at,
                    "final_ceiling_gb": ceiling_gb,
                    "resident_gb": resident_gb,
                    "loaded_count": len(loaded),
                    #: BUG-1142 limb (b): the CONDITIONS this sample was taken under. Without them a contaminated
                    #: sample is indistinguishable from a quiet one, which is how a transient load re-seated the
                    #: brain (43.1 GiB sample at 16:17:07 → the 27.1 GiB planner fell out of its own budget).
                    "quiet": quiet,
                    "measuring": measuring,
                    "loading": loading,
                    "moving": moving,
                }
            ],
        )
        stats = _observed_range(
            receipt,
            int(spec.get("report_window_n") or 0),
            int(spec.get("min_quiet_samples") or 0),
        )
    else:
        quiet = not loading and not moving and measuring is not True
        stats = _planning_stats([], 0, 0)
    planning = _planning_basis(cfg, stats, ceiling_gb, quiet)
    return {
        "gb": ceiling_gb,
        "source": "engine final_ceiling (a DYNAMIC reading, BUG-1060)",
        "at": at,
        "planning": planning,
        "planning_gb": planning["gb"],
        "gb_second": second_gb,
        "range_gb": (stats["lo"], stats["hi"]) if stats["lo"] is not None else None,
        "n_readings": stats["n"],
        "receipt": str(spec.get("receipt")) if spec.get("receipt") else None,
        "resident_gb": resident_gb,
        "loaded": loaded,
        "quiet": quiet,
    }


def _measuring_in_flight(cfg: dict[str, Any]) -> bool:
    """Is a measuring act holding the instrument lock RIGHT NOW? Non-blocking probe, never a wait.

    The lock is `scripts/measure_prefill.py`'s own single-flight lock (BUG-1143 limb a), taken here as a SHARED
    probe: a shared non-blocking acquire FAILS while an exclusive holder exists, which is exactly the question
    asked. The probe never blocks and never holds, because a sampler that waited would measure its own wait.
    An unavailable probe returns True (fail-closed): a sample whose provenance could not be read is not quiet.
    """
    try:
        import fcntl
    except ImportError:  # pragma: no cover - macOS/Linux only, and the caller treats it as not-quiet
        return True
    name = ((cfg.get("memory") or {}).get("ceiling_readings") or {}).get("measuring_lock_name")
    if not name:
        return False
    try:
        handle = (Path(tempfile.gettempdir()) / str(name)).open("a", encoding="utf-8")
    except OSError:
        return True
    try:
        fcntl.flock(handle, fcntl.LOCK_SH | fcntl.LOCK_NB)
    except OSError:
        return True
    finally:
        handle.close()
    return False


def _observed_range(receipt: Path, window: int, min_quiet: int = 0) -> dict[str, Any]:
    """The receipt's measured range AND the quiet subset a seat may rest on, from ONE read of the file."""
    if not receipt.is_file():
        return _planning_stats([], window, min_quiet)
    rows = [
        json.loads(line)
        for line in receipt.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    return _planning_stats(rows, window, min_quiet)


def _planning_stats(rows: list[dict[str, Any]], window: int, min_quiet: int) -> dict[str, Any]:
    """Range over the window plus the QUIET subset that may decide a durable seat (BUG-1142).

    (1) DEDUPE BY INSTANT. This harness runs every command twice, so the receipt holds identical pairs (MEASURED
    2026-10-31: 6 pairs share one `at`). Two writes of one reading are ONE sample; counting them twice inflates a
    window whose whole purpose is to be a range of independent samples.
    (2) QUIET ONLY. A sample taken while a model was loading, while a measuring act held the instrument lock, or
    while the pool's residency moved inside the 2 s gap measures a PERTURBED HOST — it is evidence about the
    perturbation, never about the ceiling, so it may not lower the budget a durable seat is decided from
    (MEASURED: the 43.1 GiB sample that reseated the brain was taken during two overlapping probes + a load).
    A row written before this stamp existed carries no `quiet` key: it is counted as UNSTAMPED and reported, never
    silently promoted to quiet (D-3273: refuse rather than infer).
    """
    rows = [r for r in rows if isinstance(r.get("final_ceiling_gb"), (int, float))]
    if window:
        rows = rows[-window:]
    seen: set[str] = set()
    distinct: list[dict[str, Any]] = []
    duplicates = 0
    for row in rows:
        key = f"{row.get('at')}|{row.get('final_ceiling_gb')}"
        if key in seen:
            duplicates += 1
            continue
        seen.add(key)
        distinct.append(row)
    values = [float(r["final_ceiling_gb"]) for r in distinct]
    quiet_values = [
        float(r["final_ceiling_gb"]) for r in distinct if r.get("quiet") is True
    ]
    return {
        "lo": min(values) if values else None,
        "hi": max(values) if values else None,
        "n": len(distinct),
        "quiet_lo": min(quiet_values) if quiet_values else None,
        "quiet_n": len(quiet_values),
        "min_quiet": int(min_quiet),
        "excluded": {
            "duplicate": duplicates,
            "measuring": sum(1 for r in distinct if r.get("measuring") is True),
            "loading": sum(1 for r in distinct if r.get("loading")),
            "moving": sum(1 for r in distinct if r.get("moving") is True),
            "unstamped": sum(1 for r in distinct if "quiet" not in r),
        },
    }


def _planning_basis(
    cfg: dict[str, Any],
    stats: dict[str, Any],
    current_gb: float,
    current_quiet: bool,
) -> dict[str, Any]:
    """The budget a SEAT may be decided from, with the named state of its evidence.

    BUG-1060 limb 3 is KEPT — plan on the LOW END, never the top of a moving range, because an assignment that
    only holds at the top rewrites itself when another app takes RAM. BUG-1142 adds WHAT the low end is taken
    over: quiet samples only. When the window holds no quiet sample the current reading is used and the state says
    so in words, because the REPORT must still render; the durable act (`--write`) is what refuses, and it names
    the act that clears the refusal (D-3273 cl. 3).
    """
    min_quiet = int(stats.get("min_quiet") or 0)
    quiet_n = int(stats.get("quiet_n") or 0)
    if stats.get("quiet_lo") is not None:
        code = "QUIET"
        basis = float(stats["quiet_lo"])
    elif current_quiet:
        code = "CURRENT-READING-ONLY"
        basis = float(current_gb)
    else:
        code = "REFUSED"
        basis = float(current_gb)
    return {
        "gb": effective_budget(cfg, basis),
        "basis_gb": round(basis, 1),
        "code": code,
        "quiet_n": quiet_n,
        "min_quiet": min_quiet,
        "stable": code != "REFUSED" and quiet_n >= min_quiet,
        "excluded": stats.get("excluded") or {},
        "range_gb": (stats.get("lo"), stats.get("hi")),
    }


def replay_budget(cfg: dict[str, Any], hardware: dict[str, Any]) -> dict[str, Any]:
    """The planning budget WITHOUT sampling: the same window and the same rules, and NO new reading (BUG-1148).

    WHY THIS EXISTS. `ceiling_reading` is a MEASURING act: it reads the engine pool TWICE, sleeps
    `second_sample_gap_s`, and APPENDS a row to the receipt. That is right for a run that is about to decide a
    seat, and wrong for a RAIL, because a rail must be idempotent and may never mint evidence by asking a
    question. MEASURED 2026-11-03: the governed ladder runs its lines many times a day, so a sampling check would
    append a row per question AND each appended row moves the very window the answer is computed from.

    WHAT IT REPLAYS, AND WHY THAT IS NOT A SECOND RULE. It runs the identical selector as the measuring path
    (`_observed_range` -> `_planning_stats` -> `_planning_basis`) over the rows ALREADY in the receipt, and uses
    the LAST row as the current reading. So a replay and a measuring act can differ only in whether a NEW sample
    exists - never in how a sample is judged - and the returned `source` names which of the two ran.

    WHAT IT REFUSES. It does not fall back to a fresh engine read when the receipt is empty: an absent population
    is REPORTED (`code: NO-RECEIPT`, `stable: False`), because a check that samples to answer is a measuring act
    wearing a check's name. A row it cannot parse is COUNTED (`malformed_rows`), never silently dropped (C16).
    """
    spec = cfg["memory"].get("ceiling_readings") or {}
    receipt = ROOT / str(spec["receipt"]) if spec.get("receipt") else None
    window = int(spec.get("report_window_n") or 0)
    min_quiet = int(spec.get("min_quiet_samples") or 0)
    rows: list[dict[str, Any]] = []
    malformed = 0
    if receipt is not None and receipt.is_file():
        for line in receipt.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                malformed += 1
    stats = _planning_stats(rows, window, min_quiet)
    last = rows[-1] if rows else {}
    current = last.get("final_ceiling_gb")
    if isinstance(current, (int, float)) and not isinstance(current, bool):
        planning = _planning_basis(cfg, stats, float(current), last.get("quiet") is True)
        gb: float | None = round(float(current), 1)
    else:
        fallback = round(
            float(hardware["ram_gb"]) - float(cfg["memory"]["fallback_reserve_gb"]), 1
        )
        planning = {
            "gb": effective_budget(cfg, fallback),
            "basis_gb": fallback,
            "code": "NO-RECEIPT",
            "quiet_n": 0,
            "min_quiet": min_quiet,
            "stable": False,
            "excluded": stats.get("excluded") or {},
            "range_gb": (None, None),
        }
        gb = None
    return {
        "gb": gb,
        "source": "replayed from " + str(spec.get("receipt")) + " (no sample taken: a check may not mint one)",
        "at": last.get("at"),
        "planning": planning,
        "planning_gb": planning["gb"],
        "gb_second": None,
        "range_gb": (stats["lo"], stats["hi"]) if stats["lo"] is not None else None,
        "n_readings": stats["n"],
        "receipt": str(spec.get("receipt")) if spec.get("receipt") else None,
        "resident_gb": last.get("resident_gb"),
        "loaded": None,
        "quiet": last.get("quiet"),
        "replayed": True,
        "malformed_rows": malformed,
    }


def planning_text(planning: dict[str, Any]) -> str:
    """The face of the planning budget: WHICH samples decided it, and what was excluded and why (BUG-1142).

    A budget printed without its basis is the defect the bug is about, so this line always names the population.
    """
    if not planning:
        return "NOT READ"
    excl = planning.get("excluded") or {}
    dropped = ", ".join(
        f"{n} {why}"
        for why, n in (
            ("in a measuring act", excl.get("measuring", 0)),
            ("during a load", excl.get("loading", 0)),
            ("with residency moving", excl.get("moving", 0)),
            ("duplicate instant(s)", excl.get("duplicate", 0)),
        )
        if n
    )
    basis = (
        f"the LOWEST of {planning['quiet_n']} quiet sample(s)"
        if planning["code"] == "QUIET"
        else "the CURRENT reading only — no quiet sample in the window"
        if planning["code"] == "CURRENT-READING-ONLY"
        else "NOT HONOURED: this sample is itself perturbed (a load or a measuring act is in flight)"
    )
    text = (
        f"{planning['gb']} GiB — {basis}, not the top of a moving range (BUG-1060 limb 3); "
        f"a seat that only holds at the top rewrites itself when another app takes RAM"
    )
    if dropped:
        text += f" [excluded: {dropped}]"
    if planning["code"] == "QUIET" and not planning["stable"]:
        text += (
            f" — THIN: {planning['quiet_n']}/{planning['min_quiet']} quiet sample(s); a durable write waits for "
            f"{planning['min_quiet']} distinct quiet instants"
        )
    return text


def ceiling_text(reading: dict[str, Any]) -> str:
    """The face of a dynamic figure: value, clock, second sample, and the range it was drawn from (BUG-1060)."""
    if not reading:
        return "NOT READ"
    text = f"{reading['gb']} GiB read at {reading.get('at') or 'NOT STAMPED'}"
    second = reading.get("gb_second")
    if second is not None and abs(float(second) - float(reading["gb"])) >= 0.05:
        text += f", {second} GiB two seconds later (the ceiling MOVES)"
    rng = reading.get("range_gb")
    if rng:
        text += (
            f"; observed range {rng[0]}-{rng[1]} GiB over the last {reading.get('n_readings')} reading(s)"
            f" in {reading.get('receipt')}"
        )
    return text


def receipts(cfg: dict[str, Any], hardware: dict[str, Any],
             report: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """Measured receipts that belong to THIS hardware and THIS engine version (never pooled across them).

    A row that cannot be parsed is COUNTED into `report` and named by the caller (C16). It is not raised: one
    corrupt historical line must not stop a resolver, but a population that silently shrinks is a number nobody
    can size either. A row from a DIFFERENT chip or engine version is ALSO counted and named — an engine upgrade
    that empties the population must read as INVALIDATION (every receipt under a previous ruler), not ABSENCE
    (BUG-1201 limb a), so the caller can say WHICH versions the discarded rows were taken under.
    """
    path = ROOT / str(cfg["receipts"])
    rows: list[dict[str, Any]] = []
    if not path.is_file():
        return rows
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            if report is not None:
                report["malformed_rows"] = report.get("malformed_rows", 0) + 1
            continue
        chip = (row.get("hardware") or {}).get("chip")
        if chip != hardware["chip"]:
            if report is not None:
                report["other_chip"] = report.get("other_chip", 0) + 1
            continue
        version = (row.get("engine") or {}).get("version")
        if version != hardware["engine_version"]:
            if report is not None:
                report["other_engine_version"] = report.get("other_engine_version", 0) + 1
                by_version = report.setdefault("dropped_engine_versions", {})
                key = str(version) if version else "NOT RECORDED"
                by_version[key] = by_version.get(key, 0) + 1
            continue
        rows.append(row)
    return rows


def population(
    cfg: dict[str, Any],
    measured: list[dict[str, Any]],
    prompt_tokens: int | None = None,
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """WHICH ROWS MAY BE COUNTED AS THE SAME THING — one fixture, one prompt size, one engine (BUG-1123 limb b).

    WHY THIS IS A SELECTOR AND NOT A FOOTNOTE. A rate is only comparable with a rate taken under the SAME
    conditions, and this resolver used to select rows on ONE axis — the generation-token floor — so a 2048-token
    reading of a bare filler and a 2048-token reading of the echo fixture were pooled as if they were the same
    measurement. MEASURED 2026-10-31: pooled, the brain margin reads 46.45 vs 39.86 tok/s = 16.5%; restricted to
    echo-v1 it reads 43.15 vs 39.54 = 8.4%. The RANKING held and the MARGIN did not — the ranking held by luck,
    and a near-double margin is a decision made on a defect.

    THE THREE POPULATION AXES, each declared rather than inferred (C12):
      * the DECLARED fixture id (`config/hardware_profile.yaml#record.fixture.id`) — a row from another prompt is
        not a slower reading of this one, it is a reading of another thing;
      * the PROMPT SIZE — `record.prompt_tokens` within `prompt_size_tolerance` for the calibration population,
        or the size PASSED IN when a role ranks at its own context (T-314), because the tokenizer decides the real
        count and an exact match would reject every honest row;
      * the generation-token floor (`receipts_min_decode_tokens`), because a 10-token answer is not a rate.
    The ENGINE axis is already applied upstream by `receipts()` (same chip AND same engine version), so an A/B
    arm's rows can never reach this function — the T-317 artifact is separate for exactly that reason.

    RETURNS the kept rows and a NAMED count of what was dropped and why, so a reader can see WHICH population
    produced a number instead of being told a total (D-3273 clause 1). Fewer than `min_readings_per_candidate`
    kept rows is not a small sample to average over: the caller reports UNMEASURED plus the act that clears it.
    """
    record = cfg.get("record") or {}
    fixture = record.get("fixture") or {}
    declared_id = str(fixture.get("id") or "")
    #: T-314 (D-3277 clause 4): the SIZE axis is a PARAMETER, never a constant of the reader. A role whose act is
    #: a turn at its own context cannot be ranked on a reading taken at the calibration fixture's size, so the
    #: size is passed in and the default stays the declared calibration size (so every existing caller is
    #: unchanged and the guard below fires in BOTH directions: a 2k row cannot fill a 32k seat, and a 32k row
    #: does not enter the 2k aggregate).
    declared_size = record.get("prompt_tokens") if prompt_tokens is None else int(prompt_tokens)
    tolerance = float(cfg.get("prompt_size_tolerance") or 0)
    floor = int(cfg.get("receipts_min_decode_tokens") or 0)
    dropped = {"below_token_floor": 0, "other_fixture": 0, "other_prompt_size": 0}
    kept: list[dict[str, Any]] = []
    for row in measured:
        if int(row.get("generation_tokens") or 0) < floor:
            dropped["below_token_floor"] += 1
            continue
        # A row that declares NO fixture cannot be counted under a declared one: absence is not a match. It stays
        # in the journal as evidence (it was a real reading) and stops being evidence ABOUT this quantity.
        if declared_id and str(row.get("fixture_id") or "") != declared_id:
            dropped["other_fixture"] += 1
            continue
        row_size = row.get("prompt_tokens")
        if declared_size and row_size is not None:
            low, high = float(declared_size) * (1 - tolerance), float(declared_size) * (1 + tolerance)
            if not low <= float(row_size) <= high:
                dropped["other_prompt_size"] += 1
                continue
        kept.append(row)
    return kept, dropped


def unmeasured_remedy(cfg: dict[str, Any], model: str, prompt_tokens: int | None = None) -> str:
    """The ACT that clears an UNMEASURED seat — reachable, exact and copy-pasteable (D-3273 clause 3, D-3100).

    A rail whose remedy the system refuses by construction is a dead end, and a dead end teaches its reader to
    ignore the rail. This one names the ONE command that produces the missing readings, with the count it needs.

    T-314: the act is SIZE-AWARE, because a seat ranked at its own context cannot be cleared by a reading at the
    calibration fixture's size. Naming the 2,048-token command for a 32,768-token seat would be the dead end this
    clause exists to prevent - reachable-looking, and refused by the population selector the moment it ran.
    """
    need = int(cfg.get("min_readings_per_candidate") or 1)
    #: spelled out deliberately: MEASURED 2026-10-31, the deep reviewer twice reported this line as an unclosed
    #: parenthesis while py_compile, ruff and the gate's own syntax layer all answered PASS. The nesting was legal
    #: and the verdict was wrong; what changed is the FORM that invited the misreading, not the behaviour.
    record = cfg.get("record") or {}
    fixture_decl = record.get("fixture") or {}
    fixture = str(fixture_decl.get("id") or "the declared fixture")
    recorded_at = int(record.get("prompt_tokens") or 0)
    size_flag = ""
    size_note = ""
    if prompt_tokens is not None and int(prompt_tokens) != recorded_at:
        size_flag = " --tokens " + str(int(prompt_tokens))
        size_note = " at " + str(int(prompt_tokens)) + " prompt tokens (the size this role's act is measured at)"
    return ("run `python3 scripts/hardware_calibrate.py --record "
            + " ".join([model] * need)
            + size_flag
            + f"` — {need} reading(s) under {fixture}{size_note} is what this seat requires")


#: WHICH DIRECTION A SEAT IS SORTED IN, DECLARED PER OBJECTIVE (T-314). Every historical objective here is a RATE,
#: so "higher wins" was implied by the sort and stated nowhere; a COST cannot borrow that implication without
#: inverting the seat. `seconds_per_item` dodges it by returning a reciprocal (items/s), which is why the review
#: seat reads as a rate - and why a future editor could "fix" a cost objective by taking its reciprocal and
#: silently rank the slowest model first. The direction is a declaration, not a convention.
MINIMISED_OBJECTIVES = frozenset({"turn_seconds"})


def rank_prompt_tokens(spec: dict[str, Any]) -> int | None:
    """The PROMPT SIZE a role's act is measured at, resolved from the role's OWN declaration (T-314, D-3277 c4).

    ABSENT means the calibration population's size, so every role that declares nothing keeps the reading it had
    (one-way change, no silent re-ranking). `min_ctx` is the honest word for the common case - a role promises a
    context, so its act is a turn AT that context - and it keeps the size where the requirement already lives
    instead of adding a second number that could drift away from it (C12).

    An unreadable value RAISES: a size the resolver cannot resolve is a FAULT, never "no size" (C16), because the
    fallback would silently rank the seat on the calibration reading it was declared not to use.
    """
    declared = spec.get("rank_at")
    if declared is None:
        return None
    if isinstance(declared, int) and not isinstance(declared, bool):
        if int(declared) <= 0:
            raise RuntimeError("rank_at " + str(declared) + " is not a prompt size - a role cannot be ranked at "
                               "zero or negative tokens (T-314)")
        return int(declared)
    if str(declared) == "min_ctx":
        ctx = spec.get("min_ctx")
        if not ctx:
            raise RuntimeError("rank_at: min_ctx is declared but this role declares no min_ctx - a seat ranked at "
                               "a context it never promised has no referent (D-3034)")
        return int(ctx)
    raise RuntimeError("rank_at " + repr(declared) + " is not a size this resolver can resolve - only an integer "
                       "or 'min_ctx' are declared words (T-314)")


def reading_at(
    cfg: dict[str, Any], measured: list[dict[str, Any]], prompt_tokens: int, model: str
) -> dict[str, Any]:
    """A candidate's rates AT ONE PROMPT SIZE, with the population it was drawn from and the act that clears it.

    The SAME selector, the SAME tolerance and the SAME floor as the calibration aggregate - only the size axis
    moves, so a class-context seat and a calibration seat are not two different measurements of the same kind.
    An empty population is UNMEASURED plus `remedy`, never a zero, never an extrapolation: a rate read at 2,048
    tokens cannot be SCALED to 32,768 (attention is not linear in context, MEASURED T-318: decode falls 40.5%
    from 8k to 26k on the same artifact), so the honest answer is the missing reading.
    """
    kept, dropped = population(cfg, measured, prompt_tokens=int(prompt_tokens))
    out: dict[str, Any] = {
        "prompt_tokens": int(prompt_tokens),
        "decode_tps": None,
        "prefill_tps": None,
        "n_readings": len(kept),
        "source": "MEASURED" if kept else "UNMEASURED",
        "dropped": dropped,
        "remedy": None if kept else unmeasured_remedy(cfg, model, prompt_tokens=int(prompt_tokens)),
    }
    if kept:
        out["decode_tps"] = round(statistics.median([float(r["decode_tps"]) for r in kept]), 2)
        out["prefill_tps"] = round(statistics.median([float(r["prefill_tps"]) for r in kept]), 2)
    return out


def row_at_class(row: dict[str, Any], view: dict[str, Any]) -> dict[str, Any]:
    """A candidate row RE-READ at one prompt size, so the seat loop needs no second set of filter rules.

    The copy is deliberate: the same row object feeds every other role, and mutating it in place would leave the
    calibration aggregate describing a population it was not drawn from - the alias drift this repo has already
    paid for once (BUG-1371: a control that passes while proving nothing). Memory, gates, fit and declared roles
    are size-independent and travel unchanged; only the rates, their sample size, their population and their
    remedy move.
    """
    out = dict(row)
    for key in ("decode_tps", "prefill_tps", "n_readings", "source", "dropped", "remedy"):
        out[key] = view.get(key)
    out["rank_prompt_tokens"] = view.get("prompt_tokens")
    return out


def turn_seconds(cfg: dict[str, Any], row: dict[str, Any], prompt_tokens: int | None) -> float | None:
    """THE BRAIN'S ACT, PRICED: a COLD turn at the role's own context — prompt prefill plus the answer's decode.

    WHY THIS AND NOT decode_tps (D-3277 clause 4, measured). At a 32k context the prompt is 99% of the work: on
    the rows this repo already holds, a 26,214-token prefill bills 62.8 s (gemma-4-E4B at 417.67 t/s) to 611.2 s
    (Qwen3.8-27B-MTP4 at 42.89 t/s, D-3199), while 128 answer tokens bill 3.2-7.9 s. A seat ranked on decode is
    therefore ranked on the residual, and it awards the seat to a model whose TURN is ten times longer.

    COLD, because the prefix cache makes every later turn cheaper and never more expensive (BUG-885 PROVEN, 22.2x
    on a 26,240-token prefix): the cold bill is the WORST turn, which is the one a wall has to hold.

    Returns None when either rate is missing, so a seat cannot be won by half an arithmetic (C16).
    """
    prefill = row.get("prefill_tps")
    decode = row.get("decode_tps")
    if prompt_tokens is None:
        raise RuntimeError("turn_seconds was called with no prompt size - a turn objective with no declared context "
                           "has no referent, and 0 tokens would price an empty prompt as a free one (T-314, C16)")
    if not prefill or not decode:
        return None
    out_tokens = int((cfg.get("record") or {}).get("max_tokens") or 0)
    return float(prompt_tokens) / float(prefill) + float(out_tokens) / float(decode)


def minimise(objective: str) -> bool:
    """Whether this objective's SMALLEST value wins — read from the declaration above, never inferred from a name."""
    return str(objective) in MINIMISED_OBJECTIVES


def parse_size_gb(raw: Any) -> float | None:
    """A declared size STRING ('8GB', '512MB', 8589934592) -> GiB as float; None when it is not a size at all.

    Moved here 2026-11-10 with the other readers of a DECLARED value: what a memory figure may be PLANNED ON is
    this module's second stated job, and the resolver was 150 bytes from the deep-review cap (T-221/BUG-746).
    The engine writes sizes as strings with a unit suffix, and `auto` / `null` are real values it uses. A parser
    that turned `auto` into 0.0 would print a zero reserve as if it were a reading, so an unparseable token
    returns None and the caller falls back WITH A NAMED REASON (BUG-1071).
    """
    if isinstance(raw, (int, float)) and not isinstance(raw, bool):
        return (
            round(float(raw) / 2**30, 2) if raw > 2**20 else round(float(raw), 2)
        )  # bytes vs a bare number
    if not isinstance(raw, str):
        return None
    text = raw.strip().upper().replace(" ", "")
    for suffix, factor in (
        ("TIB", 1024.0),
        ("TB", 1024.0),
        ("GIB", 1.0),
        ("GB", 1.0),
        ("MIB", 1 / 1024),
        ("MB", 1 / 1024),
        ("KIB", 1 / 2**20),
        ("KB", 1 / 2**20),
    ):
        if text.endswith(suffix):
            try:
                return round(float(text[: -len(suffix)]) * factor, 2)
            except ValueError:
                return None
    return None


def declared_window(cand: dict[str, Any]) -> dict[str, Any]:
    """The window THIS ID is granted, as the candidate register declares it (BUG-1380, BUG-1381).

    THREE QUANTITIES, NEVER ONE NUMBER. `roles.<role>.min_ctx` says what a role REQUIRES. An id is GRANTED
    whatever `~/.omlx/model_settings.json#models.<id>.max_context_window` allows — an explicit per-id knob that
    for four of the most-used ids sits 4x below what the bytes hold. What the ARTIFACT can hold is a third fact,
    the model's own context length. MEASURED 2026-11-10: `--tokens 32768` on a 131,072-token artifact whose id is
    granted 32,768 returns `HTTP 400: Prompt is too long: 32866 tokens > 32768 maximum context length`, while the
    namespaced twin of the same bytes accepts a 50,179-token prompt. A grant is a POLICY, and the register now
    declares it beside the speed reading so a seat can be refused on it.

    A window that cannot be READ is a FAULT and RAISES (C16). The alternative — a missing declaration read as
    "no limit" — is the blind spot this function ends: it would seat a role on an axis nothing ever checked.
    """
    raw = cand.get("served_ctx")
    model = str(cand.get("model") or "")
    if not isinstance(raw, dict):
        raise RuntimeError(
            f"{model}: no `served_ctx` is declared — the served window is an eligibility axis, and an axis "
            "with no declaration is a blind spot rather than a default (BUG-1380)"
        )
    tokens = raw.get("tokens")
    if tokens is not None and (
        isinstance(tokens, bool) or not isinstance(tokens, int) or tokens <= 0
    ):
        raise RuntimeError(f"{model}: served_ctx.tokens must be a positive integer or null, got {tokens!r}")
    artifact = raw.get("artifact_ctx")
    if artifact is not None and (isinstance(artifact, bool) or not isinstance(artifact, int)):
        raise RuntimeError(f"{model}: served_ctx.artifact_ctx must be an integer or null, got {artifact!r}")
    return {
        "tokens": tokens,
        "artifact_ctx": artifact,
        "measured_at": str(raw.get("measured_at") or ""),
        "why": str(raw.get("why") or ""),
    }


def window_refusal(
    min_ctx: Any, window: dict[str, Any] | None, role: str, model: str
) -> dict[str, Any] | None:
    """Why THIS candidate may not take THIS role on the window axis, or None when it may — the arithmetic NAMED.

    A refusal is a RESULT, never a silence: the face renders it beside the seat, because a candidate that
    vanishes from a pool is indistinguishable from one that was never measured (BUG-1063 limb 2's class). The
    `why` names both numbers and, where the artifact is larger, says which of the three quantities the gap is —
    a GRANT that could be raised — so a reader cannot mistake a policy for a capability.
    """
    if min_ctx is None:
        raise RuntimeError(f"role {role} declares no min_ctx — a role with no context requirement is not testable")
    served = (window or {}).get("tokens")
    if served is None:
        return {
            "model": model,
            "role": role,
            "min_ctx": int(min_ctx),
            "why": "the register declares NO served window for this id, so it cannot serve a role at all",
        }
    if int(served) >= int(min_ctx):
        return None
    artifact = (window or {}).get("artifact_ctx")
    gap = (
        f" (the artifact itself holds {artifact}: the gap is a per-id GRANT, not a capability)"
        if artifact and int(artifact) > int(served)
        else ""
    )
    return {
        "model": model,
        "role": role,
        "served_ctx": int(served),
        "min_ctx": int(min_ctx),
        "artifact_ctx": artifact,
        "why": f"served window {int(served)} < the {int(min_ctx)} this role declares{gap}",
    }


def refusal_lines(refused: Any) -> list[str]:
    """The window refusals as RENDERED LINES, so the resolver prints them and the wording has ONE home.

    A refusal that lives only in a JSON face is a refusal a human running the resolver never sees, and the
    resolver's own table is where a seat is read. Lives here because the resolver is 1.2 KB from the R5 deep cap
    and this is presentation of the reading layer's own verdict (T-221/BUG-746: split, never a raised cap).
    """
    return [
        f"  {'':<10} refused {str(why.get('model')):<42} {why.get('why')}"
        for why in (refused or [])
        if isinstance(why, dict)
    ]


def declared_min_ctx(cfg: dict[str, Any]) -> dict[str, dict[str, int]]:
    """role -> {model -> min_ctx} exactly as the candidate rows declare it (absent is absent, never inferred).

    Moved here 2026-11-10 with `declared_window`: both are READERS OF THE SAME DECLARATION (a role's requirement,
    an id's grant), the memory arithmetic that consumes this one lives in `residency` next door, and the resolver
    was 444 bytes from the deep-review cap (T-221/BUG-746: split, never a raised cap).
    """
    out: dict[str, dict[str, int]] = {}
    for cand in cfg["candidates"]:
        for role, ctx in (cand.get("min_ctx") or {}).items():
            out.setdefault(str(role), {})[str(cand["model"])] = int(ctx)
    return out


def gates(cfg: dict[str, Any], report: dict[str, Any] | None = None) -> dict[str, dict[str, dict[str, Any]]]:
    """Latest verdict per (GATE, model) - the gate's own artifact, never a re-derivation.

    BUG-1063 limb 1: this used to key on MODEL alone, so with two gates in one artifact a `plan_quality`
    PASS could satisfy the `review` role's `r5_review` gate. A row's gate identity is now its own
    `gate:` field, or - for rows written before that field existed - the receipt's DECLARED
    `row_gate_default` (a declaration, never an inference from a filename).
    """
    out: dict[str, dict[str, dict[str, Any]]] = {}
    for gate_id, spec in (cfg.get("gates") or {}).items():
        path = ROOT / str(spec.get("receipt") or "")
        default = str(spec.get("row_gate_default") or gate_id)
        if not path.is_file():
            out.setdefault(str(gate_id), {})
            continue
        latest = out.setdefault(str(gate_id), {})
        for line in path.read_text(encoding="utf-8").splitlines():
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                if report is not None:
                    report["malformed_rows"] = report.get("malformed_rows", 0) + 1
                continue
            if str(row.get("gate") or default) != str(gate_id):
                continue  # a row that RESOLVES to another gate cannot resolve this one
            model = str(row.get("model") or "")
            if model and (
                model not in latest or str(row.get("ts", "")) >= str(latest[model].get("ts", ""))
            ):
                latest[model] = row
    return out


#: THE RULER'S ELIGIBILITY (D-3525; owner word 2026-11-16 "I approve your recommendation (A)").
#:
#: AN RC MAY MEASURE, NEVER QUALIFY. MEASURED 2026-11-16 (BUG-1520): ONE weight-set, two engines, one night - 0/24
#: abstentions and 1/24 false approves under 0.7.3, 3/24 and 2/24 under 0.8.0rc1, reproduced byte-identically on a
#: second registered draw. So the engine moves the verdict, which makes a release candidate a MOVING INSTRUMENT: it
#: is the thing that changes between the measurement and the decision. Evidence taken on one may inform a decision;
#: it may never be the evidence a seat QUALIFIES on.
#:
#: WHY THIS LIVES HERE AND NOT IN THE CALIBRATOR. It is a READING (may this row be counted toward a qualification),
#: which is this module's whole contract; the calibrator assigns seats and is already over the 100,000-char deep
#: review cap, so every line added there costs a diff-scope verdict. It is also PURE and takes `cfg` by argument, so
#: the controls below can drive it with no file, no engine and no model (C12/C21).
#:
#: WHAT IT IS NOT. It does not empty a seat. A seat whose gate rests on an RC stays FILLED and reads PROVISIONAL with
#: its ruler named (the rejected option C emptied the seat on every RC bump, which manufactures the outage the rule
#: exists to prevent).
def engine_class(version: str | None, cfg: dict[str, Any] | None = None) -> str:
    """`final`, `prerelease`, `dev`, `unclassified`, or `UNREADABLE` - a ruler's class, from its own version string.

    THE GRAMMAR IS DECLARED, NOT REMEMBERED (`config/hardware_profile.yaml#qualification.class_marks`). The version
    is split at the first character that is neither a digit nor '.', and the TAIL is matched by PREFIX against the
    declared marks, in the declared order (so 'rc1' and 'rc.1' both read as rc, and 'dev3' reads as dev before it
    reads as anything else). NO TAIL means a release; a tail matching NO mark is `unclassified`, which is NOT final -
    a ruler this module cannot classify is not a ruler it will qualify on (C16: fail closed, never assume).
    """
    text = str(version or "").strip()
    if not text:
        return "UNREADABLE"
    match = re.match(r"^(\d+(?:\.\d+)*)(.*)$", text)
    if not match:
        return "UNREADABLE"
    tail = match.group(2).strip().lower().lstrip(".-_+")
    if not tail:
        return "final"
    marks = ((cfg or {}).get("qualification") or {}).get("class_marks") or {}
    if not isinstance(marks, dict) or not marks:
        raise RuntimeError(
            "calib_reading: config declares no qualification.class_marks, so no version string can be classified. "
            "A missing grammar is a NAMED problem, never a silent 'final' - the default would qualify every ruler "
            "including the release candidates this rule exists to exclude (D-3525/D-2644)."
        )
    for klass, prefixes in marks.items():  # dict order IS the declared precedence (dev before prerelease)
        for prefix in prefixes or []:
            if tail.startswith(str(prefix).lower()):
                return str(klass)
    return "unclassified"


def adopted_ruler(cfg: dict[str, Any]) -> dict[str, Any]:
    """The harness's ADOPTED instrument, from its ONE home (`config/hardware_profile.yaml#qualification.adopted`).

    RAISES rather than returning a default, in THREE cases, each named: no `qualification` block, no `adopted` mapping
    with a `version`, or an adopted version the declared grammar cannot classify. The third is the important one and
    it is what D-3525 lacked: an adoption nobody can READ is not an adoption, and the alternative - treating an
    unparseable pin as "not eligible" - would demote every seat for a CONFIG typo, silently, which is precisely the
    failure mode that made the previous rule survive an owner challenge. A config that cannot say what its ruler is
    has to stop the resolver, not quietly produce a face that withholds every seat (C16).
    """
    declared = (cfg or {}).get("qualification")
    if not isinstance(declared, dict):
        raise RuntimeError(
            "calib_reading: config declares no qualification block, so no ruler can be known to be the ADOPTED one. "
            "A rule with no adoption admits every ruler - the vacuous pass this guard exists to prevent (D-3526/D-2644)."
        )
    adopted = declared.get("adopted")
    if not isinstance(adopted, dict) or not str(adopted.get("version") or "").strip():
        raise RuntimeError(
            "calib_reading: config declares no qualification.adopted.version - qualification is a claim about the "
            "instrument the harness ADOPTED, and an undeclared instrument qualifies nothing (D-3526). Declare it in "
            "config/hardware_profile.yaml#qualification.adopted, by OWNER act, then re-record the gate."
        )
    klass = engine_class(str(adopted["version"]), cfg)
    if klass in ("UNREADABLE", "unclassified"):
        raise RuntimeError(
            "calib_reading: the ADOPTED ruler " + repr(str(adopted["version"])) + " is " + klass + " under the "
            "declared qualification.class_marks, so this tree cannot say what kind of instrument it adopted. That is "
            "a CONFIG defect, not a seat verdict: teach class_marks the mark, or fix the version string (D-3526)."
        )
    return adopted


def qualifies(version: str | None, cfg: dict[str, Any], gate_id: str = "") -> tuple[bool, str]:
    """May a verdict measured under `version` confer a QUALIFICATION? `(allowed, why)` - pure, never a default.

    THE RULE IS TWO CONJUNCTS (D-3526, correcting D-3525's `qualifying_classes: [final]`):

      (a) LEGITIMACY - the verdict's ruler is the ADOPTED ruler. An instrument becomes this harness's by an owner act
          recorded in config, never by being installed; a verdict measured under a different build is evidence about
          THAT build. This is why the version's semver class is an ANNOTATION here and not a gate: the class answers
          upstream's question ("how confident is the vendor"), not ours ("is this the instrument we adopted"), and
          conflating the two put every seat on an RC-only machine at PROVISIONAL permanently - silently, because a
          face that withholds everything looks like a reading.
      (b) CURRENCY  - the verdict's ruler is the LIVE ruler, checked by the caller in `seat_status`.

    (a) alone returns here; (b) needs the live reading, which this pure leaf does not have. `why` is EMPTY on success
    on purpose: it is written into the seat's `gate_ruler` cell, and a non-empty cell means "this ruler could not
    qualify this seat", which is what the claim rail prints as NOT QUALIFYING.
    """
    adopted = adopted_ruler(cfg)
    adopted_version = str(adopted["version"]).strip()
    klass = engine_class(adopted_version, cfg)
    subject = ("the " + gate_id + " verdict") if gate_id else "this verdict"
    measured = str(version or "").strip()
    if not measured:
        return False, (subject + " names NO RULER, so it may MEASURE and may never QUALIFY (C16: a fact that cannot "
                       "be read is not a fact in favour of the seat)")
    if measured != adopted_version:
        return False, (subject + " was measured under " + measured + ", and the ADOPTED ruler is " + adopted_version +
                       " (" + klass + "). A qualification is a claim about the instrument that produced it, so a "
                       "verdict from a different build cannot confer one (D-3526). If " + measured + " is the new "
                       "instrument: declare it at config/hardware_profile.yaml#qualification.adopted - an OWNER act - "
                       "then re-record the gate. Do NOT widen this rule to make the face green.")
    return True, ""


def seat_status(gate_passed: bool | None, gate_engine: str | None, n_readings: int, min_readings: int,
                cfg: dict[str, Any], gate_id: str = "") -> tuple[str, str]:
    """The seat's status and the reason for it: `(status, ruler_reason)`. PURE; the ONE place D-3526 is applied.

    WHY IT IS A FUNCTION AND NOT A TERNARY IN THE RESOLVER. Two reasons, both measured. (a) The ternary was a
    three-way nested expression inside the seat dict, where no control could reach it and where the 100,000-char
    deep-review cap on `scripts/hardware_calibrate.py` makes every line expensive - moving it here makes the
    calibrator's diff SHORTER than it was, which is the remedy that file's own header prescribes ("the remedy is a
    smaller FILE - never a raised cap"). (b) The rule has four outcomes and only two were ever exercised, so it needs
    a control surface that can hit all four without a model, a receipt or an engine.

    THE FOUR OUTCOMES, in the order they are decided: UNDER-SAMPLED (too few readings to speak), QUALIFIED (a gate
    that PASSED under the ADOPTED ruler), PROVISIONAL (everything else - including a gate that PASSED under a ruler
    this harness never adopted, whose fact is recorded and whose qualification is withheld), and the ungated case
    which is PROVISIONAL with no ruler to name.

    CONJUNCT (b) CURRENCY IS A NAMED RESIDUAL, NOT A SILENT OMISSION (T-452). The complete rule is "the verdict's
    ruler is BOTH the adopted one AND the live one", and only (a) is enforced here: evidence from a ruler we no
    longer run should not confer a seat, because that welds a current speed cell to a stale accuracy cell (the
    BUG-1515 false pretence). It is deferred because applying it needs the LIVE engine at this call site, and the
    caller is `scripts/hardware_calibrate.py` - a file over the deep-review cap whose only reviewable scope is a
    DIFF, and four measured attempts showed a diff reviewer cannot judge a cross-file contract change (two
    INSUFFICIENT, two REJECT, each naming the same blind spot). Shipping (a) alone is the owner's correction; (b)
    lands with T-451 (shrink the calibrator under the cap) rather than on the back of a reviewer override.
    """
    if n_readings < min_readings:
        return "UNDER-SAMPLED", ""
    if not gate_id:
        return "PROVISIONAL", ""      # an ungated role has no ruler, and D-3189 limb (c) names that absence
    if gate_passed is not True:
        return "PROVISIONAL", ""      # the gate did not pass: the reason is the gate's, not the ruler's
    allowed, why = qualifies(gate_engine, cfg, gate_id)
    return ("QUALIFIED" if allowed else "PROVISIONAL"), why


def predict_decode(
    hardware: dict[str, Any],
    cfg: dict[str, Any],
    nbytes: int,
    fraction: float,
    bandwidth: float | None,
) -> dict[str, float] | None:
    """Roofline: bandwidth / bytes-read-per-token, times the efficiency this device actually reaches."""
    if not bandwidth:
        return None
    traffic = nbytes * fraction
    ceiling = bandwidth * 1e9 / traffic if traffic else 0.0
    return {
        "roofline_tps": round(ceiling, 1),
        "predicted_tps": round(ceiling * float(cfg["predict"]["decode_efficiency"]), 2),
        "bandwidth_gbs": bandwidth,
    }


def effective_budget(cfg: dict[str, Any], budget_gb: float) -> float:
    """Clamp the planning budget to the owner's EFFECTIVE RESIDENCY CAP (a POLICY ceiling, not a reading).

    The engine's `final_ceiling` is a DYNAMIC reading that MOVES (BUG-1060: 49.2-61.3 GiB in one hour), and the
    owner ruled 2026-10-20 that total model residency — weights plus the engine's in-memory (hot) KV cache — must
    not exceed 54 GiB. A reading above the cap is an over-commit risk, so the budget is `min(reading, cap)`; a
    reading below it is honoured, because a cap is a CEILING, never a target. When the cap is not declared the
    budget passes through unchanged, so a machine without the ruling is not silently clamped to a number it does
    not own.
    """
    cap = (cfg.get("memory") or {}).get("effective_residency_cap_gb")
    if cap is None:
        return float(budget_gb)
    return min(float(budget_gb), float(cap))


def selftest() -> int:
    """Known-answer controls for the CLASS-CONTEXT reading path (T-314), offline and side-effect free.

    Lives here rather than in the resolver because the resolver is 4.5 KB from the R5 deep cap and a control set
    is exactly the kind of growth the split out of it was made for (T-221/BUG-746: split, never a raised cap).

    THE CONTROL THAT MATTERS is `turn_seconds` #3: a model with the BETTER decode and the WORSE turn must lose. It
    is built from two rows whose numbers make the two rankings disagree, because a control where both objectives
    pick the same winner proves nothing about the objective that was changed (BUG-1371's class inside a test).
    """
    checks: list[tuple[str, Any, Any]] = []

    def check(name: str, got: Any, want: Any) -> None:
        checks.append((name, got, want))

    cfg: dict[str, Any] = {
        "record": {
            "prompt_tokens": 2048,
            "max_tokens": 128,
            "fixture": {"id": "echo-v1"},
        },
        "prompt_size_tolerance": 0.15,
        "receipts_min_decode_tokens": 24,
        "min_readings_per_candidate": 1,
    }

    def row(model: str, size: int, prefill: float, decode: float, gen: int = 128) -> dict[str, Any]:
        return {
            "model": model, "prompt_tokens": size, "prefill_tps": prefill, "decode_tps": decode,
            "generation_tokens": gen, "fixture_id": "echo-v1",
        }

    at_2k = row("M", 2095, 400.0, 55.2)
    at_32k = row("M", 32768, 120.0, 33.0)

    # ── the size WORD, resolved from the role's own declaration ──────────────────────────────────────────────
    check("rank_at: min_ctx resolves to the role's declared context",
          rank_prompt_tokens({"rank_at": "min_ctx", "min_ctx": 32768}), 32768)
    check("rank_at: an integer is taken as itself", rank_prompt_tokens({"rank_at": 8192}), 8192)
    check("rank_at: ABSENT means the calibration population (one-way change)",
          rank_prompt_tokens({"min_ctx": 32768}), None)
    for bad, label in (
        ({"rank_at": "context"}, "an unknown word"),
        ({"rank_at": "min_ctx"}, "min_ctx with no min_ctx declared"),
        ({"rank_at": 0}, "a zero size"),
    ):
        try:
            rank_prompt_tokens(bad)
            check("rank_at: " + label + " RAISES (a size that cannot resolve is a fault)", "no raise", "raise")
        except RuntimeError:
            check("rank_at: " + label + " RAISES (a size that cannot resolve is a fault)", "raise", "raise")

    # ── the guard fires in BOTH directions ───────────────────────────────────────────────────────────────────
    kept, dropped = population(cfg, [at_2k, at_32k])
    check("population: the CALIBRATION seat keeps the 2k row", len(kept), 1)
    check("population: ... and refuses the class-context row (it is another measurement)",
          dropped["other_prompt_size"], 1)
    kept, dropped = population(cfg, [at_2k, at_32k], prompt_tokens=32768)
    check("population: a 32k seat keeps the 32k row", len(kept), 1)
    check("population: ... and refuses the 2k row (the exact defect T-314 names)",
          dropped["other_prompt_size"], 1)

    # ── an empty class population is UNMEASURED plus the ACT, never a zero and never an extrapolation ────────
    empty = reading_at(cfg, [at_2k], 32768, "SomeModel")
    check("reading_at: no class-context row is UNMEASURED", empty["source"], "UNMEASURED")
    check("reading_at: the remedy names the CLASS-CONTEXT act, so it is not a dead end",
          "--tokens 32768" in str(empty["remedy"]), True)
    check("reading_at: the calibration remedy does NOT name a size (nothing changed for existing seats)",
          "--tokens" in unmeasured_remedy(cfg, "SomeModel"), False)
    filled = reading_at(cfg, [at_2k, at_32k], 32768, "M")
    check("reading_at: the class population yields the class rates", (filled["prefill_tps"], filled["decode_tps"]),
          (120.0, 33.0))

    # ── D-3526: THE RULER MUST BE THE ADOPTED ONE — the enforced conjunct, and every fail-closed path ────────────
    # A LOCAL declaration drives the parser (this module reads no config file of its own — `cfg` is always an
    # argument, which is what makes these controls runnable with no disk and no engine). The control that the LIVE
    # declaration is non-empty belongs where the live config is read: hardware_calibrate --selftest.
    qc = {"qualification": {"adopted": {"version": "0.8.0rc1"}, "class_marks": {
        "dev": ["dev"], "prerelease": ["rc", "a", "b", "alpha", "beta", "pre", "preview", "snapshot"]}}}
    #: A SECOND declaration whose adopted ruler is the OTHER engine. It exists to prove the refusal is about WHICH
    #: RULER and not merely about the version string being unknown to the grammar: 0.8.0rc1 is fully classifiable
    #: here (`prerelease`) and is still refused, because being readable is not being adopted.
    qc_moved = {"qualification": {"adopted": {"version": "0.9.0"}, "class_marks": qc["qualification"]["class_marks"]}}
    check("engine_class: a release is FINAL", engine_class("0.7.3", qc), "final")
    check("engine_class: an rc is a PRERELEASE", engine_class("0.8.0rc1", qc), "prerelease")
    check("engine_class: an alpha is a PRERELEASE (prefix match, not an exact tag)", engine_class("0.8.0a1", qc),
          "prerelease")
    check("engine_class: a dev build is DEV, and dev is resolved before prerelease", engine_class("0.8.0.dev3", qc),
          "dev")
    check("engine_class: a tail matching NO mark is UNCLASSIFIED, never assumed final",
          engine_class("0.8.0xyz", qc), "unclassified")
    check("engine_class: no engine at all is UNREADABLE, not a release", engine_class("", qc), "UNREADABLE")
    check("adopted_ruler: the ADOPTED version is READ, not defaulted", str(adopted_ruler(qc).get("version")),
          "0.8.0rc1")
    # (a) LEGITIMACY — the correction in one control: an RC that IS the adopted instrument qualifies.
    check("qualifies: the ADOPTED ruler MAY qualify, release candidate or not (the whole correction of D-3525)",
          qualifies("0.8.0rc1", qc)[0], True)
    check("qualifies: a QUALIFIED verdict names NO ruler reason (this cell is written to the face)",
          qualifies("0.8.0rc1", qc), (True, ""))
    check("qualifies: a DIFFERENT ruler may NOT, and the refusal names BOTH versions, the rule and the remedy",
          qualifies("0.7.3", qc)[0] is False and "0.7.3" in qualifies("0.7.3", qc)[1]
          and "0.8.0rc1" in qualifies("0.7.3", qc)[1] and "D-3526" in qualifies("0.7.3", qc)[1]
          and "qualification.adopted" in qualifies("0.7.3", qc)[1], True)
    check("qualifies: an UNRECORDED ruler may NOT (an unreadable fact is not a fact for the seat)",
          qualifies("", qc)[0], False)
    # THE OUTCOMES OF THE SEAT RULE. A control set that only shows one refusal cannot tell a working rule from one
    # that refuses everything (the same argument as the barred-lineage controls).
    check("seat_status: a gate PASSED under the ADOPTED ruler is QUALIFIED, and names no reason",
          seat_status(True, "0.8.0rc1", 3, 3, qc, "r5_review"), ("QUALIFIED", ""))
    check("seat_status: the SAME string under a DIFFERENT adoption is PROVISIONAL — the refusal is about the ruler",
          seat_status(True, "0.8.0rc1", 3, 3, qc_moved, "r5_review")[0], "PROVISIONAL")
    check("seat_status: a FAILED gate is PROVISIONAL with NO ruler claim (the gate's reason, not the ruler's)",
          seat_status(False, "0.8.0rc1", 3, 3, qc, "r5_review"), ("PROVISIONAL", ""))
    check("seat_status: too few readings is UNDER-SAMPLED whatever the ruler says",
          seat_status(True, "0.8.0rc1", 1, 3, qc, "r5_review")[0], "UNDER-SAMPLED")
    check("seat_status: an ungated role is PROVISIONAL and names no ruler",
          seat_status(None, "", 3, 3, qc, ""), ("PROVISIONAL", ""))
    check("seat_status: a PASS with NO recorded engine is PROVISIONAL (an unreadable ruler never qualifies)",
          seat_status(True, "", 3, 3, qc, "r5_review")[0], "PROVISIONAL")

    for label, broken in (("no qualification block", {}),
                          ("a block with no adopted ruler", {"qualification": {"class_marks": {"dev": ["dev"]}}}),
                          ("an adopted version the grammar cannot classify",
                           {"qualification": {"adopted": {"version": "0.8.0xyz"},
                                              "class_marks": {"dev": ["dev"]}}})):
        try:
            qualifies("0.8.0rc1", broken)
            got = "no raise"
        except RuntimeError:
            got = "raise"
        check("qualifies: " + label + " RAISES rather than admitting every ruler", got, "raise")

    # ── THE CONTROL THAT MATTERS: the better DECODE has the worse TURN ──────────────────────────────────────
    fast_decode = row("A", 32768, 400.0, 20.0)   # 81.9 s prefill + 6.4 s decode
    slow_decode = row("B", 32768, 40.0, 60.0)    # 819.2 s prefill + 2.1 s decode
    turn_a = turn_seconds(cfg, fast_decode, 32768)
    turn_b = turn_seconds(cfg, slow_decode, 32768)
    check("turn_seconds: the WORSE decoder wins the TURN (prefill is the bill, D-3277 c4)",
          (turn_a is not None and turn_b is not None and turn_a < turn_b), True)
    check("turn_seconds: ... while a decode ranking would have seated the other model",
          float(slow_decode["decode_tps"]) > float(fast_decode["decode_tps"]), True)
    check("turn_seconds: both legs are IN the arithmetic, not just the prompt",
          round(float(turn_b or 0), 3), round(32768 / 40.0 + 128 / 60.0, 3))
    check("turn_seconds: half a rate is None, never a number", turn_seconds(cfg, {"prefill_tps": 100.0}, 32768),
          None)

    # ── the direction is DECLARED, not inferred from a name ──────────────────────────────────────────────────
    check("minimise: a cost objective sorts ASCENDING (smallest wins)", minimise("turn_seconds"), True)
    check("minimise: a rate objective is untouched", minimise("decode_tps"), False)
    check("minimise: the review seat's reciprocal rate stays a rate", minimise("seconds_per_item"), False)

    # ── re-reading a row at a size must not touch the row other roles are reading ────────────────────────────
    original = dict(at_2k)
    re_read = row_at_class(at_2k, filled)
    check("row_at_class: the source row is NOT mutated", at_2k, original)
    check("row_at_class: the copy carries the class rates and names its size",
          (re_read["prefill_tps"], re_read["rank_prompt_tokens"]), (120.0, 32768))
    check("row_at_class: size-independent facts travel unchanged", re_read["model"], "M")

    # ── the WINDOW axis: a role's requirement against the window an id is GRANTED (BUG-1380/BUG-1381) ───────
    declared = declared_window(
        {"model": "W", "served_ctx": {"tokens": 32768, "artifact_ctx": 131072, "measured_at": "T"}}
    )
    check("window: the declaration is read with its artifact and its clock",
          (declared["tokens"], declared["artifact_ctx"], declared["measured_at"]), (32768, 131072, "T"))
    refused = window_refusal(131072, declared, "plan", "W") or {}
    check("window: a granted 32,768 CANNOT take a role requiring 131,072", refused.get("served_ctx"), 32768)
    check("window: ... and the refusal names the artifact, so a grant is never read as a capability",
          "GRANT, not a capability" in str(refused.get("why")), True)
    check("window: the SAME id MAY take a role requiring 32,768 (the boundary is inclusive)",
          window_refusal(32768, declared, "brain", "W"), None)
    check("window: a declared-absent window is refused with its reason, never as a zero",
          str((window_refusal(8192, {"tokens": None}, "classify", "W") or {}).get("why")),
          "the register declares NO served window for this id, so it cannot serve a role at all")
    for bad_decl, label in (
        ({"model": "W"}, "no served_ctx at all"),
        ({"model": "W", "served_ctx": {"tokens": 0}}, "a zero window"),
        ({"model": "W", "served_ctx": {"tokens": "32k"}}, "a string window"),
    ):
        try:
            declared_window(bad_decl)
            check("window: " + label + " RAISES (an unreadable declaration is a fault)", "no raise", "raise")
        except RuntimeError:
            check("window: " + label + " RAISES (an unreadable declaration is a fault)", "raise", "raise")
    try:
        window_refusal(None, declared, "ghost", "W")
        check("window: a role with no min_ctx RAISES (not testable, never assumed)", "no raise", "raise")
    except RuntimeError:
        check("window: a role with no min_ctx RAISES (not testable, never assumed)", "raise", "raise")

    bad = 0
    for name, got, want in checks:
        if got != want:
            bad += 1
            print(f"FAIL  {name}: got {got!r}, want {want!r}")
    print(f"calib_reading selftest: {len(checks) - bad}/{len(checks)} control(s) pass")
    return 0 if bad == 0 else 1
