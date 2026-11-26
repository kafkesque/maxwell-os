#!/usr/bin/env python3
"""s2_supervise.py — watch an S2 lane, prove it is alive, and resume it when it dies (BUG-1434).

WHY THIS EXISTS. S2 is 19 h for lane 1 and up to 93 h for the whole corpus, and until now the ONLY sign of life
was the checkpoint's mtime stepping once every 5 clusters (~75 s at 14.9 s/cluster). A run that dies at hour 12
therefore looks identical from the outside to a run that is working: no heartbeat, no state file, no process
supervisor. The measured defect was BUG-1434 ("a long act dies with no trace"), and the reason it mattered is the
number in D-3466: the resume path now loses at most 5 clusters per kill, so the correct response to a death is to
RESTART — but only a watcher can do that, and only a watcher can tell "slow cluster" from "hung process".

WHAT IT DOES, in one loop:
  1. starts `pipeline/stage2_extract.py` with the arguments you give it (as its OWN process group, so a stop
     signal reaches the thread pool and the stage's own checkpoint beat, not a half-killed process);
  2. every `poll_seconds` reads the child's liveness, the checkpoint's size/mtime and the engine's health, and
     appends ONE jsonl row per poll — so the run has a heartbeat that survives the terminal;
  3. classifies the stall: no checkpoint movement for `stall_warn_seconds` is loud; for `stall_kill_seconds` it
     is a hang, so the child is terminated and the next attempt RESUMES from the checkpoint;
  4. maps the exit code to a decision, because the codes mean different things:
       0            the lane finished → stop, print the receipt, exit 0
       2            a REFUSAL (decode policy, resume ledger, split probe) → a configuration fact, NOT retryable
                    (BUG-1448/D-3465, BUG-1451/D-3466, BUG-1444): stop and print it, never loop
       130/143      asked to stop → exit quietly, the checkpoint keeps everything up to the last beat
       anything else an unexpected death → wait `restart_delay_seconds` and resume, up to `max_restarts`
     After `max_restarts` the supervisor STOPS and says so: a run that dies 8 times is a defect, and a loop that
     keeps spending 19-hour attempts is the "creating more bugs than you fix" shape with a time budget.

WHAT IT DOES NOT DO. It does not re-implement S2, does not touch the checkpoint, does not edit config, does not
decide the run id (you pass it), and does not pretend a refusal is transient. Every threshold comes from
`config/pipeline_config.yaml#stage2_supervisor` (C12): a supervisor with hardcoded numbers is a second place to
be wrong about whether 19 hours are being wasted.

USAGE (the manual step, copy-paste):
    cd "<repo>"
    MAXWELL_RUN_ID=corpus-pass-20261112 \\
      /Users/barn/miniforge3/bin/python3 scripts/s2_supervise.py -- --only-convergent
    # a second lane later, same run id:
    MAXWELL_RUN_ID=corpus-pass-20261112 \\
      /Users/barn/miniforge3/bin/python3 scripts/s2_supervise.py -- --only-single-source
    # detached, so a logout cannot end it (nohup + its own session):
    MAXWELL_RUN_ID=corpus-pass-20261112 nohup /Users/barn/miniforge3/bin/python3 \\
      scripts/s2_supervise.py --only-convergent > "knowledge pipeline/stage2_extract/$MAXWELL_RUN_ID.supervisor.out" 2>&1 &
  The `--` is optional; everything after it (or after the last supervisor flag) is passed to the stage unchanged.
"""
from __future__ import annotations

import argparse
import json
import os
import signal
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))  # BUG-1349: a script run from scripts/ must still import `pipeline`

