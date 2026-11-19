#!/usr/bin/env python3
"""rederive_isor_store.py — re-derive the store's OWN `isor` cell from the row's canonical inputs (BUG-1393).

WHY THIS EXISTS (MEASURED 2026-11-11). `pipeline.schema_accessor.isor_score` changed on 2026-09 under BUG-939
(D-3036): it counts CANONICAL `source_ids` instead of raw `source_books` filenames, because three editions of
one book are ONE work. The FUNCTION moved; the 7,649 stored cells did not. `scripts/check_serving_gate.py` now
re-derives every row and reports **540 rows** whose stored rating the one derivation no longer produces —
389 of them served (PASS) — and the label limb had stayed GREEN through all of it, because
`derive_epistemic_status` consumes the STORED rating: the record's own cell is the one input nobody re-checked.

WHAT THE STORE IS SERVING BECAUSE OF IT. Of the 257 rows advertising `corroborated` — the corpus's strongest
epistemic claim — **21 rest on several editions of a single work**. The clearest: "Digital Tools and Type
Design Evolution", whose stored isor reads `strong / 3 authors / 3 domains / 3 sources`, built from three Ellen
Lupton "Thinking with Type" files that canonicalise to ONE `source_id`. That is the exact defect BUG-939 fixed
in the function and BUG-774 forbids at the identity layer: a voice counted as a crowd.

WHAT THIS WRITES — two columns, and only where a cell already exists:
    isor              <- isor_score(row) from the row's OWN source_ids/source_books/domains (the ONE derivation)
    epistemic_status  <- derive_epistemic_status(factual.passed, derived rating) (the ONE rule)
IT NEVER WRITES: `status` (it derives from the FACTUAL check alone, which this script does not touch, so serving
eligibility cannot move here), `verification_results`, `source_ids`, `source_books`, or any row whose `isor` is
ABSENT — 1,049 rows carry no isor by disposition (`s5_not_applicable`, D-2942) and absent is not zero (D-2957).

WHY A PREDICATE IS CORRECT HERE, WHEN THE RELABEL WRITER FORBIDS ONE. `apply_relabel_store_write.py` scopes by
fb_id because its scope is an OWNER RULING, and a predicate there would sweep in rows no ruling reaches. This
script's scope is a MECHANICAL CONTRADICTION inside one row: the store's own cell against the store's own
inputs. There is no ruling to over-reach — every row it touches is one where the row contradicts itself.

FAIL-CLOSED (C16). Each guard is named:
    guard/strengthen   a re-derivation that would RAISE the rating is REFUSED and listed, never written. A repair
                       may correct an over-claim; it may not mint a stronger one on its own authority. Because the
                       rule set is monotone in the rating within one factual outcome (which this script does not
                       move), a non-increasing rating cannot produce a stronger LABEL either.
    guard/no-canonical a row with no canonical `source_ids` is UNMEASURABLE: the only derivation left is
                       fb_source_ids's FILENAME fallback, which IS the defect. Refused, counted, never guessed.
    guard/no-record    a row with no factual check cannot have a label derived; refused, counted.
    guard/absent       a row with no stored isor is not repaired (absent is not zero).
    guard/licence      `--apply` requires `--because <D-id>` and that id must exist in config/decisions.yaml.

DEFAULT IS A DRY RUN. `--apply` takes a timestamped DB backup, a PRAGMA integrity gate, ONE transaction, and
writes a per-row receipt (before -> after) so the act is auditable after the fact rather than described.

Usage:
    python3 scripts/rederive_isor_store.py --selftest
    python3 scripts/rederive_isor_store.py --plan                      # dry run: counts + the refused rows
    python3 scripts/rederive_isor_store.py --apply --because D-3435
"""
from __future__ import annotations

import argparse
import json
import shutil
import sqlite3
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import yaml  # noqa: E402

from pipeline.schema_accessor import ISOR_SCORE_TOLERANCE, isor_score  # noqa: E402
from pipeline.serving_gate import (  # noqa: E402
    derive_epistemic_status,
    factual_check,
    load_label_config,
)

