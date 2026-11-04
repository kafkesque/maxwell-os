#!/usr/bin/env python3
"""check_seat_receipts.py - A SEAT CITES A CELL, NOT A NUMBER (T-313 increment 1; BUG-1245, D-3305).

WHY (the class, not the instance). Ladder §10 MEASURED that the triple `0.9167 / +0.4167 / 0.0000` quoted by
the R5 review seat and the plan seat had exactly ONE receipt row - and that row carried no `cfg_fp`, no
instrument fingerprint and no rate unit, while the sibling cells two days later carried all three. A seat that
cites a number whose cell cannot be RESOLVED is D-3034 applied to a citation: the declaration is real, its
referent is not. The same model on the identified instrument reads 0.8750 / 0.0833, and for the unstamped cell
nobody can say whether that one-item gap is the model or the grader.

WHAT THIS DOOR DOES. It reads the declared `class -> suite -> seat -> receipt` table
(config/seat_receipts.yaml), resolves each seat's cell by the cell's OWN recorded identity, and refuses a
citation whose cell (a) does not resolve to exactly one row, (b) carries no identity, or (c) disagrees with
what the seat says. It does not re-run a model, does not decide which model holds a seat, and does not move a
floor.

THE THREE QUESTIONS, KEPT SEPARATE (they are different failures and pooling them hides one):
  1. IDENTITY - which instrument produced the cell? `cfg_fp` + `instrument_sha256_16` (BUG-1112, BUG-1123).
  2. UNIT     - what population was each rate divided by? `rate_unit` (BUG-1194/D-3295). A ZERO rate is
                unit-invariant, so only a non-zero rate needs the unit to be identified.
  3. AGREEMENT- does the number the seat SAYS equal the number the cell HOLDS?

THE STAMP, AND WHY IT IS NOT A BACK-FILL (D-3273). A historical cell's fingerprint does not exist anywhere on
disk, so writing one would be inventing exactly the evidence this door exists to demand. `--stamp` therefore
records the ABSENCE as a state - with the vintage boundary MEASURED from the receipt's own append order - and
routes a reader to the successor cell that IS identifiable. The stamp lives in its own ledger because a bench
row is a MEASUREMENT and a stamp is not.

Exit: 0 ALLOW | 1 REFUSE | 2 UNKNOWN (the declaration or a receipt is unreadable - CANNOT MEASURE).
Usage: python3 scripts/check_seat_receipts.py [--check] [--stamp] [--resolve] [--selftest]
"""
from __future__ import annotations

import argparse
import json
import pathlib
import re
import sys
from collections.abc import Iterable
from datetime import UTC, datetime
from typing import Any

import yaml

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))  # so `scripts.lib.*` resolves however this door is invoked (not cwd-dependent)
DECLARATION = ROOT / "config" / "seat_receipts.yaml"
WRITER = "scripts/check_seat_receipts.py"

ALLOW, REFUSE, UNKNOWN = 0, 1, 2


# ── pure readers: every one of these is exercised by --selftest with a known answer ────────────────────────
def load_declaration(path: pathlib.Path = DECLARATION) -> dict[str, Any]:
    """The declaration, or a refusal that NAMES the file it could not read (C16: log AND refuse)."""
    if not path.is_file():
        raise FileNotFoundError(f"{WRITER}: the seat receipt declaration is ABSENT at {path} - a seat with no "
                                f"mapping is a citation with no cell (D-3034)")
    loaded = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(loaded, dict) or not loaded.get("seats"):
        raise ValueError(f"{WRITER}: {path} declares no `seats` - an empty mapping passes every citation")
    return loaded


def read_jsonl(path: pathlib.Path) -> list[dict[str, Any]]:
    """Every row of an append-only JSONL receipt, in file order (= append order = time order, see below).

    A BAD LINE IS A FINDING, NOT A SKIP: silently dropping an undecodable row would shorten the population a
    rate was divided by, which is the BUG-1234 shape one layer down. Raises with the line number.
    """
    rows: list[dict[str, Any]] = []
    if not path.is_file():
        raise FileNotFoundError(f"{WRITER}: receipt ABSENT at {path}")
    for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            parsed = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ValueError(f"{WRITER}: {path}:{n} is not JSON ({exc}) - refusing to measure over a "
                             f"population I cannot read") from exc
        if not isinstance(parsed, dict):
            raise ValueError(f"{WRITER}: {path}:{n} is not a JSON object")
        parsed["_pos"] = n
        rows.append(parsed)
    return rows


