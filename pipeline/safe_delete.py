#!/usr/bin/env python3
"""
safe_delete.py — The ONLY sanctioned deletion path for pipeline output.

§F.4 of FABLE-SOLUTIONS-2026-06-11.

Protocol:
  1. Copies target to backup/deletions/{timestamp}/
  2. Prints what/why/size
  3. Requires interactive confirmation (or --maxwell-confirmed "<reason>")
  4. Then deletes

Raw rm / shutil.rmtree / overwrite-deletes on knowledge pipeline/ or
education/ trees = hygiene violation per Output Deletion Law.

Usage:
  python3 tools/safe_delete.py path/to/file_or_dir
  python3 tools/safe_delete.py path/to/file --reason "cleaning stale temp"
  python3 tools/safe_delete.py path/to/dir --maxwell-confirmed "D398: corrupted D5"
  python3 tools/safe_delete.py --list-pending          # show backup/deletions/
"""

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

try:  # C26: flock is POSIX-only; on Windows the receipt append falls back to write-then-fsync
    import fcntl
except ImportError:  # pragma: no cover - the platform, not the code, decides
    fcntl = None  # type: ignore[assignment]

ROOT = Path(__file__).resolve().parent.parent
BACKUP_DIR = ROOT / "backup" / "deletions"

# Protected trees — safe_delete is the only deletion path for these.
# BUG-625(c): the data-dir name is read config-first (paths.data_dir) so safe_delete protects whatever
# tree is actually configured; "knowledge pipeline" is kept as a permanent defense-in-depth entry because
# over-protection is the fail-safe direction for a deletion guard (must not depend on config readability).
try:
    import yaml as _yaml
    _YAML_IMPORT_ERROR = None
    _DATA_DIR_NAME = ((_yaml.safe_load(open(ROOT / "config" / "pipeline_config.yaml", encoding="utf-8")) or {}).get("paths") or {}).get("data_dir", "knowledge pipeline")
except Exception as _exc:  # BUG-1134: bind the import failure so the gate names the INTERPRETER, not the config
    _yaml = None
    _YAML_IMPORT_ERROR = _exc
    _DATA_DIR_NAME = "knowledge pipeline"

PROTECTED_TREES = [
    _DATA_DIR_NAME,
    "knowledge pipeline",
    "education",
    "5.generated",
    "6.validated",
    "7.accepted",
]


def get_size_str(path):
    """Human-readable size of a file or directory."""
    path = Path(path)
    if path.is_file():
        size = path.stat().st_size
    elif path.is_dir():
        size = sum(f.stat().st_size for f in path.rglob("*") if f.is_file())
    else:
        size = 0

    for unit in ["B", "KB", "MB", "GB"]:
        if size < 1024:
            return f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} TB"


def is_protected(path):
    """Check if path is inside a protected tree."""
    resolved = Path(path).resolve()
    for tree in PROTECTED_TREES:
        tree_path = (ROOT / tree).resolve()
        try:
            resolved.relative_to(tree_path)
            return True
        except ValueError:
            continue
    return False


def _delete_safety_roots():
    """Read the model + storage roots from config/delete_safety.yaml (C12, fail-closed).

    BUG-1102: `scripts/check_delete_target.py` is the ONLY instrument that knows whether model bytes are
    SERVED, REFERENCED, SHARED or IN FLIGHT. This helper names the roots that decide whether a path IS model
    bytes, so the four-axis gate is applied where it is relevant and pipeline output (which the rail does not
    cover) is left to `is_protected()`.

    An unreadable config is a REFUSAL, never a smaller search space (D-2644/BUG-1083): a deleter that cannot
    read its own gate would fail OPEN, which is the exact direction this bug is about.
    """
    cfg_path = ROOT / "config" / "delete_safety.yaml"
    if _YAML_IMPORT_ERROR is not None:  # BUG-1134: name the cause (PyYAML not importable), not the proxy (missing _yaml)
        raise SystemExit(
            f"FAIL-CLOSED (safe_delete): PyYAML is not importable by this interpreter "
            f"({sys.executable}) ({_YAML_IMPORT_ERROR}) - "
            "the four-axis delete gate cannot be evaluated, so nothing is deleted"
        ) from None
    try:
        cfg = _yaml.safe_load(cfg_path.read_text(encoding="utf-8")) or {}
        roots = list(cfg["model_roots"]) + list(cfg["storage_roots"])
    except Exception as exc:  # C16: say it AND refuse, never a silent skip
        raise SystemExit(
            f"FAIL-CLOSED (safe_delete): cannot read {cfg_path} ({exc}) - "
            "the four-axis delete gate cannot be evaluated, so nothing is deleted"
        ) from None
    return [Path(str(r)).expanduser().resolve() for r in roots]


def _is_model_bytes(path):
    """True when the path's REALPATH lies under a declared model/storage root (BUG-1102).

    The test uses the realpath, so a pipeline path that is a SYMLINK into a model root is still caught:
    deleting it would delete the model bytes it resolves to.
    """
    real = Path(path).resolve()
    for root in _delete_safety_roots():
        if real == root or root in real.parents:
            return True
    return False


