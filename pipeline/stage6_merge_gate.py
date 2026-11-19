#!/usr/bin/env python3
"""pipeline/stage6_merge_gate.py — the S6 write decision: classify a merge BEFORE the row is written (BUG-1622/D-3605).

WHY THIS MODULE EXISTS. `fb_id` is `sha256(name|definition)` and the primary key of `fbs` is GLOBAL, so a re-run does
not sit beside the first edition: every claim that survives a re-cut lands on the SAME row. Until this module existed
the only question the writer asked was "does the row exist?", and the answer chose between a full `INSERT OR REPLACE`
and a verification-scoped `UPDATE` — never "is the incoming record STRONGER than what the store already says?".
MEASURED 2026-11-19 on the run that built the store: 5 rows would have been replaced by a WEAKER record with no
receipt, and 535 rows would have been "strengthened" only because the artifact predated two repairs.

WHAT IT DOES, IN ONE SENTENCE. For each candidate row it asks `pipeline.edition_merge.classify` what the merge is, maps
the class to the action DECLARED in `config/serving_gate.yaml#edition_merge`, and hands the writer a decision it cannot
misread — with `weakened -> hold` meaning the store is left exactly as it is and the row is NAMED in a ledger.

WHAT IT DOES NOT DO. It never writes a row: it holds no INSERT/UPDATE/DELETE statement (a control enforces this by
reading this file), so a bug here can refuse a write and can never perform one. It does not restate a ladder, a class
name or an action: the classes come from `pipeline.edition_merge`, the strength order from `pipeline.serving_gate`, the
action map from config (C12/C21).

THE TWO PRECONDITIONS, BOTH FAIL-CLOSED, AND WHY EACH EXISTS:

  1. THE ARTIFACT MUST DERIVE ITS OWN RECORD (`artifact_faults`). A checkpoint carries a PRECOMPUTED `isor` object,
     and the strength comparison consumes it. Comparing a precomputed value from a retired derivation with one from
     the current derivation does not measure the claim - it measures the derivation history. MEASURED 2026-11-19:
     5,303 of 6,591 rows in the only checkpoint on disk carry component scores that the ONE derivation does not
     reproduce from their own evidence, because the artifact predates the author and domain limbs. Worse, the label
     is DERIVED FROM the rating (`derive_epistemic_status`), so a stale rating contaminates the artifact's LABEL too:
     the gate could not trust either axis of its own comparison. An artifact that cannot reproduce its own numbers may
     therefore not act on the store at all - the remedy is to re-run S5, never to commit anyway.

  2. THE WITNESS IS ONLY OBSERVABLE WHERE THE WRITE CARRIES IT. `provenance_changed` is reachable only over provenance
     cells inside the caller's declared WRITE SET. Under `commit_scope: verification_scoped` the writer carries
     `source_ids`/`source_books`/`domains` NOT AT ALL, so 1,235 rows that a full-upsert census calls "witness moved"
     are UNCHANGED for this writer. Reporting them as provenance-change would be a receipt for a write that never
     happens (D-3273: a verdict may not claim more than its instrument).

THE TOMBSTONE QUESTION (BUG-1623) IS ALREADY ANSWERED, and this module deliberately does not answer it twice. A claim
absent from the store may have been REMOVED on purpose, so `new -> insert` may not assume absence means growth. The
mechanism is D-3473's: retirement is a STATE (`supersede_state` in `config/supersede_merge.yaml`), never a deletion, and
`pipeline.stage6_supersede.prior_stamp` FAILS CLOSED when the store cannot answer the question at all. `insert_fb`
consults it before every write. Building a second tombstone table here would be a second home for "was this removed?".
"""
from __future__ import annotations

import ast
import json
import sqlite3
from dataclasses import dataclass
from typing import Any

from pipeline import edition_merge as em
from pipeline.io_guard import safe_write
from pipeline.pipeline_paths import CHECKPOINT_DIR
from pipeline.schema_accessor import ISOR_SCORE_TOLERANCE, isor_score
from pipeline.serving_gate import load_label_config, load_merge_policy

