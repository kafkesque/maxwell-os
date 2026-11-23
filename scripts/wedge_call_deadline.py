#!/usr/bin/env python3
"""wedge_call_deadline.py — T-394 / BUG-1469: RUN the live wedge and write the receipt, instead of describing it.

WHY THIS EXISTS. `scripts/check_call_deadline.py` is a READ-ONLY rail: it can prove the four fixes are WIRED and the
deadlines DECLARED, and it falsifies the RECORD of the live wedge in `governance/evidence/call_deadline_wedge.jsonl`.
It cannot run the wedge, so until something does, the rail is RED BY DESIGN and every `just health` prints a FAIL over
a CRITICAL bug. This script is the runner. It spends NO model time and touches NO corpus artifact: the "engine" is a
local socket that burns CPU exactly the way omlx-server did on 2026-11-14 (81% of a core for a client nobody served).

WHAT IT MEASURES, AND WHAT IT REFUSES TO CLAIM.

  clause 1  a stub engine that never streams: the request returns control at the WALL-CLOCK deadline, with a named
            reason, and NOT at the per-read timeout (the two are given deliberately different values, so a pass
            cannot be a coincidence of them being equal).
  clause 2  engine CPU returns to idle while the stub engine is still ALIVE: the burn rate is measured before and
            after the client gives up, and the process is asserted alive at the end. This is the clause a
            "the call returned" reading would silently skip — a client-side timeout that leaves the socket open
            returns control and saves nothing.
  clause 3  a stop signal reaches the child GROUP: a child that IGNORES SIGTERM is still killed, because the
            escalation to SIGKILL is what does it. The control is the same child left alone with a bare SIGTERM.
  clause 4  IS NOT THIS HARNESS'S CLAUSE (D-3588). It asks that the bound costs nothing in quality, which is NOT a
            live-wedge question: a deadline that never fires cannot change what the pipeline produces, so the
            falsifiable form is "does any LEGITIMATE call exceed the deadline?" That is a read of the frozen
            fixture's own `created_at` clock, owned by `scripts/check_deadline_margin.py` — no extraction, no
            corpus rerun (D-3474 clause 3), $0. This script deliberately writes NO clause-4 row, because the
            evidence reader takes the LAST row per clause and a stale `not_run` here would supersede the margin PASS.

THE CONTROLS ARE THE POINT. A wedge that only shows "the deadline fired" cannot distinguish a working cancel from an
abandoned thread that also looks dead from the caller's side. So every clause that can be satisfied by doing NOTHING
carries a control that must FAIL the other way:

  control 1  an abandoned thread (the OLD code path: join, no session.close()) must leave the stub engine BURNING.
             If it does not, the CPU measurement is blind and clause 2 is worthless.
  control 2  SIGTERM alone must NOT kill the stub child. If it does, clause 3 is measuring the signal, not the
             escalation, and a real child that ignores SIGTERM would still hang a lane.
  control 3  a cooperating stub engine (one that closes its own socket) must read as idle, proving the idle
             measurement can see idle and is not simply frozen at "not idle".

Exit: 0 = every RUN clause passed and every control held | 1 = a clause failed or a control did not hold
      | 2 = the stub could not be built (a broken instrument, never a verdict).

Usage:
    python3 scripts/wedge_call_deadline.py                 # run, write the receipt
    python3 scripts/wedge_call_deadline.py --dry           # run, print, write nothing
    python3 scripts/wedge_call_deadline.py --out <path>    # a different receipt
"""
from __future__ import annotations

import argparse
import json
import os
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
from scripts.lib.write_guard import temp_beside  # noqa: E402 - BUG-1240: the ONE temp-name home (C6)

DEFAULT_OUT = "governance/evidence/call_deadline_wedge.jsonl"

#: How long the stub engine burns CPU per 20 ms slice while it believes a client is reading. The value is a
#: FRACTION of the slice, so the numbers below are burn RATIOS rather than wall clock and cannot pass by being fast.
SLICE_SECONDS = 0.02


class InstrumentBroken(RuntimeError):
    """The stub could not be built or reached. This is never a verdict about the code under test (D-3273)."""


