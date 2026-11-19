"""source_provenance — record WHICH container produced a derived .md, and WHAT KIND of text it held.

BUG-1476: the .md recorded the container it was converted from (source_path) but nothing downstream
read it, so the census, the S4 gate and every audit resolved "a sibling by filename stem" -- a guess.
BUG-1477: nothing recorded whether a text layer was the author's (native) or a machine transcription
(OCR), so 19 OCR books were served as CLEAN/CLEAN_MINOR with no caveat anywhere in the chain.

Fail-closed: an unprobed container is UNPROBED, never NATIVE. Absence of evidence is not evidence of a
native layer (D-3487).
"""
from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

#: PDF text rendering mode 3 = neither fill nor stroke: text placed for extraction only. An OCR layer
#: is invisible by construction; real typeset text is not.
INVISIBLE_RENDER_MODE = 3
GLYPHLESS_FONT = "glyphlessfont"
OCR_SPAN_SHARE = 0.5      # >= this share of invisible spans => the layer is a transcription
PROBE_PAGES = 10
BODY_LO, BODY_HI = 0.15, 0.85   # front matter of designed/scanned books carries no text layer at all


def container_sha256(path: Path, chunk: int = 1 << 20) -> str:
    """sha256 of the source container, streamed (a 400MB PDF must not be read into memory)."""
    sha = hashlib.sha256()
    with Path(path).open("rb") as fh:
        for block in iter(lambda: fh.read(chunk), b""):
            sha.update(block)
    return sha.hexdigest()


def _body_pages(doc, pages: int = PROBE_PAGES) -> list[int]:
    """Stratified BODY sample. Front matter measures the cover, not the book (BUG-1476/1477)."""
    n = len(doc)
    if n <= pages:
        return list(range(n))
    lo, hi = int(n * BODY_LO), max(int(n * BODY_HI), int(n * BODY_LO) + 1)
    step = max(1, (hi - lo) // pages)
    return [lo + i * step for i in range(pages) if lo + i * step < n]


def classify_text_layer(path: Path) -> dict[str, Any]:
    """NATIVE / OCR / NO_TEXT_LAYER / UNPROBED, with the counts that make the label falsifiable."""
    path = Path(path)
    if path.suffix.lower() != ".pdf":
        # A structured container (epub/docx/mobi) is XML the publisher authored -- but an epub can be
        # BUILT FROM A SCAN, so this is not proof of a native layer. UNPROBED, and it fails closed.
        return {"text_layer": "UNPROBED", "reason": f"unprobable container suffix {path.suffix.lower()!r}"}
    try:
        import pymupdf
    except ImportError as exc:
        return {"text_layer": "UNPROBED", "reason": f"pymupdf unavailable: {type(exc).__name__}: {exc}"}
    try:
        doc = pymupdf.open(str(path))
    except Exception as exc:  # noqa: BLE001 - a broken PDF is a finding, not a crash (C16)
        return {"text_layer": "UNPROBED", "reason": f"cannot open: {type(exc).__name__}: {exc}"}
    pages = _body_pages(doc)
    pages_total = len(doc)   # BUG-audit 2026-11-19: read BEFORE close(); len(doc) after close raises
    spans = invisible = chars = 0
    glyphless = 0
    try:
        for pi in pages:
            page = doc[pi]
            chars += len(page.get_text("text"))
            for span in page.get_texttrace():
                if not span.get("chars"):
                    continue
                spans += 1
                if span.get("type") == INVISIBLE_RENDER_MODE:
                    invisible += 1
                if str(span.get("font", "")).lower() == GLYPHLESS_FONT:
                    glyphless += 1
    finally:
        doc.close()
    if spans == 0 or chars == 0:
        label = "NO_TEXT_LAYER"
    else:
        label = "OCR" if invisible / spans >= OCR_SPAN_SHARE else "NATIVE"
    return {"text_layer": label, "spans_total": spans, "spans_invisible": invisible,
            "glyphless_spans": glyphless, "text_chars": chars,
            "invisible_frac": round(invisible / spans, 4) if spans else None,
            "pages_sampled": len(pages), "pages_total": pages_total}


def provenance_fields(container: Path) -> dict[str, Any]:
    """The four fields S0 stamps on every derived .md. One call, one receipt."""
    container = Path(container)
    probe = classify_text_layer(container)
    return {
        "source_container_path": str(container.resolve()),
        "source_container_sha256": container_sha256(container),
        "source_container_bytes": container.stat().st_size if container.exists() else 0,
        "text_layer": probe["text_layer"],
        "text_layer_receipt": probe,
    }
