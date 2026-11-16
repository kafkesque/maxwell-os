#!/usr/bin/env python3
"""write_guard - the ONLY sanctioned way to write an artifact that holds cells you do not own.

WHY (RC-1, D-401). The register's most destructive class is "one artifact, many writers, no ownership
partition": a writer regenerates its own columns and rewrites the whole file, and another owner's cells are
collateral. BUG-478 blanked 148 owner cells this way; BUG-443, BUG-433, BUG-460, BUG-406, BUG-409 are the
same mechanism. Two scripts in this repo already implement the correct discipline by hand
(scripts/ingest_panel_column.py, scripts/normalize_owner_workbook.py) - this module is that discipline as a
mechanism, so the next script cannot forget it.

THE INVARIANT: a writer may change only the cells it declares it owns. If any OTHER cell would change, the
write is REFUSED and nothing is written. Not a warning - a refusal, because the failure it prevents is
silent and unrecoverable (an owner's typed answer, gone).

Every write also: backs up the pre-image (byte-exact) -> writes a temp file in the same directory ->
flush + os.fsync -> os.replace (C6, crash-safe) -> re-reads and re-measures what actually changed ->
appends a mutation record to the journal. Nothing lands without a receipt.

Usage:
    from scripts.lib.write_guard import write_rows, append_rows, WriteRefused, OWNED_ANY
    report = write_rows(path, rows, owned_keys={"depth_final"}, writer="scripts/foo.py", mode="merge")
    report = append_rows(path, new_rows, owned_keys={"machine_depth"}, writer="scripts/foo.py")  # additions only
    report = append_lines(path, ["a,b,c"], writer="scripts/foo.py")  # a LEDGER: suffix-only, pre-image bytes preserved

Self-test (runs in CI, asserts the refusals it claims):  python3 scripts/lib/write_guard.py --selftest
"""
from __future__ import annotations

import argparse
import ast
import contextlib
import csv
import hashlib
import io
import json
import os
import stat
import tempfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

try:  # C26: POSIX takes flock, Windows takes msvcrt. Both are ADVISORY, which is the declared rule (RC-1/D-401).
    import fcntl as _FCNTL
except ImportError:  # pragma: no cover - Windows
    _FCNTL = None
try:  # pragma: no cover - POSIX
    import msvcrt as _MSCRT
except ImportError:
    _MSCRT = None

REPO = Path(__file__).resolve().parents[2]
BACKUP_DIR = REPO / "backups"
JOURNAL = REPO / "governance" / "MUTATION_JOURNAL.jsonl"
OWNERSHIP = REPO / "config" / "artifact_ownership.yaml"
#: The guard's public call sites. A mention of the module is not a call: an import with no call is a script
#: that DECLARES the discipline and does not apply it (D-401/I1).
GUARD_CALLS = ("write_rows", "append_rows", "append_lines", "write_document", "plan")

#: Sentinel for a legitimate whole-file regeneration (a fresh derived artifact). It is EXPLICIT because
#: "I own everything" must be a declared decision, never a default that silently skips the guard.
OWNED_ANY = "*"


class WriteRefused(SystemExit):
    """Raised when a write would touch a cell the caller does not own. Fail closed (C16)."""


def _label(path: Path) -> str:
    """Return a repo-relative label when possible, else the absolute path (a tmp path is not an error)."""
    try:
        return str(path.relative_to(REPO))
    except ValueError:
        return str(path)


def _receipt_path(path: Path, *, journal: bool) -> Path:
    """RESOLVE the artifact path before it can enter a receipt (BUG-1026 instance 2).

    A receipt keyed by a RELATIVE path is invisible to every reader that joins it to the live file: the writer
    printed success and journalled a string no reader uses (D-3034). The path is therefore resolved before the
    write and the journal share it. A JOURNALED write outside the audited tree is refused, because its receipt
    would be evidence of nothing this repository can audit (the same containment rule as a pre-image).
    """
    resolved = path.resolve()
    if journal and resolved != REPO and REPO not in resolved.parents:
        print("REFUSED journaled write to " + str(resolved) + " by " + str(path))
        print("  !! the artifact lies OUTSIDE the audited tree " + str(REPO) + " - its receipt would attribute "
              "bytes this repository does not own. Pass journal=False for a fixture, or write inside the tree.")
        raise WriteRefused(1)
    return resolved


def _stamp() -> str:
    """Return a filesystem-safe UTC timestamp for backup names and journal records.

    MICROSECONDS, NOT SECONDS (BUG-1237, MEASURED 2026-11-04). A pre-image's NAME is its identity: two
    pre-images taken inside the same second resolved to ONE path, so the second write_bytes silently REPLACED
    the first - the rollback copy R-D410 exists to keep, destroyed by the act of keeping another. A
    second-resolution clock cannot tell two writes apart; a microsecond one can, and it still sorts as text.
    """
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")


LOCK_DIR = REPO / "temp" / "locks"


@contextlib.contextmanager
def ledger_lock(path: Path):
    """Hold an EXCLUSIVE cross-process lock on an artifact for one whole READ-MODIFY-REPLACE (BUG-1234).

    WHY THE LOCK LIVES HERE AND NOT IN THE CALLER. append_lines/append_rows READ the pre-image, COMPOSE
    pre+suffix, and os.replace the result over the artifact. Two processes that interleave those steps each
    compose from a pre-image the other has already superseded, so the second replace DROPS the first writer's
    rows - and BOTH writers' suffix_faults() still pass, because each compares its own on-disk result against
    its own declared suffix. MEASURED 2026-11-04: with this lock removed, invariant 21's control loses rows;
    with it in place, it loses none. A lost ledger line is the one failure this module exists to prevent, and
    a caller that must REMEMBER a lock is a caller that will forget it, so the lock is taken inside the two
    append APIs and this function is the ONE shape for it (D-3034).

    THE KEY IS THE RESOLVED PATH, NOT THE ARTIFACT. The lock cannot be taken on the artifact itself: os.replace
    swaps its inode, so a lock held on the pre-image inode excludes nobody from the post-image one. The sidecar
    is named by a digest of the resolved path under temp/locks - the SAME key and directory that
    scripts/lib/doc_append.py#locked already uses, so two mechanisms locking one ledger cannot disagree.

    ADVISORY, therefore binding only on writers that come through this module - which IS the declared rule for
    any artifact holding cells you do not own (RC-1/D-401). The OS releases it if the process dies mid-write.
    """
    LOCK_DIR.mkdir(parents=True, exist_ok=True)
    key = hashlib.sha256(str(Path(path).resolve()).encode("utf-8")).hexdigest()[:16]
    handle = (LOCK_DIR / f"{key}.lock").open("a+b")
    try:
        if _FCNTL is not None:
            _FCNTL.flock(handle.fileno(), _FCNTL.LOCK_EX)
        elif _MSCRT is not None:  # pragma: no cover - Windows
            if handle.tell() == 0:
                handle.write(b"\0")
                handle.flush()
            handle.seek(0)
            _MSCRT.locking(handle.fileno(), _MSCRT.LK_LOCK, 1)
        try:
            yield
        finally:
            if _FCNTL is not None:
                _FCNTL.flock(handle.fileno(), _FCNTL.LOCK_UN)
            elif _MSCRT is not None:  # pragma: no cover - Windows
                handle.seek(0)
                _MSCRT.locking(handle.fileno(), _MSCRT.LK_UNLCK, 1)
    finally:
        handle.close()


def write_policy() -> dict:
    """The DECLARED filesystem contract of a guarded write, READ from artifact_ownership.yaml#write_policy.

    WHY THIS IS ITS OWN BLOCK AND NOT PART OF document_style (C12, ontological home). `document_style` is how a
    whole-document artifact is RENDERED - emitter width, flow style, which registries are checked. A mode is not a
    rendering: it is what the artifact IS on the filesystem, and `_inherit_mode` serves EVERY writer here (rows,
    ledgers, documents), not only document writers. Filing a write-wide property under a document-only block would
    make the next reader look in the wrong place and the next writer read the wrong key.

    Fail-closed when the declaration is absent: a mode nobody declared is an accident of mkstemp, and that accident
    is BUG-1540 (932 of 3041 tracked files narrowed to -rw------- while git said 100644).
    """
    import yaml
    if not OWNERSHIP.exists():
        raise WriteRefused("REFUSED: config/artifact_ownership.yaml is absent - the declared write_policy is the "
                           "ONLY source for the mode of a new artifact (C12, BUG-1540)")
    doc = yaml.safe_load(OWNERSHIP.read_text(encoding="utf-8")) or {}
    policy = dict(doc.get("write_policy") or {})
    if not policy.get("new_file_mode"):
        raise WriteRefused("REFUSED: config/artifact_ownership.yaml declares no write_policy.new_file_mode - a new "
                           "artifact would be created with the mode mkstemp happens to use (0600), which is "
                           "BUG-1540 measured across 932 files")
    try:
        int(str(policy["new_file_mode"]), 8)   # 0644 is OCTAL text; an int 420 would mean the cell was unquoted
    except ValueError as exc:
        raise WriteRefused("REFUSED: write_policy.new_file_mode is not an octal mode string: "
                           + repr(policy["new_file_mode"]) + " (quote it: '0644')") from exc
    return policy


def _inherit_mode(tmp: Path, destination: Path) -> None:
    """Give the TEMPORARY file the DESTINATION's mode, so `os.replace` cannot change what the artifact IS (BUG-1540).

    WHY (MEASURED 2026-11-16). `tempfile.mkstemp` creates its file **0600**, and this module's own docstring beside
    `temp_beside` said so while every writer here `os.replace`d that file onto the artifact WITHOUT reading the
    artifact's mode. The mode therefore travelled with the TEMP file and the destination inherited it, so every
    governed write silently narrowed what it wrote: 932 of 3041 tracked files read `-rw-------` on disk while git
    said `100644`, because they are the artifacts the registers and the faces write, and `pipeline/
    omlx_engine_guard.sh` lost `100755 -> 100644` - a boot script launchd runs. git records ONE permission bit, so
    NONE of it was visible to `git status`, `git diff`, the commit boundary or any rail that reads staged bytes, and
    the mutation journal recorded each write as clean, which it was.

    A destination that does not exist has no mode to inherit, and there the DECLARED default applies: a mode nobody
    declared is an accident of `mkstemp`, which is exactly the defect this function exists to remove (C12).
    """
    try:
        mode = stat.S_IMODE(destination.stat().st_mode)
    except FileNotFoundError:
        declared = int(str(write_policy()["new_file_mode"]), 8)
        umask = os.umask(0o022)                # read the process umask, then RESTORE it (reading it is the only way)
        os.umask(umask)
        mode = declared & ~umask
    os.chmod(tmp, mode)


def temp_beside(destination: Path | str, *, suffix: str = ".tmp") -> Path:
    """A UNIQUE temporary path in the DESTINATION's own directory - the ONE place that name is chosen (C6).

    WHY THIS EXISTS (BUG-1240, MEASURED 2026-11-04). Twenty-two sites in twenty-one modules composed a temp name
    FROM THE DESTINATION (`path.with_suffix(".json.tmp")`) and then renamed it into place - measured by
    `--census-temp-sites`, which is runnable, because this docstring said "twenty-three" for a day on the strength
    of a hand count. The rename is atomic; the WINDOW is not - run B's temp file can be the very bytes run A renames
    onto the destination, so an artifact can carry another run's content while both processes report success. C6
    was satisfied for ONE writer and violated for two, which is the shape that matters now that this OS runs lanes
    in parallel.

    The names must be unique PER PROCESS, not per second: FIVE of the twenty-two sites build their DESTINATION from
    a second-resolution timestamp (`--census-temp-sites` prints them), so two runs in one second shared BOTH halves
    of the path. That second half is BUG-1239's class (a timestamp is not an identity) and it is NOT repaired here -
    a unique temp name removes the torn-publish hazard, while two runs landing on one destination is a naming
    decision still open.

    mkstemp CREATES the file (empty mode 0600); callers write into it and then os.replace() it onto the
    destination exactly as before, so this changes the NAME and nothing else.
    """
    target = Path(destination)
    handle, name = tempfile.mkstemp(dir=str(target.parent), prefix="." + target.name + ".", suffix=suffix)
    os.close(handle)
    _inherit_mode(Path(name), target)          # BUG-1540: the temp file's 0600 must not become the artifact's mode
    return Path(name)


