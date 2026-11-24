"""tests/test_retire_rows_bug1731.py — the retirement ACT is real, and every refusal makes it SMALLER not larger.

BUG-1731's defect was not a wrong write, it was NO write: `superseded` and `stale_source` were declared in config,
carried on columns in the live store, railed by `check_supersede_merge.py`, and reachable by nothing in the tree.
A test that merely retires a row would pass against a module that retired ANY row for ANY reason, so these controls
are mostly about what the act REFUSES — the same discipline the merge layer's own rail uses ("the pass condition is
not fewer rows; it is that no row can be silently lost").

Every store here is the REAL schema built by the REAL migration helper the writer uses (C21): a fixture with its own
ALTER would stop testing the migration that runs.
"""
from __future__ import annotations

import json
import sqlite3

import pytest

from pipeline.retire_rows import RetireRefused, retire, retiring_states
from pipeline.serving_gate import derive_status
from pipeline.stage6_commit import CREATE_FBS_TABLE, _migrate_add_column, insert_fb
from pipeline.supersede_merge import declared_columns

AT = "2026-11-24T13:00:00Z"
#: D-2942: this row type carries no factual claim, so the writer needs no NLI check (D274a).
NO_FACTUAL_CLAIM = "tool_instruction"


def _conn() -> sqlite3.Connection:
    """The real fbs schema plus the supersede migration, declared once (as the writer runs it)."""
    conn = sqlite3.connect(":memory:")
    conn.execute(CREATE_FBS_TABLE)
    for col, sql_type in declared_columns().items():
        _migrate_add_column(conn, "fbs", col, sql_type)
    return conn


def _row(conn: sqlite3.Connection, fb_id_value: str, state: str | None = "served") -> None:
    """Insert a row through the REAL writer, so what gets retired is what the store actually commits.

    `state` is accepted for readability but a NEW row is always `served` — that is what `insert_fb` stamps, and a
    fixture that forced a retired state directly would bypass the very stamp whose absence is BUG-1731.
    """
    assert state == "served", "a new row is committed as served; retire it through the act instead"
    fb = {"fb_id": fb_id_value, "name": f"Probe {fb_id_value}", "definition": "A probe row.",
          "domains": ["emerging"], "discipline": "software engineering",
          "content_type": NO_FACTUAL_CLAIM, "depth": "specialized", "verification_results": []}
    fb["status"], fb["s5_reason"] = derive_status(None, content_type=NO_FACTUAL_CLAIM)
    if insert_fb(conn, fb) is not True:
        raise AssertionError(f"fixture: insert_fb refused {fb_id_value!r}")
    conn.commit()  # the fixture's own row is committed, so the act owns its savepoint


def _state(conn: sqlite3.Connection, fb_id_value: str) -> str | None:
    return conn.execute("SELECT supersede_state FROM fbs WHERE fb_id = ?", (fb_id_value,)).fetchone()[0]


def _cell(conn: sqlite3.Connection, fb_id_value: str, column: str) -> str | None:
    return conn.execute(f"SELECT {column} FROM fbs WHERE fb_id = ?", (fb_id_value,)).fetchone()[0]


#: BUG-1735: a `superseded` retirement carries the FULL successor set, a MEASURED overlap, and the instrument that
#: measured it. These two helpers build the declared contract from a plain {retired: [successors]} map, so every
#: control states its own CARDINALITY explicitly instead of repeating three keywords and drifting from the config.
INSTRUMENT = "pipeline/retire_successors.py"


def _cardinality(successors: dict[str, list[str]], *, decisive_overlap: float = 1.0) -> dict:
    """Return the BUG-1735 kwargs for `retire(...)`: full set + per-successor overlap + the measuring instrument."""
    return {"successor_sets": {k: list(v) for k, v in successors.items()},
            "overlap": {k: {s: decisive_overlap for s in v} for k, v in successors.items()},
            "evidence_source": INSTRUMENT}


