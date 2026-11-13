#!/usr/bin/env python3
"""s2_quality_gate.py — the S2 OUTPUT gate: score a checkpoint, and measure pass^k across repeats.

THE HOLE THIS FILLS. S2 has shipped generations with NO quality gate of its own: every
measurement in this repository judges S2 by its DOWNSTREAM effects (S4 label counts, S5
verdicts), never by the bytes it writes. So an S2 change (MTP, a wider wave, a new quant) can
only be argued. This script makes it falsifiable, and it is the precondition D-3459 named when
it refused an S2 model change.

TWO INSTRUMENTS, ONE CONTRACT (config/s2_quality_gate.yaml, D-3461):

  SCORECARD  — yield, identity, content-type shape, convergence, field completeness,
               provenance, and the R14 stamp of ONE checkpoint.
  PASS^k     — given k checkpoints produced from the SAME input, the fraction of clusters whose
               ontology-bearing projection is IDENTICAL in all k runs (τ-bench, arXiv:2406.12045:
               "pass^k … to evaluate the reliability of agent behavior over multiple trials").
               This is the number the width-1 ruling (D-3459) was made on and never measured at
               scale: a run that cannot reproduce its own labels makes every κ gate un-remeasurable.

Exit codes: 0 = every bar met, 1 = a bar is missed (faults printed), 2 = cannot decide
(absent/corrupt contract, unreadable input). --selftest runs the known-answer controls only.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:  # run as a script, not a module
    sys.path.insert(0, str(ROOT))
CONTRACT_PATH = ROOT / "config" / "s2_quality_gate.yaml"
WRITER = "s2_quality_gate"


def _die(msg: str) -> int:
    """Print a cannot-decide reason and return exit code 2 (fail-closed, C16)."""
    print(f"{WRITER}: CANNOT DECIDE — {msg}", file=sys.stderr)
    return 2


def load_contract(path: Path = CONTRACT_PATH) -> dict[str, Any] | None:
    """Read the declared bars. Absent or malformed is UNCANNABLE, never a default (C12)."""
    try:
        import yaml
    except ImportError as exc:  # pragma: no cover - environment defect
        print(f"{WRITER}: pyyaml unavailable ({exc})", file=sys.stderr)
        return None
    try:
        doc = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        print(f"{WRITER}: contract unreadable {path} ({type(exc).__name__}: {exc})", file=sys.stderr)
        return None
    if not isinstance(doc, dict) or not isinstance(doc.get("bars"), dict) or not isinstance(doc.get("fields"), dict):
        print(f"{WRITER}: contract {path} has no bars/fields block", file=sys.stderr)
        return None
    return doc


def load_records(path: Path) -> tuple[list[dict[str, Any]], int, int] | None:
    """Read a JSONL checkpoint TOLERANTLY, counting the lines it could not parse.

    A torn line is a real, counted failure (BUG-1436), never a silent skip: the point of the
    parse_error_rate bar is that the number of lost records is KNOWN.
    """
    records: list[dict[str, Any]] = []
    n_lines = 0
    n_unparsed = 0
    try:
        with path.open(encoding="utf-8") as fh:
            for line in fh:
                if not line.strip():
                    continue
                n_lines += 1
                try:
                    rec = json.loads(line)
                except json.JSONDecodeError:
                    n_unparsed += 1
                    continue
                if isinstance(rec, dict):
                    records.append(rec)
                else:
                    n_unparsed += 1
    except OSError as exc:
        print(f"{WRITER}: cannot read {path} ({type(exc).__name__}: {exc})", file=sys.stderr)
        return None
    return records, n_lines, n_unparsed


def _text(rec: dict[str, Any], key: str) -> str:
    """Return a record's field as stripped text, '' when absent/null."""
    val = rec.get(key)
    return val.strip() if isinstance(val, str) else ""


