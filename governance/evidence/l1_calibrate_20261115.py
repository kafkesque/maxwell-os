#!/usr/bin/env python3
"""l1_calibrate_20261115.py — READ-ONLY L1 calibration against the human review notes (BUG-1476).

WHAT IT DOES
  1. Reads governance/evidence/annotator_csv/BUNDLE_REVIEW.csv.
  2. Derives a human label PER ROW from the free-text `note` column ONLY, with a printed,
     explicit word list. Blank notes are labelled UNLABELLED, never coerced to "not damaged".
  3. Resolves each reviewed cluster_id to its source containers via the S1.5 checkpoint.
  4. Runs l1_layout_probe.probe() in BOTH sample modes ('front' = pages 0..k, 'body' = stratified
     15%..85%) so the sampling defect and the threshold question are separated.
  5. Emits JSON + a confusion table.

READ-ONLY. Writes only its own evidence output. Never touches a library file, never a .md.
No LLM in the loop: the label rule is a fixed string list, so a re-run is byte-reproducible.
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "governance" / "evidence"))

import l1_layout_probe as L1  # noqa: E402

EDU = Path.home() / "Library/CloudStorage/Dropbox/education/books"
REVIEW = ROOT / "governance/evidence/annotator_csv/BUNDLE_REVIEW.csv"
S15 = ROOT / "knowledge pipeline/stage1_5_embed_cluster/corpus-pass-20261112/checkpoint.jsonl"
OUT = ROOT / "governance/evidence/L1_CALIBRATION_20261115.json"

# Explicit, auditable damage vocabulary. A note matching ANY token is damage-positive.
DAMAGE_WORDS = ("unusable", "corrupt", "corrput", "bad ocr", "bad ocer", "messy",
                "just noise", "doesn't make sense", "garbage", "scrambl")
READABLE_WORDS = ("describes", "usable", "makes sense", "coherent", "clear")


def label_note(note: str) -> str:
    """damage_positive / readable_positive / unlabelled — from the note text alone."""
    n = (note or "").strip().lower()
    if not n:
        return "unlabelled"
    if any(w in n for w in DAMAGE_WORDS):
        return "damage_positive"
    if any(w in n for w in READABLE_WORDS):
        return "readable_positive"
    return "unlabelled"


def cluster_sources() -> dict[str, list[str]]:
    """cluster_id -> source_books list from the S1.5 checkpoint."""
    out: dict[str, list[str]] = {}
    with S15.open(encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue
            out[str(rec.get("cluster_id"))] = rec.get("source_books") or []
    return out


def resolve_pdf(names: list[str]) -> Path | None:
    """First source name that maps to an existing PDF under education/books."""
    for nm in names:
        stem = Path(nm).stem
        hits = [p for p in EDU.rglob("*.pdf") if Path(p).stem == stem]
        if hits:
            return hits[0]
    return None


def suspect(rec: dict) -> bool:
    """Current candidate rule under test (unchanged from the prior run)."""
    return (rec["coverage_median"] < 0.05 or rec["interleave_median"] > 0.25
            or rec["n_cols_median"] >= 2 or rec["furniture_ratio"] > 0.30)


def main() -> int:
    rows = list(csv.DictReader(REVIEW.open(encoding="utf-8-sig")))
    srcs = cluster_sources()
    out_rows = []
    for r in rows:
        cid = (r.get("cluster_id") or "").strip()
        note = (r.get("note") or "").strip()
        lab = label_note(note)
        names = srcs.get(cid, [])
        pdf = resolve_pdf(names)
        rec = {"cluster_id": cid, "census_class": (r.get("source_class") or "").strip(),
               "note": note, "human_label": lab,
               "source_books": names, "pdf": str(pdf) if pdf else None}
        if pdf is not None:
            for mode in ("front", "body"):
                try:
                    m = L1.probe(pdf, max_pages=8, sample=mode)
                except Exception as exc:  # noqa: BLE001 - report, never hide
                    rec[f"l1_{mode}_error"] = f"{type(exc).__name__}: {exc}"
                    continue
                for k in ("coverage_median", "interleave_median", "n_cols_median",
                          "furniture_ratio", "text_chars"):
                    rec[f"{mode}_{k}"] = m[k]
                rec[f"{mode}_suspect"] = suspect(m)
        out_rows.append(rec)

    def confusion(mode: str) -> dict:
        t = {"tp": 0, "fn": 0, "fp": 0, "tn": 0}
        for r in out_rows:
            key = f"{mode}_suspect"
            if key not in r:
                continue
            lab, s = r["human_label"], r[key]
            if lab == "damage_positive":
                t["tp" if s else "fn"] += 1
            elif lab == "readable_positive":
                t["fp" if s else "tn"] += 1
        return t

    payload = {"label_rule": {"damage_words": DAMAGE_WORDS, "readable_words": READABLE_WORDS},
               "note": "YOUR_VERDICT column is empty on every row: labels come from the note text only",
               "label_counts": {k: sum(1 for r in out_rows if r["human_label"] == k)
                                for k in ("damage_positive", "readable_positive", "unlabelled")},
               "confusion_front": confusion("front"),
               "confusion_body": confusion("body"),
               "rows": out_rows}
    OUT.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"labels: {payload['label_counts']}")
    print(f"confusion FRONT sample (tp/fn/fp/tn): {payload['confusion_front']}")
    print(f"confusion BODY  sample (tp/fn/fp/tn): {payload['confusion_body']}")
    print(f"{'cluster':>8} {'census':>9} {'human':>17} {'pdf':>3} "
          f"{'f_cov':>6} {'f_int':>6} {'f_sus':>5} | {'b_cov':>6} {'b_int':>6} {'b_cols':>6} {'b_furn':>6} {'b_sus':>5}")
    for r in out_rows:
        print(f"{r['cluster_id']:>8} {r['census_class']:>9} {r['human_label']:>17} "
              f"{'Y' if r['pdf'] else '-':>3} "
              f"{r.get('front_coverage_median','-'):>6} {r.get('front_interleave_median','-'):>6} "
              f"{str(r.get('front_suspect','-')):>5} | "
              f"{r.get('body_coverage_median','-'):>6} {r.get('body_interleave_median','-'):>6} "
              f"{r.get('body_n_cols_median','-'):>6} {r.get('body_furniture_ratio','-'):>6} "
              f"{str(r.get('body_suspect','-')):>5}")
    print(f"wrote {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
