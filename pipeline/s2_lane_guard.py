#!/usr/bin/env python3
"""s2_lane_guard.py — keep a corpus lane alive across sleep, logout and reboot, and let a HUMAN pause it.

WHY THIS EXISTS (MEASURED, 2026-11-19): lane 1 of `corpus-pass-20261112` was killed by a shutdown on
2026-11-14T20:56:30Z (its last heartbeat is a `poll`, not an exit; `kern.boottime` is 2026-11-15T21:15:06).
Nothing resumed it for **119.6 h**, because the engine has a LaunchAgent and the PIPELINE had only a runbook
step a human must remember. Duty cycle since lane start: ~11 h of compute in 140.1 h elapsed = 7.9%.

DESIGN RULE — IT MAY FAIL TO START, IT MAY NEVER START TWICE. Two supervisors on one checkpoint would append
the same claims twice (BUG-802's shape, on a file instead of a server). So the guard answers ALIVE if EITHER
limb says alive, and only DEAD when both agree:
  limb 1  a live process whose argv names the supervisor or its child (any run: two runs at once is also wrong)
  limb 2  the checkpoint's mtime is inside `stage2_supervisor.stall_kill_seconds` (the supervisor's own kill bar)
The asymmetry is deliberate: a missed start costs the next StartInterval (300 s); a double start costs data.

A THIRD ANSWER EXISTS — PAUSED. Without it, the LaunchAgent would resume a lane a human had stopped on purpose
within 300 s, which makes `--pause` a lie. `--pause` writes a marker beside the checkpoint; the guard reads it
FIRST and starts nothing for as long as it is there. A pause a machine cannot respect is not a pause.

CONTRACT
  exit 0   ALIVE   — nothing was started (launchd must not retry a clean exit)
  exit 0   PAUSED  — an operator marker is present; nothing was started
  exit 0   STARTED — a supervisor was spawned under `caffeinate -is`, so the machine cannot idle-sleep it away
  exit 3   DRY-RUN — the decision only, nothing started (the safe way to test this against a live lane)
  exit 1   DEAD + start failed — launchd retries

CAFFEINATE (owner ask, 2026-11-19). MEASURED: the resumed lane held `PreventUserIdleSystemSleep` +
`PreventSystemSleep` for 29:30 via `caffeinate -is` asserting on behalf of the supervisor. A launchd-started
lane would NOT inherit that, so `start()` now spawns THROUGH caffeinate — the assertion's lifetime is the
lane's lifetime, on every path, not just the one a human typed.

NOT DONE HERE: it does not restart the ENGINE (pipeline/omlx_engine_guard.sh owns that), does not touch the
checkpoint, does not edit config, and does not decide WHICH stage runs next. It also does not touch model
residency: MEASURED, gpt-oss-20b idle at 11.81 GB costs the lane nothing (15.3 s/cluster with it resident vs
16.2 s/cluster historically), and the engine's own idle-TTL unload at 20:39:05Z cost the lane ZERO checkpoint
beats. There is no throughput to reclaim there, so this file does not try (BUG-1181 is the reason to be careful).

RETENTION (BUG-1459, rule codified 2026-11-19 — atomic is not retained): `s2_supervise.py` truncates
`<run>/s2_supervisor.attempt01.log` in place at every start, so this guard copies it to a CONTENT-keyed name
BEFORE spawning. The runbook asks a human to remember this; a runbook step with no instrument is not a policy.

Usage:
  python3 pipeline/s2_lane_guard.py --dry-run        # decide only; safe while the lane is live
  python3 pipeline/s2_lane_guard.py                  # resume when dead (launchd calls this)
  python3 pipeline/s2_lane_guard.py --pause          # stop the lane on purpose and mark it paused
  python3 pipeline/s2_lane_guard.py --resume         # clear the marker and start the lane
  python3 pipeline/s2_lane_guard.py --selftest       # the mutant controls (no engine, nothing spawned)
"""
from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

#: argv markers. A process carrying either is a lane process. Declared as the OBSERVABLE, not as a path.
SUPERVISOR_MARKER = "s2_supervise.py"
CHILD_MARKER = "stage2_extract.py"
#: The attempt log the supervisor truncates in place (BUG-1459).
ATTEMPT_LOG = "s2_supervisor.attempt01.log"
#: Operator marker. Its PRESENCE means "a human stopped this on purpose" — read before anything else.
PAUSE_MARKER = "LANE_PAUSED"
DIGEST_HEX_CHARS = 16


