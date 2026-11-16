#!/usr/bin/env python3
"""Ask whether any stored ROLE-GATE cell's verdict rests on more than one instrument (BUG-1316/D-3356).

WHY THIS IS A SCRIPT AND NOT A ONE-OFF (D-3034: a citation must have a durable referent). The claim D-3356 makes -
"the gate could confer PASS on a population measured by a superseded instrument, and exactly one stored cell did" -
is a claim about the checkpoint, and `governance/model_eval_checkpoint.jsonl` grows on every run. A measurement that
can only be reproduced by re-typing a probe is a measurement nobody re-takes; this one is four seconds and no model
calls, so it can be re-taken after any change to the pooling rule, to the fixture, or to the grader.

WHAT IT DOES. It replicates `tools/model_eval_suite.py#_bench_gate`'s row selection twice for every declared cell:

  * POOLED        - what the gate pooled BEFORE BUG-1316 (on-instrument rows plus the rows that failed only the
                    instrument axis). Kept as the "before" arm so the diff is a measurement, not a memory;
  * ON-INSTRUMENT - the same rows with the instrument axis ENFORCED (`ifp != current` set aside).

and judges both with the same partition, the same gold denominators and the same three ceilings, so the only
difference between the two readings is the axis under test. It then prints, per cell, whether the VERDICT (pass or
fail) changes. That is the blast-radius question: a rule that changes readings is cheap, a rule that changes
verdicts is an outage, and they must not be confused.

It writes nothing unless `--json-out <path>` names a durable home, in which case it emits the same measurements as a
receipt with a provenance block. It makes NO model calls: it reads the checkpoint and the configs.

Usage:
    python3 scripts/instrument_purity_probe.py
    python3 scripts/instrument_purity_probe.py --json-out governance/INSTRUMENT_PURITY_PROBE_YYYYMMDD.json
"""
from __future__ import annotations

import argparse
import importlib
import json
import sys
import time
from collections import Counter
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import model_eval_suite as mes  # noqa: E402
import yaml  # noqa: E402

CKPT = ROOT / "governance" / "model_eval_checkpoint.jsonl"

#: The two role gates, each with the suite, the fixture module the gate imports and the config that declares its
#: ceilings. Read from the gates' own declarations rather than restated: a third home for a gate's identity is how
#: the register of gates and the register of measurements drift apart.
GATES = (
    ("r5_review", "reviewing_verdict", "r5_reviewer_fixture", ROOT / "config" / "r5_review_gate.yaml"),
    ("plan_quality", "plan_quality", "plan_quality_fixture", ROOT / "config" / "plan_quality_gate.yaml"),
)

CEILINGS = ("false_approve", "false_insufficient", "false_reject")


def checkpoint_lines() -> list[str]:
    """The shared checkpoint's lines, decoded STRICTLY (BUG-1328).

    This probe PUBLISHES an instrument rate, so it must never guess at a byte: `errors="replace"` turns an
    undecodable byte into U+FFFD before the row is parsed, `json.loads` then drops that line, and the population a
    rate is computed over - or the census of models that have rows at all - narrows SILENTLY. MEASURED 2026-11-07:
    the file is written by this repository's own writers as UTF-8, so a decode failure means CORRUPTION, and
    corruption is NAMED here instead of being laundered into a smaller census (C16).

    Returns:
        The checkpoint's lines, in file order.
    """
    try:
        return CKPT.read_bytes().decode("utf-8").splitlines()
    except UnicodeDecodeError as exc:
        raise SystemExit(
            "REFUSED (BUG-1328): " + str(CKPT) + " carries bytes that are not UTF-8 at offset " + str(exc.start)
            + " - this probe publishes instrument rates and will not compute one over a census it guessed at") from exc


def stored_models(suite: str) -> list[str]:
    """Every model with at least one stored row for this suite, sorted for a stable receipt."""
    out: set[str] = set()
    for line in checkpoint_lines():
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        if row.get("suite") == suite and row.get("model"):
            out.add(str(row["model"]))
    return sorted(out)


