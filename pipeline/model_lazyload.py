#!/usr/bin/env python3
"""
model_lazyload.py — OMLX Lazy-Load Protocol (D34-LAZY)
========================================================
Manages OMLX model lifecycle: load on demand, auto-unload when idle.

Usage:
  # Pre-warm a model (loads, verifies it is resident, then holds it hot for N seconds)
  python3 pipeline/model_lazyload.py --load Qwen3-Coder-30B-A3B-Instruct-MLX-4bit --warm 120

  # Unload specific model immediately
  python3 pipeline/model_lazyload.py --unload gemma-4-26B-A4B-it-OptiQ-4bit

  # Unload ALL non-pinned models (reset to baseline)
  python3 pipeline/model_lazyload.py --reset

  # Daemon mode: auto-unload idle models after N seconds
  python3 pipeline/model_lazyload.py --daemon --idle-timeout 300

Architecture:
  - Pinned models: never auto-unloaded. The set is the UNION of the engine's own `pinned` flag and this
    file's declared PINNED_MODELS floor — see protected_models() for why the union is the safe direction.
  - Big models (Qwen3-Coder-30B, Qwen3.6-35B): loaded on first request, unloaded after idle timeout
  - EVERY load and unload is READ BACK from /admin/api/models and reported as VERIFIED, UNVERIFIED or FAILED.
    A 200 from the engine is a REQUEST, not an achieved state (R5 57c0f09bd3ef37d0 / hidden conflict H10).

WHY /admin/api/models IS THE ONLY AUTHORITY ON LOADED STATE
  Three surfaces exist and only one answers "is model X loaded":
    /v1/models          → the registered CATALOG (no load state). Reading it as load state produced the
                          "41.2 GB loaded" over-report of D2453/ext-audit #14.
    /health             → loaded_count + current_model_memory (bytes). Totals only, no names.
    /admin/api/models   → per-model `loaded` (bool), `actual_size` (bytes, 0 when not resident), `pinned`,
                          `last_access` (epoch float). This is the reading every function here resolves to.
"""

import argparse
import dataclasses
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

# ── Import from centralized config (D2410: was broken `tools.pipeline_paths` + no API key) ──
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_PROJECT_ROOT))
try:
    from pipeline.pipeline_paths import (
        OMLX_API_KEY,
        OMLX_LAZYLOAD_POLL_INTERVAL_S,
        OMLX_LAZYLOAD_SETTLE_TIMEOUT_S,
        OMLX_URL,
    )
except Exception as _cfg_exc:  # pragma: no cover
    # C16/BUG-177 (2026-08-27): no SILENT fallback. The hardcoded localhost
    # values are only used when standalone operation is EXPLICITLY requested
    # (MAXWELL_STANDALONE=1); otherwise the import failure propagates loudly.
    if os.environ.get("MAXWELL_STANDALONE") != "1":
        raise RuntimeError(
            "Cannot import pipeline config (C16/BUG-177 — no silent fallback). "
            f"Set MAXWELL_STANDALONE=1 to allow the hardcoded localhost defaults. "
            f"Original error: {_cfg_exc}"
        ) from _cfg_exc
    OMLX_URL = "http://localhost:11435"
    OMLX_API_KEY = "sk-maxwell-local"
    # The settling pair has NO literal here: a value in code is the exact drift config_audit counts (T-206), so
    # standalone mode must be TOLD its deadline rather than inherit an undeclared one.
    _settle = os.environ.get("MAXWELL_LAZYLOAD_SETTLE_TIMEOUT_S", "")
    _poll = os.environ.get("MAXWELL_LAZYLOAD_POLL_INTERVAL_S", "")
    if not (_settle and _poll):
        raise RuntimeError(
            "MAXWELL_STANDALONE=1 without config: set MAXWELL_LAZYLOAD_SETTLE_TIMEOUT_S and "
            "MAXWELL_LAZYLOAD_POLL_INTERVAL_S (C12/T-206 - this module declares no fallback literal for them)"
        ) from _cfg_exc
    OMLX_LAZYLOAD_SETTLE_TIMEOUT_S = float(_settle)
    OMLX_LAZYLOAD_POLL_INTERVAL_S = float(_poll)

