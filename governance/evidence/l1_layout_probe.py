#!/usr/bin/env python3
"""l1_layout_probe.py — READ-ONLY deterministic L1 conversion-admission probe (prototype).

Computes, per PDF-backed book, the layout signals the character census CANNOT see:
  n_cols          interior vertical gutters found by a projection profile on block x-extents
  interleave      fraction of consecutive text blocks that jump columns while sharing a y-band
                  (the signature of a flattened two-column reading order, e.g. cluster_37890)
  furniture       fraction of pages carrying a line repeated at the same vertical band (running heads)
  coverage        median (text block area / page area) -- very low means image-heavy / scan
  text_chars      characters in the text layer

READ-ONLY: opens PDFs, writes nothing. Prints one JSON row per book.
Pure measurement -- it never claims a verdict, only counts (D-3273).
"""
from __future__ import annotations

import json
import statistics
import sys
from pathlib import Path

import pymupdf  # PyMuPDF >= 1.24 (import pymupdf)


def _col_bands(blocks, page_w: float, gutter_frac: float = 0.06):
    """Return the number of interior vertical gutters (0 => single column)."""
    if not blocks:
        return 1
    # horizontal coverage histogram over x, 1px bins
    w = max(1, int(page_w))
    cov = [0] * w
    for b in blocks:
        x0, x1 = max(0, int(b[0])), min(w - 1, int(b[2]))
        for x in range(x0, x1 + 1):
            cov[x] += 1
    gutter_px = max(8, int(page_w * gutter_frac))
    gutters = 0
    run = 0
    # ignore margins (10% each side)
    lo, hi = int(page_w * 0.10), int(page_w * 0.90)
    for x in range(lo, hi):
        if cov[x] == 0:
            run += 1
        else:
            if run >= gutter_px:
                gutters += 1
            run = 0
    if run >= gutter_px:
        gutters += 1
    return gutters + 1  # bands = gutters + 1


def _interleave(blocks) -> float:
    """Fraction of consecutive block pairs that switch x-band while overlapping y (interleaved order)."""
    if len(blocks) < 3:
        return 0.0
    # sort vertically to get reading rows
    ordered = sorted(blocks, key=lambda b: (round(b[1] / 10), b[0]))
    med_x = statistics.median((b[0] + b[2]) / 2 for b in ordered)
    switches = 0
    pairs = 0
    for a, b in zip(ordered, ordered[1:]):
        pairs += 1
        ax, bx = (a[0] + a[2]) / 2, (b[0] + b[2]) / 2
        a_left, b_left = ax < med_x, bx < med_x
        y_overlap = not (b[3] < a[1] or a[3] < b[1])
        if a_left != b_left and y_overlap:
            switches += 1
    return switches / pairs if pairs else 0.0


def _body_pages(n: int, k: int, lo_frac: float = 0.15, hi_frac: float = 0.85) -> list[int]:
    """Stratified body sample: k pages spread evenly between lo_frac and hi_frac of the book.

    Front matter (cover, imprint, TOC, plate spreads) is image-only in designed books, so a
    pages-0..k sample measures the cover, not the book. Body sampling is the fix (BUG-1476).
    """
    if n <= k:
        return list(range(n))
    lo, hi = int(n * lo_frac), max(int(n * hi_frac), int(n * lo_frac) + 1)
    span = hi - lo
    step = max(1, span // k)
    picks = [lo + i * step for i in range(k)]
    return [p for p in picks if p < n]


def probe(pdf: Path, max_pages: int = 10, sample: str = "body") -> dict:
    pdf = Path(pdf)
    doc = pymupdf.open(str(pdf))
    n = len(doc)
    pages = _body_pages(n, max_pages) if sample == "body" else list(range(min(n, max_pages)))
    cols, inter, covs, chars = [], [], [], 0
    lines_by_band = {}
    for pi in pages:
        page = doc[pi]
        pw, ph = page.rect.width, page.rect.height
        blocks = [b for b in page.get_text("blocks") if b[6] == 0 and b[4].strip()]
        chars += sum(len(b[4]) for b in blocks)
        cols.append(_col_bands(blocks, pw))
        inter.append(_interleave(blocks))
        area = sum(max(0, (b[2]-b[0])) * max(0, (b[3]-b[1])) for b in blocks)
        covs.append(area / (pw * ph) if pw * ph else 0.0)
        # furniture: collect (normalized line, vertical band) per page
        for b in blocks:
            band = "top" if b[1] < ph * 0.12 else ("bot" if b[3] > ph * 0.88 else "body")
            if band in ("top", "bot"):
                for line in b[4].splitlines():
                    key = (band, line.strip()[:40].lower())
                    if key[1]:
                        lines_by_band.setdefault(key, set()).add(pi)
    doc.close()
    repeated = sum(1 for v in lines_by_band.values() if len(v) >= 3)
    total_keys = max(1, len(lines_by_band))
    return {
        "file": pdf.name,
        "pages_total": n,
        "sample_mode": sample,
        "pages_sampled": len(pages),
        "text_chars": chars,
        "n_cols_median": statistics.median(cols) if cols else 0,
        "interleave_median": round(statistics.median(inter), 3) if inter else 0.0,
        "furniture_ratio": round(repeated / total_keys, 3),
        "coverage_median": round(statistics.median(covs), 3) if covs else 0.0,
    }


if __name__ == "__main__":
    for arg in sys.argv[1:]:
        print(json.dumps(probe(Path(arg)), ensure_ascii=False))
