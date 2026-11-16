#!/usr/bin/env python3
"""gov_close.py - run the governed act in the ORDER config/gov_close.yaml declares.

WHY THIS EXISTS (T-465). Closing one act is a fixed sequence of six commands, and that sequence used to
live in exactly one place: the habit of whoever was driving. MEASURED 2026-11-16 over this session's own
acts: ~6 serial invocations out of ~15-25 per act, i.e. 25-30% of every act's tool calls. The ORDER is
what protects several invariants, not the commands taken alone: `gov_sync` must run AFTER `bug_status`
(it re-derives the faces from what that step wrote), `git add -A` must run AFTER `gov_sync` (or the
rewritten faces are not staged and the commit publishes stale registers), and `backup_guardian` must run
BEFORE the add (so the snapshot is of what the act produced, not of what it published). A habit cannot be
reviewed, cannot be diffed and cannot refuse; a declaration can be all three.

WHAT IT IS NOT. A SEQUENCER, not an abstraction. It runs each declared command with the caller's
environment, streams every step's full stdout and stderr unmodified, and refuses at the first non-zero
exit, naming the step. It summarizes nothing, it retries nothing, and it never composes a commit message -
`{message}` is a path the caller wrote. The sequence is NOT in this file: order, argv, `on_red` and the
stop point are cells in config/gov_close.yaml, so adding or reordering a step is a DIFF in a declared cell
(C12) and never an edit here.

EXIT: 0 every declared step ran green | the first red step's own rc, with the failing step named |
      2 the config or a cell is unreadable (fail closed: `SystemExit("FAIL-CLOSED: ...")`).

Usage:  python3 scripts/gov_close.py --dry-run | --no-commit | --message PATH | --selftest
"""
from __future__ import annotations

import argparse
import contextlib
import io
import os
import re
import shlex
import subprocess
import sys
import tempfile
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import NoReturn

import yaml

REPO = Path(__file__).resolve().parent.parent
CONFIG = REPO / "config" / "gov_close.yaml"
PY_CFG = REPO / "config" / "pipeline_config.yaml"
PY_CELL = "config/pipeline_config.yaml#run.python_bin"
ALLOWED_ON_RED = frozenset({"stop"})
PLACEHOLDER = re.compile(r"\{[A-Za-z0-9_]+\}")
#: The ONE supported post-condition vocabulary (config#verify[*].expect). An author who names a check the runner
#: cannot perform is refused, never silently skipped - the same rule `on_red` follows.
EXPECT_FIRST_LINE = "first_line_of_message"
#: `{message}` with no --message given: no `{...}` survives, and a commit step that somehow ran would fail RED.
NO_MESSAGE = "<--message PATH>"
Runner = Callable[[list[str]], "tuple[int, str, str]"]


def fail_closed(msg: str) -> NoReturn:
    """Abort: an unreadable config or cell is a refusal, never a default."""
    raise SystemExit(f"FAIL-CLOSED: {msg}")


def load_yaml(path: Path, what: str) -> dict:
    """Read one YAML mapping or fail closed naming the cell."""
    try:
        with path.open(encoding="utf-8") as fh:
            data = yaml.safe_load(fh)
    except (OSError, yaml.YAMLError) as exc:
        fail_closed(f"{what} is unreadable: {path}: {exc}")
    if not isinstance(data, dict):
        fail_closed(f"{what} is not a YAML mapping: {path}")
    return data


def resolve_python() -> str:
    """{python} -> config/pipeline_config.yaml#run.python_bin. Never PATH, never restated here."""
    run = load_yaml(PY_CFG, PY_CELL).get("run")
    python_bin = run.get("python_bin") if isinstance(run, dict) else None
    if not isinstance(python_bin, str) or not python_bin:
        fail_closed(f"{PY_CELL} is absent or not a str")
    if not (os.path.isfile(python_bin) and os.access(python_bin, os.X_OK)):
        fail_closed(f"{PY_CELL} is not an executable file: {python_bin}")
    return python_bin


