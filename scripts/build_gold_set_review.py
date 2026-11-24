#!/usr/bin/env python3
"""scripts/build_gold_set_review.py — compute CROSS-SEAT corroboration on the two gold-set review sheets.

WHY THIS EXISTS (2026-11-25, owner challenge: *"why do you only rely on claude seat, why dont you cross examine
all and where they agree, or overlap that should be automatically KEEP?"*).

The owner was right about a DEFECT: `GOLD_SET_REVIEW_KEY_20261124.csv` carries an `also_seats` column that is
EMPTY on all 84 principle rows (MEASURED 2026-11-25). The sheet was built as "Claude's rows + Claude's quote
status", so the one thing the column names was never computed for the sheet that matters. A declared column with
no writer is the same defect class this repo hunts everywhere else.

The owner was wrong about the RULE, and the numbers say why. Cross-seat agreement is a RELIABILITY signal, not a
VALIDITY signal, and this gold set is the textbook case:

* the seats share one prompt and one task, so they share failure modes — correlated error looks like consensus;
* fabrication is NOT uniform across seats: MEASURED 10.0 % (nvidia-550b), 10.4 % (groq-120b), 0.0 % (claude),
  so a majority can be MADE of fabricating seats and a vote would import their inventions into the key;
* MEASURED on the union-only sheet: 106 of 126 principles carry ZERO corroboration while 112 of 126 quotes are
  FOUND_EXACT. An "agreement = KEEP" rule would therefore delete 84 % of the additional recall WITHOUT READING
  IT, and most of what it deleted is real text;
* "everyone disagrees = DROP" inverts the meaning of disagreement: six seats naming six DIFFERENT true
  principles in one bundle is maximal coverage with zero overlap, and would be deleted in full.

So the rule implemented here is a TRIAGE LADDER, never a vote, and the human stays the validity oracle:

| condition                                            | proposed | why |
|------------------------------------------------------|----------|-----|
| quote is NOT in the source                            | DROP     | the evidence is fabricated; consensus cannot rescue it |
| quote verbatim AND >= 1 other seat finds it           | KEEP     | real text + independent reproduction: safe to block-accept |
| quote verbatim but NO other seat finds it             | REVIEW   | could be rare-and-true (recall) or trivial; only reading decides |
| the bundle teaches nothing, reported by >= 3 seats    | KEEP     | agreement about ABSENCE is valid: there is no text to fabricate |
| NEAR_QUOTE / FOUND_NORMALISED with no corroboration   | REVIEW   | punctuation-only drift is fine; anything else needs a look |

Every row keeps `verdict` and `note` for the human, and gains `proposed`, `reason`, `corroborated_n`. A rebuild
NEVER overwrites a filled `verdict`/`note`: the owner's word outranks the machine's proposal (and the receipt of
which rows were block-accepted survives in the file, so a later audit can see how each row was ratified).

USAGE
    python3 scripts/build_gold_set_review.py --dry-run     # print the ladder's census, write nothing
    python3 scripts/build_gold_set_review.py               # rewrite both sheets in place (verdict/note preserved)
EXIT: 0 sheets written (or dry-run census printed) | 1 a sheet is missing or unreadable.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import re
import sys
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from pipeline.io_guard import safe_write  # noqa: E402, I001 - C6: crash-safe write is the repo's ONE writer rule

SHEETS = ROOT / "governance"
SEATS = ROOT / "governance" / "evidence" / "s2_annotations"

KEY_SHEET = SHEETS / "GOLD_SET_REVIEW_KEY_20261124.csv"
EXTRA_SHEET = SHEETS / "GOLD_SET_REVIEW_EXTRA_20261124.csv"

#: Column order of a written sheet. The human's two columns are LAST on purpose: a reviewer who scrolls right
#: never types into machinery, and a rebuild can append a helper column without moving them.
FIELDS: tuple[str, ...] = (
    "row_id", "sheet", "bundle", "seat", "also_seats", "corroborated_n", "quote_group",
    "name", "claim", "quote", "passage", "quote_status", "proposed", "reason",
    "verdict", "note",
)

#: Token-overlap thresholds, named because C20 forbids a bare number. MEASURED on this corpus: two seats quoting
#: the SAME sentence score 0.93-1.00 on `covers`, while two different sentences from the same bundle score
#: 0.10-0.45. 0.80 sits in the empty gap, so the matcher is not being tuned to a desired answer.
QUOTE_COVER = 0.80
CLAIM_COVER = 0.70
MIN_TOKENS = 4

#: A claim of ABSENCE needs more independent voices than a claim of PRESENCE: a missing principle can be a miss,
#: while a fabricated quote is impossible to fake by agreement. MEASURED: the 5 empty bundles are reported empty
#: by every seat that returned an object for them (4 of 4 today).
EMPTY_CONSENSUS = 3

_WORD = re.compile(r"[a-z0-9']+")


def tokens(text: str) -> set[str]:
    """Return the content-word token set of `text` (lowercase, alphanumeric, >= 3 chars)."""
    return {w for w in _WORD.findall(str(text).lower()) if len(w) >= 3}


def seat_key(name: str) -> str:
    """Return the SEAT identity of a file stem or a sheet cell: the run suffix `_005` / `_003` is not the seat.

    MEASURED CAUGHT 2026-11-25, before this file was ever run for real: the KEY sheet's rows say `claude` while
    the file is `claude_003.jsonl`, so comparing them directly made CLAUDE CORROBORATE ITSELF and every one of the
    84 rows scored a perfect match. That is the identical defect family as BUG-1737 (a duplicate file counted as a
    second annotator) and the `_sNN` JOIN TRAP: an identity compared by SPELLING instead of by ROLE. The normaliser
    is declared once, here, so no caller has to remember it.
    """
    return re.sub(r"_\d{3}$", "", str(name).strip())


def covers(left: str, right: str) -> float:
    """Return how much of the SHORTER text the other contains, 0.0 when either side is too short to judge.

    Containment rather than Jaccard: seats quote the same sentence at different lengths (one stops at a comma),
    and Jaccard would punish a correct long quote for being complete.
    """
    a, b = tokens(left), tokens(right)
    if min(len(a), len(b)) < MIN_TOKENS:
        return 0.0
    return len(a & b) / min(len(a), len(b))


def quote_group(quote: str) -> str:
    """Return a stable 8-hex id of the QUOTE's token set, so two rows resting on one sentence are visibly one.

    MEASURED 2026-11-25: the two sheets hold 215 rows over 187 distinct quotes — 20 sentences carry 43 rows. That
    is legitimate (one sentence can ground two different principles) but it makes the recall DENOMINATOR
    ambiguous: a pipeline that reproduces a shared sentence once would be credited twice. Naming the group costs
    one column and lets the answer key be scored per-PRINCIPLE or per-DISTINCT-QUOTE with neither number hidden.
    """
    words = sorted(tokens(quote))
    if not words:
        return ""
    return hashlib.sha256(" ".join(words).encode("utf-8")).hexdigest()[:8]


def load_seat_principles(directory: Path = SEATS) -> dict[str, dict[str, list[dict[str, Any]]]]:
    """Return {bundle_key: {seat: [principle, ...]}} over every ACTIVE seat file.

    A seat file is any `*.jsonl`; the `.disabled` suffix exists precisely so a duplicate cannot be counted twice
    (BUG-1737), and this loader honours that by globbing `*.jsonl` only.
    """
    out: dict[str, dict[str, list[dict[str, Any]]]] = {}
    for path in sorted(directory.glob("*.jsonl")):
        seat = seat_key(path.stem)
        text = path.read_text(encoding="utf-8", errors="replace")
        for line in text.splitlines():
            line = line.strip()
            if not line.startswith("{"):
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                continue
            match = re.search(r"cluster_(\d+)", str(obj.get("cluster_id") or ""))
            if not match:
                continue
            principles = obj.get("principles") or []
            if not isinstance(principles, list):
                continue
            out.setdefault(match.group(1), {})[seat] = [p for p in principles if isinstance(p, dict)]
    return out


def corroborators(
    row: dict[str, str],
    seats: dict[str, dict[str, list[dict[str, Any]]]],
) -> tuple[list[str], int]:
    """Return (seats that independently STATE this principle, seats that returned an EMPTY object).

    The second number exists because ABSENCE cannot be matched by text: a bundle that teaches no principle has no
    sentence to compare, so the only evidence of absence is how many independent seats looked and reported nothing.
    Those seats are counted separately and never as corroboration of a claim (there is no claim).
    """
    found: list[str] = []
    absent = 0
    for seat, principles in (seats.get(str(row["bundle"])) or {}).items():
        if seat == seat_key(row["seat"]):
            continue
        if not principles:
            absent += 1
            continue
        for principle in principles:
            if (
                covers(row.get("quote") or "", principle.get("quote") or "") >= QUOTE_COVER
                or covers(row.get("claim") or "", principle.get("claim") or "") >= CLAIM_COVER
            ):
                found.append(seat)
                break
    return sorted(found), absent


def propose(row: dict[str, str], others: Sequence[str], absent: int = 0) -> tuple[str, str]:
    """Return (proposed_verdict, reason) for one row under the triage ladder documented in the module docstring."""
    status = (row.get("quote_status") or "").strip()
    count = len(others)
    if status == "NOT_IN_SOURCE":
        return "DROP", "quote not in source (fabricated evidence)"
    if not (row.get("quote") or "").strip():
        # An ABSENCE row carries no quote by construction: its `sheet` reads EMPTY, not KEY (MEASURED), so the
        # branch keys on the missing quote rather than on a label that already drifted once.
        witnesses = 1 + absent
        if witnesses >= EMPTY_CONSENSUS:
            return "KEEP", f"empty bundle, {witnesses} seats returned no principle"
        return "REVIEW", f"empty bundle, only {witnesses} seat(s) looked"
    if status == "FOUND_EXACT" and count >= 1:
        return "KEEP", f"verbatim + corroborated by {count} seat(s)"
    if status == "FOUND_EXACT":
        return "REVIEW", "verbatim but single-seat (rare-and-true or trivial)"
    if count >= 1:
        return "REVIEW", f"{status or 'unverified'} but corroborated by {count} seat(s)"
    return "REVIEW", f"{status or 'unverified'} and single-seat"


def enrich(rows: Iterable[dict[str, str]], seats: dict[str, dict[str, list[dict[str, Any]]]]) -> list[dict[str, str]]:
    """Return the rows with `also_seats`, `corroborated_n`, `proposed`, `reason` filled; never touch verdict/note."""
    out: list[dict[str, str]] = []
    for row in rows:
        others, absent = corroborators(row, seats)
        proposed, reason = propose(row, others, absent)
        filled = dict(row)
        filled["also_seats"] = ";".join(others)
        filled["quote_group"] = quote_group(row.get("quote") or "")
        filled["corroborated_n"] = str(len(others))
        filled["proposed"] = proposed
        filled["reason"] = reason
        filled.setdefault("verdict", "")
        filled.setdefault("note", "")
        out.append(filled)
    return out


def write_sheet(path: Path, rows: Sequence[dict[str, str]]) -> None:
    """Write one sheet in FIELDS order through the repo's crash-safe writer (C6)."""
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=list(FIELDS), extrasaction="ignore", lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow({field: row.get(field, "") for field in FIELDS})
    safe_write(path, buffer.getvalue())


