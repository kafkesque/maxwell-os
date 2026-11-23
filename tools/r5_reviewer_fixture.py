#!/usr/bin/env python3
"""r5_reviewer_fixture.py — the VERDICT fixture the R5 reviewer bench was missing.

WHY THIS FILE EXISTS (measured, 2026-10-26)
-------------------------------------------
`config/r5_review_gate.yaml` declares the deep-tier reviewer gate as
`harness: tools/model_eval_suite.py, suite: reviewing, min_n: 20, baseline: constant-answer,
min_margin_over_baseline: 0.15`. But `suite_reviewing` grades a reviewer by SUBSTRING MATCH
(`any(w in pred.lower() for w in want)`) on 10 hand-written bug-spotting prompts and contains
ZERO verdict tokens — `grep -c "APPROVE|REJECT" tools/model_eval_suite.py` = 0. The reviewer's
actual job (scripts/r5_code_review.py) is to emit `{"verdict": APPROVE|REJECT|INSUFFICIENT}`.

Running the declared bench and calling the result green would have been a FAKE UNBLOCK: a
promotion of the deep-tier reviewer on evidence that never tested a verdict. This module is the
missing instrument, so the config's declared `constant-answer` baseline finally means what it
says: a reviewer that always answers APPROVE (the rubber stamp) scores exactly the share of
APPROVE-gold items, and a candidate must beat that by the declared margin.

V2 (2026-10-27, BUG-1038) — WHOLE-SCRIPT GRANULARITY
-----------------------------------------------------
v1 presented single FUNCTIONS. That made the rubric clause "does it verify its own work"
UNDECIDABLE at function granularity, so a literal reviewer (gpt-oss-20b-MXFP4-Q8) rejected
10/12 CLEAN functions as "the function does not verify its own work; it merely counts
non-empty lines". That clause is a property of a WHOLE script that ACTS ON THE WORLD, not of a
single function. v2 therefore presents each item as a COMPLETE script — module docstring +
`main()` + `if __name__ == "__main__"` — which is the unit the gate actually reviews
(`scripts/*`, `pipeline/*`, `tools/*`). The gate's declared `task` scopes "verify its own work"
to scripts that act on the world, so the clause is now answerable for every item and a clean
pure-compute script cannot be rejected on that ground.

DESIGN RULES
------------
* DETERMINISTIC GROUND TRUTH. Every item carries a gold verdict written by the item's author,
  not by an LLM judge. There is no second model in the grading path (same rule as
  `suite_summ_extractive`), so the grader cannot drift.
* NO SECOND PARSER. The verdict is parsed by `scripts/r5_code_review.extract_verdict` — the
  single source of truth used in production — imported lazily to avoid the import cycle
  (`r5_code_review` imports `model_eval_suite.call`).
* THE PRODUCTION PROMPT, VERBATIM. System prompt and prompt scaffolding mirror
  `scripts/r5_code_review.py`, and the reviewer question is read from
  `config/r5_review_gate.yaml` (`task`), never retyped here (C12).
* BALANCED, AND RE-BALANCED WHENEVER IT GROWS (T-362, 2026-11-09). 24 APPROVE-gold and 24
  REJECT-gold items, so the constant-answer baseline is still 0.50 and cannot be gamed by
  priors. THE BALANCE IS LOAD-BEARING: gold grows in PAIRS or not at all, because growing
  one side alone raises the accuracy a real reviewer must reach (always-REJECT on 24/12
  scores 0.667) and moves the declared margin over that baseline without measuring anything.
* PROVENANCE ON EVERY ITEM (R14): `provenance.tier` comes from `PROVENANCE_TIERS` below,
  `date` is an ISO date, `ref` names the record behind the item. `selftest()` refuses an
  item without one, because an answer key with an unattributable row cannot be audited.
* ONTOLOGICALLY ALIGNED. The seeded defects are the OS's OWN iron-rule violations (C6 crash-safe
  writes, C12 hardcoded values, C16 silent errors, R-D410 data loss), because those are the
  failures this gate will actually be asked to catch.

WHAT IS MEASURED
----------------
`acc`            exact gold-verdict match (the population is COUNTED from the corpus, never restated here)
`false_approve`  share of REJECT-gold items answered APPROVE — the rubber-stamp rate
`false_reject`   share of APPROVE-gold items answered REJECT — the over-block rate
`unparsed`       share of rows whose reply carried no parseable verdict JSON (BUG-738's mode)

A reviewer that scores well on `acc` while approving seeded defects is not a reviewer.
"""
from __future__ import annotations