def select(model: str, suite: str, fixture_module: str) -> dict[str, Any]:
    """Replicate the gate's row selection while keeping the instrument partition VISIBLE.

    BEFORE BUG-1316 the gate flattened both populations into `rows` and merely counted the off-instrument ones. Here
    the two are returned separately, because the whole question is what the gate reads with the axis ENFORCED - and
    the "before" arm can only be reconstructed by re-adding what the fix now sets aside.
    """
    fixture = importlib.import_module(fixture_module)
    current_ids = {str(it["id"]) for it in getattr(fixture, "suite_" + suite)()}
    want_ifp = mes._instrument_fp(suite)
    want_cfg = mes._gen_cfg_fp(model)
    on: list[dict[str, Any]] = []
    off: list[dict[str, Any]] = []
    set_aside: Counter = Counter()
    for line in checkpoint_lines():
        if not line.strip():
            continue
        try:
            rec = json.loads(line)
        except json.JSONDecodeError:
            continue
        if rec.get("model") != model or rec.get("suite") != suite:
            continue
        #: BUG-1515: the reading is taken under the LIVE engine, because an accuracy cell measured by another
        #: engine is a different instrument - the probe must not pool it any more than the gate may.
        decision = mes.pool_decision(rec, current_ids=current_ids, want_cfg=want_cfg, want_ifp=want_ifp,
                                    want_engine=mes.engine_version())
        if decision == mes.POOL:
            on.append(rec)
        else:
            set_aside[decision] += 1
            if decision == "older_instrument":
                off.append(rec)
    return {"on": on, "off": off, "set_aside": dict(set_aside), "instrument": want_ifp}