GATE_CONFIG = ROOT / "config" / "serving_gate.yaml"
DECISIONS = ROOT / "config" / "decisions.yaml"
RECEIPT = ROOT / "governance" / "isor_rederivation_receipt.jsonl"
WRITER = "scripts/rederive_isor_store.py"
RANK = {"weak": 0, "medium": 1, "strong": 2}
EXIT_OK, EXIT_REFUSED, EXIT_UNREADABLE = 0, 1, 2


class Unreadable(RuntimeError):
    """A declaration this writer needs is absent or malformed."""


def rail() -> dict[str, Any]:
    """Return the declared rail block (db, table, columns) — the ONE home for every name this file uses.

    Returns:
        The `rail` mapping from config/serving_gate.yaml, with the keys this writer reads asserted present.
    """
    try:
        doc = yaml.safe_load(GATE_CONFIG.read_text(encoding="utf-8")) or {}
    except Exception as exc:  # noqa: BLE001 - re-raised with the path named
        raise Unreadable("gate config unreadable: " + str(GATE_CONFIG) + ": " + type(exc).__name__) from exc
    block = doc.get("rail")
    if not isinstance(block, dict):
        raise Unreadable("no rail block in " + str(GATE_CONFIG))
    for key in ("db", "table", "col_status", "col_verification", "col_label", "col_isor",
                "col_source_books", "col_source_ids", "col_domains"):
        if not block.get(key):
            raise Unreadable("rail declares no " + key)
    return block


def _list(raw: object) -> list[str]:
    """Parse a stored list column; an absent or unparseable cell reads as the empty list.

    Args:
        raw: the stored JSON string or list.

    Returns:
        The values as strings.
    """
    if isinstance(raw, list):
        return [str(v) for v in raw]
    if isinstance(raw, str) and raw.strip():
        try:
            parsed = json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            return []
        if isinstance(parsed, list):
            return [str(v) for v in parsed]
    return []


def _stored_isor(raw: object) -> dict[str, Any] | None:
    """Parse the stored `isor` cell, or None when nothing is stored.

    Args:
        raw: the column's value (JSON string or dict).

    Returns:
        The parsed mapping, or None.
    """
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str) and raw.strip():
        try:
            parsed = json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            return None
        return parsed if isinstance(parsed, dict) else None
    return None


def _composite_agrees(stored: dict[str, Any], derived: dict[str, Any]) -> bool:
    """Say whether the stored composite is the one the ONE derivation produces.

    The composite is returned as `round(composite, 3)`, so two numbers differing by less than half of the last
    printed digit are the SAME number; comparing floats with `==` would invent a defect out of binary
    representation, which would be this instrument's error and not the store's.

    Args:
        stored: the stored `isor` mapping.
        derived: the derivation's answer.

    Returns:
        True when both carry a number within tolerance of each other.
    """
    left, right = stored.get("score"), derived.get("score")
    if not isinstance(left, (int, float)) or not isinstance(right, (int, float)):
        return False
    return abs(float(left) - float(right)) <= ISOR_SCORE_TOLERANCE


#: The component counts that are PURE FUNCTIONS of the lists the row stores, with no parser in between:
#: n_sources == len(set(source_ids)) and n_domains == len(set(domains)). `n_authors` is deliberately EXCLUDED - it
#: runs through `_author_identity`, so a changed parser would make the witness fire on a row whose inputs never
#: moved. A witness that cannot tell "the inputs changed" from "the code changed" is not a witness.
WITNESS_KEYS: tuple[tuple[str, str], ...] = (("n_sources", "source_ids"), ("n_domains", "domains"))


def label_rank(label: str, lab_cfg: dict[str, Any]) -> int:
    """Where a label sits on the DECLARED strength ladder, as an index (0 = strongest).

    The ladder is never restated here: `config/serving_gate.yaml#epistemic_label.vocabulary` declares the values in
    strength order (corroborated, source-supported, cross-source-unverified, speculative), and an unknown or absent
    label ranks LAST so that any comparison against it refuses rather than promotes (C16).

    Args:
        label: the epistemic label.
        lab_cfg: the declared ontology.

    Returns:
        The index in the declared vocabulary, or its length when the label is not declared.
    """
    vocab = [str(v) for v in (lab_cfg.get("vocabulary") or [])]
    return vocab.index(label) if label in vocab else len(vocab)


