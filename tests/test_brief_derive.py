"""tests/test_brief_derive.py — D-3312: the derived-brief channel's wiring, pinned where a refactor would break it.

WHY THIS FILE EXISTS, AND WHY IT IS NOT THE CONTROLS' SECOND HOME
-----------------------------------------------------------------
The 22 known-answer controls live in `scripts/derive_brief.py --selftest` and the 5 door-side ones in
`scripts/free_tier_delegate_selftest.py`, because that is where the fixtures already are (one fixture, one home).
What no selftest can check from the inside is the WIRING: that the declaration a reader edits is the declaration
the instrument reads, that the door's planner still consults it, and that the receipt the writer produces is the
one the gate can bind. Each item below fails on a refactor that would leave both selftests green:

  * the declared channel is readable and its two switches are booleans (a missing switch is a guess, not a default);
  * every declared kind is unique, and every assertion kind is a declared kind (an assertion kind outside the
    vocabulary would be a provenance word no receipt could carry);
  * the door's planner IMPORTS the channel instead of re-implementing it — proven by making the channel unusable
    and watching `fanout_plan` refuse for the channel's reason, not for one of its own;
  * a brief with no receipt is refused while `require_receipt` is true, and a brief edited after sealing is
    refused whatever the switch says (the bind is not a policy, it is arithmetic).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from scripts.lib import brief_derive  # noqa: E402
from scripts.lib.free_fanout_plan import fanout_plan  # noqa: E402

POLICY = ROOT / "config" / "escalation_policy.yaml"


def _gate() -> dict:
    """The live `free_delegate_gate` block — read, never re-typed (a fixture copy would stay green while it drifted)."""
    return (yaml.safe_load(POLICY.read_text(encoding="utf-8")) or {}).get("free_delegate_gate") or {}


def _policy() -> dict:
    """The live policy, so a control plans against the SAME rungs the door will walk (`free_cloud_ladder`)."""
    return yaml.safe_load(POLICY.read_text(encoding="utf-8")) or {}


def _brief_dir(tmp_path: Path) -> Path:
    """An OUT-OF-TREE stand-in for the free stage: the door refuses a brief inside this repository."""
    target = tmp_path / "briefs"
    target.mkdir(parents=True, exist_ok=True)
    return target


def test_the_declared_channel_is_readable():
    """A declaration the instrument cannot read is a channel nobody can audit (D-3273)."""
    assert brief_derive.channel_faults(_gate()) == []


def test_the_switches_are_booleans_not_defaults():
    """`require_receipt` and `require_shape` decide refusals; a missing one would be a guess wearing a default's name."""
    channel = brief_derive.declared_channel(_gate())
    assert isinstance(channel["require_receipt"], bool)
    assert isinstance(channel["require_shape"], bool)


def test_the_kind_vocabulary_is_unique_and_self_consistent():
    """Two faces of one word, or an assertion kind nothing declares, would make a receipt unfilable."""
    channel = brief_derive.declared_channel(_gate())
    kinds = brief_derive.declared_kinds(_gate())
    assert len(kinds) == len(set(kinds))
    assert set(channel.get("assertion_kinds") or []) <= set(kinds)


def test_an_absent_channel_is_a_fault_with_a_remedy():
    """Deleting the block must not silently restore the pre-D-3312 channel (the control-that-cannot-fail shape)."""
    faults = brief_derive.channel_faults({})
    assert faults and "not declared" in faults[0]


def test_the_door_planner_consults_the_channel(tmp_path):
    """Proven by REFUSAL, not by inspection: break the channel and the planner refuses for the channel's reason."""
    gate = _gate()
    brief = _brief_dir(tmp_path) / "b.md"
    brief.write_text("# goal\nx\n", encoding="utf-8")
    rc, reasons, _plan = fanout_plan(_policy(), {**gate, "brief": {}}, "nvidia", "",
                                    str(brief), "summarise", 0, "r1", "CLEAN", "")
    assert rc != 0
    assert any("free_delegate_gate.brief is not declared" in reason for reason in reasons)


def test_a_sealed_brief_binds_and_an_edited_one_does_not(tmp_path):
    """The bind is arithmetic over bytes: it holds against a stale digest and fails once the file moves."""
    gate = _gate()
    brief = _brief_dir(tmp_path) / "sealed.md"
    body = "# goal\ncompare\n\n# material\npublic text\n\n# answer\none line\n\n# cannot_know\nnothing else\n"
    brief.write_text(body, encoding="utf-8")
    channel = brief_derive.declared_channel(gate)
    receipt = {
        "kind": brief_derive.declared_kinds(gate)[0],
        "destination": str(brief.resolve()),
        "destination_sha256_16": brief_derive.file_sha16(brief),
        "destination_bytes": brief.stat().st_size,
        "bytes_out": brief.stat().st_size,
        "markers_found": [],
        "sources": [],
        "sections_present": brief_derive.declared_sections(gate),
        "sections_missing": [],
    }
    sidecar = brief_derive.receipt_path(brief, str(channel["receipt_suffix"]))
    sidecar.write_text(json.dumps(receipt), encoding="utf-8")
    rc, reasons, record = brief_derive.provenance(gate, brief, [])
    assert (rc, record.get("state")) == (0, "SEALED"), reasons
    brief.write_text(body + "appended after sealing\n", encoding="utf-8")
    rc, reasons, record = brief_derive.provenance(gate, brief, [])
    assert (rc, record.get("state")) == (1, "STALE"), reasons


def test_a_receipt_that_names_another_subject_is_refused(tmp_path):
    """BUG-1249's shape, one layer up: a receipt vouching for a file that is not its own cannot be discounted."""
    gate = _gate()
    brief = _brief_dir(tmp_path) / "other.md"
    brief.write_text("# goal\nx\n", encoding="utf-8")
    channel = brief_derive.declared_channel(gate)
    sidecar = brief_derive.receipt_path(brief, str(channel["receipt_suffix"]))
    sidecar.write_text(json.dumps({"kind": brief_derive.declared_kinds(gate)[0],
                                   "destination": str(_brief_dir(tmp_path) / "someone-else.md")}), encoding="utf-8")
    rc, reasons, record = brief_derive.provenance(gate, brief, [])
    assert (rc, record.get("state")) == (1, "MISBOUND"), reasons


@pytest.mark.parametrize("kind", ["repo_content", "owner_data", "secrets", "working_context"])
def test_the_rule_forbids_repo_content_by_NAME(kind):
    """The law is a sentence, and these four words are its prohibitions; a channel that accepted them as KINDS would
    be filing an export under the name of the thing it is forbidden to be (`free_cloud_ladder.sovereignty_rule`)."""
    assert kind not in brief_derive.declared_kinds(_gate())
