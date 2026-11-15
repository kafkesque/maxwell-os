#!/usr/bin/env python3
"""check_feed_census.py — every GitHub TOPIC feed must state its own population (BUG-1501, D-3161, D-3509).

WHY THIS EXISTS. `feed.opml` declares its own contract in its head: *a topic feed is mined EXHAUSTIVELY (every
relevant repo in the topic, not the first screen)* (D-3161), and since 2026-11-08 every topic it is ADDED must be
SIZED FIRST, because a topic page lists 20 repos and on a 28,611-repo topic that page is 0.07% of the population
— a sample by construction. MEASURED 2026-11-15 (BUG-1501): the convention had been applied to **7 of 51** topic
feeds, so for the other 44 a reader could not tell a 122-repo topic (minable in an hour) from a 72,990-repo one
(a universe). D-3509 says state the population before you state the number; a feed that does not state it cannot
be declared exhausted OR honestly sampled, and the reader is left unable to tell which they are doing. The file
carried the rule and nothing enforced it — `config/capability_registry.yaml` records that `feed.opml` is *named by
fourteen files and READ by no Python module*, so nothing ever asked the file whether it obeyed itself. This is
that reader.

WHAT IT ASKS — one question, over the whole population. For every outline whose `xmlUrl` is a GitHub topic (a
`github.com/topics/<slug>` page OR an `api.github.com/search/repositories?q=topic:<slug>` query), does its `text`
state a population as `<N> repos`? The pattern is deliberately the WORDS "repos" beside a number, not "a number":
a `measured 2026-11-15` stamp on its own contains digits and would otherwise pass (the first draft of this check
used a bare digit test and a date was enough to satisfy it — a check whose shape can be met by the date it was
taken is not a check).

WHAT IT REFUSES (D-3273 — refuse rather than infer):
  - a topic feed whose text carries no `<N> repos` (the population is unstated);
  - an OPML document that does not parse (a census of a broken file is a census of nothing);
  - two outlines pointing at the SAME xmlUrl (a duplicated feed inflates every count taken over the file).

WHAT IT DELIBERATELY DOES NOT DO. It never verifies that a stated count is CURRENT — these numbers move, the file
says so, and a rail that re-measured 57 GitHub topics on every health scan would spend 57 network calls to learn
something a reader re-measures before mining anyway. It does not require a `SAMPLE ONLY` label either: whether a
249-repo topic is minable exhaustively is an editorial judgement per feed, and the stamp is what makes that
judgement possible rather than automatic.

Usage:
    python3 scripts/check_feed_census.py --check      # the live file
    python3 scripts/check_feed_census.py --selftest   # offline known-answer controls
"""
from __future__ import annotations

import argparse
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FEED_OPML = ROOT / "feed.opml"

#: The population suffix this file's own convention writes, e.g. "Vector Search (8,245 repos — measured
#: 2026-11-15)" and "LLM Tools (ranked, 5,891 repos — SAMPLE ONLY)". Anchored on the WORD next to the number so
#: a date stamp cannot satisfy it (the bug this check was written for had a date on every row).
POPULATION_RE = re.compile(r"[\d,]+\s+repos\b")
TOPIC_PAGE_RE = re.compile(r"github\.com/topics/[^/?#]+")
TOPIC_QUERY_RE = re.compile(r"api\.github\.com/search/repositories\?.*\btopic:")


def is_topic_feed(url: str) -> bool:
    """Is this xmlUrl a GitHub TOPIC population (as opposed to a repo feed, an RSS feed or a YouTube channel)?"""
    return bool(TOPIC_PAGE_RE.search(url) or TOPIC_QUERY_RE.search(url))


def outlines(document_text: str) -> list[tuple[str, str]]:
    """Every (text, xmlUrl) in the document, in file order. Raises ET.ParseError on a malformed document."""
    root = ET.fromstring(document_text)
    out: list[tuple[str, str]] = []
    for node in root.iter("outline"):
        url = node.get("xmlUrl")
        if url:
            out.append((node.get("text") or "", url))
    return out