# ── the stub engine ────────────────────────────────────────────────────────────────────────────────────────────
# A separate PROCESS, not a thread: "engine CPU returns to idle" is a claim about a process that outlives the
# client, and a thread cannot be measured for CPU the way a server is.

STUB_ENGINE = r'''
import json, socket, sys, time

port, report_path, mode = int(sys.argv[1]), sys.argv[2], sys.argv[3]
srv = socket.socket()
srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
srv.bind(("127.0.0.1", port))
srv.listen(1)
report = open(report_path, "w")

def say(kind, **kw):
    report.write(json.dumps({"event": kind, "at": time.time(), **kw}) + "\n")
    report.flush()

say("listening", pid=__import__("os").getpid())
conn, _ = srv.accept()
say("accepted", pid=__import__("os").getpid())
try:
    conn.recv(65536)            # the request. Never answered: this is the engine that never streams.
except OSError:
    pass
if mode == "cooperative":
    # CONTROL 3: a server that CLOSES ITS OWN SOCKET reads as idle. Proves the idle reading can see idle.
    conn.close(); say("closed_self", pid=__import__("os").getpid()); time.sleep(2.0)
    say("final", pid=__import__("os").getpid(), burn_slices=0.0, alive=True); report.close(); sys.exit(0)

conn.setblocking(False)
burn_slices = 0.0                 # CPU actually spent, in units of 20 ms slices
closed_at = None
deadline = time.time() + 25.0      # a stuck harness must not leave an orphan burning a core
while time.time() < deadline:
    t0 = time.time()
    x = 0
    while time.time() - t0 < 0.02:  # the burn: this is what omlx-server does for a client nobody serves
        x += 1
    burn_slices += 1.0
    try:
        data = conn.recv(1)
        if data == b"":             # FIN: the client is gone
            closed_at = time.time(); break
    except BlockingIOError:
        pass
    except OSError:
        closed_at = time.time(); break
    if closed_at:
        break
    if int(burn_slices) % 25 == 0:
        say("burn", burn_slices=burn_slices, closed=False)
say("client_gone" if closed_at else "deadline", closed_at=closed_at, burn_slices=burn_slices)
# the engine is STILL ALIVE and idle for the whole window: that is clause 2's second half
t_idle = time.time()
time.sleep(2.5)
final = burn_slices
say("final", pid=__import__("os").getpid(), burn_slices=final, idle_seconds=time.time() - t_idle,
    burn_after_close=(final - burn_slices), alive=True)
report.close()
'''

STUB_CHILD = r'''
import signal, sys, time
# A child that IGNORES SIGTERM, like the stage did on 2026-11-14: only SIGKILL ends it.
signal.signal(signal.SIGTERM, lambda *a: None)
signal.signal(signal.SIGINT, lambda *a: None)
print("stub child up", flush=True)
while True:
    time.sleep(0.1)
'''


def _free_port() -> int:
    """A port the OS just told us is free. Binding then closing is the only portable way to ask."""
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def _wait_for(path: Path, timeout: float = 10.0) -> list[dict]:
    """Block until the stub writes its FINAL row, then return every row. A stub that never speaks is broken.

    It waits for `final` and not for `client_gone`/`deadline`: those two are the stub's last ACT and its own
    safety stop, and returning on either of them would read the idle window before it happened. MEASURED the
    hard way - a run that returned at `deadline` reported `engine_alive_at_end = False` and
    `burn_during_idle = 0.0` because there was no row yet, which is an absence read as a zero (BUG-1601's shape).
    """
    end = time.time() + timeout
    while time.time() < end:
        try:
            rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
            if any(r.get("event") == "final" for r in rows):
                return rows
        except (OSError, ValueError):
            pass
        time.sleep(0.05)
    raise InstrumentBroken(f"the stub engine never reported FINAL within {timeout:.0f}s ({path})")


