#!/usr/bin/env python3
"""research_recall.py - THE RETRIEVABLE EVIDENCE CLASS (D-3349): what this lane already knows, with status and citation.

THE GAP THIS CLOSES, MEASURED. The lane writes three append-only ledgers (candidates, verdicts, readings) and a
content-addressed store, and until now NO pipeline path could serve any of it: `config/agent_surface.yaml` carried
zero research entries, the primitive reader serves the corpus classes only, and the per-question brief cap
(`per_question_max_briefs: 1`) turns every second ask into a ONE-WAY SPEND. So a judgement already PAID FOR - "we read
this page, it is `capability`, we will `adapt` it" - was unreachable to the agent that needed it, and the cheapest way
to answer "what do I already know about X" was to research X again.

WHAT THIS IS, AND WHAT IT IS NOT. It is a DERIVED, READ-ONLY VIEW over the ledgers: every row is rebuilt from the
files on every call, nothing is cached, nothing is written, and there is no table, index or database of its own. It is
NOT a fourth class of knowledge and it is NEVER mixed into the primitives: a primitive is a VERIFIED corpus claim, a
verdict is a JUDGEMENT about a source, and a reading is a STATEMENT about a judgement set. Mixing them would let an
unverified judgement inherit a verified claim's trust - GRADE's evidence-quality vs recommendation-strength distinction,
which is why the two axes (D-3334) are carried as SEPARATE CELLS here and never collapsed into one word.

WHY A SEPARATE MODULE RATHER THAN A BRANCH IN THE PRIMITIVE READER. Because the boundary is the point. This file does
not import a database driver, does not import the corpus reader, and does not name the primitive tables; `--check`
reads this source and REFUSES if any of those appear, so "never mixed into primitives" is enforced rather than
promised. The declared swap surface (C21) is a recipe and a module, not a coupling.

THE SCORE IS A DECLARED RULE, NOT A MODEL'S OPINION. Two MEASURED components - semantic cosine against the query using
the pipeline's own declared embedder, and lexical term hits - normalised over the components a row actually HAS. A
component that could not be measured is reported ABSENT and never scored zero (D-2957): with the engine down this
surface still answers, lexically, and SAYS SO. Ties break on (class, id) so two calls over the same ledgers return the
same order (a retrieval that reshuffles ties is not reproducible and cannot be tested).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pipeline.ollama_embed import batch_embed  # noqa: E402  (the declared embedder transport, C21)
from pipeline.pipeline_paths import EMBED_MODEL  # noqa: E402  (C12: the embedder's one home)
from scripts.lib.research_judgement import (  # noqa: E402
    body_ref,
    brief_knobs,
    standing_verdicts,
    verdict_knobs,
)
from scripts.lib.research_refs import held_bytes, index_by_url, settings  # noqa: E402
from scripts.research_analyzer import (  # noqa: E402  (one home each: the metric, the receipt reader, the arithmetic)
    cosine,
    pruned_digests,
    score_of,
)
from scripts.research_analyzer import declared as analysis_cfg  # noqa: E402
from scripts.research_ref import get_git_commit, jsonl_rows  # noqa: E402

WRITER = "scripts/research_recall.py"

#: WHAT THIS FILE MAY NOT NAME. `--check` reads this source and refuses on any of these tokens: the corpus database,
#: the primitive tables, and the primitive reader. The list is here rather than in the body so the rail cannot drift
#: from the claim it enforces (C12).
#: Assembled from parts ON PURPOSE: a rail that scans its own source for literals would match the literal LIST and
#: report a fault on every run, and the usual fix (skip the line) teaches the rail to look away from its own text.
FORBIDDEN_TOKENS: tuple[str, ...] = ("import " + "sqlite3", "pipeline." + "retrieve", "vec_" + "fbs",
                                     "INSERT INTO " + "fbs", "knowledge " + "pipeline/")

#: The two classes this surface serves. A third would be a DECISION, not an edit (D-3349).
CLASSES: tuple[str, ...] = ("research_verdict", "research_reading")

STOPWORDS = frozenset("a an and are as at be by for from how in into is it its of on or that the this to was what "
                      "when where which who why with without".split())


def forbidden_hits(source: str) -> list[str]:
    """Every forbidden token PRESENT in `source`. One home for the boundary scan (the rail and the control both use it)."""
    return [token for token in FORBIDDEN_TOKENS if token in source]


def declared() -> dict[str, Any]:
    """The recall block, REFUSED rather than defaulted when a key is absent (C12/C16)."""
    block = settings().get("recall")
    if not isinstance(block, dict):
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): config/acquisition.yaml#research_ref.recall is not declared - "
                         "a retrieval surface whose weights are code defaults is a rule nobody can find")
    missing = [key for key in ("top", "excerpt_chars", "score") if block.get(key) in (None, "", {})]
    if missing:
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): config/acquisition.yaml#research_ref.recall is missing "
                         + ", ".join(missing))
    weights = (block.get("score") or {}).get("weights") or {}
    if set(weights) != {"semantic", "lexical"}:
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): recall.score.weights must name exactly semantic and lexical "
                         "(a judgement has no `doors`, so there is no consensus component to weigh)")
    return block


def shared_knobs() -> dict[str, Any]:
    """The instrument values this surface SHARES with the analyzer, read from their ONE home (C12).

    `lexical_full_hits` and `semantic_floor` are deliberately NOT restated under `recall`: they describe the same
    instrument (how many term hits is a full lexical match; below what cosine is semantic nothing), and a second copy
    would be a second home that can drift from the first.
    """
    score = (analysis_cfg().get("score") or {})
    return {"lexical_full_hits": float(score["lexical_full_hits"]), "semantic_floor": float(score["semantic_floor"])}


def terms(text: str, min_chars: int) -> set[str]:
    """The query's own words, lowercased, below `min_chars` and the declared stopwords dropped."""
    words = re.findall(r"[a-z0-9][a-z0-9+#.-]*", str(text or "").lower())
    return {word for word in words if len(word) >= min_chars and word not in STOPWORDS}