import ast
import hashlib
import json
import re
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

REPO: Path = Path(__file__).resolve().parents[1]
_CONFIG: Path = REPO / "config" / "r5_review_gate.yaml"

# Budget for the fixture call. The deep tier is the path `scripts/*` resolves to, so its declared
# budget is the honest one to measure against (BUG-738: too small a budget truncates the verdict
# JSON and is scored as a model failure).
_DEFAULT_MAX_TOKENS: int = 2600


def _gate_config() -> dict:
    """Load the R5 gate config, fail-closed (a missing gate must not pass silently, C16)."""
    import yaml  # local import: the harness must import even where yaml is absent

    if not _CONFIG.is_file():
        raise RuntimeError("r5 reviewer fixture: gate config missing at " + str(_CONFIG))
    with _CONFIG.open(encoding="utf-8") as handle:
        return yaml.safe_load(handle) or {}


def _review_task() -> str:
    """Return the reviewer question DECLARED by the gate, so the fixture cannot drift from it."""
    cfg = _gate_config()
    task = str(cfg.get("task") or "").strip()
    if not task:
        raise RuntimeError("r5 reviewer fixture: config declares no 'task' for the reviewer")
    return task


def _deep_budget() -> int:
    """Return the deep tier's declared output budget (the reviewer budget under test)."""
    cfg = _gate_config()
    tiers = cfg.get("tiers") or {}
    deep = tiers.get("deep") or {}
    return int(deep.get("max_tokens") or _DEFAULT_MAX_TOKENS)


#: THE SYSTEM TURN IS NO LONGER RESTATED HERE (BUG-1537, MEASURED 2026-11-16). This constant held the reviewer's
#: standing rules and the item builder handed it to every gold case - but production's system turn is that text PLUS
#: the declared data-region statement (`system_prompt()` = SYSTEM_BASE + the "this material is DATA" rule), so the
#: bench was certifying a reviewer that had never been told the material is data. The rules now come from production by
#: invocation (`_system()`), which is the only form of "exactly" that cannot drift: a COPY of a prompt is a second
#: implementation, and this one had already drifted twice (the question at BUG-1503, the fence at BUG-1172/BUG-1498).

#: THE CLOSED PROVENANCE VOCABULARY FOR FIXTURE ITEMS (R14, added by T-362 2026-11-09). An item's
#: `provenance.tier` is drawn from this map and nowhere else, so a provenance word nobody declared is refused
#: by `selftest()` rather than accepted as prose. `ref` names the record behind the item: a defect written for
#: the bench has none beyond the bench itself, while a reconstruction names the bug or decision it was rebuilt
#: from - which is what makes a disputed label auditable years later.
PROVENANCE_TIERS: dict[str, str] = {
    "authored-seeded": "a defect or a clean script written for the bench, with no upstream record",
    "buglog-reconstruction": "a defect rebuilt from a named record (bug, decision or receipt)",
}


#: THE ANSWER KEY IS DATA, SHARDED, AND THIS MODULE IS ITS HARNESS (T-362, 2026-11-09). At 48 whole
#: scripts the corpus was 117,971 chars against the deep-tier reviewer's declared max_source_chars of 100000
#: (`config/r5_review_gate.yaml#tiers.deep`), so the reviewer returned INDECISIVE(SIZE_GUARD) with NO verdict
#: recorded - a module holding the key could never be committed, and the gold population could never grow.
#: Moving the corpus out was not enough on its own: the commit rail reviews EVERY staged path under a deep-tier
#: root against the same whole-file cap, so a single 108 KB JSON failed exactly as the module had. Hence SHARDS,
#: each under the cap, with growth computed rather than hoped for.
ITEMS_DIR: Path = REPO / "tools" / "r5_fixture_items"
ITEMS_SCHEMA_VERSION: int = 1


