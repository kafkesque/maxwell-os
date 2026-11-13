"""BUG-1435 control: the accumulator materialises the readable projections from unioned source_ids.

D-3457 class 2 / D-2646 one-home. The defect: `_apply` unions `source_ids` and bumps
`source_diversity` but leaves `source_books`/`source_authors`/`citation`/`primary_source`
naming the FIRST generation — a row that claims N voices cites one. This control proves the
fix on a 2-source fixture group:

  * after apply, source_diversity == len(source_ids) == len(source_books) == len(source_authors);
  * the citation names every unioned author (its author count == the union);
  * a SECOND apply changes nothing (monotonic + idempotent, A-then-B == B-then-A).

The fixture uses REAL source_ids from the book_metadata.jsonl cache so the re-derivation
(which reads that cache) is exercised end-to-end; the store is an isolated temp SQLite DB
injected via monkeypatch of the accumulator's module-level `DB_PATH` (no live store touched).
"""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

import pytest

from pipeline import evidence_accumulator as ea
from pipeline.book_metadata import (
    build_source_id_index,
    resolve_book_metadata,
    sanitize_source_book,
)

# The columns the accumulator reads (see _load_rows) and writes (see _apply). Rebuilt here so
# the control is self-contained: no live schema is opened.
_SCHEMA: str = """
CREATE TABLE fbs (
    fb_id TEXT PRIMARY KEY,
    name TEXT,
    content_type TEXT,
    concept_key TEXT,
    source_ids TEXT,
    source_diversity INTEGER,
    is_convergent INTEGER,
    origin TEXT,
    source_books TEXT,
    source_authors TEXT,
    citation TEXT,
    primary_source TEXT,
    definition TEXT,
    mechanism TEXT,
    boundary TEXT,
    consequence TEXT,
    application TEXT,
    failure_mode TEXT,
    elaboration TEXT
)
"""


def _pick_two_sources() -> list[tuple[str, str]]:
    """Two distinct real (source_id, source_book) pairs from the metadata cache."""
    # force=True: do not depend on a module-global cache another test may have poisoned
    # (a force-reload while METADATA_PATH is monkeypatched leaves an empty cached dict).
    idx = build_source_id_index(force=True)
    items = sorted(idx.items())
    chosen: list[tuple[str, str]] = []
    for sid, book in items:
        meta = resolve_book_metadata(book)
        author = meta.get("author", "")
        # Pick books with a real (non-sentinel, non-hallucinated) author so the
        # citation author-count assertion is meaningful.
        if author and author != "Unknown Author":
            chosen.append((sid, book))
        if len(chosen) == 2:
            break
    assert len(chosen) == 2, "metadata cache must hold at least two real-author books"
    return chosen


def _row(fb_id: str, name: str, sid: str, book: str) -> dict[str, Any]:
    """One member row in the PRE-fix state: a single-source projection naming one generation."""
    meta = resolve_book_metadata(book)
    clean = sanitize_source_book(book)
    author = meta.get("author", "")
    title = meta.get("title", "") if meta.get("title", "") != "Unknown Title" else clean
    return {
        "fb_id": fb_id,
        "name": name,
        "content_type": "principle",
        "concept_key": "shared_concept",
        "source_ids": json.dumps([sid]),
        "source_diversity": 1,
        "is_convergent": 0,
        "origin": "single_source",
        "source_books": json.dumps([clean]),
        "source_authors": json.dumps([{
            "book": clean, "author": author, "title": meta.get("title", ""), "year": meta.get("year", ""),
        }]),
        "citation": f"{author} ({title})" if author != "Unknown Author" else f"Unknown Author ({clean})",
        "primary_source": json.dumps({"book": clean, "reason": "single source"}),
        "definition": "def", "mechanism": "mech", "boundary": "bound",
        "consequence": "cons", "application": "app", "failure_mode": "fm",
        "elaboration": "elab",
    }


def _load_projection(conn: sqlite3.Connection, fb_id: str) -> dict[str, Any]:
    """Read the columns the fix is allowed to change, for one row."""
    row = conn.execute(
        "SELECT source_ids, source_diversity, source_books, source_authors, citation, "
        "primary_source, is_convergent FROM fbs WHERE fb_id = ?",
        (fb_id,),
    ).fetchone()
    return {
        "source_ids": json.loads(row[0]),
        "source_diversity": row[1],
        "source_books": json.loads(row[2]),
        "source_authors": json.loads(row[3]),
        "citation": row[4],
        "primary_source": json.loads(row[5]),
        "is_convergent": row[6],
    }