OMLX_MODELS_URL = f"{OMLX_URL}/v1/models"
OMLX_HEALTH_URL = f"{OMLX_URL}/health"  # D2453/ext-audit #14: authoritative loaded_count/current_model_memory (the /v1/models catalog lies)
OMLX_ADMIN_MODELS_URL = f"{OMLX_URL}/admin/api/models"  # the per-model record: loaded / actual_size / pinned / last_access

# ── Pinned models (declared FLOOR, never the whole truth) ─────────────
# T1.1: Phi-4-mini is the small probe model — stays hot (~3.9GB). The big
# S2/S4 models (Qwen3-Coder-30B, gpt-oss-20b) are lazy-loaded on demand and
# auto-unloaded when idle so the ~24GB combined budget is never exceeded.
# H11 (measured 2026-10-31): "pinned" used to have TWO homes — this set and the engine's own `pinned` flag —
# which agreed only by maintenance (both named Phi-4-mini alone). A declared-only set evicts a model pinned in
# the engine's UI; an engine-only set evicts the probe whenever the engine loses its pin record. The union is
# computed in protected_models() and can only ADD protection, never remove it.
PINNED_MODELS = {"Phi-4-mini-instruct-8bit"}

# ── Model memory estimates (GB, from OMLX observations) ──────────────
# STATUS: FALLBACK ONLY. Since this file reads /admin/api/models, every reported size comes from the engine's
# own `actual_size` (resident) or `estimated_size` (declared) — see EngineState.size_gb(). This table is consulted
# only when a record carries neither, and it must never be the source of a residency claim (BUG-1124's shape:
# a table naming models the server does not register mis-accounts residency).
MODEL_SIZES = {
    # Refresh 2026-10-30 from GET /admin/api/models (estimated_size_formatted) — now 12 distinct byte-sets:
    # the 12 canonical served ids below. The 6 remaining hub-cache ids the engine registers are ALIASES of
    # these same bytes (double-count risk), and clef-flash is parked/never-loaded - both are deliberately
    # excluded (D-3210). MEASURED 2026-10-30: GET /v1/models returns 18 ids = 12 canonical + 6 aliases.
    # Receipt (2026-10-20): MiniCPM5 1.38 · Ornith-1.5-35B 12.08 · Ornith-1.5-9B 9.30 · Phi-4-mini 3.99 (pinned)
    #           Qwen3-Coder-30B 16.80 · Qwen3.8-27B 15.70 · gemma-4-E4B 6.68 · gpt-oss-20b 11.81.
    # Qwen3.8-27B-MTP4 15.93 added 2026-10-27 (same admin source, READ back this turn): the MTP head is the
    # base 15.70 GB checkpoint + its own 0.23 GB model-00004 shard, the 13 other shards are SYMLINKS into the
    # base. It is the hardware_profile.yaml `plan` role's model, so a size table without it mis-accounts residency.
    # THE THREE BRAIN CANDIDATES WERE MISSING (added 2026-10-30, BUG-1124): the table carried neither of the
    # Qwen3.6-35B-A3B artifacts nor Qwen3-4B, so 52.27 GB of served residency was unaccounted for — the exact
    # defect this table's own comment names. Values are the engine's estimate, read this turn, not disk bytes.
    # RETIRED 2026-10-31 (D-3268, owner word): the rows "Ornith-1.5-35B-A3B-REAP-19B": 12.08 and
    # "Ornith-1.5-9B-MLX-8bit": 9.30 are GONE with their bytes. An entry for an unserved id is the
    # BUG-1124 shape in reverse: a size table that cannot be wrong about a model it should not name.
    # Phantom/stale entries (Qwopus, Ornith-1.0, gemma-4-26B/31B/12b, Qwen2.5-Coder) removed — D-3109: a size
    # table that names models the server no longer registers declares nothing and mis-accounts residency.
    "MiniCPM5-2B-MLX": 1.38,
    "Phi-4-mini-instruct-8bit": 3.99,
    "Qwen3-4B-Instruct-2507-4bit": 2.21,
    "Qwen3-Coder-30B-A3B-Instruct-MLX-4bit": 16.80,
    "Qwen3.6-35B-A3B-6bit": 28.42,
    "Qwen3.6-35B-A3B-oQ4e-mtp": 21.64,
    "Qwen3.8-27B-MLX-4bit": 15.70,
    "Qwen3.8-27B-MTP4": 15.93,
    "gemma-4-E4B-it-MLX-4bit": 6.68,
    "gpt-oss-20b-MXFP4-Q8": 11.81,
    # RETIRED 2026-10-30 (owner word, this turn): "lmstudio-community--gemma-4-12B-it-MLX-4bit": 6.59 is GONE.
    # The engine no longer registers it, its 4-bit bytes are not on disk, and the 6.59 here was a DECLARED
    # number that resolved to nothing (D-3034). D-2788 rejected it on both axes; T-139/D-3013 retired its OptiQ
    # sibling. A size entry for an id the server does not serve mis-accounts residency, which is what this
    # table exists to do — so it is removed with its bytes, not left as a comment (BUG-1124).
}