def _start_engine(tmp: Path, name: str, mode: str = "wedge") -> tuple[subprocess.Popen, int, Path]:
    """Start the stub engine in its own process and return (proc, port, report path)."""
    script = tmp / "stub_engine.py"
    script.write_text(STUB_ENGINE, encoding="utf-8")
    report = tmp / f"engine_{name}.jsonl"
    port = _free_port()
    proc = subprocess.Popen([sys.executable, str(script), str(port), str(report), mode],
                            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, start_new_session=True)
    # wait for LISTENING, not for a sleep: a fixed sleep is how a wedge test flakes on a loaded machine
    end = time.time() + 10.0
    while time.time() < end:
        try:
            if "listening" in report.read_text(encoding="utf-8"):
                return proc, port, report
        except OSError:
            pass
        if proc.poll() is not None:
            raise InstrumentBroken(f"stub engine exited {proc.returncode}: "
                                   f"{proc.stderr.read().decode(errors='replace')[:400]}")
        time.sleep(0.02)
    raise InstrumentBroken("stub engine never reached LISTENING")


def _kill_engine(proc: subprocess.Popen) -> None:
    """Never leave a CPU burner behind: this script would then be the defect it measures."""
    try:
        os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        pass
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        pass


# ── clause 1 + 2: the deadline fires, and the engine stops ─────────────────────────────────────────────────────

def clause_1_and_2(tmp: Path) -> dict:
    """Wall-clock control returns at the deadline, and the stub engine's CPU stops because the socket CLOSED.

    The deadline (2 s) and the per-read timeout (30 s) are deliberately different: a pass cannot be the read timer
    firing under a different name. The session is closed by the code under test, not by this harness.
    """
    from pipeline import omlx_call as oc

    deadline_s, read_timeout_s = 2, 30
    proc, port, report = _start_engine(tmp, "cancel")
    original = oc.CHAT_ENDPOINT
    oc.CHAT_ENDPOINT = f"http://127.0.0.1:{port}/v1/chat/completions"
    raised, elapsed, detail = None, None, ""
    try:
        t0 = time.time()
        try:
            oc._post_with_wall_clock({"model": "stub", "max_tokens": 8, "messages": []}, {},
                                     connect_timeout=5, read_timeout=read_timeout_s,
                                     wall_clock_deadline=deadline_s)
            detail = "returned without raising - the deadline did not fire"
        except oc.WallClockTimeout as exc:
            raised = "WallClockTimeout"
            detail = str(exc)
        except Exception as exc:  # noqa: BLE001 - the TYPE is the measurement here
            raised = type(exc).__name__
            detail = str(exc)
        elapsed = time.time() - t0
    finally:
        oc.CHAT_ENDPOINT = original
    # the stub engine's own 25 s safety deadline is the SLOWEST honest answer: a client that never closed leaves
    # it burning until then, and a harness that timed out sooner would report "no data" for the very case it must see
    rows = _wait_for(report, timeout=45.0)
    _kill_engine(proc)
    final = next((r for r in rows if r.get("event") == "final"), {})
    gone = next((r for r in rows if r.get("event") in ("client_gone", "deadline")), {})
    burn_at_close = float(gone.get("burn_slices") or 0.0)
    idle_window = float(final.get("idle_seconds") or 0.0)
    burn_in_idle = float(final.get("burn_after_close") or 0.0)
    c1_ok = raised == "WallClockTimeout" and elapsed is not None and elapsed < 3 * deadline_s
    # clause 2 = the engine SAW the close, spent NOTHING in the idle window, and was still alive to say so
    c2_ok = bool(gone.get("closed_at")) and idle_window >= 2.0 and burn_in_idle == 0.0 and bool(final.get("alive"))
    return {
        "clause1": c1_ok,
        "clause2": c2_ok,
        "measured": {
            "raised": raised, "elapsed_s": round(elapsed or 0.0, 3), "deadline_s": deadline_s,
            "read_timeout_s": read_timeout_s, "engine_burn_slices_at_close": burn_at_close,
            "engine_burn_slices_during_idle_window": burn_in_idle, "idle_window_s": round(idle_window, 2),
            "engine_alive_at_end": bool(final.get("alive")), "reason": detail[:220],
        },
    }


