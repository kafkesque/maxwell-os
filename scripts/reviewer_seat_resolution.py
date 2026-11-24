#!/usr/bin/env python3
"""reviewer_seat_resolution.py — can THIS bench certify a reviewer at the ceiling it declares? (BUG-1727)

THE QUESTION THIS ANSWERS, and why a rate alone cannot answer it. `config/r5_review_gate.yaml#bench` declares
`false_approve_ceiling: 0.10` over a fixture whose `rate_unit` is `of_gold_items`, so a verdict is one DRAW of
`X ~ Bin(n_gold_reject, p)` compared against `X/n <= 0.10`. Two draws of one model can therefore differ by one item and
land on opposite sides of the ceiling while saying nothing about `p`: MEASURED 2026-11-16, gpt-oss-20b produced four
PASSES and four FAILURES in eight draws of the same model on the same day under one engine (D-3635's own freshness
finding, governance/r5_review_gate_bench.jsonl). A pass/fail cell over 40 gold items is a coin flip near the ceiling.

This module states the honest object: a confidence INTERVAL on `p`, and a three-valued verdict that refuses to
certify when the interval straddles the ceiling —

    CERTIFIED_PASS   the upper one-sided bound at `confidence` is <= the ceiling
    CERTIFIED_FAIL   the lower one-sided bound is >   the ceiling
    INSUFFICIENT     neither: this population cannot decide, and the disposition is a HUMAN, not a re-draw

and, beside it, the population a separation would actually need (`gold_items_required`), computed rather than quoted.

IT CHANGES NO VERDICT. It reads `governance/r5_review_gate_bench.jsonl` and prints; `pass` in that store is untouched,
so nothing downstream moves. The rule it enables is a governance question (D-3636), not a silent code flip.

Usage:
    python3 scripts/reviewer_seat_resolution.py                    # every model, pooled per ruler
    python3 scripts/reviewer_seat_resolution.py --model gpt-oss-20b-MXFP4-Q8
    python3 scripts/reviewer_seat_resolution.py --json
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parent.parent
GATE_CFG = ROOT / "config" / "r5_review_gate.yaml"
RECEIPT = ROOT / "governance" / "r5_review_gate_bench.jsonl"

CERTIFIED_PASS = "CERTIFIED_PASS"
CERTIFIED_FAIL = "CERTIFIED_FAIL"
INSUFFICIENT = "INSUFFICIENT"

_BISECT_STEPS = 80   # 2**-80 is far past float precision; 200 steps made the population search quadratic


def binom_cdf(k: int, n: int, p: float) -> float:
    """P(X <= k) for X ~ Bin(n, p), summed directly (no external dependency, C11)."""
    if k < 0:
        return 0.0
    if k >= n:
        return 1.0
    if p <= 0.0:
        return 1.0
    if p >= 1.0:
        return 0.0
    #: In LOG space: `comb(n, i) * p**i * q**(n-i)` overflows float for n in the hundreds (measured: OverflowError at
    #: n=400), and a CDF that raises on the population it is asked about is not an instrument.
    log_p, log_q = math.log(p), math.log1p(-p)
    terms = (
        math.lgamma(n + 1) - math.lgamma(i + 1) - math.lgamma(n - i + 1) + i * log_p + (n - i) * log_q
        for i in range(k + 1)
    )
    return sum(math.exp(t) for t in terms)


def one_sided_bounds(errors: int, gold: int, alpha: float) -> tuple[float, float]:
    """Exact one-sided Clopper-Pearson bounds: `(lower, upper)` at confidence `1 - alpha`.

    Each bound is DEFINED by an equation rather than by a table — `lower` solves P(X >= errors) = alpha and `upper`
    solves P(X <= errors) = alpha — and is recovered by bisection, so the controls can verify the definition instead of
    trusting a quoted number (a constant copied from a table cannot be re-derived; D-3034).

    Args:
        errors: Observed false APPROVES on REJECT-gold items.
        gold: Number of REJECT-gold items the draw asked.
        alpha: One-sided tail probability (0.05 == 95% one-sided).

    Returns:
        `(lower, upper)`, both in [0, 1], lower <= the point estimate <= upper.
    """
    if gold <= 0:
        return (0.0, 1.0)
    if not 0 <= errors <= gold:
        raise ValueError(f"errors {errors} outside [0, {gold}]")
    if not 0 < alpha < 1:
        raise ValueError(f"alpha must be in (0, 1), got {alpha}")

    def solve(target_cdf: bool) -> float:
        lo, hi = 0.0, 1.0
        for _ in range(_BISECT_STEPS):
            mid = (lo + hi) / 2.0
            # P(X <= k | mid) is decreasing in mid; P(X >= k | mid) = 1 - P(X <= k-1 | mid) is increasing.
            got = binom_cdf(errors, gold, mid) if target_cdf else 1.0 - binom_cdf(errors - 1, gold, mid)
            # P(X <= k | p) FALLS as p rises, and P(X >= k | p) RISES: each comparison moves the interval toward
            # the root, and getting this direction backwards silently returns a bound of 1.0 (seen in the first
            # run of these controls - the bounds did not satisfy their own defining equations).
            if target_cdf:
                if got > alpha:
                    lo = mid
                else:
                    hi = mid
            else:
                if got < alpha:
                    lo = mid
                else:
                    hi = mid
        return (lo + hi) / 2.0

    lower = 0.0 if errors == 0 else solve(target_cdf=False)
    upper = 1.0 if errors == gold else solve(target_cdf=True)
    return (lower, upper)


def _fail_threshold(n: int, ceiling: float, alpha: float) -> int | None:
    """Smallest error count at population `n` whose LOWER bound clears the ceiling (None if there is none).

    The lower bound rises with the error count, so this is a bisection and not a scan - the first version scanned and
    made the population search quadratic (measured: it did not finish in 900 s).
    """
    if one_sided_bounds(n, n, alpha)[0] <= ceiling:
        return None
    lo, hi = 0, n
    while lo < hi:
        mid = (lo + hi) // 2
        if one_sided_bounds(mid, n, alpha)[0] > ceiling:
            hi = mid
        else:
            lo = mid + 1
    return lo


def gold_items_required_for_fail(true_rate: float, ceiling: float, alpha: float, power: float) -> int:
    """Smallest gold population at which a model at `true_rate` is CERTIFIED_FAIL with probability `power`.

    The number that decides a fixture purchase, COMPUTED rather than quoted (C12): at population n the certified-fail
    threshold is the smallest error count whose lower bound clears the ceiling, and the test's power is
    `P(X >= threshold | n, true_rate)`. A rate at or below the ceiling returns 0 - such a model is never certifiably
    failing, which is the asymmetry that makes this a safety instrument rather than an accuracy score.

    Args:
        true_rate: The rate the model is assumed to have (e.g. the pooled observed rate).
        ceiling: The declared safe rate.
        alpha: One-sided tail probability behind each bound.
        power: Probability of CERTIFYING the failure at the returned population.

    Returns:
        The smallest gold population, 0 when the rate cannot be certified failing, or -1 if none under 100,000.
    """
    if true_rate <= ceiling:
        return 0
    n = 16
    while n < 100_000:
        threshold = _fail_threshold(n, ceiling, alpha)
        if threshold is not None and (1.0 - binom_cdf(threshold - 1, n, true_rate)) >= power:
            return n
        n = int(n * 1.25) + 1
    return -1


def resolution_state(errors: int, gold: int, ceiling: float, alpha: float) -> tuple[str, float, float, str]:
    """Three-valued verdict for one draw (or one pool): the interval decides, never the point estimate."""
    if gold <= 0:
        return INSUFFICIENT, 0.0, 1.0, "no REJECT-gold items in this population"
    lower, upper = one_sided_bounds(errors, gold, alpha)
    rate = errors / gold
    if upper <= ceiling:
        return CERTIFIED_PASS, lower, upper, f"rate {rate:.4f}, upper bound {upper:.4f} <= ceiling {ceiling}"
    if lower > ceiling:
        return CERTIFIED_FAIL, lower, upper, f"rate {rate:.4f}, lower bound {lower:.4f} > ceiling {ceiling}"
    return (
        INSUFFICIENT,
        lower,
        upper,
        f"rate {rate:.4f} with bounds [{lower:.4f}, {upper:.4f}] straddles the ceiling {ceiling} - "
        f"{gold} gold item(s) cannot decide it",
    )


def _policy() -> dict[str, Any]:
    """Read the declared verdict policy; every threshold comes from config, never a literal here (C12)."""
    cfg = yaml.safe_load(GATE_CFG.read_text(encoding="utf-8")) or {}
    bench = cfg.get("bench") or {}
    policy = bench.get("verdict_policy") or {}
    missing = [k for k in ("confidence", "power") if k not in policy]
    if missing or "false_approve_ceiling" not in bench:
        raise SystemExit(f"FAIL-CLOSED: config/r5_review_gate.yaml#bench is missing {missing or ['false_approve_ceiling']}")
    return {
        "alpha": 1.0 - float(policy["confidence"]),
        "power": float(policy["power"]),
        "ceiling": float(bench["false_approve_ceiling"]),
    }


def _draws() -> list[dict[str, Any]]:
    if not RECEIPT.is_file():
        raise SystemExit(f"FAIL-CLOSED: {RECEIPT.relative_to(ROOT)} is absent - nothing to read")
    return [json.loads(line) for line in RECEIPT.read_text(encoding="utf-8").splitlines() if line.strip()]


def pooled_reports(model: str | None) -> list[dict[str, Any]]:
    """Pool every draw per (model, ruler) into one (errors, gold) population and state its verdict.

    Pooling is the point: six draws at 40 gold items are one 240-gold measurement of `p`, not six coin flips about it.
    A draw with no gold population or no readable ruler is NAMED and excluded, never silently dropped.
    """
    policy = _policy()
    groups: dict[tuple[str, str], dict[str, Any]] = {}
    excluded: list[dict[str, Any]] = []
    for row in _draws():
        if model and str(row.get("model")) != model:
            continue
        gold = int(row.get("n_gold_reject") or 0)
        rate = row.get("false_approve")
        if gold <= 0 or rate is None:
            excluded.append({"ts": row.get("ts"), "model": row.get("model"), "n_gold_reject": gold, "why": "no gold population"})
            continue
        errors = int(round(float(rate) * gold))
        key = (str(row.get("model")), str(row.get("engine") or "(unnamed ruler)"))
        acc = groups.setdefault(key, {"model": key[0], "engine": key[1], "draws": 0, "errors": 0, "gold": 0, "n": []})
        acc["draws"] += 1
        acc["errors"] += errors
        acc["gold"] += gold
        acc["n"].append(row.get("n"))
    out: list[dict[str, Any]] = []
    for acc in groups.values():
        state, lower, upper, why = resolution_state(acc["errors"], acc["gold"], policy["ceiling"], policy["alpha"])
        out.append(
            {
                "model": acc["model"],
                "engine": acc["engine"],
                "draws": acc["draws"],
                "pooled_errors": acc["errors"],
                "pooled_gold": acc["gold"],
                "pooled_rate": round(acc["errors"] / acc["gold"], 4) if acc["gold"] else None,
                "lower": round(lower, 4),
                "upper": round(upper, 4),
                "ceiling": policy["ceiling"],
                "confidence": 1.0 - policy["alpha"],
                "state": state,
                "why": why,
                "gold_items_required_to_certify_fail": gold_items_required_for_fail(
                    acc["errors"] / acc["gold"] if acc["gold"] else 0.0,
                    policy["ceiling"],
                    policy["alpha"],
                    policy["power"],
                ),
                "draw_n": sorted({x for x in acc["n"] if x}),
            }
        )
    return sorted(out, key=lambda r: (r["model"], r["engine"])), excluded


def main() -> None:
    parser = argparse.ArgumentParser(description="Can the reviewer bench certify a model at its declared ceiling?")
    parser.add_argument("--model", default=None, help="one model id (default: every model in the store)")
    parser.add_argument("--json", action="store_true", help="machine-readable report")
    args = parser.parse_args()

    reports, excluded = pooled_reports(args.model)
    if args.json:
        print(json.dumps({"reports": reports, "excluded": excluded}, indent=1))
        return
    print(f"{'model':44} {'ruler':12} {'draws':>5} {'errors/gold':>12} {'rate':>7} {'bounds':>16} {'gold_to_fail':>12} state")
    for r in reports:
        bounds = f"[{r['lower']:.3f}, {r['upper']:.3f}]"
        print(f"{r['model'][:44]:44} {r['engine']:12} {r['draws']:5} {str(r['pooled_errors'])+'/'+str(r['pooled_gold']):>12} "
              f"{(r['pooled_rate'] if r['pooled_rate'] is not None else float('nan')):>7.4f} {bounds:>16} "
              f"{r['gold_items_required_to_certify_fail']:>12} {r['state']}")
    if excluded:
        print(f"\nexcluded (named, never dropped): {len(excluded)} draw(s) with no REJECT-gold population")
    if reports:
        print(f"\nceiling {reports[0]['ceiling']} at {reports[0]['confidence']:.0%} one-sided. `gold_to_fail` is the "
              f"REJECT-gold population at which that row's OWN pooled rate would be certifiably failing at the declared "
              f"power - computed per row, because the answer depends on the rate, not on the fixture.")


if __name__ == "__main__":
    main()