def stale_witness(stored: dict[str, Any], row: dict[str, Any]) -> list[str]:
    """The stored object's OWN component counts that disagree with the lists it claims to summarise (BUG-1616).

    WHAT THIS IS FOR. The shrink-only rating ceiling holds rows whose re-derivation would RAISE the rating, because
    a repair may not mint a stronger claim (D-3435 clause 2). That refusal is right for a row whose inputs never
    moved - the write would assert a claim nothing verified. It is the WRONG refusal for a row whose stored object
    provably PREDATES its inputs, because the object's own arithmetic says so without any external authority.

    WHY A WITNESS AND NOT A LICENCE. It proves the SNAPSHOT is stale; it does not prove the inputs are right. The
    store carries no source-level domain truth to check them against (measured: `fbs` is the only content table), so
    the rule stays narrow - it lets a cell converge on its own definition in the direction the definition moved, and
    nothing more. Absent counts are not a witness: fail-closed (C16).

    Args:
        stored: the stored `isor` mapping.
        row: the store row, carrying the raw list columns.

    Returns:
        One "key stored!=live" string per disagreeing count; empty when every count agrees or is absent.
    """
    out: list[str] = []
    for count_key, list_key in WITNESS_KEYS:
        have = stored.get(count_key)
        if isinstance(have, bool) or not isinstance(have, int):
            continue
        want = len(set(_list(row.get(list_key))))
        if have != want:
            out.append(str(count_key) + " " + str(have) + "!=" + str(want))
    return out


