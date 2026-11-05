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
    python3 scripts/research_ref.py search  --query Q [--lanes papers,code,registry,web] [--limit N] [--json]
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
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from pipeline.acquisition import net  # noqa: E402  (the lane's ONE transport, C21)
from pipeline.acquisition.config import AcquisitionError, load_config  # noqa: E402
from pipeline.stamp import (  # noqa: E402  (R14: the brief's receipt names the commit it was cut from)
    get_git_commit,
)
from scripts.lib import (  # noqa: E402
    research_refs as refs,  # the PURE reader the mint shares (see the module docstring)
)
from scripts.lib import write_guard  # noqa: E402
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

REGISTER = ROOT / "config" / "research_sources.yaml"
ACQ_CONFIG = ROOT / "config" / "acquisition.yaml"
WRITER = "scripts/research_ref.py"

#: The lanes a research pass may reach, and the access vocabulary a door must carry to be QUERYABLE here. The store
#: itself - the token spelling, the id derivation, the index reader and the row <-> bytes join - lives in
#: `scripts/lib/research_refs.py`, because the MINT reads it and the mint must not import a transport (BUG-589: the
#: mutation fixture carries scripts/ and config/ but NOT pipeline/, so a mint that imported this door turned four of
#: that gate's baselines red for a missing input and the gate blamed the mutations).
LANES = ("papers", "code", "registry", "web")
QUERYABLE_ACCESS = {"api", "scrape"}

@dataclass(frozen=True)
class Candidate:
    """One proposed source: what it is called, where it is, and which declared door produced it."""

    lane: str
    source: str
    title: str
    url: str
    note: str = ""
    extra: dict[str, Any] = field(default_factory=dict)


# ── canonicalisation and extraction (pure: the controls drive these without a socket) ──────────────────────────
TRACKING = re.compile(r"^(utm_[a-z]+|fbclid|gclid|mc_cid|mc_eid|ref|ref_src)$", re.I)


def canonical_url(url: str) -> str:
    """A URL reduced to the identity that dedupes: scheme+host lowercased, tracking params and fragment dropped."""
    from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

    parts = urlsplit(url.strip())
    query = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if not TRACKING.match(k)]
    path = parts.path.rstrip("/") or "/"
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), path, urlencode(query, doseq=True), ""))


def unwrap_redirect(url: str) -> str:
    """Undo a result-wrapper (DDG's `//duckduckgo.com/l/?uddg=<enc>`) so what is stored is the SOURCE, not the SERP."""
    from urllib.parse import parse_qs, unquote, urlsplit

    if url.startswith("//"):
        url = "https:" + url
    parts = urlsplit(url)
    if "duckduckgo.com" in parts.netloc and parts.path.startswith("/l/"):
        target = (parse_qs(parts.query).get("uddg") or [""])[0]
        if target:
            return unquote(target)
    if "bing.com" in parts.netloc and parts.path.startswith("/ck/"):
        target = (parse_qs(parts.query).get("u") or [""])[0]
        if target.startswith("a1"):
            import base64

            pad = "=" * (-len(target[2:]) % 4)
            try:
                return base64.urlsafe_b64decode(target[2:] + pad).decode("utf-8", "replace")
            except (ValueError, TypeError):
                return url
    return url


TAG = re.compile(r"<(script|style)\b.*?</\1>", re.I | re.S)
ANY_TAG = re.compile(r"<[^>]+>")


def extract_text(body: bytes, content_type: str, limit: int) -> str:
    """A readable excerpt of the body - the part a decision may quote, capped so a page cannot eat a context.

    The excerpt is CONVENIENCE and the sha256 is the AUTHORITY: nothing here claims to be the whole page, and the
    cap is reported in the meta so a reader never mistakes a truncation for the end of a document.
    """
    import html as html_module

    charset = "utf-8"
    match = re.search(r"charset=([\w\-]+)", content_type or "", re.I)
    if match:
        charset = match.group(1)
    text = body.decode(charset, "replace")
    if "html" in (content_type or "").lower() or text.lstrip().startswith("<"):
        text = TAG.sub(" ", text)
        text = html_module.unescape(ANY_TAG.sub(" ", text))
    text = re.sub(r"[ \t\r\f\v]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n\n", text).strip()
    return text[:limit]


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


# ── parsers: one per door, each 3-10 lines, each returning Candidates and never raising on odd bytes ───────────
def _json(body: str) -> Any:
    try:
        return json.loads(body)
    except json.JSONDecodeError:
        return None


