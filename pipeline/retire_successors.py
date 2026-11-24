#!/usr/bin/env python3
"""pipeline/retire_successors.py — BUG-1735: the successor-join instrument.

WHY THIS MODULE EXISTS (the defect it closes, MEASURED 2026-11-24). The approved retirement (D-3640,
`pipeline/retire_rows.py`) writes `superseded_by` as ONE scalar pointer, but the re-cluster dissolves an
over-cap cluster into 2 or 3 successor parts for EVERY one of the 284 measured clusters (0 of 284 has a
true 1:1 successor). A single pointer is therefore a false provenance claim on every retired row: it
asserts the concept is carried by ONE successor when it is carried by two or three, and silently drops
the rest. This module computes, for each retired row, the DECISIVE successor (greatest evidence overlap,
deterministic tie-break by `fb_id`) AND the FULL successor set, so the scalar `superseded_by`
column stops being asked to carry a set: the row keeps a true pointer, the receipt keeps the truth about
the others (see config/supersede_merge.yaml#supersede.successor).

WHAT THIS IS, AND IS NOT.
  * It is PURE COMPUTATION — standard library only, no engine, no store handle, no side effects. The
    caller hands it records; it hands back a plan. This is why it is safe to build and test NOW, before
    FT-1 launches (building a join at hour seven of a run is how defects enter).
  * It REFUSES, never defaults. The one case that means the concept did NOT survive the re-cut is "the
    retired row's evidence matches NO successor"; that must raise, not quietly pick an arbitrary row.
  * It never merges and never re-keys. Successor identity is taken from the rows the caller passes
    (`fb_id`), never re-derived from the retired row, because a guessed successor is a false claim
    of provenance with a receipt attached (D-3640 clause 3).
"""
from __future__ import annotations

import re
from typing import Any


class SuccessorRefused(RuntimeError):
    """The successor-join was refused before any pointer was emitted; the message names the row and why."""


#: One spelling of "the same evidence passage", aligned with the repo's verbatim-substring convention
#: (tests/golden_validate.py treats evidence as case-insensitive verbatim text). Collapse all runs of
#: whitespace to one space, then casefold. This is algorithmic, not a threshold (no C12 constant here).
_WS = re.compile(r"\s+")


def _norm(passage: str) -> str:
    """Normalise one evidence passage to the comparable form: collapse whitespace, casefold."""
    return _WS.sub(" ", str(passage).strip()).casefold()


def evidence_set(record: dict[str, Any]) -> frozenset[str]:
    """Return the record's evidence passages as a normalised, deduplicated set (empty if none)."""
    return frozenset(_norm(p) for p in (record.get("evidence_passages") or []) if str(p).strip())


def evidence_overlap(a: dict[str, Any], b: dict[str, Any]) -> int:
    """Count the normalised evidence passages shared verbatim by two records."""
    sa, sb = evidence_set(a), evidence_set(b)
    if not sa or not sb:
        return 0
    return len(sa & sb)


def _successor_key(record: dict[str, Any]) -> str:
    """The successor's fb_id — the value `retire_rows` validates (`WHERE fb_id = ?`) and writes into `superseded_by`.

    BUG-1735 addendum (2026-11-24): this used to return `identity_key(name, source_ids)` — a CONCEPT key, not a row
    pointer — on the false premise that `retire_rows` "requires" identity_key. `retire_rows` refuses any successor it
    cannot resolve as fb_id, so an identity_key here would make the handoff refuse all 226 rows. `superseded_by` is a
    provenance pointer to a COMMITTED ROW, so it holds the fb_id; the full successor set lives in the receipt.
    """
    fb_id = record.get("fb_id")
    if not str(fb_id or "").strip():
        raise SuccessorRefused(
            "retire_successors: a successor record carries no fb_id — `superseded_by` is a row pointer, not a "
            "concept key, and cannot be minted from name+source_ids alone (BUG-1735)")
    return str(fb_id)


