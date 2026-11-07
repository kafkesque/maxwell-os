#!/usr/bin/env python3
"""check_schedule_health.py — THE SCHEDULER'S OWN READER (BUG-1336, D-3372, D-3036, BUG-1241, BUG-492).

WHY (the class, not the instance). Every other layer of this OS has an instrument that reads its own declaration:
the ladder reads the rail registry, `check_supersession_graph` reads the decision graph, `gov_sync` re-derives the
governance faces, `cloud_balance --check` reads a fact that lives outside the tree. The UNATTENDED layer had none.
MEASURED on this machine 2026-11-07, reading the mail spool the scheduler itself writes:
  * 27,368 mails: `bash: .../maxwell os/tools/watchdog_cron.sh: No such file or directory` — a job whose PROGRAM
    does not exist, firing every five minutes;
  * 46 mails: `/bin/sh: cd: .../claude: No such file or directory` — a path with a SPACE split `cd` into arguments,
    so the job has never once run;
  * one entry that has NEVER fired: `VAR=$(...) */5 * * * * cmd` is not crontab syntax — cron read the whole rest of
    the line as the env assignment's VALUE, which the mail header proves by echoing the schedule itself inside
    `X-Cron-Env`.
Three defect classes, four months, no rail, and the only trace was a 26 MB spool nobody reads. That is D-3036's
shape ("an act that leaves no trace") at the layer that is supposed to act when nobody is watching, and BUG-1241's
shape ("a declaration with no reader") one level up.

WHAT THIS IS. A pure reader over the TWO homes that already own the facts (C12: no path, prefix or threshold in
code):
  * `config/schedule_registry.yaml` — the declared jobs, the TCC-protected roots, and which defect CLASS is a fault;
  * the machine itself — `crontab -l` and `~/Library/LaunchAgents/*.plist` (+ `launchctl list` for last exit).
It answers the four questions a scheduler entry must satisfy to be a CLAIM rather than a comment, and it answers
them in BOTH directions so neither side can drift silently (the partition+census shape of check_rail_families):
  (1) FORM:           does the line parse as a schedule plus a command at all? (the env-swallow class)
  (2) EXISTENCE:      does the program the line names exist, and does `cd` resolve to one token?
  (3) PERMISSION:     does the program live somewhere the scheduler is ALLOWED to exec? (TCC, MEASURED in BUG-940)
  (4) CENSUS:         is an installed owned job declared here, and is a declared job installed on the machine?

WHAT IT DOES NOT DO. It never edits the crontab, never loads an agent, and never starts a job: a rail that repairs
what it measures can never be seen to refuse (BUG-492). It does not decide that a job's WORK is correct — only that
the job can run at all and that the machine agrees it did.

Exit: 0 ok | 1 fault(s) (any row whose class the registry declares FAULT) | 2 CANNOT DECIDE (neither scheduler home
readable — a green verdict about a surface nobody could read is exactly the D-3273 failure this file prevents).
--selftest: known-answer controls over SYNTHETIC scheduler text (no crontab read, no plist, no write, BUG-492).
"""
from __future__ import annotations

import argparse
import json
import plistlib
import re
import shlex
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

REPO: Path = Path(__file__).resolve().parents[1]
REGISTRY: Path = REPO / "config" / "schedule_registry.yaml"
CRON_KEYWORDS: frozenset[str] = frozenset({
    "@reboot", "@yearly", "@annually", "@monthly", "@weekly", "@daily", "@midnight", "@hourly",
})
CRON_FIELDS: int = 5
ENV_ASSIGN_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
INTERPRETER_RE = re.compile(r"^python[0-9.]*$")
#: A wrapper is a program whose FIRST ARGUMENT is the real program. Without this, the exact defect this rail exists
#: for is invisible: `bash "/no/such/script.sh"` names a wrapper that exists and hides a script that does not
#: (MEASURED 2026-11-07 on cron:2 — the very line that mailed 27,368 times). It is config-declared, not hardcoded.
WRAPPER_HOME_KEY: str = "shell_wrappers"


