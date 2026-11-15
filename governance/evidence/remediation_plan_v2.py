#!/usr/bin/env python3
"""remediation_plan_v2.py — READ-ONLY re-scoped remediation plan (BUG-1479, D-3489).

Replaces the blanket "609 re-acquire / 312 download" plan with three evidence-backed classes:
  RECONVERT     a container exists on disk -> re-convert, zero download
  RESOLVE_ID    no container and no author+title -> identity unknown, never download blind
  DOWNLOAD      no container but a real author+title book -> acquire (identity confirm first)

Ranks every row by Maxwell-OS relevance (D-3484 domain priority) so the owner can act top-down.
READ-ONLY: reads the census + provenance census + metadata, writes only its own artefacts.
"""
from __future__ import annotations

import collections
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CORPUS = ROOT / "knowledge pipeline/books"
PROV = ROOT / "governance/evidence/provenance_census.jsonl"
META = ROOT / "knowledge pipeline/checkpoints/book_metadata.jsonl"
OUT_JSON = ROOT / "governance/evidence/remediation_v2_ranked.json"
OUT_MD = ROOT / "governance/evidence/REMEDIATION_V2_20261115.md"
EDU = Path.home() / "Library/CloudStorage/Dropbox/education/books"

# Maxwell-OS relevance order (D-3484): AI > Design > Business > Systems > Substrate > Art > Influence > Personal
DOM_PRIO = {"DOMAIN 6": 1, "DOMAIN 2": 2, "DOMAIN 4": 3, "DOMAIN 0": 4,
            "DOMAIN 1": 5, "DOMAIN 3": 6, "DOMAIN 7": 6, "DOMAIN 5": 8}
SEV_PRIO = {"STUB": 1, "DIRTY_LOSSY": 2, "SCRAMBLED": 3}


def domain_of(rel: str) -> str:
    """'DOMAIN 2 Design/...' -> 'DOMAIN 2'."""
    return rel.split("/")[0][:8].strip() if rel.startswith("DOMAIN") else "DOMAIN ?"


def containers() -> dict[str, set[str]]:
    idx: dict[str, set[str]] = collections.defaultdict(set)
    for p in EDU.rglob("*"):
        if p.is_file():
            idx[p.stem].add(p.suffix.lower())
    return idx


def meta_index() -> dict[str, dict]:
    out: dict[str, dict] = {}
    with META.open(encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                continue
            sp = r.get("source_book") or ""
            if sp:
                out[Path(sp).stem] = r
    return out


def main() -> int:
    idx, meta = containers(), meta_index()
    prov = {json.loads(l)["rel_path"]: json.loads(l) for l in PROV.open(encoding="utf-8") if l.strip()}
    rows = []
    for rel, p in prov.items():
        sev = p.get("census_severity")
        if sev not in ("STUB", "DIRTY_LOSSY", "SCRAMBLED"):
            continue
        stem = Path(rel).stem
        kinds = sorted(idx.get(stem, ()))
        m = meta.get(stem) or {}
        author = str(m.get("author") or "").strip()
        # 'Anonymous'/'Unknown' are extraction failures, not identities: never a download trigger.
        has_id = bool(author and m.get("title")
                      and author.lower() not in ("anonymous", "unknown", "n/a", "-"))
        if kinds:
            action = "RECONVERT"
        elif has_id:
            action = "DOWNLOAD"
        else:
            action = "RESOLVE_ID"
        rows.append({
            "rel_path": rel, "severity": sev, "action": action,
            "containers": kinds, "text_layer": p.get("text_layer"),
            "domain": domain_of(rel),
            "domain_prio": DOM_PRIO.get(domain_of(rel), 9), "sev_prio": SEV_PRIO[sev],
            "author": m.get("author"), "title": m.get("title"), "year": m.get("year"),
        })
    rows.sort(key=lambda r: (r["action"] != "DOWNLOAD", r["domain_prio"], r["sev_prio"], r["rel_path"]))

    counts = collections.Counter(r["action"] for r in rows)
    payload = {"generated": "2026-11-15", "total": len(rows), "by_action": dict(counts),
               "note": "supersedes reacquire_remediation_split.json (312 downloads was unverified, BUG-1479)",
               "rows": rows}
    OUT_JSON.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")

    lines = ["# Remediation v2 — re-scoped by evidence (2026-11-15)", "",
             f"Population: {len(rows)} rows. " + ", ".join(f"**{k} {v}**" for k, v in counts.most_common()),
             "", "Supersedes `reacquire_remediation_split.json`. The 312-download plan was unverified (BUG-1479).",
             "", "## DOWNLOAD — the only rows that need acquisition", ""]
    for r in rows:
        if r["action"] != "DOWNLOAD":
            continue
        lines.append(f"- `{r['severity']}` · {r['domain']} · {r['author']} — *{r['title']}* ({r['year']})")
    lines += ["", "## RESOLVE_ID — identity unknown; do NOT download blind", "",
              f"{counts.get('RESOLVE_ID',0)} rows. Resolve by S0.5 metadata + provenance first; "
              "many are notes, clippings, dissertations or DOI articles, not books.", "",
              "## RECONVERT — container on disk, zero download", "",
              f"{counts.get('RECONVERT',0)} rows. Grouped by text layer:", ""]
    tl = collections.Counter(r["text_layer"] for r in rows if r["action"] == "RECONVERT")
    for k, v in tl.most_common():
        lines.append(f"- {k}: {v}")
    OUT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps(payload["by_action"], indent=2))
    print(f"wrote {OUT_JSON.name} and {OUT_MD.name}")
    for r in rows:
        if r["action"] == "DOWNLOAD":
            print("  DOWNLOAD:", r["severity"], "|", r["author"], "|", r["title"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
