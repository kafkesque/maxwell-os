#!/usr/bin/env python3
"""scripts/plan_merge.py — what would a re-run DO to the store's edition? READ-ONLY.

WHY THIS EXISTS (BUG-1622, D-3604). The next act that matters is ingesting new knowledge, and the store cannot absorb
a re-run the way a reader assumes: `fb_id` is `sha256(name|definition)` and the primary key is GLOBAL, so a claim that
survives a re-cut lands on the SAME row and `INSERT OR REPLACE` carries the new record over the old one without asking
whether it is stronger. This script answers the question BEFORE the write: for every claim a candidate run produces,
which of the five declared classes is it, and what does the declared policy do with that class.

WHAT IT DOES NOT DO: it writes nothing, it opens the store `mode=ro`, and it does not enforce anything. Enforcement is
the S6 path's job and is a separate act - `stage6_commit.py` sits 144 bytes under the 100,000-character rail cap, so
the policy cannot be added there in place (BUG-1622 records that cap as a blocker on the ingestion path).

USAGE
    python3 scripts/plan_merge.py                    # classify the CURRENT S5 checkpoint against the live store
    python3 scripts/plan_merge.py --s5 path/to.jsonl # classify a candidate run's checkpoint
    python3 scripts/plan_merge.py --json             # machine-readable

EXIT: 0 when the census ran, 1 when it could not (an unreadable checkpoint falsifies nothing - C16).
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import yaml  # noqa: E402

from pipeline import edition_merge as em  # noqa: E402
from pipeline.serving_gate import load_label_config  # noqa: E402

CONFIG = ROOT / "config" / "serving_gate.yaml"


def _rail() -> dict[str, Any]:
    """The declared rail block - db and table, never guessed (C12)."""
    with CONFIG.open(encoding="utf-8") as f:
        rail = (yaml.safe_load(f) or {}).get("rail")
    if not isinstance(rail, dict) or not rail.get("db") or not rail.get("table"):
        raise SystemExit("FAIL plan-merge: config/serving_gate.yaml#rail must declare db and table")
    return rail


def _policy() -> dict[str, str]:
    """The declared action per class. Fail-closed: every emitted class must have a declared action."""
    with CONFIG.open(encoding="utf-8") as f:
        block = (yaml.safe_load(f) or {}).get("edition_merge")
    if not isinstance(block, dict):
        raise SystemExit("FAIL plan-merge: config/serving_gate.yaml has no 'edition_merge' block")
    missing = [cls for cls in em.CLASSES if not block.get(cls)]
    if missing:
        raise SystemExit("FAIL plan-merge: edition_merge declares no action for " + ", ".join(missing))
    return {str(k): str(v) for k, v in block.items()}


def _checkpoint_rows(path: Path) -> list[dict[str, Any]]:
    """The candidate claims. A checkpoint line that is not an object is a FAULT, never a silent skip."""
    rows: list[dict[str, Any]] = []
    with path.open(encoding="utf-8") as f:
        for n, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError as exc:
                raise SystemExit(f"FAIL plan-merge: {path}:{n} is not JSON ({exc}) - refusing to classify a partial "
                                 f"population, because a shrunken census reads as growth") from exc
            if not isinstance(obj, dict):
                raise SystemExit(f"FAIL plan-merge: {path}:{n} is not an object")
            rows.append(obj)
    return rows


def census(s5_path: Path, db_path: Path, table: str) -> dict[str, Any]:
    """Classify every candidate claim against the store. Pure measurement; no writes."""
    incoming = _checkpoint_rows(s5_path)
    ids = [str(r.get("fb_id") or "") for r in incoming]
    missing_id = sum(1 for i in ids if not i)
    if missing_id:
        raise SystemExit(f"FAIL plan-merge: {missing_id} candidate row(s) carry no fb_id - an unkeyed claim cannot be "
                         f"classified as new, unchanged or weaker, so it would be silently inserted")
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    try:
        stored = em.read_stored(conn, ids, table)
    finally:
        conn.close()
    lab_cfg = load_label_config()
    pairs = [(em.classify(row, stored.get(str(row["fb_id"])), lab_cfg)[0],
              em.classify(row, stored.get(str(row["fb_id"])), lab_cfg)[1]) for row in incoming]
    counts = em.tally(pairs)
    details: dict[str, list[str]] = {cls: [] for cls in em.CLASSES}
    for row, (cls, detail) in zip(incoming, pairs, strict=True):
        if detail and len(details[cls]) < 5:
            details[cls].append(f"{row['fb_id'][:12]}: {detail}")
    return {"checkpoint": str(s5_path), "candidate_rows": len(incoming), "stored_matches": len(stored),
            "counts": counts, "details": details}


def selftest() -> int:
    """Known-answer controls for all five classes, in BOTH directions, plus the two ordering controls.

    A classifier that only ever sees the easy case is a comment with a tick beside it: the pair that matters is
    WEAKENED vs PROVENANCE_CHANGED, because the write is allowed in one and forbidden in the other.
    """
    lab = load_label_config()
    base = {"epistemic_status": "source-supported", "isor": json.dumps({"rating": "medium"}),
            "source_ids": json.dumps(["a", "b"]), "source_books": json.dumps(["A.md", "B.md"]),
            "domains": json.dumps(["d1"]),
            "verification_results": json.dumps([{"check_name": "factual", "passed": True}])}

    def variant(**kw: Any) -> dict[str, Any]:
        out = dict(base)
        out.update(kw)
        return out

    controls = [
        ("a claim the store does not hold is NEW", variant(), None, em.NEW),
        ("the same claim with the same record is UNCHANGED", variant(), variant(), em.UNCHANGED),
        ("a stronger label is STRENGTHENED",
         variant(epistemic_status="corroborated"), variant(), em.STRENGTHENED),
        ("a weaker label is WEAKENED", variant(), variant(epistemic_status="corroborated"), em.WEAKENED),
        ("same strength, moved witness is PROVENANCE_CHANGED",
         variant(source_ids=json.dumps(["a", "b", "c"])), variant(), em.PROVENANCE_CHANGED),
        ("weaker AND moved witness is WEAKENED - the direction question is asked FIRST",
         variant(epistemic_status="speculative", source_ids=json.dumps(["a", "b", "c"])), variant(), em.WEAKENED),
        ("losing the factual check is WEAKENED even with the same label",
         variant(verification_results=json.dumps([{"check_name": "factual", "passed": False}])), variant(), em.WEAKENED),
        ("an UNDECLARED rating ranks last and can never be promoted into the store",
         variant(isor=json.dumps({"rating": "nonsense"})), variant(), em.WEAKENED),
        ("a moved witness with an identical record in another ORDER is still UNCHANGED (order is not evidence)",
         variant(source_ids=json.dumps(["b", "a"])), variant(), em.UNCHANGED),
    ]
    failures = 0
    for name, incoming, stored, want in controls:
        got, detail = em.classify(incoming, stored, lab)
        if got != want:
            failures += 1
            print(f"FAIL plan-merge --selftest: {name} -> {got} ({detail}); expected {want}")
        else:
            print(f"  control ok: {got:19s} {name}")
    total = len(controls)
    if failures:
        print(f"FAIL plan-merge --selftest: {failures} of {total} known-answer control(s) did not fire")
        return 1
    print(f"ok plan-merge --selftest: {total}/{total} known-answer control(s) fire")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Classify what a re-run would do to the store's edition (READ-ONLY).")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--s5", default="", help="candidate S5 checkpoint (default: the declared STAGE5_CHECKPOINT)")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    if args.selftest:
        return selftest()

    rail = _rail()
    policy = _policy()
    if args.s5:
        s5 = Path(args.s5)
    else:
        from pipeline.pipeline_paths import STAGE5_CHECKPOINT
        s5 = Path(STAGE5_CHECKPOINT)
    if not s5.exists():
        print(f"FAIL plan-merge: no S5 checkpoint at {s5} - there is nothing to classify", file=sys.stderr)
        return 1
    db = ROOT / str(rail["db"])
    if not db.exists():
        print(f"FAIL plan-merge: declared db {rail['db']} does not exist", file=sys.stderr)
        return 1

    result = census(s5, db, str(rail["table"]))
    if args.json:
        print(json.dumps({**result, "policy": policy}, indent=1, sort_keys=True))
        return 0

    counts = result["counts"]
    print(f"merge census over {result['candidate_rows']} candidate claim(s) against {result['stored_matches']} "
          f"stored row(s) (READ-ONLY, nothing written)")
    for cls in em.CLASSES:
        action = policy.get(cls, "UNDECLARED")
        print(f"  {cls:19s} {counts.get(cls, 0):>6}   -> {action}")
        for line in result["details"].get(cls, [])[:3]:
            print(f"      {line}")
    held = counts.get(em.WEAKENED, 0)
    if held:
        print(f"  NOTE {held} claim(s) would be HELD, not written: a re-run may not replace a stronger stored record "
              f"with a weaker one (owner word 2026-11-19). Nothing here enforces that yet - see BUG-1622.")
    print("  (this census ENFORCES nothing: the S6 write path still replaces unconditionally, BUG-1622)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
