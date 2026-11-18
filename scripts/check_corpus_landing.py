"""Measure the corpus landing lanes and refuse an extraction the corpus can still improve.

WHAT THIS RAIL EXISTS FOR. The corpus-pass question ("process all of it, or only what the current
task needs?") has a third answer, and it is a property of the CLUSTERING rather than of a query:
extract only the lanes convergence has already settled. More books cannot REDUCE a cluster's source
diversity, so `lane_1` (two or more distinct works agreeing) is settled; `lane_2` (single-source) and
`lane_3` (a segment that found no sibling) are SNAPSHOTS OF NON-CONVERGENCE and are worth strictly
more after the next batch lands. Letting extraction run into them while the corpus is open buys a
weaker object for the same money and freezes a verdict a future batch would have overturned.

THREE THINGS IT WILL NOT DO. It will not touch the store (read-only), it will not re-cluster, and it
will not decide the doctrine - `config/corpus_landing.yaml` declares that, and this rail reads it and
refuses. An UNREADABLE declaration is a FAULT, never a default (C16, fail-closed).

Usage:
    python3 scripts/check_corpus_landing.py             # the census (CENSUS lane, operator-invoked)
    python3 scripts/check_corpus_landing.py --selftest   # known-answer controls
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
CONFIG_REL = "config/corpus_landing.yaml"

LANE_1 = "lane_1"
LANE_2 = "lane_2"
LANE_3 = "lane_3"
LANES: tuple[str, ...] = (LANE_1, LANE_2, LANE_3)

#: A cluster is CORROBORATED at two distinct works. This is the pipeline's own threshold, read off the
#: S1.5 checkpoint's `is_convergent` flag for all 17,905 clusters (4,537 true / 13,368 false).
CORROBORATED_MIN_DIVERSITY = 2


def load_config(path: Path | None = None) -> dict:
    """Read the doctrine. A missing or unparseable file is a FAULT at the call site, never a default."""
    import yaml

    target = Path(path) if path is not None else REPO / CONFIG_REL
    with target.open(encoding="utf-8") as handle:
        doc = yaml.safe_load(handle)
    if not isinstance(doc, dict):
        raise ValueError(f"{target} does not hold a mapping")
    return doc


def lane_of(diversity: int, singleton: bool = False) -> str:
    """The lane a cluster belongs to. One rule, one home - the census and the controls share it."""
    if singleton:
        return LANE_3
    return LANE_1 if diversity >= CORROBORATED_MIN_DIVERSITY else LANE_2


def cluster_lanes(path: Path) -> dict[str, str]:
    """`cluster_id -> lane` for every clustered row, streamed (the checkpoint is ~41 MB)."""
    out: dict[str, str] = {}
    with Path(path).open(encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            row = json.loads(line)
            cid = str(row.get("cluster_id") or "")
            if not cid:
                continue
            diversity = int(row.get("source_diversity") or 0)
            out[cid] = lane_of(diversity, bool(row.get("is_singleton")))
    return out


def singleton_lanes(path: Path) -> dict[str, str]:
    """`singleton_id -> lane_3` for the rows that never found a sibling."""
    out: dict[str, str] = {}
    with Path(path).open(encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            cid = str(json.loads(line).get("cluster_id") or "")
            if cid:
                out[cid] = LANE_3
    return out


def extracted_clusters(path: Path) -> set[str]:
    """Every cluster the S2 checkpoint has a row for (`source_cluster` is the id the extractor names)."""
    out: set[str] = set()
    with Path(path).open(encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            cid = json.loads(line).get("source_cluster")
            if cid:
                out.add(str(cid))
    return out


def doctrine_faults(cfg: dict) -> list[str]:
    """The declaration must be internally consistent BEFORE any file is read (fail-closed)."""
    faults: list[str] = []
    state = cfg.get("corpus_state") or {}
    is_open = state.get("open") if isinstance(state, dict) else None
    if not isinstance(is_open, bool):
        faults.append(
            "corpus_state.open is not a boolean - an UNREADABLE corpus state may not default to "
            "closed (C16 fail-closed): state the word"
        )
    lanes = cfg.get("lanes") or {}
    if not isinstance(lanes, dict) or not lanes:
        faults.append("no `lanes` block - a doctrine that declares no lane declares nothing")
        lanes = {}
    for name, body in lanes.items():
        if name not in LANES:
            faults.append(f"unknown lane {name!r} - the vocabulary is {list(LANES)}")
        elif not isinstance(body, dict) or not isinstance(body.get("settled"), bool):
            faults.append(f"{name} does not declare a boolean `settled`")
    doctrine = cfg.get("doctrine") or {}
    now = doctrine.get("extract_now") or []
    deferred = doctrine.get("deferred_while_open") or []
    for lane in now:
        if lane not in LANES:
            faults.append(f"doctrine.extract_now names unknown lane {lane!r}")
        if lane in deferred:
            faults.append(f"doctrine names {lane} in BOTH extract_now and deferred_while_open")
    for lane in deferred:
        if lane not in LANES:
            faults.append(f"doctrine.deferred_while_open names unknown lane {lane!r}")
        body = lanes.get(lane) or {}
        if is_open is True and isinstance(body, dict) and body.get("settled") is True:
            faults.append(
                f"{lane} is declared SETTLED while the corpus is open and while the same doctrine "
                "defers it - two clauses of one file disagree"
            )
    return faults


def admissibility_faults(cfg: dict, report: dict) -> list[str]:
    """The SECOND gate: a lane may be convergence-settled and the corpus still inadmissible.

    Convergence tells you a cluster will not improve; it says nothing about whether the cluster's TEXT
    can certify a claim. Lane 1 is the worst lane by source quality (1.6% CLEAN, BUG-1467), so an
    extraction there is refused while a declared prerequisite is undischarged - and the refusal is
    counted against a BASELINE, so the population already extracted before this gate existed is
    grandfathered rather than made permanently red (a rail that always reds carries no information).
    """
    block = cfg.get("admissibility")
    if not isinstance(block, dict) or "prerequisites" not in block:
        return [
            "no `admissibility` block - a doctrine that states no prerequisite is stating that NOTHING "
            "is owed, which must be an explicit declaration and never an omission (fail-closed)"
        ]
    prereqs = block.get("prerequisites")
    if not isinstance(prereqs, list):
        return ["admissibility.prerequisites is not a list"]
    if not prereqs and not block.get("none_because"):
        return [
            "admissibility.prerequisites is EMPTY with no `none_because` - an empty debt list must be "
            "declared with its reason, never inferred from an absent key"
        ]
    undischarged: list[str] = []
    for item in prereqs:
        if not isinstance(item, dict) or not item.get("id") or not isinstance(item.get("discharged"), bool):
            return [f"an admissibility prerequisite is unreadable ({item!r}) - each must name an id and a boolean `discharged`"]
        if item["discharged"] is not True:
            undischarged.append(str(item["id"]))
    baseline_map = block.get("baseline_extracted")
    baseline = baseline_map.get(LANE_1) if isinstance(baseline_map, dict) else None
    if not isinstance(baseline, int):
        return [
            "admissibility.baseline_extracted.lane_1 is not an integer - the already-extracted population "
            "must be COUNTED (a measured field), never assumed"
        ]
    grown = int(report.get("extracted", {}).get(LANE_1, 0)) - baseline
    report["admissible"] = {"undischarged": undischarged, "baseline": baseline, "grown": grown}
    if report.get("open") is True and undischarged and grown > 0:
        return [
            f"{grown} lane_1 cluster(s) extracted BEYOND the declared baseline {baseline} while "
            f"{len(undischarged)} admissibility prerequisite(s) are undischarged {undischarged} - a "
            "convergence-settled lane is not an ADMISSIBLE one: the repair these rows owe would "
            "invalidate the extraction, and T-392 makes a re-extraction clobber or fork (BUG-195/BUG-700)"
        ]
    return []


def census(cfg: dict, root: Path | None = None) -> tuple[dict, list[str]]:
    """Count the lanes, join the extraction to them, and refuse a premature lane."""
    base = REPO if root is None else Path(root)
    faults: list[str] = doctrine_faults(cfg)
    subject = cfg.get("subject") or {}
    report: dict = {"lanes": {}, "extracted": {}, "deferred": [], "open": (cfg.get("corpus_state") or {}).get("open")}

    clusters_path = base / str(subject.get("clusters", ""))
    if not subject.get("clusters") or not clusters_path.is_file():
        faults.append(
            f"the declared clustering is ABSENT ({clusters_path}) - lanes cannot be measured, and a "
            "census that cannot measure its subject must not report one (fail-closed)"
        )
        return report, faults

    lanes = cluster_lanes(clusters_path)
    singles_path = base / str(subject.get("singletons", ""))
    if subject.get("singletons") and singles_path.is_file():
        lanes.update(singleton_lanes(singles_path))

    totals: dict[str, int] = {name: 0 for name in LANES}
    for lane in lanes.values():
        totals[lane] += 1
    report["lanes"] = totals
    report["cluster_rows"] = len(lanes)

    s2_path = base / str(subject.get("s2", ""))
    if subject.get("s2") and s2_path.is_file():
        done = extracted_clusters(s2_path)
        per: dict[str, int] = {name: 0 for name in LANES}
        unknown = 0
        for cid in done:
            lane = lanes.get(cid)
            if lane is None:
                unknown += 1
            else:
                per[lane] += 1
        report["extracted"] = per
        report["extracted_total"] = len(done)
        report["extracted_unknown"] = unknown
        faults.extend(admissibility_faults(cfg, report))
    else:
        faults.append(
            f"the declared S2 checkpoint is ABSENT ({s2_path}) - the extraction cannot be joined to "
            "the lanes, so a premature lane would read as zero (fail-closed)"
        )
        return report, faults

    deferred = list((cfg.get("doctrine") or {}).get("deferred_while_open") or [])
    report["deferred"] = deferred
    if report["open"] is True:
        for lane in deferred:
            reached = report["extracted"].get(lane, 0)
            if reached > 0:
                faults.append(
                    f"{reached} {lane} cluster(s) are EXTRACTED while the corpus is declared OPEN - "
                    "that lane is a snapshot of non-convergence, and the next batch can turn it into "
                    f"lane_1 for the same money: finish {list((cfg.get('doctrine') or {}).get('extract_now') or [])} "
                    "first, or declare the corpus closed"
                )
    return report, faults


def _print_report(report: dict, faults: list[str]) -> None:
    lanes = report.get("lanes") or {}
    done = report.get("extracted") or {}
    print("corpus landing census")
    print(f"  corpus state : {'OPEN' if report.get('open') is True else 'CLOSED/UNKNOWN'}")
    for name in LANES:
        total = lanes.get(name, 0)
        got = done.get(name, 0)
        share = f"{100.0 * got / total:5.1f}%" if total else "   - "
        print(f"  {name}       : {total:6d} cluster(s)   extracted {got:6d}  {share}")
    if lanes.get(LANE_1):
        print(f"  lane_1 left  : {lanes[LANE_1] - done.get(LANE_1, 0):6d} cluster(s)")
    unknown = report.get("extracted_unknown")
    if unknown:
        print(f"  note         : {unknown} extracted cluster id(s) are not in this clustering")
    admissible = report.get("admissible") or {}
    if admissible.get("undischarged"):
        print(
            f"  admissibility: {len(admissible['undischarged'])} prerequisite(s) UNDISCHARGED "
            f"{admissible['undischarged']} - extracted {admissible.get('grown', 0)} cluster(s) beyond "
            f"the declared baseline {admissible.get('baseline')}; further extraction is refused"
        )
    recon = (report.get("reconciliation") or {})
    if recon:
        print(
            "  note         : "
            f"work overlap {recon.get('work_overlap_segments')} segments "
            f"({recon.get('work_overlap_share')}), name collision {recon.get('name_collision')} - "
            "the corpus must NOT be filtered by work; reconciliation belongs to the OUTPUT (BUG-1600)"
        )
    if faults:
        print(f"FAIL corpus landing: {len(faults)} fault(s)")
        for fault in faults:
            print(f"  !! {fault}")
        return
    print("ok corpus landing: no lane is being extracted ahead of its convergence")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else "")
    parser.add_argument("--selftest", action="store_true", help="run the known-answer controls")
    args = parser.parse_args(argv)
    if args.selftest:
        return selftest()
    cfg = load_config()
    report, faults = census(cfg)
    report["reconciliation"] = {
        "work_overlap_segments": ((cfg.get("reconciliation") or {}).get("measured_work_overlap_segments")),
        "work_overlap_share": ((cfg.get("reconciliation") or {}).get("measured_work_overlap_share")),
        "name_collision": ((cfg.get("reconciliation") or {}).get("measured_name_collision")),
    }
    _print_report(report, faults)
    return 0 if not faults else 1


# ── controls: known-answer, each asserting the rail CANNOT pass the case it exists for ────────────

def _fixture(tmp: Path, *, open_state: object, extracted: list[str], singletons: list[str] | None = None,
             prereqs: list[dict] | None = None, baseline: int = 0) -> dict:
    """A tiny corpus tree whose lanes are known by construction: c1 corroborated, c2 single, s0 alone."""
    (tmp / "clusters.jsonl").write_text(
        json.dumps({"cluster_id": "c1", "source_diversity": 2}) + "\n"
        + json.dumps({"cluster_id": "c2", "source_diversity": 1}) + "\n",
        encoding="utf-8",
    )
    (tmp / "singletons.jsonl").write_text(
        "".join(json.dumps({"cluster_id": sid}) + "\n" for sid in (singletons or ["s0"])), encoding="utf-8"
    )
    (tmp / "s2.jsonl").write_text(
        "".join(json.dumps({"source_cluster": cid}) + "\n" for cid in extracted), encoding="utf-8"
    )
    return {
        "subject": {"clusters": "clusters.jsonl", "singletons": "singletons.jsonl", "s2": "s2.jsonl"},
        "corpus_state": {"open": open_state},
        "lanes": {
            LANE_1: {"settled": True},
            LANE_2: {"settled": False},
            LANE_3: {"settled": False},
        },
        "doctrine": {"extract_now": [LANE_1], "deferred_while_open": [LANE_2, LANE_3]},
        "admissibility": {
            "baseline_extracted": {LANE_1: baseline},
            "prerequisites": (
                prereqs if prereqs is not None else [{"id": "T-000", "what": "fixture", "discharged": True}]
            ),
        },
    }


def selftest() -> int:
    """Known-answer controls. The rail is a REFUSER: every control shows it refusing the bad case."""
    held = 0
    total = 0

    def check(name: str, ok: bool, detail: object = "") -> None:
        nonlocal held, total
        total += 1
        print(f"  {'ok  ' if ok else 'FAIL'} {name}")
        if ok:
            held += 1
        else:
            print(f"       {detail}")

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)

        cfg = _fixture(tmp, open_state=True, extracted=["c1"])
        report, faults = census(cfg, root=tmp)
        check(
            "a lane_1 extraction while the corpus is OPEN is CLEAN",
            not faults and report["lanes"][LANE_1] == 1,
            (report, faults),
        )

        cfg = _fixture(tmp, open_state=True, extracted=["c1", "c2"])
        _, faults = census(cfg, root=tmp)
        check(
            "a lane_2 extraction while the corpus is OPEN is a FAULT naming lane_2",
            len(faults) == 1 and "lane_2" in faults[0] and "OPEN" in faults[0],
            faults,
        )

        cfg = _fixture(tmp, open_state=True, extracted=["c1", "c2", "s0"])
        _, faults = census(cfg, root=tmp)
        check(
            "a SINGLETON extraction while the corpus is OPEN is a FAULT naming lane_3",
            any("lane_3" in f for f in faults),
            faults,
        )

        cfg = _fixture(tmp, open_state=False, extracted=["c1", "c2", "s0"])
        _, faults = census(cfg, root=tmp)
        check(
            "the SAME extraction is CLEAN once the corpus is declared CLOSED",
            not faults,
            faults,
        )

        cfg = _fixture(tmp, open_state=True, extracted=["c1"])
        (tmp / "clusters.jsonl").unlink()
        _, faults = census(cfg, root=tmp)
        check(
            "a MISSING clustering is a FAULT, never an empty lane set (fail-closed)",
            len(faults) == 1 and "ABSENT" in faults[0],
            faults,
        )

        cfg = _fixture(tmp, open_state=True, extracted=["c1"])
        (tmp / "s2.jsonl").unlink()
        _, faults = census(cfg, root=tmp)
        check(
            "a MISSING S2 is a FAULT, never a zero extraction (fail-closed)",
            len(faults) == 1 and "ABSENT" in faults[0],
            faults,
        )

        cfg = _fixture(tmp, open_state="yes", extracted=["c1"])
        _, faults = census(cfg, root=tmp)
        check(
            "an UNREADABLE corpus state is a FAULT, never defaulted to closed",
            any("not a boolean" in f for f in faults),
            faults,
        )

        cfg = _fixture(tmp, open_state=True, extracted=["c1"])
        cfg["doctrine"]["extract_now"] = [LANE_1, LANE_3]
        _, faults = census(cfg, root=tmp)
        check(
            "a lane named in BOTH extract_now and deferred_while_open is a FAULT",
            any("BOTH" in f for f in faults),
            faults,
        )

        cfg = _fixture(tmp, open_state=True, extracted=["c1"])
        cfg["lanes"][LANE_2] = {"settled": True}
        _, faults = census(cfg, root=tmp)
        check(
            "a lane declared SETTLED while open and deferred is a FAULT (two clauses disagree)",
            any("SETTLED while the corpus is open" in f for f in faults),
            faults,
        )

        cfg = _fixture(tmp, open_state=True, extracted=["c1"])
        cfg["lanes"]["lane_9"] = {"settled": False}
        faults = doctrine_faults(cfg)
        check(
            "a lane outside the declared vocabulary is a FAULT",
            any("unknown lane" in f for f in faults),
            faults,
        )

    open_prereqs = [{"id": "T-396", "what": "provenance stamp", "discharged": False}]

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        cfg = _fixture(tmp, open_state=True, extracted=["c1"], prereqs=open_prereqs, baseline=1)
        report, faults = census(cfg, root=tmp)
        check(
            "an ALREADY-EXTRACTED population inside the baseline is grandfathered, not made red",
            not faults and report["admissible"]["grown"] == 0,
            (report, faults),
        )

        cfg = _fixture(tmp, open_state=True, extracted=["c1"], prereqs=open_prereqs, baseline=0)
        _, faults = census(cfg, root=tmp)
        check(
            "a lane_1 extraction BEYOND the baseline while a prerequisite is undischarged is a FAULT",
            len(faults) == 1 and "T-396" in faults[0] and "ADMISSIBLE" in faults[0],
            faults,
        )

        cfg = _fixture(tmp, open_state=True, extracted=["c1"], prereqs=[{"id": "T-396", "what": "x"}], baseline=1)
        _, faults = census(cfg, root=tmp)
        check(
            "a prerequisite with no boolean `discharged` is a FAULT, never read as discharged",
            any("unreadable" in f for f in faults),
            faults,
        )

        cfg = _fixture(tmp, open_state=True, extracted=["c1"])
        cfg.pop("admissibility")
        _, faults = census(cfg, root=tmp)
        check(
            "an ABSENT admissibility block is a FAULT - nothing owed must be declared, not omitted",
            any("no `admissibility` block" in f for f in faults),
            faults,
        )

    live_cfg = load_config()
    report, faults = census(live_cfg)
    live_ok = report.get("cluster_rows", 0) > 0 and report["lanes"][LANE_1] >= report["extracted"].get(LANE_1, 0)
    check(
        "the LIVE subject reads: every extracted lane_1 cluster exists in a lane_1 population",
        live_ok,
        (report, faults),
    )

    print(f"  controls {held}/{total} held")
    return 0 if held == total else 1


if __name__ == "__main__":
    sys.exit(main())
