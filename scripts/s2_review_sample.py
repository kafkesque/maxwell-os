#!/usr/bin/env python3
"""scripts/s2_review_sample.py — an S2 artifact a HUMAN can read and check (D-3461/D-3464).

WHY THIS EXISTS. Every S2 instrument so far answers a MACHINE question (bars, pass^k, kappa). None answers the
owner's question - "are all the metadata properties and the text body actually working, can I look at them" -
because a scorecard reports shares, not sentences. This writes the other artifact: for a handful of records,
EVERY field with its declared type and its actual value, beside the SOURCE TEXT the record was extracted from,
so a reader can judge fidelity instead of trusting a rate.

IT CHECKS AGAINST THE DECLARED CONTRACT, NOT AGAINST WHAT HAPPENS TO BE PRESENT. The required fields, their
types and their minimum lengths come from `pipeline.stage2_schema._FB_REQUIRED_FIELDS`; the enums come from
`config/content_types.yaml` through that module (C12, never re-declared here). A census built from the records
would always agree with itself - the exact "a number read against the wrong thing" shape BUG-260 names.

TWO OUTPUTS IN ONE FILE. A CENSUS over every record (so a defect visible only in the tail cannot hide behind a
green mean), and FULL RECORDS for the first N (so the prose can be read). Exit is non-zero when any check fails,
so this can be wired as a gate the day the owner wants one.

Usage:
    python3 scripts/s2_review_sample.py --checkpoint <s2 checkpoint.jsonl> --out <review.md> [--max 5]
    python3 scripts/s2_review_sample.py --checkpoint ... --no-source-text      # skip the 1 GB segment scan
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pipeline.io_guard import load_jsonl, safe_write  # noqa: E402
from pipeline.pipeline_paths import STAGE1_CHECKPOINT  # noqa: E402
from pipeline.stage2_schema import (  # noqa: E402
    _FB_REQUIRED_FIELDS,
    _VALID_CONTENT_TYPES,
    _VALID_EXTRACTION_TYPES,
    _VALID_ROUTES,
)

#: R14 provenance: a record without these cannot be re-derived or joined to its sources.
STAMP_FIELDS: tuple[str, ...] = ("schema_version", "gen_model", "pipeline_commit",
                                 "manifest_hash", "pipeline_run_id")
#: The prose a human actually reads. A record that carries keys but no sentences is a shell.
BODY_FIELDS: tuple[str, ...] = ("definition", "mechanism", "boundary", "consequence")
PROVENANCE_FIELDS: tuple[str, ...] = ("source_segments", "citation", "source_books")
#: A placeholder in a prose field is a silent hole wearing text (the D-2838 shape).
PLACEHOLDERS: tuple[str, ...] = ("none", "null", "n/a", "na", "-", "unknown", "tbd")


def _val(rec: dict[str, Any], key: str) -> Any:
    return rec.get(key)


def _text(rec: dict[str, Any], key: str) -> str:
    v = rec.get(key)
    return v.strip() if isinstance(v, str) else ""


def _is_present(rec: dict[str, Any], key: str) -> bool:
    v = rec.get(key)
    if isinstance(v, str):
        return bool(v.strip())
    if isinstance(v, (list, dict)):
        return bool(v)
    return v is not None


def census(records: list[dict[str, Any]]) -> dict[str, dict[str, int]]:
    """Per-field presence and emptiness over EVERY record, plus the declared fields even when absent."""
    keys: list[str] = sorted({k for r in records for k in r})
    for k in _FB_REQUIRED_FIELDS:
        if k not in keys:
            keys.append(k)
    out: dict[str, dict[str, int]] = {}
    for k in sorted(keys):
        present = sum(1 for r in records if _is_present(r, k))
        empty_str = sum(1 for r in records if isinstance(_val(r, k), str) and not _text(r, k))
        out[k] = {"present": present, "empty_string": empty_str, "total": len(records)}
    return out


def check(records: list[dict[str, Any]]) -> tuple[list[str], list[str]]:
    """(failures, warnings) against the DECLARED contract + R14 stamps + the prose floor."""
    fails: list[str] = []
    warns: list[str] = []
    if not records:
        return ["no records to review"], warns

    # 1. declared required fields: type + minimum length, exactly as the pipeline validator reads them.
    for field, (want, min_len) in _FB_REQUIRED_FIELDS.items():
        bad_type = [r.get("fb_id", "?") for r in records if not isinstance(r.get(field), want)]
        if bad_type:
            fails.append(f"field {field!r}: {len(bad_type)} record(s) are not {want.__name__} "
                         f"(e.g. {bad_type[:3]})")
        if want is str and min_len > 0:
            short = [r.get("fb_id", "?") for r in records
                     if isinstance(r.get(field), str) and len(_text(r, field)) < min_len]
            if short:
                fails.append(f"field {field!r}: {len(short)} record(s) shorter than the declared {min_len} "
                             f"char(s) (e.g. {short[:3]})")

    # 2. enums: membership, read from config through the schema module.
    for field, allowed in (("content_type", _VALID_CONTENT_TYPES), ("route", _VALID_ROUTES),
                           ("extraction_type", _VALID_EXTRACTION_TYPES)):
        outside = Counter(_text(r, field) for r in records if _text(r, field) not in allowed)
        if outside:
            fails.append(f"enum {field}: {sum(outside.values())} record(s) outside the declared set "
                         f"{sorted(allowed)}: {dict(outside)}")

    # 3. stamps (R14) and provenance: a record that cannot be traced is not really a record.
    for field in STAMP_FIELDS + PROVENANCE_FIELDS:
        missing = [r.get("fb_id", "?") for r in records if not _is_present(r, field)]
        if missing:
            fails.append(f"missing {field!r}: {len(missing)} record(s) (e.g. {missing[:3]})")

    # 4. the text body a human reads: present, not a placeholder, and not a one-word shell.
    for field in BODY_FIELDS:
        holes = [r.get("fb_id", "?") for r in records if not _text(r, field)]
        if holes:
            fails.append(f"body {field!r} EMPTY in {len(holes)} record(s) (e.g. {holes[:3]})")
        placeholders = [r.get("fb_id", "?") for r in records
                        if _text(r, field).lower() in PLACEHOLDERS]
        if placeholders:
            fails.append(f"body {field!r} carries a PLACEHOLDER in {len(placeholders)} record(s) "
                         f"(e.g. {placeholders[:3]})")
        thin = [r.get("fb_id", "?") for r in records if 0 < len(_text(r, field)) < 20]
        if thin:
            warns.append(f"body {field!r} shorter than 20 chars in {len(thin)} record(s) (e.g. {thin[:3]})")

    # 5. identity.
    ids = [str(r.get("fb_id") or "") for r in records]
    if any(not i for i in ids):
        fails.append(f"fb_id absent in {sum(1 for i in ids if not i)} record(s)")
    dupes = {i: n for i, n in Counter(i for i in ids if i).items() if n > 1}
    if dupes:
        fails.append(f"duplicate fb_id: {len(dupes)} id(s) repeated (e.g. {list(dupes)[:3]})")

    # 6. the passages the record claims to rest on.
    no_ev = [r.get("fb_id", "?") for r in records if not (r.get("evidence_passages") or [])]
    if no_ev:
        warns.append(f"evidence_passages empty in {len(no_ev)} record(s) (e.g. {no_ev[:3]})")
    return fails, warns


def source_text(seg_ids: list[str]) -> dict[str, str]:
    """Stream the S1 checkpoint ONCE and keep only the segments these records name."""
    want = {str(s) for s in seg_ids if s}
    if not want or not STAGE1_CHECKPOINT.exists():
        return {}
    found: dict[str, str] = {}
    with open(STAGE1_CHECKPOINT, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or '"segment_id"' not in line:
                continue
            try:
                seg = json.loads(line)
            except json.JSONDecodeError:
                continue
            sid = str(seg.get("segment_id") or "")
            if sid in want:
                found[sid] = str(seg.get("text") or "")
                if len(found) == len(want):
                    break
    return found


def _fmt(value: Any) -> str:
    if isinstance(value, str):
        return value.strip() if value.strip() else "_(empty)_"
    if isinstance(value, (list, dict)):
        return "`" + json.dumps(value, ensure_ascii=False)[:600] + "`"
    return str(value)


def render(records: list[dict[str, Any]], path: Path, fails: list[str], warns: list[str],
           source: bool, max_full: int) -> str:
    cen = census(records)
    by_ct = Counter(_text(r, "content_type") for r in records)
    by_route = Counter(_text(r, "route") for r in records)
    by_arc = Counter(_text(r, "extraction_type") for r in records)
    conv = sum(1 for r in records if r.get("is_convergent"))
    gens = sorted({_text(r, "gen_model") for r in records})

    lines: list[str] = []
    lines.append("# S2 REVIEW SAMPLE — every declared field, its census, and the text it came from")
    lines.append("")
    lines.append(f"- **checkpoint**: `{path}`")
    lines.append(f"- **records**: {len(records)}")
    lines.append(f"- **generation arm(s)**: {gens}")
    lines.append(f"- **convergent**: {conv}/{len(records)} · **content_type**: {dict(by_ct)}")
    lines.append(f"- **route**: {dict(by_route)} · **extraction_type**: {dict(by_arc)}")
    lines.append(f"- **machine verdict**: {'✅ PASS' if not fails else '❌ FAIL'}"
                 f" ({len(fails)} failure(s), {len(warns)} warning(s))")
    lines.append("")
    lines.append("## 1. Field census — declared contract first, then whatever else the record carries")
    lines.append("")
    lines.append("| field | declared | present | empty string |")
    lines.append("|---|---|---|---|")
    for field, row in cen.items():
        declared = "required" if field in _FB_REQUIRED_FIELDS else (
            "stamp" if field in STAMP_FIELDS else (
                "provenance" if field in PROVENANCE_FIELDS else "aux"))
        lines.append(f"| `{field}` | {declared} | {row['present']}/{row['total']} | {row['empty_string']} |")
    lines.append("")
    if fails or warns:
        lines.append("## 2. Checks")
        lines.append("")
        for f in fails:
            lines.append(f"- ❌ {f}")
        for w in warns:
            lines.append(f"- ⚠️ {w}")
        lines.append("")
    else:
        lines.append("## 2. Checks")
        lines.append("")
        lines.append("- ✅ every declared required field present with its declared type and minimum length")
        lines.append("- ✅ every enum value inside its declared set (content_type, route, extraction_type)")
        lines.append("- ✅ every R14 stamp and every provenance field present")
        lines.append("- ✅ every prose field present, non-placeholder")
        lines.append("- ✅ every fb_id present and unique")
        lines.append("")

    seg_ids: list[str] = []
    for r in records[:max_full]:
        seg_ids.extend(str(s) for s in (r.get("source_segments") or []))
    texts = source_text(seg_ids) if source else {}

    lines.append(f"## 3. Full records — the first {min(max_full, len(records))}, every field")
    lines.append("")
    for i, rec in enumerate(records[:max_full], 1):
        lines.append(f"### {i}. {_text(rec, 'name') or '(no name)'}")
        lines.append("")
        lines.append(f"- **fb_id**: `{_text(rec, 'fb_id')}` · **content_type**: `{_text(rec, 'content_type')}`"
                     f" · **extraction_type**: `{_text(rec, 'extraction_type')}`"
                     f" · **is_convergent**: `{rec.get('is_convergent')}` · **route**: `{_text(rec, 'route')}`")
        lines.append(f"- **sources**: {rec.get('source_books')} · **diversity**: {rec.get('source_diversity')}"
                     f" · **cluster**: `{rec.get('source_cluster')}` (size {rec.get('cluster_size')},"
                     f" cohesion {rec.get('cluster_cohesion')})")
        lines.append("")
        for field in ("definition", "mechanism", "boundary", "consequence", "elaboration"):
            lines.append(f"**{field}** — {_fmt(rec.get(field))}")
            lines.append("")
        lines.append(f"**citation** — {_fmt(rec.get('citation'))}")
        lines.append("")
        lines.append("<details><summary>all remaining fields</summary>")
        lines.append("")
        for k in sorted(rec):
            if k in ("definition", "mechanism", "boundary", "consequence", "elaboration", "citation", "name"):
                continue
            lines.append(f"- `{k}`: {_fmt(rec.get(k))}")
        lines.append("")
        lines.append("</details>")
        lines.append("")
        if texts:
            lines.append("**source text this record was extracted from**")
            lines.append("")
            for sid in (rec.get("source_segments") or []):
                body = texts.get(str(sid), "")
                lines.append(f"- `{sid}` — {(body[:700] + '…') if len(body) > 700 else body or '_(segment not found)_'}")
            lines.append("")
        lines.append("---")
        lines.append("")
    lines.append("## 4. What this file does not claim")
    lines.append("")
    lines.append("It does not say the FBs are TRUE, well-formed *knowledge*, or non-duplicative across clusters —")
    lines.append("those are S4/S5 questions. It says the S2 contract is MET and shows the sentences, so a human")
    lines.append("can judge fidelity against the quoted source text.")
    lines.append("")
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--checkpoint", required=True, help="S2 checkpoint.jsonl to review")
    ap.add_argument("--out", required=True, help="markdown review file to write")
    ap.add_argument("--max", type=int, default=5, help="how many full records to render (default 5)")
    ap.add_argument("--no-source-text", action="store_true",
                    help="skip the S1 scan that quotes the source segments (saves ~40 s and 1 GB of reads)")
    args = ap.parse_args()

    path = Path(args.checkpoint)
    if not path.is_file():
        print(f"❌ no such checkpoint: {path}", file=sys.stderr)
        return 2
    records = load_jsonl(path, context="S2 review sample")
    fails, warns = check(records)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    safe_write(out, render(records, path, fails, warns, not args.no_source_text, args.max))
    print(f"s2_review_sample: {len(records)} record(s) -> {out} ({out.stat().st_size} bytes, verified)")
    for f in fails:
        print(f"  ❌ {f}")
    for w in warns:
        print(f"  ⚠️  {w}")
    print(f"s2_review_sample: {'PASS' if not fails else 'FAIL'}")
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())
