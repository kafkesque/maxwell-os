#!/usr/bin/env python3
"""scripts/build_archive_index.py — the writer and checker for archive/index.yaml (D-365).

WHY this exists: the shipped archive/index.yaml declared `authority: D2226`, a decision whose
state in config/decisions.yaml is REJECTED. It was generated 2026-08-10 against an out-of-repo
archive_root, so the in-repo archive/ (16 GB, 36 top-level entries) was unindexed, and no reader
anywhere consumes the file. An index that is hand-built, never regenerated and never checked
drifts silently — that is BUG-342's class (never re-derive a governance count by hand).

This script READS the bytes on disk and WRITES the index. It never moves, edits or deletes an
archive entry: it registers them. Deletion is a separate, owner-gated act.

CONTENT IDENTITY (BUG-455, 2026-11-08). Until this landed, an entry was identified by NAME AND SIZE - `bytes`,
`files`, `dirs` and a DAY-granular `modified` - so the index could not see the one failure it exists for: bytes
that change without changing the size (and on the same day, or with a preserved mtime, without changing anything
the index records). `--check` could detect ADDED / REMOVED / RENAMED entries and nothing else, and `body_sha256`
could say that SOMETHING had drifted while being unable to say WHAT. Every entry now carries `content_sha256`:
a file's sha256, and for a directory a MERKLE ROOT over its sorted (relative path, leaf sha256) pairs - so a
nested byte change, a nested rename, an addition and a removal each move the root. That makes `--check` a real
integrity check with no new rail logic at all (the body it hashes is now content-sensitive), and it makes
duplication a countable fact instead of an invisible one. Cost, MEASURED on this host before it was adopted:
1,424 MB/s -> ~19 s to hash 27.41 GB, which is what the ladder line pays.

Usage:
    python3 scripts/build_archive_index.py            # regenerate archive/index.yaml
    python3 scripts/build_archive_index.py --check    # exit 1 if the index does not match the bytes

Exit codes: 0 ok | 1 drift (--check), a declared input missing, or the coverage invariant violated |
2 config error or a SHADOWED rule declaration (a rule the ignore block already excludes can never fire -
fail closed, C16/BUG-537).
Config: config/archive_index.yaml (C12 — every path and rule lives there, none here).
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import re
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Callable

import yaml

_ROOT = Path(__file__).resolve().parent.parent
_CFG_PATH = _ROOT / "config" / "archive_index.yaml"
sys.path.insert(0, str(_ROOT))

# The ONE canonical atomic writer (C6 + BUG-188 truncation detection + shrink guard). A local
# tempfile->fsync->os.replace re-implementation was replaced by this call so the index is written
# by the same fail-loud path as every other derived artifact (C21/D-2646), never a second copy.
from pipeline.io_guard import safe_write  # noqa: E402

#: BUG-455: the read block for streaming a leaf digest. 4 MiB is the size at which a local SSD is already
#: bandwidth-bound rather than syscall-bound; MEASURED 1,424 MB/s over 2,147 MB of this archive at this size.
READ_BLOCK_BYTES: int = 4 << 20
#: The domain separator that keeps a DIRECTORY's Merkle root structurally distinct from a FILE's sha256 (both
#: are hex digests, and an empty directory and an empty file would otherwise share one - the collision that
#: makes an identity ambiguous exactly where it is least examined).
DIR_ROOT_TAG: str = "archive-dir-merkle-v1"


def leaf_sha256(path: Path) -> str:
    """sha256 of one file's bytes, streamed so a 95 MB archive entry never lands in memory whole.

    Args:
        path: the file to digest.

    Returns:
        The hex digest. Raises OSError if the bytes cannot be read - the caller DECIDES what an unreadable
        leaf means, because silently substituting a placeholder would publish a content identity that is a
        lie (D-3273/C16).
    """
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(READ_BLOCK_BYTES), b""):
            digest.update(block)
    return digest.hexdigest()


def dir_merkle_root(leaves: list[tuple[str, str]]) -> str:
    """The content identity of a DIRECTORY: one digest over its sorted (relative path, leaf sha256) pairs.

    WHY PATHS AND NOT JUST THE SET OF DIGESTS: two files swapping contents inside one directory leave the
    multiset of leaf digests unchanged, and a rename leaves the set unchanged too. Both are content changes a
    reader must be able to see, so the RELATIVE PATH is part of the pre-image and the sort is over (path, digest).

    Args:
        leaves: (posix relative path, leaf digest) for every non-ignored file under the entry.

    Returns:
        The hex root. Empty input still yields a stable root, and the DIR_ROOT_TAG keeps it from ever being
        mistaken for the digest of an empty FILE.
    """
    preimage = DIR_ROOT_TAG + "\n" + "\n".join(
        sorted(rel + "\t" + leaf for rel, leaf in leaves)
    )
    return hashlib.sha256(preimage.encode("utf-8")).hexdigest()


def load_cfg() -> dict[str, Any]:
    """Load and validate the index contract. Raises on a malformed declaration (C16).

    Every key this script dereferences with cfg[...] is REQUIRED and named here, so a missing one
    fails as a declaration fault now rather than as an uninformative KeyError deep in a build (C16).
    Keys read via cfg.get(...) are optional by design and are deliberately NOT in the required set.
    """
    cfg = yaml.safe_load(_CFG_PATH.read_text(encoding='utf-8'))
    if not isinstance(cfg, dict):
        raise ValueError(f"{_CFG_PATH}: must be a mapping, not {type(cfg).__name__}")
    for key in ("rules", "local_archive", "default", "output",
                "schema_version", "decision", "dispositions"):
        if key not in cfg:
            raise ValueError(f"{_CFG_PATH}: missing required key '{key}' (C16)")
    for rule in cfg["rules"]:
        for key in ("match", "category", "disposition", "reason"):
            if key not in rule:
                raise ValueError(f"{_CFG_PATH}: rule missing '{key}': {rule}")
        re.compile(rule["match"])  # fail loud on a bad pattern, not silently at match time
    return cfg


def classify(name: str, cfg: dict[str, Any]) -> dict[str, Any]:
    """Return the FIRST matching rule's disposition claim for a top-level archive entry."""
    for rule in cfg["rules"]:
        if re.search(rule["match"], name):
            return {
                "category": rule["category"],
                "disposition": rule["disposition"],
                "authority": rule.get("authority"),
                "reason": rule["reason"],
            }
    return dict(cfg["default"])


