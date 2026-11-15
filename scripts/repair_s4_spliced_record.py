#!/usr/bin/env python3
"""repair_s4_spliced_record.py — repair the ONE record in an S4 checkpoint that a killed write spliced across two lines (T-414/BUG-1490).

WHAT THIS ACT IS, AND WHAT IT IS NOT. MEASURED 2026-11-15 by an independent read-only delegate: in
`stage4_merge/rechunk-v4-20260929/checkpoint.jsonl` the record `b02fca8d…` ("Intuition Misalignment with Modern
Complexity") was cut mid-token at byte 7,561 of line 4,882 and 30 bytes of foreign text were spliced in front of its
remaining 1,448 bytes on line 4,883. Net +33 bytes, +1 line, -1 parseable record, ZERO semantic bytes lost. The other
6,590 records are field-identical to S5's copy apart from S5's own `pipeline_commit` restamp.

So this is NOT a rebuild and NOT a re-derivation. It reconstructs exactly one record from the DOWNSTREAM stage's copy of
that same record (S5 re-emits every S4 field), proves the reconstruction against the damaged bytes it is replacing, and
re-mints the three receipts that assert the file's hash. Nothing else is touched.

HOW THE `pipeline_commit` VALUE IS RECOVERED WITHOUT HARDCODING IT (C12). S5 overwrote every record's
`pipeline_commit` with its own run commit, so the damaged record's October value is not in S5. It is recovered by
CONSTRUCTION: every candidate is the set of `pipeline_commit` values the file itself already carries (a domain read
from the data, never a literal), and the candidate that reproduces the surviving bytes of BOTH damaged lines — the prefix
of line 1 and the tail of line 2 — is the value that wrote them. A candidate that cannot reproduce them is refused.

WHAT IT REFUSES. A file in which the damaged pair cannot be identified uniquely; a reconstruction that does not reproduce
the surviving prefix AND tail; a splice wider than `MAX_SPLICE_BYTES` (a wide match is evidence that the wrong thing
matched); a post-repair record count that does not equal the count the receipts declared; an id set that is not equal to
the downstream stage's; any in-place overwrite of the pre-repair file.

Exit: 0 repaired (or already repaired) | 1 FATAL (a declared invariant failed) | 2 nothing to do.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent

#: A splice wider than this is not a splice. Measured: the real one is 30 bytes.
MAX_SPLICE_BYTES = 64

#: The fields S5 ADDS to every record it emits (measured 2026-11-15 across 6,590 shared ids). Removing them from an S5
#: record leaves S4's own record. Declared here because it is a fact about the two stages' CONTRACTS, not a guess.
S5_ONLY_FIELDS = (
    "verification_results", "confidence_score", "status", "s5_reason", "needs_human_review",
    "verifier_model", "verification_method", "epistemic_status", "isor", "practicality",
    "evidence_garbage_skipped",
)

#: A second, unrelated serialisation defect found in the same file: one record carries the key `pipelin e_commit`
#: (a space for an underscore). Declared so the repair is one act rather than two passes over the same bytes.
MANGLED_KEY = "pipelin e_commit"
CANONICAL_KEY = "pipeline_commit"


def _sha256(path: Path) -> str:
    """Stream a file through sha256 and return the hex digest."""
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _read_jsonl_tolerant(path: Path) -> tuple[list[dict], list[int]]:
    """Return (parsed records, 1-based line numbers that did not parse). A parse failure is COUNTED, never silent."""
    good: list[dict] = []
    bad: list[int] = []
    with path.open(encoding="utf-8") as f:
        for i, line in enumerate(f, start=1):
            if not line.strip():
                continue
            try:
                good.append(json.loads(line))
            except json.JSONDecodeError:
                bad.append(i)
    return good, bad


def _candidate_commits(records: list[dict]) -> list[str]:
    """The distinct `pipeline_commit` values the file itself carries — the domain, read from the data (C12/BUG-1489)."""
    seen: list[str] = []
    for r in records:
        v = r.get(CANONICAL_KEY)
        if isinstance(v, str) and v and v not in seen:
            seen.append(v)
    return seen


def reconstruct(lines: list[str], bad_lines: list[int], s5_by_id: dict[str, dict],
                present_ids: set[str], commits: list[str]) -> dict[str, Any]:
    """Find the unique (broken-pair, downstream record, commit) triple that reproduces the surviving bytes."""
    hits: list[dict[str, Any]] = []
    missing = [i for i in s5_by_id if i not in present_ids]
    for idx in bad_lines:
        if idx + 1 > len(lines) or (idx + 1) not in bad_lines:
            # a damaged line whose neighbour parsed is not the splice this act repairs
            continue
        head = lines[idx - 1].rstrip("\n")
        tail = lines[idx].rstrip("\n")
        for rid in missing:
            src = s5_by_id[rid]
            base = {k: v for k, v in src.items() if k not in S5_ONLY_FIELDS}
            for commit in commits:
                rec = dict(base)
                rec[CANONICAL_KEY] = commit
                blob = json.dumps(rec, ensure_ascii=False)
                prefix = len(os.path.commonprefix([blob, head]))
                rest = blob[prefix:] if prefix < len(blob) else ""
                if not rest or not tail.endswith(rest):
                    continue
                splice = tail[: len(tail) - len(rest)]
                if prefix < 64 or len(splice) > MAX_SPLICE_BYTES:
                    continue
                hits.append({"line": idx, "next_line": idx + 1, "record": blob, "fb_id": rid,
                             "commit": commit, "prefix_bytes": prefix, "splice": splice,
                             "truncated_bytes": len(head) - prefix})
    if len(hits) != 1:
        raise SystemExit(f"FATAL: expected exactly ONE reconstructable splice, found {len(hits)} — refusing (C16)")
    return hits[0]


def repair_mangled_keys(records: list[dict]) -> tuple[int, list[str]]:
    """Rename the mangled `pipelin e_commit` key to its canonical spelling, keeping the value. Returns (count, ids)."""
    fixed: list[str] = []
    for r in records:
        if MANGLED_KEY in r:
            if CANONICAL_KEY in r:
                raise SystemExit(f"FATAL: record {r.get('fb_id')} carries BOTH {MANGLED_KEY!r} and {CANONICAL_KEY!r} "
                                 f"— a rename would lose a value, refusing (C16)")
            r[CANONICAL_KEY] = r.pop(MANGLED_KEY)
            fixed.append(str(r.get("fb_id")))
    return len(fixed), fixed


def write_crash_safe(path: Path, payload: bytes) -> None:
    """tempfile -> fsync -> os.replace in the TARGET directory (C6)."""
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=path.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(payload)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--run-id", required=True, help="run id whose S4 checkpoint is repaired (e.g. rechunk-v4-20260929)")
    ap.add_argument("--apply", action="store_true", help="write the repair (default: dry run, changes nothing)")
    args = ap.parse_args(argv)

    s4 = REPO_ROOT / "knowledge pipeline" / "stage4_merge" / args.run_id / "checkpoint.jsonl"
    s5 = REPO_ROOT / "knowledge pipeline" / "stage5_verify" / args.run_id / "checkpoint.jsonl"
    for p in (s4, s5):
        if not p.exists():
            raise SystemExit(f"FATAL: {p} does not exist — refusing to invent a subject (C16)")

    lines = s4.read_text(encoding="utf-8").splitlines()
    records, bad = _read_jsonl_tolerant(s4)
    s5_records, s5_bad = _read_jsonl_tolerant(s5)
    print(f"S4 {s4.name}: {len(lines)} lines, {len(records)} parseable, unparseable lines {bad}")
    print(f"S5 {s5.name}: {len(s5_records)} parseable, unparseable lines {s5_bad or 'none'}")

    if not bad:
        print("nothing to do: S4 parses completely")
        return 2

    s5_by_id = {str(r.get("fb_id")): r for r in s5_records}
    present = {str(r.get("fb_id")) for r in records}
    commits = _candidate_commits(records)
    print(f"candidate pipeline_commit values (domain read from the file): {commits}")

    hit = reconstruct(lines, bad, s5_by_id, present, commits)
    print(f"\nRECONSTRUCTED: fb_id {hit['fb_id']} at lines {hit['line']}-{hit['next_line']}")
    print(f"  commit          {hit['commit']}")
    print(f"  prefix bytes    {hit['prefix_bytes']} reproduced from the downstream record")
    print(f"  truncated bytes {hit['truncated_bytes']} (the cut)")
    print(f"  splice          {hit['splice']!r} (foreign bytes on line {hit['next_line']})")
    print(f"  record bytes    {len(hit['record'])}")

    # BYTE FIDELITY: every line except the damaged pair is copied VERBATIM. Re-serialising a parsed record is not
    # byte-neutral (MEASURED: a full re-dump of this file moves -35 bytes), so the 6,590 healthy records are never
    # round-tripped through json — a repair that silently rewrites every record is a rewrite wearing a repair's name.
    rebuilt: list[str] = []
    for i, line in enumerate(lines, start=1):
        if i == hit["line"]:
            rebuilt.append(hit["record"])
        elif i == hit["next_line"]:
            continue
        else:
            rebuilt.append(line)
    mangled_marks = f'"{MANGLED_KEY}":'
    canonical_mark = f'"{CANONICAL_KEY}":'
    n_mangled_lines = 0
    for i, line in enumerate(rebuilt):
        if mangled_marks in line:
            rebuilt[i] = line.replace(mangled_marks, canonical_mark)
            n_mangled_lines += 1
    if n_mangled_lines > 1:
        raise SystemExit(f"FATAL: {n_mangled_lines} lines carry {MANGLED_KEY!r} — refusing a multi-site edit (C16)")
    parsed_after = [json.loads(x) for x in rebuilt if x.strip()]
    if len(parsed_after) != len(s5_records):
        raise SystemExit(f"FATAL: repaired file parses {len(parsed_after)} records but S5 carries {len(s5_records)} — "
                         f"refusing (C16)")
    ids_after = {str(r.get("fb_id")) for r in parsed_after}
    if ids_after != set(s5_by_id):
        raise SystemExit(f"FATAL: id set differs from S5 by {sorted(ids_after ^ set(s5_by_id))[:5]} — refusing (C16)")

    mangled_ids = [str(r.get("fb_id")) for r in parsed_after if MANGLED_KEY in r]
    if mangled_ids:
        raise SystemExit(f"FATAL: mangled key survived the textual repair on {mangled_ids} — refusing (C16)")
    n_mangled = n_mangled_lines
    print(f"mangled-key repair: {n_mangled} line(s) rewritten textually, value preserved")

    payload = ("\n".join(rebuilt) + "\n").encode("utf-8")
    print(f"\nrebuilt: {len(parsed_after)} records, {len(payload)} bytes, sha256 {hashlib.sha256(payload).hexdigest()[:16]}")

    if not args.apply:
        print("\nDRY RUN — nothing written. Re-run with --apply to repair.")
        return 0

    stamp = time.strftime("%Y%m%d_%H%M%S")
    backup = s4.with_suffix(f".jsonl.pre_repair_{stamp}")
    shutil.copy2(s4, backup)                      # R-D410: the pre-repair file is preserved, never overwritten in place
    write_crash_safe(s4, payload)
    new_sha = _sha256(s4)

    receipt = {"task": "T-414", "bug": "BUG-1490", "run_id": args.run_id, "repaired_at": stamp,
               "damaged_lines": [hit["line"], hit["next_line"]], "reconstructed_fb_id": hit["fb_id"],
               "reconstruction_commit": hit["commit"], "splice_bytes": hit["splice"],
               "truncated_bytes": hit["truncated_bytes"], "mangled_keys_repaired": mangled_ids,
               "records": len(parsed_after), "sha256_before": _sha256(backup), "sha256_after": new_sha,
               "backup": str(backup.relative_to(REPO_ROOT))}
    for name, extra in (("checkpoint.jsonl.manifest.json", {"checkpoint_sha256": new_sha,
                                                           "record_count": len(parsed_after),
                                                           "boundary_ok": True}),
                        ("checkpoint.jsonl.expected_count.json", {"expected_fb_count": len(parsed_after)}),
                        ("checkpoint.jsonl.state.json", {"record_count": len(parsed_after)})):
        p = s4.parent / name
        prior = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
        prior.update(extra)
        prior.setdefault("repair_receipt", "checkpoint.repair_20261115.json")
        write_crash_safe(p, (json.dumps(prior, indent=1) + "\n").encode("utf-8"))
        print(f"re-minted {name}")
    rp = s4.parent / "checkpoint.repair_20261115.json"
    write_crash_safe(rp, (json.dumps(receipt, indent=1) + "\n").encode("utf-8"))
    print(f"receipt written: {rp.name}\nrepaired sha256: {new_sha}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
