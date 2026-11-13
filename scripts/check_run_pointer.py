#!/usr/bin/env python3
"""scripts/check_run_pointer.py — the run-identity pointers get a READER (BUG-1445/BUG-1447/D-3464).

THE HOLE THIS CLOSES, MEASURED. `config/pipeline_config.yaml#run.default_id` names the run every stage and
every tool uses when `MAXWELL_RUN_ID` is not set. Nothing in the repository compared it to the corpus. On
2026-11-13 it named `rechunk-v4-20260929` (295,079 segments, 12,514 S1.5 clusters, its S2 checkpoint last
written 2026-10-02) while the generation was `corpus-pass-20261112` (442,840 segments, 17,905 targets) — so the
documented S2 command would have spent ~100 h resuming an October checkpoint and reported success.

TWO INVARIANTS, BECAUSE THE POINTERS ASK DIFFERENT QUESTIONS.
  (S) STAGE   — `run.default_id` == the newest COMPLETE S1.5 run (a run dir holding a checkpoint.jsonl: S1.5
                writes it once, after clustering, so its presence means the run finished clustering). This is a
                fact about the CORPUS, and it must be true the moment a corpus pass ends.
  (V) SERVING — `store_bridge.canonical_run` == the newest run that actually has ROWS in the fbs table, AND
                that run is not declared in `superseded_runs`. This is a fact about the DATA, not the corpus,
                and the two diverge between the end of S1.5 and the end of S6: MEASURED 2026-11-13,
                `knowledge pipeline/maxwell.db` held 7,649 FBs for `rechunk-v4-20260929` and ZERO for
                `corpus-pass-20261112`. Flipping the door at that moment would answer "no answer" to every
                query while declaring the only populated run unserved — a self-inflicted outage wearing the
                word correctness.

WHY (V) IS A RAIL AND NOT A JUDGEMENT CALL. It makes the flip SELF-ENFORCING: the day S6 commits the new
corpus, the newest populated run changes, (V) goes red, and the only way green is the canonical_run flip plus
the `superseded_runs` entry — together, as one act (D-2937: superseded runs must not be served, so declaring
the OLD run superseded while it is still the canonical serving run would be a direct contradiction).

WHAT "NEWEST COMPLETE" EXCLUDES, BY NAME. probe*/e2e/t11/diagnostic/canary/idem*/doortest/retention/final_diag/
corpus-eq/corpus-test/bug198/domain_/ab_/smoke — experiments must never be able to make a pointer look correct.

Exit: 0 both invariants hold | 1 any invariant broken (naming which) | 2 a pointer file cannot be read.

    python3 scripts/check_run_pointer.py            # human-readable verdict
    python3 scripts/check_run_pointer.py --json     # the same, as a receipt
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

CONFIG = ROOT / "config" / "pipeline_config.yaml"
ANCHOR = ROOT / "config" / "anchor_family.yaml"

# Not generations: experiments whose checkpoint must never be allowed to define "newest".
EXPERIMENT_PREFIXES: tuple[str, ...] = (
    "probe", "e2e", "t11", "diagnostic", "canary", "idem_", "doortest", "retention", "final_diag",
    "corpus-eq", "corpus-test", "bug198", "domain_", "ab_", "smoke",
)


def _load_yaml(path: Path) -> dict:
    import yaml  # noqa: PLC0415

    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def _s15_dir(cfg: dict) -> Path:
    raw = (cfg.get("paths") or {}).get("s1_5_embed_cluster") or "knowledge pipeline/stage1_5_embed_cluster"
    p = Path(raw)
    return p if p.is_absolute() else ROOT / p


def candidates(base: Path) -> list[dict]:
    """Every non-experiment run directory holding a checkpoint.jsonl, with its cluster count and mtime."""
    out: list[dict] = []
    if not base.is_dir():
        return out
    for d in sorted(base.iterdir()):
        if not d.is_dir() or d.name.startswith("."):
            continue
        if any(d.name.startswith(pfx) for pfx in EXPERIMENT_PREFIXES):
            continue
        ck = d / "checkpoint.jsonl"
        if not ck.is_file() or ck.stat().st_size == 0:
            continue
        n = 0
        try:
            with open(ck, encoding="utf-8") as f:
                for line in f:
                    if line.strip():
                        n += 1
        except OSError:
            continue
        out.append({"run_id": d.name, "clusters": n, "mtime": ck.stat().st_mtime,
                    "checkpoint": str(ck)})
    return out


def served_rows(db: Path) -> tuple[dict[str, int] | None, str]:
    """FBs per pipeline_run_id, READ-ONLY. Returns (None, reason) when the store cannot be read."""
    if not db.exists():
        return None, f"no store at {db}"
    try:
        conn = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
        try:
            rows = dict(conn.execute(
                "select pipeline_run_id, count(*) from fbs group by 1").fetchall())
        finally:
            conn.close()
        return {str(k or ""): int(v) for k, v in rows.items()}, ""
    except Exception as e:  # noqa: BLE001 - the report needs the reason, not a traceback
        return None, f"{type(e).__name__}: {e}"


def verdict() -> tuple[int, dict]:
    """Resolve both invariants. Pure reading: writes nothing, opens the store read-only."""
    try:
        cfg = _load_yaml(CONFIG)
        anchor = _load_yaml(ANCHOR)
    except Exception as e:  # noqa: BLE001
        return 2, {"error": f"{type(e).__name__}: {e}"}

    stage_pointer = str((cfg.get("run") or {}).get("default_id") or "")
    serving_pointer = str(((anchor.get("store_bridge") or {}).get("canonical_run")) or "")
    superseded = [str(x) for x in ((cfg.get("run") or {}).get("superseded_runs") or [])]

    cands = candidates(_s15_dir(cfg))
    newest = max(cands, key=lambda c: c["mtime"]) if cands else None

    from pipeline.pipeline_paths import DB_PATH  # one home for the store path (C12)

    counts, db_reason = served_rows(DB_PATH)
    populated = sorted(({"run_id": k, "fbs": v} for k, v in (counts or {}).items() if v > 0),
                       key=lambda r: -r["fbs"])

    result: dict = {
        "run_default_id": stage_pointer,
        "store_bridge_canonical_run": serving_pointer,
        "superseded_runs": superseded,
        "newest_complete_s15": newest,
        "served_fbs_by_run": populated or None,
        "store": {"path": str(DB_PATH), "readable": counts is not None, "reason": db_reason},
        "candidates": [{k: c[k] for k in ("run_id", "clusters")} for c in cands],
        "problems": [],
    }
    if newest is None:
        result["problems"].append("(S) no non-experiment S1.5 run with a checkpoint was found - the repository "
                                  "cannot say which corpus is current")
    elif stage_pointer != newest["run_id"]:
        result["problems"].append(
            f"(S) run.default_id={stage_pointer!r} is NOT the newest complete run {newest['run_id']!r}: every "
            f"stage or tool run without MAXWELL_RUN_ID acts on the SUPERSEDED corpus")

    if counts is None:
        result["problems"].append(f"(V) serving invariant NOT CHECKED - {db_reason} (declared, never silent)")
    else:
        if not populated:
            result["problems"].append("(V) the store holds no FB rows at all - there is nothing to serve and "
                                      "the canonical pointer names a corpus with no data")
        else:
            newest_served = populated[0]["run_id"]
            if serving_pointer != newest_served:
                result["problems"].append(
                    f"(V) store_bridge.canonical_run={serving_pointer!r} is NOT the newest populated run "
                    f"{newest_served!r} ({populated[0]['fbs']} FBs): the door serves a corpus the stages no "
                    f"longer write")
            if serving_pointer in superseded:
                result["problems"].append(
                    f"(V) store_bridge.canonical_run={serving_pointer!r} is ALSO declared superseded "
                    f"(D-2937: a superseded run must not be served)")
    return (0 if not result["problems"] else 1), result


def main() -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--json", action="store_true", help="print the verdict as JSON")
    args = ap.parse_args()

    rc, result = verdict()
    if args.json:
        print(json.dumps(result, indent=2))
        return rc

    if "error" in result:
        print(f"❌ check-run-pointer: {result['error']}", file=sys.stderr)
        return rc
    newest = result["newest_complete_s15"]
    print(f"(S) run.default_id              = {result['run_default_id'] or '<absent>'}")
    print(f"(V) store_bridge.canonical_run  = {result['store_bridge_canonical_run'] or '<absent>'}")
    print(f"    newest complete S1.5 run    = "
          f"{newest['run_id'] + ' (' + str(newest['clusters']) + ' clusters)' if newest else '<none>'}")
    served = result["served_fbs_by_run"]
    print("    store                       = " + (", ".join(f"{r['run_id']}: {r['fbs']:,} FBs" for r in served)
                                                    if served else "no rows"))
    if rc == 0:
        print("✅ check-run-pointer: the stage pointer names the newest corpus and the door serves the "
              "newest populated run")
        return 0
    for p in result["problems"]:
        print(f"⚠️  {p}")
    print("check-run-pointer: DIVERGENT (BUG-1445/BUG-1447/D-3464)")
    return 1


if __name__ == "__main__":
    sys.exit(main())
