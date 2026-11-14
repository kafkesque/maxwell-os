#!/usr/bin/env python3
"""Render the 40 annotator bundles as PLAIN-TEXT files that attach to any chat UI.

WHY THIS REPLACES THE .md VERSION: the .md bundles could not be attached to Claude / ChatGPT / Kimi,
and the owner's workflow is "attach the file, ask the model". A deliverable that cannot be uploaded is
not a deliverable. Plain .txt attaches everywhere, needs no preview, and survives copy-paste.

TWO OUTPUTS, because both are needed:
  annotator_bundles_txt/ALL_40_BUNDLES.txt   - attach ONCE, get all 40 answers
  annotator_bundles_txt/bundle_NN_<id>.txt   - one bundle, for a retry or a second opinion

Every file is self-contained: the task, the six rules, the output format, and the real passages. Nothing
to assemble by hand.
"""
from __future__ import annotations

import json
from pathlib import Path

REPO_START = Path(__file__).resolve().parent


def _repo_root(start: Path) -> Path:
    """Walk up to the directory that owns config/pipeline_config.yaml."""
    for cand in (start, *start.parents):
        if (cand / "config/pipeline_config.yaml").exists():
            return cand
    raise SystemExit(f"repo root not found above {start}")


REPO = _repo_root(REPO_START)
PACKET = REPO / "governance/evidence/T383_ANNOTATION_PACKET_20261114.jsonl"
OUTDIR = REPO / "governance/evidence/annotator_bundles_txt"
BIG_BAND_READ = 10
TEXT_CAP = 4000

TASK = """TASK AND INSTRUCTIONS - read all of this file before answering.

You are an expert analyst building an answer key. Your output will measure a separate extraction
system, so accuracy matters more than completeness: a wrong principle is worse than a missing one.

Each BUNDLE below contains passages from one or more books. For each bundle, write down the principles
those passages actually teach - the general, transferable claims an experienced practitioner would take
away and reuse - and quote the exact sentence(s) that state or support each one.

SIX RULES

1. GROUND EVERY PRINCIPLE IN A VERBATIM QUOTE. The "quote" value must be copied character-for-character
   from the passages of THAT bundle, 10-40 words, no paraphrasing, no combining two passages. If you
   cannot quote it, you did not find it: drop the principle. A machine checks every quote against the
   source text and counts a miss as a fabrication.

2. A PRINCIPLE IS GENERAL, NOT A FACT. "Hannibal crossed the Alps in 218 BC" is a fact. "A smaller
   force can beat a larger one by making the larger one's own momentum the trap" is a principle.
   Exclude dates, names, statistics, plot, definitions of jargon, and any description of what a
   document is ABOUT rather than what it teaches.

3. NO ABSTRACTION INFLATION. Do not widen a specific observation into a universal law. Keep the scope
   the passage claims.

4. "NONE" IS VALID AND EXPECTED. If a bundle is front matter, a table of contents, references,
   boilerplate, or prose with no transferable claim, return "principles": [] and "none": true.
   Guessing corrupts the measurement.

5. NO CROSS-PASSAGE SYNTHESIS. Write principles per passage, then remove duplicates. Do not invent a
   grand principle that no single passage states.

6. OUTPUT FORMAT - JSON ONLY, ONE OBJECT PER BUNDLE, ONE OBJECT PER LINE. No preface, no commentary,
   no markdown fences, no blank lines inside an object. Exactly this shape:

{"cluster_id":"<the id printed above the bundle>","none":false,"principles":[{"name":"short label, 2-6 words","claim":"one sentence stating the principle","quote":"verbatim sentence(s) copied from the passages","passage_index":1}]}

CALIBRATION EXAMPLES (illustrations, not from these books)

  REJECT, it is a fact:
  {"name":"Cannae","claim":"Hannibal won at Cannae in 216 BC","quote":"..."}

  ACCEPT, it is a principle:
  {"name":"Design over decision","claim":"A strategist often constructs a novel response rather than
  choosing among given options, so strategy work resembles design more than selection.",
  "quote":"many effective strategies are more designs than decisions","passage_index":2}

  ACCEPT, there is nothing to extract:
  {"cluster_id":"cluster_00000","none":true,"principles":[]}

IF YOU RUN OUT OF ROOM: finish the bundle you are on, then stop and write one final line:
STOPPED_AFTER: <cluster_id>. Do not start a bundle you cannot finish.
"""


def read_packet(path: Path) -> list[dict]:
    """Load the annotation packet, one JSON object per line."""
    with path.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def choose_segments(row: dict) -> list[dict]:
    """Apply the frame's declared read depth: whole cluster, or anchor + 9 for 21+."""
    segs = list(row.get("segments") or [])
    if int(row.get("size") or len(segs)) < 21:
        return segs
    aid = (row.get("anchor") or {}).get("segment_id")
    anchor = [s for s in segs if s.get("segment_id") == aid]
    ordered = sorted(segs, key=lambda s: str(s.get("segment_id")))
    rest = [s for s in ordered if s.get("segment_id") != aid][: BIG_BAND_READ - len(anchor)]
    return (anchor or ordered[:1]) + rest


def flat(text: str) -> str:
    """Whitespace-normalised text, capped and visibly marked if long."""
    body = " ".join(str(text or "").split())
    if len(body) > TEXT_CAP:
        return body[:TEXT_CAP] + f" [...display truncated at {TEXT_CAP} chars]"
    return body


def bundle_block(i: int, total: int, row: dict) -> str:
    """One bundle: a delimiter, the id the model must echo, then the passages."""
    segs = choose_segments(row)
    lines = [
        "",
        "=" * 78,
        f"BUNDLE {i} OF {total}    cluster_id: {row['cluster_id']}    band: {row.get('band')}"
        f"    passages: {len(segs)}",
        "=" * 78,
        f"cluster_id to echo in your JSON: {row['cluster_id']}",
        "",
    ]
    for j, seg in enumerate(segs, 1):
        book = str(seg.get("source_book") or "unknown source")
        lines += [f"--- PASSAGE {j} --- source: {book}", flat(seg.get("text", "")), ""]
    return "\n".join(lines)


def main() -> None:
    """Write the combined file and one file per bundle, then report sizes."""
    rows = read_packet(PACKET)
    OUTDIR.mkdir(parents=True, exist_ok=True)
    parts = [TASK]
    for i, row in enumerate(rows, 1):
        block = bundle_block(i, len(rows), row)
        parts.append(block)
        single = TASK + block + f"\n\nReturn the JSON object for BUNDLE {i} only.\n"
        (OUTDIR / f"bundle_{i:02d}_{row['cluster_id']}.txt").write_text(single, encoding="utf-8")
    combined = "\n".join(parts) + "\n\nEND OF FILE. Return one JSON object per bundle, one per line.\n"
    (OUTDIR / "ALL_40_BUNDLES.txt").write_text(combined, encoding="utf-8")
    total_chars = sum(len(flat(s.get("text", ""))) for r in rows for s in choose_segments(r))
    print(f"wrote {len(rows)} bundle .txt files + ALL_40_BUNDLES.txt to {OUTDIR.relative_to(REPO)}")
    print(f"combined file: {(OUTDIR / 'ALL_40_BUNDLES.txt').stat().st_size:,} bytes "
          f"(~{(OUTDIR / 'ALL_40_BUNDLES.txt').stat().st_size // 4:,} tokens)")
    print(f"passage text shown: {total_chars:,} chars; bundles: {len(rows)}")


if __name__ == "__main__":
    main()
