"""scripts/reviewer_seat_resolution.py — a rate is not a verdict (BUG-1727 / D-3636).

MEASURED 2026-11-16: gpt-oss-20b produced four passes and four failures in eight draws of the same model on the same
day under one engine, because a verdict is `errors/gold <= 0.10` over ~24-40 gold items - one or two items wide. The
resolution reader states a confidence interval instead and refuses to certify when the interval straddles the ceiling.
These controls verify the instrument's DEFINITION rather than a remembered table: each bound must satisfy the equation
that defines it, so a copied constant cannot masquerade as evidence (D-3034).
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))

from scripts.reviewer_seat_resolution import (
    CERTIFIED_FAIL,
    CERTIFIED_PASS,
    INSUFFICIENT,
    binom_cdf,
    gold_items_required_for_fail,
    one_sided_bounds,
    resolution_state,
)

ALPHA = 0.05


@pytest.mark.parametrize(("errors", "gold"), [(1, 24), (4, 40), (7, 40), (31, 208)])
def test_each_bound_satisfies_its_own_defining_equation(errors: int, gold: int) -> None:
    """upper solves P(X<=errors)=alpha; lower solves P(X>=errors)=alpha. Residuals must be at machine noise."""
    lower, upper = one_sided_bounds(errors, gold, ALPHA)
    assert binom_cdf(errors, gold, upper) == pytest.approx(ALPHA, abs=1e-9)
    assert (1.0 - binom_cdf(errors - 1, gold, lower)) == pytest.approx(ALPHA, abs=1e-9)
    assert 0.0 <= lower <= errors / gold <= upper <= 1.0


def test_the_extremes_are_closed_not_approximated() -> None:
    """Zero errors has a lower bound of exactly 0 and all-errors an upper bound of exactly 1 - no bisection drift."""
    assert one_sided_bounds(0, 40, ALPHA)[0] == 0.0
    assert one_sided_bounds(40, 40, ALPHA)[1] == 1.0


def test_a_clean_draw_certifies_a_pass_and_a_hopeless_one_certifies_a_fail() -> None:
    """0 of 40 is certifiably under the ceiling; 10 of 24 is certifiably over it."""
    state, _lower, upper, _why = resolution_state(0, 40, 0.10, ALPHA)
    assert state == CERTIFIED_PASS and upper <= 0.10
    state2, lower2, _u, _w = resolution_state(10, 24, 0.10, ALPHA)
    assert state2 == CERTIFIED_FAIL and lower2 > 0.10


def test_the_incumbent_draws_are_insufficient_not_failures() -> None:
    """The measured red draws (5, 6, 7 of 40) all straddle the ceiling: a rate at the boundary decides nothing."""
    for errors in (4, 5, 6, 7):
        state, lower, upper, why = resolution_state(errors, 40, 0.10, ALPHA)
        assert state == INSUFFICIENT, (errors, state)
        assert lower <= 0.10 <= upper and "straddles" in why


def test_an_empty_population_is_insufficient_and_says_so() -> None:
    """A draw that asked no REJECT-gold item cannot certify anything, and it must not raise instead (BUG-457)."""
    state, _l, _u, why = resolution_state(0, 0, 0.10, ALPHA)
    assert state == INSUFFICIENT and "no REJECT-gold" in why


def test_population_required_is_zero_at_or_below_the_ceiling_and_finite_above_it() -> None:
    """A model at or under the ceiling can never be certifiably failing; above it, the number is computed and sharp."""
    assert gold_items_required_for_fail(0.10, 0.10, ALPHA, 0.8) == 0
    assert gold_items_required_for_fail(0.05, 0.10, ALPHA, 0.8) == 0
    needed = gold_items_required_for_fail(0.125, 0.10, ALPHA, 0.8)
    assert 0 < needed < 5000, needed
    #: the returned population must make failure REACHABLE: at least one error count is certifiably failing there
    assert any(resolution_state(k, needed, 0.10, ALPHA)[0] == CERTIFIED_FAIL for k in range(needed + 1))
