"""build_works.py — the FRBR/LRM levels over the corpus, emitted as PROPOSALS WITH EVIDENCE (D-3628).

WHY THIS EXISTS. The corpus was never grouped. The 2026-11-21 keeper table was built by a throwaway script whose
grouping key was never measured, and when it was (BUG-1699) that key MANUFACTURED works: four different course
lessons collapsed into one "Discovery meeting", with a 135-word skills matrix elected as the complete copy. Then the
FRBR provisional stage measured the opposite failure too: content similarity cannot separate the classes either
(SAME-EXPRESSION 0.000-0.862 vs DIFFERENT 0.032-0.775), and two editions of one book score 0.021.

WHAT THIS MODULE MAY DO. Propose: a work key from DECLARED identity, a duplicate verdict from CONTENT (the only
verdict content is allowed to give), a fragment verdict from containment, and an OWNER case for everything between.
WHAT IT MAY NOT DO. Move, rename, retire or delete anything. `NOT_APPLIED` is part of its output, and its own
election runs only on the classes whose verdict is mechanical (DUPLICATE, FRAGMENT).

THE LEVELS (D-3628), and the one home each is read from:
  WORK          declared identity: (normalize_author, title_key) — the title as PRINTED in the book, from the
                S0.5 cache, cut only at `works.title_key_separators` (colon / em dash). A HYPHEN IS NOT A
                SEPARATOR: BUG-1699's false groups split there, while real subtitle drift splits at the colon.
  EXPRESSION    declared facts: `front_matter_facts` year / edition / edition_ordinal / isbn.
  MANIFESTATION the file: format rank (config/eval_integrity.yaml#keeper_election.format_rank) + path.
  ITEM          the copy; this corpus has one per manifestation.

NOT DONE HERE, ON PURPOSE. `compute_source_id` (D2176) is NOT used as the work key: its `normalize_title` splits on
`[:—–-]`, so it collapses the same hyphenated titles this module exists to keep apart (logged as BUG-1702). Fixing
that function moves PERSISTED ids, which is its own act.
"""

from __future__ import annotations

import functools
import hashlib
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_PROJECT_ROOT))  # D-2646: `scripts/lib` is importable only from the repo root

from pipeline.book_metadata import _unicode_fold, normalize_author  # noqa: E402
from pipeline.conversion_coverage import measure, works_config  # noqa: E402
from pipeline.io_guard import safe_write  # noqa: E402
from pipeline.keeper_election import elect_keeper, format_rank  # noqa: E402
from pipeline.pipeline_paths import BOOKS_DIR, CHECKPOINT_DIR  # noqa: E402
from scripts.detect_same_work_content import _load_config as _detector_config  # noqa: E402
from scripts.detect_same_work_content import front_matter_facts, word_shingles  # noqa: E402
from scripts.lib.text_surface import strip_nonprose  # noqa: E402

METADATA_CACHE: str = "book_metadata.jsonl"
FACTS_WINDOW_CHARS: int = 6000
SCHEMA_VERSION: str = "1.0"

#: The classes this table can emit. Only the first two are mechanical enough to elect a keeper.
CLASSES: tuple[str, ...] = (
    "DUPLICATE",
    "FRAGMENT",
    "EXPRESSION_CANDIDATE",
    "DISTINCT_COLLAPSED_KEY",
    "SINGLETON",
)


def title_key(title: str) -> str:
    """The work-level title key: folded, cut ONLY at a declared separator, punctuation collapsed.

    A hyphen survives on purpose — 'Discovery Meeting-Website' and 'Discovery Meeting-Print' are two
    works, and every key that stripped the hyphen merged them (BUG-1699).
    """
    separators = works_config()["title_key_separators"]
    text = _unicode_fold((title or "").strip().lower())
    cut = len(text)
    for sep in separators:
        pos = text.find(str(sep))
        if pos != -1:
            cut = min(cut, pos)
    text = text[:cut]
    out = "".join(ch if (ch.isalnum() or ch == " ") else " " for ch in text)
    return " ".join(out.split())