@dataclass
class Job:
    """ONE entry the scheduler will try to run, with the facts needed to decide whether it can."""

    id: str
    kind: str                      # cron | launchagent
    line: str = ""                 # the entry's own text (a cron line, or a plist label)
    program: str = ""              # the executable the entry names ("" when the entry never yields one)
    args: list[str] = field(default_factory=list)
    cd: str = ""                   # cron only: the directory the line cds into first
    label: str = ""                # launchagent only
    last_exit: int | None = None   # launchagent only, from `launchctl list`
    faults: list[tuple[str, str]] = field(default_factory=list)  # (class, message) found while PARSING


def _expand(raw: str) -> Path:
    """Expand a leading `~` the way the shell does. No other expansion: a declared path is a literal."""
    return Path(str(raw)).expanduser() if str(raw).startswith("~") else Path(str(raw))


def _resolve_pointer(spec: str) -> str:
    """Resolve `@config/file.yaml#dotted.path` to a scalar. The tree's ONE-home convention, read not restated."""
    if not str(spec).startswith("@"):
        return str(spec)
    where, _, dotted = str(spec)[1:].partition("#")
    node: Any = yaml.safe_load((REPO / where).read_text(encoding="utf-8"))
    for part in dotted.split("."):
        if not isinstance(node, dict) or part not in node:
            raise SystemExit(f"FAIL-CLOSED ({Path(__file__).name}): {spec} does not resolve at '{part}'")
        node = node[part]
    return str(node)


def load_registry(path: Path = REGISTRY) -> dict[str, Any]:
    """Read the registry and refuse a shape the census cannot answer from (fail closed, C16)."""
    doc = yaml.safe_load(path.read_text(encoding="utf-8"))
    for key in ("scheduler", "classes", "jobs"):
        if key not in doc:
            raise SystemExit(f"FAIL-CLOSED ({Path(__file__).name}): {path.name} has no '{key}'")
    return doc


# ── FORM + EXISTENCE, pure over text ─────────────────────────────────────────────────────────────────────────────
def parse_cron(text: str, ident: str = "cron") -> list[Job]:
    """Turn `crontab -l` text into Jobs, recording a PARSING fault instead of raising (one bad line must not blind
    the reader to the other lines — the reason BUG-1336 survived: the first failure hid the second)."""
    jobs: list[Job] = []
    for n, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        job = Job(id=f"{ident}:{n}", kind="cron", line=line)
        try:
            tokens = shlex.split(line)
        except ValueError as exc:
            job.faults.append(("malformed_line", f"unbalanced quoting ({exc})"))
            jobs.append(job)
            continue
        if not tokens:
            continue
        # crontab(5): an environment line is `NAME=value` ALONE. A line that starts with an assignment and has
        # more tokens is the env-swallow class: cron keeps the whole remainder as the value and NEVER schedules.
        if ENV_ASSIGN_RE.match(tokens[0]) and len(tokens) > 1:
            job.faults.append((
                "malformed_line",
                "an environment assignment swallowed the schedule (crontab(5): an env line is NAME=value alone); "
                "this entry has NEVER fired",
            ))
            jobs.append(job)
            continue
        n_sched = 1 if tokens[0] in CRON_KEYWORDS else CRON_FIELDS
        if len(tokens) <= n_sched:
            job.faults.append(("malformed_line", f"no command after {n_sched} schedule field(s)"))
            jobs.append(job)
            continue
        rest = tokens[n_sched:]
        if rest[0] == "cd":
            sep = next((i for i, t in enumerate(rest) if t in ("&&", ";")), None)
            if sep is None or sep < 2:
                job.faults.append((
                    "unquoted_path",
                    "`cd` was given " + str(max(len(rest) - 1, 0)) + " token(s) with no terminator: a path "
                    "containing a space split into arguments, so `cd` fails before the command is ever reached",
                ))
                jobs.append(job)
                continue
            if sep != 2:
                job.faults.append(("unquoted_path", f"`cd` took {sep - 1} arguments; a quoted path is ONE"))
            job.cd = rest[1]
            rest = rest[sep + 1:]
        if not rest:
            job.faults.append(("malformed_line", "no command after the `cd` prefix"))
            jobs.append(job)
            continue
        job.program, job.args = rest[0], rest[1:]
        jobs.append(job)
    return jobs