def plan(rows: list[dict[str, Any]], lab_cfg: dict[str, Any]) -> dict[str, Any]:
    """Decide, per row, whether the stored isor cell still re-derives — and what the repair may write.

    PURE over its arguments, so the controls can drive it with invented rows (D-3036) and so the same plan is
    what `--plan` prints and `--apply` executes: a repair whose plan is computed twice can disagree with itself.

    Args:
        rows: one mapping per store row carrying the rail's declared columns.
        lab_cfg: the declared label ontology.

    Returns:
        {"apply": [...], "refused": [...], "absent": int, "match": int, "counts": {...}} where each entry in
        `apply` is {"fb_id", "from_isor", "to_isor", "from_label", "to_label"} and each entry in `refused`
        carries the guard that stopped it.
    """
    apply_rows: list[dict[str, Any]] = []
    refused: list[dict[str, Any]] = []
    absent = 0
    match = 0
    composite = 0
    proven_stale = 0
    for row in rows:
        fb_id = str(row.get("fb_id") or "")
        stored = _stored_isor(row.get("isor"))
        if not stored or not stored.get("rating"):
            absent += 1
            continue
        factual = factual_check(row.get("verification_results"))
        if factual is None:
            refused.append({"fb_id": fb_id, "guard": "no-record", "detail": "no factual check"})
            continue
        ids = _list(row.get("source_ids"))
        if not ids:
            refused.append({"fb_id": fb_id, "guard": "no-canonical",
                            "detail": "no canonical source_ids: the filename fallback IS the defect"})
            continue
        derived = isor_score({"source_books": _list(row.get("source_books")), "source_ids": ids,
                              "domains": _list(row.get("domains"))})
        witness = stale_witness(stored, row)
        if str(stored.get("rating")) == str(derived.get("rating")):
            #: BUG-1394 (the PRODUCER limb, 2026-11-11): a MATCHING RATING is not a matching CELL. `isor.score`
            #: is a weighted sum over cells the row already carries, and `derive_conf_and_review` consumes it with a
            #: 0.4 weight - so a stale composite is a served confidence resting on a number nothing checked.
            #: MEASURED: 424 rows hold a rating the ONE derivation produces AND a composite it does not.
            #: NO STRENGTHEN GUARD HERE, and the asymmetry is deliberate (D-3437): the guard exists because a
            #: RATING is a claim about the world and arithmetic may not mint a stronger one. A composite asserts
            #: nothing - it must EQUAL its definition, so it is rewritten whichever way it moves.
            #: BUG-1617 (2026-11-19): "matches" means the WHOLE cell, not just the composite. A stored object whose
            #: own n_sources/n_domains disagree with the lists it summarises is not a match - it is a record that
            #: asserts something false about its own evidence, and the two rails were green over 47 of them because
            #: this test compared one field.
            if _composite_agrees(stored, derived) and not witness:
                match += 1
                continue
            composite += 1
            passed = bool(factual.get("passed"))
            to_label = derive_epistemic_status(passed, str(derived.get("rating")), lab_cfg)
            apply_rows.append({"fb_id": fb_id, "from_isor": stored, "to_isor": derived,
                               "from_label": str(row.get("epistemic_status") or ""), "to_label": to_label,
                               "served": str(row.get("status") or "") == "PASS",
                               "limb": "composite", "witness": witness})
            continue
        if RANK.get(str(derived.get("rating")), 0) > RANK.get(str(stored.get("rating")), 0):
            #: BUG-1616 clause 8(b), owner-approved: the refusal is KEPT for a row whose inputs never moved, and
            #: LIFTED for a row carrying a stale-snapshot witness. Two different facts, two named guards.
            if not witness:
                refused.append({"fb_id": fb_id, "guard": "strengthen",
                                "detail": "re-derivation RAISES the rating " + str(stored.get("rating")) + " -> "
                                          + str(derived.get("rating")) + "; a repair may not mint a stronger "
                                          "claim and the stored snapshot is NOT proven stale"})
                continue
            proven_stale += 1
            passed = bool(factual.get("passed"))
            to_label = derive_epistemic_status(passed, str(derived.get("rating")), lab_cfg)
            from_label = str(row.get("epistemic_status") or "")
            #: THE CLAIM MAY NOT STRENGTHEN EVEN WHEN THE CELL IS PROVEN STALE (2026-11-19, this act's own audit).
            #: The witness proves the snapshot predates its inputs; it does not prove the inputs are right. So the
            #: write is held one rung short of what measured rows actually required: 3 of the 8 would have been
            #: PROMOTED to `corroborated`, the corpus's strongest claim, on a `domains` cell no instrument has
            #: verified - which is exactly the risk both independent reviewers named when they chose this option.
            if label_rank(to_label, lab_cfg) < label_rank(from_label, lab_cfg):
                proven_stale -= 1
                refused.append({"fb_id": fb_id, "guard": "strengthen-label",
                                "witness": witness,
                                "detail": "the cell is proven stale (" + ", ".join(witness) + ") but the write "
                                          "would PROMOTE the claim " + from_label + " -> " + to_label
                                          + "; a stale snapshot licenses convergence, never a stronger claim"})
                continue
            apply_rows.append({"fb_id": fb_id, "from_isor": stored, "to_isor": derived,
                               "from_label": str(row.get("epistemic_status") or ""), "to_label": to_label,
                               "served": str(row.get("status") or "") == "PASS",
                               "limb": "strengthen-proven-stale", "witness": witness})
            continue
        passed = bool(factual.get("passed"))
        to_label = derive_epistemic_status(passed, str(derived.get("rating")), lab_cfg)
        apply_rows.append({"fb_id": fb_id, "from_isor": stored, "to_isor": derived,
                           "from_label": str(row.get("epistemic_status") or ""), "to_label": to_label,
                           "served": str(row.get("status") or "") == "PASS"})
    counts = {
        "rows": len(rows),
        "match": match,
        "absent": absent,
        "rewrite": len(apply_rows),
        "refused": len(refused),
        "label_moves": sum(1 for r in apply_rows if r["from_label"] != r["to_label"]),
        "served_rewrite": sum(1 for r in apply_rows if r["served"]),
        "served_label_moves": sum(1 for r in apply_rows if r["served"] and r["from_label"] != r["to_label"]),
        "composite_rewrite": sum(1 for r in apply_rows if r.get("limb") == "composite"),
        "strengthen_proven_stale": proven_stale,
    }
    return {"apply": apply_rows, "refused": refused, "counts": counts}