def _sha16(path: Path) -> str:
    """Return the first 16 hex chars of a file's sha256, or 'absent' when it does not exist."""
    if not path.exists():
        return "absent"
    return hashlib.sha256(path.read_bytes()).hexdigest()[:16]


def read_rows(path: Path, encoding: str = "utf-8") -> list[dict[str, str]]:
    """Read a CSV artifact as a list of dicts. A missing file reads as an empty artifact.

    encoding is DECLARED, not a constant (C12): a human_authored workbook may be cp1252/mac_roman, and a guard
    that cannot read the artifact it protects fails closed on the wrong thing.
    """
    if not path.exists():
        return []
    with path.open("r", encoding=encoding, newline="") as fh:
        return list(csv.DictReader(fh))


def _cell_diff(before: dict[str, str], after: dict[str, str]) -> set[str]:
    """Return the keys whose value differs between two records (blank-insensitive on missing keys)."""
    keys = set(before) | set(after)
    return {k for k in keys if (before.get(k) or "") != (after.get(k) or "")}


def supplied_offences(rows: list[dict[str, str]], before: list[dict[str, str]], owned_keys: set[str],
                      id_column: str) -> list[str]:
    """Return offences in the CALLER'S OWN rows: an edit to a cell it does not own must be refused, never
    silently dropped by a merge. Masking an illegal edit is not enforcing the invariant."""
    if owned_keys == {OWNED_ANY}:
        return []
    b_by_id = {r[id_column]: r for r in before}
    bad = []
    for rec in rows:
        base = b_by_id.get(rec.get(id_column, ""))
        if base is None:
            continue
        for k, v in rec.items():
            if k in owned_keys or k == id_column:
                continue
            if k in base and (v or "") != (base[k] or ""):
                bad.append(f"row {rec.get(id_column)!r}: caller supplied a change to {k!r}, which it does "
                           f"not own ({base[k]!r} -> {v!r})")
    return bad


def plan(before: list[dict[str, str]], after: list[dict[str, str]],
         owned_keys: set[str], id_column: str) -> tuple[set[str], list[str]]:
    """
    Return (touched_keys, offences).

    touched = every column that would change, anywhere in the artifact.
    offence = a touched column the caller does not own; also row-count change, unless OWNED_ANY.
    """
    touched: set[str] = set()
    b_by_id = {r[id_column]: r for r in before}
    a_by_id = {r[id_column]: r for r in after}
    if len(before) != len(after):
        return set(), [f"row count would change: {len(before)} -> {len(after)}"]
    if owned_keys == {OWNED_ANY}:
        return set().union(*[set(r) for r in after]) if after else set(), []
    for key in a_by_id:
        if key not in b_by_id:
            return set(), [f"row {key!r} would be ADDED - additions are not a cell edit; "
                           f"declare OWNED_ANY for a regeneration"]
    for key, rec in a_by_id.items():
        touched |= _cell_diff(b_by_id[key], rec)
    offences = sorted(touched - owned_keys)
    return touched, [f"cell outside the declared ownership set would change: {c!r}" for c in offences]


def plan_append(before: list[dict[str, str]], after: list[dict[str, str]],
                owned_keys: set[str], id_column: str) -> list[str]:
    """Return the offences in an APPEND - what must hold for an ADDITION to be legal (D-401, mode='append').

    plan() cannot judge an addition: it refuses any row-count change, which is why two writers kept the ownership
    discipline in their own hands. MEASURED 2026-09-25 (BUG-491c class): the declared exemption said an ingestor's
    job IS to add rows, while the ingestor PRESERVES the row count and merges one column - a rationale that did
    not match its mechanism, exactly as with the closed-menu writer.

    The declared append invariant, judged on the whole artifact:
      1. every pre-image row survives UNCHANGED at its original position (the pre-image is a PREFIX of the
         post-image) - an edit, a reorder or a truncation is a REFUSAL, not an append;
      2. an added row may only populate columns the caller declares it owns (plus the id);
      3. an added row may not reuse an existing id - that is an edit wearing an addition's clothes.
    """
    if len(after) < len(before):
        return ["truncation: " + str(len(before)) + " -> " + str(len(after)) + " row(s) - an append may never "
                "remove a row (R-D410: a removed record cannot be audited)"]
    bad: list[str] = []
    seen = {r.get(id_column, "") for r in before}
    for i, (old, new) in enumerate(zip(before, after)):
        changed = sorted(_cell_diff(old, new))
        if changed:
            bad.append("pre-existing row " + str(i) + " (" + str(old.get(id_column, "?")) + ") would CHANGE "
                       + str(changed) + " - an append may not edit the pre-image (the BUG-478 class: the owner's "
                       "typed cell is the collateral); a superseding pass needs its own declaration")
    for rec in after[len(before):]:
        rid = rec.get(id_column, "")
        if not str(rid).strip():
            bad.append("an added row carries no " + id_column + " - an unaddressable row cannot be audited")
        elif rid in seen:
            bad.append("added row " + repr(rid) + " reuses an existing " + id_column + " - that is an EDIT, "
                       "not an addition")
        seen.add(rid)
        for k, v in rec.items():
            if k in owned_keys or k == id_column:
                continue
            if str(v or "").strip():
                bad.append("added row " + repr(rid) + " populates " + repr(k) + ", which the caller does not own "
                           "- a row with no pre-image may only fill its own columns (declare OWNED_ANY to own the "
                           "whole artifact)")
    return bad


@dataclass
class WriteReport:
    """Receipt for one guarded write: what moved, and the evidence that nothing else did."""
    path: str
    writer: str
    mode: str
    owned_keys: list[str]
    touched: list[str]
    rows: int
    #: rows ADDED by a declared append (mode='append'): a receipt that cannot say how many rows it added cannot be
    #: told apart from a regeneration, and the count IS part of what moved (BUG-491 class).
    added: int = 0
    backup: str | None = None
    pre_sha16: str = "absent"
    post_sha16: str = "absent"
    kind: str = "cells"
    #: 1.1 (2026-09-25): added arrived with the declared APPEND mode - a deliberate bump (R14), so that a record
    #: with no added field is VISIBLY a pre-append receipt instead of defaulting a missing count to zero.
    schema_version: str = "1.1"
    stamp: str = field(default_factory=_stamp)

    def record(self) -> None:
        """Append the receipt to the mutation journal (append-only, C13/R-D410)."""
        JOURNAL.parent.mkdir(parents=True, exist_ok=True)
        with JOURNAL.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(self.__dict__, sort_keys=True) + "\n")


def pre_image_faults(path: Path) -> list[str]:
    """PURE: a pre-image is evidence of an artifact of the AUDITED tree, and of nothing else (BUG-560 class).

    `backups/` is the ONE store an auditor reads to reconstruct what a writer replaced (C13/R-D410), and a
    pre-image's name carries the artifact's STEM only - so a copy taken from a path OUTSIDE the tree is
    indistinguishable from the pre-image of a same-named tracked artifact. MEASURED 2026-09-27 (BUG-560/D-2685):
    the owner-ruling applier's own `--selftest` built its fixture under temp/ and called write_rows with the
    DEFAULT backup=True, leaving five throwaway pre-images (`wb.PRE_apply_workbook_rulings_*.csv`, 81-83 bytes
    each) in the live backups/ - the CONTROL run polluted the evidence of the tree it audits, and nothing in the
    store said which artifact they addressed. A pre-image of a fixture is evidence of nothing; the whole declared
    selftest set was then scanned (33 declared commands, 2026-09-27) and this was the only deposit, so the rule
    lands as CONTAINMENT - the mechanism that produced it - rather than as a per-run observation.
    """
    resolved = path.resolve()
    if resolved != REPO and REPO not in resolved.parents:
        return ["the artifact at " + str(resolved) + " lies OUTSIDE the audited tree " + str(REPO)
                + ": its pre-image is evidence of nothing and would be stored under " + str(BACKUP_DIR)
                + " beside the pre-images of the tree's own artifacts, indistinguishable from them (BUG-560). "
                  "A caller whose artifact is not the tree's owns no pre-image to keep: pass backup=False."]
    return []


def _backup(path: Path, writer: str) -> Path | None:
    """Byte-exact pre-image copy under backups/ (C13/R-D410), or None when the artifact does not exist yet.

    ONE home for the backup rule: three writers each copying the pre-image their own way is the same class of
    defect as one fact living in two homes (BUG-491).
    """
    if not path.exists():
        return None
    _faults = pre_image_faults(path)
    if _faults:
        print("REFUSED pre-image of " + _label(path) + " for " + writer)
        for _f in _faults:
            print("  !! " + _f)
        raise WriteRefused(1)
    BACKUP_DIR.mkdir(exist_ok=True)
    bp = BACKUP_DIR / f"{path.stem}.PRE_{Path(writer).stem}_{_stamp()}{path.suffix}"
    bp.write_bytes(path.read_bytes())
    return bp


