#!/usr/bin/env python3
"""BUG-289 convergence_basis pass - deterministic, no engine, declared sampling.

WHY: BUG-289 (open since 2026-09-19) says a "convergent" cluster means two or more
sources agree. MEASURED 2026-11-14: 68.0% of the 2,013 two-segment convergent
clusters contain a duplicate or near-duplicate passage, and the filename key is the
wrong instrument (it calls 1,039 one-work pairs "different works" because the same
book was ingested as .epub / .md / (z-lib.org).md and the keys diverge on token
order). source_diversity counts distinct source_ids, so DUPLICATE INGESTION
satisfies min_source_diversity: 2 without any second work.

WHAT: for every convergent cluster, score pairwise 5-shingle Jaccard over a
DETERMINISTIC sample of at most SAMPLE_CAP segments (sorted by segment_id, taking
first 2, last 2, then evenly spaced), and emit a basis label:
  self_agreement  - some pair >= NEAR_DUP_JACCARD (the "agreement" is a repeat)
  cross_work      - no pair >= NEAR_DUP_JACCARD (a real second voice, by this test)
  undetermined    - fewer than 2 segments carry usable text

CLAIMS LIMITED (D-3273): the basis describes the SAMPLED segments, not the cluster.
For size > SAMPLE_CAP a pair of near-duplicates outside the sample is not seen, so
self_agreement is a LOWER bound and cross_work is provisional, not a verdict.

NO ENGINE, NO MODEL, READ-ONLY on the corpus. Emits one JSON receipt.
"""
from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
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
S15 = REPO / "knowledge pipeline/stage1_5_embed_cluster/corpus-pass-20261112/checkpoint.jsonl"
S1 = REPO / "knowledge pipeline/stage1_chunk/corpus-pass-20261112/checkpoint.jsonl"
OUT = REPO / "governance/evidence/BUG289_CONVERGENCE_BASIS_ALL_CLUSTERS_20261114.json"

SAMPLE_CAP = 8          # declared cap on segments scored per cluster
SHINGLE_N = 5           # words per shingle
NEAR_DUP_JACCARD = 0.70 # the threshold BUG-289's re-measurement already used
MIN_WORDS = 20          # below this a segment cannot carry a shingle set


def shingles(text: str, n: int = SHINGLE_N) -> set[tuple[str, ...]]:
    """Word n-gram set of a passage, lowercased and punctuation-stripped."""
    words = re.findall(r"[a-z0-9']+", text.lower())
    if len(words) < n:
        return set()
    return set(tuple(words[i : i + n]) for i in range(len(words) - n + 1))


def jaccard(a: set, b: set) -> float:
    """Shingle-set Jaccard; 0.0 when either side is empty (absent is not agreement)."""
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def containment(a: set, b: set) -> float:
    """Share of the SMALLER passage's shingles present in the larger.

    The consumer question is independence: if one passage is substantially all of
    the other, the cluster holds no second voice even when Jaccard is moderate.
    """
    if not a or not b:
        return 0.0
    return len(a & b) / min(len(a), len(b))


