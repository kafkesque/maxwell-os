"""BUG-1693: pin the SEMANTIC fingerprint's edit matrix — the durable-fix reliability proof.

The fingerprint must separate a BENIGN code edit (comment, docstring, whitespace, an `encoding=`
argument) from a SUBSTANTIVE one (a changed prompt/schema/model/constant/logic). The A/B over these
classes (temp/ab_fingerprint_mechanisms.py) chose semantic-AST over byte hashing: byte scored 4
false-blocks / 0 false-pass; semantic AST scored 0 / 0. These tests lock that contract in.

A false-block is a benign edit that moves the fingerprint (blocks a valid resume — the BUG-1693 pain).
A false-pass is a substantive edit that does NOT move it (resumes stale code — the C16 hazard).
"""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from pipeline import stamp  # noqa: E402

# name -> (before_source, after_source). Each is valid Python; the edit is the ONLY difference.
BENIGN = {
    "encoding_kwarg": ("x = open(p)\n", "x = open(p, encoding='utf-8')\n"),
    "comment": ("x = 1\n", "x = 1  # a benign note\n"),
    "docstring": ('def f():\n    """a"""\n    return 1\n', 'def f():\n    """a reworded docstring"""\n    return 1\n'),
    "whitespace": ("x=1\ny=2\n", "x = 1\n\ny = 2\n"),
}
SUBSTANTIVE = {
    "prompt_text": ('S = "old prompt"\n', 'S = "new prompt"\n'),
    "schema_key": ('d = {"author": 1}\n', 'd = {"writer": 1}\n'),
    "model": ('M = "model-a"\n', 'M = "model-b"\n'),
    "window": ("W = 1500\n", "W = 2000\n"),
    "logic": ("t = t[:5]\n", "t = t[:5].strip()\n"),
}


def _fp_after(tmp_path, monkeypatch, source: str) -> str:
    mod = tmp_path / "mod.py"
    mod.write_text(source, encoding="utf-8")
    monkeypatch.setattr(stamp, "_STAGE_CFG", {"s": {"fingerprint_files": [str(mod)]}})
    return stamp.stage_code_fingerprint("s")


@pytest.mark.parametrize("name,pair", list(BENIGN.items()), ids=list(BENIGN))
def test_benign_edit_does_not_move_fingerprint(tmp_path, monkeypatch, name, pair):
    before, after = pair
    monkeypatch.setattr(stamp, "_STAGE_CFG", {"s": {"fingerprint_files": [str(tmp_path / "mod.py")]}})
    assert _fp_after(tmp_path, monkeypatch, before) == _fp_after(tmp_path, monkeypatch, after), (
        f"benign edit {name!r} moved the fingerprint — a FALSE-BLOCK"
    )


@pytest.mark.parametrize("name,pair", list(SUBSTANTIVE.items()), ids=list(SUBSTANTIVE))
def test_substantive_edit_moves_fingerprint(tmp_path, monkeypatch, name, pair):
    before, after = pair
    monkeypatch.setattr(stamp, "_STAGE_CFG", {"s": {"fingerprint_files": [str(tmp_path / "mod.py")]}})
    assert _fp_after(tmp_path, monkeypatch, before) != _fp_after(tmp_path, monkeypatch, after), (
        f"substantive edit {name!r} did NOT move the fingerprint — a FALSE-PASS"
    )


def test_non_python_file_falls_back_to_bytes(tmp_path, monkeypatch):
    """A declared non-Python fingerprint file (e.g. stage4's config YAML) hashes raw bytes."""
    yml = tmp_path / "cfg.yaml"
    monkeypatch.setattr(stamp, "_STAGE_CFG", {"s": {"fingerprint_files": [str(yml)]}})
    yml.write_text("a: 1\n", encoding="utf-8")
    fp_a = stamp.stage_code_fingerprint("s")
    yml.write_text("a:  1\n", encoding="utf-8")  # whitespace change in YAML IS semantic
    fp_b = stamp.stage_code_fingerprint("s")
    assert fp_a != fp_b