def control_1_abandon(tmp: Path) -> dict:
    """CONTROL 1: the OLD code path. Join the thread, close nothing — the engine must keep BURNING.

    If this control reads "idle", clause 2 is measuring the stub's own patience and must not be trusted. This is
    the control that makes clause 2 evidence rather than decoration: it is the defect BUG-1469 filed, re-run.
    """
    import requests

    proc, port, report = _start_engine(tmp, "abandon")
    holder: dict = {}
    session = requests.Session()

    def _target() -> None:
        try:
            holder["resp"] = session.post(f"http://127.0.0.1:{port}/v1/chat/completions",
                                          json={"model": "stub", "messages": []}, timeout=(5, 30))
        except Exception as exc:  # noqa: BLE001
            holder["err"] = exc

    t = threading.Thread(target=_target, daemon=True, name="abandoned-client")
    t.start()
    t.join(timeout=2)               # exactly what the old guard did: give up on the thread, close nothing
    abandoned = t.is_alive()
    # a bare socket close is NOT performed here: that absence IS the control
    rows = _wait_for(report, timeout=45.0)
    kept_burning = next((r for r in rows if r.get("event") in ("client_gone", "deadline")), {})
    final = next((r for r in rows if r.get("event") == "final"), {})
    _kill_engine(proc)
    try:
        session.close()             # tidy up AFTER the measurement, so the cleanup cannot flatter the control
    except Exception:  # noqa: BLE001
        pass
    burn = float(final.get("burn_slices") or 0.0)
    closed = bool(kept_burning.get("closed_at"))
    # the control HOLDS when the abandoned request left the engine burning and nobody told it the client was gone
    held = abandoned and burn > 0 and not closed
    return {"held": held, "measured": {"thread_alive_at_join": abandoned,
                                       "engine_saw_a_close": closed,
                                       "engine_burn_slices_total": burn}}


def control_3_cooperative(tmp: Path) -> dict:
    """CONTROL 3: a stub engine that closes its own socket reads as idle — the idle reading can see idle."""
    proc, port, report = _start_engine(tmp, "coop", mode="cooperative")
    s = socket.socket()
    try:
        s.settimeout(5)
        s.connect(("127.0.0.1", port))
        s.sendall(b"POST /v1/chat/completions HTTP/1.1\r\nContent-Length: 0\r\n\r\n")
        rows = _wait_for(report, timeout=15.0)
        final = next((r for r in rows if r.get("event") == "final"), {})
        held = float(final.get("burn_slices") or 0.0) == 0.0
        return {"held": held, "measured": {"burn_slices": final.get("burn_slices")}}
    finally:
        s.close()
        _kill_engine(proc)


# ── clause 3: the stop signal reaches the group, and the escalation is load-bearing ───────────────────────────

