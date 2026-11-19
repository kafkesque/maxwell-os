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

  T-396 (2026-11-19): every row now carries `sibling_resolution` (STAMPED / STEM_GUESS / NONE), so the
  census can no longer present a filename-stem inference with the same voice as a fact from the S0 write.
  `source_container_sha256` is populated ONLY where the container is STAMPED — a stamped row's sha comes
  free from the S0 ledger, while hashing a STEM_GUESS container would cost a full read of the source
  library (25 GB on a smart-sync volume) to put content identity on a guess. A null sha next to
  resolution=STEM_GUESS is the honest answer: this row has no content identity, it has a filename match.

READ-ONLY. Writes only its own JSONL under governance/evidence/, and writes it CRASH-SAFE (C6: tempfile ->
fsync -> os.replace, then a read-back of the row count). The plain `open("w")` this replaces could leave a
half-written census that a downstream gate would then read as a complete measurement — a truncated ledger is
indistinguishable from an empty finding, which is the BUG-1591 class one layer up.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "governance" / "evidence"))
import r1_textlayer_probe as R1  # noqa: E402

from pipeline import pipeline_paths as PP  # noqa: E402
from pipeline.source_provenance import load_stamp_index, resolve_container  # noqa: E402

CENSUS = ROOT / "governance/evidence/source_quality_census.jsonl"
CORPUS = ROOT / "knowledge pipeline/books"
EDU = Path.home() / "Library/CloudStorage/Dropbox/education/books"
OUT = ROOT / "governance/evidence/provenance_census.jsonl"

_LOCK = threading.Lock()
_EDU_INDEX: dict[str, Path] | None = None
_STAMP_INDEX: dict[str, dict] | None = None

#: HOW the container was found (T-396 clause 3). STAMPED is a fact from the S0 write; STEM_GUESS is the
#: pre-stamp rule and is labelled as the inference it is; NONE means the row has no container at all.
RES_STAMPED = "STAMPED"
RES_STEM_GUESS = "STEM_GUESS"
RES_NONE = "NONE"


def stamp_index() -> dict[str, dict]:
    """The S0 provenance index, built once and shared across the worker pool."""
    global _STAMP_INDEX
    with _LOCK:
        if _STAMP_INDEX is None:
            _STAMP_INDEX = load_stamp_index(PP.STAGE0_CHECKPOINT)
        return _STAMP_INDEX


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
    md = CORPUS / rec["rel_path"]
    stamped = resolve_container(md, stamp_index())
    if stamped["container"] is not None:
        pdf, resolution, sha = stamped["container"], RES_STAMPED, stamped["sha256"]
    else:
        pdf, resolution, sha = sibling(rec["rel_path"]), RES_STEM_GUESS, None
        if pdf is None:
            resolution = RES_NONE
    row = {"rel_path": rec["rel_path"], "census_class": rec.get("class"),
           "census_severity": rec.get("severity"), "source_container": None,
           "source_container_sha256": None, "sibling_resolution": resolution,
           "text_layer": "NO_SOURCE_PDF"}
    if pdf is None:
        return row
    row["source_container"] = str(pdf)
    row["source_container_sha256"] = sha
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
    recs = [json.loads(line) for line in CENSUS.open(encoding="utf-8") if line.strip()]
    done = 0
    OUT.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(OUT.parent), suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh, ThreadPoolExecutor(max_workers=6) as ex:
            for row in ex.map(work, recs):
                fh.write(json.dumps(row, ensure_ascii=False) + "\n")
                done += 1
                if done % 100 == 0:
                    print(f"  {done}/{len(recs)}", flush=True)
            fh.flush()
            os.fsync(fh.fileno())  # C6: the bytes are on disk BEFORE the name is published
        os.replace(tmp, OUT)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise
    with OUT.open(encoding="utf-8") as fh:
        written = sum(1 for line in fh if line.strip())
    if written != done:
        raise SystemExit(
            f"FAIL-CLOSED (C16): {OUT} holds {written} rows but {done} were written - the census is NOT "
            "trustworthy and must not be read"
        )
    print(f"wrote {OUT} rows={done}")
    resolutions: dict[str, int] = {}
    with OUT.open(encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                r = json.loads(line).get("sibling_resolution")
                resolutions[r] = resolutions.get(r, 0) + 1
    print(f"container resolution (T-396): {resolutions}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
