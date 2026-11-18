#!/usr/bin/env python3
"""scripts/lane_a_wave_report.py - THE LANE-A WAVE LEDGER: is this wave declared, in-lane, and closed by a rail run?

WHY THIS EXISTS (T-417 / D-3507). The reading this file is built on is
`governance/evidence/BUG_LANE_PARTITION_20261115.md`, taken 2026-11-15 by body-level triage of the then-open
population; it is QUOTED here and never restated, because a second copy of a reading is the drift (D-3034) and a
number quoted after its instrument was invalidated is not a reading (D-2642). Its finding, in one sentence: the
largest block of the backlog closes on repo text alone, and that is the only class a single-shot no-loop auditor can
carry. Its other finding is why the backlog is not a queue to walk: a keyword screen over the titles placed 30 per
cent of what it was willing to place wrongly and declined to place 43 per cent, and the abstention was its most
expensive error because the biggest block of delegable work is exactly what a title cannot see. So the work is a
sequence of DECLARED WAVES, and a sequence has three properties a queue does not: a wave has a SIZE, it is declared
BEFORE the work starts, and each row's closure is a check somebody RE-RAN. Those three properties are unobservable
after the fact - `governance/bug_status.json` records that a bug closed, never who closed it or whether the check the
bug names was ever run - so the act has to leave rows while it happens. That is this file's whole subject.

TWO NEIGHBOURING ONTOLOGIES USE THE WORDS, AND THIS FILE MUST NOT BE CONFUSED WITH EITHER. `scripts/check_bug_lanes.py`
(D-3411) declares L1_receipt/L2_rail/L3_class/L4_work - lanes of CLOSING ACT, "how" a row is closed - and the
partition names that map as the prior artifact it replaces (BUG-1367). `scripts/lib/free_wave_shape.py` (D-3357)
declares the SHAPES of a free-tier fan-out wave - a wave of DELEGATED TASKS. This file's "lane" is D-3507's
repo-text/corpus/decision axis, and its "wave" is a declared set of at most `rules.max_rows_per_wave` BUGS. The three
vocabularies are disjoint, and saying so is cheaper than a reader reconciling them.

WHAT IT READS, AND WHAT IT REFUSES TO RESTATE.
  THE PARTITION (`config/lane_a_waves.yaml#partition.artifact`) - a dated READING of the bug population, parsed on
      every run. This rail keeps no copy of it: the day the partition is superseded, this reads the superseding
      artifact. It reconciles the artifact against ITSELF (each lane heading's own count against the ids actually
      listed, the three lanes disjoint, the ranked wave a subset of LANE-A), so a partition that stops summing to its
      own header is a fault instead of a footnote.
  THE JOURNAL (`#journal.path`) - append-only, written only through `write_guard.append_lines` (BUG-560/D-2685), so
      every row is proved a SUFFIX and receipted. THE ROW ORDER IS THE TIMESTAMP: a `wave_declared` row is appended
      before any row of that wave is worked, which is exactly what makes T-417's clause 1 - "declared before it
      starts" - checkable rather than asserted.
  THE REGISTERS (`#register.*`) - live, so a closure CLAIM is compared with the reading that decides it.

THE SIX CLAUSES, AND HOW EACH IS DECIDED (T-417's own gate is the home of the wording; this maps, it does not restate).
  (1) SIZE AND LANE. `len(rows) <= rules.max_rows_per_wave`, and every row's lane DERIVED from the partition (never
      recorded in the journal - a stored lane is a second copy of a reading, D-3034) must equal
      `rules.eligible_lane`. A row the partition does not list is a FAULT, not an abstention: an unclassified row is
      not LANE-A, it is unread, and the reading is the whole reason a wave may be run at all.
  (2) A DELEGATE NEVER CLOSES. Every closure row carries `closed_by`, which must be `closure.conductor_token`; any
      name in `closure.refused_closers` is refused with the clause quoted. A delegate claim of green is therefore
      not representable in this ledger, which is stronger than checking for one.
  (3) CLOSURE IS A RAIL RUN THE CONDUCTOR REPEATED. A closure row names `rail` (a command), `rc`, and `closed_by`.
      The command is resolved against `closure.command_shapes` - a `python3`/`bash` target must be a TRACKED path, a
      `just` target must be a recipe in the justfile - so `python3 scripts/imagine_a_rail.py` cannot close a bug. `rc`
      must equal `closure.closed_rc`. And the bug must READ CLOSED in `bug_status.json`; a closure claim the register
      does not agree with is a fault, because that is the one claim a delegate could have made instead.
  (4) LANE-B IS A MOVE, NOT A WORKAROUND. A `row_moved` row carries `at` and `because`; a move with no reason cannot
      be told from a workaround. A moved row is TERMINAL: closing it inside the same wave is refused, because the
      wave's closure evidence would then be evidence about a different closing act.
  (5) LANE-C IS PARKED AS A ROW. A move to `journal.park_target` must also carry `parked`, naming an id that exists
      and is OPEN in the registers - BUG-1361's measured shape is an owner act that was never parked as a row, so the
      owner lane read zero while the work was blocked.
  (6) NO WAVE OPENS WHILE A CORPUS ACT IS WRITING. Enforced over the acts the clause NAMES
      (`config/lane_a_waves.yaml#corpus_acts.acts`): every one must read `done` before `--declare-wave` will append,
      AND THE OBSERVATION IS WRITTEN INTO THE DECLARATION ROW (`corpus_acts: {<id>: <state>}`), so the claim is
      auditable afterwards instead of only at the instant it was made - with both named acts already `done`, a bare
      latch would have been vacuous by construction (forensic audit, 2026-11-18). MEASURED 2026-11-18 and the reason
      this is not generalised here: no "a corpus act is writing" predicate exists in this repository - 33 open tasks
      name an S0-S6 artifact or checkpoint in their own gate - so a registry-wide predicate would refuse every wave
      for ever. The acts the clause does NOT cover are DISCLOSED in `corpus_acts.disclosed_uncovered` and printed
      whenever one of them reads open. Widening a clause past the acts it names is an OWNER act.

A WRITE MAY NEVER TAKE A CLEAN LEDGER TO RED. The journal is append-only, so a row the audit faults can never be
corrected: there is no compensating event, and deleting a row would break the suffix invariant `append_lines` proves.
Every verb therefore FOLDS AND AUDITS THE PROPOSED LEDGER BEFORE IT WRITES IT (`_may_write`), and refuses rather than
recording a row that would red the rail for ever. MEASURED before that rule existed: `--move --to LANE-C` without
`--parked`, a second move of one row, and a close of an already-closed row each appended a permanently faulting row.

THE LEDGER IS BORN, NEVER RE-BORN. `--declare-wave` may create an ABSENT, UNTRACKED ledger (an empty pre-image is
what the first append compares against); a ledger that git TRACKS and the disk does not have was DELETED, and that is
FAIL-CLOSED, because an empty re-birth would read as "no wave was ever declared" - a verdict bought by `rm`.

WHAT THIS INSTRUMENT DOES NOT CLAIM. It does not judge whether a bug is really fixed; that is the rail's question and
the rail is named by the bug (R5: generator != verifier). It does not place a bug in a lane; the partition does, and
this reads it. It does not schedule: `--declare-wave` proposes the next fifteen from the reading and writes nothing
until the conductor says so.

USAGE
  python3 scripts/lane_a_wave_report.py                      # live audit + the next wave's candidates
  python3 scripts/lane_a_wave_report.py --declare-wave --because "..." [--rows N]
  python3 scripts/lane_a_wave_report.py --move --bug BUG-x --to LANE-B --because "..." [--parked T-y]
  python3 scripts/lane_a_wave_report.py --close --bug BUG-x --rail "python3 scripts/x.py" --rc 0
  python3 scripts/lane_a_wave_report.py --selftest            # known-answer controls, no disk, no LLM, no network

EXIT CONTRACT (BUG-457 tri-state)
  0  the journal is well-formed and every clause holds | 1 at least one FAULT | 2 the config, the partition, the
  journal or a register cannot be read - raised as FAIL-CLOSED, because a wave audit that cannot measure the reading
  must never print the same thing as one that measured it clean.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import yaml

REPO: Path = Path(__file__).resolve().parent.parent
CONFIG: Path = REPO / "config" / "lane_a_waves.yaml"
WRITER: str = "scripts/lane_a_wave_report.py"
DECISIONS: Path = REPO / "config" / "decisions.yaml"

sys.path.insert(0, str(REPO))
#: IMPORTED AFTER the sys.path insert DELIBERATELY, and lazily for the same reason as `delegate_journal.py`: the ONE
#: append primitive is not re-implemented here, it is CALLED (BUG-560/D-2685 - the suffix proof and the receipt are
#: that function's, and a second copy of an append is the defect).
from scripts.lib.write_guard import append_lines  # noqa: E402

#: A bug id. MEASURED 2026-11-18 over the 368 open rows: every id is 3 or 4 digits and the 3-digit ones are
#: ZERO-PADDED (`BUG-099`), so the reader accepts any spelling a human or an artifact might use and CANONICALISES
#: it - `BUG-99`, `bug-99` and `BUG-099` are ONE id, because a join that depends on how a number was typed is the
#: defect this rail would otherwise report as a missing row.
BUG_RE: re.Pattern[str] = re.compile(r"\bBUG-(\d{1,4})\b")
#: A lane heading (`## LANE-A — 237 (...)`) is a property of the ARTIFACT, so its grammar is DECLARED in
#: `config/lane_a_waves.yaml#partition.heading_pattern` and compiled by the reader. It was a module constant for one
#: revision; moving it is the C12c rule applied to the one literal that changes when the partition is superseded.


def fail_closed(why: str) -> None:
    """Log AND exit 2 - the one refusal shape here, so 'we could not measure' never reads as 'we measured clean'.

    The rc is 2 and not 1 on purpose (BUG-457's tri-state, the same contract `delegate_journal.py` keeps): 1 means
    the rail MEASURED a fault, 2 means it could not measure at all. A `SystemExit("...")` would return 1 for both,
    which is the conflation the tri-state exists to forbid. The sentence is printed to stderr because it is the
    LOG, not the report (C16: an except clause logs AND raises).
    """
    print(f"FAIL-CLOSED (scripts/lane_a_wave_report.py): {why}", file=sys.stderr)
    raise SystemExit(2)


def canonical(num: str) -> str:
    """The register's spelling of a bug number: zero-padded to three digits below 1000, plain above it."""
    value = int(num)
    return f"BUG-{value:03d}" if value < 1000 else f"BUG-{value}"


def bug_id(raw: object) -> str:
    """`BUG-1469` / `bug-1469` / `1469` -> the register's `BUG-1469`; anything else is FAIL-CLOSED, never guessed."""
    text = str(raw or "").strip().upper()
    match = BUG_RE.search(text if text.startswith("BUG-") else f"BUG-{text}")
    if not match:
        fail_closed(f"{raw!r} is not a bug id")
    return canonical(match.group(1))


def now_iso() -> str:
    """One timestamp shape for every journal row: UTC, second resolution, explicit offset."""
    return datetime.now(UTC).replace(microsecond=0).isoformat()


def rc_admitted(closure: dict[str, Any], bug: str, observed: object, required: int) -> bool:
    """
    True when this closure row's observed rc is the required one OR the bug's own DECLARED licence admits that code.

    ONE HOME FOR THE LICENCE (D-3568). The writer and the audit ask the SAME question here, because a writer that
    admits a row its own audit then faults would append an unrepairable fault to an append-only ledger - which is
    exactly what happened the first time this licence was exercised (MEASURED 2026-11-18: the writer printed the
    licence note and `_may_write` refused the row with "(3) ... observed rc=1 against a required 0"). Two spellings of
    one rule is the drift this file exists to refuse, so the licence lives in one predicate and both callers use it.
    """
    if observed == required:
        return True
    licensed = (closure.get("pass_rc_licence") or {}).get(bug)
    if not isinstance(licensed, dict):
        return False
    return licensed.get("rc") == observed and decision_known(str(licensed.get("decision") or ""))


def decision_known(decision: str) -> bool:
    """
    True when `decision` is a record the register actually carries (D-3568).

    A pass_rc licence is an EXCEPTION to a closure gate, so it must name a decision that RESOLVES rather than a
    sentence a conductor wrote. FAIL-CLOSED if the register cannot be read: a licence that cannot be checked is not
    a licence, and the failure mode of guessing here is a closed bug nobody can account for.
    """
    try:
        text = DECISIONS.read_text(encoding="utf-8")
    except OSError as exc:  # C16: log AND raise
        fail_closed(f"config/decisions.yaml is unreadable, so a pass_rc licence cannot be verified: {exc}")
    return re.search(rf"^- id: {re.escape(decision)}$", text, re.MULTILINE) is not None


def load_config(path: Path = CONFIG) -> dict[str, Any]:
    """The declared rules, or FAIL-CLOSED. Every number, name and shape this rail applies is read from here."""
    try:
        cfg = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        fail_closed(f"{path} is unreadable ({type(exc).__name__}: {exc})")
    if not isinstance(cfg, dict):
        fail_closed(f"{path} is not a mapping (got {type(cfg).__name__})")
    for block in ("rules", "partition", "journal", "register", "corpus_acts", "closure"):
        if not isinstance(cfg.get(block), dict):
            fail_closed(f"{path}#{block} is absent or is not a mapping")
    return cfg


def _need(block: dict[str, Any], key: str, where: str) -> Any:
    """A declared cell, or FAIL-CLOSED naming the cell. A defaulted rule is a rule nobody declared (C12)."""
    if key not in block:
        fail_closed(f"{where}#{key} is not declared")
    return block[key]


# ─────────────────────────────────────────────────────────────── the partition: read, never restated
@dataclass(frozen=True)
class Partition:
    """The dated lane reading: lane -> ids in listed order, plus the ranked first wave in ITS order."""

    lanes: dict[str, list[str]]
    ranked: list[str]

    def lane_of(self, bug: str) -> str | None:
        """Which lane the READING puts this bug in, or None when the reading does not place it at all."""
        for lane, ids in self.lanes.items():
            if bug in ids:
                return lane
        return None


#: A bug token inside a LANE section, where the artifact lists ids as `BUG-099, 151, 224, ...` - the PREFIX is
#: written ONCE and the rest of the run is bare numbers. Reading only prefixed tokens measured 3 ids for a section
#: that lists 237, so the convention has to be read as the artifact writes it.
BARE_OR_PREFIXED_RE: re.Pattern[str] = re.compile(r"BUG-(\d{1,4})|(?<![A-Za-z0-9-])(\d{1,4})(?![A-Za-z0-9-])")


def _lane_ids(section: str) -> list[str]:
    """The ids a LANE section lists, reading its own convention: a bare number counts only AFTER a `BUG-` prefix.

    The guard is what keeps this from reading every number in the artifact as a bug: the first prefixed token
    ESTABLISHES the list, which is a fact about the artifact rather than about numbers in general. Order is the
    artifact's order, because the order is the reading's ranking hint.
    """
    out: list[str] = []
    established = False
    for match in BARE_OR_PREFIXED_RE.finditer(section):
        if match.group(1):
            established = True
            bug = canonical(match.group(1))
        elif established:
            bug = canonical(match.group(2))
        else:
            continue
        if bug not in out:
            out.append(bug)
    return out


def parse_partition(text: str, lane_names: list[str], ranked_token: str, heading_re: re.Pattern[str],
                    eligible: str, ranked_required: bool) -> tuple[Partition, list[str]]:
    """Parse the partition artifact; return (reading, faults). Faults are about the ARTIFACT's own consistency.

    TWO STRUCTURAL RULES, both measured rather than assumed (forensic audit 2026-11-18).
      ANY heading ends a section, not only `##`. A `###` subsection inside a lane would otherwise have its ids
      absorbed by the lane above it, and the count identity would be the only thing that noticed.
      The heading GRAMMAR is the config's (`partition.heading_pattern`), because it is a property of the artifact:
      a superseding partition that numbers its sections differently must not require a code change.
    """
    lanes: dict[str, list[str]] = {name: [] for name in lane_names}
    body: dict[str, list[str]] = {name: [] for name in lane_names}
    headers: dict[str, int] = {}
    ranked: list[str] = []
    current: str | None = None
    in_ranked = False
    ranked_seen_row = False
    for line in text.splitlines():
        head = heading_re.match(line)
        if head:
            current = head.group(1)
            headers[current] = int(head.group(2))
            in_ranked = False
            if current not in lanes:
                lanes[current] = []
            if current not in body:
                body[current] = []
            continue
        if line.startswith("#"):
            in_ranked = ranked_token.lower() in line.lower()
            current = None
            continue
        if in_ranked:
            is_row = line.startswith("|")
            if is_row:
                ranked_seen_row = True
                for num in BUG_RE.findall(line):
                    bug = canonical(num)
                    if bug not in ranked:
                        ranked.append(bug)
            elif ranked_seen_row and line.strip():
                in_ranked = False  # the table ended at the first prose line after it
            continue
        if current:
            body[current].append(line)
    for name, lines in body.items():
        lanes[name] = _lane_ids("\n".join(lines))
    faults: list[str] = []
    part = Partition(lanes=lanes, ranked=ranked)
    total_listed = sum(len(v) for v in lanes.values())
    declared_total = sum(headers.values())
    if total_listed == 0:
        fail_closed("the partition artifact lists no bug id - an empty reading is a broken parse, not a clean lane set")
    if declared_total != total_listed:
        faults.append(
            f"partition: the lane headings claim {declared_total} bug(s) and the sections list {total_listed} - the "
            "reading no longer sums to its own header, so every lane assignment below rests on a broken count"
        )
    seen: dict[str, str] = {}
    for lane, ids in lanes.items():
        for bug in ids:
            if bug in seen:
                faults.append(f"partition: {bug} is listed in BOTH {seen[bug]} and {lane} - a lane is the lane of the "
                              "closing act and a bug has one")
            seen[bug] = lane
    if not ranked and ranked_required:
        faults.append(
            "partition: the ranked first wave parsed to NO row, and partition.ranked_required is true - the heading "
            "was renamed, or the table moved out of the section it is read from. MEASURED 2026-11-18: this degraded "
            "SILENTLY to the listed order with rc 0, which is a reading that quietly stops being the one it claims"
        )
    for bug in ranked:
        lane = part.lane_of(bug)
        if lane is None:
            faults.append(f"partition: the ranked wave names {bug}, which no lane section lists")
        elif lane != eligible:
            faults.append(f"partition: the ranked wave names {bug}, which the reading places in {lane} - the ranked "
                          "order is a preference and cannot move a row between lanes")
    return part, faults


def read_partition(cfg: dict[str, Any]) -> tuple[Partition, list[str]]:
    """Load and parse the artifact the config names."""
    rel = str(_need(cfg["partition"], "artifact", "partition"))
    lane_names = [str(name) for name in _need(cfg["partition"], "lanes", "partition")]
    token = str(_need(cfg["partition"], "ranked_heading_token", "partition"))
    pattern = str(_need(cfg["partition"], "heading_pattern", "partition"))
    required = bool(_need(cfg["partition"], "ranked_required", "partition"))
    eligible = str(_need(cfg["rules"], "eligible_lane", "rules"))
    path = REPO / rel
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        fail_closed(f"the partition artifact {rel} is unreadable ({type(exc).__name__}: {exc})")
    return parse_partition(text, lane_names, token, re.compile(pattern), eligible, required)


# ─────────────────────────────────────────────────────────────── the journal: three events, one fold
def read_journal(path: Path) -> list[dict[str, Any]]:
    """Every row of the wave ledger. A line that is not a JSON object is FAIL-CLOSED, never skipped (C16).

    A MISSING LEDGER IS FAIL-CLOSED, NOT AN EMPTY ONE. MEASURED 2026-11-18 by the forensic audit: returning []
    for an absent file made a DELETED ledger read as "0 waves declared", rc 0, "ok" - a verdict bought by `rm`,
    which is exactly what the ladder-scan ledger's own declaration (D-401/T-447) exists to stop. The file is
    tracked and declared, so its absence is a broken subject and never a clean population.
    """
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        fail_closed(f"the wave ledger {path.name} is unreadable ({type(exc).__name__}: {exc}) - a missing ledger is "
                    "a broken subject, never an empty clean population")
    rows: list[dict[str, Any]] = []
    for lineno, line in enumerate(text.splitlines(), start=1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError as exc:
            fail_closed(f"{path.name}:{lineno} is not parseable JSON ({exc.msg}) - a ledger that skips a row is a "
                        "ledger whose count is a rumour")
        if not isinstance(row, dict) or "kind" not in row:
            fail_closed(f"{path.name}:{lineno} is not a row object with a `kind`")
        rows.append(row)
    return rows


@dataclass
class Wave:
    """One declared wave, folded from its rows: the declaration, and what has happened to each declared row."""

    name: str
    declared_at: str
    because: str
    rows: list[str]
    #: T-417 clause 6's observation as read at declaration time (`{task id: state}`). Carried on the wave because a
    #: latch that can only be checked while it is being set cannot be audited afterwards.
    corpus_acts: dict[str, str] = field(default_factory=dict)
    moved: dict[str, dict[str, Any]] = field(default_factory=dict)
    closed: dict[str, dict[str, Any]] = field(default_factory=dict)
    events_before_declaration: list[dict[str, Any]] = field(default_factory=list)

    def resolved(self) -> set[str]:
        """Rows that need no further work: closed, or moved out of the lane."""
        return set(self.closed) | set(self.moved)

    def is_open(self) -> bool:
        """A wave is OPEN while any row of it is neither closed nor moved - derived, never declared."""
        return bool(set(self.rows) - self.resolved())


def _ensure_ledger(cfg: dict[str, Any]) -> Path:
    """The ledger path, BIRTHING it only when it is untracked; a TRACKED ledger that is absent is FAIL-CLOSED.

    The distinction is the whole of it. A ledger that exists in git and not on disk was DELETED, and re-creating it
    empty would buy a clean reading with `rm` - the exact verdict the ladder-scan ledger's declaration (D-401/T-447)
    says a ledger must never sell. A ledger that git does not know is being BORN, which is a legitimate empty
    pre-image for the first append. Only the WRITE verbs may birth; `live()` never touches the file.
    """
    rel = str(_need(cfg["journal"], "path", "journal"))
    path = REPO / rel
    if path.exists():
        return path
    if rel in tracked_paths():
        fail_closed(f"{rel} is tracked and ABSENT - a deleted ledger must be restored from git, never re-born: an "
                    "empty re-birth would read as 'no wave was ever declared'")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.touch()
    return path


def fold(rows: list[dict[str, Any]], events: list[str]) -> tuple[list[Wave], list[str]]:
    """Journal rows -> waves in declaration order, plus the structural faults of the log itself."""
    faults: list[str] = []
    order: list[str] = []
    by_name: dict[str, Wave] = {}
    for row in rows:
        kind = str(row.get("kind", ""))
        if kind not in events:
            faults.append(f"journal: {row.get('wave', '?')} carries an undeclared event kind {kind!r} - the declared "
                          f"kinds are {events}")
            continue
        name = str(row.get("wave", "")).strip()
        if not name:
            faults.append(f"journal: a {kind} row names no wave")
            continue
        if kind == "wave_declared":
            if name in by_name:
                faults.append(f"journal: wave {name} is declared TWICE - a second declaration is a restart of an act "
                              "that already happened, and the ledger cannot tell it from a rewrite")
                continue
            declared_rows = [bug_id(b) for b in (row.get("rows") or [])]
            observed = row.get("corpus_acts")
            by_name[name] = Wave(
                name=name,
                declared_at=str(row.get("at", "")),
                because=str(row.get("because", "")),
                rows=declared_rows,
                corpus_acts={str(k): str(v) for k, v in observed.items()} if isinstance(observed, dict) else {},
            )
            order.append(name)
            continue
        wave = by_name.get(name)
        if wave is None:
            faults.append(f"journal: {kind} for wave {name}, which has NO wave_declared row - a row worked before the "
                          "wave exists is exactly what clause 1 forbids")
            continue
        at = str(row.get("at", ""))
        if at and wave.declared_at and at < wave.declared_at:
            wave.events_before_declaration.append(row)
        if kind == "row_moved":
            bug = bug_id(row.get("bug"))
            if bug in wave.moved:
                faults.append(f"journal: {name} moves {bug} twice - a move is the moment the lane was seen to need it")
            wave.moved[bug] = row
        elif kind == "row_closed":
            bug = bug_id(row.get("bug"))
            if bug in wave.closed:
                faults.append(f"journal: {name} closes {bug} twice")
            wave.closed[bug] = row
    return [by_name[name] for name in order], faults


# ─────────────────────────────────────────────────────────────── the closure command: resolved, never trusted
def command_target(command: str, shapes: list[dict[str, Any]]) -> tuple[str, str, dict[str, Any]] | str:
    """Split a closure command into (interpreter, target, shape), or the reason it has no declared shape."""
    tokens = command.split()
    if not tokens:
        return "the command is empty"
    interpreter = Path(tokens[0]).name
    for shape in shapes:
        if str(shape.get("interpreter")) != interpreter:
            continue
        target = next((tok for tok in tokens[1:] if not tok.startswith("-")), "")
        if not target:
            return f"`{interpreter}` names no target"
        return interpreter, target, shape
    return f"`{interpreter}` is not a declared interpreter shape in closure.command_shapes"


def _resolve_tracked_path(target: str, shape: dict[str, Any], tracked: set[str], part: Partition | None = None
                          ) -> str | None:
    """`tracked_path`: the target must be a tracked file in this repository."""
    del shape, part  #: named in the signature so every resolver has ONE shape; neither is used by this kind
    return None if target in tracked else f"{target} is not a tracked path in this repository"


def justfile_recipes(justfile: Path) -> set[str] | None:
    """The recipe names the justfile defines, or None when it cannot be read. ONE home for 'what a recipe is'."""
    try:
        body = justfile.read_text(encoding="utf-8")
    except OSError:
        return None
    return {match.group(1) for match in re.finditer(r"^@?([A-Za-z0-9_-]+)[:\s]", body, re.MULTILINE)}


def _resolve_justfile_recipe(target: str, shape: dict[str, Any], tracked: set[str], part: Partition | None = None
                             ) -> str | None:
    """`justfile_recipe`: the target must name a recipe the justfile actually defines."""
    del tracked, part
    justfile = REPO / str(shape.get("justfile", ""))
    recipes = justfile_recipes(justfile)
    if recipes is None:
        return f"the justfile {justfile.name} is unreadable, so the recipe cannot be resolved"
    name = target.split()[0]
    return None if name in recipes else f"`just {name}` is not a recipe in the justfile"


#: ONE dispatch entry per `closure.target_kinds` member. The selftest asserts this SET equals the declared one, so a
#: kind added on either side alone fails instead of silently defaulting (the control `lib/free_wave_shape.py` holds).
TARGET_RESOLVERS: dict[str, Any] = {
    "tracked_path": _resolve_tracked_path,
    "justfile_recipe": _resolve_justfile_recipe,
}


def command_fault(command: str, shapes: list[dict[str, Any]], tracked: set[str],
                  named: set[str] | None = None) -> str | None:
    """Resolve a closure command. None when it resolves; else the reason it does not (C16: a reason, never a bool).

    THE BAR IS T-417 CLAUSE 3's OWN WORDS - "the rail or check the BUG NAMES". A tracked path that merely exists is a
    weaker claim, and the first version accepted any of them: `python3 scripts/gov_sync.py` could have closed any
    bug. So when the bug's own block names at least one target, the command must be one of THEM; when it names none,
    the weaker reading stands and the closure row records that it did (`bug_named_rail: false`).
    """
    split = command_target(command, shapes)
    if isinstance(split, str):
        return split
    _interpreter, target, shape = split
    kind = str(shape.get("target", ""))
    resolver = TARGET_RESOLVERS.get(kind)
    if resolver is None:
        return f"the declared target kind {kind!r} has no resolver - the vocabulary and the code disagree"
    if named:
        resolved = resolver(target, shape, tracked, None)
        if resolved is None and target.split()[0] not in named:
            return (f"{target} resolves, but this bug names a DIFFERENT target: clause 3 is the check the BUG names, "
                    f"and its own block names {sorted(named)}")
        return resolved
    return resolver(target, shape, tracked, None)


# ─────────────────────────────────────────────────────────────── the six clauses, as one pure verdict
def audit(
    waves: list[Wave],
    part: Partition,
    live_open: set[str],
    state_of: dict[str, str],
    cfg: dict[str, Any],
    tracked: set[str],
    named_by_bug: dict[str, set[str]] | None = None,
) -> tuple[int, list[str], list[str]]:
    """(rc, faults, notes) - T-417's six clauses over the folded journal. Pure, and driven directly by selftest.

    `named_by_bug` is the targets each bug's OWN block names (clause 3's bar). Live mode supplies it; a control can
    supply a fixture map, so the strongest reading of clause 3 is itself controlled rather than assumed.
    """
    rules = cfg["rules"]
    max_rows = int(_need(rules, "max_rows_per_wave", "rules"))
    eligible = str(_need(rules, "eligible_lane", "rules"))
    max_open = int(_need(rules, "max_concurrent_waves", "rules"))
    stale_days = int(_need(rules, "wave_stale_after_days", "rules"))
    journal = cfg["journal"]
    move_targets = {str(t) for t in _need(journal, "move_targets", "journal")}
    park_target = str(_need(journal, "park_target", "journal"))
    closure = cfg["closure"]
    conductor = str(_need(closure, "conductor_token", "closure"))
    require_conductor = bool(_need(closure, "require_conductor", "closure"))
    refused = {str(x) for x in _need(closure, "refused_closers", "closure")}
    closed_rc = int(_need(closure, "closed_rc", "closure"))
    shapes = list(_need(closure, "command_shapes", "closure"))
    cfg_corpus_acts = cfg["corpus_acts"]

    faults: list[str] = []
    notes: list[str] = []
    claimed: dict[str, Wave] = {}
    for wave in waves:
        tag = wave.name
        # ── (1) SIZE, DECLARATION AND LANE ────────────────────────────────────────────────────────────────
        if not wave.rows:
            faults.append(f"(1) {tag} is declared with NO rows - a wave is a named set of rows, and an empty one "
                          "records an intention that cannot be worked or closed")
        if len(wave.rows) > max_rows:
            faults.append(f"(1) {tag} declares {len(wave.rows)} row(s) against a ceiling of {max_rows} "
                          f"(rules.max_rows_per_wave) - split it: a wave bigger than the ceiling is a queue wearing "
                          "a wave's name")
        if len(set(wave.rows)) != len(wave.rows):
            faults.append(f"(1) {tag} lists the same bug more than once")
        if not wave.because.strip():
            faults.append(f"(1) {tag} is declared with no reason - a declaration without a reason is a rumour")
        # ── (6) THE CORPUS OBSERVATION, AUDITED AFTER THE FACT ───────────────────────────────────────────
        acts = [str(a) for a in _need(cfg_corpus_acts, "acts", "corpus_acts")]
        if bool(_need(cfg_corpus_acts, "record_observation", "corpus_acts")):
            if not wave.corpus_acts:
                faults.append(f"(6) {tag} records NO corpus-act observation - clause 6 was checked at declaration "
                              f"time or it was not, and this row cannot tell a reader which: the declaration must "
                              f"carry {acts} as it read them")
            else:
                for act in acts:
                    seen = wave.corpus_acts.get(act)
                    if seen is None:
                        faults.append(f"(6) {tag} declares no observation of {act}, which clause 6 names")
                    elif seen != "done":
                        faults.append(f"(6) {tag} was declared while {act} read {seen!r} - no wave opens while a "
                                      "corpus act is writing (T-417 clause 6)")
        for bug in wave.rows:
            lane = part.lane_of(bug)
            if lane is None:
                faults.append(f"(1) {tag} row {bug} is not in the partition reading at all - an unclassified row is "
                              "not LANE-A, it is unread, and no wave may work a row whose lane nobody read")
            elif lane != eligible:
                faults.append(f"(1) {tag} row {bug} is {lane} by the partition, not {eligible} - the reading decides "
                              "the lane, and a wave is a LANE-A act")
            if bug in claimed:
                earlier = claimed[bug]
                if earlier.is_open():
                    faults.append(f"(1) {bug} is declared in BOTH {earlier.name} and {tag} while {earlier.name} is "
                                  "still open - a row is worked by one wave, or its closure evidence has two authors")
                else:
                    notes.append(f"{tag} re-declares {bug}, which {earlier.name} already worked and closed - a "
                                 "re-opened row may be worked again, but a reader must be able to see that it is "
                                 "the second time")
            claimed[bug] = wave
        # ── (2)/(3) CLOSURE IS A CONDUCTOR'S RAIL RUN, AND THE REGISTER AGREES ────────────────────────────
        for bug, ev in wave.closed.items():
            who = str(ev.get("closed_by", ""))
            if not str(ev.get("at", "")).strip():
                faults.append(f"(3) {tag} row {bug} is closed with NO timestamp - the order of the ledger is the "
                              "only clock it has")
            if bug not in wave.rows:
                faults.append(f"(3) {tag} records a closure of {bug}, which is not a row of the wave")
            if who in refused:
                faults.append(f"(2) {tag} row {bug} is closed by a '{who}' - a delegate DIAGNOSES and DRAFTS and "
                              "never closes a bug (T-417 clause 2); its claim of green is evidence for the conductor, "
                              "never a verdict")
            elif require_conductor and who != conductor:
                faults.append(f"(3) {tag} row {bug} does not say WHO closed it (closed_by={who!r}, expected "
                              f"{conductor!r}) - closure is the conductor re-running the check, and an unattributed "
                              "closure is indistinguishable from a delegate's")
            command = str(ev.get("rail", "")).strip()
            if not command:
                faults.append(f"(3) {tag} row {bug} is closed with NO command - closure is a rail run, and a claim "
                              "that names no rail cannot be repeated by anybody")
            else:
                named = (named_by_bug or {}).get(bug) if named_by_bug is not None else None
                reason = command_fault(command, shapes, tracked, named)
                if reason:
                    faults.append(f"(3) {tag} row {bug} names an unresolvable closure command {command!r}: {reason}")
            if not rc_admitted(closure, bug, ev.get("rc"), closed_rc):
                faults.append(f"(3) {tag} row {bug} observed rc={ev.get('rc')!r} against a required {closed_rc} and "
                              "carries no declared pass_rc licence admitting that exact code - a non-zero rc is the "
                              "rail saying the bug is NOT closed")
            if bug in live_open:
                faults.append(f"(3) {tag} row {bug} is recorded CLOSED and the register still holds it OPEN - the "
                              "claim and the reading disagree, and the reading is what a reader consults")
            if bug in wave.moved:
                faults.append(f"(4/5) {tag} row {bug} is BOTH moved and closed - a move is terminal, or the wave's "
                              "closure evidence is evidence about a different closing act")
        # ── (4)/(5) A MOVE IS DATED, REASONED, AND PARKED WHERE IT MUST BE ────────────────────────────────
        for bug, ev in wave.moved.items():
            to_lane = str(ev.get("to_lane", ""))
            if not str(ev.get("at", "")).strip():
                faults.append(f"(4) {tag} row {bug} is moved with NO timestamp - the docstring says a move carries "
                              "one, and an undated move cannot be placed against the declaration it followed")
            if bug not in wave.rows:
                faults.append(f"(4) {tag} moves {bug}, which is not a row of the wave")
            if to_lane not in move_targets:
                faults.append(f"(4) {tag} moves {bug} to {to_lane!r}, which is not a declared move target "
                              f"({sorted(move_targets)})")
            if not str(ev.get("because", "")).strip():
                faults.append(f"(4) {tag} row {bug} is moved with NO reason - a move with no reason cannot be told "
                              "from a workaround, which is the one thing the lane rule exists to prevent")
            if to_lane == park_target:
                parked = str(ev.get("parked", "")).strip()
                if not parked:
                    faults.append(f"(5) {tag} row {bug} is moved to {park_target} and NOT parked as a row - "
                                  "BUG-1361's measured shape: an owner act nobody declared reads zero on the lane "
                                  "while the work is blocked")
                elif state_of.get(parked, "") != "open" and parked not in live_open:
                    faults.append(f"(5) {tag} row {bug} parks {parked}, which is not an OPEN row in the registers - "
                                  "a parked pointer to nothing is the same silence as no pointer")
        for ev in wave.events_before_declaration:
            faults.append(f"(1) {tag} carries a {ev.get('kind')} row stamped {ev.get('at')!r}, BEFORE its own "
                          f"declaration at {wave.declared_at!r} - a wave declared after the work is a wave that was "
                          "never declared")
        # ── notes: what a reader must see but no clause refuses ──────────────────────────────────────────
        if wave.is_open() and wave.declared_at:
            try:
                age = datetime.now(UTC) - datetime.fromisoformat(wave.declared_at)
            except ValueError:
                notes.append(f"{tag} carries an unparseable declared_at {wave.declared_at!r}")
            else:
                if age > timedelta(days=stale_days):
                    notes.append(f"{tag} has been OPEN for {age.days} day(s) (rules.wave_stale_after_days="
                                 f"{stale_days}) with {len(set(wave.rows) - wave.resolved())} row(s) unresolved - "
                                 "a stalled wave is an owner's pause, but it must be VISIBLE")
        for bug in sorted(set(wave.rows) - set(wave.closed)):
            if bug not in live_open and bug not in wave.moved:
                faults.append(f"(3) {tag} row {bug} is CLOSED in the register and the wave records NO rail run - the "
                              "register says a bug closed, never that the check the bug names was re-run, which is "
                              "the one fact this ledger exists to hold: record the closure, or move the row")
    open_waves = [w.name for w in waves if w.is_open()]
    if len(open_waves) > max_open:
        faults.append(f"(6) {len(open_waves)} wave(s) are open at once ({', '.join(open_waves)}) against "
                      f"rules.max_concurrent_waves={max_open} - parallel waves are parallel acts writing one "
                      "register, which is what clause 6 bounds")
    #: D-3570 (owner word 2026-11-18): A LICENCE MUST EXPIRE. `closure.pass_rc_licence` admits a non-zero exit code
    #: for ONE bug, and its duration was the sentence "a licence is deleted when its bug closes" - a CONVENTION where
    #: a CHECK belongs, which is the class this repository punishes everywhere else and which this rail itself was
    #: written to refuse one field over. A licence is an exception to a gate; an exception with no expiry is a
    #: permanent widening that nobody re-reads. So: every declared licence must name a row that is STILL DECLARED by
    #: SOME wave. Once the row leaves its wave - closed, or moved to another lane - the licence has done its work and
    #: must be deleted, and leaving it behind is a FAULT rather than a note, because a stale licence is a gate that
    #: would still admit a non-zero code for a bug nobody is working.
    declared_rows = {bug for wave in waves for bug in wave.rows}
    for licensed_bug in sorted(cfg["closure"].get("pass_rc_licence") or {}):
        if licensed_bug not in declared_rows:
            faults.append(f"(7) the pass_rc licence for {licensed_bug} names a bug that NO wave declares any more - "
                          "the licence has done its work and must be DELETED, because an exception that outlives its "
                          "row is a gate quietly admitting a non-zero exit code for work nobody is doing")
    return (1 if faults else 0), faults, notes


# ─────────────────────────────────────────────────────────────── live readings
def tracked_paths() -> set[str]:
    """The tracked set, from ONE `git ls-files`. A closure command resolves against this, never against the disk."""
    run = subprocess.run(["git", "-C", str(REPO), "ls-files", "-z"], capture_output=True, text=True)
    if run.returncode != 0:
        fail_closed(f"git ls-files exited {run.returncode} ({run.stderr.strip()})")
    paths = {p for p in run.stdout.split("\0") if p}
    if not paths:
        fail_closed("git ls-files named no tracked path - an empty enumeration is a broken reading")
    return paths


def live_open_bugs(cfg: dict[str, Any]) -> set[str]:
    """The OPEN bug ids from the register face, or FAIL-CLOSED."""
    rel = str(_need(cfg["register"], "bug_status", "register"))
    try:
        doc = json.loads((REPO / rel).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        fail_closed(f"{rel} is unreadable ({type(exc).__name__}: {exc})")
    open_rows = doc.get("open") if isinstance(doc, dict) else None
    if not isinstance(open_rows, list):
        fail_closed(f"{rel}#open is absent or is not a list")
    return {bug_id(row.get("id")) for row in open_rows if isinstance(row, dict)}


def task_states(cfg: dict[str, Any]) -> dict[str, str]:
    """{task id: state} from the register, so a `parked` pointer can be resolved instead of believed."""
    rel = str(_need(cfg["register"], "tasks", "register"))
    try:
        doc = yaml.safe_load((REPO / rel).read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        fail_closed(f"{rel} is unreadable ({type(exc).__name__}: {exc})")
    rows = doc.get("tasks") if isinstance(doc, dict) else None
    if not isinstance(rows, list):
        fail_closed(f"{rel}#tasks is absent or is not a list")
    return {str(row.get("id")): str(row.get("state")) for row in rows if isinstance(row, dict) and row.get("id")}


#: A target the BUG names in its own block: a runnable repo path, or a `just <recipe>`. Nothing else is a target -
#: a bare filename in prose is a mention, and this repo's own rule is that "a mention is a CLAIM about a dependency".
NAMED_TARGET_RE: re.Pattern[str] = re.compile(r"\b(?:scripts|pipeline|tools)/[\w./-]+\.(?:py|sh)\b|\bjust\s+([\w-]+)")


def bug_blocks(cfg: dict[str, Any]) -> dict[str, list[str]]:
    """{bug id: [its block(s)]} from the bug log. EVERY block, in file order (BUG-1367 limb (c): keying by id kept
    only the first, so an amendment that names the rail a fix was proved by was invisible to the reader)."""
    rel = str(_need(cfg["register"], "bugs", "register"))
    try:
        lines = (REPO / rel).read_text(encoding="utf-8").splitlines()
    except OSError as exc:
        fail_closed(f"{rel} is unreadable ({type(exc).__name__}: {exc})")
    blocks: dict[str, list[str]] = {}
    current: str | None = None
    buf: list[str] = []
    for line in lines:
        if line.startswith("#"):
            if current and buf:
                blocks.setdefault(current, []).append("\n".join(buf))
            found = BUG_RE.search(line)
            current = canonical(found.group(1)) if found else None
            buf = []
            continue
        if current:
            buf.append(line)
    if current and buf:
        blocks.setdefault(current, []).append("\n".join(buf))
    return blocks


def bug_named_targets(cfg: dict[str, Any], blocks: dict[str, list[str]] | None = None) -> dict[str, set[str]]:
    """{bug id: the targets its own text names}. The map clause 3 is read against.

    A `just <word>` is a named target ONLY when `<word>` is a recipe the justfile defines. MEASURED 2026-11-18 on
    BUG-1469: the unfiltered pattern read its prose ("... is not a deadline, just a ...") as a recipe called `a`,
    which would make a bug's named set non-empty where it named no recipe at all - and then REFUSE the very command
    the conductor was entitled to run. A mention is not a claim about a dependency (this repo's own rule), and the
    justfile is the authority that can tell the two apart.
    """
    source = blocks if blocks is not None else bug_blocks(cfg)
    shapes = list(_need(cfg["closure"], "command_shapes", "closure"))
    justfile = next((REPO / str(s.get("justfile", "")) for s in shapes if s.get("target") == "justfile_recipe"),
                    None)
    recipes = justfile_recipes(justfile) if justfile else None
    out: dict[str, set[str]] = {}
    for bug, texts in source.items():
        found: set[str] = set()
        for text in texts:
            for match in NAMED_TARGET_RE.finditer(text):
                if match.group(1) is None:
                    found.add(match.group(0))
                elif recipes and match.group(1) in recipes:
                    found.add(f"just {match.group(1)}")
        out[bug] = found
    return out


# ─────────────────────────────────────────────────────────────── the report
def candidates(part: Partition, claimed: set[str], live_open: set[str], limit: int,
               eligible: str) -> list[tuple[str, str]]:
    """The next wave's rows: the ranked order first, then the lane's own listed order. (bug, why-it-is-here).

    The eligible lane is PASSED IN, never taken from the mapping's first key: insertion order is a property of the
    reader, and a lane chosen by dict order is a lane chosen by accident (C12).
    """
    out: list[tuple[str, str]] = []
    ranked = [b for b in part.ranked if b in live_open and b not in claimed]
    for bug in ranked:
        if len(out) >= limit:
            return out
        out.append((bug, "ranked"))
    for bug in part.lanes.get(eligible, []):
        if len(out) >= limit:
            return out
        if bug in live_open and bug not in claimed and bug not in {b for b, _ in out}:
            out.append((bug, "listed"))
    return out


def live(cfg: dict[str, Any]) -> int:
    """Run the audit over live state and print the wave ledger and the next wave's candidates."""
    part, part_faults = read_partition(cfg)
    rows = read_journal(_ensure_ledger(cfg))
    events = [str(kind) for kind in _need(cfg["journal"], "events", "journal")]
    waves, fold_faults = fold(rows, events)
    live_set = live_open_bugs(cfg)
    states = task_states(cfg)
    named = bug_named_targets(cfg) if bool(_need(cfg["closure"], "bug_named_rail", "closure")) else None
    rc, faults, notes = audit(waves, part, live_set, states, cfg, tracked_paths(), named)
    faults = part_faults + fold_faults + faults
    rc = 1 if faults else 0
    eligible = str(_need(cfg["rules"], "eligible_lane", "rules"))
    max_rows = int(_need(cfg["rules"], "max_rows_per_wave", "rules"))
    lane_ids = part.lanes.get(eligible, [])
    claimed = {bug for wave in waves for bug in wave.rows}
    live_lane = {b for b in lane_ids if b in live_set}
    open_waves = [w for w in waves if w.is_open()]
    print(
        f"lane-a waves: {len(waves)} declared, {len(open_waves)} open, "
        f"{sum(len(w.rows) for w in waves)} row(s) declared, {sum(len(w.closed) for w in waves)} closed, "
        f"{sum(len(w.moved) for w in waves)} moved"
    )
    heads = ", ".join(f"{lane} {len(ids)}" for lane, ids in part.lanes.items())
    placed = sum(len(v) for v in part.lanes.values())
    print(f"  partition reading: {heads} - {placed} id(s) placed")
    unplaced = sorted(live_set - {bug for ids in part.lanes.values() for bug in ids})
    if unplaced:
        limit = int(_need(cfg["report"], "unplaced_note_limit", "report"))
        shown = " ".join(unplaced[:limit]) + (" ..." if len(unplaced) > limit else "")
        notes.append(f"{len(unplaced)} OPEN bug(s) have NO lane: the partition is a reading taken on a date and "
                     f"cannot place a bug born after it - retake the reading before the lane is worked out ({shown})")
    uncovered = [str(t) for t in (cfg["corpus_acts"].get("disclosed_uncovered") or [])]
    live_uncovered = [t for t in uncovered if states.get(t) != "done"]
    if live_uncovered:
        notes.append(f"clause 6 covers {', '.join(str(a) for a in _need(cfg['corpus_acts'], 'acts', 'corpus_acts'))}"
                     f" and NOT {', '.join(live_uncovered)}, which read open - the omission is declared in "
                     "config#corpus_acts.disclosed_uncovered, and widening the clause is an owner act")
    print(
        f"  open {eligible} population: {len(live_lane)} of {len(lane_ids)} listed still open; "
        f"{len(live_lane & claimed)} of them already claimed by a wave"
    )
    for wave in waves:
        todo = len(set(wave.rows) - wave.resolved())
        print(
            f"  {wave.name}  declared {wave.declared_at}  rows {len(wave.rows)}  closed {len(wave.closed)}  "
            f"moved {len(wave.moved)}  unresolved {todo}  {'OPEN' if wave.is_open() else 'COMPLETE'}"
        )
        if wave.is_open():
            print(f"    to work: {' '.join(sorted(set(wave.rows) - wave.resolved()))}")
    for fault in faults:
        print(f"  FAIL  {fault}")
    for note in notes:
        print(f"  NOTE  {note}")
    if not faults:
        #: D-3568: this sentence used to claim "every closure names a conductor's rail run at rc=0". That stopped being
        #: true the moment a declared pass_rc licence admitted a non-zero code, and a green line that misdescribes the
        #: rule it just applied is the BUG-1083 class (a face of a rail disagreeing with the rail). It now states the
        #: rule the audit ACTUALLY enforced, so a reader cannot infer a stricter invariant than the one held.
        print(f"ok lane-a waves: every declared row is {eligible} by the reading, every closure names a conductor's "
              "rail run at either the required rc or an EXACT code a declared pass_rc licence admits, and no wave is "
              "open beyond its declared ceiling")
    max_open = int(_need(cfg["rules"], "max_concurrent_waves", "rules"))
    if len(open_waves) >= max_open:
        print(f"next wave: HELD - {len(open_waves)} wave(s) open against rules.max_concurrent_waves={max_open}; "
              "close or move every row of " + ", ".join(w.name for w in open_waves) + " first")
        return rc
    fresh = candidates(part, claimed, live_set, max_rows, eligible)
    if fresh:
        print(f"next wave: {len(fresh)} candidate row(s) (<= {max_rows}), from the ranked order then the listed order")
        for index, (bug, how) in enumerate(fresh, start=1):
            print(f"  {index:2d}. {bug}  ({how})")
    else:
        print(f"next wave: no unclaimed OPEN {eligible} row remains - the lane is worked out")
    return rc


# ─────────────────────────────────────────────────────────────── the three writing verbs
def _may_write(cfg: dict[str, Any], proposed: list[dict[str, Any]]) -> bool:
    """Would the ledger, WITH the proposed row, pass the audit? A write that reds the rail is refused, not recorded.

    WHY THIS EXISTS AND WHY IT IS THE WHOLE OF BLOCKER 1. The journal is append-only, so a row that the audit faults
    can never be corrected: there is no compensating event, and deleting a row would break the suffix invariant the
    append primitive proves. MEASURED 2026-11-18 by the forensic audit: `--move --to LANE-C` without `--parked`,
    a second `--move` of one row and a `--close` of an already-closed row each appended a row that made the ledger
    PERMANENTLY red - a writer that can only ever add faults is a writer nobody can use. So the rule is inverted:
    the proposed ledger is FOLDED AND AUDITED BEFORE IT IS WRITTEN, and the write is refused when it would fault.
    """
    events = [str(kind) for kind in _need(cfg["journal"], "events", "journal")]
    waves, fold_faults = fold(proposed, events)
    part, part_faults = read_partition(cfg)
    named = bug_named_targets(cfg) if bool(_need(cfg["closure"], "bug_named_rail", "closure")) else None
    rc, faults, _notes = audit(waves, part, live_open_bugs(cfg), task_states(cfg), cfg, tracked_paths(), named)
    everything = part_faults + fold_faults + faults
    if not everything:
        return True
    print("REFUSED write: the proposed row would leave the ledger in FAULT, and an append-only ledger cannot take "
          "the row back:")
    for fault in everything:
        print(f"  FAIL  {fault}")
    return False


def _append(cfg: dict[str, Any], rows: list[dict[str, Any]]) -> None:
    """Append rows to the ledger through the ONE append primitive, so the write is a proved suffix and receipted."""
    path = REPO / str(_need(cfg["journal"], "path", "journal"))
    path.parent.mkdir(parents=True, exist_ok=True)
    #: The ledger may not exist on the first run. It is TOUCHED, never written: an empty pre-image is what the
    #: append primitive compares its suffix against, and a create that carried bytes would be an unguarded write.
    path.touch(exist_ok=True)
    lines = [json.dumps(row, sort_keys=True, ensure_ascii=False) for row in rows]
    report = append_lines(path, lines, writer=WRITER)
    #: The receipt is the guard's, not this file's: it prints the pre-image digest it replaced and proves the
    #: composed bytes are a SUFFIX. `append_lines` raises WriteRefused on a shape it cannot prove, so reaching
    #: here MEANS the write happened - the print is the reader's summary, never the evidence.
    print(f"appended {len(rows)} row(s) to {path.name} - pre {report.pre_sha16} post {report.post_sha16}")


def declare_wave(cfg: dict[str, Any], because: str, limit: int | None) -> int:
    """Declare the next wave. Refuses while another is open, while a named corpus act is not done, or with no rows."""
    part, part_faults = read_partition(cfg)
    rows = read_journal(_ensure_ledger(cfg))
    events = [str(kind) for kind in _need(cfg["journal"], "events", "journal")]
    waves, fold_faults = fold(rows, events)
    open_waves = [w.name for w in waves if w.is_open()]
    max_open = int(_need(cfg["rules"], "max_concurrent_waves", "rules"))
    if len(open_waves) >= max_open:
        print(f"REFUSED declare: {len(open_waves)} wave(s) already open ({', '.join(open_waves)}) against "
              f"rules.max_concurrent_waves={max_open} - close or move every row before declaring another")
        return 1
    states = task_states(cfg)
    corpus_acts = [str(t) for t in _need(cfg["corpus_acts"], "acts", "corpus_acts")]
    writing = [t for t in corpus_acts if states.get(t) != "done"]
    if writing:
        print(f"REFUSED declare (T-417 clause 6): the register does not hold {', '.join(writing)} as done, and no "
              "wave opens while a corpus act is writing - parallel file ownership is bounded by what the rails read")
        return 1
    max_rows = int(_need(cfg["rules"], "max_rows_per_wave", "rules"))
    want = min(limit or max_rows, max_rows)
    claimed = {bug for wave in waves for bug in wave.rows}
    fresh = candidates(part, claimed, live_open_bugs(cfg), want,
                       str(_need(cfg["rules"], "eligible_lane", "rules")))
    if not fresh:
        print("REFUSED declare: no unclaimed OPEN LANE-A row remains")
        return 1
    if part_faults or fold_faults:
        print("REFUSED declare: the reading or the ledger does not hold - repair that before adding a wave")
        for fault in part_faults + fold_faults:
            print(f"  FAIL  {fault}")
        return 1
    if not because.strip():
        print("REFUSED declare: --because is required - a declaration without a reason is a rumour")
        return 1
    name = str(_need(cfg["journal"], "id_format", "journal")).format(n=len(waves) + 1)
    row = {
        "kind": "wave_declared",
        "row_schema_version": str(_need(cfg["journal"], "row_schema_version", "journal")),
        "wave": name,
        "at": now_iso(),
        "rows": [bug for bug, _ in fresh],
        "because": because.strip(),
        "corpus_acts": {act: states.get(act, "absent") for act in corpus_acts},
        "writer": WRITER,
    }
    if not _may_write(cfg, rows + [row]):
        return 1
    _append(cfg, [row])
    print(f"declared {name}: {len(fresh)} row(s) - {' '.join(bug for bug, _ in fresh)}")
    return 0


def open_wave_of(waves: list[Wave], bug: str) -> Wave | None:
    """The open wave that holds this row, or None. One row, one wave - so the search is unambiguous."""
    for wave in waves:
        if bug in wave.rows and wave.is_open():
            return wave
    return None


def move_row(cfg: dict[str, Any], bug: str, to_lane: str, because: str, parked: str | None) -> int:
    """Record that a row needs a different lane, at the moment it was seen (T-417 clauses 4 and 5)."""
    events = [str(kind) for kind in _need(cfg["journal"], "events", "journal")]
    waves, fold_faults = fold(read_journal(_ensure_ledger(cfg)), events)
    if fold_faults:
        print("REFUSED: the ledger does not hold, so no row is added to it until it is repaired")
        for fault in fold_faults:
            print(f"  FAIL  {fault}")
        return 1
    wave = open_wave_of(waves, bug)
    if wave is None:
        print(f"REFUSED move: {bug} is not in an OPEN wave - a move is a fact about a wave's row, never a free row")
        return 1
    if to_lane not in {str(t) for t in _need(cfg["journal"], "move_targets", "journal")}:
        print(f"REFUSED move: {to_lane!r} is not a declared move target")
        return 1
    if not because.strip():
        print("REFUSED move: --because is required - a move with no reason cannot be told from a workaround")
        return 1
    park_target = str(_need(cfg["journal"], "park_target", "journal"))
    if to_lane == park_target and not parked:
        print(f"REFUSED move: a move to {park_target} must carry --parked <id> - BUG-1361's measured shape is an "
              "owner act that was never parked as a row, so the lane read zero while the work was blocked")
        return 1
    if bug in wave.moved:
        print(f"REFUSED move: {bug} is already moved in {wave.name} - a move is the moment the lane was seen to need "
              "it, and it is terminal")
        return 1
    if bug in wave.closed:
        print(f"REFUSED move: {bug} is already CLOSED in {wave.name} - a move is terminal in the other direction too")
        return 1
    row: dict[str, Any] = {
        "kind": "row_moved",
        "row_schema_version": str(_need(cfg["journal"], "row_schema_version", "journal")),
        "wave": wave.name,
        "bug": bug,
        "to_lane": to_lane,
        "at": now_iso(),
        "because": because.strip(),
        "writer": WRITER,
    }
    if parked:
        row["parked"] = parked
    if not _may_write(cfg, read_journal(_ensure_ledger(cfg)) + [row]):
        return 1
    _append(cfg, [row])
    print(f"recorded {bug} -> {to_lane} in {wave.name}")
    return 0


def pair_specs(bugs: list[str], rails: list[str], rcs: list[int]) -> list[tuple[str, str, int]] | None:
    """Pair one rail and one rc with each bug, or broadcast a single one of either. None when the counts cannot pair.

    THE FAILURE THIS PREVENTS IS A FALSE CLOSURE, not a crash: three bugs, three rails and two rcs would otherwise
    pair the SECOND rail with the THIRD bug, and the ledger would record a rail run nobody made against a bug nobody
    ran it for. The ledger is append-only, so such a row can never be taken back - which is why the counts are
    REFUSED rather than zipped to the shorter length (D-3572).
    """
    if not bugs:
        return None
    if len(rails) == 1:
        rails = rails * len(bugs)
    if len(rcs) == 1:
        rcs = rcs * len(bugs)
    if not (len(bugs) == len(rails) == len(rcs)):
        return None
    return list(zip(bugs, rails, rcs, strict=True))


def close_row(cfg: dict[str, Any], bug: str, rail: str, rc: int, closed_by: str) -> int:
    """Record ONE closure. Kept as the single-bug spelling of close_rows so every caller and control still works."""
    return close_rows(cfg, [(bug, rail, rc)], closed_by)


def close_rows(cfg: dict[str, Any], specs: list[tuple[str, str, int]], closed_by: str) -> int:
    """Record closures: the conductor's rail runs, their rcs, and who ran them (T-417 clauses 2 and 3).

    WHY THIS TAKES A LIST (D-3572, 2026-11-18, found by using it). The register is written in BATCHES - one commit can
    verifiably close three bugs - and the ledger could only take them ONE AT A TIME. That is not a style preference, it
    is an UNRECORDABLE STATE: audit rule (3) faults any row whose bug reads CLOSED in the register with no rail run
    recorded, so after a batched register write EVERY single-row append faults on the others, and `_may_write` - which
    audits the proposed ledger before writing - refuses all of them. MEASURED: three closures verified in one act, and
    the ledger went FAULT and could not be repaired by its own writer. An append-only ledger with an unrecordable
    legitimate act is the BUG-1157 class a second time (the instrument exists and the invocation is missing), so the
    fix is to let the writer take the same batch the register took: all rows validated, ONE audit over the POST-state,
    ONE append. ATOMIC: one bad row refuses the WHOLE batch, because a partial batch is exactly the intermediate state
    this exists to remove.
    """
    events = [str(kind) for kind in _need(cfg["journal"], "events", "journal")]
    waves, fold_faults = fold(read_journal(_ensure_ledger(cfg)), events)
    if fold_faults:
        print("REFUSED: the ledger does not hold, so no row is added to it until it is repaired")
        for fault in fold_faults:
            print(f"  FAIL  {fault}")
        return 1
    closure = cfg["closure"]
    refused = {str(x) for x in _need(closure, "refused_closers", "closure")}
    conductor = str(_need(closure, "conductor_token", "closure"))
    if closed_by in refused:
        print(f"REFUSED close (T-417 clause 2): a '{closed_by}' DIAGNOSES and DRAFTS and never closes a bug - its "
              "claim of green is EVIDENCE for the conductor, never a verdict")
        return 1
    if closed_by != conductor:
        print(f"REFUSED close: --closed-by must be {conductor!r} - closure is the conductor re-running the check")
        return 1
    required_rc = int(_need(closure, "closed_rc", "closure"))
    named_all: dict[str, set[str] | None] = {}
    if bool(_need(closure, "bug_named_rail", "closure")):
        named_all = bug_named_targets(cfg)
    open_now = live_open_bugs(cfg)
    rows: list[dict[str, Any]] = []
    seen: set[str] = set()
    for bug, rail, rc in specs:
        if bug in seen:
            print(f"REFUSED close: {bug} is named TWICE in one batch - the ledger would carry two rows for one act")
            return 1
        seen.add(bug)
        wave = open_wave_of(waves, bug)
        if wave is None:
            print(f"REFUSED close: {bug} is not in an OPEN wave")
            return 1
        #: The bar is the target the BUG names, so the bug's own block is read BEFORE the command is judged.
        named = named_all.get(bug) or None
        reason = command_fault(rail, list(_need(closure, "command_shapes", "closure")), tracked_paths(), named)
        if reason:
            print(f"REFUSED close: the command {rail!r} does not resolve for {bug} - {reason}")
            return 1
        if not rc_admitted(closure, bug, rc, required_rc):
            print(f"REFUSED close: {bug} rc={rc} against a required {required_rc} and this row carries no declared "
                  "pass_rc licence admitting that exact code - a non-zero rc is the rail saying the bug is NOT closed")
            return 1
        if rc != required_rc:
            decision = str(_need((closure.get("pass_rc_licence") or {})[bug], "decision", "closure.pass_rc_licence"))
            print(f"note close: {bug} closes at rc={rc} under its DECLARED pass_rc licence ({decision}) - the licence "
                  "is per-bug, exact, and its decision resolves; the faults that rc reports are printed by the rail "
                  "itself and are NOT suppressed here")
        if bug in open_now:
            print(f"REFUSED close: {bug} still reads OPEN in the register - close the bug through its own writer "
                  "first, then record the rail run that proved it (a claim the register contradicts is a claim, not "
                  "a closure)")
            return 1
        if bug in wave.closed:
            print(f"REFUSED close: {bug} already carries a closure row in {wave.name}")
            return 1
        rows.append({
            "kind": "row_closed",
            "row_schema_version": str(_need(cfg["journal"], "row_schema_version", "journal")),
            "wave": wave.name,
            "bug": bug,
            "at": now_iso(),
            "rail": rail,
            "rc": rc,
            "closed_by": closed_by,
            "bug_named_rail": bool(named),
            "writer": WRITER,
        })
    if not _may_write(cfg, read_journal(_ensure_ledger(cfg)) + rows):
        return 1
    _append(cfg, rows)
    for row in rows:
        print(f"recorded {row['bug']} CLOSED in {row['wave']} by `{row['rail']}` at rc={row['rc']}")
    return 0


# ─────────────────────────────────────────────────────────────── controls
def _fixture_cfg() -> dict[str, Any]:
    """The smallest declaration the audit reads, so a control never depends on the live config's numbers."""
    return {
        "rules": {
            "max_rows_per_wave": 3,
            "eligible_lane": "LANE-A",
            "max_concurrent_waves": 1,
            "wave_stale_after_days": 14,
        },
        "partition": {"artifact": "p", "lanes": ["LANE-A", "LANE-B"], "ranked_heading_token": "first wave"},
        "journal": {
            "path": "j",
            "row_schema_version": "1",
            "events": ["wave_declared", "row_moved", "row_closed"],
            "move_targets": ["LANE-B", "LANE-C"],
            "park_target": "LANE-C",
        },
        "register": {"tasks": "t", "bug_status": "b", "bugs": "l"},
        "corpus_acts": {"acts": ["T-409", "T-415"], "record_observation": True, "disclosed_uncovered": []},
        "closure": {
            "conductor_token": "conductor",
            "require_conductor": True,
            "refused_closers": ["delegate"],
            "closed_rc": 0,
            "bug_named_rail": True,
            "target_kinds": ["tracked_path", "justfile_recipe"],
            "command_shapes": [{"interpreter": "python3", "target": "tracked_path"}],
        },
        "report": {"unplaced_note_limit": 5},
    }


def _fixture_partition() -> Partition:
    """LANE-A holds four rows; LANE-B holds one. Enough to move a row out of the eligible lane."""
    return Partition(lanes={"LANE-A": ["BUG-1", "BUG-2", "BUG-3", "BUG-4"], "LANE-B": ["BUG-9"]},
                     ranked=["BUG-1"])


def _wave(rows: list[str], closed: dict[str, dict[str, Any]] | None = None,
          moved: dict[str, dict[str, Any]] | None = None, because: str = "why") -> Wave:
    """A Wave fixture declared at a fixed instant, so timestamp comparisons are deterministic."""
    return Wave(
        name="W-001",
        declared_at="2026-11-18T10:00:00+00:00",
        because=because,
        rows=rows,
        corpus_acts={"T-409": "done", "T-415": "done"},
        moved=moved or {},
        closed=closed or {},
    )


def _closure(bug: str, **over: Any) -> dict[str, Any]:
    """A well-formed closure row a control can then break one field at a time."""
    row: dict[str, Any] = {
        "kind": "row_closed",
        "wave": "W-001",
        "bug": bug,
        "at": "2026-11-18T11:00:00+00:00",
        "rail": "python3 scripts/check_review_class.py",
        "rc": 0,
        "closed_by": "conductor",
    }
    row.update(over)
    return row


def _part_text(lane_a: str, lane_b: str, ranked: str = "") -> str:
    """A partition fixture in the artifact's own shape: a heading carrying its count, then a prefixed-then-bare list."""
    body = (f"## LANE-A \u2014 2 (x)\n{lane_a}\n\n## LANE-B \u2014 1 (y)\n{lane_b}\n")
    if ranked:
        body += f"\n## The first wave\n\n| # | Bug |\n|---|---|\n{ranked}\n"
    return body


def selftest() -> int:
    """Known-answer controls driven straight at audit(), parse_partition() and command_fault(). No disk, no git.

    Every one of T-417's six clauses has at least one control that goes RED when the code stops enforcing it, and
    the two vocabularies (the command target kinds, the event kinds) each have a SET-EQUALITY control, because a
    name declared on one side and unimplemented on the other is the silent default this repository refuses.
    """
    cfg = _fixture_cfg()
    part = _fixture_partition()
    tracked = {"scripts/check_review_class.py"}
    grammar = re.compile(r"^##\s+(LANE-[A-Z])\s+[\u2014-]\s+(\d+)")
    shapes = list(cfg["closure"]["command_shapes"])
    cases: list[tuple[str, bool, tuple[int, list[str], list[str]]]] = []

    # ── clause 1: size, lane (DERIVED, never recorded), declaration, timestamp order ─────────────────────
    cases.append(("(1) a well-formed wave -> rc 0", True,
                  audit([_wave(["BUG-1", "BUG-2"], closed={"BUG-1": _closure("BUG-1")})], part, {"BUG-2"}, {},
                        cfg, tracked)))
    cases.append(("(1) a wave over max_rows_per_wave -> rc 1", False,
                  audit([_wave(["BUG-1", "BUG-2", "BUG-3", "BUG-4"])], part,
                        {"BUG-1", "BUG-2", "BUG-3", "BUG-4"}, {}, cfg, tracked)))
    cases.append(("(1) a row the partition places in LANE-B -> rc 1", False,
                  audit([_wave(["BUG-9"])], part, {"BUG-9"}, {}, cfg, tracked)))
    cases.append(("(1) a row the partition does not place at all -> rc 1", False,
                  audit([_wave(["BUG-77"])], part, {"BUG-77"}, {}, cfg, tracked)))
    cases.append(("(1) a wave declaring no rows -> rc 1", False,
                  audit([_wave([])], part, set(), {}, cfg, tracked)))
    cases.append(("(1) a wave declaring no reason -> rc 1", False,
                  audit([_wave(["BUG-1"], because="")], part, {"BUG-1"}, {}, cfg, tracked)))
    early = _wave(["BUG-1"])
    early.events_before_declaration = [{"kind": "row_closed", "at": "2026-11-18T09:00:00+00:00"}]
    cases.append(("(1) work stamped BEFORE the declaration -> rc 1", False,
                  audit([early], part, set(), {}, cfg, tracked)))
    second = Wave(name="W-002", declared_at="2026-11-18T12:00:00+00:00", because="why", rows=["BUG-3"],
                  corpus_acts={"T-409": "done", "T-415": "done"})
    cases.append(("(1) two open waves against max_concurrent_waves=1 -> rc 1", False,
                  audit([_wave(["BUG-1"]), second], part, {"BUG-1", "BUG-3"}, {}, cfg, tracked)))

    # ── (7) D-3570: a licence admits a non-zero code for ONE row and MUST EXPIRE with that row ──────────
    #: Two directions, because "the licence expired" is only half a rule: a licence for a row that IS still declared
    #: must stay quiet, or the check would refuse the very exception it exists to police.
    live_lic = dict(cfg["closure"])
    live_lic["pass_rc_licence"] = {"BUG-1": {"rc": 1, "decision": "D-3568"}}
    lic_cfg = dict(cfg)
    lic_cfg["closure"] = live_lic
    cases.append(("(7) a licence for a row the wave still declares -> rc 0", True,
                  audit([_wave(["BUG-1"])], part, {"BUG-1"}, {}, lic_cfg, tracked)))
    cases.append(("(7) a licence whose row NO wave declares any more -> rc 1", False,
                  audit([_wave(["BUG-2"])], part, {"BUG-1", "BUG-2"}, {}, lic_cfg, tracked)))

    # ── clause 2: a delegate cannot be the closer, and an unattributed closure is not a closure ──────────
    cases.append(("(2) a closure attributed to a delegate -> rc 1", False,
                  audit([_wave(["BUG-1"], closed={"BUG-1": _closure("BUG-1", closed_by="delegate")})], part,
                        {"BUG-2"}, {}, cfg, tracked)))
    cases.append(("(2) a closure with NO author -> rc 1", False,
                  audit([_wave(["BUG-1"], closed={"BUG-1": _closure("BUG-1", closed_by="")})], part,
                        {"BUG-2"}, {}, cfg, tracked)))

    # ── clause 3: the command resolves, it is the one the BUG names, rc is 0, and the register agrees ───
    cases.append(("(3) a closure naming no command -> rc 1", False,
                  audit([_wave(["BUG-1"], closed={"BUG-1": _closure("BUG-1", rail="")})], part, {"BUG-2"}, {},
                        cfg, tracked)))
    cases.append(("(3) a closure naming an untracked command -> rc 1", False,
                  audit([_wave(["BUG-1"], closed={"BUG-1": _closure("BUG-1", rail="python3 scripts/nope.py")})],
                        part, {"BUG-2"}, {}, cfg, tracked)))
    cases.append(("(3) a closure at rc=1 -> rc 1", False,
                  audit([_wave(["BUG-1"], closed={"BUG-1": _closure("BUG-1", rc=1)})], part, {"BUG-2"}, {}, cfg,
                        tracked)))
    cases.append(("(3) a closure the register still holds OPEN -> rc 1", False,
                  audit([_wave(["BUG-1"], closed={"BUG-1": _closure("BUG-1")})], part, {"BUG-1"}, {}, cfg, tracked)))
    cases.append(("(3) a closure with NO timestamp -> rc 1", False,
                  audit([_wave(["BUG-1"], closed={"BUG-1": _closure("BUG-1", at="")})], part, {"BUG-2"}, {}, cfg,
                        tracked)))
    cases.append(("(3) a row CLOSED in the register with no rail run recorded -> rc 1", False,
                  audit([_wave(["BUG-1"])], part, set(), {}, cfg, tracked)))
    cases.append(("(3) the command must be the rail the BUG names -> rc 1", False,
                  audit([_wave(["BUG-1"], closed={"BUG-1": _closure("BUG-1")})], part, {"BUG-2"}, {}, cfg, tracked,
                        {"BUG-1": {"scripts/some_other_rail.py"}})))
    cases.append(("(3) the command IS the rail the bug names -> rc 0", True,
                  audit([_wave(["BUG-1"], closed={"BUG-1": _closure("BUG-1")})], part, {"BUG-2"}, {}, cfg, tracked,
                        {"BUG-1": {"scripts/check_review_class.py"}})))
    cases.append(("(3) a bug that names NO rail accepts a tracked command -> rc 0", True,
                  audit([_wave(["BUG-1"], closed={"BUG-1": _closure("BUG-1")})], part, {"BUG-2"}, {}, cfg, tracked,
                        {"BUG-1": set()})))

    # ── clause 4: a move is dated, reasoned, to a declared lane, and TERMINAL ────────────────────────────
    move_ok = {"kind": "row_moved", "wave": "W-001", "bug": "BUG-2", "to_lane": "LANE-B",
               "at": "2026-11-18T11:00:00+00:00", "because": "needs a corpus artifact"}
    cases.append(("(4) a move with no reason -> rc 1", False,
                  audit([_wave(["BUG-2"], moved={"BUG-2": move_ok | {"because": ""}})], part, {"BUG-2"}, {}, cfg,
                        tracked)))
    cases.append(("(4) a move with no timestamp -> rc 1", False,
                  audit([_wave(["BUG-2"], moved={"BUG-2": move_ok | {"at": ""}})], part, {"BUG-2"}, {}, cfg,
                        tracked)))
    cases.append(("(4) a move to an undeclared lane -> rc 1", False,
                  audit([_wave(["BUG-2"], moved={"BUG-2": move_ok | {"to_lane": "LANE-Z"}})], part, {"BUG-2"}, {},
                        cfg, tracked)))
    cases.append(("(4) a row BOTH moved and closed -> rc 1", False,
                  audit([_wave(["BUG-1", "BUG-2"], closed={"BUG-1": _closure("BUG-1")},
                               moved={"BUG-1": move_ok | {"bug": "BUG-1"}})],
                        part, set(), {}, cfg, tracked)))
    cases.append(("(4) a well-formed move out of LANE-A -> rc 0", True,
                  audit([_wave(["BUG-2"], moved={"BUG-2": move_ok})], part, {"BUG-2"}, {}, cfg, tracked)))

    # ── clause 5: LANE-C is PARKED as a row that reads open ─────────────────────────────────────────────
    park = move_ok | {"to_lane": "LANE-C"}
    cases.append(("(5) a move to LANE-C with no parked row -> rc 1", False,
                  audit([_wave(["BUG-2"], moved={"BUG-2": park})], part, {"BUG-2"}, {}, cfg, tracked)))
    cases.append(("(5) a move to LANE-C parked on a row that is not open -> rc 1", False,
                  audit([_wave(["BUG-2"], moved={"BUG-2": park | {"parked": "T-404"}})], part, {"BUG-2"},
                        {"T-404": "done"}, cfg, tracked)))
    cases.append(("(5) a move to LANE-C parked on an OPEN row -> rc 0", True,
                  audit([_wave(["BUG-2"], moved={"BUG-2": park | {"parked": "T-404"}})], part, {"BUG-2"},
                        {"T-404": "open"}, cfg, tracked)))

    # ── clause 6: the corpus observation is RECORDED, and it must have seen every named act `done` ───────
    silent = Wave(name="W-003", declared_at="2026-11-18T10:00:00+00:00", because="why", rows=["BUG-1"])
    cases.append(("(6) a declaration with NO corpus observation -> rc 1", False,
                  audit([silent], part, {"BUG-1"}, {}, cfg, tracked)))
    writing = Wave(name="W-004", declared_at="2026-11-18T10:00:00+00:00", because="why", rows=["BUG-1"],
                   corpus_acts={"T-409": "done", "T-415": "open"})
    cases.append(("(6) a declaration made while an act was writing -> rc 1", False,
                  audit([writing], part, {"BUG-1"}, {}, cfg, tracked)))
    partial = Wave(name="W-005", declared_at="2026-11-18T10:00:00+00:00", because="why", rows=["BUG-1"],
                   corpus_acts={"T-409": "done"})
    cases.append(("(6) a declaration that observed only SOME named acts -> rc 1", False,
                  audit([partial], part, {"BUG-1"}, {}, cfg, tracked)))
    unrecorded = _fixture_cfg()
    unrecorded["corpus_acts"]["record_observation"] = False
    cases.append(("(6) with record_observation false the observation is not required -> rc 0", True,
                  audit([silent], part, {"BUG-1"}, {}, unrecorded, tracked)))

    # ── the partition reconciles against ITSELF, and a silent degradation is a fault ────────────────────
    ok_part, ok_faults = parse_partition(_part_text("BUG-1, 2", "BUG-9", "| 1 | **BUG-1** |"),
                                         ["LANE-A", "LANE-B"], "The first wave", grammar, "LANE-A", True)
    cases.append(("partition: a reading that sums to its headers -> no fault", True, (1 if ok_faults else 0, [], [])))
    cases.append(("partition: a bare number after the prefix IS read as a bug", True,
                  (0 if ok_part.lanes["LANE-A"] == ["BUG-001", "BUG-002"] else 1, [], [])))
    _p, bad_faults = parse_partition("## LANE-A \u2014 3 (x)\nBUG-1, 2\n\n## LANE-B \u2014 1 (y)\nBUG-9\n",
                                     ["LANE-A", "LANE-B"], "The first wave", grammar, "LANE-A", True)
    cases.append(("partition: a reading that does NOT sum to its headers -> a fault", False,
                  (1 if bad_faults else 0, [], [])))
    _p, double_faults = parse_partition("## LANE-A \u2014 2 (x)\nBUG-1, 2\n\n## LANE-B \u2014 1 (y)\nBUG-2\n",
                                        ["LANE-A", "LANE-B"], "The first wave", grammar, "LANE-A", True)
    cases.append(("partition: a bug listed in TWO lanes -> a fault", False, (1 if double_faults else 0, [], [])))
    _p, ranked_faults = parse_partition(_part_text("BUG-1, 2", "BUG-9", "| 1 | **BUG-9** |"),
                                        ["LANE-A", "LANE-B"], "The first wave", grammar, "LANE-A", True)
    cases.append(("partition: a RANKED row that is not in LANE-A -> a fault", False,
                  (1 if ranked_faults else 0, [], [])))
    _p, absent_faults = parse_partition(_part_text("BUG-1, 2", "BUG-9"), ["LANE-A", "LANE-B"], "The first wave",
                                        grammar, "LANE-A", True)
    cases.append(("partition: ranked_required with NO ranked section -> a fault (it used to degrade to rc 0)", False,
                  (1 if absent_faults else 0, [], [])))
    _p, optional_faults = parse_partition(_part_text("BUG-1, 2", "BUG-9"), ["LANE-A", "LANE-B"], "The first wave",
                                          grammar, "LANE-A", False)
    cases.append(("partition: ranked_required false tolerates a missing ranked section", True,
                  (1 if optional_faults else 0, [], [])))
    _p, deep_faults = parse_partition("## LANE-A \u2014 1 (x)\nBUG-1\n\n### a subsection\nBUG-2\n",
                                      ["LANE-A", "LANE-B"], "The first wave", grammar, "LANE-A", False)
    cases.append(("partition: a deeper heading ENDS the section (its ids do not join the lane above)", True,
                  (0 if _p.lanes["LANE-A"] == ["BUG-001"] else 1, [], [])))

    # ── the two vocabularies: SET EQUALITY, so a name on one side and not the other fails ───────────────
    declared_kinds = {str(k) for k in cfg["closure"]["target_kinds"]}
    cases.append(("vocabulary: every declared target kind has a resolver AND every resolver is declared", True,
                  (0 if declared_kinds == set(TARGET_RESOLVERS) else 1, [], [])))
    cases.append(("vocabulary: an undeclared target kind is refused", True,
                  (0 if command_fault("python3 scripts/check_review_class.py",
                                      [{"interpreter": "python3", "target": "by_magic"}], tracked) else 1, [], [])))
    cases.append(("command: an untracked command -> a reason", True,
                  (0 if command_fault("python3 scripts/nope.py", shapes, tracked) else 1, [], [])))
    cases.append(("command: a tracked command -> no reason", True,
                  (0 if command_fault("python3 scripts/check_review_class.py --selftest", shapes, tracked) is None
                   else 1, [], [])))
    cases.append(("command: an undeclared interpreter -> a reason", True,
                  (0 if command_fault("ruby scripts/check_review_class.py", shapes, tracked) else 1, [], [])))
    declared_events = {str(k) for k in cfg["journal"]["events"]}
    cases.append(("vocabulary: an event kind outside the declared set is a fold fault", False,
                  (1 if fold([{"kind": "wave_rewritten", "wave": "W-001"}], sorted(declared_events))[1] else 0,
                   [], [])))

    held = 0
    #: THE DENOMINATOR IS COMPUTED ONCE (BUG-1597, D-3572). MEASURED 2026-11-18: this selftest printed
    #: "controls 52/52 held" and returned rc 1, because the tail compared `held` (which counts the five licence
    #: controls) against `len(cases)` (which does not). A selftest that ALWAYS reds is a selftest whose red means
    #: nothing - the BUG-574 class inverted - and it survived only because callers read the printed LINE instead of
    #: the exit code. Every count below is now derived from ONE total, so adding a control cannot re-open the gap.
    LICENCE_CONTROLS = 5
    PAIRING_CONTROLS = 3
    total = len(cases) + LICENCE_CONTROLS + PAIRING_CONTROLS
    #: D-3568: the pass_rc LICENCE is an EXCEPTION to a closure gate, so it carries its own controls in BOTH
    #: directions. An exception nobody can see refuse is an exception that will grow; each case below is a way a
    #: licence could be abused, and the answer is the answer the predicate must give.
    lic = dict(cfg["closure"])
    lic["closed_rc"] = 0
    licensed = {"BUG-9001": {"rc": 1, "decision": "D-3568"}}
    lic["pass_rc_licence"] = licensed
    for label, want, args in (
        ("licence: the REQUIRED code passes with no licence at all", True, (lic, "BUG-9002", 0, 0)),
        ("licence: the declared code passes for the DECLARED bug", True, (lic, "BUG-9001", 1, 0)),
        ("licence: a different non-zero code is still refused", False, (lic, "BUG-9001", 2, 0)),
        ("licence: the same code is refused for a bug with NO licence", False, (lic, "BUG-9002", 1, 0)),
        ("licence: a licence naming a decision the register does not carry is refused", False,
         ({"closed_rc": 0, "pass_rc_licence": {"BUG-9003": {"rc": 1, "decision": "D-999999"}}}, "BUG-9003", 1, 0)),
    ):
        got = rc_admitted(*args)
        ok = got == want
        held += int(ok)
        print(f"  {'PASS' if ok else 'FAIL'}  {label} ({'admitted' if got else 'refused'})")
        if not ok:
            print(f"  controls {held}/{total} held")
            return 1

    #: D-3572: THE PAIRING RULE, because a batch closure's only new way to go wrong is pairing the wrong rail with
    #: the wrong bug - and an append-only ledger cannot take such a row back. Three cases: the broadcast, the full
    #: pairing, and the count mismatch that must refuse rather than zip to the shorter length.
    for label, want, got in (
        ("batch: one --rail/--rc BROADCAST to every --bug",
         [("A", "r", 0), ("B", "r", 0)], pair_specs(["A", "B"], ["r"], [0])),
        ("batch: one rail and rc per bug, PAIRED IN ORDER",
         [("A", "r1", 0), ("B", "r2", 1)], pair_specs(["A", "B"], ["r1", "r2"], [0, 1])),
        ("batch: counts that cannot pair are REFUSED, never zipped to the shorter length",
         None, pair_specs(["A", "B", "C"], ["r1", "r2"], [0, 1, 0])),
    ):
        ok = got == want
        held += int(ok)
        print(f"  {'PASS' if ok else 'FAIL'}  {label} ({got})")
        if not ok:
            print(f"  controls {held}/{total} held")
            return 1

    for label, want_green, (rc, faults, _notes) in cases:
        got_green = rc == 0
        ok = got_green == want_green
        held += int(ok)
        detail = "" if ok else f"  rc={rc} faults={faults[:2]}"
        print(f"  {'PASS' if ok else 'FAIL'}  {label} ({'rc 0' if got_green else 'rc 1'}){detail}")
    print(f"  controls {held}/{total} held")
    return 0 if held == total else 1


def main(argv: list[str] | None = None) -> int:
    """The five verbs: selftest, audit (default), declare-wave, move, close. Nothing else is a flag."""
    parser = argparse.ArgumentParser(description="The LANE-A wave ledger and its six declared clauses (T-417).")
    parser.add_argument("--selftest", action="store_true", help="run the known-answer controls (no disk, no git)")
    parser.add_argument("--declare-wave", action="store_true", help="declare the next wave from the reading")
    parser.add_argument("--move", action="store_true", help="record that a row belongs in another lane")
    parser.add_argument("--close", action="store_true", help="record a conductor's rail run closing a row")
    parser.add_argument("--bug", action="append", help="the row a --move or --close acts on (repeatable for --close)")
    parser.add_argument("--to", help="the lane a --move sends the row to (journal.move_targets)")
    parser.add_argument("--parked", help="the OPEN register row a move to park_target is parked on")
    parser.add_argument("--rail", action="append", help="the command a --close re-ran (closure.command_shapes)")
    parser.add_argument("--rc", type=int, action="append", default=None, help="the rc the conductor observed for --rail")
    parser.add_argument("--closed-by", help="who ran the rail: required, and must equal closure.conductor_token")
    parser.add_argument("--because", default="", help="why - required by --declare-wave and --move")
    parser.add_argument("--rows", type=int, default=None, help="--declare-wave size (capped by rules.max_rows_per_wave)")
    args = parser.parse_args(argv)
    if args.selftest:
        return selftest()
    cfg = load_config()
    if args.declare_wave:
        return declare_wave(cfg, args.because, args.rows)
    if args.move:
        if not (args.bug and args.to):
            parser.error("--move needs --bug and --to")
        return move_row(cfg, bug_id(args.bug[0]), str(args.to), args.because, args.parked)
    if args.close:
        if not (args.bug and args.rail and args.closed_by) or not args.rc:
            parser.error("--close needs --bug, --rail, --rc and --closed-by - a closure with no author is "
                         "indistinguishable from a delegate's")
        #: A BATCH IS ONE ACT (D-3572). One --rail/--rc per --bug, or a single one of either broadcast to all, so the
        #: common case stays one line and the batched case cannot silently pair the wrong rail with the wrong bug.
        bugs = [bug_id(b) for b in args.bug]
        specs = pair_specs(bugs, [str(r) for r in args.rail], [int(x) for x in args.rc])
        if specs is None:
            parser.error(f"--close got {len(bugs)} --bug, {len(args.rail)} --rail and {len(args.rc)} --rc: give one "
                         "of each per bug, or exactly one --rail/--rc to broadcast")
        return close_rows(cfg, specs, str(args.closed_by))
    return live(cfg)


if __name__ == "__main__":
    sys.exit(main())