def read_store(block: dict[str, Any]) -> list[dict[str, Any]]:
    """Read the columns the planner needs, READ-ONLY, from the declared store.

    Args:
        block: the declared rail block.

    Returns:
        One mapping per row.
    """
    db = ROOT / str(block["db"])
    if not db.exists():
        raise Unreadable("declared db absent: " + str(db))
    cols = ["fb_id", str(block["col_status"]), str(block["col_verification"]), str(block["col_label"]),
            str(block["col_isor"]), str(block["col_source_books"]), str(block["col_source_ids"]),
            str(block["col_domains"])]
    conn = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        present = {r[1] for r in conn.execute("PRAGMA table_info(" + str(block["table"]) + ")")}
        missing = [c for c in cols if c not in present]
        if missing:
            raise Unreadable("declared column(s) absent from " + str(block["table"]) + ": " + str(missing))
        rows = [{"fb_id": r[0], "status": r[1], "verification_results": r[2], "epistemic_status": r[3],
                 "isor": r[4], "source_books": r[5], "source_ids": r[6], "domains": r[7]}
                for r in conn.execute("SELECT " + ", ".join(cols) + " FROM " + str(block["table"]))]
    finally:
        conn.close()
    return rows


def licence_ok(decision: str) -> tuple[bool, str]:
    """Check that the named decision exists in the registry (a repair names its authority or it is a favour).

    Args:
        decision: the D-id passed on the command line.

    Returns:
        (True, "") when it resolves, else (False, why).
    """
    if not decision:
        return False, "no --because given: an in-place store repair names the decision that licenses it"
    try:
        doc = yaml.safe_load(DECISIONS.read_text(encoding="utf-8")) or {}
    except Exception as exc:  # noqa: BLE001 - refused with the path named
        return False, "registry unreadable: " + type(exc).__name__
    ids = {str(r.get("id")) for r in (doc.get("decisions") or []) if isinstance(r, dict)}
    if decision not in ids:
        return False, decision + " is not a record in config/decisions.yaml"
    return True, ""


def apply_plan(result: dict[str, Any], block: dict[str, Any], decision: str) -> int:
    """Back up, integrity-check, rewrite in ONE transaction, and receipt every row.

    Args:
        result: the plan from `plan`.
        block: the declared rail block.
        decision: the licensing decision id, already resolved.

    Returns:
        The process exit code.
    """
    rows = result["apply"]
    if not rows:
        print("nothing to rewrite: every stored isor cell re-derives (the debt is already zero)")
        return EXIT_OK
    db = ROOT / str(block["db"])
    stamp = time.strftime("%Y%m%dT%H%M%S")
    backup = db.with_suffix(db.suffix + ".bak-" + stamp)
    try:
        shutil.copy2(db, backup)
    except Exception as exc:  # noqa: BLE001 - refused with the path named
        raise Unreadable("backup refused: " + str(backup) + ": " + type(exc).__name__) from exc
    conn = sqlite3.connect(db)
    try:
        integrity = conn.execute("PRAGMA integrity_check").fetchone()[0]
        if str(integrity).lower() != "ok":
            raise Unreadable("PRAGMA integrity_check said " + str(integrity) + " BEFORE the write")
        written: list[dict[str, Any]] = []
        with conn:  # ONE transaction: a partial repair is a corpus that disagrees with itself
            for row in rows:
                conn.execute(
                    "UPDATE " + str(block["table"]) + " SET " + str(block["col_isor"]) + " = ?, "
                    + str(block["col_label"]) + " = ? WHERE fb_id = ?",
                    (json.dumps(row["to_isor"], sort_keys=True, ensure_ascii=False), row["to_label"],
                     row["fb_id"]))
                written.append({"fb_id": row["fb_id"], "from_rating": row["from_isor"].get("rating"),
                                "to_rating": row["to_isor"].get("rating"),
                                "from_label": row["from_label"], "to_label": row["to_label"]})
            # RE-READ WHAT WAS WRITTEN, BEFORE THE COMMIT (R5 review of 2026-11-11: "the script writes to the
            # store but does not verify that the written values match the derived values" — a receipt that is a
            # claim rather than a measurement, D-2660). A mismatch here RAISES inside the transaction, so the
            # write rolls back instead of landing half-done.
            mismatches = 0
            for row in rows:
                stored = conn.execute(
                    "SELECT " + str(block["col_isor"]) + ", " + str(block["col_label"]) + " FROM "
                    + str(block["table"]) + " WHERE fb_id = ?", (row["fb_id"],)).fetchone()
                if stored is None or str(stored[1]) != row["to_label"]:
                    mismatches += 1
                    continue
                if str((_stored_isor(stored[0]) or {}).get("rating")) != str(row["to_isor"].get("rating")):
                    mismatches += 1
            if mismatches:
                raise Unreadable("post-write verification found " + str(mismatches) + " row(s) that do not "
                                 "carry the derived value - rolling back rather than landing a partial repair")
        written_verified = len(written)
        integrity = conn.execute("PRAGMA integrity_check").fetchone()[0]
        if str(integrity).lower() != "ok":
            raise Unreadable("PRAGMA integrity_check said " + str(integrity) + " AFTER the write")
    finally:
        conn.close()
    receipt = {"schema_version": "1", "writer": WRITER, "because": decision,
               "taken_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
               "db": str(block["db"]), "backup": backup.name, "verified_rows": written_verified,
               "counts": result["counts"], "rows": written}
    RECEIPT.parent.mkdir(parents=True, exist_ok=True)
    with RECEIPT.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(receipt, sort_keys=True, ensure_ascii=False) + "\n")
    print("rewrote " + str(len(written)) + " row(s); receipt -> " + str(RECEIPT.relative_to(ROOT))
          + "; backup -> " + backup.name)
    return EXIT_OK


