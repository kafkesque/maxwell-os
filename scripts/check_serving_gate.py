#!/usr/bin/env python3
"""scripts/check_serving_gate.py - the D274a CI invariant, as a rail over the LIVE store (BUG-499).

WHY: D274a ruled that status is a function of the VERIFICATION RECORD and required a CI invariant
(status=PASS implies factual.passed and s5_reason not in the negative set). The derivation and its
assertion exist in pipeline/serving_gate.py and the WRITER calls them
(scripts/apply_serving_gate.py:97) - but until this rail NOTHING evaluated a single STORED row, so the
invariant could never fail. A rule checkable only by the code that writes the data is the BUG-482
class: the rail built to be un-silent was itself silent.

WHAT THIS DOES NOT DO: it does not re-implement any rule. It imports derive_status AND
derive_epistemic_status from the ONE implementation (C21), so a change to a rule changes this check in
the same commit. A second implementation here would be a second truth.

OUTCOME PER ROW (fail-closed, C16 - an un-evaluable row is NOT a pass):
  MATCH           the stored status equals what the verification record derives
  STATUS_MISMATCH the row was written by something other than the one writer (DEFECT)
  REASON_MISMATCH a PASS row whose s5_reason is not the reason the record implies (DEFECT)
  UNDECIDABLE     no factual check and no dedup marker: the record cannot be evaluated (DEFECT)

BUG-499, RULED 2026-09-25 - the ontology question (which of status / epistemic_status is canonical).
MEASURED: epistemic_status is a FORWARD determinant of status (every label maps to exactly ONE status)
AND every stored label re-derives from the SAME record (factual.passed + isor.rating) with 0/7,995
mismatch. The label is therefore a strict REFINEMENT of the status partition - the 1:1 is a theorem
about one shared record, not a hidden gate - and the honest declaration is co_derived, under which this
rail must PROVE the shared source by re-deriving every stored label. The three relationships below are
declared in config/serving_gate.yaml (a config act, C12 - never an edit in this file):
  unruled        report the coupling and exit 2 (owner-owed, loud not fatal)
  derived_mirror status is declared a mirror OF the label - shape only, checks NO provenance
  independent    the two must decouple, so a 1:1 is a DEFECT (exit 1)
  co_derived     both are functions of the SAME record; the rail re-derives the label per row

Exit: 0 ok | 1 defect | 2 owner-owed (loud, NOT fatal - BUG-457 convention).
Usage: python3 scripts/check_serving_gate.py [--selftest]
"""
from __future__ import annotations

import argparse
import collections
import json
import sqlite3
import sys
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from pipeline.schema_accessor import (  # noqa: E402 - BUG-1393/BUG-1394: the ONE isor derivation (C21)
    ISOR_SCORE_TOLERANCE,
    isor_score,
)
from pipeline.serving_gate import (  # noqa: E402 - the ONE rule, imported never re-implemented (C21)
    MATCH,
    REASON_MISMATCH,
    STATUS_MISMATCH,
    UNDECIDABLE,
    derive_epistemic_status,
    factual_check,
    load_config,
    load_label_config,
    negative_reasons,
    store_verdict,
)

GATE_CONFIG = ROOT / "config" / "serving_gate.yaml"
EXIT_OK, EXIT_DEFECT, EXIT_OWED = 0, 1, 2
PASS = "PASS"
LABEL_MATCH, LABEL_MISMATCH = "LABEL_MATCH", "LABEL_MISMATCH"
#: BUG-1393: the ISOR limb's four outcomes. ABSENT and UNMEASURED_CANONICAL are NOT mismatches - they are
#: the two reasons a row cannot be compared, and they are COUNTED so a shrinking comparison population is
#: visible rather than silent (a check that quietly compares fewer rows reads as greener than it is).
ISOR_MATCH, ISOR_MISMATCH = "ISOR_MATCH", "ISOR_MISMATCH"
ISOR_ABSENT, ISOR_UNMEASURED = "ISOR_ABSENT", "ISOR_UNMEASURED_CANONICAL"
#: BUG-1394 (the PRODUCER limb): `isor.score` is a DERIVED cell that had NO reader while `confidence_score`
#: consumed it - so a stale composite could sit on a served row with every rail green. These two outcomes are its
#: own: a score that equals the ONE derivation, and a score that does not. ABSENT/UNMEASURED are SHARED with the
#: rating limb on purpose - they are the same two reasons a row cannot be compared at all, counted in each limb so
#: a shrinking comparison population stays visible (D-3273).
ISOR_SCORE_MATCH, ISOR_SCORE_MISMATCH = "ISOR_SCORE_MATCH", "ISOR_SCORE_MISMATCH"
#: BUG-1617: the third limb. The rating limb compares a CLAIM and the score limb compares a SUM; neither compares
#: the object's own COMPONENT COUNTS against the lists they summarise, so 47 stored objects could assert 42 sources
#: over 39 ids while both rails stayed green.
ISOR_COUNT_MATCH, ISOR_COUNT_MISMATCH = "ISOR_COUNT_MATCH", "ISOR_COUNT_MISMATCH"
#: BUG-1620: the FOURTH limb, and the first one that measures what a QUERY RETURNS rather than what a row HOLDS.
#: Every limb above compares a stored cell against its derivation, so all of them can be green over a READ PATH that
#: cannot reach the rows at all. MEASURED 2026-11-19: `include_quarantine=True` returned 4,514 of 7,649 rows - zero
#: quarantined rows - because a SECOND filter on `classification_status`, added when that column was constant 'CLEAN'
#: (a no-op) and later re-derived FROM `status` (a copy), excluded exactly the population the opt-in exists for.
RETRIEVE_MATCH, RETRIEVE_MISMATCH = "RETRIEVE_MATCH", "RETRIEVE_MISMATCH"
#: BUG-1619/D-3601: the FIFTH limb - the object's COMPONENT SCORES. Three limbs already compare a stored cell
#: (rating, composite, counts) and NONE compares the three numbers the composite is made of. D-3601 rewrote
#: `domain_score` on 5,698 rows, and until this limb exists a wrong component with a right composite would have been
#: invisible to every instrument in the tree. MEASURED at the moment it was added: 3 rows disagree, and they are
#: THE SAME 3 rows the rating limb already owns - so this limb reads 0 and adds no second bookkeeping (D-3436).
ISOR_COMPONENT_MATCH, ISOR_COMPONENT_MISMATCH = "ISOR_COMPONENT_MATCH", "ISOR_COMPONENT_MISMATCH"
#: The composite's own tolerance, IMPORTED from the derivation that rounds it (C21): two numbers differing by less
#: than half the last printed digit are the SAME number, and a comparator that used `==` on floats would invent a
#: defect out of binary representation - the instrument's error, never the store's.
LABEL_RELATIONSHIPS = ("unruled", "derived_mirror", "independent", "co_derived")
REQUIRED_KEYS = (
    "db", "table", "col_status", "col_reason", "col_verification", "col_duplicate_of", "col_label",
    "col_isor", "max_status_mismatch", "max_reason_mismatch", "max_undecidable", "max_label_mismatch",
    "label_relationship", "col_source_books", "col_source_ids", "col_domains", "max_isor_mismatch",
    "max_isor_score_mismatch", "max_isor_count_mismatch", "max_retrieval_mismatch",
    "max_isor_component_mismatch",
)