def _write_csv_atomic(path: Path, rows: list[dict[str, str]], fieldnames: list[str], *, encoding: str,
                      lineterminator: str) -> None:
    """Write a row artifact crash-safely (C6: tempfile -> fsync -> os.replace). ONE home for how it is written.

    lineterminator is DECLARED, never inherited from csv's CRLF default: silently re-terminating the lines of a
    human_authored artifact rewrites every line of a file the writer does not own - a whole-file byte change
    disguised as a one-cell edit.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=".wg_", suffix=path.suffix)
    _inherit_mode(Path(tmp), path)             # BUG-1540
    try:
        with os.fdopen(fd, "w", encoding=encoding, newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=fieldnames, extrasaction="ignore", lineterminator=lineterminator)
            w.writeheader()
            w.writerows(rows)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def _require_id_column(fieldnames: list[str], id_column: str, path: Path, writer: str) -> None:
    """Refuse a write whose fieldnames do not carry the DECLARED id column (D-401, fail closed).

    MEASURED 2026-09-25 (BUG-492): config/artifact_ownership.yaml declared `id_column: row` for an artifact whose
    header is item_id,name,why,... and carries no `row` at all. Every row then reads as unaddressable, so the
    append invariant's third clause (an added row may not reuse an existing id) is VACUOUS - it cannot refuse
    anything, while the artifact LOOKS guarded and receipted. An id column that does not exist in the artifact it
    addresses is a declaration that cannot be falsified; and a writer that passes `columns` without it would drop
    the id column silently, un-addressing every row it touches.
    """
    if id_column not in fieldnames:
        print("REFUSED write to " + _label(path) + " by " + writer)
        print("  !! the declared id_column " + repr(id_column) + " is not among the fieldnames " + str(fieldnames)
              + " - an id column that does not exist cannot address a row, so the ownership invariant would be "
              "judged over a column of blanks (BUG-492). Nothing was written.")
        raise WriteRefused(1)


def write_rows(path: Path, rows: list[dict[str, str]], *, owned_keys: set[str], writer: str,
               id_column: str = "item_id", mode: str = "merge", columns: list[str] | None = None,
               encoding: str = "utf-8", lineterminator: str = "\n",
               backup: bool = True, journal: bool = True) -> WriteReport:
    """
    Write `rows` to `path` under the ownership invariant, or refuse.

    mode='merge' keeps a cell that the caller does not own at its pre-image value; the guard refuses only
    when a merge cannot produce a legal result. The caller never gets to "just write it anyway".
    Raises WriteRefused (a SystemExit subclass) on any offence - nothing is written.
    """
    path = _receipt_path(path, journal=journal)
    # THE LOCK SPANS THE READ, THE COMPOSE, THE REPLACE AND THE RE-READ (BUG-1234, MEASURED 2026-11-04): every
    # step that can observe the artifact must observe ONE generation of it, or the verification below certifies a
    # write that another process has already overwritten.
    with ledger_lock(path):
        before = read_rows(path, encoding)
        merged: list[dict[str, str]] = []
        if mode == "merge" and owned_keys != {OWNED_ANY}:
            b_by_id = {r[id_column]: r for r in before}
            for rec in rows:
                base = dict(b_by_id.get(rec.get(id_column, ""), {}))
                base.update({k: v for k, v in rec.items() if k in owned_keys or k not in base})
                merged.append(base)
        else:
            merged = [dict(r) for r in rows]

        _require_id_column(columns or (list(merged[0]) if merged else []), id_column, path, writer)

        offences = supplied_offences(rows, before, owned_keys, id_column)
        touched, structural = plan(before, merged, owned_keys, id_column)
        offences = offences + structural
        if offences:
            print(f"REFUSED write to {_label(path)} by {writer}")
            for o in offences:
                print(f"  !! {o}")
            print("  the ownership set is in config/artifact_ownership.yaml; a writer may not change a cell "
                  "it does not own (D-401). Nothing was written.")
            raise WriteRefused(1)

        if journal:
            JOURNAL.parent.mkdir(parents=True, exist_ok=True)
        backup_path: Path | None = _backup(path, writer) if backup else None

        # measured BEFORE the write: a receipt that records the post-image as the pre-image audits nothing (BUG-491 class)
        pre16 = _sha16(backup_path) if backup_path else _sha16(path)
        fieldnames = columns or (list(merged[0]) if merged else [])
        _write_csv_atomic(path, merged, fieldnames, encoding=encoding, lineterminator=lineterminator)

        after = read_rows(path, encoding)
        residual, offences2 = plan(merged, after, {OWNED_ANY}, id_column)
        if offences2:
            raise WriteRefused(f"FAIL-CLOSED: post-write verification failed for {path}: {offences2}")

        rep = WriteReport(path=str(path), writer=writer, mode=mode, owned_keys=sorted(owned_keys),
                          touched=sorted(touched), rows=len(after), pre_sha16=pre16, post_sha16=_sha16(path),
                          backup=str(backup_path) if backup_path else None)
        if journal:
            rep.record()
        return rep


def append_rows(path: Path, rows: list[dict[str, str]], *, owned_keys: set[str], writer: str,
                id_column: str = "item_id", columns: list[str] | None = None,
                encoding: str = "utf-8", lineterminator: str = "\n",
                backup: bool = True, journal: bool = True) -> WriteReport:
    """APPEND rows to path under the declared append invariant, or refuse (D-401, mode='append').

    The WHOLE artifact is judged, not the supplied rows: every pre-image row must survive unchanged and in place,
    and an added row may only fill the caller's own columns (plan_append). The pre-image is backed up, the write
    is crash-safe, the post-image is re-read and re-judged, and the receipt records how many rows were added.
    """
    path = _receipt_path(path, journal=journal)
    before = read_rows(path, encoding)
    after = before + [dict(r) for r in rows]
    _require_id_column(columns or (list(after[0]) if after else []), id_column, path, writer)

    offences = plan_append(before, after, owned_keys, id_column)
    if offences:
        print("REFUSED append to " + _label(path) + " by " + writer)
        for o in offences:
            print("  !! " + o)
        print("  the ownership set is in config/artifact_ownership.yaml; an append may ADD rows, never edit or "
              "remove one (D-401). Nothing was written.")
        raise WriteRefused(1)

    if journal:
        JOURNAL.parent.mkdir(parents=True, exist_ok=True)
    backup_path: Path | None = _backup(path, writer) if backup else None
    pre16 = _sha16(backup_path) if backup_path else _sha16(path)
    fieldnames = columns or (list(after[0]) if after else [])
    _write_csv_atomic(path, after, fieldnames, encoding=encoding, lineterminator=lineterminator)

    on_disk = read_rows(path, encoding)
    offences2 = plan_append(before, on_disk, owned_keys, id_column)
    if offences2:
        raise WriteRefused("FAIL-CLOSED: post-write verification failed for " + str(path) + ": " + str(offences2))

    rep = WriteReport(path=str(path), writer=writer, mode="append", owned_keys=sorted(owned_keys), touched=[],
                      rows=len(on_disk), added=len(rows),
                      backup=str(backup_path) if backup_path else None, pre_sha16=pre16, post_sha16=_sha16(path))
    if journal:
        rep.record()
    return rep


def suffix_faults(pre: bytes, post: bytes, suffix: bytes) -> list[str]:
    """PURE: the SUFFIX-ONLY verdict over three byte strings (BUG-560/D-2685).

    Every input is a PARAMETER, so the controls that drive this are synthetic and this repository's own bytes can
    never make one pass (BUG-492). It states the only thing an appender to a ledger has to prove: the bytes that
    were there are STILL there, unchanged and in place, and everything after them is what the writer declared.
    """
    faults: list[str] = []
    if post[: len(pre)] != pre:
        faults.append("the write CHANGED bytes before the append point (the pre-image is not a prefix of the "
                      "post-image - an append may never rewrite a line it does not own)")
    if post[len(pre):] != suffix:
        faults.append("the bytes past the pre-image are not the lines this writer declared ("
                      + repr(post[len(pre):][:80]) + " != " + repr(suffix[:80]) + ")")
    return faults


def append_lines(path: Path, lines: list[str], *, writer: str, encoding: str = "utf-8",
                 lineterminator: str = "\n", backup: bool = False, journal: bool = True) -> WriteReport:
    """APPEND whole lines to a LEDGER under the SUFFIX-ONLY invariant, or refuse (BUG-560/D-2685).

    WHY A SECOND APPEND API: append_rows judges CELLS and then regenerates every pre-image line's bytes through
    csv.DictWriter - MEASURED on the owner's fixlog (14 CRLF and 9 LF lines), a declared append that way would
    re-terminate 23 lines of a ledger whose bytes the appender does not own, which is the whole-file byte change
    disguised as an addition that _write_csv_atomic's own docstring warns about. An append that only ever ADDS a
    suffix cannot destroy a foreign cell, so it needs no ownership arbitration - it needs a PROOF of that shape:
    suffix_faults() is checked on the composed bytes BEFORE the write and on the artifact AFTER it (C16).

    backup defaults to False, for write_document's reason: an append does not destroy the pre-image that R-D410
    exists to preserve, and the receipt still records the digest it replaced.
    """
    path = _receipt_path(path, journal=journal)
    # THE LOCK SPANS THE READ, THE COMPOSE, THE REPLACE AND THE RE-READ (BUG-1234, MEASURED 2026-11-04): every
    # step that can observe the artifact must observe ONE generation of it, or the verification below certifies a
    # write that another process has already overwritten.
    with ledger_lock(path):
        pre = path.read_bytes()
        if pre and not pre.endswith((b"\n", b"\r")):
            print("REFUSED append to " + _label(path) + " by " + writer)
            print("  !! the ledger does not END with a line terminator, so an append would JOIN its last line - repair "
                  "the artifact, never the appender (C16). Nothing was written.")
            raise WriteRefused(1)
        if not lines:
            print("REFUSED append to " + _label(path) + " by " + writer)
            print("  !! no lines were declared: an append with nothing to add cannot leave a receipt that says "
                  "anything (C16). Nothing was written.")
            raise WriteRefused(1)
        for ln in lines:
            if "\n" in ln or "\r" in ln:
                print("REFUSED append to " + _label(path) + " by " + writer)
                print("  !! a 'line' carries its own terminator " + repr(ln) + " - a terminator smuggled inside a line "
                      "is a rewrite of the ledger's convention wearing an append's clothes (C16). Nothing was written.")
                raise WriteRefused(1)
        suffix = "".join(ln + lineterminator for ln in lines).encode(encoding)
        pre16 = _sha16(path)
        backup_path: Path | None = _backup(path, writer) if backup else None
        if journal:
            JOURNAL.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=".wg_", suffix=path.suffix)
        _inherit_mode(Path(tmp), path)         # BUG-1540
        try:
            with os.fdopen(fd, "wb") as fh:
                fh.write(pre + suffix)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp, path)
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)
        on_disk = path.read_bytes()
        faults = suffix_faults(pre, on_disk, suffix)
        if faults:
            raise WriteRefused("FAIL-CLOSED: append_lines post-write verification failed for " + str(path) + ": "
                               + str(faults))
        rep = WriteReport(path=str(path), writer=writer, mode="append_lines", owned_keys=[], touched=[], added=len(lines),
                          rows=len(on_disk.decode(encoding, "replace").splitlines()), kind="lines",
                          backup=str(backup_path) if backup_path else None, pre_sha16=pre16, post_sha16=_sha16(path))
        if journal:
            rep.record()
        return rep


def _artifact_spec(path: Path) -> dict:
    """The artifact_ownership.yaml entry for `path`, or {} when the artifact is not declared there.

    Resolved by REPO-RELATIVE path because that is the key the declaration uses: an absolute path in the
    register would move with the checkout and answer "who owns this" with silence (D-3034). A path outside
    the tree has no declaration, and saying so is correct - it is a fixture, not an artifact.
    """
    import yaml
    if not OWNERSHIP.exists():
        return {}
    try:
        rel = path.resolve().relative_to(REPO).as_posix()
    except ValueError:
        return {}
    doc = yaml.safe_load(OWNERSHIP.read_text(encoding="utf-8")) or {}
    return dict(((doc.get("artifacts") or {}).get(rel)) or {})


def document_style() -> dict:
    """The DECLARED canonical rendering of a whole-document artifact, READ from artifact_ownership.yaml.

    WHY A DECLARED WIDTH AND NOT A DEFAULT (C12). A YAML emitter FOLDS a long scalar at the width the DUMPER
    chooses, so the width is not cosmetic: it decides every byte of a record's rendering. MEASURED 2026-10-31
    (BUG-1149): a writer dumped config/decisions.yaml at width 120 to append TWO records and 24,484 lines
    changed - one guessed number re-rendered an append_only registry and destroyed the prefix receipt D-2655
    exists to keep. At 200 the same document re-dumps to bytes that BEGIN with the file it extends, which is
    how the canonical width was identified rather than assumed. Fail-closed when the declaration is absent:
    a width nobody declared is a guess, and a guess is what this function exists to remove.
    """
    import yaml
    if not OWNERSHIP.exists():
        raise WriteRefused("REFUSED: config/artifact_ownership.yaml is absent - the declared document_style "
                           "is the ONLY source for how a whole-document artifact is rendered (C12)")
    doc = yaml.safe_load(OWNERSHIP.read_text(encoding="utf-8")) or {}
    style = dict(doc.get("document_style") or {})
    if not style.get("yaml_width"):
        raise WriteRefused("REFUSED: config/artifact_ownership.yaml declares no document_style.yaml_width - "
                           "every writer would have to guess the emitter width, and MEASURED 2026-10-31 a "
                           "wrong guess rewrote an append_only registry (BUG-1149)")
    #: BUG-1540: the mode a NEW artifact is created with. Required, for the same reason the width is: `mkstemp`
    #: creates 0600 and that inheritance is what silently narrowed 932 files, so leaving it to the umask is leaving
    #: it to an accident. Declared in OCTAL TEXT so the value reads as permissions rather than as a decimal 420.
    return style


def canonical_text(doc: object) -> str:
    """The canonical text of a whole-document YAML artifact: the ONE place its emitter settings live.

    Readers of this function must not pass a width: the value comes from config/artifact_ownership.yaml
    #document_style, so two writers of the same artifact cannot render it two ways (D-3034 - one home).
    """
    import yaml
    style = document_style()
    return yaml.safe_dump(doc, sort_keys=False, allow_unicode=True,
                          default_flow_style=bool(style.get("default_flow_style", False)),
                          width=int(style["yaml_width"]))


def style_faults(path: Path) -> list[str]:
    """Does this document artifact EQUAL its own canonical rendering? A fault names the first divergent line.

    This is the red loop for BUG-1149: it went RED on a width-120 rendering of config/decisions.yaml and GREEN
    once the registry was written at the declared width. It measures a RENDERING, not a meaning - two texts can
    be semantically equal and still be a fault here, and that is the point: a registry whose bytes nobody can
    re-derive is a second home for its own content (D-3280 clause 5).
    """
    import yaml
    if not path.is_file():
        return [_label(path) + ": absent - a declared registry that does not exist cannot equal its rendering"]
    text = path.read_text(encoding="utf-8")
    try:
        want = canonical_text(yaml.safe_load(text))
    except WriteRefused as exc:                      # the DECLARATION is missing: report it, do not guess
        return [str(exc)]
    except yaml.YAMLError as exc:
        return [_label(path) + ": not parseable as YAML (" + str(exc).splitlines()[0] + ")"]
    if text == want:
        return []
    got_lines, want_lines = text.splitlines(), want.splitlines()
    first = 0
    while first < min(len(got_lines), len(want_lines)) and got_lines[first] == want_lines[first]:
        first += 1
    return [_label(path) + ": bytes differ from the file's own canonical rendering (width "
            + str(document_style()["yaml_width"]) + ") at line " + str(first + 1) + " ("
            + str(len(got_lines)) + " lines on disk vs " + str(len(want_lines)) + " rendered); "
            + "re-write it through write_guard.canonical_text, never through a hand-chosen emitter width"]


def checked_style_faults(path: Path, text: str, checked: list[str] | None = None) -> list[str]:
    """A document the style rail CHECKS must be written as its own canonical rendering (BUG-1203).

    WHY (D-3280/BUG-1203). `write_document` proves the bytes on disk are the bytes it was GIVEN, never that they
    are the emitter's: it re-reads and compares to `text`, but `text` itself may be a hand-authored append that
    is not the document's own `canonical_text`. For the registries named by
    config/artifact_ownership.yaml#document_style.checked (the ONE list `--check-style` enforces), the canonical
    rendering is the single legal byte form, so a write that is not its own canonical rendering is REFUSED at the
    one writer every route funnels through - not left to a ladder rail that runs minutes later and after the
    bytes are already published (a door is a repair route; a scan is a favour, C27/D-2655).

    The repair route is the message, never a guess: write through `write_guard.canonical_text`
    (scripts/recompute_decision_summary.py --mint / --restore-rendering), never a hand-chosen emitter width.
    A path outside the tree, or a document with no declared style, is not checked (it is a fixture).
    """
    import yaml
    if checked is None:
        try:
            checked = [str(c) for c in (document_style().get("checked") or [])]
        except WriteRefused:
            return []  # no declared style -> nothing is checked (a fixture, not a styled registry)
    try:
        rel = path.resolve().relative_to(REPO).as_posix()
    except ValueError:
        return []  # outside the tree: a fixture, never a checked registry
    if rel not in [str(c) for c in checked]:
        return []
    try:
        want = canonical_text(yaml.safe_load(text))
    except yaml.YAMLError as exc:
        return [_label(path) + ": not parseable as YAML (" + str(exc).splitlines()[0] + "), so it cannot equal "
                "its canonical rendering (width " + str(document_style()["yaml_width"]) + ")"]
    if text != want:
        return [_label(path) + ": the written bytes are NOT the file's own canonical rendering (width "
                + str(document_style()["yaml_width"]) + "), so this hand-authored append would make the registry "
                "unequal to itself from the FIRST byte it lands (BUG-1203/BUG-1149); write it through "
                "write_guard.canonical_text - scripts/recompute_decision_summary.py --mint / --restore-rendering "
                "- never a hand-chosen emitter width"]
    return []


def document_prefix_faults(pre: bytes, post: bytes, spec: dict, writer: str = "") -> list[str]:
    """An artifact declared append_only may only be EXTENDED - measured on its RECORDS, not on its bytes.

    WHY (D-2655, BUG-1149). config/decisions.yaml declares `mutability: append_only` and states that a record is
    never rewritten in place and NO existing key may be rewritten by any writer. A whole-document regeneration
    of that file is legal to `write_document` - its only document declaration is OWNED_ANY - so the guard used
    to accept a write that re-rendered all 1,375 existing records. The rule the guard already holds for LEDGERS
    (suffix_faults, BUG-560/D-2685) applies to DOCUMENTS by the same argument.

    WHAT IS MEASURED, AND WHY NOT A BYTE PREFIX (D-3273). The first version of this check demanded that the
    pre-image be a byte prefix of the post-image, and it REFUSED the repair of its own defect: restoring a
    mis-rendered registry changes bytes while changing no record. A byte rule measures RENDERING; the
    append_only contract is about RECORDS. So the check is taken at the level the contract names: every
    top-level key must be unchanged, and a key that differs must be a list whose pre-image is its own PREFIX
    (an extension). Both paths are ACCEPTED: a byte prefix (the ledger shape, cheapest evidence), or a parsed
    document that only extends. A pure re-render (no record touched) is therefore legal - which is what makes
    `canonical_text` able to repair a registry at all, and what keeps the remedy reachable (D-3273 clause 3).
    """
    if str(spec.get("mutability") or "") != "append_only":
        return []
    if not pre:
        return []
    #: NO BYTE-PREFIX FAST PATH, deliberately: `records:` followed by a new top-level key appends bytes while
    #: growing the document, and that is the BUG-505 shape this artifact's own note says records-only removed.
    #: A byte prefix is evidence of an extension, never a substitute for reading which records moved.
    import yaml
    try:
        before = yaml.safe_load(pre)
        after = yaml.safe_load(post)
    except yaml.YAMLError as exc:
        return ["the pre-image or the new text is not parseable as YAML (" + str(exc).splitlines()[0] + "), so "
                "the only evidence available would be a byte prefix and there is none: an artifact declared "
                "mutability=append_only may only be EXTENDED"]
    if not isinstance(before, dict) or not isinstance(after, dict):
        return ["the document is not a mapping, so 'which records changed' cannot be read: bytes differ and the "
                "shapes are " + type(before).__name__ + " -> " + type(after).__name__ + ". An artifact declared "
                "mutability=append_only may only be EXTENDED"]
    faults: list[str] = []
    added = [k for k in after if k not in before]
    if added:
        faults.append("top-level key(s) added: " + ", ".join(sorted(added)) + " - a record is appended INSIDE the "
                      "records list, never as a new top-level key (the BUG-505 shape)")
    for key in before:
        old, new = before[key], after.get(key)
        if old == new:
            continue
        if isinstance(old, list) and isinstance(new, list) and new[:len(old)] == old:
            continue                                     # an EXTENSION of that list: the legal append
        faults.append("'" + str(key) + "' changed without being EXTENDED ("
                      + (str(len(old)) + " -> " + str(len(new)) + " item(s)"
                         if isinstance(old, list) and isinstance(new, list) else type(old).__name__ + " -> "
                         + type(new).__name__)
                      + "): an artifact declared mutability=append_only may add records, never rewrite one. "
                      "Append the new records (scripts/recompute_decision_summary.py --mint), or append a "
                      "SUPERSEDING record for a correction (D-2655, BUG-1149)")
    #: THE DECLARED WRITER OF RECORD IS THE ONE IDENTITY ALLOWED TO SPLICE (D-2693/BUG-583). The artifact's own
    #: declaration names it and its note describes the NAMED route it may exercise (a pinned `state:` cell, proved
    #: by that writer's own controls). Refusing here would make this rail a DEAD END for the only route that may
    #: edit a published cell (D-3273 clause 3), so the permission is READ from the declaration and never typed
    #: into a caller. A scratch script in temp/ is not that identity - which is exactly the case this catches.
    if faults and writer and str(spec.get("writer_of_record") or "") == writer:
        print("NOTE: " + writer + " is the DECLARED writer of record for this artifact and rewrote published "
              "record(s); the declaration is the permission (D-2693 route) and that writer's own controls prove "
              "the splice moved only what it declared")
        return []
    return faults


def write_document(path: Path, text: str, *, writer: str, owned_keys: set[str],
                   backup: bool = False, journal: bool = True) -> WriteReport:
    """Write a WHOLE-DOCUMENT artifact (JSON/YAML/text) crash-safely, or refuse (D-401/I1).

    A document has no cells, so the cell invariant cannot be applied to it: the only legal declaration is a
    whole-file regeneration, and anything else is REFUSED - "the guard ran" must never be readable as "every
    writer's cells were protected". `backup` defaults to False because a DERIVED artifact's pre-image is
    regenerable by definition: evidence keeps its backups (R-D410), derived output does not need one - while the
    receipt still records the pre-image it replaced.

    ONE MORE TEETH, added 2026-10-31 (BUG-1149): an artifact whose declaration says `mutability: append_only`
    may only be EXTENDED. A whole-document write to it is refused unless the pre-image is a byte prefix of the
    new bytes, so "regenerate the file" can no longer re-render 1,375 published records on the way to appending
    two of them. See document_prefix_faults.
    """
    if owned_keys != {OWNED_ANY}:
        print("REFUSED document write to " + _label(path) + " by " + writer)
        print("  !! a document is not cell-partitioned, so owned_keys=" + str(sorted(owned_keys)) + " cannot be "
              "honoured (D-401); declare OWNED_ANY for a whole-file regeneration")
        raise WriteRefused(1)
    path = _receipt_path(path, journal=journal)
    pre16 = _sha16(path)
    #: An append_only document may be EXTENDED, never re-rendered (BUG-1149). Checked BEFORE anything lands,
    #: because the failure this prevents is a silent rewrite of published bytes, and a backup is not an undo.
    pre_bytes = path.read_bytes() if path.is_file() else b""
    prefix_faults = document_prefix_faults(pre_bytes, text.encode("utf-8"), _artifact_spec(path), writer)
    if prefix_faults:
        print("REFUSED document write to " + _label(path) + " by " + writer)
        for fault in prefix_faults:
            print("  !! " + fault)
        raise WriteRefused(1)
    #: BUG-1203: a CHECKED registry must land as its own canonical rendering. Checked AFTER the prefix check so a
    #: rewrite of published records (the append_only offence) is reported first; both are doors, and both refuse.
    canon_faults = checked_style_faults(path, text)
    if canon_faults:
        print("REFUSED document write to " + _label(path) + " by " + writer)
        for fault in canon_faults:
            print("  !! " + fault)
        raise WriteRefused(1)
    backup_path: Path | None = _backup(path, writer) if backup else None
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=".wg_", suffix=path.suffix)
    _inherit_mode(Path(tmp), path)             # BUG-1540
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as fh:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
    if path.read_text(encoding="utf-8") != text:
        raise WriteRefused("FAIL-CLOSED: post-write verification failed for " + str(path)
                           + ": the bytes on disk are not the bytes written (C6)")
    rep = WriteReport(path=str(path), writer=writer, mode="regenerate", owned_keys=sorted(owned_keys),
                      touched=[], rows=0, kind="document",
                      backup=str(backup_path) if backup_path else None,
                      pre_sha16=pre16, post_sha16=_sha16(path))
    if journal:
        rep.record()
    return rep


def declared_writers() -> tuple[dict[str, list[tuple[str, str]]], dict]:
    """Map every declared writer_of_record to its (artifact, guard_exemption) pairs + the coverage ceiling."""
    import sys as _sys
    _sys.path.insert(0, str(REPO / "scripts"))
    import yaml
    if not OWNERSHIP.exists():
        raise SystemExit("FAIL-CLOSED (D-401): config/artifact_ownership.yaml is absent - the ownership "
                         "declaration is the ONLY source for who writes what, so nothing can be audited")
    doc = yaml.safe_load(OWNERSHIP.read_text(encoding="utf-8")) or {}
    out: dict[str, list[tuple[str, str]]] = {}
    for name, spec in (doc.get("artifacts") or {}).items():
        w = str((spec or {}).get("writer_of_record") or "")
        if w:
            out.setdefault(w, []).append((str(name), str((spec or {}).get("guard_exemption") or "")))
    return out, dict(doc.get("guard_coverage") or {})


def guard_call_sites(path: Path) -> tuple[bool, str]:
    """AST-scan a script for a REAL guard call site: an import PLUS a call, never a mention.

    A grep for the module name matches a comment or a string; an import with no call is a script that declares
    the discipline and does not apply it - the exact state in which BUG-478 blanked 148 owner cells.
    """
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except (OSError, SyntaxError) as exc:
        return False, "unparseable (" + type(exc).__name__ + ")"
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            mod = node.module or ""
            if mod.endswith("write_guard"):
                names |= {a.asname or a.name for a in node.names}
            else:
                # `from lib import write_guard` is the repo's OWN idiom and was INVISIBLE here (BUG-492, measured
                # 2026-09-25): the audit reported DRIFT for two writers that genuinely CALL the guard, and a false
                # DRIFT teaches the owner to ignore the rail exactly as a false OK does.
                names |= {a.asname or a.name for a in node.names if a.name == "write_guard"}
        elif isinstance(node, ast.Import):
            names |= {a.asname or a.name.split(".")[0] for a in node.names if a.name.endswith("write_guard")}
    calls: list[str] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        f = node.func
        fn = f.attr if isinstance(f, ast.Attribute) else (f.id if isinstance(f, ast.Name) else "")
        root = f.value.id if isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) else ""
        # A guard call must be BOUND by an import above: `write_guard.x(...)` with no import of write_guard is
        # not a call site, it is an unfalsifiable mention (BUG-492). The former `or root == "write_guard"` clause
        # accepted it, which made the rail's own OK unauditable.
        if fn in GUARD_CALLS and (fn in names or root in names):
            calls.append(fn)
    if not names:
        return False, "never imports the guard"
    if not calls:
        return False, "imports the guard but CALLS nothing (" + ", ".join(sorted(names)) + ")"
    return True, "calls " + ", ".join(sorted(set(calls)))


def audit(record: bool = False) -> int:
    """Join the DECLARED writer_of_record set to reality (D-401/I1): who actually goes through the guard.

    BUG-660: `record` gates the coverage-metric emission. An audit is a PROBE - it reports, never writes; the
    guard_writers_guarded metric is only published into governance/METRICS.jsonl when --record is given.

    MEASURED 2026-09-25: 0 of 6 declared script writers imported this module, so the ownership invariant that
    exists to prevent BUG-478 was DECLARED and UNENFORCED. A writer with no call site is therefore either DRIFT
    (nobody declared why) or a DECLARED, REASONED exemption counted against a SHRINK-ONLY ceiling - the debt is
    loud, joined to reality, and cannot grow by edit. Tri-state (BUG-457): 0 all guarded | 1 drift | 2 owed.
    """
    import sys as _sys
    _sys.path.insert(0, str(REPO / "scripts"))
    from lib.measure import emit_metric
    writers, cov = declared_writers()
    guarded: list[str] = []
    unguarded: list[str] = []
    non_code: list[str] = []
    drift: list[str] = []
    for w, pairs in sorted(writers.items()):
        reasons = [r for _, r in pairs if r]
        if not w.endswith(".py"):
            if reasons:
                non_code.append(w + " (declared non-script: " + reasons[0][:100] + ")")
            else:
                drift.append("writer_of_record " + w + " is not a script and declares no guard_exemption - the "
                             "guard's jurisdiction is code, and that has to be SAID, not assumed")
            continue
        p = REPO / w
        if not p.exists():
            drift.append("declared writer_of_record " + w + " does not exist (declared by "
                         + ", ".join(a for a, _ in pairs) + ") - a writer nobody can inspect enforces nothing")
            continue
        ok, detail = guard_call_sites(p)
        if ok:
            guarded.append(w + " (" + detail + ")")
        elif reasons:
            unguarded.append(w + " (" + detail + "; declared exemption: " + reasons[0][:130] + ")")
        else:
            drift.append("declared writer_of_record " + w + " " + detail + " and declares no guard_exemption - "
                         "the D-401 ownership invariant is unenforced for it (BUG-478 class)")
    ceiling = int(cov.get("max_unguarded", -1))
    if not cov:
        drift.append("config/artifact_ownership.yaml declares no guard_coverage.max_unguarded - an unguarded "
                     "writer count with no ceiling can grow silently (BUG-491 class)")
    elif ceiling < 0:
        drift.append("guard_coverage declares max_unguarded with no numeric max - a ceiling with no number is a "
                     "comment")
    elif len(unguarded) > ceiling:
        drift.append("guard coverage: " + str(len(unguarded)) + " declared script writer(s) do not call the "
                     "guard, above the SHRINK-ONLY ceiling " + str(ceiling) + " - the audit is not a formality, "
                     "and an exemption may never RAISE this number (that is a decision, not an edit)")
    total = len(guarded) + len(unguarded)
    if record:
        emit_metric("guard_writers_guarded", float(len(guarded)),
                    population="every script declared as writer_of_record in config/artifact_ownership.yaml",
                    denominator=total, ruler="config/artifact_ownership.yaml",
                    note=str(len(unguarded)) + " unguarded (declared debt, ceiling " + str(ceiling) + "); "
                         + str(len(non_code)) + " declared non-script writer(s)")
    for g in guarded:
        print("  ok  guarded: " + g[:150])
    for u in unguarded:
        print("  ->  UNGUARDED (declared debt): " + u[:230])
    for n in non_code:
        print("  ok  not code: " + n[:150])
    if drift:
        print("FAIL write_guard audit (D-401/I1):")
        for d in drift:
            print("  !!", d)
        return 1
    if unguarded:
        print("owner-owed (loud, NOT fatal - BUG-457): " + str(len(guarded)) + "/" + str(total) + " declared "
              "script writer(s) call the guard; the shrink-only ceiling is " + str(ceiling) + " - routing one "
              "through the guard LOWERS it")
        return 2
    print("ok write_guard audit: all " + str(total) + " declared script writer(s) call the guard (D-401/I1)")
    return 0


def _selftest_counts() -> tuple[int, int]:
    """The two counts the selftest's verdict PRINTS, DERIVED from the selftest that just ran (BUG-492 class).

    MEASURED 2026-09-27: the verdict claimed "13 invariants ... the 5 expected refusals" while the body held 10
    numbered invariants and 6 refusal sites, and HEAD claimed "10 ... the 5" before the append_lines work. A
    number in prose that nothing measures is the defect BUG-582 names, one level down: it drifts the moment an
    invariant is added, and the verdict is the one line a reader trusts. So both are READ off the source of the
    function that just ran - the numbered `# N.` invariants and the `except WriteRefused` refusal sites - and
    counting beats transcribing (the session_seed rule: a derived count is never restated).
    """
    import inspect as _inspect
    import re as _re

    src = _inspect.getsource(selftest)
    # a numbered comment may DECLARE A RANGE ("# 11-13." tells the reader three invariants), so the count is
    # the SIZE of the spans the author wrote, not the number of comments - and it is the author's own claim.
    spans = _re.findall(r"^\s+# (\d+)(?:-(\d+))?\.", src, _re.M)
    invariants = sum((int(hi) - int(lo) + 1) if hi else 1 for lo, hi in spans)
    return invariants, src.count("except WriteRefused")


def selftest() -> int:
    """Assert the refusals this module claims, on a throwaway artifact. A guard nobody tested is a hope.

    The EXPECTED refusals are asserted with their output captured: printing them with the same `!!` token a real
    offence carries made `just health` show FAIL-looking lines that were not failures (hygiene, 2026-09-25).
    """
    import sys as _sys
    import tempfile as _tf

    import yaml
    with _tf.TemporaryDirectory() as td:
        p = Path(td) / "a.csv"
        base = [{"item_id": "R001", "mine": "x", "owner": "KEEP"}]
        p.write_text("item_id,mine,owner\nR001,x,KEEP\n", encoding="utf-8")
        # 1. an owned edit lands and preserves the foreign cell
        rep = write_rows(p, [{"item_id": "R001", "mine": "y"}],
                         owned_keys={"mine"}, writer="selftest", backup=False, journal=False)
        got = read_rows(p)[0]
        assert got["mine"] == "y" and got["owner"] == "KEEP", f"merge failed: {got}"
        assert rep.touched == ["mine"], f"touched={rep.touched}"
        # 2. an edit to a foreign cell is REFUSED, and nothing is written
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                write_rows(p, [{"item_id": "R001", "mine": "y", "owner": "DESTROYED"}],
                           owned_keys={"mine"}, writer="selftest", backup=False, journal=False)
            raise AssertionError("a foreign-cell edit was NOT refused")
        except WriteRefused:
            pass
        assert read_rows(p)[0]["owner"] == "KEEP", "a refused write still mutated the artifact"
        # 3. a row-count change is refused unless OWNED_ANY is declared
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                write_rows(p, [], owned_keys={"mine"}, writer="selftest", backup=False, journal=False)
            raise AssertionError("a row-count change was NOT refused")
        except WriteRefused:
            pass
        # 4. OWNED_ANY is honoured (a declared regeneration)
        rep = write_rows(p, [{"item_id": "R001", "mine": "z", "owner": "REGEN"}],
                         owned_keys={OWNED_ANY}, writer="selftest", backup=False, journal=False)
        assert rep.touched and read_rows(p)[0]["owner"] == "REGEN"
        # 5. a DOCUMENT write without OWNED_ANY is REFUSED (a document has no cells to arbitrate)
        d = Path(td) / "d.json"
        d.write_text('{"a": 1}' + chr(10), encoding="utf-8")
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                write_document(d, '{"a": 2}' + chr(10), writer="selftest", owned_keys={"a"},
                               backup=False, journal=False)
            raise AssertionError("a cell-scoped document write was NOT refused")
        except WriteRefused:
            pass
        assert d.read_text(encoding="utf-8") == '{"a": 1}' + chr(10), "a refused document write still mutated it"
        # 6. an OWNED_ANY document write lands, and its receipt carries the PRE-image it replaced
        rep = write_document(d, '{"a": 2}' + chr(10), writer="selftest", owned_keys={OWNED_ANY},
                             backup=False, journal=False)
        assert rep.kind == "document" and rep.pre_sha16 != rep.post_sha16, rep
        assert d.read_text(encoding="utf-8") == '{"a": 2}' + chr(10), "the document write did not land"
        # 7. a declared APPEND lands: the pre-image survives byte-for-byte and the lines keep their terminator
        a = Path(td) / "j.csv"
        a.write_text("item_id,mine,owner\nR001,x,KEEP\n", encoding="utf-8")
        rep = append_rows(a, [{"item_id": "R002", "mine": "new"}], owned_keys={"mine"}, writer="selftest",
                          backup=False, journal=False)
        assert rep.mode == "append" and rep.added == 1 and rep.touched == [], rep
        body = a.read_text(encoding="utf-8")
        assert body == "item_id,mine,owner\nR001,x,KEEP\nR002,new,\n", repr(body)
        assert "\r" not in body, "the append re-terminated lines it does not own (CRLF)"
        # 8. the append INVARIANT: an edited/blanked pre-image row is an offence (the BUG-478 class), and the API
        #    cannot be used to smuggle it, because an added row may not reuse an existing id
        off = plan_append([{"item_id": "R001", "mine": "x", "owner": "KEEP"}],
                          [{"item_id": "R001", "mine": "x", "owner": "BLANKED"}], {"mine"}, "item_id")
        assert off and "would CHANGE" in off[0], off
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                append_rows(a, [{"item_id": "R001", "mine": "smuggled"}], owned_keys={"mine"}, writer="selftest",
                            backup=False, journal=False)
            raise AssertionError("an id-reusing append was NOT refused")
        except WriteRefused:
            pass
        # 9. an added row may not populate a column the caller does not own
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                append_rows(a, [{"item_id": "R003", "mine": "y", "owner": "I/O"}], owned_keys={"mine"},
                            writer="selftest", backup=False, journal=False)
            raise AssertionError("an append writing a foreign column was NOT refused")
        except WriteRefused:
            pass
        # 10. truncation is an offence, and a refused append wrote nothing
        off = plan_append([{"item_id": "R001", "mine": "x"}], [], {"mine"}, "item_id")
        assert off and "truncation" in off[0], off
        assert a.read_text(encoding="utf-8") == body, "a refused append still mutated the artifact"
        # 11-13. the SUFFIX-ONLY append rule (BUG-560/D-2685): printed BY NAME, because a mutation is SEEN through
        #    its own marker (D-2676(iv)) and an assert names a line, not a control.
        _ctl = [("suffix_only_append_reports_a_changed_pre_image", bool(suffix_faults(b"a\n", b"z\n", b"")), True),
                ("suffix_only_append_reports_bytes_the_writer_did_not_declare",
                 bool(suffix_faults(b"a\n", b"a\nx\n", b"")), True),
                ("suffix_only_append_is_silent_for_the_declared_suffix",
                 bool(suffix_faults(b"a\n", b"a\nb\n", b"b\n")), False)]
        for _n, _got, _want in _ctl:
            print(("ok   selftest/" if _got == _want else "FAIL selftest/") + _n)
        if any(_got != _want for _n, _got, _want in _ctl):
            return 1
        led = Path(td) / "led.csv"
        led.write_text("a,b\r\nc,d\n", encoding="utf-8")   # a MIXED-terminator ledger (the MEASURED fixlog shape)
        _pre = led.read_bytes()
        _rep = append_lines(led, ["e,f"], writer="selftest", lineterminator="\n", journal=False)
        _post = led.read_bytes()
        assert _post[:_pre.__len__()] == _pre, "the append changed the pre-image bytes"
        assert _post[_pre.__len__():] == b"e,f\n", repr(_post[_pre.__len__():])
        assert _rep.added == 1 and _rep.mode == "append_lines", _rep
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                append_lines(led, ["g,h\n"], writer="selftest", journal=False)
            raise AssertionError("a line carrying its own terminator was NOT refused")
        except WriteRefused:
            pass
        assert led.read_bytes() == _post, "a refused append still mutated the ledger"
        # 14-16. the PRE-IMAGE STORE'S CONTAINMENT rule (BUG-560 class): the artifact whose pre-image a writer
        #    keeps must BE an artifact of the audited tree, or the store an auditor reads cannot be read.
        _outside = Path(td) / "a.csv"                       # a system-temp fixture: OUTSIDE the audited tree
        _deposits = sorted(q.name for q in BACKUP_DIR.iterdir()) if BACKUP_DIR.is_dir() else []
        _pre_rows = read_rows(_outside)
        _refused = False
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                write_rows(_outside, [{"item_id": "R001", "mine": "z2", "owner": "REGEN"}], owned_keys={OWNED_ANY},
                           writer="selftest", journal=False)   # backup=DEFAULT True on purpose: the leak's own call
        except WriteRefused:
            _refused = True
        _post = sorted(q.name for q in BACKUP_DIR.iterdir()) if BACKUP_DIR.is_dir() else []
        _ctl2 = [
            ("an_out_of_tree_artifact_is_reported_where_its_pre_image_would_land", bool(pre_image_faults(_outside)), True),
            ("an_artifact_of_the_tree_owns_its_pre_image",
             pre_image_faults(REPO / "config" / "artifact_ownership.yaml"), []),
            ("the_pre_image_store_refuses_an_out_of_tree_artifact", _refused, True),
            ("a_refused_pre_image_deposits_nothing_and_writes_nothing",
             _post == _deposits and read_rows(_outside) == _pre_rows, True),
        ]
        for _n, _got, _want in _ctl2:
            print(("ok   selftest/" if _got == _want else "FAIL selftest/") + _n)
        if any(_got != _want for _n, _got, _want in _ctl2):
            return 1
        # 17. A RECEIPT PATH IS RESOLVED BEFORE IT IS JOURNALLED (BUG-1026 instance 2). A relative path must
        #    join the live file; a journaled write outside the tree must be refused; a fixture (journal=False)
        #    may still live outside, because it leaves no receipt.
        _relative = _receipt_path(Path("config/decisions.yaml"), journal=True)
        _outside_refused = False
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                _receipt_path(_outside, journal=True)
        except WriteRefused:
            _outside_refused = True
        _ctl3 = [
            ("a_relative_receipt_path_resolves_to_the_live_file", _relative == REPO / "config" / "decisions.yaml", True),
            ("a_journaled_path_outside_the_tree_is_refused", _outside_refused, True),
            ("a_fixture_without_a_receipt_may_live_outside", _receipt_path(_outside, journal=False) == _outside.resolve(), True),
        ]
        for _n, _got, _want in _ctl3:
            print(("ok   selftest/" if _got == _want else "FAIL selftest/") + _n)
        if any(_got != _want for _n, _got, _want in _ctl3):
            return 1
        # 18-20. THE DOCUMENT RENDERING IS DECLARED, AND AN append_only DOCUMENT MAY ONLY BE EXTENDED
        #    (BUG-1149). The width is READ from config/artifact_ownership.yaml#document_style, so a candidate
        #    fault below proves the RESOLVED value is applied, not a value this test typed.
        _width = int(document_style()["yaml_width"])
        _doc = {"recs": [{"id": "A", "note": "x " * 120}, {"id": "B", "note": "y"}]}
        _canon = canonical_text(_doc)
        _tmpdir = Path(td)
        _good = _tmpdir / "canon.yaml"
        _good.write_text(_canon, encoding="utf-8")
        _bad = _tmpdir / "rewrapped.yaml"
        _bad.write_text(yaml.safe_dump(_doc, sort_keys=False, allow_unicode=True, width=40), encoding="utf-8")
        _pre = b"records:\n- id: A\n  note: " + b"z" * 10 + b"\n"   # a MAPPING: records is the list
        #: the route's NOTE is captured, not printed: a selftest that emits a line a reader has to classify is
        #: the hygiene defect this file's own docstring records (2026-09-25).
        with contextlib.redirect_stdout(io.StringIO()):
            _route = document_prefix_faults(b"records:\n- id: A\n  state: OLD\n",
                                            b"records:\n- id: A\n  state: NEW\n",
                                            {"mutability": "append_only",
                                             "writer_of_record": "scripts/recompute_decision_summary.py"},
                                            "scripts/recompute_decision_summary.py")
        _ctl4 = [
            ("canonical_text_applies_the_DECLARED_width", ("\n    " in _canon) and (max(len(q) for q in _canon.splitlines()) > 40), True),
            ("a_canonically_rendered_document_has_no_style_fault", style_faults(_good), []),
            ("a_re-wrapped_document_is_a_named_style_fault", bool(style_faults(_bad)), True),
            #: BUG-1203 controls: a CHECKED registry must be written as its own canonical rendering. A non-canonical
            #: text at a checked path is refused; the same text at an unchecked path is silent; a canonical text at
            #: a checked path is silent. The checked list is passed explicitly so the control never reads the real
            #: declaration (and never touches the real file - it only re-renders the given bytes).
            ("a_hand_authored_append_to_a_checked_registry_is_refused",
             bool(checked_style_faults(REPO / "config" / "decisions.yaml", yaml.safe_dump(_doc, sort_keys=False, allow_unicode=True, width=40), checked=["config/decisions.yaml"])), True),
            ("a_canonical_write_to_a_checked_registry_is_silent",
             checked_style_faults(REPO / "config" / "decisions.yaml", _canon, checked=["config/decisions.yaml"]), []),
            ("a_write_to_an_unchecked_path_is_not_style_gated",
             checked_style_faults(REPO / "config" / "decisions.yaml", yaml.safe_dump(_doc, sort_keys=False, allow_unicode=True, width=40), checked=["config/task_register.yaml"]), []),
            ("an_append_only_document_may_be_extended", document_prefix_faults(_pre, _pre + b"- id: B\n", {"mutability": "append_only"}), []),
            ("a_re-rendered_append_only_document_is_refused",
             bool(document_prefix_faults(_pre, b"- id: A\n  note: " + b"q" * 10 + b"\n", {"mutability": "append_only"})), True),
            #: the RECORD-level reading (D-3273): a pure re-render of the same records is legal - it is what lets
            #: canonical_text repair a mis-rendered registry - while a REWRITE of a record is an offence.
            ("a_data_preserving_re-render_of_an_append_only_document_is_legal",
             document_prefix_faults(b"records:\n- id: A\n  note: '" + b"z" * 40 + b"'\n",
                                    b"records:\n- id: A\n  note: >-\n    " + b"z" * 40 + b"\n",
                                    {"mutability": "append_only"}), []),
            ("a_rewritten_record_in_an_append_only_document_is_refused",
             bool(document_prefix_faults(b"records:\n- id: A\n  note: zzz\n",
                                         b"records:\n- id: A\n  note: qqq\n",
                                         {"mutability": "append_only"})), True),
            ("an_append_only_document_may_not_grow_a_new_top_level_key",
             bool(document_prefix_faults(b"records:\n- id: A\n", b"records:\n- id: A\nsummary:\n  total: 1\n",
                                         {"mutability": "append_only"})), True),
            #: D-2693's splice is a NAMED route exercised by the artifact's DECLARED writer; the permission is read
            #: from the declaration, so the rail is not a dead end - and a scratch script is still refused.
            ("a_rewrite_by_a_SCRATCH_writer_is_refused",
             bool(document_prefix_faults(b"records:\n- id: A\n  state: OLD\n", b"records:\n- id: A\n  state: NEW\n",
                                         {"mutability": "append_only",
                                          "writer_of_record": "scripts/recompute_decision_summary.py"},
                                         "temp/sync_t318.py")), True),
            ("a_rewrite_by_the_DECLARED_writer_of_record_is_the_route", _route, []),
            ("a_derived_document_may_be_regenerated_wholesale",
             document_prefix_faults(_pre, b"anything\n", {"mutability": "derived_regenerable"}), []),
        ]
        for _n, _got, _want in _ctl4:
            print(("ok   selftest/" if _got == _want else "FAIL selftest/") + _n)
        if any(_got != _want for _n, _got, _want in _ctl4):
            return 1
        #: a REFUSAL must leave the file alone: the append_only branch of write_document is exercised for real,
        #: by patching the DECLARATION (never the rule), and the bytes on disk must be the bytes that were there
        #: before it was refused.
        from unittest import mock as _mock
        _owned = _tmpdir / "append_only.yaml"
        _owned.write_text(_canon, encoding="utf-8")
        _before = _owned.read_bytes()
        _was_refused = False
        try:
            with _mock.patch.object(_sys.modules[__name__], "_artifact_spec",
                                    return_value={"mutability": "append_only"}):
                #: the write must CHANGE a published record - a data-preserving re-render is LEGAL (it is how
                #: canonical_text repairs a registry), so the refusal is asserted on a REWRITE, not on a reformat.
                _mutated = {"recs": [dict(_doc["recs"][0], note="q "), _doc["recs"][1]]}
                with contextlib.redirect_stdout(io.StringIO()):
                    write_document(_owned, canonical_text(_mutated), writer="selftest", owned_keys={OWNED_ANY},
                                   journal=False)
        except WriteRefused:
            _was_refused = True
        assert _was_refused and _owned.read_bytes() == _before, \
            "a refused append_only regeneration still mutated the file"
        print("ok   selftest/a_refused_append_only_regeneration_writes_nothing")
        # 21. TWO PROCESSES APPENDING AT ONCE MUST BOTH LAND - and this control proves it can TELL (BUG-1234,
        #     MEASURED 2026-11-04). The same workload runs twice over one ledger: once through append_lines, once
        #     through a deliberate UNLOCKED reimplementation of read-compose-replace. The unlocked run is the NULL
        #     BASELINE (D-3273): if it loses NOTHING, the workload never entered the race and the locked pass
        #     certifies nothing - so the control answers UNMEASURED (2) instead of ok. Without the lock the locked
        #     run loses rows; that is the reading this control exists to keep honest.
        _race_src = _tmpdir / "race_worker.py"
        _race_src.write_text(
            "import os, sys\n"
            "sys.path.insert(0, " + repr(str(REPO)) + ")\n"
            "from pathlib import Path\n"
            "from scripts.lib.write_guard import append_lines\n"
            "p, tag, n, unlocked = Path(sys.argv[1]), sys.argv[2], int(sys.argv[3]), sys.argv[4] == '1'\n"
            "for i in range(n):\n"
            "    line = tag + '-' + str(i)\n"
            "    if unlocked:\n"
            "        tmp = p.with_name(p.name + '.race' + tag + str(i))\n"
            "        tmp.write_bytes(p.read_bytes() + (line + chr(10)).encode())\n"
            "        os.replace(tmp, p)\n"
            "    else:\n"
            "        append_lines(p, [line], writer='selftest-race', journal=False)\n",
            encoding="utf-8")
        _conc = _tmpdir / "concurrent.jsonl"
        _workers, _per_worker = 4, 25

        def _run_race(unlocked: bool) -> int:
            """Run the declared number of writer PROCESSES over one ledger; return the rows that survived."""
            import subprocess as _sp
            _conc.write_text("", encoding="utf-8")
            _procs = [_sp.Popen([_sys.executable, str(_race_src), str(_conc), "w" + str(k), str(_per_worker),
                                 "1" if unlocked else "0"], stdout=_sp.DEVNULL, stderr=_sp.PIPE, text=True)
                      for k in range(_workers)]
            _errs = [prc.communicate()[1] for prc in _procs]
            assert all(prc.returncode == 0 for prc in _procs), _errs
            return len([ln for ln in _conc.read_text(encoding="utf-8").splitlines() if ln.strip()])

        _rows_locked, _rows_unlocked = _run_race(False), _run_race(True)
        assert _rows_locked == _workers * _per_worker, \
            "the LOCKED append path lost rows: " + str(_rows_locked) + "/" + str(_workers * _per_worker)
        if _rows_unlocked == _workers * _per_worker:
            print("??   selftest/concurrent_append_is_mutually_exclusive: UNMEASURED - the UNLOCKED baseline lost "
                  "nothing, so this run never entered the race and the locked pass above proves nothing")
            return 2
        print("ok   selftest/concurrent_append_is_mutually_exclusive (locked " + str(_rows_locked) + "/"
              + str(_workers * _per_worker) + ", unlocked baseline " + str(_rows_unlocked) + "/"
              + str(_workers * _per_worker) + " - the baseline is what makes the pass mean something)")
        # 22-24. A GUARDED WRITE MUST NOT CHANGE WHAT THE ARTIFACT IS (BUG-1540, MEASURED 2026-11-16). mkstemp
        #    creates 0600 and os.replace carries the TEMP file's mode onto the destination, so a rewrite of a 0644
        #    artifact left it -rw------- and a rewrite of an EXECUTABLE dropped its exec bit - invisibly to git
        #    (which records ONE bit), to git status/diff, to the commit boundary, and to every rail that reads
        #    staged bytes. #22-#24 are read off the PRODUCED FILE, and #22a is the NULL BASELINE (D-3273): a raw
        #    mkstemp file is asserted 0600 in the same run, so a pass cannot come from a wide umask or from a
        #    control that never entered the code path it claims to test.
        _declared_mode = int(str(write_policy()["new_file_mode"]), 8)
        _um = os.umask(0o022)
        os.umask(_um)                          # READING the umask is the only way; it is restored immediately
        _raw_fd, _raw = tempfile.mkstemp(dir=str(_tmpdir), prefix=".baseline_")
        os.close(_raw_fd)
        _mode_ctl = [("mode_22a_baseline_mkstemp_is_owner_only",
                      oct(stat.S_IMODE(os.stat(_raw).st_mode)), oct(0o600))]
        #: 22. A REWRITE PRESERVES THE DESTINATION'S MODE. 0o640 is chosen because it is neither mkstemp's 0600
        #: nor the declared 0644: a pass cannot come from either default.
        _keep = _tmpdir / "keeps_mode.yaml"
        _keep.write_text("a: 1" + chr(10), encoding="utf-8")
        os.chmod(_keep, 0o640)
        with contextlib.redirect_stdout(io.StringIO()):
            write_document(_keep, "a: 2" + chr(10), writer="selftest", owned_keys={OWNED_ANY}, journal=False)
        _mode_ctl.append(("mode_22_replace_preserves_destination_mode",
                          oct(stat.S_IMODE(os.stat(_keep).st_mode)), oct(0o640)))
        #: 23. A NEW ARTIFACT IS THE DECLARED MODE MINUS THE UMASK - not owner-only, and not the umask alone.
        _new = _tmpdir / "brand_new.yaml"
        with contextlib.redirect_stdout(io.StringIO()):
            write_document(_new, "a: 1" + chr(10), writer="selftest", owned_keys={OWNED_ANY}, journal=False)
        _mode_ctl.append(("mode_23_new_artifact_is_declared_not_owner_only",
                          oct(stat.S_IMODE(os.stat(_new).st_mode)), oct(_declared_mode & ~_um)))
        #: 24. AN EXECUTABLE STAYS EXECUTABLE. This is the arm that bit: pipeline/omlx_engine_guard.sh went
        #: 100755 -> 100644 under a rewrite, and it is the file launchd runs at boot.
        _ex = _tmpdir / "boot_script.sh"
        _ex.write_text("#!/bin/sh" + chr(10), encoding="utf-8")
        os.chmod(_ex, 0o755)
        with contextlib.redirect_stdout(io.StringIO()):
            write_document(_ex, "#!/bin/sh" + chr(10) + "echo hi" + chr(10), writer="selftest",
                           owned_keys={OWNED_ANY}, journal=False)
        _mode_ctl.append(("mode_24_executable_stays_executable",
                          oct(stat.S_IMODE(os.stat(_ex).st_mode)), oct(0o755)))
        for _n, _got, _want in _mode_ctl:
            print(("ok   selftest/" if _got == _want else "FAIL selftest/") + _n + " (" + _got + ")")
        if any(g != w for _n, g, w in _mode_ctl):
            return 1
    _inv, _ref = _selftest_counts()
    print("ok write_guard selftest: " + str(_inv) + " invariants hold (own-cell edit lands, foreign-cell edit refused, row-count "
          "change refused, OWNED_ANY honoured, cell-scoped DOCUMENT write refused, document pre-image receipted, a "
          "declared APPEND lands without re-terminating lines, an edit to the pre-image is an offence, a foreign "
          "column in an added row is refused, truncation is refused and a refused append writes nothing, a SUFFIX-ONLY append to a mixed-terminator ledger leaves the pre-image bytes as a prefix of the post-image, and a terminator smuggled inside a line is refused); the " + str(_ref) + " "
          "expected refusals are asserted with their output captured, and a PRE-IMAGE IS KEPT ONLY FOR AN "
          "ARTIFACT OF THE AUDITED TREE (a fixture's pre-image would land in the ONE store "
          "an auditor reads, BUG-560)")
    return 0


def check_style() -> int:
    """Print, per DECLARED registry, whether it equals its own canonical rendering (BUG-1149's red loop).

    The population is config/artifact_ownership.yaml#document_style.checked: a registry is checked because it
    was DECLARED, never because a filename pattern happened to match. An artifact that carries comments cannot
    join this list without losing them (safe_dump drops comments), so membership is a decision, not a sweep.
    """
    try:
        style = document_style()
    except WriteRefused as exc:
        print("FAIL write-guard-style: " + str(exc))
        return 1
    checked = [str(q) for q in (style.get("checked") or [])]
    if not checked:
        print("FAIL write-guard-style: document_style.checked names no registry - a style rail with an empty "
              "population cannot go RED, which is indistinguishable from passing")
        return 1
    faults = 0
    for rel in checked:
        found = style_faults(REPO / rel)
        if found:
            faults += 1
            for line in found:
                print("  !! " + line)
        else:
            print("  ok " + rel + ": equals its own canonical rendering (declared width "
                  + str(style["yaml_width"]) + ")")
    if faults:
        print("FAIL write-guard-style: " + str(faults) + " of " + str(len(checked)) + " declared registry(ies) do "
              "not equal their own canonical rendering - re-write each through write_guard.canonical_text")
        return 1
    print("ok write-guard-style: " + str(len(checked)) + " declared registry(ies) equal their canonical rendering "
          "(width " + str(style["yaml_width"]) + ")")
    return 0


TEMP_NAME_APIS: frozenset[str] = frozenset({"mkstemp", "NamedTemporaryFile", "TemporaryFile"})
CLOCK_ATTRIBUTES: frozenset[str] = frozenset({"now", "today", "utcnow", "strftime", "localtime"})


def _call_name(node: ast.Call) -> str:
    """The bare name of a call's callee (`temp_beside`, `now`, ...), or '' when it is not a simple name."""
    if isinstance(node.func, ast.Attribute):
        return str(node.func.attr)
    if isinstance(node.func, ast.Name):
        return str(node.func.id)
    return ""


def _constant_tmp(node: ast.AST) -> bool:
    """Does this expression carry a literal string ending in '.tmp'?"""
    for child in ast.walk(node):
        if isinstance(child, ast.Constant) and isinstance(child.value, str) and child.value.endswith(".tmp"):
            return True
    return False


def _temp_api_args(tree: ast.AST) -> set[int]:
    """Id() of every node sitting inside a mkstemp/NamedTemporaryFile call - the SAFE shape (a measured exemption)."""
    exempt: set[int] = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or _call_name(node) not in TEMP_NAME_APIS:
            continue
        for arg in list(node.args) + [kw.value for kw in node.keywords]:
            exempt.update(id(child) for child in ast.walk(arg))
    return exempt


CONTROL_MARKER = "noqa: BUG1240"


def _declares_control(source_lines: list[str], lineno: int) -> bool:
    """Is this line DECLARED a measurement control? (`# noqa: BUG1240 - <reason>`)

    WHY AN EXEMPTION EXISTS AT ALL. The null baseline for this class must CONTAIN the bad shape - that is what a
    control arm is - so a detector that cannot tell a control from a defect forces the control to be written to
    dodge the detector, which is how a rail teaches people to hide the shape it exists to find. The exemption is
    LINE-LEVEL, PRINTED on every run, and must carry a REASON after the marker: a bare marker is not a reason and
    is therefore not an exemption (fail-closed - an unexplained hole is exactly what a rail may not have, C16).
    """
    if not 1 <= lineno <= len(source_lines):
        return False
    line = source_lines[lineno - 1]
    if CONTROL_MARKER not in line:
        return False
    return bool(line.split(CONTROL_MARKER, 1)[1].strip())


def _temp_sites(source: str) -> list[tuple[int, list[str], bool]]:
    """Every site that derives a temp name FROM its destination: ONE entry per line, every shape, and its exemption.

    WHY ONE ENTRY PER LINE. A site can compose TWO shapes at once - `path.with_suffix(path.suffix + ".tmp")` is a
    `with_suffix(...)` call AND a `str-path + ".tmp"` - and the first version of this detector appended a fault for
    each, so it reported **30 faults for the 22 sites** in this tree. A count eight larger than its population is
    the defect this tree keeps paying for (BUG-1198: one number carrying two populations), and the remedy is the
    same one this rail applies to temp names: one home, one count.
    """
    tree = ast.parse(source)
    lines = source.splitlines()
    exempt_nodes = _temp_api_args(tree)
    per_line: dict[int, list[str]] = {}
    for node in ast.walk(tree):
        if id(node) in exempt_nodes:
            continue
        lineno = int(getattr(node, "lineno", 0) or 0)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) \
                and node.func.attr in {"with_suffix", "with_name"} and node.args and _constant_tmp(node.args[0]):
            per_line.setdefault(lineno, []).append(f"{node.func.attr}(...)")
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add) \
                and isinstance(node.right, ast.Constant) and str(node.right.value).endswith(".tmp"):
            per_line.setdefault(lineno, []).append("str-path + '.tmp'")
    return sorted((line, list(dict.fromkeys(shapes)), _declares_control(lines, line))
                  for line, shapes in per_line.items())