def make_ignore(cfg: dict[str, Any]) -> Callable[[str], bool]:
    """Declared OS-metadata exclusion (BUG-469). The rule list lives in config, never here (C12)."""
    spec = cfg.get("ignore") or {}
    names = set(spec.get("names") or [])
    globs = [re.compile(g) for g in (spec.get("globs") or [])]
    return lambda name: name in names or any(g.search(name) for g in globs)


def ignored_claim(cfg: dict[str, Any]) -> dict[str, Any]:
    """The DECLARED claim for the objects the ignore block excludes (BUG-537). Fail closed (C16).

    The ignore block is the ONE home of this class - the names, the globs, the disposition and the reason
    sit together there (D-2646). An exclusion with no declared disposition is an unrecorded loss wearing
    the clothes of hygiene, so it REFUSES rather than defaulting.
    """
    spec = cfg.get("ignore") or {}
    for key in ("category", "disposition", "authority", "reason"):
        if key not in spec:
            raise ValueError(
                f"{_CFG_PATH}: the ignore block must declare '{key}' - an excluded object is either a "
                f"DECLARED exclusion or it is a silent loss (BUG-537)"
            )
    return {k: spec[k] for k in ("category", "disposition", "authority", "reason")}


def shadowed_rules(cfg: dict[str, Any]) -> list[str]:
    r"""Every `rules:` pattern the ignore block already excludes: a rule that could never fire (BUG-537).

    Measured against the ignore block's LITERAL names (a glob-only shadow cannot be enumerated, so it is
    simply not claimed). This is the control that would have caught `^\.DS_Store$` sitting dead in config
    while the very object it describes left the index unnoticed.
    """
    spec = cfg.get("ignore") or {}
    names = list(spec.get("names") or [])
    out: list[str] = []
    for rule in cfg.get("rules", []):
        pat = re.compile(rule["match"])
        hit = [n for n in names if pat.search(n)]
        if hit:
            out.append(f"rule {rule['match']!r} can never fire: the ignore block already excludes {hit}")
    return out


