#!/usr/bin/env python3
"""check_feedback_parity.py - D-3555: the D2130 feedback loop is RETIRED, and the absence is MEASURED.

WHY THIS RAIL CHANGED ITS SUBJECT. Until 2026-11-18 this rail proved "the cache equals its ledger" (D-2642/D-2989).
Measured on the live store, both sides were EMPTY - `fb_feedback` DOES NOT EXIST and `fbs.feedback_score` is NULL on
7,649/7,649 rows - so the rail returned green for the parity of nothing with nothing, and a green rail on a dead loop
reads as a working loop (BUG-1589). The loop is now retired (D-3555, owner word), and its retirement is what this
rail proves. A retirement nobody measures is a comment.

WHAT IT PROVES (four facts, then the store):
  1. NO LEDGER: the table `fb_feedback` does not exist. If it APPEARS, something is writing ratings with no declared
     producer - the BUG-511 class (a reader branching on a value nothing writes) in reverse.
  2. NO STORED SCORE: `feedback_score` is NULL on every row and `feedback_count` is 0 on every row. A non-NULL score
     is a value with NO home (its only writer was retired), so it is DRIFT, never "finally measured".
  3. NO DECLARED WRITER: config/feedback.yaml no longer declares a ledger, an aggregate, a writer or a threshold set;
     it DOES still declare the serving prior and the wire shape. Both directions are checked - a retirement that
     also swept away the SURVIVOR would be a different defect, and a survivor is not a loop.
  4. THE RETIREMENT NAMES ITS MEASUREMENT: decision id, date, measured row count and measured non-NULL count. A
     retirement block with no numbers is a comment.

Then the LIVE arm reads the real store READ-ONLY (`?mode=ro`; the store carries a vec0 virtual table, so an open
without the extension would raise `no such module: vec0` and kill the rail on its first run).

Exit: 0 ok | 1 defect. Never 2: nothing here is owner-owed - an absence either holds or it does not.
"""
from __future__ import annotations

import sqlite3
import sys
import tempfile
from pathlib import Path

import yaml

REPO: Path = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from pipeline.pipeline_paths import DB_PATH  # noqa: E402

PREFIX: str = "check-feedback-parity"
EXIT_OK, EXIT_DEFECT = 0, 1
LEDGER: str = "fb_feedback"
#: The policy keys the RETIREMENT removed. Named here so a re-introduction is a red rail, not a silent revival.
RETIRED_KEYS: tuple[str, ...] = ("ledger", "aggregate", "thresholds")
#: The policy keys the retirement MUST NOT have removed: the serving prior is read fail-closed by pipeline/retrieve.py
#: at IMPORT time, and the wire shape is asserted against pipeline/feedback.py::WIRE_KEYS by check_served_fields.
SURVIVOR_KEYS: tuple[str, ...] = ("serving.neutral_prior", "wire.keys", "absence.shape")
#: The declared controls. The selftest JOINS this tuple to the labels it actually evaluated (two ways): a control that
#: fires without being declared, and a declaration that never fires, are both faults - a count that can drift
#: silently is not a count.
CONTROL_LABELS: tuple[str, ...] = (
    "absence_is_clean_when_the_ledger_is_absent",
    "a_present_ledger_is_a_defect",
    "a_stored_score_is_a_defect",
    "a_count_without_a_score_is_a_defect",
    "a_reintroduced_writer_is_a_defect",
    "a_retirement_without_its_measurement_is_a_defect",
    "the_surviving_prior_is_required",
)


def policy() -> dict:
    """The declared policy (config/feedback.yaml) - read, never restated (C12)."""
    return yaml.safe_load((REPO / "config" / "feedback.yaml").read_text(encoding='utf-8')) or {}


def dotted(doc: dict, path: str) -> object:
    """Walk a dotted path; `None` when any segment is absent (the caller decides whether absence is the answer)."""
    node: object = doc
    for part in path.split("."):
        if not isinstance(node, dict) or part not in node:
            return None
        node = node[part]
    return node


def ledger_present(conn: sqlite3.Connection) -> bool:
    """Whether the retired ledger table exists in this store. The ABSENCE is the quiescent state."""
    return conn.execute(
        "SELECT COUNT(*) FROM sqlite_master WHERE type = 'table' AND name = ?", (LEDGER,)
    ).fetchone()[0] > 0