def fixed_temp_faults(source: str, label: str = "<string>") -> list[str]:
    """Every DESTINATION-DERIVED FIXED temp name in one module's source, ONE fault per site (BUG-1240).

    THE RULE: a temporary name may not be computed FROM the destination with a CONSTANT suffix, because then two
    runs share it. `path.with_suffix(".json.tmp")`, `str(path) + ".tmp"` and `path.with_name(path.name + ".tmp")`
    all fail the same way: the rename is atomic, the WINDOW is not, so run B's temp can be the bytes run A renames
    into place and an artifact carries another run's content while both processes report success.

    MEASURED 2026-11-04 (`scripts/audit_temp_publish_race.py`, 8 processes, one destination, one variable varied):
    the fixed shape produced **1** distinct temp path for 8 writers, `temp_beside` produced 8. The bug's own census
    named 5 sites; this scan found 22 sites in 21 modules, which is why the rule is a reader and not an edit.

    TWO EXEMPTIONS, both measured rather than assumed (a rail that cries wolf is spent authority):
      * a name handed to `tempfile.mkstemp`/`NamedTemporaryFile` as its prefix/suffix is SAFE - mkstemp appends its
        own randomness, so `mkstemp(suffix=path.suffix + ".tmp")` is unique. The first version of this scan
        reported 39 faults, 17 of them exactly that shape; refusing them would have been a false RED.
      * a destination-derived name that carries NO constant `.tmp` (e.g. `with_suffix(kind + suffix)`) is not
        judged here: this rail decides ONE question - is a CONSTANT temp name derived from the destination.

    Parsed with `ast`, never a line regex: this module's own docstring QUOTES the bad shape, and a text scan would
    flag the explanation as the defect (the BUG-1058 class - a reader that cannot tell prose from code).
    """
    return [f"{label}:{lineno} derives a temp name FROM the destination via {' and '.join(shapes)} - two runs "
            f"share it, so the rename is atomic and the WINDOW is not; call temp_beside(destination)"
            for lineno, shapes, control in _temp_sites(source) if not control]


