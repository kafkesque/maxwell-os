#!/usr/bin/env python3
r"""Fail closed if a buglog heading names a bug that the status parser cannot see (BUG-428).

WHY: on 2026-09-24 the parser matched `^##\s+BUG-<id>` only, so BUG-426 (HIGH, OPEN) and BUG-427 sat in the
file, in the register's own directory, invisible to the register - and were therefore missing from the C15
count and from every handoff. The guard class that fails this way is worse than no guard.

This script reuses `HEADER_RE` from bug_status.py instead of re-typing it, so the two can never diverge.
Exit 1 naming every unparsed heading.
"""
from __future__ import annotations

import hashlib
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bug_status import BUGLOG, HEADER_RE  # noqa: E402  (single source of truth for the pattern)

HEADING_RE = re.compile(r"^#{1,6}\s+.*?BUG-\d+")
# A heading that ANNOTATES a bug is not a status event and must not be forced into one (an over-strict guard
# gets disabled, which is worse than no guard): CORRECTIONS/RECEIPTS/REFINEMENTS are append-only apparatus.
# STATUS (D-2946, 2026-10-12) BELONGS TO THE SAME CLASS, and leaving it out turned `just health` RED: a
# "## STATUS <date> (...)" block is a SESSION SUMMARY that legitimately NAMES the several bugs it reports on
# ("BUG-712 PRODUCER FIX APPLIED / BUG-715 NEW"), so by construction it can never be a single bug's status
# event. MEASURED (pre-existing, proved against the pre-session commit): 7 such blocks, all 2026-10-11, failed
# this guard while the bugs they name were fully parsed everywhere else. The bug's OWN "## BUG-<id>" heading
# still carries its status and is still required - the two controls in --selftest hold BOTH directions.
# ADDENDUM (2026-10-25) BELONGS TO THE SAME CLASS, and leaving it out turned `just health` RED on TWO blocks
# written the same day - one appended to BUG-1010 and one to BUG-811. Both legitimately ANNOTATE a bug that
# already has its own status heading, which is exactly what this list is for. MEASURED: the ladder stopped at
# `just health` line 91 with "FAIL buglog coverage: 2 heading(s) name a bug but are not parsed" AFTER a commit
# that had been declared green by running only the three rails that happen to read the buglog - the lesson is
# that the vocabulary was one word short, and that a green claim from a partial rail set is not a green claim.
# AMENDMENT (2026-11-22) BELONGS TO THE SAME CLASS AND IS THE THIRD RECURRENCE OF ONE DEFECT — a vocabulary that is
# one word short. MEASURED at HEAD: `just health` was RED on FOUR headings, two days after they landed, because
# nothing in the ladder had been run past this rail (`#### BUG-1653 AMENDMENT 1 ...` x2, `#### BUG-1652 AMENDMENT 2`,
# `### What this changes about BUG-1637`). A word list that must be extended every time an author invents a label is
# not a rule, it is a queue — so the class is now defined by WHERE a heading sits, not by a word it happens to use:
#
#   A STATUS EVENT is what `bug_status.HEADER_RE` can read: depth 2-3 with the bug id LEADING the heading.
#   The guard exists for one failure only — a status block no parser can see (BUG-428) — and that failure is
#   possible at exactly one place: the register's BLOCK LEVEL (depth 2), where an unannotated `## something about
#   BUG-N` is a status block in everything but its label. So:
#     · depth 2 naming a bug  -> FAULT unless it is a status event or carries an annotation word   (BUG-428 stands)
#     · depth 3+              -> APPARATUS: either HEADER_RE already reads it as a status event, or it is a
#                                section title INSIDE a block (a depth-4 heading is not a status event by
#                                HEADER_RE's declared depth, so it cannot be one here either — the same
#                                one-directional logic as the fence mask, and it cannot hide a real fault)
#   The annotation vocabulary stays and is now POSITION-INSENSITIVE (an author who writes `BUG-1653 AMENDMENT 1`
#   has labelled the block as plainly as one who writes `ADDENDUM ... BUG-1653`).
ANNOTATION_WORD_RE = re.compile(r"\b(CORRECTION|RECEIPT|REFINEMENT|VERIFICATION|NOTE|APPENDIX|ERRATUM|ADDENDUM|STATUS|AMENDMENT)\b")
ANNOTATION_RE = re.compile(r"^#{1,6}\s+(CORRECTION|RECEIPT|REFINEMENT|VERIFICATION|NOTE|APPENDIX|ERRATUM|ADDENDUM|STATUS|AMENDMENT)\b")
DEPTH_RE = re.compile(r"^(#{1,6})\s")