def delete_rail_gate(path):
    """Run the four-axis rail read-only and refuse unless it says SAFE_TO_DELETE (BUG-1102).

    Returns (safe: bool, detail: str). This function NEVER deletes and NEVER mutates the target.
    The gate is NON-BYPASSABLE: an owner's `--maxwell-confirmed` word records INTENT, but it cannot make a
    SERVED model safe to delete, so the four axes are asked regardless of that word.

    Exit codes are the rail's own (scripts/check_delete_target.py):
      0 SAFE_TO_DELETE | 2 REFUSE | 3 UNDETERMINED (fail-closed) | 4 usage/config error
    """
    if not _is_model_bytes(path):
        return True, "not model bytes (the four axes do not apply; pipeline output keeps is_protected)"
    rail = ROOT / "scripts" / "check_delete_target.py"
    if not rail.exists():
        return False, f"FAIL-CLOSED: the delete rail is missing at {rail}"
    proc = subprocess.run(
        [sys.executable, str(rail), str(path)],
        capture_output=True, text=True, cwd=str(ROOT),
    )
    if proc.returncode == 0:
        return True, "SAFE_TO_DELETE (served/referenced/shared/in-flight all clear)"
    if proc.returncode == 2:
        return False, "REFUSE (the four axes: something still serves, links to, shares or is downloading these bytes)"
    if proc.returncode == 3:
        return False, "UNDETERMINED (fail-closed: the engine is unreachable, so 'still advertised' cannot be ruled out)"
    return False, f"USAGE/CONFIG ERROR rc={proc.returncode} (the delete guard could not run, so nothing is deleted)"


#: A path named by one of these is a LIVE READER - a declaration or a caller, not history. Deleting its
#: subject leaves a claim about bytes that no longer exist (D-403), which is what `verify_handoffs` reads.
_LIVE_DEPENDENT_GLOBS: tuple[str, ...] = ("config/*.yaml", "config/*.json", "scripts/*.py", "pipeline/*.py",
                                          "justfile", "tools/*.py")


def _relative_target(path: Path) -> str:
    """The repo-relative path string a tracked reader would have written, or "" when it is outside the repo."""
    try:
        return str(Path(path).resolve().relative_to(ROOT.resolve()))
    except (ValueError, OSError):
        return ""


def dependents_of(path, repo: Path | None = None) -> tuple[list[str], list[str], bool]:
    """(live, historical, proven) tracked files naming `path`.

    WHY THIS EXISTS (BUG-1606). An archive is a claim that NOTHING depends on a path, and it was made
    twice on one day without asking. `safe_delete.py` proved the BYTES were reconstructible - it copies
    to a vault and verifies the digest - and nothing proved the DEPENDENCIES were absent. So a
    directory whose files were receipted by `config/handoffs.yaml` (D-403) and consumed by three smoke
    tests was archived as if it were junk, and two declared handoff receipts began describing bytes
    that no longer existed. A confident zero, one directory up (DC-09).

    `proven` is the important return. When the dependency question CANNOT be answered - not a checkout,
    git absent, a subprocess failure - this returns proven=False and the caller REFUSES. A check whose
    inability to look reads as "no dependents" is the defect class this gate exists to remove (DC-01).

    Args:
        path: the file or directory about to be archived.
        repo: repository root (injectable for the controls).

    Returns:
        (live, historical, proven): live readers that refuse, non-live references that only warn, and
        whether the scan actually ran.
    """
    base = Path(repo) if repo else ROOT
    rel = _relative_target(path) if repo is None else str(path).replace(str(base) + "/", "", 1)
    if not rel:
        return [], [], False   # outside the repo: the question is unanswerable, so it is NOT "no dependents"
    probes = [rel]
    parent = str(Path(rel).parent)
    if Path(rel).suffix == "" and parent not in ("", "."):
        probes.append(parent)   # a directory is named by its stage/run id, never only by its children
    live: set[str] = set()
    seen: set[str] = set()
    for probe in probes:
        try:
            out = __import__("subprocess").run(
                ["git", "-C", str(base), "grep", "-l", "-F", "--", probe],
                capture_output=True, text=True, timeout=120, check=False,
            )
        except Exception:
            return [], [], False
        if out.returncode not in (0, 1):     # 1 = no match (a real answer); anything else = could not ask
            return [], [], False
        seen.update(line.strip() for line in out.stdout.splitlines() if line.strip())
    seen.discard("")
    for name in sorted(seen):
        if any(Path(name).match(g) for g in _LIVE_DEPENDENT_GLOBS):
            live.add(name)
    historical = sorted(seen - live)
    return sorted(live), historical, True


def dependents_gate(path, acknowledged: str | None = None) -> tuple[bool, str]:
    """Ask the dependency question BEFORE any copy or unlink. Returns (may_proceed, detail).

    `acknowledged` is an owner sentence recording that the live readers were inspected and the archive
    is still intended. It is a RECORD, not a bypass: the count is printed either way, and an
    unanswerable scan refuses even with it, because a licence that also licenses not-looking is not a gate.
    """
    live, historical, proven = dependents_of(path)
    if not proven:
        return False, ("the dependency scan COULD NOT RUN (not a git checkout, git absent, or the query failed) - "
                       "an archive whose dependents cannot be enumerated is not an archive, it is a guess (C16)")
    where = ", ".join(live[:6]) + (" ..." if len(live) > 6 else "")
    if live and not acknowledged:
        return False, (f"{len(live)} LIVE reader(s) name this path: {where}\n"
                       f"   These are declarations and callers, so archiving leaves a claim about bytes that no "
                       f"longer exist (D-403 - `python3 scripts/verify_handoffs.py` is what reads it).\n"
                       f"   Restore them from the vault, or record the judgement: "
                       f'--dependents-ok "<why the live readers survive losing this>"')
    if live:
        return True, f"{len(live)} live reader(s) acknowledged: {where} | because: {acknowledged}"
    if historical:
        return True, f"no live reader; {len(historical)} historical reference(s) only (docs, registers)"
    return True, "no tracked file names this path"