#: BUG-1639: the macOS session policy that ends the session (and everything in it) after N seconds of user
#: inactivity. It lives in the SYSTEM layer of .GlobalPreferences and is WRITTEN BY ROOT. It is not a power
#: assertion: `caffeinate` cannot veto it (measured — both assertions held 01:49:41 and the logout proceeded).
AUTOLOGOUT_KEY = "com.apple.autologout.AutoLogOutDelay"
SYSTEM_GLOBAL_PREFERENCES = Path("/Library/Preferences/.GlobalPreferences.plist")
USER_GLOBAL_PREFERENCES = Path("Library/Preferences/.GlobalPreferences.plist")


def autologout_policy(system_plist: Path = SYSTEM_GLOBAL_PREFERENCES,
                      user_plist: Path | None = None) -> tuple[int | None, int | None]:
    """Return (system_layer_seconds, user_layer_seconds) for the auto-logout timer; None = key absent.

    Read from the two plist FILES rather than through CFPreferences: this process must be able to answer without
    pyobjc, and the question "is a session-ending timer armed" is a question about the files on disk. A declared 0
    in the user layer shadows a 3600 in the system layer, because that is the CFPreferences search order a
    per-user agent gets — so ``armed_seconds`` takes both, never one. Pure apart from two reads.
    """
    import plistlib

    def _read(path: Path) -> int | None:
        try:
            with open(path, "rb") as fh:
                data = plistlib.load(fh)
        except (OSError, plistlib.InvalidFileException):
            return None
        value = data.get(AUTOLOGOUT_KEY) if isinstance(data, dict) else None
        return int(value) if isinstance(value, (int, float)) else None

    up = Path(user_plist) if user_plist is not None else Path.home() / USER_GLOBAL_PREFERENCES
    return _read(Path(system_plist)), _read(up)


def armed_seconds(system_layer: int | None, user_layer: int | None) -> int:
    """The effective auto-logout timer: the USER layer wins when it declares a value (0 = disarmed)."""
    effective = user_layer if user_layer is not None else system_layer
    return int(effective or 0)


def _cfg() -> dict:
    """Load the pipeline config once (C12: every threshold and id comes from here)."""
    import yaml

    with (REPO / "config" / "pipeline_config.yaml").open(encoding="utf-8") as fh:
        return yaml.safe_load(fh) or {}


#: BUG-1637 corollary 1 (co-domain): the guard must never start a lane into a dead endpoint. The engine is a
#: SEPARATE launchd job with its own lifetime; if it is down, a start burns the supervisor's restart budget on
#: `Connection refused` and then quits. Probed with a bare TCP connect — no model call, no state, no cost.
ENGINE_CONFIG = REPO / "config" / "engine.yaml"


def engine_endpoint(cfg_path: Path = ENGINE_CONFIG) -> tuple[str, int]:
    """Return (host, port) for the oMLX endpoint from config/engine.yaml#engine. C12: one home, not a literal."""
    import yaml

    with Path(cfg_path).open(encoding="utf-8") as fh:
        block = (yaml.safe_load(fh) or {}).get("engine") or {}
    return str(block["host"]), int(block["port"])


def engine_reachable(host: str, port: int, timeout: float = 3.0) -> bool:
    """True when something is accepting TCP on (host, port). A dead engine is a reason NOT to start a lane."""
    import socket

    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def start_refusal(host: str, port: int, reachable: bool | None = None) -> str | None:
    """Why a start must be REFUSED, or None when it may proceed. Pure, so the wiring is testable, not just the probe.

    ``reachable=None`` probes; passing a bool lets the selftest prove the decision without a socket (D-492: a
    control that cannot be seen to fail is not a control — the probe and the refusal are separate limbs and each
    gets its own check).
    """
    ok = engine_reachable(host, port) if reachable is None else bool(reachable)
    if not ok:
        return (f"ENGINE UNREACHABLE at {host}:{port} — starting NOTHING. A lane started now would spend the "
                f"supervisor's restart budget on Connection refused and quit (BUG-1637 cor. 1). Start the engine "
                f"job first; this guard retries on its own interval.")
    return None


def _run_id(cfg: dict) -> str:
    """The run this guard is responsible for: `run.default_id` — the same home check_run_pointer.py reads."""
    rid = str((cfg.get("run") or {}).get("default_id") or "").strip()
    if not rid:
        raise SystemExit("C16: config/pipeline_config.yaml#run.default_id is absent — the guard has no subject")
    return rid