def resolve_steps(steps: Sequence[object], python_bin: str, message: str) -> list[tuple[str, list[str], str]]:
    """Validate each declared step, substitute the two placeholders, fail closed on anything else.

    Returns (id, argv, on_red) in declared order. An unrecognised `on_red` is a refusal rather than a
    default, because a default here is a step that may fail silently.
    """
    resolved: list[tuple[str, list[str], str]] = []
    for pos, step in enumerate(steps, 1):
        if not isinstance(step, dict):
            fail_closed(f"step {pos} is not a mapping")
        step_id = step.get("id")
        if not isinstance(step_id, str) or not step_id:
            fail_closed(f"step {pos} id is not a non-empty str")
        run = step.get("run")
        if not isinstance(run, list) or not run or not all(isinstance(a, str) and a for a in run):
            fail_closed(f"step {step_id} run is not a non-empty list of non-empty str")
        on_red = step.get("on_red")
        if on_red not in ALLOWED_ON_RED:
            fail_closed(f"step {step_id} on_red={on_red!r} is not one of {sorted(ALLOWED_ON_RED)}")
        argv = [a.replace("{python}", python_bin).replace("{message}", message) for a in run]
        left = next((m for arg in argv for m in PLACEHOLDER.findall(arg)), "")
        if left:
            fail_closed(f"step {step_id} still carries {left} after substitution: {argv}")
        resolved.append((step_id, argv, on_red))
    ids = [r[0] for r in resolved]
    if len(set(ids)) != len(ids):
        fail_closed(f"{CONFIG}#steps declares duplicate ids: {ids}")
    return resolved


def next_action(step_ids: list[str], on_reds: list[str], rcs: list[int]) -> tuple[str, str]:
    """(action, name): 'stop' on a red last step, 'done' when all ran, else 'continue'.

    `on_reds` is the declaration the runner validated: only 'stop' is legal today, so a red step stops
    the sequence by construction; the parameter keeps this decision reading the cells the runner read.
    """
    if len(step_ids) != len(on_reds):
        raise ValueError(f"{len(step_ids)} ids but {len(on_reds)} on_red values")
    if rcs and rcs[-1] != 0:
        return "stop", step_ids[len(rcs) - 1]
    if len(rcs) >= len(step_ids):
        return "done", ""
    return "continue", step_ids[len(rcs)]


def resolve_verifies(verifies: Sequence[object], python_bin: str, message: str) -> list[tuple[str, str, list[str], str]]:
    """Validate the declared POST-CONDITIONS: (id, after, argv, expect) in declared order, or fail closed.

    A post-condition is the ONLY read-back this sequencer makes, and `config/gov_close.yaml#verify` says which step
    each one follows and WHY. Its `expect` is a declared vocabulary, not free text: `first_line_of_message` is the one
    value supported today, so an author who writes a check the runner cannot perform is refused rather than silently
    skipped. That is the same rule `on_red` follows, one system over: an unrecognised token fails closed because a
    default is a check that never fires (BUG-492).
    """
    out: list[tuple[str, str, list[str], str]] = []
    for pos, item in enumerate(verifies, 1):
        if not isinstance(item, dict):
            fail_closed(f"verify {pos} is not a mapping")
        vid = item.get("id")
        after = item.get("after")
        run = item.get("run")
        expect = item.get("expect")
        if not isinstance(vid, str) or not vid:
            fail_closed(f"verify {pos} id is not a non-empty str")
        if not isinstance(after, str) or not after:
            fail_closed(f"verify {vid} after is not a non-empty str naming the step it reads back")
        if not isinstance(run, list) or not run or not all(isinstance(a, str) and a for a in run):
            fail_closed(f"verify {vid} run is not a non-empty list of non-empty str")
        if expect != EXPECT_FIRST_LINE:
            fail_closed(f"verify {vid} expect={expect!r} is not one of {[EXPECT_FIRST_LINE]}")
        argv = [a.replace("{python}", python_bin).replace("{message}", message) for a in run]
        left = next((m for arg in argv for m in PLACEHOLDER.findall(arg)), "")
        if left:
            fail_closed(f"verify {vid} still carries {left} after substitution: {argv}")
        out.append((vid, after, argv, str(expect)))
    return out


def message_subject(path: str) -> str:
    """The first NON-EMPTY line of the message FILE - what `git commit -F` publishes as the subject.

    Non-empty rather than literally line 1 because git cleans the message before using it (`commit.cleanup=strip`
    removes leading empty lines), so comparing against a leading blank line would fail a commit that is correct. Read
    LAZILY, at the moment a read-back actually runs, so `--no-commit` never opens a message it will not use.
    """
    try:
        text = Path(path).read_text(encoding="utf-8")
    except OSError as exc:
        fail_closed(f"the --message file is unreadable, so no subject can be read back: {path}: {exc}")
    for line in text.splitlines():
        if line.strip():
            return line.strip()
    fail_closed("the --message file has no non-empty line, so it carries no subject to read back")


