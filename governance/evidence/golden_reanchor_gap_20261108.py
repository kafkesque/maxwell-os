#!/usr/bin/env python3
"""golden_reanchor_gap_20261108.py — HOW MUCH OF THE RE-ANCHOR SHEET IS NEW WORK?

WHY THIS EXISTS (measured, 2026-11-08)
--------------------------------------
`temp/golden_reanchor_candidates_20261108.csv` presents 29 queries x 8 candidates = 232 `decision`
cells. Read naively that is ~232 human judgments. MEASURED HERE, twice over:

  1. The LIVE golden set (`config/golden/retrieval_queries.yaml`) is EXACTLY the owner's signed
     2026-10-13 review sheet: 29/29 queries, 120/120 anchor names, SAME ORDER, signature `human`.
     So for every candidate whose NAME the owner already signed, `anchor` is a REPLAY of his own
     label, not a new one (D-2939's design intent: the anchor is a NAME, so it survives a rerun;
     D-2898 is not touched because no new label is minted).
  2. A candidate that is NOT in the signed set is NEW information — and there are far fewer of those
     than the sheet's row count suggests. This instrument counts them, and for the owner-signed
     names that fell OUT of the 8-row window it measures WHERE they actually rank on the same leg.

The second number is the one that decides the ruler's honesty: the applier writes `expected_names`
from the MARKED ROWS ONLY, so a previously signed name that is absent from the sheet is silently
dropped from the expected set — which makes the ruler EASIER, the one direction D-2991 forbids a
set to move. This instrument measures the rank each such name needs in order to be markable.

USAGE
    python3 governance/evidence/golden_reanchor_gap_20261108.py            # measure + write receipt
    python3 governance/evidence/golden_reanchor_gap_20261108.py --build-sheet
        # ALSO write governance/golden_reanchor_prefilled_20261108.csv — the same 232 rows with every
        # owner-signed name pre-marked `anchor`, plus the out-of-window names as REAL rows at their
        # MEASURED rank so the owner can keep, abstain from, or retire each one.

CONSTRAINTS HONOURED
    C12  leg, pool width and paths come from config; nothing here is a default.
    C16  a query the store cannot answer is reported and exits non-zero.
    R7   no model is called; this is a retrieval + bookkeeping instrument.
"""

from __future__ import annotations

import argparse
import csv
import json
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from pipeline.pipeline_paths import CANONICAL_RUN, RERANK_ENABLED, RETRIEVAL_METHOD  # noqa: E402

LIVE_GOLDEN = ROOT / "config" / "golden" / "retrieval_queries.yaml"
SIGNED_SHEET = ROOT / "governance" / "golden_reanchor_candidates_20261011.reviewed.csv"
SHEET_20261108 = ROOT / "governance" / "golden_reanchor_candidates_20261108.csv"
RECEIPT = ROOT / "governance" / "evidence" / "golden_reanchor_gap_20261108.json"
PREFILLED = ROOT / "governance" / "golden_reanchor_prefilled_20261108.csv"

#: How deep the same leg is re-read to locate a name that fell outside the sheet's window. It is a
#: PROBE DEPTH, not a ruler: the ruler's k is the benchmark's, and this only has to be deep enough
#: to say "rank 11 of 40" instead of "not in the top 8" (D-3273: name the instrument's reach).
PROBE_DEPTH = 40


def _signed() -> dict[str, list[tuple[int, str]]]:
    """The owner's OWN labels, per query, ordered by the rank he saw them at (2026-10-13)."""
    rows = list(csv.DictReader(open(SIGNED_SHEET, encoding="utf-8")))
    out: dict[str, list[tuple[int, str]]] = {}
    for r in rows:
        if (r.get("decision") or "").strip() == "anchor":
            out.setdefault(r["query"], []).append((int(r["rank"]), r["cand_name"]))
    return {q: [n for _r, n in sorted(v)] for q, v in out.items()}


def _live() -> dict[str, dict]:
    return {q["query"]: q for q in (yaml.safe_load(LIVE_GOLDEN.read_text(encoding="utf-8")) or {})["queries"]}


