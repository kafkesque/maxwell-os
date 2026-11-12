"""D-3454: a pen arrival the corpus ALREADY HOLDS is never a placement, and never needs a topic.

WHY THIS FILE EXISTS. The owner asked, twice, why a book that is already converted may still be converted
again - "would it not be more logically straightforward to prevent conversion for books that are already
converted". MEASURED 2026-11-12 on the real pen `education/inbox`: 5 of its 17 files are already read. Two of
the five are BYTE-identical to something the door admitted, so `admitted_bytes` stops them; THREE were
re-downloaded with different bytes, and no byte index can ever see those. The door's own comparison key can,
and the pen lane now asks the door instead of inventing an identity of its own (D-3045/C12).

WHAT IS CONTROLLED HERE, and each control names the defect it would catch:
  1. a held arrival produces NO row                    - the placeholder that would convert a twin (BUG-780)
  2. a held arrival is REPORTED, never silent           - a duplicate that is merely skipped is a duplicate
                                                          nobody can audit (C16)
  3. a held arrival in an UNMAPPED folder is still
     held and not refused-for-a-topic                   - the ordering claim: the door is asked BEFORE the
                                                          owner, because there is nothing to name
  4. a NEW arrival is unaffected                        - a hold that holds everything is not a hold
  5. the key is the DOOR's, not a second spelling       - C12: one comparison key in the repository
"""

from __future__ import annotations

import pathlib
import sys

import yaml

_PROJECT_ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from governance.evidence import derive_library_move_plan as D  # noqa: E402

#: The real admission probe block, so the container probe under test is the one the door uses.
_REAL = yaml.safe_load((_PROJECT_ROOT / "config/ingest_identity_gate.yaml").read_text())
_PROBES = ((_REAL.get("source_library") or {}).get("admission") or {}).get("container_integrity") or {}


def _doc(tmp: pathlib.Path, *, corpus: pathlib.Path, lib: pathlib.Path, pen: pathlib.Path,
         folder_topics: dict | None = None) -> dict:
    """A minimal declaration whose paths are ABSOLUTE, so the reader resolves them without the project root."""
    pen_entry: dict = {"path": str(pen), "admit_to": "books"}
    if folder_topics is not None:
        pen_entry["folder_topics"] = folder_topics
    return {
        "source_library": {
            "roots": [{"id": "books", "path": str(lib), "kinds": ["md", "pdf", "epub"]}],
            "arrangement": {"corpus_home": str(corpus)},
            "placement": {"pens": {"p1": pen_entry}},
            "admission": {"container_integrity": _PROBES},
        }
    }


def _corpus(tmp: pathlib.Path) -> pathlib.Path:
    """A corpus home that MATERIALISES the one domain the controls place into."""
    corpus = tmp / "corpus"
    (corpus / "DOMAIN 6 AI + Computing" / "ai+agents").mkdir(parents=True)
    (corpus / "DOMAIN 9 Elsewhere" / "other").mkdir(parents=True)
    return corpus


def _trees(tmp: pathlib.Path) -> tuple[pathlib.Path, pathlib.Path, pathlib.Path]:
    corpus = _corpus(tmp)
    lib = tmp / "library"
    pen = tmp / "pen"
    (lib / "md").mkdir(parents=True)
    pen.mkdir()
    return corpus, lib, pen


