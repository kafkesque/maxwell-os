#!/usr/bin/env python3
"""scripts/gov_sync.py - ONE writer + ONE check for the USER-FACING governance faces (D-2981).

WHY THIS EXISTS (measured, 2026-10-13). The agent-facing registers (config/decisions.yaml + its
census, governance/buglog.md + bug_status.json, config/task_register.yaml) and the human-facing
faces (DECISION-LOG.md, MASTER-TASK-REGISTER.md, governance/buglog.md, agent/session_seed.yaml) were
joined in exactly TWO places: the two census restatement lines. So:
  * agent/session_seed.yaml - BOOT-LOADED - sat seven days stale (pipeline_commit v3.0-D2370,
    status dated 2026-10-06) and propagated that drift into every session that read it;
  * MASTER-TASK-REGISTER.md and DECISION-LOG.md headers said 2026-10-07 while the registers had
    moved on, and MTR held 240 lines of prose where a register should be;
  * no machine-readable TASK register existed at all, so "how many tasks are open" had no answer.
A face nobody derives is a face that drifts.

WHAT IT OWNS (and therefore what a hand edit can no longer own):
  1. the GOV-INDEX block in each declared face - machine-rendered, byte-compared on --check;
  2. every census-shaped restatement line in those faces (the BUG-588/D-2692 rule: a restated count
     is stale the moment it is written, so it must be DERIVED) - this retires BUG-756;
  3. the derived scalar fields of agent/session_seed.yaml (session.pipeline_commit, session.status).

MODES (tri-state, BUG-457): 0 in sync | 1 drift (the faces are stale - run --apply) | 2 the
declaration or the registers are unreadable/incomplete (fail closed, C16).
    python3 scripts/gov_sync.py            # --check (the ladder runs this)
    python3 scripts/gov_sync.py --apply    # rewrite the faces from the registers
    python3 scripts/gov_sync.py --selftest # known-answer controls (a stale block MUST be seen to fail)
C6: every write is atomic (tempfile -> fsync -> os.replace) through the repo ONE home when available.

A REFUSAL WRITES ITS OWN STATEMENT (T-356, BUG-1321 limb (b)). A register that breaks its own declared schema
means NO count may be derived (C16), and that refusal is correct - but the face then kept printing the LAST
supported census under a CURRENT date with nothing on it saying so, which is a verdict claiming more than its
instrument measured (D-3273; MEASURED 2026-11-06: the seed read 1451 decisions / 1158 bugs / 75 live tasks while
the registers read 1454 / 1163 / 77, dated today). So the refusal now WRITES: `--apply` on a faulted register
leaves every count exactly as it was and places ONE tagged statement (`GOV-FROZEN (T-356) - NOT re-derived ...`)
at the head of each face's live region, and EVERY write path strips it again, so a repaired register cannot leave
a stale freeze behind (BUG-542). The rc stays 2: a broken register is still a defect and must never read as green.
"""
from __future__ import annotations

import hashlib
import os
import pathlib
import re
import sys
from typing import Any

import yaml

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))
# D-2982/D-401: a STATIC import, deliberately. This module is a declared writer_of_record, and the ownership
# audit could not SEE the lazy `importlib.import_module("lib.write_guard")` - so the invariant that exists to
# prevent BUG-478 read as unenforced for this writer while it was in fact guarded. The old ImportError
# fallback also wrote WITHOUT a receipt (tempfile + os.replace), i.e. the one path that most needed the guard
# was the one path that bypassed it; failing to import the guard is now a loud import error (C16).
from lib.write_guard import OWNED_ANY, write_document  # noqa: E402
from check_bug_status import stale_register_files  # noqa: E402  # BUG-945: ONE home for register freshness
CFG_PATH = REPO / "config/gov_sync.yaml"
#: The register's RULES file, read by this rail for exactly one fact: the prose ceiling (BUG-1191). It is read
#: directly rather than through lib.decisions, because that package drags the register's vocabulary and constants
#: into the faces rail and `scripts/reconcile_bug_headers.py` imports this module (a cycle with no upside).
POLICY_PATH = REPO / "config/decisions_policy.yaml"
IDX_S = "<!-- GOV-INDEX:START (D-2981 - DERIVED by scripts/gov_sync.py; do NOT hand-edit inside) -->"
IDX_E = "<!-- GOV-INDEX:END -->"
HIS = ("<!-- GOV-HISTORY:START (D-2981/D-2986) - below this line a face makes NO LIVE CLAIM: the INDEX "
       "sections are declared HAND INDEXES (row-joined on every run of the rail, never the authority) and the "
       "rest is DATED HISTORY (append-only). The DERIVED block above is the ONE authority for the current "
       "state. -->")
CENSUS_DEC = re.compile(r"\b\d+ decisions \(census stamp [0-9a-f]+, \d{4}-\d{2}-\d{2}\)")
CENSUS_BUG = re.compile(r"\b\d+ bugs \(\d+ open / \d+ closed(?: / \d+ held)?;")
# The STAMP-LESS form (a face that restates the decision count without the census stamp - the shape
# MASTER-TASK-REGISTER.md used before D-2981). It must be owned too, or a history line keeps a stale
# count that the faces rail still reads.
CENSUS_DEC_BARE = re.compile(r"\b\d+ decisions(?= [^a-z])")
# D-2985/BUG-757: ANY hash depth. The old reader required EXACTLY two hashes, so a bug written as
# `### BUG-426 (HIGH, OPEN ...)` was invisible to the census - the SAME visibility defect the buglog
# records for BUG-426/BUG-427 ("HEADER_RE was ^##\s+(BUG-\d+) - EXACTLY two hashes ... so the rail never
# saw them"). The lesson was recorded and never propagated to this reader; MEASURED 2026-10-13: 18 open
# ids were invisible to the severity census for exactly this reason.
BUG_HEAD = re.compile(r"(?m)^#{1,6}\s*BUG-(\d{3,4})\b([^\n]*)")
# D-2985: a count that a REGISTER owns has ONE home. A task title is what the face PRINTS, so a measured
# count stored there is stale the moment it is written (BUG-588/D-2692) and the face then contradicts the
# census line three lines above it - MEASURED: T-104's title said "108 of 185 open bugs" while the block's
# own census said 125 and the joined truth was 101. Three answers, one question, one screen.
_CNT = r"(?<![-\w])\d[\d,]*"
COUNT_NOUN_RE = re.compile(rf"{_CNT}(?:\s+\w+)?(?:\s+\w+)?\s+(?:bugs?|tasks?|decisions?|rows?)\b", re.IGNORECASE)
CENSUS_SCALAR_RE = re.compile(rf"\b(?:open|closed)\s*[=:]\s*{_CNT}\b|\b{_CNT}\s+(?:open|closed)\b", re.IGNORECASE)
DATE_RE = re.compile(r"\b20\d\d-\d\d-\d\d\b")
SEV = re.compile(r"\b(CRITICAL|HIGH|MED|LOW)\b")
STATE = re.compile(r"\b(OPEN|CLOSED|FIXED|RESOLVED|SUPERSEDED|FILED|HELD)\b")
EXIT_OK, EXIT_DRIFT, EXIT_FAIL = 0, 1, 2


def cfg() -> dict:
    doc = yaml.safe_load(CFG_PATH.read_text(encoding="utf-8")) or {}
    for key in ("registers", "faces", "open_decision_states", "severity_tokens", "task_priorities",
                "task_states", "task_movers", "owner_gate_token", "face_owner_lane_label",
                "state_glyphs", "decision_in_effect_states", "decision_closed_states",
                "decision_void_states"):
        if key not in doc:
            raise SystemExit(f"FAIL-CLOSED (C16): {CFG_PATH.name} declares no {key!r} - the join has no home (D-2981)")
    return doc


def gate_names_owner(gate: str, token: str) -> bool:
    """True when the gate names the OWNER as a word, never when `owner` is part of an identifier.

    BUG-1026: a plain substring test read `RC_OWNER_OWED` as a human gate and forced a pipeline task to write
    around a Python constant. The boundary before the token is what distinguishes prose from an identifier;
    the suffix is deliberately unconstrained so `owner's`, `owner-word` and `owner-owed` still match.
    """
    return bool(re.search(rf"(?<![A-Za-z0-9_]){re.escape(token)}", gate, re.IGNORECASE))


def task_faults_coded(tasks: list, d: dict) -> list[tuple[str, str, str]]:
    """D-2985: the task register must obey its OWN declared schema (PURE - no I/O, so the oracle is testable).

    Five limbs, each with the failure it prevents:
      (1) a standing RULE is not a task: an `R-` id must be `state: rule` and is never counted as open work
          (MEASURED: R-1 sat at rank #1 of the MUST list in every face, because a rule never closes);
      (2) WHO must act is DECLARED, not inferred: `mover` is REQUIRED and must be one of the declared movers
          (a face that cannot say who must move a task cannot answer the owner's only question);
      (3) an owner GATE is a mover, and the gate text must name the owner's word - and a pipeline-moved task
          may not carry a gate that names the owner (the two fields would disagree);
      (4) a count a register owns has ONE home: a measured count in `title`/`why` is a restatement that goes
          stale (BUG-588/D-2692), and a count in `evidence` must carry its date (D-2660: a citation is a
          claim about the tree at the MOMENT OF MINT);
      (5) a task's PRIORITY is declared in the same vocabulary as the face that counts it: `priority` must be
          one of `task_priorities`, because an off-vocab value (e.g. the bug-severity token CRITICAL on T-197)
          is silently DROPPED from the MUST/SHOULD/WORTH census - the register-truth line then declares
          "64 open tasks (MUST 11 / SHOULD 47 / WORTH 5)" whose buckets sum to 63 (measured 2026-10-28).

    WHY IT RETURNS (id, CODE, message) AND NOT A MESSAGE (D-3359). A message is prose: it can be printed, but it
    cannot be JOINED, so a declared exemption could only be written as a count ("three are grandfathered") or as
    a substring match on English - and either one silences whichever fault happens to look like the pinned one.
    The code makes one fault IDENTIFIABLE, so `task_hygiene` below can exempt exactly that fault on exactly that
    row, and can FAIL when the exemption outlives its subject. `task_faults` is the message view and stays the
    ONLY reading the birth gate and the face rail name, so nothing that used this oracle had to change shape.
    """
    states, movers = set(d["task_states"]), set(d["task_movers"])
    priorities = set(d["task_priorities"])
    token = str(d["owner_gate_token"]).lower()
    out: list[tuple[str, str, str]] = []
    seen: set[str] = set()
    for t in tasks or []:
        tid = str(t.get("id", "")).strip()
        if not tid:
            out.append(("", "no_id",
                        "a task entry carries no id - a task with no id cannot be closed, diffed or cited"))
            continue
        if tid in seen:
            out.append((tid, "duplicate_id", f"{tid} is declared twice in the same register - one task, one home (D-2642)"))
        seen.add(tid)
        st, mv, pri = str(t.get("state", "")), str(t.get("mover", "")), str(t.get("priority", ""))
        gate = str(t.get("gate", "none")).strip().lower()
        if pri and pri not in priorities:
            out.append((tid, "priority_vocab",
                        f"{tid}: priority {pri!r} is not one of {sorted(priorities)} - a task's priority is "
                        f"DECLARED in config/gov_sync.yaml#task_priorities (one vocabulary, one home), and an "
                        f"off-vocab value is silently DROPPED from the MUST/SHOULD/WORTH census (D-2985)"))
        if st not in states:
            out.append((tid, "state_vocab",
                        f"{tid}: state {st!r} is not one of {sorted(states)} - a task's state is DECLARED "
                        f"(gatehood is mover: owner, not a state of its own)"))
        if mv not in movers:
            out.append((tid, "mover_vocab",
                        f"{tid}: mover {mv!r} is not one of {sorted(movers)} - WHO must act is REQUIRED on "
                        f"every entry (D-2985): without it the face cannot separate what only the OWNER can "
                        f"move from what the pipeline will move"))
        if tid.startswith("R-") and st != "rule":
            out.append((tid, "rule_state",
                        f"{tid}: an `R-` id is a STANDING RULE, not a task - state must be 'rule', because a "
                        f"rule that never closes must never be counted as open work"))
        if mv == "owner" and gate in ("", "none"):
            out.append((tid, "owner_gate_missing",
                        f"{tid}: mover: owner but gate is 'none' - name the owner's word that unblocks it "
                        f"(a task cannot be gated on a person who is never told what to decide)"))
        if mv != "owner" and token and gate_names_owner(gate, token):
            out.append((tid, "owner_gate_disagrees",
                        f"{tid}: the gate names the {token!r} but mover says {mv!r} - the two fields disagree; "
                        f"a task the pipeline cannot advance is mover: owner"))
        for field in ("title", "why"):
            m = COUNT_NOUN_RE.search(str(t.get(field, ""))) or CENSUS_SCALAR_RE.search(str(t.get(field, "")))
            if m:
                out.append((tid, f"count_restated_{field}",
                            f"{tid}.{field} restates a measured count ({m.group(0)!r}) - a count a register "
                            f"owns has ONE home (BUG-588/D-2692): state it in `evidence` with its date, or "
                            f"leave it to the census the faces derive from the block"))
        # CORRECTED 2026-11-06 (BUG-1318), because the check could not see the register's OWN convention: `--close`
        # writes the dated measurement to `closure_evidence`, not to `evidence`, so a CLOSED row whose citation is
        # dated exactly where this writer puts it was still flagged. Reading both fields tests the property the rule
        # is actually about - the row's evidence carries a moment - instead of one field's spelling of it.
        ev = str(t.get("evidence", "")) + " " + str(t.get("closure_evidence", ""))
        if re.search(r"\d", ev) and not DATE_RE.search(ev):
            out.append((tid, "evidence_undated",
                        f"{tid}.evidence carries a measurement with no date - a citation is a claim at the "
                        f"MOMENT OF MINT (D-2660): add the date it was measured"))
    return out


