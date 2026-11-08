#!/usr/bin/env python3
"""
feedback.py — Agent utilization feedback system (D2130 self-improvement loop).
================================================================================
Authority: D2130, C8 (Generator≠Verifier), C16 (no silent errors), C12/D-2989 (the policy has ONE home)

TWO LAYERS, ONE HOME EACH (D-2642/D-2989):
  * the LEDGER `fb_feedback` is the TRUTH — an event record, one row per (FB, agent, task) rating;
  * the CACHE `fbs.feedback_score` / `fbs.feedback_count` is a DENORMALIZATION of that ledger, declared
    `derived_regenerable` in config/derivations.yaml and reproduced by scripts/check_feedback_parity.py.
The loop's numeric policy (thresholds, the neutral prior, the aggregate formula, the rounding) lives in
config/feedback.yaml and is read FAIL-CLOSED: a missing key raises, because a code default would move the value out
of the config where no review can see it (C12/D-2644, the BUG-504 class).

Records agent/human feedback on FB quality after utilization. Accumulated
ratings feed back into:
  - Retrieval ranking: higher-rated FBs surface first
  - FB retirement: persistently low-rated FBs flagged for review
  - Pipeline improvement: low-rated FBs signal extraction quality issues

Usage:
    from pipeline.feedback import record_feedback, get_fb_feedback_stats

    # After agent uses FB-123:
    record_feedback("FB-123", rating=0.85, was_correct=True, was_actionable=True)

    # Check FB health:
    stats = get_fb_feedback_stats("FB-123")
    if stats["needs_retirement"]:
        print(f"FB-123 should be retired: avg rating {stats['avg_rating']:.2f}")

    # `stats["state"]` is the tri-state an agent must branch on (D-2989): 'measured' | 'no_feedback' | 'unmeasured'.
    # A failed read is NEVER reported as a healthy FB (C16).
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml

from pipeline.pipeline_paths import DB_PATH

FEEDBACK_TABLE: str = "fb_feedback"

#: The ONE home of the loop's numeric policy (C12/D-2644). Read fail-closed on demand and memoized: a missing key is
#: an ERROR, never a silent code default - the BUG-504 class, where a fallback moves the effective value out of
#: config and into code, where no review can see it. The thresholds used to live HERE as literals.
POLICY_PATH: Path = Path(__file__).resolve().parent.parent / "config" / "feedback.yaml"
_POLICY_DOC: dict[str, Any] | None = None


def policy_doc() -> dict[str, Any]:
    """The declared feedback policy (config/feedback.yaml). Memoized; the FILE is the authority, not this module."""
    global _POLICY_DOC
    if _POLICY_DOC is None:
        with open(POLICY_PATH, encoding="utf-8") as fh:
            _POLICY_DOC = yaml.safe_load(fh) or {}
    return _POLICY_DOC


def declared(path: str) -> Any:
    """Read one declared policy value by dotted path. Fail-closed: there is no default, ever (C12/D-2644).

    Args:
        path: a dotted path into config/feedback.yaml, e.g. 'thresholds.retirement.min_feedback'.

    Returns:
        The declared value.

    Raises:
        KeyError: the key is not declared - a policy value with no home is undeclared.
    """
    node: Any = policy_doc()
    for part in path.split("."):
        if not isinstance(node, dict) or part not in node:
            raise KeyError(
                f"config/feedback.yaml declares no {path!r} - a policy value with no home is undeclared (C12);"
                " this read is fail-closed (C16) rather than falling back to a literal in code"
            )
        node = node[part]
    return node


def declared_aggregate(ratings: Sequence[float], policy: dict[str, Any] | None = None) -> float | None:
    """THE aggregate formula - the ONE home that the writer AND the parity rail import (D-2642/D-2989).

    effective = (n*mean + k*prior) / (n + k), rounded to the declared precision. With `prior_weight` 0 the formula
    IS the plain mean, so the declared default reproduces the historical behaviour byte for byte while the shrink is
    ONE config key away (C27: no future tax).

    Args:
        ratings: the ledger's ratings for one FB.
        policy: an override document (the parity rail's known-answer controls drive it without touching the file).

    Returns:
        The rounded aggregate, or None when the ledger holds no event - ABSENCE, never 0.0 (D-2957).
    """
    pol: dict[str, Any] = policy if policy is not None else policy_doc()
    agg: dict[str, Any] = pol["aggregate"]
    n: int = len(ratings)
    if n == 0:
        return None
    mean: float = sum(float(r) for r in ratings) / n
    weight: float = float(agg["prior_weight"])
    prior: float = float(agg["prior"])
    return round((n * mean + weight * prior) / (n + weight), int(agg["rounding"]))


#: THE WIRE SHAPE of the feedback loop (D-2989/D-2993), assembled in `feedback_wire` and published by the three
#: serving surfaces. `keys` is asserted against that function by scripts/check_served_fields.py, so the contract has
#: ONE home and the three surfaces cannot drift apart (the BUG-499/BUG-502 class applied to a payload).
WIRE_KEYS: tuple[str, ...] = ("score", "count", "state", "prior", "effective")


def feedback_wire(fb: dict[str, Any]) -> dict[str, Any]:
    """The feedback signal as an agent must read it: an EXPLICIT absence, never a bare null (D-2957).

    WHY. The stored cache is NULL until the first rating, and a bare `null` on the wire cannot be told from a score
    of 0.0 - which is the most damning value the scale has. So the absence is PUBLISHED as an absence, with the prior
    the ranking actually used.

    Args:
        fb: a row carrying `feedback_score` / `feedback_count`.

    Returns:
        `{score, count, state, prior, effective}` where `state` is `measured` or the declared `no_feedback`,
        `prior` is config/feedback.yaml#serving.neutral_prior (read, never a literal) and `effective` is the value
        the ranking used - the stored score, or the prior when the ledger holds no event.
    """
    prior: float = float(declared("serving.neutral_prior"))
    count: int = int(fb.get("feedback_count") or 0)
    score: Any = fb.get("feedback_score")
    if score is None or count == 0:
        return {
            "score": None,
            "count": count,
            "state": str(declared("wire.state_absent")),
            "prior": prior,
            "effective": prior,
        }
    return {
        "score": float(score),
        "count": count,
        "state": str(declared("wire.state_measured")),
        "prior": prior,
        "effective": float(score),
    }


def _ensure_feedback_table(conn: sqlite3.Connection) -> None:
    """Create feedback table if not exists."""
    conn.execute(f"""
        CREATE TABLE IF NOT EXISTS {FEEDBACK_TABLE} (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            fb_id TEXT NOT NULL,
            agent_id TEXT,
            task_id TEXT,
            rating REAL NOT NULL CHECK(rating >= 0.0 AND rating <= 1.0),
            was_correct INTEGER,
            was_actionable INTEGER,
            was_timely INTEGER,
            notes TEXT,
            created_at TEXT NOT NULL,
            FOREIGN KEY (fb_id) REFERENCES fbs(fb_id)
        )
    """)
    conn.execute(f"""
        CREATE INDEX IF NOT EXISTS idx_feedback_fb_id ON {FEEDBACK_TABLE}(fb_id)
    """)
    conn.commit()


def record_feedback(
    fb_id: str,
    rating: float,
    *,
    agent_id: str | None = None,
    task_id: str | None = None,
    was_correct: bool | None = None,
    was_actionable: bool | None = None,
    was_timely: bool | None = None,
    notes: str | None = None,
    db_path: Path | None = None,
) -> bool:
    """Record agent feedback on an FB.

    Args:
        fb_id: The FB being rated.
        rating: 0.0 (useless) to 1.0 (essential).
        agent_id: Which agent used the FB.
        task_id: Task context.
        was_correct: Was the FB factually correct?
        was_actionable: Did it lead to action?
        was_timely: Was it relevant at the time?
        notes: Free-text improvement notes.
        db_path: Override DB path.

    Returns:
        True if the feedback row is VERIFIED present after the commit; False otherwise (C16/D-3273).
    """
    db = db_path or DB_PATH
    conn: sqlite3.Connection | None = None

    try:
        conn = sqlite3.connect(str(db))
        _ensure_feedback_table(conn)

        cursor = conn.execute(
            f"""INSERT INTO {FEEDBACK_TABLE}
                (fb_id, agent_id, task_id, rating, was_correct,
                 was_actionable, was_timely, notes, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                fb_id, agent_id, task_id, rating,
                1 if was_correct else (0 if was_correct is False else None),
                1 if was_actionable else (0 if was_actionable is False else None),
                1 if was_timely else (0 if was_timely is False else None),
                notes,
                datetime.now(UTC).isoformat(),
            ),
        )
        inserted: int = int(cursor.rowcount or 0)
        row_id: int | None = cursor.lastrowid

        # ── Update FB aggregated scores ──
        _update_fb_aggregates(conn, fb_id)

        conn.commit()

        #: D-3273 (R5 2026-11-08): the ledger row is READ BACK before this function claims it. `commit()`
        #: returning without raising is not evidence that a row exists — it is evidence that nothing was
        #: raised — and the caller in `pipeline/retrieve.py` prints the resulting count as a fact. One
        #: indexed read of the row this transaction just claimed to write is the cheapest possible
        #: instrument, and a mismatch is reported instead of returned as success.
        read_back: int = (
            int(conn.execute(
                f"SELECT COUNT(*) FROM {FEEDBACK_TABLE} WHERE rowid = ?", (row_id,)
            ).fetchone()[0])
            if row_id is not None else 0
        )
        if inserted != 1 or read_back != 1:
            print(f"⚠️  Feedback for {fb_id} was NOT recorded: INSERT changed {inserted} row(s), "
                  f"read-back found {read_back} (D-3273)")
            return False
        return True
    except Exception as e:
        print(f"⚠️  Feedback recording failed for {fb_id}: {e}")
        return False
    finally:
        if conn is not None:
            conn.close()


