# BUG-1476 — provenance stamp at the S0 write: R5 review packet (2026-11-15)

**Status: NOT APPLIED. Awaiting R5.** Nothing below has been landed. This is a diff for review, not a change.

**Why this and nothing else first.** Every remaining item — the census sibling rule, the S4 gate, the L1
diagnostic, the 422-book re-convert, the D-3485 dedup — depends on one missing fact: *which container
produced this `.md`, and what kind of text layer did it have.* Today the `.md` records `source_path` of
the container it was converted from, but the census and every audit resolve "a sibling by filename
stem", which is a guess. Measured consequence: `provenance_census` had to re-derive the container by
stem for 1,531 rows, and `cluster_37890`'s OCR damage was attributed to a filename rather than a
recorded fact.

---

## 1. New module — `pipeline/source_provenance.py`

Rationale for a new module and not an import from `governance/evidence/`: pipeline code must not import
from the evidence tree (evidence is read-only measurement; a pipeline that imports it makes the
measurement unfalsifiable). The evidence prototypes `r1_textlayer_probe.py` / `l1_layout_probe.py`
stay as the calibrated reference implementations, and a test asserts the module agrees with them on
the calibration set.

```python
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
            "pages_sampled": len(pages), "pages_total": len(doc)}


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
```

## 2. The hunk — `pipeline/stage0_convert.py`

Insert one import, and four fields into the record that already exists at line 925. No behaviour
changes: the same bytes are written to the same path; only the receipt gains provenance.

```diff
@@
 from pipeline.io_guard import load_jsonl, safe_write  # D2332 fail-closed read + D2487 atomic write
+from pipeline.source_provenance import provenance_fields  # BUG-1476/BUG-1477: WHICH container, WHAT kind of text
@@
             rec = stamp_record(
                 {
                     "source_file": book_path.name,
                     "source_path": str(book_path),
                     "output_path": str(md_path),
                     "format": ext,
                     "sha256": sha,
                     "size_kb": round(size_kb, 1),
                     "elapsed_s": round(elapsed, 1),
                     "quality_warnings": quality_warnings,
                     "quality_status": quality_status,
+                    # BUG-1476: the container this .md came from, by path AND content, so the census,
+                    # the S4 gate and every audit read THAT container instead of "a sibling by stem".
+                    # BUG-1477: and whether its text layer was the author's or a transcription.
+                    **provenance_fields(book_path),
                 },
                 gen_model="pandoc/docling",
             )
```

## 3. The three readers that must consume it (same R5 batch, or the stamp is decoration)

A stamp nothing reads is the exact defect class this repo keeps re-finding. Each of these must be
changed in the same commit or the change buys nothing:

| reader | today | must become |
|---|---|---|
| `scripts/source_quality_census.py::_sibling_max_bytes` | resolves a sibling by filename stem in the corpus dir | the stamped `source_container_path` if present; else `education/` by stem; else 0 — and stamp `sibling_resolution: STAMPED / STEM_GUESS / NONE` on the row |
| `pipeline/source_quality.py::load_census` | keeps `rec["class"]` only (BUG-1473) | keeps `class`, `severity`, `lossy`, `text_layer` |
| `governance/evidence/l1_layout_probe.py` callers | probe "a PDF sibling" | probe the stamped container; refuse when resolution is not STAMPED |

## 4. Acceptance tests (fail-closed, no model, no network)

1. `provenance_fields(<Millman PDF>)["text_layer"] == "OCR"` — and `invisible_frac == 1.0`,
   `glyphless_spans > 0`. The known-OCR control.
2. `provenance_fields(<Pollan PDF>)["text_layer"] == "NATIVE"` — the known-native control.
3. `provenance_fields(<any .epub>)["text_layer"] == "UNPROBED"` — absence is never NATIVE.
4. A converted record whose `source_container_path` no longer exists is still ADMISSIBLE to the
   census but the census row says `sibling_resolution: NONE`; it is never silently re-pointed.
5. Re-running S0 on a book twice writes the same `source_container_sha256` both times (the container
   is immutable) — this is the test that catches a stamp written from the wrong variable.
6. Agreement test against the calibrated reference: for the 6 PDF-backed calibration clusters,
   `pipeline.source_provenance.classify_text_layer` and
   `governance.evidence.r1_textlayer_probe.probe` must produce the same `text_layer` label.

## 5. Cost and blast radius

- **Cost.** One streaming sha256 per container (≈30 GB of IO for the whole library, once) + one PyMuPDF
  open and 10 body pages per PDF book. Measured on 1,531 rows: the corpus-wide provenance census
  (which does strictly more) took **105 s** with 6 workers, ~7 min single-threaded.
- **Blast radius.** Additive fields only. A resume that reads the checkpoint is unaffected — the keys
  it skips on (`source_file`) do not change. Nothing in S1→S6 reads these fields yet, which is why §3
  must land with it.
- **Rollback.** Delete the four fields; the container hash is derivable again at any time, so no data
  is at risk. `text_layer` is the only non-derivable-cheaply field and it is recomputable in one pass.

## 6. What this does NOT do

It does not gate anything, does not repair anything, and does not make L1 usable. It makes the *facts*
available that a gate needs (D-3487). Confusing this diff with a gate would be the same mistake as
treating the census as one.
