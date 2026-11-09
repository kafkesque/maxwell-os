#!/usr/bin/env python3
"""git_duplex_content_census_20261109.py — IS THE BYTE IN GIT, OR ONLY THE NAME?

THE QUESTION, AND WHY A NAME IS NOT AN ANSWER. `scripts/reclaim_audit.py` routes every `backups/*.PRE_*`
pre-image to ROUTE_ROTATE ("git already holds the pre-image") through `_git_duplex_subject()`, which resolves
the ORIGINAL BASENAME a pre-image duplicates and then asks one question of git: is that basename in
`git ls-files`? That is a NAME test. Doctrine D-3273 says a name or a listing proves existence and never
content identity, and D-3406 says an unsubstantiated git-duplex claim DOWNGRADES to sole copy. So the route
that needs no owner word currently rests on a fact nobody measured.

This instrument measures it with CONTENT, for exactly one population: every regular file in `backups/` that
the existing classifier puts on the ROUTE_ROTATE path. For each such file it computes the git blob id of the
file's OWN bytes and asks whether that id is reachable in this repository's object store. Same reading for
every row, no sampling, no shelling out per file.

WHAT IT DELIBERATELY REUSES. `classify()`, `_git_duplex_subject()`, `_tracked_basenames()` and
`_cited_names()` are imported from `scripts.reclaim_audit` rather than re-implemented, so this census grades
the route the audit actually takes and cannot drift from the naming rule or the route order. The keep count
comes from `config/retention.yaml` -> `keep.git_duplex.keep_newest_per_name`; a literal copied here would be a
second copy of a policy and would go stale in silence (C12).

WHAT IT REFUSES TO DO. It deletes, moves and writes nothing under `backups/`: no unlink, no rename, no open
for write, no `git gc|add|commit|prune`. It runs the read-only git plumbing (`rev-list`, `cat-file`,
`hash-object`, `ls-files`, `rev-parse`) and writes one receipt. It is a measurement, never a verdict, and it
does not argue for an act.

WHAT IT DOES NOT PROVE. A blob id present in the object store proves the BYTE is in git; it does not prove the
byte is reachable from a named ref, nor that restoring it would reproduce the pre-image's ROLE (the file the
writer replaced at that instant). `git rev-list --objects --all` covers every ref in this repository and
nowhere else, so a copy living in a remote this clone has not fetched is invisible to it - the instrument's
silence about a byte is not proof the byte is gone.

Usage:
    python3 governance/evidence/git_duplex_content_census_20261109.py
    python3 governance/evidence/git_duplex_content_census_20261109.py --json-only
    python3 governance/evidence/git_duplex_content_census_20261109.py --selftest

EXIT: 0 measured | 1 a fault (git unavailable, backups absent, a blob id that disagrees with git).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from collections.abc import Iterable, Sequence
from datetime import date
from pathlib import Path

sys.path.insert(0, ".")

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from scripts.lib.write_guard import (  # noqa: E402 - after the path bootstrap
    OWNED_ANY,
    write_document,
)
from scripts.reclaim_audit import (  # noqa: E402 - the path bootstrap above must run first
    ROUTE_OWNER,
    ROUTE_ROTATE,
    _cited_names,
    _git_duplex_subject,
    _load_cfg,
    _tracked_basenames,
    classify,
)

SCHEMA_VERSION = "1"
AUTHORITY = (
    "D-3406 (a git-duplex claim git cannot substantiate downgrades to sole copy); "
    "D-3273 (a name or a listing proves existence, never content identity)"
)

#: Read size for the streaming blob-id computation. 8 MiB keeps peak memory flat across a 1.9 GB home.
CHUNK_BYTES = 8 * 1024 * 1024
#: A git object id is 40 lowercase hex characters (SHA-1); the object-store reader keeps only these.
HEX_LEN = 40
#: The declared backup home this census measures. Any other home is out of scope by construction.
BACKUP_HOME = "backups"
#: The separator write_guard embeds between the original stem and its writer tag.
PRE_SEP = ".PRE_"
#: Prefix a rev spec with this to name the same path as it stands at HEAD.
HEAD_PREFIX = "HEAD:"
#: How many files the local blob-id computation is checked against `git hash-object` (STOP-IF condition 1).
VERIFY_SAMPLE_N = 3

WRITER = "governance/evidence/git_duplex_content_census_20261109.py"
JSON_PATH = ROOT / "governance" / "evidence" / "git_duplex_content_census_20261109.json"


def _git(args: Sequence[str], stdin_text: str | None = None) -> str:
    """Run one read-only git command and return stdout. A git fault is loud, never an empty answer."""
    out = subprocess.run(
        ["git", *args],
        cwd=ROOT,
        input=stdin_text,
        capture_output=True,
        text=True,
        check=False,
    )
    if out.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed ({out.returncode}): {out.stderr.strip()}")
    return out.stdout


def _blob_id_stream(chunks: Iterable[bytes], size: int) -> str:
    """The git blob id of a byte stream: sha1 over `blob <size>\\0` followed by exactly `size` bytes.

    The header is git's own loose/blob framing, so the digest is comparable to any id in the object store
    without reading the object back out of git - which is the whole point of computing it locally.
    """
    digest = hashlib.sha1()  # noqa: S324 - git object ids ARE sha1; the algorithm is the interchange format
    digest.update(f"blob {size}\0".encode())
    for chunk in chunks:
        digest.update(chunk)
    return digest.hexdigest()


def git_blob_id_of(path: Path) -> str:
    """The blob id of a file on disk, streamed in CHUNK_BYTES blocks so a large file never loads whole."""
    size = path.stat().st_size
    with path.open("rb") as handle:
        return _blob_id_stream(iter(lambda: handle.read(CHUNK_BYTES), b""), size)


def git_blob_ids() -> set[str]:
    """Every blob id reachable from every ref, in ONE pipeline: rev-list feeds cat-file, nothing else is called.

    The listing this returns is the object store's own content answer, which is the reading a name-based route
    never takes. Only lines whose second field is `blob` contribute ids; commits and trees are skipped.
    """
    objects = _git(["rev-list", "--objects", "--all"])
    #: `rev-list --objects` prints `<oid> <path>` for trees and blobs, but `--batch-check` takes a BARE object
    #: name: fed the whole line it answers `missing` for every blob in the repository and the census would
    #: report "nothing is in git" as a finding (measured the hard way on the first run: 0 of 969). So only the
    #: leading 40-hex token crosses the pipe.
    names = "\n".join(
        tokens[0]
        for line in objects.splitlines()
        if (tokens := line.split()) and len(tokens[0]) == HEX_LEN
    )
    checked = _git(["cat-file", "--batch-check"], stdin_text=names + "\n")
    ids: set[str] = set()
    for line in checked.splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[1] == "blob" and len(parts[0]) == HEX_LEN:
            ids.add(parts[0])
    return ids


def head_blob_ids(subjects: Iterable[str]) -> dict[str, set[str]]:
    """Every HEAD blob id belonging to each subject basename, resolved in ONE batched call.

    `_git_duplex_subject()` names a BASENAME, while `HEAD:<subject>` needs a repo-relative path: asking
    `HEAD:decisions.yaml` for a file that lives at `config/decisions.yaml` answers `missing`, so a literal
    `HEAD:<subject>` would report "not at HEAD" for every pre-image whose subject lives in a subdirectory -
    a zero that means "wrong spec", not "different content" (measured on the first run: 0 of 562). So the
    basename is first resolved against `git ls-files` (the audit's own basename test), and EVERY tracked path
    with that basename contributes, so an ambiguous basename is answered by the union rather than by an
    arbitrary pick. Subjects with no tracked path simply never appear, and the row is reported unmatched.
    """
    wanted = {s for s in subjects if s}
    if not wanted:
        return {}
    paths = [
        line
        for line in _git(["ls-files"]).splitlines()
        if line.strip() and Path(line).name in wanted
    ]
    if not paths:
        return {}
    specs = "\n".join(f"{HEAD_PREFIX}{path}" for path in paths) + "\n"
    checked = _git(["cat-file", "--batch-check"], stdin_text=specs)
    resolved: dict[str, set[str]] = {}
    for path, line in zip(paths, checked.splitlines(), strict=False):
        parts = line.split()
        if len(parts) >= 2 and parts[1] == "blob" and len(parts[0]) == HEX_LEN:
            resolved.setdefault(Path(path).name, set()).add(parts[0])
    return resolved


def declared_route(name: str, classes: Sequence[dict]) -> str:
    """The declared route for a name, applying the SAME first-class/match rule `reclaim_audit.audit()` applies."""
    chosen = classes[0]
    if len(classes) > 1:
        for candidate in classes:
            if candidate.get("match") and candidate["match"] in name:
                chosen = candidate
                break
    return str(chosen["route"])


def keep_count(cfg: dict) -> int:
    """`keep.git_duplex.keep_newest_per_name` as declared, never a literal: the policy owns the number."""
    return int((cfg["keep"].get(ROUTE_ROTATE) or {})["keep_newest_per_name"])


def backup_classes(cfg: dict) -> list[dict]:
    """The declared classes of the `backups` home, or a loud stop: a census without a route has nothing to grade."""
    for home in cfg["homes"]:
        if home["path"] == BACKUP_HOME:
            return list(home["classes"])
    raise RuntimeError(f"{BACKUP_HOME} is not a declared home - the census has no route to grade")


def measure(cfg: dict) -> dict:
    """One row per regular file in `backups/`, each with its own byte-derived blob id and the audit's route."""
    classes = backup_classes(cfg)
    cited = _cited_names(cfg)
    tracked = _tracked_basenames()
    blobs = git_blob_ids()
    home = ROOT / BACKUP_HOME
    files = sorted(
        (p for p in home.iterdir() if p.is_file() and not p.is_symlink()), key=lambda p: p.name
    )
    rows: list[dict] = []
    for path in files:
        name = path.name
        blob = git_blob_id_of(path)
        subject = _git_duplex_subject(name)
        rows.append(
            {
                "name": name,
                "bytes": path.stat().st_size,
                "route": classify(name, declared_route(name, classes), cited, tracked),
                "subject": subject,
                "git_blob_id": blob,
                "content_in_git": blob in blobs,
            }
        )
    heads = head_blob_ids(r["subject"] for r in rows if r["content_in_git"])
    for row in rows:
        if row["content_in_git"]:
            row["matches_head"] = row["git_blob_id"] in heads.get(row["subject"], set())
    return {"rows": rows, "n_files": len(files)}


def group_rows(rows: Sequence[dict], keep_n: int) -> list[dict]:
    """Per original-stem group of ROUTE_ROTATE rows, the surplus the audit's own rotation rule would name.

    The surplus rule is copied in SHAPE from `proposal()` - all but the newest `keep_n` by name descending - so
    the two instruments cannot disagree about which files are in scope; only about what their bytes prove.
    """
    groups: dict[str, list[dict]] = {}
    for row in rows:
        if row["route"] == ROUTE_ROTATE:
            groups.setdefault(row["name"].split(PRE_SEP)[0], []).append(row)
    out: list[dict] = []
    for stem in sorted(groups):
        members = sorted(groups[stem], key=lambda r: r["name"], reverse=True)
        surplus = members[keep_n:]
        out.append(
            {
                "stem": stem,
                "n": len(members),
                "bytes": sum(r["bytes"] for r in members),
                "keep_n": keep_n,
                "surplus_names": [r["name"] for r in surplus],
                "surplus_bytes": sum(r["bytes"] for r in surplus),
                "surplus_content_in_git": sum(1 for r in surplus if r["content_in_git"]),
                "surplus_not_in_git": sum(1 for r in surplus if not r["content_in_git"]),
            }
        )
    return out


def totals_of(rows: Sequence[dict]) -> dict:
    """The counts a reader needs before any sentence about the route: population, route, and content verdict."""
    rotate = [r for r in rows if r["route"] == ROUTE_ROTATE]
    return {
        "files": len(rows),
        "bytes": sum(r["bytes"] for r in rows),
        "rotate_rows": len(rotate),
        "rotate_bytes": sum(r["bytes"] for r in rotate),
        "content_in_git": sum(1 for r in rows if r["content_in_git"]),
        "content_not_in_git": sum(1 for r in rows if not r["content_in_git"]),
        "matches_head": sum(1 for r in rows if r.get("matches_head")),
    }


def verify_against_git(files: Sequence[Path]) -> list[str]:
    """STOP-IF guard: the local blob id must equal `git hash-object` for a sample, or the census is wrong."""
    faults: list[str] = []
    for path in files[:VERIFY_SAMPLE_N]:
        try:
            local = git_blob_id_of(path)
            remote = _git(["hash-object", str(path)]).strip()
        except (OSError, RuntimeError) as exc:
            faults.append(f"{path.name}: could not verify ({exc})")
            continue
        if local != remote:
            faults.append(f"{path.name}: local {local} != git {remote}")
    return faults


def census(cfg: dict) -> dict:
    """Assemble the receipt: method, totals, per-stem groups, and every measured row."""
    result = measure(cfg)
    rows = result["rows"]
    keep_n = keep_count(cfg)
    groups = group_rows(rows, keep_n)
    return {
        "schema_version": SCHEMA_VERSION,
        "authority": AUTHORITY,
        "measured": date.today().isoformat(),
        "method": (
            "Every regular file directly under backups/ was hashed LOCALLY as a git blob (sha1 of "
            "`blob <size>\\0` plus the streamed bytes) and classified by scripts/reclaim_audit.classify(), "
            "reusing that module's naming rule, citation surface and tracked-basename test. The blob ids "
            f"reachable in this repository were read in one `git rev-list --objects --all` piped into "
            f"`git cat-file --batch-check`; a row's content_in_git is true only when its own id appears there. "
            f"Rotation surplus follows proposal()'s rule, all but the newest {keep_n} per name, with {keep_n} "
            "read from config/retention.yaml#keep.git_duplex. No hash is taken of a directory and nothing is "
            "written under backups/."
        ),
        "keep_newest_per_name": keep_n,
        "keep_source": "config/retention.yaml#keep.git_duplex.keep_newest_per_name",
        "totals": totals_of(rows),
        "groups": groups,
        "rows": rows,
    }


def render(doc: dict) -> str:
    """A compact table of the ROUTE_ROTATE population plus the four totals; nothing is summarised away."""
    lines = [
        f"{'name':<72}{'bytes':>12}  {'in_git':>6}  {'head':>5}  subject",
        "-" * 120,
    ]
    for row in doc["rows"]:
        if row["route"] != ROUTE_ROTATE:
            continue
        head = "yes" if row.get("matches_head") else "-"
        lines.append(
            f"{row['name'][:72]:<72}{row['bytes']:>12}  "
            f"{'yes' if row['content_in_git'] else 'no':>6}  {head:>5}  {row['subject']}"
        )
    t = doc["totals"]
    lines.append("-" * 120)
    lines.append(
        f"FILES {t['files']}  BYTES {t['bytes']}  ROTATE_ROWS {t['rotate_rows']}  "
        f"ROTATE_BYTES {t['rotate_bytes']}"
    )
    lines.append(
        f"content_in_git {t['content_in_git']}  content_not_in_git {t['content_not_in_git']}  "
        f"matches_head {t['matches_head']}"
    )
    return "\n".join(lines)


def selftest() -> int:
    """Four known-answer controls over synthetic inputs: the empty blob, a no-separator name, small groups, absence."""
    checks: list[tuple[str, bool]] = []

    empty_id = _blob_id_stream([b""], 0)
    checks.append(
        (
            "empty file reproduces e69de29bb2d1d6434b8b29ae775ad8c2e48c5391",
            empty_id == "e69de29bb2d1d6434b8b29ae775ad8c2e48c5391",
        )
    )

    plain = "CONTEXT_INDEX.md"
    checks.append(
        (
            "a name with no .PRE_ has subject '' and is not routed rotate",
            _git_duplex_subject(plain) == ""
            and classify(plain, ROUTE_ROTATE, "", set()) == ROUTE_OWNER,
        )
    )

    small = [
        {
            "name": "config.yaml.PRE_a.yaml",
            "bytes": 10,
            "route": ROUTE_ROTATE,
            "content_in_git": True,
        },
        {
            "name": "config.yaml.PRE_b.yaml",
            "bytes": 20,
            "route": ROUTE_ROTATE,
            "content_in_git": True,
        },
    ]
    small_group = group_rows(small, 2)[0]
    checks.append(
        (
            "a group with n <= keep_n yields zero surplus",
            not small_group["surplus_names"] and small_group["surplus_bytes"] == 0,
        )
    )

    absent = [
        {
            "name": "config.yaml.PRE_c.yaml",
            "bytes": 30,
            "route": ROUTE_ROTATE,
            "content_in_git": True,
        },
        {
            "name": "config.yaml.PRE_b.yaml",
            "bytes": 20,
            "route": ROUTE_ROTATE,
            "content_in_git": True,
        },
        {
            "name": "config.yaml.PRE_a.yaml",
            "bytes": 10,
            "route": ROUTE_ROTATE,
            "content_in_git": False,
        },
    ]
    absent_group = group_rows(absent, 2)[0]
    checks.append(
        (
            "a row whose content is absent from git is reported, never dropped",
            absent_group["surplus_not_in_git"] == 1
            and absent_group["surplus_names"] == ["config.yaml.PRE_a.yaml"],
        )
    )

    for index, (label, ok) in enumerate(checks, start=1):
        print(f"{'PASS' if ok else 'FAIL'} {index}/{len(checks)}  {label}")
    return 0 if all(ok for _label, ok in checks) else 1


def main(argv: Sequence[str] | None = None) -> int:
    """Drive one census run: parse, measure, verify, write the receipt, print. Read-only throughout."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else "")
    parser.add_argument(
        "--selftest", action="store_true", help="run the known-answer controls only"
    )
    parser.add_argument(
        "--json-only", action="store_true", help="write the receipt without printing a table"
    )
    args = parser.parse_args(argv)
    if args.selftest:
        return selftest()

    cfg = _load_cfg()
    home = ROOT / BACKUP_HOME
    if not home.is_dir():
        print(
            f"FATAL: {home} does not exist - there is no pre-image store to census", file=sys.stderr
        )
        return 1
    sample = sorted((p for p in home.iterdir() if p.is_file()), key=lambda p: p.name)
    faults = verify_against_git(sample)
    if faults:
        for fault in faults:
            print(f"STOP: local blob id disagrees with git - {fault}", file=sys.stderr)
        return 1

    doc = census(cfg)
    write_document(
        JSON_PATH,
        json.dumps(doc, indent=2, sort_keys=False) + "\n",
        writer=WRITER,
        owned_keys={OWNED_ANY},
    )  #: crash-safe (C6) through the ONE sanctioned document writer, not path.write_text
    if not args.json_only:
        print(render(doc))
    print(f"receipt: {JSON_PATH.relative_to(ROOT)}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