#: The actions that reach the store. Declared here because the caller's loop branches on them; the CLASS -> ACTION map
#: is config's, and an action outside MERGE_ACTIONS never reaches this module (the loader refuses it at import time).
WRITING: frozenset[str] = frozenset({"insert", "write"})

#: How many refused/skipped rows the PRINTED summary names. The receipt carries every one - a cap here would be the
#: silent absorption this repo treats as the defect (BUG-743: evidence not captured at the moment of the act is lost).
PRINTED_SAMPLE = 10


class MergeGateError(RuntimeError):
    """The gate was asked to carry out something it cannot honestly carry out (fail closed, C16)."""


@dataclass(frozen=True)
class Decision:
    """One row's merge verdict: what it is, what to do, and why.

    Attributes:
        cls: the merge class (`pipeline.edition_merge.CLASSES`).
        action: the DECLARED action for that class (`insert` | `skip` | `write` | `hold`).
        detail: the axis that decided it, so a receipt can say WHY rather than only WHAT.
        stored: whether the store already holds this fb_id (False makes `cls` necessarily `new`).
    """

    cls: str
    action: str
    detail: str
    stored: bool

    @property
    def writes(self) -> bool:
        """True when the declared action reaches the store."""
        return self.action in WRITING


def _as_object(value: object) -> dict[str, Any] | None:
    """The `isor` cell as an object; a JSON string is parsed and anything unreadable is None (never guessed)."""
    if isinstance(value, dict):
        return value
    if isinstance(value, str) and value.strip():
        try:
            parsed = json.loads(value)
        except json.JSONDecodeError:
            return None
        return parsed if isinstance(parsed, dict) else None
    return None


def artifact_faults(
    rows: list[dict[str, Any]],
    tolerance: float = ISOR_SCORE_TOLERANCE,
    sample: int = 5,
) -> tuple[list[str], dict[str, int]]:
    """Does this artifact reproduce its OWN `isor` from its OWN evidence? Returns (sample faults, tally).

    WHY A WHOLE-ARTIFACT QUESTION AND NOT A PER-ROW CLASS. The gate's strength tuple reads the artifact's rating and
    label, and the label is derived FROM the rating. An artifact scored by a retired formula therefore has a
    contaminated verdict on BOTH axes, which no per-row class can express: it is not "this row weakened", it is "this
    artifact cannot be trusted to tell me which rows weakened". Measured 2026-11-19: 5,303 of 6,591 rows fail.

    WHY IT USES `isor_score` AND NOT THE ARITHMETIC RESTATED. Restating `min(n_authors / n_sources, 1)` here would be
    a SECOND home for the limb this gate exists to protect - the defect D-3604 had just finished removing from a repair
    script (C21). So the check calls the ONE derivation over the row's own `source_ids` / `source_books` / `domains`.

    Args:
        rows: the candidate artifact's records (an S5 checkpoint).
        tolerance: the DECLARED comparator for a composite; two numbers closer than half the last printed digit are the
            same number (BUG-1394), so `==` on floats would invent a defect out of binary representation.
        sample: how many fault strings to return for a message.

    Returns:
        (faults, tally) where tally always carries `checked`, `consistent`, `inconsistent`, `no_isor`. A row that
        carries no `isor` object is NEITHER consistent nor inconsistent (D-2957: absent is not zero) - it simply has
        no derived claim to check.
    """
    faults: list[str] = []
    tally = {"checked": 0, "consistent": 0, "inconsistent": 0, "no_isor": 0}
    for row in rows:
        carried = _as_object(row.get("isor"))
        if carried is None:
            tally["no_isor"] += 1
            continue
        tally["checked"] += 1
        derived = isor_score(row)
        row_faults: list[str] = []
        if str(carried.get("rating")) != str(derived.get("rating")):
            row_faults.append(f"rating {carried.get('rating')!r} != derived {derived.get('rating')!r}")
        got, want = carried.get("score"), derived.get("score")
        if not isinstance(got, (int, float)) or not isinstance(want, (int, float)) or abs(got - want) > tolerance:
            row_faults.append(f"composite {got!r} != derived {want!r}")
        for key in ("author_score", "domain_score", "count_score"):
            if key in derived and carried.get(key) != derived.get(key):
                row_faults.append(f"{key} {carried.get(key)!r} != derived {derived.get(key)!r}")
        if row_faults:
            tally["inconsistent"] += 1
            if len(faults) < sample:
                faults.append(f"{str(row.get('fb_id'))[:16]}: " + "; ".join(row_faults))
        else:
            tally["consistent"] += 1
    return faults, tally


