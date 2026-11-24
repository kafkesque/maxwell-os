"""BUG-604: resolve_works() collapses SAME-WORK aliases for diversity counting, leaving identity untouched.

The alias map (config/source_alias_map.yaml) is consumed ONLY by resolve_works(); resolve_source_id /
resolve_source_ids / identity_key must be unchanged (D-3473: identity is content-addressed, never re-keyed
mid-store). These controls prove both the collapse and the non-collapse of a cross-work pair.
"""
from __future__ import annotations

import yaml
from pathlib import Path

from pipeline import book_metadata as bm

_ROOT = Path(__file__).resolve().parent.parent
_CFG = _ROOT / "config" / "source_alias_map.yaml"


def test_alias_collapses_same_work(monkeypatch):
    """Two source_ids that are the SAME work (one aliased to the other) collapse to ONE work."""
    monkeypatch.setattr(bm, "_source_alias_map", lambda: {"B": "A"})
    monkeypatch.setattr(bm, "resolve_source_ids", lambda books: {"A", "B"})
    assert bm.resolve_works(["bookA", "bookB"]) == {"A"}


def test_non_alias_pair_stays_distinct(monkeypatch):
    """A pair that is NOT in the alias map (e.g. Cosmic Trigger I vs III, different volumes) stays TWO works."""
    monkeypatch.setattr(bm, "_source_alias_map", lambda: {})
    monkeypatch.setattr(bm, "resolve_source_ids", lambda books: {"ct1", "ct3"})
    assert bm.resolve_works(["cosmic_trigger_1", "cosmic_trigger_3"]) == {"ct1", "ct3"}


def test_identity_path_untouched(monkeypatch):
    """resolve_source_ids must NOT consult the alias map - aliasing it would re-key stored rows (D-3473)."""
    monkeypatch.setattr(bm, "_source_alias_map", lambda: {"B": "A"})
    # resolve_source_ids is the real function here (not patched): its output must ignore the alias map.
    from pipeline.book_metadata import resolve_source_ids
    # Force a deterministic resolve of two distinct books to two ids, then confirm the SET is not collapsed.
    monkeypatch.setattr(bm, "resolve_source_id", lambda b: {"bookA": "A", "bookB": "B"}.get(b, "?"))
    assert resolve_source_ids(["bookA", "bookB"]) == {"A", "B"}   # identity stays 2


def test_config_shape():
    """The shipped alias map has the audited shape: 62 alias edges, 13 documented cross-work exclusions."""
    d = yaml.safe_load(_CFG.read_text(encoding="utf-8"))
    assert d["decision"] == "BUG-604"
    assert len(d["alias"]) == 62, "expected 62 owner-ratified alias edges"
    assert len(d["excluded_cross_work"]) == 13, "expected 13 cross-work bridges excluded"
    # every alias target must itself be a key or the canonical end (no self-loops)
    for k, v in d["alias"].items():
        assert k != v, f"self-loop alias {k}"