def load_rail_config() -> dict[str, Any]:
    """The declared rail block. Raises SystemExit naming any missing key - a rail with a guessed
    path or column is a rail that can check the wrong table (C12). An unknown label_relationship is
    fatal too: a rail that does not understand its own declaration cannot check anything (C16)."""
    doc = yaml.safe_load(GATE_CONFIG.read_text(encoding="utf-8"))
    rail = (doc or {}).get("rail")
    if not isinstance(rail, dict):
        raise SystemExit("FAIL check-serving-gate: config/serving_gate.yaml has no 'rail' block")
    missing = [k for k in REQUIRED_KEYS if k not in rail]
    if missing:
        raise SystemExit("FAIL check-serving-gate: config/serving_gate.yaml#rail is missing " + ", ".join(missing))
    if str(rail["label_relationship"]) not in LABEL_RELATIONSHIPS:
        raise SystemExit("FAIL check-serving-gate: rail.label_relationship=" + str(rail["label_relationship"])
                         + " is not one of " + ", ".join(LABEL_RELATIONSHIPS))
    return rail


def load_ontology() -> dict[str, Any]:
    """The declared label ontology, fail-closed: an unreadable rule is not a rule (C16/BUG-499)."""
    try:
        return load_label_config()
    except ValueError as exc:
        raise SystemExit("FAIL check-serving-gate: the declared label ontology is malformed: " + str(exc)) from exc


# BUG-502: this file used to keep its own copy of the row comparator. Two implementations of one
# rule are two truths, so the comparison now lives in pipeline/serving_gate.py::store_verdict and
# is imported above; the alias keeps the call sites and the known-answer controls unchanged, which
# is what proves the refactor preserved behaviour.
evaluate_row = store_verdict


def rating_of(isor_raw: object) -> str | None:
    """Read the ISOR rating from the stored column (JSON string or parsed dict); None when absent."""
    isor = isor_raw
    if isinstance(isor, str):
        try:
            isor = json.loads(isor)
        except (json.JSONDecodeError, TypeError):
            return None
    return isor.get("rating") if isinstance(isor, dict) else None


def evaluate_label(
    stored_label: object, verification_results: object, isor_raw: object, lab_cfg: dict[str, Any]
) -> tuple[str, str]:
    """BUG-499: re-derive the label from the SAME record and compare with what is stored.

    This is what makes co_derived a rail with teeth rather than an assertion of intent: it inspects
    the label's PROVENANCE, not just the shape of its coupling with status. A stored label that no
    longer re-derives from the record was hand-set (a second writer) or the one rule moved and the
    rows did not - both are drift. Absent record: the status rail already fails that row closed.
    """
    factual = factual_check(verification_results)
    if factual is None:
        return LABEL_MATCH, ""
    passed = bool(factual.get("passed"))
    rating = rating_of(isor_raw)
    expected = derive_epistemic_status(passed, rating, lab_cfg)
    if str(stored_label or "") != expected:
        return LABEL_MISMATCH, (f"stored label {str(stored_label)!r} but the record derives {expected!r} "
                               f"(fact_passed={passed}, isor_rating={rating!r})")
    return LABEL_MATCH, ""


def _json_list(raw: object) -> list[str] | None:
    """Parse a stored list column; None when the cell is absent or unparseable.

    Args:
        raw: the column's stored value (a JSON string, a list, or None).

    Returns:
        The list of strings, or None when nothing usable is stored.
    """
    if isinstance(raw, list):
        return [str(v) for v in raw]
    if isinstance(raw, str) and raw.strip():
        try:
            parsed = json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            return None
        if isinstance(parsed, list):
            return [str(v) for v in parsed]
    return None


def evaluate_isor(
    isor_raw: object, source_books: object, source_ids: object, domains: object
) -> tuple[str, str]:
    """BUG-1393: re-derive the stored ISOR rating from the row's OWN canonical inputs.

    WHY THIS LIMB EXISTS. `evaluate_label` above proves the label is a function of the record, and it is —
    on every row. But its input is the STORED `isor` cell, so a record whose `isor` was computed by a
    DIFFERENT derivation than today's reads as a perfect match. MEASURED 2026-11-11: 540 rows hold a
    rating that `isor_score` no longer produces, 389 of them served, and the label limb was green through
    all of it. A limb that checks the label but never the label's input measures the wrong end of the same
    chain (D-3273).

    THREE OUTCOMES THAT ARE NOT DEFECTS, each named so it cannot be read as one:
      ISOR_ABSENT          no stored isor at all (1,049 rows, the `s5_not_applicable` disposition, D-2942).
                           Absent is not zero (D-2957) and it is not a mismatch.
      ISOR_UNMEASURED      no canonical `source_ids`: the only derivation left is `fb_source_ids`'s
                           FILENAME fallback, which is precisely the defect BUG-939 fixed, so comparing
                           through it would re-create the error rather than detect it.
      ISOR_MATCH           the stored rating equals the one derivation's answer.

    Args:
        isor_raw: the stored `isor` cell (JSON string or parsed dict).
        source_books: the stored raw provenance (filenames).
        source_ids: the stored CANONICAL source identities (the input BUG-939 ruled isor must count).
        domains: the stored domains list.

    Returns:
        (outcome, detail) where outcome is one of the four constants above.
    """
    stored = isor_raw
    if isinstance(stored, str):
        try:
            stored = json.loads(stored)
        except (json.JSONDecodeError, TypeError):
            stored = None
    if not isinstance(stored, dict) or not stored.get("rating"):
        return ISOR_ABSENT, "no stored isor rating"
    ids = _json_list(source_ids)
    if not ids:
        return ISOR_UNMEASURED, "no canonical source_ids: the filename fallback is the defect itself"
    row = {"source_books": _json_list(source_books) or [], "source_ids": ids,
           "domains": _json_list(domains) or []}
    derived = isor_score(row)
    if str(stored.get("rating")) == str(derived.get("rating")):
        return ISOR_MATCH, ""
    return ISOR_MISMATCH, (f"stored isor rating {stored.get('rating')!r} (n_sources="
                           f"{stored.get('n_sources')!r}) but the ONE derivation reads "
                           f"{derived.get('rating')!r} (n_sources={derived.get('n_sources')!r}) from "
                           f"{len(ids)} canonical source id(s)")


def _parse_isor(isor_raw: object) -> dict[str, Any] | None:
    """Parse a stored `isor` cell, or None when it is absent or unreadable.

    Args:
        isor_raw: the stored cell (JSON string or parsed dict).

    Returns:
        The parsed mapping, or None.
    """
    stored = isor_raw
    if isinstance(stored, str):
        try:
            stored = json.loads(stored)
        except (json.JSONDecodeError, TypeError):
            return None
    return stored if isinstance(stored, dict) and stored.get("rating") else None


