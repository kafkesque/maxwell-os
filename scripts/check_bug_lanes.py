#!/usr/bin/env python3
"""check_bug_lanes.py — THE FAST-TRACK ORDER AS A READING, NOT AN ASSERTION.

D-3411 declared that the unit of fast-tracking is the CLASS and not the row, and named four lanes:
L1_receipt (the act landed, the receipt did not), L2_rail (a rail already exists — run it), L3_class (a
decision already names the remedy for a set this row belongs to), L4_work (real work, the only lane that
spends a sitting). T-369 is this file: until it existed, "a populated register, four lanes" was prose, and
prose is what this week's six declaration defects were all made of.

WHAT MAKES AN ASSIGNMENT A READING. Every lane is decided by a MACHINE PREDICATE over evidence that is
checked against the tree, never by a keyword's sound. The text a predicate reads is the bug's OWN blocks from
governance/buglog.md - EVERY one of them, in file order (BUG-1367 limb (c): keying by id kept only the first, so
every amendment, fix note and reopening was invisible to the map) - falling back to the census title - and
MEASURED 2026-11-09, that distinction is the
difference between a map and an artefact of one: reading titles alone left 204 of 302 open rows "unplaced",
and 134 of those 204 name an existing path or recipe once their own block is read. The rows were never
unplaceable; the instrument was reading a summary and calling the remainder silence (D-3273). Each row
records which SURFACE placed it, so a placement the summary earned is distinguishable from one only the
record could support.
  L1_receipt  the row's text names a commit that `git cat-file -e` RESOLVES, or names a receipt file under
              governance/evidence/ that EXISTS. The act left a trace; only the closure is missing.
  L2_rail     the text names a runnable target (`python3 <path>`, `bash <path>`, `just <recipe>`) and that
              path or recipe EXISTS. The predicate proves an INSTRUMENT exists that can be run to decide the
              row; the lane's act is the run and the reading of its verdict, which may close the row or move
              it. A rail nobody ran is not work, it is a missing afternoon.
  L3_class    an ACTIVE decision DECLARES the bug id in its own `bugs` cell - not merely mentions it. The
              cell names the subjects a decision is about; prose names examples, and matching prose placed 68
              rows of which every sampled non-declaration was a mention ("BUG-391 class", a list member, a
              row a paragraph was arguing about). Mention is not remedy, so the cell is read and the prose is
              not.
  L4_work     the text names at least one repo-relative path that EXISTS - the owning surface is resolvable,
              so the row is assignable work rather than an unplaceable one.
  unplaced    none of the above. REPORTED, never guessed into L4: an unplaceable row IS the finding, and
              guessing it would recreate the defect this instrument exists to remove.

PRECEDENCE IS L1 -> L2 -> L3 -> L4, the same order D-3411 declares, and the first match wins. That is a
choice with a consequence worth stating: a row whose receipt is missing is NOT also "work", because closing
it is minutes, not a sitting - and a map that puts it in L4 would hide the cheapest lane behind the most
expensive one. Every assignment carries a DECLARED CODE (never a prose excuse), so a reader can contradict
the instrument by disagreeing with one code rather than with a paragraph.

L1_receipt IS DECLARED NOT MACHINE-ASSIGNABLE, AND THAT IS A MEASUREMENT, NOT AN OVERSIGHT. Two predicates
were written, run over the tree, and FALSIFIED before this file was accepted:
  1. "the text names a commit that resolves" placed 16 rows. Read back, all 16 are FOUND-AT markers - a
     commit is where the bug was OBSERVED ("measured at head 784d3d3", "tree clean at b6f0bd1", "the
     commit that carried those bytes is 5018564"), never where it was FIXED. A sha in a bug body answers
     WHERE, and L1 asks WHETHER.
  2. "the text names an existing receipt under governance/evidence/" placed 6 rows. Read back, 6 of 6 name
     the receipt that FOUND the bug (a population audit, a review, a reclaim receipt), not one that closes it.
So the lane stays EMPTY by predicate and its candidates are REPORTED, never assigned: "the symptom no longer
reproduces" is an execution, not a text read, and a lane that guessed at it would be the one lane a delegate
runs unattended and the one place a false close costs the register its truth. The honest consequence is worth
stating too, because it is the opposite of what the lane map was expected to show: the CHEAP lane is nearly
empty, so this population is not mostly bookkeeping - it is mostly work.

SCOPE. The population is read from governance/bug_status.json - the census every face derives from - and
never from a second copy. This instrument does NOT close a bug, reassign a severity, or author a close
condition for any row (authoring one without that row's history is how slop enters).

Run:  python3 scripts/check_bug_lanes.py             # the four counts, the unplaced count, the ids
      python3 scripts/check_bug_lanes.py --receipt   # also writes governance/evidence/bug_lanes_<stamp>_<census digest>.json
      python3 scripts/check_bug_lanes.py --selftest  # known-answer controls, one per lane plus unplaced
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from lib.write_guard import OWNED_ANY, write_document  # noqa: E402 - sys.path[0] is scripts/

ROOT = Path(__file__).resolve().parent.parent
CENSUS = ROOT / "governance" / "bug_status.json"
BUGLOG = ROOT / "governance" / "buglog.md"
DECISIONS = ROOT / "config" / "decisions.yaml"
JUSTFILE = ROOT / "justfile"
EVIDENCE_DIR = ROOT / "governance" / "evidence"  #: the ONE home for the receipt directory (C12)

#: Directories that do NOT establish an owning surface: historical, generated, or a corpus. A path found
#: only here says nothing about where the work lives, exactly as in check_gate_oracle.SKIP_DIRS.
SKIP_DIRS = frozenset(
    {"archive", "books", "temp", "node_modules", "__pycache__", ".git", ".venv", "frozen"}
)

LANES = ("L1_receipt", "L2_rail", "L3_class", "L4_work")
UNPLACED = "unplaced"

#: DECLARED CODES, one per way a row can be placed. Never prose: a lane whose reason is a sentence cannot be
#: contradicted by an instrument, only by a re-reading.
CODES: dict[str, str] = {
    "rail.command": "the text names a command whose target exists - the rail is built, run it",
    "rail.just_recipe": "the text names a just recipe that exists",
    "class.decision_names_id": "an ACTIVE decision names this bug id - the remedy is already written",
    "work.path_named": "the text names a repo path that exists - the owning surface is resolvable",
    "unplaced.no_evidence": "nothing in the text resolves against the tree - REPORTED, not guessed",
}

#: L1 candidates are REPORTED, never assigned. Two markers are recorded because both were measured and both
#: turned out to answer WHERE a bug was seen rather than WHETHER it was fixed - the falsification is the
#: instrument's own finding, so it is published rather than quietly dropped from the code.
L1_MARKERS: dict[str, str] = {
    "found_at.commit": "a commit in the text resolves - a WHERE-observed marker, measured NOT to imply a fix",
    "found_at.receipt": "an evidence receipt in the text exists - measured 6/6 to be the receipt that FOUND it",
}

COMMIT_RE = re.compile(r"\b[0-9a-f]{7,40}\b")
COMMAND_RE = re.compile(
    r"(?:^|[\s`(])(?:python3|python|bash|sh)\s+(?![-])([A-Za-z0-9_./-][A-Za-z0-9_./ /-]*?\.(?:py|sh))"
)
JUST_RE = re.compile(r"(?:^|[\s`(])just\s+([a-z][a-z0-9-]+)")
#: A justfile recipe DECLARATION at column 0: `<name> [params]: [deps]`. The `(?!=)` is the whole difference between
#: a recipe and an assignment (`name:` declares one, `name :=` sets a variable). See `_recipe_names` (BUG-1367 limb e).
RECIPE_DECL_RE = re.compile(r"^([A-Za-z_][A-Za-z0-9_-]*)(?:\s[^:]*)?:(?!=)")

#: A FLOOR, not an expectation (C20): the justfile declares ~123 recipes. A reader that returns 30 has broken, and one
#: that returns 0 would satisfy an "only identifiers" test VACUOUSLY - which is the failure mode a parser test most
#: needs to catch, since silence is exactly what a broken reader returns.
#: What a just recipe NAME may be - the live invariant of BUG-1367 limb (e). Deliberately NOT `RECIPE_DECL_RE` reused:
#: the invariant is that a registered name is a bare identifier, not that a name can be re-parsed as a declaration.
IDENTIFIER_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_-]*$")

JUSTFILE_RECIPE_FLOOR = 100
PATH_RE = re.compile(
    r"\b(?:config|scripts|governance|pipeline|tools|agent|research|backups)/[A-Za-z0-9_./-]+\.[A-Za-z0-9]+"
)


def _rel_files(root: Path = ROOT) -> set[str]:
    """Every repo-relative file path outside SKIP_DIRS — the only existence evidence a predicate may use."""
    out: set[str] = set()
    for p in root.rglob("*"):
        if not p.is_file():
            continue
        rel = p.relative_to(root)
        if SKIP_DIRS & set(rel.parts[:-1]):
            continue
        out.add(str(rel))
    return out


def _bug_bodies(path: Path = BUGLOG) -> dict[str, str]:
    """bug id -> ALL of its OWN block text from the buglog. The body is the record; the census title is a summary.

    MEASURED 2026-11-09, and it is why this function exists rather than being a nicety: reading titles alone
    left 204 of 302 open rows unplaced, and a second pass over the bodies found an EXISTING path or recipe in
    134 of those 204. The rows were never unplaceable - the instrument was reading a summary and calling the
    remainder silence. Same distinction as D-3273: two instruments, two questions, and the weaker one must
    not be mistaken for a finding about the world.

    The parsing is pure (`_bug_texts_from_buglog`) and this function is its IO shell, so the selftest can hold the
    reader to a fixture with no file on disk.
    """
    if not path.exists():
        return {}
    return _bug_texts_from_buglog(path.read_text(encoding="utf-8"))


def _bug_texts_from_buglog(text: str) -> dict[str, str]:
    """bug id -> EVERY block the buglog holds for it, in FILE ORDER, joined (BUG-1367 limb (c)).

    WHY EVERY BLOCK AND NOT THE FIRST. Keying by id (`out.setdefault(bug, ...)`) kept exactly one block per
    id and discarded the rest, so the block carrying an amendment, a fix note, a reopening or a correction was
    invisible to the lane map. The register's own convention makes that the COMMON case rather than the corner:
    a bug whose state changes gets a second block, so the newest evidence was systematically the evidence the
    instrument did not read.

    MEASURED 2026-11-10: governance/buglog.md holds 1,710 headings for 1,216 ids - 351 ids carry more than one
    block (one carries 14). Of the 305 open rows, 48 are multi-block, and re-reading them changes the lane of
    10: 4 that were reported `unplaced` become placeable work (a later block names an existing path), 4 move
    from L4_work to L2_rail (a later block names a command or recipe that exists), and 2 move from L3_class to
    L2_rail (a rail is now the CHEAPER act than the class remedy, which is exactly the precedence D-3411
    declares). Two of those numbers are worth stating plainly, because they change what the map MEANS: 4 of the
    70 rows the instrument called "unplaceable" were the reader's own blindness, and the CHEAP lane grew by 6
    without a single row being changed.

    WHY CONCATENATION DOES NOT OVER-REACH. Joining widens only the TEXT a predicate reads; the predicates and
    their precedence are untouched, so a row can move DOWN the precedence order but never into a lane whose
    evidence it did not supply. The FIRST block stays first, so a reader (and any future title carrier) still
    meets the identity before the amendments, and each block keeps its own heading, so the join is
    self-describing rather than a paraphrase.

    THE AUDIT'S OWN NUMBER, CORRECTED. BUG-1367's limb (c) block reports "1,695 headings for 1,209 unique ids -
    486 ids carry more than one block". 486 is the count of DUPLICATE HEADINGS (1,695 - 1,209), not of multi-block
    ids; the same subtraction run today (1,710 - 1,216 = 494) sits beside a strict count of 351. The defect is
    real and larger in effect than either number suggests; only the LABEL was wrong, in a register whose whole
    purpose is that labels match counts.

    Args:
        text: the buglog's full text.

    Returns:
        bug id -> its blocks joined with a newline, first block first. An id with one block reads as itself.
    """
    heads = [
        (m.start(), m.group(1)) for m in re.finditer(r"^#+\s*(BUG-\d+)", text, flags=re.MULTILINE)
    ]
    blocks: dict[str, list[str]] = {}
    for i, (start, bug) in enumerate(heads):
        end = heads[i + 1][0] if i + 1 < len(heads) else len(text)
        blocks.setdefault(bug, []).append(text[start:end])
    return {bug: "\n".join(parts) for bug, parts in blocks.items()}


def _just_recipes(path: Path = JUSTFILE) -> set[str]:
    """Recipe NAMES declared in the justfile, so `just <name>` is checked against the recipe list.

    The parsing is pure (`_recipe_names`) and this function is its IO shell, so the selftest can hold the reader to
    a fixture with no justfile on disk.
    """
    if not path.exists():
        return set()
    return _recipe_names(path.read_text(encoding="utf-8"))


def _recipe_names(text: str) -> set[str]:
    """Every recipe NAME a justfile declares (BUG-1367 limb (e)).

    WHAT WAS WRONG. The old reader split each dedented line at its first colon and registered the whole left side, so
    `research-ref *ARGS:` registered `"research-ref *ARGS"` and `born n="5":` registered `'born n="5"'`. MEASURED
    2026-11-10: 124 registered entries of which **26 are not identifiers** - 25 parameterised recipes carrying their
    parameters, plus one assignment (`export PATH := ...`, which is not a recipe at all). Since `JUST_RE` matches a
    BARE name (`just health`), a bug whose only rail was a parameterised recipe was a PERMANENT FALSE NEGATIVE: the
    row could name a runnable recipe forever and never be placed in the lane whose act is running it.

    MEASURED EFFECT TODAY: ZERO rows move. Of the 305 open rows, 2 name one of the 25 (`BUG-902` -> `admit-alert`,
    `BUG-1232` -> `free-fanout`), and both already land L2_rail through a second rail in the same block - so this
    defect was DORMANT, exactly as limb (b) was. It is fixed for the same reason (b) was: the dormant path is where
    the next row lands, and a reader that silently drops a name is a reader whose green result cannot be trusted on
    the day it matters. The old reader's 124 is also a number nobody could check by eye; the replacement is.

    WHY A DECLARATION MATCH AND NOT A SPLIT. `^<name>[ <params>]:` at COLUMN 0 is the justfile's own recipe form, and
    the `(?!=)` is the whole difference between a recipe and an assignment: `name:` declares one, `name :=` sets a
    variable. Params and deps may contain anything but a colon, which is what keeps `born n="5":` reading as `born`
    without special-casing quotes. A line that does not start with an identifier (an attribute `[no-exit-message]`, a
    comment, an indented BODY line, a `set` directive) declares nothing and is refused by the same regex.

    Args:
        text: the justfile's full text.

    Returns:
        The declared recipe names, bare, exactly as `just <name>` would spell them.
    """
    return {m.group(1) for m in (RECIPE_DECL_RE.match(line) for line in text.splitlines()) if m}


def _decision_index(path: Path = DECISIONS) -> dict[str, list[str]]:
    """bug id -> ACTIVE decision ids that DECLARE it in their own `bugs` cell. The L3 evidence.

    MEASURED 2026-11-09, third falsification of the session: matching the id ANYWHERE in a decision's text
    placed 68 rows, and the four sampled non-declarations were all MENTIONS - a bug id cited as an example
    ("BUG-391 class"), as a list member, or as the row a paragraph was arguing about. Those are not remedies.
    The `bugs` cell is different in kind: it names the subjects the decision is ABOUT, which is the only place
    a decision declares a remedy FOR a row. So the cell is read and the prose is not, and the lane shrinks by
    exactly the number of decisions that merely talked about a bug.
    """
    import yaml  # local: the selftest must run without the registry on disk

    if not path.exists():
        return {}
    doc = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    index: dict[str, list[str]] = {}
    for rec in doc.get("decisions") or []:
        if str(rec.get("state", "")).upper() != "ACTIVE":
            continue
        for bug in _declared_bug_ids(rec.get("bugs")):
            index.setdefault(bug, []).append(str(rec.get("id")))
    return index


def _declared_bug_ids(value: object) -> list[str]:
    """Every bug id a record DECLARES in its `bugs` cell, whatever SHAPE the cell arrived in (BUG-1367 limb b).

    WHY A SHAPE READER AND NOT A LIST ITERATION. MEASURED 2026-11-09: 12 records carry the cell as a STRING that
    already LOOKS like a flow list - `bugs: '[BUG-802, BUG-803, BUG-792]'` - because YAML quoted it, not because
    anyone meant a scalar. Iterating that string yields CHARACTERS, so `str(value).startswith("BUG-")` was true of
    none of them and every id in those 12 records vanished from the L3 index without a single line of output. The
    loss is silent in the exact sense this repo refuses (C16): the lane map simply came back smaller.

    The precedent for accepting a scalar is already declared one field over - `_supersedes_list` reads "a scalar or
    a list (D2104 carries one key)" - so this is the same rule applied to the cell that decides L3, not a new one.

    MEASURED EFFECT TODAY: ZERO additional ids. All 12 string cells belong to PROPOSED records plus one RATIFIED
    (D-3004), and this reader's scope is ACTIVE, so the defect was DORMANT. It is fixed here anyway because the
    dormant path is the one a future hand-written record lands in, and because a reader that silently drops data is
    a reader whose green result cannot be trusted on the day it matters.

    THE SCOPE QUESTION THIS RAISES IS RECORDED, NOT TAKEN. `config/decisions_policy.yaml#graph.in_force_states`
    declares [ACTIVE, RESOLVED, RATIFIED], while this reader uses the ACTIVE literal. Reading the declared
    vocabulary instead would place 280 MORE bug ids (MEASURED 2026-11-09: 329 -> 609) and would repartition the
    published lane map, which is a DEFINITION change and therefore a decision's business, not a repair's. It is
    named in BUG-1367's 2026-11-09 block with those numbers so nobody has to re-measure it to decide it.

    Args:
        value: the record's `bugs` cell as YAML produced it: a list, a string, or None.

    Returns:
        The declared bug ids in order, without duplicates. A string is scanned for `BUG-<digits>` tokens; a list is
        read member by member.
    """
    if isinstance(value, str):
        found = re.findall(r"BUG-\d+", value)
        return list(dict.fromkeys(found))
    if isinstance(value, list):
        return list(dict.fromkeys(str(v) for v in value if str(v).startswith("BUG-")))
    return []


class Tree:
    """The existence indexes a predicate may consult. Built once; injected so the selftest needs no disk."""

    def __init__(
        self,
        files: set[str],
        recipes: set[str],
        decisions: dict[str, list[str]],
        commit_resolves: Callable[[str], bool],
    ) -> None:
        self.files = files
        self.recipes = recipes
        self.decisions = decisions
        self.commit_resolves = commit_resolves


def _l1_marker(text: str, tree: Tree) -> str:
    """The marker that makes a row an L1 CANDIDATE - reported only, never an assignment.

    Measured 2026-11-09 and falsified: a resolvable commit in a bug body is a FOUND-AT marker (16 of 16 read
    back as "measured at head X" / "tree clean at X"), and an existing evidence receipt in the body is the
    receipt that OPENED the bug (6 of 6). L1 asks whether the symptom still reproduces, which is an execution
    and not a text read - so this function exists to name candidates for a reading, and its return value is
    never handed to `assign`.
    """
    for token in COMMIT_RE.findall(text):
        if tree.commit_resolves(token):
            return "found_at.commit"
    for path in re.findall(r"governance/evidence/[A-Za-z0-9_./-]+\.[A-Za-z0-9]+", text):
        if path in tree.files:
            return "found_at.receipt"
    return ""


def _rail(title: str, tree: Tree) -> str:
    """L2: a rail exists for this row. A named command target wins over a just recipe."""
    for cmd in COMMAND_RE.findall(title):
        if cmd.strip() in tree.files:
            return "rail.command"
    for recipe in JUST_RE.findall(title):
        if recipe in tree.recipes:
            return "rail.just_recipe"
    return ""


def _klass(bug_id: str, tree: Tree) -> str:
    """L3: an ACTIVE decision already names this id — the class remedy exists and had not been applied."""
    return "class.decision_names_id" if tree.decisions.get(bug_id) else ""


def _work(title: str, tree: Tree) -> str:
    """L4: the owning surface is resolvable, so the row is assignable work rather than unplaceable prose."""
    return "work.path_named" if any(p in tree.files for p in PATH_RE.findall(title)) else ""


def _surface(row: dict) -> str:
    """The text a predicate reads: the bug's own block when the buglog has one, else the census title."""
    return str(row.get("text") or row.get("title") or "")