def placeholder_present(value: Any) -> bool:
    """A value that EXISTS but carries no identity: empty, the string 'legacy', 'None', 'null', 'unresolved'.

    The harness itself keys rows written before a lever with the literal `legacy`
    (tools/model_eval_suite.py#_done_keys), so that token must read as ABSENT here too - otherwise the stamp
    would report RESOLVED for a row the harness calls unidentified.
    """
    text = str(value if value is not None else "").strip().lower()
    return text in {"", "none", "null", "legacy", "unidentified", "unknown", "0"}


def vintage_boundary(rows: list[dict[str, Any]], policy: dict[str, Any]) -> tuple[int | None, str | None]:
    """The FIRST row position in this receipt that carries every declared identity key.

    MEASURED, not asserted: the receipts are append-only (write_guard.append_lines) and their `ts` sequence is
    monotonic, so position order IS time order. A cell before this boundary predates the identity schema - that
    is a fact about the file, not an inference about the run.
    """
    keys = list(policy["identity_keys"])
    for row in rows:
        if all(not placeholder_present(row.get(k)) for k in keys):
            return int(row["_pos"]), str(row.get("ts") or "")
    return None, None


def identity_state(row: dict[str, Any], boundary: tuple[int | None, str | None],
                   policy: dict[str, Any]) -> tuple[str, list[str]]:
    """(state, missing_keys) for ONE cell. Never guesses: an absent key yields a NAMED state (D-2957)."""
    keys = list(policy["identity_keys"])
    missing = [k for k in keys if placeholder_present(row.get(k))]
    if not missing:
        return str(policy["resolved_state"]), []
    # The schema arrived in STAGES (instrument fingerprint before cfg_fp), so a cell that carries SOME key is
    # PARTLY identifiable and must not be filed with the cells that carry none - MEASURED 2026-11-04, and the
    # first version of this function got it wrong: it classed 5 half-identified plan rows as ABSENT merely
    # because they predated the LAST key. A state that understates the record is a state that lies.
    if len(missing) < len(keys):
        return str(policy["partial_state"]), missing
    boundary_pos = boundary[0]
    if boundary_pos is None or int(row["_pos"]) < boundary_pos:
        return str(policy["absent_state"]), missing
    # All keys absent on a cell written AFTER the identity schema existed. This should be impossible; if it
    # ever appears it is a FINDING (a writer that dropped the identity), never a silent historical case.
    return str(policy["absent_after_state"]), missing


def resolve_cell(rows: list[dict[str, Any]], select: dict[str, Any],
                 policy: dict[str, Any]) -> tuple[str, dict[str, Any] | None, list[dict[str, Any]]]:
    """The ONE row a selector names, or a named non-answer.

    A selector that matches zero rows is MISSING and a selector that matches two is AMBIGUOUS. Both are
    REFUSALS, not coin flips - and `ts` is part of every declared selector precisely so this cannot match the
    latest row by accident (a floating selector silently re-points a seat when any probing run appends).
    """
    hits = [row for row in rows if all(str(row.get(k)) == str(v) for k, v in select.items())]
    if len(hits) == 1:
        return "RESOLVED", hits[0], hits
    if not hits:
        return str(policy["missing_state"]), None, hits
    return str(policy["ambiguous_state"]), None, hits


def claim_pairs(text: str, policy: dict[str, Any]) -> list[tuple[str, str]]:
    """Every `field=value` claim in a seat's prose, as (receipt_field, raw_value). Order preserved.

    The declaration's own `claim_keys` alias map decides what a bare `acc=` means; an alias the map does not
    carry is NOT silently dropped - it is returned with its own name so the caller can report it as UNMAPPED.
    """
    pattern = re.compile(str(policy["claim_pattern"]))
    aliases = {str(k): str(v) for k, v in (policy["claim_keys"] or {}).items()}
    found: list[tuple[str, str]] = []
    strip_chars = str(policy.get("claim_value_strip") or "")
    for match in pattern.finditer(text or ""):
        name, raw = match.group(1), match.group(2)
        found.append((aliases.get(name, name), str(raw).strip().rstrip(strip_chars)))
    return found


