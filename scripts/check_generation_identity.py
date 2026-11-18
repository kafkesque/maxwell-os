"""Refuse a generation that is being closed without the one key that can join it to the last one.

WHY THIS RAIL EXISTS. A batch does not grow a cluster; it creates a new cluster space under a new run
id. Coherence is therefore carried at the STORE by content identity, and only ONE of the four layer
identities may cross a generation boundary: `(source_book, excerpt_sha16)`. It is not stamped anywhere
today, so a second generation can only DUPLICATE, never corroborate (BUG-1600).

WHAT IT MEASURES, and why the number matters. `segment_id = sha256(text)` is content-addressed, so it
looks like a surviving key - and it only half is. MEASURED 2026-11-18 against the two live S1
checkpoints: of the 933 books both runs hold, 193,163 of 335,602 segments (57.6%) are byte-identical
and 42.4% were RE-CUT. A key that misses 42% of the same book's text is a sampling key, not an
identity. Cluster ids and fb_ids are worse: they are generation-local and phrasing-local by
construction (BUG-1432/1433, stage2_extract.py:1186).

WHAT IT REFUSES. (a) the building generation reaching S4 - the point at which a pass starts being
assembled for landing - while the evidence key is unstamped; (b) a declared join key that also appears
in `forbidden_joins`; (c) a measured stability that no longer matches the declaration (the chunker
moved, so how batches join moved - D-2642: re-record, never hand-edit); (d) a missing subject, or an
unknown layer scope, both FAIL-CLOSED.

Usage:
    python3 scripts/check_generation_identity.py            # the census
    python3 scripts/check_generation_identity.py --record    # re-record the measured field
    python3 scripts/check_generation_identity.py --selftest  # known-answer controls
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
CONFIG_REL = "config/corpus_generations.yaml"

SCOPES: tuple[str, ...] = ("content_addressed", "generation_local", "phrasing_local", "cross_generation")
EVIDENCE_LAYER = "evidence"
CONCEPT_LAYER = "concept"
STABILITY_TOLERANCE = 0.005
CLUSTER_PROMOTION = "never"


def load_config(path: Path | None = None) -> dict:
    """Read the contract. Missing or unparseable is a FAULT at the call site, never a default."""
    import yaml

    target = Path(path) if path is not None else REPO / CONFIG_REL
    with target.open(encoding="utf-8") as handle:
        doc = yaml.safe_load(handle)
    if not isinstance(doc, dict):
        raise ValueError(f"{target} does not hold a mapping")
    return doc


def segment_ids(path: Path) -> dict[str, set[str]]:
    """`source_book -> {segment_id}` streamed; the S1 checkpoints are ~1.2 GB together."""
    by_book: dict[str, set[str]] = {}
    with Path(path).open(encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            row = json.loads(line)
            book = str(row.get("source_book") or "")
            seg = str(row.get("segment_id") or "")
            if book and seg:
                by_book.setdefault(book, set()).add(seg)
    return by_book


def stability(serving: dict[str, set[str]], building: dict[str, set[str]]) -> dict:
    """How much of the SAME books' text keeps the SAME segment id across the two generations."""
    shared = set(serving) & set(building)
    total = sum(len(building[b]) for b in shared)
    kept = sum(len(building[b] & serving[b]) for b in shared)
    return {
        "shared_books": len(shared),
        "building_segments_in_shared_books": total,
        "kept": kept,
        "stability": (kept / total) if total else 0.0,
    }