EXIT_OK = 0
EXIT_REFUSED = 2
EXIT_EXHAUSTED = 3
EXIT_SETUP = 4
REFUSAL_CODE = 2          # the stage's own "REFUSING TO START" exit code (see its `sys.exit(2)` sites)
EXIT_VERDICT = 5          # the stage reached a DETERMINISTIC VERDICT (D2331 gate) — retrying re-buys the same one
#: The verdicts S2 prints before exiting non-zero. Matched as strings because the codes are not distinct
#: (Python also exits 1 on a traceback) and a supervisor must not retry a DECISION as if it were a flake.
VERDICT_MARKERS: tuple[str, ...] = ("❌ Stage 2 FAILED", "⚠️  Stage 2 CONDITIONAL_SUCCESS")
STOP_CODES: tuple[int, ...] = (130, 143)   # SIGINT / SIGTERM: an operator asked, not a failure


def load_supervisor_config() -> dict:
    """Read `stage2_supervisor` from config/pipeline_config.yaml and FAIL CLOSED on anything missing (C12/C16)."""
    import yaml  # noqa: PLC0415 - a config read, not a hot path

    path = ROOT / "config" / "pipeline_config.yaml"
    doc = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    block = doc.get("stage2_supervisor") or {}
    required = ("poll_seconds", "stall_warn_seconds", "stall_kill_seconds", "max_restarts",
                "restart_delay_seconds", "heartbeat_log")
    missing = [k for k in required if block.get(k) is None]
    if missing:
        raise SystemExit("FAIL-CLOSED (s2_supervise): config/pipeline_config.yaml#stage2_supervisor is missing "
                         + ", ".join(missing) + " - a supervisor with an invented threshold is a second place to "
                         "be wrong about whether 19 hours are being wasted (C12/C16)")
    return block


def now_iso() -> str:
    """Wall clock in UTC, second resolution — the heartbeat is a record, not a duration."""
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def checkpoint_state(ckpt: Path) -> tuple[int, float]:
    """(bytes, mtime) of the S2 checkpoint, or (0, 0.0) when it does not exist yet — never raises."""
    try:
        st = ckpt.stat()
        return st.st_size, st.st_mtime
    except OSError:
        return 0, 0.0


def heartbeat(log_path: Path, **fields: object) -> None:
    """Append ONE jsonl row and fsync it: the heartbeat must survive the crash it is there to describe."""
    row = {"at": now_iso(), **fields}
    with open(log_path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(row, sort_keys=True) + "\n")
        fh.flush()
        os.fsync(fh.fileno())
    print(f"   💓 {row['at']} attempt={row.get('attempt')} pid={row.get('pid')} "
          f"ckpt={row.get('ckpt_bytes')}B idle={row.get('idle_seconds')}s {row.get('note') or ''}".rstrip(), flush=True)


def start_child(stage_args: list[str], env: dict[str, str], log_path: Path) -> tuple[subprocess.Popen, object]:
    """Start the stage in its OWN process group so stop signals reach the thread pool too.
    The child's output goes to a per-attempt log AND through to this terminal: S2 prints its own verdicts
    ("Stage 2 FAILED", "CONDITIONAL_SUCCESS"), and a supervisor that cannot read them would retry a DECISION
    as if it were a flake. The handle is returned so the caller controls when it closes.
    """
    handle = open(log_path, "wb")  # noqa: SIM115 - closed by the caller after the child exits
    proc = subprocess.Popen([sys.executable, "pipeline/stage2_extract.py", *stage_args],
                            cwd=str(ROOT), env=env, start_new_session=True,
                            stdout=handle, stderr=subprocess.STDOUT)
    return proc, handle


LEG_STAGE_FLAGS: dict[str, str] = {
    "--only-convergent": "convergent",
    "--only-single-source": "single-source",
    "--only-singletons": "singletons",
}


def infer_leg(stage_args: list[str]) -> str:
    """Which S2 leg these stage args mean, so the receipt is keyed to a leg even when `--leg` is not passed."""
    for flag in stage_args:
        if flag in LEG_STAGE_FLAGS:
            return LEG_STAGE_FLAGS[flag]
    return "convergent"          # stage2_extract's own default shape: the whole convergent sweep


