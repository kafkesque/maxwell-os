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
  (V) SERVING — two facts about the DOOR, checked separately because they fail separately:
      (V1) `store_bridge.canonical_run` names a run that HAS rows: the door must never serve nothing. This is
           the part that must not fire between the end of S1.5 and the end of S6.
      (V2) it does not LAG: if the (S)-newest run has rows, the door must name it — and if it does not, the
           lag must be DECLARED and dated (`store_bridge.serving_lag`), never inferred from a row count.
      (V3) it is not also declared `superseded` (D-2937: a superseded run must not be served).
           MEASURED 2026-11-13: the store held 7,649 FBs for `rechunk-v4-20260929` and ZERO for
           `corpus-pass-20261112` — that state must be GREEN under (V1), and it is.

WHY (V2) WAS WRONG UNTIL 2026-11-22, AND THE FALSE GREEN THAT PROVED IT. The rule asserted
`canonical_run == the newest run that has ROWS` in prose, but the CODE picked `populated[0]` from a list sorted
by **row count descending** — i.e. it enforced "the door serves the LARGEST populated run". Those two rules
agree only while the old corpus is bigger, so on 2026-11-22, with `corpus-pass-20261112` complete through S6
(3,401 rows) and the door still on `rechunk-v4-20260929` (7,649 rows), the rail printed
`✅ the door serves the newest populated run` while the door served a run the stages had stopped writing. A
green whose summary names a quantity the code never reduced is worse than no rail: it certifies the state it
was written to catch. "Newest" now comes from ONE home — the same S1.5 checkpoint mtime that (S) uses — so the
two invariants cannot drift into two notions of recency.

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

    lag = ((anchor.get("store_bridge") or {}).get("serving_lag")) or {}
    if counts is not None:
        result["problems"].extend(
            serving_faults(serving_pointer, superseded, (newest or {}).get("run_id"),
                           {r["run_id"]: r["fbs"] for r in populated}, lag)
        )
        result["serving_lag"] = lag or None
    else:
        result["problems"].append(f"(V) serving invariant NOT CHECKED - {db_reason} (declared, never silent)")
    return (0 if not result["problems"] else 1), result


def serving_faults(serving_pointer: str, superseded: list[str], newest_run_id: str | None,
                   fbs_by_run: dict[str, int], lag: dict | None = None) -> list[str]:
    """The (V) invariant, as a PURE function of the four facts a reader can check.

    (V1) the door names a POPULATED run — never nothing;
    (V2) it does not lag the newest run WHEN that run has rows, unless a declared, unexpired `serving_lag`
         names the deferral (owner word + date). An expired or malformed lag is RED, and so is a lag that
         is declared while the door already matches (a lag describing a state that is not happening);
    (V3) it is not also declared superseded (D-2937).

    The ordering decision lives HERE and only here: `newest_run_id` is supplied by the caller from the SAME
    S1.5-recency ordering (S) uses, so "newest" cannot mean one thing in one check and another here — and
    whether that newest run is POPULATED is decided here, because that is what turns (V2) on or off.
    """
    newest_populated_id = newest_run_id if newest_run_id in fbs_by_run else None
    faults: list[str] = []
    lag = lag or {}
    if not fbs_by_run:
        faults.append("(V1) the store holds no FB rows at all - there is nothing to serve and the canonical "
                      "pointer names a corpus with no data")
        return faults
    if serving_pointer not in fbs_by_run:
        faults.append(
            f"(V1) store_bridge.canonical_run={serving_pointer!r} names a run with ZERO rows in the store "
            f"({len(fbs_by_run)} populated run(s) exist): the door would answer 'no answer' to every query")
    if newest_populated_id and serving_pointer != newest_populated_id:
        until = str(lag.get("until") or "").strip()
        if not until:
            faults.append(
                f"(V2) store_bridge.canonical_run={serving_pointer!r} is NOT the newest populated run "
                f"{newest_populated_id!r} ({fbs_by_run.get(newest_populated_id, 0)} FBs) and no "
                f"`store_bridge.serving_lag` declares the deferral: the door serves a corpus the stages no "
                f"longer write")
        else:
            if not str(lag.get("owner_word") or "").strip():
                faults.append(f"(V2) serving_lag until {until} carries no `owner_word` - a deferral nobody "
                              "admitted is not a declaration")
            try:
                from datetime import date
                if date.fromisoformat(until) < date.today():
                    faults.append(f"(V2) serving_lag EXPIRED on {until} and the door still lags "
                                  f"{newest_populated_id!r} - re-take the decision, do not extend a date")
            except ValueError:
                faults.append(f"(V2) serving_lag `until`={until!r} is not an ISO date - a deferral with no "
                              "readable expiry is not a declaration")
    elif newest_populated_id and serving_pointer == newest_populated_id and str(lag.get("until") or "").strip():
        faults.append(
            f"(V2) a serving_lag is declared until {lag.get('until')!r} while the door ALREADY serves the "
            f"newest populated run {serving_pointer!r} - a declaration describing a state that is not "
            "happening is the same false statement in the other direction")
    if serving_pointer in superseded:
        faults.append(f"(V3) store_bridge.canonical_run={serving_pointer!r} is ALSO declared superseded "
                      "(D-2937: a superseded run must not be served)")
    return faults