def _row(fb_id: str, rating: str, n: int, books: list[str], ids: list[str], passed: bool,
         label: str, domains: list[str] | None = None, score: object = "derived") -> dict[str, Any]:
    """Build one invented store row for the controls.

    Args:
        fb_id: the row id.
        rating: the STORED isor rating.
        n: the stored n_sources.
        books: the raw provenance filenames.
        ids: the canonical source ids.
        passed: whether the factual check passed.
        label: the stored epistemic label.
        domains: the stored domains; the isor derivation reads them, so a control that wants a STRONGER
            re-derivation must supply them (MEASURED while writing this file: with no domains and no parseable
            author, isor_score correctly returns `weak` however many source_ids a row carries).
        score: the STORED composite. The default stamps the derivation's own answer, so a control row is an
            HONEST cell unless it says otherwise; pass a float to make it stale, or None for a legacy cell that
            carries no composite at all (BUG-1394: a missing composite is not a matching one).

    Returns:
        A row shaped like `read_store`'s output.
    """
    derived = isor_score({"source_books": list(books), "source_ids": list(ids), "domains": list(domains or [])})
    stored = {"rating": rating, "n_sources": n}
    if score == "derived":
        stored["score"] = derived["score"]
    elif score is not None:
        stored["score"] = score
    return {"fb_id": fb_id, "status": "PASS", "epistemic_status": label,
            "verification_results": json.dumps([{"check_name": "factual", "passed": passed, "score": 0.9}]),
            "isor": json.dumps(stored),
            "source_books": json.dumps(books), "source_ids": json.dumps(ids),
            "domains": json.dumps(domains or [])}


