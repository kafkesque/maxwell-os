#!/usr/bin/env python3
"""EXACT S2 target set for FT-1 (HOME: tools/, because a control in temp/ is a claim nobody can run): new convergent clusters, matched against what was already extracted.

The question "do we re-extract everything or just new targets" has an exact answer once the NEW cluster output
exists. It does now: /tmp/recluster_20261124.jsonl, produced by tools/measure_s15_recluster_cost.py --emit over
corpus-pass-20261112's own vectors (0 engine calls). This joins:

  OLD  clusters (corpus-pass-20261112 checkpoint) -> which of them are convergent, by the PIPELINE's definition
  NEW  clusters (the BUG-1464-conformant re-cluster) -> same definition, recomputed from source_ids
  S2   records (what was actually extracted) -> which old clusters already produced FBs

and reports the population S2 must genuinely pay for. Read-only, no engine, no writes.
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pipeline.stage1_5_embed_cluster as s15  # noqa: E402
from pipeline.book_metadata import resolve_source_ids  # noqa: E402  (D3045: import the door's key)

OLD = ROOT / "knowledge pipeline" / "stage1_5_embed_cluster" / "corpus-pass-20261112" / "checkpoint.jsonl"
NEW = Path("/tmp/recluster_20261124.jsonl")
S2 = ROOT / "knowledge pipeline" / "stage2_extract" / "corpus-pass-20261112" / "checkpoint.jsonl"
SECONDS_PER_RECORD = 18.4


def membership_key(ids: list[str]) -> str:
    """Identity of a cluster's INPUT MEMBERSHIP, order-free (order is a sampling detail, not the set)."""
    return hashlib.sha256("\x00".join(sorted(ids)).encode()).hexdigest()


def convergent_by_source_ids(ids: list[str], seg_book: dict[str, str]) -> bool:
    """The PIPELINE's definition, computed by the PIPELINE's own resolver.

    FIRST ATTEMPT RE-IMPLEMENTED IT (distinct `source_id` off the segment dict) and returned 0 convergent of
    18,190 - the segments carry no `source_id` at all, only `source_book`, and the canonical id is
    `resolve_source_ids(books)` (D2176). Re-implementing a definition is how a reading becomes a different
    reading; the zero was loud, a subtler divergence would not have been (D3045: import the door's key).
    """
    books = sorted({seg_book.get(i, "unknown") for i in ids})
    return len(resolve_source_ids(books)) >= s15.S15_MIN_SOURCE_DIVERSITY


def main() -> int:
    seg_book: dict[str, str] = {}
    for seg in s15.load_segments():
        seg_book[str(seg.get("segment_id") or "")] = str(seg.get("source_book") or "unknown")

    old: dict[str, dict] = {}
    with OLD.open(encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                rec = json.loads(line)
                old[membership_key(rec["segment_ids"])] = rec

    extracted = set()
    with S2.open(encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                row = json.loads(line)
                extracted.add(str(row.get("source_cluster") or row.get("cluster_id") or ""))

    old_conv = {k: r for k, r in old.items() if r.get("is_convergent")}
    old_conv_ids = [k for k, r in old_conv.items() if r.get("cluster_id") in extracted]

    new_rows = [json.loads(line) for line in NEW.read_text(encoding="utf-8").splitlines() if line.strip()]
    new_conv = [r for r in new_rows if convergent_by_source_ids(r["segment_ids"], seg_book)]
    new_keys = {membership_key(r["segment_ids"]) for r in new_conv}

    matched = [r for r in new_conv if membership_key(r["segment_ids"]) in old_conv]
    matched_and_extracted = [r for r in matched if old[membership_key(r["segment_ids"])].get("cluster_id") in extracted]
    genuinely_new = [r for r in new_conv if membership_key(r["segment_ids"]) not in old_conv]
    changed_membership = [r for r in matched if old[membership_key(r["segment_ids"])].get("cluster_id") not in extracted]

    #: SAMPLING IS ORDER-DEPENDENT (stratified round-robin over the cluster's own member order), so identical
    #: MEMBERSHIP is necessary but not sufficient for reuse: a reordered cluster can feed different passages.
    #: This is the reading that decides whether an extraction store is worth building at all.
    identical_order = sum(1 for r in matched
                          if r["segment_ids"] == old[membership_key(r["segment_ids"])]["segment_ids"])

    report = {
        "old_convergent": len(old_conv),
        "old_convergent_with_fbs": len(old_conv_ids),
        "new_clusters": len(new_rows),
        "new_convergent": len(new_conv),
        "new_convergent_matching_an_old_cluster": len(matched),
        "  of those, ALREADY EXTRACTED (reusable)": len(matched_and_extracted),
        "  of those, never extracted (owed)": len(changed_membership),
        "new_convergent_that_are_brand_new": len(genuinely_new),
        "S2_targets_that_must_be_extracted": len(genuinely_new) + len(changed_membership),
        "hours_if_only_those": round((len(genuinely_new) + len(changed_membership)) * SECONDS_PER_RECORD / 3600, 2),
        "hours_if_all_new_convergent": round(len(new_conv) * SECONDS_PER_RECORD / 3600, 2),
        "old_convergent_lost_by_the_recut": len(set(old_conv) - new_keys),
        "matched_clusters_with_IDENTICAL_member_ORDER": identical_order,
        "reuse_upper_bound_clusters": len(matched_and_extracted),
        "hours_saved_if_order_is_stable": round(len(matched_and_extracted) * SECONDS_PER_RECORD / 3600, 2),
    }
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
