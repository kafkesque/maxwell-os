"""pipeline/serving_events.py — the append-only DEPLOYMENT ledger for the knowledge store.

WHY THIS FILE EXISTS (measured 2026-11-18, D-3557).

The store can say how many FBs it CONTAINS and how good each one is claimed to be, and it could
not say whether any of them was ever USED. The only deployment surface was two columns on `fbs`
written by `pipeline.feedback.mark_fb_retrieved`, and MEASURED, that writer has exactly ONE
caller: `pipeline/retrieve.py::main`, the human CLI. `config/serving_call_sites.yaml` declares
FOUR production serving call sites. Three of them - the MCP door's `query_knowledge` and
`get_fb_detail`, and `retrieve.py`'s own `graph_aware_search`/`agentic_search` legs - record
nothing at all, and the door could not record into the store even if it wanted to: it opens the
store `mode=ro` on purpose (`maxwell_mcp_server.py::_get_readonly_conn`), which is the correct
property for a serving door and is exactly why deployment telemetry may not live in the store.

The reading that follows from that is not "nothing was used". It is "the instrument is not
attached to the surface that matters", and the two are indistinguishable from the store alone.
MEASURED the same day: that counter is 0 on 7,559 of 7,649 rows and 1..4 on the remaining 90, and
the stamp beside it covers those same 90 rows over 2026-10-10T15:10:45Z .. 2026-10-13T14:41:11Z
- 88 retrievals before 2026-10-12 and 2 in the month since. A store whose content is 2 queries
per month away from being unprovable OR unread is the unfalsifiable shape this repo has already
paid for once (T-445/BUG-1582): the measurement lives in the place that is not being written.

WHAT THIS LEDGER IS, AND WHAT IT IS NOT.

  IS   - one line per SERVING EVENT: which surface, when, which query (as a digest), and the
         ordered `fb_id`s that were actually returned. That is the DEPLOYED limb.
  IS NOT - a verdict on quality. A row here says an FB was SERVED, never that it WORKED. The
         outcome limb has no surface anywhere in this tree, and pretending a retrieval count is
         a usefulness count is the BUG-1353/D-3273 defect (a fabricated measure standing where a
         measured one is absent).

WHY A LEDGER AND NOT A COUNTER, in the words the metered-call ledger already uses
(`config/acquisition.yaml#research_ref.door_calls`): a counter is read-modify-written on every
query, so a crash between the read and the write silently loses an event, and a re-declared
window inherits a stale label instead of re-reading history. An append is crash-safe by shape
(C6), auditable with `cat`, and re-bucketable from each row's own `at`. It also lets THREE
surfaces write without any of them holding a lock, and without a serving door ever mutating the
knowledge store (C23 + the read-only property above).

WHY THE ROW ID AND NOT THE KIND. The serving path must not join the store to decorate a
telemetry row: that would put a query on the hot path of every answer, and it would make the
ledger a SECOND home of the content-type classification (C12). The ledger records what was
SERVED and the projection joins the row's declared KIND when the reading is taken, so a re-classified
row re-reads correctly instead of inheriting the label it had on the day it was served.

WHY THIS MODULE NEVER NAMES THE TWO RUNTIME COLUMNS IN CODE, and why it avoids the tokens even in
prose: `scripts/check_store_columns.py::mention_census` counts, per column, HOW MANY .py FILES NAME
IT, and that count is declared and ceiling-held. A file that merely EXPLAINS a column would be
counted as a file that DEPENDS on it, which is a ruler measuring prose - the BUG-726 shape this
repo has already paid for. The dependency is therefore declared where it belongs: the module writes
a ledger, and `config/store_columns.yaml` says which surface projects that ledger into which column.

THE COST OF BEING WRONG HERE IS THE COST OF THE `except`. A telemetry write decorates a read
path and may never turn a successful query into a failed one (C23) - but it must also never
disappear silently (C16/D-3273), so a failure is COUNTED and NAMED on stderr and the count is
returned. `record_served` returns the number of `fb_id`s it appended, never the number it was
handed: a return that reports the input is a claim about the caller, not about the write.
"""
from __future__ import annotations

import hashlib
import json
import sys
from collections.abc import Iterable, Iterator, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml

from pipeline.io_guard import PrincipleJournal

ROOT = Path(__file__).resolve().parent.parent
MATRIX = ROOT / "config" / "serving_call_sites.yaml"
WRITER = "pipeline/serving_events.record_served"


def _matrix() -> dict:
    """The serving matrix, read FAIL-CLOSED: a telemetry home nobody declared is not a home (C12)."""
    document: Any = yaml.safe_load(MATRIX.read_text(encoding="utf-8")) or {}
    if not isinstance(document, dict):
        raise SystemExit(
            f"FAIL-CLOSED ({WRITER}): {MATRIX.name} is not a mapping - the serving matrix cannot be read, "
            "so no deployment can be recorded anywhere"
        )
    return document


def _telemetry() -> dict:
    """The `telemetry:` block of the matrix. Absent is a FAULT, not an empty default."""
    block = _matrix().get("telemetry")
    if not isinstance(block, dict):
        raise SystemExit(
            f"FAIL-CLOSED ({WRITER}): config/serving_call_sites.yaml#telemetry is absent - a serving surface "
            "that has nowhere to count its deployments is a surface whose worth can never be read (C12)"
        )
    return block


def ledger_path() -> Path:
    """The declared home of the deployment ledger, refused when absent."""
    declared = _telemetry().get("ledger")
    if not isinstance(declared, str) or not declared.strip():
        raise SystemExit(
            f"FAIL-CLOSED ({WRITER}): config/serving_call_sites.yaml#telemetry.ledger is absent - the ledger "
            "path is a declared fact, never a literal in this module (C12)"
        )
    return (ROOT / declared).resolve()