def _as_number(raw: str) -> float | None:
    """A float, or None when the token is not numeric (a fingerprint, a boolean, a vocabulary word)."""
    try:
        return float(raw)
    except (TypeError, ValueError):
        return None


def ambiguous_claim_fields(claims: list[tuple[str, str]]) -> dict[str, set[str]]:
    """Fields the prose names MORE THAN ONCE with different values.

    MEASURED 2026-11-04 on the first run of this door: `config/model_assignments.yaml#harness_roles
    .PLANNER_STRATEGY.basis` reads `n=24` (the gate's items) and, twenty words later, `n=3` (speed samples on
    the same instrument). Both are TRUE and they are different populations; comparing either one against the
    gate cell would be a false RED that names the wrong fault. So the fault is named as what it is - two
    populations under one key - and NO comparison is made. A reader that guessed would be the slop.
    """
    seen: dict[str, set[str]] = {}
    for field, raw in claims:
        seen.setdefault(field, set()).add(str(raw).strip().lower())
    return {field: values for field, values in seen.items() if len(values) > 1}


def claim_agrees(field: str, raw: str, cell: dict[str, Any], policy: dict[str, Any]) -> tuple[bool, str]:
    """Does the seat's claim agree with the cell it points at? (verdict, human-readable detail)."""
    if field not in cell:
        return False, f"the cell carries no `{field}`, so the claim cannot be checked against it"
    have = cell[field]
    if field in set(policy["fingerprint_keys"]) or field == str(policy["unit_key"]):
        same = str(have).strip() == str(raw).strip()
        return same, f"claimed {raw} / cell holds {have}" if not same else f"{raw} (exact)"
    wanted = _as_number(raw)
    if wanted is None:
        same = str(have).strip().lower() == str(raw).strip().lower()
        return same, f"claimed {raw} / cell holds {have}" if not same else f"{raw} (exact)"
    actual = _as_number(str(have))
    if actual is None:
        return False, f"the cell's `{field}` is {have!r}, which is not a number this claim can equal"
    tolerance = float(policy["value_tolerance"])
    ok = abs(actual - wanted) <= tolerance
    return ok, f"claimed {raw} / cell holds {have}" if not ok else f"{raw} (within {tolerance})"


def unit_gap(fields: Iterable[str], claims: list[tuple[str, str]], cell: dict[str, Any],
             policy: dict[str, Any]) -> list[str]:
    """The rate fields whose cited value is NON-ZERO while the cell declares no unit (BUG-1194).

    `unit_required_when: nonzero` is not a loophole, it is arithmetic: 0/24 and 0/12 are the same number, so a
    zero rate is unit-invariant and refusing it would be a false RED that teaches the operator to ignore this
    door. A non-zero rate over an unstated population cannot be compared with anything.
    """
    if not placeholder_present(cell.get(str(policy["unit_key"]))):
        return []
    gaps: list[str] = []
    cited = {name: raw for name, raw in claims}
    for field in fields:
        if field not in set(policy["unit_required_for"]):
            continue
        value = _as_number(str(cited.get(field, "0")))
        if value is not None and abs(value) > 0.0:
            gaps.append(field)
    return gaps


