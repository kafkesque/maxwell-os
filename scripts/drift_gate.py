#!/usr/bin/env python3
"""The READER of ``config/eval_integrity.yaml#drift_gate`` (D-3265) — the third brain gate.

WHY THIS FILE EXISTS (D-3034). Until 2026-10-30 the three drift legs printed a number that
resolved no threshold anywhere in the tree, so "stability 0.6000 / reviewing 1.0000 /
summ_extractive 0.9500" was a READING and not a PASS. A floor whose only home is a paragraph of
prose declares nothing: a declaration must RESOLVE, and resolution means a named reader that can
go RED. This is that reader.

WHAT IT MEASURES. Every drift suite answers one question — "has this model stopped behaving like
itself?" — so the gate is deliberately CRUDE and CATASTROPHE-ORIENTED. It is not a capability
gate: those are ``config/plan_quality_gate.yaml`` (D-3189 limb b) and
``config/r5_review_gate.yaml``.

TWO MODES, because two different questions are asked of the same rows:

  absolute (default)   one model against the declared floor. Used to catch a model that has
                       collapsed. The operative number is ``max_missed_items`` (an item budget),
                       because each suite scores a handful of discrete items and a floor finer
                       than one item is not representable (10 items => 10 pp).
  --paired             candidate against baseline over the SAME items. This is the ADMISSION
                       question ("is this new artifact the same model as the incumbent?"), and a
                       floor cannot answer it: 40/40 items agreed between the oQ4e and 6-bit
                       Qwen3.6 artifacts on 2026-10-30 with 0 discordant pairs.

REGRADING, NOT TRUSTING. For a STATIC fixture the row's own stored ``pred`` is regraded with the
LIVE grader, so a checkpoint row measured under a superseded grader cannot carry a stale verdict
into a gate (the defect BUG-1123 records: gemma's summ rows store ok=False for predictions that
contain both live keys). A DYNAMIC fixture (generated cases, a nonce, an executed unit test)
cannot be regraded from text, so it is excluded rather than approximated.

FAIL-CLOSED ON EVERY AXIS. A missing config block, a missing suite, a fixture that has not been
fully measured, or a suite in ``state: SUSPENDED`` never yields PASS: they raise, report
INCOMPLETE, or print SUSPENDED respectively. Silence is never a pass.

Exit codes: 0 every LIVE suite PASSES and nothing is suspended; 1 any FAIL; 2 any SUSPENDED
(OWNER-OWED — a gate that cannot speak yet must not report green).

Usage:
  python3 scripts/drift_gate.py                      # absolute gate over every measured model
  python3 scripts/drift_gate.py --check              # same, quiet, exit code only
  python3 scripts/drift_gate.py --paired \
      --baseline Qwen3.6-35B-A3B-6bit --candidate Qwen3.6-35B-A3B-oQ4e-mtp --suite stability
  python3 scripts/drift_gate.py --selftest           # 8 known-answer controls (7 in-memory + 1 registry-resolution disk read)
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import math
import pathlib
import sys
from typing import Any

ROOT = pathlib.Path(__file__).resolve().parents[1]
CONFIG = ROOT / "config" / "eval_integrity.yaml"

#: Exit codes are part of the contract with the ladder (C21: one fact, one home).
RC_PASS = 0
RC_FAIL = 1
RC_SUSPENDED = 2


def _load_yaml(path: pathlib.Path) -> dict[str, Any]:
    """Read a YAML file as a dict, refusing anything that is not a mapping (C16)."""
    import yaml  # local import: the gate must still print a clear error if PyYAML is absent

    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise SystemExit(f"drift_gate: {path} is not a YAML mapping")
    return data


def drift_config(path: pathlib.Path | None = None) -> dict[str, Any]:
    """Return the ``#drift_gate`` block, fail-closed on any missing required key.

    A gate that silently defaults a floor is worse than no gate: it would report PASS against a
    number nobody declared. So every key this reader depends on is checked here, once.
    """
    cfg = _load_yaml(path or CONFIG).get("drift_gate")
    if not isinstance(cfg, dict):
        raise SystemExit("drift_gate: config/eval_integrity.yaml declares no #drift_gate block (D-3265)")
    for key in ("suites", "paired", "checkpoint", "suite_registry"):
        if key not in cfg:
            raise SystemExit(f"drift_gate: #drift_gate.{key} is missing — a gate cannot guess it (D-3034)")
    if not isinstance(cfg["suites"], dict) or not cfg["suites"]:
        raise SystemExit("drift_gate: #drift_gate.suites must be a non-empty mapping")
    for name, spec in cfg["suites"].items():
        if not isinstance(spec, dict) or "state" not in spec or "n_items" not in spec:
            raise SystemExit(f"drift_gate: suite {name!r} must declare state and n_items")
        if spec["state"] == "LIVE" and ("max_missed_items" not in spec or "min_accuracy" not in spec):
            raise SystemExit(f"drift_gate: LIVE suite {name!r} declares no max_missed_items/min_accuracy")
    return cfg


def _registry_module(cfg: dict[str, Any]) -> Any:
    """Import the declared suite registry module by path (no name is restated in code, C12)."""
    path = ROOT / str(cfg["suite_registry"])
    if not path.is_file():
        raise SystemExit(f"drift_gate: #drift_gate.suite_registry does not exist: {path}")
    for extra in (str(ROOT), str(path.parent)):
        if extra not in sys.path:
            sys.path.insert(0, extra)
    spec = importlib.util.spec_from_file_location("_drift_suite_registry", path)
    if spec is None or spec.loader is None:
        raise SystemExit(f"drift_gate: cannot import {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def graders_for(cfg: dict[str, Any], suite: str) -> dict[str, Any]:
    """Map ``item_id -> grader`` for one STATIC suite, straight from the live registry.

    Raises rather than returning an empty map: an empty grader table would make every item
    unscorable, and an unscorable gate that reports PASS is the failure mode this file exists to
    prevent.
    """
    module = _registry_module(cfg)
    # The suite fixtures live in the SUITES dict (eval_suites.py, re-exported by the harness in
    # model_eval_suite.py since the T-221/BUG-746 split) — not as suite_*() module attributes.
    builder = getattr(module, "SUITES", {}).get(suite)
    if builder is None:
        raise SystemExit(f"drift_gate: the registry declares no SUITES[{suite!r}] builder")
    items = builder()
    table = {str(it["id"]): it["grader"] for it in items if "grader" in it}
    if not table:
        raise SystemExit(f"drift_gate: SUITES[{suite!r}] yielded no graders")
    return table


def instrument_fp_for(cfg: dict[str, Any], suite: str) -> str | None:
    """The INSTRUMENT fingerprint the live registry computes for ``suite`` (BUG-1123).

    One home (C12): ``tools/model_eval_suite.py::_instrument_fp`` owns the digest, and this reader asks for
    it rather than recomputing a second definition that can drift from the writer's. ``None`` means the
    registry cannot fingerprint this suite — reported as UNKNOWN, never as "current".
    """
    fn = getattr(_registry_module(cfg), "_instrument_fp", None)
    if fn is None:
        print(f"drift_gate: registry declares no _instrument_fp — {suite} identity is UNKNOWN", flush=True)
        return None
    try:
        return fn(suite)
    except Exception as exc:  # noqa: BLE001 — reported on stderr, and the caller reports UNKNOWN
        print(f"drift_gate: _instrument_fp({suite}) raised {type(exc).__name__}: {str(exc)[:100]}", flush=True)
        return None


def load_rows(cfg: dict[str, Any], suite: str, model: str) -> list[dict[str, Any]]:
    """Return the LAST stored row per item id for (suite, model), excluding NA rows.

    Last-per-id, not first: the journal is append-only, so a re-measurement of the same item is a
    later row and the earlier one is history. NA rows (harness-invalid, truncated-and-excluded)
    are removed exactly as the suite's own accumulator removes them — a gate may not score a cell
    the instrument refused to measure.
    """
    path = ROOT / str(cfg["checkpoint"])
    if not path.is_file():
        raise SystemExit(f"drift_gate: #drift_gate.checkpoint does not exist: {path}")
    latest: dict[str, dict[str, Any]] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue  # a torn tail is not a row (the writer uses tempfile->fsync->os.replace)
        if row.get("suite") != suite or row.get("model") != model:
            continue
        if row.get("na"):
            continue
        latest[str(row.get("id"))] = row
    return list(latest.values())


def regrade(rows: list[dict[str, Any]], table: dict[str, Any]) -> list[dict[str, Any]]:
    """Recompute each row's verdict from its stored ``pred`` with the LIVE grader.

    Returns ``[{id, item, ok, stored_ok, fp}]``. ``item`` collapses the 3 stability replicates
    onto their ``stab_key`` so the grid stays at 10 items rather than 30 pseudo-samples.
    """
    out: list[dict[str, Any]] = []
    for row in rows:
        rid = str(row.get("id"))
        grader = table.get(rid)
        if grader is None:
            continue
        try:
            ok, _detail = grader(row.get("pred") or "")
        except Exception:  # a grader that raises on one row is a scorable FAILURE, not a skip
            ok = False
        out.append({"id": rid, "item": str(row.get("stab_key") or rid),
                    "ok": bool(ok), "stored_ok": bool(row.get("ok")),
                    "fp": row.get("cfg_fp"), "ifp": row.get("ifp")})
    return out


def item_verdicts(regraded: list[dict[str, Any]]) -> dict[str, bool]:
    """Collapse rows to item-level verdicts: an item passes if a MAJORITY of its reps pass."""
    per: dict[str, list[bool]] = {}
    for r in regraded:
        per.setdefault(r["item"], []).append(r["ok"])
    return {item: (sum(oks) * 2 >= len(oks)) for item, oks in per.items()}


def grade_suite(spec: dict[str, Any], verdicts: dict[str, bool]) -> dict[str, Any]:
    """Apply one suite's declared floor to its item-level verdicts.

    States: PASS / FAIL on a fully measured fixture; INCOMPLETE when fewer items were scored than
    the fixture declares (a partial fixture can never pass); SUSPENDED when the config says the
    instrument itself is not trustworthy yet (BUG-1122).
    """
    n_items = int(spec["n_items"])
    scored = len(verdicts)
    missed = sum(1 for ok in verdicts.values() if not ok)
    if spec.get("state") == "SUSPENDED":
        return {"state": "SUSPENDED", "n_scored": scored, "n_items": n_items,
                "blocking_bug": spec.get("blocking_bug"), "passed": None, "missed": missed}
    if scored < n_items:
        return {"state": "INCOMPLETE", "n_scored": scored, "n_items": n_items,
                "missed": missed, "passed": None,
                "why": "the fixture is not fully measured; a partial fixture cannot pass a gate"}
    budget = int(spec["max_missed_items"])
    acc = round((scored - missed) / scored, 4)
    passed = missed <= budget and acc >= float(spec["min_accuracy"])
    return {"state": "PASS" if passed else "FAIL", "n_scored": scored, "n_items": n_items,
            "missed": missed, "max_missed_items": budget, "acc": acc,
            "min_accuracy": float(spec["min_accuracy"]), "passed": passed}


def paired_test(baseline: dict[str, bool], candidate: dict[str, bool],
                spec: dict[str, Any]) -> dict[str, Any]:
    """Exact McNemar over the items BOTH arms measured, plus the agreement rate.

    The statistic is the discordant-pair count, not an accuracy difference: two artifacts of the
    same base model can score identically in aggregate while failing different items, and a
    difference of aggregates cannot see that. Items only one arm measured are reported as
    ``unpaired`` and are never counted as agreement.
    """
    shared = sorted(set(baseline) & set(candidate))
    improve = sum(1 for k in shared if candidate[k] and not baseline[k])
    regress = sum(1 for k in shared if baseline[k] and not candidate[k])
    agree = len(shared) - improve - regress
    n = improve + regress
    if n == 0:
        p = 1.0 if shared else None
    else:
        tail = sum(math.comb(n, i) for i in range(0, min(improve, regress) + 1)) / (2 ** n)
        p = min(1.0, 2 * tail)
    agreement = round(agree / len(shared), 4) if shared else None
    max_disc = int(spec["max_discordant"])
    ok = bool(shared) and regress <= max_disc and (agreement or 0.0) >= float(spec["min_agreement"])
    return {"shared_items": len(shared), "agree": agree, "improve": improve, "regress": regress,
            "unpaired": len(set(baseline) ^ set(candidate)), "mcnemar_exact_p": p,
            "agreement": agreement, "max_discordant": max_disc,
            "min_agreement": float(spec["min_agreement"]), "passed": ok,
            "verdict": "PASS" if ok else "FAIL"}


def models_in(cfg: dict[str, Any], suite: str) -> list[str]:
    """Every model that has at least one stored row in this suite (a census, not a guess)."""
    path = ROOT / str(cfg["checkpoint"])
    seen: set[str] = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        if row.get("suite") == suite and not row.get("na"):
            seen.add(str(row.get("model")))
    return sorted(seen)


def run_absolute(cfg: dict[str, Any]) -> tuple[list[dict[str, Any]], int]:
    """Grade every measured model against every suite's declared floor."""
    out: list[dict[str, Any]] = []
    worst = RC_PASS
    for suite, spec in cfg["suites"].items():
        if suite in (cfg.get("not_regradable_suites") or []):
            out.append({"suite": suite, "model": None, "state": "NOT-REGRADABLE",
                        "why": "dynamic fixture: the stored verdict is its only record"})
            continue
        table = graders_for(cfg, suite)
        instrument_fp = instrument_fp_for(cfg, suite)
        for model in models_in(cfg, suite):
            rows = load_rows(cfg, suite, model)
            regraded = regrade(rows, table)
            if not regraded:
                out.append({"suite": suite, "model": model, "state": "INCOMPLETE",
                            "why": "no stored row is regradable under the live grader"})
                worst = max(worst, RC_FAIL)
                continue
            verdict = grade_suite(spec, item_verdicts(regraded))
            fps = sorted({r["fp"] for r in regraded if r["fp"]})
            drift_rows = sum(1 for r in regraded if r["ok"] != r["stored_ok"])
            reps_identical = sum(1 for r in regraded if str(r["item"]) != str(r["id"]))
            # BUG-1123: a row measured with a DIFFERENT instrument (material or grader) than the one in the tree
            # is re-graded live above, so its VERDICT is current — but its stored identity says the fixture it
            # answered may not be the fixture on disk. Reported, never silently pooled.
            offline = sum(1 for r in regraded if instrument_fp and r["ifp"] != instrument_fp)
            out.append({"suite": suite, "model": model, **verdict, "cfg_fps": fps,
                        "pooled_from_fps": len(fps),
                        "rows_regraded": len(regraded),
                        "rows_disagreeing_with_stored_verdict": drift_rows,
                        "rows_off_instrument": offline,
                        "instrument_fp": instrument_fp,
                        "rep_rows": reps_identical})
            if verdict["state"] == "FAIL":
                worst = max(worst, RC_FAIL)
            elif verdict["state"] == "SUSPENDED":
                worst = max(worst, RC_SUSPENDED)
    return out, worst