def selftest() -> int:
    """Prove each guard fires and an honest repair stays narrow. Uses invented rows only; reads no store.

    Returns:
        0 when every control behaved, 1 otherwise.
    """
    lab = load_label_config()
    checks = 0
    failed = 0

    def check(name: str, cond: bool, detail: Any = "") -> None:
        """Record one control's outcome."""
        nonlocal checks, failed
        checks += 1
        if not cond:
            failed += 1
            print("  FAIL  " + name + " -> " + str(detail))
        else:
            print("  ok    " + name)

    editions = ["Thinking with Type (2nd ed) (Lupton).md", "Thinking with Type (3rd ed) (Lupton).md"]
    over = _row("a", "strong", 3, editions, ["one-work"], True, "corroborated")
    result = plan([over], lab)
    check("an over-claimed strong cell built from editions is REWRITTEN", result["counts"]["rewrite"] == 1,
          result["counts"])
    check("its label is re-derived DOWNHILL to source-supported",
          result["apply"][0]["to_label"] == "source-supported", result["apply"][0])
    check("the write is counted as a SERVED label move", result["counts"]["served_label_moves"] == 1,
          result["counts"])

    under = _row("b", "weak", 2, ["x.md"], ["w1", "w2"], True, "source-supported", domains=["d1", "d2"])
    result = plan([under], lab)
    check("guard/strengthen REFUSES a re-derivation that would RAISE the rating when the stored counts AGREE "
          "with the lists they summarise (the row is not stale, so nothing licenses the write)",
          result["counts"]["rewrite"] == 0 and result["refused"][0]["guard"] == "strengthen", result["refused"])

    #: BUG-1616 clause 8(b) / the owner-approved rule: the SAME raising shape, the opposite outcome, because the
    #: stored object's own n_sources (1) disagrees with the list it summarises (2 ids). Paired with the control
    #: above so the pair proves the guard is not switched off - it is SPLIT.
    stale_raise = _row("b2", "weak", 1, ["x.md"], ["w1", "w2"], True, "source-supported", domains=["d1", "d2"])
    result = plan([stale_raise], lab)
    check("a RAISE with a stale-snapshot witness IS written, under its own limb",
          result["counts"]["rewrite"] == 1 and result["counts"]["strengthen_proven_stale"] == 1
          and result["refused"] == [], result["counts"])
    check("the write RECORDS the witness, so the act is auditable after the fact",
          result["apply"][0].get("witness") == ["n_sources 1!=2"], result["apply"][0].get("witness"))

    #: THE CLAIM CEILING THAT SURVIVES THE WITNESS: the same raising shape, a verified stale snapshot, and the
    #: derived label would PROMOTE source-supported -> corroborated. Refused - a stale snapshot licenses the CELL
    #: to converge, never the CLAIM to strengthen (the risk both independent reviewers named).
    # The author identity is resolved from the parenthesised form, so the control names two authors the same
    # way the store's own filenames do - a control that cannot raise would test nothing.
    promote = _row("b4", "medium", 1, ["Book A (Alice).md", "Book B (Bob).md"], ["w1", "w2", "w3"], True,
                   "source-supported", domains=["d1", "d2", "d3"])
    result = plan([promote], lab)
    check("guard/strengthen-label REFUSES a proven-stale write that would PROMOTE the claim",
          result["counts"]["rewrite"] == 0 and result["refused"][0]["guard"] == "strengthen-label",
          result["refused"])

    #: BUG-1617: a matching rating with a matching composite is still NOT a match when the cell's own counts
    #: disagree with its inputs. Both rails were green over 47 such rows because this test compared one field.
    count_only = _row("b3", "weak", 1, ["x.md"], ["w1", "w2"], True, "source-supported")
    result = plan([count_only], lab)
    check("a matching rating + matching composite with a DISAGREEING count is rewritten (BUG-1617)",
          result["counts"]["rewrite"] == 1, result["counts"])

    absent = _row("c", "weak", 1, ["x.md"], ["w1"], True, "source-supported")
    absent["isor"] = None
    result = plan([absent], lab)
    check("guard/absent leaves a row with NO stored isor alone and counts it",
          result["counts"]["rewrite"] == 0 and result["counts"]["absent"] == 1, result["counts"])

    nocanon = _row("d", "strong", 2, ["x.md", "y.md"], [], True, "corroborated")
    result = plan([nocanon], lab)
    check("guard/no-canonical refuses a row whose only derivation would be the filename fallback",
          result["refused"] and result["refused"][0]["guard"] == "no-canonical", result["refused"])

    norecord = _row("e", "medium", 2, ["x.md"], ["w1"], True, "source-supported")
    norecord["verification_results"] = json.dumps([{"check_name": "mechanism", "passed": True}])
    result = plan([norecord], lab)
    check("guard/no-record refuses a row carrying no factual check",
          result["refused"] and result["refused"][0]["guard"] == "no-record", result["refused"])

    clean = _row("f", "weak", 1, ["x.md"], ["w1"], True, "source-supported")
    result = plan([clean], lab)
    check("an honest cell is a MATCH and is never rewritten",
          result["counts"]["match"] == 1 and result["counts"]["rewrite"] == 0, result["counts"])

    #: BUG-1394 (the PRODUCER limb): the rating can agree while the composite does not, and that is the case the
    #: rating limb is blind to by construction. The control asserts BOTH halves: the row is rewritten, and it is
    #: NOT refused by the strengthen guard - a composite is scorekeeping and has no direction (D-3437).
    stale_composite = _row("g", "weak", 1, ["x.md"], ["w1"], True, "source-supported", score=0.999)
    result = plan([stale_composite], lab)
    check("a MATCHING rating with a STALE composite is rewritten by the producer limb, and is not refused as a "
          "strengthen (a composite has no direction)",
          result["counts"]["composite_rewrite"] == 1 and result["counts"]["refused"] == 0, result["counts"])

    legacy_no_composite = _row("h", "weak", 1, ["x.md"], ["w1"], True, "source-supported", score=None)
    result = plan([legacy_no_composite], lab)
    check("a cell carrying NO composite is rewritten too - absent is not a match (D-2957)",
          result["counts"]["composite_rewrite"] == 1 and result["counts"]["refused"] == 0, result["counts"])

    # The positive control reads its id from the registry itself: a hardcoded one would turn this control into a
    # second home for a decision number, and the next rename would silently test nothing.
    declared = str(yaml.safe_load(DECISIONS.read_text(encoding="utf-8"))["decisions"][0]["id"])
    ok, why = licence_ok(declared)
    check("guard/licence accepts a decision the registry carries (" + declared + ")", ok, why)
    ok, why = licence_ok("D-9999")
    check("guard/licence refuses a decision the registry does not carry", not ok, why)
    ok, why = licence_ok("")
    check("guard/licence refuses an unnamed authority", not ok, why)

    print("selftest: " + str(checks - failed) + "/" + str(checks) + " control(s) PASS")
    return EXIT_OK if failed == 0 else EXIT_REFUSED


