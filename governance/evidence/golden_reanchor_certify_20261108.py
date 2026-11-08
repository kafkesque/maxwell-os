#!/usr/bin/env python3
"""CERTIFY the owner's signed 2026-11-08 re-anchor sheet against the LIVE golden ruler.

WHAT THIS ASKS, AND WHAT IT REFUSES TO ASK. The owner signed `owner_signature` on all 239 rows of
governance/golden_reanchor_prefilled_20261108.csv and wrote no new `decision` token on the 119 rows whose
decision was blank. So the only question with an answer is: DOES THE SHEET, READ THROUGH THE ONE JUDGMENT
(jsearch scripts/reanchor_retrieval_goldens.judge_review), RE-DERIVE THE RULER THAT IS SERVED TODAY - and by
how much does it move it? A signature on a row that carries no decision attests NO PROPOSITION (there is
nothing to attest), so this script never counts it as a judgment; it counts it as SIGNED and says so.

WHY IT IS STORE-FREE AND WRITE-FREE. `judge_review` is the ONE pure judgment shared by --check and --apply
(D-2991). Calling it directly means this certification cannot drift from the applier: if --apply would refuse
the sheet, this script refuses it with the same words. Nothing here writes config/golden/retrieval_queries.yaml,
because a ZERO-DELTA apply would rewrite a live owner-signed artefact to say exactly what it already says -
churn on the ruler is not a certification, it is a new stamp over the same bytes.

Usage:
    python3 governance/evidence/golden_reanchor_certify_20261108.py            # report
    python3 governance/evidence/golden_reanchor_certify_20261108.py --out P.json

EXIT: 0 the sheet re-derives the live ruler EXACTLY; 1 it does not (the delta is printed, never hidden);
      2 the sheet does not pass the applier's own judgment (nothing is certified from a sheet --apply refuses).
"""
from __future__ import annotations

import argparse
import csv
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT))

SHEET = ROOT / "governance" / "golden_reanchor_prefilled_20261108.csv"
DRAFT = ROOT / "governance" / "golden_reanchor_proposed_v5.yaml"
LIVE = ROOT / "config" / "golden" / "retrieval_queries.yaml"
DEFAULT_OUT = ROOT / "governance" / "evidence" / "golden_reanchor_certification_20261108.json"
OK, MOVED, REFUSED = 0, 1, 2


def _queries(path: pathlib.Path) -> list[str]:
    """The query strings of a golden/draft file, IN FILE ORDER (the sheet's denominator)."""
    import yaml
    doc = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    rows = doc.get("queries") if isinstance(doc, dict) else doc
    return [str(r["query"] if isinstance(r, dict) else r) for r in (rows or [])]


def _live_names(path: pathlib.Path) -> dict[str, list[str]]:
    """The EXPECTED SET as served today, per query, in served order."""
    import yaml
    doc = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    rows = doc.get("queries") if isinstance(doc, dict) else doc
    return {str(r["query"]): [str(n) for n in (r.get("expected_names") or [])] for r in (rows or [])}


