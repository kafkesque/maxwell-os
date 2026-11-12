#!/usr/bin/env python3
"""
stage1_chunk.py — Chunk Markdown into segments with SHA-256 exact dedup.
=========================================================================
Authority: CONSTITUTION.md §3 (Pipeline Stage 1)

Input:  .md files from Stage 0 checkpoint
Output: Segments with SHA-256 dedup, checkpoint at stage1_chunk.jsonl

Chunking strategy:
  1. Split on section boundaries (## headings)
  2. Further split large sections into ~300-word chunks with ~50-word overlap
  3. SHA-256 hash each chunk for exact dedup
  4. Skip boilerplate lines (headers, links, blank lines)

Usage:
    python3 pipeline/stage1_chunk.py
    python3 pipeline/stage1_chunk.py --book "some_book.md"
    python3 pipeline/stage1_chunk.py --chunk-size 400
"""

import argparse
import json
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pipeline.io_guard import safe_write
from pipeline.pipeline_paths import (
    CHECKPOINT_DIR,
    CHUNK_OVERLAP_WORDS,
    CHUNK_SIZE_WORDS,
    MIN_CHUNK_WORDS,
    S1_MIN_RETENTION_PCT,
    STAGE0_CHECKPOINT,
    STAGE1_CHECKPOINT,
)
from pipeline.stamp import (
    get_pipeline_commit,
    make_hash_id,
    stamp_record,
    write_stage_code_fingerprint,
)
from pipeline.text_cleaner import clean_markdown, normalize_paragraphs

# ── Constants (T1.1: de-hardcoded — sourced from pipeline_config.yaml) ────
# MIN_CHUNK_WORDS imported from pipeline_paths (config → pipeline.min_chunk_words)
SECTION_HEADING_RE = re.compile(r"^#{1,6}\s+")
SKIP_PATTERNS = [
    re.compile(r"^```"),           # code fence
    re.compile(r"^---"),           # horizontal rule
    re.compile(r"^!\[.*\]\(.*\)$"),  # image
    # P0.3 FIX: removed numbered-list pattern (contains real principles)
    # P0.1 FIX: removed blank-line pattern (handled by clean_line return "")
]
SKIP_WORDS = {"twitter", "x.com", "instagram", "facebook", "subscribe", "newsletter",
              "copyright", "disclaimer", "all rights reserved"}


def clean_line(line: str) -> str | None:
    """Clean a single line. Returns '' for blank lines (preserves paragraph boundary).
    Returns None for lines that should be skipped entirely."""
    stripped = line.strip()
    if not stripped:
        return ""                # P0.1 FIX: was return None. Preserves paragraph boundary.
    # P0.4: Removed min-length filter — preserve short aphorisms like "Price is a signal."
    for pattern in SKIP_PATTERNS:
        if pattern.match(stripped):
            return None
    # Skip lines with >30% skip words
    words = stripped.lower().split()
    if not words:
        return None
    skip_count = sum(1 for w in words if w in SKIP_WORDS)
    if skip_count > len(words) * 0.3:
        return None
    return stripped