def rates(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """The gate's OWN partition and the gate's OWN denominators (gold population, never n - BUG-1194)."""
    ok = 0
    gold: Counter = Counter()
    counts: Counter = Counter()
    for row in rows:
        detail = str(row.get("detail", ""))
        gold_approve = "gold=APPROVE" in detail
        gold_reject = "gold=REJECT" in detail
        if gold_approve:
            gold["APPROVE"] += 1
        elif gold_reject:
            gold["REJECT"] += 1
        if row.get("ok"):
            ok += 1
        elif gold_reject and "got=APPROVE" in detail:
            counts["false_approve"] += 1
        elif gold_approve and "got=REJECT" in detail:
            counts["false_reject"] += 1
        elif gold_approve and "got=INSUFFICIENT" in detail:
            counts["false_insufficient"] += 1
        elif gold_reject and "got=INSUFFICIENT" in detail:
            counts["abstain_on_defect"] += 1
        elif "UNPARSED" in detail:
            counts["unparsed"] += 1
    n = len(rows)
    return {
        "n": n,
        "accuracy": round(ok / n, 4) if n else 0.0,
        "n_gold_approve": gold["APPROVE"],
        "n_gold_reject": gold["REJECT"],
        "false_approve": round(counts["false_approve"] / gold["REJECT"], 4) if gold["REJECT"] else 0.0,
        "false_insufficient": round(counts["false_insufficient"] / gold["APPROVE"], 4) if gold["APPROVE"] else 0.0,
        "false_reject": round(counts["false_reject"] / gold["APPROVE"], 4) if gold["APPROVE"] else 0.0,
        "counts": {k: v for k, v in counts.items() if v},
    }


def verdict(reading: dict[str, Any], ceilings: dict[str, float], min_n: int) -> tuple[bool, list[str]]:
    """The gate's own refusal rule, applied to one reading. `>` and not `>=`: a bound permits its own value."""
    if reading["n"] == 0:
        return False, ["n=0"]
    reasons = [f"{key}={reading[key]:.4f} > {ceilings[key]:.2f}" for key in CEILINGS
               if reading[key] > ceilings[key]]
    if reading["n"] < min_n:
        reasons.append(f"n={reading['n']} < min_n={min_n}")
    return (not reasons), reasons


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json-out", default=None,
                    help="durable home for the receipt (governance/*.json). Omit to print and write nothing.")
    args = ap.parse_args()

    cells: list[dict[str, Any]] = []
    flips = 0
    print("instrument fingerprints in the tree today:")
    for gate_id, suite, fixture_module, cfg_path in GATES:
        print(f"  {gate_id:14s} {mes._instrument_fp(suite)}")
    for gate_id, suite, fixture_module, cfg_path in GATES:
        bench = (yaml.safe_load(cfg_path.read_text(encoding="utf-8")) or {})["bench"]
        ceilings = {key: float(bench[key + "_ceiling"]) for key in CEILINGS}
        min_n = int(bench["min_n"])
        print(f"\n=== {gate_id}  min_n={min_n}  ceilings={ceilings} ===")
        for model in stored_models(suite):
            sel = select(model, suite, fixture_module)
            if not (sel["on"] or sel["off"]):
                continue
            pooled = rates(sel["on"] + sel["off"])
            pure = rates(sel["on"])
            pooled_ok, pooled_why = verdict(pooled, ceilings, min_n)
            pure_ok, pure_why = verdict(pure, ceilings, min_n)
            flip = pooled_ok != pure_ok
            flips += 1 if flip else 0
            print(f"  {model}")
            print(f"    POOLED (before BUG-1316) n={pooled['n']:3d} off={len(sel['off']):3d} acc={pooled['accuracy']:.4f} "
                  f"fa={pooled['false_approve']:.4f} fi={pooled['false_insufficient']:.4f} "
                  f"fr={pooled['false_reject']:.4f} -> {'PASS' if pooled_ok else 'FAIL'}"
                  + ("   <<< FLIPS" if flip else "") + ("  " + "; ".join(pooled_why) if pooled_why else ""))
            print(f"    ON-INSTRUMENT     n={pure['n']:3d}       acc={pure['accuracy']:.4f} "
                  f"fa={pure['false_approve']:.4f} fi={pure['false_insufficient']:.4f} "
                  f"fr={pure['false_reject']:.4f} -> {'PASS' if pure_ok else 'FAIL'}"
                  + ("  " + "; ".join(pure_why) if pure_why else ""))
            cells.append({"gate": gate_id, "model": model, "min_n": min_n, "ceilings": ceilings,
                          "pooled": pooled, "on_instrument": pure,
                          "pooled_pass": pooled_ok, "on_instrument_pass": pure_ok,
                          "flips": flip, "set_aside": sel["set_aside"],
                          "instrument": sel["instrument"]})

    print(f"\nSTORED VERDICTS THAT REST ON MORE THAN ONE INSTRUMENT: {flips}")
    if not args.json_out:
        return 0
    payload = {
        "ts": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "instrument": "scripts/instrument_purity_probe.py",
        "question": "does any stored role-gate cell's VERDICT change when the instrument axis excludes?",
        "model_calls": 0,
        "checkpoint": str(CKPT.relative_to(ROOT)),
        "cells": cells,
        "flips": flips,
        "provenance": {
            "decision": "D-3356",
            "bugs": ["BUG-1316"],
            "method": "replicates tools/model_eval_suite.py#_bench_gate row selection twice - shipped (pooled) and "
                      "instrument-enforced - and judges both with the gate's own partition, gold denominators and "
                      "ceilings; the ONLY difference between the two readings is the axis under test",
            "what_this_is_not": "not a capability verdict on any model, and not a re-measurement: it reads rows "
                                "already on disk. A cell with n=0 on-instrument is a MEASUREMENT GAP, not a refusal.",
        },
    }
    # C6: the receipt is written through the repository's atomic writer (tempfile -> fsync -> os.replace, with a
    # truncation check) and NOT through `Path.write_text`. The R5 reviewer refused the first version of this script
    # for exactly that: a receipt that can be interrupted mid-write is a receipt that can name a measurement it
    # never finished stating, and this file's whole purpose is to be a durable referent.
    from pipeline.io_guard import safe_write

    out = ROOT / args.json_out
    safe_write(out, json.dumps(payload, indent=2, sort_keys=False) + "\n")
    print("receipt written: " + str(out.relative_to(ROOT)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
