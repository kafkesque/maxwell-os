"""The retention pruner and the birth-stamp it rests on (T-339, D-3347) — known-answer controls.

Both controls below pin a decision rather than a happy path: a ROW-count breach must plan NOTHING (a body prune can
never lower a row count, and a plan that tried would empty the store to satisfy a number it cannot move), and
`fetched_at` must be the BIRTH of a ref so `prune_order: oldest_first` is not defeatable by touching one (BUG-1297).

No control touches the live store: `store_dir`/`index_path` point at tmp, the deletions go through a stub, and the
resolve control hashes fixture bytes.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import pytest

from scripts import research_prune, research_ref
from scripts.lib import research_refs, write_guard


def _store(tmp_path: Path, bodies: dict[str, bytes], fetched: dict[str, str]) -> Path:
    """A store on disk: one directory per ref (named by its digest), a body, a meta and an extract."""
    root = tmp_path / "refs"
    rows = []
    for digest, body in bodies.items():
        ref = digest
        refdir = root / ref
        refdir.mkdir(parents=True)
        (refdir / "body").write_bytes(body)
        (refdir / "extract.txt").write_text("extract for " + ref, encoding="utf-8")
        (refdir / "meta.json").write_text(json.dumps({"sha256": ref, "fetched_at": fetched[ref]}), encoding="utf-8")
        rows.append({"ref": ref, "url": "https://example.invalid/" + ref, "fetched_at": fetched[ref], "bytes": len(body),
                     "http_status": 200, "sha256": ref, "source": "fixture"})
    (tmp_path / "index.jsonl").write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    return root


@pytest.fixture()
def fixture_store(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """Two refs, 100 B each, a ceiling of 150 B: exactly one body has to go, and it must be the older one."""
    old, new = "a" * 64, "b" * 64
    root = _store(tmp_path, {old: b"x" * 100, new: b"y" * 100},
                  {old: "2026-01-01T00:00:00Z", new: "2026-02-01T00:00:00Z"})
    monkeypatch.setattr(research_refs, "store_dir", lambda: root)
    monkeypatch.setattr(research_refs, "index_path", lambda: tmp_path / "index.jsonl")
    monkeypatch.setattr(research_refs, "settings",
                        lambda: {"max_body_bytes": 150, "max_refs": 250, "prune_order": "oldest_first"})
    monkeypatch.setattr(research_prune, "store_dir", lambda: root)
    return {"root": root, "old": old, "new": new}


def test_the_plan_drops_the_oldest_body_and_stops_at_the_ceiling(fixture_store):
    plan = research_refs.prune_plan(set())
    assert [entry["ref"] for entry in plan["entries"]] == [fixture_store["old"]]
    assert plan["freed_bytes"] == 100 and plan["problems"]


def test_a_protected_body_is_never_planned_and_the_citation_rule_wins(fixture_store):
    plan = research_refs.prune_plan({fixture_store["old"], fixture_store["new"]})
    assert plan["entries"] == []
    assert "NO PRUNABLE REF" in str(plan["refusal"])


def test_a_ref_count_breach_plans_nothing_because_a_body_prune_cannot_lower_a_row_count(tmp_path, monkeypatch):
    """The defect D-3347 removed: `len(rows) <= max_refs` was a stop condition a body prune can never satisfy, so a
    store one row over its ceiling would have planned EVERY prunable body and still been over."""
    old, new = "a" * 64, "b" * 64
    root = _store(tmp_path, {old: b"x" * 100, new: b"y" * 100},
                  {old: "2026-01-01T00:00:00Z", new: "2026-02-01T00:00:00Z"})
    monkeypatch.setattr(research_refs, "store_dir", lambda: root)
    monkeypatch.setattr(research_refs, "index_path", lambda: tmp_path / "index.jsonl")
    monkeypatch.setattr(research_refs, "settings",
                        lambda: {"max_body_bytes": 10_000_000, "max_refs": 1, "prune_order": "oldest_first"})
    plan = research_refs.prune_plan(set())
    assert plan["entries"] == []
    assert any("NO PRUNE CAN LOWER A ROW COUNT" in problem for problem in plan["problems"])


def test_apply_drops_only_the_body_and_leaves_every_citation_in_place(fixture_store, monkeypatch):
    """A pruned ref is still a citation: index row, meta and extract stay (D-3327/D-2957)."""
    deleted: list[Path] = []

    def stub(path, reason, no_confirm=False):
        deleted.append(Path(path))
        Path(path).unlink()

    monkeypatch.setattr(research_prune.safe_delete, "backup_then_delete", stub)
    monkeypatch.setattr(research_prune, "protection", lambda: set())
    plan = research_prune.plan_reading()
    reading = research_prune.apply_plan(plan, because="D-3347 clause 4")
    ref = fixture_store["old"]
    assert deleted == [fixture_store["root"] / ref / "body"]
    assert [row["outcome"] for row in reading["rows"]] == ["pruned"]
    assert reading["bytes_after"] == 100 and reading["freed_bytes"] == 100 and not reading["still_over"]
    assert (fixture_store["root"] / ref / "meta.json").exists()
    assert (fixture_store["root"] / ref / "extract.txt").exists()
    assert len(research_refs.load_index()) == 2


def test_a_delete_rail_refusal_stops_the_act_and_is_recorded(fixture_store, monkeypatch):
    def refuse(path, reason, no_confirm=False):
        raise SystemExit(1)

    monkeypatch.setattr(research_prune.safe_delete, "backup_then_delete", refuse)
    monkeypatch.setattr(research_prune, "protection", lambda: set())
    reading = research_prune.apply_plan(research_prune.plan_reading(), because="D-3347 clause 4")
    assert reading["rows"][0]["outcome"] == "refused" and reading["stopped"]
    assert reading["freed_bytes"] == 0


@pytest.mark.parametrize(("because", "expected"), [
    ("no id here", "names no decision id"),
    ("D-9999 because", "not in the register"),
    ("D-2978 because", "not one of"),
])
def test_a_licence_must_name_an_in_effect_decision(because, expected):
    with pytest.raises(Exception) as refusal:
        research_prune.licence(because, ["ACTIVE"])
    assert expected in str(refusal.value)


def test_the_birth_stamp_survives_a_re_resolve(tmp_path, monkeypatch):
    """BUG-1297: `fetched_at` is the BIRTH of the identity; a re-fetch may only add `last_seen_at`."""
    body = b"the same bytes, seen twice"
    digest = hashlib.sha256(body).hexdigest()
    root = tmp_path / "refs"
    root.mkdir()
    index = tmp_path / "index.jsonl"
    monkeypatch.setattr(research_ref, "store_dir", lambda: root)
    monkeypatch.setattr(research_ref, "index_path", lambda: index)
    #: the ledger guard reads through `research_refs`, its own module (ONE home for the path) - point BOTH at the fixture
    monkeypatch.setattr(research_refs, "index_path", lambda: index)
    #: T-342: `resolve` now asks the ADMISSION gate, and that gate measures the store through `research_refs`'
    #: primitives. Without these two lines the control would pass while measuring the LIVE store's bytes and ceilings -
    #: a control that proves the fixture's write path and nothing at all about whether a resolve is allowed to write.
    monkeypatch.setattr(research_refs, "store_dir", lambda: root)
    monkeypatch.setattr(research_refs, "settings",
                        lambda: {"max_body_bytes": 33554432, "max_refs": 250, "prune_order": "oldest_first"})
    def fake_download(url, scratch, cfg):
        scratch.write_bytes(body)
        return {"sha256": digest, "bytes": len(body), "content_type": "text/plain", "url": url}

    monkeypatch.setattr(research_ref.net, "download", fake_download)
    monkeypatch.setattr(write_guard, "write_document",
                        lambda path, text, **kw: Path(path).write_text(text, encoding="utf-8"))

    def fake_append(path, lines, **kw):
        with Path(path).open("a", encoding="utf-8") as handle:
            for line in lines:
                handle.write(line + "\n")
        return "receipt"

    monkeypatch.setattr(write_guard, "append_lines", fake_append)

    first = research_ref.resolve("https://example.invalid/same", source="fixture")
    birth = first["fetched_at"]
    second = research_ref.resolve("https://example.invalid/same", source="fixture")
    assert second["ref"] == first["ref"] == digest[:16]
    assert second["fetched_at"] == birth, "a re-resolve rewrote the birth of an identity (BUG-1297)"
    assert second["last_seen_at"] >= birth
    written = json.loads((root / digest[:16] / "meta.json").read_text(encoding="utf-8"))
    assert written["fetched_at"] == birth
    # the index keeps ONE row for one identity, so the ledger cannot inflate either
    assert len(index.read_text(encoding="utf-8").strip().splitlines()) == 1