BYTES_PER_GB = 1024 ** 3

# ── Achieved-state settling (MEASURED 2026-10-31, not chosen) ────────
# An unload is EVENTUALLY CONSISTENT: the POST returns HTTP 200 in 2-4 ms while the model stays resident until
# the pool releases it. Two load→unload cycles on MiniCPM5-2B-MLX settled at 0.645 s and 0.641 s; the read-back
# immediately after the POST still reported loaded=True. A single instant read therefore manufactures a FALSE
# FAILURE on a correct unload — which is why the confirmation below POLLS to a deadline instead of reading once.
# The deadline is 30x the measured settle time so a busy pool is not mistaken for a broken one, and exceeding it
# is reported UNVERIFIED (answerable) rather than as a failure of the engine or of this tool.
# 2026-10-31: these two live in config/pipeline_config.yaml#services.omlx.lazyload and are read by
# pipeline_paths.required (registered in pipeline/config_audit.py), because they are policy knobs and a code
# literal is what T-206/D-2644 counts as undeclared drift. The MEASUREMENT that fixes the value stands:
STATE_SETTLE_TIMEOUT_S = OMLX_LAZYLOAD_SETTLE_TIMEOUT_S
STATE_POLL_INTERVAL_S = OMLX_LAZYLOAD_POLL_INTERVAL_S

# ── Model last-used timestamps (in-memory hint, resets on restart) ───
# A HINT, never the authority: the engine's own `last_access` is read alongside it (see _last_activity).
_last_used: dict[str, float] = {}


class EngineStateUnavailable(RuntimeError):
    """The engine's per-model record could not be read, so no achieved state can be verified (C16)."""


@dataclasses.dataclass(frozen=True)
class EngineState:
    """One read of /admin/api/models: what is LOADED, what is PINNED, and each model's size reading.

    WHY one immutable read instead of four helper calls (D-2642): verification, the idle scan, the reset and
    --status must all speak about the same instant. Four separate reads can disagree mid-flight and turn a
    correct decision into an incorrect report.
    """

    records: dict[str, dict[str, Any]]
    loaded: frozenset[str]
    pinned: frozenset[str]

    def last_access(self, model: str) -> float | None:
        """The engine's own last-access epoch seconds for `model`, or None when it recorded none."""
        raw = (self.records.get(model) or {}).get("last_access")
        return float(raw) if isinstance(raw, (int, float)) else None

    def size_gb(self, model: str) -> float:
        """Resident GB when loaded, else the engine's estimate, else the declared fallback table."""
        record = self.records.get(model) or {}
        for key in ("actual_size", "estimated_size"):
            value = record.get(key)
            if isinstance(value, (int, float)) and value > 0:
                return round(float(value) / BYTES_PER_GB, 2)
        return float(MODEL_SIZES.get(model, 0.0))