def score(records: list[dict[str, Any]], n_lines: int, n_unparsed: int, contract: dict[str, Any]) -> dict[str, Any]:
    """Compute the scorecard. Pure: records in, metrics out (no I/O, no model)."""
    fields = contract["fields"]
    present: list[str] = list(fields.get("required_present") or [])
    prose: list[str] = list(fields.get("required_prose") or [])
    prov: list[str] = list(fields.get("provenance") or [])
    stamp: list[str] = list(fields.get("stamp") or [])
    min_chars = int(contract["bars"].get("min_text_chars", 1))

    n = len(records)
    ids = [str(r.get("fb_id") or "") for r in records]
    unique_ids = {i for i in ids if i}
    duplicates = sum(1 for i in ids if i and ids.count(i) > 1) // 2 if n else 0

    ct: dict[str, int] = {}
    for r in records:
        key = _text(r, "content_type") or "<absent>"
        ct[key] = ct.get(key, 0) + 1

    def _share(pred: Any) -> float:
        return (sum(1 for r in records if pred(r)) / n) if n else 0.0

    def _present(rec: dict[str, Any], key: str) -> bool:
        """A provenance field counts when it is non-empty — a LIST field included.

        source_segments is a list, so a truthiness test on strings alone would read every
        record as having no provenance (the exact false-negative a gate must never report).
        """
        val = rec.get(key)
        if isinstance(val, str):
            return bool(val.strip())
        if isinstance(val, list):
            return bool([x for x in val if x not in (None, "", [])])
        return val is not None

    def _has_all(keys: list[str]) -> Any:
        return lambda r: all(_present(r, k) for k in keys)

    def _long_enough(r: dict[str, Any]) -> bool:
        """Present AND prose-deep enough. A name is a LABEL: it may be short (measured)."""
        return all(_text(r, k) for k in present) and all(len(_text(r, k)) >= min_chars for k in prose)

    gen_models = sorted({_text(r, "gen_model") for r in records if _text(r, "gen_model")})
    return {
        "n_records": n,
        "n_lines": n_lines,
        "n_unparsed": n_unparsed,
        "parse_error_rate": (n_unparsed / n_lines) if n_lines else 0.0,
        "n_unique_fb_id": len(unique_ids),
        "n_duplicate_fb_id": duplicates,
        "duplicate_rate": (duplicates / n) if n else 0.0,
        "content_type": dict(sorted(ct.items(), key=lambda kv: -kv[1])),
        "principle_share": (ct.get("principle", 0) / n) if n else 0.0,
        "unknown_content_type": {k: v for k, v in ct.items() if k == "<absent>"},
        "convergence_share": _share(lambda r: bool(r.get("is_convergent"))),
        "single_source_share": _share(
            lambda r: len([s for s in (r.get("source_ids") or []) if s]) < 2
        ),
        "required_field_share": _share(_long_enough),
        "provenance_share": _share(_has_all(prov)),
        "stamp_share": _share(_has_all(stamp)),
        "gen_models": gen_models,
        "is_summary_share": _share(lambda r: bool(r.get("is_summary"))),
    }


def _projection(rec: dict[str, Any], keys: list[str]) -> str:
    """Canonicalise the drift projection to a comparable string."""
    return json.dumps([rec.get(k) for k in keys], sort_keys=True, ensure_ascii=False)


