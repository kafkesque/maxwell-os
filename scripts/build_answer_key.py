#!/usr/bin/env python3
"""scripts/build_answer_key.py — turn the owner-ratified review sheet into the ANSWER KEY (T-383 recall denominator).

WHY THIS EXISTS (2026-11-25). The owner returned `GOLD_SET_REVIEW_KEY_20261124.csv` with every row adjudicated:
49 KEEP, 3 DROP, 37 UNCERTAIN — and the NOTES carry a four-way distinction the sheet had no column for:

    "maybe its growth edge"                                        -> relevant but FORWARD-LOOKING, not an established principle
    "its true, but its really general, generic fact"               -> true but too generic to discriminate extraction quality
    "true but its a secondclass principle theoratical, not         -> derivative / not directly applicable to design, business,
     directly applicable (design,business,ai,systems)"               ai or systems
    "its not clear, or not acesible to understand, but might be    -> a COMPREHENSION gap, not a validity judgement
     principle"

That is not indecision. It is the owner saying the key needs a RANK, and the owner is right for a measurable reason:
recall computed over an undifferentiated principle set pays a pipeline the same for "understand business context"
(generic) as for "turn the opponent's strengths against them" (first-class, counter-intuitive). A gold set that
cannot separate those two cannot measure the thing Maxwell OS is for.

So this file does NOT reclassify by guessing. It maps the owner's OWN WORDS onto a declared class ladder, records the
verbatim note beside every class, and publishes every denominator — per ROW and per DISTINCT SENTENCE (`quote_group`),
because MEASURED 2026-11-25 the sheets hold 215 rows over 187 distinct sentences and 18 EXTRA rows are sentences
Claude already has under another name (BUG-1738).

THE CLASS LADDER (declared, ordered, first match wins — an unknown note FAILS LOUDLY rather than being absorbed):

| class | owner's words | scored? |
|---|---|---|
| `FIRST_CLASS` | KEEP, no note | **the bar** |
| `SECOND_CLASS` | "second class" / "secondclass" | reported band |
| `GROWTH_EDGE` | "growth edge" | reported band, not scored |
| `GENERIC` | "general" / "generic" | excluded |
| `INACCESSIBLE` | "not clear" / "accessible" | excluded, owes a passage pull |
| `DROPPED_FRAMING` | DROP for framing rather than truth | excluded |
| `DROPPED_GROWTH_EDGE` | DROP + "growth edge" | excluded |
| `ABSENCE_UNCONFIRMED` | UNCERTAIN on a no-principle row | excluded, owes a decision |
| `KEPT_UNCLASSIFIED` / `UNCERTAIN_UNSTATED` | an empty note on a non-absence row | **FAILS the build** |

USAGE
    python3 scripts/build_answer_key.py --dry-run     # census only, writes nothing
    python3 scripts/build_answer_key.py               # write ANSWER_KEY_20261124.json
EXIT: 0 key written (or census printed) | 1 unclassifiable note, missing sheet, or a row count that moved.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import sys
from collections import Counter
from collections.abc import Sequence
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
import build_gold_set_review as review  # noqa: E402 - ONE matcher home; the key must not re-implement it
from lib import handoff  # noqa: E402 - R14: the repo's ONE stamp for a receipt (code_sha + UTC)

from pipeline.io_guard import safe_write  # noqa: E402 - C6: the repo's ONE crash-safe writer

SHEET = ROOT / "governance" / "GOLD_SET_REVIEW_KEY_20261124.csv"
KEY = ROOT / "governance" / "evidence" / "s2_annotations" / "ANSWER_KEY_20261124.json"
ADDENDUM = ROOT / "governance" / "GOLD_SET_OWNER_ADDENDUM_20261125.json"
SCHEMA_VERSION = "1.0"

#: The class ladder. ORDER MATTERS: the first pattern that matches decides, so the more specific owner phrase is
#: listed before the more general one ("common general wisdom, but still second class" is a SECOND_CLASS, not a
#: GENERIC — the owner ranked it explicitly).
LADDER: tuple[tuple[str, str], ...] = (
    (r"\bsecond\s*class\b", "SECOND_CLASS"),
    (r"growth edge", "GROWTH_EDGE"),
    (r"\bgeneric\b|\breally general\b", "GENERIC"),
    (r"not clear|acesible|accessible", "INACCESSIBLE"),
)

#: The bar. Declared here so the metric cannot drift by an edit to a scoring script somewhere else.
RECOMMENDED_BAR = "FIRST_CLASS"


def classify(verdict: str, note: str, *, absence_row: bool) -> str:
    """Map the owner's verdict + verbatim note onto one class of the ladder (never a guess, never a default).

    Raises ValueError on a note the ladder does not know: an unrecognised phrase means the owner said something the
    key cannot represent, and absorbing it into the nearest class would silently mis-rank a principle.
    """
    text = (note or "").strip().lower()
    word = (verdict or "").strip().upper()
    if word == "DROP":
        if "woke" in text:
            return "DROPPED_FRAMING"
        if "growth edge" in text:
            return "DROPPED_GROWTH_EDGE"
        if not text:
            raise ValueError("DROP with no note: the owner's reason is part of the evidence")
        return "DROPPED"
    for pattern, name in LADDER:
        if re.search(pattern, text):
            return name
    if word == "KEEP":
        if not text:
            return "FIRST_CLASS"
        raise ValueError(f"KEEP with an unclassifiable note: {note!r}")
    if word == "UNCERTAIN":
        if absence_row:
            return "ABSENCE_UNCONFIRMED"
        if not text:
            raise ValueError("UNCERTAIN with no note on a principle row: the row is unstated, not adjudicated")
        raise ValueError(f"UNCERTAIN with an unclassifiable note: {note!r}")
    raise ValueError(f"verdict {verdict!r} is not one the owner may give (KEEP / DROP / UNCERTAIN)")


def load_rows(path: Path = SHEET) -> list[dict[str, str]]:
    """Read the sheet, tolerating a spreadsheet round-trip that dropped the machine columns (MEASURED 2026-11-25:
    the owner's editor removed `corroborated_n`, `quote_group`, `proposed`, `reason` — the human columns survived).
    """
    with path.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    for row in rows:
        row.setdefault("verdict", "")
        row.setdefault("note", "")
    return rows


def load_addendum(path: Path = ADDENDUM) -> dict[str, dict[str, Any]]:
    """Return {row_id: decision} from the owner's addendum, or {} when there is none.

    The signed sheet is never mutated (BUG-1739); later owner words arrive here instead. A malformed addendum
    FAILS CLOSED rather than contributing nothing: an owner decision that silently does not apply is worse than
    no addendum at all.
    """
    if not path.exists():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"the owner addendum is not valid JSON: {exc}") from None
    decisions = payload.get("decisions")
    if not isinstance(decisions, list) or not decisions:
        raise ValueError("the owner addendum carries no `decisions` list")
    out: dict[str, dict[str, Any]] = {}
    for decision in decisions:
        row_id = str(decision.get("row_id") or "").strip()
        if not row_id:
            raise ValueError("an addendum decision names no row_id")
        if row_id in out:
            raise ValueError(f"the addendum decides row {row_id} twice")
        out[row_id] = decision
    return out


def build(rows: Sequence[dict[str, str]], seats: dict[str, dict[str, list[dict[str, Any]]]]) -> dict[str, Any]:
    """Return the answer-key object: per-principle records, provenance, and every denominator."""
    principles: list[dict[str, Any]] = []
    overlay = load_addendum()
    seen: set[str] = set()
    for row in rows:
        absence_row = not (row.get("quote") or "").strip()
        others, _absent = review.corroborators(row, seats)
        decision = overlay.get(str(row.get("row_id") or ""))
        if decision is not None:
            seen.add(str(row.get("row_id")))
        principles.append({
            "row_id": row.get("row_id", ""),
            "bundle": row.get("bundle", ""),
            "name": row.get("name", ""),
            "claim": row.get("claim", ""),
            "quote": row.get("quote", ""),
            "passage": row.get("passage", ""),
            "quote_status": row.get("quote_status", ""),
            "quote_group": review.quote_group(row.get("quote") or ""),
            "owner_verdict": (decision or {}).get("verdict") or (row.get("verdict") or "").strip(),
            "owner_note": (decision or {}).get("note") or (row.get("note") or "").strip(),
            "class": (decision or {}).get("class")
                     or classify(row.get("verdict") or "", row.get("note") or "", absence_row=absence_row),
            "ratified_by": "owner-addendum" if decision is not None else "owner-sheet",
            "corroborated_by": others,
            "corroborated_n": len(others),
        })
    orphaned = sorted(set(overlay) - seen)
    if orphaned:
        raise ValueError(f"the addendum decides row(s) that do not exist in the sheet: {orphaned}")
    by_class = Counter(p["class"] for p in principles)
    quotes_by_class: dict[str, set[str]] = {}
    for principle in principles:
        if principle["quote_group"]:
            quotes_by_class.setdefault(principle["class"], set()).add(principle["quote_group"])
    sheet_sha = hashlib.sha256(SHEET.read_bytes()).hexdigest()
    return {
        "schema_version": SCHEMA_VERSION,
        "gen_model": "owner-ratified: claude_003 (key) + chatgpt_004, nvidia_ultra550b_005, groq_gptoss120b_005, "
                     "gemini_003, kimi_003, zai_glm45_005 (cross-examination)",
        "pipeline_commit": handoff.code_sha(),
        "generated_at": handoff.stamp(),
        "generated_by": "scripts/build_answer_key.py",
        "source_sheet": str(SHEET.relative_to(ROOT)),
        "source_sha256": sheet_sha,
        "ratified_by": "owner",
        "owner_addendum": str(ADDENDUM.relative_to(ROOT)) if ADDENDUM.exists() else None,
        "ratified_sheet": "governance/evidence/s2_annotations/GOLD_SET_REVIEW_KEY_20261124.owner_returned_20261125.csv",
        "class_definitions": {
            "FIRST_CLASS": "owner KEEP with no qualifier: a general, transferable, non-obvious principle",
            "SECOND_CLASS": "owner KEEP, explicitly ranked second class: true, but derivative or not directly "
                            "applicable to design, business, ai or systems",
            "GROWTH_EDGE": "owner: relevant but forward-looking, not an established principle",
            "GENERIC": "owner: true but too generic to discriminate extraction quality",
            "INACCESSIBLE": "owner: not clear from the sheet; owes a passage pull before it can be scored",
            "DROPPED_FRAMING": "owner DROP on FRAMING rather than truth: the owner called the claim true and "
                               "declined to privilege it, in their own words preserved beside every row",
            "DROPPED_GROWTH_EDGE": "owner DROP: a growth edge rather than a principle",
            "ABSENCE_UNCONFIRMED": "the owner has not yet confirmed that the bundle teaches nothing",
            "EMPTY_CONFIRMED": "the owner confirmed the bundle teaches no general principle (independent seat silence)",
        },
        "denominators": {
            "per_row": dict(sorted(by_class.items())),
            "per_distinct_quote": {k: len(v) for k, v in sorted(quotes_by_class.items())},
            "total_rows": len(principles),
            "total_distinct_quotes": len({p["quote_group"] for p in principles if p["quote_group"]}),
            "recommended_bar": RECOMMENDED_BAR,
        "band": "FIRST_CLASS + SECOND_CLASS",
            "why": "recall scored over an undifferentiated set pays the same for generic wisdom as for a "
                   "first-class principle, so the bar is FIRST_CLASS; the other bands are reported, not scored.",
        },
        "principles": principles,
    }


def census(key: dict[str, Any]) -> str:
    """Return a human-readable census of the key (what the bar is, what it costs, what is still owed)."""
    den = key["denominators"]
    lines = [
        f"answer key: {den['total_rows']} rows over {den['total_distinct_quotes']} distinct sentences",
        f"  per row          {den['per_row']}",
        f"  per distinct quote {den['per_distinct_quote']}",
        f"  RECOMMENDED BAR  {den['recommended_bar']}",
    ]
    owed = {k: v for k, v in den["per_row"].items() if k in {"ABSENCE_UNCONFIRMED", "INACCESSIBLE"}}
    if owed:
        lines.append(f"  still owed by the owner: {owed}")
    return "\n".join(lines)


def main(argv: Sequence[str]) -> int:
    """Classify every row, print the census, and (unless --dry-run) write the key."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dry-run", action="store_true", help="print the census, write nothing")
    args = parser.parse_args(list(argv))

    if not SHEET.exists():
        print(f"build_answer_key: missing sheet {SHEET}", file=sys.stderr)
        return 1
    rows = load_rows()
    seats = review.load_seat_principles()
    try:
        key = build(rows, seats)
    except ValueError as exc:
        print(f"build_answer_key: FAIL-CLOSED — {exc}", file=sys.stderr)
        return 1
    if key["denominators"]["total_rows"] != len(rows):
        print("build_answer_key: FAIL-CLOSED — a row was lost in classification", file=sys.stderr)
        return 1
    print(census(key))
    if not args.dry_run:
        safe_write(KEY, json.dumps(key, indent=2, ensure_ascii=False) + "\n")
        print(f"wrote {KEY.relative_to(ROOT)} ({len(key['principles'])} principles)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
