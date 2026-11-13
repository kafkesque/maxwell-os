#!/usr/bin/env python3
"""stage2_resume.py — the resume ledger: what an S2 checkpoint can prove about itself (C6/C16/C23).

WHY THIS MODULE EXISTS (BUG-1451/1452/1453, measured 2026-11-13, before an 86-hour run was launched).

The S2 checkpoint is a JSONL file of FBs written every 5 clusters, ATOMICALLY (tempfile -> fsync ->
os.replace) and READ BACK after every write. That writer was already sound. What was NOT sound is the
READER: three sidecars (`checkpoint.jsonl.segids`, `.gated_ids`, `.code_fingerprint`) each carried part of
the resume state, and the driver's resume path assumed all three were present and readable. Four
consequences, each reachable by killing the process at the wrong millisecond — which on a 19-93 hour run is
not an unlucky event, it is an expected one:

  A. THE CODE-FINGERPRINT RAIL WAS GATED BEHIND A SIDECAR. `check_stage_code_fingerprint` sat inside
     `if checkpoint.exists() and os.path.exists(segids_file)`, so a lost `.segids` disabled the BUG-614 rail
     that exists to stop a checkpoint being resumed by code that did not produce it.

  B. A MISSING `.segids` TURNED A RESUME INTO A FRESH START, SILENTLY. The FBs were on disk and unread;
     the driver printed no line at all and re-extracted the whole corpus. Work was not lost from disk, it
     was lost from the run.

  C. THE CHECKPOINT/SIDECAR WRITE ORDER LEFT A DUPLICATE WINDOW. The beat writes FBs first, then the
     segids — the SAFE order (re-do work, never lose it), but a kill in between means the next resume
     re-extracts up to 5 clusters whose FBs are already in the file. The singleton leg's own docstring
     called the resulting duplicate "caught by downstream dedup", i.e. the invariant was outsourced to a
     later stage instead of being held here.

  D. AN UNREADABLE CHECKPOINT WAS DISCARDED AND THEN OVERWRITTEN. The old `except` printed "Starting
     fresh — prior progress discarded", and the FIRST incremental beat then rewrote that same file with
     `force_shrink=True`. So the documented recovery for a corrupt checkpoint was to destroy it.

The repair is one idea: THE FBs ARE THE RECORD, THE SIDECARS ARE AN OPTIMISATION. Anything a checkpoint can
prove about itself is derived from the records it holds; a sidecar may add to that (a cluster that
legitimately produced no record, e.g. NULL or gated), never subtract from it. Nothing here deletes a row,
nothing here silently re-extracts, and nothing here decides to overwrite.

Pure functions only: no writes, no engine, no LLM. The caller prints and the caller exits.
"""
from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

#: A record names the cluster it came from under one of these keys. S2 FBs use `source_cluster`;
#: the singleton builder and the NULL ledger use `cluster_id`. Both are read so the ledger cannot be
#: silently blind to one of the two legs (BUG-1451).
CLUSTER_KEYS: tuple[str, ...] = ("source_cluster", "cluster_id")

#: The reading of a sidecar file. `ok` is the ONLY status that means the file was read.
SIDECAR_OK = "ok"
SIDECAR_MISSING = "missing"
SIDECAR_UNREADABLE = "unreadable"


def cluster_id_of(row: Mapping) -> str:
    """Return the cluster a record came from, or "" when it carries none (unkeyed record)."""
    for key in CLUSTER_KEYS:
        value = row.get(key)
        if isinstance(value, str) and value:
            return value
    return ""


def cluster_ids_of(rows: Sequence[Mapping]) -> tuple[set[str], int]:
    """Return (the set of cluster ids the records name, the count of records naming none)."""
    ids: set[str] = set()
    unkeyed: int = 0
    for row in rows:
        cid = cluster_id_of(row)
        if cid:
            ids.add(cid)
        else:
            unkeyed += 1
    return ids, unkeyed


def read_sidecar(path: str | Path) -> tuple[set[str], str]:
    """Read a JSON-list sidecar. Returns (the set, status) and NEVER raises.

    A missing sidecar is a normal state (legacy checkpoint, or a kill before the first beat), not an
    error: the caller reconciles from the records instead. An unreadable sidecar is reported, not
    repaired, because a sidecar may only ever ADD to what the records already prove (BUG-1451 B/C).
    """
    p = Path(path)
    if not p.exists():
        return set(), SIDECAR_MISSING
    try:
        with open(p, encoding="utf-8") as fh:
            payload = json.load(fh)
    except Exception:
        return set(), SIDECAR_UNREADABLE
    if not isinstance(payload, list):
        return set(), SIDECAR_UNREADABLE
    return {str(x) for x in payload if isinstance(x, str)}, SIDECAR_OK