def _update_fb_aggregates(conn: sqlite3.Connection, fb_id: str) -> None:
    """Recompute the CACHE (`fbs.feedback_score` / `feedback_count`) from the LEDGER through the declared formula.

    The ledger is the home; this column is a denormalization, so the parity rail can always reproduce it
    (scripts/check_feedback_parity.py). An EMPTY ledger writes nothing: the absence stays ABSENT (NULL), never 0.0,
    because a stored 0.0 cannot be told from "rated maximally bad" (D-2957).

    Args:
        conn: an open connection inside the caller's transaction.
        fb_id: the FB whose aggregate is refreshed.
    """
    ratings: list[float] = [
        float(row[0])
        for row in conn.execute(f"SELECT rating FROM {FEEDBACK_TABLE} WHERE fb_id = ?", (fb_id,))
        if row[0] is not None
    ]
    score: float | None = declared_aggregate(ratings)
    if score is None:
        return
    conn.execute(
        """UPDATE fbs SET
            feedback_score = ?,
            feedback_count = ?
        WHERE fb_id = ?""",
        (score, len(ratings), fb_id),
    )


def get_fb_feedback_stats(fb_id: str, db_path: Path | None = None) -> dict:
    """Get feedback statistics for an FB.

    Returns dict with:
        avg_rating, count, needs_retirement, needs_boost,
        correctness_rate, actionability_rate, timeliness_rate
    """
    db = db_path or DB_PATH

    try:
        conn = sqlite3.connect(str(db))
        conn.row_factory = sqlite3.Row

        row = conn.execute(
            f"""SELECT
                    AVG(rating) as avg_rating,
                    COUNT(*) as count,
                    AVG(CASE WHEN was_correct = 1 THEN 1.0 ELSE 0.0 END) as correctness_rate,
                    AVG(CASE WHEN was_actionable = 1 THEN 1.0 ELSE 0.0 END) as actionability_rate,
                    AVG(CASE WHEN was_timely = 1 THEN 1.0 ELSE 0.0 END) as timeliness_rate
                FROM {FEEDBACK_TABLE}
                WHERE fb_id = ?""",
            (fb_id,),
        ).fetchone()

        conn.close()

        if row is None or row["count"] == 0:
            return {
                "avg_rating": None,
                "count": 0,
                "state": "no_feedback",   # D-2989: an absent score is DECLARED, never an implied 0.0
                "needs_retirement": False,
                "needs_boost": False,
                "correctness_rate": None,
                "actionability_rate": None,
                "timeliness_rate": None,
            }

        avg = row["avg_rating"]
        count = row["count"]
        rounding: int = int(declared("aggregate.rounding"))

        return {
            "avg_rating": round(avg, rounding),
            "count": count,
            "state": "measured",
            "needs_retirement": count >= int(declared("thresholds.retirement.min_feedback"))
            and avg < float(declared("thresholds.retirement.max_avg")),
            "needs_boost": count >= int(declared("thresholds.boost.min_feedback"))
            and avg >= float(declared("thresholds.boost.min_avg")),
            "correctness_rate": round(row["correctness_rate"], rounding) if row["correctness_rate"] else None,
            "actionability_rate": round(row["actionability_rate"], rounding) if row["actionability_rate"] else None,
            "timeliness_rate": round(row["timeliness_rate"], rounding) if row["timeliness_rate"] else None,
        }
    except Exception as e:
        print(f"⚠️  Feedback stats query failed for {fb_id}: {e}")
        # C16/D-2989: a FAILED read is not a healthy verdict. Returning `needs_retirement: False` here would let an
        # error read as "this FB is fine" for every downstream consumer (the error-leak class). The tri-state says
        # what is true: the value was never measured.
        return {"avg_rating": None, "count": 0, "state": "unmeasured", "needs_retirement": None, "needs_boost": None,
                "correctness_rate": None, "actionability_rate": None, "timeliness_rate": None,
                "error": str(e)}


