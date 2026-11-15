#!/usr/bin/env python3
"""figure_reference_audit.py — READ-ONLY: how much of the corpus's meaning is carried by things the
text pipeline cannot see, and how much of the census's "damage" is actually book RICHNESS.

FOUR QUESTIONS, ALL ANSWERED BY COUNTING
  A. Dangling figures   — an .md that references an image file which does not exist makes an LLM invent
                          the referent. Counted corpus-wide.
  B. Caption surface    — a figure usually has a caption in TEXT ('Figure 3-1 ...'). If captions survive,
                          a figure can be represented without OCR and without a vision model.
  C. Referential prose  — how many EVIDENCE passages (the exact text S2 gives the model) point at a
                          figure/table/section that is not in the passage.
  D. Census bias        — the census counts image-markdown lines as DIRTY artifacts. If that is a large
                          share of markup_lines, then "DIRTY" partly means "illustrated", not "corrupt",
                          and the corruption rate is systematically inflated for exactly the domains
                          that carry the most figures.

READ-ONLY. Reads .md, the census and the S2 checkpoint; writes only its own JSON.
"""
from __future__ import annotations

import collections
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CORPUS = ROOT / "knowledge pipeline/books"
CENSUS = ROOT / "governance/evidence/source_quality_census.jsonl"
S2 = ROOT / "knowledge pipeline/stage2_extract/corpus-pass-20261112/checkpoint.jsonl"
OUT = ROOT / "governance/evidence/FIGURE_REFERENCE_AUDIT_20261115.json"

IMG_REF = re.compile(r"!\[[^\]]*\]\(([^)]+)\)")
#: a caption in running text: 'Figure 3-1', 'Fig. 2', 'Table 4.2', 'Exhibit 7'
CAPTION = re.compile(r"\b(?:figure|fig\.?|table|exhibit|plate|diagram)\s*[0-9]{1,3}(?:[.\-–][0-9]{1,3})?\b",
                     re.I)
#: prose that points OUTSIDE its own passage
DEICTIC = re.compile(
    r"\b(?:as (?:shown|seen|illustrated|depicted) (?:in|below|above)|see (?:figure|fig\.?|table|chapter|section)"
    r"|the (?:figure|table|diagram|image|illustration|chart) (?:below|above|on)|following (?:figure|table|chart)"
    r"|in the (?:figure|table|diagram)|(?:figure|table) \d+(?:[.\-–]\d+)?)", re.I)
#: a pointer to another part of the work
CROSSREF = re.compile(r"\b(?:chapter|section|part|appendix|chapter \d+|see (?:above|below))\b", re.I)
#: the census's own markup patterns, so we can attribute its hits
MARKUP_IMG = re.compile(r"^\s*!\[.*\]\(.*\)\s*$")


def main() -> int:
    # ---- A + B : corpus-wide over the derived .md
    refs = dangling = 0
    captions = 0
    files_with_refs = 0
    img_markup_lines = 0
    md_files = 0
    for p in CORPUS.rglob("*.md"):
        md_files += 1
        t = p.read_text(errors="ignore")
        n = 0
        for m in IMG_REF.finditer(t):
            target = m.group(1).split()[0].strip("<>")
            if target.startswith("data:"):
                continue
            refs += 1
            n += 1
            if not (p.parent / target).exists():
                dangling += 1
        if n:
            files_with_refs += 1
        captions += len(CAPTION.findall(t))
        img_markup_lines += sum(1 for ln in t.splitlines() if MARKUP_IMG.match(ln))

    # ---- D : census bias — how much of markup_lines is image lines
    per_row = []
    with CENSUS.open(encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                per_row.append(json.loads(line))
    img_share = []
    for rec in per_row:
        if not rec.get("markup_lines"):
            continue
        p = CORPUS / rec["rel_path"]
        try:
            t = p.read_text(errors="ignore")
        except OSError:
            continue
        i = sum(1 for ln in t.splitlines() if MARKUP_IMG.match(ln))
        if rec["markup_lines"]:
            img_share.append(i / rec["markup_lines"])
    bias = {
        "rows_with_markup": len(img_share),
        "median_image_share_of_markup": round(sorted(img_share)[len(img_share) // 2], 3) if img_share else None,
        "rows_where_images_are_most_of_markup": sum(1 for s in img_share if s >= 0.5),
    }

    # ---- C : referential prose inside the exact evidence the model sees
    rows = deictic_rows = crossref_rows = 0
    deictic_hits = 0
    for line in S2.open(encoding="utf-8"):
        line = line.strip()
        if not line:
            continue
        try:
            rec = json.loads(line)
        except json.JSONDecodeError:
            continue
        rows += 1
        text = " ".join(rec.get("evidence_passages") or []) or str(rec.get("evidence") or "")
        d = len(DEICTIC.findall(text))
        c = len(CROSSREF.findall(text))
        deictic_hits += d
        deictic_rows += 1 if d else 0
        crossref_rows += 1 if c else 0

    payload = {
        "A_dangling_figures": {
            "md_files": md_files, "image_refs": refs, "dangling": dangling,
            "files_with_refs": files_with_refs,
            "resolves": refs - dangling,
            "dangling_share": round(dangling / refs, 4) if refs else None,
        },
        "B_caption_surface": {"caption_like_strings": captions},
        "C_referential_prose_in_evidence": {
            "s2_rows": rows, "rows_with_figure_or_table_pointer": deictic_rows,
            "pointer_rate": round(deictic_rows / rows, 4) if rows else None,
            "pointer_hits": deictic_hits,
            "rows_with_crossref": crossref_rows,
            "crossref_rate": round(crossref_rows / rows, 4) if rows else None,
        },
        "D_census_bias": {**bias, "image_markup_lines_corpus_wide": img_markup_lines},
    }
    OUT.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(payload, indent=2, ensure_ascii=False))
    print(f"\nwrote {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