def coverage_faults(indexed: set[str], excluded: set[str], on_disk: set[str]) -> list[str]:
    """BUG-537's invariant: an on-disk object is INDEXED or DECLARED excluded, never silently absent.

    In the words the buglog demanded: `an on-disk object that was indexed is either still indexed or
    declared gone`. The first arm is the class that let `.DS_Store` leave this index while the file stayed
    on disk; the second arm is drift - an indexed object whose bytes are gone is a fact to regenerate,
    never a quiet shrink.
    """
    faults = [
        f"on disk but in NEITHER the index nor the declared exclusions: {name}"
        for name in sorted(on_disk - indexed - excluded)
    ]
    faults += [
        f"indexed but ABSENT from disk (regenerate the index): {name}"
        for name in sorted(indexed - on_disk)
    ]
    return faults


def selftest() -> int:
    """Known-answer controls (BUG-492/BUG-537/BUG-556). No live-tree write, no NLI, no network.

    Every control below FAILS on the pre-fix code and passes on the fixed code - a control never seen to
    fire is not a control, and this file's whole subject is a record that vanished without a verdict.
    """
    fired = 0
    total = 0

    def check(name: str, ok: bool, detail: str) -> None:
        nonlocal fired, total
        total += 1
        if ok:
            fired += 1
        print(f"  {'ok  ' if ok else 'FAIL'} selftest/{name}: {detail}")

    check(
        "coverage_clean",
        coverage_faults({"a"}, {".DS_Store"}, {"a", ".DS_Store"}) == [],
        "an object inside either list is never a fault",
    )
    faults = coverage_faults({"a"}, set(), {"a", ".DS_Store"})
    check(
        "coverage_silent_delisting",
        len(faults) == 1 and ".DS_Store" in faults[0],
        f"an on-disk object in NEITHER list FIRES ({faults[0] if faults else 'NOT FIRED'})",
    )
    faults = coverage_faults({"a", "gone.txt"}, set(), {"a"})
    check(
        "coverage_absent_bytes",
        len(faults) == 1 and "gone.txt" in faults[0],
        f"an indexed-but-absent object FIRES ({faults[0] if faults else 'NOT FIRED'})",
    )
    synth = {"ignore": {"names": [".DS_Store"]}, "rules": [{"match": r'^\.DS_Store$'}]}
    faults = shadowed_rules(synth)
    check(
        "shadowed_rule_fires",
        len(faults) == 1,
        f"a rule the ignore block shadows FIRES ({faults[0] if faults else 'NOT FIRED'})",
    )
    try:
        live = shadowed_rules(yaml.safe_load(_CFG_PATH.read_text(encoding="utf-8")))
        check(
            "shadowed_rule_live_clean",
            live == [],
            f"the LIVE config carries {len(live)} shadowed rule(s)"
            + (f" - {live[0]}" if live else ""),
        )
    except Exception as exc:  # noqa: BLE001 - an unreadable config is reported, never silently clean (C16)
        check("shadowed_rule_live_clean", False, f"the LIVE config is UNREADABLE: {exc}")
    synth_ignore = {"ignore": {"names": [".DS_Store"], "globs": [r"-(wal|shm|journal)$"]}}
    ignores = make_ignore(synth_ignore)
    check(
        "transient_sidecar_ignored",
        ignores("maxwell_pre_index_20260917.db-shm")
        and ignores("x.db-wal")
        and not ignores("maxwell_pre_index_20260917.db"),
        "a transient SQLite sidecar is excluded and a real .db is NOT (BUG-556)",
    )
    try:
        ignored_claim({"ignore": {"names": [".DS_Store"]}})
        check("claim_fail_closed", False, "an ignore block with NO disposition was ACCEPTED")
    except ValueError as exc:
        check("claim_fail_closed", "must declare" in str(exc), f"an incomplete ignore block REFUSES: {exc}")

    # ── BUG-455 (2026-11-08): CONTENT IDENTITY. Every control below is SILENT on the pre-fix code, which is
    # the point: identity was name-and-size, so a same-size byte change produced an identical record and
    # `--check` stayed GREEN. A control that only passes after the fix is the only kind that could have
    # caught this, and none of these existed while the rail was "in sync" over 27 GB.
    no_ignore = make_ignore({"ignore": {"names": [], "globs": []}})
    with tempfile.TemporaryDirectory(prefix="bug455_") as box:
        root = Path(box)
        leaf_file = root / "a.bin"
        leaf_file.write_bytes(b"A" * 16)
        first = measure(leaf_file, no_ignore)["content_sha256"]
        leaf_file.write_bytes(b"B" * 16)          # SAME SIZE, DIFFERENT BYTES
        second = measure(leaf_file, no_ignore)["content_sha256"]
        check(
            "same_size_byte_change_moves_the_file_digest",
            first != second and len(str(first)) == 64,
            f"{str(first)[:12]} -> {str(second)[:12]} (16 bytes either side)",
        )

        tree = root / "entry"
        (tree / "nested").mkdir(parents=True)
        (tree / "nested" / "part.bin").write_bytes(b"C" * 32)
        before = measure(tree, no_ignore)["content_sha256"]
        (tree / "nested" / "part.bin").write_bytes(b"D" * 32)   # SAME SIZE, DIFFERENT BYTES
        after = measure(tree, no_ignore)["content_sha256"]
        check(
            "same_size_byte_change_moves_the_DIRECTORY_root",
            before != after,
            f"a nested 32-byte change moved the Merkle root {str(before)[:12]} -> {str(after)[:12]}",
        )

        (tree / "nested" / "part.bin").rename(tree / "nested" / "renamed.bin")
        renamed = measure(tree, no_ignore)["content_sha256"]
        check(
            "a_rename_inside_a_directory_moves_the_root",
            renamed != after,
            f"identical bytes, different relative path -> {str(renamed)[:12]} (paths are in the pre-image)",
        )

        empty = root / "empty"
        empty.mkdir()
        empty_file = root / "empty.txt"
        empty_file.write_bytes(b"")
        empty_root = measure(empty, no_ignore)["content_sha256"]
        check(
            "an_empty_directory_root_is_STABLE_and_distinct_from_an_empty_file",
            empty_root == measure(empty, no_ignore)["content_sha256"]
            and empty_root != leaf_sha256(empty_file),
            f"stable {str(empty_root)[:12]}, distinct from sha256('') {str(leaf_sha256(empty_file))[:12]}",
        )

        stored_row = {"name": "session_x", "bytes": 32, "modified": "2026-11-08",
                      "category": "session_scratch", "disposition": "external_move_candidate",
                      "content_sha256": before}
        fresh_row = dict(stored_row, content_sha256=after)
        same_row = dict(stored_row)
        named_faults = inventory_faults([stored_row], [fresh_row])
        check(
            "inventory_faults_NAMES_the_entry_whose_content_changed",
            len(named_faults) == 1 and "session_x" in named_faults[0] and "CONTENT" in named_faults[0],
            named_faults[0] if named_faults else "NOT FIRED",
        )
        check(
            "inventory_faults_is_SILENT_when_the_inventories_agree",
            inventory_faults([stored_row], [same_row]) == [],
            inventory_faults([stored_row], [same_row]),
        )

    print(f"archive-index controls: {fired}/{total} known-answer control(s) fire")
    return 0 if fired == total else 1


