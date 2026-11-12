"""pipeline/adopt_artifact.py — a run id may start MID-pipeline, and the adoption must be provable (T-380).

MEASURED 2026-11-12: `MAXWELL_RUN_ID=<new> python3 pipeline/stage1_chunk.py` exits
"❌ Stage 0 checkpoint not found. Run stage0_convert.py first." — the only ways forward were to re-run
Stage 0 over the whole corpus (hours) or to run in place under the live run id, overwriting the artifact
the served pipeline is keyed to. These controls fix the third way and the refusals around it.
"""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))

from pipeline.adopt_artifact import adopt
from pipeline.pipeline_paths import stage_checkpoint_path
from pipeline.stamp import stage_code_fingerprint_path

SOURCE_BYTES = '{"source_file": "a.md", "output_path": "/tmp/a.md"}\n'


def _write_source(tmp: Path) -> Path:
    src = tmp / "from_run" / "checkpoint.jsonl"
    src.parent.mkdir(parents=True, exist_ok=True)
    src.write_text(SOURCE_BYTES, encoding="utf-8")
    stage_code_fingerprint_path(src).write_text('{"fingerprint_id": "abc", "stage_key": "stage0"}', encoding="utf-8")
    return src


class TestAdoptionCopiesAndProves:
    def test_copies_the_bytes_and_the_fingerprint_sidecar(self, tmp_path):
        src = _write_source(tmp_path)
        dest = tmp_path / "to_run" / "checkpoint.jsonl"
        receipt = adopt(src, dest, from_run="from_run", stage_key="stage0_convert")
        assert dest.read_text(encoding="utf-8") == SOURCE_BYTES
        assert stage_code_fingerprint_path(dest).exists(), "the bytes were produced by THAT code; the sidecar follows"
        assert receipt["adopted_now"] is True
        assert receipt["from_run"] == "from_run"

    def test_writes_a_receipt_naming_the_source_and_its_digest(self, tmp_path):
        src = _write_source(tmp_path)
        dest = tmp_path / "to_run" / "checkpoint.jsonl"
        receipt = adopt(src, dest, from_run="from_run", stage_key="stage0_convert")
        on_disk = json.loads((dest.parent / "adopted_from.json").read_text(encoding="utf-8"))
        assert on_disk == receipt
        assert on_disk["source"] == str(src)
        assert len(on_disk["sha256"]) == 64

    def test_is_idempotent_when_the_destination_already_matches(self, tmp_path):
        src = _write_source(tmp_path)
        dest = tmp_path / "to_run" / "checkpoint.jsonl"
        adopt(src, dest, from_run="from_run", stage_key="stage0_convert")
        second = adopt(src, dest, from_run="from_run", stage_key="stage0_convert")
        assert second["adopted_now"] is False, "a second adoption of the same bytes must be a no-op, not a rewrite"


class TestRefusals:
    def test_refuses_an_absent_source(self, tmp_path):
        with pytest.raises(RuntimeError, match="has no .* output|no checkpoint at"):
            adopt(tmp_path / "nope" / "checkpoint.jsonl", tmp_path / "to" / "checkpoint.jsonl",
                  from_run="nope", stage_key="stage0_convert")

    def test_refuses_an_empty_source(self, tmp_path):
        src = tmp_path / "from_run" / "checkpoint.jsonl"
        src.parent.mkdir(parents=True)
        src.write_text("\n", encoding="utf-8")
        with pytest.raises(RuntimeError, match="empty"):
            adopt(src, tmp_path / "to" / "checkpoint.jsonl", from_run="from_run", stage_key="stage0_convert")

    def test_refuses_to_overwrite_a_different_produced_artifact(self, tmp_path):
        src = _write_source(tmp_path)
        dest = tmp_path / "to_run" / "checkpoint.jsonl"
        dest.parent.mkdir(parents=True)
        dest.write_text('{"source_file": "other.md"}\n', encoding="utf-8")
        with pytest.raises(RuntimeError, match="never overwritten"):
            adopt(src, dest, from_run="from_run", stage_key="stage0_convert")

    def test_cli_refuses_the_current_run_id_as_its_own_source(self):
        from pipeline.adopt_artifact import main
        from pipeline.pipeline_paths import get_run_id
        assert main(["--from-run", get_run_id(), "--stage", "stage0_convert"]) == 2


class TestTheRunIdCanBeAskedAbout:
    """The path must be a FUNCTION of (stage, run), not only a process-global constant."""

    def test_a_foreign_run_id_resolves_to_that_run_s_directory(self):
        current = stage_checkpoint_path("stage0_convert")
        other = stage_checkpoint_path("stage0_convert", "some_other_run")
        assert other.parent.name == "some_other_run"
        assert current.parent.name != "some_other_run"
        assert other.name == current.name

    def test_an_undeclared_stage_key_is_fatal(self):
        with pytest.raises(RuntimeError, match="stages.nope is not declared"):
            stage_checkpoint_path("nope", "any_run")

    def test_reading_a_path_creates_no_directory(self):
        target = stage_checkpoint_path("stage0_convert", "a_run_id_that_must_not_be_created")
        assert not target.parent.exists(), "a read path must not make the directory it names"