def parse_plist(raw: bytes, fallback_label: str = "") -> Job:
    """Read ONE LaunchAgent. `ProgramArguments[0]` (or `Program`) is the executable launchd will exec."""
    job = Job(id=fallback_label or "launchagent", kind="launchagent")
    try:
        doc = plistlib.loads(raw)
    except Exception as exc:  # noqa: BLE001 - a malformed plist is a FAULT, and the message must name why
        job.faults.append(("malformed_line", f"the plist does not parse ({exc})"))
        return job
    job.label = str(doc.get("Label") or fallback_label)
    job.id = job.label or job.id
    job.line = job.label
    args = doc.get("ProgramArguments")
    if isinstance(args, list) and args:
        job.program = str(args[0])
        job.args = [str(a) for a in args[1:]]
    elif doc.get("Program"):
        job.program = str(doc["Program"])
    else:
        job.faults.append(("malformed_line", "neither ProgramArguments nor Program is present"))
    return job


# ── PERMISSION + CENSUS ─────────────────────────────────────────────────────────────────────────────────────────
def classify(job: Job, scheduler: dict[str, Any], declared: dict[str, dict], repo: Path,
             system_python: Path | None = None) -> list[tuple[str, str]]:
    """Every (class, message) this job earns. Parsing faults are kept: a line that cannot be parsed cannot be
    executed, so its parse fault IS its health verdict."""
    out: list[tuple[str, str]] = list(job.faults)
    if not job.program:
        return out
    roots = [_expand(r) for r in scheduler.get("tcc_protected_roots", [])]
    system_roots = [_expand(r) for r in scheduler.get("system_program_roots", [])]
    #: THE WRAPPER HOP: `bash X` / `python3 X` names a program that exists while the real target may not. The
    #: effective program is the target, and it is the one that must resolve.
    effective = job.program
    if Path(job.program).name in tuple(scheduler.get(WRAPPER_HOME_KEY, [])) and job.args:
        if job.args[0].startswith(("/", "~")):
            effective = job.args[0]
    prog = _expand(effective)
    if prog.is_absolute():
        #: TCC is MEASURED for launchd (BUG-940) and UNMEASURED for cron: the daemon's context was never probed
        #: here, so claiming it would be D-3273's "more than the instrument measured". The class is launchd-only.
        if job.kind == "launchagent" and any(str(prog).startswith(str(root)) for root in roots):
            out.append((
                "tcc_denied",
                f"{prog} lies under a TCC-protected root: launchd's background context is denied read/exec there "
                "(MEASURED, BUG-940 — exit 126 'Operation not permitted'), so the file's mode bits are irrelevant",
            ))
        if not prog.exists():
            out.append(("missing_program", f"the program does not exist: {prog}"))
        elif (job.id not in declared and not str(prog).startswith(str(repo))
              and not any(str(prog).startswith(str(r)) for r in system_roots)):
            out.append(("foreign_tree", f"the program lives outside this checkout (a prior generation): {prog}"))
    elif INTERPRETER_RE.match(prog.name) and system_python is not None:
        out.append((
            "interpreter_drift",
            f"a bare `{prog.name}` resolves against cron's PATH {scheduler.get('cron_path')} to {system_python}, "
            "which is not the interpreter this repo declares (D-3034/BUG-1000 at the scheduler layer)",
        ))
    if job.cd and not _expand(job.cd).is_dir():
        out.append(("missing_program", f"the `cd` target is not a directory: {job.cd}"))
    if job.kind == "launchagent":
        owned = tuple(scheduler.get("owned_launchagent_prefixes", []))
        if owned and job.label.startswith(owned) and job.label not in declared:
            out.append(("undeclared_job", f"an owned job no registry entry declares: {job.label}"))
        if job.last_exit not in (None, 0):
            out.append(("nonzero_exit", f"the scheduler's own record says the last run exited {job.last_exit}"))
    return out