def seat_verdict(seat: dict[str, Any], declaration: dict[str, Any],
                 receipts: dict[str, list[dict[str, Any]]]) -> dict[str, Any]:
    """ONE seat's verdict record. The single place the three questions are combined into ALLOW/REFUSE."""
    policy = declaration["policy"]
    name = str(seat.get("role"))
    out: dict[str, Any] = {"seat": name, "class": seat.get("class"),
                           "evidence": seat.get("evidence"), "faults": [], "claims": []}
    if seat.get("evidence"):
        # A seat with no receipt is DECLARED as such; there is nothing to resolve and nothing to refuse.
        out["state"] = str(seat["evidence"])
        out["note"] = str(seat.get("note") or "")
        return out
    receipt_name = str(seat.get("receipt") or "")
    rows = receipts.get(receipt_name)
    if rows is None:
        out["state"] = "UNREADABLE"
        out["faults"].append(f"receipt {receipt_name!r} is not declared under `receipts:`")
        return out
    boundary = vintage_boundary(rows, policy)
    state, cell, hits = resolve_cell(rows, dict(seat.get("select") or {}), policy)
    out["select"] = dict(seat.get("select") or {})
    out["cell_state"] = state
    if cell is None:
        out["state"] = state
        out["faults"].append(f"the selector {seat.get('select')} resolves to {len(hits)} row(s) in "
                             f"{receipt_name} - a citation that does not name one cell names nothing")
        return out
    ident, missing = identity_state(cell, boundary, policy)
    out["identity_state"] = ident
    out["identity_missing"] = missing
    out["cfg_fp"] = cell.get("cfg_fp")
    out["instrument_sha256_16"] = cell.get("instrument_sha256_16")
    out["unit"] = cell.get(str(policy["unit_key"]))
    out["ts"] = cell.get("ts")
    out["model"] = cell.get("model")
    out["n"] = cell.get("n")
    for key, value in (("accuracy", cell.get("accuracy")), ("margin", cell.get("margin")),
                       ("false_approve", cell.get("false_approve"))):
        out[key] = value
    # A PINNED selector cannot silently re-point (that is the whole point), which means a seat can also go STALE
    # while a fresher IDENTIFIED cell exists for the same model and suite. MEASURED 2026-11-04: the R5 receipt
    # already holds two identified cells two hours apart. This is a NOTE and never a fault - a citation is a pinned
    # act, and refusing it for having a successor would make every seat red the moment the suite runs again.
    newer = [later for later in rows
             if int(later["_pos"]) > int(cell["_pos"])
             and str(later.get("model")) == str(cell.get("model"))
             and not identity_state(later, boundary, policy)[1]]
    if newer:
        out["newer_identified_cell"] = str(newer[-1].get("ts"))
    if ident not in set(policy["citable_identity_states"]):
        out["faults"].append(f"the cited cell's identity is {ident} (missing {', '.join(missing)}) - a seat may "
                             f"not rest its current reading on a cell whose instrument cannot be named (D-3305)")

    # ── the AGREEMENT question: read the seat's own prose, never a second copy of the numbers ───────────────
    # ONE seat can have SEVERAL faces quoting it (the R5 triple appears on the seat row AND on the audit-cadence
    # tier that enforces it). Every declared face is read: a copy that no reader visits is where drift lives.
    sources = [dict(src) for src in (seat.get("claim_sources") or [])]
    claims: list[tuple[str, str]] = []
    out["claim_sources"] = []
    for source in sources:
        text = claim_text(source)
        where = f"{source.get('file')}#{source.get('field')}"
        out["claim_sources"].append(where)
        if text is None:
            out["faults"].append(f"the claim source {where} does not resolve - a seat whose words cannot be "
                                 f"read cannot be checked, and UNCHECKED is not PASS")
            continue
        found = claim_pairs(text, policy)
        out["claims"].extend({"field": field, "claimed": raw, "at": where} for field, raw in found)
        claims.extend(found)
    ambiguous = ambiguous_claim_fields(claims)
    for field, raw in claims:
        if field in ambiguous:
            continue
        ok, detail = claim_agrees(field, raw, cell, policy)
        if not ok:
            out["faults"].append(f"the seat says {field}={raw}, and its cell holds {cell.get(field)!r} - "
                                 f"the number quoted is not the number measured ({detail})")
    for field, values in sorted(ambiguous.items()):
        out["faults"].append(f"the seat names `{field}` more than once with different values "
                             f"({', '.join(sorted(values))}) - one key name, two populations, so neither "
                             f"comparison would be against the right one (BUG-1198); no comparison is made")
    gaps = unit_gap([f for f, _ in claims], claims, cell, policy)
    if gaps:
        out["faults"].append("a non-zero " + "/".join(gaps) + " is cited while the cell declares no "
                             f"`{policy['unit_key']}` - that rate's population is unstated, so it is not "
                             f"comparable with any rate that states one (BUG-1194)")
    out["state"] = "NO_CLAIM" if not claims and not out["faults"] else ("REFUSED" if out["faults"] else "ALLOWED")
    return out


