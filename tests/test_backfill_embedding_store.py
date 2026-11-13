"""The backfill's join is positional, so its ONE dangerous assumption must be tested, not trusted.

The cache holds `<offset>.npy` files with no ids in them. The ids come from the S1 checkpoint, and the
pipeline DROPS a segment whose stripped text is empty or shorter than 20 characters before embedding it —
MEASURED on corpus-pass-20261112: 442,840 checkpoint lines, 442,839 embedded segments. A join that ignored
that drop would shift every id after it by one and pair vectors with the wrong texts, invisibly, forever.

So the control is not "does the filter work" but "is our copy of the filter still the pipeline's": if the
constant drifts, the streamed count stops matching the cache's own `total` and the act refuses to write.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import scripts.backfill_embedding_store as B  # noqa: E402


class TestTheFilterIsThePipelines:
    def test_the_dropped_length_is_the_pipeline_s_own_number(self):
        """A silent change to 20 in stage1_5 must FAIL this test, not shift every vector by one."""
        source = (Path(__file__).resolve().parent.parent / "pipeline" / "stage1_5_embed_cluster.py").read_text(
            encoding="utf-8")
        assert f"len(text) < {B.MIN_TEXT_LEN}" in source, (
            f"stage1_5 no longer drops at len(text) < {B.MIN_TEXT_LEN} - the backfill's positional join "
            f"would pair vectors with the wrong segment ids")

    def test_blank_and_short_segments_are_skipped_and_long_ones_are_kept(self, tmp_path, monkeypatch):
        run = "fixture-run"
        checkpoint = tmp_path / "knowledge pipeline" / "stage1_chunk" / run / "checkpoint.jsonl"
        checkpoint.parent.mkdir(parents=True)
        rows = [
            {"segment_id": "kept_1", "text": "x" * 40},
            {"segment_id": "blank", "text": "   "},
            {"segment_id": "short", "text": "too short"},
            {"segment_id": "kept_2", "text": "y" * 20},
        ]
        checkpoint.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
        monkeypatch.setattr(B, "ROOT", tmp_path)
        assert list(B.segment_ids(run)) == ["kept_1", "kept_2"]

    def test_a_missing_checkpoint_is_refused_rather_than_joined_to_nothing(self, tmp_path, monkeypatch):
        monkeypatch.setattr(B, "ROOT", tmp_path)
        try:
            list(B.segment_ids("no-such-run"))
        except SystemExit as exc:
            assert "nothing to join" in str(exc)
        else:  # pragma: no cover - the assertion above is the control
            raise AssertionError("a missing checkpoint must refuse, not yield an empty join")
