"""tests/test_annotate_fanout.py — the fan-out instrument must never write a guess into an answer key.

WHY THIS FILE EXISTS. `scripts/annotate_fanout.py` turns a model's prose reply into rows of a gold set. Two failure
modes of that conversion are silent and expensive: a TRUNCATED object repaired by guesswork (a fabricated principle
with a plausible shape) and an id-keyed resume that LOSES a bundle whose id carries an `_sNN` suffix (measured
2026-11-24: 2 of 40 bundles carry it, and the first draft of the script rewrote its own seat file 27 % smaller —
`pipeline/io_guard.safe_write`'s shrink guard is what caught it). Both are asserted here rather than trusted.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from annotate_fanout import key_of, objects  # noqa: E402 - the module under test


def test_a_complete_object_is_returned() -> None:
    text = 'prefix {"cluster_id":"cluster_1","principles":[{"name":"A"}]} suffix'
    got = objects(text)
    assert len(got) == 1 and got[0]["principles"][0]["name"] == "A"


def test_a_truncated_object_is_DROPPED_never_repaired() -> None:
    """MEASURED 2026-11-24: `cluster_28353` was cut mid-object by `max_tokens`; a repair would have invented a quote."""
    text = '{"cluster_id":"cluster_1","principles":[{"name":"A","quote":"complete"}]}\n{"cluster_id":"cluster_2","principles":[{"name":"B","quo'
    got = objects(text)
    assert [o["cluster_id"] for o in got] == ["cluster_1"]


def test_a_brace_inside_a_quote_does_not_end_the_object() -> None:
    text = '{"cluster_id":"cluster_1","principles":[{"quote":"use {braces} freely, and \\"quotes\\" too"}]}'
    got = objects(text)
    assert len(got) == 1 and "{braces}" in got[0]["principles"][0]["quote"]


def test_several_objects_on_one_line_are_all_returned() -> None:
    text = '{"cluster_id":"cluster_1","principles":[]}{"cluster_id":"cluster_2","principles":[]}'
    assert [o["cluster_id"] for o in objects(text)] == ["cluster_1", "cluster_2"]


def test_an_object_without_a_cluster_id_is_not_a_row() -> None:
    assert objects('{"principles":[]}') == []


def test_key_of_makes_the_suffixed_bundles_one_key() -> None:
    """The join trap: `cluster_25732_s20` must key to the same bundle as `cluster_25732`."""
    assert key_of("cluster_25732_s20") == key_of("cluster_25732") == "25732"
    assert key_of("cluster_34012_s32") == "34012"
    assert key_of("no-digits") == ""


def test_every_bundle_on_disk_has_a_distinct_key() -> None:
    from annotate_fanout import bundle_files
    files = bundle_files()
    assert len(files) == 40, f"expected the 40 T-383 bundles, found {len(files)}"
    assert "" not in files, "a bundle filename the key cannot parse is a bundle no run will ever request"
