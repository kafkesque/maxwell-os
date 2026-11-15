#!/usr/bin/env python3
"""filter_bundle_review.py — reduce the 40-bundle gold-review CSV to ONLY the bundles a human must judge.

WHY (owner, 2026-11-14): "to fast track the manual task exclude those where 5 out of 6 or decision
unanimous frontier llm agreed because they are obviously not noise those are principles ... only give me
again in BUNDLE_REVIEW.csv the clusters that are not corrupted and split, also include the attached
related clusters".

The rule, in one sentence: a bundle earns a human hour only when the six frontier readers GENUINELY
DISAGREE about whether it teaches anything, AND its source text is not corrupt. Everything else is
already answered:

  * SOURCE CORRUPT (STUB or SCRAMBLED)  -> DROP. A scrambled two-column text cannot certify a claim,
    so no human should spend time on it (it is excluded from the denominator, not annotated).
  * CONSENSUS THAT PRINCIPLES EXIST (>= agreement_min_readers of 6 extracted) -> DROP. If five or six
    readers independently found principles, the principles are obviously there; their agreement is a
    provisional answer key and a human hour confirming the obvious buys nothing.
  * ALL READERS SAID NOTHING (extracted == 0) -> KEEP. This is the RECALL probe - the one case where
    "the text genuinely teaches nothing" and "the pipeline invented a principle" are separated. It is
    the OPPOSITE of a consensus, so the consensus-drop rule must not touch it.
  * GENUINE SPLIT (some readers extracted, some did not, below the consensus bar) -> KEEP. This is the
    only population where a human verdict changes a decision.
  * force_include -> KEEP unconditionally (the owner's attached clusters).

WHAT THIS MAY NOT CLAIM (D-3273): dropping the consensus bundles does not mean they are CORRECT. It
means a human hour there is not the best use of a scarce resource. The consensus is a WEAK provisional
key (two runs of the SAME model disagree ~65% on this instrument), so it is never ground truth; it is a
triage decision about where to spend the human eye.

USAGE
-----
    python3 governance/evidence/filter_bundle_review.py            # print the split, no write
    python3 governance/evidence/filter_bundle_review.py --write    # backup ALL40 + rewrite BUNDLE_REVIEW.csv
    python3 governance/evidence/filter_bundle_review.py --selftest # known-answer control, no I/O
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
import shutil
import sys
from pathlib import Path
from typing import Any

import yaml

_HERE = Path(__file__).resolve().parent
_PROJECT_ROOT = _HERE.parents[1]
_CFG_PATH = _PROJECT_ROOT / "config" / "source_quality_census.yaml"

#: Class labels that mean the source cannot certify a claim (kept in sync with config materially_corrupted).
_CORRUPT_FALLBACK = ("STUB", "SCRAMBLED")


def _load_cfg() -> dict[str, Any]:
    """Load the reconcile + gold_review config."""
    with open(_CFG_PATH, encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    rec = cfg["reconcile"]
    if "gold_review" not in rec:
        raise SystemExit("FAIL: config missing reconcile.gold_review")
    gr = rec["gold_review"]
    for key in ("agreement_min_readers", "force_include", "output", "backup_all40",
                "source_csv", "principles_csv", "excel_safe_band", "name_agreement"):
        if key not in gr:
            raise SystemExit(f"FAIL: gold_review missing '{key}'")
    return cfg


def _band_safe(band: str, mapping: dict[str, str]) -> str:
    """Map a band label to a token Excel cannot coerce into a date.

    MEASURED failure (2026-11-14): the owner opened the full table in Excel and the band column came
    back as "03-May" for "3-5" and "Jun-20" for "6-20". The band is the sampling-stratum key, so the
    coercion silently deletes the stratum from the only file the human edits. Declared in config, not
    derived, because a future band label needs a deliberate token too (C12).
    """
    return mapping.get(str(band).strip(), f"b{band}")


def _name_tokens(name: str, stop: set[str], min_len: int) -> set[str]:
    """Distinctive lowercase tokens of a principle name; stopwords and short tokens removed."""
    words = re.findall(r"[a-z0-9]+", str(name).lower())
    return {w for w in words if len(w) >= min_len and w not in stop}


def _name_agreement(principles_path: Path, cfg_name: dict[str, Any]) -> dict[str, float]:
    """Mean pairwise Jaccard of principle NAMES between the readers that spoke, per cluster.

    WHY this is measured and not gated: on 2026-11-14 six frontier readers read the same passages and
    produced name sets with Jaccard 0.010-0.167 (many exactly 0.000). The readers agree that
    principles EXIST; they do not agree WHICH. So a high agreement is an artifact of a short name and
    a low agreement is the normal case - neither is a reason to spend or save a human hour. The value
    is printed beside each row so the human can see how much identity the instrument actually carries
    (D-3273: an instrument may claim only what it measured).
    """
    if not cfg_name.get("enabled", False):
        return {}
    stop = {str(w).lower() for w in cfg_name["stopwords"]}
    min_len = int(cfg_name["min_token_len"])
    per_cluster: dict[str, dict[str, set[str]]] = {}
    with open(principles_path, encoding="utf-8-sig", newline="") as f:
        for rec in csv.DictReader(f):
            cid = rec.get("cluster_id", "")
            model = rec.get("model", "")
            name = (rec.get("name") or "").strip()
            toks = _name_tokens(name, stop, min_len)
            if cid and model and toks:
                per_cluster.setdefault(cid, {}).setdefault(model, set()).update(toks)
    out: dict[str, float] = {}
    for cid, by_model in per_cluster.items():
        models = sorted(by_model)
        if len(models) < 2:
            continue  # one speaking reader carries no pairwise signal
        scores: list[float] = []
        for i in range(len(models)):
            for j in range(i + 1, len(models)):
                a, b = by_model[models[i]], by_model[models[j]]
                union = a | b
                if union:
                    scores.append(len(a & b) / len(union))
        if scores:
            out[cid] = round(sum(scores) / len(scores), 3)
    return out


def _make_folder(cfg: dict[str, Any]) -> Any:
    """Build the census book-key normalizer from config (same fold the reconcile uses, C12)."""
    rec = cfg["reconcile"]
    compiled = [re.compile(p) for p in rec["book_key_strip"]]
    ws = re.compile(r"\s+")
    collapse = rec["book_key_collapse_ws"]

    def fold(name: str) -> str:
        out = os.path.basename(name or "")
        for pat in compiled:
            out = pat.sub("", out)
        return ws.sub(collapse, out).strip().lower()

    return fold


def _load_census(cfg: dict[str, Any], fold: Any) -> dict[str, str]:
    """Load {folded_basename: class} from the census report."""
    path = (_PROJECT_ROOT / cfg["report"]["path"]).resolve()
    out: dict[str, str] = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            rec = json.loads(line)
            base = os.path.basename(rec["rel_path"])
            out[fold(base)] = rec["class"]
    return out


def _load_cluster_books() -> dict[str, list[str]]:
    """cluster_id -> source_books, from the S1.5 checkpoint (the population the frame was drawn on)."""
    path = _PROJECT_ROOT / "knowledge pipeline/stage1_5_embed_cluster/corpus-pass-20261112/checkpoint.jsonl"
    out: dict[str, list[str]] = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            r = json.loads(line)
            out[str(r.get("cluster_id"))] = r.get("source_books") or []
    return out


def _class_of(cid: str, books: dict[str, list[str]], census: dict[str, str], fold: Any,
              order: list[str], corrupted: set[str]) -> str:
    """Certifiability class for a cluster: a bundle is uncertifiable only when ALL its resolved
    sources are materially corrupt. If ANY source is not corrupt (CLEAN/DIRTY), the bundle is
    certifiable — reported as MIXED when some source is corrupt, else the worst non-corrupt class.
    Returns UNMATCHED when no source resolves (a resolver gap, not a corruption verdict)."""
    names = books.get(cid) or []
    found = {census[fold(n)] for n in names if fold(n) in census}
    if not found:
        return "UNMATCHED"
    if all(cls in corrupted for cls in found):
        # all resolved sources corrupt -> report the worse label for readability
        return "STUB" if "STUB" in found else "ALL-SCRAM"
    if any(cls in corrupted for cls in found):
        return "MIXED"  # at least one clean source certifies the bundle
    for cls in order:
        if cls in found:
            return cls
    return "UNMATCHED"


def _decide(cid: str, row: dict[str, str], cls: str, corrupted: set[str],
            min_readers: int, force: set[str]) -> tuple[str, str]:
    """Return (KEEP|DROP, reason). Order matters: corruption wins, then consensus, then force-include."""
    if cid in force:
        return "KEEP", "owner-attached"
    if cls in corrupted:
        return "DROP", f"source-corrupt({cls})"
    try:
        extracted = int(row.get("readers_extracted", "0") or "0")
    except ValueError:
        extracted = 0
    if extracted >= min_readers:
        return "DROP", f"consensus({extracted}/6 extracted=obvious)"
    if extracted == 0:
        return "KEEP", "recall-probe(all-said-nothing)"
    return "KEEP", "genuine-split"


def _read_rows(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    """Read the review CSV keeping its exact header order (utf-8-sig BOM aware)."""
    with open(path, encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        rows = list(reader)
        return list(reader.fieldnames or []), rows


def run(write: bool) -> int:
    """Apply the filter; optionally backup the full 40 and rewrite the review CSV with kept rows only."""
    cfg = _load_cfg()
    gr = cfg["reconcile"]["gold_review"]
    # A cluster is uncertifiable when ALL its sources are corrupt; _class_of collapses that to
    # STUB/ALL-SCRAM. Add ALL-SCRAM to the drop set so the decision treats it as corrupt.
    corrupted = set(cfg["reconcile"]["materially_corrupted"]) | {"ALL-SCRAM"}
    force = set(gr["force_include"])
    order = cfg["reconcile"]["class_order"]
    fold = _make_folder(cfg)
    census = _load_census(cfg, fold)
    books = _load_cluster_books()

    out_path = (_PROJECT_ROOT / gr["output"]).resolve()
    backup_path = (_PROJECT_ROOT / gr["backup_all40"]).resolve()
    source_path = (_PROJECT_ROOT / gr["source_csv"]).resolve()

    # The filter INPUT is the full 40-row table, never its own output. Reading the output is not
    # idempotent: a second --write would re-decide an already-filtered population and drift the
    # denominator silently.
    if not source_path.exists():
        raise SystemExit(f"FAIL: source table not found: {gr['source_csv']} "
                         f"(the filter input must be the full table, not the filtered output)")
    header, rows = _read_rows(source_path)
    agree = _name_agreement((_PROJECT_ROOT / gr["principles_csv"]).resolve(), gr["name_agreement"])

    decisions: list[tuple[dict[str, str], str, str, str]] = []
    for row in rows:
        cid = row.get("cluster_id", "")
        cls = _class_of(cid, books, census, fold, order, corrupted)
        dec, why = _decide(cid, row, cls, corrupted, int(gr["agreement_min_readers"]), force)
        decisions.append((row, cls, dec, why))

    keep = [d for d in decisions if d[2] == "KEEP"]
    drop = [d for d in decisions if d[2] == "DROP"]

    print(f"total bundles: {len(decisions)}")
    print(f"KEEP (human reviews): {len(keep)}  |  DROP (auto-resolved): {len(drop)}")
    print("\nDROP reasons:")
    for row, cls, _dec, why in drop:
        print(f"  {row['cluster_id']:<18} {why:<40} class={cls}")
    print("\nKEEP reasons:")
    for row, cls, _dec, why in keep:
        print(f"  {row['cluster_id']:<18} {why:<34} class={cls}")

    if not write:
        print("\n(dry run - no files written; use --write)")
        return 0

    # C13 backup of the full 40 before rewriting, then crash-safe rewrite of the filtered CSV.
    # The backup source is the INPUT table, never the output (copying an already-filtered output into
    # the "full 40" slot would destroy the only audit copy of the dropped rows).
    if not backup_path.exists():
        shutil.copy2(source_path, backup_path)
        print(f"backed up full 40 -> {backup_path.relative_to(_PROJECT_ROOT)}")

    band_map = gr["excel_safe_band"]
    out_header = header + ["band_excel_safe", "principle_name_agreement", "source_class",
                           "review_decision"]
    tmp = out_path.with_suffix(".csv.tmp")
    with open(tmp, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=out_header)
        w.writeheader()
        for row, cls, _dec, why in keep:
            row = dict(row)
            row["band_excel_safe"] = _band_safe(row.get("band", ""), band_map)
            na = agree.get(row.get("cluster_id", ""))
            row["principle_name_agreement"] = "" if na is None else f"{na:.3f}"
            row["source_class"] = cls
            row["review_decision"] = why
            w.writerow(row)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, out_path)
    print(f"\nwrote {len(keep)} kept rows -> {out_path.relative_to(_PROJECT_ROOT)}")
    print(f"full 40 preserved at {backup_path.relative_to(_PROJECT_ROOT)}")
    print("name agreement (mean pairwise Jaccard of principle names, speaking readers only):")
    for row, _cls, _dec, _why in keep:
        na = agree.get(row.get("cluster_id", ""))
        print(f"  {row['cluster_id']:<18} {'n/a (no nameable pair)' if na is None else f'{na:.3f}'}")
    return 0


def _selftest() -> None:
    """Known-answer controls for the decide() ordering."""
    corrupted = {"STUB", "SCRAMBLED", "ALL-SCRAM"}
    # 5/6 extracted -> DROP consensus
    assert _decide("c1", {"readers_extracted": "5"}, "DIRTY", corrupted, 5, set())[0] == "DROP"
    # 6/6 extracted -> DROP consensus
    assert _decide("c2", {"readers_extracted": "6"}, "CLEAN", corrupted, 5, set())[0] == "DROP"
    # all said nothing -> KEEP (recall probe)
    d = _decide("c3", {"readers_extracted": "0"}, "DIRTY", corrupted, 5, set())
    assert d == ("KEEP", "recall-probe(all-said-nothing)"), d
    # genuine split -> KEEP
    assert _decide("c4", {"readers_extracted": "2"}, "DIRTY", corrupted, 5, set())[0] == "KEEP"
    # corrupted wins over consensus AND over force is explicit: corrupted always drops unless forced
    assert _decide("c5", {"readers_extracted": "0"}, "SCRAMBLED", corrupted, 5, set())[0] == "DROP"
    # force_include beats corruption
    assert _decide("c6", {"readers_extracted": "0"}, "SCRAMBLED", corrupted, 5, {"c6"})[0] == "KEEP"
    # Excel coercion guard: every emitted band token must not be date-parseable (measured defect).
    bm = {"2": "b2", "3-5": "b3-5", "6-20": "b6-20", "21+": "b21+"}
    for raw in bm:
        got = _band_safe(raw, bm)
        assert got[0].isalpha(), f"band {raw} -> {got} would be coerced by Excel"
    assert _band_safe("99", bm) == "b99"  # unknown band still gets a safe token
    # Name agreement: identical names agree, disjoint names do not, stopwords carry no signal.
    stop = {"the", "of", "and"}
    assert _name_tokens("The Design of Strategy", stop, 3) == {"design", "strategy"}
    a, b = _name_tokens("Design over decision", stop, 3), _name_tokens("Design over decision", stop, 3)
    assert len(a & b) / len(a | b) == 1.0
    c = _name_tokens("Language evidences ethnicity", stop, 3)
    assert len(a & c) == 0
    print("selftest PASS")


def main(argv: list[str] | None = None) -> int:
    """CLI entry."""
    ap = argparse.ArgumentParser(description="Filter the gold-review CSV to the bundles a human must judge")
    ap.add_argument("--write", action="store_true", help="backup ALL40 and rewrite the review CSV")
    ap.add_argument("--selftest", action="store_true", help="known-answer control, no I/O")
    args = ap.parse_args(argv)
    if args.selftest:
        _selftest()
        return 0
    return run(args.write)


if __name__ == "__main__":
    sys.exit(main())