#: EVERY code this oracle can return, declared HERE so a grandfather pin can never name one that does not exist -
#: an undeclared code would silently exempt nothing while reading as an exemption (the D-3034 shape).
FAULT_CODES: tuple[str, ...] = ("no_id", "duplicate_id", "priority_vocab", "state_vocab", "mover_vocab",
                                "rule_state", "owner_gate_missing", "owner_gate_disagrees",
                                "count_restated_title", "count_restated_why", "evidence_undated")


def task_faults(tasks: list, d: dict) -> list[str]:
    """The MESSAGE view of the oracle - the ONE reading the birth gate and the face rail name (D-2985).

    Kept as `list[str]` on purpose: a message is what a human reads on a face, and every existing caller (the
    birth gate in scripts/task_register.py, THIS module's own controls, the register's own rail) was written
    against that shape. The coded view above is where the machine-readable identity lives.
    """
    return [message for _, _, message in task_faults_coded(tasks, d)]


def task_hygiene(tasks: list, d: dict) -> tuple[list[str], list[str], list[str]]:
    """(live fault messages, honored grandfather lines, PIN faults) - the ONLY place a declared exemption is applied.

    WHY THIS EXISTS AT ALL (BUG-1321, limb (a)). `derive()` used to raise `SystemExit` when this oracle returned
    anything, and `derive()` is what writes every derived face - so ONE illegal row stopped EVERY face from being
    re-derived, and the faces kept publishing an older census under a current date with nothing on them saying so
    (MEASURED: the boot face read 1451 decisions / 1158 bugs / 75 live tasks against registers reading 1454 /
    1163 / 77). A local defect became a global outage, and four sittings inherited three `!!` as a tolerated
    state. LIMB (b) - the refusal now WRITES the freeze onto the faces (frozen_line/freeze_face) instead of
    staying silent - is the other half, and this list is EMPTY today: the three rows were repaired, not pinned.

    WHAT A PIN MAY AND MAY NOT DO. A pin is (task id -> the FAULT CODES declared against it), and it exempts ONE
    code on ONE row - never a count, never a substring, never a whole register. It exists so a pre-existing row
    can be declared debt instead of freezing the face set, and it is SHRINK-ONLY by construction, in both
    directions: (1) a pin whose (row, code) no longer faults is a PIN FAULT, not a quiet pass, because a pin that
    outlives its subject can hide a DIFFERENT fault on the same row; (2) a pin naming an unknown code, an absent
    row, a plain string instead of a list, or a mapping that is not a mapping of lists is a PIN FAULT. Both are
    FATAL to the caller, so the pin list can only ever be shortened by repair - never re-used, never widened by
    accident, and never made to answer for a fault it was not written about.

    WHAT IT DELIBERATELY DOES NOT DO. It does not touch the BIRTH gate: `scripts/task_register.py` calls
    `task_faults` - the unexempted view - so a NEW row can never be born against a pin, and the population of
    grandfathered rows can only shrink. And it does not weaken a limb: the three limbs that fire today still fire;
    their messages still print (as NOTE lines), and the count of them is printed too, so a reader sees declared
    debt rather than a clean face.
    """
    pins = d.get("task_hygiene_grandfathered")
    if pins is None:
        pins = {}
    pin_faults: list[str] = []
    if not isinstance(pins, dict):
        return (["freeze-limb: config/gov_sync.yaml#task_hygiene_grandfathered is not a mapping - a pin list no "
                 "reader can parse is not an exemption, it is a silent refusal to apply any"],
                [], ["the grandfather declaration is not a mapping (D-3359)"])
    coded = task_faults_coded(tasks, d)
    live: list[str] = []
    honored: list[str] = []
    present = {str(t.get("id", "")).strip() for t in tasks or []}
    matched: set[tuple[str, str]] = set()
    for tid, code, message in coded:
        allowed = pins.get(tid)
        if isinstance(allowed, list) and code in [str(c) for c in allowed] and tid:
            matched.add((tid, code))
            honored.append(f"{tid}: {code} - a DECLARED pre-existing fault (BUG-1321/T-353); the row is still "
                           f"illegal and the remedy is the cell-mutability act, not this pin")
            continue
        live.append(message)
    for tid, codes in sorted(pins.items()):
        tid = str(tid)
        if not isinstance(codes, list):
            pin_faults.append(f"pin {tid!r}: the value is not a list of codes - a pin must name WHICH fault it "
                              f"exempts, because a bare id would exempt whatever happens to be wrong there")
            continue
        for code in codes:
            code = str(code)
            if code not in FAULT_CODES:
                pin_faults.append(f"pin {tid!r}: {code!r} is not one of the declared fault codes {list(FAULT_CODES)} "
                                  f"- an unknown code exempts nothing while reading as an exemption (D-3034)")
            elif tid not in present:
                pin_faults.append(f"pin {tid!r}: no such row in the register - a pin with no subject is a stale "
                                  f"exemption, and deleting it is the only lawful act")
            elif (tid, code) not in matched:
                pin_faults.append(f"pin {tid!r}: {code!r} no longer faults on that row - the pin has outlived its "
                                  f"subject, and an outlived pin can hide a DIFFERENT fault on the same row. "
                                  f"Shorten the pin (D-3359: shrink-only, in both directions)")
    return live, honored, pin_faults


def _read(rel: str) -> str:
    # D-2982 (C16): STRICT - a face that cannot be decoded must fail loud, not be silently repaired into a
    # byte-identical-looking text this writer would then rewrite from (BUG-521 class).
    return (REPO / rel).read_text(encoding="utf-8")


def face_date(tasks: dict, override: str | None = None) -> str:
    """The date a derived face PRINT'S: the TASK REGISTER's own `updated`, never the wall clock (BUG-1327).

    WHY NOT `today()` (MEASURED 2026-11-07 00:03, zero model calls). The registers were BYTE-IDENTICAL on both
    sides of midnight - the census stamp read 025e3cf7af891a25 in the committed face AND in the re-derivation - and
    the derived blocks still differed, by ONE token: the date. So `gov_sync.py --check` read rc 1 on all four
    faces and `just health` died at its gov-sync line having found NOTHING. A date taken from the CLOCK can only go
    stale; that is D-2648's own argument one level up, where it is applied to a date CONSTANT. `updated:` is
    bumped by the register's OWN writer on every write, so it is a fact about the DATA: two derivations over one
    census are IDENTICAL BYTES, and a face's date means what a reader needs it to mean - "the census I describe is
    as of this day" - rather than "the day somebody happened to run the deriver".

    Args:
        tasks: the parsed task register.
        override: an explicit date (the `GOV_SYNC_DATE` pin, for a reproducible replay).

    Returns:
        The date string. Raises SystemExit when the register carries none: C16, a missing value is fatal and is
        never replaced by the clock - which is exactly the defect this function exists to retire.
    """
    if override:
        return str(override)
    value = str((tasks or {}).get("updated") or "")
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", value):
        raise SystemExit(
            "FAIL-CLOSED (BUG-1327): the task register carries no `updated: YYYY-MM-DD`, so a derived face has no "
            "date of its own. The face date is READ FROM THE REGISTER and never taken from the clock - a clock "
            "date reds every face at midnight with nothing changed.")
    return value


def derive(d: dict) -> dict:
    """Every number a face is allowed to print, READ FROM THE REGISTERS (never typed)."""
    reg = d["registers"]
    dec = yaml.safe_load(_read(reg["decisions"]["census"])) or {}
    bugs = yaml.safe_load(_read(reg["bugs"]["census"])) or {}
    tasks = yaml.safe_load(_read(reg["tasks"]["register"])) or {}
    man = yaml.safe_load(_read(reg["manifest"]["path"])) or {}
    version_value = man
    for part in str(reg["manifest"]["key"]).split("."):
        version_value = (version_value or {}).get(part) if isinstance(version_value, dict) else None
    states, by_cat = {}, {}
    summ = dec.get("summary", {}) or {}
    for k, v in summ.items():
        if isinstance(v, int):
            states[k] = v
    open_states = d["open_decision_states"]
    need_action = sum(states.get(s, 0) for s in open_states)
    all_tasks = tasks.get("tasks") or []
    #: D-3359/BUG-1321: a fault in ONE row used to abort EVERY face (this call is what writes them), so three
    #: illegal rows silently froze the whole face set. The declared exemption list is applied HERE and nowhere
    #: else: live faults still block, PIN faults block, and every exempted fault is PRINTED as declared debt so a
    #: reader sees a face with three known pre-existing faults rather than a clean face or a frozen one.
    faults, honored, pin_faults = task_hygiene(all_tasks, d)
    for f in pin_faults:
        print("  !! " + f)
    for f in faults:
        print("  !! " + f)
    for line in honored:
        print("  NOTE declared: " + line)
    if pin_faults or faults:  # C16: a register that breaks its own declared schema is not readable-as-true
        # T-356/BUG-1321 limb (b): THE REFUSAL STANDS AND IS NOW WRITTEN. A face must not publish counts its
        # register cannot support, so no count is derived here - but a face that keeps printing the LAST census
        # under a CURRENT date with nothing saying so is a verdict claiming more than its instrument measured
        # (D-3273). The caller writes the FROZEN statement onto every face instead (freeze()/freeze_face()).
        return {"frozen": list(pin_faults) + list(faults)}
    # D-2985: a RULE is never open work; a task's MOVER decides which lane of the face it belongs to.
    live = [t for t in all_tasks if str(t.get("state")) not in ("done", "superseded", "rule")]
    rules = [t for t in all_tasks if str(t.get("state")) == "rule"]
    pri = {p: sum(1 for t in live if t.get("priority") == p) for p in d["task_priorities"]}
    owner_moved = [t for t in live if t.get("mover") == "owner"]
    pipeline_moved = [t for t in live if t.get("mover") != "owner"]
    open_bugs = bugs.get("open") or []
    open_ids = [str(b.get("id")) for b in open_bugs]
    # ONE population for OPEN-ness (the census) and one for severity (the id's first heading at ANY depth).
    sev, unlab = severity_census(d, set(open_ids))
    stamp8 = str(dec.get("decisions_sha256_16", ""))[:16]
    sys.path.insert(0, str(REPO / "scripts"))
    #: THE FACE'S DATE IS THE REGISTER'S, NOT THE CLOCK (BUG-1327): see face_date() for the measurement.
    today = face_date(tasks, os.environ.get("GOV_SYNC_DATE"))
    return {
        "decisions_total": dec.get("total_decisions", 0), "states": states, "need_action": need_action,
        "stamp": stamp8, "date": today,
        "bugs_total": bugs.get("total_ids", 0), "bugs_open": bugs.get("open_n", 0), "bugs_closed": bugs.get("closed_n", 0),
        # BUG-1283: a THIRD bucket, carried into every face. A held bug is neither owed nor repaired, and a face
        # that prints total = open + closed would silently make the three un-reconcilable in the reader's head.
        "bugs_held": bugs.get("held_n", 0),
        "bugs_divergent": bugs.get("divergent_n", 0), "divergent": bugs.get("divergent") or [],
        "sev": sev, "unlabelled": len(unlab), "open_bugs": open_bugs, "headed_ids": len(open_ids),
        "tasks": live, "rules": rules, "all_tasks": all_tasks, "pri": pri,
        "owner_moved": owner_moved, "pipeline_moved": pipeline_moved,
        "tasks_total": len(live),
        "version": str(version_value or "unknown"),
        "open_states": open_states,
    }


