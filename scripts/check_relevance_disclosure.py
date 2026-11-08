#!/usr/bin/env python3
"""check_relevance_disclosure.py — BUG-1348/D-3273: THE DOOR MUST PUBLISH WHAT IT MEASURED.

WHY THIS EXISTS. Measured 2026-11-07 through the served door (`maxwell_mcp_server.py::query_knowledge`):
four domain queries, every row carrying `score: None` and no distance — while three of the four asked
for answers the corpus does not hold (`interest rate` → 0 FBs, `memory consolidation` → 0 FBs) and the
door returned three confident rows for each, in a shape identical to a good answer. D-3273: an
instrument may not claim more than it measures. Nothing joined the PAYLOAD to that rule, so the
measures existed upstream (`distance` from the vec JOIN, `_rerank_score` from the cross-encoder) and
two consumers dropped them: the payload's key whitelist never named them, and the graph leg re-fetched
its rows with `SELECT *` over `fbs`, which cannot return a number no column holds.

WHAT IS CHECKED, and each arm exists because an earlier failure shape passed a green rail:
  1. CONFIG — the abstention declaration is COHERENT. `abstention_floor: null` is a declared ABSENCE
     and must carry a reason and an on-disk receipt that PARSES; a floor that IS a number must carry
     the same, because a threshold is only admissible when something measured it (C12/T-101).
  2. PAYLOAD — the entry dict and the response dict in `_tool_query_knowledge` name `relevance` and
     `relevance_instrument`, read from the AST so a comment cannot satisfy it (the D-2989 lesson).
  3. THE RECORD — known-answer controls on `relevance_of` for all five states a serviced row can be in,
     including the BUG-1348 shape (no number, yet `scored: True`) and a measured ZERO (`distance: 0.0`
     is a measurement, never an absence — the fabricated-constant class, D-2994/BUG-511).
  4. PROVENANCE — `_expanded_parent` resolves a 2-hop neighbour back to its SEED, because "not measured"
     only becomes followable when the row says which measured seed it came from.

WHAT IT DOES NOT DO. It does not claim the retrieval is good, and it does not test a floor: measured
2026-11-08 no similarity threshold separates an answer from an absence on this instrument (the receipt
holds the numbers), so there is no floor to test and the door publishes that too.

Exit: 0 clean | 1 fault.
"""
from __future__ import annotations

import ast
import json
import sys
from pathlib import Path
from typing import Any

REPO: Path = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from pipeline.pipeline_paths import (  # noqa: E402  the ONE home of the declaration
    RELEVANCE_ABSTENTION_FLOOR,
    RELEVANCE_ABSTENTION_REASON,
    RELEVANCE_ABSTENTION_RECEIPT,
)
from pipeline.retrieve import (  # noqa: E402  the ONE home of the record
    RELEVANCE_GRAPH_EXPANSION,
    RELEVANCE_RERANK_ONLY,
    RELEVANCE_UNMEASURED,
    RELEVANCE_VECTOR_ONLY,
    RELEVANCE_VECTOR_RERANK,
    _expanded_parent,
    relevance_of,
)

PREFIX: str = "check-relevance-disclosure"
PAYLOAD_SURFACE: Path = REPO / "maxwell_mcp_server.py"
ENTRY_MARKER_KEYS: frozenset[str] = frozenset({"fb_id", "name", "definition"})
RECEIPT_KEYS: tuple[str, ...] = ("floor_max_safe_rerank", "floor_min_effective_rerank")


def _fault(state: str, detail: str) -> tuple[str, str]:
    return state, detail


def check_config() -> list[tuple[str, str]]:
    """1. The abstention declaration is coherent, and a receipt exists for whatever it claims."""
    faults: list[tuple[str, str]] = []
    if not RELEVANCE_ABSTENTION_REASON:
        faults.append(_fault("FAULT_EMPTY_REASON",
                            "retrieval.relevance.abstention_reason is empty: an absence with no stated "
                            "cause is indistinguishable from an oversight (C16)"))
    receipt: Path = REPO / RELEVANCE_ABSTENTION_RECEIPT
    if not receipt.exists():
        faults.append(_fault("FAULT_MISSING_RECEIPT",
                            f"retrieval.relevance.abstention_receipt does not exist: {receipt} — the "
                            "declaration names a measurement nothing on disk holds (D-3273)"))
    else:
        try:
            payload: dict[str, Any] = json.loads(receipt.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            faults.append(_fault("FAULT_UNREADABLE_RECEIPT", f"{receipt}: {type(exc).__name__}: {exc}"))
        else:
            missing = [k for k in RECEIPT_KEYS if k not in payload]
            if missing:
                faults.append(_fault("FAULT_RECEIPT_SHAPE",
                                     f"{receipt.name} carries no {missing} — the receipt must hold the two "
                                     "numbers the refusal rests on, or the refusal is prose"))
    return faults


def check_payload() -> list[tuple[str, str]]:
    """2. The AST of the served payload names the record and the instrument (a comment cannot)."""
    tree: ast.Module = ast.parse(PAYLOAD_SURFACE.read_text(encoding="utf-8"))
    entry_keys: set[str] = set()
    response_keys: set[str] = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.Dict):
            continue
        keys = {k.value for k in node.keys if isinstance(k, ast.Constant) and isinstance(k.value, str)}
        if ENTRY_MARKER_KEYS <= keys:
            entry_keys = keys
        if "relevance_instrument" in keys:
            response_keys = keys
    faults: list[tuple[str, str]] = []
    if not entry_keys:
        faults.append(_fault("FAULT_NO_ENTRY_DICT",
                             "no payload entry dict (fb_id + name + definition) found in "
                             f"{PAYLOAD_SURFACE.name}: the scan has lost its subject (BUG-488)"))
    elif "relevance" not in entry_keys:
        faults.append(_fault("FAULT_UNDISCLOSED_ROW",
                             "the served entry dict does not publish `relevance` — a row's presence is "
                             "again readable as a coverage claim (BUG-1348)"))
    if not response_keys:
        faults.append(_fault("FAULT_NO_INSTRUMENT",
                             "the response dict does not publish `relevance_instrument`: a number without "
                             "its instrument and direction does not identify what produced it (D-3273)"))
    return faults