BLOCK_START_RE = re.compile(r"^(?:#{2,3}\s.*?BUG-\d+|\*\*BUG-\d+)")

# A summary `| BUG-NNN | ... |` table row (the tiered OPEN/CLOSED face at the top, and any append-only row).
TABLE_ROW_RE = re.compile(r"^\|\s*(BUG-\d+)\s*\|")


def control_slug(name: str) -> str:
    """The control's name as a marker a mutation can be SEEN to red through (D-2676 iv)."""
    return re.sub(r"[^a-z0-9]+", "_", name.strip().lower()).strip("_")


def blocks(lines: list[str]) -> list[tuple[int, int, str]]:
    """Every BUG block as (start, end, text): a `^#{2,3}` status event or a `**BUG-...**` prose block."""
    out: list[tuple[int, int, str]] = []
    starts = [i for i, line in enumerate(lines) if BLOCK_START_RE.match(line)]
    for n, start in enumerate(starts):
        end = starts[n + 1] if n + 1 < len(starts) else len(lines)
        out.append((start, end, "".join(lines[start:end])))
    return out


FENCE_RE = re.compile(r"^\s{0,3}(```|~~~)")


def fenced_lines(lines: list[str]) -> set[int]:
    """The 1-based line numbers that sit INSIDE a fenced code block - a `#` there is a COMMENT, not a heading.

    WHY THIS MASK EXISTS (MEASURED 2026-11-07). The register quotes commands that can be RUN, and the block that
    closed BUG-1336 installs a crontab whose heredoc body legitimately begins with `# Maxwell OS 2.0 - cron
    surface ... (BUG-1336)`. Inside the fence that line is a shell comment; to a fence-unaware scanner it is an H1
    naming a bug, so `just health` went RED at this rail while the file was CORRECT and every parser of it agreed.
    THE MASK IS ONE-DIRECTIONAL AND CANNOT HIDE A REAL FAULT: a line inside a fence is a heading to NO markdown
    reader, so `bug_status.py` could never have parsed it either - the fault this guard exists to catch (a
    status event that no parser can see) is arithmetically impossible inside a fence. The selftest holds both
    directions: the same line OUTSIDE a fence still fires.
    """
    inside: set[int] = set()
    open_fence: str | None = None
    for n, line in enumerate(lines, start=1):
        m = FENCE_RE.match(line)
        if m:
            marker = m.group(1)
            if open_fence is None:
                open_fence = marker
                continue
            if marker == open_fence:  # a closing fence of the SAME marker (``` must not close ~~~)
                open_fence = None
                continue
            inside.add(n)  # a fence line of the other marker is CONTENT, not a delimiter
            continue
        if open_fence is not None:
            inside.add(n)
    return inside


def unparsed_heading_problems(lines: list[str]) -> list[tuple[int, str]]:
    """Headings that NAME a bug but that the status parser cannot see (BUG-428): the C15-invisible class.

    A heading is accepted when it IS a status event (HEADER_RE, the register's own pattern) or when it
    ANNOTATES rather than declares (ANNOTATION_RE: CORRECTION/RECEIPT/REFINEMENT/VERIFICATION/NOTE/APPENDIX/
    ERRATUM/STATUS). Everything else is a fault, because a bug whose status no parser can read is absent from
    the C15 count and from every handoff - the guard class that fails this way is worse than no guard.

    Lines inside a fenced code block are exempt by construction (fenced_lines): they are comments in a quoted
    command, and no markdown reader would ever see them as a heading.
    """
    fenced = fenced_lines(lines)
    unparsed: list[tuple[int, str]] = []
    for n, line in enumerate(lines, start=1):
        if n in fenced:
            continue
        if not (HEADING_RE.match(line) and not HEADER_RE.match(line)):
            continue
        depth = len(DEPTH_RE.match(line).group(1))
        if ANNOTATION_WORD_RE.search(line):
            continue
        if depth >= 3:
            continue  # a section title or a sub-heading: no parser could read it as a status event anyway
        unparsed.append((n, line.strip()[:110]))
    return unparsed