def _tree_stats(path):
    """(file_count, total_bytes) for a file or a directory (recursive, stat only — no read)."""
    path = Path(path)
    if path.is_file():
        return 1, path.stat().st_size
    count = 0
    total = 0
    for f in path.rglob("*"):
        if f.is_file():
            count += 1
            total += f.stat().st_size
    return count, total


def _content_digest(path: Path) -> str:
    """Streaming sha256 over a file or a directory's contents (relative path + bytes, order-stable).

    The content identity of a backup, not just its shape: a stat-level check catches truncation (byte
    count) but not a same-sized corruption, so a deletion tool that claims "safe" proves the backup is
    byte-identical before it deletes the original (R5 concern, BUG-1140). Cost is O(bytes) on top of the
    O(bytes) copy; model weights that must not pay it route around the backup entirely
    (MAXWELL_SAFE_DELETE_LARGE=1, or rm -rf), so the extra read is paid only where a backup is kept.
    """
    h = hashlib.sha256()
    if path.is_file():
        h.update(b"F" + path.name.encode("utf-8", "surrogateescape") + b"\x00")
        with open(path, "rb") as fh:
            for chunk in iter(lambda: fh.read(1 << 20), b""):
                h.update(chunk)
        return h.hexdigest()
    for f in sorted(path.rglob("*")):
        if f.is_file():
            h.update(b"P" + str(f.relative_to(path)).encode("utf-8", "surrogateescape") + b"\x00")
            with open(f, "rb") as fh:
                for chunk in iter(lambda: fh.read(1 << 20), b""):
                    h.update(chunk)
    return h.hexdigest()


def _verify_backup(src, dest):
    """Prove the backup holds the same file count, bytes AND content as the source (R5 concern, BUG-1102b).

    Returns (ok: bool, detail: str). A backup that is NOT verified is not a backup: the deletion it
    protects is irreversible, so a short or corrupted copy must REFUSE the deletion rather than proceed
    on hope. The stat-level check (count + byte total) catches truncation and a missing file; the content
    digest (BUG-1140) catches a same-sized corruption that the cheap check cannot. The digest read is
    O(bytes) after the O(bytes) copy, and model weights that must not pay it route around the backup
    entirely (MAXWELL_SAFE_DELETE_LARGE=1, or rm -rf).
    """
    src_count, src_bytes = _tree_stats(src)
    dst_count, dst_bytes = _tree_stats(dest)
    if (src_count, src_bytes) != (dst_count, dst_bytes):
        return False, (f"backup MISMATCH: source {src_count} file(s)/{src_bytes} B vs "
                       f"backup {dst_count} file(s)/{dst_bytes} B")
    if _content_digest(src) != _content_digest(dest):
        return False, "backup MISMATCH: content digest differs (same size, different bytes)"
    return True, f"{dst_count} file(s) / {dst_bytes} B verified (content-identical)"


def _prove_git_holds(path: Path, blob_sha: str, repo: Path = ROOT) -> tuple[bool, str]:
    """Prove that git holds THESE BYTES, present AND reachable - the licence for deleting without a vault copy.

    THE PROTOCOL THIS ANSWERS (BUG-1402, MEASURED 2026-11-11). Step 1 of this tool copies the target into
    `backup/deletions/` and then deletes the original. For the class the copy was written for - pipeline output
    whose only redundancy is that copy - that is exactly right. For a pre-image whose redundancy is EXTERNAL to
    the filesystem it is a net-zero move reported as a reclamation: 0.73 GiB leaves `backups/` and 0.73 GiB
    arrives in a vault whose own rotation is declared and unbuilt. The bytes that make it safe are in git's
    object store, so the honest act is to delete the copy and name the blob on the receipt.

    FOUR FACTS, and no three of them are sufficient:
      1. the target is a FILE - one blob names one byte-set, and a directory is a TREE, so it is refused;
      2. `git hash-object <path>` equals `blob_sha` - the bytes on disk ARE the blob, not merely a name git
         knows. This is the BUG-1401 distinction paid in code: a pre-image taken while its subject was DIRTY is
         a different byte-set, and 412 of 1,048 pre-images are exactly that;
      3. `git cat-file -e <blob_sha>` answers - the object is PRESENT;
      4. `git rev-list --objects --all` names it - the object is REACHABLE, so the next `git gc --prune` keeps it.
    (3) without (4) is the trap measured on 2026-11-11: 11 of 638 pre-image blobs are present and unreachable,
    i.e. deleting on presence alone would lose bytes that a routine housekeeping run was about to discard anyway.

    `repo` is a parameter so the control can prove all four directions inside a TemporaryDirectory - a control
    that asserts against the LIVE object store is testing the weather (D-2676), not this function.
    """
    target = Path(path)
    if not target.is_file():
        return False, "not a FILE: one blob names one byte-set, and a directory is a tree - refused"
    try:
        rel = target.resolve().relative_to(Path(repo).resolve()).as_posix()
    except ValueError:
        return False, f"outside the repository ({repo}) - git cannot hold these bytes"
    sha = str(blob_sha or "").strip()
    if len(sha) < 8:
        return False, f"not a blob sha: {blob_sha!r}"

    def _git(*argv: str, stdin: str | None = None) -> subprocess.CompletedProcess:
        return subprocess.run(
            ["git", *argv], cwd=repo, input=stdin, capture_output=True, text=True, check=False
        )

    try:
        hashed = _git("hash-object", rel)
        present = _git("cat-file", "-e", sha)
        reachable = _git("rev-list", "--objects", "--all")
    except OSError as exc:
        return False, f"git is not runnable ({exc}) - an unreadable object store is UNKNOWN, never held"
    if hashed.returncode != 0:
        return False, f"git could not hash {rel} ({hashed.stderr.strip()[:120]})"
    on_disk = hashed.stdout.strip()
    if on_disk != sha:
        return False, (f"the bytes on disk are blob {on_disk[:16]}..., not {sha[:16]}... - "
                       "a pre-image of a DIRTY file holds bytes git never committed (BUG-1401)")
    if present.returncode != 0:
        return False, f"blob {sha[:16]}... is not PRESENT in the object store"
    if reachable.returncode != 0:
        return False, "the object store is unreadable, so REACHABILITY cannot be ruled out - refused"
    if not any(line.split(" ", 1)[0] == sha for line in reachable.stdout.splitlines() if line):
        return False, (f"blob {sha[:16]}... is PRESENT but REACHABLE from no ref - `git gc --prune` may remove it, "
                       "so deleting on this licence could lose the bytes silently (BUG-1402)")
    return True, f"git holds these bytes: blob {sha[:16]}..., present and reachable from a ref"


