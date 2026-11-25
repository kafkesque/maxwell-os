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
  - a baseline checkpoint whose CODE FINGERPRINT differs from the running stage's fingerprint (added 2026-11-25,
    MEASURED finding: corpus-pass-20261112 was produced under 93f19e294a0c9057 while the tree now reads
    633a15a6e7afe9f1, because stage2_extract.py changed after the baseline ran — so its "already done" set was
    produced by a DIFFERENT extractor, and skipping on it would build a mixed-generation corpus, which is the one
    thing stale_source/retirement analysis cannot reason about). A missing fingerprint on the baseline is refused on
    the same grounds: unverifiable is not the same as verified. The refusal carries an explicit, config-declared
    WAIVER (``stage2.delta_allow_fingerprint_mismatch``) so proceeding is a DECISION with a receipt, never a default;
  - a cluster whose member list is present but whose id count disagrees with its own `segment_ids`.
"""
from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from scripts.lib import (
    yaml_fast,  # D-2646: the ONE YAML entry point (CSafeLoader, SafeLoader fallback)
)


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


@lru_cache(maxsize=1)
def _waiver_declared() -> bool:
    """True when config declares that a fingerprint mismatch may be waived (C12: never a CLI flag).

    The waiver lives in config rather than a command-line switch for a measured reason: ``stage2_extract.py`` sits
    81 bytes under a hard 100,000-byte review cap, so the caller has no room to grow a flag, and a config key is
    also the only form of waiver that survives in the record.
    """
    config = Path(__file__).resolve().parent.parent / "config" / "pipeline_config.yaml"
    try:
        declared = yaml_fast.load(config) or {}
    except Exception as exc:  # noqa: BLE001 - C16: an unreadable declaration is never a silent default
        raise DeltaRefused(f"the stage2 declaration is unreadable ({exc}) — a delta cannot be justified without it") from None
    block = declared.get("stage2") or {}
    return bool(block.get("delta_allow_fingerprint_mismatch", False))


def baseline_fingerprint(prior_checkpoint_path: Path) -> str:
    """Return the fingerprint the BASELINE recorded beside its checkpoint, or '' when it recorded none."""
    sidecar = Path(str(prior_checkpoint_path) + ".code_fingerprint")
    if not sidecar.exists():
        return ""
    try:
        payload = json.loads(sidecar.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return ""
    return str(payload.get("fingerprint_id") or "")


def _iter_jsonl(path: Path) -> Iterable[dict]:
    with Path(path).open(encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if line:
                yield json.loads(line)


def _refuse_on_code_drift(prior_checkpoint_path: Path, prior_run_id: str) -> dict[str, str]:
    """Refuse a skip set whose producing code is not the code running now, unless the waiver is declared.

    Returns a receipt fragment for the caller to record when the waiver IS declared, so a waived delta states its own
    provenance instead of looking like a clean one.
    """
    from pipeline.stamp import (
        stage_code_fingerprint,  # local: stamp imports the config layer this module sits above
    )

    stored = baseline_fingerprint(prior_checkpoint_path)
    current = stage_code_fingerprint("stage2")
    if stored and stored == current:
        return {}
    why = ("the baseline recorded no fingerprint" if not stored
           else f"the baseline was produced by {stored}, the tree now reads {current}")
    if not _waiver_declared():
        raise DeltaRefused(
            f"the baseline {prior_run_id!r} cannot justify a skip: {why}. Skipping on it would build a corpus from "
            f"two extractors at once, which stale_source/retirement analysis cannot reason about. Either run WITHOUT "
            f"--delta-from (extract the whole target set under one code version), or record the decision by setting "
            f"stage2.delta_allow_fingerprint_mismatch: true in config/pipeline_config.yaml.")
    return {"code_drift_waived": True, "baseline_fingerprint": stored, "current_fingerprint": current}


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

    drift = _refuse_on_code_drift(Path(prior_checkpoint_path), prior_run_id)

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
            **drift,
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
    drift = _refuse_on_code_drift(Path(prior_checkpoint_path), prior_run_id)
    delta = build_delta(clusters, prior_clusters_path, prior_checkpoint_path, prior_run_id, ceiling)
    kept = [c for c in clusters if delta.wants(c)]
    stats = {**dict(delta.stats), **drift}
    if not kept:
        raise DeltaRefused(
            f"the delta leaves 0 target(s) of {len(clusters)} — a finished corpus or an over-broad key; both need a "
            f"human, neither needs a model")
    return kept, stats