def pass_k(runs: list[list[dict[str, Any]]], contract: dict[str, Any]) -> dict[str, Any]:
    """pass^k over k runs of the SAME input, keyed by source_cluster, in TWO projections (D-3463).

    MEASURED 2026-11-13 on 24 real clusters, two serial runs at temp=0.0 (BUG-1448): the declared
    projection mixes DISCRETE labels with FREE PROSE, and the two behave oppositely — content_type
    identical 19/19, definition+mechanism identical 1/19, so the combined pass^k read 0.0435 while
    the labels read 1.0000. One number for both questions answers neither: a prose bar no decoder can
    satisfy refuses every run (BUG-1144), and dropping it silently would hide real drift.

    So three numbers are reported and only two are gated:
      pass_k_labels    — (content_type, is_convergent): the ONTOLOGY-BEARING DISCRETE projection.
      pass_k_existence — a cluster that produced an FB in every run: existence is a label too, and a
                         cluster that sometimes yields nothing is not reproducible (BUG-632's lesson
                         at a new address). A cluster MISSING from a run is a disagreement, never an
                         exclusion.
      pass_k_text      — (name, definition, mechanism): RECORDED, never gated. It measures the decoder,
                         not the ontology, and at temp=0.0 the decoder does not repeat itself.
    `pass_k` (the full projection) is still computed and receipted so the old reading stays comparable.
    """
    keys: list[str] = list(contract["fields"].get("drift_projection") or [])
    label_keys: list[str] = ["content_type", "is_convergent"]
    text_keys: list[str] = ["name", "definition", "mechanism"]
    if len(runs) < 2:
        return {"k": len(runs), "computed": False, "reason": "pass^k needs at least 2 runs"}
    by_run: list[dict[str, str]] = []
    for run in runs:
        table: dict[str, str] = {}
        for rec in run:
            cid = str(rec.get("source_cluster") or "")
            if cid:
                table[cid] = _projection(rec, keys)
        by_run.append(table)
    label_run: list[dict[str, str]] = [
        {str(r.get("source_cluster") or ""): _projection(r, label_keys)
         for r in run if r.get("source_cluster")} for run in runs
    ]
    text_run: list[dict[str, str]] = [
        {str(r.get("source_cluster") or ""): _projection(r, text_keys)
         for r in run if r.get("source_cluster")} for run in runs
    ]
    all_ids: set[str] = set().union(*[set(t) for t in by_run])
    identical = 0
    missing = 0
    differing = 0
    per_field: dict[str, int] = {k: 0 for k in keys}
    for cid in all_ids:
        values = [t.get(cid) for t in by_run]
        if any(v is None for v in values):
            missing += 1
            continue
        if len(set(values)) == 1:
            identical += 1
            continue
        differing += 1
        parsed = [json.loads(v) for v in values]
        for i, field in enumerate(keys):
            if len({json.dumps(p[i], sort_keys=True) for p in parsed}) > 1:
                per_field[field] += 1
    def _pass(tables: list[dict[str, str]]) -> tuple[float, int]:
        """Agreement GIVEN PRESENCE: of the clusters present in every run, how many are identical.

        The denominator is deliberately NOT len(all_ids). Existence is its own measurement
        (`pass_k_existence`) and folding it in here makes the two numbers identical by construction,
        which is how one defect came to look like two (measured 2026-11-13: both read 0.8261).
        """
        scored = [cid for cid in all_ids if all(t.get(cid) is not None for t in tables)]
        if not scored:
            return 0.0, 0
        ok = sum(1 for cid in scored if len({t.get(cid) for t in tables}) == 1)
        return ok / len(scored), len(scored)

    return {
        "k": len(runs),
        "computed": True,
        "n_clusters": len(all_ids),
        "n_identical_all_k": identical,
        "n_differing": differing,
        "n_missing_in_a_run": missing,
        "pass_k": (identical / len(all_ids)) if all_ids else 0.0,
        "pass_k_labels": _pass(label_run)[0],
        "n_scored_labels": _pass(label_run)[1],
        "pass_k_text": _pass(text_run)[0],
        "n_scored_text": _pass(text_run)[1],
        "pass_k_existence": (1.0 - (missing / len(all_ids))) if all_ids else 0.0,
        "field_disagreement": per_field,
    }


