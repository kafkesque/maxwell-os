#!/usr/bin/env python3
"""pipeline/stage2_evidence_eligibility.py - the S2 evidence allow-list, split out of stage2_extract.py (T-221).

WHY THIS MODULE EXISTS (measured, not aesthetic). `pipeline/stage2_extract.py` stood at 101,128 bytes against the
R5 whole-file cap of 100,000 (BUG-746 / config/r5_review_gate.yaml tiers.deep.max_source_chars), so it could not
receive a whole-file R5 APPROVE and therefore could not be committed at all - every later change to it would have
inherited that deadlock. These three functions are a single cohesive responsibility (which stored passages count
as EVIDENCE), they are pure, and nothing outside `stage2_extract.py` imported them (checked: 0 external
consumers). Extracting them is T-221's proven method at the smallest safe grain: no behaviour change, no signature
change, and `stage2_extract.py` re-imports the same names so every existing call site is untouched.

WHAT THEY DO. BUG-1471: an extraction must never be STORED with a table of contents, a page-number run, or a
converter `!image` placeholder standing in for its evidence, because S5 would then verify the claim against that
furniture and agree with it - self-consistent garbage, one layer down from BUG-1465. The allow-list (never a
deny-list, D-3472 spirit) is applied at S2 WRITE time; the CALLER owns the floor and re-queues below it.

Every threshold and pattern comes from `config/pipeline_config.yaml#stage2.evidence_eligibility` via
`pipeline_paths` (C12/C20) - there are no literals here. All three functions are pure: no clock, no path,
no model, no write.

D-3508 note: `_excerpt_sha16` is the content half of the (source_book, excerpt_sha16) provenance anchor
(BUG-1470 / D-3473: identity is content, never the cluster, because a cluster id re-cuts on any insertion).
"""

from __future__ import annotations

import hashlib

from pipeline.pipeline_paths import (
    S2_EVIDENCE_ENUMERATOR_PATTERN,
    S2_EVIDENCE_MAX_LEADING_ENUMERATORS,
    S2_EVIDENCE_MIN_SENTENCES,
    S2_EVIDENCE_RESIDUE_PATTERNS,
)

__all__ = ["_eligible_evidence", "_excerpt_sha16", "_passage_is_eligible"]

def _excerpt_sha16(evidence_passages: list[str]) -> str:
    """BUG-1470 / D-3473: the content half of the (source_book, excerpt_sha16) provenance anchor.

    Identity is content, never the cluster (D-3473): a cluster id re-cuts on any insertion
    (BUG-1432/1433), so the thing that survives re-conversion is the excerpt the principle was
    read from. This returns the sha256 of the PRIMARY evidence passage (first non-empty), truncated
    to 16 hex chars; the book half of the anchor is ``primary_source.book``, stamped by
    ``_enrich_provenance``. When a book is re-converted its excerpt bytes change, so the anchor
    changes and the new row is legitimately new while the old row is superseded (T-392). Empty
    string when there is no excerpt (nothing to anchor). Pure — no clock, no path, no model.
    """
    for passage in (evidence_passages or []):
        if passage and passage.strip():
            return hashlib.sha256(passage.strip().encode("utf-8")).hexdigest()[:16]
    return ""


def _passage_is_eligible(text: str) -> bool:
    """BUG-1471 allow-list: is this passage eligible evidence (prose, not furniture or residue)?

    Three conditions, all must hold (D-3472 allow-list spirit, never a deny-list):
      (a) free of ``!image`` / HTML-entity residue;
      (b) not a TOC/page-number run — at most ``max_leading_enumerators`` leading ``N. : text`` enumerators;
      (c) a multi-sentence prose span — at least ``min_sentences`` sentence terminators.
    Pure. Thresholds and patterns come from config (pipeline_paths), never literals (C12/C20).
    """
    t = text.strip() if text else ""
    if not t:
        return False
    if any(pat.search(t) for pat in S2_EVIDENCE_RESIDUE_PATTERNS):
        return False  # (a) converter residue — !image placeholder or &entity;
    if len(S2_EVIDENCE_ENUMERATOR_PATTERN.findall(t)) > S2_EVIDENCE_MAX_LEADING_ENUMERATORS:
        return False  # (b) a TOC/page-number run, not prose
    if sum(t.count(c) for c in ".!?") < S2_EVIDENCE_MIN_SENTENCES:
        return False  # (c) not a multi-sentence prose span
    return True


def _eligible_evidence(passages: list[str]) -> tuple[list[str], int]:
    """BUG-1471: the eligible subset of evidence_passages (in order) plus the dropped count.

    Dropped passages are removed from evidence at S2 write time so S5 never verifies a claim against a
    table of contents or a ``!image`` placeholder — self-consistent garbage, BUG-1465 one layer down. The
    CALLER decides the floor: fewer than ``S2_EVIDENCE_MIN_ELIGIBLE_PASSAGES`` remaining means RE-QUEUE,
    never extract on furniture. Pure — no clock, no path, no model, no write.
    """
    eligible = [p for p in (passages or []) if _passage_is_eligible(p)]
    return eligible, len(passages or []) - len(eligible)