def census(document_text: str) -> tuple[list[str], dict[str, int]]:
    """The population and its faults: (problems, counts). One question asked of every topic feed."""
    rows = outlines(document_text)
    topics = [(text, url) for text, url in rows if is_topic_feed(url)]
    problems: list[str] = []
    seen: dict[str, int] = {}
    for text, url in topics:
        seen[url] = seen.get(url, 0) + 1
        if not POPULATION_RE.search(text):
            problems.append(f"UNSIZED TOPIC FEED: text={text!r} xmlUrl={url} - a topic feed that does not state "
                            f"its population cannot be mined exhaustively (D-3161) or sampled knowingly (D-3509)")
    for url, n in sorted(seen.items()):
        if n > 1:
            problems.append(f"DUPLICATE xmlUrl x{n}: {url} - a feed listed twice inflates every count taken "
                            f"over this file")
    sized = len(topics) - sum(1 for text, url in topics if not POPULATION_RE.search(text))
    counts = {"xmlUrl": len(rows), "topic_feeds": len(topics), "sized": sized,
              "unsized": len(topics) - sized, "duplicates": sum(1 for n in seen.values() if n > 1)}
    return problems, counts


def selftest() -> int:
    """Known-answer controls, BOTH directions: a sized feed is ADMITTED, an unsized one is REFUSED."""
    sized = ('<opml><body><outline type="rss" text="Good (8,245 repos — measured 2026-11-15)" '
             'xmlUrl="https://github.com/topics/good"/></body></opml>')
    unsized = ('<opml><body><outline type="rss" text="Bad" '
               'xmlUrl="https://github.com/topics/bad"/></body></opml>')
    dated_only = ('<opml><body><outline type="rss" text="Bad (measured 2026-11-15)" '
                  'xmlUrl="https://api.github.com/search/repositories?q=topic:bad&amp;per_page=1"/></body></opml>')
    ranked = ('<opml><body><outline type="rss" text="R (ranked, 5,891 repos — SAMPLE ONLY)" '
              'xmlUrl="https://api.github.com/search/repositories?q=topic:r&amp;per_page=30"/></body></opml>')
    dup = ('<opml><body><outline type="rss" text="A (1 repos)" xmlUrl="https://github.com/topics/a"/>'
           '<outline type="rss" text="A again (1 repos)" xmlUrl="https://github.com/topics/a"/></body></opml>')
    non_topic = ('<opml><body><outline type="rss" text="arXiv cs.LG" '
                 'xmlUrl="https://rss.arxiv.org/rss/cs.LG"/></body></opml>')
    controls = [
        ("1 a sized topic feed is ADMITTED", census(sized)[0] == []),
        ("2 an unsized topic feed is REFUSED", len(census(unsized)[0]) == 1),
        ("3 a DATE-ONLY stamp does not satisfy the count (the bug's own shape)", len(census(dated_only)[0]) == 1),
        ("4 a ranked `N repos` query is ADMITTED", census(ranked)[0] == []),
        ("5 a duplicate xmlUrl is REFUSED", len(census(dup)[0]) == 1),
        ("6 a non-topic feed (arXiv RSS) needs no population", census(non_topic)[0] == []),
        ("7 the counts name the population, not a delta", census(unsized)[1]["topic_feeds"] == 1
                                                          and census(unsized)[1]["unsized"] == 1),
    ]
    failed = 0
    for name, ok in controls:
        print(("  ok  " if ok else "  FAILED  ") + name)
        failed += 0 if ok else 1
    print(f"{len(controls) - failed}/{len(controls)} feed-census controls held")
    try:
        census("<opml><body><outline text='unclosed'</body></opml>")
    except ET.ParseError:
        print("  ok  control 8 a malformed document RAISES rather than reporting an empty census")
    else:
        print("  FAILED  control 8 a malformed document RAISES rather than reporting an empty census")
        failed += 1
    return 1 if failed else 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Every GitHub topic feed must state its population (BUG-1501).")
    ap.add_argument("--check", action="store_true", help="judge the live feed.opml")
    ap.add_argument("--selftest", action="store_true", help="offline known-answer controls")
    ap.add_argument("--feed", default=str(FEED_OPML), help="the OPML document (default: the repository's own)")
    args = ap.parse_args()
    if args.selftest:
        return selftest()
    if not args.check:
        ap.error("name a mode: --check or --selftest")
    path = Path(args.feed)
    if not path.exists():
        print(f"FAIL-CLOSED (C16): {path} does not exist - a census of an absent file is not a pass")
        return 1
    try:
        problems, counts = census(path.read_text(encoding="utf-8"))
    except ET.ParseError as exc:
        print(f"FAIL-CLOSED (C16): {path.name} does not parse ({exc}) - a census of a broken file proves nothing")
        return 1
    if problems:
        for p in problems:
            print("  " + p)
        print(f"AUDIT FAILED - {len(problems)} feed-census violation(s) over {counts['topic_feeds']} topic feeds")
        return 1
    print(f"ok feed census: {counts['sized']}/{counts['topic_feeds']} GitHub topic feeds state their population "
          f"({counts['xmlUrl']} xmlUrl entries, {counts['duplicates']} duplicates)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