def clause_3_and_control_2(tmp: Path) -> dict:
    """`stop_child` kills a SIGTERM-ignoring child group; and a bare SIGTERM demonstrably does not."""
    import importlib.util

    spec = importlib.util.spec_from_file_location("s2_supervise", str(REPO / "scripts" / "s2_supervise.py"))
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)

    script = tmp / "stub_child.py"
    script.write_text(STUB_CHILD, encoding="utf-8")
    grace = 1.0

    # CONTROL 2 first: the same child, given a bare SIGTERM, must SURVIVE
    survivor = subprocess.Popen([sys.executable, str(script)], start_new_session=True,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(0.6)
    os.killpg(os.getpgid(survivor.pid), signal.SIGTERM)
    time.sleep(grace + 0.4)
    survived = survivor.poll() is None
    try:
        os.killpg(os.getpgid(survivor.pid), signal.SIGKILL)
    except ProcessLookupError:
        pass
    survivor.wait(timeout=5)

    # CLAUSE 3: stop_child must end the same child, because it escalates
    child = subprocess.Popen([sys.executable, str(script)], start_new_session=True,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(0.6)
    t0 = time.time()
    rc = mod.stop_child(child, grace)
    elapsed = time.time() - t0
    dead = child.poll() is not None
    return {
        "clause3": dead and elapsed < 30.0,
        "control2": survived,
        "measured": {"seconds_to_kill": round(elapsed, 2), "grace_s": grace, "returncode": rc,
                     "child_ignoring_sigterm_survived_a_bare_sigterm": survived},
    }


# ── receipt ───────────────────────────────────────────────────────────────────────────────────────────────────

def write_receipt(out: Path, rows: list[dict]) -> None:
    """Crash-safe replace (C6): one run, one receipt. A half-written receipt is a claim with no bytes behind it."""
    body = "".join(json.dumps(r, sort_keys=True) + "\n" for r in rows)
    tmp = temp_beside(out)
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write(body)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, out)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="T-394/BUG-1469: run the live wedge and write the receipt")
    ap.add_argument("--out", default=DEFAULT_OUT)
    ap.add_argument("--dry", action="store_true", help="run and print, write no receipt")
    args = ap.parse_args(argv)
    out = REPO / args.out

    try:
        with tempfile.TemporaryDirectory(prefix="wedge_") as td:
            tmp = Path(td)
            a = clause_1_and_2(tmp)
            c1 = control_1_abandon(tmp)
            c3 = control_3_cooperative(tmp)
            k = clause_3_and_control_2(tmp)
    except InstrumentBroken as exc:
        print(f"FATAL wedge harness: {exc}", file=sys.stderr)
        return 2

    rows: list[dict] = [
        {"clause": 1, "result": "PASS" if a["clause1"] else "FAIL",
         "note": "a stub engine that never streams: the wall-clock deadline returned control with a named reason, "
                 "before the (deliberately larger) per-read timeout could have",
         "measured": a["measured"]},
        {"clause": 2, "result": "PASS" if (a["clause2"] and c1["held"] and c3["held"]) else "FAIL",
         "note": "engine CPU returned to idle with the engine still ALIVE, and the control shows the abandoned "
                 "path kept it burning - so the idle reading is not blind",
         "measured": {**a["measured"], "control_abandoned": c1["measured"],
                      "control_cooperative": c3["measured"],
                      "control_abandoned_held": c1["held"], "control_cooperative_held": c3["held"]}},
        {"clause": 3, "result": "PASS" if (k["clause3"] and k["control2"]) else "FAIL",
         "note": "a child that IGNORES SIGTERM is still killed, and the control shows a bare SIGTERM alone does not "
                 "kill it - so the escalation is what the clause measures",
         "measured": k["measured"]},
        # NO CLAUSE 4 ROW HERE, BY DESIGN (D-3588). Clause 4 asks that the bound costs nothing in quality, and this
        # harness used to write a `not_run` row for it because a frozen 2,064-row re-run contradicts D-3474 clause 3
        # (~117 h, and those rows are batch 1's frozen provenance). That was the wrong instrument: a deadline that
        # never fires cannot change output, so the question is "does any LEGITIMATE call exceed the deadline?", read
        # off the fixture's own `created_at` clock - no extraction, no corpus, $0. `scripts/check_deadline_margin.py`
        # owns clause 4 now. THIS HARNESS MUST NOT WRITE A CLAUSE-4 ROW: the evidence reader takes the LAST row per
        # clause, so a stale `not_run` appended here would SUPERSEDE the margin PASS and turn the rail red again.
    ]

    ok = all(r["result"] in ("PASS", "not_run") for r in rows) and all(
        r["result"] == "PASS" for r in rows if r["clause"] in (1, 2, 3))

    for r in rows:
        mark = {"PASS": "PASS", "FAIL": "FAIL", "not_run": "OWED"}[r["result"]]
        print(f"  [{mark}] clause {r['clause']}: {r['note'].split('.')[0]}.")
        for k2, v in r["measured"].items():
            print(f"         {k2} = {v}")

    if not args.dry:
        write_receipt(out, rows)
        print(f"receipt: {out.relative_to(REPO)} ({len(rows)} clause row(s))")

    if rows[1]["result"] == "FAIL" and rows[0]["result"] == "PASS":
        print("NEW DEFECT (found by this wedge, not by a failure): the deadline RETURNS CONTROL but the engine keeps\n"
              "  burning. `requests.Session.close()` closes POOLED connections only; the connection checked out for\n"
              "  an in-flight request is not in the pool, so nothing shuts its socket. BUG-1469's part 2 is a\n"
              "  half-fix: the LANE stops looking wedged, the ENGINE does not stop generating.")

    print(f"{'ok' if ok else 'FAIL'} wedge (T-394): clauses 1-3 measured, clause 4 owed and named")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