def retire_successors(
    retired_rows: list[dict[str, Any]],
    successor_fbs: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Compute the decisive successor + full successor set for every retired row.

    For each retired row the successor set is every successor FB whose evidence_passages share at least
    one normalised passage with the retired row; the DECISIVE successor is the one with the GREATEST
    overlap, ties broken deterministically by ascending fb_id. A retired row whose evidence
    matches NO successor raises `SuccessorRefused` — the one case that means the concept did not survive.

    Returns, in stable input order, one plan row per retired row:
      {fb_id, superseded_by, successor_set, overlaps}
    where `superseded_by` is the decisive successor's fb_id, `successor_set` is the sorted list of
    every successor's fb_id (overlap > 0), and `overlaps` maps each successor fb_id to its
    overlap count. Pure: no I/O, no clock, byte-identical on identical input.
    """
    if not retired_rows:
        raise SuccessorRefused("retire_successors: an empty retired-row list is refused — a join that joins "
                               "nothing is indistinguishable from one whose filter matched nothing (D-3640)")
    if not successor_fbs:
        raise SuccessorRefused("retire_successors: an empty successor list is refused — every retired row would "
                               "report zero overlap and the concept would be declared dead when no successor "
                               "population was even provided")

    plan: list[dict[str, Any]] = []
    for row in retired_rows:
        row_id = row.get("fb_id")
        overlaps: dict[str, int] = {}
        for fb in successor_fbs:
            ov = evidence_overlap(row, fb)
            if ov > 0:
                overlaps[_successor_key(fb)] = ov

        if not overlaps:
            raise SuccessorRefused(
                f"retire_successors: row {row_id!r} ({row.get('name', '')!r}) has evidence that matches NO "
                f"successor — the concept did not survive the re-cut; refusing rather than minting a false pointer"
            )

        # Decisive = greatest overlap; tie broken by ascending fb_id (deterministic, stable).
        decisive = min(overlaps, key=lambda k: (-overlaps[k], k))
        plan.append({
            "fb_id": row_id,
            "superseded_by": decisive,
            "successor_set": sorted(overlaps),
            "overlaps": overlaps,
        })
    return plan


def part_membership(
    retired_rows: list[dict[str, Any]],
    part_segment_map: dict[str, str],
) -> dict[str, list[str]]:
    """Resolve each retired row's evidence segments to the successor parts that inherit them.

    `part_segment_map` maps segment_id -> successor part id (the re-cluster emission). A retired row's
    `source_segments` are the segments of its ORIGINAL (over-cap) cluster; the parts that contain those
    segments are the successor parts the concept could be carried by. This is CANDIDATE-DISCOVERY
    provenance for the receipt — the DECISIVE computation above is the evidence-overlap judgement, and
    never relies on this map. A segment present in no part is dropped (the re-cut may retire a segment).
    """
    membership: dict[str, list[str]] = {}
    for row in retired_rows:
        segs = [str(s) for s in (row.get("source_segments") or [])]
        parts: list[str] = []
        for seg in segs:
            part = part_segment_map.get(seg)
            if part and part not in parts:
                parts.append(part)
        membership[str(row.get("fb_id"))] = parts
    return membership


def main(argv: list[str] | None = None) -> int:
    """CLI: read retired rows + successor FBs as JSONL and print the decisive/full-set plan as JSON.

    Usage: retire_successors.py RETIRED_JSONL SUCCESSORS_JSONL [--parts PART_SEGMENT_MAP_JSON]
    No store handle, no engine — the caller points at the two checkpoint files.
    """
    import argparse
    import json
    import sys
    from pathlib import Path

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("retired", help="JSONL of retired FB rows")
    parser.add_argument("successors", help="JSONL of successor FB rows")
    parser.add_argument("--parts", default=None, help="optional JSON {segment_id: part_id} re-cluster map")
    args = parser.parse_args(argv)

    def _load(path: str) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        with Path(path).open(encoding="utf-8") as fh:
            for line in fh:
                if line.strip():
                    rows.append(json.loads(line))
        return rows

    retired = _load(args.retired)
    successors = _load(args.successors)
    plan = retire_successors(retired, successors)
    if args.parts:
        with Path(args.parts).open(encoding="utf-8") as fh:
            part_map: dict[str, str] = json.load(fh)
        membership = part_membership(retired, part_map)
        for row in plan:
            row["parts"] = membership.get(str(row["fb_id"]), [])
    sys.stdout.write(json.dumps(plan, indent=2, sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
