#!/usr/bin/env python3
"""
feedback.py — the SERVING SHAPE of the feedback signal, and the RETIREMENT of the D2130 loop.
================================================================================
Authority: D2130 (the loop), D-2642/D-2989 (the shape + the policy's ONE home), D-3555 (the retirement).

WHAT THIS MODULE IS NOW (D-3555, owner word 2026-11-18; BUG-1589/BUG-1590)
------------------------------------------------------------------------
The D2130 SELF-IMPROVEMENT LOOP was declared, railed and NEVER FED, and it is RETIRED. Measured, not argued:
  * the ledger table `fb_feedback` DOES NOT EXIST in the store and never has;
  * `fbs.feedback_score` is NULL on 7,649/7,649 rows and `feedback_count` is 0 on all of them;
  * no stage, no rail and no agent called `record_feedback` - the producer had no caller, so the loop had no input.
Retired WITH it: the ledger DDL, the producer (`record_feedback`), the cache writer (`_update_fb_aggregates`), the
aggregate formula (`declared_aggregate`) and the retirement-candidate scan. A producer is NOT to be wired (C19: a
declaration nothing feeds is a debt, not a feature; D-3554 records the literature that says an unmeasured reward
signal is worse than none - Manheim & Garrabrant 2018).

WHAT SURVIVES, AND WHY IT IS NOT THE LOOP
-----------------------------------------
The three serving surfaces publish a feedback OBJECT, and that contract is owner-granted and LIVE (T-107,
keep-and-declare; the wire landed as D-2994). It is a statement about ABSENCE, not a measurement:
  * `feedback_wire(fb)` - the payload shape {score, count, state, prior, effective}; `state` is the token that
    resolves the ambiguity a bare null creates, because the scale's WORST value is 0.0 (D-2957);
  * `get_fb_feedback_stats(fb_id)` - the MCP door's `feedback_history`, now read from the CACHE COLUMNS ONLY
    (it used to SELECT from the ledger that does not exist, so every call raised and reported `unmeasured`);
  * `mark_fb_retrieved(fb_id)` - usage telemetry (D2188), a LIVE writer of `usage_count`/`last_retrieved_at`;
  * the policy reads (`declared`, `policy_doc`) - `config/feedback.yaml#serving.neutral_prior` is the ranking's
    neutral prior and is read FAIL-CLOSED by `pipeline/retrieve.py` at import time (C12/D-2644, the BUG-504 class).

THE GUARD. `scripts/check_feedback_parity.py` - which used to prove "the cache equals its ledger", a comparison of
nothing with nothing - now proves the RETIREMENT: no ledger table, no stored score, no declared writer, and a
fixture in which either one APPEARS must turn it red. A retirement nobody measures is a comment.

Usage:
    from pipeline.feedback import feedback_wire, get_fb_feedback_stats

    # Servable shape (published by maxwell_mcp_server.py and the OKF export):
    payload["feedback"] = feedback_wire(dict(fb))

    # `stats["state"]` is the tri-state an agent must branch on (D-2989): 'measured' | 'no_feedback' | 'unmeasured'.
    # A failed read is NEVER reported as a healthy FB (C16).
"""

from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml

from pipeline.pipeline_paths import DB_PATH

#: The ONE home of the surviving serving policy (C12/D-2644). Read fail-closed on demand and memoized: a missing key
#: is an ERROR, never a silent code default - the BUG-504 class, where a fallback moves the effective value out of
#: config and into code, where no review can see it.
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
        path: a dotted path into config/feedback.yaml, e.g. 'serving.neutral_prior'.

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


#: THE WIRE SHAPE of the feedback signal (D-2989/D-2993), assembled in `feedback_wire` and published by the three
#: serving surfaces. `keys` is asserted against that function by scripts/check_served_fields.py, so the contract has
#: ONE home and the three surfaces cannot drift apart (the BUG-499/BUG-502 class applied to a payload).
WIRE_KEYS: tuple[str, ...] = ("score", "count", "state", "prior", "effective")