def _assignments(tree: ast.Module) -> dict[int, dict[str, list[ast.expr]]]:
    """Scope -> {name: every right-hand side assigned to it}. Scope id 0 is the module; a function keys on id(fn)."""
    scopes: dict[int, dict[str, list[ast.expr]]] = {}

    def collect(root: ast.AST, key: int) -> None:
        table = scopes.setdefault(key, {})
        for node in ast.walk(root):
            if not isinstance(node, (ast.Assign, ast.AnnAssign)) or node.value is None:
                continue
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            for target in targets:
                if isinstance(target, ast.Name):
                    table.setdefault(target.id, []).append(node.value)

    collect(tree, 0)  # module scope first, so a function-local re-assignment also lands in its own table
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            collect(node, id(node))
    return scopes


def _carries_clock(expr: ast.AST) -> bool:
    """Does this expression read a clock? (`now()`, `today()`, `utcnow()`, `strftime(...)`, `localtime(...)`)"""
    for child in ast.walk(expr):
        if isinstance(child, ast.Attribute) and child.attr in CLOCK_ATTRIBUTES:
            return True
        if isinstance(child, ast.Name) and child.id in {"strftime", "localtime"}:
            return True
    return False


def _destination_built_from_clock(argument: str, table: dict[str, list[ast.expr]],
                                  *, max_nodes: int = 60) -> str:
    """Follow the destination's definition chain (EVERY identifier, breadth-first) and return its clock evidence.

    TWO EARLIER VERSIONS OF THIS TEST WERE WRONG, and both wrong answers are why it is written this way (D-3273: a
    verdict may not claim more than its instrument measured). v1 asked "is there a clock token anywhere in the
    enclosing function" and answered 11, counting a payload field like `"validated_at": now()` as a destination. v2
    followed only the FIRST known identifier per hop and answered 4, missing `dest = DIR / f"{stamp}.json"` with
    `stamp = now().strftime(...)`. Breadth-first over every identifier answers 5, and each of the five was read by
    hand before the number was published.
    """
    queue, seen = [argument], set()
    while queue and len(seen) < max_nodes:
        name = queue.pop(0)
        if name in seen:
            continue
        seen.add(name)
        for expr in table.get(name, []):
            if _carries_clock(expr):
                return f"{name} = {ast.unparse(expr)}"
            queue.extend(sorted({n.id for n in ast.walk(expr) if isinstance(n, ast.Name)}))
    return ""


