#!/usr/bin/env python3
"""g1_lexical_probe.py — READ-ONLY G1 (OCR / lexical damage) admission probe.

WHY THIS EXISTS
  L1 (layout) calibration on the 11 human-reviewed clusters showed the human "damaged" verdicts
  describe CHARACTER-LEVEL damage in the text layer ("bad OCR conversion", "just noise"), not
  layout damage. So the matching instrument is lexical, not geometric.

SIGNALS (all deterministic, all cheap, no LLM, no network)
  oov_lower      share of lowercase alphabetic tokens (len>=4) absent from the wordlist.
                 Lowercase-only, so proper nouns cannot inflate it.
  vowelless      share of alphabetic tokens (len>=3) with no vowel  -> 'ths', 'vry'
  short_line     share of non-blank lines with <=2 characters       -> 'a', '|', '«'
  pipe_I         standalone '|' tokens per 1000 tokens               -> the capital-I substitution
  nonword_ratio  share of tokens with no letter at all               -> '¢', '=', '~'

Every return value is a COUNT-based ratio (D-3273: measure, never adjudicate). The caller decides.
"""
from __future__ import annotations

import re
import statistics
from pathlib import Path

_WORD = re.compile(r"[A-Za-z][A-Za-z'\-]*")
_ALPHA_TOKEN = re.compile(r"^[A-Za-z][A-Za-z'\-]*$")
_VOWELS = set("aeiouyAEIOUY")


def _load_words() -> frozenset[str]:
    """macOS/Linux wordlist; empty set if absent so the measure degrades visibly, not silently."""
    for p in ("/usr/share/dict/words", "/usr/share/dict/web2", "/usr/share/dict/american-english"):
        f = Path(p)
        if f.is_file():
            return frozenset(w.strip().lower() for w in f.read_text(errors="ignore").splitlines()
                             if w.strip())
    return frozenset()


WORDS = _load_words()


def probe_text(text: str) -> dict:
    """Measure one text sample. Returns ratios plus the token count they were computed over."""
    toks = _WORD.findall(text)
    n = len(toks)
    lines = [ln.strip() for ln in text.splitlines()]
    nonblank = [ln for ln in lines if ln]
    lower4 = [t for t in toks if t.islower() and len(t) >= 4]
    alpha3 = [t for t in toks if _ALPHA_TOKEN.match(t) and len(t) >= 3]
    oov = sum(1 for t in lower4 if t.lower().strip("'-") not in WORDS)
    vowelless = sum(1 for t in alpha3 if not (_VOWELS & set(t)))
    short_lines = sum(1 for ln in nonblank if len(ln) <= 2)
    pipe = sum(1 for t in text.split() if t == "|")
    nonword = sum(1 for t in text.split() if not any(ch.isalpha() for ch in t))
    return {
        "tokens": n,
        "lines": len(nonblank),
        "oov_lower": round(oov / len(lower4), 4) if lower4 else None,
        "vowelless": round(vowelless / len(alpha3), 4) if alpha3 else None,
        "short_line": round(short_lines / len(nonblank), 4) if nonblank else 0.0,
        "pipe_I": round(1000.0 * pipe / n, 2) if n else 0.0,
        "nonword_ratio": round(nonword / max(1, len(text.split())), 4),
        "median_token_len": round(statistics.median(len(t) for t in toks), 2) if toks else 0.0,
        "dict_available": bool(WORDS),
    }


def probe_pdf(pdf: Path, pages: int = 12, lo_frac: float = 0.15, hi_frac: float = 0.85) -> dict:
    """Text layer of a stratified BODY sample of a PDF (front matter measures the cover)."""
    import pymupdf  # local import: keeps probe_text() dependency-free
    pdf = Path(pdf)
    doc = pymupdf.open(str(pdf))
    n = len(doc)
    if n <= pages:
        picks = list(range(n))
    else:
        lo, hi = int(n * lo_frac), max(int(n * hi_frac), int(n * lo_frac) + 1)
        step = max(1, (hi - lo) // pages)
        picks = [lo + i * step for i in range(pages) if lo + i * step < n]
    text = "\n".join(doc[p].get_text("text") for p in picks)
    doc.close()
    out = probe_text(text)
    out.update({"file": pdf.name, "pages_total": n, "pages_sampled": len(picks),
                "text_chars": len(text)})
    return out


if __name__ == "__main__":
    import json
    import sys
    for arg in sys.argv[1:]:
        print(json.dumps(probe_pdf(Path(arg)), ensure_ascii=False))
