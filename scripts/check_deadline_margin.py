#!/usr/bin/env python3
"""check_deadline_margin.py — T-394 clause 4: does the bound ever cut a REAL call? Measured on the frozen fixture.

WHY THIS INSTRUMENT EXISTS (T-394 / BUG-1469 / D-3474). Clause 4 of the T-394 gate asks that "the bound costs
nothing in quality", and it was written as a frozen 2,064-row fixture RE-RUN. D-3474 clause 3 forbids a corpus
rerun (~117 h) and freezes those rows as batch 1's provenance, so the clause and the ruling contradicted each
other and the rail could only print `not_run` — a gate that can never go green, which teaches an operator to
ignore red. Neither side was wrong; the INSTRUMENT was.

The question clause 4 actually asks is narrower than "re-run the corpus and compare output": a deadline that
never fires cannot change what the pipeline produces. So the falsifiable form is

    does any LEGITIMATE call in the frozen fixture take longer than wall_clock_deadline_sec?

If none does, the bound has margin and costs nothing in quality — measured, not asserted, and without starting
a single extraction. It also catches the failure that matters in the other direction: a deadline set too tight
silently truncates good work, and that failure is invisible in output because the cut looks like a short answer.

THE MEASUREMENT IS A LEDGER READ, AND THE LEDGER IS ALREADY THERE. Both the fixture's rows carry `created_at`
and `pipeline/stage2_extract.py` extracts SERIALLY (`config/pipeline_config.yaml#stage2.max_workers: 1`, pinned by
`config/engine.yaml#engine.batching.stage_concurrency`), so the interval between two consecutive `created_at`
values is the wall clock of the call that produced the second row — plus any pre/post work for it, which makes
the reading an UPPER bound. An upper bound is the safe direction for a claim that a deadline is never reached.
Concurrency would break this: with N workers in flight an inter-completion gap is one Nth of a call, so the
declaration records the worker count it read and the rail REFUSES to make the claim when it is above one.

WHAT THIS DOES NOT MEASURE, stated so the verdict cannot over-claim (D-3273). It does not prove the pipeline is
DETERMINISTIC. Re-extracting at temp 0.0 is not bit-reproducible across engine builds or batching, so a
"row-for-row identical output" comparison is a claim about the MODEL, not about this deadline fix, and it is a
different subject with a different task. This rail measures the margin of the bound. Nothing else.

Exit: 0 = every legitimate call is inside the deadline and coverage is as declared | 1 = FAULT (a call exceeds
the bound, the ledger is not a clock, coverage is below the declaration, or the deadline is not declared) |
2 = FATAL (the declaration, the pipeline config or the fixture is unreadable — an unreadable contract cannot
falsify anything).
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))
sys.path.insert(0, str(REPO))
from scripts.lib.write_guard import temp_beside  # noqa: E402 - BUG-1240: the ONE temp-name home (C6)

import yaml  # noqa: E402

CONFIG_REL = "config/call_deadline.yaml"


class Fatal(Exception):
    """A declared input is unreadable. Never a fault: a contract that cannot be read cannot falsify."""


def _walk_values(node: object):
    """Yield (key, value) for every dict entry anywhere under `node`, so a deadline is found where it lives."""
    if isinstance(node, dict):
        for k, v in node.items():
            yield k, v
            yield from _walk_values(v)
    elif isinstance(node, list):
        for item in node:
            yield from _walk_values(item)


def read_declaration(path: Path) -> dict:
    """The `margin` block of the declaration, refused rather than defaulted when any limb is missing (C12)."""
    try:
        doc = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except OSError as exc:
        raise Fatal(f"{path} is unreadable: {exc}") from exc
    margin = doc.get("margin")
    if not isinstance(margin, dict):
        raise Fatal(f"{path}#margin is not declared — clause 4 has no declared instrument (T-394)")
    required = ("fixture", "timestamp_field", "deadline_key", "interruption_key", "max_boundaries",
                "evidence_clause", "max_workers_key")
    for key in required:
        if key not in margin:
            raise Fatal(f"{path}#margin.{key} is not declared — the claim would have an undeclared shape")
    for key in ("fixture", "timestamp_field", "deadline_key", "interruption_key", "max_workers_key"):
        if not isinstance(margin[key], str) or not margin[key]:
            raise Fatal(f"{path}#margin.{key} is not a non-empty string")
    if not isinstance(margin["max_boundaries"], int) or margin["max_boundaries"] < 0:
        raise Fatal(f"{path}#margin.max_boundaries is not a non-negative int")
    if not isinstance(margin["evidence_clause"], int):
        raise Fatal(f"{path}#margin.evidence_clause is not an int")
    out = dict(margin)
    out["_config_file"] = doc.get("config_file")
    out["_evidence_file"] = doc.get("evidence_file")
    if not isinstance(out["_config_file"], str) or not isinstance(out["_evidence_file"], str):
        raise Fatal(f"{path} does not declare config_file/evidence_file — the margin row has nowhere to land")
    return out


def read_int_key(config_file: Path, key: str) -> int:
    """The ONE declared value for `key`, refused when absent or ambiguous (C12: a second home is a second truth)."""
    try:
        doc = yaml.safe_load(config_file.read_text(encoding="utf-8")) or {}
    except OSError as exc:
        raise Fatal(f"{config_file} is unreadable: {exc}") from exc
    values = [v for k, v in _walk_values(doc) if k == key]
    ints = [v for v in values if isinstance(v, int) and not isinstance(v, bool)]
    if not ints:
        raise Fatal(f"{config_file} does not declare `{key}` as an integer — the bound is unfalsifiable (C12)")
    if len(set(ints)) > 1:
        raise Fatal(f"{config_file} declares `{key}` with conflicting values {sorted(set(ints))} — "
                    f"a deadline with two homes has no home (C12)")
    return int(ints[0])


def read_timestamps(fixture: Path, field: str) -> tuple[list[datetime], int]:
    """(timestamps in FILE ORDER, rows read). Row order is the record order: the fixture is append-per-record."""
    if not fixture.exists():
        raise Fatal(f"fixture absent at {fixture} — clause 4 has no ledger to read")
    stamps: list[datetime] = []
    rows = 0
    try:
        with fixture.open(encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                rows += 1
                try:
                    row = json.loads(line)
                except json.JSONDecodeError as exc:
                    raise Fatal(f"{fixture} has a non-JSON line: {exc}") from exc
                raw = row.get(field)
                if raw in (None, ""):
                    continue
                try:
                    stamps.append(datetime.fromisoformat(str(raw).replace("Z", "+00:00")))
                except ValueError as exc:
                    raise Fatal(f"{fixture} row {rows} has an unparseable `{field}` {raw!r}: {exc}") from exc
    except OSError as exc:
        raise Fatal(f"{fixture} is unreadable: {exc}") from exc
    return stamps, rows


def _quantile(values: list[float], p: float) -> float:
    """The p-quantile of an ALREADY SORTED list, by nearest rank (no interpolation: these are clock readings)."""
    if not values:
        return 0.0
    idx = int(p * (len(values) - 1))
    return values[idx]


def classify(stamps: list[datetime], rows: int, deadline: float, interruption: float,
             max_boundaries: int) -> tuple[dict, list[str]]:
    """(measured, faults). A call is an interval; an interruption is a gap the config already calls "not progress"."""
    faults: list[str] = []
    if rows and len(stamps) < rows:
        faults.append(f"{rows - len(stamps)} of {rows} fixture rows carry no timestamp — an absence must not "
                      f"read as a zero (BUG-1601)")
    backwards = sum(1 for a, b in zip(stamps, stamps[1:], strict=False) if b < a)
    if backwards:
        faults.append(f"{backwards} interval(s) run BACKWARDS — the ledger is not a clock, so it cannot bound one")
    intervals = [(b - a).total_seconds() for a, b in zip(stamps, stamps[1:], strict=False)]
    calls = sorted(x for x in intervals if x <= interruption)
    boundaries = [x for x in intervals if x > interruption]
    if not calls:
        faults.append(f"no interval is under the declared interruption threshold {interruption}s — "
                      f"the fixture yields no call to bound")
    over = [x for x in calls if x > deadline]
    for x in over:
        faults.append(f"a legitimate call took {x:.1f}s, past the {deadline:g}s wall-clock deadline — "
                      f"the bound WOULD have cut real work")
    if len(boundaries) > max_boundaries:
        faults.append(f"{len(boundaries)} interruption(s) exceed the declared allowance of {max_boundaries} — "
                      f"coverage is lower than the declaration claims, so the margin is measured on less than "
                      f"it says")
    worst = calls[-1] if calls else 0.0
    measured = {
        "fixture_rows": rows,
        "rows_with_timestamp": len(stamps),
        "intervals": len(intervals),
        "calls": len(calls),
        "interruptions": len(boundaries),
        "interruption_max_s": round(max(boundaries), 1) if boundaries else 0.0,
        "deadline_s": deadline,
        "interruption_threshold_s": interruption,
        "call_p50_s": round(_quantile(calls, 0.50), 1),
        "call_p90_s": round(_quantile(calls, 0.90), 1),
        "call_p99_s": round(_quantile(calls, 0.99), 1),
        "call_p999_s": round(_quantile(calls, 0.999), 1),
        "call_max_s": round(worst, 1),
        "calls_over_deadline": len(over),
        "margin_s": round(deadline - worst, 1),
        "margin_ratio": round(deadline / worst, 3) if worst else None,
    }
    return measured, faults


def record(evidence_file: Path, clause: int, result: str, measured: dict, note: str, instrument: str) -> None:
    """APPEND one row and VERIFY it landed: read, append in memory, atomic replace, read back (C6, C16).

    WHY NOT APPEND MODE, WHICH IS HOW THE OTHER RECEIPTS ARE WRITTEN. An append interrupted mid-line leaves a
    partial JSON line, and the reader fails closed on the WHOLE file — so one bad write would take every other
    clause's receipt down with it. A whole-file replace cannot leave a half row: either the old file is intact or
    the new one is. The reader still takes the LAST row per clause, so the append-only SEMANTICS are preserved
    even though the write is atomic.
    """
    row = {"clause": clause, "result": result, "instrument": instrument, "note": note, "measured": measured}
    line = json.dumps(row, sort_keys=True)
    existing: list[str] = []
    if evidence_file.exists():
        existing = [p for p in evidence_file.read_text(encoding="utf-8").splitlines() if p.strip()]
    body = "\n".join([*existing, line]) + "\n"
    evidence_file.parent.mkdir(parents=True, exist_ok=True)
    tmp = temp_beside(evidence_file)
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write(body)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, evidence_file)
    # READ-BACK: the write verifies its own work rather than asserting it succeeded (C16). A receipt whose last
    # line does not parse is a claim with no bytes behind it, and the rail would read it as a missing clause.
    back = [p for p in evidence_file.read_text(encoding="utf-8").splitlines() if p.strip()]
    if not back or back[-1] != line:
        raise Fatal(f"the receipt at {evidence_file} did not read back as written — refusing to report the row "
                    f"as recorded (C6/C16)")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--record", action="store_true", help="append the clause-4 row to the evidence file")
    parser.add_argument("--selftest", action="store_true", help="known-answer controls, no live read")
    parser.add_argument("--config", default=str(REPO / CONFIG_REL), help="the declaration to read")
    args = parser.parse_args(argv)
    if args.selftest:
        return selftest()

    try:
        decl = read_declaration(Path(args.config))
        config_file = REPO / decl["_config_file"] if not Path(decl["_config_file"]).is_absolute() \
            else Path(decl["_config_file"])
        deadline = read_int_key(config_file, decl["deadline_key"])
        interruption = read_int_key(config_file, decl["interruption_key"])
        workers = read_int_key(config_file, decl["max_workers_key"])
        fixture = REPO / decl["fixture"]
        stamps, rows = read_timestamps(fixture, decl["timestamp_field"])
    except Fatal as exc:
        print(f"FAIL-CLOSED (check_deadline_margin): {exc}")
        return 2

    if workers != 1:
        # The reading is an UPPER bound on one call ONLY while extraction is serial. Under concurrency an
        # inter-completion gap is a fraction of a call, so the rail refuses rather than reporting a number it
        # cannot defend (C16: no silent wrong answer).
        print(f"FAIL-CLOSED (check_deadline_margin): {decl['max_workers_key']}={workers} in {decl['_config_file']} — "
              f"inter-completion gaps bound ONE call only while extraction is serial; with {workers} workers in "
              f"flight a gap is at most 1/{workers} of a call, so this fixture cannot measure the margin. "
              f"Declare a serial replay, or measure per-call latency directly (T-394 clause 4).")
        return 2

    measured, faults = classify(stamps, rows, float(deadline), float(interruption), decl["max_boundaries"])
    note = (f"the frozen fixture read as a clock: {measured['calls']} legitimate call(s), worst "
            f"{measured['call_max_s']}s against a {deadline}s deadline, {measured['calls_over_deadline']} over "
            f"— so the bound would not have cut any of them")
    if faults:
        print("FAIL call-deadline margin (T-394 clause 4): the bound is not proven free on quality —")
        for fault in faults:
            print("  - " + fault)
        print(f"  measured: {json.dumps(measured, sort_keys=True)}")
        if args.record:
            record(REPO / decl["_evidence_file"], decl["evidence_clause"], "FAIL", measured,
                   note, "scripts/check_deadline_margin.py")
            print(f"  recorded: clause {decl['evidence_clause']} FAIL appended to {decl['_evidence_file']}")
        return 1

    print(f"ok call-deadline margin (T-394 clause 4): {measured['calls']} call(s) from {measured['fixture_rows']} "
          f"frozen row(s), worst {measured['call_max_s']}s vs the {deadline}s deadline "
          f"(p99 {measured['call_p99_s']}s, margin {measured['margin_s']}s = {measured['margin_ratio']}x), "
          f"{measured['interruptions']} interruption(s) of which the largest is {measured['interruption_max_s']}s")
    if args.record:
        record(REPO / decl["_evidence_file"], decl["evidence_clause"], "PASS", measured, note,
               "scripts/check_deadline_margin.py")
        print(f"recorded: clause {decl['evidence_clause']} PASS appended to {decl['_evidence_file']}")
    return 0


# ——— known-answer controls ———


def _fixture(path: Path, stamps: list[str | None], field: str = "created_at") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        for s in stamps:
            row = {"fb_id": "x"}
            if s is not None:
                row[field] = s
            fh.write(json.dumps(row) + "\n")
    return path


def _stamp(seconds: float) -> str:
    return datetime.fromtimestamp(1_760_000_000 + seconds).isoformat()


def selftest() -> int:
    failures: list[str] = []

    def check(name: str, cond: bool, note: str = "") -> None:
        if not cond:
            failures.append(f"{name} FAILED {note}")

    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        deadline, interruption, allowance = 180.0, 600.0, 1

        # 1. every call inside the deadline is GREEN
        f1 = _fixture(root / "a.jsonl", [_stamp(0), _stamp(20), _stamp(45), _stamp(100)])
        stamps, rows = read_timestamps(f1, "created_at")
        m, faults = classify(stamps, rows, deadline, interruption, allowance)
        check("calls inside the deadline are green", not faults, str(faults))
        check("worst call is the largest gap", m["call_max_s"] == 55.0, str(m["call_max_s"]))
        check("margin is deadline minus worst", m["margin_s"] == 125.0, str(m["margin_s"]))

        # 2. a real call past the deadline is a FAULT and it NAMES the cost
        f2 = _fixture(root / "b.jsonl", [_stamp(0), _stamp(240)])
        stamps, rows = read_timestamps(f2, "created_at")
        m, faults = classify(stamps, rows, deadline, interruption, allowance)
        check("a call past the bound faults", any("WOULD have cut" in f for f in faults), str(faults))
        check("the fault reports the measurement", m["calls_over_deadline"] == 1, str(m["calls_over_deadline"]))

        # 3. a gap the config already calls "not progress" is an INTERRUPTION, not a call, and does not fault
        f3 = _fixture(root / "c.jsonl", [_stamp(0), _stamp(20), _stamp(20 + 600 + 1), _stamp(700)])
        stamps, rows = read_timestamps(f3, "created_at")
        m, faults = classify(stamps, rows, deadline, interruption, allowance)
        check("an interruption is not a call", m["interruptions"] == 1, str(m))
        check("one declared interruption is tolerated", not faults, str(faults))

        # 4. more interruptions than declared is a FAULT (coverage below the claim)
        f4 = _fixture(root / "d.jsonl", [_stamp(0), _stamp(20), _stamp(700), _stamp(1400), _stamp(2100)])
        stamps, rows = read_timestamps(f4, "created_at")
        m, faults = classify(stamps, rows, deadline, interruption, allowance)
        check("undeclared extra interruptions fault", any("allowance" in f for f in faults), str(faults))

        # 5. a row with NO timestamp is a FAULT, never a zero (BUG-1601's shape)
        f5 = _fixture(root / "e.jsonl", [_stamp(0), None, _stamp(40)])
        stamps, rows = read_timestamps(f5, "created_at")
        m, faults = classify(stamps, rows, deadline, interruption, allowance)
        check("a missing timestamp faults", any("absence must not" in f for f in faults), str(faults))

        # 6. a backwards clock is a FAULT: a ledger that is not a clock cannot bound one
        f6 = _fixture(root / "f.jsonl", [_stamp(100), _stamp(20)])
        stamps, rows = read_timestamps(f6, "created_at")
        m, faults = classify(stamps, rows, deadline, interruption, allowance)
        check("a backwards clock faults", any("BACKWARDS" in f for f in faults), str(faults))

        # 7. an absent fixture is FATAL, not a fault (nothing was read)
        try:
            read_timestamps(root / "absent.jsonl", "created_at")
            check("absent fixture is Fatal", False, "no Fatal raised")
        except Fatal:
            check("absent fixture is Fatal", True)

        # 8. a declaration missing a limb is FATAL
        p = root / "decl.yaml"
        p.write_text("margin:\n  fixture: x.jsonl\n  timestamp_field: created_at\n", encoding="utf-8")
        try:
            read_declaration(p)
            check("missing margin limb is Fatal", False, "no Fatal raised")
        except Fatal:
            check("missing margin limb is Fatal", True)

        # 9. a deadline with TWO conflicting homes is FATAL (C12)
        cfg2 = root / "cfg2.yaml"
        cfg2.write_text("a:\n  wall_clock_deadline_sec: 180\nb:\n  wall_clock_deadline_sec: 300\n",
                        encoding="utf-8")
        try:
            read_int_key(cfg2, "wall_clock_deadline_sec")
            check("conflicting deadline homes are Fatal", False, "no Fatal raised")
        except Fatal:
            check("conflicting deadline homes are Fatal", True)

        # 10. an empty fixture yields no call and therefore NO CLAIM
        f10 = _fixture(root / "g.jsonl", [])
        stamps, rows = read_timestamps(f10, "created_at")
        m, faults = classify(stamps, rows, deadline, interruption, allowance)
        check("an empty fixture makes no claim", any("no call to bound" in f for f in faults), str(faults))

        # 11. the receipt write PRESERVES what was there and verifies its own last line (C6/C16)
        ev = root / "ev.jsonl"
        ev.write_text('{"clause": 1, "result": "PASS"}\n', encoding="utf-8")
        record(ev, 4, "PASS", {"n": 1}, "note", "instrument")
        record(ev, 4, "FAIL", {"n": 2}, "note", "instrument")
        lines = [p for p in ev.read_text(encoding="utf-8").splitlines() if p.strip()]
        check("the receipt keeps the earlier row", len(lines) == 3, str(len(lines)))
        check("the last row parses and is the new one",
              json.loads(lines[-1])["result"] == "FAIL", lines[-1])
        check("the write leaves no temp file behind", not list(root.glob("ev.jsonl.tmp")), "tmp left")

    if failures:
        print("SELFTEST FAILED:")
        for f in failures:
            print("  - " + f)
        return 1
    print("selftest ok (check_deadline_margin): 11 controls held — green inside the bound; a call past the bound, "
          "an undeclared interruption, a missing timestamp, a backwards clock and an empty fixture each fault; "
          "the receipt write keeps what was there and verifies its own last line; an absent fixture, a missing "
          "declaration limb and a two-home deadline each fatal")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
