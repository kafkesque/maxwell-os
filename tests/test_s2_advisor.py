"""scripts/s2_advisor.py — the properties that make an ADVISORY cloud judge safe to run beside a live lane.

Four properties, and each one is a claim the file makes about itself:

  1. SOVEREIGNTY: the payload that leaves the box carries no free text — every string is <= `max_label_chars`, and
     there is no field whose value comes from the corpus. This is the one that matters most: it is a property of the
     CODE (one builder, one `_short`), not of an operator remembering to be careful (C3).
  2. IT CANNOT OWN AN IRREVERSIBLE ACT: an unparseable or off-vocabulary answer is UNKNOWN, never HEALTHY, so a
     degraded judge degrades to silence rather than to approval (D-2957).
  3. A TRANSPORT FAULT IS NOT A VERDICT: no key, no network, HTTP error -> UNKNOWN with the reason recorded.
  4. THE SEAT IS BOUNDED: `max_calls_per_run` refuses, and the journal is append-only evidence.
"""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from scripts import s2_advisor as adv  # noqa: E402

CFG = {
    "window_polls": 20,
    "max_label_chars": 40,
    "min_progress_for_verdict": 5,
    "max_calls_per_run": 3,
    "journal": "s2_advisor.jsonl",
    "model": "deepseek-v4-flash",
    "endpoint": "https://example.invalid/v1/chat/completions",
    "secret_store": {"service": "goose", "account": "secrets", "field": "X", "read_timeout_seconds": 1},
    "cadence_seconds": 1800,
    "max_tokens": 400,
    "heartbeat_log": "s2_supervisor.jsonl",
    "request_timeout_seconds": 5,
    "read_timeout_seconds": 1,
    "user_agent": "maxwell-s2-advisor-test/1",
}


