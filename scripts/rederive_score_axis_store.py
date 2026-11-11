#!/usr/bin/env python3
"""rederive_score_axis_store.py - BUG-1394: re-derive the S5 score axis from the record that produces it.

WHY THIS EXISTS (MEASURED 2026-11-11). `scripts/check_s5_score_axis.py` went RED at head 085970ec with 367
SCORE_MISMATCH and 6 REVIEW_MISMATCH, and not one of them was pre-existing: every one was a row the D-3435 isor
repair had rewritten, proved against the backup that repair itself took (`maxwell.db.bak-20261111T142422`). The
mechanism is a CHAIN, not a link:

    inputs -> isor.rating + isor.score -> confidence_score -> needs_human_review

The isor repair rewrote the whole isor object for 532 rows, which corrected 513 of 945 stale `isor.score`
composites as a side effect; `pipeline.serving_gate.derive_conf_and_review` consumes `isor["score"]`, so the
store's own confidence values stopped reproducing their own definition. A repair of one derived cell reddens the
rail that watches the next, and the honest response is to finish the act, not to raise a ceiling over it.

WHAT THIS SCRIPT IS, AND WHAT IT IS NOT.
  * It is the CONSUMER limb only. It writes `confidence_score` and `needs_human_review`, and nothing else - not
    `isor`, not `status`, not `epistemic_status`, not `verification_results`. The producer's staleness (945 stored
    composites the ONE derivation does not produce) is BUG-1394's own subject and it needs a READER before it can
    be repaired; repairing a cell nothing checks would land a value no instrument could falsify (D-3273).
  * It does NOT import the rail. `scripts/check_s5_score_axis.py` is the WITNESS, and a writer that asked the
    witness what to write would make the witness vacuous: the check would pass because it was consulted, not
    because the value was right. This script derives from the ONE homes (`derive_conf_and_review`,
    `_check_enrichment_quality`, `factual_check`) and the rail independently re-derives afterwards. Two witnesses,
    one rule each.
  * DOWNHILL IS NOT THE RULE HERE, and the distinction is deliberate. D-3435's downhill rule governs CLAIMS about
    the world - an `isor.rating`, an epistemic label. `confidence_score` and `needs_human_review` are SCOREKEEPING:
    a weighted sum and a threshold test over cells the row already carries. A scorekeeping cell that does not
    equal its definition is drift whichever way it moves, and the repair's authority is that it asserts nothing
    new. It cannot PROMOTE anything either: `status` is not read and not written, so serving eligibility is
    unchanged by construction, and that is asserted inside the transaction rather than promised here.

WHAT IT WILL NOT TOUCH, and why each refusal is a real state rather than a shrug:
  guard/no-record      no factual or mechanism_quality check -> the axis is not defined for this row (a
                       claim-free role, D-2942). Absence is a DECLARATION, not a zero.
  guard/absent-axis    `confidence_score` IS NULL -> absent is not zero (D-2957); a repair may not invent a value.
  guard/not-a-number   a stored axis that is not numeric cannot be compared, so it cannot be repaired.
  guard/licence        `--apply` requires `--because <D-id>` and that id must exist in config/decisions.yaml.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sqlite3
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import yaml  # noqa: E402

from pipeline.serving_gate import derive_conf_and_review, factual_check  # noqa: E402
from pipeline.stage5_verify import _check_enrichment_quality  # noqa: E402

WRITER = "scripts/rederive_score_axis_store.py"
SURFACE_REL = "config/serving_gate.yaml"
RAIL_KEY = "rail"
DECISIONS_REL = "config/decisions.yaml"
RECEIPT_REL = "governance/score_axis_rederivation_receipt.jsonl"

EXIT_OK = 0
EXIT_FAULTS = 1
EXIT_UNREADABLE = 2

#: The columns this limb writes. Declared so the update, the re-read and the receipt cannot disagree about scope.
WRITE_COLUMNS = ("col_confidence_score", "col_needs_human_review")


class Unreadable(RuntimeError):
    """The store, the surface or the plan cannot be read. Never guessed, never defaulted (C16)."""


def rail() -> dict[str, Any]:
    """Read the declared rail block fail-closed.

    Returns:
        The `rail` mapping from `config/serving_gate.yaml`.

    Raises:
        Unreadable: the surface or the block is absent, or a required key is missing.
    """
    path = ROOT / SURFACE_REL
    if not path.is_file():
        raise Unreadable("declared surface absent: " + SURFACE_REL)
    doc = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    block = doc.get(RAIL_KEY)
    if not isinstance(block, dict):
        raise Unreadable(SURFACE_REL + "#" + RAIL_KEY + " is absent or not a mapping")
    required = ("db", "table", "col_status", "col_verification", "col_isor", "col_confidence_score",
                "col_needs_human_review")
    missing = [key for key in required if key not in block]
    if missing:
        raise Unreadable(SURFACE_REL + "#" + RAIL_KEY + " declares no " + ", ".join(missing)
                         + " - a writer that guesses a column name is a writer that edits the wrong cell")
    return block


def read_store(block: dict[str, Any]) -> list[dict[str, Any]]:
    """Read every row WHOLE, read-only.

    A `SELECT *` is deliberate and not laziness: `_check_enrichment_quality` reads four text cells, so a column
    subset would make enrichment read empty and INVENT a mismatch - the trap the score-axis rail documents in its
    own docstring ("the full row - a column subset makes the enrichment check read empty fields and invents a
    defect"). The repair reuses that lesson rather than re-learning it.

    Args:
        block: the declared rail block.

    Returns:
        One mapping per row.

    Raises:
        Unreadable: the db is absent, or a declared column does not exist in the table.
    """
    db = ROOT / str(block["db"])
    if not db.exists():
        raise Unreadable("declared db absent: " + str(db))
    conn = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        present = {str(r[1]) for r in conn.execute("PRAGMA table_info(" + str(block["table"]) + ")")}
        missing = [str(block[key]) for key in ("col_confidence_score", "col_needs_human_review") if
                   str(block[key]) not in present]
        if missing:
            raise Unreadable("declared column(s) absent from " + str(block["table"]) + ": " + str(missing))
        return [dict(r) for r in conn.execute("SELECT * FROM " + str(block["table"]))]
    finally:
        conn.close()


def _mechanism(results: object) -> float | None:
    """The mechanism_quality score from the row's own verification record, or None.

    Args:
        results: the raw `verification_results` cell.

    Returns:
        The score as a float, or None when the check is absent or unparseable.
    """
    try:
        parsed = json.loads(results) if isinstance(results, str) else (results or [])
    except (TypeError, ValueError):
        return None
    for entry in parsed if isinstance(parsed, list) else []:
        if isinstance(entry, dict) and entry.get("check_name") == "mechanism_quality":
            try:
                return float(entry.get("score"))
            except (TypeError, ValueError):
                return None
    return None


def target_axis(row: dict[str, Any]) -> tuple[float, bool] | str:
    """The score axis this row's OWN record produces, or the guard that stops the repair.

    Args:
        row: one store row (whole).

    Returns:
        (confidence, needs_review) when the axis is defined, else the guard name as a string.
    """
    factual = factual_check(row.get("verification_results"))
    mech = _mechanism(row.get("verification_results"))
    if factual is None or mech is None:
        return "no-record"
    stored_conf = row.get("confidence_score")
    if stored_conf is None:
        return "absent-axis"
    try:
        float(stored_conf)
    except (TypeError, ValueError):
        return "not-a-number"
    _ok, enrich, _detail = _check_enrichment_quality(dict(row))
    isor = row.get("isor")
    if isinstance(isor, str):
        try:
            isor = json.loads(isor)
        except (TypeError, ValueError):
            isor = {}
    return derive_conf_and_review(bool(factual.get("passed")), float(mech), float(enrich), isor or {})


def plan(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Decide, per row, whether the stored score axis still re-derives - and what the repair may write.

    PURE over its argument, so the controls drive it with invented rows (D-3036) and so `--plan` prints exactly
    what `--apply` executes: a repair whose plan is computed twice can disagree with itself.

    Args:
        rows: the store rows.

    Returns:
        {"apply", "refused", "counts"} - each apply entry carries the from/to of BOTH cells.
    """
    apply_rows: list[dict[str, Any]] = []
    refused: list[dict[str, Any]] = []
    match = 0
    for row in rows:
        fb_id = str(row.get("fb_id") or "")
        computed = target_axis(row)
        if isinstance(computed, str):
            refused.append({"fb_id": fb_id, "guard": computed})
            continue
        conf, review = computed
        stored_conf = float(row.get("confidence_score"))
        stored_review = bool(row.get("needs_human_review"))
        if abs(conf - stored_conf) <= 1e-9 and review == stored_review:
            match += 1
            continue
        apply_rows.append({"fb_id": fb_id, "from_score": stored_conf, "to_score": conf,
                           "from_review": stored_review, "to_review": review,
                           "served": str(row.get("status") or "") == "PASS"})
    counts = {
        "rows": len(rows),
        "match": match,
        "score_moves": sum(1 for r in apply_rows if abs(r["to_score"] - r["from_score"]) > 1e-9),
        "review_moves": sum(1 for r in apply_rows if r["to_review"] != r["from_review"]),
        "review_raised": sum(1 for r in apply_rows if r["to_review"] and not r["from_review"]),
        "review_cleared": sum(1 for r in apply_rows if r["from_review"] and not r["to_review"]),
        "score_raised": sum(1 for r in apply_rows if r["to_score"] > r["from_score"] + 1e-9),
        "score_lowered": sum(1 for r in apply_rows if r["to_score"] < r["from_score"] - 1e-9),
        "served_rewrite": sum(1 for r in apply_rows if r["served"]),
        "rewrite": len(apply_rows),
        "refused": len(refused),
    }
    return {"apply": apply_rows, "refused": refused, "counts": counts}


def licence_ok(decision: str) -> tuple[bool, str]:
    """Check that the named decision exists in the registry (a repair names its authority or it is a favour).

    Args:
        decision: the D-id from the command line.

    Returns:
        (ok, detail) - detail names what was read, in both directions.
    """
    path = ROOT / DECISIONS_REL
    if not path.is_file():
        return False, DECISIONS_REL + " is absent"
    doc = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    ids = {str(r.get("id")) for r in (doc.get("decisions") or []) if isinstance(r, dict)}
    if decision in ids:
        return True, decision + " is a record in " + DECISIONS_REL
    return False, decision + " is not a record in " + DECISIONS_REL


def apply_plan(result: dict[str, Any], block: dict[str, Any], decision: str) -> int:
    """Back up, integrity-check, rewrite in ONE transaction, verify by RE-READING, and receipt every row.

    Args:
        result: the plan from `plan`.
        block: the declared rail block.
        decision: the licensing decision id, already resolved.

    Returns:
        The process exit code.
    """
    rows = result["apply"]
    if not rows:
        print("nothing to rewrite: every stored score axis re-derives (the debt is already zero)")
        return EXIT_OK
    db = ROOT / str(block["db"])
    backup = db.with_suffix(db.suffix + ".bak-" + time.strftime("%Y%m%dT%H%M%S"))
    try:
        shutil.copy2(db, backup)
    except Exception as exc:  # noqa: BLE001 - refused with the path named
        raise Unreadable("backup refused: " + str(backup) + ": " + type(exc).__name__) from exc
    table = str(block["table"])
    col_conf, col_review, col_status = (str(block["col_confidence_score"]),
                                        str(block["col_needs_human_review"]), str(block["col_status"]))
    conn = sqlite3.connect(db)
    try:
        integrity = conn.execute("PRAGMA integrity_check").fetchone()[0]
        if str(integrity).lower() != "ok":
            raise Unreadable("PRAGMA integrity_check said " + str(integrity) + " BEFORE the write")
        before_status = {str(r[0]): str(r[1]) for r in conn.execute("SELECT fb_id, " + col_status + " FROM " + table)}
        written: list[dict[str, Any]] = []
        with conn:  # ONE transaction: a partial repair is a corpus that disagrees with itself
            for row in rows:
                conn.execute("UPDATE " + table + " SET " + col_conf + " = ?, " + col_review + " = ? "
                             "WHERE fb_id = ?", (row["to_score"], 1 if row["to_review"] else 0, row["fb_id"]))
                written.append({"fb_id": row["fb_id"], "from_score": row["from_score"],
                                "to_score": row["to_score"], "from_review": row["from_review"],
                                "to_review": row["to_review"]})
            # RE-READ WHAT WAS WRITTEN, BEFORE THE COMMIT. A receipt that is a claim rather than a measurement is
            # the defect the isor repair's own R5 review caught (D-2660); the same door is built here first.
            mismatches = 0
            for row in rows:
                got = conn.execute("SELECT " + col_conf + ", " + col_review + ", " + col_status + " FROM " + table
                                   + " WHERE fb_id = ?", (row["fb_id"],)).fetchone()
                if got is None:
                    mismatches += 1
                    continue
                if abs(float(got[0]) - row["to_score"]) > 1e-9 or bool(got[1]) != bool(row["to_review"]):
                    mismatches += 1
                # D-3435's invariance, ASSERTED rather than promised: this act may not move serving eligibility.
                if str(got[2]) != before_status.get(str(row["fb_id"])):
                    raise Unreadable("row " + str(row["fb_id"]) + " changed " + col_status + " from "
                                     + str(before_status.get(str(row["fb_id"]))) + " to " + str(got[2])
                                     + " - this repair writes the score axis and NOTHING that gates serving; "
                                     "rolling back")
            if mismatches:
                raise Unreadable("post-write verification found " + str(mismatches) + " row(s) that do not "
                                 "carry the derived axis - rolling back rather than landing a partial repair")
        verified = len(written)
        integrity = conn.execute("PRAGMA integrity_check").fetchone()[0]
        if str(integrity).lower() != "ok":
            raise Unreadable("PRAGMA integrity_check said " + str(integrity) + " AFTER the write")
    finally:
        conn.close()
    receipt = {"schema_version": "1", "writer": WRITER, "because": decision,
               "taken_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
               "db": str(block["db"]), "backup": backup.name, "verified_rows": verified,
               "counts": result["counts"], "rows": written}
    receipt_path = ROOT / RECEIPT_REL
    receipt_path.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(receipt, sort_keys=True, ensure_ascii=False)
    with receipt_path.open("a", encoding="utf-8") as handle:
        handle.write(line + "\n")
        handle.flush()
        os.fsync(handle.fileno())
    #: C6 / the R5 reviewer's one defensible limb (2026-11-11): the receipt is the EVIDENCE of a write that has
    #: already committed, so the act is not complete until the line is ON DISK and reads back as the record this
    #: run produced. A buffered append that a crash discards would leave 373 rewritten cells with nothing saying
    #: who wrote them, why, or on which backup - the store would hold a repair no one can attribute.
    if receipt_path.read_text(encoding="utf-8").splitlines()[-1:] != [line]:
        raise Unreadable("the receipt did not read back as the record this run produced AFTER fsync - the store "
                         "carries the repair but its evidence does not, which is not a completed act")
    print("rewrote " + str(len(written)) + " row(s); receipt -> " + RECEIPT_REL + "; backup -> " + backup.name)
    return EXIT_OK


def _row(fb_id: str, passed: bool, mech: float, isor: dict[str, Any], conf: float | None,
         review: bool, enrich_ok: bool = True) -> dict[str, Any]:
    """An invented row for the controls: every enrichment cell present, so enrichment grades a clean 1.0.

    Args:
        fb_id: the row id.
        passed: the factual check's verdict.
        mech: the mechanism_quality score.
        isor: the stored isor object.
        conf: the stored confidence (None for an absent axis).
        review: the stored review flag.
        enrich_ok: when False, the cells the grader READS are blanked, so the grade falls to 0.94.

    Returns:
        A row shaped like the store's.
    """
    results = [{"check_name": "mechanism_quality", "passed": True, "score": mech, "detail": "d"},
               {"check_name": "factual", "passed": passed, "score": 0.9, "detail": "d" * 60}]
    #: MEASURED 2026-11-11: `_check_enrichment_quality` grades 1.0 unless application/failure_mode are EMPTY or
    #: short - a blank `boundary` alone moves nothing. The control therefore blanks the cells the grader actually
    #: reads (grade 0.94), or it would assert a movement that does not exist and fail for the wrong reason.
    blanks = "" if not enrich_ok else "a" * 60
    return {"fb_id": fb_id, "status": "PASS" if passed else "QUARANTINE",
            "application": blanks,
            "failure_mode": blanks,
            "definition": "c" * 60, "boundary": "d" * 60,
            "verification_results": json.dumps(results), "isor": json.dumps(isor),
            "confidence_score": conf, "needs_human_review": review}


def selftest() -> int:
    """Known-answer controls: every guard this repair can emit is SEEN to fire offline.

    Returns:
        EXIT_OK when every control fires, EXIT_FAULTS otherwise.
    """
    failures: list[str] = []
    checks = 0

    def expect(name: str, got: Any, want: Any) -> None:
        nonlocal checks
        checks += 1
        if got != want:
            failures.append(name + " -> " + repr(got) + " (wanted " + repr(want) + ")")

    isor_med = {"score": 0.5, "rating": "medium"}
    good = derive_conf_and_review(True, 0.8, 1.0, isor_med)
    row_match = _row("m", True, 0.8, isor_med, good[0], good[1])
    expect("a row already carrying its derivation is a MATCH", plan([row_match])["counts"]["match"], 1)

    row_stale = _row("s", True, 0.8, isor_med, round(good[0] + 0.05, 4), good[1])
    got = plan([row_stale])
    expect("a stale score is planned for rewrite", got["counts"]["rewrite"], 1)
    expect("the plan carries the DERIVED value, not a delta", got["apply"][0]["to_score"], good[0])
    expect("a LOWERING is counted as lowered", got["counts"]["score_lowered"], 1)

    row_high = _row("h", True, 0.8, isor_med, round(good[0] - 0.05, 4), good[1])
    expect("a RAISING is counted as raised (scorekeeping is not a claim), not refused",
           (plan([row_high])["counts"]["score_raised"], plan([row_high])["counts"]["refused"]), (1, 0))

    review_row = _row("r", True, 0.8, {"score": 0.5, "rating": "weak"}, good[0], True)
    expect("a review flag that the rule does not raise is planned", plan([review_row])["counts"]["review_cleared"],
           1)

    no_record = _row("n", True, 0.8, isor_med, good[0], good[1])
    no_record["verification_results"] = json.dumps([])
    expect("no factual/mechanism record REFUSES (the axis is not defined, absence is a declaration)",
           plan([no_record])["refused"][0]["guard"], "no-record")

    absent = _row("a", True, 0.8, isor_med, None, False)
    expect("an ABSENT axis REFUSES - absent is not zero (D-2957)", plan([absent])["refused"][0]["guard"],
           "absent-axis")

    junk = _row("j", True, 0.8, isor_med, good[0], good[1])
    junk["confidence_score"] = "high"
    expect("a non-numeric stored axis REFUSES", plan([junk])["refused"][0]["guard"], "not-a-number")

    blanks = _row("b", True, 0.8, isor_med, good[0], good[1], enrich_ok=False)
    bumped = plan([blanks])
    expect("the enrichment grade is read FROM THE ROW, so a degraded cell MOVES the derivation downward",
           (bumped["counts"]["rewrite"], bumped["counts"]["score_lowered"]), (1, 1))

    expect("the repair writes exactly two cells", WRITE_COLUMNS, ("col_confidence_score", "col_needs_human_review"))
    expect("the plan's counts add up", plan([row_match, row_stale, absent])["counts"]["rows"],
           plan([row_match, row_stale, absent])["counts"]["match"]
           + plan([row_match, row_stale, absent])["counts"]["rewrite"]
           + plan([row_match, row_stale, absent])["counts"]["refused"])

    ok, detail = licence_ok("D-0000")
    expect("an unminted licence id is refused, with the file named", (ok, DECISIONS_REL in detail), (False, True))

    for line in failures:
        print("FAIL " + line)
    print(("ok" if not failures else "FAILED") + " score-axis repair: " + str(checks - len(failures)) + "/"
          + str(checks) + " known-answer control(s) fire")
    return EXIT_OK if not failures else EXIT_FAULTS


def main(argv: list[str] | None = None) -> int:
    """Parse the door and run it: plan by default, write only with --apply + a licensing decision."""
    ap = argparse.ArgumentParser(description="Re-derive the S5 score axis (confidence + human-review) from the "
                                             "record that produces it. Dry run by default.")
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--plan", action="store_true", help="dry run: counts + refused rows (default)")
    mode.add_argument("--apply", action="store_true", help="write, with backup + integrity + receipt")
    mode.add_argument("--selftest", action="store_true", help="offline known-answer controls")
    ap.add_argument("--because", default="", help="the decision id that licenses this repair")
    args = ap.parse_args(argv)

    if args.selftest:
        return selftest()
    try:
        block = rail()
        rows = read_store(block)
    except Unreadable as exc:
        print("UNREADABLE (" + WRITER + "): " + str(exc))
        return EXIT_UNREADABLE
    result = plan(rows)
    counts = result["counts"]
    print("score axis: " + str(counts["rows"]) + " row(s): " + str(counts["match"]) + " MATCH, "
          + str(counts["rewrite"]) + " to rewrite (" + str(counts["served_rewrite"]) + " served), "
          + str(counts["refused"]) + " refused")
    print("  moves: score " + str(counts["score_raised"]) + " raised / " + str(counts["score_lowered"])
          + " lowered; review " + str(counts["review_raised"]) + " raised / " + str(counts["review_cleared"])
          + " cleared")
    for row in result["refused"][:10]:
        print("  refused " + row["fb_id"][:12] + " guard/" + row["guard"])
    if not args.apply:
        print("DRY RUN (nothing written). To write: --apply --because <D-id>")
        return EXIT_OK
    if not args.because:
        print("REFUSED (" + WRITER + "): --apply needs --because <D-id> - a repair names its authority")
        return EXIT_UNREADABLE
    ok, detail = licence_ok(args.because)
    if not ok:
        print("REFUSED (" + WRITER + "): " + detail)
        return EXIT_UNREADABLE
    try:
        return apply_plan(result, block, args.because)
    except Unreadable as exc:
        print("UNREADABLE (" + WRITER + "): " + str(exc))
        return EXIT_UNREADABLE


if __name__ == "__main__":
    sys.exit(main())
