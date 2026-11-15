#!/usr/bin/env python3
"""T-406 — S2 convergent-extraction coverage against the 24-bundle human oracle.

This measures ONE thing, correctly scoped: does S2's convergent extraction emit a FB from each bundle's cluster.
It does NOT score four-way classification, because that lives at S4 and S4 has not run on corpus-pass-20261112.

SCOPE CORRECTIONS (recorded 2026-11-15, owner-corrected):
  * The oracle's categories (principle / tool_instruction / tips_collection / process_instance / process_template
    / example / description / damaged / growth-edge...) are S4 CONTENT TYPE, not S2 extraction_type. S2's
    ``content_type`` is ``principle`` by design (S2 extracts principles; ``extraction_type`` is only the KIND:
    normative_heuristic / descriptive_model / empirical_pattern / causal_mechanism). The four-way vocabulary is
    applied at S4 via pipeline/content_types.py (principle / process_instance / process_template / tool_instruction
    / growth_edge). S4's checkpoint for corpus-pass-20261112 is MISSING, so no four-way classification exists yet
    to score. A "precision" against the four-way oracle from S2 output is therefore a CATEGORY ERROR and is not
    reported here.
  * The join key is ``source_cluster`` (NOT segment-id). The task-register evidence claimed "S2 carries NO
    cluster_id (BUG-1470)"; the field is named ``source_cluster``, populated in 2064/2064 rows and matches the
    S1.5 cluster_id set exactly. No new pass is needed to join.

WHAT IS REPORTED (bundle-level counts on the oracle only; NO pooled rate on the 18/6 allocation):
  * S2 convergent coverage: which of the 24 bundles' clusters produced >= 1 S2 FB.
  * A recall-style count on the human-principle bundles only (how many got an FB) — with the single-source cause
    named for the misses, not hidden.
  * The single-source finding: the CLEAN control clusters are single-book and is_convergent=False, and the
    singleton_fbs.jsonl for this pass is MISSING, so the known-good stratum is entirely unextracted this pass.
"""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.build_t391_blind_sample import build  # noqa: E402

S2 = ROOT / "knowledge pipeline" / "stage2_extract" / "corpus-pass-20261112" / "checkpoint.jsonl"
S15 = ROOT / "knowledge pipeline" / "stage1_5_embed_cluster" / "corpus-pass-20261112" / "checkpoint.jsonl"
ORACLE = ROOT / "governance" / "evidence" / "t391_q3_classification_draft_20261115.csv"
SINGLETON = ROOT / "knowledge pipeline" / "stage2_extract" / "corpus-pass-20261112" / "singleton_fbs.jsonl"
S4 = ROOT / "knowledge pipeline" / "stage4_merge" / "corpus-pass-20261112" / "checkpoint.jsonl"
LIVE_DIGEST = "8087fa7a6213294a"
OUT_DIR = ROOT / "governance" / "evidence"

PRINCIPLE_CATEGORIES = frozenset({"principle"})
EXCLUDED_STATUS = frozenset({"TWO_TICKS", "INDETERMINATE_Q3"})
#: The pipeline's S4 content_type vocabulary (config/content_types.yaml) — for the vocabulary-gap count.
PIPELINE_CONTENT_TYPES = frozenset(
    {"growth_edge", "principle", "process_instance", "process_template", "tool_instruction"}
)


def _load_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.open()]


