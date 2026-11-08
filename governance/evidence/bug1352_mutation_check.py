#!/usr/bin/env python3
"""bug1352_mutation_check.py — SEEN TO FIRE: do the BUG-1352 controls go red when the rule is undone?

WHY. A control that cannot fail is the defect this whole bug was made of (nothing compared the
served order to the score it was built on). So the new controls are run against THREE mutations of
the rule, in-process, and each mutation must turn at least one control red. Nothing is written to
the tree; the real `pipeline.retrieve` is restored by the process ending.

MUTATIONS
  M1 prior-only        the pre-fix key: order by `_graph_score`, no measured band   (BUG-1352 itself)
  M2 band, no negation the band is kept but a better measurement sorts LAST
  M3 prior ties        within the measured band the prior decides instead of the logit
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT: Path = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import pipeline.retrieve as retrieve  # noqa: E402
import tests.test_served_order_contract_bug1352 as contract  # noqa: E402
from _pytest.monkeypatch import MonkeyPatch  # noqa: E402

ORIGINAL = retrieve._served_order_key

MUTATIONS: dict[str, "object"] = {
    "M1 prior-only": lambda fb: (0, -float(fb.get("_graph_score") or 0.0)),
    "M2 band, no negation": lambda fb: ((0, retrieve.relevance_of(fb)["rerank_logit"] or 0.0)
                                        if retrieve.relevance_of(fb)["scored"]
                                        else (1, -float(fb.get("_graph_score") or 0.0))),
    "M3 prior inside the measured band": lambda fb: ((0, -float(fb.get("_graph_score") or 0.0))
                                                     if retrieve.relevance_of(fb)["scored"]
                                                     else (1, -float(fb.get("_graph_score") or 0.0))),
}

CHECKS = [
    ("measured_beats_unmeasured", contract.test_a_MEASURED_row_outranks_an_UNMEASURED_one_however_large_its_prior, False),
    ("best_measurement_first", contract.test_among_MEASURED_rows_the_measurement_decides_and_the_best_comes_first, False),
    ("prior_orders_unmeasured_only", contract.test_the_QUALITY_PRIOR_orders_only_the_UNMEASURED_band, False),
    ("expanded_row_never_precedes", contract.test_an_EXPANDED_row_never_precedes_a_MEASURED_one_at_ANY_limit, True),
]


def main() -> int:
    """Run every control against every mutation; a mutation that reddens NOTHING is reported as a gap."""
    gaps: list[str] = []
    for name, mutant in MUTATIONS.items():
        retrieve._served_order_key = mutant  # type: ignore[assignment]
        red: list[str] = []
        for label, check, needs_mp in CHECKS:
            mp = MonkeyPatch()
            try:
                if needs_mp:
                    for limit in (1, 2, 3, 4):
                        check(mp, limit)
                else:
                    check()
            except AssertionError:
                red.append(label)
            finally:
                mp.undo()
        print(f"{name:36} reddened {len(red)} control(s): {', '.join(red) or 'NONE — GAP'}")
        if not red:
            gaps.append(name)
    retrieve._served_order_key = ORIGINAL  # type: ignore[assignment]
    print(f"\n{'GAP: a mutation no control catches' if gaps else 'all mutations SEEN to fire'}")
    return 1 if gaps else 0


if __name__ == "__main__":
    raise SystemExit(main())