def check_record() -> list[tuple[str, str]]:
    """3. Known-answer controls on `relevance_of`, all five serviced states plus the bug's own shape."""
    controls: list[tuple[str, dict, dict]] = [
        ("vector+rerank row", {"_rerank_score": -4.179691, "distance": 0.9136},
         {"scored": True, "leg": RELEVANCE_VECTOR_RERANK}),
        ("distance-only row", {"distance": 0.8811}, {"scored": True, "leg": RELEVANCE_VECTOR_ONLY}),
        ("rerank-only row (lexical pool)", {"_rerank_score": 1.5}, {"scored": True, "leg": RELEVANCE_RERANK_ONLY}),
        ("bare lexical row", {"fb_id": "x", "name": "n"},
         {"scored": False, "leg": RELEVANCE_UNMEASURED}),
        ("graph-expanded row", {"_relevance_source": RELEVANCE_GRAPH_EXPANSION, "_via_seed": "seed1"},
         {"scored": False, "leg": RELEVANCE_GRAPH_EXPANSION}),
        # the BUG-1348 shape: a row with no measurement must never read as scored
        ("no-measurement row", {"distance": None, "_rerank_score": None},
         {"scored": False, "leg": RELEVANCE_UNMEASURED}),
        # a MEASURED ZERO is a measurement: distance 0.0 is an exact match, not an absence
        ("measured-zero distance", {"distance": 0.0, "_rerank_score": 0.0},
         {"scored": True, "leg": RELEVANCE_VECTOR_RERANK}),
    ]
    faults: list[tuple[str, str]] = []
    for label, row, want in controls:
        got: dict = relevance_of(row)
        for key, value in want.items():
            if got.get(key) != value:
                faults.append(_fault("FAULT_CONTROL",
                                     f"{label}: {key}={got.get(key)!r}, expected {value!r}"))
        if not got.get("scored") and not got.get("note"):
            faults.append(_fault("FAULT_SILENT_ABSENCE",
                                 f"{label}: unscored with no stated cause (C16)"))
        if got.get("scored") and (got.get("rerank_logit") is None and got.get("vector_distance") is None):
            faults.append(_fault("FAULT_SCORED_WITHOUT_A_NUMBER",
                                 f"{label}: scored=True carrying no number — the BUG-1348 shape"))
    return faults


def check_provenance() -> list[tuple[str, str]]:
    """4. A 2-hop neighbour resolves to its SEED, and a seed is never mapped to itself."""
    graph: dict[str, dict] = {
        "seed1": {"related": [{"fb_id": "mid1"}], "contradicts": [], "prerequisites": []},
        "mid1": {"related": ["leaf1"], "contradicts": ["mid1"], "prerequisites": []},
        "seed2": {"related": [], "contradicts": [], "prerequisites": ["leaf2"]},
    }
    parent: dict[str, str] = _expanded_parent(graph, ["seed1", "seed2"])
    faults: list[tuple[str, str]] = []
    for node, root in (("mid1", "seed1"), ("leaf1", "seed1"), ("leaf2", "seed2")):
        if parent.get(node) != root:
            faults.append(_fault("FAULT_PROVENANCE",
                                 f"{node} resolved to {parent.get(node)!r}, expected {root!r}"))
    leaked = [k for k in parent if k.startswith("seed")]
    if leaked:
        faults.append(_fault("FAULT_SEED_IS_EXPANSION",
                             f"a SEED was mapped as an expansion: {leaked} — a seed carries its own "
                             "measurement and must not be reported as unmeasured"))
    return faults


def main() -> int:
    faults: list[tuple[str, str]] = []
    for check in (check_config, check_payload, check_record, check_provenance):
        faults.extend(check())
    if faults:
        print(f"FAIL {PREFIX}: {len(faults)} fault(s)")
        for state, detail in faults:
            print(f"  - {state}: {detail}")
        return 1
    floor: str = "none declared" if RELEVANCE_ABSTENTION_FLOOR is None else f"{RELEVANCE_ABSTENTION_FLOOR}"
    print(f"ok {PREFIX}: 4 arm(s) clean — the door publishes what it measured")
    print(f"   abstention floor: {floor} | receipt: {RELEVANCE_ABSTENTION_RECEIPT}")
    print("   the record states its leg; an unmeasured row states why; a measured zero is not an absence")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
