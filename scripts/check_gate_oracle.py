#!/usr/bin/env python3
"""check_gate_oracle.py — A GATE IS PROSE NOTHING READS, SO ITS TWO MACHINE-CHECKABLE CLAIMS GET A READER.

BUG-1363, and T-366 is its remedy. A `gate` cell is the only place a task states what must be RUN and what it will
COST, and nothing in this repository ever checked either against the tree. Measured consequence, four instances in
two sittings, all found by a human re-reading:

  1. T-362's gate named `python3 scripts/bench_preflight.py`. The tool is `tools/bench_preflight.py`. The path was
     dead and the tool was right there under another directory.
  2. T-364's gate priced `delete oldest five` (7.4 GiB) ABOVE `keep three` (6 GiB) when three of 37 frees MORE
     than five - a monotonicity error, i.e. a number nobody recomputed.
  3. T-364's gate counted "37 snapshots across the two homes" when the population was 186 files across six
     (D-3407).
  4. `config/retention.yaml` carried a disk floor of `150` where the host declares `15`, inside the block whose own
     comment forbade copying a floor (D-3409).

Four shapes, one cause: a NUMBER or a COMMAND inside a declaration, with no instrument comparing it to its source.

WHY THIS IS NOT IN `gov_sync.task_faults_coded`. That oracle is declared PURE ("no I/O, so the oracle is
testable") and every one of its controls builds synthetic rows with invented paths. An existence test is I/O, so
wiring it there would make the pure oracle impure AND false-fault every fixture - a fix that breaks the thing it
was meant to protect. The codes therefore live in THIS rail's catalogue: same discipline (declared codes, never
prose), different instrument, because the question is different.

THE THREE FINDINGS AND WHY THEY ARE NOT THREE FAULTS.
  gate_command_mispathed   FAULT. A path the gate would run does not exist, but a file with the SAME BASENAME does
                           - so the tool is real and the path is wrong. This is instance 1 exactly, and it is the
                           only shape that is unambiguous: correcting it is always right.
  gate_literal_unreceipted  FAULT. A size or money literal with no receipt path in the row's own evidence. A
                           priced gate whose price has no account is a number a reader must trust.
  gate_command_absent       NOTE, never a fault. Nothing by that name exists ANYWHERE in the tree, so the row is
                           most likely CREATING it - T-359's gate says so in words ("which does not exist yet - so
                           run it now and READ THE RED"). A rail that faults a row for naming its own deliverable
                           would teach the next author to stop naming it.

SCOPE: `state: open|blocked|doing` only. A DONE row's gate is history, not an instruction, and this tree has no
route to amend a closed row's prose (BUG-1363) - so including them would make the rail permanently red for facts
nobody may now correct.

Run:  python3 scripts/check_gate_oracle.py            # report (exit 1 when a FAULT exists)
      python3 scripts/check_gate_oracle.py --selftest # known-answer controls on the two rules (pure)
"""

from __future__ import annotations

import argparse
import ast
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
#: The path bootstrap runs BEFORE the first-party import it enables (the same shape check_task_decidability declares).
sys.path.insert(0, str(ROOT / "scripts"))
#: T-445's REMAINING HALF (D-3559): the shrink-only rule's PRE-IMAGE is a commit, not a file. `ceiling_fault` below
#: is still the ONE implementation of the rule and is IMPORTED BY check_task_decidability, so it is not re-written
#: here; what moved is the thing this rail compares the ceiling AGAINST. `ceiling_licence_faults` compares the staged
#: blob with HEAD and prices a rise with a decision, and it lives in `lib.decidability` because that is where the
#: anchor's history already is - one home, imported, never copied (C12).
from lib.decidability import ceiling_licence_faults  # noqa: E402

REGISTER = ROOT / "config" / "task_register.yaml"
#: The rail's tolerated-fault ceiling and its trigger path: ONE home, read at run time (T-367, C12).
GATE_CFG = ROOT / "config" / "gate_oracle.yaml"
#: THE SAME CONFIG AS AN AXIS, in the shape the licence rule compares: a label -> dotted path map, so the fault
#: sentence and the config address cannot drift apart, and a second ceiling added here is declared rather than
#: remembered.
GATE_REL = "config/gate_oracle.yaml"
GATE_AXES: dict[str, str] = {"tolerated_faults": "commit_rail.tolerated_faults"}
GATE_LICENCE = "commit_rail.ceiling_raise_licence"
LIVE_STATES = frozenset({"open", "blocked", "doing"})
#: Directories whose contents are NOT candidate command targets: historical, generated, or a corpus. A basename
#: found only here does not establish that a gate's path is "wrong" - it establishes nothing.
SKIP_DIRS = frozenset(
    {"archive", "books", "temp", "node_modules", "__pycache__", ".git", ".venv", "frozen"}
)
COMMAND_RE = re.compile(
    r"`(?:python3|python|bash|sh)\s+(?![-\s])([A-Za-z0-9_./][A-Za-z0-9_./ -]*?\.(?:py|sh))`"
)
LITERAL_RE = re.compile(r"\b\d+(?:\.\d+)?\s?(?:GiB|GB|MiB|MB|KiB|KB|TB)\b|[$€£]\s?\d")
RECEIPT_RE = re.compile(r"[A-Za-z0-9_./-]+\.(?:json|jsonl|md|yaml|csv|txt)")


