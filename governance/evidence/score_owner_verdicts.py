#!/usr/bin/env python3
"""score_owner_verdicts.py — READ-ONLY: score the readers' principle claims against the owner's own verdicts.

WHY THIS IS THE HIGHEST-LEVERAGE MEASUREMENT IN THE PROJECT
  `annotator_csv/BUNDLE_REVIEW.csv` is the only place in the repo where a human has said, about specific
  text, "is there a principle here?". Ten of eleven answers are NONE. Six readers claimed 23 principles on
  those same eleven texts, and 22 of the 23 quotes were found EXACTLY in the source.

  So the failure is NOT fabricated quotations (that would be easy to catch). It is SEMANTIC INFLATION:
  a definition of a formalism is being restated as a "principle". A quote-verification gate cannot see
  that, because the quote is real and the words are real - only the CLAIM ABOUT THEM is wrong.

  That distinction decides where the next engineering goes, which is why it is measured before anything
  else is built.

READ-ONLY. Reads three CSVs, writes one JSON. No model, no network: the score is a set comparison, so a
re-run is byte-identical.
"""
from __future__ import annotations

import collections
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.lib import columns  # noqa: E402  (BUG-1480: the only sanctioned way to read a named column)

ANN = ROOT / "governance/evidence/annotator_csv"
OUT = ROOT / "governance/evidence/OWNER_VERDICT_SCORE_20261115.json"

#: BUG-1480: a declared PREFIX, resolved against the real header — never the literal string.
#: The column is `YOUR_VERDICT (which principles are really in the text?)`; writing the exact name
#: here is what produced "the column is empty on all 11 rows" about a fully-answered sheet.
VERDICT_SPEC = "YOUR_VERDICT*"


def load(name: str) -> tuple[list[str], list[dict]]:
    """Return (header, rows). The header is returned because a reader must resolve, not assume."""
    with (ANN / name).open(encoding="utf-8-sig") as fh:
        reader = csv.DictReader(fh)
        rows = list(reader)
        return list(reader.fieldnames or []), rows


def main() -> int:
    review_header, review = load("BUNDLE_REVIEW.csv")
    _, principles = load("principles_all.csv")
    # Resolve against the REAL header. ColumnNotFound here is the fix, not a crash: a sheet whose
    # verdict column is gone cannot be scored, and saying so is the only honest outcome.
    verdict_col = columns.resolve(review_header, VERDICT_SPEC)
    print(f"resolved verdict column: {verdict_col!r}")

    claimed = collections.defaultdict(list)
    for p in principles:
        claimed[p["cluster_id"]].append(p)

    rows = []
    for r in review:
        cid = r["cluster_id"]
        verdict = columns.cell(r, verdict_col).strip()
        note = (r.get("note") or "").strip()
        claims = claimed.get(cid, [])
        # 'NONE' => the owner says no principle is present; 'ONLY GLM' => exactly the GLM claim(s) are real.
        if verdict.upper().startswith("NONE"):
            confirmed = []
        elif verdict.upper().startswith("ONLY"):
            model = verdict.split()[-1].strip().lower()
            confirmed = [c for c in claims if c["model"].lower() == model]
        else:
            confirmed = []          # unparseable verdict: counted as unconfirmed, never guessed
        rows.append({
            "cluster_id": cid,
            "census_class": r.get("source_class"),
            "owner_verdict": verdict or "(blank)",
            "review_decision": r.get("review_decision"),
            "split_decision": r.get("split_decision"),
            "claims": len(claims),
            "claims_by_model": dict(collections.Counter(c["model"] for c in claims)),
            "quotes_verified": sum(1 for c in claims if c["quote_status"] in ("FOUND_EXACT", "FOUND_NORMALISED")),
            "confirmed": len(confirmed),
            "note": note[:200],
        })

    total_claims = sum(r["claims"] for r in rows)
    total_confirmed = sum(r["confirmed"] for r in rows)
    positives = [r for r in rows if r["confirmed"] > 0]
    payload = {
        "instrument": "owner verdict vs reader claim, cluster level and principle level",
        "sample": "11 clusters; selected as contested/unanimous review cases, NOT a random sample",
        "no_corpus_rate_warning": "a stratified, deliberately-contested sample cannot yield a corpus share (D-3273)",
        "clusters_reviewed": len(rows),
        "clusters_with_a_real_principle": len(positives),
        "claims_total": total_claims,
        "claims_confirmed": total_confirmed,
        "claim_precision": round(total_confirmed / total_claims, 4) if total_claims else None,
        "quotes_verified_in_source": sum(r["quotes_verified"] for r in rows),
        "verdict_counts": dict(collections.Counter(r["owner_verdict"] for r in rows)),
        "review_decision_counts": dict(collections.Counter(r["review_decision"] for r in rows)),
        "per_cluster": rows,
    }
    OUT.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"clusters reviewed                : {payload['clusters_reviewed']}")
    print(f"verdicts                         : {payload['verdict_counts']}")
    print(f"clusters with a real principle   : {payload['clusters_with_a_real_principle']}")
    print(f"principle claims on those clusters: {payload['claims_total']}")
    print(f"claims the owner confirmed       : {payload['claims_confirmed']}")
    print(f"CLAIM PRECISION                  : {payload['claim_precision']}")
    print(f"quotes literally present in text  : {payload['quotes_verified_in_source']}/{payload['claims_total']}")
    print()
    for r in rows:
        print(f"  {r['cluster_id']:16s} {r['census_class']:>10} {r['owner_verdict']:>11} "
              f"claims={r['claims']:2d} confirmed={r['confirmed']}  {r['claims_by_model'] or ''}")
    print(f"\nwrote {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
