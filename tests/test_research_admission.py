"""The store ceiling's ADMISSION side (T-342) — known-answer controls.

WHY THESE CONTROLS AND NOT A HAPPY PATH. Until T-342 the store's declared budget was read by a reading and an executor,
both of which answer "what may LEAVE". Nothing answered "may this go IN", so the one route a person types could spend
the last byte silently — and each body it spent was one a judgement then PROTECTS (D-3344), which is the ratchet. The
controls below pin the four facts that make the gate worth having:

  * the room reading is the budget the `--check` line prints (one `prune_plan`, no second measurement),
  * a refusal is a fact about OUR BUDGET and never about the source — proven on the exception TYPE and on the order of
    events, because the bulk pass catches the base class and writes `defer`/`unreadable`, which for a full store would
    be a lie in an append-only ledger,
  * a licence to EXCEED is judged by the pruner's own `licence()`, so the two doors cannot drift apart, and
  * the walk that spends the budget can be AIMED at one question (BUG-1307), because `rank` restarts at 1 per question.

No control touches the live store: `store_dir`, `index_path` and `settings` all point at tmp, the decisions the licence
is judged against are written into tmp, and the transport is a stub that records what it was asked for and refuses.
"""

from __future__ import annotations

import hashlib
import json
import types
from pathlib import Path
from typing import Any

import pytest
import yaml

from pipeline.acquisition.config import AcquisitionError
from scripts import research_judge_pass, research_prune, research_ref
from scripts.lib import research_refs

CEILING = 200


def _store(tmp_path: Path, bodies: dict[str, bytes]) -> Path:
    """A store on disk: one directory per ref (named by its digest), a body, a meta and an extract."""
    root = tmp_path / "refs"
    root.mkdir(parents=True, exist_ok=True)
    rows = []
    for ref, body in bodies.items():
        refdir = root / ref
        refdir.mkdir(parents=True)
        (refdir / "body").write_bytes(body)
        (refdir / "extract.txt").write_text("extract for " + ref, encoding="utf-8")
        (refdir / "meta.json").write_text(json.dumps({"sha256": ref, "fetched_at": "2026-01-01T00:00:00Z"}),
                                          encoding="utf-8")
        rows.append({"ref": ref, "url": "https://example.invalid/" + ref, "fetched_at": "2026-01-01T00:00:00Z",
                     "bytes": len(body), "http_status": 200, "sha256": ref, "source": "fixture"})
    (tmp_path / "index.jsonl").write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    return root