def write_terminal_receipt(run_dir: Path, *, run_id: str, leg: str, stage_args: list[str],
                           attempt: int, ckpt: Path) -> Path | None:
    """Record that THIS leg reached `EXIT_OK`, atomically, so a finished lane stops masquerading as a stopped one.

    BUG-1745 (measured 2026-11-26): after the 19 h convergent leg exited 0, a second supervisor was started 31 min
    later, re-loaded the 30B, and spent 6 min 31 s re-failing the same three permanently-failing clusters. Nothing
    was lost — but nothing distinguished "finished" from "stopped mid-run", because both leave no live argv and an
    old checkpoint. This receipt is that distinction, per leg, and it is written BEFORE the success line is printed
    so the log cannot claim COMPLETE for a receipt that never landed. A write failure is LOUD and not fatal
    (D2383): the receipt removes a redundant start, it must never be the reason a good run reports failure.
    """
    path = run_dir / "lane_state.json"
    payload = {
        "run_id": run_id,
        "leg": leg,
        "verdict": "COMPLETE",
        "stage_args": stage_args,
        "attempt": attempt,
        "fb_count": _count_rows(ckpt),
        "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    tmp = path.with_suffix(path.suffix + ".tmp")
    try:
        with tmp.open("w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False, sort_keys=True)
            fh.write("\n")
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
        back = json.loads(path.read_text(encoding="utf-8"))
        if back != payload:
            raise ValueError("readback disagrees with what was composed")
    except (OSError, ValueError) as exc:
        print(f"   ⚠️  terminal receipt NOT written ({type(exc).__name__}: {exc}) — the leg finished, but a later "
              f"--resume cannot see that it did (C16: loud, not fatal)", file=sys.stderr, flush=True)
        return None
    print(f"🧾 terminal receipt: {path.name} (leg={leg}, verdict=COMPLETE, fbs={payload['fb_count']})", flush=True)
    return path


def _count_rows(path: Path) -> int:
    """Rows in the checkpoint, or -1 when it cannot be counted (never raise on a receipt path)."""
    try:
        with path.open(encoding="utf-8") as fh:
            return sum(1 for line in fh if line.strip())
    except OSError:
        return -1


def stage_verdict(log_path: Path, markers: list[str]) -> str:
    """Return the FIRST declared verdict marker found in an attempt's log, or "" (a crash, not a verdict)."""
    try:
        text = log_path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    for marker in markers:
        if marker in text:
            return marker
    return ""


def log_tail(log_path: Path, n_lines: int = 12) -> str:
    """The last n lines of an attempt's log — the only place a refusal or a verdict explains itself."""
    try:
        lines = log_path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return ""
    return "\n".join(lines[-n_lines:])


def stop_child(proc: subprocess.Popen, grace_seconds: float) -> int:
    """SIGTERM the group (the stage's beat writes the checkpoint), escalate to SIGKILL after a grace period."""
    try:
        os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
    except ProcessLookupError:
        return proc.wait()
    try:
        return proc.wait(timeout=grace_seconds)
    except subprocess.TimeoutExpired:
        print(f"   ⚠️  child ignored SIGTERM for {grace_seconds:.0f}s — SIGKILL (resume will recover ≤5 clusters)",
              flush=True)
        try:
            os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
        except ProcessLookupError:
            pass
        return proc.wait()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Supervise one S2 lane: heartbeat, stall detection, resume on death")
    ap.add_argument("--run-id", default=None,
                    help="the run id to export as MAXWELL_RUN_ID (refused when it disagrees with the environment)")
    ap.add_argument("--grace-seconds", type=float, default=120.0,
                    help="SIGTERM→SIGKILL grace on a stop or a hang (the stage finishes its current cluster)")
    ap.add_argument("--leg", default="",
                    help="the S2 leg this lane runs (convergent|single-source|singletons). Written into the "
                         "TERMINAL RECEIPT on exit 0 so a finished leg cannot be silently re-resumed (BUG-1745). "
                         "Inferred from the stage args when omitted.")
    ap.add_argument("stage_args", nargs=argparse.REMAINDER,
                    help="everything after `--` is passed to pipeline/stage2_extract.py unchanged")
    args = ap.parse_args(argv)

    # A SUPERVISOR MUST DIE WITH ITS CHILD. The child is in its own session (so a kill reaches its thread pool),
    # which also means Ctrl-C on the supervisor does NOT reach it — so the signal is captured here and turned
    # into a SIGTERM to the group, which is what lets the stage write its beat. Claiming otherwise in a message
    # while leaving an orphan decoding for 19 hours would be the exact defect this script exists to prevent.
    stop: dict[str, bool] = {"flag": False}

    def _on_stop(_signum: int, _frame: object) -> None:
        stop["flag"] = True

    signal.signal(signal.SIGINT, _on_stop)
    signal.signal(signal.SIGTERM, _on_stop)

    cfg = load_supervisor_config()
    stage_args = list(args.stage_args)
    if stage_args and stage_args[0] == "--":
        stage_args = stage_args[1:]

    from pipeline.pipeline_paths import (  # noqa: PLC0415 - env first, import second
        STAGE2_CHECKPOINT,
        get_run_id,
    )

    env = dict(os.environ)
    if args.run_id:
        if env.get("MAXWELL_RUN_ID") and env["MAXWELL_RUN_ID"] != args.run_id:
            print(f"REFUSING: --run-id {args.run_id!r} disagrees with MAXWELL_RUN_ID="
                  f"{env['MAXWELL_RUN_ID']!r} — two run ids is two corpora (C16)", file=sys.stderr)
            return EXIT_SETUP
        env["MAXWELL_RUN_ID"] = args.run_id
    run_id = get_run_id()
    if not run_id:
        print("REFUSING: no run id — set MAXWELL_RUN_ID or pass --run-id (S2 is never started blind, D-3464)",
              file=sys.stderr)
        return EXIT_SETUP

    ckpt = Path(STAGE2_CHECKPOINT)
    ckpt.parent.mkdir(parents=True, exist_ok=True)
    log_path = ckpt.parent / str(cfg["heartbeat_log"])
    leg = args.leg or infer_leg(stage_args)
    print(f"🛡️  s2_supervise: run_id={run_id} leg={leg} checkpoint={ckpt}", flush=True)
    print(f"🛡️  watchdog: poll={cfg['poll_seconds']}s warn={cfg['stall_warn_seconds']}s "
          f"kill={cfg['stall_kill_seconds']}s max_restarts={cfg['max_restarts']}", flush=True)
    print(f"🛡️  child: stage2_extract.py {' '.join(stage_args) or '(no lane flag — all lanes)'}", flush=True)
    print(f"🛡️  heartbeat: {log_path}", flush=True)

    restarts = 0
    attempt = 1
    while True:
        attempt_log = log_path.parent / f"{log_path.stem}.attempt{attempt:02d}.log"
        proc, handle = start_child(stage_args, env, attempt_log)
        last_bytes, last_mtime = checkpoint_state(ckpt)
        last_progress = time.time()
        warned = False
        print(f"▶️  attempt {attempt}: pid {proc.pid}", flush=True)
        while True:
            rc = proc.poll()
            if stop["flag"] and rc is None:
                print("\n⏹️  stop requested — SIGTERM to the child's group (its beat writes the checkpoint)",
                      flush=True)
                rc = stop_child(proc, args.grace_seconds)
                heartbeat(log_path, event="stop", attempt=attempt, pid=proc.pid, run_id=run_id,
                          ckpt_bytes=checkpoint_state(ckpt)[0], idle_seconds=0, exit_code=rc, note="operator stop")
                break
            size, mtime = checkpoint_state(ckpt)
            idle = time.time() - last_progress if mtime <= last_mtime else 0.0
            if mtime > last_mtime or size != last_bytes:
                last_mtime, last_bytes, last_progress, warned = mtime, size, time.time(), False
            heartbeat(log_path, event="poll", attempt=attempt, pid=proc.pid, run_id=run_id,
                      ckpt_bytes=size, idle_seconds=int(idle), exit_code=rc,
                      note="checkpoint advanced" if idle == 0.0 else ("STALLED" if idle >= cfg["stall_warn_seconds"] else ""))
            if rc is not None:
                break
            if idle >= cfg["stall_kill_seconds"]:
                print(f"❌ NO CHECKPOINT BEAT FOR {idle:.0f}s (kill threshold {cfg['stall_kill_seconds']}s) — the "
                      f"process is hung, not slow. Terminating; the resume will recover ≤5 clusters (D-3466).",
                      flush=True)
                rc = stop_child(proc, args.grace_seconds)
                heartbeat(log_path, event="stall_kill", attempt=attempt, pid=proc.pid, run_id=run_id,
                          ckpt_bytes=size, idle_seconds=int(idle), exit_code=rc, note="terminated on stall")
                break
            if idle >= cfg["stall_warn_seconds"] and not warned:
                warned = True
                print(f"⚠️  no checkpoint beat for {idle:.0f}s — a large cluster can take this long; the kill "
                      f"threshold is {cfg['stall_kill_seconds']}s", flush=True)
            time.sleep(float(cfg["poll_seconds"]))

        handle.close()
        size, _mtime = checkpoint_state(ckpt)
        verdict = "" if rc in (EXIT_OK, REFUSAL_CODE, *STOP_CODES) else stage_verdict(attempt_log, list(VERDICT_MARKERS))
        heartbeat(log_path, event="exit", attempt=attempt, pid=proc.pid, run_id=run_id, ckpt_bytes=size,
                  idle_seconds=0, exit_code=rc, note=verdict)
        if rc == EXIT_OK:
            write_terminal_receipt(ckpt.parent, run_id=run_id, leg=leg, stage_args=stage_args,
                                   attempt=attempt, ckpt=ckpt)
            print(f"\n✅ s2_supervise: the lane finished (exit 0) on attempt {attempt}. Checkpoint: {ckpt} ({size}B)",
                  flush=True)
            return EXIT_OK
        if rc == REFUSAL_CODE:
            print("\n🛑 s2_supervise: the stage REFUSED to start (exit 2) — that is a configuration FACT, not a "
                  "transient failure, so it is NOT retried. Read its message above; nothing was spent and the "
                  "checkpoint is intact (D-3465/D-3466).", flush=True)
            return EXIT_REFUSED
        if verdict:
            print(f"\n🛑 s2_supervise: the stage reached a DETERMINISTIC VERDICT ({verdict.strip()}) — not "
                  f"retried: re-running buys the same answer and the failures are already counted. Last 12 lines:",
                  flush=True)
            print(log_tail(attempt_log), flush=True)
            return EXIT_VERDICT
        if stop["flag"] or rc in STOP_CODES:
            print(f"\n⏹️  s2_supervise: stopped on request (exit {rc}); the checkpoint keeps everything up to the "
                  f"last beat — resume with the same command.", flush=True)
            return rc
        restarts += 1
        if restarts > int(cfg["max_restarts"]):
            print(f"\n❌ s2_supervise: {restarts} unexpected death(s) — stopping rather than spending another "
                  f"attempt. Last exit {rc}. Heartbeat: {log_path}. Last 12 lines of {attempt_log}:", flush=True)
            print(log_tail(attempt_log), flush=True)
            return EXIT_EXHAUSTED
        print(f"\n↻ s2_supervise: attempt {attempt} died with exit {rc} (restart {restarts}/"
              f"{cfg['max_restarts']}); resuming in {cfg['restart_delay_seconds']}s from {size}B of checkpoint",
              flush=True)
        time.sleep(float(cfg["restart_delay_seconds"]))
        attempt += 1


if __name__ == "__main__":
    sys.exit(main())
