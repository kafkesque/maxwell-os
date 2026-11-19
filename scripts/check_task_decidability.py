#!/usr/bin/env python3
"""check_task_decidability.py — IS THIS ROW CLOSABLE BY A MACHINE, OR ONLY BY A RE-READING? (T-359)

MEASURED 2026-11-09, and it is the reason this file exists: of 77 live task rows, 8 name an EXISTING script path
and 4 an EXISTING just recipe in their `gate`; 65 name nothing at all. An undecidable gate is not a documentation
gap - it makes "is this done?" cost a re-reading of the repository, and it makes work that IS done look like work
that is not. Two MUST rows were found open this week while their own instruments already read GREEN (T-197:
59/59 concepts and 433/433 expectations, CLEAN; T-143: 71/71 fanout controls proving the shape its gate named).
Both were closable only because a reader recognised a command inside prose.

WHAT THIS RAIL ANSWERS, PER LIVE ROW, WITH ONE DECLARED CODE:
  decidable.command        the gate names a script path that EXISTS in the tree
  decidable.just_recipe    the gate names a just recipe declared in the justfile
  declared.<reason>        the row names no command but declares one of the three reasons (config/decidability.yaml)
  undecidable.no_command   neither - the row cannot be read closed by any instrument, only re-derived
An out-of-vocabulary reason is a FAULT, never an exemption: an excuse wearing a declared code's clothes is the
defect this rail exists to remove.

TWO INSTRUMENTS, TWO QUESTIONS (D-3273/D-3410). The BIRTH rule lives in `scripts/lib/decidability.py` and is
PURE (syntax only) because `gov_sync.task_faults_coded` is declared pure and an existence test there would make it
impure AND false-fault every fixture. The EXISTENCE question is asked HERE, against the tree, and this file is not
a pure oracle - it is a rail, and it is allowed to look.

SHRINK-ONLY, AND ON TWO AXES (D-3543). The ceilings are `config/decidability.yaml#ceiling.undecidable_max` (the
TOTAL) and `#ceiling.must_undecidable_max` (the LOAD-BEARING subset), and `ceiling_fault` is IMPORTED from
`scripts/check_gate_oracle.py` rather than re-implemented: one implementation of "a ceiling may only decrease" in
the tree, so the rails cannot drift apart on the rule that keeps them honest. Each run records what each axis
DECLARED, what it was HELD TO, and what it MEASURED, atomically (C6) in temp/ - three facts because two of them
wearing one number is BUG-1611.

WHY A SECOND AXIS AND NOT A SECOND RAIL (D-3543, MEASURED 2026-11-17). One undifferentiated count let the CHEAP
rows buy silence for the EXPENSIVE ones: 90 live rows were undecidable and 26 of them were MUST, and because
`no_command_reason` moves a row from `undecidable` to `declared` WITHOUT any instrument being built, declaring the
59 SHOULD and 5 WORTH rows would have taken the count to 26 - under the ceiling of 61, rail green - with 63% of the
live MUST population still uncheckable. That is a mute the total can never see, because it is a correct declaration
of the wrong population. A MUST row that no instrument can read closed is not a requirement, it is a wish, so the
load-bearing subset is governed on its own axis and may only fall.

SCOPE. It does NOT repair the 65 rows (D-3401 clause 2 forbids inventing a close condition nobody authored) and it
does not read prose for hints of completion (a keyword scan is a worklist, never a state reading).

Run:  python3 scripts/check_task_decidability.py            # the reading (exit 1 when RED)
      python3 scripts/check_task_decidability.py --receipt  # also writes governance/evidence/task_decidability_<date>.json
      python3 scripts/check_task_decidability.py --selftest # known-answer controls, pure
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import NamedTuple

ROOT = Path(__file__).resolve().parent.parent
REGISTER = ROOT / "config" / "task_register.yaml"
CFG = ROOT / "config" / "decidability.yaml"
JUSTFILE = ROOT / "justfile"
LIVE_STATES = frozenset({"open", "blocked", "doing"})
#: The one priority whose decidability is a CONTRACT rather than an aspiration (D-3543). Named once: the axis, its
#: config key and every control read this constant, so a second spelling of "the load-bearing priority" cannot appear.
MUST_PRIORITY = "MUST"
SKIP_DIRS = frozenset(
    {"archive", "books", "temp", "node_modules", "__pycache__", ".git", ".venv", "frozen"}
)

#: I001 is a false positive HERE and the reason is structural: the path bootstrap must run BEFORE the
#: first-party imports it enables, so isort cannot group them at the top of the file. Declared, not muted.
# ruff: noqa: I001
sys.path.insert(0, str(ROOT / "scripts"))
from check_gate_oracle import ceiling_fault  # noqa: E402 - the ONE implementation of the shrink-only rule
from lib.decidability import licensed_axes_worktree  # noqa: E402 - D-3557: the WORKING-TREE twin of the licence
from lib.write_guard import temp_beside  # noqa: E402 - BUG-1240: the ONE place a temp name is chosen (C6)
from lib import git_subject  # noqa: E402 - BUG-1575/D-3520: "is this path IN the index" has ONE home
from lib.decidability import (  # noqa: E402 - the ONE home of the vocabulary
    NEEDS_SUBJECT,
    REASONS,
    ceiling_licence_faults,
    command_targets,
    licence_for,
    raised_axes,
    first_target,
    names_command,
    reason_faults,
)

#: T-445/BUG-1582: the FOUR ceilings this rail enforces, each mapped to its declared home. The mapping is here and
#: not in the library because it is THIS rail's population (the gate oracle has one ceiling of its own, under
#: config/gate_oracle.yaml#commit_rail.tolerated_faults, and must not inherit this list).
AXIS_KEYPATHS: dict[str, str] = {
    "undecidable_max": "ceiling.undecidable_max",
    "must_undecidable_max": "ceiling.must_undecidable_max",
    "outstanding_max": "ceiling.outstanding_max",
    "must_outstanding_max": "ceiling.must_outstanding_max",
}
#: D-3557: the config this rail reads and the licence map inside it, named so the WORKING-TREE arm and the STAGED arm
#: cannot drift to two different files. Both are strings, so the numeric-literal audit (pipeline/config_audit.py)
#: has nothing to say about them.
CFG_REL: str = "config/decidability.yaml"
LICENCE_PATH: str = "ceiling_raise_licence"


def rel_files(root: Path = ROOT) -> set[str]:
    """Every repo-relative file outside SKIP_DIRS: the only existence evidence this rail may use."""
    out: set[str] = set()
    for path in root.rglob("*"):
        if path.is_file():
            rel = path.relative_to(root)
            if not SKIP_DIRS & set(rel.parts[:-1]):
                out.add(str(rel))
    return out


def just_recipes(path: Path = JUSTFILE) -> set[str]:
    """Recipe names declared in the justfile, so `just <name>` is a claim the file can confirm."""
    if not path.is_file():
        return set()
    return {
        line.split(":", 1)[0].strip()
        for line in path.read_text(encoding="utf-8").splitlines()
        if line and not line.startswith((" ", "\t", "#", "@")) and ":" in line
    }


def classify(
    row: dict, files: set[str], recipes: set[str], reasons: tuple[str, ...]
) -> tuple[str, str]:
    """The ONE verdict for a row: (category, declared code). Never a guess, never prose.

    ONLY THE INSTRUMENT THE GATE NAMES FIRST CAN PAY THE ROW (D-3548/BUG-1581). MEASURED 2026-11-17: T-5's gate is
    "python3 scripts/check_boot_calibration.py - RUN the resolver at engine boot (or on `just health`) so a fresh
    install calibrates itself". The instrument is the script; the recipe is a bracketed SIDE MENTION. `command_targets`
    returns both and the row was read as DECIDABLE because `just health` exists - a false green produced by a
    mention, which is the same defect as an excuse wearing a declared code's clothes, one population over. A row is
    paid by what it names FIRST, because that is what an author wrote down to be RUN.
    """
    reason = str(row.get("no_command_reason") or "")
    scripts, justs = command_targets(row.get("gate"))
    first = first_target(row.get("gate"))
    if first is not None:
        kind, name = first
        if kind == "script" and name in files:
            return "decidable", "decidable.command"
        if kind == "just" and name in recipes:
            return "decidable", "decidable.just_recipe"
    if reason:
        if reason in reasons:
            if reason in NEEDS_SUBJECT and not (scripts or justs):
                return "fault", "fault.reason_without_subject"
            return "declared", f"declared.{reason}"
        return "fault", "fault.reason_off_vocabulary"
    #: TWO MEANINGS, TWO CODES (D-3520 clause 2, measured 2026-11-15). A gate that NAMES a command the tree does
    #: not contain and a gate that names NOTHING are the same COUNT and different REPAIRS, and until this split they
    #: shared one sentence: "names no runnable command". MEASURED on the live register, that sentence was FALSE for
    #: T-433 and T-438 - both name the exact script they exist to create - so the rail told two authors to fix a
    #: defect neither had, while the tree's own ruling (check_gate_oracle: `gate_command_absent` is a NOTE, "a rail
    #: that faults a row for naming its own deliverable would teach the next author to stop naming it") already said
    #: the opposite. The COUNT is deliberately unchanged: a named-but-absent command is NOT an exemption (accepting
    #: it would let any row escape undecidability by naming a file it never writes), so it stays in the population
    #: the ceiling governs and it is the DECLARATION (`instrument_missing`) that moves it to `declared`.
    if scripts or justs:
        return "undecidable", "undecidable.instrument_absent"
    return "undecidable", "undecidable.no_command"


def undecidable_counts(verdicts: list[dict]) -> tuple[int, int]:
    """(TOTAL undecidable, undecidable rows whose priority is MUST) - the two numbers the two ceilings govern.

    ONE function so the report, the receipt, the state file and every control read the same arithmetic: a second
    spelling of "how many" is how two maxima of the same quantity begin to disagree (C12).
    """
    undecidable = [v for v in verdicts if v["category"] == "undecidable"]
    return len(undecidable), sum(1 for v in undecidable if str(v.get("priority") or "") == MUST_PRIORITY)


#: THE OWED POPULATION (D-3547). `classify` returns this code ONLY when a row declares `instrument_missing` AND names a
#: command the tree does not hold, so the code IS the population "instruments this register is waiting for". It EXPIRES
#: BY ITSELF: the day the named file exists, `classify` returns `decidable.command` and the row leaves with no edit -
#: which is what makes a ceiling on it safe to declare, and why it is not a second ledger of owed work.
OWED_CODE = "declared.instrument_missing"


def owed_counts(verdicts: list[dict]) -> tuple[int, int]:
    """(TOTAL owed instruments, owed rows whose priority is MUST) - the debt a DECLARATION brings on to the books."""
    owed = [v for v in verdicts if v["code"] == OWED_CODE]
    return len(owed), sum(1 for v in owed if str(v.get("priority") or "") == MUST_PRIORITY)


def outstanding_counts(verdicts: list[dict]) -> tuple[int, int]:
    """(TOTAL outstanding, MUST outstanding) = UNDECIDABLE + OWED, on each axis (D-3547).

    THE SUM IS THE ONE NUMBER A DECLARATION CANNOT MOVE, and that is the whole reason it exists. `no_command_reason`
    moves a row from `undecidable` to `declared.instrument_missing` without building anything, so a ceiling on EITHER
    addend alone can be paid by RELABELLING. MEASURED 2026-11-17: a verified triage of 82 rows had 67 ready to declare,
    which would have taken `undecidable` 67 -> 0 AND the load-bearing axis 22 -> 0 - both ceilings satisfied, rail
    green, ZERO instruments built. That is the BUG-1576 mute door one floor up: the same trick, a different population.
    The sum is 70 either way (67 + 3), so it is the number that only falls when an instrument is BUILT, a row CLOSES,
    or a prose gate names a command that already exists.
    """
    undecidable, undecidable_must = undecidable_counts(verdicts)
    owed, owed_must = owed_counts(verdicts)
    return undecidable + owed, undecidable_must + owed_must


INFLOW_RESIDUAL = (
    "STRUCTURE, NOT TRUTH: this answers whether a row that ENTERS the register is decidable at the same grain the "
    "birth gate asks, and whether a row that changes LOSES a command it had. It cannot ask whether a DECLARED "
    "reason is TRUE - nothing in this tree can, because the three reasons name a human word, a third party or a "
    "missing instrument, and only the owner can witness the first two. A row that ADDS a declaration to a row that "
    "already named a live command is therefore not refused here: that is a false declaration, the class the "
    "shrink-only ceiling counts. The population is every staged config/task_register.yaml that differs from HEAD."
)


def inflow_faults(
    staged: list[dict], head: list[dict], reasons: tuple[str, ...] = REASONS
) -> tuple[list[str], dict[str, int]]:
    """THE INFLOW WATCHMAN — every row that ENTERS the register must pass the birth gate, and none may LOSE its command.

    WHY THIS EXISTS (D-3521, measured 2026-11-15). `scripts/task_register.py` refuses an undecidable row AT BIRTH,
    and a live probe on 2026-11-15 proved it still does. MEASURED anyway: 32 of the 94 undecidable live rows were
    born AFTER that gate landed on 2026-11-09 - so they did not enter through the writer. The register has a SECOND
    route (the editor) and NOTHING asked it the birth question, so the gate was real for the writer and invisible
    for the file. That is D-3518's shape exactly: a correction must be a deterministic check in the seat where the
    defect is born, and this defect is born at the COMMIT, not at the call.

    TWO QUESTIONS, BOTH ABOUT THE DELTA AND NEITHER ABOUT THE CORPUS:
      * a row whose id is ABSENT from HEAD is NEW, and its gate must name a command or declare one of the three
        reasons - asked through the same PURE predicate the birth gate asks (`lib.decidability.reason_faults`), so
        the two can never disagree about what "undecidable" means (C12/T-425);
      * a row present in BOTH must not MOVE from a command gate to a prose gate. A repair route that can narrow a
        gate is, by construction, a route that could also launder one, so the direction that ADDS debt is refused
        here and the direction that PAYS it stays free. It is a COMPARISON and not a re-reading, so it never
        punishes the 94 rows this session inherited.

    The corpus is deliberately out of scope: re-reading 120 live rows at every commit would re-make the ceiling's
    judgement in a second place and would make any commit that touches the register pay for debt it did not create.
    `--staged` answers "did THIS commit let a row in that no instrument can read?" and nothing else.
    """
    out: list[str] = []
    head_by_id = {str(r.get("id")): r for r in head}
    counts = {"new": 0, "changed": 0, "quiet": 0}
    for row in staged:
        tid = str(row.get("id"))
        pre = head_by_id.get(tid)
        if pre is None:
            counts["new"] += 1
            for fault in reason_faults(row):
                out.append(f"NEW row {tid} would enter the register " + fault)
            continue
        counts["changed"] += 1
        if str(pre.get("gate") or "") == str(row.get("gate") or ""):
            counts["quiet"] += 1
            continue
        had, has = names_command(pre.get("gate")), names_command(row.get("gate"))
        declared = str(row.get("no_command_reason") or "") in reasons
        if had and not has and not declared:
            out.append(
                f"{tid} LOSES its command: the gate named a runnable target at HEAD and now names none, with no "
                "declared reason - a repair may pay debt and may never create it, because the same narrowing route "
                "serves both directions (D-3521)"
            )
    return out, counts


class Staged(NamedTuple):
    """What the INDEX holds for the register: the rows, a NAMED reason it cannot be read, or NO SUBJECT.

    Three arms, kept apart on purpose (D-3520 clause 1). `rows is None` is a REFUSAL (unreadable or unparseable);
    `in_index is False` is QUIET (the register is simply not in this commit) and is NEVER collapsed into a refusal.
    """

    rows: list[dict] | None
    why: str
    in_index: bool


def staged_rows(path: str = "config/task_register.yaml",
                present: Callable[[str], bool] = git_subject.in_index) -> Staged:
    """The staged copy of the register, or a NAMED reason it cannot be read. Never an empty list as a stand-in.

    D-3520 clause 1 names THREE degenerate arms and this function answers all three: NOT IN THE INDEX is NO SUBJECT
    (asked of git, never inferred from a failed read), while UNREADABLE and UNPARSEABLE are REFUSALS. MEASURED
    2026-11-17 (BUG-1575): the third arm was documented in this docstring and never implemented, so `git show
    :<path>` answered "exists on disk, but not in the index" and this rail refused the FIRST commit of a fresh
    repository - the one legitimate case the write boundary exists to ACCEPT (BUG-574 class) - for sixteen commits,
    invisibly, because the instrument that reports on the boundary printed only the note that preceded the refusal.
    """
    import subprocess

    import yaml

    if not present(path):
        return Staged([], "", False)
    proc = subprocess.run(
        ["git", "show", ":" + path], cwd=str(ROOT), capture_output=True, text=True
    )
    if proc.returncode != 0:
        return Staged(None, f"the INDEX copy of {path} could not be read ({proc.stderr.strip()[:200]})", True)
    try:
        doc = yaml.safe_load(proc.stdout) or {}
    except yaml.YAMLError as exc:
        return Staged(None, f"the INDEX copy of {path} did not parse ({exc})", True)
    return Staged(list(doc.get("tasks") or []), "", True)


def head_rows(path: str = "config/task_register.yaml") -> tuple[list[dict] | None, str]:
    """The HEAD copy — the PRE-IMAGE of the commit. A missing HEAD copy is a new file and CEDES; a broken one refuses."""
    import subprocess

    import yaml

    exists = subprocess.run(
        ["git", "cat-file", "-e", f"HEAD:{path}"], cwd=str(ROOT), capture_output=True
    )
    if exists.returncode != 0:
        return [], ""  #: asked of git, never inferred from an empty read (D-3520 clause 3)
    proc = subprocess.run(
        ["git", "show", f"HEAD:{path}"], cwd=str(ROOT), capture_output=True, text=True
    )
    if proc.returncode != 0:
        return None, f"the HEAD copy of {path} could not be read ({proc.stderr.strip()[:200]})"
    try:
        doc = yaml.safe_load(proc.stdout) or {}
    except yaml.YAMLError as exc:
        return None, f"the HEAD copy of {path} did not parse ({exc})"
    return list(doc.get("tasks") or []), ""


def selftest() -> int:
    """Known-answer controls: one per category, one off-vocabulary reason, and the shrink-only rule."""
    files = {"scripts/check_repo_integrity.py"}
    recipes = {"health"}
    cases: tuple[tuple[str, dict, str, str], ...] = (
        (
            "a gate naming an EXISTING script is decidable",
            {"gate": "run `python3 scripts/check_repo_integrity.py`"},
            "decidable",
            "decidable.command",
        ),
        (
            "a gate naming an EXISTING just recipe is decidable",
            {"gate": "just health prints it"},
            "decidable",
            "decidable.just_recipe",
        ),
        (
            "a gate naming a DEAD path is NOT decidable - existence is the rail's question",
            {"gate": "run `python3 scripts/does_not_exist.py`"},
            "undecidable",
            "undecidable.instrument_absent",
        ),
        (
            "a gate naming a DEAD path and DECLARING its reason is declared, not undecidable - the repair the message names",
            {"gate": "run `python3 scripts/does_not_exist.py`", "no_command_reason": "instrument_missing"},
            "declared",
            "declared.instrument_missing",
        ),
        (
            "a row declaring one of the three reasons is DECLARED, not undecidable",
            {"gate": "none", "no_command_reason": "word_owed"},
            "declared",
            "declared.word_owed",
        ),
        (
            "an instrument_missing row that NAMES its instrument is DECLARED - and self-expires the day it exists",
            {"gate": "run `python3 scripts/should_exist_someday.py`", "no_command_reason": "instrument_missing"},
            "declared",
            "declared.instrument_missing",
        ),
        (
            "an instrument_missing row that names NO instrument is a FAULT - a subjectless declaration cannot expire",
            {"gate": "a command that prints every module over the cap", "no_command_reason": "instrument_missing"},
            "fault",
            "fault.reason_without_subject",
        ),
        (
            "an OUT-OF-VOCABULARY reason is a FAULT, never an exemption",
            {"gate": "none", "no_command_reason": "because"},
            "fault",
            "fault.reason_off_vocabulary",
        ),
        (
            "a row with no gate and no reason is undecidable",
            {"gate": ""},
            "undecidable",
            "undecidable.no_command",
        ),
    )
    ok = 0
    for name, row, want_cat, want_code in cases:
        cat, code = classify(row, files, recipes, REASONS)
        good = (cat, code) == (want_cat, want_code)
        ok += good
        print(f"{'PASS' if good else 'FAIL'} {ok}/{len(cases)}  {name} -> {cat} ({code})")
    shrink = (
        ceiling_fault(65, 65, 65) == ""
        and ceiling_fault(65, 66, 65) != ""
        and ceiling_fault(66, 65, 65) != ""
    )
    print(
        f"{'PASS' if shrink else 'FAIL'} +1  shrink-only: a ceiling may fall, be met, or be exceeded - never raised"
    )
    vocab = set(REASONS) == {"word_owed", "third_party_owed", "instrument_missing"}
    print(
        f"{'PASS' if vocab else 'FAIL'} +1  the vocabulary is CLOSED at three reasons (no fourth)"
    )
    #: D-3521's INFLOW controls. SIX arms, and the last two are the reason this is a comparison: the check must be
    #: SEEN to refuse the defect (a prose row entering, a command leaving) and SEEN to stay quiet on the repair
    #: (a prose row that gains a command). A one-directional control would certify a guard that refuses everything.
    inflow_cases: tuple[tuple[str, list[dict], list[dict], bool], ...] = (
        ("INFLOW: an unchanged row is QUIET", [{"id": "T-1", "gate": "none"}], [{"id": "T-1", "gate": "none"}], False),
        (
            "INFLOW: a NEW prose row is REFUSED (the defect that entered 32 times)",
            [{"id": "T-2", "gate": "it will be obvious"}],
            [],
            True,
        ),
        (
            "INFLOW: a NEW row naming a command is ADMITTED",
            [{"id": "T-2", "gate": "run `python3 scripts/check_repo_integrity.py`"}],
            [],
            False,
        ),
        (
            "INFLOW: a NEW row DECLARING its reason is ADMITTED (the lawful form of the same row)",
            [{"id": "T-2", "gate": "none", "no_command_reason": "word_owed"}],
            [],
            False,
        ),
        (
            "INFLOW: a NEW row declaring an OFF-VOCABULARY reason is REFUSED",
            [{"id": "T-2", "gate": "none", "no_command_reason": "because"}],
            [],
            True,
        ),
        (
            "INFLOW: a row that LOSES its command is REFUSED (the laundering direction of the repair route)",
            [{"id": "T-3", "gate": "it will be obvious"}],
            [{"id": "T-3", "gate": "run `python3 scripts/check_repo_integrity.py`"}],
            True,
        ),
        (
            "INFLOW: a prose row that GAINS a command is QUIET (paying debt is never punished - BUG-457)",
            [{"id": "T-3", "gate": "run `python3 scripts/check_repo_integrity.py`"}],
            [{"id": "T-3", "gate": "it will be obvious"}],
            False,
        ),
    )
    inflow_ok = 0
    for name, staged, head, want_fault in inflow_cases:
        got = len(inflow_faults(staged, head, REASONS)[0])
        good = (got > 0) == want_fault
        inflow_ok += good
        print(f"{'PASS' if good else 'FAIL'} {inflow_ok}/{len(inflow_cases)}  {name} -> {got} fault(s)")    #: D-3523/BUG-1507 + BUG-1611: THE MEMORY'S ARMS. The original defect was a BRANCH (write only when compliant),
    #: so the control must drive the branch and not only the payload (D-3520 clause 4 - nine pure controls passed
    #: while the wrapper was fail-open). THREE arms are the point: a RED run still RECORDS the observation, a RED run
    #: does NOT adopt a ceiling it moved UP, and a run that lowered its ceiling adopts it even while red.
    red = json.loads(
        state_payload(
            previous=61,
            ceiling=61,
            observed=94,
            compliant=False,
            day="2026-11-15",
            must_previous=26,
            must_ceiling=26,
            must_observed=28,
            must_compliant=False,
        )
    )
    green = json.loads(
        state_payload(
            previous=61,
            ceiling=58,
            observed=58,
            compliant=True,
            day="2026-11-16",
            must_previous=26,
            must_ceiling=25,
            must_observed=25,
            must_compliant=True,
        )
    )
    fresh = json.loads(
        state_payload(
            previous=None,
            ceiling=61,
            observed=94,
            compliant=False,
            day="2026-11-15",
            must_previous=None,
            must_ceiling=26,
            must_observed=26,
            must_compliant=True,
        )
    )
    lowered = json.loads(
        state_payload(
            previous=64,
            ceiling=63,
            observed=65,
            compliant=False,
            day="2026-11-16",
            must_previous=26,
            must_ceiling=26,
            must_observed=26,
            must_compliant=True,
        )
    )
    memory_cases: tuple[tuple[str, bool], ...] = (
        (
            "MEMORY: a RED run still RECORDS the observation it saw (the whole of BUG-1507)",
            red["observed"] == 94 and red["observed_at"] == "2026-11-15" and red["compliant"] is False,
        ),
        (
            "MEMORY: a RED run does NOT adopt a ceiling it moved UP - the fix may not disarm the ceiling",
            red["baseline"] == 61 and red["ceiling"] == 61,
        ),
        (
            "MEMORY: a GREEN run adopts the declaration, so the baseline follows the ceiling that was agreed",
            green["baseline"] == 58 and green["ceiling"] == 58 and green["observed"] == 58,
        ),
        (
            "MEMORY: a first-ever run invents no baseline and keeps the observation",
            fresh["baseline"] == 61 and fresh["observed"] == 94,
        ),
        (
            "MEMORY: a ceiling LOWERED on a RED run is still adopted - lowering can never mute a rail",
            lowered["baseline"] == 63 and lowered["observed"] == 65,
        ),
        (
            "TREND: the sentence names the DIRECTION, which the old file could never give",
            "UP 33" in observed_delta(61, 94)
            and "DOWN 3" in observed_delta(61, 58)
            and "first observation" in observed_delta(None, 9),
        ),
    )
    memory_ok = 0
    for name, good in memory_cases:
        memory_ok += good
        print(f"{'PASS' if good else 'FAIL'} {memory_ok}/{len(memory_cases)}  {name}")
    #: BUG-1611 (MEASURED 2026-11-19): THE SELF-PERPETUATING CEILING. The rail wrote its pre-image from the last
    #: COMPLIANT observation while the RAISE arm was itself what turned the run red, so a ceiling lawfully declared at
    #: 63 with debt at 62 froze the pre-image at 62 for ever. These four controls are the acceptance criteria the
    #: buglog names, and each one FAILS on the old code: (a) the recorded triple is no longer a raise, (b) an unpaid
    #: raise is still refused AND still not adopted, (c) two runs over an unchanged population yield ONE state, and
    #: (d) the licensed door still opens while the breach arm still bites.
    deadlock_old = {"undecidable": 62, "ceiling": 63, "observed": 63, "compliant": False}
    deadlock_pre = read_baseline(deadlock_old)
    deadlock = json.loads(
        state_payload(
            63,
            63,
            63,
            True,
            "2026-11-19",
            must_previous=15,
            must_ceiling=15,
            must_observed=15,
            must_compliant=True,
            outstanding_previous=deadlock_pre,
            outstanding_ceiling=63,
            outstanding_observed=63,
            outstanding_compliant=ceiling_fault(63, 63, deadlock_pre) == "",
        )
    )
    unpaid = json.loads(
        state_payload(
            63,
            63,
            63,
            True,
            "2026-11-19",
            must_previous=15,
            must_ceiling=15,
            must_observed=15,
            must_compliant=True,
            outstanding_previous=63,
            outstanding_ceiling=64,
            outstanding_observed=63,
            outstanding_compliant=False,
        )
    )
    paid = json.loads(
        state_payload(
            63,
            63,
            63,
            True,
            "2026-11-19",
            must_previous=15,
            must_ceiling=15,
            must_observed=15,
            must_compliant=True,
            outstanding_previous=63,
            outstanding_ceiling=64,
            outstanding_observed=64,
            outstanding_compliant=True,
        )
    )
    deadlock_cases: tuple[tuple[str, bool], ...] = (
        (
            "BUG-1611: reading the RECORDED deadlock makes the axis compliant - a ceiling that never moved is not a raise",
            deadlock_pre == 63
            and ceiling_verdicts(Axis("outstanding: ", 63, 63, deadlock_pre)) == ""
            and deadlock["outstanding"]
            == {"ceiling": 63, "baseline": 63, "observed": 63, "compliant": True},
        ),
        (
            "BUG-1611: the OLD triple really did deadlock under the OLD pre-image - the control can fail",
            ceiling_verdicts(Axis("outstanding: ", 63, 63, deadlock_old["undecidable"])) != ""
            and "RAISED to 63" in ceiling_verdicts(Axis("outstanding: ", 63, 63, deadlock_old["undecidable"])),
        ),
        (
            "BUG-1611: an UNPAID raise is still REFUSED, and the refused number is not adopted as the baseline",
            "RAISED to 64" in ceiling_verdicts(Axis("outstanding: ", 64, 63, 63))
            and unpaid["outstanding"]["baseline"] == 63,
        ),
        (
            "BUG-1611: two runs over an UNCHANGED population write ONE state - the fault cannot be self-perpetuating",
            state_payload(
                63, 63, 63, True, "2026-11-19",
                must_previous=15, must_ceiling=15, must_observed=15, must_compliant=True,
                outstanding_previous=deadlock["outstanding"]["baseline"],
                outstanding_ceiling=63,
                outstanding_observed=63,
                outstanding_compliant=False,
            )
            == state_payload(
                63, 63, 63, True, "2026-11-19",
                must_previous=15, must_ceiling=15, must_observed=15, must_compliant=True,
                outstanding_previous=deadlock["outstanding"]["baseline"],
                outstanding_ceiling=63,
                outstanding_observed=63,
                outstanding_compliant=False,
            ),
        ),
        (
            "BUG-1611: a LICENSED raise is adopted by the baseline (D-3557's paid door still opens)",
            paid["outstanding"] == {"ceiling": 64, "baseline": 64, "observed": 64, "compliant": True},
        ),
        (
            "BUG-1611: the OLD file's `ceiling` key is read as the baseline, so the repair lands without an edit",
            read_baseline({"undecidable": 62, "ceiling": 63, "observed": 63, "compliant": False}) == 63,
        ),
    )
    deadlock_ok = 0
    for name, good in deadlock_cases:
        deadlock_ok += good
        print(f"{'PASS' if good else 'FAIL'} {deadlock_ok}/{len(deadlock_cases)}  {name}")
    #: BUG-1575 / D-3520 clause 1: THE THIRD ARM. The presence question is INJECTED so the arm is driven without a
    #: repository: an ABSENT register must answer NO SUBJECT, and it must NOT answer with a refusal reason (the
    #: collision of the two is the whole defect). A control that only reads the live index cannot fire on a fresh
    #: repository, and a fresh repository's first commit is the case that was refused.
    absent, live = staged_rows(present=lambda _: False), staged_rows()
    subject_cases: tuple[tuple[str, bool], ...] = (
        (
            "SUBJECT: a register ABSENT from the index is NO SUBJECT - empty rows, no refusal reason",
            absent.rows == [] and absent.in_index is False and absent.why == "",
        ),
        (
            "SUBJECT: an absent register is NOT an unreadable one (the collision BUG-1575 shipped)",
            absent.rows is not None and not absent.why,
        ),
        (
            "SUBJECT: the LIVE index answers the presence question YES, so this rail still judges inflow",
            live.in_index is True and live.rows is not None,
        ),
    )
    subject_ok = 0
    for name, good in subject_cases:
        subject_ok += good
        print(f"{'PASS' if good else 'FAIL'} {subject_ok}/{len(subject_cases)}  {name}")
    #: T-445/BUG-1582: THE LICENCE ARMS. Five controls, because the guard is directional and the dangerous arm is the
    #: SILENT one: a raise must be refused with no licence, accepted with a decision this commit ADDS, refused with a
    #: STALE licence (an id that already existed at HEAD would license every later raise for free), and a FALL must
    #: never be reported as a rise (a guard that fires on a lawful shrink is a guard a reader learns to ignore).
    head_map = {"outstanding_max": 69, "undecidable_max": 0}
    licence_cases: tuple[tuple[str, bool], ...] = (
        (
            "LICENCE: a RAISE with no licence is REFUSED",
            not licence_for("outstanding_max", {}, {"D-9"})[0],
        ),
        (
            "LICENCE: a raise licensed by a decision this commit ADDS is ACCEPTED",
            licence_for("outstanding_max", {"outstanding_max": "D-9"}, {"D-9"})[0],
        ),
        (
            "LICENCE: a STALE licence (the id already existed at HEAD) licenses NOTHING",
            not licence_for("outstanding_max", {"outstanding_max": "D-9"}, set())[0],
        ),
        (
            "LICENCE: only the RAISED axis is reported - a FALL is lawful and silent",
            raised_axes(head_map, {"outstanding_max": 70, "undecidable_max": 0})
            == [("outstanding_max", 69, 70)],
        ),
        (
            "LICENCE: an UNCHANGED ceiling raises nothing",
            raised_axes(head_map, dict(head_map)) == [],
        ),
        #: D-3557: THE READING ARM. The five above decide whether a raise is PAID; these three decide what a PAID
        #: raise does to the READER, and they exist because the first live use of the licence proved the reader
        #: refused it: D-3556 wired the licence into the COMMIT BOUNDARY only, so the runtime arm compared the new
        #: ceiling against a pre-image that a paid raise could never advance - so the raise froze one below it and the
        #: rail stayed red for ever on a move the tree had just authorised. BUG-1611 found the same freeze with no
        #: licence involved at all; the baseline repair closes both. The dangerous arm is the SECOND one: a licence
        #: must buy the RAISE and never the BREACH, or it would waive both rules at once.
        (
            "LICENCE: a RAISE whose observation MEETS the new ceiling is QUIET once licensed",
            ceiling_verdicts(Axis("", 70, 70, 69, licensed=True)) == "",
        ),
        (
            "LICENCE: the SAME raise with the observation ABOVE the ceiling is still a BREACH",
            ceiling_verdicts(Axis("", 70, 71, 69, licensed=True)) != "",
        ),
        (
            "LICENCE: the SAME raise is REFUSED when the axis is NOT licensed (the guard is directional)",
            ceiling_verdicts(Axis("", 70, 70, 69, licensed=False)) != "",
        ),
    )
    licence_ok = 0
    for name, good in licence_cases:
        licence_ok += good
        print(f"{'PASS' if good else 'FAIL'} {licence_ok}/{len(licence_cases)}  {name}")
    #: D-3543: THE SECOND AXIS, and the THIRD arm below is the whole reason it exists. The mute the total can never
    #: see is not a wrong number, it is a CORRECT declaration of the wrong population: `no_command_reason` moves a row
    #: from `undecidable` to `declared` without any instrument being built, so declaring 59 SHOULD and 5 WORTH rows
    #: takes 90 to 26 - under a ceiling of 61, rail green - with 63% of the live MUST population still uncheckable.
    cheap_declared = [
        {"id": "T-1", "category": "declared", "code": "declared.instrument_missing", "priority": "SHOULD"},
        {"id": "T-2", "category": "declared", "code": "declared.third_party_owed", "priority": "SHOULD"},
        {
            "id": "T-3",
            "category": "undecidable",
            "code": "undecidable.no_command",
            "priority": MUST_PRIORITY,
        },
    ]
    cheap_open = [
        {"id": "T-1", "category": "undecidable", "code": "undecidable.no_command", "priority": "SHOULD"},
        {"id": "T-2", "category": "undecidable", "code": "undecidable.no_command", "priority": "WORTH"},
        {
            "id": "T-3",
            "category": "undecidable",
            "code": "undecidable.no_command",
            "priority": MUST_PRIORITY,
        },
    ]
    must_cases: tuple[tuple[str, bool], ...] = (
        (
            "MUST AXIS: a load-bearing breach is REFUSED, and the sentence NAMES the axis an author must repair",
            "MUST rows:" in ceiling_verdicts(Axis("", 61, 90, 90), Axis("MUST rows: ", 26, 27, 26)),
        ),
        (
            "MUST AXIS: declaring the cheap rows pays the TOTAL and NEVER the load-bearing axis - the mute door",
            undecidable_counts(cheap_open) == (3, 1) and undecidable_counts(cheap_declared) == (1, 1),
        ),
        (
            "MUST AXIS: a total breach ALONE keeps the pre-D-3543 sentence byte-identical (no reader breaks)",
            ceiling_verdicts(Axis("", 61, 90, 90), Axis("MUST rows: ", 26, 26, 26))
            == "90 fault(s) exceed the declared ceiling of 61",
        ),
        (
            "MUST AXIS: the load-bearing ceiling is SHRINK-ONLY like the total - 26 -> 30 is refused as a RAISE",
            #: THE FIXTURE IS ISOLATED ON PURPOSE. It read Axis("", 61, 26, 26) + Axis("MUST rows: ", 30, 26, 26),
            #: and once ZERO-SLACK was added the observed 26 under a ceiling of 30 made the sentence non-empty for a
            #: SECOND reason - so the control would have passed with the RAISE arm deleted, which is a control that
            #: cannot fail and therefore proves nothing. `30 over a previous 26 with the observation AT the ceiling`
            #: isolates the one arm it names, and the assertion names the sentence rather than its emptiness.
            "RAISED to 30" in ceiling_verdicts(Axis("", 61, 61, 61), Axis("MUST rows: ", 30, 30, 26)),
        ),
        (
            "MUST AXIS: both axes compliant is SILENT - the second axis cannot invent a fault",
            ceiling_verdicts(Axis("", 61, 61, 61), Axis("MUST rows: ", 26, 26, 26)) == "",
        ),
        (
            "MUST AXIS: the payload carries the load-bearing baseline, and only a compliant or LOWERING run adopts one",
            red["must"]["baseline"] == 26
            and red["must"]["observed"] == 28
            and red["must"]["compliant"] is False
            and green["must"]["baseline"] == 25,
        ),
        (
            "MUST AXIS: a MUST row that NAMES an existing command stops being counted on either axis",
            undecidable_counts(
                [
                    {
                        "id": "T-1",
                        "category": "decidable",
                        "code": "decidable.command",
                        "priority": MUST_PRIORITY,
                    }
                ]
            )
            == (0, 0),
        ),
    )
    must_ok = 0
    for name, good in must_cases:
        must_ok += good
        print(f"{'PASS' if good else 'FAIL'} {must_ok}/{len(must_cases)}  {name}")
    #: D-3551/BUG-1584 (2026-11-17): ZERO SLACK, AND THE REASON IT NEEDS CONTROLS RATHER THAN A COMMENT. The rule was
    #: learned by being charged one run LATE at commit 8b49ca7d: the act that BUILT T-408's instrument took outstanding
    #: 70 -> 69, the commit-boundary run recorded 69 and PASSED, and the next run refused the declaration it had just
    #: been given. A fault that arrives after the act that earned it is a fault the author cannot act on, so the arm
    #: that charges it must be SEEN to fire in the run that measures the fall.
    slack_cases: tuple[tuple[str, bool], ...] = (
        (
            "SLACK: a ceiling left ABOVE its measurement is a FAULT, and it NAMES the number to shrink to",
            "SLACK" in slack_verdict(Axis("outstanding: ", 70, 69, 70))
            and "shrink it to 69" in slack_verdict(Axis("outstanding: ", 70, 69, 70)),
        ),
        (
            "SLACK: a ceiling AT its measurement is SILENT - zero slack is the doctrine, never a fault",
            slack_verdict(Axis("", 69, 69, 69)) == "" and slack_verdict(Axis("MUST outstanding: ", 22, 22, 22)) == "",
        ),
        (
            "SLACK: a BREACH is not slack - the two directions of a wrong ceiling stay distinct",
            slack_verdict(Axis("", 61, 90, 90)) == "" and "SLACK" not in ceiling_verdicts(Axis("", 61, 90, 90)),
        ),
        (
            "SLACK: the state at 8b49ca7d is REFUSED by the combined fold - the exact defect this arm exists for",
            "SLACK" in ceiling_verdicts(
                Axis("", 0, 0, 0),
                Axis("MUST rows: ", 0, 0, 0),
                Axis("outstanding: ", 70, 69, 70),
                Axis("MUST outstanding: ", 23, 22, 23),
            ),
        ),
        (
            "SLACK: a HEALTHY state stays silent, so the new arm cannot invent a red on a compliant tree",
            ceiling_verdicts(
                Axis("", 0, 0, 0),
                Axis("MUST rows: ", 0, 0, 0),
                Axis("outstanding: ", 69, 69, 69),
                Axis("MUST outstanding: ", 22, 22, 22),
            )
            == "",
        ),
    )
    slack_ok = 0
    for name, good in slack_cases:
        slack_ok += good
        #: LABEL BEFORE COUNT, the convention the column-resolver rail established (D-3550): a mutation marker must be
        #: verbatim AND stable, so a marker that carries "1/5" breaks the day a sixth slack control is added - and the
        #: older groups here print count-first, which is why their markers carry a number this one does not.
        print(f"{'PASS' if good else 'FAIL'} {name}  ({slack_ok}/{len(slack_cases)})")
    #: D-3547: THE OUTSTANDING AXES, and the control that matters is the INVARIANCE one. MEASURED 2026-11-17: with 67
    #: rows verified and ready to declare, a lawful payment would have taken `undecidable` 67 -> 0 AND the MUST axis
    #: 22 -> 0 - both ceilings satisfied, rail green, ZERO instruments built. That is the BUG-1576 mute door one floor
    #: up: same trick, different population. The sum cannot be moved by relabelling, which is the property under test.
    declaration_act = [
        {"id": "T-1", "category": "declared", "code": OWED_CODE, "priority": MUST_PRIORITY},
        {"id": "T-2", "category": "declared", "code": OWED_CODE, "priority": "SHOULD"},
        {"id": "T-3", "category": "declared", "code": "declared.word_owed", "priority": "SHOULD"},
    ]
    #: THE SAME THREE ROWS as `cheap_open`, declared as OWED instead of undecided - the exact transformation a
    #: payment makes, and the one the invariance control below is built on.
    all_owed = [
        {"id": "T-1", "category": "declared", "code": OWED_CODE, "priority": "SHOULD"},
        {"id": "T-2", "category": "declared", "code": OWED_CODE, "priority": "WORTH"},
        {"id": "T-3", "category": "declared", "code": OWED_CODE, "priority": MUST_PRIORITY},
    ]
    outstanding_cases: tuple[tuple[str, bool], ...] = (
        (
            "OUTSTANDING: the sum counts BOTH addends - undecidable AND owed",
            outstanding_counts(cheap_open + declaration_act) == (5, 2),
        ),
        (
            "OUTSTANDING: DECLARING every undecidable row pays NOTHING - the sum is identical before and after",
            outstanding_counts(cheap_open) == outstanding_counts(all_owed) == (3, 1),
        ),
        (
            "OUTSTANDING: a declaration moves a row BETWEEN the addends and the total does not notice",
            undecidable_counts(cheap_open)[0] == 3
            and owed_counts(cheap_open)[0] == 0
            and undecidable_counts(all_owed)[0] == 0
            and owed_counts(all_owed)[0] == 3,
        ),
        (
            "OUTSTANDING: BUILDING the instrument is the only thing that lowers it - the row leaves both addends",
            outstanding_counts(
                [
                    {"id": "T-1", "category": "decidable", "code": "decidable.command", "priority": MUST_PRIORITY},
                    {"id": "T-2", "category": "declared", "code": OWED_CODE, "priority": "SHOULD"},
                ]
            )
            == (1, 0),
        ),
        (
            "OUTSTANDING: the word/third-party declarations are NOT owed instruments - they are not this axis",
            owed_counts(declaration_act) == (2, 1),
        ),
        (
            "OUTSTANDING: a breach NAMES its axis, so a human knows WHICH population owes",
            "outstanding:" in ceiling_verdicts(Axis("", 70, 70, 70), Axis("outstanding: ", 70, 71, 70)),
        ),
        (
            "OUTSTANDING: the payload carries BOTH new axes with their own baselines",
            json.loads(
                state_payload(
                    70,
                    70,
                    70,
                    True,
                    "2026-11-17",
                    must_previous=23,
                    must_ceiling=23,
                    must_observed=23,
                    must_compliant=True,
                    outstanding_previous=70,
                    outstanding_ceiling=70,
                    outstanding_observed=71,
                    outstanding_compliant=False,
                    must_outstanding_previous=23,
                    must_outstanding_ceiling=23,
                    must_outstanding_observed=24,
                    must_outstanding_compliant=False,
                )
            )["outstanding"]
            == {"ceiling": 70, "baseline": 70, "observed": 71, "compliant": False},
        ),
        (
            #: BUG-1611, and this one FAILS on the old code (it wrote the RED count, 75, as the pre-image - so the
            #: first edit after a red run could raise the ceiling to exactly the debt it measured).
            "OUTSTANDING: a first-ever RED run takes the DECLARED ceiling as its baseline, never the count it measured",
            json.loads(
                state_payload(
                    70,
                    70,
                    70,
                    True,
                    "2026-11-17",
                    must_previous=None,
                    must_ceiling=23,
                    must_observed=24,
                    must_compliant=False,
                    outstanding_previous=None,
                    outstanding_ceiling=70,
                    outstanding_observed=75,
                    outstanding_compliant=False,
                )
            )["outstanding"]["baseline"]
            == 70,
        ),
    )
    outstanding_ok = 0
    for name, good in outstanding_cases:
        outstanding_ok += good
        print(f"{'PASS' if good else 'FAIL'} {outstanding_ok}/{len(outstanding_cases)}  {name}")
    #: D-3544/BUG-1577: THE FAULT ARM. A fault was PRINTED and never REACHED THE VERDICT, so a row with an
    #: out-of-vocabulary reason exited zero - the row was named and nothing acted on it, which is worse than silence
    #: because it looks like the rail noticed. Three arms: a clean run stays silent, the ceiling sentence survives
    #: byte-identically so no existing reader breaks, and a fault ALONE refuses even when both ceilings are met.
    fault_cases: tuple[tuple[str, bool], ...] = (
        (
            "FAULT ARM: a fault ALONE refuses the rail - both ceilings met and the run is still not green",
            refusal_sentence("", 1) != "" and "1 row(s) carry a FAULT" in refusal_sentence("", 1),
        ),
        (
            "FAULT ARM: the ceiling sentence survives byte-identically inside the refusal (no reader breaks)",
            refusal_sentence("90 fault(s) exceed the declared ceiling of 61", 0)
            == "90 fault(s) exceed the declared ceiling of 61",
        ),
        (
            "FAULT ARM: a clean run is SILENT - the arm cannot invent a fault",
            refusal_sentence("", 0) == "",
        ),
        (
            "FAULT ARM: the reason_faults home and this rail AGREE about a subjectless declaration (C12)",
            bool(reason_faults({"gate": "a command that prints things", "no_command_reason": "instrument_missing"}))
            and classify(
                {"gate": "a command that prints things", "no_command_reason": "instrument_missing"},
                files,
                recipes,
                REASONS,
            )
            == ("fault", "fault.reason_without_subject"),
        ),
        (
            "FAULT ARM: the other two reasons are EXEMPT from the subject rule (a person is not a path)",
            not reason_faults({"gate": "none", "no_command_reason": "word_owed"})
            and not reason_faults({"gate": "none", "no_command_reason": "third_party_owed"}),
        ),
    )
    fault_ok = 0
    for name, good in fault_cases:
        fault_ok += good
        print(f"{'PASS' if good else 'FAIL'} {fault_ok}/{len(fault_cases)}  {name}")
    #: D-3548/BUG-1581: ONLY THE INSTRUMENT THE GATE NAMES FIRST CAN PAY THE ROW. The fixtures are T-5's real gate,
    #: because the defect was found by paying 67 declarations and watching ONE of them go falsely green - a control
    #: invented for a rail nobody has used yet is worth less than the row that actually lied.
    payment_cases: tuple[tuple[str, bool], ...] = (
        (
            "FIRST TARGET: a LATER bracket mention cannot pay the row (T-5's own gate, reconstructed)",
            classify(
                {
                    "gate": "python3 scripts/check_boot_calibration.py - RUN the resolver at engine boot (or on "
                    "`just health`) so a fresh install calibrates itself"
                },
                set(),
                {"health"},
                REASONS,
            )
            == ("undecidable", "undecidable.instrument_absent"),
        ),
        (
            "FIRST TARGET: the same row DECLARED is owed, not decidable - the false green is the whole bug",
            classify(
                {
                    "gate": "python3 scripts/check_boot_calibration.py - RUN it (or on `just health`)",
                    "no_command_reason": "instrument_missing",
                },
                set(),
                {"health"},
                REASONS,
            )
            == ("declared", "declared.instrument_missing"),
        ),
        (
            "FIRST TARGET: a row whose FIRST target exists is still decidable - the fix cannot hide a real instrument",
            classify(
                {"gate": "python3 scripts/check_boundary.py --all, then `just health`"},
                {"scripts/check_boundary.py"},
                {"health"},
                REASONS,
            )
            == ("decidable", "decidable.command"),
        ),
        (
            "FIRST TARGET: order is decided ACROSS kinds - a recipe named before a script is the instrument",
            classify(
                {"gate": "just health, then python3 scripts/never_written.py"},
                {"scripts/never_written.py"},
                {"health"},
                REASONS,
            )
            == ("decidable", "decidable.just_recipe"),
        ),
        (
            "FIRST TARGET: an absent first SCRIPT is not rescued by an existing later script either",
            classify(
                {"gate": "python3 scripts/never_written.py then python3 scripts/check_boundary.py"},
                {"scripts/check_boundary.py"},
                set(),
                REASONS,
            )
            == ("undecidable", "undecidable.instrument_absent"),
        ),
    )
    payment_ok = 0
    for name, good in payment_cases:
        payment_ok += good
        print(f"{'PASS' if good else 'FAIL'} {payment_ok}/{len(payment_cases)}  {name}")
    #: BUG-1584's SECOND HALF, MEASURED while proving the arm above: the slack group was added, its five controls PASSED,
    #: and the MUTATED run still exited ZERO - the new counter was never folded into this verdict, so the arm could be
    #: deleted with the rail green and only a printed FAIL to show for it. That is registry class (ii) ("a rail whose
    #: PRINTED verdict and EXIT CODE disagree") committed INSIDE the selftest that exists to catch it. Every group's
    #: counter is therefore named here explicitly, and adding a sixth group without adding its name is the fault this
    #: comment is here to prevent.
    return (
        0
        if ok == len(cases)
        and shrink
        and vocab
        and inflow_ok == len(inflow_cases)
        and memory_ok == len(memory_cases)
        and deadlock_ok == len(deadlock_cases)
        and subject_ok == len(subject_cases)
        and must_ok == len(must_cases)
        and slack_ok == len(slack_cases)
        and outstanding_ok == len(outstanding_cases)
        and fault_ok == len(fault_cases)
        and payment_ok == len(payment_cases)
        else 1
    )


class Ceilings(NamedTuple):
    """The declared ceilings plus the vocabulary, read from their ONE home. `why` is '' or the cause."""

    total: int | None
    must: int | None
    outstanding: int | None
    must_outstanding: int | None
    reasons: tuple[str, ...]
    why: str


class Axis(NamedTuple):
    """One governed population, as DATA: what it is CALLED, what it is ALLOWED, what it MEASURED, and its BASELINE.

    The first two axes were hard-coded as six positional arguments, which made a third axis a signature change at
    every call site. A ceiling is a NUMBER WITH A NAME, so it is a named tuple and the sentence is a fold over them -
    the same move `config/rail_mutations.yaml` made when a rule became data instead of code (C12/C27).

    `previous` is the BASELINE CEILING - the number the last run accepted - and it was an OBSERVATION until BUG-1611.
    The name survived the change because it is still literally "the previous ceiling", which is the only thing the
    raise arm ever claimed to compare against; the old value was the previous COUNT, which is why a ceiling that had
    not moved could be charged as a raise.
    """

    label: str
    ceiling: int
    observed: int
    previous: int | None
    #: D-3557: TRUE when this axis's RAISE is paid for by a decision the tree ADDS. A paid raise is not a raise -
    #: but it is still a ceiling, so the BREACH arm must keep firing. The default is FALSE so every existing
    #: construction and every control keeps the old, stricter reading until a licence says otherwise.
    licensed: bool = False


def declared_ceiling(path: Path = CFG) -> Ceilings:
    """Read EVERY ceiling and the vocabulary from their ONE home; a failure NAMES THE CAUSE and invents no value.

    `must_undecidable_max` is REQUIRED, not defaulted (D-3543), and so are the two OUTSTANDING ceilings (D-3547). An
    axis that silently resolves to None when its key is missing would be fail-open in exactly the direction the axis
    exists to close: the day someone removes the line, that population stops being governed and the rail still reads
    green. Its absence is therefore a resolution failure that NAMES the key, like every other unresolvable
    declaration in this tree.
    """
    import yaml

    keys = ("undecidable_max", "must_undecidable_max", "outstanding_max", "must_outstanding_max")
    if not path.is_file():
        return Ceilings(
            None, None, None, None, REASONS, f"ceiling UNRESOLVED: {path.relative_to(ROOT)} is missing - not inventing one"
        )
    try:
        doc = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        ceiling = doc["ceiling"]
        total = ceiling["undecidable_max"]
        must = ceiling["must_undecidable_max"]
        outstanding = ceiling["outstanding_max"]
        must_outstanding = ceiling["must_outstanding_max"]
        reasons = tuple(doc.get("reasons") or REASONS)
        for name, value in zip(keys, (total, must, outstanding, must_outstanding), strict=True):
            if not isinstance(value, int) or isinstance(value, bool) or value < 0:
                return Ceilings(
                    None, None, None, None, REASONS, f"ceiling UNRESOLVED: {name}={value!r} is not a count"
                )
        return Ceilings(total, must, outstanding, must_outstanding, reasons, "")
    except (OSError, KeyError, TypeError, ValueError) as exc:
        return Ceilings(
            None,
            None,
            None,
            None,
            REASONS,
            f"ceiling UNRESOLVED: ceiling ({', '.join(keys)}) ({exc}) - not inventing one",
        )


def staged_main() -> int:
    """THE COMMIT-BOUNDARY ARM (D-3521). Population first (D-3509), then the faults, then one verdict."""
    staged = staged_rows()
    if staged.rows is None:
        print(f"FAIL-CLOSED (C16): {staged.why} - an input this rail cannot read is NOT an input that did not "
              "change", file=sys.stderr)
        return 1
    head, why = head_rows()
    if head is None:
        print(f"FAIL-CLOSED (C16): {why} - the pre-image is unreadable, so no delta can be stated", file=sys.stderr)
        return 1
    #: T-445/BUG-1582 - ASKED BEFORE THE REGISTER QUESTION, because a ceiling can be raised by a commit that
    #: touches neither the register nor any row, and the baseline this replaces (temp/decidability_last.json) was a
    #: DELETABLE file: `rm temp/*` made `previous` None and muted every raise. The pre-image is now the COMMIT.
    licence = ceiling_licence_faults("config/decidability.yaml", AXIS_KEYPATHS, "ceiling_raise_licence")
    if licence:
        for fault in licence:
            print("  " + fault)
        print(f"REFUSED: {len(licence)} ceiling change(s) that no decision of THIS commit licenses (T-445/BUG-1582)",
              file=sys.stderr)
        return 1
    if not staged.in_index:
        print("ok register inflow: no subject in this commit - config/task_register.yaml is not in the INDEX, so "
              "nothing this commit stages can move a row (D-3520 clause 1: NOT-IN-THE-INDEX is QUIET, never a "
              "refusal - BUG-1575: the FIRST commit of a fresh repository stages what it stages)")
        return 0
    faults, counts = inflow_faults(staged.rows, head)
    print(
        f"register inflow: {len(staged.rows)} staged row(s) against {len(head)} at HEAD - "
        f"{counts['new']} NEW, {counts['changed']} carried over, {counts['quiet']} unchanged gate, {len(faults)} fault(s)"
    )
    for fault in faults:
        print("  " + fault)
    if faults:
        print(
            f"REFUSED: {len(faults)} row(s) would enter or move in a way no instrument can read (D-3521)",
            file=sys.stderr,
        )
        return 1
    print(
        "ok register inflow: every NEW row passes the birth gate the writer asks, and no row lost a command"
    )
    return 0


def recorded_baseline(previous: int | None, ceiling: int, compliant: bool) -> int:
    """The ceiling the NEXT run holds config to: a declaration is adopted unless it MOVED UP on a run that did not pass.

    THIS IS THE WHOLE OF BUG-1611, AND IT IS ONE PREDICATE ON PURPOSE. This rail used to remember the last COMPLIANT
    OBSERVATION and compare the ceiling against it, so its pre-image could only advance on a green run - while the
    RAISE arm is itself what turned the run red. A ceiling lawfully declared at 63 while the debt stood at 62 froze
    its own pre-image at 62 for ever: 63 tripped "ceiling RAISED to 63 while the previous run observed 62", 62 tripped
    "63 fault(s) exceed the declared ceiling of 62", and NO value in config satisfied both arms. MEASURED 2026-11-19:
    `outstanding` read {anchor 62, ceiling 63, observed 63, compliant false} and reproduced identically every run.

    TWO FACTS WERE WEARING ONE NUMBER, which is why the repair is a split rather than a patch. "What did we last
    measure?" and "what number will we allow next time?" are different questions with different answers, so the
    block carries `observed` and `baseline` as separate keys and the verdict compares the ceiling against the
    BASELINE. A baseline is a record of an ACCEPTED ceiling, and a ceiling can only be wrong in the UPWARD direction
    (D-3551's zero-slack arm already refuses a ceiling standing above its measurement), so three cases must hold:

      - a compliant run adopts whatever is declared, including a LICENSED raise (D-3557's paid door);
      - a run that moved the declaration DOWN adopts it too - lowering a ceiling can never mute a rail;
      - only an UNPAID raise is refused adoption, so it trips the raise arm on EVERY run instead of being laundered
        into the baseline by the first reading that happened to disagree with it.

    WHAT THIS DOES NOT WEAKEN. The mute this pre-image exists to refuse is "raise the ceiling to exactly the debt it
    measures". A refusal is not a mute, and this rule cannot adopt a number a refusal rejected - so the tree stays red,
    with the raise arm named, for as long as the unpaid number stands in config. The BREACH arm never consults the
    baseline at all (`observed > ceiling`), so a licensed raise still cannot buy silence above the ceiling (D-3557).

    AND IT REMOVES A LATE CHARGE OF THE SAME FAMILY AS D-3551's. Under the old pre-image, a payment (70 -> 69) was
    recorded and PASSED, and the NEXT run refused the declaration that had just been earned. Here the baseline moves
    with the declaration in the very run that measures it, so a shrink or a paid raise is never charged one run late.
    """
    if previous is None:
        return ceiling
    return ceiling if (compliant or ceiling <= previous) else previous


def axis_block(previous: int | None, ceiling: int, observed: int, compliant: bool) -> dict:
    """One axis's four facts, in the shape every axis already uses (D-3543): one mechanism to read, one to get right.

    `ceiling` is what config declared THIS run; `baseline` is what the next run compares against. They are equal
    except in the one state that matters - an unpaid raise, where the rail declines to record the number it just
    refused (BUG-1611). A reader that sees them differ knows a raise was attempted and not paid for.
    """
    return {
        "ceiling": ceiling,
        "baseline": recorded_baseline(previous, ceiling, compliant),
        "observed": observed,
        "compliant": compliant,
    }


def read_baseline(block: dict) -> int | None:
    """The ceiling a previous run was held to, from a file this code may not have written.

    ONE transitional read, and it is deliberate rather than tidiness: `temp/` is gitignored, so the file on disk was
    written by the old writer and its `ceiling` key held the number that run was JUDGED against - the same question
    this key now answers. Reading it as the baseline is what lets the repair take effect on the very next run instead
    of demanding a hand-edited state file, and it cannot resurrect the defect: the defect was the OBSERVATION being
    used as the pre-image, and the observation was never the value under the `ceiling` key.
    """
    for key in ("baseline", "ceiling"):
        value = block.get(key)
        if isinstance(value, int) and not isinstance(value, bool):
            return value
    return None


def _count(value: object) -> int | None:
    """A count read off a state file, or None when the file does not carry one - never an invented zero (BUG-1601)."""
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def state_payload(
    previous: int | None,
    ceiling: int,
    observed: int,
    compliant: bool,
    day: str,
    *,
    must_previous: int | None,
    must_ceiling: int,
    must_observed: int,
    must_compliant: bool,
    outstanding_previous: int | None = None,
    outstanding_ceiling: int = 0,
    outstanding_observed: int = 0,
    outstanding_compliant: bool = False,
    must_outstanding_previous: int | None = None,
    must_outstanding_ceiling: int = 0,
    must_outstanding_observed: int = 0,
    must_outstanding_compliant: bool = False,
) -> str:
    """The rail's memory: what each axis DECLARED, what it was HELD TO, and what it MEASURED (BUG-1507, BUG-1611).

    THE OBSERVATION IS WRITTEN WHATEVER IT SAYS. Before BUG-1507 a red run returned before writing anything, so the
    file held the last flattering reading and the interval in which the debt GREW - 61 recorded on 2026-11-12, 94
    measured on 2026-11-15 - had no witness at all. A recorder that writes only when it is happy reports its mood,
    not the state.

    THE BASELINE IS NOT THE OBSERVATION, and separating them is BUG-1611. Writing the observation as the pre-image
    let a RED count become the number the next edit could raise its ceiling to (BUG-1507's dilemma); writing only the
    last COMPLIANT observation as the pre-image made the pre-image unreachable whenever the run could not go green
    (BUG-1611's deadlock). The pre-image is therefore a third fact - the last ACCEPTED CEILING - computed in
    `recorded_baseline`, which is the ONE home of that rule.

    EVERY AXIS IS THE SAME SHAPE ON PURPOSE (D-3543, D-3547): each named axis carries the identical four keys, so
    there is one mechanism to read, one to get right, and one place a future fix (T-445: this file lives in a
    gitignored temp/, so `rm temp/*` still buys a fresh baseline for EVERY axis) has to change. A different shape for a
    later axis would have doubled the surface a mute has to be closed on.

    THE TWO OUTSTANDING AXES ARE DEFAULTED ON PURPOSE, and it is the one place a default is honest here: they are
    ADDITIVE, so a caller that does not know about them (a control, a fixture built before D-3547) writes a payload
    that is complete for the axes it names, rather than failing on a keyword it has no reading for. The CEILINGS
    themselves are never defaulted - those are read from config and refused when absent.
    """
    payload = {
        **axis_block(previous, ceiling, observed, compliant),
        "observed_at": day,
        "must": axis_block(must_previous, must_ceiling, must_observed, must_compliant),
        "outstanding": axis_block(
            outstanding_previous, outstanding_ceiling, outstanding_observed, outstanding_compliant
        ),
        "must_outstanding": axis_block(
            must_outstanding_previous,
            must_outstanding_ceiling,
            must_outstanding_observed,
            must_outstanding_compliant,
        ),
    }
    return json.dumps(payload) + "\n"


def observed_delta(previous_observation: int | None, observed: int) -> str:
    """The sentence a reader needs and the old file could never give: WHICH WAY the debt moved since last seen."""
    if previous_observation is None:
        return f"first observation on record: {observed}"
    delta = observed - previous_observation
    if delta == 0:
        return f"unchanged at {observed} since the last observation"
    if delta > 0:
        return f"UP {delta} to {observed} since the last observation ({previous_observation}) - the inflow let debt in"
    return f"DOWN {abs(delta)} to {observed} since the last observation ({previous_observation}) - debt was paid"


def slack_verdict(axis: Axis) -> str:
    """THE ZERO-SLACK RULE: a decidability ceiling is a RECORD of the last measurement, never a limit above it.

    MEASURED 2026-11-17 at commit 8b49ca7d, and this exists because of it. The act that BUILT T-408's instrument took
    `outstanding` 70 -> 69 and left the declaration at 70. The commit-boundary run RECORDED the new observation and
    PASSED, so that commit landed GREEN - and the very NEXT run refused with "outstanding: ceiling RAISED to 70 while
    the previous run observed 69 fault(s)". Nothing was raised: the debt FELL and the declaration did not follow. The
    charge arrived ONE RUN LATE, so the act that PAID the debt landed a red for the next reader, and the only repair
    left was a second commit moving two keys.

    WHY A LATE CHARGE IS A REAL DEFECT AND NOT TIDINESS. It makes every payment a two-act move (pay, then be told), and
    it means the tree is RED at every moment between them - so `just health` between the two acts reports a fault that
    the paying author has already earned the right to be rid of, and the next reader cannot tell a fresh red from a
    stale one. Charging it HERE, in the run that MEASURES the fall, makes the payment and its declaration ONE act. It is
    the same move D-2983 makes for the ladder - move acceptance criteria from the commit boundary into the authoring
    step - because a fault is cheapest at the instant it becomes true.

    WHY IT IS NOT A CONFIG KEY. `shrink_only` is declared in config, but a `slack_allowed` key would be a mute in one
    line: set it true and every axis below its ceiling stops being charged, which is precisely the door the baseline
    exists to close. Zero slack is the DOCTRINE of these four axes, not a tolerance, so it lives here as code the
    baseline cannot loosen, and the axis's own ceiling already carries the number.

    A ceiling ABOVE its measurement is the room a later edit would use to let an owed instrument degrade without a red:
    the debt can rise to the ceiling and nothing notices. That is why the recorded number must never be slack.
    """
    if axis.observed >= axis.ceiling:
        return ""
    return (
        axis.label + f"SLACK: the population FELL to {axis.observed} while the ceiling still declares {axis.ceiling} - "
        "a decidability ceiling is a RECORD of the last measurement, not a limit above it, and the gap is the room a "
        f"later edit would use to let debt grow without a red; shrink it to {axis.observed} in THIS act"
    )


def ceiling_verdicts(*axes: Axis) -> str:
    """EVERY axis in ONE sentence, and each one that is NOT the total NAMES ITSELF (D-3543, D-3547).

    The total's sentence is kept byte-identical to what it was before any second axis existed, so a reader (or a log
    marker) that knows that sentence still matches it; a breach on any OTHER axis is prefixed with that axis's label,
    because a bare "1 fault(s) exceed the declared ceiling of 0" would leave a human unable to tell WHICH population
    owed - and "which population" is the only question the sentence exists to answer.

    TWO rules per axis, because a ceiling can be wrong in TWO directions and only one of them was ever charged:
    `ceiling_fault` (imported, the ONE home of the shrink-only rule) catches a BREACH and a RAISE; `slack_verdict` here
    catches the ceiling standing ABOVE its measurement. Each produces at most one sentence, so an axis can contribute
    two only if it is both breached and slack, which is arithmetically impossible.
    """
    faults: list[str] = []
    for axis in axes:
        fault = ceiling_fault(axis.ceiling, axis.observed, axis.previous)
        if fault and axis.licensed:
            #: D-3557: A PAID RAISE IS NOT A RAISE, and the residue is asked of the SAME implementation rather than
            #: re-stated here. The pre-image is set to the NEW ceiling - the reading "HEAD already declared this
            #: number" - so the raise arm cannot fire (`ceiling > previous` is false by construction) and the BREACH
            #: arm is untouched. ASKED WITH `previous=None` INSTEAD THIS WOULD HAVE WAIVED BOTH RULES: that function
            #: returns "" for a None pre-image, i.e. "first observation", which is a quiet whole-rule bypass and not
            #: a narrower question. One control below pins exactly that (`... ABOVE the ceiling is still a BREACH`).
            fault = ceiling_fault(axis.ceiling, axis.observed, axis.ceiling)
        if fault:
            faults.append(axis.label + fault if axis.label else fault)
        slack = slack_verdict(axis)
        if slack:
            faults.append(slack)
    return " | ".join(faults)


def refusal_sentence(ceiling_sentence: str, faults: int) -> str:
    """THE RAIL'S EXIT DECISION: a ceiling breach OR any fault (D-3544/BUG-1577).

    MEASURED 2026-11-17 and it was fail-open: faults were PRINTED (`undecidable`/`fault` both listed) but only the
    ceiling sentence reached the verdict, so a row with an out-of-vocabulary reason - "an excuse wearing a declared
    code's clothes", the one thing this rail exists to remove - exited ZERO. The count that governs and the count
    that is tolerated were two different populations, and the smaller one decided.

    The ceiling sentence is returned BYTE-IDENTICAL when there are no faults, so a reader, a log marker or a bug
    report that knows the old message still matches it (the same discipline D-3543 clause 2 applied to the axes).
    """
    faults_sentence = ""
    if faults:
        faults_sentence = (
            f"{faults} row(s) carry a FAULT (an out-of-vocabulary reason, or a declaration that names no instrument) - "
            "a fault is never tolerated and is never counted away by a ceiling, because the row is not merely "
            "undecidable, it is MISSTATED (D-3544)"
        )
    return " | ".join(part for part in (ceiling_sentence, faults_sentence) if part)


def main(argv: list[str] | None = None) -> int:
    """Report the reading, or write the receipt. The count is compared to a declared, shrink-only ceiling."""
    ap = argparse.ArgumentParser(description="is this task row closable by a machine? (T-359)")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--receipt", action="store_true")
    ap.add_argument(
        "--staged",
        action="store_true",
        help="commit rail: judge the rows THIS commit ADDS (the inflow), never the corpus (D-3521)",
    )
    args = ap.parse_args(argv)
    if args.selftest:
        return selftest()
    if args.staged:
        return staged_main()

    import yaml

    ceilings = declared_ceiling()
    if None in (ceilings.total, ceilings.must, ceilings.outstanding, ceilings.must_outstanding):
        print(f"FAIL-CLOSED (C16): {ceilings.why}", file=sys.stderr)
        return 1
    ceiling, must_max, reasons = ceilings.total, ceilings.must, ceilings.reasons
    outstanding_max, must_outstanding_max = ceilings.outstanding, ceilings.must_outstanding
    cfg = yaml.safe_load(CFG.read_text(encoding="utf-8")) or {}
    state = ROOT / str((cfg.get("rail") or {}).get("state_path") or "temp/decidability_last.json")

    rows = [
        r
        for r in (yaml.safe_load(REGISTER.read_text(encoding="utf-8")) or {}).get("tasks") or []
        if str(r.get("state", "")) in LIVE_STATES
    ]
    files, recipes = rel_files(), just_recipes()
    verdicts = [
        {"id": str(r["id"]), "category": c, "code": d, "priority": str(r.get("priority") or "")}
        for r in rows
        for c, d in [classify(r, files, recipes, reasons)]
    ]
    counts: dict[str, int] = {}
    for v in verdicts:
        counts[v["category"]] = counts.get(v["category"], 0) + 1
    undecidable, undecidable_must = undecidable_counts(verdicts)
    owed, owed_must = owed_counts(verdicts)
    outstanding, outstanding_must = outstanding_counts(verdicts)
    if sum(counts.values()) != len(rows):
        print("FAIL: the verdicts do not sum to the live population", file=sys.stderr)
        return 1

    previous: int | None = None
    last_observation: int | None = None
    must_previous: int | None = None
    must_last_observation: int | None = None
    outstanding_previous: int | None = None
    outstanding_last_observation: int | None = None
    must_outstanding_previous: int | None = None
    must_outstanding_last_observation: int | None = None
    if state.is_file():
        try:
            raw = json.loads(state.read_text(encoding="utf-8"))
            #: BUG-1611: THE PRE-IMAGE IS THE LAST ACCEPTED CEILING, never the last observed count. The old read
            #: (`previous = raw["undecidable"]`) is what made this rail unfixable by any config value: a ceiling that
            #: had never moved was charged as a RAISE because the debt had risen to meet it.
            previous = read_baseline(raw)
            last_observation = _count(raw.get("observed"))
            must_block = raw.get("must") or {}
            must_previous = read_baseline(must_block)
            must_last_observation = _count(must_block.get("observed"))
            #: THE TWO OUTSTANDING AXES ARE READ THE SAME WAY, and a file written before D-3547 simply has no block:
            #: `previous` stays None, which `ceiling_fault` reads as a FIRST OBSERVATION rather than as a pass. That
            #: is the correct reading - the axis has never been seen before - and it is why the born-at-measurement
            #: value below is lawful on the day it lands.
            owed_block = raw.get("outstanding") or {}
            outstanding_previous = read_baseline(owed_block)
            outstanding_last_observation = _count(owed_block.get("observed"))
            must_owed_block = raw.get("must_outstanding") or {}
            must_outstanding_previous = read_baseline(must_owed_block)
            must_outstanding_last_observation = _count(must_owed_block.get("observed"))
        except (OSError, ValueError, KeyError, TypeError):
            previous = last_observation = must_previous = must_last_observation = None
            outstanding_previous = outstanding_last_observation = None
            must_outstanding_previous = must_outstanding_last_observation = None
    #: D-3557: the WORKING-TREE licence, read ONCE per run. The commit boundary refuses an unpaid raise outright;
    #: this arm exists so a LAW paid raise can actually take effect in the tree that `just health` reads. The first
    #: live use proved the reader refused it: D-3556 wired the licence into the COMMIT BOUNDARY only, so the runtime
    #: arm compared the new ceiling against a pre-image that a paid raise could never advance - the licence worked at
    #: the boundary and was refused by the reader. BUG-1611 then removed the last way that freeze could happen
    #: WITHOUT a licence, which is why this arm and the baseline repair are one act and not two.
    paid_axes = licensed_axes_worktree(CFG_REL, AXIS_KEYPATHS, LICENCE_PATH)
    verdict = ceiling_verdicts(
        Axis("", ceiling, undecidable, previous),
        Axis(MUST_PRIORITY + " rows: ", must_max, undecidable_must, must_previous),
        Axis("outstanding: ", outstanding_max, outstanding, outstanding_previous,
             AXIS_KEYPATHS["outstanding_max"] in paid_axes),
        Axis(
            MUST_PRIORITY + " outstanding: ",
            must_outstanding_max,
            outstanding_must,
            must_outstanding_previous,
            AXIS_KEYPATHS["must_outstanding_max"] in paid_axes,
        ),
    )
    refusal = refusal_sentence(verdict, counts.get("fault", 0))

    print(
        f"task decidability: {len(rows)} live row(s) - decidable {counts.get('decidable', 0)}, "
        f"declared {counts.get('declared', 0)}, undecidable {undecidable}, fault {counts.get('fault', 0)}"
    )
    print(
        f"  ceiling {ceiling} (shrink-only, config/decidability.yaml#ceiling.undecidable_max), "
        f"{len(reasons)} declared reason(s): {', '.join(reasons)}"
    )
    print(f"  debt trend: {observed_delta(last_observation, undecidable)}")
    print(
        f"  {MUST_PRIORITY} axis: {undecidable_must} of {undecidable} undecidable row(s) are {MUST_PRIORITY}, against a "
        f"shrink-only ceiling of {must_max} (config/decidability.yaml#ceiling."
        f"{MUST_PRIORITY.lower()}_undecidable_max, D-3543) - a declaration of cheap rows pays the total and NEVER "
        "this one"
    )
    print(f"  {MUST_PRIORITY} trend: {observed_delta(must_last_observation, undecidable_must)}")
    print(
        f"  owed axis: {owed} row(s) declare `instrument_missing` and NAME an instrument the tree does not hold "
        f"({owed_must} of them {MUST_PRIORITY}) - this population EXPIRES BY ITSELF: the day a named file exists, the "
        "rail reads that row as decidable and it leaves with no edit (D-3547)"
    )
    print(
        f"  outstanding axis: {outstanding} = {undecidable} undecidable + {owed} owed, against a shrink-only ceiling "
        f"of {outstanding_max} (config/decidability.yaml#ceiling.outstanding_max); {MUST_PRIORITY}: "
        f"{outstanding_must} = {undecidable_must} + {owed_must}, against {must_outstanding_max}. THIS is the number a "
        "declaration cannot move: `no_command_reason` moves a row from one addend to the other and pays nothing, so a "
        "fall here means an instrument was BUILT or a row CLOSED"
    )
    print(f"  outstanding trend: {observed_delta(outstanding_last_observation, outstanding)}")
    print(
        f"  {MUST_PRIORITY} outstanding trend: "
        f"{observed_delta(must_outstanding_last_observation, outstanding_must)}"
    )
    for v in verdicts:
        if v["category"] in ("undecidable", "fault"):
            print(f"  {v['category']:<11} {v['code']:<28} {v['id']}")
    #: BUG-1507/D-3523: THE OBSERVATION IS WRITTEN WHATEVER IT SAYS. The old order returned here on a breach, so the
    #: only reading the file ever held was a flattering one and the growth of the debt had no witness. The verdict
    #: is unchanged - a breach still exits 1 - but it no longer costs the record.
    state.parent.mkdir(parents=True, exist_ok=True)
    #: EACH AXIS IS HELD TO ITS OWN BASELINE, not the combined verdict (D-3543): a MUST breach must not freeze the
    #: TOTAL baseline, or the two axes would silently share one memory and the total would stop reporting its direction.
    payload = state_payload(
        previous,
        ceiling,
        undecidable,
        ceiling_fault(ceiling, undecidable, previous) == "",
        date.today().isoformat(),
        must_previous=must_previous,
        must_ceiling=must_max,
        must_observed=undecidable_must,
        must_compliant=ceiling_fault(must_max, undecidable_must, must_previous) == "",
        outstanding_previous=outstanding_previous,
        outstanding_ceiling=outstanding_max,
        outstanding_observed=outstanding,
        outstanding_compliant=ceiling_fault(outstanding_max, outstanding, outstanding_previous) == "",
        must_outstanding_previous=must_outstanding_previous,
        must_outstanding_ceiling=must_outstanding_max,
        must_outstanding_observed=outstanding_must,
        must_outstanding_compliant=(
            ceiling_fault(must_outstanding_max, outstanding_must, must_outstanding_previous) == ""
        ),
    )
    tmp = temp_beside(state)  #: BUG-1240: unique per process, never a name two runs share
    tmp.write_text(payload, encoding="utf-8")
    tmp.replace(state)  #: C6 - atomic replace, never a torn count
    #: THE WRITE IS READ BACK (R5 deep review, 2026-11-10): the state file is the artifact a later reader compares a
    #: ceiling against, so the bytes on disk must be PROVED to be the bytes intended rather than assumed from a
    #: successful rename. A write nobody read back is a claim, not a write (C16).
    if state.read_text(encoding="utf-8") != payload:
        print("FAIL: " + str(state.relative_to(ROOT)) + " does not read back the bytes that were written - the "
              "count a later reader compares its ceiling against is unproved (C16)", file=sys.stderr)
        return 1

    if args.receipt:
        from lib.write_guard import OWNED_ANY, write_document

        path = ROOT / "governance" / "evidence" / f"task_decidability_{date.today():%Y%m%d}.json"
        write_document(
            path,
            json.dumps(
                {
                    "schema_version": "1",
                    "authority": ["T-359", "D-3401", "D-3410", "D-3413", "D-3523"],
                    "measured": date.today().isoformat(),
                    "population": {"source": "config/task_register.yaml", "live_rows": len(rows)},
                    "compliant": refusal == "",
                    "ceiling": {
                        "undecidable_max": ceiling,
                        "must_undecidable_max": must_max,
                        "shrink_only": True,
                        "observed": undecidable,
                        "must_observed": undecidable_must,
                    },
                    "reasons": list(reasons),
                    "counts": counts,
                    "rows": verdicts,
                },
                indent=1,
            )
            + "\n",
            writer="scripts/check_task_decidability.py",
            owned_keys={OWNED_ANY},
        )
        print(f"\nreceipt: {path.relative_to(ROOT)}")

    if refusal:
        print(f"REFUSED: {refusal}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
