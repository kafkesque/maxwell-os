#!/usr/bin/env python3
"""check_loss_origin.py — T-398: the loss_origin census is COMPLETE or it is measured as incomplete, never assumed.

WHY THIS RAIL EXISTS (T-398 / BUG-1478 / D-3488). BUG-1478 measured that 24 provenance-census rows are
DIRTY_LOSSY, and of those 19 have a SOURCE text layer with ZERO U+FFFD — the converter manufactured the loss marks,
so re-extraction recovers the author characters losslessly. Only 1 source is itself lossy and 4 have no source PDF.
Treating all 24 as acquisitions cost 19 unnecessary acquisitions and held 19 books out of serving for no reason.

THE REPAIR IS T-398's PIPELINE ACT, not this rail. The act re-converts with backup_guardian.sh first, drops the S0
checkpoint row (else a resume SKIPS the re-conversion), regenerates the census, and never deletes a book
(R-D410/D-2630). This rail is the FALSIFIER for that act's first clause: each DIRTY_LOSSY row must carry
`loss_origin ∈ {CONVERTER, SOURCE, UNKNOWN}`. Until it does, "the books are classified" is a claim nobody
re-checks — the same defect as BUG-1591 one layer up: a number that is assumed is a fabricated measure.

GREEN means every DIRTY_LOSSY row carries a valid loss_origin, MEASURED. A FAULT means some row is missing or
mis-valued, so the census is INCOMPLETE and the repair is not finished — that is the honest current state, and the
right disposition is to RUN the repair act, never to edit this declaration to accept the incompleteness.

Exit: 0 = the census is complete, measured | 1 = FAULT (a DIRTY_LOSSY row lacks a valid loss_origin)
| 2 = FATAL (the census or the config is unreadable — an unreadable census cannot falsify anything, so it refuses).
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))

import yaml  # noqa: E402

CONFIG_REL = "config/loss_origin.yaml"


class Fatal(Exception):
    """The census or the config is unreadable. Never a fault: an unreadable census is not a complete one."""


def load_config(path: Path) -> dict:
    """The declaration, refused rather than defaulted when any limb is missing (C12: no value without a home)."""
    try:
        doc = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except OSError as exc:
        raise Fatal(f"{path} is unreadable: {exc}") from exc
    for key in ("census", "severity", "field", "valid_values"):
        if key not in doc:
            raise Fatal(f"{path}#{key} is not declared — a completeness claim with no declared shape is unfalsifiable (T-398)")
    if not isinstance(doc.get("valid_values"), list) or not doc["valid_values"]:
        raise Fatal(f"{path}#valid_values is not a non-empty list — a field with no vocabulary has no shape")
    for key in ("census", "severity", "field"):
        if not isinstance(doc.get(key), str) or not doc[key]:
            raise Fatal(f"{path}#{key} is not a non-empty string")
    return doc


def read_census(
    census_path: Path,
    severity: str,
    field: str,
    valid_values: list[str],
) -> tuple[dict, list[str]]:
    """(counts, faults). Counts are returned even when it faults, so a red run states its own population."""
    valid = set(valid_values)
    total = 0
    severity_rows: list[dict] = []
    try:
        with census_path.open(encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    row = json.loads(line)
                except json.JSONDecodeError as exc:
                    raise Fatal(f"{census_path} has a non-JSON line (line {total + 1}): {exc}") from exc
                total += 1
                if row.get("census_severity") == severity:
                    severity_rows.append(row)
    except OSError as exc:
        raise Fatal(f"{census_path} is unreadable: {exc}") from exc

    faults: list[str] = []
    missing = [r for r in severity_rows if field not in r or r[field] is None]
    invalid = [r for r in severity_rows if field in r and r[field] is not None and r[field] not in valid]
    for r in missing:
        faults.append(f"DIRTY_LOSSY row lacks `{field}`: {r.get('rel_path', '<no rel_path>')}")
    for r in invalid:
        faults.append(
            f"DIRTY_LOSSY row carries `{field}={r[field]!r}` outside {sorted(valid)}: {r.get('rel_path', '<no rel_path>')}"
        )

    counts = {
        "census": str(census_path),
        "total_rows": total,
        "severity_rows": len(severity_rows),
        "classified": len(severity_rows) - len(missing) - len(invalid),
        "missing": len(missing),
        "invalid": len(invalid),
    }
    return counts, faults


def _describe(counts: dict) -> str:
    return (
        f"census `{counts['census']}` ({counts['total_rows']} rows) | DIRTY_LOSSY {counts['severity_rows']} | "
        f"classified {counts['classified']} | missing loss_origin {counts['missing']} | invalid {counts['invalid']}"
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--selftest", action="store_true", help="known-answer controls, no census read")
    parser.add_argument("--config", default=str(REPO / CONFIG_REL), help="the declaration to read")
    args = parser.parse_args(argv)
    if args.selftest:
        return selftest()
    try:
        cfg = load_config(Path(args.config))
        census = REPO / cfg["census"]
        counts, faults = read_census(
            census,
            str(cfg["severity"]),
            str(cfg["field"]),
            [str(v) for v in cfg["valid_values"]],
        )
    except Fatal as exc:
        print(f"FAIL-CLOSED (check_loss_origin): {exc}")
        return 2
    if faults:
        print("FAIL loss_origin census (T-398): the census is INCOMPLETE — the repair act has not finished:")
        for fault in faults:
            print("  - " + fault)
        print(f"  measured: {_describe(counts)}")
        return 1
    print(f"ok loss_origin census (T-398): every DIRTY_LOSSY row is classified, measured — {_describe(counts)}")
    return 0


# ——— known-answer controls ———


def _make_census(root: Path, *, rows: list[dict] | None = None) -> Path:
    """A synthetic census, so a control never depends on the live (governance) census."""
    _make_census._n = getattr(_make_census, "_n", 0) + 1
    path = root / f"census_{_make_census._n}.jsonl"
    default = [
        {"rel_path": "a.md", "census_severity": "DIRTY_LOSSY", "text_layer": "NATIVE", "loss_origin": "CONVERTER"},
        {"rel_path": "b.md", "census_severity": "DIRTY_LOSSY", "text_layer": "NATIVE", "loss_origin": "SOURCE"},
        {"rel_path": "c.md", "census_severity": "DIRTY_LOSSY", "text_layer": "NO_SOURCE_PDF", "loss_origin": "UNKNOWN"},
        {"rel_path": "d.md", "census_severity": "CLEAN", "text_layer": "NATIVE"},
    ]
    for r in (rows if rows is not None else default):
        path.open("a", encoding="utf-8").write(json.dumps(r) + "\n")
    return path


def _base_cfg() -> dict:
    return {"severity": "DIRTY_LOSSY", "field": "loss_origin", "valid_values": ["CONVERTER", "SOURCE", "UNKNOWN"]}


def selftest() -> int:
    failures: list[str] = []

    def check(name: str, cond: bool, note: str = "") -> None:
        if not cond:
            failures.append(f"{name} FAILED {note}")

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)

        # 1. a fully-classified census is GREEN
        counts, faults = read_census(_make_census(root), **_base_cfg())
        check("classified census is green", not faults, str(faults))

        # 2. a DIRTY_LOSSY row missing loss_origin is a FAULT
        rows = [
            {"rel_path": "a.md", "census_severity": "DIRTY_LOSSY", "text_layer": "NATIVE", "loss_origin": "CONVERTER"},
            {"rel_path": "b.md", "census_severity": "DIRTY_LOSSY", "text_layer": "NATIVE"},
        ]
        counts, faults = read_census(_make_census(root, rows=rows), **_base_cfg())
        check("missing loss_origin is a fault", any("lacks" in f for f in faults), str(faults))

        # 3. a DIRTY_LOSSY row with an invalid value is a FAULT
        rows = [
            {"rel_path": "a.md", "census_severity": "DIRTY_LOSSY", "text_layer": "NATIVE", "loss_origin": "MAYBE"},
        ]
        counts, faults = read_census(_make_census(root, rows=rows), **_base_cfg())
        check("invalid loss_origin is a fault", any("outside" in f for f in faults), str(faults))

        # 4. a census that cannot be opened is FATAL (Fatal), never a fault
        try:
            read_census(root / "absent.jsonl", **_base_cfg())
            check("missing census is Fatal", False, "no Fatal raised")
        except Fatal:
            check("missing census is Fatal", True)

        # 5. a malformed JSONL line is FATAL (Fatal)
        bad = root / "bad.jsonl"
        bad.write_text("{not json}\n", encoding="utf-8")
        try:
            read_census(bad, **_base_cfg())
            check("malformed line is Fatal", False, "no Fatal raised")
        except Fatal:
            check("malformed line is Fatal", True)

    # 6. a config missing a required limb is FATAL (Fatal)
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "cfg.yaml"
        p.write_text("census: x\nseverity: DIRTY_LOSSY\nvalid_values: [CONVERTER]\n", encoding="utf-8")
        try:
            load_config(p)
            check("missing field is Fatal", False, "no Fatal raised")
        except Fatal:
            check("missing field is Fatal", True)

    if failures:
        print("SELFTEST FAILED:")
        for f in failures:
            print("  - " + f)
        return 1
    print("selftest ok (check_loss_origin): 6 controls held — classified green; missing and invalid each fault; missing census, malformed line and missing config each fatal")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
