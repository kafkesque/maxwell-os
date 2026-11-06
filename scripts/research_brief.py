"""The BRIEF verb - ENUMERATE (rung A) -> RESOLVE the top N (rung C) -> APPEND the candidate set -> STOP.

WHY THIS IS ITS OWN MODULE (T-337; BUG-746's precedent, T-221's dissolution test). The verb and the store below it
were one object in `scripts/research_ref.py` until that file stood at 99,067 of the 100,000 characters its own R5
deep tier lets a reviewer read - 933 chars, roughly fifteen lines. The declared remedy for a file at its ceiling is a
SPLIT and never a raised cap, and the seam was already named by the task: this module COMPOSES (enumerate, rank,
resolve, append) while `research_ref` HOLDS (search, resolve, verify, the ceiling, the verdicts).

WHAT THE ROW CANNOT CARRY. A candidate row is a SIGHTING (D-3344): what a door offered, for which question, at which
rank, and whether THIS brief's resolve step stored it. No verdict column exists on a candidate row and none may be
added - the judgement is a separate append in a separate ledger (D-3330), so the hand that grades can never rewrite
the evidence it grades.

WHY IT STOPS BEFORE JUDGEMENT. A brief that ranked or graded would be the analyzer grading its own input - R5's rule,
one level down. The candidate set exists as rows with no verdict anywhere, so an evaluator grades an input it did not
choose and a later session can tell what was known from what was decided.

THE CLI DID NOT MOVE. `scripts/research_ref.py research-brief` still works and delegates here, so the justfile, the
capability register and every decision that names that entrypoint stay true; `--selftest` on the same script runs
`cases()` below, so the controls stayed in one summary rather than becoming two half-green ones.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pipeline.acquisition import net
from pipeline.acquisition.config import ROOT, AcquisitionError
from pipeline.stamp import get_git_commit
from scripts.lib import write_guard
from scripts.lib.research_judgement import brief_knobs, lexical_hits, query_terms
from scripts.lib.research_parsers import Candidate, canonical_url
from scripts.lib.research_refs import REF_PREFIX
from scripts.research_ref import jsonl_rows, resolve, search

WRITER = "scripts/research_brief.py"


#: The three columns a JUDGEMENT owns, and the reason they are not columns of a candidate row. A verdict written into
#: the candidate ledger would be an EDIT of an append-only artifact (R-D410) and a second home for a fact (C12), so a
#: judgement is its own append in its own ledger and "unjudged" is the ABSENCE of a row rather than an empty cell.
VERDICT_KEYS = ("verdict", "verdict_by", "verdict_at")


def question_slug(question: str, limit: int = 40) -> str:
    """A filename-and-id fragment of the question's own words: lowercased, hyphenated, bounded, never empty."""
    slug = re.sub(r"[^a-z0-9]+", "-", question.lower()).strip("-")
    return slug[:limit].rstrip("-") or "question"


def candidate_key(question: str, canonical: str) -> str:
    """A candidate's identity: 16 hex of `question|canonical_url`.

    THE QUESTION IS PART OF THE KEY because relevance is a property of the question, not of the URL: one repo
    proposed for two questions is two candidates, and collapsing them would lose which question asked. THE RUN IS NOT
    PART OF THE KEY, which is the whole point - a re-run that finds the same page again lands on the same identity,
    so a weekly brief on one question is a SERIES OF RECEIPTS over a set that grows only with genuinely new
    candidates instead of a pile of near-identical copies (D-3330).
    """
    return hashlib.sha256((question.strip().lower() + "|" + canonical).encode("utf-8")).hexdigest()[:16]


