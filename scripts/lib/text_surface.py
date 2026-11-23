"""text_surface.py — ONE home for prose-surface primitives (D-2646: one fact, one home).

Two instruments need the same two facts, and before this module the facts had two homes:

* ``strip_nonprose`` (BUG-1677 / D-2737) — remove rip-specific payloads (html/xml comments,
  pandoc attribute markers, images, link targets, base64 blobs) so text measures PROSE and
  not the rip. A true duplicate scored jac=0.38 (cont=0.56) before this strip and jac=0.96
  after; left unhandled the detector systematically MISSES duplicates. It lived inside
  ``scripts/detect_same_work_content.py`` (the DETECTOR) but is a text-surface primitive,
  not a detector.
* ``prose_word_count`` (BUG-1678) — the keeper-election COMPLETENESS proxy. Bytes are not
  prose: a rip carrying a base64 cover blob has more bytes and less text. Measured inversion:
  *Complex Adaptive Systems* — the elected keeper (640,934 B) was a strict SUBSET of the file
  it wanted to retire (637,740 B). Completeness is word count AFTER ``strip_nonprose``, never
  ``st_size``.

Callers (both directions, both shared):
  ``scripts/detect_same_work_content.py``  -> imports ``strip_nonprose``
  ``pipeline/keeper_election.py``          -> imports ``strip_nonprose``, ``prose_word_count``

Deterministic and dependency-free (``re`` only): no model call, no numpy, no network.
"""
from __future__ import annotations

import re

#: A word token is the same definition the detector uses: lowercase alnum runs after
#: lowercasing the text. Case never changes the COUNT, but the regex is lowercase-only
#: so the caller must lowercase first (mirrors ``word_shingles`` in the detector).
WORD_RE: re.Pattern[str] = re.compile(r"[a-z0-9]+")

#: Default base64 run length treated as a blob (config-first: callers pass the value from
#: ``config/eval_integrity.yaml``; this is the same default the detector carried).
DEFAULT_BLOB_MIN_CHARS: int = 120

#: Non-prose surface patterns (BUG-1677 / D-2737). Order matters only for readability;
#: each is independent and applied in sequence.
_BLOB_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"<!--.*?-->", re.S),  # html/xml comments
    re.compile(r"\{=[a-z]+\}"),  # pandoc attribute markers
    re.compile(r"!\[[^\]]*\]\([^)]*\)"),  # images
    re.compile(r"\]\([^)]*\)"),  # link targets
)


def strip_nonprose(text: str, blob_min_chars: int | None = None) -> str:
    """Remove embedded non-prose blobs so text measures PROSE, not rip-specific payloads.

    Args:
        text: raw markdown/txt content of one ingested copy.
        blob_min_chars: minimum run length of base64-alphabet characters treated as a blob.
            Defaults to ``DEFAULT_BLOB_MIN_CHARS`` (config-first, C12).

    Returns:
        The same text with comments, pandoc markers, images, link targets and any run of
        base64-alphabet characters at/above ``blob_min_chars`` replaced by a single space.
        Prose word order is preserved, therefore word k-grams remain comparable across rips.
    """
    if blob_min_chars is None:
        blob_min_chars = DEFAULT_BLOB_MIN_CHARS
    patterns = (
        *_BLOB_PATTERNS,
        re.compile(r"[A-Za-z0-9+/=%]{" + str(int(blob_min_chars)) + ",}"),
    )
    out = text
    for pat in patterns:
        out = pat.sub(" ", out)
    return out


def prose_word_count(text: str, blob_min_chars: int | None = None) -> int:
    """Count PROSE words after stripping non-prose (BUG-1678: the keeper completeness proxy).

    Args:
        text: raw content of one ingested copy.
        blob_min_chars: passed through to :func:`strip_nonprose`.

    Returns:
        Number of ``WORD_RE`` tokens in the stripped text (lowercased). A base64 cover blob
        contributes ZERO words, so a copy with a larger byte size but less prose ranks BELOW
        a copy with less bytes and more prose.
    """
    return len(WORD_RE.findall(strip_nonprose(text, blob_min_chars).lower()))