def census(rows: Sequence[dict[str, str]]) -> dict[str, Any]:
    """Return the ladder's counts for a sheet, for the dry-run print and for the commit receipt."""
    tally: dict[str, int] = {}
    for row in rows:
        tally[row["proposed"]] = tally.get(row["proposed"], 0) + 1
    return {
        "rows": len(rows),
        "proposed": dict(sorted(tally.items())),
        "human_filled": sum(1 for r in rows if (r.get("verdict") or "").strip()),
        "corroborated": sum(1 for r in rows if int(r.get("corroborated_n") or 0) > 0),
        "distinct_quotes": len({r["quote_group"] for r in rows if r.get("quote_group")}),
    }


def main(argv: Sequence[str]) -> int:
    """Rebuild (or dry-run) both sheets from the seat files."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dry-run", action="store_true", help="print the census, write nothing")
    parser.add_argument("--json", action="store_true", help="with --dry-run, print one JSON object instead of prose")
    args = parser.parse_args(list(argv))

    seats = load_seat_principles()
    if not seats:
        print(f"build_gold_set_review: no seat file under {SEATS}", file=sys.stderr)
        return 1
    report: dict[str, Any] = {"seat_files": len(list(SEATS.glob("*.jsonl"))), "bundles": len(seats)}
    for path in (KEY_SHEET, EXTRA_SHEET):
        if not path.exists():
            print(f"build_gold_set_review: missing sheet {path}", file=sys.stderr)
            return 1
        with path.open(encoding="utf-8", newline="") as handle:
            rows = list(csv.DictReader(handle))
        enriched = enrich(rows, seats)
        report[path.stem] = census(enriched)
        if not args.dry_run:
            write_sheet(path, enriched)
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(f"build_gold_set_review: {report['seat_files']} seat file(s) over {report['bundles']} bundle(s)")
        for name, block in report.items():
            if isinstance(block, dict) and "rows" in block:
                print(
                    f"  {name}: {block['rows']} rows | proposed {block['proposed']} | "
                    f"corroborated {block['corroborated']} | distinct quotes {block['distinct_quotes']} | "
                    f"human-filled {block['human_filled']}"
                )
        if args.dry_run:
            print("  (dry run: nothing written)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