def _derive_isor(source_books: object, source_ids: object, domains: object) -> dict[str, Any]:
    """Re-derive the whole ISOR object from a row's own CANONICAL inputs.

    Args:
        source_books: the stored raw provenance (filenames).
        source_ids: the stored CANONICAL source identities.
        domains: the stored domains list.

    Returns:
        The derivation (score, rating, counts, detail).
    """
    return isor_score({"source_books": _json_list(source_books) or [], "source_ids": _json_list(source_ids),
                       "domains": _json_list(domains) or []})


def evaluate_isor_score(
    isor_raw: object, source_books: object, source_ids: object, domains: object
) -> tuple[str, str]:
    """BUG-1394: re-derive the stored ISOR COMPOSITE, the derived cell `confidence_score` consumes.

    WHY THIS LIMB EXISTS. `evaluate_isor` above compares the stored RATING against the one derivation - a claim
    about the world. `isor.score` is not a claim: it is a weighted sum over cells the row already carries (0.50
    author, 0.25 domain, 0.25 count), and `pipeline.serving_gate.derive_conf_and_review` consumes it with a 0.4
    weight. MEASURED 2026-11-11: 432 of the 6,608 rows carrying an isor hold a composite the ONE derivation does
    not produce, every one of them with a MATCHING rating - so the rating limb was green through all 432 while the
    served confidence on those rows rested on a number nothing checked. Repairing a cell no instrument reads would
    land a value no instrument could falsify (D-3273), which is why the READER comes before the repair.

    A row whose RATING already mismatches is NOT counted here. It is counted by the rating limb against its own
    shrink-only ceiling (8), and counting one defect in two books would make every ceiling a function of the other
    (the double-bookkeeping D-3436 forbids at the graph grain). This limb judges the composite only where the
    rating agrees, so its ceiling means exactly one thing: "the composite grammar moved on N rows and the ratings
    did not".

    Args:
        isor_raw: the stored `isor` cell (JSON string or parsed dict).
        source_books: the stored raw provenance (filenames).
        source_ids: the stored CANONICAL source identities (the input BUG-939 ruled isor must count).
        domains: the stored domains list.

    Returns:
        (outcome, detail) where outcome is one of the four constants above.
    """
    outcome, detail = evaluate_isor(isor_raw, source_books, source_ids, domains)
    if outcome != ISOR_MATCH:
        return outcome, detail
    stored = _parse_isor(isor_raw) or {}
    derived = _derive_isor(source_books, source_ids, domains)
    stored_score, derived_score = stored.get("score"), derived.get("score")
    if not isinstance(stored_score, (int, float)) or not isinstance(derived_score, (int, float)):
        return ISOR_SCORE_MISMATCH, (f"stored isor score {stored_score!r} is not a number, but the ONE "
                                     f"derivation reads {derived_score!r} - a composite that cannot be compared "
                                     f"is not a matching composite")
    if abs(float(stored_score) - float(derived_score)) <= ISOR_SCORE_TOLERANCE:
        return ISOR_SCORE_MATCH, ""
    return ISOR_SCORE_MISMATCH, (f"stored isor score {stored_score!r} but the ONE derivation reads "
                                 f"{derived_score!r} (n_sources={derived.get('n_sources')!r}, "
                                 f"n_authors={derived.get('n_authors')!r}, n_domains={derived.get('n_domains')!r}) "
                                 f"from {len(_json_list(source_ids))} canonical source id(s)")


#: The counts that are PURE FUNCTIONS of the row's own lists, with no parser in between (BUG-1617). Kept
#: identical to the writer's WITNESS_KEYS by construction rather than by coincidence: n_authors is excluded in both
#: because it runs through _author_identity, so a parser change would fire both instruments on unchanged inputs.
COUNT_KEYS: tuple[tuple[str, str], ...] = (("n_sources", "source_ids"), ("n_domains", "domains"))


def evaluate_isor_count(
    isor_raw: object, source_books: object, source_ids: object, domains: object
) -> tuple[str, str]:
    """BUG-1617: re-derive the stored object's OWN component counts against the lists it summarises.

    WHY THIS LIMB EXISTS. A stored `isor` object carries `n_sources`, `n_authors` and `n_domains`, each a function
    of the row's own cells. The rating limb compares the CLAIM and the score limb compares the weighted SUM; the
    counts were compared by NOTHING, and the writer's own equality test compared one field, so 47 objects could
    assert 42 sources over 39 ids with every rail green. The count is what a reader would quote as the evidence
    breadth, so a wrong count is a false statement about the evidence even where the derived claim is unchanged.

    A row whose RATING already mismatches is NOT counted here (the rating limb owns it, D-3436 double-bookkeeping),
    so this ceiling means exactly one thing: "the counts disagree on N rows whose claims all re-derive".

    Args:
        isor_raw: the stored `isor` cell.
        source_books: the stored raw provenance (read by the derivation, not by this comparator).
        source_ids: the stored CANONICAL source identities.
        domains: the stored domains list.

    Returns:
        (outcome, detail).
    """
    outcome, detail = evaluate_isor(isor_raw, source_books, source_ids, domains)
    if outcome != ISOR_MATCH:
        return outcome, detail
    stored = _parse_isor(isor_raw) or {}
    live = {"source_ids": _json_list(source_ids) or [], "domains": _json_list(domains) or []}
    bad: list[str] = []
    for count_key, list_key in COUNT_KEYS:
        have = stored.get(count_key)
        if isinstance(have, bool) or not isinstance(have, int):
            continue
        want = len(set(live[list_key]))
        if have != want:
            bad.append(str(count_key) + " " + str(have) + "!=" + str(want))
    if bad:
        return ISOR_COUNT_MISMATCH, "stored isor counts disagree with the cells they summarise: " + ", ".join(bad)
    return ISOR_COUNT_MATCH, ""


COMPONENT_KEYS: tuple[str, ...] = ("author_score", "domain_score", "count_score")


