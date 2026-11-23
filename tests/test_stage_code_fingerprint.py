"""BUG-614 (D-2801/D-2805/D-2806): pin stamp.stage_code_fingerprint contract.

The helper content-hashes a stage's producing code from a config-owned
``{stage}.fingerprint_files`` list (C12) so an uncommitted edit invalidates a
stale checkpoint fail-closed. It was the highest-risk untested code in the tree —
wired into stage0/0_5/1/1_3/1_5/2/4/5/6 with zero tests. These tests pin:

  1. determinism + 16-hex shape (SHA-256 prefix),
  2. C16 fail-closed on an empty/missing file list,
  3. C16 fail-closed on a missing declared file,
  4. SEMANTIC sensitivity (BUG-1693): a behavioral edit MUST move the fingerprint, but a
     cosmetic edit — a comment, a docstring reword, an `encoding=` argument, whitespace — MUST NOT,
  5. crash-safe write/read round-trip (C6),
  6. legacy no-sidecar checkpoint is allowed to resume (incremental adoption),
  7. a stored-vs-current mismatch is refused fail-closed.
"""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from pipeline import stamp  # noqa: E402


def test_fingerprint_is_deterministic_and_16hex():
    fp1 = stamp.stage_code_fingerprint("stage0")
    fp2 = stamp.stage_code_fingerprint("stage0")
    assert fp1 == fp2
    assert len(fp1) == 16
    assert all(c in "0123456789abcdef" for c in fp1)


def test_refuses_empty_file_list(monkeypatch):
    monkeypatch.setattr(stamp, "_STAGE_CFG", {})
    with pytest.raises(RuntimeError, match="refusing to fingerprint nothing"):
        stamp.stage_code_fingerprint("stage_nonexistent")


def test_refuses_missing_declared_file(monkeypatch):
    monkeypatch.setattr(
        stamp, "_STAGE_CFG",
        {"stage_x": {"fingerprint_files": ["pipeline/this_module_does_not_exist.py"]}},
    )
    with pytest.raises(RuntimeError, match="fingerprint_files entry missing"):
        stamp.stage_code_fingerprint("stage_x")


def test_fingerprint_is_semantic_not_byte(tmp_path, monkeypatch):
    """BUG-1693: a behavioral edit moves the fingerprint; a cosmetic one does NOT.

    Byte hashing false-blocked on every benign edit (the 145-file encoding sweep alone drifted all
    26 sidecars). The fingerprint now tracks the normalized AST: rename a symbol -> moves; add an
    `encoding=` argument, a comment, or a docstring -> does not move.
    """
    mod = tmp_path / "mod.py"
    monkeypatch.setattr(stamp, "_STAGE_CFG", {"stage_y": {"fingerprint_files": [str(mod)]}})

    mod.write_text("x = open(p)\n", encoding="utf-8")
    fp_base = stamp.stage_code_fingerprint("stage_y")

    # cosmetic: an encoding= argument is a no-op on this host and not behavior -> MUST NOT move
    mod.write_text("x = open(p, encoding='utf-8')\n", encoding="utf-8")
    assert stamp.stage_code_fingerprint("stage_y") == fp_base

    # cosmetic: a comment / whitespace / docstring -> MUST NOT move
    mod.write_text('"""reworded"""\nx = open(p, encoding="utf-8")  # note\n', encoding="utf-8")
    assert stamp.stage_code_fingerprint("stage_y") == fp_base

    # behavioral: a changed expression -> MUST move
    mod.write_text("x = open(p, encoding='utf-8').read()\n", encoding="utf-8")
    assert stamp.stage_code_fingerprint("stage_y") != fp_base


def test_write_read_roundtrip(tmp_path):
    ckpt = tmp_path / "checkpoint.jsonl"
    fp = stamp.write_stage_code_fingerprint(ckpt, "stage0")
    assert fp == stamp.stage_code_fingerprint("stage0")
    assert stamp.read_stage_code_fingerprint(ckpt) == fp
    sidecar = stamp.stage_code_fingerprint_path(ckpt)
    assert sidecar.exists()
    assert json.loads(sidecar.read_text(encoding="utf-8"))["stage_key"] == "stage0"


def test_check_allows_legacy_no_sidecar(tmp_path):
    # A pre-BUG-614 checkpoint has no sidecar; resume is allowed unchanged (incremental).
    ckpt = tmp_path / "no_sidecar.jsonl"
    stamp.check_stage_code_fingerprint(ckpt, "stage0")  # must not raise


def test_check_raises_on_mismatch(tmp_path):
    ckpt = tmp_path / "ckpt.jsonl"
    stamp.write_stage_code_fingerprint(ckpt, "stage0")
    sidecar = stamp.stage_code_fingerprint_path(ckpt)
    sidecar.write_text(
        json.dumps({"fingerprint_id": "deadbeefdeadbeef", "stage_key": "stage0"}),
        encoding="utf-8",
    )
    with pytest.raises(RuntimeError, match="code fingerprint mismatch"):
        stamp.check_stage_code_fingerprint(ckpt, "stage0")