# ── 1. the act itself ────────────────────────────────────────────────────────────────────────────────────────
def test_a_served_row_moves_to_superseded_with_its_successor_and_the_read_back_agrees() -> None:
    conn = _conn()
    _row(conn, "old")
    _row(conn, "new")
    receipt = retire(conn, {"old": "new"}, state="superseded", reason="re-cut replaced its cluster", at=AT,
                    **_cardinality({"old": ["new"]}))
    assert _state(conn, "old") == "superseded"
    assert _cell(conn, "old", "superseded_by") == "new"
    assert _cell(conn, "old", "superseded_at") == AT
    assert receipt["retired"] == 1
    assert receipt["rows"] == [{"fb_id": "old", "superseded_by": "new", "was": "served",
                                "successor_set": ["new"], "overlap": {"new": 1.0}}]  #: BUG-1735 shape


def test_a_stale_source_row_carries_no_pointer_and_still_records_the_reason() -> None:
    conn = _conn()
    _row(conn, "lonely")
    receipt = retire(conn, ["lonely"], state="stale_source", reason="concept not reproduced", at=AT)
    assert _state(conn, "lonely") == "stale_source"
    assert _cell(conn, "lonely", "superseded_by") is None
    assert receipt["reason"] == "concept not reproduced"


def test_the_retiring_set_is_DERIVED_from_the_declarations_not_restated() -> None:
    """`served` is the initial state and can never be a retirement; every other declared state can."""
    assert "served" not in retiring_states()
    assert retiring_states() == {"superseded", "stale_source"}


# ── 2. refusals about the LIST ──────────────────────────────────────────────────────────────────────────────
def test_an_empty_list_is_refused() -> None:
    conn = _conn()
    with pytest.raises(RetireRefused, match="EMPTY target list"):
        retire(conn, [], state="stale_source", reason="nothing matched", at=AT)


def test_a_duplicate_id_is_refused() -> None:
    conn = _conn()
    _row(conn, "a")
    with pytest.raises(RetireRefused, match="appears twice"):
        retire(conn, ["a", "a"], state="stale_source", reason="dup", at=AT)


def test_a_missing_reason_is_refused() -> None:
    conn = _conn()
    _row(conn, "a")
    with pytest.raises(RetireRefused, match="carries a REASON"):
        retire(conn, ["a"], state="stale_source", reason="   ", at=AT)


def test_a_missing_timestamp_is_refused() -> None:
    conn = _conn()
    _row(conn, "a")
    with pytest.raises(RetireRefused, match="`at` is required"):
        retire(conn, ["a"], state="stale_source", reason="why", at="")


# ── 3. refusals about the STATE ────────────────────────────────────────────────────────────────────────────
def test_served_is_not_a_retiring_state() -> None:
    conn = _conn()
    _row(conn, "a")
    with pytest.raises(RetireRefused, match="not a RETIRING state"):
        retire(conn, ["a"], state="served", reason="un-retire", at=AT)


def test_an_undeclared_state_is_refused() -> None:
    conn = _conn()
    _row(conn, "a")
    with pytest.raises(RetireRefused, match="not a RETIRING state"):
        retire(conn, ["a"], state="archived", reason="invented", at=AT)


# ── 4. refusals about the ROWS ─────────────────────────────────────────────────────────────────────────────
def test_a_row_that_is_not_in_the_store_is_refused() -> None:
    conn = _conn()
    with pytest.raises(RetireRefused, match="is not in the store"):
        retire(conn, ["ghost"], state="stale_source", reason="absent", at=AT)


def test_an_already_retired_row_is_refused_because_the_act_is_NOT_idempotent() -> None:
    conn = _conn()
    _row(conn, "old")
    _row(conn, "new")
    retire(conn, {"old": "new"}, state="superseded", reason="first", at=AT, **_cardinality({"old": ["new"]}))
    with pytest.raises(RetireRefused, match="already 'superseded'"):
        retire(conn, {"old": "new"}, state="superseded", reason="second", at="2026-11-25T00:00:00Z",
               **_cardinality({"old": ["new"]}))
    assert _cell(conn, "old", "superseded_at") == AT  #: the second refusal did not move the timestamp


# ── 5. refusals about the POINTER, which is the provenance claim ───────────────────────────────────────────
def test_superseded_without_a_successor_is_refused() -> None:
    conn = _conn()
    _row(conn, "old")
    with pytest.raises(RetireRefused, match="every target needs a successor"):
        retire(conn, ["old"], state="superseded", reason="no replacement named", at=AT)