def claim_text(source: dict[str, Any]) -> str | None:
    """The prose a seat's claim lives in, read through the declared locator.

    Two shapes exist in this tree and both are DECLARED, never sniffed: a LIST of entries matched on a field
    (config/escalation_policy.yaml#role_assignment.seats, where `match: {role: ...}` picks the seat) and a
    MAPPING keyed by name (config/model_assignments.yaml#harness_roles, where `key: PLANNER_STRATEGY` picks
    it). MEASURED 2026-11-04: the second shape was the first thing this reader failed to resolve, and an
    unresolvable source is reported as a fault rather than as an empty claim set - UNCHECKED is not PASS.
    """
    if not source:
        return None
    path = ROOT / str(source.get("file"))
    if not path.is_file():
        return None
    try:
        node: Any = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError:
        return None
    for part in str(source.get("list") or "").split("."):
        if isinstance(node, dict):
            node = node.get(part)
        else:
            return None
    if source.get("key") is not None:
        node = node.get(str(source["key"])) if isinstance(node, dict) else None
        value = node.get(str(source.get("field"))) if isinstance(node, dict) else None
        return None if value is None else str(value)
    if not isinstance(node, list):
        return None
    match_on = dict(source.get("match") or {})
    for entry in node:
        if isinstance(entry, dict) and all(str(entry.get(k)) == str(v) for k, v in match_on.items()):
            value = entry.get(str(source.get("field")))
            return None if value is None else str(value)
    return None


def stamp_records(declaration: dict[str, Any], receipts: dict[str, list[dict[str, Any]]],
                  cited: dict[str, set[str]]) -> list[dict[str, Any]]:
    """One stamp per cell of every declared receipt: identity state, missing keys, and the SUCCESSOR cell.

    Every reviewer of this schema (three independent free rungs, 2026-11-04) converged on the same two
    requirements, and both are honoured here: the absence must be a STATE (never a bare null, which a reader
    can mistake for `no data`), and a stamped cell must NAME the identifiable successor so a reader is routed
    rather than merely warned.
    """
    policy = declaration["policy"]
    stamps: list[dict[str, Any]] = []
    for name, rows in receipts.items():
        boundary = vintage_boundary(rows, policy)
        for row in rows:
            state, missing = identity_state(row, boundary, policy)
            successor = next((later for later in rows
                              if int(later["_pos"]) > int(row["_pos"])
                              and not identity_state(later, boundary, policy)[1]
                              and str(later.get("model")) == str(row.get("model"))), None)
            record: dict[str, Any] = {
                "ts_stamped": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
                # MEASURED 2026-11-04: the FIRST stamp run used a state machine that understated PARTIAL, and the
                # ledger could not be corrected because idempotency keyed on (receipt, model, ts) alone - the only
                # remedy was deleting an artifact, which is exactly what an append-only ledger must never invite.
                # The version is part of the identity, so a repaired reader re-OBSERVES instead of being blocked.
                "stamp_version": int(policy["stamp_version"]),
                "receipt": name,
                "cell": {key: row.get(key) for key in
                         ("gate", "suite", "fixture", "model", "ts", "n", "accuracy", "margin",
                          "false_approve", "cfg_fp", "instrument_sha256_16", "rate_unit")},
                "identity_state": state,
                "identity_missing": missing,
                "unit_state": "DECLARED" if not placeholder_present(row.get(str(policy["unit_key"])))
                else "UNDECLARED",
                "vintage_boundary": {"pos": boundary[0], "ts": boundary[1]},
                "cited_by_seat": sorted(cited.get(name, set())) if row.get("ts") in cited.get(name, set())
                else [],
                "successor": None if successor is None else
                {key: successor.get(key) for key in ("model", "ts", "cfg_fp", "instrument_sha256_16",
                                                     "accuracy", "false_approve")},
                "note": ("identifiable: this cell may be cited as current" if state == policy["resolved_state"]
                         else "NOT citable as current: the instrument that produced this cell was never "
                              "recorded; cite the successor instead. Historical only (D-3305)."),
            }
            stamps.append(record)
    return stamps


def cited_by(declaration: dict[str, Any], verdicts: list[dict[str, Any]]) -> dict[str, set[str]]:
    """Which cells a seat actually cites, per receipt, so a stamp can say so (a census, not a guess).

    MEASURED 2026-11-04: the first version took ONE receipt name, so the plan seat's quoted cell was stamped
    `cited_by_seat: []` while a seat was quoting it. A census that misses a citation is worse than no census,
    because it reads as proof that nothing cites the cell.
    """
    out: dict[str, set[str]] = {}
    by_role = {verdict["seat"]: verdict for verdict in verdicts}
    for seat in declaration["seats"]:
        receipt_name = str(seat.get("receipt") or "")
        if not receipt_name:
            continue
        verdict = by_role.get(str(seat.get("role"))) or {}
        if verdict.get("ts"):
            out.setdefault(receipt_name, set()).add(str(verdict["ts"]))
    return out