def _api_get(url: str) -> dict:
    """GET OMLX API, return JSON (D2410: auth header — /v1/models requires key)."""
    req = urllib.request.Request(
        url,
        headers={"Content-Type": "application/json",
                 "Authorization": f"Bearer {OMLX_API_KEY}"},
    )
    with urllib.request.urlopen(req, timeout=10) as resp:
        return json.loads(resp.read())


def _api_post(url: str, data: dict = None) -> dict:
    """POST to OMLX API (D2410: auth header)."""
    body = json.dumps(data or {}).encode()
    req = urllib.request.Request(
        url, data=body,
        headers={"Content-Type": "application/json",
                 "Authorization": f"Bearer {OMLX_API_KEY}"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read())


def read_engine_state() -> EngineState:
    """Read the engine's per-model record — the sole authority on loaded state, pin state and sizes.

    Raises EngineStateUnavailable instead of returning an empty state. An empty state is indistinguishable
    from "nothing is loaded", which is the fail-OPEN direction for a daemon whose job is to evict models: it
    would report a clean baseline for an engine it never reached (C16, D-2644).
    """
    try:
        payload = _api_get(OMLX_ADMIN_MODELS_URL)
    except Exception as exc:
        raise EngineStateUnavailable(f"cannot read {OMLX_ADMIN_MODELS_URL}: {exc}") from exc
    raw = payload.get("models")
    if not isinstance(raw, list):
        raise EngineStateUnavailable(f"{OMLX_ADMIN_MODELS_URL} returned no 'models' list")
    records = {str(r.get("id")): r for r in raw if isinstance(r, dict) and r.get("id")}
    if not records:
        raise EngineStateUnavailable(f"{OMLX_ADMIN_MODELS_URL} returned zero model records")
    return EngineState(
        records=records,
        loaded=frozenset(m for m, r in records.items() if r.get("loaded") is True),
        pinned=frozenset(m for m, r in records.items() if r.get("pinned") is True),
    )


def protected_models(state: EngineState | None = None) -> frozenset[str]:
    """Models that must never be auto-unloaded: the engine's own pins UNION the declared floor (H11).

    A disagreement is PRINTED rather than silently resolved, so a pin that exists in only one home is visible
    on the next run instead of surfacing as an evicted model.
    """
    try:
        current = state if state is not None else read_engine_state()
    except EngineStateUnavailable as exc:
        print(f"  ⚠️  pin set limited to the declared floor: {exc}")
        return frozenset(PINNED_MODELS)
    engine_only = current.pinned - PINNED_MODELS
    declared_only = PINNED_MODELS - current.pinned
    if engine_only:
        print(f"  ℹ️  pinned in the engine only (honoured): {', '.join(sorted(engine_only))}")
    if declared_only:
        print(f"  ℹ️  declared here, not pinned by the engine (honoured anyway): {', '.join(sorted(declared_only))}")
    return frozenset(PINNED_MODELS | set(current.pinned))


def get_health() -> dict[str, Any]:
    """Return the authoritative OMLX /health payload (no auth required).

    D2453/ext-audit #14: /v1/models returns the FULL catalog, so a catalog sum over-reported "41.2GB loaded".
    Ground truth for TOTALS is /health → engine_pool.loaded_count + current_model_memory (bytes); ground truth
    for WHICH models is /admin/api/models.

    Raises EngineStateUnavailable rather than returning {} (C16): an empty payload used to reach --status as
    "no data" and silently downgrade a reading into an estimate.
    """
    try:
        req = urllib.request.Request(OMLX_HEALTH_URL)
        with urllib.request.urlopen(req, timeout=10) as resp:
            return json.loads(resp.read())
    except Exception as exc:
        raise EngineStateUnavailable(f"cannot read {OMLX_HEALTH_URL}: {exc}") from exc


def catalog_models() -> dict[str, float]:
    """The REGISTERED catalog (/v1/models) — names only, NOT load state (D2453/ext-audit #14)."""
    try:
        data = _api_get(OMLX_MODELS_URL)
    except Exception as exc:
        raise EngineStateUnavailable(f"cannot read {OMLX_MODELS_URL}: {exc}") from exc
    return {str(m.get("id")): float(MODEL_SIZES.get(str(m.get("id")), 0.0)) for m in data.get("data", [])}


def get_loaded_models() -> dict[str, float]:
    """{id: resident GB} for the models the engine reports as LOADED.

    The name was always TRUE-INTENT and, until this fix, FALSE-IN-FACT: it returned the catalog, which is the
    41.2 GB over-report of D2453/ext-audit #14. The catalog reader is now catalog_models(); anything that
    genuinely wants "which models are loaded" gets an answer that resolves to the engine's `loaded` flag.
    """
    state = read_engine_state()
    return {model: state.size_gb(model) for model in sorted(state.loaded)}


def get_memory_usage() -> float:
    """Resident GB actually held by loaded models (engine `actual_size`, never a catalog estimate)."""
    return round(sum(get_loaded_models().values()), 2)


def _confirm(model: str, want_loaded: bool) -> bool:
    """Verify the engine's ACHIEVED state for one model, polling to a declared deadline; never a blind success.

    R5 57c0f09bd3ef37d0 / H10: a 200 from an unload is a REQUEST, not an achieved state, and a load request
    that returned an error may still have admitted the model. Both directions are therefore read back, and a
    read that fails is reported UNVERIFIED — which is answerable, unlike a success message nobody checked.

    WHY polling and not one read: MEASURED 2026-10-31 — the unload POST returns in 2-4 ms and the pool releases
    the model ~0.64 s later, so an instant read reports a correct unload as `loaded=True`. The deadline lives
    in STATE_SETTLE_TIMEOUT_S (30x that reading), and `is_loading` is treated as "not settled yet" so a model
    that is still admitting is never reported as loaded or unloaded before the pool says so.
    """
    deadline = time.monotonic() + STATE_SETTLE_TIMEOUT_S
    while True:
        try:
            state = read_engine_state()
        except EngineStateUnavailable as exc:
            print(f"  ❓ {model}: UNVERIFIED — {exc}")
            return False
        is_loaded = model in state.loaded
        is_admitting = bool((state.records.get(model) or {}).get("is_loading"))
        if is_loaded == want_loaded and not is_admitting:
            return True
        if time.monotonic() >= deadline:
            print(f"  ❌ {model}: after {STATE_SETTLE_TIMEOUT_S:.0f}s the engine still reports "
                  f"loaded={is_loaded} is_loading={is_admitting}, expected loaded={want_loaded}")
            return False
        time.sleep(STATE_POLL_INTERVAL_S)


def load_model(model: str, warm_seconds: int = 0) -> bool:
    """Pre-load a model; True only when the engine confirms it is LOADED.

    WHY a completion request: /v1/chat/completions is the endpoint that admits a model into the pool, and
    max_tokens=1 is the cheapest request that does it.

    `warm_seconds` is the --warm contract ("hold it hot, then return"). It used to be ACCEPTED AND IGNORED —
    a declared parameter with no effect, which is the D-3034 shape inside a single function signature.
    """
    url = f"{OMLX_URL}/v1/chat/completions"
    payload = {
        "model": model,
        "messages": [{"role": "user", "content": "OK"}],
        "max_tokens": 1,
        "temperature": 0.0,
    }
    try:
        _api_post(url, payload)
    except Exception as exc:
        print(f"  ❌ Could not load {model}: {exc}")
        return False
    if not _confirm(model, True):
        return False
    _last_used[model] = time.time()
    try:
        size = read_engine_state().size_gb(model)
    except EngineStateUnavailable:
        size = float(MODEL_SIZES.get(model, 0.0))
    print(f"  🔺 Loaded (verified): {model} ({size}GB resident)")
    if warm_seconds and warm_seconds > 0:
        print(f"  ⏳ holding warm for {warm_seconds}s")
        time.sleep(warm_seconds)
    return True


def unload_model(model: str) -> bool:
    """Unload a single model; True only when the engine confirms it is NO LONGER loaded."""
    url = f"{OMLX_URL}/v1/models/{model}/unload"
    try:
        _api_post(url)
    except urllib.error.HTTPError as exc:
        if exc.code == 400:
            # "already unloaded" is an achieved state, not a failure — and it is still READ BACK, because a
            # 400 is the server's claim about itself, not an observation (H10).
            if _confirm(model, False):
                print(f"  ⚪ {model}: already unloaded (verified)")
                _last_used.pop(model, None)
                return True
            return False
        if exc.code == 507:
            print(f"  ⚠️  {model}: cannot unload (memory pressure, HTTP 507)")
        else:
            print(f"  ❌ {model}: HTTP {exc.code}")
        return False
    except Exception as exc:
        print(f"  ❌ {model}: {exc}")
        return False
    if not _confirm(model, False):
        return False
    _last_used.pop(model, None)
    print(f"  🔻 Unloaded (verified): {model}")
    return True


def reset_to_baseline() -> bool:
    """Unload every non-protected loaded model, then report the VERIFIED resulting baseline."""
    try:
        state = read_engine_state()
    except EngineStateUnavailable as exc:
        print(f"  ❌ reset refused — {exc}")
        return False
    keep = protected_models(state)
    targets = sorted(state.loaded - keep)
    if not targets:
        print("  ✅ nothing to unload — only protected models are resident")
    for model in targets:
        unload_model(model)
    try:
        after = read_engine_state()
    except EngineStateUnavailable as exc:
        print(f"  ❓ reset UNVERIFIED — {exc}")
        return False
    still = sorted(after.loaded - keep)
    if still:
        print(f"  ❌ reset incomplete — still loaded: {', '.join(still)}")
        return False
    baseline = sum(after.size_gb(model) for model in after.loaded)
    resident = ", ".join(sorted(after.loaded)) or "none"
    print(f"\n✅ Reset verified. Baseline {baseline:.2f}GB resident: {resident}")
    return True


def mark_used(model: str):
    """Call this after a model serves a request to update its local last-used hint."""
    _last_used[model] = time.time()


def _last_activity(model: str, state: EngineState) -> float | None:
    """Most recent evidence that `model` was used, or None when there is none.

    The engine's own `last_access` is read alongside the in-memory hint for one reason: `_last_used` is
    IN-MEMORY and resets whenever this process restarts, so a restarted daemon would read every model as
    "idle for ~1.8 billion seconds" and evict the lot on its first pass — H10 one restart later. Taking the
    max keeps the hint able to say "more recent", never "older".
    """
    seen = [t for t in (_last_used.get(model), state.last_access(model)) if isinstance(t, (int, float))]
    return max(seen) if seen else None


def unload_idle(idle_timeout: int = 300) -> list[str]:
    """Unload non-protected models idle longer than `idle_timeout`; return the ids VERIFIED unloaded.

    Only LOADED models are candidates: the catalog is not load state, and iterating it (the H10 defect) made
    the first daemon pass evict every non-pinned model the server merely registers. A loaded model with no
    observed activity is NEVER evicted either — "we never saw this model used" is not evidence that it is idle.
    """
    try:
        state = read_engine_state()
    except EngineStateUnavailable as exc:
        print(f"  ❓ idle scan skipped — {exc}")
        return []
    keep = protected_models(state)
    now = time.time()
    unloaded: list[str] = []
    for model in sorted(state.loaded - keep):
        last = _last_activity(model, state)
        if last is None:
            print(f"  ⏸  {model}: loaded, no observed activity → not evicted (never evict what we did not observe)")
            continue
        idle = now - last
        if idle <= idle_timeout:
            continue
        print(f"  ⏰ {model}: idle for {idle:.0f}s → unloading")
        if unload_model(model):
            unloaded.append(model)
    return unloaded


def daemon(idle_timeout: int = 300, check_interval: int = 30):
    """Supervise: unload idle models on an interval, surviving (and reporting) engine outages.

    The loop does not re-raise EngineStateUnavailable because outliving a transient outage is its entire
    purpose — but it is not silent: every failed cycle names its reason on stderr, and unload_idle() returns
    only ids it VERIFIED, so a failed cycle can never be counted as work done (C16).
    """
    print(f"🔁 Lazy-load daemon started (idle_timeout={idle_timeout}s, check={check_interval}s)")
    print(f"   Pinned floor: {', '.join(sorted(PINNED_MODELS))} (+ engine pins, read each cycle)")
    try:
        while True:
            try:
                done = unload_idle(idle_timeout)
                report = f"{len(done)} verified unloaded" if done else "nothing idle"
                print(f"  · cycle done: {report}", flush=True)
            except KeyboardInterrupt:
                raise
            except Exception as exc:  # C16: report loudly and keep supervising
                print(f"  ❌ cycle failed: {type(exc).__name__}: {exc}", file=sys.stderr, flush=True)
            time.sleep(check_interval)
    except KeyboardInterrupt:
        print("\n👋 Daemon stopped")


# ── CLI ───────────────────────────────────────────────────────────────
def _cmd_status() -> int:
    """Print the measured engine state; exit 2 when it cannot be measured (never a fallback that looks real)."""
    try:
        state = read_engine_state()
    except EngineStateUnavailable as exc:
        print(f"❌ status UNMEASURED — {exc}", file=sys.stderr)
        return 2
    pool: dict[str, Any] = {}
    try:
        pool = get_health().get("engine_pool", {}) or {}
    except EngineStateUnavailable as exc:
        print(f"⚠️  /health unavailable ({exc}) — counts below are from /admin/api/models alone", file=sys.stderr)
    mem = pool.get("current_model_memory")
    print("🔥 OMLX engine pool:")
    print(f"   loaded models : {len(state.loaded)}/{len(state.records)}"
          f" (engine /health: {pool.get('loaded_count', 'n/a')} of {pool.get('model_count', 'n/a')})")
    if isinstance(mem, (int, float)):
        print(f"   loaded memory : {mem / BYTES_PER_GB:.2f} GB (RSS-level, /health)")
    print(f"   protected      : {', '.join(sorted(protected_models(state)))}")
    for name in sorted(state.loaded):
        print(f"     🔥 LOADED {name}: {state.size_gb(name)}GB resident")
    resident_but_unloaded = sorted(set(state.records) - state.loaded)
    print(f"   registered, not loaded: {len(resident_but_unloaded)}")
    for name in resident_but_unloaded:
        print(f"       · {name}: {state.size_gb(name)}GB est")
    return 0


def main() -> int:
    """Parse the CLI, dispatch one action, and return its measured exit code."""
    parser = argparse.ArgumentParser(description="OMLX Lazy-Load Protocol")
    parser.add_argument("--load", help="Pre-load a model")
    parser.add_argument("--unload", help="Unload a model")
    parser.add_argument("--reset", action="store_true", help="Unload all non-pinned models")
    parser.add_argument("--status", action="store_true", help="Show current model state")
    parser.add_argument("--daemon", action="store_true", help="Run as daemon")
    parser.add_argument("--idle-timeout", type=int, default=300,
                        help="Idle seconds before auto-unload (default: 300)")
    parser.add_argument("--check-interval", type=int, default=30,
                        help="Daemon check interval (default: 30s)")
    parser.add_argument("--warm", type=int, default=0,
                        help="Seconds to hold the model hot after a verified load")

    args = parser.parse_args()

    if args.status:
        return _cmd_status()

    if args.daemon:
        daemon(args.idle_timeout, args.check_interval)
        return 0

    if args.reset:
        return 0 if reset_to_baseline() else 1

    if args.load:
        return 0 if load_model(args.load, args.warm) else 1

    if args.unload:
        return 0 if unload_model(args.unload) else 1

    parser.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
