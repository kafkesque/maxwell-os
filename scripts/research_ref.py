#!/usr/bin/env python3
"""research_ref.py - the RESEARCH REFERENCE door: find a source, LAWFULLY fetch it, and keep the bytes that a
claim can be checked against (D-3324).

WHY THIS EXISTS (the defect it answers, measured 2026-11-05)
    The advisory path had a DISCOVERY hole and an EVIDENCE hole, and they were being reported as one thing.
      * DISCOVERY. `governance/NOT-YET-EVALUATED-RESEARCH.md` retired four doors on the strength of a FAILED
        ATTEMPT rather than a reading of the door: DuckDuckGo and SearXNG as "CAPTCHA", Bing and the arXiv export
        API as "robots.txt". MEASURED 2026-11-05 14:40 CET from this machine, the same three doors answer 200 with
        real content (DDG html 10 result rows + 10 snippets; Bing 10 b_algo blocks; export.arxiv.org 200 Atom feed).
        The CAPTCHA was on a PUBLIC SearXNG instance, which disables JSON by configuration, and the robots reading
        was about a different URL. A door retired on the wrong evidence is a capability the OS stops trying to use,
        permanently and silently - which is why the register now records a `measured` row per door and a `re_test`
        that can re-open the question.
      * EVIDENCE. Nothing in this repository required a market-research claim to RESOLVE. Every other register
        joins a claim to bytes (the mint's cited files must exist; a route must join an open item; D-3034). Research
        prose was the one place a URL could be typed from memory, and a typed URL is indistinguishable from an
        invented one - to a reader AND to the model that produced it. That is the slop vector, and no search engine
        fixes it.
    So the fix is not a better search: it is a REFERENCE OBJECT with bytes behind it. `search` proposes URLs;
    `resolve` fetches one and stores it content-addressed; `verify` proves the bytes still match; and `ref:<id>` is
    the only form in which a decision may rest on an external source (a decision's `research_refs:` is checked by
    the mint against this store, D-3324).

WHAT IT DELIBERATELY DOES NOT DO (C1/C3/C22, and the two attachments this design was cross-examined against)
    * NO PROXY, NO SCRAPER FLEET, NO HEADLESS BROWSER, NO HOSTED READER. A residential proxy pool, a rented SearXNG
      VPS, a hosted paywall bypass and `r.jina.ai` all put the owner's queries - and often the owner's text - inside
      a third party's retention policy. That is a C3 breach with a research trail attached, and the register already
      refuses those lanes by name (D-3038: hosted_paywall_proxies, nopecha).
    * NO CAPTCHA SOLVING. A captcha is the site saying "not this way"; the honest answer is a different door, and the
      ladder has three. Paying a solver to answer it is the one place this OS would be BUYING capability.
    * NO SUMMARY, EVER. The tool returns titles, URLs and the archived extract. What a source SAYS is the caller's
      claim to make and quote, not this tool's to paraphrase - a summariser here would be the slop generator the
      store exists to prevent.
    * NO SECOND HTTP SURFACE. Every byte is fetched through pipeline.acquisition.net (the lane's ONE transport, C21),
      so the user agent, the timeout, the size ceiling and the failure vocabulary are declared in one place.

THE THREE ADDRESSES (ontology: a door is classified by ROLE and ACCESS, never by brand)
    role `discovery` - proposes a URL. Never citable itself (a SERP is an opinion about relevance).
    role `authority` - a citable source whose own bytes are the evidence (a paper, a repo, a package page).
    role `both`      - a source that does both (the arXiv API is how a paper is FOUND and what a DOI is CHECKED on).
    A door is usable only if `access` is `api` or `scrape`; `credential`/`browser`/`manual` doors are refused by
    name with their reason, because a register that silently skips them reads as "no such source".

USAGE
    python3 scripts/research_ref.py search  --query Q [--lanes papers,code,registry,discourse] [--limit N] [--json]
        (the declared lanes are read from config/research_sources.yaml#lanes; `web` is PARKED by D-3335 and
         is refused by research-brief while parked, though an explicit `search --lanes web` still reads it)
    python3 scripts/research_ref.py resolve --url U [--source S] [--query Q] [--json]
    python3 scripts/research_ref.py resolve-top --query Q [--lanes ...] [--n N]
    python3 scripts/research_ref.py research-brief --query Q [--lanes ...] [--per-door N] [--resolve-top N]
    python3 scripts/research_ref.py verify  [--re-fetch]
    python3 scripts/research_ref.py --check          # the register: every declared door resolves (D-3034)
    python3 scripts/research_ref.py --selftest

EXIT: 0 ok | 1 fault(s) | 2 the register or the store is unreadable/incomplete (C16: never silent).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from pipeline.acquisition import net  # noqa: E402  (the lane's ONE transport, C21)
from pipeline.acquisition.config import AcquisitionError  # noqa: E402
from pipeline.stamp import (  # noqa: E402  (R14: the brief's receipt names the commit it was cut from)
    get_git_commit,
)
from scripts.lib import (  # noqa: E402  (lanes = D-3335; write_guard = D-401/I1)
    research_access,
    research_lanes,
    write_guard,
)
from scripts.lib import (  # noqa: E402
    research_refs as refs,  # the PURE reader the mint shares (see the module docstring)
)
from scripts.lib.research_doors import (  # noqa: E402 - the DOOR layer, split out under BUG-746/T-221
    QUERYABLE_ACCESS,
    _refuse_never_evidence,
    _rows_name_the_question,
    register,
    resolve_pointer,
    search,
    transport_cfg,
)
from scripts.lib.research_judgement import (  # noqa: E402 - D-401/I1: same import-order rule as above
    _seq_of,
    body_mentions_query,
    brief_knobs,
    judge_parts,
    lexical_hits,
    protected_refs,
    query_terms,
    standing_verdicts,
    subject_hits,
    verdict_knobs,
    verdict_problems,
)
from scripts.lib.research_parsers import (  # noqa: E402 - D-401/I1 (BUG-1287 split)
    PARSERS,
    Candidate,
    _p_bing,
    _p_ddg,
    _p_searx,
    canonical_url,
    extract_text,
    never_evidence_class,
    unwrap_redirect,
)
from scripts.lib.research_refs import (  # noqa: E402
    REF_PREFIX,
    display,
    held_bytes,
    index_path,
    load_index,
    problems_for_row,
    ref_of,
    ref_problems,
    retention_state,
    settings,
    store_dir,
    store_dirs,
)

#: `REGISTER` now lives in the DOOR layer (`scripts/lib/research_doors.py#REGISTER`) with the readers that use it;
#: `ACQ_CONFIG` stays here because it is the home of the BRIEF/verdict settings this file composes.
ACQ_CONFIG = ROOT / "config" / "acquisition.yaml"
WRITER = "scripts/research_ref.py"

#: The lanes a research pass may reach, and the access vocabulary a door must carry to be QUERYABLE. Both now live
#: in the DOOR layer (`scripts/lib/research_doors.py`) and are imported above rather than restated here, because a
#: vocabulary with two homes is the drift C12 forbids. The store itself - the token spelling, the id derivation, the
#: index reader and the row <-> bytes join - lives in `scripts/lib/research_refs.py`, because the MINT reads it and
#: the mint must not import a transport (BUG-589: the mutation fixture carries scripts/ and config/ but NOT
#: pipeline/, so a mint that imported the door turned four of that gate's baselines red for a missing input and the
#: gate blamed the mutations). LANES and LIVE_LANES are DERIVED from the declared lane objects (D-3335) below.

def _lane_state(lane: str) -> str:
    """The declared state of one lane: 'live' unless the register says otherwise."""
    return research_lanes.lane_state(register(), lane)


LANES = research_lanes.lanes(register())
LIVE_LANES = research_lanes.live_lanes(register())


def verify_written(path: Path, digest: str, size: int) -> None:
    """C6, applied to the one write the guard cannot make: RE-READ the bytes and prove they are the ones we named.

    A write nobody verified is a write that can fail silently - and here the failure would be uniquely poisonous,
    because the store's DIRECTORY NAME is the digest. A body that does not hash to the name of its own directory is a
    store asserting something false about its contents, so the file is REMOVED and the door refuses (C16) rather than
    leaving evidence a later citation would trust.
    """
    held = hashlib.sha256(path.read_bytes()).hexdigest()
    written = path.stat().st_size
    if held != digest or written != size:
        path.unlink(missing_ok=True)
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): the body landed at " + display(path) + " hashes to "
                         + held[:16] + " (" + str(written) + " B) but its directory claims " + digest[:16]
                         + " (" + str(size) + " B) - removed, because a store whose directory name is a LIE is worse "
                           "than an absent file (C6)")


def resolve(url: str, *, source: str = "", query: str = "", lane: str = "") -> dict[str, Any]:
    """Fetch one URL through the lane's transport and store its bytes under their own sha256 (C6).

    IDEMPOTENT BY CONSTRUCTION: the directory is the digest, so resolving the same bytes twice writes the same
    paths and appends ONE index row - checked before the append, so a re-run cannot inflate the ledger.
    """
    cfg = transport_cfg()
    incoming = store_dir() / ".incoming"
    incoming.mkdir(parents=True, exist_ok=True)
    scratch = incoming / "body.part"
    landed = net.download(canonical_url(url), scratch, cfg)
    digest = str(landed["sha256"])
    ref = ref_of(digest)
    target = store_dir() / ref
    target.mkdir(parents=True, exist_ok=True)
    body_path = target / "body"
    #: THE ONE WRITE THE GUARD CANNOT MAKE, AND WHY THAT IS NOT AN EXEMPTION. `write_guard` writes ROWS, LINES and
    #: whole TEXT documents; it has no binary writer (a PDF/EPUB body is not utf-8), and inventing one to satisfy a
    #: rail would be the rail wearing a fix. What replaces the guard here is a STRONGER proof: the destination path IS
    #: the sha256 of the bytes (C6 atomic replace), so this file can never be overwritten with different content -
    #: a second resolve of different bytes lands in a DIFFERENT directory. The ledger, the meta and the extract all
    #: go through write_guard; only the immutable blob skips it, and it skips it by construction, not by permission.
    if not body_path.exists():
        scratch.replace(body_path)
    elif scratch.exists():
        scratch.unlink()
    verify_written(body_path, digest, int(landed["bytes"]))
    content_type = str(landed.get("content_type") or "")
    extract = extract_text(body_path.read_bytes(), content_type, int(settings()["extract_chars"]))
    write_guard.write_document(target / "extract.txt", extract, writer=WRITER, owned_keys={write_guard.OWNED_ANY})
    #: BUG-1297 (D-3347): `fetched_at` is the BIRTH of this identity, not the last time it was touched. A ref IS its
    #: bytes (the directory is the sha256), so a re-fetch of the same bytes is the same evidence seen again, and
    #: `oldest_first` must not be defeatable by touching a ref. The index row already kept the first stamp; the meta
    #: is now the second home that AGREES with it instead of the one that disagreed (8 of 99 refs, MEASURED).
    stamp = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    birth = stamp
    meta_path = target / "meta.json"
    if meta_path.exists():
        try:
            birth = str(json.loads(meta_path.read_text(encoding="utf-8")).get("fetched_at") or stamp)
        except (OSError, json.JSONDecodeError) as error:
            raise AcquisitionError("REFUSED (" + WRITER + "): " + str(meta_path) + " is not readable JSON ("
                                   + type(error).__name__ + ") - its fetched_at is this ref's birth and a re-resolve "
                                   "must not invent one") from error
    row = {
        "ref": ref, "url": canonical_url(url), "requested_url": url, "source": source, "lane": lane, "query": query,
        "http_status": 200, "content_type": content_type, "bytes": int(landed["bytes"]), "sha256": digest,
        "fetched_at": birth, "last_seen_at": stamp,
        "extract_chars": len(extract), "extract_truncated": len(extract) >= int(settings()["extract_chars"]),
    }
    write_guard.write_document(target / "meta.json", json.dumps(row, indent=1, sort_keys=True) + "\n",
                               writer=WRITER, owned_keys={write_guard.OWNED_ANY})
    index = index_path()
    index.parent.mkdir(parents=True, exist_ok=True)
    if not index.exists():
        #: The guard appends to a PRE-IMAGE; a ledger that does not exist yet has one legal pre-image - empty. Creating
        #: it here (rather than teaching the guard to create files) keeps "create the artifact" and "append to it" as
        #: the two different acts they are.
        index.touch()
    if ref not in {str(existing.get("ref")) for existing in load_index()}:
        write_guard.append_lines(index, [json.dumps(row, sort_keys=True)], writer=WRITER)
    return row


def verify(re_fetch: bool = False, adopt: bool = False) -> list[str]:
    """Every indexed ref still resolves: the row is well-formed, its body hashes, and (optionally) the SOURCE agrees.

    THE TWO DIRECTIONS ARE BOTH CHECKED, and the second is the one a naive store forgets: an index row whose bytes
    are gone is a citation nobody can read, and a directory whose bytes no row cites is evidence nobody can find -
    which is exactly the window a crash between the meta write and the ledger append leaves open (C6). `adopt`
    repairs that second case from the ref's own meta.json and SAYS SO; it never runs silently.

    A RE-FETCH MISMATCH IS CLASSIFIED, NOT CONFLATED. MEASURED 2026-11-05 13:45Z: the same GitHub issue URL answered
    twice eight seconds apart with the same 248,373 bytes and a DIFFERENT sha256, because the page embeds per-request
    markup. So "the source changed" and "this source is per-request volatile" are different findings, and reporting
    them as one would make every HTML ref look broken.
    """
    problems: list[str] = []
    rows = load_index()
    known = {str(row.get("ref") or "") for row in rows}
    for row in rows:
        problems += problems_for_row(row)
        if not re_fetch or problems_for_row(row):
            continue
        url = str(row.get("url") or "")
        try:
            scratch = store_dir() / ".incoming" / ("verify_" + str(row.get("ref")))
            scratch.parent.mkdir(parents=True, exist_ok=True)
            landed = net.download(url, scratch, transport_cfg())
        except (net.NetworkRefused, AcquisitionError) as error:
            problems.append("ref:" + str(row.get("ref")) + " COULD NOT BE RE-FETCHED (" + str(error)[:120]
                            + ") - the citation is unverified, which is not the same as wrong")
            continue
        if str(landed["sha256"]) != str(row.get("sha256")):
            volatile = "html" in str(row.get("content_type") or "")
            problems.append("ref:" + str(row.get("ref")) + " "
                            + ("RE-SERVED DIFFERENT BYTES (" if volatile else "MOVED: (")
                            + str(landed["bytes"]) + " B now vs " + str(row.get("bytes")) + " B recorded)"
                            + (" - an HTML page that embeds per-request markup is volatile by construction, so the"
                               " stored bytes remain the evidence of what was READ and no re-fetch can reproduce"
                               " them (MEASURED 2026-11-05: same URL, 8 s apart, same size, different sha)"
                               if volatile else " - re-resolve and cite the new ref, never the old one"))
    for ref in store_dirs():
        if ref in known:
            continue
        meta = store_dir() / ref / "meta.json"
        if not meta.exists():
            problems.append("ORPHAN store directory " + display(store_dir() / ref) + " carries neither an index row "
                            "nor a meta.json - bytes nobody can join to anything")
            continue
        if not adopt:
            problems.append("ORPHAN ref:" + ref + " has bytes on disk and NO index row - evidence no citation can "
                            "reach; recover it with `verify --adopt` (its meta.json is the source of truth)")
            continue
        try:
            held = json.loads(meta.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            problems.append("ORPHAN ref:" + ref + " meta.json is not JSON - cannot be adopted")
            continue
        write_guard.append_lines(index_path(), [json.dumps(held, sort_keys=True)], writer=WRITER)
        print("ADOPTED ref:" + ref + " from its own meta.json (no row cited these bytes)")
    return problems


# ── the register check: a door that cannot answer must say so in its own declaration ──────────────────────────
def canary(ask: str = "") -> int:
    """One fixed query per lane: does THIS lane answer, and does what it returns NAME the question?

    TWO CLAIMS, AND THE SECOND IS THE LESSON (BUG-1275, T-327 remedy a). This control used to ask one question -
    "did a row come back?" - and it printed 4/4 while the web lane's answer was a Gmail sign-in page, then German
    telecom forums, then Hungarian sports news. The unit was "the lane answered" and the claim a reader heard was
    "the lane answered the question"; those are different statements and only the first was being measured. A door
    that returns ten rows about something else is worse than a door that returns none, because the ladder cannot
    tell the difference and the brief RANKS the junk.

    So a lane is answering only when at least one returned candidate NAMES a term of the canary question. The
    reading distinguishes three states per lane and never collapses them: SILENT (no door produced a row), OFF-SUBJECT
    (rows came back and none was about the question), and ok (with the matched terms shown). Doors that went quiet
    inside a PASSING lane are still named, because a lane carried by one door while three are dead is a green that is
    one incident away from red - the `registry` lane was exactly that shape until BUG-1278 (three registry doors
    declared `role: authority`, therefore never asked, while a forum index and a Q&A index answered), and the shape is
    one register edit away from returning.

    `ask` NAMES ONE LANE AND ASKS IT WHATEVER ITS DECLARED STATE (D-3337). The un-park rule is "only after a canary
    reading shows the lane answering ABOUT a question", and a parked lane is by construction outside this walk - so
    without `ask` the authorising reading would have to come from a DIFFERENT verb and be reported as if it came from
    this one. When `ask` is given the lane is asked in the same shape, the park is printed beside the answer, and the
    denominator is that one lane: the reading says exactly what it measured and nothing more.

    Exit 0 all lanes answering about the question, 2 otherwise (owner-owed: a decision, not a fault).
    """
    block = settings()
    query = str(block["canary_query"])
    try:
        rows = int(block.get("canary_rows") or 0)
    except (TypeError, ValueError) as error:
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): config/acquisition.yaml#research_ref.canary_rows is "
                         + repr(block.get("canary_rows")) + " and it must be a whole number of rows (" + str(error)
                         + ") - a knob that cannot be read is a knob nobody declared (C12)") from error
    if rows < 1:
        #: Refused HERE rather than added to `research_refs.settings`' required list, because that reader is shared
        #: with the decision MINT - whose fixture carries a partial config, and a new required key there is the
        #: BUG-589 shape (a gate that went red for a missing input it never used).
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): config/acquisition.yaml#research_ref.canary_rows is absent - "
                         "the number of rows a door is asked for is a declared knob, not a choice this verb makes "
                         "(C12)")
    terms = query_terms(query)
    if not terms:
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): config/acquisition.yaml#research_ref.canary_query yields no "
                         "term above the declared floor - a canary with no vocabulary to check the answer against "
                         "cannot distinguish an answer from noise (C12)")
    if ask and ask not in LANES:
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): --canary-ask " + repr(ask) + " is not a declared lane "
                         + str(list(LANES)) + " - a lane nobody declared has no doors and would read as an empty "
                           "answer, which is the shape of a lie")
    silent: list[str] = []
    off_subject: list[str] = []
    parked: list[str] = []
    walk = (ask,) if ask else LANES
    for lane in walk:
        if _lane_state(lane) != "live" and not ask:
            #: A PARK IS NOT A FAILURE AND NOT A SILENCE (D-3335). It is printed on every run so the absence stays a
            #: decision on the record; it is excluded from the denominator because a lane nobody walks cannot answer.
            parked.append(lane)
            block = (register().get("lanes") or {}).get(lane) or {}
            print("parked  " + lane.ljust(9) + "(" + str(block.get("parked_on") or "no decision named")
                  + " - declared PARKED, not asked)")
            continue
        if ask and _lane_state(lane) != "live":
            print("asked   " + lane.ljust(9) + "(" + str(((register().get("lanes") or {}).get(lane) or {})
                                                         .get("parked_on") or "no decision named")
                  + " - declared PARKED; asked because --canary-ask named it, which is a PERSON asking)")
        candidates, notes = search(query, [lane], rows)
        matched = [candidate for candidate in candidates if subject_hits(candidate, terms)]
        quiet = len(candidates) - len(matched)
        if matched:
            best = matched[0]
            print("ok      " + lane.ljust(9) + " " + best.source + " -> " + best.url[:80]
                  + "  [names: " + ", ".join(subject_hits(best, terms)) + "]")
            if quiet:
                print("                 " + str(len(matched)) + "/" + str(len(candidates))
                      + " candidate(s) name the question; the rest do not"
                      + (" - the echo guard dropped a door's rows" if any("DROPPED" in note for note in notes) else ""))
            for note in notes:
                print("                 " + note[:170])
        elif candidates:
            off_subject.append(lane)
            print("OFF-SUBJECT " + lane.ljust(9) + "(" + str(len(candidates)) + " row(s), NONE names the question)")
            for candidate in candidates[:3]:
                print("                 " + candidate.source + ": " + candidate.title[:80])
            for note in notes:
                print("                 " + note[:170])
        else:
            silent.append(lane)
            print("SILENT  " + lane.ljust(9) + "(no declared door answered)")
            for note in notes:
                print("       " + note[:180])
    live = 1 if ask else len(LIVE_LANES)
    answered = live - len(silent) - len(off_subject)
    tail = ("; parked: " + ", ".join(parked)) if parked else ""
    if not silent and not off_subject:
        print("ok research canary: " + str(answered) + "/" + str(live)
              + (" asked lane(s) answered ABOUT " if ask else " LIVE lane(s) answered ABOUT ") + repr(query) + tail)
        return 0
    print("OWNER-OWED research canary: " + str(answered) + "/" + str(live) + " LIVE lane(s) answered ABOUT "
          + repr(query) + " - silent: " + (", ".join(silent) or "none") + "; off-subject: "
          + (", ".join(off_subject) or "none") + tail)
    return 2


def ceiling_check() -> int:
    """Print the store's RETENTION reading: 0 inside the declared ceiling, 2 over it (owner-owed, never fatal).

    WHY TRI-STATE AND NOT A FAULT. Over the ceiling the store is still CORRECT - every ref still resolves - so
    calling it a fault would teach the next session to disable the rail. What is owed is a DECISION: either prune a
    body, or raise the ceiling in config (C12: a capacity is a budget, and budgets belong to the owner). So the
    reading prints the plan and says whose act it is - the same 2 the runner's class check uses for `owner_owed`.
    """
    #: THE PROTECTION SET IS HANDED IN, NEVER RE-DERIVED HERE (D-3344). `retention_state` has no default for it, so
    #: this call is the place that has to know the rule: a ref a decision cites AND a ref a STANDING verdict rests on.
    #: Before D-3344 this line read decisions only, and 13 verdict-cited bodies were one prune away from going.
    verdicts, verdict_unreadable = jsonl_rows(ROOT / str(brief_knobs()["verdicts"]))
    if verdict_unreadable:
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): " + str(verdict_unreadable) + " unreadable verdict line(s) - a "
                         "corrupt judgement ledger cannot decide which bodies are protected")
    problems, plan = retention_state(protected_refs(verdicts))
    rows = load_index()
    sizes = held_bytes()
    block = settings()
    print("store: " + str(len(rows)) + " ref(s), " + str(len(sizes)) + " with a body, " + str(sum(sizes.values()))
          + " B of " + str(block["max_body_bytes"]) + " B declared, ceiling " + str(block["max_refs"]) + " ref(s)")
    for problem in problems:
        print("OVER-CEILING " + problem)
    if problems:
        print("PRUNE PLAN (nothing was deleted - a body is dropped only by a declared act, D-3327):")
        for step in plan:
            print("  would drop the body of " + step)
    return 2 if problems else 0


# ── THE BRIEF: the JOIN that makes a research pass an ACT instead of a habit (D-3330) ─────────────────────────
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


def jsonl_rows(path: Path) -> tuple[list[dict[str, Any]], int]:
    """Read a JSONL ledger: its rows, and how many lines were UNREADABLE (counted, never silently skipped - C16)."""
    if not path.exists():
        return [], 0
    rows: list[dict[str, Any]] = []
    unreadable = 0
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            unreadable += 1
            continue
        if isinstance(row, dict):
            rows.append(row)
        else:
            unreadable += 1
    return rows, unreadable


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


#: R14's `gen_model` column answers "which MODEL produced this row" (BUG-1286). It was written as the literal
#: string `none-deterministic` because the only judge that had ever existed was the subject gate, whose whole
#: claim is that no model ran - true then, and a LIE the moment a model judge records a judgement, permanently so,
#: because this ledger is append-only. Derived from the judge's own name instead, because the judge IS the hand:
#: a judge named `none-deterministic:<rule>` generates nothing, and any other named judge is the generating one.
NON_MODEL_JUDGE_PREFIX = "none-deterministic"


def gen_model_of(judge: str) -> str:
    """The R14 generation stamp for a judgement row, derived from its NAMED judge (pure; refuses an anonymous row)."""
    name = judge.strip()
    if not name:
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): the judgement was NOT recorded: it names no judge - the R14"
                         " gen_model column has nothing to derive from, and a row with no hand behind it is a rumour"
                         " in a ledger that cannot be corrected (append-only, R-D410)")
    return NON_MODEL_JUDGE_PREFIX if name.startswith(NON_MODEL_JUDGE_PREFIX) else name


def record_verdict(*, candidate_id: str, verdict: str, why: str, refs: list[str], by: str,
                   stance: str) -> dict[str, Any]:
    """Append ONE judgement to the verdicts ledger, or refuse with every reason at once.

    WHAT THIS FUNCTION IS NOT: it does not judge. No model is called, no score is computed, no candidate is ranked.
    The verb exists so a judgement (a human's, or a future analyzer's) has a DECLARED home with a named judge, a
    clock, a commit and its evidence - because a judgement kept in prose is a judgement that cannot be counted,
    superseded, or audited, and the lane's whole drift risk is a passing that ends in an opinion nobody can date.
    """
    stamp_model = gen_model_of(by)  # BEFORE any other work: an anonymous judgement must not reach the writer
    knobs = verdict_knobs()
    judge_kind, judge_grade, _ = judge_parts(by, knobs)  # D-3336: the hand's kind and sovereignty, on the row
    candidate_rows, unreadable = jsonl_rows(ROOT / str(knobs["candidates"]))
    known = {str(row.get("candidate_id")) for row in candidate_rows}
    verdicts, verdict_unreadable = jsonl_rows(ROOT / str(knobs["verdicts"]))
    standing = standing_verdicts(verdicts)
    problems = verdict_problems(candidate_id=candidate_id, verdict=verdict, why=why, refs=refs, judge=by,
                                known=known, standing=standing, knobs=knobs, stance=stance)
    if refs:
        #: Resolution is a SEPARATE refusal from admissibility: a ref that is spelled right and has no bytes is the
        #: citation-that-names-nothing this repository has already paid for once (D-3329).
        problems.extend(ref_problems(refs))
    if problems:
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): the judgement was NOT recorded:\n  - "
                         + "\n  - ".join(problems))
    candidate = next(row for row in candidate_rows if str(row.get("candidate_id")) == candidate_id)
    stamp = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    row: dict[str, Any] = {
        "schema_version": "1",
        "gen_model": stamp_model,  # R14: derived from the judge (BUG-1286), never assumed deterministic
        "judge_kind": judge_kind,  # D-3336: none-deterministic / human / model (who judged)
        "judge_grade": judge_grade,  # D-3336: decision / evidence (a cloud model is evidence, never a decision's basis)
        "pipeline_commit": get_git_commit(),
        "candidate_id": candidate_id,
        #: ONE MORE THAN THE HIGHEST, never `len(rows)+1`: a ledger with sequences 1 and 5 followed by a count would
        #: hand out 3, and the new judgement would be RECORDED and then never STAND - a judgement silently lost, which
        #: the audit of this very verb caught before it was committed.
        "verdict_seq": max([_seq_of(prior) for prior in verdicts
                            if str(prior.get("candidate_id")) == candidate_id] or [0]) + 1,
        #: D-3334: WHAT THE SOURCE IS, beside what we will do. Two axes, one row - see verdict_problems.
        "stance": stance,
        "verdict": verdict,
        "verdict_by": by,
        "verdict_at": stamp,
        "why": why.strip(),
        "refs": refs,
        "question": str(candidate.get("question") or ""),
        "url": str(candidate.get("url") or ""),
        "canonical_url": str(candidate.get("canonical_url") or ""),
        "candidate_ref": str(candidate.get("ref") or ""),
        "unreadable_prior_lines": unreadable + verdict_unreadable,
    }
    path = ROOT / str(knobs["verdicts"])
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        path.touch()
    write_guard.append_lines(path, [json.dumps(row, sort_keys=True)], writer=WRITER)
    return row


def verdict_state(question: str = "") -> int:
    """The reading that PROVES the third role exists: per question, how many candidates are judged, and how.

    THREE WAYS THIS READING REFUSES TO BE GREEN, each because the alternative is a number that cannot move:

    * an ABSENT or EMPTY candidate ledger is a FAULT, not "everything judged". Measured in the audit of this verb:
      pointed at a path that does not exist it printed `ok ... 0 unjudged of 0 enumerated` and exited 0, so a
      deleted evidence base and a fully judged lane were indistinguishable (C16: the ledger is the claim).
    * a `--question` that matches NO candidate row is a FAULT too. A typo that silently clears the backlog is the
      same lie with better manners.
    * a standing row whose WORD is outside the declared vocabulary, or whose why is below the declared floor, is
      NOT evidence of judgement - it is an inadmissible row somebody hand-appended - so it is counted INADMISSIBLE
      and its candidate stays OWED. Otherwise the four refusals would be policed at the writer and ignored by the
      reader, which is the shape of every check that only the honest path goes through.

    Exit 0 when every candidate of every question carries an admissible standing verdict, 2 when work is owed, 1 when
    the LEDGER ITSELF cannot be read (absent, empty, unreadable line, unknown question). 2 and not 1 for backlog,
    because an unjudged candidate is the evaluator's own work and a rail that called it a fault would teach the next
    session to judge by assertion to get a green.
    """
    knobs = brief_knobs()
    candidates_path = ROOT / str(knobs["candidates"])
    verdicts_path = ROOT / str(knobs["verdicts"])
    candidates, unreadable = jsonl_rows(candidates_path)
    verdicts, verdict_unreadable = jsonl_rows(verdicts_path)
    if not candidates:
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): " + str(knobs["candidates"]) + " holds no candidate row - "
                         "an empty evidence base reads as a clean ledger, and a deleted ledger must never be able "
                         "to clear a backlog")
    words = [str(word) for word in knobs["verdict_vocabulary"]]
    floor = int(knobs["verdict_why_min_chars"])
    standing = standing_verdicts(verdicts)
    wanted = question.strip().lower()
    groups: dict[str, list[dict[str, Any]]] = {}
    for row in candidates:
        key = str(row.get("question") or "")
        if wanted and key.strip().lower() != wanted:
            continue
        groups.setdefault(key, []).append(row)
    if not groups:
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): no candidate row carries the question " + repr(question)
                         + " - " + str(len({str(row.get("question") or "") for row in candidates}))
                         + " question(s) are enumerated, and a filter that matches none of them must not report a "
                           "clean backlog (print them with no --question)")
    owed = 0
    inadmissible = 0
    for key in sorted(groups):
        rows = groups[key]
        judged: list[dict[str, Any]] = []
        for row in rows:
            verdict_row = standing.get(str(row.get("candidate_id")))
            if verdict_row is None:
                continue
            if str(verdict_row.get("verdict")) not in words or len(str(verdict_row.get("why") or "").strip()) < floor:
                inadmissible += 1
                print("   INADMISSIBLE " + str(row.get("candidate_id")) + "  verdict="
                      + repr(verdict_row.get("verdict")) + "  why=" + str(len(str(verdict_row.get("why") or "")))
                      + " char(s) - outside the declared vocabulary or below the declared floor, so it does not "
                        "count as a judgement")
                continue
            judged.append(verdict_row)
        owed += len(rows) - len(judged)
        census: dict[str, int] = {}
        for row in judged:
            census[str(row.get("verdict"))] = census.get(str(row.get("verdict")), 0) + 1
        print(key[:88])
        print("   " + str(len(rows)) + " candidate(s), " + str(len(judged)) + " judged, "
              + str(len(rows) - len(judged)) + " UNJUDGED"
              + ("   " + ", ".join(word + "=" + str(count) for word, count in sorted(census.items()))
                 if census else ""))
        for row in judged:
            print("     " + str(row.get("verdict")).ljust(17) + str(row.get("candidate_id")) + "  "
                  + str(row.get("verdict_by")).ljust(12) + str(row.get("url"))[:60])
    if unreadable or verdict_unreadable:
        print("FAIL unreadable ledger line(s): candidates=" + str(unreadable) + " verdicts=" + str(verdict_unreadable)
              + " - a corrupt ledger cannot report a clean backlog (C16)")
        return 1
    print(("ok " if not owed else "OWED ") + "research verdicts: " + str(owed) + " candidate(s) unjudged of "
          + str(sum(len(rows) for rows in groups.values())) + " enumerated"
          + ("" if not inadmissible else " (" + str(inadmissible) + " inadmissible row(s) counted as UNJUDGED)"))
    return 0 if not owed else 2


def check_register() -> list[str]:
    """Every declared door names the shape it must: an access, a lane, a reason, and a MEASURED row or a candidate mark."""
    problems: list[str] = []
    document = register()
    for section in ("discovery_sources",):
        for name, block in (document.get(section) or {}).items():
            block = resolve_pointer(document, dict(block or {}))
            if not block.get("lane"):
                problems.append(name + ": declares no `lane` - a door that belongs to no lane is never queried and "
                                       "never missed (D-3324)")
            if str(block.get("access") or "") not in {"api", "scrape", "browser", "credential", "captcha",
                                                      "manual", "none"}:
                problems.append(name + ": access " + repr(block.get("access")) + " is outside the declared "
                                                                                "vocabulary")
            if not block.get("why"):
                problems.append(name + ": carries no `why` - a source without its reason cannot be re-judged "
                                       "(D-3038)")
            measured = block.get("measured") or {}
            if not measured.get("at"):
                problems.append(name + ": carries no `measured.at` - an unmeasured door is a CLAIM, not a reading "
                                       "(D-2956)")
            if str(block.get("role") or "") not in {"discovery", "authority", "both"}:
                problems.append(name + ": role " + repr(block.get("role")) + " is outside {discovery, authority, "
                                "both} - a door is classified by what it MAY BE CITED FOR, and an unclassified one "
                                "is either a SERP trusted as evidence or a paper treated as a suggestion (D-3324)")
            if str(block.get("access") or "") in QUERYABLE_ACCESS and block.get("usable") is not False:
                if not block.get("api_url"):
                    problems.append(name + ": is queryable but names no `api_url` - the tool would query nothing")
                if name not in PARSERS:
                    problems.append(name + ": is queryable but has NO parser in " + WRITER
                                    + " - a declaration with no consumer (D-3324)")
            if block.get("usable") is False and not block.get("why"):
                problems.append(name + ": is marked not usable but carries no `why` - a door switched off without "
                                       "its reading is a door nobody can switch back on (D-3034)")
            #: D-3341: the ACCESS clauses of a keyed door, checked HERE so a fault is found by the rail rather than by
            #: a 401 during a brief. `research_access` refuses these shapes at call time too; the two readers must
            #: agree, and the only way to make them agree is to ask the same module (C12: one home, two callers).
            try:
                scheme, variable = research_access.declared_auth(block)
                #: A DOOR THAT CANNOT BE ASKED NEEDS NO HEADER. `access: credential`/`browser`/`manual` doors are
                #: refused by `doors_in` before any request is built, so requiring a header there would be a fault
                #: reported against a declaration nobody can use - the BUG-589 shape (a gate red for an input it
                #: never used). The check binds exactly the doors this tool may query.
                askable = (str(block.get("access") or "") in QUERYABLE_ACCESS
                           and block.get("usable") is not False and bool(block.get("api_url")))
                if scheme == "env" and askable:
                    if not str(block.get("auth_header") or "").strip():
                        problems.append(name + ": declares `auth: env:" + variable + "` but NO `auth_header` - which "
                                               "header carries a vendor's token is the vendor's fact and must be "
                                               "declared beside the key (C12)")
                    if str(block.get("auth_format") or "raw") not in research_access.AUTH_FORMATS:
                        problems.append(name + ": auth_format " + repr(block.get("auth_format")) + " is outside "
                                               + str(list(research_access.AUTH_FORMATS)))
                quota = research_access.quota_of(block)
                if quota is not None and not (block.get("measured") or {}).get("limit"):
                    problems.append(name + ": declares a `quota` but its `measured` row records no reading - a budget "
                                           "with no instrument beside it is a number nobody can re-take (D-3273)")
            except SystemExit as refusal:
                problems.append(name + ": " + str(refusal).split("): ", 1)[-1][:200])
    return problems


# ── controls: every claim above is driven from a fixture, no socket ───────────────────────────────────────────
def selftest() -> int:
    """Run the declared controls. A control that cannot fire is not a control (BUG-548's shape)."""
    import tempfile

    checks: list[tuple[str, bool]] = []

    def ok(name: str, condition: bool) -> None:
        checks.append((name, bool(condition)))

    ok("a ref id is the first 16 hex of the digest", ref_of("a" * 64) == "a" * 16)
    try:
        ref_of("not-a-digest")
        ok("a non-digest is refused", False)
    except ValueError:
        ok("a non-digest is refused", True)
    ok("canonical_url drops the fragment", canonical_url("https://A.example/x/#frag") == "https://a.example/x")
    ok("canonical_url drops tracking params",
       canonical_url("https://a.example/x?utm_source=t&q=1") == "https://a.example/x?q=1")
    ok("canonical_url keeps meaningful order",
       canonical_url("https://a.example/x?b=2&a=1") == "https://a.example/x?b=2&a=1")
    ok("ddg wrapper is unwrapped",
       unwrap_redirect("//duckduckgo.com/l/?uddg=https%3A%2F%2Fexample.org%2Fp&rut=z")
       == "https://example.org/p")
    ok("a plain url is left alone", unwrap_redirect("https://example.org/p") == "https://example.org/p")
    #: THE CANDIDATE ROW'S CELLS AND THE THREE LEGS THAT HOLD ITS BYTES (D-3344 / T-333). Each control fires on a
    #: DISTINCT fact: which leg answered, that a dead leg cannot mask a live one, that the protection set reads BOTH
    #: citers and honours `latest_wins`, and that a declaration describing a different rule is REFUSED.
    from scripts.lib import research_judgement as judgement

    cid = "0123456789abcdef"
    legs_row = judgement.body_ref({"ref": "ref:" + cid}, {"refs": ["ref:" + "f" * 16]}, {"https://u": "e" * 16})
    ok("body_ref answers from the candidate row FIRST", legs_row == "ref:" + cid)
    legs_verdict = judgement.body_ref({"url": "https://u"},
                                      {"refs": ["ref:" + "f" * 16]}, {"https://u": "e" * 16})
    ok("body_ref falls back to the STANDING VERDICT's ref", legs_verdict == "ref:" + "f" * 16)
    legs_index = judgement.body_ref({"url": "https://u/"}, None, {"https://u": "e" * 16})
    ok("body_ref finds the STORE INDEX when neither ledger carries one (the resolved-but-unjudged case)",
       legs_index == "ref:" + "e" * 16)
    live = judgement.body_ref({"ref": "ref:" + cid, "url": "https://u"}, None, {"https://u": "e" * 16},
                              exists=lambda digest: digest == "e" * 16)
    ok("a leg whose bytes are GONE cannot mask a later leg that has them", live == "ref:" + "e" * 16)
    protected = judgement.protected_refs([{"candidate_id": "a", "verdict_seq": 1, "refs": ["ref:" + cid]},
                                          {"candidate_id": "a", "verdict_seq": 2, "refs": ["ref:" + "f" * 16]}],
                                         cited={"e" * 16})
    ok("the protection set reads decisions AND the STANDING verdict, and drops a superseded ref",
       protected == {"e" * 16, "f" * 16})
    gap = judgement.brief_time_gap([{"candidate_id": "a", "url": "https://u", "resolve_state": "not_attempted"},
                                    {"candidate_id": "b", "ref": "ref:" + cid, "resolve_state": "stored"}],
                                   [], {"https://u": "e" * 16})
    ok("brief_time_gap counts a body the brief never recorded, and not a row that already claims one",
       [row["candidate_id"] for row in gap] == ["a"])
    real_knobs = judgement.brief_knobs
    judgement.brief_knobs = lambda: {"candidate_cells": {"resolve_state": "brief_time_claim",
                                                         "ref": "brief_time_claim",
                                                         "body_legs": ["row_ref"]}}
    try:
        judgement.candidate_cells()
        ok("a declared leg list that differs from the implemented one is REFUSED", False)
    except SystemExit:
        ok("a declared leg list that differs from the implemented one is REFUSED", True)
    finally:
        judgement.brief_knobs = real_knobs
    ok("extract strips script bodies and tags",
       "alert" not in extract_text(b"<script>alert(1)</script><p>hi</p>", "text/html", 500)
       and "hi" in extract_text(b"<script>alert(1)</script><p>hi</p>", "text/html", 500))
    ok("extract is capped", len(extract_text(b"x" * 5000, "text/plain", 100)) == 100)
    # ── the never-evidence host denylist (D-3340, T-329/T-330): a wall is refused by HOST, never by substring ──
    hosts = {"login_walls": ["accounts.google.com", "login.microsoftonline.com"],
             "account_portals": ["myaccount.google.com"], "consent_walls": ["consent.youtube.com"]}
    ok("a login wall host names its class", never_evidence_class("https://accounts.google.com/signin", hosts)
       == "login_walls")
    ok("a subdomain of a wall host is still a wall", never_evidence_class("https://login.accounts.google.com/x",
                                                                          hosts) == "login_walls")
    ok("the search engine the wall sits under is NOT a wall (suffix, not substring)",
       never_evidence_class("https://google.com/search?q=x", hosts) == "")
    ok("a citable host is not denylisted", never_evidence_class("https://example.org/p", hosts) == "")
    ok("a URL with no host is not a claim about evidence", never_evidence_class("not a url", hosts) == "")
    kept, note = _refuse_never_evidence(
        [Candidate("web", "ddg_html", "sign in", "https://accounts.google.com/signin", "", {}),
         Candidate("web", "ddg_html", "a real page", "https://example.org/p", "", {}),
         Candidate("web", "ddg_html", "consent", "https://consent.youtube.com/m?continue=1", "", {})], hosts, "ddg_html")
    ok("the brief refuses a wall and keeps the citable page, and the note names BOTH refused classes",
       [c.url for c in kept] == ["https://example.org/p"]
       and "login_walls=1" in note and "consent_walls=1" in note and "ddg_html" in note)
    # ── the keyed door (D-3341): a vendor's JSON is read, and a page that names the query while NO row does is
    #    refused rather than ranked (BUG-1292 - the shape measured on bing_html, 10 rows / 0 naming the question) ──
    brave_body = ("{\"web\": {\"results\": [{\"title\": \"Retrieval-<strong>augmented</strong> generation\", "
                  "\"url\": \"https://example.org/rag\", \"description\": \"a <strong>survey</strong> of RAG\", "
                  "\"age\": \"1 week ago\"}]}}")
    brave_rows = PARSERS["brave_api"](brave_body, "retrieval augmented generation", "brave_api", "web")
    ok("the brave parser reads web.results and strips the vendor's markup",
       len(brave_rows) == 1 and brave_rows[0].title == "Retrieval- augmented generation"
       and "<strong>" not in brave_rows[0].note and "1 week ago" in brave_rows[0].note)
    ok("a brave body with no `web` block yields NO candidate and does not raise",
       PARSERS["brave_api"]("{\"type\": \"ErrorResponse\"}", "q", "brave_api", "web") == [])
    ok("a brave row without a url is dropped, never emitted as a citable row",
       PARSERS["brave_api"]("{\"web\": {\"results\": [{\"title\": \"t\", \"url\": \"\"}]}}", "q", "brave_api",
                            "web") == [])
    scrape_terms = ["retrieval", "augmented", "generation"]
    ok("rows that name the question pass the scrape gate",
       len(_rows_name_the_question([Candidate("web", "bing_html", "What is retrieval augmented generation",
                                              "https://e.org/a", "", {})], scrape_terms)) == 1)
    ok("a page whose rows name NONE of the question is REFUSED at row level (BUG-1292)",
       _rows_name_the_question([Candidate("web", "bing_html", "Belépés online ügyintézéshez",
                                          "https://telekom.hu/login", "", {})], scrape_terms) == [])
    # R14 / BUG-1286: the generation stamp is DERIVED from the named judge, so the first model-written judgement
    # cannot be filed as if no model acted (this ledger is append-only: a wrong stamp is permanent).
    ok("a deterministic judge generates nothing",
       gen_model_of("none-deterministic:subject-gate") == NON_MODEL_JUDGE_PREFIX)
    ok("a model judge is stamped with its own name", gen_model_of("goose/opus-4.5:read") == "goose/opus-4.5:read")
    try:
        gen_model_of("   ")
        ok("an anonymous judge is refused", False)
    except SystemExit:
        ok("an anonymous judge is refused", True)

    # the store round-trip, in a temp dir so no real evidence is touched
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "refs").mkdir()
        index = root / "refs" / "index.jsonl"
        body = b"measured bytes"
        digest = hashlib.sha256(body).hexdigest()
        ref = ref_of(digest)
        (root / "refs" / ref).mkdir()
        (root / "refs" / ref / "body").write_bytes(body)
        row = {"ref": ref, "url": "https://example.org/p", "http_status": 200, "bytes": len(body),
               "sha256": digest, "fetched_at": "2026-11-05T00:00:00Z", "source": "ddg_html"}
        (root / "refs" / ref / "meta.json").write_text(json.dumps({"sha256": digest, "raw_kept": True}),
                                                       encoding="utf-8")
        index.write_text(json.dumps(row) + "\n", encoding="utf-8")
        rows = load_index(index)
        ok("an index row round-trips", rows == [row])
        real_store, real_index = refs.store_dir, refs.index_path
        try:
            refs.store_dir = lambda: root / "refs"  # the pure reader is driven against a fixture
            refs.index_path = lambda: index
            ok("a resolvable ref passes the mint's own reader", ref_problems([REF_PREFIX + ref]) == [])
            ok("an unknown ref fires", any("NO row" in p for p in ref_problems([REF_PREFIX + "0" * 16])))
            ok("a bare url is not a citation", ref_problems(["https://example.org/p"]) != [])
            ok("a malformed ref id fires", ref_problems([REF_PREFIX + "zz"]) != [])
            (root / "refs" / ref / "body").write_bytes(b"tampered")
            ok("a body that moved fires", any("MOVED" in p for p in ref_problems([REF_PREFIX + ref])))
        finally:
            refs.store_dir = real_store
            refs.index_path = real_index

    ok("ddg html parser reads the measured markup",
       [c.url for c in _p_ddg('<a class="result__a" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fa.example%2F1">'
                              '</a><a class="result__snippet">s</a>', "q", "ddg_html", "web")]
       == ["https://a.example/1"])
    ok("bing html parser reads the measured markup",
       [c.url for c in _p_bing('<li class="b_algo"><h2><a href="https://b.example/2">T</a></h2></li>', "q",
                               "bing_html", "web")] == ["https://b.example/2"])
    ok("an empty body yields no candidate", _p_ddg("", "q", "ddg_html", "web") == [])

    # ── the canary's SECOND claim (BUG-1275, T-327): a lane answers only when it names the QUESTION ────────────
    storage = Candidate("registry", "hn_algolia", "Storage engines compared", "https://a.example/db", "rocksdb", {})
    ok("a GATE is not a substring search: `rag` inside `storage` does not make a database an answer",
       subject_hits(storage, ["rag"]) == [] and lexical_hits(storage, ["rag"]) >= 1)
    described = Candidate("code", "gh_repos", "HKUDS/LightRAG", "https://github.com/HKUDS/LightRAG",
                          "retrieval augmented generation done cheaply", {})
    ok("the subject may be named in the door's DESCRIPTION - MEASURED: the code lane's honest answers do that",
       subject_hits(described, ["retrieval"]) == ["retrieval"])
    slugged = Candidate("code", "gh_repos", "learn", "https://github.com/x/learn-retrieval-augmented-generation",
                        "", {})
    ok("a slug names its subject too, so the URL is read as text and not as a host", subject_hits(slugged,
                                                                                                ["augmented"]) ==
       ["augmented"])
    ok("a candidate that names NOTHING of the question is off-subject", subject_hits(storage,
                                                                                   ["retrieval", "generation"]) == [])
    ok("the echo guard reads the RESPONSE: a body that never names the query is not a result page for it",
       not body_mentions_query("<html>Friss hirek - Sportposzt</html>", "retrieval augmented generation"))
    ok("a body that names ONE word of the query passes the echo guard",
       body_mentions_query('<input value="retrieval augmented generation">', "retrieval augmented generation"))
    ok("the echo guard never certifies a query it cannot read (no terms => it may not refuse)",
       body_mentions_query("<html>anything</html>", "the of and"))
    searx_body = ('{"results":[{"url":"https://a.example/rag","title":"Retrieval Augmented Generation",'
                  '"content":"a survey","engines":["google","bing"]}]}')
    ok("the local SearXNG parser reads the declared JSON shape",
       [c.url for c in _p_searx(searx_body, "q", "searx_local", "web")] == ["https://a.example/rag"]
       and _p_searx(searx_body, "q", "searx_local", "web")[0].extra["engines"] == ["google", "bing"])
    ok("a SearXNG body with no results yields no candidate (the switch waits for a fact, not for a hope)",
       _p_searx('{"results":[]}', "q", "searx_local", "web") == [])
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

    # ── THE JUDGEMENT (D-3331): four refusals, one supersession rule, driven from rows and never from a ledger ──
    vknobs = {"candidates": "x", "verdicts": "y", "verdict_vocabulary": ["adapt", "reference", "reverse_engineer",
                                                                        "reject", "defer"],
              "verdict_requires_ref": ["adapt", "reference", "reverse_engineer"], "verdict_why_min_chars": 24,
              "verdict_supersession": "latest_wins",
              #: D-3334's second axis, carried in the FIXTURE too: a control that omits it would be testing a
              #: contract that no longer exists, which is the shape of a green that outlived its subject.
              "verdict_stance_vocabulary": ["evidence", "capability", "technique", "discourse", "off_subject",
                                           "unreadable"],
              #: D-3336's judge grammar, carried in the FIXTURE too (same reason as the stance vocabulary above):
              #: a control that omits it would be testing a contract that no longer exists.
              "verdict_judge_vocabulary": {"kinds": ["none-deterministic", "human", "model"],
                                           "modes": ["read", "classify"],
                                           "local_models": ["goose", "qwen"]}}
    long_why = "the README shows a licence and a retraction policy we can reuse directly"
    ok("a judgement on a candidate the lane never enumerated is REFUSED",
       any("no candidate" in problem for problem in
           verdict_problems(candidate_id="deadbeef", verdict="defer", why=long_why, refs=[], judge="goose:read", stance="discourse",
                            known={"a" * 16},
                            standing={}, knobs=vknobs)))
    ok("a sixth word is not a verdict",
       any("outside the declared vocabulary" in problem for problem in
           verdict_problems(candidate_id="a" * 16, verdict="adopt", why=long_why, stance="technique", refs=["ref:" + "a" * 16], judge="goose:read",
                            known={"a" * 16}, standing={}, knobs=vknobs)))
    ok("a judgement that names no STANCE is refused - what the source IS is not the same fact as what we will DO",
       any("stance" in problem for problem in
           verdict_problems(candidate_id="a" * 16, verdict="defer", why=long_why, refs=[], judge="goose:read",
                            known={"a" * 16}, standing={}, knobs=vknobs, stance="")))
    ok("an OFF-SUBJECT source may not be one we propose to adapt (D-3334: the two axes may not contradict)",
       any("contradicts itself" in problem for problem in
           verdict_problems(candidate_id="a" * 16, verdict="adapt", why=long_why, refs=["ref:" + "a" * 16],
                            judge="goose:read", known={"a" * 16}, standing={}, knobs=vknobs, stance="off_subject")))
    ok("an UNREADABLE source may only be DEFERRED - never adapted nor rejected, because it was never read",
       any("only honest action for an unreadable source is defer" in problem for problem in
           verdict_problems(candidate_id="a" * 16, verdict="adapt", why=long_why, refs=["ref:" + "a" * 16],
                            judge="goose:read", known={"a" * 16}, standing={}, knobs=vknobs, stance="unreadable"))
       and any("only honest action for an unreadable source is defer" in problem for problem in
               verdict_problems(candidate_id="a" * 16, verdict="reject", why=long_why, refs=[],
                                judge="goose:read", known={"a" * 16}, standing={}, knobs=vknobs, stance="unreadable"))
       and verdict_problems(candidate_id="a" * 16, verdict="defer", why=long_why, refs=[], judge="goose:read",
                            known={"a" * 16}, standing={}, knobs=vknobs, stance="unreadable") == [])
    ok("a shrug with a label is refused by the declared floor",
       any("floor" in problem for problem in
           verdict_problems(candidate_id="a" * 16, verdict="defer", why="meh", refs=[], judge="goose:read", stance="discourse",
                            known={"a" * 16},
                            standing={}, knobs=vknobs)))
    ok("a verdict that PROPOSES WORK may not rest on nothing",
       any("PROPOSES WORK" in problem for problem in
           verdict_problems(candidate_id="a" * 16, verdict="adapt", why=long_why, refs=[], stance="technique", judge="goose:read", known={"a" * 16},
                            standing={}, knobs=vknobs))
       and verdict_problems(candidate_id="a" * 16, verdict="defer", why=long_why, refs=[], judge="goose:read", stance="discourse",
                            known={"a" * 16}, standing={}, knobs=vknobs) == [])
    ok("re-recording the standing judgement is refused as inflation, not accepted as reconfirmation",
       any("already the standing one" in problem for problem in
           verdict_problems(candidate_id="a" * 16, verdict="defer", why=long_why, refs=[], judge="goose:read", stance="discourse",
                            known={"a" * 16},
                            standing={"a" * 16: {"verdict": "defer", "why": long_why, "refs": [],
                                                 "verdict_by": "goose:read", "verdict_seq": 1,
                                                 "verdict_at": "2026-11-05T00:00:00Z"}},
                            knobs=vknobs)))
    seq_rows = [{"candidate_id": "a" * 16, "verdict": "defer", "verdict_seq": 1},
                {"candidate_id": "a" * 16, "verdict": "reject", "verdict_seq": 2},
                {"candidate_id": "b" * 16, "verdict": "adapt", "verdict_seq": 1}]
    ok("the standing judgement is the LATEST append, and a mind changed once is visible",
       standing_verdicts(seq_rows)["a" * 16]["verdict"] == "reject"
       and standing_verdicts(seq_rows)["b" * 16]["verdict"] == "adapt")
    ok("a ledger row with no candidate_id is not a judgement about anything",
       standing_verdicts([{"verdict": "reject"}, {"candidate_id": "", "verdict": "defer"}]) == {})
    ok("a SEQUENCE TIE never displaces the row already standing - a corrupt or hand-edited ledger cannot win a tie",
       standing_verdicts([{"candidate_id": "c" * 16, "verdict": "reject", "verdict_seq": 2},
                          {"candidate_id": "c" * 16, "verdict": "adapt", "verdict_seq": 2}])["c" * 16]["verdict"]
       == "reject")
    ok("a sequence that is not a number sorts BELOW every readable judgement instead of crashing the reader",
       _seq_of({"verdict_seq": "two"}) == 0 and _seq_of({}) == 0 and _seq_of({"verdict_seq": 7}) == 7)
    ok("a SECOND judge recording the same verdict is corroboration, not inflation (R5: two hands, one fact)",
       verdict_problems(candidate_id="a" * 16, verdict="adapt", why=long_why, refs=["ref:" + "a" * 16], stance="technique",
                        judge="qwen:classify", known={"a" * 16},
                        standing={"a" * 16: {"verdict": "adapt", "why": long_why,
                                             "refs": ["ref:" + "a" * 16], "verdict_by": "goose:read",
                                             "verdict_seq": 1, "verdict_at": "2026-11-05T00:00:00Z"}},
                        knobs=vknobs) == [])

    # ── D-3336 / BUG-1288: the JUDGE must name itself in the declared grammar, and sovereignty is a GRADE ─────
    ok("a served model with no declared mode is refused - a model judge is <model>:<mode>",
       any("no declared mode" in problem for problem in
           verdict_problems(candidate_id="a" * 16, verdict="defer", why=long_why, refs=[], judge="goose",
                            stance="discourse", known={"a" * 16}, standing={}, knobs=vknobs)))
    ok("a free mode suffix is refused - the exact shape of the BUG-1288 defect",
       any("free suffix" in problem for problem in
           verdict_problems(candidate_id="a" * 16, verdict="defer", why=long_why, refs=[],
                            judge="deepseek-v4-flash:agent-read", stance="discourse",
                            known={"a" * 16}, standing={}, knobs=vknobs)))
    ok("a cloud model with a DECLARED mode is recorded as evidence, not refused (sovereignty is a grade, not a refusal)",
       verdict_problems(candidate_id="a" * 16, verdict="defer", why=long_why, refs=[], judge="cloud-model:read",
                        stance="discourse", known={"a" * 16}, standing={}, knobs=vknobs) == [])
    ok("judge_parts grades a local model decision, a cloud model evidence",
       judge_parts("goose:read", vknobs) == ("model", "decision", "read")
       and judge_parts("cloud-model:read", vknobs) == ("model", "evidence", "read"))
    ok("judge_parts grades the reserved prefixes decision by prefix",
       judge_parts("none-deterministic:subject-gate", vknobs) == ("none-deterministic", "decision", "subject-gate")
       and judge_parts("human:owner", vknobs) == ("human", "decision", "owner"))

    failed = [name for name, passed in checks if not passed]
    for name, passed in checks:
        print(("ok   " if passed else "FAIL ") + name)
    print(str(len(checks) - len(failed)) + "/" + str(len(checks)) + " control(s) passed")
    return 1 if failed else 0


