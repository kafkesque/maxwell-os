"""tests/test_evidence_accumulator.py — the cross-batch PROMOTION path, executed.

WHY THIS FILE EXISTS (BUG-1602). `config/decisions.yaml` (D-3457) names
`python3 -m pytest tests/test_evidence_accumulator.py -q` as the verification line for
`pipeline/evidence_accumulator.py` (D-3117 + D-3118), and until now that file did not
exist: pytest collected 0 items. Report mode on the live store yields
`groups=4 would_accumulate=0`, because the store is ONE generation and every candidate
group already carries its final diversity — so the promotion path had never executed a
case that promotes. A layer that can raise a row's tier and has never been seen to do
it is BUILT, not PROVEN, and this repository's whole discipline is the difference.

WHAT IS ASSERTED, and why each assertion is the one that matters:
  1. a two-source group UNIONS and FLIPS is_convergent 0 -> 1 (the promotion itself)
  2. source_ids never SHRINK on re-apply (monotonicity, D-3117) and a second apply is
     byte-identical (idempotence - the apply is a recompute, not an append)
  3. body divergence is REPORTED and never BLOCKS (D-2950/D-3117: a hard body gate
     would reject the exact cross-source re-appearance the layer exists to accumulate)
  4. the content_type guard REFUSES to flip across a type boundary (BUG-959: two rows
     sharing a concept_key but differing in functional ROLE are DISTINCT concepts)
  5. the readable projections are computed over the UNION, never the first member
     (BUG-1435: a row that claims N voices must not name one book)
  6. an unresolvable source_id is ABSENT, never invented (C16)
  7. `_richer` returns a member's OWN value, never a concatenation (D-3117)
  8. a missing config is FAIL-CLOSED (C12/C16)

WHAT THIS FILE DOES NOT DO, stated so it cannot be read as coverage: it does not call
`run()`. `run()` opens `pipeline.pipeline_paths.DB_PATH` with no override, so a test of
it would write the LIVE store. That missing seam is recorded rather than worked around:
the rule under test (`_group_disposition`) and the write (`_apply`) are both reachable
without it, so the promotion is proven here even though the CLI path is not.
"""
from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from pipeline import evidence_accumulator as ea  # noqa: E402

BODY_FIELDS = ("definition", "mechanism", "boundary", "consequence", "application", "failure_mode", "elaboration")


def _cfg(**overrides: object) -> dict:
    """The LIVE accumulate block, with explicit overrides — never a code default (C12)."""
    cfg = dict(ea._config())
    cfg.update(overrides)
    return cfg


def _row(fb_id: str, sources: list[str], *, content_type: str = "principle", name: str = "Claim",
         concept_key: str = "ck-one", diversity: int | None = None, **body: str) -> dict:
    """One stored-row shape, as `_load_rows` yields it."""
    row: dict = {
        "fb_id": fb_id,
        "name": name,
        "content_type": content_type,
        "concept_key": concept_key,
        "source_ids": json.dumps(sorted(sources)),
        "source_diversity": len(set(sources)) if diversity is None else diversity,
        "is_convergent": 0,
        "origin": "convergent",
    }
    for field in BODY_FIELDS:
        row[field] = body.get(field, "")
    return row


def _temp_fbs(rows: list[dict]) -> sqlite3.Connection:
    """A throwaway store carrying only the columns `_apply` writes."""
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    cols = ["fb_id", "name", "content_type", "concept_key", "source_ids", "source_diversity",
            "is_convergent", "source_books", "source_authors", "citation", "primary_source", *BODY_FIELDS]
    names = ", ".join(f'"{c}" TEXT' for c in cols)
    insert_names = ", ".join(f'"{c}"' for c in cols)
    placeholders = ", ".join("?" * len(cols))
    conn.execute(f"CREATE TABLE fbs ({names})")
    for row in rows:
        payload = {c: row.get(c) for c in cols}
        for field in BODY_FIELDS:
            payload[field] = row.get(field) or ""
        conn.execute(f"INSERT INTO fbs ({insert_names}) VALUES ({placeholders})", [payload[c] for c in cols])
    conn.commit()
    return conn


# ── 1 + 2. THE PROMOTION ITSELF, AND ITS MONOTONICITY ─────────────────────────────────────────────
def test_two_sources_union_and_flip_is_convergent() -> None:
    """The whole point of the layer: two single-source rows become one corroborated row."""
    cfg = _cfg()
    members = [_row("fb-a", ["s1"]), _row("fb-b", ["s2"])]
    disp = ea._group_disposition(members, cfg)

    assert disp["source_diversity_after"] == 2, "the union of two single-source rows is diversity 2"
    assert disp["would_flip_is_convergent"] is True, "diversity 2 >= convergent_min_sources must flip the bit"
    assert disp["source_ids_union"] == ["s1", "s2"]