def register_truth(d: dict, x: dict) -> str:
    """The ONE restatement line - shaped for the faces rail's own regex (BUG-588/D-2692).

    D-2985: the task half of the line now names WHO must move the work. A bare "15 open tasks" was true of
    three different situations at once - a standing rule that never closes, work only the OWNER can advance,
    and work the pipeline will advance - which is what made the top of every face unreadable: the owner saw
    obligations he had already given the agent, and the agent saw a gate it could never pass.
    """
    return (f"{x['decisions_total']} decisions (census stamp {x['stamp']}, {x['date']}) · "
            f"{x['bugs_total']} bugs ({x['bugs_open']} open / {x['bugs_closed']} closed / {x['bugs_held']} held; "
            f"highest OPEN = {str(x['open_bugs'][-1]['id']) if x['open_bugs'] else 'none'}) · "
            f"{x['tasks_total']} open tasks (MUST {x['pri'].get('MUST', 0)} / SHOULD {x['pri'].get('SHOULD', 0)} / "
            f"WORTH {x['pri'].get('WORTH', 0)}; OWNER-moved {len(x['owner_moved'])}, "
            f"pipeline-moved {len(x['pipeline_moved'])}; {len(x['rules'])} standing rule(s) never close)")


def _glyph(d: dict, word: str) -> str:
    """D-2987: the DECLARED sign for a state word, or '' when the map declares none.

    The RENDERER does not fail closed here - the completeness control is the rail
    (scripts/check_governance_faces.py#glyph_faults), so one missing key is reported as a fault against the
    DECLARATION instead of crashing every face this writer owns.
    """
    return str((d.get("state_glyphs") or {}).get(str(word), ""))


def _cell(d: dict, word: str, text) -> str:
    """The sign AND the text ('🔴 open 32'), through ONE helper.

    One helper, so every surface renders a state the same way, and so the sign can never be hand-typed into a
    face: it is a RENDERING of the state the register owns, never a second home (D-2987, D-2642).
    """
    g = _glyph(d, word)
    return f"{g} {text}".strip()


def _sev_of(bug: dict) -> str:
    """A bug's declared severity word, read from its OWN heading (the register's slot, D-2985)."""
    m = SEV.search(str(bug.get("title", "")).upper())
    return m.group(1) if m else ""


def _dec_bucket(d: dict, label: str, states: list, x: dict) -> str:
    """One DECLARED decision bucket, as the face renders it.

    D-2987/C28: a state the register counts as ZERO is SUPPRESSED and an empty bucket prints nothing - the
    face is a VIEW (face_list_limit's rule: the full set stays in the registers). The axis is not weakened by
    this: it stays DECLARED in config/gov_sync.yaml and check_governance_faces.partition_faults still fails
    closed if a counted state has no bucket. MEASURED before suppression: three always-zero void states were
    printed into the block that a boot-loaded face carries into EVERY session.
    """
    live = [(s, x["states"].get(s, 0)) for s in states if x["states"].get(s, 0)]
    if not live:
        return ""
    return f" | {label}: " + " · ".join(f"{_cell(d, s, s)} {n}" for s, n in live)


def _hidden_rows(d: dict, shown: int, total: int) -> list:
    """The rows a face did NOT print must be named (BUG-842/T-142).

    MEASURED 2026-10-16, by the owner reading his own face and asking why the lane never moved: the PIPELINE
    LANE announced 35 and printed 12 with nothing saying so, and because it sorts by (priority, id) the rows
    it prints are the MUST tasks - exactly the rows that outlive a session. A face IS a view
    (config/gov_sync.yaml#face_list_limit), but a view that does not SAY it is one reports 35 and shows 12
    with no lie anyone can catch. The note's text is DECLARED in config, never typed here (C12).
    """
    if total <= shown:
        return []
    note = str(d["face_list_truncation_note"])
    for token, value in (("{shown}", shown), ("{total}", total), ("{limit}", shown)):
        note = note.replace(token, str(value))
    return [">", "> _" + note + "_"]


def render_block(d: dict, x: dict, decs: list | None = None) -> str:
    lim = int(d.get("face_list_limit", 12))
    order = {p: i for i, p in enumerate(d["task_priorities"])}
    out = [IDX_S,
           "> **LIVE INDEX (D-2981 - DERIVED; do NOT hand-edit inside these sentinels).**",
           f"> Register truth (BUG-588/D-2692 - the census is the ONE home; nothing below restates a count): {register_truth(d, x)}.",
           ">",
           # D-2987 (BUG-765): every DECLARED bucket is printed, so the line accounts for the WHOLE
           # register instead of the part it used to name. The buckets PARTITION the axis
           # (check_governance_faces.partition_faults), so the counts below are exact by construction -
           # MEASURED before this: 981 of 1114, with 133 `ratified` decisions invisible.
           f"> Decisions NEEDING ACTION: **{x['need_action']}** of {x['decisions_total']} — " +
           (" · ".join(f"{_cell(d, s, s)} {x['states'].get(s, 0)}" for s in x["open_states"]
                       if x['states'].get(s, 0)) or "none") +
           "".join(_dec_bucket(d, lbl, d[bucket], x) for lbl, bucket in
                   (("in effect", "decision_in_effect_states"),
                    ("closed", "decision_closed_states"),
                    ("void (never used)", "decision_void_states"))) +
           f" — the DECLARED buckets sum to the whole register ({x['decisions_total']}, D-2987/BUG-765)",
           ">",
           f"> Open BUGS by severity (population = the census's {x['bugs_open']} open ids; severity read from each id's FIRST heading at ANY hash depth): {_cell(d, 'CRITICAL', 'CRITICAL')} {x['sev'].get('CRITICAL', 0)} · "
           f"{_cell(d, 'HIGH', 'HIGH')} {x['sev'].get('HIGH', 0)} · {_cell(d, 'MED', 'MED')} {x['sev'].get('MED', 0)} · "
           f"{_cell(d, 'LOW', 'LOW')} {x['sev'].get('LOW', 0)} · UNLABELLED {x['unlabelled']} (BUG-757) of {x['bugs_open']} open.",
           ">",
           # D-2985: the OWNER LANE leads. The four previous lines said "MUST tasks" and stopped there, so a
           # standing rule, two owner-gated items and one actionable task rendered as one list in priority
           # order - and the owner, reading his own register, saw three things he had already handed over.
           f"> **{d['face_owner_lane_label']} ({len(x['owner_moved'])}) — what ONLY YOU can move; the pipeline cannot "
           f"advance these, each needs YOUR word:**",
           ">",
           "> | id | pri | what YOU decide | the gate |",
           "> |---|---|---|---|"]
    for t in sorted(x["owner_moved"], key=lambda t: (order.get(t.get("priority"), 9), str(t.get("id")))):
        out.append(f"> | {t.get('id')} | {_cell(d, t.get('priority'), t.get('priority'))} | "
                   f"{str(t.get('title',''))[:110]} | {str(t.get('gate',''))[:70]} |")
    out += [">",
            f"> **{d['face_pipeline_lane_label']} ({len(x['pipeline_moved'])}) — {d['face_pipeline_lane_note']}:**",
            ">",
            "> | id | pri | state | task | evidence |",
            "> |---|---|---|---|---|"]
    for t in sorted(x["pipeline_moved"], key=lambda t: (order.get(t.get("priority"), 9), str(t.get("id"))))[:lim]:
        ev = str(t.get("evidence", ""))[:90].replace("|", "/")
        out.append(f"> | {t.get('id')} | {_cell(d, t.get('priority'), t.get('priority'))} | "
                   f"{_cell(d, t.get('state'), t.get('state'))} | {str(t.get('title',''))[:110]} | {ev} |")
    out += _hidden_rows(d, lim, len(x["pipeline_moved"]))
    if x["rules"]:
        out += [">",
                f"> **STANDING RULES — in effect, never close ({len(x['rules'])}):**",
                ">",
                "> | id | rule |",
                "> |---|---|"]
        for t in x["rules"]:
            out.append(f"> | {_cell(d, 'rule', t.get('id'))} | {str(t.get('title',''))[:120]} |")
    out += [">",
            "> **Open decisions needing action (newest first; the states are DECLARED in config/gov_sync.yaml):**",
            ">",
            "> | id | state | category | title |",
            "> |---|---|---|---|"]
    decs = _open_decisions(d, x) if decs is None else decs
    for e in decs[:lim]:
        out.append(f"> | {e['id']} | {e['state']} | {str(e.get('category',''))[:26]} | {str(e.get('title',''))[:100]} |")
    out += _hidden_rows(d, lim, len(decs))
    severe = _severe(x)
    out += [">",
            "> **Open bugs, most severe first:** " +
            " · ".join(_cell(d, _sev_of(b), b["id"]) for b in severe[:lim]) + ".",
            # MEASURED 2026-11-19 (BUG-1612): this line was the ONLY lane with no truncation note, so with 13
            # CRITICAL open it printed 12 and said nothing - and the row it dropped was BUG-677. The rule the
            # PIPELINE LANE already carries (BUG-842/T-142: a view that does not SAY it is one reports 35 and
            # shows 12 with no lie anyone can catch) applies here for exactly the same reason, and the ordering
            # makes it worse: sorted by (severity, id), the row that falls off is the HIGHEST-ID critical, not
            # the least important one.
            *_hidden_rows(d, lim, len(severe)),
            IDX_E]
    return "\n".join(out)


def _open_decisions(d: dict, x: dict) -> list:
    reg = d["registers"]["decisions"]["registry"]
    doc = yaml.safe_load(_read(reg)) or {}
    out = []
    for e in doc.get("decisions") or []:
        if str(e.get("state", "")).lower() in d["open_decision_states"]:
            out.append({"id": e.get("id"), "state": e.get("state"), "category": e.get("category"), "title": e.get("title")})
    # MEASURED 2026-11-19 (BUG-1612): this used to be `sorted(out, key=str(id), reverse=True)`, and the id space
    # has TWO SPELLINGS - 42 of the 82 needing-action rows are written `D299` and the rest `D-3172`. In ASCII
    # `D3...` > `D-...`, so EVERY legacy id outranked EVERY canonical one and the face's "newest first" was in
    # fact the OLDEST first: it showed D312, D311, D299, D280 forever, while the true newest was D-3172, and no
    # canonical id could ever reach the list. THE FIX IS TO STOP PARSING THE ID AT ALL: the register is
    # append-only (D-2655), so FILE ORDER *IS* CHRONOLOGICAL ORDER, and reversing it is "newest first" by
    # construction - immune to the spelling, the zero-padding and any future id format (the same "one fact, two
    # spellings" trap D-3289 closed in the supersession graph).
    return list(reversed(out))