def work_key(author: str, title: str) -> str:
    """Stable id for a WORK from declared identity (author + declared title key)."""
    canonical = f"{normalize_author(author)}|{title_key(title)}"
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]


def _read(path: Path, limit: int) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="ignore")[:limit]
    except OSError:
        return ""


@functools.lru_cache(maxsize=4096)
def _shingles(path_str: str) -> frozenset[str]:
    """Word shingles of the non-prose-stripped text, capped like the detector caps them."""
    cfg = _detector_config()
    text = strip_nonprose(_read(Path(path_str), int(works_config()["prose_window_chars"])))
    return frozenset(word_shingles(text, int(cfg["shingle_k"])))


@functools.lru_cache(maxsize=4096)
def _facts(path_str: str) -> dict[str, Any]:
    """The edition facts a book DECLARES in its front matter (D-2957: absence is NULL)."""
    return front_matter_facts(_read(Path(path_str), FACTS_WINDOW_CHARS))


def pair_evidence(path_a: str, path_b: str) -> dict[str, float]:
    """Exact shingle Jaccard and containment between two manifestations."""
    a, b = _shingles(path_a), _shingles(path_b)
    if not a or not b:
        return {"jaccard": 0.0, "containment": 0.0, "measurable": 0.0}
    inter = len(a & b)
    return {"jaccard": inter / len(a | b), "containment": inter / min(len(a), len(b)), "measurable": 1.0}


def classify(members: list[dict[str, Any]]) -> tuple[str, list[dict[str, Any]]]:
    """Classify one work group and return (class, pairwise evidence).

    Mechanical classes (DUPLICATE, FRAGMENT) are the only ones an election may act on. Everything else is
    either an owner case or proof that the KEY is lossy for this group.
    """
    cfg = works_config()
    dup_floor = float(cfg["duplicate_floor"])
    frag_floor = float(cfg["fragment_containment_floor"])
    expr_floor = float(cfg["expression_floor"])

    evidence: list[dict[str, Any]] = []
    for i in range(len(members)):
        for j in range(i + 1, len(members)):
            a, b = members[i], members[j]
            ev = pair_evidence(a["path"], b["path"])
            declared_diff = _declared_difference(a["facts"], b["facts"])
            evidence.append({"a": a["path"], "b": b["path"], **ev, "declared_difference": declared_diff})

    if len(members) < 2:
        return "SINGLETON", evidence
    #: D-3628 / BUG-1706: a DECLARED bibliographic difference is checked FIRST, because content may not overrule it.
    #: This used to sit three rules down, so `all(jaccard >= dup_floor)` returned DUPLICATE *before* anyone looked
    #: at the facts — and MEASURED 2026-11-23 the real corpus had FIVE such groups: 66 files, 35 of them marked
    #: retirable, on copies that declare DIFFERENT ISBNs (Design Is a Job 9781937557041 vs 9781937557058; Atomic
    #: Design 9780998296609 vs 9780998296616). Retiring those is not deduplication, it is silent deletion of a
    #: different EXPRESSION — the exact loss BUG-1699 already cost once. Work identity comes from DECLARED facts;
    #: content is admissible only at the DUPLICATE boundary, which means it may CONFIRM a duplicate and never
    #: manufacture one past a fact that says otherwise.
    if any(e["declared_difference"] for e in evidence):
        return "EXPRESSION_CANDIDATE", evidence
    if all(e["jaccard"] >= dup_floor and e["measurable"] for e in evidence):
        return "DUPLICATE", evidence
    if any(e["containment"] >= frag_floor and e["jaccard"] < dup_floor for e in evidence):
        return "FRAGMENT", evidence
    if any(e["jaccard"] >= expr_floor for e in evidence):
        return "EXPRESSION_CANDIDATE", evidence
    return "DISTINCT_COLLAPSED_KEY", evidence


