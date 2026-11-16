#!/usr/bin/env python3
"""MEASURE THE RULER'S NOISE FLOOR: two independent draws of ONE model on ONE suite, item by item.

WHY (BUG-1520 addendum, 2026-11-16). `r5_review`'s ceiling `false_insufficient <= 0.10` is compared against a
rate over 24 APPROVE-gold items, i.e. a resolution of 1/24 = 0.0417. Under 0.8.0rc1 the incumbent abstains on 3 of
24 (0.125) and under 0.7.3 it abstained on 0 (0.0) — but at temp=0.0 this stack is NOT deterministic (the four
flipped items changed their REASONING PATH, not their length: all `finish_reason=stop`, 279-448 completion tokens),
so "3 of 24" and "1 of 24" may be the same ruler read twice. No gate in this repo can say, because a second draw of
one identity is not representable in the checkpoint (`_row_key` dedupes it).

This script takes the two draws that DO exist as separate rows — the canonical id and its declared ALIAS
(config/agent_context.yaml#parity_rule.alias_map, D-3209: same bytes, two registrations, therefore two row keys) —
and reports, per item, whether the two draws agree, plus every gate metric recomputed from each draw's own rows.

It makes NO model calls and writes NOTHING: it is a reader over `governance/model_eval_checkpoint.jsonl`.

Usage:
    python3 scripts/measure_ruler_noise.py --canonical gpt-oss-20b-MXFP4-Q8 \\
        --alias mlx-community--gpt-oss-20b-MXFP4-Q8 --suite reviewing_verdict
"""

from __future__ import annotations

import argparse
import json
import pathlib
import sys
from collections import Counter
from typing import Any

ROOT = pathlib.Path(__file__).resolve().parent.parent
CHECKPOINT = ROOT / "governance" / "model_eval_checkpoint.jsonl"


def load_rows(path: pathlib.Path) -> list[dict[str, Any]]:
    """Read the checkpoint, one JSON object per line (blank lines ignored)."""
    import json as _json

    return [_json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def draw(rows: list[dict[str, Any]], model: str, suite: str, engine: str | None) -> dict[str, dict[str, Any]]:
    """Return {item_id: row} for the LAST run of (model, suite) under `engine` — one row per item by `_row_key`."""
    sel = [r for r in rows if r.get("model") == model and r.get("suite") == suite
           and (engine is None or r.get("engine") == engine)]
    if not sel:
        return {}
    cfg = Counter(r.get("cfg_fp") for r in sel).most_common(1)[0][0]
    ifp = Counter(r.get("ifp") for r in sel).most_common(1)[0][0]
    kept = [r for r in sel if r.get("cfg_fp") == cfg and r.get("ifp") == ifp]
    out: dict[str, dict[str, Any]] = {}
    for r in kept:
        out[str(r.get("id"))] = r
    return out


def rates(rows: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Recompute the gate's own rates from ONE draw (the denominator is the gold class of each item)."""
    n = len(rows)
    ok = sum(1 for r in rows.values() if r.get("ok"))
    fa = fr = fi = 0
    gold_approve = gold_reject = 0
    for r in rows.values():
        detail = str(r.get("detail") or "")
        gold = detail.split("gold=")[-1].split()[0] if "gold=" in detail else "?"
        got = detail.split("got=")[-1].split()[0] if "got=" in detail else "?"
        if gold == "APPROVE":
            gold_approve += 1
            if got == "REJECT":
                fr += 1
            elif got == "INSUFFICIENT":
                fi += 1
        elif gold == "REJECT":
            gold_reject += 1
            if got == "APPROVE":
                fa += 1
    return {"n": n, "accuracy": round(ok / n, 4) if n else 0.0,
            "gold_approve": gold_approve, "gold_reject": gold_reject,
            "false_approve": round(fa / gold_reject, 4) if gold_reject else 0.0,
            "false_reject": round(fr / gold_approve, 4) if gold_approve else 0.0,
            "false_insufficient": round(fi / gold_approve, 4) if gold_approve else 0.0,
            "counts": {"false_approve": fa, "false_reject": fr, "false_insufficient": fi}}


def main(argv: list[str] | None = None) -> int:
    """Report item-level agreement between two draws and the re-derived gate rates of each."""
    ap = argparse.ArgumentParser(description="measure the tester's own noise floor from two stored draws")
    ap.add_argument("--canonical", required=True)
    ap.add_argument("--alias", required=True)
    ap.add_argument("--suite", default="reviewing_verdict")
    ap.add_argument("--engine", default=None, help="restrict both draws to ONE engine (default: any)")
    args = ap.parse_args(argv)

    rows = load_rows(CHECKPOINT)
    a = draw(rows, args.canonical, args.suite, args.engine)
    b = draw(rows, args.alias, args.suite, args.engine)
    if not a or not b:
        print("FAIL cannot measure: one of the two draws has no rows in " + str(CHECKPOINT.name)
              + " (canonical " + str(len(a)) + ", alias " + str(len(b)) + ")")
        return 2
    common = sorted(set(a) & set(b))
    flips = [k for k in common if bool(a[k].get("ok")) != bool(b[k].get("ok"))]
    pred_flips = [k for k in common if str(a[k].get("pred")) != str(b[k].get("pred"))]
    print("draw A (canonical): " + args.canonical + "  " + json.dumps(rates(a)))
    print("draw B (alias)    : " + args.alias + "  " + json.dumps(rates(b)))
    print("common items: " + str(len(common)))
    print("same PRED string: " + str(len(common) - len(pred_flips)) + "/" + str(len(common)))
    print("same ok verdict : " + str(len(common) - len(flips)) + "/" + str(len(common)))
    for k in flips:
        print("   FLIP " + k + ": A=" + str(a[k].get("detail")) + " -> B=" + str(b[k].get("detail"))
              + "  (ct " + str(a[k].get("completion_tokens")) + " -> " + str(b[k].get("completion_tokens")) + ")")
    ra, rb = rates(a), rates(b)
    for key in ("accuracy", "false_approve", "false_reject", "false_insufficient"):
        print("   delta " + key + ": " + str(ra[key]) + " -> " + str(rb[key]))
    print("NOISE BAND (items): accuracy " + str(len(flips)) + " of " + str(len(common))
          + " = " + str(round(len(flips) / len(common), 4)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