def basename_index(root: Path = ROOT) -> dict[str, list[str]]:
    """Every *.py / *.sh under `root` (minus SKIP_DIRS), keyed by basename — the evidence a path is MISpathed."""
    index: dict[str, list[str]] = {}
    for p in root.rglob("*"):
        if not p.is_file() or p.suffix not in (".py", ".sh"):
            continue
        rel = p.relative_to(root)
        if SKIP_DIRS & set(rel.parts[:-1]):
            continue
        index.setdefault(p.name, []).append(str(rel))
    return index


def gate_commands(gate: str) -> list[str]:
    """The command paths a gate would run, in order. A `python3 -m` or `python3 -c` names no path and is skipped."""
    return [m.group(1).strip() for m in COMMAND_RE.finditer(gate or "")]


def check_commands(
    task_id: str, gate: str, index: dict[str, list[str]], root: Path = ROOT
) -> list[tuple[str, str, str]]:
    """FAULT when the path is dead but its basename lives elsewhere; NOTE when the basename exists nowhere."""
    out: list[tuple[str, str, str]] = []
    for path in gate_commands(gate):
        if (root / path).exists():
            continue
        elsewhere = [p for p in index.get(Path(path).name, []) if p != path]
        if elsewhere:
            out.append(
                (
                    task_id,
                    "gate_command_mispathed",
                    f"{task_id}: the gate would run `{path}`, which does not exist, but the SAME basename is "
                    f"present at {elsewhere[:3]} - the tool is real and the path is wrong (BUG-1363 instance 1)",
                )
            )
        else:
            out.append(
                (
                    task_id,
                    "gate_command_absent",
                    f"{task_id}: the gate names `{path}` and nothing by that basename exists anywhere in the "
                    f"tree - read as a row that is CREATING it, so this is a NOTE, never a fault",
                )
            )
    return out


def check_literals(
    task_id: str, gate: str, evidence: str, root: Path = ROOT
) -> list[tuple[str, str, str]]:
    """FAULT when a size/money literal has no EXISTING receipt path in the row's own evidence."""
    literals = LITERAL_RE.findall(gate or "")
    if not literals:
        return []
    cited = [c for c in RECEIPT_RE.findall(evidence or "") if (root / c).exists()]
    if cited:
        return []
    return [
        (
            task_id,
            "gate_literal_unreceipted",
            f"{task_id}: the gate prices {sorted(set(literals))[:3]} and `evidence` cites no receipt that EXISTS "
            f"- a priced gate whose price has no account is a number a reader must simply trust (BUG-1363)",
        )
    ]


def scan(tasks: list[dict], index: dict[str, list[str]], root: Path = ROOT) -> tuple[list, list]:
    """(faults, notes) over the LIVE rows only. A done row's gate is history, not an instruction."""
    faults: list[tuple[str, str, str]] = []
    notes: list[tuple[str, str, str]] = []
    for t in tasks or []:
        if str(t.get("state", "")) not in LIVE_STATES:
            continue
        tid = str(t.get("id", ""))
        gate = str(t.get("gate", "") or "")
        ev = str(t.get("evidence", "") or "") + " " + str(t.get("closure_evidence", "") or "")
        for row in check_commands(tid, gate, index, root) + check_literals(tid, gate, ev, root):
            (notes if row[1] == "gate_command_absent" else faults).append(row)
    return faults, notes