def _severe(x: dict) -> list:
    rank = {"CRITICAL": 0, "HIGH": 1, "MED": 2, "LOW": 3}
    def key(b):
        m = SEV.search(str(b.get("title", "")).upper())
        return (rank.get(m.group(1), 9) if m else 9, str(b.get("id")))
    return sorted(x["open_bugs"], key=key)


def render_seed_status(d: dict, x: dict) -> str:
    """D-2985: the BOOT face leads with the OWNER's obligations.

    session_seed.yaml is loaded at boot, so it is the one derived face that reaches EVERY session. It used
    to render the top three MUST tasks - which was, in fact, a standing rule the pipeline keeps itself, plus
    two items only the owner can move; the actionable work never appeared. The boot line now says what the
    owner must decide and what the agent will do, in that order.
    """
    own = "; ".join(f"{_cell(d, t.get('priority'), t.get('id'))} {str(t.get('title'))[:70]}" for t in
                    sorted(x["owner_moved"], key=lambda t: str(t.get("id")))[:3]) or "nothing"
    nxt = "; ".join(f"{_cell(d, t.get('priority'), t.get('id'))} {str(t.get('title'))[:70]}" for t in
                    sorted(x["pipeline_moved"], key=lambda t: str(t.get("id")))[:3]) or "nothing"
    return (f"{x['date']} D-2981: the user-facing faces are DERIVED (scripts/gov_sync.py) and "
            f"joined to the registers. Register: {x['decisions_total']} decisions ({x['need_action']} needing action) / "
            f"{x['bugs_total']} bugs ({x['bugs_open']} open / {x['bugs_held']} held) / {x['tasks_total']} open tasks "
            f"({len(x['owner_moved'])} OWNER-moved, {len(x['pipeline_moved'])} pipeline). "
            f"YOURS: {own}. AGENT NEXT: {nxt}.")


def _extract_block(text: str) -> str | None:
    """The CURRENT block bytes, or None when the face carries no block (the honest comparison:
    compare the bytes IN THE FILE to the bytes the renderer produces - not two rewrites of them)."""
    if IDX_S not in text or IDX_E not in text:
        return None
    s = text.index(IDX_S)
    return text[s:text.index(IDX_E, s) + len(IDX_E)]


def _replace_block(text: str, block: str) -> tuple:
    """Replace the sentinel block (or insert it where the face's live-index heading is)."""
    if IDX_S in text:
        s = text.index(IDX_S)
        e = text.index(IDX_E, s) + len(IDX_E)
        return text[:s] + block + text[e:], "replaced"
    return text, "absent"


def _recut_census(text: str, truth: str, d: dict, x: dict) -> tuple:
    """Own EVERY restatement line in the face's LIVE region (BUG-588/D-2692; closes BUG-756).

    D-2985 (SCOPE): the region BELOW the history marker is NOT re-cut. It is declared "DATED HISTORY:
    append-only, NOT a register" (D-2981), and MEASURED 2026-10-13 this writer was rewriting counts inside
    those snapshots to TODAY'S value while the line still said "as measured then" - i.e. this writer was
    making historical claims FALSE, the one thing the history declaration forbids (R-D410). A historical
    count is scoped by the moment the line names; the derived block owns the current one.
    """
    head, sep, tail = text.partition(HIS)
    dec_sub = f"{x['decisions_total']} decisions (census stamp {x['stamp']}, {x['date']})"
    n0 = len(CENSUS_DEC_BARE.findall(head))
    bug_sub = f"{x['bugs_total']} bugs ({x['bugs_open']} open / {x['bugs_closed']} closed / {x['bugs_held']} held;"
    n1 = len(CENSUS_DEC.findall(head))
    n2 = len(CENSUS_BUG.findall(head))
    head = CENSUS_DEC.sub(dec_sub, head)
    head = CENSUS_DEC_BARE.sub(f"{x['decisions_total']} decisions", head)
    head = CENSUS_BUG.sub(bug_sub, head)
    return head + sep + tail, n0 + n1 + n2


def severity_census(d: dict, open_ids: set[str]) -> tuple:
    """ONE population for both the severity distribution and the gap (BUG-757, re-measured by D-2985).

    POPULATION, stated so the number is reproducible: the ids the CENSUS calls OPEN (governance/bug_status.json
    - the ONE home for OPEN-ness, D-2642), each carrying the severity token of its FIRST heading at ANY hash
    depth (a later heading is an UPDATE of the same bug). Both halves were wrong before and in opposite
    directions, which is why the line could not be checked: the old reader re-derived OPEN-ness from a heading
    token (so 88 bugs the register calls CLOSED were counted as open) and required EXACTLY two hashes (so 18
    open bugs written with three were invisible - the BUG-426/427 class). MEASURED 2026-10-13: 255 counted
    open-ish vs 185 open, and the parts summed to 255 for a population of 185.
    """
    log = _read(d["registers"]["bugs"]["log"])
    first: dict[str, str] = {}
    for m in BUG_HEAD.finditer(log):
        first.setdefault("BUG-" + m.group(1), m.group(2).upper())
    sev = {s: 0 for s in d["severity_tokens"]}
    unlab = []
    for bid in sorted(open_ids):
        head = first.get(bid)
        s2 = SEV.search(head) if head is not None else None
        if s2 and s2.group(1) in sev:
            sev[s2.group(1)] += 1
        else:
            unlab.append(bid)  # no heading, or a heading with no severity token: the gap, one bucket
    return sev, unlab


def severity_gap(d: dict, open_ids: set[str]) -> list:
    """Open ids with NO severity token (BUG-757) - the SHRINK-ONLY ceiling's population."""
    return severity_census(d, open_ids)[1]


def prose_ceiling() -> int:
    """The grandfathered prose count, derived from the PIN that names the same records (BUG-1191, D-3034).

    WHY TWO HOMES BECAME ONE. config/gov_sync.yaml carried `supersedes_prose_grandfathered: 5` while
    config/decisions_policy.yaml#graph.pinned_prose_supersedes named the SAME five records - one fact in two
    homes, and two homes can disagree. They were not equally strong either: a PIN names its subjects, so a pin
    whose subject stops offending FAILS (BUG-542) and no route may widen it, whereas a bare NUMBER can be raised
    by a one-character edit that no rail can distinguish from discipline. And this rail only fires when the
    measurement EXCEEDS the ceiling, so a ceiling left standing above a debt that was PAID silently hands the
    permission back - the exact shape of self-sabotage this file exists to prevent. So the number is DERIVED:
    retiring the five pins retires the permission in the same act, and there is no second number to forget.
    """
    if not POLICY_PATH.exists():
        raise SystemExit("FAIL-CLOSED (C16): " + POLICY_PATH.name + " does not exist - the prose ceiling is "
                         "DERIVED from #graph.pinned_prose_supersedes and cannot be read from a file that is absent")
    policy = yaml.safe_load(POLICY_PATH.read_text(encoding="utf-8")) or {}
    pins = (policy.get("graph") or {}).get("pinned_prose_supersedes")
    if not isinstance(pins, list):
        raise SystemExit("FAIL-CLOSED (C16): " + POLICY_PATH.name + "#graph.pinned_prose_supersedes does not "
                         "resolve to a LIST - a missing or mistyped pin would silently yield a ceiling of zero (or "
                         "a nonsense one from len() over a scalar), and neither may be read as a measurement")
    return len(pins)


def prose_ceiling_faults(prose: list, ceiling: int) -> list[str]:
    """The named fault when the register carries MORE prose `supersedes:` entries than the pin tolerates.

    Extracted so the ceiling is a CONTROL and not only a code path (BUG-492): a rail never seen to refuse is a
    comment, and this comparison had no known-answer control of its own before BUG-1191 - the five grandfathered
    entries meant it could never fire on the live register.
    """
    if len(prose) <= ceiling:
        return []
    shown, hidden = prose[:6], max(len(prose) - 6, 0)
    return [f"decisions: {len(prose)} supersedes entr(ies) name no record (prose), over the shrink-only ceiling "
            f"{ceiling} - `supersedes` is an ID-list for lineage; a retired PRACTICE goes in `supersedes_note:` "
            f"(D-3289). Entries: {shown}" + (f" (+{hidden} more)" if hidden else "")]


def divergence_ceiling_faults(d: dict, x: dict) -> list[str]:
    """BUG-481: a body paragraph that claims a closure, over the declared shrink-only ceiling. PURE.

    The ids are NOT removed from the open set by this rule and this rule cannot close anything: the header is the
    event (D-2642). Removing them would release freeze obligations (config/freeze_window.yaml reads this register)
    and break the agreement join in scripts/check_bug_recall.py, so the divergence is a QUALIFIER - an accepted
    negative, recorded rather than silently chosen (D-3038).
    """
    div_ceil = int(d.get("bug_divergence_grandfathered") or 0)
    n = int(x.get("bugs_divergent") or 0)
    listed = len(x.get("divergent") or [])
    if n > listed:   # R5 FINDING-4: the count and the list must not be able to disagree silently
        return [f"buglog: the census says {n} divergent id(s) but lists {listed} - the fault cannot name what the "
                f"register did not record (C16), so this is a FAULT of the census, not of the log"]
    if n <= div_ceil:
        return []
    # R5 FINDING-4: a COUNT cannot say WHICH ids are new, so the fault must not claim to. It names every id over
    # the ceiling when that set is small, and says plainly how many it withheld - the earlier "New: [...]" sliced
    # by id order and would have labelled already-accepted ids as new, which is an unfalsifiable fault.
    over = [str(e.get("id")) for e in (x.get("divergent") or [])]
    shown, hidden = over[:6], max(len(over) - 6, 0)
    return [f"buglog: {n} OPEN id(s) whose own last paragraph claims a closure that no header event records, "
            f"over the shrink-only ceiling {div_ceil} (BUG-481). Ids: {shown}"
            + (f" (+{hidden} more)" if hidden else "")
            + " - append the status EVENT, never edit the body"]


def _norm_id(record: dict) -> str:
    """The dash spelling is ONE token (`D-331` == `D331`, C21). Mirrors
    scripts/recompute_decision_summary.py#normalized_id - the ONE home - rather than importing it, so this
    writer does not drag the mint CLI's write_guard/handoff imports into the faces rail for a three-line read."""
    return str(record.get("id") or "").strip().replace("D-", "D").upper()


def _supersedes_lineage(decisions: list, force_states: set[str]) -> tuple[list[str], list[str]]:
    """(prose, still_active) - the whole-register supersedes/lineage sanity check, PURE (no I/O, testable).

    The `supersedes:` field is DECLARED an ID-list for lineage: every entry must be a decision id (D-NNNN)
    that RESOLVES to a record, and the field's only meaning is "this decision replaces the named one".
    lineage_problems (scripts/recompute_decision_summary.py) validates that contract at MINT time only, so a
    prose entry that predates the rail is invisible forever - a `supersedes:` entry that normalizes to no
    record answers "what it replaced" with silence (D-3034/D-3216). This rail walks EVERY edge in the register
    once, on both --check and --apply, and returns the two defect classes the mint rail cannot see:
      (a) prose / non-resolving entries - the field is ID-list-for-lineage; prose belongs in `decision` text,
          never in `supersedes:`;
      (b) superseded-but-still-in-force pairs - the link exists but the target was never retired. This is NOT
          always a defect: the field cannot express a PARTIAL supersession (the superseding record retires only
          the target's ownership of ONE bug while the target stays in force for its other bugs - measured
          D-3261/D-3146), so (b) is REPORTED, never refused; the owner decides whether a retirement was
          forgotten.
    Returns two lists of one-line strings (one per defect) so check() can count them against the declared
    shrink-only ceiling for (a) and print each by name.
    """
    index = {_norm_id(r): r for r in decisions if isinstance(r, dict)}
    prose: list[str] = []
    still_active: list[str] = []
    for r in decisions:
        if not isinstance(r, dict):
            continue
        val = r.get("supersedes")
        if not val:
            continue
        for s in (val if isinstance(val, list) else [val]):
            entry = str(s).strip()
            target = index.get(_norm_id({"id": entry}))
            if target is None:
                prose.append(f"{r.get('id')} supersedes {entry!r} - a supersession link that resolves to no "
                             f"record answers 'what it replaced' with silence (D-3034/D-3216)")
            elif str(target.get("state") or "").strip().upper() in force_states:
                #: A DECLARED partial is not a forgotten one (D-3289, 2026-11-02). The field cannot express
                #: "this edge retires ONE CLAUSE or ONE BUG" - so the record says it in `supersedes_note:`, and
                #: this rail READS that cell instead of asking the owner the same question on every sync. The
                #: escape is not free and not silent: the note is a NAMED cell on the record, D-3289 is the
                #: ruling that bound the three live edges, and T-325's totality rail is where a note that asserts
                #: nothing gets refused. Before the note existed, 3 edges printed an owner question every run.
                if str(r.get("supersedes_note") or "").strip():
                    continue
                still_active.append(f"{r.get('id')} supersedes {target.get('id')} which is still "
                                    f"{str(target.get('state')).strip()} - a supersession that did not retire "
                                    f"its target (report-only: partial supersession is legitimate; the owner "
                                    f"decides whether a retirement was forgotten)")
    return prose, still_active