def _declared_difference(fa: dict[str, Any], fb: dict[str, Any]) -> str:
    """A named declared fact on which two manifestations disagree, or '' (D-2957: absence is not a difference)."""
    for key in ("edition_ordinal", "edition", "isbn"):
        a, b = fa.get(key), fb.get(key)
        if a and b and a != b:
            return f"{key}: {a!r} != {b!r}"
    ay, by = fa.get("year"), fb.get("year")
    if ay and by and ay != by:
        return f"year: {ay} != {by}"
    return ""


def build() -> dict[str, Any]:
    """Group the corpus into FRBR levels and emit the decision table (no writes, no moves)."""
    cfg = works_config()
    cache_path = CHECKPOINT_DIR / METADATA_CACHE
    rows = [json.loads(x) for x in cache_path.read_text(encoding="utf-8").splitlines() if x.strip()]
    live = {p.name: p for p in BOOKS_DIR.rglob("*.md")}

    orphans = [r["source_book"] for r in rows if r["source_book"] not in live]
    usable = [r for r in rows if r["source_book"] in live]

    stubs: list[dict[str, Any]] = []
    books: list[dict[str, Any]] = []
    for r in usable:
        path = live[r["source_book"]]
        cov = measure(path)
        if cov["coverage"] == "stub":
            stubs.append({"path": str(path), "source_book": r["source_book"], **cov, "author": r.get("author", ""),
                          "title": r.get("title", "")})
            continue
        books.append(
            {
                "source_book": r["source_book"],
                "path": str(path),
                "author": r.get("author", ""),
                "title": r.get("title", ""),
                "method": r.get("extraction_method", ""),
                "prose_words": int(cov["prose_words"]),
                "facts": _facts(str(path)),
                "work_key": work_key(r.get("author", ""), r.get("title", "")),
            }
        )

    groups: dict[str, list[dict[str, Any]]] = {}
    for b in books:
        groups.setdefault(b["work_key"], []).append(b)

    works: list[dict[str, Any]] = []
    tally: dict[str, int] = {c: 0 for c in CLASSES}
    owner_cases: list[dict[str, Any]] = []
    for key, members in sorted(groups.items()):
        klass, evidence = classify(members)
        tally[klass] += 1
        entry: dict[str, Any] = {
            "work_id": key,
            "label": f"{members[0]['author'] or 'Anonymous'} — {members[0]['title']}",
            "class": klass,
            "members": [
                {
                    "path": m["path"],
                    "source_book": m["source_book"],
                    "ext": Path(m["path"]).suffix.lower(),
                    "format_rank": format_rank(Path(m["path"]).suffix.lower()),
                    "prose_words": m["prose_words"],
                    "year": m["facts"].get("year"),
                    "edition": m["facts"].get("edition"),
                    "edition_ordinal": m["facts"].get("edition_ordinal"),
                    "isbn": m["facts"].get("isbn"),
                    "method": m["method"],
                }
                for m in members
            ],
            "evidence": evidence,
        }
        if klass in ("DUPLICATE", "FRAGMENT"):
            entry["election"] = elect_keeper([dict(c) for c in entry["members"]])
        elif klass != "SINGLETON":
            entry["owner_needed"] = (
                "distinct declared editions — EDITION_SUPERSEDED vs DUPLICATE_COPY"
                if any(e["declared_difference"] for e in evidence)
                else "content cannot separate these; the key is lossy for this group"
            )
            owner_cases.append({"work_id": key, "label": entry["label"], "class": klass, "why": entry["owner_needed"],
                                "members": [m["source_book"] for m in members]})
        works.append(entry)

    mechanical = [w for w in works if w["class"] in ("DUPLICATE", "FRAGMENT")]
    moves = [w for w in mechanical if w.get("election", {}).get("retire")]
    return {
        "schema_version": SCHEMA_VERSION,
        "kind": "works_decision_table",
        "decision": "D-3628",
        "bug": ["BUG-1699", "BUG-1700", "BUG-1701"],
        "measured_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "NOT_APPLIED": "proposal only — nothing was moved, renamed, retired or deleted; an owner word or a "
        "calibrated floor (D-3628) is required before any destructive step",
        "config": {k: cfg[k] for k in ("duplicate_floor", "fragment_containment_floor", "expression_floor",
                                       "min_prose_words", "title_key_separators")},
        "summary": {
            "cache_rows": len(rows),
            "live_files": len(live),
            "usable_rows": len(usable),
            "orphan_rows": len(orphans),
            "stubs_excluded": len(stubs),
            "books": len(books),
            "works": len(works),
            "by_class": tally,
            "owner_cases": len(owner_cases),
            "elections_with_a_retirement": len(moves),
            "files_that_would_be_retired": sum(len(w["election"]["retire"]) for w in moves),
        },
        "stubs": stubs,
        "orphans": orphans,
        "owner_cases": owner_cases,
        "works": works,
    }