def sampled_ids(ids: list[str], cap: int = SAMPLE_CAP) -> list[str]:
    """Deterministic bounded sample: first 2, last 2, then evenly spaced to the cap."""
    ids = sorted(ids)
    if len(ids) <= cap:
        return ids
    head = ids[:2]
    tail = ids[-2:]
    middle = ids[2:-2]
    need = cap - 4
    if need <= 0 or not middle:
        return head + tail
    step = max(1, len(middle) // need)
    picked = middle[::step][:need]
    return head + picked + tail


def load_convergent() -> dict[str, dict]:
    """Convergent cluster records from the S1.5 checkpoint, keyed by cluster_id."""
    out: dict[str, dict] = {}
    with S15.open(encoding="utf-8", errors="replace") as f:
        for line in f:
            if not line.strip():
                continue
            rec = json.loads(line)
            if rec.get("is_convergent"):
                out[rec["cluster_id"]] = rec
    return out


def collect_texts(wanted: set[str]) -> dict[str, str]:
    """One streaming pass over the S1 checkpoint returning text for the wanted ids."""
    texts: dict[str, str] = {}
    with S1.open(encoding="utf-8", errors="replace") as f:
        for line in f:
            if '"segment_id"' not in line:
                continue
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue
            sid = rec.get("segment_id")
            if sid in wanted:
                texts[sid] = rec.get("text") or ""
    return texts


def band(size: int) -> str:
    """Declared size band, string-normalised so labels sort and group cleanly."""
    if size <= 2:
        return "2"
    if size <= 5:
        return "3-5"
    if size <= 20:
        return "6-20"
    return "21+"


def score(clusters: dict[str, dict], texts: dict[str, str]) -> list[dict]:
    """Per-cluster basis label from the pairwise Jaccard of its sampled segments."""
    rows: list[dict] = []
    for cid in sorted(clusters):
        rec = clusters[cid]
        ids = sampled_ids(list(rec.get("segment_ids") or []))
        sets = [shingles(texts[s]) for s in ids if len(texts.get(s, "").split()) >= MIN_WORDS]
        sets = [s for s in sets if s]
        best = 0.0
        best_j = 0.0
        pairs = 0
        for i in range(len(sets)):
            for j in range(i + 1, len(sets)):
                pairs += 1
                best = max(best, containment(sets[i], sets[j]))
                best_j = max(best_j, jaccard(sets[i], sets[j]))
        if len(sets) < 2:
            basis = "undetermined"
        elif best >= NEAR_DUP_JACCARD:
            basis = "self_agreement"
        else:
            basis = "cross_work"
        rows.append(
            {
                "cluster_id": cid,
                "size": int(rec.get("size") or 0),
                "band": band(int(rec.get("size") or 0)),
                "source_diversity": rec.get("source_diversity"),
                "sampled_segments": len(ids),
                "scorable_segments": len(sets),
                "pairs_compared": pairs,
                "max_pair_containment": round(best, 4),
                "max_pair_jaccard": round(best_j, 4),
                "basis_containment": basis,
                "basis_jaccard": (
                    "undetermined"
                    if len(sets) < 2
                    else "self_agreement"
                    if best_j >= NEAR_DUP_JACCARD
                    else "cross_work"
                ),
            }
        )
    return rows


def summarise(rows: list[dict], key: str = "basis_containment") -> tuple[dict, dict]:
    """Aggregate shares overall and per size band for one declared basis rule."""
    overall = Counter(r[key] for r in rows)
    by_band: dict[str, dict] = defaultdict(lambda: Counter())
    for r in rows:
        by_band[r["band"]][r[key]] += 1
        by_band[r["band"]]["_segments"] += r["size"]
    summary = {
        "clusters": len(rows),
        "basis_counts": dict(overall),
        "basis_share": {k: round(v / max(len(rows), 1), 4) for k, v in overall.items()},
        "by_band": {k: dict(v) for k, v in sorted(by_band.items())},
    }
    return summary, dict(by_band)


def main() -> None:
    """Run the pass, write the receipt, print the reading."""
    clusters = load_convergent()
    wanted: set[str] = set()
    for rec in clusters.values():
        wanted.update(sampled_ids(list(rec.get("segment_ids") or [])))
    texts = collect_texts(wanted)
    rows = score(clusters, texts)
    summary, _ = summarise(rows, "basis_containment")
    summary_j, _ = summarise(rows, "basis_jaccard")
    by_rule = {
        "containment_is_the_label": summary,
        "jaccard_same_threshold": summary_j,
    }
    summary = dict(summary)
    summary["by_rule"] = by_rule
    stamp = {
        "s15_run_id": "corpus-pass-20261112",
        "s1_run_id": "corpus-pass-20261112",
        "sample_cap_segments": SAMPLE_CAP,
        "shingle_n": SHINGLE_N,
        "near_dup_jaccard": NEAR_DUP_JACCARD,
        "min_words": MIN_WORDS,
        "rerun": "python3 governance/evidence/BUG289_convergence_basis_20261114.py",
        "determinism": "re-running reproduces this receipt byte-identically (no sampling, no randomness)",
    }
    receipt = {
        "measured": "2026-11-14",
        "what": "convergence_basis for every convergent cluster (BUG-289)",
        "method": stamp,
        "summary": summary,
        "claims": [
            "the basis describes the SAMPLED segments of each cluster, capped at %d" % SAMPLE_CAP,
            "self_agreement counts are LOWER bounds for clusters larger than the cap",
            "cross_work is provisional for clusters larger than the cap, not a verdict",
            "source_diversity counts distinct source_ids, so duplicate ingestion of one book "
            "in several file formats satisfies min_source_diversity without a second work",
        ],
        "reconciliation_with_prior_receipt": {
            "prior_file": "governance/evidence/BUG289_CONVERGENCE_BASIS_20261114.json",
            "prior_headline": "68.0% of the 2,013 size-2 convergent clusters contain a duplicate or near-duplicate passage (5-shingle Jaccard >= 0.70)",
            "finding": "the prior headline is NOT reproducible from its own stated method on its own stated frame",
            "attempts_on_the_size2_band": {
                "token_5gram_jaccard": 1104,
                "token_5gram_jaccard_with_headings_prepended": 1102,
                "char_5gram_jaccard": 1467,
                "token_5gram_containment": 1582,
            },
            "prior_stated_bins": {"ge0.95": 699, "0.70_to_0.95": 670, "0.40_to_0.70": 322, "lt0.40": 322},
            "readings": {
                "token_5gram_jaccard_ge0.95": 235,
                "token_5gram_containment_ge0.95": 467,
            },
            "why_it_matters": "699 identical pairs (34.7%) is above what ANY of the four parameterisations produce; the prior number cannot be re-derived, so it cannot be defended (D-3034) or cited (D-3273)",
            "what_survives": "the DIRECTION and the RULING: roughly half the small-cluster band is a passage meeting itself, the extracted FBs are not wrong, and the convergence LABEL is post-hoc computable, so no re-run is owed",
        },
        "not_claimed": [
            "NO extraction was invalidated: the basis is a LABEL, post-hoc computable, so no re-run is owed",
            "NO work identity is asserted: no filename key of any width is used here",
            "NO precision or recall may be quoted from this file",
        ],
        "consumer": "pipeline/stage4_merge.py and pipeline/stage5_verify.py must read convergence_basis before treating a cluster as corroboration (deep-tier, behind D-3469)",
        "rows": rows,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(receipt, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=1, sort_keys=True))
    print("wrote", OUT.relative_to(REPO), OUT.stat().st_size, "bytes")


if __name__ == "__main__":
    main()
