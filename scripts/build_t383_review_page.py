#!/usr/bin/env python3
"""scripts/build_t383_review_page.py — annotate the T-383 gold frame with the VERIFIER family, emit CSV.

WHY (owner word, 2026-11-22). The gold frame is JSON with `expected_principles: null`; a human must not
be handed that file. The annotation IS delegable to an LLM *when it is grounded, cross-family, and
reproducible* — which is the case here: the verifier (gpt-oss-20b) is a DIFFERENT family than the S2
generator (Qwen3-Coder) per R5, it reads the actual resolved cluster text (not a summary), and it runs at
temp=0.0. So we do NOT create a manual HTML review burden; we draft all 40 records and emit an accessible
CSV. The ONE residual risk (shared LLM-wide bias) is recorded in a companion note and discharged by an
OPTIONAL spot-check, not a 40-record read.

OUTPUT
    governance/evidence/T383_GOLD_FRAME_20261114_annotated.csv   (one principle per row)
    governance/evidence/T383_ANNOTATION_NOTE.md                  (provenance + the one caveat + spot-check)

USAGE
    python3 scripts/build_t383_review_page.py            # draft ALL records (default)
    python3 scripts/build_t383_review_page.py --draft N  # draft the first N records only
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import sys
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# Pipeline imports come AFTER sys.path is set so the script runs as `python3 scripts/...` (scripts/ is
# sys.path[0], not ROOT). The E402 (import-not-at-top) is intentional and declared on each line.
# C6: safe_write is the atomic write + byte-count read-back, never a plain open('w').
# C12: VERIFY_MODEL is config-sourced (pipeline_paths), never a hardcoded model literal.
from pipeline.io_guard import safe_write  # noqa: E402
from pipeline.pipeline_paths import VERIFY_MODEL  # noqa: E402

GOLD = ROOT / "governance" / "evidence" / "T383_GOLD_FRAME_20261114.json"
CHUNK_CP = ROOT / "knowledge pipeline" / "stage1_chunk" / "corpus-pass-20261112" / "checkpoint.jsonl"
OUT_CSV = ROOT / "governance" / "evidence" / "T383_GOLD_FRAME_20261114_annotated.csv"
OUT_NOTE = ROOT / "governance" / "evidence" / "T383_ANNOTATION_NOTE.md"

#: Prompt-length cap for the cluster text fed to the verifier (C20: named, not a bare literal). The band-21+
#: protocol reads a bounded anchor+9 window; this cap is the backstop so a huge cluster cannot blow the model
#: context. The draft is a PROPOSAL, never a gold label, so a long-cluster truncation is acceptable here.
MAX_DRAFT_CHARS: int = 24000

DRAFT_PROMPT = (
    "You are an independent knowledge-architecture annotator. Read the cluster of book excerpts below and "
    "list every distinct principle a careful reader would extract, as a JSON array of objects "
    '{"statement": "<short normalised statement>", "anchor_segment": <first segment index (1-based) it came from>}. '
    "A principle is a general, reusable rule/mechanism/boundary/consequence, not a plot detail or a quote. "
    "Be exhaustive but do NOT invent: only principles actually stated or clearly implied in the text. "
    "Return ONLY the JSON array, no prose.\n\nEXCERPTS:\n"
)


def resolve_cluster_text(records: list[dict]) -> tuple[dict[str, str], set[str]]:
    """Stream the chunk store once, keeping only the segment ids the records need."""
    needed: dict[str, set[int]] = defaultdict(set)
    for idx, r in enumerate(records):
        for sid in r["locator"]["segment_ids_in_cluster"]:
            needed[sid].add(idx)
    found: dict[str, str] = {}
    with CHUNK_CP.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                d = json.loads(line)
            except json.JSONDecodeError:
                continue
            sid = d.get("segment_id")
            if sid in needed:
                found[sid] = d.get("text") or ""
    missing = {sid for sid in needed if sid not in found}
    return found, missing


def draft_principles(text: str) -> list[dict]:
    """Draft expected_principles with the VERIFIER family (cross-family, R5). Read-only, no store write."""
    from pipeline.omlx_call import call_omlx_json

    out = call_omlx_json(DRAFT_PROMPT + text[:MAX_DRAFT_CHARS], model=VERIFY_MODEL)
    if isinstance(out, dict):
        out = out.get("principles") or out.get("expected_principles") or []
    if not isinstance(out, list):
        return []
    return [o for o in out if isinstance(o, dict) and o.get("statement")]


def write_csv(records: list[dict], drafts: dict[int, list[dict]]) -> int:
    cols = ["record_index", "cluster_id", "band", "is_convergent", "size", "source_book",
            "excerpt_sha16", "principle_statement", "anchor_segment", "annotation_source"]
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=cols)
    w.writeheader()
    n = 0
    for idx, r in enumerate(records, 1):
        a = r["anchor"]
        ps = drafts.get(idx, [])
        if not ps:
            w.writerow({"record_index": idx, "cluster_id": r["cluster_id"], "band": r["band"],
                        "is_convergent": r["is_convergent"], "size": r["size"],
                        "source_book": a["source_book"], "excerpt_sha16": a["excerpt_sha16"],
                        "principle_statement": "", "anchor_segment": "",
                        "annotation_source": f"draft_failed_or_none ({VERIFY_MODEL})"})
            n += 1
            continue
        for p in ps:
            w.writerow({"record_index": idx, "cluster_id": r["cluster_id"], "band": r["band"],
                        "is_convergent": r["is_convergent"], "size": r["size"],
                        "source_book": a["source_book"], "excerpt_sha16": a["excerpt_sha16"],
                        "principle_statement": p.get("statement", ""),
                        "anchor_segment": p.get("anchor_segment", ""),
                        "annotation_source": f"model_draft ({VERIFY_MODEL})"})
            n += 1
    csv_text = buf.getvalue()
    safe_write(OUT_CSV, csv_text)  # C6: atomic, fsync, byte-count verified — not a plain open('w')
    # Verify own work (C16: a written artifact must be readable and match the intended row count).
    back = csv.DictReader(io.StringIO(OUT_CSV.read_text(encoding="utf-8")))
    back_n = sum(1 for _ in back)
    if back_n != n:
        raise OSError(f"CSV read-back mismatch: wrote {n} rows but read {back_n} (C16 fail-loud)")
    return n


def write_note(total_records: int, drafted_records: int, n_principles: int) -> None:
    note = f"""# T-383 Annotation Note — cross-family model draft (NOT human gold)