def _strings(obj):
    if isinstance(obj, dict):
        for v in obj.values():
            yield from _strings(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _strings(v)
    elif isinstance(obj, str):
        yield obj


def test_payload_carries_no_free_text(tmp_path, monkeypatch):
    """THE SOVEREIGNTY RAIL: build a payload from a rich log and assert nothing in it can be corpus text."""
    monkeypatch.setattr(adv, "run_dir", lambda run_id: tmp_path)
    (tmp_path / "s2_supervisor.jsonl").write_text(
        "\n".join(json.dumps({"at": "t", "attempt": 1, "pid": 7, "ckpt_bytes": 1000 + i, "idle_seconds": 0,
                              "note": "checkpoint advanced", "exit_code": None}) for i in range(30)) + "\n",
        encoding="utf-8",
    )
    (tmp_path / "s2_supervisor.attempt01.log").write_text(
        "  [1/100] 🌐 cluster_1 (3 segs, 2 books) → A PATENTED HEALTH MONITORING DEVICE FOR THE ELDERLY\n"
        "  [2/100] 🌐 cluster_2: NULL/skip (bare)\n"
        "  [3/100] 🌐 cluster_3: summary gated\n",
        encoding="utf-8",
    )
    (tmp_path / "checkpoint.jsonl").write_text('{"a": 1}\n{"a": 2}\n', encoding="utf-8")

    payload = adv.build_payload("corpus-pass-20261112", CFG)
    longest = max((len(s) for s in _strings(payload)), default=0)
    assert longest <= CFG["max_label_chars"], f"a {longest}-char string would have left the box: {list(_strings(payload))}"
    blob = json.dumps(payload).upper()
    for corpus_word in ("PATENTED", "ELDERLY", "MONITORING", "CLUSTER_1"):
        assert corpus_word not in blob, f"corpus text leaked into the payload: {corpus_word}"
    assert payload["records_on_disk"] == 2
    assert payload["events"]["null_skip"] == 1
    assert payload["events"]["summary_gated"] == 1
    assert payload["events"]["extracted"] == 1


def test_window_is_one_attempt_not_history(tmp_path, monkeypatch):
    """A killed invocation's heartbeat rows are history, not health (MEASURED 2026-11-14: they read as 12 stalls)."""
    monkeypatch.setattr(adv, "run_dir", lambda run_id: tmp_path)
    rows = [{"at": "t", "attempt": 1, "pid": 111, "ckpt_bytes": 0, "note": "", "idle_seconds": 30}] * 10
    rows += [{"at": "t", "attempt": 1, "pid": 222, "ckpt_bytes": 500, "note": "checkpoint advanced",
              "idle_seconds": 0}] * 5
    (tmp_path / "s2_supervisor.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    payload = adv.build_payload("r", CFG)
    assert payload["heartbeat_window_polls"] == 5, "the dead attempt's rows must not be counted as this run's health"
    assert payload["polls_since_last_beat"] == 0


@pytest.mark.parametrize("content,expected", [
    ('{"health": "ALARM", "readings": ["null_skip=61.0"], "reason": "x", "next_check_in_minutes": 10}', adv.ALARM),
    ('{"health": "healthy", "readings": [], "reason": "x", "next_check_in_minutes": 30}', adv.HEALTHY),
    ('{"health": "PROBABLY_FINE", "readings": [], "reason": "x"}', adv.UNKNOWN),
    ('not json at all', adv.UNKNOWN),
    ('[]', adv.UNKNOWN),
    ('{"health": "HEALTHY"', adv.UNKNOWN),
])
def test_parse_verdict_never_defaults_to_healthy(content, expected):
    assert adv.parse_verdict(content)["health"] == expected


def test_transport_fault_is_unknown_not_a_verdict(monkeypatch):
    def _boom(*_a, **_k):
        raise OSError("network unreachable")

    monkeypatch.setattr(adv.urllib.request, "urlopen", _boom)
    monkeypatch.setattr("scripts.cloud_balance.api_key", lambda *a, **k: "fake-key")
    verdict, conditions = adv.call_judge({"clusters_done": 1}, CFG)
    assert verdict["health"] == adv.UNKNOWN
    assert conditions.get("transport_error") is True
    assert "OSError" in verdict["reason"]


def test_journal_is_append_only_and_capped(tmp_path, monkeypatch):
    monkeypatch.setattr(adv, "run_dir", lambda run_id: tmp_path)
    (tmp_path / "s2_supervisor.attempt01.log").write_text("  [1/10] x\n", encoding="utf-8")
    journal = tmp_path / "s2_advisor.jsonl"
    adv.journal_append(journal, {"at": "t1", "payload": {"clusters_done": 1}})
    adv.journal_append(journal, {"at": "t2", "payload": {"clusters_done": 2}})
    assert len(journal.read_text(encoding="utf-8").strip().splitlines()) == 2, "the journal must extend, never rewrite"

    cfg = dict(CFG, max_calls_per_run=2)
    for i in range(2):  # fill the cap
        adv.journal_append(journal, {"at": f"f{i}", "payload": {"clusters_done": i}})
    rc = adv.once("r", cfg)
    assert rc == 2, "a spent call cap must refuse, not judge"
    assert len(journal.read_text(encoding="utf-8").strip().splitlines()) == 4, "a refusal must not append a row"


def test_delta_metrics_can_actually_vary(tmp_path, monkeypatch):
    """MEASURED 2026-11-14, first live judgement: `checkpoint_bytes_delta` read 0 ALWAYS.

    The prior row is a JOURNAL row, so its byte count lives under `payload.checkpoint_bytes`; the lookup missed every
    time and a judge was shown a constant. A metric that cannot vary is not a reading — this test is the reason the
    defect cannot come back silently: it asserts the delta CAN be non-zero.
    """
    monkeypatch.setattr(adv, "run_dir", lambda run_id: tmp_path)
    (tmp_path / "s2_supervisor.jsonl").write_text(
        json.dumps({"at": "t", "attempt": 1, "pid": 9, "ckpt_bytes": 5000, "note": "checkpoint advanced",
                    "idle_seconds": 0}) + "\n", encoding="utf-8")
    (tmp_path / "s2_supervisor.attempt01.log").write_text("  [1/10] x\n", encoding="utf-8")
    payload = adv.build_payload("r", CFG, prior={"done": 1, "ckpt_bytes": 4000})
    assert payload["checkpoint_bytes_delta"] == 1000, "the delta must be measured against the prior judgement"


def test_stall_metric_counts_a_trailing_run_not_every_empty_note(tmp_path, monkeypatch):
    """An empty heartbeat note between two beats is NORMAL (the checkpoint grows every 5 clusters). Counting them
    reported 14 of 20 'without progress' on an advancing lane, so the metric is the trailing run since the last beat."""
    monkeypatch.setattr(adv, "run_dir", lambda run_id: tmp_path)
    rows = [{"at": "t", "attempt": 1, "pid": 9, "ckpt_bytes": 100, "note": "checkpoint advanced", "idle_seconds": 0}]
    rows += [{"at": "t", "attempt": 1, "pid": 9, "ckpt_bytes": 100, "note": "", "idle_seconds": 30}] * 3
    (tmp_path / "s2_supervisor.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    (tmp_path / "s2_supervisor.attempt01.log").write_text("  [1/10] x\n", encoding="utf-8")
    payload = adv.build_payload("r", CFG)
    assert payload["polls_since_last_beat"] == 3
    rows.append({"at": "t", "attempt": 1, "pid": 9, "ckpt_bytes": 200, "note": "checkpoint advanced",
                 "idle_seconds": 0})
    (tmp_path / "s2_supervisor.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    assert adv.build_payload("r", CFG)["polls_since_last_beat"] == 0, "a fresh beat resets the stall run"