def evaluate_isor_components(
    isor_raw: object, source_books: object, source_ids: object, domains: object
) -> tuple[str, str]:
    """BUG-1619/D-3601: re-derive the three COMPONENT SCORES the composite is a weighted sum of.

    WHY THIS LIMB EXISTS, AND WHY IT ARRIVED AFTER THE REPAIR RATHER THAN BEFORE IT. `evaluate_isor` compares the
    RATING (a claim about the world), `evaluate_isor_score` compares the COMPOSITE (a sum), and `evaluate_isor_count`
    compares the COUNTS (the inputs the object summarises). NONE of them compares `author_score`, `domain_score` or
    `count_score` - the three numbers the sum is made of. MEASURED 2026-11-19, the day D-3601 rewrote `domain_score`
    on 5,698 rows: a wrong component carrying a right composite would have been green in every rail in this tree,
    which is BUG-1617's defect class one level down (a cell no instrument reads).

    It arrived AFTER the repair because the repair is what made the cell load-bearing: before 2026-11-19 the
    domain component had one value shape and no reader; now it is the cell that decides whether a single-work claim
    is credited with corroboration breadth, so it must be falsifiable (D-3273: a verdict may not claim more than its
    instrument - and here the reverse: a REPAIR may not be settled by an instrument that cannot see it).

    DOUBLE-BOOKING (D-3436): a row whose RATING already mismatches is owned by the rating limb and is NOT counted
    here, exactly as in the score and count limbs. The three rows this limb would otherwise report are precisely
    the three the rating limb reports. THAT IS SUFFICIENT, and it was verified rather than assumed: the only lawful
    repair for a rating-mismatched row is scripts/rederive_isor_store.py, whose write is a single statement
    "SET isor = ?" carrying the WHOLE derived object - so the components are corrected WITH the rating, and the
    owner is single because there is one ACTION, not because the component was judged unimportant.

    Args:
        isor_raw: the stored `isor` cell (JSON string or parsed dict).
        source_books: the stored raw provenance (filenames).
        source_ids: the stored CANONICAL source identities.
        domains: the stored domains list.

    Returns:
        (outcome, detail) where outcome is one of ISOR_COMPONENT_MATCH / ISOR_COMPONENT_MISMATCH, or one of the
        rating limb's outcomes when the row belongs to it.
    """
    outcome, detail = evaluate_isor(isor_raw, source_books, source_ids, domains)
    if outcome != ISOR_MATCH:
        return outcome, detail
    stored = _parse_isor(isor_raw) or {}
    derived = _derive_isor(source_books, source_ids, domains)
    bad: list[str] = []
    for key in COMPONENT_KEYS:
        have, want = stored.get(key), derived.get(key)
        if have is None:
            #: ABSENT IS NOT ZERO (D-2957): a component the object does not carry cannot be compared, and calling
            #: it a match would let a stripped object pass every limb.
            bad.append(str(key) + " ABSENT")
            continue
        if isinstance(have, bool) or not isinstance(have, (int, float)):
            bad.append(str(key) + " " + repr(have) + " is not a number")
            continue
        if abs(float(have) - float(want)) > 1e-9:
            bad.append(str(key) + " " + repr(have) + "!=" + repr(want))
    if bad:
        return ISOR_COMPONENT_MISMATCH, ("stored isor components disagree with the ONE derivation: " + ", ".join(bad)
                                         + f" (n_sources={derived.get('n_sources')!r}, "
                                           f"n_authors={derived.get('n_authors')!r}, "
                                           f"n_domains={derived.get('n_domains')!r})")
    return ISOR_COMPONENT_MATCH, ""


def evaluate_retrieval_contract(
    conn: sqlite3.Connection,
    *,
    opt_in_rows: int | None = None,
    default_rows: int | None = None,
) -> tuple[str, str, int, int]:
    """D2330's retrieval contract as a MEASUREMENT of what a query RETURNS (BUG-1620).

    WHY THIS LIMB EXISTS. The four limbs above compare CELLS; D2330 is a promise about a QUERY, and nothing in this
    tree measured one. The contract has two halves and they point in opposite directions, so a single count cannot
    see it: the DEFAULT path must return exactly the PASS rows (quarantine is never surfaced unasked), and the OPT-IN
    path must return the WHOLE store (the flag's only meaning). A filter that is too narrow on the opt-in and a
    filter that is too wide on the default are the same defect class seen from two sides, which is why both are
    checked and why the controls come in a PAIR.

    INSTRUMENT, NOT OPINION (D-3273): it calls the SAME `search_keyword` the serving layer calls, with the same
    arguments, and counts what comes back. It re-implements no predicate; a change to the read path changes this
    reading in the same commit (C21).

    `opt_in_rows`/`default_rows` exist ONLY so the known-answer controls can feed a deliberately-wrong count in and
    watch this function refuse it - the same shape the other limbs use (`evaluate_isor_count` takes its cells, not
    its verdict). Nothing in production passes them.

    Returns (outcome, detail, opt_in_count, default_count).
    """
    from pipeline.retrieve import CANONICAL_RUN, search_keyword

    has_run = "pipeline_run_id" in {r[1] for r in conn.execute("PRAGMA table_info(fbs)")}
    if has_run:
        total = int(conn.execute("SELECT count(*) FROM fbs WHERE pipeline_run_id = ?", (CANONICAL_RUN,)).fetchone()[0])
        passed = int(conn.execute("SELECT count(*) FROM fbs WHERE status = ? AND pipeline_run_id = ?",
                                  (PASS, CANONICAL_RUN)).fetchone()[0])
    else:
        total = int(conn.execute("SELECT count(*) FROM fbs").fetchone()[0])
        passed = int(conn.execute("SELECT count(*) FROM fbs WHERE status = ?", (PASS,)).fetchone()[0])
    # limit is total + 1 so a TRUNCATED read can never be mistaken for a short one (D-3273: the instrument must be
    # able to tell "the query stopped" from "the store is short").
    opt_in = opt_in_rows if opt_in_rows is not None else len(
        search_keyword(conn, query=None, include_quarantine=True, limit=total + 1))
    default = default_rows if default_rows is not None else len(
        search_keyword(conn, query=None, limit=total + 1))
    faults: list[str] = []
    if opt_in != total:
        faults.append(f"the opt-in returned {opt_in} of {total} row(s): D2330 makes QUARANTINE retrievable when the "
                      f"caller asks, so a short read means a SECOND gate is excluding the population the flag exists for")
    if default != passed:
        faults.append(f"the default path returned {default}, not the {passed} PASS row(s): quarantined content is "
                      f"opt-in only, and a wider default serves unverified rows unasked")
    if faults:
        return RETRIEVE_MISMATCH, "; ".join(faults), opt_in, default
    return RETRIEVE_MATCH, "", opt_in, default


def read_rows(rail: dict[str, Any]) -> tuple[list[tuple[Any, ...]], list[str]]:
    """Read (status, reason, verification, duplicate_of, label, isor, content_type, books, ids, domains).

    BUILT BY BUG-1393 (D-3435). The label limb proves the LABEL re-derives from the RECORD. It cannot see
    whether the record's own `isor` cell still re-derives from the row's CANONICAL inputs — and on
    2026-11-11 it did not, on 540 rows, because BUG-939 changed `isor_score` to count `source_ids` and the
    stored cells were never re-derived. The three canonical columns are read for that comparison.

    Returns (rows, schema_notes). Raises SystemExit when a declared column does not exist - a declared
    column that is absent means this rail is checking a different table than the one it claims.
    READ-ONLY BY CONSTRUCTION (mode=ro): a check must not be able to write (BUG-491 class, R-D410).
    """
    db = ROOT / str(rail["db"])
    if not db.exists():
        raise SystemExit(f"FAIL check-serving-gate: declared db {rail['db']} does not exist")
    table = str(rail["table"])
    conn = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        present = {r[1] for r in conn.execute(f"PRAGMA table_info({table})")}
        keys = ("col_status", "col_reason", "col_verification", "col_duplicate_of", "col_label",
                "col_isor", "col_content_type", "col_source_books", "col_source_ids", "col_domains")
        cols = [str(rail[k]) for k in keys]
        missing = [c for c in cols if c not in present]
        if missing:
            raise SystemExit(f"FAIL check-serving-gate: declared column(s) absent from {table}: {missing}")
        rows = list(conn.execute(f"SELECT {', '.join(cols)} FROM {table}"))
    finally:
        conn.close()
    return rows, [f"{table} carries {len(present)} column(s)"]