def selftest() -> int:
    """Known-answer controls. PURE: every path below is synthetic except the two real tools it names."""
    checks: list[tuple[str, bool]] = []
    index = {
        "bench_preflight.py": ["tools/bench_preflight.py"],
        "real_tool.py": ["scripts/real_tool.py"],
    }

    def same(gate: str, evidence: str = "", want: list[str] | None = None) -> list[str]:
        faults, notes = scan(
            [{"id": "T-x", "state": "open", "gate": gate, "evidence": evidence}],
            index,
            root=Path("/nonexistent-root"),
        )
        codes = [c for _, c, _ in faults + notes]
        return codes

    # 1. BUG-1363 instance 1, verbatim: the tool exists under another directory, so the path is a FAULT.
    checks.append(
        (
            "a mispathed command is a FAULT (BUG-1363 instance 1)",
            same("run `python3 scripts/bench_preflight.py`") == ["gate_command_mispathed"],
        )
    )
    # 2. The same command, correctly pathed... is still absent from the synthetic root, and its basename is known
    #    to the index only at one place - so it stays a fault. The control is that the CODE is stable.
    checks.append(
        (
            "the same command yields exactly one coded fault",
            same("`python3 scripts/bench_preflight.py`") == ["gate_command_mispathed"],
        )
    )
    # 3. T-359's shape: nothing by that name exists anywhere, so the row is creating it - a NOTE, not a fault.
    checks.append(
        (
            "a path that exists NOWHERE is a NOTE, never a fault (T-359's shape)",
            same("`python3 scripts/check_task_decidability.py`") == ["gate_command_absent"],
        )
    )
    # 4. A priced gate with no receipt is a FAULT.
    checks.append(
        (
            "a priced gate with no receipt is a FAULT",
            same("frees roughly 6 GiB") == ["gate_literal_unreceipted"],
        )
    )
    # 5. A priced gate WITH an existing receipt is clean. Asked against the REAL root on purpose: the control is
    #    worth something only if the receipt it cites genuinely exists, otherwise it tests the fixture's furniture.
    real_faults, real_notes = scan(
        [
            {
                "id": "T-x",
                "state": "open",
                "gate": "frees roughly 6 GiB",
                "evidence": "see config/retention.yaml",
            }
        ],
        index,
        root=ROOT,
    )
    checks.append(
        (
            "a priced gate citing a receipt that EXISTS is clean",
            real_faults == [] and real_notes == [],
        )
    )
    # 6. An unpriced, unpathed gate is clean - the rail must be SILENT on ordinary prose or it will be ignored.
    checks.append(("an ordinary gate is clean", same("the owner's word, and nothing else") == []))
    # 7. A DONE row is never faulted: its gate is history and may not be amended (BUG-1363).
    faults, notes = scan(
        [{"id": "T-y", "state": "done", "gate": "`python3 scripts/bench_preflight.py` 6 GiB"}],
        index,
        root=Path("/nonexistent-root"),
    )
    checks.append(
        ("a DONE row is out of scope (history is not an instruction)", faults == [] and notes == [])
    )
    # 8. The command extractor ignores `-m` and `-c`, which name no path.
    checks.append(
        (
            "`python3 -m` and `python3 -c` name no path",
            gate_commands("`python3 -m json.tool` `python3 -c 'print(1)'`") == [],
        )
    )
    # 9. Every emitted code is DECLARED here (the closed catalogue discipline, applied to this rail).
    checks.append(
        (
            "every code is in the declared catalogue",
            set(CODES)
            == {"gate_command_mispathed", "gate_command_absent", "gate_literal_unreceipted"},
        )
    )
    # 10-12. THE COMMIT RAIL'S TWO DECISIONS (T-367). The rail must refuse a mispathed gate and ALLOW a gate that
    # names its own deliverable - the distinction D-3410 turned on - and it must refuse a RAISED ceiling, because
    # that is the one move that mutes a rail born red.
    checks.append(
        (
            "a fault under a zero ceiling is REFUSED",
            ceiling_fault(0, 1, 0) != "",
        )
    )
    checks.append(
        (
            "notes never fail a commit - zero faults is ALLOWED whatever the note count",
            ceiling_fault(0, 0, 0) == "",
        )
    )
    checks.append(
        (
            "a RAISED ceiling is REFUSED above its pre-image (the shared arm check_task_decidability feeds)",
            ceiling_fault(1, 0, 0) != "",
        )
    )
    checks.append(
        (
            "a first run with no recorded observation is ALLOWED (monotonicity is stated, not invented)",
            ceiling_fault(0, 0, None) == "",
        )
    )
    # 14-15. THE ANCHOR IS A COMMIT (T-445's remaining half, D-3559). Two controls, because the repair is two claims:
    # the arm this rail now asks must leave the BREACH rule untouched, and the rail must hold no path it could open.
    checks.append(
        (
            "a LICENSED raise leaves only the BREACH arm live (0 faults under it passes, 1 still does not)",
            ceiling_fault(1, 0, 1) == "" and ceiling_fault(1, 2, 1) != "",
        )
    )
    checks.append(
        (
            "no string constant in this rail names a path under a gitignored directory (the anchor is the COMMIT)",
            not gitignored_path_constants(),
        )
    )

    bad = [n for n, ok in checks if not ok]
    for n, ok in checks:
        print(("  ok   " if ok else "  FAIL ") + n)
    print(f"gate-oracle --selftest: {len(checks) - len(bad)}/{len(checks)} known answers")
    return 0 if not bad else 1


