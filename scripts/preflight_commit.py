#!/usr/bin/env python3
"""preflight_commit.py — run the COMMIT BOUNDARY's own declared rails, all of them, in one pass (T-421, D-3504).

WHY THIS EXISTS. Every rail at the commit boundary is individually runnable before the commit, and in practice
nobody ran them: the failure mode is not a missing check, it is a check discovered ONE AT A TIME by a refused
commit. MEASURED 2026-11-15, twice inside one turn: a staged set that violated two rails was refused by the
first, the second was found only after the first was fixed, and each discovery cost a full authoring cycle. The
hook is deliberately fail-fast (`|| exit 1` on every line) because a commit must be refused at the first
objection; that is correct for the BOUNDARY and wrong for the AUTHOR, who needs the whole refusal set before
deciding what to change.

WHAT IT RUNS, AND WHY IT CANNOT DISAGREE WITH THE HOOK. The population is not written here. It is READ from
`config/rail_registry.yaml#commit_boundary.must_contain` — the same declaration that `scripts/check_rail_registry.py`
uses to prove the hook still CONTAINS every required line. So this tool and that rail read ONE home for "what the
commit boundary is" (C12/D-2646), and a preflight cannot report green about a rail the hook would run or vice
versa: the commands, their arguments and their exit semantics are the hook's own bytes. The consequence that
matters, and the reason this is a control rather than a promise: **a green preflight followed by a red commit is
impossible unless the world changed between the two runs**, because the second run is the same commands.

WHY IT DOES NOT NAME A SINGLE RAIL. A list of rail names here would be a second population, and the day a rail is
added to the hook the preflight would silently skip it — which is exactly the gap this tool exists to close. The
anti-restatement control fails the selftest if any declared command's script name appears in this module's own
source text.

WHY IT RUNS ALL OF THEM INSTEAD OF STOPPING AT THE FIRST. The hook's fail-fast sequence is the right shape for a
gate and the wrong shape for a preflight: an author who fixes one refusal and re-runs learns the next one at the
cost of another cycle. This runs the DECLARED SET and reports every refusal in one table, so the answer to "what
will refuse this commit" is one command, not a loop.

WHAT IT DOES NOT DO. It does not write, it does not stage, it does not review anything (the deep-tier reviewer
draw is a PRE-STEP the author runs, and its verdict is verified by one of the rails below rather than taken
here), and it never calls the hook — a preflight that shelled the hook would stop at the first refusal again.

Usage:
    python3 scripts/preflight_commit.py            # every declared commit-boundary rail, against the INDEX
    python3 scripts/preflight_commit.py --list     # name the population and exit
    python3 scripts/preflight_commit.py --selftest # offline known-answer controls
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
RAIL_REGISTRY = ROOT / "config" / "rail_registry.yaml"
REGISTRY_KEY = "commit_boundary"
POPULATION_KEY = "must_contain"

#: The interpreter the repository PINS (BUG-1000). The hook prepends it for the same reason, and a preflight that
#: resolved python3 differently from the hook could report green where the hook reddens - so this tool uses the
#: hook's own resolver rather than a second opinion about which interpreter is real.
RESOLVER = ROOT / "scripts" / "resolve_python.sh"


def declared_rails(registry: Path = RAIL_REGISTRY) -> list[str]:
    """The commit boundary's declared rail invocations, in declaration order, or FAIL CLOSED.

    An EMPTY or ABSENT declaration must never read as "nothing to check": a preflight over no rails is green
    about nothing, which is the shape D-2659 names (a store named by its cause) and BUG-1283 names for a
    register read as open+closed only. Refusing is the only honest answer.
    """
    if not registry.exists():
        raise SystemExit(f"FAIL-CLOSED (C16): {registry.relative_to(ROOT).as_posix()} is absent - a preflight "
                         f"over an absent declaration is green about nothing")
    document = yaml.safe_load(registry.read_text(encoding="utf-8")) or {}
    block = document.get(REGISTRY_KEY) or {}
    rails = [str(x).strip() for x in (block.get(POPULATION_KEY) or []) if str(x).strip()]
    if not rails:
        raise SystemExit(f"FAIL-CLOSED (C16): {registry.relative_to(ROOT).as_posix()}#{REGISTRY_KEY}."
                         f"{POPULATION_KEY} names no rail - an empty population cannot be preflighted, and a "
                         f"green line over it would be a claim about nothing")
    return rails


def rail_script(command: str) -> Path | None:
    """The script a declared command runs, resolved against the repository root (None when it names none).

    Used only to answer "will this rail RUN at all": a declared command whose script is missing is refused by
    this tool rather than reported as a pass, because a rail that cannot start is a rail that checks nothing and
    the hook would only discover it at the boundary.
    """
    for token in command.split():
        if token.endswith(".py"):
            return (ROOT / token).resolve()
    return None


def run_rail(command: str) -> tuple[int, str]:
    """Run one declared command from the repository root; return (returncode, last non-empty output line)."""
    interpreter_dir = ""
    if RESOLVER.exists():
        resolved = subprocess.run(["sh", str(RESOLVER), "--dir"], capture_output=True, text=True, cwd=str(ROOT))
        if resolved.returncode == 0:
            interpreter_dir = resolved.stdout.strip()
    env = None
    if interpreter_dir:
        import os  # local: the environment is built only when the pin resolves (C11 keeps imports declared)

        env = dict(os.environ)
        env["PATH"] = interpreter_dir + ":" + env.get("PATH", "")
    completed = subprocess.run(command, shell=True, capture_output=True, text=True, cwd=str(ROOT), env=env)
    output = [line for line in (completed.stdout + completed.stderr).splitlines() if line.strip()]
    return completed.returncode, (output[-1].strip() if output else "")


def preflight(rails: list[str], runner=run_rail) -> tuple[list[tuple[str, int, str]], dict[str, int]]:
    """Run the WHOLE declared set (never fail-fast) and return (rows, counts). One row per declared rail."""
    rows: list[tuple[str, int, str]] = []
    for command in rails:
        script = rail_script(command)
        if script is not None and not script.exists():
            rows.append((command, 127, f"UN-RUNNABLE: {script.relative_to(ROOT).as_posix()} does not exist - a "
                                       f"rail that cannot start checks nothing, and this is refused rather than "
                                       f"reported as a pass"))
            continue
        rc, last = runner(command)
        rows.append((command, rc, last))
    green = sum(1 for _, rc, _ in rows if rc == 0)
    counts = {"declared": len(rails), "executed": len(rows), "green": green, "red": len(rows) - green}
    return rows, counts


def selftest() -> int:
    """Known-answer controls, BOTH directions. Hermetic: no live rail is run, no repository state is read."""
    controls: list[tuple[str, bool]] = []
    tmp = ROOT / "config" / "_preflight_selftest_registry.yaml"
    try:
        tmp.write_text("commit_boundary:\n  must_contain:\n  - python3 scripts/preflight_commit.py\n",
                       encoding="utf-8")
        controls.append(("1 a declared population is READ from the register, not restated here",
                         declared_rails(tmp) == ["python3 scripts/preflight_commit.py"]))
        tmp.write_text("commit_boundary:\n  must_contain: []\n", encoding="utf-8")
        try:
            declared_rails(tmp)
            controls.append(("2 an EMPTY declaration FAILS CLOSED", False))
        except SystemExit:
            controls.append(("2 an EMPTY declaration FAILS CLOSED", True))
        tmp.write_text("commit_boundary:\n  must_contain:\n  - python3 scripts/this_rail_does_not_exist.py\n",
                       encoding="utf-8")
        rows, counts = preflight(declared_rails(tmp))
        controls.append(("3 a declared rail whose script is ABSENT is refused, never skipped",
                         rows[0][1] == 127 and counts["red"] == 1 and "UN-RUNNABLE" in rows[0][2]))
        rails = ["true", "false", "true"]
        rows, counts = preflight(rails)
        controls.append(("4 one RED among greens is still a failure (no fail-fast, no silent green)",
                         counts == {"declared": 3, "executed": 3, "green": 2, "red": 1}))
        controls.append(("5 every declared rail is EXECUTED (executed == declared, not a delta)",
                         counts["executed"] == counts["declared"] == 3))
        rails = ["true", "true"]
        rows, counts = preflight(rails)
        controls.append(("6 an all-green set is green", counts["red"] == 0 and counts["green"] == 2))
    finally:
        tmp.unlink(missing_ok=True)
    source = Path(__file__).resolve().read_text(encoding="utf-8")
    restated = [Path(rail_script(c) or Path("")).name for c in declared_rails()
                if Path(rail_script(c) or Path("")).name and Path(rail_script(c) or Path("")).name in source]
    controls.append((f"7 no declared rail's script name is RESTATED in this module (restated: {restated or 'none'})",
                     not restated))
    failed = 0
    for name, ok in controls:
        print(("  ok  " if ok else "  FAILED  ") + name)
        failed += 0 if ok else 1
    print(f"{len(controls) - failed}/{len(controls)} preflight controls held")
    return 1 if failed else 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Run every declared commit-boundary rail in one pass (T-421).")
    parser.add_argument("--list", action="store_true", help="name the declared population and exit")
    parser.add_argument("--selftest", action="store_true", help="offline known-answer controls")
    args = parser.parse_args()
    if args.selftest:
        return selftest()
    rails = declared_rails()
    if args.list:
        for command in rails:
            print("  " + command)
        print(f"{len(rails)} declared commit-boundary rail(s)")
        return 0
    if shutil.which("git") is None:  # a preflight of an index needs an index; say so rather than guess
        raise SystemExit("FAIL-CLOSED (C16): git is not on PATH - there is no index to preflight")
    rows, counts = preflight(rails)
    for command, rc, last in rows:
        print(f"  {'ok  ' if rc == 0 else 'FAIL'} rc={rc:<4} {command}")
        if rc != 0 and last:
            print(f"       {last[:240]}")
    if counts["red"]:
        print(f"PREFLIGHT FAILED - {counts['red']} of {counts['declared']} declared commit-boundary rail(s) would "
              f"refuse this commit, over {counts['executed']} executed")
        return 1
    print(f"ok preflight: {counts['green']}/{counts['declared']} declared commit-boundary rail(s) green over "
          f"{counts['executed']} executed (the population is the register's, never a delta)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