def faults_for(scorecard: dict[str, Any], pk: dict[str, Any], contract: dict[str, Any],
               mode: str = "full") -> list[str]:
    """Every bar that is missed, as one printable line each.

    `mode` names WHICH LANE this checkpoint carries. It exists because the convergence bands are a fence
    around a FULL pass (measured 0.314, bands [0.20, 0.75]) and a STAGED pass declares its own scope:
    `pipeline/stage2_extract.py --only-convergent` writes a checkpoint whose convergence share is 1.0 by
    construction, so holding it to `convergence_share_max: 0.75` would refuse a correct, declared pass and
    make staging the 124 h run impossible. The bands are therefore NOT APPLIED off-mode — and the skip is
    printed and carried in the receipt, because a silently skipped bar is a rubber stamp wearing a gate's
    name (the BUG-260 shape). `full` is the default so nothing becomes lenient by omission.
    """
    bars = contract["bars"]
    out: list[str] = []

    def _max(name: str, value: float) -> None:
        if value > float(bars[name]):
            out.append(f"{WRITER}: {name} MISSED — {value:.4f} > declared {bars[name]}")

    def _min(name: str, value: float) -> None:
        if value < float(bars[name]):
            out.append(f"{WRITER}: {name} MISSED — {value:.4f} < declared {bars[name]}")

    _max("parse_error_rate_max", scorecard["parse_error_rate"])
    _max("duplicate_rate_max", scorecard["duplicate_rate"])
    _min("principle_share_min", scorecard["principle_share"])
    if mode == "full":
        _min("convergence_share_min", scorecard["convergence_share"])
        _max("convergence_share_max", scorecard["convergence_share"])
    else:
        print(f"{WRITER}: convergence bands NOT APPLIED — mode={mode!r} declares which lane this pass "
              f"carries (share={scorecard['convergence_share']:.4f}); a lane bar for the absent lane would "
              f"refuse a correct staged pass", file=sys.stderr)
    _min("required_field_share_min", scorecard["required_field_share"])
    _min("provenance_share_min", scorecard["provenance_share"])
    _min("stamp_share_min", scorecard["stamp_share"])
    if len(scorecard["gen_models"]) != 1:
        out.append(
            f"{WRITER}: gen_models — a checkpoint must come from ONE generation arm, saw "
            f"{scorecard['gen_models']}"
        )
    if scorecard["unknown_content_type"]:
        out.append(f"{WRITER}: content_type — {scorecard['unknown_content_type']} record(s) carry none")
    if pk.get("computed"):
        # D-3463/BUG-1448: the LABELS are gated, the PROSE is only recorded. `pass_k_text` is printed by
        # the caller so a drift in the free text is visible without being able to fail a correct run.
        _min("pass_k_labels_min", pk["pass_k_labels"])
        _min("pass_k_existence_min", pk["pass_k_existence"])
    return out