#: EVERY code this rail can emit, declared HERE for the same reason `gov_sync.FAULT_CODES` is declared: an
#: implicit code is an exemption that reads as a check. The two FAULT codes gate a commit; the NOTE never does.
CODES: tuple[str, ...] = (
    "gate_command_mispathed",
    "gate_command_absent",
    "gate_literal_unreceipted",
)


def declared_ceiling(path: Path = GATE_CFG) -> tuple[int | None, str]:
    """Read the commit rail's tolerated-fault ceiling from its declared home, or say why it cannot.

    The number lives in config/gate_oracle.yaml and NOT in this file, for the reason T-367 gives: a rail born
    red is muted by raising a constant, so the constant must sit in a declaration a reader can see change.
    An unreadable declaration returns (None, cause) and the caller fails CLOSED - the same discipline
    `scripts/reclaim_audit.py#declared_floor` uses, because inventing a ceiling is how a tolerance becomes one.
    """
    import yaml  # local: --selftest must run without site-packages yaml

    if not path.is_file():
        return None, f"ceiling UNRESOLVED: {path.relative_to(ROOT)} is missing - not inventing one"
    try:
        doc = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        value = doc["commit_rail"]["tolerated_faults"]
        if not isinstance(value, int) or isinstance(value, bool) or value < 0:
            return (
                None,
                f"ceiling UNRESOLVED: commit_rail.tolerated_faults={value!r} is not a count",
            )
        return value, ""
    except (OSError, KeyError, TypeError, ValueError) as exc:
        return None, f"ceiling UNRESOLVED: commit_rail.tolerated_faults ({exc}) - not inventing one"


def ceiling_fault(ceiling: int, observed: int, previous: int | None) -> str:
    """The shrink-only rule: a ceiling may not be RAISED above the count a previous run observed.

    Returns a fault sentence or ''. A rail born red is muted in exactly one move - someone raises the
    tolerated count - so the move itself has to be refused, not merely discouraged (T-367 clause c).

    TWO ARMS, AND A CALLER MAY ASK FOR ONLY ONE. `previous=None` is the documented NO-PRE-IMAGE arm and returns '' -
    right for a ceiling nobody has ever observed, and the arm that turned a DELETABLE anchor into a whole bypass
    (T-445/BUG-1508). The RAISE arm is therefore no longer fed by a file: `main` asks `ceiling_licence_faults`, whose
    pre-image is the COMMIT and whose price is a decision, and then calls THIS function with the pre-image set to the
    new ceiling, which leaves only the BREACH arm live. That is the same call `check_task_decidability
    .ceiling_verdicts` already makes for a licensed axis, and it is deliberately the same implementation rather than
    a second statement of the rule (C12/D-353).
    """
    if previous is None:
        return ""
    if ceiling > previous:
        return (
            f"ceiling RAISED to {ceiling} while the previous run observed {previous} fault(s): "
            "a ceiling may only decrease, so a rail born red cannot be muted by editing config"
        )
    if observed > ceiling:
        return f"{observed} fault(s) exceed the declared ceiling of {ceiling}"
    return ""


def gitignored_path_constants() -> list[str]:
    """Every STRING CONSTANT in this module naming a path under a gitignored directory. Expected: none.

    T-445's pin, and it is a pin rather than a comment because a comment cannot run. This rail kept its anti-mute
    pre-image in a file under the gitignored temp directory, so `rm` on that file was a COMPLETE bypass of the
    shrink-only rule: `previous` became None, and `ceiling_fault` reads None as "first observation" (BUG-1508, the
    same defect one ceiling over). The history stays in the source as prose; what a control can hold is the part
    that made the file reachable - a constant a caller could hand to `open`. Prose about the past is allowed to name
    the path; a CONSTANT is what a bypass is built out of.
    """
    tree = ast.parse(Path(__file__).read_text(encoding="utf-8"))
    return [
        node.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant)
        and isinstance(node.value, str)
        and "temp" in node.value
        and "/" in node.value
    ]


