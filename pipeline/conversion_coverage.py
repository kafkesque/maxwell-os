"""Did the conversion actually produce a BOOK? — the coverage question S0 never asked (BUG-1700).

One home (D-2646) for the measurement, so the gate and any future rail cannot disagree about what a stub is.
MEASURED 2026-11-23: of 1531 converted `.md` files, 46 carry under 200 prose words, 13 under 50, and one carries
ZERO while still being 1,102 characters. A stub is a VALID markdown file, so it passes every downstream gate and
can be cited; nothing in the pipeline asked whether text came out of the conversion.

The floor is DECLARED (`config/eval_integrity.yaml#works.min_prose_words`) and equals the detector's own
`same_work_content.min_words` so that "short" means one thing across the repo (C12, D-2646).
"""

from __future__ import annotations

import functools
import sys
from pathlib import Path
from typing import Any

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_PROJECT_ROOT))  # D-2646: `scripts/lib` is importable only from the repo root

import yaml  # noqa: E402

from scripts.lib.text_surface import prose_word_count  # noqa: E402

_CFG_PATH = _PROJECT_ROOT / "config" / "eval_integrity.yaml"


@functools.lru_cache(maxsize=1)
def _cfg() -> dict[str, Any]:
    """The declared `works` block, fail-closed: a missing floor is an error, never a default."""
    data = yaml.safe_load(_CFG_PATH.read_text(encoding="utf-8")) or {}
    works = data.get("works")
    if not isinstance(works, dict):
        raise RuntimeError("config/eval_integrity.yaml#works is absent — the coverage gate has no declared floor")
    for key in ("min_prose_words", "prose_window_chars"):
        if not isinstance(works.get(key), int):
            raise RuntimeError(f"config/eval_integrity.yaml#works.{key} must be an integer (C12: no magic number)")
    return works


def works_config() -> dict[str, Any]:
    """The declared `works` block, so consumers share ONE reader (D-2646)."""
    return dict(_cfg())


def min_prose_words() -> int:
    """The declared stub floor in prose words."""
    return int(_cfg()["min_prose_words"])


def measure(path: Path | str, *, window: int | None = None, floor: int | None = None) -> dict[str, Any]:
    """Measure one converted file: `{prose_words, chars, coverage}` where coverage is `book` or `stub`.

    Args:
        path: the converted `.md` file.
        window: characters to read (config-first; a full 3 MB read ranks nothing better).
        floor: prose-word floor (config-first).

    Returns:
        A dict with the reading and the verdict. An unreadable file is a LOUD `stub` with
        `error` set, because "could not read" must never read as "a book".

    Raises:
        Nothing. I/O failure is reported in the returned dict (the caller decides), but it is
        never silently counted as coverage.
    """
    cfg = _cfg()
    read = int(window if window is not None else cfg["prose_window_chars"])
    limit = int(floor if floor is not None else cfg["min_prose_words"])
    p = Path(path)
    try:
        text = p.read_text(encoding="utf-8", errors="ignore")[:read]
    except OSError as exc:
        return {"path": str(p), "prose_words": 0, "chars": 0, "coverage": "stub", "error": f"{type(exc).__name__}: {exc}"}
    words = prose_word_count(text)
    return {
        "path": str(p),
        "prose_words": words,
        "chars": len(text),
        "floor": limit,
        "coverage": "book" if words >= limit else "stub",
    }


def is_stub(words: int, floor: int | None = None) -> bool:
    """True when a prose-word reading is below the declared floor."""
    return words < int(floor if floor is not None else min_prose_words())


def _selftest() -> int:
    """Known-answer controls: a zero-prose file is a stub, a real book is not, and absence is LOUD."""
    import tempfile

    ok = 0
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        stub = root / "stub.md"
        stub.write_text("# Title\n\n<!-- image -->\n\n| a | b |\n|---|---|\n| 1 | 2 |\n", encoding="utf-8")
        m = measure(stub)
        assert m["coverage"] == "stub", m
        ok += 1
        book = root / "book.md"
        book.write_text("word " * 500, encoding="utf-8")
        assert measure(book)["coverage"] == "book"
        ok += 1
        missing = root / "nope.md"
        assert measure(missing)["coverage"] == "stub" and "error" in measure(missing)
        ok += 1
        assert is_stub(199) and not is_stub(min_prose_words())
        ok += 1
    print(f"ok coverage selftest: {ok}/4 (image/table-only file is a stub, 500-word file is a book, "
          f"unreadable file is a LOUD stub, floor boundary is exact)")
    return 0


if __name__ == "__main__":
    raise SystemExit(_selftest())