def run_sequence(steps: Sequence[object], *, runner: Runner, message: str, python_bin: str,
                 stop_after: str | None, verifies: Sequence[object] = ()) -> tuple[int, str]:
    """Run the declared steps in order, stream each one whole, refuse at the first red.

    Returns (0, '') when every step ran green, (rc, id) for the first red step (its own rc, unmapped),
    and (0, id) when `stop_after` completed green. Nothing is retried, summarized or rewritten.

    A declared POST-CONDITION (config#verify) runs immediately after the step it names, and its stdout must equal the
    value its `expect` declares or the sequence REFUSES naming both. This is the only read-back here, and it exists
    because a command's exit code answers "did you succeed", never "is the world the one you asked for".
    """
    resolved = resolve_steps(steps, python_bin, message)
    checks = resolve_verifies(verifies, python_bin, message)
    ids = [r[0] for r in resolved]
    on_reds = [r[2] for r in resolved]
    if stop_after is not None and stop_after not in ids:
        fail_closed(f"stop_after={stop_after!r} is not a declared step id: {ids}")
    for vid, after, _argv, _e in checks:
        if after not in ids:
            fail_closed(f"verify {vid} reads back step {after!r}, which is not declared in steps: {ids}")
    want = ""  #: filled on the FIRST read-back that needs it, so --no-commit never opens the message file
    rcs: list[int] = []
    for pos, (step_id, argv, _) in enumerate(resolved, 1):
        print(f"\n[{pos}/{len(resolved)}] {step_id}\n  $ {shlex.join(argv)}")
        rc, out, err = runner(argv)
        if out:
            sys.stdout.write(out if out.endswith("\n") else out + "\n")
        if err:
            sys.stderr.write(err if err.endswith("\n") else err + "\n")
        sys.stdout.flush()
        sys.stderr.flush()
        print(f"  rc={rc}")
        rcs.append(rc)
        if rc == 0:
            for vid, after, vargv, _e in checks:
                if after != step_id:
                    continue
                if not want:
                    want = message_subject(message)
                vrc, vout, verr = runner(vargv)
                print(f"  read-back {vid}\n  $ {shlex.join(vargv)}")
                if vout:
                    sys.stdout.write(vout if vout.endswith("\n") else vout + "\n")
                if verr:
                    sys.stderr.write(verr if verr.endswith("\n") else verr + "\n")
                got = vout.strip()
                if vrc != 0 or got != want:
                    print(
                        f"REFUSED at read-back {vid} (rc={vrc}) - step '{after}' reported success but the world does"
                        f" not agree: expected the subject {want!r}, read back {got!r}",
                        file=sys.stderr,
                    )
                    return (vrc or 1), vid
                print(f"  read-back {vid}: ok - the world agrees with step '{after}'")
        if rc == 0 and step_id == stop_after:
            print(f"stopped_after {step_id} (--no-commit): every rail before it is green and NOTHING was committed")
            return 0, step_id
        action, name = next_action(ids, on_reds, rcs)
        if action == "stop":
            print(f"REFUSED at step {name} (rc={rc}) - the sequence stops HERE; nothing after it ran", file=sys.stderr)
            return rc, name
    action, name = next_action(ids, on_reds, rcs)
    if action != "done":
        fail_closed(f"internal: sequence ended on {action} {name!r} with no red step")
    print(f"\nsequence DONE: {len(rcs)}/{len(ids)} steps ran green, last rc={rcs[-1] if rcs else 0}")
    return 0, ""


def subprocess_runner(argv: list[str]) -> tuple[int, str, str]:
    """The real runner: one subprocess, no shell, cwd=repo, no retry, no sleep."""
    proc = subprocess.run(argv, capture_output=True, text=True, cwd=REPO, check=False)
    return proc.returncode, proc.stdout, proc.stderr