def staged_paths() -> set[str]:
    """The staged set, as git answers it. Used only to decide whether this rail has a subject this commit."""
    out = subprocess.run(
        ["git", "diff", "--cached", "--name-only"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    return {line.strip() for line in out.stdout.splitlines() if line.strip()}


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(
        description="read the two claims a gate makes that a machine can check"
    )
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--json", action="store_true", help="emit the findings as JSON for a caller")
    ap.add_argument(
        "--staged",
        action="store_true",
        help="commit-rail mode: act only when config/task_register.yaml is staged, and honour the ceiling",
    )
    args = ap.parse_args(argv)
    if args.selftest:
        return selftest()

    import yaml  # local import: --selftest must run without site-packages yaml

    if args.staged:
        #: T-445'S REMAINING HALF (D-3559) — ASKED BEFORE THE SUBJECT QUESTION, for the reason
        #: check_task_decidability#staged_main asks it there: a ceiling can be RAISED by a commit that touches neither
        #: the register nor any row, so a check that runs only when the trigger path is staged is skipped by exactly
        #: the commit that moves the number.
        #:
        #: WHAT WAS WRONG. The pre-image was `temp/gate_oracle_last.json`, a gitignored runtime file, so `rm temp/*`
        #: (or a fresh clone, which never had it) made `previous` None - and `ceiling_fault` reads a None pre-image as
        #: "first observation" and returns ''. The one move this rail exists to refuse was therefore ACCEPTED on any
        #: machine whose temp directory had been cleaned, which is BUG-1508 exactly, one ceiling over: the remedy was
        #: applied to the decidability ceilings (D-3556/D-3557) and this one kept the anchored-in-a-file shape.
        #:
        #: WHAT REPLACES IT. The pre-image is the COMMIT (staged blob versus HEAD) and the price of a rise is a
        #: DECISION this commit ADDS. A licence that already existed at HEAD licenses nothing - otherwise any later
        #: edit could spend it again - so the map in config/gate_oracle.yaml is empty by default and a lawful rise
        #: costs an act on the same terms the decidability ceilings do.
        licence = ceiling_licence_faults(GATE_REL, GATE_AXES, GATE_LICENCE)
        if licence:
            for fault in licence:
                print("  " + fault)
            print(
                f"REFUSED: {len(licence)} ceiling change(s) that no decision of THIS commit licenses "
                "(T-445/BUG-1508)",
                file=sys.stderr,
            )
            return 1
        if "config/task_register.yaml" not in staged_paths():
            print("gate oracle: no subject in this commit (config/task_register.yaml is not staged)")
            return 0

    doc = yaml.safe_load(REGISTER.read_text(encoding="utf-8")) or {}
    tasks = doc.get("tasks") or []
    index = basename_index()
    faults, notes = scan(tasks, index)

    if args.staged:
        ceiling, why = declared_ceiling()
        if ceiling is None:
            print(f"FAIL-CLOSED (C16): {why}", file=sys.stderr)
            return 1
        #: The BREACH arm only. The RAISE is priced above by `ceiling_licence_faults`, and asking this function with
        #: the pre-image set to the new ceiling is how the same implementation says "HEAD already declares this
        #: number" - the raise arm cannot fire and the breach arm is untouched. Asked with `None` instead it would
        #: waive BOTH (that is the arm the deleted anchor used to reach).
        verdict = ceiling_fault(ceiling, len(faults), ceiling)
        print(
            f"gate oracle (commit rail): {len(faults)} fault(s) against a declared ceiling of {ceiling}, "
            f"{len(notes)} note(s) - notes never fail a commit"
        )
        for _, code, msg in faults:
            print(f"  FAULT [{code}] {msg}")
        if verdict:
            print(f"REFUSED: {verdict}", file=sys.stderr)
            return 1
        return 0

    if args.json:
        print(
            json.dumps(
                {
                    "faults": [{"id": i, "code": c, "message": m} for i, c, m in faults],
                    "notes": [{"id": i, "code": c, "message": m} for i, c, m in notes],
                },
                indent=1,
            )
        )
        return 1 if faults else 0

    live = sum(1 for t in tasks if str(t.get("state", "")) in LIVE_STATES)
    print(
        f"gate oracle: {live} live row(s) of {len(tasks)}, {len(index)} command basename(s) indexed"
    )
    for _, code, msg in faults:
        print(f"  FAULT [{code}] {msg}")
    for _, code, msg in notes:
        print(f"  note  [{code}] {msg}")
    if not faults and not notes:
        print("  clean: every live gate's commands resolve and every price has a receipt")
    print(f"  -> {len(faults)} fault(s), {len(notes)} note(s); codes declared: {list(CODES)}")
    return 1 if faults else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