PREDICATES: tuple[tuple[str, Callable[[dict, Tree], str]], ...] = (
    ("L2_rail", lambda row, tree: _rail(_surface(row), tree)),
    ("L3_class", lambda row, tree: _klass(str(row["id"]), tree)),
    ("L4_work", lambda row, tree: _work(_surface(row), tree)),
)


def assign(row: dict, tree: Tree) -> tuple[str, str]:
    """The ONE lane a row lands in, by declared precedence. Returns (lane, code); never a guess.

    The SURFACE is the bug's own block when the buglog has one (`text`), falling back to the census title.
    A summary is a pointer to a record, never a substitute for it - `surface_of` records which one placed a
    row, so a reader can tell a placement the summary earned from one only the record could support.
    """
    for lane, predicate in PREDICATES:
        code = predicate(row, tree)
        if code:
            return lane, code
    return UNPLACED, "unplaced.no_evidence"


def surface_of(row: dict) -> str:
    """Which text a nullary reading would have used: the bug's own block ('body') or the census title."""
    return "body" if row.get("text") else "title"


def split(rows: list[dict], tree: Tree) -> dict[str, list[dict]]:
    """Partition rows into the four lanes plus unplaced, preserving census order inside each lane."""
    out: dict[str, list[dict]] = {lane: [] for lane in (*LANES, UNPLACED)}
    for row in rows:
        lane, code = assign(row, tree)
        out[lane].append({"id": str(row["id"]), "code": code, "surface": surface_of(row)})
    return out