def supersedes_lineage(d: dict) -> tuple[list[str], list[str]]:
    """Read the decision registry and run the pure whole-register supersedes check (see _supersedes_lineage)."""
    doc = yaml.safe_load(_read(d["registers"]["decisions"]["registry"])) or {}
    force = {str(s).strip().upper() for s in d["decision_in_effect_states"]}
    return _supersedes_lineage(doc.get("decisions") or [], force)


def _write(path: pathlib.Path, text: str) -> str:
    # D-401/I1: EVERY governed write declares its writer and what it owns. OWNED_ANY is the declared marker
    # for "this writer owns the whole artifact" (the faces are DERIVED in full). D-2982: the guard is imported
    # STATICALLY at the top of this module, so the ownership audit can see it, and there is no unguarded
    # fallback left to bypass it.
    write_document(path, text, writer="scripts/gov_sync.py", owned_keys={OWNED_ANY})
    return "write_guard"


def check(d: dict, x: dict) -> int:
    faults = []
    for face in d["faces"]:
        p = REPO / face["path"]
        text = p.read_text(encoding="utf-8")  # D-2982 (C16): STRICT - a laundered byte would be compared as a face
        if face.get("index_block"):
            if IDX_S not in text or IDX_E not in text:
                faults.append(f"{face['path']}: no GOV-INDEX block (run --apply); a face with no derived block cannot be checked")
            else:
                cur = _extract_block(text)
                want = render_block(d, x)
                if cur != want:
                    faults.append(f"{face['path']}: the GOV-INDEX block is STALE (the bytes in the file differ "
                                  f"from the bytes the registers derive - run --apply)")
            if face.get("history_boundary") and HIS not in text:
                faults.append(f"{face['path']}: no GOV-HISTORY-START marker - history is not declared")
        if face.get("derived_fields"):
            for f in face["derived_fields"]:
                val = _field(text, f["key"])
                want = x["version"] if f["from"] == "manifest" else render_seed_status(d, x)
                if val != want:
                    faults.append(f"{face['path']}: {f['key']} is STALE (derived value differs)")
    bad = severity_gap(d, {str(b.get("id")) for b in (x["open_bugs"] or [])})
    ceil = int(d.get("severity_grandfathered", 0))
    if len(bad) > ceil:
        faults.append(f"buglog: {len(bad)} of the register's OPEN ids carry no severity token, over the "
                      f"shrink-only ceiling {ceil} (BUG-757). New: {bad[ceil:][:6]}")
    # BUG-481: a closure written as a BODY paragraph is invisible to a parser whose status event is a HEADER, so
    # the register over-reports OPEN. The ids are NOT moved out of the open set (that would release freeze
    # obligations and break BUG-467's agreement join); the DIVERGENCE is a qualifier with its own shrink-only
    # ceiling, so the count may only fall and a future body-only resolution is LOUD on the next rail run.
    faults.extend(divergence_ceiling_faults(d, x))
    # WHOLE-REGISTER supersedes lineage: the mint rail is forward-only, so prose entries and supersession links
    # that never retired their target are invisible to it. (a) prose is a defect with a shrink-only ceiling;
    # (b) still-in-force targets are REPORTED, never refused (partial supersession is legitimate).
    prose, still_active = supersedes_lineage(d)
    prose_ceil = prose_ceiling()
    for line in prose:
        print("  note: " + line)
    for line in still_active:
        print("  note: " + line)
    faults.extend(prose_ceiling_faults(prose, prose_ceil))
    for f in faults:
        print("  !! " + f)
    if faults:
        print(f"FAIL gov-sync: {len(faults)} join fault(s) - the faces do not equal their re-derivation (D-2981)")
        return EXIT_DRIFT
    print(f"ok gov-sync: {len(d['faces'])} face(s) equal their re-derivation from the registers "
          f"({x['decisions_total']} decisions / {x['bugs_total']} bugs / {x['tasks_total']} open tasks)")
    return EXIT_OK


def _yaml_quote(value: str) -> str:
    """One-line YAML scalar, SINGLE-quoted with inner quotes DOUBLED (the YAML rule).

    BUG-791 (MEASURED 2026-10-14): this splice used to interpolate the rendered value straight into a
    single-quoted scalar, so a title carrying an apostrophe ("the model's served window") CLOSED the scalar
    early and left agent/session_seed.yaml - the BOOT-LOADED face - unparseable, taking four ladder rails with
    it (YAML parse, referenced files, vector dimensions, version stamps). A value that reaches a face is quoted
    BY RULE, never by hope: the rule is YAML's own (double the inner quote), so the file stays in the style the
    faces are written in, and a value that is not one line is REFUSED rather than silently folded.
    """
    if "\n" in value or "\r" in value:
        raise SystemExit("FAIL-CLOSED (gov-sync): a rendered face value must be ONE line (BUG-791)")
    return "'" + value.replace("'", "''") + "'"


def _scalar_round_trips(value: str) -> bool:
    """True when a value can be spliced into a face and READ BACK unchanged (BUG-791).

    The control must REPORT, never crash: a rule that fails by raising a traceback prints no verdict line, so a
    mutation of it cannot be SEEN through the control that names it (D-2676 iv - a crash is not a control).
    """
    try:
        return bool(yaml.safe_load("status: " + _yaml_quote(value))["status"] == value)
    except (yaml.YAMLError, KeyError, TypeError):
        return False


def _field(text: str, dotted: str) -> str | None:
    """Read a scalar from an indented YAML face (session_seed), never a guess: None when absent."""
    key = dotted.split(".")[-1]
    m = re.search(rf"(?m)^[ \t]*{re.escape(key)}:[ \t]*(.+)$", text)
    if not m:
        return None
    # BUG-791 (the reader half): a scalar is read BY THE YAML RULE, never by stripping quotes. With the writer
    # now doubling an inner apostrophe ('the model''s window'), strip() would hand back the ESCAPED text and the
    # face would read STALE forever - a false staleness, which is the worst kind: it is loud and wrong.
    try:
        value = yaml.safe_load(m.group(1))
    except yaml.YAMLError:
        return None
    return None if value is None else str(value)


FROZEN_TAG = "GOV-FROZEN (T-356)"


def frozen_line(faults: list[str]) -> str:
    """The ONE statement a face carries when the deriver refuses (T-356, BUG-1321 limb (b)).

    A REFUSAL IS CORRECT HERE AND A SILENCE IS NOT. A face must not publish counts its register cannot support
    (C16), so nothing is derived from a faulted register - but the face that keeps printing the LAST supported
    census under a CURRENT date, with nothing on it saying so, is a verdict claiming more than its instrument
    measured (D-3273). MEASURED 2026-11-06: the seed's status line read 1451 decisions / 1158 bugs / 75 live
    tasks while the registers read 1454 / 1163 / 77, and the line carried TODAY'S date.

    The statement carries NO DATE AND NO CENSUS OF ITS OWN: it is a fact about the DERIVER (how many register rows
    it cannot support), so it is deterministic, it changes only when the fault set changes, and it never re-opens
    the clock defect BUG-1327 closed.

    Args:
        faults: the live fault messages the deriver refused on.

    Returns:
        The statement, tagged so it can be found and WITHDRAWN the moment the faults are repaired.
    """
    return (FROZEN_TAG + " - NOT re-derived: the task register carries " + str(len(faults)) + " schema fault(s), "
            "so every count on this face is the LAST census this deriver could support and may be BEHIND the "
            "registers. `python3 scripts/gov_sync.py` prints the fault list; fix those rows, then re-run it.")


def strip_frozen(text: str) -> str:
    """The face with every FROZEN statement REMOVED - the withdrawal half of the rule (a declaration may not
    outlive its subject, BUG-542). Called on EVERY write path, so a repaired register cannot leave a stale
    statement claiming the face is frozen.

    NARROW ON PURPOSE, AND MEASURED RATHER THAN ASSUMED (BUG-1329). The first version dropped every line that
    merely CONTAINED the tag, and the first `--apply` after it deleted a buglog PARAGRAPH that QUOTED the statement
    - leaving its orphaned continuation line behind. A face's prose is exactly where such a quote lives, so a
    substring test is a writer that eats its own log. The statement is a COMMENT LINE and nothing else, so the test
    is on the line's LEADING comment marker: prose that mentions the tag is never touched.
    """
    keep: list[str] = []
    for ln in text.split("\n"):
        s = ln.strip()
        if (s.startswith("<!-- " + FROZEN_TAG) and s.endswith("-->")) or s.startswith("# " + FROZEN_TAG):
            continue
        keep.append(ln)
    return "\n".join(keep)


def freeze_face(text: str, line: str, face: dict[str, Any]) -> str:
    """The face carrying the FROZEN statement FIRST in its live region, replacing any earlier one (T-356).

    Placement is DECLARED, never guessed: inside the derived block when the face has one, because that block is
    the ONE authority for the current state, and as a YAML comment above the derived keys when it does not
    (agent/session_seed.yaml). A face whose insertion point cannot be found FAILS: a frozen face that cannot say
    it is frozen is exactly the defect this closes, so a silent no-op would reproduce it.

    Args:
        text: the face's current bytes, decoded strictly.
        line: the statement from frozen_line().
        face: the face's declaration (its `derived_fields` name the YAML root when there is no block).

    Returns:
        The face with exactly ONE FROZEN statement in it - idempotent, so a second run writes nothing.
    """
    text = strip_frozen(text)
    if IDX_S in text:
        return text.replace(IDX_S, IDX_S + "\n" + "<!-- " + line + " -->", 1)
    key = str((face.get("derived_fields") or [{}])[0].get("key", ""))
    root = key.split(".")[0]
    if root:
        m = re.search(rf"(?m)^{re.escape(root)}:[ \t]*$", text)
        if m:
            return text[:m.start()] + "# " + line + "\n" + text[m.start():]
    raise SystemExit("FAIL-CLOSED (" + str(face.get("path")) + "): no declared insertion point for the FROZEN "
                     "statement - a face that cannot state its own freeze reproduces the defect T-356 closes")


def freeze(d: dict[str, Any], x: dict[str, Any]) -> int:
    """WRITE the refusal onto every face (T-356) and stay FATAL: the counts are NOT touched.

    The last supported census stays exactly as it was and only the STATEMENT changes, so nothing unsupported is
    published and the staleness is readable AT the face instead of only in a fault list every reader has learned
    to skim (BUG-1321). The rc is EXIT_FAIL, because a register that breaks its own schema is still a defect and
    this must never read as a green day.
    """
    line = frozen_line(x["frozen"])
    for face in d["faces"]:
        p = REPO / face["path"]
        before = p.read_text(encoding="utf-8")  # D-2982 (C16): STRICT - the pre-image of a governed write
        text = freeze_face(before, line, face)
        if text != before and str(face.get("path", "")).endswith((".yaml", ".yml")):
            yaml.safe_load(text)                # a writer that cannot read back its own output must not write it
        if text != before:
            _write(p, text)
            print("  froze " + str(face["path"]))
        else:
            print("  frozen (unchanged) " + str(face["path"]))
    print("FAIL gov-sync: " + line)
    return EXIT_FAIL


