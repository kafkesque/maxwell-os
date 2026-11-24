"""tests/test_stage_input_contract_bug1733.py — the seam refuses a substitute, and every refusal names the fault.

BUG-1733 was not "a wrong type was accepted"; it was that a consumer had no way to ASK. So these controls are about
the asking: a contract that accepts anything (an empty one) is refused as a check, a missing key is named rather than
defaulted, and a bool is never read as an int — the specific substitution that made S2's split probe switch itself
off in silence (`c.get("cohesion", 1.0)` reads a MISSING cohesion as a PERFECTLY COHESIVE cluster).
"""
from __future__ import annotations

import json

import pytest

from pipeline.stage_input_contract import ContractRefused, check_file, check_records

NAME = "stage1_5_to_stage2"


def _record(**over: object) -> dict:
    """A record that satisfies the declared contract, so each control can break exactly one fact."""
    rec: dict = {
        "cluster_id": "cluster_1", "segment_ids": ["a", "b"], "size": 2, "is_convergent": True, "is_noise": False,
        "cohesion": 0.91, "source_ids": ["book-a", "book-b"], "source_books": ["Book A", "Book B"],
        "source_diversity": 2, "schema_version": "3.0", "gen_model": "bge-m3",
        "pipeline_commit": "abc1234", "pipeline_run_id": "corpus-pass-20261112", "manifest_hash": "deadbeef",
        "created_at": "2026-11-12T00:00:00Z", "taxonomy_version": "v3",
    }
    rec.update(over)
    return rec


# ── 1. the positive case, so every refusal below is a DIFFERENCE from a passing record ──────────────────────
def test_a_records_that_satisfies_the_contract_passes_and_the_census_counts_the_facts() -> None:
    census = check_records([_record()], NAME)
    assert census["records_checked"] == 1
    assert census["facts_required"] == 16
    assert census["producer"] == "pipeline/stage1_5_embed_cluster.py"


def test_every_record_is_scanned_by_default_not_a_sample() -> None:
    census = check_records([_record(cluster_id=f"cluster_{i}") for i in range(500)], NAME)
    assert census["records_checked"] == 500


# ── 2. a missing fact is NAMED, never defaulted (the split-probe defect) ────────────────────────────────────
def test_a_missing_key_is_refused_and_named() -> None:
    rec = _record()
    del rec["cohesion"]
    with pytest.raises(ContractRefused, match="has NO 'cohesion'"):
        check_records([rec], NAME)


def test_a_missing_provenance_key_is_refused_rather_than_stamped_empty() -> None:
    rec = _record()
    del rec["source_ids"]
    with pytest.raises(ContractRefused, match="has NO 'source_ids'"):
        check_records([rec], NAME)


# ── 3. the type substitutions that actually happened (BUG-1733) ────────────────────────────────────────────
def test_an_int_cluster_id_is_refused() -> None:
    """The instrument emitted `1`; the stage emits `'cluster_1'`, and S2 slices it (line 721)."""
    with pytest.raises(ContractRefused, match="contract says str"):
        check_records([_record(cluster_id=1)], NAME)


def test_a_bool_is_never_read_as_an_int() -> None:
    """`isinstance(True, int)` is True in Python — so the bool check must come FIRST."""
    with pytest.raises(ContractRefused, match="contract says int"):
        check_records([_record(size=True, segment_ids=["a"])], NAME)


def test_an_int_is_never_read_as_a_bool() -> None:
    with pytest.raises(ContractRefused, match="contract says bool"):
        check_records([_record(is_convergent=1)], NAME)


def test_an_int_is_accepted_where_a_number_is_declared() -> None:
    """`number` is the one deliberately wide type: cohesion is a float in practice and 1 would mean cohesion 1.0."""
    assert check_records([_record(cohesion=1)], NAME)["records_checked"] == 1


# ── 4. a size that lies is refused ─────────────────────────────────────────────────────────────────────────
def test_a_declared_size_that_disagrees_with_its_members_is_refused() -> None:
    with pytest.raises(ContractRefused, match="declares size=9 but carries 2"):
        check_records([_record(size=9)], NAME)


# ── 5. the check itself is checked (a contract that accepts anything is not a check) ───────────────────────
def test_an_unknown_contract_name_is_refused() -> None:
    with pytest.raises(ContractRefused, match="no contract named"):
        check_records([_record()], "no_such_seam")


def test_an_absent_file_is_refused_by_name_not_by_a_parse_error(tmp_path) -> None:
    with pytest.raises(ContractRefused, match="does not exist"):
        check_file(tmp_path / "missing.jsonl", NAME)


def test_malformed_json_names_the_line(tmp_path) -> None:
    bad = tmp_path / "bad.jsonl"
    bad.write_text('{"cluster_id": "cluster_1"}\n{not json}\n', encoding="utf-8")
    with pytest.raises(ContractRefused, match="line 2 is not JSON"):
        check_file(bad, NAME)


def test_at_most_five_offenders_are_reported_because_the_second_is_never_the_interesting_one() -> None:
    with pytest.raises(ContractRefused) as exc:
        check_records([_record(cluster_id=i) for i in range(50)], NAME)
    assert str(exc.value).count("record #") <= 6  # 5 named faults + the prefix mention


# ── 6. THE TWO LIVE READINGS, in opposite directions ──────────────────────────────────────────────────────
def test_the_tree_s_own_s1_5_artifact_satisfies_the_contract() -> None:
    """If this ever fails, FT-1's first step cannot run — so the contract must be proven against the real file."""
    from pathlib import Path

    real = Path("knowledge pipeline/stage1_5_embed_cluster/corpus-pass-20261112/checkpoint.jsonl")
    if not real.exists():
        pytest.skip("the corpus-pass-20261112 S1.5 checkpoint is not in this checkout")
    census = check_file(real, NAME)
    assert census["records_checked"] > 1000


def test_an_instrument_emission_is_refused(tmp_path) -> None:
    """THE RED: the shape tools/measure_s15_recluster_cost.py --emit produced (BUG-1733), made synthetic."""
    emitted = tmp_path / "recluster.jsonl"
    emitted.write_text(json.dumps({"book_of": {}, "cluster_id": 1, "is_convergent": False, "segment_ids": [],
                                   "size": 0, "source_diversity": 1}) + "\n", encoding="utf-8")
    with pytest.raises(ContractRefused, match="does not satisfy"):
        check_file(emitted, NAME)