def live_tree(root: Path = ROOT) -> Tree:
    """The real indexes: existing files, justfile recipes, ACTIVE decisions, and a git commit resolver."""
    commits: dict[str, bool] = {}

    def resolves(sha: str) -> bool:
        if sha not in commits:
            commits[sha] = (
                subprocess.run(
                    ["git", "cat-file", "-e", f"{sha}^{{commit}}"],
                    cwd=root,
                    capture_output=True,
                    check=False,
                ).returncode
                == 0
            )
        return commits[sha]

    return Tree(
        _rel_files(root),
        _just_recipes(root / "justfile"),
        _decision_index(root / "config" / "decisions.yaml"),
        resolves,
    )


def selftest() -> int:
    """Known-answer controls: one row that must land in EACH lane, and one that must land unplaced."""
    tree = Tree(
        files={
            "scripts/check_gate_oracle.py",
            "governance/evidence/receipt_20260101.json",
            "config/retention.yaml",
        },
        recipes={"health"},
        decisions={"BUG-200": ["D-1"]},
        commit_resolves=lambda sha: sha == "abc1234",
    )
    cases: tuple[tuple[str, dict, str], ...] = (
        (
            "a resolvable commit does NOT place a row in L1 - measured found-at marker (falsified control)",
            {"id": "BUG-100", "title": "measured at head abc1234, the tree was clean"},
            UNPLACED,
        ),
        (
            "an existing evidence receipt does NOT place a row in L1 - it falls through to work, where a reading of it happens",
            {"id": "BUG-101", "title": "found by governance/evidence/receipt_20260101.json"},
            "L4_work",
        ),
        (
            "an existing command target puts the row in L2",
            {"id": "BUG-102", "title": "run `python3 scripts/check_gate_oracle.py` and publish"},
            "L2_rail",
        ),
        (
            "an existing just recipe puts the row in L2",
            {"id": "BUG-103", "title": "just health already prints it"},
            "L2_rail",
        ),
        (
            "an ACTIVE decision naming the id puts the row in L3",
            {"id": "BUG-200", "title": "the class remedy is written"},
            "L3_class",
        ),
        (
            "an existing owning path puts the row in L4",
            {"id": "BUG-104", "title": "the floor in config/retention.yaml is copied"},
            "L4_work",
        ),
        (
            "nothing resolvable is UNPLACED, never guessed into L4",
            {"id": "BUG-105", "title": "vibes are off somewhere"},
            UNPLACED,
        ),
        (
            "a dead command path is NOT a rail - it must fall through",
            {"id": "BUG-106", "title": "run `python3 scripts/does_not_exist.py`"},
            UNPLACED,
        ),
        (
            "a dead path with no other evidence stays unplaced",
            {"id": "BUG-107", "title": "config/nothing/here.yaml is stale"},
            UNPLACED,
        ),
        (
            "the BODY places a row its summary cannot - the surface that did it is recorded",
            {
                "id": "BUG-108",
                "title": "vibes are off somewhere",
                "text": "## BUG-108\nrounded via config/retention.yaml\n",
            },
            "L4_work",
        ),
        (
            "a body with nothing resolvable in it does NOT rescue the row",
            {
                "id": "BUG-109",
                "title": "vibes",
                "text": "## BUG-109\nstill vibes, no path anywhere\n",
            },
            UNPLACED,
        ),
    )
    ok = 0
    for name, row, want in cases:
        got, code = assign(row, tree)
        good = got == want and code in CODES
        ok += good
        print(
            f"{'PASS' if good else 'FAIL'} {ok if good else '-'}/{len(cases)}  {name} -> {got} ({code})"
        )
    counts = split([row for _, row, _ in cases], tree)
    total = sum(len(v) for v in counts.values())
    inv = total == len(cases) and set(counts) == {*LANES, UNPLACED}
    print(
        f"{'PASS' if inv else 'FAIL'}       every row lands in exactly one lane ({total} of {len(cases)})"
    )
    #: L1 candidates are REPORTED, never assigned - and the marker itself is a known answer.
    markers: tuple[tuple[str, str, str], ...] = (
        (
            "a resolvable commit is reported as found_at.commit",
            "measured at head abc1234",
            "found_at.commit",
        ),
        (
            "an existing receipt is reported as found_at.receipt",
            "see governance/evidence/receipt_20260101.json",
            "found_at.receipt",
        ),
        ("nothing resolvable reports no marker", "vibes", ""),
    )
    cand_ok = 0
    for name, text, want in markers:
        got = _l1_marker(text, tree)
        good = got == want and (want == "" or want in L1_MARKERS)
        cand_ok += good
        print(
            f"{'PASS' if good else 'FAIL'} L1-candidate {cand_ok}/{len(markers)}  {name} -> {got or '(none)'}"
        )
    #: THE `bugs` CELL'S SHAPES (BUG-1367 limb b). A cell YAML quoted - `bugs: '[BUG-802, BUG-803]'` - arrives as a
    #: STRING that already looks like a list, and iterating it yields characters, so every id in it vanished from the
    #: L3 index with no output at all. The known answers are the shapes the live registry actually carries.
    shape_cases: tuple[tuple[str, object, list[str]], ...] = (
        ("a LIST cell is read member by member", ["BUG-802", "BUG-803"], ["BUG-802", "BUG-803"]),
        (
            "a QUOTED-FLOW cell (a string) is scanned, not iterated",
            "[BUG-802, BUG-803, BUG-792]",
            ["BUG-802", "BUG-803", "BUG-792"],
        ),
        ("a bare SCALAR cell is ONE id (the _supersedes_list precedent)", "BUG-815", ["BUG-815"]),
        ("a repeated id is declared ONCE", ["BUG-802", "BUG-802"], ["BUG-802"]),
        ("an absent cell declares nothing", None, []),
    )
    shape_ok = 0
    for i, (name, cell, want) in enumerate(shape_cases, start=1):
        got = _declared_bug_ids(cell)
        good = got == want
        shape_ok += good
        #: THE NUMBER IS THE CONTROL'S POSITION, not the running count of successes: a marker declared for a
        #: mutation has to be stable under that mutation, and a counter that reads 1/5 whenever the second control
        #: fails cannot be matched by a marker written before the mutation ran.
        print(f"{'PASS' if good else 'FAIL'} bug-cell {i}/{len(shape_cases)}  {name} -> {got}")
    #: EVERY BLOCK PER ID, NOT THE FIRST (BUG-1367 limb (c)). `setdefault` kept one block per id, so an amendment's
    #: body never reached a predicate - and an amendment is where a register puts its newest evidence. The fixture is
    #: the shape the real buglog carries: an opening block that names nothing the tree can resolve, then a second
    #: block naming an existing path, then (in the third control's fixture) a block naming an existing rail.
    two_blocks = (
        "## BUG-408 (MED, OPEN 2026-11-01) - the opening block resolves nothing\n"
        "vibes are off somewhere\n"
        "\n## BUG-408 (MED, PARTIALLY FIXED 2026-11-10) - the amendment names the surface\n"
        "the floor is copied from config/retention.yaml\n"
    )
    two_bodies = _bug_texts_from_buglog(two_blocks)
    amendment = {"id": "BUG-408", "title": "vibes", "text": two_bodies.get("BUG-408", "")}
    rail_after_path = (
        "## BUG-411 (MED, OPEN 2026-11-01) - the opening block names a path\n"
        "the floor is copied from config/retention.yaml\n"
        "\n## BUG-411 (MED, OPEN 2026-11-10) - the amendment names a runnable rail\n"
        "re-derive with `just health`\n"
    )
    neighbour = (
        "## BUG-409 (MED, OPEN 2026-11-01) - this id resolves nothing\n"
        "vibes\n"
        "\n## BUG-410 (MED, OPEN 2026-11-01) - a DIFFERENT bug names the surface\n"
        "the floor is copied from config/retention.yaml\n"
    )
    neighbour_bodies = _bug_texts_from_buglog(neighbour)
    body_cases = (
        (
            "a SECOND block's body reaches the reader - setdefault made it invisible",
            assign(amendment, tree)[0] == "L4_work",
        ),
        (
            "the FIRST block still LEADS, so the identity is met before the amendments",
            two_bodies.get("BUG-408", "").startswith("## BUG-408 (MED, OPEN 2026-11-01)"),
        ),
        (
            "precedence is untouched: a LATER block's rail outranks an EARLIER block's path",
            assign(
                {"id": "BUG-411", "title": "vibes", "text": _bug_texts_from_buglog(rail_after_path)["BUG-411"]},
                tree,
            )
            == ("L2_rail", "rail.just_recipe"),
        ),
        (
            "a neighbouring id's block does NOT leak into this one",
            assign(
                {"id": "BUG-409", "title": "vibes", "text": neighbour_bodies.get("BUG-409", "")}, tree
            )[0]
            == UNPLACED,
        ),
        (
            "an id with ONE block reads exactly as itself, join or no join",
            _bug_texts_from_buglog("## BUG-412 (MED, OPEN) - solo\nvibes\n")["BUG-412"]
            == "## BUG-412 (MED, OPEN) - solo\nvibes\n",
        ),
    )
    body_ok = 0
    for i, (name, good) in enumerate(body_cases, start=1):
        body_ok += good
        print(f"{'PASS' if good else 'FAIL'} bug-body {i}/{len(body_cases)}  {name}")
    #: EVERY RECIPE NAME A JUSTFILE DECLARES (BUG-1367 limb (e)). The old reader split each dedented line at its
    #: first colon and registered the whole left side, so a PARAMETERISED recipe was registered WITH its parameters
    #: and could never be matched by `JUST_RE`, which matches a bare name. All five answers below were computed by
    #: hand from the fixture, and the fifth is the LIVE invariant the defect was measured on.
    recipe_fixture = (
        "set shell := [\"bash\", \"-c\"]\n"
        "export PATH := \"/bin\" + \":\" + env_var_or_default(\"PATH\", \"\")\n"
        "# a comment with a colon: it declares nothing\n"
        "[no-exit-message]\n"
        "health:\n"
        "\tpython3 scripts/health.py --flag a:b\n"
        "research-ref *ARGS:\n"
        "born n=\"5\":\n"
    )
    recipes = _recipe_names(recipe_fixture)
    live_recipes = _just_recipes()
    recipe_cases = (
        (
            "a PARAMETERISED recipe registers its NAME, not its head",
            "research-ref" in recipes and "research-ref *ARGS" not in recipes,
        ),
        (
            "a DEFAULT-ARGUMENT recipe registers its name",
            "born" in recipes and 'born n="5"' not in recipes,
        ),
        (
            "an ASSIGNMENT is not a recipe - `name :=` sets a variable, `name:` declares",
            _recipe_names('set shell := ["bash"]\nexport PATH := "/bin")\n') == set(),
        ),
        (
            "an attribute, a comment and an INDENTED body line declare nothing",
            recipes == {"health", "research-ref", "born"},
        ),
        (
            "the REAL justfile registers only identifiers, and enough of them to be non-vacuous",
            len(live_recipes) >= JUSTFILE_RECIPE_FLOOR
            and all(IDENTIFIER_RE.match(name) for name in live_recipes),
        ),
    )
    recipe_ok = 0
    for i, (name, good) in enumerate(recipe_cases, start=1):
        recipe_ok += good
        print(f"{'PASS' if good else 'FAIL'} just-recipe {i}/{len(recipe_cases)}  {name}")
    #: THE RECEIPT FILENAME (BUG-1367 limb (d)). A bare DATE collides with itself, so a second run on the same day
    #: replaces the evidence for a published lane map. Every answer below is computed by hand.
    ev = EVIDENCE_DIR
    at_1407 = _receipt_path(ev, datetime(2026, 11, 9, 14, 7, 11), b"census-a")
    at_2200 = _receipt_path(ev, datetime(2026, 11, 9, 22, 0, 3), b"census-a")
    other_census = _receipt_path(ev, datetime(2026, 11, 9, 14, 7, 11), b"census-b")
    path_cases = (
        ("two runs on the same DAY are two files", at_1407 != at_2200),
        ("one clock reading over DIFFERENT census bytes is two files", at_1407 != other_census),
        ("the name carries the census digest", hashlib.sha256(b"census-a").hexdigest()[:8] in at_1407.name),
        ("the published prefix and extension are kept",
         at_1407.name.startswith("bug_lanes_") and at_1407.suffix == ".json"),
    )
    path_ok = 0
    for i, (name, good) in enumerate(path_cases, start=1):
        path_ok += good
        print(f"{'PASS' if good else 'FAIL'} receipt-path {i}/{len(path_cases)}  {name}")
    return 0 if (
        ok == len(cases)
        and inv
        and cand_ok == len(markers)
        and shape_ok == len(shape_cases)
        and body_ok == len(body_cases)
        and recipe_ok == len(recipe_cases)
        and path_ok == len(path_cases)
    ) else 1