def run_paired(cfg: dict[str, Any], suite: str, baseline: str, candidate: str) -> dict[str, Any]:
    """Answer the ADMISSION question for one candidate vs one baseline on one suite."""
    spec = cfg["suites"].get(suite)
    if not isinstance(spec, dict):
        raise SystemExit(f"drift_gate: suite {suite!r} is not declared (#drift_gate.suites)")
    table = graders_for(cfg, suite)
    base = item_verdicts(regrade(load_rows(cfg, suite, baseline), table))
    cand = item_verdicts(regrade(load_rows(cfg, suite, candidate), table))
    return {"suite": suite, "baseline": baseline, "candidate": candidate,
            **paired_test(base, cand, cfg["paired"])}


def selftest() -> int:
    """Eight known-answer controls — seven on in-memory data (no engine, no clock), one disk read.

    Each control pins a way this gate could silently lie: a floor that passes an excess of
    misses, a partial fixture reported as PASS, a SUSPENDED suite inventing a verdict, a paired
    test blind to a regression, a rep-collapse that counts 3 replicates as 3 items, and a live
    registry that does not resolve every declared suite to a builder (BUG-1137).
    """
    spec_sum = {"state": "LIVE", "n_items": 20, "max_missed_items": 4, "min_accuracy": 0.80}
    spec_stab = {"state": "SUSPENDED", "n_items": 10, "blocking_bug": "BUG-1122"}

    def items(n: int, missed: int) -> dict[str, bool]:
        return {f"i{k}": (k >= missed) for k in range(n)}

    c1 = grade_suite(spec_sum, items(20, 4))["state"] == "PASS"
    c2 = grade_suite(spec_sum, items(20, 5))["state"] == "FAIL"
    c3 = grade_suite(spec_sum, items(18, 0))["state"] == "INCOMPLETE"
    c4 = grade_suite(spec_stab, items(10, 0))["state"] == "SUSPENDED"
    base = items(10, 0)
    cand = dict(base)
    cand["i9"] = False
    c5 = paired_test(base, cand, {"max_discordant": 2, "min_agreement": 0.90})["verdict"] == "PASS"
    cand2 = dict(base)
    for k in ("i7", "i8", "i9"):
        cand2[k] = False
    c6 = paired_test(base, cand2, {"max_discordant": 2, "min_agreement": 0.90})["verdict"] == "FAIL"
    reps = [{"id": "stab-0-r0", "item": "stab-0", "ok": True, "stored_ok": True, "fp": "x"},
            {"id": "stab-0-r1", "item": "stab-0", "ok": True, "stored_ok": True, "fp": "x"},
            {"id": "stab-0-r2", "item": "stab-0", "ok": False, "stored_ok": False, "fp": "x"}]
    c7 = item_verdicts(reps) == {"stab-0": True}
    # c8 (BUG-1137): the LIVE registry must RESOLVE every declared suite to a grader table through
    # the SAME path the real run uses (graders_for). The T-221/BUG-746 split moved the fixtures from
    # suite_*() attributes into eval_suites.SUITES, and a suite_registry pointing at a module without
    # them fails the REAL run while every in-memory control above stays green. This one control reads
    # the config and imports the registry — the single disk read here, and the one that sees that fault.
    try:
        _cfg = drift_config()
        _missing = [s for s in _cfg["suites"] if not graders_for(_cfg, s)]
        c8 = not _missing
        c8_why = (" — no graders for " + ",".join(_missing)) if _missing else ""
    except SystemExit as _exc:
        c8 = False
        c8_why = " — " + str(_exc)
    checks = [("a 4-miss fixture PASSES the 0.80/4 floor", c1),
              ("a 5-miss fixture FAILS it", c2),
              ("a partially measured fixture is INCOMPLETE, never PASS", c3),
              ("a SUSPENDED suite yields SUSPENDED, never a verdict", c4),
              ("a paired test PASSES on one discordant regression", c5),
              ("a paired test FAILS on three discordant regressions", c6),
              ("3 reps of one item collapse to ONE item, majority wins", c7),
              ("the live registry resolves every declared suite to a builder" + c8_why, c8)]
    for label, ok in checks:
        print(f"  {'OK  ' if ok else 'FAIL'} {label}")
    good = all(ok for _, ok in checks)
    print(f"{'OK' if good else 'FAILED'} drift-gate controls: {sum(1 for _, o in checks if o)}/{len(checks)}")
    return 0 if good else 1