def _stall_seconds(cfg: dict) -> float:
    """The supervisor's own kill bar, reused as the heartbeat limb's window (one home, D-2923)."""
    val = (cfg.get("stage2_supervisor") or {}).get("stall_kill_seconds")
    if val is None:
        raise SystemExit("C16: stage2_supervisor.stall_kill_seconds is absent — refusing to invent a window")
    return float(val)


def _start_probe_seconds(cfg: dict) -> float:
    """Grace period before the guard reads the spawned supervisor's status (C12: one home, no literal)."""
    val = (cfg.get("stage2_lane_guard") or {}).get("start_probe_seconds")
    if val is None:
        raise SystemExit("C16: stage2_lane_guard.start_probe_seconds is absent — refusing to invent a grace period")
    return float(val)


def _pause_grace_seconds(cfg: dict) -> float:
    """Seconds to wait for a paused supervisor to flush its last checkpoint batch before giving up (BUG-1674).

    Was a hardcoded literal (PAUSE_GRACE_SECONDS=120); its one home is config#stage2_lane_guard.pause_grace_seconds.
    """
    val = (cfg.get("stage2_lane_guard") or {}).get("pause_grace_seconds")
    if val is None:
        raise SystemExit("C16: stage2_lane_guard.pause_grace_seconds is absent — refusing to invent a grace period")
    return float(val)


def parse_pid(line: str) -> int | None:
    """The PID from a `ps -Ao pid=,args=` row, or None when the row does not start with one.

    BUG found by running --pause on 2026-11-19: the first version asked `ps` for `args=` only, so this parse
    always returned None, the signal loop skipped every process, and the pause reported success over a lane
    that never stopped. A parse that cannot succeed must be visible, not silent (C16).
    """
    head = line.strip().split(maxsplit=1)
    if not head:
        return None
    try:
        return int(head[0])
    except ValueError:
        return None


def lane_processes() -> list[str]:
    """`<pid> <argv>` for every live process naming the supervisor or its child. Never silently empty."""
    try:
        out = subprocess.run(
            ["ps", "-Ao", "pid=,args="], capture_output=True, text=True, timeout=20, check=False
        ).stdout
    except (subprocess.SubprocessError, OSError) as exc:  # C16: log AND report
        print(f"   ⚠️  could not enumerate processes ({type(exc).__name__}: {exc}) — limb 1 says UNKNOWN")
        return [f"<ps failed: {exc}>"]  # conservative: an unknown limb counts as ALIVE
    hits = []
    for line in out.splitlines():
        if (SUPERVISOR_MARKER in line or CHILD_MARKER in line) and "s2_lane_guard" not in line:
            hits.append(line.strip())
    return hits


def checkpoint_path(run_id: str) -> Path:
    """`<S2_DIR>/<run_id>/checkpoint.jsonl`, from the same layout pipeline_paths declares."""
    from pipeline.pipeline_paths import S2_DIR  # lazy: --selftest needs no config

    return Path(S2_DIR) / run_id / "checkpoint.jsonl"


def checkpoint_age(path: Path) -> float | None:
    """Seconds since the checkpoint last moved, or None when it does not exist yet."""
    try:
        return max(0.0, time.time() - path.stat().st_mtime)
    except OSError:
        return None


def is_paused(run_dir: Path) -> bool:
    """True when an operator has deliberately stopped this lane."""
    return (run_dir / PAUSE_MARKER).exists()


#: The three legs S2 can run, and the stage flag each one means. The launcher used to hardcode `--only-convergent`,
#: so the one rail that enforces "it may never start twice" could not express the legs that run AFTER the first —
#: the single-source leg (13,857 clusters) and the singleton leg (42,772 segments) had no guarded launcher at all.
LEG_FLAGS: dict[str, str] = {
    "convergent": "--only-convergent",
    "single-source": "--only-single-source",
    "singletons": "--only-singletons",
}

#: What the supervisor writes when a leg exits 0 (BUG-1745). Per-leg, because three legs share one run directory and
#: one pause marker: "leg X finished" must not read as "the lane is done".
LANE_STATE = "lane_state.json"


def completed_leg(run_dir: Path, leg: str) -> dict | None:
    """The terminal receipt for ``leg``, or None. Absent/unreadable/other-leg all return None (fail-open to today's
    behaviour): the receipt only ever REMOVES a redundant start, it never blocks a start that is not provably done."""
    path = run_dir / LANE_STATE
    try:
        import json  # noqa: PLC0415 - a one-file read, kept off the module import path

        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(doc, dict):
        return None
    if str(doc.get("leg") or "") != leg:
        return None
    if str(doc.get("verdict") or "").upper() != "COMPLETE":
        return None
    return doc