def _receipt_path(evidence_dir: Path, stamp: datetime, census_bytes: bytes) -> Path:
    """The ONE definition of a lane receipt's FILENAME: a clock stamp plus the census identity (BUG-1367 limb d).

    WHY A BARE DATE IS NOT ENOUGH. The receipt is the evidence for a published lane map (D-3411), and
    `bug_lanes_<YYYYMMDD>.json` collides with itself: a second run on the same day silently REPLACES the first, so the
    reading a decision cites can be overwritten by an unrelated later run whose counts moved because rows were closed in
    between. Two runs a day is ORDINARY (the lane map is read after every bug block), which is what makes this a live
    data-loss path rather than a theoretical one.

    Why the census digest and not just a timestamp: it puts the reading's POPULATION into its own name, so a quoted count
    can always be traced to the exact census bytes it described — the convention `bench_preflight_<stamp>.json` already
    follows, and the same provenance key `config/decisions_summary.json` publishes as `source_sha256`.

    Args:
        evidence_dir: the directory the receipt is written into (governance/evidence/).
        stamp: the moment the reading was taken; the caller supplies the clock so this stays pure.
        census_bytes: the census document the reading was derived from.

    Returns:
        The receipt path, `bug_lanes_<YYYYMMDD_HHMMSS>_<census digest 8>.json`.
    """
    digest = hashlib.sha256(census_bytes).hexdigest()[:8]
    return evidence_dir / f"bug_lanes_{stamp:%Y%m%d_%H%M%S}_{digest}.json"