def read_checkpoint(path: str | Path) -> tuple[list[dict], str]:
    """Read a JSONL checkpoint fail-closed. Returns (rows, status) and NEVER raises.

    `status` is "ok", "absent", or "unreadable: <Class>: <message>". A pretty-printed / torn line makes
    the whole file unreadable ON PURPOSE (D2332): a subset-parse of a checkpoint is a silent shortfall,
    which is the failure mode this reader exists to prevent. The caller must REFUSE on anything but
    "ok"/"absent" — see the module docstring, defect D.
    """
    p = Path(path)
    if not p.exists():
        return [], "absent"
    rows: list[dict] = []
    try:
        with open(p, encoding="utf-8") as fh:
            for lineno, line in enumerate(fh, 1):
                stripped = line.strip()
                if not stripped:
                    continue
                obj = json.loads(stripped)
                if not isinstance(obj, dict):
                    return [], f"unreadable: line {lineno} is not a JSON object"
                rows.append(obj)
    except Exception as exc:  # noqa: BLE001 - the status IS the return value; the caller refuses
        return [], f"unreadable: {type(exc).__name__}: {exc}"
    return rows, "ok"


@dataclass
class ResumeReading:
    """What a resume recovered, and what it had to reconstruct to get there (BUG-1451)."""

    processed_ids: set[str] = field(default_factory=set)
    gated_ids: set[str] = field(default_factory=set)
    recovered: set[str] = field(default_factory=set)
    unkeyed: int = 0
    duplicate_ids: int = 0
    segids_status: str = SIDECAR_OK
    gate_overlap: set[str] = field(default_factory=set)

    def report(self) -> list[str]:
        """The lines the caller prints. Every reconstruction is NAMED — a silent one is the bug."""
        lines: list[str] = []
        if self.recovered:
            lines.append(
                f"   🩹 Resume recovered {len(self.recovered)} cluster(s) from the checkpoint's own FBs — "
                f"they had records but were not marked processed (a kill between the checkpoint write and "
                f"the .segids write, or a lost .segids); they will NOT be re-extracted (BUG-1451)"
            )
        if self.segids_status != SIDECAR_OK:
            lines.append(
                f"   🩹 .segids is {self.segids_status} — the resume state was RECONSTRUCTED from "
                f"{len(self.processed_ids)} cluster reference(s) in the checkpoint; nothing was discarded"
            )
        if self.duplicate_ids:
            lines.append(
                f"   ⚠️  {self.duplicate_ids} cluster(s) carry more than one FB in the checkpoint — kept as-is "
                f"(a record is never dropped on resume); S6 upserts by fb_id, so this is storage, not loss"
            )
        if self.unkeyed:
            lines.append(
                f"   ⚠️  {self.unkeyed} record(s) name no source cluster — they cannot be reconciled to a "
                f"cluster and are kept verbatim; a legacy-shape record, not a residency claim"
            )
        if self.gate_overlap:
            lines.append(
                f"   ⚠️  {len(self.gate_overlap)} cluster(s) are both gated and record-bearing — kept in BOTH "
                f"sets (a multi-principle cluster can hold one gated row and one FB), never silently cleared"
            )
        return lines


def reconcile(
    rows: Sequence[Mapping],
    segids: set[str] | None = None,
    gated_ids: set[str] | None = None,
    *,
    segids_status: str = SIDECAR_OK,
) -> ResumeReading:
    """Union the record-derived cluster ids with the sidecars — the FBs are the record (BUG-1451).

    `processed_ids` is `segids | {cluster ids named by the checkpoint's own records}`. That single
    union closes defect C (a kill between the two writes no longer duplicates) and defect B (a lost
    `.segids` no longer restarts the run), because a cluster with a record on disk is done by
    definition — the record could not exist otherwise.

    `gated_ids` is returned UNCHANGED. A cluster can legitimately appear in both sets (one gated row
    plus one extracted FB from a multi-principle cluster), so clearing one from the other would either
    re-extract a cluster that already has a record or retire a real `--reprocess-gated` opportunity.
    The overlap is REPORTED instead of resolved — this function never guesses.
    """
    segids = set(segids or ())
    gated = set(gated_ids or ())
    fb_cids, unkeyed = cluster_ids_of(rows)

    seen: set[str] = set()
    duplicates: int = 0
    for row in rows:
        cid = cluster_id_of(row)
        if not cid:
            continue
        if cid in seen:
            duplicates += 1
        else:
            seen.add(cid)

    return ResumeReading(
        processed_ids=segids | fb_cids,
        gated_ids=gated,
        recovered=fb_cids - segids,
        unkeyed=unkeyed,
        duplicate_ids=duplicates,
        segids_status=segids_status,
        gate_overlap=fb_cids & gated,
    )