def main() -> int:
    ap = argparse.ArgumentParser(description="how much of the re-anchor sheet is NEW work?")
    ap.add_argument("--build-sheet", action="store_true", help="also write the pre-filled sheet")
    args = ap.parse_args()

    signed = _signed()
    live = _live()
    rows = list(csv.DictReader(open(SHEET_20261108, encoding="utf-8")))

    # ── 1. IS THE LIVE SET THE SIGNED SET? (the claim every carry-forward rests on) ─────────────
    replay_faults: list[str] = []
    for q, names in signed.items():
        if list(live.get(q, {}).get("expected_names") or ()) != names:
            replay_faults.append(q)
    if replay_faults:
        print(f"FAIL (C16): {len(replay_faults)} live quer(ies) are NOT the signed anchor list - "
              f"carry-forward would replay something the owner did not sign: {replay_faults[:3]}")
        return 2

    by_query: dict[str, list[dict]] = {}
    for r in rows:
        by_query.setdefault(r["query"], []).append(r)

    # ── 2. WHAT IS NEW: candidates not in the signed set, and signed names outside the window ───
    new_candidates: dict[str, list[str]] = {}
    out_of_window: dict[str, list[str]] = {}
    for q, cand_rows in by_query.items():
        names = {r["cand_name"] for r in cand_rows}
        signed_q = set(signed.get(q, []))
        extra = sorted(names - signed_q)
        missing = [n for n in signed.get(q, []) if n not in names]
        if extra:
            new_candidates[q] = extra
        if missing:
            out_of_window[q] = missing

    # ── 3. WHERE DO THE OUT-OF-WINDOW NAMES ACTUALLY RANK, on the SAME leg? ─────────────────────
    located: dict[str, list[dict]] = {}
    if out_of_window:
        from pipeline.retrieve import get_conn, search  # lazy: the store imports are heavy (D-2991)

        conn = get_conn()
        for q, missing in out_of_window.items():
            got = search(conn, q, limit=PROBE_DEPTH, method=RETRIEVAL_METHOD, rerank=RERANK_ENABLED)
            score = {c["name"]: c.get("_rerank_score") for c in got}
            rank = {c["name"]: i for i, c in enumerate(got, 1)}
            located[q] = [
                {
                    "name": n,
                    "rank_in_probe": rank.get(n),
                    "leg_score": score.get(n),
                    "cut_at_window_end": score.get([c["name"] for c in got][:len(by_query[q])][-1]),
                    "payload": next((c for c in got if c["name"] == n), None),
                }
                for n in missing
            ]
            for row in located[q]:
                row.pop("_", None)
                if row["payload"] is not None:
                    p = row["payload"]
                    row["payload"] = {
                        k: p.get(k)
                        for k in ("name", "definition", "discipline", "domains",
                                  "source_diversity", "status", "fb_id")
                    }
            if any(r["rank_in_probe"] is None for r in located[q]):
                print(f"  ⚠️  {q!r}: a signed name is not in the top {PROBE_DEPTH} either - it is "
                      f"still in the store but unreachable at this depth; reported, not guessed")

    # ── 4. THE READING ───────────────────────────────────────────────────────────────────────────
    n_rows = len(rows)
    n_replay = sum(1 for r in rows if r["cand_name"] in set(signed.get(r["query"], [])))
    n_new = n_rows - n_replay
    reading = {
        "generated_utc": datetime.now(UTC).isoformat(timespec="seconds"),
        "commit": subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--short", "HEAD"],
                                 capture_output=True, text=True).stdout.strip(),
        "interpreter": sys.executable,
        "canonical_run": CANONICAL_RUN,
        "leg": {"method": RETRIEVAL_METHOD, "rerank": RERANK_ENABLED, "probe_depth": PROBE_DEPTH},
        "queries": len(by_query),
        "sheet_rows": n_rows,
        "rows_that_REPLAY_an_owner_signed_name": n_replay,
        "rows_that_are_NEW_candidates": n_new,
        "queries_fully_replayed": sorted(q for q in by_query if q not in new_candidates),
        "signed_names_outside_the_8_row_window": out_of_window,
        "new_candidates_per_query": new_candidates,
        "located": located,
        "why_this_matters": (
            "reanchor_retrieval_goldens.py --apply writes `expected_names` from the MARKED ROWS ONLY, "
            "so a previously signed name that is absent from the sheet is dropped from the expected "
            "set - which LOWERS recall without a verdict. D-2991 allows a set to move only in the "
            "STRICTER direction, so every one of these names needs a row (this receipt measures its "
            "rank) or an explicit `ambiguous` abstention from the owner."
        ),
    }
    RECEIPT.write_text(json.dumps(reading, indent=2) + "\n", encoding="utf-8")
    print(f"receipt -> {RECEIPT.relative_to(ROOT)}")
    print(f"  {len(by_query)} queries · {n_rows} rows · {n_replay} REPLAY the owner's 2026-10-13 "
          f"signature · {n_new} are NEW candidates")
    print(f"  queries whose ENTIRE candidate set is a replay: {len(reading['queries_fully_replayed'])}"
          f" / {len(by_query)}")
    print(f"  signed names outside the 8-row window: "
          f"{sum(len(v) for v in out_of_window.values())} across {len(out_of_window)} quer(ies)")
    for q, items in located.items():
        for it in items:
            p = it["payload"] or {}
            print(f"    · {q[:52]!r}")
            print(f"        {it['name'][:56]!r} rank {it['rank_in_probe']}/{PROBE_DEPTH} "
                  f"score {it['leg_score']:.3f} vs window-end {it['cut_at_window_end']:.3f}"
                  if it["leg_score"] is not None else f"        {it['name']!r} NOT in top {PROBE_DEPTH}")
            print(f"        store: discipline={p.get('discipline')!r} status={p.get('status')!r}")

    if not args.build_sheet:
        return 0

    # ── 5. THE PRE-FILLED SHEET (owner signs; the agent only replays) ───────────────────────────
    fields = list(rows[0].keys()) + ["prefilled_from", "owner_note"]
    out_rows: list[dict] = []
    for r in rows:
        rr = dict(r)
        if r["cand_name"] in set(signed.get(r["query"], [])):
            rr["decision"] = "anchor"
            rr["prefilled_from"] = "owner-signed 2026-10-13 (golden_reanchor_candidates_20261011.reviewed.csv)"
            rr["owner_note"] = "replay of YOUR signature - no new label"
        else:
            rr["decision"] = ""
            rr["prefilled_from"] = ""
            rr["owner_note"] = "NEW candidate: not in the signed set - your judgment"
        out_rows.append(rr)
    for q, items in located.items():
        base = by_query[q][0]
        for it in items:
            p = it["payload"] or {}
            out_rows.append({
                **{k: base.get(k, "") for k in fields if k not in ("prefilled_from", "owner_note")},
                "rank": it["rank_in_probe"],
                "cand_name": it["name"],
                "cand_definition": (p.get("definition") or "")[:220].replace("\n", " "),
                "cand_discipline": p.get("discipline"),
                "cand_domains": p.get("domains"),
                "cand_source_diversity": p.get("source_diversity"),
                "cand_status": p.get("status"),
                "cand_fb_id_resolved": p.get("fb_id"),
                "leg_score": it["leg_score"],
                "decision": "anchor",
                "prefilled_from": "owner-signed 2026-10-13 (golden_reanchor_candidates_20261011.reviewed.csv)",
                "owner_note": (f"OUTSIDE the 8-row window (measured rank {it['rank_in_probe']}). "
                               f"KEEP = leave `anchor`; DROP = write `ambiguous` on this row"),
            })
    out_rows.sort(key=lambda r: (list(by_query).index(r["query"]), int(r["rank"])))
    with open(PREFILLED, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(out_rows)
    print(f"pre-filled sheet -> {PREFILLED.relative_to(ROOT)}  ({len(out_rows)} rows)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