def _prove_held_elsewhere(path, held_at):
    """Prove an IDENTICAL byte-set is held at `held_at`, so no vault copy is owed (BUG-1431).

    THE PROTOCOL THIS ANSWERS. Step 1 of this tool copies the target into `backup/deletions/`.
    That is right for pipeline output whose only redundancy is the copy. It is WRONG - a net-zero
    move reported as a reclamation, BUG-1402's shape - when the same bytes are ALREADY held on
    this machine in a home that outlives this tool: the library keeps the downloaded originals
    (`education/books/<kind>/...`, Dropbox-mirrored), and an arrival pen that re-receives a book
    the library already holds would otherwise pay a third copy for nothing.

    A copy is redundant only if the bytes are THE SAME, so three facts are demanded, and a name
    or a size alone is never one of them:
      1. the target is a FILE - one digest names one byte-set, and a directory is a tree;
      2. the twin RESOLVES to a file on disk (an unresolvable twin holds nothing);
      3. the twin's sha256 EQUALS the target's - not its size, not its name. A re-download of one
         work with different bytes (a different edition) fails this and is therefore NOT redundant.
    Same-size-different-bytes is exactly the case a cheap stat check cannot see, so the digest is
    always paid, and the detail names both digests rather than asserting equality.
    """
    target = Path(path)
    twin = Path(held_at)
    if not target.is_file():
        return False, "not a FILE: one digest names one byte-set, and a directory is a tree - refused"
    if not twin.is_file():
        return False, f"the declared twin does not resolve to a file ({twin}) - it holds nothing"
    target_size = target.stat().st_size
    if twin.stat().st_size != target_size:
        return False, (f"the twin is {twin.stat().st_size} B and the target {target_size} B - "
                       "different byte-sets are different works until a digest says otherwise")
    target_digest = _sha256_file(target)
    twin_digest = _sha256_file(twin)
    if target_digest != twin_digest:
        return False, (f"same size, DIFFERENT bytes (target sha256 {target_digest[:16]}..., "
                       f"twin {twin_digest[:16]}...) - a re-download is not a copy")
    return True, f"the bytes are held at {twin} (sha256 {target_digest[:16]}..., {target_size} B)"


def _sha256_file(path: Path) -> str:
    """Streaming sha256 of one file - the digest that decides whether two byte-sets are one."""
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _write_receipt(receipt, row):
    """Append ONE JSONL receipt line for this deletion: flock, write, fsync, then prove the growth.

    A deletion that leaves no machine-readable line is unauditable after the console scrolls, so the
    receipt is part of the act (D-3036's true-append pattern): the expected byte growth is asserted and
    a short write is FAIL-CLOSED rather than a silent half-line. The receipt is never created empty -
    a zero-byte file would read as "a deletion happened and said nothing".
    """
    out = Path(receipt)
    out.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(row, sort_keys=True, ensure_ascii=False) + "\n"
    before = out.stat().st_size if out.exists() else 0
    with open(out, "a", encoding="utf-8") as handle:
        if fcntl is not None:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
        handle.write(line)
        handle.flush()
        import os as _os

        _os.fsync(handle.fileno())
        if fcntl is not None:
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
    after = out.stat().st_size
    if after != before + len(line.encode("utf-8")):
        raise SystemExit(f"FAIL-CLOSED: receipt {out} grew {after - before} B, expected "
                         f"{len(line.encode('utf-8'))} B - the deletion receipt is incomplete")


