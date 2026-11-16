#!/usr/bin/env python3
"""check_file_modes.py — THE DISK MODE IS NOT IN THE INDEX, AND NOTHING ELSE IN THIS REPO READS IT (BUG-1540).

WHY IT EXISTS. `tempfile.mkstemp` creates files 0600, and a module that `os.replace`s such a temp file onto an artifact
moves the TEMP file's mode onto the artifact. BUG-1540 (fixed 2026-11-16) found this in `scripts/lib/write_guard.py`
after MEASURED 932 of 3041 tracked files had been narrowed to `-rw-------` on disk while git said `100644`, and
`pipeline/omlx_engine_guard.sh` lost `100755 -> 100644` — a boot script launchd runs. git records ONE permission bit, so
a narrowing is invisible to `git status`, `git diff`, the commit boundary and every rail that reads staged bytes:
`git ls-files -s` still says `100644` while the file on disk is owner-only, and the artifact a launchd job, a
subprocess or another account actually executes is the DISK one. write_guard is now fixed (5 mkstemp sites inherit the
destination's mode), but a census found 145 modules that temp-then-replace, of which only 8 go through write_guard —
137 modules / ~150 sites create a 0600 temp themselves. This census is the ONLY instrument that can see them. Its
baseline is 0 (the backlog was repaired the same day), so a later non-zero reading names the MODULE, not the CLASS.

WHAT IS COMPARED, AND AGAINST WHAT. `git ls-files -s -z` is the population and the expectation — the index is the
declaration of what each tracked path IS, and the repository already treats it as authoritative. The expected mode on
disk is NOT derived from the index's one bit, because git has no way to say "0644 vs 0640" and this rail must not
invent the difference: both cells are DECLARED in `config/artifact_ownership.yaml#write_policy.tracked_mode` (C12) and
read here with `yaml.safe_load`. A rail whose expectation defaulted would be green over a tree it never asked about,
so an absent file or cell, or a cell that is not a quoted octal string, is exit 2 (C16) — note `0644` unquoted is the
int 420 under YAML 1.1 and `int(str(420), 8) == 272`, a wrong mode, which is why the quoting rule is enforced here.

A MISSING PATH IS NOT THIS RAIL'S SUBJECT. A tracked path absent from disk is a different defect with a different
rail (`scripts/check_repo_integrity.py`), and reporting it here would make two rails red for one cause — the fastest
way to teach a reader to ignore both. Symlinks (120000) and gitlinks (160000) carry no on-disk permission bit that
this comparison can speak about, so they are counted and skipped, never silently dropped.

Exit: 0 every tracked file agrees with its declared mode | 1 faults found | 2 the declaration cannot be read.
Usage: python3 scripts/check_file_modes.py [--check] [--config P] [--selftest]
"""

from __future__ import annotations

import argparse
import contextlib
import io
import pathlib
import re
import stat
import subprocess
import sys
import tempfile

import yaml

ROOT = pathlib.Path(__file__).resolve().parents[1]
DECLARATION = ROOT / "config" / "artifact_ownership.yaml"

#: The two cells, as dotted key paths inside the declaration. Declared here so the reader and the YAML cannot drift:
#: a renamed key is a KeyError-shaped refusal, never a silent fallback to a remembered default.
EXECUTABLE_CELL = "write_policy.tracked_mode.executable"
REGULAR_CELL = "write_policy.tracked_mode.regular"

#: The index modes this rail judges, mapped to the cell that declares their on-disk mode. MEASURED 2026-11-16:
#: `git ls-files -s -z | cut -f1` on this repo is exactly {100644: 3010, 100755: 31} — no other mode occurs.
JUDGED_MODES = {"100755": EXECUTABLE_CELL, "100644": REGULAR_CELL}

#: Modes that are tracked but carry no comparable permission bit. A 120000 entry is a blob holding a target path and a
#: 160000 entry is a commit in another repository; neither has a file on disk whose mode is the artifact's mode.
SKIPPED_MODES = {"120000": "symlink", "160000": "gitlink"}

#: A mode cell must be a QUOTED octal string. `'0755'` is the declaration; `0755` parses to the int 493 under YAML 1.2
#: and to 493 as well in 1.1 here, and `int(str(493), 8)` is not a mode at all — so the shape is checked, not coerced.
OCTAL_MODE = re.compile(r"^0[0-7]{2,4}$")

#: The POSIX permission field is 12 bits (setuid/setgid/sticky included). A wider value is not a file mode.
MAX_MODE = 0o7777

#: index mode -> verdict word. Named so the three labels the task contract fixes have ONE home.
LABEL_NARROWER = "NARROWER (owner-only: the BUG-1540 signature)"
LABEL_LOST_EXEC = "LOST THE EXEC BIT"
LABEL_WIDER = "WIDER"

#: The bits whose loss makes a mode "owner-only". A narrowing is precisely this loss, which is why it is a predicate
#: and not the string "0600": a 0640 file has also lost other-read and is the same defect one umask-step milder.
GROUP_OTHER_READ = stat.S_IRGRP | stat.S_IROTH

EXIT_OK = 0
EXIT_FAULTS = 1
EXIT_DECLARATION = 2


class DeclarationUnreadable(Exception):
    """The declaration cannot be read, or a cell is not a quoted octal mode. Carried to exit 2 (C16).

    A class rather than a bare `SystemExit` so `main` owns the exit code: a refusal that happens to be a raised
    exception and a refusal that happens to be a return value must read identically to the caller of this script.
    """


def dotted(node: object, spec: str) -> object:
    """Resolve an `a.b.c` key path inside a parsed declaration; None when any step is missing (never a guess)."""
    for part in spec.split("."):
        if not isinstance(node, dict) or part not in node:
            return None
        node = node[part]
    return node


def parse_mode_cell(value: object, spec: str) -> int:
    """One mode cell as an int, or DeclarationUnreadable naming the cell.

    The three refusals are separate sentences because a reader fixes a different thing for each: the cell is absent,
    the cell is not a string (unquoted YAML collapsed it to an int), or the string is not an octal mode.
    """
    if value is None:
        raise DeclarationUnreadable(spec + " is ABSENT from the declaration — a mode nobody declared is an accident of mkstemp, and that accident is BUG-1540")
    if not isinstance(value, str):
        raise DeclarationUnreadable(
            spec + " is not a quoted string (" + repr(value) + ") — unquoted octal in YAML is an int, and int(str(x), 8) is a different mode entirely; quote it ('0755')"
        )
    if not OCTAL_MODE.match(value):
        raise DeclarationUnreadable(spec + " is not an octal mode string (" + repr(value) + ") — expected a quoted '0755'-shaped value")
    mode = int(value, 8)
    if mode > MAX_MODE:
        raise DeclarationUnreadable(spec + " = " + value + " exceeds the POSIX permission field (0" + format(MAX_MODE, "o") + ")")
    return mode


def declared_modes(path: pathlib.Path) -> dict:
    """index mode -> the on-disk mode the declaration expects for it. Every failure arm raises DeclarationUnreadable.

    Read with `yaml.safe_load` HERE rather than through `scripts.lib.write_guard.write_policy()`: that reader exists to
    govern a WRITE and refuses keys it does not know, so importing it would either narrow this rail's subject or force
    an edit to the guard to serve a READER — and a guard edited to please its auditor is a guard nobody can trust.
    """
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise DeclarationUnreadable(str(path) + " is unreadable (" + str(exc) + ") — the expected modes have no declaration") from exc
    except UnicodeDecodeError as exc:
        raise DeclarationUnreadable(str(path) + " is not UTF-8 (" + str(exc) + ")") from exc
    except yaml.YAMLError as exc:
        raise DeclarationUnreadable(str(path) + " does not parse as YAML (" + str(exc) + ")") from exc
    if not isinstance(data, dict):
        raise DeclarationUnreadable(str(path) + " is not a mapping — there is no write_policy to read")
    block = dotted(data, "write_policy.tracked_mode")
    if not isinstance(block, dict):
        raise DeclarationUnreadable(str(path) + "#write_policy.tracked_mode is ABSENT or not a mapping — this rail has no expectation and may not report a verdict")
    return {mode: parse_mode_cell(dotted(data, cell), cell) for mode, cell in JUDGED_MODES.items()}


def index_entries(root: pathlib.Path) -> tuple:
    """(list of (index mode, path), dict of skip counts) from `git ls-files -s -z` run in `root`.

    FAIL-CLOSED (D-3520 clause 1, BUG-1509): `git ls-files` failing must not read as "no tracked files, so nothing is
    wrong". An empty enumeration makes any verdict vacuous, and a vacuous green is the exact failure mode this family
    of rails was built to stop — so both the OSError arm and the rc arm refuse with the reason named.
    """
    try:
        out = subprocess.run(
            ["git", "ls-files", "-s", "-z"], cwd=str(root), capture_output=True, check=False
        )
    except OSError as exc:
        raise DeclarationUnreadable(
            "git could not be run in " + str(root) + " (" + str(exc) + ") — the tracked population is UNREADABLE, "
            "and an unreadable population is not a clean one (D-3520)"
        ) from exc
    if out.returncode != 0:
        raise DeclarationUnreadable(
            "git ls-files failed in " + str(root) + " (rc=" + str(out.returncode) + ": " + out.stderr.decode("utf-8", "replace").strip()[:160] + ") — this rail has no subject and may not report a verdict"
        )
    entries: list = []
    skipped = {reason: 0 for reason in SKIPPED_MODES.values()}
    skipped["missing on disk"] = 0
    skipped["unjudgeable index mode"] = 0
    # -z means records are NUL-terminated, so a path containing a newline or a quote cannot split a record. The record
    # shape is `<mode> <object> <stage>\t<path>`; the path is taken as everything after the FIRST tab, because a path
    # may itself contain a tab and the metadata prefix may not.
    for record in out.stdout.split(b"\0"):
        if not record:
            continue
        meta, tab, raw_path = record.partition(b"\t")
        if not tab:
            raise DeclarationUnreadable("git ls-files -s -z emitted a record with no tab (" + repr(record[:80]) + ") — the index could not be parsed, so no verdict is available")
        fields = meta.split()
        if len(fields) != 3:
            raise DeclarationUnreadable("git ls-files -s -z emitted " + str(len(fields)) + " metadata field(s), expected 3 (" + repr(record[:80]) + ")")
        index_mode = fields[0].decode("ascii", "replace")
        rel = pathlib.PurePosixPath(raw_path.decode("utf-8", "surrogateescape"))
        if index_mode in SKIPPED_MODES:
            skipped[SKIPPED_MODES[index_mode]] += 1
            continue
        if index_mode not in JUDGED_MODES:
            skipped["unjudgeable index mode"] += 1
            continue
        if not (root / pathlib.Path(*rel.parts)).exists():
            skipped["missing on disk"] += 1
            continue
        entries.append((index_mode, rel.as_posix()))
    return entries, skipped


def verdict(index_mode: str, disk_mode: int, expected: int) -> str:
    """WHICH WAY the disk mode disagrees with the declaration, in words. Pure, so the selftest can drive every arm.

    Executability is asked FIRST and separately: a 100755 artifact narrowed to 0644 has lost the exec bit, and the
    launchd/subprocess consequence of that is different from a file merely being unreadable by another account. The
    narrowing test is a bit predicate rather than equality with 0600 so that 0640 and 0604 — the same defect one
    umask step milder — are named for what they did.
    """
    if index_mode == "100755" and not disk_mode & stat.S_IXUSR:
        return LABEL_LOST_EXEC
    if expected & GROUP_OTHER_READ and not disk_mode & GROUP_OTHER_READ:
        return LABEL_NARROWER
    return LABEL_WIDER


def census(root: pathlib.Path, expected: dict) -> dict:
    """Read every judged tracked path's mode off disk and compare it with the declared expectation.

    `stat.S_IMODE` is used so the comparison sees permission bits (plus setuid/setgid/sticky) and not the file-type
    bits, and `os.stat` is not used directly: `Path.stat` follows the same POSIX/Windows-safe rule via pathlib (C26).
    A stat failure is NOT swallowed — a path that exists but cannot be stat'd is a fault whose text says so, because
    an unreadable mode is still a mode this repository cannot vouch for (C16).
    """
    entries, skipped = index_entries(root)
    faults: list = []
    counts = {"executable": 0, "regular": 0}
    for index_mode, rel in entries:
        counts["executable" if index_mode == "100755" else "regular"] += 1
        want = expected[index_mode]
        try:
            disk_mode = stat.S_IMODE((root / rel).stat().st_mode)
        except OSError as exc:
            faults.append(rel + "  disk UNREADABLE (" + str(exc) + ")  declared " + oct(want))
            continue
        if disk_mode != want:
            faults.append(
                rel + "  disk " + oct(disk_mode) + "  declared " + oct(want) + "  " + verdict(index_mode, disk_mode, want)
            )
    return {
        "faults": faults,
        "skipped": skipped,
        "examined": len(entries),
        "executable": counts["executable"],
        "regular": counts["regular"],
    }


def check(declaration_path: pathlib.Path = DECLARATION, root: pathlib.Path = ROOT) -> int:
    """The live reading: read the declaration, then the disk, then print the census line and the verdict."""
    try:
        expected = declared_modes(declaration_path)
    except DeclarationUnreadable as exc:
        print("FAIL-CLOSED (C16): " + str(exc), file=sys.stderr)
        return EXIT_DECLARATION
    try:
        report = census(root, expected)
    except DeclarationUnreadable as exc:
        print("FAIL-CLOSED (C16): " + str(exc), file=sys.stderr)
        return EXIT_DECLARATION
    skipped = ", ".join(str(count) + " " + reason for reason, count in sorted(report["skipped"].items()) if count)
    print(
        "file modes: " + str(report["examined"]) + " tracked path(s) judged against "
        + str(declaration_path) + "#write_policy.tracked_mode; skipped: " + (skipped or "none")
    )
    if report["faults"]:
        print("FAIL file modes (BUG-1540): " + str(len(report["faults"])) + " tracked file(s) disagree with the declared mode:")
        for fault in report["faults"]:
            print("  - " + fault)
    print(
        "check_file_modes: " + str(len(report["faults"])) + " fault(s) over " + str(report["examined"])
        + " tracked file(s) (executable " + str(report["executable"]) + ", regular " + str(report["regular"]) + ")"
    )
    return EXIT_FAULTS if report["faults"] else EXIT_OK


def _git(root: pathlib.Path, *args: str) -> None:
    """Run one fixture git command, refusing loudly on a non-zero rc.

    The fixture must fail LOUDLY and not silently: a selftest whose `git init` never happened would then "pass" a
    clean arm over zero tracked files, which is the vacuous green this whole family of rails is about (BUG-1509).
    """
    out = subprocess.run(["git", *args], cwd=str(root), capture_output=True, check=False)
    if out.returncode != 0:
        raise RuntimeError("fixture git " + " ".join(args) + " failed (rc=" + str(out.returncode) + "): " + out.stderr.decode("utf-8", "replace").strip()[:200])


def _fixture_declaration(root: pathlib.Path, executable: str = "0755", regular: str = "0644") -> pathlib.Path:
    """Write a minimal declaration shaped like the real one, so the fixture never depends on the real repo's index."""
    path = root / "config" / "artifact_ownership.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "write_policy:\n  tracked_mode:\n    executable: '" + executable + "'\n    regular: '" + regular + "'\n",
        encoding="utf-8",
    )
    return path


def selftest() -> int:
    """Known-answer controls over a git repo BUILT HERE, in every direction (BUG-492: a rail never seen to refuse is a
    comment, and a rail that refuses the honest arm is BUG-540's loud rail nobody can satisfy).

    Nothing in this function reads the real repository: `census` and `declared_modes` take their root and declaration
    as arguments, which is the reason those two signatures are parameterised.
    """
    results: list = []

    def one(label: str, ok: bool, got: object) -> None:
        results.append(bool(ok))
        print(("  PASS  " if ok else "  FAIL  ") + label + "  (" + str(got) + ")")

    with tempfile.TemporaryDirectory(prefix="check_file_modes_") as tmp:
        fixture = pathlib.Path(tmp)
        _git(fixture, "init", "-q")
        plain = fixture / "plain.txt"
        boot = fixture / "boot.sh"
        plain.write_text("regular tracked file\n", encoding="utf-8")
        boot.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        plain.chmod(0o644)
        boot.chmod(0o755)
        _git(fixture, "add", "-A")
        # The identity flags are per-invocation so the fixture never reads or writes a global git config.
        _git(fixture, "-c", "user.name=check_file_modes", "-c", "user.email=check_file_modes@localhost",
             "-c", "commit.gpgsign=false", "commit", "-q", "-m", "fixture")

        decl = _fixture_declaration(fixture)

        clean = census(fixture, declared_modes(decl))
        one("a CLEAN fixture reads 0 faults", clean["faults"] == [], clean["faults"])
        one("the fixture population is one executable and one regular", (clean["executable"], clean["regular"]) == (1, 1),
            (clean["executable"], clean["regular"]))

        plain.chmod(0o600)
        narrowed = census(fixture, declared_modes(decl))
        one("a 0600 regular file is ONE fault", len(narrowed["faults"]) == 1, len(narrowed["faults"]))
        one("the narrowing fault NAMES the file and the BUG-1540 signature",
            bool(narrowed["faults"]) and "plain.txt" in narrowed["faults"][0] and LABEL_NARROWER in narrowed["faults"][0],
            narrowed["faults"])
        plain.chmod(0o644)

        boot.chmod(0o644)
        lost = census(fixture, declared_modes(decl))
        one("a 100755 file chmod'd to 0644 is ONE fault", len(lost["faults"]) == 1, len(lost["faults"]))
        one("the lost-exec fault NAMES the file and the exec bit",
            bool(lost["faults"]) and "boot.sh" in lost["faults"][0] and LABEL_LOST_EXEC in lost["faults"][0],
            lost["faults"])
        boot.chmod(0o755)

        plain.chmod(0o664)
        wider = census(fixture, declared_modes(decl))
        one("a 0664 regular file is WIDER, not NARROWER (the labels are not one bucket)",
            len(wider["faults"]) == 1 and LABEL_WIDER in wider["faults"][0], wider["faults"])
        plain.chmod(0o644)

        absent = fixture / "config" / "absent.yaml"
        try:
            declared_modes(absent)
            code = None
        except DeclarationUnreadable:
            code = EXIT_DECLARATION
        one("an ABSENT declaration refuses (exit 2), it does not default", code == EXIT_DECLARATION, code)
        # The refusal is captured rather than echoed: a selftest that prints its own FAIL-CLOSED line to stderr reads
        # like the selftest failed, and the reader then has to check the exit code to learn otherwise.
        captured_out, captured_err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(captured_out), contextlib.redirect_stderr(captured_err):
            absent_rc = check(absent, fixture)
        one("--check with an absent declaration returns 2 AND says why",
            absent_rc == EXIT_DECLARATION and "FAIL-CLOSED (C16)" in captured_err.getvalue(),
            (absent_rc, captured_err.getvalue().strip()[:60]))

        #: THE OUTPUT CONTRACT ITSELF is a control: the closing line's shape is what the ladder and a reader parse, so a
        #: format change is a red selftest rather than a silently unparseable census.
        plain.chmod(0o600)
        with contextlib.redirect_stdout(io.StringIO()) as verdict_out:
            fault_rc = check(decl, fixture)
        plain.chmod(0o644)
        closing = verdict_out.getvalue().strip().splitlines()[-1]
        one("a fault returns exit 1 and the closing line has the census shape",
            fault_rc == EXIT_FAULTS and closing == "check_file_modes: 1 fault(s) over 2 tracked file(s) (executable 1, regular 1)",
            (fault_rc, closing))

        unquoted = fixture / "config" / "unquoted.yaml"
        unquoted.write_text(
            "write_policy:\n  tracked_mode:\n    executable: '0755'\n    regular: 0644\n", encoding="utf-8"
        )
        try:
            declared_modes(unquoted)
            code = None
        except DeclarationUnreadable:
            code = EXIT_DECLARATION
        one("an UNQUOTED octal cell refuses (0644 unquoted is the int 420, not a mode)", code == EXIT_DECLARATION, code)

        missing_cell = fixture / "config" / "missing_cell.yaml"
        missing_cell.write_text("write_policy:\n  tracked_mode:\n    regular: '0644'\n", encoding="utf-8")
        try:
            declared_modes(missing_cell)
            code = None
        except DeclarationUnreadable:
            code = EXIT_DECLARATION
        one("a MISSING cell refuses (exit 2), it does not fall back to a remembered 0755", code == EXIT_DECLARATION, code)

        #: THE LIVE ARM'S OWN READING, re-derived: the census must examine exactly the population `git ls-files` reports
        #: minus the documented skips, so a filter that silently matched nothing cannot pass as a clean tree.
        entries, skipped = index_entries(fixture)
        one("the population is every tracked path minus the documented skips",
            len(entries) + sum(skipped.values()) == 2, (len(entries), skipped))

    print("  controls " + str(sum(results)) + "/" + str(len(results)) + " held")
    return EXIT_OK if all(results) else EXIT_FAULTS


def main(argv: list | None = None) -> int:
    parser = argparse.ArgumentParser(description="Every tracked file's disk mode must equal its declared mode (BUG-1540).")
    parser.add_argument("--check", action="store_true", help="read the live tree (the default)")
    parser.add_argument("--selftest", action="store_true", help="offline known-answer controls in a fixture repo")
    parser.add_argument("--config", default=str(DECLARATION), help="the declaration carrying write_policy.tracked_mode")
    args = parser.parse_args(argv)
    if args.selftest:
        return selftest()
    return check(pathlib.Path(args.config))


if __name__ == "__main__":
    sys.exit(main())