def test_the_flip_is_sensitive_to_its_threshold_and_is_not_vacuously_true() -> None:
    """MUTATION CONTROL. If the assertion above could pass with a broken rule, it proves nothing.

    Raising the declared threshold above the achieved diversity must turn the SAME group's
    flip FALSE. A test that stays green through this is not testing the promotion.
    """
    members = [_row("fb-a", ["s1"]), _row("fb-b", ["s2"])]
    assert ea._group_disposition(members, _cfg())["would_flip_is_convergent"] is True
    assert ea._group_disposition(members, _cfg(convergent_min_sources=3))["would_flip_is_convergent"] is False


def test_apply_is_montonic_and_idempotent() -> None:
    """`source_ids` never shrinks and a second apply writes identical bytes (D-3117)."""
    cfg = _cfg()
    members = [_row("fb-a", ["s1"]), _row("fb-b", ["s1", "s2"], diversity=2)]
    conn = _temp_fbs(members)
    try:
        applied, _ = ea._apply(conn, [(("ck-one", "principle"), members)], cfg)
        conn.commit()
        assert applied == 2
        first = {r["fb_id"]: (r["source_ids"], r["source_diversity"], r["is_convergent"]) for r in conn.execute("SELECT * FROM fbs")}
        assert json.loads(first["fb-a"][0]) == ["s1", "s2"], "the single-source row must GAIN the second voice"
        assert int(first["fb-a"][1]) == 2
        assert int(first["fb-a"][2]) == 1, "the flip must be written, not only reported"

        ea._apply(conn, [(("ck-one", "principle"), members)], cfg)
        conn.commit()
        second = {r["fb_id"]: (r["source_ids"], r["source_diversity"], r["is_convergent"]) for r in conn.execute("SELECT * FROM fbs")}
        assert second == first, "a second apply must be a no-op: recompute is idempotent, never an append"
    finally:
        conn.close()


# ── 2b. THE FULL CLI PATH, AGAINST A FIXTURE STORE (the `db_path` seam) ───────────────────────────
def _fixture_store_file(tmp_path: Path, rows: list[dict]) -> Path:
    """A REAL sqlite file carrying only the columns `_load_rows` and `_apply` touch.

    File-backed on purpose: `run()` opens a path, takes a C13 backup beside it, and self-verifies by
    reading back. None of that is exercised by an in-memory connection.
    """
    path = tmp_path / "fixture.db"
    conn = sqlite3.connect(str(path))
    cols = ["fb_id", "name", "content_type", "concept_key", "source_ids", "source_diversity",
            "is_convergent", "origin", "source_books", "source_authors", "citation",
            "primary_source", *BODY_FIELDS]
    names = ", ".join(f'"{c}"' for c in cols)
    conn.execute(f"CREATE TABLE fbs ({names})")
    for row in rows:
        conn.execute(f"INSERT INTO fbs ({names}) VALUES ({', '.join('?' * len(cols))})",
                     [row.get(c) if c not in BODY_FIELDS else (row.get(c) or "") for c in cols])
    conn.commit()
    conn.close()
    return path


def test_run_apply_through_the_cli_seam_promotes_and_backs_up(tmp_path: Path) -> None:
    """The last unproven inch: `run()` itself, end to end, on a store it did not have to write live.

    Before this seam existed, no test could reach `run()` without writing the SERVING store, which is
    why the promotion could be proven at the rule and the write but never at the command.
    """
    cfg = _cfg()
    store = _fixture_store_file(tmp_path, [_row("fb-a", ["s1"]), _row("fb-b", ["s2"])])

    ea.run("apply", str(tmp_path / "receipt.jsonl"), cfg, db_path=store)

    conn = sqlite3.connect(str(store))
    conn.row_factory = sqlite3.Row
    try:
        got = {r["fb_id"]: r for r in conn.execute("SELECT * FROM fbs")}
    finally:
        conn.close()
    for fb_id in ("fb-a", "fb-b"):
        assert json.loads(got[fb_id]["source_ids"]) == ["s1", "s2"], "both members must carry the union"
        assert int(got[fb_id]["source_diversity"]) == 2
        assert int(got[fb_id]["is_convergent"]) == 1, "the CLI path must write the flip, not only compute it"
    assert list(tmp_path.glob("fixture.db.bak_accumulate_*")), "C13: the apply must leave a backup BESIDE the store"

    # idempotent through the command, not only through `_apply`
    before = {fb: (got[fb]["source_ids"], got[fb]["source_diversity"]) for fb in got}
    ea.run("apply", str(tmp_path / "receipt.jsonl"), cfg, db_path=store)
    conn = sqlite3.connect(str(store))
    conn.row_factory = sqlite3.Row
    try:
        after = {r["fb_id"]: (r["source_ids"], r["source_diversity"]) for r in conn.execute("SELECT * FROM fbs")}
    finally:
        conn.close()
    assert after == before, "a second CLI apply must be a no-op"


