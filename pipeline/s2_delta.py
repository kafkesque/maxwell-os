#!/usr/bin/env python3
"""s2_delta.py — WHICH CLUSTERS S2 MUST EXTRACT, proven by content rather than assumed from a run id.

WHY THIS EXISTS (BUG-1730, MEASURED 2026-11-24). S2 resumes from a checkpoint scoped to ONE run id and keyed by
`cluster_id`, which is a LOCATOR (D-3473). A new generation therefore starts with an empty ledger and re-extracts
every convergent cluster — including the 3,507 whose INPUT is byte-identical to one that already produced FBs
(17.92 h of already-paid work). MEASURED on the 2026-11-24 re-cluster: of 4,823 new convergent clusters, 3,507
match a previously-extracted cluster EXACTLY, 703 match a cluster that never produced a record, and 613 are new.
So the pass OWES 1,316 extractions (6.73 h), not 4,823 (24.65 h).

THE KEY IS THE MEMBER LIST IN ORDER, not the membership. S2 samples by stratified round-robin over the cluster's
own member ORDER, so a reordered cluster can feed different passages and is a DIFFERENT extraction. MEASURED:
4,210 of 4,210 matched clusters happened to keep their order — which is why reuse is exact this time — but the
key must not ASSUME it. Order-sensitivity is the safe direction: it can only cause extra work, never a wrong skip.

WHAT IT REFUSES, because each refusal is a way a skip-set could silently hollow out a generation:
  - a baseline run id that names no record in the baseline checkpoint (the wrong file, or the wrong run);
  - a baseline checkpoint with NO records (an empty baseline would make the delta everything, silently);
  - a skip fraction above the declared ceiling (an over-broad key would delete the generation's work);
  - a cluster whose member list is present but whose id count disagrees with its own `segment_ids`.
"""
from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path


class DeltaRefused(Exception):
    """The skip set cannot be trusted, so the caller must extract everything rather than guess."""


@dataclass
class Delta:
    """The declared target decision: which clusters to skip, and the receipt proving why."""

    skip_keys: set[str] = field(default_factory=set)
    skip_cluster_ids: list[str] = field(default_factory=list)
    stats: dict[str, object] = field(default_factory=dict)

    def wants(self, cluster: dict) -> bool:
        """True when this cluster must be EXTRACTED (it is not provably already done)."""
        return ordered_key(cluster.get("segment_ids") or []) not in self.skip_keys


def ordered_key(segment_ids: Sequence[str]) -> str:
    """Identity of an extraction's INPUT: the member list IN ORDER, NUL-joined.

    Order is part of the identity because sampling walks the list. A set-based key would call a reordered cluster
    "already done" and feed it a different sample — the one failure mode that would make reuse WRONG rather than
    merely wasteful.
    """
    return hashlib.sha256("\x00".join(str(sid) for sid in segment_ids).encode()).hexdigest()