def check_frozen(d: dict[str, Any], x: dict[str, Any]) -> int:
    """`--check` on a FROZEN run: is the statement actually ON every face? Reports, never writes."""
    line = frozen_line(x["frozen"])
    print("FAIL gov-sync: " + line)
    for face in d["faces"]:
        if line not in (REPO / face["path"]).read_text(encoding="utf-8"):
            print("  !! " + str(face["path"]) + " does not carry the FROZEN statement - run --apply so the face "
                  "STATES it (T-356): a frozen face that does not say so is the defect this closes")
    return EXIT_FAIL


def apply(d: dict, x: dict) -> int:
    block = render_block(d, x)
    for face in d["faces"]:
        p = REPO / face["path"]
        before = p.read_text(encoding="utf-8")  # D-2982 (C16): STRICT - the pre-image of a governed write
        text = strip_frozen(before)   # T-356/BUG-542: a repaired register must NOT leave a stale FROZEN statement
        if face.get("index_block"):
            text, how = _replace_block(text, block)
            if how == "absent":
                text = _insert_block(text, face["path"], block)
        if face.get("history_boundary") and HIS not in text:
            text = text.replace(IDX_E, IDX_E + "\n\n" + HIS, 1)
        # D-2985 (SCOPE): the re-cut owns the LIVE region ABOVE the history marker. A face that declares NO
        # history boundary (session_seed.yaml) has no protected region, so partition(HIS) would treat the WHOLE
        # file as live and re-cut its DATED snapshots (session_status_2026_10_06.summary) to today's count -
        # making historical claims FALSE. MEASURED: that one line had already been bumped 1208 -> 1212 -> 1215
        # -> 1223 by successive --apply runs. Its live census field (session.status) is owned by
        # render_seed_status via derived_fields, so skipping the re-cut here loses nothing and stops the drift.
        n = 0
        if face.get("history_boundary"):
            text, n = _recut_census(text, register_truth(d, x), d, x)
        if face.get("derived_fields"):
            for f in face["derived_fields"]:
                val = x["version"] if f["from"] == "manifest" else render_seed_status(d, x)
                key = f["key"].split(".")[-1]
                # BUG-791: the value is QUOTED BY RULE (an apostrophe in a title used to close the scalar early).
                text = re.sub(rf"(?m)^([ \t]*){re.escape(key)}:.*$",
                              lambda m: f"{m.group(1)}{key}: {_yaml_quote(str(val))}", text, count=1)
        if text != before and str(face.get("path", "")).endswith((".yaml", ".yml")):
            try:                                    # a writer that cannot read back its own output must not write it
                yaml.safe_load(text)
            except yaml.YAMLError as exc:
                raise SystemExit(f"FAIL-CLOSED: {face['path']} would not parse after this write ({exc}) - "
                                 f"refusing to leave a BOOT-LOADED face unloadable (BUG-791)")
        if text != before:
            route = _write(p, text)
            print(f"  wrote {face['path']} ({route}; census lines re-cut: {n})")
        else:
            print(f"  unchanged {face['path']}")
    return check(d, x)


def _insert_block(text: str, rel: str, block: str) -> str:
    """Insert the block after the face's own live-index heading (declared, not guessed)."""
    anchors = {
        "MASTER-TASK-REGISTER.md": r"(?m)^## 🔴 MUST — open[^\n]*$",
        "DECISION-LOG.md": r"(?m)^## 🔴 CURRENT OPEN / PENDING INDEX[^\n]*$",
        "governance/buglog.md": r"(?m)^---$",
    }
    pat = anchors.get(rel)
    if not pat:
        raise SystemExit(f"FAIL-CLOSED: no declared insertion anchor for {rel} (D-2981)")
    m = re.search(pat, text)
    if not m:
        raise SystemExit(f"FAIL-CLOSED: {rel} has no match for its declared anchor - refusing to guess where a block goes")
    return text[:m.end()] + "\n\n" + block + "\n" + text[m.end():]


def _refuses_date(tasks: dict) -> bool:
    """True when face_date REFUSES a register that carries no date - the control for BUG-1327's fallback ban."""
    try:
        face_date(tasks)
    except SystemExit:
        return True
    return False