def declaration_faults(cfg: dict) -> list[str]:
    """The contract must be internally consistent before any file is read (fail-closed)."""
    faults: list[str] = []
    identity = cfg.get("identity")
    if not isinstance(identity, dict):
        return ["no `identity` block - a contract that declares no key declares no coherence"]
    join_key = identity.get("join_key")
    forbidden = identity.get("forbidden_joins")
    layers = identity.get("layers")
    if not isinstance(forbidden, list):
        faults.append("identity.forbidden_joins is not a list")
        forbidden = []
    if not isinstance(layers, list) or not layers:
        faults.append("identity.layers is empty - the four layer identities are the whole contract")
        layers = []
    names: list[str] = []
    stamps: dict[str, bool] = {}
    for layer in layers:
        if not isinstance(layer, dict) or not layer.get("layer") or layer.get("scope") not in SCOPES:
            faults.append(f"an identity layer is unreadable or has an unknown scope ({layer!r}) - scopes are {list(SCOPES)}")
            continue
        names.append(str(layer["layer"]))
        stamps[str(layer["layer"])] = layer.get("stamped") is True
        if layer["layer"] == EVIDENCE_LAYER and not isinstance(layer.get("stamped"), bool):
            faults.append("the evidence layer must declare a boolean `stamped` - an unstated stamp is read as absent")
    if join_key not in names:
        faults.append(f"identity.join_key {join_key!r} is not one of the declared layers {names} - the key that crosses generations must BE a layer")
    if join_key in forbidden:
        faults.append(f"identity.join_key {join_key!r} also appears in forbidden_joins - the contract joins on the key it forbids")
    building = (cfg.get("generations") or {}).get("building") or {}
    if not isinstance(building, dict) or not isinstance(building.get("lands"), bool):
        faults.append(
            "generations.building does not declare a boolean `lands` - whether a generation is allowed to reach "
            "the store is the one fact this contract exists to state (fail-closed)"
        )
    promo = (cfg.get("convergence") or {}).get("promotion") or {}
    if not isinstance(promo, dict) or not promo:
        faults.append(
            "convergence.promotion is absent - the contract must state WHAT a later batch can raise (a row) and what it "
            "can never raise (a cluster), or a reader is free to assume the cluster grows (fail-closed)"
        )
    else:
        if promo.get("cluster") != CLUSTER_PROMOTION:
            faults.append(
                f"convergence.promotion.cluster is {promo.get('cluster')!r}, not {CLUSTER_PROMOTION!r} - a cluster is "
                "generation-local and its partition is a function of the whole segment set (Fortunato & Barthelemy, "
                "PNAS 2007: modularity's intrinsic scale depends on the total link count), so 'grows' is not an option"
            )
        row_layer = str(promo.get("row_layer") or "")
        if row_layer not in names:
            faults.append(
                f"convergence.promotion.row_layer {row_layer!r} is not a declared identity layer {names} - a promotion "
                "must name the layer it joins on, not describe it in prose"
            )
        elif not stamps.get(row_layer):
            faults.append(
                f"convergence.promotion.row_layer {row_layer!r} is NOT stamped - nothing can execute a promotion on a "
                "key no checkpoint, receipt or column carries, so the declaration would be a claim with no instrument"
            )
    ceiling = (cfg.get("ceiling") or {}).get("cross_generation_landing_while_unstamped")
    if not isinstance(ceiling, int):
        faults.append("ceiling.cross_generation_landing_while_unstamped is not an integer - the lawful count must be COUNTED, never assumed")
    measured = cfg.get("measured") or {}
    if not isinstance(measured.get("segment_id_chunk_stability"), (int, float)):
        faults.append("measured.segment_id_chunk_stability is not a number - a measured field must be RECORDED (D-2642)")
    return faults


def census(cfg: dict, root: Path | None = None) -> tuple[dict, list[str]]:
    """Recompute the joint, and refuse a generation that is being closed without the key."""
    base = REPO if root is None else Path(root)
    faults: list[str] = declaration_faults(cfg)
    report: dict = {}
    gens = cfg.get("generations") or {}
    serving = gens.get("serving") or {}
    building = gens.get("building") or {}
    serving_s1 = base / str(serving.get("s1", ""))
    building_s1 = base / str(building.get("s1", ""))
    for label, path in (("serving", serving_s1), ("building", building_s1)):
        if not path.is_file():
            faults.append(f"the {label} generation's S1 is ABSENT ({path}) - a joint that cannot be measured must not be reported (fail-closed)")
    if any("ABSENT" in f for f in faults):
        return report, faults

    joint = stability(segment_ids(serving_s1), segment_ids(building_s1))
    report["joint"] = joint
    declared = float((cfg.get("measured") or {}).get("segment_id_chunk_stability", 0.0))
    report["declared_stability"] = declared
    if abs(joint["stability"] - declared) > STABILITY_TOLERANCE:
        faults.append(
            f"the measured chunk stability is {joint['stability']:.3f} against the declared {declared:.3f} - "
            "the chunker moved, so HOW BATCHES JOIN moved: re-run with --record (D-2642), never hand-edit"
        )

    layers = {str(x["layer"]): x for x in (cfg.get("identity") or {}).get("layers", []) if isinstance(x, dict)}
    stamped = bool(layers.get(EVIDENCE_LAYER, {}).get("stamped"))
    report["evidence_stamped"] = stamped
    s4_path = base / str(building.get("s4", ""))
    report["building_at_s4"] = s4_path.is_file()
    report["lands"] = building.get("lands")
    if report["building_at_s4"] and building.get("lands") is False:
        faults.append(
            "a generation declared `lands: false` has reached S4 - it is being closed, and this run is the "
            "re-chunk D-3500 rule 4 makes a frozen-invariant violation: it re-keys segments and orphans the "
            "S0-S6 pass that is currently served (D-3503: grow by a separate additive pass, merged at S6)"
        )
    if report["building_at_s4"] and not stamped:
        faults.append(
            "the building generation has reached S4 while the evidence key (source_book, excerpt_sha16) is "
            "UNSTAMPED - from here the pass can only be closed by duplicating, never by corroborating: land "
            "T-396 (S0 stamp) and T-407 (per-passage provenance at S2) BEFORE S4, not after"
        )
    return report, faults


