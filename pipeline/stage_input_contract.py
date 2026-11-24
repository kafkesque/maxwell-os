#!/usr/bin/env python3
"""pipeline/stage_input_contract.py — D-3640 clause 7: a consumer validates the artifact it parses, or refuses it.

WHY THIS MODULE EXISTS (the class, not the instance). BUG-1733, MEASURED 2026-11-24: `tools/measure_s15_recluster_cost.py
--emit` writes a file shaped like an S1.5 checkpoint carrying SIX of the stage's SEVENTEEN keys, an INT `cluster_id`
where the stage writes `'cluster_1'`, and an `is_convergent` recomputed from raw book names. Pointed at it, S2 would
have stamped empty provenance on every record and silently disabled two lanes — and NOTHING INSIDE S2 COULD SEE IT,
because the facts it needed had already been discarded by the producer. That is the general shape: **a consumer
cannot detect a missing fact by reading the consumer.** The check has to happen at the seam, against a declaration.

WHY REFUSAL AND NOT A DEFAULT. A default is a silent substitution of a value the producer never asserted. MEASURED:
S2's `c.get("cohesion", 1.0)` turned the split probe OFF without a word, because a missing cohesion looked like a
perfectly cohesive cluster. A contract that fills gaps manufactures false evidence; this one names the gap and stops.

WHY IT REPORTS AT MOST FIVE OFFENDERS. A refusal that prints 18,190 lines is a refusal nobody reads, and the second
offender is never the interesting one — the FIRST tells you which producer spoke a different language.

NO MAGIC NUMBERS (C12): the key set, the type set and the scan limit come from `config/stage_contracts.yaml`.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import yaml

CONTRACTS_PATH = Path(__file__).resolve().parent.parent / "config" / "stage_contracts.yaml"

#: The type vocabulary the contract may use. Deliberately small: every member is a fact a consumer branches on.
_TYPES: dict[str, tuple[type, ...]] = {
    "str": (str,),
    "int": (int,),
    "number": (int, float),
    "list": (list,),
    "dict": (dict,),
    "bool": (bool,),
}


class ContractRefused(RuntimeError):
    """The artifact does not satisfy the declared contract, and the message names the record and the key."""


def max_offenders_reported() -> int:
    """How many offenders a single refusal names — DECLARED, because this module used to carry a literal while its
    own docstring claimed "no magic numbers" (C12/C20: a claim in a docstring is not a guard, and config_audit.py
    caught the literal within one commit).

    It REFUSES rather than defaulting, on this module's own rule: a default is a silent substitution of a value the
    config never asserted, and a reporting limit that quietly falls back to a literal is the same defect one layer out.
    """
    doc = yaml.safe_load(CONTRACTS_PATH.read_text(encoding="utf-8")) or {}
    value = (doc.get("report") or {}).get("max_offenders")
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ContractRefused(f"CONFIG: {CONTRACTS_PATH.name}#report.max_offenders must be a positive int, got "
                              f"{value!r} — a refusal limit with no declared home cannot be audited (C12)")
    return value


def _contract(name: str) -> dict[str, Any]:
    """Return a declared contract by name, refusing an absent or malformed one (C16)."""
    try:
        declared = yaml.safe_load(CONTRACTS_PATH.read_text(encoding="utf-8")) or {}
    except OSError as exc:
        raise ContractRefused(f"stage_input_contract: cannot read {CONTRACTS_PATH} ({exc}); a contract that cannot "
                             f"be read is not a contract (C16)") from exc
    contracts = declared.get("contracts") or {}
    if name not in contracts:
        raise ContractRefused(f"stage_input_contract: no contract named {name!r} in {CONTRACTS_PATH} — the declared "
                             f"set is {sorted(contracts)}")
    return dict(contracts[name])


def _type_ok(value: Any, declared: str) -> bool:
    """True when `value` satisfies the declared type NAME, with bool checked before int.

    WHY THE ORDER MATTERS. In Python `isinstance(True, int)` is True, so a contract of `int` accepts a bool and a
    contract of `bool` accepts 1. Only the bool check FIRST keeps `is_convergent: 1` from passing as an int and being
    read downstream as a count, and keeps `size: True` from passing as a bool.
    """
    allowed = _TYPES.get(declared)
    if allowed is None:
        raise ContractRefused(f"stage_input_contract: {declared!r} is not a declared type name "
                             f"({sorted(_TYPES)})")
    if declared == "bool":
        return isinstance(value, bool)
    if isinstance(value, bool):  # a bool is never a valid number or string in this contract
        return False
    return isinstance(value, allowed)


def check_records(records: list[dict], name: str) -> dict[str, Any]:
    """Validate `records` against contract `name` and return a census; raise ContractRefused on the first fault.

    The census is returned rather than printed so the caller can put it in a receipt: a check whose only evidence is
    a log line cannot be cited by the commit that relied on it.
    """
    contract = _contract(name)
    required = dict(contract.get("required") or {})
    if not required:
        raise ContractRefused(f"stage_input_contract: contract {name!r} declares no required keys — an empty "
                             f"contract accepts anything and is therefore not a check")
    limit = int(contract.get("scan_limit") or 0)
    limit_reported = max_offenders_reported()
    checked = 0
    offenders: list[str] = []
    for index, rec in enumerate(records):
        if limit and index >= limit:
            break
        checked += 1
        if not isinstance(rec, dict):
            offenders.append(f"record #{index} is {type(rec).__name__}, not a mapping")
            continue
        for key, type_name in required.items():
            if key not in rec:
                offenders.append(f"record #{index} ({rec.get('cluster_id', '?')!r}) has NO {key!r}")
                continue
            if not _type_ok(rec[key], str(type_name)):
                offenders.append(f"record #{index} ({rec.get('cluster_id', '?')!r}) has {key}={rec[key]!r} "
                                 f"({type(rec[key]).__name__}), contract says {type_name}")
        if contract.get("size_must_match_segments"):
            members = rec.get("segment_ids")
            if isinstance(members, list) and isinstance(rec.get("size"), int) and rec["size"] != len(members):
                offenders.append(f"record #{index} ({rec.get('cluster_id', '?')!r}) declares size={rec['size']} but "
                                 f"carries {len(members)} segment id(s)")
        if len(offenders) >= limit_reported:
            break
    if offenders:
        shown = offenders[:limit_reported]
        raise ContractRefused(
            f"stage_input_contract: {contract.get('artifact', name)} does not satisfy {name!r} — the consumer is "
            f"{contract.get('consumer', '?')} and the declared producer is {contract.get('producer', '?')}. "
            f"{len(shown)} fault(s) found while scanning {checked} record(s) (reporting at most "
            f"{limit_reported}):\n  - " + "\n  - ".join(shown) +
            "\n  A consumer cannot detect a missing fact by reading the consumer (D-3640 clause 7): if this file was "
            "emitted by a MEASUREMENT instrument rather than the stage, regenerate it through the stage.")
    return {"contract": name, "records_checked": checked, "facts_required": len(required),
            "artifact": contract.get("artifact"), "producer": contract.get("producer")}


def check_file(path: Path | str, name: str) -> dict[str, Any]:
    """Stream `path` and validate every record against contract `name` (read-only; no engine, no writes)."""
    target = Path(path)
    if not target.exists():
        raise ContractRefused(f"stage_input_contract: {target} does not exist — a consumer that cannot see its "
                             f"input must say so by name, not fail later on a parsing error (C16)")
    records: list[dict] = []
    with target.open(encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            if not line.strip():
                continue
            try:
                records.append(json.loads(line))
            except json.JSONDecodeError as exc:
                raise ContractRefused(f"stage_input_contract: {target} line {line_number} is not JSON ({exc})") from exc
    return check_records(records, name)