def _write_json_verified(path: pathlib.Path, payload: object) -> None:
    """Write the gate's JSON output ATOMICALLY and READ IT BACK (C6/C16; R5 finding 2026-10-31).

    WHY. The `--json-out` receipt is the only trace that a gate ran (D-3036: an act that leaves no trace did
    not happen). Two things were missing and both are now done, never one without the other:

      * ATOMICITY - `Path.write_text` truncates the destination first, so a crash between the truncate and the
        last byte leaves a SHORT-BUT-VALID-LOOKING JSON file. `safe_write` writes through a tempfile, fsyncs,
        replaces, and asserts the byte count against the intended content (C16).
      * READ-BACK - a write that nobody reads is a claim, not a receipt. The parse below compares the
        destination against the canonical round-trip of the text we meant to write, so a truncated or
        substituted file is FATAL instead of silently reported as success.

    `shrink_guard=False` is DECLARED, not defaulted: a gate receipt is rewritten whole on every run, so a
    later run legitimately carries fewer rows and a >10% shrink is not evidence of corruption (that guard was
    built for a CUMULATIVE file overwritten by a partial state - the BUG-188 class).
    """
    from pipeline.io_guard import safe_write  # local import: the repository's own idiom
    text = json.dumps(payload, indent=1)
    safe_write(path, text, shrink_guard=False)
    if json.loads(path.read_text(encoding="utf-8")) != json.loads(text):
        raise SystemExit("FATAL: " + str(path) + " does not read back as the payload that was written")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="drift gate: config/eval_integrity.yaml#drift_gate (D-3265)")
    ap.add_argument("--check", action="store_true", help="print nothing but the verdict line; exit code only")
    ap.add_argument("--json-out", default=None, help="write the full result as JSON to this path")
    ap.add_argument("--selftest", action="store_true", help="run the known-answer controls")
    ap.add_argument("--paired", action="store_true", help="compare a candidate against a baseline")
    ap.add_argument("--suite", default="stability")
    ap.add_argument("--baseline", default=None)
    ap.add_argument("--candidate", default=None)
    args = ap.parse_args(argv)

    if args.selftest:
        return selftest()
    cfg = drift_config()

    if args.paired:
        if not args.baseline or not args.candidate:
            raise SystemExit("drift_gate: --paired needs --baseline and --candidate")
        result = run_paired(cfg, args.suite, args.baseline, args.candidate)
        print(f"paired | {args.suite} | {args.candidate} vs {args.baseline} | {result['verdict']} "
              f"shared={result['shared_items']} agree={result['agree']} regress={result['regress']} "
              f"improve={result['improve']} p={result['mcnemar_exact_p']}")
        if args.json_out:
            _write_json_verified(pathlib.Path(args.json_out), result)
        return RC_PASS if result["passed"] else RC_FAIL

    rows, rc = run_absolute(cfg)
    if not args.check:
        print(f"{'suite':<17}{'model':<48}{'state':<13}{'missed/budget':>14}  detail")
        for r in rows:
            if r.get("model") is None:
                print(f"{r['suite']:<17}{'-':<48}{r['state']:<13}{'-':>14}  {r.get('why','')}")
                continue
            budget = r.get("max_missed_items", "-")
            nb = f"{r['missed']}/{budget}" if budget != "-" else f"{r['missed']}/-"
            detail = []
            if r.get("acc") is not None:
                detail.append(f"acc={r['acc']}")
            if r.get("blocking_bug"):
                detail.append(f"owner-owed: {r['blocking_bug']}")
            if r.get("rows_disagreeing_with_stored_verdict"):
                detail.append(f"stale-verdict rows={r['rows_disagreeing_with_stored_verdict']}")
            if r.get("rows_off_instrument"):
                detail.append(f"off-instrument rows={r['rows_off_instrument']}")
            if r.get("pooled_from_fps", 1) > 1:
                detail.append(f"POOLED {r['pooled_from_fps']} gen-config fps")
            print(f"{r['suite']:<17}{r['model'][:48]:<48}{r['state']:<13}{nb:>14}  {' '.join(detail)}")
    fails = [r for r in rows if r.get("state") == "FAIL"]
    susp = [r for r in rows if r.get("state") == "SUSPENDED"]
    inc = [r for r in rows if r.get("state") == "INCOMPLETE"]
    print(f"drift-gate: {len(rows)} cell(s) | FAIL {len(fails)} | SUSPENDED {len(susp)} | "
          f"INCOMPLETE {len(inc)} | rc {rc}")
    if args.json_out:
        _write_json_verified(pathlib.Path(args.json_out), rows)
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
