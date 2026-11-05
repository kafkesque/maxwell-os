#!/usr/bin/env python3
"""Mine the five owner-named GitHub topics for market-research candidates (2026-11-05).

WHY: the owner asked which repos under topics deep-research / research / web-search /
trends / search are worth ADAPT / REFERENCE / REVERSE-ENGINEER for Maxwell OS's
market-research lane. Parsing the topic HTML page is a scrape of a presentation layer;
the search API answers the same question with fields (stars, license, pushed_at,
archived) that are CITABLE. Rung A, keyless, the declared gh_repos door.

Output: governance/evidence/MARKET_RESEARCH_TOPICS_20261105.json (one row per repo, per-topic union).
"""
from __future__ import annotations

import json
import pathlib
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from pipeline.acquisition import net  # noqa: E402  (the ONE HTTP surface, C21)

TOPICS = ("deep-research", "research", "web-search", "trends", "search")
PER_TOPIC = 40
OUT = ROOT / "governance" / "evidence" / "MARKET_RESEARCH_TOPICS_20261105.json"
CFG = {"user_agent": "maxwell-acq/1.0 (local sovereign knowledge acquisition; +D-3078)",
       "timeout_s": 45, "max_bytes": 4_000_000}


def fetch(topic: str) -> list[dict]:
    url = ("https://api.github.com/search/repositories?q=topic:" + topic
           + "&sort=stars&order=desc&per_page=" + str(PER_TOPIC))
    body = net.read_json(url, CFG)
    rows = []
    for item in body.get("items") or []:
        lic = (item.get("license") or {}).get("spdx_id")
        rows.append({
            "topic": topic,
            "full_name": item["full_name"],
            "stars": item["stargazers_count"],
            "pushed_at": item["pushed_at"],
            "license": lic,
            "archived": item["archived"],
            "language": item.get("language"),
            "desc": (item.get("description") or "").replace("\n", " ")[:220],
            "url": item["html_url"],
        })
    return rows


def main() -> int:
    union: dict[str, dict] = {}
    for topic in TOPICS:
        rows = fetch(topic)
        print(topic, len(rows), file=sys.stderr)
        for row in rows:
            key = row["full_name"]
            if key in union:
                union[key]["topics"].append(topic)
            else:
                row["topics"] = [topic]
                union[key] = row
        time.sleep(2)
    ordered = sorted(union.values(), key=lambda r: -r["stars"])
    OUT.write_text(json.dumps(ordered, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print("wrote", OUT, len(ordered), "unique repos", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