def duplicate_block_problems(lines: list[str]) -> list[str]:
    """BUG-570: a block occurring TWICE with identical bytes is a COPY, and a copy is BLOAT.

    The comparison is over the BLOCK, never `occurrence -> end of file`: the latter is length-dependent (two
    copies can never satisfy it) and it REFUSED a true copy while claiming the bytes differed. Two DIFFERENT
    blocks are NOT a fault - a dedupe that cannot tell them apart would delete a fact (BUG-492, both directions).
    """
    groups: dict[str, list[tuple[int, int]]] = {}
    for start, end, text in blocks(lines):
        groups.setdefault(hashlib.sha256(text.encode("utf-8")).hexdigest(), []).append((start, end))
    problems: list[str] = []
    for digest, spans in sorted(groups.items()):
        if len(spans) > 1:
            where = ", ".join(str(s + 1) + "-" + str(e) for s, e in spans)
            problems.append("lines " + where + " are BYTE-IDENTICAL (sha256 " + digest[:12] + "): one is a COPY of "
                            "a fact already stated - delete it, and never compare an occurrence to EOF (BUG-570)")
    return problems


def table_rows_missing_heading(lines: list[str]) -> list[tuple[int, str]]:
    """BUG-657: a summary `| BUG-NNN |` table row with NO `## BUG-NNN` heading section is INVISIBLE to
    bug_status.py (HEADER_RE matches only headings), so it never enters the canonical register (C15 undercount).
    This is the REVERSE of the existing heading->parser check: every summary-table row must name a bug that ALSO
    has a heading section somewhere in the file."""
    heading_ids: set[str] = set()
    for line in lines:
        m = HEADER_RE.match(line)
        if m:
            heading_ids.add(m.group(1))
    missing: list[tuple[int, str]] = []
    for n, line in enumerate(lines, start=1):
        m = TABLE_ROW_RE.match(line)
        if m and m.group(1) not in heading_ids:
            missing.append((n, m.group(1)))
    return missing


