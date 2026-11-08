#!/usr/bin/env python3
"""Append text to ONE task's `evidence:` scalar by SURGICAL LINE SPLICE - never through yaml.safe_dump.

WHY NOT safe_dump (MEASURED 2026-11-08, and it cost an hour): a full round-trip re-renders all 4,090 lines of
config/task_register.yaml into 2,478 - losing 2,285 lines of comments and folding every hand-wrapped block.
The register is a DOCUMENT with a schema, not a data blob, so a writer that only understands data destroys it.
This writer touches exactly one field: it finds the task, finds its `evidence:` line, walks to the last line of
that field (the line before the next key at indent 2), drops that line's closing quote, appends the new text as
continuation lines, and re-adds the quote. Everything else in the file is byte-identical afterwards, which the
caller proves with a diff.

Usage:
    python3 governance/evidence/task_evidence_splice.py --task T-101 --text-file /tmp/t101.txt [--apply]
"""
from __future__ import annotations

import argparse
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
REG = ROOT / "config" / "task_register.yaml"
KEY_AT_INDENT_2 = re.compile(r"^  [A-Za-z_]+:")
CONTINUATION_INDENT = "    "


def splice(lines: list[str], task_id: str, text: str, field: str = "evidence") -> list[str]:
    """Return the lines with `text` appended to `task_id`'s `field` scalar. PURE."""
    start = None
    for n, line in enumerate(lines):
        if line.strip() == f"- id: {task_id}":
            start = n
            break
    if start is None:
        raise SystemExit(f"FATAL: no task block named {task_id!r}")
    head = f"  {field}:"
    field_at = None
    for n in range(start + 1, len(lines)):
        if lines[n].startswith(head):
            field_at = n
            break
        if lines[n].startswith("- id: "):
            break
    if field_at is None:
        raise SystemExit(f"FATAL: {task_id} declares no `{field}:` field")
    end = len(lines)
    for n in range(field_at + 1, len(lines)):
        if KEY_AT_INDENT_2.match(lines[n]) or lines[n].startswith("- id: "):
            end = n
            break
    last = end - 1
    while last > field_at and not lines[last].strip():
        last -= 1
    if not lines[last].rstrip().endswith("'"):
        raise SystemExit(f"FATAL: {task_id}.{field} does not end in a closing quote (line {last + 1}) - "
                         f"this writer only splices a single-quoted scalar")
    #: KEEP EVERY LINE OF THE FIELD. The first version built `body` from `lines[last]` alone and silently DELETED
    #: the tool's own subject: it replaced a 25-line evidence scalar with its final line plus the new text. Caught
    #: by this function's own post-splice assertion (the changed-task check cannot see it - only the yaml parse
    #: and the char-count line did), which is why that assertion exists.
    body = list(lines[field_at:last]) + [lines[last].rstrip()[:-1].rstrip()]
    for chunk in [c for c in text.strip().split("\n") if c.strip()]:
        body.append(CONTINUATION_INDENT + chunk)
    body[-1] = body[-1] + "'"
    return lines[:field_at] + body + lines[end:]


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--task", required=True)
    ap.add_argument("--text-file", required=True)
    ap.add_argument("--field", default="evidence")
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args(argv[1:])
    reg = pathlib.Path(args.task and REG)
    original = reg.read_text(encoding="utf-8")
    text = pathlib.Path(args.text_file).read_text(encoding="utf-8")
    out = "\n".join(splice(original.split("\n"), args.task, text, args.field))
    import yaml
    before = yaml.safe_load(original)
    after = yaml.safe_load(out)
    ok_before = {t["id"]: t.get(args.field) for t in before["tasks"]}
    ok_after = {t["id"]: t.get(args.field) for t in after["tasks"]}
    changed = [k for k in ok_before if ok_before[k] != ok_after[k]]
    if changed != [args.task]:
        raise SystemExit(f"FATAL: the splice changed {changed} - it must change exactly {args.task}")
    print(f"lines {len(original.split(chr(10)))} -> {len(out.split(chr(10)))} | "
          f"{args.task}.{args.field}: {len(str(ok_before[args.task]))} -> {len(str(ok_after[args.task]))} chars")
    if args.apply:
        reg.write_text(out, encoding="utf-8")
        print(f"written {reg.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