def _retrieval_fixture() -> sqlite3.Connection:
    """A three-row store for D2330's controls: one PASS, two QUARANTINE (one `neutral`, one not-applicable).

    Both quarantined rows carry classification_status='FAILED', because that is the value the retired second filter
    keyed on: a fixture without it would have passed against the DEFECT, which is how the dead contract test stayed
    "green" (BUG-1620). The columns present are exactly those `search_keyword` reads or orders by.
    """
    from pipeline.retrieve import CANONICAL_RUN

    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute("""CREATE TABLE fbs (fb_id TEXT, name TEXT, definition TEXT, keywords TEXT, status TEXT,
                    s5_reason TEXT, confidence_score REAL, is_convergent INTEGER, source_diversity INTEGER,
                    is_summary INTEGER, pipeline_run_id TEXT, classification_status TEXT)""")
    for fb_id, status, reason, class_status in (
        ("pass1", PASS, "entail", "CLEAN"),
        ("q_neutral", "QUARANTINE", "neutral", "FAILED"),
        ("q_na", "QUARANTINE", "s5_not_applicable", "FAILED"),
    ):
        conn.execute(
            "INSERT INTO fbs (fb_id, name, definition, keywords, status, s5_reason, confidence_score, is_convergent, "
            "source_diversity, is_summary, pipeline_run_id, classification_status) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (fb_id, fb_id, fb_id, "", status, reason, 0.5, 0, 1, 0, CANONICAL_RUN, class_status),
        )
    return conn