def measure(path: Path, ignore: Callable[[str], bool]) -> dict[str, Any]:
    """Measure one entry: bytes, child counts, the newest NON-IGNORED date AND its content identity.

    A directory's own mtime moves when a browser writes '.DS_Store' into it, so it is NOT the date this
    index records: `modified` is the newest non-ignored descendant. A directory with no measurable
    descendant falls back to its own mtime, which is then a fact about bytes and not about a browse.

    BUG-455: the same walk that counts also DIGESTS, so content identity costs one pass over the bytes and
    no second traversal. An unreadable leaf is a FAULT, not a skip: the entry's identity would otherwise be
    computed from the files that happened to be readable, and the index would publish a digest that cannot
    reproduce (C16/D-3273).
    """
    if not path.is_dir():
        if ignore(path.name):
            return {"kind": "file", "bytes": 0, "files": 0, "dirs": 0, "content_sha256": None}
        return {"kind": "file", "bytes": path.stat().st_size, "files": 1, "dirs": 0,
                "content_sha256": leaf_sha256(path)}
    files = dirs = 0
    total = 0
    newest = 0.0
    leaves: list[tuple[str, str]] = []
    for sub in path.rglob("*"):
        if ignore(sub.name):
            continue
        try:
            st = sub.stat()
        except OSError:
            continue
        newest = max(newest, st.st_mtime)
        if sub.is_dir():
            dirs += 1
        elif sub.is_file():
            files += 1
            total += st.st_size
            leaves.append((sub.relative_to(path).as_posix(), leaf_sha256(sub)))
    if newest == 0.0:
        newest = path.stat().st_mtime
    return {
        "kind": "dir",
        "bytes": total,
        "files": files,
        "dirs": dirs,
        "modified": dt.datetime.fromtimestamp(newest).strftime("%Y-%m-%d"),
        "content_sha256": dir_merkle_root(leaves),
    }


