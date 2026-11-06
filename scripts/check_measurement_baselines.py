#!/usr/bin/env python3
"""check_measurement_baselines.py — an accuracy ships as a TRIPLE or it is not a measurement (T-127/D-3361).

WHY. BoolQ (ACL N19-1300) publishes 80.4% model / 90% human / 62% majority on the same task, and that
triple is why its accuracy is readable. MEASURED 2026-11-06: Maxwell OS computed a constant-answer
baseline in THREE scripts over THREE different populations, and NOTHING joined a published accuracy to a
baseline or a ceiling — so the T-101 ruler could sit at recall@10 = 1.000 with no way to tell an
achievement from a construction. D274c records the same defect from the other side: a "floor" that was a
provenance share, i.e. a number that was never a baseline at all.

THE THREE OBLIGATIONS THIS RAIL CHECKS
  (1) DECLARED RAILS RESOLVE. Every row in config/measurement_baselines.yaml names an instrument and a
      ruler that EXIST, carries a baseline definition and a ceiling with its origin, and a
      `by_construction` ceiling names the CONSEQUENCE (a saturated ruler must say what instrument the
      question moves to) — D-3273 clause 3: a remedy that is not reachable is a dead end.
  (2) PUBLISHED ACCURACIES CARRY THEIR PAIR. Every accuracy-class record in governance/METRICS.jsonl
      carries a baseline with a named POPULATION and a ceiling with a named kind. The producer refuses
      these at admission (scripts/lib/measure.py::emit_metric); this rail is the reader that proves it.
  (3) SEPARABLE, NOT MERELY POSITIVE. D-343: a value at or below its constant-answer baseline means the
      system IS the constant, so that record is RED. A value that REACHES a `by_construction` ceiling is
      printed as SATURATED and is NOT a fault — it is a finding about the ruler, and the ceiling row
      already names the instrument that answers it.

Exit: 0 every obligation holds | 1 a fault (named, with the act that clears it).
CLI: --selftest | --check (default) | --json
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from lib.measure import (  # noqa: E402
    REPO,
    baselines_doc,
    constant_answer,
    constant_answer_pool,
    envelope_problems,
    is_accuracy_class,
    read_metrics,
)

BASELINES = REPO / "config" / "measurement_baselines.yaml"


def declared_rails() -> list[dict]:
    """Every declared rail row. Fail closed: a registry with no rows cannot say what it governs."""
    doc = baselines_doc()
    rails = doc.get("rails") or []
    if not rails:
        raise SystemExit("FAIL-CLOSED (T-127/D-3361): " + str(BASELINES.relative_to(REPO)) +
                         " declares NO rails - a contract with an empty subject is a comment")
    return rails


def _resolves(rel: str) -> bool:
    """True when a repo-relative path exists (D-3273: a cited artifact must RESOLVE)."""
    return bool(rel) and (REPO / rel).exists()


def rail_faults(rails: list[dict]) -> list[str]:
    """Obligation (1): every declared rail is a resolvable, fully stated contract."""
    faults: list[str] = []
    for row in rails:
        rid = str(row.get("id") or row.get("metric_name") or "?")
        metric = str(row.get("metric_name") or "")
        if not metric:
            faults.append(rid + ": declares no metric_name - the row names nothing to check")
            continue
        for key in ("instrument", "ruler"):
            rel = str(row.get(key) or "")
            if not _resolves(rel):
                faults.append(rid + "." + key + ": " + (rel or "(undeclared)") +
                              " does not exist - a cited artifact that does not resolve is a claim")
        baseline = row.get("baseline") or {}
        if not baseline.get("kind") or not baseline.get("compute"):
            faults.append(rid + ".baseline: names no kind/compute - the baseline must be COMPUTED "
                          "by a declared home, never estimated by a model (R5/T-127 gate)")
        elif not _resolves(str(baseline.get("compute")).split("::")[0]):
            faults.append(rid + ".baseline.compute: " + str(baseline.get("compute")) + " does not resolve")
        ceiling = row.get("ceiling") or {}
        if not ceiling.get("kind"):
            faults.append(rid + ".ceiling: names no kind - a ceiling is a DECLARATION and must say "
                          "what kind of declaration it is (D-2956)")
        if ceiling.get("kind") == "by_construction":
            if ceiling.get("value") is None:
                faults.append(rid + ".ceiling: by_construction with no value")
            if not ceiling.get("reason") or not ceiling.get("consequence"):
                faults.append(rid + ".ceiling: a by_construction ceiling must name its reason AND the "
                              "consequence for the ruler - a saturated instrument that does not say "
                              "where the question moves is a dead end (D-3273 clause 3)")
    return faults


def record_faults(records: list[dict], rails: list[dict]) -> tuple[list[str], list[str]]:
    """Obligations (2) and (3) over the published journal. Returns (faults, notes)."""
    faults: list[str] = []
    notes: list[str] = []
    declared = {str(r.get("metric_name")): r for r in rails}
    latest: dict[str, dict] = {}
    for rec in records:
        name = str(rec.get("name") or "")
        if not is_accuracy_class(name):
            continue
        latest[name] = rec
        problems = envelope_problems(name, float(rec.get("value") or 0.0), rec.get("baseline"),
                                     rec.get("ceiling"))
        if problems:
            faults.append(f"{name} @{rec.get('stamp')}: " + "; ".join(problems))
        elif rec.get("separable") is False:
            base = rec.get("baseline") or {}
            faults.append(
                f"{name} @{rec.get('stamp')}: value {rec.get('value')} is NOT separable from its "
                f"constant-answer baseline {base.get('rate')} (label {base.get('label')!r}, n="
                f"{base.get('population_n')}) - the system IS the constant (D-343)")
        elif rec.get("saturated") is True:
            notes.append(f"{name} @{rec.get('stamp')}: value {rec.get('value')} REACHES its "
                         f"{(rec.get('ceiling') or {}).get('kind')} ceiling - the ruler is saturated and "
                         f"cannot detect an improvement")
    for metric in declared:
        if metric not in latest:
            faults.append(f"{metric}: declared rail has NEVER been published - run its declared "
                          f"invocation ({declared[metric].get('invocation') or 'see the row'})")
    return faults, notes


def selftest() -> int:
    """Known-answer controls in BOTH directions: the arithmetic, the token rule, and the refusal."""
    cases: list[tuple[str, bool]] = []

    got = constant_answer(["a"] * 9 + ["b"])
    cases.append(("9:1 population -> rate 0.9 on label 'a'",
                  got == {"label": "a", "n": 9, "population_n": 10, "rate": 0.9, "ties": []}))

    got = constant_answer(["b", "a", "b", "a"])
    cases.append(("a TIE is declared, not accidental (lexicographic, both named)",
                  got["label"] == "a" and got["ties"] == ["a", "b"] and got["rate"] == 0.5))

    got = constant_answer([])
    cases.append(("an EMPTY population has no baseline rather than a zero",
                  got["rate"] is None and got["population_n"] == 0))

    got = constant_answer(["a", None, "", "a"])
    cases.append(("blanks are ABSTENTIONS, not labels (denominator stays honest)",
                  got["population_n"] == 2 and got["rate"] == 1.0))

    cases.append(("a SET-VALUED ruler takes the k most-frequent items",
                  constant_answer_pool([["a", "b"], ["a"], ["c"]], 1) == ["a"]))
    cases.append(("a set-valued pool breaks its TIE lexicographically (reproducible)",
                  constant_answer_pool([["a", "b"], ["a"], ["c"]], 2) == ["a", "b"]))

    cases.append(("a token in the name makes it accuracy-class",
                  is_accuracy_class("retrieval_recall_at_k") and is_accuracy_class("s4_accuracy")))
    cases.append(("an EXEMPT name wins over its token (a declared different quantity)",
                  is_accuracy_class("claim_shape_gate_f1") is False))
    cases.append(("an ordinary counter is never asked the question",
                  is_accuracy_class("handoff_paths_unchanged") is False))

    cases.append(("a GOOD pair passes",
                  envelope_problems("x_accuracy", 0.9,
                                    {"rate": 0.6, "population_n": 10, "kind": "constant_answer"},
                                    {"kind": "human", "value": 0.95}) == []))
    cases.append(("NO baseline is refused",
                  len(envelope_problems("x_accuracy", 0.9, None, {"kind": "human"})) == 1))
    cases.append(("NO ceiling is refused",
                  len(envelope_problems("x_accuracy", 0.9, {"rate": 0.6, "population_n": 10,
                                                            "kind": "constant_answer"}, None)) == 1))
    cases.append(("a baseline with NO population is D274c's defect and is refused",
                  len(envelope_problems("x_accuracy", 0.9,
                                        {"rate": 0.6, "population_n": 0, "kind": "constant_answer"},
                                        {"kind": "human"})) == 1))
    cases.append(("a non-accuracy metric is never refused for the pair",
                  envelope_problems("handoff_paths_unchanged", 5.0, None, None) == []))

    bank = [{"name": "live_accuracy", "value": 0.5, "stamp": "T",
             "baseline": {"rate": 0.5, "label": "a", "population_n": 10, "kind": "constant_answer"},
             "ceiling": {"kind": "human", "value": 0.9}, "separable": False, "saturated": None}]
    faults, _ = record_faults(bank, [{"metric_name": "live_accuracy"}])
    cases.append(("a value AT its baseline goes RED", any("NOT separable" in f for f in faults)))

    ok = [{"name": "live_accuracy", "value": 1.0, "stamp": "T",
           "baseline": {"rate": 0.12, "label": "x", "population_n": 29, "kind": "constant_answer"},
           "ceiling": {"kind": "by_construction", "value": 1.0}, "separable": True, "saturated": True}]
    faults, notes = record_faults(ok, [{"metric_name": "live_accuracy"}])
    cases.append(("a SATURATED reading is a NOTE, never a fault (it is a finding about the ruler)",
                  faults == [] and len(notes) == 1))

    bad = [{"name": "live_accuracy", "value": 0.8, "stamp": "T", "baseline": None, "ceiling": None}]
    faults, _ = record_faults(bad, [{"metric_name": "live_accuracy"}])
    cases.append(("a published accuracy with no pair is RED",
                  any("NO baseline" in f for f in faults) and any("NO ceiling" in f for f in faults)))

    faults, _ = record_faults([], [{"metric_name": "never_published"}])
    cases.append(("a declared rail never published is RED",
                  any("NEVER been published" in f for f in faults)))

    failed = [name for name, ok_ in cases if not ok_]
    for name, ok_ in cases:
        print(("ok   " if ok_ else "FAIL ") + name)
    print(f"{len(cases) - len(failed)}/{len(cases)} controls passed")
    return 1 if failed else 0


def main() -> int:
    parser = argparse.ArgumentParser(description="An accuracy ships as a triple or it is not a "
                                                 "measurement (T-127/D-3361)")
    parser.add_argument("--selftest", action="store_true", help="known-answer controls, both directions")
    parser.add_argument("--json", action="store_true", help="machine-readable verdict")
    args = parser.parse_args()
    if args.selftest:
        return selftest()

    rails = declared_rails()
    records = read_metrics()
    faults = rail_faults(rails)
    rec_faults, notes = record_faults(records, rails)
    faults += rec_faults
    accuracy_n = sum(1 for r in records if is_accuracy_class(str(r.get("name") or "")))

    if args.json:
        print(json.dumps({"rails": [r.get("id") for r in rails], "accuracy_records": accuracy_n,
                          "faults": faults, "notes": notes}, indent=2))
        return 1 if faults else 0

    print(f"measurement baselines: {len(rails)} declared rail(s), {accuracy_n} accuracy-class "
          f"record(s) in {Path('governance/METRICS.jsonl')}")
    for row in rails:
        print(f"  rail {row.get('id')}: {row.get('metric_name')} via {row.get('instrument')}")
    for note in notes:
        print("  NOTE " + note)
    for fault in faults:
        print("  RED  " + fault)
    if not faults:
        print("ok every accuracy-class reading carries its baseline and its ceiling, and every "
              "declared rail has been published")
    return 1 if faults else 0


if __name__ == "__main__":
    sys.exit(main())
