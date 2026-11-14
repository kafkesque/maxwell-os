#!/usr/bin/env python3
"""Render the 40 annotator bundles as READY-TO-PASTE files.

WHY THIS EXISTS: the master prompt was a TEMPLATE. Its BUNDLE block read `<CLUSTER_ID>` and
`<PASSAGE BLOCK>`, so a model asked to annotate it correctly replied that there was nothing to
annotate, and a second model refused on C3 grounds. Both responses were right; the file was wrong.
A prompt that has to be assembled by hand is an instruction a model cannot follow.

WHAT IT EMITS: one self-contained markdown file per bundle, carrying the full rules AND the real
passages at the frame's declared read depth, so the whole file can be copied and pasted unedited.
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
OUTDIR = REPO / "governance/evidence/annotator_bundles"
BIG_BAND_READ = 10
TEXT_CAP = 4000

RULES = """You are an expert analyst building an **answer key**. Your output will be used to measure a separate extraction system, so accuracy matters more than completeness: a wrong principle is worse than a missing one.

Read the PASSAGES at the end of this message. Write down the principles those passages actually teach — the general, transferable claims an experienced practitioner would take away and reuse. For each principle, quote the exact sentence(s) from the passages that state or support it.

SIX RULES:

1. GROUND EVERY PRINCIPLE IN A VERBATIM QUOTE. The `quote` field must be copied character-for-character from the passages, 10-40 words, no paraphrasing, no combining two passages. If you cannot quote it, you did not find it: drop the principle. A machine will check every quote against the source text and count a miss as a fabrication.
2. A PRINCIPLE IS GENERAL, NOT A FACT. "Hannibal crossed the Alps in 218 BC" is a fact. "A smaller force can beat a larger one by making the larger one's own momentum the trap" is a principle. Exclude dates, names, statistics, plot, definitions of jargon, and any description of what a document is ABOUT rather than what it teaches.
3. NO ABSTRACTION INFLATION. Do not widen a specific observation into a universal law. Keep the scope the passage claims.
4. NONE IS VALID AND EXPECTED. If the passages are front matter, a table of contents, references, boilerplate, or prose with no transferable claim, return "principles": [] and "none": true. Guessing corrupts the measurement.
5. NO CROSS-PASSAGE SYNTHESIS. Write principles per passage, then remove duplicates. Do not invent a grand principle that no single passage states.
6. OUTPUT JSON ONLY. No preface, no commentary, no markdown fences. Exactly this shape:

{"cluster_id":"<the id given below>","none":false,"principles":[{"name":"short label, 2-6 words","claim":"one sentence stating the principle","quote":"verbatim sentence(s) copied from the passages","passage_index":1}]}

CALIBRATION:
- REJECT (fact): {"name":"Cannae","claim":"Hannibal won at Cannae in 216 BC","quote":"..."}
- ACCEPT (principle): {"name":"Design over decision","claim":"A strategist often constructs a novel response rather than choosing among given options, so strategy work resembles design more than selection.","quote":"many effective strategies are more designs than decisions","passage_index":2}
- ACCEPT (nothing to extract): {"cluster_id":"...","none":true,"principles":[]}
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


def render(i: int, total: int, row: dict) -> str:
    """One bundle file: a header a human reads once, the rules, then the real passages."""
    segs = choose_segments(row)
    band = row.get("band")
    head = [
        f"# BUNDLE {i:02d} / {total} — `{row['cluster_id']}`  (band {band})",
        "",
        "**How to use this file: copy everything below the line and paste it into the model. Change nothing.**",
        "Do not paste this header. The model will answer with JSON; save that JSON as",
        f"`out/{row['cluster_id']}.json`.",
        "",
        f"{'**DO THIS ONE FIRST** — band 2 is the highest-value band.' if band == '2' else 'Higher band: more passages to read, so these can wait.'}",
        "",
        "---",
        "",
        RULES,
        "",
        "---",
        "",
        "PASSAGES",
        "",
        f"cluster_id: {row['cluster_id']}",
        f"band: {band}",
        f"number of passages below: {len(segs)}",
        "",
    ]
    body = []
    for j, seg in enumerate(segs, 1):
        book = str(seg.get("source_book") or "unknown source")
        section = str(seg.get("section") or "").strip()
        body += [f"[PASSAGE {j}] source: {book}" + (f"  |  section: {section}" if section else ""), flat(seg.get("text", "")), ""]
    tail = [
        "---",
        "",
        "Return ONLY the JSON object described in rule 6. Nothing else.",
    ]
    return "\n".join(head + body + tail)


def main() -> None:
    """Render all bundles and report the file list."""
    rows = read_packet(PACKET)
    OUTDIR.mkdir(parents=True, exist_ok=True)
    for i, row in enumerate(rows, 1):
        band = row.get("band")
        name = f"row_{i:02d}_{row['cluster_id']}.md"
        path = OUTDIR / name
        path.write_text(render(i, len(rows), row), encoding="utf-8")
    sizes = sorted(p.stat().st_size for p in OUTDIR.glob("*.md"))
    print(f"wrote {len(rows)} bundle files to {OUTDIR.relative_to(REPO)}")
    print(f"smallest {sizes[0]} bytes | median {sizes[len(sizes)//2]} | largest {sizes[-1]}")
    band2 = [r for r in rows if r.get("band") == "2"]
    print(f"band-2 bundles (do these first): {len(band2)}")


if __name__ == "__main__":
    main()