def test_report_mode_never_writes_the_fixture_store(tmp_path: Path) -> None:
    """Report is the default and must remain a pure read of the store it is pointed at."""
    cfg = _cfg()
    store = _fixture_store_file(tmp_path, [_row("fb-a", ["s1"]), _row("fb-b", ["s2"])])
    before = store.read_bytes()
    receipt = tmp_path / "receipt.jsonl"
    records = ea.run("report", str(receipt), cfg, db_path=store)
    assert store.read_bytes() == before, "report mode changed the store - it must not"
    assert records and records[0]["would_accumulate"] is True
    assert receipt.is_file(), "report mode must write its receipt (C6)"


def test_report_mode_does_not_rewrite_an_unchanged_receipt(tmp_path: Path) -> None:
    """BUG-1605: a READ must not dirty a tracked artifact.

    Report mode stamped `_ts` into every record and rewrote the receipt unconditionally, so
    `governance/evidence_accumulator_receipt.jsonl` changed bytes on every inspection while saying
    exactly the same thing. A worktree that is dirty by default cannot show a real change.
    """
    cfg = _cfg()
    store = _fixture_store_file(tmp_path, [_row("fb-a", ["s1"]), _row("fb-b", ["s2"])])
    receipt = tmp_path / "receipt.jsonl"
    ea.run("report", str(receipt), cfg, db_path=store)
    first = receipt.read_bytes()
    ea.run("report", str(receipt), cfg, db_path=store)
    assert receipt.read_bytes() == first, "an unchanged measurement must not be rewritten (BUG-1605)"


def test_report_mode_rewrites_the_receipt_when_the_measurement_changes(tmp_path: Path) -> None:
    """The suppression must be a comparison, not a refusal to write - otherwise it is a stale receipt."""
    cfg = _cfg()
    store = _fixture_store_file(tmp_path, [_row("fb-a", ["s1"]), _row("fb-b", ["s2"])])
    receipt = tmp_path / "receipt.jsonl"
    ea.run("report", str(receipt), cfg, db_path=store)
    before = receipt.read_bytes()
    store2_dir = tmp_path / "second"
    store2_dir.mkdir()
    store2 = _fixture_store_file(store2_dir, [
        _row("fb-a", ["s1"]),
        _row("fb-b", ["s2"], definition="Entirely different wording: entropy, closure, second law."),
    ])
    ea.run("report", str(receipt), cfg, db_path=store2)
    assert receipt.read_bytes() != before, "a CHANGED measurement must be written - a stale receipt lies"


# ── 3. DIVERGENCE IS REPORTED, NEVER A BLOCKING REJECT ───────────────────────────────────────────
def test_divergent_bodies_are_reported_and_still_accumulate() -> None:
    """D-3117 phase 0 measured body survival 0%: a hard body gate would reject the layer's own case."""
    cfg = _cfg()
    members = [
        _row("fb-a", ["s1"], definition="A short claim about incentives and effort."),
        _row("fb-b", ["s2"], definition="Completely different wording: entropy, closure, and the second law."),
    ]
    disp = ea._group_disposition(members, cfg)

    assert disp["is_divergent"] is True, "the divergence must be VISIBLE"
    assert disp["would_accumulate"] is True, "and it must NOT block the accumulation"
    assert disp["would_flip_is_convergent"] is True
    assert disp["pairwise"], "the pairwise metrics are the evidence for the divergence verdict"


# ── 4. THE content_type GUARD (BUG-959) ───────────────────────────────────────────────────────────
def test_cross_content_type_never_flips() -> None:
    """Two rows sharing a concept_key but differing in functional ROLE are DISTINCT concepts."""
    cfg = _cfg(is_convergent_scope="principle")
    members = [_row("fb-a", ["s1"], content_type="process_template"), _row("fb-b", ["s2"], content_type="process_template")]
    disp = ea._group_disposition(members, cfg)

    assert disp["source_diversity_after"] == 2, "evidence is content-agnostic and still unions"
    assert disp["would_flip_is_convergent"] is False, "but a non-principle is not relabelled under a principle scope"