def test_sidecar_write_is_content_verified(tmp_path, monkeypatch):
    """R5 2026-11-14: the sidecar writer must verify what it PERSISTED, not what it composed.

    A byte count proves the length, not the content. If the bytes on disk parse to a different
    fingerprint, the honest end state is NO sidecar (absence is a supported state: the check fails
    closed only on a MISMATCH) — never a file nobody can vouch for, and never a raise that would
    turn a bad sidecar into a dead long run.
    """
    from pipeline import io_guard

    def _wrong_payload(path, content, shrink_guard=True, force_shrink=False):
        Path(path).write_text(
            json.dumps({"fingerprint_id": "deadbeefdeadbeef", "stage_key": "stage0"}) + "\n",
            encoding="utf-8",
        )
        return len(content)

    monkeypatch.setattr(io_guard, "safe_write", _wrong_payload)
    ckpt = tmp_path / "ckpt.jsonl"
    fp = stamp.write_stage_code_fingerprint(ckpt, "stage0")
    assert fp == "", "an unverified write must NOT return a fingerprint id"
    assert not stamp.stage_code_fingerprint_path(ckpt).exists(), "the unverifiable sidecar must be removed"
    assert stamp.read_stage_code_fingerprint(ckpt) is None, "no false state may survive"


def test_sidecar_write_failure_is_loud_and_leaves_nothing(tmp_path, monkeypatch, capsys):
    """A failed write is loud and NOT fatal (D2383 reasoning): the run continues with no
    fingerprint, and resume simply cannot refuse on drift — which is louder than pretending."""
    from pipeline import io_guard

    def _boom(path, content, shrink_guard=True, force_shrink=False):
        raise OSError("simulated disk full")

    monkeypatch.setattr(io_guard, "safe_write", _boom)
    ckpt = tmp_path / "ckpt.jsonl"
    assert stamp.write_stage_code_fingerprint(ckpt, "stage0") == ""
    assert not stamp.stage_code_fingerprint_path(ckpt).exists()
    assert "NO code fingerprint" in capsys.readouterr().err


def test_suffix_sidecars_are_distinct_and_do_not_clobber(tmp_path):
    """BUG-1692: two producers on ONE checkpoint keep DISTINCT sidecars.

    stage2_extract owns `.code_fingerprint`; stage2_relabel owns `.relabel_code_fingerprint`.
    Writing one must not clobber the other, and a read/check keyed on one suffix must never see
    the other's sidecar.
    """
    ckpt = tmp_path / "checkpoint.jsonl"
    fp_extract = stamp.write_stage_code_fingerprint(ckpt, "stage2", suffix=".code_fingerprint")
    fp_relabel = stamp.write_stage_code_fingerprint(
        ckpt, "stage2_relabel", suffix=".relabel_code_fingerprint"
    )
    extract_sidecar = stamp.stage_code_fingerprint_path(ckpt, suffix=".code_fingerprint")
    relabel_sidecar = stamp.stage_code_fingerprint_path(ckpt, suffix=".relabel_code_fingerprint")
    assert extract_sidecar.exists() and relabel_sidecar.exists()
    # Both sidecars survive independently: relabel's write did not clobber extract's.
    assert json.loads(extract_sidecar.read_text(encoding="utf-8"))["fingerprint_id"] == fp_extract
    assert json.loads(relabel_sidecar.read_text(encoding="utf-8"))["fingerprint_id"] == fp_relabel
    # Each read/check is keyed on ITS OWN suffix.
    assert stamp.read_stage_code_fingerprint(ckpt, suffix=".code_fingerprint") == fp_extract
    assert stamp.read_stage_code_fingerprint(ckpt, suffix=".relabel_code_fingerprint") == fp_relabel
    stamp.check_stage_code_fingerprint(ckpt, "stage2", suffix=".code_fingerprint")  # no raise
    stamp.check_stage_code_fingerprint(ckpt, "stage2_relabel", suffix=".relabel_code_fingerprint")  # no raise


def test_relabel_check_never_reads_extract_sidecar(tmp_path):
    """BUG-1692 over-refusal guard: a relabel resume check must NOT refuse on extract-code drift.

    Extract's `.code_fingerprint` is deliberately STALE while relabel's own sidecar holds the
    current code; a relabel check keyed on `.relabel_code_fingerprint` must pass (it re-judges
    already-extracted fields, so extract drift is not its concern).
    """
    ckpt = tmp_path / "checkpoint.jsonl"
    stamp.write_stage_code_fingerprint(ckpt, "stage2_relabel", suffix=".relabel_code_fingerprint")
    extract_sidecar = stamp.stage_code_fingerprint_path(ckpt, suffix=".code_fingerprint")
    extract_sidecar.write_text(
        json.dumps({"fingerprint_id": "deadbeefdeadbeef", "stage_key": "stage2"}) + "\n",
        encoding="utf-8",
    )
    stamp.check_stage_code_fingerprint(ckpt, "stage2_relabel", suffix=".relabel_code_fingerprint")  # no raise


def test_relabel_check_refuses_on_own_drift(tmp_path):
    """BUG-1692 under-refusal guard: relabel's OWN sidecar mismatch MUST refuse (BUG-614 class)."""
    ckpt = tmp_path / "checkpoint.jsonl"
    stamp.write_stage_code_fingerprint(ckpt, "stage2_relabel", suffix=".relabel_code_fingerprint")
    relabel_sidecar = stamp.stage_code_fingerprint_path(ckpt, suffix=".relabel_code_fingerprint")
    relabel_sidecar.write_text(
        json.dumps({"fingerprint_id": "deadbeefdeadbeef", "stage_key": "stage2_relabel"}) + "\n",
        encoding="utf-8",
    )
    with pytest.raises(RuntimeError, match="code fingerprint mismatch"):
        stamp.check_stage_code_fingerprint(ckpt, "stage2_relabel", suffix=".relabel_code_fingerprint")
