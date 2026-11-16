#!/usr/bin/env python3
"""scripts/check_noqa_directives.py - THE TREE MAY NOT CARRY A SUPPRESSION ITS OWN TOOL REJECTS (BUG-1548).

WHY THIS EXISTS (BUG-1548, MEASURED 2026-11-16). Two tracked lines carried
`# noqa: E402  D274h: single status rule` and `# noqa: E402  C6: the ONE atomic writer`. Ruff parses a `noqa`
code list STRICTLY, so the trailing prose made each directive INVALID - and an invalid directive suppresses
NOTHING. Ruff then reported `E402 Module level import not at top of file` on those same two lines: the findings
the suppressions were written to hide had been live the whole time, under a comment every reader treated as a
guard. `python3 -m ruff check --select E402 <the two files>` prints both the `warning: Invalid # noqa directive` line AND the finding it failed to suppress; that pair is this rail's subject, taken from the TOOL.

WHY IT IS NOT A SECOND READER FOR AN EXISTING FACT. The certified lint ceiling
(`config/pipeline_config.yaml#lint_gate`) counts ONE rule family (`certified_select: ['F']`) over ONE scope. Every
other family - E, UP, B, I - has no ceiling, no census and no reader, so an inert suppression's consequence lands
in exactly the class nothing measures (that is why BUG-1548 survived). This rail does not count findings and does
not compete with lint_gate: it reads the tool's own INVALID-DIRECTIVE message, which is a different fact about a
different subject (the COMMENT, not the code), and it needs no grammar of its own - the detector is the tool's.

WHAT IT DELIBERATELY IS NOT. It does not decide which rule families are worth linting (that is lint_gate's
ceiling, and re-cutting it is a decision under D-2644), it does not rewrite a directive, and it does not run when
the tool cannot be resolved: an unreadable subject is rc 2, never a green line over a scan that did not happen
(BUG-457/C16).

EXIT: 0 clean | 1 a tracked line carries a directive ruff rejects (fail closed) | 2 the subject cannot be read.

Usage: python3 scripts/check_noqa_directives.py [--selftest]
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "config" / "pipeline_config.yaml"
EXIT_CLEAN, EXIT_FAULT, EXIT_UNREADABLE = 0, 1, 2

#: The tool's OWN sentence. Parsing it instead of guessing is the whole design: ruff decides what a valid
#: directive is, and this regex only lifts the path and line out of the verdict the tool already reached.
INVALID_RE = re.compile(r"^\s*warning:\s*Invalid\s+`#\s*noqa`\s+directive\s+on\s+(.+?):(\d+):", re.MULTILINE)


def invalid_directives(tool_output: str) -> list[tuple[str, int]]:
    """(path, line) for every directive the tool rejected, in the order it named them."""
    return [(m.group(1).strip(), int(m.group(2))) for m in INVALID_RE.finditer(tool_output)]


def lint_subject(config: dict[str, Any] | None = None) -> tuple[list[str], list[str]]:
    """The DECLARED lint population: (select codes, scope roots), read fail-closed from lint_gate's own cells.

    Reusing the declaration rather than restating it is C12's rule and it is also the honest choice: the day the
    certified scope widens, this rail widens with it and no second cell can drift from the first.
    """
    doc = config if config is not None else (yaml.safe_load(CONFIG.read_text(encoding="utf-8")) or {})
    block = (doc or {}).get("lint_gate")
    if not isinstance(block, dict):
        raise KeyError("config/pipeline_config.yaml#lint_gate is absent - this rail has no declared population")
    select = block.get("certified_select")
    scope = block.get("scope")
    if not isinstance(select, list) or not select:
        raise KeyError("lint_gate.certified_select is absent - refusing to guess a rule family (D-2644)")
    if not isinstance(scope, list) or not scope:
        raise KeyError("lint_gate.scope is absent - refusing to guess a population (C16)")
    return [str(s) for s in select], [str(s) for s in scope]


def scan(select: list[str], scope: list[str]) -> tuple[list[tuple[str, int]], str]:
    """Run the declared linter over the declared population and lift its INVALID-DIRECTIVE verdicts.

    `ruff check` exits 1 whenever it finds any finding (which is normal here - the population is the tree, not a
    clean subset), so its exit code is NOT this rail's subject: the warnings on stderr are, and they are emitted
    whatever the select is. An exit code outside {0, 1} means the tool itself failed, and that is the unreadable
    case: a rail that cannot run must never report clean (C16/BUG-457).
    """
    cmd = [sys.executable, "-m", "ruff", "check", "--output-format=concise", "--no-cache",
           "--select", ",".join(select)] + scope
    proc = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True, check=False)
    combined = (proc.stderr or "") + (proc.stdout or "")
    if proc.returncode not in (0, 1):
        raise RuntimeError("the linter exited " + str(proc.returncode) + ": " + combined.strip()[:400])
    return invalid_directives(combined), combined


def selftest() -> int:
    """Known answers computed by hand, and one LIVE control that must be SEEN to see a real file (BUG-492)."""
    failures = 0

    def check(label: str, got: object, want: object) -> None:
        nonlocal failures
        ok = got == want
        failures += 0 if ok else 1
        print(("ok    " if ok else "FAIL  ") + label + ("" if ok else "   got=" + repr(got) + " want=" + repr(want)))

    sample = ("warning: Invalid `# noqa` directive on pipeline/x.py:12: expected code to consist of uppercase "
              "letters followed by digits only (e.g. `F401`)\n")
    check("a directive with trailing prose is a FAULT", invalid_directives(sample), [("pipeline/x.py", 12)])
    check("a warning about something else is NOT this rail's subject",
          invalid_directives("warning: `# noqa: E402` is unused\n"), [])
    check("two rejected directives are reported in the tool's own order",
          invalid_directives(sample + sample.replace("pipeline/x.py:12", "scripts/y.py:7")),
          [("pipeline/x.py", 12), ("scripts/y.py", 7)])
    check("a clean run has no verdict to lift", invalid_directives(""), [])
    check("the population comes from the DECLARED cells, never from this file",
          lint_subject({"lint_gate": {"certified_select": ["F"], "scope": ["pipeline/"]}}), (["F"], ["pipeline/"]))

    # THE LIVE CONTROL: a real file, a real ruff, and the same code path the rail uses. It is written OUTSIDE the
    # tree so the control can never turn the rail's own subject red.
    with tempfile.TemporaryDirectory() as tmp:
        good = Path(tmp) / "good.py"
        bad = Path(tmp) / "bad.py"
        good.write_text("import os  # noqa: F401  a comment is fine here\n", encoding="utf-8")
        bad.write_text("import os  # noqa: F401  C6: the ONE atomic writer\n", encoding="utf-8")
        found_good = invalid_directives(_ruff_stderr(tmp, good.name) + _ruff_stderr(tmp, bad.name))
        check("LIVE: ruff rejects the prose-carrying directive and accepts the plain one",
              [p for p, _ in found_good], ["bad.py"])

    print(("ok " if not failures else "FAILED ") + "check_noqa_directives --selftest: "
          + str(6 - failures) + "/6 known-answer control(s) fire")
    return EXIT_CLEAN if not failures else EXIT_FAULT


def _ruff_stderr(cwd: str, name: str) -> str:
    """One file through the same tool the rail trusts, returning its stderr (warnings live there)."""
    proc = subprocess.run([sys.executable, "-m", "ruff", "check", "--output-format=concise", name],
                          cwd=cwd, capture_output=True, text=True, check=False)
    return proc.stderr or ""


def main() -> int:
    """Read the declared population, lift the tool's rejections, and refuse if there are any."""
    ap = argparse.ArgumentParser(description="Refuse a # noqa directive that the linter itself rejects.")
    ap.add_argument("--selftest", action="store_true", help="drive the verdict reader with known answers and exit")
    args = ap.parse_args()
    if args.selftest:
        return selftest()
    try:
        select, scope = lint_subject()
    except (KeyError, OSError) as exc:
        print("CANNOT READ: check_noqa_directives: " + str(exc) + " - an unreadable subject is not a clean one (C16)")
        return EXIT_UNREADABLE
    try:
        faults, raw = scan(select, scope)
    except RuntimeError as exc:
        print("CANNOT RUN: check_noqa_directives: " + str(exc) + " - a rail that cannot run must never report "
              "clean (C16/BUG-457)")
        return EXIT_UNREADABLE
    if faults:
        print("FAIL check_noqa_directives: " + str(len(faults)) + " tracked line(s) carry a suppression the "
              "linter REJECTS, so it suppresses NOTHING (BUG-1548) - the finding it was written to hide is live:")
        for path, line in faults:
            print("  - " + path + ":" + str(line) + "   put a SECOND '#' after the code list "
                  "(`# noqa: E402  # why`) or delete the directive and fix the finding")
        return EXIT_FAULT
    print("ok check_noqa_directives: 0 inert suppression(s) over select=" + ",".join(select)
          + " scope=" + ",".join(scope) + " - every `# noqa` the tree carries is one the linter accepts")
    return EXIT_CLEAN


if __name__ == "__main__":
    raise SystemExit(main())