def decide(
    procs: list[str],
    age: float | None,
    stall_s: float,
    *,
    paused: bool = False,
    use_processes: bool = True,
    use_heartbeat: bool = True,
    use_pause: bool = True,
) -> str:
    """PAUSED, ALIVE or DEAD — pure, so every limb can be disabled one at a time in the selftest.

    PAUSED is checked FIRST and wins over everything: an operator's stop must not be overridden by a timer.
    """
    if use_pause and paused:
        return "PAUSED"
    if use_processes and procs:
        return "ALIVE"
    if use_heartbeat and age is not None and age <= stall_s:
        return "ALIVE"
    return "DEAD"


def retain_attempt_log(run_dir: Path) -> Path | None:
    """Copy the attempt log to a CONTENT-keyed name; return the retained path (or None when nothing to keep)."""
    log = run_dir / ATTEMPT_LOG
    if not log.exists():
        return None
    data = log.read_bytes()
    if not data.strip():
        return None
    sha16 = hashlib.sha256(data).hexdigest()[:DIGEST_HEX_CHARS]
    for existing in run_dir.glob(f"s2_supervisor.attempt01.*__{sha16}.log"):
        return existing
    dest = run_dir / f"s2_supervisor.attempt01.{time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())}__{sha16}.log"
    shutil.copyfile(log, dest)
    return dest


def _caffeinate_prefix() -> list[str]:
    """`caffeinate -is` when the tool exists, so a lane started by launchd is pinned awake like a typed one."""
    exe = shutil.which("caffeinate") or ("/usr/bin/caffeinate" if Path("/usr/bin/caffeinate").exists() else None)
    return [exe, "-is"] if exe else []


def start(run_id: str, run_dir: Path, probe_s: float, leg: str = "convergent") -> int:
    """Spawn the supervisor under caffeinate in its own session and return 0 only when it SURVIVED the exec.

    ``probe_s`` is the grace period (``config/pipeline_config.yaml#stage2_lane_guard.start_probe_seconds``) after
    which the child's status is read. A child that has already exited is reported as a FAILED start with exit code
    6 — distinct from 0 (started), 3 (dry-run) and 4 (engine unreachable, start refused) — so launchd's
    ``KeepAlive{SuccessfulExit:false}`` retries in ``ThrottleInterval`` seconds instead of waiting a full interval
    for a lane that was never running (D-3273: "STARTED" may not be printed for a process that is already gone).
    """
    marker = run_dir / PAUSE_MARKER
    if marker.exists():
        print(f"   PAUSED marker present ({marker.name}) — refusing to start; use --resume to clear it")
        return 0
    # BUG-1637 cor. 1: do not start a lane into a dead endpoint. Exit 4 is a DISTINCT refusal: launchd's
    # KeepAlive{SuccessfulExit:false} retries it every ThrottleInterval instead of burning one of the
    # supervisor's 8 restarts, and "the engine was down" is never reported as "the lane failed".
    host, port = engine_endpoint()
    why = start_refusal(host, port)
    if why:
        print(f"   ⛔ {why}")
        return 4
    retained = retain_attempt_log(run_dir)
    if retained:
        print(f"   retained the previous attempt log -> {retained.name}")
    env = dict(os.environ)
    env["MAXWELL_RUN_ID"] = run_id
    out = run_dir.parent / f"{run_id}.supervisor.{time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())}.out"
    cmd = [
        *_caffeinate_prefix(), sys.executable, str(REPO / "scripts" / "s2_supervise.py"),
        "--run-id", run_id, "--leg", leg, "--", LEG_FLAGS[leg],
    ]
    with out.open("wb") as fh:
        proc = subprocess.Popen(
            cmd, cwd=str(REPO), env=env, stdout=fh, stderr=subprocess.STDOUT,
            start_new_session=True, close_fds=True,
        )
    print(f"▶️  STARTED supervisor pid={proc.pid} run_id={run_id} leg={leg} "
          f"caffeinate={'yes' if _caffeinate_prefix() else 'NO'} stdout={out.name}")
    # R5 review 2026-11-20: read the child's status before claiming it started. `start_new_session=True` is what
    # makes the child survive this job's exit, and it is also why launchd cannot report the death for us.
    time.sleep(probe_s)
    rc = proc.poll()
    bad = spawn_verdict(rc)
    if bad:
        print(f"   ⛔ {bad} — see {out.name}")
        tail = _tail_line(out)
        if tail:
            print(f"      its last line: {tail}")
        return 6
    print(f"   survived the {probe_s:.0f}s start probe — it is detached in its own session and outlives this job")
    return 0