# ── modes ──────────────────────────────────────────────────────────────────────────────────────────────────
def run_check(declaration: dict[str, Any], receipts: dict[str, list[dict[str, Any]]],
              as_json: bool) -> int:
    """The rail. 0 ALLOW | 1 REFUSE | 2 UNKNOWN."""
    policy = declaration["policy"]
    verdicts = [seat_verdict(seat, declaration, receipts) for seat in declaration["seats"]]
    refused = [v for v in verdicts if v["faults"]]
    if as_json:
        print(json.dumps({"seats": verdicts}, indent=1))
    else:
        for verdict in verdicts:
            mark = "REFUSE" if verdict["faults"] else ("----- " if verdict["state"] == "NO_CLAIM" else "ALLOW ")
            head = f"{mark} {verdict['seat']:30s} {verdict.get('class', ''):32s} {verdict['state']}"
            print(head)
            if verdict.get("model"):
                print(f"        cell  {verdict['model']} n={verdict.get('n')} ts={verdict.get('ts')}")
                print(f"        ident {verdict.get('identity_state')} cfg_fp={verdict.get('cfg_fp')} "
                      f"instr={verdict.get('instrument_sha256_16')} unit={verdict.get('unit')}")
                print(f"        read  acc={verdict.get('accuracy')} margin={verdict.get('margin')} "
                      f"false_approve={verdict.get('false_approve')}")
            for claim in verdict.get("claims") or []:
                print(f"        says  {claim['field']}={claim['claimed']}")
            for fault in verdict["faults"]:
                print(f"        !!    {fault}")
            if verdict.get("newer_identified_cell"):
                print(f"        note  a NEWER identified cell exists at {verdict['newer_identified_cell']} - this "
                      f"citation is pinned and stays valid; re-point it deliberately, never by drifting the selector")
            if verdict["state"] == policy["advisory_states"][0] and verdict.get("claim_sources"):
                print("        note  no `field=value` claim at "
                      + ", ".join(verdict["claim_sources"]) + " - nothing to verify")
    digest = hashlib16(json.dumps([{k: v for k, v in row.items() if k != "note"} for row in verdicts],
                                  sort_keys=True))
    print(f"\nSEATS {len(verdicts)} | refused {len(refused)} | DIGEST {digest}")
    return REFUSE if refused else ALLOW


def run_stamp(declaration: dict[str, Any], receipts: dict[str, list[dict[str, Any]]]) -> int:
    """Append one stamp per cell to the declared ledger, idempotent on (receipt, model, ts)."""
    from scripts.lib.write_guard import append_lines  # the ONE guarded appender; not optional (C6)

    ledger = ROOT / str(declaration["stamp_ledger"])
    verdicts = [seat_verdict(seat, declaration, receipts) for seat in declaration["seats"]]
    stamps = stamp_records(declaration, receipts, cited_by(declaration, verdicts))
    existing: set[tuple[str, str, str]] = set()
    if ledger.is_file():
        for line in ledger.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            cell = row.get("cell") or {}
            existing.add((str(row.get("receipt")), str(cell.get("model")), str(cell.get("ts")),
                          str(row.get("stamp_version"))))
    fresh = [row for row in stamps
             if (str(row["receipt"]), str(row["cell"].get("model")), str(row["cell"].get("ts")),
                 str(row["stamp_version"])) not in existing]
    if not fresh:
        print(f"stamp ledger {ledger.relative_to(ROOT)} already carries all {len(stamps)} cell(s) - nothing to do")
        return ALLOW
    ledger.parent.mkdir(parents=True, exist_ok=True)
    ledger.touch(exist_ok=True)  # append_lines reads a pre-image to prove the write was SUFFIX-ONLY (C6)
    append_lines(ledger, [json.dumps(row, sort_keys=True) for row in fresh], writer=WRITER + ":--stamp")
    states: dict[str, int] = {}
    for row in stamps:
        states[str(row["identity_state"])] = states.get(str(row["identity_state"]), 0) + 1
    print(f"stamped {len(fresh)} new cell(s) into {ledger.relative_to(ROOT)} (of {len(stamps)} declared); "
          f"identity census {states}")
    return ALLOW


