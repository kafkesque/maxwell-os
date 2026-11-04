"""Append exactly once to a governance document, under a lock that a racing twin cannot pass (BUG-1145).

WHY THIS EXISTS (MEASURED 2026-10-31). This harness executes every shell command TWICE, concurrently. A
read-check-write append therefore races: both processes read the document before either writes, both find no
marker, and both append the SAME entry. The receipt is `governance/buglog.md` carrying BUG-1142 twice, byte for
byte. A duplicate guard that holds no lock is a guard that cannot fire on the only input it ever gets — the same
shape as the sample-size floor that compared `max_tokens` to itself (BUG-1143 limb b).

WHY A SIDECAR LOCK AND NOT THE DOCUMENT. The write is tempfile -> fsync -> os.replace (pipeline/io_guard), which
REPLACES the inode. A second process waiting on a lock held over the old inode would wake up holding a lock on a
file that is no longer the document, and proceed as if it were alone. `<path>.lock` is stable across the replace,
so the mutual exclusion actually covers the read-check-write.

ONE HOME: the atomic write itself is `pipeline.io_guard.safe_write`, never a second implementation (D-3034).
"""
from __future__ import annotations

import pathlib
import sys
from collections.abc import Iterator
from contextlib import contextmanager

ROOT = pathlib.Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:  # the repo idiom: runnable AND importable (C21)
    sys.path.insert(0, str(ROOT))

from pipeline.io_guard import safe_write  # noqa: E402


@contextmanager
def locked(path: pathlib.Path | str) -> Iterator[None]:
    """Hold an exclusive advisory lock for the whole read-check-write.

    The lock file lives in `temp/locks/<sha256-of-path>.lock`, NOT beside the document: a `*.lock` next to a
    governance face is a second artifact inside the tree that the register knows nothing about (and it showed up
    as an untracked file on the first run). `temp/` is the declared scratch home, the name is derived from the
    document's ABSOLUTE path so two processes agree without a registry, and the lock is stable across the
    os.replace that the write performs.
    """
    # ONE LOCK SHAPE FOR EVERY LEDGER (BUG-1234, MEASURED 2026-11-04). This function WAS the repo's only lock,
    # and the read-modify-replace inside write_guard.append_lines/append_rows had none - so an appender routed
    # through the guard and one routed through here could still drop each other's rows. Both now take
    # write_guard.ledger_lock: same directory, same digest key, therefore literally the SAME lock. The import is
    # deferred so this module's pipeline edge stays the only module-load-time dependency.
    from scripts.lib.write_guard import ledger_lock
    with ledger_lock(pathlib.Path(path)):
        yield


def append_once(
    path: pathlib.Path | str, marker: str, entry: str, *, writer: str = "unknown"
) -> bool:
    """Append `entry` unless `marker` is already present. Returns True when it wrote, False when it refused.

    The marker is the duplicate key (a bug id, a decision id). Read-back is part of the act: a write that cannot
    see itself afterwards is a failed write (D-3036), so it raises rather than returning True.
    """
    target = pathlib.Path(path)
    with locked(target):
        text = target.read_text(encoding="utf-8") if target.is_file() else ""
        if marker in text:
            return False
        new = text if text.endswith("\n") or not text else text + "\n"
        new += entry if entry.endswith("\n") else entry + "\n"
        safe_write(target, new, shrink_guard=False)
        if marker not in target.read_text(encoding="utf-8"):
            raise RuntimeError(f"FAIL-CLOSED: {writer} append to {target} did not read back")
    return True