def spawn_verdict(rc: int | None, out_name: str = "") -> str | None:
    """Why a spawned supervisor must be reported as a FAILED start, or None when it is still running.

    ``rc`` is the value ``subprocess.Popen.poll()`` returns, NOT ``subprocess.run().returncode``: it is ``None``
    while the child is ALIVE and the exit code only once it has EXITED. So ``None`` here IS the liveness check —
    it means the supervisor survived the probe — and ANY non-None ``rc``, including a clean ``0``, means the child
    already exited inside the probe window, which is a FAILED start (a live lane supervisor must still be running
    after only ``probe_s`` seconds; a clean exit is not a success, it is "already gone").

    Pure, so the decision is testable without spawning anything (D-492: a control that cannot be seen to fail is
    not a control — the probe and the refusal are separate limbs and each gets its own mutant).
    """
    if rc is None:
        return None
    return (f"the supervisor exited {rc} inside the start probe — a lane started now is NOT running, and "
            f"reporting otherwise would hide it for a whole interval{' (' + out_name + ')' if out_name else ''}")


def _tail_line(path: Path, limit: int = 160) -> str:
    """The last non-empty line of a small log, truncated. Best effort: never raises (it runs on a failure path)."""
    try:
        with path.open("rb") as fh:
            fh.seek(0, os.SEEK_END)
            fh.seek(max(0, fh.tell() - 400))
            lines = [ln for ln in fh.read().decode("utf-8", "replace").splitlines() if ln.strip()]
        return lines[-1][:limit] if lines else ""
    except OSError:
        return ""


def _atomic_write_text(path: Path, text: str) -> None:
    """C6 crash-safe write. ONE HOME: ``pipeline/atomic_io.write_text_atomic`` (C21).

    The implementation used to live here privately; it moved on 2026-11-20 when ``pipeline/runner.py`` needed the
    same pattern for the D2329 resume manifest (the artifact that STOPS a stage being re-run, which was being
    written non-atomically). Two copies of the same eight lines is the C21 shape, so the guard now delegates.
    """
    import sys as _sys

    _sys.path.insert(0, str(REPO))
    from pipeline.atomic_io import write_text_atomic

    write_text_atomic(path, text)


def pause(run_id: str, run_dir: Path, grace_s: float) -> int:
    """Mark the lane paused, then stop its supervisor so the agent cannot restart it within the interval."""
    procs = lane_processes()
    if not procs:
        print("   no lane process is running — writing the marker only (nothing to stop)")
    marker = run_dir / PAUSE_MARKER
    _atomic_write_text(
        marker,
        f"paused {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())} by pid {os.getpid()}\n"
        f"resume with: python3 pipeline/s2_lane_guard.py --resume\n",
    )
    print(f"   wrote {marker.name} — the agent will now start nothing until it is removed")
    signalled = 0
    for argv in procs:
        if SUPERVISOR_MARKER not in argv:
            continue
        pid = parse_pid(argv)
        if pid is None:
            print(f"   ⚠️  cannot read a pid from this row, so it cannot be signalled: {argv[:110]}")
            continue
        try:
            # Signal the SUPERVISOR only: it owns the child's process group and forwards SIGTERM to it, which is
            # its documented contract ("operator SIGINT/SIGTERM forwarded to the child's process group"). Killing
            # the group from here would race the supervisor's own flush of the last checkpoint batch.
            os.kill(pid, signal.SIGTERM)
            signalled += 1
            print(f"   SIGTERM -> supervisor pid {pid} (it forwards to the child's process group)")
        except ProcessLookupError:
            print(f"   supervisor pid {pid} already gone")
        except PermissionError as exc:
            print(f"   ⚠️  cannot signal pid {pid}: {exc}")
    if signalled == 0 and any(SUPERVISOR_MARKER in a for a in procs):
        print("   ❌ a supervisor row was found but NO signal was sent — the pause would be a silent no-op "
              "(the defect that shipped in this file's first version); refusing to report success")
        return 1
    deadline = time.time() + grace_s
    while time.time() < deadline:
        if not lane_processes():
            print("   ✅ no lane process remains — the checkpoint holds everything up to its last beat (D-3466)")
            return 0
        time.sleep(2)
    print(f"   ❌ a lane process is STILL alive after {grace_s:.0f}s — the pause is not clean")
    return 1


def resume(run_id: str, run_dir: Path, probe_s: float, leg: str = "convergent",
           force: bool = False) -> int:
    """Clear the paused marker and start the lane — REFUSING a leg that has already finished (BUG-1745).

    A completed leg used to be indistinguishable from a stopped one: both leave no live argv and a checkpoint older
    than the stall window, so `--resume` re-started a finished lane, paid the 30B model load and re-attempted a
    remainder that is a PERMANENTLY FAILING set (measured 2026-11-26: 6 min 31 s to re-fail the same 3 clusters).
    The supervisor now writes `lane_state.json` on exit 0; this reads it and refuses — unless `--force`.
    """
    done = completed_leg(run_dir, leg)
    if done is not None and not force:
        print(f"✅ this leg ALREADY FINISHED ({done.get('verdict')} at {done.get('at')}, "
              f"fbs={done.get('fb_count')}) — starting nothing. Another leg is a different `--leg`; "
              f"re-running THIS one deliberately is `--force`.")
        return 0
    marker = run_dir / PAUSE_MARKER
    if marker.exists():
        marker.unlink()
        print(f"   removed {marker.name}")
    return start(run_id, run_dir, probe_s, leg=leg)


def _receipt_probe(case: str) -> object:
    """Selftest fixture for the terminal receipt (controls 26-30). Writes into a temp dir; touches no run."""
    import json  # noqa: PLC0415
    import tempfile  # noqa: PLC0415

    with tempfile.TemporaryDirectory() as td:
        run_dir = Path(td)
        path = run_dir / LANE_STATE
        if case == "absent":
            return completed_leg(run_dir, "convergent")
        if case == "corrupt":
            path.write_text("{not json", encoding="utf-8")
            return completed_leg(run_dir, "convergent")
        doc = {"run_id": "x", "leg": "single-source" if case == "other" else "convergent",
               "verdict": "COMPLETE" if case != "partial" else "PARTIAL", "at": "2026-11-26T00:00:00Z"}
        path.write_text(json.dumps(doc), encoding="utf-8")
        return completed_leg(run_dir, "convergent")


def _free_port() -> int:
    """A port that was just released, so almost certainly nothing is listening on it (selftest only)."""
    import socket

    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def _listening_port() -> int:
    """A port that IS listening (kept open for the life of the process) — the positive half of control (18)."""
    import socket

    global _LISTEN_SOCKET
    s = socket.socket()
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind(("127.0.0.1", 0))
    s.listen(1)
    _LISTEN_SOCKET = s  # keep the reference: closing it would make (18) a false pass
    return s.getsockname()[1]


def _tmp_engine_cfg(payload: dict) -> Path:
    """Write a throwaway engine-shaped YAML for the selftest. Returns its path (caller owns it)."""
    import tempfile

    import yaml

    fd, name = tempfile.mkstemp(prefix="engine.", suffix=".yaml")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        yaml.safe_dump(payload, fh)
    return Path(name)


def _tmp_global_prefs(payload: dict) -> Path:
    """Write a throwaway .GlobalPreferences-shaped plist for the selftest. Returns its path (caller owns it)."""
    import plistlib
    import tempfile

    fd, name = tempfile.mkstemp(prefix="globalprefs.", suffix=".plist")
    with os.fdopen(fd, "wb") as fh:
        plistlib.dump(payload, fh)
    return Path(name)