def census(declared: dict[str, dict], installed: dict[str, Job]) -> list[tuple[str, str]]:
    """Declared-but-absent is an OWED install; installed-and-declared is fine. Both directions, no silent drift."""
    out: list[tuple[str, str]] = []
    for job_id, entry in declared.items():
        if job_id not in installed:
            out.append(("declared_not_installed",
                        f"{job_id} is declared ({entry.get('program', '')}) but is not on the machine"))
    return out


def disabled_row(name: str, raw: bytes) -> tuple[str, str]:
    """ONE disabled-agent row from its NAME and its BYTES — pure, so a control needs no file on disk (BUG-492)."""
    label = name.split(".plist.", 1)[0]
    try:
        job = parse_plist(raw, fallback_label=label)
    except Exception as exc:  # noqa: BLE001 - an unparsed disabled agent is still a state, and it must be named
        return ("disabled_job", f"{label} is DISABLED by rename ({name}) and its plist does not parse ({exc})")
    program = job.program
    exists = "program present" if program and _expand(program).exists() else "program MISSING"
    #: The interpreter is ProgramArguments[0]; the WORKLOAD is the first argument that looks like a path.
    #: Checking only [0] would report "program present" for a job whose script sits in a checkout that no
    #: longer runs anything — the exact shape MEASURED here, where both disabled agents name the old tree.
    payload = next((a for a in job.args if str(a).endswith((".py", ".sh"))), "")
    if payload:
        exists += ("; workload present" if _expand(payload).exists()
                   else f"; workload MISSING ({payload})")
    return ("disabled_job",
            f"{label} is DISABLED by rename ({name}) — launchd never reads it, so it is neither installed "
            f"nor absent: {program or 'no program declared'} [{exists}]")


def disabled_agents(agents_dir: Path, prefixes: tuple[str, ...]) -> list[tuple[str, str]]:
    """THE THIRD STATE (D-3374). `/Library/LaunchAgents` reads only `*.plist`, so `<label>.plist.DISABLED` is
    NEITHER installed NOR absent — it is a job somebody switched off by renaming, and every `*.plist` glob is
    blind to it. MEASURED 2026-11-07: two of them sat in this home, both pointing at the OLD checkout.

    Why this belongs to a CENSUS rather than to taste: `gather` iterates `*.plist`, and a census taken with a
    glob that cannot see a file reports that file's absence as a fact (D-3273 — a verdict may not claim more
    than its instrument measured). REPORTING the state is the whole repair; grading it is not, because
    switching a job off is a legitimate owner act.
    """
    out: list[tuple[str, str]] = []
    if not agents_dir.is_dir():
        return out
    for path in sorted(agents_dir.glob("*.plist.*")):
        if prefixes and not path.name.startswith(prefixes):
            continue
        try:
            out.append(disabled_row(path.name, path.read_bytes()))
        except OSError as exc:
            out.append(("disabled_job", f"{path.name} is DISABLED by rename and unreadable ({exc})"))
    return out