def _selftest() -> int:
    """Known answers: the measured catastrophes and duplicates must land in the measured classes."""
    ok = 0
    # 1. a hyphen is not a subtitle separator (BUG-1699's false groups)
    assert title_key("Discovery Meeting-Website Design") != title_key("Discovery Meeting-Print Design")
    ok += 1
    # 2. a colon IS (real subtitle drift collapses to one work)
    assert title_key("Data Sketches: A journey of imagination") == title_key("Data Sketches")
    ok += 1
    # 3. distinct authors never share a work key
    assert work_key("Ellen Lupton", "Thinking with Type") != work_key("Nigel French", "Thinking with Type")
    ok += 1
    # 4. the DECLARED floor actually excludes: a 100-word file is a stub, a 600-word file is a book.
    #    (A control that only asserts "some verdict came back" would pass at any floor — a control
    #    nothing runs is a comment, BUG-492.)
    import tempfile

    with tempfile.TemporaryDirectory() as td:
        small = Path(td) / "small.md"
        small.write_text("word " * 100, encoding="utf-8")
        big = Path(td) / "big.md"
        big.write_text("word " * 600, encoding="utf-8")
        assert measure(small)["coverage"] == "stub", measure(small)
        assert measure(big)["coverage"] == "book", measure(big)
    ok += 1
    print(f"ok build_works selftest: {ok}/4 (hyphen kept, colon cut, author separates, declared floor excludes)")
    return 0


def main(argv: list[str]) -> int:
    if "--selftest" in argv:
        return _selftest()
    table = build()
    if "--write" in argv:
        out = Path(argv[argv.index("--write") + 1]) if argv.index("--write") + 1 < len(argv) else None
        if out is None:
            raise SystemExit("--write needs a path")
        out.parent.mkdir(parents=True, exist_ok=True)
        #: C6: a world-mutating write goes through the verified atomic path (tempfile -> write -> fsync ->
        #: os.replace -> read-back byte check), never `Path.write_text`. R5 REJECT 2026-11-23 and the reviewer was
        #: right: this file had shipped the unverified write since it was written. `force_shrink=True` is DECLARED
        #: because this is a FULL regeneration of a proposal table, not an append - a corpus that legitimately loses
        #: a duplicate group must be able to write the smaller, truthful table - and the byte-count read-back inside
        #: safe_write still refuses a truncated one (C16).
        safe_write(out, json.dumps(table, indent=1, ensure_ascii=False) + "\n", force_shrink=True)
        print(f"wrote {out}")
    s = table["summary"]
    print(f"works: {s['works']} | books {s['books']} | stubs excluded {s['stubs_excluded']} | orphans {s['orphan_rows']}")
    for klass, n in s["by_class"].items():
        print(f"  {n:5d}  {klass}")
    print(f"owner cases {s['owner_cases']} | elections with a retirement {s['elections_with_a_retirement']} "
          f"({s['files_that_would_be_retired']} files)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