class TestAHeldArrivalIsNeverPlaced:
    def test_a_held_arrival_produces_no_row(self, tmp_path: pathlib.Path) -> None:
        corpus, lib, pen = _trees(tmp_path)
        (corpus / "DOMAIN 6 AI + Computing" / "ai+agents" / "A Work.md").write_text("# already read\n")
        (pen / "A Work.md").write_text("# already read\n")
        doc = _doc(tmp_path, corpus=corpus, lib=lib, pen=pen)
        rows, not_moved, refused, _outside = D.derive_pen(doc, "p1", "DOMAIN 6 AI + Computing", "ai+agents")
        assert rows == [], "a work the corpus already holds must not be placed again"
        assert [r["class"] for r in not_moved] == ["the_work_is_already_held_by_the_corpus"]

    def test_a_held_arrival_is_reported_and_names_the_corpus_file(self, tmp_path: pathlib.Path) -> None:
        corpus, lib, pen = _trees(tmp_path)
        held = corpus / "DOMAIN 6 AI + Computing" / "ai+agents" / "A Work.md"
        held.write_text("# already read\n")
        (pen / "A Work.md").write_text("# already read\n")
        doc = _doc(tmp_path, corpus=corpus, lib=lib, pen=pen)
        _rows, not_moved, _refused, _outside = D.derive_pen(
            doc, "p1", "DOMAIN 6 AI + Computing", "ai+agents")
        assert len(not_moved) == 1, "a held arrival is REPORTED: a silent skip is a duplicate nobody can audit"
        assert not_moved[0]["target"] == str(held), "the report must name WHERE the work already lives"
        assert not_moved[0]["why"], "a class with no reason is a verdict with no evidence"

    def test_a_held_arrival_in_an_unmapped_folder_needs_no_topic(self, tmp_path: pathlib.Path) -> None:
        """THE ORDERING CLAIM: the door is asked first, because there is nothing left for the owner to name."""
        corpus, lib, pen = _trees(tmp_path)
        (corpus / "DOMAIN 6 AI + Computing" / "ai+agents" / "A Work.md").write_text("# already read\n")
        (pen / "unmapped folder").mkdir()
        (pen / "unmapped folder" / "A Work.md").write_text("# already read\n")
        doc = _doc(tmp_path, corpus=corpus, lib=lib, pen=pen,
                   folder_topics={"a mapped folder": ["DOMAIN 6 AI + Computing", "ai+agents"]})
        rows, not_moved, refused, _outside = D.derive_pen(doc, "p1", "", "")
        assert [r.get("class") for r in refused] == [], \
            f"a held arrival must not be refused for a topic it does not need: {refused}"
        assert rows == []
        assert [r["class"] for r in not_moved] == ["the_work_is_already_held_by_the_corpus"]

    def test_a_new_arrival_is_unaffected(self, tmp_path: pathlib.Path) -> None:
        """A hold that holds everything is not a hold."""
        corpus, lib, pen = _trees(tmp_path)
        (pen / "A New Work.md").write_text("# never read\n")
        doc = _doc(tmp_path, corpus=corpus, lib=lib, pen=pen)
        rows, not_moved, _refused, _outside = D.derive_pen(
            doc, "p1", "DOMAIN 6 AI + Computing", "ai+agents")
        assert not_moved == [], "a work the corpus does NOT hold must never be held back"
        assert len(rows) == 1
        assert rows[0]["topic"] == {"domain": "DOMAIN 6 AI + Computing", "subtopic": "ai+agents"}
        assert pathlib.Path(rows[0]["target"]).parent == lib / "md" / "DOMAIN 6 AI + Computing" / "ai+agents"


class TestTwoArrivalsComposingOneTarget:
    """MEASURED 2026-11-12: 2 pairs in the real pen flatten onto one target. A plan that says 166 and applies
    164 is a partial batch discovered by the operator instead of the plan."""

    def test_a_colliding_arrival_is_held_and_the_first_is_not(self, tmp_path: pathlib.Path) -> None:
        corpus, lib, pen = _trees(tmp_path)
        (pen / "a").mkdir()
        (pen / "b").mkdir()
        (pen / "a" / "Same Name.md").write_text("# one\n")
        (pen / "b" / "Same Name.md").write_text("# two\n")
        doc = _doc(tmp_path, corpus=corpus, lib=lib, pen=pen)
        rows, not_moved, _refused, _outside = D.derive_pen(
            doc, "p1", "DOMAIN 6 AI + Computing", "ai+agents")
        assert len(rows) == 1, "exactly ONE of the pair may be a row: the other would be refused mid-batch"
        assert [r["class"] for r in not_moved] == ["two_arrivals_compose_one_target"]
        assert "a" in not_moved[0]["why"] or "b" in not_moved[0]["why"], \
            "the hold must name the OTHER arrival, so the owner can say which one is the work"


class TestTheKeyIsTheDoors:
    def test_the_reader_imports_the_door_key_rather_than_spelling_one(self) -> None:
        """C12: one comparison key in the repository. A second key here would be a second identity (D-3045)."""
        src = (_PROJECT_ROOT / "governance/evidence/derive_library_move_plan.py").read_text()
        assert "from scripts.plan_admission import corpus_index, key_of" in src, \
            "the pen lane must ask the door's own key (scripts.plan_admission.key_of)"
        assert "held_key = key_of(path.stem)" in src, "the hold must be asked by that key, not by a suffix"
        assert "if held_key in held_index:" in src, "the answer must come from the door's index, not a local guess"

    def test_the_door_key_is_the_one_that_resolves_a_real_name(self) -> None:
        """Anchored on a name the pipeline actually carries: piracy noise is stripped, the work is not."""
        from scripts.plan_admission import key_of

        assert key_of("Inference Engineering (Philip Kiely) (z-library.sk, 1lib.sk, z-lib.sk)") \
            == key_of("Inference Engineering (Philip Kiely)")
