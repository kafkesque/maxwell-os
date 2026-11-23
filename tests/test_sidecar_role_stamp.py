"""BUG-1680/BUG-1681 producer-fix controls.

BUG-1681: S4 routed a record into a non-principle sidecar while leaving its
`content_type` as the RAW S2 label — a row the D-2747 router moved from
`principle` to `growth_edge` landed in growth_edges.jsonl still stamped
`principle`, and the D2590 tier (stage6_commit) filtered it out by its OWN
content_type (silent record loss behind a green exclusion counter). The fix
stamps the ROUTED role at the write site (`_stamp_role_sidecar`) and asserts it
on the PERSISTED sidecars (`_assert_sidecar_role_coherence`).

These controls pin the stamp's two behaviours (routed role + closed-vocabulary
authorship, and the D-2938 legacy persist=False rollback) plus the coherence
control that refuses a divergent sidecar (C16: no silent error).
"""
from __future__ import annotations

import json

import pytest

import pipeline.stage4_merge as s4


def test_routed_role_is_stamped_with_deterministic_authorship() -> None:
    """A row the router moved principle -> growth_edge must land stamped growth_edge."""
    rec = {"fb_id": "x", "content_type": "principle"}
    out = s4._stamp_role_sidecar(dict(rec), s4._ROLE_GROWTH_EDGE, "run", "commit")
    assert out["content_type"] == "growth_edge"
    assert out["content_type_source"] == "deterministic"


def test_surviving_s2_label_keeps_the_llm_authorship_stamp() -> None:
    """The router AGREED with S2, so the LLM authored the persisted value."""
    rec = {"fb_id": "x", "content_type": "growth_edge"}
    out = s4._stamp_role_sidecar(dict(rec), s4._ROLE_GROWTH_EDGE, "run", "commit")
    assert out["content_type"] == "growth_edge"
    assert out["content_type_source"] == "llm_extracted_from_source"


def test_legacy_persist_false_keeps_the_raw_label(monkeypatch) -> None:
    """D-2938 rollback: with the persist flag OFF the RAW label is written, never the routed role."""
    monkeypatch.setattr(s4, "_PERSIST_RESOLVED_CONTENT_TYPE", False)
    rec = {"fb_id": "x", "content_type": "principle"}
    out = s4._stamp_role_sidecar(dict(rec), s4._ROLE_GROWTH_EDGE, "run", "commit")
    assert out["content_type"] == "principle"
    assert out["content_type_source"] == "llm_extracted_from_source"


def test_coherence_control_refuses_a_divergent_sidecar_row(monkeypatch, tmp_path) -> None:
    """BUG-1681 CONTROL: a sidecar row whose content_type != its sidecar role must fail the run."""
    monkeypatch.setattr(s4, "_PERSIST_RESOLVED_CONTENT_TYPE", True)
    monkeypatch.setattr(s4, "STAGE4_CHECKPOINT", tmp_path / "checkpoint.jsonl")
    monkeypatch.setattr(s4, "S4_PT_OUTPUT", "process_templates.jsonl")
    monkeypatch.setattr(s4, "S4_PI_OUTPUT", "process_instances.jsonl")
    monkeypatch.setattr(s4, "S4_GE_OUTPUT", "growth_edges.jsonl")
    monkeypatch.setattr(s4, "S4_TI_OUTPUT", "tool_instructions.jsonl")
    (tmp_path / "growth_edges.jsonl").write_text(
        json.dumps({"fb_id": "x", "content_type": "principle"}) + "\n", encoding="utf-8"
    )
    with pytest.raises(RuntimeError, match="BUG-1681 control"):
        s4._assert_sidecar_role_coherence()


def test_coherence_control_accepts_a_conformant_sidecar(monkeypatch, tmp_path) -> None:
    """The control is a no-op when every routed row matches its sidecar role."""
    monkeypatch.setattr(s4, "_PERSIST_RESOLVED_CONTENT_TYPE", True)
    monkeypatch.setattr(s4, "STAGE4_CHECKPOINT", tmp_path / "checkpoint.jsonl")
    monkeypatch.setattr(s4, "S4_PT_OUTPUT", "process_templates.jsonl")
    monkeypatch.setattr(s4, "S4_PI_OUTPUT", "process_instances.jsonl")
    monkeypatch.setattr(s4, "S4_GE_OUTPUT", "growth_edges.jsonl")
    monkeypatch.setattr(s4, "S4_TI_OUTPUT", "tool_instructions.jsonl")
    (tmp_path / "growth_edges.jsonl").write_text(
        json.dumps({"fb_id": "x", "content_type": "growth_edge"}) + "\n", encoding="utf-8"
    )
    s4._assert_sidecar_role_coherence()  # must not raise