def _print_report(report: dict, faults: list[str]) -> None:
    joint = report.get("joint") or {}
    print("generation identity census")
    if joint:
        print(
            f"  chunk stability: {joint.get('stability', 0.0):.3f}  "
            f"({joint.get('kept')} of {joint.get('building_segments_in_shared_books')} segments over "
            f"{joint.get('shared_books')} shared books) against a declared {report.get('declared_stability', 0.0):.3f}"
        )
    print(f"  evidence key   : {'STAMPED' if report.get('evidence_stamped') else 'NOT STAMPED (T-396, T-407)'}")
    print(f"  building at S4 : {'yes' if report.get('building_at_s4') else 'no'}")
    if faults:
        print(f"FAIL generation identity: {len(faults)} fault(s)")
        for fault in faults:
            print(f"  !! {fault}")
        return
    print("ok generation identity: the layer identities are declared, the joint is re-measured, and no generation is being closed unstamped")


def record(cfg: dict, root: Path | None = None) -> int:
    """Re-record the measured stability through the writer of record (D-2642)."""
    import sys as _sys

    _sys.path.insert(0, str(REPO / "scripts"))
    from lib import write_guard  # noqa: PLC0415 - deliberately local, keeps the import graph flat

    base = REPO if root is None else Path(root)
    gens = cfg.get("generations") or {}
    joint = stability(
        segment_ids(base / str((gens.get("serving") or {}).get("s1", ""))),
        segment_ids(base / str((gens.get("building") or {}).get("s1", ""))),
    )
    target = REPO / CONFIG_REL
    text = target.read_text(encoding="utf-8")
    old_stability = float((cfg.get("measured") or {}).get("segment_id_chunk_stability", 0.0))
    new_stability = round(joint["stability"], 3)
    churn = round(1.0 - joint["stability"], 3)
    text = text.replace(f"  segment_id_chunk_stability: {old_stability}", f"  segment_id_chunk_stability: {new_stability}")
    old_churn = (cfg.get("measured") or {}).get("chunk_churn")
    text = text.replace(f"  chunk_churn: {old_churn}", f"  chunk_churn: {churn}")
    write_guard.write_document(target, text, writer="scripts/check_generation_identity.py",
                               owned_keys={write_guard.OWNED_ANY})
    print(f"recorded segment_id_chunk_stability: {old_stability} -> {new_stability} (churn {churn})")
    return 0


# ── controls: known-answer ────────────────────────────────────────────────────────────────────────

def _fixture(tmp: Path, *, shared: bool, stamped: bool, s4: bool) -> dict:
    """Two generations over ONE book whose chunk overlap is known by construction."""
    old = ["a", "b", "c"] if shared else ["x", "y", "z"]
    (tmp / "old.jsonl").write_text(
        "".join(json.dumps({"source_book": "book1", "segment_id": s}) + "\n" for s in old), encoding="utf-8"
    )
    (tmp / "new.jsonl").write_text(
        "".join(json.dumps({"source_book": "book1", "segment_id": s}) + "\n" for s in ["a", "b", "c"]),
        encoding="utf-8",
    )
    if s4:
        (tmp / "s4.jsonl").write_text(json.dumps({"fb_id": "f"}) + "\n", encoding="utf-8")
    return {
        "generations": {
            "serving": {"s1": "old.jsonl"},
            "building": {"s1": "new.jsonl", "s4": "s4.jsonl", "lands": True},
        },
        "identity": {
            "join_key": EVIDENCE_LAYER,
            "forbidden_joins": ["cluster_id", "fb_id", "segment_id"],
            "layers": [
                {"layer": "segment", "scope": "content_addressed"},
                {"layer": "cluster", "scope": "generation_local"},
                {"layer": "fb", "scope": "phrasing_local"},
                {"layer": CONCEPT_LAYER, "scope": "cross_generation", "stamped": True},
                {"layer": EVIDENCE_LAYER, "scope": "cross_generation", "stamped": stamped},
            ],
        },
        "convergence": {"promotion": {"cluster": CLUSTER_PROMOTION, "row": "rises", "row_layer": CONCEPT_LAYER}},
        "measured": {"segment_id_chunk_stability": 1.0, "chunk_churn": 0.0},
        "ceiling": {"cross_generation_landing_while_unstamped": 0},
    }