def main(argv: list[str] | None = None) -> int:
    """Parse the door and run it: plan by default, write only with --apply + a licensing decision.

    Args:
        argv: arguments after the program name.

    Returns:
        The process exit code.
    """
    ap = argparse.ArgumentParser(description="re-derive the store's isor cells (BUG-1393)")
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
        result = plan(rows, load_label_config())
    except Unreadable as exc:
        print("CANNOT MEASURE (C16): " + str(exc) + " - so nothing is planned and nothing is written")
        return EXIT_UNREADABLE
    counts = result["counts"]
    print("isor re-derivation plan over " + str(counts["rows"]) + " row(s): " + str(counts["match"]) + " MATCH, "
          + str(counts["rewrite"]) + " to rewrite (" + str(counts["served_rewrite"]) + " served, "
          + str(counts["label_moves"]) + " label move(s), " + str(counts["served_label_moves"]) + " served label "
          "move(s); of those rewrites " + str(counts["composite_rewrite"]) + " are the COMPOSITE limb - a matching "
          "rating with a stale score, which no other rail could see, BUG-1394), "
          + str(counts["absent"]) + " absent, " + str(counts["refused"]) + " refused")
    for row in result["refused"][:10]:
        print("  refused " + row["guard"] + ": " + row["fb_id"][:12] + " " + row["detail"])
    for row in [r for r in result["apply"] if r["from_label"] != r["to_label"]][:10]:
        print("  label " + row["fb_id"][:12] + ": " + row["from_label"] + " -> " + row["to_label"]
              + (" [SERVED]" if row["served"] else ""))
    if not args.apply:
        print("DRY RUN (nothing written). To write: --apply --because <D-id>")
        return EXIT_OK
    ok, why = licence_ok(args.because)
    if not ok:
        print("REFUSED: " + why)
        return EXIT_REFUSED
    return apply_plan(result, block, args.because)


if __name__ == "__main__":
    sys.exit(main())