def selftest() -> int:
    """Known-answer controls: a STALE block must be SEEN to fail (BUG-492)."""
    d = {"registers": {}, "faces": [], "open_decision_states": ["open"], "severity_tokens": ["CRITICAL", "HIGH", "MED", "LOW"],
         "task_priorities": ["MUST", "SHOULD", "WORTH"], "face_list_limit": 12, "severity_grandfathered": 0,
         "task_states": ["open", "rule", "done", "superseded"], "task_movers": ["owner", "pipeline"],
         "owner_gate_token": "owner", "face_owner_lane_label": "OWNER LANE",
         "face_pipeline_lane_label": "PIPELINE LANE",
         "face_pipeline_lane_note": "what the agent will do next (fixture)",
         "face_list_truncation_note": "the face is a VIEW: {shown} of {total} row(s) (fixture)",
         "decision_in_effect_states": ["active", "ratified"],
         "decision_closed_states": ["resolved", "superseded", "archived", "rejected"],
         "decision_void_states": ["stale", "revoked", "abandoned"]}
    x = {"decisions_total": 7, "states": {"open": 2, "active": 3, "resolved": 2}, "need_action": 2, "stamp": "deadbeefdeadbeef",
         #: 3 open + 2 closed + 1 held == 6, and `bugs_total` is 6 WITH it: the first draft kept the total at 5 and
         #: asserted the line "5 bugs (3 open / 2 closed / 1 held;", which is the one census the arithmetic this
         #: control exists to protect can never produce (BUG-1283).
         "date": "2026-01-02", "bugs_total": 6, "bugs_open": 3, "bugs_closed": 2, "bugs_held": 1, "sev": {"CRITICAL": 1, "HIGH": 1, "MED": 0, "LOW": 0},
         "unlabelled": 1, "open_bugs": [{"id": "BUG-001", "title": "(LOW - OPEN) x"}, {"id": "BUG-003", "title": "(CRITICAL - OPEN) y"}],
         "tasks": [{"id": "T-1", "priority": "MUST", "state": "open", "mover": "pipeline", "title": "t", "evidence": "e"}],
         "rules": [{"id": "R-1", "priority": "MUST", "state": "rule", "mover": "pipeline", "title": "the faces are derived"}],
         "all_tasks": [], "pri": {"MUST": 1, "SHOULD": 0, "WORTH": 0},
         "owner_moved": [{"id": "T-2", "priority": "MUST", "state": "open", "mover": "owner", "title": "sign",
                          "gate": "the owner word", "evidence": "e (2026-01-02)"}],
         "pipeline_moved": [{"id": "T-1", "priority": "MUST", "state": "open", "mover": "pipeline", "title": "t",
                             "evidence": "e (2026-01-02)"}],
         "tasks_total": 2, "version": "v9.9", "open_states": ["open"]}
    ok = 0
    truth = register_truth(d, x)
    assert re.search(r"\b6 bugs \(3 open / 2 closed / 1 held;", truth), "register_truth must satisfy the faces rail regex"
    ok += 1
    blk = render_block(d, x, decs=[{"id": "D-1", "state": "open", "category": "X", "title": "t"}])
    assert IDX_S in blk and IDX_E in blk and "deadbeefdeadbeef" in blk, "block must carry the census stamp"
    ok += 1
    # D-2987: a DECLARED sign must be RENDERED beside its state, on every surface. The map is injected here
    # (ASCII signs) so the known answer is readable and cannot be satisfied by a hard-coded emoji in the
    # renderer - a literal there would pass only by accident of the real map.
    d2 = {**d, "state_glyphs": {"open": "X", "active": "Y", "resolved": "Z", "superseded": "S",
                                "archived": "A", "rejected": "R", "CRITICAL": "C", "HIGH": "H",
                                "MED": "M", "LOW": "L", "rule": "P", "MUST": "!", "SHOULD": "?",
                                "WORTH": "~", "proposed": "p", "draft": "d", "deferred": "f",
                                "planned": "n", "done": "D"}}
    blk2 = render_block(d2, x, decs=[{"id": "D-1", "state": "open", "category": "X", "title": "t"}])
    assert "X open 2" in blk2 and "Y active 3" in blk2, "a DECLARED sign must render beside its state (D-2987)"
    assert "in effect: Y active 3" in blk2, "every DECLARED bucket must be printed (D-2987/BUG-765)"
    assert "! MUST" in blk2, "the OWNER LANE must carry the tier sign, not a bare word (D-2987)"
    assert "P R-1" in blk2, "a STANDING RULE must carry its never-closes sign (D-2987)"
    ok += 1
    seed2 = render_seed_status(d2, x)
    assert "! T-2" in seed2, "the BOOT face must carry the tier sign on every id it names (D-2987)"
    ok += 1
    face = "## 🔴 MUST — open (x)\n\n" + blk + "\n\ntail line\n"
    out, how = _replace_block(face, blk)
    assert how == "replaced" and out == face, "replacing a block with itself must be a no-op (idempotence)"
    ok += 1
    stale, _ = _replace_block(face, blk.replace("deadbeefdeadbeef", "0000000000000000"))
    assert stale != face, "a STALE block must differ from its re-derivation"
    ok += 1
    recut, n = _recut_census("x 99 decisions (census stamp 0000000000000000, 1999-01-01) · 42 bugs (1 open / 41 closed; y", truth, d, x)
    assert n >= 2 and "deadbeefdeadbeef" in recut and "6 bugs (3 open / 2 closed / 1 held;" in recut, "census re-cut must own both shapes"
    ok += 1
    # D-2985: the re-cut has a SCOPE - history is never rewritten, not even by the writer that owns the faces.
    scoped, n3 = _recut_census("live 99 decisions (census stamp 27, 1999-01-01)\n" + HIS +
                               "\nSNAPSHOT: 99 decisions (census stamp 27, 1999-01-01)", truth, d, x)
    bare, n2 = _recut_census("Register truth: 99 decisions · 42 bugs (1 open / 41 closed; y", truth, d, x)
    assert n2 >= 2 and "7 decisions ·" in bare, "the STAMP-LESS restatement must be owned too (the MTR pre-D-2981 shape)"
    ok += 1
    assert _insert_block("## 🔴 MUST — open (x)\nbody\n", "MASTER-TASK-REGISTER.md", blk).count(IDX_S) == 1, "insert anchor"
    ok += 1
    assert _extract_block(face) == blk, "extract must return the block BYTES (the check compares these, not a rewrite)"
    assert _extract_block(face.replace("deadbeefdeadbeef", "0000000000000000")) != blk, "a modified block must compare UNEQUAL"
    ok += 2
    # D-2985: the task register's OWN schema, as NAMED known answers in BOTH directions - a rule whose control
    # has never been seen to fail is not a control (BUG-492), and a mutation must RED the control that NAMES
    # the rule rather than only move a counter (D-2676 iv).
    # BUG-791: a rendered value reaches the boot face through a SINGLE-QUOTED scalar.
    # NOTE: render_seed_status reads x['owner_moved'] - injecting the quirk into the wrong argument is how a
    # control stays green while mutated (the BUG-787 shape), and the mutation gate caught exactly that here.
    quirky = render_seed_status(d2, {**x, "owner_moved": [{"id": "T-1", "priority": "MUST", "state": "open",
                                                           "mover": "owner",
                                                           "title": "the model's served window",
                                                           "gate": "the owner word",
                                                           "evidence": "e (2026-01-02)"}],
                                    "pipeline_moved": []})
    base = {"priority": "MUST", "evidence": "e (2026-01-02)", "gate": "none"}
    #: D-3359: the ONE shape the three live pins exempt (a pipeline-moved row whose gate names the owner), built
    #: from the same base so the exemption controls differ from the negative control by the PIN ALONE.
    gate_row = {**base, "id": "T-1", "state": "open", "mover": "pipeline", "title": "t", "gate": "the owner word"}
    one_lane = lambda n: [{"id": "T-%d" % i, "priority": "MUST", "state": "open", "mover": "pipeline",
                           "title": "t", "evidence": "e (2026-01-02)"} for i in range(n)]
    # BUG-481 / R5 FINDING-4: the ceiling's own controls are computed here so each stays two-sided and readable.
    div_over = divergence_ceiling_faults(
        {**d, "bug_divergence_grandfathered": 0},
        {**x, "bugs_divergent": 1,
         "divergent": [{"id": "BUG-777", "line": 1, "statement": "RESOLVED 2026-01-01:"}]})
    div_desync = divergence_ceiling_faults({**d, "bug_divergence_grandfathered": 0},
                                           {**x, "bugs_divergent": 2, "divergent": []})
    div_within = divergence_ceiling_faults(
        {**d, "bug_divergence_grandfathered": 1},
        {**x, "bugs_divergent": 1, "divergent": [{"id": "BUG-777", "line": 1, "statement": "x"}]})
    #: T-356 fixtures: the statement, a block face, a derived-fields face, and the refusal direction.
    _LINE = frozen_line(["a fault", "another fault"])
    _BLK = IDX_S + "\nbody\n" + IDX_E
    _BLKFACE = {"path": "X.md", "index_block": True}
    _SEEDFACE = {"path": "S.yaml", "derived_fields": [{"key": "session.status"}]}
    _PROSE = ("a face states `" + FROZEN_TAG + " - NOT re-derived: the task register carries N schema fault(s)` "
              "in its live region, and this sentence is PROSE, not the statement itself")

    def _refuses_freeze() -> bool:
        """True when a face with NO declared insertion point is REFUSED rather than silently left unfrozen."""
        try:
            freeze_face("nothing here\n", _LINE, {"path": "N.md"})
        except SystemExit:
            return True
        return False

    rows = [
        ("no key in this fixture is absent from the live config - a second home for a RENAMED fact would"
         " drift here in silence (a key the fixture LACKS is caught by the renderer call below, which raises)",
         set(d) - set(cfg()) == set()),
        ("a conforming task register makes no fault",
         task_faults([{**base, "id": "T-1", "state": "open", "mover": "pipeline", "title": "t"},
                      {**base, "id": "T-2", "state": "open", "mover": "owner", "title": "sign", "gate": "the owner word"},
                      {**base, "id": "R-1", "state": "rule", "mover": "pipeline", "title": "r"}], d) == []),
        ("a task whose priority is outside the declared vocabulary must fire (T-197's CRITICAL is a bug-severity token)",
         any("off-vocab value" in f for f in task_faults([{**base, "id": "T-1", "priority": "CRITICAL",
                                                          "state": "open", "mover": "pipeline", "title": "t"}], d))),
        ("a task whose priority IS in the vocabulary stays quiet",
         not any("off-vocab value" in f for f in task_faults([{**base, "id": "T-1", "priority": "MUST",
                                                              "state": "open", "mover": "pipeline", "title": "t"}], d))),
        ("a standing RULE registered as an open task must fire",
         any("STANDING RULE" in f for f in task_faults([{**base, "id": "R-1", "state": "open", "mover": "pipeline", "title": "r"}], d))),
        ("an entry that does not say WHO must move it must fire",
         any("WHO must act" in f for f in task_faults([{**base, "id": "T-1", "state": "open", "title": "t"}], d))),
        ("mover: owner with gate 'none' must fire",
         any("mover: owner but gate is 'none'" in f for f in task_faults([{**base, "id": "T-1", "state": "open", "mover": "owner", "title": "t"}], d))),
        ("a pipeline-moved task whose gate names the owner must fire",
         any("the two fields disagree" in f for f in task_faults([{**base, "id": "T-1", "state": "open", "mover": "pipeline", "title": "t", "gate": "the owner word"}], d))),
        ("a pipeline-moved task that merely NAMES an exit-code constant must NOT fire (BUG-1026)",
         not any("the two fields disagree" in f for f in task_faults([{**base, "id": "T-1", "state": "open", "mover": "pipeline", "title": "t", "gate": "an EXIT-CODE VOCABULARY (RC_FAULT, RC_OWNER_OWED) stays in code"}], d))),
        ("a title that restates a measured count must fire",
         any("ONE home" in f for f in task_faults([{**base, "id": "T-1", "state": "open", "mover": "pipeline", "title": "108 of 185 open bugs"}], d))),
        ("an evidence line carrying a count with no date must fire",
         any("MOMENT OF MINT" in f for f in task_faults([{**base, "id": "T-1", "state": "open", "mover": "pipeline", "title": "t", "evidence": "185 open"}], d))),
        # BUG-1318, both directions, because the rule now reads TWO fields and a one-directional control cannot
        # tell "reads both" from "reads neither": `--close` writes the dated measurement to `closure_evidence`, so a
        # check that reads only `evidence` flagged the register's OWN convention.
        ("a CLOSED row whose dated measurement lives in closure_evidence must NOT fire",
         not any("MOMENT OF MINT" in f for f in task_faults(
             [{**base, "id": "T-1", "state": "done", "mover": "pipeline", "title": "t",
               "evidence": "180 open", "closure_evidence": "MEASURED 2026-11-06: 180 open"}], d))),
        ("a CLOSED row whose closure_evidence carries an UNDATED count MUST fire",
         any("MOMENT OF MINT" in f for f in task_faults(
             [{**base, "id": "T-1", "state": "done", "mover": "pipeline", "title": "t",
               "evidence": "no digits here", "closure_evidence": "180 open"}], d))),
        # ── THE DECLARED EXEMPTIONS (D-3359, BUG-1321 limb (a)) - five controls, because a mechanism whose whole
        # purpose is to stop a red from blocking a face is the last place a silent fault may live.
        ("a DECLARED pin suppresses exactly its own (row, code) and is REPORTED as declared debt",
         (lambda live, honored, pins: live == [] and len(honored) == 1 and pins == [])(
             *task_hygiene([gate_row], {**d, "task_hygiene_grandfathered": {"T-1": ["owner_gate_disagrees"]}}))),
        ("NEGATIVE: with NO pin the same fault is live - the mechanism cannot pass by never being reachable",
         task_hygiene([gate_row], d)[0] != [] and task_hygiene([gate_row], d)[1] == []),
        ("a pin whose fault is REPAIRED is FATAL (shrink-only: an outlived pin can hide a different fault)",
         task_hygiene([{**base, "id": "T-1", "state": "open", "mover": "pipeline", "title": "t"}],
                      {**d, "task_hygiene_grandfathered": {"T-1": ["owner_gate_disagrees"]}})[2] != []),
        ("a pin naming an UNDECLARED code is FATAL (an inert exemption reads as an exemption - D-3034)",
         task_hygiene([gate_row], {**d, "task_hygiene_grandfathered": {"T-1": ["no_such_code"]}})[2] != []),
        ("a pin naming an ABSENT row is FATAL (a pin with no subject is stale)",
         task_hygiene([gate_row], {**d, "task_hygiene_grandfathered": {"T-9": ["owner_gate_disagrees"]}})[2] != []),
        ("the BIRTH gate's view is UNEXEMPTED: task_faults still reports a pinned fault, so no NEW row can ride one",
         task_faults([gate_row], {**d, "task_hygiene_grandfathered": {"T-1": ["owner_gate_disagrees"]}}) != []),
        ("the derived block LEADS with the OWNER LANE (before the pipeline lane)",
         render_block(d, x, decs=[]).index("OWNER LANE") < render_block(d, x, decs=[]).index("PIPELINE LANE")),
        ("a lane longer than face_list_limit MUST name the rows it did not print (BUG-842/T-142)",
         "12 of 20" in render_block(d, {**x, "pipeline_moved": one_lane(20)}, decs=[])
         and "20" in render_block(d, {**x, "pipeline_moved": one_lane(20)}, decs=[])),
        ("a lane that FITS carries NO truncation note",
         "row(s) shown" not in render_block(d, {**x, "pipeline_moved": one_lane(3)}, decs=[])),
        #: BUG-1612, control 1. The BUG lane had no truncation note at all, so with 13 CRITICAL open it printed
        #: 12 and said nothing - and the row it dropped was BUG-677. A view that does not SAY it is one is the
        #: exact defect BUG-842/T-142 repaired for the PIPELINE LANE and never applied here.
        ("the BUG lane NAMES the rows it did not print, so a 13th CRITICAL cannot vanish silently (BUG-1612)",
         #: both lanes are given 20 rows, so the note must appear TWICE: once for the pipeline lane and once for
         #: the bug lane. Counting occurrences is what makes the control fail if the bug-lane call is deleted -
         #: asserting merely that SOME note exists would stay green on the pipeline lane's own note.
         render_block(d, {**x, "pipeline_moved": one_lane(20),
                          "open_bugs": [{"id": f"BUG-9{i:02d}", "title": "(CRITICAL, OPEN)"} for i in range(20)]},
                      decs=[]).count("12 of 20") == 2),
        #: BUG-1612, control 2. The decision lane claimed "newest first" while sorting by ID STRING, and the id
        #: space has two spellings - so every legacy `D299` outranked every canonical `D-3172` in ASCII and the
        #: face was frozen on the oldest era. The control gives the fixture the LEGACY id NEWER in file order and
        #: asserts the face prints it first: a fix that went back to parsing ids would fail this immediately.
        ("the decision lane is NEWEST FIRST by REGISTER ORDER, immune to the two id spellings (BUG-1612)",
         render_block(d, x, decs=[{"id": "D-3174", "state": "OPEN", "category": "C", "title": "newest"},
                                  {"id": "D299", "state": "PROPOSED", "category": "C", "title": "oldest"}]
                      ).index("D-3174") < render_block(
             d, x, decs=[{"id": "D-3174", "state": "OPEN", "category": "C", "title": "newest"},
                         {"id": "D299", "state": "PROPOSED", "category": "C", "title": "oldest"}]).index("D299")),
        ("the pipeline lane declares the ORDER the renderer sorts by, not a strategic order it cannot support",
         d["face_pipeline_lane_note"] in render_block(d, x, decs=[])
         and "strategic" not in render_block(d, x, decs=[]).lower()),
        ("a rendered value with an apostrophe is quoted so the BOOT face stays parseable (BUG-791)",
         _scalar_round_trips(quirky)),
        ("a standing RULE is NOT counted as open work", "standing rule(s) never close" in register_truth(d, x)),
        ("the census re-cut owns the LIVE region and leaves the history region BYTE-IDENTICAL",
         n3 >= 1 and "7 decisions (census stamp deadbeefdeadbeef, 2026-01-02)" in scoped
         and "SNAPSHOT: 99 decisions (census stamp 27, 1999-01-01)" in scoped),
        # BUG-481: the divergence ceiling is a CONTROL only if it is seen to fire. Two-sided: at the ceiling it
        # is silent, and ONE id over it is a named fault - so the guard cannot pass by being unreachable.
        ("a register WITHIN the divergence ceiling is not a fault", div_within == []),
        ("a body-only closure OVER the ceiling is a NAMED fault (BUG-481)",
         len(div_over) == 1 and "BUG-777" in div_over[0] and "ceiling 0" in div_over[0]),
        ("a census whose count exceeds its own list is a FAULT, not a fault that invents ids (R5 FINDING-4)",
         len(div_desync) == 1 and "cannot name what the register did not record" in div_desync[0]),
        # WHOLE-REGISTER supersedes lineage: two-sided - a prose entry MUST fire, a resolved-id edge MUST NOT,
        # and a link to a still-in-force target MUST be reported (never refused).
        ("a `supersedes` entry that resolves to no record (prose) must fire",
         any("D-9001" in p and "silence" in p for p in _supersedes_lineage(
             [{"id": "D-9001", "state": "ACTIVE", "supersedes": "prose, not an id"},
              {"id": "D-9002", "state": "ACTIVE"}], {"ACTIVE", "RATIFIED"})[0])),
        ("a `supersedes` entry that RESOLVES to a retired record must NOT fire as prose",
         _supersedes_lineage(
             [{"id": "D-9001", "state": "ACTIVE", "supersedes": "D-9002"},
              {"id": "D-9002", "state": "SUPERSEDED"}], {"ACTIVE", "RATIFIED"})[0] == []),
        ("the SAME link is QUIET once the record declares it in `supersedes_note` - a DECLARED partial is not a "
         "forgotten retirement (D-3289)",
         _supersedes_lineage(
             [{"id": "D-9001", "state": "ACTIVE", "supersedes": "D-9002",
               "supersedes_note": "BOUNDED: retires one clause of it"},
              {"id": "D-9002", "state": "ACTIVE"}], {"ACTIVE", "RATIFIED"})[1] == []),
        ("a `supersedes` link to a still-in-force target must be REPORTED (partial supersession is legitimate)",
         any("D-9002" in s and "still ACTIVE" in s for s in _supersedes_lineage(
             [{"id": "D-9001", "state": "ACTIVE", "supersedes": "D-9002"},
              {"id": "D-9002", "state": "ACTIVE"}], {"ACTIVE", "RATIFIED"})[1])),
        # BUG-1191: the prose CEILING had no known-answer control of its own - the five grandfathered entries meant
        # the comparison that gives this rail its teeth could not fire on the live register, so it had never been
        # seen to refuse. Two-sided: at the ceiling it is silent, one entry over it is a NAMED fault that names the
        # honest home for the value.
        ("a register AT the derived prose ceiling is not a fault (BUG-1191)",
         prose_ceiling_faults(["D-9001 names no record", "D-9002 names no record"], 2) == []),
        ("a prose `supersedes` entry OVER the derived ceiling is a NAMED fault that names its honest home",
         len(prose_ceiling_faults(["D-9001 names no record"], 0)) == 1
         and "supersedes_note" in prose_ceiling_faults(["D-9001 names no record"], 0)[0]),
        ("the prose ceiling is DERIVED from the declared pin and the retired duplicate key has NOT come back "
         "(one fact, one home - D-3034/BUG-1191)",
         prose_ceiling() == len((yaml.safe_load(POLICY_PATH.read_text(encoding="utf-8")) or {})
                                .get("graph", {}).get("pinned_prose_supersedes") or [])
         and "supersedes_prose_grandfathered" not in d),
        ("the dash spelling resolves ONE token (D2085 == D-2085, C21)",
         _supersedes_lineage(
             [{"id": "D2085", "state": "SUPERSEDED"}, {"id": "D-2104", "state": "ACTIVE", "supersedes": "D2085"}],
             {"ACTIVE", "RATIFIED"}) == ([], [])),
        #: BUG-1327's controls, in BOTH directions. The defect was measured, not imagined: at 2026-11-07 00:03 the
        #: registers were byte-identical (census stamp 025e3cf7af891a25 on both sides of midnight) and the four
        #: faces still read STALE, because the date in the derived block came from the CLOCK. The first control is
        #: the fix; the second is the direction that matters more - a register with no date must REFUSE, because
        #: the one thing this rule must never do is fall back to the clock it exists to retire.
        ("a face's date is READ FROM THE REGISTER, never the clock (BUG-1327)",
         face_date({"updated": "2026-01-02"}) == "2026-01-02"),
        ("a register carrying no `updated` REFUSES rather than taking the clock's date (C16, BUG-1327)",
         _refuses_date({})),
        ("the reproducibility pin OVERRIDES the register's own date (a replay is a declared fact, not a clock read)",
         face_date({"updated": "2026-01-02"}, "2026-03-04") == "2026-03-04"
         and face_date({}, "2026-03-04") == "2026-03-04"),
        #: T-356/BUG-1321 limb (b): A FROZEN FACE MUST SAY IT IS FROZEN. The controls below drive the pure
        #: functions, so the statement's SHAPE, its IDEMPOTENCE, its REPLACEMENT and its WITHDRAWAL are all seen
        #: on every run - and the last one asserts the failure direction: a face with nowhere to put the
        #: statement REFUSES rather than quietly staying silent about its own freeze.
        ("the FROZEN statement states HOW MANY register faults froze the face, and promises nothing else (T-356)",
         FROZEN_TAG in frozen_line(["a", "b"]) and "2 schema fault(s)" in frozen_line(["a", "b"])
         and "BEHIND" in frozen_line(["a", "b"])),
        ("the FROZEN statement is DETERMINISTIC - a fact about the deriver, never about the clock (BUG-1327)",
         frozen_line(["a"]) == frozen_line(["a"]) and frozen_line([]) == frozen_line([])),
        ("freezing a block face is IDEMPOTENT: a second run writes the same bytes (C6)",
         freeze_face(_BLK, _LINE, _BLKFACE) == freeze_face(freeze_face(_BLK, _LINE, _BLKFACE), _LINE, _BLKFACE)),
        ("a NEW freeze REPLACES the old statement instead of accumulating a second one",
         freeze_face(freeze_face(_BLK, _LINE, _BLKFACE), frozen_line(["one"]), _BLKFACE).count(FROZEN_TAG) == 1),
        ("the statement is WITHDRAWN by every write path, so a repaired register cannot leave a stale freeze "
         "(BUG-542: a declaration may not outlive its subject)",
         FROZEN_TAG not in strip_frozen(freeze_face(_BLK, _LINE, _BLKFACE))),
        ("...and PROSE that quotes the statement SURVIVES the withdrawal (BUG-1329: the first version dropped "
         "every line CONTAINING the tag and ate the buglog paragraph that quoted it)",
         strip_frozen(_PROSE) == _PROSE and strip_frozen("x " + _LINE) == "x " + _LINE),
        ("...while the COMMENT form the writer inserts is withdrawn in BOTH face shapes (markdown and yaml)",
         FROZEN_TAG not in strip_frozen(freeze_face(_BLK, _LINE, _BLKFACE))
         and FROZEN_TAG not in strip_frozen(freeze_face("session:\n  status: x\n", _LINE, _SEEDFACE))),
        ("a face with NO block states it as a comment above its derived root (agent/session_seed.yaml)",
         freeze_face("session:\n  status: x\n", _LINE, _SEEDFACE).startswith("# " + FROZEN_TAG)),
        ("a face with NOWHERE to state it REFUSES - a frozen face that cannot say so is the defect itself (T-356)",
         _refuses_freeze()),
        #: BUG-1360: the census declares the registry digest it read, and the guard is SEEN to compare it.
        ("the decision census guard PASSES when the declared digest equals the registry's (BUG-1360)",
         census_digest_fault({"source_sha256": hashlib.sha256(b"reg").hexdigest()}, b"reg") is None),
        ("...and REFUSES a census computed from a DIFFERENT registry, naming both digests (BUG-1360)",
         (lambda f: f is not None and "STALE" in f and "recompute_decision_summary" in f)(
             census_digest_fault({"source_sha256": hashlib.sha256(b"other").hexdigest()}, b"reg"))),
        ("...and REFUSES a census that declares no digest at all, because it cannot be verified (C16)",
         (lambda f: f is not None and "no source_sha256" in f)(census_digest_fault({}, b"reg"))),
    ]
    for name, okk in rows:
        print(("  ok  " if okk else "  !!  ") + name)
    ok += len(rows)
    failed = [name for name, okk in rows if not okk]
    if failed:
        print("FAIL gov-sync --selftest: " + str(len(failed)) + " known answer(s) did not fire")
        return EXIT_DRIFT
    print(f"ok gov-sync --selftest: {ok} known answers (a stale block is DETECTED, not trusted)")
    return EXIT_OK