def count_scheduled(text: str) -> tuple[int, str]:
    """How many jobs a JSON schedule store declares — pure, so the control needs no store on disk (BUG-492).

    The store's SHAPE is not assumed: goose's own `schedule.json` has moved between versions, and a reader that
    demanded one shape would report an unreadable store as an EMPTY one — absent-is-not-zero, one level up
    (D-2957). A list, or a dict of lists/dicts under any key, is counted; anything else is UNRESOLVED and says so.
    """
    try:
        doc = json.loads(text or "null")
    except ValueError as exc:
        return (-1, f"UNRESOLVED (not JSON: {exc})")
    if isinstance(doc, list):
        return (len(doc), "")
    if isinstance(doc, dict):
        total = 0
        for value in doc.values():
            if isinstance(value, list):
                total += len(value)
            elif isinstance(value, dict):
                total += 1
        return (total, "")
    return (-1, f"UNRESOLVED (a {type(doc).__name__} declares no job)")


def unread_store_rows(paths: list[str]) -> list[tuple[str, str]]:
    """A SCHEDULER HOME THIS READER DOES NOT RESOLVE (D-3374) — the census's own blind spot, named.

    Goose 1.57 keeps scheduled jobs in its OWN store and runs them INSIDE the goose process: a fourth scheduler
    home, whose existence condition is "the app is open" rather than "the machine is up". Nothing here resolves
    those jobs, so a job placed there would be invisible to every rail in this tree — which is BUG-1336's shape
    with a new address. The repair is not to read another format; it is to make the store's CONTENT visible
    enough that nobody can believe a job runs there unobserved.
    """
    out: list[tuple[str, str]] = []
    for raw in paths:
        path = _expand(raw)
        if not path.exists():
            continue                       # an absent store runs nothing: reported by the census, not here
        try:
            count, detail = count_scheduled(path.read_text(encoding='utf-8'))
        except OSError as exc:
            out.append(("unread_surface", f"{raw} exists and cannot be read ({exc}) — a store this reader "
                                          f"does not resolve is NOT an empty store"))
            continue
        if count != 0:
            out.append(("unread_surface",
                        f"{raw} declares {count if count > 0 else 'an unknown number of'} scheduled job(s) "
                        f"{detail}— this reader does NOT resolve them and nothing in this tree does (D-3374): "
                        f"move the job to a read home, or declare the surface here"))
    return out


def read_launchctl(text: str) -> dict[str, int | None]:
    """`launchctl list` -> {label: last exit code}. Columns are PID, Status, Label; PID '-' means not running."""
    codes: dict[str, int | None] = {}
    for line in text.splitlines()[1:]:
        parts = line.split("\t")
        if len(parts) < 3:
            continue
        _pid, status, label = parts[0], parts[1], parts[2]
        try:
            codes[label] = int(status)
        except ValueError:
            codes[label] = None
    return codes


def gather(registry: dict[str, Any], repo: Path = REPO) -> tuple[dict[str, Job], dict[str, Job], list[str]]:
    """Read both scheduler homes. Returns (installed, by declared id, notes). Raises nothing: an unreadable home
    must be REPORTED, never crash the ladder (C16 — but the verdict becomes CANNOT DECIDE, not OK)."""
    scheduler = registry["scheduler"]
    notes: list[str] = []
    installed: dict[str, Job] = {}
    proc = subprocess.run(["crontab", "-l"], capture_output=True, text=True, check=False)
    if proc.returncode == 0:
        for job in parse_cron(proc.stdout):
            installed[job.id] = job
    elif "no crontab" in (proc.stderr or "").lower():
        notes.append("cron: no crontab installed for this user (an empty home, not a fault)")
    else:
        notes.append(f"cron: CANNOT READ ({proc.stderr.strip()[:120]})")
    agents_dir = _expand(scheduler["launchagents_dir"])
    if agents_dir.is_dir():
        try:
            codes = read_launchctl(subprocess.run(["launchctl", "list"], capture_output=True, text=True,
                                                  check=False).stdout)
        except OSError:
            codes = {}
        prefixes = tuple(scheduler.get("owned_launchagent_prefixes", []))
        for path in sorted(agents_dir.glob("*.plist")):
            if prefixes and not path.name.startswith(prefixes):
                continue
            job = parse_plist(path.read_bytes(), fallback_label=path.stem)
            job.last_exit = codes.get(job.label)
            installed[job.id] = job
    else:
        notes.append(f"launchd: CANNOT READ ({agents_dir} is not a directory)")
    return installed, {j["id"]: j for j in registry["jobs"]}, notes


