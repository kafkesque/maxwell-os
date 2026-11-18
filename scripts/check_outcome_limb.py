#!/usr/bin/env python3
"""check_outcome_limb.py — T-467: the OUTCOME limb's ABSENCE is measured, not assumed.

WHY THIS RAIL EXISTS (T-467 / BUG-1591 / D-3557). BUG-1591 answered the owner's question — "how many times was each
content type deployed, how many times did it WORK" — and found the store can answer the first half and cannot answer
the second: `usage_count` / `last_retrieved_at` record 90 RETRIEVALS across 7,649 rows (the SERVED projection), while
`feedback_score` is NULL on every row and `feedback_count` is 0 on every row, and `sqlite_master` holds no
outcome/usage/deploy/event/feedback table of any kind. Conflating "served" with "worked" is the BUG-1353/D-3273
defect — a fabricated measure standing where a measured one is absent.

THE ABSENCE WAS ASSUMED, NEVER FALSIFIABLE. The outcome limb is OWED (it needs a consumer verdict surface, not a
retrieval count — D-3557). Until a rail reads the store and states the absence, "there is no outcome limb" is a
claim nobody re-checks, so the day a limb DOES appear it can appear silently — which is D-2980's clause one
dimension over. This rail is the falsifier: it enumerates the store's tables and the two outcome-bearing columns
against the DECLARED baseline in config/outcome_limb.yaml, and reports whether an outcome surface has appeared.

GREEN means the absence HOLDS (measured today). A FAULT means the store now carries an outcome surface the baseline
did not declare — that is PROGRESS toward the owed limb, not a regression, but it may not be silent: the right
disposition is a re-baseline decision, never editing the declaration to match the store (that is the mute this rail
exists to refuse). The SERVED columns are reported and never gated, because their repair is the
serving_deployments ledger (pipeline/serving_events.py), a different limb.

Exit: 0 = the declared absence holds, measured | 1 = FAULT (an outcome surface appeared the baseline did not declare)
| 2 = FATAL (the store or the config is unreadable — an unreadable store cannot falsify anything, so it refuses).
"""
from __future__ import annotations

import argparse
import sqlite3
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))

import yaml  # noqa: E402

CONFIG_REL = "config/outcome_limb.yaml"


class Fatal(Exception):
    """The store or the config is unreadable. Never a fault: an unreadable limit is not an unchanged one."""


def load_config(path: Path) -> dict:
    """The declaration, refused rather than defaulted when any limb is missing (C12: no value without a home)."""
    try:
        doc = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except OSError as exc:
        raise Fatal(f"{path} is unreadable: {exc}") from exc
    for key in ("store", "table", "outcome_table_tokens", "outcome_columns", "served_columns"):
        if key not in doc:
            raise Fatal(f"{path}#{key} is not declared — an absence claim with no declared shape is unfalsifiable (T-467)")
    if not isinstance(doc.get("outcome_table_tokens"), list):
        raise Fatal(f"{path}#outcome_table_tokens is not a list")
    if not isinstance(doc.get("outcome_columns"), dict) or not doc["outcome_columns"]:
        raise Fatal(f"{path}#outcome_columns is not a non-empty mapping — a limb with no named columns has no shape")
    if not isinstance(doc.get("served_columns"), list):
        raise Fatal(f"{path}#served_columns is not a list")
    return doc


def _open(store: str) -> sqlite3.Connection:
    """Read-only, so the rail can never become the writer of the limb it measures (C23)."""
    try:
        return sqlite3.connect(f"file:{store}?mode=ro", uri=True)
    except sqlite3.Error as exc:
        raise Fatal(f"{store} is unreadable: {exc}") from exc


def read_limb(
    store: str,
    table: str,
    outcome_table_tokens: list[str],
    outcome_columns: dict,
    served_columns: list[str],
) -> tuple[dict, list[str]]:
    """(counts, faults). Counts are returned even when it faults, so a red run states its own population."""
    tokens = outcome_table_tokens
    outcome_cols = outcome_columns
    served_cols = served_columns
    conn = _open(store)
    try:
        tables = [r[0] for r in conn.execute("select name from sqlite_master where type='table' order by name")]
        cols = [r[1] for r in conn.execute(f"PRAGMA table_info({table})")]
    except sqlite3.Error as exc:
        raise Fatal(f"cannot read the shape of {store}: {exc}") from exc

    outcome_tables = [t for t in tables if any(tok in t.lower() for tok in tokens)]
    faults: list[str] = []
    deviations: dict[str, int] = {}

    for col, expected in outcome_cols.items():
        if col not in cols:
            faults.append(f"outcome column {col} is absent from `{table}` — the baseline names a column the store does not carry")
            deviations[col] = -1
            continue
        if expected is None:
            dev = conn.execute(f"select count(*) from {table} where {col} is not null").fetchone()[0]
        else:
            dev = conn.execute(f"select count(*) from {table} where {col} is null or {col} != ?", (expected,)).fetchone()[0]
        deviations[col] = dev
        if dev:
            want = "NULL on every row" if expected is None else f"== {expected!r} on every row"
            faults.append(
                f"{col} deviates from its declared-absent baseline on {dev} row(s) — expected {want}; "
                "the outcome limb now carries data (T-467: re-baseline by decision, never edit the declaration to match)"
            )

    served: dict[str, int] = {}
    for col in served_cols:
        served[col] = conn.execute(f"select count(*) from {table} where {col} is not null").fetchone()[0] if col in cols else -1
    conn.close()

    counts = {
        "table": table,
        "tables_total": len(tables),
        "outcome_tables": sorted(outcome_tables),
        "outcome_deviations": deviations,
        "served_nonnull": served,
    }
    if outcome_tables:
        faults.append(
            "an outcome surface TABLE appeared: " + ", ".join(outcome_tables)
            + " — the baseline declared none (T-467: re-baseline by decision)"
        )
    return counts, faults