def test_accumulator_materialises_projections_and_is_idempotent(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The BUG-1435 control: 2 sources -> all four counts agree, citation names both, 2nd apply is a no-op."""
    sources = _pick_two_sources()
    (sid_a, book_a), (sid_b, book_b) = sources
    author_a = resolve_book_metadata(book_a).get("author", "")
    author_b = resolve_book_metadata(book_b).get("author", "")
    clean_a, clean_b = sanitize_source_book(book_a), sanitize_source_book(book_b)

    db = tmp_path / "fbs.db"
    conn = sqlite3.connect(str(db))
    conn.executescript(_SCHEMA)
    cols = list(_row("a", "Extraction A", sid_a, book_a).keys())
    placeholders = ", ".join("?" for _ in cols)
    insert = f"INSERT INTO fbs ({', '.join(cols)}) VALUES ({placeholders})"
    conn.execute(insert, [_row("a", "Extraction A", sid_a, book_a)[c] for c in cols])
    conn.execute(insert, [_row("b", "Extraction B", sid_b, book_b)[c] for c in cols])
    conn.commit()

    # Point the accumulator at the isolated store (its module-level DB_PATH is the one run() uses).
    monkeypatch.setattr(ea, "DB_PATH", db)
    cfg = ea._config()
    receipt = ea.run("apply", str(tmp_path / "receipt.jsonl"), cfg)

    assert len(receipt) == 1, "the two rows must form exactly one accumulation group"

    proj_a = _load_projection(conn, "a")
    proj_b = _load_projection(conn, "b")

    for proj in (proj_a, proj_b):
        n_ids = len(proj["source_ids"])
        n_books = len(proj["source_books"])
        n_authors = len(proj["source_authors"])
        # The four counts must AGREE (the BUG-1435 control's first clause).
        assert proj["source_diversity"] == n_ids == n_books == n_authors == 2
        # The projections are the UNION of the two sources, materialised from source_ids.
        assert set(proj["source_books"]) == {clean_a, clean_b}
        assert {sa["book"] for sa in proj["source_authors"]} == {clean_a, clean_b}
        # The citation names every unioned author (author count == the union).
        clauses = [c for c in proj["citation"].split("; ") if c]
        assert len(clauses) == 2
        assert author_a in proj["citation"] and author_b in proj["citation"]
        assert proj["is_convergent"] == 1

    # Idempotency: a SECOND apply must change nothing (monotonic, A-then-B == B-then-A).
    snapshot = {fb_id: _load_projection(conn, fb_id) for fb_id in ("a", "b")}
    ea.run("apply", str(tmp_path / "receipt2.jsonl"), cfg)
    for fb_id in ("a", "b"):
        assert _load_projection(conn, fb_id) == snapshot[fb_id], (
            f"second apply changed {fb_id}: not idempotent"
        )

    conn.close()


def test_materialize_preserves_year_when_sanitisation_renames() -> None:
    """BUG-1435 follow-up control: a source whose RAW filename carries the publication year but
    whose SANITISED display name no longer does must STILL resolve its year through materialize.

    The first cut sanitised the book name BEFORE the metadata lookup, so on exactly these rows the
    year was silently lost and `primary_source` regressed from 'earliest publication year (YYYY)' to
    'no year metadata; first source' (MEASURED: 157 real cache rows). This control FAILS on that cut
    and passes on the raw-key lookup — it is the guard the original control lacked (that one asserted
    author COUNTS but never the year, so the regression was invisible).
    """
    idx = build_source_id_index(force=True)
    chosen: tuple[str, str, str] | None = None
    for sid, raw in sorted(idx.items()):
        san = sanitize_source_book(raw)
        if san == raw:
            continue
        y_raw = resolve_book_metadata(raw).get("year", "")
        y_san = resolve_book_metadata(san).get("year", "")
        # A real row where sanitising DROPS the year — the exact defect surface.
        if y_raw and y_san != y_raw:
            chosen = (sid, raw, y_raw)
            break
    assert chosen is not None, "need a real source whose sanitised name drops the year-bearing text"

    sid, raw, year = chosen
    from pipeline.book_metadata import materialize_source_projections

    proj = materialize_source_projections([sid])
    sa = proj["source_authors"][0]
    assert sa["book"] == sanitize_source_book(raw), "display must still be sanitised"
    assert sa["year"] == year, (
        f"year lost through materialisation: {sa['year']!r} != {year!r} for {raw!r}"
    )
