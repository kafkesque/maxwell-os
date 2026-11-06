"""The primitive_absence producer and the tau it declares (T-335, D-3346) — known-answer controls.

Every control below pins a DEFECT that was measured, not a happy path: a threshold with no separation, a malformed
reading restated as an absence, a time series read as a single fact, and a vector leg that is unavailable but returns
rows anyway. No control touches the DB, the network, or the owner's ledgers.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
import yaml

from pipeline.acquisition import gaps
from pipeline.acquisition import primitive_readings as pr

ROOT = Path(__file__).resolve().parents[1]


def _config(tmp_path: Path, **overrides: Any) -> Path:
    """A full declaration, so a refusal test can remove exactly ONE key and be sure what refused."""
    document = yaml.safe_load((ROOT / "config/acquisition.yaml").read_text(encoding="utf-8"))
    for dotted, value in overrides.items():
        node = document
        parts = dotted.split("__")
        for part in parts[:-1]:
            node = node[part]
        if value is _DELETE:
            del node[parts[-1]]
        else:
            node[parts[-1]] = value
    path = tmp_path / "acquisition.yaml"
    path.write_text(yaml.safe_dump(document, sort_keys=False), encoding="utf-8")
    return path


class _Missing:
    """A sentinel distinct from None: `None` is a legal declaration (an uncalibrated tau), absence is not."""


_DELETE = _Missing()


def _block(tmp_path: Path, tau: float | None = 0.531) -> dict[str, Any]:
    """The knobs a measurement needs, with the ledger and the populations redirected at tmp files."""
    answerable = tmp_path / "answerable.yaml"
    answerable.write_text(yaml.safe_dump({"version": 1, "queries": [{"query": "a"}, {"query": "b"}]}), encoding="utf-8")
    probes = tmp_path / "probes.yaml"
    probes.write_text(yaml.safe_dump({"version": 1, "probes": [{"text": "zzz"}], "quarantined": [{"text": "lorem"}]}),
                      encoding="utf-8")
    source = tmp_path / "runs.jsonl"
    source.write_text(json.dumps({"question": "how does retrieval work"}) + "\n" + json.dumps({"question": "why?"}) + "\n",
                      encoding="utf-8")
    return {
        "readings": tmp_path / "readings.jsonl",
        "tau_value": tau,
        "tau_state": pr.CALIBRATED,
        "calibration": {
            "answerable": {"kind": "golden_queries", "path": str(answerable), "field": "queries[].query"},
            "unanswerable": {"kind": "probes", "path": str(probes), "field": "probes[].text",
                             "quarantined_field": "quarantined[].text"},
            "rule": "midpoint_of_separated_bands",
            "min_separation": 0.02,
            "round_to": 3,
            "receipt": str(tmp_path / "calibration.jsonl"),
        },
        "questions": {"sources": [{"name": "fixture", "kind": "jsonl", "path": str(source), "field": "question"}],
                      "dedupe": "normalised", "top_k": 5, "max_questions": 50},
    }


def test_cosine_is_the_declared_conversion_not_an_estimate():
    """vec0 returns L2 over unit vectors: cosine = 1 - d^2/2. distance 0 is identical, sqrt(2) is orthogonal."""
    assert pr.cosine_of(0.0) == pytest.approx(1.0)
    assert pr.cosine_of(2 ** 0.5) == pytest.approx(0.0, abs=1e-12)
    assert pr.cosine_of(1.0) == pytest.approx(0.5)


def test_normalise_is_the_same_question_as_the_research_lane_means():
    """Two homes for 'the same question' would let one allowance serve two questions (D-3345)."""
    from scripts.lib import research_ask

    for text in ["  How  Does  Retrieval Work ", "RAG", "a\tb\nc", "Ünïcode  WORD"]:
        assert pr.normalise(text) == research_ask.normalise(text)


def test_knobs_refuse_a_declaration_that_does_not_say_what_to_measure(tmp_path):
    """C12/C16: a code default would move the value out of the file no reviewer can see it in."""
    with pytest.raises(pr.AcquisitionError, match="value"):
        pr.knobs(_config(tmp_path, **{"gaps__tau_cosine__value": _DELETE}))
    with pytest.raises(pr.AcquisitionError, match="primitive_questions"):
        pr.knobs(_config(tmp_path, **{"gaps__primitive_questions": _DELETE}))
    with pytest.raises(pr.AcquisitionError, match="rule"):
        pr.knobs(_config(tmp_path, **{"gaps__tau_cosine__calibration__rule": "fit_to_taste"}))


def test_a_population_pointer_resolves_and_quarantined_rows_are_kept_apart(tmp_path):
    """A probe whose label was wrong must be measurable and still excluded from the ceiling."""
    block = _block(tmp_path)
    population = pr._population(block["calibration"]["unanswerable"], None)
    assert population["texts"] == ["zzz"] and population["excluded"] == ["lorem"]
    assert len(population["sha256_16"]) == 16


def test_measure_refuses_rows_that_carry_no_distance(tmp_path, monkeypatch):
    """The FTS-degradation trap: rows without `distance` would read as cosine 0.0, i.e. a maximal absence."""
    import pipeline.retrieve as retrieve

    monkeypatch.setattr(retrieve, "search_vector", lambda conn, q, **kw: [{"name": "fts-only"}])
    with pytest.raises(pr.AcquisitionError, match="distance"):
        pr.measure(None, "anything", 5)
    monkeypatch.setattr(retrieve, "search_vector", lambda conn, q, **kw: [])
    with pytest.raises(pr.AcquisitionError, match="NO row"):
        pr.measure(None, "anything", 5)


def test_calibration_declares_the_midpoint_of_a_band_that_exists(tmp_path, monkeypatch):
    block = _block(tmp_path)
    scores = {"a": 0.56, "b": 0.70, "zzz": 0.51, "lorem": 0.99}
    monkeypatch.setattr(pr, "conditions", lambda: {"stamp": 1})
    monkeypatch.setattr(pr, "measure", lambda conn, q, k: {"cosine": scores[q], "cosine_k": scores[q],
                                                           "cosine_any": scores[q], "rows": 5})
    import pipeline.retrieve as retrieve

    monkeypatch.setattr(retrieve, "get_conn", lambda: None)
    receipt = pr.calibrate(block, write=False)
    assert receipt["verdict"] == pr.CALIBRATED
    assert (receipt["floor"], receipt["ceiling"]) == (0.56, 0.51)
    assert receipt["tau"] == pytest.approx(0.535)
    assert [row["text"] for row in receipt["populations"]["excluded"]] == ["lorem"]


def test_a_quarantined_probe_cannot_move_the_ceiling(tmp_path, monkeypatch):
    """MEASURED 2026-11-06: the 'lorem ipsum' probe scored ABOVE the weakest answerable query and made the
    populations inseparable until its label — not the ruler — was corrected."""
    block = _block(tmp_path)
    scores = {"a": 0.56, "b": 0.70, "zzz": 0.51, "lorem": 0.99}
    monkeypatch.setattr(pr, "conditions", lambda: {"stamp": 1})
    monkeypatch.setattr(pr, "measure", lambda conn, q, k: {"cosine": scores[q], "cosine_k": scores[q],
                                                           "cosine_any": scores[q], "rows": 5})
    import pipeline.retrieve as retrieve

    monkeypatch.setattr(retrieve, "get_conn", lambda: None)
    assert pr.calibrate(block, write=False)["ceiling"] == 0.51


def test_overlapping_populations_declare_nothing(tmp_path, monkeypatch):
    """No separation means no threshold: a midpoint fitted to overlap is a hypothesis wearing a receipt (D-3036)."""
    block = _block(tmp_path)
    scores = {"a": 0.52, "b": 0.70, "zzz": 0.51, "lorem": 0.99}
    monkeypatch.setattr(pr, "conditions", lambda: {"stamp": 1})
    monkeypatch.setattr(pr, "measure", lambda conn, q, k: {"cosine": scores[q], "cosine_k": scores[q],
                                                           "cosine_any": scores[q], "rows": 5})
    import pipeline.retrieve as retrieve

    monkeypatch.setattr(retrieve, "get_conn", lambda: None)
    receipt = pr.calibrate(block, write=False)
    assert receipt["verdict"] == pr.NOT_SEPARATED and receipt["tau"] is None
    assert receipt["separation"] == pytest.approx(0.01)


def test_verify_refuses_a_declared_tau_that_the_band_has_moved_past(tmp_path, monkeypatch):
    """The anti-drift consumer: a value nobody re-derived must go RED, not quietly keep firing."""
    scores = {"a": 0.52, "b": 0.70, "zzz": 0.51, "lorem": 0.99}
    monkeypatch.setattr(pr, "conditions", lambda: {"stamp": 1})
    monkeypatch.setattr(pr, "measure", lambda conn, q, k: {"cosine": scores[q], "cosine_k": scores[q],
                                                           "cosine_any": scores[q], "rows": 5})
    import pipeline.retrieve as retrieve

    monkeypatch.setattr(retrieve, "get_conn", lambda: None)
    result = pr.verify(_block(tmp_path))
    assert not result["ok"]
    assert any("no longer separate" in fault for fault in result["faults"])


def test_read_appends_one_row_per_question_and_skips_unchanged_conditions(tmp_path, monkeypatch):
    """A reading is a measurement AT A TIME; re-measuring under identical conditions would be duplicate history."""
    block = _block(tmp_path)
    seen = {"how does retrieval work": 0.60, "why?": 0.48}
    calls: list[str] = []

    def fake_measure(conn, question, top_k):
        calls.append(question)
        return {"cosine": seen[question], "cosine_k": seen[question] - 0.05, "cosine_any": seen[question],
                "top_k": top_k, "rows": 5, "best_name": "FB-x", "best_status": "PASS", "exists_quarantined": False}

    appended: list[list[str]] = []
    monkeypatch.setattr(pr, "conditions", lambda: {"stamp": "fixed"})
    monkeypatch.setattr(pr, "measure", fake_measure)
    import pipeline.retrieve as retrieve
    from scripts.lib import write_guard

    monkeypatch.setattr(retrieve, "get_conn", lambda: None)
    monkeypatch.setattr(write_guard, "append_lines",
                        lambda path, lines, **kw: appended.append(lines) or "receipt")

    first = pr.read(block, write=True)
    assert first["measured"] == 2 and first["below_tau"] == ["why?"] and first["written"]
    row = json.loads(appended[0][0])
    assert row["cosine"] == 0.60 and row["tau"] == 0.531 and row["conditions"] == {"stamp": "fixed"}
    assert row["query_norm"] == "how does retrieval work"

    block["readings"].write_text("\n".join(appended[0]) + "\n", encoding="utf-8")
    second = pr.read(block, write=True)
    assert second["measured"] == 0 and sorted(second["skipped"]) == ["how does retrieval work", "why?"]
    assert calls == ["how does retrieval work", "why?"]


def test_a_question_that_cannot_be_measured_is_named_not_written(tmp_path, monkeypatch):
    block = _block(tmp_path)
    monkeypatch.setattr(pr, "conditions", lambda: {"stamp": "fixed"})
    import pipeline.retrieve as retrieve
    from scripts.lib import write_guard

    def half(conn, question, top_k):
        if question == "why?":
            raise pr.AcquisitionError("no distance")
        return {"cosine": 0.6, "cosine_k": 0.5, "cosine_any": 0.6, "top_k": top_k, "rows": 5,
                "best_name": "FB-x", "best_status": "PASS", "exists_quarantined": False}

    appended: list[list[str]] = []
    monkeypatch.setattr(pr, "measure", half)
    monkeypatch.setattr(retrieve, "get_conn", lambda: None)
    monkeypatch.setattr(write_guard, "append_lines", lambda path, lines, **kw: appended.append(lines) or "receipt")
    record = pr.read(block, write=True)
    assert record["measured"] == 1 and [row["query"] for row in record["unmeasurable"]] == ["why?"]
    assert len(appended) == 1 and len(appended[0]) == 1


def test_the_reader_takes_the_LATEST_reading_per_question(tmp_path):
    """BUG-1301: every reading ever taken used to count, so a gap that an ingest closed could never retract."""
    ledger = tmp_path / "readings.jsonl"
    ledger.write_text(
        json.dumps({"query": "older question", "cosine": 0.40}) + "\n"
        + json.dumps({"query": "older question", "cosine": 0.70}) + "\n",
        encoding="utf-8",
    )
    found, reading = gaps.primitive_gaps({"gaps": {"tau_cosine": {"value": 0.531, "state": "CALIBRATED"}}}, ledger)
    assert found == [] and reading["state"] == "MEASURED" and reading["readings"] == 1


def test_a_row_with_no_numeric_cosine_is_counted_never_read_as_absence(tmp_path):
    """BUG-1301: `float(row.get('cosine') or 0.0)` turned an unmeasured row into the WORST possible reading."""
    ledger = tmp_path / "readings.jsonl"
    ledger.write_text(
        "not json at all\n"
        + json.dumps({"query": "measured and absent", "cosine": 0.20}) + "\n"
        + json.dumps({"query": "no cosine here"}) + "\n"
        + json.dumps({"cosine": 0.01}) + "\n",
        encoding="utf-8",
    )
    found, reading = gaps.primitive_gaps({"gaps": {"tau_cosine": {"value": 0.531, "state": "CALIBRATED"}}}, ledger)
    assert [gap["query"] for gap in found] == ["measured and absent"]
    assert reading["unreadable"] == 3 and "why" in reading


def test_an_undeclared_tau_refuses_instead_of_measuring_against_zero(tmp_path):
    """BUG-1301: tau defaulted to 0.0, and every cosine is above 0.0 — MEASURED with zero gaps, for ever."""
    ledger = tmp_path / "readings.jsonl"
    ledger.write_text(json.dumps({"query": "q", "cosine": 0.1}) + "\n", encoding="utf-8")
    with pytest.raises(gaps.AcquisitionError, match="tau_cosine.value"):
        gaps.primitive_gaps({"gaps": {"tau_cosine": {"state": "CALIBRATED"}}}, ledger)
    with pytest.raises(gaps.AcquisitionError, match="tau_cosine.value"):
        gaps.primitive_gaps({"gaps": {"tau_cosine": {"value": None}}}, ledger)


def test_a_gap_id_is_the_whole_question_so_two_long_questions_stay_two(tmp_path):
    """BUG-1301: `query[:60]` let two different long questions share one gap_id (D-3345's slug lesson)."""
    ledger = tmp_path / "readings.jsonl"
    long_a = "how does a very long question about retrieval behave when it is truncated at sixty characters A"
    long_b = "how does a very long question about retrieval behave when it is truncated at sixty characters B"
    ledger.write_text(json.dumps({"query": long_a, "cosine": 0.2}) + "\n"
                      + json.dumps({"query": long_b, "cosine": 0.3}) + "\n", encoding="utf-8")
    found, _ = gaps.primitive_gaps({"gaps": {"tau_cosine": {"value": 0.531, "state": "CALIBRATED"}}}, ledger)
    assert len({gap["gap_id"] for gap in found}) == 2
    assert found[0]["trigger"]["cosine"] == 0.2  # worst first


def test_the_declared_reader_and_producer_agree_on_the_declaration():
    """The declaration is the ONE home of the populations, the rule and the ledger path."""
    block = pr.knobs()
    assert block["readings"].name == "primitive_readings.jsonl"
    assert block["calibration"]["rule"] in pr.RULES
    assert (ROOT / str(block["calibration"]["unanswerable"]["path"])).exists()
    assert (ROOT / str(block["calibration"]["answerable"]["path"])).exists()
    assert float(block["calibration"]["min_separation"]) > 0