def _describe(counts: dict) -> str:
    dev = counts["outcome_deviations"]
    served = counts["served_nonnull"]
    return (
        f"table `{counts['table']}` ({counts['tables_total']} tables) | outcome tables "
        f"{len(counts['outcome_tables'])} | feedback_score non-null {dev.get('feedback_score', '?')} | "
        f"feedback_count != 0 {dev.get('feedback_count', '?')} | SERVED (reported, not gated) "
        f"usage_count non-null {served.get('usage_count', '?')} / last_retrieved_at non-null {served.get('last_retrieved_at', '?')}"
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--selftest", action="store_true", help="known-answer controls, no store read")
    parser.add_argument("--config", default=str(REPO / CONFIG_REL), help="the declaration to read")
    args = parser.parse_args(argv)
    if args.selftest:
        return selftest()
    try:
        cfg = load_config(Path(args.config))
        store = str(REPO / cfg["store"])
        counts, faults = read_limb(
            store,
            str(cfg["table"]),
            [str(t) for t in cfg["outcome_table_tokens"]],
            {str(k): v for k, v in cfg["outcome_columns"].items()},
            [str(c) for c in cfg["served_columns"]],
        )
    except Fatal as exc:
        print(f"FAIL-CLOSED (check_outcome_limb): {exc}")
        return 2
    if faults:
        print("FAIL outcome limb (T-467): the store's outcome surface differs from the declared absence:")
        for fault in faults:
            print("  - " + fault)
        print(f"  measured: {_describe(counts)}")
        return 1
    print(f"ok outcome limb (T-467): the absence holds, measured — {_describe(counts)}")
    return 0


# ——— known-answer controls ———


def _make_store(root: Path, *, outcome_table: bool = False, score_nulls: int = 0, count_nonzero: int = 0) -> str:
    """A synthetic store with the declared shape, so a control never depends on the live (gitignored) store."""
    _make_store._n = getattr(_make_store, "_n", 0) + 1
    path = str(root / f"fixture_{_make_store._n}.db")
    conn = sqlite3.connect(path)
    conn.execute("create table fbs (fb_id text, feedback_score integer, feedback_count integer, usage_count integer, last_retrieved_at text)")
    conn.execute("insert into fbs (fb_id, feedback_score, feedback_count, usage_count, last_retrieved_at) values ('a', null, 0, 1, 't')")
    conn.execute("insert into fbs (fb_id, feedback_score, feedback_count, usage_count, last_retrieved_at) values ('b', null, 0, 0, null)")
    if score_nulls:
        conn.execute("update fbs set feedback_score = 1 where fb_id = 'a'")
    if count_nonzero:
        conn.execute("update fbs set feedback_count = 1 where fb_id = 'b'")
    if outcome_table:
        conn.execute("create table outcome_events (id integer primary key, fb_id text, verdict text)")
    conn.commit()
    conn.close()
    return path


def _base_cfg() -> dict:
    return {
        "table": "fbs",
        "outcome_table_tokens": ["outcome", "deploy", "usage", "retrieval", "event", "feedback"],
        "outcome_columns": {"feedback_score": None, "feedback_count": 0},
        "served_columns": ["usage_count", "last_retrieved_at"],
    }


def selftest() -> int:
    failures: list[str] = []

    def check(name: str, cond: bool, note: str = "") -> None:
        if not cond:
            failures.append(f"{name} FAILED {note}")

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)

        # 1. an empty limb is GREEN (no outcome table, both outcome columns at baseline)
        counts, faults = read_limb(_make_store(root), **_base_cfg())
        check("empty limb is green", not faults, str(faults))

        # 2. an outcome table appearing is a FAULT
        counts, faults = read_limb(_make_store(root, outcome_table=True), **_base_cfg())
        check("outcome table is a fault", any("TABLE appeared" in f for f in faults), str(faults))

        # 3. a non-null feedback_score is a FAULT
        counts, faults = read_limb(_make_store(root, score_nulls=1), **_base_cfg())
        check("non-null feedback_score is a fault", any("feedback_score deviates" in f for f in faults), str(faults))

        # 4. a non-zero feedback_count is a FAULT
        counts, faults = read_limb(_make_store(root, count_nonzero=1), **_base_cfg())
        check("non-zero feedback_count is a fault", any("feedback_count deviates" in f for f in faults), str(faults))

        # 5. a store that cannot be opened is FATAL (Fatal), never a fault
        try:
            read_limb(str(root / "absent.db"), **_base_cfg())
            check("missing store is Fatal", False, "no Fatal raised")
        except Fatal:
            check("missing store is Fatal", True)

    # 6. a config missing a required limb is FATAL (Fatal)
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "cfg.yaml"
        p.write_text("store: x\ntable: fbs\noutcome_table_tokens: []\nserved_columns: []\n", encoding="utf-8")
        try:
            load_config(p)
            check("missing outcome_columns is Fatal", False, "no Fatal raised")
        except Fatal:
            check("missing outcome_columns is Fatal", True)

    if failures:
        print("SELFTEST FAILED:")
        for f in failures:
            print("  - " + f)
        return 1
    print("selftest ok (check_outcome_limb): 6 controls held — empty limb green; outcome table, non-null score, non-zero count each fault; missing store and missing config each fatal")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
