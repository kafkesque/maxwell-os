#!/usr/bin/env python3
"""s2_resume_stress.py — prove S2's checkpoint/resume invariants by KILLING the run (BUG-1451/1452/1453).

WHAT THIS PROVES, and why it is a copy of the real thing rather than a mock. S2 is a 19-93 hour run whose
only protection against losing that work is `checkpoint.jsonl` + its sidecars, so "it is resumable" is a claim
about what survives a kill. A unit test cannot make that claim: the property lives in the ORDER of two writes
and in what the reader does with a file it cannot parse. So this harness starts `pipeline/stage2_extract.py`
as a real subprocess against a small real corpus slice (real clusters, real segments, real generator, real
checkpoint writer), SIGKILLs it at chosen moments — signal 9, no handler, no flush, the worst case — and then
resumes it and measures whether anything was lost, duplicated, silently dropped or overwritten.

FIVE INVARIANTS, each measured after every kill and at the end:
  I1  NOTHING IS LOST        every fb_id present before a kill is present after the resume.
  I2  NOTHING IS DUPLICATED  no fb_id appears twice, however the kill landed.
  I3  NOTHING IS SILENT      the resume NAMES what it recovered (`🩹` lines, `📋 Resuming`), never a quiet restart.
  I4  NOTHING IS OVERWRITTEN a checkpoint that cannot be read, or that belongs to another corpus, is REFUSED
                             (exit 2) and the file's bytes are unchanged afterwards.
  I5  THE WRITE GATE GATES   an undeclared >10% shrink raises, and a declared one (force_shrink=True, the
                             BUG-1452 final write) does not.

THE FIXTURE IS THE DONOR'S OWN BYTES. The S1 chunk checkpoint is SYMLINKED from the donor run id — no copy, no
second copy of a 57 MB corpus — and the S1.5 slice is written as a handful of the donor's smallest CONVERGENT
clusters: small so a kill lands inside a cluster rather than between them, convergent so the ≥2-book rule and
the lane filter behave exactly as they will in the generation.

RUN IT:  python3 scripts/s2_resume_stress.py            # real generator calls on ~7 clusters, a few minutes
         python3 scripts/s2_resume_stress.py --keep     # leave the probe run id on disk for inspection
The receipt lands in governance/evidence/S2_RESUME_STRESS.md and the exit code is 1 if any invariant failed —
a reported pass is worthless if the harness can also exit 0 on a silent shortfall.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path
from typing import IO

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))  # BUG-1349: a script run from scripts/ must still import `pipeline`
EXIT_OK = 0
EXIT_FAILED = 1
EXIT_SETUP = 2
POLL_SECONDS = 0.25
DEFAULT_RUN_ID = "probe-resume-stress"
DEFAULT_DONOR = "canary"
DEFAULT_CLUSTERS = 12  # two checkpoint beats (5, 10) so both kill cycles land inside a beat window
DEFAULT_MAX_CLUSTER_SIZE = 20  # below split_probe_min_size: the split probe then has no qualifying cluster
DEFAULT_KILLS = "beat,beat"
BEAT_TOKEN = "beat"
BEAT_KILL_DELAY = 1.5      # seconds after the checkpoint grows: inside the write-pair window, not after it
BEAT_MAX_WAIT = 900.0      # a beat must arrive inside this window or the trial is not measuring anything
RECOVERED_MARK = "🩹"
RESUME_MARK = "📋 Resuming"
REFUSAL_MARK = "REFUSING TO START"


class Trial:
    """One measured act: what was done, what was read afterwards, and whether the invariants held."""

    def __init__(self, name: str, expect: str) -> None:
        self.name = name
        self.expect = expect
        self.observed: list[str] = []
        self.failures: list[str] = []

    def note(self, line: str) -> None:
        self.observed.append(line)

    def check(self, ok: bool, why: str) -> None:
        if not ok:
            self.failures.append(why)

    @property
    def passed(self) -> bool:
        return not self.failures


def sha(path: Path) -> str:
    """Return the sha256 of a file's bytes ("" when absent) — proof a refusal did not overwrite it."""
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else ""


