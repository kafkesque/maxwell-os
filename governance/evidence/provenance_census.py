#!/usr/bin/env python3
"""provenance_census.py — READ-ONLY corpus-wide text-layer provenance census (BUG-1476/1477).

WHAT
  For every census row that has a sibling source container on disk, run the R1 text-layer probe
  and record whether that container's text layer is NATIVE (real embedded fonts, visible) or
  OCR (invisible render mode 3 and/or GlyphLessFont).

WHY IT IS THE KEYSTONE
  Every downstream claim about conversion quality silently assumes we know WHOSE text it is.
  Native text can be badly LAID OUT. OCR text can be badly TRANSCRIBED. Those are different
  defects with different repairs, and no threshold can separate them -- provenance can.

  It also resolves BUG-1476 without guessing: the container found here is the one the derived
  .md should be stamped against at S0 write time.

READ-ONLY. Writes only its own JSONL under governance/evidence/.
"""
from __future__ import annotations

import json
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "governance" / "evidence"))
import r1_textlayer_probe as R1  # noqa: E402

CENSUS = ROOT / "governance/evidence/source_quality_census.jsonl"
CORPUS = ROOT / "knowledge pipeline/books"
EDU = Path.home() / "Library/CloudStorage/Dropbox/education/books"
OUT = ROOT / "governance/evidence/provenance_census.jsonl"

_LOCK = threading.Lock()
_EDU_INDEX: dict[str, Path] | None = None


def edu_index() -> dict[str, Path]:
    """stem -> first PDF/EPUB under education/books (built once, shared)."""
    global _EDU_INDEX
    with _LOCK:
        if _EDU_INDEX is None:
            idx: dict[str, Path] = {}
            for p in EDU.rglob("*"):
                if p.is_file() and p.suffix.lower() in (".pdf",):
                    idx.setdefault(p.stem, p)
            _EDU_INDEX = idx
        return _EDU_INDEX


def sibling(rel_path: str) -> Path | None:
    """The source PDF for a derived .md: education/ first (D-3485), corpus dir as fallback."""
    md = CORPUS / rel_path
    stem = md.stem
    hit = edu_index().get(stem)
    if hit:
        return hit
    cand = md.with_suffix(".pdf")
    return cand if cand.is_file() else None


def work(rec: dict) -> dict:
    pdf = sibling(rec["rel_path"])
    row = {"rel_path": rec["rel_path"], "census_class": rec.get("class"),
           "census_severity": rec.get("severity"), "source_container": None,
           "text_layer": "NO_SOURCE_PDF"}
    if pdf is None:
        return row
    row["source_container"] = str(pdf)
    try:
        m = R1.probe(pdf, pages=10)
    except Exception as exc:  # noqa: BLE001 - report, never hide
        row["text_layer"] = "PROBE_ERROR"
        row["error"] = f"{type(exc).__name__}: {exc}"
        return row
    inv = m["invisible_frac"]
    row.update({"text_chars": m["text_chars"], "invisible_frac": inv,
                "glyphless_frac": m["glyphless_frac"], "spans_total": m["spans_total"],
                "top_font": m["fonts_top"][0][0] if m["fonts_top"] else None})
    if m["spans_total"] == 0 or m["text_chars"] == 0:
        row["text_layer"] = "NO_TEXT_LAYER"
    elif inv is not None and inv >= 0.5:
        row["text_layer"] = "OCR"
    else:
        row["text_layer"] = "NATIVE"
    return row


def main() -> int:
    recs = [json.loads(l) for l in CENSUS.open(encoding="utf-8") if l.strip()]
    done = 0
    with OUT.open("w", encoding="utf-8") as fh, ThreadPoolExecutor(max_workers=6) as ex:
        for row in ex.map(work, recs):
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
            done += 1
            if done % 100 == 0:
                print(f"  {done}/{len(recs)}", flush=True)
    print(f"wrote {OUT} rows={done}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