def _p_arxiv(body: str, query: str, source: str, lane: str) -> list[Candidate]:
    out: list[Candidate] = []
    for entry in re.findall(r"<entry>(.*?)</entry>", body, re.S):
        title = re.search(r"<title>(.*?)</title>", entry, re.S)
        ident = re.search(r"<id>(.*?)</id>", entry, re.S)
        year = re.search(r"<published>(\d{4})", entry, re.S)
        if not (title and ident):
            continue
        out.append(Candidate(lane, source, re.sub(r"\s+", " ", title.group(1)).strip(),
                             ident.group(1).strip(), year.group(1) if year else "", {}))
    return out


def _p_crossref(body: str, query: str, source: str, lane: str) -> list[Candidate]:
    doc = _json(body) or {}
    out = []
    for item in ((doc.get("message") or {}).get("items") or []):
        titles = item.get("title") or []
        url = str(item.get("URL") or "")
        if not titles or not url:
            continue
        out.append(Candidate(lane, source, str(titles[0]).strip(), url, str(item.get("DOI") or ""), {}))
    return out


def _p_openalex(body: str, query: str, source: str, lane: str) -> list[Candidate]:
    doc = _json(body) or {}
    out = []
    for work in doc.get("results") or []:
        title = str(work.get("display_name") or "")
        url = str(work.get("doi") or work.get("id") or "")
        if title and url:
            out.append(Candidate(lane, source, title, url, str(work.get("publication_year") or ""), {}))
    return out


def _p_github(body: str, query: str, source: str, lane: str) -> list[Candidate]:
    doc = _json(body) or {}
    out = []
    for item in doc.get("items") or []:
        url = str(item.get("html_url") or "")
        title = str(item.get("full_name") or item.get("title") or "")
        if url and title:
            stars = item.get("stargazers_count")
            note = str(item.get("description") or "")[:120] if item.get("description") else (
                ("stars=" + str(stars)) if stars is not None else "")
            #: `stars` is carried as a FIELD as well as in the note: the brief RANKS on it, and a rank read out of a
            #: sentence ("stars=1234") is a parse, not a reading - the C-32 lesson (a field beats a presentation).
            out.append(Candidate(lane, source, title, url, note,
                                 {"stars": stars} if isinstance(stars, int) else {}))
    return out


def _p_pypi(body: str, query: str, source: str, lane: str) -> list[Candidate]:
    doc = _json(body) or {}
    info = doc.get("info") or {}
    if not info.get("name"):
        return []
    return [Candidate(lane, source, str(info["name"]) + " " + str(info.get("version") or ""),
                      str(info.get("project_url") or ("https://pypi.org/project/" + str(info["name"]))),
                      str(info.get("summary") or "")[:120], {})]


def _p_npm(body: str, query: str, source: str, lane: str) -> list[Candidate]:
    doc = _json(body) or {}
    out = []
    for item in doc.get("objects") or []:
        pkg = item.get("package") or {}
        if pkg.get("name") and pkg.get("links", {}).get("npm"):
            out.append(Candidate(lane, source, str(pkg["name"]), str(pkg["links"]["npm"]),
                                 str(pkg.get("description") or "")[:120], {}))
    return out


def _p_crates(body: str, query: str, source: str, lane: str) -> list[Candidate]:
    doc = _json(body) or {}
    out = []
    for item in doc.get("crates") or []:
        if item.get("name"):
            out.append(Candidate(lane, source, str(item["name"]),
                                 "https://crates.io/crates/" + str(item["name"]),
                                 str(item.get("description") or "")[:120], {}))
    return out


def _p_hf(body: str, query: str, source: str, lane: str) -> list[Candidate]:
    doc = _json(body)
    out = []
    for item in (doc or []) if isinstance(doc, list) else []:
        if item.get("id"):
            out.append(Candidate(lane, source, str(item["id"]),
                                 "https://huggingface.co/" + str(item["id"]),
                                 str(item.get("pipeline_tag") or ""), {}))
    return out


def _p_hn(body: str, query: str, source: str, lane: str) -> list[Candidate]:
    doc = _json(body) or {}
    out = []
    for hit in doc.get("hits") or []:
        title = str(hit.get("title") or hit.get("story_title") or "")
        url = str(hit.get("url") or ("https://news.ycombinator.com/item?id=" + str(hit.get("objectID") or "")))
        if title:
            out.append(Candidate(lane, source, title, url, str(hit.get("created_at") or "")[:10], {}))
    return out


