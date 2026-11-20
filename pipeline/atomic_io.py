"""atomic_io.py — the ONE home for C6 crash-safe text writes (tempfile -> fsync -> os.replace -> read-back).

WHY THIS MODULE EXISTS (2026-11-20, R5 review of `pipeline/runner.py`): the D2329 resume-validity manifest is
the artifact that stops a stage from being re-run — and it was written with a bare `Path.write_text()`. A write
interrupted mid-file leaves unparseable JSON, `_checkpoint_is_valid` then answers False, and the next resume
re-runs the WHOLE stage (BUG-636's 27 h hazard, reached through the manifest instead of the sidecars). The
anti-re-run artifact must be at least as crash-safe as the thing it protects.

C6 is a PATTERN, not a vehicle. `scripts/lib/write_guard.write_document` is the vehicle for REGISTERED
ARTIFACTS: it requires an owned-keys declaration and an artifact spec, and it journals every call into
`governance/`. A resume manifest and an operator marker are neither, so this module holds the eight-line
pattern once and both callers import it (C21: one home; previously the same helper existed privately inside
`pipeline/s2_lane_guard.py`, which now imports it from here).
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path


def write_text_atomic(path: Path, text: str) -> None:
    """Write ``text`` to ``path`` so no reader can observe a partial file, or raise.

    tempfile in the SAME directory (a rename across filesystems is not atomic) -> flush -> fsync -> os.replace
    -> read the bytes back. The read-back is the half that catches a filesystem or a sync provider which
    acknowledges the rename and then serves a truncated file: mkstemp+replace proves the REPLACEMENT was
    atomic, not that the CONTENT survived.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix="." + path.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as fh:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
        if path.read_text(encoding="utf-8") != text:
            raise RuntimeError(f"C6 FAIL-CLOSED: post-write read-back mismatch for {path} "
                               f"(the bytes on disk are not the bytes written)")
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise
