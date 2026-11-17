#!/usr/bin/env python3
"""scripts/check_no_secrets.py — fail loudly when a TRACKED file carries a credential-shaped string (BUG-1565).

WHY THIS EXISTS. Every defect in this repository can be repaired by a later commit except ONE: a credential
committed to a tracked file is in the history forever, and a history rewrite is the only remedy — the one operation
this repo's own governed loop has no procedure for. MEASURED 2026-11-17, after an owner supplied a `brev` key in a
chat: a sweep of every tracked file and of `git log --all -S<key>` found NO credential in the tree or the history
(the 36 pattern hits were 19-character backup identifiers such as `bak-2026…`). That is a clean result, and it was
obtained by hand, by accident, while answering a different question. Nothing in the ladder asks it on every commit.

WHAT IT CHECKS — SHAPE, NEVER VALUE. Every pattern below is a PROVIDER-SHAPED PREFIX with a length floor high
enough that ordinary text cannot satisfy it. The floors matter and are not decoration: MEASURED, `bak-2026…`
identifiers in this repo are 19 characters while a Brev key is ~30, so `bak-[A-Za-z0-9]{24,}` separates them
without an allowlist. There is deliberately NO exemption list in v1: a suppression grammar that nobody has yet
needed is a second thing to get wrong (compare BUG-1548's rejected `# noqa` with trailing prose, which suppressed
nothing while every reader treated it as a guard). If a false positive ever appears, the fix is a better pattern.

IT NEVER PRINTS THE SECRET. A finding is reported as `path:line  <class>  <first 4 chars>…(len)`. A tail is not
printed even though a tail is often more identifiable than a prefix: a rail that leaks the thing it guards into a
log is the defect it is looking for, one layer down.

SCOPE: `git ls-files` — the TRACKED set, which is the set a commit can carry. Untracked scratch files are
`temp/`'s jurisdiction (BUG-1545) and are not a history risk. Binary files and files over MAX_BYTES are skipped
loudly by count, never silently.

Exit: 0 clean | 1 at least one credential-shaped string in a tracked file | 2 could not scan.
Usage: python3 scripts/check_no_secrets.py [--selftest] [--quiet]
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MAX_BYTES = 1_000_000
MASK_KEEP = 4

#: (class name, pattern, length floor already inside the pattern). Ordered most-specific first.
PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("nvidia-api-catalog", re.compile(r"nvapi-[A-Za-z0-9_-]{20,}")),
    ("nvidia-brev", re.compile(r"bak-[A-Za-z0-9]{24,}")),
    ("groq", re.compile(r"gsk_[A-Za-z0-9]{40,}")),
    ("anthropic", re.compile(r"sk-ant-[A-Za-z0-9_-]{20,}")),
    ("openai-style", re.compile(r"sk-[A-Za-z0-9]{40,}")),
    ("aws-access-key", re.compile(r"AKIA[0-9A-Z]{16}")),
    ("github-token", re.compile(r"gh[pousr]_[A-Za-z0-9]{30,}")),
    ("slack-token", re.compile(r"xox[baprs]-[A-Za-z0-9-]{10,}")),
    ("private-key-block", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
)


def mask(token: str) -> str:
    """Return a reportable form of a matched credential: a short prefix and its length, never a tail."""
    return token[:MASK_KEEP] + "…(" + str(len(token)) + ")"


def scan_text(text: str) -> list[tuple[int, str, str]]:
    """Return (1-based line, class, masked token) for every credential-shaped match in one file's text.

    Args:
        text: the file's text.

    Returns:
        One tuple per match, in line order.
    """
    findings: list[tuple[int, str, str]] = []
    for number, line in enumerate(text.splitlines(), start=1):
        for name, pattern in PATTERNS:
            for match in pattern.finditer(line):
                findings.append((number, name, mask(match.group(0))))
    return findings


def tracked_files() -> list[Path]:
    """Return every tracked file, as absolute paths, via git's own index (the set a commit can carry)."""
    out = subprocess.run(["git", "ls-files", "-z"], cwd=str(ROOT), capture_output=True, text=True, check=False)
    if out.returncode != 0:
        raise OSError("git ls-files failed: " + out.stderr.strip()[:160])
    return [ROOT / name for name in out.stdout.split("\0") if name]