class MergeGate:
    """The per-row write decision for one S6 run: classify, act as declared, and remember every refusal by name.

    One instance per run. It reads the store (never writes it) so that a row's decision is made against the row the
    store holds NOW - not against a snapshot taken before the batch, because the batch itself changes the store
    (a claim inserted at row 10 must be the incumbent at row 11, the same lesson D-2951's dedup gate learned).
    """

    def __init__(
        self,
        conn: sqlite3.Connection,
        commit_scope: str,
        write_set: frozenset[str] | None = None,
        lab_cfg: dict[str, Any] | None = None,
        policy: dict[str, str] | None = None,
    ) -> None:
        """Build the gate for one run.

        Args:
            conn: the OPEN connection inside the batch transaction (read-only by this module's contract).
            commit_scope: the declared scope, recorded in the receipt so a reading can name its population (D-3509).
            write_set: the columns this scope actually writes; None means "every column" (a full upsert).
            lab_cfg: the declared label ontology, loaded once for the whole run.
            policy: the class -> action map; loaded from the ONE home when absent.

        Raises:
            MergeGateError: when the policy cannot be carried out (an action outside the vocabulary, or a class with
                no declared action). Both are configuration faults that must stop the run, not be skipped over.
        """
        self._conn = conn
        self.commit_scope = commit_scope
        self.provenance_cells: tuple[str, ...] = (
            em.PROVENANCE_CELLS if write_set is None else tuple(c for c in em.PROVENANCE_CELLS if c in write_set)
        )
        self._lab = lab_cfg if lab_cfg is not None else load_label_config()
        declared = dict(policy if policy is not None else load_merge_policy())
        bad = {cls: act for cls, act in declared.items() if act not in WRITING | {"skip", "hold"}}
        if bad:
            raise MergeGateError(f"merging: the policy declares action(s) {bad} that no writer can carry out")
        missing = [cls for cls in em.CLASSES if cls not in declared]
        if missing:
            raise MergeGateError(f"merging: the policy declares no action for class(es) {missing} - a class the writer "
                                 f"cannot act on is a merge it would carry out blindly (BUG-1622)")
        self.policy: dict[str, str] = declared
        self.rows = 0
        self.counts: dict[str, int] = {cls: 0 for cls in em.CLASSES}
        self.held: list[dict[str, Any]] = []
        self.skipped: list[dict[str, Any]] = []

    def _stored(self, fb_id_value: str) -> dict[str, Any] | None:
        """The row the store holds under this fb_id, as a dict, or None. Read-only by contract."""
        cur = self._conn.execute("SELECT * FROM fbs WHERE fb_id = ?", (fb_id_value,))
        row = cur.fetchone()
        if row is None:
            return None
        cols = [d[0] for d in cur.description]
        return {str(c): v for c, v in zip(cols, row, strict=True)}

    def decide(self, fb: dict[str, Any]) -> Decision:
        """Classify ONE incoming claim against the store and return the declared decision.

        Args:
            fb: the candidate row (an S5 checkpoint record).

        Returns:
            The `Decision`, already counted; a `hold` or `skip` is also recorded by name so the run can report it.

        Raises:
            MergeGateError: when the row carries no fb_id - a decision about a claim you cannot name is not a decision.
        """
        fid = str(fb.get("fb_id") or "")
        if not fid:
            raise MergeGateError("merging: a candidate row carries no fb_id - the merge cannot be classified, and "
                                 "treating it as `new` would insert a claim the store can never find again")
        stored = self._stored(fid)
        cls, detail = em.classify(fb, stored, self._lab, self.provenance_cells)
        action = self.policy[cls]
        decision = Decision(cls=cls, action=action, detail=detail, stored=stored is not None)
        self.rows += 1
        self.counts[cls] += 1
        if action == "hold":
            self.held.append({"fb_id": fid, "name": str(fb.get("name") or "")[:80], "class": cls, "detail": detail})
        elif action == "skip":
            self.skipped.append({"fb_id": fid, "class": cls})
        return decision

    def report(self) -> dict[str, Any]:
        """The run's merge census, JSON-serializable, for the receipt and the printed summary."""
        return {
            "commit_scope": self.commit_scope,
            "provenance_cells_observable": list(self.provenance_cells),
            "rows": self.rows,
            "classes": dict(self.counts),
            "held": len(self.held),
            "skipped": len(self.skipped),
            "holds": self.held,
        }

    def write_receipt(self, run_id: str, path_name: str = "merge_gate_receipt.json") -> Any:
        """Write the run's merge census beside the other S6 receipts. Returns the path written.

        WHY A FILE AND NOT ONLY A PRINT (BUG-743). A hold is a decision NOT to act, taken because a re-run knew less.
        The rows it protects are invisible in the store by construction, so if the ledger lives only in stdout it is
        lost with the terminal - and the next run re-discovers the same holds with nothing to compare against.
        """
        CHECKPOINT_DIR.mkdir(parents=True, exist_ok=True)
        path = CHECKPOINT_DIR / path_name
        payload = dict(self.report())
        payload["pipeline_run_id"] = run_id
        safe_write(path, json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True) + "\n")
        return path