def _point_at(tmp_path: Path, root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Point the store's ONE set of primitives at a fixture, for the pure reader AND for the door that composes it.

    The door imports the reader's FUNCTIONS by name, but each of those reads `store_dir()`/`index_path()`/`settings()`
    from the reader's own module, so patching the three primitives here is enough for both — and patching the door's
    aliases instead would leave the reader measuring the LIVE store, which is how a control passes while proving
    nothing (the shape the birth-stamp control had before this fixture existed).
    """
    for module in (research_refs, research_ref):
        monkeypatch.setattr(module, "store_dir", lambda: root, raising=False)
        monkeypatch.setattr(module, "index_path", lambda: tmp_path / "index.jsonl", raising=False)
    monkeypatch.setattr(research_refs, "settings",
                        lambda: {"max_body_bytes": CEILING, "max_refs": 10, "prune_order": "oldest_first"})


@pytest.fixture()
def room_to_spare(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """Two 40-byte bodies against a 200-byte ceiling: 120 B of room, a mean of 40 B, so room for THREE more."""
    refs = ["a" * 64, "b" * 64]
    root = _store(tmp_path, {ref: b"x" * 40 for ref in refs})
    _point_at(tmp_path, root, monkeypatch)
    return {"root": root, "index": tmp_path / "index.jsonl", "refs": refs}


@pytest.fixture()
def full(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """The same store with NO byte room left: both bodies are already held and the budget is spent."""
    refs = ["a" * 64, "b" * 64]
    root = _store(tmp_path, {ref: b"x" * 100 for ref in refs})
    _point_at(tmp_path, root, monkeypatch)

    def tripwire(*_args: Any, **_kwargs: Any) -> Any:
        raise AssertionError("a refused admission reached the transport: the ceiling was asked AFTER the spend")

    monkeypatch.setattr(research_ref.net, "download", tripwire)
    return {"root": root, "index": tmp_path / "index.jsonl", "refs": refs}


def test_the_room_reading_is_the_budget_the_check_line_prints(room_to_spare):
    """The admission numbers and the retention numbers come from ONE `prune_plan`, so they cannot disagree."""
    room = research_refs.admission_room(set())
    assert room["room_bytes"] == CEILING - 80
    assert room["room_rows"] == 8
    assert room["mean_body_bytes"] == 40
    assert room["room_bodies"] == 3, "120 B of room at a 40 B mean is three bodies, not four"
    assert room["prunable_refs"] == 2 and room["admit"] is True
    #: the same numbers, handed the plan the renderer already measured — one measurement, two readings
    assert research_refs.admission_room(set(), research_refs.prune_plan(set()))["room_bytes"] == room["room_bytes"]


def test_absent_is_not_zero_when_nothing_has_ever_been_stored(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """`room_bodies` is a MEAN, so an empty store has NO mean — `None`, never 0 (D-2957: absent is not zero)."""
    root = _store(tmp_path, {})
    _point_at(tmp_path, root, monkeypatch)
    room = research_refs.admission_room(set())
    assert room["room_bodies"] is None and room["mean_body_bytes"] == 0
    assert room["room_bytes"] == CEILING and room["admit"] is True, "an empty store with room is not a refusal"


def test_a_store_with_no_byte_room_still_has_row_room(full):
    """Two budgets, not one: byte room can be zero while the row ceiling has eight slots, and only a prune moves bytes."""
    room = research_refs.admission_room(set())
    assert room["room_bytes"] == 0 and room["room_bodies"] == 0 and room["admit"] is False
    assert room["room_rows"] == 8, "the row ceiling is untouched: byte room and row room are different budgets"


def test_a_full_store_refuses_before_the_fetch_and_says_it_is_a_budget_fact(full):
    """THE CENTRAL CONTROL. The refusal must (a) arrive before `net.download`, and (b) blame the budget, not the page."""
    with pytest.raises(research_ref.StoreCeilingRefused) as refusal:
        research_ref.resolve("https://example.invalid/never-fetched")
    message = str(refusal.value)
    assert "budget refusal" in message
    assert "https://example.invalid/never-fetched" in message
    assert "This says NOTHING about" in message
    #: and it is still an `AcquisitionError`, so every caller written before this gate inherits a correct reading
    assert isinstance(refusal.value, AcquisitionError)


def test_an_override_must_name_an_in_effect_decision(full, tmp_path, monkeypatch):
    """A licence to EXCEED is the pruner's licence: same rule, same reader, different flag."""
    decisions = [{"id": "D-9001", "state": "ACTIVE", "title": "fixture"}, {"id": "D-9002", "state": "SUPERSEDED"}]
    path = tmp_path / "decisions.yaml"
    path.write_text(yaml.safe_dump({"decisions": decisions}), encoding="utf-8")
    monkeypatch.setattr(research_prune, "DECISIONS", path)

    with pytest.raises(Exception) as nameless:
        research_ref.admission("https://example.invalid/x", override="because I said so")
    assert "--override names no decision id" in str(nameless.value)

    with pytest.raises(Exception) as absent:
        research_ref.admission("https://example.invalid/x", override="D-9999 because")
    assert "not in the register" in str(absent.value)

    with pytest.raises(Exception) as retired:
        research_ref.admission("https://example.invalid/x", override="D-9002 because")
    assert "not one of" in str(retired.value)

    reading = research_ref.admission("https://example.invalid/x", override="D-9001 because")
    assert reading["admitted"] is True and "OVER the declared ceiling under D-9001" in reading["why"]


def test_a_held_body_is_admitted_for_free_and_a_pruned_one_is_not(full, monkeypatch):
    """A re-resolve of held bytes adds no body and no row; restoring a PRUNED body re-occupies bytes, so it pays.

    THE DISTINCTION IS THE WHOLE RULE. "Held" is not a synonym for "free": a ref whose body was PRUNED has no bytes on
    disk, so restoring it spends budget like a first sighting. Proved in three steps, because a prune is what CREATES
    the room and a one-step control would pass for the wrong reason.
    """
    url = "https://example.invalid/" + full["refs"][0]
    assert "already held" in research_ref.admission(url)["why"]

    (full["root"] / full["refs"][0] / "body").unlink()          # a prune: the room comes back
    assert "inside the declared ceiling" in research_ref.admission(url)["why"], (
        "a pruned body's restore must PAY against the budget, not ride the held-with-its-body exemption")

    survivor = "c" * 64                                        # another body spends the room the prune freed
    (full["root"] / survivor).mkdir(parents=True)
    (full["root"] / survivor / "body").write_bytes(b"z" * 95)
    #: the pre-flight cannot know a body's size, so five bytes of room still "admits"; the SECOND question is the one
    #: that binds, and it is asked after the fetch and before the commit — the bytes are dropped, never written.
    body = b"w" * 100

    def stub(_url: str, scratch: Path, _cfg: Any) -> dict[str, Any]:
        scratch.write_bytes(body)
        return {"sha256": hashlib.sha256(body).hexdigest(), "bytes": len(body), "content_type": "text/plain"}

    monkeypatch.setattr(research_ref, "net", types.SimpleNamespace(download=stub, NetworkRefused=AcquisitionError))
    with pytest.raises(research_ref.StoreCeilingRefused) as oversized:
        research_ref.resolve(url)
    assert "fetched and DROPPED" in str(oversized.value)
    assert not list((full["root"] / ".incoming").glob("*.part")), "the refused bytes were left in the store"
    assert not (full["root"] / hashlib.sha256(body).hexdigest()[:16]).exists(), "a refused body made its directory"


def test_the_bulk_pass_is_aimed_at_one_question(room_to_spare, tmp_path, monkeypatch):
    """BUG-1307: `rank` restarts at 1 per question, so an unaimed walk interleaved three questions into one list."""
    rows = [
        {"candidate_id": "c1", "question": "information retrieval", "rank": 1, "term_hits": 2},
        {"candidate_id": "c2", "question": "information retrieval", "rank": 2, "term_hits": 2},
        {"candidate_id": "c3", "question": "retrieval augmented generation", "rank": 1, "term_hits": 3},
    ]
    candidates = tmp_path / "candidates.jsonl"
    candidates.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    verdicts = tmp_path / "verdicts.jsonl"
    verdicts.write_text("", encoding="utf-8")
    monkeypatch.setattr(research_judge_pass, "verdict_knobs",
                        lambda: {"candidates": str(candidates), "verdicts": str(verdicts)})
    assert [row["candidate_id"] for row in research_judge_pass.unjudged("information retrieval")] == ["c1", "c2"]
    assert [row["candidate_id"] for row in research_judge_pass.unjudged()] == ["c1", "c3", "c2"], (
        "the unaimed reach is every question in rank order — the interleaving BUG-1307 made visible")


def test_two_resolves_never_share_a_scratch_path(full, monkeypatch):
    """BUG-1308: the constant `body.part` made two concurrent resolves write one path and one of them crash."""
    seen: list[str] = []

    def capture(_url: str, scratch: Path, _cfg: Any) -> dict[str, Any]:
        seen.append(str(scratch))
        raise AcquisitionError("fixture refusal")

    monkeypatch.setattr(research_ref, "net", types.SimpleNamespace(download=capture,
                                                                   NetworkRefused=AcquisitionError))
    for _ in range(2):
        with pytest.raises(AcquisitionError):
            research_ref.resolve("https://example.invalid/" + full["refs"][0])
    assert len(seen) == 2 and seen[0] != seen[1], "two resolves shared one scratch path (BUG-1308)"
    assert not list((full["root"] / ".incoming").glob("*.part")), "a failed fetch left a scratch file behind"