def main() -> int:
    dest = Path(tempfile.mkdtemp(prefix="t406_reveal_"))
    manifest = build(dest=dest, reveal=True)
    assert manifest["digest"] == LIVE_DIGEST, (
        f"REFUSED: re-derived digest {manifest['digest']!r} != live {LIVE_DIGEST!r}"
    )
    reveal = json.loads((dest / "T391_REVEAL.json").read_text())
    assert len(reveal) == 24

    oracle = [r for r in __import__("csv").DictReader(ORACLE.open(newline="", encoding="utf-8-sig"))]
    assert len(oracle) == 24
    for r in oracle:
        r["human_category"] = r["category"]  # oracle header uses `category`; keep a uniform key

    s2_by_cluster: dict[str, list[dict[str, Any]]] = {}
    for r in _load_jsonl(S2):
        s2_by_cluster.setdefault(str(r.get("source_cluster")), []).append(r)

    s15 = {str(r["cluster_id"]): r for r in _load_jsonl(S15)}
    by_bundle = {r["bundle"]: r for r in reveal}

    rows: list[dict[str, Any]] = []
    for o in oracle:
        b = o["bundle"]
        rv = by_bundle[b]
        cid = str(rv["cluster_id"])
        fbs = s2_by_cluster.get(cid, [])
        c = s15.get(cid, {})
        rows.append(
            {
                "bundle": b,
                "stratum": rv["stratum"],
                "cluster_id": cid,
                "human_category": o["category"],
                "confidence": o["confidence"],
                "status": o["status"],
                "s2_fb_count": len(fbs),
                "s2_extraction_types": sorted({fb.get("extraction_type") for fb in fbs}),
                "cluster_is_convergent": c.get("is_convergent"),
                "cluster_books": len(c.get("source_books") or []),
                "cluster_diversity": c.get("source_diversity"),
            }
        )

    valid = [r for r in rows if r["status"] == "valid"]
    excluded = [r for r in rows if r["status"] in EXCLUDED_STATUS]

    principle_bundles = [r for r in valid if r["human_category"] in PRINCIPLE_CATEGORIES]
    detected = [r for r in principle_bundles if r["s2_fb_count"] >= 1]
    missed = [r for r in principle_bundles if r["s2_fb_count"] == 0]
    # The misses' structural cause: single-book non-convergent clusters that the convergent path never processes.
    missed_single_source = [r["bundle"] for r in missed if not r["cluster_is_convergent"] and r["cluster_books"] == 1]

    # Vocabulary gap: oracle categories vs pipeline content_type enum.
    oracle_categories = sorted({r["human_category"] for r in oracle})
    unexpressible = [c for c in oracle_categories if c not in PIPELINE_CONTENT_TYPES
                     and c not in ("damaged", "principle_but_damaged", "damaged_or_too_complex",
                                   "duplicate_passage_no_principle", "tip_blocked_by_missing_figures")]

    result: dict[str, Any] = {
        "generated": "2026-11-15",
        "task": "T-406",
        "scope": "S2 CONVERGENT-EXTRACTION COVERAGE ONLY. Four-way classification is S4 (not run this pass).",
        "manifest_digest": manifest["digest"],
        "join_key": "source_cluster (CORRECTION: populated 2064/2064, matches S1.5 exactly; no segment-id hop)",
        "oracle_rows": len(oracle),
        "valid_rows": len(valid),
        "excluded_rows": [{"bundle": r["bundle"], "status": r["status"]} for r in excluded],
        "s2_convergent_coverage": {
            "bundles_with_fb": sum(1 for r in valid if r["s2_fb_count"] >= 1),
            "valid_denominator": len(valid),
        },
        "principle_recall_s2_convergent_only": {
            "numerator": len(detected),
            "denominator": len(principle_bundles),
            "detected": [r["bundle"] for r in detected],
            "missed": [r["bundle"] for r in missed],
            "missed_single_source_nonconvergent": missed_single_source,
            "caveat": "the misses are single-book is_convergent=False clusters; the convergent path (D2120) never "
                      "extracts them, and singleton_fbs.jsonl for this pass is MISSING, so they are unextracted "
                      "everywhere, not 'correctly rejected'.",
        },
        "findings": {
            "cle_inversion": (
                "All 6 CLEAN control bundles (b19-b24) produced 0 S2 FBs: every one is single-book, "
                "is_convergent=False. 12 of 18 SCRAMBLED bundles produced FBs. The known-good stratum is the one "
                "the pipeline skips, because convergent-only extraction keys on multi-source agreement."
            ),
            "singleton_missing": f"singleton_fbs.jsonl for corpus-pass-20261112 is {'MISSING' if not SINGLETON.exists() else 'present'} "
                                 f"(single-source extraction output).",
            "s4_not_run": f"S4 checkpoint for corpus-pass-20261112 is {'MISSING' if not S4.exists() else 'present'} "
                          f"(four-way content_type classification has not run on this pass).",
            "vocabulary_gap": {
                "pipeline_content_types": sorted(PIPELINE_CONTENT_TYPES),
                "oracle_categories": oracle_categories,
                "oracle_categories_without_direct_pipeline_type": [
                    c for c in oracle_categories if c not in PIPELINE_CONTENT_TYPES
                ],
            },
        },
        "per_bundle": rows,
    }

    (OUT_DIR / "T406_MICRORUN_20261115.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(
        {k: v for k, v in result.items() if k != "per_bundle"},
        indent=2, ensure_ascii=False,
    ))
    print("\n=== PER-BUNDLE ===")
    for r in rows:
        flag = "  <-- EXCLUDED" if r["status"] in EXCLUDED_STATUS else ""
        print(f"{r['bundle']} [{r['stratum']:9}] human={r['human_category']:26} conf={r['confidence']} "
              f"s2_fb={r['s2_fb_count']} conv={r['cluster_is_convergent']} books={r['cluster_books']} "
              f"{r['s2_extraction_types']}{flag}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