# ── the door ─────────────────────────────────────────────────────────────────────────────────────────────────
def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Find a source, fetch it, and keep the bytes a claim is checked "
                                                 "against (D-3324).")
    parser.add_argument("--selftest", action="store_true")
    parser.add_argument("--check", action="store_true", help="verify every declared discovery door")
    parser.add_argument("--canary", action="store_true", help="one fixed query per lane: does every LANE answer?")
    #: D-3337's un-park rule, as a MECHANISM: the re-entry reading must come from the canary itself, "ONLY after a
    #: canary reading shows the lane answering ABOUT a question". A parked lane is never in the canary's own walk, so
    #: without this flag the reading that authorises the un-park could only be taken by the `search` verb - and then
    #: "the canary said so" would be a paraphrase of a different command (D-3273: a verdict may not claim more than
    #: its instrument measured).
    parser.add_argument("--canary-ask", default="",
                        help="ask ONE named lane, parked or not, and print the canary's judgement for it alone")
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    sub = parser.add_subparsers(dest="verb")

    search_parser = sub.add_parser("search", help="walk the declared doors and print citable candidates")
    search_parser.add_argument("--query", required=True)
    #: THE DEFAULT IS THE LIVE LANES (D-3335). It used to be `LANES`, which INCLUDES parked ones - so the schedule's
    #: own default walked a lane the register had decided against (MEASURED 2026-11-05: `search` without `--lanes`
    #: asked ddg_html and bing_html while `web` was parked). An explicit `--lanes web` is still honoured: a park stops
    #: the schedule, never a person asking.
    search_parser.add_argument("--lanes", default=",".join(LIVE_LANES))
    search_parser.add_argument("--limit", type=int, default=5)

    resolve_parser = sub.add_parser("resolve", help="fetch one URL into the store and print its ref")
    resolve_parser.add_argument("--url", required=True)
    resolve_parser.add_argument("--source", default="")
    resolve_parser.add_argument("--query", default="")
    resolve_parser.add_argument("--lane", default="")

    top_parser = sub.add_parser("resolve-top", help="search, then resolve the first N candidates")
    top_parser.add_argument("--query", required=True)
    top_parser.add_argument("--lanes", default=",".join(LIVE_LANES))
    top_parser.add_argument("--n", type=int, default=1)

    verify_parser = sub.add_parser("verify", help="prove every stored ref still resolves")
    verify_parser.add_argument("--re-fetch", action="store_true")
    verify_parser.add_argument("--adopt", action="store_true",
                               help="append the missing index row for store directories that no citation reaches")

    brief_parser = sub.add_parser("research-brief",
                                  help="enumerate (rung A), resolve the top N (rung C), append the candidate set, STOP")
    brief_parser.add_argument("--query", default="",
                              help="the question to ask; omit it when --from-gap names the gap that asks it")
    brief_parser.add_argument("--from-gap", default="",
                              help="fire the brief for ONE gap the ask reader (D-3345) reports as FIREABLE")
    brief_parser.add_argument("--lanes", default="", help="comma-separated; defaults to the DECLARED brief lanes")
    brief_parser.add_argument("--per-door", type=int, default=None)
    brief_parser.add_argument("--resolve-top", type=int, default=None)
    brief_parser.add_argument("--resolve-attempts", type=int, default=None)

    verdict_parser = sub.add_parser("research-verdict",
                                    help="append ONE judgement on ONE candidate, or print what is still unjudged")
    verdict_parser.add_argument("--state", action="store_true", help="print judged/unjudged per question, judge nothing")
    verdict_parser.add_argument("--question", default="", help="restrict --state to one question")
    verdict_parser.add_argument("--candidate", default="", help="the candidate_id the brief gave the row")
    verdict_parser.add_argument("--verdict", default="", help="one word from the declared vocabulary")
    #: D-3334: the SECOND axis. What the SOURCE IS, beside what we will DO. Required, and required on purpose: a
    #: ledger whose rows cannot say what kind of source they judged cannot be assembled into a reading later.
    verdict_parser.add_argument("--stance", default="",
                                help="what the SOURCE IS: evidence / capability / technique / discourse / "
                                     "off_subject / unreadable")
    verdict_parser.add_argument("--why", default="", help="the reason, above the declared floor")
    verdict_parser.add_argument("--ref", action="append", default=[], help="ref:<16 hex> this judgement rests on")
    verdict_parser.add_argument("--by", default="", help="WHO judges - required: a judgement with no judge is a rumour")

    args = parser.parse_args(argv)

    if args.selftest:
        return selftest()
    if args.canary or args.canary_ask:
        return canary(args.canary_ask)
    if args.check:
        problems = check_register()
        for problem in problems:
            print("FAULT " + problem)
        print(("ok " if not problems else "FAIL ") + "research_ref --check: "
              + str(len(register().get("discovery_sources") or {})) + " declared door(s), "
              + str(len(problems)) + " fault(s)")
        #: The RETENTION reading rides with the register reading because they are the store's two ends: the doors
        #: decide whether a ref can be MADE, the ceiling decides how much evidence is KEPT. Both are printed by the
        #: one command a scan runs, so a store that has outgrown its declaration is loud and not discovered later.
        ceiling = ceiling_check()
        return 1 if problems else ceiling
    if args.verb == "search":
        lanes = [lane.strip() for lane in args.lanes.split(",") if lane.strip()]
        unknown = [lane for lane in lanes if lane not in LANES]
        if unknown:
            raise SystemExit("FAIL-CLOSED (" + WRITER + "): lane(s) " + ", ".join(unknown) + " are not declared in "
                             + str(list(LANES)) + " - a lane nobody declared has no doors and would read as an empty "
                               "result, which is the shape of a lie")
        candidates, notes = search(args.query, lanes, args.limit)
        if args.json:
            print(json.dumps({"query": args.query, "candidates": [c.__dict__ for c in candidates], "notes": notes},
                             indent=1))
        else:
            for index, candidate in enumerate(candidates, start=1):
                print(str(index) + ". [" + candidate.lane + "/" + candidate.source + "] " + candidate.title)
                print("   " + candidate.url)
                if candidate.note:
                    print("   " + candidate.note)
            for note in notes:
                print("NOTE " + note)
            if not candidates:
                print("NO CANDIDATE. An empty result is a finding about the lane, never an invitation to recollect.")
        return 0 if candidates else 2
    if args.verb == "resolve":
        row = resolve(args.url, source=args.source, query=args.query, lane=args.lane)
        print(REF_PREFIX + str(row["ref"]) + "  " + str(row["bytes"]) + " B  " + str(row["url"]))
        print("store: " + display(store_dir() / str(row["ref"]))
              + "  (quote from extract.txt; cite the ref, not the URL)")
        if args.json:
            print(json.dumps(row, indent=1, sort_keys=True))
        return 0
    if args.verb == "resolve-top":
        lanes = [lane.strip() for lane in args.lanes.split(",") if lane.strip()]
        candidates, notes = search(args.query, lanes, max(args.n, 1))
        for candidate in candidates[: args.n]:
            try:
                row = resolve(candidate.url, source=candidate.source, query=args.query, lane=candidate.lane)
            except (net.NetworkRefused, AcquisitionError) as error:
                print("REFUSED " + candidate.url + " -> " + str(error)[:140])
                continue
            print(REF_PREFIX + str(row["ref"]) + "  " + candidate.title[:80])
        for note in notes:
            print("NOTE " + note)
        return 0
    if args.verb == "verify":
        problems = verify(args.re_fetch, args.adopt)
        for problem in problems:
            print("FAULT " + problem)
        print(("ok " if not problems else "FAIL ") + "research_ref verify: " + str(len(load_index()))
              + " ref(s), " + str(len(problems)) + " fault(s)")
        return 1 if problems else 0
    if args.verb == "research-brief":
        knobs = brief_knobs()
        #: D-3345: A GAP MAY ASK THE QUESTION, AND THE ASK READER DECIDES WHETHER IT MAY BE ASKED NOW. The reading is
        #: taken BEFORE any door is opened - every refusal it can print costs nothing, and the one this replaces cost
        #: a whole brief (5 doors x 1 query, plus up to 5 resolved bodies). The gap is named on the RECEIPT
        #: (`origin`), so "which gap did this brief answer" is a fact in the ledger and not a reconstruction from the
        #: question's words a month later, when the census that produced the gap may no longer contain the row.
        origin: dict[str, Any] = {}
        resolve_top_arg = args.resolve_top
        if args.from_gap:
            from scripts.lib import research_ask

            plan = research_ask.plan()
            row = next((item for item in plan["asks"] if str(item.get("gap_id")) == args.from_gap), None)
            if row is None:
                raise SystemExit("FAIL-CLOSED (" + WRITER + "): no gap " + repr(args.from_gap) + " in the reader's "
                                 "answer - " + str(plan["gaps"]["returned"]) + " of " + str(plan["gaps"]["offered"])
                                 + " gap(s) were offered; `scripts/research_ask.py` lists the ones it saw")
            if str(row.get("state")) != research_ask.FIRE:
                raise SystemExit("REFUSED (" + WRITER + "): gap " + args.from_gap + " is " + str(row.get("state"))
                                 + " - " + str(row.get("why")))
            args.query = str(row["question"])
            origin = {"kind": "gap", "gap_id": str(row["gap_id"]), "class": str(row["class"]),
                      "source": str(row.get("source") or "")}
            if resolve_top_arg is None:
                #: Over the store ceiling the ask becomes ENUMERATION ONLY (0 is a real value: `brief()` breaks before
                #: the first fetch), because refusing the whole ask would trade a lawful reading for no reading.
                resolve_top_arg = research_ask.resolve_top_for(plan)
        if not args.query:
            raise SystemExit("FAIL-CLOSED (" + WRITER + "): a brief needs --query or --from-gap - a question nobody "
                             "asked is not a question")
        lanes = [lane.strip() for lane in (args.lanes or ",".join(str(lane) for lane in knobs["lanes"])).split(",")
                 if lane.strip()]
        unknown = [lane for lane in lanes if lane not in LANES]
        if unknown:
            raise SystemExit("FAIL-CLOSED (" + WRITER + "): lane(s) " + ", ".join(unknown) + " are not declared in "
                             + str(list(LANES)) + " - a lane nobody declared has no doors and would read as an empty "
                               "result, which is the shape of a lie")
        #: D-3335: a PARKED lane is refused BY NAME rather than walked, and only on THIS verb. A brief writes rows
        #: into an append-only ledger, so a parked lane's candidates would rank beside live ones with nothing on the
        #: row saying the lane was decided against - the exact shape of the two-sitting green BUG-1278 was. `search`
        #: still accepts one, because an explicit read is a person asking, not the schedule walking.
        parked = [lane for lane in lanes if _lane_state(lane) != "live"]
        if parked:
            raise SystemExit("FAIL-CLOSED (" + WRITER + "): lane(s) " + ", ".join(parked) + " are declared PARKED in "
                             "config/research_sources.yaml#lanes - a brief may not write candidates from a lane the "
                             "register has decided against; name the decision that un-parks it, or walk the live "
                             "ones (" + ", ".join(LIVE_LANES) + ")")
        receipt = brief(args.query, lanes,
                        int(args.per_door if args.per_door is not None else knobs["per_door"]),
                        int(resolve_top_arg if resolve_top_arg is not None else knobs["resolve_top"]),
                        args.resolve_attempts, origin=origin)
        if args.json:
            print(json.dumps(receipt, indent=1, sort_keys=True))
        else:
            print(receipt["brief"] + "  " + str(receipt["candidates_found"]) + " found, "
                  + str(receipt["candidates_after_dedupe"]) + " after dedupe, " + str(receipt["new_rows"])
                  + " new row(s), " + str(receipt["resolved"]) + " resolved, " + str(receipt["resolve_refused"])
                  + " resolve-refused, " + str(receipt["not_attempted"]) + " not attempted")
            print("candidate set: " + receipt["candidates_ledger"] + "   verdict home: " + receipt["verdict_home"]
                  + "   (a candidate with no row there is UNJUDGED, never rejected)")
            print("vocabulary: " + ", ".join(str(word) for word in receipt["verdict_vocabulary"]))
            for note in receipt["notes"]:
                print("NOTE " + note)
            if not receipt["candidates_found"]:
                print("NO CANDIDATE. An empty brief is a finding about the DOORS, never an invitation to recollect.")
        return 0 if receipt["candidates_found"] else 2
    if args.verb == "research-verdict":
        if args.state:
            return verdict_state(args.question)
        if not (args.candidate and args.verdict and args.by and args.stance):
            raise SystemExit("FAIL-CLOSED (" + WRITER + "): a judgement needs --candidate, --verdict, --stance and "
                             "--by. A "
                             "verdict with no judge is a rumour, and one with no candidate names nothing (D-3331)")
        row = record_verdict(candidate_id=args.candidate.strip(), verdict=args.verdict.strip(),
                             why=args.why, refs=[str(ref).strip() for ref in args.ref if str(ref).strip()],
                             by=args.by.strip(), stance=args.stance.strip())
        print("RECORDED " + str(row["stance"]) + "/" + str(row["verdict"]) + "  candidate " + str(row["candidate_id"]) + "  seq "
              + str(row["verdict_seq"]) + "  by " + str(row["verdict_by"]))
        print("  " + str(row["url"])[:100])
        if row["refs"]:
            print("  rests on " + ", ".join(str(ref) for ref in row["refs"]))
        print("  ledger: " + str(verdict_knobs()["verdicts"]))
        if args.json:
            print(json.dumps(row, indent=1, sort_keys=True))
        return 0
    parser.print_help()
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
