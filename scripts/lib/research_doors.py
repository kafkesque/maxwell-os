#!/usr/bin/env python3
"""research_doors.py - THE DOOR LAYER: which sources exist, which may be queried, and the walk that asks them
(D-3341; split out of `scripts/research_ref.py` under BUG-746 / T-221).

WHY THIS SPLIT, AND WHY NOW. `scripts/research_ref.py` reached 105,970 B - past the deep-tier R5 source cap of
100,000 chars declared in `config/r5_review_gate.yaml`. The cap is not a taste: MEASURED 2026-10-12, 98,664 chars
returned a verdict (APPROVE) while 152,853 chars returned HTTP 400 from the oMLX server, and the crash was recorded
as a REJECT with no verdict at all - a file that cannot be REVIEWED is a file the commit rail refuses (VERDICT
SIZE_GUARD is not an APPROVE). Raising the cap would re-open that crash by definition, so the debt is retired by
SPLITTING, which is the repository's declared idiom for exactly this (the same move produced `research_parsers.py` and
`research_refs.py` under BUG-1287, and `research_judgement.py` under T-221).

WHAT IS HERE AND WHAT IS NOT. Here: the register's door readers (`register`, `resolve_pointer`, `doors_in`,
`refused_in`), the acquisition config with the research ceiling applied (`transport_cfg`), the never-evidence refusal
at the point a URL becomes a row, the row-level echo clause (BUG-1292) and `search` - the one walk that asks a door.
NOT here: the store (`research_refs.py`), the parsers (`research_parsers.py`), the judgement rules
(`research_judgement.py`), the door's ACCESS declaration (`research_access.py`, D-3341) and every verb that composes
them (`scripts/research_ref.py`: resolve, verify, brief, verdict, canary, check).

The split is a pure MOVE: no behaviour changed with it, and the controls that prove the moved rules (`_refuse_never_evidence`
and `_rows_name_the_question`) still run from `scripts/research_ref.py --selftest`, which is the ladder a reader
already runs.
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml

from pipeline.acquisition import net
from pipeline.acquisition.config import AcquisitionError, load_config
from scripts.lib import research_access, research_lanes
from scripts.lib.research_judgement import body_mentions_query, query_terms, subject_hits
from scripts.lib.research_parsers import PARSERS, Candidate, never_evidence_class
from scripts.lib.research_refs import settings

REGISTER = Path(__file__).resolve().parents[2] / "config" / "research_sources.yaml"
WRITER = "scripts/lib/research_doors.py"
#: The access vocabulary a door must carry to be QUERYABLE by this layer. ONE home: the readers below, the register
#: check and the selftest all import it from here (C12 - a vocabulary with two homes drifts).
QUERYABLE_ACCESS = {"api", "scrape"}


# ── the register: which doors exist, what they answer, and whether they may be queried ─────────────────────────
def register() -> dict[str, Any]:
    """The register, refused unless it carries the discovery section this door reads (D-3034)."""
    document = yaml.safe_load(REGISTER.read_text(encoding="utf-8")) or {}
    doors = document.get("discovery_sources")
    if not isinstance(doors, dict) or not doors:
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): config/research_sources.yaml#discovery_sources is absent - "
                         "the door would be choosing sources it cannot name, which is the prose-list state D-3080 "
                         "replaced with a register (D-3324)")
    return document


def resolve_pointer(document: dict[str, Any], block: dict[str, Any]) -> dict[str, Any]:
    """Follow `from: <section>.<name>` so a door already declared elsewhere is CITED, never re-typed (C12).

    WHY A POINTER AND NOT A COPY. `paper_sources.arxiv` already declares the arXiv API's URL and its access. A
    discovery row that re-typed that URL would be two homes for one fact: the day arXiv moves its endpoint, one copy
    updates and the other silently keeps querying a dead address - the BUG-1243 shape (a declaration a reader can
    quote against itself). So the discovery row declares only what is NEW about it (its lane, its discovery role,
    today's reading); everything else is resolved through the pointer.
    """
    pointer = str(block.get("from") or "")
    if not pointer:
        return block
    section, _, name = pointer.partition(".")
    target = ((document.get(section) or {}).get(name)) if section and name else None
    if not isinstance(target, dict):
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): a door declares `from: " + pointer + "` but the register has "
                         "no such source - a pointer that resolves to nothing is a door with no address (D-3034)")
    merged = dict(target)
    merged.update({k: v for k, v in block.items() if k != "from"})
    return merged


def doors_in(lane: str) -> list[tuple[str, dict[str, Any]]]:
    """Every declared door that may be queried for `lane`, in register order, with its refusal reason excluded."""
    document = register()
    found: list[tuple[str, dict[str, Any]]] = []
    for name, block in (document.get("discovery_sources") or {}).items():
        block = resolve_pointer(document, dict(block or {}))
        if str(block.get("lane") or "") != lane:
            continue
        if str(block.get("access") or "") not in QUERYABLE_ACCESS:
            continue
        if not block.get("api_url"):
            continue
        if block.get("usable") is False:
            continue
        if str(block.get("role") or "discovery") not in {"discovery", "both"}:
            continue
        found.append((str(name), block))
    return found


def refused_in(lane: str) -> list[tuple[str, str]]:
    """The doors that exist for this lane and CANNOT be queried, each with the register's own reason (never silent)."""
    document = register()
    out: list[tuple[str, str]] = []
    for name, block in (document.get("discovery_sources") or {}).items():
        block = resolve_pointer(document, dict(block or {}))
        if str(block.get("lane") or "") != lane:
            continue
        if (str(block.get("access") or "") in QUERYABLE_ACCESS and block.get("api_url")
                and block.get("usable") is not False
                and str(block.get("role") or "discovery") in {"discovery", "both"}):
            continue
        marker = " [NOT USABLE TODAY]" if block.get("usable") is False else ""
        out.append((str(name) + marker, str(block.get("why") or block.get("access") or "no access declared")))
    return out


# ── the two verbs that touch a socket ─────────────────────────────────────────────────────────────────────────
def transport_cfg() -> dict[str, Any]:
    """The acquisition config with the RESEARCH ceiling applied - one transport, a stricter limit for this object."""
    cfg = load_config()
    download = dict(cfg.get("download") or {})
    download["max_bytes"] = int(settings()["max_bytes"])
    download["timeout_s"] = int(settings()["timeout_s"])
    return {**cfg, "download": download}


def _refuse_never_evidence(candidates: list[Candidate], hosts: dict[str, list[str]],
                           door: str) -> tuple[list[Candidate], str]:
    """Drop never-evidence hosts and return the ONE note that names the refused classes (D-3340, T-329/T-330).

    A login wall, an account portal or a consent interstitial is structurally not a source, so it is refused at the
    point a URL would become a row - before dedupe, before ranking, before any byte is fetched for it. The note is
    per-door and counted by class, because ten rows from one door are one finding, not ten.
    """
    kept: list[Candidate] = []
    counts: dict[str, int] = {}
    for candidate in candidates:
        cls = never_evidence_class(candidate.url, hosts)
        if cls:
            counts[cls] = counts.get(cls, 0) + 1
        else:
            kept.append(candidate)
    if not counts:
        return candidates, ""
    detail = ", ".join(cls + "=" + str(n) for cls, n in sorted(counts.items()))
    return kept, (door + ": REFUSED " + detail + " never-evidence host(s) - a login wall, account portal or consent "
                  "wall is not citable evidence (D-3340)")


def _rows_name_the_question(candidates: list[Candidate], terms: list[str]) -> list[Candidate]:
    """The rows of a SCRAPE door that NAME the question - the echo guard one level below the body (BUG-1292).

    WHY A SECOND CLAUSE AND WHY ONLY FOR SCRAPE DOORS. `body_mentions_query` asks whether the RESPONSE names the
    query, and MEASURED 2026-11-05 it is not enough: `bing_html` answered the canary with 10 `b_algo` rows whose page
    DID carry the query (title, input value) while every row was about something else - the first was a Hungarian
    telecom sign-in page, and 0 of 10 named any term of the question. The body-level test passed them, so the brief
    would have ranked ten unrelated pages into a ledger that is append-only. A keyed API does not need this clause
    (it answered the query by construction), so the guard stays exactly where the defect was measured.
    """
    return [candidate for candidate in candidates if subject_hits(candidate, terms)]


def _door_headers(name: str, block: dict[str, Any]) -> tuple[dict[str, str], str]:
    """The request headers a door's declaration requires, and the note when it may not be asked at all (D-3341).

    A KEYED DOOR WITH NO KEY IS NOT A FAULT, IT IS A REFUSAL: `auth: env:BRAVE_API_KEY` is the spelling of "the
    operator opts in" (C22), so a lane whose only door is unkeyed reads SILENT with this note beside it rather than
    crashing the run or - worse - answering with an empty key and reporting the vendor's 401 as a broken door.
    """
    try:
        return research_access.headers_for(block, research_access.key_of(block)), ""
    except SystemExit as refusal:
        return {}, name + ": " + str(refusal).split("): ", 1)[-1][:200]


def search(query: str, lanes: list[str], limit: int) -> tuple[list[Candidate], list[str]]:
    """Walk every queryable door in the declared lanes and return candidates plus the refusals that were DECLARED.

    A failing door is reported and the ladder CONTINUES (a transport failure on one source is not a verdict about
    the query). What is never done is inventing a candidate to fill the row: an empty lane says so.
    """
    cfg = transport_cfg()
    hosts = research_lanes.never_evidence_hosts(register())
    terms = query_terms(query)
    moment = datetime.now(UTC)
    found: list[Candidate] = []
    notes: list[str] = []
    for lane in lanes:
        if research_lanes.lane_state(register(), lane) != "live":
            #: A PARK stops the SCHEDULE, never an explicit ask (D-3335): `search --lanes web` is a person asking, so
            #: it is walked - and the park is PRINTED beside the answer, because a lane decided against that answers
            #: anyway is the one reading a later session would misread as "the park was lifted".
            notes.append(lane + ": PARKED by " + str(((register().get("lanes") or {}).get(lane) or {})
                                                     .get("parked_on") or "no decision named")
                         + " - asked because you named it explicitly (D-3335)")
        doors = doors_in(lane)
        if not doors:
            notes.append(lane + ": NO queryable door is declared - "
                         + ("; ".join(name + " (" + why[:60] + ")" for name, why in refused_in(lane))
                            or "the register declares none at all"))
        for name, block in doors:
            parser = PARSERS.get(name)
            if parser is None:
                notes.append(name + ": declared queryable but this door has NO parser - a door the tool cannot read "
                                   "is a declaration with no consumer (D-3324)")
                continue
            headers, refusal = _door_headers(name, block)
            if refusal:
                notes.append(refusal)
                continue
            #: THE DECLARED QUOTA GATES THE CALL, BEFORE IT IS SPENT (D-3337/D-3341). A metered door is asked only
            #: while the window has room, and the refusal names the budget rather than reading as a broken door.
            #: `quota_limit` and not `limit`: the enclosing `limit` is HOW MANY ROWS this door is asked for, and
            #: shadowing it here sent `count=2000` to the vendor on the first live run (MEASURED 2026-11-05, HTTP 422).
            #: THE CONTRACT THIS FILE RELIES ON, stated at the call site because the helper lives in
            #: `scripts/lib/research_access.py` and a reader of THIS file must not have to take it on faith:
            #:   * `allowance(door, block, moment)` RETURNS `(allowed, used, limit, why_not)` and never raises for a
            #:     spent month - it counts the door's own rows in the declared ledger for the window `moment` falls
            #:     in and answers "is there room"; an UNMETERED door (no `quota` cell) returns limit 0, so the
            #:     metered-only branches below are keyed on that and not on a second reading of the register;
            #:   * `ensure_ledger()` CREATES the declared ledger path as an empty file when it does not exist and is
            #:     idempotent otherwise - it writes no bytes that any row owns (there is no pre-image to lose), and it
            #:     exists so that a metered call cannot be spent into a register with nowhere to count it;
            #:   * `record(door, block, moment, outcome, query=...)` APPENDS one row through
            #:     `write_guard.append_lines` - the same suffix-proved, locked append every ledger in this repository
            #:     uses - and is a NO-OP for an unmetered door. It never writes the KEY, only the door, the time, the
            #:     slug and the outcome (C22). A failure to append raises (C16): a spend nobody can count is worse
            #:     than a failed call, because it ends the month early for a reason nobody can point at.
            allowed, used, quota_limit, spent_note = research_access.allowance(name, block, moment)
            if not allowed:
                notes.append(spent_note[:200])
                continue
            if quota_limit:
                #: THE LEDGER EXISTS BEFORE THE FIRST SPEND (D-3341): a metered query must never be sent into a
                #: register that has nowhere to count it, or the count silently starts at the second one.
                research_access.ensure_ledger()
            url = str(block["api_url"]).format(query=net.quote(query), rows=limit)
            outcome = "failed"
            try:
                body = net.read_text(url, cfg, headers=headers or None)
            except (net.NetworkRefused, AcquisitionError) as error:
                notes.append(name + ": " + str(error)[:160])
                research_access.record(name, block, moment, outcome, query=query)
                continue
            raw = parser(body, query, name, lane)
            if not raw:
                notes.append(name + ": answered but the body carried no candidate (the schema may have moved)")
                research_access.record(name, block, moment, "answered:0", query=query)
                continue
            research_access.record(name, block, moment, "answered:" + str(len(raw)), query=query)  # contract above
            candidates, refusal = _refuse_never_evidence(raw, hosts, name)
            if refusal:
                notes.append(refusal)
            if not candidates:
                continue
            if str(block.get("access")) == "scrape" and not body_mentions_query(body, query):
                #: BUG-1277: a SCRAPE door that returns rows while its response never names the query has not
                #: answered this question - it has answered a question nobody asked (a regional portal, a consent
                #: wall, a redirect). Dropped and REPORTED, because the alternative is what the register already
                #: caught: ten confident rows about Hungarian sport, ranked into a brief about retrieval.
                notes.append(name + ": DROPPED " + str(len(candidates)) + " row(s) - the response never mentions "
                                   "the query, so it is not a result page for it (BUG-1277)")
                candidates = []
            elif str(block.get("access")) == "scrape":
                #: BUG-1292: the page names the query and its ROWS do not. Measured 2026-11-05 on `bing_html`: 10
                #: rows, 0 naming any term, the first a Hungarian telecom sign-in page - the body-level guard above
                #: passed them because the shell carries the query in its title and its input value.
                named = _rows_name_the_question(candidates, terms)
                if not named:
                    notes.append(name + ": DROPPED " + str(len(candidates)) + " row(s) - the page names the query "
                                       "and NOT ONE ROW does, so the door answered a different question (BUG-1292)")
                    candidates = []
                elif len(named) < len(candidates):
                    notes.append(name + ": " + str(len(named)) + "/" + str(len(candidates)) + " row(s) name the "
                                       "question; the rest stay in the set and rank LAST, because an answer that does "
                                       "not echo the question is still an answer (BUG-1292)")
            found.extend(candidates)
    #: NO GLOBAL TRUNCATION (MEASURED 2026-11-05). This used to return `found[: limit * len(lanes)]`, which is a cap
    #: applied to a CONCATENATION - so the first lane in declared order filled every slot and the lanes after it were
    #: never even reached: the first brief reported 20 candidates and ALL 20 were papers, which silently defeated the
    #: round-robin ranking built to stop exactly that. The set is already bounded by the DECLARED product (lanes x
    #: doors x rows), and every door is asked for `rows={limit}`, so the bound lives where it belongs - in each door's
    #: own query - and not in a slice that picks a winner by position.
    return found, notes