def verdict(rows: list[tuple[str, str, str]], classes: dict[str, str]) -> int:
    """1 when any row carries a class the registry declares FAULT; 0 otherwise. Pure over the printed rows."""
    return 1 if any(classes.get(cls) == "FAULT" for _id, cls, _msg in rows) else 0


def _selftest() -> int:
    """Known-answer controls over synthetic text. Every defect class in BUG-1336 has one, and one control proves
    the reader can return HEALTHY — a rail that can only refuse is not measuring anything (BUG-492)."""
    passed, failed = 0, 0

    def ok(name: str, cond: bool) -> None:
        nonlocal passed, failed
        print(("ok   " if cond else "FAIL ") + name)
        passed += 1 if cond else 0
        failed += 0 if cond else 1

    good = "*/5 * * * * cd /tmp && /bin/echo hi\n"
    ok("a well-formed line yields ONE job with a program and a cd target",
       (lambda j: len(j) == 1 and j[0].program == "/bin/echo" and j[0].cd == "/tmp" and not j[0].faults)(parse_cron(good)))

    #: C12-FIXTURE: `/Users/b/x` is SYNTHETIC fixture data - the shape BUG-1336(a) actually failed on (a home path
    #: inside a swallowed env assignment). C12 is about THIS machine's paths and no user `b` exists here; the marker is
    #: the declared, COUNTED exemption route (BUG-353/D-326) and integrity_check prints the count on every PASS.
    swallow = 'ANYTYPE_USER_TOKEN=$(cat "/Users/b/x") */5 * * * * cd /tmp && ./t.sh\n'  # C12-FIXTURE: synthetic crontab fixture, not a repo/env path
    j = parse_cron(swallow)
    ok("BUG-1336(b): an env assignment that swallowed the schedule is a MALFORMED line, not a job",
       len(j) == 1 and any(c == "malformed_line" for c, _ in j[0].faults) and j[0].program == "")

    spaced = "0 6 * * * cd /a/claude projects/maxwell os && python3 t.py\n"
    j = parse_cron(spaced)
    ok("BUG-1336(c): an unquoted path with a space is an UNQUOTED-PATH fault (cd took multiple arguments)",
       len(j) == 1 and any(c == "unquoted_path" for c, _ in j[0].faults))

    quoted = '0 6 * * * cd "/a/claude projects/maxwell os" && python3 t.py\n'
    j = parse_cron(quoted)
    ok("the same path QUOTED parses cleanly — the fault is the form, never the space",
       len(j) == 1 and j[0].cd == "/a/claude projects/maxwell os" and j[0].program == "python3" and not j[0].faults)

    j = parse_cron("@reboot /bin/echo up\n")
    ok("a keyword schedule (@reboot) is ONE field, not five", len(j) == 1 and j[0].program == "/bin/echo")

    j = parse_cron("* * * * *\n")
    ok("a line with no command after the schedule is MALFORMED", len(j) == 1 and j[0].faults != [])

    j = parse_cron("*/5 * * * * /no/such/script.sh\n")
    row = classify(j[0], {"tcc_protected_roots": [], "cron_path": []}, {}, REPO)
    ok("BUG-1336(a): a program that does not exist is MISSING-PROGRAM",
       any(c == "missing_program" for c, _ in row))

    tcc_path = str(Path.home() / "Library" / "CloudStorage" / "D" / "x.sh")
    row = classify(Job(id="x", kind="launchagent", label="com.maxwell.t", program=tcc_path, line=""),
                   {"tcc_protected_roots": ["~/Library/CloudStorage"], "cron_path": []}, {}, REPO)
    ok("BUG-940: a program under a TCC-protected root is TCC-DENIED (even when the file mode is 755)",
       any(c == "tcc_denied" for c, _ in row))
    row = classify(Job(id="x", kind="cron", program=tcc_path, line=""),
                   {"tcc_protected_roots": ["~/Library/CloudStorage"], "cron_path": []}, {}, REPO)
    ok("TCC is NOT claimed for cron — the class is launchd-only because that is what was measured (D-3273)",
       not any(c == "tcc_denied" for c, _ in row))

    j = parse_cron('*/5 * * * * bash "/no/such/x.sh"\n')
    row = classify(j[0], {"tcc_protected_roots": [], "cron_path": [], "shell_wrappers": ["bash"]}, {}, REPO)
    ok("THE WRAPPER HOP: `bash /no/such/x.sh` is MISSING-PROGRAM — `bash` existing must not vouch for its argument",
       any(c == "missing_program" for c, _ in row))

    row = classify(Job(id="x", kind="cron", program="/opt/homebrew/bin/python3.14", line=""),
                   {"tcc_protected_roots": [], "cron_path": ["/usr/bin", "/bin"]}, {}, REPO)
    ok("a program OUTSIDE this checkout is reported as FOREIGN-TREE, never as healthy silence",
       any(c == "foreign_tree" for c, _ in row))

    row = classify(Job(id="x", kind="cron", program="python3", line=""),
                   {"tcc_protected_roots": [], "cron_path": ["/usr/bin", "/bin"]},
                   {}, REPO, system_python=Path("/usr/bin/python3"))
    ok("a bare `python3` in cron is INTERPRETER-DRIFT (cron's PATH is not the repo's pin)",
       any(c == "interpreter_drift" for c, _ in row))

    ok("an agent whose label starts with an owned prefix and is undeclared is UNDECLARED-JOB",
       any(c == "undeclared_job" for c, _ in classify(
           Job(id="com.maxwell.x", kind="launchagent", label="com.maxwell.x", program="/bin/echo"),
           {"tcc_protected_roots": [], "owned_launchagent_prefixes": ["com.maxwell"]}, {}, REPO)))

    ok("a declared job missing from the machine is DECLARED-NOT-INSTALLED (an owed install, not a fault)",
       census({"j": {"program": "x"}}, {}) == [("declared_not_installed", "j is declared (x) but is not on the machine")])

    ok("`launchctl list` parsing keeps a non-zero last exit and refuses to invent one for '-'",
       read_launchctl("PID\tStatus\tLabel\n-\t0\tcom.a\n123\t78\tcom.b\n") == {"com.a": 0, "com.b": 78})

    healthy = [("id", "foreign_tree", "m"), ("id", "interpreter_drift", "m")]
    ok("THE TWO-SIDED CONTROL: a healthy census returns 0 and a FAULT-class row returns 1",
       verdict(healthy, {"foreign_tree": "REPORT", "interpreter_drift": "REPORT"}) == 0
       and verdict(healthy + [("id", "missing_program", "m")], {"missing_program": "FAULT"}) == 1)

    # D-3374: THE THIRD STATE. A `*.plist` glob is blind to a rename, so a census taken with it reports the
    # job's absence as a fact. Both halves are proved: the glob's blindness, and the reader's sight.
    ok("a `*.plist` glob is BLIND to a DISABLED agent while the census glob sees it (D-3273)",
       not Path("com.maxwell.x.plist.DISABLED").match("*.plist")
       and Path("com.maxwell.x.plist.DISABLED").match("*.plist.*"))

    _disabled = plistlib.dumps({"Label": "com.maxwell.x", "ProgramArguments": ["/bin/sh", "/no/such/x.sh"]})
    _cls, _msg = disabled_row("com.maxwell.x.plist.DISABLED", _disabled)
    ok("a DISABLED agent is a THIRD state, named with its label AND its missing workload",
       _cls == "disabled_job" and "com.maxwell.x" in _msg and "workload MISSING" in _msg
       and "neither installed nor absent" in _msg)

    ok("an UNPARSEABLE disabled agent is still reported, never dropped from the census",
       disabled_row("com.maxwell.y.plist.DISABLED", b"not a plist")[0] == "disabled_job")

    # D-3374: A SCHEDULER HOME THIS READER DOES NOT RESOLVE. Two-sided: an empty store is silence (nothing runs
    # there), a store with jobs is a row, and an unreadable store is a row rather than an empty one (D-2957).
    ok("a schedule store with jobs is REPORTED as an unread surface, and an empty one is silence",
       count_scheduled('{"scheduled_recipes": [{"id": "a"}, {"id": "b"}]}') == (2, "")
       and count_scheduled("[]") == (0, "")
       and count_scheduled('{"other": 1}') == (0, ""))
    ok("a store this reader cannot parse is UNRESOLVED_never_read_as_empty",
       count_scheduled("not json")[0] == -1 and count_scheduled("42")[0] == -1)

    print(f"\n{passed}/{passed + failed} control(s) passed")
    return 0 if failed == 0 else 1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="read the scheduler surface this OS actually has")
    ap.add_argument("--check", action="store_true", help="read both homes and report (default verb)")
    ap.add_argument("--json", action="store_true", help="emit rows as JSON")
    ap.add_argument("--selftest", action="store_true", help="known-answer controls over synthetic text")
    args = ap.parse_args(argv)
    if args.selftest:
        return _selftest()

    registry = load_registry()
    scheduler, classes = registry["scheduler"], registry["classes"]
    declared = {j["id"]: j for j in registry["jobs"]}
    installed, _by_id, notes = gather(registry)
    try:
        interpreter = _resolve_pointer(scheduler["interpreter_home"])
    except (OSError, SystemExit):
        interpreter = ""
    system_python = _expand(scheduler["cron_path"][0]) / "python3" if scheduler.get("cron_path") else None
    if interpreter and system_python is not None and str(_expand(interpreter)) == str(system_python):
        system_python = None  # no drift by construction; nothing to report

    rows: list[tuple[str, str, str]] = []
    for job in installed.values():
        for cls, msg in classify(job, scheduler, declared, REPO, system_python):
            rows.append((job.id, cls, msg))
    for cls, msg in census(declared, installed):
        rows.append(("(registry)", cls, msg))
    for cls, msg in unread_store_rows(list(scheduler.get("unread_stores", []))):
        rows.append(("(surfaces)", cls, msg))
    # D-3374: the THIRD state, read from the same home with a glob that can see a rename.
    for cls, msg in disabled_agents(_expand(scheduler["launchagents_dir"]),
                                    tuple(scheduler.get("owned_launchagent_prefixes", []))):
        rows.append(("(launchagents)", cls, msg))
    rows.sort(key=lambda r: (classes.get(r[1]) != "FAULT", r[0], r[1]))

    if args.json:
        print(json.dumps([{"job": i, "class": c, "severity": classes.get(c, "REPORT"), "message": m}
                          for i, c, m in rows], indent=2))
    else:
        print(f"schedule health — {len(installed)} own-prefix job(s) installed, {len(declared)} declared")
        for note in notes:
            print(f"  ·  {note}")
        for job_id, cls, msg in rows:
            mark = "FAIL" if classes.get(cls) == "FAULT" else "note"
            print(f"  {mark}  [{cls}] {job_id}: {msg}")
        if not rows:
            print("  ok  every installed job resolves: form, existence, permission and census")

    rc = verdict(rows, classes)
    if not installed and all("CANNOT READ" in n for n in notes) and notes:
        print("\nVERDICT CANNOT DECIDE — neither scheduler home could be read; a green here would be about nothing")
        return 2
    print("\nVERDICT " + ("FAULT" if rc else "OK"))
    return rc


if __name__ == "__main__":
    sys.exit(main())
