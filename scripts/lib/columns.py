#!/usr/bin/env python3
"""columns.py — resolve a named column from a real header, and FAIL LOUD when it is absent.

WHY THIS FILE EXISTS (BUG-1480, BUG-1482, BUG-1484 — one class, three disguises)
-------------------------------------------------------------------------------
The agent read `governance/evidence/annotator_csv/BUNDLE_REVIEW.csv` with `row.get("YOUR_VERDICT")`.
The column is named `YOUR_VERDICT (which principles are really in the text?)`, so every lookup
returned `None`, `or ''` turned that into an empty string, and the agent reported *"the YOUR_VERDICT
column is empty on all 11 rows"* — about a sheet that was fully answered by a human. The invented
emptiness then propagated into a decision, a bug entry and a report to the owner.

The root cause is not a typo. It is that `dict.get` **cannot fail**: a missing column and a blank cell
share one representation, so a resolver bug becomes a factual claim about a human's work. `row["x"]`
fails loud but breaks on any harmless header drift (Excel adds a trailing space, a column is re-cased,
a suffix is edited). Neither behaviour is acceptable for an evidence reader.

So there is exactly one way to read a named column in this repo, and it is this function:

    col = columns.resolve(header, "YOUR_VERDICT*")   # declared PREFIX, never a guess
    verdict = columns.cell(row, col)                  # KeyError -> ColumnNotFound, never ''

`resolve` matches on a NORMALISED header (stripped, internal whitespace collapsed, case-folded), so
cosmetic drift is tolerated; it matches on an exact name or a declared `prefix*`; and anything else —
no match, or a prefix that matches two columns — raises `ColumnNotFound` with the real header in the
message. Ambiguity is an error, not a coin flip: two matching columns means the spec is wrong and the
answer would depend on dict order.

USAGE
    from scripts.lib import columns
    header = reader.fieldnames or []
    col = columns.resolve(header, "Q3_has_principle*")
    for row in reader:
        print(columns.cell(row, col))

SELFTEST (known-answer, no file I/O)
    python3 scripts/lib/columns.py
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from typing import Any

_WS = re.compile(r"\s+")


class ColumnNotFound(LookupError):
    """A declared column spec matched no column, or matched more than one."""


def normalise(name: str) -> str:
    """Strip, collapse internal whitespace, casefold. Tolerates cosmetic header drift only."""
    return _WS.sub(" ", (name or "").strip()).casefold()


def resolve(header: Sequence[str], spec: str) -> str:
    """Return the REAL column name from `header` that `spec` designates.

    `spec` is either an exact name or a prefix written with a trailing `*`
    (e.g. `"YOUR_VERDICT*"`). Matching is on the normalised form, so a trailing space or a case
    change in the header does not break a reader — but a MISSING column always does.

    Raises ColumnNotFound (never returns a sentinel) when there is no match or more than one, because
    a silently absent column is the defect this module exists to prevent (BUG-1480).
    """
    if not header:
        raise ColumnNotFound("the sheet has no header row; refusing to read columns positionally")
    want = normalise(spec)
    prefix = want.endswith("*")
    needle = want[:-1].strip() if prefix else want
    if not needle:
        raise ColumnNotFound(f"empty column spec {spec!r}")

    norm = [(normalise(h), h) for h in header]
    exact = [real for n, real in norm if n == needle]
    if exact:
        return exact[0]
    if prefix:
        hits = [real for n, real in norm if n.startswith(needle)]
        if len(hits) == 1:
            return hits[0]
        if len(hits) > 1:
            raise ColumnNotFound(
                f"column spec {spec!r} is AMBIGUOUS: matches {hits}. A prefix that matches more "
                f"than one column makes the answer depend on header order; declare a longer spec.")
        raise ColumnNotFound(
            f"no column starts with {needle!r}. Real header ({len(header)} columns): {list(header)}")
    raise ColumnNotFound(
        f"no column named {needle!r}. Real header ({len(header)} columns): {list(header)}")


def cell(row: dict[str, Any], col: str) -> str:
    """Read one cell, returning '' only for a cell that EXISTS and is empty.

    A column missing from the row is ColumnNotFound, never ''. A blank cell and a missing column are
    different facts and must not share a representation.
    """
    if col not in row:
        raise ColumnNotFound(f"column {col!r} is not present on this row; keys={list(row)}")
    value = row[col]
    return "" if value is None else str(value)


def require(header: Sequence[str], specs: dict[str, str]) -> dict[str, str]:
    """Resolve a declared {role: spec} map in one call. Raises on the first failure, naming the role."""
    out: dict[str, str] = {}
    for role, spec in specs.items():
        try:
            out[role] = resolve(header, spec)
        except ColumnNotFound as e:
            raise ColumnNotFound(f"{role}: {e}") from e
    return out


def _selftest() -> None:
    """Known-answer controls. The two failures below are the real ones from BUG-1480."""
    header = ["bundle", "file", "passages", "books",
              "Q1_damaged_text_YN", "Q2_readable_but_no_principle_YN", "Q3_has_principle_YN",
              "principle_quote_10_40_words",
              "YOUR_VERDICT (which principles are really in the text?)", "note"]

    # exact and declared-prefix resolution
    assert resolve(header, "YOUR_VERDICT*") == "YOUR_VERDICT (which principles are really in the text?)"
    assert resolve(header, "Q3_has_principle_YN") == "Q3_has_principle_YN"
    # cosmetic drift is tolerated: trailing space + case
    assert resolve([" Q3_has_principle_YN "], "q3_has_principle_yn") == " Q3_has_principle_YN "
    assert resolve(["Q3_HAS_PRINCIPLE_YN"], "Q3_has_principle_YN") == "Q3_HAS_PRINCIPLE_YN"
    # BUG-1480 EXACTLY: the truncated spec must FAIL, never return a falsy value
    try:
        resolve(header, "YOUR_VERDICT")
        raise AssertionError("BUG-1480 regression: a truncated spec resolved")
    except ColumnNotFound:
        pass
    # ambiguity is an error, not a coin flip
    try:
        resolve(["Q1_a", "Q1_b"], "Q1*")
        raise AssertionError("an ambiguous prefix resolved instead of failing")
    except ColumnNotFound as e:
        assert "AMBIGUOUS" in str(e)
    # no header at all
    try:
        resolve([], "anything")
        raise AssertionError("an empty header resolved")
    except ColumnNotFound:
        pass
    # a blank cell is '' and a missing column is an exception — they must differ
    assert cell({"a": ""}, "a") == ""
    assert cell({"a": None}, "a") == ""
    try:
        cell({"a": 1}, "b")
        raise AssertionError("a missing column read as ''")
    except ColumnNotFound:
        pass

    # require() names the failing role
    got = require(header, {"verdict": "YOUR_VERDICT*", "quote": "principle_quote*"})
    assert got == {"verdict": "YOUR_VERDICT (which principles are really in the text?)",
                   "quote": "principle_quote_10_40_words"}
    print("columns selftest PASS")


if __name__ == "__main__":
    _selftest()
