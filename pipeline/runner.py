"""
runner.py — Unified Pipeline Runner (D2061, D2120).
====================================================
Authority: D2120 | CONSTITUTION.md §2 (8-stage pipeline)

Single entry point for the entire Maxwell OS knowledge extraction pipeline.
Handles: stage ordering, resume, progress, error recovery, configuration.

Usage:
    python pipeline/runner.py                       # Full pipeline, latest run_id
    python pipeline/runner.py --domain pricing      # Single domain
    python pipeline/runner.py --smoke               # Fast smoke test
    python pipeline/runner.py --resume-from 2       # Resume after crash (stage ids are numeric: 0, 0.5, 1, 1.3, 1.5, 2, 4, 5, 6)
    python pipeline/runner.py --stages 0,1,1.5      # Specific stages only
    python pipeline/runner.py --quality fast        # Quality tier (C28)
    python pipeline/runner.py --books 10            # Limit books
    python pipeline/runner.py --dry-run             # Show what would run

Architecture: 8 stages (Stage 3 REMOVED per D2120)
    Stage 0:    Convert EPUB/PDF → MD
    Stage 0.5:  Extract metadata (author, title, year)
    Stage 1:    Chunk MD → segments
    Stage 1.3:  Regex pre-filter segments
    Stage 1.5:  FAISS cosine cluster (R-NN, D2120)
    Stage 2:    Convergent extract (Qwen3-Coder-30B)
    Stage 4:    Classify + format + lightweight dedup (GPT-OSS-20B)
    Stage 5:    Verify (DeBERTa-v3-large NLI, DeBERTa-only)
    Stage 6:    Commit (SQLite + Parquet)
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

# Project root (runner.py lives in pipeline/)
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_PROJECT_ROOT))


# ── D2339: pre-parse --run-id BEFORE importing pipeline_paths ──────────────
# pipeline_paths caches get_run_id() on first call, and runner's STAGES /
# _RESUME_MARKER materialize that id at module import time. Previously argparse
# set MAXWELL_RUN_ID only inside main(), AFTER those module-level constants were
# already built with the default "latest" id — so `runner.py --run-id corpus-X`
# silently wrote into the latest/ run dir. Pre-parse argv so the run id is
# correct before any run-scoped path is constructed.
def _pre_parse_run_id(argv: list[str]) -> None:
    for i, a in enumerate(argv):
        if a == "--run-id" and i + 1 < len(argv):
            os.environ["MAXWELL_RUN_ID"] = argv[i + 1]
            return
        if a.startswith("--run-id="):
            os.environ["MAXWELL_RUN_ID"] = a.split("=", 1)[1]
            return


_pre_parse_run_id(sys.argv)


from pipeline.atomic_io import (  # noqa: E402
    write_text_atomic,  # C6: one home for crash-safe text writes
)
from pipeline.pipeline_paths import (  # noqa: E402
    CHECKPOINT_DIR,
    PAUSED_EXIT_CODE,
    PIPELINE_COMMIT,
    S6_DIR,
    S13_DIR,
    SCHEMA_VERSION,
    STAGE1_5_CHECKPOINT,
    STAGE_CHECKPOINTS,
    get_run_id,
)

# ── Stage Registry ────────────────────────────────────────────────────────

STAGES: dict[str, dict[str, Any]] = {
    "0": {
        "name": "Convert (EPUB/PDF → MD)",
        "script": "pipeline/stage0_convert.py",
        "checkpoint": STAGE_CHECKPOINTS.get(0),
        "can_parallelize": True,
        "depends_on": None,
    },
    "0.5": {
        "name": "Extract Metadata",
        "script": "pipeline/stage0_5_extract_metadata.py",
        "checkpoint": CHECKPOINT_DIR / "book_metadata.jsonl",  # D2186: matches script's actual cache path (global, content-hash keyed)
        "can_parallelize": True,
        "depends_on": "0",
    },
    "1": {
        "name": "Chunk (MD → Segments)",
        "script": "pipeline/stage1_chunk.py",
        "checkpoint": STAGE_CHECKPOINTS.get(1),
        "can_parallelize": True,
        "depends_on": "0.5",
    },
    "1.3": {
        "name": "Regex Pre-filter",
        "script": "pipeline/stage1_3_prefilter.py",
        "checkpoint": S13_DIR / get_run_id() / "checkpoint.jsonl",  # D2134: self-contained
        "can_parallelize": False,
        "depends_on": "1",
        # D2327: prefilter defaults to dry-run — pass --in-place so structural
        # garbage is actually filtered before S1.5 (was a silent no-op).
        "args": ["--in-place"],
    },
    "1.5": {
        "name": "FAISS Cluster (R-NN)",
        "script": "pipeline/stage1_5_embed_cluster.py",
        "checkpoint": STAGE1_5_CHECKPOINT,  # D2134: self-contained
        "can_parallelize": False,
        "depends_on": "1.3",
    },
    "2": {
        "name": "Convergent Extract (Qwen3-Coder-30B)",
        "script": "pipeline/stage2_extract.py",
        "checkpoint": STAGE_CHECKPOINTS.get(2),
        "can_parallelize": False,
        "depends_on": "1.5",
        "llm_bound": True,
    },
    "4": {
        "name": "Classify + Format (GPT-OSS-20B)",
        "script": "pipeline/stage4_merge.py",
        "checkpoint": STAGE_CHECKPOINTS.get(4),
        "can_parallelize": False,
        "depends_on": "2",
        "llm_bound": True,
    },
    "5": {
        "name": "Verify (DeBERTa-v3-large NLI)",
        "script": "pipeline/stage5_verify.py",
        "checkpoint": STAGE_CHECKPOINTS.get(5),
        "can_parallelize": False,
        "depends_on": "4",
        "llm_bound": True,
    },
    "6": {
        "name": "Commit (SQLite + Parquet)",
        "script": "pipeline/stage6_commit.py",
        "checkpoint": STAGE_CHECKPOINTS.get(6),
        "can_parallelize": False,
        "depends_on": "5",
    },
    "6b": {
        "name": "Anytype Push Prep (Domain Subfolders)",
        "script": "pipeline/stage6b_anytype_push.py",
        "checkpoint": S6_DIR / get_run_id() / "anytype_push" / "push_stats.json",
        "can_parallelize": False,
        "depends_on": "6",
    },
    "6c": {
        "name": "Obsidian Export (Markdown Vault)",
        "script": "pipeline/stage6c_obsidian_export.py",
        "checkpoint": S6_DIR / get_run_id() / "obsidian_vault" / ".obsidian_export.json",
        "can_parallelize": False,
        "depends_on": "6",
    },
}

STAGE_ORDER: list[str] = ["0", "0.5", "1", "1.3", "1.5", "2", "4", "5", "6", "6b", "6c"]


# ── Resume marker ──────────────────────────────────────────────────────────

# D2184: Resume marker is now run-scoped (was global CHECKPOINT_DIR / "pipeline_resume.json")
# Each run_id gets its own resume state — no cross-run contamination.
_RESUME_MARKER: Path = CHECKPOINT_DIR / get_run_id() / "pipeline_resume.json"


def _write_resume_marker(stage_id: str, *, paused: bool = False) -> None:
    """Write pipeline resume state for crash recovery.

    Called after each successful stage and on SIGINT (paused=True).
    The runner reads this on startup to auto-resume from the last completed stage.
    """
    _RESUME_MARKER.parent.mkdir(parents=True, exist_ok=True)
    import json as _json
    state: dict[str, Any] = {
        "last_stage": stage_id,
        "paused": paused,
        "run_id": get_run_id(),
        "timestamp": time.time(),
    }
    write_text_atomic(_RESUME_MARKER, _json.dumps(state))  # C6: a truncated marker is a lost resume point


def _clear_resume_marker() -> None:
    """Clear resume marker after successful full run."""
    if _RESUME_MARKER.exists():
        _RESUME_MARKER.unlink()


# ── Resume-validity manifest (D2329) ───────────────────────────────────────

def _manifest_path(stage_id: str) -> Path:
    """Sidecar manifest path for a stage's checkpoint (<checkpoint>.manifest.json)."""
    ckpt = STAGES.get(stage_id, {}).get("checkpoint")
    if ckpt is None:
        return Path(str(_RESUME_MARKER) + f".s{stage_id}.manifest.json")
    return Path(str(ckpt) + ".manifest.json")