def scan_repo() -> tuple[list[str], int, int]:
    """Scan every tracked file.

    Returns:
        (fault strings, files scanned, files skipped as binary or oversized).
    """
    faults: list[str] = []
    scanned = skipped = 0
    for path in tracked_files():
        try:
            raw = path.read_bytes()
        except OSError as exc:
            faults.append(str(path.relative_to(ROOT)) + ": UNREADABLE (" + str(exc)[:80] + ")")
            continue
        if len(raw) > MAX_BYTES or b"\0" in raw[:8192]:
            skipped += 1
            continue
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            skipped += 1
            continue
        scanned += 1
        rel = str(path.relative_to(ROOT))
        for number, name, masked in scan_text(text):
            faults.append(rel + ":" + str(number) + "  " + name + "  " + masked)
    return faults, scanned, skipped


def _selftest() -> int:
    """Known-answer controls: the detector must be SEEN to fire AND to stay quiet (BUG-492).

    The look-alike strings are ASSEMBLED at runtime rather than written literally, so this file does not itself
    contain a credential-shaped string — a rail that trips itself is a rail nobody can run.

    Returns:
        0 when every control behaves, 1 otherwise.
    """
    checks: list[tuple[str, bool]] = []
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        fake_nvapi = "nvapi-" + "Q7xT" * 18
        fake_groq = "gsk_" + "aB3d" * 15
        fake_brev = "bak-" + "Z9y2" * 9
        backup_id = "bak-20261117T094512"          #: 19 chars - the shape this repo really carries
        #: BUG-1565's own second reading caught this line: the PEM was the ONE literal in the file that its own
        #: pattern matches, so the rail reported itself - the exact contradiction of the sentence above it. The
        #: three dashes are therefore split too, and the pattern that finds it is unchanged.
        pem = "-----" + "BEGIN OPENSSH PRIVATE KEY" + "-----"
        cases = {
            "a provider-shaped key IS reported": (fake_nvapi + "\n", True),
            "a GROQ-shaped key IS reported": (fake_groq + "\n", True),
            "a BREV-shaped key IS reported": (fake_brev + "\n", True),
            "a private-key block IS reported": (pem + "\n", True),
            "a 19-char BACKUP id is NOT reported (the inversion)": (backup_id + "\n", False),
            "ordinary prose with a hyphen is NOT reported": ("see bak-note and sk-thought\n", False),
        }
        for label, (body, want) in cases.items():
            path = root / "case.txt"
            path.write_text(body, encoding="utf-8")
            got = bool(scan_text(path.read_text(encoding="utf-8")))
            checks.append((label, got == want))
        checks.append(("the mask never carries the tail of a key", "Q7xT" not in mask(fake_nvapi)))

    for label, ok in checks:
        print(("  ok    " if ok else "  FAIL  ") + label)
    misbehaved = [label for label, ok in checks if not ok]
    if misbehaved:
        print("FAIL no-secrets selftest: " + str(len(misbehaved)) + " control(s) misbehaved")
        return 1
    print("✅ no-secrets selftest: " + str(len(checks)) + " controls behaved (fires on credentials, quiet on look-alikes).")
    return 0


def main(argv: list[str] | None = None) -> int:
    """Scan the tracked set and return the tri-state exit code."""
    parser = argparse.ArgumentParser(description="Fail on credential-shaped strings in tracked files (BUG-1565).")
    parser.add_argument("--selftest", action="store_true", help="known-answer controls (BUG-492)")
    parser.add_argument("--quiet", action="store_true", help="print only the verdict line")
    args = parser.parse_args(argv)

    if args.selftest:
        return _selftest()

    try:
        faults, scanned, skipped = scan_repo()
    except OSError as exc:
        print("FAIL no-secrets: could not scan (" + str(exc) + ") — refusing to pass vacuously (C16).")
        return 2

    if faults:
        for fault in faults:
            print("  ❌ " + fault)
        print("\nFAIL no-secrets: " + str(len(faults)) + " credential-shaped string(s) in TRACKED files.")
        print("A credential in a tracked file is in the history FOREVER: revoke it at the provider FIRST, then")
        print("replace it with a variable read from the carrier (~/.zshrc) — never a rotating literal in the tree.")
        return 1
    if not args.quiet:
        print("✅ no-secrets: " + str(scanned) + " tracked file(s) scanned, " + str(skipped)
              + " skipped as binary/oversized — no credential-shaped string can enter the history this way.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