def selftest() -> int:
    """Known-answer controls for (V) — INCLUDING the false green this rule shipped with until 2026-11-22.

    The negative that matters is control 2: the door naming the LARGEST populated run instead of the NEWEST.
    That is not hypothetical — it is the exact state the live repository was in on 2026-11-22 while this rail
    printed a green tick, because its ordering was by row count. A control that cannot fail on the bug it was
    written for is decoration (D-3613 clause 1).
    """
    newest, old = "run-new", "run-old"
    counts = {newest: 3401, old: 7649}
    soon = "2999-01-01"
    checks: list[tuple[str, bool]] = [
        ("known positive: the door names the newest populated run",
         serving_faults(newest, [], newest, counts) == []),
        ("HARD NEGATIVE — the shipped false green: the door names the LARGEST but not the NEWEST populated "
         "run -> RED",
         any("(V2)" in f for f in serving_faults(old, [], newest, counts))),
        ("(V1) the door names a run with ZERO rows -> RED (the 'no answer' outage)",
         any("(V1)" in f for f in serving_faults("run-empty", [], newest, counts))),
        ("(V3) the door names the newest run but that run is declared superseded -> RED",
         any("(V3)" in f for f in serving_faults(newest, [newest], newest, counts))),
        ("the S1.5->S6 window: the newest run has NO rows yet -> no lag is required",
         serving_faults(old, [], newest, {old: 7649}) == []),
        ("a DECLARED, unexpired lag with an owner word is green",
         serving_faults(old, [], newest, counts,
                        {"until": soon, "owner_word": "owner, 2026-11-22", "reason": "decision pending"}) == []),
        ("an EXPIRED lag -> RED (re-take the decision, do not extend a date)",
         any("EXPIRED" in f for f in serving_faults(old, [], newest, counts,
                                                    {"until": "2020-01-01", "owner_word": "x"}))),
        ("a lag with NO owner word -> RED (a deferral nobody admitted)",
         any("owner_word" in f for f in serving_faults(old, [], newest, counts, {"until": soon}))),
        ("a lag declared while the door ALREADY matches -> RED (the same false statement, reversed)",
         any("ALREADY" in f for f in serving_faults(newest, [], newest, counts,
                                                    {"until": soon, "owner_word": "x"}))),
    ]
    for label, got in checks:
        print(("  ✅ " if got else "  ❌ ") + label)
    bad = [c for c in checks if not c[1]]
    print(f"{len(checks) - len(bad)}/{len(checks)} run-pointer controls passed")
    return 0 if not bad else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--json", action="store_true", help="print the verdict as JSON")
    ap.add_argument("--selftest", action="store_true", help="run the (V) known-answer controls and exit")
    args = ap.parse_args()

    if args.selftest:
        return selftest()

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
        print("✅ check-run-pointer: (S) the stage pointer names the newest complete S1.5 corpus; (V1) the door "
              "names a POPULATED run; (V2) it does not lag the newest populated run"
              + (" (a declared serving_lag is in force)" if result.get("serving_lag") else "")
              + "; (V3) it is not declared superseded")
        return 0
    for p in result["problems"]:
        print(f"⚠️  {p}")
    print("check-run-pointer: DIVERGENT (BUG-1445/BUG-1447/D-3464)")
    return 1


if __name__ == "__main__":
    sys.exit(main())