def get_retirement_candidates(db_path: Path | None = None) -> list[dict]:
    """Get FBs flagged for retirement (low avg rating, enough feedbacks)."""
    db = db_path or DB_PATH

    try:
        conn = sqlite3.connect(str(db))
        conn.row_factory = sqlite3.Row
        _ensure_feedback_table(conn)

        rows = conn.execute(
            """SELECT fb_id, feedback_score, feedback_count, name
                FROM fbs
                WHERE feedback_count >= ?
                  AND feedback_score < ?
                ORDER BY feedback_score ASC""",
            (int(declared("thresholds.retirement.min_feedback")), float(declared("thresholds.retirement.max_avg"))),
        ).fetchall()

        conn.close()
        return [dict(r) for r in rows]
    except Exception as e:
        print(f"⚠️  Retirement scan failed: {e}")
        return []


def mark_fb_retrieved(fb_id: str, db_path: Path | None = None) -> int:
    """Record one retrieval against an FB. Returns the number of rows the UPDATE actually changed.

    D-3273 (BUG-1348, R5 2026-11-08): the statement was fired and its result never read. `commit()`
    succeeds on ZERO rows, so a retired `fb_id`, a store behind a different canonical run, or any
    condition where the UPDATE matched nothing was indistinguishable from a recorded retrieval — and
    the caller counted the CALL, not the write, then printed the count as a fact. A zero is now SAID
    and RETURNED so the caller can count writes; it stays NON-fatal, because usage telemetry may never
    fail the read path it decorates (C23), only fail to claim.
    """
    db = db_path or DB_PATH
    conn: sqlite3.Connection | None = None
    try:
        conn = sqlite3.connect(str(db))
        cursor = conn.execute(
            """UPDATE fbs SET
                usage_count = usage_count + 1,
                last_retrieved_at = ?
            WHERE fb_id = ?""",
            (datetime.now(UTC).isoformat(), fb_id),
        )
        changed: int = int(cursor.rowcount or 0)
        conn.commit()
    except Exception as e:
        print(f"⚠️  Usage tracking failed for {fb_id}: {e}")
        return 0
    finally:
        if conn is not None:
            conn.close()
    if changed == 0:
        print(f"⚠️  Usage tracking wrote NOTHING for {fb_id}: the UPDATE matched no row (D-3273)")
    return changed


