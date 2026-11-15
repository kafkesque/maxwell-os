#!/usr/bin/env python3
"""t397_measure_20261115.py — READ-ONLY measurement for T-397 (severity-aware source gate).

Re-derives, from the SAME files the gate reads, what the current class-only rule decides and what a
severity-aware rule would decide. No model, no mutation of any checkpoint, no --write of anything
except this script's own JSON report.

Two questions, because the R5 packet answered only the first:

  Q1 TRANSITION. Over the S1.5 cluster set and the S2 FB set, how many records move from
     SERVABLE/MIXED to HELD_ALL_CORRUPT (or to a labelled-served state) when `severity` replaces
     `class`? This is the blast radius of the patch.

  Q2 LAUNDERING. At S4 the gate is fed `source_books` built as the UNION of every merged FB's
     sources (stage4_merge.py ~2301-2305). Certification is a set predicate ("any one certifying
     source certifies the record"), so the union means *a merge can certify a record whose claim
     came from a destroyed source*. Q2 measures how often a record is certified ONLY by a co-source,
     i.e. how much of the SERVABLE population would flip if the union were replaced by the
     per-FB / worst-source rule. If this is non-trivial the S4 gate is unsafe at merge time and the
     gate must also run at S2, where sources are per-cluster.

Usage:  python3 governance/evidence/t397_measure_20261115.py [--json outpath]
"""
from __future__ import annotations

import argparse
import collections
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import pipeline.source_quality as sq  # noqa: E402

CENSUS = ROOT / "governance" / "evidence" / "source_quality_census.jsonl"
S15 = ROOT / "knowledge pipeline" / "stage1_5_embed_cluster" / "corpus-pass-20261112" / "checkpoint.jsonl"
S2 = ROOT / "knowledge pipeline" / "stage2_extract" / "corpus-pass-20261112" / "checkpoint.jsonl"

#: The 3-level lattice from the T-397 packet. Declared here as DATA so the measurement can be
#: recomputed against a different partition without editing logic. A source is CERTIFYING only if
#: its characters are intact; UNCERTIFIABLE if the text cannot warrant a claim at all.
CERTIFYING = ("CLEAN", "CLEAN_MINOR")
UNCERTIFIABLE = ("STUB", "SCRAMBLED", "DIRTY_LOSSY")
LABELLED_ONLY = ("DIRTY",)  # characters intact, artifacts measurable -> serve, never certify


def load_census() -> dict[str, str]:
    """{folded book key: SEVERITY}. Severity, not class — that is the whole point of T-397."""
    fold = sq.build_folder(sq.load_config()["reconcile"])
    out: dict[str, str] = {}
    with open(CENSUS, encoding="utf-8-sig") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            rec = json.loads(line)
            out[fold(Path(rec["rel_path"]).name)] = rec.get("severity") or rec["class"]
    return out


def severities(books: list[str], census: dict[str, str], fold) -> list[str]:
    """Resolved SEVERITIES for a record's source list. Duplicates kept: two copies of one bad book
    must not outvote a clean one, but the *set* predicate below is order-insensitive anyway."""
    return [census[fold(b)] for b in books or [] if fold(b) in census]


def class_only(sev: list[str]) -> str:
    """What the gate decides TODAY: class-only, corrupt = {STUB, SCRAMBLED}."""
    if not sev:
        return "UNRESOLVED"
    cls = {"DIRTY_LOSSY": "DIRTY"}.get  # severity DIRTY_LOSSY is class DIRTY
    classes = [("DIRTY" if s == "DIRTY_LOSSY" else s) for s in sev]
    if all(c in ("STUB", "SCRAMBLED") for c in classes):
        return "HELD_ALL_CORRUPT"
    if any(c in ("STUB", "SCRAMBLED") for c in classes):
        return "MIXED_SOURCE"
    return "SERVABLE"


def severity_aware(sev: list[str]) -> str:
    """The T-397 lattice, ORDERED so that 'all uncertifiable' is tested before 'any uncertifiable'.
    The packet's prose lists these in the opposite order; unordered, MIXED would absorb every HELD."""
    if not sev:
        return "UNRESOLVED"
    if any(s in CERTIFYING for s in sev):
        return "SERVABLE_CERTIFIED"
    if all(s in UNCERTIFIABLE for s in sev):
        return "HELD_ALL_CORRUPT"
    if any(s in UNCERTIFIABLE for s in sev):
        return "MIXED_SOURCE"
    return "SERVABLE_LABELLED"