def fb_ids(path: Path) -> list[str]:
    """Every fb_id in a checkpoint, in file order (duplicates preserved: I2 must be able to see them)."""
    if not path.exists():
        return []
    ids: list[str] = []
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                ids.append(str(json.loads(line).get("fb_id", "")))
    return ids


def read_set(path: Path) -> set[str]:
    """Read a JSON-list sidecar, tolerating absence (a missing sidecar is a STATE, not an error)."""
    if not path.exists():
        return set()
    try:
        with open(path, encoding="utf-8") as fh:
            payload = json.load(fh)
    except Exception:
        return set()
    return {str(x) for x in payload} if isinstance(payload, list) else set()


def record_cluster_ids(path: Path) -> set[str]:
    """The cluster ids the checkpoint's own records name — the resume ledger's source of truth."""
    if not path.exists():
        return set()
    ids: set[str] = set()
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            row = json.loads(line)
            cid = row.get("source_cluster") or row.get("cluster_id")
            if isinstance(cid, str) and cid:
                ids.add(cid)
    return ids


def build_fixture(donor_s15: Path, s1_dest: Path, s15_dest: Path, donor_s1: Path,
                  n_clusters: int, max_size: int) -> list[str]:
    """Write the probe run id's S1.5 slice and symlink the donor's S1 chunk into it.

    The slice is chosen DETERMINISTICALLY (size, then cluster_id) so two invocations measure the same
    clusters: a stress result that changes with the sample is not a result.
    """
    rows: list[dict] = []
    with open(donor_s15, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    candidates = [r for r in rows if r.get("is_convergent") and int(r.get("size") or 0) <= max_size]
    candidates.sort(key=lambda r: (int(r.get("size") or 0), str(r.get("cluster_id"))))
    chosen = candidates[:n_clusters]
    if len(chosen) < n_clusters:
        raise SystemExit(f"SETUP: the donor has only {len(chosen)} convergent clusters of size <= {max_size}; "
                         f"{n_clusters} requested (raise --max-cluster-size)")
    s15_dest.parent.mkdir(parents=True, exist_ok=True)
    s15_dest.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in chosen) + "\n", encoding="utf-8")
    s1_dest.parent.mkdir(parents=True, exist_ok=True)
    if s1_dest.is_symlink() or s1_dest.exists():
        s1_dest.unlink()
    s1_dest.symlink_to(donor_s1)
    return [str(r["cluster_id"]) for r in chosen]


def remove_run_dir(path: Path, stage_dir: Path, run_id: str) -> None:
    """Remove ONE probe run id's stage directory, after PROVING it is exactly that (C3: never delete real data).

    The S1 directory this harness creates holds a SYMLINK to the donor's 57 MB checkpoint, so "delete the probe
    run id" is the one operation in here that could touch the corpus if it ever acted on the wrong path. It is
    therefore refused unless the parent is the stage directory the pipeline itself resolved AND the leaf is the
    probe run id AND the leaf is not itself a symlink. R5's objection to the first draft was exactly this: a
    cleanup that trusts a computed path is a cleanup that can be aimed somewhere else by a bad argument.
    """
    if path.is_symlink() or path.parent != stage_dir or path.name != run_id:
        raise RuntimeError(f"REFUSING to remove {path}: not {run_id!r} directly under {stage_dir} — this harness "
                           f"only ever deletes the probe run id it created (C3)")
    shutil.rmtree(path, ignore_errors=True)


def launch(cmd: list[str], env: dict[str, str], log_path: Path) -> tuple[subprocess.Popen, IO[bytes]]:
    """Start the stage in its OWN process group so a kill reaches every worker (no orphan threads)."""
    log = open(log_path, "wb")  # noqa: SIM115 - held open for the child's lifetime, closed by the caller
    proc = subprocess.Popen(cmd, cwd=str(ROOT), env=env, stdout=log, stderr=subprocess.STDOUT,
                            start_new_session=True)
    return proc, log


