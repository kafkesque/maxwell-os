#!/usr/bin/env python3
"""purge_s4_orphans.py — ROUTE OUT the S4 records whose S2 source a repair WITHDREW (T-423 / BUG-1493).

THE DEFECT THIS CLOSES. MEASURED 2026-11-15, derived from the artifacts and never from a list a human
wrote (D-3509): S2 holds 8,207 distinct `fb_id`, S4 holds 6,591, and the set `S4 - S2` is 10 ids that is
SET-EQUAL to the `rows_dropped` list of the T-409 repair receipt. Ten S4 records therefore rest on
evidence the gate refused, every one of them stamped `classification_status: CLEAN`, and no instrument
could see it — the pre-S5 audit (`scripts/audit_s4_final.py`) checks each record's FIELDS and never asks
whether its SOURCE still exists. Promoting `S4 -> S5 -> S6` as things stand publishes ten principles
whose evidence was withdrawn.

WHAT THIS ACT IS, AND WHAT IT IS NOT. It is NOT a delete (R-D410, D-2630). Each orphan is MOVED,
verbatim, into a route sidecar beside the checkpoint (`withdrawn_upstream_source.jsonl`) with three
added fields — the reason, the authority and the date — so the id stays COUNTABLE forever and a later
reader can tell "withdrawn by T-409" from "lost". The pre-image checkpoint is copied first
(`checkpoint.jsonl.pre_withdraw_<stamp>`, the T-409 convention) and the rewritten checkpoint goes
through `pipeline.io_guard.safe_write_jsonl`, which verifies BOTH the byte count and the record count on
disk before it replaces anything (so the caller does not repeat a contract its callee keeps).

WHY THE ROUTE MATTERS MORE THAN THE PURGE. `audit_s4_final.py`'s conservation check requires every id
present downstream and absent upstream to be NAMED in a route artifact. This sidecar IS that route, so
after this act the reverse direction of conservation is GREEN for the right reason (the 10 are
accounted for), not because the rail stopped looking.

WHAT IT REFUSES. (1) An orphan whose id is NOT named in the authority receipt: an unexplained orphan is
a DIFFERENT bug (a write-time loss, not a withdrawal) and routing it out under this authority would
launder it — the refusal names the unexplained ids. (2) An authority receipt that carries no dropped-id
list. (3) `--apply` with no `--authority`. (4) A sidecar entry that would duplicate an id already
withdrawn. (5) A post-write checkpoint whose record count or id set is not exactly the predicted one, or
which still contains a routed id, or which contains an id that is absent upstream. (6) Any write at all
without `--apply` — the DEFAULT is a dry run that prints the exact plan and touches nothing.

Usage:
    python3 scripts/purge_s4_orphans.py                       # dry run, prints the plan
    python3 scripts/purge_s4_orphans.py --apply \
        --authority "knowledge pipeline/stage2_extract/<run>/checkpoint.repair_T409_<stamp>.json" \
        --reason "S2 source withdrawn by T-409 (spliced/corrupt source rows); D-3465 makes re-derivation a no-op"

Exit codes:
    0  routed (or already routed)        1  FATAL (a declared invariant failed)        2  nothing to do
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
import time
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from pipeline.io_guard import load_jsonl, safe_write, safe_write_jsonl  # noqa: E402
from pipeline.pipeline_paths import STAGE4_CHECKPOINT, s2_checkpoint_for  # noqa: E402

#: The route sidecar this act maintains, beside the checkpoint. Its NAME is the contract the
#: conservation check reads; it is not a census of anything.
SIDECAR_NAME = "withdrawn_upstream_source.jsonl"
SCHEMA_VERSION = 1
SCRIPT_NAME = "scripts/purge_s4_orphans.py"

#: Field names this script adds to a routed record. A routed record keeps every original field.
ROUTE_FIELDS = ("withdrawn_reason", "withdrawn_authority", "withdrawn_date", "withdrawn_by")

#: Key names an authority receipt may use for its dropped-id list, in lookup order. This is a LOOKUP
#: ORDER, not a claim that the list is complete: a receipt carrying none of them is refused rather than
#: guessed at (C16).
AUTHORITY_KEYS = ("rows_dropped", "dropped_fb_ids", "dropped", "ids")


def _rows(path: Path) -> list[dict]:
    """Load a JSONL artifact fail-closed (a malformed line is an error, not a skipped row)."""
    return load_jsonl(path, context=f"purge_s4_orphans: {path.name}")


def _ids(rows: list[dict]) -> set[str]:
    """The identity a record carries: `fb_id`, falling back to `principle_id` (S2's older key)."""
    out: set[str] = set()
    for r in rows:
        v = r.get("fb_id") or r.get("principle_id")
        if isinstance(v, str) and v:
            out.add(v)
    return out


def _sha256(path: Path) -> str:
    """Full-file digest, used to prove the pre-image copy and to record both states."""
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _upstream_of(ckpt: Path, explicit: Path | None) -> Path:
    """The S2 checkpoint of the SAME run: `<knowledge>/stage2_extract/<run>/checkpoint.jsonl`.

    The derivation lives in ONE home, `pipeline.pipeline_paths.s2_checkpoint_for`, because the gate that
    REQUIRES a route and the act that WRITES one must mean the same upstream or they are measuring two
    populations while both reporting green. An explicit `--upstream` wins, and must exist.
    """
    if explicit is not None:
        if not explicit.exists():
            raise SystemExit(f"FAIL-CLOSED (C16): --upstream does not exist: {explicit}")
        return explicit
    return s2_checkpoint_for(ckpt)


def _authority_ids(path: Path) -> tuple[set[str], dict]:
    """Read the dropped-id list out of a repair receipt, refusing a receipt that carries none."""
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:  # C16: log AND raise
        raise SystemExit(f"FAIL-CLOSED (C16): authority receipt unreadable ({exc}): {path}") from exc
    if not isinstance(payload, dict):
        raise SystemExit(f"FAIL-CLOSED (C16): authority receipt is not a JSON object: {path}")
    for key in AUTHORITY_KEYS:
        value = payload.get(key)
        if isinstance(value, list) and value:
            return {str(x) for x in value}, payload
    raise SystemExit(
        f"FAIL-CLOSED (C16): authority receipt names NO dropped-id list "
        f"(looked for {list(AUTHORITY_KEYS)}): {path} — an authority that cannot enumerate what it "
        "withdrew cannot license a route"
    )


def _print_populations(label: str, s2: set[str], s4: set[str]) -> None:
    """State the population BEFORE the number (D-3509)."""
    print(f"   {label}")
    print(f"     upstream (S2 distinct fb_id) : {len(s2):6d}")
    print(f"     downstream (S4 distinct)     : {len(s4):6d}")
    print(f"     S2 - S4 (absent downstream)  : {len(s2 - s4):6d}")
    print(f"     S4 - S2 (absent upstream)    : {len(s4 - s2):6d}   <-- the population this act routes")


def _remint_assertions(ckpt: Path, receipt_name: str, routed_n: int, count_before: int,
                       after_sha: str) -> None:
    """Re-mint the THREE sidecars that assert the checkpoint's count and digest (T-414's precedent).

    WHY THIS IS NOT OPTIONAL. `checkpoint.jsonl.manifest.json` is compared byte-for-byte against the
    file by `pipeline/runner.py`, `checkpoint.jsonl.expected_count.json` is the number `pre_s6_gate.py`
    checks S5 against (`n + declared != expected`), and `checkpoint.jsonl.state.json` is the S4 resume
    count. A route that left any of the three stating 6,591 would make every downstream gate correct
    and the pipeline stuck — the exact cascade this repair exists to avoid, pointed the other way.

    THE DELTA IS RECORDED, NOT ERASED. `count_before_withdrawal` and `withdrawn_n` keep
    6,581 + 10 = 6,591 reconstructible from the sidecar alone, so a future reader can tell a receipted
    withdrawal from a truncation (which is what these sidecars were built to catch). Every prior key is
    PRESERVED - the merge never drops `s2_input_fingerprint`, `stage_code_fingerprint` or a prior
    `repair_receipt`, because a receipt that forgets the act before it is the BUG-405 shape.
    """
    new_count = count_before - routed_n
    updates: list[tuple[str, dict[str, Any]]] = [
        ("checkpoint.jsonl.manifest.json",
         {"checkpoint_sha256": after_sha, "record_count": new_count, "boundary_ok": True}),
        ("checkpoint.jsonl.expected_count.json", {"expected_fb_count": new_count}),
        ("checkpoint.jsonl.state.json", {"record_count": new_count}),
    ]
    for name, extra in updates:
        path = ckpt.parent / name
        prior: dict[str, Any] = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        prior.update(extra)
        prior["withdraw_receipt"] = receipt_name
        prior["count_before_withdrawal"] = count_before
        prior["withdrawn_n"] = routed_n
        safe_write(path, (json.dumps(prior, indent=1) + "\n").encode("utf-8"))
        print(f"   re-minted  : {name} (record_count {new_count}, was {count_before}, -{routed_n})")


def main() -> int:
    ap = argparse.ArgumentParser(description="route out S4 records whose S2 source was withdrawn (T-423)")
    ap.add_argument("--checkpoint", type=Path, default=STAGE4_CHECKPOINT)
    ap.add_argument("--upstream", type=Path, default=None,
                    help="S2 checkpoint of the same run (default: derived from the checkpoint's own path)")
    ap.add_argument("--authority", type=Path, default=None,
                    help="the repair receipt that WITHDREW the upstream ids (required with --apply)")
    ap.add_argument("--reason", type=str, default="",
                    help="why the upstream ids are gone; recorded verbatim on every routed record")
    ap.add_argument("--apply", action="store_true", help="perform the route (default: dry run)")
    args = ap.parse_args()

    ckpt: Path = args.checkpoint
    if not ckpt.exists():
        print(f"❌ checkpoint not found: {ckpt}", file=sys.stderr)
        return 1
    upstream = _upstream_of(ckpt, args.upstream)
    if not upstream.exists():
        print(f"❌ upstream (S2) checkpoint not found: {upstream}", file=sys.stderr)
        return 1

    s4_rows = _rows(ckpt)
    s2_ids = _ids(_rows(upstream))
    s4_ids = _ids(s4_rows)
    orphans = s4_ids - s2_ids

    print("=" * 78)
    print("🧹 T-423 / BUG-1493 — ROUTE OUT S4 RECORDS WHOSE S2 SOURCE WAS WITHDRAWN")
    print(f"   checkpoint : {ckpt}")
    print(f"   upstream   : {upstream}")
    _print_populations("POPULATION (derived from the artifacts, not from a written list)", s2_ids, s4_ids)

    sidecar = ckpt.parent / SIDECAR_NAME
    already: set[str] = set()
    if sidecar.exists():
        already = _ids(_rows(sidecar))
        print(f"   sidecar    : {sidecar.name} carries {len(already)} already-routed id(s)")

    if not orphans:
        print("   ✅ every S4 id is present upstream — nothing to route")
        return 2 if not already else 0

    # ── authority: every orphan must be EXPLAINED by the receipt that withdrew it ──
    if args.authority is None:
        print(f"   ⚠️  {len(orphans)} orphan(s) and no --authority. An orphan with no named authority is a "
              "write-time LOSS, not a withdrawal.", file=sys.stderr)
        for i in sorted(orphans):
            print(f"        orphan: {i}")
        if args.apply:
            print("❌ FAIL-CLOSED: --apply requires --authority (refusing to launder an unexplained loss)",
                  file=sys.stderr)
            return 1
        print("   (dry run only: nothing written)")
        return 0

    auth_ids, auth_payload = _authority_ids(args.authority)
    unexplained = orphans - auth_ids
    if unexplained:
        print(f"❌ FAIL-CLOSED: {len(unexplained)} orphan(s) are NOT named in the authority receipt "
              f"{args.authority.name} — these are not withdrawals and must be diagnosed, not routed:",
              file=sys.stderr)
        for i in sorted(unexplained):
            print(f"        unexplained: {i}", file=sys.stderr)
        return 1

    to_route = orphans - already
    print(f"   authority  : {args.authority.name} names {len(auth_ids)} withdrawn id(s); "
          f"it explains all {len(orphans)} orphan(s)")
    print(f"   plan       : move {len(to_route)} record(s) -> {SIDECAR_NAME} "
          f"({len(already)} already there), rewrite checkpoint with {len(s4_rows) - len(to_route)} record(s)")

    if not args.apply:
        for r in s4_rows:
            rid = r.get("fb_id") or r.get("principle_id")
            if rid in to_route:
                print(f"        would route: {rid}  {str(r.get('name'))[:60]!r}  "
                      f"classification_status={r.get('classification_status')!r}")
        print("   (dry run: nothing written — re-run with --apply and --authority)")
        return 0

    if not args.reason.strip():
        print("❌ FAIL-CLOSED: --apply requires --reason — a route with no stated cause is a silent delete "
              "wearing a filename", file=sys.stderr)
        return 1

    stamp = time.strftime("%Y%m%d_%H%M%S")
    pre_image = ckpt.parent / f"checkpoint.jsonl.pre_withdraw_{stamp}"
    before_sha = _sha256(ckpt)
    shutil.copy2(ckpt, pre_image)
    if _sha256(pre_image) != before_sha:
        print(f"❌ FAIL-CLOSED (C16): pre-image copy {pre_image} does not reproduce the checkpoint digest",
              file=sys.stderr)
        return 1
    print(f"   pre-image  : {pre_image.name} (sha256 {before_sha[:16]})")

    # ── the route sidecar: originals verbatim + three added fields, no duplicates ──
    routed_rows: list[dict] = []
    for r in s4_rows:
        rid = r.get("fb_id") or r.get("principle_id")
        if rid not in to_route:
            continue
        row = dict(r)
        row.update({
            "withdrawn_reason": args.reason.strip(),
            "withdrawn_authority": str(args.authority),
            "withdrawn_date": time.strftime("%Y-%m-%d"),
            "withdrawn_by": SCRIPT_NAME,
        })
        routed_rows.append(row)
    kept_rows = [r for r in s4_rows if (r.get("fb_id") or r.get("principle_id")) not in to_route]

    existing_rows = _rows(sidecar) if sidecar.exists() else []
    dup = _ids(existing_rows) & _ids(routed_rows)
    if dup:
        print(f"❌ FAIL-CLOSED: {len(dup)} id(s) already routed — refusing to duplicate: {sorted(dup)[:5]}",
              file=sys.stderr)
        return 1

    if routed_rows:
        safe_write_jsonl(sidecar, existing_rows + routed_rows, shrink_guard=False)
    safe_write_jsonl(ckpt, kept_rows)

    # ── prove the post-image: count, id set, and BOTH conservation directions ──
    after_rows = _rows(ckpt)
    after_ids = _ids(after_rows)
    invariant_faults: list[str] = []
    if len(after_rows) != len(s4_rows) - len(routed_rows):
        invariant_faults.append(
            f"record count {len(after_rows)} != predicted {len(s4_rows) - len(routed_rows)}")
    leftover = after_ids & to_route
    if leftover:
        invariant_faults.append(f"{len(leftover)} routed id(s) still in the checkpoint")
    absent = after_ids - s2_ids
    if absent:
        invariant_faults.append(f"{len(absent)} id(s) remain absent upstream: {sorted(absent)[:5]}")
    routed_back = _ids(_rows(sidecar)) if sidecar.exists() else set()
    if not to_route <= routed_back:
        invariant_faults.append(f"{(to_route - routed_back)} routed id(s) are NOT in the sidecar")

    receipt = {
        "schema_version": SCHEMA_VERSION,
        "task": "T-423",
        "bug": ["BUG-1493"],
        "script": SCRIPT_NAME,
        "date": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "checkpoint": str(ckpt),
        "upstream": str(upstream),
        "pre_image": str(pre_image),
        "authority": str(args.authority),
        "authority_sha256": _sha256(args.authority),
        "authority_dropped_n": auth_payload.get("rows_dropped_n"),
        "reason": args.reason.strip(),
        "populations": {
            "s2_distinct": len(s2_ids),
            "s4_distinct_before": len(s4_ids),
            "s4_distinct_after": len(after_ids),
            "s4_minus_s2_before": len(orphans),
            "s4_minus_s2_after": len(after_ids - s2_ids),
            "s2_minus_s4": len(s2_ids - after_ids),
        },
        "routed_n": len(routed_rows),
        "routed_fb_ids": sorted(_ids(routed_rows)),
        "sha256_before": before_sha,
        "sha256_after": _sha256(ckpt),
        "invariant_faults": invariant_faults,
    }
    receipt_path = ckpt.parent / f"checkpoint.withdraw_{stamp}.json"
    safe_write(receipt_path, (json.dumps(receipt, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))

    # The three assertion sidecars are re-minted ONLY on a clean post-image (see _remint_assertions).
    if not invariant_faults:
        _remint_assertions(ckpt, receipt_path.name, len(routed_rows), len(s4_rows),
                           receipt["sha256_after"])

    print(f"   routed     : {len(routed_rows)} record(s) -> {sidecar.name}")
    print(f"   checkpoint : {len(after_rows)} record(s), sha256 {receipt['sha256_after'][:16]}")
    print(f"   receipt    : {receipt_path.name}")
    print(f"   after      : S4 - S2 = {len(after_ids - s2_ids)}, S2 - S4 = {len(s2_ids - after_ids)}")
    if invariant_faults:
        for f in invariant_faults:
            print(f"❌ INVARIANT FAILED: {f}", file=sys.stderr)
        print(f"   the pre-image is intact: {pre_image.name}", file=sys.stderr)
        return 1
    print("=" * 78)
    print("✅ routed and proved — the reverse direction of conservation is now GREEN by ROUTE, not by silence")
    return 0


if __name__ == "__main__":
    sys.exit(main())