def retention_reading(name: str, words_in: int, words_cleaned: int, words_normalized: int,
                      words_chunked: int, words_kept: int, skipped: int,
                      floor_pct: float = S1_MIN_RETENTION_PCT) -> tuple[float | None, str]:
    """One line per work: words in -> words kept, the share kept, and the DOMINANT loss named (BUG-1423).

    S1 used to report SUCCESS for a work that kept 1.4% of itself (250 words of 17,994) because nothing
    in the run compared what it read with what it wrote. This is a READING, never a refusal: a work that
    legitimately keeps little text (a picture book) must be SEEN and counted, not failed.

    The reading is a LADDER so the loss is attributable rather than merely noticed, and each rung is a
    SEPARATE remedy (measured 2026-11-12: of the 12 works under the floor, 4 lost it in clean_markdown,
    3 in normalize_paragraphs, 5 to dedup, 0 to sectioning):
      clean_markdown        - formatting artefacts and boilerplate stripped
      normalize_paragraphs  - short-paragraph merge/skip (a dictionary of short entries dies here)
      structure             - sectioning and the MIN_CHUNK_WORDS short-section drop
      dedup                 - one text, one segment set (the passage was already kept from another work)

    Returns (kept_pct or None, the line). None means there was no text to read - a reading, not a zero.
    CHUNK_OVERLAP_WORDS inflates the share ABOVE 100% by design (measured median 114.2%), so the
    comparison is one-sided: only a share BELOW the declared floor is flagged.
    """
    if words_in <= 0:
        return None, (f"     retention: NO TEXT READ ({words_kept} word(s) kept from an empty read)"
                      f" - a reading, not a failure")

    pct = 100.0 * words_kept / words_in
    loss_clean = max(words_in - words_cleaned, 0)
    loss_norm = max(words_cleaned - words_normalized, 0)
    loss_structure = max(words_normalized - words_chunked, 0)
    loss_dedup = max(words_chunked - words_kept, 0)
    biggest, cause = max((loss_clean, "clean_markdown"), (loss_norm, "normalize_paragraphs"),
                         (loss_structure, "structure"), (loss_dedup, "dedup"))
    cause = cause if biggest > 0 else "nothing"
    flag = f"  ⚠️ BELOW THE {floor_pct:.1f}% FLOOR ({cause})" if pct < floor_pct else ""
    return pct, (
        f"     retention: {words_in:,} in -> {words_kept:,} kept = {pct:.1f}%{flag}"
        f"  (loss: clean_markdown {loss_clean:,} | normalize {loss_norm:,} | structure {loss_structure:,}"
        f" | dedup {loss_dedup:,}; {skipped} duplicate chunk(s))"
    )


def chunk_text(text: str, chunk_size: int = CHUNK_SIZE_WORDS,
               overlap: int = CHUNK_OVERLAP_WORDS) -> list[str]:
    """Split text into overlapping chunks of approximately chunk_size words."""
    paragraphs = text.split("\n\n")
    # If only one paragraph (no \n\n found), use word-based sliding window
    if len(paragraphs) <= 1:
        words = text.split()
        if len(words) <= chunk_size:
            return [text] if len(words) >= MIN_CHUNK_WORDS else []
        chunks = []
        i = 0
        while i < len(words):
            chunk_words = words[i:i + chunk_size]
            chunks.append(" ".join(chunk_words))
            i += max(chunk_size - overlap, 1)
        return chunks
    chunks = []
    current_words: list[str] = []
    current_chars = 0

    for para in paragraphs:
        cleaned = clean_line(para)
        if cleaned is None:
            continue
        para_words = cleaned.split()
        if len(para_words) + len(current_words) > chunk_size and current_words:
            chunk_text = " ".join(current_words)
            chunks.append(chunk_text)
            # Keep overlap words
            if overlap > 0:
                overlap_words = current_words[-overlap:] if len(current_words) > overlap else current_words
                current_words = overlap_words[:]
            else:
                current_words = []
        current_words.extend(para_words)
        current_chars += len(cleaned)

    # Final chunk
    if len(current_words) >= MIN_CHUNK_WORDS:
        chunks.append(" ".join(current_words))

    return chunks


def split_on_headings(text: str) -> list[tuple[str, str, str]]:
    """Split markdown on headings. Preserves paragraph boundaries via blank lines.

    P0.2 FIX: Uses list-of-lists to preserve paragraph structure.
    Was: flat list that destroyed all paragraph boundaries before chunk_text().
    """
    lines = text.split("\n")
    sections = []
    current_heading = ""
    current_title = ""
    current_paras: list[list[str]] = [[]]  # paragraphs, each a list of lines

    def flush():
        paras = [" ".join(p) for p in current_paras if p]
        return "\n\n".join(paras)

    for line in lines:
        if SECTION_HEADING_RE.match(line):
            body = flush()
            if body:
                sections.append((current_heading, body, current_title))
            current_heading = line.strip()
            current_title = line.lstrip("#").strip()
            current_paras = [[]]
        else:
            cleaned = clean_line(line)
            if cleaned == "":
                if current_paras[-1]:       # blank line = new paragraph boundary
                    current_paras.append([])
            elif cleaned:
                current_paras[-1].append(cleaned)

    body = flush()
    if body:
        sections.append((current_heading, body, current_title))
    return sections