def kill_group(proc: subprocess.Popen) -> None:
    """SIGKILL the whole process group: no handler, no flush — the worst case the checkpoint must survive."""
    try:
        os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
    except ProcessLookupError:
        pass


def snapshot(ckpt: Path, segids: Path, gated: Path) -> dict:
    """Everything the resume path will see, read the way the resume path reads it."""
    ids = fb_ids(ckpt)
    return {
        "records": len(ids),
        "fb_ids": ids,
        "checkpoint_bytes": ckpt.stat().st_size if ckpt.exists() else 0,
        "processed": read_set(segids),
        "gated": read_set(gated),
        "named": record_cluster_ids(ckpt),
        "sha": sha(ckpt),
    }


def tail(log_path: Path, n_lines: int = 80) -> str:
    """The child's own words, last N lines — the log is the only place a refusal explains itself."""
    if not log_path.exists():
        return ""
    lines = log_path.read_text(encoding="utf-8", errors="replace").splitlines()
    return "\n".join(lines[-n_lines:])


def main() -> int:
    ap = argparse.ArgumentParser(description="Kill-and-resume stress test for S2's checkpoint (BUG-1451/2/3)")
    ap.add_argument("--run-id", default=DEFAULT_RUN_ID, help="probe run id (must start with 'probe')")
    ap.add_argument("--donor-run-id", default=DEFAULT_DONOR, help="run id whose S1/S1.5 supply the fixture")
    ap.add_argument("--clusters", type=int, default=DEFAULT_CLUSTERS, help="size of the convergent slice")
    ap.add_argument("--max-cluster-size", type=int, default=DEFAULT_MAX_CLUSTER_SIZE,
                    help="only clusters at or below this segment count (keeps the split probe inert)")
    ap.add_argument("--kills", default=DEFAULT_KILLS, help="comma-separated kill specs: seconds (12) or 'beat' (a fixed delay after the checkpoint grows)")
    ap.add_argument("--keep", action="store_true", help="leave the probe run id on disk")
    ap.add_argument("--evidence", default="governance/evidence/S2_RESUME_STRESS.md", help="receipt path")
    args = ap.parse_args()

    if not args.run_id.startswith("probe"):
        print(f"REFUSING: --run-id {args.run_id!r} is not a probe id (the real generation is not a test bed)",
              file=sys.stderr)
        return EXIT_SETUP
    os.environ["MAXWELL_RUN_ID"] = args.run_id

    from pipeline.pipeline_paths import (  # noqa: PLC0415 - deferred: the env must be set before this import
        STAGE1_5_CHECKPOINT,
        STAGE1_CHECKPOINT,
        STAGE2_CHECKPOINT,
    )

    ckpt = Path(STAGE2_CHECKPOINT)
    segids = Path(str(ckpt) + ".segids")
    gated = Path(str(ckpt) + ".gated_ids")
    s15 = Path(STAGE1_5_CHECKPOINT)
    s1 = Path(STAGE1_CHECKPOINT)
    donor_s15 = s15.parent.parent / args.donor_run_id / s15.name
    donor_s1 = s1.parent.parent / args.donor_run_id / s1.name
    for label, path in (("donor S1.5", donor_s15), ("donor S1 chunk", donor_s1)):
        if not path.exists():
            print(f"SETUP: {label} not found at {path}", file=sys.stderr)
            return EXIT_SETUP

    # A fresh run id every invocation: a stale checkpoint would make the first trial a resume, not a run.
    run_dir = ckpt.parent
    s2_stage = run_dir.parent
    if run_dir.exists():
        remove_run_dir(run_dir, s2_stage, args.run_id)
    run_dir.mkdir(parents=True, exist_ok=True)
    chosen = build_fixture(donor_s15, s1, s15, donor_s1, args.clusters, args.max_cluster_size)

    cmd = [sys.executable, "pipeline/stage2_extract.py"]
    env = dict(os.environ)
    env["MAXWELL_RUN_ID"] = args.run_id
    logs = run_dir / "stress_logs"
    logs.mkdir(exist_ok=True)
    kills = [x.strip() for x in args.kills.split(",") if x.strip()]
    trials: list[Trial] = []
    started = time.time()

    def wait_then_kill(proc: subprocess.Popen, spec: str, baseline_records: int) -> str:
        """Wait for the declared moment and SIGKILL the group. Returns what triggered it (for the receipt).

        Two shapes, because the interesting moment is not a wall-clock value: `beat` fires a fixed delay
        AFTER the checkpoint grew past its starting record count — the window in which the FBs are on disk
        but the `.segids` mark for them may not be, which is exactly the state BUG-1451 C is about. A number
        fires after that many seconds (it targets an arbitrary point in the run, including model loading).
        """
        if spec == BEAT_TOKEN:
            deadline = time.time() + BEAT_MAX_WAIT
            while time.time() < deadline and proc.poll() is None:
                if len(fb_ids(ckpt)) > baseline_records:
                    time.sleep(BEAT_KILL_DELAY)
                    kill_group(proc)
                    return f"after a checkpoint beat (+{BEAT_KILL_DELAY:.1f}s)"
                time.sleep(POLL_SECONDS)
            return "the process ended before a checkpoint beat — nothing was killed"
        seconds = float(spec)
        deadline = time.time() + seconds
        while time.time() < deadline and proc.poll() is None:
            time.sleep(POLL_SECONDS)
        kill_group(proc)
        return f"after {seconds:.0f}s"

    # ── THE KILL CYCLE: run → SIGKILL → resume → SIGKILL → … → resume to completion ────────────────────
    prev = snapshot(ckpt, segids, gated)
    for i, spec in enumerate(kills + ["done"], 1):
        final_cycle = spec == "done"
        t = Trial(f"kill-cycle-{i}" + (" (resume to completion)" if final_cycle else ""),
                  "run to completion" if final_cycle else f"SIGKILL {spec}")
        log_path = logs / f"cycle{i}.log"
        t0 = time.time()
        proc, log = launch(cmd, env, log_path)
        trigger = "ran to completion"
        if not final_cycle:
            trigger = wait_then_kill(proc, spec, prev["records"])
        rc = proc.wait()
        log.close()
        now = snapshot(ckpt, segids, gated)
        out = tail(log_path, 160)

        lost = set(prev["fb_ids"]) - set(now["fb_ids"])
        dupes = len(now["fb_ids"]) - len(set(now["fb_ids"]))
        unmarked = now["named"] - now["processed"]
        t.note(f"{trigger}; rc={rc} wall={time.time() - t0:.1f}s records={now['records']} "
               f"checkpoint={now['checkpoint_bytes']}B processed={len(now['processed'])} "
               f"gated={len(now['gated'])} unmarked={len(unmarked)}")
        t.check(not lost, f"I1 NOTHING IS LOST — {len(lost)} fb_id(s) disappeared across the kill/resume")
        t.check(dupes == 0, f"I2 NOTHING IS DUPLICATED — {dupes} duplicate fb_id(s) in the checkpoint")
        if i > 1 and prev["records"] > 0:
            # A resume is only a resume if there was something to resume: a kill that landed before the
            # first checkpoint beat leaves nothing on disk, and a fresh start is then the CORRECT behaviour.
            t.check(RESUME_MARK in out, "I3 NOTHING IS SILENT — the resume did not print '📋 Resuming'")
        elif i > 1:
            t.note("no checkpoint existed yet — a fresh start, which is correct rather than a resume")
        t.check(RECOVERED_MARK in out or not unmarked,
                f"I3 NOTHING IS SILENT — {len(unmarked)} cluster(s) have records but no processed mark and the "
                f"resume printed no 🩹 line")
        if final_cycle:
            t.check(rc == 0, f"the final resume exited {rc} — a resumable run must be able to finish")
        prev = now
        trials.append(t)
        time.sleep(0.5)

    final = snapshot(ckpt, segids, gated)
    canonical_sha = final["sha"]
    shutil.copy2(ckpt, str(ckpt) + ".canonical")
    if segids.exists():
        shutil.copy2(segids, str(segids) + ".canonical")
    if gated.exists():
        shutil.copy2(gated, str(gated) + ".canonical")

    def restore_canonical() -> None:
        """Put the completed checkpoint and both sidecars back byte-for-byte before the next trial."""
        shutil.copy2(str(ckpt) + ".canonical", ckpt)
        for sidecar in (segids, gated):
            backup = Path(str(sidecar) + ".canonical")
            if backup.exists():
                shutil.copy2(backup, sidecar)
        if sha(ckpt) != canonical_sha:
            raise RuntimeError("restore did not reproduce the canonical checkpoint bytes")

    # ── STATIC TRIAL 1: the .segids sidecar is GONE (BUG-1451 B) ────────────────────────────────────────
    t = Trial("lost-sidecar", ".segids deleted → reconstructed from the records (BUG-1451 B)")
    if segids.exists():
        segids.unlink()
    pre = snapshot(ckpt, segids, gated)  # the state the resume will SEE — the expectation is derived from it
    log_path = logs / "static_lost_sidecar.log"
    proc, log = launch(cmd, env, log_path)
    rc = proc.wait()
    log.close()
    out = tail(log_path, 120)
    now = snapshot(ckpt, segids, gated)
    # What MUST still be pending: a cluster with neither a record nor a processed mark nor a gate verdict
    # IN THE STATE THE RESUME SAW (the run then writes fresh marks, so it must be read from `pre`, not `now`).
    # Everything else is settled, and re-extracting it would be the defect.
    settled = pre["named"] | pre["processed"] | pre["gated"]
    expected_remaining = len([c for c in chosen if c not in settled])
    t.note(f"rc={rc} records={now['records']} named={len(now['named'])} expected_remaining={expected_remaining}")
    t.check(rc == 0, f"exited {rc} — a missing optimisation file must not fail the run")
    t.check(set(final["fb_ids"]) <= set(now["fb_ids"]), "records were dropped when the sidecar was missing")
    t.check(RECOVERED_MARK in out, "the reconstruction was not NAMED (no 🩹 line)")
    t.check(f"Remaining after resume filter: {max(expected_remaining, 0)} clusters" in out,
            f"the lost sidecar caused re-extraction beyond the {max(expected_remaining, 0)} cluster(s) that "
            f"hold no record")
    trials.append(t)
    restore_canonical()

    # ── STATIC TRIAL 2: the .segids sidecar is BEHIND the records (the kill-between-writes window) ──────
    t = Trial("stale-sidecar", "2 clusters unmarked → recovered, NOT re-extracted (BUG-1451 C)")
    current = sorted(read_set(segids))
    dropped = [c for c in current if c in final["named"]][-2:]
    Path(segids).write_text(json.dumps([c for c in current if c not in dropped]), encoding="utf-8")
    pre = snapshot(ckpt, segids, gated)
    log_path = logs / "static_stale_sidecar.log"
    proc, log = launch(cmd, env, log_path)
    rc = proc.wait()
    log.close()
    out = tail(log_path, 120)
    now = snapshot(ckpt, segids, gated)
    settled = pre["named"] | pre["processed"] | pre["gated"]
    expected_remaining = len([c for c in chosen if c not in settled])
    t.note(f"rc={rc} unmarked={dropped} records={final['records']}→{now['records']} "
           f"expected_remaining={expected_remaining}")
    t.check(rc == 0, f"exited {rc}")
    t.check(len(now["fb_ids"]) == len(set(now["fb_ids"])), "a duplicate fb_id appeared on resume")
    t.check(now["records"] == final["records"], f"records changed {final['records']} → {now['records']}")
    t.check(f"Resume recovered {len(dropped)} cluster(s)" in out,
            f"the recovered cluster count ({len(dropped)}) was not named")
    t.check(f"Remaining after resume filter: {max(expected_remaining, 0)} clusters" in out,
            "the stale-marked clusters were re-extracted — the duplicate window is still open")
    trials.append(t)
    restore_canonical()

    # ── STATIC TRIAL 3: the checkpoint is TORN (mid-line) → REFUSE, do not overwrite ────────────────────
    t = Trial("torn-checkpoint", "half a line appended → exit 2, bytes unchanged (BUG-1451 D)")
    with open(ckpt, "a", encoding="utf-8") as fh:
        fh.write('{"fb_id": "TORN-LINE-THAT-NEVER-CLOSED"')
    torn_sha = sha(ckpt)
    log_path = logs / "static_torn.log"
    proc, log = launch(cmd, env, log_path)
    rc = proc.wait()
    log.close()
    out = tail(log_path, 120)
    t.note(f"rc={rc} torn_sha={torn_sha[:16]} sha_after={sha(ckpt)[:16]}")
    t.check(rc == 2, f"exited {rc}, expected 2 (REFUSE)")
    t.check(REFUSAL_MARK in out, "the refusal was not printed")
    t.check(sha(ckpt) == torn_sha, "the unreadable checkpoint was OVERWRITTEN — the defect the refusal prevents")
    trials.append(t)
    restore_canonical()

    # ── STATIC TRIAL 4: the checkpoint belongs to ANOTHER corpus → REFUSE, do not discard ───────────────
    t = Trial("foreign-corpus", "records from another run id → exit 2, bytes unchanged (BUG-1451 D)")
    foreign = [{"fb_id": "FOREIGN-1", "source_cluster": "cluster_FOREIGN_1", "definition": "x", "name": "x"},
               {"fb_id": "FOREIGN-2", "source_cluster": "cluster_FOREIGN_2", "definition": "y", "name": "y"}]
    ckpt.write_text("\n".join(json.dumps(r) for r in foreign) + "\n", encoding="utf-8")
    segids.write_text(json.dumps(["cluster_FOREIGN_1", "cluster_FOREIGN_2"]), encoding="utf-8")
    foreign_sha = sha(ckpt)
    log_path = logs / "static_foreign.log"
    proc, log = launch(cmd, env, log_path)
    rc = proc.wait()
    log.close()
    out = tail(log_path, 120)
    t.note(f"rc={rc} sha_after={sha(ckpt)[:16]}")
    t.check(rc == 2, f"exited {rc}, expected 2 (REFUSE)")
    t.check(REFUSAL_MARK in out, "the refusal was not printed")
    t.check(sha(ckpt) == foreign_sha, "the foreign checkpoint was discarded and rewritten")
    trials.append(t)

    # ── STATIC TRIAL 5: THE WRITE GATE (BUG-1452) ───────────────────────────────────────────────────────
    t = Trial("shrink-guard", "undeclared shrink raises; declared shrink (force_shrink=True) does not")
    from pipeline.io_guard import (
        safe_write,  # noqa: PLC0415 - deferred: only this trial needs the writer
    )
    probe_path = run_dir / "shrink_probe.jsonl"
    safe_write(probe_path, "\n".join(json.dumps({"n": i}) for i in range(20)) + "\n")
    raised = False
    try:
        safe_write(probe_path, json.dumps({"n": 0}) + "\n")
    except ValueError:
        raised = True
    t.note(f"undeclared shrink raised={raised}")
    t.check(raised, "an undeclared >10% shrink did NOT raise — the partial-state guard is gone")
    forced = True
    try:
        safe_write(probe_path, json.dumps({"n": 0}) + "\n", force_shrink=True)
    except Exception as exc:  # noqa: BLE001 - the trial's whole point is whether this raises
        forced = False
        t.note(f"declared shrink raised {type(exc).__name__}: {exc}")
    t.check(forced, "a declared shrink raised — the final write would die at the finish line (BUG-1452)")
    trials.append(t)

    # ── RECEIPT ─────────────────────────────────────────────────────────────────────────────────────────
    facts = [
        f"- probe run id: `{args.run_id}` (donor `{args.donor_run_id}`), {len(chosen)} convergent clusters "
        f"≤{args.max_cluster_size} segments: {', '.join('`' + c + '`' for c in chosen)}",
        "- generator: the configured S2 model through a real `pipeline/stage2_extract.py` subprocess at "
        "temp=0.0, with the D-3465 decode policy asserted at the first call",
        f"- wall: {time.time() - started:.0f}s over {len(trials)} trials",
        f"- final checkpoint: {final['records']} records / {final['checkpoint_bytes']} bytes / "
        f"{len(final['processed'])} cluster ids marked processed / {len(final['gated'])} gated",
    ]
    lines = [
        "# S2 RESUME STRESS TEST — kill it, then prove nothing was lost",
        "",
        f"Generated {time.strftime('%Y-%m-%d %H:%M:%S')} by `scripts/s2_resume_stress.py` (BUG-1451/1452/1453). "
        f"Every row below is a MEASUREMENT, not a statement of intent: the stage ran as a subprocess and was "
        f"killed with SIGKILL (no handler, no flush) at the stated moment, or was fed a deliberately broken "
        f"checkpoint, and the checkpoint on disk was read afterwards.",
        "",
        "## Fixture",
        "",
        *facts,
        "",
        "## Trials",
        "",
        "| trial | expectation | observed | verdict |",
        "|---|---|---|---|",
    ]
    for trial in trials:
        obs = "; ".join(trial.observed).replace("|", "/")
        lines.append(f"| `{trial.name}` | {trial.expect} | {obs} | {'PASS' if trial.passed else 'FAIL'} |")
    failures = [f"`{t.name}`: {why}" for t in trials for why in t.failures]
    lines += [
        "",
        "## Invariants",
        "",
        "I1 NOTHING IS LOST — every fb_id present before a kill survived the resume.",
        "I2 NOTHING IS DUPLICATED — no fb_id appears twice after any kill position.",
        "I3 NOTHING IS SILENT — a recovered cluster and a reconstructed sidecar are NAMED in the run's output.",
        "I4 NOTHING IS OVERWRITTEN — an unreadable or foreign checkpoint is refused with exit 2 and its bytes "
        "are unchanged.",
        "I5 THE WRITE GATE GATES — an undeclared shrink raises, and a declared one does not (BUG-1452).",
        "",
        "## Verdict",
        "",
    ]
    lines.append("**PASS** — all invariants held." if not failures
                 else f"**FAIL** — {len(failures)} invariant(s) broken:\n" + "\n".join(f"- {f}" for f in failures))
    receipt = ROOT / args.evidence
    receipt.parent.mkdir(parents=True, exist_ok=True)
    receipt.write_text("\n".join(lines) + "\n", encoding="utf-8")

    if not args.keep and not failures:  # a failed run keeps its logs: they are the only explanation
        # The fixture is disposable and the S1 directory holds only a SYMLINK to the donor's corpus, so
        # removing these directories cannot touch a byte of real data — each removal is guarded anyway.
        for d, stage_dir in ((run_dir, s2_stage), (s1.parent, s1.parent.parent), (s15.parent, s15.parent.parent)):
            if d.exists():
                remove_run_dir(d, stage_dir, args.run_id)

    print(f"s2_resume_stress: {len(trials)} trials, {len(failures)} failure(s) → {receipt}")
    for f in failures:
        print(f"  FAIL {f}")
    return EXIT_OK if not failures else EXIT_FAILED


if __name__ == "__main__":
    sys.exit(main())
