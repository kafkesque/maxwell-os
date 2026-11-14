#!/usr/bin/env python3
"""Render the six annotator replies as ONE human-readable table, ranked by disagreement.

WHY (owner, 2026-11-14): "those are just numbers ... make it accessible, noobproof". The four CSVs
answer questions with counts. What a person actually needs is the ANSWERS side by side - read across
a row and see six readers' principles for the same text, see who said "nothing here", see where they
ground the claim, and write a verdict in the last column. Counts can come later; the reading comes
first.

RANKED BY DISAGREEMENT, because that is where the value is: 40 bundles at ~4 minutes each is a sitting
nobody finishes, while the ~15 contested bundles are the only rows where a human verdict changes a
decision. The rank is declared below and it is deliberately simple:

    1. SPLIT first - some readers extracted, others said "nothing here". That is a decision about
       whether the text teaches anything, and it is the disagreement that matters most.
    2. then by ASCENDING verified-passage overlap - readers who grounded in different sentences are
       genuinely reading the text differently, not merely wording it differently.

WHAT THIS MAY NOT CLAIM (D-3273): this table does NOT turn a reading into a measurement. If the
verdicts are written with the six answers visible, they are ADJUDICATION of contested cases, not a
blind label set: knowing what others said anchors the reader (that is the whole reason a gold set is
built blind). So the base rate - "how often is the pipeline right overall" - is still unmeasured by
this file, and a handful of blind rows is still the only thing that can measure it.
"""
from __future__ import annotations

import csv
import importlib.util
import itertools
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def _load_exporter():
    """The exporter is the ONE reader of replies and of the quote ladder; import it, do not copy it."""
    spec = importlib.util.spec_from_file_location("ex", HERE / "export_annotator_csv_20261114.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ex = _load_exporter()

LANE1 = HERE.parents[1] / "knowledge pipeline/stage1_5_embed_cluster/corpus-pass-20261112/checkpoint.jsonl"
LANE_DB = HERE.parents[1] / "knowledge pipeline/stage2_extract/corpus-pass-20261112/checkpoint.jsonl"
OUT = HERE / "annotator_csv/BUNDLE_REVIEW.csv"
NOTHING = "NOTHING TO EXTRACT"


def lane_of() -> dict[str, str]:
    """bundle id -> which lane will produce the pipeline's answer, so a reader knows what is pending."""
    out: dict[str, str] = {}
    for line in LANE1.open(encoding="utf-8"):
        if not line.strip():
            continue
        row = json.loads(line)
        cid = str(row.get("cluster_id") or row.get("id"))
        if "is_convergent" in row:
            out[cid] = "lane 1 (convergent)" if row["is_convergent"] else "lane 2 (single-source)"
        else:
            div = row.get("source_diversity") or len(row.get("source_ids") or []) or 0
            out[cid] = "lane 1 (convergent)" if div >= 2 else "lane 2 (single-source)"
    return out


def extracted() -> dict[str, str]:
    """bundle id -> the pipeline's own principle name, where the lane has already produced one."""
    out: dict[str, str] = {}
    for line in LANE_DB.open(encoding="utf-8"):
        if not line.strip():
            continue
        row = json.loads(line)
        out[str(row.get("source_cluster"))] = f"{row.get('name') or ''} - {str(row.get('definition') or '')[:200]}"
    return out


def say(principles: list[dict]) -> str:
    """One reader's answer as readable text: 'name - claim' per principle, or the abstention."""
    if not principles:
        return NOTHING
    return " || ".join(
        f"{str(p.get('name') or '').strip()} - {str(p.get('claim') or '').strip()}"
        for p in principles
    )


def main() -> None:
    packet = ex.load_packet()
    replies: dict[str, dict] = {}
    for label in ("claude", "deepseek", "glm", "gpt", "grok", "kimi"):
        path = HERE.parents[1] / f"temp/{label}001.txt"
        if path.is_file():
            replies[label], _ = ex.load_reply(path)
    lanes = lane_of()
    done = extracted()
    labels = sorted(replies)

    rows: list[dict] = []
    for cid, info in packet.items():
        spoke = {l: replies[l][cid] for l in labels if cid in replies[l] and replies[l][cid]}
        silent = [l for l in labels if cid in replies[l] and not replies[l][cid]]
        pairs = [
            v for v in (
                ex.passage_overlap(ex.grounded_passages(cid, spoke[a], packet),
                                   ex.grounded_passages(cid, spoke[b], packet))
                for a, b in itertools.combinations(sorted(spoke), 2)
            ) if v is not None
        ]
        overlap = sum(pairs) / len(pairs) if pairs else None
        split = bool(spoke) and bool(silent)
        rows.append({
            "cluster_id": cid,
            "band": info["band"],
            "passages": info["size"],
            "readers_extracted": len(spoke),
            "readers_said_nothing": len(silent),
            "who_said_nothing": ", ".join(sorted(silent)) or "-",
            "split_decision": "SPLIT" if split else "unanimous",
            "passage_overlap": f"{overlap:.2f}" if overlap is not None else "n/a",
            "_rank": (0 if split else 1, overlap if overlap is not None else 2.0),
        })

    rows.sort(key=lambda r: (r["_rank"], r["cluster_id"]))
    for i, r in enumerate(rows, 1):
        r["rank"] = i

    header = ["rank", "cluster_id", "band", "passages", "readers_extracted", "readers_said_nothing",
              "who_said_nothing", "split_decision", "passage_overlap",
              "pipeline_queue", "pipeline_answer_so_far"]
    header += [f"{l}_says" for l in labels]
    header += ["YOUR_VERDICT (which principles are really in the text?)"]

    out_rows = []
    for r in rows:
        line = [r["rank"], r["cluster_id"], r["band"], r["passages"], r["readers_extracted"],
                r["readers_said_nothing"], r["who_said_nothing"], r["split_decision"],
                r["passage_overlap"], lanes.get(r["cluster_id"], "?"),
                done.get(r["cluster_id"], "(not extracted yet)")]
        line += [say(replies[l].get(r["cluster_id"]) or []) for l in labels]
        line += [""]
        out_rows.append(line)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    ex.write_csv(OUT, header, out_rows)

    split_n = sum(1 for r in rows if r["split_decision"] == "SPLIT")
    pending = sum(1 for r in rows if r["cluster_id"] not in done)
    print(f"wrote {OUT.relative_to(HERE.parents[1])}  rows={len(out_rows)}  columns={len(header)}")
    print(f"  SPLIT decisions (some extracted, some said nothing): {split_n} of {len(rows)}")
    print(f"  pipeline answers still pending: {pending} of {len(rows)} "
          f"(lane 1: {sum(1 for r in rows if lanes.get(r['cluster_id'], '').startswith('lane 1'))}, "
          f"lane 2: {sum(1 for r in rows if lanes.get(r['cluster_id'], '').startswith('lane 2'))})")
    print("  the first ~15 rows are the ones worth a human hour; the last rows are where everyone agrees")


if __name__ == "__main__":
    main()