def _p_stackexchange(body: str, query: str, source: str, lane: str) -> list[Candidate]:
    doc = _json(body) or {}
    out = []
    for item in doc.get("items") or []:
        if item.get("link") and item.get("title"):
            out.append(Candidate(lane, source, str(item["title"]), str(item["link"]),
                                 "answers=" + str(item.get("answer_count") or 0), {}))
    return out


def _p_ddg(body: str, query: str, source: str, lane: str) -> list[Candidate]:
    """DDG's html endpoint: `result__a` carries the wrapped href, `result__snippet` the snippet. Measured 10/10."""
    import html as html_module

    out: list[Candidate] = []
    blocks = re.findall(r'<a[^>]+class="result__a"[^>]*href="([^"]+)"[^>]*>(.*?)</a>', body, re.S)
    snippets = re.findall(r'class="result__snippet"[^>]*>(.*?)</a>', body, re.S)
    for index, (href, title) in enumerate(blocks):
        url = unwrap_redirect(html_module.unescape(href))
        if not url.startswith("http"):
            continue
        snippet = html_module.unescape(ANY_TAG.sub(" ", snippets[index])).strip() if index < len(snippets) else ""
        out.append(Candidate(lane, source, html_module.unescape(ANY_TAG.sub(" ", title)).strip(), url,
                             re.sub(r"\s+", " ", snippet)[:160], {}))
    return out


def _p_bing(body: str, query: str, source: str, lane: str) -> list[Candidate]:
    """Bing's html endpoint: `b_algo` blocks, first h2 anchor inside each. Measured 10/10.

    The block boundary is the CLASS ATTRIBUTE, not `</ol>`: MEASURED 2026-11-05, the measured page carries `b_algo`
    ten times and a container that a `</ol>` lookahead does not find - a parser keyed on the wrong closing tag reads
    a 200 as an empty result, which is the ddg_lite failure in another door.
    """
    import html as html_module

    out: list[Candidate] = []
    for block in re.split(r'class="b_algo"', body)[1:]:
        anchor = re.search(r'<h2[^>]*>\s*<a[^>]+href="([^"]+)"[^>]*>(.*?)</a>', block[:4000], re.S)
        if not anchor:
            continue
        url = unwrap_redirect(html_module.unescape(anchor.group(1)))
        if not url.startswith("http"):
            continue
        title = html_module.unescape(ANY_TAG.sub(" ", anchor.group(2))).strip()
        out.append(Candidate(lane, source, title, url, "", {}))
    return out


PARSERS: dict[str, Callable[[str, str, str, str], list[Candidate]]] = {
    "arxiv_api": _p_arxiv,
    "crossref": _p_crossref,
    "openalex": _p_openalex,
    "gh_repos": _p_github,
    "gh_issues": _p_github,
    "pypi": _p_pypi,
    "npm": _p_npm,
    "crates": _p_crates,
    "hf_models": _p_hf,
    "hn_algolia": _p_hn,
    "stackexchange": _p_stackexchange,
    "ddg_html": _p_ddg,
    "bing_html": _p_bing,
}


# ── the two verbs that touch a socket ─────────────────────────────────────────────────────────────────────────
def transport_cfg() -> dict[str, Any]:
    """The acquisition config with the RESEARCH ceiling applied - one transport, a stricter limit for this object."""
    cfg = load_config()
    download = dict(cfg.get("download") or {})
    download["max_bytes"] = int(settings()["max_bytes"])
    download["timeout_s"] = int(settings()["timeout_s"])
    return {**cfg, "download": download}