def census_digest_fault(census: dict, registry_bytes: bytes) -> str | None:
    """BUG-1360: the decision census DECLARES the registry it was computed from and nothing compared them.

    `config/decisions_summary.json` carries `source_sha256`, written by scripts/recompute_decision_summary.py —
    and MEASURED 2026-11-09, no reader in the tree compared it to the registry. So a MINT followed by a sync
    published the PREVIOUS census's counts (1,497 rows under a CURRENT date) while `config/decisions.yaml` held
    1,498, and gov_sync still printed `ok ... 4 face(s) equal their re-derivation from the registers`. That is
    BUG-945's shape one register over: BUG-945 already refuses a sync cut from a STALE bug register, and a guard
    that protects one register and not its sibling is a guard with a blind spot — which is exactly where the
    drift lives. The declaration is the control: the census says which registry it read, so a reader can check it.

    FAIL CLOSED (C16): a census that declares NO digest cannot be verified at all, so it is refused rather than
    trusted. Both faults name the two digests, because "stale" without them is a claim with no instrument.
    """
    declared = str(census.get("source_sha256") or "")
    actual = hashlib.sha256(registry_bytes).hexdigest()
    if not declared:
        return ("the decision census declares no source_sha256, so it cannot be shown to have read the registry "
                "it sits beside - re-run: python3 scripts/recompute_decision_summary.py (C16, fail closed)")
    if declared != actual:
        return (f"the decision census is STALE (registry digest {actual[:16]}, census computed from "
                f"{declared[:16]}) - re-run: python3 scripts/recompute_decision_summary.py, then re-run gov_sync "
                f"(a sync cut from a stale census is a false green, BUG-945/BUG-1360)")
    return None


def decision_census_freshness_fault(d: dict) -> str | None:
    """Read the two declared homes and hand them to the pure control above."""
    census_path = REPO / str(d["registers"]["decisions"]["census"])
    registry_path = REPO / str(d["registers"]["decisions"]["registry"])
    try:
        census = yaml.safe_load(census_path.read_text(encoding="utf-8")) or {}
        registry_bytes = registry_path.read_bytes()
    except OSError as exc:
        return f"the decision census pair is unreadable ({type(exc).__name__}) - fail closed (C16)"
    return census_digest_fault(census, registry_bytes)


def bug_register_freshness_fault(d: dict) -> str | None:
    """BUG-945: gov_sync reads the bug register (registers.bugs.census) as an INPUT but never verified it
    was fresh, so a 'clean sync' could be cut from a stale register and still print `ok`. This guard runs
    the ONE freshness home (scripts/check_bug_status.py#stale_register_files) BEFORE derive() reads the
    register, and refuses with a named fault when the register does not equal its own re-derivation from
    governance/buglog.md. A false green is worse than no green (BUG-798, one level up)."""
    census = REPO / str(d["registers"]["bugs"]["census"])
    md = census.with_suffix(".md")
    stale = stale_register_files(census, md)
    if stale is None:
        return "the bug register could not be re-derived (the generator failed) - fail closed (C16)"
    if stale:
        rel = [str(p.relative_to(REPO)) for p in stale]
        return (f"the bug register is STALE {rel} - re-run: python3 scripts/bug_status.py, "
                f"then re-run gov_sync (a sync cut from a stale register is a false green)")
    return None


def main(argv: list[str]) -> int:
    if "--selftest" in argv:
        return selftest()
    d = cfg()
    fault = bug_register_freshness_fault(d)
    if fault:
        print("  !! " + fault)
        print("FAIL gov-sync: register-freshness guard refused the sync (BUG-945)")
        return EXIT_FAIL
    fault = decision_census_freshness_fault(d)
    if fault:
        print("  !! " + fault)
        print("FAIL gov-sync: decision-census guard refused the sync (BUG-1360)")
        return EXIT_FAIL
    x = derive(d)
    if x.get("frozen"):
        if "--apply" in argv:
            return freeze(d, x)
        return check_frozen(d, x)
    if "--apply" in argv:
        return apply(d, x)
    return check(d, x)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
