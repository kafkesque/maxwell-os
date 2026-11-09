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
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REGISTER = ROOT / "config" / "task_register.yaml"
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


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(
        description="read the two claims a gate makes that a machine can check"
    )
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--json", action="store_true", help="emit the findings as JSON for a caller")
    args = ap.parse_args(argv)
    if args.selftest:
        return selftest()

    import yaml  # local import: --selftest must run without site-packages yaml

    doc = yaml.safe_load(REGISTER.read_text(encoding="utf-8")) or {}
    tasks = doc.get("tasks") or []
    index = basename_index()
    faults, notes = scan(tasks, index)

    if args.json:
        import json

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