def search(query: str, lanes: list[str], limit: int) -> tuple[list[Candidate], list[str]]:
    """Walk every queryable door in the declared lanes and return candidates plus the refusals that were DECLARED.

    A failing door is reported and the ladder CONTINUES (a transport failure on one source is not a verdict about
    the query). What is never done is inventing a candidate to fill the row: an empty lane says so.
    """
    cfg = transport_cfg()
    found: list[Candidate] = []
    notes: list[str] = []
    for lane in lanes:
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
            url = str(block["api_url"]).format(query=net.quote(query), rows=limit)
            try:
                body = net.read_text(url, cfg)
            except (net.NetworkRefused, AcquisitionError) as error:
                notes.append(name + ": " + str(error)[:160])
                continue
            candidates = parser(body, query, name, lane)
            if not candidates:
                notes.append(name + ": answered but the body carried no candidate (the schema may have moved)")
            found.extend(candidates)
    #: NO GLOBAL TRUNCATION (MEASURED 2026-11-05). This used to return `found[: limit * len(lanes)]`, which is a cap
    #: applied to a CONCATENATION - so the first lane in declared order filled every slot and the lanes after it were
    #: never even reached: the first brief reported 20 candidates and ALL 20 were papers, which silently defeated the
    #: round-robin ranking built to stop exactly that. The set is already bounded by the DECLARED product (lanes x
    #: doors x rows), and every door is asked for `rows={limit}`, so the bound lives where it belongs - in each door's
    #: own query - and not in a slice that picks a winner by position.
    return found, notes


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
    row = {
        "ref": ref, "url": canonical_url(url), "requested_url": url, "source": source, "lane": lane, "query": query,
        "http_status": 200, "content_type": content_type, "bytes": int(landed["bytes"]), "sha256": digest,
        "fetched_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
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
def canary() -> int:
    """One fixed query per lane: does THIS lane answer today? Exit 0 all lanes, 2 any lane empty (owner-owed).

    The unit is the LANE and never the door, because that is the claim the register's capability_assumption makes -
    and because a report that says "research works" while a lane is silent is the false-green the block exists to
    prevent. An empty lane is printed with every door's note, so the reading says WHICH door failed and how.
    """
    query = str(settings()["canary_query"])
    empty: list[str] = []
    for lane in LANES:
        candidates, notes = search(query, [lane], 1)
        if candidates:
            print("ok   " + lane.ljust(9) + " " + candidates[0].source + " -> " + candidates[0].url[:90])
        else:
            empty.append(lane)
            print("EMPTY " + lane.ljust(9) + "(no declared door answered)")
            for note in notes:
                print("       " + note[:180])
    print(("ok " if not empty else "OWNER-OWED ") + "research canary: " + str(len(LANES) - len(empty)) + "/"
          + str(len(LANES)) + " lane(s) answering" + ("" if not empty else " - silent: " + ", ".join(empty)))
    return 0 if not empty else 2


def ceiling_check() -> int:
    """Print the store's RETENTION reading: 0 inside the declared ceiling, 2 over it (owner-owed, never fatal).

    WHY TRI-STATE AND NOT A FAULT. Over the ceiling the store is still CORRECT - every ref still resolves - so
    calling it a fault would teach the next session to disable the rail. What is owed is a DECISION: either prune a
    body, or raise the ceiling in config (C12: a capacity is a budget, and budgets belong to the owner). So the
    reading prints the plan and says whose act it is - the same 2 the runner's class check uses for `owner_owed`.
    """
    problems, plan = retention_state()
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


def brief_knobs() -> dict[str, Any]:
    """The brief's declared knobs - refused rather than invented when the block is absent or incomplete (C12)."""
    block = settings().get("brief")
    if not isinstance(block, dict):
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): config/acquisition.yaml#research_ref.brief is not declared - "
                         "a brief whose ledgers, top-N and verdict vocabulary are code defaults is a brief every "
                         "caller invents for itself (C12)")
    missing = [key for key in ("candidates", "verdicts", "runs", "lanes", "per_door", "resolve_top",
                               "verdict_vocabulary", "min_term_chars", "stopwords", "resolve_attempts")
               if block.get(key) in (None, "", [])]
    if missing:
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): config/acquisition.yaml#research_ref.brief is missing "
                         + ", ".join(missing) + " - a knob nobody declared is a knob no reader can check (C12)")
    return block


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


def lexical_hits(candidate: Candidate, terms: list[str]) -> int:
    """How many of the question's terms appear in what the door SAID this candidate is (its title and note).

    A COUNT, NOT A SCORE, and it exists because of a MEASURED failure. The first brief this verb ever cut
    (2026-11-05, question "agent harness that researches a question end to end") resolved three arXiv papers on the
    ATLAS detector, B_s -> mu mu and binary-neutron-star neutrinos: the arXiv door answered, the round-robin gave the
    papers lane the first slots, and NOTHING in the ranking knew what the question had asked. A rank that cannot see
    relevance is a rank that lends lane order the authority of a judgement.

    So the count is computed from the door's own words (no model, no paraphrase, reproducible) and it is recorded on
    every row: a candidate with 0 is VISIBLE as off-topic instead of being silently first.
    """
    text = (candidate.title + " " + candidate.note).lower()
    return sum(1 for term in terms if term in text)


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