def test_stale_source_with_a_successor_is_refused() -> None:
    conn = _conn()
    _row(conn, "old")
    _row(conn, "new")
    with pytest.raises(RetireRefused, match="a successor is a contradiction"):
        retire(conn, {"old": "new"}, state="stale_source", reason="contradictory", at=AT)


def test_a_successor_that_does_not_exist_is_refused() -> None:
    conn = _conn()
    _row(conn, "old")
    with pytest.raises(RetireRefused, match="not in the store"):
        retire(conn, {"old": "never-committed"}, state="superseded", reason="dangling", at=AT,
               **_cardinality({"old": ["never-committed"]}))


def test_a_successor_that_is_itself_retired_is_refused_as_a_DEAD_pointer() -> None:
    conn = _conn()
    _row(conn, "old")
    _row(conn, "mid")
    _row(conn, "leaf")
    retire(conn, {"mid": "leaf"}, state="superseded", reason="mid closed first", at=AT, **_cardinality({"mid": ["leaf"]}))
    with pytest.raises(RetireRefused, match="DEAD pointer"):
        retire(conn, {"old": "mid"}, state="superseded", reason="point at a closed row", at=AT,
               **_cardinality({"old": ["mid"]}))


def test_a_row_may_not_supersede_itself() -> None:
    conn = _conn()
    _row(conn, "loop")
    with pytest.raises(RetireRefused, match="cannot supersede ITSELF"):
        retire(conn, {"loop": "loop"}, state="superseded", reason="self", at=AT, **_cardinality({"loop": ["loop"]}))


# ── 6. ATOMICITY — the property that makes a partial corpus impossible ─────────────────────────────────────
def test_one_bad_row_rolls_back_every_good_row() -> None:
    """A retirement whose outcome depends on where a loop stopped is worse than no retirement at all."""
    conn = _conn()
    _row(conn, "good")
    with pytest.raises(RetireRefused, match="not in the store"):
        retire(conn, ["good", "ghost"], state="stale_source", reason="one absent", at=AT)
    assert _state(conn, "good") == "served"


# ── 7. the RECEIPT is the artifact a later audit reads ──────────────────────────────────────────────────────
def test_the_receipt_is_written_and_reads_back(tmp_path) -> None:
    conn = _conn()
    _row(conn, "old")
    _row(conn, "new")
    out = tmp_path / "receipt.json"
    retire(conn, {"old": "new"}, state="superseded", reason="measured replacement", at=AT, receipt_path=out,
           **_cardinality({"old": ["new"]}))
    back = json.loads(out.read_text(encoding="utf-8"))
    assert back["retired"] == 1
    assert back["rows"][0]["fb_id"] == "old"
    assert back["rows"][0]["superseded_by"] == "new"
    assert back["at"] == AT


# ── 8. THE REPRODUCIBLE RED — before this module the state was UNREACHABLE ──────────────────────────────────
def test_the_state_the_rail_exercised_could_not_be_written_before_this_module() -> None:
    """The defect, made executable: a store can be fully migrated, fully railed, and still hold only `served`.

    This control asserts the shape of BUG-1731 rather than a behaviour: with no writer, every row stays `served`
    no matter what the plan computed. It is kept because a future refactor that removes `retire` must break HERE
    rather than silently returning the codebase to a vocabulary with no act.
    """
    conn = _conn()
    _row(conn, "old")
    _row(conn, "new")
    assert {r[0] for r in conn.execute("SELECT DISTINCT supersede_state FROM fbs")} == {"served"}
    retire(conn, {"old": "new"}, state="superseded", reason="the act exists", at=AT, **_cardinality({"old": ["new"]}))
    assert {r[0] for r in conn.execute("SELECT DISTINCT supersede_state FROM fbs")} == {"served", "superseded"}