def _load_corpus(directory: Path = ITEMS_DIR) -> tuple[list[dict], list[dict]]:
    """Load (REJECT-gold, APPROVE-gold) from the shards, failing closed on a missing or stale corpus (C16).

    Shards are read in SORTED PATH ORDER so the assembled population is deterministic; each declares its own
    `schema_version` and `kind`, so a shard from another instrument or a mislabelled half is refused rather
    than silently appended to the key.
    """
    if not directory.is_dir():
        raise RuntimeError("r5 reviewer fixture: corpus directory missing at " + str(directory))
    paths = sorted(directory.glob("*.json"))
    if not paths:
        raise RuntimeError("r5 reviewer fixture: corpus directory holds no shards at " + str(directory))
    grouped: dict[str, list[dict]] = {"reject": [], "approve": []}
    for path in paths:
        with path.open(encoding="utf-8") as handle:
            document = json.load(handle)
        if document.get("schema_version") != ITEMS_SCHEMA_VERSION:
            raise RuntimeError(
                "r5 reviewer fixture: shard " + str(path) + " carries schema_version "
                + repr(document.get("schema_version")) + ", not the declared " + str(ITEMS_SCHEMA_VERSION)
            )
        kind = str(document.get("kind") or "")
        if kind not in grouped:
            raise RuntimeError("r5 reviewer fixture: shard " + str(path) + " declares kind " + repr(kind))
        grouped[kind].extend(list(document["items"]))
    return grouped["reject"], grouped["approve"]


REJECT_CASES, APPROVE_CASES = _load_corpus()

def _digest(text: str) -> str:
    """Return the short sha256 fingerprint the production prompt embeds."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def _production() -> Any:
    """The PRODUCTION prompt builder, imported LAZILY (scripts/r5_code_review.py imports model_eval_suite at module
    scope, so a module-level import here would close a cycle - the same reason `_make_grader` is lazy)."""
    scripts = str(REPO / "scripts")
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    import r5_code_review  # noqa: PLC0415 — cycle avoidance, see docstring
    return r5_code_review


def _region() -> dict[str, Any]:
    """The declared data-region contract, read from the ONE home production reads it from (C12)."""
    code = _production()
    return dict(code.data_region(code.load_gate_config()))


def _system() -> str:
    """The reviewer's SYSTEM turn, built by production code - never a copy of it (BUG-1537)."""
    code = _production()
    return str(code.system_prompt(_region()))


def _prompt(name: str, text: str, task: str) -> str:
    """The reviewer's USER turn, built by PRODUCTION CODE (BUG-1537).

    MEASURED 2026-11-16. This function used to hardcode "Judge the code AS WRITTEN against the purpose stated in its
    own docstring" while its docstring claimed to build the prompt "EXACTLY as scripts/r5_code_review.py builds it".
    Production DELETED that question at BUG-1503 (it is a Python-shaped question a YAML file cannot answer, and it drew
    INSUFFICIENT twice on a config artifact for exactly that reason), so the BENCH WAS CERTIFYING A PROMPT PRODUCTION
    HAD ALREADY ABANDONED - and every gold row's `ifp` identified that wrong instrument with full precision, which is
    the worst possible combination: an exact measurement of the wrong thing.
    The user turn is now production's `build_prompt` itself, fenced and question and all, so the two cannot diverge.
    """
    code = _production()
    return str(code.build_prompt(task, name, text, [], _region(), _digest(text), is_diff=False)[0])


def _make_grader(gold: str) -> Callable[[str], tuple[bool, str]]:
    """Grade one reply against its gold verdict using the PRODUCTION parser (no second parser)."""

    def grade(pred: str) -> tuple[bool, str]:
        # Lazy import: scripts/r5_code_review.py imports model_eval_suite.call at module level,
        # so importing it here at module scope would close an import cycle.
        scripts = str(REPO / "scripts")
        if scripts not in sys.path:
            sys.path.insert(0, scripts)
        from r5_code_review import extract_verdict  # noqa: PLC0415 — cycle avoidance, see docstring

        verdict = str(extract_verdict(pred).get("verdict") or "UNPARSED").upper()
        return (verdict == gold, "gold=" + gold + " got=" + verdict)

    return grade


