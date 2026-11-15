#!/usr/bin/env python3
"""score_t391_sheet.py — READ-ONLY scorer for the owner's 24-bundle T-391 blind sheet.

WHY
  The sheet is the only human adjudication of "does this text carry a principle?" in the repo, and it is
  the recall half of the principle anchor (D-3491). It can be scored WITHOUT joining bundles to clusters,
  because the manifest carries the stratum of every bundle. That makes the first defensible statement about
  the SCRAMBLED class possible today.

WHAT IT REPORTS, AND WHAT IT REFUSES TO REPORT
  * per-stratum counts of Q1 (damaged) / Q2 (readable, no principle) / Q3 (has a principle)
  * a Wilson 95% interval per stratum, because n is 18 and 6 - a bare percentage would overstate precision
  * every invalid or ambiguous row, named (TWO_TICKS, INDETERMINATE_Q3) rather than silently coerced
  * NO corpus-wide share: the strata are 18/6 by design, not proportional (manifest `power`), so pooling
    them would invent a population ratio the sample cannot support (D-3273).

READ-ONLY. Reads the sheet, the manifest and the classification draft; writes one JSON.
"""
from __future__ import annotations

import collections
import csv
import io
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.lib import columns  # noqa: E402  (BUG-1480: the only sanctioned way to read a named column)

DIR = ROOT / "governance/evidence/t391_blind"
OUT = ROOT / "governance/evidence/T391_SHEET_SCORE_20261115.json"

#: Declared column specs. A prefix, resolved against the real header — an Excel round-trip may add
#: whitespace or re-case a column, and a missing one must fail loud rather than read as "no answer".
SHEET_COLUMNS: dict[str, str] = {
    "bundle": "bundle",
    "q1": "Q1_damaged_text*",
    "q2": "Q2_readable_but_no_principle*",
    "q3": "Q3_has_principle*",
    "quote": "principle_quote*",
    "confidence": "confidence_1to3",
}


def read_sheet(path: Path) -> list[dict]:
    """BOM/UTF-8 or cp1252: an Excel round-trip must not make a human's answers unreadable (BUG-1480)."""
    raw = path.read_bytes()
    try:
        text = raw.decode("utf-8-sig")
        enc = "utf-8-sig"
    except UnicodeDecodeError:
        text = raw.decode("cp1252")
        enc = "cp1252"
    reader = csv.DictReader(io.StringIO(text))
    rows = list(reader)
    resolved = columns.require(list(reader.fieldnames or []), SHEET_COLUMNS)
    for r in rows:
        r["_encoding"] = enc
        r["_col"] = resolved
    return rows


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """Wilson score interval — the right interval for a small binomial sample."""
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    s = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return (round((c - s) / d, 3), round((c + s) / d, 3))


def yn(v: str) -> str:
    """Normalise a tick: Y / N / UNRESOLVED (anything else, including '?')."""
    v = (v or "").strip().upper()
    return v if v in ("Y", "N") else "UNRESOLVED"


def main() -> int:
    sheet = read_sheet(DIR / "T391_ANSWER_SHEET.csv")
    manifest = json.loads((DIR / "T391_MANIFEST.json").read_text())
    stratum = manifest["stratum_of_bundle"]
    cls = {r["bundle"]: r for r in csv.DictReader(
        (ROOT / "governance/evidence/t391_q3_classification_draft_20261115.csv").open(encoding="utf-8-sig"))}

    rows = []
    for r in sheet:
        b = columns.cell(r, r["_col"]["bundle"])
        rows.append({
            "bundle": b,
            "stratum": stratum.get(b),
            "Q1": yn(columns.cell(r, r["_col"]["q1"])),
            "Q2": yn(columns.cell(r, r["_col"]["q2"])),
            "Q3": yn(columns.cell(r, r["_col"]["q3"])),
            "quote_words": len(columns.cell(r, r["_col"]["quote"]).split()),
            "confidence": columns.cell(r, r["_col"]["confidence"]).strip(),
            "category": (cls.get(b) or {}).get("category"),
            "status": (cls.get(b) or {}).get("status", "valid"),
        })

    per = collections.defaultdict(lambda: collections.Counter())
    for r in rows:
        s = r["stratum"]
        for k in ("Q1", "Q2", "Q3"):
            per[s][f"{k}_{r[k]}"] += 1
        per[s]["n"] += 1
        per[s]["quoted"] += 1 if r["quote_words"] else 0

    table = {}
    for s, c in per.items():
        n = c["n"]
        table[s] = {
            "n": n,
            "q1_damaged": c["Q1_Y"], "q2_no_principle": c["Q2_Y"], "q3_has_principle": c["Q3_Y"],
            "q3_unresolved": c["Q3_UNRESOLVED"],
            "rows_with_a_quote": c["quoted"],
            "q3_rate": round(c["Q3_Y"] / n, 3),
            "q3_rate_wilson95": wilson(c["Q3_Y"], n),
        }

    invalid = [r for r in rows if r["status"] != "valid"]
    payload = {
        "sample": "24 bundles, stratified 18 SCRAMBLED / 6 CLEAN by design (manifest `power`)",
        "no_pooled_rate_warning": "the strata are unequal by construction; a pooled share would invent a "
                                 "population ratio the sample cannot support (D-3273)",
        "encoding_read_as": sheet[0]["_encoding"] if sheet else None,
        "rows_total": len(rows),
        "rows_with_a_quote": sum(1 for r in rows if r["quote_words"]),
        "per_stratum": table,
        "invalid_or_ambiguous_rows": invalid,
        "category_counts": dict(collections.Counter(r["category"] for r in rows)),
        "rows": rows,
    }
    OUT.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"encoding read as: {payload['encoding_read_as']}")
    print(f"rows: {payload['rows_total']} | with a quote: {payload['rows_with_a_quote']} "
          f"(of which Q1/Q2 rows: {sum(1 for r in rows if r['quote_words'] and r['Q3']!='Y')})")
    print()
    for s, t in sorted(table.items()):
        print(f"{s:10} n={t['n']:2}  Q1_damaged={t['q1_damaged']}  Q2_no_principle={t['q2_no_principle']}  "
              f"Q3_has_principle={t['q3_has_principle']}  unresolved={t['q3_unresolved']}  "
              f"Q3 rate={t['q3_rate']:.2f} (95% CI {t['q3_rate_wilson95']})")
    print()
    print(f"invalid/ambiguous: {[ (r['bundle'], r['status']) for r in invalid ]}")
    print(f"categories: {payload['category_counts']}")
    print(f"wrote {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