# ── 9. BUG-1735: the pointer is DECISIVE, the set is FULL, the overlap is MEASURED ─────────────────────────
#: MEASURED 2026-11-24: 284/284 over-cap clusters re-cut into 2-3 successor parts (283 into 2, 1 into 3, 0 into 1).
#: A single `superseded_by` therefore agreed with the STATE and still misdescribed the world. These controls make the
#: act refuse that shape, so the defect cannot re-enter through a caller that only has a scalar to hand.
def test_a_superseded_retirement_without_a_full_set_is_refused() -> None:
    conn = _conn()
    _row(conn, "old")
    _row(conn, "new")
    ok = _cardinality({"old": ["new"]})
    kwargs = {k: v for k, v in ok.items() if k != "successor_sets"}
    with pytest.raises(RetireRefused, match="name no FULL successor set"):
        retire(conn, {"old": "new"}, state="superseded", reason="scalar only", at=AT, **kwargs)
    assert _state(conn, "old") == "served"  #: refused before a single row moved


def test_a_decisive_pointer_outside_its_own_set_is_refused() -> None:
    conn = _conn()
    _row(conn, "old")
    _row(conn, "new")
    _row(conn, "other")
    with pytest.raises(RetireRefused, match="not a MEMBER of the set"):
        retire(conn, {"old": "new"}, state="superseded", reason="outside its set", at=AT,
               **_cardinality({"old": ["other"]}))


def test_a_decisive_pointer_with_zero_evidence_overlap_is_refused() -> None:
    """The subtler dangling pointer: it points at a ROW that exists, and at no part of the concept."""
    conn = _conn()
    _row(conn, "old")
    _row(conn, "new")
    with pytest.raises(RetireRefused, match="ZERO evidence"):
        retire(conn, {"old": "new"}, state="superseded", reason="no shared evidence", at=AT,
               **_cardinality({"old": ["new"]}, decisive_overlap=0.0))


def test_a_successor_set_member_that_is_not_served_is_refused() -> None:
    conn = _conn()
    _row(conn, "old")
    _row(conn, "new")
    _row(conn, "gone")
    retire(conn, {"gone": "new"}, state="superseded", reason="gone first", at=AT,
           **_cardinality({"gone": ["new"]}))
    with pytest.raises(RetireRefused, match="dead inside a set"):
        retire(conn, {"old": "new"}, state="superseded", reason="set holds a closed row", at=AT,
               **_cardinality({"old": ["new", "gone"]}))


def test_a_retirement_with_no_named_instrument_is_refused() -> None:
    conn = _conn()
    _row(conn, "old")
    _row(conn, "new")
    with pytest.raises(RetireRefused, match="evidence_source"):
        retire(conn, {"old": "new"}, state="superseded", reason="no author", at=AT,
               successor_sets={"old": ["new"]}, overlap={"old": {"new": 1.0}})


def test_the_receipt_names_the_full_set_the_overlap_and_the_instrument(tmp_path) -> None:
    """What a later audit reads: the row's ONE pointer, the THREE parts the concept actually moved into."""
    conn = _conn()
    _row(conn, "old")
    for part in ("p1", "p2", "p3"):
        _row(conn, part)
    out = tmp_path / "receipt.json"
    retire(conn, {"old": "p2"}, state="superseded", reason="re-cut into 3 parts", at=AT, receipt_path=out,
           successor_sets={"old": ["p1", "p2", "p3"]},
           overlap={"old": {"p1": 2.0, "p2": 5.0, "p3": 1.0}}, evidence_source=INSTRUMENT)
    back = json.loads(out.read_text(encoding="utf-8"))
    row = back["rows"][0]
    assert row["superseded_by"] == "p2"                      #: the DECISIVE successor, in the only scalar column
    assert row["successor_set"] == ["p1", "p2", "p3"]        #: the FULL set, in the receipt
    assert row["overlap"] == {"p1": 2.0, "p2": 5.0, "p3": 1.0}
    assert back["evidence_source"] == INSTRUMENT             #: who measured it
    assert _cell(conn, "old", "superseded_by") == "p2"


def test_stale_source_carries_no_cardinality_requirement() -> None:
    """The refusals are SCOPED: a state that says "nothing replaced it" must not demand a successor set."""
    conn = _conn()
    _row(conn, "lonely")
    receipt = retire(conn, ["lonely"], state="stale_source", reason="concept not reproduced", at=AT)
    assert receipt["rows"][0]["successor_set"] == []