def dry_run(steps: Sequence[object], python_bin: str, message: str | None, stop: object,
            verifies: Sequence[object] = ()) -> int:
    """Print the exact argv of every declared step, in order, and run nothing."""
    resolved = resolve_steps(steps, python_bin, message or NO_MESSAGE)
    checks = resolve_verifies(verifies, python_bin, message or NO_MESSAGE)
    print(f"gov_close --dry-run: {len(resolved)} steps from config/gov_close.yaml; --no-commit stops at {stop!r}; nothing is run")
    for pos, (step_id, argv, on_red) in enumerate(resolved, 1):
        print(f"[{pos}/{len(resolved)}] {step_id}  (on_red={on_red})\n  $ {shlex.join(argv)}")
    for vid, after, vargv, expect in checks:
        print(f"[read-back after {after}] {vid}  (expect={expect})\n  $ {shlex.join(vargv)}")
    if not message:
        print(f"note: {{message}} is shown as {NO_MESSAGE} - --message was not given and --dry-run commits nothing")
    return 0


def _fake_runner(rvs: list[int], log: list[list[str]]) -> Runner:
    """A runner that records the argv it was handed and replays scripted rcs in order."""

    def runner(argv: list[str]) -> tuple[int, str, str]:
        log.append(list(argv))
        idx = len(log) - 1
        return (rvs[idx] if idx < len(rvs) else 99), f"out {argv[-1]}", f"err {argv[-1]}"

    return runner


def selftest() -> int:
    """The controls: drive run_sequence with a fake runner. No subprocess, git, LLM or network."""
    py, msg = "/fake/python3", "/tmp/msg.txt"
    steps: list[object] = [{"id": s, "run": r, "on_red": "stop"} for s, r in (
        ("one", ["{python}", "scripts/a.py"]), ("two", ["bash", "pipeline/b.sh"]),
        ("three", ["git", "add", "-A"]), ("four", ["git", "commit", "-F", "{message}"]))]
    results: list[tuple[str, bool, str]] = []

    def check(label: str, got: object, want: object) -> None:
        results.append((label, got == want, f"{got!r}"))

    def drive(rvs: list[int], stop_after: str | None = None) -> tuple[int, str, list[list[str]]]:
        log: list[list[str]] = []
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            rc, name = run_sequence(steps, runner=_fake_runner(rvs, log), message=msg,
                                    python_bin=py, stop_after=stop_after)
        return rc, name, log

    def refuses(bad_steps: list[object]) -> str:
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            try:
                run_sequence(bad_steps, runner=_fake_runner([0], []), message=msg, python_bin=py, stop_after=None)
            except SystemExit:
                return "SystemExit"
        return "ran"

    rc, name, log = drive([0, 0, 0, 0])
    check("all green runs every step and returns (0, '')", (rc, name, len(log)), (0, "", 4))
    rc, name, log = drive([0, 0, 1, 0])
    check("third step red stops there and names it", (rc, name, len(log)), (1, "three", 3))
    rc, name, log = drive([2, 0, 0, 0])
    check("first step red returns immediately, rc preserved", (rc, name, len(log)), (2, "one", 1))
    rc, name, log = drive([0, 0, 0, 0], stop_after="three")
    check("stop_after runs nothing past the stop point", (rc, name, len(log)), (0, "three", 3))
    rc, name, log = drive([0, 0, 0, 0])
    check("argv passed through unmodified, in declared order", log,
          [[py, "scripts/a.py"], ["bash", "pipeline/b.sh"], ["git", "add", "-A"], ["git", "commit", "-F", msg]])
    check("on_red: warn fails closed", refuses([{"id": "x", "run": ["true"], "on_red": "warn"}]), "SystemExit")
    check("unresolved placeholder fails closed",
          refuses([{"id": "x", "run": ["git", "commit", "-F", "{nope}"], "on_red": "stop"}]), "SystemExit")

    #: THE READ-BACK (D-3532/T-465). The R5 seat REJECTED the first draw of this file because the runner checked exit
    #: status only; the remedy was to change the bytes, and these controls are what keeps the change honest. The
    #: message file DELIBERATELY starts with a blank line, so a read-back that compared line 1 instead of the first
    #: NON-EMPTY line would fail a commit that is correct.
    def reading_runner(log2: list[list[str]], subject: str) -> Runner:
        def runner(argv: list[str]) -> tuple[int, str, str]:
            log2.append(list(argv))
            if argv[:2] == ["git", "log"]:
                return 0, subject + "\n", ""
            return 0, f"out {argv[-1]}", ""
        return runner

    verify = [{"id": "commit_landed", "after": "four", "run": ["git", "log", "-1", "--format=%s"],
               "expect": "first_line_of_message"}]
    msg_path = tempfile.mkdtemp(prefix="gov_close_ctl_") + "/msg.txt"
    Path(msg_path).write_text("\nTHE SUBJECT THE CALLER WROTE\n\nbody of the message\n", encoding="utf-8")

    def drive_verify(subject: str, verifies: list[object] | None = None) -> tuple[int, str, list[list[str]]]:
        log2: list[list[str]] = []
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            rc, name = run_sequence(steps, runner=reading_runner(log2, subject), message=msg_path,
                                    python_bin=py, stop_after=None, verifies=verifies or verify)
        return rc, name, log2

    rc, name, log = drive_verify("THE SUBJECT THE CALLER WROTE")
    check("a green commit whose READ-BACK AGREES is accepted (and the read-back DID run)",
          (rc, name, len(log), log[-1]), (0, "", 5, ["git", "log", "-1", "--format=%s"]))
    rc, name, log = drive_verify("SOME OTHER COMMIT")
    check("a commit whose READ-BACK DISAGREES is REFUSED, and the read-back is named",
          (rc, name, len(log)), (1, "commit_landed", 5))

    def refuses_verify(bad: list[object]) -> str:
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            try:
                run_sequence(steps, runner=_fake_runner([0], []), message=msg_path, python_bin=py,
                             stop_after=None, verifies=bad)
            except SystemExit:
                return "SystemExit"
        return "ran"

    check("an unsupported verify.expect fails closed rather than being skipped",
          refuses_verify([{"id": "v", "after": "four", "run": ["git", "log"], "expect": "exit_status"}]), "SystemExit")
    check("a verify naming a step that does not exist fails closed",
          refuses_verify([{"id": "v", "after": "nope", "run": ["git", "log"], "expect": "first_line_of_message"}]),
          "SystemExit")
    for label, held, got in results:
        print(f"  {'PASS' if held else 'FAIL'}  {label}  ({got})")
    n_held = sum(1 for _, held, _ in results if held)
    print(f"  controls {n_held}/{len(results)} held")
    return 0 if n_held == len(results) else 1