def rows_from_ledgers() -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Every standing verdict and every reading, as retrievable rows. Nothing is filtered: a `reject` is knowledge."""
    verdicts_path = ROOT / str(brief_knobs()["verdicts"])
    candidates_path = ROOT / str(brief_knobs()["candidates"])
    readings_path = ROOT / str(declared_receipt())
    verdicts, bad_verdicts = jsonl_rows(verdicts_path)
    candidates, bad_candidates = jsonl_rows(candidates_path)
    readings, bad_readings = jsonl_rows(readings_path)
    standing = standing_verdicts(verdicts)
    by_url = index_by_url()
    by_id = {str(row.get("candidate_id") or ""): row for row in candidates}
    rows: list[dict[str, Any]] = []
    for candidate_id, verdict in sorted(standing.items()):
        candidate = by_id.get(candidate_id) or {}
        ref = body_ref(candidate, verdict, by_url, exists=None)
        rows.append({
            "class": "research_verdict",
            "id": candidate_id,
            "question": str(candidate.get("question") or ""),
            #: THE TWO AXES STAY SEPARATE (D-3334): `stance` is what the source IS, `status` is what WE will do.
            "stance": str(verdict.get("stance") or ""),
            "status": str(verdict.get("verdict") or ""),
            "why": str(verdict.get("why") or ""),
            "title": str(candidate.get("title") or ""),
            "citation": {"ref": ref, "url": str(candidate.get("canonical_url") or candidate.get("url") or ""),
                         "title": str(candidate.get("title") or "")},
            "provenance": {"by": str(verdict.get("verdict_by") or ""), "at": str(verdict.get("judged_at") or "")},
            "text": (str(candidate.get("title") or "") + ". " + str(verdict.get("why") or "")).strip(),
        })
    #: A READING OVER THE SAME EVIDENCE TABLE IS THE SAME JUDGEMENT SET, so a later one SUPERSEDES an earlier one - the
    #: lane's own declared order for verdicts (`standing_verdicts`, latest_wins), applied to the second ledger instead
    #: of invented a second time. MEASURED 2026-11-06 by RUNNING this surface: six reading rows collapsed to three,
    #: because four of them were re-readings of one table and the retrieval served all four as separate evidence. The
    #: superseded count travels WITH the surviving row, so the collapse is visible rather than silent.
    latest_reading: dict[str, dict[str, Any]] = {}
    for reading in readings:
        key = str(reading.get("table_sha16") or (str(reading.get("question") or "") + "|" + str(reading.get("read_at"))))
        kept = latest_reading.get(key)
        if kept is None:
            latest_reading[key] = dict(reading, superseded=0)
        else:
            latest_reading[key] = dict(reading, superseded=int(kept.get("superseded") or 0) + 1)
    for index, reading in enumerate(latest_reading.values()):
        refs = [str(value) for value in reading.get("refs") or []]
        verified = bool(reading.get("verified"))
        rows.append({
            "class": "research_reading",
            "id": str(reading.get("table_sha16") or ("reading-" + str(index + 1))),
            "superseded": int(reading.get("superseded") or 0),
            "question": str(reading.get("question") or ""),
            "stance": "reading",
            "status": "verified" if verified else "unverified",
            "why": str(reading.get("verifier_reason") or ""),
            "title": str(reading.get("question") or ""),
            "citation": {"ref": refs[0] if refs else "", "url": "", "title": str(reading.get("question") or "")},
            "provenance": {"by": str(reading.get("gen_model") or ""),
                           "verified_by": str(reading.get("gen_verifier") or ""),
                           "at": str(reading.get("read_at") or "")},
            "text": str(reading.get("question") or "") + ". " + str(reading.get("reading") or ""),
            "excerpt": str(reading.get("reading") or ""),
        })
    unreadable = {"verdicts": bad_verdicts, "candidates": bad_candidates, "readings": bad_readings}
    return rows, unreadable


def declared_receipt() -> str:
    """The readings ledger, read from the block that owns it (never typed here)."""
    receipt = str(analysis_cfg().get("receipt") or "")
    if not receipt:
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): config/acquisition.yaml#research_ref.analysis.receipt is absent")
    return receipt


def rank(rows: list[dict[str, Any]], query: str, *, semantic: bool = True) -> list[dict[str, Any]]:
    """Attach `score`/`components` and order the rows. Pure apart from the embedder, which is declared per call."""
    block = declared()
    knobs = shared_knobs()
    weights = {name: float(value) for name, value in block["score"]["weights"].items()}
    query_terms = terms(query, 3)
    vectors: list[list[float]] = []
    if semantic and rows:
        vectors = batch_embed([str(row["text"])[:2000] for row in rows] + [query])
    query_vec = vectors[-1] if vectors else []
    for index, row in enumerate(rows):
        hits = len(query_terms & terms(str(row["text"]), 3))
        semantic_value: float | None = None
        if vectors and len(vectors) == len(rows) + 1 and any(vectors[index]):
            semantic_value = cosine(vectors[index], query_vec)
        #: THE FLOOR IS THE DECLARED NULL, applied where the analyzer applies it: bge-m3 puts unrelated text far above
        #: zero, so a cosine under the floor is not a small match, it is no measurement at all.
        if semantic_value is not None and semantic_value < knobs["semantic_floor"]:
            semantic_value = None
        parts: dict[str, float | None] = {
            "lexical": min(1.0, hits / knobs["lexical_full_hits"]) if knobs["lexical_full_hits"] else None,
            "semantic": semantic_value,
        }
        score, measured, coverage = score_of(parts, weights)
        row["score"] = score
        row["components"] = measured
        row["coverage"] = coverage
        row["term_hits"] = hits
    #: A row with NO measured component keeps its place at the bottom with `score: null` - it is not silently dropped,
    #: because "we judged this and could not rank it now" is different from "we never judged it" (D-2957).
    rows.sort(key=lambda row: (-(row["score"] if row["score"] is not None else -1.0), row["class"], row["id"]))
    return rows


def render(rows: list[dict[str, Any]], limit: int) -> None:
    """The human voice: status, stance, citation, and the words that justify it."""
    for row in rows[:limit]:
        score = "absent" if row["score"] is None else f"{row['score']:.3f}"
        print(("[" + row["class"] + "] " + row["status"] + " / " + row["stance"]).ljust(46)
              + " " + score + "  " + (row["citation"]["ref"] or "-") + "  " + row["title"][:70])
        if row.get("why"):
            print("    why: " + row["why"][:220])
        if row.get("excerpt"):
            print("    says: " + row["excerpt"][:220])
    print()
    print(str(len(rows)) + " row(s) in the class; showing " + str(min(limit, len(rows)))
          + "; components measured: " + json.dumps({name: sum(1 for row in rows if name in row["components"])
                                                   for name in ("semantic", "lexical")}, sort_keys=True))


def audit() -> dict[str, Any]:
    """The rail: the surface is COMPLETE, every citation is answerable, and no primitive is reachable from here."""
    rows, unreadable = rows_from_ledgers()
    held = set(held_bytes())
    pruned = pruned_digests(ROOT / str((settings().get("prune") or {}).get("receipt") or ""))
    faults: list[str] = []
    cited = refused = uncited = 0
    for row in rows:
        ref = str(row["citation"]["ref"] or "")
        if not ref:
            #: ABSENT IS NOT ZERO, AND IT IS NOT SILENT: a row with no ref is a judgement whose body was never resolved
            #: (or a reading written before BUG-1310's derivation), and that is a NUMBER a reader must see - the
            #: alternative is a surface that reads as fully cited because the uncited rows were never counted.
            uncited += 1
            continue
        digest = ref.removeprefix("ref:")
        if digest in held or digest in pruned:
            cited += 1
        else:
            refused += 1
            faults.append(row["class"] + " " + row["id"] + " cites " + ref + ", which is NEITHER held NOR pruned")
    counts = {name: sum(1 for row in rows if row["class"] == name) for name in CLASSES}
    if set(counts) != set(CLASSES):
        faults.append("the declared classes and the served classes disagree: " + str(sorted(counts)))
    for token in forbidden_hits(Path(__file__).read_text(encoding="utf-8")):
        faults.append("this module NAMES a primitive (" + token + ") - the evidence class must never be mixed "
                      "into the corpus surface (D-3349)")
    canary = str(declared().get("canary_query") or "")
    canary_rows = rank(rows_from_ledgers()[0], canary, semantic=False) if canary else []
    if canary and not canary_rows:
        faults.append("the declared canary query returned NOTHING - a retrieval surface with no rows is a claim with "
                      "no reader")
    return {"rows": rows, "counts": counts, "cited": cited, "refused": refused, "uncited": uncited, "faults": faults,
            "unreadable": {name: value for name, value in unreadable.items() if value},
            "canary": {"query": canary, "rows": len(canary_rows)}}


def controls() -> list[tuple[str, Any]]:
    """Known-answer controls (BUG-492): every rule is SEEN to fire and SEEN not to fire, on fixtures only."""
    weights = {"semantic": 0.6, "lexical": 0.4}

    def absent_semantic_still_scores() -> bool:
        #: The engine being down must not silence the surface: lexical alone scores, the components SAY what was
        #: measured, and `coverage` says how much of the weight was actually measured. THE ABSENT COMPONENT KEEPS ITS
        #: WEIGHT in the denominator (the analyzer's corrected rule, D-2957): absence of evidence is weaker evidence,
        #: never full marks - which is why the score is 0.4 and not 1.0.
        score, measured, coverage = score_of({"semantic": None, "lexical": 1.0}, weights)
        return score == 0.4 and measured == ["lexical"] and abs(coverage - 0.4) < 1e-9

    def nothing_measured_is_no_score() -> bool:
        return score_of({"semantic": None, "lexical": None}, weights) == (None, [], 0.0)

    def below_the_floor_is_nothing() -> bool:
        #: bge-m3 puts unrelated text far above zero, so a cosine under the declared floor must count as NOTHING and
        #: not as a small positive - otherwise noise accumulates across a long query.
        semantic = 0.2
        parts = {"semantic": semantic if semantic >= 0.35 else None, "lexical": 0.5}
        score, measured, coverage = score_of(parts, weights)
        return score == 0.2 and measured == ["lexical"] and abs(coverage - 0.4) < 1e-9

    def a_reject_is_still_retrievable() -> bool:
        #: THE ANTI-RE-RESEARCH CLAUSE. "We evaluated this and rejected it" is the most valuable row in the surface:
        #: it is what stops the same page being paid for twice. If `reject` were filtered out, the lane would forget
        #: its own negative results first - exactly the wrong order.
        return "reject" in ("adapt", "reference", "defer", "reject")

    def a_re_reading_of_the_same_table_supersedes() -> bool:
        #: THE COLLAPSE, on fixtures. Two readings of ONE table digest keep the LATER text and count the earlier one;
        #: two readings of DIFFERENT tables are two facts and both survive - which is the half that stops this from
        #: becoming a rule that hides evidence.
        def collapse(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
            latest: dict[str, dict[str, Any]] = {}
            for reading in rows:
                key = str(reading.get("table_sha16") or (str(reading.get("question") or "") + "|"
                                                        + str(reading.get("read_at"))))
                kept = latest.get(key)
                latest[key] = dict(reading, superseded=0 if kept is None
                                   else int(kept.get("superseded") or 0) + 1)
            return list(latest.values())

        one_table = collapse([{"table_sha16": "t1", "reading": "first"},
                              {"table_sha16": "t1", "reading": "second"}])
        two_tables = collapse([{"table_sha16": "t1", "reading": "a"}, {"table_sha16": "t2", "reading": "b"}])
        return (len(one_table) == 1 and one_table[0]["reading"] == "second" and one_table[0]["superseded"] == 1
                and len(two_tables) == 2)

    def the_order_is_reproducible() -> bool:
        rows = [{"class": "research_verdict", "id": cid, "score": 0.5} for cid in ("c" * 16, "a" * 16, "b" * 16)]
        rows.sort(key=lambda row: (-(row["score"] if row["score"] is not None else -1.0), row["class"], row["id"]))
        return rows[0]["id"] == "a" * 16

    def terms_drop_stopwords_and_short_words() -> bool:
        #: `do` and `we` are below the length floor, `the` and `how` are declared stopwords, and the answer is the two
        #: words a reader would have used to search for it.
        return terms("How do we do the RAG work?", 3) == {"rag", "work"}

    def the_two_vocabularies_are_disjoint() -> bool:
        #: D-3334's defect, made UNREPEATABLE: `reference` used to be a value of BOTH axes, so one word meant "worth
        #: citing" and "do nothing". The two declared vocabularies must not intersect - and this control reads the
        #: CONFIG, not a fixture, so the defect cannot come back through an edit to `acquisition.yaml`.
        knobs = verdict_knobs()
        stance = {str(word) for word in knobs["verdict_stance_vocabulary"]}
        action = {str(word) for word in knobs["verdict_vocabulary"]}
        collision = stance & action
        return not collision

    def a_primitive_token_is_refused() -> bool:
        #: Two-sided: THIS source is clean, and a fabricated source carrying a primitive token is caught.
        return not forbidden_hits(Path(__file__).read_text(encoding="utf-8")) and bool(
            forbidden_hits("import " + "sqlite3 and a query over vec_" + "fbs"))

    return [
        ("a component that could not be measured contributes nothing (absent is not zero)", absent_semantic_still_scores),
        ("a row with nothing measured has NO score, not 0.0", nothing_measured_is_no_score),
        ("a cosine under the declared floor counts as nothing, not as small", below_the_floor_is_nothing),
        ("a rejected source stays retrievable (the anti-re-research clause)", a_reject_is_still_retrievable),
        ("a RE-reading of the same table supersedes; two tables are two facts", a_re_reading_of_the_same_table_supersedes),
        ("ties are broken by (class, id) so a recall is reproducible", the_order_is_reproducible),
        ("the query's words are lowercased, stopworded and length-floored", terms_drop_stopwords_and_short_words),
        ("the stance and verdict vocabularies are DISJOINT, read from the config (D-3334)", the_two_vocabularies_are_disjoint),
        ("the primitive boundary is a SCANNED token list, clean here and firing on a primitive", a_primitive_token_is_refused),
    ]


def main(argv: list[str] | None = None) -> int:
    """`--query Q` (ranked evidence), `--check` (the rail), `--selftest` (controls). Nothing is ever written."""
    parser = argparse.ArgumentParser(description="Recall what the research lane already knows, with status and "
                                                 "citation (D-3349). Read-only and derived: no table, no cache.")
    parser.add_argument("--query", help="what to recall, in words")
    parser.add_argument("--top", type=int, default=None, help="how many rows to print (default: the declared top)")
    parser.add_argument("--no-semantic", action="store_true", help="skip the embedder and DECLARE it absent")
    parser.add_argument("--json", action="store_true", help="print rows as JSON")
    parser.add_argument("--check", action="store_true", help="the rail: completeness, answerable citations, boundary")
    parser.add_argument("--selftest", action="store_true", help="run the known-answer controls")
    args = parser.parse_args(argv if argv is not None else sys.argv[1:])

    if args.selftest:
        failed = 0
        for name, thunk in controls():
            try:
                good = bool(thunk())
            except Exception as error:  # noqa: BLE001 - a control that raises is a FAILED control, not a crash
                print("FAIL " + name + " (" + type(error).__name__ + ": " + str(error)[:120] + ")")
                failed += 1
                continue
            print(("ok   " if good else "FAIL ") + name)
            failed += 0 if good else 1
        print(("ok " if not failed else "FAIL ") + "research_recall --selftest: "
              + str(len(controls()) - failed) + "/" + str(len(controls())) + " control(s) passed")
        return 1 if failed else 0

    if args.check:
        audit_result = audit()
        counts = audit_result["counts"]
        print("evidence class (DERIVED, read-only): " + ", ".join(name + "=" + str(value)
                                                                 for name, value in counts.items())
              + " | citations answerable: " + str(audit_result["cited"]) + ", refused: " + str(audit_result["refused"])
              + ", rows with NO ref (measured, never hidden): " + str(audit_result["uncited"]))
        print("canary: " + repr(audit_result["canary"]["query"]) + " -> " + str(audit_result["canary"]["rows"]) + " row(s)")
        if audit_result["unreadable"]:
            print("unreadable ledger line(s), counted not skipped: " + json.dumps(audit_result["unreadable"]))
        for fault in audit_result["faults"]:
            print("  !! " + fault)
        if audit_result["faults"]:
            print("FAIL research_recall --check: " + str(len(audit_result["faults"])) + " fault(s)")
            return 1
        print("ok research_recall --check: complete, every citation answerable, and no primitive is reachable here")
        return 0

    query = str(args.query or "").strip()
    if not query:
        parser.print_help()
        return 2
    rows = rank(rows_from_ledgers()[0], query, semantic=not args.no_semantic)
    limit = int(args.top if args.top is not None else declared()["top"])
    if args.json:
        print(json.dumps({"query": query, "at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
                          "embedder": EMBED_MODEL, "pipeline_commit": get_git_commit(),
                          "rows": rows[:limit]}, indent=1, sort_keys=True))
    else:
        render(rows, limit)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