def census_temp_sites(roots: tuple[str, ...] = ("pipeline", "scripts", "tools")) -> int:
    """REPORT, never a rail: every temp name derived from a destination, and which half of BUG-1240 it still carries.

    BUG-1240 has TWO halves and this tree fixed one of them. A UNIQUE temp name removes the torn publish (run B's
    temp file being the bytes run A renames into place). It does NOT remove the shared DESTINATION: where the
    destination itself is built from a second-resolution timestamp, two runs in one second still land on one file,
    and the second one overwrites the first. That is BUG-1239's class (a timestamp is not an identity), and this
    command is how its exposure is counted rather than remembered.

    It is deliberately NOT on the health ladder and always exits 0: a report that turned RED would be a second rail
    with an unowned threshold, and a rail nobody has decided to hold is a rail that gets waived.
    """
    sites: list[tuple[str, int, str, str, str]] = []
    declared: list[str] = []
    for root in roots:
        for path in sorted((REPO / root).rglob("*.py")):
            try:
                source = path.read_text(encoding="utf-8")
                tree = ast.parse(source)
            except (OSError, UnicodeDecodeError, SyntaxError):
                continue
            scopes = _assignments(tree)
            lines = source.splitlines()
            for node in ast.walk(tree):
                if not isinstance(node, ast.Call) or _call_name(node) != "temp_beside" or not node.args:
                    continue
                if _declares_control(lines, int(getattr(node, "lineno", 0) or 0)):
                    declared.append(f"{path.relative_to(REPO)}:{node.lineno}")
                    continue
                arg = ast.unparse(node.args[0]).strip()
                owner = _enclosing_function(tree, node)
                table = scopes.get(id(owner) if owner else 0, {})
                evidence = (_destination_built_from_clock(arg, table) if arg.isidentifier()
                            else (f"inline: {arg}" if _carries_clock(node.args[0]) else ""))
                published = "replace" if _publishes_by_replace(tree, node) else "NO replace"
                sites.append((str(path.relative_to(REPO)), int(getattr(node, "lineno", 0) or 0), arg,
                              "CLOCK" if evidence else "STATIC", published))
                if evidence:
                    print(f"  CLOCK {path.relative_to(REPO)}:{node.lineno}  destination={arg}  <- {evidence[:100]}")
    clocked = sum(1 for s in sites if s[3] == "CLOCK")
    replaced = sum(1 for s in sites if s[4] == "replace")
    modules = len({s[0] for s in sites})
    if declared:
        print(f"  NOTE: {len(declared)} site(s) are declared measurement controls and are excluded from the census: "
              + ", ".join(declared))
    print(f"temp-site census: {len(sites)} site(s) in {modules} module(s); {clocked} build their destination from a "
          f"CLOCK (BUG-1239's half, still open); {len(sites) - clocked} from a stable path; {replaced} publish by "
          f"replace, {len(sites) - replaced} without")
    return 0


