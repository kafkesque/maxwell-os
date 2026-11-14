#!/usr/bin/env python3
"""Build the human annotation worksheet for the T-383 gold set.

WHY THIS EXISTS: the frame (governance/evidence/T383_GOLD_FRAME_20261114.json) and the packet
(*.jsonl) are MACHINE formats keyed on segment ids; a person cannot annotate from them, and the
packet inlines every segment (one cluster has 617). This script applies the frame's OWN declared
READ_DEPTH - whole cluster for bands 2 / 3-5 / 6-20, and anchor + 9 further segments (smallest
segment_id first) for 21+ - and emits ONE markdown file a person fills in by hand.

The output IS the answer sheet: the annotator adds lines beginning with "- " under each
"YOUR ANSWER" marker and saves the same file. Nothing above the marker is to be edited.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Iterable

def _repo_root(start: Path) -> Path:
    """Walk up to the directory that owns config/pipeline_config.yaml.

    A fixed parents[N] breaks silently the moment the script moves house (it did), and a broken
    path reads as 'file not found' rather than as a wrong constant. Anchor on a real file instead.
    """
    for cand in (start, *start.parents):
        if (cand / "config/pipeline_config.yaml").exists():
            return cand
    raise SystemExit(f"repo root not found above {start}")


REPO = _repo_root(Path(__file__).resolve().parent)
PACKET = REPO / "governance/evidence/T383_ANNOTATION_PACKET_20261114.jsonl"
OUT = REPO / "governance/evidence/T383_GOLD_LABELS_20261114.md"

BIG_BAND_READ = 10      # anchor + 9 further segments, per the frame's annotation_protocol
TEXT_CAP = 4000         # characters per segment shown; longer text is marked, never silently cut


def read_rows(path: Path) -> list[dict]:
    """Load the packet, one JSON object per line."""
    rows: list[dict] = []
    with path.open(encoding="utf-8") as f:
        for line in f:
            if line.strip():
                rows.append(json.loads(line))
    return rows


def choose_segments(row: dict) -> tuple[list[dict], str]:
    """Apply the frame's declared read depth; return the segments to show and the rule used."""
    segs: list[dict] = list(row.get("segments") or [])
    size = int(row.get("size") or len(segs))
    if size < 21:
        return segs, "whole cluster"
    anchor_ids = set(((row.get("anchor") or {}).get("segment_id"),))
    anchor = [s for s in segs if s.get("segment_id") in anchor_ids]
    ordered = sorted(segs, key=lambda s: str(s.get("segment_id")))
    rest = [s for s in ordered if s.get("segment_id") not in anchor_ids][: BIG_BAND_READ - len(anchor)]
    return (anchor or ordered[:1]) + rest, "anchor + 9 further segments, smallest segment_id first"


def body(text: str) -> str:
    """Segment text, whitespace-normalised, capped and visibly marked if long."""
    flat = " ".join(str(text or "").split())
    if len(flat) > TEXT_CAP:
        return flat[:TEXT_CAP] + f" … [TRUNCATED FOR DISPLAY at {TEXT_CAP} chars - this is the DISPLAY cap, not the source]"
    return flat