def backup_then_delete(path, reason, no_confirm=False, maxwell_confirmed=None, git_proof=None,
                       held_at=None, receipt=None, dependents_ok=None):
    """Backup then delete the target path, or - when git PROVES it holds the bytes - delete with no copy.

    `git_proof` is a blob sha and `held_at` is a path to an IDENTICAL byte-set held elsewhere (the
    library's own copy of an arrival, BUG-1431). Neither is a bypass: the proofs are demanded BEFORE
    the four-axis rail, and a proof that fails deletes nothing and copies nothing. What they change is
    the vault: a byte-set already held elsewhere needs no second copy on this filesystem, and copying
    it would make the reclamation net-zero while the receipt claimed success (BUG-1402).

    `receipt` is an optional JSONL path: one line per deletion (source, bytes, sha256, licence, backup)
    is appended crash-safely, because a deletion whose only record is console output is unauditable.
    """
    path = Path(path)
    if not path.exists():
        print(f"❌ Path does not exist: {path}")
        sys.exit(1)

    # Check if protected
    is_protected_path = is_protected(path)
    if is_protected_path and not maxwell_confirmed:
        print(f"🔒 PROTECTED: {path} is inside a pipeline output tree.")
        print('   Use --maxwell-confirmed "<reason from DECISION-LOG>" to proceed.')
        sys.exit(1)

    # BUG-1606 GATE: DOES ANYTHING STILL NAME THIS PATH? Asked FIRST, because it is the one question
    # whose wrong answer costs nothing to discover late and everything to discover after: the bytes are
    # always reconstructible from the vault, and the DEPENDENTS are not. An owner word cannot make this
    # gate pass, because `--maxwell-confirmed` answers "am I allowed to" and this answers "is anything
    # still reading it" - and the second question is not the owner's to answer (C16).
    dependents_detail = ""
    may_archive, dependents_detail = dependents_gate(path, acknowledged=dependents_ok)
    if not may_archive:
        print(f"⛔ REFUSING (dependency gate, BUG-1606): {path}")
        print(f"   {dependents_detail}")
        sys.exit(1)
    if dependents_detail:
        print(f"   dependents: {dependents_detail}")

    # BUG-1102 GATE (read-only): the four irreversibility axes, asked BEFORE any copy or delete.
    # Placed ahead of the backup so a REFUSED deletion never copies 15 GB of a served model first.
    # Non-bypassable: --maxwell-confirmed records intent, but cannot make a SERVED model safe to delete.
    rail_safe, rail_detail = delete_rail_gate(path)
    if not rail_safe:
        print(f"⛔ REFUSING (four-axis delete gate): {path}")
        print(f"   {rail_detail}")
        print("   Read the full verdict, nothing is deleted:  python3 scripts/check_delete_target.py <path>")
        sys.exit(1)

    # THE GIT LICENCE, ASKED FIRST (BUG-1402). A proof that fails must cost nothing: asking it before the
    # free-space pre-flight and before any copy means a refused licence deletes and writes nothing.
    # BUG-1431 adds the second licence on the same terms: bytes held elsewhere (the library's own copy of
    # an arrival) are redundant on THIS filesystem, so no vault copy is owed - and a twin that merely
    # shares a name or a size does not qualify, only one that shares the digest.
    licence_detail = ""
    if git_proof:
        proven, licence_detail = _prove_git_holds(path, git_proof)
        if not proven:
            print(f"⛔ REFUSING (git does not hold these bytes): {path}")
            print(f"   {licence_detail}")
            print("   Nothing was copied and nothing was deleted. Without the proof this is an owner-word act.")
            sys.exit(1)
        licence_detail = f"git: {licence_detail}"
    if held_at:
        proven, held_detail = _prove_held_elsewhere(path, held_at)
        if not proven:
            print(f"⛔ REFUSING (no identical byte-set is held elsewhere): {path}")
            print(f"   {held_detail}")
            print("   Nothing was copied and nothing was deleted. These bytes are UNIQUE here, so the vault")
            print("   copy is the only redundancy: drop --held-at and the default path keeps one.")
            sys.exit(1)
        licence_detail = (licence_detail + "; " if licence_detail else "") + f"held: {held_detail}"
    no_vault = bool(git_proof or held_at)

    # FREE-SPACE PRE-FLIGHT (BUG-261, 2026-09-17): this function COPIES the target into
    # backup/deletions/ before deleting, so the operation needs ~2x the target size free.
    # On 2026-09-17 a 19 GB model was reclaimed on a volume with 24 GB free; the copy drove
    # the volume to 1.7 GB free (100% used) and had to be killed mid-copy, leaving a partial
    # backup that then had to be removed by hand. Refuse instead of risking a full disk —
    # a full disk corrupts whatever is writing at the time (DB, checkpoints, Parquet).
    # Escape hatch for genuinely large artifacts that need no backup (model weights):
    #   MAXWELL_SAFE_DELETE_LARGE=1
    try:
        import os

        need = (sum(f.stat().st_size for f in path.rglob('*') if f.is_file())
                if path.is_dir() else path.stat().st_size)
        free = shutil.disk_usage(str(path.parent)).free
        #: skipped ONLY under a git licence, because then no copy is made and the 2x figure does not apply.
        if not no_vault and need > free * 0.5 and os.environ.get('MAXWELL_SAFE_DELETE_LARGE') != '1':
            print(f"🛑 REFUSING: backing up {get_size_str(path)} needs ~{need / 1e9:.1f} GB free "
                  f"but only {free / 1e9:.1f} GB is available.")
            print('   This function copies before deleting, so the free space must exceed the '
                  'target size.')
            print('   For model weights (not pipeline output) delete directly with rm -rf.')
            print('   To override anyway: MAXWELL_SAFE_DELETE_LARGE=1')
            sys.exit(1)
    except OSError as exc:
        print(f"⚠️  free-space pre-flight skipped: {exc}")

    # Create timestamped backup. Microsecond precision + a disambiguation loop close the
    # second-precision collision that could reuse a backup dir and silently clobber a prior backup
    # (R5 concern, BUG-1139): a deletion tool must never overwrite an earlier backup.
    if no_vault:
        #: THE VAULT IS ELSEWHERE. Printing the licence names where the bytes are recoverable, so a later
        #: reader can prove they were held at the moment of deletion without asking this tool anything.
        print(f"\n{'=' * 60}")
        print(f"SAFE DELETE (licensed, no vault copy) — {path}")
        print(f"{'=' * 60}")
        print(f"  Size:    {get_size_str(path)}")
        print(f"  Reason:  {reason or 'Not specified'}")
        print(f"  Licence: {licence_detail}")
        print()
        if maxwell_confirmed:
            confirmed = True
            print(f"  ✅ Maxwell-confirmed: {maxwell_confirmed}")
        elif no_confirm:
            confirmed = True
        else:
            confirmed = input(f"  Delete {path} (these bytes are held elsewhere)? [y/N] ").strip().lower() == "y"
        if not confirmed:
            print("  ⏹️  Cancelled. Nothing was deleted and nothing was copied.")
            sys.exit(0)
        digest = _sha256_file(path)
        size = path.stat().st_size
        try:
            path.unlink()
        except OSError as exc:
            print(f"  ❌ Delete failed: {exc}")
            sys.exit(1)
        print(f"  ✅ Deleted: {path}")
        print(f"  📦 Vault: none needed — the same bytes are held: {licence_detail}")
        if receipt:
            _write_receipt(receipt, {
                "schema": "1.0",
                "ts": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "act": "safe_delete",
                "source": str(path),
                "bytes": size,
                "sha256": digest,
                "reason": reason or "",
                "owner_word": maxwell_confirmed or "",
                "licence": licence_detail,
                "backup": "",
            })
        return

    base = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    backup_subdir = BACKUP_DIR / base
    n = 1
    while backup_subdir.exists():
        backup_subdir = BACKUP_DIR / f"{base}_{n}"
        n += 1
    backup_subdir.mkdir(parents=True)

    dest = backup_subdir / path.name
    size_str = get_size_str(path)

    print(f"\n{'=' * 60}")
    print(f"SAFE DELETE — {path}")
    print(f"{'=' * 60}")
    print(f"  Size:    {size_str}")
    print(f"  Type:    {'Directory' if path.is_dir() else 'File'}")
    print(f"  Reason:  {reason or 'Not specified'}")
    print(f"  Backup:  {dest}")
    print()

    # Copy to backup
    try:
        if path.is_dir():
            shutil.copytree(path, dest)
        else:
            shutil.copy2(path, dest)
        print(f"  ✅ Backup created: {dest}")
    except Exception as e:
        print(f"  ❌ Backup failed: {e}")
        sys.exit(1)

    # VERIFY THE BACKUP before anything is deleted (R5 concern 2026-10-28, BUG-1102b): a backup
    # that is not verified is not a backup, and the deletion it protects is irreversible.
    ok, verify_detail = _verify_backup(path, dest)
    if not ok:
        print(f"  ❌ {verify_detail}")
        print("  ⛔ REFUSING to delete: the backup does not match the source. Nothing was deleted.")
        sys.exit(1)
    print(f"  ✅ Backup verified: {verify_detail}")

    # Confirmation
    if maxwell_confirmed:
        confirmed = True
        print(f"  ✅ Maxwell-confirmed: {maxwell_confirmed}")
    elif no_confirm:
        confirmed = True
    else:
        response = input(f"  Delete {path}? [y/N] ").strip().lower()
        confirmed = response == "y"

    if not confirmed:
        print("  ⏹️  Cancelled. Backup preserved at:", dest)
        sys.exit(0)

    #: THE RECEIPT IS WRITTEN FROM FACTS TAKEN BEFORE THE BYTES LEAVE (BUG-1431): digest and size are read
    #: here, because after the unlink/rmtree the target no longer exists and the row would record a zero.
    pre_size = path.stat().st_size if path.is_file() else sum(
        f.stat().st_size for f in path.rglob("*") if f.is_file())
    pre_digest = _sha256_file(path) if path.is_file() else ""

    # Delete
    try:
        if path.is_dir():
            shutil.rmtree(path)
        else:
            path.unlink()
        print(f"  ✅ Deleted: {path}")
        print(f"  📦 Backup preserved at: {dest}")
        print("  ℹ️  Log to DECISION-LOG.md if this is a pipeline output deletion.")
    except Exception as e:
        print(f"  ❌ Delete failed: {e}")
        sys.exit(1)
    if receipt:
        _write_receipt(receipt, {
            "schema": "1.0",
            "ts": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "act": "safe_delete",
            "source": str(path),
            "bytes": pre_size,
            "sha256": pre_digest,
            "reason": reason or "",
            "owner_word": maxwell_confirmed or "",
            "licence": "vault copy verified",
            "backup": str(dest),
        })