def selftest() -> int:
    """The mutant: prove EACH limb is load-bearing by disabling it and watching the answer flip."""
    stall = 1800.0
    sup = "12345 /Users/barn/miniforge3/bin/python3 scripts/s2_supervise.py --run-id x"
    checks = [
        ("(1) a fresh checkpoint alone is ALIVE", decide([], 10.0, stall), "ALIVE"),
        ("(2) a stale checkpoint and no process is DEAD", decide([], 7200.0, stall), "DEAD"),
        ("(3) a supervisor process alone is ALIVE", decide([sup], 7200.0, stall), "ALIVE"),
        ("(4) a child process alone is ALIVE", decide(["7 python3 pipeline/stage2_extract.py"], 0.0, stall), "ALIVE"),
        ("(5) no checkpoint and no process is DEAD", decide([], None, stall), "DEAD"),
        ("(6) the PAUSED marker outranks a live process", decide([sup], 0.0, stall, paused=True), "PAUSED"),
        ("(7) the PAUSED marker outranks a fresh checkpoint", decide([], 10.0, stall, paused=True), "PAUSED"),
        # MUTANTS: disable one limb each; the verdict MUST change or that limb proves nothing (D-492).
        ("(8) MUTANT: heartbeat limb off, (1) flips to DEAD", decide([], 10.0, stall, use_heartbeat=False), "DEAD"),
        ("(9) MUTANT: process limb off, (3) flips to DEAD", decide([sup], 7200.0, stall, use_processes=False), "DEAD"),
        ("(10) MUTANT: pause limb off, (6) flips to ALIVE", decide([sup], 0.0, stall, paused=True, use_pause=False), "ALIVE"),
        ("(11) parse_pid reads a pid from a `ps -Ao pid=,args=` row",
         parse_pid("12345 python3 scripts/s2_supervise.py --run-id x") == 12345, True),
        ("(12) MUTANT: parse_pid returns None for an args-only row — the defect that made --pause a no-op",
         parse_pid("/usr/bin/python3 scripts/s2_supervise.py") is None, True),
        # BUG-1639: the session-ending policy. A guard that does not print an ARMED timer is answering yesterday's
        # question, so the reader and the shadowing rule are load-bearing and get their own mutants.
        ("(13) the auto-logout reader returns the DECLARED value from a real plist",
         autologout_policy(_tmp_global_prefs({AUTOLOGOUT_KEY: 3600}), Path("/nonexistent")), (3600, None)),
        ("(14) MUTANT: a plist WITHOUT the key reads None, not a default of 0",
         autologout_policy(_tmp_global_prefs({}), Path("/nonexistent")), (None, None)),
        ("(15) the user layer shadows the system layer: user=0 disarms a system=3600",
         armed_seconds(3600, 0), 0),
        ("(16) MUTANT: an absent user layer lets the system layer arm it",
         armed_seconds(3600, None), 3600),
        # BUG-1637 cor. 1: the co-dependency limb. A port that nothing listens on must read False, a listening
        # socket must read True, and the endpoint must come from config rather than a literal (C12).
        ("(17) engine_reachable is False for a port nobody listens on", engine_reachable("127.0.0.1", _free_port(), 0.5), False),
        ("(18) engine_reachable is True for a listening socket", engine_reachable("127.0.0.1", _listening_port(), 2.0), True),
        ("(19) engine_endpoint reads the declared host/port from a config file",
         engine_endpoint(_tmp_engine_cfg({"engine": {"host": "127.0.0.1", "port": 11435}})), ("127.0.0.1", 11435)),
        # The REFUSAL is a separate limb from the probe: these two prove start() cannot pass a dead engine.
        ("(20) start_refusal names a reason when the engine is dead", bool(start_refusal("127.0.0.1", 1, reachable=False)), True),
        ("(21) MUTANT: start_refusal is None (start allowed) when the engine is reachable", start_refusal("127.0.0.1", 1, reachable=True), None),
        # R5 review 2026-11-20: the start probe is a separate limb from the engine refusal and needs its own
        # mutant. (22) proves a dead child is REPORTED rather than called "STARTED"; (23) proves a live child is
        # not refused. Both are pure: no process is spawned, no supervisor is touched.
        ("(22) spawn_verdict names a failed start when the supervisor already exited", bool(spawn_verdict(1)), True),
        ("(23) MUTANT: spawn_verdict is None (start accepted) when the supervisor is still running", spawn_verdict(None), None),
        # BUG-1745: the TERMINAL RECEIPT is the only thing that can tell a finished leg from a stopped one.
        ("(24) LEG_FLAGS covers exactly the three legs S2 can run", sorted(LEG_FLAGS), ["convergent", "single-source", "singletons"]),
        ("(25) LEG_FLAGS maps each leg to the stage flag the extractor actually accepts",
         [LEG_FLAGS[k] for k in sorted(LEG_FLAGS)], ["--only-convergent", "--only-single-source", "--only-singletons"]),
        ("(26) no receipt -> completed_leg is None (behaviour unchanged, start allowed)", _receipt_probe("absent"), None),
        ("(27) a COMPLETE receipt for THIS leg -> returns it (resume is refused)", _receipt_probe("same") is not None, True),
        ("(28) MUTANT: a COMPLETE receipt for ANOTHER leg -> None, so the next leg still starts", _receipt_probe("other"), None),
        ("(29) MUTANT: a receipt with a non-terminal verdict -> None", _receipt_probe("partial"), None),
        ("(30) MUTANT: unparseable receipt -> None (a corrupt receipt must never block a start)", _receipt_probe("corrupt"), None),
    ]
    fails = 0
    for name, got, want in checks:
        ok = got == want
        fails += 0 if ok else 1
        print(f"  {'✅' if ok else '❌'} {name}: got {got}, want {want}")
    print(f"\n{len(checks) - fails}/{len(checks)} controls passed")
    return 0 if fails == 0 else 1