def _iter_jsonl(path: Path) -> Iterable[dict]:
    with Path(path).open(encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if line:
                yield json.loads(line)


def build_delta(
    clusters: Sequence[dict],
    prior_clusters_path: Path,
    prior_checkpoint_path: Path,
    prior_run_id: str,
    ceiling: float,
) -> Delta:
    """Return which of `clusters` are provably already extracted under `prior_run_id`.

    Args:
        clusters: The clusters this run would extract (each needs `cluster_id` and `segment_ids`).
        prior_clusters_path: The BASELINE run's S1.5 checkpoint (its clusters, with `segment_ids`).
        prior_checkpoint_path: The BASELINE run's S2 checkpoint (the FBs it actually produced).
        prior_run_id: The run id the baseline must name; a mismatch is a refusal, never a warning.
        ceiling: Largest admissible skip fraction. Above it the key is judged over-broad.

    Returns:
        A `Delta` whose `wants()` answers per cluster, with a receipt in `stats`.

    Raises:
        DeltaRefused: the baseline cannot be trusted to justify a skip.
    """
    if not prior_run_id:
        raise DeltaRefused("no baseline run id was declared — a skip set with no named baseline is a guess")
    if not Path(prior_checkpoint_path).exists():
        raise DeltaRefused(f"the baseline S2 checkpoint is absent: {prior_checkpoint_path}")

    produced: set[str] = set()
    described_runs: set[str] = set()
    for row in _iter_jsonl(Path(prior_checkpoint_path)):
        cid = str(row.get("source_cluster") or row.get("cluster_id") or "")
        if cid:
            produced.add(cid)
        run = str(row.get("pipeline_run_id") or "")
        if run:
            described_runs.add(run)
    if not produced:
        raise DeltaRefused(
            f"the baseline checkpoint {prior_checkpoint_path} holds no record — an empty baseline would make "
            f"the whole generation look 'already done'")
    if described_runs and prior_run_id not in described_runs:
        raise DeltaRefused(
            f"the baseline checkpoint names run(s) {sorted(described_runs)} — not the declared {prior_run_id!r}; "
            f"the file is not the baseline it was called")

    prior_keys: dict[str, str] = {}
    prior_count = 0
    for rec in _iter_jsonl(Path(prior_clusters_path)):
        cid = str(rec.get("cluster_id") or "")
        if not cid:
            continue
        members = [str(s) for s in (rec.get("segment_ids") or [])]
        if not members or int(rec.get("size") or len(members)) != len(members):
            raise DeltaRefused(f"baseline cluster {cid} disagrees with itself about its own size")
        prior_count += 1
        if cid in produced:
            prior_keys[ordered_key(members)] = cid

    skip: dict[str, str] = {}
    for cluster in clusters:
        members = [str(s) for s in (cluster.get("segment_ids") or [])]
        key = ordered_key(members)
        if key in prior_keys:
            skip[key] = str(cluster.get("cluster_id") or "")

    total = len(clusters)
    fraction = (len(skip) / total) if total else 0.0
    if fraction > ceiling:
        raise DeltaRefused(
            f"the skip set covers {len(skip)}/{total} = {fraction:.1%} of the targets, above the declared ceiling "
            f"{ceiling:.0%} — a key this broad is more likely to be wrong than the corpus is repetitive")

    return Delta(
        skip_keys=set(skip),
        skip_cluster_ids=sorted(skip.values()),
        stats={
            "baseline_run_id": prior_run_id,
            "baseline_clusters": prior_count,
            "baseline_records": len(produced),
            "baseline_extracted_clusters_keyed": len(prior_keys),
            "targets_in": total,
            "targets_skipped": len(skip),
            "targets_remaining": total - len(skip),
            "skip_fraction": round(fraction, 4),
            "ceiling": ceiling,
            "key": "sha256(segment_ids joined by NUL, IN ORDER)",
        },
    )


def apply_delta(
    clusters: Sequence[dict],
    prior_run_id: str,
    prior_clusters_path: Path,
    prior_checkpoint_path: Path,
    ceiling: float,
) -> tuple[list[dict], dict[str, object]]:
    """Filter `clusters` down to the ones this run must extract, and return the receipt.

    Kept here rather than inline in `stage2_extract.py` for two reasons that both cost quality if ignored: the
    policy is then reviewed WHOLE (the stage file is over the whole-file review cap, so an inline block would only
    ever be diff-reviewed), and the stage keeps a thin call site instead of growing a file that is already large.

    Args:
        clusters: The declared target set (convergent or single-source, per the mode flags).
        prior_run_id: The BASELINE run whose already-extracted clusters may be skipped.
        prior_clusters_path: Baseline S1.5 checkpoint.
        prior_checkpoint_path: Baseline S2 checkpoint.
        ceiling: Largest admissible skip fraction.

    Returns:
        `(kept, stats)` — the clusters still owed, and the receipt describing what was skipped and why.

    Raises:
        DeltaRefused: the baseline cannot justify a skip, or the delta would leave NO work at all (a finished
            corpus and an over-broad key look identical from here, and both need a human, not a model).
    """
    delta = build_delta(clusters, prior_clusters_path, prior_checkpoint_path, prior_run_id, ceiling)
    kept = [c for c in clusters if delta.wants(c)]
    stats = dict(delta.stats)
    if not kept:
        raise DeltaRefused(
            f"the delta leaves 0 target(s) of {len(clusters)} — a finished corpus or an over-broad key; both need a "
            f"human, neither needs a model")
    return kept, stats
