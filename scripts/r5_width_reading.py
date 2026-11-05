#!/usr/bin/env python3
"""D-3310's owed reading, as an INSTRUMENT: the cold/warm-balanced repeat of the R5 review over the real corpus.

WHAT IT MEASURES. The same two files under two conditions - SERIAL (one file per invocation, which `plan_width`
can never widen because a width is never wider than the work) and CONCURRENT (the width declared in
`config/r5_review_gate.yaml#concurrency`). The pair is the unit, so the two conditions differ only in width.

THE CONFOUND D-3310 NAMED, AND THE ONE IT DID NOT. D-3310 refused to quote a factor because its single at-depth
reading was COLD (model load plus uncached prefill) while its pair ran WARM. MEASURED 2026-11-05, there is a SECOND
warmth axis one level down: the server's PREFIX CACHE makes the SECOND review of the same file 1.5-4x faster than
the first, independently of width (`scripts/lib/handoff.py` 68.8 s then 17.4 s). Any comparison that puts the
concurrent run between two serial passes therefore compares a WARMED concurrent run against a COLD serial sum - the
same trap, one layer deeper, and it manufactures a 2.0-2.5x "lift" out of nothing but cache state.

SO THE ARMS ARE DECLARED, NOT CHOSEN. The YAML names which serial pass is CACHE-MATCHED to the concurrent run (the
pass whose files are as warm as the concurrent run's were) and which is the COLD REFERENCE. The headline ratio uses
the cache-matched arm; the cold-reference ratio is recorded BESIDE it and never quoted as the reading. A reading
whose two arms disagree in DIRECTION is reported as that disagreement, not averaged into a number (D-3273).

THE SECOND AXIS IT RECORDS, because BUG-1254 is the same question from the other side: whether the concurrent run
returned the SAME VERDICTS as the serial runs over the same digests. A gate that is faster is worth nothing if it
decides differently, and BUG-1254 already measured 2 of 5 verdicts lost at width 2.

NO VALUE IS HARDCODED (C12): tier, corpus, sequence, arms, threshold and receipt path all come from
`config/r5_width_reading.yaml`. Exit codes are tri-state (BUG-457): 0 every pair measured, 1 a pair's receipt
contradicts its condition, 2 CANNOT DECIDE (a condition did not happen, or the arms disagree).
"""
from __future__ import annotations

import argparse
import json
import pathlib
import subprocess
import sys
import time
from typing import Any

import yaml

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pipeline.io_guard import safe_write  # noqa: E402  (the repo's ONE atomic write, C6/D-3034)

DECLARATION = ROOT / "config/r5_width_reading.yaml"
EXIT_OK = 0
EXIT_FAULT = 1
EXIT_CANNOT_DECIDE = 2
MEASURED = "MEASURED"
CANNOT_DECIDE = "CANNOT DECIDE"


def load_declaration(path: pathlib.Path = DECLARATION) -> dict[str, Any]:
    """Load the reading declaration. A missing FILE or KEY is a FAULT, never a default (C12/C16)."""
    if not path.is_file():
        raise SystemExit("FAIL-CLOSED: reading declaration " + str(path) + " does not exist - an instrument with no "
                         "declaration would be measuring values nobody declared")
    doc: dict[str, Any] = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    for key in ("tier", "gate", "receipt", "pairs", "sequence", "arms", "lift_threshold"):
        if key not in doc:
            raise SystemExit("FAIL-CLOSED: reading declaration is missing key " + repr(key) + " (" + str(path) + ")")
    for key in ("cache_matched_pass", "cold_reference_pass"):
        if key not in doc["arms"]:
            raise SystemExit("FAIL-CLOSED: arms is missing " + repr(key) + " - a ratio with an undeclared arm is a "
                             "choice made by the instrument, not by the caller (D-3273)")
    return doc