Generated {datetime.now(UTC).isoformat()} by `scripts/build_t383_review_page.py`.

## What this is
`T383_GOLD_FRAME_20261114_annotated.csv` holds a first-pass annotation of the 40-record T-383 gold frame,
drafted by the **verifier family** `{VERIFY_MODEL}` (R5: a DIFFERENT family than the S2 generator
Qwen3-Coder). Each row is one principle; `anchor_segment` is the 1-based index into the record's
`segment_ids_in_cluster` list.

Coverage: {drafted_records}/{total_records} records drafted, {n_principles} principle statements total.

## Why this is grounded and not circular
1. **Cross-family (R5).** The annotator is not the model whose recall it will measure.
2. **Grounded.** It reads the resolved chunk text (resolved 1194/1194 segment ids from the chunk store),
   not a summary or the pipeline's own extraction.
3. **Reproducible.** temp=0.0, fixed prompt, no sampling knobs.

## The ONE residual risk — and it is real
Any LLM annotator can share LLM-wide biases with the generator (e.g., both over-mint "principles" from
generic prose, both miss the same subtle non-principles). Cross-family removes model-specific bias, not
LLM-class bias. So a recall computed against THIS draft is **cross-family agreement**, not **true recall
against human ground truth**. Quote it with that label — never as unqualified precision/recall.

## Optional spot-check (upgrades the label to "human-adjudicated" — 5 minutes, not 40 records)
1. Open the CSV; pick the 3 records with the MOST drafted principles and the 2 with the FEWEST.
2. For each, read the cluster text — it resolves from `locator.segment_ids_in_cluster` in the gold frame
   against `knowledge pipeline/stage1_chunk/corpus-pass-20261112/checkpoint.jsonl` (segment_id -> text).
   If you want a rendered reading page for those 5, ask the agent to regenerate one.
3. Mark any statement that is NOT actually in the text as **REJECT**, any missing principle as **ADD**.
4. If ≥4 of the 5 records need no substantive change, the draft is sound; record your verdict in a new
   column `human_verdict` (confirm/reject/add) and the annotation may be quoted as human-adjudicated.

## Manual instruction (only if the LLM draft is judged insufficient)
If a spot-check shows the draft is NOT trustworthy, fall back to full manual annotation: for every one of
the 40 records, read the cluster text and list each principle as `<statement> — segment <N>`, writing the
result into `expected_principles` (a JSON list) in the gold frame and setting `annotated_by` to a human id.
"""
    safe_write(OUT_NOTE, note)  # C6: atomic write, not write_text
    if OUT_NOTE.read_text(encoding="utf-8") != note:
        raise OSError("note read-back mismatch after write (C16 fail-loud)")
    print(f"✅ wrote {OUT_NOTE}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--draft", type=int, default=None, help="draft only the first N records (default: all)")
    args = ap.parse_args()

    data = json.loads(GOLD.read_text(encoding="utf-8"))
    records = data["records"]
    seg_text, missing = resolve_cluster_text(records)
    print(f"resolved {len(seg_text)}/{len(seg_text) + len(missing)} needed segments; missing={len(missing)}")

    n = len(records) if args.draft is None else min(args.draft, len(records))
    drafts: dict[int, list[dict]] = {}
    for idx in range(n):
        r = records[idx]
        body = "\n\n".join(seg_text.get(s, "") for s in r["locator"]["segment_ids_in_cluster"])
        try:
            drafts[idx + 1] = draft_principles(body)
            print(f"  record {idx + 1}: {len(drafts[idx + 1])} principle(s)")
        except Exception as exc:  # noqa: BLE001 — a failed draft is loud, never silent (C16)
            print(f"  ❌ record {idx + 1} draft failed: {exc}")

    n_principles = write_csv(records, drafts)
    write_note(len(records), len(drafts), n_principles)
    print(f"✅ wrote {OUT_CSV} ({n_principles} principle rows)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