def load_stage0_md_files() -> list[dict]:
    """Load successfully converted .md files from Stage 0 checkpoint."""
    if not STAGE0_CHECKPOINT.exists():
        print("❌ Stage 0 checkpoint not found. Run stage0_convert.py first.")
        sys.exit(1)

    md_files = []
    with open(STAGE0_CHECKPOINT, encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if line:
                rec = json.loads(line)
                md_path = Path(rec.get("output_path", ""))
                if md_path.exists() and md_path.suffix == ".md":
                    md_files.append(rec)
    return md_files


def run_stage1(chunk_size: int = CHUNK_SIZE_WORDS,
               overlap: int = CHUNK_OVERLAP_WORDS,
               single_book: str = None,
               book_limit: int | None = None):
    """Run Stage 1: Chunk all .md files into segments."""
    import os as _os

    CHECKPOINT_DIR.mkdir(parents=True, exist_ok=True)

    # Resolve book limit from env if not explicitly set
    if book_limit is None:
        env_limit = _os.environ.get("MAXWELL_BOOK_LIMIT", "")
        book_limit = int(env_limit) if env_limit.isdigit() else None

    md_files = load_stage0_md_files()
    if single_book:
        md_files = [r for r in md_files if single_book in r.get("source_file", "")]
        if not md_files:
            print(f"❌ Book not found in Stage 0 output: {single_book}")
            sys.exit(1)

    if book_limit and book_limit < len(md_files):
        md_files = md_files[:book_limit]
        print(f"📝 Stage 1: Chunk — {len(md_files)} markdown files (limited from {len(load_stage0_md_files())})")
    else:
        print(f"📝 Stage 1: Chunk — {len(md_files)} markdown files")
    print(f"{'='*60}")

    seen_hashes: set[str] = set()
    all_segments: list[dict] = []
    total_chunks = 0
    skipped_chunks = 0
    #: BUG-1423: the works that kept less than the declared floor - a READING of the run, never a refusal.
    retention_floor = S1_MIN_RETENTION_PCT
    flagged: list[tuple[float, int, int, str]] = []

    pipeline_commit = get_pipeline_commit()

    for i, rec in enumerate(md_files, 1):
        md_path = Path(rec["output_path"])
        book_name = rec["source_file"]
        print(f"  [{i}/{len(md_files)}] {book_name}", end=" ")

        start = time.time()
        try:
            with open(md_path, encoding="utf-8") as f:
                raw_text = f.read()
        except Exception as e:
            print(f"→ ❌ Read error: {e}")
            continue

        words_in = len(raw_text.split())  # BUG-1423: what this work actually offered the stage

        # ── H1+H2+H3: Pre-processing quality (Phase 0.5) ──────────────
        # clean_markdown() strips formatting artifacts (bold, links, boilerplate)
        # normalize_paragraphs() produces 30-250 word single-topic paragraphs
        #: BUG-1423: the two cleaning steps are counted SEPARATELY because they are separate remedies -
        #: measured 2026-11-12, 4 of the 12 thinnest works lost their text in clean_markdown, 3 in
        #: normalize_paragraphs. One joined call could not tell an operator which knob to turn.
        cleaned_text = clean_markdown(raw_text)
        words_cleaned = len(cleaned_text.split())  # what survived clean_markdown alone
        clean_paragraphs = normalize_paragraphs(cleaned_text)
        text = '\n\n'.join(clean_paragraphs)
        words_normalized = len(text.split())  # what survived the short-paragraph merge/skip rule

        # Split on headings, then chunk each section
        sections = split_on_headings(text)
        book_chunks = []

        for heading, body, title in sections:
            if not body.strip():
                continue
            # For short sections, keep as single chunk
            body_words = body.split()
            if len(body_words) <= chunk_size:
                short_chunk = body.strip()
                if len(body_words) >= MIN_CHUNK_WORDS:
                    book_chunks.append((short_chunk, heading, title))
            else:
                # Split large sections into overlapping chunks
                for c in chunk_text(body, chunk_size=chunk_size, overlap=overlap):
                    book_chunks.append((c, heading, title))

        # Create segments with SHA-256 dedup
        #: BUG-1423: the ladder needs the two middle rungs - what sectioning kept, and which of that dedup took.
        words_chunked = sum(len(c.split()) for c, _h, _t in book_chunks)
        skipped_before = skipped_chunks
        book_segments = 0
        book_words_kept = 0
        for chunk_body, heading, title in book_chunks:
            segment_id = make_hash_id(chunk_body)
            if segment_id in seen_hashes:
                skipped_chunks += 1
                continue
            seen_hashes.add(segment_id)

            seg = {
                "segment_id": segment_id,
                "text": chunk_body,
                "source_book": book_name,
                "source_path": str(md_path),
                "section_title": title,
                "section_heading": heading,
                "word_count": len(chunk_body.split()),
            }
            seg = stamp_record(seg, gen_model="python")
            seg["pipeline_commit"] = pipeline_commit
            # parent_id: additive structural provenance (D-2709/D-2712). Pure
            # function of (section_heading, source_book) so segments in the same
            # section share a parent; empty heading -> book-root parent. Does NOT
            # affect segment_id or SHA-256 dedup (segment_id stays sha256(text)).
            seg["parent_id"] = make_hash_id(heading, book_name)
            all_segments.append(seg)
            book_segments += 1
            book_words_kept += seg["word_count"]

        elapsed = time.time() - start
        total_chunks += book_segments
        print(f"→ {book_segments} chunks ({elapsed:.1f}s)")
        #: BUG-1423: ONE printed line per work - what it offered, what survived, and where the rest went.
        kept_pct, reading = retention_reading(
            book_name, words_in, words_cleaned, words_normalized, words_chunked, book_words_kept,
            skipped_chunks - skipped_before, retention_floor,
        )
        print(reading)
        if kept_pct is not None and kept_pct < retention_floor:
            flagged.append((kept_pct, words_in, book_words_kept, book_name))

    # Write checkpoint
    safe_write(
        STAGE1_CHECKPOINT,
        "\n".join(json.dumps(s, ensure_ascii=False) for s in all_segments) + "\n",
    )
    write_stage_code_fingerprint(STAGE1_CHECKPOINT, "stage1")  # BUG-614: bind checkpoint to producing code

    # BUG-1423: the run-level reading. A work under the floor is NAMED here, worst first, and the stage
    # still succeeds - a thin work is a fact about the text, not a reason to refuse the run (C16: say it).
    if flagged:
        print(f"\n⚠️  RETENTION: {len(flagged)} of {len(md_files)} work(s) kept under the declared floor of "
              f"{retention_floor:.1f}% (config#stage1.min_retention_pct) - a READING, the stage does not refuse:")
        for pct, w_in, w_kept, name in sorted(flagged)[:10]:
            print(f"     {pct:5.1f}%  {w_in:>9,} words in -> {w_kept:>8,} kept  {name}")
        if len(flagged) > 10:
            print(f"     ... and {len(flagged) - 10} more (every work printed its own line above)")
    elif md_files:
        print(f"\n✅ RETENTION: every one of the {len(md_files)} work(s) kept at least the declared floor of "
              f"{retention_floor:.1f}%")

    # Summary
    unique_hashes = len(set(s["segment_id"] for s in all_segments))
    print(f"\n{'='*60}")
    print(f"✅ Total segments:  {len(all_segments)}")
    print(f"🔑 Unique hashes:   {unique_hashes}")
    print(f"🗑️  Duplicates:      {skipped_chunks}")
    print(f"📋 Checkpoint:      {STAGE1_CHECKPOINT}")


def main():
    parser = argparse.ArgumentParser(description="Stage 1: Chunk Markdown → Segments")
    parser.add_argument("--book", help="Process a single book (by source filename)")
    parser.add_argument("--chunk-size", type=int, default=CHUNK_SIZE_WORDS,
                        help=f"Target chunk size in words (default: {CHUNK_SIZE_WORDS})")
    parser.add_argument("--overlap", type=int, default=CHUNK_OVERLAP_WORDS,
                        help=f"Overlap in words (default: {CHUNK_OVERLAP_WORDS})")
    args = parser.parse_args()

    run_stage1(chunk_size=args.chunk_size, overlap=args.overlap, single_book=args.book)


if __name__ == "__main__":
    main()