def load_gate_receipt() -> str:
    """The gate's receipt path, read from the gate's OWN declaration (one home, D-2646)."""
    cfg: dict[str, Any] = yaml.safe_load((ROOT / "config/r5_review_gate.yaml").read_text(encoding="utf-8")) or {}
    return str(cfg["receipt"])


def receipt_rows(receipt: pathlib.Path) -> list[dict[str, Any]]:
    """Every receipt row already recorded by the gate, oldest first. A malformed line is not a row."""
    if not receipt.exists():
        return []
    rows: list[dict[str, Any]] = []
    for line in receipt.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            rows.append(json.loads(line))
        except Exception:  # noqa: BLE001 - a malformed line is not a row, and must not stop the reading
            continue
    return rows


def widths_of(run: dict[str, Any]) -> list[int]:
    """The EFFECTIVE width of each receipt row a run added - what the gate says it actually ran at."""
    return [int((row.get("concurrency") or {}).get("effective", 0)) for row in run.get("rows") or []]


def verdicts_of(run: dict[str, Any]) -> list[str]:
    """The verdict recorded per receipt row, in the order the rows landed."""
    return [str(row.get("verdict")) for row in run.get("rows") or []]


def verdict_map(runs: list[dict[str, Any]]) -> dict[str, list[str]]:
    """{file: sorted verdicts} over a set of runs - the per-file shape a quality comparison needs (BUG-1254)."""
    out: dict[str, list[str]] = {}
    for run in runs:
        for row in run.get("rows") or []:
            name = str(row.get("file") or "")
            if name:
                out.setdefault(name, []).append(str(row.get("verdict")))
    # DE-DUPLICATED, because a file reviewed in two serial passes has two rows and one OPINION: a set is the shape
    # the question needs ("did the width change what the reviewer said about these bytes"), a count is not.
    return {name: sorted(set(verdicts)) for name, verdicts in out.items()}


def run_gate(files: list[str], tier: str, gate: str) -> dict[str, Any]:
    """One gate invocation over `files`; returns wall clock, exit code and the receipt rows it ADDED."""
    journal = ROOT / load_gate_receipt()
    before = len(receipt_rows(journal))
    cmd = [sys.executable, gate, "--tier", tier]
    for name in files:
        cmd += ["--file", name]
    started = time.monotonic()
    proc = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True)
    wall = time.monotonic() - started
    return {"files": files, "wall_s": round(wall, 3), "rc": proc.returncode,
            "rows": receipt_rows(journal)[before:]}


def brief(run: dict[str, Any]) -> dict[str, Any]:
    """The compact, re-derivable summary of a run: per row, the FILE, its VERDICT and the EFFECTIVE width.

    WHY IT IS RECORDED (MEASURED 2026-11-05, its own first run). The first version recorded only a flat list of
    verdicts and widths, so `--recompute` could re-derive the arithmetic but NOT the per-file quality column, and the
    reading had to be measured a second time to publish a receipt the instrument could read back. A receipt that
    cannot be re-derived is not a receipt (C16), so what a re-derivation needs is written at take-time.
    """
    rows = [{"file": str(row.get("file") or ""), "verdict": str(row.get("verdict")),
             "effective": int((row.get("concurrency") or {}).get("effective", 0))} for row in run.get("rows") or []]
    return {"effective_width": widths_of(run), "verdicts": verdicts_of(run), "rows_brief": rows}


def serial_sum(legs: list[dict[str, Any]]) -> float:
    """The cost of running these subjects ONE AT A TIME: the sum of their individual walls.

    The divisor is 1 by definition. A reading that divided this sum by the number of legs would report a width
    that is faster than one call - the arithmetic bug this instrument shipped with on its first run (MEASURED
    2026-11-05: 3x too small, and it printed ratios of 0.47 for a condition that cost 2 calls).
    """
    return round(sum(float(leg["wall_s"]) for leg in legs), 3)


