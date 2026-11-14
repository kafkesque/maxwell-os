#!/usr/bin/env python3
"""Score the filled T-383 annotation worksheet against what S2 extracted.

WHY: the worksheet (governance/evidence/T383_GOLD_LABELS_20261114.md) is filled by a human, blind to
S2's output. This script reads that file, joins each row to the machine's extracted FBs on
cluster_id, and reports per-band precision and recall. It is the only path from "the extraction feels
OK" to a number.

WHAT IT MAY CLAIM (D-3273), stated before any result:
- Matching is LEXICAL. No embedding model may be loaded while a lane runs (BUG-1181), so wording
  variants are not recognised. A machine principle that is right but phrased differently scores as a
  MISS, which lowers recall; a human principle that shares tokens with a different machine principle
  can score as a HIT, which raises recall. Both errors are printed for adjudication rather than
  silently resolved.
- The 21+ band was annotated from anchor + 9 segments, so its recall is an UPPER bound.
- Rows the lane has not reached yet are reported as PENDING, never as zero.

Exit codes: 0 = scored, 2 = nothing to score yet.
"""
from __future__ import annotations

import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Iterable

def _repo_root(start: Path) -> Path:
    """Walk up to the directory that owns config/pipeline_config.yaml.

    A fixed parents[N] breaks silently the moment the script moves house (it did), and a broken
    path reads as 'file not found' rather than as a wrong constant. Anchor on a real file instead.
    """
    for cand in (start, *start.parents):
        if (cand / "config/pipeline_config.yaml").exists():
            return cand
    raise SystemExit(f"repo root not found above {start}")


REPO = _repo_root(Path(__file__).resolve().parent)
LABELS = REPO / "governance/evidence/T383_GOLD_LABELS_20261114.md"
LANE = REPO / "knowledge pipeline/stage2_extract/corpus-pass-20261112/checkpoint.jsonl"

ROW_RE = re.compile(r"^## ROW (\d+) / (\d+)\s+·\s+`([^`]+)`")
BAND_RE = re.compile(r"^\*\*Band ([^ *]+)\*\*")
ANSWER_MARK = "**YOUR ANSWER**"

STOP = {
    "the", "a", "an", "of", "to", "and", "or", "in", "on", "for", "is", "are", "be", "by", "with",
    "as", "at", "from", "that", "this", "it", "its", "their", "your", "you", "we", "they", "can",
    "not", "no", "more", "than", "when", "which", "who", "into", "than", "then", "there", "these",
}

MATCH_CONTAINMENT = 0.60  # share of the SHORTER side's distinctive tokens found in the longer
Z95 = 1.959964            # normal quantile for a 95% interval; a constant, not a copied literal


def wilson(hits: int, n: int) -> tuple[float, float]:
    """95% Wilson score interval for a proportion.

    Wilson and not the normal approximation because the whole point here is SMALL n: a partial sitting
    is a legitimate reading, and at n=3 the normal interval produces bounds outside [0,1] and reads as
    nonsense. Declaring the interval is what lets a 20-minute sitting be quoted honestly (D-3273).
    """
    if n <= 0:
        return (0.0, 0.0)
    p = hits / n
    denom = 1 + Z95**2 / n
    centre = (p + Z95**2 / (2 * n)) / denom
    half = Z95 * ((p * (1 - p) / n + Z95**2 / (4 * n**2)) ** 0.5) / denom
    return (max(0.0, centre - half), min(1.0, centre + half))


def tokens(text: str) -> set[str]:
    """Distinctive lowercase word tokens; stopwords removed so 'the' cannot create a match."""
    words = re.findall(r"[a-z0-9]+", str(text).lower())
    return {w for w in words if len(w) > 2 and w not in STOP}


def score_pair(a: set[str], b: set[str]) -> float:
    """Containment in [0,1]: the share of the SHORTER side's tokens present in the longer.

    Containment rather than Jaccard because the two sides are not the same kind of text: a human
    writes a principle as a short name plus a clause, while an FB also carries mechanism, boundary
    and definition. Requiring a symmetric overlap would reject correct pairs for being verbose.
    """
    if not a or not b:
        return 0.0
    return len(a & b) / min(len(a), len(b))


def parse_labels(path: Path) -> dict[str, dict]:
    """Read the filled worksheet into {cluster_id: {band, principles[]}}."""
    out: dict[str, dict] = {}
    cur: dict | None = None
    in_answer = False
    for raw in path.read_text(encoding="utf-8").splitlines():
        m = ROW_RE.match(raw)
        if m:
            cur = {"band": "?", "principles": []}
            out[m.group(3)] = cur
            in_answer = False
            continue
        if cur is None:
            continue
        b = BAND_RE.match(raw)
        if b:
            cur["band"] = b.group(1)
            continue
        if raw.strip().startswith(ANSWER_MARK):
            in_answer = True
            continue
        if in_answer:
            line = raw.strip()
            if line.startswith("- "):
                text = line[2:].strip()
                if text:
                    cur["principles"].append(text)
            elif line.startswith("---"):
                in_answer = False
    return {k: v for k, v in out.items() if v["principles"]}