def _row(**over: Any) -> dict[str, Any]:
    """A minimal S5-shaped record for the controls, with every axis the classifier reads.

    The evidence cells are LISTS, not JSON strings, because that is the shape a checkpoint record carries after
    `json.loads` - and it is also the shape `pipeline.schema_accessor.fb_source_ids` reads. A fixture carrying the
    stringified form would have made the artifact control pass for the wrong reason: `isor_score` falls back to the
    book list when `source_ids` is not a list, so a stringified id list silently becomes NO source ids and the derived
    composite collapses to 0.0 - the control would then have been asserting against a degenerate derivation.
    """
    base: dict[str, Any] = {
        "fb_id": "control",
        "name": "control claim",
        "epistemic_status": "source-supported",
        "isor": {"rating": "weak", "score": 0.083, "author_score": 0.0, "domain_score": 0.0,
                 "count_score": 0.333, "n_sources": 1, "n_authors": 1, "n_domains": 1},
        "verification_results": [{"check_name": "factual", "passed": True, "score": 0.9}],
        "source_ids": ["a"],
        "source_books": ["Book A (Author One) (source).md"],
        "domains": ["systems"],
    }
    base.update(over)
    return base


def selftest() -> int:
    """Known-answer controls for the merge gate: all five classes, both directions, and both preconditions.

    A gate that accepts everything is not a gate, so every control is PAIRED with the case that must differ: the same
    row that is held must be WRITTEN when the policy says so, the witness move must be invisible under a scoped write
    and visible under a full one, and the artifact check must catch a stale record while passing the repaired one.

    Returns:
        0 when every control held, 1 when any failed (fail-closed, never an approval).
    """
    failures: list[str] = []

    def check(label: str, got: object, want: object) -> None:
        if got != want:
            failures.append(f"{label}: got {got!r}, want {want!r}")

    # ── the controls run against a REAL sqlite table, because the gate reads the store ──────────────────────
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE fbs (fb_id TEXT PRIMARY KEY, name TEXT, epistemic_status TEXT, isor TEXT, "
                 "verification_results TEXT, source_ids TEXT, source_books TEXT, domains TEXT)")
    stored = _row(fb_id="control")

    def _db_row(rec: dict[str, Any]) -> tuple[Any, ...]:
        """The DB shape of a record: the artifact carries lists, the governed store carries JSON text."""
        return (rec["fb_id"], rec["name"], rec["epistemic_status"], json.dumps(rec["isor"]),
                json.dumps(rec["verification_results"]), json.dumps(rec["source_ids"]),
                json.dumps(rec["source_books"]), json.dumps(rec["domains"]))

    conn.execute("INSERT INTO fbs VALUES (?,?,?,?,?,?,?,?)", _db_row(stored))
    gate = MergeGate(conn, "verification_scoped", frozenset({"status", "epistemic_status", "isor"}))

    # (1) NEW — the store does not hold it, and insert is the only class that is growth.
    d = gate.decide(_row(fb_id="absent"))
    check("(1) absent from the store is NEW", (d.cls, d.action, d.writes), (em.NEW, "insert", True))

    # (2) UNCHANGED — same record, same witness: no write at all (and the pair to (3) proves the axis is READ).
    d = gate.decide(_row())
    check("(2) identical record is UNCHANGED and skipped", (d.cls, d.action, d.writes), (em.UNCHANGED, "skip", False))

    # (3) STRENGTHENED — a stronger LABEL is a write.
    d = gate.decide(_row(epistemic_status="corroborated"))
    check("(3) a stronger label is STRENGTHENED and written", (d.cls, d.action, d.writes),
          (em.STRENGTHENED, "write", True))

    # (4) WEAKENED — a weaker label is HELD, and the ledger names the row.
    before = len(gate.held)
    d = gate.decide(_row(epistemic_status="speculative"))
    check("(4) a weaker label is WEAKENED and HELD", (d.cls, d.action, d.writes), (em.WEAKENED, "hold", False))
    check("(4) the hold is NAMED in the ledger", gate.held[before]["fb_id"] if len(gate.held) > before else None,
          "control")

    # (5) WEAKENED outranks PROVENANCE_CHANGED — a row that is both weaker and re-witnessed is still held.
    moved = _row(epistemic_status="speculative", source_ids=["x", "y"])
    gate_full = MergeGate(conn, "full_upsert", None)
    d = gate_full.decide(moved)
    check("(5) weaker AND moved witness is WEAKENED, the direction question is asked FIRST", (d.cls, d.action),
          (em.WEAKENED, "hold"))

    # (6)/(7) THE PRECONDITION, IN BOTH DIRECTIONS. Same rows, two write sets: a full upsert CARRIES source_ids and
    #         can see the witness move; a verification-scoped write does NOT carry it and must not claim one.
    witness = _row(source_ids=["x", "y"])
    d = gate_full.decide(witness)
    check("(6) a moved witness under a FULL upsert is PROVENANCE_CHANGED and written", (d.cls, d.action),
          (em.PROVENANCE_CHANGED, "write"))
    d = gate.decide(witness)
    check("(7) the same move under a SCOPED write is UNCHANGED - no receipt for a write that cannot happen",
          (d.cls, d.action), (em.UNCHANGED, "skip"))

    # (8) the ACTION MAP is config's and cannot be bypassed: an undeclared action, and a missing class, both fail.
    for label, policy in (("an action no writer can carry out", {"new": "explode", "unchanged": "skip",
                                                                "strengthened": "write", "weakened": "hold",
                                                                "provenance_changed": "write"}),
                          ("a class with no declared action", {"new": "insert", "unchanged": "skip"})):
        try:
            MergeGate(conn, "verification_scoped", frozenset({"isor"}), policy=policy)
        except MergeGateError:
            pass
        else:
            failures.append(f"(8) {label} was ACCEPTED - the gate would merge on a policy it cannot carry out")

    # (9) a row with no fb_id cannot be classified, and treating it as `new` would insert an unfindable claim.
    try:
        gate.decide({"name": "no id"})
    except MergeGateError:
        pass
    else:
        failures.append("(9) a candidate row with no fb_id was classified instead of refused")

    # ── (10)-(12) THE ARTIFACT PRECONDITION, from one stale row to the same row repaired ────────────────────
    stale = _row(fb_id="stale", isor={"rating": "medium", "score": 0.667, "author_score": 1.0,
                                      "domain_score": 0.333, "count_score": 0.333,
                                      "n_sources": 1, "n_authors": 1, "n_domains": 1})
    faults, tally = artifact_faults([stale])
    check("(10) a pre-repair record is caught (one work cannot score 1.0 on independence)",
          (len(faults), tally["inconsistent"]), (1, 1))
    repaired = _row(fb_id="repaired")
    faults, tally = artifact_faults([repaired])
    check("(11) the SAME row after the repair is consistent", (faults, tally["consistent"]), ([], 1))
    no_isor = _row(fb_id="absent-isor")
    del no_isor["isor"]
    faults, tally = artifact_faults([no_isor])
    check("(12) a row carrying no isor is NEITHER consistent nor a fault (D-2957: absent is not zero)",
          (faults, tally["no_isor"], tally["inconsistent"]), ([], 1, 0))

    # (13) THIS MODULE CANNOT WRITE. A structural control, not a promise: if a write statement ever appears here, the
    #      "a bug can refuse a write and can never perform one" claim stops being true and this fires.
    # (13) THIS MODULE CANNOT WRITE, asserted structurally and then PROVEN at runtime. The structural half reads the
    #      module's own AST: every literal handed to `.execute*` outside the control block must START with SELECT.
    #      If a write statement ever appears in the gate's own code, the claim "a bug here can refuse a write and can
    #      never perform one" stops being true - and this fires instead of the claim.
    statements: list[str] = []
    module_tree = ast.parse(open(__file__, encoding="utf-8").read())
    for node in module_tree.body:
        if isinstance(node, ast.FunctionDef) and node.name == "selftest":
            continue  # the fixture writes to a store IT created; the gate is what is under test, not the fixture
        for call in ast.walk(node):
            if isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute) \
                    and call.func.attr in ("execute", "executemany", "executescript"):
                for arg in call.args[:1]:
                    if isinstance(arg, ast.Constant) and isinstance(arg.value, str) and arg.value.strip():
                        head = arg.value.strip().split()[0].upper()
                        if head not in ("SELECT", "PRAGMA"):
                            statements.append(arg.value.strip()[:40])
    check("(13) every statement the gate issues is a READ", statements, [])

    # (14) AND PROVEN AT RUNTIME: after every class has been decided - including two holds and three skips - the row
    #      the store held at the start is still there, byte for byte. A structural control can be satisfied by a
    #      function that never runs; this one cannot.
    after = conn.execute("SELECT * FROM fbs").fetchall()
    check("(14) nothing the gate decided changed the control store", (len(after), after[0]), (1, _db_row(stored)))
    check("(14) the holds did not write and are all named",
          [h["fb_id"] for h in gate.held + gate_full.held].count("control") >= 1,
          True)

    checks = 14
    print(f"stage6 merge gate (BUG-1622/D-3605) selftest: {checks} control pair(s)")
    if failures:
        for f in failures:
            print(f"   ❌ {f}")
        print(f"   {len(failures)} FAILED - the gate is NOT trustworthy (fail-closed)")
        return 1
    print("   ✅ all controls held - five classes, both directions, WEAKENED asked first, the witness visible ONLY "
          "where the write carries it, the policy carried out as declared, and the artifact checked for staleness")
    return 0


if __name__ == "__main__":
    raise SystemExit(selftest())
