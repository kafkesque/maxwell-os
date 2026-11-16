#!/usr/bin/env python3
"""hardware_calibrate.py — the personal-calibration resolver (D-3178).

THE PROBLEM IT SOLVES. Finding the right model for each job on a given machine took this owner a day of
measurements and several wrong turns (governance/SPECULATIVE_DECODING_M1_20261027.md). None of that search was
machine-specific knowledge an installer could not carry. This script is the thing that carries it: on any host it
detects what is actually there, predicts what can run from a MEASURED bandwidth, and assigns roles from
RECEIPTS — never from model cards, download counts or a vendor claim.

THE THREE LAYERS, AND WHY EACH IS REPORTED DIFFERENTLY (D-3036)
    1. DETECT  — deterministic facts. If a fact cannot be read it is reported NOT RECORDED, never guessed.
    2. PREDICT — roofline from a measured streaming-copy bandwidth. Labelled PREDICTED. It may PRUNE a
                 candidate (do not download 15 GB for 2 t/s) but may never assign a role.
    3. VERIFY  — a MEASURED receipt (cold prefill with cached_tokens=0, decode at >= min_decode_tokens tokens)
                 plus, where the role demands it, a PASSING accuracy gate. Receipts are keyed to the hardware
                 fingerprint AND the engine version: a reading from 0.7.3.dev2 is not a reading of 0.7.3rc1.

FAIL-CLOSED. A role with no measured candidate is reported UNCALIBRATED. It is never filled with a prediction, a
bigger-looking model, or the incumbent "because it was there before" — that is how an assignment becomes folklore.

C12: every value (paths, thresholds, objectives, probe sizes) comes from config/hardware_profile.yaml. This file
names no host, port, threshold, role or model.

Usage:
    python3 scripts/hardware_calibrate.py                     # detect + predict + assign (takes ONE ceiling reading)
    python3 scripts/hardware_calibrate.py --json              # machine-readable
    python3 scripts/hardware_calibrate.py --check             # re-derive from EXISTING receipts, write NOTHING
    python3 scripts/hardware_calibrate.py --write             # emit config/model_roles.yaml
    python3 scripts/hardware_calibrate.py --bandwidth         # re-measure streaming bandwidth
    python3 scripts/hardware_calibrate.py --selftest          # offline known-answer controls

Exit: 0 all roles resolved | 2 at least one role UNCALIBRATED (unmeasured, by design) | 1 the probe itself failed
      (--check reports THE SAME tri-state over a replayed budget; it adds no codes of its own)

NOT READ-ONLY, AND SAID SO (MEASURED 2026-11-03). This block used to call the bare run "read only". It is not:
every run takes a ceiling reading, which sleeps the declared gap and APPENDS a row to the receipt. That is correct
for a MEASURING act and wrong for a RAIL, so `--check` exists as the side-effect-free face (BUG-1148) and the
sentence above is corrected rather than left as a comfortable falsehood (D-3273: a verdict may not claim more than
its instrument measures - including about itself).
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:  # the repo idiom: runnable AND importable (C21)
    sys.path.insert(0, str(ROOT))

# D-401/I1 + BUG-530: write_guard.write_document is the ONLY legal whole-document writer, so the face is written
# through it and no local atomic helper exists (a second atomic writer is a second home, D-3034/C19). The full
# reasoning sits at the ONE call site, below.
sys.path.insert(
    0, str(ROOT / "scripts")
)  # same shape as scripts/bug_status.py: runnable AND as a subprocess
from lib import calib_reading, write_guard  # noqa: E402

# THE READING LAYER (BUG-1144 limb b): what a receipt may be COUNTED AS and what a memory figure may be
# PLANNED ON now have ONE home in scripts/lib/calib_reading.py, so this file is the RESOLVER only and stays
# inside RAIL 6's 100,000-char deep-review cap with room for the edits queued behind it. The seam is a leaf:
# calib_reading imports nothing from here, so there is no cycle (C21).
from lib.calib_reading import (  # noqa: E402
    _append_jsonl,
    _planning_basis,
    _planning_stats,
    _pool,
    ceiling_reading,
    ceiling_text,
    declared_min_ctx,
    declared_window,
    effective_budget,
    gates,
    minimise,
    parse_size_gb,
    planning_text,
    population,
    predict_decode,
    qualifies,
    rank_prompt_tokens,
    reading_at,
    receipts,
    refusal_lines,
    replay_budget,
    row_at_class,
    seat_status,
    turn_seconds,
    unmeasured_remedy,
    window_refusal,
)

CFG_PATH = ROOT / "config" / "hardware_profile.yaml"
OK, UNCALIBRATED, FATAL = 0, 2, 1


def _cfg() -> dict[str, Any]:
    """Load the calibration declaration (C12: this file holds no value of its own)."""
    import yaml  # noqa: PLC0415

    if not CFG_PATH.is_file():
        raise SystemExit("hardware_calibrate: missing " + str(CFG_PATH))
    doc = yaml.safe_load(CFG_PATH.read_text(encoding="utf-8"))
    if not isinstance(doc, dict):
        raise SystemExit("hardware_calibrate: config does not parse to a mapping")
    return doc


def _sysctl(key: str) -> str | None:
    """Read one sysctl key, or None when the platform does not have it (never a guess)."""
    try:
        out = subprocess.run(
            ["sysctl", "-n", key], capture_output=True, text=True, timeout=10, check=False
        )
        value = out.stdout.strip()
        return value or None
    except (OSError, subprocess.SubprocessError):
        return None


def detect(cfg: dict[str, Any]) -> dict[str, Any]:
    """Layer 1: deterministic hardware and engine facts (D-3034: every value resolves or is NOT RECORDED)."""
    keys = cfg["detect"]["sysctl_keys"]
    paths = cfg["detect"]["paths"]
    ram_bytes = _sysctl(keys["ram_bytes"])
    wired = _sysctl(keys["wired_limit_mb"])
    bf16 = _sysctl(keys["bf16_native"])
    plist = Path(str(paths["app_plist"]))
    version = None
    if plist.is_file():
        try:
            out = subprocess.run(
                [
                    "/usr/libexec/PlistBuddy",
                    "-c",
                    "Print :" + str(paths["app_version_key"]),
                    str(plist),
                ],
                capture_output=True,
                text=True,
                timeout=10,
                check=False,
            )
            version = out.stdout.strip() or None
        except (OSError, subprocess.SubprocessError):
            version = None
    return {
        "chip": _sysctl(keys["chip"]) or "NOT RECORDED",
        "ram_gb": round(int(ram_bytes) / 2**30, 1) if ram_bytes else None,
        "perf_cores": _sysctl(keys["perf_cores"]) or "NOT RECORDED",
        "wired_limit_gb": round(int(wired) / 1024, 1) if wired else None,
        # MEASURED capability, not a spec-sheet claim: this is WHY the MTP head's bf16 scales cost this chip
        # (PR 990's own warning) and why oMLX 0.7.3rc1 ships float16 activations for M1/M2.
        "bf16_native": (bf16 == "1") if bf16 is not None else "NOT RECORDED",
        "os": platform.platform(),
        "engine_version": version or "NOT RECORDED",
        "disk_free_gb": round(_disk_free_gb(ROOT), 1),
    }


def _disk_free_gb(path: Path) -> float:
    """Free bytes on the volume holding `path`, in GiB."""
    stat = os.statvfs(str(path))
    return (stat.f_bavail * stat.f_frsize) / 2**30


def measured_text(reading: dict[str, Any], weights_gb: float, portfolio_n: int = 0) -> str:
    """MEASURED resident beside the WEIGHTS-ONLY sum: two different quantities, printed as two (D-3109).

    They are also quantities over different OBJECTS unless the whole portfolio happens to be resident, so the
    loaded count is printed against the portfolio size: MEASURED 2026-10-27 the engine held 19.9 GiB with 2 of
    the portfolio's 6 models loaded while the sum read 43.7 GiB, and a bare difference of "23.8 GiB below"
    would have described a subset as if it were the set."""
    resident = reading.get("resident_gb")
    if resident is None:
        return "NOT READ (engine unreachable: the weights-only sum below is unverified against real residency)"
    loaded = reading.get("loaded") or []
    size = (
        f"{len(loaded)}/{portfolio_n} of the assigned portfolio's model(s) are loaded"
        if portfolio_n
        else f"{len(loaded)} model(s) are loaded"
    )
    return (
        f"{resident} GiB resident at {reading.get('at')} — {size}; the engine figure includes KV, "
        f"activations and any unassigned resident, while the {weights_gb} GiB sum counts WEIGHTS only"
    )


def measure_bandwidth(cfg: dict[str, Any]) -> float | None:
    """Layer 2 input: streaming-copy bandwidth in GB/s, measured with MLX on this device.

    Decode on this class of hardware is WEIGHT-READ bound (MEASURED: decode is flat from 157 to 1850 tokens of
    context), so the traffic a copy pays is the traffic a decode step pays. Returns None when MLX is absent —
    the caller then reports PREDICTED values as unavailable rather than inventing a number."""
    probe = cfg["predict"]["bandwidth_probe"]
    try:
        import mlx.core as mx  # noqa: PLC0415
    except ImportError:
        return None
    n = int(float(probe["buffer_gb"]) * 2**30 / 4)  # float32 elements
    src = mx.ones((n,), dtype=mx.float32)
    mx.eval(src)
    samples: list[float] = []
    for _ in range(int(probe["repeats"])):
        started = time.perf_counter()
        # MEASURED TRAP (2026-10-27): `mx.array(src)` does NOT materialise a copy, so the first version of this
        # probe reported 5,149,844 GB/s — an impossible number that would have predicted 4,167,923 t/s. An
        # elementwise op over the whole buffer is real traffic and is forced to complete by mx.eval.
        dst = src + 1.0
        mx.eval(dst)
        elapsed = time.perf_counter() - started
        if elapsed > 0:
            samples.append((2 * n * 4) / elapsed / 1e9)  # GB moved (read+write) per second
    if not samples:
        return None
    value = round(statistics.median(samples), 1)
    if value > float(probe["max_plausible_gbs"]):
        print(
            f"  bandwidth probe REFUSED: {value} GB/s exceeds the declared plausible ceiling "
            f"({probe['max_plausible_gbs']}) — a broken probe, not a fast machine",
            file=sys.stderr,
        )
        return None
    return value


def model_bytes(models_root: Path, name: str) -> int | None:
    """Real on-disk weight bytes for a served model, following symlinks (D-3034).

    MEASURED 2026-10-31 (BUG-1143 limb c): a served name may be published from a NAMESPACED directory
    (`~/.omlx/models/Jundot/Qwen3.6-35B-A3B-oQ4e-mtp`), so `models_root/name` does not exist and four receipt
    rows carried `bytes: null`. A null byte count silently removes the model from every bytes-per-rate
    comparison — the 6.46 GiB it saves cannot be stated — so one level of namespacing is searched before the
    reading is declared absent.
    """
    path = models_root / name
    if not path.exists():
        nested = sorted(models_root.glob("*/" + name))
        path = nested[0] if nested else path
    if not path.exists():
        return None
    return weight_bytes(path)


def weight_bytes(path: Path) -> int | None:
    """The weight files in ONE directory, symlinks followed. Absent or empty is None, never 0."""
    if not path.exists():
        return None
    total = 0
    for item in sorted(path.glob("*.safetensors")):
        try:
            total += item.stat().st_size  # stat() follows the symlink
        except OSError:
            return None
    return total or None


def engine_model_paths(cfg: dict[str, Any]) -> dict[str, str]:
    """id -> the directory THE ENGINE says that id's bytes live in.

    MEASURED 2026-10-27: a model the engine discovered from the hub cache (`lmstudio-community--<name>`) has NO
    entry under `detect.paths.models_root`, so `model_bytes` returned None and a declared candidate would have
    been ranked with an unknown footprint. The serving directory is not the only witness of where bytes are —
    the engine's own `model_path` is — and a register that cannot size a candidate it declares has a blind spot
    exactly where a new candidate enters. Only consulted when a candidate's farm entry is absent (so the common
    path never pays a request), and an unreachable engine returns {} rather than inventing a path.
    """
    try:
        return {
            str(m.get("id")): str(m.get("model_path") or "")
            for m in (_pool(cfg).get("models") or [])
        }
    except Exception:  # noqa: BLE001 - the caller reports 'size unknown' rather than guessing
        return {}


def resolve(
    cfg: dict[str, Any],
    hardware: dict[str, Any],
    budget_gb: float,
    bandwidth: float | None,
    rows: list[dict[str, Any]],
    gate_rows: dict[str, dict[str, dict[str, Any]]],
    allow_predicted: bool,
) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]]]:
    """Assign each role from MEASURED receipts; report UNCALIBRATED where nothing measured qualifies."""
    # A raw budget passed by a caller is clamped to the owner's effective residency cap before any fit/rank
    # decision, so a reading (or a stale literal) above 54 GiB can never seat more than the owner permits.
    budget_gb = effective_budget(cfg, budget_gb)
    models_root = Path(os.path.expanduser(str(cfg["detect"]["paths"]["models_root"])))
    usable_gb = usable_gb_for(cfg, budget_gb)
    by_model: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        by_model.setdefault(str(row.get("model")), []).append(row)

    # BUG-1116: the R5 generator's LINEAGE (architectural ancestry, NOT brand) is a first-class resolver input.
    # It is resolved from the candidate register (the generator's own row declares its lineage) so the bar source
    # is ONE declaration, never a duplicated literal (D-3034). `family` is BRAND (who merged/published it);
    # `lineage` is ANCESTRY (which pre-trained family it derives from — Ornith is brand 'ornith' but lineage
    # 'qwen' because its architecture is qwen3_5_moe). A declared generator that resolves to no candidate lineage
    # is a bar source with no referent and must fail closed (C16), not silently drop the bar.
    gen_model = str((cfg.get("generator") or {}).get("model") or "")
    gen_lineage: str | None = None
    if gen_model:
        for c in cfg["candidates"]:
            if str(c.get("model")) == gen_model:
                gen_lineage = str(c.get("lineage") or "")
                break
        if gen_lineage is None:
            raise RuntimeError(
                "generator " + gen_model + " is declared but resolves to no candidate lineage "
                "— a bar source with no referent (D-3034)"
            )

    #: T-314 (D-3277 clause 4): the sizes roles rank at, resolved ONCE from their OWN declarations (`rank_at`),
    #: never from a literal here (C12). Empty for a tree whose roles all rank at the calibration fixture's size,
    #: so this whole path is inert until a role asks for it.
    class_sizes = sorted(
        {sz for spec in cfg["roles"].values() if (sz := rank_prompt_tokens(spec)) is not None}
    )
    table: list[dict[str, Any]] = []
    # A candidate the engine discovered from the hub cache has no farm entry; ask the engine for its real path
    # only when that is the case, so the common path stays request-free (engine_model_paths).
    missing = [
        str(c["model"]) for c in cfg["candidates"] if not (models_root / str(c["model"])).exists()
    ]
    served_paths = engine_model_paths(cfg) if missing else {}
    for cand in cfg["candidates"]:
        name = str(cand["model"])
        nbytes = model_bytes(models_root, name)
        bytes_src = "serving dir"
        if nbytes is None and served_paths.get(name):
            nbytes = weight_bytes(Path(served_paths[name]))
            bytes_src = "engine model_path"
        measured = by_model.get(name, [])
        #: BUG-1123 limb (b): ONE fixture, ONE prompt size, and a real sample — the selector lives in the reading
        #: layer because it is WHERE ROWS ARE CHOSEN, and a second selection rule here would be a second home for
        #: the population definition (the defect BUG-1144 limb (b) removed one level up).
        usable, dropped = population(cfg, measured)
        #: T-314 (D-3277 clause 4): the candidate is ALSO read at every size some role ranks at. Same selector,
        #: same tolerance, same floor - only the SIZE axis moves, so a class-context seat is not a second kind of
        #: measurement. An empty population is UNMEASURED plus the act that clears it, never an extrapolation.
        class_reading = {size: reading_at(cfg, measured, size, name) for size in class_sizes}
        # the MEDIAN across readings, with n reported: an MTP model's rate is CONTENT-dependent (acceptance
        # varies with the text), so a single receipt is not a stable claim and max() would flatter it.
        best_decode = (
            round(statistics.median([float(r["decode_tps"]) for r in usable]), 2)
            if usable
            else None
        )
        best_prefill = (
            round(statistics.median([float(r["prefill_tps"]) for r in usable]), 2)
            if usable
            else None
        )
        n_readings = len(usable)
        row: dict[str, Any] = {
            "model": name,
            "family": str(cand.get("family") or ""),
            "lineage": str(cand.get("lineage") or ""),
            "gb": round(nbytes / 2**30, 1) if nbytes else None,
            "fits": bool(nbytes and nbytes / 2**30 <= usable_gb),
            # the candidate's verdict PER GATE: no role may read another role's gate (BUG-1063 limb 1)
            "gates": {
                gid: (rows_for.get(name) or {}).get("pass") for gid, rows_for in gate_rows.items()
            },
            #: D-3525: WHICH RULER MEASURED EACH GATE VERDICT. The engine was DROPPED here until now - `gates` kept
            #: only the boolean - so the resolver could not tell a verdict measured by a RELEASE from one measured by
            #: a RELEASE CANDIDATE, and a `pass` on a draft ruler conferred QUALIFIED (BUG-1515 named the axis; this
            #: is the cell that makes it readable at the point the seat is actually decided). "" = the row records no
            #: engine, which is a RECORDED absence and never a default (C16).
            "gates_engine": {
                gid: str((rows_for.get(name) or {}).get("engine") or "") for gid, rows_for in gate_rows.items()
            },
            "decode_tps": best_decode,
            "prefill_tps": best_prefill,
            "source": "MEASURED" if usable else "UNMEASURED",
            #: what was EXCLUDED, by name, so a reader sees the population and not only a total
            "dropped": dropped,
            #: the same candidate at the class contexts some role ranks at (T-314); empty when none does
            "class_reading": class_reading,
            #: D-3273 clause 3: an UNMEASURED seat prints the act that clears it (a rail whose remedy the
            #: system refuses is a dead end) — the ONE command, with the count it needs.
            "remedy": None if usable else unmeasured_remedy(cfg, name),
            "n_readings": n_readings,
            "roles": list(cand.get("roles") or []),
            "bytes_source": bytes_src,
            "barred": {},
            #: BUG-1381: the window this id is GRANTED, read in ONE place — the eligibility axis no filter tested.
            "window": declared_window(cand),
        }
        # BUG-1116 / D-3176 / D-3168: a candidate that mechanically PASSES r5_review but shares the generator's
        # LINEAGE is BARRED from the review seat. `family` is brand; `lineage` is ancestry. Ornith is brand
        # 'ornith' but lineage 'qwen', so it MUST be barred when the generator is Qwen even though the brands
        # differ. The gate verdict stays `pass` (the receipt is a mechanical fact); the SEAT is barred by policy,
        # and the row renders that as a barred pass, never a bare pass.
        if gen_lineage and row["lineage"] == gen_lineage and row["gates"].get("r5_review") is True:
            row["barred"]["r5_review"] = "BARRED: generator lineage " + gen_lineage
        if nbytes:
            row["prediction"] = predict_decode(
                hardware, cfg, nbytes, float(cand["moe_active_fraction"]), bandwidth
            )
        table.append(row)

    roles: dict[str, dict[str, Any]] = {}
    for role, spec in cfg["roles"].items():
        objective = str(spec["objective"])
        need_gate = spec.get("require_gate")
        #: T-314: the size THIS role's act is measured at, or None for the calibration fixture's size. The row is
        #: re-read from that size's population, so every filter below runs on the reading the seat actually uses -
        #: a second set of filter rules per size would be a second home for eligibility (BUG-1063 limb 1).
        size = rank_prompt_tokens(spec)
        pool = []
        #: BUG-1381: candidates REFUSED on the window axis, NAMED — a pool that filters silently is how four ids
        #: stayed MEASURED QUALIFIED for a 131,072-token role the engine refuses at 32,866 (MEASURED 2026-11-10).
        refused: list[dict[str, Any]] = []
        for base in table:
            row = base if size is None else row_at_class(base, (base.get("class_reading") or {}).get(size) or {})
            if role not in row["roles"]:
                continue  # a candidate may only take a role it DECLARES (checked against the candidate register)
            why = window_refusal(spec.get("min_ctx"), row.get("window"), role, row["model"])
            if why:
                refused.append(why)
                continue  # BUG-1381: a role's min_ctx is a HARD requirement, and nothing tested it before this
            if not row["fits"]:
                continue
            if row["source"] != "MEASURED":
                continue  # fail-closed: a prediction never fills a role
            if need_gate and (row["gates"].get(str(need_gate)) is not True):
                continue
            if need_gate and str(need_gate) in (row.get("barred") or {}):
                continue  # D-3176/D-3168: same lineage as the generator — the gate passed, the SEAT is barred
            if objective == "seconds_per_item":
                # the reviewer's real cost: a cold call is ~75% prefill, so the objective is total seconds
                value = row.get("decode_tps") and row.get("prefill_tps")
                if not value:
                    continue
                pool.append(
                    (row, 1.0 / (1.0 / row["prefill_tps"] * 100 + 1.0 / row["decode_tps"] * 100))
                )
            elif objective == "turn_seconds":
                #: T-314 (D-3277 clause 4): THE BRAIN'S ACT, priced as a COLD turn at the role's own context -
                #: prompt prefill plus the answer's decode. A seat may not be won by the residual: at 32k the
                #: prefill bill is 62.8-611.2 s against 3.2-7.9 s of decode, so a decode ranking awards the seat
                #: to a model whose TURN is ten times longer.
                price = turn_seconds(cfg, row, size)
                if price is None:
                    continue
                pool.append((row, price))
            else:
                key = "prefill_tps" if objective == "prefill_tps" else "decode_tps"
                if row.get(key) is None:
                    continue
                pool.append((row, float(row[key])))
        if pool:
            #: the direction is DECLARED per objective (lib `MINIMISED_OBJECTIVES`), never implied by the sort: a
            #: cost sorts ascending and a rate descending, and a future cost objective cannot invert the seat by
            #: being added without its direction.
            pool.sort(key=lambda pair: pair[1], reverse=not minimise(objective))
            winner, value = pool[0]
            #: D-3526: A PASS ON AN INSTRUMENT THIS HARNESS DID NOT ADOPT IS A MEASUREMENT, NOT A QUALIFICATION. The
            #: rule itself lives in the reading layer (`calib_reading.seat_status`, PURE and controlled) because this
            #: file is over the 100,000-char deep-review cap and its own header prescribes a SMALLER file, never a
            #: raised cap. The gate verdict still SELECTS the seat - emptying it on every engine change manufactures
            #: the outage the rule exists to prevent - but QUALIFIED is conferred only on the ADOPTED ruler, and
            #: `gate_ruler` carries the refusal when it is not. The CURRENCY conjunct (evidence from a ruler we no
            #: longer run) is a NAMED RESIDUAL, T-452, and lands with T-451 rather than as a reviewer override.
            seat_state, gate_ruler = seat_status(
                (winner["gates"].get(str(need_gate)) if need_gate else None),
                ((winner.get("gates_engine") or {}).get(str(need_gate)) if need_gate else ""),
                winner["n_readings"],
                int(cfg["min_readings_per_candidate"]),
                cfg,
                str(need_gate or ""),
            )
            roles[role] = {
                "model": winner["model"],
                "objective": objective,
                #: T-314: a rate carries the SIZE it was taken at (D-3273). Absent = the calibration size, so
                #: existing seats are not re-stated.
                **({"rank_prompt_tokens": size} if size is not None else {}),
                "value": round(value, 3),
                "source": "MEASURED",
                "n_readings": winner["n_readings"],
                "gate": winner["gates"].get(str(need_gate)) if need_gate else None,
                #: D-3525: WHICH RULER that gate cell was measured under, and whether it was allowed to confer a
                #: qualification. Present only for a gated role; an ungated one has no ruler to name.
                **({"gate_ruler": gate_ruler} if need_gate else {}),
                #: BUG-1381: the window the seat was TESTED on, and every candidate it refused on that axis.
                "served_ctx": (winner.get("window") or {}).get("tokens"),
                **({"refused": refused} if refused else {}),
                "status": seat_state,
                #: BUG-1378 instance (b), fixed 2026-11-10: this field was `decided_by` and held a RECEIPT PATH.
                #: No decision id decides a seat — a MEASUREMENT does, against a declared gate — so the key
                #: promised a citation it could never carry while every reader of its NAME (scripts/reconcile.py
                #: counts `decided_by` as a citation) got a value no rail could validate. Absence already means
                #: "no decision rules this" to every reader (D-2644's shape); a field is named for what it HOLDS.
                "evidence": "governance/calibration_receipts.jsonl",
            }
        elif allow_predicted and not minimise(objective):
            # BUG-1063 limb 2: this pool used to filter on `fits` alone, so a model that declares NO role
            # (and a model with no gate row) could be seated by a roofline number - the exact slop the
            # eligibility rule above exists to prevent. A prediction prunes; it never confers eligibility.
            # T-314: and it may never fill a COST objective - a roofline predicts DECODE, which is the residual
            # of a turn, so seating a turn seat with it is the substitution D-3277 clause 4 forbids.
            pred = [
                r
                for r in table
                if r["fits"]
                and r.get("prediction")
                and role in r["roles"]
                and (not need_gate or r["gates"].get(str(need_gate)) is True)
                and (not need_gate or str(need_gate) not in (r.get("barred") or {}))
                # BUG-1381: a roofline prunes on SPEED, so it may never seat a candidate the window refuses.
                and not window_refusal(spec.get("min_ctx"), r.get("window"), role, r["model"])
            ]
            if pred:
                pred.sort(key=lambda r: r["prediction"]["predicted_tps"], reverse=True)
                roles[role] = {
                    "model": pred[0]["model"],
                    "objective": objective,
                    "value": pred[0]["prediction"]["predicted_tps"],
                    "source": "PREDICTED",
                    "gate": pred[0]["gates"].get(str(need_gate)) if need_gate else None,
                    #: BUG-1378 instance (b): a PREDICTION is not a decision either. The value states what the
                    #: evidence IS, including that it is not a reading, so a reader cannot mistake a roofline
                    #: number for a measurement.
                    "evidence": "roofline (NOT a reading)",
                }
            else:
                roles[role] = {
                    "model": None,
                    "source": "UNCALIBRATED",
                    "why": "no candidate fits this budget and none can be predicted; a COST objective is never "
                    "filled by a prediction at all (T-314, D-3277 clause 4)",
                    **({"refused": refused} if refused else {}),
                }
        else:
            #: BUG-1519 (2026-11-15, MEASURED on the owner's own terminal): this sentence used to read "run the
            #: calibration for a candidate before assigning this role" - a DEAD END for any role whose act is
            #: measured at a size other than the calibration fixture's. brain ranks at 26,214 prompt tokens and
            #: `--record` with no `--tokens` measures every model at the declared 2,048, so the owner ran the
            #: named command and the seat stayed UNCALIBRATED - the rail was right and its REMEDY was unreachable
            #: (D-3273 clause 3: the act must be exact, not merely existent). `unmeasured_remedy` already knows
            #: the size; nothing was asking it.
            failing = [r for r in table if role in r["roles"] and r["fits"]]
            pick = (failing[0]["model"] if failing else "<candidate-model>")
            roles[role] = {
                "model": None,
                "source": "UNCALIBRATED",
                "why": "no MEASURED receipt on this hardware+engine clears this role's gate: "
                + unmeasured_remedy(cfg, pick, size),
                **({"refused": refused} if refused else {}),
            }
    return roles, table


def _engine_doc(cfg: dict[str, Any]) -> tuple[dict[str, Any] | None, str]:
    """The engine's OWN settings document, located through the declaration that names it.

    `config/engine.yaml#engine.settings` is the path (MEASURED: ~/.omlx/settings.json). This is the second
    segment of the `kv_headroom_source` pointer, so the pointer never hardcodes a location (C12).
    """
    import yaml  # noqa: PLC0415

    engine_cfg = ROOT / "config" / "engine.yaml"
    if not engine_cfg.is_file():
        return None, f"{engine_cfg.relative_to(ROOT)} is absent"
    engine = (yaml.safe_load(engine_cfg.read_text(encoding="utf-8")) or {}).get("engine") or {}
    raw = engine.get("settings")
    if not raw:
        return None, "config/engine.yaml#engine.settings is not declared"
    path = Path(os.path.expanduser(str(raw)))
    if not path.is_file():
        return None, f"the declared settings document {path} does not exist"
    try:
        return json.loads(path.read_text(encoding="utf-8")), str(path)
    except (OSError, ValueError) as exc:  # C16: log the cause, do not swallow it
        return None, f"{path} is not readable JSON ({exc})"


def kv_reserve(cfg: dict[str, Any]) -> dict[str, Any]:
    """The KV reserve, DERIVED from a declared pointer, or the declared FALLBACK with the reason it was used.

    WHY A POINTER AND NOT A NUMBER (BUG-1055 limb 4, D-3196). This engine PAGES its KV cache — a RAM hot tier
    plus an SSD tier — so the retained working set is a BUDGET, not a per-token slope. MEASURED on
    Qwen3.8-27B-MTP4: 0.14 GiB at 8,236 prompt tokens and 0.29 GiB at 32,813, i.e. a 4x context increase bought
    0.15 GiB. A per-token model would have predicted ~2.0 GiB at 32k and ~8 GiB at 131k; the engine's own
    architecture says otherwise. What must be reserved is therefore the ceiling the engine may hold IN RAM — its
    own declared hot-cache budget — and that budget is a CONFIGURED value the engine's document owns. Sizing it
    from a round number here would be a second, silent source of truth.

    A pointer is only worth what it RESOLVES to (D-3034). Every segment is walked; if any segment is absent the
    result is `kind: FALLBACK` and `why` names the segment that failed, so the report can say which one ran.
    """
    mem = cfg["memory"]
    fallback = round(float(mem.get("kv_headroom_gb") or 0.0), 2)
    pointer = str(mem.get("kv_headroom_source") or "").strip()
    if not pointer:
        return {
            "gb": fallback,
            "kind": "FALLBACK",
            "source": "memory.kv_headroom_gb",
            "why": "no memory.kv_headroom_source pointer is declared",
            "raw": None,
        }
    parts = pointer.split(".")
    if len(parts) < 4:
        return {
            "gb": fallback,
            "kind": "FALLBACK",
            "source": "memory.kv_headroom_gb",
            "why": f"pointer {pointer!r} does not name <file>.<block>.<key...>",
            "raw": None,
        }
    if parts[0] != "engine":
        return {
            "gb": fallback,
            "kind": "FALLBACK",
            "source": "memory.kv_headroom_gb",
            "why": f"pointer {pointer!r} begins at unknown file alias {parts[0]!r}",
            "raw": None,
        }
    doc, where = _engine_doc(cfg)
    if doc is None:
        return {
            "gb": fallback,
            "kind": "FALLBACK",
            "source": "memory.kv_headroom_gb",
            "why": where,
            "raw": None,
        }
    if parts[1] != "settings":
        return {
            "gb": fallback,
            "kind": "FALLBACK",
            "source": "memory.kv_headroom_gb",
            "why": f"pointer {pointer!r} begins inside block {parts[1]!r}, which is not the settings document",
            "raw": None,
        }
    node: Any = doc
    for depth, key in enumerate(parts[2:], start=2):
        if not isinstance(node, dict) or key not in node:
            walked = ".".join(parts[:depth])
            return {
                "gb": fallback,
                "kind": "FALLBACK",
                "source": "memory.kv_headroom_gb",
                "why": f"the pointer stops resolving at {walked!r}: key {key!r} is absent from {where}",
                "raw": None,
            }
        node = node[key]
    gb = parse_size_gb(node)
    if gb is None:
        return {
            "gb": fallback,
            "kind": "FALLBACK",
            "source": "memory.kv_headroom_gb",
            "why": f"{pointer} = {node!r}, which is not a parseable size",
            "raw": node,
        }
    # The RAW token travels beside the GiB figure: `8GB` is the engine's own words, and a reader must be able to
    # see the declared token rather than only this file's unit conversion.
    return {
        "gb": gb,
        "kind": "DERIVED",
        "source": pointer,
        "why": f"read from {where}",
        "raw": node,
    }


def _fraction_from_pointer(
    cfg: dict[str, Any], source_key: str, fallback_key: str
) -> tuple[float, str, Any, str]:
    """Read a FRACTION in (0,1) from a declared `engine.settings.memory.*` pointer, with a named fallback.

    BUG-1118: the engine's eviction thresholds (`soft_threshold`, `hard_threshold`) are FRACTIONS, not sizes, so
    they need their own pointer walker (kv_reserve's walker is size-specific). The same D-3034 discipline applies:
    a pointer is only worth what it RESOLVES to, and a fallback is named so the report can say which one ran.
    """
    mem = cfg["memory"]
    fallback = float(mem.get(fallback_key) or 0.0)
    pointer = str(mem.get(source_key) or "").strip()
    if not pointer:
        return (
            fallback,
            f"memory.{fallback_key}",
            None,
            f"no memory.{source_key} pointer is declared",
        )
    parts = pointer.split(".")
    if parts[0] != "engine" or parts[1] != "settings" or len(parts) < 3:
        return (
            fallback,
            f"memory.{fallback_key}",
            None,
            f"pointer {pointer!r} is not <engine>.<settings>.<key...>",
        )
    doc, where = _engine_doc(cfg)
    if doc is None:
        return fallback, f"memory.{fallback_key}", None, where
    node: Any = doc
    for depth, key in enumerate(parts[2:], start=2):
        if not isinstance(node, dict) or key not in node:
            walked = ".".join(parts[:depth])
            return (
                fallback,
                f"memory.{fallback_key}",
                None,
                f"the pointer stops resolving at {walked!r}: key {key!r} is absent from {where}",
            )
        node = node[key]
    try:
        value = float(node)
    except (TypeError, ValueError):
        return (
            fallback,
            f"memory.{fallback_key}",
            None,
            f"{pointer} = {node!r}, which is not a fraction",
        )
    if not 0.0 < value < 1.0:
        return fallback, f"memory.{fallback_key}", None, f"{pointer} = {value!r}, not in (0, 1)"
    return value, pointer, node, f"read from {where}"


def admission_thresholds(cfg: dict[str, Any], ceiling_gb: float) -> dict[str, Any]:
    """The engine's ADMISSION SOFT TARGET and HARD guard, derived from the ceiling reading and the engine's own
    threshold settings (BUG-1118 UPDATE 2026-10-30 22:36).

    The engine evicts to fit an ADMISSION SOFT TARGET (= ceiling x soft_threshold), NOT the ceiling, and its hard
    guard is ceiling x hard_threshold. The eviction sentence in the residency report is emitted against the soft
    target; the ceiling is never named as the eviction trigger (D-3273). Both fractions travel with their raw
    engine token so a reader sees the declared value, not only this file's arithmetic.
    """
    soft, soft_src, soft_raw, soft_why = _fraction_from_pointer(
        cfg, "admission_soft_threshold_source", "admission_soft_threshold"
    )
    hard, hard_src, hard_raw, hard_why = _fraction_from_pointer(
        cfg, "hard_guard_threshold_source", "hard_guard_threshold"
    )
    return {
        "soft_gb": round(ceiling_gb * soft, 1),
        "hard_gb": round(ceiling_gb * hard, 1),
        "soft": soft,
        "hard": hard,
        "soft_raw": soft_raw,
        "hard_raw": hard_raw,
        "soft_src": soft_src,
        "hard_src": hard_src,
        "soft_why": soft_why,
        "hard_why": hard_why,
    }


def usable_gb_for(
    cfg: dict[str, Any], budget_gb: float, reserve: dict[str, Any] | None = None
) -> float:
    """THE one derivation of the usable budget (C12: no literal 0.8 / 3.0 anywhere else in this file).

    Every printed figure must come through here. Before this existed the report hardcoded `budget_gb * 0.8 - 3.0`
    while the JSON path read the config, so tuning `memory.kv_headroom_gb` moved one figure and not the other —
    a declaration that could not reach the surface it describes (BUG-1062). The reserve is now the RESOLVED one
    (kv_reserve), so a derived budget and a printed budget cannot disagree (BUG-1071).
    """
    mem = cfg["memory"]
    kv = reserve if reserve is not None else kv_reserve(cfg)
    return round(budget_gb * float(mem["max_resident_fraction"]) - float(kv["gb"]), 1)


def kv_measured(cfg: dict[str, Any]) -> dict[str, Any]:
    """What the KV receipt actually measured: CLEAN points only, and the largest measured context.

    A flagged row is EVIDENCE OF A BAD MEASUREMENT, never a data point: the 10.56 GiB row at 32,811 tokens was a
    NEIGHBOUR MODEL's load attributable to nothing but timing (BUG-1070), and computing a mean over it would be
    the slop the flag exists to prevent. Returns {} when the receipt is absent, so the note says NOT RECORDED
    rather than inventing a figure.
    """
    probe = (cfg.get("memory") or {}).get("kv_probe") or {}
    path = ROOT / str(probe.get("receipt") or "governance/kv_working_set.jsonl")
    if not path.is_file():
        return {}
    clean: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if not row.get("flags") and int(row.get("prompt_tokens") or 0) > 0:
            clean.append(row)
    if not clean:
        return {}
    top = max(clean, key=lambda r: int(r["prompt_tokens"]))
    return {
        "n_clean": len(clean),
        "max_tokens": int(top["prompt_tokens"]),
        "kv_gib_at_max": round(float(top.get("kv_bytes") or 0) / 2**30, 2),
        "kib_per_token": (
            round(float(top.get("kv_kib_per_token") or 0), 2)
            if top.get("kv_kib_per_token")
            else None
        ),
        "receipt": str(path.relative_to(ROOT)),
    }


def kv_text(
    reserve: dict[str, Any],
    measured: dict[str, Any],
    highest: int | None,
    at_ceiling: list[str],
    receipt: str,
) -> str:
    """The KV line: a BUDGET that was DERIVED (or a fallback that names its failure) plus what was MEASURED.

    The distinction this line exists to hold: the reserve is the worst case the engine may hold in RAM, and the
    measurement is what it actually retained. Printing only the reserve overstates the working set by ~20x, and
    printing only the measurement understates the budget a weights plan must leave free. Both, each labelled.
    """
    if not measured:
        return (
            f"NOT RECORDED: {receipt} has no clean point, so the retained working set is unmeasured; the "
            f"reserve in force is {reserve['gb']} GiB ({reserve['kind']} from {reserve['source']})"
        )
    head = (
        f"the reserve is {reserve['gb']} GiB — the engine's own hot-cache BUDGET ({reserve['kind']} from "
        f"{reserve['source']}, declared {reserve['raw']!r}), NOT a per-token model: this engine PAGES KV "
        f"(SSD tier), so the retained set is a CAP"
    )
    if reserve["kind"] != "DERIVED":
        head += f" — ⚠ FALLBACK RAN: {reserve['why']}"
    body = (
        f"MEASURED {measured['kv_gib_at_max']} GiB retained at {measured['max_tokens']} tokens over "
        f"{measured['n_clean']} clean point(s) in {measured['receipt']}"
    )
    ctx = (
        f"; highest assigned min_ctx {highest} tokens — {', '.join(at_ceiling) or 'none'}"
        if highest
        else "; no assigned role declares a min_ctx"
    )
    return f"{head}. {body}{ctx}"


def residency(
    roles: dict[str, dict[str, Any]],
    table: list[dict[str, Any]],
    usable_gb: float,
    mem: dict[str, Any] | None = None,
    min_ctx: dict[str, dict[str, int]] | None = None,
    kv: dict[str, Any] | None = None,
    admission_gb: float | None = None,
) -> dict[str, Any]:
    """Can the assigned portfolio be RESIDENT together?

    A per-role winner set that cannot co-reside is a plan that thrashes: every request crosses roles and pays a
    cold load (MEASURED 5.8-7.2 s per load on this host), which is exactly the kind of hidden cost a per-role
    table hides. Reported, never silently accepted.

    The sum is WEIGHTS ONLY, and the note now says so. It is also NOT a working-set claim: the KV term is the
    engine's own hot-cache BUDGET (`memory.kv_headroom_source`, DERIVED by kv_reserve) priced as the worst case it
    may hold in RAM, BESIDE what the receipt MEASURED it actually retained — because this engine pages KV, and a
    per-token model of the reserve would overstate the working set by an order of magnitude (D-3196). The roles at
    the highest declared min_ctx are still named on every report, so an uncovered context cannot be inferred as
    covered from a line that reads as a fit guarantee (BUG-1055 limb 4).
    """
    sizes = {row["model"]: (row["gb"] or 0.0) for row in table}
    needed = sorted({pick["model"] for pick in roles.values() if pick.get("model")})
    total = round(sum(sizes.get(name, 0.0) for name in needed), 1)
    # BUG-1118 / D-3273: TWO thresholds, TWO questions. `usable_gb` is a PREFILL-SAFE planning budget
    # (budget x max_resident_fraction - KV reserve), NOT the engine's eviction trigger. The engine evicts to fit
    # an ADMISSION SOFT TARGET (ceiling x soft_threshold), which is what the caller hands in as `admission_gb`.
    # Asserting eviction from the planning budget — or from the ceiling — is a verdict that claims more than its
    # instrument measures. The eviction sentence is emitted ONLY against `admission_gb`; prefill-safety is a
    # separate, differently-named claim. `admission_gb` falls back to `usable_gb` only when the caller has no
    # ceiling reading to hand (a selftest path); the report never runs that way.
    admission = usable_gb if admission_gb is None else float(admission_gb)
    if total > admission:
        note = (
            f"the assigned WEIGHTS ({total} GiB) exceed the ADMISSION SOFT TARGET ({round(admission, 1)} GiB): "
            f"the engine evicts between roles, so a call that crosses roles pays a cold load"
        )
    elif total > usable_gb:
        note = (
            f"weights ({total} GiB) fit under the ADMISSION SOFT TARGET ({round(admission, 1)} GiB) but exceed "
            f"the PREFILL-SAFE budget ({round(usable_gb, 1)} GiB): prefill at the full declared context is not "
            f"guaranteed — a HEADROOM statement, never an eviction"
        )
    else:
        note = (
            f"weights ({total} GiB) fit under both the ADMISSION SOFT TARGET ({round(admission, 1)} GiB) and "
            f"the PREFILL-SAFE budget ({round(usable_gb, 1)} GiB); KV excluded"
        )
    ctx_by_role = min_ctx or {}
    demanded = [
        (role, ctx_by_role.get(role, {}).get(str(pick.get("model"))))
        for role, pick in roles.items()
        if pick.get("model")
    ]
    demanded = [(role, int(ctx)) for role, ctx in demanded if ctx]
    highest = max((ctx for _, ctx in demanded), default=None)
    kv_note: str | None = None
    if kv is not None:
        reserve = kv["reserve"]
        at_ceiling = sorted(role for role, ctx in demanded if ctx == highest)
        kv_note = kv_text(reserve, kv.get("measured") or {}, highest, at_ceiling, kv["receipt"])
    elif (
        mem is not None and mem.get("kv_headroom_ctx") is None and not mem.get("kv_headroom_source")
    ):
        # THE HONEST BRANCH SURVIVES for a config that declares NEITHER a pointer NOR a basis: a bare null with no
        # pointer is still a declaration with no referent and must say so (D-3189 limb c's shape applied to KV).
        reserve_gb = float(mem.get("kv_headroom_gb") or 0.0)
        at_ceiling = sorted(role for role, ctx in demanded if ctx == highest)
        kv_note = (
            f"NOT MODELLED: KV is a {reserve_gb} GiB flat reserve that declares NEITHER a context basis NOR "
            f"a source pointer (memory.kv_headroom_ctx is null and memory.kv_headroom_source is absent), so "
            f"no role is covered by it; highest declared min_ctx {highest} tokens — "
            f"{', '.join(at_ceiling) or 'none'} (BUG-1055)"
        )
    elif mem is not None and mem.get("kv_headroom_ctx") is not None:
        reserve_gb = float(mem.get("kv_headroom_gb") or 0.0)
        basis = int(mem["kv_headroom_ctx"])
        uncovered = sorted(role for role, ctx in demanded if ctx > basis)
        at_basis = sorted(role for role, ctx in demanded if ctx == basis)
        # THE RESERVE COVERS ONE ROLE, AND THE PORTFOLIO MAY HOLD SEVERAL AT THAT CONTEXT. A single reserve
        # subtracted once while N roles declare the same min_ctx understates the working set by (N-1) reserves,
        # so the count is printed rather than left to be multiplied by a reader who is already reading a
        # weights-only "fits" claim (BUG-1055 limb 4).
        multi = (
            (
                f"; {len(at_basis)} role(s) declare that context ({', '.join(at_basis)}), and the reserve is "
                f"subtracted ONCE, so the working set is {reserve_gb} GiB x {len(at_basis)} = "
                f"{round(reserve_gb * len(at_basis), 1)} GiB if all are warm at once"
            )
            if len(at_basis) > 1
            else ""
        )
        kv_note = (
            f"KV is a {reserve_gb} GiB reserve measured at ctx {basis} (governance/kv_working_set.jsonl); "
            f"highest assigned min_ctx {highest} tokens; over-basis role(s): "
            f"{', '.join(uncovered) or 'none'}{multi}"
        )
    return {
        "models": needed,
        "total_gb": total,
        "usable_gb": round(usable_gb, 1),
        "admission_soft_target_gb": round(admission, 1),
        "co_resident": total <= admission,
        "prefill_safe": total <= usable_gb,
        "note": note,
        "kv_note": kv_note,
    }


def record(
    cfg: dict[str, Any], hardware: dict[str, Any], models: list[str], budget_gb: float,
    engine: str | None = None, prompt_tokens: int | None = None,
) -> list[dict[str, Any]]:
    """Measure each model with the OS's ONE cold-prefill instrument and APPEND a receipt row per reading.

    It shells `scripts/measure_prefill.py` (C21: one instrument, composed) so a receipt carries the server's own
    counters, and it refuses to write a row whose reading is not a sample (generation below the declared floor).

    T-314: `prompt_tokens` overrides the declared size for ONE run - a role ranked at its own context is cleared
    only by a reading AT that context. The row carries the size the instrument ECHOED; the default keeps every
    existing call byte-identical.
    """
    import subprocess as sp  # noqa: PLC0415

    bench = cfg["record"]
    size = int(bench["prompt_tokens"]) if prompt_tokens is None else int(prompt_tokens)
    out_path = ROOT / str(cfg["receipts"])
    written: list[dict[str, Any]] = []
    models_root = Path(os.path.expanduser(str(cfg["detect"]["paths"]["models_root"])))
    for name in models:
        cmd = [
            sys.executable,
            str(ROOT / "scripts" / "measure_prefill.py"),
            "--model",
            name,
            "--tokens",
            str(size),
            "--max-tokens",
            str(bench["max_tokens"]),
            "--json",
        ]
        # T-317: an A/B arm is measured through the SAME instrument, and the instrument resolves which engine
        # answered from config/engine.yaml. Without this the row below would stamp the PRIMARY's name on a
        # reading taken from another runtime (the false stamp this change removes).
        if engine:
            cmd += ["--engine", str(engine)]
        proc = sp.run(
            cmd, capture_output=True, text=True, timeout=int(bench["timeout_s"]), check=False
        )
        if proc.returncode != 0:
            print(
                f"  SKIP {name}: instrument exit {proc.returncode} {proc.stderr.strip()[:120]}",
                file=sys.stderr,
            )
            continue
        measured = json.loads(proc.stdout)
        counters = measured.get("counters") or {}
        requested = int(bench["max_tokens"])
        #: BUG-1143 limb (b): the SAMPLE SIZE is what the model PRODUCED, never what was asked for. This floor
        #: used to compare `max_tokens` against itself, so it could not fire — a 10-token answer was recorded as
        #: a 128-token sample (MEASURED 2026-10-31: Qwen3.6-35B-A3B-6bit emitted 4 and 10 tokens for 64 and 320,
        #: finish_reason=stop, engine log 16:40:33 / 16:40:39). A guard that cannot fire is a declaration with no
        #: referent (D-3034).
        actual = measured.get("completion_tokens")
        decode = counters.get("generation_tokens_per_second")
        floor = int(cfg["receipts_min_decode_tokens"])
        if decode is None or actual is None or int(actual) < floor:
            print(
                f"  SKIP {name}: reading is not a sample (asked {requested}, generated {actual}, floor {floor})",
                file=sys.stderr,
            )
            continue
        if (measured.get("cached_tokens") or 0) > 0:
            print(
                f"  SKIP {name}: cached_tokens>0 — that is a cache rate, not a prefill (BUG-1044)",
                file=sys.stderr,
            )
            continue
        nbytes = model_bytes(models_root, name)
        if not measured.get("engine"):
            # T-317's gate, enforced rather than hoped: "no receipt may be written whose `engine` field cannot
            # name which runtime produced it". A row that cannot name its engine is REFUSED, never stamped with
            # the primary's name by default (D-3273 clause 2: refuse rather than infer).
            print(f"  SKIP {name}: the instrument returned no engine identity - a receipt must name the runtime "
                  f"that answered", file=sys.stderr)
            continue
        row = {
            "schema_version": 1,
            "measured_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "instrument": "scripts/measure_prefill.py",
            "hardware": {
                "chip": hardware["chip"],
                "ram_gb": hardware["ram_gb"],
                "bf16_native": hardware["bf16_native"],
            },
            "engine": measured["engine"],
            "memory_budget_gb": budget_gb,
            "model": name,
            "bytes": nbytes,
            "prompt_tokens": measured.get("prompt_tokens"),
            "prefill_tps": counters.get("prompt_tokens_per_second"),
            "decode_tps": decode,
            "generation_tokens": int(actual),
            "generation_tokens_requested": requested,
            "finish_reason": measured.get("finish_reason"),
            #: T-315: the FIXTURE the rate was taken under. A rate whose prompt is undeclared cannot be compared
            #: with a rate taken under another prompt (BUG-1123 limb b: identity covers the generation config but
            #: not the text), so the fixture travels ON the row rather than in a neighbouring prose note.
            "fixture_id": measured.get("fixture_id"),
            #: BUG-1143 limb (a): the CONDITIONS the reading was taken under, because a rate whose neighbour is
            #: unknown is not a comparable rate. `unverified` is a reportable state, never a silent `single`.
            "conditions": {
                "single_flight": measured.get("single_flight"),
                "concurrency": "single" if measured.get("single_flight") == "acquired" else "unverified",
                "prompt_tokens": measured.get("prompt_tokens"),
                "cached_tokens": measured.get("cached_tokens"),
            },
            "cached_tokens": measured.get("cached_tokens"),
            #: T-317: the SAME two rates computed the SAME way on EVERY engine, so two arms are compared on one
            #: definition rather than on each engine's own meter (measure_prefill.common_rates).
            "counters_common": measured.get("counters_common"),
            "note": "cold prompt (declared nonce), server counters, generated=" + str(actual)
            + " of requested=" + str(requested),
        }
        _append_jsonl(
            out_path, [row]
        )  # C6 via safe_write_jsonl: a receipt that is not durable did not happen
        written.append(row)
        print(
            f"  RECORDED {name}: prefill {row['prefill_tps']} t/s decode {row['decode_tps']} t/s",
            file=sys.stderr,
        )
    return written


def ungated_faults(cfg: dict[str, Any]) -> list[str]:
    """Roles that declare NO gate and record NO acceptance for that absence (D-3189 limb c).

    A bare `require_gate: null` used to be indistinguishable from a deliberate choice: four of six roles
    carried it, so "the best planner" collapsed to "the fastest model that declares plan" (BUG-1055). The
    absence is allowed, but it must be a DECLARATION with a referent - a date and what stands in for the
    gate - and a missing one is reported as a FAULT rather than passing as convention.
    """
    faults: list[str] = []
    for role, spec in cfg["roles"].items():
        if spec.get("require_gate"):
            continue
        accepted = spec.get("ungated_accepted") or {}
        if not (accepted.get("date") and accepted.get("reason")):
            faults.append(str(role))
    return faults


def render(
    cfg: dict[str, Any],
    hardware: dict[str, Any],
    budget_gb: float,
    budget_src: str,
    bandwidth: float | None,
    table: list[dict[str, Any]],
    roles: dict[str, dict[str, Any]],
    ceiling: dict[str, Any] | None = None,
    kv: dict[str, Any] | None = None,
) -> str:
    """Human report: facts, then candidates, then the assignment with its reason."""
    lines = ["HARDWARE (layer 1 — read, not claimed)"]
    for key in (
        "chip",
        "ram_gb",
        "perf_cores",
        "wired_limit_gb",
        "bf16_native",
        "os",
        "engine_version",
        "disk_free_gb",
    ):
        lines.append(f"  {key:<16} {hardware.get(key)}")
    reserve = (kv or {}).get("reserve") or kv_reserve(cfg)
    usable_gb = usable_gb_for(cfg, budget_gb, reserve)
    mem = cfg["memory"]
    admission = admission_thresholds(cfg, float(ceiling["gb"])) if ceiling else None
    lines.append(
        f"  memory budget    {budget_gb} GiB ({budget_src}); prefill-safe budget {usable_gb} GiB "
        f"(= {budget_gb} x {mem['max_resident_fraction']} - {reserve['gb']} GiB KV reserve, "
        f"{reserve['kind'].lower()} from {reserve['source']})"
    )
    # BUG-1060: the ceiling is a READING. Its clock, a second sample and the observed range travel with it, so a
    # figure that moved 12 GiB within an hour cannot be printed as a property. The line is only added when the
    # caller passed a reading — a report that was handed no reading must not invent one.
    if ceiling is not None:
        lines.append(f"  ceiling          {ceiling_text(ceiling)}")
        if admission is not None:
            lines.append(
                f"  admission        soft target {admission['soft_gb']} GiB (ceiling x {admission['soft']}); "
                f"hard guard {admission['hard_gb']} GiB (ceiling x {admission['hard']}) — "
                f"the engine evicts to fit the soft target, not the ceiling ({admission['soft_src']})"
            )
        if ceiling.get("planning") is not None:
            lines.append(f"  planning on      {planning_text(ceiling['planning'])}")
    lines.append("")
    lines.append("CANDIDATES")
    lines.append(
        f"  {'model':<42}{'GB':>7}{'fits':>6}{'gates':>19}{'decode':>9}{'prefill':>9}  source"
    )
    for row in table:
        # ONE COLUMN PER GATE (BUG-1063 limb 1): a single pass/FAIL column hid WHICH gate was applied.
        # BUG-1116: a gate that MECHANICALLY passed but is barred by policy renders as "pass (BARRED: ...)",
        # never a bare pass — a bare pass on a same-lineage row is the slop that hid the generator!=verifier bar.
        gate_parts = []
        for gid, v in sorted(row["gates"].items()):
            if v is True:
                bar = (row.get("barred") or {}).get(gid)
                gate_parts.append(gid + "=" + ("pass (" + bar + ")" if bar else "pass"))
            elif v is False:
                gate_parts.append(gid + "=FAIL")
            else:
                gate_parts.append(gid + "=-")
        gate = " ".join(gate_parts) or "-"
        lines.append(
            f"  {row['model']:<42}{row['gb'] if row['gb'] is not None else '-':>7}"
            f"{('yes' if row['fits'] else 'NO'):>5} {gate:>18}"
            f"{row['decode_tps'] if row['decode_tps'] is not None else '-':>9}"
            f"{row['prefill_tps'] if row['prefill_tps'] is not None else '-':>9}  "
            f"{row['source']} (n={row['n_readings']}) roles={','.join(row['roles']) or 'none'}"
        )
        #: D-3273 clause 3 — an UNMEASURED model that DECLARES a role is a blocked seat, and a blocked seat prints
        #: the act that unblocks it. Printed only for role-bearing rows: an unseated candidate needs no instruction.
        if row.get("remedy") and row.get("roles"):
            lines.append(f"  {'':<42}{'':>7}{'':>6}{'':>19}{row['remedy']}")
        pred = row.get("prediction")
        if pred and row["source"] == "UNMEASURED":
            lines.append(
                f"  {'':<42}{'':>7}{'':>6}{'':>19}{pred['predicted_tps']:>9}{'-':>9}  PREDICTED "
                f"(roofline {pred['roofline_tps']} at {pred['bandwidth_gbs']} GB/s)"
            )
    lines.append("")
    lines.append(f"ROLE ASSIGNMENT (layer 3 — receipts only; bandwidth {bandwidth} GB/s)")
    for role, pick in roles.items():
        if pick.get("model"):
            lines.append(
                f"  {role:<10} {pick['model']:<42} {pick['objective']}={pick['value']} "
                f"[{pick['source']} n={pick.get('n_readings')}] {pick.get('status')} gate={pick['gate']}"
                f" ctx={pick.get('served_ctx')}"
            )
            #: BUG-1381: a refusal is a RESULT — a silently filtered pool reads exactly like an empty one.
            lines.extend(refusal_lines(pick.get("refused")))
        else:
            lines.append(f"  {role:<10} {'UNCALIBRATED':<42} {pick['why']}")
            spec = cfg["roles"].get(role) or {}
            gate = spec.get("require_gate")
            if gate:
                # An uncalibrated GATED role must hand over the exact command that produces its evidence: a
                # fail-closed refusal with no remedy is a dead end disguised as a verdict (D-3100).
                suite = str(((cfg.get("gates") or {}).get(str(gate)) or {}).get("suite") or gate)
                declaring = [str(r["model"]) for r in table if role in r["roles"]]
                lines.append(
                    f"  {'':<10} {'':<42} to produce the evidence ({gate}): python3 "
                    f"tools/model_eval_suite.py --suites {suite} --models "
                    f"{' '.join(declaring) or '<candidate>'}"
                )
    lines.append("")
    faults = ungated_faults(cfg)
    if faults:
        lines.append(
            f"UNGATED    FAULT: role(s) {', '.join(faults)} declare require_gate: null and no "
            f"ungated_accepted {{date, reason}} - an ungated role with no stated substitute is a "
            f"declaration with no referent (D-3189 limb c)"
        )
    else:
        accepted = [r for r, spec in cfg["roles"].items() if not spec.get("require_gate")]
        lines.append(
            f"UNGATED    {len(accepted)} role(s) accepted-not-measured ({', '.join(accepted)}), each "
            f"naming what stands in for the gate (D-3189 limb c)"
        )
    res = residency(
        roles,
        table,
        usable_gb,
        mem,
        declared_min_ctx(cfg),
        kv,
        admission_gb=admission["soft_gb"] if admission else None,
    )
    lines.append(
        f"RESIDENCY  {res['total_gb']} GiB of {res['admission_soft_target_gb']} GiB admission soft target "
        f"— {res['note']}"
    )
    if ceiling is not None:
        # TWO QUANTITIES, TWO LINES (BUG-1060 limb 2): the sum is a WEIGHTS-ONLY arithmetic over the portfolio;
        # the engine figure is everything actually resident. Printing one beside the other is what makes a
        # weights-only "fits" claim falsifiable in the same breath.
        lines.append(f"MEASURED   {measured_text(ceiling, res['total_gb'], len(res['models']))}")
    if res.get("kv_note"):
        lines.append(f"KV         {res['kv_note']}")
    return "\n".join(lines)


def selftest() -> int:
    """Offline known-answer controls: the roofline arithmetic and the fail-closed rule."""
    cfg = _cfg()
    hardware = {"chip": "selftest"}
    pred = predict_decode(hardware, cfg, int(15.4e9), 1.0, 400.0)
    assert pred is not None
    expected = round(400.0 * 1e9 / 15.4e9, 1)
    assert pred["roofline_tps"] == expected, (
        f"roofline must be bandwidth/bytes: {pred} != {expected}"
    )
    want = expected * float(cfg["predict"]["decode_efficiency"])
    assert abs(pred["predicted_tps"] - want) < 0.05, (
        f"efficiency must be applied to the ceiling: {pred} vs {want}"
    )
    # fail-closed: with no receipts at all, EVERY role must be UNCALIBRATED
    roles, _ = resolve(cfg, hardware, 55.0, 400.0, [], {}, allow_predicted=False)
    assert all(r.get("model") is None for r in roles.values()), "no receipt must mean no assignment"
    # CONTROL (D-3189 limb c): a bare null gate with no recorded acceptance is a FAULT; a declared
    # acceptance clears it. Both directions, because a control that cannot fire proves nothing.
    bare = {"roles": {"x": {"objective": "decode_tps", "require_gate": None, "min_ctx": 1}}}
    assert ungated_faults(bare) == ["x"], "a role with no gate and no acceptance must be reported"
    accepted = {
        "roles": {
            "x": {"require_gate": None, "ungated_accepted": {"date": "2026-10-27", "reason": "r"}}
        }
    }
    assert ungated_faults(accepted) == [], "a declared acceptance must clear the fault"
    # CONTROL (BUG-1063 limb 1): a row belonging to ONE gate never resolves ANOTHER gate, whichever way
    # the receipt is declared - the row carries its gate, and rows without the field fall back to the
    # receipt's DECLARED identity, never to a guess from the filename.
    with tempfile.TemporaryDirectory() as tmp:
        receipt = Path(tmp) / "rows.jsonl"
        receipt.write_text(
            json.dumps(
                {"model": "m", "gate": "plan_quality", "pass": True, "ts": "2026-10-27T00:00:00"}
            )
            + "\n",
            encoding="utf-8",
        )
        as_r5 = {"gates": {"r5_review": {"receipt": str(receipt), "row_gate_default": "r5_review"}}}
        as_pq = {
            "gates": {"plan_quality": {"receipt": str(receipt), "row_gate_default": "plan_quality"}}
        }
        assert gates(as_r5).get("r5_review") == {}, (
            "a plan_quality row satisfied the r5_review gate"
        )
        assert gates(as_pq).get("plan_quality", {}).get("m", {}).get("pass") is True, (
            "a plan_quality row must resolve its OWN gate"
        )
        legacy = Path(tmp) / "legacy.jsonl"
        legacy.write_text(json.dumps({"model": "m", "pass": True}) + "\n", encoding="utf-8")
        as_legacy = {
            "gates": {"r5_review": {"receipt": str(legacy), "row_gate_default": "r5_review"}}
        }
        assert gates(as_legacy)["r5_review"]["m"]["pass"] is True, (
            "a row written before gate identity existed must resolve via the DECLARED default"
        )
    # CONTROL (BUG-1063 limb 2): a prediction prunes, it never confers ELIGIBILITY - with every candidate
    # declaring no role, the predicted pool must stay empty instead of seating a roleless model.
    roleless = {
        "roles": cfg["roles"],
        "candidates": [dict(c, roles=[]) for c in cfg["candidates"]],
        "memory": cfg["memory"],
        "detect": cfg["detect"],
        "predict": cfg["predict"],
        "receipts_min_decode_tokens": cfg["receipts_min_decode_tokens"],
        "min_readings_per_candidate": cfg["min_readings_per_candidate"],
    }
    roles_p, _ = resolve(roleless, hardware, 55.0, 400.0, [], {}, allow_predicted=True)
    assert all(r.get("model") is None for r in roles_p.values()), (
        "a model that declares NO role must never be seated by a roofline prediction"
    )
    # CONTROL (BUG-1116): a candidate that PASSES r5_review but shares the generator's LINEAGE is BARRED from the
    # review seat (D-3176/D-3168: generator != verifier ACROSS LINEAGES). The receipt keeps `pass`; the resolver
    # renders the seat BARRED and never seats a same-lineage reviewer. A bare pass on a Qwen/Ornith row is the slop
    # this control catches. The generator lineage is resolved FROM THE REGISTER, so the control declares a generator
    # and synthetic gate passes, not a duplicated lineage literal.
    fam_cfg = {**cfg, "generator": {"model": "Qwen3-Coder-30B-A3B-Instruct-MLX-4bit"}}
    # The brand!=lineage probe: a candidate published under a DIFFERENT brand but on the generator's architecture
    # must still be barred, because the bar keys on LINEAGE (ancestry), not brand (D-3176/D-3168). The Ornith rows
    # that carried brand 'ornith'/lineage 'qwen' were retired (D-3268), so no surviving candidate exercises this;
    # the probe synthesises one whose lineage is READ from the register (one home, never a duplicated literal) and
    # whose brand is an invented literal that does NOT contain the lineage string.
    gen_row = next(
        c
        for c in cfg["candidates"]
        if str(c.get("model")) == "Qwen3-Coder-30B-A3B-Instruct-MLX-4bit"
    )
    brand_probe = {
        "model": "ornith-stand-in",
        "family": "ornith",
        "lineage": str(gen_row.get("lineage") or ""),
        "kind": "moe",
        "moe_active_fraction": 0.086,
        "roles": [],
        #: BUG-1381: a candidate MUST declare its granted window (declared_window raises otherwise), and the
        #: probe borrows the register's own values rather than restating a number here (D-3034).
        "served_ctx": dict(gen_row.get("served_ctx") or {}),
    }
    fam_cfg = {**fam_cfg, "candidates": [*cfg["candidates"], brand_probe]}
    fake_gates = {
        "r5_review": {
            "Qwen3.8-27B-MTP4": {"pass": True, "ts": "x"},
            "Qwen3.6-35B-A3B-6bit": {"pass": True, "ts": "x"},
            "ornith-stand-in": {"pass": True, "ts": "x"},
            "gpt-oss-20b-MXFP4-Q8": {"pass": True, "ts": "x"},
        },
        "plan_quality": {},
    }
    _, fam_table = resolve(fam_cfg, hardware, 55.0, 400.0, [], fake_gates, allow_predicted=False)
    fam_by = {r["model"]: r for r in fam_table}
    assert fam_by["Qwen3.8-27B-MTP4"]["barred"].get("r5_review", "").startswith("BARRED"), (
        "a Qwen candidate passing r5_review must be BARRED while the generator is Qwen"
    )
    assert fam_by["ornith-stand-in"]["barred"].get("r5_review", "").startswith("BARRED"), (
        "a same-lineage candidate under a DIFFERENT brand must be BARRED: the bar keys on LINEAGE, not brand"
    )
    assert "r5_review" not in fam_by["gpt-oss-20b-MXFP4-Q8"].get("barred", {}), (
        "a cross-lineage reviewer must NOT be barred"
    )
    # CONTROL (D-3526, owner correction 2026-11-16): THE RULER MUST BE THE ADOPTED ONE. KNOWN-ANSWER, in a LOCAL
    # declaration - a control whose expected value is READ BACK from the declaration under test can never fail, and
    # that shape is exactly what let D-3525 ship a rule that admitted nothing this machine runs. Note what the
    # refusal cell proves: "1.2.4" is a RELEASE and is still refused, because being released is not being adopted.
    # The full matrix (every fail-closed path) lives with the rule in `calib_reading.selftest`.
    known = {"qualification": {"adopted": {"version": "1.2.3"},
                               "class_marks": {"dev": ["dev"], "prerelease": ["rc", "a", "b"]}}}
    assert qualifies("1.2.3", known)[0] and not qualifies("1.2.4", known)[0], (
        "the rule must admit the ruler it ADOPTS and refuse any other build, release or not (D-3526)")
    # AND THE LIVE BLOCK MUST BE USABLE: `adopted_ruler` RAISES on a missing, versionless or UNCLASSIFIABLE
    # adoption, so this is the line that stops an emptied or typo'd block from producing a face that withholds every
    # seat silently. It is an assertion about READABILITY, not about the value - the value is the owner's to choose.
    assert str(calib_reading.adopted_ruler(cfg).get("version") or "").strip(), (
        "the LIVE qualification block must NAME an adopted ruler, or no seat on this host can ever be qualified")
    # CONTROL (BUG-1381): the window axis must reach the SEAT, not only the reading layer. Every candidate is
    # re-declared just below the brain's min_ctx, so the pool must empty and the role must say WHY, by name.
    blind = {**fam_cfg, "candidates": [{**c, "served_ctx": {"tokens": 8192}} for c in fam_cfg["candidates"]]}
    blind_roles, _ = resolve(blind, hardware, 55.0, 400.0, [], fake_gates, allow_predicted=False)
    assert blind_roles["brain"].get("model") is None and len(blind_roles["brain"].get("refused") or []) > 1, (
        "a role whose every candidate is under-granted must be UNCALIBRATED with the refusals NAMED (BUG-1381)"
    )
    # CONTROL (BUG-1060): a DYNAMIC ceiling may never be printed as a property. Two directions, because a
    # formatter that always adds a caveat is as uninformative as one that never does.
    moving = ceiling_text(
        {
            "gb": 61.3,
            "at": "2026-10-27T14:20:00",
            "gb_second": 49.2,
            "range_gb": (49.2, 61.3),
            "n_readings": 12,
            "receipt": "x.jsonl",
        }
    )
    assert "read at 2026-10-27T14:20:00" in moving, "a ceiling figure must carry its reading clock"
    assert "MOVES" in moving and "observed range 49.2-61.3" in moving, (
        "a ceiling that moved between two samples must SAY so and quote the measured range"
    )
    steady = ceiling_text(
        {
            "gb": 61.3,
            "at": "2026-10-27T14:20:00",
            "gb_second": 61.3,
            "range_gb": (61.3, 61.3),
            "n_readings": 3,
            "receipt": "x.jsonl",
        }
    )
    assert "MOVES" not in steady, "a stable ceiling must not be dressed in a movement caveat"
    assert "read at" in steady, "even a stable reading carries its clock"
    # CONTROL (BUG-1060 limb 2): measured resident and the weights-only sum are TWO quantities and the face
    # must never present the weights-only sum as the resident footprint.
    assert min([48.8, 53.8, 56.7]) == 48.8, "the planning bound must be the LOWEST observed ceiling"
    face = measured_text(
        {"resident_gb": 43.9, "at": "2026-10-27T14:20:00", "loaded": ["a", "b"]}, 40.0, 2
    )
    assert (
        "43.9 GiB resident" in face
        and "2/2 of the assigned portfolio" in face
        and "WEIGHTS only" in face
    ), face
    subset = measured_text(
        {"resident_gb": 19.9, "at": "2026-10-27T14:31:00", "loaded": ["a", "b"]}, 43.7, 6
    )
    assert "2/6" in subset, "a partially loaded portfolio must never be printed as the whole set"
    assert "NOT READ" in measured_text({"resident_gb": None}, 40.0), (
        "an unread resident figure must be reported as NOT READ, never assumed equal to the sum"
    )
    # CONTROL (BUG-1071, D-3196): the KV reserve is DERIVED from a pointer that is WALKED. Three directions,
    # because a resolver that always falls back and one that always resolves are equally blind: a pointer whose
    # every segment exists must resolve to the DECLARED value; a pointer naming a key that does not exist must
    # fall back AND name the segment that failed; and a config with neither pointer nor context basis must still
    # say NOT MODELLED rather than borrow the new text.
    assert parse_size_gb("8GB") == 8.0 and parse_size_gb("512MB") == 0.5, "a size token must parse"
    assert parse_size_gb("auto") is None and parse_size_gb(None) is None, (
        "`auto` is a real engine value and must never parse as a 0.0 reserve"
    )
    real_order = kv_reserve(cfg)
    assert real_order["kind"] in ("DERIVED", "FALLBACK"), real_order
    if real_order["kind"] == "DERIVED":
        assert "hot_cache_max_size" in real_order["source"] and real_order["gb"] > 0, (
            f"a DERIVED reserve must name its pointer and carry a positive size: {real_order}"
        )
    broken = dict(
        cfg, memory=dict(cfg["memory"], kv_headroom_source="engine.settings.cache.NO_SUCH_KEY")
    )
    assert kv_reserve(broken)["kind"] == "FALLBACK", (
        "a pointer naming a missing key must not resolve"
    )
    assert "NO_SUCH_KEY" in kv_reserve(broken)["why"], (
        "a fallback must name the segment that failed to resolve, not merely report a number"
    )
    # BUG-1118: the admission thresholds are FRACTIONS read through the same walked-pointer discipline. The soft
    # target must sit BELOW the hard guard (the middle threshold acts, the top one only guards); a pointer naming
    # a missing key must fall back to the declared fraction and NAME the key that failed.
    real_adm = admission_thresholds(cfg, 100.0)
    assert 0.0 < real_adm["soft"] < 1.0 and 0.0 < real_adm["hard"] < 1.0, real_adm
    assert real_adm["soft_gb"] == round(100.0 * real_adm["soft"], 1), real_adm
    assert real_adm["hard_gb"] == round(100.0 * real_adm["hard"], 1), real_adm
    assert real_adm["soft"] < real_adm["hard"], (
        f"the admission soft target must sit BELOW the hard guard: {real_adm}"
    )
    if real_adm["soft_src"].startswith("engine."):
        assert real_adm["soft_raw"] is not None, (
            f"a DERIVED fraction must carry its raw engine token: {real_adm}"
        )
    bad_adm_cfg = dict(
        cfg,
        memory=dict(
            cfg["memory"], admission_soft_threshold_source="engine.settings.memory.NO_SUCH_KEY"
        ),
    )
    bad_adm = admission_thresholds(bad_adm_cfg, 100.0)
    assert bad_adm["soft"] == float(cfg["memory"]["admission_soft_threshold"]), bad_adm
    assert "NO_SUCH_KEY" in bad_adm["soft_why"], (
        f"a fallback fraction must name the segment that failed: {bad_adm}"
    )
    unsourced = kv_text(
        {
            "gb": 3.0,
            "kind": "FALLBACK",
            "source": "memory.kv_headroom_gb",
            "why": "the pointer stops resolving at 'engine.settings.cache'",
            "raw": None,
        },
        {
            "n_clean": 2,
            "max_tokens": 32813,
            "kv_gib_at_max": 0.29,
            "kib_per_token": 9.33,
            "receipt": "r.jsonl",
        },
        131072,
        ["analyze", "plan"],
        "r.jsonl",
    )
    assert "FALLBACK RAN" in unsourced and "0.29 GiB" in unsourced, (
        "a fallback reserve must say it fell back AND still print what was measured"
    )
    legacy_cfg_mem = {"kv_headroom_gb": 3.0, "max_resident_fraction": 0.8}
    legacy_roles = {"plan": {"model": "m", "objective": "x", "value": 1}}
    legacy_res = residency(
        legacy_roles, [{"model": "m", "gb": 1.0}], 30.0, legacy_cfg_mem, {"plan": {"m": 131072}}
    )
    assert "NOT MODELLED" in (legacy_res["kv_note"] or ""), (
        "a config with neither a pointer nor a basis must still declare the term unmodelled"
    )
    # BUG-1118 / D-3273: the eviction sentence is emitted ONLY against the ADMISSION SOFT TARGET, never against
    # the PREFILL-SAFE budget and never against the ceiling. A portfolio that fits under the admission target but
    # exceeds the prefill-safe budget is a HEADROOM statement, not an eviction; only a sum over the admission
    # target may say "the engine evicts".
    over = residency(
        {"brain": {"model": "m"}},
        [{"model": "m", "gb": 50.0}],
        30.0,
        None,
        {},
        None,
        admission_gb=46.0,
    )
    assert over["co_resident"] is False and over["prefill_safe"] is False, over
    assert "evicts between roles" in over["note"] and "ADMISSION SOFT TARGET" in over["note"], over[
        "note"
    ]
    headroom = residency(
        {"brain": {"model": "m"}},
        [{"model": "m", "gb": 40.0}],
        30.0,
        None,
        {},
        None,
        admission_gb=46.0,
    )
    assert headroom["co_resident"] is True and headroom["prefill_safe"] is False, headroom
    assert "HEADROOM" in headroom["note"] and "evicts between roles" not in headroom["note"], (
        headroom["note"]
    )
    assert (
        "ADMISSION SOFT TARGET" in headroom["note"] and "PREFILL-SAFE budget" in headroom["note"]
    ), headroom["note"]
    fits = residency(
        {"brain": {"model": "m"}},
        [{"model": "m", "gb": 20.0}],
        30.0,
        None,
        {},
        None,
        admission_gb=46.0,
    )
    assert fits["co_resident"] is True and fits["prefill_safe"] is True, fits
    fallback = residency(
        {"brain": {"model": "m"}}, [{"model": "m", "gb": 1.0}], 30.0, None, {}, None
    )
    assert fallback["admission_soft_target_gb"] == 30.0, (
        "without a ceiling reading the admission target must fall back to the prefill-safe budget"
    )
    # CONTROL (D-3036 red loop, D-334/D-3023): the owner's EFFECTIVE RESIDENCY CAP must be DECLARED in ONE home
    # (config/hardware_profile.yaml#memory.effective_residency_cap_gb) and must CLAMP the planning budget. The
    # engine's final_ceiling MOVES (BUG-1060: 49.2-61.3 GiB/hour); planning against the top of that range
    # over-commits vs the owner's 54 GiB ruling (2026-10-20, "including T memory cache"). A reading above the cap
    # must clamp DOWN; a reading below it must be honoured (a cap is a CEILING, never a target).
    cap = (cfg.get("memory") or {}).get("effective_residency_cap_gb")
    assert cap is not None, (
        "memory.effective_residency_cap_gb must be DECLARED (owner 54 GiB effective residency cap, 2026-10-20)"
    )
    assert float(cap) == 54.0, (
        f"the effective residency cap must be 54.0 (owner ruling), got {cap!r}"
    )
    assert effective_budget(cfg, 61.3) == 54.0, "a reading above the cap must clamp to it"
    assert effective_budget(cfg, 49.2) == 49.2, (
        "a reading below the cap must be honoured (a cap is a ceiling)"
    )
    # CONTROL (BUG-1142), TWO-SIDED: a sample taken while a measuring act ran, a load was in flight, or the pool
    # moved may not lower the planning basis, and the quiet window must still plan on its LOW end (BUG-1060 limb 3
    # survives). The duplicate row is this harness's own double-run: two writes of ONE instant are one sample.
    noisy = [
        {"at": "t1", "final_ceiling_gb": 51.0, "quiet": True},
        {"at": "t2", "final_ceiling_gb": 43.1, "quiet": False, "measuring": True},
        {"at": "t2", "final_ceiling_gb": 43.1, "quiet": False, "measuring": True},
        {"at": "t3", "final_ceiling_gb": 48.0, "quiet": True},
    ]
    stats = _planning_stats(noisy, 24, 2)
    assert stats["lo"] == 43.1, "the MEASURED range must still report every sample"
    assert stats["quiet_lo"] == 48.0, "a contaminated sample must never lower the planning basis"
    assert stats["quiet_n"] == 2, f"two quiet instants expected, got {stats['quiet_n']}"
    assert stats["excluded"]["duplicate"] == 1 and stats["excluded"]["measuring"] == 1, stats["excluded"]
    assert _planning_stats([{"at": "t4", "final_ceiling_gb": 40.0, "quiet": False}], 24, 2)[
        "quiet_lo"
    ] is None, "a window of only-perturbed samples yields NO quiet basis (refuse, not infer)"
    assert _planning_stats([{"at": "t5", "final_ceiling_gb": 47.4}], 24, 2)["excluded"][
        "unstamped"
    ] == 1, "a pre-stamp row is counted as unstamped, never promoted to quiet"
    plan = _planning_basis(cfg, stats, 60.0, True)
    assert plan["code"] == "QUIET" and plan["basis_gb"] == 48.0 and plan["stable"] is True, plan
    thin = _planning_basis(cfg, {**stats, "min_quiet": 3}, 60.0, True)
    assert thin["stable"] is False, "fewer quiet samples than declared must refuse a durable write"
    # CONTROL (BUG-1123 limb b, T-317): the POPULATION selector must keep one fixture and one prompt size, and it
    # must NAME what it dropped. A selector that silently returns a different number of rows is the defect.
    declared_fixture = ((cfg.get("record") or {}).get("fixture") or {}).get("id")
    declared_size = int((cfg.get("record") or {}).get("prompt_tokens") or 0)
    good = {"generation_tokens": 128, "fixture_id": declared_fixture, "prompt_tokens": declared_size, "decode_tps": 40.0}
    other_prompt = {**good, "fixture_id": None}                                  # a PRE-fixture row: absence is not a match
    other_fixture = {**good, "fixture_id": "some-other-fixture"}                 # a different prompt entirely
    other_size = {**good, "prompt_tokens": declared_size * 4}                    # an 8k reading where 2k is declared
    tiny = {**good, "generation_tokens": 4}                                      # not a sample at all
    kept, dropped = population(cfg, [good, other_prompt, other_fixture, other_size, tiny])
    assert kept == [good], f"exactly the one row under the declared fixture and size must survive: {kept}"
    assert dropped == {"below_token_floor": 1, "other_fixture": 2, "other_prompt_size": 1}, dropped
    remedy = unmeasured_remedy(cfg, "SomeModel")
    assert "hardware_calibrate.py --record" in remedy and "SomeModel" in remedy, remedy
    assert remedy.count("SomeModel") == int(cfg["min_readings_per_candidate"]), remedy
    # CONTROL (BUG-1201 limb a): the READING layer must NAME what it discards BY ENGINE VERSION — an engine
    # upgrade that empties the population must read as INVALIDATION (which versions, how many), not absence.
    # Four directions: a matching row survives; a different-version row is counted with its version NAMED; a
    # different-chip row is counted separately; a malformed row is counted as malformed. None of them raises.
    with tempfile.TemporaryDirectory() as tmp:
        jr = Path(tmp) / "receipts.jsonl"
        jr.write_text(
            "\n".join(
                [
                    json.dumps(
                        {
                            "model": "m",
                            "hardware": {"chip": "Apple M1 Max"},
                            "engine": {"version": "0.7.3"},
                        }
                    ),
                    json.dumps(
                        {
                            "model": "m",
                            "hardware": {"chip": "Apple M1 Max"},
                            "engine": {"version": "0.7.3rc1"},
                        }
                    ),
                    json.dumps(
                        {"model": "m", "hardware": {"chip": "M3 Ultra"}, "engine": {"version": "0.7.3"}}
                    ),
                    "{not json",
                ]
            )
            + "\n",
            encoding="utf-8",
        )
        rpt: dict[str, Any] = {}
        kept = receipts(
            {"receipts": str(jr)}, {"chip": "Apple M1 Max", "engine_version": "0.7.3"}, rpt
        )
        assert len(kept) == 1, f"only the matching row must survive: {kept}"
        assert rpt.get("other_chip") == 1, rpt
        assert rpt.get("other_engine_version") == 1, rpt
        assert rpt.get("dropped_engine_versions") == {"0.7.3rc1": 1}, rpt
        assert rpt.get("malformed_rows") == 1, rpt
    #: T-314: the class-context reading path is owned by the reading layer, so its controls run THERE and this
    #: file only requires that they pass - one home for the controls, and no growth on a file 4.5 KB from the cap.
    assert calib_reading.selftest() == OK, "the reading layer's class-context controls must pass (T-314)"
    print(
        "ok hardware-calibrate --selftest: 25/25 controls green (roofline arithmetic, efficiency applied, "
        "no receipt => no assignment, bare-null gate is a fault, a declared acceptance clears it, a gate "
        "row never resolves another gate, a legacy row resolves its DECLARED default, a prediction never "
        "confers eligibility, a moving ceiling prints its clock and range, a stable one is not dressed in a "
        "movement caveat, measured resident is printed as its own quantity and a subset prints as n/N, a size "
        "token parses while `auto` never becomes 0.0, a KV pointer resolves its DERIVED value or falls back "
        "NAMING the segment that failed, an admission soft target is read as a fraction that sits BELOW the "
        "hard guard and falls back NAMING the key, a config with neither pointer nor basis still says NOT "
        "MODELLED, an eviction sentence is emitted only against the admission soft target while a prefill-over "
        "is a HEADROOM statement, the effective residency cap is DECLARED and clamps a reading above it while "
        "the population selector keeps ONE fixture and ONE prompt size and NAMES what it dropped while a "
        "remedy names the command and the count that clears it, while "
        "honouring one below it, and a Qwen candidate that passes r5_review is BARRED from the review seat "
        "while a cross-lineage one is not, and a contaminated ceiling sample (a measuring act, a load, a moving pool or a duplicated instant) can never lower the planning budget while a quiet window still plans on its LOW end, "
        "and the reading layer NAMES what it discards BY ENGINE VERSION so an upgrade reads as invalidation, not absence)"
    )
    return OK


def replay_report(cfg: dict[str, Any], hardware: dict[str, Any], as_json: bool) -> int:
    """BUG-1148 / BUG-1201 limb (b): re-derive every seat WITHOUT sampling, and return the resolver's tri-state.

    THE SIDE EFFECT A CHECK MAY NOT HAVE. `main()` takes a ceiling reading on every run — it samples the engine
    pool twice, sleeps the declared gap and APPENDS a row to `governance/ceiling_readings.jsonl`. That is right
    for a measuring act and wrong for a rail: a rail runs many times a day, so a sampling check would mint a row
    per question and each row would shift the very window the answer is computed from. This branch REPLAYS the
    receipt (`calib_reading.replay_budget`) and writes NOTHING — no receipt, no face, no bandwidth probe.

    WHY IT RE-DERIVES INSTEAD OF ONLY READING. A check that merely re-reads the stored face answers "is the file
    parseable". The defect (BUG-1148) is that the stored face may disagree with its own source, so the check must
    produce an independent answer to disagree WITH. The reader that contests the stored claim against this output
    is `scripts/check_seat_claim.py`; this function is the derivation it consumes, so the derivation itself has
    ONE home rather than a copy in the rail.

    EXIT: 0 every role resolves MEASURED | 1 the probe itself failed (raised, as everywhere else in this file) |
    2 a role is UNCALIBRATED or the budget cannot be planned — "cannot measure", which is loud and never green
    (BUG-457).
    """
    budget = replay_budget(cfg, hardware)
    planning = budget["planning"]
    row_report: dict[str, Any] = {}
    rows = receipts(cfg, hardware, row_report)
    gate_rows = gates(cfg, row_report)
    # allow_predicted=False is a RULE and not a value: a roofline PREDICTION may prune a candidate and may never
    # fill a seat (D-3036), so the one command most likely to be run unattended must never be the place where a
    # prediction quietly becomes a seat.
    roles, _table = resolve(
        cfg, hardware, float(budget["planning_gb"]), None, rows, gate_rows, False
    )
    uncalibrated = sorted(role for role, verdict in roles.items() if verdict.get("source") == "UNCALIBRATED")
    rc = UNCALIBRATED if (uncalibrated or not planning.get("stable")) else OK
    report = {
        "rc": rc,
        "replayed": True,
        "hardware": hardware,
        "planning": planning,
        "planning_gb": budget["planning_gb"],
        "planning_source": budget["source"],
        "planning_at": budget["at"],
        "planning_readings": budget["n_readings"],
        "planning_range_gb": budget["range_gb"],
        "malformed_ceiling_rows": budget["malformed_rows"],
        "roles": roles,
        "uncalibrated": uncalibrated,
        "receipts_used": len(rows),
        # BUG-1201 limb a, carried into the check face: an engine upgrade must read as INVALIDATION with its
        # versions named, never as ABSENCE, whichever face asked.
        "receipts_dropped": {
            "other_chip": row_report.get("other_chip", 0),
            "other_engine_version": row_report.get("other_engine_version", 0),
            "by_engine_version": row_report.get("dropped_engine_versions", {}),
        },
    }
    if as_json:
        print(json.dumps(report, indent=2, sort_keys=True))
        return rc
    print(
        f"seat replay: NO SAMPLE TAKEN — {budget['n_readings']} reading(s) replayed from {budget['receipt']}"
    )
    print(
        f"  hardware  {hardware['chip']} / {hardware['ram_gb']} GiB / engine {hardware['engine_version']}"
    )
    print(
        f"  planning  {budget['planning_gb']} GiB ({planning['code']}: {planning['quiet_n']} quiet of "
        f"{planning['min_quiet']} required, stable={planning['stable']})"
    )
    for role in sorted(roles):
        verdict = roles[role]
        model = str(verdict.get("model") or "UNCALIBRATED")
        print(
            f"  {role:10s} {model:44s} {str(verdict.get('source')):12s} {verdict.get('status') or ''}".rstrip()
        )
    if rc == OK:
        print(f"VERDICT every seat re-derives MEASURED ({len(roles)}/{len(roles)} role(s))")
    else:
        print(
            f"VERDICT not every seat re-derives MEASURED: {len(uncalibrated)} UNCALIBRATED "
            f"({', '.join(uncalibrated) or 'none'}), planning stable={planning.get('stable')}"
        )
    return rc


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="Personal calibration: detect, predict, and assign roles from receipts"
    )
    ap.add_argument("--json", action="store_true", help="emit the machine-readable report")
    ap.add_argument(
        "--check",
        action="store_true",
        help="re-derive every seat from the EXISTING receipts and write NOTHING (a rail's read-only face; "
        "tri-state exit, BUG-1148)",
    )
    ap.add_argument("--write", action="store_true", help="write config/model_roles.yaml")
    ap.add_argument(
        "--bandwidth", action="store_true", help="re-measure streaming bandwidth (needs MLX)"
    )
    ap.add_argument(
        "--allow-predicted",
        action="store_true",
        help="let a roofline PREDICTION fill an unmeasured role (never the default: D-3036)",
    )
    ap.add_argument(
        "--record",
        nargs="*",
        metavar="MODEL",
        help="measure these models (default: every candidate that fits) and append receipts",
    )
    ap.add_argument(
        "--tokens",
        type=int,
        default=None,
        metavar="N",
        help="prompt size for --record (default: record.prompt_tokens); a role ranked at its own context needs a "
        "reading AT it (T-314)",
    )
    ap.add_argument("--selftest", action="store_true", help="offline known-answer controls")
    ap.add_argument(
        "--engine",
        default=None,
        help="a DECLARED engine profile from config/engine.yaml to measure against (default: the primary); "
        "the T-317 A/B arm is one of these, so a receipt always names the runtime that answered",
    )
    args = ap.parse_args(argv)
    if args.selftest:
        return selftest()
    if args.tokens is not None and args.record is None:
        raise SystemExit(
            "FAIL-CLOSED (hardware-calibrate): --tokens sizes a --record run, so on its own it would silently "
            "change nothing (C16)."
        )

    # BUG-1526/D-3313 — a MEASURING act holds the machine awake; a reading act does not. `--record` at a 26k-token
    # prompt is minutes per model and `--bandwidth` probes the memory system for minutes more, and MEASURED
    # 2026-11-16 the host idle-slept through exactly this kind of run, which is why the receipt ledger had a hole
    # where a reading should have been. The declaration is read from config/rail_registry.yaml#keep_awake (ONE
    # home) through scripts/lib/keep_awake.py (ONE reader), and the assertion is bound to this pid so it cannot
    # outlive the run.
    if args.record is not None or args.bandwidth:
        import atexit as _atexit

        from scripts.lib.keep_awake import hold as _awake_hold
        from scripts.lib.keep_awake import release as _awake_release

        _awake_handle, _awake_note = _awake_hold()
        print(_awake_note, flush=True)
        _atexit.register(_awake_release, _awake_handle)

    cfg = _cfg()
    hardware = detect(cfg)
    if args.check:
        # A check that also measured, wrote or re-probed would be a measuring act answering to a check's name
        # (C16): the combination is refused BEFORE anything is read, so the refusal cannot leave a side effect.
        combined = [
            flag
            for flag, on in (
                ("--write", args.write),
                ("--record", args.record is not None),
                ("--bandwidth", args.bandwidth),
            )
            if on
        ]
        if combined:
            raise SystemExit(
                "FAIL-CLOSED (hardware-calibrate): --check samples nothing, measures nothing and writes nothing, "
                f"so it cannot be combined with {' | '.join(combined)} (C16). Run --check alone."
            )
        return replay_report(cfg, hardware, args.json)
    ceiling = ceiling_reading(cfg, hardware)
    # PLAN ON THE LOW END. A role assignment that holds only at the top of a moving range is an assignment that
    # silently rewrites itself when another application holds RAM, so the resolver is given the LOWEST ceiling
    # this receipt has observed and the face prints the current reading beside it (BUG-1060 limb 3).
    budget_gb, budget_src = (
        float(ceiling.get("planning_gb") or ceiling["gb"]),
        str(ceiling["source"]),
    )
    bandwidth = measure_bandwidth(cfg) if args.bandwidth else None
    if args.record is not None:
        wanted = args.record or [str(c["model"]) for c in cfg["candidates"]]
        fits = [
            m
            for m in wanted
            if (
                model_bytes(Path(os.path.expanduser(str(cfg["detect"]["paths"]["models_root"]))), m)
                or 0
            )
            / 2**30
            <= budget_gb
        ]
        print(f"recording {len(fits)} model(s) into {cfg['receipts']}", file=sys.stderr)
        record(cfg, hardware, fits, budget_gb, args.engine, args.tokens)
    #: C16 — an unreadable ROW must be NAMED, not swallowed. MEASURED 2026-10-31: both readers dropped a corrupt
    #: line with a bare `continue`, so a population could shrink with no trace at all.
    row_report: dict[str, Any] = {}
    rows = receipts(cfg, hardware, row_report)
    if row_report.get("malformed_rows"):
        print(
            f"WARNING: {row_report['malformed_rows']} unreadable row(s) in {cfg['receipts']} were SKIPPED - "
            "the population below is smaller than the journal, and that is why (C16)",
            file=sys.stderr,
        )
    # BUG-1201 limb a: an engine upgrade DROPS every receipt taken under a previous ruler, and the strictness is
    # deliberate — what was missing is the NAME. A reader must see INVALIDATION (every receipt under an older
    # version) and not ABSENCE ("nobody measured this box"), so the dropped population is named BY ENGINE VERSION.
    if row_report.get("other_engine_version"):
        by_version = row_report.get("dropped_engine_versions") or {}
        summary = ", ".join(f"{n}× {v}" for v, n in sorted(by_version.items()))
        print(
            f"WARNING: {row_report['other_engine_version']} receipt(s) were DROPPED as INVALIDATED — taken under "
            f"engine version(s) [{summary}], not the current {hardware['engine_version']}. "
            "This is INVALIDATION, not absence (BUG-1201).",
            file=sys.stderr,
        )
    if row_report.get("other_chip"):
        print(
            f"WARNING: {row_report['other_chip']} receipt(s) from a DIFFERENT chip were skipped - "
            f"the journal spans more than {hardware['chip']}, and a cross-chip rate is not this rate (BUG-1201).",
            file=sys.stderr,
        )
    gate_rows = gates(cfg, row_report)
    roles, table = resolve(
        cfg, hardware, budget_gb, bandwidth, rows, gate_rows, args.allow_predicted
    )
    # ONE RESOLUTION OF THE KV TERM, SHARED BY BOTH FACES (BUG-1071): the JSON and the human report must not be
    # able to disagree about which reserve ran, for the same reason BUG-1062 existed.
    probe = (cfg.get("memory") or {}).get("kv_probe") or {}
    kv = {
        "reserve": kv_reserve(cfg),
        "measured": kv_measured(cfg),
        "receipt": str(probe.get("receipt") or "governance/kv_working_set.jsonl"),
    }
    usable_gb = usable_gb_for(cfg, budget_gb, kv["reserve"])
    admission = admission_thresholds(cfg, float(ceiling["gb"]))
    report = {
        "hardware": hardware,
        "memory": {
            "budget_gb": budget_gb,
            "source": budget_src,
            "ceiling_reading": ceiling,
            "usable_gb": round(usable_gb, 1),
            "admission_soft_target": admission,
            "kv_reserve": kv["reserve"],
            "kv_measured": kv["measured"],
        },
        "bandwidth_gbs": bandwidth,
        "candidates": table,
        "roles": roles,
        "residency": {
            **residency(
                roles,
                table,
                usable_gb,
                cfg["memory"],
                declared_min_ctx(cfg),
                kv,
                admission_gb=admission["soft_gb"],
            ),
            "measured": ceiling.get("resident_gb"),
            "measured_at": ceiling.get("at"),
            "measured_loaded": ceiling.get("loaded"),
        },
        "ungated_faults": ungated_faults(cfg),
        "receipts_used": len(rows),
        # BUG-1201 limb a: the population that was discarded BY ENGINE VERSION, so an upgrade reads as
        # invalidation (a named, dated ruler change) rather than absence — the machine face of the warning above.
        "receipts_dropped": {
            "other_chip": row_report.get("other_chip", 0),
            "other_engine_version": row_report.get("other_engine_version", 0),
            "by_engine_version": row_report.get("dropped_engine_versions", {}),
        },
    }
    refused_write = False
    if args.write:
        plan = ceiling.get("planning") or {}
        if not plan.get("stable"):
            # D-3273 clause (3): the refusal must license an act, and this one does — a quiet sample is one run.
            print(
                f"REFUSED --write: the planning budget rests on {plan.get('quiet_n')} quiet sample(s) of "
                f"{plan.get('min_quiet')} required (state {plan.get('code')}). A seat written from one perturbed "
                f"instant is exactly BUG-1142 (the same command seated two brains ten minutes apart). Remedy, "
                f"reachable and cheap: run this command again with no bench in flight — each quiet run adds one "
                f"distinct sample — then re-run with --write.",
                file=sys.stderr,
            )
            report["write_refused"] = {
                "code": plan.get("code"),
                "quiet_n": plan.get("quiet_n"),
                "min_quiet": plan.get("min_quiet"),
            }
            refused_write = True
        else:
            out = ROOT / str(cfg["out"])
        # C6 CRASH-SAFE, and why no local helper exists (D-401/I1/BUG-530/BUG-1117 limb 1b; the R5 reviewer,
        # 2026-10-27, on the ground that a write to an external file was never verified): write_guard.write_document
        # IS tempfile -> fsync -> os.replace, reads the result back and writes a mutation receipt, so "written" is
        # receipted rather than hoped. MEASURED 2026-10-31: this file had NO writer of record, so the act was
        # unattributed (D-3036) and write_guard --audit could not see the writer it polices. `write_atomic` is
        # DELETED, not kept: a second atomic writer is a second home (D-3034/C19), the read-back subsumes its check.
        text = (
            "# GENERATED by scripts/hardware_calibrate.py — do not hand-edit (D-3178)\n"
            + json.dumps({"hardware": hardware, "roles": roles}, indent=2)
            + "\n"
        )
        write_guard.write_document(
            out, text, writer="scripts/hardware_calibrate.py", owned_keys={write_guard.OWNED_ANY}
        )
        report["written"] = str(out)
    print(
        json.dumps(report, indent=2, sort_keys=True)
        if args.json
        else render(cfg, hardware, budget_gb, budget_src, bandwidth, table, roles, ceiling, kv)
    )
    return (
        UNCALIBRATED
        if refused_write or not all(r.get("model") for r in roles.values())
        else OK
    )


if __name__ == "__main__":
    sys.exit(main())