def main(argv: list[str]) -> int:
    """Judge the sheet, diff it against the live ruler, and write the receipt."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--sheet", default=str(SHEET))
    ap.add_argument("--draft", default=str(DRAFT))
    ap.add_argument("--live", default=str(LIVE))
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    args = ap.parse_args(argv[1:])

    from reanchor_retrieval_goldens import judge_review  # the ONE judgment (D-2991)

    sheet = pathlib.Path(args.sheet)
    rows = list(csv.DictReader(sheet.open(encoding="utf-8")))
    draft_q = _queries(pathlib.Path(args.draft))
    live = _live_names(pathlib.Path(args.live))

    rep = judge_review(rows, draft_q, live=list(live))
    signed = sum(1 for r in rows if str(r.get("owner_signature") or "").strip())
    marked = sum(1 for r in rows if str(r.get("decision") or "").strip())
    anchors = sum(1 for r in rows if str(r.get("decision") or "").strip().lower() == "anchor")

    #: A signature is counted as a SIGNATURE, never as a judgment. The 119 blank rows are the difference,
    #: and naming it here is what stops a later reader reporting "239 judged rows".
    signed_but_blank = sum(
        1 for r in rows
        if str(r.get("owner_signature") or "").strip() and not str(r.get("decision") or "").strip()
    )

    added: dict[str, list[str]] = {}
    removed: dict[str, list[str]] = {}
    reordered: list[str] = []
    for plan in rep["plans"]:
        q = str(plan["query"])
        new = [str(n) for n in plan["names"]]
        old = list(live.get(q) or [])
        gain, loss = sorted(set(new) - set(old)), sorted(set(old) - set(new))
        if gain:
            added[q] = gain
        if loss:
            removed[q] = loss
        if not gain and not loss and new != old:
            reordered.append(q)

    delta = len(added) + len(removed) + len(reordered)
    doc = {
        "schema_version": "1.0",
        "what": "certification of the owner-signed 2026-11-08 re-anchor sheet against the live golden ruler",
        "instrument": "scripts/reanchor_retrieval_goldens.judge_review (the ONE pure judgment, D-2991)",
        "sheet": str(sheet.relative_to(ROOT)),
        "draft": str(pathlib.Path(args.draft).relative_to(ROOT)),
        "live": str(pathlib.Path(args.live).relative_to(ROOT)),
        "rows": len(rows),
        "rows_marked": marked,
        "rows_anchor": anchors,
        "rows_signed": signed,
        "rows_signed_but_blank": signed_but_blank,
        "signature_rule": (
            "a signature on a row whose decision is BLANK attests no proposition, so it is counted as SIGNED "
            "and never as judged (D-3273: a claim may not exceed its instrument). Nothing about the ruler "
            "changes: `--apply` reads expected_names from rows whose decision is `anchor` and from no other"
        ),
        "faults": rep["faults"],
        "queries": len(rep["plans"]),
        "anchor_names": sum(len(p["names"]) for p in rep["plans"]),
        "abstentions": rep["abstentions"],
        "unreviewed": rep["unreviewed"],
        "dropped": rep["dropped"],
        "dropped_by_omission": rep.get("dropped_by_omission", []),
        "live_queries": len(live),
        "live_anchor_names": sum(len(v) for v in live.values()),
        "delta": {"added": added, "removed": removed, "reordered": reordered, "n": delta},
        "writes": [],
        "writes_note": (
            "NOTHING IS WRITTEN. A zero-delta sheet re-derives the ruler it already produced, so rewriting "
            "config/golden/retrieval_queries.yaml would replace an owner-signed artefact with the same bytes "
            "under a new stamp - and a new stamp is what makes two receipts incomparable (D-3273)"
        ),
    }

    out = pathlib.Path(args.out)
    out.write_text(json.dumps(doc, indent=2, sort_keys=False) + "\n", encoding="utf-8")

    print(f"sheet {sheet.name}: {len(rows)} rows | marked {marked} | anchor {anchors} | signed {signed}")
    print(f"  signed BUT blank: {signed_but_blank}  <- signatures that attest no proposition")
    print(f"judgment: {len(rep['plans'])} queries | {doc['anchor_names']} anchor names | "
          f"{rep['abstentions']} abstentions | {len(rep['faults'])} fault(s)")
    if rep["faults"]:
        for f in rep["faults"][:10]:
            print("  ❌", f)
        print(f"receipt: {out.relative_to(ROOT)}")
        return REFUSED
    print(f"live ruler: {doc['live_queries']} queries | {doc['live_anchor_names']} names")
    print(f"DELTA vs live: +{len(added)} / -{len(removed)} / reordered {len(reordered)}  (n={delta})")
    for q, ns in list(added.items())[:5]:
        print("  + ", ns, "|", q[:60])
    for q, ns in list(removed.items())[:5]:
        print("  - ", ns, "|", q[:60])
    print(f"receipt: {out.relative_to(ROOT)}")
    if delta:
        print("VERDICT MOVED: the sheet re-derives a DIFFERENT ruler - read the delta above before any apply.")
        return MOVED
    print("VERDICT CERTIFIED: the signed sheet re-derives the live ruler EXACTLY; nothing is written.")
    return OK


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