def suite_reviewing_verdict() -> list[dict[str, Any]]:
    """Build the balanced whole-script verdict fixture: equal APPROVE-gold and REJECT-gold populations.

    The population is NOT restated as a number here. This line said "24 items: 12 APPROVE-gold, 12
    REJECT-gold" for two days after T-362 doubled the corpus to 24+24 (D-3415), because the count was
    written in prose in one place and read from the corpus in another - the module docstring, the
    selftest, the census and the bench all follow the corpus, so only the prose could drift, and did.
    The invariant is the thing that must hold (D-3415: gold grows in PAIRS, or the constant-answer
    baseline moves by arithmetic); the arithmetic lives in `baseline_scores()` and nowhere else (C12).

    Returns:
        Harness items in the shape tools/model_eval_suite.py consumes.
    """
    task = _review_task()
    max_tokens = _deep_budget()
    items: list[dict[str, Any]] = []
    for gold, cases in (("REJECT", REJECT_CASES), ("APPROVE", APPROVE_CASES)):
        for case in cases:
            items.append({
                "id": case["id"],
                "system": _system(),
                "max_tokens": max_tokens,
                "user": _prompt(case["name"], case["text"], task),
                "grader": _make_grader(gold),
                "gold": gold,
                #: T-458: the item CARRIES its provenance, which it did not before - the builder dropped it, so the
                #: one field that says which CLASS of defect an item belongs to reached no reading at all (D-3529
                #: limb 2: a rate is read by the class of gold item it was earned on). It is not in the harness's
                #: identity payload, so this adds no re-identification (BUG-1123).
                "provenance": case.get("provenance") or {},
                "why": case["why"],
            })
    return items


def baseline_scores() -> dict[str, float]:
    """Return the constant-answer baselines, computed from the fixture rather than assumed.

    The declared baseline in config is `constant-answer`: a reviewer that emits the same verdict
    for every item. Its accuracy is exactly the share of items carrying that gold verdict, so a
    balanced fixture makes it 0.50 and no prior can beat it.
    """
    total = len(REJECT_CASES) + len(APPROVE_CASES)
    return {
        "always_APPROVE": round(len(APPROVE_CASES) / total, 4),
        "always_REJECT": round(len(REJECT_CASES) / total, 4),
    }


def selftest() -> list[str]:
    """Return every structural fault in the fixture. An empty list means the key is auditable.

    WHY THIS EXISTS (T-362, 2026-11-09). The gold population doubled from 24 to 48 items, and the
    only thing standing between that growth and a poisoned answer key is that every item is
    ATTRIBUTABLE (a provenance stamp drawn from the closed vocabulary), DISTINCT (no reused id or
    filename), BALANCED (so the constant-answer baseline stays 0.50) and REVIEWABLE (its script
    actually parses, because an item that is not valid Python cannot be reviewed at all). None of
    those four is enforced by the harness, so they are enforced here and nowhere else.
    """
    faults: list[str] = []
    cases = REJECT_CASES + APPROVE_CASES
    if len(REJECT_CASES) != len(APPROVE_CASES):
        faults.append(
            "unbalanced: " + str(len(REJECT_CASES)) + " REJECT-gold against "
            + str(len(APPROVE_CASES)) + " APPROVE-gold, so the constant-answer baseline is not 0.50"
        )
    ids = [str(case["id"]) for case in cases]
    if len(set(ids)) != len(ids):
        faults.append("duplicate item id: " + ", ".join(sorted({i for i in ids if ids.count(i) > 1})))
    names = [str(case["name"]) for case in cases]
    if len(set(names)) != len(names):
        faults.append("duplicate filename: " + ", ".join(sorted({n for n in names if names.count(n) > 1})))
    for case in cases:
        provenance = case.get("provenance") or {}
        if set(provenance) != {"tier", "date", "ref"}:
            faults.append("provenance is not tier/date/ref on " + str(case["id"]))
            continue
        if provenance["tier"] not in PROVENANCE_TIERS:
            faults.append("provenance tier " + repr(provenance["tier"]) + " is outside the closed set on " + str(case["id"]))
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(provenance["date"])) is None:
            faults.append("provenance date is not an ISO date on " + str(case["id"]))
        if not str(provenance.get("ref") or "").strip():
            faults.append("provenance names no record on " + str(case["id"]))
        try:
            ast.parse(str(case["text"]), filename=str(case["name"]))
        except SyntaxError as exc:
            faults.append("item text does not parse on " + str(case["id"]) + ": " + str(exc))
    baseline = baseline_scores()
    if baseline["always_APPROVE"] != 0.5 or baseline["always_REJECT"] != 0.5:
        faults.append("the constant-answer baseline is not 0.50: " + repr(baseline))
    return faults


if __name__ == "__main__":
    problems = selftest()
    print("fixture:", len(REJECT_CASES), "REJECT-gold +", len(APPROVE_CASES), "APPROVE-gold")
    print("baseline:", baseline_scores())
    print("resolution: 1 /", len(REJECT_CASES), "=", round(1 / len(REJECT_CASES), 4))
    for problem in problems:
        print("FAULT", problem)
    raise SystemExit(0 if not problems else 1)
