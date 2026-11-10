#!/usr/bin/env python3
"""delegate_journal.py - the TRACE a delegated run leaves, written BEFORE and AFTER it (T-168 / BUG-844 / D-3036).

WHY THIS EXISTS (measured, not asserted)
    MEASURED 2026-10-16: three delegates were launched for independent read-only work and the harness reported all
    three as cancelled before they finished. ONE of them had ALREADY written its artifact (6,573 B on disk,
    temp/draft_diagnose_skill_20261016.md) and the other two had written nothing - and NOTHING ON DISK DISTINGUISHED
    THE TWO STATES. The delegation ECONOMY was measured (the harness's own cost ledger, config/delegation_economy.yaml)
    while the delegation ACT was not, so a STALL, a KILL and a SUCCESS were ONE observation to every later reader.
    That made the standing rule ("delegate to the right local model, in parallel") UNVERIFIABLE, and a rule that
    cannot be verified decays into a habit (BUG-844).

THE RULE (D-3036, AGENTS.md#working_rules)
    AN ACT THAT LEAVES NO TRACE DID NOT HAPPEN. A delegated run therefore declares, BEFORE it starts, its PURPOSE, its
    MODEL, the exact FILES IT MAY WRITE and its WALL BUDGET; it records its END STATE and its ARTIFACTS afterwards,
    and each artifact is VERIFIED ON DISK rather than claimed. The start row is written BEFORE the call, so a call
    that hangs or is killed cannot lose its own record - the row is ALREADY there and reads OPEN.

WHAT THIS SCRIPT IS NOT
    It is not a scheduler and it does not judge answers. It settles three mechanical things: PRESENCE (a row exists),
    CONTRAST (an open run against an ended one) and BUDGET (elapsed time against the declared wall budget). Whether
    an artifact is GOOD is R5's question (generator != verifier) and whether an answer is RIGHT is the verifier's.
    The MODEL is recorded because it is the JOIN KEY to the harness's own cost ledger: this file restates NO price
    and NO tier, because a second home for a measured fact IS the drift (C12).

THE ONE ENTRY POINT
    python3 scripts/delegate_journal.py start --purpose "..." --model <name> --may-write <repo path|none> \\
        [--may-write ...] --budget-s <seconds>        # BEFORE the call; prints the id and the END command owed
    python3 scripts/delegate_journal.py end --id <id> --state <done|failed|cancelled|noop> [--artifact <path>] [--note ...]
    python3 scripts/delegate_journal.py status [--all] [--json]
    python3 scripts/delegate_journal.py --selftest

EXIT CONTRACT (BUG-457 tri-state)
    start | end: 0 the row is RECORDED | 1 REFUSED - an undeclared word, a claim that does not resolve into this
        repository, a claim another OPEN run already holds, or an artifact the disk contradicts. A refused end writes
        NOTHING, so a run whose artifact is missing STAYS OPEN and is NAMED by status: a false success cannot be
        recorded, and the honest alternative (--state failed) is always available.
    status: 0 nothing is open | 1 a JOURNAL FAULT (a line that is not a row, a duplicate start, an end with no
        start) | 2 an OPEN run past its declared budget - OWNER-OWED, loud and NOT fatal (BUG-457).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import uuid
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

# IMPORTED AFTER the sys.path insert DELIBERATELY: this script is invoked as "python3 scripts/delegate_journal.py",
# so the repository root is not yet on the path and the ONE append primitive cannot be imported at the top (the
# append is proved as a SUFFIX and receipted, BUG-560/D-2685 - it is not re-implemented here).
from scripts.lib.write_guard import append_lines  # noqa: E402

WRITER = "scripts/delegate_journal.py"
SURFACE_REL = "config/agent_surface.yaml"
OWNERSHIP_REL = "config/artifact_ownership.yaml"
LOGGING_KEY = "logging"
ARTIFACTS_KEY = "artifacts"
ROW_KIND = "row"
REQUIRED_KEYS: tuple[str, ...] = ("journal", "id_prefix", "row_schema_version", "end_states",
                                  "artifact_required_states", "read_only_token", "max_rows_read", "budget_required",
                                  "verified_artifacts_required", "noop", "per_run_cost_ceiling_usd", "coverage")
DIGEST_CHUNK = 1024 * 1024
STAMP_LEN = 16
PURPOSE_WIDTH = 78
ACCOUNT_LABEL_WIDTH = 30
ID_HEX = 4
VERDICT_OK = 0
VERDICT_FAULT = 1
VERDICT_OWNER_OWED = 2

#: BUG-1374 (owner-approved 2026-11-10): THE CLASSES A HARNESS SESSION ROW CAN FALL INTO. The coverage reading used
#: to have TWO outcomes - journaled, or a fault - so a 12-second row that billed nothing and an unjournaled PAID
#: delegate read the same way, and the faults it reported from 2026-11-02 onward were 5 of 22 where the truth is
#: 0 of 22. Each row now falls into exactly ONE class, the classes are reported as an account rather than collapsed
#: into a verdict, and ONE of them is a fault.
ACT_NOT_A_DELEGATE = "not_a_delegate"      # a conductor/user sitting - the coverage question is about delegates
ACT_BEFORE_EPOCH = "before_epoch"          # outside the declared boundary; excluded AND counted as not-examined
ACT_ATTEMPT = "attempt"                    # spent nothing: a birth that never became an act (never a fault)
ACT_LEGACY = "legacy"                      # a named act that predates the carrier rule (never a fault)
ACT_JOURNALED = "journaled"                # an end row names it - the strongest trace this repo can write
ACT_STORE_CARRIED = "store_carried"        # carried by the harness store, which IS a declared carrier (clause ii)
ACT_OVER_CEILING = "over_ceiling"          # spent more than the declared per-run ceiling - THE fault (clause iii)
#: WHICH CLASSES ARE FAULTS. One, and it is the money: D-3370 bounded the RUN at `start`, a boundary only the
#: journal path passes through, so a session born natively was bounded by nothing at all.
FAULT_CLASSES: tuple[str, ...] = (ACT_OVER_CEILING,)


def parse_stamp_local(text: str) -> datetime | None:
    """Parse a LOCAL wall-clock stamp ('YYYY-MM-DD HH:MM:SS'), the clock `sessions.created_at` is written in.

    WHY A SECOND PARSER EXISTS AT ALL (BUG-1331): the journal's own stamps are UTC ISO and the harness's session
    store is local wall clock. Comparing one to the other without converting is how a coverage reading acquires a
    silent one-hour hole - so the boundary is compared in the store's OWN clock and never converted.

    Args:
        text: the declared epoch.

    Returns:
        The naive local datetime, or None when the text is not that shape (the caller decides whether that is fatal).
    """
    try:
        return datetime.strptime(str(text).strip(), "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return None


def _surface() -> dict[str, Any]:
    """Read the DECLARED logging block fail-closed (C12: this file restates no value of its own).

    An absent block, an absent key, an undeclared end state, or an artifact-required state outside the declared
    end-state vocabulary is FATAL at load: a journal whose own rules are inferred is a journal that can be made to
    accept anything by editing the thing it reads. `read_only_token` must NOT be a path-shaped word, or a caller
    writing a real path would be read as declaring that it writes nothing (the D-3034 shape, inverted).
    """
    cfg = yaml.safe_load((REPO_ROOT / SURFACE_REL).read_text(encoding='utf-8')) or {}
    block = cfg.get(LOGGING_KEY)
    if not isinstance(block, dict):
        raise SystemExit("FATAL (" + WRITER + "): " + SURFACE_REL + " declares no '" + LOGGING_KEY
                         + "' block - a journal with no declared home is a file nobody owns (C12/C16)")
    for key in REQUIRED_KEYS:
        if block.get(key) in (None, "", []):
            raise SystemExit("FATAL (" + WRITER + "): " + SURFACE_REL + "#" + LOGGING_KEY + "." + key
                             + " is ABSENT - a missing declaration is the error, never a default (D-2644)")
    states = [str(s) for s in block["end_states"]]
    extra = [s for s in (str(x) for x in block["artifact_required_states"]) if s not in states]
    if extra:
        raise SystemExit("FATAL (" + WRITER + "): artifact_required_states names " + repr(extra)
                         + " which end_states does not declare - an end state that must carry an artifact and is not "
                           "an end state is a contradiction, not a policy (C16)")
    if "/" in str(block["read_only_token"]):
        raise SystemExit("FATAL (" + WRITER + "): read_only_token " + repr(block["read_only_token"])
                         + " is path-shaped - a token that looks like a claim cannot declare the absence of one")
    noop = block["noop"]
    if not isinstance(noop, dict) or not str(noop.get("state") or ""):
        raise SystemExit("FATAL (" + WRITER + "): " + SURFACE_REL + "#" + LOGGING_KEY
                         + ".noop must name the state it governs - a gate whose subject is inferred gates "
                           "nothing (C12)")
    if str(noop["state"]) not in states:
        raise SystemExit("FATAL (" + WRITER + "): noop.state " + repr(noop["state"])
                         + " is not in end_states " + repr(states) + " - a gate for an undeclared word is dead")
    if str(noop["state"]) in [str(s) for s in block["artifact_required_states"]]:
        raise SystemExit("FATAL (" + WRITER + "): noop.state " + repr(noop["state"])
                         + " is ALSO artifact-required - 'wrote nothing by design' and 'must show its artifact' "
                           "cannot both be true of one word (C16)")
    # T-358: the run's bounded axis. A ceiling that is absent, zero, or non-numeric leaves every paid delegate
    # unbounded while reading like a policy, which is the state this key was added to end (C16, never a default).
    try:
        ceiling = float(block["per_run_cost_ceiling_usd"])
    except (TypeError, ValueError):
        raise SystemExit("FATAL (" + WRITER + "): " + SURFACE_REL + "#" + LOGGING_KEY
                         + ".per_run_cost_ceiling_usd is not a number - an unreadable ceiling bounds nothing") from None
    if not ceiling > 0:
        raise SystemExit("FATAL (" + WRITER + "): per_run_cost_ceiling_usd must be > 0 (got " + repr(ceiling)
                         + ") - a zero ceiling would refuse every delegated run while claiming to bound it")
    # BUG-1331: the coverage declaration. Every limb is required: an epoch that is absent makes every session a
    # candidate, and a legacy list that is absent makes the 14 named acts vanish rather than being declared debt.
    cov = block["coverage"]
    if not isinstance(cov, dict):
        raise SystemExit("FATAL (" + WRITER + "): " + SURFACE_REL + "#" + LOGGING_KEY
                         + ".coverage is not a mapping - a blind spot declared as a word is still a blind spot")
    for key in ("epoch", "scan_depth", "legacy_unjournaled", "zero_spend_class"):
        if cov.get(key) in (None, "", []):
            raise SystemExit("FATAL (" + WRITER + "): coverage." + key + " is ABSENT - the reader cannot say what it "
                             "covered and what it did not (BUG-1331/C16)")
    #: BUG-1374 clause (i): the word the reading prints for a session that billed nothing is DECLARED, and refused
    #: here if it names a class the code never assigns. A declared name the reader cannot produce is a comment.
    if str(cov["zero_spend_class"]) != ACT_ATTEMPT:
        raise SystemExit("FATAL (" + WRITER + "): coverage.zero_spend_class " + repr(cov["zero_spend_class"])
                         + " is not " + repr(ACT_ATTEMPT) + " - the reader assigns that class by measurement, so a "
                           "declaration naming another word would print a class nothing can be in (C16)")
    if parse_stamp_local(str(cov["epoch"])) is None:
        raise SystemExit("FATAL (" + WRITER + "): coverage.epoch " + repr(cov["epoch"])
                         + " is not 'YYYY-MM-DD HH:MM:SS' - sessions.created_at is LOCAL time and the boundary is "
                           "compared in that same clock, never against a UTC stamp (the BUG-1331 trap)")
    if int(cov["scan_depth"]) <= len(cov["legacy_unjournaled"]):
        raise SystemExit("FATAL (" + WRITER + "): coverage.scan_depth " + str(cov["scan_depth"])
                         + " does not exceed the " + str(len(cov["legacy_unjournaled"]))
                         + " declared legacy row(s) - the reading could never reach past them")
    return block


LOGGING: dict[str, Any] = _surface()
JOURNAL: Path = (REPO_ROOT / str(LOGGING["journal"])).resolve()


def now_utc() -> datetime:
    """The one clock this reader uses, so two rows written in one sitting are comparable."""
    return datetime.now(UTC)


def shift(when: datetime, seconds: float) -> datetime:
    """A moment `seconds` away from `when`, so a control about TIME is synthetic rather than waited for."""
    return when + timedelta(seconds=seconds)


def stamp(when: datetime) -> str:
    """Render a timestamp as ISO-8601 UTC to the second - a row is read by a human before a machine."""
    return when.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_stamp(text: str) -> datetime | None:
    """Parse a row's own stamp; an unreadable stamp is a fault, never silently read as 'now' (C16)."""
    try:
        return datetime.strptime(str(text), "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)
    except (ValueError, TypeError):
        return None


def rel_of(path: Path, root: Path) -> str:
    """Render a path relative to the tree when it inside it, absolute when it is not (a fact, not a preference)."""
    try:
        return str(path.relative_to(root))
    except ValueError:
        return str(path)


def claim_path(raw: str, root: Path) -> tuple[Path | None, str]:
    """Resolve ONE --may-write claim, or return the reason it is not a claim (D-3034: a declaration must resolve).

    A claim that resolves OUTSIDE the tree is refused: a delegate that may write outside the repository cannot be
    held to any receipt this repository keeps, which is the shape BUG-818c measured (a copy landing in a synced
    tree). The read-only token is a separate argument, never an omission: an absent --may-write is refused, so
    "I forgot" can never read as "this run wrote nothing".
    """
    text = str(raw).strip()
    if not text:
        return None, "an empty --may-write is not a claim"
    cand = Path(text)
    full = cand if cand.is_absolute() else (root / cand)
    try:
        resolved = full.resolve()
    except OSError as exc:
        return None, "the claim " + repr(text) + " does not resolve: " + str(exc)
    root_r = root.resolve()
    if resolved != root_r and root_r not in resolved.parents:
        return None, ("the claim " + repr(text) + " resolves to " + str(resolved) + ", OUTSIDE " + str(root_r)
                      + " - work that leaves the repository leaves the receipts behind (BUG-818c)")
    return resolved, ""


def read_rows(path: Path) -> tuple[list[dict[str, Any]], list[str]]:
    """Read every row in order; a line that is not a row is a FAULT, never a silent skip (C16).

    Forgiving readers are how a journal acquires a hole nobody can name: a reader that skips its unreadable line
    reports a SHORTER history as if it were the whole one (the BUG-767 defect class). The read bound is declared
    (max_rows_read) and passing it is REPORTED, because a reader that truncates quietly is a reader that lies.
    """
    if not path.exists():
        return [], []
    rows: list[dict[str, Any]] = []
    faults: list[str] = []
    limit = int(LOGGING["max_rows_read"])
    for n, line in enumerate(path.read_text(encoding='utf-8').splitlines(), start=1):
        if not line.strip():
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError as exc:
            faults.append("line " + str(n) + " is not JSON (" + str(exc) + ") - repair the artifact, never the reader")
            continue
        if not isinstance(obj, dict) or not str(obj.get(ROW_KIND) or ""):
            faults.append("line " + str(n) + " is not a row (no '" + ROW_KIND + "' key)")
            continue
        rows.append(obj)
    if len(rows) > limit:
        faults.append("the journal carries " + str(len(rows)) + " rows, past the declared read bound " + str(limit)
                      + " - the reading below is COMPLETE for the file, and the bound asks for an archive rather "
                        "than a bigger reader")
    return rows, faults


def fold(rows: Sequence[dict[str, Any]]) -> tuple[dict[str, dict[str, Any]], list[str]]:
    """Fold rows into runs; a duplicate start and an end with no start are FAULTS (an act has ONE beginning).

    PURE over its input, so the controls that drive it are synthetic and this repository's own journal can never
    make one pass (BUG-492).
    """
    runs: dict[str, dict[str, Any]] = {}
    faults: list[str] = []
    for row in rows:
        kind = str(row.get(ROW_KIND))
        run = str(row.get("run") or "")
        if not run:
            faults.append("a " + kind + " row names no run id")
            continue
        if kind == "start":
            if run in runs:
                faults.append("run " + run + " carries TWO start rows - an act has one beginning")
                continue
            runs[run] = {"start": row}
        elif kind == "end":
            if run not in runs:
                faults.append("run " + run + " carries an end row and NO start row - the trace begins before the act")
                continue
            if runs[run].get("end"):
                faults.append("run " + run + " is ended TWICE")
                continue
            runs[run]["end"] = row
        else:
            faults.append("run " + run + " carries an undeclared row kind " + repr(kind))
    return runs, faults


def open_runs(runs: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    """The runs that have a beginning and no end - the only rows a budget can speak about."""
    return [runs[k] for k in runs if not runs[k].get("end")]


def claims_of(run: dict[str, Any]) -> list[str]:
    """The claims a run declared, as written - a reader compares what the writer was TOLD it may touch."""
    return [str(x) for x in (run["start"].get("may_write") or [])]


def elapsed_s(run: dict[str, Any], when: datetime) -> float | None:
    """Seconds from a run's own start stamp to `when`; None when the stamp is unreadable (a fault, never a zero)."""
    began = parse_stamp(str(run["start"].get("started_utc") or ""))
    if began is None:
        return None
    return round((when - began).total_seconds(), 1)


def overdue_runs(runs: Sequence[dict[str, Any]], when: datetime) -> list[dict[str, Any]]:
    """PURE: the open runs past their DECLARED wall budget - the reading that is owner-owed, never a shrug."""
    out: list[dict[str, Any]] = []
    for run in runs:
        budget = run["start"].get("budget_s")
        spent = elapsed_s(run, when)
        if budget in (None, "") or spent is None:
            continue
        if float(spent) > float(budget):
            out.append(run)
    return out


def claim_faults(new: Sequence[Path], runs: dict[str, dict[str, Any]], root: Path) -> list[str]:
    """PURE: the C21/C23 refusal - two runs that may write ONE file may not be open at the same time.

    Two delegates writing one file is not parallelism, it is interleaving, and the loser is whichever wrote first
    (C23). A DIRECTORY claim contains a file claim, so the comparison is not equality alone: containment counts,
    which is what makes partitioning by directory honest rather than a way around the rule.
    """
    faults: list[str] = []
    for path in new:
        for run in open_runs(runs):
            for held in claims_of(run):
                held_path, _why = claim_path(held, root)
                if held_path is None:
                    continue
                if path == held_path:
                    faults.append("run " + str(run["start"].get("run")) + " already HOLDS " + rel_of(path, root)
                                  + " - a file two runs may write is written by neither of them reliably (C21/C23)")
                elif path in held_path.parents or held_path in path.parents:
                    faults.append("run " + str(run["start"].get("run")) + " holds " + rel_of(held_path, root)
                                  + ", which CONTAINS " + rel_of(path, root) + " - partition the work, or end the "
                                    "run that holds it")
    return faults


def start_faults(run_id: str, purpose: str, model: str, claims: Sequence[Path], read_only: bool, budget_s: Any,
                 runs: dict[str, dict[str, Any]], declared: str, rule: dict[str, Any], root: Path,
                 *, budget_usd: Any = None) -> list[str]:
    """PURE: what must hold for a delegated run to have a RECORDED BEGINNING (T-168: one control per limb).

    `declared` is the mutability the artifact register states for the journal - empty when the journal is not
    declared at all, which is D-401 drift rather than a policy choice.

    `budget_usd` is the run's declared COST bound (T-358). It is refused ABOVE the declared ceiling rather than
    clamped to it: a silently narrowed budget would make the run look compliant while spending what it asked for,
    and a ceiling that rewrites a request is not a gate (C16).
    """
    faults: list[str] = []
    if run_id in runs:
        faults.append("the run id " + run_id + " already exists - a trace is never reused")
    if not str(purpose).strip():
        faults.append("no --purpose: a row that cannot say WHAT the run is for cannot be read by the next agent")
    if not str(model).strip():
        faults.append("no --model: the model is the JOIN KEY to the harness cost ledger, so a row without it joins "
                      "nothing (and this journal restates no price of its own, C12)")
    if bool(rule["budget_required"]) and budget_s in (None, ""):
        faults.append("no --budget-s: a run with no declared budget can never be OVERDUE, so it can never be "
                      "reported - the budget is what turns silence into a reading")
    if isinstance(budget_s, int) and budget_s <= 0:
        faults.append("--budget-s must be a positive number of seconds")
    if read_only and claims:
        faults.append("--may-write names paths AND the read-only token: the two claims contradict each other")
    if not read_only and not claims:
        faults.append("no --may-write: name every file this run may write, or the read-only token "
                      + repr(rule["read_only_token"]) + " - an OMISSION is not a claim (D-3034)")
    if not declared:
        faults.append("the journal " + rel_of(JOURNAL, REPO_ROOT) + " is NOT declared in " + OWNERSHIP_REL
                      + " - add it under 'artifacts:' with 'mutability: append_only' and this writer as "
                        "'writer_of_record' (D-401: a governed artifact with no declared home is a file nobody owns)")
    # T-358: the COST bound. Absent is not fatal here because it resolves to the DECLARED ceiling (never to
    # infinity): the run is bounded either way, so the gate the key exists for is closed without a caller learning
    # a new required flag. A number ABOVE the ceiling is refused, because that is a request the policy cannot meet.
    ceiling = float(rule["per_run_cost_ceiling_usd"])
    if budget_usd not in (None, ""):
        try:
            asked = float(budget_usd)
        except (TypeError, ValueError):
            faults.append("--budget-usd " + repr(budget_usd) + " is not a number - an unreadable budget is not a bound")
            asked = None
        if asked is not None and asked <= 0:
            faults.append("--budget-usd must be positive (got " + repr(asked) + ") - zero USD is not a budget")
        elif asked is not None and asked > ceiling:
            faults.append("--budget-usd " + repr(asked) + " exceeds the declared per-run ceiling " + repr(ceiling)
                          + " USD (" + SURFACE_REL + "#" + LOGGING_KEY + ".per_run_cost_ceiling_usd) - a delegated run "
                            "may not request more than the policy grants; raise the ceiling by decision, not by "
                            "passing a bigger number")
    faults.extend(claim_faults(claims, runs, root))
    return faults


def end_faults(run_id: str, state: str, proofs: Sequence[dict[str, Any]], runs: dict[str, dict[str, Any]],
               rule: dict[str, Any]) -> list[str]:
    """PURE: what must hold for a run to have a RECORDED END - and the two limbs that refuse a false success.

    A 'done' whose artifact is ABSENT is refused rather than recorded, and the refusal leaves the row OPEN: the
    false success has no home in the file, and `status` names the run until the caller either leaves the artifact
    or records the honest word (failed). An artifact-required state with no artifact named is the same refusal one
    step earlier (verified_artifacts_required, AGENTS.md#working_rules).
    """
    faults: list[str] = []
    run = runs.get(run_id)
    if run is None:
        faults.append("no start row for " + repr(run_id) + " - a trace begins BEFORE the act; an end with no "
                      "beginning cannot be read by anybody (append the start row, or do not claim the run)")
    elif run.get("end"):
        faults.append("run " + run_id + " is already ended - a trace has ONE end, and a second one would rewrite "
                      "the first (the artifact is append-only)")
    states = [str(s) for s in rule["end_states"]]
    if state not in states:
        faults.append("state " + repr(state) + " is not one of " + repr(states)
                      + " - the vocabulary is DECLARED, never inferred (C12)")
    required = [str(s) for s in rule["artifact_required_states"]]
    if bool(rule["verified_artifacts_required"]) and state in required and not proofs:
        faults.append("state " + repr(state) + " requires at least one --artifact: an act that leaves no trace did "
                      "not happen (D-3036), and a run that wrote nothing records the word that says so")
    noop = rule["noop"]
    if run is not None and state == str(noop["state"]):
        # BUG-1163: `noop` exists so a READ-ONLY run has a truthful end. It is a CLAIM, not an excuse, so it is
        # gated twice: only a run that declared the read-only token may use it, and it may not also name artifacts.
        if bool(noop["requires_read_only_start"]) and not bool(run["start"].get("read_only")):
            faults.append("state " + repr(state) + " says nothing was written BY DESIGN, but the start row declared "
                          "writable paths " + repr(claims_of(run)) + " - the word for 'there was nothing to claim' "
                          "may not erase a claim that was made (BUG-1163)")
        if bool(noop["forbids_artifacts"]) and proofs:
            faults.append("state " + repr(state) + " with " + str(len(proofs)) + " artifact(s) named is a "
                          "contradiction: one of the two rows is false, and the journal keeps neither kind of lie "
                          "(C16)")
    if bool(rule["verified_artifacts_required"]):
        absent = [str(p.get("path")) for p in proofs if not p.get("present")]
        if absent:
            faults.append("the disk CONTRADICTS the claim: " + ", ".join(absent) + " absent - a claimed artifact "
                          "that is not there is a NAMED fault (BUG-844); record --state failed, or leave the file. "
                          "Nothing was written, so the run STAYS OPEN and status will name it")
    return faults


def hash16(path: Path) -> str:
    """The repository's 16-hex content stamp: what proves the artifact read now is the artifact left behind."""
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(DIGEST_CHUNK), b""):
            digest.update(chunk)
    return digest.hexdigest()[:STAMP_LEN]


def artifact_proof(raw: str, root: Path) -> dict[str, Any]:
    """Verify ONE artifact ON DISK: present or absent, its bytes and its content stamp. A claim is never recorded."""
    cand = Path(str(raw))
    full = cand if cand.is_absolute() else (root / cand)
    proof: dict[str, Any] = {"path": rel_of(full, root), "present": False}
    try:
        if full.is_file():
            proof["bytes"] = full.stat().st_size
            proof["sha256_16"] = hash16(full)
            proof["present"] = True
    except OSError as exc:
        proof["error"] = str(exc)
    return proof


def declared_append_only(rel: str, ownership: dict[str, Any]) -> str:
    """Return the declared mutability of `rel` when it is declared append_only, else '' (the D-401 preflight)."""
    table = ownership.get(ARTIFACTS_KEY)
    if not isinstance(table, dict):
        return ""
    entry = table.get(rel)
    if not isinstance(entry, dict):
        return ""
    mutability = str(entry.get("mutability") or "")
    return mutability if mutability == "append_only" else ""


def ensure_ledger(path: Path) -> None:
    """Create an EMPTY ledger when the journal does not exist yet, so the FIRST run of a fresh tree is traceable.

    MEASURED 2026-10-16, by this route's own FIRST live `start`: the append primitive proves a SUFFIX, so it reads a
    pre-image first - and on a virgin tree there is no pre-image, so the first delegated run crashed with
    FileNotFoundError and its trace was LOST. An empty ledger is not a lie: it is ZERO ROWS, which is exactly the
    truth about a tree where no run has been declared yet, and the reader STATES that truth ("0 row(s)") rather than
    reporting an absence as an error. The creation is a bare create (an empty file has no content to lose) and the
    append that follows is STILL proved as a suffix over the file that now exists (BUG-560/D-2685).
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        path.touch()


def append_row(path: Path, row: dict[str, Any], writer: str, receipt: bool = True) -> None:
    """Append ONE row through the repository's append primitive (suffix-only proof + a mutation receipt, C6/D-2685).

    `receipt=False` is used by the controls only: a selftest that appended receipts to the live mutation journal
    would make every ladder run look like a mutation of this repository.
    """
    line = json.dumps(row, sort_keys=True, ensure_ascii=False)
    if "\n" in line or "\r" in line:
        raise SystemExit("FATAL (" + writer + "): the row would carry a line terminator - the ledger's own convention "
                         "is not the writer's to change (C16)")
    ensure_ledger(path)
    append_lines(path, [line], writer=writer, backup=False, journal=receipt)


def make_id(prefix: str, when: datetime) -> str:
    """A run id that is a WORD: the stamp makes it sortable, the suffix makes two runs in one second distinct."""
    return str(prefix) + when.strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:ID_HEX]


def start_main(argv: Sequence[str]) -> int:
    """Record the BEGINNING of a delegated run - BEFORE the call, so a hung call cannot lose its own row."""
    ap = argparse.ArgumentParser(prog=WRITER + " start", description="record a delegated run BEFORE it starts")
    ap.add_argument("--purpose", required=True)
    ap.add_argument("--model", required=True)
    ap.add_argument("--may-write", action="append", default=None)
    ap.add_argument("--budget-s", type=int, default=None)
    ap.add_argument("--budget-usd", type=float, default=None,
                    help="the run's COST bound; defaults to the declared per-run ceiling and may never exceed it")
    ap.add_argument("--id", default="")
    args = ap.parse_args(list(argv))

    token = str(LOGGING["read_only_token"])
    raw_claims = [str(x) for x in (args.may_write or [])]
    read_only = bool(raw_claims) and all(c.strip() == token for c in raw_claims)
    if read_only:
        raw_claims = []
    claims: list[Path] = []
    faults: list[str] = []
    for raw in raw_claims:
        path, why = claim_path(raw, REPO_ROOT)
        if path is None:
            faults.append(why)
        else:
            claims.append(path)

    rows, read_faults = read_rows(JOURNAL)
    runs, fold_faults = fold(rows)
    when = now_utc()
    run_id = str(args.id).strip() or make_id(str(LOGGING["id_prefix"]), when)
    ownership = yaml.safe_load((REPO_ROOT / OWNERSHIP_REL).read_text(encoding='utf-8')) or {}
    declared = declared_append_only(rel_of(JOURNAL, REPO_ROOT), ownership)
    faults.extend(start_faults(run_id, args.purpose, args.model, claims, read_only, args.budget_s, runs, declared,
                               LOGGING, REPO_ROOT, budget_usd=args.budget_usd))
    if faults:
        return refuse("start", faults)

    row = {"schema_version": str(LOGGING["row_schema_version"]), ROW_KIND: "start", "run": run_id,
           "started_utc": stamp(when), "purpose": str(args.purpose), "model": str(args.model),
           "may_write": [rel_of(p, REPO_ROOT) for p in claims], "read_only": read_only, "budget_s": args.budget_s,
           "budget_usd": (float(args.budget_usd) if args.budget_usd not in (None, "")
                          else float(LOGGING["per_run_cost_ceiling_usd"]))}
    append_row(JOURNAL, row, WRITER)
    print("RECORDED " + run_id + " OPEN - the row is written BEFORE the call, so a call that hangs is VISIBLE.")
    print("  budget  " + str(args.budget_s) + "s | " + str(row["budget_usd"]) + " USD"
          + (" (the declared per-run ceiling)" if args.budget_usd in (None, "") else "") + " | model "
          + str(args.model))
    print("  claims  " + (", ".join(row["may_write"]) if row["may_write"] else "NONE (read-only)"))
    print("  END the run with:")
    print("    python3 " + WRITER + " end --id " + run_id + " --state done --artifact <the file it leaves>"
          + " --session-id <the child session id>")
    print("  `--session-id` is what lets `coverage` see that this act WAS declared: the harness gives the child its")
    print("  id only at birth, so the join lives on the end row (BUG-1331).")
    if read_faults or fold_faults:
        print("  note: the journal already carried " + str(len(read_faults) + len(fold_faults))
              + " fault(s) - 'status' names them")
    return VERDICT_OK


def end_main(argv: Sequence[str]) -> int:
    """Record the END of a run: the state word, the wall time MEASURED from the journal's own rows, and artifacts."""
    ap = argparse.ArgumentParser(prog=WRITER + " end", description="record a delegated run's end and its artifacts")
    ap.add_argument("--id", required=True)
    ap.add_argument("--state", required=True)
    ap.add_argument("--artifact", action="append", default=None)
    ap.add_argument("--session-id", default="",
                    help="the child session the harness gave this run - the JOIN KEY that lets `coverage` see it")
    ap.add_argument("--note", default="")
    args = ap.parse_args(list(argv))

    rows, _read_faults = read_rows(JOURNAL)
    runs, _fold_faults = fold(rows)
    proofs = [artifact_proof(a, REPO_ROOT) for a in (args.artifact or [])]
    faults = end_faults(str(args.id), str(args.state), proofs, runs, LOGGING)
    if faults:
        return refuse("end", faults)

    when = now_utc()
    run = runs[str(args.id)]
    row = {"schema_version": str(LOGGING["row_schema_version"]), ROW_KIND: "end", "run": str(args.id),
           "ended_utc": stamp(when), "state": str(args.state), "wall_s": elapsed_s(run, when), "artifacts": proofs,
           "session_id": str(args.session_id).strip(), "note": str(args.note)}
    append_row(JOURNAL, row, WRITER)
    print("RECORDED " + str(args.id) + " ended " + str(args.state) + " (wall " + str(row["wall_s"]) + "s)")
    print("  the wall time is MEASURED from the journal's own two rows, so the caller cannot restate it")
    for proof in proofs:
        if proof.get("present"):
            print("  artifact " + str(proof["path"]) + " present " + str(proof.get("bytes")) + " B sha256_16 "
                  + str(proof.get("sha256_16")))
        else:
            print("  artifact " + str(proof["path"]) + " ABSENT")
    return VERDICT_OK


def status_verdict(faults: Sequence[str], overdue: Sequence[dict[str, Any]]) -> int:
    """PURE: the tri-state reading - a fault is 1, a budget spent is 2, a clean sheet is 0 (BUG-457)."""
    if faults:
        return VERDICT_FAULT
    if overdue:
        return VERDICT_OWNER_OWED
    return VERDICT_OK


def status_main(argv: Sequence[str]) -> int:
    """The READER: which runs are OPEN, which are PAST BUDGET, which rows are faults. It writes nothing at all."""
    ap = argparse.ArgumentParser(prog=WRITER + " status", description="name the open, overdue and faulty runs")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(list(argv))

    rows, faults = read_rows(JOURNAL)
    runs, fold_faults = fold(rows)
    faults = list(faults) + list(fold_faults)
    when = now_utc()
    opened = open_runs(runs)
    overdue = overdue_runs(opened, when)

    if args.json:
        print(json.dumps({"journal": rel_of(JOURNAL, REPO_ROOT), "rows": len(rows), "runs": len(runs),
                          "open": len(opened), "overdue": [str(r["start"].get("run")) for r in overdue],
                          "faults": faults}, indent=1, sort_keys=True))
        return status_verdict(faults, overdue)

    print("DELEGATE JOURNAL - " + rel_of(JOURNAL, REPO_ROOT))
    print("  " + str(len(rows)) + " row(s), " + str(len(runs)) + " run(s), " + str(len(opened)) + " open, "
          + str(len(overdue)) + " past budget")
    for run in opened:
        late = run in overdue
        print(("  OVERDUE " if late else "  OPEN    ") + str(run["start"].get("run"))
              + "  elapsed " + str(elapsed_s(run, when)) + "s / budget " + str(run["start"].get("budget_s"))
              + "s  model " + str(run["start"].get("model")))
        print("            purpose: " + str(run["start"].get("purpose"))[:PURPOSE_WIDTH])
        claims = claims_of(run)
        print("            claims : " + (", ".join(claims) if claims else "NONE (read-only)"))
    if args.all:
        for run_id, run in runs.items():
            if run.get("end"):
                print("  ENDED   " + str(run_id) + "  " + str(run["end"].get("state")) + "  wall "
                      + str(run["end"].get("wall_s")) + "s  artifact(s) "
                      + str(len(run["end"].get("artifacts") or [])))
    if faults:
        print("  !! " + str(len(faults)) + " JOURNAL FAULT(S):")
        for fault in faults:
            print("     - " + fault)
    if overdue:
        print("  !! " + str(len(overdue)) + " OPEN run(s) past their declared budget - OWNER-OWED, loud and not "
              "fatal: the run either ends, or the budget was wrong, and both are WORDS (BUG-457).")
    if not faults and not overdue:
        print("  ok   no run is open past its budget and the journal reads as a journal (T-168/D-3036).")
    return status_verdict(faults, overdue)


def store_stamp(row: dict[str, Any]) -> str:
    """PURE: the store's own wall-clock stamp, normalised to the shape the declared epoch is written in.

    BUG-1331: `sessions.created_at` is LOCAL time and the journal's stamps are UTC, so the boundary is compared in
    the STORE's clock and never converted - that one-hour hole is what the epoch comment warns about.
    """
    return str(row.get("created") or "").replace("T", " ").rstrip("Z")


def spend_of(row: dict[str, Any]) -> tuple[int, float]:
    """PURE (BUG-1374): one session's OWN CUMULATIVE spend, as (tokens, USD).

    The two numbers answer DIFFERENT questions and neither alone is enough: the local engine prices nothing, so
    `accumulated_cost` is NULL on every $0 run (MEASURED 2026-11-05: five post-epoch sessions hold 3,323..26,177
    tokens with a NULL cost), while a cloud session that died before its first token holds neither. `tokens_spent`
    and `cost_usd` are read by the ONE birth reader (scripts/goose_profile.py#born_sessions) from the store's own
    `accumulated_*` columns, which are cumulative - `total_tokens` is the per-turn count and cannot answer this.
    """
    tokens = row.get("tokens_spent")
    usd = row.get("cost_usd")
    try:
        spent_tokens = int(tokens or 0)
    except (TypeError, ValueError):
        spent_tokens = 0
    try:
        spent_usd = float(usd or 0.0)
    except (TypeError, ValueError):
        spent_usd = 0.0
    return spent_tokens, spent_usd


def classify_session(row: dict[str, Any], journaled: frozenset[str], legacy: frozenset[str],
                     epoch: str, ceiling: float) -> str:
    """PURE (BUG-1374): which ONE class this harness session row falls into. The reading's whole rule, in one place.

    THE ORDER IS THE RULE, and each step is a measurement rather than a preference:
      1. a non-delegate is not the question;
      2. outside the declared boundary is excluded (and counted as NOT examined - a reading that says "0 faults"
         over 0 examined rows is the defect it exists to detect);
      3. a session that spent NOTHING is an ATTEMPT, not an act (clause i). It is NAMED, never faulted: it is
         evidence that a delegate was born and died, which is worth reporting and is not a trace failure;
      4. a declared historical act is named history, never a fault;
      5. an act that spent more than the declared per-run CEILING is THE fault (clause iii). It is checked BEFORE
         the carrier classes because a journaled run cannot escape it either: `start` refuses a REQUEST above the
         ceiling, and a request is not an outcome - the store is where the actual spend lands;
      6. an act an end row claims is journaled, the strongest trace;
      7. any other act is CARRIED BY THE STORE (clause ii) - not faulted, because the harness's own path has no
         journal writer in this repo and a demand nothing can satisfy is not a rule.

    Args:
        row: one row from scripts/goose_profile.py#born_sessions.
        journaled: child session ids claimed by an end row.
        legacy: the declared, SHRINK-ONLY historical set.
        epoch: the declared boundary, in the store's clock.
        ceiling: the declared per-run cost ceiling in USD.

    Returns:
        One of the ACT_* class constants.
    """
    if str(row.get("type") or "") != "sub_agent":
        return ACT_NOT_A_DELEGATE
    if store_stamp(row) < epoch:
        return ACT_BEFORE_EPOCH
    spent_tokens, spent_usd = spend_of(row)
    if not spent_tokens and not spent_usd:
        return ACT_ATTEMPT
    sid = str(row.get("id") or "").strip()
    if sid in legacy:
        return ACT_LEGACY
    if spent_usd > ceiling:
        return ACT_OVER_CEILING
    if sid in journaled:
        return ACT_JOURNALED
    return ACT_STORE_CARRIED


def coverage_classes(sessions: Sequence[dict[str, Any]], runs: dict[str, dict[str, Any]],
                     epoch: str, legacy: Sequence[str], ceiling: float) -> tuple[dict[str, list[str]], int]:
    """PURE (BUG-1374): bucket every session row by class, and say how many the boundary actually covered.

    Returns:
        (classes, examined) - `classes` maps every ACT_* constant to the session ids in it (in store order, so the
        reading's output is stable), and `examined` counts only the rows the boundary claimed: a non-delegate and a
        pre-epoch row are outside the question, and counting them as "covered" would inflate every green.
    """
    journaled = frozenset(
        str((run.get("end") or {}).get("session_id") or "").strip()
        for run in runs.values()
    ) - {""}
    historical = frozenset(str(x) for x in legacy)
    classes: dict[str, list[str]] = {name: [] for name in (
        ACT_NOT_A_DELEGATE, ACT_BEFORE_EPOCH, ACT_ATTEMPT, ACT_LEGACY, ACT_JOURNALED, ACT_STORE_CARRIED,
        ACT_OVER_CEILING)}
    examined = 0
    for row in sessions:
        label = classify_session(row, journaled, historical, epoch, ceiling)
        classes[label].append(str(row.get("id") or "").strip() or "<no id>")
        if label not in (ACT_NOT_A_DELEGATE, ACT_BEFORE_EPOCH):
            examined += 1
    return classes, examined


def coverage_faults(sessions: Sequence[dict[str, Any]], runs: dict[str, dict[str, Any]],
                    epoch: str, legacy: Sequence[str], ceiling: float) -> tuple[list[str], int]:
    """PURE (BUG-1374): the FAULTS (an act over its declared per-run ceiling) and how many acts were examined.

    WHAT THIS FUNCTION NO LONGER ANSWERS, AND WHY THAT IS NOT A REMOVAL OF TEETH (owner-approved 2026-11-10): it
    used to fault every unjournaled delegated session ("a DELEGATED ACT with no declared beginning ... an act that
    leaves no trace did not happen"). Three measurements retired that verdict, and none of them is "the red was
    inconvenient": (a) the trace EXISTS - the store carries created_at, updated_at, cumulative tokens and cost, the
    message log, the parent session, the provider and the working directory; what the native path cannot produce is
    the DECLARED INTENT, because nothing in this repository owns a journal writer for the harness's own delegate
    path (C25); (b) the SPEND is lawful - the owner ruled "paid delegates, bounded" on 2026-11-07 (T-358/D-3370,
    config/escalation_policy.yaml#role_assignment.seats[delegate], `no_local_fallback: NONE`), so a paid delegate
    is the declared design and not a breach; (c) the UNIT was wrong - 1 of the 22 post-epoch rows billed nothing at
    all. The tooth that replaces it is on the axis D-3370 declared but only guarded at `start`: a session born
    natively never passes `start`, so nothing bounded its spend. The store does, and this is where it is read.

    Args:
        sessions: rows from scripts/goose_profile.py#born_sessions.
        runs: the folded journal.
        epoch: the declared boundary, in the store's clock.
        legacy: the declared historical set.
        ceiling: the declared per-run cost ceiling (config/agent_surface.yaml#logging.per_run_cost_ceiling_usd).

    Returns:
        (faults, examined).
    """
    classes, examined = coverage_classes(sessions, runs, epoch, legacy, ceiling)
    faults: list[str] = []
    for sid in classes[ACT_OVER_CEILING]:
        row = next((r for r in sessions if str(r.get("id") or "").strip() == sid), {})
        spent_tokens, spent_usd = spend_of(row)
        faults.append("session " + sid + " spent " + format(spent_usd, ".4f") + " USD over "
                      + str(spent_tokens) + " token(s), ABOVE the declared per-run ceiling of "
                      + format(ceiling, ".4f") + " USD (config/agent_surface.yaml#logging.per_run_cost_ceiling_usd,"
                      " T-358/D-3370) - a session born on the harness's own path never passes `start`, so this is "
                      "the only place its spend is compared to the declaration")
    return faults, examined


def coverage_main(argv: Sequence[str]) -> int:
    """The READING BUG-1331 asked for, corrected by BUG-1374: which delegated ACTS exist and who carries each.

    WHAT IT ANSWERS NOW (owner-approved 2026-11-10): every session row after the declared epoch is placed in ONE
    class and the classes are printed as an account - journaled, store-carried, attempt (billed nothing), declared
    historical, and over-ceiling. "No trace" was measured to be false (the store carries the spend, the messages,
    the parent, the provider and the working directory) and "a paid delegate" was measured to be the DECLARED
    design (T-358/D-3370), so the reading no longer calls either one a fault.

    0  every covered act is inside its declared per-run cost ceiling (the classes are printed, not collapsed)
    1  at least one act spent MORE than the declared ceiling - the one bound D-3370's `start` cannot reach on the
       harness's own path (a NAMED fault, one line per act), or the journal itself has a structural fault
    2  CANNOT MEASURE - the store is absent, or the declared scan depth never reached back past the epoch. A
       reader that answers 0 without having seen the boundary is the blind spot wearing a green light (D-3273).
    """
    ap = argparse.ArgumentParser(prog=WRITER + " coverage",
                                 description="account for every delegated act since the declared epoch")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(list(argv))

    cov = dict(LOGGING["coverage"])
    epoch = str(cov["epoch"])
    depth = int(cov["scan_depth"])
    ceiling = float(LOGGING["per_run_cost_ceiling_usd"])
    legacy = [str(x) for x in cov["legacy_unjournaled"]]
    rows, faults = read_rows(JOURNAL)
    runs, fold_faults = fold(rows)
    faults = list(faults) + list(fold_faults)

    # the ONE resolver of the store's home (C21) - this reader never restates a path of its own
    from scripts.goose_profile import born_sessions, sessions_db
    db = sessions_db()
    if not db.exists():
        print("CANNOT MEASURE (" + WRITER + " coverage): the harness session store " + str(db) + " does not exist - "
              "the reading of nothing is not a reading (C16)")
        return VERDICT_OWNER_OWED
    seen = born_sessions(db, depth)
    oldest = min((str(r.get("created") or "") for r in seen), default="")
    if len(seen) >= depth and oldest and oldest.replace("T", " ").rstrip("Z") >= epoch:
        print("CANNOT MEASURE (" + WRITER + " coverage): the newest " + str(depth) + " session(s) all postdate the "
              "declared epoch " + epoch + " (oldest seen " + oldest + ") - the scan depth no longer reaches the "
              "boundary, so 'no faults' would mean 'did not look' (raise scan_depth in " + SURFACE_REL + ")")
        return VERDICT_OWNER_OWED

    cover_faults, examined = coverage_faults(seen, runs, epoch, legacy, ceiling)
    classes, _ = coverage_classes(seen, runs, epoch, legacy, ceiling)
    faults = faults + cover_faults
    paid = [row for row in seen
            if str(row.get("type") or "") == "sub_agent" and store_stamp(row) >= epoch
            and spend_of(row)[1] > 0]
    paid_usd = sum(spend_of(row)[1] for row in paid)
    if args.json:
        print(json.dumps({"epoch": epoch, "scan_depth": depth, "examined": examined,
                          "legacy_claimed": len(legacy), "journaled": len([r for r in runs.values() if r.get("end")]),
                          "per_run_cost_ceiling_usd": ceiling,
                          "classes": {k: len(v) for k, v in classes.items()},
                          "paid_acts": len(paid), "paid_usd": round(paid_usd, 6),
                          "faults": faults}, indent=1, sort_keys=True))
        return status_verdict(faults, [])

    print("DELEGATE COVERAGE - " + rel_of(JOURNAL, REPO_ROOT) + " against the harness session store")
    print("  " + str(examined) + " delegated act(s) examined after " + epoch + "; " + str(len(legacy))
          + " declared historical; " + str(len(runs)) + " declared run(s)")
    #: THE ACCOUNT, NOT A VERDICT (BUG-1374): every row the boundary covered is named in the class it fell into, so
    #: "0 faults" now means "nothing overspent" and never "nothing was looked at".
    for label, ids in (("carried by the journal", classes[ACT_JOURNALED]),
                       ("carried by the session store", classes[ACT_STORE_CARRIED]),
                       (str(cov["zero_spend_class"]) + "(s) that billed nothing", classes[ACT_ATTEMPT]),
                       ("declared historical", classes[ACT_LEGACY])):
        print("  " + label.ljust(ACCOUNT_LABEL_WIDTH) + ": " + str(len(ids)) + ("  (" + ", ".join(ids) + ")"
                                                                               if ids and label.startswith("attempt")
                                                                               else ""))
    print("  " + "paid act(s)".ljust(ACCOUNT_LABEL_WIDTH) + ": " + str(len(paid)) + "  "
          + format(paid_usd, ".4f") + " USD cumulative  |  ceiling " + format(ceiling, ".4f") + " USD per run")
    if faults:
        print("  !! " + str(len(faults)) + " FAULT(S):")
        for fault in faults:
            print("     - " + fault)
        return VERDICT_FAULT
    print("  ok   all " + str(examined) + " act(s) after the epoch are ACCOUNTED: every one is inside its declared "
          "per-run ceiling, and every one is carried by the journal or by the session store (BUG-1374).")
    return VERDICT_OK


def refuse(verb: str, faults: Sequence[str]) -> int:
    """Refuse an act, naming EVERY limb, and write NOTHING (C16: no silent error and no partial write)."""
    print("REFUSED (" + WRITER + " " + verb + ") - nothing was written:")
    for fault in faults:
        print("  !! " + fault)
    return VERDICT_FAULT


def scratch_lines(path: Path, lines: Sequence[str]) -> Path:
    """Create a scratch ledger for the controls - hermetic, so this repository's own bytes can never pass one."""
    path.write_text("".join(line + "\n" for line in lines), encoding='utf-8')
    return path


def selftest() -> int:
    """Known-answer controls: every limb of the licence and of the reader must be SEEN to fire (BUG-492)."""
    import shutil
    import tempfile

    passed = 0
    failed: list[str] = []
    rule = dict(LOGGING)
    #: RESOLVED, so a fixture claim and a claim resolved by the licence are the SAME path even where the
    #: system temp dir is a symlink (/var -> /private/var on macOS): a control that fails for that reason
    #: would be testing the filesystem rather than the refusal.
    root = Path(tempfile.mkdtemp(prefix="delegate_journal_selftest_")).resolve()
    scratch = root / "temp"
    scratch.mkdir(parents=True, exist_ok=True)

    def control(name: str, got: int, want: int, why: str) -> None:
        nonlocal passed
        if got == want:
            passed += 1
        else:
            failed.append(name + ": got " + str(got) + ", want " + str(want) + " (" + why + ")")

    def n_start(*args: Any) -> int:
        return len(start_faults(*args))

    def n_end(*args: Any) -> int:
        return len(end_faults(*args))

    def only(run_id: str, claims: list[str] | None = None) -> dict[str, dict[str, Any]]:
        return {run_id: {"start": {"run": run_id, "may_write": claims or [], "budget_s": 60}}}

    def ended(run_id: str) -> dict[str, dict[str, Any]]:
        return {run_id: {"start": {"run": run_id, "may_write": [], "budget_s": 60},
                         "end": {"run": run_id, "state": "done"}}}

    def readonly(run_id: str) -> dict[str, dict[str, Any]]:
        """A run that declared the read-only token - the ONLY shape `noop` may close (BUG-1163)."""
        return {run_id: {"start": {"run": run_id, "may_write": [], "read_only": True, "budget_s": 60}}}

    claim = root / "scripts" / "held.py"
    claim.parent.mkdir(parents=True, exist_ok=True)
    held = only("DJ-held", ["scripts/held.py"])
    held_dir = only("DJ-dir", ["scripts"])

    # ── the beginning ────────────────────────────────────────────────────────────────────────────────────────
    control("start_purpose_required", n_start("DJ-a", "", "m", [], True, 60, {}, "append_only", rule, root), 1,
            "a row that cannot say what the run is for cannot be read")
    control("start_model_required", n_start("DJ-a", "p", "", [], True, 60, {}, "append_only", rule, root), 1,
            "the model is the join key to the cost ledger")
    control("start_budget_required", n_start("DJ-a", "p", "m", [], True, None, {}, "append_only", rule, root), 1,
            "a run with no budget can never be OVERDUE")
    control("start_budget_positive", n_start("DJ-a", "p", "m", [], True, 0, {}, "append_only", rule, root), 1,
            "zero seconds is not a budget")
    control("start_claim_or_token", n_start("DJ-a", "p", "m", [], False, 60, {}, "append_only", rule, root), 1,
            "an OMISSION is not a claim (D-3034)")
    control("start_contradiction", n_start("DJ-a", "p", "m", [claim], True, 60, {}, "append_only", rule, root), 1,
            "claims AND the read-only token contradict each other")
    control("start_id_reused", n_start("DJ-used", "p", "m", [], True, 60, ended("DJ-used"), "append_only", rule,
                                       root), 1, "a trace is never reused")
    control("start_undeclared_home", n_start("DJ-a", "p", "m", [], True, 60, {}, "", rule, root), 1,
            "a journal no declaration owns is D-401 drift")
    control("start_outside_tree", 1 if claim_path("../../etc/passwd", root)[0] is None else 0, 1,
            "a claim that resolves outside the tree leaves its receipts behind (BUG-818c)")
    control("start_claim_held", n_start("DJ-b", "p", "m", [claim], False, 60, held, "append_only", rule, root), 1,
            "one file two runs may write is written by neither reliably (C21/C23)")
    control("start_claim_in_held_dir", n_start("DJ-b", "p", "m", [claim], False, 60, held_dir, "append_only", rule,
                                               root), 1, "containment counts, not equality alone")
    control("start_refusal_stands_while_open", n_start("DJ-b", "p", "m", [claim], False, 60,
                                                       {**ended("DJ-old"), **held}, "append_only", rule, root), 1,
            "another run ending does not release a claim this run still holds")
    control("start_accepted", n_start("DJ-b", "p", "m", [claim], False, 60, ended("DJ-old"), "append_only", rule,
                                      root), 0, "a clean declaration is ACCEPTED")

    # ── the end ──────────────────────────────────────────────────────────────────────────────────────────────
    absent = {"path": "temp/nothing.md", "present": False}
    present = {"path": "temp/thing.md", "present": True, "bytes": 12, "sha256_16": "0" * STAMP_LEN}
    control("end_needs_a_start", n_end("DJ-x", "done", [present], {}, rule), 1, "the trace begins before the act")
    control("end_once", n_end("DJ-old", "done", [present], ended("DJ-old"), rule), 1,
            "a second end would rewrite the first")
    control("end_state_declared", n_end("DJ-open", "finished", [present], only("DJ-open"), rule), 1,
            "the vocabulary is DECLARED, never inferred")
    control("end_artifact_required", n_end("DJ-open", "done", [], only("DJ-open"), rule), 1,
            "an act that leaves no trace did not happen (D-3036)")
    control("end_absent_refused", n_end("DJ-open", "done", [absent], only("DJ-open"), rule), 1,
            "a claimed artifact that is not there is a NAMED fault (BUG-844)")
    control("end_failed_without_artifact", n_end("DJ-open", "failed", [], only("DJ-open"), rule), 0,
            "the honest word is always available")
    control("end_accepted", n_end("DJ-open", "done", [present], only("DJ-open"), rule), 0,
            "a verified artifact is accepted")
    # BUG-1163: `noop` closes a READ-ONLY run honestly - and is refused as an excuse in both false shapes.
    control("end_noop_accepted_readonly", n_end("DJ-ro", "noop", [], readonly("DJ-ro"), rule), 0,
            "a read-only run that wrote nothing by design records the word that says so")
    control("end_noop_refused_for_a_claimed_file", n_end("DJ-held", "noop", [], held, rule), 1,
            "a run that declared a writable path may not end 'wrote nothing' - that erases its own claim")
    control("end_noop_forbids_artifacts", n_end("DJ-ro", "noop", [present], readonly("DJ-ro"), rule), 1,
            "'nothing was written' plus a named artifact is a contradiction, not a state")

    # ── the reader ───────────────────────────────────────────────────────────────────────────────────────────
    began = {"schema_version": "1", ROW_KIND: "start", "run": "DJ-t", "started_utc": stamp(shift(now_utc(), -90)),
             "purpose": "p", "model": "m", "may_write": [], "budget_s": 60}
    inside = {"schema_version": "1", ROW_KIND: "start", "run": "DJ-u", "started_utc": stamp(shift(now_utc(), -10)),
              "purpose": "p", "model": "m", "may_write": [], "budget_s": 60}
    folded, fold_ok = fold([began, inside])
    control("fold_two_starts", len(folded), 2, "two runs, two beginnings")
    control("fold_clean", len(fold_ok), 0, "a clean journal folds with no fault")
    control("overdue_is_measured", len(overdue_runs(open_runs(folded), now_utc())), 1,
            "90s past a 60s budget is OVERDUE; 10s is not")
    control("verdict_fault_wins", status_verdict(["a fault"], overdue_runs(open_runs(folded), now_utc())),
            VERDICT_FAULT, "a fault outranks a budget: a broken reader is not a slow run")
    control("verdict_owner_owed", status_verdict([], overdue_runs(open_runs(folded), now_utc())),
            VERDICT_OWNER_OWED, "an overdue run is 2, loud and not fatal (BUG-457)")
    control("verdict_green", status_verdict([], []), VERDICT_OK, "an empty journal is green")
    control("duplicate_start_is_a_fault", len(fold([began, dict(began)])[1]), 1, "an act has ONE beginning")
    control("orphan_end_is_a_fault", len(fold([{**began, ROW_KIND: "end", "run": "DJ-ghost"}])[1]), 1,
            "an end with no start is a fault, never a run")
    control("unknown_kind_is_a_fault", len(fold([{**began, ROW_KIND: "pause"}])[1]), 1,
            "an undeclared row kind is refused")
    control("unreadable_line_is_a_fault", len(read_rows(scratch_lines(scratch / "broken.jsonl",
                                                                     ["not json at all"]))[1]), 1,
            "a reader that skips its unreadable line reports a shorter history as the whole one (C16)")
    control("missing_journal_is_empty", len(read_rows(scratch / "absent.jsonl")[0]), 0,
            "an absent ledger is zero rows, not an error")

    # ── the append ───────────────────────────────────────────────────────────────────────────────────────────
    ledger = scratch_lines(scratch / "ledger.jsonl", [])
    first = json.dumps(began, sort_keys=True)
    second = json.dumps({**began, ROW_KIND: "end", "run": "DJ-t", "state": "done"}, sort_keys=True)
    append_row(ledger, began, "selftest", receipt=False)
    append_row(ledger, {**began, ROW_KIND: "end", "run": "DJ-t", "state": "done"}, "selftest", receipt=False)
    reread, again = read_rows(ledger)
    control("append_then_read", len(reread) + len(again), 2, "the primitive appends two readable rows")
    control("append_is_a_suffix", len(ledger.read_bytes()), len(first) + 1 + len(second) + 1,
            "an append only ever ADDS bytes (BUG-560/D-2685)")
    virgin = scratch / "virgin.jsonl"
    if virgin.exists():
        virgin.unlink()
    append_row(virgin, began, "selftest", receipt=False)
    virgin_rows, virgin_faults = read_rows(virgin)
    control("virgin_ledger_is_created", 1 if len(virgin_rows) == 1 and not virgin_faults else 0, 1,
            "MEASURED 2026-10-16: the FIRST live start of a fresh tree crashed (FileNotFoundError), because the "
            "append proves a SUFFIX and there was no pre-image - the trace of a delegated run was lost by the writer "
            "that exists to prevent exactly that")
    missing_parent = scratch / "deep" / "ledger.jsonl"
    append_row(missing_parent, began, "selftest", receipt=False)
    control("ledger_parent_is_created", 1 if missing_parent.exists() else 0, 1,
            "a declared home whose directory does not exist is created by the writer, never left to the caller")
    proof = artifact_proof("governance/buglog.md", REPO_ROOT)
    control("artifact_present_verified", 1 if proof.get("present") and proof.get("sha256_16") else 0, 1,
            "a real artifact is verified ON DISK with its content stamp")
    control("artifact_absent_named", 1 if artifact_proof("temp/definitely-absent.md", REPO_ROOT)["present"] is False
            else 0, 1, "an absent artifact reads absent, never as an error and never as present")

    # ── T-358: the run's COST bound, and BUG-1331: the coverage join ──────────────────────────────────────────
    ceiling = float(rule["per_run_cost_ceiling_usd"])
    base = ("DJ-cost", "p", "m", [], True, 60, {}, "append_only", rule, root)
    control("cost_budget_above_ceiling_refused",
            len(start_faults(*base, budget_usd=ceiling * 2)), 1,
            "a run may not request more USD than the policy grants - raising a number is not raising a policy")
    control("cost_budget_at_ceiling_accepted",
            len(start_faults(*base, budget_usd=ceiling)), 0,
            "the ceiling itself is the largest lawful request; refusing it would make the declared number unusable")
    control("cost_budget_absent_is_the_ceiling",
            len(start_faults(*base, budget_usd=None)), 0,
            "an undeclared cost resolves to the DECLARED ceiling, so the run is bounded either way and the gate "
            "the key exists for is closed without breaking every existing caller")
    control("cost_budget_zero_refused", len(start_faults(*base, budget_usd=0)), 1,
            "zero USD is not a budget - it is a run nobody may make")
    control("cost_budget_not_a_number_refused", len(start_faults(*base, budget_usd="cheap")), 1,
            "an unreadable budget is not a bound")

    epoch = str(dict(rule["coverage"])["epoch"])
    legacy = [str(x) for x in dict(rule["coverage"])["legacy_unjournaled"]]
    ceiling = float(rule["per_run_cost_ceiling_usd"])
    #: THE FIXTURES ARE THE MEASURED ROWS, NOT INVENTED ONES (BUG-1374, MEASURED 2026-11-10). The defect this fix
    #: exists for was a reader whose fixture assumed every session row was an act; a control built on the same
    #: assumption would pass over the same bug. Each dict below is the shape the harness store actually holds.
    born_after = {"id": "20261109_1", "created": "2026-11-09 12:53:17", "type": "sub_agent",
                  "tokens_spent": 0, "cost_usd": None}          # 12 s, 3 messages, the third a 400 error
    spent = {"id": "20261109_5", "created": "2026-11-09 16:32:28", "type": "sub_agent",
             "tokens_spent": 133199, "cost_usd": 0.047044536}   # 15 min, the largest run in the store
    unpriced = {"id": "20261110_8", "created": "2026-11-10 09:00:00", "type": "sub_agent",
                "tokens_spent": 3445, "cost_usd": None}         # the local engine prices nothing, so NULL cost
    runaway = {"id": "20261110_9", "created": "2026-11-10 10:00:00", "type": "sub_agent",
               "tokens_spent": 4000000, "cost_usd": ceiling * 2}
    born_before = {"id": "20260101_1", "created": "2026-01-01 10:00:00", "type": "sub_agent",
                   "tokens_spent": 100, "cost_usd": 0.01}
    ended = {"DJ-x": {"start": {"run": "DJ-x"}, "end": {"run": "DJ-x", "state": "done", "session_id": "20261109_2"}}}
    declared = {"id": "20261109_2", "created": "2026-11-09 12:53:39", "type": "sub_agent",
                "tokens_spent": 36918, "cost_usd": 0.015317406}

    # ── BUG-1374 clause (i): a row is not an act ─────────────────────────────────────────────────────────────
    control("coverage_a_row_that_billed_nothing_is_an_attempt",
            coverage_classes([born_after], {}, epoch, legacy, ceiling)[0][ACT_ATTEMPT], ["20261109_1"],
            "the session that lived 12 seconds, billed nothing and died on a 400 is NAMED as an attempt - it is "
            "evidence, and it is not an act")
    control("coverage_a_row_that_billed_nothing_is_never_a_fault",
            len(coverage_faults([born_after], {}, epoch, legacy, ceiling)[0]), 0,
            "the fault this replaced called that row 'a DELEGATED ACT ... an act that leaves no trace did not "
            "happen' - a row that never became an act did not happen, which is not a trace failure")
    control("coverage_an_unpriced_act_is_still_an_act",
            coverage_classes([unpriced], {}, epoch, legacy, ceiling)[0][ACT_STORE_CARRIED], ["20261110_8"],
            "the local engine prices nothing, so a NULL cost must read as ZERO SPEND AND A REAL ACT - reading it as "
            "no-act would erase every local delegate from the account")
    # ── clause (ii): the store is a DECLARED carrier ─────────────────────────────────────────────────────────
    control("coverage_an_unjournaled_act_is_carried_by_the_store",
            coverage_classes([spent], {}, epoch, legacy, ceiling)[0][ACT_STORE_CARRIED], ["20261109_5"],
            "an act with no end row claiming it is carried by the harness store, which is the only carrier the "
            "harness's own delegate path can produce (nothing in this repo owns a journal writer for it, C25)")
    control("coverage_an_unjournaled_act_is_not_a_fault",
            len(coverage_faults([spent], {}, epoch, legacy, ceiling)[0]), 0,
            "the spend is lawful (T-358/D-3370, owner word 2026-11-07: paid delegates, bounded), so the carrier "
            "class must not fault - the bound is the ceiling below, not the existence of a journal row")
    # ── clause (iii): the bound D-3370's `start` cannot reach ────────────────────────────────────────────────
    control("coverage_an_act_over_the_ceiling_is_a_fault",
            len(coverage_faults([runaway], {}, epoch, legacy, ceiling)[0]), 1,
            "a session born on the harness path never passes `start`, so the store is the only place its spend can "
            "be compared to the declared per-run ceiling - this is the tooth that replaced the false one")
    overspent_journaled = dict(declared, cost_usd=ceiling * 2)
    control("coverage_a_journaled_act_over_the_ceiling_still_faults",
            len(coverage_faults([overspent_journaled], ended, epoch, legacy, ceiling)[0]), 1,
            "`start` refuses a REQUEST above the ceiling, and a request is not an outcome - an act that drew more "
            "than it asked for is a breach on this carrier too (defence in depth, not a second rule)")
    # ── the classes that must keep reading as they always did ────────────────────────────────────────────────
    control("coverage_journaled_act_is_clean",
            len(coverage_faults([declared], ended, epoch, legacy, ceiling)[0]), 0,
            "an end row naming the child session is what turns an act from invisible into declared")
    control("coverage_legacy_debt_is_clean",
            coverage_classes([{"id": legacy[0], "created": "2026-11-03 11:34:46", "type": "sub_agent",
                               "tokens_spent": 135762, "cost_usd": 0.051895996}],
                             {}, epoch, legacy, ceiling)[0][ACT_LEGACY], [legacy[0]],
            "the 15 past acts are DECLARED history: named by the reading so the correction is auditable, and not a "
            "fault either way")
    control("coverage_before_epoch_not_examined",
            coverage_faults([born_before], {}, epoch, legacy, ceiling)[1], 0,
            "the boundary excludes what it does not claim to cover, and says how many it did examine")
    control("coverage_a_user_session_is_not_a_delegate",
            coverage_classes([{"id": "20261109_3", "created": "2026-11-09 13:35:46", "type": "user",
                               "tokens_spent": 74312, "cost_usd": 0.040750266}],
                             {}, epoch, legacy, ceiling)[0][ACT_NOT_A_DELEGATE], ["20261109_3"],
            "the coverage question is about DELEGATED acts; a conductor sitting is not one")


    shutil.rmtree(root, ignore_errors=True)
    if failed:
        print("FAILED " + str(len(failed)) + " control(s) of " + str(passed + len(failed)) + ":")
        for line in failed:
            print("  !! " + line)
        return VERDICT_FAULT
    print("OK " + str(passed) + "/" + str(passed) + " known-answer controls (T-168/BUG-844/D-3036)")
    return VERDICT_OK


def main(argv: Sequence[str]) -> int:
    """Dispatch the verbs; an unknown verb is refused, never guessed."""
    if argv and argv[0] == "--selftest":
        return selftest()
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return VERDICT_OK
    verb, rest = argv[0], list(argv[1:])
    if verb == "start":
        return start_main(rest)
    if verb == "end":
        return end_main(rest)
    if verb == "status":
        return status_main(rest)
    if verb == "coverage":
        return coverage_main(rest)
    print("FAIL-CLOSED (" + WRITER + "): unknown verb " + repr(verb)
          + " - use start|end|status|coverage|--selftest")
    return VERDICT_FAULT


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