# ── 5 + 6. THE PROJECTIONS FOLLOW THE UNION, AND NEVER FABRICATE ──────────────────────────────────
def test_projections_are_computed_over_the_union_not_the_first_member() -> None:
    """BUG-1435: a row that claims N voices must not name one book."""
    cfg = _cfg()
    fake = ["ffffffffffffffff", "eeeeeeeeeeeeeeee"]
    members = [_row("fb-a", [fake[0]]), _row("fb-b", [fake[1]])]
    disp = ea._group_disposition(members, cfg)

    unresolved = disp["projections"]["unresolved"]
    assert sorted(unresolved) == sorted(fake), "the projection must SEE both ids - over the union, never member[0]"


def test_unresolvable_source_id_is_absent_never_invented() -> None:
    """C16: an unmaterialisable value is ABSENT, never invented."""
    cfg = _cfg()
    disp = ea._group_disposition([_row("fb-a", ["ffffffffffffffff"]), _row("fb-b", ["s2"])], cfg)

    assert disp["projections"]["source_books"] == [], "a book not in the metadata index must not be named"
    assert "ffffffffffffffff" in disp["projections"]["unresolved"]


# ── 7. THE BODY FILL IS A MEMBER'S OWN VALUE (D-3117) ────────────────────────────────────────────
def test_richer_returns_a_members_own_value_never_a_concatenation() -> None:
    assert ea._richer(["short", "a much longer value"]) == "a much longer value"
    assert ea._richer([None, "", "   "]) is None, "all-empty yields None, never an empty string"
    assert ea._richer(["aaa", "bbb"]) in {"aaa", "bbb"}, "a tie must pick a MEMBER, never a join of both"


def test_fill_never_overwrites_a_non_empty_body_field() -> None:
    """D-2933 rule V: monotonic fill, non-empty beats empty, never overwrite."""
    cfg = _cfg()
    disp = ea._group_disposition(
        [_row("fb-a", ["s1"], definition="kept"), _row("fb-b", ["s2"], definition="")], cfg
    )
    assert disp["fills"]["definition"] == "kept"
    assert disp["would_accumulate"] is True, "an empty field being fillable is itself an accumulation"


# ── 8. THE TWO THRESHOLDS MUST AGREE, OR THE DRIFT FIRES HERE (BUG-1602 limb 3) ──────────────────
def test_the_two_convergent_thresholds_cannot_diverge() -> None:
    """ONE RULE, ONE THRESHOLD (D-2646).

    `is_convergent = (|source_ids| >= threshold)` is implemented TWICE: S1.5 reads
    `config/pipeline_config.yaml#stage1_5.min_source_diversity` and this layer reads
    `config/accumulate.yaml#accumulate.convergent_min_sources`. `check_corroboration_bit.py`
    re-derives each row from its own `source_ids` through the FIRST of them, so it is green
    either way - it validates the VALUE, never the WRITER. Nothing joined the two configs
    until this assertion. If they diverge, the same row re-derives to two different bits.
    """
    import yaml

    stage1_5 = yaml.safe_load((ROOT / "config" / "pipeline_config.yaml").read_text(encoding="utf-8"))
    declared = stage1_5["stage1_5"]["min_source_diversity"]
    accumulate = ea._config()["convergent_min_sources"]
    assert accumulate == declared, (
        f"config/accumulate.yaml#convergent_min_sources={accumulate} != "
        f"config/pipeline_config.yaml#stage1_5.min_source_diversity={declared} - two copies of one "
        "threshold, and the parity rail cannot see the disagreement (BUG-1602 limb 3, D-2646)"
    )


# ── 9. FAIL-CLOSED CONFIG ────────────────────────────────────────────────────────────────────────
def test_missing_config_is_fail_closed(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(ea, "CONFIG_PATH", tmp_path / "absent.yaml")
    with pytest.raises(FileNotFoundError):
        ea._config()


def test_config_without_accumulate_block_is_fail_closed(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    path = tmp_path / "wrong.yaml"
    path.write_text("something_else: 1\n", encoding="utf-8")
    monkeypatch.setattr(ea, "CONFIG_PATH", path)
    with pytest.raises(ValueError):
        ea._config()