def selftest() -> int:
    """Known-answer controls: a perfect run passes; each defect shape must fire."""
    contract = load_contract()
    if contract is None:
        return 2

    def rec(cid: str, ct: str = "principle", conv: bool = True, **extra: Any) -> dict[str, Any]:
        base = {
            "fb_id": extra.pop("fb_id", "id_" + cid),
            "source_cluster": cid,
            "content_type": ct,
            "is_convergent": conv,
            "name": "Feedback Lag " + cid,
            "definition": "A delay between action and consequence degrades learning badly.",
            "mechanism": "The controller cannot attribute an effect to its cause reliably.",
            "boundary": "Applies where the delay exceeds the actor's memory window.",
            "consequence": "Oscillation and over-correction in the control loop system.",
            "source_segments": ["seg_1"],
            "citation": "Book (2020)",
            "source_ids": ["a", "b"],
            "schema_version": "3.0",
            "gen_model": "Qwen3-Coder-30B-A3B-Instruct-MLX-4bit",
            "pipeline_commit": "v3.0-test",
        }
        base.update(extra)
        return base

    faults: list[str] = []
    # A realistic mix: convergent on 2 of 5, as the measured 0.314 share implies. All-convergent
    # would violate the declared ceiling and the control would fire on its own fixture.
    def clean(i: int) -> dict[str, Any]:
        return rec(f"cluster_{i}", conv=(i < 2))

    clean_a = [clean(i) for i in range(5)]
    clean_b = [clean(i) for i in range(5)]

    sc = score(clean_a, 5, 0, contract)
    pk = pass_k([clean_a, clean_b], contract)
    if faults_for(sc, pk, contract):
        faults.append(f"{WRITER}: CONTROL FAILED — a clean pair of runs did not pass: {faults_for(sc, pk, contract)}")
    if abs(pk["pass_k"] - 1.0) > 1e-9:
        faults.append(f"{WRITER}: CONTROL FAILED — identical runs scored pass_k={pk['pass_k']}")

    # Control: label drift on ONE cluster must break pass^k (the D-3459 hazard).
    drift = [rec(f"cluster_{i}", ct=("process_instance" if i == 3 else "principle"), conv=(i < 2)) for i in range(5)]
    pk_drift = pass_k([clean_a, drift], contract)
    if pk_drift["pass_k"] >= 1.0 or pk_drift["n_differing"] != 1:
        faults.append(f"{WRITER}: CONTROL FAILED — one drifted label did not fire (pass_k={pk_drift['pass_k']})")

    # Control: a cluster MISSING from one run is a disagreement, not an exclusion.
    short = [clean(i) for i in range(4)]
    pk_missing = pass_k([clean_a, short], contract)
    if pk_missing["n_missing_in_a_run"] != 1 or pk_missing["pass_k"] >= 1.0:
        faults.append(f"{WRITER}: CONTROL FAILED — a missing cluster was not counted against pass^k")

    # Control: duplicate identity must fire.
    dup = clean_a + [rec("cluster_9", fb_id="id_cluster_0")]
    if not [f for f in faults_for(score(dup, 6, 0, contract), {"computed": False}, contract) if "duplicate_rate" in f]:
        faults.append(f"{WRITER}: CONTROL FAILED — a duplicate fb_id did not fire")

    # Control: a content-type collapse must fire.
    collapse = [rec(f"cluster_{i}", ct="process_instance") for i in range(5)]
    if not [f for f in faults_for(score(collapse, 5, 0, contract), {"computed": False}, contract) if "principle_share_min" in f]:
        faults.append(f"{WRITER}: CONTROL FAILED — a content-type collapse did not fire")

    # Control: a torn line must fire.
    if not [f for f in faults_for(score(clean_a, 6, 1, contract), {"computed": False}, contract) if "parse_error_rate" in f]:
        faults.append(f"{WRITER}: CONTROL FAILED — a torn line did not fire")

    # Control: two generations mixed in one checkpoint must fire.
    mixed = clean_a + [rec("cluster_7", gen_model="gpt-oss-20b-MXFP4-Q8")]
    if not [f for f in faults_for(score(mixed, 6, 0, contract), {"computed": False}, contract) if "gen_models" in f]:
        faults.append(f"{WRITER}: CONTROL FAILED — a mixed-arm checkpoint did not fire")

    # Control: PROSE-ONLY drift must NOT fail the gate (D-3463). This is the control that keeps the split
    # from being a rubber stamp in the OTHER direction: if a rewritten definition/sentence failed the gate,
    # every run would fail (measured 1/19 identical) and the bar would be the BUG-1144 unpassable rail.
    prose_only = [dict(r) for r in clean_a]
    for r in prose_only:
        r["definition"] = r["definition"] + " Reworded in a second draw."
        r["mechanism"] = r["mechanism"] + " Restated."
    pk_prose = pass_k([clean_a, prose_only], contract)
    if [f for f in faults_for(score(clean_a, 5, 0, contract), pk_prose, contract) if "pass_k" in f]:
        faults.append(f"{WRITER}: CONTROL FAILED — prose-only drift FAILED the gate (it may only be recorded)")
    if pk_prose["pass_k_text"] >= 1.0 or pk_prose["pass_k_labels"] < 1.0:
        faults.append(f"{WRITER}: CONTROL FAILED — the projections do not separate prose from labels "
                      f"(text={pk_prose['pass_k_text']}, labels={pk_prose['pass_k_labels']})")

    # Control: mode-awareness must not be a rubber stamp. The SAME all-convergent checkpoint must PASS
    # under --mode convergent (a declared staged pass) and FAIL under the default full mode (a full pass
    # that lost its single-source lane). Without the second half, `--mode` would be a switch that turns the
    # gate off; with it, mode only scopes WHICH band applies.
    all_conv = [rec(f"cluster_{i}", conv=True) for i in range(5)]
    if [f for f in faults_for(score(all_conv, 5, 0, contract), {"computed": False}, contract,
                              mode="convergent") if "convergence_share" in f]:
        faults.append(f"{WRITER}: CONTROL FAILED — a declared --only-convergent pass was held to the full band")
    if not [f for f in faults_for(score(all_conv, 5, 0, contract), {"computed": False}, contract,
                                 mode="full") if "convergence_share_max" in f]:
        faults.append(f"{WRITER}: CONTROL FAILED — an all-convergent checkpoint passed as a FULL pass")

    for f in faults:
        print(f)
    print(f"{WRITER}: {'SELFTEST PASS' if not faults else 'SELFTEST FAIL'} (10 known-answer controls)")
    return 0 if not faults else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--checkpoint", action="append", default=[], help="S2 checkpoint.jsonl (repeat k times for pass^k)")
    ap.add_argument("--out", help="write a JSON receipt here")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--mode", choices=["full", "convergent", "single-source"], default="full",
                    help=("which lane this checkpoint carries; a staged pass (--only-convergent or "
                          "--only-single-source) is not held to the absent lane's share band"))
    args = ap.parse_args()
    if args.selftest:
        return selftest()
    if not args.checkpoint:
        return _die("no --checkpoint given")
    contract = load_contract()
    if contract is None:
        return 2
    runs: list[list[dict[str, Any]]] = []
    meta: list[dict[str, Any]] = []
    for raw in args.checkpoint:
        path = Path(raw)
        got = load_records(path)
        if got is None:
            return 2
        recs, n_lines, n_unparsed = got
        runs.append(recs)
        meta.append({"path": str(path), "n_lines": n_lines, "n_unparsed": n_unparsed,
                     "sha256_16": hashlib.sha256(path.read_bytes()).hexdigest()[:16]})
    sc = score(runs[0], meta[0]["n_lines"], meta[0]["n_unparsed"], contract)
    pk = pass_k(runs, contract)
    faults = faults_for(sc, pk, contract, mode=args.mode)
    receipt = {
        "schema_version": "1.0",
        "writer": WRITER,
        "decision": contract.get("decision"),
        "generated": datetime.now(UTC).isoformat(timespec="seconds"),
        "inputs": meta,
        "scorecard": sc,
        "mode": args.mode,
        "pass_k": pk,
        "faults": faults,
        "verdict": "PASS" if not faults else "FAIL",
    }
    if args.out:
        # C6: a receipt is an artifact, so it is written through the ONE crash-safe writer
        # (tempfile -> fsync -> byte-count verification -> atomic replace) rather than
        # Path.write_text, which can leave a truncated JSON that a later reader trusts.
        from pipeline.io_guard import safe_write

        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        safe_write(out_path, json.dumps(receipt, indent=2) + "\n")
        print(f"{WRITER}: receipt -> {out_path} ({out_path.stat().st_size} bytes, verified)")
    print(f"{WRITER}: mode={args.mode} n={sc['n_records']} principle={sc['principle_share']:.3f} "
          f"convergent={sc['convergence_share']:.3f} required={sc['required_field_share']:.4f} "
          f"stamp={sc['stamp_share']:.4f} duplicates={sc['duplicate_rate']:.4f} "
          f"unparsed={sc['n_unparsed']} pass^k={pk.get('pass_k', 'n/a')}")
    for f in faults:
        print(f)
    print(f"{WRITER}: {'ok every declared bar is met' if not faults else f'{len(faults)} bar(s) missed'}")
    return 0 if not faults else 1


if __name__ == "__main__":
    sys.exit(main())