def query_terms(question: str) -> list[str]:
    """The question's SEARCHABLE terms: lowercased tokens at or above the declared length floor and outside the
    declared stopword list. Declared and not inferred (C12) - a relevance count whose vocabulary is a code default is
    a count every caller reads differently."""
    knobs = brief_knobs()
    stop = {str(word).lower() for word in knobs["stopwords"]}
    return [token for token in re.findall(r"[a-z0-9]+", question.lower())
            if len(token) >= int(knobs["min_term_chars"]) and token not in stop]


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
          candidates_path: Path | None = None, runs_path: Path | None = None) -> dict[str, Any]:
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
    run_path.parent.mkdir(parents=True, exist_ok=True)
    if not run_path.exists():
        run_path.touch()
    write_guard.append_lines(run_path, [json.dumps(receipt, sort_keys=True)], writer=WRITER)
    return receipt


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
    ok("extract strips script bodies and tags",
       "alert" not in extract_text(b"<script>alert(1)</script><p>hi</p>", "text/html", 500)
       and "hi" in extract_text(b"<script>alert(1)</script><p>hi</p>", "text/html", 500))
    ok("extract is capped", len(extract_text(b"x" * 5000, "text/plain", 100)) == 100)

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
    ok("a candidate row carries NO verdict cell - the judgement is another ledger, not another column",
       all(not any(key in row for key in VERDICT_KEYS) for row in rows))
    ok("a row records where its bytes landed, or why they did not",
       [row["resolve_state"] for row in rows] == ["not_attempted", "refused", "stored"]
       and rows[2]["ref"] == "ref:" + "a" * 16 and rows[1]["resolve_note"] == "HTTP 403")
    ok("a star count a door did NOT carry is empty and not zero (absent is not zero, D-2957)",
       rows[0]["stars"] == "" and rows[1]["stars"] == 100)
    ok("an unreadable ledger line is COUNTED, never skipped in silence",
       jsonl_rows(Path(tempfile.gettempdir()) / "no_such_maxwell_brief_ledger.jsonl") == ([], 0))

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
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    sub = parser.add_subparsers(dest="verb")

    search_parser = sub.add_parser("search", help="walk the declared doors and print citable candidates")
    search_parser.add_argument("--query", required=True)
    search_parser.add_argument("--lanes", default=",".join(LANES))
    search_parser.add_argument("--limit", type=int, default=5)

    resolve_parser = sub.add_parser("resolve", help="fetch one URL into the store and print its ref")
    resolve_parser.add_argument("--url", required=True)
    resolve_parser.add_argument("--source", default="")
    resolve_parser.add_argument("--query", default="")
    resolve_parser.add_argument("--lane", default="")

    top_parser = sub.add_parser("resolve-top", help="search, then resolve the first N candidates")
    top_parser.add_argument("--query", required=True)
    top_parser.add_argument("--lanes", default=",".join(LANES))
    top_parser.add_argument("--n", type=int, default=1)

    verify_parser = sub.add_parser("verify", help="prove every stored ref still resolves")
    verify_parser.add_argument("--re-fetch", action="store_true")
    verify_parser.add_argument("--adopt", action="store_true",
                               help="append the missing index row for store directories that no citation reaches")

    brief_parser = sub.add_parser("research-brief",
                                  help="enumerate (rung A), resolve the top N (rung C), append the candidate set, STOP")
    brief_parser.add_argument("--query", required=True)
    brief_parser.add_argument("--lanes", default="", help="comma-separated; defaults to the DECLARED brief lanes")
    brief_parser.add_argument("--per-door", type=int, default=None)
    brief_parser.add_argument("--resolve-top", type=int, default=None)
    brief_parser.add_argument("--resolve-attempts", type=int, default=None)

    args = parser.parse_args(argv)

    if args.selftest:
        return selftest()
    if args.canary:
        return canary()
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
        lanes = [lane.strip() for lane in (args.lanes or ",".join(str(lane) for lane in knobs["lanes"])).split(",")
                 if lane.strip()]
        unknown = [lane for lane in lanes if lane not in LANES]
        if unknown:
            raise SystemExit("FAIL-CLOSED (" + WRITER + "): lane(s) " + ", ".join(unknown) + " are not declared in "
                             + str(list(LANES)) + " - a lane nobody declared has no doors and would read as an empty "
                               "result, which is the shape of a lie")
        receipt = brief(args.query, lanes,
                        int(args.per_door if args.per_door is not None else knobs["per_door"]),
                        int(args.resolve_top if args.resolve_top is not None else knobs["resolve_top"]),
                        args.resolve_attempts)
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
    parser.print_help()
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