def _enclosing_function(tree: ast.Module, node: ast.AST) -> ast.AST | None:
    """The innermost function containing `node`, or None at module scope (C12: ONE home for this question)."""
    best: ast.AST | None = None
    for candidate in ast.walk(tree):
        if isinstance(candidate, (ast.FunctionDef, ast.AsyncFunctionDef)) \
                and candidate.lineno <= getattr(node, "lineno", 0) <= (candidate.end_lineno or candidate.lineno):
            if best is None or candidate.lineno > getattr(best, "lineno", 0):
                best = candidate
    return best


def _publishes_by_replace(tree: ast.Module, node: ast.AST) -> bool:
    """Does the scope that writes this temp file also rename it into place? (`tmp.replace(dest)` / `os.replace`)"""
    scope = _enclosing_function(tree, node) or tree
    return any(isinstance(child, ast.Call) and _call_name(child) == "replace" for child in ast.walk(scope))


def check_temp_names(roots: tuple[str, ...] = ("pipeline", "scripts", "tools")) -> int:
    """The rail: no module in the declared roots may derive a temp name from its destination (BUG-1240).

    SELF-CONTROLLED ON EVERY RUN: the scan is first asked to FIRE on two known-bad sources and to stay QUIET on
    the good one. A detector never seen to fire is a comment (BUG-492), and a detector that only ever ran on a
    clean tree would report "0 faults" for a regex that matches nothing.
    """
    controls = [
        ('import os\nfrom pathlib import Path\np = Path("a.json")\nt = p.with_suffix(".json.tmp")\n', 1),
        ('import os\np = "a.json"\nt = p + ".tmp"\n', 1),
        ('from scripts.lib.write_guard import temp_beside\np = "a.json"\nt = temp_beside(p)\n', 0),
        # the exemption must WORK when it carries a reason, and must NOT work when it does not (fail-closed)
        ('import os\np = "a.json"\nt = p + ".tmp"  # noqa: BUG1240 - the OLD arm of a null baseline\n', 0),
        ('import os\np = "a.json"\nt = p + ".tmp"  # noqa: BUG1240\n', 1),
    ]
    for source, want in controls:
        got = len(fixed_temp_faults(source))
        if got != want:
            print(f"FAIL-CLOSED (write_guard): the temp-name detector itself is broken - it found {got} fault(s) "
                  f"in a control that must yield {want}. A rail that cannot see the shape it names is a comment.")
            return 2
    faults: list[str] = []
    scanned = 0
    controls_declared = 0
    for root in roots:
        for path in sorted((REPO / root).rglob("*.py")):
            try:
                source = path.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError) as exc:
                faults.append(f"{path.relative_to(REPO)}: unreadable ({exc}) - a module this rail cannot read is "
                              f"UNMEASURED, never clean")
                continue
            scanned += 1
            faults.extend(fixed_temp_faults(source, str(path.relative_to(REPO))))
            controls_declared += sum(1 for _lineno, _shapes, control in _temp_sites(source) if control)
    for fault in faults:
        print("  !! " + fault)
    if controls_declared:
        print(f"  NOTE: {controls_declared} site(s) carry a declared control exemption (`{CONTROL_MARKER} - <reason>`) "
              f"and are not counted as faults; a control arm must contain the shape it measures")
    print(f"temp-name rail: {scanned} module(s) scanned, {len(faults)} site(s) deriving a temp name from a "
          f"destination" + (f", {controls_declared} declared control(s)" if controls_declared else ""))
    if faults:
        print("  REMEDY: `from scripts.lib.write_guard import temp_beside` and `tmp = temp_beside(destination)` - "
              "the ONE place that name is chosen, unique per process (C6).")
        return 1
    return 0


def main() -> int:
    """CLI: --selftest asserts the guard's own refusals before anything trusts it."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--audit", action="store_true")
    ap.add_argument("--check-style", action="store_true",
                    help="re-derive each declared registry's canonical rendering (BUG-1149)")
    ap.add_argument("--check-temp-names", action="store_true",
                    help="no module may derive a temp name from its destination (BUG-1240)")
    ap.add_argument("--census-temp-sites", action="store_true",
                    help="report every temp name derived from a destination, and which BUG-1240 half it carries")
    ap.add_argument("--record", action="store_true", help="publish the guard_writers_guarded metric (BUG-660)")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    if a.audit:
        return audit(record=a.record)
    if a.check_style:
        return check_style()
    if a.check_temp_names:
        return check_temp_names()
    if a.census_temp_sites:
        return census_temp_sites()
    ap.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