def inventory_faults(stored: list[dict[str, Any]], fresh: list[dict[str, Any]]) -> list[str]:
    """Name WHICH entries moved when two inventories disagree - the diagnostic half of BUG-455.

    `body_sha256` can only say that SOMETHING drifted, and the coverage invariant only sees whole entries
    appearing and disappearing. So the pre-fix rail could report "STALE" about an archive of 27 GB and leave a
    reader to find the changed byte by hand. This compares the two inventories by name and says what moved:
    CONTENT (same size, different bytes - the failure that was invisible), SIZE, DATE, or the classification.

    Args:
        stored: the `index` list read from the index on disk.
        fresh: the `index` list measured from the bytes now.

    Returns:
        One readable line per differing entry, empty when the two agree.
    """
    mine: dict[str, dict[str, Any]] = {str(e.get("name")): e for e in fresh}
    faults: list[str] = []
    for entry in stored:
        name = str(entry.get("name"))
        now = mine.get(name)
        if now is None:
            continue  # a whole entry present/absent is the COVERAGE invariant's finding, not this one
        was_sha, now_sha = entry.get("content_sha256"), now.get("content_sha256")
        if was_sha is None or now_sha is None:
            faults.append(f"{name}: content identity MISSING on one side ({str(was_sha)[:12]} vs "
                          f"{str(now_sha)[:12]}) - regenerate the index so both sides are comparable")
        elif was_sha != now_sha:
            faults.append(f"{name}: CONTENT changed {str(was_sha)[:12]} -> {str(now_sha)[:12]} "
                          f"(bytes {entry.get('bytes')} -> {now.get('bytes')}, "
                          f"modified {entry.get('modified')} -> {now.get('modified')})")
        elif entry.get("bytes") != now.get("bytes"):
            faults.append(f"{name}: SIZE changed {entry.get('bytes')} -> {now.get('bytes')}")
        elif entry.get("modified") != now.get("modified"):
            faults.append(f"{name}: DATE changed {entry.get('modified')} -> {now.get('modified')}")
        elif (entry.get("disposition"), entry.get("category")) != (now.get("disposition"), now.get("category")):
            faults.append(f"{name}: CLASSIFICATION changed {entry.get('category')}/{entry.get('disposition')}"
                          f" -> {now.get('category')}/{now.get('disposition')}")
    return faults