def score_shape(conn: sqlite3.Connection) -> tuple[int, int, int]:
    """(rows, non-NULL scores, non-zero counts) for the cache columns the retirement froze."""
    return tuple(
        int(v or 0)
        for v in conn.execute(
            "SELECT COUNT(*), SUM(CASE WHEN feedback_score IS NOT NULL THEN 1 ELSE 0 END),"
            " SUM(CASE WHEN feedback_count IS NOT NULL AND feedback_count <> 0 THEN 1 ELSE 0 END) FROM fbs"
        ).fetchone()
    )


def absence_faults(conn: sqlite3.Connection) -> list[str]:
    """The three STORE facts: no ledger, no stored score, no count that implies a score."""
    faults: list[str] = []
    if ledger_present(conn):
        faults.append(
            f"the RETIRED ledger table `{LEDGER}` EXISTS - ratings are being recorded with no declared producer"
            " (D-3555 retired it; a reappearing table means someone re-opened the loop without a decision)"
        )
    rows, nonnull, counted = score_shape(conn)
    if nonnull:
        faults.append(
            f"{nonnull} of {rows} row(s) carry a NON-NULL feedback_score - a value with NO home since D-3555"
            " retired its only writer; that is drift, not a measurement (the BUG-511 class, inverted)"
        )
    if counted:
        faults.append(
            f"{counted} of {rows} row(s) carry a NON-ZERO feedback_count - a count whose score column is empty is"
            " the cannot-tell-from-zero-0 shape D-2957 declared (absence must be NULL AND count 0)"
        )
    return faults


def policy_faults(pol: dict) -> list[str]:
    """The two policy facts: the loop's keys are GONE and the SURVIVORS are still declared (both directions)."""
    faults: list[str] = []
    for key in RETIRED_KEYS:
        if key in pol:
            faults.append(
                f"config/feedback.yaml still declares `{key}` - D-3555 retired the loop; a surviving declaration is"
                " a policy nothing enforces, and it re-opens the door this rail exists to hold shut"
            )
    retired: dict = pol.get("retirement") or {}
    missing: list[str] = [k for k in ("decision", "date", "measured_rows", "measured_nonnull_scores")
                          if retired.get(k) in (None, "")]
    if missing:
        faults.append(
            "config/feedback.yaml#retirement is missing " + repr(missing) + " - a retirement that names no decision"
            " and no measurement is a comment, not a record (T-101/D-3555)"
        )
    for key in SURVIVOR_KEYS:
        if dotted(pol, key) is None:
            faults.append(
                f"config/feedback.yaml no longer declares `{key}` - the retirement removed a SURVIVOR:"
                " `serving.neutral_prior` is read fail-closed by pipeline/retrieve.py at import time, and the wire"
                " keys are the owner-granted payload contract (T-107/D-2994)"
            )
    return faults


def _fixture(rows: int, scores: int, counts: int, ledger: bool) -> sqlite3.Connection:
    """A REAL fixture store in the system temp - never inside the synced tree (BUG-537)."""
    path: Path = Path(tempfile.mkdtemp(prefix="feedback_absence_")) / "fixture.db"
    con = sqlite3.connect(str(path))
    con.execute("CREATE TABLE fbs (fb_id TEXT PRIMARY KEY, feedback_score REAL, feedback_count INTEGER DEFAULT 0)")
    for i in range(rows):
        con.execute(
            "INSERT INTO fbs (fb_id, feedback_score, feedback_count) VALUES (?, ?, ?)",
            (f"fb-{i}", 0.8 if i < scores else None, 3 if i < counts else 0),
        )
    if ledger:
        con.execute(f"CREATE TABLE {LEDGER} (id INTEGER PRIMARY KEY, fb_id TEXT, rating REAL)")
    con.commit()
    return con


