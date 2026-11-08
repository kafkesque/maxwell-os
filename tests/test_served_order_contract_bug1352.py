"""BUG-1352 limb 2 / D-3391 — the SERVED ORDER CONTRACT of a graph-aware answer.

WHY THIS FILE EXISTS (and why it is a CONTRACT test, not a ranking test). Limb 1 landed a one-line
ordering rule — `_served_order_key`, measured rows first — that took the door's default answer from
661 of 1,305 row pairs in the OPPOSITE order to the cross-encoder to 0 inversions on 34 queries. It
landed with a ONE-OFF measurement (`temp/bug1352_after_measure.py`) and NO control, so the only thing
keeping the fix in place was that nobody had touched the function since. That is the BUG-492 class:
a fact nothing runs is a comment. These controls are the executable form of the contract.

THE CONTRACT (D-3391, one sentence): a row the query was COMPARED TO outranks a row it never was, and
graph expansion's served value is METADATA. Consequence, stated as a control because it is the fact a
future reader is most likely to mistake for a bug: when the seed leg already fills `limit`, no
expanded row can appear in the answer — and that is EXPECTED. It is not "expansion is broken"; it is
that expansion was never allowed to displace a measurement, so the only room it can occupy is room the
seed leg left. The fix for a reader who WANTS expanded rows is a separately named allowance on the
underlying decision (D-3391's rejected option (b)), never a relaxation of this ordering.

EVERY CONTROL HERE IS WRITTEN TO BE SEEN TO FIRE. Each names, in its own docstring, the mutation that
should turn it red: remove the measured/unmeasured BAND and control 1 flips; drop the stable sort and
control 2 flips; let an expanded row win a tie on the prior and control 7 flips. A control that cannot
fail is the thing this bug was made of.
"""
from __future__ import annotations

import sqlite3
from typing import Any

import pytest

import pipeline.retrieve as retrieve

GRAPH = retrieve.RELEVANCE_GRAPH_EXPANSION


def _prior_row(fid: str, prior: float) -> dict:
    """A row with NO query measurement — the shape graph expansion produces before scoring."""
    return {"fb_id": fid, "_relevance_source": GRAPH, "_graph_score": prior, "_via_seed": "seed"}


def _measured_row(fid: str, logit: float) -> dict:
    """A row the cross-encoder compared to the query — the shape the served seed leg produces."""
    return {"fb_id": fid, "_rerank_score": logit}


# ── the ordering RULE, as a pure function ───────────────────────────────────────────────────────
def test_a_MEASURED_row_outranks_an_UNMEASURED_one_however_large_its_prior() -> None:
    """FIRE BY: return the score instead of the `(band, score)` pair — the 661-inversion bug itself.

    The unmeasured row is given a prior of 1e9 against a measurement of -50. If a quality prior could
    ever outbid a measurement, this is where it would: a big number against a terrible one.
    """
    measured: dict = {**_measured_row("measured", -50.0), "_graph_score": 0.0}
    expanded: dict = _prior_row("expanded", 1e9)
    assert retrieve._served_order_key(measured) < retrieve._served_order_key(expanded)


def test_among_MEASURED_rows_the_measurement_decides_and_the_best_comes_first() -> None:
    """FIRE BY: drop the negation, i.e. sort `-logit` as `logit` — the answer would lead with its worst row."""
    good: dict = _measured_row("good", 2.0)
    bad: dict = _measured_row("bad", -3.0)
    assert retrieve._served_order_key(good) < retrieve._served_order_key(bad)


def test_the_QUALITY_PRIOR_orders_only_the_UNMEASURED_band() -> None:
    """FIRE BY: make the prior the whole key — which is exactly the state limb 1 repaired."""
    strong: dict = _prior_row("strong", 9.0)
    weak: dict = _prior_row("weak", 1.0)
    assert retrieve._served_order_key(strong) < retrieve._served_order_key(weak)
    # ...and the band boundary is the fact, not the size: a 9.0 prior still loses to a -50.0 measure.
    assert retrieve._served_order_key(_measured_row("m", -50.0)) < retrieve._served_order_key(strong)


def test_the_DEGRADED_arm_is_the_PREVIOUS_behaviour_when_nothing_was_measured() -> None:
    """FIRE BY: order lexically / by rowid when every row is unmeasured.

    The declared degraded arm (rerank unavailable, lexical pool) must reproduce the prior ordering
    EXACTLY, so a caller on that path sees the behaviour it always had rather than a new invention
    dressed as an improvement. This is the control that keeps the fix from changing paths it never
    measured.
    """
    rows: list[dict] = [_prior_row(f"r{i}", p) for i, p in enumerate([0.3, 5.0, 1.1, 4.99])]
    by_rule: list[str] = [r["fb_id"] for r in sorted(rows, key=retrieve._served_order_key)]
    by_prior: list[str] = [r["fb_id"] for r in sorted(rows, key=lambda r: -float(r["_graph_score"]))]
    assert by_rule == by_prior == ["r1", "r3", "r2", "r0"]