def selftest() -> int:
    """Known-answer controls in BOTH directions: a COPY fires, two DIFFERENT blocks do not (BUG-492)."""
    same = ["**BUG-9001 STATUS (CLOSED).**\n", "the same body\n", "\n",
            "**BUG-9001 STATUS (CLOSED).**\n", "the same body\n", "\n"]
    differ = ["**BUG-9001 STATUS (CLOSED).**\n", "one body\n", "\n",
              "**BUG-9002 STATUS (OPEN).**\n", "another body\n", "\n"]
    rows = [
        ("a block that occurs TWICE byte-identically is a NAMED fault (the BUG-493 copy)",
         bool(duplicate_block_problems(same))),
        ("two DIFFERENT blocks are NOT a fault - a dedupe that cannot tell them apart deletes a fact",
         not duplicate_block_problems(differ)),
        ("a summary table row whose bug has NO heading section is a NAMED fault (BUG-657)",
         bool(table_rows_missing_heading(["| BUG-9001 | 2026-10-06 | body |\n"]))),
        ("a summary table row whose bug HAS a heading section is NOT a fault",
         not table_rows_missing_heading(["## BUG-9001 (OPEN, 2026-10-06) — x\n", "| BUG-9001 | 2026-10-06 | body |\n"])),
        # D-2946 controls. Forward: a session STATUS summary that names bugs is apparatus, not a fault.
        ("a '## STATUS <date> (...)' summary naming several bugs is NOT a fault (D-2946)",
         not unparsed_heading_problems(["## STATUS 2026-10-11 20:08 (BUG-712 PRODUCER FIX APPLIED · BUG-715 NEW)\n"])),
        # ADDENDUM controls, both directions: an addendum ANNOTATES a bug that has its own status heading, so it is
        # apparatus rather than a status event (the 2026-10-25 pair that turned the ladder RED), while a heading that
        # merely names a bug and says nothing about what kind of block it is stays a fault.
        ("an ADDENDUM heading naming a bug is NOT a fault - it annotates a block that has its own status heading",
         not unparsed_heading_problems(["### ADDENDUM (2026-10-25) to BUG-811 \u2014 lie 6 was PUBLISHED as a measured cell\n"])),
        ("but an ADDENDUM that names NO bug is not even seen by the guard - it can never be mistaken for a status event",
         not unparsed_heading_problems(["### ADDENDUM (2026-10-25) \u2014 no id at all\n"])),
        # AMENDMENT controls (MEASURED 2026-11-22: `just health` RED at HEAD on four headings, none of them a lost
        # status block). The class is positional now, so both directions are pinned on the REAL shapes.
        ("a depth-4 '#### BUG-N AMENDMENT k' sub-heading is NOT a fault (it cannot be a status event: HEADER_RE is depth 2-3)",
         not unparsed_heading_problems(["#### BUG-1653 AMENDMENT 1 (2026-11-20, same sitting) \u2014 the confound\n"])),
        ("a depth-3 section title naming ANOTHER bug mid-heading is NOT a fault (it sits INSIDE a block)",
         not unparsed_heading_problems(["### What this changes about BUG-1637\n"])),
        ("a depth-2 heading naming a bug with no annotation word is STILL a fault \u2014 the block level is where a lost status event lives",
         bool(unparsed_heading_problems(["## something about BUG-9001\n"]))),
        # Backward: the DETECTION class must still fire, or the exemption would have swallowed it.
        ("a heading that names a bug with NO annotation word is STILL a fault (the guard is not disarmed)",
         bool(unparsed_heading_problems(["## Weekly notes about BUG-9001 and its children\n"]))),
        # FENCE controls, both directions (MEASURED 2026-11-07): a quoted command may legitimately contain `# ... BUG-n`,
        # and the register must be able to show an installable crontab without the ladder mistaking a shell comment
        # for a status event. The same line OUTSIDE a fence is the fault the guard exists for, and it still fires.
        ("a `#` COMMENT inside a fenced code block that names a bug is NOT a fault",
         not unparsed_heading_problems(["```\n", "# Maxwell OS 2.0 - cron surface (BUG-1336)\n", "EOF\n", "```\n"])),
        ("the SAME line OUTSIDE any fence is a fault - the mask cannot disarm the guard",
         bool(unparsed_heading_problems(["# Maxwell OS 2.0 - cron surface (BUG-1336)\n"]))),
        ("a fence is CLOSED by its own marker, so a heading after it is seen again (no runaway exemption)",
         bool(unparsed_heading_problems(["```\n", "echo hi\n", "```\n", "## notes on BUG-9002\n"]))),
    ]
    for name, ok in rows:
        print(("  ok  " if ok else "  !!  ") + name)
    failed = [name for name, ok in rows if not ok]
    if failed:
        for name in failed:
            print("  FAIL selftest/" + control_slug(name))
        print("FAIL selftest: " + str(len(failed)) + " of " + str(len(rows)) + " known-answer control(s) did not fire")
        return 1
    print("ok buglog-coverage selftest: " + str(len(rows)) + "/" + str(len(rows)) + " known-answer control(s) fire")
    return 0


def main(argv: list[str] | None = None) -> int:
    """Report any heading that names a bug id but is not a recognised status event, and any copied block."""
    argv = list(sys.argv[1:] if argv is None else argv)
    if "--selftest" in argv:
        return selftest()
    unparsed: list[tuple[int, str]] = unparsed_heading_problems(BUGLOG.read_text(encoding="utf-8").splitlines())
    if unparsed:
        print(f"FAIL buglog coverage: {len(unparsed)} heading(s) name a bug but are not parsed:")
        for n, line in unparsed:
            print(f"  line {n}: {line}")
        return 1
    text = BUGLOG.read_text(encoding="utf-8")
    text_lines = text.splitlines(keepends=True)
    duplicated = duplicate_block_problems(text_lines)
    if duplicated:
        print("FAIL buglog coverage: " + str(len(duplicated)) + " duplicated block(s):")
        for problem in duplicated:
            print("  " + problem)
        return 1
    missing_heading = table_rows_missing_heading(text_lines)
    if missing_heading:
        print(f"FAIL buglog coverage: {len(missing_heading)} summary table row(s) name a bug with no heading section "
              "(invisible to bug_status.py — BUG-657):")
        for n, bid in missing_heading:
            print(f"  line {n}: | {bid} |")
        return 1
    print("ok buglog coverage: every heading naming a bug id is parsed and no block is a byte-identical copy "
          "(" + str(len(blocks(text_lines))) + " block(s), " + BUGLOG.name + ")")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
