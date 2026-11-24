#!/usr/bin/env python3
"""scripts/split_annotator_chunks.py — cut ALL_40_BUNDLES.txt into WIRE-SIZED chunks for a free-tier fan-out.

WHY THIS EXISTS (MEASURED 2026-11-24). The S2 gold-set annotations must be produced by the free rungs, and the
free rungs are CHUNK-BOUND, not context-bound: `config/escalation_policy.yaml#free_quota.groq` reads
`binding_constraint: 8,000 TPM` (200,000 tokens/day per MODEL). The 40-bundle file is 290,786 chars (~72k input
tokens), so ONE paste cannot reach a free child at all — the request is refused before the work starts. The packs
built for the hosted chats (PACK_1..3, ~25k tokens each) are the right shape for a 200k-context hosted model and the
wrong shape for an 8k-TPM rung.

WHAT IT EMITS. Files of at most `--chars` characters, each carrying the SAME instruction header, each holding whole
BUNDLE blocks only (never a cut bundle — a truncated passage is a fabricated quote waiting to happen), plus a
one-line package note telling the child to answer only the bundles it received. Every bundle appears exactly once;
the manifest records the bundle ids per chunk so the answer join is checkable rather than hopeful.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pipeline.io_guard import safe_write  # noqa: E402, I001 - C6: crash-safe write is the repo's ONE writer rule

HEADER_END = re.compile(r"^BUNDLE\s+(\d+)\s+OF\s+\d+\s+cluster_id:\s*(\S+)", re.M)

PACKAGE_NOTE = """
--- PACKAGE NOTE (read this, then ignore it) ---
This is ONE CHUNK of a larger set. Answer ONLY the {n} BUNDLE(S) present above, in the order they appear.
Return ONE JSON object per bundle, ONE OBJECT PER LINE, and nothing else - no prose, no markdown fence.
Each object: {{"cluster_id": "<the id printed for that bundle>", "none": <true|false>, "principles": [...]}}
with an empty list and "none": true when the passages teach no general principle.
--- END PACKAGE NOTE ---
"""


def split(path: Path, chars: int) -> tuple[str, list[tuple[str, str]]]:
    """Return (instruction header, [(cluster_id, bundle_block_text)]) from the combined bundles file."""
    text = path.read_text(encoding="utf-8")
    first = HEADER_END.search(text)
    if first is None:
        raise SystemExit(f"split_annotator_chunks: no BUNDLE heading in {path} - not a bundle file")
    header = text[: first.start()]
    blocks: list[tuple[str, str]] = []
    matches = list(HEADER_END.finditer(text))
    for i, m in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        blocks.append((m.group(2), text[m.start():end].rstrip() + "\n"))
    return header, blocks


def main(argv: list[str] | None = None) -> int:
    """Cut the bundle file into wire-sized chunks and write a manifest beside them."""
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--from", dest="src", required=True, help="the combined ALL_40_BUNDLES.txt")
    ap.add_argument("--out", required=True, help="output directory (MUST be outside this repository)")
    ap.add_argument("--chars", type=int, required=True, help="maximum characters per chunk (the wire's budget)")
    ap.add_argument("--prefix", default="chunk", help="chunk file name prefix")
    args = ap.parse_args(argv)

    src = Path(args.src).resolve()
    out = Path(args.out).resolve()
    root = Path(__file__).resolve().parent.parent
    if out == root or root in out.parents:
        print(f"REFUSED: --out {out} is INSIDE the repository - a free child's stage must not carry the tree")
        return 2
    header, blocks = split(src, args.chars)
    out.mkdir(parents=True, exist_ok=True)

    chunks: list[dict] = []
    current: list[tuple[str, str]] = []
    size = len(header) + len(PACKAGE_NOTE)
    for cid, body in blocks:
        if current and size + len(body) > args.chars:
            chunks.append({"ids": [c for c, _ in current], "text": [t for _, t in current]})
            current, size = [], len(header) + len(PACKAGE_NOTE)
        current.append((cid, body))
        size += len(body)
    if current:
        chunks.append({"ids": [c for c, _ in current], "text": [t for _, t in current]})

    manifest: list[dict] = []
    for i, chunk in enumerate(chunks, start=1):
        name = f"{args.prefix}_{i:02d}.txt"
        body = header + PACKAGE_NOTE.format(n=len(chunk["ids"])) + "\n" + "\n".join(chunk["text"])
        safe_write(out / name, body)
        manifest.append({"file": name, "chars": len(body), "bundles": chunk["ids"]})
    safe_write(out / f"{args.prefix}_manifest.json",
               json.dumps({"source": str(src), "chars_budget": args.chars, "chunks": manifest}, indent=2) + "\n")

    seen = [b for m in manifest for b in m["bundles"]]
    print(f"wrote {len(manifest)} chunk(s) to {out}; bundles {len(seen)} (unique {len(set(seen))}); "
          f"largest {max(m['chars'] for m in manifest)} chars")
    if len(seen) != len(set(seen)):
        print("FAULT: a bundle appears in more than one chunk")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