def worst_source(sev: list[str]) -> str:
    """Q2 counterfactual: the WORST source decides. A record is certifying only when every resolved
    source is certifying. This is what the union cannot do."""
    if not sev:
        return "UNRESOLVED"
    if all(s in CERTIFYING for s in sev):
        return "SERVABLE_CERTIFIED"
    if all(s in UNCERTIFIABLE for s in sev):
        return "HELD_ALL_CORRUPT"
    if any(s in UNCERTIFIABLE for s in sev):
        return "MIXED_SOURCE"
    return "SERVABLE_LABELLED"


def read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with open(path, encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]


def tally(records: list[dict], census, fold, rule) -> tuple[collections.Counter, list[tuple]]:
    c: collections.Counter = collections.Counter()
    detail = []
    for rec in records:
        books = rec.get("source_books") or []
        sev = severities(books, census, fold)
        c[rule(sev)] += 1
        detail.append((rec, sev))
    return c, detail


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", default=str(ROOT / "governance" / "evidence" / "T397_MEASURE_20261115.json"))
    args = ap.parse_args(argv)

    census = load_census()
    fold = sq.build_folder(sq.load_config()["reconcile"])

    s15 = [r for r in read_jsonl(S15) if r.get("is_convergent")]
    s2 = read_jsonl(S2)

    report: dict = {
        "generated": "2026-11-15",
        "task": "T-397",
        "census_rows": len(census),
        "populations": {},
    }

    for name, recs in (("s1_5_clusters_convergent", s15), ("s2_fbs", s2)):
        old_c, _ = tally(recs, census, fold, class_only)
        new_c, detail = tally(recs, census, fold, severity_aware)
        worst_c, _ = tally(recs, census, fold, worst_source)
        # transition matrix old -> new
        trans: collections.Counter = collections.Counter()
        for rec, sev in detail:
            trans[(class_only(sev), severity_aware(sev))] += 1
        # Q2: how many are certified by the set predicate where the worst-source rule refuses?
        laundered = sum(1 for rec, sev in detail
                        if severity_aware(sev) == "SERVABLE_CERTIFIED"
                        and worst_source(sev) != "SERVABLE_CERTIFIED")
        # of those, how many actually carry a destroyed/order-broken source
        laundered_bad = sum(1 for rec, sev in detail
                            if severity_aware(sev) == "SERVABLE_CERTIFIED"
                            and worst_source(sev) != "SERVABLE_CERTIFIED"
                            and any(s in UNCERTIFIABLE for s in sev))
        # multi-source records only (a single-source record cannot be laundered)
        multi = sum(1 for rec, sev in detail if len(sev) > 1)
        report["populations"][name] = {
            "records": len(recs),
            "class_only": dict(sorted(old_c.items())),
            "severity_aware": dict(sorted(new_c.items())),
            "worst_source": dict(sorted(worst_c.items())),
            "transitions": {f"{a} -> {b}": n for (a, b), n in sorted(trans.items()) if a != b},
            "laundering": {
                "multi_source_records": multi,
                "certified_by_cosource_where_worst_refuses": laundered,
                "of_which_a_source_is_uncertifiable": laundered_bad,
            },
        }

    # Q3: is the 202-cluster claim reproducible with the ORDERED lattice?
    held = [rec for rec in s15 if severity_aware(severities(rec.get("source_books") or [], census, fold))
            == "HELD_ALL_CORRUPT"
            and class_only(severities(rec.get("source_books") or [], census, fold)) != "HELD_ALL_CORRUPT"]
    profiles = collections.Counter(
        tuple(sorted(set(severities(rec.get("source_books") or [], census, fold)))) for rec in held)
    report["newly_held_from_servable"] = {
        "count": len(held),
        "severity_profiles": {"+".join(k): v for k, v in profiles.most_common()},
        "sample_cluster_ids": [rec.get("cluster_id") for rec in held[:6]],
    }

    Path(args.json).write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2, sort_keys=True))
    print(f"\nwrote {args.json}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
