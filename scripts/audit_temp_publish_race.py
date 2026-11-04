#!/usr/bin/env python3
"""BUG-1240's NULL BASELINE, kept runnable: the fixed temp name collides, `temp_beside` does not.

ONE variable is varied - the temp name - and the destination, the payload, the process count and the timing are
identical on both arms. It exists as a committed script rather than a note because the number it produces ("1
distinct temp path for 8 writers" vs "8") is cited by `scripts/lib/write_guard.py::temp_beside` and by BUG-1240,
and a cited number that nobody can re-run is a claim, not evidence (D-3273).

WHAT IT MEASURES. Eight processes write a temp file beside ONE destination and report the path they used. With a
name derived from the destination (`DEST.with_suffix(".json.tmp")`) every writer reports the SAME path, so the
`os.replace` that follows can publish another writer's bytes while both report success. With `temp_beside` - whose
name comes from `tempfile.mkstemp` in the destination's directory - the eight paths differ.

THE DESTINATION IS PASSED TO THE CHILD, NOT COMPUTED BY IT - and this cost a wrong reading once. The first version
of this script built the destination at import time (`DEST = _scratch_dir() / "report.json"`), which is correct
under `fork` and silently WRONG under `spawn` (the default on macOS since 3.8): every child re-imports the module
and picks a FRESH scratch directory, so the "shared destination" arm stopped sharing one and reported 8/8. The
third exit state below is what caught it; the destination is now an argument, so the population is the one declared.

THREE OUTCOMES, and the middle one matters: if the OLD shape does NOT collide the instrument measured nothing (a
serialised or single-core run does that), so it exits 2 CANNOT MEASURE rather than reporting a green that means
nothing.

Usage: python3 scripts/audit_temp_publish_race.py
Exit:  0 both outcomes as declared | 1 the fix is not unique | 2 CANNOT MEASURE (the OLD arm did not collide)
"""
from __future__ import annotations

import multiprocessing as mp
import os
import pathlib
import shutil
import sys
import tempfile
import time

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.lib.write_guard import temp_beside  # noqa: E402  (the module under measurement)

WRITERS = 8
WINDOW_SECONDS = 0.08  # widen the window: the collision must be a property of the shape, not of luck
DEST_NAME = "report_20261104_120000.json"


def _write_and_verify(tmp: pathlib.Path) -> str:
    """Write this process's mark into `tmp` and READ IT BACK; return the path only if the bytes match.

    WHY THE READ-BACK (R5 review of BUG-1240, 2026-11-04). A measurement that writes and does not look reports a
    number about the filesystem it HOPED for. The path count is the quantity under test, so the write has to be
    established rather than assumed: if a mark did not land, the run is not a measurement of concurrency, it is a
    measurement of a broken disk - and it must say so instead of printing a green (C16: no silent errors).
    """
    payload = f"pid={os.getpid()}"
    tmp.write_text(payload, encoding="utf-8")
    back = tmp.read_text(encoding="utf-8")
    if back != payload:
        raise RuntimeError(f"the mark did not land in {tmp} ({back!r} != {payload!r}) - this run measured nothing")
    return str(tmp)


def old_shape(job: tuple[str, int]) -> str:
    """The shape the 22 sites carried: the temp name is DERIVED from the destination, so every writer shares it."""
    dest, _idx = job
    time.sleep(WINDOW_SECONDS)
    tmp = pathlib.Path(dest).with_suffix(".json.tmp")  # noqa: BUG1240 - the OLD arm IS the measured defect
    return _write_and_verify(tmp)


def new_shape(job: tuple[str, int]) -> str:
    """The shape every site carries now: the name is chosen ONCE, in write_guard, unique per process."""
    dest, _idx = job
    time.sleep(WINDOW_SECONDS)
    tmp = temp_beside(pathlib.Path(dest))  # noqa: BUG1240 - the NEW arm is a control, not a publisher
    return _write_and_verify(tmp)


def measure(dest: pathlib.Path) -> list[tuple[str, int]]:
    """Run both arms against the SAME destination and return (label, distinct temp path count) per arm."""
    dest.write_text("prior", encoding="utf-8")
    if dest.read_text(encoding="utf-8") != "prior":  # the pre-image is the baseline both arms start from
        raise RuntimeError(f"the scratch destination did not accept its pre-image: {dest} - CANNOT MEASURE")
    jobs = [(str(dest), i) for i in range(WRITERS)]
    measured = []
    for label, fn in (("OLD  destination.with_suffix('.json.tmp')", old_shape),
                      ("NEW  write_guard.temp_beside", new_shape)):
        with mp.Pool(WRITERS) as pool:
            names = pool.map(fn, jobs)
        distinct = len(set(names))
        measured.append((label, distinct))
        print(f"  {label:44s} distinct temp path(s): {distinct}/{WRITERS}")
    return measured


def main() -> int:
    scratch = pathlib.Path(tempfile.mkdtemp(prefix="bug1240_"))
    dest = scratch / DEST_NAME
    try:
        measured = measure(dest)
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
    old_distinct = measured[0][1]
    new_distinct = measured[1][1]
    if new_distinct != WRITERS:
        print(f"\nFAIL: temp_beside produced {new_distinct}/{WRITERS} distinct names - the fix does not hold")
        return 1
    if old_distinct == WRITERS:
        print(f"\nCANNOT MEASURE: the OLD shape also produced {WRITERS}/{WRITERS} distinct names, so this run "
              f"serialised the writers (or the destination was not shared) and the baseline measured nothing. "
              f"Re-run on a less loaded machine.")
        return 2
    print(f"\nOLD shape COLLIDES: {old_distinct} distinct path(s) for {WRITERS} writers on one destination")
    print(f"NEW shape is UNIQUE: {new_distinct}/{WRITERS}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