# ── CLI ────────────────────────────────────────────────────────────────────

def main():
    import argparse

    parser = argparse.ArgumentParser(description="FB Feedback System (D2130)")
    sub = parser.add_subparsers(dest="cmd")

    # record
    rec = sub.add_parser("record", help="Record feedback")
    rec.add_argument("fb_id")
    rec.add_argument("--rating", type=float, required=True)
    rec.add_argument("--agent-id")
    rec.add_argument("--correct", action="store_true")
    rec.add_argument("--actionable", action="store_true")
    rec.add_argument("--timely", action="store_true")
    rec.add_argument("--notes")

    # stats
    st = sub.add_parser("stats", help="Get FB feedback stats")
    st.add_argument("fb_id")

    # retirement
    sub.add_parser("retirement", help="List retirement candidates")

    args = parser.parse_args()

    if args.cmd == "record":
        ok = record_feedback(
            args.fb_id, args.rating,
            agent_id=args.agent_id,
            was_correct=args.correct,
            was_actionable=args.actionable,
            was_timely=args.timely,
            notes=args.notes,
        )
        print(f"{'✅' if ok else '❌'} Feedback recorded for {args.fb_id}")

    elif args.cmd == "stats":
        stats = get_fb_feedback_stats(args.fb_id)
        print(json.dumps(stats, indent=2))

    elif args.cmd == "retirement":
        candidates = get_retirement_candidates()
        if candidates:
            print(f"🚩 {len(candidates)} FBs flagged for retirement:")
            for c in candidates:
                print(f"  {c['fb_id'][:12]} | rating={c['feedback_score']:.2f} "
                      f"({c['feedback_count']} ratings) | {c['name'][:40]}")
        else:
            print("✅ No retirement candidates found.")

    else:
        parser.print_help()


if __name__ == "__main__":
    main()