def run_resolve(declaration: dict[str, Any], receipts: dict[str, list[dict[str, Any]]]) -> int:
    """Print each seat's resolved cell as JSON (the shape a reader can cite)."""
    print(json.dumps([seat_verdict(seat, declaration, receipts) for seat in declaration["seats"]], indent=1))
    return ALLOW


def hashlib16(text: str) -> str:
    """The repo's 16-char digest convention for a verdict over a text body."""
    import hashlib
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


# ── known-answer controls ──────────────────────────────────────────────────────────────────────────────────
def selftest() -> int:
    """Known-answer controls: every pure reader above against a fixture whose answer is decided in advance."""
    policy = {
        "identity_keys": ["cfg_fp", "instrument_sha256_16"],
        "resolved_state": "RESOLVED", "partial_state": "PARTIAL", "absent_state": "ABSENT_BY_VINTAGE",
        "ambiguous_state": "AMBIGUOUS", "missing_state": "MISSING", "absent_after_state": "ABSENT_AFTER_BOUNDARY",
        "citable_identity_states": ["RESOLVED"], "unit_key": "rate_unit",
        "unit_required_for": ["false_approve", "false_reject", "false_insufficient"],
        "unit_required_when": "nonzero",
        "claim_keys": {"acc": "accuracy", "accuracy": "accuracy", "margin": "margin",
                       "false_approve": "false_approve", "pass": "pass", "cfg_fp": "cfg_fp",
                       "instrument": "instrument_sha256_16", "rate_unit": "rate_unit"},
        "claim_pattern": r"(?<![A-Za-z0-9_])(acc|accuracy|margin|false_approve|pass|cfg_fp|instrument|rate_unit)"
                         r"=([^\s,;()]+)",
        "fingerprint_keys": ["cfg_fp", "instrument_sha256_16"], "claim_value_strip": ".,;:",
        "value_tolerance": 0.001, "advisory_states": ["NO_CLAIM"], "stamp_version": 1,
    }
    old = {"ts": "2026-10-27T10:03:35", "model": "m", "accuracy": 0.9167, "margin": 0.4167,
           "false_approve": 0.0, "n": 24, "_pos": 1, "gate": "r5_review", "suite": "reviewing_verdict"}
    new = {"ts": "2026-11-02T23:04:09", "model": "m", "accuracy": 0.875, "margin": 0.375,
           "false_approve": 0.0833, "n": 48, "_pos": 3, "gate": "r5_review", "suite": "reviewing_verdict",
           "cfg_fp": "0691c43a1e3311f9", "instrument_sha256_16": "dada1ebeaee387ed",
           "rate_unit": "of_gold_items"}
    rows = [old, dict(old, ts="2026-10-30T00:00:00", model="other", _pos=2), new]
    boundary = vintage_boundary(rows, policy)
    cases: list[tuple[str, Any, Any]] = [
        ("the vintage boundary is the FIRST row carrying every identity key", boundary[0], 3),
        ("a cell before the boundary is absent BY VINTAGE, and says which keys are missing",
         identity_state(old, boundary, policy), ("ABSENT_BY_VINTAGE", ["cfg_fp", "instrument_sha256_16"])),
        ("a cell carrying every identity key is RESOLVED with nothing missing",
         identity_state(new, boundary, policy), ("RESOLVED", [])),
        ("a lever-identifiable cell with no grader identity is PARTIAL, never RESOLVED",
         identity_state(dict(new, instrument_sha256_16=None), boundary, policy),
         ("PARTIAL", ["instrument_sha256_16"])),
        ("a cell with ONE key is PARTIAL even when it predates the last key (the schema arrived in stages)",
         identity_state(dict(old, instrument_sha256_16="883fe82ce5ddca42"), boundary, policy),
         ("PARTIAL", ["cfg_fp"])),
        ("a cell with NEITHER key written AFTER the schema existed is a FINDING, not a vintage",
         identity_state(dict(old, _pos=4), boundary, policy),
         ("ABSENT_AFTER_BOUNDARY", ["cfg_fp", "instrument_sha256_16"])),
        ("the literal 'legacy' the harness writes is ABSENT, not an identity",
         placeholder_present("legacy"), True),
        ("a selector naming one row resolves", resolve_cell(rows, {"ts": "2026-11-02T23:04:09"}, policy)[0],
         "RESOLVED"),
        ("a selector naming NO row is MISSING, not the latest row",
         resolve_cell(rows, {"ts": "2000-01-01T00:00:00"}, policy)[0], "MISSING"),
        ("a selector naming two rows is AMBIGUOUS (a floating selector refuses instead of picking)",
         resolve_cell(rows + [dict(new)], {"model": "m"}, policy)[0], "AMBIGUOUS"),
        ("a sentence-final period is not part of a value (`of_gold_items.` reads as `of_gold_items`)",
         claim_pairs("rate_unit=of_gold_items.", policy), [("rate_unit", "of_gold_items")]),
        ("`acc=` aliases to the receipt field `accuracy`",
         claim_pairs("pass=True acc=0.9167 margin=+0.4167 false_approve=0.0000", policy),
         [("pass", "True"), ("accuracy", "0.9167"), ("margin", "+0.4167"), ("false_approve", "0.0000")]),
        ("a claim the cell does not hold is a REFUSAL (0.9167 is not 0.875)",
         claim_agrees("accuracy", "0.9167", new, policy)[0], False),
        ("the same claim against its own cell agrees", claim_agrees("accuracy", "0.875", new, policy)[0], True),
        ("two roundings of one number agree inside the declared tolerance (+0.417 vs 0.4167)",
         claim_agrees("margin", "+0.417", {"margin": 0.4167}, policy)[0], True),
        ("a fingerprint is compared EXACTLY, so a 15-char prefix is not a pass",
         claim_agrees("instrument_sha256_16", "dada1ebeaee387e", new, policy)[0], False),
        ("a ZERO rate is unit-invariant, so an undeclared unit is not a fault (0/24 == 0/12)",
         unit_gap(["accuracy", "false_approve"], [("accuracy", "0.9167"), ("false_approve", "0.0")],
                  old, policy), []),
        ("a NON-ZERO rate with no declared unit is a fault: its population is unstated",
         unit_gap(["false_approve"], [("false_approve", "0.0833")], old, policy), ["false_approve"]),
        ("the declared unit on the cell closes that gap",
         unit_gap(["false_approve"], [("false_approve", "0.0833")], new, policy), []),
        ("one key name carrying TWO populations is named as ambiguous, never compared against either",
         sorted(ambiguous_claim_fields([("n", "24"), ("accuracy", "0.9167"), ("n", "3")])), ["n"]),
        ("the same key repeated with the SAME value is not ambiguous",
         ambiguous_claim_fields([("n", "24"), ("n", "24")]), {}),
    ]
    failures: list[str] = []
    for name, got, want in cases:
        if got != want:
            failures.append(f"{name}\n    got : {got!r}\n    want: {want!r}")
    for line in failures:
        print("!! " + line)
    print(f"selftest: {len(cases) - len(failures)}/{len(cases)} known-answer controls passed")
    return REFUSE if failures else ALLOW


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="A seat cites a cell, not a number (D-3305).")
    parser.add_argument("--check", action="store_true", help="the rail (default)")
    parser.add_argument("--stamp", action="store_true", help="append an identity stamp per declared cell")
    parser.add_argument("--resolve", action="store_true", help="print each seat's resolved cell as JSON")
    parser.add_argument("--json", action="store_true", help="machine-readable --check output")
    parser.add_argument("--selftest", action="store_true", help="known-answer controls, no repo state read")
    args = parser.parse_args(argv)
    if args.selftest:
        return selftest()
    try:
        declaration = load_declaration()
        receipts = {name: read_jsonl(ROOT / str(spec["path"]))
                    for name, spec in (declaration.get("receipts") or {}).items()}
    except (FileNotFoundError, ValueError, yaml.YAMLError) as exc:
        print(f"CANNOT MEASURE ({WRITER}): {exc}")
        return UNKNOWN
    if args.stamp:
        return run_stamp(declaration, receipts)
    if args.resolve:
        return run_resolve(declaration, receipts)
    return run_check(declaration, receipts, args.json)


if __name__ == "__main__":
    sys.exit(main())
