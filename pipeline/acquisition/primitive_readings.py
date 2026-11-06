#!/usr/bin/env python3
"""primitive_readings.py — CAN THE LAYER BACK THIS QUESTION? the producer and the calibration (T-335, D-3346).
==============================================================================================================
Authority: D-3078 (the three gap classes), D-3346 (this producer + the calibrated tau), D-3036 (a hypothesis stays
labelled until a receipt speaks), C6/C12/C16 (crash-safe writes, no code defaults, no silent errors).

WHAT THIS MEASURES. One question, one number: the top-1 cosine between the question and the best FB the SERVING index
will hand back. That number is the whole of `primitive_absence`'s trigger — the class asks "is the layer's best answer
no better than gibberish?", and until now nothing produced the reading it needs (BUG-1300: the class was
NOT_MEASURED by construction and the tau it would have compared against was never fitted to anything).

TWO ACTS, DELIBERATELY SEPARATE:
  * `calibrate` measures TWO LABELLED POPULATIONS (questions the layer is known to answer, and gibberish it cannot)
    and declares tau ONLY IF they separate by a declared margin. Overlapping populations mean there is no threshold
    to declare, and the receipt says so with the numbers instead of fitting a line between them.
  * `read` measures the questions the OS actually has and appends one row per question to the readings ledger. A
    reading is a measurement AT A TIME; the ledger is therefore a time series and the reader takes the LATEST reading
    per question (a gap that closed must stop firing — the defect BUG-1301 logged against the old reader).

WHY THE SERVING INDEX AND NOT vec_fbs DIRECTLY. `pipeline/retrieve.py#search_vector` is the ONE vector reader (C12).
The producer calls it twice per question: once PASS-only (what the layer will actually serve — the number that decides
whether the layer can back the question) and once with quarantine included (whether the layer HOLDS an answer it will
not serve, which is a different gap: an adjudication, not an acquisition). It never opens vec_fbs itself.

THE TRAP THIS MODULE IS BUILT AROUND. `search_vector` degrades to FTS when the vector leg is unavailable and returns
rows that carry NO `distance` (it prints a warning and swallows the exception). A measurement that accepted those rows
would report cosine 0.0 for every question and read as a catastrophic absence — or, with the old reader, as a maximal
gap. So a reading with no `distance` is REFUSED here, naming the declared vec-capable interpreter (stage6.vec_python).

Usage:
    /opt/homebrew/bin/python3 -m pipeline.acquisition.primitive_readings read \
        [--query "..."] [--limit N] [--no-write] [--json]
    /opt/homebrew/bin/python3 -m pipeline.acquisition.primitive_readings calibrate [--json]
    /opt/homebrew/bin/python3 -m pipeline.acquisition.primitive_readings verify [--json]

Exit: read 0 all questions measured (or skipped as unchanged) | 2 some question could not be measured | 1 refused.
      calibrate 0 tau derived and the receipt written | 2 the populations do NOT separate (nothing declared) | 1 refused.
      verify 0 the declared tau still sits inside a separated band | 1 it does not (re-calibrate).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml

from pipeline.acquisition.config import ROOT, AcquisitionError, load_config

SCHEMA_VERSION = "1.0"
GEN_MODEL = "deterministic"
READ_ACT = "primitive_reading"
CALIBRATION_ACT = "primitive_calibration"
WRITER = "pipeline/acquisition/primitive_readings.py"

REQUIRED_QUESTIONS = ("sources", "dedupe", "top_k", "max_questions")
REQUIRED_SOURCE = ("name", "kind", "path", "field")
REQUIRED_CALIBRATION = ("answerable", "unanswerable", "rule", "min_separation", "round_to", "receipt")
REQUIRED_POPULATION = ("kind", "path", "field")
#: The ONE rule this module can compute. A new rule is CODE, so it may not arrive by editing a declaration.
RULES = ("midpoint_of_separated_bands",)
CALIBRATED, NOT_SEPARATED, UNMEASURED = "CALIBRATED", "NOT_SEPARATED", "UNMEASURED"


def _refuse(message: str) -> AcquisitionError:
    """A named refusal: every failure here is a declaration or corpus fault, never something to work around."""
    return AcquisitionError(WRITER + ": " + message)


def knobs(path: Path | None = None) -> dict[str, Any]:
    """The declared knobs, read FAIL-CLOSED.

    A missing key raises instead of defaulting: a code default moves the effective value out of the file no reviewer
    can see it in (C12), and for `tau_cosine.value` a default of 0.0 would silently declare that nothing is ever
    absent — the worst possible failure for a trigger whose job is to speak.
    """
    cfg = load_config(path)
    gaps = cfg.get("gaps")
    if not isinstance(gaps, dict):
        raise _refuse("config/acquisition.yaml has no `gaps` mapping")
    tau = gaps.get("tau_cosine")
    if not isinstance(tau, dict):
        raise _refuse("`gaps.tau_cosine` is not a mapping")
    for key in ("value", "state", "calibration"):
        if key not in tau:
            raise _refuse("`gaps.tau_cosine." + key + "` is not declared")
    calibration = tau["calibration"]
    if not isinstance(calibration, dict):
        raise _refuse("`gaps.tau_cosine.calibration` is not a mapping")
    for key in REQUIRED_CALIBRATION:
        if key not in calibration:
            raise _refuse("`gaps.tau_cosine.calibration." + key + "` is not declared")
    if str(calibration["rule"]) not in RULES:
        raise _refuse("calibration rule " + repr(calibration["rule"]) + " is not one this module can compute "
                      + repr(RULES) + " — a new rule is code, never a declaration edit")
    for name in ("answerable", "unanswerable"):
        block = calibration.get(name)
        if not isinstance(block, dict):
            raise _refuse("`gaps.tau_cosine.calibration." + name + "` is not a mapping")
        for key in REQUIRED_POPULATION:
            if not block.get(key):
                raise _refuse("`gaps.tau_cosine.calibration." + name + "." + key + "` is not declared")
    questions = gaps.get("primitive_questions")
    if not isinstance(questions, dict):
        raise _refuse("`gaps.primitive_questions` is not a mapping — the producer cannot choose its own questions")
    for key in REQUIRED_QUESTIONS:
        if key not in questions:
            raise _refuse("`gaps.primitive_questions." + key + "` is not declared")
    sources = questions["sources"]
    if not isinstance(sources, list) or not sources:
        raise _refuse("`gaps.primitive_questions.sources` declares no source")
    for source in sources:
        for key in REQUIRED_SOURCE:
            if not source.get(key):
                raise _refuse("a `gaps.primitive_questions.sources` entry is missing `" + key + "`")
    return {
        "readings": ROOT / str(gaps.get("primitive_readings") or ""),
        "tau_value": (None if tau["value"] is None else float(tau["value"])),
        "tau_state": str(tau["state"]),
        "calibration": calibration,
        "questions": questions,
    }


def normalise(question: str) -> str:
    """Two spellings of one question are one question.

    Deliberately identical to `scripts/lib/research_ask.py#normalise` (the lane's own definition); a contract test
    pins the two together so this cannot become a second, subtly different home for "the same question".
    """
    return " ".join(str(question).lower().split())


def cosine_of(distance: float) -> float:
    """vec0's default metric is L2 and both sides are unit-norm, so cosine = 1 - d^2/2.

    MEASURED 2026-11-06 to 1.4e-7 against `dot(query, stored)` over 15 rows: the stored vectors have |v| = 1.0000, so
    the conversion is arithmetic, not an estimate. It lives here as a function because the next reader of this
    ledger must not re-derive it (it is the conversion BUG-1300 said had never been written down).
    """
    return 1.0 - (float(distance) ** 2) / 2.0


def _pointer_rows(document: Any, pointer: str) -> list[Any]:
    """Resolve a declared pointer like `queries[].query` or `probes[].text` to the list it names."""
    head, _, tail = str(pointer).partition("[].")
    node = document.get(head.replace("[]", "")) if isinstance(document, dict) else None
    if not isinstance(node, list):
        raise _refuse("pointer " + repr(pointer) + " does not resolve to a list")
    if not tail:
        return list(node)
    return [entry.get(tail) for entry in node if isinstance(entry, dict)]


def _population(block: dict[str, Any], pointer: str | None = None) -> dict[str, Any]:
    """Read one labelled population: its texts, the identity of the file, and (for probes) its quarantined rows."""
    path = ROOT / str(block["path"])
    if not path.exists():
        raise _refuse("population file " + str(block["path"]) + " does not exist")
    raw = path.read_bytes()
    document = yaml.safe_load(raw.decode("utf-8"))
    texts = [str(text) for text in _pointer_rows(document, pointer or str(block["field"])) if text]
    if not texts:
        raise _refuse("population " + str(block["path"]) + " yielded no rows at " + repr(pointer or block["field"]))
    payload = {
        "kind": str(block["kind"]),
        "path": str(block["path"]),
        "field": str(pointer or block["field"]),
        "sha256_16": hashlib.sha256(raw).hexdigest()[:16],
        "count": len(texts),
        "version": (document or {}).get("version") if isinstance(document, dict) else None,
        "texts": texts,
    }
    excluded = block.get("quarantined_field")
    if excluded:
        payload["excluded"] = [str(text) for text in _pointer_rows(document, str(excluded)) if text]
    return payload


def conditions() -> dict[str, Any]:
    """WHAT THE MEASUREMENT WAS TAKEN UNDER — an embedding model swap or a corpus change moves every cosine.

    A threshold without its conditions is a number with an expiry date nobody recorded, so every row and receipt
    carries them and `verify` compares them.
    """
    from pipeline.embeddings import EMBED_DIM, EMBED_MODEL
    from pipeline.pipeline_paths import CANONICAL_RUN, S6_VEC_PYTHON
    from pipeline.retrieve import get_conn

    conn = get_conn()
    try:
        vec_rows = int(conn.execute("SELECT count(*) FROM vec_fbs").fetchone()[0])
    except sqlite3.OperationalError as error:
        raise _refuse("vec_fbs is unreadable under " + sys.executable + " (" + str(error) + ") — this reading needs "
                      "the DECLARED vec-capable interpreter " + (S6_VEC_PYTHON or "<stage6.vec_python>")) from error
    row = conn.execute("SELECT count(*) AS total, sum(status = 'PASS') AS passing FROM fbs").fetchone()
    return {
        "embedder": str(EMBED_MODEL),
        "embed_dim": int(EMBED_DIM),
        "canonical_run": str(CANONICAL_RUN),
        "fbs_total": int(row["total"]),
        "fbs_pass": int(row["passing"] or 0),
        "vec_rows": vec_rows,
    }


def measure(conn: Any, question: str, top_k: int) -> dict[str, Any]:
    """One question's supply reading, from the SERVING reader, refusing every row that carries no distance."""
    from pipeline.retrieve import search_vector

    serving = search_vector(conn, question, limit=top_k)
    held = search_vector(conn, question, limit=top_k, include_quarantine=True)
    if not serving:
        raise _refuse("the serving index returned NO row for " + repr(question) + " — nothing to measure (a layer with "
                      "no PASS row to offer is a corpus fault, not an absent primitive)")
    if serving[0].get("distance") is None or (held and held[0].get("distance") is None):
        raise _refuse("the vector leg is unavailable: `search_vector` fell back to FTS and returned rows with no "
                      "`distance`, which would read as cosine 0.0 — run this under the declared vec interpreter")
    return {
        "cosine": cosine_of(serving[0]["distance"]),
        "cosine_k": cosine_of(serving[-1]["distance"]),
        "cosine_any": cosine_of(held[0]["distance"]) if held else None,
        "top_k": int(top_k),
        "rows": len(serving),
        "best_name": serving[0].get("name"),
        "best_status": serving[0].get("status"),
        "exists_quarantined": bool(held and held[0].get("status") != "PASS"),
    }


def questions(block: dict[str, Any]) -> list[dict[str, Any]]:
    """The questions the OS actually has, from the DECLARED sources, deduped by their normalised words."""
    cap = int(block["questions"]["max_questions"])
    seen: dict[str, dict[str, Any]] = {}
    for source in block["questions"]["sources"]:
        path = ROOT / str(source["path"])
        if not path.exists():
            raise _refuse("declared question source " + str(source["path"]) + " does not exist")
        for index, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            stripped = line.strip()
            if not stripped:
                continue
            try:
                row = json.loads(stripped)
            except json.JSONDecodeError as error:
                raise _refuse("declared question source " + str(source["path"]) + " line " + str(index)
                              + " is not JSON") from error
            text = row.get(str(source["field"])) if isinstance(row, dict) else None
            if not isinstance(text, str) or not text.strip():
                continue
            key = normalise(text)
            if key not in seen:
                seen[key] = {"query": text.strip(), "source": str(source["name"])}
    return list(seen.values())[:cap]


def _ensure(path: Path) -> None:
    """A ledger nobody has written yet does not exist; `append_lines` reads a pre-image, so seed it (house pattern)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        path.touch()


def _ledger_rows(path: Path) -> list[dict[str, Any]]:
    """Read the readings ledger, refusing (never repairing) a line this writer would have to append after."""
    if not path.exists():
        return []
    rows = []
    for index, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError as error:
            raise _refuse(str(path) + " line " + str(index) + " is not JSON — repair the artifact, never the reader "
                          "of it") from error
    return rows


def _latest(rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """The latest reading per question: file order is time order, so the last row for a question wins."""
    latest: dict[str, dict[str, Any]] = {}
    for row in rows:
        query = row.get("query")
        if not isinstance(query, str) or not query.strip() or not isinstance(row.get("cosine"), (int, float)):
            continue
        latest[str(row.get("query_norm") or normalise(query))] = row
    return latest


def _unchanged(prior: dict[str, Any] | None, stamp: dict[str, Any], tau: float | None) -> bool:
    """A reading is skipped only when the CONDITIONS and the tau are identical — otherwise it is re-measured."""
    if not prior:
        return False
    if prior.get("conditions") != stamp:
        return False
    try:
        return float(prior.get("tau") or 0.0) == float(tau or 0.0)
    except (TypeError, ValueError):
        return False


def read(block: dict[str, Any], *, write: bool = True, limit: int | None = None) -> dict[str, Any]:
    """Measure every declared question and append one row per question to the readings ledger."""
    from pipeline.retrieve import get_conn
    from scripts.lib import write_guard

    stamp = conditions()
    tau = block["tau_value"]
    conn = get_conn()
    pending = questions(block)
    if limit is not None:
        pending = pending[: int(limit)]
    latest = _latest(_ledger_rows(block["readings"]))
    rows: list[dict[str, Any]] = []
    skipped: list[str] = []
    unmeasurable: list[dict[str, str]] = []
    for item in pending:
        if _unchanged(latest.get(normalise(item["query"])), stamp, tau):
            skipped.append(item["query"])
            continue
        try:
            seen = measure(conn, item["query"], int(block["questions"]["top_k"]))
        except AcquisitionError as error:
            unmeasurable.append({"query": item["query"], "why": str(error)})
            continue
        rows.append({
            "schema_version": SCHEMA_VERSION,
            "gen_model": GEN_MODEL,
            "act": READ_ACT,
            "measured_at": datetime.now(UTC).isoformat(timespec="seconds"),
            "query": item["query"],
            "query_norm": normalise(item["query"]),
            "source": item["source"],
            "tau": tau,
            "conditions": stamp,
            **seen,
        })
    if write and rows:
        _ensure(block["readings"])
        write_guard.append_lines(block["readings"], [json.dumps(row, sort_keys=True) for row in rows], writer=WRITER)
    below = [row["query"] for row in rows if tau is not None and float(row["cosine"]) < float(tau)]
    return {
        "act": READ_ACT,
        "path": str(block["readings"].relative_to(ROOT)) if block["readings"].is_relative_to(ROOT) else str(block["readings"]),
        "tau": tau,
        "tau_state": block["tau_state"],
        "conditions": stamp,
        "measured": len(rows),
        "skipped": skipped,
        "unmeasurable": unmeasurable,
        "below_tau": below,
        "written": bool(write and rows),
    }


def calibrate(block: dict[str, Any], *, write: bool = True) -> dict[str, Any]:
    """Measure both labelled populations and derive tau — or record, with the numbers, that no tau exists.

    The rule is `midpoint_of_separated_bands`: floor = min(answerable), ceiling = max(unanswerable). tau is their
    midpoint, and ONLY if floor - ceiling >= the declared min_separation. Otherwise the populations overlap, no
    single threshold tells them apart, and the honest output is NOT_SEPARATED: the class stays unmeasured rather than
    inheriting a number that would look calibrated and fire on prose.
    """
    from pipeline.retrieve import get_conn

    calibration = block["calibration"]
    answerable = _population(calibration["answerable"])
    unanswerable = _population(calibration["unanswerable"])
    excluded = unanswerable.get("excluded") or []
    top_k = int(block["questions"]["top_k"])
    stamp = conditions()
    conn = get_conn()

    def scores(texts: list[str]) -> list[dict[str, Any]]:
        out = []
        for text in texts:
            seen = measure(conn, text, top_k)
            out.append({"text": text, "cosine": round(float(seen["cosine"]), 6)})
        out.sort(key=lambda item: item["cosine"])
        return out

    supplied = scores(answerable["texts"])
    noise = scores(unanswerable["texts"])
    noise_excluded = scores(excluded)
    floor = float(supplied[0]["cosine"])
    ceiling = float(noise[-1]["cosine"])
    separation = round(floor - ceiling, 6)
    gate = float(calibration["min_separation"])
    derived: float | None = None
    verdict = NOT_SEPARATED
    if separation >= gate:
        derived = round((floor + ceiling) / 2.0, int(calibration["round_to"]))
        if not ceiling < derived < floor:
            derived, verdict = None, NOT_SEPARATED
        else:
            verdict = CALIBRATED
    receipt = {
        "schema_version": SCHEMA_VERSION,
        "gen_model": GEN_MODEL,
        "act": CALIBRATION_ACT,
        "measured_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "rule": str(calibration["rule"]),
        "min_separation": gate,
        "round_to": int(calibration["round_to"]),
        "populations": {
            "answerable": {k: v for k, v in answerable.items() if k != "texts"} | {"scores": supplied},
            "unanswerable": {k: v for k, v in unanswerable.items() if k != "texts"} | {"scores": noise},
            "excluded": noise_excluded,
        },
        "floor": floor,
        "ceiling": ceiling,
        "separation": separation,
        "tau": derived,
        "verdict": verdict,
        "declared_value": block["tau_value"],
        "declared_state": block["tau_state"],
        "conditions": stamp,
    }
    if write:
        from scripts.lib import write_guard

        target = ROOT / str(calibration["receipt"])
        _ensure(target)
        write_guard.append_lines(target, [json.dumps(receipt, sort_keys=True)], writer=WRITER)
        receipt["path"] = str(calibration["receipt"])
    return receipt


def verify(block: dict[str, Any]) -> dict[str, Any]:
    """Does the DECLARED tau still sit inside a separated band, measured now?

    This is the anti-drift consumer: a corpus that grew, an embedder that changed, or a ruler whose file was edited
    moves the band, and a threshold nobody re-derived would keep firing (or keep silent) while looking reviewed.
    """
    fresh = calibrate(block, write=False)
    faults: list[str] = []
    declared = block["tau_value"]
    if fresh["verdict"] != CALIBRATED:
        faults.append("the populations no longer separate (floor " + str(fresh["floor"]) + " / ceiling "
                      + str(fresh["ceiling"]) + " / separation " + str(fresh["separation"]) + " < "
                      + str(fresh["min_separation"]) + ")")
    if declared is None:
        faults.append("`gaps.tau_cosine.value` is not declared")
    elif fresh["verdict"] == CALIBRATED:
        if not float(fresh["ceiling"]) < float(declared) < float(fresh["floor"]):
            faults.append("the declared tau " + str(declared) + " is not inside the measured band ("
                          + str(fresh["ceiling"]) + ", " + str(fresh["floor"]) + ")")
        if float(declared) != float(fresh["tau"]):
            faults.append("the declared tau " + str(declared) + " no longer equals the derived midpoint "
                          + str(fresh["tau"]) + " — re-calibrate and record the new value")
    if str(block["tau_state"]) != CALIBRATED:
        faults.append("`gaps.tau_cosine.state` is " + repr(block["tau_state"]) + ", not " + CALIBRATED)
    return {"ok": not faults, "faults": faults, "fresh": fresh}


def render(record: dict[str, Any]) -> None:
    """The human voice: what was measured, under what conditions, and what it means."""
    act = record.get("act")
    if act == READ_ACT:
        print("primitive readings — can the layer back these questions?")
        print("  tau " + str(record["tau"]) + " (" + str(record["tau_state"]) + "), k=" + str(record["conditions"]["fbs_pass"])
              + " PASS row(s) of " + str(record["conditions"]["fbs_total"]) + ", vec " + str(record["conditions"]["vec_rows"]))
        print("  measured " + str(record["measured"]) + ", skipped unchanged " + str(len(record["skipped"]))
              + ", unmeasurable " + str(len(record["unmeasurable"])))
        for row in record.get("rows") or []:
            gate = "BELOW" if row["query"] in record["below_tau"] else "ok   "
            held = "n/a" if row["cosine_any"] is None else f"{row['cosine_any']:.4f}"
            print(f"  {gate} {row['cosine']:.4f}  (held-only {held})  {row['query'][:64]}")
        for query in ([] if record.get("rows") else record["below_tau"]):
            print("  BELOW tau: " + query)
        for row in record["unmeasurable"]:
            print("  UNMEASURABLE: " + row["query"] + " — " + row["why"])
        print("  ledger: " + str(record["path"]) + (" (appended)" if record["written"] else " (not written)"))
        return
    if act == CALIBRATION_ACT:
        print("primitive calibration — " + str(record["verdict"]))
        print("  answerable   n=" + str(record["populations"]["answerable"]["count"]) + " floor=" + str(record["floor"])
              + "  (" + str(record["populations"]["answerable"]["path"]) + " sha " + str(record["populations"]["answerable"]["sha256_16"]) + ")")
        print("  unanswerable n=" + str(record["populations"]["unanswerable"]["count"]) + " ceiling=" + str(record["ceiling"])
              + "  (" + str(record["populations"]["unanswerable"]["path"]) + " sha " + str(record["populations"]["unanswerable"]["sha256_16"]) + ")")
        if record["populations"].get("excluded"):
            print("  quarantined  n=" + str(len(record["populations"]["excluded"])) + " — measured, not allowed to move the ceiling")
        print("  separation " + str(record["separation"]) + " (needs >= " + str(record["min_separation"]) + ")")
        print("  derived tau " + str(record["tau"]) + "; declared " + str(record["declared_value"])
              + " (" + str(record["declared_state"]) + ")")
        if record.get("path"):
            print("  receipt: " + str(record["path"]))
        return
    print(json.dumps(record, indent=2, sort_keys=True))


def main(argv: list[str] | None = None) -> int:
    """CLI: `read` (default), `calibrate`, `verify`."""
    parser = argparse.ArgumentParser(description="primitive_absence readings and tau calibration (T-335, D-3346)")
    parser.add_argument("verb", nargs="?", default="read", choices=["read", "calibrate", "verify"])
    parser.add_argument("--query", action="append", default=[], help="measure one question ad hoc (read only)")
    parser.add_argument("--limit", type=int, default=None, help="measure at most N declared questions")
    parser.add_argument("--no-write", action="store_true", help="measure without appending to the ledger")
    parser.add_argument("--json", action="store_true", help="machine voice")
    args = parser.parse_args(argv)

    try:
        block = knobs()
        if args.verb == "calibrate":
            record = calibrate(block, write=not args.no_write)
            (render if not args.json else lambda r: print(json.dumps(r, indent=2, sort_keys=True)))(record)
            return 0 if record["verdict"] == CALIBRATED else 2
        if args.verb == "verify":
            result = verify(block)
            if args.json:
                print(json.dumps(result, indent=2, sort_keys=True))
            else:
                print(("ok " if result["ok"] else "FAIL ") + "tau " + str(block["tau_value"]) + " vs a fresh measurement")
                for fault in result["faults"]:
                    print("  !! " + fault)
                render(result["fresh"])
            return 0 if result["ok"] else 1
        if args.query:
            record = _ad_hoc(block, args.query)
        else:
            record = read(block, write=not args.no_write, limit=args.limit)
        (render if not args.json else lambda r: print(json.dumps(r, indent=2, sort_keys=True)))(record)
        return 2 if record["unmeasurable"] else 0
    except AcquisitionError as error:
        print("REFUSED: " + str(error))
        return 1


def _ad_hoc(block: dict[str, Any], queries: list[str]) -> dict[str, Any]:
    """Measure questions given on the command line WITHOUT writing them: an operator's question, not a reading."""
    from pipeline.retrieve import get_conn

    stamp = conditions()
    conn = get_conn()
    rows = []
    for query in queries:
        seen = measure(conn, query, int(block["questions"]["top_k"]))
        rows.append({"query": query, "tau": block["tau_value"], **seen})
    below = [row["query"] for row in rows
             if block["tau_value"] is not None and float(row["cosine"]) < float(block["tau_value"])]
    return {
        "act": READ_ACT,
        "path": "<ad hoc: nothing written>",
        "tau": block["tau_value"],
        "tau_state": block["tau_state"],
        "conditions": stamp,
        "measured": len(rows),
        "skipped": [],
        "unmeasurable": [],
        "below_tau": below,
        "written": False,
        "rows": rows,
    }


if __name__ == "__main__":
    raise SystemExit(main())