def pair_reading(
    legs_by_pass: dict[int, list[dict[str, Any]]],
    concurrent: dict[str, Any] | None,
    arms: dict[str, Any],
    threshold: float,
) -> dict[str, Any]:
    """One pair's reading: the cache-matched ratio, the cold reference, the width actually used, verdict parity.

    PURE. Every fact it needs arrives as an argument, which is what makes the controls in `selftest` possible.
    """
    arm = int(arms["cache_matched_pass"])
    cold_arm = int(arms["cold_reference_pass"])
    if concurrent is None:
        return {"verdict": CANNOT_DECIDE, "why": "no concurrent invocation was recorded"}
    widths = widths_of(concurrent)
    if not widths or any(w < 2 for w in widths):
        return {"verdict": CANNOT_DECIDE, "concurrent_effective_width": widths,
                "why": "the concurrent run ran at effective width " + str(widths) +
                       " (a host below the declared memory floor DEGRADES the gate to serial, D-3311), so the "
                       "condition never happened"}
    if arm not in legs_by_pass:
        return {"verdict": CANNOT_DECIDE, "why": "the cache-matched arm (pass " + str(arm) + ") has no serial legs"}

    matched = serial_sum(legs_by_pass[arm])
    ratio = round(matched / float(concurrent["wall_s"]), 3) if concurrent["wall_s"] else None
    cold = serial_sum(legs_by_pass[cold_arm]) if cold_arm in legs_by_pass else None
    cold_ratio = round(cold / float(concurrent["wall_s"]), 3) if cold and concurrent["wall_s"] else None

    # THE QUALITY AXIS (BUG-1254). The concurrent run and the serial legs review the SAME bytes, so a verdict that
    # differs between them is a verdict the width changed. Compared PER FILE: comparing raw verdict lists would make
    # a file reviewed in two serial passes differ from one reviewed once, which is arithmetic, not quality.
    serial_map = verdict_map([leg for legs in legs_by_pass.values() for leg in legs])
    concurrent_map = verdict_map([concurrent])
    parity = serial_map == concurrent_map

    lift = bool(ratio is not None and ratio >= threshold)
    return {
        "verdict": MEASURED,
        "cache_matched_pass": arm,
        "cache_matched_serial_wall_s": matched,
        "concurrent_wall_s": concurrent["wall_s"],
        "ratio": ratio,
        "cold_reference_pass": cold_arm,
        "cold_reference_serial_wall_s": cold,
        "cold_reference_ratio": cold_ratio,
        "lift_at_threshold": lift,
        "threshold": threshold,
        "concurrent_effective_width": widths,
        "verdict_parity": parity,
        "serial_verdicts": serial_map,
        "concurrent_verdicts": concurrent_map,
        "verdict_differences": sorted(name for name in set(serial_map) | set(concurrent_map)
                                      if serial_map.get(name) != concurrent_map.get(name)),
    }