def selftest(cfg: dict[str, Any], neg: set[str], lab_cfg: dict[str, Any]) -> int:
    """KNOWN-ANSWER CONTROLS through the same classifiers the DB rows go through.

    A guardrail that has never been observed failing is not a guardrail. Each control names the class
    it must produce, so a classifier that has stopped detecting that class fails LOUDLY here instead of
    going quiet on the live store.
    """
    good = '[{"check_name": "factual", "passed": true, "detail": "ENTAIL 3/3"}]'
    bad_nli = '[{"check_name": "factual", "passed": false, "detail": "CONTRA 3/3"}]'
    no_factual = '[{"check_name": "mechanism", "passed": true, "detail": "ok"}]'
    controls = [
        ("a verified row stored as PASS is a MATCH", (PASS, "entail", good, None, None), MATCH),
        ("PASS with factual.passed False is a STATUS_MISMATCH", (PASS, "entail", bad_nli, None, None), STATUS_MISMATCH),
        ("PASS carrying the negative reason contra is a REASON_MISMATCH", (PASS, "contra", good, None, None), REASON_MISMATCH),
        ("a verified row stored as QUARANTINE is a STATUS_MISMATCH", ("QUARANTINE", "neutral", good, None, None), STATUS_MISMATCH),
        ("no factual check at all is UNDECIDABLE, never a pass", (PASS, "entail", no_factual, None, None), UNDECIDABLE),
        # D-2942 (D2590) known-answer controls: a disposition nobody has watched fire is a comment.
        ("a principle with NO record is still UNDECIDABLE (the scoping control)",
         (PASS, "entail", no_factual, None, "principle"), UNDECIDABLE),
        ("a role with no factual claim + no record derives not-applicable, NOT undecidable",
         ("QUARANTINE", "s5_not_applicable", no_factual, None, "process_template"), MATCH),
        ("the same role stored with the WRONG reason is a REASON_MISMATCH",
         ("QUARANTINE", "unknown", no_factual, None, "tool_instruction"), REASON_MISMATCH),
        ("a role with no factual claim can NEVER be stored as PASS",
         (PASS, "entail", no_factual, None, "growth_edge"), STATUS_MISMATCH),
    ]
    failed = 0
    for name, row, want in controls:
        got, detail = evaluate_row(row[0], row[1], row[2], row[3], cfg, neg, content_type=row[4])
        if got != want:
            failed += 1
            print(f"FAIL check-serving-gate --selftest: {name} -> {got} ({detail}); expected {want}")
        else:
            print(f"  control ok: {got:15s} {name}")

    # ── BUG-1393: the ISOR limb's own known-answer controls (a control nothing can see fire is a comment) ──
    # The positive control is the live defect, reconstructed: three EDITIONS of one work stored as three
    # sources. The two "not a defect" outcomes are controlled too, because the cheap way to make this limb
    # green would be to let an absent cell or a missing canonical id read as a match.
    editions = json.dumps(["Thinking with Type (2nd ed) (Lupton).md",
                           "Thinking with Type (3rd ed) (Lupton).md",
                           "[Lupton]_Thinking_with_Type.md"])
    one_work = json.dumps(["b493cb22642868f1"])
    stale_strong = json.dumps({"rating": "strong", "n_sources": 3})
    fresh_weak = json.dumps({"rating": "weak", "n_sources": 1})
    isor_controls = [
        ("a stored isor built from three EDITIONS of one work is a MISMATCH",
         (stale_strong, editions, one_work, "[]"), ISOR_MISMATCH),
        ("the same row re-derived to weak is a MATCH", (fresh_weak, editions, one_work, "[]"), ISOR_MATCH),
        ("no stored isor is ABSENT, never a mismatch (absent is not zero)", (None, editions, one_work, "[]"),
         ISOR_ABSENT),
        ("no canonical source_ids is UNMEASURABLE, never a match (the filename fallback IS the defect)",
         (stale_strong, editions, "[]", "[]"), ISOR_UNMEASURED),
    ]
    for name, args, want in isor_controls:
        got, detail = evaluate_isor(*args)
        if got != want:
            failed += 1
            print(f"FAIL check-serving-gate --selftest: {name} -> {got} ({detail}); expected {want}")
        else:
            print(f"  control ok: {got:26s} {name}")
    #: BUG-1394 (the PRODUCER limb): the composite is a SEPARATE cell from the rating, so it needs its own
    #: known answers - and the one that matters most is the pair that reads identically to the rating limb.
    #: The control rows are built FROM the derivation, so the RATING always agrees and only the composite
    #: differs - that is the one condition under which this limb is the only thing that can see the defect.
    #: Hardcoding a rating here would turn a legitimate future change to the grammar into a red control, which
    #: teaches a reader to edit controls instead of reading them.
    _derived = isor_score({"source_books": [], "source_ids": ["a", "b"], "domains": []})
    _stale = round(float(_derived["score"]) + 0.1, 3) if float(_derived["score"]) < 0.9 else 0.123
    same_rating_stale_score = json.dumps({"rating": _derived["rating"], "n_sources": _derived["n_sources"],
                                          "score": _stale})
    same_rating_correct = json.dumps(dict(_derived))
    score_controls = [
        ("a stored composite the ONE derivation does not produce is a SCORE MISMATCH (the rating agrees, so the "
         "rating limb is green and this is the only limb that can see it)",
         (same_rating_stale_score, "[]", json.dumps(["a", "b"]), "[]"), ISOR_SCORE_MISMATCH),
        ("the same row carrying the derived composite is a SCORE MATCH",
         (same_rating_correct, "[]", json.dumps(["a", "b"]), "[]"), ISOR_SCORE_MATCH),
        ("a stored score that is not a number is a MISMATCH, not an exemption",
         (json.dumps({"rating": _derived["rating"], "score": None}), "[]", json.dumps(["a", "b"]), "[]"),
         ISOR_SCORE_MISMATCH),
        ("a row whose RATING already mismatches is NOT counted twice - the rating limb owns it",
         (stale_strong, editions, one_work, "[]"), ISOR_MISMATCH),
        ("no stored isor is ABSENT here too (absent is not zero)",
         (None, editions, one_work, "[]"), ISOR_ABSENT),
        ("no canonical source_ids is UNMEASURABLE here too",
         (stale_strong, editions, "[]", "[]"), ISOR_UNMEASURED),
    ]
    for name, args, want in score_controls:
        got, detail = evaluate_isor_score(*args)
        if got != want:
            failed += 1
            print(f"FAIL check-serving-gate --selftest: {name} -> {got} ({detail}); expected {want}")
        else:
            print(f"  control ok: {got:26s} {name}")
    #: BUG-1617 PAIRED CONTROLS. The population this limb exists for is "counts disagree while the claim and the
    #: composite both re-derive" - so both controls are built from the derivation, and the ONLY difference between
    #: them is one stored count. A pair, because a single control would pass whether the limb fired on the right
    #: field or on all of them.
    count_bad = dict(_derived)
    count_bad["n_sources"] = int(_derived["n_sources"]) + 1
    count_controls = [
        ("a stored count that disagrees with the list it summarises is a COUNT MISMATCH while claim and composite "
         "both re-derive",
         (json.dumps(count_bad), "[]", json.dumps(["a", "b"]), "[]"), ISOR_COUNT_MISMATCH),
        ("the same row with the DERIVED counts is a COUNT MATCH",
         (same_rating_correct, "[]", json.dumps(["a", "b"]), "[]"), ISOR_COUNT_MATCH),
        ("a row whose RATING already mismatches is NOT counted twice - the rating limb owns it",
         (stale_strong, editions, one_work, "[]"), ISOR_MISMATCH),
        ("no stored isor is ABSENT here too (absent is not zero)",
         (None, editions, one_work, "[]"), ISOR_ABSENT),
    ]
    for name, args, want in count_controls:
        got, detail = evaluate_isor_count(*args)
        if got != want:
            failed += 1
            print(f"FAIL check-serving-gate --selftest: {name} -> {got} ({detail}); expected {want}")
        else:
            print(f"  control ok: {got:19s} {name}")
    #: BUG-1619/D-3601 PAIRED CONTROLS - the FIFTH limb. Every control row below has a rating, a composite AND
    #: counts that all re-derive, so the four limbs above stay green and this one is the only thing that can see
    #: the defect. That is the whole point: D-3601 rewrote domain_score on 5,698 rows, and until this pair exists a
    #: wrong component under a right composite was invisible to every instrument in the tree.
    #: The perturbation must PROVABLY differ from the derived value, whichever value that is (a hardcoded 0.0 would
    #: be a no-op on this fixture, whose derived domain_score is already 0.0 - a control that cannot fire).
    comp_stale = dict(_derived)
    comp_stale["domain_score"] = 0.0 if float(_derived["domain_score"]) != 0.0 else 1.0
    comp_absent = dict(_derived)
    del comp_absent["count_score"]
    comp_notnum = dict(_derived)
    comp_notnum["author_score"] = None
    component_controls = [
        ("a stored COMPONENT the ONE derivation does not produce is a COMPONENT MISMATCH while claim, composite "
         "and counts all re-derive (the only limb that can see it)",
         (json.dumps(comp_stale), "[]", json.dumps(["a", "b"]), "[]"), ISOR_COMPONENT_MISMATCH),
        ("the same row carrying the DERIVED components is a COMPONENT MATCH",
         (same_rating_correct, "[]", json.dumps(["a", "b"]), "[]"), ISOR_COMPONENT_MATCH),
        ("a component the object does not CARRY is a MISMATCH, not a zero (D-2957 absent is not zero)",
         (json.dumps(comp_absent), "[]", json.dumps(["a", "b"]), "[]"), ISOR_COMPONENT_MISMATCH),
        ("a component that is not a NUMBER is a MISMATCH, not an exemption",
         (json.dumps(comp_notnum), "[]", json.dumps(["a", "b"]), "[]"), ISOR_COMPONENT_MISMATCH),
        ("a row whose RATING already mismatches is NOT counted twice - the rating limb owns it",
         (stale_strong, editions, one_work, "[]"), ISOR_MISMATCH),
        ("no stored isor is ABSENT here too (absent is not zero)",
         (None, editions, one_work, "[]"), ISOR_ABSENT),
    ]
    for name, args, want in component_controls:
        got, detail = evaluate_isor_components(*args)
        if got != want:
            failed += 1
            print(f"FAIL check-serving-gate --selftest: {name} -> {got} ({detail}); expected {want}")
        else:
            print(f"  control ok: {got:23s} {name}")
    label_controls = [
        ("a strong-ISOR passed row derives corroborated", ("corroborated", good, '{"rating": "strong"}'), LABEL_MATCH),
        ("a strong-ISOR failed row derives cross-source-unverified",
         ("cross-source-unverified", bad_nli, '{"rating": "strong"}'), LABEL_MATCH),
        ("a weak-ISOR passed row derives source-supported", ("source-supported", good, '{"rating": "weak"}'), LABEL_MATCH),
        ("a weak-ISOR failed row derives speculative", ("speculative", bad_nli, '{"rating": "weak"}'), LABEL_MATCH),
        ("a HAND-SET label contradicts the record -> LABEL_MISMATCH (BUG-499 teeth)",
         ("corroborated", bad_nli, '{"rating": "weak"}'), LABEL_MISMATCH),
    ]
    for name, row, want in label_controls:
        got, detail = evaluate_label(row[0], row[1], row[2], lab_cfg)
        if got != want:
            failed += 1
            print(f"FAIL check-serving-gate --selftest: {name} -> {got} ({detail}); expected {want}")
        else:
            print(f"  control ok: {got:15s} {name}")
    #: BUG-1620 PAIRED CONTROLS. The fixture holds ONE PASS row and TWO QUARANTINE rows that both carry
    #: classification_status='FAILED' - i.e. exactly the population the retired filter made unreachable. The first
    #: control is therefore the bug itself: against the code as it stood this morning it returns 1 of 3 and FAILS.
    _rc = _retrieval_fixture()
    try:
        retrieve_controls = [
            ("the opt-in reaches the WHOLE store, including two QUARANTINE rows flagged classification=FAILED",
             {}, RETRIEVE_MATCH),
            ("an opt-in that stops at PASS is a RETRIEVE MISMATCH (the BUG-1620 shape)",
             {"opt_in_rows": 1}, RETRIEVE_MISMATCH),
            ("a DEFAULT path that returns quarantined rows is a RETRIEVE MISMATCH (quarantine is opt-in only)",
             {"default_rows": 3}, RETRIEVE_MISMATCH),
        ]
        for name, kwargs, want in retrieve_controls:
            got, detail, _o, _d = evaluate_retrieval_contract(_rc, **kwargs)
            if got != want:
                failed += 1
                print(f"FAIL check-serving-gate --selftest: {name} -> {got} ({detail}); expected {want}")
            else:
                print(f"  control ok: {got:19s} {name}")
    finally:
        _rc.close()
    total = (len(controls) + len(score_controls) + len(count_controls) + len(component_controls)
             + len(label_controls) + len(retrieve_controls))
    if failed:
        print(f"FAIL check-serving-gate --selftest: {failed} of {total} known-answer control(s) did not fire")
        return EXIT_DEFECT
    print(f"ok check-serving-gate --selftest: {total}/{total} known-answer control(s) fire")
    return EXIT_OK