def main() -> int:
    """Decide, then report (dry-run), start, pause, or resume."""
    ap = argparse.ArgumentParser(description="Keep a corpus lane alive across sleep/reboot; let a human pause it.")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--dry-run", action="store_true", help="decide only; start nothing")
    g.add_argument("--pause", action="store_true", help="stop the lane on purpose and mark it paused")
    g.add_argument("--resume", action="store_true", help="clear the paused marker and start the lane")
    g.add_argument("--selftest", action="store_true", help="run the mutant controls and exit")
    ap.add_argument("--leg", default="convergent", choices=sorted(LEG_FLAGS),
                    help="which S2 leg to start (the rail used to hardcode --only-convergent)")
    ap.add_argument("--force", action="store_true",
                    help="resume a leg whose terminal receipt says COMPLETE (default: refuse, BUG-1745)")
    args = ap.parse_args()

    if args.selftest:
        return selftest()

    cfg = _cfg()
    run_id = _run_id(cfg)
    stall_s = _stall_seconds(cfg)
    probe_s = _start_probe_seconds(cfg)
    grace_s = _pause_grace_seconds(cfg)
    ckpt = checkpoint_path(run_id)
    run_dir = ckpt.parent
    paused = is_paused(run_dir)

    if args.pause:
        return pause(run_id, run_dir, grace_s)
    if args.resume:
        return resume(run_id, run_dir, probe_s, leg=args.leg, force=args.force)

    procs = lane_processes()
    age = checkpoint_age(ckpt)
    verdict = decide(procs, age, stall_s, paused=paused)

    age_s = "absent" if age is None else f"{age:.0f}s"
    done = completed_leg(run_dir, args.leg)
    print(f"s2_lane_guard: run={run_id} leg={args.leg} checkpoint={ckpt.name} age={age_s} "
          f"stall_window={stall_s:.0f}s paused={paused} processes={len(procs)} verdict={verdict}"
          + (f" terminal={done.get('verdict')}@{done.get('at')}" if done else ""))

    # BUG-1639: the lane can be ALIVE and doomed at the same time. Print the session-ending policy with the
    # verdict, because "is the lane alive" and "is something armed to end the session that carries it" are two
    # different questions and only the second one cost 10 h 20 m on 2026-11-19.
    sys_layer, user_layer = autologout_policy()
    armed = armed_seconds(sys_layer, user_layer)
    if armed > 0:
        print(f"   ⚠️  SESSION POLICY ARMED: macOS logs out after {armed}s ({armed / 60:.0f} min) of user "
              f"inactivity — com.apple.autologout.AutoLogOutDelay system={sys_layer} user={user_layer}. A logout "
              f"ends this lane AND this guard, and caffeinate cannot veto it (BUG-1639). Disarm it.")
    else:
        if not (sys_layer or 0):
            print("   session policy: auto-logout DISARMED AT SOURCE — the system layer of .GlobalPreferences "
                  "declares 0, so ScreenSaverDaemon's own pref (`_prefSecondsTilAutoLogOut`) is 0 (BUG-1639 FIXED)")
        else:
            print(f"   session policy: auto-logout shadowed by the user layer (system={sys_layer} user={user_layer})"
                  f" — that is the CFPreferences search order, NOT an observation of the timer: confirm with the "
                  f"next ScreenSaverDaemon line `_prefSecondsTilAutoLogOut = 0` (BUG-1639)")

    # BUG-1637 cor. 1: the lane's dependency, printed with the verdict. A DEAD verdict beside a dead engine is
    # not actionable, and a guard that starts anyway spends the supervisor's restart budget on Connection refused.
    try:
        host, port = engine_endpoint()
        reachable = engine_reachable(host, port)
        print(f"   engine: {host}:{port} {'reachable' if reachable else 'UNREACHABLE — a start would be refused'}")
    except Exception as exc:  # C16: never silent, never fatal to the status line
        print(f"   engine: endpoint unreadable ({type(exc).__name__}: {exc}) — start() will refuse rather than guess")

    if verdict == "PAUSED":
        print(f"   {PAUSE_MARKER} present — an operator stopped this lane on purpose; starting nothing")
        return 0
    if verdict == "ALIVE":
        for p in procs[:3]:
            print(f"   alive: {p[:110]}")
        print("   nothing started (a second supervisor on one checkpoint would append twice — BUG-802 shape)")
        return 0
    if args.dry_run:
        print("🟡 DRY-RUN: the lane is DEAD — a real run would spawn scripts/s2_supervise.py under caffeinate; "
              "nothing was started")
        return 3
    return start(run_id, run_dir, probe_s)


if __name__ == "__main__":
    sys.exit(main())