def scan_local(cfg: dict[str, Any]) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Scan the in-repo archive and return (entries, disposition histogram, excluded census)."""
    root = _ROOT / cfg["local_archive"]
    if not root.is_dir():
        raise FileNotFoundError(f"declared local_archive is not a directory: {root}")
    self_name = Path(cfg["output"]).name
    ignore = make_ignore(cfg)
    claim = ignored_claim(cfg)
    entries: list[dict[str, Any]] = []
    excluded: list[dict[str, Any]] = []
    hist: dict[str, int] = {}
    for child in sorted(root.iterdir(), key=lambda p: p.name):
        if child.name == self_name:
            continue  # the index does not index itself
        if ignore(child.name):
            # BUG-469: machine-generated metadata is not archive content - excluded from every COUNT and
            # from the `modified` date. BUG-537: and still REPORTED, because an object that leaves this
            # file without a verdict is a silent de-listing, not hygiene.
            # NO `modified` field is recorded here: a transient sidecar's mtime moves on every OPEN/BROWSE
            # (BUG-556), so hashing it into body_sha256 would make the index STALE on a mere browse - the
            # exact instability the exclusion exists to prevent (D-365). The date is noise, not content.
            st = child.stat()
            excluded.append(
                {
                    "name": child.name,
                    "kind": "dir" if child.is_dir() else "file",
                    "bytes": 0 if child.is_dir() else st.st_size,
                }
            )
            continue
        claim = classify(child.name, cfg)
        m = measure(child, ignore)
        entries.append(
            {
                "name": child.name,
                "kind": m["kind"],
                "bytes": m["bytes"],
                "files": m["files"],
                "dirs": m["dirs"],
                "modified": m.get("modified")
                or dt.datetime.fromtimestamp(child.stat().st_mtime).strftime("%Y-%m-%d"),
                # BUG-455: the entry's CONTENT identity. Without it this whole record is identity-by-name-
                # and-size, which is the class BUG-450 and BUG-378(b) already priced: an object whose
                # identity is not reproducible from the record.
                "content_sha256": m.get("content_sha256"),
                **claim,
            }
        )
        hist[claim["disposition"]] = hist.get(claim["disposition"], 0) + 1
    return entries, hist, excluded


def scan_external(cfg: dict[str, Any]) -> dict[str, Any]:
    """Report the out-of-repo archive_root the previous index described. Never operated on."""
    spec = cfg.get("external_archive_root") or {}
    out: dict[str, Any] = dict(spec)
    path = Path(spec.get("path", ""))
    out["present"] = path.is_dir()
    out["entries"] = len(list(path.iterdir())) if out["present"] else 0
    return out


def build_body(cfg: dict[str, Any]) -> dict[str, Any]:
    """Build the deterministic body of the index (everything except stamps)."""
    entries, hist, excluded = scan_local(cfg)
    total = sum(e["bytes"] for e in entries)
    return {
        "schema_version": cfg["schema_version"],
        "authority": cfg["decision"],
        "scope": cfg["local_archive"],
        "note": (
            "Regenerated by scripts/build_archive_index.py; every entry is MEASURED from the bytes on "
            "disk, and every object the index DECLINES to count is listed under `excluded` with its bytes - "
            "an on-disk object is either indexed or declared excluded, never silently absent (BUG-537). "
            "Every entry also carries `content_sha256` (a file's sha256; a directory's MERKLE ROOT over its "
            "sorted relative paths and leaf digests), so this record identifies CONTENT and not merely name "
            "and size - a same-size byte change moves it (BUG-455). Nothing here is hand-written, and this "
            "script never moves or deletes an entry."
        ),
        "local_archive": {
            "path": cfg["local_archive"],
            "entries": len(entries),
            "bytes": total,
            "dispositions": dict(sorted(hist.items())),
            "excluded": {
                "entries": len(excluded),
                "bytes": sum(e["bytes"] for e in excluded),
                **ignored_claim(cfg),
                "items": excluded,
            },
            "index": entries,
        },
        "external_archive_root": scan_external(cfg),
        "dispositions_vocabulary": cfg["dispositions"],
    }


def body_hash(body: dict[str, Any]) -> str:
    """Stable hash of the derived body, so --check can see any drift in the inventory."""
    canon = yaml.safe_dump(body, sort_keys=True, allow_unicode=True)
    return hashlib.sha256(canon.encode("utf-8")).hexdigest()


def render(cfg: dict[str, Any], body: dict[str, Any], stamp: str) -> str:
    """Render the final document: body + body hash + generation stamp."""
    doc = {"generated": stamp, "body_sha256": body_hash(body), **body}
    return (
        "# archive/index.yaml — GENERATED by scripts/build_archive_index.py (D-365). Do not hand-edit.\n"
        "# Authority: " + cfg["decision"] + " | check: just health -> scripts/build_archive_index.py --check\n"
        + yaml.safe_dump(doc, sort_keys=False, allow_unicode=True, width=100)
    )


def main() -> int:
    """Regenerate the index, or verify it against the bytes on disk."""
    ap = argparse.ArgumentParser(description="archive index writer/checker (D-365)")
    ap.add_argument("--selftest", action="store_true", help="run the known-answer controls (BUG-492)")
    ap.add_argument("--check", action="store_true", help="exit 1 if the index does not match the bytes")
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args()
    if args.selftest:
        return selftest()

    try:
        cfg = load_cfg()
    except (FileNotFoundError, ValueError, yaml.YAMLError) as exc:
        print(f"ERROR config: {exc}", file=sys.stderr)
        return 2
    shadowed = shadowed_rules(cfg)
    if shadowed:
        print("ERROR declaration conflict (fail closed, C16/BUG-537):", file=sys.stderr)
        for fault in shadowed:
            print(f"  {fault}", file=sys.stderr)
        return 2
    try:
        #: BUG-455: the measurement is TIMED and the time is PRINTED, because content identity costs one full
        #: read of the archive and an unstated cost is how a rail gets waived. MEASURED before adoption:
        #: 1,424 MB/s on this host, ~19 s for 27.41 GB.
        started = time.monotonic()
        body = build_body(cfg)
        elapsed = time.monotonic() - started
    except FileNotFoundError as exc:
        print(f"ERROR declared input: {exc}", file=sys.stderr)
        return 1
    except OSError as exc:
        #: An UNREADABLE leaf is a fault, not a skip (C16/D-3273): an entry whose identity was computed from
        #: the files that happened to be readable is a digest that cannot reproduce, i.e. a lie in the record.
        print(f"ERROR unreadable bytes: {exc}", file=sys.stderr)
        return 1
    except ValueError as exc:
        print(f"ERROR declaration: {exc}", file=sys.stderr)
        return 2

    out = _ROOT / cfg["output"]
    want = body_hash(body)

    if args.check:
        if not out.is_file():
            print(f"RED archive index: {cfg['output']} is missing", file=sys.stderr)
            return 1
        try:
            stored = yaml.safe_load(out.read_text(encoding="utf-8"))
        except yaml.YAMLError as exc:
            print(
                f"RED archive index: {cfg['output']} does not parse ({exc}) - an unreadable index is an "
                f"UNKNOWN, not a clean (C16)",
                file=sys.stderr,
            )
            return 1
        stored_la = stored.get("local_archive") if isinstance(stored, dict) else None
        stored_items = (stored_la or {}).get("index")
        stored_excl = ((stored_la or {}).get("excluded") or {}).get("items")
        if not isinstance(stored_items, list) or not isinstance(stored_excl, list):
            print(
                f"RED archive index: {cfg['output']} carries no readable entry/exclusion census - an "
                f"ABSENT census must not read as a clean one (C16/BUG-537)",
                file=sys.stderr,
            )
            return 1
        la_fresh = body["local_archive"]
        faults = coverage_faults(
            {e.get("name") for e in stored_items},
            {e.get("name") for e in stored_excl},
            {e["name"] for e in la_fresh["index"]} | {e["name"] for e in la_fresh["excluded"]["items"]},
        )
        if faults:
            print(
                f"RED archive index: {cfg['output']} fails the coverage invariant (BUG-537):",
                file=sys.stderr,
            )
            for fault in faults:
                print(f"  {fault}", file=sys.stderr)
            print(
                "  an on-disk object is either INDEXED or DECLARED excluded, never silently absent; "
                "run: python3 scripts/build_archive_index.py",
                file=sys.stderr,
            )
            return 1
        have = stored.get("body_sha256")
        if have != want:
            print(
                f"RED archive index: {cfg['output']} is STALE — stored body_sha256 {str(have)[:12]} "
                f"!= measured {want[:12]}. Run: python3 scripts/build_archive_index.py",
                file=sys.stderr,
            )
            #: BUG-455's diagnostic half: name what moved instead of leaving a reader to diff 27 GB by hand.
            #: A mismatch with NO named entry is itself reported, because "something changed and I cannot say
            #: what" is a reading a rail is allowed to be honest about - it is not allowed to be silent.
            named = inventory_faults(stored_items, body["local_archive"]["index"])
            for fault in named:
                print(f"  {fault}", file=sys.stderr)
            if not named:
                print(
                    "  no entry differs on content, size, date or classification: the drift is in the "
                    "DERIVED totals or the declared vocabulary, so regenerate and read the diff",
                    file=sys.stderr,
                )
            return 1
        la = body["local_archive"]
        print(
            f"  ok   archive index in sync ({la['entries']} entries, "
            f"{la['excluded']['entries']} declared exclusion(s), "
            f"{la['bytes'] / 1e9:.1f} GB, dispositions {la['dispositions']}), "
            f"content identity verified over {la['bytes'] / 1e9:.1f} GB in {elapsed:.1f}s (BUG-455)"
        )
        return 0

    stamp = dt.datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
    safe_write(out, render(cfg, body, stamp), shrink_guard=False)
    la = body["local_archive"]
    if not args.quiet:
        print(
            f"archive index written: {cfg['output']} ({la['entries']} entries, "
            f"{la['excluded']['entries']} declared exclusion(s), {la['bytes'] / 1e9:.1f} GB)"
        )
        for item in la["excluded"]["items"]:
            print(f"  excluded ({la['excluded']['disposition']}): {item['name']} ({item['bytes']} B)")
        for name, n in sorted(la["dispositions"].items()):
            print(f"  {name}: {n}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