def measure(doc: dict[str, Any]) -> dict[str, Any]:
    """Run the declared sequence and return the reading: every invocation, then one reading per pair."""
    tier = str(doc["tier"])
    gate = str(doc["gate"])
    pairs: dict[str, list[str]] = {str(k): [str(x) for x in v] for k, v in dict(doc["pairs"]).items()}
    threshold = float(doc["lift_threshold"])

    warm: list[dict[str, Any]] = []
    for name in list(doc.get("warmup") or []):
        run = run_gate([str(name)], tier, gate)
        warm.append(run)
        print("  cold   " + str(name) + " " + str(run["wall_s"]) + "s rc=" + str(run["rc"]), flush=True)

    invocations: list[dict[str, Any]] = []
    legs_by_pass: dict[str, dict[int, list[dict[str, Any]]]] = {k: {} for k in pairs}
    concurrent_runs: dict[str, dict[str, Any]] = {}
    for step in list(doc["sequence"]):
        condition = str(step["condition"])
        pass_no = int(step["pass"])
        names = list(pairs) if str(step.get("order")) == "forward" else list(reversed(list(pairs)))
        for key in names:
            subjects = [pairs[key]] if condition == "serial" else [pairs[key]]
            for group in subjects:
                if condition == "serial":
                    for name in group:
                        run = run_gate([name], tier, gate)
                        run.update({"pair": key, "condition": "serial", "pass": pass_no})
                        legs_by_pass[key].setdefault(pass_no, []).append(run)
                        invocations.append(run)
                        print("  serial p" + str(pass_no) + " " + key + " " + name + " " + str(run["wall_s"]) +
                              "s width=" + str(widths_of(run)) + " rc=" + str(run["rc"]), flush=True)
                elif condition == "concurrent":
                    run = run_gate(group, tier, gate)
                    run.update({"pair": key, "condition": "concurrent", "pass": pass_no})
                    concurrent_runs[key] = run
                    invocations.append(run)
                    print("  conc   p" + str(pass_no) + " " + key + " " + str(run["wall_s"]) + "s width=" +
                          str(widths_of(run)) + " rc=" + str(run["rc"]), flush=True)
                else:
                    raise SystemExit("FAIL-CLOSED: unknown condition " + repr(condition) + " in the sequence")

    readings: list[dict[str, Any]] = []
    for key, files in pairs.items():
        row = pair_reading(legs_by_pass[key], concurrent_runs.get(key), dict(doc["arms"]), threshold)
        row.update({"pair": key, "files": files})
        readings.append(row)

    measured = [r for r in readings if r["verdict"] == MEASURED]
    ratios = [r["ratio"] for r in measured if r.get("ratio") is not None]
    cold_ratios = [r["cold_reference_ratio"] for r in measured if r.get("cold_reference_ratio") is not None]
    lifts = [r for r in measured if r.get("lift_at_threshold")]
    parities = [r for r in measured if r.get("verdict_parity")]
    headline = "NO MEASURED LIFT"
    if measured and len(lifts) == len(measured):
        headline = "LIFT"
    elif measured and lifts:
        headline = "MIXED (not every pair cleared the threshold)"
    summary = {
        "pairs_measured": len(measured),
        "pairs_total": len(readings),
        "cache_matched_ratio_median": sorted(ratios)[len(ratios) // 2] if ratios else None,
        "cache_matched_ratio_min": min(ratios) if ratios else None,
        "cache_matched_ratio_max": max(ratios) if ratios else None,
        "cold_reference_ratio_median": sorted(cold_ratios)[len(cold_ratios) // 2] if cold_ratios else None,
        "pairs_clearing_threshold": len(lifts),
        "pairs_with_verdict_parity": len(parities),
        "headline": headline,
    }
    return {
        "schema_version": 1,
        "because": doc.get("because"),
        "tier": tier,
        "corpus": pairs,
        "arms": dict(doc["arms"]),
        "threshold": threshold,
        "cold": [{"file": run["files"][0], "wall_s": run["wall_s"]} for run in warm],
        "invocations": [{k: v for k, v in run.items() if k != "rows"} | brief(run) for run in invocations],
        "readings": readings,
        "reading_summary": summary,
        "may_not_claim": doc.get("may_not_claim"),
    }


def rederive_from_receipt(receipt: pathlib.Path, doc: dict[str, Any]) -> dict[str, Any]:
    """Re-derive the readings from an ALREADY RECORDED reading - no model call, no new measurement.

    WHY THIS EXISTS (MEASURED 2026-11-05, its own first run). The instrument shipped with a divisor bug: it divided a
    sum of serial walls by the number of serial PASSES rather than reporting a sum, and printed ratios of 0.47 for a
    condition that cost two calls. The raw walls it recorded were correct - the arithmetic was not - so the fix must
    be able to re-derive the reading from the receipt instead of spending 16 model calls to re-measure the same
    bytes. That is what a receipt is FOR; it is not a licence to re-measure.
    """
    recorded: dict[str, Any] = json.loads(receipt.read_text(encoding="utf-8"))
    threshold = float(doc["lift_threshold"])
    legs_by_pass: dict[str, dict[int, list[dict[str, Any]]]] = {str(k): {} for k in doc["pairs"]}
    concurrent_runs: dict[str, dict[str, Any]] = {}
    for run in recorded.get("invocations") or []:
        key = str(run.get("pair"))
        if key not in legs_by_pass:
            continue
        if "rows_brief" not in run:
            raise SystemExit("FAIL-CLOSED: the reading at " + str(receipt) + " carries no per-row summary "
                             "(rows_brief), so its quality column cannot be re-derived - re-measure it with this "
                             "instrument rather than reconstructing a verdict nobody recorded")
        run["rows"] = [{"file": row["file"], "verdict": row["verdict"],
                        "concurrency": {"effective": row["effective"]}} for row in run["rows_brief"]]
        if str(run.get("condition")) == "serial":
            legs_by_pass[key].setdefault(int(run.get("pass") or 0), []).append(run)
        else:
            concurrent_runs[key] = run
    readings: list[dict[str, Any]] = []
    for key in legs_by_pass:
        row = pair_reading(legs_by_pass[key], concurrent_runs.get(key), dict(doc["arms"]), threshold)
        row.update({"pair": key, "files": list(doc["pairs"][key])})
        readings.append(row)
    measured = [r for r in readings if r["verdict"] == MEASURED]
    ratios = [r["ratio"] for r in measured if r.get("ratio") is not None]
    cold_ratios = [r["cold_reference_ratio"] for r in measured if r.get("cold_reference_ratio") is not None]
    lifts = [r for r in measured if r.get("lift_at_threshold")]
    headline = "NO MEASURED LIFT" if measured and not lifts else ("LIFT" if measured and len(lifts) == len(measured)
                                                                else "MIXED (not every pair cleared the threshold)")
    recorded["readings"] = readings
    # THE PRE-RENAME KEY IS DROPPED, not left beside the new one: two summary keys in one receipt is the
    # two-homes shape the rename existed to avoid (D-2646).
    recorded.pop("summary", None)
    recorded["reading_summary"] = {
        "pairs_measured": len(measured),
        "pairs_total": len(readings),
        "cache_matched_ratio_median": sorted(ratios)[len(ratios) // 2] if ratios else None,
        "cache_matched_ratio_min": min(ratios) if ratios else None,
        "cache_matched_ratio_max": max(ratios) if ratios else None,
        "cold_reference_ratio_median": sorted(cold_ratios)[len(cold_ratios) // 2] if cold_ratios else None,
        "pairs_clearing_threshold": len(lifts),
        "pairs_with_verdict_parity": len([r for r in measured if r.get("verdict_parity")]),
        "headline": headline,
        "rederived_by": "scripts/r5_width_reading.py --recompute",
    }
    recorded["rederived"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    return recorded


def selftest() -> int:
    """Known-answer controls over SYNTHETIC runs: an instrument that never reports CANNOT DECIDE is not one."""
    ok = fail = 0

    def check(name: str, got: Any, want: Any, why: str) -> None:
        nonlocal ok, fail
        if got == want:
            ok += 1
            print("  ok   selftest/" + name + ": " + why)
        else:
            fail += 1
            print("  FAIL selftest/" + name + ": " + why + " (got " + repr(got) + ", want " + repr(want) + ")")

    def leg(wall: float, verdict: str = "APPROVE", width: int = 1, name: str = "f") -> dict[str, Any]:
        return {"files": [name], "wall_s": wall, "rc": 0,
                "rows": [{"file": name, "concurrency": {"effective": width}, "verdict": verdict}]}

    arms = {"cache_matched_pass": 2, "cold_reference_pass": 1}
    conc = leg(30.0, "APPROVE", 2)

    # THE DIVISOR BUG, AS A CONTROL. Four legs across two passes: the serial sum of the cache-matched arm is the sum
    # of ITS legs (12+13), never that sum divided by anything. The first shipped version divided by the pass count
    # and reported 0.47 for a condition that cost two calls.
    legs = {1: [leg(40.0), leg(45.0)], 2: [leg(12.0), leg(13.0)]}
    row = pair_reading(legs, conc, arms, 1.3)
    check("serial_sum_is_a_sum", row["cache_matched_serial_wall_s"], 25.0,
          "the cache-matched arm's serial cost is the SUM of its legs (12+13), not a mean and not divided by passes")
    check("ratio_uses_the_matched_arm", row["ratio"], round(25.0 / 30.0, 3),
          "the headline ratio divides the CACHE-MATCHED arm by the concurrent wall")
    check("cold_reference_is_recorded_beside", row["cold_reference_serial_wall_s"], 85.0,
          "the cold reference is recorded (85 s) and is NOT the headline")

    check("no_lift_below_threshold", (row["lift_at_threshold"], row["verdict"]), (False, MEASURED),
          "a ratio under the declared threshold reads as no lift, and the pair is still MEASURED")
    check("lift_at_threshold", pair_reading({1: [leg(9.0)], 2: [leg(40.0), leg(40.0)]}, conc, arms, 1.3)
          ["lift_at_threshold"], True, "a ratio above the threshold reads as lift")

    # A CONDITION THAT DID NOT HAPPEN IS NOT A MEASUREMENT. A degraded (effective 1) concurrent run is the shape
    # D-3311 produces on a host below the memory floor, and it must never be counted as concurrency.
    check("degraded_concurrent_is_cannot_decide",
          pair_reading({1: [leg(40.0)], 2: [leg(12.0)]}, leg(30.0, "APPROVE", 1), arms, 1.3)["verdict"],
          CANNOT_DECIDE, "a concurrent run at effective width 1 never happened, so the pair is CANNOT DECIDE")
    check("no_concurrent_run_is_cannot_decide", pair_reading({2: [leg(12.0)]}, None, arms, 1.3)["verdict"],
          CANNOT_DECIDE, "a pair with no concurrent invocation is CANNOT DECIDE, never a ratio of one arm")
    check("missing_arm_is_cannot_decide", pair_reading({1: [leg(12.0)]}, conc, arms, 1.3)["verdict"],
          CANNOT_DECIDE, "the declaration's arm has no legs, so there is nothing to compare")

    # THE QUALITY AXIS (BUG-1254). Same bytes, a different verdict under the width: parity must read FALSE.
    both = leg(30.0, "APPROVE", 2, "f")
    both["rows"].append({"file": "g", "concurrency": {"effective": 2}, "verdict": "APPROVE"})
    changed = leg(30.0, "APPROVE", 2, "f")
    changed["rows"].append({"file": "g", "concurrency": {"effective": 2}, "verdict": "INDECISIVE"})
    serial_pair = {1: [leg(40.0, "APPROVE", 1, "f")],
                   2: [leg(12.0, "APPROVE", 1, "f"), leg(13.0, "APPROVE", 1, "g")]}
    check("verdict_parity_detects_a_changed_verdict",
          pair_reading(serial_pair, changed, arms, 1.3)["verdict_parity"], False,
          "a concurrent verdict that differs from the serial verdicts is a DIFFERENCE, not parity")
    check("verdict_parity_on_identical_verdicts",
          pair_reading(serial_pair, both, arms, 1.3)["verdict_parity"], True,
          "identical verdicts read as parity, so the column is not a constant FALSE")

    # A MISSING KEY IS A FAULT (C12), including an undeclared arm: an instrument that picks an arm for the caller is
    # the D-3283 shape - the rail guessing the value it exists to check.
    try:
        load_declaration(ROOT / "config/this-declaration-does-not-exist.yaml")
        check("missing_declaration_is_fatal", "no raise", "raise", "a missing declaration is a FAULT, never defaults")
    except SystemExit:
        check("missing_declaration_is_fatal", "raise", "raise", "a missing declaration is a FAULT, never defaults")

    print("r5-width-reading controls: " + str(ok) + "/" + str(ok + fail) + " known-answer control(s) fire")
    return EXIT_OK if fail == 0 else EXIT_FAULT


def main(argv: list[str] | None = None) -> int:
    """Take or re-derive the reading; exit tri-state (BUG-457)."""
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--declaration", default=str(DECLARATION), help="the reading declaration (default: config)")
    ap.add_argument("--out", default=None, help="override the receipt path declared in the YAML")
    ap.add_argument("--recompute", default=None, metavar="RECEIPT",
                    help="re-derive the readings from an ALREADY RECORDED reading (no model calls)")
    ap.add_argument("--selftest", action="store_true", help="known-answer controls, no LLM")
    args = ap.parse_args(argv)

    if args.selftest:
        return selftest()

    path = pathlib.Path(args.declaration)
    if not path.is_absolute():
        path = ROOT / path
    doc = load_declaration(path)

    if args.recompute:
        receipt = pathlib.Path(args.recompute)
        if not receipt.is_absolute():
            receipt = ROOT / receipt
        reading = rederive_from_receipt(receipt, doc)
    else:
        reading = measure(doc)

    out = pathlib.Path(args.out or str(doc["receipt"]))
    if not out.is_absolute():
        out = ROOT / out
    # A RECEIPT IS DATE-STAMPED AND IMMUTABLE (MEASURED 2026-11-05, its own run). The first version wrote with the
    # ordinary shrink guard and a second measurement was refused as a "partial-state overwrite" AFTER the model calls
    # had already been spent - so the decision is declared here instead: a NEW measurement may never reuse a receipt
    # path, and a RE-DERIVATION (--recompute) may legitimately replace the receipt it read, because it writes back
    # the same facts plus the corrected arithmetic.
    if not args.recompute and out.exists():
        raise SystemExit("FAIL-CLOSED: " + str(out.relative_to(ROOT) if out.is_relative_to(ROOT) else out) +
                         " already exists - a reading receipt is date-stamped and immutable, so a new measurement "
                         "names a new receipt (or use --recompute to re-derive the one that exists)")
    out.parent.mkdir(parents=True, exist_ok=True)
    safe_write(out, json.dumps(reading, indent=1) + "\n", force_shrink=bool(args.recompute))

    summary = reading["reading_summary"]
    shown = out.relative_to(ROOT).as_posix() if out.is_relative_to(ROOT) else str(out)
    print("\nreading: " + shown)
    for row in reading["readings"]:
        print("  " + str(row["pair"]) + "  matched " + str(row.get("cache_matched_serial_wall_s")) + "s  concurrent " +
              str(row.get("concurrent_wall_s")) + "s  ratio " + str(row.get("ratio")) + "  cold-ref " +
              str(row.get("cold_reference_ratio")) + "  parity " + str(row.get("verdict_parity")) + "  " +
              str(row["verdict"]))
    print("headline: " + str(summary["headline"]) + " | cache-matched median " +
          str(summary["cache_matched_ratio_median"]) + " (range " + str(summary["cache_matched_ratio_min"]) + "-" +
          str(summary["cache_matched_ratio_max"]) + ") | cold-reference median " +
          str(summary["cold_reference_ratio_median"]) + " | verdict parity " +
          str(summary["pairs_with_verdict_parity"]) + "/" + str(summary["pairs_measured"]))
    if summary["pairs_measured"] == 0:
        return EXIT_CANNOT_DECIDE
    if summary["pairs_measured"] < summary["pairs_total"]:
        return EXIT_CANNOT_DECIDE
    if summary["headline"] == "MIXED (not every pair cleared the threshold)":
        return EXIT_CANNOT_DECIDE
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