def _main(argv: list[str] | None) -> int:
    """Parse the four flags, resolve the two placeholder cells, dispatch. No other modes exist."""
    parser = argparse.ArgumentParser(description="Run the act sequence declared in config/gov_close.yaml, in "
                                                 "order, refusing at the first non-zero exit.")
    parser.add_argument("--message", metavar="PATH", help="commit-message file for {message}")
    parser.add_argument("--no-commit", action="store_true", help="stop after the config's inspection_stop step")
    parser.add_argument("--dry-run", action="store_true", help="print every resolved argv, run nothing")
    parser.add_argument("--selftest", action="store_true", help="the controls; touches nothing")
    args = parser.parse_args(argv)
    if args.selftest:
        return selftest()
    cfg = load_yaml(CONFIG, "config")
    steps = cfg.get("steps")
    if not isinstance(steps, list) or not steps:
        fail_closed(f"{CONFIG}#steps is absent or not a non-empty list")
    python_bin = resolve_python()
    verifies = cfg.get("verify") or []
    if not isinstance(verifies, list):
        fail_closed(f"{CONFIG}#verify is not a list")
    if args.dry_run:
        return dry_run(steps, python_bin, args.message, cfg.get("inspection_stop"), verifies)
    if args.message is None and not args.no_commit:
        parser.error("--message PATH is required unless --no-commit or --dry-run is given")
    stop_after = None
    if args.no_commit:
        stop_after = cfg.get("inspection_stop")
        if not isinstance(stop_after, str) or not stop_after:
            fail_closed(f"{CONFIG}#inspection_stop is absent or not a non-empty str, so --no-commit has no stop point")
        if args.message is None:
            print(f"note: --message not given; {{message}} is carried as {NO_MESSAGE} and --no-commit stops before it",
                  file=sys.stderr)
    return run_sequence(steps, runner=subprocess_runner, message=args.message or NO_MESSAGE,
                        python_bin=python_bin, stop_after=stop_after, verifies=verifies)[0]


def main(argv: list[str] | None = None) -> int:
    """Entry: a fail-closed `SystemExit(str)` becomes exit 2, the documented unreadable-cell code."""
    try:
        return _main(argv)
    except SystemExit as exc:
        if isinstance(exc.code, str):
            print(exc.code, file=sys.stderr)
            return 2
        raise


if __name__ == "__main__":
    sys.exit(main())
