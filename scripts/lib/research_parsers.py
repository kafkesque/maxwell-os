"""The research door's PURE parsers: one per declared door, each turning a raw body into Candidate rows.

WHY THIS SPLIT EXISTS (BUG-1287). `scripts/research_ref.py` reached 99,991 of the deep tier's declared
100,000-byte R5 source ceiling (config/r5_review_gate.yaml#tiers.deep.max_source_chars) - nine bytes of headroom,
which is no headroom: one import, one control or one reflowed comment exceeds it, and the R5 gate then refuses to
review the file at all, which STOPS the sitting rather than slows it. The matching rules had already been moved to
`scripts/lib/research_judgement.py` for the same reason. What moved HERE is the part with no socket and no write:
the Candidate type, the URL canonicalisation/extraction helpers, and the twelve per-door parsers plus their registry
(PARSERS). What did NOT move is the transport (search/resolve/verify) and the writer (record_verdict), which stay
beside the entry point where a socket and an append belong.

THE CONTRACT (the one the decisions package states): a module here may READ bytes and return Candidate rows; it may
not touch a socket and may not write. Every parser is PURE over the body string the caller hands it, which is also
why the selftest drives them from fixtures with no network.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any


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


def never_evidence_class(url: str, hosts: dict[str, list[str]]) -> str:
    """The declared never-evidence class of a URL's host, or "" when the host is citable.

    D-3340: a login wall, an account portal or a consent interstitial is structurally not a source, whatever a SERP
    claims, and the brief refuses such a candidate before it becomes a row. The classes are DECLARED in
    config/research_sources.yaml#never_evidence_hosts and read by scripts/lib/research_lanes.py; this PURE matcher
    names the class a candidate's HOST belongs to. Match is a HOST SUFFIX (the host equals an entry or ends with
    "." + entry), because `accounts.google.com` is a wall while `google.com` is a search engine, and the difference
    must never be a substring accident. Port and userinfo are dropped; a URL with no host is not denylisted (an
    empty host is a transport problem, not a claim about evidence).
    """
    from urllib.parse import urlsplit

    host = (urlsplit(url.strip()).hostname or "").lower()
    if not host:
        return ""
    for cls, entries in (hosts or {}).items():
        for entry in entries or []:
            entry = str(entry).strip().lower().rstrip(".")
            if not entry:
                continue
            if host == entry or host.endswith("." + entry):
                return str(cls)
    return ""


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


def _p_searx(body: str, query: str, source: str, lane: str) -> list[Candidate]:
    """A LOCAL SearXNG's JSON (`format=json`): `results[]` with url/title/content, one row per upstream hit.

    WHY A PARSER FOR A DOOR THAT IS SWITCHED OFF TODAY (T-327 remedy b's neighbour). `searx_local` is declared with
    `usable: false` and a reading that says why (connection refused: nothing is listening). The parser is written
    anyway, and that is the whole point: the OWNER's act of standing the instance up must be able to be a MEASUREMENT
    (flip `usable` after re-testing the door) and not a code change that waits for a sitting. A parser with no door
    is untested intent; a parser WITH a control and a declared door is a switch waiting for a fact.
    """
    doc = _json(body)
    items = doc.get("results") if isinstance(doc, dict) else None
    if not isinstance(items, list):
        #: NEVER RAISE ON ODD BYTES: the parser contract for every door in this file is "odd body, no candidate, and
        #: the caller's note says so". A parser that throws on a shape it did not expect turns a degraded door into a
        #: crashed run - exactly the failure the canary exists to report instead.
        return []
    out: list[Candidate] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        url = str(item.get("url") or "")
        title = str(item.get("title") or "")
        if url and title:
            engines = item.get("engines")
            note = str(item.get("content") or "")[:160]
            out.append(Candidate(lane, source, title, url, note,
                                 {"engines": [str(engine) for engine in engines]
                                  if isinstance(engines, list) else []}))
    return out


def _p_brave(body: str, query: str, source: str, lane: str) -> list[Candidate]:
    """The Brave Search API's JSON: `web.results[]`, each row carrying title, url, description and an `age`.

    MEASURED 2026-11-05 (the sitting the key arrived), canary query `retrieval augmented generation`: 5 rows, 5 of 5
    naming all three terms, first row `aws.amazon.com/what-is/retrieval-augmented-generation/`. That is the reading
    that separates this door from the scrape doors beside it in the register: DDG answered a 202 with no rows and
    `bing_html` answered ten Hungarian legal-document rows for the same query.

    THE SNIPPET IS BOUNDED AND ITS LICENCE POSTURE IS THE DOOR'S, NOT THIS PARSER'S. `description` arrives wrapped in
    `<strong>` markup, so it is unescaped and tag-stripped exactly as `_p_ddg` does; the row keeps `age` (a freshness
    signal no other rung-B door gave us) and 160 characters of snippet, which is what the brief's term count reads.
    Nothing here decides whether a snippet may be CITED - rung B's doctrine does: a discovery row is a URL, never a
    citation (D-3324/D-3335), and the candidate ledger records identity, not evidence.
    """
    import html as html_module

    doc = _json(body)
    web = doc.get("web") if isinstance(doc, dict) else None
    items = web.get("results") if isinstance(web, dict) else None
    if not isinstance(items, list):
        #: NEVER RAISE ON ODD BYTES - the parser contract of this file (see `_p_searx`): a shape nobody declared is
        #: an empty result plus the caller's note, never a crashed run.
        return []
    out: list[Candidate] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        url = str(item.get("url") or "")
        title = re.sub(r"\s+", " ", html_module.unescape(ANY_TAG.sub(" ", str(item.get("title") or "")))).strip()
        if not url.startswith("http") or not title:
            continue
        snippet = html_module.unescape(ANY_TAG.sub(" ", str(item.get("description") or "")))
        snippet = re.sub(r"\s+", " ", snippet).strip()
        age = str(item.get("age") or "").strip()
        note = (age + " | " if age else "") + snippet
        out.append(Candidate(lane, source, title, url, note[:160], {}))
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
    "searx_local": _p_searx,
    "brave_api": _p_brave,
}