def main() -> int:
    """Evaluate every stored row, report the label coupling, and exit 0/1/2 (see module docstring)."""
    ap = argparse.ArgumentParser(description="D274a serving-gate CI invariant + BUG-499 label rail.")
    ap.add_argument("--selftest", action="store_true", help="run the known-answer controls only")
    args = ap.parse_args()

    cfg = load_config()
    neg = negative_reasons(cfg)
    lab_cfg = load_ontology()
    if args.selftest:
        return selftest(cfg, neg, lab_cfg)

    rail = load_rail_config()
    rows, notes = read_rows(rail)
    tally: collections.Counter[str] = collections.Counter()
    label_tally: collections.Counter[str] = collections.Counter()
    xtab: collections.Counter[tuple[str, str]] = collections.Counter()
    samples: dict[str, list[str]] = collections.defaultdict(list)
    label_samples: list[str] = []
    isor_tally: collections.Counter[str] = collections.Counter()
    isor_samples: list[str] = []
    isor_score_tally: collections.Counter[str] = collections.Counter()
    isor_score_samples: list[str] = []
    isor_count_tally: collections.Counter[str] = collections.Counter()
    isor_count_samples: list[str] = []
    isor_component_tally: collections.Counter[str] = collections.Counter()
    isor_component_samples: list[str] = []
    for status, reason, vr, dup, label, isor, content_type, books, ids, domains in rows:
        verdict, detail = evaluate_row(status, reason, vr, dup, cfg, neg, content_type=content_type)
        tally[verdict] += 1
        xtab[(str(label or ""), str(status or ""))] += 1
        if verdict != MATCH and len(samples[verdict]) < 3:
            samples[verdict].append(f"{str(label or '')}={str(status or '')}: {detail}")
        lv, ld = evaluate_label(label, vr, isor, lab_cfg)
        label_tally[lv] += 1
        if lv == LABEL_MISMATCH and len(label_samples) < 3:
            label_samples.append(ld)
        iv, idd = evaluate_isor(isor, books, ids, domains)
        isor_tally[iv] += 1
        if iv == ISOR_MISMATCH and len(isor_samples) < 3:
            isor_samples.append(idd)
        sv, sdd = evaluate_isor_score(isor, books, ids, domains)
        isor_score_tally[sv] += 1
        if sv == ISOR_SCORE_MISMATCH and len(isor_score_samples) < 3:
            isor_score_samples.append(sdd)
        cv, cdd = evaluate_isor_count(isor, books, ids, domains)
        isor_count_tally[cv] += 1
        if cv == ISOR_COUNT_MISMATCH and len(isor_count_samples) < 3:
            isor_count_samples.append(cdd)
        mv, mdd = evaluate_isor_components(isor, books, ids, domains)
        isor_component_tally[mv] += 1
        if mv == ISOR_COMPONENT_MISMATCH and len(isor_component_samples) < 3:
            isor_component_samples.append(mdd)

    # BUG-1620 limb: the READ PATH, measured through the serving layer's own function (a promise about a query is
    # not checkable by comparing cells).
    _rconn = sqlite3.connect(f"file:{ROOT / str(rail['db'])}?mode=ro", uri=True)
    #: `search_keyword` returns dicts and therefore needs a Row factory; the caller owns its connection (the evaluator
    #: does not mutate one it was handed) - so it is set HERE, on the one connection this limb opens.
    _rconn.row_factory = sqlite3.Row
    try:
        retrieve_outcome, retrieve_detail, opt_in_n, default_n = evaluate_retrieval_contract(_rconn)
    finally:
        _rconn.close()
    bad = {
        "retrieval contract": (0 if retrieve_outcome == RETRIEVE_MATCH else 1) - int(rail["max_retrieval_mismatch"]),
        "status mismatch": tally[STATUS_MISMATCH] - int(rail["max_status_mismatch"]),
        "reason mismatch": tally[REASON_MISMATCH] - int(rail["max_reason_mismatch"]),
        "undecidable": tally[UNDECIDABLE] - int(rail["max_undecidable"]),
        "label mismatch": label_tally[LABEL_MISMATCH] - int(rail["max_label_mismatch"]),
        "isor mismatch": isor_tally[ISOR_MISMATCH] - int(rail["max_isor_mismatch"]),
        "isor score mismatch": isor_score_tally[ISOR_SCORE_MISMATCH] - int(rail["max_isor_score_mismatch"]),
        "isor count mismatch": isor_count_tally[ISOR_COUNT_MISMATCH] - int(rail["max_isor_count_mismatch"]),
        "isor component mismatch": (isor_component_tally[ISOR_COMPONENT_MISMATCH]
                                    - int(rail["max_isor_component_mismatch"])),
    }
    over = {k: v for k, v in bad.items() if v > 0}
    n = len(rows)

    forward: dict[str, set[str]] = collections.defaultdict(set)
    for (label, status), _c in xtab.items():
        forward[label].add(status)
    label_is_function = bool(forward) and all(len(v) == 1 for v in forward.values())
    relationship = str(rail["label_relationship"])

    if over:
        for cls, verdict in (("status mismatch", STATUS_MISMATCH), ("reason mismatch", REASON_MISMATCH),
                             ("undecidable", UNDECIDABLE)):
            if bad[cls] > 0:
                print(f"FAIL check-serving-gate: {tally[verdict]} row(s) {cls} over the declared baseline "
                      f"({rail['max_' + cls.replace(' ', '_')]}); the stored status was not written by the one "
                      f"writer D274a defines; samples {samples[verdict]}")
        if bad["label mismatch"] > 0:
            print(f"FAIL check-serving-gate: {label_tally[LABEL_MISMATCH]} row(s) label mismatch over the "
                  f"declared baseline ({rail['max_label_mismatch']}): the stored label does NOT re-derive from "
                  f"the same record, so either a second writer set it or the one rule moved and the rows did "
                  f"not (BUG-499); samples {label_samples}")
        if bad["isor mismatch"] > 0:
            print(f"FAIL check-serving-gate: {isor_tally[ISOR_MISMATCH]} row(s) hold an isor rating the ONE "
                  f"derivation no longer produces, over the declared shrink-only baseline "
                  f"({rail['max_isor_mismatch']}): the label limb cannot see this, because it consumes the "
                  f"stored rating as an input (BUG-1393); samples {isor_samples}")
        if bad["isor score mismatch"] > 0:
            print(f"FAIL check-serving-gate: {isor_score_tally[ISOR_SCORE_MISMATCH]} row(s) hold an isor SCORE the "
                  f"ONE derivation no longer produces, over the declared shrink-only baseline "
                  f"({rail['max_isor_score_mismatch']}): `isor.score` is a weighted sum over cells the row already "
                  f"carries, and `derive_conf_and_review` consumes it with a 0.4 weight, so a stale composite is a "
                  f"served confidence resting on a number nothing checked (BUG-1394); samples {isor_score_samples}")
        if bad["isor count mismatch"] > 0:
            print(f"FAIL check-serving-gate: {isor_count_tally[ISOR_COUNT_MISMATCH]} row(s) hold isor COUNTS that "
                  f"disagree with the very cells they summarise, over the declared shrink-only baseline "
                  f"({rail['max_isor_count_mismatch']}): the object states an evidence breadth its own inputs do not "
                  f"support (BUG-1617); samples {isor_count_samples}")
        if bad["isor component mismatch"] > 0:
            print(f"FAIL check-serving-gate: {isor_component_tally[ISOR_COMPONENT_MISMATCH]} row(s) hold an isor "
                  f"COMPONENT SCORE the ONE derivation no longer produces, over the declared shrink-only baseline "
                  f"({rail['max_isor_component_mismatch']}): author_score/domain_score/count_score are the three "
                  f"numbers the composite is a weighted sum OF, so a wrong component under a right composite is a "
                  f"served rating built on a number no instrument read (BUG-1619/D-3601); "
                  f"samples {isor_component_samples}")
        if bad["retrieval contract"] > 0:
            print(f"FAIL check-serving-gate: the D2330 retrieval contract is FALSE - {retrieve_detail} (BUG-1620)")
        return EXIT_DEFECT

    headline = (f"{n} row(s) re-derived from the verification record: {tally[MATCH]} MATCH, "
                f"{tally[STATUS_MISMATCH]} status mismatch, {tally[REASON_MISMATCH]} reason mismatch, "
                f"{tally[UNDECIDABLE]} undecidable ({'; '.join(notes)}); isor re-derived from the row's own "
                f"canonical inputs: {isor_tally[ISOR_MATCH]} MATCH, {isor_tally[ISOR_MISMATCH]} mismatch "
                f"(ceiling {rail['max_isor_mismatch']}), {isor_tally[ISOR_ABSENT]} absent (not zero, D-2957), "
                f"{isor_tally[ISOR_UNMEASURED]} without canonical source_ids (unmeasurable, not matched); isor "
                f"SCORE re-derived from the same inputs: {isor_score_tally[ISOR_SCORE_MATCH]} MATCH, "
                f"{isor_score_tally[ISOR_SCORE_MISMATCH]} mismatch (ceiling {rail['max_isor_score_mismatch']}, "
                f"BUG-1394 - the cell confidence_score consumes); isor COUNTS re-derived from the same inputs: "
                f"{isor_count_tally[ISOR_COUNT_MATCH]} MATCH, {isor_count_tally[ISOR_COUNT_MISMATCH]} mismatch "
                f"(ceiling {rail['max_isor_count_mismatch']}, BUG-1617); isor COMPONENT SCORES re-derived from "
                f"the same inputs: {isor_component_tally[ISOR_COMPONENT_MATCH]} MATCH, "
                f"{isor_component_tally[ISOR_COMPONENT_MISMATCH]} mismatch "
                f"(ceiling {rail['max_isor_component_mismatch']}, BUG-1619/D-3601 - the three numbers the "
                f"composite is a sum of); the D2330 READ PATH measured through the "
                f"serving layer itself: opt-in {opt_in_n} row(s) of {n}, default {default_n} (BUG-1620)")
    counted = {k: sorted(v) for k, v in forward.items()}

    if relationship == "independent" and label_is_function:
        print(f"FAIL check-serving-gate: rail.label_relationship=independent but the LABEL column still "
              f"determines status 1:1: {counted} - a label-derived gate is D274a's original defect "
              f"(BUG-499). {headline}")
        return EXIT_DEFECT
    if relationship == "co_derived" and not label_is_function:
        print(f"FAIL check-serving-gate: rail.label_relationship=co_derived declares that the label REFINES "
              f"status, but it does not (a label maps to several statuses): {counted} - the declared "
              f"ontology and the store disagree (BUG-499). {headline}")
        return EXIT_DEFECT
    if relationship == "unruled" and label_is_function:
        print(f"owner_owed check-serving-gate: the LABEL column epistemic_status is a FORWARD determinant of "
              f"status (every label maps to exactly one status: {counted}) - D274a forbade a LABEL column "
              f"from gating serving, and this is a MEASURED coupling, not a proven cause. The invariant "
              f"itself HOLDS. Declare rail.label_relationship in config/serving_gate.yaml (co_derived = both "
              f"derive from the SAME record and this rail must re-derive the label; derived_mirror = shape "
              f"only; independent = it must decouple, and then this is a DEFECT) [BUG-499]. {headline}")
        return EXIT_OWED
    markers = {
        "co_derived": (f" [DECLARED co_derived: all {label_tally[LABEL_MATCH]} stored label(s) re-derived from "
                       f"the SAME record, {label_tally[LABEL_MISMATCH]} mismatch - the 1:1 coupling is a "
                       f"theorem about one shared record, not a gate (BUG-499)]"),
        "derived_mirror": (" (DECLARED derived_mirror: the 1:1 is declared intended - shape only, so the "
                           "label's own provenance is NOT checked)") if label_is_function else "",
    }
    print(f"ok check-serving-gate: {headline}{markers.get(relationship, '')}")
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
