#!/usr/bin/env python3
"""R1_textlayer_probe.py — READ-ONLY R1 admission probe: is a PDF's text layer NATIVE or OCR?

WHY
  A scanned book carries an invisible OCR text layer (PDF render mode 3, usually set in a
  `GlyphLessFont`). That layer is a *machine transcription of a picture*, so it can be wrong in
  ways native text cannot: I->|, rn->m, broken words, dropped superscripts. Native text layers
  cannot suffer those, because the characters are stored as characters.

  Measured evidence (BUG-1477): cluster_37890 (human: "unusable ... corrupt") has its text layer
  in GlyphLessFont / render mode 3, and its OCR maps capital I to '|' 28.65 times per 1000 tokens.

  Therefore the FIRST question a conversion gate must ask is not "how good is the text" but
  "whose text is it" -- the author's (native) or a machine's guess (OCR). This probe answers that
  in one pass, deterministically, without running any OCR and without an LLM.

OUTPUT (counts only; the caller adjudicates, D-3273)
  spans_total, spans_invisible, invisible_frac, glyphless_frac, fonts_top, text_chars

READ-ONLY. Opens PDFs, writes nothing.
"""
from __future__ import annotations

import collections
from pathlib import Path

INVISIBLE_RENDER_MODE = 3   # PDF spec: text rendering mode 3 = neither fill nor stroke
GLYPHLESS_FONT = "glyphlessfont"


def probe(pdf: Path, pages: int = 12, lo_frac: float = 0.15, hi_frac: float = 0.85) -> dict:
    """Measure the text-layer provenance of a stratified BODY sample of a PDF."""
    import pymupdf

    pdf = Path(pdf)
    doc = pymupdf.open(str(pdf))
    n = len(doc)
    if n <= pages:
        picks = list(range(n))
    else:
        lo, hi = int(n * lo_frac), max(int(n * hi_frac), int(n * lo_frac) + 1)
        step = max(1, (hi - lo) // pages)
        picks = [lo + i * step for i in range(pages) if lo + i * step < n]

    spans_total = spans_invisible = 0
    chars = 0
    fonts: collections.Counter = collections.Counter()
    for pi in picks:
        page = doc[pi]
        chars += len(page.get_text("text"))
        for sp in page.get_texttrace():
            if not sp.get("chars"):
                continue
            spans_total += 1
            if sp.get("type") == INVISIBLE_RENDER_MODE:
                spans_invisible += 1
            fonts[str(sp.get("font", "?"))] += 1
    doc.close()

    glyphless = sum(v for k, v in fonts.items() if k.lower() == GLYPHLESS_FONT)
    top = fonts.most_common(3)
    return {
        "file": pdf.name,
        "pages_total": n,
        "pages_sampled": len(picks),
        "text_chars": chars,
        "spans_total": spans_total,
        "spans_invisible": spans_invisible,
        "invisible_frac": round(spans_invisible / spans_total, 4) if spans_total else None,
        "glyphless_frac": round(glyphless / spans_total, 4) if spans_total else None,
        "fonts_top": top,
    }


if __name__ == "__main__":
    import json
    import sys

    for arg in sys.argv[1:]:
        print(json.dumps(probe(Path(arg)), ensure_ascii=False))