def list_pending():
    """List all deletion backups."""
    if not BACKUP_DIR.exists():
        print("No deletion backups found.")
        return
    backups = sorted(BACKUP_DIR.iterdir())
    if not backups:
        print("No deletion backups found.")
        return
    print(f"\nDeletion backups ({len(backups)}):")
    print("-" * 60)
    for b in backups:
        size = get_size_str(b)
        items = len(list(b.rglob("*"))) if b.is_dir() else 1
        print(f"  {b.name}  |  {size}  |  {items} items")


def selftest():
    """Known-answer controls for the BUG-1102 four-axis gate (nothing is deleted, 0 model calls)."""
    import inspect

    failures: list[str] = []
    checks = 0

    def check(name, cond, detail=""):
        nonlocal checks
        checks += 1
        if cond:
            print(f"  PASS {name}")
        else:
            failures.append(name)
            print(f"  FAIL {name} {detail}")

    # A. the gate config is readable and declares at least one root (a deleter that cannot read its own
    #    gate would fail OPEN - the exact direction BUG-1102 is about).
    roots = _delete_safety_roots()
    check("the delete-safety config declares >= 1 model/storage root", len(roots) >= 1, f"roots={len(roots)}")

    # B. a path under the FIRST declared root reads as MODEL BYTES (so the four axes will be asked).
    probe_under = roots[0] / "__selftest_probe__"
    check("a path under the first declared root reads as model bytes", _is_model_bytes(probe_under) is True)

    # C. a non-model path is NOT gated as model bytes, and the rail is never invoked (0 model calls).
    probe_out = ROOT / "temp" / "__selftest_not_model__"
    check("a non-model path is not gated as model bytes", _is_model_bytes(probe_out) is False)
    safe, detail = delete_rail_gate(probe_out)
    check("a non-model path passes the gate WITHOUT invoking the rail",
          safe is True and "not model bytes" in detail, detail)

    # D. the gate is NON-BYPASSABLE: delete_rail_gate exposes no parameter that could skip the four axes.
    params = list(inspect.signature(delete_rail_gate).parameters)
    check("the gate exposes no bypass parameter (an owner word cannot skip the four axes)",
          params == ["path"], f"params={params}")

    # E. the BACKUP is VERIFIED, and a SHORT backup is refused (R5 finding 2026-10-28, BUG-1102b).
    import tempfile

    with tempfile.TemporaryDirectory() as td:
        src = Path(td) / "src"
        src.mkdir()
        (src / "a.txt").write_text("hello", encoding="utf-8")
        (src / "b.txt").write_text("world", encoding="utf-8")
        good = Path(td) / "good"
        shutil.copytree(src, good)
        ok_good, _ = _verify_backup(src, good)
        check("a matching backup verifies", ok_good is True)
        short = Path(td) / "short"
        shutil.copytree(src, short)
        (short / "b.txt").unlink()
        ok_short, detail_short = _verify_backup(src, short)
        check("a short backup is REFUSED (never delete on hope)", ok_short is False, detail_short)

    # F. THE GIT LICENCE (BUG-1402), in a FIXTURE repository so the control never reads the live object store
    #    (D-2676). BOTH DIRECTIONS on all four facts: a committed file must be provable, and every way of NOT
    #    holding the bytes - a modified file, a wrong sha, a dangling blob, a directory - must be refused. A
    #    control that only forbids would also pass if the proof refused everything.
    with tempfile.TemporaryDirectory() as td:
        repo = Path(td) / "repo"
        repo.mkdir()
        env_git = ["git", "-c", "user.email=selftest@example.invalid", "-c", "user.name=selftest"]
        subprocess.run([*env_git, "init", "-q"], cwd=repo, capture_output=True, check=False)
        subject = repo / "decisions.yaml"
        subject.write_text("committed bytes\n", encoding="utf-8")
        subprocess.run([*env_git, "add", "decisions.yaml"], cwd=repo, capture_output=True, check=False)
        subprocess.run([*env_git, "commit", "-qm", "fixture"], cwd=repo, capture_output=True, check=False)
        blob = subprocess.run(["git", "hash-object", "decisions.yaml"], cwd=repo,
                              capture_output=True, text=True, check=False).stdout.strip()
        ok, detail = _prove_git_holds(subject, blob, repo=repo)
        check("a COMMITTED file's bytes are proven held (present AND reachable)", ok is True, detail)

        subject.write_text("DIRTY bytes git never saw\n", encoding="utf-8")
        ok, detail = _prove_git_holds(subject, blob, repo=repo)
        check("a file whose bytes are NOT the blob is refused - the dirty pre-image (BUG-1401)",
              ok is False and "never committed" in detail, detail)

        subject.write_text("committed bytes\n", encoding="utf-8")
        ok, _ = _prove_git_holds(subject, "0" * 40, repo=repo)
        check("a WRONG sha is refused (the proof names the blob it verified)", ok is False)

        dangling = subprocess.run(["git", "hash-object", "-w", "--stdin"], cwd=repo,
                                  input="never committed\n", capture_output=True, text=True,
                                  check=False).stdout.strip()
        orphan = repo / "orphan.txt"
        orphan.write_text("never committed\n", encoding="utf-8")
        ok, detail = _prove_git_holds(orphan, dangling, repo=repo)
        check("a DANGLING blob (present, reachable from no ref) is refused - gc may prune it (BUG-1402)",
              ok is False and "REACHABLE" in detail, detail)

        ok, _ = _prove_git_holds(repo, blob, repo=repo)
        check("a DIRECTORY is refused (one blob names one byte-set)", ok is False)

    # G. THE HELD-ELSEWHERE LICENCE (BUG-1431): a second copy of the SAME bytes needs no vault copy, but
    #    "same work" is not "same bytes" - a re-download of one work with a different edition must FAIL, and
    #    so must a same-size corruption, a missing twin and a directory. A name or a size alone is never a
    #    proof, which is why the digest is demanded.
    with tempfile.TemporaryDirectory() as td:
        twin = Path(td) / "library" / "book.epub"
        twin.parent.mkdir(parents=True)
        twin.write_bytes(b"the library's own copy\n")
        arrival = Path(td) / "inbox" / "book.epub"
        arrival.parent.mkdir(parents=True)
        arrival.write_bytes(b"the library's own copy\n")
        ok, detail = _prove_held_elsewhere(arrival, twin)
        check("an IDENTICAL byte-set held elsewhere licences a no-vault delete", ok is True, detail)

        arrival.write_bytes(b"the library's own copz\n")   # same size, one byte different
        ok, detail = _prove_held_elsewhere(arrival, twin)
        check("a SAME-SIZE, different-bytes twin is REFUSED (a re-download is not a copy)",
              ok is False and "DIFFERENT bytes" in detail, detail)

        arrival.write_bytes(b"the library's own copy\n")
        ok, _ = _prove_held_elsewhere(arrival, Path(td) / "nowhere.epub")
        check("a twin that does not resolve holds nothing (refused)", ok is False)

        ok, _ = _prove_held_elsewhere(arrival, Path(td) / "library")
        check("a DIRECTORY twin is refused (one digest names one byte-set)", ok is False)

        # the RECEIPT verifies its own growth, and a second call appends rather than clobbers
        rows = Path(td) / "receipt.jsonl"
        _write_receipt(rows, {"act": "safe_delete", "source": "a"})
        _write_receipt(rows, {"act": "safe_delete", "source": "b"})
        lines = rows.read_text(encoding="utf-8").splitlines()
        check("each deletion appends ONE line and never clobbers an earlier one",
              len(lines) == 2 and all(json.loads(x)["act"] == "safe_delete" for x in lines))

    if failures:
        return 1
    # ── BUG-1606: the dependency gate, in both directions ─────────────────────────────────────────
    # A gate that only ever refuses is as useless as one that never fires: the subject here is "does
    # anything still NAME this path", so the controls must show a named path refused AND an unnamed one
    # allowed, and must show that an UNANSWERABLE scan refuses rather than reading as "no dependents".
    live_dir = "knowledge pipeline/stage4_merge/t11"       # receipted by config/handoffs.yaml
    quiet_dir = "knowledge pipeline/stage1_3_prefilter/t11"
    live, _hist, proven = dependents_of(live_dir)
    check("the dependency scan runs on a checkout", proven is True)
    check("a receipted archive path has LIVE readers (the BUG-1606 case)", len(live) > 0, f"live={len(live)}")
    ok, detail = dependents_gate(live_dir)
    check("a path with LIVE readers is REFUSED", ok is False and "LIVE reader" in detail, detail[:80])
    ok, detail = dependents_gate(live_dir, acknowledged="owner inspected them")
    check("an acknowledged archive still records the count instead of hiding it",
          ok is True and "acknowledged" in detail, detail[:80])

    import tempfile as _tf
    with _tf.TemporaryDirectory() as _tmp:
        ok, detail = dependents_gate(Path(_tmp) / "nowhere", )
        check("a path OUTSIDE the checkout is REFUSED, never read as 'no dependents'",
              ok is False and "COULD NOT RUN" in detail, detail[:80])
        ok, detail = dependents_gate(Path(_tmp) / "nowhere", acknowledged="because I said so")
        check("an owner word cannot license NOT LOOKING", ok is False and "COULD NOT RUN" in detail, detail[:80])

    print(f"ok safe_delete selftest: {checks - len(failures)}/{checks} controls")
    return 0