def feedback_wire(fb: dict[str, Any]) -> dict[str, Any]:
    """The feedback signal as an agent must read it: an EXPLICIT absence, never a bare null (D-2957).

    WHY. The stored cache is NULL until the first rating, and a bare `null` on the wire cannot be told from a score
    of 0.0 - which is the most damning value the scale has. So the absence is PUBLISHED as an absence, with the prior
    the ranking actually used. Since D-3555 nothing writes the cache, so `no_feedback` is today's ONLY live arm; the
    `measured` arm is kept because the payload contract is owner-granted (T-107) and a stored score, should one ever
    appear, must still be readable - and `scripts/check_feedback_parity.py` turns RED if one does.

    Args:
        fb: a row carrying `feedback_score` / `feedback_count`.

    Returns:
        `{score, count, state, prior, effective}` where `state` is `measured` or the declared `no_feedback`,
        `prior` is config/feedback.yaml#serving.neutral_prior (read, never a literal) and `effective` is the value
        the ranking used - the stored score, or the prior when nothing has been measured.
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


def get_fb_feedback_stats(fb_id: str, db_path: Path | None = None) -> dict:
    """The feedback statistics for one FB, read from the CACHE COLUMNS - the ledger is retired (D-3555).

    WHY THIS CHANGED. The function used to SELECT from `fb_feedback`, a table that DOES NOT EXIST (D-3555), so every
    call raised `no such table`, was caught, and reported `state: unmeasured` with an `error` string - i.e. the MCP
    door published a permanent error as this row's `feedback_history`. It now reads the two cache columns that the
    schema really has. A missing table or column still yields `unmeasured`: a failed read is never a healthy verdict
    (C16), and `unmeasured` is a DIFFERENT fact from `no_feedback` (nobody has rated this) - the tri-state D-2989
    exists to keep apart.

    Args:
        fb_id: the FB to report on.
        db_path: override the store path (the tests use an empty file to drive the failure arm).

    Returns:
        A dict with `avg_rating`, `count`, `state`, `needs_retirement`, `needs_boost` and the three rate fields. With
        the loop retired the two `needs_*` flags are None (NOT False: False would claim a measurement nobody made).
    """
    db = db_path or DB_PATH
    absent: dict[str, Any] = {
        "avg_rating": None,
        "count": 0,
        "state": str(declared("wire.state_absent")),
        "needs_retirement": None,   # D-3555: nothing measures the rating distribution, so no verdict is available.
        "needs_boost": None,
        "correctness_rate": None,
        "actionability_rate": None,
        "timeliness_rate": None,
    }
    conn: sqlite3.Connection | None = None
    try:
        conn = sqlite3.connect(str(db))
        conn.row_factory = sqlite3.Row
        row = conn.execute(
            "SELECT feedback_score, feedback_count FROM fbs WHERE fb_id = ? LIMIT 1", (fb_id,)
        ).fetchone()
        if row is None:
            return absent
        score: Any = row["feedback_score"]
        count: int = int(row["feedback_count"] or 0)
        if score is None or count == 0:
            return absent
        # A stored score is READABLE but unexplained: D-3555 retired its only writer, so a non-NULL value here is a
        # value with no home - published as measured (the row is the truth) and caught by the absence guard.
        return {**absent, "avg_rating": float(score), "count": count,
                "state": str(declared("wire.state_measured"))}
    except Exception as e:
        print(f"⚠️  Feedback stats query failed for {fb_id}: {e}")
        # C16/D-2989: a FAILED read is not a healthy verdict. Returning `state: no_feedback` here would let an error
        # read as "nothing rated this, fine" for every downstream consumer (the error-leak class). The tri-state says
        # what is true: the value was never measured.
        return {**absent, "state": "unmeasured", "error": str(e)}
    finally:
        if conn is not None:
            conn.close()


def mark_fb_retrieved(fb_id: str, db_path: Path | None = None) -> int:
    """Record one retrieval against an FB. Returns the number of rows the UPDATE actually changed.

    D-3273 (BUG-1348, R5 2026-11-08): the statement was fired and its result never read. `commit()`
    succeeds on ZERO rows, so a retired `fb_id`, a store behind a different canonical run, or any
    condition where the UPDATE matched nothing was indistinguishable from a recorded retrieval — and
    the caller counted the CALL, not the write, then printed the count as a fact. A zero is now SAID
    and RETURNED so the caller can count writes; it stays NON-fatal, because usage telemetry may never
    fail the read path it decorates (C23), only fail to claim.

    D-3555: this is NOT part of the retired loop - it writes `usage_count`/`last_retrieved_at`, which the store
    really holds (88 retrievals, D-2957), and it is the only writer of those two columns.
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

def main() -> None:
    """Diagnostics for the surviving shape. The loop's `record`/`retirement` arms were removed WITH the loop."""
    import argparse

    parser = argparse.ArgumentParser(description="FB feedback signal (D-2989 shape; D-3555 retired the loop)")
    sub = parser.add_subparsers(dest="cmd")

    st = sub.add_parser("stats", help="Get FB feedback stats")
    st.add_argument("fb_id")

    args = parser.parse_args()

    if args.cmd == "stats":
        print(json.dumps(get_fb_feedback_stats(args.fb_id), indent=2))
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