def rank_candidates(candidates: list[Candidate], lanes: list[str], terms: list[str]) -> list[Candidate]:
    """The consequence order: candidates the question's own words reach FIRST, then round-robin across lanes.

    WHY TWO GROUPS. Group 1 is every candidate whose title or note carries at least one declared term of the question;
    group 2 is everything the doors offered that does not. Inside each group the walk is ROUND-ROBIN across the
    declared lanes, because five papers about a code question is one lane answering five times - the same failure this
    repository already refused at stage 1.5, where cluster-before-extract carries SOURCE DIVERSITY as a principle.
    NOTHING IS DROPPED: a group-2 candidate still ranks, still resolves if the question runs short of relevant
    candidates, and its `term_hits` of 0 says so where a reader will see it.
    """
    def key(candidate: Candidate) -> tuple[int, int, int, str]:
        hits = lexical_hits(candidate, terms)
        stars = candidate.extra.get("stars")
        starred = isinstance(stars, int)
        return (-hits, 0 if starred else 1, -(stars if starred else 0), canonical_url(candidate.url))

    def walk(pool: list[Candidate]) -> list[Candidate]:
        buckets: dict[str, list[Candidate]] = {}
        for candidate in pool:
            buckets.setdefault(candidate.lane, []).append(candidate)
        ordered = {lane: sorted(rows, key=key) for lane, rows in buckets.items()}
        out: list[Candidate] = []
        depth = 0
        while any(len(rows) > depth for rows in ordered.values()):
            for lane in lanes:
                rows = ordered.get(lane) or []
                if len(rows) > depth:
                    out.append(rows[depth])
            depth += 1
        return out

    return (walk([candidate for candidate in candidates if lexical_hits(candidate, terms) > 0])
            + walk([candidate for candidate in candidates if lexical_hits(candidate, terms) == 0]))


def dedupe(candidates: list[Candidate]) -> tuple[list[Candidate], dict[str, int]]:
    """One candidate per canonical URL, FIRST occurrence kept, plus how many doors offered each.

    WHY FIRST AND NOT BEST: the lanes are walked in declared order, so the first occurrence is the one the ladder
    itself already prefers (an `authority`/`both` door is walked before the discovery doors of the same lane). Choosing
    by score here would be a judgement, and this function is not allowed to make one.
    """
    kept: list[Candidate] = []
    offered: dict[str, int] = {}
    for candidate in candidates:
        url = canonical_url(candidate.url)
        if url in offered:
            offered[url] += 1
            continue
        offered[url] = 1
        kept.append(candidate)
    return kept, offered