def main():
    parser = argparse.ArgumentParser(
        description="Safe deletion tool for Maxwell OS pipeline output."
    )
    parser.add_argument("path", nargs="?", help="Path to file or directory to delete")
    parser.add_argument("--reason", help="Why this deletion is happening")
    parser.add_argument(
        "--no-confirm", action="store_true", help="Skip interactive confirmation"
    )
    parser.add_argument(
        "--maxwell-confirmed",
        help="Maxwell-authorized deletion with logged reason. "
        "Must reference a DECISION-LOG entry.",
    )
    parser.add_argument(
        "--list-pending", action="store_true", help="List all deletion backups"
    )
    parser.add_argument(
        "--git-proof",
        metavar="BLOB_SHA",
        help="delete WITHOUT a vault copy because git holds these bytes (verified present AND reachable, "
             "BUG-1402); the proof is demanded before anything is copied or removed",
    )
    parser.add_argument(
        "--held-at",
        metavar="PATH",
        help="delete WITHOUT a vault copy because an IDENTICAL byte-set (same sha256, proven) is held at "
             "PATH - the library's own copy of an arrival (BUG-1431); a same-size twin is REFUSED",
    )
    parser.add_argument(
        "--dependents-ok",
        metavar="REASON",
        help="record that the LIVE readers naming this path were inspected and the archive is still intended "
             "(BUG-1606). A record, never a bypass: an unanswerable scan refuses even with it",
    )
    parser.add_argument(
        "--receipt",
        metavar="PATH",
        help="append one JSONL line (source, bytes, sha256, licence, backup) to this receipt file",
    )
    parser.add_argument(
        "--selftest", action="store_true", help="Run the BUG-1102 four-axis gate known-answer controls"
    )

    args = parser.parse_args()

    if args.selftest:
        sys.exit(selftest())

    if args.list_pending:
        list_pending()
        return

    if not args.path:
        parser.print_help()
        sys.exit(1)

    backup_then_delete(
        args.path,
        reason=args.reason,
        no_confirm=args.no_confirm,
        maxwell_confirmed=args.maxwell_confirmed,
        git_proof=args.git_proof,
        held_at=args.held_at,
        receipt=args.receipt,
        dependents_ok=args.dependents_ok,
    )


if __name__ == "__main__":
    main()