def main(argv: list[str] | None = None) -> int:
    """Report the split, or write the receipt. Counts always sum to the census open_n, or the run fails."""
    ap = argparse.ArgumentParser(
        description="The bug lane split, re-derived from the census (T-369)."
    )
    ap.add_argument(
        "--selftest", action="store_true", help="known-answer controls, one per lane plus unplaced"
    )
    ap.add_argument(
        "--receipt", action="store_true", help="write governance/evidence/bug_lanes_<stamp>_<census digest>.json"
    )
    args = ap.parse_args(argv)
    if args.selftest:
        return selftest()

    from datetime import date

    census = json.loads(CENSUS.read_text(encoding="utf-8"))
    bodies = _bug_bodies()
    open_rows = [
        dict(row, text=bodies.get(str(row.get("id"))) or "") for row in (census.get("open") or [])
    ]
    tree = live_tree()
    counts = split(open_rows, tree)
    open_n = int(census.get("open_n", -1))
    total = sum(len(v) for v in counts.values())

    print(f"census open_n {open_n} | assigned {total} | unplaced {len(counts[UNPLACED])}")
    for lane in (*LANES, UNPLACED):
        note = (
            "  (declared NOT machine-assignable - see L1_receipt in the module docstring)"
            if lane == "L1_receipt"
            else ""
        )
        print(f"  {lane:<11} {len(counts[lane]):>4}{note}")
    print("  " + ", ".join(f"{lane}={len(counts[lane])}" for lane in (*LANES, UNPLACED)))
    candidates = [(str(r["id"]), _l1_marker(_surface(r), tree)) for r in open_rows]
    candidates = [(i, marker) for i, marker in candidates if marker]
    print(
        f"L1 CANDIDATES (reported, never assigned): {len(candidates)} rows name a commit or a receipt - "
        "a found-at marker is not a fix, so each needs a reading, not a closure"
    )
    by_code: dict[str, int] = {}
    for lane in (*LANES, UNPLACED):
        for row in counts[lane]:
            by_code[row["code"]] = by_code.get(row["code"], 0) + 1
    print("codes: " + " | ".join(f"{c}={n}" for c, n in sorted(by_code.items())))
    for lane in (*LANES, UNPLACED):
        ids = [row["id"] for row in counts[lane]]
        print(
            f"\n{lane} ({len(ids)}): "
            + (", ".join(ids[:40]) + (" …" if len(ids) > 40 else "") if ids else "-")
        )

    if total != open_n:
        print(
            f"FAIL: the split accounts for {total} rows against a census open_n of {open_n} - "
            "a partition that does not sum to its population is not a reading",
            file=sys.stderr,
        )
        return 1

    if args.receipt:
        # BUG-1367 limb (d): the receipt's name and body both carry the CENSUS IDENTITY, read ONCE here so the name
        # and the counts inside it cannot describe two different documents.
        census_bytes = CENSUS.read_bytes()
        out = {
            "schema_version": "1",
            "authority": ["D-3411", "T-369"],
            "measured": date.today().isoformat(),
            "census_source_sha256_16": hashlib.sha256(census_bytes).hexdigest()[:16],
            "population": {
                "source": "governance/bug_status.json",
                "open_n": open_n,
                "assigned": total,
            },
            "lanes": {lane: counts[lane] for lane in (*LANES, UNPLACED)},
            "l1_candidates": [{"id": i, "marker": m} for i, m in candidates],
            "l1_note": "L1_receipt is declared NOT machine-assignable; two predicates were run and falsified (see the module docstring). Candidates are reported, never assigned.",
            "codes": CODES,
            "l1_markers": L1_MARKERS,
            "counts": {lane: len(counts[lane]) for lane in (*LANES, UNPLACED)},
        }
        # BUG-1367 limb (d): the filename carries the CLOCK too, because a bare date replaces the previous run's
        # receipt on a day with two readings — and a replaced receipt is the evidence for a published lane map
        # disappearing in silence.
        path = _receipt_path(EVIDENCE_DIR, datetime.now(), census_bytes)
        write_document(
            path,
            json.dumps(out, indent=1, sort_keys=False) + "\n",
            writer="scripts/check_bug_lanes.py",
            owned_keys={OWNED_ANY},
        )  #: crash-safe (C6) through the ONE sanctioned document writer, never path.write_text
        print(f"\nreceipt: {path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