def schema_version() -> str:
    """The ledger's record shape, stamped on every row (R14)."""
    declared = _telemetry().get("schema_version")
    if declared is None:
        raise SystemExit(
            f"FAIL-CLOSED ({WRITER}): config/serving_call_sites.yaml#telemetry.schema_version is absent - a "
            "persistent object with no stamp cannot be read back by shape (R14)"
        )
    return str(declared)


def query_digest(query: str) -> str:
    """A 16-hex digest of the NORMALISED query - the ledger joins on the question, never stores it.

    Normalised (collapsed whitespace, case-folded) because "Why X?" and "why   x?" are one question
    to a reader of counts and two rows to a ledger that hashes the raw bytes. Truncated to 16 hex
    because this is a join key, not a security control: it answers "was this question asked again",
    and a 64-char digest would triple the row for no extra answer.
    """
    normalised = " ".join(query.split()).casefold()
    return hashlib.sha256(normalised.encode("utf-8")).hexdigest()[:16]


def _now() -> str:
    """UTC, ISO-8601, with the offset - the same shape the store's own retrieval stamp carries."""
    return datetime.now(UTC).isoformat()


def record_served(
    surface: str,
    fb_ids: Iterable[str],
    *,
    query: str = "",
    mode: str = "",
    returned: int | None = None,
    path: Path | None = None,
) -> int:
    """Append ONE deployment record for one serving event and return how many `fb_id`s it carries.

    `surface` is a declared name from the matrix (`telemetry.surfaces`), never a free string: a
    ledger keyed on an ad-hoc label is a ledger whose rows cannot be grouped, and the grouping IS
    the reading. It is NOT validated against the declaration here - that is the rail's job
    (`tests/test_retrieval_serving_spec.py` INV-8), because a serving path may not consult config
    twice per answer and a raise here would be the C23 violation this function exists to avoid.

    NEVER RAISES. A failure is counted and named on stderr - stdout belongs to the MCP server's
    JSON-RPC channel, and a diagnostic written there corrupts the stream (the same reason
    `maxwell_mcp_server._get_readonly_conn` warns on stderr).
    """
    ids: list[str] = [str(fid) for fid in fb_ids if fid]
    record: dict = {
        "schema_version": schema_version(),
        "event": "deployed",
        "at": _now(),
        "surface": str(surface),
        "query_digest": query_digest(query),
        "mode": str(mode),
        "returned": int(returned if returned is not None else len(ids)),
        "fb_ids": ids,
    }
    try:
        target = path or ledger_path()
        PrincipleJournal(target).append(record)
    except Exception as exc:  # C23: a read path may never fail because its telemetry did - but see the line below
        print(
            f"  ⚠️  deployment telemetry NOT recorded ({surface}): {type(exc).__name__}: {exc}"
            f" — {len(ids)} deployment(s) are unrecorded, so this surface's worth is now UNDER-read (C16)",
            file=sys.stderr,
        )
        return 0
    return len(ids)


def read_events(path: Path | None = None) -> Iterator[dict]:
    """Every recorded deployment, in file order. A malformed row is a FAULT, never a row to skip."""
    target = path or ledger_path()
    if not target.exists():
        return
    with open(target, encoding="utf-8") as handle:
        for number, line in enumerate(handle, 1):
            stripped = line.strip()
            if not stripped:
                continue
            try:
                row: Any = json.loads(stripped)
            except json.JSONDecodeError as exc:
                raise SystemExit(
                    f"FAIL-CLOSED ({WRITER}): {target.name} line {number} is not JSON ({exc}) - a ledger with "
                    "an unreadable row is a ledger whose counts are a guess (C16)"
                ) from exc
            if not isinstance(row, dict):
                raise SystemExit(
                    f"FAIL-CLOSED ({WRITER}): {target.name} line {number} is not an object - see row shape "
                    f"v{schema_version()} (C16)"
                )
            yield row


def deployments(path: Path | None = None) -> dict[str, int]:
    """{fb_id: times_served}, derived from the ledger - the ONE derivation of the deployment count."""
    counts: dict[str, int] = {}
    for row in read_events(path):
        for fid in row.get("fb_ids") or []:
            counts[str(fid)] = counts.get(str(fid), 0) + 1
    return counts


def main(argv: Sequence[str] | None = None) -> int:
    """Human surface: the ledger's own reading, so the file never has to be read by hand."""
    import argparse

    parser = argparse.ArgumentParser(description="The serving deployment ledger (D-3557).")
    parser.add_argument("--limit", type=int, default=20, help="how many of the hottest FB ids to list")
    args = parser.parse_args(argv)

    target = ledger_path()
    rows: list[dict] = list(read_events(target))
    counts = deployments(target)
    events = len(rows)
    served = sum(int(row.get("returned") or 0) for row in rows)
    print(f"ledger      : {target.relative_to(ROOT)}")
    print(f"schema      : v{schema_version()}")
    print(f"events      : {events}")
    print(f"deployments : {served} across {len(counts)} distinct FB(s)")
    surfaces: dict[str, int] = {}
    for row in rows:
        key = str(row.get("surface") or "?")
        surfaces[key] = surfaces.get(key, 0) + 1
    for name in sorted(surfaces):
        print(f"  surface {name:<28} events={surfaces[name]}")
    if not events:
        print("  (empty - no serving surface has reported a deployment yet; that is a reading, not a fault)")
    hotter = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[: max(args.limit, 0)]
    for fid, times in hotter:
        print(f"  {fid:<28} served {times}x")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
