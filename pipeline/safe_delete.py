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
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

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


def backup_then_delete(path, reason, no_confirm=False, maxwell_confirmed=None, git_proof=None):
    """Backup then delete the target path, or - when git PROVES it holds the bytes - delete with no copy.

    `git_proof` is a blob sha. It is not a bypass: the four facts in `_prove_git_holds` are demanded
    BEFORE the four-axis rail, and a proof that fails deletes nothing. What it changes is the vault: a
    byte-set that git already holds needs no second copy on this filesystem, and copying it would make
    the reclamation net-zero while the receipt claimed success (BUG-1402).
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
    git_detail = ""
    if git_proof:
        proven, git_detail = _prove_git_holds(path, git_proof)
        if not proven:
            print(f"⛔ REFUSING (git does not hold these bytes): {path}")
            print(f"   {git_detail}")
            print("   Nothing was copied and nothing was deleted. Without the proof this is an owner-word act.")
            sys.exit(1)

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
        if not git_proof and need > free * 0.5 and os.environ.get('MAXWELL_SAFE_DELETE_LARGE') != '1':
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
    if git_proof:
        #: THE VAULT IS THE OBJECT STORE. Printing the sha is the receipt: a later reader can prove the bytes
        #: were recoverable at the moment of deletion without asking this tool anything.
        print(f"\n{'=' * 60}")
        print(f"SAFE DELETE (git-licensed, no vault copy) — {path}")
        print(f"{'=' * 60}")
        print(f"  Size:    {get_size_str(path)}")
        print(f"  Reason:  {reason or 'Not specified'}")
        print(f"  Licence: {git_detail}")
        print()
        if maxwell_confirmed:
            confirmed = True
            print(f"  ✅ Maxwell-confirmed: {maxwell_confirmed}")
        elif no_confirm:
            confirmed = True
        else:
            confirmed = input(f"  Delete {path} (git holds these bytes)? [y/N] ").strip().lower() == "y"
        if not confirmed:
            print("  ⏹️  Cancelled. Nothing was deleted and nothing was copied.")
            sys.exit(0)
        try:
            path.unlink()
        except OSError as exc:
            print(f"  ❌ Delete failed: {exc}")
            sys.exit(1)
        print(f"  ✅ Deleted: {path}")
        print(f"  📦 Vault: none needed — recovered from git: git cat-file -p {git_proof}")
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

    if failures:
        print(f"FAIL safe_delete selftest: {len(failures)} control(s) failed: {', '.join(failures)}")
        return 1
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
    )


if __name__ == "__main__":
    main()
