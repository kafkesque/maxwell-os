"""R5 (2026-11-14): every persistent write in S2 verifies ITSELF, not just its byte count.

The deep review of `pipeline/stage2_extract.py` rejected the file on ONE site: the NULL ledger went through
`io_guard.safe_write_jsonl`, which fsyncs and compares the byte and record COUNT on disk but never PARSES what it
wrote. A payload that lands the right number of lines with the wrong content passes that check. The checkpoint and
the segids/gated-ids sidecars already read themselves back (`_write_checkpoint_jsonl`, `_write_verified_json`); the
NULL ledger was the one that did not — and it is the one written for a LATER reader (BUG-1343 prerequisite 1).

These tests pin the two properties the remedy claims, and only those:

  1. a good write round-trips and the file on disk equals the rows offered,
  2. a write that lands DIFFERENT rows RAISES (silence here is the defect being closed),
  3. a write that lands UNPARSEABLE bytes raises with the file named.
"""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from pipeline import stage2_extract  # noqa: E402

ROWS = [{"cluster_id": "c1", "shape": "bare"}, {"cluster_id": "c2", "shape": "cued"}]  # noqa: RUF012


def test_verified_jsonl_roundtrip(tmp_path):
    dest = tmp_path / "null_ledger.jsonl"
    stage2_extract._write_verified_jsonl(dest, ROWS)
    assert dest.exists()
    read_back = stage2_extract.load_jsonl(dest)
    assert read_back == ROWS, "the rows on disk must BE the rows offered"


def test_verified_jsonl_raises_on_content_mismatch(tmp_path, monkeypatch):
    """The count is right and the content is wrong — exactly what a byte-count-only helper cannot catch."""

    def _wrong_rows(path, records, shrink_guard=True, force_shrink=False):
        Path(path).write_text(
            '{"cluster_id": "c1", "shape": "WRONG"}\n{"cluster_id": "c2", "shape": "cued"}\n',
            encoding="utf-8",
        )
        return len(list(records))

    monkeypatch.setattr(stage2_extract, "safe_write_jsonl", _wrong_rows)
    dest = tmp_path / "null_ledger.jsonl"
    with pytest.raises(RuntimeError, match="read-back MISMATCH"):
        stage2_extract._write_verified_jsonl(dest, ROWS)


def test_verified_jsonl_raises_on_unparseable_bytes(tmp_path, monkeypatch):
    def _garbage(path, records, shrink_guard=True, force_shrink=False):
        Path(path).write_text("not json at all\n", encoding="utf-8")
        return 1

    monkeypatch.setattr(stage2_extract, "safe_write_jsonl", _garbage)
    dest = tmp_path / "null_ledger.jsonl"
    with pytest.raises(RuntimeError, match="read-back FAILED"):
        stage2_extract._write_verified_jsonl(dest, ROWS)