def selftest() -> int:
    """Known-answer controls. The rail is a REFUSER: each control shows it refusing the bad case."""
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

        cfg = _fixture(tmp, shared=True, stamped=False, s4=False)
        report, faults = census(cfg, root=tmp)
        check(
            "a joint of 1.000 over the same chunks is CLEAN and matches the declaration",
            not faults and abs(report["joint"]["stability"] - 1.0) < 1e-9,
            (report, faults),
        )

        cfg = _fixture(tmp, shared=False, stamped=True, s4=False)
        report, faults = census(cfg, root=tmp)
        check(
            "a re-cut book (0.000 stability) against a 1.000 declaration is a FAULT: re-record, never hand-edit",
            any("re-run with --record" in f for f in faults),
            faults,
        )

        cfg = _fixture(tmp, shared=True, stamped=False, s4=True)
        cfg["generations"]["building"]["lands"] = False
        _, faults = census(cfg, root=tmp)
        check(
            "a generation declared `lands: false` reaching S4 is a FAULT naming the frozen chunk space",
            any("frozen-invariant violation" in f for f in faults),
            faults,
        )

        cfg = _fixture(tmp, shared=True, stamped=True, s4=False)
        cfg["convergence"]["promotion"]["cluster"] = "grows"
        _, faults = census(cfg, root=tmp)
        check(
            "a promotion that lets a CLUSTER grow is a FAULT naming the modularity scale",
            any("modularity's intrinsic scale" in f for f in faults),
            faults,
        )

        cfg = _fixture(tmp, shared=True, stamped=False, s4=False)
        cfg["convergence"]["promotion"]["row_layer"] = EVIDENCE_LAYER
        _, faults = census(cfg, root=tmp)
        check(
            "a promotion whose row layer is UNSTAMPED is a FAULT (a claim with no instrument)",
            any("no instrument" in f for f in faults),
            faults,
        )

        cfg = _fixture(tmp, shared=True, stamped=True, s4=False)
        del cfg["convergence"]["promotion"]
        _, faults = census(cfg, root=tmp)
        check(
            "an absent promotion block is a FAULT (the reader is free to assume a cluster grows)",
            any("convergence.promotion is absent" in f for f in faults),
            faults,
        )

        cfg = _fixture(tmp, shared=True, stamped=False, s4=True)
        _, faults = census(cfg, root=tmp)
        check(
            "reaching S4 while the evidence key is UNSTAMPED is a FAULT naming T-396 and T-407",
            len(faults) == 1 and "UNSTAMPED" in faults[0] and "T-396" in faults[0],
            faults,
        )

        cfg = _fixture(tmp, shared=True, stamped=True, s4=True)
        _, faults = census(cfg, root=tmp)
        check(
            "the SAME S4 with the key stamped is CLEAN",
            not faults,
            faults,
        )

        cfg = _fixture(tmp, shared=True, stamped=False, s4=False)
        cfg["identity"]["forbidden_joins"].append(EVIDENCE_LAYER)
        _, faults = census(cfg, root=tmp)
        check(
            "a join_key that also appears in forbidden_joins is a FAULT",
            any("appears in forbidden_joins" in f for f in faults),
            faults,
        )

        cfg = _fixture(tmp, shared=True, stamped=False, s4=False)
        cfg["identity"]["layers"][1]["scope"] = "invented"
        _, faults = census(cfg, root=tmp)
        check(
            "an unknown layer scope is a FAULT, never defaulted",
            any("unknown scope" in f for f in faults),
            faults,
        )

        cfg = _fixture(tmp, shared=True, stamped=False, s4=False)
        (tmp / "old.jsonl").unlink()
        _, faults = census(cfg, root=tmp)
        check(
            "a MISSING serving S1 is a FAULT, never a zero joint (fail-closed)",
            any("ABSENT" in f for f in faults),
            faults,
        )

        cfg = _fixture(tmp, shared=True, stamped=False, s4=False)
        del cfg["identity"]
        faults = declaration_faults(cfg)
        check(
            "an ABSENT identity block is a FAULT - a contract is declared, not omitted",
            any("no `identity` block" in f for f in faults),
            faults,
        )

    live_cfg = load_config()
    report, faults = census(live_cfg)
    check(
        "the LIVE joint reads and the declared stability matches the live checkpoints",
        bool(report) and not any("re-run with --record" in f for f in faults),
        (report, faults),
    )

    print(f"  controls {held}/{total} held")
    return 0 if held == total else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--selftest", action="store_true", help="run the known-answer controls")
    parser.add_argument("--record", action="store_true", help="re-record the measured stability")
    args = parser.parse_args(argv)
    cfg = load_config()
    if args.selftest:
        return selftest()
    if args.record:
        return record(cfg)
    report, faults = census(cfg)
    _print_report(report, faults)
    return 0 if not faults else 1


if __name__ == "__main__":
    sys.exit(main())