def header(n_rows: int) -> str:
    """The instructions a person reads once, before row 1."""
    return f"""# Annotation worksheet - Maxwell OS S2 gold set (T-383)

**You are the measuring instrument. Your job is to write down what each passage actually teaches.**

There are **{n_rows} rows**. Each row is a bundle of passages that the pipeline grouped together. Read the
passages, then write the principles those passages genuinely teach. Someone else (the machine) extracted its
own answer for the same passages separately, and your answers will be compared against it to produce the first
real precision and recall numbers this project has ever had.

**FOUR RULES - please follow them exactly:**

1. **Stay blind.** Do not open `knowledge pipeline/stage2_extract/corpus-pass-20261112/checkpoint.jsonl` while
   annotating. If you see the machine's answer first, the comparison becomes worthless.
2. **Only add lines beginning with `- ` under a `YOUR ANSWER` marker.** Do not edit anything else in this file.
3. **One principle per line.** Keep each line short: a name, then a dash, then a one-sentence claim.
   Example: `- Loss aversion — people weigh an identical loss more heavily than an identical gain.`
4. **If the passages teach nothing worth keeping, write `- NONE`.** That is a real and useful answer; it is how
   we learn that the machine is inventing principles where none exist.

**How to save:** this file IS your answer sheet. Fill it in and save it in place, overwriting it:
`governance/evidence/T383_GOLD_LABELS_20261114.md`

**How long, honestly:** about **2.5-3 hours** in total, because four of the rows carry a lot of text. You may stop
after any row and come back later; each row stands alone and nothing is lost.

**A shorter first sitting, if you want a signal today:** do the **23 rows in band `2`** only (they are marked
`band 2` in the heading, and two passages each). That is roughly **50 minutes**, it is 58% of the frame, and it is
the band where the duplicate-passage problem lives - so it answers the most important question first. Tell me when
those 23 are done and I will score that band; the rest can follow whenever you have time.

**What the fields mean:**
- `cluster_XXXXX` - the machine's internal id for this bundle. Do not change it; it is how your answers are matched.
- `band` - how many passages are in the bundle: `2`, `3-5`, `6-20`, or `21+`.
- `single-source` or `convergent` - whether the machine believes these passages came from one book or from two or
  more. **This is exactly the claim under test**, so treat it as a label you are checking, not a fact you should
  believe. The set deliberately contains both kinds.
- For `21+` bundles you are shown **10 passages only** (the anchor plus 9), because reading 617 is not a human
  task. Your answer for those rows is therefore a sample, and I will report it as an UPPER bound on recall, never
  as a plain score.

---
"""


def row_block(i: int, total: int, row: dict) -> str:
    """One row: identity, the passages at the declared depth, and the blank answer marker."""
    segs, rule = choose_segments(row)
    anchor = row.get("anchor") or {}
    lines = [
        f"## ROW {i:02d} / {total}  ·  `{row['cluster_id']}`",
        "",
        f"**Band {row.get('band')}** · bundle of **{row.get('size')}** passages · "
        f"showing **{len(segs)}** ({rule}) · "
        + ("**convergent** (machine claims 2+ books)" if row.get("is_convergent") else "**single-source** (one book)"),
        "",
    ]
    excerpt = " ".join(str(anchor.get("excerpt") or "").split())
    if excerpt:
        lines += [f"> **Anchor excerpt** (this identifies the row, not an instruction): “{excerpt[:300]}…”", ""]
    for j, seg in enumerate(segs, 1):
        book = str(seg.get("source_book") or "unknown source")
        section = str(seg.get("section") or "").strip()
        head = f"**[{j} of {len(segs)}]** *{book}*" + (f" — section: {section}" if section else "")
        lines += [head, "", body(seg.get("text", "")), ""]
    lines += [
        "**YOUR ANSWER** — write one principle per line, each starting with `- `. Write `- NONE` if there is nothing worth keeping.",
        "",
        "- ",
        "",
        "---",
        "",
    ]
    return "\n".join(lines)


def main() -> None:
    """Render the worksheet and report what was written."""
    rows = read_rows(PACKET)
    parts: Iterable[str] = [header(len(rows))]
    parts = list(parts)
    for i, row in enumerate(rows, 1):
        parts.append(row_block(i, len(rows), row))
    text = "\n".join(parts)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(text, encoding="utf-8")
    words = len(text.split())
    print(f"wrote {OUT.relative_to(REPO)}  {OUT.stat().st_size} bytes  ~{words} words to read")
    print(f"rows: {len(rows)}  bands: " + json.dumps(
        {b: sum(1 for r in rows if r.get('band') == b) for b in ('2', '3-5', '6-20', '21+')}))


if __name__ == "__main__":
    main()