def load_extracted(path: Path) -> dict[str, list[dict]]:
    """Extracted FBs per cluster from the lane checkpoint; tolerant of a partial file."""
    out: dict[str, list[dict]] = {}
    if not path.exists():
        return out
    with path.open(encoding="utf-8", errors="replace") as f:
        for line in f:
            if not line.strip():
                continue
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue
            cid = rec.get("source_cluster")
            if cid:
                out.setdefault(cid, []).append(rec)
    return out


def matched_pairs(expected: list[str], extracted: list[dict]) -> tuple[list[tuple[str, str, float]], list[str], list[str]]:
    """Greedy best-match between human principles and machine FBs; one-to-one, highest score first."""
    pairs: list[tuple[str, str, float]] = []
    cand: list[tuple[float, int, int]] = []
    for i, exp in enumerate(expected):
        te = tokens(exp)
        for j, fb in enumerate(extracted):
            name = str(fb.get("name") or "")
            definition = str(fb.get("definition") or "")
            s = max(score_pair(te, tokens(name)), score_pair(te, tokens(name + " " + definition)) * 0.9)
            if s >= MATCH_CONTAINMENT:
                cand.append((s, i, j))
    cand.sort(reverse=True)
    used_e: set[int] = set()
    used_x: set[int] = set()
    for s, i, j in cand:
        if i in used_e or j in used_x:
            continue
        used_e.add(i)
        used_x.add(j)
        pairs.append((expected[i], str(extracted[j].get("name") or ""), round(s, 3)))
    miss_e = [e for i, e in enumerate(expected) if i not in used_e]
    miss_x = [str(fb.get("name") or "") for j, fb in enumerate(extracted) if j not in used_x]
    return pairs, miss_e, miss_x


def main() -> int:
    """Score every annotated and already-extracted row; print a per-band table."""
    labels = parse_labels(LABELS)
    if not labels:
        print("NOTHING TO SCORE: no '## ROW' block carries a '- ' answer line yet.")
        print("Fill the worksheet at", LABELS.relative_to(REPO), "and run this again.")
        return 2
    extracted = load_extracted(LANE)
    per_band: dict[str, dict] = {}
    pending: list[str] = []
    for cid, row in sorted(labels.items()):
        fbs = extracted.get(cid)
        if fbs is None:
            pending.append(cid)
            continue
        band = row["band"]
        agg = per_band.setdefault(band, {"rows": 0, "expected": 0, "extracted": 0, "hits": 0})
        pairs, miss_e, miss_x = matched_pairs(row["principles"], fbs)
        agg["rows"] += 1
        agg["expected"] += len(row["principles"])
        agg["extracted"] += len(fbs)
        agg["hits"] += len(pairs)
        print(f"\n{cid}  (band {band})   {len(pairs)} matched")
        for e, x, s in pairs:
            print(f"   MATCH {s:.2f}  {e[:60]}  <->  {x[:60]}")
        for e in miss_e:
            print(f"   MISSED BY MACHINE: {e[:80]}")
        for x in miss_x:
            print(f"   MACHINE ADDED   : {x[:80]}")
    if not per_band:
        print("NOTHING TO SCORE YET: none of the annotated clusters has been extracted.")
        print("PENDING:", len(pending), "cluster(s). Score after lane 1 finishes.")
        return 2
    print("\n=== PER-BAND READING ===")
    print(f"{'band':>7} {'rows':>5} {'expected':>9} {'extracted':>10} {'hits':>6} {'recall (95% CI)':>22} {'precision':>10}")
    tp = te = tx = 0
    for band in sorted(per_band, key=lambda b: str(b)):
        a = per_band[band]
        rec = a["hits"] / a["expected"] if a["expected"] else 0.0
        prec = a["hits"] / a["extracted"] if a["extracted"] else 0.0
        tp += a["hits"]; te += a["expected"]; tx += a["extracted"]
        lo, hi = wilson(a["hits"], a["expected"])
        print(f"{band:>7} {a['rows']:>5} {a['expected']:>9} {a['extracted']:>10} {a['hits']:>6} "
              f"{rec:>8.1%} [{lo:.0%}-{hi:.0%}] {prec:>9.1%}")
    lo, hi = wilson(tp, te)
    print(f"{'ALL':>7} {'':>5} {te:>9} {tx:>10} {tp:>6} "
          f"{(tp/te if te else 0):>8.1%} [{lo:.0%}-{hi:.0%}] {(tp/tx if tx else 0):>9.1%}")
    print("\nLIMITS: lexical matching only (no embedding while a lane runs), so recall is depressed by")
    print("paraphrase and raised by token overlap; the 21+ band is a sample and its recall is an UPPER")
    print("bound. Adjudicate the printed MISSED/ADDED lines before quoting any figure (D-3273).")
    if pending:
        print("\nPENDING (annotated but not yet extracted):", len(pending), "- they are excluded, not zeroed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