def _checkpoint_sha256(ckpt: Path) -> str:
    """SHA-256 of a checkpoint file's content (empty string for dirs/missing)."""
    if not ckpt.exists() or ckpt.is_dir():
        return ""
    h = hashlib.sha256()
    with open(ckpt, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _checkpoint_record_count(ckpt: Path) -> int:
    """Count non-empty lines in a JSONL checkpoint (0 for non-JSONL/dirs/missing)."""
    if not ckpt.exists() or ckpt.is_dir():
        return 0
    if ckpt.suffix != ".jsonl":
        return 0
    count = 0
    with open(ckpt, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                count += 1
    return count


def _write_checkpoint_manifest(stage_id: str, *, outcome: str = "SUCCESS") -> None:
    """Write a D2329 resume-validity manifest for a stage that has REACHED its end.

    Records the checkpoint content hash + record count + status=COMPLETE so a
    later resume can prove the checkpoint is the one this stage actually produced
    (existence alone is insufficient — a corrupt/pretty-printed file must not
    count as completed).

    BUG-1613 — WHY ``status`` STAYS "COMPLETE" FOR AN EXIT-2 RUN, AND ``outcome`` EXISTS. Stage 4's DESIGNED
    conditional success is exit **2** (D2338: some clusters failed, within ``max_failed_ratio``). Such a run
    REACHED S4 and its checkpoint IS the final artifact of that run — so it must be RECORDED, which is what this
    manifest is for. But it must not be recorded as an unqualified success, and it must not become
    un-resumable: ``_checkpoint_is_valid`` gates on ``status == "COMPLETE"``, so writing anything else here would
    make a later resume treat a real S4 checkpoint as invalid and re-run the whole stage — BUG-636's 27 h hazard,
    re-created from the opposite side. Recording and ADVANCING are two different questions; this manifest answers
    the first, ``_run_stage``'s return value answers the second, and exit 2 answers them differently.
    """
    ckpt = STAGES.get(stage_id, {}).get("checkpoint")
    manifest: dict[str, Any] = {
        "run_id": get_run_id(),
        "stage_id": stage_id,
        "pipeline_commit": PIPELINE_COMMIT,
        "schema_version": SCHEMA_VERSION,
        "status": "COMPLETE",
        "outcome": outcome,
        "checkpoint": str(ckpt) if ckpt is not None else None,
        "checkpoint_sha256": _checkpoint_sha256(ckpt) if ckpt is not None else "",
        "record_count": _checkpoint_record_count(ckpt) if ckpt is not None else 0,
        "timestamp": time.time(),
    }
    # C6: the manifest is what STOPS a stage being re-run, so it must be at least as crash-safe as the
    # checkpoint it protects. A truncated manifest parses as invalid and costs the whole stage (BUG-636's
    # hazard, reached through the manifest instead of the sidecars).
    write_text_atomic(_manifest_path(stage_id), json.dumps(manifest, indent=2))


def _checkpoint_is_valid(stage_id: str) -> bool:
    """True only if a checkpoint exists AND its manifest proves it COMPLETE + unmodified.

    D2329: existence is not validity. A checkpoint without a manifest, or whose
    manifest hash disagrees with the current content (corrupt/regenerated/stale),
    is treated as incomplete so the stage is re-run.
    """
    ckpt = STAGES.get(stage_id, {}).get("checkpoint")
    if ckpt is None or not ckpt.exists():
        return False
    mp = _manifest_path(stage_id)
    if not mp.exists():
        return False
    try:
        manifest = json.loads(mp.read_text(encoding='utf-8'))
    except Exception:
        return False
    if manifest.get("status") != "COMPLETE":
        return False
    if manifest.get("run_id") != get_run_id():
        return False
    stored_hash = manifest.get("checkpoint_sha256", "")
    return stored_hash == _checkpoint_sha256(ckpt)


# ── Runner ────────────────────────────────────────────────────────────────

def find_resume_point(resume_from: str | None = None) -> str | None:
    """Determine which stage to resume from.

    If resume_from is specified, use it. Otherwise scan checkpoints
    and find the first incomplete stage.
    """
    if resume_from:
        if resume_from not in STAGES:
            print(f"❌ Unknown stage: {resume_from}")
            print(f"   Valid stages: {', '.join(STAGE_ORDER)}")
            sys.exit(1)
        return resume_from

    # Auto-detect: find first stage whose checkpoint is NOT valid (D2329).
    # Existence alone is insufficient — a corrupt/pretty-printed checkpoint, or
    # one whose manifest hash disagrees, is treated as incomplete and re-run.
    for stage_id in STAGE_ORDER:
        if not _checkpoint_is_valid(stage_id):
            return stage_id

    # All checkpoints are valid+COMPLETE — resume from last stage (re-run it)
    return STAGE_ORDER[-1]


def _get_stage_timeout(stage_id: str) -> float | None:
    """D2269: Get per-stage timeout from pipeline_config.yaml.

    Timeout keys in config match runner's STAGES dict keys (e.g., "2", "4").
    S2 extraction timeout = null (unlimited) for long full-corpus runs.
    All other stages default to 3600s (60 min) if not configured.

    Returns:
        Timeout in seconds (float), or None for unlimited.
    """
    import yaml as _yaml_timeout
    _config_path = _PROJECT_ROOT / "config" / "pipeline_config.yaml"
    try:
        with open(_config_path, encoding='utf-8') as _f:
            _cfg = _yaml_timeout.safe_load(_f) or {}
        _timeouts = _cfg.get("stages", {}).get("timeouts", {})
        # Direct key lookup — config keys match STAGES dict keys (C12: no hardcoded mapping)
        return _timeouts.get(stage_id, 3600.0)
    except Exception as e:
        print(f"   ⚠️  runner: stages.timeouts unreadable ({type(e).__name__}: {e}) — fallback 3600s (C16)", file=sys.stderr)
        return 3600.0  # fallback default


def _get_preflight_timeout() -> float:
    """BUG-606: Preflight watchdog timeout must exceed the watchdog restart cycle.

    Watchdog restart worst case = kill (10s) + sleep(3s) + RESTART_WAIT_SECS (30s) ≈ 43s.
    A hardcoded 30s preflight aborts the LLM-bound stage mid-restart. Read from config
    (run.preflight_timeout_sec, default 90s) so the preflight waits for a restart to finish.
    """
    import yaml as _yaml_pf
    try:
        with open(_PROJECT_ROOT / "config" / "pipeline_config.yaml", encoding="utf-8") as _f:
            _cfg = _yaml_pf.safe_load(_f) or {}
        return float(_cfg.get("run", {}).get("preflight_timeout_sec", 90.0))
    except Exception as e:
        print(f"   ⚠️  runner: run.preflight_timeout_sec unreadable ({type(e).__name__}: {e}) — fallback 90s (C16)", file=sys.stderr)
        return 90.0


def _get_python_bin() -> str:
    """BUG-607: canonical interpreter for stage subprocesses + preflight.

    The runner previously hardcoded bare "python3", which resolves via PATH and
    thus drifts between shells: login zsh resolves to conda base (miniforge3),
    non-login shells resolve to the Python.org framework 3.12. datasketch was
    installed only in the framework env, so S2 raised ModuleNotFoundError under
    the login shell (the user's actual launch env). Pin the interpreter in config
    (run.python_bin, C12); fall back to sys.executable if unset/empty.
    """
    import yaml as _yaml_pybin
    try:
        with open(_PROJECT_ROOT / "config" / "pipeline_config.yaml", encoding="utf-8") as _f:
            _cfg = _yaml_pybin.safe_load(_f) or {}
        _pin = str(_cfg.get("run", {}).get("python_bin", "") or "").strip()
        if _pin:
            return _pin
    except Exception as e:
        print(f"   ⚠️  runner: run.python_bin unreadable ({type(e).__name__}: {e}) — fallback sys.executable (C16)", file=sys.stderr)
    return sys.executable


def run_stage(
    stage_id: str,
    *,
    smoke: bool = False,
    skip_llm: bool = False,
    fast_model: str | None = None,
    domain: str | None = None,
    books: int | None = None,
    quality: str = "balanced",
    dry_run: bool = False,
) -> bool:
    """Execute a single pipeline stage via subprocess.

    Returns:
        True if stage completed successfully, False otherwise.
    """
    stage = STAGES[stage_id]
    script = _PROJECT_ROOT / stage["script"]

    if not script.exists():
        print(f"   ⚠️  Script not found: {script}")
        return False

    cmd = [_get_python_bin(), str(script), *stage.get("args", [])]
    env = {}

    # Build environment overrides
    if smoke:
        env["MAXWELL_RUN_ID"] = "smoke"
    if skip_llm and stage.get("llm_bound"):
        env["MAXWELL_SKIP_LLM"] = "1"
    if fast_model and stage.get("llm_bound") and stage_id == "2":
        env["MAXWELL_FAST_MODEL"] = fast_model
    if domain:
        env["MAXWELL_DOMAIN"] = domain
    if books:
        env["MAXWELL_BOOK_LIMIT"] = str(books)
    if quality:
        env["MAXWELL_QUALITY"] = quality

    if dry_run:
        env_str = " ".join(f"{k}={v}" for k, v in env.items())
        print(f"   [DRY RUN] {env_str} {script.name}")
        return True

    # ── D2136: Preflight health check before LLM-bound stages ──────────
    if stage.get("llm_bound") and not skip_llm:
        print("   🔍 Preflight: checking OMLX health...")
        try:
            watchdog = _PROJECT_ROOT / "pipeline" / "omlx_watchdog.py"
            preflight = subprocess.run(
                [_get_python_bin(), str(watchdog), "--pre-stage"],
                cwd=str(_PROJECT_ROOT),
                capture_output=True,
                timeout=_get_preflight_timeout(),
            )
            # BUG-608: watchdog returns 0=OK, 1=restarted(recovered), 2=error. rc==1 means OMLX
            # was unhealthy and the watchdog successfully restarted it (waited RESTART_WAIT_SECS).
            # Treat as RECOVERED (not DOWN) — re-verify once, then proceed. Only rc==2 aborts.
            if preflight.returncode == 1:
                print("   🔄 OMLX restarted (recovered) — re-verifying health...")
                preflight = subprocess.run(
                    [_get_python_bin(), str(watchdog), "--pre-stage"],
                    cwd=str(_PROJECT_ROOT),
                    capture_output=True,
                    timeout=_get_preflight_timeout(),
                )
            if preflight.returncode == 2:
                if stage.get("llm_bound"):
                    print(f"   ❌ OMLX DOWN — LLM-bound stage {stage_id} cannot proceed")
                    print(f"   {preflight.stderr.decode()[-200:]}")
                    sys.exit(1)
                else:
                    print(f"   ⚠️  OMLX watchdog error (continuing — non-LLM stage): {preflight.stderr.decode()[-200:]}")
            elif preflight.returncode == 1:
                if stage.get("llm_bound"):
                    print(f"   ❌ OMLX failed to stabilize after restart — LLM-bound stage {stage_id} cannot proceed")
                    print(f"   {preflight.stderr.decode()[-200:]}")
                    sys.exit(1)
                else:
                    print("   ⚠️  OMLX still restarting (continuing — non-LLM stage)")
            else:
                print("   ✅ OMLX healthy")
        except Exception as e:
            if stage.get("llm_bound"):
                print(f"   ❌ Preflight check failed for LLM-bound stage {stage_id} ({e})")
                sys.exit(1)
            print(f"   ⚠️  Preflight check failed ({e}) — continuing (non-LLM stage)")

    # Run stage
    label = f"[Stage {stage_id}] {stage['name']}"
    print(f"\n{'─'*60}")
    print(f"▶ {label}")
    print(f"{'─'*60}")

    # D2269: Per-stage configurable timeout from pipeline_config.yaml
    # S2 (extraction) defaults to null (unlimited) for long full-corpus runs.
    # Other stages default to 3600s (60 min).
    stage_timeout = _get_stage_timeout(stage_id)

    start = time.time()
    try:
        result = subprocess.run(
            cmd,
            cwd=str(_PROJECT_ROOT),
            env={**__import__("os").environ, **env},
            capture_output=False,
            timeout=stage_timeout,
        )
        elapsed = time.time() - start

        if result.returncode == 0:
            print(f"✅ {label} — {elapsed:.1f}s")
            # ── D2136: Write resume marker after successful stage ──────
            _write_resume_marker(stage_id)
            # ── D2329: Write resume-validity manifest (hash + count + COMPLETE) ──
            _write_checkpoint_manifest(stage_id)
            return True
        elif result.returncode == 2:
            # BUG-1613: exit 2 is a DESIGNED outcome (D2338 tolerant-failure), and until this branch existed the
            # manifest was written only for exit 0 — so a run that was tolerated-and-incomplete could never be
            # RECORDED as having reached its stage. Record it, do not advance it: returning False keeps the runner
            # from walking past an incomplete stage into S5, while the manifest proves what produced the checkpoint.
            print(f"⚠️  {label} — CONDITIONAL SUCCESS (exit 2, tolerated failures) — {elapsed:.1f}s "
                  f"— checkpoint RECORDED, NOT advancing")
            _write_checkpoint_manifest(stage_id, outcome="CONDITIONAL_SUCCESS")
            return False
        elif result.returncode == PAUSED_EXIT_CODE:
            # BUG-1644 (D-3273): the stage stopped ON PURPOSE — SIGINT/SIGTERM at a checkpoint boundary. Stage 4
            # emits this code from three places (the CRIBS pre-pass, the depth pre-pass, and the main classify loop)
            # after writing its sidecars, so "0 clusters lost" is what the run guarantees. Until this branch existed
            # the runner printed "FAILED (exit code 130)" and recorded a CRASH, so a deliberate pause and a real
            # failure were the same sentence — the 154 h wall / 5.3 h compute duty-cycle lesson one layer down,
            # where the thing misread was the run's own verdict.
            #
            # WHY NO RESUME MANIFEST IS WRITTEN HERE, and it is the whole design decision: the D2329 manifest is a
            # CLAIM that a stage FINISHED — `_checkpoint_is_valid` gates on `status == "COMPLETE"`, and a resume
            # therefore SKIPS a stage carrying one. Writing it for a pause would make an unfinished 15.5 h stage
            # read as done: BUG-636's 27 h hazard re-created by its own remedy, which is exactly the trap
            # BUG-1613 avoided on the exit-2 path by keeping `status: COMPLETE` and adding an `outcome` instead.
            # A pause has nothing to claim, so it claims nothing. The stage's OWN sidecars (.segids / .state.json /
            # .depth.json / .cribs.json — preserved on every non-zero exit by BUG-636) ARE the pause record, and
            # they are what the next run reads to continue where this one stopped.
            print(f"⏸️  {label} — PAUSED (exit {PAUSED_EXIT_CODE}, interrupt at a checkpoint boundary) — {elapsed:.1f}s "
                  f"— checkpoint + sidecars PRESERVED, NOT advancing")
            print("   resume by re-running the same command: the sidecars skip every unit already classified")
            return False
        else:
            print(f"❌ {label} — FAILED (exit code {result.returncode}) — {elapsed:.1f}s")
            return False
    except subprocess.TimeoutExpired:
        elapsed = time.time() - start
        print(f"⏰ {label} — TIMEOUT ({elapsed:.1f}s)")
        return False
    except KeyboardInterrupt:
        elapsed = time.time() - start
        print(f"\n⏸️  Pipeline paused at Stage {stage_id} ({elapsed:.1f}s)")
        _write_resume_marker(stage_id, paused=True)
        print(f"   Resume with: python pipeline/runner.py --resume-from {stage_id}")
        raise
    except Exception as e:
        elapsed = time.time() - start
        print(f"💥 {label} — ERROR: {e} — {elapsed:.1f}s")
        return False


def _check_version_consistency() -> None:
    """D2176: Verify all version sources agree before pipeline execution.

    version.yaml is the single source of truth for all version strings (D2169).
    This gate prevents objects from being stamped with conflicting schema_version
    values, which would break reproducibility and downstream schema validation.
    """
    import sys

    # D2182: Use _PROJECT_ROOT (not cwd) for version gate paths
    version_yaml_path: Path = _PROJECT_ROOT / "config" / "version.yaml"
    pipeline_config_path: Path = _PROJECT_ROOT / "config" / "pipeline_config.yaml"

    if not version_yaml_path.exists():
        print("⚠️  config/version.yaml not found — skipping version gate")
        return

    # Read version.yaml
    try:
        import yaml
        with open(version_yaml_path, encoding='utf-8') as f:
            vy = yaml.safe_load(f) or {}
    except Exception as e:
        print(f"⚠️  Cannot parse version.yaml ({e}) — skipping version gate")
        return

    expected_schema: str = str(vy.get("schema_version", "")).strip().strip("'\"")
    gate_enabled: bool = vy.get("version_gate_enabled", True)

    if not gate_enabled:
        print("   ℹ️  Version gate disabled in version.yaml")
        return

    if not expected_schema:
        print("⚠️  No schema_version in version.yaml — skipping version gate")
        return

    # Read pipeline_config.yaml
    violations: list[str] = []
    if pipeline_config_path.exists():
        try:
            with open(pipeline_config_path, encoding='utf-8') as f:
                pcy = yaml.safe_load(f) or {}
        except Exception as e:
            print(f"⚠️  Cannot parse pipeline_config.yaml ({e}) — skipping version gate")
            return

        cfg_schema = str(pcy.get("pipeline", {}).get("schema_version", "")).strip().strip("'\"")
        if cfg_schema and cfg_schema != expected_schema:
            violations.append(
                f"pipeline_config.yaml → schema_version: '{cfg_schema}' "
                f"(expected '{expected_schema}' from version.yaml)"
            )

    if violations:
        print("\n" + "=" * 70)
        print("❌ VERSION GATE FAILED — pipeline refuses to run")
        print("=" * 70)
        for v in violations:
            print(f"   • {v}")
        print("\n   Fix: update schema_version fields to match version.yaml")
        print("   Or set version_gate_enabled: false in config/version.yaml")
        print("=" * 70 + "\n")
        sys.exit(1)

    print(f"   ✅ Version gate passed: schema_version={expected_schema}")


def _acquire_singleton_lock() -> None:
    """BUG-602: at most ONE pipeline runner may hold a run_id at a time.

    The 2026-09-30 duplicate-runner incident: an accidental re-launch created a
    second runner (pids 36748/36749/36750) writing the SAME S1.5 state.json as the
    live run, which is what orphaned embedding batches 16256/16320 into quarantine.
    Fail-closed: refuse to start while a LIVE holder exists; reclaim a dead one.
    Disable via config (run.singleton_lock) only for a conscious re-drive.
    """
    import atexit
    import os

    cfg_path: Path = _PROJECT_ROOT / "config" / "pipeline_config.yaml"
    enabled: bool = True
    lock_rel: str = ".pipeline_runner.lock"
    try:
        import yaml as _y
        with open(cfg_path, encoding="utf-8") as _f:
            _run_cfg = (_y.safe_load(_f) or {}).get("run", {}) or {}
        enabled = bool(_run_cfg.get("singleton_lock", True))
        lock_rel = str(_run_cfg.get("singleton_lock_path", lock_rel))
    except Exception as e:
        print(f"   ⚠️  run.singleton_lock config unreadable ({type(e).__name__}: {e}) — defaulting ON (C16)", file=sys.stderr)

    if not enabled:
        print("   ⚠️  runner singleton lock DISABLED by config — two runners can corrupt one run_id")
        return

    lock_path: Path = _PROJECT_ROOT / lock_rel
    if lock_path.exists():
        held: int = -1
        try:
            held = int(lock_path.read_text(encoding="utf-8").split()[0])
        except Exception:
            held = -1
        alive: bool = False
        if held > 0:
            try:
                os.kill(held, 0)
                alive = True
            except OSError:
                alive = False
        if alive:
            raise SystemExit(
                f"🛑 BUG-602: another pipeline runner is LIVE (pid {held}, lock {lock_rel}) — refusing to "
                f"start a second one. Wait for it, or stop it deliberately (kill {held}) if you are sure it "
                f"is a leftover; the lock is reclaimed automatically once that pid is gone."
            )
        print(f"   ⚠️  reclaiming stale runner lock (pid {held} is gone)")
        lock_path.unlink(missing_ok=True)

    lock_path.write_text(f"{os.getpid()} {time.strftime('%Y-%m-%dT%H:%M:%S')}\n", encoding="utf-8")
    atexit.register(lambda: lock_path.unlink(missing_ok=True))
    print(f"   🔒 runner singleton lock held (pid {os.getpid()})")


def run_pipeline(
    *,
    resume_from: str | None = None,
    stages: list[str] | None = None,
    smoke: bool = False,
    skip_llm: bool = False,
    fast_model: str | None = None,
    domain: str | None = None,
    books: int | None = None,
    quality: str = "balanced",
    dry_run: bool = False,
    stop_after: str | None = None,
) -> bool:
    """Execute the full pipeline or a subset of stages.

    Args:
        resume_from: Stage ID to resume from (skips completed stages before it).
        stages: Explicit list of stage IDs to run (overrides resume_from).
        smoke: Use smoke test config (fast model, limited books).
        skip_llm: Skip LLM-bound stages (plumbing smoke).
        fast_model: Override model for LLM stages.
        domain: Filter books by domain directory.
        books: Limit number of books to process.
        quality: Quality tier (fast/balanced/maximum).
        dry_run: Print what would run without executing.
        stop_after: Stop after completing this stage.

    Returns:
        True if all stages completed successfully.
    """
    # D2176: Version gate — refuse to run if version sources disagree.
    # version.yaml is the single source of truth (D2169). If pipeline_config.yaml
    # or any other file declares a different schema_version, the pipeline halts
    # rather than producing objects with ambiguous version provenance.
    _check_version_consistency()

    _acquire_singleton_lock()  # BUG-602: no second runner on one run_id

    # Determine stages to run
    if stages:
        stage_ids = stages
    else:
        start = find_resume_point(resume_from)
        start_idx = STAGE_ORDER.index(start)
        stage_ids = STAGE_ORDER[start_idx:]

    print("╔══════════════════════════════════════════════════════════╗")
    print("║        Maxwell OS Pipeline Runner v3.0 (D2120)          ║")
    print("╠══════════════════════════════════════════════════════════╣")
    print(f"║  Run ID:    {get_run_id():<42s}║")
    print(f"║  Quality:   {quality:<42s}║")
    print(f"║  Mode:      {'DRY RUN' if dry_run else 'smoke' if smoke else 'full':<42s}║")
    print(f"║  Stages:    {', '.join(stage_ids):<42s}║")
    if domain:
        print(f"║  Domain:    {domain:<42s}║")
    if books:
        print(f"║  Books:     {books:<42d}║")
    print("╚══════════════════════════════════════════════════════════╝")

    if dry_run:
        print("\n📋 DRY RUN — no stages will be executed.\n")

    # Execute stages
    total_start = time.time()
    completed = 0
    failed = 0
    skipped = 0

    for stage_id in stage_ids:
        # Check LLM skip
        if skip_llm and STAGES[stage_id].get("llm_bound"):
            label = f"[Stage {stage_id}] {STAGES[stage_id]['name']}"
            print(f"\n⏭️  {label} — SKIPPED (LLM stages disabled)")
            skipped += 1
            continue

        success = run_stage(
            stage_id,
            smoke=smoke,
            skip_llm=skip_llm,
            fast_model=fast_model,
            domain=domain,
            books=books,
            quality=quality,
            dry_run=dry_run,
        )

        if dry_run:
            completed += 1
        elif success:
            completed += 1
        else:
            failed += 1
            print(f"\n⚠️  Stage {stage_id} FAILED. Pipeline stopped.")
            print(f"   Resume with: python pipeline/runner.py --resume-from {stage_id}")
            break

        if stop_after and stage_id == stop_after:
            print(f"\n⏸️  Stopping after Stage {stage_id} (--stop-after)")
            break

    # Summary
    total_elapsed = time.time() - total_start
    print(f"\n{'═'*60}")
    print(f"Pipeline {'preview' if dry_run else 'complete'} — "
          f"{completed} done, {failed} failed, {skipped} skipped "
          f"({total_elapsed:.1f}s)")
    print(f"{'═'*60}")

    if not dry_run and failed == 0:
        _clear_resume_marker()

    return failed == 0


# ── CLI ────────────────────────────────────────────────────────────────────

def main() -> None:
    """CLI entry point for PipelineRunner."""
    parser = argparse.ArgumentParser(
        description="Maxwell OS Pipeline Runner v3.0 (D2120)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python pipeline/runner.py                         # Full pipeline, auto-resume
  python pipeline/runner.py --smoke                 # Fast smoke test (<2min)
  python pipeline/runner.py --smoke-plumbing        # Plumbing smoke (<30s, no LLM)
  python pipeline/runner.py --resume-from stage2    # Resume after crash
  python pipeline/runner.py --domain pricing        # Pricing domain only
  python pipeline/runner.py --books 10              # Limit to 10 books
  python pipeline/runner.py --dry-run               # Show what would run
  python pipeline/runner.py --quality fast          # Fast quality tier
  python pipeline/runner.py --stages 1.5,2,4        # Specific stages only
        """,
    )

    # Mode flags
    parser.add_argument("--smoke", action="store_true",
                        help="Fast smoke test with Phi-4-mini (<2min)")
    parser.add_argument("--smoke-plumbing", action="store_true",
                        help="Plumbing smoke test, no LLM (<30s)")
    parser.add_argument("--dry-run", action="store_true",
                        help="Print what would run without executing")

    # Stage control
    parser.add_argument("--resume-from", type=str, metavar="STAGE",
                        help="Resume from specific stage (e.g., stage2)")
    parser.add_argument("--stages", type=str,
                        help="Comma-separated stages to run (e.g., 0,1,1.5)")
    parser.add_argument("--stop-after", type=str, metavar="STAGE",
                        help="Stop after completing this stage")

    # Configuration
    parser.add_argument("--domain", type=str,
                        help="Filter books by domain directory")
    parser.add_argument("--books", type=int,
                        help="Limit number of books to process")
    parser.add_argument("--quality", type=str, default="balanced",
                        choices=["fast", "balanced", "maximum"],
                        help="Quality tier: fast/balanced/maximum (C28)")
    parser.add_argument("--fast-model", type=str,
                        default="Phi-4-mini-instruct-8bit",
                        help="Model for fast mode (default: Phi-4-mini)")
    parser.add_argument("--no-borp", action="store_true",
                        help="Disable BORP multi-source check (allow single-source FBs)")
    parser.add_argument("--run-id", type=str,
                        help="Override run_id (default: from config/env)")

    args = parser.parse_args()

    # Override run_id if specified
    if args.run_id:
        import os
        os.environ["MAXWELL_RUN_ID"] = args.run_id

    # ── D2136: Auto-resume from marker if no explicit resume-from ──────
    if not args.resume_from and _RESUME_MARKER.exists():
        import json as _json
        state = _json.loads(_RESUME_MARKER.read_text(encoding='utf-8'))
        if state.get("paused"):
            resume_stage = state.get("last_stage", "")
            if resume_stage in STAGES:
                print(f"⏸️  Found paused pipeline at Stage {resume_stage}")
                print("   Auto-resuming... (use --resume-from to override)")
                args.resume_from = resume_stage

    # Override BORP for single-domain test runs
    if args.no_borp:
        import os
        os.environ["MAXWELL_BORP_MIN_SOURCES"] = "1"

    # Mode resolution
    is_plumbing = args.smoke_plumbing
    is_smoke = args.smoke or is_plumbing
    skip_llm = is_plumbing
    fast_model = args.fast_model if is_smoke else None
    # Stage list
    stages_list = None
    if args.stages:
        stages_list = [s.strip() for s in args.stages.split(",")]

    success = run_pipeline(
        resume_from=args.resume_from,
        stages=stages_list,
        smoke=is_smoke,
        skip_llm=skip_llm,
        fast_model=fast_model,
        domain=args.domain,
        books=args.books,
        quality=args.quality,
        dry_run=args.dry_run,
        stop_after=args.stop_after,
    )

    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()