# ── the same rule through the DOOR, on a store the test builds ─────────────────────────────────
def _store(ids: list[str]) -> sqlite3.Connection:
    """A minimal in-memory `fbs` — the four columns `graph_aware_search` reads, and nothing else."""
    conn: sqlite3.Connection = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute("CREATE TABLE fbs (fb_id TEXT PRIMARY KEY, confidence_score REAL, "
                 "feedback_score REAL, name TEXT)")
    for i in ids:
        conn.execute("INSERT INTO fbs VALUES (?, ?, ?, ?)", (i, 0.5, 0.5, i))
    return conn


SEEDS: list[dict] = [{"fb_id": "s1", "_rerank_score": 1.0, "distance": 0.10},
                     {"fb_id": "s2", "_rerank_score": 0.5, "distance": 0.20},
                     {"fb_id": "s3", "_rerank_score": 0.1, "distance": 0.30}]
GRAPH_EDGES: dict[str, Any] = {"s1": {"related": [{"fb_id": "x1"}], "contradicts": [],
                                      "prerequisites": []}}


def _wire(monkeypatch: pytest.MonkeyPatch) -> sqlite3.Connection:
    """Point the door at the test's seed leg and adjacency — the ONLY two things stubbed."""
    conn: sqlite3.Connection = _store(["s1", "s2", "s3", "x1"])
    monkeypatch.setattr(retrieve, "search", lambda *a, **k: SEEDS)
    monkeypatch.setattr(retrieve, "graph_expand", lambda *a, **k: GRAPH_EDGES)
    return conn


def test_with_seeds_EQUAL_TO_limit_NO_expanded_row_appears_and_that_IS_the_contract(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """THE CONTRACT CONTROL. FIRE BY: letting an expanded row displace a measured one (option (b)).

    The neighbour `x1` exists in the store AND is reachable in ONE hop, so nothing but the contract
    keeps it out. A future reader who finds "0 expanded rows in an answer" and calls it a bug will
    turn this control red — which is the point: the reading is EXPECTED, and changing it is a change
    to a ratified contract, not a patch.
    """
    conn: sqlite3.Connection = _wire(monkeypatch)
    out: list[dict] = retrieve.graph_aware_search(conn, "q", limit=len(SEEDS))
    assert [r["fb_id"] for r in out] == ["s1", "s2", "s3"]
    assert "x1" not in [r["fb_id"] for r in out]


def test_with_ROOM_an_expanded_row_appears_LAST_and_says_which_seed_reached_it(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """FIRE BY: sorting expanded rows among the measured ones — the metadata would still be attached
    while the answer's order stopped being the measurement's."""
    conn: sqlite3.Connection = _wire(monkeypatch)
    out: list[dict] = retrieve.graph_aware_search(conn, "q", limit=len(SEEDS) + 1)
    assert [r["fb_id"] for r in out] == ["s1", "s2", "s3", "x1"]
    tail: dict = out[-1]
    assert tail["_relevance_source"] == GRAPH
    assert tail["_via_seed"] == "s1"
    # THE METADATA IS THE SERVED VALUE (D-3391): every row, seed or expanded, carries its adjacency.
    for row in out:
        assert set(row["_graph"]) == {"related", "contradicts", "prerequisites"}
    assert out[0]["_graph"]["related"], "the seed's own edge must be published, not just counted"


@pytest.mark.parametrize("limit", [1, 2, 3, 4])
def test_an_EXPANDED_row_never_precedes_a_MEASURED_one_at_ANY_limit(
        monkeypatch: pytest.MonkeyPatch, limit: int) -> None:
    """The invariant limb 1 bought, at every truncation — the door's `limit` may cut the answer but
    may not reorder it."""
    conn: sqlite3.Connection = _wire(monkeypatch)
    ids: list[str] = [r["fb_id"] for r in retrieve.graph_aware_search(conn, "q", limit=limit)]
    seed_ids: list[str] = [s["fb_id"] for s in SEEDS]
    assert [i for i in ids if i in seed_ids] == seed_ids[:len([i for i in ids if i in seed_ids])]
    if "x1" in ids:
        assert all(i in seed_ids for i in ids[:ids.index("x1")])