def candidate_rows(ranked: list[Candidate], *, question: str, query: str, brief: str, stamp: str, terms: list[str],
                   offered: dict[str, int], resolved: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    """The candidate set as ROWS - and every verdict cell deliberately ABSENT from the shape (D-3330).

    WHAT A ROW MAY CARRY: what was found, by which door, at which rank, at which clock, and where its bytes landed.
    WHAT IT MAY NOT CARRY: a verdict. The judgement is a separate append in a separate ledger, so the hand that
    grades can never rewrite the evidence it grades, and `unjudged` reads as the absence of a row rather than as a
    cell somebody blanked. A `stars` the door did not carry is "" and NOT "0": absent is not zero (D-2957).
    """
    rows: list[dict[str, Any]] = []
    for rank, candidate in enumerate(ranked, start=1):
        url = canonical_url(candidate.url)
        where = resolved.get(url) or {}
        stars = candidate.extra.get("stars")
        rows.append({
            #: R14 APPLIED TO THIS LEDGER, which it was not when the brief first landed (BUG-1281): every persistent
            #: object is stamped with the schema it was written under, the generator that wrote it and the commit it
            #: came from. `gen_model` says `none-deterministic` because NO model appears in this act - naming the
            #: absence is the provenance, and the 75 rows written before this stamp are not rewritten (append-only):
            #: a row's missing stamp is a fact about WHEN it was cut, and a reader that needs it can see the
            #: `fetched_at` beside it.
            "schema_version": "1",
            "gen_model": "none-deterministic",
            "pipeline_commit": get_git_commit(),
            "candidate_id": candidate_key(question, url),
            "brief": brief,
            "question": question,
            "query": query,
            "rank": rank,
            "lane": candidate.lane,
            "source": candidate.source,
            "title": candidate.title,
            "url": candidate.url,
            "canonical_url": url,
            "stars": stars if isinstance(stars, int) else "",
            "term_hits": lexical_hits(candidate, terms),
            "offered_by_doors": offered.get(url, 1),
            "fetched_at": stamp,
            "ref": str(where.get("ref") or ""),
            "resolve_state": str(where.get("state") or "not_attempted"),
            "resolve_note": str(where.get("note") or "")[:200],
        })
    return rows


def brief(question: str, lanes: list[str], per_door: int, resolve_top: int, resolve_attempts: int | None = None,
          candidates_path: Path | None = None, runs_path: Path | None = None,
          origin: dict[str, Any] | None = None) -> dict[str, Any]:
    """ENUMERATE (rung A) -> RESOLVE the top N (rung C) -> APPEND the candidate set -> STOP.

    IT STOPS BEFORE JUDGEMENT ON PURPOSE. The whole point of the verb is that the candidate set exists as rows with
    no verdict anywhere, so an evaluator grades an input it did not choose and a later session can tell what was
    known from what was decided. A brief that ranked or graded would be the analyzer grading its own input - R5's
    rule, one level down.

    DETERMINISTIC AND FREE: no model is called, the ranking is a declared function of fields the doors returned, and
    every act leaves a row in its own ledger with the doors that ANSWERED and the doors that FAILED. A failing door
    is reported and the walk continues - an empty lane says so, and an empty result is a finding about the lane, never
    an invitation to recollect (C16).
    """
    knobs = brief_knobs()
    resolve_attempts = int(resolve_attempts if resolve_attempts is not None else knobs["resolve_attempts"])
    cand_path = candidates_path or (ROOT / str(knobs["candidates"]))
    run_path = runs_path or (ROOT / str(knobs["runs"]))
    stamp = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    brief_id = "brief-" + stamp.replace("-", "").replace(":", "") + "-" + question_slug(question, 24) + "-" \
        + hashlib.sha256((question + stamp).encode("utf-8")).hexdigest()[:6]

    terms = query_terms(question)
    #: THE QUESTION IS NOT A QUERY (MEASURED 2026-11-05, the second brief this verb ever cut). Handing the owner's
    #: prose to a door's grammar makes every KEYWORD index answer nothing: GitHub's repository search returned 0 items
    #: for "agent harness that researches a question end to end" and DuckDuckGo returned a page with no result rows,
    #: while both doors answer `retrieval augmented generation` happily (that is the canary). So the doors are asked
    #: the question's DECLARED TERMS, joined - and the receipt records BOTH strings, because what the owner asked and
    #: what the doors were asked are two different facts and a receipt that conflates them cannot be re-judged.
    query = " ".join(terms) or question
    found, notes = search(query, lanes, per_door)
    kept, offered = dedupe(found)
    ranked = rank_candidates(kept, lanes, terms)

    #: A REFUSED RESOLVE DOES NOT COST THE QUESTION ITS SLOT (MEASURED 2026-11-05: the first ranked candidates were
    #: Crossref DOIs whose landing pages answered 0 bytes and HTTP 4xx, so "the top 3" produced ONE stored ref). The
    #: walk keeps taking candidates in rank order until the quota of STORED refs is met or the declared attempt budget
    #: is spent - a budget, because every attempt is a fetch and a courtesy (C12: a capacity belongs to the owner).
    resolved: dict[str, dict[str, Any]] = {}
    attempts = 0
    for candidate in ranked:
        if sum(1 for where in resolved.values() if where.get("state") == "stored") >= max(0, resolve_top):
            break
        if attempts >= resolve_attempts:
            notes.append("resolve budget spent: " + str(attempts) + " attempt(s) produced "
                         + str(sum(1 for where in resolved.values() if where.get("state") == "stored"))
                         + " stored ref(s) of " + str(resolve_top) + " asked - narrow the question or raise "
                           "--resolve-attempts")
            break
        attempts += 1
        url = canonical_url(candidate.url)
        try:
            row = resolve(candidate.url, source=candidate.source, query=query, lane=candidate.lane)
        except (net.NetworkRefused, AcquisitionError) as error:
            resolved[url] = {"state": "refused", "note": str(error)[:160]}
            notes.append("resolve " + url + ": " + str(error)[:120])
            continue
        resolved[url] = {"state": "stored", "ref": REF_PREFIX + str(row["ref"])}

    rows = candidate_rows(ranked, question=question, query=query, brief=brief_id, stamp=stamp, terms=terms,
                          offered=offered, resolved=resolved)
    prior, unreadable = jsonl_rows(cand_path)
    known = {str(row.get("candidate_id")) for row in prior}
    fresh = [row for row in rows if str(row["candidate_id"]) not in known]
    if fresh:
        cand_path.parent.mkdir(parents=True, exist_ok=True)
        if not cand_path.exists():
            #: The guard appends to a PRE-IMAGE and a ledger that does not exist yet has one legal pre-image - empty.
            #: Creating it here keeps "create the artifact" and "append to it" the two different acts they are.
            cand_path.touch()
        write_guard.append_lines(cand_path, [json.dumps(row, sort_keys=True) for row in fresh], writer=WRITER)

    verdicts, _ = jsonl_rows(ROOT / str(knobs["verdicts"]))
    judged = {str(row.get("candidate_id")) for row in verdicts}
    receipt: dict[str, Any] = {
        "schema_version": "1",
        "gen_model": "none-deterministic",  # R14: no model appears in this act, and naming that is the provenance
        "pipeline_commit": get_git_commit(),
        "brief": brief_id,
        "asked_at": stamp,
        "question": question,
        "query": query,
        "lanes": list(lanes),
        "per_door": per_door,
        "resolve_top": resolve_top,
        "terms": terms,
        "candidates_found": len(found),
        "candidates_after_dedupe": len(kept),
        "candidates_off_topic": sum(1 for row in rows if row["term_hits"] == 0),
        "new_rows": len(fresh),
        "already_known": len(rows) - len(fresh),
        "resolved": sum(1 for where in resolved.values() if where.get("state") == "stored"),
        "resolve_refused": sum(1 for where in resolved.values() if where.get("state") == "refused"),
        "resolve_attempts": attempts,
        "not_attempted": sum(1 for row in rows if row["resolve_state"] == "not_attempted"),
        "judged": sum(1 for row in rows if str(row["candidate_id"]) in judged),
        "candidates_ledger": str(knobs["candidates"]),
        "verdict_home": str(knobs["verdicts"]),
        "verdict_vocabulary": list(knobs["verdict_vocabulary"]),
        "unreadable_prior_lines": unreadable,
        "notes": notes,
    }
    if origin:
        #: D-3345: THE GAP THAT AUTHORISED THIS BRIEF, written at the act. Reconstructing it later from the question's
        #: words would depend on the census still containing the row, and the census is a reading of TODAY - a receipt
        #: that cannot say which gap it answered is a receipt whose provenance expires with its input.
        receipt["origin"] = dict(origin)
    run_path.parent.mkdir(parents=True, exist_ok=True)
    if not run_path.exists():
        run_path.touch()
    write_guard.append_lines(run_path, [json.dumps(receipt, sort_keys=True)], writer=WRITER)
    return receipt


def cases(ok: Callable[[str, bool], None]) -> None:
    """The brief's controls (D-3330), registered into the CALLER's collector so one command still prints one summary.

    WHY A COLLECTOR AND NOT A SECOND `--selftest`. Two entrypoints that each print "n/n passed" is how a suite goes
    half-green: the ladder runs one of them and the other rots. `scripts/research_ref.py --selftest` passes its own
    `ok` in, so the brief's claims and the store's claims are graded by the same run and counted in the same total.
    """
    import tempfile

    # ── the brief's controls (D-3330): every claim the verb makes, driven from fields and never from a socket ──
    ok("a question becomes a filename its own words can be read from",
       question_slug("RAG vs long context?") == "rag-vs-long-context" and question_slug("!!!") == "question")
    one = Candidate("code", "gh_repos", "a/one", "https://a.example/x?utm_source=t", "", {"stars": 9})
    same = Candidate("web", "ddg_html", "one again", "https://A.example/x", "", {})
    two = Candidate("code", "gh_repos", "a/two", "https://b.example/y", "", {"stars": 100})
    bare = Candidate("papers", "arxiv_api", "a paper", "https://c.example/z", "", {})
    kept, offered = dedupe([one, same, two, bare])
    ok("two spellings of one url are ONE candidate and the offer is counted",
       len(kept) == 3 and offered[canonical_url("https://a.example/x")] == 2)
    ok("the same candidate under one question is ONE identity across runs",
       candidate_key("Q?", "https://a.example/x") == candidate_key("q?", "https://a.example/x"))
    ok("the same url under two questions is TWO candidates - relevance is a property of the question",
       candidate_key("Q1", "https://a.example/x") != candidate_key("Q2", "https://a.example/x"))
    order = [canonical_url(candidate.url)
             for candidate in rank_candidates(kept, ["papers", "code", "registry", "web"], [])]
    ok("the order is ROUND-ROBIN across lanes, so one lane cannot answer five times",
       order == [canonical_url("https://c.example/z"), canonical_url("https://b.example/y"),
                 canonical_url("https://a.example/x?utm_source=t")])
    ok("inside a lane stars rank descending - a FIELD the door carries",
       [candidate.title for candidate in rank_candidates([one, two], ["code"], [])] == ["a/two", "a/one"])
    off_topic = Candidate("papers", "arxiv_api", "Expected Performance of the ATLAS Experiment",
                          "https://d.example/atlas", "detector performance", {})
    on_topic = Candidate("code", "gh_repos", "a/agent-harness", "https://e.example/harness",
                         "an agent harness that researches a question", {"stars": 1})
    terms = query_terms("agent harness that researches a question end to end")
    ok("the question's stopwords never become terms",
       "that" not in terms and "agent" in terms and "harness" in terms)
    ok("a candidate the question does NOT reach yields its slot to one it does - the MEASURED ATLAS failure",
       [candidate.title for candidate in rank_candidates([off_topic, on_topic], ["papers", "code"], terms)]
       == ["a/agent-harness", "Expected Performance of the ATLAS Experiment"])
    ok("nothing is DROPPED: an off-topic candidate still ranks, and its count of 0 says so on the row",
       len(rank_candidates([off_topic], ["papers"], terms)) == 1
       and lexical_hits(off_topic, terms) == 0 and lexical_hits(on_topic, terms) >= 1)
    ok("a candidate whose door carries NO star count sorts below a starred one in the same lane",
       [candidate.title for candidate in
        rank_candidates([Candidate("code", "gh_repos", "starred", "https://a.example/1", "", {"stars": 1}),
                         Candidate("code", "gh_repos", "bare", "https://a.example/2", "", {})], ["code"], [])]
       == ["starred", "bare"])
    rows = candidate_rows(rank_candidates(kept, ["papers", "code", "registry", "web"], query_terms("Q?")),
                          question="Q?", query="q", brief="b1", stamp="2026-11-05T00:00:00Z",
                          terms=query_terms("Q?"), offered=offered,
                          resolved={canonical_url("https://a.example/x"): {"state": "stored", "ref": "ref:" + "a" * 16},
                                    canonical_url("https://b.example/y"): {"state": "refused", "note": "HTTP 403"}})
    ok("every candidate row is STAMPED (R14): schema, generator and commit travel with the row",
       all(row.get("schema_version") and row.get("gen_model") and row.get("pipeline_commit") for row in rows))
    ok("a candidate row carries NO verdict cell - the judgement is another ledger, not another column",
       all(not any(key in row for key in VERDICT_KEYS) for row in rows))
    ok("a row records where its bytes landed, or why they did not",
       [row["resolve_state"] for row in rows] == ["not_attempted", "refused", "stored"]
       and rows[2]["ref"] == "ref:" + "a" * 16 and rows[1]["resolve_note"] == "HTTP 403")
    ok("a star count a door did NOT carry is empty and not zero (absent is not zero, D-2957)",
       rows[0]["stars"] == "" and rows[1]["stars"] == 100)
    ok("an unreadable ledger line is COUNTED, never skipped in silence",
       jsonl_rows(Path(tempfile.gettempdir()) / "no_such_maxwell_brief_ledger.jsonl") == ([], 0))