def controls() -> list[tuple[str, str]]:
    """The known answers, each driving a different guard. Returns (label, failure) pairs that must stay empty.

    Every check RECORDS its label, so the selftest can join what was declared to what was evaluated.
    """
    failures: list[tuple[str, str]] = []
    evaluated: list[str] = []

    def seen(label: str, condition: bool, detail: str) -> None:
        evaluated.append(label)
        if not condition:
            failures.append((label, detail))

    clean = absence_faults(_fixture(3, 0, 0, False))
    seen("absence_is_clean_when_the_ledger_is_absent", clean == [],
         f"a quiescent store reported {clean} - the guard would fire on the CORRECT state")

    seen("a_present_ledger_is_a_defect",
         any(LEDGER in f for f in absence_faults(_fixture(3, 0, 0, True))),
         "a store WITH the retired ledger table passed - the loop could re-open unseen")

    seen("a_stored_score_is_a_defect",
         any("feedback_score" in f for f in absence_faults(_fixture(3, 1, 1, False))),
         "a store carrying a non-NULL score passed - a value with no writer would read as measured")

    seen("a_count_without_a_score_is_a_defect",
         any("feedback_count" in f for f in absence_faults(_fixture(3, 0, 1, False))),
         "a count>0 with a NULL score passed - the D-2957 shape is not being held")

    live = policy()
    revived = dict(live, ledger={"table": LEDGER, "writer": "pipeline/feedback.py::record_feedback"})
    seen("a_reintroduced_writer_is_a_defect",
         any("ledger" in f for f in policy_faults(revived)),
         "a policy declaring a ledger WRITER passed - the retirement is not being defended")

    unmeasured = dict(live)
    unmeasured["retirement"] = {"decision": "D-3555"}
    seen("a_retirement_without_its_measurement_is_a_defect",
         any("retirement" in f for f in policy_faults(unmeasured)),
         "a retirement block with no date and no numbers passed - a comment, not a record")

    stripped = {k: v for k, v in live.items() if k != "serving"}
    seen("the_surviving_prior_is_required",
         any("serving.neutral_prior" in f for f in policy_faults(stripped)),
         "a policy with NO serving prior passed - the retirement must not sweep away the survivor")

    undeclared = [label for label in evaluated if label not in CONTROL_LABELS]
    unreached = [label for label in CONTROL_LABELS if label not in evaluated]
    if undeclared:
        failures.append(("<declared>", f"control(s) fired without being declared: {undeclared}"))
    if unreached:
        failures.append(("<declared>", f"declared control(s) never evaluated: {unreached}"))
    return failures


def live() -> list[str]:
    """The live arm: the real store, READ-ONLY, with the extension absent (this rail reads no vector)."""
    faults: list[str] = []
    if not Path(DB_PATH).exists():
        return [f"the store {DB_PATH} does not exist - an unreadable store is not a clean absence (C16)"]
    con = sqlite3.connect("file:" + str(DB_PATH) + "?mode=ro", uri=True)
    try:
        faults.extend(absence_faults(con))
        rows = score_shape(con)[0]
    finally:
        con.close()
    if rows == 0:
        faults.append("the store holds NO rows - a retirement measured over an empty population proves nothing")
    faults.extend(policy_faults(policy()))
    return faults


def main(argv: list[str]) -> int:
    """Run the known-answer controls, or prove the retirement against the real store."""
    if "--selftest" in argv:
        rows = controls()
        for label, failure in rows:
            print("  !!  " + label + ": " + failure)
        if rows:
            print("FAIL " + PREFIX + " --selftest: " + str(len(rows)) + " control(s) did not fire")
            return EXIT_DEFECT
        print("ok " + PREFIX + " --selftest: " + str(len(CONTROL_LABELS)) + "/" + str(len(CONTROL_LABELS))
              + " known-answer control(s) fire (declared == evaluated)")
        return EXIT_OK

    faults = live()
    if faults:
        print("FAIL " + PREFIX + ": the D-3555 retirement does not hold - " + str(len(faults)) + " fault(s)")
        for f in faults:
            print("  !!  " + f)
        return EXIT_DEFECT
    con = sqlite3.connect("file:" + str(DB_PATH) + "?mode=ro", uri=True)
    try:
        rows = score_shape(con)[0]
    finally:
        con.close()
    print(f"ok {PREFIX}: the D2130 loop is RETIRED and the absence holds over {rows} row(s) - no `{LEDGER}` table,"
          " no stored score, no declared writer, no threshold set; the serving prior and the wire shape survive")
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
